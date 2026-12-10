"""LAN mode (ADR-083), ported from Library-RAG's ADR-035: who may reach the app from another device
on the home network.

Off by default. When on, ONE gateway listens on every interface; the API, the web server, Postgres,
Redis and the models stay on loopback. The gateway answers only loopback and private addresses,
checks the Host header (DNS rebinding), and a device that is not this PC needs a token it got from a
one-time pairing link created on the PC. Only SHA-256 digests of codes and tokens are written, to
`lan_devices_path`. A paired device still has to log in: pairing opens the door to the login page,
never to a firm's data.

Remote mode (ADR-117): the same gateway, a second process, bound to loopback only, behind a tunnel
(Tailscale Funnel) that brings requests from the internet. There every request arrives from
127.0.0.1 (the tunnel's own connection), so the socket address proves nothing: no request is
trusted for coming from loopback, the Host must be the tunnel's public name, and every path but the
pairing link needs a paired device.

Everything here is pure or file-based (no network), so every rule is tested.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import secrets
import socket
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

COOKIE = "legalai_device"
PAIR_PATH = "/pair"


def _addr(ip: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped is not None:
        return a.ipv4_mapped
    return a


def is_loopback(ip: str) -> bool:
    a = _addr(ip)
    return a is not None and a.is_loopback


def is_home_network(ip: str) -> bool:
    """Loopback, private (RFC 1918, IPv6 unique-local) or link-local: the networks LAN mode answers.
    A public address is never answered, whatever else it sends."""
    a = _addr(ip)
    if a is None:
        return False
    return (a.is_private or a.is_loopback or a.is_link_local) and not (
        a.is_multicast or a.is_unspecified
    )


def lan_address() -> str | None:
    """This PC's address on the home network, for the pairing link. A UDP socket "connected" to a
    private address picks the interface the system would use; UDP connect sends no packet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.254.254.254", 9))
            ip = str(probe.getsockname()[0])
    except OSError:
        return None
    return ip if is_home_network(ip) and not is_loopback(ip) else None


@dataclass(frozen=True)
class Access:
    allowed: bool
    reason: str = ""  # a key of the gateway's refusal page


def decide(
    client_ip: str, host: str, local_ip: str | None, port: int, path: str, token_ok: bool
) -> Access:
    """Whether a request reaching the gateway is forwarded. `client_ip` is the SOCKET's address,
    never a header (a header can say anything)."""
    if not is_home_network(client_ip):
        return Access(False, "not_home_network")
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    if local_ip:
        allowed_hosts.add(f"[{local_ip}]:{port}" if ":" in local_ip else f"{local_ip}:{port}")
    if host.lower() not in allowed_hosts:
        return Access(False, "forbidden_host")
    if is_loopback(client_ip):
        return Access(True)
    if path.split("?", 1)[0] == PAIR_PATH:
        return Access(True)  # the pairing link checks its own code
    if not token_ok:
        return Access(False, "not_paired")
    return Access(True)


def decide_remote(host: str, public_host: str, path: str, token_ok: bool) -> Access:
    """Remote mode (ADR-117): whether a request that came through the tunnel is forwarded. The
    socket is always the tunnel's loopback connection, so it is never a reason to let one in."""
    allowed = {public_host.lower(), f"{public_host.lower()}:443"}
    if not public_host or host.lower() not in allowed:
        return Access(False, "forbidden_host")
    if path.split("?", 1)[0] == PAIR_PATH:
        return Access(True)  # the pairing link checks its own code
    if not token_ok:
        return Access(False, "not_paired")
    return Access(True)


def cross_site(method: str, origin: str | None, host: str, scheme: str = "http") -> bool:
    """A state-changing request whose Origin is not the address it was sent to."""
    if method.upper() in ("GET", "HEAD", "OPTIONS") or origin is None:
        return False
    return origin.lower() != f"{scheme}://{host.lower()}"


def device_name(user_agent: str) -> str:
    """A short label from the browser's User-Agent, for the list of devices."""
    ua = user_agent.lower()
    if "ipad" in ua:
        return "iPad"
    if "iphone" in ua:
        return "iPhone"
    if "android" in ua:
        return "Android (teléfono)" if "mobile" in ua else "Android (tableta)"
    for key, label in (("macintosh", "Mac"), ("windows", "Windows"), ("linux", "Linux")):
        if key in ua:
            return label
    return "Dispositivo"


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    created: str
    last_seen: str
    expires: str
    via: str = "lan"  # "lan" (home network) or "remote" (through the tunnel, ADR-117)


class DeviceStore:
    """Pairing codes (one use, short-lived) and paired devices, both as SHA-256 digests in ONE JSON
    file, so the operator's command (`python -m app.lan pair`) and the gateway share them. Every
    operation re-reads the file; writes are atomic (temp file + replace)."""

    def __init__(self, path: Path, pairing_minutes: int, device_days: int) -> None:
        self._path = path
        self._pairing = timedelta(minutes=pairing_minutes)
        self._lifetime = timedelta(days=device_days)
        self._lock = threading.Lock()

    def _load(self) -> dict[str, list[dict[str, str]]]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"codes": [], "devices": []}
        if not isinstance(data, dict):
            return {"codes": [], "devices": []}
        return {
            k: [d for d in data.get(k, []) if isinstance(d, dict)] for k in ("codes", "devices")
        }

    def _save(self, data: dict[str, list[dict[str, str]]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._path)

    def new_code(self, minutes: int | None = None) -> tuple[str, datetime]:
        """A one-time pairing code. `minutes` overrides the default validity: a link sent to a
        lawyer elsewhere (ADR-117) may be opened hours later; it still works only once."""
        code = secrets.token_urlsafe(16)  # 128 bits
        now = _now()
        expires = now + (timedelta(minutes=minutes) if minutes else self._pairing)
        with self._lock:
            data = self._load()
            data["codes"] = [c for c in data["codes"] if datetime.fromisoformat(c["expires"]) > now]
            data["codes"].append({"sha256": _hash(code), "expires": expires.isoformat()})
            self._save(data)
        return code, expires

    def redeem(self, code: str, name: str, via: str = "lan") -> str | None:
        """A device token for a valid, unused, unexpired code; the code is spent either way."""
        digest = _hash(code)
        now = _now()
        with self._lock:
            data = self._load()
            match = [c for c in data["codes"] if secrets.compare_digest(c["sha256"], digest)]
            data["codes"] = [c for c in data["codes"] if c not in match]
            if not match or datetime.fromisoformat(match[0]["expires"]) <= now:
                self._save(data)
                return None
            token = secrets.token_urlsafe(32)
            data["devices"].append(
                {
                    "id": secrets.token_hex(6),
                    "token_sha256": _hash(token),
                    "name": name[:120] or "Dispositivo",
                    "via": via,
                    "created": now.isoformat(timespec="seconds"),
                    "last_seen": now.isoformat(timespec="seconds"),
                    "expires": (now + self._lifetime).isoformat(timespec="seconds"),
                }
            )
            self._save(data)
        return token

    def check(self, token: str | None) -> bool:
        if not token:
            return False
        digest = _hash(token)
        now = _now()
        with self._lock:
            data = self._load()
            for d in data["devices"]:
                if secrets.compare_digest(d.get("token_sha256", ""), digest):
                    if datetime.fromisoformat(d["expires"]) <= now:
                        return False
                    if now - datetime.fromisoformat(d["last_seen"]) > timedelta(minutes=10):
                        d["last_seen"] = now.isoformat(timespec="seconds")
                        self._save(data)
                    return True
        return False

    def devices(self) -> list[Device]:
        with self._lock:
            return [
                Device(
                    d["id"],
                    d["name"],
                    d["created"],
                    d["last_seen"],
                    d["expires"],
                    d.get("via", "lan"),
                )
                for d in self._load()["devices"]
            ]

    def revoke(self, device_id: str) -> bool:
        with self._lock:
            data = self._load()
            kept = [d for d in data["devices"] if d.get("id") != device_id]
            if len(kept) == len(data["devices"]):
                return False
            data["devices"] = kept
            self._save(data)
        return True
