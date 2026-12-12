// Decoupled App & Lesson Plans Update Center Modal Controller

import { apiGet, apiPost } from "./api.js";

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export class UpdatesController {
  constructor({ showModal, onLessonsApplied }) {
    this.showModal = showModal;
    this.onLessonsApplied = onLessonsApplied;
    this.status = null;
    this.lastCheck = null;
  }

  setStatus(statusData) {
    this.status = statusData;
    this._updateBadges();
  }

  _updateBadges() {
    const appVer = this.status?.appVersion || "0.1.0";
    const curVer = this.status?.curriculumVersion || "1.0.0";
    const appAvail = Boolean(this.lastCheck?.app?.updateAvailable);
    const lesAvail = Boolean(this.lastCheck?.lessons?.updateAvailable);
    const upgradeBlocked = this.lastCheck?.lessons?.status === "app_upgrade_required";

    const label = appAvail || lesAvail || upgradeBlocked
      ? `Updates Available (v${appVer})`
      : `v${appVer} • Lessons v${curVer}`;

    const tb = document.getElementById("btnUpdatesText");
    if (tb) tb.textContent = label;
    const hub = document.getElementById("hubBtnUpdates");
    if (hub) {
      hub.textContent = label;
      hub.classList.toggle("primary", appAvail || lesAvail);
    }
  }

  async checkSilently() {
    const cfg = this.status?.config;
    if (!cfg?.autoCheckOnStartup) return;
    const appRepo = cfg.appRepo || "";
    const lesRepo = cfg.lessonsRepo || "";
    if (appRepo.includes("YOUR_GITHUB_USERNAME") && lesRepo.includes("YOUR_GITHUB_USERNAME")) {
      return;
    }
    try {
      this.lastCheck = await apiGet("/api/updates/check");
      this.status = this.lastCheck.status;
      this._updateBadges();
    } catch (_) {}
  }

  async openCenter() {
    this.showModal("Application & Lesson Plan Updates", `<p class="panel-desc">Checking for updates...</p>`);
    try {
      this.lastCheck = await apiGet("/api/updates/check");
      this.status = this.lastCheck.status;
      this._updateBadges();
    } catch (err) {
      this.status = await apiGet("/api/updates/status").catch(() => this.status);
    }
    this._renderModal();
  }

  _renderModal() {
    const st = this.status || {};
    const cfg = st.config || {};
    const appRes = this.lastCheck?.app || {};
    const lesRes = this.lastCheck?.lessons || {};

    const dmgAsset = (appRes.assets || []).find((a) => String(a.name || "").endsWith(".dmg"));
    const winAsset = (appRes.assets || []).find((a) => /\.(exe|zip)$/i.test(String(a.name || "")));

    const lesBadge =
      lesRes.status === "app_upgrade_required"
        ? `<span class="badge-warn" style="color:#ffa198;border-color:var(--danger);">App Upgrade Required</span>`
        : lesRes.updateAvailable
          ? `<span class="badge-ok">Update v${esc(lesRes.latestVersion)} Ready</span>`
          : `<span class="badge-ok">${esc(lesRes.status || "Checked")}</span>`;

    const html = `
      <div class="card-list">
        <div class="info-card">
          <div class="info-card-head">
            <div>
              <h3>Application Version: v${esc(st.appVersion || "0.1.0")}</h3>
              <div style="font-size:11px;color:var(--text-muted);">Source: GitHub Releases (${esc(cfg.appRepo)})</div>
            </div>
            <span class="${appRes.updateAvailable ? "badge-warn" : "badge-ok"}">
              ${appRes.updateAvailable ? `v${esc(appRes.latestVersion)} Available` : "Current"}
            </span>
          </div>
          <p class="panel-desc" style="margin:6px 0;">${esc(appRes.message || "Click Check Now to query GitHub Releases.")}</p>
          <div class="btn-row-wrap">
            ${dmgAsset ? `<a href="${esc(dmgAsset.url)}" target="_blank" rel="noreferrer" class="btn-sm accent" style="text-decoration:none;">Download macOS .dmg</a>` : ""}
            ${winAsset ? `<a href="${esc(winAsset.url)}" target="_blank" rel="noreferrer" class="btn-sm accent" style="text-decoration:none;">Download Windows</a>` : ""}
            ${appRes.releaseUrl ? `<a href="${esc(appRes.releaseUrl)}" target="_blank" rel="noreferrer" class="btn-sm" style="text-decoration:none;">View Release on GitHub</a>` : ""}
          </div>
        </div>

        <div class="info-card">
          <div class="info-card-head">
            <div>
              <h3>Lesson Plans: v${esc(st.curriculumVersion || "1.0.0")}</h3>
              <div style="font-size:11px;color:var(--text-muted);">
                Active Source: <strong>${esc(st.curriculumSource || "bundled")}</strong> &bull; Min App: v${esc(st.minAppVersion || "0.1.0")}
              </div>
            </div>
            ${lesBadge}
          </div>
          <p class="panel-desc" style="margin:6px 0;">${esc(lesRes.message || "Lesson plans update independently from the application and verify app compatibility before installing.")}</p>
          ${
            lesRes.status === "app_upgrade_required"
              ? `<div class="hint-banner" style="border-radius:6px;margin-bottom:8px;">${esc(lesRes.message)}</div>`
              : ""
          }
          <div class="btn-row-wrap">
            <button id="updInstallLessonsBtn" class="btn-sm accent" ${lesRes.status === "app_upgrade_required" || !lesRes.updateAvailable ? "disabled" : ""}>
              Install Lesson Update
            </button>
            ${
              st.curriculumSource === "updated"
                ? `<button id="updRestoreBundledBtn" class="btn-sm">Restore Bundled Lessons</button>`
                : ""
            }
            <button id="updCheckNowBtn" class="btn-sm">Re-check Now</button>
          </div>
        </div>

        <div class="info-card">
          <h3>Update Repositories (Separated App &amp; Lessons)</h3>
          <label class="field-label" style="margin-top:8px;">App Releases Repo (owner/repo)</label>
          <input id="updAppRepo" class="text-input" value="${esc(cfg.appRepo || "")}" placeholder="username/fspa-dev-studio" />
          <label class="field-label" style="margin-top:8px;">Lesson Plans Repo (owner/repo)</label>
          <input id="updLessonsRepo" class="text-input" value="${esc(cfg.lessonsRepo || "")}" placeholder="username/fspa-cubesat-lessons" />
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px;">
            <div>
              <label class="field-label">Branch</label>
              <input id="updLessonsBranch" class="text-input" value="${esc(cfg.lessonsBranch || "main")}" />
            </div>
            <div>
              <label class="field-label">Manifest Subpath (optional)</label>
              <input id="updLessonsSubpath" class="text-input" value="${esc(cfg.lessonsSubpath ?? "curriculum")}" placeholder="curriculum or blank" />
            </div>
          </div>
          <label class="inline-check" style="margin-top:8px;">
            <input type="checkbox" id="updAutoCheck" ${cfg.autoCheckOnStartup ? "checked" : ""} /> Check for updates automatically on launch
          </label>
          <div class="btn-row-wrap">
            <button id="updSaveConfigBtn" class="btn-sm">Save &amp; Check Updates</button>
          </div>
          <div id="updFeedback" style="font-size:11px;color:#7ee787;margin-top:6px;"></div>
        </div>
      </div>
    `;

    this.showModal("Application & Lesson Plan Updates", html);

    document.getElementById("updCheckNowBtn")?.addEventListener("click", () => this.openCenter());

    document.getElementById("updSaveConfigBtn")?.addEventListener("click", async () => {
      await apiPost("/api/updates/config", {
        appRepo: document.getElementById("updAppRepo").value,
        lessonsRepo: document.getElementById("updLessonsRepo").value,
        lessonsBranch: document.getElementById("updLessonsBranch").value,
        lessonsSubpath: document.getElementById("updLessonsSubpath").value,
        autoCheckOnStartup: document.getElementById("updAutoCheck").checked,
      });
      await this.openCenter();
    });

    document.getElementById("updInstallLessonsBtn")?.addEventListener("click", async () => {
      const fb = document.getElementById("updFeedback");
      if (fb) fb.textContent = "Downloading and verifying lesson pack...";
      try {
        const res = await apiPost("/api/updates/lessons/install");
        this.status = res.status;
        this.lastCheck = await apiGet("/api/updates/check");
        this._updateBadges();
        if (this.onLessonsApplied) await this.onLessonsApplied(res.progress);
        this._renderModal();
      } catch (err) {
        if (fb) {
          fb.style.color = "var(--danger)";
          fb.textContent = err.message;
        }
      }
    });

    document.getElementById("updRestoreBundledBtn")?.addEventListener("click", async () => {
      const res = await apiPost("/api/updates/lessons/restore");
      this.status = res.status;
      this.lastCheck = null;
      this._updateBadges();
      if (this.onLessonsApplied) await this.onLessonsApplied(res.progress);
      this._renderModal();
    });
  }
}
