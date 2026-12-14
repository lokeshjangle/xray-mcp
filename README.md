<div align="center">

# xray_mcp

**A FastMCP server that puts Jira/Xray Cloud's GraphQL API behind clean, typed tools.**

Read and mutate Tests, Test Sets, Test Plans, Test Executions, and Test Runs from
Claude Code, Cursor, or any MCP client — no hand-written GraphQL, no shell-escaping.

[![Python](https://img.shields.io/badge/python-3.13%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-FastMCP-6B4FBB)](https://github.com/modelcontextprotocol)
[![Xray Cloud](https://img.shields.io/badge/Xray-Cloud%20GraphQL%20API-0052CC?logo=jira&logoColor=white)](https://docs.getxray.app/)
[![Tools](https://img.shields.io/badge/tools-47-2EA44F)](XRAY_API_REFERENCE.md)

</div>

---

## Contents

- [Why this exists](#why-this-exists)
- [Architecture](#architecture)
- [Tool catalog](#tool-catalog)
- [Credentials](#credentials)
- [Running](#running)
- [Working in this repo](#working-in-this-repo)
- [Not implemented (yet)](#not-implemented-yet)

## Why this exists

Xray Cloud's native API is GraphQL over HTTP with its own JWT auth dance and no first-class
SDK. This server does the boring parts once — token caching, key↔id resolution, query
shapes — and exposes the result as one MCP tool per operation, each with a plain-English
docstring an LLM (or a human) can call directly by SIL key (`SIL-4577`) instead of a numeric
Jira issue id.

## Architecture

```
xray.py                 entrypoint — imports the tool modules, then mcp.run()
└── xray_tools/
    ├── _mcp.py          the shared FastMCP("xray") instance every module registers onto
    ├── client.py        auth (JWT, cached ~50 min), _graphql(), key/id resolution
    ├── tests.py         Test + Test Step tools
    ├── test_sets.py     Test Set tools
    ├── test_plans.py    Test Plan tools
    ├── test_executions.py   Test Execution tools
    ├── test_runs.py     Test Run (result) tools
    └── folders.py       Test Repository folder browsing
```

Every tool accepts a SIL key **or** a numeric Jira issue id anywhere an issue is referenced —
`client._resolve_id()` looks the key up via JQL the first time it's needed.

**Batching.** Most tools take a *list* of keys/ids/specs, not a single one — pass a list even
for one item. Reads (`get_test`, `get_test_steps`, `get_test_history`, `get_test_versions`, `get_test_set`, `get_test_plan`,
`get_test_execution`, `get_test_run`) resolve and fetch the whole batch in one or two GraphQL
round trips, capped at 100 items. Mutations (`create_*`, `delete_*`, `update_test`,
`update_test_run_*`, `add/remove_defects_to_test_run`, `add/remove_evidence_*`) still run one
Xray mutation per item internally — Xray has no bulk-create/delete/update mutation — but that's
still one tool call instead of N, and one bad item never aborts the rest: each result comes
back tagged `found`/`ok` plus an `error` on failure, in the same order as the input.

## Tool catalog

<details open>
<summary><strong>Test</strong> — <code>xray_tools/tests.py</code></summary>

| Tool | Purpose |
|---|---|
| `get_test_steps` | Batched: read steps (with attachment ids/filenames) for a list of Tests in one call. |
| `get_test` | Batched: fetch full Test details (type, Gherkin/unstructured body, steps, preconditions) for a list of Tests in one call. |
| `get_test_history` | Batched: read the "Xray History" tab (who changed steps/folder/linked executions and plans, when) for a list of Tests in one call. Paged, up to 100 entries per Test. |
| `get_test_versions` | Batched: list each Test's versions (the "Version: v1 DEFAULT" dropdown — id, name, default, archived, last modified) with each version's own steps. Use a version `id` as `version_id` elsewhere. |
| `get_expanded_test` | Like `get_test`, with call-test steps resolved inline (`calledTestIssueId`). Single Test only — no batched variant yet. |
| `add_test_step` | Append or insert a step at a given position, optionally with file attachments (`file_path` or base64), in the default or a chosen Test version (`version_id`). Single Test only. |
| `update_test_step` | Change `action` / `data` / `result` and/or add/remove attachments on an existing step by step id. Single step only. |
| `remove_test_step` | Delete a step by step id (later steps renumber automatically). Single step only. |
| `create_test` | Batched: create a list of whole Manual/Cucumber/Generic Test issues (steps with optional attachments, folder, priority, labels, sub-team) in one call. One Xray mutation per item; per-item success/failure. |
| `update_test` | Batched: move a list of Tests to the same folder and/or change their type in one call. |
| `update_unstructured_test_definition` | Replace the free-text body of a Generic Test. Single Test only — each Test's body differs, so batching doesn't fit. |
| `update_gherkin_test_definition` | Replace the `.feature` scenario body of a Cucumber Test. Single Test only, same reason. |

</details>

<details open>
<summary><strong>Test Set</strong> — <code>xray_tools/test_sets.py</code></summary>

| Tool | Purpose |
|---|---|
| `get_test_set` | Batched: read a list of Test Sets' key/summary and the Tests each contains, in one call. |
| `create_test_set` | Batched: create a list of Test Sets, each optionally pre-populated with Tests, in one call. |
| `delete_test_set` | **Irreversible.** Batched: permanently delete a list of Test Sets in one call. |
| `add_tests_to_test_set` | Associate Tests with a Test Set (already batched — pass multiple `test_keys`). |
| `remove_tests_from_test_set` | Remove Tests from a Test Set (already batched — pass multiple `test_keys`). |

</details>

<details open>
<summary><strong>Test Plan</strong> — <code>xray_tools/test_plans.py</code></summary>

| Tool | Purpose |
|---|---|
| `get_test_plan` | Batched: read a list of Test Plans' Tests and linked Test Executions, in one call. |
| `create_test_plan` | Batched: create a list of Test Plans, each optionally pre-populated with Tests, in one call. |
| `delete_test_plan` | **Irreversible.** Batched: permanently delete a list of Test Plans in one call. |
| `add_tests_to_test_plan` / `remove_tests_from_test_plan` | Manage which Tests belong to the plan (already batched — pass multiple `test_keys`). |
| `add_test_executions_to_test_plan` / `remove_test_executions_from_test_plan` | Manage which Test Executions are linked to the plan (already batched — pass multiple keys). |

</details>

<details open>
<summary><strong>Test Execution</strong> — <code>xray_tools/test_executions.py</code></summary>

| Tool | Purpose |
|---|---|
| `get_test_execution` | Batched: read a list of Test Executions' environments and the Tests each runs, in one call. |
| `create_test_execution` | Batched: create a list of Test Executions (each optionally with Tests + environments), in one call. Creates a Test Run per Test. |
| `delete_test_execution` | **Irreversible.** Batched: permanently delete a list of Test Executions in one call. |
| `add_tests_to_test_execution` / `remove_tests_from_test_execution` | Manage which Tests run in this execution (already batched — pass multiple `test_keys`). |
| `add_test_environments_to_test_execution` / `remove_test_environments_from_test_execution` | Manage the execution's environment tags (already batched — pass multiple environments). |

</details>

<details open>
<summary><strong>Test Run</strong> — <code>xray_tools/test_runs.py</code> — the pass/fail result record for one Test inside one Test Execution</summary>

| Tool | Purpose |
|---|---|
| `get_test_run` | Batched: fetch each run's id, status, comment, steps, defects, evidence for a list of Tests inside one Test Execution, in one call. |
| `update_test_run_status` | Batched: set PASSED/FAILED/etc (project-configured values) on a list of runs in one call. |
| `update_test_run_comment` | Batched: set/replace the same comment on a list of runs in one call. |
| `reset_test_run` | **Irreversible.** Batched: reset a list of runs (discard execution data, reload current Test definition) in one call. |
| `add_defects_to_test_run` / `remove_defects_from_test_run` | Batched: link/unlink the same bug issues across a list of runs in one call. |
| `add_evidence_to_test_run` / `remove_evidence_from_test_run` | Batched: attach/remove the same file (base64) across a list of runs in one call. |

</details>

<details open>
<summary><strong>Folders</strong> — <code>xray_tools/folders.py</code> — Test Repository tree</summary>

| Tool | Purpose |
|---|---|
| `get_folder` | List a folder's direct sub-folders (name, path, counts) and how many Tests/issues sit directly in it. Takes any Test key/id in the project (used only to resolve the numeric project id) plus a repo path. |
| `create_folder` | Create a folder at a repo path (parents auto-created). |
| `delete_folder` | **Irreversible.** Delete a folder and everything inside it. |
| `rename_folder` | Rename a folder in place. |
| `move_folder` | Move a folder to become a child of another path. |
| `remove_tests_from_folder` | Unfile one or more Tests from a folder (doesn't delete the Tests). |
| `add_issues_to_folder` / `remove_issues_from_folder` | File/unfile non-Test issues (e.g. Preconditions) into or out of a folder. |

</details>

> **Irreversible** tools talk to your live Xray Cloud project with no dry-run mode — double-check the target issue before calling them.

## Credentials

The server reads `XRAY_CLIENT_ID` and `XRAY_CLIENT_SECRET` from the process environment.

1. Jira → **Apps → Xray → Global Settings → API Keys** → generate a client id/secret pair.
2. Pass them through your MCP client's `env` block (see below).

The server exchanges them for a JWT on first use and caches it in-process for ~50 minutes,
so calls in the same session don't re-authenticate every request.

## Running

```bash
uv sync
XRAY_CLIENT_ID=... XRAY_CLIENT_SECRET=... uv run python xray.py
```

Register with your MCP client (Claude Code example):

```json
{
  "mcpServers": {
    "xray": {
      "command": "uv",
      "args": ["--directory", "C:/QaAutomation/smart-stream-learning/AI/MCP_learning/xray_mcp", "run", "python", "xray.py"],
      "env": {
        "XRAY_CLIENT_ID": "your-client-id",
        "XRAY_CLIENT_SECRET": "your-client-secret"
      }
    }
  }
}
```

## Working in this repo

- **[AGENTS.md](AGENTS.md)** — every-session rules and conventions for anyone (human or
  agent) making changes here.
- **`_MANIFEST.md`** in this folder and in `xray_tools/` — what's in that folder and why,
  kept current on purpose.
- **`python check_readiness.py`** — mechanical proof the manifests match disk and the
  server still imports/registers its tools. Run it before calling a change done.

## Not implemented (yet)

Skipped deliberately so far:

- `deleteTest`, `removeAllTestSteps` — excluded by request
- `getExpandedTests` — plural/JQL variant of `get_expanded_test`
- Inverse relation mutations — `addTestSetsToTest`, `addTestPlansToTest`, `addTestExecutionsToTest`
  (same effect achievable from the other side, e.g. `add_tests_to_test_set`)
- Step/iteration-level Test Run mutations — `updateTestRunStep*`, `updateTestRunExampleStatus`,
  `updateIterationStatus`, `setTestRunTimer`
- Preconditions, Datasets, Coverage, and config queries — not started

See **[XRAY_API_REFERENCE.md](XRAY_API_REFERENCE.md)** for the full 28-query/82-mutation catalog
and what's queued up next.
