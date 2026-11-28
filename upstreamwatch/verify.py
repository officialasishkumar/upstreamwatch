"""Independent re-check of a random sample of archived and deleted findings.

The census uses GraphQL. This module re-checks a sample through two other
paths: the REST API (authenticated) and the public repository web page
(unauthenticated, as a user or a packager would see it). The rows it
writes are then reviewed by hand; verdicts go in results/verify-notes.tsv.
"""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any

from .distros import PackageRecord
from .github import RepoRow, now_utc
from .net import USER_AGENT
from .report import classify
from .util import log

ARCHIVED_BANNER = "This repository was archived by the owner"


def http_get(url: str, token: str | None = None, limit: int = 2_000_000) -> tuple[int, str, bytes]:
    """GET url; return (status, final url, body). HTTP errors are returned, not raised."""
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = "bearer " + token
        headers["Accept"] = "application/vnd.github+json"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return int(r.status), r.geturl(), r.read(limit)
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.geturl(), e.read(limit) if e.fp is not None else b""


def _populations(packages: Mapping[str, Sequence[PackageRecord]], gh: Mapping[str, RepoRow]
                 ) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    archived: dict[str, dict[str, Any]] = {}
    deleted: dict[str, dict[str, Any]] = {}
    for d, recs in packages.items():
        for rec in recs:
            st = classify(d, rec, gh)
            if st is None:
                continue
            if st["state"] == "ok" and st["archived"]:
                ent = archived.setdefault(st["canonical"].lower(), {"repo": st["canonical"], "packages": {},
                                                                    "homepages": set()})
            elif st["state"] == "deleted":
                ent = deleted.setdefault(st["repo"].lower(), {"repo": st["repo"], "packages": {},
                                                              "homepages": set()})
            else:
                continue
            ent["packages"].setdefault(d, []).append(st["package"])
            ent["homepages"].add(st["homepage"])
    return archived, deleted


def check_archived(repo: str, token: str) -> dict[str, Any]:
    code, final, body = http_get("https://api.github.com/repos/" + repo, token)
    rest: dict[str, Any] = json.loads(body) if code == 200 else {}
    web_code, web_final, html = http_get("https://github.com/" + repo)
    banner = ARCHIVED_BANNER in html.decode("utf-8", "replace")
    return {
        "rest_status": code, "rest_full_name": rest.get("full_name"), "rest_archived": rest.get("archived"),
        "rest_pushed_at": rest.get("pushed_at"), "description": rest.get("description"),
        "homepage_field": rest.get("homepage"), "web_status": web_code, "web_url": web_final,
        "web_archived_banner": banner,
        "agrees": code == 200 and rest.get("archived") is True and web_code == 200 and banner,
    }


def check_deleted(repo: str, token: str) -> dict[str, Any]:
    code, _, _ = http_get("https://api.github.com/repos/" + repo, token)
    web_code, web_final, _ = http_get("https://github.com/" + repo, limit=4096)
    owner = repo.split("/", 1)[0]
    owner_code, _, owner_body = http_get("https://api.github.com/users/" + owner, token)
    owner_type = json.loads(owner_body).get("type") if owner_code == 200 else None
    return {
        "rest_status": code, "web_status": web_code, "web_url": web_final,
        "owner_status": owner_code, "owner_type": owner_type,
        "agrees": code == 404 and web_code == 404,
    }


def run(packages: Mapping[str, Sequence[PackageRecord]], gh: Mapping[str, RepoRow], token: str,
        n_archived: int = 40, n_deleted: int = 20, seed: int = 20261128, pause: float = 1.0) -> list[dict[str, Any]]:
    if not token:
        raise RuntimeError("no GitHub token: set GH_TOKEN")
    archived, deleted = _populations(packages, gh)
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    plan: list[tuple[str, dict[str, Any], int]] = []
    for key in rng.sample(sorted(archived), min(n_archived, len(archived))):
        plan.append(("archived", archived[key], len(archived)))
    for key in rng.sample(sorted(deleted), min(n_deleted, len(deleted))):
        plan.append(("deleted", deleted[key], len(deleted)))
    for i, (kind, ent, population) in enumerate(plan, 1):
        repo = ent["repo"]
        res = check_archived(repo, token) if kind == "archived" else check_deleted(repo, token)
        row = {"kind": kind, "repo": repo, "population": population, "checked_at": now_utc(),
               "packages": {d: sorted(v) for d, v in sorted(ent["packages"].items())},
               "homepages": sorted(ent["homepages"]), **res}
        rows.append(row)
        log("verify: %d/%d %s %s agrees=%s" % (i, len(plan), kind, repo, res["agrees"]))
        time.sleep(pause)
    return rows
