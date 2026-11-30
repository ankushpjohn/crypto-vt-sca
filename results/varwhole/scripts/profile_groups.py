"""Profile of eval/mc_attack.learn_templates, for many designs at once, with the
sums kept separately for groups of consecutive profiling keys.

Same RNG use as learn_templates (seed, key/nonce draws, chunking, run seeds),
so adding all groups' sums and dividing by all counts gives exactly the
attack's templates M. Groups let us make split-half (unbiased) estimates and
smaller profiles.

Run from the project root:
  python -u <this> --keys 512 --groups 4 --seed 3131 --out <file.npz>
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "eval"))
from netlist_eval import random_words                                       # noqa
from traces import load_assignments, make_core                              # noqa
from mc_attack import NT, column_classes, triple_classes                     # noqa

SPECS = [
    "results/vt/leakage_300ps.json",
    "results/vt/security_var_300ps.json",
    "results/vt/security_var_300ps_lw1e-6.json",
    "results/nonces/security_var_300ps_n32k.json",
    "results/vt/security_whole_300ps.json",
    "results/vt/security_whole_300ps_lw1e-6.json",
    "results/vt/security_whole_c23_300ps.json",
    "results/vt/security_whole_c23_300ps_lw1e-6.json",
]

ap = argparse.ArgumentParser()
ap.add_argument("--keys", type=int, default=512)
ap.add_argument("--nonces", type=int, default=32768)
ap.add_argument("--groups", type=int, default=4)
ap.add_argument("--seed", type=int, default=3131)
ap.add_argument("--designs", type=int, nargs="*", default=None, help="indices into SPECS")
ap.add_argument("--out", required=True)
args = ap.parse_args()
specs = SPECS if args.designs is None else [SPECS[i] for i in args.designs]

core = make_core("build/ascon_core.v", [])
names, fidxs = load_assignments(core, specs)
A, G, keys, nonces, seed, chunk = len(fidxs), args.groups, args.keys, args.nonces, args.seed, 8192
per = keys // G
rng = np.random.default_rng(seed)
k0s, k1s = random_words(rng, keys), random_words(rng, keys)
sums = np.zeros((G, A, NT * 4096))
counts = np.zeros((G, NT * 4096))
cols = np.arange(len(core.instances))
base = (np.arange(NT) * 4096)[None, :]
t0 = time.time()
print(f"{A} designs: {names}; {keys} keys x {nonces} nonces, seed {seed}, {G} groups", flush=True)
for k in range(keys):
    g = k // per
    n0, n1 = random_words(rng, nonces), random_words(rng, nonces)
    L = np.zeros((A, nonces))
    for lo in range(0, nonces, chunk):
        hi = min(nonces, lo + chunk)
        m = hi - lo
        run = core.run(np.full(m, k0s[k]), np.full(m, k1s[k]), n0[lo:hi], n1[lo:hi],
                       clk_level=0, inputs="hold", point="primary",
                       seed=seed * 1000003 + k * 1009 + lo)
        st = run.states
        for a, fidx in enumerate(fidxs):
            L[a, lo:hi] = core.lut[fidx, cols, st].sum(axis=1)
    L -= L.mean(axis=1, keepdims=True)
    h = triple_classes(column_classes(np.full(1, k0s[k]), np.full(1, k1s[k])))[0]
    for lo in range(0, nonces, chunk):
        hi = min(nonces, lo + chunk)
        c = triple_classes(column_classes(n0[lo:hi], n1[lo:hi]))
        idx = (base + h[None, :] * 64 + c).ravel()
        counts[g] += np.bincount(idx, minlength=NT * 4096)
        for a in range(A):
            sums[g, a] += np.bincount(idx, weights=np.repeat(L[a, lo:hi], NT), minlength=NT * 4096)
    if (k + 1) % 16 == 0 or k + 1 == keys or k < 2:
        print(f"  key {k + 1}/{keys} ({time.time() - t0:.0f} s)", flush=True)
np.savez(args.out, sums=sums, counts=counts, names=np.array(names), k0=k0s, k1=k1s,
         settings=json.dumps(vars(args)))
print(f"wrote {args.out} ({time.time() - t0:.0f} s)", flush=True)
