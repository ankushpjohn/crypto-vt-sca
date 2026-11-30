"""Model-free key sensitivity of the whole trace, per column.

For a key k, column j and another key class kc' of that column (key k' = k with
column j's two key bits set to kc'):
    D(n) = S(k', n) - S(k, n)      (total static power, same nonce)
    Q(j, kc') = Var_n D(n)         (nonce-dependent part of the difference;
                                    the mean of D is key-only leakage, which a
                                    fixed-key attacker cannot use)
Any attacker telling k from k' from traces works on D; Q / V (V = within-key
variance of S) is its per-trace signal-to-noise ratio when everything but
column j is unknown noise.

Run from the project root:  python -u keydiff.py out.npz --keys 4 --nonces 1024
"""
import argparse, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path.cwd() / "eval"))
from netlist_eval import random_words                       # noqa
from traces import load_assignments, make_core              # noqa
from mc_attack import column_classes                        # noqa

SPECS = ["results/vt/leakage_300ps.json", "results/vt/security_var_300ps.json",
         "results/vt/security_var_300ps_lw1e-6.json", "results/nonces/security_var_300ps_n32k.json",
         "results/vt/security_whole_300ps.json", "results/vt/security_whole_300ps_lw1e-6.json",
         "results/vt/security_whole_c23_300ps.json", "results/vt/security_whole_c23_300ps_lw1e-6.json"]
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--keys", type=int, default=4); ap.add_argument("--nonces", type=int, default=1024)
ap.add_argument("--seed", type=int, default=555)
args = ap.parse_args()
t0 = time.time()
core = make_core("build/ascon_core.v", [])
names, fidxs = load_assignments(core, SPECS)
A = len(fidxs)
d = np.load("results/raw/traces_whole_300ps.npz")
K0, K1 = d["key0"][:args.keys], d["key1"][:args.keys]          # the first attack keys
rng = np.random.default_rng(args.seed)
B = args.nonces
cols = np.arange(len(core.instances))
Q = np.zeros((A, args.keys, 64, 4)); OFF = np.zeros((A, args.keys, 64, 4)); VB = np.zeros((A, args.keys))
one = np.uint64(1)
for k in range(args.keys):
    kc = column_classes(K0[k:k + 1], K1[k:k + 1])[0]
    n0, n1 = random_words(rng, B), random_words(rng, B)
    # variant 0 = the key itself; then (j, kc') for kc' != kc_j
    var = [(None, None)] + [(j, c) for j in range(64) for c in range(4) if c != kc[j]]
    k0v = np.empty(len(var), np.uint64); k1v = np.empty(len(var), np.uint64)
    for i, (j, c) in enumerate(var):
        a0, a1 = K0[k], K1[k]
        if j is not None:
            bj = np.uint64(j)
            a0 = (a0 & ~(one << bj)) | (np.uint64(c >> 1) << bj)
            a1 = (a1 & ~(one << bj)) | (np.uint64(c & 1) << bj)
        k0v[i], k1v[i] = a0, a1
    ek0 = np.repeat(k0v, B); ek1 = np.repeat(k1v, B)
    en0 = np.tile(n0, len(var)); en1 = np.tile(n1, len(var))
    L = np.zeros((A, len(ek0)))
    for lo in range(0, len(ek0), 8192):
        hi = min(len(ek0), lo + 8192)
        run = core.run(ek0[lo:hi], ek1[lo:hi], en0[lo:hi], en1[lo:hi], clk_level=0, inputs="hold",
                       point="primary", seed=lo)
        for a, f in enumerate(fidxs):
            L[a, lo:hi] = core.lut[f, cols, run.states].sum(axis=1)
    L = L.reshape(A, len(var), B)
    Dd = L[:, 1:] - L[:, :1]
    VB[:, k] = L[:, 0].var(axis=1, ddof=1)
    for i, (j, c) in enumerate(var[1:]):
        Q[:, k, j, c] = Dd[:, i].var(axis=1, ddof=1)
        OFF[:, k, j, c] = Dd[:, i].mean(axis=1)
    for j in range(64):
        Q[:, k, j, kc[j]] = np.nan; OFF[:, k, j, kc[j]] = np.nan
    print(f"key {k + 1}/{args.keys} ({time.time() - t0:.0f} s)", flush=True)
np.savez(args.out, names=np.array(names), Q=Q, OFF=OFF, VB=VB)
print("wrote", args.out, f"({time.time() - t0:.0f} s)")
