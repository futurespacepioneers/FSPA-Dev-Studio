// Bottom drawer controller for Output Console & USB Serial Monitor

import { apiPost } from "./api.js";

export class ConsoleController {
  constructor(getSelectedPort) {
    this.getSelectedPort = getSelectedPort;
    this.drawerEl = document.getElementById("bottomDrawer");
    this.buildLogEl = document.getElementById("buildOutputLog");
    this.hintBannerEl = document.getElementById("buildHintBanner");
    this.serialLogEl = document.getElementById("serialOutputLog");
    this.serialBadgeEl = document.getElementById("serialStatusBadge");
    this.serialToggleBtn = document.getElementById("btnSerialToggle");
    this.baudSelect = document.getElementById("serialBaudSelect");
    this.sendInput = document.getElementById("serialSendInput");
    this.lineEndingSelect = document.getElementById("serialLineEnding");
    this.autoScrollChk = document.getElementById("chkAutoScroll");
    this.activeTab = "output";
    this.connected = false;

    this._bindEvents();
  }

  _bindEvents() {
    document.querySelectorAll(".drawer-tab").forEach((btn) => {
      btn.addEventListener("click", () => this.switchTab(btn.dataset.drawer));
    });

    document.getElementById("btnClearConsole").addEventListener("click", () => {
      if (this.activeTab === "output") {
        this.buildLogEl.textContent = "";
        this.hideBuildHint();
      } else {
        this.serialLogEl.textContent = "";
      }
    });

    this.serialToggleBtn.addEventListener("click", async () => {
      if (this.connected) {
        await apiPost("/api/serial/disconnect");
      } else {
        const port = this.getSelectedPort();
        if (!port) {
          this.appendSerial("[FSPA] Select a USB serial port in the top toolbar first.");
          return;
        }
        const baud = Number(this.baudSelect.value || 115200);
        try {
          await apiPost("/api/serial/connect", { port, baud });
        } catch (err) {
          this.appendSerial(`[Error] ${err.message}`);
        }
      }
    });

    const sendCurrent = async () => {
      const raw = this.sendInput.value;
      if (!raw) return;
      const ending = this.lineEndingSelect.value.replace("\\n", "\n").replace("\\r", "\r");
      try {
        await apiPost("/api/serial/send", { text: raw + ending });
        this.sendInput.value = "";
      } catch (err) {
        this.appendSerial(`[Send Error] ${err.message}`);
      }
    };

    document.getElementById("btnSerialSend").addEventListener("click", sendCurrent);
    this.sendInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendCurrent();
    });
  }

  showDrawer(visible = true) {
    this.drawerEl.classList.toggle("hidden", !visible);
    document.getElementById("btnToggleBottom").classList.toggle("active", visible);
  }

  toggleDrawer() {
    const hidden = this.drawerEl.classList.contains("hidden");
    this.showDrawer(hidden);
  }

  switchTab(tabName) {
    this.activeTab = tabName;
    this.showDrawer(true);
    document.querySelectorAll(".drawer-tab").forEach((b) => b.classList.toggle("active", b.dataset.drawer === tabName));
    document.getElementById("drawer-output").classList.toggle("active", tabName === "output");
    document.getElementById("drawer-serial").classList.toggle("active", tabName === "serial");
  }

  clearBuildLog(initialMsg = "") {
    this.buildLogEl.textContent = initialMsg ? initialMsg + "\n" : "";
    this.hideBuildHint();
  }

  appendBuildLog(line) {
    this.buildLogEl.textContent += line + "\n";
    this.buildLogEl.scrollTop = this.buildLogEl.scrollHeight;
  }

  showBuildHint(hint) {
    if (!hint) return this.hideBuildHint();
    this.hintBannerEl.textContent = `Tip: ${hint}`;
    this.hintBannerEl.classList.remove("hidden");
  }

  hideBuildHint() {
    this.hintBannerEl.classList.add("hidden");
  }

  appendSerial(line) {
    this.serialLogEl.textContent += line + "\n";
    if (this.serialLogEl.textContent.length > 60000) {
      this.serialLogEl.textContent = this.serialLogEl.textContent.slice(-40000);
    }
    if (this.autoScrollChk.checked) {
      this.serialLogEl.scrollTop = this.serialLogEl.scrollHeight;
    }
  }

  updateSerialStatus(st) {
    this.connected = Boolean(st?.connected);
    this.serialBadgeEl.textContent = this.connected ? `Serial: ${st.port} @ ${st.baud}` : "Serial: Disconnected";
    this.serialBadgeEl.classList.toggle("connected", this.connected);
    this.serialToggleBtn.textContent = this.connected ? "Disconnect" : "Connect Serial";
  }
}
