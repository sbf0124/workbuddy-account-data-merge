# WorkBuddy local storage map

Use this reference when identifying account ownership or explaining why data appears missing.

## Core database

Path: `~/.workbuddy/workbuddy.db`

Primary tables:

| Table | Role | Account key |
|---|---|---|
| `spaces` | Sidebar groups | `user_id`, `device_id` |
| `sessions` | Tasks/conversations | `user_id`, `space_id` |
| `space_folders` | Folder paths attached to groups | `space_id` |
| `session_usage` | Token/size usage | `session_id` |
| `session_model_switch_events` | Model switch events | `session_id`, `user_id` |
| `session_turn_interruptions` | Turn interruption records | `session_id` |
| `account_sync_ledger` | Merge idempotency ledger created by this skill | `source_uid`, `target_uid` |

Relationship:

```text
spaces.id  <-- sessions.space_id
spaces.id  <-- space_folders.space_id
sessions.id <-- session_usage.session_id
sessions.id <-- session_model_switch_events.session_id
sessions.id <-- session_turn_interruptions.session_id
```

## Why account switching looks like data loss

WorkBuddy queries local data by current uid. Source rows remain in SQLite, but the UI only shows rows whose `user_id` matches the active account.

Diagnostic queries:

```sql
select user_id, count(*) from spaces group by 1;
select user_id, count(*) from sessions group by 1;
select user_id, count(*) from sessions where deleted_at is null group by 1;
```

If both uids appear, the data is present. Treat the issue as visibility/isolation first, not deletion.

## Sidebar snapshot

Path: `~/.workbuddy/<uid>/sidebar-list-snapshot.json`

Observed format on WorkBuddy 5.12.2:

```json
{
  "version": 3,
  "savedAt": 0,
  "items": []
}
```

The merge script writes version 3 and only appends valid task items. Invalid versions or malformed items are not trusted.

## Preferences

| File | Scope | Notes |
|---|---|---|
| `storage/user-<uid>-personal/global/tasklist.json` | Account | `groupSortMode` lives here |
| `storage/device/global/tasklist.json` | Device | `recentFilter.hideOtherSections` lives here |
| `storage/skeleton/account-snapshot.json` | Device | Single `primary.uid`; useful for finding the current account |
| `storage/device/global/user-data-migration.json` | Device | Single migration owner; do not edit blindly |

Do not overwrite account preferences during a group/task merge. Device-level preferences are shared and must remain unchanged.

## Idempotency ledger

`account_sync_ledger` uses:

```text
PRIMARY KEY (entity_type, source_id, source_uid, target_uid)
```

It stores the deterministic target ID and source row hash. Repeat executions skip rows already recorded for the same source/target pair.
