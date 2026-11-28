"""Resolve owner/repo status through the GitHub GraphQL API.

Queries are sent one at a time, ~100 aliased repository() lookups each.
The GraphQL resolver follows repository renames and transfers, so a
returned nameWithOwner that differs from the query means the repo moved.
A null result with a NOT_FOUND error means deleted, private or never
existed (the API does not distinguish these).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from typing import Any, Protocol, TypedDict

from .net import USER_AGENT
from .util import iter_jsonl, log

ENDPOINT = "https://api.github.com/graphql"
FIELDS = "nameWithOwner isArchived archivedAt pushedAt isDisabled isFork stargazerCount"
_SAFE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class _RepoRowBase(TypedDict):
    query: str
    status: str  # ok | not_found | error
    checked_at: str


class RepoRow(_RepoRowBase, total=False):
    """One cached lookup. Repository fields are present when status is ok."""

    error: str
    nameWithOwner: str
    isArchived: bool
    archivedAt: str | None
    pushedAt: str | None
    isDisabled: bool
    isFork: bool
    stargazerCount: int


class TransientError(Exception):
    """The request failed in a way that may succeed if retried or split."""


def build_query(repos: list[str]) -> str:
    """Build one GraphQL document with an alias per owner/repo."""
    parts = ["query {", "  rateLimit { cost remaining resetAt }"]
    for i, repo in enumerate(repos):
        if not _SAFE.match(repo):
            raise ValueError("unsafe repo name %r" % repo)
        owner, name = repo.split("/", 1)
        parts.append('  r%d: repository(owner: "%s", name: "%s") { %s }' % (i, owner, name, FIELDS))
    parts.append("}")
    return "\n".join(parts)


def _alias_errors(payload: dict[str, Any]) -> dict[str, str]:
    """Map alias -> error type from a GraphQL `errors` list."""
    out: dict[str, str] = {}
    errors = payload.get("errors")
    if not isinstance(errors, list):
        return out
    for err in errors:
        if not isinstance(err, dict):
            continue
        path = err.get("path")
        if isinstance(path, list) and path and isinstance(path[0], str):
            etype = err.get("type")
            out[path[0]] = etype if isinstance(etype, str) else str(err.get("message", "error"))
    return out


def parse_response(repos: list[str], payload: dict[str, Any], checked_at: str) -> list[RepoRow]:
    """Turn a GraphQL response into one row per queried repo.

    Rows whose status is "error" are retried on the next run."""
    data = payload.get("data")
    if not isinstance(data, dict):
        data = {}
    errors = _alias_errors(payload)
    rows: list[RepoRow] = []
    for i, repo in enumerate(repos):
        alias = "r%d" % i
        node = data.get(alias)
        row: RepoRow = {"query": repo, "checked_at": checked_at, "status": "error"}
        if isinstance(node, dict) and isinstance(node.get("nameWithOwner"), str):
            row["status"] = "ok"
            row["nameWithOwner"] = node["nameWithOwner"]
            row["isArchived"] = bool(node.get("isArchived"))
            row["archivedAt"] = node.get("archivedAt") if isinstance(node.get("archivedAt"), str) else None
            row["pushedAt"] = node.get("pushedAt") if isinstance(node.get("pushedAt"), str) else None
            row["isDisabled"] = bool(node.get("isDisabled"))
            row["isFork"] = bool(node.get("isFork"))
            stars = node.get("stargazerCount")
            row["stargazerCount"] = stars if isinstance(stars, int) else 0
        elif errors.get(alias) == "NOT_FOUND":
            row["status"] = "not_found"
        else:
            row["error"] = errors.get(alias, "missing")
        rows.append(row)
    return rows


class Response(Protocol):
    status: int
    headers: Any

    def read(self) -> bytes: ...

    def __enter__(self) -> Response: ...

    def __exit__(self, *args: object) -> None: ...


Transport = Callable[[urllib.request.Request, float], Response]


def _urlopen(req: urllib.request.Request, timeout: float) -> Response:
    resp: Response = urllib.request.urlopen(req, timeout=timeout)
    return resp


class Client:
    """Sequential GraphQL client with backoff for secondary rate limits."""

    def __init__(self, token: str, transport: Transport = _urlopen,
                 sleep: Callable[[float], None] = time.sleep, max_attempts: int = 6) -> None:
        if not token:
            raise RuntimeError("no GitHub token: set GH_TOKEN")
        self.token = token
        self.transport = transport
        self.sleep = sleep
        self.max_attempts = max_attempts

    def post(self, query: str) -> dict[str, Any]:
        body = json.dumps({"query": query}).encode()
        delay = 60.0
        for attempt in range(1, self.max_attempts + 1):
            req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
                "Authorization": "bearer " + self.token,
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            })
            try:
                with self.transport(req, 90) as r:
                    payload = json.loads(r.read().decode("utf-8"))
                    remaining = r.headers.get("x-ratelimit-remaining")
                    reset = r.headers.get("x-ratelimit-reset")
            except urllib.error.HTTPError as e:
                retry_after = e.headers.get("retry-after") if e.headers is not None else None
                e.close()
                if e.code in (403, 429):
                    if retry_after and retry_after.isdigit():
                        wait = float(retry_after)
                    else:
                        wait, delay = delay, min(delay * 2, 900)
                    log("github: HTTP %d (rate limited); sleeping %ds" % (e.code, wait))
                    self.sleep(wait)
                    continue
                if e.code in (500, 502, 503, 504):
                    # Usually a server-side timeout on a heavy batch: let the
                    # caller split it after one quick retry.
                    if attempt >= 2:
                        raise TransientError("HTTP %d" % e.code) from e
                    log("github: HTTP %d; retrying in 15s" % e.code)
                    self.sleep(15)
                    continue
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if attempt >= 3:
                    raise TransientError(str(e)) from e
                log("github: network error %s; retrying in 20s" % e)
                self.sleep(20)
                continue
            if not isinstance(payload, dict):
                raise TransientError("unexpected payload")
            if not isinstance(payload.get("data"), dict):
                # Whole-request failure delivered with HTTP 200.
                types = {e.get("type") for e in payload.get("errors") or [] if isinstance(e, dict)}
                if "RATE_LIMITED" in types:
                    log("github: RATE_LIMITED; sleeping %ds" % delay)
                    self.sleep(delay)
                    delay = min(delay * 2, 900)
                    continue
                raise TransientError("no data in response: %s" % sorted(str(t) for t in types))
            if remaining is not None and reset is not None and int(remaining) < 50:
                wait = max(0, int(reset) - int(time.time())) + 5
                log("github: primary rate limit low (%s left); sleeping %ds" % (remaining, wait))
                self.sleep(wait)
            return payload
        raise TransientError("giving up after %d attempts" % self.max_attempts)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(repos: Iterable[str], client: Client, batch: int = 100, pause: float = 1.0,
            on_rows: Callable[[list[RepoRow]], None] | None = None) -> list[RepoRow]:
    """Resolve each repo, sequentially, in batches.

    A batch that keeps failing is split in half, so one bad lookup cannot
    poison 99 good ones."""
    todo = sorted(set(repos), key=str.lower)
    queue = [todo[i:i + batch] for i in range(0, len(todo), batch)]
    out: list[RepoRow] = []
    done = 0
    while queue:
        chunk = queue.pop(0)
        try:
            payload = client.post(build_query(chunk))
        except TransientError as e:
            if len(chunk) > 1:
                half = len(chunk) // 2
                log("github: batch of %d failed (%s); splitting" % (len(chunk), e))
                queue[0:0] = [chunk[:half], chunk[half:]]
                continue
            payload = {"errors": [{"path": ["r0"], "type": "REQUEST_FAILED"}]}
        rows = parse_response(chunk, payload, now_utc())
        out.extend(rows)
        if on_rows is not None:
            on_rows(rows)
        done += len(chunk)
        data = payload.get("data")
        rl = data.get("rateLimit") if isinstance(data, dict) else None
        left = rl.get("remaining") if isinstance(rl, dict) else None
        log("github: %d/%d resolved (rate limit remaining %s)" % (done, len(todo), left))
        if pause and queue:
            client.sleep(pause)
    return out


class Cache:
    """Append-only JSONL cache of RepoRow, keyed case-insensitively."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.rows: dict[str, RepoRow] = {}
        if os.path.exists(path):
            for row in iter_jsonl(path):
                if isinstance(row, dict) and isinstance(row.get("query"), str):
                    self.rows[row["query"].lower()] = row  # type: ignore[assignment]

    def get(self, repo: str) -> RepoRow | None:
        return self.rows.get(repo.lower())

    def needs_lookup(self, repo: str, max_age_days: float | None) -> bool:
        row = self.get(repo)
        if row is None or row.get("status") == "error":
            return True
        if max_age_days is None:
            return False
        checked = row.get("checked_at")
        if not checked:
            return True
        age = datetime.now(timezone.utc) - datetime.strptime(checked, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
        return age.total_seconds() > max_age_days * 86400

    def add(self, rows: list[RepoRow]) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, sort_keys=True) + "\n")
                self.rows[row["query"].lower()] = row
