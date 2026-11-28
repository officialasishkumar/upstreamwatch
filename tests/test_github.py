import email.message
import io
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.request
from typing import Any

from upstreamwatch.github import Cache, Client, RepoRow, TransientError, build_query, parse_response, resolve


class FakeResponse:
    def __init__(self, payload: Any, headers: dict[str, str] | None = None) -> None:
        self._body = json.dumps(payload).encode()
        self.status = 200
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    hdrs = email.message.Message()
    if retry_after:
        hdrs["retry-after"] = retry_after
    return urllib.error.HTTPError("https://api.github.com/graphql", code, "err", hdrs, io.BytesIO(b""))


class QueryTest(unittest.TestCase):
    def test_build_query(self) -> None:
        q = build_query(["a/b", "c-d/e.f"])
        self.assertIn('r0: repository(owner: "a", name: "b")', q)
        self.assertIn('r1: repository(owner: "c-d", name: "e.f")', q)
        self.assertIn("isArchived", q)

    def test_rejects_injection(self) -> None:
        with self.assertRaises(ValueError):
            build_query(['a/b") { id } x: repository(owner: "c'])

    def test_parse_response(self) -> None:
        payload = {
            "data": {
                "r0": {"nameWithOwner": "New/Name", "isArchived": True, "archivedAt": "2020-01-01T00:00:00Z",
                       "pushedAt": "2019-06-01T00:00:00Z", "isDisabled": False, "isFork": False,
                       "stargazerCount": 12},
                "r1": None,
                "r2": None,
            },
            "errors": [{"type": "NOT_FOUND", "path": ["r1"], "message": "Could not resolve"},
                       {"type": "FORBIDDEN", "path": ["r2"]}, {"message": "no path"}],
        }
        rows = parse_response(["old/name", "gone/repo", "odd/repo"], payload, "2026-01-01T00:00:00Z")
        self.assertEqual(rows[0]["status"], "ok")
        self.assertEqual(rows[0].get("nameWithOwner"), "New/Name")
        self.assertTrue(rows[0].get("isArchived"))
        self.assertEqual(rows[1]["status"], "not_found")
        self.assertEqual(rows[2]["status"], "error")
        self.assertEqual(rows[2].get("error"), "FORBIDDEN")

    def test_parse_response_without_data(self) -> None:
        rows = parse_response(["a/b"], {"errors": "weird"}, "t")
        self.assertEqual(rows[0]["status"], "error")


class ClientTest(unittest.TestCase):
    def make(self, responses: list[Any]) -> tuple[Client, list[float]]:
        slept: list[float] = []

        def transport(req: urllib.request.Request, timeout: float) -> FakeResponse:
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            assert isinstance(item, FakeResponse)
            return item

        return Client("t", transport=transport, sleep=slept.append), slept

    def test_backs_off_on_403(self) -> None:
        ok = FakeResponse({"data": {"r0": None}})
        client, slept = self.make([http_error(403, "7"), http_error(403), ok])
        self.assertEqual(client.post("q"), {"data": {"r0": None}})
        self.assertEqual(slept, [7.0, 60.0])

    def test_rate_limited_body(self) -> None:
        client, slept = self.make([FakeResponse({"errors": [{"type": "RATE_LIMITED"}]}),
                                   FakeResponse({"data": {}})])
        self.assertEqual(client.post("q"), {"data": {}})
        self.assertEqual(len(slept), 1)

    def test_502_becomes_transient(self) -> None:
        client, _ = self.make([http_error(502), http_error(502)])
        with self.assertRaises(TransientError):
            client.post("q")

    def test_other_http_errors_raise(self) -> None:
        client, _ = self.make([http_error(401)])
        with self.assertRaises(urllib.error.HTTPError):
            client.post("q")

    def test_primary_limit_sleep(self) -> None:
        resp = FakeResponse({"data": {}}, {"x-ratelimit-remaining": "3", "x-ratelimit-reset": "0"})
        client, slept = self.make([resp])
        client.post("q")
        self.assertEqual(slept, [5])

    def test_requires_token(self) -> None:
        with self.assertRaises(RuntimeError):
            Client("")


class FakeClient(Client):
    def __init__(self, fail_over: int) -> None:
        super().__init__("t", sleep=lambda s: None)
        self.fail_over = fail_over
        self.sizes: list[int] = []

    def post(self, query: str) -> dict[str, Any]:
        n = query.count("repository(")
        self.sizes.append(n)
        if n > self.fail_over:
            raise TransientError("too big")
        return {"data": {"r%d" % i: None for i in range(n)},
                "errors": [{"type": "NOT_FOUND", "path": ["r%d" % i]} for i in range(n)]}


class ResolveTest(unittest.TestCase):
    def test_splits_failing_batches(self) -> None:
        client = FakeClient(fail_over=30)
        seen: list[RepoRow] = []
        rows = resolve(["o/r%d" % i for i in range(100)], client, batch=100, pause=0, on_rows=seen.extend)
        self.assertEqual(len(rows), 100)
        self.assertEqual(len(seen), 100)
        self.assertTrue(all(r["status"] == "not_found" for r in rows))
        self.assertEqual(client.sizes[:3], [100, 50, 25])

    def test_single_failure_recorded_as_error(self) -> None:
        client = FakeClient(fail_over=0)
        rows = resolve(["o/a", "o/b"], client, batch=2, pause=0)
        self.assertEqual([r["status"] for r in rows], ["error", "error"])


class CacheTest(unittest.TestCase):
    def test_roundtrip_and_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c", "github.jsonl")
            cache = Cache(path)
            self.assertTrue(cache.needs_lookup("A/B", None))
            cache.add([{"query": "A/B", "status": "ok", "checked_at": "2000-01-01T00:00:00Z"},
                       {"query": "x/y", "status": "error", "checked_at": "2000-01-01T00:00:00Z"}])
            again = Cache(path)
            self.assertFalse(again.needs_lookup("a/b", None))
            self.assertTrue(again.needs_lookup("a/b", 30))
            self.assertTrue(again.needs_lookup("x/y", None))  # errors are retried


if __name__ == "__main__":
    unittest.main()
