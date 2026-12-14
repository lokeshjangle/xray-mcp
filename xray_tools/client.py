import base64
import mimetypes
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
import truststore

# Behind a TLS-intercepting corporate proxy, the chain Xray presents is signed by an
# internal root that lives in the OS trust store but not in certifi's bundle — so
# requests' default verification fails with "self-signed certificate in certificate
# chain". Delegating verification to the OS store makes both paths work unchanged.
truststore.inject_into_ssl()

XRAY_BASE = "https://xray.cloud.getxray.app/api/v2"
XRAY_CLIENT_ID = os.environ.get("XRAY_CLIENT_ID")
XRAY_CLIENT_SECRET = os.environ.get("XRAY_CLIENT_SECRET")

_TOKEN_TTL_SECONDS = 50 * 60
_TOKEN_CACHE: tuple[str, float] | None = None

# Jira issue keys: a letter-led project prefix, a dash, a number (e.g. "SIL-4577").
_ISSUE_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]+-\d+$")


# Raise with the response body attached — HTTPError alone drops Xray's actual error
# detail (e.g. which credential failed, which field was rejected), leaving a caller
# with nothing to act on beyond a bare status code.
def _raise_for_status(resp: requests.Response) -> None:
    if resp.ok:
        return
    raise RuntimeError(f"Xray API error {resp.status_code}: {resp.text}")


# Authenticate against Xray Cloud and return a JWT, cached in-process.
def _get_token() -> str:
    global _TOKEN_CACHE
    if not XRAY_CLIENT_ID or not XRAY_CLIENT_SECRET:
        raise RuntimeError(
            "XRAY_CLIENT_ID and XRAY_CLIENT_SECRET must be set in the environment."
        )

    now = time.time()
    if _TOKEN_CACHE and _TOKEN_CACHE[1] > now:
        return _TOKEN_CACHE[0]

    resp = requests.post(
        f"{XRAY_BASE}/authenticate",
        json={"client_id": XRAY_CLIENT_ID, "client_secret": XRAY_CLIENT_SECRET},
        timeout=30,
    )
    _raise_for_status(resp)
    token = resp.text.strip().strip('"')
    _TOKEN_CACHE = (token, now + _TOKEN_TTL_SECONDS)
    return token


# Requests that carry base64 file content (step attachments, evidence) can be tens of MB,
# far too slow for the default 60 s timeout behind the corporate proxy.
_UPLOAD_TIMEOUT_SECONDS = 600


# POST a GraphQL query/mutation with the cached JWT and return the parsed JSON body.
def _graphql(query: str, variables: dict | None = None, timeout: float = 60) -> dict:
    token = _get_token()
    payload: dict[str, Any] = {"query": query}
    if variables is not None:
        payload["variables"] = variables

    resp = requests.post(
        f"{XRAY_BASE}/graphql",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        json=payload,
        timeout=timeout,
    )
    _raise_for_status(resp)
    body = resp.json()
    if body.get("errors"):
        raise RuntimeError(f"Xray GraphQL errors: {body['errors']}")
    return body


# Resolve either a SIL-XXXX key or a numeric Jira issue id to the numeric id Xray needs.
# query_field picks which entity to search (getTests, getTestSets, getTestPlans, getTestExecutions).
def _resolve_id(issue_key_or_id: str, query_field: str) -> str:
    if issue_key_or_id.isdigit():
        return issue_key_or_id

    if not _ISSUE_KEY_RE.match(issue_key_or_id):
        raise ValueError(
            f"Expected a numeric Jira issue id or a key like 'SIL-4577', got: {issue_key_or_id!r}"
        )

    query = f"""
    query($jql: String!) {{
      {query_field}(jql: $jql, limit: 1) {{
        results {{ issueId }}
      }}
    }}
    """
    data = _graphql(query, {"jql": f"key = \"{issue_key_or_id}\""})
    results = data["data"][query_field]["results"]
    if not results:
        raise ValueError(f"No {query_field} result for {issue_key_or_id}")
    return results[0]["issueId"]


def _resolve_issue_id(issue_key_or_id: str) -> str:
    return _resolve_id(issue_key_or_id, "getTests")


def _resolve_ids(keys_or_ids: list[str], query_field: str) -> list[str]:
    return [_resolve_id(k, query_field) for k in keys_or_ids]


# Xray caps issueIds/jql lookups at 100 results per request; batch tools enforce the
# same cap up front so a caller gets one clear error instead of a truncated response.
_MAX_BATCH = 100


def _check_batch_size(items: list) -> None:
    if not items:
        raise ValueError("Provide at least one item.")
    if len(items) > _MAX_BATCH:
        raise ValueError(f"Xray allows at most {_MAX_BATCH} items per request, got {len(items)}.")


# Partition a mixed batch of numeric issue ids and SIL-style keys. Returns
# (numeric_ids, keys_needing_resolution, errors) where errors maps a malformed input to a
# human-readable reason it was rejected before it ever touched the network.
def _split_keys(items: list[str]) -> tuple[list[str], list[str], dict[str, str]]:
    numeric_ids: list[str] = []
    keys_to_resolve: list[str] = []
    errors: dict[str, str] = {}
    for item in items:
        if item.isdigit():
            numeric_ids.append(item)
        elif _ISSUE_KEY_RE.match(item):
            keys_to_resolve.append(item)
        else:
            errors[item] = f"'{item}' is not a numeric issue id or a key like 'SIL-4577'."
    return numeric_ids, keys_to_resolve, errors


# Resolve many SIL-style keys to issueIds in one JQL round trip ("key in (...)") instead of
# one lookup per key. Keys that don't resolve are recorded into `errors` (mutated in place)
# rather than raised, so the caller's batch isn't aborted by one bad key.
def _bulk_resolve(keys_to_resolve: list[str], query_field: str, errors: dict[str, str]) -> dict[str, str]:
    key_to_id: dict[str, str] = {}
    if not keys_to_resolve:
        return key_to_id
    jql = "key in (" + ", ".join(f'"{k}"' for k in keys_to_resolve) + ")"
    query = f"""
    query($jql: String!, $limit: Int!) {{
      {query_field}(jql: $jql, limit: $limit) {{
        results {{ issueId jira(fields: ["key"]) }}
      }}
    }}
    """
    data = _graphql(query, {"jql": jql, "limit": len(keys_to_resolve)})
    for r in data["data"][query_field]["results"]:
        key_to_id[r["jira"]["key"]] = r["issueId"]
    for k in keys_to_resolve:
        if k not in key_to_id:
            errors[k] = f"No {query_field[3:]} found for {k}"
    return key_to_id


# Normalize one attachment spec into Xray's AttachmentDataInput. Accepts either
# {"file_path"} — read and base64-encoded here, so the caller never inlines the bytes;
# filename/mime_type are inferred unless given — or {"filename", "mime_type", "base64_data"}
# for content the caller already holds.
def _attachment_input(att: dict) -> dict:
    if att.get("file_path"):
        path = Path(att["file_path"])
        if not path.is_file():
            raise ValueError(f"Attachment file not found: {path}")
        return {
            "filename": att.get("filename") or path.name,
            "mimeType": att.get("mime_type") or mimetypes.guess_type(path.name)[0] or "application/octet-stream",
            "data": base64.b64encode(path.read_bytes()).decode("ascii"),
        }
    missing = [k for k in ("filename", "mime_type", "base64_data") if not att.get(k)]
    if missing:
        raise ValueError(
            f"Attachment needs file_path, or all of filename/mime_type/base64_data (missing: {', '.join(missing)})."
        )
    return {"filename": att["filename"], "mimeType": att["mime_type"], "data": att["base64_data"]}


# Call fn(item) for each item, catching exceptions so one bad item can't abort the rest of
# the batch. fn must return a dict; on exception, {"ok": False, "error": str} replaces it.
# Successful results get "ok": True merged in if fn didn't already set it.
def _batch(items: list, fn) -> list[dict]:
    results = []
    for item in items:
        try:
            result = fn(item)
            result.setdefault("ok", True)
        except Exception as exc:  # noqa: BLE001 - isolate per-item, don't kill the batch
            result = {"ok": False, "error": str(exc)}
        results.append(result)
    return results
