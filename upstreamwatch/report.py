"""Combine package metadata and GitHub status into per-distro metrics."""

from __future__ import annotations

import csv
import gzip
import io
import math
import os
import re
import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

from .distros import CORE_DISTROS, LABELS, DISTROS, FetchMeta, PackageRecord
from .github import RepoRow
from .net import DEAD_CLASSES
from .normalize import map_package

TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.strptime(ts, TS_FORMAT).replace(tzinfo=timezone.utc)


def years_between(a: datetime, b: datetime) -> float:
    return (b - a).days / 365.25


def pct(n: int, d: int) -> float:
    return 100.0 * n / d if d else 0.0


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for k successes in n trials, in percent."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (100 * max(0.0, centre - half), 100 * min(1.0, centre + half))


class Status(TypedDict):
    """Classification of one package against its GitHub upstream."""

    distro: str
    package: str
    homepage: str
    repo: str
    kind: str
    via: str
    state: str  # ok | deleted | unresolved
    canonical: str
    moved: bool
    archived: bool
    archived_at: str
    pushed_at: str
    stars: int
    fork: bool
    disabled: bool
    rdeps: int


def classify(distro: str, rec: PackageRecord, gh: Mapping[str, RepoRow], use_vcs: bool = False) -> Status | None:
    """Return the Status of a package, or None if it has no GitHub upstream.

    A github.io guess that does not resolve is treated as "no GitHub
    upstream", not as deleted: the Pages site may live in a differently
    named repository."""
    mp = map_package(rec["urls"], use_vcs)
    if mp is None:
        return None
    repo, kind, via = mp
    st: Status = {
        "distro": distro, "package": rec["name"], "homepage": rec["urls"].get(via, ""),
        "repo": repo, "kind": kind, "via": via, "state": "unresolved", "canonical": "",
        "moved": False, "archived": False, "archived_at": "", "pushed_at": "", "stars": 0,
        "fork": False, "disabled": False, "rdeps": rec.get("rdeps", 0),
    }
    row = gh.get(repo.lower())
    if row is None or row.get("status") == "error":
        return st
    if row.get("status") == "not_found":
        if kind == "pages":
            return None
        st["state"] = "deleted"
        return st
    canonical = row.get("nameWithOwner", repo)
    st.update({
        "state": "ok",
        "canonical": canonical,
        "moved": canonical.lower() != repo.lower(),
        "archived": bool(row.get("isArchived")),
        "archived_at": row.get("archivedAt") or "",
        "pushed_at": row.get("pushedAt") or "",
        "stars": row.get("stargazerCount", 0),
        "fork": bool(row.get("isFork")),
        "disabled": bool(row.get("isDisabled")),
    })
    return st


def distro_metrics(records: Sequence[PackageRecord], statuses: Sequence[Status | None],
                   as_of: datetime) -> dict[str, Any]:
    cut3 = as_of - timedelta(days=round(3 * 365.25))
    cut5 = as_of - timedelta(days=round(5 * 365.25))
    m: dict[str, Any] = {
        "packages": len(records), "with_homepage": 0, "github_candidates": 0, "via_pages": 0,
        "github": 0, "unresolved": 0, "deleted": 0, "moved": 0, "archived": 0,
        "archived_no_date": 0, "disabled": 0, "fork": 0, "dormant3": 0, "dormant5": 0,
    }
    archived_years: list[float] = []
    archived_repos: set[str] = set()
    for rec, st in zip(records, statuses):
        if rec["urls"].get("homepage"):
            m["with_homepage"] += 1
        if st is None:
            continue
        m["github_candidates"] += 1
        if st["state"] == "unresolved":
            m["unresolved"] += 1
            continue
        m["github"] += 1
        if st["kind"] == "pages":
            m["via_pages"] += 1
        if st["state"] == "deleted":
            m["deleted"] += 1
            continue
        m["moved"] += int(st["moved"])
        m["disabled"] += int(st["disabled"])
        m["fork"] += int(st["fork"])
        archived_at = parse_ts(st["archived_at"])
        pushed_at = parse_ts(st["pushed_at"])
        if st["archived"]:
            m["archived"] += 1
            archived_repos.add(st["canonical"].lower())
            if archived_at is not None:
                archived_years.append(years_between(archived_at, as_of))
            else:
                m["archived_no_date"] += 1
        elif pushed_at is not None:
            if pushed_at < cut3:
                m["dormant3"] += 1
            if pushed_at < cut5:
                m["dormant5"] += 1
    m["archived_repos"] = len(archived_repos)
    m["archived_median_years"] = round(statistics.median(archived_years), 2) if archived_years else None
    m["archived_over_3y"] = sum(1 for y in archived_years if y >= 3)
    m["any_problem5"] = m["archived"] + m["deleted"] + m["dormant5"]
    m["any_problem3"] = m["archived"] + m["deleted"] + m["dormant3"]
    return m


def _date(ts: str) -> str | None:
    return ts[:10] if ts else None


def cross_distro(statuses: Mapping[str, Sequence[Status]], core: Sequence[str]) -> dict[str, Any]:
    """Overlap of archived and deleted upstreams across the core distros."""
    per: dict[str, dict[str, Any]] = {}
    deleted: dict[str, set[str]] = {}
    for d in core:
        for st in statuses[d]:
            if st["state"] == "ok" and st["archived"]:
                key = st["canonical"].lower()
                ent = per.setdefault(key, {"repo": st["canonical"], "stars": st["stars"],
                                           "archived_at": _date(st["archived_at"]),
                                           "pushed_at": _date(st["pushed_at"]), "packages": {}})
                ent["packages"].setdefault(d, []).append(st["package"])
            elif st["state"] == "deleted":
                deleted.setdefault(st["repo"].lower(), set()).add(d)
    in_all = [e for e in per.values() if all(d in e["packages"] for d in core)]
    in_all.sort(key=lambda e: (-e["stars"], e["repo"].lower()))
    by_count = {str(k): sum(1 for e in per.values() if len(e["packages"]) == k) for k in range(1, len(core) + 1)}
    del_by_count = {str(k): sum(1 for s in deleted.values() if len(s) == k) for k in range(1, len(core) + 1)}
    return {
        "archived_union_repos": len(per),
        "archived_repos_by_distro_count": by_count,
        "archived_in_all": len(in_all),
        "archived_in_all_top": [{**e, "packages": {d: sorted(v) for d, v in e["packages"].items()}}
                                for e in in_all[:30]],
        "deleted_union_repos": len(deleted),
        "deleted_repos_by_distro_count": del_by_count,
    }


# Package-name conventions for language ecosystems, checked in order.
FAMILIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Go", re.compile(r"^(golang-|go-)")),
    ("Node.js", re.compile(r"^(node-|nodejs-)")),
    ("Python", re.compile(r"^(python-|python3-|py3-)")),
    ("Ruby", re.compile(r"^(ruby-|rubygem-)")),
    ("Rust", re.compile(r"^rust-")),
    ("Haskell", re.compile(r"^(haskell-|ghc-)")),
)


def family(package: str) -> str:
    for name, pat in FAMILIES:
        if pat.search(package):
            return name
    return "everything else"


def family_breakdown(statuses: Sequence[Status]) -> dict[str, dict[str, int]]:
    """Packages with a resolved GitHub upstream, and archived ones, by family."""
    out: dict[str, dict[str, int]] = {}
    for st in statuses:
        if st["state"] == "unresolved":
            continue
        f = out.setdefault(family(st["package"]), {"github": 0, "archived": 0})
        f["github"] += 1
        f["archived"] += int(st["state"] == "ok" and st["archived"])
    return out


def debian_rdeps(statuses: Sequence[Status], top: int = 25) -> dict[str, Any]:
    bad = [s for s in statuses if s["state"] == "deleted" or (s["state"] == "ok" and s["archived"])]
    bad.sort(key=lambda s: (-s["rdeps"], s["package"]))
    return {
        "archived_or_deleted_sources": len(bad),
        "with_rdeps": sum(1 for s in bad if s["rdeps"] > 0),
        "with_10plus_rdeps": sum(1 for s in bad if s["rdeps"] >= 10),
        "top": [{"package": s["package"], "repo": s["canonical"] or s["repo"],
                 "state": "deleted" if s["state"] == "deleted" else "archived",
                 "archived_at": _date(s["archived_at"]), "rdeps": s["rdeps"]} for s in bad[:top]],
    }


def liveness_summary(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        d = out.setdefault(r["distro"], {"n": 0, "dead": 0, "population": r.get("population"),
                                          "by_class": {}, "checked_at": r.get("checked_at", "")[:10]})
        d["n"] += 1
        d["by_class"][r["class"]] = d["by_class"].get(r["class"], 0) + 1
        if r["class"] in DEAD_CLASSES:
            d["dead"] += 1
    for d in out.values():
        d["dead_pct"] = round(pct(d["dead"], d["n"]), 1)
        lo, hi = wilson(d["dead"], d["n"])
        d["dead_ci95"] = [round(lo, 1), round(hi, 1)]
        # Timeouts are the least certain class (slow or rate-limiting hosts).
        strict = d["dead"] - d["by_class"].get("timeout", 0)
        d["dead_excl_timeout"] = strict
        d["dead_excl_timeout_pct"] = round(pct(strict, d["n"]), 1)
    if out:
        n = sum(d["n"] for d in out.values())
        dead = sum(d["dead"] for d in out.values())
        lo, hi = wilson(dead, n)
        out["_pooled"] = {"n": n, "dead": dead, "dead_pct": round(pct(dead, n), 1),
                          "dead_ci95": [round(lo, 1), round(hi, 1)]}
    return out


def read_notes(path: str) -> dict[tuple[str, str], dict[str, str]]:
    """Read hand-check notes: TSV with kind, repo, verdict, note."""
    notes: dict[tuple[str, str], dict[str, str]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            notes[(row["kind"], row["repo"].lower())] = dict(row)
    return notes


def verify_summary(rows: Sequence[Mapping[str, Any]],
                   notes: Mapping[tuple[str, str], Mapping[str, str]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in ("archived", "deleted"):
        sample = [r for r in rows if r["kind"] == kind]
        if not sample:
            continue
        verdicts = [notes.get((kind, r["repo"].lower()), {}).get("verdict", "") for r in sample]
        cats: dict[str, int] = {}
        for r in sample:
            c = notes.get((kind, r["repo"].lower()), {}).get("category", "")
            if c:
                cats[c] = cats.get(c, 0) + 1
        out[kind] = {
            "n": len(sample),
            "population": sample[0].get("population"),
            "auto_agree": sum(1 for r in sample if r["agrees"]),
            "hand_checked": sum(1 for v in verdicts if v),
            "correct": sum(1 for v in verdicts if v == "correct"),
            "categories": cats,
        }
    return out


def build(packages: Mapping[str, Sequence[PackageRecord]], gh: Mapping[str, RepoRow],
          metas: Mapping[str, FetchMeta], liveness: Sequence[Mapping[str, Any]] = (),
          verify_rows: Sequence[Mapping[str, Any]] = (),
          notes: Mapping[tuple[str, str], Mapping[str, str]] | None = None) -> tuple[dict[str, Any], list[Status]]:
    """Return (JSON-serialisable summary, per-package status rows)."""
    checked = [r.get("checked_at", "") for r in gh.values() if r.get("checked_at")]
    as_of_ts = parse_ts(max(checked)) if checked else None
    as_of = as_of_ts or datetime.now(timezone.utc)
    as_of = as_of.replace(hour=0, minute=0, second=0)
    names = [d for d in DISTROS if d in packages]
    summary: dict[str, Any] = {
        "as_of": as_of.strftime("%Y-%m-%d"),
        "github_checked_first": min(checked)[:10] if checked else None,
        "github_checked_last": max(checked)[:10] if checked else None,
        "distros": {}, "sources": {d: metas[d] for d in names if d in metas},
    }
    all_status: dict[str, list[Status]] = {}
    status_rows: list[Status] = []
    for d in names:
        recs = packages[d]
        sts = [classify(d, r, gh) for r in recs]
        summary["distros"][d] = distro_metrics(recs, sts, as_of)
        kept = [s for s in sts if s is not None]
        summary["distros"][d]["families"] = family_breakdown(kept)
        all_status[d] = kept
        status_rows.extend(kept)
    if "debian" in packages:
        recs = packages["debian"]
        sts = [classify("debian", r, gh, use_vcs=True) for r in recs]
        vm = distro_metrics(recs, sts, as_of)
        vm["via_vcs"] = sum(1 for s in sts if s is not None and s["via"] != "homepage" and s["state"] != "unresolved")
        summary["debian_with_vcs"] = vm
        summary["debian_rdeps"] = debian_rdeps(all_status["debian"])
    core = [d for d in CORE_DISTROS if d in packages]
    if len(core) >= 2:
        summary["cross"] = cross_distro(all_status, core)
        summary["cross"]["distros"] = core
    if liveness:
        summary["liveness"] = liveness_summary(liveness)
    if verify_rows:
        summary["verify"] = verify_summary(verify_rows, notes or {})
    return summary, status_rows


STATUS_COLUMNS = ["distro", "package", "homepage", "repo", "kind", "via", "state", "canonical", "moved",
                  "archived", "archived_at", "pushed_at", "stars", "fork", "disabled", "rdeps"]


def write_status_csv(path: str, rows: Iterable[Status]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=STATUS_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in STATUS_COLUMNS})  # type: ignore[literal-required]
    os.replace(tmp, path)


# ---------------------------------------------------------------- markdown

def _n(x: int) -> str:
    return "{:,}".format(x)


def _np(n: int, d: int) -> str:
    return "%s (%.1f%%)" % (_n(n), pct(n, d))


def render(summary: Mapping[str, Any]) -> str:
    out: list[str] = []
    a = out.append
    D: Mapping[str, Mapping[str, Any]] = summary["distros"]
    names = [d for d in DISTROS if d in D]
    a("# upstreamwatch results")
    a("")
    a("GitHub status checked %s to %s (UTC). Age thresholds are measured from **%s**." % (
        summary["github_checked_first"], summary["github_checked_last"], summary["as_of"]))
    a("")
    a("Distribution metadata:")
    a("")
    for d in names:
        meta = summary["sources"].get(d)
        if meta:
            a("- **%s**: %s; fetched %s; %s" % (LABELS[d], meta["scope"], meta["fetched_at"],
                                                 ", ".join(f["url"] for f in meta["files"])))
    a("")
    a("A package counts as having a GitHub upstream when its homepage field (Debian `Homepage`, RPM `<url>`, "
      "Arch `%URL%`, Alpine `U:`) names a github.com repository, or a `<owner>.github.io/<repo>` project "
      "page whose repository exists. Percentages below the first three rows are of packages with a GitHub "
      "upstream. \"Dormant\" excludes archived repositories and uses `pushedAt` (last push to any branch).")
    a("")
    a("## Per distribution")
    a("")
    head = ["Metric"] + [LABELS[d] for d in names]
    a("| " + " | ".join(head) + " |")
    a("|" + "---|" * len(head))

    def row(label: str, fn: Any) -> None:
        a("| " + label + " | " + " | ".join(fn(D[d]) for d in names) + " |")

    row("Source packages", lambda m: _n(m["packages"]))
    row("With a homepage URL", lambda m: _np(m["with_homepage"], m["packages"]))
    row("With a GitHub upstream", lambda m: _np(m["github"], m["packages"]))
    row("Archived", lambda m: _np(m["archived"], m["github"]))
    row("Archived, as % of all source packages", lambda m: "%.1f%%" % pct(m["archived"], m["packages"]))
    row("Archived, distinct repositories", lambda m: _n(m["archived_repos"]))
    row("Archived, median years since archivedAt",
        lambda m: "%.1f" % m["archived_median_years"] if m["archived_median_years"] is not None else "n/a")
    row("Archived 3+ years ago", lambda m: _n(m["archived_over_3y"]))
    row("Deleted or private (NOT_FOUND)", lambda m: _np(m["deleted"], m["github"]))
    row("Moved (renamed or transferred)", lambda m: _np(m["moved"], m["github"]))
    row("Not archived, no push in 3+ years", lambda m: _np(m["dormant3"], m["github"]))
    row("Not archived, no push in 5+ years", lambda m: _np(m["dormant5"], m["github"]))
    row("Archived, deleted or no push in 5+ years", lambda m: _np(m["any_problem5"], m["github"]))
    row("Upstream repository is a fork", lambda m: _n(m["fork"]))
    row("Disabled by GitHub", lambda m: _n(m["disabled"]))
    row("Mapped via github.io", lambda m: _n(m["via_pages"]))
    row("Unresolved (API error)", lambda m: _n(m["unresolved"]))
    a("")
    a("### Archived share by ecosystem")
    a("")
    a("Families are assigned from source package name prefixes (`golang-`/`go-`, `node-`, `python-`/`python3-`/"
      "`py3-`, `ruby-`/`rubygem-`, `rust-`, `haskell-`/`ghc-`). Each cell: archived / packages with a GitHub "
      "upstream (share). Cells with fewer than 50 packages are left out.")
    a("")
    a("| Family | " + " | ".join(LABELS[d] for d in names) + " |")
    a("|---|" + "---|" * len(names))
    for fam in [f for f, _ in FAMILIES] + ["everything else"]:
        cells = []
        for d in names:
            f = D[d]["families"].get(fam)
            if f is None or f["github"] < 50:
                cells.append("")
            else:
                cells.append("%s / %s (%.1f%%)" % (_n(f["archived"]), _n(f["github"]), pct(f["archived"], f["github"])))
        a("| %s | %s |" % (fam, " | ".join(cells)))
    a("")
    v = summary.get("debian_with_vcs")
    if v:
        base = D["debian"]
        a("**Debian sensitivity.** Also accepting `Vcs-Browser`/`Vcs-Git` when `Homepage` is not on GitHub "
          "(these often name the packaging repository, not upstream) gives %s packages with a GitHub repository "
          "(+%s), %s archived (+%s), %s deleted (+%s), %s moved." % (
              _n(v["github"]), _n(v["github"] - base["github"]), _n(v["archived"]),
              _n(v["archived"] - base["archived"]), _n(v["deleted"]), _n(v["deleted"] - base["deleted"]),
              _n(v["moved"])))
        a("")
    c = summary.get("cross")
    if c:
        core = c["distros"]
        a("## Across %s" % ", ".join(LABELS[d] for d in core))
        a("")
        a("Repositories are matched by their current `nameWithOwner`, so renamed repositories still match.")
        a("")
        a("- Distinct archived upstream repositories shipped by at least one: **%s**" % _n(c["archived_union_repos"]))
        bc = c["archived_repos_by_distro_count"]
        a("- ... shipped by exactly 1 / 2 / 3 / 4 of them: %s" % " / ".join(_n(bc[str(k)]) for k in range(1, len(core) + 1)))
        a("- Distinct deleted upstream repositories referenced by at least one: **%s** (by all four: %s)" % (
            _n(c["deleted_union_repos"]), _n(c["deleted_repos_by_distro_count"][str(len(core))])))
        a("")
        a("### Archived upstreams shipped by all four (top 30 by stars)")
        a("")
        a("| # | Repository | Stars | Archived | Last push | " + " | ".join(LABELS[d] for d in core) + " |")
        a("|---|---|---|---|---|" + "---|" * len(core))
        for i, e in enumerate(c["archived_in_all_top"], 1):
            p = e["packages"]
            a("| %d | %s | %s | %s | %s | %s |" % (i, e["repo"], _n(e["stars"]), e["archived_at"] or "n/a",
                                                  e["pushed_at"] or "n/a",
                                                  " | ".join(", ".join(p.get(d, [])) for d in core)))
        a("")
    r = summary.get("debian_rdeps")
    if r:
        a("## Debian: archived or deleted upstreams by reverse dependencies")
        a("")
        a("Reverse dependencies: distinct amd64 binary packages in sid main, built from other source packages, "
          "that Depend or Pre-Depend on a binary of this source. Virtual packages are not resolved, so these are "
          "lower bounds.")
        a("")
        a("- Debian source packages with an archived or deleted upstream: %s; with at least one reverse "
          "dependency: %s; with 10 or more: %s." % (_n(r["archived_or_deleted_sources"]), _n(r["with_rdeps"]),
                                                   _n(r["with_10plus_rdeps"])))
        a("")
        a("| Source package | Upstream | State | Archived | Reverse deps |")
        a("|---|---|---|---|---|")
        for t in r["top"]:
            a("| %s | %s | %s | %s | %s |" % (t["package"], t["repo"], t["state"], t["archived_at"] or "",
                                             _n(t["rdeps"])))
        a("")
    lv = summary.get("liveness")
    if lv:
        a("## Non-GitHub homepages: liveness sample")
        a("")
        a("Simple random sample of distinct homepage URLs not on GitHub, per distribution, one GET each "
          "(redirects followed, one retry after a timeout, connection error or 5xx). Dead = DNS failure, "
          "connection refused/reset/unreachable, timeout, or HTTP 404/410 at the end of redirects. TLS errors, "
          "401/403/429 and 5xx are listed but not counted as dead. Parked domains that answer 200 are counted "
          "as alive, so this is a lower bound.")
        a("")
        a("| Distribution | Population | Sample | Dead | Dead % (95% CI) | Dead excl. timeouts | Breakdown |")
        a("|---|---|---|---|---|---|---|")
        for d in names:
            s = lv.get(d)
            if not s:
                continue
            br = ", ".join("%s %d" % (k, n) for k, n in sorted(s["by_class"].items(), key=lambda kv: (-kv[1], kv[0])))
            a("| %s | %s | %d | %d | %.1f%% (%.1f-%.1f) | %d (%.1f%%) | %s |" % (
                LABELS[d], _n(s["population"] or 0), s["n"], s["dead"], s["dead_pct"],
                s["dead_ci95"][0], s["dead_ci95"][1], s["dead_excl_timeout"], s["dead_excl_timeout_pct"], br))
        pooled = lv.get("_pooled")
        if pooled:
            a("")
            a("Pooled over all samples: %d of %d dead (%.1f%%, 95%% CI %.1f-%.1f). Distinct URLs shared by "
              "several distributions were probed once and counted in each sample." % (
                  pooled["dead"], pooled["n"], pooled["dead_pct"], pooled["dead_ci95"][0], pooled["dead_ci95"][1]))
        a("")
    vf = summary.get("verify")
    if vf:
        a("## Precision check")
        a("")
        a("Random samples of distinct repositories classified as archived or deleted (union of all "
          "distributions) were re-checked through the REST API (`GET /repos/{owner}/{repo}`) and by "
          "loading the repository page on github.com without authentication, then reviewed by hand "
          "(see `verify.jsonl` and `verify-notes.tsv`).")
        a("")
        for kind in ("archived", "deleted"):
            k = vf.get(kind)
            if not k:
                continue
            lo, hi = wilson(k["correct"], k["hand_checked"]) if k["hand_checked"] else (0.0, 0.0)
            a("- **%s** (sample of %d from %s distinct repositories): %d of %d hand-checked findings correct "
              "(95%% CI %.0f-%.0f%%); automated re-check "
              "agreed on %d of %d." % (kind.capitalize(), k["n"], _n(k["population"] or 0), k["correct"],
                                       k["hand_checked"], lo, hi, k["auto_agree"], k["n"]))
            if k["categories"]:
                a("  - " + "; ".join("%s: %d" % (cat, n) for cat, n in sorted(k["categories"].items(),
                                                                              key=lambda kv: -kv[1])))
        a("")
    return "\n".join(out)
