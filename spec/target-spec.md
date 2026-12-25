# sky130-sar-adc — target spec

**Status: supply flavour RATIFIED (2026-08-13, DR-001 via #1). `V_REF`,
LSB, resolution `N`, the CDAC unit-cap/array size, and the comparator
input-referred-noise budget RATIFIED (2026-08-19, DR-003 via #27). Sample
rate and the statistical rows (ENOB, INL/DNL — target values only) remain
DRAFT; the ENOB/INL-DNL target *values* now cite
[DR-007](decision-records/DR-007-revised-enob-inl-dnl-targets.md)'s
evidence-derived candidates (2026-08-28, proposed via #129) in place of the
original, un-evidenced draft numbers, still pending operator ratification. A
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
  matching-limited (sky130's own MIM local-mismatch model,
  `A_C = 2.8 %·µm`); the kT/C floor is `≈ 415×` looser and does not bind.

  **Update (2026-09-30, DR-019 via #496):** the unit-cap plate side is
  resized from `1.8988 µm` to `1.9000 µm` — the smallest 5 nm
  manufacturing-grid-legal side at or above this item's own matching floor.
  The old value could not satisfy sky130's 5 nm manufacturing grid (measured
  by `layout/halflsb-offset/`'s `klt precheck --grid-um 0.005` census, #495);
  [DR-019](decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md)
  reads the PDK's own shipped signoff DRC deck directly and finds the grid
  check is real and on by default for the metal/via layers that land on the
  plate, so the fix is a resize, not a waiver. `C_u` moves to `≈ 8.66 fF`
  (was `≈ 8.65 fF`); the array size (`2^9 = 512`/side) and every other
  DR-003 conclusion are unchanged. The re-derivation/re-layout this implies
  for `design/cdac/`, `layout/cdac-array/`, and `layout/halflsb-offset/` is
  tracked as its own follow-up issue, not done by DR-019 itself.
- **Comparator input-referred noise `≤ 1.0148 mV rms` (baseline, ENOB > 9.0)
  / `≤ 0.5859 mV rms` (stretch, ENOB > 9.5)** — one-third of the total
  non-quantization budget (equal three-way split with kT/C sampling noise
  and reference/distortion).
- **Corners: hold `−40/27/125 °C` as drafted (Option A of DR-003 Item 5)**,
  with the scope note DR-003 records: the only committed verification
  methodology when DR-003 was written was transistor-level ngspice SPICE
  (no OpenSTA/Liberty-based digital signoff step existed or was scheduled
  then; a coverage-limited digital STA step has since been committed — see
  the [digital STA record](../sim/digital-sta/records/20261017-194050-9522693.md)
  and the `declared_gap` discussion in `## Absolute limits` below), so the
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
  targets. **The evidence reports the DRAFT targets are not currently
  met** at the nominal (`tt`/27 °C/1.8 V) mismatch corner sampled: the CDAC
  mismatch Monte Carlo campaign's `klt yield` verdict is `0.825`/`0.925`
  empirical yield (N=40) against the `≤ ±1 LSB` target's `0.99` target
  yield, and the composite behavioral ENOB estimate is `8.491`
  bit (mean-case) / `7.749` bit (worst-case) against the `> 9.0` bit
  baseline target — both informational (the target values are DRAFT, not
  ratified), neither relaxed nor reinterpreted to force a pass, per
  `CLAUDE.md`'s "do not relax a spec line to make a result pass" rule.
  That evidence existing (or its shortfall) does not itself ratify or
  reject these target values; ratification (or a superseding decision
  record, if the targets prove unmeetable as currently designed) is a
  future decision record's job, not this one's.

  **Update (2026-08-28, DR-007 via #129):** that future decision record now
  exists. [DR-007](decision-records/DR-007-revised-enob-inl-dnl-targets.md)
  reads this same #29 evidence and proposes revised, evidence-derived
  candidate target values — `INL / DNL ≤ ±2.0 LSB` (was `≤ ±1 LSB`) and
  `ENOB > 7.5 bit` baseline / `> 8.0 bit` stretch (was `> 9.0`/`> 9.5`) — see
  the Target table below. DR-007 is **proposed**, not yet operator-ratified;
  it does not close the redesign path (a larger CDAC unit cap, quantified at
  roughly `9.9×` `C_u` in DR-007's "Alternatives considered") — that stays
  named as future work, not foreclosed by taking the lower-cost revised-target
  path now.

Full derivation, reproducible arithmetic (`spec/dr-003-support/calc.py`),
and the device-level evidence each number is read from:
[DR-003](decision-records/DR-003-numeric-spec-derivation.md).

## Target table

| Parameter | Target | Status | Carried from / note |
|---|---|---|---|
| Architecture | charge-redistribution SAR, differential, top-plate sampling | DRAFT | gf180-sar-adc |
| Resolution `N` | 10 bit | **RATIFIED** (DR-003 via #27) | confirmed vs area/ENOB tradeoff on sky130 (DR-003 Item 2) |
| Sample rate | provisional 100 kS/s–1 MS/s | DRAFT | not re-derived by DR-003; needs settling data (#24/#28) |
| ENOB | > 7.5 bit (target), stretch > 8.0 | DRAFT (target value, DR-007 candidate) | statistical row — MC evidence campaign complete (#29, `sim/enob-estimate/`); revised candidate proposed (DR-007 via #129, was `> 9.0`/`> 9.5`); ratification still open |
| INL / DNL | ≤ ±2.0 LSB (target) | DRAFT (target value, DR-007 candidate) | statistical — MC evidence campaign complete (#29, `sim/cdac-array-transfer/`), combined with #28's process corners; revised candidate proposed (DR-007 via #129, was `≤ ±1 LSB`); ratification still open |
| `V_REF` | `1.8 V` (= `V_DD`, at the rail) | **RATIFIED** (DR-003 via #27) | derived from the ratified 1.8 V core rail (DR-001) |
| LSB (differential) | `2·V_REF/2^N = 3.5156 mV` | **RATIFIED** (DR-003 via #27) | derived |
| Sampling cap (CDAC unit × array) | `C_u ≈ 8.66 fF` (`1.9000 µm` square plate, 5 nm-grid-legal), `2^9 = 512` positions/side | **RATIFIED** (DR-003 via #27; plate resized to a grid-legal side by DR-019 via #496) | matching-limited; kT/C floor is `≈ 415×` looser |
| Comparator input-referred noise | `≤ 1.0148 mV rms` (baseline) / `≤ 0.5859 mV rms` (stretch) | **RATIFIED** (DR-003 via #27) | `28.86 %` / `16.67 %` of LSB; one-third of the total non-quant budget |
| Kickback | `≤ 5 mV` peak pin disturbance into a `1 kΩ` series source impedance, single decision edge (target); stretch `≤ 2 mV` | DRAFT (new row, DR-011 candidate) | new row proposed (DR-011 via #361) against #346's baseline (`sim/comparator-decision/records/20260924-041815-afcb1b5.md`: `73.3673 mV`, `tt`/27 °C only — `≈ 14.7×` the target, `≈ 36.7×` the stretch); bound **adopted verbatim** from sibling `2AMLogic/sky130-comparator`'s DR-002-ratified row as a stated interim choice, not derived from this block's own budget; stated at the ratified corner set, evidenced at one point; ratification still open. Mitigation evaluated by [DR-014](decision-records/DR-014-comparator-kickback-mitigation-no-static-preamp.md) (#349): static preamp **not adopted** (DR-004 §1 stands) and no mitigation adopted yet. Row unchanged and still unmet, and the next gate is the common-mode / differential split (#390) |
| Gain error, systematic | `<= 1.42 LSB` span-referred (`<= 0.139 %` of full scale), untrimmed, excluding `V_REF` error | DRAFT (new row, DR-022 candidate) | proposed by [DR-022](decision-records/DR-022-cdac-gain-error-specified-not-sized.md) via #269; method ported from gf180-sar-adc DR-0012 (equal share with the mismatch term), value re-derived from DR-003 Item 3's `1.42 LSB`. Binding condition: the full ratified PVT corner set plus the MiM r+c corners, zero mismatch. Measured `8.2–8.3 LSB` at `tt`/27 °C at `1.80 V` and `1.62 V` (`sim/full-conversion-transient/records/20260912-011519-9aaf1ca.md`, schematic; the other corners and the r+c corners are unmeasured), about `5.8×` over. Recorded, not relaxed; closure is a later DR (DR-022 Open item 2). Ratification still open |
| Power | provisional, minimise at rate | DRAFT | report, don't pre-commit |
| Corners | −40/27/125 °C, ±10 % supply, sky130 process corners | **RATIFIED** (DR-003 via #27) | held as drafted; see the Liberty/STA scope note above |

## Absolute limits — PROPOSED 2026-11-13 (DR-026 via #834)

The ratified Corners row in the Target table specifies the required PVT
verification points (DR-003 via #27). Coverage depends on the bench. For
example, the [digital STA record](../sim/digital-sta/records/20261017-194050-9522693.md)
lists eight `declared_gap` rows (including TT/125 °C) and one
`graded_nearest_stock` row (TT/27 °C/1.80 V mapped to the 25 °C library). The
1.98 V upper supply point exceeds the published 1.95 V device model ceiling.

[DR-026](decision-records/DR-026-absolute-maximum-ratings.md) proposes the
limits below. Voltages use the pin's own domain return (`GND` for analog,
`VGND` for digital, per DR-010). At a crossing, check the pin against the
receiving domain's instantaneous rails and the pin-specific constraints below.
Row 14's ±15 mV historical allocation is informational. Joint qualification
of die-return motion and the pin windows on the current design is **open**.

| Pin / quantity | Limit | Kind of limit |
|---|---|---|
| `VDD` (analog supply) | 0 to `1.95 V` above `GND` | Local supply span. A digital low reaching `VGND` also requires `VDD − VGND ≤ 1.95 V`. Apply the [receiver checks](#internal-receiver-checks) at low and high levels in both domains. |
| `VPWR` (digital supply) | 0 to `1.95 V` above `VGND` (necessary receiver bound; the maximum supported span of the assembled digital rail is open and may be lower) | Local span for rail-to-rail clock drive. A digital high reaching `VPWR` also requires `VPWR − GND ≤ 1.95 V` at the analog receiver. Apply the [receiver checks](#internal-receiver-checks) at low and high levels in both domains. The limiting span for the 84 special NFETs remains open (DR-026, item 8). |
| 3a. `VINP`, `VINN` (analog inputs) | 0 to `1.95 V` above `GND`, never above `VDD` | Chosen body–source window. At midscale in hold, the drawn gate-to-input differences are −0.90/+0.90 V for 0/1.80 V clocks. Qualification also requires the internal switch voltages during sampling and hold. |
| 3b. `VCM` (common-mode input) | 0 to `1.95 V` above `GND`, never above `VDD` | Chosen body–source window. A 0.90 V common-mode drive meets this window at nominal supply. Allowable deviation for conversion performance remains open. Full-cycle qualification requires `BOT_OFF_P` (gates `VGND`/`VPWR`), `BOT_OFF_N` (`HALF_LSB_EN`/`HALF_LSB_ENN`) and `BPREF_P`/`BPREF_N` (`SAMPLE`/`SAMPLEB`) through acquisition and hold. |
| `VREFP`, `VREFN` (reference inputs) | 0 to `1.95 V` above `GND`, never above `VDD`. Keep `0 ≤ VREFP − VGND ≤ 1.95 V` at the fixed-gate PFET. | Chosen external windows. Check gate-to-reference and bottom-plate voltages at both select levels, including `HALF_LSB_EN` at `XMoff_n_refp`. Switching extrema remain open. |
| `CLK`, `RST_B` (digital inputs) | Between `VGND` and `VPWR`, at most `1.95 V` above `VGND` | Covers the rail-sourced flip-flop gates. Reset devices X15/X22/X26 require internal switching waveforms. In `xinv_clkcap`, X0 at clock low and X1 at clock high see −1.80 V and +1.80 V gate to drawn source (`CLKN`), respectively. The settled electrical `V_GS` pair (X0, X1) is (0, −1.80) V at low and (+1.80, 0) V at high on ideal rails. Switching with moving rails still needs verification. |
| `DOUT9..DOUT0`, `BUSY` (digital outputs) | For `VGND ≤ Vout ≤ VPWR` on powered rails with span ≤1.95 V, electrical `V_DS` is `Vout − VPWR` in [−1.95, 0] V for the PFET and `Vout − VGND` in [0, 1.95] V for the NFET. The PFET body-to-output bias also fits its drawn body–source window. | Keep host drivers high impedance during conversion, reset and power-off. Allowable injection or contention current, duration and power-off drive are **open**. |
| All 28 `sky130_fd_pr__cap_mim_m3_1` instance lines | `abs(Vplate1 − Vplate2) ≤ 5.0 V` | PDK model-validity bound for 20 CDAC, four front-end (bootstrap and sampling), and four top-level (offset and decoupling) instances. Worst-case differentials in the assembled ADC remain open (DR-026, item 9). |
| Pin undershoot below the domain return | **open — no PDK-published rating** | — |
| Operating temperature | **open — no PDK-published rating**. DR-003 specifies −40, 27 and 125 °C as verification points | — |
| Storage temperature | **open — no PDK-published rating** | — |
| ESD (HBM / CDM) and latch-up current | **open — no PDK-published rating** | — |
| `res_generic_po` terminal voltage | **open — the PDK publishes no bound** | — |
| Internal bootstrap nodes (`G_P`/`G_N` and the devices on them) | **open** — at TT/27 °C/1.98 V the [nine-corner front-end report](../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) gives the largest sampled `BOOST_P` (3.45918 V schematic, 2.98896 V extracted) | Device reliability requires evidence for the applied stress and lifetime, or a circuit change with verified terminal voltages (DR-026, item 6). |
| `VGND` − `GND` at the die pins | **open** for the current design with compliant pin drives | Informational historical allocation of **±15 mV** from the [earlier nine-corner run](../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md), which used a different PDK pin (open_pdks `c6d73a35`, not `f6eeac7d`), netlist (`6a0be472…`, not `3a519b41…`) and CDAC unit side (1.8988 µm, not 1.9000 µm) from the current design, with separate bonds and on-die decoupling during the 12 MHz midscale conversion (3.2–4.2 µs). The [current-design repeat](../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md) covers TT/27 °C/1.80 V only. The [informational TT Power record](../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md), minted from a dirty tree at `2b960af0` with ngspice defaults, reports simultaneous `min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV. These margins are not solver-converged. Physical clock crossings at either rail remain unverified. Nine-corner coverage and tolerance to imposed offsets remain open (DR-026, item 7). |
| `sky130_fd_pr__special_nfet_01v8` (84 devices in `dfrtp_1` on `VPWR`) | **open — bound not carried by DR-026** | — |
| `TOP_P` / `TOP_N` (internal summing nodes) | **open — no bound stated** | — |

<a id="internal-receiver-checks"></a>

**Internal receiver checks.** Compare `CLKN` at the comparator and
`SAMPLE_INT` at the sampling inverter against
`max(GND, VDD − 1.95 V) ≤ signal ≤ min(VDD, GND + 1.95 V)` throughout
switching. For a digital low at `VGND`, `VDD − VGND = (VDD − GND) − (VGND − GND)`.
A 1.95 V local analog span and a −15 mV return offset put −1.965 V across
the comparator reset PFET gates and sources. With archived ngspice 46 defaults at ideal-rail TT/27 °C/1.80 V,
five of 60 `SAMPLE_INT` samples fell below ground (up to 98.4 µV) and five
exceeded supply (up to 40 µV). The largest sampled gate–source magnitude
was about 1.80010 V. Solver convergence of the indicated crossings and
the extrema between sample times remain unresolved.
[Archived sample values](../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/ideal__tt_27c_1.80v.log#L3045-L3163)
For each comparator output
(`COMP_OUT`, `OUTN_NC`), XNOR X3/X7 require
`max(VGND, VPWR − 1.95 V) ≤ output ≤ min(VPWR, VGND + 1.95 V)` during
reset and evaluation. XNOR X0/X8 and mux X4/X5 require internal switching
waveforms. Joint PVT qualification remains open (DR-026).

**Operating range and stress ratings.** The table lists device model spans
and proposed drive windows. The ratified supply points are `1.62`, `1.80`
and `1.98 V`. The last is 30 mV above the published 1.95 V model ceiling.
A qualified operating range and pad stress ratings remain open (DR-026).

**Integration drive rule.** Reference-drive qualification under this rule
depends on the operator's rail and span decision (DR-026 Open item 10). For
the clock, reset and analog inputs, demonstrate positive margin from both
instantaneous die-pin bounds at every ratified corner, with valid logic
levels. For the references, positive margin at every ratified corner cannot
be shown while also delivering the ratified span: at nominal supply the two
outer margins sum to `(VDD − GND) − (VREFP − VREFN) = 1.80 − 1.80 = 0 V`.
Moving both references 5 mV inward gives `2 × 1.790 / 1024 = 3.496094 mV`
per differential LSB against the ratified 3.515625 mV. With both references strictly inside the analog rails, `VREFP − VREFN` must
be smaller than `VDD − GND`. A full 1.80 V reference span leaves zero
headroom on 1.80 V die rails. With common returns and `VREFP = VDD = 1.80 V`,
`XMoff_p_refp` has drawn `V_BS = 0 V`, within its published [−0.1, +1.95] V
span. The operator’s positive-margin rule creates the conflict with the
ratified `V_REF = V_DD` and differential LSB (3.515625 mV). The operator
must settle the supply and reference span before drive qualification. A smaller span changes the LSB. Preserving the span with
positive margin requires wider die rails. [DR-026 Open item 10](decision-records/DR-026-absolute-maximum-ratings.md#10-reference-span-and-integration-margin)

A resistor driving a MOS gate provides a settled offset only if current flows. A clamp requires pad I–V evidence at the proposed voltages.
In the informational TT/27 °C/1.80 V Power experiment (dirty tree
`2b960af0`, ngspice defaults), the ideal-rail clock had 0.000 mV margin.
The package model gave clock margins of −3.771 mV at the lower bound and
−4.566 mV at the upper bound. Both margins lack a solver convergence check.
In the November TT run, the fixed drives missed by 5.19 mV (`VREFP`), 4.51 mV (`VREFN`) and 5.34 mV
(`RST_B`). Those deficits describe the tested drives at one corner.
Qualification of a drive scheme and any pad excursion rating remain open
(DR-026, item 7, #409 and #836).

**What kind of limit `1.95 V` is, because it is not a damage threshold.**
It is the ceiling of the span SkyWater's own device documentation publishes
under the heading "Operating Voltages where SPICE models are valid" for
`sky130_fd_pr__nfet_01v8` and `sky130_fd_pr__pfet_01v8` — a *model-validity*
range, not a foundry absolute-maximum rating. The pinned PDK install
publishes no absolute-maximum table at all (DR-026 Context records the two
sweeps that establish this). The open rows above are open for that reason
and are named rather than filled.

**Bootstrap stress.** In the isolated sampling front end at TT/27 °C/1.80 V,
`XSd_p` has drain at `G_P` and source at `GND`. Its sampled `V_DS` at
409 ns is **3.2878 V** for `VINP/VINN = 1.6/0.2 V` and **2.6030 V** with
both inputs at 0.9 V. Both samples exceed the 1.95 V NFET model ceiling.
The nine-corner PEX bench measures the bootstrap rail `BOOST_P` during
acquisition. At the 243.433 ns sample it reports 3.28856 V schematic and
2.83668 V extracted at nominal supply. Its largest sampled values occur
at TT/27 °C/1.98 V, **3.45918 V schematic and 2.98896 V extracted**.
For PFET `XSe_p`, a simultaneous reading of `SAMPLEB` and both
diffusions is needed to quantify electrical gate–source stress.
Bootstrap reliability stays **open** until device-specific evidence supports
the stress duration and lifetime, or a circuit change brings terminal
voltages within supported limits, verified in the assembled ADC across
input levels, phases and ratified corners.
[Nine-corner PEX results](../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) · [409 ns front-end record](../sim/sampling-frontend/records/20261106-193500-8d6bce2.md) · [Terminal checks and qualification criteria](decision-records/DR-026-absolute-maximum-ratings.md#bootstrap-stress)

**Bootstrap risk, from device evidence.** At nominal supply the isolated
schematic gives `XSd_p V_DS = 1.6000 + 1.6878 = 3.2878 V`, 1.3378 V beyond
the model endpoint. The nine `boost_p_budget` schematic samples range from
3.11831 to 3.45918 V; those are node readings, and the terminal-stress
conclusion rests on the device measurement. See also the reference-headroom
decision (DR-026 Open item 10).

**One conflict this surfaces, recorded and not resolved** (DR-026 Open item
5): `1.95 V` is `1.5 %` *below* the ratified grid's top supply point of
`1.98 V`, so committed evidence at `tt_27c_1.98v` is reported outside the
span the PDK warrants its models over. The Corners row is **not** relaxed,
narrowed, or re-graded by this; the disposition is the operator's.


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
