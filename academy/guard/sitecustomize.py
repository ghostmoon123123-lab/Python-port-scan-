"""PyScan Lab scope guard.

Python imports `sitecustomize` automatically at startup. The course puts this
folder on PYTHONPATH for code it runs, so every TCP connect is checked against
your authorized scope (the Scope button in the app). Out-of-scope connections
are refused before a single packet leaves your machine.

This is a seatbelt for learners, not a security sandbox. Outside the course,
the scope guard is you.
"""
import os


def _install():
    import json

    raw = os.environ.get("PYSCAN_SCOPE")
    if not raw:
        return
    try:
        entries = json.loads(raw)
    except ValueError:
        return

    import errno
    import ipaddress
    import socket
    import sys
    import threading

    networks, names = [], set()
    for entry in entries:
        try:
            networks.append(ipaddress.ip_network(str(entry), strict=False))
        except ValueError:
            names.add(str(entry).lower().rstrip("."))

    getaddrinfo = socket.getaddrinfo
    resolved = {}
    warned = set()
    lock = threading.Lock()

    def ips_for(host):
        try:
            return {info[4][0].split("%")[0] for info in getaddrinfo(host, None)}
        except OSError:
            return set()

    def ip_allowed(ip):
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        if addr.version == 6 and addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        if any(addr.version == n.version and addr in n for n in networks):
            return True
        for name in names:
            with lock:
                if name not in resolved:
                    resolved[name] = ips_for(name)
                if str(addr) in resolved[name]:
                    return True
        return False

    def blocked_host(sock, address):
        """Return the host name if this connect is out of scope, else None."""
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return None
        if not isinstance(address, tuple) or not address:
            return None
        host = str(address[0])
        bare = host.split("%")[0]
        try:
            ipaddress.ip_address(bare)
            targets = {bare}
        except ValueError:
            if host.lower().rstrip(".") in names:
                return None
            targets = ips_for(host)
            if not targets:
                return None  # let connect() raise the real DNS error
        if all(ip_allowed(ip) for ip in targets):
            return None
        return host

    def report(host, port):
        if host in warned:
            return
        warned.add(host)
        sys.stderr.write(
            f"[scope guard] BLOCKED {host}:{port} - this host is not in your authorized scope.\n"
            "[scope guard] Only add hosts you own or have written permission to test (Scope button, top right).\n"
        )
        sys.stderr.flush()

    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def connect(self, address):
        host = blocked_host(self, address)
        if host is not None:
            report(host, address[1])
            raise PermissionError(errno.EACCES, f"scope guard: {host} is outside your authorized scope")
        return original_connect(self, address)

    def connect_ex(self, address):
        host = blocked_host(self, address)
        if host is not None:
            report(host, address[1])
            return errno.EACCES
        return original_connect_ex(self, address)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex


def _restore_ctrl_c():
    """If we were started with SIGINT ignored (e.g. from a background job), restore
    Python's normal Ctrl+C behavior so the Stop button raises KeyboardInterrupt."""
    import signal

    if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
        signal.signal(signal.SIGINT, signal.default_int_handler)


def _clean_tracebacks():
    """Hide this file's frames from tracebacks, so learners only see their own code."""
    import sys
    import traceback

    here = os.path.abspath(__file__)

    def strip(tb):
        kept = []
        while tb is not None:
            if os.path.abspath(tb.tb_frame.f_code.co_filename) != here:
                kept.append(tb)
            tb = tb.tb_next
        for a, b in zip(kept, kept[1:]):
            a.tb_next = b
        if kept:
            kept[-1].tb_next = None
        return kept[0] if kept else None

    def hook(etype, value, tb):
        seen = set()
        exc = value
        while exc is not None and id(exc) not in seen:
            seen.add(id(exc))
            exc.__traceback__ = strip(exc.__traceback__)
            exc = exc.__cause__ or exc.__context__
        traceback.print_exception(etype, value, value.__traceback__ if value is not None else strip(tb))

    sys.excepthook = hook


for _setup in (_restore_ctrl_c, _install, _clean_tracebacks):
    try:
        _setup()
    except Exception:  # never break the learner's program because of the guard
        pass
