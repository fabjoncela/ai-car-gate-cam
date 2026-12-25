"""CI-only loopback smoke check for the dashboard Compose container."""
import base64
from http.client import HTTPConnection
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode

password = Path("data/dashboard-password").read_text().strip()
authorization = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()


def request(method, path, data=None, auth=True):
    headers = {"Authorization": authorization} if auth else {}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conn = HTTPConnection("127.0.0.1", 8098, timeout=5)
    try:
        conn.request(method, path, urlencode(data) if data is not None else None, headers)
        response = conn.getresponse()
        return response.status, response.read().decode(), dict(response.getheaders())
    finally:
        conn.close()


def ready():
    for _ in range(40):
        try:
            status, page, headers = request("GET", "/")
            if status == 200:
                assert "Physical gate control disabled." in page
                assert headers["Cache-Control"] == "no-store"
                assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
                return page
        except OSError:
            pass
        time.sleep(1)
    raise AssertionError("Dashboard did not become ready")


def csrf(page):
    match = re.search(r'name="csrf" value="([^"]+)"', page)
    assert match, "Missing form token"
    return match.group(1)


def post(path, token, **fields):
    return request("POST", path, {"csrf": token, **fields})[0]


def main(phase):
    page = ready()
    token = csrf(page)
    assert request("GET", "/", auth=False)[0] == 401
    assert request("POST", "/plates/add", {"plate": "CITEST123"}, auth=False)[0] == 401
    assert post("/plates/add", "wrong", plate="CITEST123") == 403
    assert request("GET", "/style.css")[0] == 200
    # Route absence checked without submitting any physical command.
    assert request("GET", "/gate/open")[0] == 404
    if phase == "initial":
        assert "No plates added yet." in page
        assert post("/plates/add", token, plate="CITEST123") == 303
        assert post("/simulation/enable", token) == 303
        assert post("/simulation/run", token) == 303
        page = request("GET", "/")[1]
        assert "CITEST123" in page
        assert "Synthetic arrival accepted (no command sent)" in page
    elif phase == "persisted":
        assert "CITEST123" in page
        assert "Synthetic arrival accepted (no command sent)" in page
        assert post("/plates/disable", token, plate="CITEST123") == 303
        assert post("/simulation/disable", token) == 303
        assert "Demo simulation disabled" in request("GET", "/")[1]
    else:
        raise ValueError("Expected initial or persisted")
    print(f"Dashboard container smoke passed: {phase}")


if __name__ == "__main__":
    main(sys.argv[1])
