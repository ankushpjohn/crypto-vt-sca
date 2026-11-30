"""Collect the statistics and their rank agreement with the observed N90."""
import json, sys
import numpy as np

SC = sys.argv[1]
an = json.load(open(SC + r"/an512.json"))["results"]
co = json.load(open(SC + r"/corr512.json"))["results"]
ci = json.load(open(SC + r"/corr512_ideal.json"))["results"]
kd = None
try:
    kd = np.load(sys.argv[2] + "/keydiff.npz")
except Exception:
    pass
VARCOL = {"leakage_300ps": 2.55e6, "security_var_300ps": 96.6e3, "security_var_300ps_lw1e-6": 97.7e3,
          "security_var_300ps_n32k": None, "security_whole_300ps": 1.008e6, "security_whole_300ps_lw1e-6": 1.096e6,
          "security_whole_c23_300ps": 1.04e6, "security_whole_c23_300ps_lw1e-6": 0.86e6}


def rank(x):
    x = np.asarray(x, float); order = x.argsort(); r = np.empty(len(x)); r[order] = np.arange(len(x))
    for v in np.unique(x):                      # average ties
        m = x == v; r[m] = r[m].mean()
    return r


def spearman(x, y):
    return float(np.corrcoef(rank(x), rank(y))[0, 1])


names = list(an)
n90 = [an[n]["N90_obs"] for n in names]
base = names[0]
rows = []
for n in names:
    a, c, i = an[n], co[n], ci[n]
    r = dict(name=n, V=a["V"], R=a["R"], B=a["B"], K=a["K"], Kraw=a["K_raw_full_template"], Pbar=a["Pbar"],
             delta=a["delta"], snrK=a["SNR_K"], ind=c["snr_p10_indep"], emp=c["snr_p10_emp"], corr=c["corr_factor"],
             emp_med=c["snr_med_emp"], ideal=i["snr_p10_emp"], N90=a["N90_obs"], N90e=c["N90_emp"], N90i=i["N90_emp"],
             N50e=c["N50_emp"], N80e=c["N80_emp"], N50i=i["N50_emp"], N80i=i["N80_emp"],
             N50=a["N50_obs"], N80=a["N80_obs"])
    r["Seff"] = r["emp"] * r["V"]
    if kd is not None:
        kn = [str(x) for x in kd["names"]]; j = kn.index(n)
        Q = kd["Q"][j]; VB = kd["VB"][j]                               # (keys,64,4), (keys,)
        qmin = np.nanmin(Q, axis=2)                                    # closest competitor per key-column
        r["Qmean"] = float(np.nanmean(Q)); r["Qmin_p10"] = float(np.percentile(qmin, 10))
        r["QoverV_p10"] = float(np.percentile(qmin / VB[:, None], 10)); r["QoverV_mean"] = float(np.nanmean(Q / VB[:, None, None]))
        r["VB"] = float(VB.mean())
    rows.append(r)
print(json.dumps(rows, indent=1))
print("\nSpearman rank correlation with observed N90 (higher statistic = easier => expect negative for SNRs):")
tests = {"V (within-key variance)": [r["V"] for r in rows],
         "per-column var (held-out)": [VARCOL[r["name"]] if VARCOL[r["name"]] else np.nan for r in rows],
         "K/R per triple": [r["snrK"] for r in rows], "B/V": [r["B"] / r["V"] for r in rows],
         "column SNR, independent triples (p10)": [r["ind"] for r in rows],
         "column SNR, correlated (p10)": [r["emp"] for r in rows],
         "column SNR, correlated, ideal templates (p10)": [r["ideal"] for r in rows],
         "predicted N90 (correlated)": [r["N90e"] for r in rows],
         "predicted N90 (ideal)": [r["N90i"] for r in rows]}
if kd is not None:
    tests["Q/V (p10)"] = [r["QoverV_p10"] for r in rows]; tests["Q/V (mean)"] = [r["QoverV_mean"] for r in rows]
    tests["Q alone (p10)"] = [r["Qmin_p10"] for r in rows]
for k, v in tests.items():
    v = np.asarray(v, float); m = ~np.isnan(v)
    print(f"  {k:48s} rho = {spearman(v[m], np.asarray(n90)[m]):+.2f}  (n={m.sum()})")
