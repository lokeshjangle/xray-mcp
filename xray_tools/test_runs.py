from ._mcp import mcp
from .client import (
    _UPLOAD_TIMEOUT_SECONDS,
    _batch,
    _bulk_resolve,
    _check_batch_size,
    _graphql,
    _resolve_id,
    _split_keys,
)


@mcp.tool()
def get_test_run(test_keys_or_ids: list[str], test_execution_key_or_id: str) -> list[dict]:
    """
    Fetch Test Runs — the result record for each Test inside one Test Execution — in a
    single batched request. Pass a list of Tests even for just one, up to 100 at a time,
    plus the single Test Execution they all belong to.

    Returns one entry per input Test, in the same order:
    - found: { key_or_id, found: true, id, status, comment, startedOn, finishedOn,
      defects, evidence, steps } — `id` is the run id needed by update_test_run_status /
      add_defects_to_test_run / add_evidence_to_test_run / reset_test_run
    - not found / malformed: { key_or_id, found: false, error }
    A malformed or missing entry never fails the whole batch.
    """
    _check_batch_size(test_keys_or_ids)
    exec_id = _resolve_id(test_execution_key_or_id, "getTestExecutions")

    numeric_ids, keys_to_resolve, errors = _split_keys(test_keys_or_ids)
    key_to_id = _bulk_resolve(keys_to_resolve, "getTests", errors)

    all_test_ids = numeric_ids + list(key_to_id.values())
    id_to_run: dict[str, dict] = {}
    if all_test_ids:
        query = """
        query($testIds: [String], $execIds: [String], $limit: Int!) {
          getTestRuns(testIssueIds: $testIds, testExecIssueIds: $execIds, limit: $limit) {
            results {
              id
              test { issueId }
              status { name color }
              comment
              startedOn
              finishedOn
              defects
              evidence { id filename }
              steps { id action data result status { name } }
            }
          }
        }
        """
        data = _graphql(query, {"testIds": all_test_ids, "execIds": [exec_id], "limit": len(all_test_ids)})
        for r in data["data"]["getTestRuns"]["results"]:
            id_to_run[r["test"]["issueId"]] = r

    results: list[dict] = []
    for item in test_keys_or_ids:
        if item in errors:
            results.append({"key_or_id": item, "found": False, "error": errors[item]})
            continue
        test_id = item if item.isdigit() else key_to_id[item]
        r = id_to_run.get(test_id)
        if not r:
            results.append(
                {
                    "key_or_id": item,
                    "found": False,
                    "error": f"No Test Run found for test {item} in execution {test_execution_key_or_id}",
                }
            )
            continue
        results.append({"key_or_id": item, "found": True, **{k: v for k, v in r.items() if k != "test"}})
    return results


@mcp.tool()
def update_test_run_status(test_run_ids: list[str], status: str) -> list[dict]:
    """
    Set the status (e.g. "PASSED", "FAILED", "TODO" — exact values depend on project
    config) on one or more Test Runs — pass a list even for just one, up to 100 at a time.
    Get run ids from `get_test_run`.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _update_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $status: String!) {
          updateTestRunStatus(id: $id, status: $status)
        }
        """
        body = _graphql(query, {"id": test_run_id, "status": status})
        return {"result": body["data"]["updateTestRunStatus"]}

    return _batch(test_run_ids, _update_one)


@mcp.tool()
def update_test_run_comment(test_run_ids: list[str], comment: str) -> list[dict]:
    """
    Set/replace the comment on one or more Test Runs — pass a list even for just one, up
    to 100 at a time. The same comment text is applied to every run in the batch.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _update_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $comment: String!) {
          updateTestRunComment(id: $id, comment: $comment)
        }
        """
        body = _graphql(query, {"id": test_run_id, "comment": comment})
        return {"result": body["data"]["updateTestRunComment"]}

    return _batch(test_run_ids, _update_one)


@mcp.tool()
def reset_test_run(test_run_ids: list[str]) -> list[dict]:
    """
    Reset one or more Test Runs — pass a list even for just one, up to 100 at a time.
    Reloads each Test's current definition and discards its existing execution data
    (status, comment, step results). Irreversible.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _reset_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!) {
          resetTestRun(id: $id)
        }
        """
        body = _graphql(query, {"id": test_run_id})
        return {"result": body["data"]["resetTestRun"]}

    return _batch(test_run_ids, _reset_one)


@mcp.tool()
def add_defects_to_test_run(test_run_ids: list[str], issues: list[str]) -> list[dict]:
    """
    Link the same defect/bug issues (keys or ids) to one or more Test Runs — pass a list
    even for just one run, up to 100 at a time. Typically used after marking runs FAILED.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, addedDefects, warnings} on success or {ok: false, error} on
    failure. A failure on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _add_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $issues: [String]!) {
          addDefectsToTestRun(id: $id, issues: $issues) {
            addedDefects
            warnings
          }
        }
        """
        body = _graphql(query, {"id": test_run_id, "issues": issues})
        result = body["data"]["addDefectsToTestRun"]
        return {"addedDefects": result.get("addedDefects") or [], "warnings": result.get("warnings") or []}

    return _batch(test_run_ids, _add_one)


@mcp.tool()
def remove_defects_from_test_run(test_run_ids: list[str], issues: list[str]) -> list[dict]:
    """
    Unlink the same defect/bug issues (keys or ids) from one or more Test Runs — pass a
    list even for just one run, up to 100 at a time.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, result} on success or {ok: false, error} on failure. A failure
    on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _remove_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $issues: [String]!) {
          removeDefectsFromTestRun(id: $id, issues: $issues)
        }
        """
        body = _graphql(query, {"id": test_run_id, "issues": issues})
        return {"result": body["data"]["removeDefectsFromTestRun"]}

    return _batch(test_run_ids, _remove_one)


@mcp.tool()
def add_evidence_to_test_run(test_run_ids: list[str], filename: str, mime_type: str, base64_data: str) -> list[dict]:
    """
    Attach the same piece of evidence (screenshot, log file, etc.) to one or more Test
    Runs — pass a list even for just one run, up to 100 at a time. `base64_data` is the
    file content base64-encoded.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, addedEvidence, warnings} on success or {ok: false, error} on
    failure. A failure on one item never aborts the rest of the batch.
    """
    _check_batch_size(test_run_ids)

    def _add_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $evidence: [AttachmentDataInput]!) {
          addEvidenceToTestRun(id: $id, evidence: $evidence) {
            addedEvidence
            warnings
          }
        }
        """
        variables = {
            "id": test_run_id,
            "evidence": [{"filename": filename, "mimeType": mime_type, "data": base64_data}],
        }
        body = _graphql(query, variables, timeout=_UPLOAD_TIMEOUT_SECONDS)
        result = body["data"]["addEvidenceToTestRun"]
        return {"addedEvidence": result.get("addedEvidence") or [], "warnings": result.get("warnings") or []}

    return _batch(test_run_ids, _add_one)


@mcp.tool()
def remove_evidence_from_test_run(
    test_run_ids: list[str],
    evidence_ids: list[str] | None = None,
    evidence_filenames: list[str] | None = None,
) -> list[dict]:
    """
    Remove the same evidence (by id and/or filename) from one or more Test Runs — pass a
    list even for just one run, up to 100 at a time. Provide at least one of
    evidence_ids/evidence_filenames.

    Runs one Xray mutation per item internally and returns one result per input, in the
    same order: {ok: true, removedEvidence, warnings} on success or {ok: false, error} on
    failure. A failure on one item never aborts the rest of the batch.
    """
    if not evidence_ids and not evidence_filenames:
        raise ValueError("Provide evidence_ids and/or evidence_filenames to remove.")
    _check_batch_size(test_run_ids)

    def _remove_one(test_run_id: str) -> dict:
        query = """
        mutation($id: String!, $evidenceIds: [String], $evidenceFilenames: [String]) {
          removeEvidenceFromTestRun(id: $id, evidenceIds: $evidenceIds, evidenceFilenames: $evidenceFilenames) {
            removedEvidence
            warnings
          }
        }
        """
        variables = {
            "id": test_run_id,
            "evidenceIds": evidence_ids,
            "evidenceFilenames": evidence_filenames,
        }
        body = _graphql(query, variables)
        result = body["data"]["removeEvidenceFromTestRun"]
        return {"removedEvidence": result.get("removedEvidence") or [], "warnings": result.get("warnings") or []}

    return _batch(test_run_ids, _remove_one)
