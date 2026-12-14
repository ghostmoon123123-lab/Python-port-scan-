"""The toolkit mission checks are written with.

Runs inside the harness subprocess, never inside the web server:
  * static checks on the learner's code with `ast` (nothing is executed)
  * full program runs in a child process, with typed-in input and a timeout
  * function calls in a thread, with `input()` patched and a timeout
  * throwaway test servers (open, closed, filtered, banner) on 127.0.0.1
"""
import ast
import builtins
import io
import os
import random
import re
import socket
import subprocess
import sys
import threading
import time

IP = "127.0.0.1"


class StopCheck(Exception):
    """End a check early: a prerequisite failed, so later checks would only add noise."""


# --------------------------------------------------------------------------
# Output capture + fake input for in-process calls
# --------------------------------------------------------------------------

class _Capture(io.TextIOBase):
    def __init__(self):
        self._parts = []
        self._lock = threading.Lock()

    def write(self, s):
        with self._lock:
            self._parts.append(str(s))
        return len(s)

    def flush(self):
        pass

    def writable(self):
        return True

    def getvalue(self):
        with self._lock:
            return "".join(self._parts)


OUT = _Capture()
_FEED = []


def _fake_input(prompt=""):
    OUT.write(str(prompt))
    if not _FEED:
        raise EOFError("the checker had nothing more to type")
    value = _FEED.pop(0)
    OUT.write(value + "\n")
    return value


def install_sandbox():
    builtins.input = _fake_input
    sys.stdout = OUT


# --------------------------------------------------------------------------
# Result objects
# --------------------------------------------------------------------------

def numbers_in(text):
    return {int(n) for n in re.findall(r"\b\d+\b", text)}


def clip(text, lines=14, chars=900):
    text = text.rstrip("\n")
    rows = text.split("\n")
    if len(rows) > lines:
        rows = rows[:lines] + [f"... ({len(rows) - lines} more lines)"]
    text = "\n".join(rows)
    if len(text) > chars:
        text = text[:chars] + " ..."
    return text


class RunResult:
    def __init__(self, out, err, rc, timed_out, duration, stdin, asks_input=True):
        self.out, self.err, self.rc = out, err, rc
        self.timed_out, self.duration, self.stdin = timed_out, duration, stdin
        self.asks_input = asks_input

    @property
    def ok(self):
        return self.rc == 0 and not self.timed_out

    @property
    def lines(self):
        return self.out.splitlines()

    @property
    def numbers(self):
        return numbers_in(self.out)

    @property
    def error(self):
        """Last line of a traceback, e.g. "NameError: name 'x' is not defined"."""
        for line in reversed(self.err.strip().splitlines()):
            if line.strip():
                return line.strip()
        return ""

    @property
    def error_type(self):
        m = re.match(r"([\w.]+)(:|$)", self.error)
        return m.group(1) if m else ""

    def typed(self):
        values = [v for v in self.stdin.split("\n") if v != ""]
        return ", ".join(f"`{v}`" for v in values) if values else "nothing"

    def transcript(self):
        body = clip(self.out) or "(no output)"
        intro = f"I ran your program and typed: {self.typed()}" if self.asks_input else "I ran your program. Output:"
        msg = f"{intro}\n```text\n{body}\n```"
        if self.err.strip() and not self.ok:
            msg += f"\nError: `{self.error}`"
        return msg


class CallResult:
    def __init__(self, value=None, exc=None, timed_out=False, duration=0.0, output=""):
        self.value, self.exc, self.timed_out = value, exc, timed_out
        self.duration, self.output = duration, output

    @property
    def exc_type(self):
        return type(self.exc).__name__ if self.exc is not None else ""

    @property
    def raised(self):
        return self.exc is not None


class Loaded:
    def __init__(self, ns, exc, timed_out, output):
        self.ns, self.exc, self.timed_out, self.output = ns, exc, timed_out, output


# --------------------------------------------------------------------------
# Test servers
# --------------------------------------------------------------------------

class _Listener:
    def __init__(self, sock, banner=None):
        self.sock = sock
        self.banner = banner
        sock.listen(64)
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        try:
            if self.banner:
                conn.sendall(self.banner)
            conn.settimeout(6)
            conn.recv(1024)
        except OSError:
            pass
        finally:
            conn.close()


def _bind(port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((IP, port))
    return s


# --------------------------------------------------------------------------
# The context handed to every check
# --------------------------------------------------------------------------

class Ctx:
    def __init__(self, cfg):
        self.cfg = cfg
        self.path = cfg["code_path"]
        self.workspace = cfg.get("workspace") or os.path.dirname(self.path)
        with open(self.path, encoding="utf-8") as f:
            self.src = f.read()
        self.lab = cfg.get("lab") or {}
        self.last_run = cfg.get("last_run") or {}
        self.results = []
        self.load_inputs = []
        self.run_stdin = ""
        self._loaded = {}
        self._keep = []
        self.syntax_error = None
        try:
            self.tree = ast.parse(self.src, filename=os.path.basename(self.path))
        except SyntaxError as e:
            self.tree = None
            self.syntax_error = e
        self._index()

    # ---------------------------------------------------------- results
    def _add(self, status, label, detail=None, hint=None):
        self.results.append({"status": status, "label": label, "detail": detail, "hint": hint})

    def ok(self, label, detail=None):
        self._add("pass", label, detail)

    def fail(self, label, detail=None, hint=None):
        self._add("fail", label, detail, hint)

    def warn(self, label, detail=None, hint=None):
        self._add("warn", label, detail, hint)

    def expect(self, cond, label, detail=None, hint=None):
        if cond:
            self.ok(label)
        else:
            self.fail(label, detail, hint)
        return bool(cond)

    def require(self, cond, label, detail=None, hint=None):
        if not self.expect(cond, label, detail, hint):
            raise StopCheck()

    def stop(self, label, detail=None, hint=None):
        self.fail(label, detail, hint)
        raise StopCheck()

    @property
    def passed(self):
        return bool(self.results) and all(r["status"] != "fail" for r in self.results)

    # ---------------------------------------------------------- AST
    def _index(self):
        self._nodes = []  # (node, enclosing function name or None)
        if self.tree is None:
            return

        def visit(node, fn):
            for child in ast.iter_child_nodes(node):
                self._nodes.append((child, fn))
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    visit(child, child.name)
                else:
                    visit(child, fn)

        visit(self.tree, None)

    def nodes(self, kind, within=None, toplevel=False):
        out = []
        for node, fn in self._nodes:
            if not isinstance(node, kind):
                continue
            if toplevel and fn is not None:
                continue
            if within is not None and fn != within:
                continue
            out.append(node)
        return out

    @staticmethod
    def call_name(call):
        f = call.func
        if isinstance(f, ast.Name):
            return f.id
        if isinstance(f, ast.Attribute):
            return f.attr
        return ""

    @staticmethod
    def dotted(node):
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            parts.append(node.id)
        return ".".join(reversed(parts))

    def calls(self, name, within=None, toplevel=False):
        return [c for c in self.nodes(ast.Call, within, toplevel) if self.call_name(c) == name]

    def func(self, name):
        for node in self.nodes((ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == name:
                return node
        return None

    @staticmethod
    def nparams(fn):
        return len(fn.args.args)

    def imports(self, module):
        for node in self.nodes((ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import) and any(a.name.split(".")[0] == module for a in node.names):
                return True
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == module:
                return True
        return False

    def assigns(self, name):
        out = []
        for node in self.nodes((ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id == name:
                    out.append(node)
        return out

    @staticmethod
    def contains_call(node, name):
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and Ctx.call_name(sub) == name:
                return True
        return False

    @staticmethod
    def uses_name(node, name):
        return any(isinstance(sub, ast.Name) and sub.id == name for sub in ast.walk(node))

    def fstring_uses(self, name):
        for js in self.nodes(ast.JoinedStr):
            for part in js.values:
                if isinstance(part, ast.FormattedValue) and self.uses_name(part.value, name):
                    return True
        return False

    def list_literal(self, name):
        for node in self.assigns(name):
            value = getattr(node, "value", None)
            if isinstance(value, ast.List):
                return [e.value if isinstance(e, ast.Constant) else None for e in value.elts]
        return None

    def for_loops(self, over=None, over_call=None):
        out = []
        for node in self.nodes(ast.For):
            it = node.iter
            if over and isinstance(it, ast.Name) and it.id == over:
                out.append(node)
            elif over_call and isinstance(it, ast.Call) and self.call_name(it) == over_call:
                out.append(node)
            elif over is None and over_call is None:
                out.append(node)
        return out

    def catches(self, error):
        """Try statements whose handlers name `error` (e.g. 'ValueError', 'gaierror')."""
        found = []
        for node in self.nodes(ast.Try):
            for h in node.handlers:
                names = []
                if h.type is not None:
                    types = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
                    names = [self.dotted(t).split(".")[-1] for t in types]
                if error in names:
                    found.append(node)
        return found

    def broad_handlers(self):
        out = []
        for node in self.nodes(ast.ExceptHandler):
            if node.type is None or self.dotted(node.type) in ("Exception", "BaseException"):
                out.append(node)
        return out

    def literal_default(self, fn, index=-1):
        defaults = fn.args.defaults
        if not defaults:
            return None
        node = defaults[index]
        return node.value if isinstance(node, ast.Constant) else None

    # ---------------------------------------------------------- running code
    def env(self):
        return dict(os.environ)

    def run(self, stdin=None, timeout=10):
        stdin = self.run_stdin if stdin is None else stdin
        started = time.time()
        try:
            p = subprocess.run(
                [sys.executable, "-u", self.path], input=stdin.encode(), capture_output=True,
                timeout=timeout, cwd=self.workspace, env=self.env(),
            )
            out, err, rc, timed_out = p.stdout, p.stderr, p.returncode, False
        except subprocess.TimeoutExpired as e:
            out, err, rc, timed_out = e.stdout or b"", e.stderr or b"", None, True
        dec = lambda b: b.decode("utf-8", "replace") if isinstance(b, bytes) else (b or "")
        return RunResult(dec(out), dec(err), rc, timed_out, time.time() - started, stdin, bool(self.calls("input")))

    def must_run(self, r, label="Your program runs without errors"):
        if r.timed_out:
            self.stop(label, f"It was still running after {r.duration:.0f}s.\n{r.transcript()}",
                      "Is it waiting for more input than the task asks for, stuck in a loop, or connecting with no timeout?")
        if r.rc != 0:
            hint = None
            if r.error_type == "EOFError":
                hint = "Your program asked for more input than the task describes. Check the number and order of your input() calls."
            self.stop(label, r.transcript(), hint)
        self.ok(label)
        return r

    def load(self, inputs=None, timeout=6):
        """Execute the learner's file in-process (input patched) and return its namespace."""
        inputs = list(self.load_inputs if inputs is None else inputs)
        key = tuple(inputs)
        if key in self._loaded:
            return self._loaded[key]
        ns = {"__name__": "__pyscan_check__", "__file__": self.path, "__builtins__": builtins}
        box = {}
        _FEED[:] = inputs
        mark = len(OUT.getvalue())

        def target():
            try:
                exec(compile(self.src, self.path, "exec"), ns)
            except BaseException as e:  # noqa: BLE001 - learner code can raise anything
                box["exc"] = e

        t = threading.Thread(target=target, daemon=True)
        t.start()
        t.join(timeout)
        loaded = Loaded(ns, box.get("exc"), t.is_alive(), OUT.getvalue()[mark:])
        self._loaded[key] = loaded
        return loaded

    def need_fn(self, name, nparams=None, example=None):
        node = self.func(name)
        sig = example or f"{name}(...)"
        if node is None:
            self.stop(f"Defines `{name}()`", None,
                      f"Write a function that starts with `def {sig}:`. The name must match exactly.")
        if nparams is not None and self.nparams(node) < nparams:
            self.stop(f"`{name}()` takes {nparams} parameter{'s' if nparams != 1 else ''}",
                      f"Yours takes {self.nparams(node)}.", f"The first line should look like `def {sig}:`")
        loaded = self.load()
        if not callable(loaded.ns.get(name)):
            detail = None
            if loaded.exc is not None:
                detail = f"Your code stopped with `{type(loaded.exc).__name__}: {loaded.exc}` before reaching `{name}`."
            self.stop(f"Defines `{name}()`", detail, "Define the function near the top, before the code that uses it.")
        self.ok(f"Defines `{name}()`")
        return node

    def call(self, name, *args, inputs=(), timeout=5, ns=None):
        loaded = ns or self.load()
        fn = loaded.ns.get(name)
        _FEED[:] = list(inputs)
        mark = len(OUT.getvalue())
        box = {}

        def target():
            t0 = time.perf_counter()
            try:
                box["value"] = fn(*args)
            except BaseException as e:  # noqa: BLE001
                box["exc"] = e
            box["dt"] = time.perf_counter() - t0

        started = time.perf_counter()
        t = threading.Thread(target=target, daemon=True)
        t.start()
        t.join(timeout)
        if t.is_alive():
            return CallResult(timed_out=True, duration=time.perf_counter() - started,
                              output=OUT.getvalue()[mark:])
        return CallResult(box.get("value"), box.get("exc"), False, box.get("dt", 0.0), OUT.getvalue()[mark:])

    @staticmethod
    def show_call(name, *args):
        return f"{name}({', '.join(repr(a) for a in args)})"

    # ---------------------------------------------------------- test servers
    def open_port(self, banner=None):
        s = _bind()
        self._keep.append(_Listener(s, banner))
        return s.getsockname()[1]

    def closed_port(self):
        s = _bind()  # bound, not listening: SYN gets RST
        self._keep.append(s)
        return s.getsockname()[1]

    def filtered_port(self):
        from .lab import fill_backlog, probe_is_silent

        for _ in range(3):
            s = _bind()
            s.listen(0)
            port = s.getsockname()[1]
            fillers = fill_backlog(port)
            self._keep.extend([s] + fillers)
            if probe_is_silent(port, 0.2):
                return port
        return None

    def port_block(self, size, open_offsets, banners=None):
        """Reserve `size` consecutive ports; listen on `open_offsets`, leave the rest closed."""
        banners = banners or {}
        for _ in range(300):
            base = random.randint(20000, 30000)
            socks = []
            try:
                for i in range(size):
                    socks.append(_bind(base + i))
            except OSError:
                for s in socks:
                    s.close()
                continue
            for i, s in enumerate(socks):
                if i in open_offsets:
                    self._keep.append(_Listener(s, banners.get(i)))
                else:
                    self._keep.append(s)
            return base
        raise RuntimeError("could not reserve a block of free ports")
