// Tabbed Code Editor with line numbers and C++/Arduino + HTML/JS/CSS syntax highlighting

import { apiGet, apiPost } from "./api.js";

function escapeHtml(str) {
  return str
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function highlightCpp(code) {
  const tokens = [];
  const pattern = /\/\/.*$|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|^\s*#\w+.*$|\b(?:void|int|const|bool|unsigned|long|float|double|char|String|if|else|for|while|return|true|false|include|define)\b|\b(?:Serial|WiFi|WiFiManager|Preferences|MDNS|Wire|Servo|ESP32PWM|Adafruit_NeoPixel|Adafruit_BNO055|AsyncWebServer|AsyncWebSocket|JsonDocument|setup|loop|ledcAttach|ledcWrite|delay|millis|constrain|pinMode|digitalWrite)\b|\b\d+(?:\.\d+)?\b/gm;

  let lastIdx = 0;
  for (const match of code.matchAll(pattern)) {
    const idx = match.index ?? 0;
    if (idx > lastIdx) tokens.push(escapeHtml(code.slice(lastIdx, idx)));
    const text = match[0];
    let cls = "tok-num";
    if (text.startsWith("//") || text.startsWith("/*")) {
      cls = text.includes("[STEP ") ? "tok-marker" : "tok-comment";
    }
    else if (text.startsWith('"') || text.startsWith("'")) cls = "tok-string";
    else if (text.trimStart().startsWith("#")) cls = "tok-preproc";
    else if (/^(?:void|int|const|bool|unsigned|long|float|double|char|if|else|for|while|return|true|false)$/.test(text)) cls = "tok-keyword";
    else if (/^(?:String|Serial|WiFi|WiFiManager|Preferences|MDNS|Wire|Servo|ESP32PWM|Adafruit_NeoPixel|Adafruit_BNO055|AsyncWebServer|AsyncWebSocket|JsonDocument|setup|loop|ledcAttach|ledcWrite|delay|millis|constrain|pinMode|digitalWrite)$/.test(text)) cls = "tok-type";
    tokens.push(`<span class="${cls}">${escapeHtml(text)}</span>`);
    lastIdx = idx + text.length;
  }
  if (lastIdx < code.length) tokens.push(escapeHtml(code.slice(lastIdx)));
  return tokens.join("") + "\n";
}

function highlightPython(code) {
  const tokens = [];
  const pattern = /#.*$|"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:import|from|as|def|class|return|if|elif|else|for|while|in|not|and|or|try|except|finally|with|async|await|True|False|None|pass|break|continue|raise)\b|\b(?:print|range|len|int|float|str|bytes|struct|time|machine|Pin|PWM|I2C|NeoPixel|WLAN|asyncio|uasyncio|json|ujson)\b|\b\d+(?:\.\d+)?\b/gm;
  let lastIdx = 0;
  for (const match of code.matchAll(pattern)) {
    const idx = match.index ?? 0;
    if (idx > lastIdx) tokens.push(escapeHtml(code.slice(lastIdx, idx)));
    const text = match[0];
    let cls = "tok-num";
    if (text.startsWith("#")) {
      cls = text.includes("[STEP ") ? "tok-marker" : "tok-comment";
    }
    else if (text.startsWith('"') || text.startsWith("'")) cls = "tok-string";
    else if (/^(?:import|from|as|def|class|return|if|elif|else|for|while|in|not|and|or|try|except|finally|with|async|await|True|False|None|pass|break|continue|raise)$/.test(text)) cls = "tok-keyword";
    else if (/^(?:print|range|len|int|float|str|bytes|struct|time|machine|Pin|PWM|I2C|NeoPixel|WLAN|asyncio|uasyncio|json|ujson)$/.test(text)) cls = "tok-type";
    tokens.push(`<span class="${cls}">${escapeHtml(text)}</span>`);
    lastIdx = idx + text.length;
  }
  if (lastIdx < code.length) tokens.push(escapeHtml(code.slice(lastIdx)));
  return tokens.join("") + "\n";
}

function highlightWeb(code) {
  const tokens = [];
  const pattern = /<!--[\s\S]*?-->|\/\/.*$|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|<\/?[a-zA-Z0-9-]+|\b(?:const|let|var|function|async|await|return|if|else|try|catch|document|window|fetch|WebSocket|true|false)\b/gm;
  let lastIdx = 0;
  for (const match of code.matchAll(pattern)) {
    const idx = match.index ?? 0;
    if (idx > lastIdx) tokens.push(escapeHtml(code.slice(lastIdx, idx)));
    const text = match[0];
    let cls = "tok-keyword";
    if (text.startsWith("<!--") || text.startsWith("//") || text.startsWith("/*")) cls = "tok-comment";
    else if (text.startsWith('"') || text.startsWith("'") || text.startsWith("`")) cls = "tok-string";
    else if (text.startsWith("<")) cls = "tok-tag";
    tokens.push(`<span class="${cls}">${escapeHtml(text)}</span>`);
    lastIdx = idx + text.length;
  }
  if (lastIdx < code.length) tokens.push(escapeHtml(code.slice(lastIdx)));
  return tokens.join("") + "\n";
}

export class CodeEditorController {
  constructor(onFileSaved) {
    this.onFileSaved = onFileSaved;
    this.tabs = new Map(); // path -> { path, content, savedContent }
    this.activePath = null;
    this.explainerLesson = null;
    this.onSectionInserted = null;
    this.onResetScaffold = null;

    this.tabsEl = document.getElementById("editorTabs");
    this.bannerEl = document.getElementById("explainerBanner");
    this.inputEl = document.getElementById("codeInput");
    this.highlightEl = document.getElementById("codeHighlight");
    this.linesEl = document.getElementById("lineNumbers");
    this.labelEl = document.getElementById("activeFileLabel");
    this.badgeEl = document.getElementById("activeFileBadge");
    this.saveStateEl = document.getElementById("saveStateLabel");

    this._bindEvents();
  }

  setExplainerContext(lesson, { onSectionInserted, onResetScaffold } = {}) {
    this.explainerLesson = lesson || null;
    if (onSectionInserted) this.onSectionInserted = onSectionInserted;
    if (onResetScaffold) this.onResetScaffold = onResetScaffold;
    this._renderExplainerBanner();
  }

  _getPendingSections() {
    const sections = this.explainerLesson?.explainer?.sections || [];
    const tab = this.tabs.get(this.activePath);
    if (!tab || !sections.length) return [];
    return sections.filter((s) => tab.content.includes(s.marker));
  }

  _renderExplainerBanner(customHint = null) {
    if (!this.bannerEl) return;
    const sections = this.explainerLesson?.explainer?.sections || [];
    const isCodeTab = this.activePath && !this.activePath.startsWith("web/");
    if (!sections.length || !isCodeTab) {
      this.bannerEl.classList.add("hidden");
      this.bannerEl.classList.remove("complete");
      return;
    }

    const pending = this._getPendingSections();
    this.bannerEl.classList.remove("hidden");

    if (!pending.length) {
      this.bannerEl.classList.add("complete");
      this.bannerEl.innerHTML = `
        <span><strong>All ${sections.length} code sections added!</strong> Click <strong>Verify (&check;)</strong> and <strong>Upload (&rarr;)</strong> to run on your board.</span>
        <button id="bannerResetScaffold" class="btn-sm">Reset Lesson Scaffold</button>
      `;
    } else {
      const next = pending[0];
      const idx = sections.findIndex((s) => s.id === next.id) + 1;
      this.bannerEl.classList.remove("complete");
      this.bannerEl.innerHTML = `
        <span>
          <strong>Step ${idx}/${sections.length}: ${escapeHtml(next.title)}</strong> &mdash;
          ${customHint ? `<span style="color:#f2cc60;">${escapeHtml(customHint)}</span>` : `Click your cursor on <code>${escapeHtml(next.marker.trim())}</code> below to insert!`}
        </span>
        <div style="display:flex;gap:6px;">
          <button id="bannerFindMarker" class="btn-sm accent">Highlight Spot</button>
          <button id="bannerResetScaffold" class="btn-sm">Reset Scaffold</button>
        </div>
      `;
      document.getElementById("bannerFindMarker")?.addEventListener("click", () => {
        this.focusMarker(next.marker);
      });
    }

    document.getElementById("bannerResetScaffold")?.addEventListener("click", () => {
      if (this.onResetScaffold) this.onResetScaffold(this.explainerLesson.id);
    });
  }

  focusMarker(marker) {
    const tab = this.tabs.get(this.activePath);
    if (!tab) return;
    const pos = tab.content.indexOf(marker);
    if (pos < 0) return;
    this.inputEl.focus();
    this.inputEl.setSelectionRange(pos, pos + marker.length);
    const linesBefore = tab.content.slice(0, pos).split("\n").length - 1;
    this.inputEl.scrollTop = Math.max(0, linesBefore * 19.5 - 60);
    this.highlightEl.scrollTop = this.inputEl.scrollTop;
    this.linesEl.scrollTop = this.inputEl.scrollTop;
  }

  async _handleEditorCursorClick() {
    if (!this.explainerLesson?.explainer?.sections?.length) return;
    if (!this.activePath || this.activePath.startsWith("web/")) return;
    const tab = this.tabs.get(this.activePath);
    if (!tab) return;

    const pending = this._getPendingSections();
    if (!pending.length) return;

    const pos = this.inputEl.selectionStart;
    const lineStart = tab.content.lastIndexOf("\n", pos - 1) + 1;
    let lineEnd = tab.content.indexOf("\n", pos);
    if (lineEnd < 0) lineEnd = tab.content.length;
    const lineText = tab.content.slice(lineStart, lineEnd);

    const nextSec = pending[0];
    if (lineText.trim() === nextSec.marker.trim() || lineText.includes(nextSec.marker.trim())) {
      const updated = tab.content.replace(nextSec.marker, nextSec.code);
      const insertedPos = tab.content.indexOf(nextSec.marker) + nextSec.code.length;
      tab.content = updated;
      this.inputEl.value = updated;
      this._renderHighlight();
      this._renderTabs();
      this._updateMeta();
      this.inputEl.setSelectionRange(insertedPos, insertedPos);
      await this.saveActive();
      if (this.onSectionInserted) {
        await this.onSectionInserted(this.explainerLesson.id, nextSec.id);
      }
      this._renderExplainerBanner();
      return;
    }

    const clickedLater = pending.slice(1).find((s) => lineText.includes(s.marker.trim()));
    if (clickedLater) {
      this._renderExplainerBanner(`Follow order: click "${nextSec.marker.trim()}" first!`);
    }
  }

  _bindEvents() {
    this.inputEl.addEventListener("click", () => {
      this._handleEditorCursorClick();
    });

    this.inputEl.addEventListener("input", () => {
      const tab = this.tabs.get(this.activePath);
      if (tab) {
        tab.content = this.inputEl.value;
        this._renderHighlight();
        this._renderTabs();
        this._updateMeta();
        this._renderExplainerBanner();
      }
    });

    this.inputEl.addEventListener("scroll", () => {
      this.highlightEl.scrollTop = this.inputEl.scrollTop;
      this.highlightEl.scrollLeft = this.inputEl.scrollLeft;
      this.linesEl.scrollTop = this.inputEl.scrollTop;
    });

    this.inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const start = this.inputEl.selectionStart;
        const end = this.inputEl.selectionEnd;
        const val = this.inputEl.value;
        this.inputEl.value = val.slice(0, start) + "  " + val.slice(end);
        this.inputEl.selectionStart = this.inputEl.selectionEnd = start + 2;
        this.inputEl.dispatchEvent(new Event("input"));
      }
    });
  }

  async openFile(relPath, forceReload = false) {
    if (!forceReload && this.tabs.has(relPath)) {
      this.setActive(relPath);
      return;
    }
    const data = await apiGet(`/api/files/read?path=${encodeURIComponent(relPath)}`);
    this.tabs.set(relPath, {
      path: relPath,
      content: data.content,
      savedContent: data.content,
    });
    this.setActive(relPath);
  }

  setActive(relPath) {
    if (!this.tabs.has(relPath)) return;
    this.activePath = relPath;
    const tab = this.tabs.get(relPath);
    this.inputEl.value = tab.content;
    this._renderHighlight();
    this._renderTabs();
    this._updateMeta();
    this._renderExplainerBanner();
  }

  closeTab(relPath) {
    this.tabs.delete(relPath);
    if (this.activePath === relPath) {
      const next = this.tabs.keys().next().value || null;
      this.activePath = next;
      if (next) {
        this.setActive(next);
      } else {
        this.inputEl.value = "";
        this._renderHighlight();
        this._renderTabs();
        this._updateMeta();
      }
    } else {
      this._renderTabs();
    }
  }

  clearAllTabs() {
    this.tabs.clear();
    this.activePath = null;
    this.inputEl.value = "";
    this._renderHighlight();
    this._renderTabs();
    this._updateMeta();
  }

  async saveActive() {
    if (!this.activePath) return null;
    const tab = this.tabs.get(this.activePath);
    if (!tab) return null;
    const res = await apiPost("/api/files/write", {
      path: tab.path,
      content: tab.content,
    });
    tab.savedContent = tab.content;
    this._renderTabs();
    this._updateMeta();
    if (this.onFileSaved) this.onFileSaved(res);
    return res;
  }

  async saveAllDirty() {
    for (const tab of this.tabs.values()) {
      if (tab.content !== tab.savedContent) {
        await apiPost("/api/files/write", { path: tab.path, content: tab.content });
        tab.savedContent = tab.content;
      }
    }
    this._renderTabs();
    this._updateMeta();
  }

  _renderHighlight() {
    const code = this.inputEl.value;
    const lineCount = Math.max(1, code.split("\n").length);
    let nums = "";
    for (let i = 1; i <= lineCount; i++) nums += `${i}\n`;
    this.linesEl.textContent = nums;

    const isWeb = this.activePath && this.activePath.startsWith("web/");
    const isPy = this.activePath && this.activePath.endsWith(".py");
    this.highlightEl.innerHTML = isWeb
      ? highlightWeb(code)
      : isPy
        ? highlightPython(code)
        : highlightCpp(code);
  }

  _renderTabs() {
    this.tabsEl.innerHTML = "";
    for (const tab of this.tabs.values()) {
      const btn = document.createElement("div");
      btn.className = `editor-tab ${tab.path === this.activePath ? "active" : ""}`;
      const dirty = tab.content !== tab.savedContent;
      const shortName = tab.path.split("/").pop();
      btn.innerHTML = `<span>${escapeHtml(shortName)}</span>${dirty ? '<span class="tab-dirty">*</span>' : ""}<span class="tab-close" title="Close">&times;</span>`;
      btn.addEventListener("click", (e) => {
        if (e.target.classList.contains("tab-close")) {
          this.closeTab(tab.path);
        } else {
          this.setActive(tab.path);
        }
      });
      this.tabsEl.appendChild(btn);
    }
  }

  _updateMeta() {
    if (!this.activePath) {
      this.labelEl.textContent = "No file open";
      this.badgeEl.textContent = "Idle";
      this.saveStateEl.textContent = "";
      return;
    }
    const tab = this.tabs.get(this.activePath);
    const isWeb = this.activePath.startsWith("web/");
    const isPy = this.activePath.endsWith(".py");
    this.labelEl.textContent = this.activePath;
    this.badgeEl.textContent = isWeb
      ? "Local Web UI (Zero-Reflash)"
      : isPy
        ? "Python / MicroPython"
        : "C++ / Firmware";
    const dirty = tab && tab.content !== tab.savedContent;
    this.saveStateEl.textContent = dirty ? "Unsaved changes" : "Saved";
    this.saveStateEl.classList.toggle("unsaved", Boolean(dirty));
  }
}
