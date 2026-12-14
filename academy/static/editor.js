/* PyScan Lab - a small, dependency-free Python code editor.
 * A transparent <textarea> sits on top of a syntax-highlighted <pre>.
 * Edits go through execCommand("insertText") so Ctrl+Z / Ctrl+Y keep working. */
(function () {
  "use strict";

  const KEYWORDS = new Set(("and as assert async await break class continue def del elif else except finally for from " +
    "global if import in is lambda nonlocal not or pass raise return try while with yield").split(" "));
  const CONSTANTS = new Set(["True", "False", "None"]);
  const BUILTINS = new Set(("print input int str float bool len range list dict set tuple open sorted enumerate zip " +
    "isinstance type min max sum any all round abs map filter repr hex format super object exit iter next " +
    "Exception BaseException ValueError TypeError OSError KeyError IndexError NameError TimeoutError EOFError " +
    "ConnectionRefusedError ConnectionError KeyboardInterrupt PermissionError AttributeError SystemExit").split(" "));

  const TOKEN = new RegExp([
    /(#[^\n]*)/.source,                                                                  // 1 comment
    /((?:[rRbBuUfF]{1,2})?(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:[^"\\\n]|\\.)*"?|'(?:[^'\\\n]|\\.)*'?))/.source, // 2 string
    /(\b(?:0[xXoObB][\da-fA-F_]+|\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?)\b|\.\d+\b)/.source, // 3 number
    /(@[A-Za-z_][\w.]*)/.source,                                                         // 4 decorator
    /([A-Za-z_]\w*)/.source,                                                             // 5 name
  ].join("|"), "g");

  function esc(s) {
    return s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  }

  function fstring(tok) {
    const prefix = /^[rRbBuUfF]*/.exec(tok)[0];
    if (!/[fF]/.test(prefix)) return `<span class="t-str">${esc(tok)}</span>`;
    let html = "", i = 0, m;
    const re = /\{\{|\}\}|\{[^{}\n]*\}/g;
    while ((m = re.exec(tok))) {
      html += esc(tok.slice(i, m.index));
      html += m[0].length === 2 && (m[0] === "{{" || m[0] === "}}")
        ? esc(m[0])
        : `</span><span class="t-fx">${esc(m[0])}</span><span class="t-str">`;
      i = re.lastIndex;
    }
    html += esc(tok.slice(i));
    return `<span class="t-str">${html}</span>`;
  }

  function highlight(src) {
    let out = "", last = 0, prev = "", m;
    TOKEN.lastIndex = 0;
    while ((m = TOKEN.exec(src))) {
      if (m[0] === "") { TOKEN.lastIndex++; continue; }
      if (m.index > last) out += esc(src.slice(last, m.index));
      const tok = m[0];
      if (m[1]) out += `<span class="t-com">${esc(tok)}</span>`;
      else if (m[2]) out += fstring(tok);
      else if (m[3]) out += `<span class="t-num">${esc(tok)}</span>`;
      else if (m[4]) out += `<span class="t-dec">${esc(tok)}</span>`;
      else {
        const afterDot = src[m.index - 1] === ".";
        let cls = "";
        if (!afterDot && KEYWORDS.has(tok)) cls = "t-kw";
        else if (!afterDot && CONSTANTS.has(tok)) cls = "t-const";
        else if (prev === "def" || prev === "class") cls = "t-def";
        else if (!afterDot && BUILTINS.has(tok)) cls = "t-bi";
        else if (/^[ \t]*\(/.test(src.slice(TOKEN.lastIndex, TOKEN.lastIndex + 16))) cls = "t-call";
        out += cls ? `<span class="${cls}">${esc(tok)}</span>` : esc(tok);
      }
      prev = m[5] ? tok : "";
      last = TOKEN.lastIndex;
    }
    return out + esc(src.slice(last));
  }

  function insertText(ta, text) {
    ta.focus();
    let ok = false;
    try { ok = document.execCommand("insertText", false, text); } catch (e) { ok = false; }
    if (!ok) {
      ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, "end");
      ta.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }

  function deleteSelection(ta) {
    let ok = false;
    try { ok = document.execCommand("delete", false); } catch (e) { ok = false; }
    if (!ok) {
      ta.setRangeText("", ta.selectionStart, ta.selectionEnd, "end");
      ta.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }

  class CodeEditor {
    constructor(root, opts) {
      this.opts = opts || {};
      root.innerHTML =
        '<div class="ed-scroll"><div class="ed-inner"><div class="ed-gutter" aria-hidden="true"></div>' +
        '<div class="ed-area"><div class="ed-line ed-cur"></div><div class="ed-line ed-err" hidden></div>' +
        '<pre class="ed-hl" aria-hidden="true"></pre>' +
        '<textarea class="ed-ta" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" ' +
        'wrap="off" aria-label="Python code editor"></textarea><span class="ed-measure">0000000000</span></div></div></div>';
      this.scroll = root.querySelector(".ed-scroll");
      this.gutter = root.querySelector(".ed-gutter");
      this.hl = root.querySelector(".ed-hl");
      this.ta = root.querySelector(".ed-ta");
      this.cur = root.querySelector(".ed-cur");
      this.err = root.querySelector(".ed-err");
      this.measure = root.querySelector(".ed-measure");
      this.lineCount = 0;
      this.errorLine = null;

      this.ta.addEventListener("input", () => {
        this.clearError();
        this.render();
        if (this.opts.onChange) this.opts.onChange(this.ta.value);
      });
      this.ta.addEventListener("keydown", (e) => this.onKey(e));
      this.ta.addEventListener("paste", (e) => this.onPaste(e));
      this.ta.addEventListener("scroll", () => { this.ta.scrollTop = 0; this.ta.scrollLeft = 0; });
      ["keyup", "click", "focus", "select", "mouseup"].forEach((ev) =>
        this.ta.addEventListener(ev, () => this.updateCursor(ev === "keyup")));
      document.addEventListener("selectionchange", () => {
        if (document.activeElement === this.ta) this.updateCursor(false);
      });
      this.render();
    }

    get value() { return this.ta.value; }

    setValue(v) {
      this.ta.value = v;
      this.clearError();
      this.render();
      this.ta.setSelectionRange(0, 0);
      this.scroll.scrollTop = 0;
      this.scroll.scrollLeft = 0;
    }

    /* Replace everything but keep it undoable. */
    replaceAll(v) {
      this.ta.focus();
      this.ta.setSelectionRange(0, this.ta.value.length);
      insertText(this.ta, v);
      this.ta.setSelectionRange(0, 0);
      this.updateCursor(true);
    }

    focus() { this.ta.focus(); }

    metrics() {
      const lh = parseFloat(getComputedStyle(this.hl).lineHeight) || 22;
      const cw = this.measure.getBoundingClientRect().width / 10 || 8;
      const st = getComputedStyle(this.hl);
      return { lh, cw, padTop: parseFloat(st.paddingTop) || 0, padLeft: parseFloat(st.paddingLeft) || 0 };
    }

    render() {
      const v = this.ta.value;
      this.hl.innerHTML = highlight(v) + " ";
      const n = v.split("\n").length;
      if (n !== this.lineCount) {
        let html = "";
        for (let i = 1; i <= n; i++) html += `<div>${i}</div>`;
        this.gutter.innerHTML = html;
        this.lineCount = n;
        if (this.errorLine) this.markError(this.errorLine);
      }
      this.updateCursor(false);
    }

    caretLine() {
      return this.ta.value.slice(0, this.ta.selectionStart).split("\n").length;
    }

    updateCursor(reveal) {
      const { lh, cw, padTop, padLeft } = this.metrics();
      const line = this.caretLine();
      this.cur.style.top = padTop + (line - 1) * lh + "px";
      this.cur.style.height = lh + "px";
      const prev = this.gutter.querySelector("div.cur");
      if (prev) prev.classList.remove("cur");
      const g = this.gutter.children[line - 1];
      if (g) g.classList.add("cur");
      if (reveal !== false) this.reveal(line, lh, cw, padTop, padLeft);
    }

    reveal(line, lh, cw, padTop, padLeft) {
      const sc = this.scroll;
      const v = this.ta.value, pos = this.ta.selectionEnd;
      const col = pos - (v.lastIndexOf("\n", pos - 1) + 1);
      const y = padTop + (line - 1) * lh;
      if (y < sc.scrollTop) sc.scrollTop = Math.max(0, y - lh);
      else if (y + lh > sc.scrollTop + sc.clientHeight) sc.scrollTop = y + 2 * lh - sc.clientHeight;
      const gw = this.gutter.offsetWidth;
      const x = padLeft + col * cw;
      if (x < sc.scrollLeft + 4) sc.scrollLeft = Math.max(0, x - 40);
      else if (gw + x > sc.scrollLeft + sc.clientWidth - 20) sc.scrollLeft = gw + x - sc.clientWidth + 60;
    }

    markError(line) {
      this.errorLine = line;
      const { lh, padTop } = this.metrics();
      this.err.hidden = false;
      this.err.style.top = padTop + (line - 1) * lh + "px";
      this.err.style.height = lh + "px";
      this.gutter.querySelectorAll("div.err").forEach((d) => d.classList.remove("err"));
      const g = this.gutter.children[line - 1];
      if (g) g.classList.add("err");
      const y = padTop + (line - 1) * lh;
      if (y < this.scroll.scrollTop || y > this.scroll.scrollTop + this.scroll.clientHeight - lh) {
        this.scroll.scrollTop = Math.max(0, y - this.scroll.clientHeight / 3);
      }
    }

    clearError() {
      if (this.errorLine === null) return;
      this.errorLine = null;
      this.err.hidden = true;
      this.gutter.querySelectorAll("div.err").forEach((d) => d.classList.remove("err"));
    }

    /* ---------------------------------------------------------- editing */
    lineBounds(start, end) {
      const v = this.ta.value;
      const from = v.lastIndexOf("\n", start - 1) + 1;
      let to = end;
      if (end > start && v[end - 1] === "\n") to = end - 1;
      const nl = v.indexOf("\n", to);
      return [from, nl === -1 ? v.length : nl];
    }

    replaceLines(transform) {
      const ta = this.ta;
      const [from, to] = this.lineBounds(ta.selectionStart, ta.selectionEnd);
      const block = ta.value.slice(from, to);
      const next = transform(block.split("\n")).join("\n");
      if (next === block) return;
      ta.setSelectionRange(from, to);
      insertText(ta, next);
      ta.setSelectionRange(from, from + next.length);
    }

    indent() {
      const ta = this.ta;
      const v = ta.value;
      if (ta.selectionStart === ta.selectionEnd || v.slice(ta.selectionStart, ta.selectionEnd).indexOf("\n") === -1) {
        const col = ta.selectionStart - (v.lastIndexOf("\n", ta.selectionStart - 1) + 1);
        insertText(ta, " ".repeat(4 - (col % 4)));
        return;
      }
      this.replaceLines((lines) => lines.map((l) => (l.trim() ? "    " + l : l)));
    }

    dedent() {
      this.replaceLines((lines) => lines.map((l) => l.replace(/^ {1,4}/, "")));
    }

    toggleComment() {
      this.replaceLines((lines) => {
        const code = lines.filter((l) => l.trim());
        const all = code.length && code.every((l) => /^\s*#/.test(l));
        if (all) return lines.map((l) => l.replace(/^(\s*)# ?/, "$1"));
        const ind = Math.min(...code.map((l) => /^ */.exec(l)[0].length));
        return lines.map((l) => (l.trim() ? l.slice(0, ind) + "# " + l.slice(ind) : l));
      });
    }

    newline() {
      const ta = this.ta, v = ta.value, pos = ta.selectionStart;
      const lineStart = v.lastIndexOf("\n", pos - 1) + 1;
      const before = v.slice(lineStart, pos);
      let indent = /^[ \t]*/.exec(before)[0];
      const code = before.replace(/#.*$/, "").trimEnd();
      if (code.endsWith(":")) indent += "    ";
      else if (/^\s*(return|pass|break|continue|raise)\b/.test(before) && before.trim()) {
        indent = indent.slice(0, Math.max(0, indent.length - 4));
      }
      insertText(ta, "\n" + indent);
    }

    onKey(e) {
      const ta = this.ta;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key === "Enter") { e.preventDefault(); if (this.opts.onRun) this.opts.onRun(); return; }
      if (mod && (e.key === "s" || e.key === "S")) { e.preventDefault(); if (this.opts.onSave) this.opts.onSave(); return; }
      if (mod && e.key === "/") { e.preventDefault(); this.toggleComment(); return; }
      if (e.key === "Tab" && !mod && !e.altKey) {
        e.preventDefault();
        if (e.shiftKey) this.dedent(); else this.indent();
        return;
      }
      if (e.key === "Enter" && !mod && !e.altKey && !e.isComposing) { e.preventDefault(); this.newline(); return; }
      if (e.key === "Backspace" && !mod && !e.altKey && ta.selectionStart === ta.selectionEnd) {
        const v = ta.value, pos = ta.selectionStart;
        const lineStart = v.lastIndexOf("\n", pos - 1) + 1;
        const before = v.slice(lineStart, pos);
        if (before.length > 0 && /^ +$/.test(before)) {
          e.preventDefault();
          const n = before.length % 4 || 4;
          ta.setSelectionRange(pos - n, pos);
          deleteSelection(ta);
        }
      }
    }

    onPaste(e) {
      const text = (e.clipboardData || window.clipboardData).getData("text");
      if (!text) return;
      const clean = text.replace(/\r\n?/g, "\n").replace(/\t/g, "    ");
      if (clean === text) return;
      e.preventDefault();
      insertText(this.ta, clean);
    }
  }

  window.PyEditor = { CodeEditor, highlight, esc };
})();
