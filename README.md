# Skills

Repository to keep track of my personal AI agent skills.

## Scripts

Run these commands from the repository root.

### Link skills

Symlinks each skill in `skills/` into `~/.agents/skills` for Codex and
`~/.claude/skills` for Claude Code across local projects. Existing links to the same sources are left
unchanged; conflicting files, directories, or links are reported without being
overwritten.

```sh
./link-skills.sh
```

Pass a skill name to link only that skill:

```sh
./link-skills.sh diagnose
```

Set `SKILLS_TARGET_DIR` to link into a single custom destination instead of both
default directories. The unlink script supports the same override.

### Link global instructions

Symlinks `global.md` to `~/.codex/AGENTS.md` for Codex and
`~/.claude/CLAUDE.md` for Claude Code. Existing links to the same source are left
unchanged; conflicting files, directories, or links are reported without being
overwritten. Each destination is processed even if the other has a conflict.

```sh
./link-global.sh
```

Set `CODEX_TARGET_DIR` and `CLAUDE_TARGET_DIR` to override the respective
configuration directories.

### Unlink skill

Removes one skill's repository-managed symlinks from `~/.agents/skills` and
`~/.claude/skills`. Missing links are skipped if another managed link is found;
conflicting files or links are preserved and reported. The skill name is required:

```sh
./unlink-skill.sh skill-name
```

### Add skill

Prompts for a skill name and description and creates the standard boilerplate in `skills/`. Run the link script separately when the skill is ready to be made available to Codex and Claude Code:

```sh
./add-skill.sh
```

### Skills report

Produces an HTML report explaining each skill and opens it in the default browser.

```sh
./build_report.py
```
