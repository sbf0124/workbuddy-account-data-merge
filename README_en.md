# WorkBuddy Account Data Merge

[简体中文](README.md) | English

Merge WorkBuddy local groups and tasks across two accounts without deleting source data.

This project is an unofficial community skill. It is not affiliated with Tencent or WorkBuddy. It modifies a local SQLite database. Back up first.

## Quick start (recommended)

No UID lookup, no variables, no terminal commands. Let WorkBuddy install the skill, then tell it what you want in plain language.

### 1. Ask WorkBuddy to install it

Send this in the WorkBuddy chat:

> Please install the WorkBuddy skill from this GitHub repository: https://github.com/sbf0124/workbuddy-account-data-merge . Tell me when it is ready to use.

### 2. Describe the job

After installation, send:

> After switching accounts, my sidebar groups and tasks disappeared. Merge the groups and tasks from account A into my current account B. Back up first, dry-run, ask me to confirm before writing, then verify and tell me where the backup is and how to roll back.

WorkBuddy follows `SKILL.md` in the repository and does the rest:

- identifies source and target account UIDs;
- backs up the database and writes a baseline;
- dry-runs and shows the groups, tasks, and conflicts it plans to copy;
- writes only after your confirmation;
- verifies counts, references, and idempotency;
- reports the backup path and rollback steps.

You do not need to exit WorkBuddy or run commands yourself. Closing WorkBuddy is only needed when restoring a database backup.

## Execution model

WorkBuddy invokes this skill directly in the conversation. It reads `SKILL.md` and the configuration in this repository, then performs local account identification, backup, dry-run, merge, verification, and rollback reporting.

A normal merge does not require exiting WorkBuddy. The backup uses SQLite's online backup API and writes run inside an explicit transaction. Before any write, WorkBuddy shows the dry-run result and asks for explicit confirmation.

## What it does

WorkBuddy stores sidebar groups in `spaces` and tasks in `sessions` inside `~/.workbuddy/workbuddy.db`. Both tables are filtered by `user_id`. After switching accounts, the other account's data still exists locally but becomes invisible.

This skill:

- backs up the database and related files;
- dry-runs a merge plan;
- copies source groups/tasks into the target account with deterministic UUIDv5 IDs;
- remaps `space_id` and related session rows;
- appends copied active tasks to the target sidebar snapshot;
- verifies counts, references, collisions, and idempotency;
- provides rollback steps.

This skill does **not**:

- delete or move source account data;
- touch cloud/server-side account data;
- patch WorkBuddy application files;
- automate login or account switching;
- guarantee compatibility with untested WorkBuddy versions.

## Compatibility

- WorkBuddy: tested on 5.12.2 (Windows)
- Database: `~/.workbuddy/workbuddy.db`
- Python: 3.9+
- Git: any recent version

The merge script validates required tables and columns before writing. Do not bypass schema validation.

## Manual install and DIY (optional)

The rest is for people who want to control every step. Most users can stop reading here.

### Manual install

Download the release zip, then extract it so the final path is:

```text
~/.workbuddy/skills/workbuddy-account-data-merge/SKILL.md
```

Or clone the repository and copy the `workbuddy-account-data-merge/` directory into `~/.workbuddy/skills/`.

Project-level installation is also possible:

```text
<project>/.workbuddy/skills/workbuddy-account-data-merge/
```

Use user-level installation unless the skill must be shared with collaborators through a repository.

### Manual execution

Set variables:

```bash
DB="$HOME/.workbuddy/workbuddy.db"
SOURCE_UID="source-account-uid"
TARGET_UID="target-account-uid"
```

Find account UIDs:

```bash
python - <<'PY'
import sqlite3, os
db = os.path.expanduser("~/.workbuddy/workbuddy.db")
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
print("spaces:")
for row in con.execute("select user_id, count(*) from spaces group by 1"):
    print(row)
print("sessions:")
for row in con.execute("select user_id, count(*) from sessions group by 1"):
    print(row)
PY
```

Back up:

```bash
python scripts/backup_workbuddy.py \
  --db "$DB" \
  --out-dir "$HOME/.workbuddy/workbuddy-account-merge-backups"
```

The command prints a `BACKUP_DIR` path. Save it.

Dry-run:

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --backup-dir "$BACKUP_DIR" \
  --json-out "$BACKUP_DIR/dry-run.json"
```

Apply only after reviewing the dry-run and getting explicit user confirmation:

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --backup-dir "$BACKUP_DIR" \
  --apply --yes \
  --json-out "$BACKUP_DIR/merge-result.json"
```

Verify:

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --verify \
  --baseline "$BACKUP_DIR/baseline.json" \
  --json-out "$BACKUP_DIR/verify.json"
```

Re-run the apply command once. The second run must report:

```json
{"copied_spaces": 0, "copied_tasks": 0}
```

The merge is already complete inside WorkBuddy. If the sidebar does not refresh immediately, reopen the sidebar in WorkBuddy first. Restart WorkBuddy only if the UI still does not update; a restart is not a condition for merge success.

## Acceptance criteria

All must pass:

```text
expectations.source_unchanged = true
expectations.counts_pass = true
integrity.orphan_sessions = 0
integrity.orphan_space_folders = 0
integrity.broken_ledger_targets = 0
integrity.duplicate_ids = 0
snapshot.unique_ids = snapshot.items
```

Expected counts:

```text
target_spaces_after = target_spaces_before + source_spaces_before
target_sessions_after = target_sessions_before + source_sessions_before
target_active_after = target_active_before + source_active_before
source_counts_after = source_counts_before
```

## Safety

- Do not require exiting WorkBuddy before backup, dry-run, or apply.
- Keep the backup until the user confirms the result.
- Never commit `workbuddy.db`, `*.db-wal`, `*.db-shm`, logs, snapshots, tokens, or real reports.
- The default report is redacted. Use `--full-report` only when exposing local IDs and titles is acceptable.
- Rollback instructions are in `references/safety-and-rollback.md`.

## Repository layout

```text
workbuddy-account-data-merge/
├── SKILL.md
├── README.md
├── README_en.md
├── LICENSE
├── CHANGELOG.md
├── SECURITY.md
├── PUBLISHING.md
├── .gitignore
├── scripts/
│   ├── backup_workbuddy.py
│   ├── merge_workbuddy_accounts.py
│   └── tests/
│       └── test_merge.py
├── references/
│   ├── storage-map.md
│   ├── safety-and-rollback.md
│   ├── verification.md
│   └── troubleshooting.md
└── examples/
    └── redacted-output.json
```

## License

MIT. See `LICENSE`.

## Disclaimer

Use at your own risk. This tool changes local WorkBuddy data. Always back up before use. WorkBuddy is a trademark of its respective owner; this project is not endorsed or supported by them.
