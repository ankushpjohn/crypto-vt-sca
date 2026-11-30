# The `key` design, 300 ps

Attacks on `results/vt/security_key_300ps.json`, the design optimised for the
`key` interaction metric (cost `security-key`, leakage weight 0; commit fe41722),
and its whole-trace variance in every cycle.

| File | What |
|---|---|
| `traces_c2_300ps.txt`, `traces_c3_300ps.txt` | Trace generation at cycles 2 and 3: baseline and the `key` design, 20 keys × 400 000 traces, seed 2026 (15 min each) |
| `cpa_c2_300ps.json`, `.txt` | One-column template attack (`eval/cpa.py`, model `distance`) at cycle 2, noise 0 and 2000 pW (13 min) |
| `mc_c2_300ps.json`, `.txt` | Three-column attack (`eval/mc_attack.py`) at cycle 2, noise 0 and 2000 pW, profile 512 keys × 32 768 nonces (42 min) |
| `mc_c3_300ps.json`, `.txt` | The same at cycle 3 (42 min) |
| `scan_300ps.json`, `.md`, `.txt` | `eval/cycle_scan.py` over cycles 2–14: baseline, `key`, `var` w = 1e-6 and both multi-cycle designs (6 min) |

Everything ran with Windows Python 3.12 and NumPy 2.4 (OpenBLAS). The `.txt`
files are the console output. The runs were done outside the repository; the file
paths inside these files have been changed to the repository paths used in the
commands below, and nothing else.

Commands:

```
python3 -u eval/traces.py --assign results/vt/leakage_300ps.json \
    results/vt/security_key_300ps.json --experiments 20 --traces 400000 --seed 2026 \
    --out results/raw/traces_key_c2_300ps.npz > results/key/traces_c2_300ps.txt
python3 -u eval/cpa.py results/raw/traces_key_c2_300ps.npz --model distance \
    --noise 0 2000 --json results/key/cpa_c2_300ps.json > results/key/cpa_c2_300ps.txt
python3 -u eval/mc_attack.py results/raw/traces_key_c2_300ps.npz --noise 0 2000 \
    --json results/key/mc_c2_300ps.json > results/key/mc_c2_300ps.txt
python3 -u eval/cycle_scan.py results/vt/leakage_300ps.json \
    results/vt/security_key_300ps.json results/vt/security_var_300ps_lw1e-6.json \
    results/vt/security_whole_c23_300ps.json results/vt/security_whole_c23_300ps_lw1e-6.json \
    --out results/key/scan_300ps > results/key/scan_300ps.txt
```

Cycle 3: the same `traces.py` command with `--point secondary` and
`traces_key_c3_300ps.npz`, then `mc_attack.py` on that file into `mc_c3_300ps`.

The trace seed is that of `results/mc/` and `results/multicycle/`, so the baseline
rows reproduce `results/mc/mc_300ps.txt`, `results/mc/mc_c3_300ps.txt` and
`results/multicycle/cpa_c2_300ps.txt` exactly, and the scan's cycle-2 baseline is
3 736 748 pW², as in `results/cycles/`. The trace files (about 230 MB each) are not
in the repository.
