#!/usr/bin/env bash
# Installs the blindspots skill and its agents for the current user. See --help.
set -euo pipefail
unset CDPATH

case "${1:-}" in
  -h|--help)
    cat <<'HELP'
Usage: ./install.sh [projects-folder]

Installs the blind-spot finder for Claude Code, once per computer. You don't
need to run it for each project.

  projects-folder   where your project notes are kept. It must already exist.
                    Without it, the folder from the last time is used, or
                    ~/Obsidian/claude-vault/projects the first time.

Run it again after you update or edit these files, or to change the folder.
Needs Claude Code 2.1.295 or newer and Python 3.9 or newer.

Then start a new Claude Code session and type:  /blindspots --help
HELP
    exit 0 ;;
  -*)
    echo "install.sh: unknown option $1. Try ./install.sh --help" >&2
    exit 2 ;;
esac

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
roots="$source_dir/skill/scripts/allowed_roots.txt"
last_time="$(head -n 1 "$roots" 2>/dev/null || true)"
projects="${1:-${last_time:-$HOME/Obsidian/claude-vault/projects}}"
evals="$HOME/.cache/blindspots-evals"
skill_link="$HOME/.claude/skills/blindspots"
agents_dir="$HOME/.claude/agents"
marker="installed by blindspots/install.sh"

stop() { echo "install.sh: $1" >&2; exit 1; }

# Check everything first, so a refusal leaves nothing half-installed.
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null || stop "python3 must be Python 3.9 or newer"
[ -d "$projects" ] || stop "the projects folder doesn't exist: $projects"
# A link that leads nowhere is left over from a download that was moved.
if [ -e "$skill_link" ]; then
  [ "$(readlink "$skill_link" || true)" = "$source_dir/skill" ] || stop "something else is already at $skill_link"
fi
for agent in "$source_dir"/agents/*.md; do
  target="$agents_dir/$(basename "$agent")"
  if [ -e "$target" ] && ! grep -q "$marker" "$target"; then
    stop "something else is already at $target"
  fi
done

mkdir -p "$HOME/.claude/skills" "$agents_dir" "$evals"
[ -e "$skill_link" ] || { rm -f "$skill_link"; ln -s "$source_dir/skill" "$skill_link"; }
cp "$source_dir"/agents/*.md "$agents_dir/"
printf '%s\n%s\n' "$(cd "$projects" && pwd)" "$evals" > "$roots"

echo "Installed. Start a new Claude Code session and type: /blindspots --help"
echo "Agents can read only: $projects and $evals"
