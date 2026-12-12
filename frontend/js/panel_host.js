// Hosts the student's Local Satellite Web Control Panel inside the IDE

import { apiGet, apiPost } from "./api.js";

export class WebPanelHostController {
  constructor(onProgressUpdated) {
    this.onProgressUpdated = onProgressUpdated;
    this.paneEl = document.getElementById("webPanelPane");
    this.frameEl = document.getElementById("webPanelFrame");
    this.hostInput = document.getElementById("espHostInput");
    this.ipBanner = document.getElementById("detectedIpBanner");
    this.toggleBtn = document.getElementById("btnToggleWebPanel");
    this.visible = false;
    this.loaded = false;

    this._bindEvents();
  }

  _bindEvents() {
    this.toggleBtn.addEventListener("click", () => this.toggle());

    document.getElementById("btnConnectPanel").addEventListener("click", async () => {
      const host = this.hostInput.value.trim() || "mysatellite.local";
      this.loadPanel(host);
      try {
        const updated = await apiPost("/api/progress/panel-connected", { connected: true, target: host });
        if (this.onProgressUpdated) this.onProgressUpdated(updated);
      } catch (_) {}
    });

    document.getElementById("btnReloadPanel").addEventListener("click", () => {
      this.reload();
    });

    document.getElementById("btnResolveMdns").addEventListener("click", async () => {
      const host = this.hostInput.value.trim() || "mysatellite.local";
      try {
        const res = await apiGet(`/api/mdns/resolve?host=${encodeURIComponent(host)}`);
        if (res.resolved && res.ip) {
          this.showDetectedIp(res.ip, `Resolved ${host} -> ${res.ip}`);
          this.hostInput.value = res.ip;
          this.loadPanel(res.ip);
        } else {
          this.showDetectedIp(null, `Could not resolve ${host} yet. Check Serial Monitor for IP address.`);
        }
      } catch (_) {}
    });
  }

  show(visible = true) {
    this.visible = visible;
    this.paneEl.classList.toggle("hidden", !visible);
    this.toggleBtn.classList.toggle("active", visible);
    if (visible && !this.loaded) {
      this.loadPanel(this.hostInput.value.trim() || "mysatellite.local");
    }
  }

  toggle() {
    this.show(!this.visible);
  }

  loadPanel(targetHost) {
    const target = encodeURIComponent(targetHost || "mysatellite.local");
    const bust = Date.now();
    this.frameEl.src = `/web-panel/index.html?target=${target}&v=${bust}`;
    this.loaded = true;
  }

  reload() {
    if (!this.visible) return;
    this.loadPanel(this.hostInput.value.trim() || "mysatellite.local");
  }

  showDetectedIp(ip, customMsg = null) {
    this.ipBanner.classList.remove("hidden");
    if (ip) {
      this.ipBanner.innerHTML = `
        <span>${customMsg || `ESP32 Wi-Fi IP detected: <strong>${ip}</strong>`}</span>
        <button class="btn-sm accent" id="btnUseDetectedIp">Connect Panel to ${ip}</button>
      `;
      document.getElementById("btnUseDetectedIp").addEventListener("click", async () => {
        this.hostInput.value = ip;
        this.show(true);
        this.loadPanel(ip);
        const updated = await apiPost("/api/progress/panel-connected", { connected: true, target: ip });
        if (this.onProgressUpdated) this.onProgressUpdated(updated);
      });
    } else {
      this.ipBanner.innerHTML = `<span>${customMsg}</span>`;
    }
  }
}
