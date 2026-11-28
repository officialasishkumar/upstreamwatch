# Talk proposal

## Title

Shipping the archive: dead GitHub upstreams in Linux distributions

### Alternate titles

- 1,184 archived upstreams: Debian, Fedora, Arch and Tumbleweed
- Upstream is gone, the package is not: a cross-distro census
- Who still ships it? Archived upstreams in Linux distributions

## Abstract

Distributions keep shipping software after its upstream stops. Asish Kumar
measured how often that happens. He took the full source package lists of Debian
sid, Fedora Rawhide, Arch and openSUSE Tumbleweed, mapped each recorded homepage
to a GitHub repository, and asked the GitHub API about all 29,002 of them on one
day. Between 2.7% and 4.1% of each distribution's GitHub-hosted packages come
from an archived repository; 1,184 distinct archived repositories are shipped
by at least one of the four, and 188 referenced repositories no longer resolve.
The talk explains the method, where it is wrong (a hand-check of 60 findings
found no false positives, but a third of archived projects name a successor),
why Debian's numbers are higher, and which archived libraries have the most
reverse dependencies. The tool and raw data are MIT-licensed and a full rerun
takes about an hour.

## Benefits to the ecosystem

Package maintainers rarely get a signal when an upstream is archived or
deleted; the package keeps building and nobody looks at the homepage again.
This work turns that into a list per distribution: each package, its upstream,
when it was archived, and how many other packages depend on it. Maintainers can
use it to find packages that need a new upstream, a fork, a metadata fix or
removal. Security teams get a view of code that will not receive upstream
fixes. Comparing four distributions shows where the same dead upstream is
carried by everyone, which is where shared effort (one maintained fork,
coordinated removal) pays off most. Because the method, code and data are
public and a run takes about an hour, any distribution can repeat it on a
schedule, add its own package index, and check the numbers instead of taking them on trust.

## Short abstract

Asish Kumar checked every GitHub upstream of Debian, Fedora, Arch and
Tumbleweed on one day: 2.7-4.1% of GitHub-hosted packages come from archived
repositories, 188 upstreams are gone. Method, error rate, cross-distro overlap
and what to do about it.

## Key numbers (snapshot 2026-11-28)

- Source packages: Debian sid 41,887; Fedora Rawhide 23,144; Arch core+extra
  12,404; Tumbleweed 17,308 (plus Alpine edge 9,559 as a fifth data point).
- With a GitHub upstream: 20,846 / 7,019 / 6,283 / 7,964.
- Archived upstream: Debian 862 (4.1%), Fedora 213 (3.0%), Arch 172 (2.7%),
  Tumbleweed 245 (3.1%). Median time since archiving 1.6-2.4 years.
- Deleted upstream: 105 / 22 / 24 / 45. Renamed or moved: 1,218 / 335 / 325 / 470.
- Archived, deleted or no push in 5+ years: 12.9% / 8.4% / 6.6% / 7.9%.
- 1,184 distinct archived repositories shipped by at least one of the four,
  14 by all four (google/glog, CPU-X, oniguruma, sxiv, libsignal-protocol-c ...).
- Debian Go and Node.js libraries: 5.7% and 7.4% archived; Python is 2.2-4.0%
  in every distribution.
- Debian: 412 source packages with an archived or deleted upstream have reverse
  dependencies; google-glog has 36, jaxb-api 33, servlet-api 29.
- Non-GitHub homepages: 4.9% of a 1,250-URL random sample are dead
  (95% CI 3.8-6.2%).
- Precision: 40/40 archived and 20/20 deleted findings confirmed by hand;
  13 of the 40 archived projects name a successor or new home.

## Outline (25 minutes)

1. **The question** (2 min). A package outlives its upstream. What counts as
   "gone": archived, deleted, moved, dormant.
2. **Data and method** (5 min). Sources.xz, rpm-md primary.xml, Arch sync
   databases; URL normalisation; 290 GraphQL requests for 29,002 repositories;
   caching and rate limits; why homepage fields and not Vcs-*.
3. **Results per distribution** (5 min). The main table. Why Fedora's GitHub
   share is lower (crates.io and metacpan homepages). Why Debian's archived share
   is higher (one source package per Go and Node.js module).
4. **Across distributions** (4 min). The 14 archived upstreams everyone ships;
   1,184 shipped by at least one; deleted upstreams.
5. **How wrong is it?** (4 min). Hand-check of 60 findings. Archived versus
   abandoned: a third have moved, and the metadata never followed. Dormancy and
   `pushedAt`. Liveness of non-GitHub homepages.
6. **What to do** (3 min). Reverse-dependency ranking in Debian; per-distro
   lists; metadata fixes as the cheap first step; running it in CI.
7. **Questions** (2 min).

## Suitable events

- DebConf (Debian has the largest exposure and the reverse-dependency data).
- Flock to Fedora (Rawhide results, Go packaging, metadata conventions).
- openSUSE Conference (Tumbleweed results; one sampled archived project moved
  to the openSUSE organisation while the package still points at the old repo).
- FOSDEM Distributions devroom (the cross-distribution comparison).
- FOSDEM Software Supply Chain / SBOM devroom (unmaintained dependencies in
  shipped software, measured rather than estimated).
