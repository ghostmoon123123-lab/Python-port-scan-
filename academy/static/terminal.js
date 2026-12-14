/* PyScan Lab - terminal view for a running python3 process.
 * Streams stdout/stderr, handles ANSI colors and \r progress lines, and offers an
 * inline input line (stdin) while the program runs. */
(function () {
  "use strict";

  const MAX_LINES = 5000;

  class Terminal {
    constructor(root, opts) {
      this.root = root;
      this.opts = opts || {};
      this.lines = document.createElement("div");
      root.appendChild(this.lines);
      this.input = document.createElement("input");
      this.input.className = "term-in";
      this.input.setAttribute("spellcheck", "false");
      this.input.setAttribute("autocomplete", "off");
      this.input.setAttribute("aria-label", "Program input");
      this.active = false;
      this.pendingCR = false;
      this.sgr = [];
      this.history = [];
      this.hpos = 0;
      this.newLine();

      root.addEventListener("mouseup", () => {
        if (this.active && !String(window.getSelection())) this.input.focus({ preventScroll: true });
      });
      this.input.addEventListener("input", () => this.sizeInput());
      this.input.addEventListener("keydown", (e) => this.onKey(e));
    }

    /* ---------------------------------------------------------- lines */
    newLine() {
      const d = document.createElement("div");
      d.className = "tl";
      this.lines.appendChild(d);
      this.cur = d;
      while (this.lines.childElementCount > MAX_LINES) this.lines.removeChild(this.lines.firstChild);
    }

    clearLine() {
      const keepInput = this.input.parentNode === this.cur;
      const hadFocus = document.activeElement === this.input;
      this.cur.textContent = "";
      if (keepInput) this.cur.appendChild(this.input);
      if (hadFocus) this.input.focus({ preventScroll: true });
    }

    append(text, cls) {
      if (!text) return;
      const span = document.createElement("span");
      const classes = [];
      if (cls) classes.push(cls);
      for (const c of this.sgr) classes.push(c);
      if (classes.length) span.className = classes.join(" ");
      span.textContent = text;
      if (this.input.parentNode === this.cur) this.cur.insertBefore(span, this.input);
      else this.cur.appendChild(span);
    }

    ansi(seq) {
      const final = seq[seq.length - 1];
      const params = seq.slice(2, -1);
      if (final === "K") { if (params === "2" || params === "" || params === "0") this.clearLine(); return; }
      if (final !== "m") return;
      const codes = params === "" ? [0] : params.split(";").map((n) => parseInt(n, 10) || 0);
      for (let i = 0; i < codes.length; i++) {
        const c = codes[i];
        if (c === 0) this.sgr = [];
        else if (c === 1) this.sgr.push("ansi-b");
        else if (c === 2) this.sgr.push("ansi-d");
        else if (c === 3) this.sgr.push("ansi-i");
        else if (c === 4) this.sgr.push("ansi-u");
        else if (c === 22) this.sgr = this.sgr.filter((s) => s !== "ansi-b" && s !== "ansi-d");
        else if ((c >= 30 && c <= 37) || (c >= 90 && c <= 97)) {
          this.sgr = this.sgr.filter((s) => !/^ansi-\d+$/.test(s));
          this.sgr.push("ansi-" + c);
        } else if (c === 39) this.sgr = this.sgr.filter((s) => !/^ansi-\d+$/.test(s));
        else if (c === 38 || c === 48) i += codes[i + 1] === 5 ? 2 : 4;
      }
    }

    write(text, stream) {
      const cls = stream === "err" ? "t-err" : stream === "sys" ? "t-sys" : stream === "in" ? "t-in" : "";
      const parts = String(text).split(/(\x1b\[[0-9;?]*[A-Za-z]|\r\n|\r|\n)/);
      for (const p of parts) {
        if (!p) continue;
        if (p === "\n" || p === "\r\n") { this.pendingCR = false; this.newLine(); continue; }
        if (p === "\r") { this.pendingCR = true; continue; }
        if (p[0] === "\x1b") { this.ansi(p); continue; }
        if (this.pendingCR) { this.clearLine(); this.pendingCR = false; }
        this.append(p, cls);
      }
      this.placeInput();
      this.scrollDown();
    }

    line(text, cls) {
      if (this.cur.textContent) this.newLine();
      this.append(text, cls);
      this.newLine();
      this.placeInput();
      this.scrollDown();
    }

    html(fragment) {
      if (this.cur.textContent) this.newLine();
      this.cur.innerHTML = fragment;
      this.newLine();
      this.scrollDown();
    }

    clear() {
      this.lines.textContent = "";
      this.sgr = [];
      this.newLine();
      this.placeInput();
    }

    scrollDown() {
      this.root.scrollTop = this.root.scrollHeight;
    }

    /* ---------------------------------------------------------- runs */
    startRun(promptHTML) {
      this.sgr = [];
      this.pendingCR = false;
      this.html(promptHTML);
      this.active = true;
      this.input.value = "";
      this.sizeInput();
      this.placeInput();
      this.input.focus({ preventScroll: true });
    }

    endRun(text, cls) {
      this.active = false;
      if (this.input.parentNode) this.input.parentNode.removeChild(this.input);
      this.sgr = [];
      if (this.cur.textContent) this.newLine();
      this.append(text, cls || "t-sys");
      this.newLine();
      this.scrollDown();
    }

    placeInput() {
      if (!this.active || this.input.parentNode === this.cur) return;
      // Moving a focused element in the DOM blurs it, so restore focus afterwards.
      const hadFocus = document.activeElement === this.input;
      this.cur.appendChild(this.input);
      if (hadFocus) this.input.focus({ preventScroll: true });
    }

    sizeInput() {
      this.input.style.width = Math.max(2, this.input.value.length + 1) + "ch";
    }

    onKey(e) {
      const mod = e.ctrlKey || e.metaKey;
      if (e.key === "Enter" && !mod) {
        e.preventDefault();
        const value = this.input.value;
        this.input.value = "";
        this.sizeInput();
        this.append(value, "t-in");
        this.newLine();
        this.placeInput();
        this.scrollDown();
        if (value) { this.history.push(value); }
        this.hpos = this.history.length;
        if (this.opts.onLine) this.opts.onLine(value);
      } else if (e.ctrlKey && (e.key === "c" || e.key === "C") && this.input.selectionStart === this.input.selectionEnd) {
        // Ctrl+C with no text selected = interrupt, like a real terminal
        e.preventDefault();
        this.append(this.input.value + "^C", "t-sys");
        this.input.value = "";
        this.sizeInput();
        if (this.opts.onInterrupt) this.opts.onInterrupt();
      } else if (e.ctrlKey && (e.key === "d" || e.key === "D") && !this.input.value) {
        e.preventDefault();
        if (this.opts.onEOF) this.opts.onEOF();
      } else if (e.ctrlKey && (e.key === "l" || e.key === "L")) {
        e.preventDefault();
        this.clear();
      } else if (e.key === "ArrowUp" && this.history.length) {
        e.preventDefault();
        this.hpos = Math.max(0, this.hpos - 1);
        this.input.value = this.history[this.hpos] || "";
        this.sizeInput();
      } else if (e.key === "ArrowDown" && this.history.length) {
        e.preventDefault();
        this.hpos = Math.min(this.history.length, this.hpos + 1);
        this.input.value = this.history[this.hpos] || "";
        this.sizeInput();
      }
    }

    focus() {
      if (this.active) this.input.focus({ preventScroll: true });
    }
  }

  window.PyTerminal = { Terminal };
})();
