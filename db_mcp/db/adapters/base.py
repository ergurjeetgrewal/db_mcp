from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any
from db_mcp.models import ResolvedConnection

@dataclass
class AdapterResult:
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    rows_affected: int | None = None

class DatabaseAdapter(ABC):

    @abstractmethod
    def ping(self, resolved: ResolvedConnection, *, timeout_ms: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def execute(self, resolved: ResolvedConnection, sql: str, *, timeout_ms: int, max_rows: int, params: list[Any] | tuple[Any, ...] | None=None) -> AdapterResult:
        raise NotImplementedError

    @abstractmethod
    def fetch_all(self, resolved: ResolvedConnection, sql: str, *, timeout_ms: int, params: list[Any] | tuple[Any, ...] | None=None, max_rows: int=500) -> AdapterResult:
        raise NotImplementedError
