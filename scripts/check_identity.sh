# SPDX-License-Identifier: CERN-OHL-S-2.0
# Copyright 2026 Mike Matthews.
#
# Commit-identity gate (F-20261116-07, F-20261125-18, F-20261129-01,
# F-20261129-16). Sourced by scripts/check_all.sh and by the pre-push hook that
# scripts/install_pre_push_hook.sh installs; scripts/test_check_identity.py
# exercises it.
#
# check_identity [<commit>] passes only when
#   * the effective author and committer identities (git var GIT_AUTHOR_IDENT
#     and GIT_COMMITTER_IDENT, so environment overrides count, not only
#     user.email) both equal the identity in scripts/commit_identity, and
#   * every commit in the whole history of <commit> (HEAD when omitted)
#     carries that identity, exactly, as author and as committer.
# No local ref bounds the check, so no rewritten remote-tracking ref, symref or
# tag can shrink it; replace objects and grafts are disabled, so neither can
# hide a commit; a shallow repository is refused, because part of its history
# is missing. The argument must name one commit (a range or an option is
# refused). Fields are read NUL-separated, so no character in a name or address
# can shift them. There is no allowlist. The gate reports; it never rewrites.
# Consequence: a merge made in the GitHub web interface (committer "GitHub")
# fails the gate; merge locally.

AQS_IDENTITY_FILE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/commit_identity"

check_identity() {
  local want var ident tip log h a c bad=""
  want="$(grep -v '^[[:space:]]*#' "$AQS_IDENTITY_FILE" 2>/dev/null | grep -m1 -v '^[[:space:]]*$')"
  if [ -z "$want" ]; then
    echo "   $AQS_IDENTITY_FILE is missing or names no identity"; return 1
  fi
  for var in GIT_AUTHOR_IDENT GIT_COMMITTER_IDENT; do
    if ! ident="$(git var "$var" 2>/dev/null)"; then
      echo "   git var $var failed: no usable identity is configured"; return 1
    fi
    ident="${ident% * *}"                     # drop the timestamp and the zone
    if [ "$ident" != "$want" ]; then
      echo "   effective $var is '$ident', not '$want'"; return 1
    fi
  done
  if [ "$(git rev-parse --is-shallow-repository 2>/dev/null)" != false ]; then
    echo "   shallow or unreadable repository: the whole history cannot be checked"; return 1
  fi
  case "${1:-HEAD}" in -*) echo "   '${1}' is not a commit"; return 1 ;; esac
  if ! tip="$(GIT_NO_REPLACE_OBJECTS=1 git rev-parse -q --verify "${1:-HEAD}^{commit}")"; then
    echo "   '${1:-HEAD}' is not a commit"; return 1
  fi
  log="$(mktemp)" || return 2
  if ! GIT_NO_REPLACE_OBJECTS=1 GIT_GRAFT_FILE=/nonexistent/aqs-no-grafts \
       git log --no-mailmap -z --format='%h%x00%an <%ae>%x00%cn <%ce>' "$tip" >"$log"; then
    rm -f "$log"; echo "   git log $tip failed"; return 1
  fi
  while IFS= read -r -d '' h && IFS= read -r -d '' a && { IFS= read -r -d '' c || [ -n "$c" ]; }; do
    if [ "$a" != "$want" ] || [ "$c" != "$want" ]; then
      bad+="   $h author '$a' committer '$c'"$'\n'
    fi
  done <"$log"
  rm -f "$log"
  if [ -n "$bad" ]; then
    echo "   commits not carrying '$want' as author and committer (history of ${1:-HEAD}, $tip):"
    printf '%s' "$bad"
    return 1
  fi
}
