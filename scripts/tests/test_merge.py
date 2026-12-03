#!/usr/bin/env python3
"""Synthetic database tests for the WorkBuddy account merge script."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "merge_workbuddy_accounts.py"))

SRC = "source-uid-0001"
TGT = "target-uid-0002"
DEV = "device-0001"

SPACES_SQL = """
create table spaces (
  id text primary key,
  user_id text not null,
  device_id text not null,
  name text not null,
  primary_folder_path text,
  create_folder_path text,
  pinned integer not null default 0,
  sort_order integer,
  status text not null default 'active',
  transport text not null default 'local',
  conversation_origin text,
  deleted_at integer not null default -1,
  created_at integer not null,
  updated_at integer not null,
  source_kind text,
  last_activity_at integer
)
"""

SESSIONS_SQL = """
create table sessions (
  id text primary key,
  cwd text,
  user_id text not null,
  title text,
  custom_title text,
  status text not null default 'active',
  created_at integer not null,
  updated_at integer not null,
  last_activity_at integer,
  deleted_at integer,
  is_playground integer not null default 0,
  source_mode text,
  is_background_automation integer,
  mode text,
  model text,
  expert_id text,
  expert_locale text,
  expert_runtime_identity text,
  expert_marketplace text,
  permission_mode text,
  use_sandbox_cli integer,
  project_id text,
  plugin_context_json text,
  addon_selection text,
  session_settings text,
  last_user_prompt_expert_selection text,
  context_window integer,
  buddy_snapshot_id text,
  buddy_binding_json text,
  thought_level text,
  transport text not null default 'local',
  conversation_origin text,
  visibility text,
  group_id text,
  group_title text,
  agent_dirty integer,
  agent_dirty_at integer,
  agent_last_synced integer,
  verified_at integer,
  unread integer not null default 0,
  space_id text,
  released_from_automation_id text
)
"""

OTHER_SQL = """
create table space_folders (
  space_id text not null,
  path text not null,
  sort_order integer not null default 0,
  primary key (space_id, path)
);
create table session_usage (
  session_id text primary key,
  used integer not null,
  size integer not null,
  updated_at integer not null,
  credit_json text
);
create table session_model_switch_events (
  id text primary key not null,
  session_id text not null,
  user_id text not null,
  anchor_request_id text not null,
  created_at integer not null,
  from_model_id text not null,
  from_model_name text not null,
  to_model_id text not null,
  to_model_name text not null
);
create table session_turn_interruptions (
  session_id text not null,
  request_id text not null,
  reason_code text,
  presentation text,
  primary key (session_id, request_id)
);
"""


def create_db(path, conflict=False):
    con = sqlite3.connect(path)
    con.executescript(SPACES_SQL)
    con.executescript(SESSIONS_SQL)
    con.executescript(OTHER_SQL)

    source_names = ["source-space-a", "target-space" if conflict else "source-space-b"]
    target_name = "target-space"
    for i, name in enumerate(source_names):
        con.execute(
            "insert into spaces (id,user_id,device_id,name,sort_order,created_at,updated_at) values (?,?,?,?,?,?,?)",
            (f"s{i}", SRC, DEV, name, i, 1000 + i, 1000 + i),
        )
        con.execute(
            "insert into space_folders (space_id,path,sort_order) values (?,?,?)",
            (f"s{i}", f"/source/{i}", 0),
        )
    con.execute(
        "insert into spaces (id,user_id,device_id,name,sort_order,created_at,updated_at) values (?,?,?,?,?,?,?)",
        ("t0", TGT, DEV, target_name, 0, 2000, 2000),
    )
    con.execute(
        "insert into space_folders (space_id,path,sort_order) values (?,?,?)",
        ("t0", "/target/0", 0),
    )

    source_titles = ["target task" if conflict else "source task a", "source task b"]
    for i, title in enumerate(source_titles):
        con.execute(
            """insert into sessions
               (id,user_id,title,created_at,updated_at,last_activity_at,deleted_at,transport,space_id,cwd)
               values (?,?,?,?,?,?,?,?,?,?)""",
            (f"ss{i}", SRC, title, 3000 + i, 3000 + i, 3000 + i, None, "local", f"s{i}", f"/source/{i}"),
        )
        con.execute(
            "insert into session_usage (session_id,used,size,updated_at) values (?,?,?,?)",
            (f"ss{i}", 100, 1000, 3000 + i),
        )
    con.execute(
        """insert into sessions
           (id,user_id,title,created_at,updated_at,last_activity_at,deleted_at,transport,space_id,cwd)
           values (?,?,?,?,?,?,?,?,?,?)""",
        ("ts0", TGT, "target task", 4000, 4000, 4000, None, "local", "t0", "/target/0"),
    )
    con.execute(
        "insert into session_usage (session_id,used,size,updated_at) values (?,?,?,?)",
        ("ts0", 200, 2000, 4000),
    )
    con.commit()
    con.close()


def make_backup(db_path, backup_dir):
    os.makedirs(backup_dir, exist_ok=True)
    shutil.copy2(db_path, os.path.join(backup_dir, "workbuddy.db"))
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    def pairs(sql):
        return [list(r) for r in con.execute(sql)]
    baseline = {
        "schema_version": 1,
        "created_at": "2026-01-01T00:00:00+0000",
        "spaces_by_user": pairs("select user_id,count(*) from spaces group by 1"),
        "sessions_by_user": pairs("select user_id,count(*) from sessions group by 1"),
        "active_sessions_by_user": pairs("select user_id,count(*) from sessions where deleted_at is null group by 1"),
        "space_folders_by_user": pairs(
            "select s.user_id,count(*) from space_folders f join spaces s on s.id=f.space_id group by 1"
        ),
        "session_usage_by_user": pairs(
            "select s.user_id,count(*) from session_usage u join sessions s on s.id=u.session_id group by 1"
        ),
    }
    con.close()
    with open(os.path.join(backup_dir, "baseline.json"), "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)


def run_script(db_path, home_dir, out_path, *extra):
    cmd = [
        sys.executable,
        SCRIPT,
        "--db", db_path,
        "--source", SRC,
        "--target", TGT,
        "--home", home_dir,
        "--json-out", out_path,
    ]
    cmd.extend(extra)
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise AssertionError(f"script failed: {proc.stderr}")
    with open(out_path, encoding="utf-8") as f:
        return json.load(f)


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.db = os.path.join(self.root, "test.db")
        self.home = os.path.join(self.root, "home")
        self.backup = os.path.join(self.root, "backup")
        os.makedirs(self.home, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_does_not_write(self):
        create_db(self.db)
        make_backup(self.db, self.backup)
        report = run_script(
            self.db, self.home, os.path.join(self.root, "dry.json"),
            "--backup-dir", self.backup,
        )
        self.assertEqual(report["mode"], "dry-run")
        self.assertEqual(len(report["planned_spaces"]), 2)
        self.assertEqual(len(report["planned_tasks"]), 2)
        con = sqlite3.connect(self.db)
        self.assertIsNone(
            con.execute(
                "select 1 from sqlite_master where type='table' and name='account_sync_ledger'"
            ).fetchone()
        )
        con.close()

    def test_apply_and_idempotency(self):
        create_db(self.db)
        make_backup(self.db, self.backup)
        applied = run_script(
            self.db, self.home, os.path.join(self.root, "apply.json"),
            "--backup-dir", self.backup, "--apply", "--yes",
        )
        self.assertEqual(applied["counts_after"]["target"]["spaces"], 3)
        self.assertEqual(applied["counts_after"]["target"]["sessions"], 3)
        self.assertEqual(applied["counts_after"]["source"]["spaces"], 2)

        verified = run_script(
            self.db, self.home, os.path.join(self.root, "verify.json"),
            "--verify", "--baseline", os.path.join(self.backup, "baseline.json"),
        )
        self.assertTrue(verified["expectations"]["source_unchanged"])
        self.assertTrue(verified["expectations"]["counts_pass"])
        self.assertEqual(verified["integrity"]["orphan_sessions"], 0)
        self.assertEqual(verified["snapshot"]["copied_active_present"], 2)

        rerun = run_script(
            self.db, self.home, os.path.join(self.root, "rerun.json"),
            "--backup-dir", self.backup, "--apply", "--yes",
        )
        self.assertEqual(len(rerun["copied_spaces"]), 0)
        self.assertEqual(len(rerun["copied_tasks"]), 0)

    def test_name_and_title_conflict(self):
        create_db(self.db, conflict=True)
        make_backup(self.db, self.backup)
        run_script(
            self.db, self.home, os.path.join(self.root, "conflict.json"),
            "--backup-dir", self.backup, "--apply", "--yes", "--full-report",
        )
        con = sqlite3.connect(self.db)
        copied_names = [
            r[0]
            for r in con.execute(
                "select name from spaces where user_id=? and id<>'t0'", (TGT,)
            )
        ]
        copied_titles = [
            r[0] or r[1]
            for r in con.execute(
                "select custom_title,title from sessions where user_id=? and id<>'ts0'", (TGT,)
            )
        ]
        con.close()
        self.assertIn("source-space-a", copied_names)
        self.assertTrue(any("（来自" in n for n in copied_names))
        self.assertTrue(any("（来自" in t for t in copied_titles))


if __name__ == "__main__":
    unittest.main()
