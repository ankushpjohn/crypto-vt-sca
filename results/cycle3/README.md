# Cycle 3 (one clock cycle after the usual attack point), 300 ps

Results behind docs/HANDOFF2AYUSH.md, 11.10. Cycle 3 is `--point secondary`:
the flip-flops hold the round-1 output and the logic computes round 2. Run
with Windows Python 3.12 and NumPy 2.4. The `.txt` files are the console
output (`*.log` is git-ignored).

| File | What |
|---|---|
| `scores_c2.json`, `.txt` | Per-column scores at cycle 2, held-out seed 7, 8 keys |
| `scores_c3.json`, `.txt` | The same at cycle 3 |
| `scores_c3_32keys.json`, `.txt` | Cycle 3 with 32 keys: `key` and `nonce` shrink, `var` does not |
| `quiet_cells.txt` | Cells quiet at cycle 2 but active at cycle 3, and their flavours per design |
| `traces_c3_300ps.txt` | Trace generation; its last lines give each design's spread within a key |
| `cpa_c3_300ps.json`, `.txt` | One-column template attack at cycle 3: chance for every design |

Commands:

```
A="results/vt/leakage_300ps.json results/vt/security_var_300ps.json \
   results/vt/security_var_300ps_lw1e-6.json results/vt/security_whole_300ps.json \
   results/vt/security_whole_300ps_lw1e-6.json"
python3 eval/scoring.py $A --point primary --json results/cycle3/scores_c2.json
python3 eval/scoring.py $A --point secondary --json results/cycle3/scores_c3.json
python3 eval/scoring.py $A --point secondary --groups 8 --json results/cycle3/scores_c3_32keys.json
python3 eval/quiet_cells.py $A
python3 eval/traces.py --assign results/vt/leakage_300ps.json \
    results/vt/security_var_300ps_lw1e-6.json results/vt/security_whole_300ps.json \
    results/vt/security_whole_300ps_lw1e-6.json --experiments 20 --traces 400000 \
    --seed 2026 --point secondary --out results/raw/traces_c3_300ps.npz
python3 eval/cpa.py results/raw/traces_c3_300ps.npz --model distance --noise 0 2000 \
    --json results/cycle3/cpa_c3_300ps.json
```
