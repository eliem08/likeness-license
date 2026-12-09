"""Public licence check: anyone verifies a certificate with no API key; revoked licences fail at once."""

import contextlib
import io
import json
import os
import pathlib
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from unittest import mock

from likeness_license.__main__ import main

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class VerifyPageTests(unittest.TestCase):
    def setUp(self):
        from likeness_license.web import make_server

        self.tmp = tempfile.TemporaryDirectory()
        self.data = pathlib.Path(self.tmp.name)
        self.store = str(self.data / "likeness-license-likeness.json")
        self.env = mock.patch.dict(os.environ, {"LIKENESS_SECRET": "test-secret"})
        self.env.start()
        self.cli(
            "owner-register",
            "Ana Diaz",
            os.path.join(HERE, "examples", "sample-face.jpg"),
            "--kind",
            "face",
            "--uses",
            "advertising",
        )
        _, out = self.cli("license", "Ana Diaz", "Acme Ads", "--use", "advertising", "--days", "90")
        self.cert = out.strip().splitlines()[-1]
        self.srv = make_server("127.0.0.1", 0, self.data, "sk_x")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.env.stop()
        self.tmp.cleanup()

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main([*argv, "--store", self.store])
        return code, out.getvalue()

    def get(self, **q):
        with urllib.request.urlopen(f"{self.base}/verify?{urllib.parse.urlencode(q)}", timeout=10) as r:
            return r.read().decode()

    def test_valid_then_revoked(self):
        res = json.loads(self.get(cert=self.cert, use="advertising", territory="us", format="json"))
        self.assertTrue(res["valid"], res)
        self.assertIn("Ana Diaz -> Acme Ads", res["reason"])
        res = json.loads(self.get(cert=self.cert, use="film", territory="us", format="json"))
        self.assertFalse(res["valid"])
        self.cli("revoke", "LIC-00001")
        res = json.loads(self.get(cert=self.cert, use="advertising", territory="us", format="json"))
        self.assertEqual(res, {"valid": False, "reason": "licence revoked"})

    def test_page_and_tampering(self):
        self.assertIn("Verify a likeness licence", self.get())
        page = self.get(cert=self.cert[:-4] + "AAAA", use="advertising")
        self.assertIn("NOT VALID", page)
        page = self.get(cert='"><script>alert(1)</script>', use="advertising")
        self.assertNotIn("<script>alert", page)


if __name__ == "__main__":
    unittest.main()
