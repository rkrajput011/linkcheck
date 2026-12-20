"""Tests for linkcheck. Run: python3 -m unittest -v

A local HTTP server is started on an ephemeral port, so the tests
need no internet access.
"""

import http.server
import threading
import unittest

import linkcheck


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep test output clean
        pass

    def _reply(self, code, body=b"hello", location=None):
        self.send_response(code)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self._route()

    def do_GET(self):
        self._route()

    def _route(self):
        if self.path == "/ok":
            self._reply(200)
        elif self.path == "/redirect":
            self._reply(302, b"", location="/ok")
        elif self.path == "/chain":
            self._reply(301, b"", location="/redirect")
        elif self.path == "/no-head" and self.command == "HEAD":
            self._reply(405)
        elif self.path == "/no-head":
            self._reply(200)
        else:
            self._reply(404, b"not found")


class LinkcheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_ok_link(self):
        r = linkcheck.check_url(self.url("/ok"))
        self.assertTrue(r.ok)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.redirects, 0)

    def test_missing_page_is_failure(self):
        r = linkcheck.check_url(self.url("/missing"))
        self.assertFalse(r.ok)
        self.assertEqual(r.status, 404)

    def test_redirect_is_followed_and_counted(self):
        r = linkcheck.check_url(self.url("/chain"))
        self.assertTrue(r.ok)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.redirects, 2)
        self.assertTrue(r.final_url.endswith("/ok"))

    def test_head_refusal_falls_back_to_get(self):
        r = linkcheck.check_url(self.url("/no-head"))
        self.assertTrue(r.ok)
        self.assertEqual(r.status, 200)

    def test_unreachable_host_reports_error(self):
        r = linkcheck.check_url("http://127.0.0.1:9/nothing", timeout=2)
        self.assertFalse(r.ok)
        self.assertIsNone(r.status)
        self.assertTrue(r.error)

    def test_check_all_skips_blanks_and_comments(self):
        results = linkcheck.check_all(["", "# a comment", self.url("/ok")])
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].ok)

    def test_main_exit_codes(self):
        self.assertEqual(linkcheck.main([self.url("/ok")]), 0)
        self.assertEqual(linkcheck.main([self.url("/missing")]), 1)
        self.assertEqual(linkcheck.main([]), 2)


if __name__ == "__main__":
    unittest.main()
