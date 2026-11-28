import gzip
import io
import tarfile
import unittest

from upstreamwatch.distros import (debian_reverse_deps, parse_apkindex, parse_apkindex_text, parse_arch_db,
                                   parse_deb822, parse_debian_packages, parse_debian_sources, parse_primary,
                                   primary_location)

SOURCES = """\
Package: foo
Binary: foo, libfoo1
Homepage: https://github.com/up/foo
Vcs-Git: https://salsa.debian.org/debian/foo.git
Description-ish: first line
 continued line

Package: bar
Extra-Source-Only: yes
Homepage: https://example.org/old

Package: bar
Vcs-Browser: https://github.com/pkg/bar

Package: foo
Homepage: https://example.org/duplicate
"""

PACKAGES = """\
Package: libfoo1
Source: foo (1.0-1)
Depends: libc6 (>= 2.34)

Package: foo-bin
Source: foo
Depends: libfoo1 (= 1.0-1)

Package: app
Depends: libfoo1 | libalt, python3
Pre-Depends: dpkg

Package: tool
Depends: libfoo1:any, app

Package: libc6
"""

PRIMARY = b"""<?xml version="1.0" encoding="UTF-8"?>
<metadata xmlns="http://linux.duke.edu/metadata/common" xmlns:rpm="http://linux.duke.edu/metadata/rpm" packages="3">
<package type="rpm"><name>alpha</name><arch>src</arch><url>https://github.com/a/alpha</url></package>
<package type="rpm"><name>beta</name><arch>src</arch><url></url></package>
<package type="rpm"><name>alpha</name><arch>src</arch><url>https://example.org</url></package>
</metadata>
"""

REPOMD = b"""<?xml version="1.0" encoding="UTF-8"?>
<repomd xmlns="http://linux.duke.edu/metadata/repo">
  <data type="filelists"><location href="repodata/x-filelists.xml.zst"/></data>
  <data type="primary"><location href="repodata/abc-primary.xml.zst"/></data>
</repomd>
"""


def _tar(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Deb822Test(unittest.TestCase):
    def test_continuation_and_keep(self) -> None:
        paras = list(parse_deb822(SOURCES.splitlines()))
        self.assertEqual(paras[0]["Description-ish"], "first line\ncontinued line")
        kept = list(parse_deb822(SOURCES.splitlines(), frozenset({"Package"})))
        self.assertEqual(kept[0], {"Package": "foo"})

    def test_sources(self) -> None:
        recs = list(parse_debian_sources(SOURCES.splitlines()))
        self.assertEqual([r["name"] for r in recs], ["foo", "bar"])
        self.assertEqual(recs[0]["urls"]["homepage"], "https://github.com/up/foo")
        # Extra-Source-Only paragraph is skipped; the real "bar" is kept.
        self.assertEqual(recs[1]["urls"], {"vcs_browser": "https://github.com/pkg/bar"})

    def test_reverse_deps(self) -> None:
        rows = list(parse_debian_packages(PACKAGES.splitlines()))
        self.assertIn(("libfoo1", "foo", frozenset({"libc6"})), rows)
        rdeps = debian_reverse_deps(rows)
        # foo-bin is built from foo itself, so only app and tool count.
        self.assertEqual(rdeps["foo"], 2)
        self.assertEqual(rdeps["app"], 1)
        self.assertEqual(rdeps["libc6"], 1)
        self.assertNotIn("dpkg", rdeps)  # not in this Packages file


class RpmMdTest(unittest.TestCase):
    def test_primary_location(self) -> None:
        self.assertEqual(primary_location(REPOMD), "repodata/abc-primary.xml.zst")

    def test_primary_location_missing(self) -> None:
        with self.assertRaises(ValueError):
            primary_location(b'<repomd xmlns="http://linux.duke.edu/metadata/repo"/>')

    def test_parse_primary(self) -> None:
        recs = list(parse_primary(io.BytesIO(PRIMARY)))
        self.assertEqual(recs, [{"name": "alpha", "urls": {"homepage": "https://github.com/a/alpha"}},
                                {"name": "beta", "urls": {}}])


class ArchTest(unittest.TestCase):
    def test_parse_db_one_row_per_pkgbase(self) -> None:
        db = _tar({
            "python-x-1.0-1/desc": "%NAME%\npython-x\n\n%BASE%\nx\n\n%URL%\nhttps://github.com/o/x\n",
            "python-x-docs-1.0-1/desc": "%NAME%\npython-x-docs\n\n%BASE%\nx\n\n%URL%\nhttps://other\n",
            "y-2-1/desc": "%NAME%\ny\n\n%URL%\nhttps://y.org\n",
            "z-1-1/desc": "%NAME%\nz\n",
        })
        recs = list(parse_arch_db(io.BytesIO(gzip.decompress(gzip.compress(db)))))
        self.assertEqual(recs, [
            {"name": "x", "urls": {"homepage": "https://github.com/o/x"}},
            {"name": "y", "urls": {"homepage": "https://y.org"}},
            {"name": "z", "urls": {}},
        ])


class AlpineTest(unittest.TestCase):
    INDEX = "P:foo\nV:1\nU:https://github.com/o/foo\no:foo\n\nP:foo-doc\no:foo\nU:x\n\nP:bar\nU:https://bar.org\n"

    def test_text(self) -> None:
        recs = list(parse_apkindex_text(self.INDEX.splitlines()))
        self.assertEqual([r["name"] for r in recs], ["foo", "bar"])
        self.assertEqual(recs[1]["urls"]["homepage"], "https://bar.org")

    def test_tarball(self) -> None:
        data = _tar({"DESCRIPTION": "edge", "APKINDEX": self.INDEX})
        self.assertEqual(len(list(parse_apkindex(io.BytesIO(data)))), 2)


if __name__ == "__main__":
    unittest.main()
