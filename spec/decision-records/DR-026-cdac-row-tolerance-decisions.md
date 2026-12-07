# DR-026: grading the differential LSB and CDAC sampling capacitance

- **Status**: proposed
- **Date**: 2026-11-22
- **Decided by**: proposed via issue #1021; no option chosen yet; ratification pending a separate operator decision recorded in this file's `## Decision` section (merging the PR that proposes this record does not ratify it; DR-003 standing policy)
- **Supersedes**: none
- **Superseded by**: (none while this record stands)
- **Related**: issue #1021; DR-003 (ratified the rows and their values); DR-019 (resized the unit-cap plate); `sim/cdac-array-transfer/records/20261204-045217-87d8e418.md` (offline correction citing the archived batch and its per-corner results); `sim/cdac-array-transfer/records/20261001-120402-d24f700.md` (the structural + functional baseline); `sim/spec-coverage.json` rows `LSB (differential)` and `Sampling cap (CDAC unit × array)` (declared gaps naming this record until it is ratified)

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

**Verified facts this record rests on** (all from committed evidence, full
9-point ratified corner set unless stated):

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
- An electrical charge-transfer observable exists: the reference charge
  integral `q_vrefp` divided by the exact switched-unit equivalent of the
  five-code set (641.990234375 positions; derivation in
  `sim/cdac-array-transfer/run_klt_graded.py`) gives `cu_elec` =
  8.59–8.75 fF at eight of nine corners and 9.54 fF at `tt_125c_1.80v`.
  The correct reference is **not** the ratified "C_u ≈ 8.66 fF": that is
  the legacy area-plus-perimeter drawn-area estimate (DR-019), and the
  `tt`/`ss`/`ff`/`sf`/`fs` sections of the pinned deck do not instantiate
  it. They include `continuous/models_capacitors.spice`, whose
  `cap_mim_m3_1` is area-only with `wc = w + 0.15 µm`, giving
  2.000 fF/µm² × 2.0500² µm² = **8.4050 fF** (4.3034 pF per 512-position
  side) for the ratified 1.9000 µm plate; the ratified estimate is 3.08%
  above it. Against 8.4050 fF every corner reads high, by +2.23% at
  `tt_-40c_1.80v` to +13.46% at `tt_125c_1.80v`. The continuous model has no
  `tc1`/`tc2` and every FET-corner section includes the same nominal cap
  parameters, so the unit capacitance is 8.4050 fF at all nine points and
  the whole 8.59–9.54 fF spread is non-capacitive. `cu_elec` is therefore a
  500 ns charge-transfer figure (switch channel-charge injection, crowbar
  and leakage through the bottom-plate nfet/pfet pairs), not a per-corner
  unit capacitance. The five process corners at 27 °C/1.80 V span only
  8.6062–8.7467 fF while the step to 125 °C reaches 9.5367 fF, consistent
  with a leakage contribution; the committed runs do not isolate it, and an
  independent leakage measurement would be needed to quantify it. The grid
  varies FET corner, temperature and supply. The PDK has a separate MiM
  corner axis (`ll`/`hl` and `hh`/`lh`) that this batch did not sweep. It
  moves `sw_cap_mim_ca` by −11.0% / +11.5% (1.780 / 2.230 fF/µm²) and
  `sw_cap_mim_dw` by ∓0.095 µm of plate skew (`wc` 1.9550 / 2.1450 µm), so the
  unit capacitance spans 6.8032 fF (−19.1%) to 10.2603 fF (+22.1%) against
  8.4050 fF, not ±11%.
  [DR-017, MiM model and corner coverage](DR-017-on-die-decoupling-budget.md)

## Decision

Nothing is decided by this record yet — it is the proposal the two gap
declarations name. For each row, the ranked options are:

**Differential LSB grading options, in order of preference**

1. **Grade the ideal scale by derivation.** Check the ratified reference
   span and 10-bit resolution against `2 × V_REF/1024` at each supply.
   This would establish the nominal voltage unit. Converter accuracy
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

**Sampling-cap row — tolerance on the electrical `cu_elec` observable:**

1. *Recommended:* **structural-only grade**: the row is graded by the exact
   structural values (plate side 1.9000 µm, 512 positions/side — already
   machine-checked by `run_transfer.check_structural_sizing()` inside the
   graded record) and the electrical `cu_elec` stays informational. The
   ratified row's "≈ 8.66 fF" is a design estimate (the DR-019 drawn-area
   formula; the pinned deck's device is 8.4050 fF, 3.08% lower), not a
   measurement target; no band is invented around an "≈".
2. **Characterize the unit device electrically.** Probe a single sky130 MiM
   plate at a stated bias with a 1 MHz small-signal AC current. Derive
   capacitance from the imaginary part of its admittance and sweep the
   PDK's MiM corners. The GF180 sibling uses a 1 MHz AC probe and separate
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

## Spec lines affected

`spec/target-spec.md` target-table rows **LSB (differential)** and
**Sampling cap (CDAC unit × array)**. A ratified decision would document
the selected evidence and any independently justified tolerance in the row
notes. Issue #1021 owns the separate `V_REF` evidence gap.

## Consequences

- Until ratification (or supersession), `sim/spec-coverage.json` keeps both
  rows in the `ratified-gap` claim class naming this record, and the
  signoff manifest's `5.analog` entry lists both as declared gaps.
- Under LSB option 1, record the span, resolution and derivation as the
  basis of any future coverage credit. Under option 2, retain the gap
  until a budget and converter threshold evidence exist. Neither option
  gives the five-code request an LSB row tag.
- Under sampling-cap option 1, cite structural and layout evidence. The
  ratified drawn-area estimate sums to about 4.43 pF per side
  (512 × 8.66 fF); the pinned deck's device gives 4.3034 pF per side
  (512 × 8.4050 fF). Input-pin loading requires its own acquisition conditions
  and measurement.

## Open items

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
- If an electrical grade is pursued, separate capacitive charge, switching
  current and leakage in the 500 ns integral before attributing the 125 °C
  charge-transfer excursion (the unit capacitance itself is temperature-
  invariant in this deck) or exempting a corner.
- Whether the `mono_step_*` monotonicity checks should eventually carry
  `spec_row` tags of their own row rather than grading nothing — a spec-taxonomy
  question (there is no "monotonicity" row), settled only if the operator
  wants one.
