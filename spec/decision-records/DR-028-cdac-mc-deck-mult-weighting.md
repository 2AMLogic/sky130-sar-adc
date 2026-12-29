# DR-028: CDAC Monte Carlo bit weighting with `mult=` and the evidence for the DR-027 resize

- **Status**: proposed. This record decides a **testbench convention**
  and states a measured consequence for a proposed decision record. It
  updates the ENOB, INL/DNL, Sampling-cap and Gain-error evidence notes in `spec/target-spec.md`. It leaves
  all target values and statuses in place. It does not
  touch PR #1036 (DR-027) -- the disposition of DR-027, #1031 and #1032 is
  the operator's, on that PR. Ratification of this record is the operator's
  approval of the PR that carries it.
- **Date**: 2026-11-30
- **Decided by**: Builder agent, issue #1118 (Step 0 measurement, deck fix,
  fleet campaign driver; decision only)
- **Supersedes**: none. DR-027 is not on the default branch (it lives on PR
  #1036's `feature/issue-1016`), so there is nothing here to supersede; this
  record addresses its premise.
- **Superseded by**: (none while this record stands)
- **Related**: #1118 (this decision), PR #1036 / #1016 (DR-027 and the EE
  review that raised the mechanism), #1031 / #1032 (blocked on DR-027),
  [DR-003 Item 3](DR-003-numeric-spec-derivation.md#item-3--cdac-unit-cap-and-array-size-matching-limited-at-c_u--865-ff--415-above-the-ktc-floor), [DR-005](DR-005-cdac-array-design.md)
  (documents the `MF=2^i` convention this record replaces for the Monte
  Carlo deck), [DR-007](DR-007-revised-enob-inl-dnl-targets.md),
  [DR-019](DR-019-cdac-unit-cap-grid-legal-plate-resize.md). Evidence:
  `sim/cdac-array-transfer/records/20261130-221608-fe40fcad.md` (Step 0,
  as-built deck) and `.../20261130-222103-8c4420e3.md` (Step 0, fixed deck),
  both superseded by the append-only corrections
  `.../20261203-213020-9b29f439.md` (as-built) and
  `.../20261203-213021-9b29f439.md` (fixed), whose two-point exponents
  (1.0083, 0.5083) are the current figures,
  `sim/cdac-array-transfer/probe_bit_weight_scaling.py`,
  `sim/cdac-array-transfer/run_mc_klt.py`.

## Context

DR-007 derived its linearity candidate by rescoring the August #29 logs
(`20260828-005006-0c70212`, 1.8988 µm plate). The October #498 run
(`20261001-124049-5207381`) used the 1.9000 µm plate. Both decks, and
PR #1036’s attribution study and pilot, represent bit k with one
`sky130_fd_pr__cap_mim_m3_1` instance written `MF=2^k m=2^k`. PR #1036's EE review said that leaves `mult` at 1 so each
bit carries a single unit's fractional mismatch; the issue's curation
countered, from a file read, that the card has `mf` and the deck is correct.
Both cannot hold, and the question is measurable, so issue #1118 Step 0
measured it (`probe_bit_weight_scaling.py`; record
`20261130-221608-fe40fcad`, N = 256 per weight, seeds 1-4, ngspice-47,
open_pdks `f6eeac7`).

**Verified, against the pinned PDK tree and a committed simulation:**

- The `.lib tt_mm` include closure of
  `libs.tech/combined/sky130.lib.spice` defines the card exactly once, at
  `libs.tech/combined/continuous/models_capacitors.spice:101`, as
  `.subckt sky130_fd_pr__cap_mim_m3_1 c0 c1 mult=1 w=1 l=1` with the
  mismatch term `... *AGAUSS(0,1.0,1)*sw_mm_cmim/sqrt(wc*lc*mult)`. The
  `mf=1` card (`libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice`,
  constants `camimc`/`cpmimc`/`2.8 %`) is **not** in the closure; the
  curation traced that file. An `MF=` token on the loaded card is an
  undeclared parameter.
- Measured scaling of the per-bit absolute capacitance sigma at `tt_mm`:
  the generator's `MF={wt} m={wt}` form gives `sigma_abs ~ wt^1.000`
  (two-point exponent 1.0083). The literal `mult={wt} m={wt}` form
  gives `wt^0.506` (two-point exponent 0.5014). The sqrt(wt) exponent is what 2^k independent
  unit cells give; wt^1 is one unit's fractional sigma scaled by `m`.
  Unit bank: C_u = 8.4047 fF, sigma_u/C = 0.2366 % (card prediction
  8.4050 fF, 0.2293 %). Plain corner reads exactly nominal; seed re-run is
  bit-identical; draws are per instance, not per parse (record
  `20261130-222103-8c4420e3` repeats the measurement on the fixed
  generator: `wt^0.500`).

**Not verified here:** the review's first-order rescale of the committed
draws (as-built 1.9000 um inside +-1 LSB on 40/40) is an analytic
correction, not a measurement, and this record does not adopt it as
evidence. The confirming Monte Carlo campaign at the N `klt yield` needs
for a 0.99 claim is specified below and its status is stated under Open
items.

## Decision

1. **Testbench convention.** A weighted `cap_mim_m3_1` instance in every
   simulation deck that can be run at a mismatch (`_mm`) corner is written
   `mult=W m=W`, W its unit count: `mult` is the averaging parameter of the
   card the decks load, `m` is ngspice's own multiplicity that scales the
   capacitance. `MF=` is not used on this card. `gen_fragment.cap_params`
   implements this for the CDAC array deck (commit b92a8012); the
   hand-authored `tb_cdac_array_transfer.spice` and
   `run_transfer.check_structural_sizing` follow it. This change covers the
   CDAC array-transfer experiment. Issue #1122 tracks the other decks.
2. **The existing results cannot justify a resize.** The shortfall DR-027
   is sized to close -- as-built 1.9000 um plate missing the former
   `<= +-1 LSB` bound (the criterion issue #1118's campaign tests; the
   current DRAFT row lists DR-007's `<= +-2.0 LSB` candidate) at 0.99
   yield (0.825 / 0.925 on 40 draws) -- was measured on the per-code
   `MF=` deck. The original #29 and #498 snapshots instantiate a separate
   array per code. Their logs therefore cannot establish the linearity yield
   of one physical plate. Both original simulations used open_pdks `c6d73a3`
   and ngspice 46. The archived `c6d73a3` combined library for `.lib tt_mm`
   includes the same `continuous/models_capacitors.spice` as `f6eeac7`
   (SHA-256 `c31dc25abbb8948f2cbc0173e2dcd6eeaabb621d8d3aa7f017c15a89486293df`).
   The sole definition of `cap_mim_m3_1` declares `mult=1`. Its mismatch
   denominator is `sqrt(wc*lc*mult)`, so the archived `MF=` spelling leaves
   the model's averaging weight at one. The library entry point, nominal
   capacitor parameters and global mismatch coefficient also match byte for
   byte. Step 0 measured the resulting per-bit spread on ngspice 47. The
   historical ngspice 46 runs recorded code voltages, and used separate
   arrays for adjacent codes and endpoints. The legacy 40-draw standard
   deviation of sampled peak |DNL| was 0.3080 ADC LSB. At Step 0’s measured
   unit sigma of 0.2366 %, the first-order fixed-sign model predicts 0.0535
   ADC LSB for signed DNL at the 255→256 carry. These statistics cover
   different code populations and bank switching patterns. Without within-bit
   averaging, high weights have excess variance. Redrawing the array at
   each code also removes the covariance term in the variance of a step,
   `Var(V₂ − V₁) = Var(V₂) + Var(V₁) − 2 Cov(V₂,V₁)`. At fixed unit
   mismatch in an ideal unloaded bank, 255→256 selects disjoint capacitor
   sets, so independent arrays reduce the step variance. At 384→385 the
   selections overlap and independent arrays increase it. The direction
   of the bias in sampled peaks remains open. Quantifying the effects on
   peaks, yield and composite ENOB requires a controlled comparison.
   [Legacy peak statistics](../../sim/cdac-array-transfer/records/20261001-124049-5207381.md).
   [Historical PDK release, `common.tar.zst`](https://github.com/efabless/volare/releases/tag/sky130-c6d73a35f524070e85faff4a6a9eef49553ebc2b).
   The Step 0 combined-library card at open_pdks `f6eeac7` has
   `sw_mm_cmim = 0.47 %·um` (unit sigma 0.2293 % predicted, 0.2366 %
   measured). The fleet requests select the same library path. Applying
   the Step 0 coefficient to a fleet result requires verifying the
   Step 0 revision on every executing worker for all three members.
   DR-019 sized the plate using a unit sigma of 1.4737 %.
   The loaded card is provisional as a model of the physical plate.
   A sizing decision still requires reconciling these model assumptions.
3. **DR-027's premise is withdrawn; its disposition is the operator's.** On
   PR #1036 the operator may withdraw DR-027, or recast it on evidence
   produced with the `mult=` deck. This record does not merge, edit or
   close PR #1036.

## Alternatives considered

- **Keep `MF=` and rescale the committed draws analytically** (the EE
  review's first-order rescale) -- not chosen: it leaves every future
  mismatch campaign simulating the wrong distribution, and a correction
  factor applied by hand to each record is exactly the kind of silent
  divergence the harness exists to prevent. The cost of not choosing it is
  re-running the campaign, which the fleet driver makes a one-command job.
- **One unit instance per cell (2^k lines per bit)** -- equivalent in
  distribution (sum of Gaussians) and exact by construction; not chosen
  because `mult=W m=W` reproduces mean, sigma and shape with one line per
  bit and is the form `klt`'s own device-multiplier lint recommends
  ("keep m=N and mult=N for an N-times device"). It remains the reference
  if a future card changes its averaging parameter again.
  The gf180 SAR ADC models 511 independent unit capacitors with a
  calibrated behavioral sigma because its PDK lacks a local capacitor
  mismatch model. Its 2× literature derating gives `A_C = 2.0 %·µm`.
  Step 0 uses SKY130’s unmodified `0.47 %·µm` to test the PDK implementation.
  The gf180 coefficient is 4.3× that value and DR-019’s SKY130 sizing
  coefficient is `2.8 %·µm`. Choosing a physical sizing margin for SKY130
  requires independent process evidence.
  [gf180 Monte Carlo methodology, §2](https://github.com/2AMLogic/gf180-sar-adc/blob/17d1d5d/spec/monte-carlo-methodology-memo.md)
- **Load the `libs.ref` `mf` card instead (netlist override)** -- not
  chosen: that card's nominal model differs (area + perimeter, `2.8 %`
  constant), so it changes C_u and every deterministic transfer record, a
  PDK-model decision outside this issue.
- **Relax the INL/DNL row (DR-007's `<= +-2.0 LSB`)** -- not this record's
  to make, and its evidence came from the same deck form (Consequences).

## Spec lines affected

The ENOB and INL/DNL row notes identify the legacy CDAC inputs. The Sampling-cap row keeps the
DR-019 1.9000 um plate and `C_u` 8.6640 fF. At that geometry the loaded
combined card predicts 8.4050 fF at the nominal capacitor corner,
3.0 % below DR-019's drawn-geometry sizing basis. The nominal
`libs.ref` card applies `m3_dw = −0.025 µm` to each drawn side. With
zero tolerance offset, its 1.875 µm effective side gives
`2 × 1.875² + 4 × 0.19 × 1.875 = 8.45625 fF` and
`2.8 / 1.875 = 1.4933 %` unit mismatch, above DR-019's 1.4746 % ceiling.
The effective side must be at least `2.8 / 1.4746 ≈ 1.8988 µm`.
Adding the 0.025 µm edge loss and rounding up to the 5 nm grid gives a
minimum drawn side of **1.925 µm** under this model at zero tolerance offset (`tol_m3 = 0`, 1.4737 % at 1.900 µm
effective). Applying the `res_high__cap_low` tolerance (`tol_m3 = −0.065 µm`)
to the `libs.ref` equation gives an effective side of 1.810 µm for the
1.9000 µm plate (`2.8 / 1.810 = 1.5470 %` unit mismatch). Meeting the
1.4746 % ceiling under those assumptions requires **1.990 µm** drawn
on the 5 nm grid (1.900 µm effective, 1.4737 %). At `f6eeac7`, the combined
library’s `hl_mm` section loads `continuous/parameters_cap_low.spice` and
`continuous/models_capacitors.spice`. The former gives `sw_cap_mim_dw = +0.055 µm`.
The latter adds that offset to each side, giving 1.955 µm effective and
`0.47 / 1.955 = 0.2404 %` unit mismatch. Physical sizing awaits reconciliation with the combined card
and the differential DNL budget. The combined card's nominal
capacitance is 0.61 % below the nominal edge-corrected value.
DR-019's 1.4746 % ceiling comes from the former `<= +-1 LSB` criterion
(DR-003 Item 3). Scaling the same allocation to `<= +-2.0 LSB` gives a
conditional ceiling of 2.9492 %. DR-007 derived that candidate from the
per-code draws. The calculation therefore cannot establish plate margin
or select a converter target. In #1201 the operator kept DR-007's converter
ENOB and linearity candidates in draft pending converter measurements. The
operator owns the DR-027 plate decision on PR #1036. Issue #1262 tracks
the mismatch-model reconciliation described in [Open items](#open-items).
For the Gain-error row, DR-019 quoted `1.4191 LSB` and DR-022 selected
`1.42 LSB` for the systematic allocation using DR-003 Item 3's historical
budget arithmetic (`3 * 32 * sigma_u`). Substituting unit mismatch into
that historical budget arithmetic gives `1.4148 LSB` (`1.41 LSB` rounded)
at DR-019's drawn-side `1.4737 %`. DR-019's quoted `1.4191 LSB` would
require about `1.4782 %` under the same formula. The calculation gives
`1.4336 LSB` at nominal edge-corrected
`libs.ref` (`tol_m3 = 0`, `1.4933 %`), and `1.4851 LSB` when the same
`libs.ref` equation uses `tol_m3 = −0.065 µm` (`1.5470 %`). For a bank
whose endpoint span scales with the divider ratio `S / (S + T + C_par)`
(switched capacitance `S`, termination `T`, top-plate parasitic `C_par`),
a change in `S` also shifts the denominator; `3 * 32 * sigma_u` is
therefore historical budget arithmetic rather than a loaded-ratio span
sensitivity, and those figures illustrate how DR-022's budget arithmetic
moves with `sigma_u` rather than establishing physical gain-error margin.
Assessing physical gain-error margin requires deriving span sensitivity
from the loaded ratio alongside a zero-mismatch converter measurement of
the systematic error. The physical plate decision stays on PR #1036.
The INL/DNL row stays DRAFT at
DR-007's `<= +-2.0 LSB` candidate (the former value was `<= +-1 LSB`),
pending the operator. The campaign this record's open item describes keeps
`<= +-1 LSB` as issue #1118's own test criterion, labelled as such.
This record changes a simulation-deck convention (`sim/README.md`'s
harness conventions) and names a divergence: DR-005 Item 3's "`MF=1` for
the base unit ... Bit `i` scales this by `MF=2^i`" and the xschem symbol's
`format=... MF=@MF m=@MF` name a parameter the loaded card does not
declare -- inert at plain corners, wrong at `_mm` corners.

## Consequences

- The legacy per-code `MF=` records describe separately sampled arrays:
  #29 (`20260828-005006-0c70212`), #498 (`20261001-124049-5207381`),
  their reanalyses, and PR #1036’s attribution and N=16 pilot. Step 0
  measured the weighting law on `f6eeac7`. The historical deck topology
  alone prevents a plate-yield inference. A fleet record on one array
  per draw can supersede these results for the sampled-code comparison.
  The original Step 0 records and their reanalyses identify dirty working trees.
  A [clean-tree repeat](../../sim/cdac-array-transfer/records/20261206-171805-e4744edf.md)
  at ngspice 47, `tt_mm`, 27 °C and zero applied bias reproduced the corrected
  deck’s sample CSV byte for byte. Its nine-weight fits give 0.4998 for the
  generator and 1.0006 for the literal legacy control. The plain-`tt` unit
  capacitance is 8.4050 fF and the mismatch bank gives σ/C = 0.2366 %.
  Step 0 pairs the two generated decks by seed (1–4) and replica. The
  literal controls and unit bank repeat exactly across the two records.
  Count each literal form once (256 draws per weight) and the unit bank
  once (1,024 draws). For the original and corrected generated decks,
  the two-point exponents are 1.0083 and 0.5083, respectively.
  [Original-deck reanalysis](../../sim/cdac-array-transfer/records/20261203-213020-9b29f439.md)
  and [corrected-deck reanalysis](../../sim/cdac-array-transfer/records/20261203-213021-9b29f439.md).
- **DR-007's INL/DNL candidate (`<= +-2.0 LSB`) rests on the same deck.**
  Its ENOB candidate depends on it too: DR-007's composite ENOB estimate
  (`sim/enob-estimate/`) uses this campaign's mismatch INL, so the ENOB
  numbers inherit the same deck form (DR-007-revised-enob-inl-dnl-targets, Context). Whether DR-007's linearity half
  is withdrawn is an operator decision this record does not make; until
  then the row is DRAFT with its candidate value cited, unchanged.
- DR-028 withdraws two historical yield envelopes from signoff item `6.analog`. The
  CDAC envelope grades the legacy per-code draw logs. The ENOB envelope
  grades a composite estimate that uses the legacy INL term. Their
  reported failures and sample sizes apply to those inputs.
  [CDAC yield envelope](../../sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json)
  and [ENOB yield envelope](../../sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json).
- For catalog comparison, DR-007's 7.5-bit ENOB baseline sits 2.3 bits below
  the TI ADC101S101's 9.8-bit minimum at 100 kHz input and 2.7–5.25 V.
  That converter specifies 10-bit no-missing-code performance and ±0.7 LSB
  maximum INL. Microchip specifies ±1 LSB maximum INL and no missing codes
  for the MCP3008 at 5 V, 200 kS/s, −40 to 85 °C. These are complete converter
  specifications. The proposed ±2.0 LSB bound permits missing codes, and
  single-array sampled-code simulation alone cannot establish a comparable
  guarantee. Converter-wide evidence requires all 1,024 codes and positive
  code widths under the claimed conditions. A comparable ENOB claim
  requires full-converter SINAD with input amplitude, frequency, supply
  and sampling rate reported. The [whole-converter coherent-sine record](../../sim/full-conversion-transient/records/20261106-193045-7bdf8c4.md)
  used 0.25 V_REF peak differential (−12.04 dBFS) because larger tones
  encounter the near-full-scale saturation documented in DR-021. With noise
  and mismatch disabled, 32 samples at 1 MS/s and 218.75 kHz input at
  tt/27 °C/1.8 V gave 52.00 dB SNDR and 8.345 tone-referred bits. The ideal
  quantizer on the same 32 samples gave 50.89 dB and 8.161 bits. The
  observed +0.184 bit does not establish a converter advantage. Extrapolating
  to full scale assumes fixed noise-and-distortion power, puts the ideal
  control above 10 bits and takes the converter into its known saturation
  region. The reported ENOB applies to the measured tone. Yield and
  full-range performance remain open. The operator decision on the DR-007 performance
  targets is tracked in [issue #1201](https://github.com/2AMLogic/sky130-sar-adc/issues/1201).
  [TI ADC101S101 electrical characteristics, p. 4](https://www.ti.com/lit/ds/symlink/adc101s101.pdf)
  and [Microchip MCP3004/3008 electrical characteristics, p. 3](https://ww1.microchip.com/downloads/en/DeviceDoc/21295d.pdf).
- The as-built plate's linearity yield at the 0.99 target remains open.
- The transfer-characteristic records (plain corners) are numerically
  unaffected: `MF=` and `mult=` are inert when `MC_MM_SWITCH = 0`, and the
  re-minted item-9 attestation pins the renamed fragment's hash. Earlier
  records retain the hashes of their original netlist snapshots.
- Other decks in this repo that write `MF=` on this card (`cdac-bit-trial-
  settling`, `top-plate-cpar`, `sampling-frontend`, the `cdac_array_dut.spice`
  and `sampling_frontend_dut.spice` bodies in `sampling-cdac-handoff`, and `design/sar_adc_top.spice`
  via the symbol) are correct at plain corners and would be under-averaged
  at an `_mm` corner; none of them is run at one today (follow-up issue).
- The DR-019 `sigma_u = 1.4737 %` design reference uses the libs.ref card's
  constant. Step 0 measured 0.2366 % at the same geometry on its
  combined-library card (`sw_mm_cmim = 0.47 %·um`). The two unit sigmas
  differ by 6.2x. Reconciling them is a separate decision (Open items).

## Divergence from the gf180 sibling (port parity)

`2AMLogic/gf180-sar-adc` ratified INL/DNL at `< 1 LSB` in [DR-0006](https://github.com/2AMLogic/gf180-sar-adc/blob/17d1d5d/spec/decision-records/DR-0006-spec-ratification.md)
on July 31. Its subsequent Monte Carlo memo verifies the criterion with a
full 512-code ramp per trial and 511 independent unit capacitors drawn
once per transfer. The memo (§2.4, §2.6) grades the analytically worst
code (code 256, the sub-array MSB carry, `sqrt(511)*sigma_u`) by fitting a
Gaussian and extrapolating the 3-sigma tail analytically (`N = 5000`, with a
Shapiro-Wilk gate). It rejects a per-trial maximum over *all* codes as the
primary statistic, because that maximum is an extreme-value quantity and not
Gaussian (§2.6), and reports it only as a secondary, more conservative
empirical bound. At N = 5,000 the signed error at the largest absolute
excursion in each ramp had 3σ of 0.577 LSB for DNL and 0.409 LSB for INL,
1.15× and 1.62× the corresponding code-256 spreads.
[gf180 trial summary](https://github.com/2AMLogic/gf180-sar-adc/blob/3970394/sim/mc-cdac-mismatch/runs/20260801-093800-c033611/summary_n5000.json).
The sky130 diagnostic differs in code coverage, yield
statistic and the evidence available for a sizing decision.

1. **Code coverage.** It grades the per-draw maximum over 22 of 512 codes.
   The reason is cost: a 512-code transient per draw multiplies the fleet
   campaign several-fold. The peaks and **sampled-code** yields describe the
   executed 22-code schedule. Subsampling one fixed trace can only retain or
   reduce its peak over the same code errors and adjacent transitions. Running
   a 512-code ramp changes the preceding stimulus and can change the settled
   voltage at a shared code. The relative peaks of the two schedules remain
   unmeasured, as does yield on the full ramp. Adopting the
   full 512-code ramp per single-array draw is an open item below.
2. **Yield statistic.** The sibling extrapolates a fitted tail at
   `N = 5000`. This campaign counts empirical passes at `N = 368` and lets
   `klt yield` grade a lower bound. That statistic carries a 0.99 claim only
   with 368 passes out of 368 at a given temperature (see Open items).
   Adopting the sibling's fit-and-extrapolate form is also an open item.
3. **Margin and disposition.** At sibling revision `17d1d5d`, the adopted
   DR-0050 folded-bank extraction gave peak |DNL| of 0.216176 LSB across
   18 probed transitions and 27 PVT points with mismatch disabled. The peak
   occurred at 128→129, ss/125 °C/2.97 V. The 0.6812 LSB figure belongs
   to an earlier extraction. The sibling proposed its unit-cap resize in
   DR-0019. Its 512-code mismatch ramps are a separate experiment. [Adopted-layout extraction](https://github.com/2AMLogic/gf180-sar-adc/blob/17d1d5d/sim/adc-inl-dnl/records/20261123-071742-3703e3a.md).
   For sky130, DR-019's drawn-side
   mismatch assumption gives an ideal unloaded (`C_total = 512 C_u`) first-order
   3σ DNL of 0.999 ADC LSB at the fixed-sign 255→256 carry (1.013 ADC LSB at
   nominal edge-corrected `libs.ref` 1.4933 %; ideal unloaded 3σ INL at code 256
   is 0.4997 / 0.5063 ADC LSB via `3 × √(256·255/511) × σ_u`). Mismatch alone nearly consumes the former
   1 LSB criterion. Converter margin also depends on measured top-plate
   parasitic loading (`sim/top-plate-cpar/records/20261101-183325-60421e38.md`,
   `3.962 C_u`/side at nominal, step attenuation `512/515.962`) and deterministic
   DNL at that carry in the sign-gated converter, which remains unmeasured.
   The operator's plate decision is on PR #1036.
4. **Sizing ceiling.** The sibling's sizing memo sets 3σ DNL ceilings on
   unit mismatch of 1.474 % for its `< 1 LSB` baseline and 0.737 % for its
   `< 0.5 LSB` stretch, and at `17d1d5d` it records two successive unit
   capacitors inside the stretch ceiling: 17.24 fF, sized to that ceiling
   (historical), then 35.6528 fF (`sigma_u = 0.5000 %`), sized to its
   gain-error row under DR-0019.
   [Sibling sizing memo](https://github.com/2AMLogic/gf180-sar-adc/blob/17d1d5d/spec/cdac-sizing-memo.md).
   SKY130's DR-019 plate (`sigma_u = 1.4737 %` on the drawn-side assumption)
   sits at the baseline ceiling: 3σ against 1 LSB, against the roughly 6σ
   that the sibling's stretch-ceiling sizing gives against the same 1 LSB.
   No SKY130 decision record justifies accepting that smaller margin, and
   this record does not accept it. Whether to accept it or resize is part of
   the operator's plate decision on PR #1036.

## Open items

- **Status of the first fleet run.** The shipped inputs are expected to fail
  the 125 C disabled control (0.4424 ADC LSB INL at design width and seed 1,
  against a 0.25 ADC LSB budget, #1230), which
  makes hot INL and hot joint yield inconclusive. The campaign grade is
  `insufficient_evidence` unless another row fails on qualified evidence, in which case it stays
  `fail`. The grid covers only `tt_mm` at 1.8 V. At N = 368 only 368/368 passes
  clear the 0.99 lower bound. At a true yield of 0.99, the chance of
  passing at one temperature is 2.48 %. The current requests are
  **diagnostic** and can measure mismatch activity and the effect of
  `mult=` versus `MF=`. Before the confirming run under #1118, resolve
  the hot control in #1230 and size N for an assumed yield with margin
  (720 tolerates one failure). The ratified Corners row includes 125 °C.
  A narrower diagnostic covers only its sampled temperatures. Changing
  the binding grid requires a separate decision record.
- **Campaign inputs and grading.** The shipped `run_mc_klt.py` runs the
  `mult=` deck at `tt_mm`, -40/27/125 C, 1.8 V, n = 368 per point (1,104 temperature/draw observations) with the as-built `MF=` deck as `klt yield`'s negative control
  (n = 368). A third request repeats the fixed deck on two seeds at each temperature
  with `mismatch_scale=0`. Verifying activity requires sampled
  peaks on both disabled draws that agree within their print-rounding intervals, and enabled peaks
  that differ by more than those intervals in each metric at each graded temperature. Each disabled
  peak must also be at most 0.25 ADC LSB, a quarter of the 1 LSB campaign
  limit. For scale, the original #498 plain-corner log at seed 1 gives
  0.2364 LSB DNL and 0.1534 LSB INL. The recorder reports each disabled
  peak so a repeatable slot or reset error above the budget is visible. All three
  requests specify shared, sequential seeds. The control verdict uses the 368 nominal draws at the same
  `tt_mm`, 27 C, 1.8 V point. Each draw measures 22 of 512 sub-array
  codes on one P/N array. INL is the peak over those codes and DNL the
  peak over adjacent pairs in that set. The joint yield grades the
  larger of those two absolute peaks per draw against ±1 LSB, at each
  temperature. The combined fraction is descriptive because each temperature
  reuses the same seeds. Separate DNL and INL yields
  diagnose which sampled limit failed. The code set targets DNL at major
  carries and includes both endpoints for the INL fit. It does not bound
  INL between sampled codes. The campaign cannot grade the full-code INL
  criterion or establish no missing codes.
  Jobs queued before the single-array change supply historical per-code
  evidence only.
  For a diagnostic run, submit all three requests with `run_mc_klt.py --run`. Keep its `inputs/`
  directory together with the reports. `--record` verifies each member's
  netlist hash against its submitted body. For passing draws it verifies
  the executed circuit fingerprint, model section, temperature, mismatch
  setting, transient, measurement cards and voltages in the
  ngspice log. The report, decks, logs, yield files, snapshot and record
  are preserved under one run ID. A mismatch yield grade requires both
  activity checks, a measurable result for every requested legacy control draw,
  detection of both marginal legacy-deck controls, and a
  match to the Step 0 open_pdks revision (`f6eeac7`) on every executing
  worker for the three requests. A failed 27 °C control or a worker model mismatch makes
  all grades `insufficient_evidence`. A flat enabled series or a failed disabled baseline at −40 or 125 °C makes
  the affected metric and its joint yield at that temperature inconclusive. The campaign grade is
  `insufficient_evidence` unless another row fails on qualified evidence, in which case the
  qualified `fail` is preserved and both row outcomes are reported.
  A metric with fewer than two usable nominal draws has no empirical yield
  interval. The recorder archives its count and any observed peaks alongside
  the other rows. An unavailable marginal comparison at 27 °C leaves the
  whole campaign inconclusive.
  When nominal draws are missing, the recorder checks the 95% lower yield limit with every missing
  outcome counted as a failure and again as a pass. If the two cases disagree on the 99% target,
  the affected yield is inconclusive and the campaign follows the same precedence
  (a qualified failing row keeps it `fail`). At 27 °C, the conservative all-missing-fail
  case also qualifies the legacy-deck control comparisons (both required marginal controls and the
  displayed joint control): if assigning missing nominal draws as failures stops the comparison
  from detecting the control, the raw verdict is retained, the published control verdict becomes
  `inconclusive`, and an inconclusive marginal control makes the campaign `insufficient_evidence`.
  The measured peaks and conditional yield statistics remain available for diagnosis.
  Corrections use a fresh ID and cite the earlier record in `Supersedes`.
  Ratifying a row across the process and supply range requires additional
  evidence.
- **Sizing precondition for n = 368.** At each temperature, only 368/368
  passes put the two-sided 95 % Clopper–Pearson lower bound above 0.99.
  With the campaign limits and 368 independent draws, the pinned
  `klayout-tools[yield]==0.8.0` gives the following sample-size results.

  | Passes | 95 % lower bound | `required_n` for ±0.01 precision | `required_n_for_target` | Sample-size verdict |
  |---:|---:|---:|---:|---|
  | 368 | 0.990026 | 183 | 368 | sufficient |
  | 367 | 0.984953 | 105 | 720 | insufficient |
  | 366 | 0.980507 | 208 | 1835 | insufficient |
  | 365 | 0.976362 | 311 | 11273 | insufficient |

  At a true pass probability of 0.99, the probability of at least one
  failure is `1 − 0.99^368 = 97.52 %`. That is the probability of
  missing the lower-bound target at one PVT point. The recorder separately checks
  measurement validity and the campaign controls.
- **Deterministic residual versus mismatch budget.** DNL references the
  fixed ideal step `2*V_DD/512`, so deterministic step error consumes part
  of the ±1 ADC LSB limit. Reset release ends at 1.1 ns in each slot.
  Selection starts at 3.9 ns, and the sample stays at 500 ns. The historical
  disabled-control CSV for the complementary two-array bench gives 0.0366 /
  0.0618 ADC LSB peak DNL / INL at 27 °C on both seeds. Its simulator and PDK
  versions are unverified. In the historical CSV both disabled seeds exceeded the 0.25-LSB INL control at 125 °C
  (0.4395 ADC LSB). A matching fleet result makes hot INL and hot joint
  yield inconclusive; the overall mismatch grade is then `insufficient_evidence`
  unless another row fails on qualified evidence, which keeps it `fail`. The shipped inputs keep
  the design's bottom-plate switch widths and are expected to return that
  inconclusive 125 °C grade. At `tt_mm`, 1.8 V, seed 1, ngspice 47 and
  open_pdks `f6eeac7`, a precision replay at 500 ns gave 0.2294 / 0.4424
  ADC LSB peak DNL / INL (four decimals; the historical replay divides by the rounded 3.5156 mV LSB, and the defined `2×1.8/1024` = 3.515625 mV used by `run_mc_klt.py` for new campaign grades gives 0.22939 / 0.44241) at design width and 0.00223 / 0.00181 with 10× wider
  switches. Six-digit output in both earlier width records allowed ±0.00569 LSB
  of rounding error at the widened deck’s reported peak DNL transition. With
  `NGSPICE_MEAS_PRECISION=13`, hot design-width peak INL ranged from 0.4342
  to 0.4424 ADC LSB at five offsets from 50 to 500 ns. The width comparison
  held the reset waveform fixed. Interactions of switch width with settling and
  reset remain unresolved. The shipped grid also leaves switch process-corner
  dependence unmeasured. [Precision replay of both widths and sample times](../../sim/cdac-array-transfer/records/20261206-130142-835b0a09.md).
  See the
  [disabled-control measurements and reproduction command](../../sim/cdac-array-transfer/README.md#disabled-control-baseline)
  and the [record of the disabled control](../../sim/cdac-array-transfer/records/20261204-115447-f0dfb80e.md).
- **Unit sigma in ADC LSB.** On the ideal complementary arrays, the
  255→256 carry switches 511 unit capacitors per side. Each unit contributes
  approximately one `V_REF/512` (3.5156 mV) times its fractional error to
  the differential step. With independent unit errors on both sides the
  variances add, giving `σ(DNL@256) ≈ √(2 × 511) × σ_u` ADC LSB.
  The measured Step 0 unit sigma of 0.2366 % gives 0.076 ADC LSB and an
  ideal ±1 ADC LSB margin of 13.2σ. The DR-019 design assumption of
  1.4737 % gives 0.471 ADC LSB and 2.1σ. Its 3σ value of 1.41 ADC LSB
  applies to this two-array bench only, where P is driven with code `c`
  and N with `511−c`, so both banks switch at the carry. In the converter,
  `DOUT9` and `DOUT9N` gate the two banks of bit selects
  (`design/sar_adc_top.spice`, `xand_selp*` / `xand_seln*`), so at a fixed
  sign only one bank switches at the 255→256 carry. Under DR-019's
  unit-mismatch assumption its ideal unloaded (`C_total = 512 C_u`) first-order 3σ DNL is
  `3 × √511 × 0.014737 ≈ 0.999 ADC LSB` (1.013 ADC LSB at nominal edge-corrected
  `libs.ref` 1.4933 %, and 0.160 ADC LSB at Step 0's 0.2366 %); the corresponding
  ideal unloaded sign-gated code-256 INL (`σ(INL@256) = √(256·255/511) × σ_u`, the variance of a line through codes 0 and 511;
  gf180's MC memo §2.5 uses the midpoint approximation `(√512/2) × σ_u`, about 0.1 % higher) gives 3σ values of 0.4997 / 0.5063 / 0.0802 ADC LSB.
  These are unloaded mismatch estimates at the original ±1 ADC LSB criterion
  before measured top-plate loading (`sim/top-plate-cpar/records/20261101-183325-60421e38.md`,
  `3.962 C_u`/side at nominal, step attenuation `512/515.962`) and deterministic
  residuals, and they are not a converter yield result. The 1.41 ADC LSB figure is not evidence about
  converter plate sizing. Sizing uses the sign-gated transfer, and the sign
  boundary (code 511→512) is evaluated separately. Establishing plate yield
  requires reconciling the model coefficients and a sign-gated converter
  campaign.
- **Full-code statistic (port parity).** Before ratification, measure the
  full 512-code sub-array ramp per draw. Compare the signed code-256 DNL
  distribution with the sibling's Gaussian fit and validate that fit before
  extrapolating a tail. Report the empirical distribution of the per-draw
  full-ramp peak separately. Converter linearity and positive code widths
  require coverage of all 1,024 converter codes.
- **Capacitor process corners.** At `f6eeac7`, the `tt_mm`, `ss_mm`,
  `ff_mm`, `sf_mm` and `fs_mm` sections load the same nominal capacitor
  parameters. Extend a capacitor-corner campaign to `ll_mm` and `hh_mm`,
  which load the low and high cards. The effective side moves from 2.050 µm
  to 1.955 or 2.145 µm. With the same 0.47 %·µm coefficient the predicted
  unit sigma becomes 0.2404 % or 0.2191 %, respectively.
- **Repo-wide `MF=` convention** (design symbol, DR-005 text, the decks
  named above): tracked as a follow-up issue; not changed here.
- **DR-027, #1031, #1032**: operator disposition on PR #1036.
- **DR-007 linearity and unit mismatch (#1262).** The operator or a later
  decision record must reconcile DR-019's 1.4737 % unit sigma with the
  0.2293 % predicted by the Step 0 card at the same geometry, and its
  8.6640 fF sizing capacitance with the combined card's 8.4050 fF
  (3.0 % below DR-019 and 0.61 % below the edge-corrected `libs.ref`
  value at the nominal capacitor corner; the combined card's low/high
  capacitor corners give 6.80 / 10.26 fF, −19 % / +22 %). The smaller combined-card mismatch is optimistic
  relative to DR-019. A sampled-code pass under that card cannot
  establish yield under the larger coefficient or justify a plate resize.
