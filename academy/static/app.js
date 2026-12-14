/* PyScan Lab - main UI: missions, run & check, hints, quiz, scope, lab log. */
(function () {
  "use strict";

  const { CodeEditor, highlight, esc } = window.PyEditor;
  const { Terminal } = window.PyTerminal;
  const $ = (sel, el) => (el || document).querySelector(sel);

  const ICON = {
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    cross: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l8 3v6c0 5-3.5 8.5-8 9-4.5-.5-8-4-8-9V6z"/></svg>',
    target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.5v15l13-7.5z"/></svg>',
  };

  const S = {
    course: [], progress: null, lab: {}, app: {}, codes: {}, debrief: null,
    mission: 1,
    open: {},        // mission id -> open step index (-1 = none)
    results: {},     // "m:s" -> {passed, results, explain}
    checking: null,  // "m:s" while a check runs
    confirm: null,   // "m:s" while the show-answer confirmation is open
    answers: {},     // "m:s" -> revealed solution code
    picks: {},       // "m:q" -> wrong choices picked this session
    exported: {},    // mission id -> exported file path
    run: null,
    labSeq: 0,
    labUnseen: 0,
    saveTimer: null,
    modalClosable: true,
  };
  let editor, term;

  /* ================================================================ API */
  class Locked extends Error {}

  async function api(path, body) {
    const opts = { headers: { "X-PyScan": "1" }, credentials: "same-origin" };
    if (body !== undefined) {
      opts.method = "POST";
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    if (res.status === 401) { showLocked(); throw new Locked("locked"); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const pad = (n) => String(n).padStart(2, "0");
  const key = (m, s) => `${m}:${s}`;

  /* ================================================================ markdown */
  function inline(src) {
    return String(src == null ? "" : src).split(/(`[^`\n]+`)/g).map((part, i) => {
      if (i % 2) return `<code>${esc(part.slice(1, -1))}</code>`;
      return esc(part)
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*\w])\*([^*\s][^*\n]*?)\*(?!\w)/g, "$1<em>$2</em>");
    }).join("");
  }

  function blocks(text) {
    const out = [];
    for (const para of text.split(/\n{2,}/)) {
      const t = para.trim();
      if (!t) continue;
      const lines = t.split("\n");
      if (lines.every((l) => /^\s*- /.test(l))) {
        out.push("<ul>" + lines.map((l) => `<li>${inline(l.replace(/^\s*- /, ""))}</li>`).join("") + "</ul>");
      } else {
        out.push(`<p>${lines.map(inline).join("<br>")}</p>`);
      }
    }
    return out.join("");
  }

  function md(src) {
    const parts = String(src == null ? "" : src).split(/```(\w*)\n?([\s\S]*?)```/g);
    let html = "";
    for (let i = 0; i < parts.length; i += 3) {
      html += blocks(parts[i]);
      if (i + 2 < parts.length) {
        const lang = parts[i + 1], code = parts[i + 2].replace(/\n$/, "");
        html += lang === "text"
          ? `<pre class="md-pre text">${esc(code)}</pre>`
          : `<pre class="md-pre">${highlight(code)}</pre>`;
      }
    }
    return html;
  }

  const plain = (s) => String(s).replace(/`([^`]+)`/g, "$1").replace(/\*\*?([^*]+)\*\*?/g, "$1");

  /* ================================================================ errors */
  const TIPS = {
    SyntaxError: "Python couldn't read this line. Look for a missing colon `:`, quote or bracket, here or on the line just above.",
    IndentationError: "The indentation is off. Code under a line ending in `:` needs 4 more spaces, and lines in the same block must line up.",
    TabError: "Tabs and spaces are mixed. Use spaces only (Tab in this editor inserts 4 spaces).",
    NameError: "Python doesn't know {name}. Check spelling and capitals, and that it's defined or imported before this line.",
    UnboundLocalError: "A variable is used inside a function before it gets a value there.",
    TypeError: "A value has the wrong type for what you're doing. Classic: mixing text and numbers. Use `int()`, or an f-string.",
    ValueError: "Right type, bad value: like `int(\"abc\")`. Validate input, or catch it with `try` / `except ValueError`.",
    AttributeError: "That object has no such attribute or method. Check the spelling: `socket.socket`, `s.connect_ex`, `s.settimeout`.",
    ModuleNotFoundError: "Python can't find that module. Check the spelling in your `import` line.",
    ImportError: "The import failed. Check the spelling of what you're importing.",
    KeyError: "That key isn't in the dictionary. `.get(key, default)` is the safe lookup.",
    IndexError: "You asked for a list position that doesn't exist.",
    ZeroDivisionError: "Division by zero.",
    ConnectionRefusedError: "The port is closed: the target answered RST. `connect()` raises this; `connect_ex()` returns 111 instead.",
    TimeoutError: "No reply before the timeout: a filtered port, or a host that's down.",
    timeout: "No reply before the timeout: a filtered port, or a host that's down.",
    gaierror: "The hostname couldn't be resolved. Check the spelling, or your network and DNS.",
    PermissionError: "Permission denied. If you see `[scope guard]` above, that host isn't in your authorized scope.",
    OSError: "A network or system error. Read the message: *Bad file descriptor* means the socket was already closed.",
    KeyboardInterrupt: "You stopped the program. The line shown is where it was at that moment: handy for finding where it got stuck.",
    EOFError: "The program wanted input, but input was closed (Ctrl+D).",
    RecursionError: "A function keeps calling itself without end.",
  };

  function explainError(err, file) {
    const lines = err.split("\n").map((l) => l.replace(/\r$/, ""));
    let idx = -1, type = "", msg = "";
    for (let i = lines.length - 1; i >= 0; i--) {
      const m = /^([A-Za-z_][\w.]*(?:Error|Exception|Interrupt|timeout|gaierror|herror)):?\s?(.*)$/.exec(lines[i]);
      if (m) { idx = i; type = m[1]; msg = m[2]; break; }
    }
    if (idx < 0) return null;
    let line = null;
    for (let i = idx; i >= 0; i--) {
      const m = /File "([^"]+)", line (\d+)/.exec(lines[i]);
      if (m && m[1].replace(/\\/g, "/").split("/").pop() === file) { line = parseInt(m[2], 10); break; }
    }
    const short = type.split(".").pop();
    let tip = TIPS[type] || TIPS[short] || "Read the last line of the error: it says what went wrong.";
    if (short === "NameError") {
      const nm = /name '([^']+)'/.exec(msg);
      tip = tip.replace("{name}", nm ? "`" + nm[1] + "`" : "that name");
    }
    return { type, short, msg, line, tip };
  }

  /* ================================================================ state helpers */
  const mission = (id) => S.course.find((m) => m.id === (id || S.mission));
  const codeOf = (id) => S.codes[String(id)];

  function mstate(id) {
    const ms = S.progress.missions[String(id)] || {};
    return {
      done_steps: ms.done_steps || [], hints: ms.hints || {}, revealed: ms.revealed || [],
      quiz: ms.quiz || {}, complete: !!ms.complete,
    };
  }
  const doneSet = (id) => new Set(mstate(id).done_steps);
  function currentStep(id) {
    const m = mission(id), d = doneSet(id);
    for (let i = 0; i < m.steps.length; i++) if (!d.has(i)) return i;
    return m.steps.length;
  }
  const stepsDone = (id) => currentStep(id) >= mission(id).steps.length;
  const quizDone = (id) => mission(id).quiz.every((_, i) => (mstate(id).quiz[i] || {}).correct);
  const unlocked = (id) => id === 1 || mstate(id - 1).complete || id <= (S.progress.current || 1);

  /* ================================================================ rendering: top bar */
  function renderNav() {
    $("#missionNav").innerHTML = S.course.map((m, i) => {
      const st = mstate(m.id);
      const cls = ["mnav", m.id === S.mission ? "active" : "", st.complete ? "done" : "",
        unlocked(m.id) ? "" : "locked"].join(" ");
      return (i ? '<span class="mnav-sep"></span>' : "") +
        `<button class="${cls}" data-mission="${m.id}" title="Mission ${m.id}: ${esc(m.title)} (${esc(m.topic)})">` +
        `${pad(m.id)}${st.complete ? `<span class="mn-check">${ICON.check}</span>` : ""}` +
        `<span class="mn-t">${esc(m.title)}</span></button>`;
    }).join("");
    $("#scopeCount").textContent = S.progress.scope.length;
  }

  function renderStatus() {
    $("#sbPython").textContent = `Python ${S.app.python}`;
    $("#sbWorkspace").textContent = S.app.workspace;
    $("#sbScope").innerHTML = `<span class="ok">scope guard on</span> &middot; ${S.progress.scope.length} in scope`;
  }

  /* ================================================================ rendering: mission */
  function handshake(states) {
    const out = (t) => `<span class="pkt">${t} &rarr;</span>`;
    const back = (t, cls) => `<span class="pkt ${cls}">&larr; ${t}</span>`;
    const rows = {
      open: [out("SYN") + back("SYN/ACK", "ok") + out("ACK"), "0"],
      closed: [out("SYN") + back("RST", "bad"), "111"],
      filtered: [out("SYN") + '<span class="pkt quiet">&middot;&middot;&middot; silence</span>', "11 <small>timeout</small>"],
    };
    return '<div class="hs"><div class="hs-title"><span>TCP CONNECT SCAN</span><span>connect_ex()</span></div>' +
      states.map((s) => `<div class="hs-row"><span class="hs-state st-${s}">${s.toUpperCase()}</span>` +
        `<span class="hs-flow">${rows[s][0]}</span><span class="hs-res">${rows[s][1]}</span></div>`).join("") +
      '<div class="hs-foot">&rarr; you send &nbsp; &larr; the target answers</div></div>';
  }

  function labCard() {
    const L = S.lab;
    const open = ["ftp", "ssh", "smtp", "http"].filter((n) => L[n]);
    return `<div class="lab-card"><div class="lab-card-title"><span>LAB TARGET &middot; 127.0.0.1</span><span>safe to scan</span></div><div class="ports">` +
      open.map((n) => `<span class="port open"><b>${L[n]}</b>${n}</span>`).join("") +
      (L.closed ? `<span class="port closed"><b>${L.closed}</b>closed</span>` : "") +
      (L.filtered ? `<span class="port filtered"><b>${L.filtered}</b>filtered</span>` : "") +
      (L.app ? `<span class="port"><b>${L.app}</b>this course app</span>` : "") + "</div></div>";
  }

  function annoHTML(st) {
    if (!st.code || !st.code.length) return "";
    const text = st.code_lang === "text";
    const width = Math.max(...st.code.map((r) => r[0].length), 8);
    return `<div class="anno" style="--cw:${width}">` + st.code.map(([c, n]) =>
      `<div class="anno-row${c ? "" : " blank"}"><div class="anno-code">${(text ? esc(c) : highlight(c)) || " "}</div>` +
      `<div class="anno-note">${n ? inline(n) : ""}</div></div>`).join("") + "</div>";
  }

  function explainHTML(ex) {
    return `<div class="explain"><div class="explain-title">WHAT WENT WRONG</div>` +
      `<div class="err">${esc(ex.type)}${ex.line ? ` on line ${ex.line}` : ""}${ex.msg ? ": " + esc(ex.msg) : ""}</div>` +
      `<div class="md">${inline(ex.tip)}</div></div>`;
  }

  function resultsHTML(m, i) {
    const k = key(m.id, i);
    if (S.checking === k) {
      return `<div class="checking" id="results-${i}"><span class="spinner"></span>Checking your code: running it with test input and real sockets...</div>`;
    }
    const r = S.results[k];
    if (!r) return "";
    const fails = r.results.filter((x) => x.status === "fail").length;
    let h = `<div class="results ${r.passed ? "pass" : "fail"}" id="results-${i}"><div class="results-head">` +
      (r.passed ? `${ICON.check}Step complete` : `${ICON.cross}Not yet: ${fails} thing${fails === 1 ? "" : "s"} to fix`) +
      "</div><ul>";
    for (const x of r.results) {
      const icon = x.status === "pass" ? "&#10003;" : x.status === "warn" ? "!" : "&#10007;";
      h += `<li class="r ${x.status}"><span class="ri">${icon}</span><div><div class="rl">${inline(x.label)}</div>` +
        (x.detail && x.status !== "pass" ? `<div class="rd md">${md(x.detail)}</div>` : "") +
        (x.hint && x.status !== "pass" ? `<div class="rh">${inline(x.hint)}</div>` : "") + "</div></li>";
    }
    h += "</ul>";
    if (r.explain && !r.passed) h += `<div class="results-foot">${explainHTML(r.explain)}</div>`;
    if (r.passed) {
      const last = i === m.steps.length - 1;
      h += `<div class="results-foot">` + (last
        ? '<button class="btn primary sm" data-action="goto-quiz">Quick check &rarr;</button>'
        : `<button class="btn primary sm" data-action="goto-step" data-step="${i + 1}">Next step &rarr;</button>`) + "</div>";
    }
    return h + "</div>";
  }

  function hintsHTML(m, st, i, status) {
    const ms = mstate(m.id);
    const tier = ms.hints[i] || 0;
    const revealed = ms.revealed.includes(i);
    const k = key(m.id, i);
    let h = "";
    if (tier >= 1) h += `<div class="hint t1"><div class="hint-label">NUDGE</div><div class="hint-body md">${md(st.hints[0])}</div></div>`;
    if (tier >= 2) h += `<div class="hint t2"><div class="hint-label">BIGGER HINT</div><div class="hint-body md">${md(st.hints[1])}</div></div>`;
    if (revealed) {
      h += S.answers[k]
        ? `<div class="hint t3"><div class="hint-label">ANSWER</div><pre class="md-pre answer">${highlight(S.answers[k])}</pre>` +
          `<div class="hint-actions"><button class="btn sm" data-action="load-answer" data-step="${i}">Load into editor</button>` +
          `<button class="btn ghost sm" data-action="copy-answer" data-step="${i}">Copy</button>` +
          `<span class="save-state">Loading replaces your code. Ctrl+Z undoes it.</span></div></div>`
        : `<div class="checking"><span class="spinner"></span>Loading the answer...</div>`;
    }
    if (S.confirm === k) {
      h += `<div class="confirm">You're close, and this is where the learning happens. Try once more first? ` +
        `If you still want it, the full answer is one click away.<div class="row">` +
        `<button class="btn sm" data-action="reveal" data-step="${i}">Show the answer</button>` +
        `<button class="btn ghost sm" data-action="reveal-cancel">Keep trying</button></div></div>`;
    } else if (status !== "done" || tier || revealed) {
      let a = "";
      if (tier === 0) a = `<button class="link-btn" data-action="hint" data-step="${i}" data-tier="1">Stuck? Get a nudge</button>`;
      else if (tier === 1) a = `<button class="link-btn" data-action="hint" data-step="${i}" data-tier="2">Show a bigger hint</button>`;
      else if (!revealed) a = `<button class="link-btn" data-action="reveal-ask" data-step="${i}">Show the answer</button>`;
      if (a) h += `<div class="hint-actions">${a}</div>`;
    }
    return h ? `<div class="hints">${h}</div>` : "";
  }

  function stepHTML(m, st, i, done, cur, open) {
    const status = done.has(i) ? "done" : i === cur ? "current" : "locked";
    const isOpen = i === open && status !== "locked";
    const tag = status === "done" ? "Done" : status === "current" ? "In progress" : "Locked";
    let h = `<section class="step ${status}" id="step-${i}">` +
      `<button class="step-head" data-action="toggle-step" data-step="${i}"${status === "locked" ? " disabled" : ""}>` +
      `<span class="step-ix">${status === "done" ? ICON.check : i + 1}</span>` +
      `<span class="step-title">${esc(st.title)}</span><span class="step-tag">${tag}</span></button>`;
    if (isOpen) {
      h += '<div class="step-body">' +
        `<div class="concept md">${md(st.concept)}</div>` + annoHTML(st) +
        `<div class="why">${ICON.shield}<div>${inline(st.why)}</div></div>` +
        `<div class="task"><div class="task-label">YOUR TASK</div><div class="md">${md(st.task)}</div>` +
        `<div class="task-actions"><button class="btn primary sm" data-action="run">${ICON.play}Run &amp; check</button>` +
        `<span class="save-state">or press Ctrl+Enter in the editor</span></div></div>` +
        resultsHTML(m, i) + hintsHTML(m, st, i, status) + "</div>";
    }
    return h + "</section>";
  }

  function quizHTML(m) {
    const ready = stepsDone(m.id);
    const ms = mstate(m.id);
    let h = `<section class="section${ready ? "" : " locked"}" id="quiz"><div class="sec-title"><span>QUICK CHECK</span>` +
      `<span>${m.quiz.length} questions</span></div>`;
    if (!ready) return h + '<div class="q"><div class="q-text md">Unlocks when every step passes.</div></div></section>';
    m.quiz.forEach((q, qi) => {
      const qs = ms.quiz[qi] || {};
      const picks = S.picks[key(m.id, qi)] || [];
      h += `<div class="q"><div class="q-text"><span class="q-num">Q${qi + 1}</span>${inline(q.q)}</div><div class="opts">`;
      q.options.forEach((o, oi) => {
        const right = qs.correct && oi === q.answer;
        const wrong = picks.includes(oi) && !right;
        h += `<button class="opt${right ? " right" : ""}${wrong ? " wrong" : ""}" data-action="quiz" data-q="${qi}" ` +
          `data-c="${oi}"${qs.correct || wrong ? " disabled" : ""}>${inline(o)}</button>`;
      });
      h += "</div>";
      if (qs.correct) h += `<div class="q-explain ok">${inline(q.explain)}</div>`;
      else if (picks.length) h += '<div class="q-explain no">Not quite. Try another answer.</div>';
      h += "</div>";
    });
    return h + "</section>";
  }

  function finishHTML(m) {
    if (!stepsDone(m.id) || !quizDone(m.id)) return "";
    const ms = mstate(m.id);
    let h = `<section class="section" id="finish"><div class="field"><div class="field-label">IN THE FIELD</div>` +
      `<div class="md">${md(m.field)}</div></div>`;
    if (!ms.complete) {
      return h + `<div class="complete"><button class="btn primary" data-action="complete">Complete mission ${pad(m.id)} &rarr;</button></div></section>`;
    }
    const hinted = Object.values(ms.hints).filter((t) => t > 0).length;
    const firstTry = m.quiz.filter((_, i) => (ms.quiz[i] || {}).tries === 1).length;
    h += `<div class="done-card" style="margin-top:14px"><h3>Mission ${pad(m.id)} complete</h3><p>${inline(m.deliverable)}</p>` +
      `<div class="stats"><div class="stat"><b>${m.steps.length}/${m.steps.length}</b><span>steps</span></div>` +
      `<div class="stat"><b>${hinted}</b><span>steps with hints</span></div>` +
      `<div class="stat"><b>${ms.revealed.length}</b><span>answers shown</span></div>` +
      `<div class="stat"><b>${firstTry}/${m.quiz.length}</b><span>quiz first try</span></div></div>`;
    if (m.id === 7) h += `<p>Saved as <code>${esc(S.app.workspace)}/scanner.py</code>. Run it from a real Kali terminal: <code>python3 workspace/scanner.py</code></p>`;
    if (m.id === 8) h += `<p>Saved as <code>${esc(S.app.workspace)}/scanner_v2.py</code>.</p>`;
    const next = mission(m.id + 1);
    if (next) {
      h += `<div class="complete"><button class="btn primary" data-action="goto-mission" data-mission="${next.id}">` +
        `Start mission ${pad(next.id)}: ${esc(next.title)} &rarr;</button></div>`;
    }
    h += "</div>";
    if (m.id === S.course.length && S.debrief) {
      const d = S.debrief;
      h += `<div class="done-card debrief" style="margin-top:12px"><h3>${esc(d.title)}</h3><p>${inline(d.summary)}</p>` +
        `<p><b>Your tools:</b> ${d.files.map((f) => `<code>${esc(f)}</code>`).join(" and ")}</p>` +
        `<p><b>Where to go next:</b></p><ul>${d.next.map((n) => `<li>${inline(n)}</li>`).join("")}</ul>` +
        `<p>Stay in scope. Get written permission. Every time.</p></div>`;
    }
    return h + "</section>";
  }

  function renderMission(keepScroll) {
    const pane = $("#missionPane");
    const scroll = pane.scrollTop;
    const m = mission();
    const done = doneSet(m.id);
    const cur = currentStep(m.id);
    if (S.open[m.id] === undefined) S.open[m.id] = cur < m.steps.length ? cur : -1;
    const open = S.open[m.id];
    let h = '<div class="mp-inner">' +
      `<div class="m-kicker"><span>MISSION ${pad(m.id)} / ${pad(S.course.length)}</span><span class="time">~${m.minutes} min</span></div>` +
      `<h1 class="m-title">${esc(m.title)}</h1><div class="m-topic">${esc(m.topic)}</div>` +
      `<div class="m-brief md">${md(m.briefing)}</div>` +
      `<div class="m-deliver">${ICON.target}<div><b>You'll build:</b> ${inline(m.deliverable)}</div></div>`;
    if (m.diagram) h += handshake(m.diagram);
    if (m.lab) h += labCard();
    h += '<div class="m-progress">' + m.steps.map((_, i) => `<span class="${done.has(i) ? "on" : ""}"></span>`).join("") +
      `<span class="${quizDone(m.id) ? "on" : ""}"></span></div>`;
    h += '<div class="steps">' + m.steps.map((st, i) => stepHTML(m, st, i, done, cur, open)).join("") + "</div>";
    h += quizHTML(m) + finishHTML(m) + "</div>";
    pane.innerHTML = h;
    if (keepScroll) pane.scrollTop = scroll;
    const ms = mstate(m.id);
    for (const i of ms.revealed) if (!S.answers[key(m.id, i)]) loadAnswer(m.id, i, false);
  }

  function scrollToEl(sel, block) {
    const el = $(sel);
    if (el) el.scrollIntoView({ behavior: "smooth", block: block || "nearest" });
  }

  /* ================================================================ actions: mission pane */
  async function onPaneClick(e) {
    const b = e.target.closest("[data-action]");
    if (!b || b.disabled) return;
    const m = S.mission;
    const i = b.dataset.step !== undefined ? parseInt(b.dataset.step, 10) : null;
    switch (b.dataset.action) {
      case "toggle-step":
        S.open[m] = S.open[m] === i ? -1 : i;
        renderMission(true);
        break;
      case "run":
        run();
        break;
      case "goto-step":
        S.open[m] = i;
        renderMission(true);
        scrollToEl(`#step-${i}`, "start");
        break;
      case "goto-quiz":
        S.open[m] = -1;
        renderMission(true);
        scrollToEl("#quiz", "start");
        break;
      case "hint":
        await setHint(m, i, parseInt(b.dataset.tier, 10));
        break;
      case "reveal-ask":
        S.confirm = key(m, i);
        renderMission(true);
        break;
      case "reveal-cancel":
        S.confirm = null;
        renderMission(true);
        editor.focus();
        break;
      case "reveal":
        S.confirm = null;
        await loadAnswer(m, i, true);
        break;
      case "load-answer":
        editor.replaceAll(S.answers[key(m, i)]);
        toast("Answer loaded into the editor. Ctrl+Z undoes it.");
        break;
      case "copy-answer":
        try { await navigator.clipboard.writeText(S.answers[key(m, i)]); toast("Copied."); }
        catch (err) { toast("Copy failed: select the code and press Ctrl+C.", "warn"); }
        break;
      case "quiz":
        await answerQuiz(m, parseInt(b.dataset.q, 10), parseInt(b.dataset.c, 10));
        break;
      case "complete":
        await completeMission(m);
        break;
      case "goto-mission":
        await gotoMission(parseInt(b.dataset.mission, 10), true);
        break;
    }
  }

  async function setHint(m, step, tier) {
    const r = await api("/api/progress", { action: "hint", mission: m, step, tier });
    S.progress = r.progress;
    renderMission(true);
  }

  async function loadAnswer(m, step, rerender) {
    const k = key(m, step);
    if (S.answers[k] === null) return; // already loading
    S.answers[k] = null;
    try {
      const r = await api(`/api/solution?mission=${m}&step=${step}`);
      S.answers[k] = r.code;
      S.progress = r.progress;
    } catch (e) {
      delete S.answers[k];
      return;
    }
    if (S.mission === m) {
      renderMission(true);
      if (rerender) scrollToEl(`#step-${step} .hint.t3`, "nearest");
    }
  }

  async function answerQuiz(m, qi, choice) {
    const q = mission(m).quiz[qi];
    if (choice !== q.answer) {
      const k = key(m, qi);
      S.picks[k] = (S.picks[k] || []).concat(choice);
    }
    const r = await api("/api/progress", { action: "quiz", mission: m, question: qi, choice });
    S.progress = r.progress;
    renderMission(true);
    if (quizDone(m)) scrollToEl("#finish", "nearest");
  }

  async function completeMission(m) {
    await flushSave();
    let r;
    try { r = await api("/api/complete", { mission: m }); }
    catch (e) { if (!(e instanceof Locked)) toast(e.message, "warn"); return; }
    S.progress = r.progress;
    if (r.exported) toast(`Exported ${r.exported.split("/").pop()} to your workspace.`);
    const st = await api("/api/state");
    S.codes = Object.assign({}, st.codes, { [String(S.mission)]: codeOf(S.mission) });
    renderNav();
    renderMission(true);
    scrollToEl("#finish", "start");
  }

  async function gotoMission(id, force) {
    if (!mission(id) || id === S.mission) return;
    if (!force && !unlocked(id)) {
      const ok = await confirmModal(`Skip ahead to Mission ${id}?`,
        `Each mission builds on the one before it. You can jump ahead, but Mission ${id - 1} isn't complete yet.`,
        "Jump ahead");
      if (!ok) return;
    }
    await flushSave();
    if (S.run && !S.run.done) api("/api/signal", { run: S.run.id, kind: "kill" }).catch(() => {});
    S.mission = id;
    S.confirm = null;
    editor.setValue(codeOf(id));
    $("#fileName").textContent = `mission${id}.py`;
    $("#missionPane").scrollTop = 0;
    renderNav();
    renderMission();
    api("/api/progress", { action: "current", mission: id }).then((r) => { S.progress = r.progress; renderNav(); }).catch(() => {});
  }

  /* ================================================================ running code */
  function promptHTML(file) {
    return `<span class="t-prompt-user">${esc(S.app.user)}@${esc(S.app.host)}</span>:` +
      `<span class="t-prompt-path">~/workspace</span>$ python3 ${esc(file)}`;
  }

  function setRunning(on, file) {
    $("#stopBtn").disabled = !on;
    $("#runState").innerHTML = on ? `<span class="live"></span>running ${esc(file || "")}` : "";
    const rb = $("#runBtn");
    rb.classList.toggle("running", on);
    rb.querySelector("span").textContent = on ? "Restart" : "Run";
  }

  async function run() {
    const m = S.mission;
    if (S.run && !S.run.done) {
      S.run.superseded = true;
      api("/api/signal", { run: S.run.id, kind: "kill" }).catch(() => {});
    }
    switchTab("terminal");
    const code = editor.value;
    S.codes[String(m)] = code;
    clearTimeout(S.saveTimer);
    editor.clearError();
    const step = stepsDone(m) ? null : currentStep(m);
    if (step !== null) {
      delete S.results[key(m, step)];
      S.open[m] = step;
    }
    let r;
    try { r = await api("/api/run", { mission: m, code }); }
    catch (e) { if (!(e instanceof Locked)) term.line(`[could not start python3: ${e.message}]`, "t-err"); return; }
    setSave("saved");
    const runInfo = { id: r.run, file: r.file, since: 0, done: false, mission: m, step, code, err: "" };
    S.run = runInfo;
    term.startRun(promptHTML(r.file));
    setRunning(true, r.file);
    renderMission(true);
    while (!runInfo.done) {
      let p;
      try { p = await api(`/api/poll?run=${runInfo.id}&since=${runInfo.since}`); }
      catch (e) {
        if (e instanceof Locked) return;
        await sleep(500);
        continue;
      }
      if (runInfo.superseded) return;
      for (const [stream, text] of p.events) {
        term.write(text, stream);
        if (stream === "err") runInfo.err = (runInfo.err + text).slice(-40000);
      }
      runInfo.since = p.next;
      if (p.done) { runInfo.done = true; runInfo.exit = p.exit; }
    }
    if (runInfo.superseded) return;
    await finishRun(runInfo);
  }

  async function finishRun(r) {
    const x = r.exit || {};
    const dur = typeof x.duration === "number" ? x.duration.toFixed(2) + "s" : "";
    const label = x.stopped ? "stopped by you" : `exit code ${x.code}`;
    term.endRun(`[${label} · ${dur}]`, x.code === 0 ? "t-sys" : "t-sys");
    setRunning(false);
    const ex = explainError(r.err, r.file);
    if (ex) {
      if (ex.line && S.mission === r.mission) editor.markError(ex.line);
      term.line(`Tip · ${ex.short}${ex.line ? ` on line ${ex.line}` : ""}: ${plain(ex.tip)}`, "t-tip");
    }
    if (r.step !== null) await check(r, ex);
  }

  async function check(r, ex) {
    const k = key(r.mission, r.step);
    S.checking = k;
    if (S.mission === r.mission) {
      renderMission(true);
      scrollToEl(`#results-${r.step}`, "nearest");
    }
    let res;
    try {
      res = await api("/api/check", { mission: r.mission, step: r.step, code: r.code, run: r.id });
    } catch (e) {
      if (e instanceof Locked) return;
      res = { passed: false, results: [{ status: "fail", label: "The checker couldn't run", detail: e.message }], progress: S.progress };
    }
    if (S.checking === k) S.checking = null;
    S.progress = res.progress;
    S.results[k] = { passed: res.passed, results: res.results, explain: ex };
    renderNav();
    if (S.mission === r.mission) {
      renderMission(true);
      scrollToEl(`#results-${r.step}`, "nearest");
    }
    if (res.passed) toast(`Step ${r.step + 1} complete: ${mission(r.mission).steps[r.step].title}`);
  }

  async function stop() {
    if (S.run && !S.run.done) await api("/api/signal", { run: S.run.id, kind: "int" }).catch(() => {});
  }

  /* ================================================================ saving */
  function setSave(state) {
    const el = $("#saveState");
    el.className = "save-state" + (state === "dirty" ? " dirty" : "");
    el.textContent = state === "dirty" ? "unsaved" : state === "error" ? "save failed" : "saved";
  }

  function onEdit(value) {
    S.codes[String(S.mission)] = value;
    setSave("dirty");
    clearTimeout(S.saveTimer);
    S.saveTimer = setTimeout(flushSave, 700);
  }

  async function flushSave() {
    clearTimeout(S.saveTimer);
    S.saveTimer = null;
    const m = S.mission;
    try {
      await api("/api/save", { mission: m, code: codeOf(m) });
      if (m === S.mission) setSave("saved");
    } catch (e) {
      if (!(e instanceof Locked)) setSave("error");
    }
  }

  async function resetCode() {
    const ok = await confirmModal(`Reset mission${S.mission}.py?`,
      "This replaces your code with the mission's starter file. You can undo it in the editor with Ctrl+Z.", "Reset file");
    if (!ok) return;
    const r = await api("/api/reset", { mission: S.mission });
    editor.replaceAll(r.code);
  }

  /* ================================================================ lab log */
  function switchTab(name) {
    document.querySelectorAll(".term-pane .tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
    $("#terminal").hidden = name !== "terminal";
    $("#lablog").hidden = name !== "lablog";
    if (name === "lablog") { S.labUnseen = 0; $("#labBadge").hidden = true; }
  }

  function renderLabHead() {
    const el = $("#lablog");
    el.innerHTML = '<div class="lablog-head"><b>Defender\'s view.</b> Every connection your programs made to the lab target\'s open ports. ' +
      "A connect scan completes the handshake, so services can log it. Closed and filtered probes never reach a " +
      "service; on a real network, a firewall or IDS would log those.</div>" +
      '<div class="lablog-empty" id="labEmpty">No connections yet. Scan 127.0.0.1 and watch this tab.</div><div id="labRows"></div>';
  }

  async function pollLab() {
    try {
      const r = await api(`/api/lab?since=${S.labSeq}`);
      if (r.events.length) {
        $("#labEmpty").hidden = true;
        const rows = $("#labRows");
        for (const ev of r.events) {
          const div = document.createElement("div");
          div.className = "lablog-row";
          div.innerHTML = `<span>${esc(ev.time)}</span><span class="svc">${esc(ev.service)}:${ev.port}</span>` +
            `<span class="peer">from ${esc(ev.peer)}</span><span class="note">${esc(ev.note)}</span>`;
          rows.appendChild(div);
        }
        while (rows.childElementCount > 400) rows.removeChild(rows.firstChild);
        if ($("#lablog").hidden) {
          S.labUnseen += r.events.length;
          const b = $("#labBadge");
          b.textContent = S.labUnseen > 99 ? "99+" : S.labUnseen;
          b.hidden = false;
        } else {
          $("#lablog").scrollTop = $("#lablog").scrollHeight;
        }
      }
      S.labSeq = r.last;
    } catch (e) {
      if (e instanceof Locked) return;
    }
    setTimeout(pollLab, 2000);
  }

  /* ================================================================ modals */
  function openModal(html, closable) {
    const root = $("#modalRoot");
    root.innerHTML = `<div class="modal" role="dialog" aria-modal="true">${html}</div>`;
    root.hidden = false;
    S.modalClosable = closable !== false;
    return root.firstElementChild;
  }

  function closeModal() {
    if (!S.modalClosable) return;
    $("#modalRoot").hidden = true;
    $("#modalRoot").innerHTML = "";
    if (S.onModalClose) { const f = S.onModalClose; S.onModalClose = null; f(); }
  }

  function confirmModal(title, text, okLabel) {
    return new Promise((resolve) => {
      const el = openModal(`<div class="modal-head"><h2>${esc(title)}</h2></div><div class="modal-body"><p>${inline(text)}</p></div>` +
        `<div class="modal-foot"><span></span><div class="row" style="display:flex;gap:8px">` +
        `<button class="btn ghost" data-x="no">Cancel</button><button class="btn primary" data-x="yes">${esc(okLabel)}</button></div></div>`);
      S.onModalClose = () => resolve(false);
      el.addEventListener("click", (e) => {
        const b = e.target.closest("[data-x]");
        if (!b) return;
        S.onModalClose = null;
        closeModal();
        resolve(b.dataset.x === "yes");
      });
    });
  }

  function showRules(first) {
    const el = openModal(
      '<div class="modal-head"><div class="modal-kicker">BEFORE YOU START</div><h2>Rules of engagement</h2></div>' +
      '<div class="modal-body">' +
      "<p>You're about to build a real port scanner that sends real packets. Scanning is the first step of an attack " +
      "(reconnaissance), so network owners, and the law, treat unauthorized scans as hostile.</p>" +
      '<div class="roe"><div class="roe-box yes"><h4>ALLOWED</h4><ul>' +
      "<li><code>127.0.0.1</code>: your machine, plus the built-in lab target</li>" +
      "<li>Your own lab VMs, like Metasploitable on a host-only network</li>" +
      "<li><code>scanme.nmap.org</code>: the Nmap project allows it. Keep it gentle: a few scans a day</li></ul></div>" +
      '<div class="roe-box no"><h4>NEVER</h4><ul><li>Your school, employer, ISP, router or neighbours</li>' +
      "<li>Cloud servers or websites you don't own</li><li>A random IP \"just to test\"</li></ul></div></div>" +
      "<p><strong>Why it's illegal:</strong> depending on where you live, scanning systems without permission can break " +
      "computer-misuse laws (like the US Computer Fraud and Abuse Act or the UK Computer Misuse Act), especially as a " +
      "first step toward access. It almost always breaks your ISP's or cloud provider's terms. That means blocked " +
      "accounts, abuse reports, and in serious cases criminal charges. Professionals never scan without " +
      "<strong>written permission</strong> that defines the scope.</p>" +
      "<p><strong>Scope guard:</strong> in this course, code you run can only connect to hosts in your scope " +
      "(<strong>Scope</strong> button, top right). Add your lab VM there. Keep Metasploitable on a host-only network: it's " +
      "deliberately vulnerable and must never face the internet. Outside this app, the scope guard is you.</p>" +
      '<div class="howto"><div><b>Left: mission</b>Short steps. Each one explains a concept just before you use it.</div>' +
      "<div><b>Right: editor + terminal</b>Run with Ctrl+Enter. Real python3, real sockets.</div>" +
      "<div><b>Checked every run</b>Stuck? A nudge, then a bigger hint. The answer only if you ask.</div></div>" +
      "</div>" +
      '<div class="modal-foot">' +
      (first
        ? '<label class="agree"><input type="checkbox" id="agree"> I will only scan systems I own or have written permission to test.</label>' +
          '<button class="btn primary" id="startBtn" disabled>Start Mission 01</button>'
        : '<span></span><button class="btn primary" id="startBtn">Got it</button>') +
      "</div>", !first);
    const start = $("#startBtn", el);
    if (first) {
      $("#agree", el).addEventListener("change", (e) => { start.disabled = !e.target.checked; });
      start.addEventListener("click", async () => {
        const r = await api("/api/progress", { action: "accept_rules" });
        S.progress = r.progress;
        S.modalClosable = true;
        closeModal();
        editor.focus();
      });
    } else {
      start.addEventListener("click", closeModal);
    }
  }

  function showScope() {
    const render = (error) => {
      const el = openModal(
        '<div class="modal-head"><div class="modal-kicker">AUTHORIZED SCOPE</div><h2>What you may scan</h2></div>' +
        '<div class="modal-body"><p>Code you run in the course can only connect to these hosts. Anything else is blocked ' +
        "before a single packet leaves your machine, and the terminal shows <code>[scope guard] BLOCKED</code>.</p>" +
        '<ul class="scope-list">' + S.progress.scope.map((s) =>
          `<li><span>${esc(s)}</span>` + (s === "127.0.0.0/8"
            ? '<span class="why-locked">required by the course</span>'
            : `<button class="btn ghost sm danger" data-remove="${esc(s)}">Remove</button>`) + "</li>").join("") + "</ul>" +
        '<div class="scope-add"><input class="input" id="scopeInput" placeholder="e.g. 192.168.56.101 or 192.168.56.0/24" ' +
        'autocomplete="off" spellcheck="false"><button class="btn primary" id="scopeAdd">Add</button></div>' +
        `<div class="form-error" id="scopeErr">${error ? esc(error) : ""}</div>` +
        "<p><strong>Only add hosts you own or have written permission to test.</strong> Find your Metasploitable IP by " +
        "logging in to it and running <code>ip a</code> (VirtualBox host-only networks are usually <code>192.168.56.0/24</code>).</p>" +
        "</div><div class=\"modal-foot\"><span></span><button class=\"btn\" id=\"scopeDone\">Done</button></div>");
      const input = $("#scopeInput", el);
      const add = async () => {
        if (!input.value.trim()) return;
        try {
          const r = await api("/api/scope", { add: input.value });
          S.progress.scope = r.scope;
          render();
          renderNav();
          renderStatus();
          toast("Scope updated. It applies to your next run.");
        } catch (e) {
          if (!(e instanceof Locked)) $("#scopeErr").textContent = e.message;
        }
      };
      $("#scopeAdd", el).addEventListener("click", add);
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
      $("#scopeDone", el).addEventListener("click", closeModal);
      el.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", async () => {
        try {
          const r = await api("/api/scope", { remove: b.dataset.remove });
          S.progress.scope = r.scope;
          render();
          renderNav();
          renderStatus();
        } catch (e) {
          if (!(e instanceof Locked)) $("#scopeErr").textContent = e.message;
        }
      }));
      input.focus();
    };
    render();
  }

  function showLab() {
    const L = S.lab;
    const row = (port, what, how) => port ? `<tr><td>${port}</td><td>${what}</td><td>${how}</td></tr>` : "";
    const el = openModal(
      '<div class="modal-head"><div class="modal-kicker">PRACTICE TARGET</div><h2>Lab target on 127.0.0.1</h2></div>' +
      '<div class="modal-body"><p>The course runs these services on your own machine, so you always have something ' +
      "safe and interesting to scan. They only listen on 127.0.0.1: nothing is exposed to your network.</p>" +
      '<table class="lab-table">' +
      row(L.ftp, "FTP", "open; sends a vsFTPd-style banner") +
      row(L.ssh, "SSH", "open; sends an OpenSSH-style banner") +
      row(L.smtp, "SMTP", "open; sends a Postfix-style banner") +
      row(L.http, "HTTP", "open; silent until you send a request") +
      row(L.closed, "closed", "nothing listening: the kernel answers RST") +
      row(L.filtered, "filtered", "drops your SYN silently, like a firewall") +
      row(L.app, "this app", "the course itself: you'll find it in your scans too") +
      "</table><p>Open the <strong>Lab log</strong> tab under the editor to see your scans from the defender's side.</p></div>" +
      '<div class="modal-foot"><span></span><button class="btn" id="labDone">Close</button></div>');
    $("#labDone", el).addEventListener("click", closeModal);
  }

  function showLocked() {
    if (S.locked) return;
    S.locked = true;
    S.modalClosable = true;
    openModal('<div class="modal-head"><div class="modal-kicker">SESSION ENDED</div><h2>This tab is locked</h2></div>' +
      '<div class="modal-body"><p>The course was restarted, or this tab doesn\'t have the key. Open the link printed in the ' +
      "terminal where you ran <code>python3 course.py</code>. Your progress and code are saved.</p></div>", false);
  }

  function toast(msg, kind) {
    const el = document.createElement("div");
    el.className = "toast" + (kind ? " " + kind : "");
    el.innerHTML = inline(msg);
    $("#toasts").appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  /* ================================================================ layout */
  function initResizers() {
    const root = document.documentElement;
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem("pyscan-layout") || "{}"); } catch (e) { saved = {}; }
    if (saved.left) root.style.setProperty("--left", saved.left + "px");
    if (saved.term) root.style.setProperty("--term-h", saved.term + "px");
    const drag = (handle, onMove) => {
      handle.addEventListener("mousedown", (e) => {
        e.preventDefault();
        handle.classList.add("dragging");
        const move = (ev) => onMove(ev);
        const up = () => {
          handle.classList.remove("dragging");
          document.removeEventListener("mousemove", move);
          document.removeEventListener("mouseup", up);
          try { localStorage.setItem("pyscan-layout", JSON.stringify(saved)); } catch (err) { /* ignore */ }
        };
        document.addEventListener("mousemove", move);
        document.addEventListener("mouseup", up);
      });
    };
    drag($("#splitV"), (e) => {
      const w = Math.round(Math.min(Math.max(e.clientX, 320), window.innerWidth * 0.62));
      root.style.setProperty("--left", w + "px");
      saved.left = w;
    });
    drag($("#splitH"), (e) => {
      const box = $(".work").getBoundingClientRect();
      const h = Math.round(Math.min(Math.max(box.bottom - e.clientY, 90), box.height - 120));
      root.style.setProperty("--term-h", h + "px");
      saved.term = h;
    });
  }

  /* ================================================================ boot */
  async function init() {
    editor = new CodeEditor($("#editor"), { onChange: onEdit, onRun: run, onSave: flushSave });
    term = new Terminal($("#terminal"), {
      onLine: (line) => { if (S.run && !S.run.done) api("/api/stdin", { run: S.run.id, data: line + "\n" }).catch(() => {}); },
      onInterrupt: stop,
      onEOF: () => { if (S.run && !S.run.done) api("/api/stdin", { run: S.run.id, eof: true }).catch(() => {}); },
    });
    let st;
    try { st = await api("/api/state"); } catch (e) { return; }
    Object.assign(S, { course: st.course, progress: st.progress, lab: st.lab, app: st.app, codes: st.codes, debrief: st.debrief });
    S.mission = Math.min(Math.max(st.progress.current || 1, 1), S.course.length);
    editor.setValue(codeOf(S.mission));
    $("#fileName").textContent = `mission${S.mission}.py`;
    setSave("saved");
    renderNav();
    renderMission();
    renderStatus();
    renderLabHead();
    term.line(`PyScan Lab · Python ${S.app.python} · real sockets · scope guard on`, "t-sys");
    term.line("Press Run (Ctrl+Enter) to execute your file with python3. When your program asks for input, type here.", "t-sys");

    $("#missionPane").addEventListener("click", onPaneClick);
    $("#missionNav").addEventListener("click", (e) => {
      const b = e.target.closest("[data-mission]");
      if (b) gotoMission(parseInt(b.dataset.mission, 10));
    });
    $("#runBtn").addEventListener("click", run);
    $("#stopBtn").addEventListener("click", stop);
    $("#clearBtn").addEventListener("click", () => term.clear());
    $("#resetBtn").addEventListener("click", resetCode);
    $("#rulesBtn").addEventListener("click", () => showRules(false));
    $("#scopeBtn").addEventListener("click", showScope);
    $("#labBtn").addEventListener("click", showLab);
    document.querySelectorAll(".term-pane .tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
    $("#modalRoot").addEventListener("mousedown", (e) => { if (e.target.id === "modalRoot") closeModal(); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !$("#modalRoot").hidden) closeModal();
      else if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !e.defaultPrevented && $("#modalRoot").hidden) { e.preventDefault(); run(); }
    });
    window.addEventListener("beforeunload", () => { if (S.saveTimer) flushSave(); });
    initResizers();
    pollLab();
    if (!S.progress.accepted_rules) showRules(true);
    else editor.focus();
  }

  init();
})();
