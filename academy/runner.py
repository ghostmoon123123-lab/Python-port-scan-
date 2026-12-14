"""Runs learner code as a real python3 process and streams its output.

Output is buffered per run; the browser long-polls for new chunks, and can
send stdin lines, Ctrl+C (SIGINT) or Ctrl+D (EOF).
"""
import codecs
import itertools
import os
import signal
import subprocess
import sys
import threading
import time

MAX_OUTPUT = 2_000_000  # characters; protects the browser from runaway print loops
_ids = itertools.count(1)


class Run:
    def __init__(self, argv, cwd, env, label):
        self.id = str(next(_ids))
        self.label = label
        self.events = []  # [stream, text]: stream is "out", "err" or "sys"
        self.cond = threading.Condition()
        self.done = False
        self.exit = None
        self.size = 0
        self.stopped = False
        self.started = time.time()
        self.proc = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, bufsize=0, start_new_session=(os.name == "posix"),
        )
        self._pumps = [
            threading.Thread(target=self._pump, args=(self.proc.stdout, "out"), daemon=True),
            threading.Thread(target=self._pump, args=(self.proc.stderr, "err"), daemon=True),
        ]
        for t in self._pumps:
            t.start()
        threading.Thread(target=self._wait, daemon=True).start()

    # ------------------------------------------------------------ output
    def _pump(self, pipe, stream):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        fd = pipe.fileno()
        while True:
            try:
                chunk = os.read(fd, 8192)
            except OSError:
                break
            if not chunk:
                break
            self._emit(stream, decoder.decode(chunk))
        tail = decoder.decode(b"", final=True)
        if tail:
            self._emit(stream, tail)

    def _emit(self, stream, text):
        if not text:
            return
        kill = False
        with self.cond:
            if self.size >= MAX_OUTPUT:
                return
            self.size += len(text)
            self.events.append([stream, text])
            if self.size >= MAX_OUTPUT:
                self.events.append(["sys", "\n[output limit reached: stopping the program]\n"])
                kill = True
            self.cond.notify_all()
        if kill:
            self.signal("kill")

    def _wait(self):
        rc = self.proc.wait()
        for t in self._pumps:
            t.join(timeout=2)
        with self.cond:
            self.done = True
            self.exit = {
                "code": rc,
                "signal": -rc if rc is not None and rc < 0 else None,
                "stopped": self.stopped,
                "duration": round(time.time() - self.started, 2),
            }
            self.cond.notify_all()

    def poll(self, since, timeout=20.0):
        with self.cond:
            self.cond.wait_for(lambda: len(self.events) > since or self.done, timeout=timeout)
            return {
                "events": self.events[since:],
                "next": len(self.events),
                "done": self.done and since + len(self.events[since:]) >= len(self.events),
                "exit": self.exit,
            }

    def output_text(self, limit=20000):
        with self.cond:
            text = "".join(t for _, t in self.events)
        return text[-limit:]

    def summary(self):
        return {
            "output": self.output_text(),
            "code": self.exit["code"] if self.exit else None,
            "stopped": self.stopped,
            "duration": self.exit["duration"] if self.exit else round(time.time() - self.started, 2),
        }

    # ------------------------------------------------------------ control
    def write(self, data):
        try:
            self.proc.stdin.write(data.encode("utf-8"))
            self.proc.stdin.flush()
            return True
        except (BrokenPipeError, OSError, ValueError):
            return False

    def close_stdin(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass

    def signal(self, kind):
        if self.proc.poll() is not None:
            return
        if kind == "int":
            self.stopped = True
            self._send(signal.SIGINT)
            threading.Timer(2.0, self._escalate).start()
        else:
            self.stopped = True
            self._send(signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)

    def _escalate(self):
        if self.proc.poll() is None:
            self._send(signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)

    def _send(self, sig):
        try:
            if os.name == "posix":
                os.killpg(self.proc.pid, sig)
            else:
                self.proc.send_signal(sig)
        except (ProcessLookupError, PermissionError, OSError):
            pass


class RunManager:
    def __init__(self, cwd, env_factory):
        self.cwd = cwd
        self.env_factory = env_factory
        self.runs = {}
        self.lock = threading.Lock()

    def start(self, script_path, label):
        with self.lock:
            for run in self.runs.values():
                if not run.done:
                    run.signal("kill")
            run = Run([sys.executable, "-u", str(script_path)], str(self.cwd), self.env_factory(), label)
            self.runs[run.id] = run
            for old in sorted(self.runs, key=int)[:-6]:
                if self.runs[old].done:
                    del self.runs[old]
            return run

    def get(self, run_id):
        return self.runs.get(str(run_id))

    def shutdown(self):
        for run in list(self.runs.values()):
            run.signal("kill")
