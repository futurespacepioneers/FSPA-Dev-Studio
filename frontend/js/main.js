// Main FSPA Dev Studio IDE Controller

import { apiGet, apiPost, connectEventSocket } from "./api.js";
import { CodeEditorController } from "./editor.js";
import { ConsoleController } from "./serial_monitor.js";
import { WebPanelHostController } from "./panel_host.js";
import { TutorialController } from "./tutorial.js";
import { GitHubController } from "./github_ui.js";
import { StartupHubController } from "./startup_hub.js";
import { UpdatesController } from "./updates_ui.js";

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

class StudioApp {
  constructor() {
    this.state = null;
    this.boardSelect = document.getElementById("boardSelect");
    this.portSelect = document.getElementById("portSelect");
    this.projectSelect = document.getElementById("projectSelect");
    this.setupPaneEl = document.getElementById("lesson1SetupPane");
    this.editorPaneEl = document.getElementById("editorPane");
    this.lastProbe = null;

    this.editor = new CodeEditorController(() => {});
    this.console = new ConsoleController(() => this.portSelect.value);
    this.panelHost = new WebPanelHostController((updatedProgress) => {
      this.tutorial.render(updatedProgress, this.state?.activePath);
    });
    this.tutorial = new TutorialController({
      installCore: () => this.installCore(),
      installLibraries: (libs) => this.installLibraries(libs),
      loadTemplate: (tpl) => this.loadTemplate(tpl),
      openRail: (name) => this.openRail(name),
      openWebPanel: () => this.panelHost.show(true),
      openFile: (path) => {
        this._showEditorPane();
        return this.editor.openFile(path);
      },
      openMissionHub: () => this.openMissionHub(),
      focusMarker: (marker) => {
        this._showEditorPane();
        this.editor.focusMarker(marker);
      },
      resetLessonScaffold: (lessonId) => this._startOrResumeLesson(lessonId, true),
      openClearBoardModal: () => this.openClearBoardModal(),
      onLessonChange: (lessonId, updated) => this._handleLessonChanged(lessonId, updated),
      onProgressChanged: (updated) => {
        if (this.state) this.state.progress = updated;
        if (updated.activeLessonId === "step1") this.renderLesson1SetupPane();
        this._syncEditorExplainer();
      },
      showModal: (title, html) => this.showModal(title, html),
    });
    this.github = new GitHubController((msg) => this.console.appendBuildLog(msg));
    this.updates = new UpdatesController({
      showModal: (title, html) => this.showModal(title, html),
      onLessonsApplied: async (updatedProgress) => {
        if (this.state && updatedProgress) {
          this.state.progress = updatedProgress;
          this.tutorial.render(updatedProgress, this.state.activePath);
          this._syncEditorExplainer();
          if (!document.getElementById("startupScreen").classList.contains("hidden")) {
            const boot = await apiGet("/api/bootstrap");
            this.applyBootstrap(boot);
            this.startupHub.render(boot);
          }
        }
      },
    });
    this.startupHub = new StartupHubController({
      enterIde: (lessonId, loadStarter) => this.enterIde(lessonId, loadStarter),
      selectPathAndEnter: (pathId, studentName) => this.selectPathAndEnter(pathId, studentName),
      promptStartOver: () => this.promptStartOver(),
      openUpdates: () => this.updates.openCenter(),
    });
  }

  async init() {
    this._bindGlobalEvents();
    const data = await apiGet("/api/bootstrap");
    this.applyBootstrap(data);

    // Always start on the Startup Mission Hub / Onboarding screen instead of code!
    this.startupHub.show();
    this.startupHub.render(data);
    this.updates.setStatus(data.updates);
    this.updates.checkSilently();

    connectEventSocket({
      build_log: (line) => {
        this.console.appendBuildLog(line);
        this.startupHub.appendInstallLog(line);
      },
      serial_line: (line) => this.console.appendSerial(line),
      serial_status: (st) => this.console.updateSerialStatus(st),
      esp_ip: (info) => {
        if (info?.ip) this.panelHost.showDetectedIp(info.ip);
      },
      web_panel_reload: () => this.panelHost.reload(),
      progress_updated: async () => {
        await this.tutorial.refresh();
        if (this.state) {
          this.state.progress = this.tutorial.progressData;
        }
      },
    });
  }

  async openMissionHub() {
    const data = await apiGet("/api/bootstrap");
    this.applyBootstrap(data);
    this.startupHub.show();
    this.startupHub.render(data);
  }

  _showSetupPane() {
    this.setupPaneEl.classList.remove("hidden");
    this.editorPaneEl.classList.add("hidden");
    this.renderLesson1SetupPane();
  }

  _showEditorPane() {
    this.setupPaneEl.classList.add("hidden");
    this.editorPaneEl.classList.remove("hidden");
  }

  _syncEditorExplainer() {
    const progress = this.state?.progress;
    const activeLesson = (progress?.lessons || []).find((l) => l.id === progress?.activeLessonId) || null;
    this.editor.setExplainerContext(activeLesson, {
      onSectionInserted: async (lessonId, sectionId) => {
        const updated = await apiPost("/api/lessons/section-complete", { lessonId, sectionId });
        if (this.state) this.state.progress = updated;
        this.tutorial.render(updated, this.state?.activePath);
        this._syncEditorExplainer();
      },
      onResetScaffold: (lessonId) => this._startOrResumeLesson(lessonId, true),
    });
  }

  async _startOrResumeLesson(lessonId, forceReset = false) {
    const res = await apiPost("/api/lessons/start", { lessonId, forceReset });
    if (this.state) {
      this.state.progress = res.progress;
      this.state.activeProject = res.tree;
    }
    this.renderProjects(this.state?.projects || [], res.tree);
    this.tutorial.render(res.progress, this.state?.activePath);
    if (res.openedFile) {
      await this.editor.openFile(res.openedFile, true);
    } else if (!this.editor.activePath) {
      await this._openPrimaryCodeFile();
    }
    this._syncEditorExplainer();
  }

  async _handleLessonChanged(lessonId, updatedProgress) {
    if (this.state) this.state.progress = updatedProgress;
    if (lessonId === "step1") {
      this._showSetupPane();
      return;
    }

    this._showEditorPane();
    await this._startOrResumeLesson(lessonId, false);
  }

  async _openPrimaryCodeFile() {
    const files = this.state?.activeProject?.files || [];
    const runner = this.state?.activePath?.runner || "arduino_cli";
    let preferred = null;
    if (runner === "micropython" || runner === "rpi_python") {
      preferred = files.find((f) => f.path === "main.py");
    } else if (runner === "rpi_cpp") {
      preferred = files.find((f) => f.path === "main.cpp");
    } else {
      preferred = files.find((f) => f.path.endsWith(".ino"));
    }
    const target = preferred || files[0];
    if (target) {
      await this.editor.openFile(target.path);
    }
  }

  async enterIde(lessonId, _unused = false) {
    if (lessonId) {
      const updated = await apiPost("/api/progress/lesson", { lessonId });
      if (this.state) this.state.progress = updated;
      this.tutorial.render(updated, this.state?.activePath);
    }

    this.startupHub.hide();
    this.openRail("tutorial");

    const activeLessonId = lessonId || this.state?.progress?.activeLessonId || "step1";
    if (activeLessonId === "step1") {
      this._showSetupPane();
      return;
    }

    this._showEditorPane();
    await this._startOrResumeLesson(activeLessonId, false);
  }

  async selectPathAndEnter(pathId, studentName) {
    const res = await apiPost("/api/paths/select", {
      pathId,
      studentName,
      prepareStarter: true,
    });
    this.editor.clearAllTabs();
    this.lastProbe = null;
    this.applyBootstrap(res);
    this.startupHub.hide();
    this.openRail("tutorial");
    // Start on Lesson 1 Setup Proof view (not Lesson 2 code)
    this._showSetupPane();
    this.console.clearBuildLog(`Started Learning Path: ${res.activePath?.title || pathId}`);
  }

  promptStartOver() {
    this.showModal(
      "Start Over or Change Learning Path",
      `
      <p class="panel-desc">Choose how you'd like to reset or switch your CubeSat training path:</p>
      <div class="card-list">
        <div class="info-card">
          <h3>Switch to Another Board or Language</h3>
          <p class="panel-desc" style="margin:6px 0 10px;">
            Return to the Getting Started wizard to pick a different microcontroller/Pi or switch between C++ and Python.
          </p>
          <button id="btnConfirmSwitchPath" class="btn-sm accent">Choose a Different Path</button>
        </div>
        <div class="info-card">
          <h3>Reset Progress on Current Path</h3>
          <p class="panel-desc" style="margin:6px 0 10px;">
            Keep your current board &amp; language (${esc(this.state?.activePath?.title || "")}), and reset all lesson checkmarks to 0%.
          </p>
          <button id="btnConfirmResetCurrent" class="btn-sm danger">Reset Current Path</button>
        </div>
      </div>
      `
    );

    document.getElementById("btnConfirmSwitchPath")?.addEventListener("click", async () => {
      this.closeModal();
      const data = await apiPost("/api/paths/start-over", { clearPath: true });
      this.editor.clearAllTabs();
      this.applyBootstrap(data);
      this.startupHub.wizardStep = 1;
      this.startupHub.boardDriverInfo = null;
      this.startupHub.show();
      this.startupHub.render(data);
    });

    document.getElementById("btnConfirmResetCurrent")?.addEventListener("click", async () => {
      this.closeModal();
      const data = await apiPost("/api/paths/start-over", { clearPath: false });
      this.applyBootstrap(data);
      this.startupHub.show();
      this.startupHub.render(data);
    });
  }

  applyBootstrap(data) {
    this.state = data;
    const badge = document.getElementById("toolbarPathBadge");
    if (badge) {
      badge.textContent = data.activePath?.title || "Dev Studio";
    }
    this.renderBoardSelect(data.boards, data.activeBoardId);
    this.renderPortSelect(data.ports, data.selectedPort);
    this.renderProjects(data.projects, data.activeProject);
    this.renderLibraries(data.arduino.libraries || [], data.activePath);
    this.renderBoardPanel(data.activeBoard, data.driver, data.arduino, data.activePath);
    this.console.updateSerialStatus(data.serial);
    this.tutorial.render(data.progress, data.activePath);
    this._syncEditorExplainer();
    if (data.progress?.activeLessonId === "step1") {
      this.renderLesson1SetupPane();
    }
    this.github.render(data.github);
    if (data.updates) {
      this.updates.setStatus(data.updates);
    }
    if (data.github?.connected) {
      this.github.refresh();
    }
  }

  _bindGlobalEvents() {
    document.getElementById("btnMissionHub").addEventListener("click", () => this.openMissionHub());
    document.getElementById("btnUpdates").addEventListener("click", () => this.updates.openCenter());

    document.querySelectorAll(".rail-btn").forEach((btn) => {
      btn.addEventListener("click", () => this.openRail(btn.dataset.panel));
    });

    document.getElementById("btnProgressPill").addEventListener("click", () => this.openRail("tutorial"));
    document.getElementById("btnToggleBottom").addEventListener("click", () => this.console.toggleDrawer());

    document.getElementById("btnSave").addEventListener("click", () => this.editor.saveActive());
    document.getElementById("btnVerify").addEventListener("click", () => this.compileActive());
    document.getElementById("btnUpload").addEventListener("click", () => this.uploadActive());
    document.getElementById("btnClearBoard").addEventListener("click", () => this.openClearBoardModal());
    document.getElementById("btnRefreshPorts").addEventListener("click", () => this.refreshPorts());

    this.boardSelect.addEventListener("change", async () => {
      await apiPost("/api/boards/select", { boardId: this.boardSelect.value });
      const data = await apiGet("/api/bootstrap");
      this.applyBootstrap(data);
    });

    this.portSelect.addEventListener("change", async () => {
      const res = await apiPost("/api/ports/select", { port: this.portSelect.value || null });
      if (this.state) {
        this.state.selectedPort = res.selectedPort;
        this.state.progress = res.progress;
      }
      this.tutorial.render(res.progress, this.state?.activePath);
      if (res.progress?.activeLessonId === "step1") {
        this.renderLesson1SetupPane();
      }
    });

    this.projectSelect.addEventListener("change", async () => {
      const res = await apiPost("/api/projects/select", { name: this.projectSelect.value });
      this.editor.clearAllTabs();
      this.renderProjects(res.projects, res.activeProject);
      const first = res.activeProject.files[0];
      if (first) await this.editor.openFile(first.path);
    });

    document.getElementById("btnNewProject").addEventListener("click", () => {
      this.showModal(
        "Create New CubeSat Sketch",
        `
        <label class="field-label">Project Name</label>
        <input id="newProjNameInput" class="text-input" placeholder="CubeSat_Experiment" />
        <div class="btn-row-wrap" style="margin-top:12px;">
          <button id="confirmCreateProjBtn" class="btn-sm accent">Create Project</button>
        </div>
        `
      );
      document.getElementById("confirmCreateProjBtn").addEventListener("click", async () => {
        const name = document.getElementById("newProjNameInput").value.trim();
        if (!name) return;
        const res = await apiPost("/api/projects/create", { name });
        this.closeModal();
        this.editor.clearAllTabs();
        this.renderProjects(res.projects, res.activeProject);
        const first = res.activeProject.files[0];
        if (first) await this.editor.openFile(first.path);
      });
    });

    document.getElementById("btnInstallAllLibs").addEventListener("click", () => {
      const ids = (this.state?.arduino?.libraries || []).map((l) => l.id);
      this.installLibraries(ids);
    });

    document.getElementById("modalCloseBtn").addEventListener("click", () => this.closeModal());

    window.addEventListener("keydown", (e) => {
      const mod = e.metaKey || e.ctrlKey;
      if (!mod) return;
      if (e.key.toLowerCase() === "s") {
        e.preventDefault();
        this.editor.saveActive();
      } else if (e.key.toLowerCase() === "r") {
        e.preventDefault();
        this.compileActive();
      } else if (e.key.toLowerCase() === "u") {
        e.preventDefault();
        this.uploadActive();
      }
    });
  }

  openRail(panelName) {
    document.querySelectorAll(".rail-btn").forEach((b) => b.classList.toggle("active", b.dataset.panel === panelName));
    document.querySelectorAll(".sidebar-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${panelName}`));
  }

  renderBoardSelect(boards, activeId) {
    this.boardSelect.innerHTML = boards
      .map((b) => `<option value="${esc(b.id)}" ${b.id === activeId ? "selected" : ""}>${esc(b.shortName || b.name)}</option>`)
      .join("");
  }

  renderPortSelect(ports, selectedPort) {
    if (!ports.length) {
      this.portSelect.innerHTML = `<option value="">No USB devices found</option>`;
      return;
    }
    const opts = [`<option value="">Select port...</option>`].concat(
      ports.map((p) => {
        const tag = p.isLikelyBoard ? " [Kit Board]" : "";
        return `<option value="${esc(p.device)}" ${p.device === selectedPort ? "selected" : ""}>${esc(p.device)}${tag}</option>`;
      })
    );
    this.portSelect.innerHTML = opts.join("");
  }

  async refreshPorts() {
    const res = await apiGet("/api/ports");
    this.renderPortSelect(res.ports, res.selectedPort);
    if (this.state) {
      this.state.driver = res.driver;
      this.renderBoardPanel(this.state.activeBoard, res.driver, this.state.arduino, this.state.activePath);
    }
  }

  renderProjects(projects, activeProject) {
    this.projectSelect.innerHTML = projects
      .map((p) => `<option value="${esc(p.name)}" ${p.active ? "selected" : ""}>${esc(p.name)}</option>`)
      .join("");

    const fwUl = document.getElementById("firmwareFileList");
    const webUl = document.getElementById("webFileList");
    fwUl.innerHTML = "";
    webUl.innerHTML = "";

    for (const f of activeProject.files || []) {
      const li = document.createElement("li");
      li.className = "file-item";
      li.innerHTML = `<span>${esc(f.name)}</span><span style="font-size:10px;color:var(--text-muted);">${f.size} B</span>`;
      li.addEventListener("click", () => {
        this._showEditorPane();
        this.editor.openFile(f.path);
      });
      if (f.kind === "web") webUl.appendChild(li);
      else fwUl.appendChild(li);
    }
  }

  renderLibraries(libraries, activePath) {
    const list = document.getElementById("libraryList");
    const runner = activePath?.runner || "arduino_cli";
    if (runner !== "arduino_cli") {
      list.innerHTML = `
        <div class="info-card">
          <h3>No Arduino Libraries Required</h3>
          <p class="panel-desc" style="margin-top:6px;">
            Your active path (<strong>${esc(activePath?.title)}</strong>) uses built-in Python/Linux modules—no external Arduino libraries needed!
          </p>
        </div>
      `;
      return;
    }

    if (!libraries.length) {
      list.innerHTML = `<p class="panel-desc">No extra vetted libraries required for this board.</p>`;
      return;
    }

    list.innerHTML = libraries
      .map(
        (lib) => `
      <div class="info-card">
        <div class="info-card-head">
          <div>
            <h3>${esc(lib.displayName)}</h3>
            <div style="font-size:11px;color:var(--text-muted);">${esc(lib.header)} &bull; ${esc(lib.category)}</div>
          </div>
          <span class="${lib.installed ? "badge-ok" : "badge-warn"}">
            ${lib.installed ? `v${esc(lib.installedVersion || "OK")}` : "Not Installed"}
          </span>
        </div>
        <p class="panel-desc" style="margin-bottom:8px;">${esc(lib.description)}</p>
        <button class="btn-sm ${lib.installed ? "" : "accent"}" data-install-lib="${esc(lib.id)}">
          ${lib.installed ? "Reinstall / Verify" : "Install Library"}
        </button>
      </div>`
      )
      .join("");

    list.querySelectorAll("[data-install-lib]").forEach((btn) => {
      btn.addEventListener("click", () => this.installLibraries([btn.dataset.installLib]));
    });
  }

  renderBoardPanel(board, driver, arduino, activePath) {
    const el = document.getElementById("panel-board");
    const hw = board.hardware || {};
    const servos = (hw.servos || []).map((s) => `<tr><td>${esc(s.name)}</td><td>GPIO ${s.pin}</td></tr>`).join("");
    const motors = (hw.motors || []).map((m) => `<tr><td>${esc(m.name)}</td><td>GPIO ${m.pinA}, ${m.pinB}</td></tr>`).join("");
    const driverSteps = (driver.instructions || []).map((s) => `<li>${esc(s)}</li>`).join("");
    const runner = activePath?.runner || "arduino_cli";

    el.innerHTML = `
      <div class="panel-header">
        <h2>Board &amp; Drivers</h2>
        <button id="btnRefreshBoardStatus" class="btn-sm">Refresh</button>
      </div>
      <p class="panel-desc">${esc(board.description)}</p>

      ${
        runner === "arduino_cli"
          ? `
      <div class="info-card">
        <div class="info-card-head">
          <h3>Board Core Toolchain</h3>
          <span class="${arduino.coreInstalled ? "badge-ok" : "badge-warn"}">
            ${arduino.coreInstalled ? "Core Ready" : "Setup Needed"}
          </span>
        </div>
        <div style="font-size:11px;color:var(--text-muted);margin-bottom:8px;">
          Board FQBN: <code>${esc(board.fqbn)}</code><br/>
          Arduino CLI: ${arduino.cliInstalled ? "Ready" : "Will auto-install"}
        </div>
        <button id="btnBoardInstallCore" class="btn-sm accent">
          ${arduino.coreInstalled ? "Verify / Update Board Core" : "Install Board Core"}
        </button>
      </div>`
          : `
      <div class="info-card">
        <div class="info-card-head">
          <h3>Runtime Mode</h3>
          <span class="badge-ok">${esc(runner)}</span>
        </div>
        <p class="panel-desc" style="margin-top:4px;">Verify checks syntax right in FSPA Dev Studio. Upload deploys to your connected ${esc(board.shortName)}.</p>
      </div>`
      }

      <div class="info-card" style="margin-top:10px;">
        <div class="info-card-head">
          <h3>Connection &amp; Drivers (${esc(driver.chip)})</h3>
          <span class="${driver.ready ? "badge-ok" : "badge-warn"}">
            ${driver.ready ? "Ready" : "Check Setup"}
          </span>
        </div>
        <ol class="lesson-steps-ol">${driverSteps}</ol>
        <a href="${esc(driver.downloadUrl)}" target="_blank" rel="noreferrer" class="btn-sm" style="display:inline-block;text-decoration:none;">
          Open Official Driver / Setup Page
        </a>
      </div>

      <div class="info-card" style="margin-top:10px;">
        <h3>${esc(board.shortName)} Pinout Reference</h3>
        <table class="pin-table">
          <thead><tr><th>Subsystem</th><th>Pin</th></tr></thead>
          <tbody>
            <tr><td>Status LEDs</td><td>GPIO ${hw.onboardLeds?.pin ?? "-"}</td></tr>
            ${servos}
            ${motors}
            <tr><td>BNO055 IMU (I2C 0x28)</td><td>SDA ${hw.i2c?.sda ?? "-"}, SCL ${hw.i2c?.scl ?? "-"}</td></tr>
          </tbody>
        </table>
      </div>
    `;

    document.getElementById("btnBoardInstallCore")?.addEventListener("click", () => this.installCore());
    document.getElementById("btnRefreshBoardStatus")?.addEventListener("click", async () => {
      const data = await apiGet("/api/bootstrap");
      this.applyBootstrap(data);
    });
  }

  async installCore() {
    this.console.switchTab("output");
    this.console.clearBuildLog("Setting up Arduino CLI & board core...");
    const res = await apiPost("/api/arduino/install-core");
    if (!res.success && res.hint) this.console.showBuildHint(res.hint);
    const data = await apiGet("/api/bootstrap");
    this.applyBootstrap(data);
  }

  async installLibraries(libIds) {
    if (!libIds.length) return;
    this.console.switchTab("output");
    this.console.clearBuildLog(`Installing vetted libraries: ${libIds.join(", ")}...`);
    await apiPost("/api/arduino/install-libraries", { libraries: libIds });
    const data = await apiGet("/api/bootstrap");
    this.applyBootstrap(data);
  }

  async loadTemplate(templateFolder) {
    const res = await apiPost("/api/templates/load", { templateFolder });
    if (this.state) this.state.activeProject = res.tree;
    this.renderProjects(this.state?.projects || [], res.tree);
    this._showEditorPane();
    await this.editor.openFile(res.openedFile, true);
    const activeLesson = (this.state?.progress?.lessons || []).find(
      (l) => l.id === this.state?.progress?.activeLessonId
    );
    if (activeLesson?.explainer?.sections?.length) {
      for (const sec of activeLesson.explainer.sections) {
        this.state.progress = await apiPost("/api/lessons/section-complete", {
          lessonId: activeLesson.id,
          sectionId: sec.id,
        });
      }
      this.tutorial.render(this.state.progress, this.state?.activePath);
    }
    this._syncEditorExplainer();
    if (templateFolder === "web_panel") {
      this.panelHost.show(true);
      this.panelHost.reload();
    }
    this.console.appendBuildLog(`Loaded template: ${templateFolder} (${res.openedFile})`);
  }

  renderLesson1SetupPane() {
    if (!this.setupPaneEl || !this.state) return;
    const board = this.state.activeBoard || {};
    const pathCfg = this.state.activePath || {};
    const runner = pathCfg.runner || "arduino_cli";
    const arduino = this.state.arduino || {};
    const driver = this.state.driver || {};
    const ports = this.state.ports || [];
    const selectedPort = this.portSelect.value || this.state.selectedPort || "";
    const step1 = (this.state.progress?.lessons || []).find((l) => l.id === "step1");
    const tasks = step1?.tasks || [];

    const coreReady = runner !== "arduino_cli" || Boolean(arduino.coreInstalled);
    const step1Complete = Boolean(step1?.completed);
    const checklistHtml = tasks
      .map(
        (t) => `
      <div class="task-item ${t.completed ? "done" : ""}" style="cursor:default;">
        <span style="font-weight:800;color:${t.completed ? "#7ee787" : "#f2cc60"};">${t.completed ? "&#10003;" : "&#9675;"}</span>
        <span>${esc(t.label)}</span>
      </div>`
      )
      .join("");

    const defaultProof = [
      runner === "arduino_cli"
        ? arduino.coreInstalled
          ? `[OK] Board core ${board.corePackage} installed${arduino.coreVersion ? ` (v${arduino.coreVersion})` : ""}`
          : `[MISSING] Board core ${board.corePackage} is not installed yet.`
        : `[OK] Runtime mode: ${runner}`,
      driver.ready
        ? `[OK] Driver check passed (${driver.chip})`
        : `[PENDING] Verify driver setup (${driver.chip})`,
      selectedPort
        ? `[OK] Selected serial port: ${selectedPort}`
        : `[PENDING] Connect your ${board.shortName} via USB and select its port in the toolbar`,
    ];
    const proofLines = this.lastProbe?.proofLines || defaultProof;

    this.setupPaneEl.innerHTML = `
      <div class="setup-proof-inner">
        <div class="info-card" style="border-color:var(--teal-dark);margin-bottom:14px;">
          <div class="info-card-head">
            <div>
              <span class="choice-family">Lesson 1 Setup &amp; Verification</span>
              <h2 style="margin:4px 0 4px;">Prepare ${esc(board.name)} (${esc(pathCfg.title)})</h2>
              <p class="panel-desc" style="margin:0;">Verify your board core, drivers, and connection here before moving on to Lesson 2 code.</p>
            </div>
            <span class="${step1?.completed ? "badge-ok" : "badge-warn"}">
              ${step1?.completed ? "Setup Complete" : `${step1?.completedCount ?? 0}/${step1?.totalCount ?? 0} Verified`}
            </span>
          </div>
        </div>

        <div class="proof-grid">
          <div class="info-card">
            <div class="info-card-head">
              <h3>1. Toolchain &amp; Board Core</h3>
              <span class="${coreReady ? "badge-ok" : "badge-warn"}">${coreReady ? "Ready" : "Required"}</span>
            </div>
            <p class="panel-desc">
              ${
                runner === "arduino_cli"
                  ? `Target Core: <code>${esc(board.corePackage)}</code><br/>Arduino CLI: ${arduino.cliInstalled ? "Installed" : "Auto-installs with core"}`
                  : `Language Runner: <code>${esc(runner)}</code> (built-in syntax verification)`
              }
            </p>
            ${
              runner === "arduino_cli"
                ? `<button id="setupBtnInstallCore" class="btn-sm ${coreReady ? "" : "accent"}">${coreReady ? "Re-verify Board Core" : "Install Board Core"}</button>`
                : ""
            }
          </div>

          <div class="info-card">
            <div class="info-card-head">
              <h3>2. Driver &amp; USB Port</h3>
              <span class="${driver.ready && selectedPort ? "badge-ok" : "badge-warn"}">
                ${driver.ready && selectedPort ? "Connected" : driver.ready ? "Driver OK" : "Action Needed"}
              </span>
            </div>
            <p class="panel-desc">
              Bridge: ${esc(driver.chip)}<br/>
              Active Port: <code>${esc(selectedPort || "None selected")}</code> (${ports.length} port${ports.length === 1 ? "" : "s"} found)
            </p>
            <div class="btn-row-wrap">
              <button id="setupBtnProbe" class="btn-sm accent">Run Connection Proof Check</button>
              <button id="setupBtnScan" class="btn-sm">Rescan Ports</button>
            </div>
          </div>
        </div>

        <div class="info-card" style="margin-bottom:14px;">
          <div class="info-card-head">
            <h3>Live Verification Proof Log</h3>
            <span style="font-size:11px;color:var(--text-muted);">Live hardware &amp; environment checks</span>
          </div>
          <div class="proof-terminal">${esc(proofLines.join("\n"))}</div>
        </div>

        <div class="info-card" style="margin-bottom:16px;">
          <div class="info-card-head">
            <h3>Lesson 1 Checklist</h3>
          </div>
          <div class="task-list">${checklistHtml}</div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
          <span style="font-size:12px;color:var(--text-muted);">
            ${step1Complete ? "All Lesson 1 checklist items complete — ready for Lesson 2!" : `Complete all ${step1?.totalCount ?? 0} Lesson 1 checklist items (${step1?.completedCount ?? 0}/${step1?.totalCount ?? 0}) to unlock Lesson 2.`}
          </span>
          <button id="setupBtnContinueL2" class="hub-btn primary" ${step1Complete ? "" : "disabled"}>
            Continue to Lesson 2 (Load First Code) &rarr;
          </button>
        </div>
      </div>
    `;

    document.getElementById("setupBtnInstallCore")?.addEventListener("click", () => this.installCore());
    document.getElementById("setupBtnScan")?.addEventListener("click", async () => {
      await this.refreshPorts();
      this.renderLesson1SetupPane();
    });
    document.getElementById("setupBtnProbe")?.addEventListener("click", async () => {
      const res = await apiPost("/api/arduino/probe", { port: this.portSelect.value || null });
      this.lastProbe = res.probe;
      this.state.driver = res.driver;
      this.state.ports = res.ports;
      this.state.progress = res.progress;
      this.renderPortSelect(res.ports, res.selectedPort);
      this.tutorial.render(res.progress, this.state.activePath);
      this.renderLesson1SetupPane();
    });
    document.getElementById("setupBtnContinueL2")?.addEventListener("click", () => {
      this.tutorial._switchLesson("step2");
    });
  }

  async compileActive() {
    await this.editor.saveAllDirty();
    this.console.switchTab("output");
    this.console.clearBuildLog("Verifying CubeSat code...");
    const verifyBtn = document.getElementById("btnVerify");
    verifyBtn.disabled = true;
    try {
      const res = await apiPost("/api/arduino/compile", { boardId: this.boardSelect.value });
      if (res.success) {
        this.console.appendBuildLog("\n[SUCCESS] Verification passed!");
      } else if (res.hint) {
        this.console.showBuildHint(res.hint);
      }
      this.tutorial.render(res.progress, this.state?.activePath);
    } catch (err) {
      this.console.appendBuildLog(`[ERROR] ${err.message}`);
    } finally {
      verifyBtn.disabled = false;
    }
  }

  async uploadActive() {
    const runner = this.state?.activePath?.runner || "arduino_cli";
    const port = this.portSelect.value || null;
    if ((runner === "arduino_cli" || runner === "micropython") && !port) {
      this.console.switchTab("output");
      this.console.showBuildHint("Select your board's USB serial port in the top toolbar before uploading.");
      return;
    }

    await this.editor.saveAllDirty();
    this.console.switchTab("output");
    this.console.clearBuildLog(`Verifying and uploading (${this.state?.activePath?.title || runner})...`);
    const uploadBtn = document.getElementById("btnUpload");
    uploadBtn.disabled = true;
    try {
      const compileRes = await apiPost("/api/arduino/compile", { boardId: this.boardSelect.value });
      if (!compileRes.success) {
        if (compileRes.hint) this.console.showBuildHint(compileRes.hint);
        this.tutorial.render(compileRes.progress, this.state?.activePath);
        return;
      }
      const upRes = await apiPost("/api/arduino/upload", { port, boardId: this.boardSelect.value });
      if (upRes.success) {
        this.console.appendBuildLog("\n[SUCCESS] Upload / deploy step complete!");
        if (port && (runner === "arduino_cli" || runner === "micropython")) {
          this.console.switchTab("serial");
          if (!this.console.connected) {
            try {
              await apiPost("/api/serial/connect", { port, baud: 115200 });
            } catch (_) {}
          }
        }
      } else if (upRes.hint) {
        this.console.showBuildHint(upRes.hint);
      }
      this.tutorial.render(upRes.progress, this.state?.activePath);
    } catch (err) {
      this.console.appendBuildLog(`[ERROR] ${err.message}`);
    } finally {
      uploadBtn.disabled = false;
    }
  }

  openClearBoardModal() {
    const port = this.portSelect.value || "";
    this.showModal(
      "Clear Board Hardware & Previous Program",
      `
      <p class="panel-desc">
        <strong>Why did my LEDs stay lit?</strong> Onboard WS2812B RGB LEDs store their last color in internal hardware memory while USB power is connected, even after uploading a new lesson that doesn't control GPIO 16.
      </p>
      <div class="card-list">
        <div class="info-card">
          <h3>Turn Off LEDs &amp; Stop Motors (Safe Idle)</h3>
          <p class="panel-desc" style="margin:6px 0 10px;">
            Flashes a minimal Safe-Idle reset onto <code>${esc(port || "selected port")}</code> that clears all 4 RGB LEDs and sets motors M1–M3 to STOP.
          </p>
          <button id="btnRunSafeIdle" class="btn-sm accent">Turn Off LEDs &amp; Stop Motors</button>
        </div>
        <div class="info-card">
          <h3>Dump Previous Program (Clear LEDs + Erase Flash)</h3>
          <p class="panel-desc" style="margin:6px 0 10px;">
            Turns off LEDs/motors AND runs <code>esptool erase-flash</code> to wipe the chip's flash memory completely blank before starting the next lesson.
          </p>
          <button id="btnRunEraseFlash" class="btn-sm danger">Clear LEDs &amp; Erase Flash</button>
        </div>
      </div>
      `
    );

    document.getElementById("btnRunSafeIdle")?.addEventListener("click", () => {
      this.closeModal();
      this.clearBoard(false);
    });
    document.getElementById("btnRunEraseFlash")?.addEventListener("click", () => {
      this.closeModal();
      this.clearBoard(true);
    });
  }

  async clearBoard(eraseFlash = false) {
    const port = this.portSelect.value || null;
    if (!port) {
      this.console.switchTab("output");
      this.console.showBuildHint("Select your board's USB serial port in the top toolbar before clearing the board.");
      return;
    }

    this.console.switchTab("output");
    this.console.clearBuildLog(
      eraseFlash
        ? `Clearing LEDs/motors and erasing flash on ${port}...`
        : `Resetting board LEDs and motors to Safe Idle on ${port}...`
    );
    const btn = document.getElementById("btnClearBoard");
    btn.disabled = true;
    try {
      const res = await apiPost("/api/arduino/clear-board", {
        port,
        boardId: this.boardSelect.value,
        eraseFlash,
      });
      if (!res.success && res.hint) {
        this.console.showBuildHint(res.hint);
      }
    } catch (err) {
      this.console.appendBuildLog(`[ERROR] ${err.message}`);
    } finally {
      btn.disabled = false;
    }
  }

  showModal(title, html) {
    document.getElementById("modalTitle").textContent = title;
    document.getElementById("modalBody").innerHTML = html;
    document.getElementById("modalBackdrop").classList.remove("hidden");
  }

  closeModal() {
    document.getElementById("modalBackdrop").classList.add("hidden");
  }
}

const studio = new StudioApp();
studio.init();
