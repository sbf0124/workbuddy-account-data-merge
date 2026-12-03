# Safety and rollback

## Before applying

- Do not require the user to exit WorkBuddy. This skill is invoked inside WorkBuddy and the merge runs while the app is in use.
- Run `scripts/backup_workbuddy.py`.
- Run a dry-run and review conflicts.
- Get explicit user confirmation.
- Keep the backup directory until acceptance passes.

The backup script uses SQLite's online backup API, so backup and merge can run while the app is open. Restoring a database backup is the only step that requires the app to be closed.

## What the merge changes

The merge only inserts rows and updates the target sidebar snapshot. It does not delete or rewrite source rows.

Inserts:

- `spaces`
- `space_folders`
- `sessions`
- `session_usage`
- `session_model_switch_events`
- `session_turn_interruptions`
- `account_sync_ledger`

Updates:

- `~/.workbuddy/<target_uid>/sidebar-list-snapshot.json`

## Failure handling

The merge wraps inserts in one `BEGIN IMMEDIATE` transaction. Any exception triggers `ROLLBACK`. Snapshot update happens only after the database commit succeeds and is written atomically via a temporary file plus rename.

## Rollback

Only for rollback: close WorkBuddy before restoring the database. This is not a precondition for backup, dry-run, or merge.

```bash
BACKUP_DIR="<backup directory printed by backup_workbuddy.py>"

cp "$BACKUP_DIR/workbuddy.db" "$HOME/.workbuddy/workbuddy.db"
rm -f "$HOME/.workbuddy/workbuddy.db-wal" "$HOME/.workbuddy/workbuddy.db-shm"
```

Restore the target snapshot only if needed:

```bash
cp "$BACKUP_DIR/sidebar-list-snapshot.<target_uid>.json" \
  "$HOME/.workbuddy/<target_uid>/sidebar-list-snapshot.json"
```

Restore account/device tasklist files only when the merge changed them. This skill does not change them.

After rollback, verify counts against `baseline.json`.

## Never do this

- Do not delete `workbuddy.db-wal` while WorkBuddy is running.
- Do not restore only the database and leave an old WAL file.
- Do not manually delete rows to "fix" duplicates.
- Do not publish the backup directory.
