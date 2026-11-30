import json, sys
import numpy as np
SC = sys.argv[1]
kd = np.load(sys.argv[2] + "/keydiff.npz"); co = json.load(open(SC + r"/corr512.json"))["results"]
an = json.load(open(SC + r"/an512.json"))["results"]
names = [str(x) for x in kd["names"]]
Q, OFF, VB = kd["Q"], kd["OFF"], kd["VB"]
print(f"{'design':33s} {'V(4 keys)':>9s} {'Qmean':>8s} {'Qmin p10':>8s} {'Qmin med':>8s} {'Q/V p10':>9s} {'Q/V mean':>9s} {'off^2':>8s} {'N90':>5s} {'colSNR p10':>10s}")
for i, n in enumerate(names):
    qmin = np.nanmin(Q[i], axis=2)
    qv = qmin / VB[i][:, None]
    print(f"{n:33s} {VB[i].mean():9.3g} {np.nanmean(Q[i]):8.0f} {np.percentile(qmin, 10):8.0f} {np.median(qmin):8.0f} "
          f"{np.percentile(qv, 10):9.3g} {np.nanmean(Q[i] / VB[i][:, None, None]):9.3g} {np.nanmean(OFF[i] ** 2):8.0f} "
          f"{an[n]['N90_obs']:5d} {co[n]['snr_p10_emp']:10.3g}")
