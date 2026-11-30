#!/usr/bin/env bash
# Create an isolated worktree for a feature, carrying over local secrets and
# sharing the expensive Buildozer SDK/NDK directory via symlink.
set -euo pipefail

feature="${1:?usage: ./.opencode/scripts/worktree-swarm.sh <feature-name>}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
repo_name="$(basename "$repo_root")"
parent_dir="$(dirname "$repo_root")"
worktree="${parent_dir}/${repo_name}-${feature}"
branch="ai/${feature}"

if [[ -e "$worktree" ]]; then
  echo "ERROR: worktree path already exists: $worktree" >&2
  exit 1
fi

git -C "$repo_root" worktree add -b "$branch" "$worktree"
echo "Created worktree: $worktree (branch $branch)"

# Copy local-only secret/config files. Never commit them.
copy_local() {
  local src="$1"
  [[ -e "$src" ]] || return 0
  local rel="${src#"$repo_root"/}"
  mkdir -p "$worktree/$(dirname "$rel")"
  cp -p "$src" "$worktree/$rel"
  echo "Copied local file: $rel"
}

shopt -s nullglob
for f in "$repo_root"/.env* "$repo_root"/cookies.txt \
         "$repo_root"/*.keystore "$repo_root"/*.jks \
         "$repo_root"/KivyMusicApp/cookies.txt; do
  copy_local "$f"
done
shopt -u nullglob

# Avoid re-downloading gigabytes of SDK/NDK in every worktree.
if [[ -d "$repo_root/.buildozer" ]]; then
  ln -s "$repo_root/.buildozer" "$worktree/.buildozer"
  echo "Symlinked .buildozer -> $repo_root/.buildozer"
fi

echo
echo "Launch a separate OpenCode CLI session:"
echo "  cd $worktree && opencode"
echo
echo "When finished: git -C $repo_root worktree remove $worktree"
