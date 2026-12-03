# Changelog

All notable changes to this project are documented in this file.

## Unreleased

- Make Simplified Chinese README the repository landing page; rename the English version to `README_en.md`.
- Remove “exit WorkBuddy” as a precondition for backup, dry-run, or merge.
- Document the in-app execution model: WorkBuddy follows `SKILL.md` and repository configuration to perform local account, group, and task operations.
- Add Chinese user-facing wording rules and clarify that closing WorkBuddy is only for rollback restore or an unresolved write lock.
- Restructure README so the agent-based install-and-request flow comes first; move UID lookup, variables, and manual commands into an optional DIY section.

## 0.1.0 - 2026-12-03

- Initial public release.
- Add online SQLite backup and baseline generation.
- Add dry-run-first cross-account merge with deterministic UUIDv5 IDs.
- Add source-preserving copy for `spaces`, `sessions`, `space_folders`, and session-related rows.
- Add idempotency ledger `account_sync_ledger`.
- Add sidebar snapshot update for copied active tasks.
- Add verification mode with count, integrity, and snapshot checks.
- Add redacted reports by default.
- Add synthetic database tests for dry-run, apply, idempotency, and name conflicts.
- Add first-time GitHub publishing guide and pre-publish checklist.
