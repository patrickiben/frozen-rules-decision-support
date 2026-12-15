#!/bin/sh
# Runs Experiments A to D and F, the figures and the numbers. Needs numpy, scipy, scikit-learn, matplotlib, PyTorch and the meta-trained weights.
# Separately, and not repeated here: proving_ground/hope_train.py (meta-training), analysis/exp_g_hjepa.py (official H-JEPA,
# its own environment and the authors' weights) and proving_ground/rlcp_train.py (needs the Laya checkpoint).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
PY=${ANL_PYTHON:-python3}
mkdir -p "$ROOT/results"
cd "$ROOT" || exit 2
"$PY" analysis/make_manifest.py || exit 2
"$PY" analysis/exp_a_invariants.py --out results/exp_a_invariants.json > results/exp_a_invariants.log 2>&1
echo "exp_a exit $?"
"$PY" analysis/exp_a_mutants.py > results/exp_a_mutants.log 2>&1
echo "exp_a_mutants exit $?"
ANL_WORKERS=14 "$PY" analysis/exp_b_learning.py > results/exp_b_learning.log 2>&1
echo "exp_b exit $?"
ANL_WORKERS=14 "$PY" analysis/exp_c_gate.py > results/exp_c_gate.log 2>&1
echo "exp_c exit $?"
ANL_WORKERS=14 "$PY" analysis/exp_posthoc.py > results/exp_posthoc.log 2>&1
echo "exp_posthoc exit $?"
# Settings for Experiment D were chosen once by "exp_d_modules.py tune" on separate seeds and live in config/.
ANL_WORKERS=14 "$PY" analysis/exp_d_modules.py run > results/exp_d_modules.log 2>&1
echo "exp_d exit $?"
ANL_WORKERS=14 "$PY" analysis/exp_d_posthoc.py > results/exp_d_posthoc.log 2>&1
echo "exp_d_posthoc exit $?"
ANL_WORKERS=14 "$PY" analysis/exp_f_decisions.py > results/exp_f_decisions.log 2>&1
echo "exp_f exit $?"
"$PY" analysis/make_figures.py
"$PY" analysis/make_numbers.py
