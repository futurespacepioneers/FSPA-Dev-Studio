// REST + WebSocket client for FSPA Dev Studio backend

export async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

export async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

export function connectEventSocket(handlers) {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const url = `${proto}//${location.host}/ws/events`;
  let ws = null;
  let retryTimer = null;

  function open() {
    ws = new WebSocket(url);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        const fn = handlers[msg.type];
        if (fn) fn(msg.payload);
      } catch (_) {}
    };
    ws.onclose = () => {
      clearTimeout(retryTimer);
      retryTimer = setTimeout(open, 2000);
    };
  }

  open();
  return () => {
    clearTimeout(retryTimer);
    if (ws) ws.close();
  };
}
