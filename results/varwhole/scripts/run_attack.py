"""Run eval/mc_attack.attack_key with templates built from chosen key groups of
one or more profile_groups.py outputs. Noise 0.

  python -u run_attack.py out.json --prof p1.npz[:g,g,...] [p2.npz[:...]] --designs name ...
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path.cwd() / "eval"))
from mc_attack import NT, attack_key, column_classes, triple_classes   # noqa
from cpa import traces_for                                              # noqa

FILES = ["results/raw/traces_whole_300ps.npz", "results/raw/traces_multicycle_c2_300ps.npz",
         "results/raw/traces_n32k_300ps.npz"]
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--prof", nargs="+", required=True)
ap.add_argument("--designs", nargs="+", required=True)
args = ap.parse_args()
t0 = time.time()
sums = None; counts = None; pnames = None
for spec in args.prof:
    f, _, gs = spec.rpartition(":")
    if not gs.replace(",", "").isdigit():
        f, gs = spec, ""
    P = np.load(f)
    names = [str(x) for x in P["names"]]
    g = list(range(P["sums"].shape[0])) if not gs else [int(x) for x in gs.split(",")]
    idx = [names.index(d) for d in args.designs]
    s = P["sums"][g][:, idx].sum(axis=0); c = P["counts"][g].sum(axis=0)
    sums = s if sums is None else sums + s
    counts = c if counts is None else counts + c
M = (sums / np.maximum(counts, 1)[None, :]).reshape(len(args.designs), NT, 64, 64)
counts = counts.reshape(NT, 64, 64)
pred = M - M.mean(axis=3, keepdims=True)
missing = (counts == 0).any(axis=2)
print(f"profile {args.prof}: entries median {np.median(counts):.0f}, incomplete rows {int(missing.sum())}", flush=True)
grid = np.unique(np.geomspace(10, 400000, 40).astype(int))
res = {}
for a, name in enumerate(args.designs):
    for f in FILES:
        d = np.load(f)
        nm = [str(x) for x in d["names"]]
        if name in nm:
            break
    ai = nm.index(name); tr = d["traces"][ai]; n0, n1 = d["nonce0"], d["nonce1"]
    true_kc = column_classes(d["key0"], d["key1"]); true_h = triple_classes(true_kc)
    E = tr.shape[0]
    ok_col = np.zeros((E, len(grid), 64), bool); ok_tri = np.zeros((E, len(grid), NT), bool)
    for e in range(E):
        bh, bk = attack_key(tr[e], n0[e], n1[e], pred[a], grid, missing)
        ok_tri[e] = bh == true_h[e][None, :]; ok_col[e] = bk == true_kc[e][None, :]
    col_sr = ok_col.mean(axis=(0, 2))
    r = {"N50": traces_for(col_sr, grid, 0.5), "N80": traces_for(col_sr, grid, 0.8),
         "N90": traces_for(col_sr, grid, 0.9), "col_sr_400k": float(col_sr[-1]),
         "tri_sr_400k": float(ok_tri.mean(axis=(0, 2))[-1]), "col_sr": col_sr.tolist()}
    res[name] = r
    print(f"{name:33s} N50 {r['N50']} N80 {r['N80']} N90 {r['N90']} colSR {r['col_sr_400k']:.3f} "
          f"triSR {r['tri_sr_400k']:.3f} ({time.time() - t0:.0f} s)", flush=True)
Path(args.out).write_text(json.dumps({"settings": vars(args), "grid": grid.tolist(), "results": res}, indent=1))
