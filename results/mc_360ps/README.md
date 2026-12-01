# Three-column attack at 360 ps: baseline, `var` designs and LiCSPA

Attacks at 360 ps on the timing-driven baseline (`results/vt/leakage_360ps.json`),
the two `var` designs (`results/vt/security_var_360ps.json`,
`results/vt/security_var_360ps_lw1e-6.json`) and the attacked LiCSPA
configuration (`results/licspa/licspa_360ps_24b_random_cfg2.json`, netlist
`results/licspa/netlists/licspa_360ps_24b_random_cfg2.v`). The two LiCSPA runs
need their own trace file because the netlist differs; the baseline is in both
files and gives identical results in each.

| File | What |
|---|---|
| `traces_base_360ps.txt` | Trace generation, baseline alone: 20 keys × 400 000 traces, seed 2026, cycle 2 (14 min) |
| `traces_licspa_360ps.txt` | The same for LiCSPA, `ctl` random per execution (16 min) |
| `traces_vt_360ps.txt` | The same for the baseline and both `var` designs (16 min) |
| `cpa_{base,licspa,vt}_360ps.json`, `.txt` | One-column template attack (`eval/cpa.py`, model `distance`), noise 0 and 2000 pW (15–20 min each) |
| `mc_{base,licspa,vt}_360ps.json`, `.txt` | Three-column attack (`eval/mc_attack.py`), noise 0 and 2000 pW, profile 512 keys × 32 768 nonces (35, 40 and 77 min) |

Everything ran with Windows Python 3.12 and NumPy 2.4 (OpenBLAS). The `.txt`
files are the console output. The runs were done outside the repository; the file
paths inside these files have been changed to the repository paths used in the
commands below, and nothing else.

Commands:

```
python -u eval/traces.py --assign results/vt/leakage_360ps.json --experiments 20 \
    --traces 400000 --seed 2026 --out results/raw/traces_base_360ps.npz \
    > results/mc_360ps/traces_base_360ps.txt
python -u eval/traces.py --netlist results/licspa/netlists/licspa_360ps_24b_random_cfg2.v \
    --assign results/licspa/licspa_360ps_24b_random_cfg2.json --experiments 20 \
    --traces 400000 --seed 2026 --out results/raw/traces_licspa_360ps.npz \
    > results/mc_360ps/traces_licspa_360ps.txt
python -u eval/traces.py --assign results/vt/leakage_360ps.json \
    results/vt/security_var_360ps.json results/vt/security_var_360ps_lw1e-6.json \
    --experiments 20 --traces 400000 --seed 2026 --out results/raw/traces_vt_360ps.npz \
    > results/mc_360ps/traces_vt_360ps.txt
python -u eval/cpa.py results/raw/traces_base_360ps.npz --model distance --noise 0 2000 \
    --json results/mc_360ps/cpa_base_360ps.json > results/mc_360ps/cpa_base_360ps.txt
python -u eval/mc_attack.py results/raw/traces_base_360ps.npz --noise 0 2000 \
    --json results/mc_360ps/mc_base_360ps.json > results/mc_360ps/mc_base_360ps.txt
```

and the same two attacks on `traces_licspa_360ps.npz` and `traces_vt_360ps.npz`.

`traces.py` randomises the netlist's `ctl` port by default, and `mc_attack.py`
and `cpa.py` take the netlist and the random ports from the trace file, so the
LiCSPA profiles are learnt with random `ctl`, as by an attacker who does not
know it.

Reproduction. The trace seed and sizes are those of `results/cpa_360ps.json`,
`results/cpa_360ps_lw.json` and `results/cpa_360ps_licspa.json`. The LiCSPA
netlist has the SHA-256 recorded in its assignment file (`808200df…`), the same
as the `build/licspa/` netlist the original traces were made from. At noise 0
the one-column runs reproduce the committed rows of all four designs exactly:
every success curve, interval and per-column SNR is identical. The three-column
baseline rows of `mc_vt_360ps` and `mc_base_360ps` are identical at both noise
levels. The trace files (about 175 MB each, 270 MB for three designs) are not in
the repository.
