// Guided Tutorial & Student Progress Tracker UI

import { apiGet, apiPost } from "./api.js";

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export class TutorialController {
  constructor(actions) {
    this.actions = actions;
    this.container = document.getElementById("panel-tutorial");
    this.progressData = null;
    this.activePath = null;
  }

  render(progressData, activePath = this.activePath) {
    this.progressData = progressData;
    this.activePath = activePath;
    const toolbarText = document.getElementById("toolbarProgressText");
    if (toolbarText) {
      toolbarText.textContent = `Mission: ${progressData.percent}% (${progressData.completedTasks}/${progressData.totalTasks})`;
    }

    const lessons = progressData.lessons || [];
    const activeLesson = lessons.find((l) => l.id === progressData.activeLessonId) || lessons[0];
    if (!activeLesson) return;

    const pillsHtml = lessons
      .map((l) => {
        const unlocked = l.unlocked !== false;
        const cls = [
          "lesson-pill",
          l.id === activeLesson.id ? "active" : "",
          l.completed ? "done" : "",
          !unlocked ? "locked" : "",
        ].join(" ");
        const suffix = l.completed ? " ✓" : !unlocked ? " 🔒" : "";
        return `<button class="${cls}" data-lesson="${l.id}" title="Lesson ${l.number}: ${esc(l.title)}${unlocked ? "" : " (Complete previous checklist first)"}">L${l.number}${suffix}</button>`;
      })
      .join("");

    const conceptsHtml = (activeLesson.concepts || [])
      .map((c) => `<span class="chip">${esc(c)}</span>`)
      .join("");

    const instructionsHtml = (activeLesson.instructions || [])
      .map((step) => `<li>${esc(step)}</li>`)
      .join("");

    const tasksHtml = (activeLesson.tasks || [])
      .map((t) => {
        if (t.autoCheck === "manual") {
          return `
            <label class="task-item ${t.completed ? "done" : ""}">
              <input type="checkbox" data-task-id="${t.id}" ${t.completed ? "checked" : ""} />
              <span>${esc(t.label)}</span>
            </label>`;
        }
        return `
          <div class="task-item auto-task ${t.completed ? "done" : ""}" title="Automatically verified when completed">
            <span style="font-weight:800;color:${t.completed ? "#7ee787" : "#f2cc60"};">${t.completed ? "&#10003;" : "&#9675;"}</span>
            <span>${esc(t.label)}</span>
            <span class="auto-pill">Auto</span>
          </div>`;
      })
      .join("");

    const sections = activeLesson.explainer?.sections || [];
    const doneSet = new Set(activeLesson.completedSections || []);
    const activeSec = sections.find((s) => !doneSet.has(s.id)) || null;
    const walkthroughHtml = sections.length
      ? `
      <div class="info-card" style="margin-top:10px;border-color:${activeSec ? "var(--teal)" : "rgba(46,160,67,0.6)"};">
        <div class="info-card-head">
          <h3>Interactive Code Walkthrough</h3>
          <span class="${activeSec ? "badge-warn" : "badge-ok"}">
            ${doneSet.size}/${sections.length} Added
          </span>
        </div>
        <p class="panel-desc" style="margin-bottom:8px;">
          ${
            activeSec
              ? "Click the highlighted comment line in the editor to insert the next section of code:"
              : "All sections inserted! Click Verify and Upload to test your CubeSat code."
          }
        </p>
        ${sections
          .map((sec) => {
            const isDone = doneSet.has(sec.id);
            const isActive = activeSec && activeSec.id === sec.id;
            return `
              <div class="section-step-row ${isDone ? "done" : isActive ? "active" : ""}">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <strong>${isDone ? "✓ " : isActive ? "▶ " : ""}${esc(sec.id)} ${esc(sec.title)}</strong>
                  ${isActive ? `<button class="btn-sm accent" data-focus-marker="${esc(sec.marker)}">Find Spot</button>` : ""}
                </div>
                ${
                  isActive
                    ? `
                  <div style="color:var(--text-muted);margin-top:4px;line-height:1.4;">${esc(sec.explanation)}</div>
                  <code class="marker-chip">Click in editor: ${esc(sec.marker.trim())}</code>
                `
                    : ""
                }
              </div>`;
          })
          .join("")}
        <div class="btn-row-wrap">
          <button class="btn-sm" id="tutBtnResetScaffold">Start Lesson Fresh (Clear Code)</button>
          <button class="btn-sm" id="tutBtnClearBoard">Clear Board LEDs / Flash</button>
        </div>
      </div>`
      : "";

    const reqLibs = activeLesson.requiredLibraries || [];
    const needsLibs = reqLibs.length > 0 && !activeLesson.libsReady;

    let actionBtns = "";
    const runner = this.activePath?.runner || "arduino_cli";
    if (activeLesson.id === "step1") {
      actionBtns = `
        ${runner === "arduino_cli" ? `<button class="btn-sm accent" id="tutBtnInstallCore">Install Board Core</button>` : ""}
        <button class="btn-sm ${runner === "arduino_cli" ? "" : "accent"}" id="tutBtnOpenBoard">Board &amp; Drivers Guide</button>
      `;
    } else if (activeLesson.templateFolder === "web_panel") {
      actionBtns = `
        <button class="btn-sm accent" id="tutBtnOpenWebPanel">Open Web Control Panel</button>
        <button class="btn-sm" id="tutBtnEditWebUi">Edit web/index.html</button>
        <button class="btn-sm" id="tutBtnResetWebTpl">Reset Web UI Template</button>
      `;
    } else if (activeLesson.templateFolder) {
      actionBtns = `
        ${needsLibs ? `<button class="btn-sm accent" id="tutBtnInstallLibs">Install Required Libraries</button>` : ""}
        <button class="btn-sm" id="tutBtnLoadTemplate" title="Load complete solution instead of step-by-step">Load Complete Code</button>
      `;
    }

    const idx = lessons.findIndex((l) => l.id === activeLesson.id);
    const prevLesson = idx > 0 ? lessons[idx - 1] : null;
    const nextLesson = idx < lessons.length - 1 ? lessons[idx + 1] : null;

    this.container.innerHTML = `
      <div class="panel-header">
        <h2>CubeSat Tutorial</h2>
        <div style="display:flex;gap:4px;">
          <button class="btn-sm" id="tutBtnSwitchPath" title="Return to Mission Hub / Change Path">Path</button>
          <button class="btn-sm" id="tutBtnExport">Export</button>
        </div>
      </div>

      <div class="student-bar">
        <input id="studentNameInput" class="text-input" value="${esc(progressData.studentName)}" placeholder="Student Name" />
        <button id="tutBtnSaveName" class="btn-sm">Save</button>
      </div>

      <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--text-muted)">
        <span>Overall Training Progress</span>
        <strong>${progressData.completedTasks}/${progressData.totalTasks} (${progressData.percent}%)</strong>
      </div>
      <div class="progress-track">
        <div class="progress-fill" style="width:${progressData.percent}%"></div>
      </div>

      <div class="lesson-pills">${pillsHtml}</div>

      <div id="tutGateAlert" class="hint-banner hidden" style="border-radius:6px;margin-bottom:10px;"></div>

      <div class="info-card">
        <div class="info-card-head">
          <h3>Lesson ${activeLesson.number}: ${esc(activeLesson.title)}</h3>
          <span class="${activeLesson.completed ? "badge-ok" : "badge-warn"}">
            ${activeLesson.completed ? "Completed" : `${activeLesson.completedCount}/${activeLesson.totalCount}`}
          </span>
        </div>
        <p class="panel-desc" style="margin-bottom:8px;">${esc(activeLesson.summary)}</p>
        <div class="concept-chips">${conceptsHtml}</div>
        <div class="section-caption">Mission Steps</div>
        <ol class="lesson-steps-ol">${instructionsHtml}</ol>
        <div class="btn-row-wrap">${actionBtns}</div>
      </div>

      ${walkthroughHtml}

      <div class="info-card" style="margin-top:10px;">
        <div class="info-card-head">
          <h3>Completion Checklist</h3>
          <span style="font-size:11px;color:var(--text-muted);">${esc(activeLesson.duration)}</span>
        </div>
        <div class="task-list">${tasksHtml}</div>
      </div>

      <div class="btn-row-wrap" style="justify-content:space-between;margin-top:12px;">
        <button class="btn-sm" id="tutBtnPrev" ${prevLesson ? "" : "disabled"}>&larr; Previous</button>
        <button class="btn-sm" id="tutBtnResetProgress" title="Reset progress">Reset</button>
        <button class="btn-sm accent" id="tutBtnNext" ${nextLesson && activeLesson.completed ? "" : "disabled"} title="${nextLesson && !activeLesson.completed ? "Complete all checklist items above to unlock next lesson" : ""}">Next Lesson &rarr;</button>
      </div>
      ${
        nextLesson && !activeLesson.completed
          ? `<div style="font-size:11px;color:var(--text-muted);text-align:right;margin-top:6px;">Complete all ${activeLesson.totalCount} checklist items above to unlock Lesson ${nextLesson.number}.</div>`
          : ""
      }
    `;

    this._bindEvents(activeLesson, prevLesson, nextLesson);
  }

  _canOpenLesson(lessonId) {
    const lessons = this.progressData?.lessons || [];
    const target = lessons.find((l) => l.id === lessonId);
    if (!target) return false;
    return target.unlocked !== false;
  }

  async _switchLesson(lessonId) {
    if (!this._canOpenLesson(lessonId)) {
      const lessons = this.progressData?.lessons || [];
      const firstIncomplete = lessons.find((l) => !l.completed);
      const alertEl = document.getElementById("tutGateAlert");
      if (alertEl) {
        alertEl.textContent = firstIncomplete
          ? `Complete all checklist items in Lesson ${firstIncomplete.number} (${firstIncomplete.completedCount}/${firstIncomplete.totalCount}) before unlocking later lessons.`
          : "Complete the current lesson checklist first.";
        alertEl.classList.remove("hidden");
      }
      return;
    }
    const updated = await apiPost("/api/progress/lesson", { lessonId });
    this.render(updated);
    if (this.actions.onLessonChange) {
      await this.actions.onLessonChange(lessonId, updated);
    }
  }

  _bindEvents(activeLesson, prevLesson, nextLesson) {
    this.container.querySelectorAll("[data-lesson]").forEach((btn) => {
      btn.addEventListener("click", () => this._switchLesson(btn.dataset.lesson));
    });

    this.container.querySelectorAll("[data-task-id]").forEach((chk) => {
      chk.addEventListener("change", async () => {
        const updated = await apiPost("/api/progress/task", {
          taskId: chk.dataset.taskId,
          completed: chk.checked,
        });
        this.render(updated);
        if (this.actions.onProgressChanged) this.actions.onProgressChanged(updated);
      });
    });

    document.getElementById("tutBtnSaveName")?.addEventListener("click", async () => {
      const name = document.getElementById("studentNameInput").value;
      const updated = await apiPost("/api/progress/student", { name });
      this.render(updated);
    });

    document.getElementById("tutBtnInstallCore")?.addEventListener("click", () => this.actions.installCore());
    document.getElementById("tutBtnOpenBoard")?.addEventListener("click", () => this.actions.openRail("board"));
    document.getElementById("tutBtnInstallLibs")?.addEventListener("click", () =>
      this.actions.installLibraries(activeLesson.requiredLibraries || [])
    );
    document.getElementById("tutBtnLoadTemplate")?.addEventListener("click", () =>
      this.actions.loadTemplate(activeLesson.templateFolder)
    );
    document.getElementById("tutBtnOpenWebPanel")?.addEventListener("click", () =>
      this.actions.openWebPanel()
    );
    document.getElementById("tutBtnEditWebUi")?.addEventListener("click", () =>
      this.actions.openFile("web/index.html")
    );
    document.getElementById("tutBtnResetWebTpl")?.addEventListener("click", () =>
      this.actions.loadTemplate("web_panel")
    );
    document.getElementById("tutBtnResetScaffold")?.addEventListener("click", () =>
      this.actions.resetLessonScaffold && this.actions.resetLessonScaffold(activeLesson.id)
    );
    document.getElementById("tutBtnClearBoard")?.addEventListener("click", () =>
      this.actions.openClearBoardModal && this.actions.openClearBoardModal()
    );
    this.container.querySelectorAll("[data-focus-marker]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (this.actions.focusMarker) this.actions.focusMarker(btn.dataset.focusMarker);
      });
    });

    if (prevLesson) {
      document.getElementById("tutBtnPrev")?.addEventListener("click", () => this._switchLesson(prevLesson.id));
    }
    if (nextLesson) {
      document.getElementById("tutBtnNext")?.addEventListener("click", () => this._switchLesson(nextLesson.id));
    }

    document.getElementById("tutBtnResetProgress")?.addEventListener("click", async () => {
      const updated = await apiPost("/api/progress/reset");
      this.render(updated);
    });

    document.getElementById("tutBtnSwitchPath")?.addEventListener("click", () => {
      if (this.actions.openMissionHub) this.actions.openMissionHub();
    });

    document.getElementById("tutBtnExport")?.addEventListener("click", async () => {
      const res = await fetch("/api/progress/export");
      const md = await res.text();
      this.actions.showModal(
        "Student Progress Report",
        `<p class="panel-desc">Share or save this report to document CubeSat training milestones:</p>
         <textarea class="text-input" style="height:260px;font-family:var(--font-mono);">${esc(md)}</textarea>`
      );
    });
  }

  async refresh() {
    const updated = await apiGet("/api/progress");
    this.render(updated);
  }
}
