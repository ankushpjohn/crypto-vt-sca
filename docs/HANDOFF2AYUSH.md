# Handoff for Ayush

Status as of 13 November 2026. Written so you can clone the
repository and start work without needing the earlier conversations. The
netlist changed on 13 November (section 4, "A bug found and fixed"); every
number here is for the new one.

## 1. Where the project stands

**Topic.** Security-aware threshold-voltage (Vt) assignment against
static-power side-channel attacks, on a round-per-cycle Ascon-AEAD128 core in
ASAP7. We assign a Vt flavour to every cell of a fixed netlist, under a fixed
clock period, to minimise the key-dependent static leakage signal. Vt
flavours share footprints, so area does not change. The submitted proposal
has the full statement and the claim (at least 3x more traces to 90%-success
key recovery than timing-driven assignment, under CPA and a template attack).

**Not yet settled.**

- The proposal is not approved yet. We are starting anyway because of time.
- ASAP7 is not on the course brief's library list. Whether the professor
  accepts it is still to be confirmed. The method needs per-input-state
  leakage, which GT3 and GT2N do not provide.
- The deadline is tentatively 28 November, to be confirmed.

**Done so far.**

| Step | State |
|---|---|
| ASAP7 libraries fetched, leakage parser written and checked | Done |
| Toy S-box column: synthesis, equivalence proof, OpenSTA Vt swaps | Done |
| Reference model, checked against the official test vectors | Done |
| Full core RTL, verified against the model in every round | Done |
| Core synthesised and the netlist verified by gate-level simulation | Done |
| Timing constraints and timing window | Done |
| Greedy Vt assignment with the baseline (total leakage) cost | Done |
| Netlist evaluator: every cell's logic state per execution | **Not started** |
| Signal scoring and the security cost | **Not started** |
| Trace generation and attacks | **Not started** |

The timing half of the project is in place. The leakage half, which is your
part, is what the next steps wait on.

## 2. Getting set up

Developed and tested on WSL Ubuntu 22.04 with Yosys 0.9, OpenSTA 2.0.17,
Icarus Verilog 11.0, Python 3.10 and NumPy. Newer versions have not been
tried.

    git clone https://github.com/ankushpjohn/crypto-vt-sca.git
    cd crypto-vt-sca

Fetch the libraries (about 80 MB download, 350 MB on disk, not in git).
Pinning the commit gives you exactly the files the results below came from:

    REF=a47d4fdc6534cb3cdfdd9ff76737a899a5bb2ee0 bash flow/get_asap7.sh

Then check that everything works on your machine:

    python3 eval/liberty_leakage.py libs/asap7
    bash flow/sim_core.sh
    bash flow/synth_core.sh
    sta -no_init -no_splash -exit flow/sta_window.tcl

Expected: the parser reports 202 cells and Vt ratios of 0.232 / 9.6 / 97.3;
both simulations end with "RESULT: all checks passed" (2000 vectors on the
RTL, 300 on the netlist); synthesis reports 3040 cells; the window script
prints 455.0 / 353.7 / 272.2 / 233.3 ps.

**Check your netlist matches.** The netlist is generated, not stored in git
(see section 8). After `flow/synth_core.sh`, run

    sha256sum build/ascon_core.v

and compare with

    d360b4ceb029d307790f6d88d84894c7688ea27750d52bef0752c4016c099f68

If it differs, your Yosys produced a different netlist and instance names
will not match Vt assignment files. Tell Ankush before going further.

## 3. What is in the repository

| File | What it does |
|---|---|
| `flow/get_asap7.sh` | Downloads the ASAP7 7.5-track liberty files (4 Vt flavours, TT and SS) into `libs/asap7/` |
| `flow/merge_lib.py` | Merges the five ASAP7 libraries of one flavour into one file |
| `eval/liberty_leakage.py` | Parses per-state leakage into NumPy tables: `table[cell][flavour]` |
| `rtl/ascon_sbox.v` | Bitsliced Ascon S-box, `W` columns wide |
| `rtl/ascon_round.v` | One combinational permutation round |
| `rtl/ascon_core.v` | The core: state register, round counter, control |
| `model/ascon_ref.py` | Reference model: permutation, the core's state in every cycle, full encryption |
| `model/gen_core_vectors.py` | Writes the testbench's vector file from the model |
| `tb/tb_ascon_core.v` | Self-checking testbench, driven by that vector file |
| `flow/sim_core.sh` | Runs the testbench on the RTL in Icarus Verilog |
| `flow/synth_core.sh` | Synthesises the core, then runs the testbench on the netlist |
| `flow/ascon_core.sdc` | Timing constraints, shared by every timing script |
| `flow/sta_window.tcl` | Minimum clock period with every cell in each flavour |
| `opt/sta_server.tcl`, `opt/sta.py` | One long-running OpenSTA process driven from Python |
| `opt/vt_assign.py` | Greedy Vt assignment loop and the baseline cost |
| `rtl/sbox_col_toy.v`, `tb/ascon_sbox_ref.v`, `flow/synth_toy.sh`, `flow/sta_swap_test.tcl` | The toy single-column design and its checks |

Generated files go to `build/` (ignored by git). The core netlist is written
as Verilog (`build/ascon_core.v`) and as Yosys JSON (`build/ascon_core.json`);
the JSON is the easier one to read from Python. `build/asap7_RVT_TT_sim.v`
holds a Verilog model of every library cell.

## 4. The core

**Behaviour.** On `start` the state register loads

    x0 = IV = 0x00001000808c0001,  x1 = key0,  x2 = key1,  x3 = nonce0,  x4 = nonce1

and the core applies one permutation round per clock cycle. `done` is high
for exactly one cycle, 13 cycles after `start`, when `x0..x4` hold the state
after 12 rounds. A `start` during a run abandons it and begins a new one;
the abandoned run produces no `done`.

- `key0`, `key1`, `nonce0`, `nonce1` are the standard's 64-bit state words
  S1 to S4. Converting the 16-byte key and nonce into them (SP 800-232 loads
  bytes little-endian) is left to the testbench and the software model.
- Bit j of every word belongs to S-box column j. In the first round, column
  j therefore sees IV bit j, `key0[j]`, `key1[j]`, `nonce0[j]`, `nonce1[j]`.
- The round constant for round r is `{~r, r}` on four bits each: 0xf0, 0xe1,
  ... 0x4b. It is XORed into the low byte of x2.
- Only the 12-round initialisation is implemented, not the 8-round data
  phase.

**The state register is free-running.** It has no hold enable and keeps
applying rounds after `done`, so the result is valid for one cycle only. A
hold enable is one flip-flop driving all 320 state bits; in this flow that
net, not the round logic, became the critical path. The attack points are
unaffected.

**Attack points.**

- Primary: the cycle after `start`. The state register holds IV, key and
  nonce, the round counter is 0, and the round logic has settled on round 1.
- Secondary: one cycle later. The state register holds the round-1 output.

**Verification.** `model/ascon_ref.py` is the reference. Its `encrypt` was
checked against an earlier version of the model that reproduced all 1089
official Ascon-AEAD128 known-answer tests. The official file is not in the
repository; the model's docstring says how to run the check directly. Its
`init_states(key0, key1, nonce0, nonce1)` returns the core's state register
in each of the 13 cycles after `start`.

The testbench reads vectors generated from that function and checks, in
every cycle, `x0..x4` after each round, `busy` and `done`. Of the 2000
vectors, about a fifth are deliberately cut short by an early `start` or a
reset. The first three are fixed (official key and nonce, all zeros, all
ones); the rest are random with seed 20261112.

**A bug found and fixed (13 November).** The earlier four-vector testbench
missed a control bug: a `start` in the cycle before `done` was due reloaded
the state while `done` still went high. The fix is one term
(`done <= running & last & ~start`). The datapath was never wrong, but the
fix made synthesis map the whole design differently, so the netlist, its
hash, the cell counts and the timing numbers all changed. Any assignment
file made before this is void.

## 5. Facts established so far

**Library (TT corner, 25 C, 0.70 V).**

- 202 cells, each in four Vt flavours with identical function, pins and area.
  Cell names end in `_ASAP7_75t_SRAM`, `_R`, `_L` or `_SL`. We call the
  flavours SRAM, RVT, LVT and SLVT, slowest to fastest. "SRAM" is a threshold
  flavour (the highest Vt), not a memory cell.
- Every cell lists leakage per logic state. Example, RVT NAND2xp5 in pW:
  27.1 (A=0,B=0), 50.3 (A=0,B=1), 54.7 (A=1,B=0), 66.3 (A=1,B=1).
- Median leakage relative to RVT: SRAM 0.23x, LVT 9.6x, SLVT 97x.
- Leakage is in pW, time in ps, capacitance in fF throughout.

**Core netlist.** 3040 cells of 28 types, 363.0 um^2, all mapped in RVT. The
largest groups: 778 XNOR2x2, 420 NAND2xp33, 394 OAI21xp33, 349 INVxp33,
326 DFFHQNx1, 227 NOR2xp33, 203 XOR2x2, 193 AOI21xp33. Synthesis caps fanout
at 16 with ABC's `buffer` command.

**Timing constraints (`flow/ascon_core.sdc`).** Clock uncertainty 15 ps
setup and 10 ps hold; inputs arrive 60 ps after the clock with a 20 ps edge;
outputs need 25 ps before the next clock and drive 2 fF. There is no wire
load and the clock is ideal.

**Timing window, every cell in one flavour.**

| Flavour | Minimum period (ps) | Hold slack (ps) |
|---|---|---|
| SRAM | 455.0 | 55.2 |
| RVT | 353.7 | 53.7 |
| LVT | 272.2 | 45.5 |
| SLVT | 233.3 | 30.2 |

Clock periods for the experiments have to lie between 233 and 455 ps. Above
455 ps every cell can be SRAM and there is nothing to decide; below 233 ps no
assignment meets timing. We plan to use two or three periods, for example
260, 300 and 360 ps, because the amount of choice varies across the window.

**Baseline Vt assignment (cost = total leakage).**

| Clock (ps) | SRAM | RVT | LVT | SLVT | Leakage (nW) | Run time |
|---|---|---|---|---|---|---|
| 360 | 2402 | 587 | 51 | 0 | 138.5 | 113 s |
| 300 | 1436 | 1224 | 359 | 21 | 481.6 | 198 s |
| 260 | 858 | 1113 | 1001 | 68 | 1585 | 275 s |

The assignment files are in `results/vt/`. For scale, the all-SRAM design
leaks 87.1 nW and the all-LVT design 3682 nW.
These leakage figures average each cell over its listed states, as if all
states were equally likely; real state probabilities need your evaluator.

## 6. Interfaces

**Fixed (already in code).**

- *Leakage table.* `load_leakage(lib_dir, corner)` returns
  `table[cell][flavour]`, with `cell` the base name (`"NAND2xp33"`) and
  `flavour` one of `"SRAM"`, `"RVT"`, `"LVT"`, `"SLVT"`. Each entry has:
  - `pins`: every pin named in the library's leakage conditions, sorted
    alphabetically. **Outputs are included** (`A, B, Y` for a NAND2;
    `CLK, D, QN` for a flip-flop), because a flip-flop's leakage depends on
    its stored value.
  - `leak`: array of length `2 ** len(pins)`. The state index is
    `sum(value(pins[i]) << i)`, so `pins[0]` is the least significant bit.
  - States that cannot occur (NAND2 with A=1, B=1, Y=1) are NaN on purpose:
    a wrong net value then shows up as NaN in the leakage sum.
- *Instance and cell names.* `opt/sta.py` gives, for the loaded netlist,
  `cell[instance]` (base cell name) and `flavour[instance]`. Instance names
  are Yosys's, such as `_2402_`.
- *Vt assignment file.* `opt/vt_assign.py` writes JSON with an `assignment`
  object mapping instance name to flavour, plus the clock period, the cost
  used, statistics, and the SHA-256 of the netlist and constraints file.
- *Cost function.* The optimiser takes any object with three methods:
  - `delta(instance, new_flavour)`: change in cost if that instance moved to
    that flavour, without changing anything;
  - `commit(instance, new_flavour)`: make the move permanent;
  - `total()`: current cost.

  `LeakageCost` in `opt/vt_assign.py` is the baseline. The security cost is
  a second class with the same methods, and plugs into the same loop.

**Proposed, to agree between us.**

- *Cell-state array.* NumPy integer array, shape (executions, cell
  instances), each entry the state index defined above, with the instance
  order stored alongside. Plus arrays for key, nonce and each column's
  S-box output per execution.
- *Scoring.* From the state array and an assignment: the signal per column,
  and the change in signal for one candidate swap. That is what the security
  cost's `delta` will call.

## 7. Your part

From the proposal: Ascon golden model and verification; leakage traces and
scoring; LiCSPA RTL; CPA attack.

**First tasks, in order.**

1. **Golden model.** This now exists as `model/ascon_ref.py`. Read it and
   check it yourself against the standard and the official test vectors,
   since everything else is measured against it. `init_states` gives the
   state after each round.
2. **Check the S-box table** in `tb/ascon_sbox_ref.v` against the standard
   or your model. It was typed from memory. The full core has since matched
   official test vectors, so an error is unlikely, but it costs a minute.
3. **Netlist evaluator.** This is the piece everything now waits on.
   - Read `build/ascon_core.json`.
   - For a batch of (key, nonce) pairs, set the state flip-flops to IV, key
     and nonce, the round counter to 0 and `running` to 1, and compute the
     value of every net. With NumPy this is one vectorised pass over the
     cells in topological order.
   - Cell functions for the 28 cell types can come from the liberty
     `function` attributes or from `build/asap7_RVT_TT_sim.v`.
   - Check it: the D inputs of the state flip-flops must equal
     `init_states(...)[1]`, the model's state after round 1.
   - Turn pin values into state indices (section 6).
4. **Scoring and the security cost.** Signal per column as defined below,
   and its change for one swap.

**The signal.** For S-box column j in round 1, the inputs are one IV bit,
two key bits and two nonce bits. The target value v is that column's S-box
output.

- For each cell i in flavour f, mu_i(v) is its mean leakage over executions
  where the output is v.
- S(v) is the sum of mu_i(v) over all cells; the signal is the variance of
  S(v) over v.
- **Compute it with the key fixed and the nonce varying, then average over
  several keys.** With random keys, cells that depend only on the key look
  like signal, but to an attacker facing one fixed key they are a constant
  offset.
- With a fixed key only 4 of the 32 output values occur per column, and over
  all keys only 16 (the IV bit is fixed too).
- A swap of cell i from f to f' changes S(v) by mu_i,f'(v) - mu_i,f(v), so
  the new variance can be computed exactly without touching other cells.

## 8. Things that will otherwise cost you time

- **The netlist is not in git.** `build/` is ignored, so each of us
  generates it. Until we commit a frozen copy, use the hash check in
  section 2.
- **ASAP7's small flip-flops have only an inverted output (QN).** Yosys adds
  an inverter per flip-flop, which is where most of the 349 INVxp33 cells
  come from. They sit on the state register outputs, so they leak with the
  state.
- **Synthesis resizes gates.** ABC's `buffer` step turned most XOR and XNOR
  cells into the `x2` size. Leakage tables are per cell name, so look up
  exactly the cell named in the netlist.
- **Yosys 0.9 takes one liberty file per command.** That is why
  `flow/merge_lib.py` exists.
- **A Vt swap can make timing worse.** A faster flavour has about 15-20%
  more input capacitance, so swapping a cell that hangs off a critical net
  slows that net's driver. Measured on the toy: up to -1.7 ps.
- **OpenSTA's `source` carries on after an error.** A broken constraints
  file leaves the design unconstrained, and OpenSTA then reports a huge
  positive slack. `opt/sta.py` refuses to run in that case; a hand-written
  Tcl script will not.
- **OpenSTA reports a total negative slack of exactly 0 for a violation
  well under 1 ps,** while the worst slack is still negative. Judge "timing
  met" by the worst slack. The optimiser stalled on this once and now falls
  back to worst slack when total slack shows no gain.
- **Slack is read through internal OpenSTA commands** (`worst_slack_cmd`,
  `Vertex_slacks`). A newer OpenSTA may need different calls; they are
  marked in `opt/sta_server.tcl`.
- **Scripts need Unix line endings.** `.gitattributes` enforces this; if a
  script fails with `$'\r': command not found`, that is the cause.

## 9. Working together

- We both push to `master`. Pull before starting and again before pushing.
- Keep to your own files where possible; conflicts only arise when we both
  edit the same lines.
- Use a branch only for a change that could break the other person's work,
  such as a change to an interface in section 6.
- Record the random seed of every experiment.

## 10. Remaining plan

About 15 days are left.

| Dates | Ankush | Ayush | Checkpoint |
|---|---|---|---|
| 12-15 Nov | Done: core, flow, baseline loop, reference model, wider testbench. Next: freeze netlist | Review the model; netlist evaluator | Cell states for the full core |
| 16-19 Nov | Security cost in the loop; clock periods fixed | Scoring; trace generator | Headroom check; baseline and optimised assignments |
| 20-23 Nov | Template attack, TVLA | LiCSPA primitive; CPA | First optimised-vs-baseline comparison |
| 24-27 Nov | Sweeps; method sections | Sweeps; evaluation section | Report and presentation |

**Headroom check (about 18 Nov).** As soon as scoring exists, compare the
signal of the baseline assignment with the security-driven one at the same
clock period. If they differ by only 20-30%, the 3x claim is in doubt and we
need to know early.

**If we fall behind, cut in this order:** the ILP reference, the SS corner,
the secondary attack point, then LiCSPA. Dropping LiCSPA costs the most,
because the proposal names it as a comparison.

## 11. Findings since 24 November (not yet in the report)

Added 29 November, updated 30 November (11.9 to 11.12). Everything here is
new work on Ankush's side. The code (`eval/tvla.py`, `eval/wholevar.py`,
`eval/run_wholevar_assign.py`) and the results
(`results/vt/security_whole_*.json`, `results/tvla/`,
`results/cpa_300ps_whole.json`) are in the repository; the trace file is not
(it is regenerated by `eval/traces.py` with seed 2026, as for yours). The
three-column attack (11.9) is in `eval/mc_attack.py` and `results/mc/`, the
cycle-3 analysis (11.10) in `eval/quiet_cells.py` and `results/cycle3/`; each
results folder has a README with the exact commands. Until we agree what the report claims, new results are
recorded here first. **11.11 says where things stand.**

### 11.1 The report draft

`report/main.tex` (IEEE conference format, pushed in `e64bdf0`) compiles to
5 pages including references. It uses your `summary.md` numbers and your
evaluation draft. Four points are marked in red (`\todo`): the claim wording,
`var` as the optimised metric, TVLA, and the contributions/AI statement.
Please check sections V and VI, which are your results. Nothing from this
section 11 is in the report yet.

### 11.2 Your distance attack is a template attack

For a univariate Gaussian template with pooled noise variance, the
log-likelihood of the traces is −Σᵢ (tᵢ − m(h, cᵢ))² / 2σ². Splitting that sum
into within-class and between-class parts, only
Σ_c n_c (mean_c − m(h, c))² depends on the hypothesis h, which is exactly what
`distance_curve` minimises (both sides centred). The report therefore calls it
the template attack, and the proposal's "CPA and template attack" is covered.

### 11.3 The per-column signal has a blind spot

At the attack point only one round has been computed, so every cell depends on
at most three S-box columns (the linear layer XORs columns j, j+a, j+b of a
word). `var` groups traces by one column's two nonce bits and averages over
everything else, so it cannot see leakage that depends on several columns
together. The simplest example is an XOR of bits from two columns: averaged
over either column alone it is constant, so its per-column signal is zero, but
the total power still varies with it.

Measured directly at 300 ps (40 000 random-nonce traces per design, key
fixed, share of the trace variance that an additive per-column model explains):

| Design | Spread of the traces | Per-column share |
|---|---|---|
| Baseline | about 1.9–2.1 nW | 63–68% |
| Security-driven (`var`) | about 1.77–1.80 nW | 3–4% |

So the optimiser cut the per-column part 26×, as reported, but the total
data-dependent variance only about 1.2×. The multi-column part grew about
2.2×. The 15–34× from the template attack is real for an attacker who
targets one column at a time; an attacker who models three columns jointly
(64 hypotheses) is aimed at exactly what remains, and has not been tested.

### 11.4 A whole-trace variance cost

`eval/wholevar.py`: the variance of the total static power over
random nonces, key fixed, averaged over keys. It counts every data dependence,
whatever its form. It plugs into the greedy loop like `SecurityCost` (same
three methods), and a swap's effect is exact:
Var(S + D) = Var(S) + 2 Cov(S, D) + Var(D), with cell states stored once
(uint8, 100 MB). Checked against recomputation over 200 random swaps (largest
difference 4 × 10⁻¹³). Driver: `eval/run_wholevar_assign.py`, modelled on
`run_security_assign.py` (trained on seed 1, scored on held-out seed 7).

Held-out results at 300 ps (all meet timing; whole-trace variance in pW²):

| Design | Leakage (nW) | Whole-trace variance | vs baseline | `var` | vs baseline |
|---|---|---|---|---|---|
| Baseline | 514 | 3 736 748 | – | 2 547 900 | – |
| Security `var` | 2190 | 3 203 814 | 1.17× | 96 641 | 26× |
| Security `var`, w = 1e-6 | 726 | 3 061 048 | 1.22× | 97 688 | 26× |
| Security whole | 1992 | 1 846 624 | 2.02× | 1 008 279 | 2.5× |
| Security whole, w = 1e-6 | 742 | 1 658 866 | 2.25× | 1 096 286 | 2.3× |

With every form of leakage counted, the room at 300 ps is about 2×, not 26×.

Template attack (your `traces.py` and `cpa.py`, unchanged, run under Windows
Python for its OpenBLAS: 20 keys × 400 000 traces, trace seed 2026, profile
seed 31, attack seed 99, i.e. your 300 ps settings). Your baseline and
low-power design were re-attacked in the same run and reproduced your
published numbers exactly. Traces for per-column success, ratio to the
baseline:

| Design (300 ps) | SNR | 50% | 80% | 90% | Success at 400k |
|---|---|---|---|---|---|
| Baseline | 1.0e-2 | 198 | 2291 | 6792 | 0.987 |
| Security `var`, w = 1e-6 | 5.6e-4 | 3006 (15×) | 78 352 (34×) | >400k (>59×) | 0.836 |
| Security whole | 9.0e-3 | 341 (1.7×) | 6792 (3.0×) | 34 677 (5.1×) | 0.941 |
| Security whole, w = 1e-6 | 1.0e-2 | 260 (1.3×) | 5176 (2.3×) | 34 677 (5.1×) | 0.930 |

With 2000 pW noise the whole-trace designs need 1.3–1.7× (50%), 3.9×
(80%) and 6.7–8.8× (90%) the baseline's traces; yours 15×, 45× and >34×.

So, as expected, against the per-column attack the whole-trace designs are
much weaker than yours: their per-column SNR is about the baseline's. They
still help at high success levels (5× at 90%), probably because the
per-column profile fits their leakage less well. Whether they beat yours
against a multi-column attack is still untested.

### 11.5 TVLA

`eval/tvla.py`: fixed-vs-random Welch t-test, key fixed, one fixed
nonce per key, 20 keys × 200 000 traces per group, noise 0 / 500 / 2000 pW,
threshold |t| > 4.5. Every design fails, as any unmasked design does; the
comparison is how many traces it takes.

All designs on the same 20 keys and fixed nonces (seed 4242). Traces per
group until |t| > 4.5, median over keys:

| Clock | Design | No noise | 500 pW | 2000 pW |
|---|---|---|---|---|
| 260 ps | Baseline | 56 | 59 | 120 |
| | Security `var` | 28 | 28 | 56 |
| | Security `var`, w = 1e-6 | 36 | 32 | 46 |
| 300 ps | Baseline | 52 | 52 | 127 |
| | Security `var` | 48 | 46 | 163 |
| | Security `var`, w = 1e-6 | 21 | 28 | 127 |
| | Security whole | 28 | 32 | 127 |
| | Security whole, w = 1e-6 | 28 | 36 | 187 |
| | LiCSPA (attacked configuration) | 112 | 86 | 211 |
| 360 ps | Baseline | 52 | 350 | 3054 |
| | Security `var` | 32 | 127 | 2668 |
| | Security `var`, w = 1e-6 | 112 | 516 | 11 576 |
| | LiCSPA (attacked configuration) | 98 | 145 | 966 |

Reading: every design fails within about 20–200 traces at 260 and 300 ps.
At those periods the differences between designs are within the key-to-key
scatter (an earlier run on different keys ranked some of them the other way
round), so TVLA does not separate them. Only the clock period clearly
matters: at 360 ps the whole core leaks much less, so with 2000 pW of noise
it takes thousands of traces.

Why TVLA is so blunt here, and how it connects to 11.4: without noise, |t|
divided by √n is just how far one fixed-nonce trace sits from the average, in
units of the traces' spread, which is a random draw for each key and the same
in distribution for every design. Averaged over many fixed nonces, the
expected t²/n is about Var_R / (2σ² + Var_R), where Var_R is the
random-nonce trace variance and σ the noise. That is exactly the
whole-trace variance of 11.4 measured against the noise. So an averaged TVLA
and the whole-trace cost measure the same thing, and a single-fixed-nonce TVLA
is a noisy sample of it.

Two cautions, both learnt the hard way:

- **Noise-free TVLA hardly compares designs.** With no measurement noise, t
  mostly measures how far one fixed-nonce trace happens to sit from the
  average, in units of the traces' spread. That depends on the draw, not on
  how much the design leaks, and scaling all leakage down leaves t unchanged.
  Use the 500 and 2000 pW columns.
- **The medians are noisy.** The same design on two different sets of 20 keys
  moved by 2.5×. A 3-key smoke test even pointed the wrong way, and Ankush
  had to retract a conclusion drawn from it. The rerun uses one key sequence
  for all designs, so the table is internally consistent.

### 11.6 LiCSPA, from its paper

The arXiv version (2402.03196, same authors as the ISCAS paper) uses only
CPA, with Hamming-distance and Hamming-weight models, on simulated static
power of AES in a commercial 28 nm library. It runs no TVLA and no template
or profiled attack. Its 79× and 96× are traces to 90% success against an AES
with LVT state registers, averaged over sets of random configurations. So our
template attack on LiCSPA is new, as the proposal claimed.

Why LiCSPA loses at 300 ps but wins at 360 ps: its noise comes from 48 LVT
flip-flops in random states, a roughly fixed amount. At 300 ps the rest of
the core is fast and loud (the multiplexers also force 460–682 LVT cells), so
that noise is small by comparison; at 360 ps the core is mostly SRAM and
quiet, and the same noise dominates. Signal ratio ÷ SNR ratio puts LiCSPA's
noise at about 1.8× the baseline's at 300 ps and 8.6× at 360 ps. This
paragraph is in the report.

### 11.7 Other

- **ILP reference:** not done. An exact baseline MILP is about half a day of
  work plus a solver install (none is installed); the security costs are
  quadratic (MIQP) and much harder. Future work.
- **Your area-regex note:** fixed locally (`;` → `;?` in `_AREA_RE`), not yet
  committed. No reported number depends on it: `licspa_sweep.py` reads the
  areas itself.
- **Your six decisions:** settled in the report draft as you suggested
  (`var` optimised and both reported; clock low, inputs held; per-column
  claim; low-power variant shown; `ctl` held per run), pending Ankush's
  final word.

### 11.8 Open questions for us both

Replaced by the updated list in 11.11, which takes 11.9 and 11.10 into
account.

### 11.9 Three-column template attack

`eval/mc_attack.py` (results and commands in `results/mc/`). It targets the 320 column triples
{j, j+a, j+b} that the linear layer combines. Each triple has 64 hypotheses
(its 6 key bits) and 64 classes (its 6 nonce bits). Templates come from a
profiling device: 512 random keys × 32 768 nonces, with each key's own mean
removed. The attack uses the same centred, weighted distance as `cpa.py`.
Each column lies in 15 triples, and its 2 key bits are chosen by adding, over
those triples, the best score consistent with each key class. It runs on the
same trace file as 11.4 (20 keys × 400 000 traces, trace seed 2026, attack
seed 99), so per-column success is directly comparable with your attack.

Traces for per-column success at 300 ps, no noise (ratio to the baseline in
brackets; the last column is the per-column attack from 11.4):

| Design | 50% | 80% | 90% | Per-column attack, 90% |
|---|---|---|---|---|
| Baseline | 198 | 1013 | 3006 | 6792 |
| Security `var`, w = 1e-6 | 448 (2.3×) | 2291 (2.3×) | 6792 (2.3×) | >400k |
| Security whole | 198 (1.0×) | 1745 (1.7×) | 5176 (1.7×) | 34 677 |
| Security whole, w = 1e-6 | 198 (1.0×) | 2291 (2.3×) | 5176 (1.7×) | 34 677 |

With 2000 pW noise: baseline 341 / 2291 / 5176. Security `var` (w = 1e-6)
needs 1013 / 6792 / 15 347, which is 3.0× at each level. Both whole-trace
designs need 588 / 6792 / 15 347, which is 1.7× / 3.0× / 3.0×.

Reading:

- The three-column attack beats the per-column attack on every design,
  including the baseline (90% at 3006 traces instead of 6792).
- Against it, the `var` design's 15× to more than 59× falls to 2.3× (3.0×
  with noise). The whole-trace designs give 1.0–1.7× (up to 3.0× with
  noise). So against this attacker neither design buys more than about 2–3×,
  which matches the roughly 2× room in total variance found in 11.4. The
  `var` design is not worse than the whole-trace designs here, despite its
  larger total variance.
- The trace grid has 40 points, about 1.31× apart, so a 1.3× difference is a
  single grid step. At 90% the bootstrap intervals separate every security
  design from the baseline (baseline [2291, 3006], `var` [6792, 6792], whole
  [3944, 5176]).
- Profile size: with half the profile (256 keys), the baseline is unchanged
  (151 / 1013 / 3006), but the `var` design needs 448 / 3006 / 8913. So the
  attack on the `var` design is still somewhat limited by its profile. A
  larger profile would probably bring its numbers down, which makes 2.3× an
  upper estimate rather than a lower one.
- Full-key success at 400 000 traces (all 64 columns right) is erratic:
  baseline 0.90, `var` 0.65, whole 1.00, whole with w = 1e-6 0.30. One wrong
  column fails the whole key, so these numbers should not be used to rank
  designs.

What this means for the claim: "15–34× more traces" holds only against an
attacker who targets one column at a time. Against an attacker who models
the three columns the linear layer combines, the gain is about 2–3×.

### 11.10 One cycle later the security designs leak more than the baseline

The attacker can stop the clock in any cycle. Everything so far, including
both security costs, uses cycle 2 (`--point primary`): the flip-flops hold
IV‖key‖nonce and the round-1 logic has settled. One cycle later (cycle 3,
`--point secondary`) the flip-flops hold the round-1 output and the logic
computes round 2.

Per-column `var` (pW²) at both cycles, 300 ps, held-out data (seed 7, split
estimator), from `eval/scoring.py --point primary` and `--point secondary`:

| Design | Leakage (nW) | Cycle 2 | Cycle 3 | Cycle 3 vs baseline |
|---|---|---|---|---|
| Baseline | 514 | 2 547 900 | 57 858 | – |
| Security `var` | 2190 | 96 641 | 8 390 273 | 145× worse |
| Security `var`, w = 1e-6 | 726 | 97 688 | 547 297 | 9.5× worse |
| Security whole | 1992 | 1 008 279 | 8 139 498 | 141× worse |
| Security whole, w = 1e-6 | 742 | 1 096 286 | 1 148 627 | 20× worse |

(The `key` metric is noisy at cycle 3, even negative for all-LVT, so `var`
is used here.)

The baseline is quieter at cycle 3 than at cycle 2, as expected after one
round of mixing. Every security design is louder, and your signal-only
design's cycle-3 signal is 3.3× the baseline's at cycle 2.

**Why.** 376 cells are constant at cycle 2 for a fixed key (no nonce changes
their state) but switch at cycle 3 (measured on 4 keys × 2048 nonces). Both
costs measure variation within a key, so these cells are free to the
optimiser, and it made many of them SLVT to buy timing slack:

| Design | SLVT among the 376 cells |
|---|---|
| Baseline | 11 |
| Security `var` | 244 |
| Security `var`, w = 1e-6 | 38 |
| Security whole | 251 |
| Security whole, w = 1e-6 | 69 |

One cycle later those cells switch, and SLVT leaks about 100× more than RVT.
The leakage weight discourages needless SLVT, which is why the low-power
variants suffer much less.

**Total trace spread.** Cycle-3 traces of four 300 ps designs (20 keys ×
400 000, trace seed 2026, as in 11.4) give the spread of the trace within a
key (standard deviation, mean over keys):

| Design | Cycle 2 | Cycle 3 | Cycle-3 variance vs baseline |
|---|---|---|---|
| Baseline | 1.97 nW | 2.30 nW | – |
| Security `var`, w = 1e-6 | 1.75 nW | 3.83 nW | 2.8× |
| Security whole | 1.38 nW | 11.97 nW | 27× |
| Security whole, w = 1e-6 | 1.32 nW | 5.20 nW | 5.1× |

So the whole-trace designs, which have the smallest total variance at
cycle 2, have the largest at cycle 3.

**The one-column attack at cycle 3 fails on every design.** Your template
attack (`cpa.py --model distance`, profile seed 31, attack seed 99) on the
cycle-3 traces reaches only chance after 400 000 traces, with or without
2000 pW noise:

| Design | Per-column success at 400k, no noise | With 2000 pW noise |
|---|---|---|
| Baseline | 0.262 | 0.260 |
| Security `var`, w = 1e-6 | 0.255 | 0.259 |
| Security whole | 0.258 | 0.254 |
| Security whole, w = 1e-6 | 0.247 | 0.241 |

(Chance is 0.25.) So the large per-column `var` at cycle 3 is not something a
one-column attacker can use, and the earlier reading of it as "easier to
attack than the baseline" does not hold for that attacker.

Why: rescoring cycle 3 with 32 keys instead of 8 (`--groups 8`) leaves `var`
about the same (signal-only design 7.07M pW², baseline 60.7k) but cuts the
`key` interaction about 4× (3.45M → 0.96M; baseline 33.4k → 8.3k) and the
nonce-only part about 10×. The cycle-3 signal depends on a column's nonce
bits together with other columns' key bits, which is what one round of mixing
produces: with few keys it looks like a per-column key interaction, and it
shrinks as more keys are averaged. A one-column profile cannot use it.

What remains established: the total data-dependent variance at cycle 3 is
2.8–27× the baseline's (table above), so the designs do leak more at cycle 3.
Whether an attacker can turn that into key recovery needs an attack that
models the columns the round-1 output combines (the three-column attack of
11.9, at cycle 3), which has not been run. Ankush has decided to leave cycle 3
out of the report for now.

**The common lesson of 11.3, 11.9 and 11.10.** The optimiser moves leakage to
wherever its cost does not look: into combinations of columns, and into the
next cycle. The fix is a cost summed over the cycles an attacker could stop
in, using whole-trace variance. It is a small extension of the existing code
(first result in about 1.5 hours, 2.5–3 hours with attacks), but not started:
the report comes first.

### 11.11 Where things stand (30 November)

**Report.** `report/main.tex` has not changed since the LiCSPA paragraph.
None of section 11 is in it. Ankush is reading the compiled PDF before
deciding the revision. Three places in the current text are now known to be
wrong or out of date:

- the abstract and conclusion state 15–34× without saying it holds only
  against a one-column attacker at cycle 2;
- Discussion, "Full-key recovery": the per-column figures "compare designs
  fairly", which the three-column attack (11.9) contradicts;
- Discussion, "Scope": says no TVLA and no multi-column attack were done;
  both now exist (11.5, 11.9).

**In the repository.** Everything above, including the area-regex fix, the
three-column attack (`eval/mc_attack.py`, `results/mc/`) and the cycle-3
analysis (`eval/quiet_cells.py`, `results/cycle3/`). Trace files are not
committed (`*.npz` is ignored); the READMEs give the commands to regenerate
them.

**Open questions for us both** (replacing 11.8):

1. Framing. Options: keep the 15–34× headline with one sentence on the
   three-column result; keep the report as it is and put the new findings
   in the limitations; or lead with the lesson that single-point
   optimisation displaces leakage. Your design is now at least as good as the
   whole-trace ones against every attack we ran at cycle 2 (2.3× against
   1.7× in the three-column attack), so it stays the main design either way.
2. Which findings go in: three-column attack, whole-trace cost, variance
   split, TVLA. Cycle 3 is out for now.
3. Do you agree to qualifying your 15–34× claim? It is your result, so the
   report should not change it without you.
4. The multi-cycle cost: after submission, or not at all?

### 11.12 The optimiser's 4096 nonces were too few

`SignalData` defaults to 8 keys × 4096 nonces (`eval/scoring.py:93`), and
every security run used that default. Unlike the attack profile (raised to
131 072 nonces after the 28× → 150× problem), it was never checked for
convergence. I reran your 300 ps security design (`var`, w = 0) with
32 768 training nonces, nothing else changed, and scored both designs on
new common held-out data that neither was trained on (seed 11, 8 keys ×
65 536 nonces, split estimator):

| Design | Leakage (nW) | `var` (pW²) | `key` (pW²) | `var` cut | `key` cut |
|---|---|---|---|---|---|
| Baseline (`leakage_300ps`) | 513.7 | 2 531 160 | 1 211 675 | – | – |
| Security, 4096 training nonces (reported) | 2190.2 | 100 695 | 70 299 | 25.1× | 17.2× |
| Security, 32 768 training nonces | 2154.5 | 58 935 | 43 065 | 42.9× | 28.1× |
| All SRAM (fails timing; floor) | 88.9 | 20 062 | 15 050 | | |

The new design meets timing (WNS +0.02 ps, hold +43.65 ps), leaks slightly
less, and has 1.71× less `var` and 1.63× less `key` than the reported one.
Flavours: SRAM 1423, RVT 1002, LVT 296, SLVT 319 (reported: 1289, 1199, 216,
336).

**Why.** At 4096 nonces each class mean averages about 1024 executions, and
the noise in it is of the order of the remaining signal. The optimiser
minimises the plain estimator, which noise biases upwards, and it fits that
noise. On its own training data the reported design scores 180.6k pW² plain
but only 29.1k split: about 150k of what the optimiser minimised was noise.
On fresh data the same design scores 100.7k, 3.5× worse than training. At
32 768 nonces the training-to-held-out gap falls to 1.46× (40.2k → 58.9k), so
32 768 may not be converged either.

**What it means.** The reported numbers stay correct for the designs as
built (held-out, unbiased), but the designs are under-optimised. Only 300 ps
with w = 0 was rerun: not the low-power variant, not 260 or 360 ps, and no
traces or attacks. For a one-column attack the traces needed scale roughly
with 1/signal, so a gain of up to about 1.7× in traces is plausible but not
measured. The run took 45 min in WSL, most of it building the data; redoing
all six designs with attacks is several hours. My suggestion for the report:
keep the reported numbers and state this as a limitation.

Files: `results/nonces/` (design and common scores; README has the commands).

**Update:** the design has since been attacked; see 11.18.

### 11.13 Tasks for you (Ayush)

Three tasks, in this order. Each writes to its own results folder, so none
collides with what Ankush is doing (the multi-cycle cost, in `eval/` and
`opt/`, and the attack on the 32 768-nonce design). Pull before you start and
before every commit, and keep commits small. Report back as new subsections
here (11.14 onwards).

**Task 1: review the three-column attack (`eval/mc_attack.py`, 11.9).**
Everything in 11.9 rests on code only Ankush's side has checked, and it is
built on your `cpa.py` distance attack, so you are the best reviewer. Worth
checking in particular:

- `learn_templates`: each profiling key's own mean is removed before the
  templates are averaged (otherwise the key-only leakage of the other
  columns swamps templates built from about 8 keys per hypothesis);
- `attack_key`: the centred, weighted distance is the same as your
  `distance_curve`, with 64 classes and 64 hypotheses per triple instead of
  4 and 4; hypotheses with an empty template entry are never chosen;
- `column_scores`: each column lies in 15 triples, and for each of its 4 key
  classes the best score among the 16 consistent hypotheses is added over
  those triples.

If you can, also reproduce the baseline row of `results/mc/mc_300ps.json`
(198 / 1013 / 3006 traces for 50 / 80 / 90%). The same seed gives the same
keys and nonces however many designs are in the file, so a baseline-only
trace file is enough (about 5 min, then about 60–70 min for the attack, most
of it profiling):

```
python3 eval/traces.py --assign results/vt/leakage_300ps.json --experiments 20 \
    --traces 400000 --seed 2026 --out results/raw/traces_base_300ps.npz
python3 eval/mc_attack.py results/raw/traces_base_300ps.npz --noise 0 \
    --json /tmp/mc_check.json
```

**Task 2: the three-column attack at cycle 3.** 11.10 shows the security
designs leak 2.8–27× more total variance one cycle later, and that your
one-column attack cannot use it. Whether the three-column attack can is the
open question. Ankush has sent you the cycle-3 trace file,
`traces_c3_300ps.npz` (332 MB), so there is no need to regenerate it. Check
that it arrived intact (`sha256sum traces_c3_300ps.npz` must print
`6b4c807288a459ed9f6e2bcb35a29df86f1f54d9ecf457ad4f3d0a687606a798`), put it in
`results/raw/` (git-ignored) and run the attack (about 80 min):

```
python3 eval/mc_attack.py results/raw/traces_c3_300ps.npz --noise 0 2000 \
    --json results/mc/mc_c3_300ps.json
```

For reference, the file was made with the command below (about 28 min). It
uses the same seed as the cycle-2 trace file of 11.4, so the keys and nonces
are identical and the two cycles can be compared execution by execution.

```
python3 eval/traces.py --assign results/vt/leakage_300ps.json \
    results/vt/security_var_300ps_lw1e-6.json results/vt/security_whole_300ps.json \
    results/vt/security_whole_300ps_lw1e-6.json --experiments 20 --traces 400000 \
    --seed 2026 --point secondary --out results/raw/traces_c3_300ps.npz
```

`mc_attack.py` takes the attack point from the trace file's settings. Its
cycle-3 path has never been run, so this is also its first test: the log
should say `attack point: secondary`. Save the console output next to the
JSON as `results/mc/mc_c3_300ps.txt` (`*.log` is git-ignored) and add a line
to `results/mc/README.md`. For comparison, at cycle 2 the same designs need
3006 / 6792 / 5176 / 5176 traces for 90% (11.9). On Ankush's laptop these runs
used Windows Python with OpenBLAS, which is much faster than the WSL NumPy.

**Task 3: let the evaluator stop in any cycle, then scan all cycles.**
`eval/netlist_eval.py` evaluates cycle 2 (`primary`) and cycle 3
(`secondary`) only. Proposed interface, which Ankush's multi-cycle cost will
be written against:

- `point` accepts a cycle number c, keeping `primary` = 2 and `secondary` = 3
  as aliases. At cycle c the flip-flops hold `init_states(...)[c - 2]` of
  `model/ascon_ref.py` (the state after c − 2 rounds), and the logic computes
  the next round. The valid range is 2 to 14: the stand-in described below
  found x0..x4 equal to `init_states[c - 2]` in every cycle 2–14, `busy` = 1
  and `done` = 0 in cycles 2–13, and `busy` = 0, `done` = 1 in cycle 14.
- `Core.run(..., point=c)` returns the states of cycle c, so that
  `scoring.py`, `traces.py`, `cpa.py` and `mc_attack.py`, which already pass
  `point` through, work at any cycle unchanged; their `--point` options need
  to accept a number.
- Extend the self-check to every cycle: x0..x4 equal `init_states[c - 2]`.

**Update (30 November): the scan has been done provisionally.** So as not to
wait, Ankush's side wrote a throw-away stand-in (in his scratch space, not in
the repository). It calls `Core`'s own internal helpers in the same order as
`Core.run`, gives exactly `Core.run`'s states at cycles 2 and 3, and was
checked against the golden model in every cycle. With it, the whole-trace
variance of six 300 ps designs in every cycle (held-out seed 7, 8 keys × 4096
nonces), as a ratio to the baseline in the same cycle:

| Cycle | Baseline (pW²) | `var` | `var`, w = 1e-6 | whole | whole, w = 1e-6 | `var`, 32 768 nonces (11.12) |
|---|---|---|---|---|---|---|
| 2 | 3.74M | 0.86 | 0.82 | 0.49 | 0.44 | 1.28 |
| 3 | 5.36M | 29.3 | 2.70 | 26.7 | 5.00 | 24.0 |
| 4–14 | 5.23–5.37M | 28.5–30.0 | 2.73–2.83 | 26.2–27.7 | 5.02–5.18 | 23.4–24.5 |

After round 1 every cycle looks the same: cycles 4 to 14 match cycle 3 within
a few per cent. So cycle 3 stands for all twelve later cycles, and every
security design leaks more than the baseline in 12 of the 13 cycles an
attacker can stop in (the 32 768-nonce design in all 13). A cost over cycles
2 and 3 therefore covers every cycle, and that is what Ankush is running now.

What remains of this task: the interface above, properly in
`netlist_eval.py`, and a cross-check: rerun the whole-trace variance per
cycle with your code (per-column scores are optional) and compare it with the
table. Put the results and commands in `results/cycles/` with a README. Once
they agree, the stand-in is deleted. Ankush can send it to you as a
reference.

Please answer the open questions in 11.11 and check 11.12 (it concerns your
design) when you have time; they are not tasks in the code sense.

### 11.14 A cost over cycles 2 and 3: below the baseline in every cycle

**The code** (uncommitted until its runs and attacks finish).
`eval/wholevar.py` gains `WholeData(..., cycle=2 or 3)` and
`MultiCycleCost`: the whole-trace variance summed over several cycles, built
from the same keys and nonces in each. Every cycle is in raw pW² with one
shared scale (the all-RVT variance at cycle 2), so a pW² counts the same in
every cycle; the optional leakage term is counted once. The driver
`eval/run_multicycle_assign.py` is `run_wholevar_assign.py` with
`--cycles 2 3`; it scores the held-out data at every cycle and reports the
held-out/training ratio, so overfitting (11.12) shows at once. Checks: the
cycle-2 data is identical to before; a one-cycle `MultiCycleCost` equals
`WholeVarCost`; over 200 random swaps the incremental delta matches
recomputation to 7 × 10⁻¹³.

**The results at 300 ps** (held-out seed 7; both meet timing: w = 0 WNS
+0.03 ps, hold +36.83 ps; w = 1e-6 WNS +0.01 ps, hold +51.53 ps; about 9 min
each in WSL). Whole-trace variance, ratio to the baseline in the same cycle:

| Design | Leakage (nW) | Cycle 2 | Cycle 3 |
|---|---|---|---|
| Baseline | 514 | 3.74M pW² | 5.36M pW² |
| **Multi-cycle, w = 0** | **997** | **1.95M (0.52)** | **2.75M (0.51)** |
| **Multi-cycle, w = 1e-6** | **782** | **2.01M (0.54)** | **2.81M (0.52)** |
| Security `var` | 2190 | 3.20M (0.86) | 156.9M (29.3) |
| Security `var`, w = 1e-6 | 726 | 3.06M (0.82) | 14.5M (2.70) |
| Security whole | 1992 | 1.85M (0.49) | 143.1M (26.7) |
| Security whole, w = 1e-6 | 742 | 1.66M (0.44) | 26.8M (5.00) |

- They are the first security designs below the baseline in both cycles, by
  about 1.9× in each. At cycle 2 the w = 0 design is almost as good as the
  single-cycle whole-trace design (1.95M against 1.85M), so covering cycle 3
  cost little.
- With the stand-in of task 3, both are 0.51–0.54 of the baseline in
  **every cycle from 2 to 14**: optimising cycles 2 and 3 did not push
  leakage into any later cycle.
- Fewer fast cells (w = 0: SRAM 1286, RVT 1338, LVT 234, SLVT 182; w = 1e-6:
  1331, 1322, 258, 129; your `var` design has 336 SLVT). The w = 0 design
  leaks about half as much as the earlier w = 0 security designs (997 nW
  against about 2000); the low-power one costs 1.52× the baseline's power
  for nearly the same gain.
- No overfitting: held-out is 1.03–1.08× the training value.
- Their per-column `var` at cycle 2 is 0.86–1.04M pW² (2.4–3.0× below the
  baseline), so against your one-column attack they should be much weaker
  than your design; that is the price of not moving leakage elsewhere.

About 2× is what total variance allows at this period: timing needs fast
cells somewhere, and they leak in every cycle. The difference from the
earlier designs is that the 2× is real in every cycle instead of 26× in one
cycle and up to 29× worse in the other twelve.

**The attacks** (20 keys × 400 000 traces, seed 2026, as in 11.9 and 11.16;
traces to 50 / 80 / 90 % column success; ratio to the baseline in brackets):

| Attack | Noise (pW) | Baseline | Multi-cycle, w = 0 | Multi-cycle, w = 1e-6 |
|---|---|---|---|---|
| One-column, cycle 2 | 0 | 198 / 2291 / 6792 | 260 / 5176 / 20139 (1.3 / 2.3 / 3.0) | 341 / 5176 / 34677 (1.7 / 2.3 / 5.1) |
| | 2000 | 448 / 3944 / 11696 | 772 / 15347 / 59710 (1.7 / 3.9 / 5.1) | 1013 / 20139 / 59710 (2.3 / 5.1 / 5.1) |
| Three-column, cycle 2 | 0 | 198 / 1013 / 3006 | 198 / 1745 / 3944 (1.0 / 1.7 / 1.3) | 198 / 1745 / 3944 (1.0 / 1.7 / 1.3) |
| | 2000 | 341 / 2291 / 5176 | 448 / 5176 / 11696 (1.3 / 2.3 / 2.3) | 588 / 5176 / 11696 (1.7 / 2.3 / 2.3) |
| Three-column, cycle 3 | 0 | 1745 / 6792 / 20139 | 2291 / 34677 / >400k (1.3 / 5.1 / >19) | 2291 / 15347 / >400k (1.3 / 2.3 / >19) |
| | 2000 | 3006 / 15347 / 34677 | 6792 / 59710 / >400k (2.3 / 3.9 / >11) | 5176 / 45503 / >400k (1.7 / 3.0 / >11) |

Column success at 400 000 traces, three-column attack: cycle 2 1.000 and
0.998, cycle 3 0.855 and 0.878 (baseline 0.998 and 0.950). Full key from the
cycle-2 three-column attack: baseline 18/20, w = 0 20/20, w = 1e-6 17/20.
Checks: the baseline rows equal 11.9's at cycle 2 and Ayush's 11.16 at cycle
3, to every digit; the baseline's spread within a key (1974.78 pW at cycle 2,
2304.18 pW at cycle 3) matches √3.74M and √5.36M above.

**Reading, together with 11.16:**

- **Against the attacks we have, the multi-cycle designs bought nothing.**
  For every design the attacker's best cycle is 2 (11.16), and there the
  multi-cycle designs are the weakest security designs against the
  three-column attack: 3944 traces to 90 % against 5176 for the whole
  designs and 6792 for your `var`, w = 1e-6 (noise 0; with 2000 pW, 11 696
  against 15 347). The cycle-3 weakness they were built to remove is one
  this attack cannot use: it fails on the earlier designs at cycle 3
  (11.16).
- **What they do buy** is that no cycle is worse than the baseline in total
  variance. That matters against an attacker we have not built (11.16's
  last point: a larger profile, templates over more columns, a model of
  round 2) and against a TVLA test, which would flag the earlier designs
  at cycles 3–14.
- At cycle 3 their column success stops at 0.86–0.88, the same plateau as
  in 11.16 but higher (the earlier designs stop at 0.47–0.59), because they
  have fewer fast cells in the round-2 logic.
- 2× less total variance gave at most 2.3× more traces against the
  three-column attack at cycle 2, and none at 50 % without noise: total
  variance is a weak predictor of this attack's cost.

Runs and outputs (Ankush's scratch, to be copied into `results/`): the two
design JSONs, `cpa_c2`, `mc_c2`, `mc_c3` (.json and .txt). About 2.5 hours
in all; each template profile took 36 minutes.

### 11.15 Review of the three-column attack (Ayush)

`eval/mc_attack.py` reviewed line by line against `eval/cpa.py`.

- `learn_templates` is correct. Each profiling key's own mean is removed
  before the sums (`L -= L.mean(axis=1, keepdims=True)`). Removing a
  constant per key shifts a template row by the same amount for every
  class, and both template rows and observations are centred over the
  classes, so the removal only takes noise out. Hypothesis and class are
  packed the same way (`c0·16 + c1·4 + c2`, first column of the triple in the
  top bits), and the `np.repeat(L, NT)` weights line up with the flattened
  `(n, 320)` class array.
- `attack_key` is the same distance as `distance_curve`: observed class means
  centred with the class weights, template rows centred without them,
  Σ_c w_c (obs − pred)², empty classes weighted 0. Rows with any empty template
  entry score −∞ and are never chosen.
- `column_scores` is correct. Each column lies in 15 triples (5 words × 3
  positions), and `_POS_KC` selects the 16 hypotheses consistent with a key
  class at that position. Within one key all triples are scored on the same
  traces, so the distances share one noise scale and their sum behaves like
  a sum of log-likelihoods (a max-marginal approximation).

Two observations:

1. `results/mc/mc_300ps.txt` says empty entries "score as 0", while the code
   in the repository never chooses them. The reproduction below gives
   identical numbers with the current code, so only the message's wording
   was old; the current code prints "hypotheses that need them are never
   chosen".
2. With 512 random profiling keys, each (triple, hypothesis) gets about 8
   keys. 8 pairs get none (the "8 of 20480" rows) and roughly 4% get three or
   fewer. Their templates are noisier, which makes those hypotheses lose more
   often when they are the true one, most of all for low-signal designs.
   This is consistent with the half-profile check moving the `var` design
   but not the baseline, and supports reading 2.3× as an upper estimate.

**Reproduction** (baseline only, same seeds, WSL Python 3.10, NumPy 1.21 with
OpenBLAS; console output in `results/mc/mc_check_base_300ps.txt`, 40 min for
the attack). Every number equals the committed baseline row: per-column /
triple / key success 0.998 / 0.938 / 0.900, N@50/80/90 = 198 / 1013 / 3006,
90% intervals [151, 198], [1013, 1330], [2291, 3006]. The profile summary is
also the same (512 of 1 310 720 template entries empty, median 4070
executions, 8 of 20 480 incomplete rows). So the attack is deterministic
across machines and NumPy builds (Windows NumPy 2.4 against WSL NumPy 1.21),
and the 11.9 results stand.

### 11.16 Three-column attack at cycle 3 (Ayush)

Run on Ankush's `traces_c3_300ps.npz` (sha256 checked; key 0's first 8192
traces also recomputed independently, zero difference) with the command of
11.13, task 2 (127 min in WSL). Output in `results/mc/mc_c3_300ps.json` and
`.txt`. The log reads `attack point: secondary (cycle 3)`, so the cycle-3
path works. The profile summary is the same as at cycle 2 (512 empty entries,
8 incomplete rows), as it should be, since it depends only on the profiling
keys and nonces.

Traces for per-column success at cycle 3, 300 ps, with cycle 2 (11.9) for
comparison. "Col SR" is per-column success at 400 000 traces (chance 0.25):

| Design | Col SR, cycle 2 | Col SR, cycle 3 | 50% | 80% | 90% | 90%, cycle 2 |
|---|---|---|---|---|---|---|
| Baseline | 0.998 | 0.950 | 1745 | 6792 | 20 139 | 3006 |
| Security `var`, w = 1e-6 | 0.993 | 0.465 | >400k | >400k | >400k | 6792 |
| Security whole | 1.000 | 0.593 | 5176 | >400k | >400k | 5176 |
| Security whole, w = 1e-6 | 0.980 | 0.576 | 1013 | >400k | >400k | 5176 |

90% intervals at cycle 3: baseline [1745, 1745] / [6792, 6792] /
[15 347, 20 139]; whole [3006, 6792] at 50%; whole w = 1e-6 [1013, 1745] at
50%; everything else >400k.

With 2000 pW noise: baseline 3006 / 15 347 / 34 677 (col SR 0.950); the
security designs are unchanged (col SR 0.466 / 0.595 / 0.570, the same
N@50 and >400k above it).

Reading:

- **The three-column attack does not break any security design at cycle 3
  within 400 000 traces**, although they have 5–29× the baseline's total
  variance there (11.17). Per-column success stops at 0.47–0.59 and does not
  rise with more traces. So the extra variance at cycle 3 is not of a form
  this attack can use, just as the one-column attack could not use it (11.10).
- **The plateau points to template error, not to noise.** A noise limit
  would fall with more traces; a plateau means the templates disagree
  systematically with the attacked keys. At cycle 3 the logic computes
  round 2, whose leakage depends on many more columns than the triple, so
  it varies from key to key in ways a per-triple template averaged over
  512 keys does not capture. The bigger that part (the security designs
  have most of their fast cells there), the lower the plateau. The baseline
  shows the same effect, much weaker: 0.950 instead of 0.998.
- **2000 pW noise hardly matters for the security designs**: their own
  algorithmic noise is already 3800–12 000 pW (the square root of the
  whole-trace variance), against about 2300 pW for the baseline.
- **For the attacker, cycle 2 is still the better cycle for every design.**
  The baseline is itself 6.7× harder at cycle 3 (20 139 against 3006). An
  attacker who chooses the cycle therefore gets 3006 on the baseline and
  5176–6792 on the security designs, both at cycle 2, so the 1.7–2.3× of
  11.9 is the overall result against this attacker.
- **This is not a proof of security at cycle 3.** It shows that this
  attack, with this profile, fails. A larger profile, templates conditioned
  on more columns, or a model of the round-2 logic could do better, and the
  total variance is what a TVLA test (`eval/tvla.py`) would flag. The
  multi-cycle designs of 11.14 remove that question by being below the
  baseline in every cycle.

### 11.17 Any-cycle evaluator, and the cross-check of the cycle scan (Ayush)

**Interface, in `eval/netlist_eval.py`.** `point` accepts a cycle number
c = 2..14, with `primary` = 2 and `secondary` = 3 as aliases
(`netlist_eval.cycle_of`; `point_arg` for argparse). `Core.run(...,
point=c)` returns cycle c's states in `run.states` and its nets in
`run.nets`; `secondary=True` still adds the following cycle in
`run.nets_next`, so `quiet_cells.py` works unchanged. `scoring.py` and
`traces.py` accept `--point c`; `cpa.py` and `mc_attack.py` take the point
from the trace file, and `mc_attack.py` now logs it as `attack point:
secondary (cycle 3)`. All random draws happen before the first cycle, so for
`primary` and `secondary` the new code gives bit-identical scores and traces
to the old code (checked on the same machine). It also reproduces
`results/cycle3/scores_c2.json` and `scores_c3.json` to within 1.4·10⁻⁶
relative (different NumPy builds).

**Valid range, from `rtl/ascon_core.v`, and the self-check.** On the `start`
edge `round` ← 0 and `running` ← 1. In cycles 2–13 `round` = c − 2,
`busy` = 1, `done` = 0. At the end of cycle 13 (`last`) `running` ← 0 and
`done` ← 1, so cycle 14 holds `init_states[12]` with `busy` = 0, `done` = 1.
From cycle 15 the free-running register applies a round with the constant
`{~12, 12}` = 0x3c, which the model does not describe. `python3
eval/netlist_eval.py` now checks x0..x4, `busy` and `done` in every cycle
2–14, and all pass. This agrees with the stand-in.

**Cross-check of the provisional scan** (`eval/cycle_scan.py`,
`results/cycles/`). The whole-trace variance per cycle is computed exactly
as `eval/wholevar.py` defines it (8 random keys × 4096 nonces, seed 7,
unbiased variance per key, mean over keys), with the same keys, nonces and
simulation seeds as `WholeData`, which it reproduces exactly at cycle 2
(3 736 748 and 3 203 814 pW² for the baseline and `var`). The function
lives in `cycle_scan.py`, so `wholevar.py` is untouched. Result, as a ratio
to the baseline in the same cycle:

| Cycle | Baseline (pW²) | `var` | `var`, w = 1e-6 | whole | whole, w = 1e-6 | `var`, 32 768 nonces |
|---|---|---|---|---|---|---|
| 2 | 3.74M | 0.86 | 0.82 | 0.49 | 0.44 | 1.28 |
| 3 | 5.36M | 29.27 | 2.70 | 26.71 | 5.00 | 23.99 |
| 4–14 | 5.23–5.37M | 28.54–30.01 | 2.73–2.83 | 26.23–27.66 | 5.02–5.18 | 23.41–24.54 |

This agrees with the provisional table in 11.13 to every digit it prints,
so the stand-in can be deleted. The full per-cycle table is in
`results/cycles/scan_300ps.md` (run on Ayush's laptop, 291 s; the same
numbers as a run on a different machine and NumPy build).

The scan also gives the per-column scores in every cycle. The security
designs' per-column `var` peaks at cycle 3 (0.55–8.4 M pW²). From cycle 4
on it scatters around zero in both signs, within the estimation noise
(which grows with the trace variance), for every design. So the cycles
differ in how a one-column attacker sees them (cycle 3 is the worst, later
cycles show nothing), but not in total variance: after round 1 every cycle
looks the same, and a cost over cycles 2 and 3 covers all thirteen.

### 11.18 The 32 768-nonce design under attack

Traces and attacks at cycle 2 for the baseline, your reported `var`
design (4096 training nonces, w = 0) and the 32 768-nonce one. Settings as
in `results/mc/` (20 keys × 400 000 traces, seed 2026), so the baseline rows
equal `results/mc/mc_300ps.txt`. Files: `results/nonces/`
(`traces_n32k_300ps.txt`, `cpa_n32k_300ps`, `mc_n32k_300ps`; the README has
the commands). Traces for 50 / 80 / 90 % per-column success, no noise:

| Design | Leakage (nW) | One-column | Three-column | Full keys at 400k (three-column) |
|---|---|---|---|---|
| Baseline | 514 | 198 / 2291 / 6792 | 198 / 1013 / 3006 | 18/20 |
| `var`, 4096 nonces | 2190 | 3944 / 59 710 / >400k | 448 / 2291 / 5176 | 16/20 |
| `var`, 32 768 nonces | 2155 | 8913 / >400k / >400k | 341 / 1330 / 2291 | 20/20 |

Training on more nonces does what 11.12 predicted against the one-column
attack: 45× the baseline at 50 %, against 20×. But the three-column attack
breaks it **faster than the baseline** at 90 % (2291 against 3006). Its
whole-trace variance is 1.28× the baseline's at cycle 2 and 23–25× in
cycles 3–14 (11.17). Pushing the per-column signal lower pushed more leakage
into the structure it does not measure. In the report this is a limitation,
not a design.

### 11.19 Your `key` design under attack

`results/vt/security_key_300ps.json` (commit fe41722) attacked at cycles 2
and 3, plus a cycle scan. Files: `results/key/`, README with commands; all
baseline rows equal the committed ones to every digit.

| Attack | `key` design | Ratio to baseline |
|---|---|---|
| One-column, cycle 2 | 11 696 / >400k / >400k | 59× at 50 % (best of all designs) |
| Three-column, cycle 2 | 448 / 2291 / 5176 | 2.3 / 2.3 / 1.7× |
| Three-column, cycle 2, 2000 pW | 1013 / 5176 / 11 696 | 3.0 / 2.3 / 2.3× |
| Three-column, cycle 3 | fails: column success stops at 0.67 | – |

Leakage 2140 nW (4.2× the baseline); SRAM 1370, RVT 1049, LVT 266, SLVT
355. Whole-trace variance 1.05× the baseline's at cycle 2 and 25.0–26.4× in
cycles 3–14: it hides the per-column signal without removing any leakage,
and it displaces into later cycles as much as `var` (w = 0) does. Against
the three-column attack it is no better than your `var` low-power design.

### 11.20 Why `var` low power beats the lower-variance designs

The puzzle: the whole-trace and multi-cycle designs have less total
variance than `var` low power (1.7–2.0M against 3.06M pW² at cycle 2), yet
the three-column attack needs fewer traces on them (3944–5176 against 6792
to 90 %). A separate analysis (Ankush's side, scripts in scratch) found:

- **The attack's noise is the whole within-key variance V.** The residual
  after a triple's class means is at least 0.97 V for every design. The
  whole-trace and multi-cycle costs cut V about 2×, so they cut the
  attacker's noise as much as its signal.
- **The attack discards much of `var`'s evidence.** For each column the
  attack takes the best of the 16 hypotheses consistent with a column
  class, i.e. it lets the other two columns' key bits float. In the `var`
  designs a hypothesis with wrong partner bits fits almost as well: a
  median 42 % of the column evidence survives that maximum, against 87–93 %
  for the whole-trace and multi-cycle designs and 95 % for the baseline.
  With partner bits fixed at the truth, `var` low power carries *more*
  column evidence than the whole-trace designs.
- **A column-level SNR predicts the attack.** It is the evidence per
  column, summed over its 15 triples with partner bits free and with the
  noise correlation between triples, over V. It ranks all eight 300 ps
  designs as the attack does (Spearman ρ = −0.97). In a Gaussian model it
  predicts N90 exactly for five and within one or two grid steps for the
  other three. Per-triple key-dependent SNR ranks them wrongly (ρ = +0.25),
  and so does total variance.
- **Profile size is not the reason. This corrects my reading of the
  half-profile check in 11.15.** We profiled with 256 keys (two halves),
  512 keys (two seeds) and 1024 keys. Every design gains only 0.01–0.02
  column success, by similar amounts. At 1024 keys, 90 % needs 2291
  (baseline), 3006 (multi-cycle) and 6792 (`var` low power): 3.0× the
  baseline, not lower. The 8913 at half profile was a 0.014 shift across a
  flat 0.9 line. Ratios at 90 % carry about one grid step (1.31×) of
  profile-to-profile noise, so 1.3× against 1.7× differences between
  designs are not significant.

What it means: `var` low power's 2.3–3.0× against this attack is real and
stable, but it comes from the way this attack combines evidence. An attacker
that decodes columns jointly, for example by fixing the most confident
columns first, could likely use the 58 % it now throws away. It is the same
pattern as before: each cost resists the attack that matches its blind
spot. A cost aimed at this attack would minimise the column-level SNR, but
that would be one more round of the same race; we have not built it.

The 1024-key and analysis outputs are in the analysing session's scratch,
not in `results/`.

### 11.21 The report (30 November, night)

- **Deadline:** report and presentation are both due **1 December**.
- **Report:** revised and pushed (`0dfbb51`; compiled PDF `report/main.pdf`
  in `852386f`). Framing: it leads with the 2.3× against the three-column
  attack, gives 15–34× as the one-column result `var` was built for, and
  closes on the lesson that each cost moves leakage to where it does not
  look. In: whole-trace, multi-cycle and `key` costs, TVLA, the later-cycle
  displacement (new Fig. 4), and the 32 768-nonce result as a limitation.
  Within 6 pages plus 1 of references.
- **Being corrected now:**
  - the text still calls 2.3× an upper estimate (wrong, see 11.20);
  - it says "why is an open question" (now answered);
  - it gives multi-cycle's 1.3× without saying that it is one grid step.
- **Please read the report and agree or object before submission.** It
  qualifies your 15–34× headline. Check in particular your contributions
  line: it credits you with the reference model review, the netlist
  evaluator, signal scoring with the `var` and `key` costs, LiCSPA, traces
  and attacks, the any-cycle evaluator and the figures.
- **AI Usage Statement (mandatory in this course):** the report names Claude
  Code (Anthropic) for code, experiments, reference checks and drafting. If
  you used other AI tools, tell Ankush so they can be listed.
- **Presentation:** at most 10 slides plus 1 title slide, in the course's
  order:
  - title;
  - motivation and background (2);
  - literature survey (1);
  - proposed design (2);
  - implementation and simulation results (2);
  - novelty claims and improvements over the state of the art (1);
  - conclusion and future work (1);
  - acknowledgement, AI disclosure and simulation tools (1).
