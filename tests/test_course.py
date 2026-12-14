"""Self-tests for PyScan Lab. Standard library only.

    python3 -m unittest discover -s tests -v

They start a private lab target and a private course server on free ports, so they
can run while the course itself is open.
"""
import ast
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from academy import missions  # noqa: E402
from academy.lab import LabTarget  # noqa: E402
from academy.progress import validate_scope_entry  # noqa: E402

GUARD = REPO / "academy" / "guard"
HARNESS = REPO / "academy" / "harness.py"
SCOPE = ["127.0.0.0/8", "::1", "scanme.nmap.org"]


def child_env(scope=SCOPE):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(GUARD)
    env["PYSCAN_SCOPE"] = json.dumps(scope)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class LabMixin:
    @classmethod
    def setUpClass(cls):
        cls.lab = LabTarget().start()
        cls.ports = dict(cls.lab.ports, app=1)
        cls.tmp = tempfile.TemporaryDirectory(prefix="pyscan-test-")
        cls.ws = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.lab.stop()
        cls.tmp.cleanup()

    def check(self, mid, step, code, last_run=None):
        """Run the real checker on `code` for one step, the way the app does."""
        path = self.ws / f"mission{mid}.py"
        path.write_text(code, encoding="utf-8")
        out = self.ws / "result.json"
        if out.exists():
            out.unlink()
        cfg = {"mission": mid, "step": step, "code_path": str(path), "workspace": str(self.ws),
               "lab": self.ports, "out": str(out),
               # what the app would remember from the learner's last run (used by 4.0 and 6.0)
               "last_run": last_run if last_run is not None else
               {"output": "ValueError: invalid literal for int()", "stopped": True, "duration": 9.0}}
        cfg_path = self.ws / "config.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(HARNESS), str(cfg_path)], cwd=str(self.ws),
                              env=child_env(), capture_output=True, text=True, timeout=150)
        self.assertTrue(out.exists(), f"checker produced no result:\n{proc.stderr[-1500:]}")
        return json.loads(out.read_text(encoding="utf-8"))


def failures(result):
    return [(r["label"], r.get("detail")) for r in result["results"] if r["status"] == "fail"]


# --------------------------------------------------------------------------- content
class ContentTests(unittest.TestCase):
    PORTS = {"ftp": 2121, "ssh": 2222, "smtp": 2525, "http": 8080, "closed": 2223, "filtered": 9999, "app": 7331}

    def test_eight_missions_in_order(self):
        self.assertEqual([m["id"] for m in missions.MISSIONS], list(range(1, 9)))

    def test_every_step_is_complete(self):
        for m in missions.MISSIONS:
            for i, st in enumerate(m["steps"]):
                with self.subTest(mission=m["id"], step=i):
                    for key in ("title", "concept", "why", "task", "hints", "solution"):
                        self.assertTrue(st.get(key), f"missing {key}")
                    self.assertEqual(len(st["hints"]), 2, "a nudge and a bigger hint")

    def test_solutions_and_starters_are_valid_python(self):
        for m in missions.MISSIONS:
            ast.parse(missions.starter(m["id"], self.PORTS))
            for i in range(len(m["steps"])):
                with self.subTest(mission=m["id"], step=i):
                    code = missions.solution(m["id"], i, self.PORTS)
                    ast.parse(code)
                    self.assertNotIn("{{", code)

    def test_quizzes(self):
        for m in missions.MISSIONS:
            with self.subTest(mission=m["id"]):
                self.assertTrue(2 <= len(m["quiz"]) <= 3)
                for q in m["quiz"]:
                    self.assertIn(q["answer"], range(len(q["options"])))
                self.assertTrue(m.get("field"), "real-world note")

    def test_public_course_hides_answers(self):
        blob = json.dumps(missions.public_course(self.PORTS))
        self.assertNotIn('"solution"', blob)
        self.assertNotIn("{{", blob)


# --------------------------------------------------------------------------- checker
class ReferenceSolutionTests(LabMixin, unittest.TestCase):
    """Every reference answer must pass its own step's checks."""

    def test_all_reference_solutions_pass(self):
        for m in missions.MISSIONS:
            for i in range(len(m["steps"])):
                with self.subTest(mission=m["id"], step=i):
                    result = self.check(m["id"], i, missions.solution(m["id"], i, self.ports))
                    self.assertTrue(result["passed"], failures(result))


class MistakeTests(LabMixin, unittest.TestCase):
    """Classic beginner mistakes must be caught, not waved through."""

    def broken(self, mid, step, old, new):
        code = missions.solution(mid, step, self.ports)
        self.assertIn(old, code, "test is out of date with the reference solution")
        return self.check(mid, step, code.replace(old, new, 1))

    def test_range_off_by_one(self):
        self.assertFalse(self.broken(2, 2, "range(20, 26)", "range(20, 25)")["passed"])

    def test_port_validation_edge(self):
        self.assertFalse(self.broken(3, 1, "1 <= port <= 65535", "1 < port < 65535")["passed"])

    def test_check_port_without_return(self):
        self.assertFalse(self.broken(5, 2, "    return result == 0", "    print(result == 0)")["passed"])

    def test_no_timeout(self):
        self.assertFalse(self.broken(6, 1, "    s.settimeout(1)\n", "")["passed"])

    def test_scan_misses_last_port(self):
        self.assertFalse(self.broken(7, 1, "range(start, end + 1)", "range(start, end)")["passed"])

    def test_banner_grab_without_error_handling(self):
        old = ('    try:\n        s.connect((ip, port))\n        banner = s.recv(1024).decode(errors="ignore").strip()\n'
               '    except OSError:\n        banner = ""\n')
        new = '    s.connect((ip, port))\n    banner = s.recv(1024).decode(errors="ignore").strip()\n'
        self.assertFalse(self.broken(8, 1, old, new)["passed"])

    def test_syntax_error_is_reported(self):
        result = self.check(1, 0, 'print("PyScan v0.1"\n')
        self.assertFalse(result["passed"])
        self.assertTrue(failures(result))


# --------------------------------------------------------------------------- lab + guard
class LabAndGuardTests(LabMixin, unittest.TestCase):
    def run_py(self, code, scope=SCOPE):
        return subprocess.run([sys.executable, "-c", code], env=child_env(scope), capture_output=True,
                              text=True, timeout=30)

    def test_lab_ports_behave(self):
        p = self.ports
        code = f"""
import socket
def rc(port, t=1.0):
    s = socket.socket(); s.settimeout(t); r = s.connect_ex(("127.0.0.1", port)); s.close(); return r
print(rc({p['ssh']}), rc({p['closed']}) != 0, rc({p['filtered']}, 0.5) != 0)
s = socket.create_connection(("127.0.0.1", {p['ftp']}), timeout=2)
print(s.recv(100).decode().startswith("220"))
"""
        out = self.run_py(code).stdout.split()
        self.assertEqual(out, ["0", "True", "True", "True"])

    def test_filtered_port_times_out_instead_of_refusing(self):
        code = f"""
import socket, time
s = socket.socket(); s.settimeout(0.5); t = time.time()
r = s.connect_ex(("127.0.0.1", {self.ports['filtered']}))
print(r != 111, time.time() - t >= 0.4)
"""
        self.assertEqual(self.run_py(code).stdout.split(), ["True", "True"])

    def test_scope_guard_blocks_out_of_scope_hosts(self):
        # 203.0.113.0/24 is a documentation range: never a real host, even if the guard failed.
        code = """
import socket
s = socket.socket(); s.settimeout(1)
print(s.connect_ex(("203.0.113.7", 80)))
try:
    socket.socket().connect(("203.0.113.7", 80))
except PermissionError:
    print("PermissionError")
"""
        proc = self.run_py(code, scope=["127.0.0.0/8"])
        self.assertEqual(proc.stdout.split(), ["13", "PermissionError"])
        self.assertIn("[scope guard] BLOCKED", proc.stdout + proc.stderr)

    def test_scope_guard_allows_localhost(self):
        code = f"import socket\nprint(socket.socket().connect_ex(('127.0.0.1', {self.ports['ssh']})))"
        self.assertEqual(self.run_py(code, scope=["127.0.0.0/8"]).stdout.strip(), "0")

    def test_scope_entries_are_validated(self):
        for bad in ("0.0.0.0/0", "10.0.0.0/8", "not a host!", ""):
            with self.subTest(entry=bad):
                entry, error = validate_scope_entry(bad)
                self.assertIsNone(entry)
                self.assertTrue(error)
        for good in ("192.168.56.101", "192.168.56.0/24", "scanme.nmap.org"):
            with self.subTest(entry=good):
                self.assertEqual(validate_scope_entry(good), (good, None))


# --------------------------------------------------------------------------- web app
class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from academy.server import App, Handler, Server
        cls.tmp = tempfile.TemporaryDirectory(prefix="pyscan-ws-")
        cls.app = App(cls.tmp.name)
        cls.server = Server(("127.0.0.1", 0), Handler)
        cls.server.app = cls.app
        cls.app.port = cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        cls.thread.start()
        status, headers, _ = cls.req("GET", f"/?token={cls.app.token}")
        assert status == 303, status
        cls.cookie = headers["Set-Cookie"].split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.app.runs.shutdown()
        cls.app.lab.stop()
        cls.tmp.cleanup()

    @classmethod
    def req(cls, method, path, body=None, headers=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=30)
        h = {"Host": host or f"127.0.0.1:{cls.port}"}
        h.update(headers or {})
        data = None if body is None else json.dumps(body).encode()
        if data is not None:
            h["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        payload = r.read()
        conn.close()
        return r.status, dict(r.getheaders()), payload

    def api(self, method, path, body=None, **extra):
        headers = {"Cookie": self.cookie, "X-PyScan": "1"}
        headers.update(extra)
        return self.req(method, path, body, headers)

    def test_login_cookie_is_locked_down(self):
        status, headers, _ = self.req("GET", f"/?token={self.app.token}")
        self.assertEqual(status, 303)
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)

    def test_requires_token(self):
        self.assertEqual(self.req("GET", "/api/state")[0], 401)
        self.assertEqual(self.req("GET", "/?token=wrong")[0], 403)

    def test_rejects_foreign_host_header(self):
        status = self.req("GET", "/api/state", headers={"Cookie": self.cookie}, host="evil.example")[0]
        self.assertEqual(status, 403)

    def test_post_needs_custom_header_and_same_origin(self):
        body = {"mission": 1, "code": "print(1)"}
        self.assertEqual(self.req("POST", "/api/save", body, {"Cookie": self.cookie})[0], 403)
        status = self.api("POST", "/api/save", body, Origin="http://evil.example")[0]
        self.assertEqual(status, 403)
        self.assertEqual(self.api("POST", "/api/save", body)[0], 200)

    def test_csp_and_static_files(self):
        status, headers, _ = self.api("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))
        self.assertEqual(self.api("GET", "/static/app.js")[0], 200)
        self.assertEqual(self.api("GET", "/static/..%2Fserver.py")[0], 404)

    def test_state(self):
        status, _, body = self.api("GET", "/api/state")
        self.assertEqual(status, 200)
        state = json.loads(body)
        self.assertEqual(len(state["course"]), 8)

    def test_run_with_input(self):
        code = 'name = input("Target IP: ")\nprint(f"[*] Target: {name}")\n'
        status, _, body = self.api("POST", "/api/run", {"mission": 1, "code": code})
        self.assertEqual(status, 200)
        run = json.loads(body)["run"]
        self.api("POST", "/api/stdin", {"run": run, "data": "127.0.0.1\n"})
        out, since, deadline = "", 0, time.time() + 20
        while time.time() < deadline:
            poll = json.loads(self.api("GET", f"/api/poll?run={run}&since={since}&wait=1")[2])
            out += "".join(text for _, text in poll["events"])
            since = poll["next"]
            if poll["done"]:
                break
        self.assertIn("[*] Target: 127.0.0.1", out)
        self.assertEqual(poll["exit"]["code"], 0)

    def test_scope_rejects_huge_ranges(self):
        self.assertEqual(self.api("POST", "/api/scope", {"add": "0.0.0.0/0"})[0], 400)


if __name__ == "__main__":
    unittest.main()
