import unittest

from upstreamwatch.normalize import github_repo, is_github_host, map_package


class GithubRepoTest(unittest.TestCase):
    def check(self, url: str, expected: tuple[str, str] | None) -> None:
        self.assertEqual(github_repo(url), expected, url)

    def test_plain_and_variants(self) -> None:
        self.check("https://github.com/owner/repo", ("owner/repo", "github"))
        self.check("http://www.github.com/owner/repo/", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo.git", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo/tree/main/sub", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo#readme", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo?tab=readme", ("owner/repo", "github"))
        self.check("github.com/owner/repo", ("owner/repo", "github"))
        self.check("<https://github.com/owner/repo>", ("owner/repo", "github"))

    def test_vcs_forms(self) -> None:
        self.check("git@github.com:owner/repo.git", ("owner/repo", "github"))
        self.check("git://github.com/owner/repo.git", ("owner/repo", "github"))
        self.check("git+https://github.com/owner/repo.git", ("owner/repo", "github"))
        self.check("ssh://git@github.com/owner/repo", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo.git -b debian/sid", ("owner/repo", "github"))
        self.check("https://github.com/owner/repo.git [subdir]", ("owner/repo", "github"))

    def test_other_github_hosts(self) -> None:
        self.check("https://raw.githubusercontent.com/owner/repo/main/README", ("owner/repo", "github"))
        self.check("https://codeload.github.com/owner/repo/tar.gz/v1", ("owner/repo", "github"))
        self.check("https://api.github.com/repos/owner/repo/releases", ("owner/repo", "github"))
        self.check("https://api.github.com/users/owner", None)

    def test_pages(self) -> None:
        self.check("https://owner.github.io/repo/", ("owner/repo", "pages"))
        self.check("https://owner.github.io/", None)  # user site: repo unknown
        self.check("https://owner.github.io/index.html", None)
        self.check("https://a.b.github.io/repo", None)

    def test_rejected(self) -> None:
        self.check("https://github.com/owner", None)  # org page
        self.check("https://github.com/sponsors/someone", None)
        self.check("https://github.com/orgs/foo/repositories", None)
        self.check("https://gist.github.com/owner/abcdef", None)
        self.check("https://gitlab.com/owner/repo", None)
        self.check("https://example.org/github.com/owner/repo", None)
        self.check("", None)
        self.check("   ", None)
        self.check("https://github.com/owner/..", None)
        self.check("ftp://github.com/owner/repo", None)

    def test_none(self) -> None:
        self.assertIsNone(github_repo(None))

    def test_trailing_punctuation(self) -> None:
        self.check("https://github.com/owner/repo).", ("owner/repo", "github"))


class MapPackageTest(unittest.TestCase):
    def test_homepage_only_by_default(self) -> None:
        urls = {"homepage": "https://example.org", "vcs_git": "https://github.com/a/b.git"}
        self.assertIsNone(map_package(urls))
        self.assertEqual(map_package(urls, use_vcs=True), ("a/b", "github", "vcs_git"))

    def test_homepage_wins(self) -> None:
        urls = {"homepage": "https://github.com/up/stream", "vcs_browser": "https://github.com/pkg/x"}
        self.assertEqual(map_package(urls, use_vcs=True), ("up/stream", "github", "homepage"))


class IsGithubHostTest(unittest.TestCase):
    def test_hosts(self) -> None:
        self.assertTrue(is_github_host("https://github.com/owner"))
        self.assertTrue(is_github_host("https://owner.github.io/"))
        self.assertTrue(is_github_host("https://raw.githubusercontent.com/x/y"))
        self.assertFalse(is_github_host("https://example.org/"))
        self.assertFalse(is_github_host("https://notgithub.com/"))


if __name__ == "__main__":
    unittest.main()
