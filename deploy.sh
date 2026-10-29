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

cd "$TARGET"
git rev-parse --is-inside-work-tree >/dev/null

DIRTY=$(git status --porcelain)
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

LINE="$(date -u +%Y-%m-%dT%H:%M:%SZ) $USER deployed $AFTER (was $BEFORE)"
echo "$LINE" | tee -a .deploy_history
echo "Deployed $TARGET to $AFTER"
