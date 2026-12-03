# Troubleshooting

## Write lock or database busy

Symptom: `database is locked` or timeout.

Fix:

1. Exit WorkBuddy.
2. Remove stale WAL/SHM only after the app is closed.
3. Re-run from a fresh backup.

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
- Restart WorkBuddy.
- Check device-level `recentFilter.hideOtherSections`; do not change it unless the user asks.

## Report contains sensitive data

Fix:

- Omit `--full-report`.
- Delete the generated local report.
- Generate a new redacted report.
- Never attach raw reports to GitHub issues.
