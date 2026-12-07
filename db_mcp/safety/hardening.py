from __future__ import annotations
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

@dataclass(frozen=True)
class AllowlistConfig:
    enabled: bool = True
    deny_unknown_procedures: bool = True
    procedures: tuple[str, ...] = ()

    def public_dict(self) -> dict[str, Any]:
        return {'enabled': self.enabled, 'deny_unknown_procedures': self.deny_unknown_procedures, 'procedures': list(self.procedures)}

@dataclass(frozen=True)
class RedactionConfig:
    enabled: bool = True
    mask: str = '***'
    column_names: tuple[str, ...] = ('password', 'passwd', 'secret', 'token', 'api_key', 'apikey', 'ssn', 'credit_card', 'card_number')
    value_patterns: tuple[str, ...] = ()

    def public_dict(self) -> dict[str, Any]:
        return {'enabled': self.enabled, 'mask': self.mask, 'column_names': list(self.column_names), 'value_patterns': list(self.value_patterns)}

@dataclass(frozen=True)
class AuditConfig:
    enabled: bool = True
    backend: str = 'postgres'

    def public_dict(self) -> dict[str, Any]:
        return {'enabled': self.enabled, 'backend': self.backend}

@dataclass(frozen=True)
class CircuitBreakerConfig:
    enabled: bool = True
    error_threshold: int = 10
    window_seconds: int = 60
    cooldown_seconds: int = 30

    def public_dict(self) -> dict[str, Any]:
        return {'enabled': self.enabled, 'error_threshold': self.error_threshold, 'window_seconds': self.window_seconds, 'cooldown_seconds': self.cooldown_seconds}

@dataclass(frozen=True)
class HardeningConfig:
    allowlists: AllowlistConfig = field(default_factory=AllowlistConfig)
    redaction: RedactionConfig = field(default_factory=RedactionConfig)
    audit: AuditConfig = field(default_factory=AuditConfig)
    circuit_breaker: CircuitBreakerConfig = field(default_factory=CircuitBreakerConfig)

    def public_dict(self) -> dict[str, Any]:
        return {'allowlists': self.allowlists.public_dict(), 'redaction': self.redaction.public_dict(), 'audit': self.audit.public_dict(), 'circuit_breaker': self.circuit_breaker.public_dict()}

def parse_hardening(raw: dict[str, Any] | None) -> HardeningConfig:
    raw = raw or {}
    al = raw.get('allowlists') or {}
    rd = raw.get('redaction') or {}
    au = raw.get('audit') or {}
    cb = raw.get('circuit_breaker') or {}
    procs = tuple((str(x).lower() for x in al.get('procedures') or []))
    cols = rd.get('column_names')
    if cols is None:
        col_tuple = RedactionConfig().column_names
    else:
        col_tuple = tuple((str(x).lower() for x in cols))
    patterns = tuple((str(x) for x in rd.get('value_patterns') or []))
    backend = str(au.get('backend') or 'postgres')
    return HardeningConfig(allowlists=AllowlistConfig(enabled=bool(al.get('enabled', True)), deny_unknown_procedures=bool(al.get('deny_unknown_procedures', True)), procedures=procs), redaction=RedactionConfig(enabled=bool(rd.get('enabled', True)), mask=str(rd.get('mask', '***')), column_names=col_tuple, value_patterns=patterns), audit=AuditConfig(enabled=bool(au.get('enabled', True)), backend=backend), circuit_breaker=CircuitBreakerConfig(enabled=bool(cb.get('enabled', True)), error_threshold=int(cb.get('error_threshold', 10)), window_seconds=int(cb.get('window_seconds', 60)), cooldown_seconds=int(cb.get('cooldown_seconds', 30))))
_PROC_RE = re.compile('^\\s*(?:CALL|EXEC(?:UTE)?)\\s+(?:(?:\\[[^\\]]+\\]|[A-Za-z0-9_]+)\\.)*(?:\\[([^\\]]+)\\]|([A-Za-z0-9_]+))', re.I)

def extract_procedure_name(sql: str) -> str | None:
    m = _PROC_RE.match(sql or '')
    if not m:
        return None
    return (m.group(1) or m.group(2) or '').lower() or None

@dataclass(frozen=True)
class AllowlistDecision:
    allowed: bool
    code: str
    message: str
    procedure: str | None = None

def evaluate_procedure_allowlist(sql: str, *, cfg: AllowlistConfig) -> AllowlistDecision:
    if not cfg.enabled:
        return AllowlistDecision(True, 'OK', 'allowlist disabled')
    proc = extract_procedure_name(sql)
    if proc is None:
        return AllowlistDecision(True, 'OK', 'not a procedure call')
    if not cfg.deny_unknown_procedures:
        return AllowlistDecision(True, 'OK', 'deny_unknown_procedures false', proc)
    allowed = {p.lower() for p in cfg.procedures}
    if proc in allowed:
        return AllowlistDecision(True, 'OK', 'procedure allowlisted', proc)
    return AllowlistDecision(False, 'ALLOWLIST_DENIED', f"Procedure '{proc}' is not on the allowlist (deny unknown CALL/EXEC)", proc)

def redact_result(columns: list[str], rows: list[list[Any]], *, cfg: RedactionConfig) -> tuple[list[str], list[list[Any]], bool]:
    if not cfg.enabled:
        return (columns, rows, False)
    forbidden = {c.lower() for c in cfg.column_names}
    idxs = [i for i, name in enumerate(columns) if str(name).lower() in forbidden]
    compiled = []
    for pat in cfg.value_patterns:
        try:
            compiled.append(re.compile(pat, re.I))
        except re.error:
            continue
    changed = False
    out_rows: list[list[Any]] = []
    for row in rows:
        new_row = list(row)
        for i in idxs:
            if i < len(new_row) and new_row[i] is not None:
                new_row[i] = cfg.mask
                changed = True
        if compiled:
            for i, cell in enumerate(new_row):
                if isinstance(cell, str):
                    for rx in compiled:
                        if rx.search(cell):
                            new_row[i] = cfg.mask
                            changed = True
                            break
        out_rows.append(new_row)
    return (columns, out_rows, changed)

class CircuitBreaker:

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._errors: list[float] = []
        self._open_until: float = 0.0

    def check(self, cfg: CircuitBreakerConfig) -> tuple[bool, str]:
        if not cfg.enabled:
            return (True, 'disabled')
        now = time.time()
        with self._lock:
            if now < self._open_until:
                remaining = int(self._open_until - now)
                return (False, f'circuit open; retry in ~{remaining}s')
            cutoff = now - cfg.window_seconds
            self._errors = [t for t in self._errors if t >= cutoff]
            return (True, 'closed')

    def record_success(self, cfg: CircuitBreakerConfig) -> None:
        if not cfg.enabled:
            return
        with self._lock:
            self._errors.clear()

    def record_failure(self, cfg: CircuitBreakerConfig) -> None:
        if not cfg.enabled:
            return
        now = time.time()
        with self._lock:
            self._errors.append(now)
            cutoff = now - cfg.window_seconds
            self._errors = [t for t in self._errors if t >= cutoff]
            if len(self._errors) >= cfg.error_threshold:
                self._open_until = now + cfg.cooldown_seconds
