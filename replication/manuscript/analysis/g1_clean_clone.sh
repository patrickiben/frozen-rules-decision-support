#!/bin/sh
# G1: rerun the main chain from a fresh clone of the committed HEAD, not from the working tree.
# Usage: sh manuscript/analysis/g1_clean_clone.sh <scratch-dir> <python>
# Writes everything under <scratch-dir>. The author's tree and the weight cache are listed before and after,
# because a build that writes into another checkout would otherwise pass. Exit 0 means every step exited 0.
set -u
SRC=$(cd "$(dirname "$0")/../.." && pwd)
SCRATCH=${1:?scratch directory}
PY=${2:?python}
CLONE="$SCRATCH/g1_clone"
OUT="$SCRATCH/g1_records"
CACHE="$HOME/.cache/macgyver-bot"
rm -rf "$CLONE"
mkdir -p "$OUT"
date -u +%Y-%m-%dT%H:%M:%SZ > "$OUT/started_utc.txt"
git clone --quiet --branch private-development --single-branch "$SRC" "$CLONE" || exit 2
git -C "$CLONE" rev-parse HEAD > "$OUT/clone_head.txt"
git -C "$SRC" status --short > "$OUT/author_status_before.txt"
git -C "$SRC" rev-parse HEAD > "$OUT/author_head_before.txt"
find "$CACHE" -type f -not -path "*/venv/*" -not -path "*/external/*" -exec stat -f '%m %z %N' {} + | sort -k3 > "$OUT/cache_listing_before.txt"
uptime > "$OUT/load_start.txt"
"$PY" -c "import sys, numpy, scipy, sklearn, torch, matplotlib; print(sys.version); print('numpy', numpy.__version__); print('scipy', scipy.__version__); print('scikit-learn', sklearn.__version__); print('torch', torch.__version__); print('matplotlib', matplotlib.__version__)" > "$OUT/versions.txt" 2>&1
cd "$CLONE/manuscript" || exit 2
ANL_PYTHON="$PY" sh analysis/run_all.sh > "$OUT/run_all.out" 2>&1
CHAIN=$?
echo "run_all exit $CHAIN" >> "$OUT/run_all.out"
date -u +%Y-%m-%dT%H:%M:%SZ > "$OUT/finished_utc.txt"
uptime > "$OUT/load_end.txt"
git -C "$SRC" status --short > "$OUT/author_status_after.txt"
git -C "$SRC" rev-parse HEAD > "$OUT/author_head_after.txt"
find "$CACHE" -type f -not -path "*/venv/*" -not -path "*/external/*" -exec stat -f '%m %z %N' {} + | sort -k3 > "$OUT/cache_listing_after.txt"
git -C "$CLONE" status --short > "$OUT/clone_status_after.txt"
git -C "$CLONE" diff --stat > "$OUT/clone_diffstat_after.txt"
git -C "$CLONE" diff -- manuscript/results/numbers.tex > "$OUT/numbers_diff.txt"
grep -c " exit 0$" "$OUT/run_all.out" > "$OUT/steps_exit_zero.txt"
if grep -E " exit [1-9]" "$OUT/run_all.out"; then exit 1; fi
exit "$CHAIN"
