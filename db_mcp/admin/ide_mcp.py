"""Register multi-dbs-mcp in user-level MCP configs for Cursor, Claude Desktop, and VS Code."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import sysconfig
import tomllib
from pathlib import Path
from typing import Any, Literal

from db_mcp.paths import data_home

IdeName = Literal["cursor", "claude", "vscode"]
SUPPORTED_IDES: tuple[IdeName, ...] = ("cursor", "claude", "vscode")

DEFAULT_SERVER_NAME = "multi-dbs-mcp"
NPM_PACKAGE_NAME = "multi-dbs-mcp"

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


def _script_dirs() -> list[Path]:
    dirs: list[Path] = []
    try:
        dirs.append(Path(sysconfig.get_path("scripts")))
    except Exception:
        pass
    try:
        import site

        # Windows pip --user: .../Python/PythonXYZ/Scripts (sibling of site-packages)
        user_site = site.getusersitepackages()
        if user_site:
            dirs.append(Path(user_site).resolve().parent / "Scripts")
            dirs.append(Path(user_site).resolve().parent / "bin")
        user_base = getattr(site, "USER_BASE", None) or site.getuserbase()
        if user_base:
            base = Path(user_base)
            dirs.append(base / "Scripts")
            dirs.append(base / "bin")
    except Exception:
        pass
    dirs.append(Path(sys.executable).resolve().parent)
    # Dedupe while preserving order
    seen: set[str] = set()
    out: list[Path] = []
    for d in dirs:
        key = str(d)
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    return out


def _find_cli(name: str) -> str | None:
    """Resolve a console script even when Scripts/ is not on PATH (common on Windows pip --user)."""
    found = shutil.which(name)
    if found:
        return found
    if sys.platform == "win32":
        found = shutil.which(f"{name}.exe")
        if found:
            return found

    for scripts in _script_dirs():
        for candidate in (scripts / name, scripts / f"{name}.exe"):
            if not candidate.is_file():
                continue
            # PATH hits already require executability via shutil.which; mirror that
            # for off-PATH script-dir scans (POSIX non-exec files must not win).
            if sys.platform != "win32" and not os.access(candidate, os.X_OK):
                continue
            return str(candidate)
    return None


def _find_npx() -> str | None:
    return shutil.which("npx") or shutil.which("npx.cmd")


def _running_package_cli() -> str | None:
    """If this process was started via a package console script, return the MCP CLI path."""
    try:
        argv0 = Path(sys.argv[0]).expanduser().resolve()
    except OSError:
        return None
    if not argv0.is_file():
        return None
    name = argv0.name
    lower = name.lower()
    mapping = {
        "multi-dbs-mcp": "multi-dbs-mcp",
        "multi-dbs-mcp.exe": "multi-dbs-mcp.exe",
        "db-mcp": "db-mcp",
        "db-mcp.exe": "db-mcp.exe",
        "multi-dbs-mcp-admin": "multi-dbs-mcp",
        "multi-dbs-mcp-admin.exe": "multi-dbs-mcp.exe",
        "db-mcp-admin": "db-mcp",
        "db-mcp-admin.exe": "db-mcp.exe",
    }
    target_name = mapping.get(lower)
    if not target_name:
        return None
    target = argv0 if target_name.lower() == lower else argv0.with_name(target_name)
    if not target.is_file():
        return None
    # Mirror _find_cli: a readable-but-non-exec script must not become MCP command.
    if sys.platform != "win32" and not os.access(target, os.X_OK):
        return None
    return str(target)


def resolve_launch_command(project_root: Path | None = None) -> tuple[str, list[str]]:
    """
    Pick a launch command from whatever the user installed.

    Order:
    1. Editable checkout `.venv`
    2. Checkout root → current interpreter `-m db_mcp` (local source wins over a global pip CLI)
    3. Running entry point (console script that launched init, or importable `sys.executable`)
       so `npx @next` / uvx staging does not snap to a different production PATH CLI
    4. pip / uv / pipx console script (`multi-dbs-mcp` or legacy `db-mcp`)
    5. `npx -y multi-dbs-mcp` when npx is available (npm install path)
    6. Current interpreter `-m db_mcp` as last resort
    """
    root = (project_root or _project_root_hint()).resolve()

    win = root / ".venv" / "Scripts" / "python.exe"
    nix = root / ".venv" / "bin" / "python"
    if win.is_file():
        return str(win), ["-m", "db_mcp"]
    if nix.is_file():
        return str(nix), ["-m", "db_mcp"]

    if _looks_like_checkout_root(root) and importlib.util.find_spec("db_mcp") is not None:
        return sys.executable, ["-m", "db_mcp"]

    # Prefer the build that is actually running init/register (uvx tool env, etc.).
    running_cli = _running_package_cli()
    if running_cli:
        return running_cli, []
    if importlib.util.find_spec("db_mcp") is not None:
        return sys.executable, ["-m", "db_mcp"]

    for cli_name in ("multi-dbs-mcp", "db-mcp"):
        on_disk = _find_cli(cli_name)
        if on_disk:
            return on_disk, []

    npx = _find_npx()
    if npx:
        return npx, ["-y", NPM_PACKAGE_NAME]

    return sys.executable, ["-m", "db_mcp"]


def resolve_python_command(project_root: Path | None = None) -> tuple[str, list[str]]:
    """Back-compat alias for resolve_launch_command."""
    return resolve_launch_command(project_root)


def _looks_like_checkout_root(root: Path) -> bool:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return False
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return False
    project = data.get("project")
    if not isinstance(project, dict):
        return False
    name = project.get("name")
    return isinstance(name, str) and name in {"multi-dbs-mcp", "db-mcp"}


def build_mcp_entry(
    *,
    project_root: Path | None = None,
    include_cwd: bool = True,
) -> dict[str, Any]:
    root = (project_root or _project_root_hint()).resolve()
    command, base_args = resolve_launch_command(root)
    entry: dict[str, Any] = {
        "command": command,
        "args": [*base_args, "--transport", "stdio"],
        "env": {
            "DB_MCP_HOME": str(root),
            "DB_MCP_INFRA_SOURCE": "db",
            "DB_MCP_TRANSPORT": "stdio",
        },
    }
    # Only pin cwd for a real checkout — site-packages installs should not.
    if include_cwd and _looks_like_checkout_root(root):
        entry["cwd"] = str(root)
    return entry


def build_vscode_entry(*, project_root: Path | None = None) -> dict[str, Any]:
    base = build_mcp_entry(project_root=project_root)
    entry: dict[str, Any] = {
        "type": "stdio",
        "command": base["command"],
        "args": base["args"],
        "env": base["env"],
    }
    if "cwd" in base:
        entry["cwd"] = base["cwd"]
    return entry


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


if __name__ == "__main__":
    # ponytail: one runnable check for launch resolution
    cmd, args = resolve_launch_command()
    assert cmd and isinstance(args, list)
    entry = build_mcp_entry()
    assert entry["command"] == cmd
    assert "--transport" in entry["args"]
    print("ok", cmd, args)
