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
def get_test_plan(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Fetch one or more Test Plans' Tests and linked Test Executions, in a single batched
    request — pass a list even for just one Test Plan, up to 100 at a time.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, tests, testExecutions }
    - not found / malformed: { key_or_id, found: false, error }
    A malformed or missing entry never fails the whole batch.
    """
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTestPlans", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_plan: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!) {
          getTestPlans(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              tests(limit: 100) {
                results { issueId jira(fields: ["key", "summary"]) }
              }
              testExecutions(limit: 100) {
                results { issueId jira(fields: ["key", "summary"]) }
              }
            }
          }
        }
        """
        data = _graphql(query, {"ids": all_ids, "limit": len(all_ids)})
        for tp in data["data"]["getTestPlans"]["results"]:
            id_to_plan[tp["issueId"]] = tp

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        tp = id_to_plan.get(issue_id)
        if not tp:
            results.append(
                {"key_or_id": item, "found": False, "error": f"No Xray Test Plan found for issue id {issue_id}"}
            )
            continue
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": tp["issueId"],
                "key": tp["jira"].get("key"),
                "summary": tp["jira"].get("summary"),
                "tests": [
                    {"issueId": t["issueId"], "key": t["jira"].get("key"), "summary": t["jira"].get("summary")}
                    for t in (tp.get("tests") or {}).get("results") or []
                ],
                "testExecutions": [
                    {"issueId": e["issueId"], "key": e["jira"].get("key"), "summary": e["jira"].get("summary")}
                    for e in (tp.get("testExecutions") or {}).get("results") or []
                ],
            }
        )
    return results


def _create_one_test_plan(spec: dict) -> dict:
    missing = [k for k in ("project_key", "summary") if k not in spec]
    if missing:
        raise ValueError(f"Missing required field(s): {', '.join(missing)}")

    test_ids = _resolve_ids(spec["test_keys"], "getTests") if spec.get("test_keys") else None
    query = """
    mutation($jira: JSON!, $testIssueIds: [String]) {
      createTestPlan(jira: $jira, testIssueIds: $testIssueIds) {
        testPlan { issueId jira(fields: ["key", "summary"]) }
        warnings
      }
    }
    """
    variables = {
        "jira": {"fields": {"project": {"key": spec["project_key"]}, "summary": spec["summary"]}},
        "testIssueIds": test_ids,
    }
    body = _graphql(query, variables)
    created = body["data"]["createTestPlan"]
    test_plan = created["testPlan"]
    return {
        "issueId": test_plan["issueId"],
        "key": test_plan["jira"].get("key"),
        "summary": test_plan["jira"].get("summary"),
        "warnings": created.get("warnings") or [],
    }


@mcp.tool()
def create_test_plan(test_plans: list[dict]) -> list[dict]:
    """
    Create one or more Test Plan issues in a single tool call — pass a list even for just
    one, up to 100 at a time. Each item is a dict: {project_key, summary, test_keys}.
    `project_key` and `summary` are required per item; `test_keys` (SIL keys or issue ids
    to pre-populate the plan with) is optional.

    Runs one Xray mutation per item internally (Xray has no bulk-create mutation) and
    returns one result per input, in the same order: {ok: true, issueId, key, summary,
    warnings} on success or {ok: false, error} on failure. A failure on one item never
    aborts the rest of the batch.
    """
    _check_batch_size(test_plans)
    return _batch(test_plans, _create_one_test_plan)


@mcp.tool()
def delete_test_plan(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Permanently delete one or more Test Plan issues — pass a list even for just one, up to
    100 at a time. Irreversible.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(issue_keys_or_ids)

    def _delete_one(issue_key_or_id: str) -> dict:
        issue_id = _resolve_id(issue_key_or_id, "getTestPlans")
        query = """
        mutation($issueId: String!) {
          deleteTestPlan(issueId: $issueId)
        }
        """
        body = _graphql(query, {"issueId": issue_id})
        return {"result": body["data"]["deleteTestPlan"]}

    return _batch(issue_keys_or_ids, _delete_one)


@mcp.tool()
def add_tests_to_test_plan(issue_key_or_id: str, test_keys: list[str]) -> dict:
    """
    Associate Tests (by SIL key or issue id) with an existing Test Plan.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestPlans")
    test_ids = _resolve_ids(test_keys, "getTests")
    query = """
    mutation($issueId: String!, $testIssueIds: [String]!) {
      addTestsToTestPlan(issueId: $issueId, testIssueIds: $testIssueIds) {
        addedTests
        warning
      }
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testIssueIds": test_ids})
    result = body["data"]["addTestsToTestPlan"]
    return {"addedTests": result.get("addedTests") or [], "warning": result.get("warning")}


@mcp.tool()
def remove_tests_from_test_plan(issue_key_or_id: str, test_keys: list[str]) -> dict:
    """
    Remove Tests (by SIL key or issue id) from a Test Plan.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestPlans")
    test_ids = _resolve_ids(test_keys, "getTests")
    query = """
    mutation($issueId: String!, $testIssueIds: [String]!) {
      removeTestsFromTestPlan(issueId: $issueId, testIssueIds: $testIssueIds)
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testIssueIds": test_ids})
    return {"result": body["data"]["removeTestsFromTestPlan"]}


@mcp.tool()
def add_test_executions_to_test_plan(issue_key_or_id: str, test_execution_keys: list[str]) -> dict:
    """
    Link Test Executions (by SIL key or issue id) to a Test Plan.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestPlans")
    exec_ids = _resolve_ids(test_execution_keys, "getTestExecutions")
    query = """
    mutation($issueId: String!, $testExecIssueIds: [String]!) {
      addTestExecutionsToTestPlan(issueId: $issueId, testExecIssueIds: $testExecIssueIds) {
        addedTestExecutions
        warning
      }
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testExecIssueIds": exec_ids})
    result = body["data"]["addTestExecutionsToTestPlan"]
    return {"addedTestExecutions": result.get("addedTestExecutions") or [], "warning": result.get("warning")}


@mcp.tool()
def remove_test_executions_from_test_plan(issue_key_or_id: str, test_execution_keys: list[str]) -> dict:
    """
    Unlink Test Executions (by SIL key or issue id) from a Test Plan.
    """
    issue_id = _resolve_id(issue_key_or_id, "getTestPlans")
    exec_ids = _resolve_ids(test_execution_keys, "getTestExecutions")
    query = """
    mutation($issueId: String!, $testExecIssueIds: [String]!) {
      removeTestExecutionsFromTestPlan(issueId: $issueId, testExecIssueIds: $testExecIssueIds)
    }
    """
    body = _graphql(query, {"issueId": issue_id, "testExecIssueIds": exec_ids})
    return {"result": body["data"]["removeTestExecutionsFromTestPlan"]}
