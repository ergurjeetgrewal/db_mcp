# Contributing to multi-dbs-mcp

Thanks for helping improve multi-dbs-mcp (Python import package: `db_mcp`).

## Branch model

```text
feature / fork branch  →  PR  →  main-dev  →  PR  →  main
```

- Open pull requests against **`main-dev`**.
- Do **not** open feature PRs directly against `main`.
- `main` only accepts PRs from **`main-dev`** (release gate).

## Setup

Requires Python 3.11+.

```bash
git clone https://github.com/ergurjeetgrewal/db_mcp.git
cd db_mcp
git checkout main-dev
python -m pip install -e ".[dev]"
```

## Making changes

1. Branch from `main-dev`:
   ```bash
   git checkout main-dev
   git pull
   git checkout -b your-feature-name
   ```
2. Make focused commits.
3. Push and open a PR into **`main-dev`**.
4. Fill in the PR template (summary + test plan).

## Code owners

Changes require review from the code owners listed in [`.github/CODEOWNERS`](.github/CODEOWNERS).

## Security

Do not file public issues for vulnerabilities. See [SECURITY.md](SECURITY.md).
