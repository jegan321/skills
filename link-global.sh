#!/usr/bin/env bash

# Share this repository's global instructions with Codex and Claude Code
# across local projects through symlinks in their configuration directories.

set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source_file="$script_dir/global.md"

usage() {
  printf 'Usage: %s\n' "${0##*/}" >&2
}

if (($# != 0)); then
  usage
  exit 2
fi

# The override keeps tests and one-off installations isolated from the real
# home directory.
codex_target_dir=${CODEX_TARGET_DIR:-"$HOME/.codex"}
claude_target_dir=${CLAUDE_TARGET_DIR:-"$HOME/.claude"}
link_paths=("$codex_target_dir/AGENTS.md" "$claude_target_dir/CLAUDE.md")

if [[ ! -f "$source_file" ]]; then
  printf 'error: global instructions not found: %s\n' "$source_file" >&2
  exit 1
fi

conflicts=0

for link_path in "${link_paths[@]}"; do
  mkdir -p -- "$(dirname -- "$link_path")"

  # Preserve every existing file, directory, or symlink that points elsewhere.
  if [[ -e "$link_path" || -L "$link_path" ]]; then
    if [[ "$link_path" -ef "$source_file" ]]; then
      printf 'unchanged  %s -> %s\n' "$link_path" "$source_file"
    else
      printf 'conflict   %s already exists at %s\n' "${link_path##*/}" "$link_path" >&2
      ((conflicts += 1))
    fi
    continue
  fi

  # Absolute source paths keep the links valid from any working directory.
  ln -s -- "$source_file" "$link_path"
  printf 'linked     %s -> %s\n' "$link_path" "$source_file"
done

if ((conflicts > 0)); then
  exit 1
fi
