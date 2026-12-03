# Verification reference

## Required checks

Run:

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --verify \
  --baseline "$BACKUP_DIR/baseline.json"
```

Pass conditions:

```text
expectations.source_unchanged = true
expectations.counts_pass = true
integrity.orphan_sessions = 0
integrity.orphan_space_folders = 0
integrity.broken_ledger_targets = 0
integrity.duplicate_ids = 0
snapshot.unique_ids = snapshot.items
```

## Count formulas

Use values from `baseline.json`.

```text
target_spaces_after = target_spaces_before + source_spaces_before
target_sessions_after = target_sessions_before + source_sessions_before
target_active_after = target_active_before + source_active_before

source_spaces_after = source_spaces_before
source_sessions_after = source_sessions_before
source_active_after = source_active_before
```

Related tables should follow the same union logic:

```text
target_space_folders_after = target_space_folders_before + source_space_folders_before
target_session_usage_after = target_session_usage_before + source_session_usage_before
```

## Idempotency

Re-run apply. It must report:

```json
{"copied_spaces": 0, "copied_tasks": 0}
```

Counts must remain identical.

## Snapshot check

Only active copied sessions should be appended to the sidebar snapshot. Confirm:

- snapshot version is 3;
- item IDs are unique;
- copied active task IDs appear in the snapshot;
- soft-deleted copied tasks do not appear.

## Conflict check

On a synthetic database copy:

- rename one source group to an existing target group name;
- rename one source task title to an existing target task title;
- run apply;
- confirm only those two rows receive the source suffix;
- confirm no real duplicate group names remain;
- confirm no real duplicate task titles remain.

Never run the conflict test against the real database.
