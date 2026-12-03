#!/usr/bin/env python3
"""Create a consistent WorkBuddy database backup and a baseline for merge verification."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time

HOME = os.path.expanduser("~")
DEFAULT_DB = os.path.join(HOME, ".workbuddy", "workbuddy.db")
DEFAULT_OUT = os.path.join(HOME, ".workbuddy", "workbuddy-account-merge-backups")


def counts(con):
    return {
        "spaces": con.execute("select count(*) from spaces").fetchone()[0],
        "sessions": con.execute("select count(*) from sessions").fetchone()[0],
        "active_sessions": con.execute(
            "select count(*) from sessions where deleted_at is null"
        ).fetchone()[0],
        "space_folders": con.execute("select count(*) from space_folders").fetchone()[0],
        "session_usage": con.execute("select count(*) from session_usage").fetchone()[0],
    }


def counts_by_user(con):
    return {
        "spaces_by_user": con.execute(
            "select user_id, count(*) from spaces group by 1 order by 1"
        ).fetchall(),
        "sessions_by_user": con.execute(
            "select user_id, count(*) from sessions group by 1 order by 1"
        ).fetchall(),
        "active_sessions_by_user": con.execute(
            "select user_id, count(*) from sessions where deleted_at is null group by 1 order by 1"
        ).fetchall(),
        "space_folders_by_user": con.execute(
            "select s.user_id, count(*) from space_folders f join spaces s on s.id=f.space_id group by 1 order by 1"
        ).fetchall(),
        "session_usage_by_user": con.execute(
            "select s.user_id, count(*) from session_usage u join sessions s on s.id=u.session_id group by 1 order by 1"
        ).fetchall(),
    }


def copy_related_files(workbuddy_home, outdir):
    copied = []

    named = [
        ("storage/device/global/tasklist.json", "tasklist.device.json"),
        ("storage/device/global/user-data-migration.json", "user-data-migration.json"),
        ("storage/skeleton/account-snapshot.json", "account-snapshot.json"),
    ]
    for rel, dest in named:
        src = os.path.join(workbuddy_home, rel)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(outdir, dest))
            copied.append(dest)

    storage = os.path.join(workbuddy_home, "storage")
    if os.path.isdir(storage):
        for name in sorted(os.listdir(storage)):
            if not name.startswith("user-") or not os.path.isdir(os.path.join(storage, name)):
                continue
            src = os.path.join(storage, name, "global", "tasklist.json")
            if os.path.isfile(src):
                dest = "tasklist." + name + ".json"
                shutil.copy2(src, os.path.join(outdir, dest))
                copied.append(dest)

    for name in sorted(os.listdir(workbuddy_home)):
        src = os.path.join(workbuddy_home, name, "sidebar-list-snapshot.json")
        if os.path.isfile(src):
            dest = "sidebar-list-snapshot." + name + ".json"
            shutil.copy2(src, os.path.join(outdir, dest))
            copied.append(dest)

    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("--out-dir", default=DEFAULT_OUT)
    parser.add_argument("--home", default=os.path.join(HOME, ".workbuddy"))
    args = parser.parse_args()

    if not os.path.isfile(args.db):
        parser.error(f"Database not found: {args.db}")

    ts = time.strftime("%Y%m%d-%H%M%S")
    outdir = os.path.join(args.out_dir, "pre-merge-" + ts)
    os.makedirs(outdir, exist_ok=True)

    src = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=15)
    dst = sqlite3.connect(os.path.join(outdir, "workbuddy.db"), timeout=15)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    copied_files = copy_related_files(args.home, outdir)

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=15)
    try:
        baseline = {
            "schema_version": 1,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "tool": "workbuddy-account-data-merge",
            "db_file_sha256_at_backup_time": hashlib.sha256(open(args.db, "rb").read()).hexdigest(),
            "totals": counts(con),
        }
        baseline.update(counts_by_user(con))
    finally:
        con.close()

    with open(os.path.join(outdir, "baseline.json"), "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)

    result = {
        "backup_dir": outdir,
        "created_at": baseline["created_at"],
        "totals": baseline["totals"],
        "copied_related_files": copied_files,
        "baseline_path": os.path.join(outdir, "baseline.json"),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
