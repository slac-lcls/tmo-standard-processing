#!/bin/bash
# move_shmem_summaries.sh  (single-pass, for cron)
#
# Move COMPLETED shmem summaries from the tmoopr staging dir into each
# experiment's stats/summary tree. Intended to run from cron on an SDF node
# (sdfiana*) where BOTH /sdf/home/t/tmoopr/... and /sdf/data/lcls/ds/tmo/...
# are mounted and the stats/ ACLs are honored.
#
# Staging tree mirrors the destination:
#   SRC/{exp}/ShmemSummary/ShmemSummary_<ts>/report.html
#     -> /sdf/data/lcls/ds/tmo/{exp}/stats/summary/ShmemSummary/ShmemSummary_<ts>/report.html

set -u

SRC="/sdf/home/t/tmoopr/shmem_summaries"
MIN_AGE_MIN=1          # skip dirs modified within this many minutes (still being written)
LOCK="/tmp/move_shmem_summaries.lock"

# --- prevent overlapping runs (cron can fire again before the last finished) ---
exec 9>"$LOCK" || exit 0
if ! flock -n 9; then
    # another instance holds the lock; quietly exit
    exit 0
fi

[ -d "$SRC" ] || exit 0

ts() { date '+%Y-%m-%d %H:%M:%S'; }

echo "starting shared memory logs on echo $(hostname) by $(whoami)"
while true; do

    sleep 10

    # find exactly the ShmemSummary_<ts> dirs: SRC/<exp>/ShmemSummary/<ts>
    find "$SRC" -mindepth 3 -maxdepth 3 -type d -name 'ShmemSummary_*' 2>/dev/null | while read -r summary_dir; do

        # skip dirs touched recently -> still being written by the shmem job
        if [ -n "$(find "$summary_dir" -mmin -"$MIN_AGE_MIN" 2>/dev/null)" ]; then
            continue
        fi

        rel="${summary_dir#$SRC/}"        # <exp>/ShmemSummary/<ts>
        exp="${rel%%/*}"                  # <exp>
        ts_dir="${summary_dir##*/}"       # ShmemSummary_<ts>

        dest_base="/sdf/data/lcls/ds/tmo/${exp}/stats/summary/ShmemSummary"
        dest="${dest_base}/${ts_dir}"

        # already moved?
        if [ -d "$dest" ]; then
            echo "$dest is already moved"
            continue
        fi

        # destination experiment tree reachable here?
        if [ ! -d "/sdf/data/lcls/ds/tmo/${exp}" ]; then
            echo "$(ts) [skip] ${exp}: experiment dir not accessible here"
            continue
        fi

        echo "$(ts) moving ${summary_dir} -> ${dest}"
        if ! mkdir -p "$dest_base" 2>/dev/null; then
            echo "$(ts) [err] cannot create ${dest_base} (permission?)"
            continue
        fi

        # cross-filesystem move (home -> data): copy to a temp name, verify, then
        # swap into place and remove source, so an interrupted copy never leaves a
        # partial report.html at the final path.
        tmp="${dest}.incoming.$$"
        if cp -r "$summary_dir" "$tmp" 2>/dev/null; then
            mv "$tmp" "$dest" 2>/dev/null && rm -rf "$summary_dir" \
                && echo "$(ts) done: ${dest}/report.html" \
                || echo "$(ts) [err] finalizing ${dest}"
        else
            echo "$(ts) [err] copy failed for ${summary_dir}"
            rm -rf "$tmp" 2>/dev/null
        fi
    done
done

exit 0