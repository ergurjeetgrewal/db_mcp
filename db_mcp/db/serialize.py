from __future__ import annotations
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        try:
            return float(value)
        except Exception:
            return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if len(raw) > 256:
            return f'<bytes len={len(raw)}>'
        try:
            return raw.decode('utf-8')
        except UnicodeDecodeError:
            return raw.hex()
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return str(value)

def rows_to_jsonable(rows: list[tuple[Any, ...]] | list[list[Any]]) -> list[list[Any]]:
    return [[to_jsonable(cell) for cell in row] for row in rows]
