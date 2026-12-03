# WorkBuddy 账号数据合并

简体中文 | [English](README_en.md)

跨两个 WorkBuddy 账号合并本地分组和任务，不删除源数据。

本项目是非官方社区 Skill，与腾讯或 WorkBuddy 官方无关。它会修改本地 SQLite 数据库，请先备份。

## 最快上手（推荐）

不用查 UID，不用设变量，不用敲命令。让 WorkBuddy 装好这个 skill，然后用中文把事情说清楚。

### 1. 让 WorkBuddy 安装

在 WorkBuddy 对话框里发：

> 请帮我安装这个 GitHub 仓库里的 WorkBuddy skill：https://github.com/sbf0124/workbuddy-account-data-merge 。安装完成后告诉我可以使用了。

### 2. 直接说你要做什么

安装完成后，在 WorkBuddy 里发：

> 我切换账号后侧边栏分组和任务不见了。请帮我把账号 A 的分组和任务合并到当前账号 B。先备份、试运行，确认后再执行写入，最后校验并告诉我备份位置和回滚方法。

WorkBuddy 会按仓库里的 `SKILL.md` 自动完成：

- 识别源账号和目标账号的 UID；
- 备份数据库并生成 baseline；
- 试运行，展示准备复制的分组、任务和冲突；
- 你确认后才执行写入；
- 校验数量、引用关系和幂等性；
- 给出备份路径和回滚步骤。

你不需要退出 WorkBuddy，也不需要自己查 UID、设变量或执行命令。只有回滚恢复数据库时才需要关闭 WorkBuddy。

## 执行方式

本 Skill 由 WorkBuddy 在对话中直接调用。WorkBuddy 读取 GitHub 仓库中的 `SKILL.md` 及本说明的配置，在本地执行账号识别、备份、试运行、合并、校验和回滚报告。

正常合并流程不要求先退出 WorkBuddy。备份使用 SQLite 在线备份 API，合并写入在显式事务中完成，可以在 WorkBuddy 使用过程中执行。只有回滚恢复数据库时才需要关闭 WorkBuddy。写入前 WorkBuddy 会先展示试运行结果并取得你的明确确认。

## 功能说明

WorkBuddy 把侧边栏分组存在 `~/.workbuddy/workbuddy.db` 的 `spaces` 表里，把任务存在 `sessions` 表里，两张表都按 `user_id` 过滤。切换账号后，另一个账号的数据虽然还在本地，但会变得不可见。

本 Skill 会：

- 备份数据库及相关文件；
- 试运行合并计划；
- 用确定性 UUIDv5 把源账号的分组和任务复制到目标账号；
- 重映射 `space_id` 和相关 `session` 记录；
- 把复制过来的活跃任务追加到目标侧边栏快照；
- 校验数量、引用关系、ID 冲突和幂等性；
- 提供回滚步骤。

本 Skill **不会**：

- 删除或搬走源账号数据；
- 改动云端/服务端账号数据；
- 修改 WorkBuddy 应用文件；
- 自动完成登录或账号切换；
- 保证兼容未经测试的 WorkBuddy 版本。

## 兼容性

- WorkBuddy：已在 5.12.2（Windows）测试
- 数据库：`~/.workbuddy/workbuddy.db`
- Python：3.9+
- Git：任意较新版本

合并脚本会在写入前校验必需的表和字段。不要绕过 schema 校验。

## 手动安装与 DIY（可选）

下面的内容只给想自己控制每一步的人用。普通用户用上面的对话方式就够了。

### 手动安装

下载 Release 中的 zip，解压后确保最终路径为：

```text
~/.workbuddy/skills/workbuddy-account-data-merge/SKILL.md
```

或者 clone 仓库，把 `workbuddy-account-data-merge/` 目录复制到 `~/.workbuddy/skills/`。

也支持项目级安装：

```text
<项目>/.workbuddy/skills/workbuddy-account-data-merge/
```

除非需要随仓库共享给协作者，否则建议用用户级安装。

### 手动执行

设置变量：

```bash
DB="$HOME/.workbuddy/workbuddy.db"
SOURCE_UID="源账号-uid"
TARGET_UID="目标账号-uid"
```

查看账号 UID：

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

备份：

```bash
python scripts/backup_workbuddy.py \
  --db "$DB" \
  --out-dir "$HOME/.workbuddy/workbuddy-account-merge-backups"
```

命令会输出 `BACKUP_DIR` 路径，记下来。

试运行：

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --backup-dir "$BACKUP_DIR" \
  --json-out "$BACKUP_DIR/dry-run.json"
```

只有查看过 dry-run 结果并获得用户明确确认后，才能执行写入：

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --backup-dir "$BACKUP_DIR" \
  --apply --yes \
  --json-out "$BACKUP_DIR/merge-result.json"
```

校验：

```bash
python scripts/merge_workbuddy_accounts.py \
  --db "$DB" \
  --source "$SOURCE_UID" \
  --target "$TARGET_UID" \
  --verify \
  --baseline "$BACKUP_DIR/baseline.json" \
  --json-out "$BACKUP_DIR/verify.json"
```

再执行一次 apply 命令验证幂等性。第二次必须返回：

```json
{"copied_spaces": 0, "copied_tasks": 0}
```

数据合并在 WorkBuddy 中已完成。若侧边栏没有立即刷新，先在 WorkBuddy 中重新打开侧边栏；只有界面仍不更新时才需要重启 WorkBuddy。重启不是合并成功的必要条件。

## 验收标准

以下全部要通过：

```text
expectations.source_unchanged = true
expectations.counts_pass = true
integrity.orphan_sessions = 0
integrity.orphan_space_folders = 0
integrity.broken_ledger_targets = 0
integrity.duplicate_ids = 0
snapshot.unique_ids = snapshot.items
```

预期数量关系：

```text
target_spaces_after = target_spaces_before + source_spaces_before
target_sessions_after = target_sessions_before + source_sessions_before
target_active_after = target_active_before + source_active_before
source_counts_after = source_counts_before
```

## 安全说明

- 不要把“退出 WorkBuddy”作为备份、试运行或合并的前置条件。
- 在用户确认结果前，保留备份目录。
- 绝不提交 `workbuddy.db`、`*.db-wal`、`*.db-shm`、日志、快照、令牌或真实报告。
- 默认报告是脱敏的。只有在可接受暴露本地 ID 和标题时，才使用 `--full-report`。
- 回滚步骤见 `references/safety-and-rollback.md`。

## 仓库结构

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

## 发布步骤

首次发布到 GitHub 的完整操作（创建仓库、认证、打包 zip、发 Release）见 [PUBLISHING.md](PUBLISHING.md)。

## 许可证

MIT。见 `LICENSE`。

## 免责声明

使用风险自负。本工具会修改本地 WorkBuddy 数据，操作前务必备份。WorkBuddy 是其各自所有者的商标；本项目未获得官方认可或支持。
