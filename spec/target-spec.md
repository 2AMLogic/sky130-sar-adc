# sky130-sar-adc — target spec

**Status: supply flavour RATIFIED (2026-08-13, DR-001 via #1). `V_REF`,
LSB, resolution `N`, the CDAC unit-cap/array size, and the comparator
input-referred-noise budget RATIFIED (2026-08-19, DR-003 via #27). Sample
rate and the statistical rows (ENOB, INL/DNL — target values only) remain
DRAFT; the ENOB/INL-DNL target *values* now cite
[DR-007](decision-records/DR-007-revised-enob-inl-dnl-targets.md)'s
evidence-derived candidates (2026-08-28, proposed via #129) in place of the
original, un-evidenced draft numbers, still pending operator ratification
(DR-007's headroom and margin figures were qualified 2026-12-06: they describe
the legacy per-code-array campaign, not one converter; see DR-028 and #1201). A
Kickback row is added DRAFT (2026-09-24, proposed via #361) citing
[DR-011](decision-records/DR-011-comparator-kickback-target-row.md), whose
bound is adopted from a sibling canary as an explicit interim choice rather
than derived from this block's own budget — also pending ratification.**

- **Binding:** the supply flavour — 1.8 V core (`nfet_01v8`/`pfet_01v8`), digital
  on `sky130_fd_sc_hd`. Design, sim and layout may lock to it. See
  [the supply-flavour section](#the-one-that-gates-the-rest-supply-flavor--ratified-2026-08-13),
  including the **DR-002 tripwire** on input full-scale. Also binding:
  `V_REF`, LSB, resolution `N`, the CDAC unit-cap/array size, and the
  comparator input-referred-noise budget — ratified against
  [DR-003](decision-records/DR-003-numeric-spec-derivation.md). See
  [the numeric-rows section](#numeric-rows--ratified-2026-08-19) below.
- **Not binding:** sample rate, and the ENOB/INL-DNL *target values* pending
  operator ratification of [DR-007](decision-records/DR-007-revised-enob-inl-dnl-targets.md)
  (issue #129) — that record proposes revised candidate values from #29's own
  Monte-Carlo evidence campaign, superseding (as a target-spec.md *row*, not
  as evidence — #29's own records stand unedited) the original un-evidenced
  draft numbers. Each remains a starting point, to be confirmed, amended, or
  replaced by a further decision record under `spec/decision-records/`. Also
  not binding: the **Kickback** row, added DRAFT by
  [DR-011](decision-records/DR-011-comparator-kickback-target-row.md) (issue
  #361) — the first bound this block has had for its comparator's input-pin
  disturbance, adopted verbatim from the sibling `2AMLogic/sky130-comparator`
  canary's own ratified row as a stated interim choice, pending a bound
  derived from this block's own system-level budget. The measured baseline
  (`sim/comparator-decision/records/20260924-041815-afcb1b5.md`, 73.3673 mV
  at `tt`/27 °C) misses it by `≈ 14.7×`; that gap is recorded, not relaxed.

An agent must not treat the sample-rate row as settled, must not close a
`TBD` by porting gf180-sar-adc's 3.3 V figure, and must not relax a ratified
row to make a result pass.

## The one that gates the rest: supply flavor — RATIFIED 2026-08-13

**Settled.** The analog signal path, comparator, and SAR logic are built on the
**1.8 V core** (`nfet_01v8`/`pfet_01v8` and their Vt variants), with
`sky130_fd_sc_hd` as the digital library. Ratified by the operator in #1 on
2026-08-13 against
[`decision-records/DR-001-supply-flavor-scope.md`](decision-records/DR-001-supply-flavor-scope.md),
which moves `proposed → accepted`. Design, sim, and layout may lock to this.

gf180-sar-adc is a 3.3 V design (`V_REF = 3.3 V`); sky130's device menu is
different, and **gf180's 3.3 V does not carry over.** `V_REF`, the LSB, the
sampling-cap floor (kT/C), and the comparator input-referred-noise budget all
follow *from* the ratified rail and are still **TBD** — see the table below.
Ratifying the flavor does not ratify any of them.

Higher-voltage arrangements are **deferred by name**, per DR-001:

1. **5.0 V throughout** (`nfet_g5v0d10v5`/`pfet_g5v0d10v5`) — deferred as a
   separately-scoped block; not partially designed for here.
2. **"gf180-like" 3.3 V** (thick-oxide at 3.3 V, to reproduce gf180's `V_REF`
   numerically) — deferred.
3. **Mixed** (thick-oxide front end, 1.8 V core comparator and logic, level
   shifters at the boundary) — **deferred conditionally, and this one is a live
   tripwire.**

> ### ⚠ The DR-002 tripwire
>
> Deferral (3) is **not closed**. It becomes live **if and only if a ratified
> input full-scale exceeds the core rail.** This ratification is safe today only
> because `V_REF` is TBD-downstream of the flavor, not an input to it.
>
> If any later campaign or ratification proposes an input range above 1.8 V,
> **DR-001 does not cover it** — a follow-on **DR-002 must settle the
> pass-device flavor before any switch is drawn.** Per `CLAUDE.md` the
> pass-device flavor for an input range above the core rail is a ratification
> question, never an assumption. Do not treat this ratification as having
> pre-approved a wider input range.

## Numeric rows — RATIFIED 2026-08-19

**Settled.** `V_REF`, LSB, resolution `N`, the CDAC unit-cap/array size, and
the comparator input-referred-noise budget are ratified against
[`decision-records/DR-003-numeric-spec-derivation.md`](decision-records/DR-003-numeric-spec-derivation.md),
which moves `proposed → accepted`, per the operator's approval of the PR
resolving #27 (canary spec/DR ratification-via-PR standing policy,
2AMLogic/2am#357: "a builder drafts the ratification/DR as a PR on the
evidence, and the operator's PR approval is the ratification act"). The
ruling is DR-003's recommendation without modification:

- **`V_REF = V_DD = 1.8 V`** — at the rail, not above it. Does not trigger
  the DR-002 tripwire above (the full-scale stays at the ratified core rail).
- **LSB (differential) = `2·V_REF/2^N` = `3.5156 mV`**.
- **Resolution `N = 10`** — confirmed as drafted, not changed.
- **CDAC unit cap `C_u ≈ 8.65 fF`, `2^9 = 512` positions/side** —
  DR-003 sized the plate using the MIM mismatch coefficient `A_C = 2.8 %·µm`.
  Its selected capacitance was `≈ 415×` the `0.0209 fF` kT/C floor calculated
  at 125 °C for the original ENOB >9.0-bit budget.

  **Update (2026-09-30, DR-019 via #496):** the unit-cap plate side is
  resized from `1.8988 µm` to `1.9000 µm` on the 5 nm manufacturing grid.
  DR-019 used drawn dimensions. With the nominal `libs.ref` edge correction,
  that plate gives 1.4933 % unit mismatch, above DR-019's 1.4746 % ceiling.
  The smallest drawn side meeting that ceiling under this model at zero tolerance offset (`tol_m3 = 0`) is 1.925 µm.
  Applying the `res_high__cap_low` tolerance (`tol_m3 = −0.065 µm`) to the `libs.ref` equation gives `1.810 µm` effective (`1.5470 %` mismatch), requiring at least `1.990 µm` drawn on the 5 nm grid. The combined library at `f6eeac7` loads a different equation in `hl_mm`. Its cap-low parameter adds `0.055 µm`, giving `1.955 µm` effective and `0.47 / 1.955 = 0.2404 %` unit mismatch.
  Physical sizing awaits reconciliation of the mismatch models (DR-028).
  That 1.4746 % ceiling is DR-003 Item 3's, derived for the former
  `≤ ±1 LSB` criterion. Under DR-007's live `≤ ±2.0 LSB` candidate the same
  derivation gives a conditional ceiling of `2 × 1.4746 % = 2.9492 %`.
  DR-007 derived its candidate from the legacy per-code draws, so this
  arithmetic cannot establish plate margin.
  In #1201 the operator kept the converter ENOB and linearity candidates in
  draft pending converter measurements. The operator owns the DR-027 plate
  resize on PR #1036. Issue #1262 tracks the mismatch-model reconciliation
  described in [DR-028's open items](decision-records/DR-028-cdac-mc-deck-mult-weighting.md#open-items).
  The old value could not satisfy sky130's 5 nm manufacturing grid (measured
  by `layout/halflsb-offset/`'s `klt precheck --grid-um 0.005` census, #495);
  [DR-019](decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md)
  reads the PDK's own shipped signoff DRC deck directly and finds the grid
  check is real and on by default for the metal/via layers that land on the
  plate, so the fix is a resize, not a waiver. `C_u` moves to `≈ 8.66 fF`
  (was `≈ 8.65 fF`). DR-019 retained the array size of `2^9 = 512`
  positions per side. The re-derivation/re-layout this implies
  for `design/cdac/`, `layout/cdac-array/`, and `layout/halflsb-offset/` is
  tracked as its own follow-up issue, not done by DR-019 itself.
- **Comparator input-referred noise `≤ 1.0148 mV rms` (baseline, ENOB > 9.0)
  / `≤ 0.5859 mV rms` (stretch, ENOB > 9.5)** — one-third of the total
  non-quantization budget (equal three-way split with kT/C sampling noise
  and reference/distortion).
- **Corners: hold `−40/27/125 °C` as drafted (Option A of DR-003 Item 5)**,
  with the scope note DR-003 records: this repo's only committed
  verification methodology is transistor-level ngspice SPICE (no
  OpenSTA/Liberty-based digital signoff step exists or is scheduled), so the
  125 °C ceiling is unaffected today; any *future* Liberty/STA-based signoff
  of the SAR logic inherits a 100 °C ceiling automatically
  (`sky130_fd_sc_hd`'s characterized range) without needing to be
  re-litigated when that step is added.

**Not ratified by this record — still open, named explicitly, not
guessed:**

- **Sample rate** — the draft `100 kS/s–1 MS/s` row is not re-derived; no
  switch-`R_on`/settling data exists yet (needs a CDAC/switch netlist, #24,
  and a corner campaign, #28).
- **Item 1's worst-corner (`ss`, `−40 °C`) comparator headroom margin** —
  the nominal (`tt`, 27 °C) margin is `23.1 mV`, quantified against real
  sky130 device data (`spec/dr-003-support/vth_probe.spice`); the
  slow/cold-corner sweep did not converge while drafting DR-003 and is
  named as open work for the future comparator-topology DR, not asserted
  here.
- **A gain-error spec row** — DR-003 Item 3 found the ratified `C_u`'s
  total-array gain error (`1.42 LSB` at 3σ) would exceed 1 LSB *if* this
  spec carried a gain-error target. For the **systematic** half this is now
  proposed, not open:
  [DR-022](decision-records/DR-022-cdac-gain-error-specified-not-sized.md)
  (#269) specifies it as its own DRAFT row (see the target table) rather
  than removing it by resizing; the row is added by the PR that is DR-022's
  ratification vehicle and stays DRAFT until the operator ratifies it. The
  **mismatch** half (DR-003 Item 3's analytic `1.42 LSB`) still has no row
  and no Monte Carlo check; DR-022's Open item 3 owns it.
- **A comparator offset and/or dead-band (non-decision) spec row** — asked
  and **answered**, not merely unaddressed:
  [DR-020](decision-records/DR-020-comparator-offset-and-dead-band-spec-rows.md)
  (2026-10-02, proposed via #515) decides **no row yet**, closing the offset
  half of DR-004's own open item. Its evidence
  (`sim/comparator-decision/records/20261002-203719-c898d06.md`, a
  decision-boundary bisection over `Vindiff` at `tt`/27 °C and `ss`/−40 °C)
  bounds the **systematic** decision offset below `0.028 mV` and the
  non-decision band below `0.055 mV` — both `>30×` inside the ratified
  `1.7578 mV` half-LSB — so a row bounding either would gate nothing. The term
  that *would* need a row is the **random/mismatch** offset (stdev `97.08 mV`
  at the current `W = 4 µm` input pair,
  `sim/comparator-decision/records/20260821-071918-433a294.md`), and DR-020
  declines to set a number for it because two prerequisites are missing: a
  comparator-offset **allocation derived from DR-003 Item 4's error budget**
  (which covers noise only), and a **precise σ** (the existing one comes from
  the method DR-004 labels order-of-magnitude, at `N = 16`, at one corner).
  Post-layout (PEX) replication is the named trigger to supersede DR-020. The
  **regeneration-time** row DR-004 named alongside offset remains undecided by
  anything. Like the gain-error bullet above, this is a flagged
  spec-completeness gap with no invented row — recorded here so the question
  is not silently re-opened.
- **ENOB / INL-DNL target values** — unchanged by this ratification; they
  remain statistical rows gated on Monte-Carlo evidence (#29), per DR-003
  Item 6. **Evidence now exists** (issue #29: `sim/cdac-array-transfer/`
  Monte Carlo DNL/INL campaign, `sim/comparator-decision/` offset Monte
  Carlo campaign, `sim/enob-estimate/` behavioral-accelerated ENOB
  estimate) — see each record's own `klt yield` report against these DRAFT
  targets. At the nominal 27 °C, 1.8 V point, the legacy per-code CDAC deck
  yielded `0.825` for DNL and `0.925` for INL (N=40) against the former
  `≤ ±1 LSB` target at `0.99` yield. The composite ENOB estimate, which
  uses that deck’s INL, gave `8.491` bits mean-case and `7.749` bits
  worst-case against the former `> 9.0` bit baseline. On the Step 0 card,
  `MF=` inflated per-bit capacitance spread. DR-028 verifies the same
  mismatch equation in the archived `c6d73a3` card. The legacy deck
  draws a separate array at every code. DNL uses differences between
  adjacent codes, and INL uses a line through two endpoints. Both depend
  on covariance across codes. In an ideal unloaded bank, redrawing the array
  reduces step variance at the 255→256 carry and increases it at 384→385.
  The direction of bias in sampled peaks, converter yield and ENOB remains
  unmeasured. The historical shortfall
  stays open pending the single-array campaign (#1118) and the
  converter-level decision (#1201).

  **Update (2026-08-28, DR-007 via #129):** that future decision record now
  exists. [DR-007](decision-records/DR-007-revised-enob-inl-dnl-targets.md)
  reads this same #29 evidence and proposes revised, evidence-derived
  candidate target values — `INL / DNL ≤ ±2.0 LSB` (was `≤ ±1 LSB`) and
  `ENOB > 7.5 bit` baseline / `> 8.0 bit` stretch (was `> 9.0`/`> 9.5`) — see
  the Target table below. DR-007 is **proposed**, not yet operator-ratified;
  it does not close the redesign path (a larger CDAC unit cap) — that stays
  named as future work, not foreclosed by taking the lower-cost revised-target
  path now. DR-007's `9.9×` `C_u` sizing figure is withdrawn: it used a legacy
  peak-INL term as an RMS contribution (see DR-028). No replacement factor
  exists; the physical resize decision remains with the operator (#1036).

  **Evidence update (DR-028, proposed).** The #29 CDAC campaign used a
  separate array per code and `MF=` weighting. Its reported linearity yields
  describe that deck. The composite ENOB estimate inherits its INL term.
  The sampled single-array campaign for the as-built plate is pending (#1118).
  DR-007's headroom (`0.028` LSB DNL) and ENOB margins (`0.249` / `0.491` bit)
  are historical arithmetic on that legacy deck, not evidence that the
  candidates are met (qualified 2026-12-06); converter margin remains open (#1201).

Full derivation, reproducible arithmetic (`spec/dr-003-support/calc.py`),
and the device-level evidence each number is read from:
[DR-003](decision-records/DR-003-numeric-spec-derivation.md).

## Target table

| Parameter | Target | Status | Carried from / note |
|---|---|---|---|
| Architecture | charge-redistribution SAR, differential, top-plate sampling | DRAFT | gf180-sar-adc |
| Resolution `N` | 10 bit | **RATIFIED** (DR-003 via #27) | confirmed vs area/ENOB tradeoff on sky130 (DR-003 Item 2) |
| Sample rate | provisional 100 kS/s–1 MS/s | DRAFT | not re-derived by DR-003; needs settling data (#24/#28) |
| ENOB | > 7.5 bit (target), stretch > 8.0 | DRAFT (target value, DR-007 candidate) | DR-007 relaxed the earlier `> 9.0` / `> 9.5` targets using composite estimates with the legacy per-code CDAC INL term. Step 0 on `f6eeac7` measured excess per-bit sigma with `MF=` (about √weight, or 16× at the MSB). The legacy deck's per-code arrays leave the direction of bias in its composite ENOB unknown. In record `20261106-193045-7bdf8c4` the tone was limited to 0.25 V_REF peak differential (−12.04 dBFS) because larger amplitudes encounter DR-021's near-full-scale saturation. At 218.75 kHz input, 1 MS/s, tt/27 °C/1.8 V with noise and mismatch disabled, the converter gave 52.00 dB SNDR (8.345 tone-referred bits) and the ideal quantizer gave 50.89 dB (8.161 bits) on the same 32 samples. This 32-sample record cannot establish a converter ENOB advantage from the observed +0.184-bit difference. Extrapolating the quarter-scale tone to full scale puts even the ideal control above 10 bits and takes the converter into its known saturation region. Only the tone-referred values characterize this run. At 100 kHz and −0.02 dBFS, TI specifies 9.8 bits minimum for the 10-bit ADC101S101 and 7.8 minimum (7.9 typical) for the 8-bit ADC081S021. The 7.5-bit draft baseline sits below both. Comparable converter SINAD at the claimed swing, supply and sample rate remains open (#1201, DR-028). [ADC101S101, p. 4](https://www.ti.com/lit/ds/symlink/adc101s101.pdf) · [ADC081S021, p. 5](https://www.ti.com/lit/ds/symlink/adc081s021.pdf) |
| INL / DNL | ≤ ±2.0 LSB (target) | DRAFT (target value, DR-007 candidate) | DR-007 relaxed the earlier `≤ ±1 LSB` target using #29's per-code draws. Step 0 measured excess bit variance with `MF=`. Redrawing the array independently at each code removes covariance and can raise or lower step variance, depending on the transition. The bias in sampled peaks and converter-wide yield remains unmeasured. #1118 samples 22 of 512 sub-array codes per draw. At 125 °C, `tt_mm`, 1.8 V, seed 1 and 500 ns, the mismatch-disabled bench failed its 0.25 ADC LSB control budget at design switch width (0.4424 ADC LSB peak INL). The 10× switch-width diagnostic gave 0.00181 ADC LSB at the same point. Hot INL and joint mismatch yield remain unqualified (#1230, precision replay `20261206-130142-835b0a09`). For an ideal unloaded sign-gated 512-unit bank at code 256, first-order mismatch gives 3σ DNL = `3·√511·σ_u` (0.999 / 1.013 / 0.160 ADC LSB) and 3σ INL = `3·√(256·255/511)·σ_u` for the line through codes 0 and 511 (0.4997 / 0.5063 / 0.0802 ADC LSB) at DR-019 drawn (`1.4737 %`), nominal edge-corrected `libs.ref` (`1.4933 %`), and Step 0 (`0.2366 %`), before top-plate loading and deterministic residuals. In 5,000 gf180 trials, the spread (3σ) of the signed error at each trial’s worst code was 1.15× the code-256 spread for DNL and 1.62× for INL. The sky130 full-code peaks remain unmeasured. The ±2 LSB candidate admits DNL at or below −1 LSB and therefore cannot guarantee positive code widths or monotonicity. A 10-bit no-missing-codes guarantee remains open. Qualifying converter linearity requires peak errors and positive widths across all 1,024 codes at the claimed conditions (#1201, DR-028). #28 covers deterministic process corners. [gf180 full-ramp statistics](https://github.com/2AMLogic/gf180-sar-adc/blob/3970394/sim/mc-cdac-mismatch/runs/20260801-093800-c033611/summary_n5000.json) |
| `V_REF` | `1.8 V` (= `V_DD`, at the rail) | **RATIFIED** (DR-003 via #27) | derived from the ratified 1.8 V core rail (DR-001) |
| LSB (differential) | `2·V_REF/2^N = 3.5156 mV` | **RATIFIED** (DR-003 via #27) | derived |
| Sampling cap (CDAC unit × array) | `C_u ≈ 8.66 fF` (`1.9000 µm` square plate, 5 nm-grid-legal), `2^9 = 512` positions/side | **RATIFIED** (DR-003 via #27, grid-legal resize by DR-019 via #496). | Mismatch sizing basis under reconciliation (DR-028). DR-003’s selected unit capacitance was `≈ 415×` its `0.0209 fF` kT/C floor at 125 °C under the original ENOB >9.0-bit budget. Evidence update (DR-028): DR-019 uses drawn dimensions for 8.6640 fF and 1.4737 % unit mismatch. The nominal `libs.ref` card includes `m3_dw = −0.025 µm`, giving a 1.875 µm effective side, 8.45625 fF and 1.4933 % mismatch, above DR-019's 1.4746 % ceiling. Meeting that ceiling requires at least 1.925 µm drawn on the 5 nm grid under this model at zero tolerance offset (`tol_m3 = 0`); applying the `res_high__cap_low` value of `tol_m3 = −0.065 µm` to that `libs.ref` model gives 1.810 µm effective (1.5470 % mismatch), requiring at least 1.990 µm drawn. In the DR-028 two-array bench, where both banks switch at the MSB carry, the 1.4737 % drawn-side assumption gives an ideal unloaded 3σ DNL of 1.41 ADC LSB. That figure is specific to the bench. In the converter the sign bit gates the banks, so one bank switches at a fixed sign and the ideal unloaded (`C_total = 512 C_u`) first-order 3σ MSB-carry DNL is 0.999 ADC LSB under DR-019's drawn-side 1.4737 % assumption (1.013 ADC LSB at the edge-corrected `libs.ref` as-built 1.4933 %); converter margin also depends on top-plate parasitic loading (`sim/top-plate-cpar/records/20261101-183325-60421e38.md` measures `3.962 C_u`/side at nominal, step attenuation `512/515.962`) and deterministic carry error, and the sign boundary is evaluated separately (DR-028). At the same geometry the Step 0 combined card (`f6eeac7`) predicts 8.4050 fF and 0.2293 % at the nominal capacitor corner (`parameters_cap_nom`, the `tt`/`tt_mm` sections Step 0 loaded). In the combined `hl_mm` section, `parameters_cap_low` gives `sw_cap_mim_dw = +0.055 µm`, so the effective side is 1.955 µm and the unit mismatch is 0.2404 %. The `parameters_cap_low` / `parameters_cap_high` sections shift `sw_cap_mim_ca` by about −11 % / +11.5 % and `sw_cap_mim_dw` by ∓95 nm, giving `C_u` of 6.80 fF / 10.26 fF (−19 % / +22 % against 8.4050 fF) at the same drawn plate, so the nominal combined-card gaps of 3.0 % against DR-019 and 0.61 % against `libs.ref` depend on corner. The operator owns the DR-027 plate resize on PR #1036. Issue #1262 tracks the mismatch-model reconciliation described in [DR-028’s open items](decision-records/DR-028-cdac-mc-deck-mult-weighting.md#open-items). |
| Comparator input-referred noise | `≤ 1.0148 mV rms` (baseline) / `≤ 0.5859 mV rms` (stretch) | **RATIFIED** (DR-003 via #27) | `28.86 %` / `16.67 %` of LSB; one-third of the total non-quant budget |
| Kickback | `≤ 5 mV` peak pin disturbance into a `1 kΩ` series source impedance, single decision edge (target); stretch `≤ 2 mV` | DRAFT (new row, DR-011 candidate) | new row proposed (DR-011 via #361) against #346's baseline (`sim/comparator-decision/records/20260924-041815-afcb1b5.md`: `73.3673 mV`, `tt`/27 °C only — `≈ 14.7×` the target, `≈ 36.7×` the stretch); bound **adopted verbatim** from sibling `2AMLogic/sky130-comparator`'s DR-002-ratified row as a stated interim choice, not derived from this block's own budget; stated at the ratified corner set, evidenced at one point; ratification still open. Mitigation evaluated by [DR-014](decision-records/DR-014-comparator-kickback-mitigation-no-static-preamp.md) (#349): static preamp **not adopted** (DR-004 §1 stands) and no mitigation adopted yet. Row unchanged and still unmet, and the next gate is the common-mode / differential split (#390) |
| Gain error, systematic | `<= 1.42 LSB` span-referred (`<= 0.139 %` of full scale), untrimmed, excluding `V_REF` error | DRAFT (new row, DR-022 candidate) | DR-028 historical budget-arithmetic check: DR-022 selected a 1.42 LSB allocation from DR-003 Item 3's historical budget arithmetic (`3 × 32 × σ_u`). Substituting DR-019's drawn-side `σ_u = 1.4737 %` gives `1.4148 LSB` (`1.41 LSB` rounded), nominal edge-corrected `libs.ref` (`tol_m3 = 0`, `w_c = 1.875 µm`, `σ_u = 1.4933 %`) gives `1.4336 LSB`, and `libs.ref` with the `res_high__cap_low` tolerance (`tol_m3 = −0.065 µm`, `w_c = 1.810 µm`, `σ_u = 1.5470 %`) gives `1.4851 LSB`; the combined-library `hl_mm` model predicts `σ_u = 0.2404 %` at cap-low. Because bank endpoint span scales as `S / (S + T + C_par)` (a change in switched capacitance `S` also changes the denominator), `3 × 32 × σ_u` is historical budget arithmetic rather than a loaded-ratio span sensitivity and cannot assess physical gain-error margin; those numbers show only how DR-022's budget arithmetic shifts with the mismatch model, leaving the mismatch basis of the allocation open. Direct comparison to whole-part gain limits also requires accounting for the excluded reference error. The operator owns the physical plate decision on PR #1036, pending the mismatch-model reconciliation tracked in #1262. Proposed by [DR-022](decision-records/DR-022-cdac-gain-error-specified-not-sized.md) via #269; method ported from gf180-sar-adc DR-0012 (equal share with the mismatch term), value re-derived from DR-003 Item 3's `1.42 LSB`. Binding condition: the full ratified PVT corner set plus the MiM r+c corners, zero mismatch. DR-022 inferred gains of `0.99200` and `0.99190` from opposite midscale bit-8 trial steps in two schematic variants, cross-checked against bits 7–4, at `tt`/27 °C and `1.80 V` and `1.62 V` respectively (`sim/full-conversion-transient/records/20260912-011519-9aaf1ca.md`). The span-referred estimate `1024 × (1 − g)` gives `8.2–8.3 LSB`, about `5.8×` the allocation. Converter endpoint span remains unmeasured. The separate 13-corner AC sweep measured top-plate parasitic capacitance (`sim/top-plate-cpar/records/20261101-183325-60421e38.md`). Recorded, not relaxed; closure is a later DR (DR-022 Open item 2). Ratification still open |
| Power | provisional, minimise at rate | DRAFT | report, don't pre-commit |
| Corners | −40/27/125 °C, ±10 % supply, sky130 process corners | **RATIFIED** (DR-003 via #27) | held as drafted; see the Liberty/STA scope note above |

## What T1 (bronze) will require of this block

Per `klayout-tools/docs/design-evidence-tiers.md`: schematic + regenerated
netlist; DRC clean; LVS match; full PVT corner sim vs **this table's ratified
rows**; **Monte-Carlo** on the statistical rows (ENOB, INL/DNL, offset) with
seed + sample count + negative control; post-layout (extracted) re-sim; a
characterization report; testbenches shipped; repo hygiene. `V_REF`, LSB,
`N`, the CDAC unit-cap/array size, the comparator noise budget, and the
corner set are ratified (DR-003 via #27) and evidence may be recorded
against them now; sample rate, the ENOB/INL-DNL *target values*, and the
Kickback row (DR-011 via #361) and the systematic gain-error row
(DR-022 via #269) remain DRAFT and nothing against those
specific rows is claimable until a future record ratifies them. Ratifying
Kickback additionally obliges a full-corner kickback campaign — today's
evidence is a single `tt`/27 °C point (see DR-011's Consequences §5).

## Non-goals (draft)

Not taped out, no tier claimed. Not a port of gf180's *numbers* — a port of its
*block class and method*; the sky130 numbers are re-derived here.
