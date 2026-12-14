"""Saves your progress to workspace/progress.json so you can stop and resume.

Your code lives next to it as real files: workspace/mission1.py ... mission8.py.
"""
import copy
import ipaddress
import json
import os
import re
import threading
import time

DEFAULT_SCOPE = ["127.0.0.0/8", "::1", "scanme.nmap.org"]
LOCKED_SCOPE = {"127.0.0.0/8"}  # the course itself needs localhost

DEFAULT = {
    "version": 1,
    "accepted_rules": False,
    "current": 1,
    "missions": {},
    "scope": list(DEFAULT_SCOPE),
    "created": None,
}

MISSION_DEFAULT = {
    "done_steps": [],
    "hints": {},       # step index -> highest hint tier shown (1 nudge, 2 bigger hint)
    "revealed": [],    # step indexes where the answer was shown
    "quiz": {},        # question index -> {"tries": n, "correct": bool}
    "complete": False,
    "started": None,
    "completed": None,
}


class ProgressStore:
    def __init__(self, workspace):
        self.path = os.path.join(str(workspace), "progress.json")
        self.lock = threading.RLock()
        self.data = self._load()

    def _load(self):
        data = copy.deepcopy(DEFAULT)
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                data.update(saved)
        except (OSError, ValueError):
            data["created"] = time.time()
        return data

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, self.path)

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.data)

    def mission(self, mid):
        with self.lock:
            missions = self.data.setdefault("missions", {})
            m = missions.setdefault(str(mid), copy.deepcopy(MISSION_DEFAULT))
            for k, v in MISSION_DEFAULT.items():
                m.setdefault(k, copy.deepcopy(v))
            if m["started"] is None:
                m["started"] = time.time()
            return m


# ------------------------------------------------------------------ scope

HOSTNAME = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*\.?$")


def validate_scope_entry(raw):
    """Return (normalized entry, None) or (None, error message)."""
    entry = str(raw).strip().lower()
    if not entry:
        return None, "Empty entry."
    try:
        net = ipaddress.ip_network(entry, strict=False)
    except ValueError:
        net = None
    if net is not None:
        if net.version == 4 and net.prefixlen < 16:
            return None, f"{entry} is too broad for a home lab. Use a /24 or a single IP."
        if net.version == 6 and net.prefixlen < 64:
            return None, f"{entry} is too broad."
        if net.num_addresses == 1:
            return str(net.network_address), None
        return str(net), None
    if HOSTNAME.match(entry) and "." in entry or entry == "localhost":
        return entry.rstrip("."), None
    return None, f"'{raw}' isn't an IP address, network (CIDR) or hostname."
