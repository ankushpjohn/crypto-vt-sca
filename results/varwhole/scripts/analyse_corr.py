"""Column-level signal-to-noise of the three-column attack, with the noise
correlation between the 15 triples of a column taken into account.

For key e, column j and wrong key class kc, the attack compares
  score(kc) = sum over the 15 triples tau of j of  max_{h in kc} -d_tau(h).
At n traces the gap  score(kc*) - score(kc)  has
  mean  g = sum_tau [ min_{h in kc} X_tau(h) - min_{h in kc*} X_tau(h) ]
        (X_tau(h) = |obs_inf - P_h|^2_w, estimated without bias from two halves
         of the 400k attack traces; P = the attacker's templates)
  var   s^2 / n,  s^2 = 4 Var_n[ eps_n * u(n) ],  u(n) = sum_tau Delta_tau(c_tau(n)),
        Delta_tau = P_{h_true_best} - P_{h_kc_best} (row over the 64 classes),
        eps_n = t_n - mean_e(t)  (the trace's deviation within key e).
s^2 is measured on the key's own first `nsub` attack traces. Variants:
  'indep': s^2 = 4 V sum_tau E[Delta_tau^2]  (triples independent, as in analyse.py)
  'homo' : s^2 = 4 V E[u^2]                  (correlated, eps homoscedastic)
  'emp'  : s^2 = 4 Var[eps u]                (empirical)
Column success at n: prod over kc != kc* of Phi(sqrt(n) g / s).

Per-trace column SNR  snr(e, j) = min over kc of g^2 / s^2.
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np
from math import erf

sys.path.insert(0, str(Path.cwd() / "eval"))
from mc_attack import NT, TRIPLES, _POS_KC, column_classes, triple_classes   # noqa
from cpa import traces_for                                                    # noqa

FILES = ["results/raw/traces_whole_300ps.npz", "results/raw/traces_multicycle_c2_300ps.npz",
         "results/raw/traces_n32k_300ps.npz"]
ap = argparse.ArgumentParser()
ap.add_argument("prof"); ap.add_argument("stats"); ap.add_argument("out")
ap.add_argument("--prof-groups", type=int, nargs="+", default=None)
ap.add_argument("--nsub", type=int, default=16384)
ap.add_argument("--designs", nargs="*", default=None)
ap.add_argument("--ideal", action="store_true", help="X from split-half templates (no template error, no mismatch)")
args = ap.parse_args()
t0 = time.time()
P = np.load(args.prof); ST = np.load(args.stats)
pnames = [str(x) for x in P["names"]]; snames = [str(x) for x in ST["names"]]
G = P["sums"].shape[0]
grp = list(range(G)) if args.prof_groups is None else args.prof_groups
h1g, h2g = grp[:len(grp) // 2], grp[len(grp) // 2:]


def tmpl(gs, a):
    s = P["sums"][gs, a].sum(axis=0); c = P["counts"][gs].sum(axis=0)
    M = (s / np.maximum(c, 1)).reshape(NT, 64, 64)
    return M - M.mean(axis=2, keepdims=True), (c.reshape(NT, 64, 64) == 0).any(axis=2)


grid = np.unique(np.geomspace(10, 400000, 40).astype(int))
erfv = np.vectorize(erf)
Phi = lambda z: 0.5 * (1 + erfv(z / np.sqrt(2)))
INC = [np.zeros((NT, 64)) for _ in range(3)]
for p in range(3):
    INC[p][np.arange(NT), TRIPLES[:, p]] = 1.0
sm, cnt, V = ST["sm"], ST["cnt"], ST["V"]
true_h, true_kc = ST["true_h"], ST["true_kc"]
E = V.shape[1]
designs = args.designs or pnames
data = {}
for f in FILES:
    d = np.load(f)
    for ai, nm in enumerate(d["names"]):
        nm = str(nm)
        if nm in designs and nm not in data:
            data[nm] = (d["traces"][ai][:, :args.nsub].copy())
    n0s, n1s = d["nonce0"][:, :args.nsub].copy(), d["nonce1"][:, :args.nsub].copy()
Csub = [triple_classes(column_classes(n0s[e], n1s[e])) for e in range(E)]     # (nsub, NT) per key
res = {}
print(f"profile groups {grp}; nsub {args.nsub}; ideal {args.ideal}")
print(f"{'design':33s} {'V':>9s} {'snr_ind':>9s} {'snr_homo':>9s} {'snr_emp':>9s} {'corr_x':>7s} "
      f"{'N90 ind':>8s} {'homo':>7s} {'emp':>7s} {'N50 emp':>8s} {'N80 emp':>8s}", flush=True)
for name in designs:
    a = pnames.index(name); s = snames.index(name)
    Pf, missf = tmpl(grp, a)
    if args.ideal:
        P1, m1 = tmpl(h1g, a); P2, m2 = tmpl(h2g, a)
    sr = {k: np.zeros(len(grid)) for k in ("indep", "homo", "emp")}
    snr = {k: [] for k in ("indep", "homo", "emp")}
    for e in range(E):
        c = cnt[e]; w = c.sum(axis=0); w = w / w.sum(axis=1, keepdims=True)
        o = sm[s, e] / np.maximum(c, 1)
        o = o - (o * w[None]).sum(axis=2, keepdims=True)
        hs = true_h[e]
        if args.ideal:
            D1 = P1[np.arange(NT), hs][:, None, :] - P1; D2 = P2[np.arange(NT), hs][:, None, :] - P2
            X = np.einsum("tc,thc->th", w, D1 * D2)
            X = np.where(missf | m1 | m2, np.inf, X); X[np.arange(NT), hs] = 0.0
        else:
            X = -np.einsum("tc,thc->th", w, Pf * (o[0] + o[1])[:, None, :]) + np.einsum("tc,thc->th", w, Pf ** 2)
            X = np.where(missf, np.inf, X)
        kc = true_kc[e]
        Ve = V[s, e]
        t = data[name][e]; eps = t - t.mean()
        Ce = Csub[e]
        gap = np.zeros((64, 4)); U = np.zeros((args.nsub, 64, 4)); dsum = np.zeros((64, 4))
        for p in range(3):
            pk = [np.array(_POS_KC[p][k]) for k in range(4)]
            arg = np.stack([pk[k][X[:, pk[k]].argmin(axis=1)] for k in range(4)], axis=1)          # (NT,4)
            best = np.take_along_axis(X, arg, axis=1)
            colj = TRIPLES[:, p]
            kc_t = kc[colj]                                                                      # true kc of col at pos p
            arg_true = arg[np.arange(NT), kc_t]
            best_true = best[np.arange(NT), kc_t]
            np.add.at(gap, colj, best - best_true[:, None])
            Dl = Pf[np.arange(NT)[:, None], arg_true[:, None], :] - Pf[np.arange(NT)[:, None], arg, :]   # (NT,4,64)
            dsum_p = np.einsum("tc,tkc->tk", w, Dl ** 2)
            np.add.at(dsum, colj, dsum_p)
            vals = Dl[np.arange(NT)[None, :, None], np.arange(4)[None, None, :], Ce[:, :, None]]       # (nsub,NT,4)
            U += np.einsum("ntk,tj->njk", vals, INC[p], optimize=True)
        Eu2 = (U ** 2).mean(axis=0)
        s2 = {"indep": 4 * Ve * dsum, "homo": 4 * Ve * Eu2,
              "emp": 4 * (eps[:, None, None] * U).var(axis=0)}
        for k in s2:
            s_ = np.sqrt(np.maximum(s2[k], 1e-30))
            z = gap[None] * np.sqrt(grid)[:, None, None] / s_[None]
            pr = Phi(z); pr[:, np.arange(64), kc] = 1.0
            sr[k] += pr.prod(axis=2).mean(axis=1) / E
            q = gap ** 2 / np.maximum(s2[k], 1e-30) * np.sign(gap); q[np.arange(64), kc] = np.inf
            snr[k].append(q.min(axis=1))
    r = {"V": float(V[s].mean())}
    for k in sr:
        r[f"N50_{k}"] = traces_for(sr[k], grid, 0.5); r[f"N80_{k}"] = traces_for(sr[k], grid, 0.8)
        r[f"N90_{k}"] = traces_for(sr[k], grid, 0.9)
        allq = np.concatenate(snr[k])
        r[f"snr_med_{k}"] = float(np.median(allq)); r[f"snr_p10_{k}"] = float(np.percentile(allq, 10))
        r[f"sr400k_{k}"] = float(sr[k][-1])
    r["corr_factor"] = r["snr_med_indep"] / r["snr_med_homo"]
    res[name] = r
    print(f"{name:33s} {r['V']:9.3g} {r['snr_p10_indep']:9.3g} {r['snr_p10_homo']:9.3g} {r['snr_p10_emp']:9.3g} "
          f"{r['corr_factor']:7.2f} {str(r['N90_indep']):>8s} {str(r['N90_homo']):>7s} {str(r['N90_emp']):>7s} "
          f"{str(r['N50_emp']):>8s} {str(r['N80_emp']):>8s} ({time.time() - t0:.0f} s)", flush=True)
Path(args.out).write_text(json.dumps({"settings": vars(args), "grid": grid.tolist(), "results": res}, indent=1))
print("wrote", args.out)
