"""Signal / noise decomposition for the three-column attack, and an analytic
prediction of its column-success curve.

Inputs: profile_groups.py output (template sums in key groups) and
attack_stats.py output (class sums of the attack traces, two halves).

Usage (from the project root):
  python -u analyse.py prof.npz attack_stats.npz out.json [--prof-groups 0 1 2 3]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from math import erf

sys.path.insert(0, str(Path.cwd() / "eval"))
from mc_attack import NT, TRIPLES, _POS_KC   # noqa
from cpa import traces_for                   # noqa

OBS_N90 = {  # three-column attack, noise 0, N@0.9 (results/mc, multicycle mc_c2, n32k mc)
    "leakage_300ps": 3006, "security_var_300ps": 5176, "security_var_300ps_lw1e-6": 6792,
    "security_var_300ps_n32k": 2291, "security_whole_300ps": 5176, "security_whole_300ps_lw1e-6": 5176,
    "security_whole_c23_300ps": 3944, "security_whole_c23_300ps_lw1e-6": 3944}
OBS_N50 = {"leakage_300ps": 198, "security_var_300ps": 448, "security_var_300ps_lw1e-6": 448,
           "security_var_300ps_n32k": 341, "security_whole_300ps": 198, "security_whole_300ps_lw1e-6": 198,
           "security_whole_c23_300ps": 198, "security_whole_c23_300ps_lw1e-6": 198}
OBS_N80 = {"leakage_300ps": 1013, "security_var_300ps": 2291, "security_var_300ps_lw1e-6": 2291,
           "security_var_300ps_n32k": 1330, "security_whole_300ps": 1745, "security_whole_300ps_lw1e-6": 2291,
           "security_whole_c23_300ps": 1745, "security_whole_c23_300ps_lw1e-6": 1745}

ap = argparse.ArgumentParser()
ap.add_argument("prof"); ap.add_argument("stats"); ap.add_argument("out")
ap.add_argument("--prof-groups", type=int, nargs="+", default=None, help="groups forming the attacker's profile")
ap.add_argument("--noise", type=float, default=0.0, help="added Gaussian noise sd (pW) for the prediction")
args = ap.parse_args()

P = np.load(args.prof); A_ = np.load(args.stats)
pnames = [str(x) for x in P["names"]]; snames = [str(x) for x in A_["names"]]
sums, counts = P["sums"], P["counts"]                    # (G, A, NT*4096), (G, NT*4096)
G = sums.shape[0]
grp = list(range(G)) if args.prof_groups is None else args.prof_groups
h1g, h2g = grp[:len(grp) // 2], grp[len(grp) // 2:]      # split halves of the attacker's profile


def tmpl(gs, a):
    s = sums[gs, a].sum(axis=0); c = counts[gs].sum(axis=0)
    M = (s / np.maximum(c, 1)).reshape(NT, 64, 64)
    miss = (c.reshape(NT, 64, 64) == 0).any(axis=2)
    return M - M.mean(axis=2, keepdims=True), miss        # centred over classes, as in the attack


grid = np.unique(np.geomspace(10, 400000, 40).astype(int))
sm, cnt, V = A_["sm"], A_["cnt"], A_["V"]                # (A,E,2,NT,64), (E,2,NT,64), (A,E)
true_h, true_kc = A_["true_h"], A_["true_kc"]
E = V.shape[1]
Phi = np.vectorize(lambda z: 0.5 * (1 + erf(z / np.sqrt(2))))
res = {}
print(f"profile groups {grp} (halves {h1g} / {h2g}); added noise {args.noise} pW")
hdr = (f"{'design':33s} {'V':>9s} {'R':>9s} {'B':>8s} {'K':>7s} {'Kh*':>7s} {'Pbar':>7s} {'delta':>7s} "
       f"{'SNR_K':>9s} {'d2col':>8s} {'N90obs':>7s} {'pred_eff':>8s} {'pred_id':>8s}")
print(hdr)
for name in pnames:
    a = pnames.index(name); s = snames.index(name)
    Pf, missf = tmpl(grp, a)                              # attacker's templates
    P1, m1 = tmpl(h1g, a); P2, m2 = tmpl(h2g, a)
    ok = ~(m1 | m2)                                       # (NT, 64) rows complete in both halves
    # --- template statistics (cross-half, unbiased) ---
    Pb1 = np.array([P1[t][ok[t]].mean(axis=0) for t in range(NT)])   # (NT, 64c) key-independent part
    Pb2 = np.array([P2[t][ok[t]].mean(axis=0) for t in range(NT)])
    K_t = np.array([((P1[t] - Pb1[t]) * (P2[t] - Pb2[t]))[ok[t]].mean() for t in range(NT)])  # key-dependent var
    Pbar_t = (Pb1 * Pb2).mean(axis=1)                     # nonce-only class variance within the triple
    Kraw_t = np.array([((Pf[t] - Pf[t][~missf[t]].mean(axis=0)) ** 2)[~missf[t]].mean() for t in range(NT)])
    # --- attack-trace statistics, per key ---
    Vtot = V[s] + args.noise ** 2
    rows = {"K_hstar": [], "B": [], "delta": []}
    col_sr_eff = np.zeros(len(grid)); col_sr_id = np.zeros(len(grid))
    for e in range(E):
        c = cnt[e]                                        # (2, NT, 64)
        w = c.sum(axis=0); w = w / w.sum(axis=1, keepdims=True)
        o = sm[s, e] / np.maximum(c, 1)                   # (2, NT, 64) class means per half
        o = o - (o * w[None]).sum(axis=2, keepdims=True)  # weighted centring, as in the attack
        B = (w * o[0] * o[1]).sum(axis=1)                 # (NT,) between-class var, unbiased
        R = Vtot[e] - B                                   # attack noise per triple
        hs = true_h[e]
        T1 = P1[np.arange(NT), hs]; T2 = P2[np.arange(NT), hs]
        delta = (w * (o[0] - T1) * (o[1] - T2)).sum(axis=1)   # class structure not in the template (other key bits)
        Kh = (w * (T1 - Pb1) * (T2 - Pb2)).sum(axis=1)
        rows["K_hstar"].append(Kh.mean()); rows["B"].append(B.mean()); rows["delta"].append(delta.mean())
        # effective distances with the attacker's templates (cross-half obs => unbiased |obs_inf - P_h|^2)
        X = (w * o[0] * o[1]).sum(axis=1)[:, None] \
            - np.einsum("tc,thc->th", w, Pf * (o[0] + o[1])[:, None, :]) + np.einsum("tc,thc->th", w, Pf ** 2)
        X = np.where(missf, np.inf, X)
        Ph = Pf[np.arange(NT), hs]                        # (NT, 64)
        dd = np.einsum("tc,thc->th", w, (Ph[:, None, :] - Pf) ** 2)
        # ideal distances: true templates, no mismatch: gap = |T_h* - T_h|^2 (cross-half)
        D1 = P1[np.arange(NT), hs][:, None, :] - P1; D2 = P2[np.arange(NT), hs][:, None, :] - P2
        Xid = np.where(missf | ~ok, np.inf, np.einsum("tc,thc->th", w, D1 * D2))
        Xid[np.arange(NT), hs] = 0.0
        for X_, out in ((X, col_sr_eff), (Xid, col_sr_id)):
            gap = np.zeros((64, 4)); var = np.zeros((64, 4))
            for p in range(3):
                best = np.stack([X_[:, _POS_KC[p][k]].min(axis=1) for k in range(4)], axis=1)       # (NT,4)
                arg = np.stack([np.array(_POS_KC[p][k])[X_[:, _POS_KC[p][k]].argmin(axis=1)] for k in range(4)], axis=1)
                ddb = np.take_along_axis(dd, arg, axis=1)                                          # (NT,4)
                np.add.at(gap, TRIPLES[:, p], best)
                np.add.at(var, TRIPLES[:, p], 4 * R[:, None] * ddb)
            kc = true_kc[e]
            g_true = gap[np.arange(64), kc]
            G_ = gap - g_true[:, None]; S_ = np.sqrt(np.maximum(var, 1e-30))
            z = G_[None] * np.sqrt(grid)[:, None, None] / S_[None]                               # (grid,64,4)
            pr = Phi(z); pr[:, np.arange(64), kc] = 1.0
            out += pr.prod(axis=2).mean(axis=1) / E
    Rm = Vtot.mean() - np.mean(rows["B"])
    Kt = np.nanmean(K_t)
    pe, pi = traces_for(col_sr_eff, grid, 0.9), traces_for(col_sr_id, grid, 0.9)
    r = {"V": float(Vtot.mean()), "R": float(Rm), "B": float(np.mean(rows["B"])), "K": float(Kt),
         "K_raw_full_template": float(Kraw_t.mean()),
         "K_hstar": float(np.mean(rows["K_hstar"])), "Pbar": float(Pbar_t.mean()), "delta": float(np.mean(rows["delta"])),
         "SNR_K": float(Kt / Rm), "N90_obs": OBS_N90[name], "N80_obs": OBS_N80[name], "N50_obs": OBS_N50[name],
         "N90_pred_eff": pe, "N90_pred_ideal": pi,
         "N50_pred_eff": traces_for(col_sr_eff, grid, 0.5), "N80_pred_eff": traces_for(col_sr_eff, grid, 0.8),
         "N50_pred_ideal": traces_for(col_sr_id, grid, 0.5), "N80_pred_ideal": traces_for(col_sr_id, grid, 0.8),
         "col_sr_eff_400k": float(col_sr_eff[-1]), "col_sr_ideal_400k": float(col_sr_id[-1]),
         "rows_incomplete_half": int((~ok).sum())}
    res[name] = r
    print(f"{name:33s} {Vtot.mean():9.3g} {Rm:9.3g} {r['B']:8.3g} {Kt:7.3g} {r['K_hstar']:7.3g} {r['Pbar']:7.3g} "
          f"{r['delta']:7.3g} {r['SNR_K']:9.3g} {'':8s} {OBS_N90[name]:7d} {str(pe):>8s} {str(pi):>8s}", flush=True)
Path(args.out).write_text(json.dumps({"settings": vars(args), "grid": grid.tolist(), "results": res}, indent=1))
print("wrote", args.out)
