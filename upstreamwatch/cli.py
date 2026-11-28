"""Command-line entry point: upstreamwatch {fetch,resolve,liveness,verify,report}."""

from __future__ import annotations

import argparse
import os
import random
import sys
from collections.abc import Sequence

from . import distros, github, net, normalize
from .util import iter_jsonl, log, read_json, write_json, write_jsonl


class Paths:
    def __init__(self, data_dir: str, results_dir: str) -> None:
        self.raw = os.path.join(data_dir, "raw")
        self.cache = os.path.join(data_dir, "cache", "github.jsonl")
        self.results = results_dir
        self.packages = os.path.join(results_dir, "packages")
        self.github = os.path.join(results_dir, "github.jsonl.gz")
        self.liveness = os.path.join(results_dir, "liveness.jsonl.gz")
        self.verify = os.path.join(results_dir, "verify.jsonl")
        self.verify_notes = os.path.join(results_dir, "verify-notes.tsv")
        self.summary = os.path.join(results_dir, "summary.json")
        self.results_md = os.path.join(results_dir, "RESULTS.md")
        self.status_csv = os.path.join(results_dir, "package-status.csv.gz")

    def package_file(self, distro: str) -> str:
        return os.path.join(self.packages, distro + ".jsonl.gz")

    def meta_file(self, distro: str) -> str:
        return os.path.join(self.packages, distro + ".meta.json")


def available_distros(paths: Paths) -> list[str]:
    return [d for d in distros.DISTROS if os.path.exists(paths.package_file(d))]


def load_packages(paths: Paths, names: Sequence[str]) -> dict[str, list[distros.PackageRecord]]:
    out: dict[str, list[distros.PackageRecord]] = {}
    for d in names:
        out[d] = list(iter_jsonl(paths.package_file(d)))
    return out


def load_github(paths: Paths) -> dict[str, github.RepoRow]:
    rows: dict[str, github.RepoRow] = {}
    for row in iter_jsonl(paths.github):
        rows[row["query"].lower()] = row
    return rows


# ---------------------------------------------------------------- commands

def cmd_fetch(args: argparse.Namespace, paths: Paths) -> int:
    for d in args.distro or list(distros.DISTROS):
        records, meta = distros.fetch(d, paths.raw)
        write_jsonl(paths.package_file(d), records)
        write_json(paths.meta_file(d), meta)
    return 0


def wanted_repos(packages: dict[str, list[distros.PackageRecord]]) -> dict[str, str]:
    """All owner/repo strings referenced by homepage or VCS fields,
    keyed by lower-case (first spelling wins)."""
    out: dict[str, str] = {}
    for recs in packages.values():
        for rec in recs:
            for field, url in rec["urls"].items():
                hit = normalize.github_repo(url)
                if hit:
                    out.setdefault(hit[0].lower(), hit[0])
    return out


def cmd_resolve(args: argparse.Namespace, paths: Paths) -> int:
    names = available_distros(paths)
    if not names:
        log("no package files; run `fetch` first")
        return 1
    repos = wanted_repos(load_packages(paths, names))
    cache = github.Cache(paths.cache)
    todo = [r for r in repos.values() if cache.needs_lookup(r, args.max_age_days)]
    log("github: %d distinct repos referenced, %d need a lookup" % (len(repos), len(todo)))
    if args.limit:
        todo = todo[: args.limit]
    if todo:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        client = github.Client(token)
        github.resolve(todo, client, batch=args.batch, pause=args.pause, on_rows=cache.add)
    rows = [cache.get(r) for r in sorted(repos.values(), key=str.lower)]
    n = write_jsonl(paths.github, (r for r in rows if r is not None))
    errors = sum(1 for r in rows if r is not None and r.get("status") == "error")
    log("github: wrote %d rows to %s (%d errors)" % (n, paths.github, errors))
    return 0


def cmd_liveness(args: argparse.Namespace, paths: Paths) -> int:
    names = available_distros(paths)
    packages = load_packages(paths, names)
    rng = random.Random(args.seed)
    sample: list[dict[str, str]] = []
    for d in names:
        # One row per distinct homepage URL that is not on GitHub.
        by_url: dict[str, str] = {}
        for rec in packages[d]:
            url = rec["urls"].get("homepage", "").strip()
            if url and not normalize.is_github_host(url):
                by_url.setdefault(url, rec["name"])
        urls = sorted(by_url)
        picked = rng.sample(urls, min(args.sample, len(urls)))
        log("liveness: %s: %d of %d distinct non-GitHub homepages" % (d, len(picked), len(urls)))
        sample.extend({"distro": d, "package": by_url[u], "url": u, "population": str(len(urls))}
                      for u in sorted(picked))
    results = net.probe_many(sorted({s["url"] for s in sample}), workers=args.workers, timeout=args.timeout)
    rows = []
    for s in sample:
        p = results[s["url"]]
        rows.append({"distro": s["distro"], "package": s["package"], "url": s["url"],
                     "population": int(s["population"]), "class": p["cls"], "status": p["status"],
                     "final_url": p["final_url"], "detail": p["detail"], "checked_at": github.now_utc()})
    write_jsonl(paths.liveness, rows)
    log("liveness: wrote %d rows" % len(rows))
    return 0


def cmd_verify(args: argparse.Namespace, paths: Paths) -> int:
    from . import verify

    names = available_distros(paths)
    packages = load_packages(paths, names)
    gh = load_github(paths)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    rows = verify.run(packages, gh, token, n_archived=args.archived, n_deleted=args.deleted, seed=args.seed)
    write_jsonl(paths.verify, rows)
    agree = sum(1 for r in rows if r["agrees"])
    log("verify: %d of %d automated re-checks agree; review %s" % (agree, len(rows), paths.verify))
    return 0


def cmd_report(args: argparse.Namespace, paths: Paths) -> int:
    from . import report

    names = available_distros(paths)
    packages = load_packages(paths, names)
    gh = load_github(paths)
    metas = {d: read_json(paths.meta_file(d)) for d in names}
    liveness = list(iter_jsonl(paths.liveness)) if os.path.exists(paths.liveness) else []
    verify_rows = list(iter_jsonl(paths.verify)) if os.path.exists(paths.verify) else []
    notes = report.read_notes(paths.verify_notes) if os.path.exists(paths.verify_notes) else {}
    summary, status_rows = report.build(packages, gh, metas, liveness, verify_rows, notes)
    write_json(paths.summary, summary)
    report.write_status_csv(paths.status_csv, status_rows)
    text = report.render(summary)
    with open(paths.results_md, "w", encoding="utf-8") as f:
        f.write(text)
    if not args.quiet:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="upstreamwatch", description=(
        "Census of distribution packages whose GitHub upstream is archived, deleted, moved or dormant."))
    p.add_argument("--data-dir", default="data", help="downloads and API cache (default: data)")
    p.add_argument("--results-dir", default="results", help="published results (default: results)")
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", help="download and parse distribution metadata")
    f.add_argument("--distro", action="append", choices=distros.DISTROS,
                   help="distribution to fetch (repeatable; default: all)")
    f.set_defaults(func=cmd_fetch)

    r = sub.add_parser("resolve", help="look up GitHub status for every referenced repo (uses GH_TOKEN)")
    r.add_argument("--batch", type=int, default=100, help="aliases per GraphQL request (default: 100)")
    r.add_argument("--pause", type=float, default=1.0, help="seconds between requests (default: 1)")
    r.add_argument("--max-age-days", type=float, default=None,
                   help="re-query cached rows older than this (default: never)")
    r.add_argument("--limit", type=int, default=0, help="look up at most N repos (for testing)")
    r.set_defaults(func=cmd_resolve)

    lv = sub.add_parser("liveness", help="probe a random sample of non-GitHub homepages")
    lv.add_argument("--sample", type=int, default=250, help="URLs per distribution (default: 250)")
    lv.add_argument("--seed", type=int, default=20261128)
    lv.add_argument("--workers", type=int, default=6)
    lv.add_argument("--timeout", type=float, default=20)
    lv.set_defaults(func=cmd_liveness)

    v = sub.add_parser("verify", help="re-check a random sample of archived and deleted findings")
    v.add_argument("--archived", type=int, default=40)
    v.add_argument("--deleted", type=int, default=20)
    v.add_argument("--seed", type=int, default=20261128)
    v.set_defaults(func=cmd_verify)

    rp = sub.add_parser("report", help="compute metrics; write results/RESULTS.md and summary.json")
    rp.add_argument("-q", "--quiet", action="store_true", help="do not print the report")
    rp.set_defaults(func=cmd_report)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = Paths(args.data_dir, args.results_dir)
    rc: int = args.func(args, paths)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
