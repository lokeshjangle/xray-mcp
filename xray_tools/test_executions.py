from ._mcp import mcp
from .client import (
    _batch,
    _bulk_resolve,
    _check_batch_size,
    _graphql,
    _resolve_id,
    _resolve_ids,
    _split_keys,
)


@mcp.tool()
def get_test_execution(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Fetch one or more Test Executions' environments and the Tests each runs, in a single
    batched request — pass a list even for just one Test Execution, up to 100 at a time.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, testEnvironments, tests }
    - not found / malformed: { key_or_id, found: false, error }
    A malformed or missing entry never fails the whole batch.
    """
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTestExecutions", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_exec: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!) {
          getTestExecutions(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              testEnvironments
              tests(limit: 100) {
                results { issueId jira(fields: ["key", "summary"]) }
              }
            }
          }
        }
        """
        data = _graphql(query, {"ids": all_ids, "limit": len(all_ids)})
        for te in data["data"]["getTestExecutions"]["results"]:
            id_to_exec[te["issueId"]] = te

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        te = id_to_exec.get(issue_id)
        if not te:
            results.append(
                {
                    "key_or_id": item,
                    "found": False,
                    "error": f"No Xray Test Execution found for issue id {issue_id}",
                }
            )
            continue
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": te["issueId"],
                "key": te["jira"].get("key"),
                "summary": te["jira"].get("summary"),
                "testEnvironments": te.get("testEnvironments") or [],
                "tests": [
                    {"issueId": t["issueId"], "key": t["jira"].get("key"), "summary": t["jira"].get("summary")}
                    for t in (te.get("tests") or {}).get("results") or []
                ],
            }
        )
    return results


def _create_one_test_execution(spec: dict) -> dict:
    missing = [k for k in ("project_key", "summary") if k not in spec]
    if missing:
        raise ValueError(f"Missing required field(s): {', '.join(missing)}")

    test_ids = _resolve_ids(spec["test_keys"], "getTests") if spec.get("test_keys") else None
    query = """
    mutation($jira: JSON!, $testIssueIds: [String], $testEnvironments: [String]) {
      createTestExecution(jira: $jira, testIssueIds: $testIssueIds, testEnvironments: $testEnvironments) {
        testExecution { issueId jira(fields: ["key", "summary"]) }
        createdTestEnvironments
        warnings
      }
    }
    """
    variables = {
        "jira": {"fields": {"project": {"key": spec["project_key"]}, "summary": spec["summary"]}},
        "testIssueIds": test_ids,
        "testEnvironments": spec.get("test_environments"),
    }
    body = _graphql(query, variables)
    created = body["data"]["createTestExecution"]
    test_exec = created["testExecution"]
    return {
        "issueId": test_exec["issueId"],
        "key": test_exec["jira"].get("key"),
        "summary": test_exec["jira"].get("summary"),
        "createdTestEnvironments": created.get("createdTestEnvironments") or [],
        "warnings": created.get("warnings") or [],
    }


@mcp.tool()
def create_test_execution(test_executions: list[dict]) -> list[dict]:
    """
    Create one or more Test Execution issues in a single tool call — pass a list even for
    just one, up to 100 at a time. Each item is a dict: {project_key, summary, test_keys,
    test_environments}. `project_key` and `summary` are required per item; `test_keys`
    (SIL keys or issue ids to pre-populate the execution with — creates a Test Run for
    each) and `test_environments` are optional.

    Runs one Xray mutation per item internally (Xray has no bulk-create mutation) and
    returns one result per input, in the same order: {ok: true, issueId, key, summary,
    createdTestEnvironments, warnings} on success or {ok: false, error} on failure. A
    failure on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_executions)
    return _batch(test_executions, _create_one_test_execution)


@mcp.tool()
def delete_test_execution(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Permanently delete one or more Test Execution issues — pass a list even for just one,
    up to 100 at a time. Irreversible.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(issue_keys_or_ids)

    def _delete_one(issue_key_or_id: str) -> dict:
        issue_id = _resolve_id(issue_key_or_id, "getTestExecutions")
        query = """
        mutation($issueId: String!) {
          deleteTestExecution(issueId: $issueId)
        }
        """
        body = _graphql(query, {"issueId": issue_id})
        return {"result": body["data"]["deleteTestExecution"]}

    return _batch(issue_keys_or_ids, _delete_one)


@mcp.tool()
def add_tests_to_test_execution(issue_key_or_id: str, test_keys: list[str]) -> dict:
    """
    Add Tests (by SIL key or issue id) to a Test Execution, creating a Test Run for each.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestExecutions")
    test_ids = _resolve_ids(test_keys, "getTests")
    query = """
    mutation($issueId: String!, $testIssueIds: [String]!) {
      addTestsToTestExecution(issueId: $issueId, testIssueIds: $testIssueIds) {
        addedTests
        warning
      }
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testIssueIds": test_ids})
    result = body["data"]["addTestsToTestExecution"]
    return {"addedTests": result.get("addedTests") or [], "warning": result.get("warning")}


@mcp.tool()
def remove_tests_from_test_execution(issue_key_or_id: str, test_keys: list[str]) -> dict:
    """
    Remove Tests (by SIL key or issue id) from a Test Execution.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestExecutions")
    test_ids = _resolve_ids(test_keys, "getTests")
    query = """
    mutation($issueId: String!, $testIssueIds: [String]!) {
      removeTestsFromTestExecution(issueId: $issueId, testIssueIds: $testIssueIds)
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testIssueIds": test_ids})
    return {"result": body["data"]["removeTestsFromTestExecution"]}


@mcp.tool()
def add_test_environments_to_test_execution(issue_key_or_id: str, test_environments: list[str]) -> dict:
    """
    Add Test Environments (e.g. "android", "ios") to a Test Execution. Environment
    names not already known to the project are created automatically.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestExecutions")
    query = """
    mutation($issueId: String!, $testEnvironments: [String]!) {
      addTestEnvironmentsToTestExecution(issueId: $issueId, testEnvironments: $testEnvironments) {
        associatedTestEnvironments
        createdTestEnvironments
        warning
      }
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testEnvironments": test_environments})
    result = body["data"]["addTestEnvironmentsToTestExecution"]
    return {
        "associatedTestEnvironments": result.get("associatedTestEnvironments") or [],
        "createdTestEnvironments": result.get("createdTestEnvironments") or [],
        "warning": result.get("warning"),
    }


@mcp.tool()
def remove_test_environments_from_test_execution(issue_key_or_id: str, test_environments: list[str]) -> dict:
    """
    Remove Test Environments from a Test Execution.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestExecutions")
    query = """
    mutation($issueId: String!, $testEnvironments: [String]!) {
      removeTestEnvironmentsFromTestExecution(issueId: $issueId, testEnvironments: $testEnvironments)
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testEnvironments": test_environments})
    return {"result": body["data"]["removeTestEnvironmentsFromTestExecution"]}
