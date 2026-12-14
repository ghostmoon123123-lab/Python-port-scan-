"""Course content: eight missions that build a TCP port scanner.

Text is short markdown. Placeholders such as {{ssh}} are replaced with the
live lab-target ports when the course is served (see `fill`).
Each step's `solution` is the whole file as it should look after that step.
"""
import re
from textwrap import dedent


def code(s):
    return dedent(s).strip("\n") + "\n"


RULES_REMINDER = "Authorized targets only: 127.0.0.1, your own lab VMs, scanme.nmap.org"

# --------------------------------------------------------------------------
# Reference code reused by later missions
# --------------------------------------------------------------------------

M7_HEADER = code('''
    # PyScan - TCP connect scanner
    # Authorized targets only: 127.0.0.1, your own lab VMs, scanme.nmap.org
''')

CHECK_PORT_TIMEOUT = code('''
    def check_port(ip, port, timeout=0.5):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        result = s.connect_ex((ip, port))
        s.close()
        return result == 0
''')

SCAN = code('''
    def scan(ip, start, end):
        open_ports = []
        for port in range(start, end + 1):
            if check_port(ip, port):
                open_ports.append(port)
        return open_ports
''')

M7_MAIN = code('''
    print("=" * 50)
    print(" PyScan v1.0 - TCP connect scanner")
    print(" Authorized targets only")
    print("=" * 50)

    target = input("Target (IP or hostname): ")
    start = int(input("Start port: "))
    end = int(input("End port: "))

    try:
        ip = socket.gethostbyname(target)
    except socket.gaierror:
        ip = None

    if ip is None:
        print(f"[-] Could not resolve {target}")
    else:
        print(f"[*] Scanning {target} ({ip}) ports {start}-{end}")
        started = time.time()
        open_ports = scan(ip, start, end)
        for port in open_ports:
            print(f"[+] {port}/tcp open")
        print(f"[*] Done: {len(open_ports)} open ports in {time.time() - started:.2f}s")
''')

M7_FINAL = (
    M7_HEADER + "\n" + "import socket\nimport time\n\n" + CHECK_PORT_TIMEOUT + "\n\n" + SCAN + "\n\n" + M7_MAIN
)

SERVICES_DICT = code('''
    SERVICES = {
        21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns",
        80: "http", 110: "pop3", 139: "netbios", 143: "imap", 443: "https",
        445: "smb", 3306: "mysql", 3389: "rdp", 5432: "postgresql", 8080: "http-alt",
    }
''')

SERVICE_NAME = code('''
    def service_name(port):
        return SERVICES.get(port, "unknown")
''')

GRAB_BANNER = code('''
    def grab_banner(ip, port, timeout=2):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect((ip, port))
            banner = s.recv(1024).decode(errors="ignore").strip()
        except OSError:
            banner = ""
        s.close()
        return banner
''')

SCAN_FAST = code('''
    def scan_fast(ip, start, end, workers=100):
        def probe(port):
            return port, check_port(ip, port)

        open_ports = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for port, is_open in pool.map(probe, range(start, end + 1)):
                if is_open:
                    open_ports.append(port)
        return open_ports
''')


def _m8(imports, defs, scan_call, report):
    main = code('''
        print("=" * 50)
        print(" PyScan v2.0 - TCP connect scanner")
        print(" Authorized targets only")
        print("=" * 50)

        target = input("Target (IP or hostname): ")
        start = int(input("Start port: "))
        end = int(input("End port: "))

        try:
            ip = socket.gethostbyname(target)
        except socket.gaierror:
            ip = None

        if ip is None:
            print(f"[-] Could not resolve {target}")
        else:
            print(f"[*] Scanning {target} ({ip}) ports {start}-{end}")
            started = time.time()
            open_ports = SCANCALL
            REPORT
            print(f"[*] Done: {len(open_ports)} open ports in {time.time() - started:.2f}s")
    ''').replace("SCANCALL", scan_call)
    report = "\n".join("    " + line if line else "" for line in dedent(report).strip("\n").split("\n"))
    main = main.replace("    REPORT", report)
    head = "# PyScan v2 - TCP connect scanner with service detection\n# " + RULES_REMINDER + "\n\n"
    return head + imports + "\n" + "\n\n".join(defs) + "\n\n" + main


_M8_IMPORTS = "import socket\nimport time\n"
_M8_IMPORTS_POOL = "import socket\nimport time\nfrom concurrent.futures import ThreadPoolExecutor\n"
_REPORT_SVC = '''
for port in open_ports:
    print(f"[+] {port}/tcp open  {service_name(port)}")
'''
_REPORT_BANNER = '''
for port in open_ports:
    print(f"[+] {port}/tcp open  {service_name(port)}  {grab_banner(ip, port)}")
'''
_REPORT_TABLE = '''
print(f"{'PORT':<10}{'SERVICE':<11}BANNER")
for port in open_ports:
    label = f"{port}/tcp"
    print(f"{label:<10}{service_name(port):<11}{grab_banner(ip, port)}")
'''

M8_S0 = _m8(_M8_IMPORTS, [SERVICES_DICT.rstrip("\n"), CHECK_PORT_TIMEOUT.rstrip("\n"), SCAN.rstrip("\n"),
                          SERVICE_NAME.rstrip("\n")], "scan(ip, start, end)", _REPORT_SVC)
M8_S1 = _m8(_M8_IMPORTS, [SERVICES_DICT.rstrip("\n"), CHECK_PORT_TIMEOUT.rstrip("\n"), SCAN.rstrip("\n"),
                          SERVICE_NAME.rstrip("\n"), GRAB_BANNER.rstrip("\n")], "scan(ip, start, end)",
            _REPORT_BANNER)
M8_S2 = _m8(_M8_IMPORTS_POOL, [SERVICES_DICT.rstrip("\n"), CHECK_PORT_TIMEOUT.rstrip("\n"), SCAN.rstrip("\n"),
                               SCAN_FAST.rstrip("\n"), SERVICE_NAME.rstrip("\n"), GRAB_BANNER.rstrip("\n")],
            "scan_fast(ip, start, end)", _REPORT_BANNER)
M8_S3 = _m8(_M8_IMPORTS_POOL, [SERVICES_DICT.rstrip("\n"), CHECK_PORT_TIMEOUT.rstrip("\n"), SCAN.rstrip("\n"),
                               SCAN_FAST.rstrip("\n"), SERVICE_NAME.rstrip("\n"), GRAB_BANNER.rstrip("\n")],
            "scan_fast(ip, start, end)", _REPORT_TABLE)


# --------------------------------------------------------------------------
# Missions
# --------------------------------------------------------------------------

MISSIONS = [
    # ------------------------------------------------------------------ 1
    {
        "id": 1,
        "title": "Target Acquisition",
        "topic": "Variables, print & input",
        "minutes": 12,
        "briefing": "Every recon tool starts with one question: **what's the target?** "
                    "You'll build the front end of your scanner.",
        "deliverable": "A tool that introduces itself, asks for a target and confirms you're authorized.",
        "starter": code('''
            # Mission 1 - Target Acquisition
            # Write your code below, then press Run (Ctrl+Enter).
        ''') + "\n",
        "steps": [
            {
                "title": "Make it talk",
                "concept": "`print()` writes a line to the terminal. Text inside quotes is a **string**.",
                "code": [
                    ['print("Hello, operator")', "shows the text between the quotes"],
                ],
                "why": "Good tools say what they're doing. During an incident, someone reads your output at 2 a.m., so make it clear.",
                "task": "Print a banner for your tool, like `PyScan v0.1 - authorized use only`. Then press **Run**.",
                "hints": [
                    "Use `print()` with your banner text inside quotes, inside the brackets.",
                    "The whole line looks like `print(\"...your text...\")`. Check you have both quotes and both brackets.",
                ],
                "solution": code('''
                    # Mission 1 - Target Acquisition
                    print("PyScan v0.1 - authorized use only")
                '''),
            },
            {
                "title": "Store the target",
                "concept": "A **variable** is a named box for a value. `=` stores the value on the right in the name on the left.",
                "code": [
                    ['target = "127.0.0.1"', "store the text 127.0.0.1 in a box called target"],
                    ["print(target)", "no quotes: print what's inside target"],
                ],
                "why": "Tools keep settings like the target in one variable, so you change it in one place, not twenty.",
                "task": "Create a variable named `target` holding `\"127.0.0.1\"` (your own machine), then print it.",
                "hints": [
                    "Two lines: one stores the value with `=`, one prints it. Name the variable exactly `target`.",
                    "`target = \"127.0.0.1\"` then `print(target)`. No quotes around `target` inside print, "
                    "or you'll print the word itself.",
                ],
                "solution": code('''
                    # Mission 1 - Target Acquisition
                    print("PyScan v0.1 - authorized use only")

                    target = "127.0.0.1"
                    print(target)
                '''),
            },
            {
                "title": "Label the output",
                "concept": "An **f-string** drops variables into text: put `f` before the quotes and the variable name in `{}`.",
                "code": [
                    ['print(f"[*] Target: {target}")', "f = format: {target} is swapped for its value"],
                    ["# [*] Target: 127.0.0.1", "what you'll see"],
                ],
                "why": "`[*]` info, `[+]` success, `[-]` failure: the output convention of security tools. Yours will read like the pros'.",
                "task": "Replace `print(target)` with an f-string that prints `[*] Target: 127.0.0.1`.",
                "hints": [
                    "Put the letter `f` right before the opening quote, and wrap the variable name in curly braces `{}`.",
                    "`print(f\"[*] Target: {target}\")`",
                ],
                "solution": code('''
                    # Mission 1 - Target Acquisition
                    print("PyScan v0.1 - authorized use only")

                    target = "127.0.0.1"
                    print(f"[*] Target: {target}")
                '''),
            },
            {
                "title": "Ask the operator",
                "concept": "`input()` shows a prompt, waits for you to type, and returns what you typed **as a string**.",
                "code": [
                    ['target = input("Target IP: ")', "pause, show the prompt, store the reply in target"],
                ],
                "why": "Hard-coded targets get reused by accident. Asking every time makes you look at the target before you fire.",
                "task": "Make `target` come from `input(\"Target IP: \")` instead of fixed text. Run it, click the "
                        "terminal, type `127.0.0.1` and press Enter.",
                "hints": [
                    "Keep the name `target`, but put `input(...)` on the right side of `=` instead of the fixed text.",
                    "`target = input(\"Target IP: \")`. The text inside `input()` is the prompt the user sees.",
                ],
                "solution": code('''
                    # Mission 1 - Target Acquisition
                    print("PyScan v0.1 - authorized use only")

                    target = input("Target IP: ")
                    print(f"[*] Target: {target}")
                '''),
            },
            {
                "title": "Confirm scope",
                "concept": "`if` runs its indented block only when the condition is true. `==` compares two values. "
                           "`else:` covers every other case.",
                "code": [
                    ['answer = input("Authorized? (y/n): ")', "ask again, store the reply"],
                    ['if answer == "y":', "== compares; the colon opens a block"],
                    ['    print("[+] Scope confirmed")', "4 spaces in = inside the if"],
                    ["else:", "anything that isn't exactly y"],
                    ['    print("[-] Aborting")', ""],
                ],
                "why": "Pros confirm scope before every scan. One typo in an IP and you're scanning someone else's network.",
                "task": "After the target, ask `Authorized to scan <target>? (y/n): ` (an f-string works in the prompt too). "
                        "Print `[+] Scope confirmed` for `y`, otherwise `[-] Aborting`.",
                "hints": [
                    "You need a second `input()` stored in a new variable, then an `if`/`else` comparing it to `\"y\"`. "
                    "Don't forget the colons and the 4-space indents.",
                    "```python\nanswer = input(f\"Authorized to scan {target}? (y/n): \")\nif answer == \"y\":\n    print(...)\n"
                    "else:\n    print(...)\n```",
                ],
                "solution": code('''
                    # Mission 1 - Target Acquisition
                    print("PyScan v0.1 - authorized use only")

                    target = input("Target IP: ")
                    print(f"[*] Target: {target}")

                    answer = input(f"Authorized to scan {target}? (y/n): ")
                    if answer == "y":
                        print("[+] Scope confirmed")
                    else:
                        print("[-] Aborting")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "You type `80` at an `input()` prompt. What does your program receive?",
                "options": ["The number 80", "The string \"80\"", "Nothing until you press Run again"],
                "answer": 1,
                "explain": "`input()` always returns text. You'll convert it with `int()` in Mission 2.",
            },
            {
                "q": "Why confirm the target before scanning?",
                "options": ["Python requires it",
                            "A typo could aim your scan at a system you have no permission to touch",
                            "It makes the scan faster"],
                "answer": 1,
                "explain": "Scope mistakes are a classic way testers get into legal trouble. Confirm every time.",
            },
            {
                "q": "`target = \"10.0.0.5\"`. What does `print(f\"Target: {target}\")` show?",
                "options": ["Target: {target}", "Target: 10.0.0.5", "An error"],
                "answer": 1,
                "explain": "The `f` prefix swaps `{target}` for the variable's value.",
            },
        ],
        "field": "Every tool starts here: `nmap 10.0.0.5` and Metasploit's `set RHOSTS 10.0.0.5` both just tell the tool its target.",
    },
    # ------------------------------------------------------------------ 2
    {
        "id": 2,
        "title": "Port List",
        "topic": "Lists & loops",
        "minutes": 12,
        "briefing": "A scanner checks many ports, not one. **Lists** hold them and **loops** visit each one.",
        "deliverable": "A tool that expands a port range you type in, the way nmap's `-p 20-25` does.",
        "starter": code('''
            # Mission 2 - Port List
        ''') + "\n",
        "steps": [
            {
                "title": "Lists",
                "concept": "A **list** holds several values in order, inside square brackets `[]`. Numbers don't need quotes.",
                "code": [
                    ["ports = [21, 80, 443]", "three numbers in one variable"],
                    ["print(ports)", "prints the whole list"],
                    ["print(len(ports))", "len() counts the items: 3"],
                ],
                "why": "Attackers check these ports first: FTP (21), SSH (22), Telnet (23), HTTP (80), HTTPS (443).",
                "task": "Create a list called `ports` with 21, 22, 23, 80 and 443. Print the list and how many ports it holds.",
                "hints": [
                    "Square brackets, numbers separated by commas, no quotes. Then use `len()` to count.",
                    "`ports = [21, 22, 23, 80, 443]`, then `print(ports)` and `print(len(ports))`.",
                ],
                "solution": code('''
                    # Mission 2 - Port List
                    ports = [21, 22, 23, 80, 443]
                    print(ports)
                    print(len(ports))
                '''),
            },
            {
                "title": "Loop over ports",
                "concept": "A **for loop** runs its indented block once per item. Each time round, `port` holds the next value.",
                "code": [
                    ["for port in ports:", "take each item in turn and call it port"],
                    ['    print(port)', "indented = runs once per port"],
                ],
                "why": "This loop is the heart of every scanner: the same check, repeated for every port.",
                "task": "Loop through `ports` and print `[*] Checking port 21`, `[*] Checking port 22`, ... one line per port.",
                "hints": [
                    "Start with `for port in ports:` and indent the print below it by 4 spaces.",
                    "Inside the loop: `print(f\"[*] Checking port {port}\")`, an f-string like in Mission 1.",
                ],
                "solution": code('''
                    # Mission 2 - Port List
                    ports = [21, 22, 23, 80, 443]
                    print(ports)
                    print(len(ports))

                    for port in ports:
                        print(f"[*] Checking port {port}")
                '''),
            },
            {
                "title": "Ranges",
                "concept": "`range(start, stop)` counts from `start` up to, **but not including**, `stop`. Add 1 to include the last port.",
                "code": [
                    ["for port in range(1, 4):", "1, 2, 3 (4 is not included)"],
                    ["    print(port)", ""],
                ],
                "why": "An off-by-one bug here silently skips the last port, and that might be the one that's open.",
                "task": "Add a second loop that uses `range()` to print every port from **20 to 25**, including 25.",
                "hints": [
                    "`range()` stops *before* its second number. Which number makes it stop right after 25?",
                    "`for port in range(20, 26):` then print `port` inside the loop.",
                ],
                "solution": code('''
                    # Mission 2 - Port List
                    ports = [21, 22, 23, 80, 443]
                    print(ports)
                    print(len(ports))

                    for port in ports:
                        print(f"[*] Checking port {port}")

                    for port in range(20, 26):
                        print(port)
                '''),
            },
            {
                "title": "Ask for the range",
                "concept": "`input()` gives text, but `range()` needs numbers. `int()` converts text like `\"20\"` into the number 20.",
                "code": [
                    ['start = int(input("Start port: "))', "ask, then convert the reply to a number"],
                    ['end = int(input("End port: "))', ""],
                    ["for port in range(start, end + 1):", "+ 1 so the end port is included"],
                ],
                "why": "Everything a user types is untrusted text. `int()` is your first validation step. "
                       "And what happens if someone types `abc`? You'll find out in Mission 4.",
                "task": "Replace the `range(20, 26)` loop: ask for a **start** port, then an **end** port, and print "
                        "every port in between, end included.",
                "hints": [
                    "Wrap `input()` inside `int()` to get a number, then use your two variables in `range()`. Remember the `+ 1`.",
                    "```python\nstart = int(input(\"Start port: \"))\nend = int(input(\"End port: \"))\n"
                    "for port in range(start, end + 1):\n    print(...)\n```",
                ],
                "solution": code('''
                    # Mission 2 - Port List
                    ports = [21, 22, 23, 80, 443]
                    print(ports)
                    print(len(ports))

                    for port in ports:
                        print(f"[*] Checking port {port}")

                    start = int(input("Start port: "))
                    end = int(input("End port: "))
                    for port in range(start, end + 1):
                        print(f"[*] Port {port}")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "What numbers does `range(1, 5)` produce?",
                "options": ["1, 2, 3, 4, 5", "1, 2, 3, 4", "0, 1, 2, 3, 4"],
                "answer": 1,
                "explain": "`range()` stops before the second number. To include 5, use `range(1, 6)`.",
            },
            {
                "q": "Why wrap `input()` in `int()`?",
                "options": ["input() returns text, and range() needs numbers", "It makes input faster",
                            "It hides what the user types"],
                "answer": 0,
                "explain": "`\"20\"` is text; `20` is a number. `range(\"20\", \"25\")` would crash.",
            },
            {
                "q": "Port 22 is usually which service?",
                "options": ["HTTP", "SSH", "DNS"],
                "answer": 1,
                "explain": "SSH: remote administration, and a favorite brute-force target. That's why its exposure matters.",
            },
        ],
        "field": "`nmap -p 20-25 10.0.0.5` does exactly this first: it expands the range into a list of ports, then loops over them.",
    },
    # ------------------------------------------------------------------ 3
    {
        "id": 3,
        "title": "Toolkit",
        "topic": "Functions",
        "minutes": 12,
        "briefing": "Real tools are built from small, reusable parts. A **function** is a named block of code you can run "
                    "whenever you need it.",
        "deliverable": "Reusable building blocks: a banner, a port validator and a port-list builder.",
        "starter": code('''
            # Mission 3 - Toolkit
        ''') + "\n",
        "steps": [
            {
                "title": "Define and call",
                "concept": "`def` defines a function. Its indented code runs only when you **call** it by name with `()`.",
                "code": [
                    ["def greet():", "define a function named greet"],
                    ['    print("Ready.")', "the body: indented"],
                    ["", ""],
                    ["greet()", "call it: now the body runs"],
                ],
                "why": "Write it once, reuse it everywhere. Less copy-paste means fewer bugs in your tools.",
                "task": "Define a function `banner()` that prints your tool's banner, then call it.",
                "hints": [
                    "Two parts: the `def banner():` block, and a separate unindented line `banner()` that runs it.",
                    "```python\ndef banner():\n    print(\"PyScan v0.3 - authorized use only\")\n\nbanner()\n```",
                ],
                "solution": code('''
                    # Mission 3 - Toolkit
                    def banner():
                        print("PyScan v0.3 - authorized use only")

                    banner()
                '''),
            },
            {
                "title": "Inputs and outputs",
                "concept": "**Parameters** are a function's inputs. `return` sends a result back to whoever called it.",
                "code": [
                    ["def is_web_port(port):", "port is a parameter: the value passed in"],
                    ["    return port == 80 or port == 443", "send back True or False"],
                    ["", ""],
                    ["print(is_web_port(80))", "True"],
                ],
                "why": "Input validation is the #1 rule of secure coding: check values before they reach sensitive code.",
                "task": "Write `is_valid_port(port)` that returns `True` if `port` is from 1 to 65535, otherwise `False`. "
                        "Test it with `print(is_valid_port(80))` and `print(is_valid_port(70000))`.",
                "hints": [
                    "Python can check a range in one go: `1 <= port <= 65535` is already True or False. Return it.",
                    "```python\ndef is_valid_port(port):\n    return 1 <= port <= 65535\n```",
                ],
                "solution": code('''
                    # Mission 3 - Toolkit
                    def banner():
                        print("PyScan v0.3 - authorized use only")

                    def is_valid_port(port):
                        return 1 <= port <= 65535

                    banner()
                    print(is_valid_port(80))
                    print(is_valid_port(70000))
                '''),
            },
            {
                "title": "Build a list",
                "concept": "Start with an empty list `[]` and grow it with `.append()`. Add an `if` to keep only what you want.",
                "code": [
                    ["web = []", "an empty list"],
                    ["for port in [21, 80, 443]:", ""],
                    ["    if is_web_port(port):", "only keep ports that pass"],
                    ["        web.append(port)", "add to the end of the list"],
                    ["print(web)", "[80, 443]"],
                ],
                "why": "Filtering is everywhere in security: keep valid targets, drop junk before it reaches the network.",
                "task": "Write `build_port_list(start, end)` that returns a list of every **valid** port from `start` to `end` "
                        "(end included), using `is_valid_port()`. `build_port_list(0, 3)` should give `[1, 2, 3]`.",
                "hints": [
                    "Create an empty list, loop over `range(start, end + 1)`, `append` only ports where `is_valid_port(port)` "
                    "is True, and `return` the list after the loop, not inside it.",
                    "```python\ndef build_port_list(start, end):\n    ports = []\n    for port in range(start, end + 1):\n"
                    "        if is_valid_port(port):\n            ports.append(port)\n    return ports\n```",
                ],
                "solution": code('''
                    # Mission 3 - Toolkit
                    def banner():
                        print("PyScan v0.3 - authorized use only")

                    def is_valid_port(port):
                        return 1 <= port <= 65535

                    def build_port_list(start, end):
                        ports = []
                        for port in range(start, end + 1):
                            if is_valid_port(port):
                                ports.append(port)
                        return ports

                    banner()
                    print(build_port_list(0, 3))
                '''),
            },
            {
                "title": "Wire it up",
                "concept": "Functions can call other functions, so your program's main flow stays short and readable.",
                "code": [
                    ["ports = build_port_list(1, 1024)", "call your function and keep its result"],
                    ['print(f"[*] {len(ports)} ports queued")', "len() counts the list"],
                ],
                "why": "Know the size of a job before you start it: 1,024 ports and 65,535 ports are very different in noise and time.",
                "task": "Call `banner()`, then ask for the **target**, **start port** and **end port** (in that order). "
                        "Build the list and print how many ports are queued, like `[*] 6 ports queued for 127.0.0.1`.",
                "hints": [
                    "You already have every piece: `input()` for the target, `int(input())` for start and end, then "
                    "`build_port_list(start, end)` and `len()` on the result.",
                    "```python\nbanner()\ntarget = input(\"Target IP: \")\nstart = int(input(\"Start port: \"))\n"
                    "end = int(input(\"End port: \"))\nports = build_port_list(start, end)\nprint(...)\n```",
                ],
                "solution": code('''
                    # Mission 3 - Toolkit
                    def banner():
                        print("PyScan v0.3 - authorized use only")

                    def is_valid_port(port):
                        return 1 <= port <= 65535

                    def build_port_list(start, end):
                        ports = []
                        for port in range(start, end + 1):
                            if is_valid_port(port):
                                ports.append(port)
                        return ports

                    banner()
                    target = input("Target IP: ")
                    start = int(input("Start port: "))
                    end = int(input("End port: "))
                    ports = build_port_list(start, end)
                    print(f"[*] {len(ports)} ports queued for {target}")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "What's the difference between `print()` and `return` inside a function?",
                "options": ["None, they do the same thing",
                            "print shows text on screen; return hands a value back to the code that called the function",
                            "return also prints the value"],
                "answer": 1,
                "explain": "A function that prints instead of returning gives its caller `None`: a classic bug.",
            },
            {
                "q": "When does the code inside a `def` block run?",
                "options": ["As soon as Python reads it", "Only when the function is called", "Only if it contains return"],
                "answer": 1,
                "explain": "`def` only defines. Calling `banner()` is what runs it.",
            },
            {
                "q": "Why validate port numbers before using them?",
                "options": ["Bad values can crash or confuse your network code, so never trust input",
                            "Python is slower with big numbers", "Ports above 65535 are secret"],
                "answer": 0,
                "explain": "Input validation stops garbage and malicious input early. It's the first line of defense in any program.",
            },
        ],
        "field": "Metasploit modules work the same way: reusable code driven by parameters like `RHOSTS` and `RPORT`.",
    },
    # ------------------------------------------------------------------ 4
    {
        "id": 4,
        "title": "Fail Safe",
        "topic": "Error handling with try/except",
        "minutes": 12,
        "briefing": "Network code fails constantly: hosts go down, ports are closed, DNS lookups fail, users type nonsense. "
                    "An unhandled error **crashes your tool mid-scan**.",
        "deliverable": "Input and DNS helpers that never crash, whatever you throw at them.",
        "starter": code('''
            # Mission 4 - Fail Safe
            port = int(input("Port: "))
            print(f"[*] Port set to {port}")
        '''),
        "steps": [
            {
                "title": "Read a crash",
                "concept": "When Python hits an error it stops and prints a **traceback**. Read it **bottom-up**: the last line "
                           "names the error, the line above it says where it happened.",
                "code": [
                    ["Traceback (most recent call last):", "Python's crash report starts here"],
                    ['  File "mission4.py", line 2, in <module>', "where: file and line number"],
                    ["ValueError: invalid literal for int() with base 10: 'abc'", "what: error type and message (read this first)"],
                ],
                "code_lang": "text",
                "why": "Attackers love tracebacks: they leak file paths, code and logic. Real tools catch errors instead of dumping them.",
                "task": "The starter code converts your input to a number. Run it and type `abc` on purpose. Read the traceback.",
                "hints": [
                    "Press Run, click into the terminal, type `abc` and press Enter.",
                    "The goal of this step is the crash itself: look for `ValueError` on the last red line.",
                ],
                "solution": code('''
                    # Mission 4 - Fail Safe
                    port = int(input("Port: "))
                    print(f"[*] Port set to {port}")
                '''),
            },
            {
                "title": "Catch it",
                "concept": "Put risky code in `try:`. If it raises the error named in `except`, Python jumps there instead of crashing.",
                "code": [
                    ["try:", "attempt the risky part"],
                    ["    number = int(text)", "may raise ValueError"],
                    ["except ValueError:", "catch this specific error"],
                    ['    print("[-] Not a number")', "handle it: no crash"],
                ],
                "why": "**Fail safely**: handle the error, explain it and keep going. Catch *specific* errors, "
                       "because catching everything hides real bugs.",
                "task": "Wrap the starter code in `try`/`except ValueError` so typing `abc` prints `[-] Not a valid port` "
                        "instead of crashing.",
                "hints": [
                    "Indent both starter lines under `try:`, then add `except ValueError:` with a print underneath.",
                    "Both lines go inside `try`. If only the first one does, the print after it runs with no `port` and "
                    "raises a NameError.\n```python\ntry:\n    port = int(input(\"Port: \"))\n    print(...)\n"
                    "except ValueError:\n    print(...)\n```",
                ],
                "solution": code('''
                    # Mission 4 - Fail Safe
                    try:
                        port = int(input("Port: "))
                        print(f"[*] Port set to {port}")
                    except ValueError:
                        print("[-] Not a valid port")
                '''),
            },
            {
                "title": "Keep asking",
                "concept": "`while True:` repeats forever until something stops it. A `return` inside a function ends both "
                           "the loop and the function.",
                "code": [
                    ["def get_number(prompt):", ""],
                    ["    while True:", "keep looping..."],
                    ["        try:", ""],
                    ["            return int(input(prompt))", "...until a valid number comes back"],
                    ["        except ValueError:", ""],
                    ['            print("[-] Not a number, try again")', "then the loop asks again"],
                ],
                "why": "Robust input handling means your tool never dies on a typo, and never passes a bad value onward.",
                "task": "Write `get_port(prompt)` that keeps asking until it gets a whole number **from 1 to 65535**, then "
                        "returns it. Replace your step 2 code with `port = get_port(\"Port: \")` and print it.",
                "hints": [
                    "Start from the example. Inside `try`, store the number first, then use an `if` to check "
                    "`1 <= port <= 65535` before returning. Out of range? Print a message and let the loop go round again.",
                    "```python\ndef get_port(prompt):\n    while True:\n        try:\n            port = int(input(prompt))\n"
                    "            if 1 <= port <= 65535:\n                return port\n            print(...)\n"
                    "        except ValueError:\n            print(...)\n```",
                ],
                "solution": code('''
                    # Mission 4 - Fail Safe
                    def get_port(prompt):
                        while True:
                            try:
                                port = int(input(prompt))
                                if 1 <= port <= 65535:
                                    return port
                                print("[-] Port must be between 1 and 65535")
                            except ValueError:
                                print("[-] Not a number, try again")

                    port = get_port("Port: ")
                    print(f"[*] Port set to {port}")
                '''),
            },
            {
                "title": "Network errors",
                "concept": "Network functions raise errors too. `socket.gethostbyname()` turns a hostname into an IP and raises "
                           "`socket.gaierror` when the name doesn't exist.",
                "code": [
                    ["import socket", "Python's networking module (more in Mission 5)"],
                    ['ip = socket.gethostbyname("scanme.nmap.org")', "DNS lookup: name to IP"],
                    ["except socket.gaierror:", "the error for failed lookups"],
                ],
                "why": "Resolve names *before* you scan, so you know exactly which IP you'll hit and can check it's in scope.",
                "task": "Write `resolve(host)` that returns the IP for `host`, or `None` if the lookup fails. Test it with "
                        "`print(resolve(\"localhost\"))` and `print(resolve(\"no-such-host.invalid\"))`.",
                "hints": [
                    "Add `import socket` at the top. In the function, `try` to return `socket.gethostbyname(host)`; "
                    "in `except socket.gaierror:` return `None`.",
                    "```python\ndef resolve(host):\n    try:\n        return socket.gethostbyname(host)\n"
                    "    except socket.gaierror:\n        return None\n```",
                ],
                "solution": code('''
                    # Mission 4 - Fail Safe
                    import socket

                    def get_port(prompt):
                        while True:
                            try:
                                port = int(input(prompt))
                                if 1 <= port <= 65535:
                                    return port
                                print("[-] Port must be between 1 and 65535")
                            except ValueError:
                                print("[-] Not a number, try again")

                    def resolve(host):
                        try:
                            return socket.gethostbyname(host)
                        except socket.gaierror:
                            return None

                    print(resolve("localhost"))
                    print(resolve("no-such-host.invalid"))

                    port = get_port("Port: ")
                    print(f"[*] Port set to {port}")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "Where do you start reading a traceback?",
                "options": ["The first line", "The last line: it names the error", "Anywhere in the middle"],
                "answer": 1,
                "explain": "Last line = what went wrong. The `File ... line N` above it = where.",
            },
            {
                "q": "What's wrong with a bare `except:` that catches everything?",
                "options": ["Nothing, it's best practice",
                            "It hides real bugs (like typos) and even swallows Ctrl+C", "It's slower"],
                "answer": 1,
                "explain": "A bare `except` catches every exception, including `KeyboardInterrupt`. Catch the errors you expect.",
            },
            {
                "q": "Why should a scanner resolve a hostname before scanning?",
                "options": ["To confirm the IP you'll actually hit is in your scope", "DNS makes scans stealthier",
                            "Sockets can't use hostnames"],
                "answer": 0,
                "explain": "A name can point anywhere, and it can change. Scope is defined by IPs, so check the IP.",
            },
        ],
        "field": "nmap shrugs off dropped packets, resets and DNS failures across 65,535 ports. "
                 "Robust error handling is what keeps a long scan alive.",
    },
    # ------------------------------------------------------------------ 5
    {
        "id": 5,
        "title": "First Contact",
        "topic": "The socket module",
        "minutes": 15,
        "lab": True,
        "diagram": ["open", "closed"],
        "briefing": "Time to touch the network. A TCP **connect scan** tries the 3-way handshake on each port: if the "
                    "target completes it the port is **open**; if it refuses, it's **closed**.",
        "deliverable": "A `check_port()` function that tells open from closed, and a mini scan of the lab target.",
        "starter": code('''
            # Mission 5 - First Contact
            # Lab target 127.0.0.1 - open: {{ftp}}, {{ssh}}, {{smtp}}, {{http}} - closed: {{closed}}
        ''') + "\n",
        "steps": [
            {
                "title": "Create a socket",
                "concept": "A **socket** is your program's endpoint for network traffic. `import socket` loads Python's "
                           "networking module, which is part of the standard library.",
                "code": [
                    ["import socket", "load the networking toolbox"],
                    ["s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)", "AF_INET = IPv4, SOCK_STREAM = TCP"],
                    ["print(s)", "inspect it"],
                    ["s.close()", "release it when you're done"],
                ],
                "why": "Every open socket uses a file descriptor. A scanner that forgets `close()` leaks thousands of them "
                       "and dies mid-scan with *Too many open files*.",
                "task": "Import `socket`, create a TCP socket called `s`, print it, then close it.",
                "hints": [
                    "Three parts: the import at the top, `socket.socket(...)` with the constants `AF_INET` and `SOCK_STREAM`, "
                    "and `s.close()` at the end.",
                    "```python\nimport socket\n\ns = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\nprint(s)\ns.close()\n```",
                ],
                "solution": code('''
                    # Mission 5 - First Contact
                    import socket

                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    print(s)
                    s.close()
                '''),
            },
            {
                "title": "Knock on a port",
                "concept": "`connect_ex()` attempts the TCP handshake. It returns **0** if the port answered (open) or an "
                           "**error number** if not: `111` means *connection refused* (closed). "
                           "A socket can only connect once, so use a new one for each port.",
                "code": [
                    ['result = s.connect_ex(("127.0.0.1", {{ssh}}))', "double brackets: the address is one (ip, port) pair"],
                    ["print(result)", "0 = open, 111 = refused (closed)"],
                ],
                "why": "This is a full handshake (SYN, SYN/ACK, ACK). The service sees a real connection, which is "
                       "why connect scans show up in logs. Check the **Lab log** tab after you run.",
                "task": "Connect to the lab's SSH port `127.0.0.1:{{ssh}}` and print the result. Then, with a **new socket**, "
                        "connect to the closed port `{{closed}}` and print that result too. Close both sockets.",
                "hints": [
                    "Same pattern twice: create a socket, `connect_ex((ip, port))`, print, close. Note the tuple "
                    "`(\"127.0.0.1\", {{ssh}})` inside the brackets.",
                    "```python\ns = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                    "result = s.connect_ex((\"127.0.0.1\", {{ssh}}))\nprint(result)\ns.close()\n```\n"
                    "Then repeat all four lines with port {{closed}}.",
                ],
                "solution": code('''
                    # Mission 5 - First Contact
                    import socket

                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    result = s.connect_ex(("127.0.0.1", {{ssh}}))
                    print(result)
                    s.close()

                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    result = s.connect_ex(("127.0.0.1", {{closed}}))
                    print(result)
                    s.close()
                '''),
            },
            {
                "title": "check_port()",
                "concept": "Wrap the knock in a function that answers one question: **is this port open?** "
                           "`result == 0` is already `True` or `False`.",
                "code": [
                    ["def check_port(ip, port):", "two parameters: where, and which port"],
                    ["    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)", "a fresh socket for every port"],
                    ["    result = s.connect_ex((ip, port))", "knock"],
                    ["    s.close()", "clean up BEFORE returning"],
                    ["    return result == 0", "True = open, False = closed"],
                ],
                "why": "Code after `return` never runs. Put `close()` after the return and you'll leak a socket on every port.",
                "task": "Write `check_port(ip, port)` returning `True` (open) or `False` (closed). Test it: "
                        "`print(check_port(\"127.0.0.1\", {{ssh}}))` and the same for `{{closed}}`.",
                "hints": [
                    "Move your step 2 code into a function and swap `print(result)` for `return result == 0`. "
                    "Keep `s.close()` above the return.",
                    "Type the five lines from the example, then:\n```python\nprint(check_port(\"127.0.0.1\", {{ssh}}))\n"
                    "print(check_port(\"127.0.0.1\", {{closed}}))\n```",
                ],
                "solution": code('''
                    # Mission 5 - First Contact
                    import socket

                    def check_port(ip, port):
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        result = s.connect_ex((ip, port))
                        s.close()
                        return result == 0

                    print(check_port("127.0.0.1", {{ssh}}))
                    print(check_port("127.0.0.1", {{closed}}))
                '''),
            },
            {
                "title": "Mini scan",
                "concept": "Loop + function = scanner. Run `check_port()` on a list of ports and report each one.",
                "code": [
                    ["for port in [22, 80]:", ""],
                    ['    if check_port("127.0.0.1", port):', "True means open"],
                    ['        print(f"[+] {port}/tcp open")', "port/tcp: nmap's notation"],
                    ["    else:", ""],
                    ['        print(f"[-] {port}/tcp closed")', ""],
                ],
                "why": "Same port number, different protocol, different service: 53/tcp and 53/udp are separate doors. "
                       "That's why the protocol is always written next to the port.",
                "task": "Scan `127.0.0.1` ports `21, 22, 80, {{ftp}}, {{ssh}}, {{smtp}}, {{http}}, {{closed}}` and print "
                        "one open/closed line per port. Replace the two test prints.",
                "hints": [
                    "A `for` loop over a list, with an `if`/`else` around `check_port(\"127.0.0.1\", port)`.",
                    "Use the example code with the list `[21, 22, 80, {{ftp}}, {{ssh}}, {{smtp}}, {{http}}, {{closed}}]`.",
                ],
                "solution": code('''
                    # Mission 5 - First Contact
                    import socket

                    def check_port(ip, port):
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        result = s.connect_ex((ip, port))
                        s.close()
                        return result == 0

                    for port in [21, 22, 80, {{ftp}}, {{ssh}}, {{smtp}}, {{http}}, {{closed}}]:
                        if check_port("127.0.0.1", port):
                            print(f"[+] {port}/tcp open")
                        else:
                            print(f"[-] {port}/tcp closed")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "`connect_ex()` returns 0. What does that mean?",
                "options": ["The port is closed", "The TCP handshake completed: the port is open", "The host is offline"],
                "answer": 1,
                "explain": "0 means success: the target answered SYN/ACK and the connection was made.",
            },
            {
                "q": "`socket.AF_INET, socket.SOCK_STREAM` means...",
                "options": ["IPv4 + TCP", "IPv6 + UDP", "Any protocol"],
                "answer": 0,
                "explain": "AF_INET6 would be IPv6; SOCK_DGRAM would be UDP.",
            },
            {
                "q": "A closed port on a live host normally answers your SYN with...",
                "options": ["SYN/ACK", "RST (reset)", "Nothing at all"],
                "answer": 1,
                "explain": "RST means nothing is listening there. Silence is different: that's a firewall, coming up in Mission 6.",
            },
        ],
        "field": "You just built nmap's TCP connect scan (`nmap -sT`), the default scan type when nmap runs without root privileges.",
    },
    # ------------------------------------------------------------------ 6
    {
        "id": 6,
        "title": "Silent Ports",
        "topic": "Timeouts & speed",
        "minutes": 12,
        "lab": True,
        "diagram": ["open", "closed", "filtered"],
        "briefing": "Firewalls often **drop** packets silently instead of refusing them. With no reply, your connect keeps "
                    "retrying for about **2 minutes** on Linux. Now multiply that by 1,000 ports.",
        "deliverable": "A `check_port()` that can't be stalled, with a tunable timeout.",
        "starter": code('''
            # Mission 6 - Silent Ports
            # Lab target 127.0.0.1 - open: {{ssh}} - closed: {{closed}} - filtered: {{filtered}}
            import socket
            import time

            # Your check_port() from Mission 5
            def check_port(ip, port):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                result = s.connect_ex((ip, port))
                s.close()
                return result == 0
        ''') + "\n",
        "steps": [
            {
                "title": "Feel the hang",
                "concept": "`time.time()` returns the current time in seconds. Take a reading before and after, then "
                           "subtract to see how long something took.",
                "code": [
                    ["start = time.time()", "start the stopwatch"],
                    ['check_port("127.0.0.1", {{ssh}})', ""],
                    ['print(f"took {time.time() - start:.2f}s")', ":.2f = 2 decimal places"],
                ],
                "why": "Port {{filtered}} on the lab target acts like a firewall: it silently drops your SYN. Real networks "
                       "are full of these.",
                "task": "Time `check_port()` on the open port `{{ssh}}`, then on the filtered port `{{filtered}}`. "
                        "Watch it hang. After about 10 seconds, press **Stop** (or Ctrl+C in the terminal).",
                "hints": [
                    "Take `time.time()` before each call and print the difference after it. Do it for both ports.",
                    "```python\nstart = time.time()\ncheck_port(\"127.0.0.1\", {{filtered}})\n"
                    "print(f\"took {time.time() - start:.2f}s\")\n```\nRun it, wait, then press Stop.",
                ],
                "solution": code('''
                    # Mission 6 - Silent Ports
                    import socket
                    import time

                    def check_port(ip, port):
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        result = s.connect_ex((ip, port))
                        s.close()
                        return result == 0

                    start = time.time()
                    check_port("127.0.0.1", {{ssh}})
                    print(f"[*] {{ssh}} took {time.time() - start:.2f}s")

                    start = time.time()
                    check_port("127.0.0.1", {{filtered}})
                    print(f"[*] {{filtered}} took {time.time() - start:.2f}s")
                '''),
            },
            {
                "title": "Add a timeout",
                "concept": "`s.settimeout(1)` makes the socket give up after 1 second. A timed-out `connect_ex()` returns an "
                           "error code (11), so `check_port()` returns `False`. Open = 0, closed = 111, no answer = "
                           "**filtered**.",
                "code": [
                    ["s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)", ""],
                    ["s.settimeout(1)", "1 second max; set it BEFORE connecting"],
                    ["result = s.connect_ex((ip, port))", "now returns 11 instead of hanging"],
                ],
                "why": "Without a timeout, one firewall rule can stall your whole scan. Some defenders run *tarpits* "
                       "that slow scanners down on purpose.",
                "task": "Add `s.settimeout(1)` to `check_port()`. Run again: port `{{filtered}}` should now come back in "
                        "about a second.",
                "hints": [
                    "The timeout goes after the socket is created and before `connect_ex()`.",
                    "Line 2 of your function: `    s.settimeout(1)`. Indent it 4 spaces, like the lines around it.",
                ],
                "solution": code('''
                    # Mission 6 - Silent Ports
                    import socket
                    import time

                    def check_port(ip, port):
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        s.settimeout(1)
                        result = s.connect_ex((ip, port))
                        s.close()
                        return result == 0

                    start = time.time()
                    check_port("127.0.0.1", {{ssh}})
                    print(f"[*] {{ssh}} took {time.time() - start:.2f}s")

                    start = time.time()
                    check_port("127.0.0.1", {{filtered}})
                    print(f"[*] {{filtered}} took {time.time() - start:.2f}s")
                '''),
            },
            {
                "title": "Tune for speed",
                "concept": "A **default parameter** like `timeout=0.5` is used unless the caller passes a different value. "
                           "Worst-case scan time = ports x timeout.",
                "code": [
                    ["def check_port(ip, port, timeout=0.5):", "default: optional when calling"],
                    ["    s.settimeout(timeout)", "use the parameter, not a fixed number"],
                    ["check_port(ip, 22)", "uses 0.5 s"],
                    ["check_port(ip, 22, 2)", "slow network? pass 2 s"],
                ],
                "why": "Too long and scans crawl. Too short and you miss slow-but-open ports (false negatives). "
                       "LAN: about 0.3-0.5 s. Internet: 1-2 s.",
                "task": "Add a `timeout` parameter with default `0.5` and use it in `settimeout()`. Then time one scan of "
                        "`[{{ssh}}, {{closed}}, {{filtered}}]` and print the total.",
                "hints": [
                    "Change the `def` line, then replace the fixed `1` in `settimeout()` with the parameter name. "
                    "Start the stopwatch before the loop; print after it.",
                    "```python\nstart = time.time()\nfor port in [{{ssh}}, {{closed}}, {{filtered}}]:\n"
                    "    print(port, check_port(\"127.0.0.1\", port))\nprint(f\"[*] Scan took {time.time() - start:.2f}s\")\n```",
                ],
                "solution": code('''
                    # Mission 6 - Silent Ports
                    import socket
                    import time

                    def check_port(ip, port, timeout=0.5):
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        s.settimeout(timeout)
                        result = s.connect_ex((ip, port))
                        s.close()
                        return result == 0

                    start = time.time()
                    for port in [{{ssh}}, {{closed}}, {{filtered}}]:
                        print(port, check_port("127.0.0.1", port))
                    print(f"[*] Scan took {time.time() - start:.2f}s")
                '''),
            },
        ],
        "quiz": [
            {
                "q": "Why does a filtered port hang when there's no timeout?",
                "options": ["The port is busy",
                            "The firewall drops your SYN silently, so your OS keeps retrying and waiting for a reply",
                            "Python is slow"],
                "answer": 1,
                "explain": "No RST, no SYN/ACK: just silence. Linux retries the SYN for about 2 minutes before giving up.",
            },
            {
                "q": "1,000 filtered ports, one at a time, with a 2-second timeout. Roughly how long?",
                "options": ["2 seconds", "About 33 minutes", "About 2 hours"],
                "answer": 1,
                "explain": "1,000 x 2 s = 2,000 s, about 33 minutes. That's why timeouts and parallelism (Mission 8) matter.",
            },
            {
                "q": "What's the risk of a very short timeout, like 0.01 s, on a slow network?",
                "options": ["None", "Open ports get reported as closed: false negatives", "It crashes the target"],
                "answer": 1,
                "explain": "If the SYN/ACK takes longer than your timeout, you'll never see it.",
            },
        ],
        "field": "nmap's timing templates `-T0` to `-T5` and options like `--max-rtt-timeout` tune exactly this "
                 "trade-off between speed, stealth and accuracy.",
    },
    # ------------------------------------------------------------------ 7
    {
        "id": 7,
        "title": "Full Scan",
        "topic": "Build the complete scanner",
        "minutes": 15,
        "lab": True,
        "briefing": "Capstone: write your scanner **from a blank outline**, with no starter code. You've written every "
                    "piece before; now put them together.",
        "deliverable": "`scanner.py`: target and port range in, a clean report of open ports out.",
        "starter": code('''
            # PyScan - TCP connect scanner
            # Authorized targets only: 127.0.0.1, your own lab VMs, scanme.nmap.org

            # 1. Imports


            # 2. check_port(ip, port, timeout=0.5) -> True / False


            # 3. scan(ip, start, end) -> list of open ports


            # 4. Main: banner, ask for target + port range, scan, print the report
        ''') + "\n",
        "steps": [
            {
                "title": "Foundations",
                "concept": "Rebuild your core from memory: the imports and `check_port()` with a timeout. "
                           "Stuck? Mission 6 is one click away in the top bar.",
                "code": [
                    ["import socket", "networking"],
                    ["import time", "to time the scan"],
                    ["def check_port(ip, port, timeout=0.5):", "socket, settimeout, connect_ex, close, return"],
                ],
                "why": "Writing it from memory is how you prove you understand it. That's the point of this course.",
                "task": "Under the outline comments, write the imports and `check_port(ip, port, timeout=0.5)`.",
                "hints": [
                    "Five lines inside the function: create the socket, set the timeout, `connect_ex`, close, return the comparison.",
                    "```python\ndef check_port(ip, port, timeout=0.5):\n    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                    "    s.settimeout(timeout)\n    result = s.connect_ex((ip, port))\n    s.close()\n    return result == 0\n```",
                ],
                "solution": M7_HEADER + "\n" + "import socket\nimport time\n\n" + CHECK_PORT_TIMEOUT,
            },
            {
                "title": "Scan engine",
                "concept": "`scan()` loops over the range, calls `check_port()` and collects the open ports in a list. "
                           "It **returns** results instead of printing them.",
                "code": [
                    ["open_ports = []", "an empty list (Mission 3)"],
                    ["for port in range(start, end + 1):", "end included (Mission 2)"],
                    ["open_ports.append(port)", "grow the list (Mission 3)"],
                    ["return open_ports", "after the loop, not inside it (Mission 3)"],
                ],
                "why": "Keeping the engine (scan) separate from the display (print) is how real tools work: the same "
                       "results can go to the screen, a file or a report.",
                "task": "Write `scan(ip, start, end)` that returns a list of the open ports from `start` to `end` "
                        "(inclusive), using `check_port()`.",
                "hints": [
                    "Empty list, loop over `range(start, end + 1)`, `if check_port(ip, port):` append, then return after the loop.",
                    "```python\ndef scan(ip, start, end):\n    open_ports = []\n    for port in range(start, end + 1):\n"
                    "        if check_port(ip, port):\n            open_ports.append(port)\n    return open_ports\n```",
                ],
                "solution": M7_HEADER + "\n" + "import socket\nimport time\n\n" + CHECK_PORT_TIMEOUT + "\n\n" + SCAN,
            },
            {
                "title": "Mission report",
                "concept": "Tie it together: ask, resolve, scan, report. `x is None` checks whether a variable holds "
                           "\"no value\", like the `None` your `resolve()` returned in Mission 4.",
                "code": [
                    ["ip = socket.gethostbyname(target)", "resolve the name, inside try/except (Mission 4)"],
                    ["started = time.time()", "stopwatch (Mission 6)"],
                    ["open_ports = scan(ip, start, end)", "your engine"],
                    ['print(f"[+] {port}/tcp open")', "one line per open port"],
                    ['print(f"[*] Done: {len(open_ports)} open in {time.time() - started:.2f}s")', "the summary"],
                ],
                "why": "A good report answers: which target, which range, what's open, how long. That's what goes into a "
                       "pentest report.",
                "task": "Main program: print a banner, ask for **target**, **start port**, **end port** (in that order), "
                        "resolve the target, run `scan()`, print each open port as `[+] PORT/tcp open`, then a summary "
                        "line. Try it: `127.0.0.1`, `1` to `10000`.",
                "hints": [
                    "`input()` for the target, `int(input())` for the ports, then `socket.gethostbyname(target)` in a "
                    "`try`, then `scan()`, then a `for` loop to print.",
                    "```python\ntry:\n    ip = socket.gethostbyname(target)\nexcept socket.gaierror:\n    ip = None\n\n"
                    "if ip is None:\n    print(...)\nelse:\n    open_ports = scan(ip, start, end)\n    for port in open_ports:\n"
                    "        print(...)\n```",
                ],
                "solution": M7_FINAL,
            },
        ],
        "quiz": [
            {
                "q": "Your scan of your Metasploitable VM shows nothing open at all. What do you check first?",
                "options": ["That the VM is running, you typed its correct IP, and it's in your scope",
                            "Widen the range to 1-65535", "Reinstall Python"],
                "answer": 0,
                "explain": "Metasploitable has dozens of open ports. Nothing open usually means the wrong IP, the VM is "
                           "down, or the networks don't connect.",
            },
            {
                "q": "Why does `scan()` return a list instead of printing inside the loop?",
                "options": ["Printing is slow",
                            "So other code can reuse the results: reports, banner grabbing, saving to a file",
                            "Lists use less memory"],
                "answer": 1,
                "explain": "You'll reuse that list straight away in Mission 8.",
            },
            {
                "q": "A connect scan completes the full TCP handshake. What does that mean for stealth?",
                "options": ["It's invisible", "The target's services see real connections and can log them",
                            "It only works on Windows"],
                "answer": 1,
                "explain": "Look at the **Lab log** tab: the lab target logged your scanner. nmap's SYN scan (`-sS`, needs "
                           "root) never completes the handshake, so most services never see it, but firewalls and IDS still can.",
            },
        ],
        "field": "You built `nmap -sT -p 1-10000 127.0.0.1`. Run that in a Kali terminal and compare: the open ports should match yours.",
    },
    # ------------------------------------------------------------------ 8
    {
        "id": 8,
        "title": "Recon Upgrade",
        "topic": "Bonus: services, banners, threads",
        "minutes": 20,
        "lab": True,
        "carry_from": 7,
        "briefing": "Bonus round: make your scanner tell you **what** is running, **which version**, and do it **fast**. "
                    "This is where port scanning becomes real reconnaissance.",
        "deliverable": "`scanner_v2.py`: a threaded scanner that names services and grabs banners.",
        "starter": M7_FINAL,
        "steps": [
            {
                "title": "Name that service",
                "concept": "A **dictionary** maps keys to values inside `{}`. `.get(key, default)` looks a key up and returns "
                           "`default` when it's missing, with no crash.",
                "code": [
                    ['SERVICES = {21: "ftp", 22: "ssh", 80: "http"}', "port -> service name"],
                    ["SERVICES[22]", "'ssh'"],
                    ['SERVICES.get(9999, "unknown")', "'unknown': safe lookup, no KeyError"],
                ],
                "why": "A port number is only a guess about what's running. Admins move services to odd ports to dodge "
                       "scanners, which is why the next step reads banners.",
                "task": "Add a `SERVICES` dict (at least 21 ftp, 22 ssh, 23 telnet, 25 smtp, 53 dns, 80 http, 443 https, "
                        "445 smb, 3306 mysql, 3389 rdp, 8080 http-alt) and `service_name(port)` that returns the name or "
                        "`\"unknown\"`. Show the name next to each open port in your report.",
                "hints": [
                    "Entries are `port: \"name\"` pairs separated by commas. The function is one line: "
                    "`return SERVICES.get(port, \"unknown\")`. Put both above your main code.",
                    "```python\ndef service_name(port):\n    return SERVICES.get(port, \"unknown\")\n```\nIn the report: "
                    "`print(f\"[+] {port}/tcp open  {service_name(port)}\")`",
                ],
                "solution": M8_S0,
            },
            {
                "title": "Banner grabbing",
                "concept": "Many services announce themselves the moment you connect. `s.recv(1024)` reads up to 1024 "
                           "**bytes**; `.decode()` turns bytes into text.",
                "code": [
                    ["s.connect((ip, port))", "raises an error on failure, so use try"],
                    ["data = s.recv(1024)", "wait for the service to speak (the timeout applies)"],
                    ['banner = data.decode(errors="ignore").strip()', "bytes to text; drop odd bytes and newlines"],
                    ["except OSError:", "refused, timed out, reset: all OSErrors"],
                ],
                "why": "Banners leak versions. `vsFTPd 2.3.4` on Metasploitable has a famous backdoor (CVE-2011-2523): one "
                       "banner can point straight at an exploit. Defenders hide or fake banners for this reason.",
                "task": "Write `grab_banner(ip, port, timeout=2)` that returns the banner text, or `\"\"` if anything fails. "
                        "Add it to your report. Notice: `{{ssh}}` says *unknown* by port number, but its banner says SSH. "
                        "And HTTP stays silent: web servers wait for *you* to speak first.",
                "hints": [
                    "Set up the socket like `check_port()`, then `try:` connect + recv + decode; `except OSError:` set the "
                    "banner to `\"\"`. Close the socket, then return.",
                    "```python\ndef grab_banner(ip, port, timeout=2):\n    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                    "    s.settimeout(timeout)\n    try:\n        s.connect((ip, port))\n"
                    "        banner = s.recv(1024).decode(errors=\"ignore\").strip()\n    except OSError:\n"
                    "        banner = \"\"\n    s.close()\n    return banner\n```",
                ],
                "solution": M8_S1,
            },
            {
                "title": "Go parallel",
                "concept": "A scan spends almost all its time **waiting** on the network. Threads wait on many ports at once. "
                           "`ThreadPoolExecutor` runs a pool of worker threads for you.",
                "code": [
                    ["from concurrent.futures import ThreadPoolExecutor", "standard-library thread pool"],
                    ["def probe(port):", "the small job each worker runs"],
                    ["    return port, check_port(ip, port)", "a pair: (port, True/False)"],
                    ["with ThreadPoolExecutor(max_workers=100) as pool:", "100 workers; 'with' cleans up after"],
                    ["    for port, is_open in pool.map(probe, ports):", "runs probe on every port; results come back in order"],
                ],
                "why": "100 workers can be up to 100x faster against filtered ports. But floods can knock over fragile "
                       "devices, trip IDS alerts and lose results. On scanme.nmap.org, stay gentle.",
                "task": "Write `scan_fast(ip, start, end, workers=100)` that returns the same list as `scan()` using a thread "
                        "pool and your `check_port()`. Define `probe()` **inside** `scan_fast()` so it can see `ip`. "
                        "Use it in your main code instead of `scan()`.",
                "hints": [
                    "Copy the shape of `scan()`: list, loop, append, return. Only the loop changes: it loops over "
                    "`pool.map(probe, range(start, end + 1))` inside the `with` block.",
                    "```python\ndef scan_fast(ip, start, end, workers=100):\n    def probe(port):\n"
                    "        return port, check_port(ip, port)\n\n    open_ports = []\n"
                    "    with ThreadPoolExecutor(max_workers=workers) as pool:\n"
                    "        for port, is_open in pool.map(probe, range(start, end + 1)):\n            if is_open:\n"
                    "                open_ports.append(port)\n    return open_ports\n```",
                ],
                "solution": M8_S2,
            },
            {
                "title": "Pro report",
                "concept": "In an f-string, `{value:<10}` pads the value to 10 characters, left-aligned. That's how you get "
                           "tidy columns.",
                "code": [
                    ["print(f\"{'PORT':<10}{'SERVICE':<11}BANNER\")", "header row"],
                    ['label = f"{port}/tcp"', ""],
                    ['print(f"{label:<10}{service_name(port):<11}{grab_banner(ip, port)}")', "one aligned row per port"],
                ],
                "why": "Aligned columns are what make nmap's output readable at a glance. A clean report is part of the job.",
                "task": "Print a `PORT  SERVICE  BANNER` header, then one aligned row per open port. Scan `127.0.0.1` from "
                        "`1` to `10000` and watch the lab services light up.",
                "hints": [
                    "Replace your report loop's print with the two-line pattern from the example, and print the header "
                    "row once, before the loop.",
                    "```python\nprint(f\"{'PORT':<10}{'SERVICE':<11}BANNER\")\nfor port in open_ports:\n"
                    "    label = f\"{port}/tcp\"\n    print(f\"{label:<10}{service_name(port):<11}{grab_banner(ip, port)}\")\n```",
                ],
                "solution": M8_S3,
            },
        ],
        "quiz": [
            {
                "q": "Why is banner grabbing so valuable during recon?",
                "options": ["Banners reveal software and versions you can match to known vulnerabilities (CVEs)",
                            "It makes the scan invisible", "It speeds up the scan"],
                "answer": 0,
                "explain": "Version, then CVE, then exploit: the classic path. It's also why defenders patch, hide banners and watch for grabs.",
            },
            {
                "q": "Why do threads speed up a scan, even on a single CPU core?",
                "options": ["Threads make each packet faster",
                            "The scan mostly waits on the network, and threads overlap the waiting",
                            "They skip closed ports"],
                "answer": 1,
                "explain": "Scanning is I/O-bound: the CPU is idle while each connect waits for a reply.",
            },
            {
                "q": "Why not use 5,000 threads against one host?",
                "options": ["Python forbids it",
                            "It can overwhelm the target or your network, trip IDS alerts and lose results",
                            "Threads only work on localhost"],
                "answer": 1,
                "explain": "Fast and gentle beats fast and broken. Real tools rate-limit for a reason.",
            },
        ],
        "field": "`nmap -sV` grabs banners and matches them against thousands of service fingerprints; masscan takes the "
                 "parallel idea to millions of packets per second.",
    },
]

DEBRIEF = {
    "title": "Course complete",
    "summary": "You wrote a TCP connect scanner from scratch, and you know what every line does.",
    "files": ["workspace/scanner.py (Mission 7)", "workspace/scanner_v2.py (Mission 8)"],
    "next": [
        "Check your work against the real thing: `nmap -sT -p 1-10000 127.0.0.1`, then compare.",
        "Scan your Metasploitable VM: add its IP under **Scope**, then compare your results with `nmap -sV <ip>`.",
        "Make it a real CLI tool with `argparse`: `python3 scanner.py 192.168.56.101 -p 1-1024`.",
        "Return the raw `connect_ex()` code so the report shows open, closed **and** filtered.",
        "Save results to JSON or CSV for your report.",
    ],
}

PLACEHOLDER = re.compile(r"\{\{(ftp|ssh|smtp|http|closed|filtered|app)\}\}")


def fill(value, ports):
    """Recursively replace {{name}} placeholders with live port numbers."""
    if isinstance(value, str):
        return PLACEHOLDER.sub(lambda m: str(ports.get(m.group(1), "?")), value)
    if isinstance(value, list):
        return [fill(v, ports) for v in value]
    if isinstance(value, dict):
        return {k: fill(v, ports) for k, v in value.items()}
    return value


def get(mid):
    for m in MISSIONS:
        if m["id"] == mid:
            return m
    raise KeyError(mid)


def public_course(ports):
    """Course content for the UI: everything except the solutions."""
    out = []
    for m in MISSIONS:
        pm = {k: v for k, v in m.items() if k not in ("steps", "starter")}
        pm["steps"] = [{k: v for k, v in s.items() if k != "solution"} for s in m["steps"]]
        out.append(fill(pm, ports))
    return out


def solution(mid, step, ports):
    return fill(get(mid)["steps"][step]["solution"], ports)


def starter(mid, ports):
    return fill(get(mid)["starter"], ports)
