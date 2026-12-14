"""The lab target: practice services on 127.0.0.1 that are always safe to scan.

open ports     ftp / ssh / smtp send a banner on connect; http answers requests
closed port    bound but not listening, so the kernel answers SYN with RST
filtered port  a listener whose accept queue is full, so SYNs are silently
               dropped: exactly what a firewall DROP rule looks like to a scanner

Only open ports can see a connection, so only they write to the lab log.
"""
import collections
import contextlib
import socket
import threading
import time

HOST = "127.0.0.1"

SERVICES = [
    # name, preferred port, banner sent on connect (None = wait for the client)
    ("ftp", 2121, b"220 (vsFTPd 3.0.5) PyScan Lab FTP ready\r\n"),
    ("ssh", 2222, b"SSH-2.0-OpenSSH_9.6p1 PyScanLab\r\n"),
    ("smtp", 2525, b"220 mail.pyscan.lab ESMTP Postfix (PyScan Lab)\r\n"),
    ("http", 8080, None),
]
CLOSED_PORT = 2223
FILTERED_PORT = 9999

_HTTP_BODY = b"<html><body><h1>PyScan Lab web server</h1><p>You found me.</p></body></html>\n"
HTTP_RESPONSE = (
    b"HTTP/1.1 200 OK\r\nServer: Apache/2.4.58 (PyScan Lab)\r\nContent-Type: text/html\r\n"
    b"Content-Length: " + str(len(_HTTP_BODY)).encode() + b"\r\nConnection: close\r\n\r\n" + _HTTP_BODY
)


def _candidates(preferred):
    return [preferred, preferred + 10000, 0]


class LabTarget:
    def __init__(self, log_limit=300):
        self.ports = {}
        self.events = collections.deque(maxlen=log_limit)
        self.seq = 0
        self._lock = threading.Lock()
        self._socks = []
        self._stopping = False
        self._muted = 0

    # ------------------------------------------------------------ startup
    def start(self):
        for name, preferred, banner in SERVICES:
            sock = self._listen(preferred)
            if sock is None:
                continue
            self.ports[name] = sock.getsockname()[1]
            threading.Thread(target=self._serve, args=(name, sock, banner), daemon=True,
                             name=f"lab-{name}").start()
        closed = self._reserve_closed(CLOSED_PORT)
        if closed:
            self.ports["closed"] = closed
        filtered = self._make_filtered(FILTERED_PORT)
        if filtered:
            self.ports["filtered"] = filtered
        return self

    def stop(self):
        self._stopping = True
        for s in self._socks:
            try:
                s.close()
            except OSError:
                pass

    def _listen(self, preferred, backlog=64):
        for port in _candidates(preferred):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((HOST, port))
                s.listen(backlog)
            except OSError:
                s.close()
                continue
            self._socks.append(s)
            return s
        return None

    def _reserve_closed(self, preferred):
        """Bind without listening: connections get RST, and nobody else can take the port."""
        for port in _candidates(preferred):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind((HOST, port))
            except OSError:
                s.close()
                continue
            self._socks.append(s)
            return s.getsockname()[1]
        return None

    def _make_filtered(self, preferred):
        for port in _candidates(preferred):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((HOST, port))
                s.listen(0)
            except OSError:
                s.close()
                continue
            real_port = s.getsockname()[1]
            fillers = fill_backlog(real_port)
            if probe_is_silent(real_port):
                self._socks.append(s)
                self._socks.extend(fillers)
                return real_port
            for f in fillers:
                f.close()
            s.close()
        return None

    # ------------------------------------------------------------ services
    def _serve(self, name, sock, banner):
        while not self._stopping:
            try:
                conn, peer = sock.accept()
            except OSError:
                if self._stopping:
                    return
                time.sleep(0.05)
                continue
            threading.Thread(target=self._handle, args=(name, conn, peer, banner), daemon=True).start()

    def _handle(self, name, conn, peer, banner):
        got = b""
        try:
            conn.settimeout(5)
            if banner:
                conn.sendall(banner)
            try:
                got = conn.recv(2048)
                if got and name == "http":
                    conn.sendall(HTTP_RESPONSE)
                elif got:
                    conn.sendall(b"502 Command not implemented\r\n")
            except (socket.timeout, OSError):
                pass
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
        if got:
            first = got.split(b"\n", 1)[0].decode("latin-1", "replace").strip()
            note = f'sent "{first[:60]}"'
        elif banner:
            note = "connected, got the banner, left without a word (scan or banner grab)"
        else:
            note = "connected and left without sending anything (looks like a port scan)"
        self._log(name, peer, note)

    @contextlib.contextmanager
    def muted(self):
        """Don't log connections made while the checker tests the learner's code."""
        with self._lock:
            self._muted += 1
        try:
            yield
        finally:
            with self._lock:
                self._muted -= 1

    def _log(self, name, peer, note):
        with self._lock:
            if self._muted:
                return
            self.seq += 1
            self.events.append({
                "seq": self.seq,
                "time": time.strftime("%H:%M:%S"),
                "service": name,
                "port": self.ports.get(name),
                "peer": f"{peer[0]}:{peer[1]}",
                "note": note,
            })

    def events_since(self, seq):
        with self._lock:
            return [e for e in self.events if e["seq"] > seq], self.seq


def fill_backlog(port, count=8):
    """Fill a listen(0) socket's accept queue so further SYNs are dropped."""
    fillers = []
    for _ in range(count):
        c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        c.setblocking(False)
        c.connect_ex((HOST, port))
        fillers.append(c)
    time.sleep(0.1)
    return fillers


def probe_is_silent(port, timeout=0.3):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        code = s.connect_ex((HOST, port))
    finally:
        s.close()
    return code not in (0, 111)
