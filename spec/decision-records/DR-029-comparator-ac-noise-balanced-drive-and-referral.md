# DR-029: Replace the comparator AC noise bench's sqrt(2) post-multiplier with coupled +/-0.5 V differential referral

- **Status**: proposed. Ratification is via the operator's approval of the PR
  resolving #1213, per the canary ratification-via-PR standing policy
  (2AMLogic/2am#357) cited by DR-003, DR-019, DR-022, and DR-023. No row,
  bound, or status of `spec/target-spec.md` is relaxed or edited.
- **Date**: 2026-12-04
- **Decided by**: Builder agent, issue #1213
- **Supersedes**: none (amends the AC noise conversion step in
  [DR-004](DR-004-comparator-topology-and-noise-budget.md) Decision §2, which
  is itself `proposed`, and leaves [DR-003](DR-003-numeric-spec-derivation.md)
  Item 4's ratified budget bounds unchanged)
- **Superseded by**: (none while this record stands)
- **Related**: #1213 (this reconciliation), #28, #175, #350, #1014;
  [DR-003](DR-003-numeric-spec-derivation.md) Item 4 (`<= 1.0148 mV rms`
  baseline / `<= 0.5859 mV rms` stretch),
  [DR-004](DR-004-comparator-topology-and-noise-budget.md) Decision §2 and
  Amendment A; sibling canary `2AMLogic/sky130-comparator` PR #507.
  **Evidence**: `sim/comparator-decision/records/20261204-100428-0cb59e70.md`
  (side-by-side single-ended vs balanced `klt sim` OAT campaign), alongside
  `sim/comparator-decision/records/20260906-065109-eedd532.md` and
  `sim/comparator-decision/records/20261121-010219-75b91e8.md`.

## Context

Every comparator AC noise record in this repository (`20260821-072003-433a294`,
`20260827-212404-e13bc1e`, `20260906-064530-eedd532`,
`20260906-065109-eedd532`, and the T1 item `5.analog` sign-off envelope
`20261121-010219-75b91e8`) applied `1 V AC` to `VINP` with `VINN` at AC ground,
measured `noise v(dip,din) Vinp` across the differential drain pair
`v(dip,din)`, and then multiplied ngspice's input-referred integral by
`sqrt(2)` ("diff-pair noise-doubling approximation", DR-004 Decision §2).

Two independent facts had to be checked on this ADC's own embedded comparator
integration-phase sub-model (`XM_TAIL` W=8, `XM_INN`/`XM_INP` W=4,
diode-connected `XM_RST_DIP`/`XM_RST_DIN` W=4, all L=0.5 um, `1 kHz..1 GHz`):

1. **Whether `sqrt(2) x inoise_total` double-counts.** Because `v(dip,din)` is
   already the differential output (summing uncorrelated noise power from both
   half-circuits) and `1 V` on `Vinp` with `VINN` at AC ground already applies
   `v(VINP) - v(VINN) = 1 V` (plus `+0.5 V` common-mode), referring
   `v(dip,din)` through `Vinp` already includes both sides' noise power when
   common-mode-to-differential gain `A_{cm->dm}` is zero.
2. **How ngspice refers a balanced `+0.5 / -0.5 V` drive.** In ngspice,
   `.noise v(dip,din) <insrc>` ignores every independent source's `AC`
   magnitude and excites `1 V` **only** on `<insrc>` while shorting every other
   independent voltage source (`Vinn`) to AC ground. Driving two independent
   sources (`Vinp AC 0.5`, `Vinn AC -0.5`) with `noise v(dip,din) Vinp`
   therefore excites both sides in `.ac` while leaving `VINN` unexcited in
   `.noise`. This rests on ngspice's documented single-source `.noise`
   semantics, not on a measurement archived here: an earlier ad-hoc
   asymmetric-load control that compared `.ac` and `.noise` gains is **not**
   archived as a record or `klt sim` arm, so its numbers are deliberately not
   quoted and nothing in this decision relies on them. (An earlier draft of
   the evidence record carried "verified empirically" wording for that
   control; it was removed from the record, which was still unmerged, and from
   the record generator, so no archived text claims it.) What *is* archived is the
   `op.ref_gain_*` cross-check below, which confirms the coupled drive's
   referral gain on all 9/9 corners.
   Coupling `VINP` (`+0.5`) and `VINN` (`-0.5`) around `Vcm = vdd_val/2` onto
   one independent source `Vdiff` (`AC 1`) via ideal noiseless VCVS
   (`Evinp`/`Evinn`, `tb_body_balanced.spice`) makes `noise v(dip,din) Vdiff`
   excite both inputs simultaneously at every frequency.

**Verified** (`sim/comparator-decision/records/20261204-100428-0cb59e70.md`,
batch jobs `klt-sim-e07edadb8c5a` and `klt-sim-f2b7b8a95fa2`, `sky130A @
f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `ngspice-47`, `klt 0.9.0`, all 9
ratified OAT corners):

- Differential gain at `1 kHz` (`1.4215..1.7920 V/V`) and at `1 GHz`
  (`1.3876..1.7448 V/V`) agrees to `0.0000%` between single-ended and balanced
  drives at all 9/9 corners (`A_{cm->dm} = 0` on the symmetric schematic
  sub-model).
- `.noise`'s own `onoise_spectrum / inoise_spectrum` matches `.ac`
  `mag(v(dip,din))` to `0.0000%` at both `1 kHz` and `1 GHz` on all 9/9
  corners.
- Raw `inoise_total` is identical between balanced and single-ended drives at
  all 9/9 corners (`inoise_bal / inoise_se = 1.000000`, `0.3934..0.6111 mV
  rms`, reproducing `20260906-065109-eedd532`'s `single-ended` column to four
  decimal places). The decision that **`sqrt(2) x inoise_total` double-counts
  by `sqrt(2)` (`+41.4%` rms, `2x` noise power) and is replaced** rests on the
  structural argument in the next bullet, not on this ratio.
- **Basis of the `sqrt(2)` replacement (structural, not the ratio).** The
  balanced/single-ended ratio of `1.000000` is a *null* statistic and does not
  by itself falsify a `sqrt(2)` factor: `onoise` is drive-independent (it is a
  property of the netlist, not of the AC excitation), and the referral gain
  matches between drives because `A_{cm->dm}` is exactly `0` on this symmetric
  schematic sub-model, so the two drives cannot differ here. The replacement
  rests on the structural argument above: `v(dip,din)` is already the
  differential output and sums uncorrelated device-noise power from both
  half-circuits (`XM_INP`/`XM_RST_DIN` and `XM_INN`/`XM_RST_DIP`), and `1 V`
  on the differential source is a `1 V` differential input, so dividing that
  output noise by the differential gain already yields differential
  input-referred noise with no further `sqrt(2)`. The ratio is reported as a
  consistency check that the balanced deck and referral plumbing agree with
  the legacy deck, not as evidence for the `sqrt(2)` verdict. No per-device
  `.noise` contribution breakdown is archived by this PR.
- Removing the `sqrt(2)` double-count widens the **band-limited** margin to the
  ratified baseline (`<= 1.0148 mV rms`). Read every figure in this bullet with
  the Decision §1 band-edge caveat: the `1 GHz` edge truncates the integral
  mid-passband, truncation can only understate the noise, and a single-pole
  extrapolation of `onoise/gain_1kHz` to convergence gives
  `1.0192 .. 1.4435 mV rms` -- **above the ratified `1.0148 mV rms` baseline at
  9/9 corners** (`tt_125c_1.80v` `~1.44 mV rms`, `+42%`). The `39.8%` / `36.9%`
  below-baseline margins and the `9/9` baseline count are therefore properties
  of the `1 GHz`-truncated integral, not of converged noise:
  - On raw ngspice `inoise_total`: binding corner `tt_125c_1.80v` moves from
    `0.8643 mV rms` (`14.8%` below baseline; `1/9` corners `<= 0.5859 mV rms`
    stretch) to **`0.6111 mV rms`** (`39.8%` below baseline; `8/9` corners
    below stretch, with `tt_125c_1.80v` still `4.3%` over stretch).
  - On the `klt sim` linear-frequency trapezoidal quadrature (`20261121-010219-75b91e8`'s
    `inoise_se_rms`): binding corner `tt_125c_1.80v` moves from `0.9051 mV rms`
    (`10.8%` below baseline; `0/9` stretch) to **`0.6400 mV rms`** (`36.9%`
    below baseline; `8/9` stretch, with `tt_125c_1.80v` `9.2%` over stretch).

## Decision

1. **Adopt the coupled `+0.5 / -0.5` VCVS balanced drive (`Vdiff` + `Evinp` /
   `Evinn`, `noise v(dip,din) Vdiff`) and remove the `sqrt(2)`
   post-multiplier** as the comparator AC noise *referral* convention upon
   ratification of this record. Even though `A_{cm->dm} = 0` on the schematic
   sub-model makes balanced and single-ended `inoise_total` numerically equal
   today, post-layout extracted or mismatch-perturbed decks break symmetry and
   require pure differential excitation. **This decision does not ratify the
   estimator or the band.** It does not ratify ngspice's pointwise
   `inoise_total`, and it does not ratify `NOISE_FSTOP_HZ = 1 GHz`, as a
   converged input-referred noise figure; changing `NOISE_FSTOP_HZ` is out of
   scope for #1213 and both remain open items below.
   **Standing caveat on the band edge and estimator.** The figures use ngspice's
   pointwise `inoise_total = sqrt(int S_out(f) / |H(f)|^2 df)` over
   `1 kHz .. 1 GHz` (`NOISE_FSTOP_HZ`, unchanged from the legacy bench). The
   archived band-edge gains (`ac.gain_fstart` / `ac.gain_fstop`) fit a single
   pole at roughly `2.9 .. 5.0 GHz` across the 9 corners (e.g. `tt_125c_1.80v`
   `1.6470 -> 1.5854 V/V`, `~3.55 GHz`), so `1 GHz` truncates the integral
   mid-passband, and the pointwise referred integral does not converge as
   `f_stop` grows (output noise divided by a rolling-off `|H|^2`). Because the
   integrand is non-negative, extending `f_stop` can only **add** noise power:
   the truncation error is one-signed, it understates the noise, and it
   overstates every margin quoted from the `1 GHz` figures. Under a single-pole
   extrapolation, extending `onoise_total / gain_DC` to convergence would scale
   `tt_125c_1.80v` by about `2.4x` (`0.6032 -> ~1.44 mV rms`), larger than the
   `1.414x` removed here, and gives `1.0192 .. 1.4435 mV rms` across the 9
   corners (`tt_-40c_1.80v` `1.0192`, `ss_27c_1.80v` `1.1839`, `fs_27c_1.80v`
   `1.1858`, `tt_27c_1.62v` `1.1865`, `tt_27c_1.80v` `1.2003`, `ff_27c_1.80v`
   `1.2206`, `tt_27c_1.98v` `1.2383`, `sf_27c_1.80v` `1.2758`, `tt_125c_1.80v`
   `1.4435`). **That exceeds the ratified `<= 1.0148 mV rms` baseline at 9/9
   corners** (`tt_125c_1.80v` by `~42%`), so the baseline consequence is
   opposite to the band-limited `9/9` PASS headline. The extrapolation is an
   estimate from archived band-edge gains (reproduced by
   `sim/comparator-decision/comparator_campaigns/noise_drive.py`
   `band_limit_estimate()` and quoted in the archived record), not a
   measurement: no `f_stop` sweep (`10`/`100 GHz`) is archived, so the `f_stop`
   sensitivity is **not bounded** by this record. The reported
   `0.3934 .. 0.6111 mV rms` are band-limited figures at `1 GHz`, not
   converged input-referred noise, and no margin or stretch count in this
   record may be cited as a converged result.
   **Departure from the sibling.** `2AMLogic/gf180-sar-adc` grades total output
   noise divided by DC gain (`onoise_total / gain_DC`), the convergent
   estimator, with the same coupled `+/-0.5 V` drive
   (`spec/comparator-budget-memo.md` there, section 2.1). That sibling did not
   merely prefer the estimator: it *measured* the divergence of the pointwise
   input-referred integral (`474 uV` to `1 GHz`, `643 uV` to `10 GHz`,
   `662 uV` to `100 GHz`, all for one circuit) and adopted
   `onoise_total / gain_DC` on sampling physics -- a comparator samples its
   preamp output at the decision instant, so the physical quantity is the total
   integrated output noise referred back by the DC gain, which converged to
   `0.8%` from `1 GHz` to `100 GHz` there. This record does **not** argue
   against that reasoning: it keeps the pointwise `inoise_total` in its
   figures only because that is what the existing sky130 bench and
   `20261121-010219-75b91e8` already report, and bench continuity is a
   provenance reason, not a physical one. The archived `onoise/gain_1kHz`
   column (`0.3901 .. 0.6032 mV rms`) is the sibling-style figure at the same
   `1 GHz` edge and agrees to `0.9807 .. 0.9938` of the pointwise value;
   both are truncated at `1 GHz`. Choosing the estimator and bounding `f_stop`
   (a `klt sim` re-run to `10`/`100 GHz`, outside #1213's scope) are open
   items below and gate any re-mint.
2. **Hold every ratified spec bound unchanged.** `spec/target-spec.md`'s
   ratified `Comparator input-referred noise` row (`<= 1.0148 mV rms` baseline
   / `<= 0.5859 mV rms` stretch, DR-003 Item 4) was derived top-down from the
   10-bit SNR budget (`LSB/2` split three ways), not from the comparator bench,
   and does not move.
3. **Keep existing graded and composite citations conservative until operator
   ratification.** While `DR-029` is `proposed`, `signoff/block-manifest.json`
   continues to cite `20261121-010219-75b91e8` (`inoise_diff_rms =
   inoise_se_rms * sqrt(2)`, 9/9 PASS against baseline) and
   `sim/enob-estimate/run_enob.py` retains `COMPARATOR_NOISE_DIFF_V =
   0.8643e-3` (re-evaluating the composite root-sum-square at `0.6111 mV rms`
   changes mean/worst ENOB by only `+0.034 / +0.012 bit` -- `8.507 -> 8.541`
   and `7.755 -> 7.767 bit` -- because CDAC mismatch at `2.5256 mV rms`
   dominates). Existing `sim/` records remain untouched (append-only).
4. **Stretch (`<= 0.5859 mV rms`) remains UNMET.** Even without the `sqrt(2)`
   double-count, `tt_125c_1.80v` exceeds `0.5859 mV rms` (`0.6111 mV rms` on
   `inoise_total`, `0.6400 mV rms` on `klt sim` trapezoidal quadrature), and
   DR-004 Decision §2's standing caveat -- that the static integration-phase
   sub-model omits regenerative-phase noise from the cross-coupled latch pairs
   and reset PMOS -- remains in force. The `8/9` below-stretch and `39.8%`
   margin figures are `1 GHz`-band-limited (Decision §1 caveat); they are not
   claimed at convergence. The `f_stop` sensitivity is **one-signed**: widening
   the band can only add noise power, so it can only reduce those margins and
   the below-stretch count, never raise them. The estimated undercount
   (`~2.4x` at `tt_125c_1.80v`) is larger than the `1.414x` removed by this
   record, and the estimated converged figures (`1.0192 .. 1.4435 mV rms`)
   exceed the ratified `<= 1.0148 mV rms` baseline at 9/9 corners.

## Alternatives considered

- **Keep `sqrt(2) x inoise_total` as a conservative guardband.** Rejected as a
  measurement convention: an unphysical `sqrt(2)` factor conflates a referral
  bug with a regenerative-noise margin of unknown size. Keeping the graded
  citation conservative *only while `DR-029` awaits ratification* preserves
  gate discipline without mislabelling the physics.
- **Drive two independent sources (`Vinp AC 0.5`, `Vinn AC -0.5`) with
  `noise v(dip,din) Vinp`.** Rejected: ngspice's `.noise` ignores `Vinn`'s AC
  amplitude and excites `Vinp = 1 V, Vinn = 0 V`, silently reverting `.noise`
  to single-ended referral whenever `A_{cm->dm} != 0`.
- **Re-mint `signoff/block-manifest.json`'s `5.analog` envelope immediately
  before `DR-029` is ratified.** Rejected: replacing `0.9051 mV rms` with
  `0.6400 mV rms` inside the machine-graded sign-off manifest widens the
  reported spec margin before operator ratification of this record.

## Spec lines affected

None. `spec/target-spec.md`'s `Comparator input-referred noise` bounds
(`<= 1.0148 mV rms` baseline / `<= 0.5859 mV rms` stretch) and `RATIFIED`
status are unchanged.

## Consequences

- Every mutable citation of the `sqrt(2)`-converted comparator noise figure
  (`noise.py`, `sim/report/manifest.py`,
  `docs/chipalooza/challenge-4-proposal.md`, `signoff/README.md`,
  `sim/enob-estimate/run_enob.py`) now either points to
  `20261204-100428-0cb59e70` and this record or is confirmed unchanged while
  `DR-029` is `proposed` (`spec/target-spec.md`,
  `docs/characterization-report.md`, and `signoff/block-manifest.json`).
- Once ratified, a follow-up PR may update `testbench/klt/request.json` +
  `signoff/block-manifest.json` to grade balanced `inoise` without `sqrt(2)`
  and re-mint `sim/enob-estimate/` against `0.6111 mV rms`, **but only after**
  the regeneration-inclusive transient noise measurement of #350 exists (or a
  stated bound on the omitted regenerative-phase noise is recorded in its
  own decision record). Until then the `sqrt(2)`-converted figure is a
  numerical headroom against DR-004's acknowledged, still-unbounded
  regenerative-phase omission, and removing it would leave that omission
  unaccounted for. It is not the only unbounded term: the `1 GHz` band-edge
  truncation (Decision §1 caveat) is an opposite-sign under-count of
  estimated size `~2.4x` at `tt_125c_1.80v`, so neither error is a calibrated
  offset for the other. Ratifying this record changes the measurement convention;
  it does not by itself authorize the re-mint.
- Bad consequence: while `DR-029` is `proposed`, readers see both the legacy
  `sqrt(2)`-scaled graded number (`0.9051` / `0.8643 mV rms`) and the
  reconciled balanced number (`0.6400` / `0.6111 mV rms`) side by side.

## Open items

- Bound the `f_stop` sensitivity of the comparator AC noise figures (a `klt sim`
  re-run to `10`/`100 GHz`, appended as a new record) and decide the estimator
  (`inoise_total` pointwise vs `onoise_total / gain_DC`, the sibling's choice);
  both must precede any re-mint of a graded citation.
- Operator ratification of `DR-029`. The follow-on re-mint of the `5.analog`
  `klt sim` sign-off envelope on `tb_body_balanced.spice` without `sqrt(2)` is
  gated on the #350 measurement below (see Consequences).
- Full regeneration-inclusive transient noise verification (#350 / DR-004 Open
  items), which must inject `sigma_diff / sqrt(2)` per independent input side
  rather than `sigma_diff` per side.
