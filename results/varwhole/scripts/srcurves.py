import json, sys
SC = sys.argv[1]
for f in ["att256a", "att256b", "att512", "att512b", "att1024"]:
    d = json.load(open(SC + "/" + f + ".json")); r, g = d["results"], d["grid"]
    for n in ["leakage_300ps", "security_var_300ps_lw1e-6", "security_whole_c23_300ps"]:
        s = r[n]["col_sr"]
        print(f"{f:8s} {n[:26]:26s} " + " ".join(f"{g[i]}:{s[i]:.3f}" for i in range(len(g)) if 1700 <= g[i] <= 9000))
