import json, sys
SC = sys.argv[1]
an = json.load(open(SC + r"/an512.json"))["results"]
co = json.load(open(SC + r"/corr512.json"))["results"]; ci = json.load(open(SC + r"/corr512_ideal.json"))["results"]
for n in an:
    a = an[n]
    print(f"{n} | {a['V']/1e6:.2f}M | {a['R']/1e6:.2f}M | {a['B']/1e3:.1f}k | {a['K']/1e3:.1f}k | {a['K_hstar']/1e3:.1f}k | {a['Pbar']/1e3:.2f}k | {a['delta']:.0f} | {a['K_raw_full_template']/1e3:.1f}k | {a['SNR_K']:.4f} | {a['N90_obs']}")
print()
for n in co:
    c, i = co[n], ci[n]
    print(f"{n} | {c['snr_med_indep']:.2e} | {c['snr_p10_indep']:.2e} | {c['snr_med_emp']:.2e} | {c['snr_p10_emp']:.2e} | {c['snr_p10_homo']:.2e} | {c['corr_factor']:.2f} | "
          f"{c['N50_emp']}/{c['N80_emp']}/{c['N90_emp']} | {c['N90_indep']} | {i['snr_p10_emp']:.2e} | {i['N50_emp']}/{i['N80_emp']}/{i['N90_emp']} | {c['sr400k_emp']:.3f} | {i['sr400k_emp']:.3f}")
