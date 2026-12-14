# AGENTS.md

Rules for any agent (Claude Code or otherwise) working in this repo. Read this every
session, before touching code — it's shorter than re-deriving these from scratch.

## Orientation order

1. **README.md** — what this project is, how to run it.
2. **This file** — how to work in it.
3. **`_MANIFEST.md`** in whichever folder you're editing — what's there and why.
4. **The code itself** — `xray_tools/client.py` first if you're touching anything
   auth/GraphQL-related; it's the shared foundation every tool module imports.
5. **`python check_readiness.py`** — run it before calling anything done.

## Conventions already established — follow them, don't reinvent

- **One tool module per Xray entity.** `tests.py`, `test_sets.py`, `test_plans.py`,
  `test_executions.py`, `test_runs.py`. A new entity (Preconditions, Folders, Datasets, ...)
  gets its own module, imported from `xray.py`, not bolted onto an existing one.
- **Every tool function**: decorated with `@mcp.tool()`, takes a SIL key or numeric Jira
  issue id (never require the caller to pre-resolve one), has a docstring written for an
  LLM caller — plain English, states what it returns, notes anything irreversible.
- **Key/id resolution** goes through `client._resolve_id(key_or_id, query_field)` —
  never hand-roll another JQL lookup. It validates the key format before it touches the
  network (see the injection note below); don't bypass that.
- **All GraphQL variables, never string-interpolate user input into query text.** The one
  legitimate exception is `query_field` in `_resolve_id`, and that's always a hardcoded
  literal from our own call sites, never caller-supplied.
- **Errors are actionable.** Raise `ValueError` for bad input, let `RuntimeError` from
  `client._graphql`/`_raise_for_status` propagate Xray's actual error body. Don't catch and
  swallow either — the caller (often an LLM) needs the real reason to self-correct.
- **Return shapes**: normalize GraphQL responses into flat dicts with plain keys
  (`issueId`, `key`, `summary`, ...), not raw passthrough of Xray's nested response.
- **Tools take a list, not a single item, wherever the operation can plausibly run on more
  than one thing at once** (`get_test`, `create_test`, `delete_test_set`, `update_test_run_status`,
  ...). One tool call for N items beats N tool calls. Use `client._check_batch_size` (caps at
  100, matching Xray's own per-request limit), `client._split_keys` + `client._bulk_resolve`
  for read-side batching (one JQL `key in (...)` round trip, not one per key), and
  `client._batch` for mutation-side batching (Xray has no bulk create/delete/update mutation,
  so this loops internally — but it's still one tool call, and one bad item never aborts the
  rest: each result comes back tagged `found`/`ok` plus an `error`, in the same input order).
  Exceptions where batching doesn't fit: per-step tools (`add_test_step`, `update_test_step`,
  `remove_test_step` — a step belongs to one Test), and definition-body updates
  (`update_unstructured_test_definition`, `update_gherkin_test_definition` — each Test's body
  is necessarily different content, so there's nothing to usefully batch).

## Before you finish a change

- `python -m py_compile xray.py xray_tools/*.py` — must pass.
- `python check_readiness.py` — must pass. If you added/removed/renamed a file in a
  folder that has a `_MANIFEST.md`, update that manifest in the same change; the check
  will catch it if you forget.
- If you added tools, update the relevant `_MANIFEST.md` tool list **and** the README
  tool-count badge/tables **and** `XRAY_API_REFERENCE.md`'s status column.

## What's deliberately not implemented

See `XRAY_API_REFERENCE.md` for the full Xray GraphQL catalog and status. Don't assume
something is missing by accident — check there first; it explains what was skipped and why
(mostly: inverse-direction relation mutations that duplicate an already-implemented
forward direction, and step/iteration-level Test Run mutations not yet requested).
