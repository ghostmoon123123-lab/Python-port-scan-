# PyScan Lab

**A hands-on, 2-hour Python course where you build your own TCP port scanner from scratch.**

Eight short missions, each one ends with code that runs. The mission is on the left; a code editor and a real terminal are on the right. Your code runs with real `python3` and real sockets against a safe lab target on your own machine.

![PyScan Lab: mission on the left, editor and terminal on the right](docs/screenshot.png)

## Start it (Kali Linux)

```bash
git clone https://github.com/ghostmoon123123-lab/Python-port-scan-.git
cd Python-port-scan-
python3 course.py
```

Your browser opens the course. If it doesn't, copy the **Course** link printed in the terminal (it contains a one-time key) into Firefox.

To stop, press `Ctrl+C` in that terminal. Your code and progress are saved as you go: run `python3 course.py` again to pick up where you left off.

**Nothing to install.** The course uses only Python's standard library (Python 3.8 or newer; Kali ships with it), so there is no `pip install` and no virtual environment needed. If you prefer to keep every project in a venv anyway, this works too:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 course.py
```

(If `venv` says `ensurepip is not available`, run `sudo apt install python3-venv` first.)

Options:

| Command | What it does |
|---|---|
| `python3 course.py --no-browser` | Don't open a browser; just print the link |
| `python3 course.py --port 8800` | Serve the course on a different port (default 7331) |
| `python3 course.py --workspace ~/pyscan` | Keep your code and progress somewhere else |

## The missions

| # | Mission | You learn | You build | Time |
|---|---|---|---|---|
| 1 | Target Acquisition | Variables, `print`, `input` | A tool that asks for a target and confirms you're authorized | 12 min |
| 2 | Port List | Lists & loops | A port-range expander, like nmap's `-p 20-25` | 12 min |
| 3 | Toolkit | Functions | A banner, a port validator and a port-list builder | 12 min |
| 4 | Fail Safe | `try` / `except` | Input and DNS helpers that never crash | 12 min |
| 5 | First Contact | The `socket` module | `check_port()`: open or closed, and a mini scan | 15 min |
| 6 | Silent Ports | Timeouts & speed | A `check_port()` that firewalls can't stall | 12 min |
| 7 | Full Scan | Putting it together | **`scanner.py`**: your complete port scanner | 15 min |
| 8 | Recon Upgrade (bonus) | Dicts, banner grabbing, threads | **`scanner_v2.py`**: threaded, names services, grabs banners | 20 min |

How each mission works:

- **Short steps.** Each new concept is explained right before you use it: what the line does, and why it matters in security.
- **Checked on every run.** Press **Run** (`Ctrl+Enter`). The course runs your code and checks it. If something's off, you get a nudge first, then a bigger hint if you want one. The answer is shown only if you ask for it.
- **Quick check.** Each mission ends with 2–3 questions and a note on where you'd see this in the field (for example, "this is what `nmap -sT` does under the hood").

## Rules of engagement (read this)

A port scanner sends real packets. Scanning is the first step of an attack (reconnaissance), so network owners, and the law, treat unauthorized scans as hostile.

**Only scan:**

- `127.0.0.1`: your own machine, including the course's built-in lab target
- Your own lab VMs, like Metasploitable on a **host-only** network
- `scanme.nmap.org`: the Nmap project allows it. Keep it gentle, a few scans a day.

**Never scan** your school, employer, ISP, router or neighbours, cloud servers or websites you don't own, or a random IP "just to test".

**Why it's illegal:** depending on where you live, scanning systems without permission can break computer-misuse laws (like the US Computer Fraud and Abuse Act or the UK Computer Misuse Act), especially as a first step toward access. It almost always breaks your ISP's or cloud provider's terms of service. The results are blocked accounts, abuse reports, and in serious cases criminal charges. Professionals never scan without **written permission** that defines the scope.

**The scope guard.** Inside the course, code you run can only connect to hosts on your scope list (**Scope** button, top right). Anything else is blocked before a single packet leaves your machine, and the terminal shows `[scope guard] BLOCKED`. Ranges broader than a `/16` are refused.

**Outside the course, the scope guard is you.** Your exported `scanner.py` is a normal Python script with no guard.

### Using your Metasploitable VM

1. Put the VM on a **host-only** network (in VirtualBox, the default is `192.168.56.0/24`). Metasploitable is deliberately vulnerable: never put it on the internet or a shared network.
2. Log in to the VM and run `ip a` to find its address, for example `192.168.56.101`.
3. In the course, click **Scope** → add `192.168.56.101` → **Add**.
4. Run your scanner against it and compare the result with `nmap -sT 192.168.56.101`.

## The built-in lab target

When the course starts, it opens a few practice ports on `127.0.0.1`, so you have something safe and realistic to scan from minute one:

| Port | Behaves like |
|---|---|
| 2121 | FTP server (sends a vsFTPd-style banner) |
| 2222 | SSH server (sends an OpenSSH-style banner) |
| 2525 | SMTP mail server (sends a Postfix-style banner) |
| 8080 | Web server (waits for you to speak first, like real HTTP) |
| 2223 | **Closed**: answers with a reset |
| 9999 | **Filtered**: silently drops your SYN, like a firewall |

If one of these ports is busy on your machine, the course picks another and shows it in the app.

The **Lab log** tab shows the defender's view: every connection your programs made to these services.

## Your files

Everything you write is saved in the `workspace/` folder:

| File | What it is |
|---|---|
| `workspace/mission1.py` … `mission8.py` | Your code for each mission |
| `workspace/scanner.py` | Your finished scanner, saved when you complete Mission 7 |
| `workspace/scanner_v2.py` | The bonus scanner, saved when you complete Mission 8 |
| `workspace/progress.json` | Your progress. Delete it (or the whole `workspace/` folder) to start over. |

Run your finished scanner outside the course (authorized targets only):

```bash
python3 workspace/scanner.py
```

## How the course app protects you

The app runs your code on your machine, so it is locked down:

- It listens on `127.0.0.1` only, so nothing on your network can reach it.
- It only opens with the secret link printed in your terminal. A new key is made each time you start it.
- It rejects requests from other websites and other hostnames, which blocks cross-site attacks and DNS rebinding.
- Code you run gets the scope guard. The course's own checks run in a separate process.

## Self-tests

```bash
python3 -m unittest discover -s tests -v
```

The tests run every reference answer through the real checker, make sure classic beginner mistakes are caught (like an off-by-one `range()`), and probe the lab target, the scope guard and the web app's security.

## Troubleshooting

- **"Locked" page in the browser:** open the full link from the terminal, including `?token=…`. Each restart makes a new link.
- **Port 7331 is busy:** the course automatically tries the next free port. Or pick one with `--port`.
- **A program seems stuck:** it is probably waiting on a silent port. Press **Stop** or `Ctrl+C` in the terminal panel. Mission 6 is all about this.
- **Python too old:** run `python3 --version`. You need 3.8 or newer: `sudo apt update && sudo apt install python3`.

## Project layout

```
course.py              start here: python3 course.py
academy/
  server.py            local web app (standard library http.server)
  missions.py          all course content: steps, hints, answers, quizzes
  checks.py            what each step checks
  checklib.py          checker toolkit: runs your code, test servers
  harness.py           runs a check in its own process
  runner.py            runs your program, streams the terminal
  lab.py               the built-in lab target on 127.0.0.1
  progress.py          saved progress and scope list
  guard/sitecustomize.py   the scope guard loaded into your programs
  static/              the browser UI (no external downloads)
tests/test_course.py   self-tests
```
