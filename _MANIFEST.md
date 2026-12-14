# Manifest — `xray_mcp/`

Directory index for this project. See [`xray_tools/_MANIFEST.md`](xray_tools/_MANIFEST.md) for
the tool package's own manifest. Read alongside `AGENTS.md` — this says what's here, that says
how to work in it.

| Path | Purpose |
|---|---|
| `xray.py` | Entrypoint. Imports the tool modules (registering their `@mcp.tool()` functions onto the shared `mcp` instance) and calls `mcp.run()`. Run via `uv run python xray.py`. |
| `xray_tools/` | The MCP server implementation — auth/GraphQL client plus one module per Xray entity. See its manifest. |
| `check_readiness.py` | Mechanical check that every `_MANIFEST.md` matches its folder's actual contents and that the server still imports/registers tools. Run before calling any change done. |
| `AGENTS.md` | Every-session rules for agents working in this repo: conventions, orientation order, pre-finish checklist. |
| `main.py` | Leftover `uv init` boilerplate (prints a hello message). Not part of the MCP server; safe to ignore. |
| `pyproject.toml` | Project metadata, version, and dependencies (`mcp[cli]`, `requests`, `truststore`). |
| `uv.lock` | `uv`-generated lockfile pinning resolved dependency versions. Regenerate with `uv sync`; don't hand-edit. |
| `README.md` | Project overview, tool catalog, credentials setup, and run instructions. |
| `CHANGELOG.md` | One entry per released version (version itself lives in `pyproject.toml`); add an entry in the same change as a bump. |
| `.gitignore` | Keeps `.venv/`, `__pycache__/`, `.claude/settings.local.json` and `*.log` out of the repo. |
| `.kiro/` | Kiro IDE settings (`settings/mcp.json`, currently an empty server list). Not used by the server. |
| `XRAY_API_REFERENCE.md` | Full catalog of Xray Cloud's GraphQL queries/mutations (28 queries + 82 mutations) with implementation status and what's queued up next. |
| `_MANIFEST.md` | This file. |
| `.venv/` | Local virtual environment created by `uv sync`. Not source — excluded from version control. |
| `bitbucket.log` | Stray log written by an unrelated Bitbucket MCP server whose working directory happens to land here. Not part of this project — ignore, don't ship. |
