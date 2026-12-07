from __future__ import annotations
import re
from db_mcp.config import ConfigError
_FORBIDDEN_IDENT = re.compile('[\\s;\\"\'`\\\\/\\x00]')
_HOST_OK = re.compile('^[A-Za-z0-9._:-]+$')

def validate_identifier(name: str, *, field: str='name', max_len: int=128) -> str:
    value = (name or '').strip()
    if not value:
        raise ConfigError(f'{field} must be non-empty')
    if len(value) > max_len:
        raise ConfigError(f'{field} exceeds {max_len} characters')
    if _FORBIDDEN_IDENT.search(value):
        raise ConfigError(f'{field} contains forbidden characters')
    return value

def validate_host(host: str) -> str:
    value = (host or '').strip()
    if not value:
        raise ConfigError('host must be non-empty')
    if len(value) > 255:
        raise ConfigError('host too long')
    if not _HOST_OK.match(value):
        raise ConfigError('host contains forbidden characters')
    return value

def validate_database_name(name: str) -> str:
    return validate_identifier(name, field='database')
