# Manifest — `xray_tools/`

The MCP server's implementation package. Every `*.py` file below (other than `_mcp.py` and
`client.py`) registers its functions as tools by decorating them with `@mcp.tool()`, where
`mcp` is the single shared `FastMCP("xray")` instance from `_mcp.py`. `xray.py` at the project
root imports these modules for their registration side effect, then calls `mcp.run()`.

| Path | Purpose | Tools |
|---|---|---|
| `__init__.py` | Package marker. Empty. | — |
| `_mcp.py` | The shared `FastMCP("xray")` instance every module below imports and registers onto. | — |
| `client.py` | Not a tool module. Auth (JWT fetch + ~50 min in-process cache), `_graphql()` request helper, SIL-key/issue-id resolution (`_resolve_id`, `_resolve_issue_id`, `_resolve_ids`), and batching helpers (`_check_batch_size`, `_split_keys`, `_bulk_resolve`, `_batch`) shared by every tool module. | — |
| `tests.py` | Test and Test Step operations: read/create/update a Test, manage its manual steps, edit Generic/Cucumber definition bodies. `get_test_steps`, `get_test`, `get_test_history`, `get_test_versions`, `create_test`, `update_test` are batched — one tool call for many Tests, not one call each. | `get_test_steps`, `get_test`, `get_test_history`, `get_test_versions`, `get_expanded_test`, `add_test_step`, `update_test_step`, `remove_test_step`, `create_test`, `update_test`, `update_unstructured_test_definition`, `update_gherkin_test_definition` |
| `test_sets.py` | Test Set CRUD and Test membership. `get_test_set`, `create_test_set`, `delete_test_set` are batched. | `get_test_set`, `create_test_set`, `delete_test_set`, `add_tests_to_test_set`, `remove_tests_from_test_set` |
| `test_plans.py` | Test Plan CRUD, Test membership, and linked Test Executions. `get_test_plan`, `create_test_plan`, `delete_test_plan` are batched. | `get_test_plan`, `create_test_plan`, `delete_test_plan`, `add_tests_to_test_plan`, `remove_tests_from_test_plan`, `add_test_executions_to_test_plan`, `remove_test_executions_from_test_plan` |
| `test_executions.py` | Test Execution CRUD, Test membership, and environment tags. `get_test_execution`, `create_test_execution`, `delete_test_execution` are batched. | `get_test_execution`, `create_test_execution`, `delete_test_execution`, `add_tests_to_test_execution`, `remove_tests_from_test_execution`, `add_test_environments_to_test_execution`, `remove_test_environments_from_test_execution` |
| `test_runs.py` | Test Run (pass/fail result record) status, comments, defects, and evidence — every tool here is batched (a list of run/test ids, not one). | `get_test_run`, `update_test_run_status`, `update_test_run_comment`, `reset_test_run`, `add_defects_to_test_run`, `remove_defects_from_test_run`, `add_evidence_to_test_run`, `remove_evidence_from_test_run` |
| `folders.py` | Test Repository folder browsing and management. Resolves the numeric Jira project id from a Test key/id (Xray's API has no lookup by project key), then lists/creates/renames/moves/deletes folders and files/unfiles Tests and non-Test issues into them. | `get_folder`, `create_folder`, `delete_folder`, `rename_folder`, `move_folder`, `remove_tests_from_folder`, `add_issues_to_folder`, `remove_issues_from_folder` |
| `_MANIFEST.md` | This file. | — |

47 tools total. See [`../XRAY_API_REFERENCE.md`](../XRAY_API_REFERENCE.md) for what's implemented
against the full Xray GraphQL API and what's intentionally left out.
