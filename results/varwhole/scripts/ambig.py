"""How much column evidence the max over a column's 16 consistent hypotheses
throws away (partner key bits free in every triple, chosen per triple).

Template distances, cross-half (unbiased): d(h*, h) = sum_c w (P1[h*]-P1[h])(P2[h*]-P2[h]).
For attack key e, column j, wrong class kc, triple tau containing j at position p:
  d_single = d(h*, h* with only column j's key bits set to kc)   (partners at the truth)
  d_free   = min over the 16 h in kc of d(h*, h)                 (what the attack's max uses)
Column level: sums over the 15 triples. Reported: per design, median and 10th
percentile over (key, column, wrong kc) of  sum d_free / sum d_single,  the
share of (triple, kc) whose best h changes a partner's key bits, and the
10th percentiles of the column sums themselves (pW^2).
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path.cwd() / "eval"))
from mc_attack import NT, TRIPLES, _POS_KC   # noqa

P = np.load(sys.argv[1]); ST = np.load(sys.argv[2])   # profile, attack_stats
names = [str(x) for x in P["names"]]
true_h, true_kc, cnt = ST["true_h"], ST["true_kc"], ST["cnt"]


def tmpl(gs, a):
    s = P["sums"][gs, a].sum(axis=0); c = P["counts"][gs].sum(axis=0)
    M = (s / np.maximum(c, 1)).reshape(NT, 64, 64)
    return M - M.mean(axis=2, keepdims=True), (c.reshape(NT, 64, 64) == 0).any(axis=2)


print(f"{'design':33s} {'ratio med':>9s} {'ratio p10':>9s} {'partner%':>8s} {'single p10':>10s} {'free p10':>9s}")
for a, n in enumerate(names):
    P1, m1 = tmpl([0, 1], a); P2, m2 = tmpl([2, 3], a)
    bad = m1 | m2
    ratios, part, ssum, fsum = [], [], [], []
    for e in range(true_h.shape[0]):
        w = cnt[e].sum(axis=0); w = w / w.sum(axis=1, keepdims=True)
        hs = true_h[e]
        D = np.einsum("tc,thc->th", w, (P1[np.arange(NT), hs][:, None] - P1) * (P2[np.arange(NT), hs][:, None] - P2))
        D = np.where(bad, np.inf, D)
        single = np.zeros((64, 4)); free = np.zeros((64, 4))
        for p in range(3):
            sh = 2 * (2 - p)
            for k in range(4):
                hk = (hs & ~(3 << sh)) | (k << sh)                     # only column at p changed
                ds = D[np.arange(NT), hk]
                idx = np.array(_POS_KC[p][k])
                arg = idx[D[:, idx].argmin(axis=1)]
                df = D[np.arange(NT), arg]
                np.add.at(single[:, k], TRIPLES[:, p], np.where(np.isfinite(ds), ds, 0))
                np.add.at(free[:, k], TRIPLES[:, p], np.where(np.isfinite(df), df, 0))
                wrong = k != true_kc[e][TRIPLES[:, p]]
                part.append(((arg != hk) & wrong).sum() / max(wrong.sum(), 1))
        kc = true_kc[e]
        msk = np.ones((64, 4), bool); msk[np.arange(64), kc] = False
        ratios.append((free[msk] / np.maximum(single[msk], 1e-9)))
        ssum.append(single[msk]); fsum.append(free[msk])
    r = np.concatenate(ratios); s_ = np.concatenate(ssum); f_ = np.concatenate(fsum)
    print(f"{n:33s} {np.median(r):9.3f} {np.percentile(r, 10):9.3f} {100 * np.mean(part):8.1f} "
          f"{np.percentile(s_, 10):10.0f} {np.percentile(f_, 10):9.0f}", flush=True)
