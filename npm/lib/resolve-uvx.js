"use strict";

const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const isWin = process.platform === "win32";

function unique(items) {
  return [...new Set(items.filter(Boolean))];
}

function candidateUvPaths() {
  const home = os.homedir();
  const localAppData = process.env.LOCALAPPDATA || path.join(home, "AppData", "Local");
  const names = isWin ? ["uv.exe", "uvx.exe", "uv.cmd", "uvx.cmd"] : ["uv", "uvx"];
  const dirs = unique([
    path.join(home, ".local", "bin"),
    path.join(home, ".cargo", "bin"),
    isWin ? path.join(localAppData, "Programs", "uv") : null,
    isWin ? path.join(localAppData, "uv") : null,
  ]);

  const out = [];
  for (const dir of dirs) {
    for (const name of names) {
      out.push(path.join(dir, name));
    }
  }
  return out;
}

function which(cmd) {
  const finder = isWin ? "where" : "which";
  const result = spawnSync(finder, [cmd], {
    encoding: "utf8",
    shell: false,
    windowsHide: true,
  });
  if (result.status !== 0) return null;
  const line = String(result.stdout || "")
    .split(/\r?\n/)
    .map((s) => s.trim())
    .find(Boolean);
  return line || null;
}

function isExecutable(filePath) {
  try {
    if (!fs.existsSync(filePath)) return false;
    fs.accessSync(filePath, fs.constants.X_OK);
    return true;
  } catch {
    // On Windows, X_OK may be unreliable; existence is enough for .exe/.cmd
    return isWin && fs.existsSync(filePath);
  }
}

/**
 * Resolve a uv / uvx binary path.
 * @param {"uv"|"uvx"} kind
 * @returns {string|null}
 */
function findUvBinary(kind) {
  const preferredNames = isWin
    ? kind === "uvx"
      ? ["uvx.cmd", "uvx.exe", "uvx"]
      : ["uv.cmd", "uv.exe", "uv"]
    : [kind];

  for (const name of preferredNames) {
    const hit = which(name);
    if (hit && isExecutable(hit)) return hit;
  }

  for (const candidate of candidateUvPaths()) {
    const base = path.basename(candidate).toLowerCase();
    if (kind === "uvx" && !base.startsWith("uvx")) continue;
    if (kind === "uv" && !(base === "uv" || base.startsWith("uv.") || base === "uv.exe")) {
      continue;
    }
    if (isExecutable(candidate)) return candidate;
  }
  return null;
}

function installUv() {
  if (process.env.DB_MCP_NO_AUTO_INSTALL === "1") {
    return { ok: false, reason: "DB_MCP_NO_AUTO_INSTALL=1" };
  }

  if (isWin) {
    const ps = spawnSync(
      "powershell.exe",
      [
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        "irm https://astral.sh/uv/install.ps1 | iex",
      ],
      { stdio: "inherit", shell: false, windowsHide: true }
    );
    return { ok: ps.status === 0, reason: ps.status === 0 ? null : `powershell exit ${ps.status}` };
  }

  const sh = spawnSync(
    "sh",
    ["-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
    { stdio: "inherit", shell: false }
  );
  return { ok: sh.status === 0, reason: sh.status === 0 ? null : `sh exit ${sh.status}` };
}

/**
 * Ensure uvx is available, optionally auto-installing uv.
 * @returns {{ uvx: string|null, error?: string }}
 */
function resolveUvx() {
  let uvx = findUvBinary("uvx");
  if (uvx) return { uvx };

  const uv = findUvBinary("uv");
  if (uv) {
    // `uvx` may be invoked as `uv tool run` / sibling; prefer re-scan after noting uv exists
    const sibling = path.join(path.dirname(uv), isWin ? "uvx.exe" : "uvx");
    if (isExecutable(sibling)) return { uvx: sibling };
  }

  process.stderr.write(
    "[multi-db-mcp] uv/uvx not found; attempting official Astral install…\n"
  );
  const installed = installUv();
  if (!installed.ok) {
    return {
      uvx: null,
      error:
        `Could not install uv (${installed.reason || "unknown"}). ` +
        "Install manually: https://docs.astral.sh/uv/getting-started/installation/ " +
        "or set DB_MCP_NO_AUTO_INSTALL=1 and provide Python with `pip install multi-db-mcp`.",
    };
  }

  uvx = findUvBinary("uvx");
  if (uvx) return { uvx };

  return {
    uvx: null,
    error:
      "uv installed but uvx still not on PATH. Open a new shell, or add ~/.local/bin " +
      "(or %USERPROFILE%\\.local\\bin) to PATH.",
  };
}

function findPython() {
  const candidates = isWin ? ["py", "python", "python3"] : ["python3", "python"];
  for (const name of candidates) {
    const hit = which(name);
    if (!hit) continue;
    if (name === "py") {
      return { command: hit, prefixArgs: ["-3", "-m", "db_mcp"] };
    }
    return { command: hit, prefixArgs: ["-m", "db_mcp"] };
  }
  return null;
}

module.exports = {
  findPython,
  findUvBinary,
  resolveUvx,
};
