#!/bin/bash
# Deploy a tagged release to the shared production clone on S3DF.
#
# Usage: ./deploy.sh <tag> [target]
#   tag     a release tag that exists on origin (e.g. 2.0.0)
#   target  deployment clone (default: the shared TMO tools clone)
#
# Refuses to act if the target tree has local modifications, so production
# never silently runs code that is not a named, clean state. If this stops
# you, commit or stash the local edits (configs belong in experiment
# directories, loaded with the path form of -c, not in the deployed tree).
set -euo pipefail

TAG=${1:?usage: deploy.sh <tag> [target]}
TARGET=${2:-/sdf/group/lcls/ds/tools/tmo/tmo-standard-processing}
ACL_GROUP=${ACL_GROUP:-ps-tmo}

# Everything this script creates must be group writable.
umask 002

cd "$TARGET"
git rev-parse --is-inside-work-tree >/dev/null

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
    setfacl -R -m "g:$ACL_GROUP:rwX" -m "d:g:$ACL_GROUP:rwX" . 2>/dev/null || true
fi

# Keep manual pulls and checkouts covered too: make sure both hook names
# carry the sweep.
for HOOK in post-merge post-checkout; do
    if [ ! -e ".git/hooks/$HOOK" ]; then
        printf '#!/bin/bash\nsetfacl -R -m g:%s:rwX -m d:g:%s:rwX . 2>/dev/null || true\n' "$ACL_GROUP" "$ACL_GROUP" > ".git/hooks/$HOOK"
        chmod 775 ".git/hooks/$HOOK"
        echo "Installed .git/hooks/$HOOK (ACL sweep)"
    fi
done

if [ "$(git config core.sharedRepository || true)" != "group" ]; then
    echo "WARNING: core.sharedRepository is not 'group' in $TARGET;"
    echo "run: git config core.sharedRepository group"
fi

LINE="$(date -u +%Y-%m-%dT%H:%M:%SZ) $USER deployed $AFTER (was $BEFORE)"
echo "$LINE" | tee -a .git/deploy_history
echo "Deployed $TARGET to $AFTER"
