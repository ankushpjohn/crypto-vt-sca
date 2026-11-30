# Why `var` low power resists the three-column attack better than the whole-trace designs, 300 ps

Analysis of the three-column attack (`eval/mc_attack.py`) at cycle 2, 300 ps, no
added noise, on eight designs: the baseline (`leakage_300ps`), `var`
(`security_var_300ps`), `var` w = 1e-6, `var` with 32 768 training nonces
(`results/nonces/security_var_300ps_n32k.json`), both whole-trace designs and both
multi-cycle designs. Question: why is `var` w = 1e-6 harder to attack (6792 traces
to 90 % column success) than the whole-trace (5176) and multi-cycle (3944)
designs, although its whole-trace variance is larger?

Answer, in short: the attack's noise is the whole within-key variance V (R/V ≥ 0.97
for every design). The designs are ordered by a column-level signal-to-noise ratio:
the evidence the attack's per-column decision gets from a column's 15 triples, with
the correlation between their noise, divided by V (Spearman ρ = −0.97 against
N90). Per-triple variance splits do not order them (ρ = +0.25). For `var` w = 1e-6
only a median 42 % of a column's key evidence survives the attack's per-triple
maximum over hypotheses (the best wrong hypothesis changes a partner column's key
bits in 60 % of cases), against 87–93 % for the whole-trace and multi-cycle designs
and 95 % for the baseline. Template error is not the cause: from 256 to 1024
profiling keys column success changes by at most about 0.02 for every design
tested, and with 1024 keys `var` w = 1e-6 needs 6792 traces against 3006 for
multi-cycle and 2291 for the baseline.

| File | What |
|---|---|
| `prof512_s3131.txt` | Profile of all eight designs, 512 keys × 32 768 nonces, seed 3131 (the attack's own profile; sums kept in four groups of 128 keys), 90 min |
| `prof512_s4242.txt` | Second, independent profile: baseline, `var` w = 1e-6, multi-cycle w = 0; 512 keys, seed 4242, 63 min |
| `attack_stats.txt` | Per-key, per-triple class sums of the attack traces (two halves of 200 000), 4 min |
| `att512.json`, `.txt` | Attack rerun with the seed-3131 profile, all eight designs (reproduces `results/mc/mc_300ps`, `results/multicycle/mc_c2_300ps` and the 32k rows exactly), 22 min |
| `att256a.json`, `.txt`, `att256b.json`, `.txt` | The same with keys 0–255 / 256–511 of that profile, three designs |
| `att512b.json`, `.txt` | The same with the seed-4242 profile, three designs |
| `att1024.json`, `.txt` | The same with both profiles together (1024 keys), three designs |
| `profile_size_curves.txt` | Column success at 1745–8913 traces for the five profiles above |
| `an512.json`, `.txt` | Per-triple split: V, R, B, key-dependent K, nonce-only P̄, mismatch δ, K/R |
| `corr512.json`, `.txt` | Column-level SNR (independent and correlated triples) and the predicted N50/80/90 and success at 400k |
| `corr256.json`, `.txt` | The same with the 256-key templates (keys 0–255), three designs |
| `corr512_ideal.json`, `.txt` | The same with cross-half "perfect" templates. Biased low where many hypotheses are near-tied (the `var` designs); not used for conclusions |
| `ambig.txt` | Partner compensation: kept fraction of the column evidence (median, 10th percentile), share of best wrong hypotheses that change a partner's key bits |
| `keydiff.txt`, `keydiff_table.txt` | Model-free key sensitivity Q = Var_n[S(k′,n) − S(k,n)] per column and key class (4 attack keys × 1024 nonces), 4 min |
| `column_snr_table.txt`, `split_and_snr_rows.txt`, `summary.txt` | Tables and Spearman ρ against the observed N90 |
| `scripts/` | The analysis scripts (none of them changes project code; they import from `eval/`) |

Everything ran with Windows Python 3.12 and NumPy 2.4 (OpenBLAS). The `.txt` files
are the console output. The runs were done outside the repository; the file paths
inside these files have been changed to the repository paths used in the commands
below, and nothing else. The profiles (`prof512_*.npz`, 377 MB and 168 MB), the
class sums (`attack_stats.npz`, 59 MB) and `keydiff.npz` are `.npz` files and are
not in the repository; the commands put them in `results/raw/varwhole/`.

Inputs: the cycle-2 trace files of `results/mc/`, `results/multicycle/` and
`results/nonces/` (20 keys × 400 000 traces, seed 2026; they share keys and nonces,
and their baseline traces are identical, which `attack_stats.py` checks):
`results/raw/traces_whole_300ps.npz`, `results/raw/traces_multicycle_c2_300ps.npz`,
`results/raw/traces_n32k_300ps.npz`.

Commands, from the repository root (`S=results/varwhole/scripts`,
`O=results/varwhole`, `R=results/raw/varwhole`):

```
python -u $S/profile_groups.py --keys 512 --groups 4 --seed 3131 --out $R/prof512_s3131.npz > $O/prof512_s3131.txt
python -u $S/profile_groups.py --keys 512 --groups 4 --seed 4242 --designs 0 2 6 --out $R/prof512_s4242.npz > $O/prof512_s4242.txt
python -u $S/attack_stats.py $R/attack_stats.npz > $O/attack_stats.txt

python -u $S/run_attack.py $O/att512.json --prof $R/prof512_s3131.npz --designs leakage_300ps \
    security_var_300ps security_var_300ps_lw1e-6 security_var_300ps_n32k security_whole_300ps \
    security_whole_300ps_lw1e-6 security_whole_c23_300ps security_whole_c23_300ps_lw1e-6 > $O/att512.txt
D3="leakage_300ps security_var_300ps_lw1e-6 security_whole_c23_300ps"
python -u $S/run_attack.py $O/att256a.json --prof $R/prof512_s3131.npz:0,1 --designs $D3 > $O/att256a.txt
python -u $S/run_attack.py $O/att256b.json --prof $R/prof512_s3131.npz:2,3 --designs $D3 > $O/att256b.txt
python -u $S/run_attack.py $O/att512b.json --prof $R/prof512_s4242.npz --designs $D3 > $O/att512b.txt
python -u $S/run_attack.py $O/att1024.json --prof $R/prof512_s3131.npz $R/prof512_s4242.npz --designs $D3 > $O/att1024.txt

python -u $S/analyse.py $R/prof512_s3131.npz $R/attack_stats.npz $O/an512.json > $O/an512.txt
python -u $S/analyse_corr.py $R/prof512_s3131.npz $R/attack_stats.npz $O/corr512.json --nsub 16384 > $O/corr512.txt
python -u $S/analyse_corr.py $R/prof512_s3131.npz $R/attack_stats.npz $O/corr512_ideal.json --nsub 16384 --ideal > $O/corr512_ideal.txt
python -u $S/analyse_corr.py $R/prof512_s3131.npz $R/attack_stats.npz $O/corr256.json --prof-groups 0 1 \
    --nsub 16384 --designs $D3 > $O/corr256.txt
python -u $S/ambig.py $R/prof512_s3131.npz $R/attack_stats.npz > $O/ambig.txt
python -u $S/keydiff.py $R/keydiff.npz --keys 4 --nonces 1024 > $O/keydiff.txt

python $S/summary.py $O $R > $O/summary.txt
python $S/table.py $O > $O/column_snr_table.txt
python $S/dump.py $O > $O/split_and_snr_rows.txt
python $S/kdtable.py $O $R > $O/keydiff_table.txt
python $S/srcurves.py $O > $O/profile_size_curves.txt
```

`run_attack.py --prof file:g,g` uses only those key groups (128 keys each) of a
profile; several files are added together. Seeds: trace seed 2026 (in the trace
files), profile seeds 3131 (the attack's default) and 4242, key-sensitivity nonce
seed 555 (`keydiff.py` default). The analysis scripts ran with `-W ignore` to hide
NumPy's empty-slice warnings.

Definitions (pW², averages over triples and the 20 attack keys; halves of the
profile or of the attack traces give unbiased products):

- V: variance of a key's traces. B: variance of the triple's class means at the
  true key. R = V − B: the attack's noise for that triple.
- K: key-dependent variance of the templates (over hypotheses and classes); P̄:
  nonce-only part (mean over hypotheses); δ: class structure at the true key that
  the template does not predict. B ≈ K(true key) + P̄ + δ for every design.
- Column SNR: for each key, column and wrong key class, (gap of the attack's
  column score)² / (4 Var_n[ε u]), where u is the sum over the column's 15
  triples of the template-row differences and ε the trace's deviation within the
  key. 10th percentile over the 1280 key-columns. Predicted success at n traces:
  mean over key-columns of Π Φ(√n · gap / s).
- Kept fraction (`ambig.txt`): Σ over the column's triples of the distance from
  the true hypothesis to the best hypothesis of the wrong class, divided by the
  same sum with the partner columns' key bits held at the truth.

The full write-up, with all tables and caveats, is the coordinating session's
`docs/agents/report_var_vs_whole.md` (not in the repository).
