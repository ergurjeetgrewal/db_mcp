from __future__ import annotations
import secrets
import threading
import time
from dataclasses import dataclass
from db_mcp.config import ConfigError
from db_mcp.models import ResolvedConnection

@dataclass
class _Entry:
    resolved: ResolvedConnection
    expires_at: float

class ConnectionRefStore:

    def __init__(self, ttl_seconds: int=1800) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._items: dict[str, _Entry] = {}

    def put(self, resolved: ResolvedConnection) -> str:
        ref = 'c_' + secrets.token_urlsafe(12)
        with self._lock:
            self._purge_locked()
            self._items[ref] = _Entry(resolved=resolved, expires_at=time.time() + self._ttl)
        return ref

    def get(self, connection_ref: str) -> ResolvedConnection:
        with self._lock:
            self._purge_locked()
            entry = self._items.get(connection_ref)
            if entry is None:
                raise ConfigError(f"Unknown or expired connection_ref '{connection_ref}'. Call resolve_connection again.")
            return entry.resolved

    def _purge_locked(self) -> None:
        now = time.time()
        dead = [k for k, v in self._items.items() if v.expires_at <= now]
        for k in dead:
            del self._items[k]
