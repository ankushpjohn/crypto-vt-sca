# Leakage in every clock cycle, 300 ps

Results behind docs/HANDOFF2AYUSH.md, 11.17: the cross-check of the
provisional all-cycle scan in 11.13. `eval/netlist_eval.py` can stop in any
cycle c = 2..14 (`--point c`; `primary` = 2 and `secondary` = 3 remain as
aliases). In cycle c the state register holds the state after c − 2 rounds
(`init_states(...)[c − 2]` of `model/ascon_ref.py`) and the logic computes
the next round. Cycle 14 holds the final state with `done` high; from cycle
15 the free-running register applies a non-standard round, which the
reference model does not describe. `python3 eval/netlist_eval.py` checks
every cycle against the model, including `busy` (1 in cycles 2–13, 0 in 14)
and `done` (1 only in 14).

| File | What |
|---|---|
| `scan_300ps.md` | Whole-trace variance per cycle (ratio to the baseline), worst cycle per design, per-column `var` and `key` per cycle, one table per cycle |
| `scan_300ps.json` | Every number |
| `scan_300ps.txt` | Console output |

The whole-trace variance is `eval/wholevar.py`'s definition (8 random keys ×
4096 nonces, seed 7, unbiased variance within a key, mean over keys) at each
cycle; at cycle 2 it equals `WholeData(core, 8, 4096, 7).whole(...)`
exactly. The per-column scores are `eval/scoring.py`'s (8 balanced keys ×
4096 nonces, held-out seed 7, split estimator). Six designs, all 13 cycles:
5 min in WSL (NumPy 1.21 with OpenBLAS).

Command (the first design is the reference for the ratios):

```
python3 eval/cycle_scan.py results/vt/leakage_300ps.json \
    results/vt/security_var_300ps.json results/vt/security_var_300ps_lw1e-6.json \
    results/vt/security_whole_300ps.json results/vt/security_whole_300ps_lw1e-6.json \
    results/nonces/security_var_300ps_n32k.json \
    --out results/cycles/scan_300ps | tee results/cycles/scan_300ps.txt
```

`--spread` also generates traces (8 keys × 32 768, trace seed 2026) and adds
the spread within a key. A single cycle's per-column scores come from
`python3 eval/scoring.py <designs> --point c`.
