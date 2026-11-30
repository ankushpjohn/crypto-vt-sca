import json, sys
SC = sys.argv[1]
co = json.load(open(SC + r"/corr512.json"))["results"]; ci = json.load(open(SC + r"/corr512_ideal.json"))["results"]
an = json.load(open(SC + r"/an512.json"))["results"]
b = "leakage_300ps"
Sb = co[b]["snr_p10_emp"] * co[b]["V"]
print(f"{'design':33s} {'V':>8s} {'ind_med':>9s} {'ind_p10':>9s} {'emp_med':>9s} {'emp_p10':>9s} {'Seff':>6s} {'Seff/b':>6s} "
      f"{'V/b':>5s} {'snr/b':>6s} {'id_p10':>9s} {'Kraw/K':>6s} {'sr400e':>6s} {'sr400i':>6s}")
for n in co:
    c, i, a = co[n], ci[n], an[n]
    S = c["snr_p10_emp"] * c["V"]
    print(f"{n:33s} {c['V']:8.3g} {c['snr_med_indep']:9.3g} {c['snr_p10_indep']:9.3g} {c['snr_med_emp']:9.3g} {c['snr_p10_emp']:9.3g} "
          f"{S:6.0f} {S / Sb:6.2f} {c['V'] / co[b]['V']:5.2f} {c['snr_p10_emp'] / co[b]['snr_p10_emp']:6.2f} "
          f"{i['snr_p10_emp']:9.3g} {a['K_raw_full_template'] / a['K']:6.2f} {c['sr400k_emp']:6.3f} {i['sr400k_emp']:6.3f}")
