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
