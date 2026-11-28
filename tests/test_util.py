import gzip
import lzma
import os
import shutil
import subprocess
import tempfile
import unittest

from upstreamwatch.util import iter_jsonl, open_decompressed, open_text_lines, write_jsonl

TEXT = b"line one\nline two\r\n\nlast"


class DecompressTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def write(self, name: str, data: bytes) -> str:
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_formats_by_magic(self) -> None:
        for name, data in (("a.xz", lzma.compress(TEXT)), ("misnamed.bin", gzip.compress(TEXT)),
                           ("plain", TEXT)):
            with open_decompressed(self.write(name, data)) as f:
                self.assertEqual(f.read(), TEXT, name)

    @unittest.skipIf(shutil.which("zstd") is None, "zstd tool not installed")
    def test_zstd(self) -> None:
        plain = self.write("p", TEXT)
        subprocess.run(["zstd", "-q", plain, "-o", plain + ".zst"], check=True)
        with open_decompressed(plain + ".zst") as f:
            self.assertEqual(f.read(), TEXT)

    def test_lines(self) -> None:
        with open_text_lines(self.write("t.xz", lzma.compress(TEXT))) as lines:
            self.assertEqual(list(lines), ["line one", "line two", "", "last"])

    def test_jsonl_roundtrip(self) -> None:
        for name in ("r.jsonl", "r.jsonl.gz"):
            path = os.path.join(self.tmp, "sub", name)
            self.assertEqual(write_jsonl(path, [{"b": 1, "a": [2]}, {"c": None}]), 2)
            self.assertEqual(list(iter_jsonl(path)), [{"a": [2], "b": 1}, {"c": None}])

    def test_gzip_output_is_reproducible(self) -> None:
        p1, p2 = os.path.join(self.tmp, "1.gz"), os.path.join(self.tmp, "2.gz")
        write_jsonl(p1, [{"x": 1}])
        write_jsonl(p2, [{"x": 1}])
        with open(p1, "rb") as a, open(p2, "rb") as b:
            self.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
