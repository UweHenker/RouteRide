"""App-owned browser sessions and an exclusive, expiring controller lease."""

import asyncio
import hashlib
import ipaddress
import secrets
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite
from urllib.parse import urlsplit

from starlette.requests import HTTPConnection
from starlette.types import Scope

COOKIE_NAME = "__Host-routeride"
SESSION_TTL_S = 8 * 60 * 60
LEASE_TTL_S = 60
MAX_SESSIONS = 32
LOGIN_WINDOW_S = 60
MAX_LOGIN_ATTEMPTS = 20


def private_address(host: str) -> bool:
    """Only loopback, RFC1918 and IPv6 ULA; no unspecified/public/link-local bind."""
    try:
        address = ipaddress.ip_address(host)
        return address.is_loopback or any(
            address in ipaddress.ip_network(network)
            for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class AccessConfig:
    origin: str | None = None
    code_hash: bytes | None = field(default=None, repr=False)

    @classmethod
    def lan(cls, origin: str, code: str) -> "AccessConfig":
        url = urlsplit(origin)
        if (
            url.scheme != "https"
            or not url.hostname
            or not private_address(url.hostname)
            or url.username
            or url.password
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("LAN requires one HTTPS origin with a private IP address")
        port = url.port  # Reject malformed ports before opening a socket.
        if not 20 <= len(code) <= 256 or code != code.strip():
            raise ValueError("Access code must contain 20–256 characters without edge whitespace")
        host = ipaddress.ip_address(url.hostname).compressed
        if ":" in host:
            host = f"[{host}]"
        authority = host + (f":{port}" if port is not None and port != 443 else "")
        return cls(f"https://{authority}", hashlib.sha256(code.encode()).digest())

    @property
    def enabled(self) -> bool:
        return self.origin is not None


@dataclass
class BrowserSession:
    key: str = field(repr=False)
    csrf: str = field(repr=False)
    expires_s: float


class AccessManager:
    def __init__(
        self,
        config: AccessConfig,
        *,
        clock: Callable[[], float] = time.monotonic,
        session_ttl_s: float = SESSION_TTL_S,
        lease_ttl_s: float = LEASE_TTL_S,
    ) -> None:
        if config.enabled and config.code_hash is None:
            raise ValueError("LAN access needs a configured code")
        if not all(isfinite(t) and t > 0 for t in (session_ttl_s, lease_ttl_s)):
            raise ValueError("Access lifetimes must be positive")
        self.config = config
        self.clock = clock
        self.session_ttl_s = session_ttl_s
        self.lease_ttl_s = lease_ttl_s
        self.lock = asyncio.Lock()
        self._sessions: dict[str, BrowserSession] = {}
        self._attempts: deque[float] = deque(maxlen=MAX_LOGIN_ATTEMPTS)
        self._controller: str | None = None
        self._lease_until_s = 0.0

    def _prune(self) -> None:
        now = self.clock()
        self._sessions = {k: s for k, s in self._sessions.items() if s.expires_s > now}
        if self._lease_until_s <= now or self._controller not in self._sessions:
            self._controller = None
        while self._attempts and self._attempts[0] <= now - LOGIN_WINDOW_S:
            self._attempts.popleft()

    def login(self, code: str) -> tuple[str, BrowserSession] | None:
        self._prune()
        if len(self._attempts) >= MAX_LOGIN_ATTEMPTS or len(self._sessions) >= MAX_SESSIONS:
            raise OverflowError("Access limit reached")
        self._attempts.append(self.clock())
        digest = hashlib.sha256(code.encode()).digest()
        if not secrets.compare_digest(digest, self.config.code_hash or b""):
            return None
        token = secrets.token_urlsafe(32)
        key = hashlib.sha256(token.encode()).hexdigest()
        session = BrowserSession(key, secrets.token_urlsafe(32), self.clock() + self.session_ttl_s)
        self._sessions[key] = session
        return token, session

    def session(self, scope: Scope) -> BrowserSession | None:
        self._prune()
        token = HTTPConnection(scope).cookies.get(COOKIE_NAME, "")
        return self._sessions.get(hashlib.sha256(token.encode()).hexdigest()) if token else None

    def controls(self, session: BrowserSession | None) -> bool:
        self._prune()
        return bool(session and session.key in self._sessions and self._controller == session.key)

    def acquire(self, session: BrowserSession) -> bool:
        self._prune()
        if session.key not in self._sessions or self._controller not in {None, session.key}:
            return False
        self._controller = session.key
        self._lease_until_s = self.clock() + self.lease_ttl_s
        return True

    def renew(self, session: BrowserSession) -> bool:
        if not self.controls(session):
            return False  # An expired lease requires a new explicit acquisition.
        self._lease_until_s = self.clock() + self.lease_ttl_s
        return True

    def release(self, session: BrowserSession) -> None:
        if self.controls(session):
            self._controller = None

    def logout(self, session: BrowserSession) -> None:
        self.release(session)
        self._sessions.pop(session.key, None)

    def status(self, session: BrowserSession | None) -> dict[str, object]:
        self._prune()
        local = not self.config.enabled
        controls = local or self.controls(session)
        return {
            "mode": "local" if local else "lan",
            "authenticated": local or session is not None,
            "can_control": controls,
            "controller_present": local or self._controller is not None,
            "lease_remaining_s": max(0.0, self._lease_until_s - self.clock()) if not local else 0,
            "csrf_token": session.csrf if session else None,
        }
