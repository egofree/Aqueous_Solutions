# Commit identity and the mail map

Date: 2026-10-29. Files: `.mailmap` (removed 2026-11-29), `scripts/check_all.sh`, `AGENTS.md`, `CONTRIBUTING.md`.

## Finding

Commits from 2026-10-01 onward, and every commit on `main` from 2026-10-25 09:34 (UTC-5) to the head of 2026-10-26, carried a placeholder author and committer identity (an `example.com` address). That identity was the `[user]` entry in the machine-wide Git configuration (`~/.gitconfig`) of the owner's workstation. Clones on that workstation without their own `user.email` setting inherited it. Clones that set the owner's identity in `.git/config` committed correctly. The commits were therefore made from the owner's clones and belong to the owner.

## Decision

The history was not rewritten at the time. A rewrite would have changed every commit hash from the first affected commit, needed a forced push of `main`, and broken every existing clone, fork and cited commit hash. `.mailmap` was chosen to map the placeholder identity to the owner instead, so that `git log`, `git shortlog` and `git blame` would show the owner's name while the commit objects stayed unchanged.

Update, 2026-11-29: the owner reversed this decision. On that date the history was rewritten so that every commit carried the owner's noreply identity as author and committer, with dates unchanged, and the placeholder identity was removed from the recorded file contents. `.mailmap` then mapped nothing that remained in the history and was removed, and the cited commit ids were mapped to their new ids in `docs-authority/rewritten_commits.json`.

## Prevention

`scripts/check_all.sh` was changed to fail when `git config user.email` is unset or is a placeholder address, and `AGENTS.md` and `CONTRIBUTING.md` were changed to state the identity to commit under. On 2026-11-29 that check was replaced by `scripts/check_identity.sh`, which pins the one identity in `scripts/commit_identity` and checks the effective identity and every commit in the whole history of the checked commit, with replace objects and grafts ignored (F-20261129-01, F-20261129-16); the pre-push hook applies it to every pushed commit.
