// FSPA CubeSat Local Web Panel Controller
// Connects over the local network to the ESP32 firmware API & WebSocket stream.
// Target host is passed by FSPA Dev Studio via ?target=mysatellite.local (or IP).

const params = new URLSearchParams(window.location.search);
let targetHost = params.get("target") || "mysatellite.local";
let socket = null;
let reconnectTimer = null;

const connEl = document.getElementById("connStatus");
const syncCheckbox = document.getElementById("syncCheckbox");
const servo1Slider = document.getElementById("servo1");
const servo2Slider = document.getElementById("servo2");

function getApiBase() {
  return `http://${targetHost}`;
}

function getWsUrl() {
  return `ws://${targetHost}/ws`;
}

function setConnected(ok, label) {
  connEl.textContent = label || (ok ? `Connected (${targetHost})` : "Disconnected");
  connEl.classList.toggle("connected", ok);
}

function connectWebSocket() {
  if (socket) {
    try { socket.close(); } catch (_) {}
  }
  clearTimeout(reconnectTimer);
  setConnected(false, `Connecting to ${targetHost}...`);

  try {
    socket = new WebSocket(getWsUrl());
  } catch (err) {
    setConnected(false, "Invalid Host");
    return;
  }

  socket.onopen = () => {
    setConnected(true, `Connected: ${targetHost}`);
    fetchStatus();
  };

  socket.onclose = () => {
    setConnected(false, "Disconnected (retrying...)");
    reconnectTimer = setTimeout(connectWebSocket, 2500);
  };

  socket.onerror = () => {
    setConnected(false, `Waiting for ${targetHost}...`);
  };

  socket.onmessage = (event) => {
    const parts = String(event.data).split(":");
    if (parts.length === 3 && parts[0] === "SERVO") {
      document.getElementById("val1").innerHTML = `${parts[1]}&deg;`;
      servo1Slider.value = parts[1];
      document.getElementById("val2").innerHTML = `${parts[2]}&deg;`;
      servo2Slider.value = parts[2];
    } else if (parts.length === 4 && parts[0] === "IMU") {
      const h = parseFloat(parts[1]) || 0;
      const r = parseFloat(parts[2]) || 0;
      const p = parseFloat(parts[3]) || 0;
      document.getElementById("valHeading").innerHTML = `${h.toFixed(1)}&deg;`;
      document.getElementById("valRoll").innerHTML = `${r.toFixed(1)}&deg;`;
      document.getElementById("valPitch").innerHTML = `${p.toFixed(1)}&deg;`;
      const disc = document.getElementById("horizonDisc");
      disc.style.transform = `rotate(${-r}deg) translateY(${Math.max(-24, Math.min(24, p * 0.5))}px)`;
    }
  };
}

async function fetchStatus() {
  try {
    const res = await fetch(`${getApiBase()}/api/status`);
    if (!res.ok) return;
    const data = await res.json();
    if (data.config) {
      document.getElementById("imuRate").value = data.config.imuIntervalMs ?? 250;
      document.getElementById("servoDelay").value = data.config.servoMoveIntervalMs ?? 25;
    }
  } catch (_) {}
}

function sendServo(id, val) {
  const sync = syncCheckbox.checked ? 1 : 0;
  if (sync) {
    document.getElementById("val1").innerHTML = `${val}&deg;`;
    document.getElementById("val2").innerHTML = `${val}&deg;`;
    servo1Slider.value = val;
    servo2Slider.value = val;
  } else {
    document.getElementById(`val${id}`).innerHTML = `${val}&deg;`;
  }

  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(`SERVO:${id}:${val}:${sync}`);
  }
}

function sendMotor(motor, direction) {
  const slider = document.getElementById(`${motor.toLowerCase()}Speed`);
  const speed = direction === "STOP" ? 0 : Number(slider.value);
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(`${motor}:${direction}:${speed}`);
  }
}

document.getElementById("estopBtn").addEventListener("click", async () => {
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send("ESTOP:ALL");
  }
  try {
    await fetch(`${getApiBase()}/api/estop`, { method: "POST" });
  } catch (_) {}
});

servo1Slider.addEventListener("input", (e) => sendServo(1, e.target.value));
servo2Slider.addEventListener("input", (e) => sendServo(2, e.target.value));

document.querySelectorAll(".motor-box").forEach((box) => {
  const motor = box.dataset.motor;
  const slider = box.querySelector('input[type="range"]');
  const label = document.getElementById(`val${motor}`);

  slider.addEventListener("input", () => {
    label.textContent = slider.value;
  });

  box.querySelectorAll(".btn-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      slider.value = btn.dataset.speed;
      label.textContent = btn.dataset.speed;
    });
  });

  box.querySelectorAll("[data-dir]").forEach((btn) => {
    btn.addEventListener("click", () => sendMotor(motor, btn.dataset.dir));
  });
});

document.getElementById("applyConfigBtn").addEventListener("click", async () => {
  const hex = document.getElementById("ledColorPicker").value;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);

  const payload = {
    imuIntervalMs: Number(document.getElementById("imuRate").value),
    servoMoveIntervalMs: Number(document.getElementById("servoDelay").value),
    ledColor: [r, g, b],
  };

  try {
    const res = await fetch(`${getApiBase()}/api/config`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      setConnected(true, `Config Applied (${targetHost})`);
    }
  } catch (_) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(`LED:${r}:${g}:${b}`);
    }
  }
});

// Listen for host target updates from FSPA Dev Studio
window.addEventListener("message", (event) => {
  if (event.data && event.data.type === "FSPA_SET_TARGET" && event.data.target) {
    targetHost = event.data.target;
    connectWebSocket();
  }
});

connectWebSocket();
