# Publishing to GitHub

Use this file for the first public release.

## 1. Prepare GitHub authentication

GitHub no longer accepts account passwords for Git HTTPS pushes. Use one of:

- GitHub CLI: `gh auth login`
- HTTPS with a Personal Access Token and a credential helper
- SSH key added to the GitHub account

GitHub CLI is the simplest option for a first release.

## 2. Configure Git identity

```bash
git config --global user.name "你的GitHub用户名"
git config --global user.email "你的GitHub邮箱"
```

Use an email address added to the GitHub account if commits should appear in the contribution graph.

## 3. Create the repository

1. Open `https://github.com/`.
2. Click `+` → `New repository`.
3. Owner: personal account.
4. Repository name: `workbuddy-account-data-merge`.
5. Description: `Backup, merge, verify and recover WorkBuddy local groups/tasks across accounts.`
6. Visibility: Public.
7. If files already exist locally, do not initialize README, `.gitignore`, or license in the web UI. This avoids first-push merge conflicts.
8. Click `Create repository`.

## 4. First commit

From the directory that contains this skill:

```bash
git init
git add .
git status
git commit -m "feat: initial WorkBuddy account data merge skill"
git branch -M main
git remote add origin https://github.com/<你的用户名>/workbuddy-account-data-merge.git
git push -u origin main
```

If the repository was created with an initial README, clone it first instead of `git init`:

```bash
git clone https://github.com/<你的用户名>/workbuddy-account-data-merge.git
cd workbuddy-account-data-merge
# copy the skill files into this directory
git add .
git commit -m "feat: initial WorkBuddy account data merge skill"
git push -u origin main
```

## 5. Package the skill

Use WorkBuddy's skill creator packager when available:

```bash
python <workbuddy-skill-creator>/scripts/package_skill.py \
  <path>/workbuddy-account-data-merge \
  <path>/dist
```

Validate the zip contents before release:

```text
SKILL.md
README.md
README_en.md
LICENSE
CHANGELOG.md
SECURITY.md
PUBLISHING.md
.gitignore
scripts/
references/
examples/
```

The zip must not contain:

```text
workbuddy.db
*.db-wal
*.db-shm
*.log
sidebar-list-snapshot.json
__pycache__/
*.pyc
tokens or credentials
real account UIDs or real task titles
```

## 6. Release

```bash
git tag -a v0.1.0 -m "First public release"
git push origin v0.1.0
```

On GitHub:

1. Open `Releases`.
2. Click `Draft a new release`.
3. Select tag `v0.1.0`.
4. Title: `v0.1.0 - Initial release`.
5. Paste the `0.1.0` section of `CHANGELOG.md`.
6. Attach `workbuddy-account-data-merge.zip`.
7. Publish release.

## 7. Share

Send the repo URL and the release zip. Other users install by extracting the zip into:

```text
~/.workbuddy/skills/workbuddy-account-data-merge/
```

## Pre-publish checklist

- [ ] No private database, logs, snapshots, tokens, or real reports
- [ ] No real UID, device ID, path, or task title in any tracked file
- [ ] `SKILL.md` frontmatter contains `name`, `description`, `agent_created: true`
- [ ] `python -m unittest discover -s scripts/tests -p "test_*.py"` passes
- [ ] Dry-run, apply, verify, rerun, and conflict tests pass
- [ ] ZIP validated and attached to the release
- [ ] Repository description and README are public-safe
- [ ] License file present and detected by GitHub
