# upstreamwatch results

GitHub status checked 2026-11-28 to 2026-11-28 (UTC). Age thresholds are measured from **2026-11-28**.

Distribution metadata:

- **Debian sid**: Debian sid, main, Sources (Extra-Source-Only entries skipped); fetched 2026-11-28T05:43:36Z; https://deb.debian.org/debian/dists/sid/main/source/Sources.xz, https://deb.debian.org/debian/dists/sid/main/binary-amd64/Packages.xz
- **Fedora Rawhide**: Fedora Rawhide, Everything, source repodata; fetched 2026-11-28T05:43:42Z; https://dl.fedoraproject.org/pub/fedora/linux/development/rawhide/Everything/source/tree/repodata/a71e16f788b6ada078f94d07568f8430f0e7ab979cdc85d51c324f6501f13bf7-primary.xml.zst
- **Arch**: Arch Linux core + extra sync databases, one row per pkgbase; fetched 2026-11-28T05:44:12Z; https://geo.mirror.pkgbuild.com/core/os/x86_64/core.db, https://geo.mirror.pkgbuild.com/extra/os/x86_64/extra.db
- **Tumbleweed**: openSUSE Tumbleweed, repo/src-oss repodata; fetched 2026-11-28T05:44:15Z; https://download.opensuse.org/tumbleweed/repo/src-oss/repodata/daf36d4a9ba02d4266de9776d8fdcde0e70426fff2d7ffd90aa72ed82041e39fab0b77f4497e612fe1af4b5b0b1fcaae405a5e4290b8970fc7c797d05ad14975-primary.xml.zst
- **Alpine edge**: Alpine edge, main + community APKINDEX, one row per origin; fetched 2026-11-28T05:49:09Z; https://dl-cdn.alpinelinux.org/alpine/edge/main/x86_64/APKINDEX.tar.gz, https://dl-cdn.alpinelinux.org/alpine/edge/community/x86_64/APKINDEX.tar.gz

A package counts as having a GitHub upstream when its homepage field (Debian `Homepage`, RPM `<url>`, Arch `%URL%`, Alpine `U:`) names a github.com repository, or a `<owner>.github.io/<repo>` project page whose repository exists. Percentages below the first three rows are of packages with a GitHub upstream. "Dormant" excludes archived repositories and uses `pushedAt` (last push to any branch).

## Per distribution

| Metric | Debian sid | Fedora Rawhide | Arch | Tumbleweed | Alpine edge |
|---|---|---|---|---|---|
| Source packages | 41,887 | 23,144 | 12,404 | 17,308 | 9,559 |
| With a homepage URL | 40,153 (95.9%) | 23,077 (99.7%) | 12,404 (100.0%) | 17,152 (99.1%) | 9,559 (100.0%) |
| With a GitHub upstream | 20,846 (49.8%) | 7,019 (30.3%) | 6,283 (50.7%) | 7,964 (46.0%) | 3,676 (38.5%) |
| Archived | 862 (4.1%) | 213 (3.0%) | 172 (2.7%) | 245 (3.1%) | 101 (2.7%) |
| Archived, as % of all source packages | 2.1% | 0.9% | 1.4% | 1.4% | 1.1% |
| Archived, distinct repositories | 842 | 210 | 168 | 234 | 97 |
| Archived, median years since archivedAt | 2.4 | 1.9 | 1.7 | 1.6 | 1.6 |
| Archived 3+ years ago | 352 | 73 | 58 | 73 | 28 |
| Deleted or private (NOT_FOUND) | 105 (0.5%) | 22 (0.3%) | 24 (0.4%) | 45 (0.6%) | 2 (0.1%) |
| Moved (renamed or transferred) | 1,218 (5.8%) | 335 (4.8%) | 325 (5.2%) | 470 (5.9%) | 141 (3.8%) |
| Not archived, no push in 3+ years | 3,333 (16.0%) | 783 (11.2%) | 530 (8.4%) | 752 (9.4%) | 328 (8.9%) |
| Not archived, no push in 5+ years | 1,731 (8.3%) | 352 (5.0%) | 216 (3.4%) | 337 (4.2%) | 130 (3.5%) |
| Archived, deleted or no push in 5+ years | 2,698 (12.9%) | 587 (8.4%) | 412 (6.6%) | 627 (7.9%) | 233 (6.3%) |
| Upstream repository is a fork | 741 | 260 | 196 | 234 | 113 |
| Disabled by GitHub | 0 | 0 | 0 | 0 | 0 |
| Mapped via github.io | 586 | 366 | 163 | 375 | 137 |
| Unresolved (API error) | 0 | 0 | 0 | 0 | 0 |

### Archived share by ecosystem

Families are assigned from source package name prefixes (`golang-`/`go-`, `node-`, `python-`/`python3-`/`py3-`, `ruby-`/`rubygem-`, `rust-`, `haskell-`/`ghc-`). Each cell: archived / packages with a GitHub upstream (share). Cells with fewer than 50 packages are left out.

| Family | Debian sid | Fedora Rawhide | Arch | Tumbleweed | Alpine edge |
|---|---|---|---|---|---|
| Go | 144 / 2,529 (5.7%) | 36 / 478 (7.5%) |  |  |  |
| Node.js | 120 / 1,621 (7.4%) |  |  |  |  |
| Python | 72 / 2,137 (3.4%) | 55 / 1,858 (3.0%) | 40 / 1,565 (2.6%) | 71 / 3,255 (2.2%) | 39 / 969 (4.0%) |
| Ruby | 64 / 1,147 (5.6%) | 10 / 267 (3.7%) | 10 / 424 (2.4%) | 15 / 259 (5.8%) | 1 / 98 (1.0%) |
| Rust | 78 / 3,295 (2.4%) |  |  |  |  |
| Haskell | 31 / 721 (4.3%) |  | 34 / 904 (3.8%) |  |  |
| everything else | 353 / 9,396 (3.8%) | 112 / 4,402 (2.5%) | 88 / 3,381 (2.6%) | 157 / 4,425 (3.5%) | 61 / 2,601 (2.3%) |

**Debian sensitivity.** Also accepting `Vcs-Browser`/`Vcs-Git` when `Homepage` is not on GitHub (these often name the packaging repository, not upstream) gives 20,975 packages with a GitHub repository (+129), 866 archived (+4), 105 deleted (+0), 1,221 moved.

## Across Debian sid, Fedora Rawhide, Arch, Tumbleweed

Repositories are matched by their current `nameWithOwner`, so renamed repositories still match.

- Distinct archived upstream repositories shipped by at least one: **1,184**
- ... shipped by exactly 1 / 2 / 3 / 4 of them: 979 / 154 / 37 / 14
- Distinct deleted upstream repositories referenced by at least one: **188** (by all four: 1)

### Archived upstreams shipped by all four (top 30 by stars)

| # | Repository | Stars | Archived | Last push | Debian sid | Fedora Rawhide | Arch | Tumbleweed |
|---|---|---|---|---|---|---|---|---|
| 1 | google/glog | 7,370 | 2025-06-30 | 2025-05-17 | google-glog | glog | google-glog | google-glog |
| 2 | TheTumultuousUnicornOfDarkness/CPU-X | 2,650 | 2026-09-27 | 2026-09-27 | cpu-x | cpu-x | cpu-x | cpu-x |
| 3 | kkos/oniguruma | 2,524 | 2025-04-24 | 2025-04-24 | libonig | oniguruma | oniguruma | oniguruma |
| 4 | xyb3rt/sxiv | 1,855 | 2023-01-16 | 2023-01-16 | sxiv | sxiv | sxiv | sxiv |
| 5 | signalapp/libsignal-protocol-c | 1,414 | 2022-02-12 | 2020-07-31 | libsignal-protocol-c | libsignal-protocol-c | libsignal-protocol-c | libsignal-protocol-c |
| 6 | erdewit/nest_asyncio | 754 | 2024-03-06 | 2024-01-31 | python-nest-asyncio | python-nest-asyncio | python-nest-asyncio | python-nest-asyncio |
| 7 | threedaymonk/text | 598 | 2026-10-18 | 2026-10-18 | ruby-text | rubygem-text | ruby-text | rubygem-text |
| 8 | mozman/svgwrite | 577 | 2024-08-19 | 2024-02-24 | svgwrite | python-svgwrite | python-svgwrite | python-svgwrite |
| 9 | AzureAD/azure-activedirectory-library-for-python | 258 | 2023-09-29 | 2026-03-27 | python-adal | python-adal | python-adal | python-adal |
| 10 | gitpython-developers/gitdb | 228 | 2026-07-26 | 2026-07-26 | python-gitdb | python-gitdb | python-gitdb | python-gitdb |
| 11 | dcantrell/pyparted | 90 | 2026-05-04 | 2026-05-04 | pyparted | pyparted | python-pyparted | python-parted |
| 12 | gitpython-developers/smmap | 75 | 2026-07-26 | 2026-07-26 | python-smmap | python-smmap | python-smmap | python-smmap |
| 13 | gsnedders/wcag-contrast-ratio | 23 | 2025-10-27 | 2022-01-12 | wcag-contrast-ratio | python-wcag-contrast-ratio | python-wcag-contrast-ratio | python-wcag-contrast-ratio |
| 14 | amandasaurus/robot-detection | 4 | 2024-06-07 | 2024-06-07 | robot-detection | python-robot-detection | python-robot-detection | python-robot-detection |

## Debian: archived or deleted upstreams by reverse dependencies

Reverse dependencies: distinct amd64 binary packages in sid main, built from other source packages, that Depend or Pre-Depend on a binary of this source. Virtual packages are not resolved, so these are lower bounds.

- Debian source packages with an archived or deleted upstream: 967; with at least one reverse dependency: 412; with 10 or more: 23.

| Source package | Upstream | State | Archived | Reverse deps |
|---|---|---|---|---|
| google-glog | google/glog | archived | 2025-06-30 | 36 |
| jaxb-api | javaee/jaxb-spec | archived | 2018-09-24 | 33 |
| servlet-api | javaee/servlet-spec | archived | 2018-06-06 | 29 |
| jaxb | javaee/jaxb-v2 | archived | 2019-02-05 | 28 |
| golang-gogoprotobuf | gogo/protobuf | archived | 2026-11-09 | 21 |
| golang-github-mitchellh-go-homedir | mitchellh/go-homedir | archived | 2024-07-22 | 20 |
| python-async-timeout | aio-libs-abandoned/async_timeout | deleted |  | 20 |
| libonig | kkos/oniguruma | archived | 2025-04-24 | 18 |
| node-codemirror-state | codemirror/state | archived | 2026-04-15 | 17 |
| backoff | litl/backoff | archived | 2025-08-08 | 13 |
| golang-github-golang-mock | golang/mock | archived | 2023-06-27 | 13 |
| golang-github-mitchellh-mapstructure | mitchellh/mapstructure | archived | 2024-07-22 | 13 |
| javabeans-activation-framework | javaee/activation | archived | 2018-09-07 | 12 |
| node-loader-utils | webpack/loader-utils | archived | 2025-12-17 | 12 |
| node-through | dominictarr/through | archived | 2018-10-31 | 12 |
| node-xtend | Raynos/xtend | archived | 2020-08-10 | 12 |
| plexus-containers | codehaus-plexus/plexus-containers | archived | 2024-12-04 | 12 |
| python-google-auth | googleapis/google-auth-library-python | archived | 2026-03-06 | 12 |
| golang-github-aws-aws-sdk-go | aws/aws-sdk-go | archived | 2025-07-31 | 11 |
| golang-github-opentracing-opentracing-go | opentracing/opentracing-go | archived | 2023-05-23 | 11 |
| http-parser | nodejs/http-parser | archived | 2022-11-06 | 11 |
| golang-github-google-btree | google/btree | archived | 2025-10-24 | 10 |
| golang-github-google-shlex | google/shlex | archived | 2022-12-29 | 10 |
| golang-go.opencensus | census-instrumentation/opencensus-go | archived | 2023-07-31 | 9 |
| libsass-python | sass/libsass-python | archived | 2025-10-24 | 9 |

## Non-GitHub homepages: liveness sample

Simple random sample of distinct homepage URLs not on GitHub, per distribution, one GET each (redirects followed, one retry after a timeout, connection error or 5xx). Dead = DNS failure, connection refused/reset/unreachable, timeout, or HTTP 404/410 at the end of redirects. TLS errors, 401/403/429 and 5xx are listed but not counted as dead. Parked domains that answer 200 are counted as alive, so this is a lower bound.

| Distribution | Population | Sample | Dead | Dead % (95% CI) | Dead excl. timeouts | Breakdown |
|---|---|---|---|---|---|---|
| Debian sid | 17,076 | 250 | 14 | 5.6% (3.4-9.2) | 13 (5.2%) | ok 230, dns 5, http_404 5, connection 3, tls 3, http_403 2, http_5xx 1, timeout 1 |
| Fedora Rawhide | 14,157 | 250 | 12 | 4.8% (2.8-8.2) | 12 (4.8%) | ok 231, http_404 6, dns 4, http_403 4, connection 2, http_5xx 1, http_other 1, non_http 1 |
| Arch | 5,131 | 250 | 6 | 2.4% (1.1-5.1) | 5 (2.0%) | ok 238, http_403 3, http_404 3, http_5xx 2, connection 1, dns 1, timeout 1, tls 1 |
| Tumbleweed | 7,181 | 250 | 19 | 7.6% (4.9-11.6) | 16 (6.4%) | ok 225, http_404 9, dns 4, http_403 4, connection 3, timeout 3, tls 2 |
| Alpine edge | 5,007 | 250 | 10 | 4.0% (2.2-7.2) | 7 (2.8%) | ok 234, connection 3, http_404 3, http_other 3, timeout 3, http_403 2, dns 1, tls 1 |

Pooled over all samples: 61 of 1250 dead (4.9%, 95% CI 3.8-6.2). Distinct URLs shared by several distributions were probed once and counted in each sample.

## Precision check

Random samples of distinct repositories classified as archived or deleted (union of all distributions) were re-checked through the REST API (`GET /repos/{owner}/{repo}`) and by loading the repository page on github.com without authentication, then reviewed by hand (see `verify.jsonl` and `verify-notes.tsv`).

- **Archived** (sample of 40 from 1,229 distinct repositories): 40 of 40 hand-checked findings correct (95% CI 91-100%); automated re-check agreed on 40 of 40.
  - archived, no successor named: 27; successor or new home named: 13
- **Deleted** (sample of 20 from 190 distinct repositories): 20 of 20 hand-checked findings correct (95% CI 84-100%); automated re-check agreed on 20 of 20.
  - owner exists, repository gone: 18; owner account gone: 2
