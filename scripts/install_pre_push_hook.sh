#!/usr/bin/env bash
# SPDX-License-Identifier: CERN-OHL-S-2.0
# Copyright 2026 Mike Matthews.
#
# Optional: install a local Git pre-push hook for this clone. Before every push
# it checks the identity of every pushed commit through its whole history
# (scripts/check_identity.sh), runs scripts/check_all.sh, then hands the same
# ref lines to git lfs pre-push (F-20261129-17, F-20261129-18). The hook lives only in your clone
# (.git/hooks/pre-push); remove that file to uninstall. Skip it once with
# `git push --no-verify`.
#
# The hook only checks and blocks. It never regenerates a tree, never commits
# and never pushes: a hook that repaired and re-pushed hid a stale tree behind
# a green result and wrote its log to /tmp (R-5, F-20261116-11). A stale tree
# is reported and the push stops; the operator regenerates and commits.
set -eu
cd "$(dirname "$0")/.."
hook="$(git rev-parse --git-path hooks)/pre-push"
if [ -e "$hook" ] && ! grep -q "scripts/check_all.sh" "$hook"; then
  echo "A different pre-push hook already exists at $hook; not replacing it." >&2
  echo "Inspect it, remove it, then rerun this script." >&2
  exit 1
fi
cat > "$hook" <<'HOOK'
#!/usr/bin/env bash
# Installed by scripts/install_pre_push_hook.sh
#
# Blocks the push unless
#   1. every local commit being pushed (each <local sha> git passes on stdin;
#      a deletion's all-zero sha is skipped) carries the project identity
#      through its whole history (scripts/check_identity.sh, F-20261129-17),
#   2. the full commit gate scripts/check_all.sh passes on the checkout, and
#   3. git lfs pre-push uploads the LFS objects, with the same ref lines.
# It writes nothing outside .scratch/ and never commits or pushes on its own.
# Remove this file to uninstall; `git push --no-verify` skips it once.
set -u
root="$(git rev-parse --show-toplevel)" || exit 1
refs="$(mktemp)" || exit 1
trap 'rm -f "$refs"' EXIT
cat >"$refs"
if [ ! -f "$root/scripts/check_identity.sh" ]; then
  echo "pre-push: $root/scripts/check_identity.sh is missing; the pushed commits cannot be checked." >&2
  exit 1
fi
. "$root/scripts/check_identity.sh"
fail=0
while read -r lref lsha rref rsha; do
  [ -n "${lsha:-}" ] || continue
  case "$lsha" in *[!0]*) ;; *) continue ;; esac   # a deletion pushes no commit
  echo "pre-push: commit identity of $lref ($lsha) -> $rref"
  check_identity "$lsha" || fail=1
done <"$refs"
[ "$fail" = 0 ] || { echo "pre-push: a pushed commit does not carry the project identity; push stopped." >&2; exit 1; }
"$root/scripts/check_all.sh" </dev/null || exit 1
if ! command -v git-lfs >/dev/null 2>&1; then
  printf >&2 "\nThis repository is configured for Git LFS but 'git-lfs' was not found on your path.\n"
  exit 2
fi
git lfs pre-push "$@" <"$refs"
HOOK
chmod +x "$hook"
echo "Installed $hook"
