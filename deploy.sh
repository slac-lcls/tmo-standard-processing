#!/bin/bash
# Deploy a tagged release to the shared production clone on S3DF.
#
# Usage: ./deploy.sh <tag> [target]
#   tag     a release tag that exists on origin (e.g. 2.0.0)
#   target  deployment clone (default: the clone you are standing in).
#           To deploy production, run it from the shared TMO tools clone
#           or pass that path explicitly.
#
# Refuses to act if the target tree has local modifications, so production
# never silently runs code that is not a named, clean state. If this stops
# you, commit or stash the local edits (configs belong in experiment
# directories, loaded with the path form of -c, not in the deployed tree).
set -euo pipefail

TAG=${1:?usage: deploy.sh <tag> [target]}
TARGET=${2:-$PWD}
ACL_GROUPS=${ACL_GROUPS:-"ps-tmo ps-data"}

# One -m pair per group, reused by the sweep below and the installed hooks.
ACL_ARGS=""
for G in $ACL_GROUPS; do
    ACL_ARGS+=" -m g:$G:rwX -m d:g:$G:rwX"
done

# Everything this script creates must be group writable.
umask 002

cd "$TARGET"
git rev-parse --is-inside-work-tree >/dev/null
# Operate on the whole clone even when invoked from a subdirectory,
# so the ACL sweep and hook install cover the full tree.
cd "$(git rev-parse --show-toplevel)"
TARGET=$PWD

# -uno: modified tracked files block a deploy; untracked files (logs,
# scratch notes) do not, though they still should not accumulate here
DIRTY=$(git status --porcelain -uno)
if [ -n "$DIRTY" ]; then
    echo "REFUSING to deploy: $TARGET has local modifications:"
    echo "$DIRTY"
    echo "Commit or stash them first. Production must be a clean, named state."
    exit 1
fi

git fetch origin --tags
if ! git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
    echo "REFUSING to deploy: tag '$TAG' not found on origin."
    exit 1
fi

BEFORE=$(git describe --tags --always --dirty)
git checkout --quiet "tags/$TAG"
AFTER=$(git describe --tags --always --dirty)

# Shared clone permission sweep. Checkout recreates files owned by whoever
# deploys, so grant the group on everything we can and set default ACLs so
# new files inherit. setfacl fails on files owned by someone else; those
# already carry ACLs from their owner's earlier sweep, so errors are expected
# and suppressed. (The clone also carries a local post-merge hook doing this
# for plain git pull; deploys cannot rely on it because checkout never fires
# post-merge.)
if command -v setfacl >/dev/null; then
    # shellcheck disable=SC2086  # ACL_ARGS is a flat flag list, word splitting is intended
    setfacl -R $ACL_ARGS . 2>/dev/null || true
fi

# Keep manual pulls and checkouts covered too: make sure both hook names
# carry the sweep.
for HOOK in post-merge post-checkout; do
    if [ ! -e ".git/hooks/$HOOK" ]; then
        printf '#!/bin/bash\nsetfacl -R%s . 2>/dev/null || true\n' "$ACL_ARGS" > ".git/hooks/$HOOK"
        chmod 775 ".git/hooks/$HOOK"
        echo "Installed .git/hooks/$HOOK (ACL sweep)"
    else
        for G in $ACL_GROUPS; do
            if ! grep -q "g:$G:" ".git/hooks/$HOOK" 2>/dev/null; then
                echo "NOTE: .git/hooks/$HOOK exists but does not grant $G;"
                echo "update it by hand or remove it and redeploy to regenerate."
                break
            fi
        done
    fi
done

if [ "$(git config core.sharedRepository || true)" != "group" ]; then
    echo "WARNING: core.sharedRepository is not 'group' in $TARGET;"
    echo "run: git config core.sharedRepository group"
fi

LINE="$(date -u +%Y-%m-%dT%H:%M:%SZ) $USER deployed $AFTER (was $BEFORE)"
echo "$LINE" | tee -a .git/deploy_history
echo "Deployed $TARGET to $AFTER"
