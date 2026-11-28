"""Shared helpers: logging, streaming decompression, JSONL files."""

from __future__ import annotations

import gzip
import io
import json
import lzma
import os
import shutil
import subprocess
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import IO, Any, cast

XZ_MAGIC = b"\xfd7zXZ\x00"
GZIP_MAGIC = b"\x1f\x8b"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _zstd_module() -> Any:
    """Return compression.zstd if this Python was built with it, else None."""
    try:
        from compression import zstd  # type: ignore[import-not-found, unused-ignore]
    except ImportError:
        return None
    return zstd


def _zstd_stream(path: str) -> Iterator[IO[bytes]]:
    """Yield a decompressed zstd stream.

    Uses compression.zstd (Python 3.14 built with libzstd) if present,
    otherwise pipes through the zstd command-line tool. Never reads the
    whole file into memory."""
    zstd = _zstd_module()
    if zstd is not None:
        with zstd.open(path, "rb") as f:
            yield cast(IO[bytes], f)
        return
    exe = shutil.which("zstd")
    if exe is None:
        raise RuntimeError("zstd support needed: Python built with zstd, or the zstd tool on PATH")
    proc = subprocess.Popen([exe, "-dc", "--", path], stdout=subprocess.PIPE)
    assert proc.stdout is not None
    try:
        yield proc.stdout
    finally:
        proc.stdout.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError("zstd exited with status %d for %s" % (rc, path))


@contextmanager
def open_decompressed(path: str) -> Iterator[IO[bytes]]:
    """Open a .xz/.gz/.zst/plain file as a decompressed byte stream.

    The format is detected from the magic bytes, not the file name."""
    with open(path, "rb") as f:
        magic = f.read(6)
    if magic.startswith(XZ_MAGIC):
        with lzma.open(path, "rb") as xf:
            yield xf
    elif magic.startswith(GZIP_MAGIC):
        with gzip.open(path, "rb") as gf:
            yield cast(IO[bytes], gf)
    elif magic.startswith(ZSTD_MAGIC):
        yield from _zstd_stream(path)
    else:
        with open(path, "rb") as pf:
            yield pf


@contextmanager
def open_text_lines(path: str) -> Iterator[Iterator[str]]:
    """Iterate decoded lines of a possibly compressed text file."""
    with open_decompressed(path) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        yield (line.rstrip("\r\n") for line in text)


def write_jsonl(path: str, rows: Iterable[Any]) -> int:
    """Write rows as JSON lines (gzip if the name ends in .gz), atomically."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    n = 0
    if path.endswith(".gz"):
        # mtime=0 keeps the output byte-identical across runs with equal input.
        with open(tmp, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
            with io.TextIOWrapper(gz, encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row, sort_keys=True) + "\n")
                    n += 1
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, sort_keys=True) + "\n")
                n += 1
    os.replace(tmp, path)
    return n


def iter_jsonl(path: str) -> Iterator[Any]:
    """Stream rows from a JSON-lines file (gzip if the name ends in .gz)."""
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    else:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def read_json(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)
