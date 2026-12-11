# DR-026: Proposed ADC pin windows and device model limits

- **Status**: proposed. Ratification is the operator's approval of the PR
  that carries this record. That approval must explicitly adopt the
  proposed limits after EE and market review.
- **Date**: 2026-11-13
- **Decided by**: Builder agent, issue #834 (scope: state the block's
  absolute limits from PDK-published device bounds, or name the gap)
- **Supersedes**: none
- **Superseded by**: (none while this record stands)
- **Related**: #834 (this decision), #121 (the `rules-4.html`
  reconciliation pass that surfaced the gap),
  [#836](https://github.com/2AMLogic/sky130-sar-adc/issues/836) part (b)
  (padframe overvoltage protection — an operator decision that consumes
  this record's external drive windows as an input),
  [DR-001](DR-001-supply-flavor-scope.md) (the ratified 1.8 V core flavour
  these bounds are read for), [DR-003](DR-003-numeric-spec-derivation.md)
  (the ratified `V_REF`, LSB and PVT corner set),
  [DR-010](DR-010-digital-supply-domain-partition.md) (the `VDD`/`GND` vs
  `VPWR`/`VGND` domain split this record's pin classes follow).
  **PDK pin**: `sim/pdk.json`, open_pdks
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, variant `sky130A`.
  **Where the requirement is graded**: `docs/chipalooza/challenge-4-proposal.md`
  §2.2.2 (content-list reconciliation) and §7 item 12(a).

## Context

`https://opencircuitdesign.com/chipalooza/rules-4.html` (published
2026-11-09, fetched 2026-11-13, sha256
`120db18a0d7781d7c94680888f79e2158e67327bd90b0c6fbe4ee6f6ddc8b4fb`) item 4
requires a proposal to state "absolute limits", and separately requires
conformance to "all requirements of the Sky130 process (i.e., DRC, voltage
limits, etc.)". This repository had never stated any: before this record,
neither `spec/target-spec.md` nor `docs/chipalooza/challenge-4-proposal.md`
contained the string "absolute limits", and no decision record bounded a
pin. The ±10 % supply span DR-003 ratified (1.62 / 1.80 / 1.98 V) is a
**verification grid** — the points the corner runner sweeps — and using it as
a limit would be an interpretation this repo has never made.

**What the pinned PDK install does and does not carry — verified, not
assumed.** Every command below runs against the whole installed `sky130A`
variant (open_pdks `f6eeac7d`), and each comment is that command's actual
output on this host:

```
cd "$PDK_ROOT/$PDK"                                       # ~/.ciel/sky130A here
grep -rIl -i -E 'absolute max|absolute limit|maximum rating|damage threshold' .    # 0 files
grep -rIl -i -E 'operating voltage' .                                             # 0 files
find . -type f \( -name '*.md' -o -name '*.rst' -o -name '*.txt' -o \
                 -name 'README*' \) | wc -l                                       # 17
```

**Both greps return nothing**, over every file in the installed variant. (An
earlier draft also printed the total file count, `find . -type f | wc -l`; it
is dropped because it did not reproduce — a re-run at the same
pin printed 8374 against the 8380 first recorded, and the cause of the difference was not
established. The claim rests on the two greps, which do reproduce.) The last command is
there to say what the tree *does* hold, because the first draft of this
record claimed it held "no prose documentation at all" and that was wrong:
there are 17 README/`.txt` files, all tool-usage notes for the bundled
xschem, KLayout and magic setups and the ngspice test harness. None states a
device limit — they are inside the tree the two greps already swept, and a
further `grep -i -E 'volt|rating|breakdown'` over just those 17 returns two
hits, one about xschem's voltage *sources* and one naming a comparator
testbench. The installed tree is models, decks, abstracts, libraries and
tool notes, and it publishes no device rating anywhere.

So acceptance criterion 1 of #834 — "cited by path/file" — is **not
satisfiable from the installed tree alone**, and this record cites the
SkyWater PDK's own published documentation for the device bounds, with the
installed tree used to corroborate where it can.

**The one source that does publish device bounds**, and the exact words it
uses:

- SkyWater SKY130 PDK documentation, *Device Details*,
  `https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html`
  — fetched 2026-11-13, sha256
  `0a7ec55952b9d164421ece31221ce05727db96c1a4e34de0abb77ad6bea6c959`.
  Its reST source, which is the stabler citation of the same content,
  `https://skywater-pdk.readthedocs.io/en/main/_sources/rules/device-details.rst.txt`
  — fetched 2026-11-13, sha256
  `506021827f52b26673daf8b580f8d79d408724af3138a65695bde86e5c1c6e49`.
  Both hashes re-fetched and confirmed byte-stable within the same session.

**Scope of the device limits.** SkyWater gives the core-FET terminal-pair
and MiM plate-to-plate spans used here under the heading **"Operating
Voltages where SPICE models are valid"**. The 1.95 V and 5.0 V ceilings
describe model validity. The same page also lists junction parameters such
as BVN (N+ diode breakdown). Neither the model spans nor the diode
parameters establish an absolute-maximum rating for this ADC or its pins.
[SkyWater diode table](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html#diodes)

**Which device entries are relevant is counted from the netlist, not
assumed.** The regenerated top-level netlist `design/sar_adc_top.spice`
instantiates exactly three PDK primitives — `sky130_fd_pr__pfet_01v8` (37
instance lines), `sky130_fd_pr__nfet_01v8` (36) and
`sky130_fd_pr__cap_mim_m3_1` (28) — with no other `sky130_fd_pr__` mention
of any kind in the file, plus `sky130_fd_sc_hd` standard cells, which are
themselves built from 1.8 V core FETs: `nfet_01v8`, the high-threshold
`pfet_01v8_hvt`, and — inside `sky130_fd_sc_hd__dfrtp_1` — a third model,
`sky130_fd_pr__special_nfet_01v8` (see the sweep below). The `hvt` variant is the one the
`inv_1` cell instantiated as `xinv_clkcap` uses
(`$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`,
`.subckt sky130_fd_sc_hd__inv_1`: `X1 … sky130_fd_pr__pfet_01v8_hvt`). The
cited page's `pfet_01v8_hvt` entry publishes the same three bounds as
`pfet_01v8` (`V_DS` = 0 to −1.95 V; `V_GS` = 0 to −1.95 V; `V_BS` = −0.1 to
+1.95 V, re-read from the same reST source, sha256 above), so the `VPWR`
number is unchanged; only the device inventory was incomplete. **Cell-device sweep (measured, not assumed).** Devices inside each of the 10
`sky130_fd_sc_hd` cell types the netlist instantiates (`and2_1`, `and2b_1`,
`dfrtp_1`, `inv_1`, `mux2_1`, `or2_1`, `or3_1`, `or4_1`, `xnor2_1`,
`xor2_1`), counted from `.subckt` bodies in the pinned
`sky130_fd_sc_hd.spice`, show `nfet_01v8`, `pfet_01v8_hvt` **and
`special_nfet_01v8`** (4 in `dfrtp_1`). `design/sar_adc_top.spice`
instantiates `dfrtp_1` 21 times, so **84 `special_nfet_01v8` devices** sit on
`VPWR`. No plain `pfet_01v8` appears in the union. The cited Device Details page gives **no
model-specific bound** for `special_nfet_01v8`: a case-insensitive search of
both cited files (sha256 above) for that model name returns zero matches.
The `VPWR` row states the rail-span ceiling needed for a rail-to-rail clock
to satisfy the input NFET and HVT PFET gate–source checks below. Open item 8
covers the missing model span for the 84 special NFETs. A fourth primitive,
`sky130_fd_pr__res_generic_po`, exists in this repository but **not in the
ADC**: its two instances are in `design/smoke_test.sch`, a harness smoke
test. It is carried in this record's open items for completeness, not
because the converter depends on it.

Verbatim from the cited source:

| Device | Published bound |
|---|---|
| `sky130_fd_pr__nfet_01v8` | `V_DS` = 0 to 1.95 V; `V_GS` = 0 to 1.95 V; `V_BS` = +0.3 to −1.95 V |
| `sky130_fd_pr__pfet_01v8` | `V_DS` = 0 to −1.95 V; `V_GS` = 0 to −1.95 V; `V_BS` = −0.1 to +1.95 V |
| `sky130_fd_pr__pfet_01v8_hvt` (used by `sky130_fd_sc_hd__inv_1`) | identical to `pfet_01v8`: `V_DS` = 0 to −1.95 V; `V_GS` = 0 to −1.95 V; `V_BS` = −0.1 to +1.95 V |
| MiM capacitors (cells `sky130_fd_pr__cap_mim_m3__base` / `..._m4__base`) | `\|V_c0 − V_c1\|` = 0 to 5.0 V |
| Generic resistors (incl. `sky130_fd_pr__res_generic_po`) | **no operating-voltage line is published** |

**Corroboration from inside the pinned install**, for the 1.95 V figure
only: the `sky130_fd_sc_hd` Liberty set shipped at this pin is characterized
over `1v28 … 1v95` and `n40C / 025C / 100C`
(`ls "$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lib/"`). Its top voltage
corner is **1.95 V**, the same number, reached independently. This is a
*characterization* envelope, a third kind of bound again — not validity, not
damage — and it is cited here only because it agrees.

**The `cap_mim_m3_1` mapping is a mapping, not a string match.** The
documentation entry names the cells `sky130_fd_pr__cap_mim_m3__base` /
`sky130_fd_pr__cap_mim_m4__base` and describes the two constructions "CAPM
over Metal-3" and "CAP2M over Metal-4". The subcircuit this design
instantiates, `sky130_fd_pr__cap_mim_m3_1`
(`$PDK_ROOT/$PDK/libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice`),
is the sized CAPM-over-Metal-3 variant — its own parameters (`camimc`,
`cpmimc`, `rm3`, `rcvia3`) identify it as that construction. The 5.0 V bound
applies across the two terminals of every instance of that primitive.

The [ADC netlist](../../design/sar_adc_top.spice) contains 28 MiM instance
lines, counted before applying the parallel multipliers. Evaluate the
voltage difference using both plates at the same instant.

| Instance lines | Plates to compare |
|---|---|
| 20 in `cdac_array` | On each half, `TOP_P` or `TOP_N` against the nine switched bit bottom plates and the termination plate at `VREFN`. |
| 4 in `sampling_frontend` | For `XCboot_p` use `BOOST_P − BSBOT_P`, and for `XCboot_n` use `BOOST_N − BSBOT_N`. Each `XCsamp_p/n` spans `TOP` to `BPREF` on its half. |
| 4 at top level | `XChoff_p/n` spans `BOT_OFF_P/N` to the corresponding `TOP_P/N`. `XCdecap_a` spans `GND` to `VDD` and `XCdecap_d` spans `VGND` to `VPWR`. |

## Decision

Use each pin's own domain return (`GND` for analog, `VGND` for digital,
per DR-010). Check signal voltages against the receiving domain's instantaneous
rails and any pin-specific constraints below. Row 14's ±15 mV historical
allocation is informational. Joint qualification of die-return motion and the
pin windows on the current design is **open**.

| Pin / quantity | Limit | Kind of limit | Sourced from |
|---|---|---|---|
| `VDD` (analog supply) | 0 to **1.95 V** above `GND` | Local supply span. A digital low at `VGND` also requires `VDD − VGND ≤ 1.95 V`. | Apply the [receiver intervals](#cross-domain-receiver-checks) to actual low and high levels in both directions. |
| `VPWR` (digital supply) | 0 to **1.95 V** above `VGND` (necessary receiver bound; the maximum supported span of the assembled digital rail is open and may be lower) | Local span for rail-to-rail clock drive at flip-flop X17/X18. A digital high at `VPWR` also requires `VPWR − GND ≤ 1.95 V` at the analog receiver. | Apply the [receiver intervals](#cross-domain-receiver-checks) to actual low and high levels in both directions. The limiting span for the 84 special NFETs remains open (item 8). |
| 3a. `VINP`, `VINN` (analog inputs) | 0 to **1.95 V** above `GND`, never above `VDD` | Chosen body–source drive window. Full-cycle sampling and hold qualification is open. | Pin-connected NFET and PFET switches on each input (below). Open item 6 covers internal bootstrap stress. |
| 3b. `VCM` (common-mode input) | 0 to **1.95 V** above `GND`, never above `VDD` | Chosen body–source drive window. Full-cycle common-mode qualification is open. | Eight pin-connected FETs in four switch pairs at `BOT_OFF_P`, `BOT_OFF_N`, `BPREF_P` and `BPREF_N` (below). |
| `VREFP`, `VREFN` (reference inputs) | 0 to **1.95 V** above `GND`, never above `VDD`. At the fixed-gate PFET, keep `0 ≤ VREFP − VGND ≤ 1.95 V`. | Chosen drive window. Check switch bias at both select levels and through transitions (items 6–7). | CDAC switch pairs and offset PFETs (below). The MiM row covers the plate differential for every capacitor. Item 9 gives the isolated CDAC termination result. |
| `CLK`, `RST_B` (digital inputs) | Between `VGND` and `VPWR`, at most **1.95 V** above `VGND` | Chosen drive window for the rail-sourced flip-flop gates. Internal reset nodes and the clock inverter require separate switching checks (below). | `dfrtp_1` X17/X18/X13 and `xinv_clkcap` X0/X1. |
| `DOUT9..DOUT0`, `BUSY` (digital outputs) | For powered rails with span ≤1.95 V and `VGND ≤ Vout ≤ VPWR`, the NFET and PFET electrical `V_DS` and the drawn PFET body-to-output bias are within their model spans. | Host drivers must be high impedance during conversion, reset and power-off. Allowable back-drive current, duration and power-off drive remain **open**. | `dfrtp_1` and `or3_1` output stages (below). |
| All 28 `sky130_fd_pr__cap_mim_m3_1` instance lines | `abs(Vplate1 − Vplate2) ≤ 5.0 V` | PDK model-validity bound | Plate pairs are listed above. Item 9 checks the isolated CDAC termination plates at the stated codes and corners. Worst-case operating differentials in the assembled ADC remain open. |
| Pin undershoot below the domain return | **OPEN — no PDK-published rating** | — | see Open items 1 |
| Operating temperature | **OPEN — no PDK-published rating.** DR-003 specifies −40, 27 and 125 °C as verification points | — | see Open items 2 |
| Storage temperature | **OPEN — no PDK-published rating** | — | see Open items 2 |
| ESD (HBM / CDM) and latch-up current | **OPEN — no PDK-published rating** | — | see Open items 3 |
| `res_generic_po` terminal voltage (smoke test only, not in the ADC) | **OPEN — the PDK publishes no bound for it** | — | see Open items 4 |
| Internal bootstrap nodes (`G_P`/`G_N` and the devices on them) | **OPEN** — the largest sampled `BOOST_P` in the nine-corner front-end report occurs at TT/27 °C/1.98 V (3.45918 V schematic, 2.98896 V extracted) | — | [PEX report](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) and [Open item 6](#bootstrap-stress) |
| `VGND` − `GND` at the die pins | **OPEN** for the current design with compliant pin drives | Informational historical allocation of **±15 mV** for return motion with separate bonds and on-die decoupling during the 12 MHz midscale conversion (3.2–4.2 µs) | [Earlier nine-corner run](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md) and [current-design TT repeat](../../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md). Nine-corner verification on the current design and tolerance to imposed offsets are open (item 7) |
| `sky130_fd_pr__special_nfet_01v8` (84 devices in `dfrtp_1` on `VPWR`) | **OPEN — bound not carried by this record** | — | see Open items 8 |
| `TOP_P` / `TOP_N` (sampling-front-end / CDAC / comparator summing nodes) | **OPEN — no bound stated** | — | see Open items 9 |

**External drive windows.** The PDK specifies voltages between device
terminals. The following checks use the terminal pairs that the ADC
netlist connects to its pins. The sampling switch `XMsw_{p,n}` (`design/sar_adc_top.spice`,
subckt `sampling_frontend`) is bootstrapped: its gate `G_{P,N}` is driven
about `VDD` *above* the input by design, through `XCboot_{p,n}` from
`BSBOT_{p,n}`, which `XScn`/`XScp` slew from `GND` to the input. So holding
`VINP`/`VINN` in `[0, rail]` does **not** keep the other terminals of the
devices that touch `G_x` inside `[0, rail]` — see Open item 6 for the
measured size of that excursion.

<a id="cross-domain-receiver-checks"></a>

**Digital controls entering the analog domain.** The digital inverter `xinv_clkcap` drives `CLKN` into
the comparator. Its four `XM_RST_*` PFETs require
`−1.95 V ≤ CLKN − VDD ≤ 0`. The NFET `XM_TAIL` requires
`0 ≤ CLKN − GND ≤ 1.95 V`. Their intersection,
`max(GND, VDD − 1.95 V) ≤ CLKN ≤ min(VDD, GND + 1.95 V)`, applies
instantaneously, including at `CLKN = VGND` and `CLKN = VPWR` for rail-valued
drive. For example, take `GND = 0 V` and `VDD = 1.80 V`. A low clock at
`VGND = −0.015 V` gives the tail NFET −0.015 V and each reset PFET
−1.815 V across gate and source. Raising `VDD` to 1.95 V at that same
low clock also takes the reset PFETs outside their span (−1.965 V).
At that instant `VDD − VGND = (VDD − GND) − (VGND − GND) = 1.965 V`.
The historical ±15 mV return allocation supplies no additional headroom.
With common grounds, `VDD = 1.80 V` and a high clock at `VPWR = 1.95 V`,
each reset PFET sees +0.15 V.
The sequencer also sends `SAMPLE_INT` to the front end as `SAMPLE`.
Its inverter has a PFET (`XInvp`) sourced at `VDD` and an NFET (`XInvn`)
sourced at `GND`, so the same interval applies to its actual low and high
levels, including return motion.
[Sampling inverter](../../design/sar_adc_top.spice#L128-L129) · [Clock connections](../../design/sar_adc_top.spice#L45-L49) · [Comparator devices](../../design/sar_adc_top.spice#L226-L236)

In the ideal-supply TT/27 °C/1.80 V deck, the analog rails fix the proposed
`SAMPLE_INT` interval at [0, 1.80] V. With the archived ngspice 46 defaults, five of
60 point samples (12 per conversion, five conversions) fall below 0 V and
five exceed 1.80 V.
During the midscale conversion, `smpl_c3_p0` is −98.2145 µV at 3241.6667 ns
and `smpl_c3_p11` is 1.80004 V at 4158.3333 ns. The largest excursions across all 60 samples are 98.4 µV below
ground and 40 µV above supply. At those samples one signed gate–source
voltage lies beyond its 0 V endpoint. The largest gate–source magnitude
at either inverter device in these samples is about 1.80010 V, within
1.95 V. The 60 default-solver samples leave convergence of the indicated
excursions and the continuous-time extrema unresolved.
[Sample times](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/ideal__tt_27c_1.80v.cir#L471-L590) · [Sample values](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/ideal__tt_27c_1.80v.log#L3045-L3163) · [Midscale rail extrema](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/ideal__tt_27c_1.80v.log#L3169-L3177) · [DR-023 solver policy](DR-023-full-conversion-transient-solver-policy.md)

**Comparator outputs entering the digital domain.** `COMP_OUT` drives A of
`xxnor_compeff`, and `OUTN_NC` drives A of the matched load `xdum_xnor_n`.
In the pinned `libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`,
`xnor2_1` X3 has gate A and source `VGND`. X7 has gate A and source
`VPWR`. For either output `Q`, the NFET check is `0 ≤ Q − VGND ≤ 1.95 V`
and the HVT PFET check is `−1.95 V ≤ Q − VPWR ≤ 0`. Their intersection
is `max(VGND, VPWR − 1.95 V) ≤ Q ≤ min(VPWR, VGND + 1.95 V)`. For example, with common returns,
`VDD = 1.90 V` and `VPWR = 1.80 V`, both digital clock levels fit the
analog interval. A comparator output reset to 1.90 V would nevertheless
put +0.10 V across X7 gate to source. Use each output's instantaneous
voltage during reset and evaluation, including moving returns. In each
XNOR, A also gates PFET X0 and NFET X8. Their drawn sources are internal
nodes `a_377_297#` and `a_285_47#`, respectively. Each comparator output
also drives A1 of a `mux2_1` (`xmux9` for `COMP_OUT`, `xdum_mux_n` for
`OUTN_NC`), where X4 and X5 have internal drawn sources. The X3/X7
inequality covers only the rail-sourced pair. Checking XNOR X0/X8 and mux
X4/X5 on both paths requires simultaneous output and internal switching
waveforms across PVT.
[Comparator and dummy loads](../../design/sar_adc_top.spice#L45-L79) · [Comparator devices](../../design/sar_adc_top.spice#L226-L236) · [Sequencer loads](../../design/sar_adc_top.spice#L286-L306)

**Analog and reference inputs.** With voltages referred to analog ground,
the pin-connected body–source pairs give these intervals (in volts):

- `VINP`, `VINN`, `VCM`: `[max(−0.30, VDD − 1.95), min(1.95, VDD + 0.10)]`,
  or `[−0.15, 1.90]` at nominal `VDD = 1.80 V`.
- `VREFP`: `[VDD − 1.95, VDD + 0.10]` for the PFET with its body at `VDD`.
  A second, cross-domain constraint comes from the fixed digital-rail gate of
  `XMoff_p_refp` (gate `VGND`, source `VREFP`, body `VDD`,
  `design/sar_adc_top.spice:87`). To keep the gate-to-reference voltage
  within the published PFET span under that terminal assignment, choose
  `0 ≤ VREFP − VGND ≤ 1.95 V`. The `VREFP` pin must meet
  this window and the analog-rail window above together. Example, with
  `GND = 0`, `VDD = VREFP = 1.95 V` and `VGND = −15 mV` place `VREFP` at
  the upper analog rail and the return offset at the edge of the historical
  allocation. The resulting `V_GS = −1.965 V` falls outside the PFET span.
- `VREFN`: `[−0.30, 1.95]` for the NFET with its body at `GND`.

When the die supply is within its 0–1.95 V span, the chosen drive window
from die `GND` to die `VDD` lies inside each **body–source** interval
above. Open item 1 gives the separate necessary undershoot condition for
the input NFETs.

**Interpreting the switch voltages.** The signed PDK table above gives
device terminal biases. A switch can exchange electrical source and drain
as the voltage on its internal diffusion moves. Under normal body bias,
the lower-potential diffusion acts as source in an NFET, the higher in a
PFET. The comparisons below identify each diffusion by its *drawn*
terminal so it can be located in the netlist and checked in a waveform. A signed difference to that one
diffusion alone cannot establish a functional pin limit or oxide stress.

- **Signal inputs in hold.** With `VIN = 0.90 V`, `SAMPLE = 0 V` and
  `SAMPLEB = 1.80 V`, the drawn gate-to-input differences are −0.90 V
  for `XScn` and +0.90 V for `XScp`. Treating both signs as drive
  requirements would demand `VIN ≤ SAMPLE` and `VIN ≥ SAMPLEB` in hold.
  The chosen body–source window admits midscale. Qualification also
  requires the internal switch terminal `BSBOT_P/N` during sample and hold.
  The isolated TT/27 °C/1.80 V bench with `VINP = VINN = VCM = 0.90 V`
  gave 0.90000 V on both top plates at 409 ns and a 94.312 mV single-ended
  hold change on each side at 419.5 ns. This quantifies the sampled point
  and the hold step. It leaves the integrated hold envelope open.
  [Input switches](../../design/sar_adc_top.spice#L106-L125) · [Front-end record](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md)
- **Common-mode switches.** At `VCM = 0.90 V` on 0/1.80 V digital rails,
  `XMoff_p_cmn` and `XMoff_p_cmp` give the same −0.90 V and +0.90 V.
  Reading the signs as external limits would demand both `VCM ≤ VGND`
  and `VCM ≥ VPWR` with the rails powered. The absolute gate-to-pin
  differences are each 0.90 V. Both switches connect `VCM` to `BOT_OFF_P`.
  On `BOT_OFF_N`, the corresponding NFET `XMoff_n_cmn` follows `HALF_LSB_EN`
  and PFET `XMoff_n_cmp` follows `HALF_LSB_ENN`. On each of `BPREF_P`
  and `BPREF_N`, the `XCmswn` and `XCmswp` switches follow `SAMPLE` and
  `SAMPLEB`, respectively. Qualifying all eight switches requires the
  four switched-node waveforms together with `VCM`, the gates and body
  rails through acquisition, hold and the transitions between them.
  [Offset switches](../../design/sar_adc_top.spice#L82-L89) · [Front-end switches](../../design/sar_adc_top.spice#L113-L125)
- **Reference selects.** For each of the 18 CDAC pairs, compare
  `SEL − VREFN` on the NFET and `SEL − VREFP` on the PFET at both select
  levels. Their respective drawn-source comparisons are [0, 1.95] V and
  [−1.95, 0] V. For the offset PFETs the gate is `HALF_LSB_EN` or `VGND`.
  Check each switch's moving bottom plate as well as its gate, reference
  and body before assigning the electrical source or qualifying the drive.
  [CDAC switches](../../design/sar_adc_top.spice#L158-L214) · [Offset switches](../../design/sar_adc_top.spice#L80-L89)

**Digital inputs.** The sequencer connects `CLK` and `RST_B` to the
`CLK` and `RESET_B` gates of `dfrtp_1` (e.g. `xbreg9` in
`design/sar_adc_top.spice`). In the pinned
`libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`, X17 and X13 are
NFETs with sources at `VGND`. Their model requires
`0 ≤ CLK − VGND ≤ 1.95 V` and `0 ≤ RST_B − VGND ≤ 1.95 V`, respectively.
X18 is an HVT PFET with source at `VPWR` and requires
`−1.95 V ≤ CLK − VPWR ≤ 0`. For `0 ≤ VPWR − VGND ≤ 1.95 V`, driving
each pin between instantaneous `VGND` and `VPWR` satisfies these checks.
The upper rail is a conservative choice for `RST_B`. X13 alone gives an
upper bound of `VGND + 1.95 V`. The other three reset-controlled devices have
internal drawn sources. These are `a_651_413#` and `a_1283_21#` on PFETs
X15 and X26, and `a_1462_47#` on NFET X22. Their switching checks require
the internal node voltages alongside `RST_B`.

`CLK` also drives A of `xinv_clkcap`. The pinned `inv_1` has NFET X0 and
HVT PFET X1, both with gate A and drawn source Y (`CLKN`). At ideal
`CLK/CLKN = 0/1.80 V`, X0's drawn `V_GS` is −1.80 V. At `1.80/0 V`,
X1's is +1.80 V. X0's other diffusion is tied to `VGND` and X1's to
`VPWR`. Using the lower NFET diffusion and higher PFET diffusion as
electrical source, the settled `V_GS` pair (X0, X1) is (0, −1.80) V
at clock low and (+1.80, 0) V at clock high. Both pairs meet the signed
model spans. During transitions, check `CLK − min(CLKN, VGND)` for X0
and `CLK − max(CLKN, VPWR)` for X1 with simultaneous die voltages.

**Output back-drive.** The [ADC netlist](../../design/sar_adc_top.spice#L282-L305)
connects `DOUT9..DOUT0` to `dfrtp_1` outputs and `BUSY` to an `or3_1` output.
In the pinned cell netlist, the output HVT PFETs (X19 and X0 respectively)
have their bodies at `VPWR` and their drawn sources at the output. For a rail
span of 0 to 1.95 V, an externally applied voltage between the rails keeps
the drawn body-to-output difference `VPWR − V(out)` within the published PFET body–source interval
[−0.1, +1.95] V. For example, with `VPWR = 1.80 V`, an external drive
of 1.95 V would give a body-to-output difference of −0.15 V, below that interval.

With powered rails and `VGND ≤ Vout ≤ VPWR`, the higher diffusion at
`VPWR` is the electrical source of each PFET. The lower diffusion at
`VGND` is the electrical source of each paired NFET (`dfrtp_1` X5 and
`or3_1` X3). For `VPWR − VGND ≤ 1.95 V`, their electrical drain–source
voltages satisfy `−1.95 V ≤ Vout − VPWR ≤ 0` and
`0 ≤ Vout − VGND ≤ 1.95 V`, respectively. At 0.90 V on 0/1.80 V rails
these give −0.90 V for the PFET and +0.90 V for the NFET. Permissible
contention or injection current, duration and power-off drive still need
qualification for the output state, load and pin trajectory.
Until back-drive is qualified, the host must leave its drivers on these
outputs in high impedance during conversion, reset and power-off.

The isolated sampling-front-end bench measures `V_GS(Msw_p) = G_P − TOP_P`
between two internal nodes. Its ground-referenced
sample of `G_P` also measures `V_DS(XSd_p)`, whose source is on the ground
pin. Open item 6 gives the operating conditions and results.

**Operating point.** DR-003 specifies nominal `V_DD = V_REF = 1.8 V`.
At that supply the isolated front-end bench already shows a terminal pair
outside its published model span (Open item 6).

**Operating range and stress ratings are separate quantities (operator
ruling on PR #842, 2026-12-06).** Three different things are easy to read
into one number, and this record keeps them apart:

1. **Model-validity span.** The PDK's published *Operating Voltages where
   SPICE models are valid* span, **1.95 V** for the core FETs and **5.0 V**
   for the MiM capacitors. The table also records chosen pin-drive windows derived from
   terminal-pair checks and quantities for which a rating remains open.
2. **Operating range.** The supply and pin range over which the block is
   *intended to meet its target rows*. This record publishes none. The only
   operating statement in the repo is the ratified verification grid
   (±10 % of 1.80 V, DR-003: `1.62`, `1.80` and `1.98 V`), which is a set
   of verification points, not a published range. The grid's top point is
   **30 mV** (1.95 → 1.98 V) above the model-validity span, so that part of
   any operating range would rest on simulation outside the span SkyWater
   warrants its models over. Whether to publish `1.98 V` as the top of the
   operating range, narrow the range to `1.95 V`, or separate the
   electrical from the modelling limit is Open item 5. Until it is settled
   the operating range is **open** and every `1.98 V` result carries the
   caveat.
3. **Stress rating.** A level that must not be exceeded even briefly,
   because damage or latch-up may follow. The PDK publishes none, so every
   stress-rating row (undershoot, storage temperature, ESD and latch-up
   current, output back-drive) is **open**. A model-validity span is not
   promoted to a stress rating, and no `Limit` cell above should be read as
   one.

**Integration drive rule (operator ruling on PR #842, 2026-12-06).**
Qualify the applied clock, reset, reference and analog input levels against
the chosen windows at the die. For each pin, the minimum of `Vpin − lower`
and the minimum of `upper − Vpin` over the conversion must both be positive.
Use the applicable instantaneous bounds for that pin. This is a design
margin for the interface. Crossing the 0 V endpoint of a signed model span
does not establish damage. The NFET's +0.3 V body–source endpoint describes
a different terminal pair and supplies no pad excursion rating.

- **Clock and reset.** In the ideal-rail arm, the rail-to-rail clock has
  0.000 mV margin on each side. A candidate driver can set its low level
  above die `VGND` and its high level below die `VPWR`. Verify logic levels,
  timing and both pin margins with the actual pad, driver and package at the
  ratified corners. A series resistor can damp an edge, but its settled
  voltage drop requires current. A clamp needs a characterized I–V response
  at the relevant bias before it can be credited with any margin.
- **References and analog inputs.** Reference-drive qualification under this
  rule depends on the operator's decision in
  [Open item 10](#10-reference-span-and-integration-margin). At nominal
  supply the two outer margins sum to
  `(VDD − GND) − (VREFP − VREFN) = 1.80 − 1.80 = 0 V`, so positive margin at
  both references cannot be shown while delivering the ratified span. Check
  the analog die-rail margins and row 4's additional `VREFP − VGND`
  constraint with the input range and settling accuracy. Positive margin at
  both references implies `VREFP − VREFN < VDD − GND`. A full 1.80 V
  reference span across 1.80 V die rails leaves zero total headroom.
  An inset pair changes both the ratified `V_REF` and its differential LSB.
  [Open item 10](#10-reference-span-and-integration-margin) records the
  operator decision needed before qualifying the drive.
- **What the TT records measure.** In the informational TT/27 °C/1.80 V
  Power experiment (item 7), ngspice reported board-driven clock margins of
  −3.771 mV and −4.566 mV against the lower and upper bounds, respectively.
  These default-solver margins lack a convergence check.
  The fixed drives on `VREFP`, `VREFN` and `RST_B` missed their bounds by
  5.19, 4.51 and 5.34 mV, respectively (item 7). These are deficits of
  those particular drives. The required driver settings and post-integration
  margins are open for the selected pad and package (#836). Current-design
  measurements at the other eight corners remain outstanding (#409).

## Alternatives considered

- **Use the ratified ±10 % grid's top point, 1.98 V, as the absolute
  maximum.** Rejected, and the rejection is the substantive content of this
  record. DR-003 specifies 1.98 V as a required verification point.
  The GF180 sibling labels ~3.63 V as its device rating at the top of its
  own 3.3 V ±10 % grid. Applying that convention to SKY130 would label
  1.98 V as a rating despite the independently published 1.95 V model
  ceiling. DR-003 supplies verification points only. A SKY130 stress
  rating would require separate device or qualification evidence.
  [GF180 proposal, Supply row](https://github.com/2AMLogic/gf180-sar-adc/blob/80e3593f/docs/chipalooza/challenge-3-proposal.md#L211)
  Promoting one to the other would also have inverted the sign of the
  finding in Open item 5 below — the grid point is *above* the only bound
  the PDK publishes, so reading the grid as the limit would have concealed
  exactly the conflict this record exists to surface. Cost of not choosing
  it: the proposal states two different numbers (1.98 V grid, 1.95 V limit)
  and has to explain why, which is this record.

- **State nothing until the foundry publishes true absolute-maximum
  ratings.** Rejected. `rules-4.html` item 4 asks for absolute limits and
  the PDK will not supply datasheet-grade ones; leaving the row empty would
  fail the brief's content list while hiding that a PDK-sourced bound does
  exist and is *tighter* than the grid this repo already runs. Cost of not
  choosing it: this record must carry the model-validity caveat in every
  statement of the numbers, which it does.

- **Derive breakdown voltages from the device physics or from the model
  parameters in `$PDK_ROOT/$PDK/libs.ref/sky130_fd_pr/spice/`.** Rejected.
  The BSIM parameter set is fitted for the valid range; extrapolating a
  damage threshold out of it would be an invented number of exactly the kind
  `CLAUDE.md` forbids ("the numbers must come from the PDK's own device
  limits, not be invented"). Cost of not choosing it: the undershoot,
  temperature and ESD rows stay open rather than being filled with
  plausible-looking values.

- **Fold the ratings into `spec/target-spec.md`'s `## Target table` as new
  rows.** Rejected. Every row of that table is a *measured or measurable
  claim* and is gated as one — `sim/check_spec_coverage.py` requires each
  row to carry a bench entry in `sim/spec-coverage.json` unless it is DRAFT.
  An absolute limit is a bound on use, not a measurement, and has no bench.
  The ratings therefore land in their own section of `spec/target-spec.md`,
  outside that table. Cost of not choosing it: the ratings are not swept by
  the spec-coverage gate, so nothing machine-checks that they stay in sync
  with this record — stated here as a known weakness.

## Spec lines affected

- The [Target table](../target-spec.md#target-table) carries three relevant
  DR-003 ratifications. **Corners** includes the 1.98 V verification point
  above the 1.95 V core model span (Open item 5). **`V_REF`** equals the
  nominal 1.80 V rail, and **LSB (differential)** is `2·V_REF/1024`, or
  3.515625 mV. Positive margin at both reference pins conflicts with that
  span at nominal supply. The operator decision on these two rows is
  [Open item 10](#10-reference-span-and-integration-margin).
- **New section** in `spec/target-spec.md`: "Absolute limits — PROPOSED
  (DR-026)", carrying the table above, a sentence distinguishing it from
  the PVT verification grid, the split of model-validity span, operating
  range and stress rating, and the integration drive rule.
- **New subsection** in `docs/chipalooza/challenge-4-proposal.md` §4,
  "Absolute limits", reporting the same bounds and the same open rows,
  for `rules-4.html` item 4.
- `docs/chipalooza/challenge-4-proposal.md` §7 gains item 12, recording what
  landed and what stayed open.
- **Port parity (`2AMLogic/gf180-sar-adc`, divergence recorded).** The
  ratified sibling (`2AMLogic/gf180-sar-adc` at `afa5ef8f`,
  `docs/chipalooza/challenge-3-proposal.md:176`) answers the brief's
  absolute-limits item as an `Absolute limit` column on its §4 parameter
  table, populated for electrical bounds on `Reference (V_REF) drive`
  (`:190`, `V_REF ≤ V_DD`), `V_CM drive` (`:191`, same node class as `V_REF`
  electrically) and `Supply` (`:193`, 3.3 V-device rating — do not exceed
  `~3.63 V`, never apply the 5.0 V analog rail). This record diverges from
  the sibling on both numbers and shape:
  - **Numbers (do not carry; re-derived on sky130).** The sibling labels its
    3.63 V verification-grid endpoint a device rating. Its proposal supplies
    no independent foundry rating for that number in the cited row. DR-001 identifies
    SKY130's native NMOS `nfet_03v3_nvt`, which has no PMOS counterpart.
    SKY130 lacks a complementary 3.3 V enhancement pair. This block uses 1.8 V
    core devices (`nfet_01v8`, `pfet_01v8`, and `pfet_01v8_hvt`), whose published
    model-validity ceiling is **1.95 V** (with the 84 `special_nfet_01v8`
    devices in `dfrtp_1` left open in Open item 8, and **5.0 V** for the MiM
    plate-to-plate bound). The
    qualitative rail-tracking constraint (`V_REF ≤ V_DD`, `V_CM` same class)
    has an analogue in the analog/reference pin rows' chosen external drive
    window (`0` to `1.95 V`, never above `VDD`), stated here on sky130's own
    terminal-pair bounds independently of the sibling's grid.
  - **Shape (pin-class section instead of a target-table column).** Here the
    published PDK bounds are terminal-pair model-validity spans, so the
    resulting bounds (and the open temperature, undershoot, ESD/latch-up and
    internal-node gaps) are keyed to pin classes and device groups rather
    than to measurable conversion-performance rows. In addition,
    `spec/target-spec.md`'s `## Target table` is bench-gated by
    `sim/check_spec_coverage.py` (unlike the sibling's proposal table), and
    the sibling's `Absolute limit` column mixes electrical limits (`:190`,
    `:191`, `:193`) with stretch targets and architectural constants (`:179`
    `M=16 clocks/conversion, deterministic`, `:180` quantization floor,
    `:192` `32 MHz / ≤ 180 ps rms stretch`) while leaving 15 of 21 rows `—`.
    Placing absolute limits in a dedicated `## Absolute limits` section in
    `spec/target-spec.md` and a matching §4 subsection in
    `docs/chipalooza/challenge-4-proposal.md` keeps the bench-gated target
    table clean and separates electrical limits from performance targets.

## Consequences

1. **The proposal can answer `rules-4.html` item 4** with sourced numbers
   rather than silence, and the rows it cannot source are visible as
   gaps rather than absent.
2. **A conflict with the ratified verification grid becomes visible and
   must be dispositioned by someone** — see Open item 5. That is a cost, not
   a benefit: before this record the repo could sweep 1.98 V without anyone
   having to say whether that is inside the PDK's envelope. It now has to.
   It is also not the only such conflict, and not the largest: Open item 6
   records a drain–source sample above 1.95 V in the isolated front end at nominal supply.
3. **Padframe overvoltage protection (#836 part (b)).** The integrator
   must keep the external drive at the die pins within the proposed windows
   when interfacing the 1.8 V core to a 3.3 V-class periphery. The allowable
   pin stress, excursion duration and injection current remain open for the
   selected padframe and package (Open items 1 and 3).
4. **Informational clock margins at nominal supply (Open item 7).** The
   supply-impedance bench gained two transient measurements. The December
   Power experiment with ngspice defaults at TT/27 °C/1.80 V measured the minimum of each clock-to-rail
   difference over 3.2–4.2 µs. On ideal rails both minima were 0 V. With
   the package network, `min(CLK − VGND)` was −3.77095 mV and
   `min(VPWR − CLK)` was −4.56561 mV. Both negative margins lack a solver
   convergence check, so a physical clock crossing at either rail remains
   unverified. The integration drive rule requires positive margin at both
   rails. The measured 46 s and 178 s run times
   describe computational cost only. We withdraw the record's attribution
   of the difference to ringing and solver timestep selection. Both decks
   include die decoupling, and this run omitted the resistance-only control.
   [Campaign timing correction](../../sim/supply-impedance-sensitivity/README.md#L339-L348) ·
   [December run](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md) ·
   [Ideal log](../../sim/supply-impedance-sensitivity/corners/20261204-090452-2b960af0/ideal__tt_27c_1.80v.log) ·
   [Package log](../../sim/supply-impedance-sensitivity/corners/20261204-090452-2b960af0/package__tt_27c_1.80v.log)
5. **The ratings are not machine-checked.** By the Alternatives decision
   above they sit outside `## Target table`, so `sim/check_spec_coverage.py`
   does not see them and nothing enforces that this record and
   `spec/target-spec.md` keep saying the same thing. A future record that
   changes a bound must edit both by hand.
6. **A model-validity bound is weaker than what the brief's phrase
   "absolute limits" conventionally means.** A reader who expects a foundry
   absolute-maximum table will find a narrower claim. That is the honest
   state of the open PDK and is labelled as such everywhere the numbers
   appear, but it is a real shortfall against the phrase, not a satisfied
   requirement.

## Open items

1. **Pin undershoot below the domain return.** The PDK publishes no negative
   pin rating, and none is stated in the table. The only forward-bias number
   on the cited page is a *bulk-source* bound (`nfet_01v8` `V_BS` = **+0.3** V;
   `pfet_01v8` `V_BS` = **−0.1** V). The derivation rule above applies to it:
   `XScn_p`/`XScn_n` (`design/sar_adc_top.spice:109`, `:120`) have their
   source on `VINP`/`VINN` and their body on `GND`, so `V_BS = −V(VINP)`.
   The published `V_BS` = −1.95 V end gives the upper bound the table already
   states; the +0.3 V end gives a *necessary* bound of `V(VINP)`, `V(VINN)`
   ≥ **−0.3 V** below `GND`. The pfet pair `XScp_p` (`:110`, source on
   `VINP`, body on `VDD`) gives `V(VINP) ≥ V(VDD) − 1.95 V`, conditional on
   the rail exactly as the upper bound is. These are not "invented" numbers;
   they are the record's own rule applied to its own cited source. The row
   is nevertheless carried **OPEN**, with no value in the table, because a
   device-pair bound derived from model validity is a necessary condition on
   one terminal pair, not a published pin rating, and is not promoted to
   one here. The datasheet-style undershoot figures a buyer would compare
   against are ratings of a packaged part with its own protection structures;
   this block draws four supply pads (`VDD`, `GND`, `VPWR`, `VGND`;
   DR-012) but has no pad ring and no I/O protection network (item 3), and
   no packaged-part characterization exists, so a like-for-like undershoot
   number belongs to whoever builds the padframe, not to this macro. A public comparison will therefore score this row as
   missing a value; that is a real shortfall against the market, accepted
   here rather than hidden by a promoted figure. Settled by: a later record,
   if SkyWater publishes one or the operator elects to promote the derived
   bound, or by a characterization campaign this repo does not have; the
   padframe owner (#836) for the interface-level rating, including the
   permissible undershoot amplitude, pulse duration and injected current.

2. **Operating and storage temperature.** The PDK publishes neither. The two
   envelopes that exist in the pinned install are a *characterization* range
   (`sky130_fd_sc_hd` Liberty, −40 … 100 °C) and a model extraction
   reference (`tnom = 30.0` in
   `$PDK_ROOT/$PDK/libs.ref/sky130_fd_pr/spice/sky130_fd_pr__nfet_01v8.pm3.spice`
   and its pfet counterpart) — neither is a rating, and neither is promoted
   to one here. The repo's own evidence is swept at the ratified Corners
   row's −40/27/125 °C (DR-003); that records where results exist, not a
   limit, and is shown in the table row for that reason. Note that this repo's
   ratified 125 °C corner is above the Liberty characterization ceiling of
   100 °C, and that mismatch is not latent: this repo does run a Liberty-based
   multi-corner STA step (`sim/digital-sta/`, `corner-set.json`), and its
   `tt_125c_1.80v` point is a recorded `declared_gap` there (as is `tt_-40c_1.80v`, for the same stock-files reason, at the low end) — "no tt liberty at
   125 C (stock tt files: 025C_1v80, 100C_1v80 only). Not substituted."
   (`sim/digital-sta/records/20261017-194050-9522693.md:25`;
   `sim/digital-sta/corner-set.json:55`). DR-003's Option A scope note says
   this repo has no OpenSTA/Liberty-based digital signoff step; that note
   predates `sim/digital-sta/` and is stale on this point. This record does not
   edit DR-003 and does not relax, narrow or re-grade the ratified Corners row;
   the Operating temperature row stays **OPEN**. Settled by: the operator, or a
   later record if SkyWater publishes a process temperature rating or the
   Corners/STA mismatch is dispositioned.

3. **ESD (HBM/CDM) and latch-up current.** The PDK's own "Latch-up/ESD
   Criteria" table (Table 3e of *Criteria & Assumptions*,
   `https://skywater-pdk.readthedocs.io/en/main/rules/assumptions.html`,
   fetched 2026-11-13, sha256
   `d736b30ca19ccf55d867af5b36ebcebfaeb254ebb317a4626be063917d6eca5d`;
   reST source
   `https://skywater-pdk.readthedocs.io/en/main/_sources/rules/assumptions.rst.txt`,
   sha256
   `99981cebb004a90f7947abc9461f03cdacc4b1906c94f340359c7aeb13f62edc`)
   is **geometric only** — minimum n+/p+-to-nwell
   spacing `0.23 µm` (`NPNWLU`), minimum nwell enclosure of tap `0.04 µm`
   (`XNWESD`) — and publishes no stress voltage, energy or current. This
   block draws four supply pads (`VDD`, `GND`, `VPWR`, `VGND`; DR-012) but
   no pad ring (DR-012) and no ESD or I/O protection structures, and no
   packaged-part characterization exists, so an ESD rating would in any
   case be a property of the padframe and packaged part, not of this
   block. Settled by: #836, or the
   padframe owner.

4. **`sky130_fd_pr__res_generic_po` terminal voltage.** The documentation's
   "Generic resistors" entry publishes no operating-voltage line, and notes
   the generic resistors "are not recommended for analog applications". This
   bounds nothing in the converter — the device appears only in
   `design/smoke_test.sch` (two instances), never in
   `design/sar_adc_top.spice`. Listed so the inventory of PDK primitives
   this repository touches is complete, not because a signal-path pin
   depends on it. Settled by: a later record, if a converter revision ever
   instantiates it.

5. **The ratified grid's top supply point is above the only published
   bound.** DR-003 ratified ±10 % of 1.8 V, so the corner runner's top point
   is **1.98 V** (`sim/harness/corners.py`, `supply_points()`), and committed
   evidence exists at it (e.g. corner id `tt_27c_1.98v` in
   `sim/cdac-array-transfer/records/20260821-062504-433a294.md`). The PDK's
   published model-validity ceiling for both core FETs is **1.95 V** —
   1.5 % lower, i.e. the devices' documented envelope is `+8.33 %` of
   nominal, narrower than the `±10 %` this repo sweeps. **The conflict is not confined to
   the sweep's top point: Open item 6 records a drain–source voltage above 1.95 V in
   the isolated front end at nominal supply.** **This record states
   the conflict and resolves nothing.** It does not relax the Corners row,
   does not re-grade any evidence recorded at 1.98 V, and does not assert
   that results at 1.98 V are wrong — only that they are reported outside
   the span SkyWater warrants its models over, which no document in this
   repo had said. Settled by: the operator, choosing between (a) ratifying
   the grid as-is with the extrapolation declared, (b) a superseding record
   narrowing the supply axis to the model-validity span, or (c) a record
   that separates the *electrical* limit from the *modelling* limit on
   evidence this repo does not yet have. Until then, every result at the
   1.98 V point carries this caveat. The Decision section separates the
   model-validity span, the operating range and the stress ratings; the
   30 mV between 1.95 V and 1.98 V is the gap between the model-validity
   span and the 1.98 V verification point, not a stress margin. The
   Decision section leaves the operating range open.

6. <a id="bootstrap-stress"></a>**Bootstrap excursion in the isolated sampling front end.** At
   TT/27 °C/1.80 V the [bench driver](../../sim/sampling-frontend/run_transient.py)
   samples `v(G_P)` and `v(TOP_P)` at 409 ns, just before sampling ends.
   In the [archived DUT netlist](../../sim/sampling-frontend/netlist-snapshots/20261106-193500-8d6bce2.spice),
   the NFET `XSd_p` connects drain to `G_P` and source to `GND`, so the
   ground-referenced `G_P` sample is its `V_DS`. It can be recovered from
   the [result table](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md)
   by adding `TOP_P` and `Vgs(Msw_p)`: **1.6000 + 1.6878 = 3.2878 V** at
   `VINP/VINN = 1.6/0.2 V`, and **0.9000 + 1.7030 = 2.6030 V** with
   both inputs at 0.9 V. Each sample exceeds the 1.95 V NFET `V_DS` model
   ceiling. During sampling the bootstrap lifts `G_P` above the input by
   roughly the supply voltage. The single ground-referenced discharge NFET
   bears the full boosted-node voltage while off.

   The nine-corner parasitic-extraction (PEX) bench also drives
   `VINP/VINN = 1.6/0.2 V` during its second acquisition. It measures
   `BOOST_P` relative to ground at 243.433 ns (`boost_p_budget`) and 305 ns
   (`boost_p_confirm`). At TT/27 °C/1.80 V the budget sample is 3.28856 V
   schematic and 2.83668 V extracted. The highest sampled `BOOST_P` in
   the grid occurs at TT/27 °C/1.98 V, at **3.45918 V schematic and
   2.98896 V extracted** at the budget sample. Item 5 records the
   model extrapolation at this supply. These fixed-time node readings
   leave the terminal-pair voltages and continuous-time peaks unmeasured.
   [PEX results](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) · [Measurement definitions](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex_request.json) · [Stimulus](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/testbench.spice)

   For PFET `XSe_p` the electrical gate–source voltage under normal well
   bias is `SAMPLEB − max(G_P, BOOST_P)`. At the nominal schematic budget
   sample, the −1.95 V model endpoint and the measured `BOOST_P` alone
   require `SAMPLEB ≥ 3.28856 − 1.95 = 1.33856 V`. A gate
   at ground would put the PFET outside that span. The PEX report does
   not sample `SAMPLEB` with the boosted node, so the actual gate stress
   at that instant remains unquantified. The discharge NFET's gate-to-drain
   voltage is `SAMPLEB − G_P`. For `XSa_p`, the nominal 409 ns sample gives
   +1.4878 V between the gate and the drawn source at `VDD`. The electrical
   source is the higher of `BOOST_P` and `VDD`.

   For scale, a 3.288 V difference across the TT NFET's nominal electrical
   oxide thickness of 4.148 nm (item 8) gives about 7.9 MV/cm, compared
   with 4.7 MV/cm for 1.95 V. Neither ratio establishes the local oxide
   field, allowable stress time or lifetime.
   The integrated converter's worst-case stress remains open.

   The reference pins have the same
   gap in another form: the isolated-CDAC sweeps measure transfer error, not
   switch-terminal extrema, so the envelope of `VREFP`/`VREFN` terminal pairs
   through switching is not derived — `VREFP`/`VREFN` are stated as an
   external drive constraint only. [DR-007-sampling-frontend-nwell-domains](DR-007-sampling-frontend-nwell-domains.md)
   already says the boosted nodes rise above `VDD` during sampling (and
   [DR-024](DR-024-boost-well-tie-declaration.md) declares their well tie).
   The 409 ns sample establishes drain–source stress on the discharge NFET.
   Keep bootstrap reliability **open** until device-specific reliability evidence
   covers the peak biases, exposure duration, duty cycle, temperature and
   required lifetime, or a circuit change keeps all affected terminal
   voltages within supported limits. Verify the chosen solution in the
   assembled converter on both halves, over acquisition and hold, across
   input levels and ratified corners.

7. **Package-induced return offset (row 14).** The limit for the current
   design operating within its pin windows is **open**. The informational
   ±15 mV allocation for the die-pin difference `Δ = VGND − GND` comes
   from the [September
   nine-corner run](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md).
   It used open_pdks `c6d73a35` and netlist SHA-256 `6a0be472…` with
   1.8988 µm CDAC unit sides, not the current design's open_pdks `f6eeac7d`,
   netlist `3a519b41…` and 1.9000 µm sides. The `package` arm models separate bonds to
   the off-die star (102.2 mΩ and 1.914 nH per terminal, DR-015), a 30 Ω
   substrate link and DR-017 on-die decoupling. Each of its nine logs gives
   separate extrema for the digital return (`vgnd_die`) and the analog
   return (`gnd_die`) over 3.2–4.2 µs, the conversion that samples zero
   differential input in the [12 MHz stimulus](../../sim/full-conversion-transient/testbench/full_conversion_tb_fragment.spice).
   At each corner, subtract the analog maximum from the digital minimum for
   a lower bound on Δ, and the analog minimum from the digital maximum for
   an upper bound. The widest bounds occur at
   [ff/27 °C/1.80 V](../../sim/supply-impedance-sensitivity/corners/20260926-050045-8e62675/package__ff_27c_1.80v.log).
   In mV they are `−9.03893 − 5.46911 = −14.50804` and
   `6.12273 − (−8.49541) = 14.61814`. Rounding outward gives the historical
   ±15 mV allocation. The two returns can reach their extrema at different times.

   The [November repeat](../../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md)
   used the current open_pdks pin `f6eeac7d` and netlist SHA-256
   `3a519b41…` with 1.9000 µm CDAC unit sides. It covers TT/27 °C/1.80 V
   only. The same subtraction on its [package log](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/package__tt_27c_1.80v.log)
   gives −10.77910 to +10.45318 mV. Nine-corner verification on this design
   remains open. Both simulations measure return motion generated by the
   conversion. Tolerance to an externally imposed offset requires a separate
   test of receiving-domain behavior at both polarities. Startup, other
   package networks and silicon tolerance also remain uncharacterized here.

   For example, a digital input driven relative to analog ground sees
   `V(pin) − VGND = (V(pin) − GND) − Δ`. Check that voltage against
   `[0, VPWR − VGND]` using the rails at the same instant. For an analog
   input driven relative to digital ground, add the instantaneous Δ and
   check against `[0, VDD − GND]` and the applicable pin-specific constraints.

   **Pin check on the November package run.** Its [TT deck](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/package__tt_27c_1.80v.cir)
   drives the references and digital inputs from the board star. In the
   3.2–4.2 µs window the archived rail extrema establish crossings for
   three pins whose board drive is constant throughout the window.

   | Pin | Drive at board star | Excursion outside chosen die-pin window |
   |---|---|---|
   | `VREFP` | 1.800 V | 5.19 mV above minimum `VDD` (1.79481 V) |
   | `VREFN` | 0 V | 4.51 mV below maximum analog `GND` (+4.50875 mV) |
   | `RST_B` | 1.800 V | 5.34 mV above minimum `VPWR` (1.79466 V) |

   **Switching clock.** The November archive's separate rail extrema cannot
   establish either clock crossing, because the clock and both rails vary
   over 3.2–4.2 µs. The [package bench](../../sim/supply-impedance-sensitivity/supply_impedance_campaigns/common.py)
   now measures `min(CLK − VGND)` and `min(VPWR − CLK)` as single
   simultaneous expressions over that window. The [new TT/27 °C/1.80 V record](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md)
   is an informational Power experiment using ngspice 47 defaults and the
   pinned PDK. Its Environment section records a dirty tree at `2b960af0`.
   The archived DUT and the reviewed design share SHA-256 `3a519b41…`. Commit `4aef69a9` contains the
   clock probes, decks and logs used for this result. For the `package` arm,
   `min(CLK − VGND)` = −3.771 mV (at 3.2431 µs) and `min(VPWR − CLK)` =
   −4.566 mV (at 3.6180 µs). These margins are not solver-converged.
   The default run indicates possible crossings at both die rails. Confirming
   either crossing requires a tolerance and timestep control on the same deck.
   A compliant clock drive across the ratified corners remains to be
   demonstrated. For the padframe selected under #836, qualification requires
   a drive scheme with positive margin inside the instantaneous die-pin
   windows. The permissible stress and duration of an excursion and the
   tolerance to imposed ground offset remain open. The
   Decision section's integration drive rule states what a compliant
   drive must show; it does not relax these windows.

   A reference drive that tracks die `VDD` and `GND` at the reference pins
   puts each pin exactly on its inclusive row 4 bound, with **0 mV**
   integration margin at both pins. It fails the positive-margin rule
   even on ideal rails ([Open item 10](#10-reference-span-and-integration-margin)).
   Also check the fixed gate
   (`0 ≤ VREFP − VGND ≤ 1.95 V`), the drawn gate-to-reference differences
   at both CDAC select levels, and the PFET driven by `HALF_LSB_EN`. For
   example, assume digital rails of 0/1.80 V and analog rails of 0.015/1.785 V. With `VREFN = GND`
   and `VREFP = VDD`, the fixed-gate check passes. A low select still
   gives the NFET −0.015 V and a high select gives the PFET +0.015 V
   from gate to drawn source. Qualifying a drive scheme requires checking the
   instantaneous pin and terminal voltages together over the conversion.

8. **`sky130_fd_pr__special_nfet_01v8` on `VPWR`.** Four of these sit in each
   `sky130_fd_sc_hd__dfrtp_1`, which the netlist instantiates 21 times
   (84 devices). This record carries no PDK-published bound for the model,
   so the `VPWR` row does not claim it. The cited Device Details page has
   no entry under that model name (zero case-insensitive matches in both cited
   files). SkyWater lists `V_DS` and `V_GS` from 0 to 1.8 V and `V_BS`
   from 0 to −1.8 V for its SRAM cells. Its named N-channel models are
   `sky130_fd_pr__special_nfet_pass` and `sky130_fd_pr__special_nfet_latch`.
   [SkyWater SRAM cells](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html#sram-cells)

   At the pinned revision, `libs.tech/combined/sky130.lib.spice:102` loads
   `corners/tt.spice`. Line 2 includes `sky130_fd_pr__special_nfet_01v8__tt.pm3.spice`,
   whose MOS instance on line 31 selects `sky130_fd_pr__special_nfet_01v8__model`.
   The same corner loads `corners/all.spice`, whose lines 74–75 include the
   SRAM pass and latch subcircuits. Their MOS instances select
   `sky130_fd_pr__special_nfet_pass__model` and `sky130_fd_pr__special_nfet_latch__model`,
   respectively. The published SRAM span therefore covers different devices
   from the ones instantiated by `dfrtp_1`.

   In the pinned `libs.ref/sky130_fd_pr/spice/` directory, both
   `sky130_fd_pr__special_nfet_01v8__tt.pm3.spice` and
   `sky130_fd_pr__nfet_01v8__tt.pm3.spice` give the same nominal
   electrical oxide thickness (`toxe = 4.148e−9 m` with mismatch off).
   This establishes a shared TT model parameter. It gives neither a
   validated voltage range nor drain/body junction limits for the special
   model. Row 15 stays open pending a model-specific source.

9. **`TOP_P` / `TOP_N`.** These internal nodes join the sampling front end,
   the CDAC top plates and the comparator inputs (`design/sar_adc_top.spice`,
   `xfe`/`xcdac`/`xcmp`). They are not pins. In addition to the
   `Vgs(Msw_p) = G_P − TOP_P` derivation in Open item 6, the isolated CDAC
   transfer bench already cited in Open item 5
   (`sim/cdac-array-transfer/records/20260821-062504-433a294.md`, 9 ratified
   corners × 5 of 512 codes: `0, 128, 256, 384, 511`) tabulates `vtop_p` and
   `vtop_n` directly: each spans **0.81 … 2.96629 V** over those 45 rows,
   reaching **2.69716 V** at nominal `tt_27c_1.80v` (code 511 on `vtop_p`,
   code 0 on `vtop_n`; up to **2.69765 V** across the 1.80 V corners, at
   `tt_-40c_1.80v`) and **2.96629 V** at `tt_27c_1.98v` (`|vdiff| =
   1.97629 V`; the DR-019-resized re-run
   `sim/cdac-array-transfer/records/20261001-120402-d24f700.md` logs the same
   `2.69716 V` and `2.96629 V` endpoint values in its committed corner logs).
   Against a `0 V` bottom plate (`VREFN = 0 V` in that bench, e.g. across
   `XCp_term`/`XCn_term`, named `Xterm_*` in `tb_cdac_array_transfer.spice`),
   `2.96629 V` is inside the 5.0 V MiM plate-to-plate span (`5.0 / 2.96629 ≈
   1.69×` at that operating condition).

   In the assembled ADC each top plate drives a comparator input gate and
   connects to the drawn source of a sampling NFET. All four bodies connect
   to analog `GND`. The comparator pair shares the drawn source `xcmp.TAIL`.
   The resulting terminal voltages follow from the [ADC netlist](../../design/sar_adc_top.spice).

   | CDAC node | Comparator input | Comparator `V_GB` | Comparator drawn `V_GS` | Sampling switch | Sampler drawn `V_BS` |
   | --- | --- | --- | --- | --- | --- |
   | `TOP_P` | `xcmp.XM_INP` | `TOP_P − GND` | `TOP_P − xcmp.TAIL` | `xfe.XMsw_p` | `GND − TOP_P` |
   | `TOP_N` | `xcmp.XM_INN` | `TOP_N − GND` | `TOP_N − xcmp.TAIL` | `xfe.XMsw_n` | `GND − TOP_N` |

   Gate-to-body bias contributes to the electric field across the comparator
   input gate oxide. The PDK gives no separate `V_GB` limit or oxide-field
   rating here. For scale, the isolated CDAC's 2.69716 V nominal and
   2.96629 V high-supply top-plate readings are 1.38× and 1.52× the
   1.95 V `V_GS` endpoint. The isolated bench initializes the array to
   `VDD/2` with an ideal switch and omits the comparator, sampling front end
   and SAR logic. Those ratios alone establish neither an assembled-device
   terminal voltage nor an oxide stress rating.

   In the assembled ADC, evaluate `TOP_P − xcmp.TAIL` and
   `TOP_N − xcmp.TAIL` point by point to check the comparator's drawn
   `V_GS`. The archived nominal ideal-rail deck measures the clock margins
   over 3.2–4.2 µs and has no measurement of either comparator difference.
   [December ideal deck](../../sim/supply-impedance-sensitivity/corners/20261204-090452-2b960af0/ideal__tt_27c_1.80v.cir)

   Worst-case terminal voltages at the summing nodes and plate differentials
   across all 28 MiM instance lines remain **open**. Qualification requires
   simultaneous terminal voltages in the assembled converter across the input
   range, conversion phases and ratified corners.

### 10. Reference span and integration margin

At any instant the two outer reference margins sum to
`(VDD − VREFP) + (VREFN − GND) = (VDD − GND) − (VREFP − VREFN)`.
With the ratified `V_REF = V_DD = 1.80 V`, the sum is zero at nominal
supply. With common returns and `VREFP = VDD = 1.80 V`, the reference
PFET `XMoff_p_refp` has drawn `V_BS = VDD − VREFP = 0 V`, inside the
published [−0.1, +1.95] V interval. Equality satisfies this device check.
The operator’s positive-margin drive rule creates the conflict with the
ratified full span. For example, on ideal 0/1.80 V rails, moving each reference
5 mV inward gives a 1.790 V span and a 10-bit differential LSB of
`2 × 1.790 V / 1024 ≈ 3.496094 mV`, versus the ratified 3.515625 mV.

**Settled by the operator before drive qualification.** Preserving the
1.80 V reference span and 3.515625 mV LSB requires wider die rails.
That choice revisits DR-003's nominal rail and rail-equality requirement
and needs evidence against the supply and device limits (Open items 5
and 6). Keeping 1.80 V die rails requires a superseding decision on a
smaller `V_REF` and its derived LSB. Qualify the selected supply and
reference span, settling and minimum pin margins together across the
required corners.

## Correction note (2026-12-11, issue #844)

This note is appended without altering earlier text in this record. No decision,
bound, open item or conclusion changes.

1. **Installed-PDK file count (`Context`).** The earlier draft's `8380` total
   from `find . -type f | wc -l` was the original worker's observation against
   the pinned `sky130A` install (`~/.ciel/sky130A` →
   `…/sky130/versions/f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7/sky130A`), while
   the reviewing worker observed `8374` at the same pin. On 2026-11-13 the
   Curator's worker measured the same pin (`readlink -f ~/.ciel/sky130A`, then
   from that directory):
   - `find . -type f | wc -l` returned **8381** (a third total count).
   - `find . -type f -printf '%TY-%Tm-%Td\n' | sort | uniq -c` returned
     **8374** files dated `1970-01-01` (the unpacked tree) and **7** dated
     `2026-10-27` (written on that host after install): six KLayout bytecode
     caches
     (`libs.tech/klayout/python/cells/__pycache__/{__init__,via_generator,vias}.cpython-313.pyc`
     and
     `libs.tech/klayout/python/import_netlist/__pycache__/{__init__,import_netlist,sky130_pcell_templates}.cpython-313.pyc`)
     and one empty stray file, `libs.tech/ngspice/0.9)`.
   - `find . -type f ! -path '*/__pycache__/*' ! -newermt 2000-01-01 | wc -l`
     returned **8374**, identifying `8374` as the unpacked-tree count on the
     Curator's worker, matching the reviewer's count.
   - Host-written files can therefore change the raw file total at the same pin;
     the original worker's exact file composition behind its `8380` observation
     was not measured on that host and remains **unverified**.
   - On the Curator's worker, both `grep -rIl` keyword sweeps still returned
     **zero matches (0 files)** (`grep -I` skips binary files, so the `.pyc`
     caches cannot change either sweep, and the empty stray file matches
     neither sweep) and the documentation-file count (`*.md`, `*.rst`, `*.txt`,
     `README*`) still returned **17**, leaving `Context`'s conclusion
     unaffected.
2. **Proposal §7 reference (`Spec lines affected`).** The bullet stating that
   `docs/chipalooza/challenge-4-proposal.md` "§7 gains item 12" is corrected to
   "§7 item 12(a) is updated". PR #837 (merged 2026-11-13 at `56f0a0c8`, where
   `git grep -n -E '^\s*12\. ' 56f0a0c8 -- docs/chipalooza/challenge-4-proposal.md`
   matches line 5879,
   `12. **Three brief requirements that no spec row covers (added 2026-11-13,`)
   introduced item 12 before PR #842 (merged 2026-12-11 at `e798a131`), which
   updated item 12(a).
