# Changelog

Versions of the `xray-mcp` server. The version is declared in one place only —
`version` in `pyproject.toml`. Bump it there and add an entry here in the same change.

Scheme: MAJOR for a change that breaks how a caller uses a tool (a tool removed
or renamed, a required argument added, a return shape changed), MINOR for new
tools or new arguments that existing calls can ignore, PATCH for fixes that leave
every tool signature as it was.

## 1.3.0

Test versions (the "Version: v1 DEFAULT" dropdown). 47 tools total.

- New tool `get_test_versions` in `tests.py`: batched, read-only; lists each Test's versions
  (`id`, `name`, `default`, `archived`, `lastModified`, `testType`) with each version's own
  steps and their attachments, via the `testVersions` field on `getTests`.
- `add_test_step` takes an optional `version_id` to add the step to that version instead of
  the default.
- Fix: `add_test_step` with `at_position` sent an `atPosition` argument, which Xray's schema
  does not have (it is `position`), so inserting at a position failed; appending was
  unaffected. It now sends `position`, and sends `position`/`versionId` only when given.
- `update_test_step` / `remove_test_step` are unchanged: Xray addresses a step by id only, so
  a step of a non-default version is edited via the id `get_test_versions` lists for it.
- Not possible via the API, so not implemented: creating, archiving, deleting or setting
  the default Test version.

## 1.2.0

New tool `get_test_history` in `tests.py` (46 tools total). Reads the Jira "Xray History"
tab of one or more Tests — who changed steps, the repository folder, or linked Test
Executions/Test Plans, and when — via the `history` field on `getTests`. Batched (up to 100
Tests per call), read-only, paged with `limit` (max 100, Xray's cap) and `start`; each result
carries `total` so a caller knows whether more pages exist.

## 1.1.0

Test step attachments. No new tools; new optional arguments only.

- `add_test_step` takes `attachments`; `create_test` step dicts take an `attachments` list.
- `update_test_step` takes `add_attachments` and `remove_attachment_ids`.
- Each attachment is `{"file_path": ...}` (read and base64-encoded server-side, filename
  and MIME type inferred) or `{"filename", "mime_type", "base64_data"}`.
- `get_test_steps` / `get_test` steps now include `attachments: [{id, filename}]`.
- Requests that carry file content (step attachments, `add_evidence_to_test_run`) use a
  600 s timeout instead of 60 s; a ~100 MB upload timed out mid-send at 60 s behind the
  corporate proxy. Every other call keeps 60 s.

Attachments on the Test issue itself are not covered — Xray GraphQL has no mutation for
them; they would need Jira's REST API and Jira credentials.

## 1.0.0

First recorded version. Marks the server as in real use rather than a prototype.

45 tools across six areas:

| Module | Tools | Covers |
| --- | --- | --- |
| `tests.py` | 10 | Test details, manual steps, Gherkin/unstructured definitions |
| `folders.py` | 8 | Test repository folder tree and issue membership |
| `test_runs.py` | 8 | Run status, comments, evidence, defects |
| `test_executions.py` | 7 | Executions and their test environments |
| `test_plans.py` | 7 | Plans and their executions |
| `test_sets.py` | 5 | Sets and their tests |

Notable in this version:

- TLS verification now goes through the OS trust store via
  `truststore.inject_into_ssl()` in `xray_tools/client.py`. Behind a
  TLS-intercepting corporate proxy, `requests` verified against certifi's bundle
  and failed every call with `CERTIFICATE_VERIFY_FAILED: self-signed certificate
  in certificate chain`, because the intercepting root is in the OS store but not
  in certifi. Verification stays fully enabled — only the trust source changed.
  Adds a `truststore>=0.10.4` dependency.
- Batch tools accept up to 100 keys or ids per call, mixed freely, and report
  per-item failures instead of aborting the batch.

Requires Python >=3.13. `XRAY_CLIENT_ID` and `XRAY_CLIENT_SECRET` must be set in
the environment.
