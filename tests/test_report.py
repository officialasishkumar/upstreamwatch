import os
import tempfile
import unittest
from datetime import datetime, timezone

from upstreamwatch.distros import FetchMeta, PackageRecord
from upstreamwatch.github import RepoRow
from upstreamwatch.report import (build, classify, cross_distro, distro_metrics, liveness_summary, render,
                                  verify_summary, wilson, write_status_csv)


def ok(name: str, archived: bool = False, archived_at: str | None = None, pushed: str = "2026-10-01T00:00:00Z",
       stars: int = 1, query: str | None = None) -> RepoRow:
    return {"query": query or name, "status": "ok", "checked_at": "2026-11-28T06:00:00Z", "nameWithOwner": name,
            "isArchived": archived, "archivedAt": archived_at, "pushedAt": pushed, "isDisabled": False,
            "isFork": False, "stargazerCount": stars}


GH: dict[str, RepoRow] = {
    "a/live": ok("a/live"),
    "a/arch": ok("a/arch", True, "2022-11-28T00:00:00Z", "2022-01-01T00:00:00Z", stars=50),
    "old/name": ok("New/Name", query="old/name"),
    "a/gone": {"query": "a/gone", "status": "not_found", "checked_at": "2026-11-28T06:00:00Z"},
    "a/err": {"query": "a/err", "status": "error", "checked_at": "2026-11-28T06:00:00Z"},
    "a/d4": ok("a/d4", pushed="2022-06-01T00:00:00Z"),
    "a/d6": ok("a/d6", pushed="2020-06-01T00:00:00Z"),
    "p/site": {"query": "p/site", "status": "not_found", "checked_at": "2026-11-28T06:00:00Z"},
}


def rec(name: str, url: str | None, **extra: str) -> PackageRecord:
    urls = {"homepage": url} if url else {}
    urls.update(extra)
    return {"name": name, "urls": urls}


RECORDS = [
    rec("live", "https://github.com/a/live"),
    rec("arch", "https://github.com/a/arch"),
    rec("moved", "https://github.com/old/name"),
    rec("gone", "https://github.com/a/gone"),
    rec("err", "https://github.com/a/err"),
    rec("d4", "https://github.com/a/d4"),
    rec("d6", "https://github.com/a/d6"),
    rec("pages", "https://p.github.io/site/"),
    rec("other", "https://example.org"),
    rec("nohome", None, vcs_git="https://github.com/a/arch.git"),
]
AS_OF = datetime(2026, 11, 28, tzinfo=timezone.utc)


class ClassifyTest(unittest.TestCase):
    def test_states(self) -> None:
        st = {r["name"]: classify("debian", r, GH) for r in RECORDS}
        self.assertIsNone(st["other"])
        self.assertIsNone(st["pages"])  # unresolved github.io guess is not "deleted"
        self.assertIsNone(st["nohome"])
        moved, gone, err = st["moved"], st["gone"], st["err"]
        assert moved is not None and gone is not None and err is not None
        self.assertTrue(moved["moved"])
        self.assertEqual(moved["canonical"], "New/Name")
        self.assertEqual(gone["state"], "deleted")
        self.assertEqual(err["state"], "unresolved")
        with_vcs = classify("debian", RECORDS[-1], GH, use_vcs=True)
        assert with_vcs is not None
        self.assertEqual(with_vcs["via"], "vcs_git")


class MetricsTest(unittest.TestCase):
    def test_distro_metrics(self) -> None:
        sts = [classify("debian", r, GH) for r in RECORDS]
        m = distro_metrics(RECORDS, sts, AS_OF)
        self.assertEqual(m["packages"], 10)
        self.assertEqual(m["with_homepage"], 9)
        self.assertEqual(m["github"], 6)  # live, arch, moved, gone, d4, d6
        self.assertEqual(m["unresolved"], 1)
        self.assertEqual(m["archived"], 1)
        self.assertEqual(m["archived_median_years"], 4.0)
        self.assertEqual(m["deleted"], 1)
        self.assertEqual(m["moved"], 1)
        self.assertEqual(m["dormant3"], 2)  # d4, d6 (archived one excluded)
        self.assertEqual(m["dormant5"], 1)
        self.assertEqual(m["any_problem5"], 3)

    def test_cross_distro(self) -> None:
        a = [s for s in (classify("debian", r, GH) for r in RECORDS) if s]
        b = [s for s in (classify("fedora", r, GH) for r in RECORDS[:2]) if s]
        c = cross_distro({"debian": a, "fedora": b}, ["debian", "fedora"])
        self.assertEqual(c["archived_in_all"], 1)
        self.assertEqual(c["archived_in_all_top"][0]["repo"], "a/arch")
        self.assertEqual(c["deleted_repos_by_distro_count"], {"1": 1, "2": 0})


class SummaryTest(unittest.TestCase):
    def test_wilson(self) -> None:
        lo, hi = wilson(40, 40)
        self.assertGreater(lo, 90)
        self.assertEqual(hi, 100.0)
        self.assertEqual(wilson(0, 0), (0.0, 0.0))

    def test_liveness(self) -> None:
        rows = [{"distro": "debian", "class": c, "population": 9} for c in ("ok", "dns", "http_404", "tls")]
        s = liveness_summary(rows)["debian"]
        self.assertEqual((s["n"], s["dead"]), (4, 2))

    def test_verify(self) -> None:
        rows = [{"kind": "archived", "repo": "A/B", "agrees": True, "population": 5},
                {"kind": "archived", "repo": "c/d", "agrees": False, "population": 5}]
        notes = {("archived", "a/b"): {"verdict": "correct", "category": "unmaintained"},
                 ("archived", "c/d"): {"verdict": "wrong", "category": ""}}
        v = verify_summary(rows, notes)["archived"]
        self.assertEqual((v["n"], v["correct"], v["auto_agree"], v["hand_checked"]), (2, 1, 1, 2))

    def test_build_and_render(self) -> None:
        def meta(d: str) -> FetchMeta:
            return {"distro": d, "fetched_at": "2026-11-28T05:00:00Z", "scope": "x", "packages": 10,
                    "files": [{"url": "https://deb.example/Sources.xz", "sha256": "0", "file": "Sources.xz"}]}

        pk = {"debian": RECORDS, "fedora": RECORDS[:3]}
        summary, rows = build(pk, GH, {"debian": meta("debian"), "fedora": meta("fedora")})
        self.assertEqual(summary["as_of"], "2026-11-28")
        self.assertIn("debian_with_vcs", summary)
        self.assertEqual(summary["debian_with_vcs"]["archived"], 2)
        text = render(summary)
        self.assertIn("| Source packages | 10 | 3 |", text)
        self.assertIn("a/arch", text)
        with tempfile.TemporaryDirectory() as tmp:
            write_status_csv(os.path.join(tmp, "s.csv.gz"), rows)
            self.assertTrue(os.path.getsize(os.path.join(tmp, "s.csv.gz")) > 0)


if __name__ == "__main__":
    unittest.main()


class FamilyTest(unittest.TestCase):
    def test_family(self) -> None:
        from upstreamwatch.report import family

        self.assertEqual(family("golang-github-foo-bar"), "Go")
        self.assertEqual(family("node-xtend"), "Node.js")
        self.assertEqual(family("python3-x"), "Python")
        self.assertEqual(family("rubygem-text"), "Ruby")
        self.assertEqual(family("libonig"), "everything else")
