# Specmaker's check of a pull request, for any Git host: plain POSIX shell, with Git, OpenSSH and uv. Two variables tell it all:
#   SPECMAKER_BASE       the target branch of the pull request, such as main or refs/heads/main, or the full ID of a commit
#   SPECMAKER_APPROVERS  the content of your list of approvers, from a setting that no pull request can change
# Only if Git can't fetch the repository of the design by itself: SPECMAKER_DESIGN, the folder where the host has checked it out.
set -eu
: "${SPECMAKER_BASE:?set it to the target branch of the pull request}"
: "${SPECMAKER_APPROVERS:?set it to the content of the list of approvers}"
export GIT_TERMINAL_PROMPT=0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '%s\n' "$SPECMAKER_APPROVERS" > "$work/approvers"

specmaker() { uvx ayuna-specmaker@1.1.0 "$@"; }

# the whole history, and the target branch as it is now
if [ "$(git rev-parse --is-shallow-repository)" = true ]; then git fetch --quiet --unshallow origin; fi
base=${SPECMAKER_BASE#refs/heads/}
if [ "${#base}" -ne 40 ] || ! git rev-parse --quiet --verify "$base^{commit}" > /dev/null; then
  git fetch --quiet origin "+refs/heads/$base:refs/remotes/origin/$base" ||
    echo "specmaker: couldn't fetch '$base', so the check uses it as the host has fetched it" >&2
  base=origin/$base
fi

# a design in another repository: main's project.md says where, so that a pull request can't name another one
design=${SPECMAKER_DESIGN:-}
if [ -z "$design" ]; then
  url=$(specmaker design --repository "$base")
  if [ -n "$url" ]; then
    design=$work/design
    git clone --quiet -- "$url" "$design"
  fi
fi

specmaker audit --base "$base" --allowed-signers "$work/approvers" ${design:+--with "$design"}
