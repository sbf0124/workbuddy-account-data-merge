---
name: workbuddy-account-data-merge
description: This skill should be used when WorkBuddy sidebar groups or tasks appear missing after switching or logging into another account. It inspects local user_id-scoped storage, backs up workbuddy.db, merges spaces and sessions across two local accounts using deterministic IDs, verifies counts and references, and documents rollback.
agent_created: true
---

# WorkBuddy Account Data Merge

## Purpose

Diagnose and merge WorkBuddy local groups and tasks across two accounts without deleting source data. The skill handles account-scoped `spaces` and `sessions`, their related rows, sidebar snapshot entries, verification, and rollback.

WorkBuddy invokes this skill directly from the conversation. It follows this `SKILL.md` and the repository configuration to perform local account, group, and task operations. Do not ask the user to leave WorkBuddy or run the scripts manually in a terminal during the normal flow.

## Execution model

- The user stays inside WorkBuddy and calls the skill. WorkBuddy reads this file and drives the local SQLite operations.
- Read-only and dry-run steps happen first. A write requires `--apply --yes` plus explicit user confirmation.
- A normal merge does not require exiting WorkBuddy. `backup_workbuddy.py` uses SQLite's online backup API, and the merge writes inside an explicit transaction.
- Closing WorkBuddy is only required for rollback database restore or for an unresolved write lock. Never present it as a precondition for backup, dry-run, or apply.
- Sidebar refresh is a UI concern. Reopen the sidebar in WorkBuddy first; restart only if the UI still does not update.

## User-facing wording

Use Chinese for user-facing messages. Keep them consistent with the execution model:

- Before a write: “我先做试运行，不会改动数据。确认结果后再执行合并；源账号数据不会被删除。”
- Never say: “请先退出 WorkBuddy” as a preparation step.
- If the sidebar looks stale: “数据已经合并完成，请先在 WorkBuddy 中重新打开侧边栏。”
- For rollback only: “恢复数据库备份需要关闭 WorkBuddy，这是回滚步骤，不是合并步骤。”

## When to use

Use this skill when the user reports any of the following:

- Sidebar groups or tasks disappear after switching accounts.
- Two local WorkBuddy accounts need their groups/tasks combined.
- A user wants to preserve, merge, or migrate groups/tasks between accounts.
- `user_id`-scoped WorkBuddy data needs an audit or identity check.

Do not use this skill for cloud account server data, account authentication repair, or WorkBuddy program files.

## Example user request

If the user says: “切换账号后分组和任务不见了，帮我从账号 A 合并到当前账号 B,” treat it as an invocation of this skill. Do not ask the user to run terminal commands, set variables, or look up UIDs. Run the workflow in the conversation and explain each step in Chinese.

## Safety gates

- Treat `workbuddy.db` as personal data. Never upload it, paste it into chat, or commit it.
- Ask for explicit user confirmation before any write operation.
- Default to dry-run. Require both `--apply` and `--yes` for a real merge.
- Require a backup directory created by `scripts/backup_workbuddy.py` before the first apply.
- Stop when schema validation fails, source/target uids are missing, or a deterministic target ID collides.
- Never delete rows. The merge copies source rows into the target account and leaves source data intact.
- Do not switch WorkBuddy accounts or restart the app automatically. The merge completes inside WorkBuddy; a restart is only a fallback for a stale sidebar, not a merge step.

## Workflow

1. Identify source and target accounts.
   - Read `~/.workbuddy/storage/skeleton/account-snapshot.json` for the current `primary.uid`.
   - Query `spaces.user_id` and `sessions.user_id` to list local accounts.
   - Use the current login as target unless the user chooses otherwise.
2. Create a backup and baseline.
   - Run `scripts/backup_workbuddy.py`.
   - Keep the printed backup directory for verification and rollback.
3. Run a dry-run.
   - Run `scripts/merge_workbuddy_accounts.py` with `--source` and `--target`.
   - Review planned space names, task title conflicts, and before-counts.
4. Apply only after explicit confirmation.
   - Re-run the merge script with `--apply --yes` and the backup directory.
5. Verify.
   - Run the merge script with `--verify --baseline <backup_dir>/baseline.json`.
   - Check source-unchanged, expected counts, integrity counters, and snapshot uniqueness.
6. Re-run once to confirm idempotency.
   - The second apply must copy 0 spaces and 0 tasks.
7. Report results and rollback path.
   - Provide the backup directory and the exact restore steps from `references/safety-and-rollback.md`.

## Conflict rules

- Use UUIDs, never names, as merge keys.
- Generate deterministic UUIDv5 IDs from `(kind, source_uid, target_uid, source_id)`.
- Copy the source group name unchanged unless the same name already exists in the target account.
- On a real group-name conflict, append `（来自<source_uid first 8 chars>）` and, if needed, `#N`.
- Copy the source task title unchanged unless the same title already exists in the target account.
- On a real task-title conflict, mark the copied task's `custom_title` with the same suffix.
- Preserve `deleted_at`; soft-deleted rows are copied but are not added to the sidebar snapshot.

## Scripts

- Use `scripts/backup_workbuddy.py` to create an online SQLite backup, copy related JSON files, and write `baseline.json`.
- Use `scripts/merge_workbuddy_accounts.py` in three modes:
  - default: dry-run
  - `--apply --yes`: write merge
  - `--verify`: acceptance checks
- Add `--full-report` only when the user explicitly accepts exposing IDs, names, and titles in the report.

## References

- Read `references/storage-map.md` for tables, account isolation keys, and snapshot format.
- Read `references/safety-and-rollback.md` for backup, app-write risks, and rollback steps.
- Read `references/verification.md` for acceptance formulas and idempotency criteria.
- Read `references/troubleshooting.md` for write locks, schema mismatch, and collision handling.

## Limitations

- Local `workbuddy.db` only.
- Tested against WorkBuddy 5.12.2 on Windows; other versions require schema validation first.
- Does not modify WorkBuddy application files or cloud account data.
- Does not automate UI login or account switching.
- Reports may contain local account identifiers unless `--full-report` is omitted; omit it by default.
