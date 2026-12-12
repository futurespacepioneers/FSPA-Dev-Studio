// Optional GitHub Account Connection & CubeSat Project Sync

import { apiGet, apiPost } from "./api.js";

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export class GitHubController {
  constructor(logFn) {
    this.log = logFn;
    this.container = document.getElementById("panel-github");
    this.statusData = null;
    this.repos = [];
  }

  async refresh() {
    this.statusData = await apiGet("/api/github/status");
    if (this.statusData.connected) {
      try {
        const res = await apiGet("/api/github/repos");
        this.repos = res.repos || [];
      } catch (_) {
        this.repos = [];
      }
    }
    this.render();
  }

  render(statusData = this.statusData) {
    this.statusData = statusData;
    if (!statusData) return;

    if (!statusData.connected) {
      this.container.innerHTML = `
        <div class="panel-header">
          <h2>GitHub Sync (Optional)</h2>
        </div>
        <p class="panel-desc">
          Connect a GitHub account to back up your CubeSat firmware, local web dashboard, and progress report to a repository.
        </p>

        <div class="info-card">
          <h3>Connect with Personal Access Token</h3>
          <p class="panel-desc" style="margin-top:6px;">
            Create a GitHub token with <code>repo</code> scope (or fine-grained contents write access) and paste it below.
          </p>
          <input id="ghTokenInput" type="password" class="text-input" placeholder="ghp_... or github_pat_..." />
          <div class="btn-row-wrap">
            <button id="ghBtnConnectToken" class="btn-sm accent">Connect GitHub</button>
          </div>
          <div id="ghAuthError" style="color:var(--danger);font-size:11px;margin-top:6px;"></div>
        </div>

        <div class="info-card" style="margin-top:10px;">
          <h3>OAuth Device Flow (Classroom App)</h3>
          <p class="panel-desc" style="margin-top:6px;">
            If your instructor gave you an FSPA GitHub OAuth Client ID, enter it below to sign in via browser code.
          </p>
          <input id="ghClientIdInput" type="text" class="text-input" placeholder="GitHub OAuth Client ID" />
          <div class="btn-row-wrap">
            <button id="ghBtnDeviceStart" class="btn-sm">Start Browser Sign-In</button>
          </div>
          <div id="ghDeviceStatus" style="font-size:12px;margin-top:6px;color:var(--text-muted);"></div>
        </div>
      `;

      document.getElementById("ghBtnConnectToken")?.addEventListener("click", async () => {
        const token = document.getElementById("ghTokenInput").value;
        const errEl = document.getElementById("ghAuthError");
        errEl.textContent = "";
        try {
          await apiPost("/api/github/connect-token", { token });
          await this.refresh();
          this.log("Connected GitHub account successfully.");
        } catch (err) {
          errEl.textContent = err.message;
        }
      });

      document.getElementById("ghBtnDeviceStart")?.addEventListener("click", async () => {
        const clientId = document.getElementById("ghClientIdInput").value;
        const box = document.getElementById("ghDeviceStatus");
        try {
          const flow = await apiPost("/api/github/device-start", { clientId });
          box.innerHTML = `Open <strong>${esc(flow.verification_uri)}</strong> and enter code: <strong style="color:var(--teal-bright);">${esc(flow.user_code)}</strong>`;
          const timer = setInterval(async () => {
            try {
              const poll = await apiPost("/api/github/device-poll", {
                deviceCode: flow.device_code,
                clientId: flow.client_id,
              });
              if (poll.status === "authorized") {
                clearInterval(timer);
                await this.refresh();
              }
            } catch (_) {
              clearInterval(timer);
            }
          }, (flow.interval || 5) * 1000);
        } catch (err) {
          box.textContent = err.message;
        }
      });
      return;
    }

    const user = statusData.user || {};
    const repoOptions = this.repos
      .map(
        (r) =>
          `<option value="${esc(r.fullName)}" ${r.fullName === statusData.lastRepo ? "selected" : ""}>${esc(r.fullName)}</option>`
      )
      .join("");

    this.container.innerHTML = `
      <div class="panel-header">
        <h2>GitHub Sync</h2>
        <button id="ghBtnDisconnect" class="btn-sm danger">Disconnect</button>
      </div>

      <div class="info-card" style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
        ${user.avatarUrl ? `<img src="${esc(user.avatarUrl)}" alt="" style="width:36px;height:36px;border-radius:50%;" />` : ""}
        <div>
          <div style="font-weight:700;">${esc(user.name)}</div>
          <div style="font-size:11px;color:var(--text-muted);">@${esc(user.login)}</div>
        </div>
      </div>

      <div class="info-card">
        <h3>Push Active CubeSat Project</h3>
        <label class="field-label" style="margin-top:8px;">Target Repository</label>
        <select id="ghRepoSelect" class="full-select">
          ${repoOptions || '<option value="">No repositories loaded</option>'}
        </select>

        <label class="field-label" style="margin-top:8px;">Commit Message</label>
        <input id="ghCommitMsg" class="text-input" value="Update CubeSat mission code from FSPA Dev Studio" />

        <div class="btn-row-wrap">
          <button id="ghBtnPush" class="btn-sm accent">Push Sketch, Web UI &amp; Progress</button>
        </div>
        <div id="ghPushResult" style="font-size:11px;margin-top:8px;color:#7ee787;"></div>
      </div>

      <div class="info-card" style="margin-top:10px;">
        <h3>Create New CubeSat Repo</h3>
        <input id="ghNewRepoName" class="text-input" value="fspa-cubesat-mission" style="margin-top:6px;" />
        <label class="inline-check" style="margin-top:6px;">
          <input type="checkbox" id="ghNewRepoPrivate" /> Private repository
        </label>
        <div class="btn-row-wrap">
          <button id="ghBtnCreateRepo" class="btn-sm">Create Repository</button>
        </div>
      </div>
    `;

    document.getElementById("ghBtnDisconnect")?.addEventListener("click", async () => {
      const res = await apiPost("/api/github/disconnect");
      this.repos = [];
      this.render(res);
    });

    document.getElementById("ghBtnCreateRepo")?.addEventListener("click", async () => {
      const name = document.getElementById("ghNewRepoName").value;
      const isPriv = document.getElementById("ghNewRepoPrivate").checked;
      try {
        await apiPost("/api/github/create-repo", { name, private: isPriv });
        await this.refresh();
      } catch (err) {
        document.getElementById("ghPushResult").textContent = err.message;
      }
    });

    document.getElementById("ghBtnPush")?.addEventListener("click", async () => {
      const repoFullName = document.getElementById("ghRepoSelect").value;
      const commitMessage = document.getElementById("ghCommitMsg").value;
      const outEl = document.getElementById("ghPushResult");
      if (!repoFullName) {
        outEl.textContent = "Create or select a repository first.";
        return;
      }
      outEl.textContent = "Pushing files to GitHub...";
      try {
        const res = await apiPost("/api/github/push", { repoFullName, commitMessage });
        outEl.textContent = `Pushed ${res.pushedFiles.length} files to ${res.repo}`;
        this.log(`GitHub sync complete: ${res.url}`);
      } catch (err) {
        outEl.textContent = err.message;
      }
    });
  }
}
