"""mDNS / Zeroconf discovery helper for locating mysatellite.local on the classroom LAN."""

from __future__ import annotations

import socket
from typing import Any

from zeroconf import Zeroconf


class MdnsService:
    """Resolves ESP32 mDNS hostnames (e.g. mysatellite.local) with OS + Zeroconf fallback."""

    def resolve_host(self, hostname: str = "mysatellite.local", timeout: float = 2.0) -> dict[str, Any]:
        clean = hostname.strip()
        if not clean:
            return {"hostname": hostname, "resolved": False, "ip": None}

        # Fast OS resolver check
        try:
            ip = socket.gethostbyname(clean)
            if ip and not ip.startswith("127."):
                return {"hostname": clean, "resolved": True, "ip": ip, "method": "os"}
        except Exception:
            pass

        # Zeroconf active query fallback (helpful on Windows without Bonjour)
        zc = None
        try:
            zc = Zeroconf()
            service_type = "_http._tcp.local."
            info = zc.get_service_info(service_type, f"{clean.removesuffix('.local')}.{service_type}", timeout=int(timeout * 1000))
            if info and info.parsed_addresses():
                return {
                    "hostname": clean,
                    "resolved": True,
                    "ip": info.parsed_addresses()[0],
                    "method": "zeroconf",
                }
        except Exception:
            pass
        finally:
            if zc is not None:
                try:
                    zc.close()
                except Exception:
                    pass

        return {"hostname": clean, "resolved": False, "ip": None}
