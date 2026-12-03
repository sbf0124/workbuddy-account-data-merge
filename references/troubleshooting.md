# Troubleshooting

## Write lock or database busy

Symptom: `database is locked` or timeout.

Fix:

1. Let WorkBuddy finish its current write, then retry the read-only or dry-run step once.
2. If the lock persists, stop and report the exact error. Never delete WAL/SHM while WorkBuddy is running.
3. Only with explicit user confirmation, close WorkBuddy as an exception-handling step, remove stale WAL/SHM, then re-run from a fresh backup. This is not a normal merge precondition.

Do not repeatedly retry writes in a loop.

## Schema validation fails

Symptom: missing table or missing column.

Fix:

- Stop. Do not patch the database manually.
- Record the WorkBuddy version and schema.
- Add a version-specific adapter only after reviewing the schema.

The script targets WorkBuddy 5.12.2 table shapes.

## No rows for one uid

Symptom: source or target uid has no `spaces` rows.

Fix:

- Re-check uid spelling.
- Query both `spaces` and `sessions`.
- Confirm the intended direction: source is copied into target.

## Deterministic ID collision

Symptom: target row already owns the deterministic merge ID.

Fix:

- Stop.
- Inspect `account_sync_ledger`.
- Re-run `--verify` before doing anything else.
- Do not delete the ledger to "force" a merge.

## Sidebar still looks empty after merge

Fix:

- Verify database counts first.
- Confirm the target snapshot version is 3 and contains copied active task IDs.
- Reopen the sidebar in WorkBuddy; restart only if the UI still does not refresh.
- Check device-level `recentFilter.hideOtherSections`; do not change it unless the user asks.

## Report contains sensitive data

Fix:

- Omit `--full-report`.
- Delete the generated local report.
- Generate a new redacted report.
- Never attach raw reports to GitHub issues.
