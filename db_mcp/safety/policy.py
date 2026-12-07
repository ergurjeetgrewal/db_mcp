from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from db_mcp.safety.classify import SqlClass
from db_mcp.models import Infra, Role

@dataclass(frozen=True)
class PolicyConfig:
    allow_writes: bool = False
    deny_classes: tuple[SqlClass, ...] = ('ddl', 'admin', 'unknown')
    allow_read_infra_primary_server: bool = False

    def public_dict(self) -> dict[str, Any]:
        return {'allow_writes': self.allow_writes, 'deny_classes': list(self.deny_classes), 'allow_read_infra_primary_server': self.allow_read_infra_primary_server}

def parse_policy(raw: dict[str, Any] | None) -> PolicyConfig:
    raw = raw or {}
    deny_raw = raw.get('deny_classes')
    if deny_raw is None:
        deny: tuple[SqlClass, ...] = ('ddl', 'admin', 'unknown')
    else:
        deny = tuple((str(x).lower() for x in deny_raw))
    return PolicyConfig(allow_writes=bool(raw.get('allow_writes', False)), deny_classes=deny, allow_read_infra_primary_server=bool(raw.get('allow_read_infra_primary_server', False)))

@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    sql_class: SqlClass
    code: str
    message: str

def evaluate_execute_policy(*, sql_class: SqlClass, infra_role: Role, policy: PolicyConfig) -> PolicyDecision:
    if sql_class in policy.deny_classes:
        return PolicyDecision(allowed=False, sql_class=sql_class, code='POLICY_DENIED', message=f"Statement class '{sql_class}' is denied by policy.deny_classes")
    if sql_class == 'read':
        return PolicyDecision(True, sql_class, 'OK', 'read allowed')
    if sql_class == 'write':
        if infra_role != 'write':
            return PolicyDecision(False, sql_class, 'POLICY_DENIED', f"Statement class 'write' not allowed on infra role '{infra_role}'")
        if not policy.allow_writes:
            return PolicyDecision(False, sql_class, 'POLICY_DENIED', "Statement class 'write' blocked: policy.allow_writes is false")
        return PolicyDecision(True, sql_class, 'OK', 'write allowed')
    return PolicyDecision(False, sql_class, 'POLICY_DENIED', f"Statement class '{sql_class}' not allowed")

def enforce_resolve_ro_server(infra: Infra, *, use_ro_server: bool, policy: PolicyConfig) -> bool:
    from db_mcp.config import ConfigError
    if infra.role == 'write':
        return False
    if use_ro_server is False and (not policy.allow_read_infra_primary_server):
        raise ConfigError(f"Infra '{infra.id}' has role=read; use_ro_server=false is not allowed (set policy.allow_read_infra_primary_server: true to override)")
    return True if use_ro_server is not False else False
