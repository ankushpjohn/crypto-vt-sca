# Three-column template attack, 300 ps

Results of `eval/mc_attack.py` (docs/HANDOFF2AYUSH.md, 11.9). Run with
Windows Python 3.12 and NumPy 2.4 (OpenBLAS); the WSL NumPy is much slower.

| File | What |
|---|---|
| `mc_300ps.json`, `mc_300ps.txt` | Four 300 ps designs, noise 0 and 2000 pW, profile 512 keys × 32 768 nonces (79 min) |
| `mc_300ps_half.json`, `mc_300ps_half.txt` | Convergence check: half the profile (256 keys), baseline and `var` low-power design, noise 0 (37 min) |

The `.txt` files are the console output (`*.log` is git-ignored).

Commands (trace seed 2026, as in `results/cpa_300ps_whole.json`):

```
python3 eval/traces.py --assign results/vt/leakage_300ps.json \
    results/vt/security_var_300ps_lw1e-6.json results/vt/security_whole_300ps.json \
    results/vt/security_whole_300ps_lw1e-6.json --experiments 20 --traces 400000 \
    --seed 2026 --out results/raw/traces_whole_300ps.npz
python3 eval/mc_attack.py results/raw/traces_whole_300ps.npz --noise 0 2000 \
    --json results/mc/mc_300ps.json
```

The convergence check ran on a copy of the trace file holding only the first
two designs, with `--profile-keys 256 --noise 0`. Running that on the full
file gives the same two rows plus the other two designs.
