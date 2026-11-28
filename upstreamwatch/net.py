"""HTTP helpers: file downloads and homepage liveness probes.

Everything here is read-only (GET requests). Liveness probes classify a
URL into one coarse class so that results can be counted and compared.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import socket
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from .util import log

USER_AGENT = "upstreamwatch/0.2 (+distribution upstream census; read-only)"

# Classes counted as "dead" in the liveness estimate. Everything else
# (ok, redirect loops, TLS problems, 403, 5xx, other) is reported but not
# counted, because a site behind a bot filter or with an expired
# certificate is not the same thing as a site that is gone.
DEAD_CLASSES = frozenset({"dns", "connection", "timeout", "http_404", "http_410"})
TRANSIENT_CLASSES = frozenset({"connection", "timeout", "http_5xx"})


def download(url: str, dest: str, timeout: float = 120, retries: int = 3) -> str:
    """Download url to dest atomically, streaming to disk. Returns sha256."""
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    tmp = dest + ".part"
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            h = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    h.update(chunk)
                    f.write(chunk)
            os.replace(tmp, dest)
            return h.hexdigest()
        except (urllib.error.URLError, OSError) as e:
            last = e
            log("download failed (%s): %s" % (url, e))
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("could not download %s: %s" % (url, last))


def fetch_bytes(url: str, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data: bytes = r.read()
        return data


def copy_file(src: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    shutil.copyfile(src, dest)


class Probe(TypedDict):
    url: str
    cls: str
    status: int | None
    final_url: str | None
    detail: str


def _is_dns_error(reason: object) -> bool:
    return isinstance(reason, socket.gaierror)


def classify_exception(exc: BaseException) -> tuple[str, str]:
    """Map an exception raised by urlopen to (class, detail)."""
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code == 404:
            return "http_404", "404"
        if code == 410:
            return "http_410", "410"
        if code in (401, 403, 429):
            return "http_403", str(code)
        if 500 <= code <= 599:
            return "http_5xx", str(code)
        if 300 <= code <= 399:
            return "redirect", str(code)
        return "http_other", str(code)
    reason: object = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if _is_dns_error(reason):
        return "dns", str(reason)
    if isinstance(reason, ssl.SSLError | ssl.CertificateError):
        return "tls", type(reason).__name__
    if isinstance(reason, TimeoutError | socket.timeout):
        return "timeout", "timeout"
    if isinstance(reason, ConnectionError):
        return "connection", type(reason).__name__
    if isinstance(reason, OSError):
        # e.g. "No route to host", "Network is unreachable"
        return "connection", "%s %s" % (type(reason).__name__, reason)
    if isinstance(exc, ValueError):
        return "bad_url", str(exc)
    return "other", "%s %s" % (type(exc).__name__, exc)


Opener = Callable[[urllib.request.Request, float], object]


def probe_once(url: str, timeout: float = 20) -> Probe:
    """GET url (following redirects), read at most 4 KiB, classify."""
    if not url.lower().startswith(("http://", "https://")):
        return {"url": url, "cls": "non_http", "status": None, "final_url": None, "detail": ""}
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(4096)
            status = int(r.status)
            return {"url": url, "cls": "ok", "status": status, "final_url": r.geturl(), "detail": ""}
    except urllib.error.HTTPError as e:
        cls, detail = classify_exception(e)
        return {"url": url, "cls": cls, "status": e.code, "final_url": e.geturl(), "detail": detail}
    except Exception as e:  # classify every failure; nothing is retried here
        cls, detail = classify_exception(e)
        return {"url": url, "cls": cls, "status": None, "final_url": None, "detail": detail[:200]}


def probe(url: str, timeout: float = 20, retry_delay: float = 10,
          probe_fn: Callable[[str, float], Probe] = probe_once,
          sleep: Callable[[float], None] = time.sleep) -> Probe:
    """Probe with one retry for transient failures (timeouts, resets, 5xx)."""
    first = probe_fn(url, timeout)
    if first["cls"] not in TRANSIENT_CLASSES:
        return first
    sleep(retry_delay)
    second = probe_fn(url, timeout * 1.5)
    return second


def probe_many(urls: list[str], workers: int = 6, timeout: float = 20) -> dict[str, Probe]:
    """Probe distinct URLs with a small thread pool."""
    out: dict[str, Probe] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, res in enumerate(pool.map(lambda u: probe(u, timeout), urls), 1):
            out[res["url"]] = res
            if i % 100 == 0:
                log("liveness: %d/%d probed" % (i, len(urls)))
    return out
