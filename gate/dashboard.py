"""Private, simulation-only dashboard. No route can actuate hardware."""
import argparse
import base64
import binascii
from contextlib import closing
from datetime import datetime, timezone
from functools import partial
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import re
import sqlite3
import tempfile
from urllib.parse import parse_qs, urlsplit

from .activity import Activity
from .decision import Allowlist
from .qiachip import QiachipSimulator
from .qiachip_replay import replay

EVENT_LABELS = {
    "plate_added": "Authorized plate saved", "plate_disabled": "Plate disabled",
    "simulation_enabled": "Demo simulation enabled", "simulation_disabled": "Demo simulation disabled",
    "demo_simulated": "Synthetic arrival accepted (no command sent)",
    "demo_blocked": "Synthetic arrival blocked", "recognition_would_open": "Recognition: would open (simulation)",
    "stream_interrupted": "Camera stream interrupted", "recognition_started": "Recognition run started",
    "recognition_stopped": "Recognition run ended", "recognition_error": "Recognition run error",
}

CSS = """
:root{color-scheme:light;--bg:#edf0f2;--paper:#fff;--ink:#172629;--muted:#536469;--accent:#12685d;--line:#dae2e3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1050px;margin:auto;padding:32px 20px 48px}header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:24px}
h1{font-size:clamp(24px,5vw,36px);line-height:1.15;margin:0;letter-spacing:-.04em}h2{font-size:18px;margin:0 0 14px}
p{margin:0 0 12px}.muted{color:var(--muted);font-size:13px}.pill{border:1px solid #bdcfc9;color:#1c5f52;background:#e1f2eb;padding:6px 12px;border-radius:100px;font-size:12px;font-weight:700;white-space:nowrap}
.notice{background:#fff4db;border:1px solid #eed6a1;padding:16px;border-radius:12px;margin-bottom:20px}
.grid{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:16px;align-items:start}
.panel{border:1px solid var(--line);background:var(--paper);padding:20px;border-radius:16px;box-shadow:0 2px 10px #24323809}
.status{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:16px}.status strong{font-size:17px;display:block}
.status .panel{padding:16px}.row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
.row:first-of-type{border-top:0}.label{font-size:13px;color:var(--muted)}.form{display:flex;gap:8px;align-items:center;margin:12px 0 16px}
input{width:100%;min-width:0;background:#f8faf9;border:1px solid #b8c6c5;border-radius:8px;padding:10px;font:inherit;color:var(--ink)}
button{border:1px solid var(--accent);background:var(--accent);color:white;border-radius:8px;padding:10px 14px;font:inherit;font-weight:650;cursor:pointer;white-space:nowrap}
button.secondary{color:var(--accent);background:white}button:disabled{opacity:.5;cursor:not-allowed}
button:focus-visible,input:focus-visible{outline:3px solid #57b7a5;outline-offset:2px}
.plate{font:700 17px ui-monospace,monospace;letter-spacing:.03em}.actions{display:flex;gap:8px;flex-wrap:wrap}
.events{list-style:none;margin:0;padding:0}.events li{border-top:1px solid var(--line);padding:10px 0}.events li:first-child{border-top:0}
time{display:block;color:var(--muted);font-size:12px}.disabled{color:#69787b}
@media(max-width:640px){main{padding:20px 14px 36px}.grid{grid-template-columns:1fr}.status{grid-template-columns:1fr}.status .panel{display:flex;align-items:center;justify-content:space-between;gap:8px}.panel{padding:16px}header{align-items:flex-start}.form button{padding:10px}.pill{padding:5px 8px}}
"""


def demo_arrival():
    # Dedicated fictional car; deliberately independent of real saved plates.
    def row(at, tracks, clear):
        return dict(at=at, healthy=True, gate_view="clear", approach_clear=clear, tracks=tracks,
                    qiachip=dict(observed_at=at, online=True, authenticated=True, position="closed",
                                 independent_feedback=True, open_only_verified=True, safety_verified=True))
    def car(zone):
        return dict(id="synthetic-car", kind="vehicle", zone=zone, plate="DEMO123", confidence=.97)
    rows = [row(0, [], True), row(.5, [], True), row(1, [car("outside")], True),
            row(1.25, [car("approach")], False), row(1.5, [car("approach")], False),
            row(1.75, [car("approach")], False)]
    with tempfile.TemporaryDirectory() as folder:
        sim = QiachipSimulator(Path(folder) / "fictional.sqlite3")
        try:
            return any(e.get("qiachip_result") == "simulated_open_intent"
                       for e in replay(rows, ["DEMO123"], sim, "dashboard-demo"))
        finally:
            sim.close()


def serve_authority(value):
    # Only a single expected Tailscale DNS authority; no paths, spaces, or
    # multiple values. Use the actual Serve HTTPS listener's host[:port].
    if not isinstance(value, str) or not value.isascii() or len(value) > 260:
        raise ValueError("invalid Serve authority")
    match = re.fullmatch(
        r"([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.ts\.net)(?::([1-9][0-9]{0,4}))?",
        value.lower())
    if not match or len(match[1]) > 253 or (match[2] and int(match[2]) > 65535):
        raise ValueError("invalid Serve authority")
    return value.lower()


def serve_login(value):
    # ASCII login token with exact case; never accept lists, whitespace,
    # control characters or an absent identity. No identity is logged.
    return (isinstance(value, str) and 0 < len(value) <= 256 and
            re.fullmatch(r"[A-Za-z0-9_.+@%!-]+", value) is not None)


class Dashboard:
    def __init__(self, allowlist_path, activity_path, password=None, *,
                 expected_serve_host=None, serve_users=None):
        if expected_serve_host is None:
            if serve_users is not None or password is None or len(password) < 16:
                raise ValueError("dashboard password must be at least 16 characters")
        else:
            expected_serve_host = serve_authority(expected_serve_host)
            if password is not None or not serve_users or not all(serve_login(x) for x in serve_users):
                raise ValueError("Serve mode requires a nonempty valid user allowlist and no Basic password")
        self.expected_serve_host = expected_serve_host
        self.serve_users = frozenset(serve_users or ())
        self.allowlist_path = allowlist_path
        self.activity = Activity(activity_path)
        self.password = ("admin:" + password).encode("utf-8") if password is not None else None
        self.csrf = secrets.token_urlsafe(32)
        with closing(Allowlist(allowlist_path)):
            pass

    def authenticated(self, header):
        if self.password is None or not header or not header.startswith("Basic ") or len(header) > 8192:
            return False
        try:
            supplied = base64.b64decode(header[6:], validate=True)
        except (ValueError, binascii.Error):
            return False
        return secrets.compare_digest(supplied, self.password)

    def authorized_serve(self, peer, headers):
        # Trust only the local Serve proxy on the host. A local process can
        # forge these headers, so never expose this listener through anything
        # except private Tailscale Serve, and never use an external bind.
        if self.expected_serve_host is None or peer != "127.0.0.1":
            return False
        hosts = headers.get_all("Host", [])
        logins = headers.get_all("Tailscale-User-Login", [])
        return (len(hosts) == len(logins) == 1 and
                hosts[0].lower() == self.expected_serve_host and
                serve_login(logins[0]) and logins[0] in self.serve_users)

    def form(self, action, label, fields="", secondary=False, disabled=False):
        return (f'<form method="post" action="{action}">'
                f'<input type="hidden" name="csrf" value="{self.csrf}">{fields}'
                f'<button{" class=secondary" if secondary else ""}{" disabled" if disabled else ""}>{label}</button></form>')

    def page(self):
        with closing(Allowlist(self.allowlist_path)) as allowlist:
            entries = allowlist.entries()
        enabled = self.activity.enabled()
        active = sum(bool(value) for _, value in entries)
        rows = []
        for plate, allowed in entries:
            action = "/plates/disable" if allowed else "/plates/add"
            fields = f'<input type="hidden" name="plate" value="{escape(plate, quote=True)}">'
            rows.append(f'<div class="row"><div><div class="plate">{escape(plate)}</div>'
                        f'<div class="label">{"Authorized" if allowed else "Disabled"}</div></div>'
                        + self.form(action, "Disable" if allowed else "Enable", fields, True) + '</div>')
        history = "".join(
            '<li>' + escape(EVENT_LABELS.get(event, "Activity recorded")) +
            '<time>' + datetime.fromtimestamp(at, timezone.utc).strftime("%d %b %H:%M:%S UTC") +
            '</time></li>' for at, event in self.activity.recent()
        )
        toggle = self.form("/simulation/disable" if enabled else "/simulation/enable",
                           "Disable demo" if enabled else "Enable demo", secondary=enabled)
        demo = self.form("/simulation/run", "Run demo arrival", disabled=not enabled)
        return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Gate dashboard</title>
<link rel="stylesheet" href="/style.css"></head><body><main>
<header><div><h1>Gate dashboard</h1><span class="muted">Benincà BULL624SW · QIACHIP KR0548B-2CH-W</span></div>
<span class="pill">Simulation only</span></header>
<div class="notice"><strong>Physical gate control disabled.</strong> No hardware connection or opening/closing command is available.</div>
<section class="status" aria-label="System status">
<div class="panel"><span class="label">Authorized plates</span><strong>{active}</strong></div>
<div class="panel"><span class="label">Gate position</span><strong>Not connected</strong></div>
<div class="panel"><span class="label">Camera / QIACHIP</span><strong>Not verified</strong></div></section>
<div class="grid"><section class="panel"><h2>Authorized plates</h2>
<form class="form" method="post" action="/plates/add"><input type="hidden" name="csrf" value="{self.csrf}">
<input name="plate" aria-label="License plate" placeholder="Enter license plate" maxlength="32" required>
<button>Add plate</button></form>
{''.join(rows) or '<p class="muted">No plates added yet.</p>'}</section>
<div><section class="panel"><h2>Test automation</h2><p class="muted">Runs a fictional authorized arrival through the Part 2 simulator. Does not use your saved plates or contact the gate.</p>
<div class="row"><div><strong>Demo simulation</strong><div class="label">{"Enabled" if enabled else "Disabled"}</div></div>{toggle}</div>
{demo}</section>
<section class="panel" style="margin-top:16px"><h2>Recent activity</h2><ul class="events">
{history or '<li class="muted">No activity yet.</li>'}</ul></section></div></div>
</main></body></html>'''

    def post(self, path, fields):
        if path in ("/plates/add", "/plates/disable"):
            if set(fields) != {"csrf", "plate"}:
                raise ValueError("invalid fields")
            allow = path == "/plates/add"
            with closing(Allowlist(self.allowlist_path)) as allowlist:
                allowlist.set_enabled(fields["plate"], allow)
            self.activity.record("plate_added" if allow else "plate_disabled")
        elif path in ("/simulation/enable", "/simulation/disable", "/simulation/run"):
            if set(fields) != {"csrf"}:
                raise ValueError("invalid fields")
            if path == "/simulation/run":
                self.activity.run_demo(demo_arrival)
            else:
                self.activity.set_enabled(path == "/simulation/enable")
        else:
            return False
        return True


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def log_message(self, *_):
        # Never log credentials, request paths, plates or other user input.
        pass

    def reply(self, code, body="", *, content_type="text/plain; charset=utf-8", headers=()):
        payload = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        if self.app.expected_serve_host is not None:
            if self.app.authorized_serve(self.client_address[0], self.headers):
                return True
            self.reply(403, "Private Tailscale access required.")
            return False
        if self.app.authenticated(self.headers.get("Authorization")):
            return True
        self.reply(401, "Authentication required.", headers=(("WWW-Authenticate", 'Basic realm="Gate dashboard", charset="UTF-8"'),))
        return False

    def do_GET(self):
        if not self.authorized():
            return
        path = urlsplit(self.path).path
        if path == "/":
            self.reply(200, self.app.page(), content_type="text/html; charset=utf-8")
        elif path == "/style.css":
            self.reply(200, CSS, content_type="text/css; charset=utf-8")
        else:
            self.reply(404, "Not found.")

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.reply(415, "Unsupported content type.")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                self.reply(400, "Invalid request size.")
                return
            parsed = parse_qs(self.rfile.read(length).decode("utf-8"), strict_parsing=True,
                              max_num_fields=4, keep_blank_values=True)
            if any(len(values) != 1 for values in parsed.values()):
                raise ValueError("duplicate fields")
            fields = {key: values[0] for key, values in parsed.items()}
        except (ValueError, UnicodeError):
            self.reply(400, "Invalid form.")
            return
        token = fields.get("csrf", "")
        if not token.isascii() or not secrets.compare_digest(token, self.app.csrf):
            self.reply(403, "Invalid form token. Reload the dashboard.")
            return
        try:
            if not self.app.post(urlsplit(self.path).path, fields):
                self.reply(404, "Not found.")
                return
        except ValueError:
            self.reply(400, "Invalid request. Return to dashboard to try again.")
            return
        except sqlite3.Error:
            self.reply(503, "Storage unavailable. Inspect local service logs.")
            return
        self.reply(303, headers=(("Location", "/"),))


def server(app, host="127.0.0.1", port=8098):
    if app.expected_serve_host is not None and host != "127.0.0.1":
        raise ValueError("Serve mode must bind only to host loopback")
    return ThreadingHTTPServer((host, port), partial(Handler, app=app))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/allowlist.sqlite3"))
    parser.add_argument("--activity-db", type=Path, default=Path("data/activity.sqlite3"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--password-file", type=Path)
    mode.add_argument("--serve-host", help="Expected private Tailscale HTTPS authority")
    parser.add_argument("--serve-users-file", type=Path, help="One allowed Tailscale user login per line")
    parser.add_argument("--host", default="127.0.0.1", choices=("127.0.0.1", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=8098)
    args = parser.parse_args()
    try:
        if args.serve_host is not None:
            if args.serve_users_file is None or args.host != "127.0.0.1":
                raise ValueError("Serve mode requires a users file and host loopback")
            raw = args.serve_users_file.read_text(encoding="utf-8")
            if len(raw) > 16384:
                raise ValueError("Serve users file too large")
            users = raw.splitlines()
            app = Dashboard(args.db, args.activity_db, expected_serve_host=args.serve_host,
                            serve_users=users)
        else:
            if args.serve_users_file is not None:
                raise ValueError("Serve users file requires Serve mode")
            password = args.password_file.read_text(encoding="utf-8").rstrip("\r\n")
            app = Dashboard(args.db, args.activity_db, password)
        with server(app, args.host, args.port) as http:
            http.serve_forever()
    except (ValueError, OSError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
