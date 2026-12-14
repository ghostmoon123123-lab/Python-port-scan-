"""One check function per mission step.

A check adds results with ctx.ok / ctx.fail / ctx.warn (or ctx.expect /
ctx.require). The step passes when nothing failed. Failure messages say what
is wrong and what was observed, never the full answer: that's what the hint
tiers are for.
"""
import ast
import re

from .checklib import IP, StopCheck, clip, numbers_in

CHECKS = {}


def step(mission, index):
    def deco(fn):
        CHECKS[(mission, index)] = fn
        return fn
    return deco


def prepare(ctx, mission):
    """Default input for full runs and in-process loads, per mission."""
    lab = ctx.lab
    closed = str(lab.get("closed", 1))
    defaults = {
        1: ["127.0.0.1", "y"],
        2: ["20", "25"],
        3: ["127.0.0.1", "20", "25"],
        4: ["80", "80", "80"],
        7: ["127.0.0.1", closed, closed, "y"],
        8: ["127.0.0.1", closed, closed, "y"],
    }
    inputs = defaults.get(mission, [])
    ctx.load_inputs = inputs
    ctx.run_stdin = "".join(v + "\n" for v in inputs)


LIST_REPR = re.compile(r"^\s*\[[\d,\s'\"]*\]\s*$")


def lines_with(lines, number):
    pat = re.compile(rf"(?<![\d.]){number}(?![\d.])")
    return [l for l in lines if pat.search(l)]


# ==========================================================================
# Mission 1 - Target Acquisition
# ==========================================================================

@step(1, 0)
def m1_print(ctx):
    ctx.require(ctx.calls("print"), "Uses `print()`", hint="Call `print()` with your banner text in quotes inside the brackets.")
    r = ctx.must_run(ctx.run())
    ctx.expect(r.out.strip(), "Prints a banner line", r.transcript(), "Put your text in quotes inside print( ).")


@step(1, 1)
def m1_variable(ctx):
    ctx.require(ctx.assigns("target"), "Creates a variable named `target`",
                hint="Write `target = \"127.0.0.1\"` on its own line. The name must be exactly `target`, all lowercase.")
    r = ctx.must_run(ctx.run())
    if any(l.strip() == "target" for l in r.lines):
        ctx.fail("Prints the value stored in `target`", "Your output shows the word *target* itself.",
                 "Remove the quotes: `print(target)`, not `print(\"target\")`.")
    else:
        ctx.expect("127.0.0.1" in r.out, "Prints the value stored in `target`", r.transcript(),
                   "`print(target)` with no quotes prints what's inside the variable.")


@step(1, 2)
def m1_fstring(ctx):
    ctx.require(ctx.fstring_uses("target"), "Uses an f-string with `{target}` inside",
                hint="An f-string starts with `f` right before the quote: `f\"...{target}...\"`.")
    r = ctx.must_run(ctx.run())
    labeled = [l for l in r.lines if "127.0.0.1" in l and l.strip() != "127.0.0.1"]
    ctx.expect(labeled, "Prints a labeled line like `[*] Target: 127.0.0.1`", r.transcript(),
               "Put some label text before `{target}` inside the f-string.")


@step(1, 3)
def m1_input(ctx):
    asked = [a for a in ctx.assigns("target") if ctx.contains_call(a, "input")]
    ctx.require(asked, "Stores `input()` in `target`",
                hint="Put `input(\"Target IP: \")` on the right side of `target =`.")
    r = ctx.must_run(ctx.run("10.0.0.5\ny\n"))
    ctx.expect("10.0.0.5" in r.out, "Prints the target you typed", r.transcript(),
               "After asking, print the variable with your f-string.")


@step(1, 4)
def m1_if(ctx):
    ctx.require(len(ctx.calls("input")) >= 2, "Asks a second question with `input()`",
                hint="Store the answer in a new variable: `answer = input(...)`.")
    ctx.require(ctx.nodes(ast.If), "Uses `if` to check the answer",
                hint="`if answer == \"y\":` then an indented print. Don't forget the colon.")
    y = ctx.must_run(ctx.run("127.0.0.1\ny\n"), "Runs when you answer `y`")
    n = ctx.must_run(ctx.run("127.0.0.1\nn\n"), "Runs when you answer `n`")
    if y.out == n.out:
        ctx.fail("`y` and `n` give different results",
                 f"Both answers printed the same thing:\n```text\n{clip(y.out)}\n```",
                 "Check the comparison: `answer == \"y\"` (two equals signs, lowercase y in quotes), "
                 "and indent each print under its branch.")
        return
    ctx.ok("`y` and `n` give different results")
    ctx.expect(re.search(r"\[\+\]|confirm", y.out, re.I), "`y` prints `[+] Scope confirmed`", y.transcript())
    ctx.expect(re.search(r"\[-\]|abort", n.out, re.I), "`n` prints `[-] Aborting`", n.transcript())


# ==========================================================================
# Mission 2 - Port List
# ==========================================================================

@step(2, 0)
def m2_list(ctx):
    values = ctx.list_literal("ports")
    ctx.require(values is not None, "Creates a list named `ports`",
                hint="Square brackets: `ports = [21, 22, ...]`.")
    if any(isinstance(v, str) for v in values):
        ctx.fail("Ports are numbers, not text", "Some items are in quotes.",
                 "Remove the quotes: `21`, not `\"21\"`. Quotes make text.")
        return
    ints = [v for v in values if isinstance(v, int)]
    ctx.expect(len(ints) >= 5, "The list holds 21, 22, 23, 80 and 443", f"Your list has {len(ints)} numbers.")
    r = ctx.must_run(ctx.run())
    ctx.expect(any(LIST_REPR.match(l) for l in r.lines), "Prints the list", r.transcript(), "`print(ports)`")
    ctx.expect(len(values) in r.numbers, "Prints how many ports it holds", r.transcript(),
               "`len(ports)` counts the items. Print it.")


@step(2, 1)
def m2_loop(ctx):
    ctx.require(ctx.for_loops(over="ports"), "Loops with `for port in ports:`",
                hint="`for port in ports:` with a colon at the end, then an indented line.")
    r = ctx.must_run(ctx.run())
    values = [v for v in (ctx.list_literal("ports") or []) if isinstance(v, int)]
    body = [l for l in r.lines if not LIST_REPR.match(l)]
    missing = [v for v in values if not lines_with(body, v)]
    if missing and len(missing) == len(values) - 1:
        ctx.fail("Prints one line per port", f"Only one port was printed.\n```text\n{clip(r.out)}\n```",
                 "Indent the print by 4 spaces so it's *inside* the loop and runs every time.")
    else:
        ctx.expect(not missing, "Prints one line per port",
                   f"No line for: {', '.join(map(str, missing))}.\n```text\n{clip(r.out)}\n```",
                   "Use `{port}` inside an f-string so each line shows the current port.")


@step(2, 2)
def m2_range(ctx):
    ctx.require(ctx.for_loops(over_call="range"), "Loops over `range(...)`",
                hint="`for port in range(20, ...):`")
    r = ctx.must_run(ctx.run())
    nums = r.numbers
    if 20 not in nums or 24 not in nums:
        ctx.fail("Prints the ports from 20 to 25", r.transcript(), "Start the range at 20.")
    elif 25 not in nums:
        ctx.fail("Includes the last port, 25", "Your loop stopped at 24.",
                 "Off by one! `range()` stops *before* its second number.")
    elif 26 in nums:
        ctx.fail("Stops at 25", "Your loop printed 26.", "The second number in `range()` is one past the last port.")
    else:
        ctx.ok("Prints every port from 20 to 25, including 25")


@step(2, 3)
def m2_int_input(ctx):
    converted = [c for c in ctx.calls("int") if ctx.contains_call(c, "input")]
    ctx.require(converted or (ctx.calls("int") and ctx.calls("input")), "Converts input to numbers with `int()`",
                hint="Wrap it: `int(input(\"Start port: \"))`.")
    r = ctx.must_run(ctx.run("30\n33\n"))
    nums = r.numbers
    if not {30, 31, 32} <= nums:
        ctx.fail("Prints the range you typed", r.transcript(),
                 "Ask for start first, then end, and use both variables in `range()`.")
    elif 33 not in nums:
        ctx.fail("Includes the end port", f"{r.transcript()}\nPort 33 is missing.", "Remember the `+ 1`.")
    elif 34 in nums:
        ctx.fail("Stops at the end port", f"{r.transcript()}\nPort 34 shouldn't be there.")
    else:
        ctx.ok("Prints exactly the range you typed (I typed 30 and 33)")


# ==========================================================================
# Mission 3 - Toolkit
# ==========================================================================

@step(3, 0)
def m3_banner(ctx):
    ctx.need_fn("banner", example="banner()")
    ctx.require(ctx.calls("banner", toplevel=True), "Calls `banner()` so it runs",
                hint="Defining isn't running. Add `banner()` on its own line, with no indent.")
    r = ctx.must_run(ctx.run())
    ctx.expect(r.out.strip(), "The banner appears when you run", r.transcript())


def _bool_cases(ctx, name, cases, label, hint):
    wrong = []
    for arg, expected in cases:
        res = ctx.call(name, arg)
        if res.timed_out:
            ctx.stop(label, f"`{name}({arg!r})` never returned.", "Look for an endless loop.")
        if res.raised:
            ctx.stop(label, f"`{name}({arg!r})` raised `{res.exc_type}: {res.exc}`.")
        if res.value is None:
            ctx.stop(label, f"`{name}({arg!r})` returned `None`.",
                     "Use `return` to send the answer back. `print()` only shows it on screen.")
        if bool(res.value) != expected:
            wrong.append(f"`{name}({arg!r})` returned `{res.value!r}`, expected `{expected}`")
    ctx.expect(not wrong, label, "\n".join(wrong), hint)


@step(3, 1)
def m3_valid(ctx):
    ctx.need_fn("is_valid_port", 1, "is_valid_port(port)")
    _bool_cases(ctx, "is_valid_port", [(80, True), (1, True), (65535, True), (0, False), (65536, False), (-5, False)],
                "Returns True for 1-65535 and False for anything else",
                "Check both ends: is 1 allowed? Is 65535? Use `<=` to include the edges.")


@step(3, 2)
def m3_build(ctx):
    ctx.need_fn("build_port_list", 2, "build_port_list(start, end)")
    label = "Returns every valid port from start to end"
    for (a, b), exp in [((20, 25), list(range(20, 26))), ((0, 3), [1, 2, 3]), ((65534, 65536), [65534, 65535])]:
        res = ctx.call("build_port_list", a, b)
        shown = ctx.show_call("build_port_list", a, b)
        if res.raised:
            ctx.stop(label, f"`{shown}` raised `{res.exc_type}: {res.exc}`.")
        if res.value is None:
            ctx.stop(label, f"`{shown}` returned `None`.", "Add `return ports` after the loop.")
        got = res.value
        if got == exp:
            continue
        detail = f"`{shown}` returned `{got!r}`, expected `{exp!r}`."
        if isinstance(got, list) and len(got) == 1 and len(exp) > 1:
            ctx.stop(label, detail, "Your `return` is inside the loop, so it returns after the first port. "
                                    "Un-indent it to line up with `for`.")
        if isinstance(got, list) and got == exp[:-1]:
            ctx.stop(label, detail, "Off by one: the end port is missing. `range(start, end + 1)`.")
        if isinstance(got, list) and 0 in got or (isinstance(got, list) and 65536 in got):
            ctx.stop(label, detail, "Invalid ports got through. Only append when `is_valid_port(port)` is True.")
        ctx.stop(label, detail)
    ctx.ok(label)
    if not ctx.calls("is_valid_port", within="build_port_list"):
        ctx.warn("Reuses `is_valid_port()`", "It works, but the point is to reuse your validator.",
                 "Call `is_valid_port(port)` inside the loop.")


@step(3, 3)
def m3_wire(ctx):
    ctx.require(ctx.calls("build_port_list", toplevel=True), "Calls `build_port_list()` in your main code",
                hint="`ports = build_port_list(start, end)`")
    r1 = ctx.must_run(ctx.run("127.0.0.1\n20\n25\n"), "Runs with target, start and end")
    ctx.expect(6 in r1.numbers and "127.0.0.1" in r1.out, "Reports `6 ports queued for 127.0.0.1` (20 to 25)",
               r1.transcript(), "Use `len()` on the list and include the target in the f-string.")
    r2 = ctx.run("127.0.0.1\n0\n4\n")
    ctx.expect(r2.ok and 4 in r2.numbers and 5 not in r2.numbers, "Skips invalid ports (0 to 4 gives 4)",
               r2.transcript(), "Count the list that `build_port_list()` returns, not `end - start`.")
    if not ctx.calls("banner", toplevel=True):
        ctx.warn("Shows the banner first", hint="Call `banner()` at the start of your main code.")


# ==========================================================================
# Mission 4 - Fail Safe
# ==========================================================================

@step(4, 0)
def m4_crash(ctx):
    out = ctx.last_run.get("output", "")
    if "ValueError" in out:
        ctx.ok("You crashed it on purpose and got a `ValueError` traceback")
    elif ctx.catches("ValueError"):
        ctx.ok("You're ahead: your code already catches `ValueError`")
    else:
        ctx.fail("Crash it on purpose: type `abc` at the prompt", None,
                 "Press Run, click the terminal, type `abc` and press Enter. A red `ValueError` should appear.")


@step(4, 1)
def m4_try(ctx):
    specific = ctx.catches("ValueError")
    broad = ctx.broad_handlers()
    if not specific and not broad:
        ctx.stop("Uses `try` / `except ValueError`", None,
                 "Indent the risky lines under `try:`, then add `except ValueError:` below.")
    r = ctx.run("abc\n")
    if r.timed_out:
        ctx.stop("Typing `abc` doesn't crash it", r.transcript())
    if not r.ok:
        hint = None
        if r.error_type == "NameError":
            hint = "The print that uses `port` ran even though `port` was never set. Move it inside the `try`."
        ctx.stop("Typing `abc` doesn't crash it", r.transcript(), hint)
    ctx.ok("Typing `abc` doesn't crash it")
    ctx.expect(re.search(r"\[-\]|not|invalid|error|bad", r.out, re.I), "Prints a friendly error message",
               r.transcript(), "Print something like `[-] Not a valid port` in the except block.")
    r2 = ctx.run("80\n")
    ctx.expect(r2.ok and 80 in r2.numbers, "A real number still works (I typed 80)", r2.transcript())
    if not specific:
        ctx.warn("Catches a specific error", "Your except catches *everything*.",
                 "Prefer `except ValueError:`. Catching everything hides real bugs and even Ctrl+C.")


@step(4, 2)
def m4_get_port(ctx):
    ctx.need_fn("get_port", 1, "get_port(prompt)")
    label = "Keeps asking until it gets a port from 1 to 65535"
    res = ctx.call("get_port", "Port: ", inputs=["abc", "0", "70000", "443"], timeout=4)
    typed = "I typed `abc`, `0`, `70000`, then `443`."
    if res.timed_out:
        ctx.stop(label, f"{typed} It never returned.", "Is `return` inside the loop, after the range check?")
    if res.exc_type == "ValueError":
        ctx.stop(label, f"{typed} `abc` crashed it with ValueError.", "Put the `int(input(...))` inside `try`.")
    if res.exc_type == "EOFError":
        ctx.stop(label, f"{typed} It kept asking even after `443`.", "Return the port once it passes the range check.")
    if res.raised:
        ctx.stop(label, f"{typed} It raised `{res.exc_type}: {res.exc}`.")
    if res.value in (0, 70000):
        ctx.stop(label, f"{typed} It accepted `{res.value}`.", "Check `1 <= port <= 65535` before returning.")
    if res.value is None:
        ctx.stop(label, f"{typed} It returned `None`.", "Use `return port`, not print.")
    ctx.expect(res.value == 443, label, f"{typed} It returned `{res.value!r}`.")
    res2 = ctx.call("get_port", "Port: ", inputs=["8080"])
    ctx.expect(res2.value == 8080, "Returns a valid port straight away (I typed 8080)",
               f"It returned `{res2.value!r}`" + (f" and raised {res2.exc_type}" if res2.raised else ""))
    ctx.expect(ctx.calls("get_port", toplevel=True), "Your program uses `get_port()`",
               hint="Replace the old code with `port = get_port(\"Port: \")`.")


@step(4, 3)
def m4_resolve(ctx):
    ctx.require(ctx.imports("socket"), "Imports `socket`", hint="Add `import socket` at the top of the file.")
    ctx.need_fn("resolve", 1, "resolve(host)")
    res = ctx.call("resolve", "localhost", timeout=8)
    if res.raised:
        ctx.stop("`resolve(\"localhost\")` returns an IP", f"It raised `{res.exc_type}: {res.exc}`.")
    ctx.expect(isinstance(res.value, str) and res.value.startswith("127."), "`resolve(\"localhost\")` returns 127.0.0.1",
               f"It returned `{res.value!r}`.", "Return the result of `socket.gethostbyname(host)`.")
    bad = ctx.call("resolve", "no-such-host.invalid", timeout=10)
    label = "`resolve(\"no-such-host.invalid\")` returns `None` without crashing"
    if bad.timed_out:
        ctx.stop(label, "The lookup took more than 10 seconds.", "Your DNS may be slow or offline. Try again.")
    if bad.raised:
        ctx.stop(label, f"It raised `{bad.exc_type}: {bad.exc}`.",
                 "Catch it: `except socket.gaierror:` then `return None`.")
    if bad.value is None:
        ctx.ok(label)
    elif isinstance(bad.value, str):
        import socket
        try:
            socket.gethostbyname("no-such-host.invalid")
            ctx.warn(label, "Your DNS resolver answers even for names that don't exist (DNS hijacking), "
                            "so this can't be tested here.")
        except OSError:
            ctx.fail(label, f"It returned `{bad.value!r}`.")
    else:
        ctx.fail(label, f"It returned `{bad.value!r}`.", "Return `None` (no quotes) in the except block.")


# ==========================================================================
# Mission 5 - First Contact
# ==========================================================================

def _socket_calls(ctx, within=None):
    return [c for c in ctx.calls("socket", within=within) if ctx.dotted(c.func) in ("socket.socket", "socket")]


@step(5, 0)
def m5_socket(ctx):
    ctx.require(ctx.imports("socket"), "Imports `socket`", hint="`import socket` goes at the top.")
    made = _socket_calls(ctx)
    ctx.require(made, "Creates a socket with `socket.socket(...)`",
                hint="`s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)`")
    args = {ctx.dotted(a).split(".")[-1] for a in made[0].args}
    if not args:
        ctx.warn("Says which protocol it wants", "No arguments: Python defaults to IPv4 + TCP, but be explicit.",
                 "Pass `socket.AF_INET, socket.SOCK_STREAM`.")
    else:
        ctx.expect({"AF_INET", "SOCK_STREAM"} <= args, "Asks for IPv4 + TCP (`AF_INET`, `SOCK_STREAM`)",
                   f"Your arguments: {', '.join(sorted(args))}")
    ctx.expect(ctx.calls("close"), "Closes the socket", hint="`s.close()` at the end.")
    r = ctx.must_run(ctx.run())
    ctx.expect("socket" in r.out, "Prints the socket", r.transcript(), "`print(s)`")


@step(5, 1)
def m5_connect(ctx):
    ssh, closed = ctx.lab.get("ssh"), ctx.lab.get("closed")
    ctx.require(ctx.calls("connect_ex"), "Uses `connect_ex()`", hint="`result = s.connect_ex((\"127.0.0.1\", PORT))`")
    r = ctx.run(timeout=15)
    if not r.ok and "Bad file descriptor" in r.err:
        ctx.stop("Your program runs without errors", r.transcript(),
                 "You reused a closed socket. Create a new socket before the second connect.")
    ctx.must_run(r)
    nums = r.numbers
    ctx.expect(0 in nums, f"Port {ssh} answered with `0` (open)", r.transcript(),
               f"Connect to `(\"127.0.0.1\", {ssh})` and print the result.")
    if 106 in nums:
        ctx.fail(f"Port {closed} answered with `111` (refused)", "You got 106: *already connected*.",
                 "A socket connects once. Create a new socket for the second port.")
    else:
        ctx.expect(111 in nums, f"Port {closed} answered with `111` (refused)", r.transcript(),
                   f"Use a new socket and connect to port {closed}.")


def _close_before_return(ctx, fn_name):
    fn = ctx.func(fn_name)
    if fn is None:
        return
    uses_with = any(isinstance(n, ast.With) for n in ast.walk(fn))
    closes = [c for c in ctx.calls("close", within=fn_name)]
    if not closes and not uses_with:
        ctx.fail("Closes the socket", None, "Call `s.close()` before the `return`.")
        return
    body = fn.body
    ret = next((i for i, st in enumerate(body) if isinstance(st, ast.Return)), None)
    close_idx = [i for i, st in enumerate(body)
                 if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and ctx.call_name(st.value) == "close"]
    if ret is not None and close_idx and all(i > ret for i in close_idx):
        ctx.fail("Closes the socket", "`s.close()` comes after `return`, so it never runs.",
                 "Move `s.close()` above the return line.")
        return
    ctx.ok("Closes the socket")


def _check_port_basics(ctx, label_open="Says `True` for an open port", label_closed="Says `False` for a closed port"):
    op, cp = ctx.open_port(), ctx.closed_port()
    a = ctx.call("check_port", IP, op, timeout=6)
    b = ctx.call("check_port", IP, cp, timeout=6)
    for res, port in ((a, op), (b, cp)):
        if res.timed_out:
            ctx.stop("`check_port()` returns", f"`check_port('{IP}', {port})` never returned.")
        if res.raised:
            ctx.stop("`check_port()` returns", f"`check_port('{IP}', {port})` raised `{res.exc_type}: {res.exc}`.")
    if a.value == 0 or b.value == 111:
        ctx.stop("Returns True/False, not the raw code",
                 f"Open port gave `{a.value!r}`, closed gave `{b.value!r}`.",
                 "Compare: `return result == 0`.")
    ctx.expect(a.value is True, label_open, f"Open test port {op} gave `{a.value!r}`.",
               "`return result == 0`")
    ctx.expect(b.value is False, label_closed, f"Closed test port {cp} gave `{b.value!r}`.")


@step(5, 2)
def m5_check_port(ctx):
    ctx.need_fn("check_port", 2, "check_port(ip, port)")
    _check_port_basics(ctx)
    _close_before_return(ctx, "check_port")
    ctx.must_run(ctx.run(timeout=15))


@step(5, 3)
def m5_mini_scan(ctx):
    ctx.need_fn("check_port", 2, "check_port(ip, port)")
    looped = [f for f in ctx.for_loops() if any(ctx.call_name(c) == "check_port"
                                                for c in ast.walk(f) if isinstance(c, ast.Call))]
    ctx.require(looped, "Calls `check_port()` inside a `for` loop", hint="`for port in [...]:` then `if check_port(...):`")
    r = ctx.must_run(ctx.run(timeout=20))
    wrong = []
    for name in ("ftp", "ssh", "smtp", "http"):
        port = ctx.lab.get(name)
        if port is None:
            continue
        rows = lines_with(r.lines, port)
        if not rows:
            wrong.append(f"no line for {port}")
        elif not any(re.search(r"open", l, re.I) and not re.search(r"closed", l, re.I) for l in rows):
            wrong.append(f"{port} should be open")
    closed = ctx.lab.get("closed")
    rows = lines_with(r.lines, closed)
    if not rows:
        wrong.append(f"no line for {closed}")
    elif not any(re.search(r"closed|\[-\]", l, re.I) for l in rows):
        wrong.append(f"{closed} should be closed")
    ctx.expect(not wrong, "Reports every lab port correctly",
               "; ".join(wrong) + f"\n```text\n{clip(r.out)}\n```",
               "Print one line per port with `open` or `closed` in it.")


# ==========================================================================
# Mission 6 - Silent Ports
# ==========================================================================

def _uses_clock(ctx):
    return any(ctx.calls(n) for n in ("time", "perf_counter", "monotonic"))


@step(6, 0)
def m6_hang(ctx):
    filtered = ctx.lab.get("filtered")
    ctx.require(_uses_clock(ctx), "Measures time with `time.time()`",
                hint="`start = time.time()` before the call, `time.time() - start` after.")
    ctx.require(str(filtered) in ctx.src, f"Tries the filtered port {filtered}",
                hint=f"Call `check_port(\"127.0.0.1\", {filtered})`.")
    lr = ctx.last_run
    felt = lr.get("stopped") or (lr.get("duration") or 0) >= 8
    ahead = bool(ctx.calls("settimeout"))
    if felt:
        ctx.ok("You watched it hang, then stopped it")
    elif ahead:
        ctx.ok("You're ahead: you already added a timeout")
    else:
        ctx.fail("Watch it hang, then stop it", None,
                 f"Run it. When it freezes on port {filtered}, wait about 10 seconds, then press Stop.")


def _settimeout_before_connect(ctx, fn_name="check_port"):
    sets = ctx.calls("settimeout", within=fn_name)
    if not sets:
        ctx.stop("Sets a timeout inside `check_port()`", None, "Add `s.settimeout(1)` right after creating the socket.")
    connects = ctx.calls("connect_ex", within=fn_name) + ctx.calls("connect", within=fn_name)
    if connects and min(c.lineno for c in connects) < min(c.lineno for c in sets):
        ctx.stop("Sets the timeout before connecting", "`settimeout()` comes after `connect_ex()`.",
                 "Move it up: the timeout must be set before the connect.")
    ctx.ok("Sets a timeout before connecting")
    return sets[0]


def _filtered_fast(ctx, args, limit, label):
    fp = ctx.filtered_port()
    if fp is None:
        ctx.warn(label, "Couldn't create a filtered test port on this system, so this wasn't tested.")
        return
    res = ctx.call("check_port", IP, fp, *args, timeout=max(6, limit + 3))
    if res.timed_out:
        ctx.stop(label, f"`check_port()` was still waiting after {max(6, limit + 3)}s.",
                 "The timeout isn't working. Is `settimeout()` called on the same socket you connect with?")
    if res.raised:
        ctx.stop(label, f"It raised `{res.exc_type}: {res.exc}`.",
                 "Use `connect_ex()`: it returns an error code on timeout instead of raising.")
    ctx.expect(res.value is False and res.duration < limit, label,
               f"Returned `{res.value!r}` after {res.duration:.2f}s.")


@step(6, 1)
def m6_timeout(ctx):
    ctx.need_fn("check_port", 2, "check_port(ip, port)")
    _settimeout_before_connect(ctx)
    _filtered_fast(ctx, (), 3.0, "Gives up on a filtered port within a few seconds")
    _check_port_basics(ctx)


@step(6, 2)
def m6_tune(ctx):
    fn = ctx.need_fn("check_port", 3, "check_port(ip, port, timeout=0.5)")
    if not fn.args.defaults:
        ctx.stop("`timeout` has a default value", None, "Write `timeout=0.5` in the parameter list.")
    default = ctx.literal_default(fn)
    if isinstance(default, (int, float)) and not 0 < default <= 3:
        ctx.warn("Uses a sensible default", f"Your default is {default}.", "Somewhere around 0.5 s works on a LAN.")
    else:
        ctx.ok("`timeout` has a default value")
    call = _settimeout_before_connect(ctx)
    pname = fn.args.args[2].arg
    if call.args and isinstance(call.args[0], ast.Constant):
        ctx.stop("`settimeout()` uses the parameter", f"It uses the fixed value {call.args[0].value}.",
                 f"Pass the parameter: `s.settimeout({pname})`.")
    _filtered_fast(ctx, (0.2,), 1.0, "Honors the timeout you pass in (0.2 s test)")
    _check_port_basics(ctx)
    r = ctx.must_run(ctx.run(timeout=20))
    ctx.expect(re.search(r"\d\.\d+\s*s", r.out), "Prints the total scan time", r.transcript(),
               "Start the stopwatch before the loop and print `time.time() - start` after it.")


# ==========================================================================
# Mission 7 - Full Scan
# ==========================================================================

@step(7, 0)
def m7_foundations(ctx):
    ctx.require(ctx.imports("socket"), "Imports `socket`", hint="`import socket` under the Imports comment.")
    ctx.expect(ctx.imports("time"), "Imports `time`", hint="`import time`: you'll time the scan in step 3.")
    fn = ctx.need_fn("check_port", 3, "check_port(ip, port, timeout=0.5)")
    if not fn.args.defaults:
        ctx.fail("`timeout` has a default value", None, "`timeout=0.5` in the parameter list.")
    _settimeout_before_connect(ctx)
    _filtered_fast(ctx, (0.3,), 1.5, "Doesn't hang on filtered ports")
    _check_port_basics(ctx)
    _close_before_return(ctx, "check_port")


def _scan_test(ctx, name, size, offsets, timeout=15):
    base = ctx.port_block(size, offsets)
    start, end = base, base + size - 1
    exp = [base + i for i in offsets]
    label = f"`{name}()` finds exactly the open ports, start to end inclusive"
    res = ctx.call(name, IP, start, end, timeout=timeout)
    shown = ctx.show_call(name, IP, start, end)
    if res.timed_out:
        ctx.stop(label, f"`{shown}` took more than {timeout}s.", "Is `check_port()` using its timeout?")
    if res.raised:
        ctx.stop(label, f"`{shown}` raised `{res.exc_type}: {res.exc}`.")
    got = res.value
    if got is None:
        ctx.stop(label, f"`{shown}` returned `None`.", "Return the list after the loop.")
    if not isinstance(got, list):
        ctx.stop(label, f"`{shown}` returned a `{type(got).__name__}`, not a list.",
                 "Collect the ports in a list with `.append()` and return the list.")
    detail = f"Open test ports were {exp}. `{shown}` returned `{got!r}`."
    if got == exp:
        ctx.ok(label)
    elif got == exp[:-1]:
        ctx.stop(label, detail, "The last port is missing: off by one. `range(start, end + 1)`.")
    elif len(got) <= 1 and len(exp) > 1:
        ctx.stop(label, detail, "Is your `return` inside the loop? It should line up with `for`.")
    elif sorted(got) == exp:
        ctx.stop(label, detail + " (out of order)", "Return the ports in ascending order.")
    else:
        ctx.stop(label, detail)
    return res


@step(7, 1)
def m7_scan(ctx):
    ctx.need_fn("check_port", 2)
    ctx.need_fn("scan", 3, "scan(ip, start, end)")
    _scan_test(ctx, "scan", 8, [1, 4, 7])
    if not ctx.calls("check_port", within="scan"):
        ctx.fail("`scan()` uses `check_port()`", None, "Call `check_port(ip, port)` inside the loop.")


def _report_test(ctx, extra_checks=None, banners=None, offsets=(1, 4), size=6, timeout=30):
    base = ctx.port_block(size, list(offsets), banners)
    start, end = base, base + size - 1
    r = ctx.must_run(ctx.run(f"127.0.0.1\n{start}\n{end}\ny\n", timeout=timeout), "Runs a full scan")
    exp = [base + i for i in offsets]
    missing = [p for p in exp if not any(re.search(r"open", l, re.I) or "/tcp" in l for l in lines_with(r.lines, p))]
    rows = [l for l in r.lines if not (lines_with([l], start) and lines_with([l], end))]  # skip "ports X-Y" lines
    false_pos = [base + i for i in range(size) if i not in offsets
                 and any(re.search(r"open", l, re.I) for l in lines_with(rows, base + i))]
    transcript = r.transcript()
    ctx.expect(not missing, "Reports every open port", f"Missing: {missing}.\n{transcript}",
               "Loop over the list `scan()` returns and print each port.")
    ctx.expect(not false_pos, "Doesn't report closed ports as open", f"Wrongly open: {false_pos}.\n{transcript}")
    if extra_checks:
        extra_checks(r, base)
    return r


@step(7, 2)
def m7_report(ctx):
    ctx.need_fn("scan", 3, "scan(ip, start, end)")
    ctx.require(ctx.calls("gethostbyname"), "Resolves the target with `socket.gethostbyname()`",
                hint="`ip = socket.gethostbyname(target)` before you scan.")
    ctx.require(ctx.calls("scan", toplevel=True) or ctx.calls("scan_fast", toplevel=True),
                "Your main code calls `scan()`", hint="`open_ports = scan(ip, start, end)`")

    def summary(r, base):
        ctx.expect(2 in r.numbers and re.search(r"\d\.\d+\s*s", r.out),
                   "Prints a summary with the number of open ports and the time", r.transcript(),
                   "After the loop: `print(f\"[*] Done: {len(open_ports)} open in {...:.2f}s\")`")

    _report_test(ctx, summary)
    bad = ctx.run("no-such-host.invalid\n1\n2\ny\n", timeout=15)
    if not bad.ok and "gaierror" in bad.err:
        ctx.warn("Survives a mistyped hostname", "A bad hostname crashes your scanner with `socket.gaierror`.",
                 "Wrap `gethostbyname()` in `try` / `except socket.gaierror:` (Mission 4).")


# ==========================================================================
# Mission 8 - Recon Upgrade
# ==========================================================================

@step(8, 0)
def m8_services(ctx):
    ctx.need_fn("service_name", 1, "service_name(port)")
    wrong = []
    for port, names in ((22, ("ssh",)), (80, ("http", "www")), (445, ("smb", "microsoft-ds")),
                        (3389, ("rdp", "ms-wbt-server"))):
        res = ctx.call("service_name", port)
        if res.raised:
            ctx.stop("Looks up service names", f"`service_name({port})` raised `{res.exc_type}: {res.exc}`.")
        v = str(res.value).lower()
        if not any(n in v for n in names):
            wrong.append(f"`service_name({port})` returned `{res.value!r}`")
    ctx.expect(not wrong, "Knows 22 ssh, 80 http, 445 smb and 3389 rdp", "\n".join(wrong),
               "Add those `port: \"name\"` pairs to your `SERVICES` dictionary.")
    res = ctx.call("service_name", 54321)
    if res.raised:
        ctx.stop("Unknown ports return `\"unknown\"`", f"`service_name(54321)` raised `{res.exc_type}: {res.exc}`.",
                 "Use `SERVICES.get(port, \"unknown\")` instead of `SERVICES[port]`.")
    ctx.expect(res.value == "unknown", "Unknown ports return `\"unknown\"`", f"It returned `{res.value!r}`.")
    ctx.expect(ctx.calls("service_name", toplevel=True), "Your report shows the service name",
               hint="Call `service_name(port)` inside your report's print.")


@step(8, 1)
def m8_banner(ctx):
    fn = ctx.need_fn("grab_banner", 2, "grab_banner(ip, port, timeout=2)")
    takes_timeout = ctx.nparams(fn) >= 3
    text = "SSH-2.0-PyScanCheck_1.0"
    bp = ctx.open_port((text + "\r\n").encode())
    res = ctx.call("grab_banner", IP, bp, *((2,) if takes_timeout else ()), timeout=8)
    label = "Returns the banner text"
    if res.timed_out:
        ctx.stop(label, "It never returned.", "Set a timeout on the socket.")
    if res.raised:
        ctx.stop(label, f"It raised `{res.exc_type}: {res.exc}`.")
    if isinstance(res.value, bytes):
        ctx.stop(label, f"It returned bytes: `{res.value!r}`.", "Turn bytes into text with `.decode(errors=\"ignore\")`.")
    if not isinstance(res.value, str) or text not in res.value:
        ctx.stop(label, f"The test service sent `{text}`; you returned `{res.value!r}`.")
    ctx.ok(label)
    if res.value != text:
        ctx.warn("Strips whitespace", f"You returned `{res.value!r}`.", "Add `.strip()` to drop the trailing newline.")
    silent = ctx.open_port()
    s = ctx.call("grab_banner", IP, silent, *((1,) if takes_timeout else ()), timeout=8)
    if s.timed_out or s.raised or s.value:
        ctx.stop("Returns `\"\"` for a silent service, without crashing",
                 "Timed out." if s.timed_out else (f"Raised `{s.exc_type}`." if s.raised else f"Returned `{s.value!r}`."),
                 "Catch `OSError` (a timeout is one) and return `\"\"`.")
    ctx.ok("Returns `\"\"` for a silent service, without crashing")
    cp = ctx.closed_port()
    c = ctx.call("grab_banner", IP, cp, timeout=6)
    ctx.expect(not c.raised and not c.value, "Returns `\"\"` for a closed port, without crashing",
               f"Raised `{c.exc_type}: {c.exc}`." if c.raised else f"Returned `{c.value!r}`.",
               "`connect()` raises ConnectionRefusedError, an OSError. Catch it.")
    ctx.expect(ctx.calls("grab_banner", toplevel=True), "Your report shows the banner",
               hint="Call `grab_banner(ip, port)` inside your report's print.")


@step(8, 2)
def m8_threads(ctx):
    ctx.need_fn("check_port", 2)
    ctx.need_fn("scan_fast", 3, "scan_fast(ip, start, end, workers=100)")
    ctx.require(ctx.calls("ThreadPoolExecutor", within="scan_fast") or ctx.calls("Thread", within="scan_fast"),
                "Uses a thread pool", hint="`with ThreadPoolExecutor(max_workers=workers) as pool:`")
    _scan_test(ctx, "scan_fast", 12, [2, 5, 11])

    # Speed test: swap in a slow fake check_port (0.2 s each) and time 40 ports.
    loaded = ctx.load()
    real = loaded.ns.get("check_port")
    fake_open = {41003, 41017, 41030}
    import time as _t

    def fake_check_port(ip, port, *args, **kwargs):
        _t.sleep(0.2)
        return port in fake_open

    loaded.ns["check_port"] = fake_check_port
    try:
        res = ctx.call("scan_fast", IP, 41000, 41039, timeout=15)
    finally:
        loaded.ns["check_port"] = real
    label = "Runs in parallel: 40 slow ports in under 3 s (one at a time would take 8 s)"
    if res.timed_out:
        ctx.stop(label, "It took more than 15 s.")
    if res.raised:
        ctx.stop(label, f"It raised `{res.exc_type}: {res.exc}`.")
    if res.value != sorted(fake_open):
        ctx.stop(label, f"With a simulated network it returned `{res.value!r}`.",
                 "Make sure `probe()` calls `check_port(ip, port)`.")
    ctx.expect(res.duration < 3, label, f"It took {res.duration:.1f}s.",
               "Are the checks really going through `pool.map()`?")
    ctx.expect(ctx.calls("scan_fast", toplevel=True), "Your main code uses `scan_fast()`",
               hint="`open_ports = scan_fast(ip, start, end)`")


@step(8, 3)
def m8_report(ctx):
    ctx.need_fn("scan_fast", 3)
    text = "SSH-2.0-PyScanReport_2.0"

    def extras(r, base):
        ctx.expect(re.search(r"PORT", r.out) and re.search(r"SERVICE", r.out, re.I),
                   "Prints a `PORT  SERVICE  BANNER` header", r.transcript())
        ctx.expect(text in r.out, "Shows each banner", r.transcript(), "Call `grab_banner(ip, port)` in the row.")
        ctx.expect("unknown" in r.out.lower(), "Shows each service name", r.transcript(),
                   "Call `service_name(port)` in the row.")
        rows = [l for l in r.lines if text in l]
        if rows and not re.search(r"\s{2,}", rows[0]):
            ctx.warn("Columns line up", "Your columns aren't padded.", "Use `{value:<10}` in the f-string.")

    _report_test(ctx, extras, banners={4: (text + "\r\n").encode()}, timeout=40)


# --------------------------------------------------------------------------

def run(ctx, mission, index):
    prepare(ctx, mission)
    if ctx.syntax_error is not None:
        e = ctx.syntax_error
        line = f" on line {e.lineno}" if e.lineno else ""
        ctx.fail(f"Python can't read your code: {type(e).__name__}{line}", f"`{e.msg}`",
                 "Look for a missing colon `:`, quote, or bracket on that line or the one just above it.")
        return
    fn = CHECKS[(mission, index)]
    try:
        fn(ctx)
    except StopCheck:
        pass
    if not ctx.results:
        ctx.fail("No checks ran")
