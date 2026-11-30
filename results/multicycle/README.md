# Multi-cycle designs, 300 ps

The two designs optimised for the whole-trace variance summed over cycles 2
and 3 (`eval/run_multicycle_assign.py`, `MultiCycleCost` in
`eval/wholevar.py`), and the attacks on them (docs/HANDOFF2AYUSH.md, 11.14).
The designs are `results/vt/security_whole_c23_300ps.json` (w = 0) and
`results/vt/security_whole_c23_300ps_lw1e-6.json` (leakage weight 1e-6).

| File | What |
|---|---|
| `assign_300ps.txt` | Console output of both optimiser runs (WSL, 547 s and 535 s): timing closure, recovery, verification, held-out scores at cycles 2 and 3 for these and five earlier designs |
| `traces_c2_300ps.txt`, `traces_c3_300ps.txt` | Trace generation at cycles 2 and 3: baseline and both designs, 20 keys × 400 000 traces, seed 2026 (15 and 18 min) |
| `cpa_c2_300ps.json`, `.txt` | One-column template attack (`eval/cpa.py`, model `distance`) at cycle 2, noise 0 and 2000 pW (14 min) |
| `mc_c2_300ps.json`, `.txt` | Three-column attack (`eval/mc_attack.py`) at cycle 2, noise 0 and 2000 pW, profile 512 keys × 32 768 nonces (50 min) |
| `mc_c3_300ps.json`, `.txt` | The same at cycle 3 (56 min) |

The trace generation and attacks ran with Windows Python 3.12 and NumPy 2.4
(OpenBLAS); the optimiser ran in WSL (OpenSTA). The `.txt` files are the
console output. The runs were done outside the repository; the file paths
inside these files have been changed to the repository paths used in the
commands below, and nothing else.

Commands:

```
python3 eval/run_multicycle_assign.py --period 300 --cycles 2 3 \
    --compare results/vt/leakage_300ps.json results/vt/security_var_300ps.json \
    results/vt/security_var_300ps_lw1e-6.json results/vt/security_whole_300ps.json \
    results/vt/security_whole_300ps_lw1e-6.json \
    --out results/vt/security_whole_c23_300ps.json
```

The second design adds `--leak-weight 1e-6` and writes
`results/vt/security_whole_c23_300ps_lw1e-6.json`.

```
python3 -u eval/traces.py --assign results/vt/leakage_300ps.json \
    results/vt/security_whole_c23_300ps.json results/vt/security_whole_c23_300ps_lw1e-6.json \
    --experiments 20 --traces 400000 --seed 2026 \
    --out results/raw/traces_multicycle_c2_300ps.npz > results/multicycle/traces_c2_300ps.txt
python3 -u eval/cpa.py results/raw/traces_multicycle_c2_300ps.npz --model distance \
    --noise 0 2000 --json results/multicycle/cpa_c2_300ps.json > results/multicycle/cpa_c2_300ps.txt
python3 -u eval/mc_attack.py results/raw/traces_multicycle_c2_300ps.npz --noise 0 2000 \
    --json results/multicycle/mc_c2_300ps.json > results/multicycle/mc_c2_300ps.txt
```

Cycle 3: the same `traces.py` command with `--point secondary` and
`traces_multicycle_c3_300ps.npz`, then `mc_attack.py` on that file into
`mc_c3_300ps`.

The trace seed is that of `results/mc/`, so the baseline rows reproduce
`results/mc/mc_300ps.txt` (cycle 2) and `results/mc/mc_c3_300ps.txt`
(cycle 3) exactly. The trace files (about 280 MB each) are not in the
repository.
