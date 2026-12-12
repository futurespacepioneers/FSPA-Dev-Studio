// Startup Mission Hub & Welcome Onboarding Wizard

import { apiGet, apiPost } from "./api.js";

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export class StartupHubController {
  constructor(actions) {
    this.actions = actions;
    this.screenEl = document.getElementById("startupScreen");
    this.appEl = document.getElementById("app");
    this.wizardStep = 1;
    this.selectedBoardId = "nulllab_maker_esp32";
    this.selectedLanguageId = "cpp";
    this.studentName = "Space Pioneer";
    this.boardDriverInfo = null;
    this.boardPorts = [];
    this.mdnsStatus = null;
    this.coreInstalled = false;
    this.installingCore = false;
    this.wizLogLines = [];
  }

  appendInstallLog(line) {
    if (!this.screenEl || this.screenEl.classList.contains("hidden")) return;
    this.wizLogLines.push(line);
    if (this.wizLogLines.length > 80) this.wizLogLines = this.wizLogLines.slice(-80);
    const box = document.getElementById("wizInstallLog");
    if (box) {
      box.classList.remove("hidden");
      box.textContent = this.wizLogLines.join("\n");
      box.scrollTop = box.scrollHeight;
    }
  }

  show() {
    this.screenEl.classList.remove("hidden");
    this.appEl.classList.add("hidden");
  }

  hide() {
    this.screenEl.classList.add("hidden");
    this.appEl.classList.remove("hidden");
  }

  render(bootstrapData) {
    this.data = bootstrapData;
    const progress = bootstrapData.progress || {};
    this.studentName = progress.studentName || "Space Pioneer";

    if (!progress.hasActivePath) {
      this._renderOnboardingWizard(bootstrapData);
    } else {
      this._renderMissionProgressHub(bootstrapData);
    }
  }

  _renderMissionProgressHub(data) {
    const progress = data.progress;
    const activePath = data.activePath || {};
    const lessons = progress.lessons || [];
    const resumeLesson = lessons.find((l) => l.id === progress.resumeLessonId) || lessons[0];
    const completedLessonsCount = lessons.filter((l) => l.completed).length;

    const cardsHtml = lessons
      .map((l) => {
        const unlocked = l.unlocked !== false;
        const isCurrent = l.id === progress.resumeLessonId && !l.completed;
        const badgeCls = l.completed ? "badge-ok" : "badge-warn";
        const badgeLabel = l.completed ? "Completed" : !unlocked ? "Locked" : isCurrent ? "Up Next" : `${l.completedCount}/${l.totalCount}`;
        return `
          <div class="roadmap-card ${l.completed ? "done" : ""} ${isCurrent ? "current" : ""} ${!unlocked ? "locked" : ""}" data-jump-lesson="${esc(l.id)}" data-unlocked="${unlocked}">
            <div>
              <div class="roadmap-card-head">
                <span class="roadmap-num">Lesson ${l.number} &bull; ${esc(l.duration)}</span>
                <span class="${badgeCls}">${badgeLabel}</span>
              </div>
              <h3>${esc(l.title)}</h3>
              <p>${esc(l.summary)}</p>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--text-muted);margin-top:6px;">
              <span>${l.completedCount}/${l.totalCount} checks</span>
              <span style="color:${unlocked ? "var(--teal-bright)" : "var(--text-muted)"};font-weight:700;">
                ${l.completed ? "Review &rarr;" : unlocked ? "Open Lesson &rarr;" : "Complete previous lesson"}
              </span>
            </div>
          </div>`;
      })
      .join("");

    this.screenEl.innerHTML = `
      <div class="hub-container">
        <div class="hub-topbar">
          <div class="hub-title-group">
            <span class="brand-badge">FSPA DEV STUDIO</span>
            <h1>Welcome back, ${esc(progress.studentName)}</h1>
            <p class="hub-subtitle">Active Path: <strong>${esc(activePath.title || progress.title)}</strong> &bull; ${completedLessonsCount} of ${lessons.length} lessons completed</p>
          </div>
          <div class="hub-actions">
            <button id="hubBtnUpdates" class="hub-btn">Check Updates</button>
            <button id="hubBtnStartOver" class="hub-btn">Start Over / Change Path</button>
            <button id="hubBtnOpenIde" class="hub-btn primary">Open IDE Workspace</button>
          </div>
        </div>

        <div class="hub-hero">
          <div class="hub-hero-info">
            <span class="choice-family">${progress.percent === 100 ? "Mission Complete!" : "Continue Where You Left Off"}</span>
            <h2>Lesson ${resumeLesson?.number ?? 1}: ${esc(resumeLesson?.title || "Mission Control")}</h2>
            <p>${esc(resumeLesson?.summary || "")}</p>
            <div class="hub-progress-row">
              <div class="hub-progress-bar">
                <div class="hub-progress-fill" style="width:${progress.percent}%"></div>
              </div>
              <strong>${progress.completedTasks}/${progress.totalTasks} tasks (${progress.percent}%)</strong>
            </div>
          </div>
          <div>
            <button id="hubBtnResume" class="hub-btn primary" style="padding:12px 22px;font-size:14px;">
              ${progress.percent === 100 ? "Review Final Mission &rarr;" : `Jump to Lesson ${resumeLesson?.number ?? 1} &rarr;`}
            </button>
          </div>
        </div>

        <div class="api-goal-banner">
          <strong>Shared Mission Goal:</strong> Regardless of board or language, every FSPA path builds toward the same CubeSat Wireless HTTP + WebSocket API so your hardware works seamlessly with the Local Web Control Panel.
        </div>

        <div class="roadmap-grid">${cardsHtml}</div>
      </div>
    `;

    document.getElementById("hubBtnOpenIde")?.addEventListener("click", () => {
      this.actions.enterIde(resumeLesson?.id || "step1", false);
    });

    document.getElementById("hubBtnResume")?.addEventListener("click", () => {
      this.actions.enterIde(resumeLesson?.id || "step1", false);
    });

    document.getElementById("hubBtnStartOver")?.addEventListener("click", () => {
      this.actions.promptStartOver();
    });

    document.getElementById("hubBtnUpdates")?.addEventListener("click", () => {
      if (this.actions.openUpdates) this.actions.openUpdates();
    });

    this.screenEl.querySelectorAll("[data-jump-lesson]").forEach((card) => {
      card.addEventListener("click", () => {
        if (card.dataset.unlocked !== "true") return;
        this.actions.enterIde(card.dataset.jumpLesson, false);
      });
    });
  }

  async _renderOnboardingWizard(data) {
    const boards = data.boards || [];
    const languages = data.languages || [];
    const paths = data.paths || [];

    if (!boards.some((b) => b.id === this.selectedBoardId) && boards.length) {
      this.selectedBoardId = boards[0].id;
    }
    const board = boards.find((b) => b.id === this.selectedBoardId) || boards[0];
    const supportedLangs = board?.supportedLanguages || ["cpp"];
    if (!supportedLangs.includes(this.selectedLanguageId)) {
      this.selectedLanguageId = supportedLangs[0];
    }

    const matchedPath = paths.find(
      (p) => p.boardId === this.selectedBoardId && p.languageId === this.selectedLanguageId
    );

    let stepContent = "";

    if (this.wizardStep === 1) {
      const boardCards = boards
        .map(
          (b) => `
          <button type="button" class="choice-card ${b.id === this.selectedBoardId ? "selected" : ""}" data-pick-board="${esc(b.id)}">
            <div class="choice-card-top">
              <span class="choice-family">${esc(b.family || "Hardware")}</span>
              <span class="badge-ok">${esc(b.badge || "Supported")}</span>
            </div>
            <h3>${esc(b.name)}</h3>
            <p>${esc(b.description)}</p>
          </button>`
        )
        .join("");

      const langCards = languages
        .filter((l) => supportedLangs.includes(l.id))
        .map(
          (l) => `
          <button type="button" class="choice-card ${l.id === this.selectedLanguageId ? "selected" : ""}" data-pick-lang="${esc(l.id)}">
            <div class="choice-card-top">
              <span class="choice-family">Programming Language</span>
              <span class="badge-warn">${esc(l.fileExtension)}</span>
            </div>
            <h3>${esc(l.name)}</h3>
            <p>${esc(l.description)}</p>
          </button>`
        )
        .join("");

      stepContent = `
        <h2 style="margin:0 0 6px;">Step 1: Choose Your CubeSat Hardware &amp; Language</h2>
        <p class="panel-desc">Pick the board in your kit and the language you want to learn. You can switch paths anytime later.</p>

        <div style="margin-bottom:14px;max-width:340px;">
          <label class="field-label" for="onboardStudentName">Your Name (for Mission Progress Report)</label>
          <input id="onboardStudentName" class="text-input" value="${esc(this.studentName)}" placeholder="Space Pioneer" />
        </div>

        <div class="section-caption">1. Select Microcontroller or SBC</div>
        <div class="choice-grid">${boardCards}</div>

        <div class="section-caption">2. Select Programming Language for ${esc(board?.shortName)}</div>
        <div class="choice-grid">${langCards}</div>

        ${
          matchedPath
            ? `<div class="api-goal-banner"><strong>Selected Path:</strong> ${esc(matchedPath.title)} &mdash; ${esc(matchedPath.summary)}</div>`
            : ""
        }

        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button id="wizNextToDrivers" class="hub-btn primary">Next: Drivers &amp; Connect Board &rarr;</button>
        </div>
      `;
    } else if (this.wizardStep === 2) {
      if (!this.boardDriverInfo) {
        await this._refreshHardwareSetup(board.id);
      }
      const drv = this.boardDriverInfo || {};
      const ports = this.boardPorts || [];
      const isNetworkBoard = board.connectionType === "network_ssh";
      const isArduinoRunner = (matchedPath?.runner || "arduino_cli") === "arduino_cli";
      const instructions = (drv.instructions || []).map((line) => `<li>${esc(line)}</li>`).join("");

      const portOptions = ports.length
        ? ports
            .map(
              (p) =>
                `<option value="${esc(p.device)}" ${p.device === data.selectedPort ? "selected" : ""}>${esc(p.device)}${p.isLikelyBoard ? " [Recommended]" : ""}</option>`
            )
            .join("")
        : `<option value="">No USB serial device detected yet</option>`;

      const coreGateBlocked = isArduinoRunner && !this.coreInstalled;

      stepContent = `
        <h2 style="margin:0 0 6px;">Step 2: Install Board Core, Drivers &amp; Connect ${esc(board.shortName)}</h2>
        <p class="panel-desc">Complete the required setup below before starting Lesson 1.</p>

        ${
          isArduinoRunner
            ? `
        <div class="info-card" style="margin-bottom:12px;border-color:${this.coreInstalled ? "rgba(46,160,67,0.6)" : "var(--teal)"};">
          <div class="info-card-head">
            <div>
              <h3>1. Board Core Toolchain (${esc(board.corePackage)}) <span style="color:var(--danger);font-size:11px;">*Required</span></h3>
              <div style="font-size:11px;color:var(--text-muted);">Downloads Arduino CLI and compiles firmware for ${esc(board.shortName)}.</div>
            </div>
            <span class="${this.coreInstalled ? "badge-ok" : "badge-warn"}">
              ${this.coreInstalled ? "Core Installed" : "Required"}
            </span>
          </div>
          <div class="btn-row-wrap" style="margin-top:8px;">
            <button id="wizInstallCoreBtn" class="btn-sm ${this.coreInstalled ? "" : "accent"}" ${this.installingCore ? "disabled" : ""}>
              ${this.installingCore ? "Installing Board Core..." : this.coreInstalled ? "Re-verify Board Core" : "Install Board Core"}
            </button>
          </div>
          <pre id="wizInstallLog" class="console-log ${this.wizLogLines.length ? "" : "hidden"}" style="max-height:130px;margin-top:8px;background:#0a0e14;border:1px solid var(--border);border-radius:6px;">${esc(this.wizLogLines.join("\n"))}</pre>
        </div>`
            : ""
        }

        <div class="info-card" style="margin-bottom:12px;">
          <div class="info-card-head">
            <h3>${isArduinoRunner ? "2. " : "1. "}${esc(drv.downloadName || drv.chip)}</h3>
            <span class="${drv.ready ? "badge-ok" : "badge-warn"}">${drv.ready ? "Driver Ready" : "Check Driver"}</span>
          </div>
          <ol class="lesson-steps-ol">${instructions}</ol>
          ${
            drv.downloadUrl
              ? `<a href="${esc(drv.downloadUrl)}" target="_blank" rel="noreferrer" class="btn-sm" style="display:inline-block;text-decoration:none;">Open Official Driver / Setup Guide</a>`
              : ""
          }
        </div>

        <div class="info-card" style="margin-bottom:16px;">
          <div class="info-card-head">
            <h3>${isArduinoRunner ? "3. " : "2. "}${isNetworkBoard ? "Network Connection (mysatellite.local)" : "USB Serial Port Connection"}</h3>
            <button id="wizScanBtn" class="btn-sm accent">${isNetworkBoard ? "Ping mysatellite.local" : "Scan &amp; Test USB"}</button>
          </div>
          ${
            isNetworkBoard
              ? `<p class="panel-desc" style="margin-top:6px;">${
                  this.mdnsStatus?.resolved
                    ? `Found Raspberry Pi at <strong>${esc(this.mdnsStatus.ip)}</strong>!`
                    : "Power on your Raspberry Pi on the same Wi-Fi, or click Ping mysatellite.local to test discovery."
                }</p>`
              : `
                <label class="field-label" style="margin-top:6px;">Detected Serial Ports</label>
                <select id="wizPortSelect" class="full-select">${portOptions}</select>
                <p class="panel-desc" style="margin-top:6px;">Plug in your board with a data-capable USB cable and click Scan &amp; Test USB.</p>
              `
          }
        </div>

        ${
          coreGateBlocked
            ? `<div class="hint-banner" style="border-radius:8px;margin-bottom:12px;">Required: Click <strong>Install Board Core</strong> above before launching Lesson 1.</div>`
            : ""
        }

        <div style="display:flex;justify-content:space-between;gap:10px;">
          <button id="wizBackToStep1" class="hub-btn">&larr; Back</button>
          <button id="wizLaunchMission" class="hub-btn primary" ${coreGateBlocked || this.installingCore ? "disabled" : ""}>
            Start Learning Path (Lesson 1) &rarr;
          </button>
        </div>
      `;
    }

    this.screenEl.innerHTML = `
      <div class="hub-container">
        <div class="hub-topbar">
          <div class="hub-title-group">
            <span class="brand-badge">FUTURE SPACE PIONEERS ACADEMY</span>
            <h1>Welcome to FSPA Dev Studio</h1>
            <p class="hub-subtitle">Guided CubeSat programming — from connecting your board to live wireless telemetry.</p>
          </div>
          <div class="hub-actions">
            <button id="hubBtnUpdates" class="hub-btn">Check Updates</button>
          </div>
        </div>

        <div class="wizard-steps">
          <div class="wizard-step-pill ${this.wizardStep === 1 ? "active" : "done"}">1. Pick Board &amp; Language</div>
          <div class="wizard-step-pill ${this.wizardStep === 2 ? "active" : ""}">2. Drivers &amp; Board Connection</div>
          <div class="wizard-step-pill">3. Launch Mission 1</div>
        </div>

        <div class="wizard-panel">${stepContent}</div>
      </div>
    `;

    this._bindWizardEvents(board, matchedPath);
  }

  async _refreshHardwareSetup(boardId) {
    await apiPost("/api/boards/select", { boardId });
    const boot = await apiGet("/api/bootstrap");
    this.data = boot;
    this.boardPorts = boot.ports || [];
    this.boardDriverInfo = boot.driver || null;
    this.coreInstalled = Boolean(boot.arduino?.coreInstalled);
  }

  _bindWizardEvents(board, matchedPath) {
    this.screenEl.querySelectorAll("[data-pick-board]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.selectedBoardId = btn.dataset.pickBoard;
        this.boardDriverInfo = null;
        this.wizLogLines = [];
        this._renderOnboardingWizard(this.data);
      });
    });

    this.screenEl.querySelectorAll("[data-pick-lang]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.selectedLanguageId = btn.dataset.pickLang;
        this._renderOnboardingWizard(this.data);
      });
    });

    document.getElementById("onboardStudentName")?.addEventListener("input", (e) => {
      this.studentName = e.target.value;
    });

    document.getElementById("hubBtnUpdates")?.addEventListener("click", () => {
      if (this.actions.openUpdates) this.actions.openUpdates();
    });

    document.getElementById("wizNextToDrivers")?.addEventListener("click", async () => {
      this.wizardStep = 2;
      await this._refreshHardwareSetup(board.id);
      this._renderOnboardingWizard(this.data);
    });

    document.getElementById("wizBackToStep1")?.addEventListener("click", () => {
      this.wizardStep = 1;
      this._renderOnboardingWizard(this.data);
    });

    document.getElementById("wizInstallCoreBtn")?.addEventListener("click", async () => {
      this.installingCore = true;
      this.wizLogLines = [`Installing ${board.corePackage} for ${board.shortName}...`];
      this._renderOnboardingWizard(this.data);
      try {
        const res = await apiPost("/api/arduino/install-core", { boardId: board.id });
        if (!res.success && res.hint) {
          this.wizLogLines.push(`Tip: ${res.hint}`);
        }
        await this._refreshHardwareSetup(board.id);
      } catch (err) {
        this.wizLogLines.push(`[ERROR] ${err.message}`);
      } finally {
        this.installingCore = false;
        this._renderOnboardingWizard(this.data);
      }
    });

    document.getElementById("wizScanBtn")?.addEventListener("click", async () => {
      if (board.connectionType === "network_ssh") {
        this.mdnsStatus = await apiGet("/api/mdns/resolve?host=mysatellite.local");
      } else {
        await this._refreshHardwareSetup(board.id);
        const likely = this.boardPorts.find((p) => p.isLikelyBoard);
        const chosen = likely?.device || this.boardPorts[0]?.device || null;
        if (chosen) {
          await apiPost("/api/ports/select", { port: chosen });
          this.data.selectedPort = chosen;
        }
      }
      this._renderOnboardingWizard(this.data);
    });

    document.getElementById("wizPortSelect")?.addEventListener("change", async (e) => {
      const port = e.target.value || null;
      await apiPost("/api/ports/select", { port });
      this.data.selectedPort = port;
    });

    document.getElementById("wizLaunchMission")?.addEventListener("click", async () => {
      if (!matchedPath) return;
      await this.actions.selectPathAndEnter(matchedPath.id, this.studentName);
    });
  }
}
