import email.message
import io
import socket
import ssl
import unittest
import urllib.error

from upstreamwatch.net import Probe, classify_exception, probe, probe_once


_OPEN: list[urllib.error.HTTPError] = []


def herr(code: int) -> urllib.error.HTTPError:
    e = urllib.error.HTTPError("http://x", code, "e", email.message.Message(), io.BytesIO(b""))
    _OPEN.append(e)
    return e


class ClassifyTest(unittest.TestCase):
    def tearDown(self) -> None:
        while _OPEN:
            _OPEN.pop().close()

    def test_http(self) -> None:
        self.assertEqual(classify_exception(herr(404))[0], "http_404")
        self.assertEqual(classify_exception(herr(410))[0], "http_410")
        self.assertEqual(classify_exception(herr(403))[0], "http_403")
        self.assertEqual(classify_exception(herr(503))[0], "http_5xx")
        self.assertEqual(classify_exception(herr(418))[0], "http_other")

    def test_network(self) -> None:
        self.assertEqual(classify_exception(urllib.error.URLError(socket.gaierror(8, "nodename")))[0], "dns")
        self.assertEqual(classify_exception(urllib.error.URLError(ConnectionRefusedError()))[0], "connection")
        self.assertEqual(classify_exception(urllib.error.URLError(TimeoutError()))[0], "timeout")
        self.assertEqual(classify_exception(TimeoutError())[0], "timeout")
        self.assertEqual(classify_exception(urllib.error.URLError(ssl.SSLCertVerificationError()))[0], "tls")
        self.assertEqual(classify_exception(ConnectionResetError())[0], "connection")
        self.assertEqual(classify_exception(ValueError("unknown url type"))[0], "bad_url")

    def test_non_http_not_fetched(self) -> None:
        self.assertEqual(probe_once("ftp://ftp.example.org/pub")["cls"], "non_http")


class RetryTest(unittest.TestCase):
    def test_retries_transient_once(self) -> None:
        slept: list[float] = []
        classes = ["timeout", "ok"]

        def fn(url: str, timeout: float) -> Probe:
            return {"url": url, "cls": classes.pop(0), "status": None, "final_url": None, "detail": ""}

        self.assertEqual(probe("http://x", probe_fn=fn, sleep=slept.append)["cls"], "ok")
        self.assertEqual(len(slept), 1)

    def test_no_retry_for_definitive(self) -> None:
        classes = ["dns", "ok"]

        def fn(url: str, timeout: float) -> Probe:
            return {"url": url, "cls": classes.pop(0), "status": None, "final_url": None, "detail": ""}

        self.assertEqual(probe("http://x", probe_fn=fn, sleep=lambda s: None)["cls"], "dns")


if __name__ == "__main__":
    unittest.main()
