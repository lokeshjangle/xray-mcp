from typing import Any

from ._mcp import mcp
from .client import (
    _UPLOAD_TIMEOUT_SECONDS,
    _attachment_input,
    _batch,
    _bulk_resolve,
    _check_batch_size,
    _graphql,
    _resolve_issue_id,
    _split_keys,
)


@mcp.tool()
def get_test_steps(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Fetch the ordered manual test steps for one or more Jira/Xray Test issues in a single
    batched request — pass a list even for just one Test. Accepts SIL keys (e.g. "SIL-4577")
    and numeric Jira issue ids, mixed freely, up to 100 at a time.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, testType, steps }
    - not found / malformed: { key_or_id, found: false, error }
    Each step carries `attachments: [{id, filename}]` — the ids `update_test_step` removes by.
    Steps are those of the DEFAULT Test version; use `get_test_versions` for other versions.
    A malformed or missing entry never fails the whole batch.
    """
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_test: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!) {
          getTests(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              testType { name }
              steps { id action data result attachments { id filename } }
            }
          }
        }
        """
        data = _graphql(query, {"ids": all_ids, "limit": len(all_ids)})
        for t in data["data"]["getTests"]["results"]:
            id_to_test[t["issueId"]] = t

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        t = id_to_test.get(issue_id)
        if not t:
            results.append(
                {"key_or_id": item, "found": False, "error": f"No Xray Test found for issue id {issue_id}"}
            )
            continue
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": t["issueId"],
                "key": t["jira"].get("key"),
                "summary": t["jira"].get("summary"),
                "testType": (t.get("testType") or {}).get("name"),
                "steps": t.get("steps") or [],
            }
        )
    return results


@mcp.tool()
def get_test(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    Fetch full details (type, Gherkin/unstructured definition body, manual steps, linked
    preconditions) for one or more Tests in a single batched request — pass a list even for
    just one Test. Accepts SIL keys and numeric Jira issue ids, mixed freely, up to 100 at a time.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, testType, gherkin,
      unstructured, steps, preconditions }
    - not found / malformed: { key_or_id, found: false, error }
    A malformed or missing entry never fails the whole batch.
    """
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_test: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!) {
          getTests(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              testType { name kind }
              gherkin
              unstructured
              steps { id action data result attachments { id filename } }
              preconditions(limit: 100) {
                results { issueId jira(fields: ["key", "summary"]) }
              }
            }
          }
        }
        """
        data = _graphql(query, {"ids": all_ids, "limit": len(all_ids)})
        for t in data["data"]["getTests"]["results"]:
            id_to_test[t["issueId"]] = t

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        t = id_to_test.get(issue_id)
        if not t:
            results.append(
                {"key_or_id": item, "found": False, "error": f"No Xray Test found for issue id {issue_id}"}
            )
            continue
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": t["issueId"],
                "key": t["jira"].get("key"),
                "summary": t["jira"].get("summary"),
                "testType": (t.get("testType") or {}).get("name"),
                "gherkin": t.get("gherkin"),
                "unstructured": t.get("unstructured"),
                "steps": t.get("steps") or [],
                "preconditions": [
                    {"issueId": p["issueId"], "key": p["jira"].get("key")}
                    for p in (t.get("preconditions") or {}).get("results") or []
                ],
            }
        )
    return results


@mcp.tool()
def get_test_history(issue_keys_or_ids: list[str], limit: int = 100, start: int = 0) -> list[dict]:
    """
    Fetch the Xray History of one or more Tests — the same entries as the "Xray History"
    tab in Jira: step edits, folder moves, Test Executions/Test Plans added or removed,
    Test version changes. Pass a list even for just one Test, up to 100 at a time; SIL keys
    and numeric Jira issue ids can be mixed. Read-only.

    `limit` (1-100, Xray's max) and `start` page through each Test's history; compare
    `total` with start + len(history) to know whether more pages exist.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, total, start,
      history: [{ date, user, action, version, changes: [{field, change}] }] }
    - not found / malformed: { key_or_id, found: false, error }
    A malformed or missing entry never fails the whole batch.

    Reading the entries (as Xray returns them — unlike the Jira tab, nothing is resolved):
    - history is oldest first; `date` is ISO-8601 UTC (e.g. "2026-10-07T11:06:56.267Z").
    - `user` is a Jira accountId (e.g. "712020:dddefc2c-..."), not a display name — resolve it
      with the Atlassian MCP (e.g. getJiraUser) if a name is needed.
    - numbers inside `change`, e.g. "Added: 855721" on "Link With Test Execution" / "Link With
      Test Plan", are numeric Jira issue ids, not keys — pass them to get_test_execution /
      get_test_plan (both accept numeric ids) or the Atlassian MCP to get the SIL-/SMA- key.
    - `version` is null unless the Test uses Xray Test versioning.
    """
    if not 1 <= limit <= 100:
        raise ValueError(f"limit must be between 1 and 100 (Xray's max), got {limit}.")
    if start < 0:
        raise ValueError(f"start must be >= 0, got {start}.")
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_test: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!, $historyLimit: Int!, $historyStart: Int) {
          getTests(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              history(limit: $historyLimit, start: $historyStart) {
                total
                start
                results { date user action version changes { field change } }
              }
            }
          }
        }
        """
        data = _graphql(
            query,
            {"ids": all_ids, "limit": len(all_ids), "historyLimit": limit, "historyStart": start},
        )
        for t in data["data"]["getTests"]["results"]:
            id_to_test[t["issueId"]] = t

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        t = id_to_test.get(issue_id)
        if not t:
            results.append(
                {"key_or_id": item, "found": False, "error": f"No Xray Test found for issue id {issue_id}"}
            )
            continue
        history = t.get("history") or {}
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": t["issueId"],
                "key": t["jira"].get("key"),
                "summary": t["jira"].get("summary"),
                "total": history.get("total"),
                "start": history.get("start"),
                "history": [
                    {
                        "date": h.get("date"),
                        "user": h.get("user"),
                        "action": h.get("action"),
                        "version": h.get("version"),
                        "changes": h.get("changes") or [],
                    }
                    for h in history.get("results") or []
                ],
            }
        )
    return results


@mcp.tool()
def get_test_versions(issue_keys_or_ids: list[str]) -> list[dict]:
    """
    List the Test versions of one or more Tests (the "Version: v1 DEFAULT" dropdown in Jira),
    each with its own manual steps — pass a list even for just one Test, up to 100 at a time;
    SIL keys and numeric Jira issue ids can be mixed. Read-only.

    Returns one entry per input, in the same order:
    - found: { key_or_id, found: true, issueId, key, summary, total, versions: [{ id, name,
      default, archived, lastModified, testType, steps: [{id, action, data, result,
      attachments: [{id, filename}]}] }] }
    - not found / malformed: { key_or_id, found: false, error }

    Use a version's `id` as `version_id` in add_test_step / update_unstructured_test_definition /
    update_gherkin_test_definition to target that version instead of the default. To edit or
    remove a step of a given version, pass that step's `id` (from its version's `steps`) to
    update_test_step / remove_test_step — Xray's API takes only a step id for those. Up to 100 versions
    per Test; `total` says how many exist. Xray's API cannot create, archive or change the
    default version — do that in the Jira UI.
    """
    _check_batch_size(issue_keys_or_ids)
    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_test: dict[str, dict] = {}
    if all_ids:
        query = """
        query($ids: [String], $limit: Int!) {
          getTests(issueIds: $ids, limit: $limit) {
            results {
              issueId
              jira(fields: ["key", "summary"])
              testVersions(limit: 100) {
                total
                results {
                  id name default archived lastModified
                  testType { name }
                  steps { id action data result attachments { id filename } }
                }
              }
            }
          }
        }
        """
        data = _graphql(query, {"ids": all_ids, "limit": len(all_ids)})
        for t in data["data"]["getTests"]["results"]:
            id_to_test[t["issueId"]] = t

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        t = id_to_test.get(issue_id)
        if not t:
            results.append(
                {"key_or_id": item, "found": False, "error": f"No Xray Test found for issue id {issue_id}"}
            )
            continue
        versions = t.get("testVersions") or {}
        results.append(
            {
                "key_or_id": item,
                "found": True,
                "issueId": t["issueId"],
                "key": t["jira"].get("key"),
                "summary": t["jira"].get("summary"),
                "total": versions.get("total"),
                "versions": [
                    {
                        "id": v.get("id"),
                        "name": v.get("name"),
                        "default": v.get("default"),
                        "archived": v.get("archived"),
                        "lastModified": v.get("lastModified"),
                        "testType": (v.get("testType") or {}).get("name"),
                        "steps": v.get("steps") or [],
                    }
                    for v in versions.get("results") or []
                ],
            }
        )
    return results


@mcp.tool()
def get_expanded_test(issue_key_or_id: str) -> dict:
    """
    Like `get_test`, but for Manual tests that call other tests as steps: each step is
    resolved inline and annotated with `calledTestIssueId` so nested test structure is
    visible without extra lookups.
    """
    issue_id = _resolve_issue_id(issue_key_or_id)
    query = """
    query($issueId: String!) {
      getExpandedTest(issueId: $issueId) {
        issueId
        jira(fields: ["key", "summary"])
        testType { name kind }
        steps { id action data result calledTestIssueId }
        warnings
      }
    }
    """
    data = _graphql(query, {"issueId": issue_id})
    t = data["data"]["getExpandedTest"]
    return {
        "issueId": t["issueId"],
        "key": t["jira"].get("key"),
        "summary": t["jira"].get("summary"),
        "testType": (t.get("testType") or {}).get("name"),
        "steps": t.get("steps") or [],
        "warnings": t.get("warnings") or [],
    }


@mcp.tool()
def add_test_step(
    issue_key_or_id: str,
    action: str,
    data: str = "",
    result: str = "",
    at_position: int | None = None,
    attachments: list[dict] | None = None,
    version_id: int | None = None,
) -> dict:
    """
    Add a manual test step to a Test. Appends by default; pass `at_position` (1-indexed)
    to insert at a specific slot. `version_id` targets a Test version (ids from
    `get_test_versions`); omit it to add to the default version. `attachments` optionally
    attaches files to the step: each item is {"file_path": "..."} (read and encoded by the
    server; filename/mime_type inferred unless given) or {"filename", "mime_type",
    "base64_data"}. Returns the created step's id + warnings.
    """
    issue_id = _resolve_issue_id(issue_key_or_id)

    step_input: dict[str, Any] = {"action": action}
    if data:
        step_input["data"] = data
    if result:
        step_input["result"] = result
    if attachments:
        step_input["attachments"] = [_attachment_input(a) for a in attachments]

    # $position / $versionId are sent only when set: an unset GraphQL variable leaves the
    # argument out entirely, so Xray appends / uses the default version.
    query = """
    mutation($issueId: String!, $step: CreateStepInput!, $position: Int, $versionId: Int) {
      addTestStep(issueId: $issueId, step: $step, position: $position, versionId: $versionId) {
        id
        action
        data
        result
      }
    }
    """
    variables: dict[str, Any] = {"issueId": issue_id, "step": step_input}
    if at_position is not None:
        variables["position"] = at_position
    if version_id is not None:
        variables["versionId"] = version_id

    body = _graphql(query, variables, timeout=_UPLOAD_TIMEOUT_SECONDS if attachments else 60)
    return body["data"]["addTestStep"]


@mcp.tool()
def update_test_step(
    step_id: str,
    action: str | None = None,
    data: str | None = None,
    result: str | None = None,
    add_attachments: list[dict] | None = None,
    remove_attachment_ids: list[str] | None = None,
) -> dict:
    """
    Update one or more fields (action / data / result) on an existing step by its step id,
    and/or add or remove its file attachments. Fetch step ids and attachment ids first via
    `get_test_steps` (default version) or `get_test_versions` (any version). Xray's
    updateTestStep takes no version argument, so to edit a step of a non-default version use
    the step id listed under that version. `add_attachments` items are {"file_path": "..."} or {"filename",
    "mime_type", "base64_data"}, same as `add_test_step`. Removing an attachment is
    irreversible. Returns any warnings from Xray.
    """
    step: dict[str, Any] = {}
    if action is not None:
        step["action"] = action
    if data is not None:
        step["data"] = data
    if result is not None:
        step["result"] = result
    attachment_ops: dict[str, Any] = {}
    if add_attachments:
        attachment_ops["add"] = [_attachment_input(a) for a in add_attachments]
    if remove_attachment_ids:
        attachment_ops["removeIds"] = remove_attachment_ids
    if attachment_ops:
        step["attachments"] = attachment_ops
    if not step:
        raise ValueError(
            "Provide at least one of action / data / result / add_attachments / remove_attachment_ids to update."
        )

    query = """
    mutation($stepId: String!, $step: UpdateStepInput!) {
      updateTestStep(stepId: $stepId, step: $step) {
        warnings
      }
    }
    """
    body = _graphql(
        query,
        {"stepId": step_id, "step": step},
        timeout=_UPLOAD_TIMEOUT_SECONDS if add_attachments else 60,
    )
    return {"warnings": body["data"]["updateTestStep"].get("warnings") or []}


@mcp.tool()
def remove_test_step(step_id: str) -> dict:
    """
    Delete a manual test step by its step id. Later steps renumber automatically. Irreversible.
    For a non-default Test version, take the step id from `get_test_versions`.
    """
    query = """
    mutation($stepId: String!) {
      removeTestStep(stepId: $stepId)
    }
    """
    body = _graphql(query, {"stepId": step_id})
    return {"result": body["data"]["removeTestStep"]}


def _create_one_test(spec: dict) -> dict:
    missing = [k for k in ("project_key", "summary", "steps") if k not in spec]
    if missing:
        raise ValueError(f"Missing required field(s): {', '.join(missing)}")

    jira_fields: dict[str, Any] = {
        "project": {"key": spec["project_key"]},
        "summary": spec["summary"],
    }
    if spec.get("priority"):
        jira_fields["priority"] = {"name": spec["priority"]}
    if spec.get("labels"):
        jira_fields["labels"] = spec["labels"]
    if spec.get("sub_team"):
        jira_fields["customfield_10069"] = {"value": spec["sub_team"]}

    query = """
    mutation($jira: JSON!, $steps: [CreateStepInput], $folder: String, $testType: UpdateTestTypeInput) {
      createTest(testType: $testType, steps: $steps, folderPath: $folder, jira: $jira) {
        test {
          issueId
          jira(fields: ["key", "summary"])
        }
        warnings
      }
    }
    """
    steps = [
        {**s, "attachments": [_attachment_input(a) for a in s["attachments"]]} if s.get("attachments") else s
        for s in spec["steps"]
    ]
    variables = {
        "jira": {"fields": jira_fields},
        "steps": steps,
        "folder": spec.get("folder_path"),
        "testType": {"name": spec.get("test_type", "Manual")},
    }
    has_attachments = any(s.get("attachments") for s in spec["steps"])
    body = _graphql(query, variables, timeout=_UPLOAD_TIMEOUT_SECONDS if has_attachments else 60)
    created = body["data"]["createTest"]
    test = created["test"]
    return {
        "issueId": test["issueId"],
        "key": test["jira"].get("key"),
        "summary": test["jira"].get("summary"),
        "warnings": created.get("warnings") or [],
    }


@mcp.tool()
def create_test(tests: list[dict]) -> list[dict]:
    """
    Create one or more Xray Test issues in a single tool call — pass a list even for just
    one Test, up to 100 at a time. Each item is a dict with the same fields as a single
    create: {project_key, summary, steps, folder_path, priority, labels, sub_team, test_type}.
    `project_key`, `summary`, and `steps` are required per item; the rest are optional.
    `steps` items look like {"action": "...", "data": "...", "result": "..."}, plus an
    optional "attachments" list per step — each {"file_path": "..."} or {"filename",
    "mime_type", "base64_data"}, same as `add_test_step`. `sub_team` maps to Jira
    customfield_10069 (e.g. "AI-services").

    Runs one Xray mutation per item internally (Xray has no bulk-create mutation) and
    returns one result per input, in the same order: {ok: true, issueId, key, summary,
    warnings} on success or {ok: false, error} on failure. A failure on one item never
    aborts the rest of the batch.
    """
    _check_batch_size(tests)
    return _batch(tests, _create_one_test)


@mcp.tool()
def update_test(
    issue_keys_or_ids: list[str],
    folder_path: str | None = None,
    test_type: str | None = None,
) -> list[dict]:
    """
    Move one or more Tests to a different Xray folder and/or change their type (e.g. Manual
    → Cucumber) — pass a list even for just one Test, up to 100 at a time. The same
    folder_path/test_type is applied to every Test in the batch. At least one of
    folder_path/test_type must be provided.

    Xray has no single "update test" mutation; this runs `updateTestType` and/or
    `addTestsToFolder` internally — the folder move is one call per distinct project in the
    batch (not one per Test), so a 100-item batch stays a handful of round trips instead of
    hundreds — and returns one result per input, in the same order: {ok: true, issueId, key,
    warnings} on success or {ok: false, error} on failure. A failure isolated to one Test
    (e.g. an unresolvable key) never aborts the rest of the batch; a failure moving a whole
    project's group of Tests to the folder does affect every Test in that group.
    """
    if not folder_path and not test_type:
        raise ValueError("Provide folder_path and/or test_type to update.")
    _check_batch_size(issue_keys_or_ids)

    numeric_ids, keys_to_resolve, errors = _split_keys(issue_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_ids = numeric_ids + list(key_to_id.values())
    id_to_jira: dict[str, dict] = {}
    if all_ids:
        info_query = """
        query($ids: [String], $limit: Int!) {
          getTests(issueIds: $ids, limit: $limit) {
            results { issueId jira(fields: ["key", "project"]) }
          }
        }
        """
        info_data = _graphql(info_query, {"ids": all_ids, "limit": len(all_ids)})
        for t in info_data["data"]["getTests"]["results"]:
            id_to_jira[t["issueId"]] = t["jira"]

    failed: dict[str, str] = {
        issue_id: f"No Xray Test found for issue id {issue_id}"
        for issue_id in all_ids
        if issue_id not in id_to_jira
    }
    warnings_by_id: dict[str, list[str]] = {issue_id: [] for issue_id in all_ids}

    if test_type:
        type_query = """
        mutation($issueId: String!, $testType: UpdateTestTypeInput!) {
          updateTestType(issueId: $issueId, testType: $testType) { issueId }
        }
        """
        for issue_id in all_ids:
            if issue_id in failed:
                continue
            try:
                _graphql(type_query, {"issueId": issue_id, "testType": {"name": test_type}})
            except Exception as exc:  # noqa: BLE001 - isolate per-item, don't kill the batch
                failed[issue_id] = str(exc)

    if folder_path:
        by_project: dict[str, list[str]] = {}
        for issue_id in all_ids:
            if issue_id in failed:
                continue
            project_id = (id_to_jira[issue_id].get("project") or {}).get("id")
            if not project_id:
                failed[issue_id] = f"Could not resolve project id for issue id {issue_id}"
                continue
            by_project.setdefault(project_id, []).append(issue_id)

        folder_query = """
        mutation($projectId: String, $path: String!, $testIssueIds: [String]!) {
          addTestsToFolder(projectId: $projectId, path: $path, testIssueIds: $testIssueIds) {
            warnings
          }
        }
        """
        for project_id, ids in by_project.items():
            try:
                body = _graphql(
                    folder_query,
                    {"projectId": project_id, "path": folder_path, "testIssueIds": ids},
                )
                group_warnings = body["data"]["addTestsToFolder"].get("warnings") or []
                for issue_id in ids:
                    warnings_by_id[issue_id].extend(group_warnings)
            except Exception as exc:  # noqa: BLE001 - isolate per-project-group, don't kill other groups
                for issue_id in ids:
                    failed[issue_id] = str(exc)

    results: list[dict] = []
    for item in issue_keys_or_ids:
        if item in errors:
            results.append({"ok": False, "error": errors[item]})
            continue
        issue_id = item if item.isdigit() else key_to_id[item]
        if issue_id in failed:
            results.append({"ok": False, "error": failed[issue_id]})
            continue
        results.append(
            {
                "ok": True,
                "issueId": issue_id,
                "key": id_to_jira[issue_id].get("key"),
                "warnings": warnings_by_id[issue_id],
            }
        )
    return results


@mcp.tool()
def update_unstructured_test_definition(
    issue_key_or_id: str,
    unstructured: str,
    version_id: int | None = None,
) -> dict:
    """
    Replace the free-text definition body of a Generic Test. `version_id` targets a
    specific Test version; omit it to update the default version.
    """
    issue_id = _resolve_issue_id(issue_key_or_id)
    query = """
    mutation($issueId: String!, $unstructured: String!, $versionId: Int) {
      updateUnstructuredTestDefinition(issueId: $issueId, unstructured: $unstructured, versionId: $versionId) {
        issueId
        unstructured
      }
    }
    """
    variables: dict[str, Any] = {"issueId": issue_id, "unstructured": unstructured}
    if version_id is not None:
        variables["versionId"] = version_id
    body = _graphql(query, variables)
    updated = body["data"]["updateUnstructuredTestDefinition"]
    return {"issueId": updated["issueId"], "unstructured": updated.get("unstructured")}


@mcp.tool()
def update_gherkin_test_definition(
    issue_key_or_id: str,
    gherkin: str,
    version_id: int | None = None,
) -> dict:
    """
    Replace the Gherkin (.feature) scenario body of a Cucumber Test. `version_id` targets
    a specific Test version; omit it to update the default version.
    """
    issue_id = _resolve_issue_id(issue_key_or_id)
    query = """
    mutation($issueId: String!, $gherkin: String!, $versionId: Int) {
      updateGherkinTestDefinition(issueId: $issueId, gherkin: $gherkin, versionId: $versionId) {
        issueId
        gherkin
      }
    }
    """
    variables: dict[str, Any] = {"issueId": issue_id, "gherkin": gherkin}
    if version_id is not None:
        variables["versionId"] = version_id
    body = _graphql(query, variables)
    updated = body["data"]["updateGherkinTestDefinition"]
    return {"issueId": updated["issueId"], "gherkin": updated.get("gherkin")}
