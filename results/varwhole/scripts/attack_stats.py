"""Per-key, per-triple class sums of the attack traces (two halves of 200k
traces each), for every design in the three cycle-2 trace files.
Also checks that the files share keys and nonces.
Run from the project root."""
import sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path.cwd() / "eval"))
from mc_attack import NT, column_classes, triple_classes   # noqa

FILES = ["results/raw/traces_whole_300ps.npz", "results/raw/traces_multicycle_c2_300ps.npz",
         "results/raw/traces_n32k_300ps.npz"]
out = sys.argv[1]
t0 = time.time()
ds = [dict(np.load(f)) for f in FILES]          # load every array once
ref = ds[0]
for d in ds[1:]:
    for k in ("key0", "key1", "nonce0", "nonce1"):
        assert np.array_equal(d[k], ref[k]), k
print("keys and nonces identical in all files", flush=True)
names, src = [], []
for i, d in enumerate(ds):
    for a, n in enumerate(d["names"]):
        if str(n) not in names:
            names.append(str(n)); src.append((i, a))
        elif str(n) == "leakage_300ps":
            pass
A, E, N = len(names), 20, 400000
H = N // 2
sm = np.zeros((A, E, 2, NT * 64)); cnt = np.zeros((E, 2, NT * 64))
V = np.zeros((A, E)); MU = np.zeros((A, E))
base_check = []
base = (np.arange(NT) * 64)[None, :]
for e in range(E):
    T = np.stack([ds[i]["traces"][a, e] for i, a in src])          # (A, N)
    # baseline identical across files?
    base_check.append(max(np.abs(ds[i]["traces"][0, e] - ds[0]["traces"][0, e]).max() for i in range(3)))
    V[:, e] = T.var(axis=1); MU[:, e] = T.mean(axis=1)
    for half in range(2):
        for lo in range(half * H, (half + 1) * H, 20000):
            hi = lo + 20000
            c = triple_classes(column_classes(ref["nonce0"][e, lo:hi], ref["nonce1"][e, lo:hi]))
            idx = (base + c).ravel()
            cnt[e, half] += np.bincount(idx, minlength=NT * 64)
            for a in range(A):
                sm[a, e, half] += np.bincount(idx, weights=np.repeat(T[a, lo:hi], NT), minlength=NT * 64)
    print(f"key {e + 1}/{E} ({time.time() - t0:.0f} s)", flush=True)
print("max baseline difference across files:", max(base_check))
true_kc = column_classes(ref["key0"], ref["key1"]); true_h = triple_classes(true_kc)
np.savez(out, names=np.array(names), sm=sm.reshape(A, E, 2, NT, 64), cnt=cnt.reshape(E, 2, NT, 64),
         V=V, MU=MU, true_h=true_h, true_kc=true_kc)
print("wrote", out, f"({time.time() - t0:.0f} s)")
