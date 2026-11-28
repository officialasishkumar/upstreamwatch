"""Download and parse distribution source-package metadata.

Every parser yields PackageRecord dicts: {"name": <source package>,
"urls": {field: url}}. The "homepage" field is the upstream URL each
distribution records (Debian Homepage, RPM <url>, Arch %URL%, Alpine U:).
Debian additionally records Vcs-Browser / Vcs-Git, which usually point at
the Debian packaging repository rather than upstream.

All parsers stream their input; none of them hold a whole decompressed
index in memory.
"""

from __future__ import annotations

import os
import re
import tarfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from typing import IO, NotRequired, TypedDict

from .net import download, fetch_bytes
from .util import log, open_decompressed, open_text_lines

DEBIAN_MIRROR = "https://deb.debian.org/debian"
FEDORA_SRC = "https://dl.fedoraproject.org/pub/fedora/linux/development/rawhide/Everything/source/tree"
OPENSUSE_SRC = "https://download.opensuse.org/tumbleweed/repo/src-oss"
ARCH_MIRROR = "https://geo.mirror.pkgbuild.com"
ALPINE_MIRROR = "https://dl-cdn.alpinelinux.org/alpine/edge"

CORE_DISTROS = ("debian", "fedora", "arch", "opensuse")
DISTROS = CORE_DISTROS + ("alpine",)
LABELS = {
    "debian": "Debian sid",
    "fedora": "Fedora Rawhide",
    "arch": "Arch",
    "opensuse": "Tumbleweed",
    "alpine": "Alpine edge",
}
SCOPES = {
    "debian": "Debian sid, main, Sources (Extra-Source-Only entries skipped)",
    "fedora": "Fedora Rawhide, Everything, source repodata",
    "arch": "Arch Linux core + extra sync databases, one row per pkgbase",
    "opensuse": "openSUSE Tumbleweed, repo/src-oss repodata",
    "alpine": "Alpine edge, main + community APKINDEX, one row per origin",
}


class PackageRecord(TypedDict):
    name: str
    urls: dict[str, str]
    rdeps: NotRequired[int]


class SourceFile(TypedDict):
    url: str
    sha256: str
    file: str


class FetchMeta(TypedDict):
    distro: str
    fetched_at: str
    scope: str
    packages: int
    files: list[SourceFile]


# ---------------------------------------------------------------- deb822

def parse_deb822(lines: Iterable[str], keep: frozenset[str] | None = None) -> Iterator[dict[str, str]]:
    """Yield paragraphs from a Debian control-style file.

    If `keep` is given, only those fields are stored (saves memory when
    streaming large Packages files)."""
    para: dict[str, str] = {}
    last: str | None = None
    for line in lines:
        if not line.strip():
            if para:
                yield para
            para, last = {}, None
            continue
        if line[0] in " \t":
            if last is not None and last in para:
                para[last] += "\n" + line.strip()
            continue
        key, sep, value = line.partition(":")
        if not sep:
            last = None
            continue
        key = key.strip()
        if keep is not None and key not in keep:
            last = None
            continue
        last = key
        para[key] = value.strip()
    if para:
        yield para


_SOURCES_FIELDS = frozenset({"Package", "Homepage", "Vcs-Browser", "Vcs-Git", "Extra-Source-Only"})


def parse_debian_sources(lines: Iterable[str]) -> Iterator[PackageRecord]:
    seen: set[str] = set()
    for p in parse_deb822(lines, _SOURCES_FIELDS):
        name = p.get("Package")
        if not name or name in seen:
            continue
        # Kept only to satisfy Built-Using; not a shipped source package.
        if p.get("Extra-Source-Only", "").lower() == "yes":
            continue
        seen.add(name)
        urls: dict[str, str] = {}
        for field, key in (("Homepage", "homepage"), ("Vcs-Browser", "vcs_browser"), ("Vcs-Git", "vcs_git")):
            value = p.get(field)
            if value:
                urls[key] = value
        yield {"name": name, "urls": urls}


_DEP_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9+.\-]*)")
_PACKAGES_FIELDS = frozenset({"Package", "Source", "Depends", "Pre-Depends"})


def parse_debian_packages(lines: Iterable[str]) -> Iterator[tuple[str, str, frozenset[str]]]:
    """Yield (binary, source, dependency names) from a Packages file."""
    for p in parse_deb822(lines, _PACKAGES_FIELDS):
        binary = p.get("Package")
        if not binary:
            continue
        source = (p.get("Source") or binary).split()[0]
        deps: set[str] = set()
        for field in ("Depends", "Pre-Depends"):
            for clause in p.get(field, "").split(","):
                for alt in clause.split("|"):
                    m = _DEP_NAME.match(alt)
                    if m:
                        deps.add(m.group(1))
        yield binary, source, frozenset(deps)


def debian_reverse_deps(rows: Iterable[tuple[str, str, frozenset[str]]]) -> dict[str, int]:
    """Map source package -> number of distinct binary packages built from
    *other* source packages that Depend/Pre-Depend on any of its binaries.

    Alternatives ("a | b") count for every named package. Virtual packages
    (Provides) are not resolved, so the counts are a lower bound."""
    bin2src: dict[str, str] = {}
    edges: list[tuple[str, str, frozenset[str]]] = []
    for binary, source, deps in rows:
        bin2src[binary] = source
        edges.append((binary, source, deps))
    rdeps: dict[str, set[str]] = {}
    for binary, source, deps in edges:
        for d in deps:
            src = bin2src.get(d)
            if src is not None and src != source:
                rdeps.setdefault(src, set()).add(binary)
    return {s: len(b) for s, b in rdeps.items()}


# ---------------------------------------------------------------- rpm-md

_REPO_NS = "{http://linux.duke.edu/metadata/repo}"
_COMMON_NS = "{http://linux.duke.edu/metadata/common}"


def primary_location(repomd_xml: bytes) -> str:
    root = ET.fromstring(repomd_xml)
    for data in root.findall(_REPO_NS + "data"):
        if data.get("type") == "primary":
            loc = data.find(_REPO_NS + "location")
            href = loc.get("href") if loc is not None else None
            if href:
                return href
    raise ValueError("no primary location in repomd.xml")


def parse_primary(stream: IO[bytes]) -> Iterator[PackageRecord]:
    """Stream <package> elements from an rpm-md primary.xml."""
    seen: set[str] = set()
    context = ET.iterparse(stream, events=("start", "end"))
    root: ET.Element | None = None
    for event, elem in context:
        if root is None and event == "start":
            root = elem
        if event != "end" or elem.tag != _COMMON_NS + "package":
            continue
        name = elem.findtext(_COMMON_NS + "name")
        url = (elem.findtext(_COMMON_NS + "url") or "").strip()
        elem.clear()
        if root is not None:
            root.clear()  # drop references to finished packages
        if not name or name in seen:
            continue
        seen.add(name)
        yield {"name": name, "urls": {"homepage": url} if url else {}}


# ---------------------------------------------------------------- arch

def parse_arch_desc(text: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    key: str | None = None
    for line in text.splitlines():
        if len(line) > 2 and line.startswith("%") and line.endswith("%"):
            key = line.strip("%")
            fields[key] = []
        elif line and key is not None:
            fields[key].append(line)
    return fields


def parse_arch_db(stream: IO[bytes]) -> Iterator[PackageRecord]:
    """Yield one record per pkgbase (the source package) from a sync db."""
    seen: set[str] = set()
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith("/desc"):
                continue
            fh = tar.extractfile(member)
            if fh is None:
                continue
            desc = parse_arch_desc(fh.read().decode("utf-8", "replace"))
            base_list = desc.get("BASE") or desc.get("NAME") or []
            if not base_list or base_list[0] in seen:
                continue
            base = base_list[0]
            seen.add(base)
            url_list = desc.get("URL") or []
            yield {"name": base, "urls": {"homepage": url_list[0]} if url_list else {}}


# ---------------------------------------------------------------- alpine

def parse_apkindex_text(lines: Iterable[str]) -> Iterator[PackageRecord]:
    seen: set[str] = set()
    fields: dict[str, str] = {}

    def flush() -> PackageRecord | None:
        origin = fields.get("o") or fields.get("P")
        if not origin or origin in seen:
            return None
        seen.add(origin)
        url = fields.get("U")
        return {"name": origin, "urls": {"homepage": url} if url else {}}

    for line in lines:
        if not line.strip():
            rec = flush()
            if rec:
                yield rec
            fields = {}
        elif len(line) > 2 and line[1] == ":":
            fields[line[0]] = line[2:]
    rec = flush()
    if rec:
        yield rec


def parse_apkindex(stream: IO[bytes]) -> Iterator[PackageRecord]:
    """Yield one record per origin (source aport) from APKINDEX.tar.gz
    (already decompressed)."""
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            if member.name != "APKINDEX":
                continue
            fh = tar.extractfile(member)
            if fh is None:
                break
            text = fh.read().decode("utf-8", "replace")
            yield from parse_apkindex_text(text.splitlines())
            break


# ---------------------------------------------------------------- fetch

def _merge(target: list[PackageRecord], seen: set[str], records: Iterable[PackageRecord]) -> None:
    for r in records:
        if r["name"] not in seen:
            seen.add(r["name"])
            target.append(r)


def _get(url: str, dest: str, files: list[SourceFile]) -> str:
    sha = download(url, dest)
    files.append({"url": url, "sha256": sha, "file": os.path.basename(dest)})
    return dest


def fetch(distro: str, raw_dir: str) -> tuple[list[PackageRecord], FetchMeta]:
    """Download metadata for `distro` into raw_dir/<distro> and parse it."""
    d = os.path.join(raw_dir, distro)
    files: list[SourceFile] = []
    records: list[PackageRecord] = []
    seen: set[str] = set()
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if distro == "debian":
        src = _get(DEBIAN_MIRROR + "/dists/sid/main/source/Sources.xz", os.path.join(d, "Sources.xz"), files)
        with open_text_lines(src) as lines:
            _merge(records, seen, parse_debian_sources(lines))
        pk = _get(DEBIAN_MIRROR + "/dists/sid/main/binary-amd64/Packages.xz", os.path.join(d, "Packages.xz"), files)
        with open_text_lines(pk) as lines:
            rdeps = debian_reverse_deps(parse_debian_packages(lines))
        for r in records:
            r["rdeps"] = rdeps.get(r["name"], 0)
    elif distro in ("fedora", "opensuse"):
        base = FEDORA_SRC if distro == "fedora" else OPENSUSE_SRC
        href = primary_location(fetch_bytes(base + "/repodata/repomd.xml"))
        path = _get(base + "/" + href, os.path.join(d, "primary" + _suffix(href)), files)
        with open_decompressed(path) as stream:
            _merge(records, seen, parse_primary(stream))
    elif distro == "arch":
        for repo in ("core", "extra"):
            path = _get("%s/%s/os/x86_64/%s.db" % (ARCH_MIRROR, repo, repo), os.path.join(d, repo + ".db"), files)
            with open_decompressed(path) as stream:
                _merge(records, seen, parse_arch_db(stream))
    elif distro == "alpine":
        for repo in ("main", "community"):
            path = _get("%s/%s/x86_64/APKINDEX.tar.gz" % (ALPINE_MIRROR, repo),
                        os.path.join(d, repo + "-APKINDEX.tar.gz"), files)
            with open_decompressed(path) as stream:
                _merge(records, seen, parse_apkindex(stream))
    else:
        raise ValueError("unknown distro %r" % distro)
    records.sort(key=lambda r: r["name"])
    log("%s: %d source packages" % (distro, len(records)))
    meta: FetchMeta = {"distro": distro, "fetched_at": fetched_at, "scope": SCOPES[distro],
                       "packages": len(records), "files": files}
    return records, meta


def _suffix(href: str) -> str:
    for ext in (".xml.zst", ".xml.xz", ".xml.gz", ".xml"):
        if href.endswith(ext):
            return ext
    return ".xml"
