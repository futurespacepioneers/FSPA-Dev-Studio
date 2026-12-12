"""Desktop launcher for FSPA Dev Studio (macOS & Windows)."""

from __future__ import annotations

import argparse
import socket
import threading
import time

import httpx
import uvicorn

from backend.app import create_app


def _find_free_port(preferred: int = 47890) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])


def _wait_for_server(url: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            resp = httpx.get(f"{url}/api/boards", timeout=0.5)
            if resp.status_code == 200:
                return
        except Exception:
            time.sleep(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="FSPA Dev Studio Desktop IDE")
    parser.add_argument("--port", type=int, default=0, help="Local server port (default: auto)")
    parser.add_argument("--headless", action="store_true", help="Run server without opening native desktop window")
    args = parser.parse_args()

    port = args.port or _find_free_port()
    app = create_app()
    url = f"http://127.0.0.1:{port}"

    if args.headless:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
        return

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_server(url)

    import webview

    webview.create_window(
        "FSPA Dev Studio — CubeSat IDE",
        url,
        width=1380,
        height=880,
        min_size=(1024, 680),
        text_select=True,
    )
    webview.start()
    server.should_exit = True


if __name__ == "__main__":
    main()
