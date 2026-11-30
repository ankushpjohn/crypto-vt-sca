# Training-set size check (handoff 11.12)

`security_var_300ps_n32k.json`: the 300 ps security design (`var`, w = 0)
optimised on 8 keys × 32 768 nonces instead of the default 4096. WSL, about
45 min:

    python3 eval/run_security_assign.py --period 300 --nonces 32768 --out results/nonces/security_var_300ps_n32k.json

`common_heldout_300ps.json`: baseline, reported security design and the
32 768-nonce design scored on the same held-out data (seed 11, 8 keys ×
65 536 nonces), which neither design was trained on. Windows Python, about
2 min:

    python eval/scoring.py results/vt/leakage_300ps.json results/vt/security_var_300ps.json results/nonces/security_var_300ps_n32k.json --seed 11 --nonces 65536 --json results/nonces/common_heldout_300ps.json

## Attacks on the 32 768-nonce design

Traces and attacks at cycle 2 for the baseline, the reported `var` design
(4096 training nonces) and the 32 768-nonce design. The settings are the
same as `results/mc/` (20 keys × 400 000 traces, seed 2026), so the baseline
rows match `results/mc/mc_300ps.txt` and `results/multicycle/cpa_c2_300ps.txt`
exactly. They were run with Windows Python 3.12 and NumPy 2.4 (OpenBLAS),
outside the repository. The file paths inside these outputs have been
changed to the repository paths used in the commands below, and nothing
else.

| File | What |
|---|---|
| `traces_n32k_300ps.txt` | Trace generation (about 16 min): leakage power and spread within a key per design |
| `cpa_n32k_300ps.json`, `.txt` | One-column template attack (`eval/cpa.py`, model `distance`), noise 0 and 2000 pW (18 min) |
| `mc_n32k_300ps.json`, `.txt` | Three-column attack (`eval/mc_attack.py`), noise 0 and 2000 pW, profile 512 keys × 32 768 nonces (53 min) |

Traces for 50 / 80 / 90 % per-column success, no noise:

| Design | One-column | Three-column |
|---|---|---|
| Baseline | 198 / 2291 / 6792 | 198 / 1013 / 3006 |
| `var`, 4096 nonces | 3944 / 59 710 / >400k | 448 / 2291 / 5176 |
| `var`, 32 768 nonces | 8913 / >400k / >400k | 341 / 1330 / 2291 |

Training on more nonces makes the design harder for the one-column attack
(45× at 50 %, against 20×), but easier for the three-column attack than the
baseline at 90 % (2291 against 3006 traces).

    python -u eval/traces.py --assign results/vt/leakage_300ps.json results/vt/security_var_300ps.json \
        results/nonces/security_var_300ps_n32k.json --experiments 20 --traces 400000 --seed 2026 \
        --out results/raw/traces_n32k_300ps.npz > results/nonces/traces_n32k_300ps.txt
    python -u eval/cpa.py results/raw/traces_n32k_300ps.npz --model distance --noise 0 2000 \
        --json results/nonces/cpa_n32k_300ps.json > results/nonces/cpa_n32k_300ps.txt
    python -u eval/mc_attack.py results/raw/traces_n32k_300ps.npz --noise 0 2000 \
        --json results/nonces/mc_n32k_300ps.json > results/nonces/mc_n32k_300ps.txt
