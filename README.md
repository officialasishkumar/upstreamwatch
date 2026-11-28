# upstreamwatch

How many packages that Linux distributions ship come from upstream projects
whose GitHub repository is archived, deleted, moved or dormant? And how does
that compare across Debian, Fedora, Arch and openSUSE Tumbleweed?

`upstreamwatch` answers this from public metadata. It reads each
distribution's source package index, maps the recorded upstream URL to a
GitHub `owner/repo`, asks the GitHub GraphQL API about every repository, and
writes a dated report. Python 3.11+ standard library only; no third-party
packages.

## Results (snapshot of 2026-11-28)

Full tables: [`results/RESULTS.md`](results/RESULTS.md). Machine-readable:
[`results/summary.json`](results/summary.json), per-package rows in
[`results/package-status.csv.gz`](results/package-status.csv.gz).

Percentages from "Archived" down are of packages with a GitHub upstream.

| | Debian sid | Fedora Rawhide | Arch (core+extra) | Tumbleweed | Alpine edge |
|---|---|---|---|---|---|
| Source packages | 41,887 | 23,144 | 12,404 | 17,308 | 9,559 |
| With a GitHub upstream | 20,846 (49.8%) | 7,019 (30.3%) | 6,283 (50.7%) | 7,964 (46.0%) | 3,676 (38.5%) |
| Archived | 862 (4.1%) | 213 (3.0%) | 172 (2.7%) | 245 (3.1%) | 101 (2.7%) |
| Median years since archived | 2.4 | 1.9 | 1.7 | 1.6 | 1.6 |
| Deleted or private | 105 (0.5%) | 22 (0.3%) | 24 (0.4%) | 45 (0.6%) | 2 (0.1%) |
| Moved (renamed/transferred) | 1,218 (5.8%) | 335 (4.8%) | 325 (5.2%) | 470 (5.9%) | 141 (3.8%) |
| Not archived, no push in 3+ years | 3,333 (16.0%) | 783 (11.2%) | 530 (8.4%) | 752 (9.4%) | 328 (8.9%) |
| Not archived, no push in 5+ years | 1,731 (8.3%) | 352 (5.0%) | 216 (3.4%) | 337 (4.2%) | 130 (3.5%) |
| Archived, deleted or 5+ years without a push | 2,698 (12.9%) | 587 (8.4%) | 412 (6.6%) | 627 (7.9%) | 233 (6.3%) |

Across the four main distributions:

- 1,184 distinct archived GitHub repositories are shipped by at least one of
  them; 979 by exactly one, 14 by all four. The most-starred archived upstreams
  shipped by all four are google/glog, CPU-X, oniguruma, sxiv and
  libsignal-protocol-c.
- 188 distinct upstream repositories referenced by package metadata no longer
  resolve on GitHub (deleted, made private, or the owner account is gone).
- Debian's higher archived share comes largely from how it packages language
  libraries: one source package per Go or Node.js module. 5.7% of Debian's Go
  packages and 7.4% of its Node.js packages have an archived upstream; for Python
  the five distributions sit between 2.2% and 4.0%.
- In Debian, 967 source packages have an archived or deleted upstream; 412 of
  them have at least one reverse dependency, 23 have ten or more (google-glog 36,
  jaxb-api 33, servlet-api 29).
- Homepages not on GitHub, random sample of 250 per distribution: 61 of 1,250
  probed URLs were dead (4.9%, 95% CI 3.8-6.2%): DNS failure, connection
  failure, timeout, or HTTP 404/410.

Precision check: a random sample of 40 repositories classified as archived and
20 classified as deleted was re-checked by hand through the REST API and the
public repository page. 40 of 40 archived and 20 of 20 deleted findings were
correct. Of the 40 archived repositories, 13 name a successor or new home in
their README or description, so "archived" often means "moved on" rather than
"abandoned"; the distribution metadata still points at the old repository.

## Method

1. **Fetch** (`upstreamwatch fetch`). Download and stream-parse:
   - Debian sid `main/source/Sources.xz` (`Homepage`, `Vcs-Browser`, `Vcs-Git`;
     `Extra-Source-Only` entries skipped) and `main/binary-amd64/Packages.xz`
     (for reverse dependencies) from deb.debian.org.
   - Fedora Rawhide `Everything/source/tree` repodata `primary.xml` (`<url>`).
   - Arch Linux `core.db` and `extra.db` (`%URL%`, one row per `%BASE%`).
   - openSUSE Tumbleweed `repo/src-oss` repodata `primary.xml` (`<url>`).
   - Alpine edge `main` and `community` `APKINDEX` (`U:`, one row per origin).

   One row per source package. The URLs and SHA-256 of every file used are in
   `results/packages/<distro>.meta.json`; the parsed rows are in
   `results/packages/<distro>.jsonl.gz`.

2. **Normalise.** `upstreamwatch/normalize.py` maps a URL to `owner/repo` for
   `github.com/<owner>/<repo>[/...]` (any scheme, `www.`, `.git`, scp-style
   `git@github.com:`), `raw.githubusercontent.com`, `codeload.github.com`,
   `api.github.com/repos/...`, and `<owner>.github.io/<repo>/` project pages.
   Organisation pages (`github.com/<owner>`), user sites (`<owner>.github.io/`),
   gists and GitHub's reserved paths are rejected. The cross-distribution
   comparison uses the homepage field only, because every distribution has it;
   Debian's `Vcs-*` fields mostly name the Debian packaging repository and are
   used only for a sensitivity figure (it adds 129 packages and 4 archived).

3. **Resolve** (`upstreamwatch resolve`). Each distinct repository is looked up
   with the GitHub GraphQL API, 100 aliased `repository(owner, name)` queries
   per request, one request at a time with a one-second pause. Fields:
   `nameWithOwner isArchived archivedAt pushedAt isDisabled isFork
   stargazerCount`. GraphQL follows renames and transfers, so a different
   `nameWithOwner` means *moved*; a `NOT_FOUND` error means *deleted* (or
   private). A `github.io` guess that does not resolve is not counted as
   deleted; the package is treated as having no GitHub upstream. 403/429 and
   `RATE_LIMITED` responses back off (honouring `Retry-After`); a batch that
   keeps failing with 5xx is split in half. Responses are cached in
   `data/cache/github.jsonl`, so reruns only query what is missing.
   29,002 repositories were resolved with zero errors.

4. **Classify** (`upstreamwatch report`). Per package: *archived*
   (`isArchived`), *deleted* (`NOT_FOUND`), *moved*, and for non-archived
   repositories *dormant* when `pushedAt` is more than 3 or 5 years
   (1,096 / 1,826 days) before the snapshot date. Cross-distribution matching
   uses the current `nameWithOwner`.

5. **Liveness sample** (`upstreamwatch liveness`). For each distribution, a
   seeded simple random sample of 250 distinct non-GitHub homepage URLs, one GET
   each (redirects followed, first 4 KiB read, one retry after a timeout,
   connection error or 5xx). Dead = DNS failure, connection failure, timeout,
   or 404/410. 401/403/429, TLS errors and 5xx are reported separately.

6. **Precision check** (`upstreamwatch verify`). A seeded random sample of 40
   distinct archived and 20 distinct deleted repositories (from all five
   distributions) is re-checked through the REST API with authentication and
   the github.com page without authentication (archived banner present; 404
   for deleted). Each row was then reviewed by hand; verdicts and notes are in
   `results/verify-notes.tsv`.

## Limits

- **Only what the metadata says.** A package counts as GitHub-hosted when its
  homepage field names a GitHub repository. Conventions differ: Fedora points
  most Rust crates at crates.io and Perl modules at metacpan, so its GitHub
  share (30%) is lower for reasons unrelated to upstream health. Compare the
  rates among GitHub-mapped packages, not the GitHub shares.
- **Archived is not abandoned.** 13 of the 40 sampled archived repositories
  name a successor or new location. In such cases the package may already be
  built from the new location and only the homepage is stale. Either way the
  metadata is out of date, but the risk differs.
- **Not archived is not maintained.** `pushedAt` changes on a push to any
  branch, including bot branches, so the dormant counts are conservative. A
  GitHub mirror that stopped syncing while development continues elsewhere
  looks dormant.
- **Deleted includes private.** `NOT_FOUND` covers deleted repositories,
  private ones, and renamed owners whose redirect was lost. A private
  repository that the token can read would count as existing; that is unlikely
  for repositories named in distribution metadata.
- **Packaging granularity differs.** Debian ships one source package per Go,
  Node.js or Rust library; Arch rows are `pkgbase`; the same upstream can count
  several times in one distribution. Distinct repository counts are reported
  next to package counts.
- **Scope.** Debian main only (no contrib/non-free), Fedora Everything, Arch
  core+extra (no AUR), Tumbleweed `src-oss`, Alpine main+community. Reverse
  dependencies are Debian amd64 `Depends`/`Pre-Depends` only, without virtual
  packages, so they are lower bounds.
- **One snapshot, one vantage point.** All data was collected on 2026-11-28
  from a single network. The liveness sample is small (250 per distribution),
  timeouts are noisy (a host that timed out was reachable later), and parked
  domains that answer 200 count as alive.
- **The precision check verifies the classification**, i.e. that GitHub
  reports the state the census claims. It does not judge whether the software
  is still fit to ship.

## Repeat it

```sh
python3 -m upstreamwatch fetch                    # 5-10 min, ~60 MB in data/raw
GH_TOKEN=... python3 -m upstreamwatch resolve     # ~35 min for 29k repos, ~290 requests
python3 -m upstreamwatch liveness --sample 250    # ~10 min, 6 parallel requests
GH_TOKEN=... python3 -m upstreamwatch verify      # a few minutes, 60 repositories
python3 -m upstreamwatch report                   # writes results/RESULTS.md
```

Any GitHub token works; it only needs to read public repositories and is read
from the environment, never written to disk. `resolve --max-age-days N`
refreshes cached rows older than N days. `fetch --distro debian` fetches a
single distribution. Downloads and the API cache go to `data/` (not committed);
everything published goes to `results/`. Large files are streamed
(xz/gzip/zstd); measured peak resident memory was about 160 MB for
`fetch --distro debian` and 190 MB for `report`. zstd needs either a Python
built with `compression.zstd` or the `zstd` tool on `PATH`.

Tests and checks:

```sh
python3 -m unittest
mypy --strict upstreamwatch tests
```

## Layout

| Path | Contents |
|---|---|
| `upstreamwatch/distros.py` | metadata download and streaming parsers |
| `upstreamwatch/normalize.py` | URL to `owner/repo` mapping |
| `upstreamwatch/github.py` | GraphQL client, batching, backoff, cache |
| `upstreamwatch/net.py` | downloads and homepage liveness probes |
| `upstreamwatch/report.py` | metrics and Markdown rendering |
| `upstreamwatch/verify.py` | precision re-check sample |
| `results/packages/` | parsed package rows and source file metadata |
| `results/github.jsonl.gz` | GraphQL result for every referenced repository |
| `results/package-status.csv.gz` | per-package classification |
| `results/liveness.jsonl.gz` | liveness probe results |
| `results/verify.jsonl`, `results/verify-notes.tsv` | precision check |
| `TALK.md` | talk proposal based on these results |

## License

MIT, see [LICENSE](LICENSE).
