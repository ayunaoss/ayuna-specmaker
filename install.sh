#!/usr/bin/env bash
# Install the Ayuna specmaker skills into a project or user skills folder.
# Usage: install.sh [--agent agents|opencode|claude|antigravity] [--global | --target DIR]
#                   [--link] [--explicit-only] [--force] [--dry-run] [--uninstall]
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills"
SKILLS=(specmaker specmaker-ideate specmaker-propose specmaker-accredit specmaker-scrum specmaker-sprint specmaker-retro)

agent="agents"; global=0; target=""; link=0; explicit=0; force=0; dry=0; uninstall=0

usage() {
  sed -n '2,4p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'EOF'

Targets:
  --agent agents     ./.agents/skills          (--global: ~/.agents/skills)   DEFAULT; read by OpenCode, Codex, Cursor, others
  --agent opencode   ./.opencode/skills        (--global: ~/.config/opencode/skills)
  --agent claude     ./.claude/skills          (--global: ~/.claude/skills)
  --agent antigravity ./.agents/skills         (--global: ~/.gemini/config/skills)
  --target DIR       any directory

Options:
  --link             symlink skill folders instead of copying (updates follow the repo)
  --explicit-only    skills load only when named (@specmaker...), never auto-triggered
  --force            replace existing specmaker skill folders
  --dry-run          print what would happen
  --uninstall        remove the specmaker skill folders from the target
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --agent) agent="${2:-}"; shift 2 ;;
    --global) global=1; shift ;;
    --target) target="${2:-}"; shift 2 ;;
    --link) link=1; shift ;;
    --explicit-only) explicit=1; shift ;;
    --force) force=1; shift ;;
    --dry-run) dry=1; shift ;;
    --uninstall) uninstall=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -z "$target" ]]; then
  case "$agent:$global" in
    opencode:0) target=".opencode/skills" ;;
    opencode:1) target="${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills" ;;
    claude:0)   target=".claude/skills" ;;
    claude:1)   target="$HOME/.claude/skills" ;;
    agents:0|antigravity:0) target=".agents/skills" ;;
    antigravity:1) target="$HOME/.gemini/config/skills" ;;
    agents:1)   target="$HOME/.agents/skills" ;;
    *) echo "unknown agent '$agent' (agents, opencode, claude, antigravity)" >&2; exit 2 ;;
  esac
fi

if [[ $link -eq 1 && $explicit -eq 1 ]]; then
  echo "--explicit-only edits SKILL.md frontmatter, so it cannot be combined with --link" >&2
  exit 2
fi

run() { if [[ $dry -eq 1 ]]; then echo "  would: $*"; else "$@"; fi; }

if [[ $uninstall -eq 1 ]]; then
  echo "Removing specmaker skills from $target"
  for s in "${SKILLS[@]}"; do
    if [[ -e "$target/$s" || -L "$target/$s" ]]; then run rm -rf "${target:?}/$s"; [[ $dry -eq 1 ]] || echo "  removed $s"; fi
  done
  # links into this repository's skills folder that are left dangling by a skill that no longer exists here
  for l in "$target"/*; do
    if [[ -L "$l" && ! -e "$l" && "$(readlink "$l")" == "$SRC"/* ]]; then
      run rm -f "$l"; [[ $dry -eq 1 ]] || echo "  removed dangling link $(basename "$l")"
    fi
  done
  # remove the empty folder the install created (and the default .agents/ around it); never anything else
  if [[ $dry -eq 0 && -d "$target" ]] && rmdir "$target" 2>/dev/null; then
    echo "  removed empty $target"
    [[ "$(basename "$(dirname "$target")")" == ".agents" ]] && rmdir "$(dirname "$target")" 2>/dev/null || true
  fi
  exit 0
fi

case "$(uname -s)" in
  Linux|Darwin) ;;
  *) echo "error: specmaker supports Linux, macOS and WSL2 only (detected $(uname -s))" >&2; exit 1 ;;
esac
if [[ $explicit -eq 1 ]] && ! command -v python3 >/dev/null 2>&1; then echo "error: --explicit-only needs python3" >&2; exit 1; fi
if ! command -v ssh-keygen >/dev/null 2>&1; then
  echo "error: OpenSSH is required (signed human approvals use ssh-keygen -Y). Install openssh-client." >&2; exit 1
fi
ssh_ver="$(ssh -V 2>&1 | sed -n 's/.*OpenSSH_\([0-9]*\)\.\([0-9]*\).*/\1 \2/p')"
read -r ssh_major ssh_minor <<<"${ssh_ver:-0 0}"
if (( ssh_major < 8 || (ssh_major == 8 && ssh_minor < 1) )); then
  echo "error: OpenSSH 8.1+ is required for ssh-keygen -Y (found: $(ssh -V 2>&1))" >&2; exit 1
fi

for s in "${SKILLS[@]}"; do
  if [[ -e "$target/$s" || -L "$target/$s" ]] && [[ $force -eq 0 ]]; then
    echo "error: $target/$s already exists (use --force to replace, or --uninstall first)" >&2
    exit 1
  fi
done

echo "Installing specmaker skills into $target ($([[ $link -eq 1 ]] && echo symlink || echo copy)$([[ $explicit -eq 1 ]] && echo ', explicit-only'))"
run mkdir -p "$target"
for s in "${SKILLS[@]}"; do
  [[ -e "$target/$s" || -L "$target/$s" ]] && run rm -rf "${target:?}/$s"
  if [[ $link -eq 1 ]]; then
    run ln -s "$SRC/$s" "$target/$s"
  else
    run cp -R "$SRC/$s" "$target/$s"
    [[ $dry -eq 0 ]] && find "$target/$s" -name '__pycache__' -type d -prune -exec rm -rf {} +
  fi
  echo "  $s"
done

if [[ $explicit -eq 1 && $dry -eq 0 ]]; then
  python3 - "$target" "${SKILLS[@]}" <<'PY'
import sys, pathlib, re
root = pathlib.Path(sys.argv[1])
for name in sys.argv[2:]:
    p = root / name / "SKILL.md"
    text = p.read_text(encoding="utf-8")
    head, sep, body = text[4:].partition("\n---\n")
    if "disable-model-invocation" not in head:
        head += "\ndisable-model-invocation: true"
    if "opencode/autoinvoke" not in head:
        head = re.sub(r"^metadata:\n", "metadata:\n  opencode/autoinvoke: false\n", head, count=1, flags=re.M)
    p.write_text("---\n" + head + sep + body, encoding="utf-8")
PY
  echo "  marked explicit-only (disable-model-invocation, opencode/autoinvoke: false)"
fi

command -v specmaker >/dev/null 2>&1 || cat <<'EOF'

The skills also need the specmaker command, which is not on PATH yet. Install it with:
  uv tool install git+https://github.com/ayunaoss/ayuna-specmaker
EOF

cat <<EOF

Done. Next steps:
  0. Check the installation: specmaker doctor
  1. Register yourself as an approver (once per person; a hardware key is best):
       specmaker approvers add --principal <you@example.com> --key ~/.ssh/id_ed25519_sk.pub
  2. Start your agent in the project (OpenCode: \`opencode\`) and say: @specmaker set this project up
  3. Read docs/how-to.md in the specmaker repository for recipes and examples.
All commands: specmaker --help
EOF
