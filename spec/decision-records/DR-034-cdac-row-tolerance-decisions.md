# DR-034: grading the differential LSB and CDAC sampling capacitance

- **Status**: proposed
- **Date**: 2026-11-22
- **Decided by**: proposed via issue #1021; no option chosen yet; ratification pending a separate operator decision recorded in this file's `## Decision` section (merging the PR that proposes this record does not ratify it; DR-003 standing policy)
- **Supersedes**: none
- **Superseded by**: (none while this record stands)
- **Related**: issue #1021; DR-003 (ratified the rows and their values); DR-019 (resized the unit-cap plate); [DR-030](DR-030-cdac-mim-model-and-corners.md) (proposed MiM simulation, capacitor-corner and sizing bases); `sim/cdac-array-transfer/records/20261204-045217-87d8e418.md` (offline correction citing the archived batch and its per-corner results); `sim/cdac-array-transfer/records/20261001-120402-d24f700.md` (the structural + functional baseline); `sim/spec-coverage.json` rows `LSB (differential)` and `Sampling cap (CDAC unit × array)` (declared gaps naming this record until it is ratified)

## Context

Issue #1021 found that three RATIFIED `spec/target-spec.md` rows (`V_REF`,
LSB, Sampling cap) were evidenced only by a structural + functional/
monotonicity record whose own Claim states that no numeric error-tolerance
exists — a verdict that does not grade the named quantities. Ideal sources enforce the ratified
`V_REF = V_DD` relation in this bench. At all nine corners their voltage
readbacks check the stimulus setup. Issue #1021 tracks the missing
DUT-sensitive reference evidence.

DR-003 defines the differential LSB as the converter's ideal voltage unit.
The sampling-cap row specifies geometry, population and an approximate unit
capacitance. This proposal asks what evidence should grade those two rows.
Both remain declared gaps in `sim/spec-coverage.json` pending a decision.

**Evidence** (full nine-point ratified corner set unless stated)

- In the isolated bench the two 9-bit arrays switch complementary weights
  `k` and `511 − k`. Their ideal differential level is
  `VDD × (2k − 511)/512`, so one increment of `k` moves the ideal output
  by `2 × VDD/512` (7.03125 mV at 1.8 V). The 10-bit converter's ideal
  LSB is `2 × V_REF/1024` (3.515625 mV at 1.8 V). In
  `design/sar_adc_top.spice`, DOUT9 gates the magnitude bits onto one
  array side at a time. The isolated bench never observes an ADC transition.
- The five subarray codes (0, 128, 256, 384, 511) span intervals of 256,
  256, 256 and 254 ideal ADC LSBs. The largest absolute sampled level
  error was 1.1656 mV in the baseline and 1.1556 mV in the graded batch
  (0.329 LSB at TT, −40 °C, 1.8 V in the latter). Across nine deterministic
  OAT points, each corner's maximum relative interval error ranged from
  0.012% to 0.191%. Both statistics describe CDAC levels with zero
  mismatch draws.
- The charge-transfer figure is `cu_elec = |q_vrefp| / (vdd × S)`.
  `q_vrefp` integrates all VREFP source current from 0 to 500 ns, and `S` is
  the ideal switched-unit equivalent (641.990234375 positions for five codes,
  derived in `sim/cdac-array-transfer/run_klt_graded.py`). The replay gives
  8.59–8.75 fF at eight corners and 9.54 fF at `tt_125c_1.80v`.
- The pinned `tt`/`ss`/`ff`/`sf`/`fs` sections use the area-only
  `cap_mim_m3_1` in `libs.tech/combined/continuous/models_capacitors.spice`
  and share `libs.tech/combined/continuous/parameters_cap_nom.spice`.
  The model has no `tc1`/`tc2`. With `wc = w + 0.15 µm`, the 1.9000 µm
  plate gives `C_u` = 2.000 fF/µm² × 2.0500² µm² = **8.4050 fF**
  (4.3034 pF per 512-position side) at all nine points. The ratified
  "C_u ≈ 8.66 fF" quotes DR-019's 8.6640 fF estimate, which applies the
  legacy area-plus-perimeter law `C_u = 2.00 × wc × lc + 0.19 × 2(wc + lc)`
  (fF, with dimensions in µm) to the drawn 1.9000 µm side. That estimate is
  3.08% above the continuous deck's value. The legacy model's nominal
  `m3_dw = −0.025 µm` gives `wc = lc = 1.8750 µm`. With those effective
  dimensions the same law gives **8.45625 fF**, 0.61% above 8.4050 fF.
  Using the drawn side for the legacy estimate accounts for most of the
  original difference. The legacy coefficients are in
  `libs.tech/ngspice/r+c/res_typical__cap_typical__lin.spice`.
  The charge-transfer figure is 2.23% above the continuous model value at
  `tt_-40c_1.80v` and 13.46% above it at `tt_125c_1.80v`.
  [DR-030, context and Decisions 1–2](DR-030-cdac-mim-model-and-corners.md#context)
  reconciles the three device capacitance figures.
- DR-019 evaluates the DR-003 matching limit of `σ_u ≤ 1.4746%` using
  the legacy Pelgrom coefficient `A_C = 2.8 %·µm` and the drawn side.
  That calculation gives `σ_u = 2.8 / 1.9000 = 1.4737%`.
  The legacy model in `libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice`
  uses `sqrt(wc × lc × mf)`. With `mf = 1`, nominal `tol_m3 = 0` and
  `m3_dw = −0.025 µm` from `libs.tech/ngspice/sky130_fd_pr__model__r+c.model.spice`,
  its effective side is 1.8750 µm. On that basis `σ_u = 2.8 / 1.8750 = 1.4933%`,
  which exceeds the limit by 0.0187 percentage points. The minimum drawn side
  on the legacy model's effective basis is approximately 1.9238 µm
  (`2.8 / 1.4746 + 0.025`). The pinned combined deck uses the
  continuous `cap_mim_m3_1` model for its `_mm` sections as well. Its
  local mismatch term is `MC_MM_SWITCH × mismatch_factor × AGAUSS(0,1,1) ×
  sw_mm_cmim / sqrt(wc × lc × mult)`, with `sw_mm_cmim = 0.0047` in
  `libs.tech/combined/continuous/models_global.spice`. With mismatch
  enabled, `mult = 1` and nominal `wc = lc = 2.0500 µm`, this gives a
  modeled unit `σ_u = 0.2293%`. The nine deterministic corners set
  `MC_MM_SWITCH = 0` and supply no measured mismatch evidence.
  [DR-030, context and Decision 3](DR-030-cdac-mim-model-and-corners.md#decision)
  documents the three mismatch figures.
  [DR-032](DR-032-cdac-matching-floor-basis.md#decision) adopts the legacy
  effective-side calculation for sizing.
- Switch channel-charge injection, overlap current and leakage are possible
  contributors to the reference current. Attributing the spread requires a
  control or separate current measurements. In the EE review's TT/1.8 V
  spot check, reducing the transient step from 50 to 25 ps changed
  `cu_elec` from 8.6306 to 8.6279 fF at 27 °C and from 9.5367 to
  9.5408 fF at 125 °C (−0.031% and +0.043%, respectively). The hot
  excursion persisted at both steps. [EE timestep check](https://github.com/2AMLogic/sky130-sar-adc/pull/1049#issuecomment-7479604937)
- The batch varies FET corner, temperature and supply. The pinned PDK's
  unswept MiM axis uses `libs.tech/combined/continuous/parameters_cap_low.spice`
  at `ll`/`hl` (`sw_cap_mim_ca` = 1.780 fF/µm² and `sw_cap_mim_dw` shift
  = −0.095 µm from nominal) and
  `libs.tech/combined/continuous/parameters_cap_high.spice` at `hh`/`lh`
  (2.230 fF/µm² and +0.095 µm). The resulting effective widths of 1.9550
  and 2.1450 µm give 6.8032 fF (−19.1%) and 10.2603 fF (+22.1%) relative
  to nominal 8.4050 fF.
  [DR-030, Decision 2](DR-030-cdac-mim-model-and-corners.md#decision)

## Decision

Nothing is decided by this record yet — it is the proposal the two gap
declarations name. For each row, the ranked options are:

**Differential LSB grading options, in order of preference**

1. **Grade the ideal scale by derivation.** Check the ratified reference
   span and 10-bit resolution against `2 × V_REF/1024` at each supply.
   This derivation establishes the nominal voltage unit and cannot by itself
   satisfy T1 item 5's measured coverage for #1021. Converter accuracy
   remains a separate question for the INL/DNL rows, whose targets are
   still draft. The five CDAC levels remain an untagged transfer diagnostic.
2. **Require a physical code-width measurement.** Under the implemented
   SAR drive, locate neighboring 10-bit output transition thresholds on
   both sign branches and measure their input-voltage spacing. A full-range
   accuracy claim requires the full transfer, including the sign boundary.
   Before assigning pass/fail, derive a width-error limit from an independent
   converter error budget. A statistical accuracy claim also needs mismatch
   draws and a stated yield criterion. This requires converter-level evidence.

The previously proposed ±0.5 LSB band came from headroom over the five
observed level errors. Those data supply neither a converter error allocation
nor a measurement of adjacent transitions. No numerical limit is proposed
from them.

**Sampling-cap grading options, in order of preference**

1. *Recommended:* **structural-only grade**: verify the ratified plate side
   of 1.9000 µm and the 512 positions per side. `run_transfer.check_structural_sizing()`
   checks the bench census and `sim/tests/test_cdac_fragment_design_parity.py`
   checks it against the design. The capacitor sections change the
   electrical model. Geometry and array population are invariant across
   those sections, so this structural grade requires no capacitor sweep.
   The charge-transfer figure `cu_elec` stays informational. The row
   stays `ratified-gap` for electrical capacitance and matching. For the
   matching assessment, this proposal follows the sizing basis adopted in
   [DR-032](DR-032-cdac-matching-floor-basis.md#decision): the
   legacy card uses its own `m3_dw` and r+c corners for sizing. The typical
   `σ_u = 1.4933%` exceeds the DR-003 ceiling of `1.4746%`; the smaller
   combined-card value describes simulation. Issue #1021 tracks the missing
   physical matching evidence.
2. **Characterize the unit device electrically.** Probe a single sky130 MiM
   plate at a stated bias with a 1 MHz small-signal AC current. Derive
   capacitance from the imaginary part of its admittance. Use the pinned
   combined card and request `tt`, `hl` and `lh` explicitly, per
   [DR-030 Decisions 1–2](DR-030-cdac-mim-model-and-corners.md#decision).
   The GF180 sibling uses a 1 MHz AC probe and separate
   cap and MiM corners. Any acceptance band for sky130 needs an independent
   design budget. The previous ±15% and room-temperature ±2% proposals
   were based on the switching transient and are withdrawn.
   [GF180 device-capacitor characterization](https://github.com/2AMLogic/gf180-sar-adc/blob/3ae167c2/sim/device-cdac-cap/records/20260731-155428-860c970.md)

## Alternatives considered

- **Widen the existing top-plate `limits` of the #564 pilot envelope to
  "cover" the rows** — rejected in issue #1021's curation: those limits
  grade neither named quantity.
- **Choose a tolerance in code** (a runner constant presented as fact) —
  rejected: CLAUDE.md's "agents do not relax a spec line / invent settled
  numbers" rule; this is exactly the decision this record exists to route
  to the operator.

## Port parity: the GF180 resize precedent

The GF180 sibling faced the same question of which matching coefficient sizes
the unit cap. Its DR-0019 (Status field: `proposed`) sized `C_u` to the
gain-error mismatch coefficient, `σ(gain error) = 32·σ_u`, and resized it
from 17.24 to 35.6528 fF. Its README reports the resize as built.
[GF180 DR-0019](https://github.com/2AMLogic/gf180-sar-adc/blob/99aca70b/spec/decision-records/DR-0019-cdac-unit-cap-resize-for-gain-error-margin.md)

**Sky130 departs from that pattern here: this record proposes no resize.**

- GF180's resize closes a miss against its ratified *mismatch* gain-error
  row. Sky130 has no ratified or DRAFT row for that half. DR-003 Item 3
  gives an analytic 3σ figure of 1.42 LSB, and this record relies on no
  measured mismatch evidence for it (see #1118 on the Monte Carlo deck's bit
  weighting).
- Sky130's analogous row,
  [DR-022](DR-022-cdac-gain-error-specified-not-sized.md)'s DRAFT
  *systematic* gain error, measures 8.2–8.3 LSB at `tt`/27 °C against
  `≤ 1.42 LSB` (about 5.8×). That is a zero-mismatch, top-plate parasitic
  term. DR-022 decides against removing it by resizing the unit cap, and
  [DR-025](DR-025-cdac-gain-error-closure-path.md) (`proposed`) holds the
  closure path.
- A plate resize motivated by matching is a separate sizing question (#1016).
  It would change a RATIFIED row and needs operator approval. This proposal
  uses the effective-side basis from DR-032 and retains the DR-003 limit.

## Spec lines affected

`spec/target-spec.md` target-table rows **LSB (differential)** and
**Sampling cap (CDAC unit × array)**. A ratified decision would document
the selected evidence and any independently justified tolerance in the row
notes. Issue #1021 owns the separate `V_REF` evidence gap.

## Consequences

- Until ratification (or supersession), `sim/spec-coverage.json` keeps both
  rows in the `ratified-gap` claim class naming this record, and the
  signoff manifest's `5.analog` entry lists both as declared gaps.
- Under LSB option 1, record the span, resolution and derivation for the
  nominal scale and retain the measured coverage gap. Under option 2, retain
  the gap until a budget and converter threshold evidence exist. Neither option
  gives the five-code request an LSB row tag.
- Under sampling-cap option 1, cite structural and layout evidence for the
  plate geometry and population. Electrical capacitance and matching
  remain declared gaps under `sim/spec-coverage.json`'s `ratified-gap`
  class. The
  ratified drawn-area estimate sums to about 4.43 pF per side
  (512 × 8.66 fF); the pinned deck's device gives 4.3034 pF per side
  (512 × 8.4050 fF). Input-pin loading requires its own acquisition conditions
  and measurement.

## Open items

- **Physical matching evidence (#1021).**
  [DR-032](DR-032-cdac-matching-floor-basis.md#decision) resolved #1330
  via #1334. The legacy model at the typical effective side predicts
  1.4933%, above the unchanged DR-003 ceiling of 1.4746%. Grading physical
  matching requires independent foundry characterization or measured
  unit-capacitor mismatch on silicon.
- **V_REF evidence (#1021).** The reference-drive bench swept 0–3200 Ω on
  both reference pins over nine corners. Captured codes moved relative to
  the same corner's 0 Ω control. That establishes sensitivity to source
  impedance. Grading the delivered reference still requires a voltage
  observable at the CDAC, defined sampling times and an acceptance criterion,
  or an operator ruling on structural evidence. GF180 specifies an external
  3.3 V reference with at least 40 nF decoupling and up to 240 Ω source
  impedance. Sky130 has its own rail-referenced target and needs its own
  delivery budget. [Sky130 resistance sweep](../../sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md)
  · [GF180 reference requirement](https://github.com/2AMLogic/gf180-sar-adc/blob/3ae167c2/spec/decision-records/DR-0002-reference-source.md)
- If an electrical grade is pursued, repeat the 125 °C charge integration
  with a second INTEG window. Keep the switching edges and timestep fixed
  and extend the settled hold. Compare the incremental VREFP charge per
  unit of added hold time to test for a contribution proportional to
  window duration. Use a control or separate current measurements to
  attribute that contribution.
- Whether the `mono_step_*` monotonicity checks should eventually carry
  `spec_row` tags of their own row rather than grading nothing — a spec-taxonomy
  question (there is no "monotonicity" row), settled only if the operator
  wants one.
