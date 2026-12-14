# Xray Cloud GraphQL API — Full Reference

Source: https://us.xray.cloud.getxray.app/doc/graphql/ (28 queries + 82 mutations).
Endpoint: `https://xray.cloud.getxray.app/api/v2/graphql` (see `_graphql()` in [xray.py](xray.py)).

Legend: ✅ implemented in `xray.py` · ⬜ not implemented yet.

## Test

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getTests` | query | ✅ (via `get_test_steps`, `_resolve_issue_id`) | JQL/id lookup, drives key→id resolution; `get_test_steps` batches up to 100 Tests per request (one JQL `key in (...)` resolve call + one `issueIds` fetch call, not N round trips) |
| `getTest` | query | ✅ | single test, richer fields (specs, preconditions) |
| `getExpandedTest` | query | ✅ | resolves call-test steps inline (`calledTestIssueId`) |
| `Test.history` (field on `getTests`) | query | ✅ (via `get_test_history`) | the Jira "Xray History" tab: `{version, user, date, action, changes{field, change}}`, `limit` max 100 + `start` paging. Not a root query — there is no `getTestHistory` |
| `Test.testVersions` (field) | query | ✅ (via `get_test_versions`) | list Test versions (`id, name, default, archived, lastModified`, steps per version). The API has **no** mutation to create, archive, delete or set the default Test version — UI only |
| `getExpandedTests` | query | ⬜ | plural/JQL variant of the above |
| `createTest` | mutation | ✅ | Manual/Cucumber/Generic |
| `deleteTest` | mutation | ⬜ (excluded by request) | `issueId` |
| `updateTestType` | mutation | ✅ (via `update_test`) | Manual ↔ Cucumber ↔ Generic |
| `addTestsToFolder` | mutation | ✅ (via `update_test`, `folderPath`) | move in repository tree — there is no `updateTestFolder`/`updateTest` mutation in the real schema, despite this doc previously claiming otherwise |
| `updateUnstructuredTestDefinition` | mutation | ✅ | edit body of a Generic test |
| `updateGherkinTestDefinition` | mutation | ✅ | edit `.feature` scenario text |

## Test Steps (Manual tests)

| Op | Kind | Status |
|---|---|---|
| `addTestStep` | mutation | ✅ (incl. step `attachments`, `position`, `versionId`) |
| `updateTestStep` | mutation | ✅ (incl. `attachments: {add, removeIds}`) |
| `removeTestStep` | mutation | ✅ |
| `removeAllTestSteps` | mutation | ⬜ (excluded by request) |

## Preconditions

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getPrecondition` / `getPreconditions` | query | ⬜ | JQL/id lookup |
| `createPrecondition` | mutation | ⬜ | `{preconditionType, jira: {fields}}` |
| `updatePrecondition` | mutation | ⬜ | change type/condition |
| `deletePrecondition` | mutation | ⬜ | |
| `updatePreconditionFolder` | mutation | ⬜ | move in repository |
| `addPreconditionsToTest` / `removePreconditionsFromTest` | mutation | ⬜ | `issueId` (test) + `preconditionIssueIds` |
| `addTestsToPrecondition` / `removeTestsFromPrecondition` | mutation | ⬜ | inverse direction |

## Test Sets

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getTestSets` | query | ✅ (via `get_test_set`) | by id; `tests(limit:100)` nested |
| `createTestSet` | mutation | ✅ | `{jira: {fields}, testIssueIds}` |
| `deleteTestSet` | mutation | ✅ | |
| `addTestsToTestSet` / `removeTestsFromTestSet` | mutation | ✅ | |
| `addTestSetsToTest` / `removeTestSetsFromTest` | mutation | ⬜ | inverse direction — same effect achievable via `add_tests_to_test_set` from the Test Set side |

## Test Plans

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getTestPlans` | query | ✅ (via `get_test_plan`) | by id; `tests`/`testExecutions` nested |
| `createTestPlan` | mutation | ✅ | `{jira: {fields}, testIssueIds}` |
| `deleteTestPlan` | mutation | ✅ | |
| `addTestsToTestPlan` / `removeTestsFromTestPlan` | mutation | ✅ | |
| `addTestPlansToTest` / `removeTestPlansFromTest` | mutation | ⬜ | inverse direction — skipped, same rationale as Test Sets |
| `addTestExecutionsToTestPlan` / `removeTestExecutionsFromTestPlan` | mutation | ✅ | `issueId` (plan) + `testExecIssueIds` |

## Test Executions

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getTestExecutions` | query | ✅ (via `get_test_execution`) | by id; `testEnvironments` + `tests` nested |
| `createTestExecution` | mutation | ✅ | `{testIssueIds, testEnvironments, jira: {fields}}` — creates the run(s) too |
| `deleteTestExecution` | mutation | ✅ | |
| `addTestsToTestExecution` / `removeTestsFromTestExecution` | mutation | ✅ | `issueId` (exec) + `testIssueIds` |
| `addTestExecutionsToTest` / `removeTestExecutionsFromTest` | mutation | ⬜ | inverse direction — skipped, same rationale as Test Sets |
| `addTestEnvironmentsToTestExecution` / `removeTestEnvironmentsFromTestExecution` | mutation | ✅ | |

## Test Runs (results)

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getTestRuns` | query | ✅ (via `get_test_run`) | by test id + testExec id pair |
| `getTestRunById` / `getTestRunsById` | query | ⬜ | by run id directly — not needed once `get_test_run` has the id |
| `updateTestRunStatus` | mutation | ✅ | set PASS/FAIL/etc |
| `updateTestRunComment` | mutation | ✅ | |
| `updateTestRun` | mutation | ⬜ | bulk-set fields — narrower tools above cover the common cases |
| `resetTestRun` | mutation | ✅ | clear status/results |
| `setTestRunTimer` | mutation | ⬜ | start/stop duration tracking |
| `addDefectsToTestRun` / `removeDefectsFromTestRun` | mutation | ✅ | link bug issues to a failed run |
| `addEvidenceToTestRun` / `removeEvidenceFromTestRun` | mutation | ✅ | attach files (screenshots/logs) — base64 upload |
| `updateTestRunStep` | mutation | ⬜ | per-step status/comment on a run |
| `updateTestRunStepStatus` / `updateTestRunStepComment` | mutation | ⬜ | |
| `addEvidenceToTestRunStep` / `removeEvidenceFromTestRunStep` | mutation | ⬜ | |
| `addDefectsToTestRunStep` / `removeDefectsFromTestRunStep` | mutation | ⬜ | |
| `updateTestRunExampleStatus` | mutation | ⬜ | Cucumber scenario outline example |
| `updateIterationStatus` | mutation | ⬜ | data-driven test iteration |

Step/iteration-level Test Run mutations (last 6 rows above) were left out of this batch — say
the word and they can be added following the same pattern as the Test Step tools.

## Folders / Test Repository

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getFolder` | query | ✅ | list contents of a repo path — takes `projectId` (resolved internally from a Test key/id) |
| `createFolder` / `deleteFolder` / `renameFolder` / `moveFolder` | mutation | ✅ | `create_folder`, `delete_folder`, `rename_folder`, `move_folder` |
| `addTestsToFolder` | mutation | ✅ (via `update_test`, `folderPath`) | `projectId` (numeric Jira project id, not key), `path`, `testIssueIds` |
| `removeTestsFromFolder` | mutation | ✅ | `remove_tests_from_folder` |
| `addIssuesToFolder` / `removeIssuesFromFolder` | mutation | ✅ | non-test issues (e.g. Preconditions) in repo tree — `add_issues_to_folder`, `remove_issues_from_folder` |

## Datasets (data-driven testing)

| Op | Kind | Status |
|---|---|---|
| `getDataset` / `getDatasets` | query | ⬜ |
| `createDataset` | mutation | ⬜ |

## Coverage / Requirements

| Op | Kind | Status |
|---|---|---|
| `getCoverableIssue` / `getCoverableIssues` | query | ⬜ |

## Config / Metadata

| Op | Kind | Status | Notes |
|---|---|---|---|
| `getStatus` / `getStatuses` | query | ⬜ | project's custom test-run statuses |
| `getStepStatus` / `getStepStatuses` | query | ⬜ | |
| `getProjectSettings` | query | ⬜ | |
| `getIssueLinkTypes` | query | ⬜ | |

---

## Suggested next batches (by use case)

1. ~~**Report automated results into Xray**~~ ✅ done: `createTestExecution`, `addTestsToTestExecution`, `getTestRun`, `updateTestRunStatus`, `addEvidenceToTestRun`, `addDefectsToTestRun`.
2. **Preconditions CRUD**: `createPrecondition`, `updatePrecondition`, `deletePrecondition`, `addPreconditionsToTest`/`removePreconditionsFromTest`.
3. ~~**Organize tests**~~ ✅ done: `createTestSet`/`createTestPlan` + their `addTestsTo*`/`removeTestsFrom*` pairs.
4. ~~**Repository management**~~ ✅ done: `createFolder`, `renameFolder`, `moveFolder`, `deleteFolder`, `addTestsToFolder`/`removeTestsFromFolder`, `addIssuesToFolder`/`removeIssuesFromFolder`.

Each operation's exact input/output shape is at
`https://us.xray.cloud.getxray.app/doc/graphql/<operationnamelowercase>.doc.html`
(e.g. `createtestexecution.doc.html`, `updatetestrunstatus.doc.html`) — check before implementing since
several mutations take nested input types (`CreateTestExecutionInput`, `UpdateStepInput`, etc.) that aren't
obvious from the name alone.
