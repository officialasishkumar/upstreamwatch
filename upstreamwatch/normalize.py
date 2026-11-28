"""Map package homepage / VCS URLs to a GitHub owner/repo.

Only mappings that are unambiguous are returned:

* github.com/<owner>/<repo>[/...]   (any scheme, www., .git suffix, scp-style)
* raw.githubusercontent.com, codeload.github.com, api.github.com/repos/...
* <owner>.github.io/<repo>[/...]    (GitHub Pages project site; kind "pages")

A bare <owner>.github.io (user site), gist.github.com, organisation pages
(github.com/<owner>) and GitHub's own reserved paths are rejected.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

# First path segments on github.com that are not user/org names.
RESERVED = frozenset({
    "about", "apps", "blog", "collections", "contact", "customer-stories",
    "enterprise", "events", "explore", "features", "issues", "login",
    "marketplace", "new", "notifications", "orgs", "organizations",
    "pricing", "pulls", "readme", "search", "security", "settings", "site",
    "sponsors", "team", "topics", "trending", "users", "join", "logout",
    "codespaces", "copilot", "solutions", "resources", "github-copilot",
    "downloads", "account", "dashboard", "home", "nonprofit", "mobile",
    "premium-support", "git-guides", "open-source", "readme", "stars",
})

_OWNER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,38}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_SCP_RE = re.compile(r"^(?:[\w.-]+@)?(github\.com):(.+)$", re.I)
_TRAILING = ".,;:)]}>'\""


def _clean_repo(name: str) -> str | None:
    name = name.strip().rstrip(_TRAILING)
    if name.lower().endswith(".git"):
        name = name[:-4]
    if name in ("", ".", "..") or not _REPO_RE.match(name):
        return None
    return name


def _pair(owner: str, repo: str | None) -> str | None:
    if not owner or owner.lower() in RESERVED or not _OWNER_RE.match(owner):
        return None
    repo = _clean_repo(repo or "")
    if repo is None:
        return None
    return "%s/%s" % (owner, repo)


def github_repo(raw: str | None) -> tuple[str, str] | None:
    """Return (owner/repo, kind) or None. kind is "github" or "pages"."""
    if raw is None or not raw.strip():
        return None
    # Debian Vcs-Git can carry " -b branch" / " [subdir]" suffixes.
    url: str = raw.strip().split()[0].strip("<>")
    m = _SCP_RE.match(url)
    if m:
        url = "https://github.com/" + m.group(2)
    if "://" not in url:
        url = "https://" + url
    url = re.sub(r"^git\+", "", url, flags=re.I)
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:  # e.g. malformed IPv6 netloc
        return None
    if parts.scheme.lower() not in ("http", "https", "git", "ssh"):
        return None
    if host.startswith("www."):
        host = host[4:]
    segs = [s for s in parts.path.split("/") if s]

    if host in ("github.com", "raw.githubusercontent.com", "codeload.github.com"):
        if len(segs) < 2:
            return None
        p = _pair(segs[0], segs[1])
        return (p, "github") if p else None
    if host == "api.github.com":
        if len(segs) >= 3 and segs[0] == "repos":
            p = _pair(segs[1], segs[2])
            return (p, "github") if p else None
        return None
    if host.endswith(".github.io"):
        owner = host[: -len(".github.io")]
        if not owner or "." in owner or not segs:
            return None
        first = segs[0]
        if re.search(r"\.(html?|php|txt|xml|pdf)$", first, re.I):
            return None
        p = _pair(owner, first)
        return (p, "pages") if p else None
    return None


def repo_key(repo: str) -> str:
    """Case-insensitive key for an owner/repo string."""
    return repo.lower()


PRIMARY_FIELDS = ("homepage",)
VCS_FIELDS = ("vcs_browser", "vcs_git")


def map_package(urls: dict[str, str], use_vcs: bool = False) -> tuple[str, str, str] | None:
    """Return (owner/repo, kind, field) for a package's URL fields, or None.

    The cross-distro comparison uses only the upstream homepage field, which
    every distribution records. Debian's Vcs-* fields mostly describe the
    Debian packaging repository, so they are used only for a sensitivity
    figure (use_vcs=True: homepage first, then Vcs-Browser, then Vcs-Git)."""
    fields = PRIMARY_FIELDS + (VCS_FIELDS if use_vcs else ())
    for field in fields:
        hit = github_repo(urls.get(field))
        if hit:
            return hit[0], hit[1], field
    return None


def is_github_host(url: str) -> bool:
    """True if the URL points anywhere on github.com / github.io."""
    try:
        host = (urlsplit(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return False
    return host == "github.com" or host.endswith(".github.com") or host.endswith(".github.io") \
        or host == "githubusercontent.com" or host.endswith(".githubusercontent.com")
