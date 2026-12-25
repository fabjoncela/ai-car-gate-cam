"""CI-only host-loopback fixture, with synthetic Serve headers, no actual tailnet."""
from http.client import HTTPConnection
import re
import time

HOST = "gate.example.ts.net:8099"
LOGIN = "owner@example.invalid"


def request(host=HOST, logins=(LOGIN,)):
    conn = HTTPConnection("127.0.0.1", 8098, timeout=5)
    try:
        conn.putrequest("GET", "/", skip_host=True)
        conn.putheader("Host", host)
        for login in logins:
            conn.putheader("Tailscale-User-Login", login)
        conn.endheaders()
        response = conn.getresponse()
        return response.status, response.read().decode(), dict(response.getheaders())
    finally:
        conn.close()


for _ in range(40):
    try:
        status, page, headers = request()
        if status == 200:
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise AssertionError("Tailnet-mode dashboard not ready")
assert "Physical gate control disabled." in page
assert "CITEST123" in page
assert "Synthetic arrival accepted (no command sent)" in page
assert "Demo simulation disabled" in page
assert "WWW-Authenticate" not in headers
assert re.search(r'name="csrf" value="[^"]+"', page)
for host, logins in ((HOST, ()), (HOST, ("wrong@example.invalid",)),
                    (HOST, (LOGIN, LOGIN)), ("localhost:8098", (LOGIN,))):
    status, _, headers = request(host, logins)
    assert status == 403
    assert "WWW-Authenticate" not in headers
print("Host-loopback identity fixture and existing data passed")
