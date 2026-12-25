"""Local fixture checks; identity headers are synthetic, not actual Serve proof."""
from email.message import Message
from http.client import HTTPConnection
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.parse import urlencode

from gate.dashboard import Dashboard, server, serve_authority


class TailnetDashboardTests(unittest.TestCase):
    host = "gate.example.ts.net:8099"
    login = "owner@example.invalid"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db = Path(directory.name)
        self.app = Dashboard(db/"plates", db/"activity",
                             expected_serve_host=self.host, serve_users=[self.login])
        self.http = server(self.app, port=0)
        thread = Thread(target=self.http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.http.shutdown)

    def request(self, method="GET", path="/", hosts=None, logins=None, body=None):
        conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            conn.putrequest(method, path, skip_host=True)
            for host in hosts if hosts is not None else [self.host]:
                conn.putheader("Host", host)
            for login in logins if logins is not None else [self.login]:
                conn.putheader("Tailscale-User-Login", login)
            if body is not None:
                conn.putheader("Content-Type", "application/x-www-form-urlencoded")
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body)
            resp = conn.getresponse()
            return resp.status, resp.read().decode(), dict(resp.getheaders())
        finally:
            conn.close()

    def test_valid_identity_without_password(self):
        status, body, headers = self.request()
        self.assertEqual(status, 200)
        self.assertIn("Physical gate control disabled.", body)
        self.assertNotIn("WWW-Authenticate", headers)

    def test_missing_invalid_duplicate_unapproved_identity(self):
        for logins in ([], [""], ["someone@example.invalid"], [self.login, self.login],
                       [self.login + ",other"], ["owner example.invalid"]):
            status, _, headers = self.request(logins=logins)
            self.assertEqual(status, 403)
            self.assertNotIn("WWW-Authenticate", headers)

    def test_unexpected_or_duplicate_host(self):
        for hosts in ([], ["localhost:8098"], ["gate.example.ts.net"],
                      [self.host, self.host], [self.host + ",evil"]):
            self.assertEqual(self.request(hosts=hosts)[0], 403)

    def test_local_proxy_only_and_bind_guard(self):
        headers = Message()
        headers["Host"] = self.host
        headers["Tailscale-User-Login"] = self.login
        self.assertFalse(self.app.authorized_serve("100.64.12.34", headers))
        self.assertFalse(self.app.authorized_serve("172.18.0.2", headers))
        self.assertTrue(self.app.authorized_serve("127.0.0.1", headers))
        with self.assertRaises(ValueError):
            server(self.app, "0.0.0.0", 0)

    def test_csrf_and_simulation_only(self):
        token = self.app.csrf
        self.assertEqual(self.request("POST", "/plates/add", body=b"plate=FAKE123")[0], 403)
        self.assertEqual(self.request("POST", "/plates/add", body=urlencode(
            {"plate": "FAKE123", "csrf": token}).encode())[0], 303)
        self.assertEqual(self.request("POST", "/simulation/enable", body=urlencode(
            {"csrf": token}).encode())[0], 303)
        self.assertEqual(self.request("POST", "/simulation/run", body=urlencode(
            {"csrf": token}).encode())[0], 303)
        self.assertIn("Synthetic arrival accepted (no command sent)", self.request()[1])
        self.assertEqual(self.request("GET", "/gate/open")[0], 404)

    def test_config_rejects_empty_invalid_and_non_tailnet(self):
        for value in ("http://gate.example.ts.net:8099", "localhost:8099",
                      "gate.example.ts.net:99999", "evil.example.org", "gate.example.ts.net,evil"):
            with self.assertRaises(ValueError):
                serve_authority(value)
        for users in ([], ["bad,login"], ["bad login"]):
            with self.assertRaises(ValueError):
                Dashboard(self.app.allowlist_path, self.app.activity.path,
                          expected_serve_host=self.host, serve_users=users)
