#!/usr/bin/env bash

# Remove one repository skill from Codex and Claude Code's skills directories.

set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo_dir=$script_dir
source_dir="$repo_dir/skills"

usage() {
  printf 'Usage: %s <skill-name>\n' "${0##*/}" >&2
}

if (($# != 1)); then
  usage
  exit 2
fi

skill_name=$1
if [[ ! "$skill_name" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || ((${#skill_name} > 64)); then
  printf 'error: invalid skill name: %s\n' "$skill_name" >&2
  exit 1
fi

# Match link-skills.sh: an override selects one destination.
if [[ -n "${SKILLS_TARGET_DIR:-}" ]]; then
  target_dirs=("$SKILLS_TARGET_DIR")
else
  target_dirs=("$HOME/.agents/skills" "$HOME/.claude/skills")
fi
expected_target="$source_dir/$skill_name"
removed=0
conflicts=0

for target_dir in "${target_dirs[@]}"; do
  link_path="$target_dir/$skill_name"

  if [[ ! -e "$link_path" && ! -L "$link_path" ]]; then
    continue
  fi

  # Preserve files and links managed outside this repository.
  if [[ ! -L "$link_path" ]]; then
    printf 'error: not a repository skill symlink: %s\n' "$link_path" >&2
    ((conflicts += 1))
    continue
  fi

  link_target=$(readlink "$link_path")
  if [[ -e "$link_path" ]]; then
    if [[ ! "$link_path" -ef "$expected_target" ]]; then
      printf 'error: symlink points outside this repository: %s -> %s\n' \
        "$link_path" "$link_target" >&2
      ((conflicts += 1))
      continue
    fi
  elif [[ "$link_target" != "$expected_target" ]]; then
    printf 'error: symlink points outside this repository: %s -> %s\n' \
      "$link_path" "$link_target" >&2
    ((conflicts += 1))
    continue
  fi

  unlink "$link_path"
  printf 'unlinked   %s\n' "$link_path"
  ((removed += 1))
done

if ((conflicts > 0)); then
  exit 1
fi
if ((removed == 0)); then
  printf 'error: skill symlink not found: %s\n' "$skill_name" >&2
  exit 1
fi
