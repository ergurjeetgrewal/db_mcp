"""Register multi-dbs-mcp in user-level MCP configs for Cursor, Claude Desktop, and VS Code."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Literal

from db_mcp.paths import data_home

IdeName = Literal["cursor", "claude", "vscode"]
SUPPORTED_IDES: tuple[IdeName, ...] = ("cursor", "claude", "vscode")

DEFAULT_SERVER_NAME = "multi-dbs-mcp"

LEGACY_SERVER_NAMES = (
    "orion-db",
    "orion_db_connect",
    "orion-db-mcp",
    "db-mcp-legacy",
    "db-mcp",
    "multi-db-mcp",  # renamed distribution → multi-dbs-mcp
)


def _project_root_hint() -> Path:
    return data_home()


def resolve_python_command(project_root: Path | None = None) -> tuple[str, list[str]]:
    """
    Prefer a local .venv when present (editable checkout), else the current interpreter.
    Returns (command, args_prefix) so callers append transport flags.
    """
    root = (project_root or _project_root_hint()).resolve()
    win = root / ".venv" / "Scripts" / "python.exe"
    nix = root / ".venv" / "bin" / "python"
    if win.is_file():
        return str(win), ["-m", "db_mcp"]
    if nix.is_file():
        return str(nix), ["-m", "db_mcp"]

    for cli_name in ("multi-dbs-mcp", "db-mcp"):
        on_path = shutil.which(cli_name)
        if on_path:
            return on_path, []

    return sys.executable, ["-m", "db_mcp"]


def build_mcp_entry(
    *,
    project_root: Path | None = None,
    include_cwd: bool = True,
) -> dict[str, Any]:
    root = (project_root or _project_root_hint()).resolve()
    command, base_args = resolve_python_command(root)
    entry: dict[str, Any] = {
        "command": command,
        "args": [*base_args, "--transport", "stdio"],
        "env": {
            "DB_MCP_HOME": str(root),
            "DB_MCP_INFRA_SOURCE": "db",
            "DB_MCP_TRANSPORT": "stdio",
        },
    }
    if include_cwd and (root / "pyproject.toml").is_file():
        entry["cwd"] = str(root)
    return entry


def build_vscode_entry(*, project_root: Path | None = None) -> dict[str, Any]:
    base = build_mcp_entry(project_root=project_root)
    return {
        "type": "stdio",
        "command": base["command"],
        "args": base["args"],
        "env": base["env"],
    }


def cursor_mcp_path() -> Path:
    return Path.home() / ".cursor" / "mcp.json"


def claude_mcp_path() -> Path:
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "Claude"
            / "claude_desktop_config.json"
        )
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def vscode_mcp_path() -> Path:
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "Code"
            / "User"
            / "mcp.json"
        )
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "Code" / "User" / "mcp.json"
    return Path.home() / ".config" / "Code" / "User" / "mcp.json"


def ide_config_path(ide: IdeName) -> Path:
    if ide == "cursor":
        return cursor_mcp_path()
    if ide == "claude":
        return claude_mcp_path()
    if ide == "vscode":
        return vscode_mcp_path()
    raise ValueError(f"Unsupported IDE: {ide}")


def _load_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid MCP config (root must be object): {path}")
    return raw


def _upsert_mcp_servers(
    path: Path,
    *,
    server_name: str,
    entry: dict[str, Any],
    remove_legacy: tuple[str, ...] = LEGACY_SERVER_NAMES,
) -> dict[str, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = _load_json_object(path)
    servers = raw.get("mcpServers")
    if servers is None:
        servers = {}
        raw["mcpServers"] = servers
    if not isinstance(servers, dict):
        raise ValueError(f"Invalid mcpServers in {path}")

    removed: list[str] = []
    for legacy in remove_legacy:
        if legacy in servers and legacy != server_name:
            del servers[legacy]
            removed.append(legacy)

    servers[server_name] = entry
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return {
        "path": str(path),
        "server": server_name,
        "command": str(entry.get("command", "")),
        "cwd": str(entry.get("cwd") or entry.get("env", {}).get("DB_MCP_HOME", "")),
        "removed_legacy": ",".join(removed) if removed else "",
        "ide": "",
    }


def _upsert_vscode_servers(
    path: Path,
    *,
    server_name: str,
    entry: dict[str, Any],
    remove_legacy: tuple[str, ...] = LEGACY_SERVER_NAMES,
) -> dict[str, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = _load_json_object(path)
    servers = raw.get("servers")
    if servers is None:
        servers = {}
        raw["servers"] = servers
    if not isinstance(servers, dict):
        raise ValueError(f"Invalid servers in {path}")

    removed: list[str] = []
    for legacy in remove_legacy:
        if legacy in servers and legacy != server_name:
            del servers[legacy]
            removed.append(legacy)

    servers[server_name] = entry
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return {
        "path": str(path),
        "server": server_name,
        "command": str(entry.get("command", "")),
        "cwd": str(entry.get("env", {}).get("DB_MCP_HOME", "")),
        "removed_legacy": ",".join(removed) if removed else "",
        "ide": "vscode",
    }


def register_ide_mcp(
    ide: IdeName,
    *,
    project_root: Path | None = None,
    server_name: str = DEFAULT_SERVER_NAME,
    remove_legacy_names: tuple[str, ...] = LEGACY_SERVER_NAMES,
) -> dict[str, str]:
    root = (project_root or _project_root_hint()).resolve()
    path = ide_config_path(ide)
    if ide == "vscode":
        result = _upsert_vscode_servers(
            path,
            server_name=server_name,
            entry=build_vscode_entry(project_root=root),
            remove_legacy=remove_legacy_names,
        )
    else:
        result = _upsert_mcp_servers(
            path,
            server_name=server_name,
            entry=build_mcp_entry(project_root=root),
            remove_legacy=remove_legacy_names,
        )
    result["ide"] = ide
    return result


def register_ides(
    ides: list[IdeName] | tuple[IdeName, ...] | None = None,
    *,
    project_root: Path | None = None,
    server_name: str = DEFAULT_SERVER_NAME,
    remove_legacy_names: tuple[str, ...] = LEGACY_SERVER_NAMES,
) -> list[dict[str, str]]:
    targets = list(ides) if ides else list(SUPPORTED_IDES)
    return [
        register_ide_mcp(
            ide,
            project_root=project_root,
            server_name=server_name,
            remove_legacy_names=remove_legacy_names,
        )
        for ide in targets
    ]


# Back-compat aliases used by older CLI names
def user_mcp_path() -> Path:
    return cursor_mcp_path()


def register_user_mcp(
    *,
    project_root: Path | None = None,
    server_name: str = DEFAULT_SERVER_NAME,
    remove_legacy_names: tuple[str, ...] = LEGACY_SERVER_NAMES,
) -> dict[str, str]:
    return register_ide_mcp(
        "cursor",
        project_root=project_root,
        server_name=server_name,
        remove_legacy_names=remove_legacy_names,
    )
