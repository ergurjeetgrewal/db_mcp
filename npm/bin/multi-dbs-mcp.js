#!/usr/bin/env node
"use strict";

/**
 * Thin npx shim for multi-dbs-mcp.
 * Launches the PyPI package via uvx (preferred) or python -m db_mcp (fallback).
 * Does not reimplement the MCP server — stdio is inherited transparently.
 *
 * Env:
 *   DB_MCP_CMD              JSON array override, e.g. ["python","-m","db_mcp"]
 *   DB_MCP_PYTHON_PACKAGE   Spec for uvx (default multi-dbs-mcp==<mapped version>)
 *   DB_MCP_PYTHON_INDEX     Force testpypi index (staging); auto for *-dev.* npm versions
 *   DB_MCP_NO_AUTO_INSTALL  Set to 1 to skip auto-installing uv
 */

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { resolvePythonPackage } = require("../lib/python-package");
const { findPython, resolveUvx } = require("../lib/resolve-uvx");

function packageVersion() {
  const pkgPath = path.join(__dirname, "..", "package.json");
  const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
  return pkg.version || "0.1.0";
}

function parseCmdOverride() {
  const raw = (process.env.DB_MCP_CMD || "").trim();
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed) || parsed.length === 0 || typeof parsed[0] !== "string") {
      throw new Error("must be a non-empty JSON array of strings");
    }
    return parsed.map(String);
  } catch (err) {
    process.stderr.write(`[multi-dbs-mcp] Invalid DB_MCP_CMD: ${err.message}\n`);
    process.exit(2);
  }
}

function run(command, args) {
  const child = spawn(command, args, {
    stdio: "inherit",
    shell: false,
    env: process.env,
    windowsHide: true,
  });

  const forwardSignal = (signal) => {
    // Prefer exit/signal status over child.killed — a successful earlier kill()
    // leaves killed=true while the child may still be running and need SIGTERM.
    if (child.exitCode === null && child.signalCode === null && child.pid) {
      try {
        child.kill(signal);
      } catch {
        // Child may already be gone.
      }
    }
  };
  const onSigInt = () => forwardSignal("SIGINT");
  const onSigTerm = () => forwardSignal("SIGTERM");
  process.on("SIGINT", onSigInt);
  process.on("SIGTERM", onSigTerm);

  const clearForwarding = () => {
    process.off("SIGINT", onSigInt);
    process.off("SIGTERM", onSigTerm);
  };

  child.on("error", (err) => {
    clearForwarding();
    process.stderr.write(`[multi-dbs-mcp] Failed to start ${command}: ${err.message}\n`);
    process.exit(1);
  });
  child.on("exit", (code, signal) => {
    // Drop listeners before re-raising so the launcher can exit.
    clearForwarding();
    if (signal) {
      process.kill(process.pid, signal);
      return;
    }
    process.exit(code == null ? 1 : code);
  });
}

function main() {
  const argv = process.argv.slice(2);
  const override = parseCmdOverride();
  if (override) {
    run(override[0], [...override.slice(1), ...argv]);
    return;
  }

  const version = packageVersion();
  // Metadata only first — TestPyPI artifact lookup is only needed for uvx staging.
  const meta = resolvePythonPackage(version, { fetchArtifact: false });

  const { uvx, error } = resolveUvx();
  if (uvx) {
    const resolved = meta.staging
      ? resolvePythonPackage(version, { fetchArtifact: true })
      : meta;
    if (resolved.error) {
      process.stderr.write(`[multi-dbs-mcp] ${resolved.error}\n`);
      process.exit(1);
    }
    if (resolved.uvxFrom) {
      process.stderr.write(
        `[multi-dbs-mcp] using uvx --from TestPyPI wheel for ${resolved.spec} ` +
          `(deps from PyPI; npm ${version})\n`
      );
      // Direct artifact URL: only multi-dbs-mcp comes from TestPyPI.
      run(uvx, ["--from", resolved.uvxFrom, "multi-dbs-mcp", ...argv]);
      return;
    }
    process.stderr.write(
      `[multi-dbs-mcp] using uvx → ${resolved.spec} from PyPI ` +
        `(npm ${version}; Node is only a launcher)\n`
    );
    run(uvx, [...resolved.uvxIndexArgs, resolved.spec, ...argv]);
    return;
  }

  process.stderr.write(`[multi-dbs-mcp] ${error || "uvx unavailable"}\n`);
  process.stderr.write("[multi-dbs-mcp] falling back to python -m db_mcp …\n");

  const py = findPython();
  if (!py) {
    process.stderr.write(
      "[multi-dbs-mcp] No Python found. Install Python 3.11+, then:\n" +
        "  pip install multi-dbs-mcp\n" +
        "or install uv: https://docs.astral.sh/uv/getting-started/installation/\n"
    );
    process.exit(1);
  }

  run(py.command, [...py.prefixArgs, ...argv]);
}

main();
