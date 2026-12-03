#!/usr/bin/env python3
"""Dry-run-first WorkBuddy group/task merge across two local accounts.

Default mode is read-only. A real merge requires --apply --yes and a backup directory.
Source rows are never deleted or rewritten. Deterministic UUIDv5 IDs and an
idempotency ledger prevent duplicate copies.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
import uuid

NAMESPACE = uuid.UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")
HOME = os.path.expanduser("~")
DEFAULT_DB = os.path.join(HOME, ".workbuddy", "workbuddy.db")

SCHEMA = {
    "spaces": [
        "id", "user_id", "device_id", "name", "sort_order", "created_at", "updated_at"
    ],
    "sessions": [
        "id", "user_id", "space_id", "title", "custom_title", "deleted_at",
        "created_at", "updated_at", "transport", "last_activity_at"
    ],
    "space_folders": ["space_id", "path", "sort_order"],
    "session_usage": ["session_id", "used", "size", "updated_at"],
    "session_model_switch_events": ["id", "session_id", "user_id"],
    "session_turn_interruptions": ["session_id", "request_id"],
}
OPTIONAL_SCHEMA = {
    "account_sync_ledger": [
        "entity_type", "source_id", "source_uid", "target_uid", "target_id", "row_hash", "synced_at"
    ]
}
COUNT_KEYS = ["spaces", "sessions", "active_sessions", "space_folders", "session_usage"]


def deterministic_id(kind, source_uid, target_uid, source_id):
    raw = f"workbuddy-account-merge/{kind}/{source_uid}/{target_uid}/{source_id}"
    return str(uuid.uuid5(NAMESPACE, raw))


def public_id(value, full=False):
    if full:
        return value
    if value is None:
        return None
    return "id-" + hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


def short_uid(uid):
    return str(uid)[:8]


def connect(db, readonly=False):
    if readonly:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    else:
        con = sqlite3.connect(db, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=15000")
    return con


def validate_schema(con):
    present = {
        r[0]
        for r in con.execute("select name from sqlite_master where type='table'")
    }
    missing_tables = [name for name in SCHEMA if name not in present]
    if missing_tables:
        raise RuntimeError("Missing required tables: " + ", ".join(missing_tables))

    missing_columns = []
    for table, required in SCHEMA.items():
        actual = {r[1] for r in con.execute(f"pragma table_info({table})")}
        for col in required:
            if col not in actual:
                missing_columns.append(f"{table}.{col}")
    if missing_columns:
        raise RuntimeError("Missing required columns: " + ", ".join(missing_columns))

    if "account_sync_ledger" in present:
        actual = {r[1] for r in con.execute("pragma table_info(account_sync_ledger)")}
        for col in OPTIONAL_SCHEMA["account_sync_ledger"]:
            if col not in actual:
                missing_columns.append(f"account_sync_ledger.{col}")
        if missing_columns:
            raise RuntimeError("Missing required columns: " + ", ".join(missing_columns))

    return {
        "validated": True,
        "required_tables": sorted(SCHEMA),
        "ledger_table_existing": "account_sync_ledger" in present,
    }


def table_columns(con, table):
    return [r[1] for r in con.execute(f"pragma table_info({table})")]


def insert_copy(con, table, row, overrides):
    cols = table_columns(con, table)
    values = dict(row)
    values.update(overrides)
    payload = [values.get(c) for c in cols]
    placeholders = ",".join("?" for _ in cols)
    con.execute(
        f"insert into {table} ({','.join(cols)}) values ({placeholders})",
        payload,
    )


def row_hash(row):
    raw = json.dumps(dict(row), ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def has_ledger(con):
    return bool(
        con.execute(
            "select 1 from sqlite_master where type='table' and name='account_sync_ledger'"
        ).fetchone()
    )


def ensure_ledger(con):
    con.execute(
        """
        create table if not exists account_sync_ledger (
            entity_type text not null,
            source_id text not null,
            source_uid text not null,
            target_uid text not null,
            target_id text not null,
            row_hash text not null,
            synced_at integer not null,
            primary key (entity_type, source_id, source_uid, target_uid)
        )
        """
    )


def ledger_done(con, entity_type, source_id, source_uid, target_uid):
    if not has_ledger(con):
        return None
    return con.execute(
        """select target_id, row_hash from account_sync_ledger
           where entity_type=? and source_id=? and source_uid=? and target_uid=?""",
        (entity_type, source_id, source_uid, target_uid),
    ).fetchone()


def mark_ledger(con, entity_type, source_id, source_uid, target_uid, target_id, digest, now):
    con.execute(
        """insert into account_sync_ledger
           (entity_type, source_id, source_uid, target_uid, target_id, row_hash, synced_at)
           values (?,?,?,?,?,?,?)""",
        (entity_type, source_id, source_uid, target_uid, target_id, digest, now),
    )


def ledger_entry_count(con, source_uid, target_uid):
    if not has_ledger(con):
        return 0
    return con.execute(
        "select count(*) from account_sync_ledger where source_uid=? and target_uid=?",
        (source_uid, target_uid),
    ).fetchone()[0]


def target_device_id(con, target_uid, home):
    path = os.path.join(home, ".workbuddy", "device-id")
    if os.path.isfile(path):
        value = open(path, encoding="utf-8", errors="replace").read().strip()
        if value:
            return value
    row = con.execute(
        "select device_id from spaces where user_id=? limit 1", (target_uid,)
    ).fetchone()
    return row["device_id"] if row else "unknown-device"


def unique_name(base, used, suffix):
    candidate = base
    counter = 2
    while candidate.casefold() in used:
        candidate = f"{base}{suffix}" if counter == 2 else f"{base}{suffix}#{counter}"
        counter += 1
    used.add(candidate.casefold())
    return candidate


def counts_for_uid(con, uid):
    return {
        "spaces": con.execute("select count(*) from spaces where user_id=?", (uid,)).fetchone()[0],
        "sessions": con.execute("select count(*) from sessions where user_id=?", (uid,)).fetchone()[0],
        "active_sessions": con.execute(
            "select count(*) from sessions where user_id=? and deleted_at is null", (uid,)
        ).fetchone()[0],
        "space_folders": con.execute(
            "select count(*) from space_folders f join spaces s on s.id=f.space_id where s.user_id=?",
            (uid,),
        ).fetchone()[0],
        "session_usage": con.execute(
            "select count(*) from session_usage u join sessions s on s.id=u.session_id where s.user_id=?",
            (uid,),
        ).fetchone()[0],
    }


def baseline_dict(baseline, key):
    return {str(r[0]): int(r[1]) for r in baseline.get(key, [])}


def load_baseline(backup_dir, parser):
    if not backup_dir:
        parser.error("--apply requires --backup-dir for the first merge")
    path = os.path.join(backup_dir, "baseline.json")
    if not os.path.isfile(path):
        parser.error(f"baseline not found: {path}")
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception as exc:
        parser.error(f"cannot read baseline: {exc}")


def validate_baseline(con, baseline, source_uid, target_uid, parser):
    for label, uid in (("source", source_uid), ("target", target_uid)):
        current = counts_for_uid(con, uid)
        for key in COUNT_KEYS:
            expected = baseline_dict(baseline, key + "_by_user").get(str(uid))
            if expected is None:
                parser.error(f"baseline has no {key} count for {label}")
            if current[key] != expected:
                parser.error(
                    f"baseline mismatch for {label}.{key}: expected {expected}, found {current[key]}"
                )


def validate_uids(con, source_uid, target_uid, parser):
    if source_uid == target_uid:
        parser.error("--source and --target must be different")
    for label, uid in (("source", source_uid), ("target", target_uid)):
        spaces = con.execute("select count(*) from spaces where user_id=?", (uid,)).fetchone()[0]
        sessions = con.execute("select count(*) from sessions where user_id=?", (uid,)).fetchone()[0]
        if spaces == 0 or sessions == 0:
            parser.error(f"{label} uid has no local groups or tasks: {public_id(uid)}")


def snapshot_path(home, target_uid):
    return os.path.join(home, ".workbuddy", target_uid, "sidebar-list-snapshot.json")


def load_snapshot(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {"version": 3, "savedAt": 0, "items": []}
    if not isinstance(data, dict) or data.get("version") not in (1, 2, 3, 4):
        return {"version": 3, "savedAt": 0, "items": []}
    items = data.get("items")
    if not isinstance(items, list):
        return {"version": 3, "savedAt": 0, "items": []}
    valid = [
        i
        for i in items
        if isinstance(i, dict)
        and isinstance(i.get("id"), str)
        and isinstance(i.get("title"), str)
        and isinstance(i.get("state"), str)
        and isinstance(i.get("transport"), str)
        and isinstance(i.get("kind"), str)
        and isinstance(i.get("lastActivityAt"), int)
        and isinstance(i.get("isPinned"), bool)
    ]
    return {"version": 3, "savedAt": data.get("savedAt", 0), "items": valid}


def make_snapshot_item(row, target_space_name):
    title = row["custom_title"] or row["title"] or ""
    item = {
        "id": row["id"],
        "title": str(title),
        "state": "idle",
        "transport": row["transport"] or "local",
        "kind": "task",
        "lastActivityAt": row["last_activity_at"] if isinstance(row["last_activity_at"], int) else row["updated_at"],
        "isPinned": False,
        "conversationOrigin": row["conversation_origin"],
        "updatedAt": row["updated_at"] or 0,
    }
    if row["cwd"]:
        item["cwd"] = row["cwd"]
    if row["project_id"]:
        item["projectId"] = row["project_id"]
    if row["custom_title"]:
        item["isUserDefinedTitle"] = 2
    space_name = row["cwd"] or target_space_name
    if space_name:
        item["space"] = {"type": "local", "name": space_name}
    return item


def update_snapshot(home, target_uid, rows, space_names):
    path = snapshot_path(home, target_uid)
    data = load_snapshot(path)
    existing = {i.get("id") for i in data["items"]}
    added = []
    for row in rows:
        if row["id"] in existing:
            continue
        data["items"].append(make_snapshot_item(row, space_names.get(row["space_id"])))
        existing.add(row["id"])
        added.append(row["id"])
    data["version"] = 3
    data["savedAt"] = int(time.time() * 1000)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    return {"path": path, "added_count": len(added), "total": len(data["items"])}


def build_plan(con, source_uid, target_uid, full):
    suffix = f"（来自{short_uid(source_uid)}）"
    used_names = {
        r["name"].casefold()
        for r in con.execute("select name from spaces where user_id=?", (target_uid,))
    }
    used_titles = {
        (r["custom_title"] or r["title"] or "").casefold()
        for r in con.execute("select custom_title,title from sessions where user_id=?", (target_uid,))
    }

    space_rows = con.execute(
        "select * from spaces where user_id=? order by coalesce(sort_order,0),created_at",
        (source_uid,),
    ).fetchall()
    session_rows = con.execute(
        "select * from sessions where user_id=? order by created_at", (source_uid,)
    ).fetchall()

    plan_used_names = set(used_names)
    planned_spaces = []
    for row in space_rows:
        done = ledger_done(con, "space", row["id"], source_uid, target_uid)
        if done:
            planned_spaces.append({"id": public_id(row["id"], full), "action": "skip"})
            continue
        new_name = unique_name(row["name"], plan_used_names, suffix)
        entry = {
            "id": public_id(row["id"], full),
            "action": "copy",
            "renamed": new_name != row["name"],
        }
        if full:
            entry.update({"old_name": row["name"], "new_name": new_name})
        planned_spaces.append(entry)

    planned_tasks = []
    for row in session_rows:
        done = ledger_done(con, "session", row["id"], source_uid, target_uid)
        if done:
            planned_tasks.append({"id": public_id(row["id"], full), "action": "skip"})
            continue
        title = row["custom_title"] or row["title"] or ""
        entry = {
            "id": public_id(row["id"], full),
            "action": "copy",
            "title_conflict": bool(title) and title.casefold() in used_titles,
        }
        if full:
            entry["title"] = title
        planned_tasks.append(entry)

    return {
        "suffix": suffix,
        "used_names": used_names,
        "used_titles": used_titles,
        "space_rows": space_rows,
        "session_rows": session_rows,
        "planned_spaces": planned_spaces,
        "planned_tasks": planned_tasks,
    }


def apply_merge(con, args, plan):
    source_uid, target_uid = args.source, args.target
    suffix = plan["suffix"]
    used_names = plan["used_names"]
    used_titles = plan["used_titles"]
    device_id = args.device_id or target_device_id(con, target_uid, args.home)
    max_sort = con.execute(
        "select coalesce(max(sort_order), -1) from spaces where user_id=?", (target_uid,)
    ).fetchone()[0]
    now = int(time.time() * 1000)

    space_map = {}
    copied_spaces = []
    copied_space_names = {}

    con.execute("begin immediate")
    try:
        ensure_ledger(con)

        for row in plan["space_rows"]:
            done = ledger_done(con, "space", row["id"], source_uid, target_uid)
            if done:
                space_map[row["id"]] = done["target_id"]
                continue
            new_id = deterministic_id("space", source_uid, target_uid, row["id"])
            if con.execute("select 1 from spaces where id=?", (new_id,)).fetchone():
                raise RuntimeError("target space id collision")
            new_name = unique_name(row["name"], used_names, suffix)
            max_sort += 1
            insert_copy(
                con,
                "spaces",
                row,
                {
                    "id": new_id,
                    "user_id": target_uid,
                    "device_id": device_id,
                    "name": new_name,
                    "sort_order": max_sort,
                },
            )
            for folder in con.execute(
                "select * from space_folders where space_id=?", (row["id"],)
            ).fetchall():
                insert_copy(con, "space_folders", folder, {"space_id": new_id})
            mark_ledger(con, "space", row["id"], source_uid, target_uid, new_id, row_hash(row), now)
            space_map[row["id"]] = new_id
            copied_spaces.append((new_id, new_name, row["name"] != new_name))
            copied_space_names[new_id] = new_name

        copied_sessions = []
        copied_task_conflicts = []
        for row in plan["session_rows"]:
            if ledger_done(con, "session", row["id"], source_uid, target_uid):
                continue
            new_id = deterministic_id("session", source_uid, target_uid, row["id"])
            if con.execute("select 1 from sessions where id=?", (new_id,)).fetchone():
                raise RuntimeError("target session id collision")

            title = row["custom_title"] or row["title"] or ""
            conflict = bool(title) and title.casefold() in used_titles
            overrides = {
                "id": new_id,
                "user_id": target_uid,
                "space_id": space_map.get(row["space_id"], row["space_id"]),
            }
            if conflict:
                new_title = unique_name(title, used_titles, suffix)
                overrides["custom_title"] = new_title
            insert_copy(con, "sessions", row, overrides)

            usage = con.execute(
                "select * from session_usage where session_id=?", (row["id"],)
            ).fetchone()
            if usage:
                insert_copy(con, "session_usage", usage, {"session_id": new_id})

            for child in con.execute(
                "select * from session_model_switch_events where session_id=?", (row["id"],)
            ).fetchall():
                insert_copy(
                    con,
                    "session_model_switch_events",
                    child,
                    {
                        "id": deterministic_id("session_model_switch_events", source_uid, target_uid, child["id"]),
                        "session_id": new_id,
                        "user_id": target_uid,
                    },
                )

            for child in con.execute(
                "select * from session_turn_interruptions where session_id=?", (row["id"],)
            ).fetchall():
                insert_copy(con, "session_turn_interruptions", child, {"session_id": new_id})

            mark_ledger(con, "session", row["id"], source_uid, target_uid, new_id, row_hash(row), now)
            copied_sessions.append(con.execute("select * from sessions where id=?", (new_id,)).fetchone())
            copied_task_conflicts.append(conflict)
        con.commit()
    except Exception:
        con.rollback()
        raise

    snapshot = update_snapshot(args.home, target_uid, copied_sessions, copied_space_names)

    spaces_report = []
    for new_id, new_name, renamed in copied_spaces:
        entry = {"id": public_id(new_id, args.full_report), "renamed": renamed}
        if args.full_report:
            entry["name"] = new_name
        spaces_report.append(entry)

    tasks_report = []
    for row, conflict in zip(copied_sessions, copied_task_conflicts):
        entry = {
            "id": public_id(row["id"], args.full_report),
            "title_conflict": conflict,
        }
        if args.full_report:
            entry["title"] = row["custom_title"] or row["title"] or ""
        tasks_report.append(entry)

    ledger = {}
    if has_ledger(con):
        ledger = {
            r[0]: r[1]
            for r in con.execute(
                """select entity_type,count(*) from account_sync_ledger
                   where source_uid=? and target_uid=? group by 1""",
                (source_uid, target_uid),
            )
        }

    return {
        "copied_spaces": spaces_report,
        "copied_tasks": tasks_report,
        "snapshot": snapshot,
        "counts_after": {
            "source": counts_for_uid(con, source_uid),
            "target": counts_for_uid(con, target_uid),
        },
        "ledger": ledger,
    }


def verify_merge(con, args, baseline):
    source_uid, target_uid = args.source, args.target
    ledger = {}
    if has_ledger(con):
        ledger = {
            r[0]: r[1]
            for r in con.execute(
                """select entity_type,count(*) from account_sync_ledger
                   where source_uid=? and target_uid=? group by 1""",
                (source_uid, target_uid),
            )
        }

    broken_ledger = 0
    if ledger:
        broken_ledger = con.execute(
            """select count(*) from account_sync_ledger l
               where l.source_uid=? and l.target_uid=? and l.entity_type='space'
                 and not exists (select 1 from spaces s where s.id=l.target_id and s.user_id=l.target_uid)""",
            (source_uid, target_uid),
        ).fetchone()[0]
        broken_ledger += con.execute(
            """select count(*) from account_sync_ledger l
               where l.source_uid=? and l.target_uid=? and l.entity_type='session'
                 and not exists (select 1 from sessions s where s.id=l.target_id and s.user_id=l.target_uid)""",
            (source_uid, target_uid),
        ).fetchone()[0]

    path = snapshot_path(args.home, target_uid)
    snap_ids = []
    snap_version = None
    try:
        with open(path, encoding="utf-8") as f:
            snap_data = json.load(f)
        snap_version = snap_data.get("version")
        snap_ids = [i["id"] for i in snap_data.get("items", []) if isinstance(i, dict) and "id" in i]
    except Exception:
        pass

    copied_active = []
    if has_ledger(con):
        copied_active = [
            r[0]
            for r in con.execute(
                """select l.target_id from account_sync_ledger l
                   join sessions s on s.id=l.source_id
                   where l.entity_type='session' and l.source_uid=? and l.target_uid=?
                     and s.deleted_at is null""",
                (source_uid, target_uid),
            )
        ]

    result = {
        "counts": {
            "source": counts_for_uid(con, source_uid),
            "target": counts_for_uid(con, target_uid),
        },
        "ledger": ledger,
        "integrity": {
            "orphan_sessions": con.execute(
                "select count(*) from sessions where space_id is not null and space_id not in (select id from spaces)"
            ).fetchone()[0],
            "orphan_space_folders": con.execute(
                "select count(*) from space_folders where space_id not in (select id from spaces)"
            ).fetchone()[0],
            "broken_ledger_targets": broken_ledger,
            "duplicate_ids": con.execute(
                "select (select count(*) from spaces)-(select count(distinct id) from spaces)"
            ).fetchone()[0],
        },
        "snapshot": {
            "version": snap_version,
            "items": len(snap_ids),
            "unique_ids": len(set(snap_ids)),
            "copied_active_present": sum(1 for i in copied_active if i in set(snap_ids)),
            "copied_active_expected": len(copied_active),
        },
    }

    if baseline:
        src_before = baseline_dict(baseline, "spaces_by_user").get(str(source_uid), 0)
        tgt_before = baseline_dict(baseline, "spaces_by_user").get(str(target_uid), 0)
        ss_before = baseline_dict(baseline, "sessions_by_user").get(str(source_uid), 0)
        ts_before = baseline_dict(baseline, "sessions_by_user").get(str(target_uid), 0)
        as_before = baseline_dict(baseline, "active_sessions_by_user").get(str(source_uid), 0)
        at_before = baseline_dict(baseline, "active_sessions_by_user").get(str(target_uid), 0)
        sf_before = baseline_dict(baseline, "space_folders_by_user").get(str(source_uid), 0)
        tf_before = baseline_dict(baseline, "space_folders_by_user").get(str(target_uid), 0)
        su_before = baseline_dict(baseline, "session_usage_by_user").get(str(source_uid), 0)
        tu_before = baseline_dict(baseline, "session_usage_by_user").get(str(target_uid), 0)

        after = result["counts"]
        expectations = {
            "source_unchanged": all(
                after["source"][key]
                == baseline_dict(baseline, key + "_by_user").get(str(source_uid))
                for key in COUNT_KEYS
            ),
            "target_spaces_expected": tgt_before + src_before,
            "target_sessions_expected": ts_before + ss_before,
            "target_active_expected": at_before + as_before,
            "target_space_folders_expected": tf_before + sf_before,
            "target_session_usage_expected": tu_before + su_before,
            "target_spaces_actual": after["target"]["spaces"],
            "target_sessions_actual": after["target"]["sessions"],
            "target_active_actual": after["target"]["active_sessions"],
            "target_space_folders_actual": after["target"]["space_folders"],
            "target_session_usage_actual": after["target"]["session_usage"],
        }
        expectations["counts_pass"] = (
            expectations["target_spaces_expected"] == expectations["target_spaces_actual"]
            and expectations["target_sessions_expected"] == expectations["target_sessions_actual"]
            and expectations["target_active_expected"] == expectations["target_active_actual"]
            and expectations["target_space_folders_expected"] == expectations["target_space_folders_actual"]
            and expectations["target_session_usage_expected"] == expectations["target_session_usage_actual"]
        )
        result["expectations"] = expectations
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--home", default=HOME)
    parser.add_argument("--device-id")
    parser.add_argument("--backup-dir")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--baseline")
    parser.add_argument("--full-report", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    readonly = not args.apply
    con = connect(args.db, readonly=readonly)
    try:
        schema = validate_schema(con)
        validate_uids(con, args.source, args.target, parser)

        if args.verify:
            baseline = None
            if args.baseline:
                try:
                    baseline = json.load(open(args.baseline, encoding="utf-8"))
                except Exception as exc:
                    parser.error(f"cannot read baseline: {exc}")
            report = verify_merge(con, args, baseline)
            report.update(
                {
                    "mode": "verify",
                    "source_uid": public_id(args.source, args.full_report),
                    "target_uid": public_id(args.target, args.full_report),
                    "schema": schema,
                }
            )
        elif not args.apply:
            plan = build_plan(con, args.source, args.target, args.full_report)
            report = {
                "mode": "dry-run",
                "source_uid": public_id(args.source, args.full_report),
                "target_uid": public_id(args.target, args.full_report),
                "schema": schema,
                "target_device_id": args.device_id or target_device_id(con, args.target, args.home),
                "counts_before": {
                    "source": counts_for_uid(con, args.source),
                    "target": counts_for_uid(con, args.target),
                },
                "planned_spaces": plan["planned_spaces"],
                "planned_tasks": plan["planned_tasks"],
            }
        else:
            if not args.yes:
                parser.error("--apply requires --yes")
            if not args.backup_dir:
                parser.error("--apply requires --backup-dir")
            baseline = load_baseline(args.backup_dir, parser)
            entries = ledger_entry_count(con, args.source, args.target)
            if entries == 0:
                validate_baseline(con, baseline, args.source, args.target, parser)
            plan = build_plan(con, args.source, args.target, args.full_report)
            applied = apply_merge(con, args, plan)
            report = {
                "mode": "apply",
                "source_uid": public_id(args.source, args.full_report),
                "target_uid": public_id(args.target, args.full_report),
                "schema": schema,
                "backup_dir": args.backup_dir,
            }
            report.update(applied)
    finally:
        con.close()

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    sys.exit(main())
