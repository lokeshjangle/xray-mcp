from ._mcp import mcp
from .client import _graphql, _resolve_id, _resolve_ids


# Folders live under a Jira Project, not a Test — resolve the numeric project id via any
# Test key/id already in (or known to belong to) that project's repository tree.
def _resolve_project_id(test_key_or_id: str) -> str:
    issue_id = _resolve_id(test_key_or_id, "getTests")
    query = """
    query($ids: [String]) {
      getTests(issueIds: $ids, limit: 1) {
        results { jira(fields: ["project"]) }
      }
    }
    """
    data = _graphql(query, {"ids": [issue_id]})
    results = data["data"]["getTests"]["results"]
    if not results:
        raise ValueError(f"No Test found for issue id {issue_id}")
    project_id = (results[0]["jira"].get("project") or {}).get("id")
    if not project_id:
        raise ValueError(f"Could not resolve project id for issue id {issue_id}")
    return project_id


# `folders` comes back as untyped JSON (Xray's schema gives it no sub-fields to select),
# each element apparently shaped like the parent folder itself — normalize defensively
# rather than assuming exact key names survive across Xray versions.
def _folder_dict(folder: dict) -> dict:
    return {
        "name": folder.get("name"),
        "path": folder.get("path"),
        "testsCount": folder.get("testsCount"),
        "issuesCount": folder.get("issuesCount"),
        "folders": [_folder_dict(f) for f in (folder.get("folders") or [])],
    }


@mcp.tool()
def get_folder(test_key_or_id: str, path: str = "/") -> dict:
    """
    List the contents of a Test Repository folder: its immediate sub-folder names/paths,
    each sub-folder's test/issue counts, and how many Tests/issues sit directly in this
    folder.

    `test_key_or_id` is any Test (SIL key or numeric issue id) that belongs to the project
    whose repository you want to browse — it's only used to resolve the numeric Jira
    project id, since the Xray API has no way to look that up by project key. `path`
    defaults to the repository root ("/"); pass e.g. "/Regression/Login" to list a
    sub-folder instead.

    Returns { name, path, testsCount, issuesCount, folders: [{ name, path, testsCount,
    issuesCount, folders: [...] }] } — `folders` is the direct children only (one level
    deep), each already carrying its own counts, so a caller doesn't need a separate call
    just to see if a sub-folder is worth descending into.
    """
    project_id = _resolve_project_id(test_key_or_id)
    query = """
    query($projectId: String!, $path: String!) {
      getFolder(projectId: $projectId, path: $path) {
        name
        path
        testsCount
        issuesCount
        folders
      }
    }
    """
    data = _graphql(query, {"projectId": project_id, "path": path})
    folder = data["data"]["getFolder"]
    return _folder_dict(folder)


@mcp.tool()
def create_folder(test_key_or_id: str, path: str) -> dict:
    """
    Create a Test Repository folder at `path` (e.g. "/Regression/Login") in the project
    that `test_key_or_id` (any Test's SIL key or issue id in that project) belongs to.
    Parent folders in the path are created automatically if they don't already exist.

    Returns { path } on success, then fetches the created folder via `get_folder` for its
    real counts — `createFolder`'s own response type (`ActionFolderResult`) doesn't expose
    the same name/path/count fields `getFolder` does, so this re-reads the tree instead.
    """
    project_id = _resolve_project_id(test_key_or_id)
    query = """
    mutation($projectId: String!, $path: String!) {
      createFolder(projectId: $projectId, path: $path) {
        __typename
      }
    }
    """
    _graphql(query, {"projectId": project_id, "path": path})
    return get_folder(test_key_or_id, path)


@mcp.tool()
def delete_folder(test_key_or_id: str, path: str) -> dict:
    """
    Permanently delete a Test Repository folder at `path` (and everything inside it) in the
    project that `test_key_or_id` belongs to. Irreversible.

    Returns { result } — Xray's raw success indicator for the deletion.
    """
    project_id = _resolve_project_id(test_key_or_id)
    query = """
    mutation($projectId: String!, $path: String!) {
      deleteFolder(projectId: $projectId, path: $path)
    }
    """
    data = _graphql(query, {"projectId": project_id, "path": path})
    return {"result": data["data"]["deleteFolder"]}


@mcp.tool()
def rename_folder(test_key_or_id: str, path: str, new_name: str) -> dict:
    """
    Rename the Test Repository folder at `path` to `new_name`, in the project that
    `test_key_or_id` belongs to. `new_name` is just the folder's own name, not a full path.

    Returns the renamed folder's { name, path, testsCount, issuesCount }, re-read via
    `get_folder` — `renameFolder`'s own response type (`ActionFolderResult`) doesn't expose
    those fields directly.
    """
    project_id = _resolve_project_id(test_key_or_id)
    query = """
    mutation($projectId: String!, $path: String!, $name: String!) {
      renameFolder(projectId: $projectId, path: $path, name: $name) {
        __typename
      }
    }
    """
    _graphql(query, {"projectId": project_id, "path": path, "name": new_name})
    parent_path = path.rsplit("/", 1)[0] or "/"
    new_path = f"{parent_path.rstrip('/')}/{new_name}"
    return get_folder(test_key_or_id, new_path)


@mcp.tool()
def move_folder(test_key_or_id: str, path: str, destination_path: str) -> dict:
    """
    Move the Test Repository folder at `path` to become a child of `destination_path`, in
    the project that `test_key_or_id` belongs to.

    Returns the moved folder's { name, path, testsCount, issuesCount }, re-read via
    `get_folder` — `moveFolder`'s own response type (`ActionFolderResult`) doesn't expose
    those fields directly.
    """
    project_id = _resolve_project_id(test_key_or_id)
    query = """
    mutation($projectId: String!, $path: String!, $destinationPath: String!) {
      moveFolder(projectId: $projectId, path: $path, destinationPath: $destinationPath) {
        __typename
      }
    }
    """
    _graphql(
        query, {"projectId": project_id, "path": path, "destinationPath": destination_path}
    )
    folder_name = path.rstrip("/").rsplit("/", 1)[-1]
    new_path = f"{destination_path.rstrip('/')}/{folder_name}"
    return get_folder(test_key_or_id, new_path)


@mcp.tool()
def remove_tests_from_folder(test_key_or_id: str, path: str, test_keys: list[str]) -> dict:
    """
    Remove one or more Tests (SIL keys or issue ids) from the Test Repository folder at
    `path`. `test_key_or_id` is any Test in the same project as `path` — used only to
    resolve the project id. This unfiles the Tests from that folder; it does not delete them.

    Returns { result } — Xray's raw success indicator.
    """
    project_id = _resolve_project_id(test_key_or_id)
    test_ids = _resolve_ids(test_keys, "getTests")
    query = """
    mutation($projectId: String!, $path: String!, $testIssueIds: [String]!) {
      removeTestsFromFolder(projectId: $projectId, path: $path, testIssueIds: $testIssueIds)
    }
    """
    data = _graphql(
        query, {"projectId": project_id, "path": path, "testIssueIds": test_ids}
    )
    return {"result": data["data"]["removeTestsFromFolder"]}


@mcp.tool()
def add_issues_to_folder(test_key_or_id: str, path: str, issue_keys: list[str]) -> dict:
    """
    Add one or more non-Test issues (e.g. Preconditions) — by SIL key or issue id — to the
    Test Repository folder at `path`. `test_key_or_id` is any Test in the same project as
    `path`, used only to resolve the project id.

    Returns { warnings } — any per-issue warnings Xray reports (e.g. an issue type that
    can't live in the repository tree).
    """
    project_id = _resolve_project_id(test_key_or_id)
    issue_ids = _resolve_ids(issue_keys, "getTests")
    query = """
    mutation($projectId: String!, $path: String!, $issueIds: [String]!) {
      addIssuesToFolder(projectId: $projectId, path: $path, issueIds: $issueIds) {
        warnings
      }
    }
    """
    data = _graphql(query, {"projectId": project_id, "path": path, "issueIds": issue_ids})
    return {"warnings": data["data"]["addIssuesToFolder"].get("warnings") or []}


@mcp.tool()
def remove_issues_from_folder(test_key_or_id: str, path: str, issue_keys: list[str]) -> dict:
    """
    Remove one or more non-Test issues (e.g. Preconditions) — by SIL key or issue id — from
    the Test Repository folder at `path`. `test_key_or_id` is any Test in the same project
    as `path`, used only to resolve the project id. This unfiles the issues; it does not
    delete them.

    Returns { result } — Xray's raw success indicator.
    """
    project_id = _resolve_project_id(test_key_or_id)
    issue_ids = _resolve_ids(issue_keys, "getTests")
    query = """
    mutation($projectId: String!, $path: String!, $issueIds: [String]!) {
      removeIssuesFromFolder(projectId: $projectId, path: $path, issueIds: $issueIds)
    }
    """
    data = _graphql(query, {"projectId": project_id, "path": path, "issueIds": issue_ids})
    return {"result": data["data"]["removeIssuesFromFolder"]}
