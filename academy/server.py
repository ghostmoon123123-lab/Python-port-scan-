"""PyScan Lab web server: the course UI plus a small JSON API.

Security notes (this app runs code, so it's built like it matters):
  * listens on 127.0.0.1 only, never on your network
  * a random token per launch, kept in an HttpOnly SameSite=Strict cookie,
    so other websites in your browser can't drive the API (CSRF)
  * the Host header must be 127.0.0.1/localhost, which blocks DNS rebinding
  * POSTs need a custom header, so cross-site forms can't send them
"""
import argparse
import getpass
import hmac
import http.cookies
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, missions
from .lab import LabTarget
from .progress import LOCKED_SCOPE, ProgressStore, validate_scope_entry
from .runner import RunManager

PKG = Path(__file__).resolve().parent
STATIC = PKG / "static"
GUARD = PKG / "guard"
REPO = PKG.parent

EXPORTS = {7: "scanner.py", 8: "scanner_v2.py"}
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}

LOCKED_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>PyScan Lab</title>
<style>body{background:#0b0f14;color:#d6dee6;font:15px/1.6 system-ui,sans-serif;display:grid;place-items:center;
height:100vh;margin:0}main{max-width:460px;padding:32px;border:1px solid #1f2a35;border-radius:10px;background:#10161d}
h1{font-size:18px;margin:0 0 8px}code{background:#070a0d;padding:2px 6px;border-radius:4px;color:#3ddc97}</style>
</head><body><main><h1>PyScan Lab is locked</h1><p>Open the link printed in the terminal where you ran
<code>python3 course.py</code>. It contains a one-time token that unlocks this tab.</p>
<p style="color:#8a99a8;font-size:13px">Why? This app runs code on your machine, so only the browser tab
you opened can use it.</p></main></body></html>"""


class App:
    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.port = None
        self.token = secrets.token_urlsafe(24)
        self.lab = LabTarget().start()
        self.store = ProgressStore(self.workspace)
        self.runs = RunManager(self.workspace, self.child_env)
        self.check_lock = threading.Lock()
        self.store.save()

    # ------------------------------------------------------------ helpers
    def ports(self):
        ports = dict(self.lab.ports)
        ports["app"] = self.port
        return ports

    def child_env(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(GUARD)
        env["PYSCAN_SCOPE"] = json.dumps(self.store.snapshot()["scope"])
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env.pop("PYTHONSTARTUP", None)
        return env

    def mission_path(self, mid):
        return self.workspace / f"mission{int(mid)}.py"

    def code_for(self, mid):
        path = self.mission_path(mid)
        if path.exists():
            return path.read_text(encoding="utf-8")
        m = missions.get(mid)
        carry = m.get("carry_from")
        if carry and self.store.snapshot()["missions"].get(str(carry), {}).get("complete"):
            src = self.mission_path(carry)
            if src.exists():
                return f"# Mission {mid} - {m['title']}: built on your Mission {carry} scanner\n" + src.read_text(encoding="utf-8")
        return missions.starter(mid, self.ports())

    def save_code(self, mid, code):
        missions.get(mid)  # validates the id
        path = self.mission_path(mid)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(code, encoding="utf-8")
        os.replace(tmp, path)
        return path

    def state(self):
        return {
            "app": {
                "version": __version__,
                "python": platform.python_version(),
                "workspace": str(self.workspace),
                "user": getpass.getuser(),
                "host": socket.gethostname().split(".")[0],
                "port": self.port,
            },
            "course": missions.public_course(self.ports()),
            "debrief": missions.DEBRIEF,
            "lab": self.ports(),
            "progress": self.store.snapshot(),
            "codes": {str(m["id"]): self.code_for(m["id"]) for m in missions.MISSIONS},
        }

    # ------------------------------------------------------------ checks
    def check(self, mid, step, code, run_id):
        mission = missions.get(mid)
        if not 0 <= step < len(mission["steps"]):
            raise ValueError("no such step")
        path = self.save_code(mid, code)
        run = self.runs.get(run_id) if run_id else None
        last_run = run.summary() if run else {}
        with self.check_lock, self.lab.muted(), tempfile.TemporaryDirectory(prefix="pyscan-check-") as td:
            out = os.path.join(td, "result.json")
            cfg_path = os.path.join(td, "config.json")
            cfg = {"mission": mid, "step": step, "code_path": str(path), "workspace": str(self.workspace),
                   "lab": self.ports(), "last_run": last_run, "out": out}
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            try:
                proc = subprocess.run([sys.executable, "-u", str(PKG / "harness.py"), cfg_path],
                                      cwd=str(self.workspace), env=self.child_env(), timeout=150,
                                      capture_output=True)
                stderr = proc.stderr.decode("utf-8", "replace")
            except subprocess.TimeoutExpired:
                stderr = "timed out"
            try:
                with open(out, encoding="utf-8") as f:
                    result = json.load(f)
            except (OSError, ValueError):
                result = {"passed": False, "results": [{
                    "status": "fail", "label": "The checker couldn't finish",
                    "detail": "Your program may have exited the checker (for example with `os._exit`) or run too long.\n"
                              f"```text\n{stderr[-800:]}\n```", "hint": None}]}
        with self.store.lock:
            ms = self.store.mission(mid)
            if result.get("passed") and step not in ms["done_steps"]:
                ms["done_steps"] = sorted(set(ms["done_steps"]) | {step})
            if not result.get("passed"):
                ms["hints"][str(step)] = max(ms["hints"].get(str(step), 0), 1)  # first failure unlocks the nudge
            self.store.save()
        result["progress"] = self.store.snapshot()
        return result

    def complete(self, mid):
        mission = missions.get(mid)
        with self.store.lock:
            ms = self.store.mission(mid)
            if len(set(ms["done_steps"])) < len(mission["steps"]):
                raise ValueError("Finish every step first.")
            if not all(ms["quiz"].get(str(i), {}).get("correct") for i in range(len(mission["quiz"]))):
                raise ValueError("Answer every quick-check question first.")
            ms["complete"] = True
            ms["completed"] = ms["completed"] or time.time()
            if mid < len(missions.MISSIONS):
                self.store.data["current"] = mid + 1
            self.store.save()
        exported = None
        if mid in EXPORTS and self.mission_path(mid).exists():
            shutil.copyfile(self.mission_path(mid), self.workspace / EXPORTS[mid])
            exported = str(self.workspace / EXPORTS[mid])
        return {"progress": self.store.snapshot(), "exported": exported}


# ====================================================================== HTTP

class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Handler(BaseHTTPRequestHandler):
    server_version = "PyScanLab/" + __version__
    protocol_version = "HTTP/1.1"

    @property
    def app(self):
        return self.server.app

    def log_message(self, fmt, *args):  # keep the terminal clean
        pass

    # ------------------------------------------------------------ plumbing
    def _send(self, status, body, ctype="application/json", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self):
        port = self.app.port
        return self.headers.get("Host", "") in {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    def _cookie_ok(self):
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            return False
        morsel = jar.get(f"pyscan_{self.app.port}")
        return morsel is not None and hmac.compare_digest(morsel.value, self.app.token)

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        port = self.app.port
        return origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 2_000_000:
            raise ApiError(413, "Request too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise ApiError(400, "Bad JSON")
        if not isinstance(data, dict):
            raise ApiError(400, "Bad JSON")
        return data

    # ------------------------------------------------------------ routing
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        try:
            if not self._host_ok():
                return self._send(403, {"error": "Bad Host header"})
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            path = url.path
            if method == "GET" and path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if method == "GET" and path == "/":
                return self._index(query)
            if not path.startswith("/api/"):
                return self._send(404, {"error": "Not found"})
            if not self._cookie_ok():
                return self._send(401, {"error": "Locked: open the link printed in your terminal."})
            if method == "POST" and (self.headers.get("X-PyScan") != "1" or not self._origin_ok()):
                return self._send(403, {"error": "Forbidden"})
            name = path[len("/api/"):]
            handler = getattr(self, f"api_{method.lower()}_{name}", None)
            if handler is None:
                return self._send(404, {"error": "Not found"})
            data = self._body() if method == "POST" else query
            return self._send(200, handler(data))
        except ApiError as e:
            self._send(e.status, {"error": str(e)})
        except (KeyError, ValueError, TypeError) as e:
            self._send(400, {"error": str(e) or "Bad request"})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _index(self, query):
        token = query.get("token")
        if token is not None:
            if hmac.compare_digest(token, self.app.token):
                cookie = (f"pyscan_{self.app.port}={self.app.token}; HttpOnly; SameSite=Strict; Path=/")
                return self._send(303, "", "text/plain", {"Location": "/", "Set-Cookie": cookie})
            return self._send(403, LOCKED_PAGE, "text/html; charset=utf-8")
        if not self._cookie_ok():
            return self._send(401, LOCKED_PAGE, "text/html; charset=utf-8")
        return self._static("index.html")

    def _static(self, name):
        if not re.fullmatch(r"[a-z0-9_-]+\.[a-z0-9]+", name):
            return self._send(404, {"error": "Not found"})
        path = STATIC / name
        if not path.is_file():
            return self._send(404, {"error": "Not found"})
        ctype = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
        headers = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"}
        return self._send(200, path.read_bytes(), ctype, headers)

    # ------------------------------------------------------------ API: state
    def api_get_state(self, q):
        return self.app.state()

    def api_post_save(self, d):
        self.app.save_code(int(d["mission"]), str(d["code"]))
        return {"ok": True}

    def api_post_reset(self, d):
        mid = int(d["mission"])
        code = missions.starter(mid, self.app.ports())
        self.app.save_code(mid, code)
        return {"code": code}

    def api_post_progress(self, d):
        app, action = self.app, d.get("action")
        with app.store.lock:
            if action == "accept_rules":
                app.store.data["accepted_rules"] = True
            elif action == "current":
                mid = int(d["mission"])
                missions.get(mid)
                app.store.data["current"] = mid
                app.store.mission(mid)
            elif action == "hint":
                ms = app.store.mission(int(d["mission"]))
                key = str(int(d["step"]))
                ms["hints"][key] = max(ms["hints"].get(key, 0), min(int(d["tier"]), 2))
            elif action == "quiz":
                mid, qi, choice = int(d["mission"]), int(d["question"]), int(d["choice"])
                question = missions.get(mid)["quiz"][qi]
                ms = app.store.mission(mid)
                entry = ms["quiz"].setdefault(str(qi), {"tries": 0, "correct": False})
                if not entry["correct"]:
                    entry["tries"] += 1
                    entry["correct"] = choice == question["answer"]
            else:
                raise ApiError(400, "Unknown action")
            app.store.save()
        return {"progress": app.store.snapshot()}

    def api_post_complete(self, d):
        return self.app.complete(int(d["mission"]))

    def api_get_solution(self, q):
        mid, step = int(q["mission"]), int(q["step"])
        code = missions.solution(mid, step, self.app.ports())
        with self.app.store.lock:
            ms = self.app.store.mission(mid)
            if step not in ms["revealed"]:
                ms["revealed"].append(step)
            self.app.store.save()
        return {"code": code, "progress": self.app.store.snapshot()}

    def api_post_scope(self, d):
        store = self.app.store
        with store.lock:
            scope = list(store.data.get("scope", []))
            if "add" in d:
                entry, err = validate_scope_entry(d["add"])
                if err:
                    raise ApiError(400, err)
                if entry not in scope:
                    scope.append(entry)
            if "remove" in d:
                entry = str(d["remove"])
                if entry in LOCKED_SCOPE:
                    raise ApiError(400, "The course needs 127.0.0.0/8 (your own machine).")
                scope = [s for s in scope if s != entry]
            store.data["scope"] = scope
            store.save()
        return {"scope": scope}

    def api_get_lab(self, q):
        events, last = self.app.lab.events_since(int(q.get("since", 0)))
        return {"events": events, "last": last}

    # ------------------------------------------------------------ API: running code
    def api_post_run(self, d):
        mid = int(d["mission"])
        path = self.app.save_code(mid, str(d["code"]))
        run = self.app.runs.start(path, path.name)
        return {"run": run.id, "file": path.name}

    def api_get_poll(self, q):
        run = self.app.runs.get(q["run"])
        if run is None:
            raise ApiError(404, "No such run")
        return run.poll(int(q.get("since", 0)), timeout=min(float(q.get("wait", 20)), 25))

    def api_post_stdin(self, d):
        run = self.app.runs.get(d["run"])
        if run is None:
            raise ApiError(404, "No such run")
        if d.get("eof"):
            run.close_stdin()
            return {"ok": True}
        return {"ok": run.write(str(d.get("data", "")))}

    def api_post_signal(self, d):
        run = self.app.runs.get(d["run"])
        if run is None:
            raise ApiError(404, "No such run")
        run.signal("kill" if d.get("kind") == "kill" else "int")
        return {"ok": True}

    def api_post_check(self, d):
        return self.app.check(int(d["mission"]), int(d["step"]), str(d["code"]), d.get("run"))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _banner(app, url, browser=True):
    lab = app.lab.ports
    parts = [f"{name} {lab[name]}" for name in ("ftp", "ssh", "smtp", "http", "closed", "filtered") if name in lab]
    line = "-" * 64
    return "\n".join([
        "",
        "  " + line,
        "  PyScan Lab  |  build a TCP port scanner in Python",
        "  " + line,
        f"  Course      {url}",
        f"  Workspace   {app.workspace}",
        f"  Lab target  127.0.0.1  " + "  ".join(parts),
        f"  Python      {platform.python_version()} ({sys.executable})",
        "",
        ("  Opening your browser. If it doesn't open, copy the Course link above." if browser
         else "  Open the Course link above in your browser."),
        "  Press Ctrl+C here to stop. Your progress is saved as you go.",
        "",
    ])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 course.py",
                                 description="PyScan Lab: a hands-on course where you build a TCP port scanner.")
    ap.add_argument("--port", type=int, default=7331, help="port for the course UI (default 7331)")
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser automatically")
    ap.add_argument("--workspace", default=str(REPO / "workspace"), help="where your code and progress are saved")
    args = ap.parse_args(argv)

    app = App(args.workspace)
    server = None
    for port in range(args.port, args.port + 25):
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit(f"Could not find a free port near {args.port}. Try: python3 course.py --port 8800")
    server.app = app
    app.port = server.server_address[1]
    url = f"http://127.0.0.1:{app.port}/?token={app.token}"
    print(_banner(app, url, not args.no_browser), flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\n  Stopping PyScan Lab. Progress saved in", app.workspace)
    finally:
        app.runs.shutdown()
        app.lab.stop()
        server.server_close()
