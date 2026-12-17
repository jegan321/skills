---
name: commit
description: 'Create a local Git commit'
metadata:
  original-author: "John Egan"
---

# Commit

Create a local Git commit. Accept an optional commit message supplied with the request; otherwise generate one from the changes being committed. Never run `git push` as part of this skill.

1. Inspect `git status --short`, the staged and unstaged diffs, and relevant untracked files. Honor any file or change scope the user specifies; otherwise include all uncommitted changes. If there are no changes to commit, report that and stop. If there are unresolved conflicts, stop and report them.
2. Stage the intended changes, including additions and deletions, without discarding existing work. Review `git diff --cached` to confirm the commit contains the intended changes. If already staged changes fall outside the requested scope, ask how to handle them before committing.
3. Use the supplied message verbatim. If none was supplied, write a concise message describing the actual staged changes, following the repository's commit conventions. Do not invent changes or include claims about checks that were not run.
4. Run `git commit` with the message. Pass it as a safely quoted argument or through a message file so shell syntax in the message is treated as text. Do not amend an existing commit or bypass hooks. If the commit fails, report the cause and any remaining changes; do not repeatedly retry without addressing the failure.
5. Verify the result with `git log -1` and `git status --short`. Report the commit hash, message, and any remaining uncommitted changes. Do not push.
