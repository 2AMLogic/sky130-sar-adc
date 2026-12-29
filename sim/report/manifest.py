"""Structured citation data for the aggregated characterization report
(issue #30, T1 item 8). Kept separate from sim/report/generate.py's
rendering/freshness logic so the *evidence-selection* decision (which
record substantiates which spec/target-spec.md row) is a reviewable data
structure, not buried in string-formatting code.

Each row below names the exact evidence record(s) sim/report/generate.py
resolves and re-extracts fields from at generation time (Record ID,
Overall, Corner matrix run / Statistical convention, Supersedes) --  see
that module's docstring for why this counts as "regenerating from the
records" rather than hand-transcribing their contents, and for the
mechanical freshness check every ``sim_citations`` path is run through.

Do not add a citation here without having read the record it names --
this file is provenance, not a template.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Row:
    id: str
    spec_row: str
    status: str  # verbatim from spec/target-spec.md's own Status column
    conditions: str
    verdict: str
    notes: str
    sim_citations: tuple[str, ...] = field(default_factory=tuple)
    layout_citations: tuple[str, ...] = field(default_factory=tuple)


ROWS: tuple[Row, ...] = (
    Row(
        id="architecture",
        spec_row="Architecture",
        status="DRAFT",
        conditions="N/A -- descriptive/topology row, not a numeric pass/fail claim.",
        verdict="N/A (DRAFT, descriptive row)",
        notes=(
            "Implemented as charge-redistribution SAR, differential, top-plate "
            "sampling (`design/sar_adc_top.sch`, `design/cdac/cdac_array.sch`, "
            "`design/sampling_frontend.sch`, `design/comparator.sch`, "
            "`design/sar_sequencer.sch`) -- matches the DRAFT row's description. "
            "Not ratified, so there is no pass/fail verdict to render; listed here "
            "for coverage honesty (every target-spec.md row appears, including "
            "unratified/unmeasured ones, per this report's own acceptance criteria)."
        ),
    ),
    Row(
        id="resolution-n",
        spec_row="Resolution `N`",
        status="RATIFIED",
        conditions=(
            "Full ratified corner set: process {ff, fs, sf, ss, tt} x "
            "temperature {-40, 27, 125} C x supply {1.62, 1.8, 1.98} V, "
            "9 one-at-a-time points (sim/README.md 'Corner-grid shape')."
        ),
        verdict="PASS (9/9 corners)",
        notes=(
            "Confirms MSB-first bit-by-bit capture of all 10 output bits, correct "
            "clock/phase sequencing, and the ring sequencer's auto-restart, at "
            "every bound corner. The CDAC array's own 9-bit sub-array realizes "
            "only 512 positions/side; the 10th (sign) bit comes from the "
            "top-level differential structure, per "
            "`sim/cdac-array-transfer/records/20261228-204819-976fcee7.md`'s own "
            "'UNITS / scope note' -- not independently re-verified by this row's "
            "own citation."
        ),
        sim_citations=("sim/sar-sequencer-behavioral/records/20261226-100508-a6cd11f5.md",),
    ),
    Row(
        id="sample-rate",
        spec_row="Sample rate",
        status="DRAFT",
        conditions=(
            "All four constituent mechanisms have now been probed "
            "individually; none of these campaigns is a sample-rate "
            "measurement. (a) CDAC-array bottom-plate-switch settling: "
            "now PVT-complete (the full ratified OAT grid, 9 "
            "one-at-a-time points). (b) Comparator decision "
            "(regeneration) delay: the full ratified OAT grid (process "
            "{ff, fs, sf, ss, tt} x temperature {-40, 27, 125} C x supply "
            "{1.62, 1.8, 1.98} V, 9 one-at-a-time points), now PVT-complete "
            "after issue #175's reset-integrity topology fix (DR-004 "
            "Amendment A). (c) Sequencer CLK-to-phase-output logic delay: "
            "now ALSO PVT-complete (the same full ratified OAT grid, 9 "
            "one-at-a-time points), covering all 11 ring-sequencer phase "
            "transitions at every point (99 phase measurements). (d) "
            "Sampling front end acquisition (a new "
            "worst-case, rail-to-rail differential input value acquired "
            "once SAMPLE re-asserts): now ALSO PVT-complete (the same full "
            "ratified OAT grid, 9 one-at-a-time points), one step direction. "
            "All four mechanisms are now PVT-complete. Issue #236 fixed the "
            "sampling front end's own acquisition mechanism (the fourth) "
            "after it was found to fail the DR-006 phase budget at every "
            "ratified corner; re-measured against the full grid, it now "
            "clears the budget at all 9. Mechanism (d) has additionally been "
            "taken to the same 9-point grid at the ASSEMBLED top-plate load "
            "(the sampling front end AND the real CDAC array on TOP_P/TOP_N, "
            "as design/sar_adc_top.sch wires them -- roughly double the "
            "capacitance the front-end-only grid above carries), which is "
            "the load the top level actually presents (issue #469)."
        ),
        verdict=(
            "UNMEASURED as an end-to-end sample-rate figure (four "
            "mechanisms probed individually, not combined); all four "
            "mechanisms are now PVT-complete AND all four now clear the "
            "DR-006 worst-case phase budget at every ratified corner -- "
            "CDAC settling and sequencer logic delay by a wide margin, "
            "comparator decision delay PASSes its own reset-integrity "
            "control (9/9 corners HELD) and also clears the budget at "
            "every corner, and the sampling front end's own acquisition "
            "(the sole mechanism that previously failed at every corner) "
            "now also clears it at all 9, after issue #236's circuit fix, "
            "AND clears it at all 9 again when re-measured at the assembled "
            "front-end + CDAC top-plate load rather than the front end "
            "alone (worst case 0.928 mV at `tt_27c_1.62v`, 0.53x the "
            "provisional differential half-LSB reference scale, against the "
            "front-end-only grid's 0.380 mV at the same corner). "
            "Separately (issue #254): the first WHOLE-ADC transient (not a "
            "per-mechanism probe) drove the committed `design/sar_adc_top."
            "spice` through complete conversions at the DR-006 worst-case "
            "12 MHz clock across the full ratified 9-corner grid; its "
            "12-CLK-period phase structure (BUSY/PH_SAMPLE timing) PASSED "
            "at 8/9 corners (informational -- this experiment binds no "
            "spec row), but code correctness FAILED at 9/9 corners (every "
            "DC input at every corner captured the saturated code 1023), "
            "so no end-to-end sample rate could be derived from it either "
            "-- see the Findings entry below and issue #259. After issue "
            "#257's capture-timing fix (`comparator.CLK` driven from "
            "`CLKN`) the same campaign re-run reports the phase structure "
            "at 9/9 corners and an input-tracking (no longer saturated) "
            "code, worst error 910 -> 384 LSB -- but still not the correct "
            "code at any corner, so this row stays UNMEASURED; the "
            "remaining defect is the SAR search itself, tracked in #263."
        ),
        notes=(
            "No end-to-end sample-rate campaign exists. All four of its "
            "input terms have now been probed separately, and this row "
            "reports all four honestly rather than adding them up. (a) The "
            "CDAC array's own switch-R_on/top-plate settling is now "
            "PVT-complete, re-qualified under the current `open_pdks` pin by "
            "issue #811's batch replay of the same 54 decks: binding (slowest) "
            "corner `tt_27c_1.62v`, bit 8 "
            "(rise) at 13.2466 ns, 6.3x inside the DR-006-derived "
            "83.333 ns worst-case phase budget; fastest corner "
            "`tt_27c_1.98v` at 10.3138 ns (8.1x); worst-to-best spread "
            "across the whole grid only 1.28x, and the tt/27C/1.8V point "
            "reads 11.3994 ns -- the pre-DR-019 single-corner record's own "
            "11.3861 ns plus the +0.117% the resize predicts (tau_i is "
            "linear in C_u, and that record measured the 1.8988 um plate). "
            "Eight of the nine corners read the predecessor's settling time "
            "at its five decimals; `ff_27c_1.80v` moved 10.51210 -> "
            "10.54450 ns (+0.03240 ns, +0.31%), which is neither the binding "
            "nor the fastest corner and is tracked in issue #1361. "
            "All 9/9 corners clear the budget. A secondary, non-gating "
            "finding: the smallest-swing diagnostic row (bit 0, ~0.2% of "
            "VDD swing) failed to produce a 99%-settling crossing at 5/9 "
            "corners -- root-caused (not asserted without evidence, "
            "confirmed window-invariant out to 300 ns) to a small, "
            "genuine, already-converged offset between the real simulated "
            "circuit and the analytic closed-form ideal (order 0.1-0.3 mV, "
            "plausibly charge-injection/subthreshold-leakage) that is "
            "negligible against bit 8's own ~1.8 V swing but exceeds 1% of "
            "bit 0's own ~4 mV swing at some corners; bit 8 (the array's "
            "own true worst case per its tau_i(i) = R_on * C_i * "
            "(1 - C_i/C_total) shape) crossed cleanly at all 9/9 corners, "
            "so this curiosity does not affect the worst-case finding. "
            "(b) The comparator's own decision "
            "delay is now PVT-complete: issue #175 (DR-004 Amendment A) "
            "moved the cross-coupled NMOS latch pair's sources off "
            "hard-wired GND onto the input pair's own precharged drain "
            "nodes, closing the reset-integrity defect the prior pass "
            "surfaced (Vindiff = 0 mV control now HELD at all 9 ratified "
            "corners, 0.00 uA reset-phase static current at every corner). "
            "All 27/27 input-driven decision points resolved within the "
            "15.0 ns evaluate window; binding corner `tt_27c_1.62v` at "
            "Vindiff = +0.5 mV, decision delay 4.3575 ns, 19.1x inside the "
            "DR-006-derived 83.333 ns worst-case phase budget (headroom "
            "against a DRAFT figure, not a pass against a ratified line). "
            "(c) The SAR sequencer's own CLK-to-phase-output logic delay is "
            "now PVT-complete across all 11 of its own ring-sequencer phase "
            "transitions at all 9 ratified corner points (99 phase "
            "measurements, all producing a valid crossing), re-qualified "
            "under the current `open_pdks` pin by issue #811's batch "
            "replay of the same decks: binding "
            "(slowest) corner `ss_27c_1.80v`, phase b1 at 0.4235 ns, 196.8x "
            "inside the DR-006-derived 83.333 ns worst-case phase budget; "
            "fastest corner `tt_27c_1.98v` at 0.2486 ns (335.2x); "
            "worst-to-best spread across the whole grid only 1.70x, and the "
            "tt/27C/1.8V point reproduces the single-corner record's own "
            "0.3123 ns exactly. Seven of the nine corners read the "
            "predecessor's delay at its five decimals; the other two moved "
            "by +0.00145 ns (`ff_27c_1.80v`) and -0.00022 ns "
            "(`ss_27c_1.80v`). Slow process and low supply are the two "
            "slow directions; temperature is nearly inert (0.3211 ns at "
            "-40 C vs. 0.3038 ns at 125 C). All 9/9 corners clear the "
            "budget by more than two orders of magnitude -- by far the "
            "smallest of the four mechanisms measured, and not the "
            "bottleneck at any ratified corner. (d) The sampling front end's "
            "own acquisition of a NEW worst-case (rail-to-rail) differential "
            "input value, once SAMPLE re-asserts, was first bounded at ONE "
            "corner (tt/27C/1.8V): the fast early settling (50%/90% of the "
            "way to the new value) is sub-ns on both nodes, but a slow "
            "secondary settling tail -- traced to the bootstrap precharge "
            "PFET `Sa`'s imperfect off-state once `BOOST_x` is driven above "
            "VDD, letting the boosted gate droop over tens of ns -- left a "
            "residual 23.43 mV (single-ended, worst node) still uncorrected "
            "83.333 ns after the acquiring edge, ~13.3x the provisional "
            "differential LSB's half-step. That single-corner finding has "
            "since been taken to the FULL ratified PVT grid (9 "
            "one-at-a-time points): every one of the 9 corners exceeds the "
            "half-LSB reference scale, confirming the mechanism is not a "
            "corner-specific artifact. Binding corner `tt_27c_1.62v`: "
            "TOP_P residual 67.19 mV, 38.2x the half-LSB, 2.9x worse than "
            "the tt/27C/1.8V baseline point; best corner `tt_27c_1.98v`: "
            "9.00 mV, 5.1x the half-LSB. Issue #236 fixed this: "
            "instrumenting `BOOST_x` directly found two independent "
            "limiters. (1) The bootstrap precharge PFET `Sa`'s gate was "
            "tied to `SAMPLE` (a VDD-level signal) while `Sa`'s own source "
            "is `BOOST_x` (driven to ~VIN+VDD during sampling) -- V_sg = "
            "BOOST_x - VDD ~= VIN, an ON device discharging the boosted "
            "node throughout the sample phase, not the leaky-off device "
            "originally assumed. Re-gating `Sa` from the switch's own gate "
            "node `G_x` instead (already GND during hold, shorted to "
            "`BOOST_x` during sampling) makes `Sa` genuinely off. (2) With "
            "(1) applied, the common-mode reference transmission gate "
            "`Cmswn`/`Cmswp` -- in series with `Csamp` via the floating "
            "`BPREF_x` node -- was the limiter that remained; widened from "
            "W=1um to W=16um. Re-measured against the full ratified PVT "
            "grid with both fixes applied: ALL 9/9 corners now clear the "
            "DR-006 worst-case (12 MHz) phase budget, worst case "
            "`tt_27c_1.62v` at 0.380 mV (~0.2x the half-LSB) vs. that same "
            "corner's pre-fix 67.190 mV (~38.2x). This mechanism is no "
            "longer the standout bottleneck of the four -- all four now "
            "clear the budget at every ratified corner. **That grid reads "
            "the front-end fragment ALONE, and issue #469 re-ran it at the "
            "load the top level actually presents**: `sim/sampling-cdac-"
            "handoff/`'s combined circuit ties the same TOP_P/TOP_N to the "
            "real CDAC array as well, adding the array's own ~4.43 pF/side "
            "of bit capacitance to the front end's own ~4.43 pF/side. Same "
            "stimulus, same probe instants, same 9 ratified points, only the "
            "load differs: ALL 9/9 corners still clear the budget, binding "
            "corner `tt_27c_1.62v` at 0.928 mV (0.53x the half-LSB "
            "reference scale) against the front-end-only grid's 0.380 mV at "
            "that same corner, every other corner at or below 0.054 mV. The "
            "doubled load therefore costs a factor ~2.4 at the binding "
            "corner and still lands inside the reference scale everywhere, "
            "which is what makes mechanism (d)'s PVT-complete status a "
            "statement about the assembled load rather than about the front "
            "end in isolation. The one pre-existing combined-load figure in "
            "the tree (5.33 mV single-ended at a single directional `ss` "
            "point, pre-#236, and a different quantity -- the error at the "
            "end of a 400 ns SAMPLE window, not the residual at the DR-006 "
            "budget) is retired by that grid rather than by argument. Three things this "
            "fix touches are explicitly NOT yet re-derived: "
            "`sim/vcm-drive-budget/`'s R_source/C_decouple budget (a wider "
            "`Cmsw` draws more peak current from the shared `VCM` rail), "
            "and `layout/sampling-frontend/`'s LVS match and "
            "`layout/sar-adc-top/`'s composition of it (both now stale "
            "against the new `Sa` gate net and `Cmsw` width) -- tracked as "
            "issue #245. Named as open work by spec/target-spec.md's "
            "own 'Not ratified by this record' list (#24/#28); DR-006's "
            "1.2-12 MHz clock range remains a mechanical consequence of "
            "this DRAFT row, not a derived result. (e) Issue #254's "
            "`sim/full-conversion-transient/` campaign is the first to "
            "drive the whole assembled `sar_adc_top` netlist (all four "
            "sub-blocks together, real comparator, real sequencer) rather "
            "than one mechanism in isolation. Its own phase-timing check "
            "(BUSY high during EOC, low again by the next conversion's "
            "SAMPLE phase -- the same 12-CLK-period structure "
            "`sim/sar-sequencer-behavioral/` proved against an IDEAL "
            "COMP_OUT stimulus) reproduces at 8/9 ratified corners "
            "(`ff_27c_1.80v` is the one exception), corroborating (a)/(c) "
            "above at the whole-ADC level. But the captured DOUT9..DOUT0 "
            "code itself is wrong at all 9/9 corners (every DC input "
            "saturates to code 1023) -- a NEW, whole-ADC-only finding none "
            "of the four isolated mechanisms above could have surfaced, "
            "since each drives its own sub-block with an ideal stimulus "
            "for every OTHER sub-block. A `--mechanism-probe` diagnostic "
            "(delaying the comparator's own capture-clock edge relative to "
            "its strobe, testbench-only, not a committed design change) "
            "produces different, non-saturated codes at the same input "
            "set, pointing at a comparator-decision-capture timing "
            "relationship in `design/sar_adc_top.sch`'s wiring as the "
            "likely mechanism -- filed as issue #259 rather than asserted "
            "here as a root cause. This finding does not change (a)-(d)'s "
            "own per-mechanism PASS verdicts against the DR-006 phase "
            "budget; it shows those four passing budgets are not "
            "sufficient for the assembled ADC to produce a correct code, "
            "which is exactly why this row remains UNMEASURED rather than "
            "closed out. (f) Issue #258 then made "
            "`design/sar_adc_top.spice` self-contained -- it now emits "
            "`.GLOBAL VPWR` / `.GLOBAL VGND` alongside the analog rails' "
            "own cards, so the standard cells nested inside its `xseq` "
            "instance are no longer scoped to a private, unpowered copy "
            "of the digital rails whenever the netlist is simulated as a "
            "whole. The campaign in (e) was re-run against that fixed "
            "netlist and reproduces every finding unchanged (same 1023 "
            "saturation at 9/9 corners, same 8/9 phase structure, same "
            "per-corner power). That is the expected outcome rather than "
            "a null result: (e)'s own testbench already supplied the "
            "missing declaration at its own deck-assembly step, so #258 "
            "moves the declaration into the netlist without changing what "
            "this campaign measures. The re-run therefore does NOT "
            "supersede (e), and #259 stands exactly where it did. "
            "(g) Issue #257 then fixed the capture-timing relationship "
            "#259's node-level trace pinned down: `comparator.CLK` is now "
            "driven from `CLKN = NOT(CLK)` (`design/sar_adc_top.sch`), so "
            "the comparator's evaluate half ends AT the bit-capture "
            "registers' own rising capturing edge instead of a half-period "
            "after its decision was destroyed. The campaign in (e)/(f) was "
            "re-run against that fixed netlist -- the record cited below "
            "supersedes (f)'s -- and the phase-timing check now reproduces "
            "at 9/9 ratified corners (the `ff_27c_1.80v` exception noted "
            "above is gone), strengthening (a)/(c) at the whole-ADC level. "
            "The captured code is no longer stuck at 1023: it now tracks "
            "the applied differential (`0, 0, 768, 896, 1023` for the five "
            "DC inputs) and the worst code error drops 910 -> 384 LSB. It "
            "is still WRONG at 9/9 corners, bit-identical at every corner "
            "(no PVT dependence at all), for a second and independent "
            "reason the fix uncovered and issue #263 now tracks: the SAR "
            "search applies no trial perturbation before each decision, "
            "never clears the CDAC bits between conversions, and drives "
            "both array sides unconditionally. So this row stays "
            "UNMEASURED for the same reason as before -- the four "
            "per-mechanism budgets still are not sufficient for the "
            "assembled ADC to produce a correct code -- but the reason is "
            "now a search-algorithm defect, not a capture-timing one. "
            "(h) Issue #263 then fixed all three of those: `PRESET<i>` "
            "(one added `or2_1` per bit) applies the trial perturbation at "
            "the edge that opens each bit's own trial; the CDAC bits now "
            "clear at the `PH_EOC -> PH_SAMPLE` edge -- a FULL CLK period "
            "before the sampling switch opens, gated by a new `BUSY_BITS` "
            "signal (excludes `PH_EOC`, unlike the pre-existing `BUSY` "
            "output pin) rather than racing the switch's own opening edge "
            "as an earlier draft of this fix did; and "
            "`spec/decision-records/DR-008-cdac-top-level-switching-"
            "polarity.md` replaces the unconditional complementary "
            "`SELp`/`SELn` drive with decision-directed single-side "
            "switching plus a `COMP_EFF = XNOR(COMP_OUT, DOUT9)` "
            "per-branch polarity correction and an `ADCOUT<i> = DOUT<i> "
            "XOR DOUT9N` offset-binary output-recoding stage (DOUT8..0 "
            "read directly is a sign+true-magnitude value for the "
            "DOUT9=0 branch, not the ratified offset-binary code -- see "
            "DR-008's own 'Correction' section). Net effect at the "
            "ratified 9-corner grid: the `-0.25*V_REF` input now reads "
            "back its exact ideal code (384, 0 LSB error) at all 9 "
            "corners; `+0.00*V_REF`/`+0.25*V_REF` read back a small, "
            "corner-invariant 2-3 LSB high. The two near-full-scale "
            "inputs (`+-0.78*V_REF`) still fail badly and "
            "corner-invariantly (worst |error| 71-124 LSB negative side, "
            "a flat 112 LSB / code-1023 saturation on the positive side) "
            "-- a NEW, large-differential-input-specific defect this pass "
            "surfaced but did not resolve, tracked by DR-008's own Open "
            "items and a dedicated follow-up issue (leading hypothesis: a "
            "top-plate common-mode excursion under single-side switching "
            "that the comparator's already-documented ~23 mV nominal "
            "headroom margin, DR-004, cannot absorb at large codes -- not "
            "yet confirmed by a targeted trace). So this row remains "
            "UNMEASURED: 4/5 inputs are at or very near the ratified "
            "target now, but the grid is not yet 9/9-at-+-1-LSB. "
            "(i) Issue #263's second pass then closed the mid-scale "
            "residual from (h). Probing the comparator's OWN differential "
            "input at every bit-trial decision instant showed the residual "
            "was not a settling or search defect at all but a systematic, "
            "corner-invariant, input-referred comparator OFFSET created by "
            "this integration level itself: `design/sar_adc_top.sch` "
            "loaded `comparator.OUTP` (= `COMP_OUT`) with two standard-cell "
            "input pins inside `xseq` while leaving `comparator.OUTN` "
            "entirely unloaded, and in a StrongARM-class latch (DR-004) an "
            "output-node capacitance imbalance biases the regeneration race "
            "directly -- no device mismatch needed. Measured: `COMP_OUT` "
            "read `1` at a true input of -7.0 mV (-2.0 LSB) and -10.5 mV "
            "(-3.0 LSB) at a ~897 mV top-plate common mode, and at -3.7 mV "
            "(-1.05 LSB) at ~676 mV. "
            "`spec/decision-records/DR-009-comparator-output-load-balance-"
            "and-half-lsb-offset.md` fixes it with a matched dummy load on "
            "`OUTN` (the same two cells on the same two pin positions, with "
            "the same nets on their other inputs), and adds the classic "
            "half-LSB quantizer offset -- one CDAC-unit-sized cap on `TOP_N` "
            "switched `VREFP -> VCM` (half the reference swing = exactly "
            "0.5 LSB) from the `PH_B9 -> PH_B8` edge, plus a matching dummy "
            "cell on `TOP_P` -- to re-centre the SAR's mid-rise search "
            "against the ideal code's mid-tread convention. Net effect at "
            "the ratified 9-corner grid (newest record cited below): all "
            "three mid-scale inputs are now within +-1 LSB at 9/9 corners "
            "(`-0.25*V_REF` -1 LSB, `+0.00*V_REF` -1/0 LSB, `+0.25*V_REF` "
            "+1 LSB), up from 1/5 to 3/5 inputs per corner. The two "
            "near-full-scale inputs are bit-for-bit UNCHANGED by both "
            "fixes, which is itself evidence that their defect (#265) is "
            "neither of these two mechanisms. This row therefore still "
            "remains UNMEASURED, now for exactly one reason: the "
            "`+-0.78*V_REF` non-convergence of issue #265, plus the array's "
            "~1% absolute GAIN error DR-009 identifies and deliberately "
            "does not close (a top-plate parasitic of ~4 unit caps, "
            "dominated by the comparator's own input gate capacitance; 0 "
            "LSB at mid-scale, ~1 LSB at +-0.25*V_REF, ~3 LSB at "
            "+-0.78*V_REF -- it needs an array unit-cap sizing decision or "
            "an explicit gain-error spec row, neither of which exists yet). "
            "UPDATE (issue #638, DR-023 solver policy): the newest record "
            "cited below is now `20261011-112119-188e94c`, the same 9-corner "
            "grid re-minted under the reference solver policy `reltol-gear` "
            "(`.options reltol=1e-4 method=gear`) on the pinned ngspice-47, "
            "superseding the ngspice-default record `20261001-105439-c324f80`. "
            "No per-input or per-corner verdict moves: the three mid-scale "
            "inputs are still within +-1 LSB, the two near-full-scale inputs "
            "still fail, and the 12-period phase structure is 5/5 at all nine "
            "corners. Five captured codes moved by 1 LSB and are "
            "solver-sensitive observations of the old policy: "
            "`-0.78*V_REF` at `ff_27c_1.80v` 205 -> 204 and `sf_27c_1.80v` "
            "201 -> 200, and `+0.00*V_REF` 512 -> 511 at `sf_27c_1.80v`, "
            "`tt_-40c_1.80v` and `tt_125c_1.80v`. "
            "UPDATE (issue #811): the record cited below is now "
            "`20261229-144715-9dadbdb0`, a batch replay of `20261011-112119-188e94c` "
            "on the current PDK pin (`open_pdks` `f6eeac7`). All 175 measurements "
            "at each of the nine corners are identical to the superseded record's "
            "logs, so no figure or verdict in this note changes."
        ),
        sim_citations=(
            "sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md",
            "sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md",
            "sim/comparator-decision/records/20260906-074451-7724af3.md",
            "sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md",
            "sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md",
            "sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md",
            "sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md",
            "sim/sampling-cdac-handoff/records/20261228-090332-48830138.md",
            "sim/full-conversion-transient/records/20260910-190240-2d1d196.md",
            "sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md",
        ),
    ),
    Row(
        id="enob",
        spec_row="ENOB",
        status="DRAFT (target value)",
        conditions=(
            "Behavioral-accelerated composite (NOT a dynamic-test/FFT "
            "measurement): comparator noise term taken from the RATIFIED full-"
            "PVT corner campaign's worst-case binding corner (`tt_125c_1.80v`, "
            "not re-simulated); CDAC mismatch nonlinearity from a `tt_mm` "
            "Monte Carlo campaign, N=40, base seed=1 (draws seed..seed+N-1), "
            "PVT point tt/27C/1.8V; kT/C sampling noise analytic at the 125 C "
            "worst case; quantization noise analytic (LSB/sqrt(12))."
        ),
        verdict=(
            "DOES NOT MEET the DRAFT baseline target (>9.0 bit), informationally: "
            "8.506 bit (mean-case CDAC mismatch) / 7.755 bit (worst-case). Target "
            "not ratified -- not a pass/fail against a ratified line."
        ),
        notes=(
            "Excludes dynamic effects (settling, slewing, aperture jitter, "
            "reference droop -- needs a future top-level transient/FFT "
            "campaign), treats CDAC INL as an rms noise-like term rather than "
            "input-correlated distortion, reuses the comparator's REDUCED SUB-"
            "MODEL noise figure, and deliberately excludes comparator offset. "
            "Re-run this pass (issue #175) against the amended comparator noise "
            "figure (0.8643 mV rms, down from 0.9591 mV rms) -- achieved ENOB "
            "moved from 8.491/7.749 to 8.506/7.755 bit; the pass/fail outcome is "
            "unchanged. See the cited record's own LIMITATIONS field for the "
            "full list. "
            "CITATION DELIBERATELY NOT RE-POINTED PAST DR-019 (issue #505): the "
            "cited record composes the PRE-DR-019 unit cap. A post-resize "
            "re-composition of this same campaign exists -- "
            "sim/enob-estimate/records/20261001-141249-7487784.md, this "
            "campaign's current records/LATEST, minted by issue #498 -- reading "
            "8.507 bit mean-case / 7.755 bit worst-case on the ratified "
            "post-DR-019 C_u = 8.664 fF, i.e. +0.001 bit mean-case and no "
            "change worst-case. It is NOT cited here because it grades DR-007's "
            "CANDIDATE REVISED target row (`> 7.5` bit baseline / `> 8.0` bit "
            "stretch, proposed via issue #129, ratification still open) while "
            "this row's verdict grades the original un-evidenced DRAFT `> 9.0` / "
            "`> 9.5` row, as the cited record does. Re-pointing would therefore "
            "move which target line this table grades the ENOB row against, onto "
            "an unratified candidate -- a decision record's job, not a "
            "citation's (CLAUDE.md: agents do not relax a spec line to make a "
            "result pass). Note that spec/target-spec.md's Target table already "
            "carries DR-007's candidate numbers as the ENOB row's value, so the "
            "`> 9.0` figure this verdict reports now survives there only as that "
            "row's own was-`> 9.0`/`> 9.5` history; the inl-dnl row below "
            "likewise still grades its own pre-DR-007 `<= +-1 LSB` value, so "
            "re-pointing this row alone would leave the report's two statistical "
            "rows graded against two different revisions of the same table. Both "
            "move together when DR-007 is ratified or superseded; until then this "
            "drift is recorded here rather than closed. generate.py's mechanical "
            "freshness check cannot flag it on its own, because run_enob.py has "
            "no --supersedes flag -- the newer record's displacement of the cited "
            "one lives in that record's prose Note field instead of its "
            "Supersedes field (issue #502)."
        ),
        sim_citations=("sim/enob-estimate/records/20260906-082749-7724af3.md",),
    ),
    Row(
        id="inl-dnl",
        spec_row="INL / DNL",
        status="DRAFT (target value)",
        conditions=(
            "Monte Carlo: `tt_mm` corner, N=40, base seed=1, PVT point "
            "tt/27C/1.8V, 22-code reduced set covering every major-carry "
            "transition of the 9-bit sub-array. Combined with (not replacing) "
            "the deterministic structural/monotonicity PVT campaign for the "
            "same DUT, run across the full ratified 9-point corner set."
        ),
        verdict=(
            "Both yields fall short of 0.99 at the historical ±1 LSB limit "
            "(DNL 33/40, INL 37/40). The empirical yields are 0.8250 "
            "(95% CI [0.6722, 0.9266]) for DNL and 0.9250 (95% CI [0.7961, "
            "0.9843]) for INL. At the current, unratified DR-007 candidate of ±2.0 LSB, "
            "40/40 draws fall within each limit. These are observed counts "
            "on the sampled codes. The cited yield envelope grades ±1 LSB."
        ),
        notes=(
            "With 40 draws the approximate relative standard error of the estimated "
            "standard deviation is 11.32%, above the 10% goal. The yield envelope "
            "also grades both sample sizes 'insufficient' for a tight yield estimate. "
            "The array-only 9-bit sub-array's own code step is 2x the ratified "
            "ADC LSB; DNL/INL are reported in ratified-LSB units per the cited "
            "record's own UNITS/scope note, not the array's native step."
        ),
        sim_citations=(
            "sim/cdac-array-transfer/records/20261228-204819-976fcee7.md",
            "sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md",
        ),
    ),
    Row(
        id="vref",
        spec_row="`V_REF`",
        status="RATIFIED",
        conditions=(
            "The CDAC bench drives VREFP and VDD with ideal sources set to the "
            "corner supply and drives VREFN at 0 V. The archived batch reports "
            "a reference-to-supply ratio of 1 and VREFN of 0 V at all nine corners."
        ),
        verdict=(
            "GAP (#1021). These stimulus readbacks cannot measure a change in "
            "the reference delivered under CDAC load."
        ),
        notes="See spec/decision-records/DR-003-numeric-spec-derivation.md for the full derivation.",
        sim_citations=(
            "sim/cdac-array-transfer/records/20261204-045217-87d8e418.md",
            "sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md",
        ),
    ),
    Row(
        id="lsb",
        spec_row="LSB (differential)",
        status="RATIFIED",
        conditions=(
            "Nine OAT corners, zero mismatch draws. The nominal ADC LSB is "
            "2*V_REF/1024. The isolated CDAC switches both 9-bit arrays "
            "complementarily, giving two ideal ADC LSBs per subarray increment. "
            "At the five sampled levels the maximum absolute error was 1.1656 mV "
            "in the baseline and 1.1556 mV in the graded batch. The four intervals "
            "span 256, 256, 256 and 254 ideal ADC LSBs. Across the batch the "
            "per-corner maximum relative interval error ranges from 0.012% to 0.191%."
        ),
        verdict=(
            "GAP (#1021). The five CDAC levels supply no adjacent converter "
            "threshold measurements. Proposed DR-034 asks whether to grade "
            "the ideal scale by derivation or require physical code-width evidence."
        ),
        notes=(
            "Ideal nominal scale of 3.5156 mV differential, used as the reporting unit for the INL/DNL "
            "row above and the ENOB row's quantization-noise term. "
            "sim/spec-coverage.json indexes this row as claim_class "
            "`ratified-gap` naming DR-034."
        ),
        sim_citations=(
            "sim/cdac-array-transfer/records/20261204-045217-87d8e418.md",
            "sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md",
        ),
    ),
    Row(
        id="sampling-cap",
        spec_row="Sampling cap (CDAC unit × array)",
        status="RATIFIED",
        conditions=(
            "One structural census checks both plate dimensions and every bit and "
            "termination weight in the five differential array copies. Separately, "
            "`cu_elec` divides the magnitude of the 500 ns VREFP current integral "
            "by supply voltage and the equivalent switched-unit count at each "
            "of nine FET/temperature/supply corners (8.59-9.54 fF). The pinned "
            "MiM model gives a device capacitance of 8.4050 fF (4.3034 pF per "
            "side) across the grid. Switch charge injection, overlap current "
            "and leakage are possible contributors. The integral alone cannot "
            "attribute the spread. The ratified `C_u ~= 8.66 fF` (about 4.43 pF "
            "per side) quotes the legacy drawn-area estimate. The charge-transfer "
            "figure is informational and carries no pass condition (GAP, decision owned by "
            "spec/decision-records/DR-034-cdac-row-tolerance-decisions.md, "
            "proposed). layout: drawn/extracted physical geometry, DRC + "
            "LVS against design/cdac/cdac_array.sch, plus `klt precheck` on "
            "BOTH the 1 nm database grid and sky130's 5 nm manufacturing "
            "grid (gating since DR-019), single-point (no corner sweep -- "
            "DRC/LVS/precheck are corner-invariant structural checks, not "
            "PVT-dependent measurements)."
        ),
        verdict=(
            "PASS (one structural census of all 100 capacitor instances) "
            "+ GAP (electrical observable: no ratified tolerance, "
            "DR-034 proposed; `cu_elec` reported informationally) + PASS "
            "(layout: DRC clean, LVS match, unit-cap count 1024 = 512/side "
            "x 2, common-centroid checks all pass, precheck passes on both "
            "the 1 nm database grid and sky130's 5 nm manufacturing grid). "
            "Drawn-area unit cap 8.6640 fF vs. ratified C_u ~= 8.66 fF "
            "(the simulation deck's MiM model instantiates 8.4050 fF for the "
            "same plate)."
        ),
        notes=(
            "Layout evidence is independent, physical confirmation of the "
            "sim-only structural check. Supersedes "
            "layout/cdac-array/reports/20260825-132454-51cbdd4/, whose LVS "
            "'match' verdict did not reproduce on its own committed "
            "artefacts -- see layout/cdac-array/README.md and issue #148. "
            "The layout citation moved off "
            "layout/cdac-array/reports/20260905-220338-9fb9b04/ at #498: that "
            "record draws the pre-DR-019 1.898 um plate (8.6473 fF, off "
            "sky130's 5 nm manufacturing grid), so it no longer evidences the "
            "ratified row this table grades -- the cited record is the "
            "post-resize re-run, whose 1.9000 um plate is exactly the "
            "schematic value and passes the 5 nm grid check. sim/spec-"
            "coverage.json indexes this row as claim_class `ratified-gap` "
            "naming DR-034 until the tolerance decision lands."
        ),
        sim_citations=(
            "sim/cdac-array-transfer/records/20261204-045217-87d8e418.md",
            "sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md",
        ),
        layout_citations=("layout/cdac-array/reports/20261001-133221-7487784/record.md",),
    ),
    # Reconciliation pointer (issue #1213): `sim/comparator-decision/records/
    # 20261204-100428-0cb59e70.md` and `spec/decision-records/
    # DR-029-comparator-ac-noise-balanced-drive-and-referral.md` (`Status:
    # proposed`) show that raw `inoise_total` (`0.3934..0.6111 mV rms`) is
    # already differential-referred against a coupled +/-0.5 V drive, so
    # `0.8643 mV rms` carries a `sqrt(2)` double-count. That `0.6111 mV rms`
    # is band-limited at the 1 GHz edge, not converged (DR-029 standing caveat:
    # a single-pole extrapolation, an estimate, gives ~1.02..1.44 mV rms, above
    # the 1.0148 mV rms baseline at 9/9 corners). Per #505's standing
    # policy for unratified DRs, this row stays confirmed unchanged in its
    # definition and verdict until `DR-029` is ratified; its citation is the
    # issue #811 replay of `20260906-065109-eedd532.md` under the current PDK
    # pin (one `klt sim` batch job, worker digest recorded), which reproduces
    # every one of the predecessor's readings at their printed digits and
    # keeps the `sqrt(2) x inoise_total` definition (T1 item `8.analog`
    # hash-pins `docs/characterization-report.md`).
    Row(
        id="comparator-noise",
        spec_row="Comparator input-referred noise",
        status="RATIFIED",
        conditions=(
            "Full ratified corner set, 9 OAT points, `ac-based` noise "
            "methodology, integration bandwidth 1 kHz - 1 GHz. REDUCED SUB-"
            "MODEL (the input pair's own precharged drain-node PMOS pair "
            "diode-connected as loads, cross-coupled latch pairs omitted, "
            "CLK held at VDD) -- named, flagged simplification, re-derived "
            "against the amended device set by issue #175 (DR-004 Amendment "
            "A), see "
            "spec/decision-records/DR-004-comparator-topology-and-noise-budget.md."
        ),
        verdict=(
            "PASS vs. baseline (<=1.0148 mV rms) at every corner, binding "
            "corner `tt_125c_1.80v` = 0.8643 mV rms; does NOT meet the stretch "
            "threshold (<=0.5859 mV rms) at the binding corner."
        ),
        notes="",
        sim_citations=("sim/comparator-decision/records/20261228-055105-91919ee9.md",),
    ),
    Row(
        id="kickback",
        spec_row="Kickback",
        status="DRAFT",
        conditions=(
            "SINGLE CORNER ONLY: process {tt} x temperature {27} C x supply "
            "{1.8} V, 1 PVT point -- a first-pass, nominal-corner-only probe, "
            "not the ratified corner set the DRAFT row's bound is stated at. "
            "1 kOhm series source impedance on each of VINP/VINN (ideal DC "
            "source -> resistor -> DUT pin), Vcm = 0.9 V, one reset(5.0 ns, "
            "CLK=0) -> evaluate(CLK=1.8 V) edge per run over a 40 ns evaluate "
            "window; the measured quantity is the peak pin disturbance across "
            "that transition, now also decomposed into its common-mode and "
            "differential components with later recovery pick-offs of both "
            "(issue #390), over a Vindiff grid of 0 (symmetry control), "
            "1.7578 mV (half a differential LSB) and 50 mV."
        ),
        verdict=(
            "INFORMATIONAL (DRAFT row, no ratified line to grade against). "
            "Worst-case peak pin disturbance 73.3673 mV on VINP at "
            "Vindiff = +50 mV -- approx. 14.7x the DRAFT <=5 mV target and "
            "approx. 36.7x the <=2 mV stretch, at the one corner measured. "
            "The differential component of that disturbance -- the part a "
            "differential top-plate CDAC does not reject, and therefore the "
            "part that lands on a decision -- is 10.9153 mV at the same "
            "point (approx. 2.2x the target) and 4.1918 mV at the half-LSB "
            "overdrive a marginal SAR decision actually presents "
            "(approx. 0.84x the target, approx. 2.1x the stretch)."
        ),
        notes=(
            "The Kickback row itself is new as of 2026-09-24 "
            "(spec/decision-records/DR-011-comparator-kickback-target-row.md, "
            "issue #361): before it, this measurement had no spec row of any "
            "status to be reported against. DR-011 adopts the sibling "
            "2AMLogic/sky130-comparator canary's own DR-002-ratified bound "
            "(<=5 mV / <=2 mV, 1 kOhm source, single decision edge) verbatim, "
            "as a stated interim choice rather than a bound derived from this "
            "block's system-level budget -- so the multipliers above are "
            "informational against an adopted candidate, not a verdict against "
            "a ratified line, and CLAUDE.md's 'do not relax a spec line to make "
            "a result pass' rule is why the gap is recorded rather than the "
            "bound widened. The decomposition above is issue #390's, the "
            "first gate DR-014 named, and it replaces an earlier reading of "
            "this row that this manifest carried until 2026-09-25: that "
            "subtracting the cited record's Vindiff = 0 mV control peak from "
            "its worst case split the disturbance into a "
            "'CLK-gated reset/precharge/tail switching' share and a "
            "'decision transient' share (approx. 95.9 % / approx. 4.1 %). "
            "Both of those figures are extrema over EITHER pin "
            "independently, so their difference was never a common-mode / "
            "differential split; the superseding record measures the two "
            "components directly instead. What that measurement shows: the "
            "common-mode part barely moves with overdrive (-70.3419 mV at "
            "the symmetry control, -70.4415 mV at +50 mV), and the "
            "differential part is the smaller but non-negligible one. "
            "Mitigation selection was answered by DR-014 (no preamp, no "
            "mitigation adopted); DR-014 Consequences section 4 is the open "
            "follow-on, and a full-corner campaign is still owed before this "
            "row could be ratified (DR-011 Consequences section 5)."
        ),
        sim_citations=("sim/comparator-decision/records/20261106-190623-7bdf8c4.md",),
    ),
    Row(
        id="gain-error-systematic",
        spec_row="Gain error, systematic",
        status="DRAFT (new row, DR-022 candidate)",
        conditions=(
            "TWO CORNERS ONLY, schematic netlist: process {tt} x temperature "
            "{27} C x supply {1.62, 1.80} V -- a targeted mechanism trace, not "
            "the ratified corner set and not the MiM r+c corners the DRAFT "
            "row's binding condition names. The comparator's own differential "
            "input is sampled at every bit-trial instant of the -0.25, +0.00 "
            "and +0.25 * V_REF conversions; the gain is read off the bit-8 "
            "symmetric pair of the +0.00 conversion (as-committed against the "
            "testbench-only unbalanced-control variant), cross-checked against "
            "the bits 7..4 steps."
        ),
        verdict=(
            "INFORMATIONAL (DRAFT row, no ratified line to grade against). "
            "Extracted gain g = 0.99200 at tt_27c_1.80v and 0.99190 at "
            "tt_27c_1.62v, i.e. a systematic gain error of 0.80 % / 0.81 % "
            "(8.2 / 8.3 LSB span-referred) -- approx. 5.8x the DRAFT "
            "<=1.42 LSB candidate, at the two corners measured."
        ),
        notes=(
            "The row is new (spec/decision-records/DR-022-cdac-gain-error-"
            "specified-not-sized.md, issue #269): before it, this error "
            "showed only as an absolute-code miss against sim/full-conversion-"
            "transient/'s +-1 LSB criterion. The candidate value is derived by "
            "gf180-sar-adc DR-0012's method (equal share with DR-003 Item 3's "
            "1.42 LSB mismatch term), not fitted to this measurement, and the "
            "gap is recorded, not relaxed. The gain is extracted by DR-022 "
            "from the cited record's tables by hand; the record itself "
            "reports comparator inputs, not a gain, and no runner extracts "
            "it yet (DR-022 Decision item 3 / Open item 4). The control "
            "variant leg assumes deleting xdum_mux_n/xdum_xnor_n leaves the "
            "DAC step unchanged; the bits 7..4 steps are the independent "
            "check. The C_par composition is an estimate, not a measurement "
            "(DR-022 Open item 1)."
        ),
        sim_citations=("sim/full-conversion-transient/records/20261229-134758-65a22c49.md",),
    ),
    Row(
        id="power",
        spec_row="Power",
        status="DRAFT",
        conditions=(
            "Issue #254's `sim/full-conversion-transient/` campaign, full "
            "ratified OAT grid (9 one-at-a-time points): average supply/"
            "reference current over one steady-state conversion (12 CLK "
            "periods at the DR-006 worst-case 12 MHz clock), per rail "
            "(`VDD`, `VPWR`, `VREFP`, `VCM`, `VREFN`), `P = sum(V_source * "
            "|avg I_source|)`. ADC core only -- no reference buffer, clock "
            "generator, or output driver exists in this design yet, so a "
            "real system's reference/clock power is not included."
        ),
        verdict=(
            "UNMEASURED as a Power-row figure/target (informational first "
            "current/power evidence only, not a pass/fail against any "
            "target -- 'report, don't pre-commit')"
        ),
        notes=(
            "First supply-current measurement of any kind on this block. "
            "Binding (highest-power) corner `tt_27c_1.98v`: 14.743 uW; "
            "lowest `tt_27c_1.62v`: 8.692 uW; tt/27C/1.80V baseline point: "
            "11.101 uW. NOTE: this same campaign's own code-correctness "
            "check FAILS at all 9 ratified corners (see the Sample rate "
            "row above and issue #259), so these current/power numbers are "
            "measured on a conversion that is NOT resolving to the correct "
            "code -- they characterize the circuit's steady-state current "
            "draw under the DR-006 12 MHz clock schedule, not the current "
            "draw of a functionally-correct conversion. Re-measure once the "
            "code-correctness defect is fixed, before treating this figure "
            "as durable. One unrelated, non-gating data point also exists "
            "outside sim/'s evidence trail: `layout/sar-sequencer/reports/"
            "20260825-124031-1a2f7c1/record.md`'s OpenROAD PnR estimate for "
            "the digital SAR-sequencer sub-block ONLY (0.0155 mW) -- a static "
            "EDA-tool estimate, not a simulated/measured full-ADC number, and "
            "not tied to the ratified corner set. Cited for completeness, not "
            "as spec-row evidence. Re-measured unchanged after issue #258's "
            "netlist-scoping fix (`.GLOBAL VPWR`/`.GLOBAL VGND` now declared "
            "by `design/sar_adc_top.spice` itself): every per-corner figure "
            "above reproduced to the digit, so the caveat about these numbers "
            "being measured on a functionally-incorrect conversion was "
            "unchanged too. SUPERSEDED FIGURES (issue #257): the second "
            "record cited below re-measures the same campaign on the "
            "post-#257 DUT (`comparator.CLK` driven from `CLKN`, so the bit "
            "trials now capture live comparator decisions instead of the "
            "comparator's reset level), and the power roughly doubles because "
            "the CDAC and the SAR register are now actually switching every "
            "conversion instead of sitting in a stuck all-ones code: binding "
            "(highest-power) corner `tt_27c_1.98v` 26.760 uW, lowest "
            "`tt_27c_1.62v` 16.750 uW, tt/27C/1.80V baseline 21.874 uW. The "
            "caveat itself still stands and is the reason this row remains "
            "UNMEASURED: the conversion still does not resolve to the correct "
            "code (see the Sample rate row above and issue #263), so this is "
            "the steady-state current draw of a switching-but-not-converging "
            "conversion. UPDATE (issue #263): the third record cited below "
            "re-measures the same campaign after #263's trial-perturbation, "
            "per-conversion-clear, and decision-directed-switching fixes "
            "(see the Sample rate row's own (h) paragraph for the full "
            "writeup) -- binding (highest-power) corner `tt_27c_1.98v` "
            "35.453 uW, lowest `tt_27c_1.62v` 22.361 uW, tt/27C/1.80V "
            "baseline 28.823 uW, a further increase consistent with more "
            "of the array now switching correctly per bit trial. The "
            "caveat still stands and this row still remains UNMEASURED: "
            "4 of 5 inputs are now at or very near their ideal code, but "
            "the two near-full-scale inputs still fail badly (see Sample "
            "rate row (h) and DR-008's Open items), so this is still the "
            "current draw of a conversion that is not yet correct across "
            "its full input range. Re-measure again once the residual "
            "large-signal defect is fixed. UPDATE (issue #263, second "
            "pass): the newest record cited below "
            "(`20260912-002315-9aaf1ca`, which supersedes the "
            "`20260911-204111-a6df3bb` figures quoted just above and is "
            "cited in its place) re-measures the same "
            "campaign again after DR-009's comparator-output load "
            "balancing and half-LSB quantizer offset (Sample rate row "
            "paragraph (i)) -- binding (highest-power) corner "
            "`tt_27c_1.98v` 34.237 uW, lowest `tt_27c_1.62v` 21.600 uW, "
            "tt/27C/1.80V baseline 27.971 uW: within ~3% of the previous "
            "record at every corner, as expected for a change that adds "
            "4 standard cells, 2 unit capacitors and 6 switch FETs and "
            "corrects WHICH way a few marginal bit decisions go rather "
            "than how many transitions the array makes. The caveat still "
            "stands and this row still remains UNMEASURED: the three "
            "mid-scale inputs are now all within +-1 LSB at 9/9 corners, "
            "but the two near-full-scale inputs are unchanged and still "
            "fail badly (issue #265), so this is still the current draw "
            "of a conversion that is not correct across its full input "
            "range. UPDATE (issue #498, DR-019's grid-legal C_u resize): "
            "the record cited below is now "
            "`20261001-105439-c324f80`, which supersedes "
            "`20260912-002315-9aaf1ca` after the CDAC unit cap and "
            "DR-009's half-LSB offset caps were resized W=L=1.8988 -> "
            "1.9000 um (+0.116% capacitance). Binding (highest-power) "
            "corner `tt_27c_1.98v` 34.254 uW, lowest `tt_27c_1.62v` "
            "21.612 uW, tt/27C/1.80V baseline 27.986 uW -- i.e. +0.05% at "
            "the baseline and under +0.15% at every corner but one "
            "(`tt_-40c_1.80v`, +1.2%, run variance rather than a resize "
            "effect: the mechanism is linear in C). Every captured code at "
            "every corner is bit-identical to the superseded record, so "
            "the two near-full-scale failures and this row's UNMEASURED "
            "status are unchanged by the resize -- which is what re-running "
            "it established rather than assumed. UPDATE (issue #638, "
            "DR-023 solver policy): the record cited below is now "
            "`20261011-112119-188e94c`, the same 9-corner campaign "
            "re-minted under the reference solver policy `reltol-gear` "
            "(`.options reltol=1e-4 method=gear`) on the pinned ngspice-47, "
            "superseding the ngspice-default record `20261001-105439-c324f80`. "
            "Binding (highest-power) corner `tt_27c_1.98v` 34.136 uW, lowest "
            "`tt_27c_1.62v` 21.389 uW, tt/27C/1.80V baseline 27.197 uW. "
            "Total power is 0.3-6.4% lower per corner, mostly in I(VPWR). The "
            "largest drops are `sf_27c_1.80v` -6.4%, `tt_-40c_1.80v` -6.3% "
            "and `tt_125c_1.80v` -5.8%. That comparison crosses ngspice-46 "
            "-> ngspice-47 as well as ngspice-default -> reltol-gear; the "
            "version step alone is measured only at `tt_27c_1.80v`, where "
            "issue #637's audit (20261011-064547-a6dcdd7) found it null, so "
            "the 0.3-6.4% is a combined solver-plus-version shift, not a "
            "measured integration-setting uncertainty. No per-corner verdict "
            "moves, and this row stays UNMEASURED for the same reason as before. "
            "UPDATE (issue #811): the record cited below is now "
            "`20261229-144715-9dadbdb0`, a batch replay of `20261011-112119-188e94c` "
            "on the current PDK pin (`open_pdks` `f6eeac7`). All 175 measurements "
            "at each of the nine corners are identical to the superseded record's "
            "logs, so no figure or verdict in this note changes."
        ),
        sim_citations=(
            "sim/full-conversion-transient/records/20260910-190240-2d1d196.md",
            "sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md",
        ),
    ),
    Row(
        id="corners",
        spec_row="Corners",
        status="RATIFIED",
        conditions=(
            "The -40/27/125 C x +-10% supply x sky130 process-corner set "
            "itself, as exercised by every deterministic-row campaign below."
        ),
        verdict=(
            "In use, verified: harness self-test PASS (proves the corner "
            "runner switches the .lib process-corner section / .temp card / "
            "vdd_val independently per axis; sim/selftest.sh Stage 4's "
            "sabotage negative control backs this further) plus 3 deterministic-"
            "row corner campaigns (27 corner-points total), all PASS."
        ),
        notes="",
        sim_citations=(
            "sim/harness-corner-smoke/records/20260814-020959-98d9186.md",
            "sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md",
            "sim/comparator-decision/records/20261228-055105-91919ee9.md",
            "sim/sar-sequencer-behavioral/records/20261226-100508-a6cd11f5.md",
        ),
    ),
)


POST_LAYOUT_NOTE = """\
**post-layout: not yet available, because** the composed top-level layout
(`layout/sar-adc-top/README.md`; #25 closed) is not LVS-clean at the full-block
level (its LVS mismatch is unresolved), so no full-block extracted/post-layout
campaign exists, and `klt pex` is not implemented end-to-end upstream
(a `2AMLogic/klayout-tools` tool gap, filed generically per `CLAUDE.md`'s
friction protocol; see `layout/comparator/pex/README.md` for the two
specific bugs hit and worked around by hand for the one sub-block below).

One sub-block exception exists and is disclosed here rather than folded into
a spec-row verdict: `layout/comparator/reports/20260825-151036-aaf3010/record.md`
is a genuine post-layout parasitic-extraction re-sim (`klt extract
--parasitics` + `klt sim` on both legs, working around two `klt pex` bugs by
hand) for the **comparator sub-block only**, at a **single** PVT point
(tt/27C/1.8V), comparing schematic-vs-extracted pick-off offset. It is
**not** corner-swept, is **not** integrated into `sim/`'s append-only
evidence trail (no `Claim` against a `spec/target-spec.md` row, no
`records/` entry), and does **not** cover the CDAC array, sampling front
end, or SAR sequencer. It answers a narrower question -- is the
comparator's routing-parasitic-driven offset material against its
device-mismatch-driven offset? (no, by more than two orders of magnitude) --
and does not substitute for T1 item 7's full-ADC extracted re-sim against
the ratified corner set. Treated here as informational, not as post-layout
spec-row evidence.
"""

BLIND_SPOTS = (
    (
        "Comparator RESET-integrity defect (FIXED by issue #175 / DR-004 "
        "Amendment A, kept here as history, not a live gap). Through PR #176, "
        "`design/comparator.sch`'s outputs separated to the rails DURING the "
        "CLK=0 reset phase at 3 of 9 ratified corner points with the inputs "
        "shorted to the common mode (Vindiff = 0 mV negative control), because "
        "the cross-coupled NMOS latch pair's sources were tied directly to "
        "GND and therefore conducted throughout reset, in opposition to the "
        "reset PMOS pair -- an unstable equilibrium that amplified corner/"
        "temperature asymmetry to a decision before the clock edge arrived. "
        "Issue #175 moved those sources onto the input pair's own precharged "
        "drain nodes (DIP/DIN), closing the DC path and the amplification "
        "mechanism: the re-run campaign "
        "(`sim/comparator-decision/records/20260906-074451-7724af3.md`) shows "
        "9/9 reset-integrity controls HELD and 0.00 uA reset-phase static "
        "current at every corner. A whole-ADC transistor-level transient now "
        "exists (`sim/full-conversion-transient/README.md`: the real "
        "comparator inside the full hierarchy), but it is recorded as a FAIL "
        "with unresolved near-full-scale conversion failures, so it does not "
        "establish conversion success. The sequencer campaign remains "
        "behavioural and the ENOB estimate composes a noise term rather than "
        "simulating the latch, so those two campaigns alone still would not "
        "catch a defect of this kind."
    ),
    (
        "Comparator noise methodology is a REDUCED SUB-MODEL (the input "
        "pair's own precharged drain-node PMOS pair diode-connected as "
        "loads, cross-coupled latch pairs omitted) -- excludes the latch's "
        "own regenerative-phase noise contribution. Carried unchanged (as a "
        "methodology limitation) into the ratified corner campaign and into "
        "the ENOB composite, across the issue #175 topology amendment. See "
        "DR-004."
    ),
    (
        "ENOB is a behavioral-accelerated composite, not a dynamic-test "
        "(FFT) measurement: it excludes settling, slewing, aperture jitter "
        "and reference droop; treats CDAC INL as an rms noise-like term "
        "rather than input-correlated distortion; and deliberately "
        "excludes comparator offset."
    ),
    (
        "Comparator/ADC offset has no numeric spec row (ratified or DRAFT). "
        "`sim/comparator-decision/`'s offset Monte Carlo (N=24, `tt_mm`, "
        "seed=1) is a distribution-only characterization with no `klt "
        "yield` pass/fail step -- a limit-less measurement is a `klt yield` "
        "input error by design, per sim/README.md."
    ),
    (
        "Both statistical-row Monte Carlo campaigns (CDAC N=40, comparator "
        "offset N=24) are sized only for a distribution-SHAPE claim "
        "(~10-15% relative standard error on the estimated stdev), not for "
        "a tight yield-fraction claim at 95% confidence -- `klt yield`'s "
        "own sample-size verdict on the CDAC measurements is 'insufficient' "
        "(5547 samples needed for `dnl_max_lsb`, 2666 for `inl_max_lsb`, at "
        "+-0.01). Neither campaign's `klt yield` report declares a "
        "`negative_control` (the harness-level negative control described "
        "in each record's own 'Negative control' section is separate from, "
        "and does not substitute for, this `klt yield`-level declaration)."
    ),
    (
        "`dnl_max_lsb`'s N=40 sample set fails an Anderson-Darling "
        "normality check (A2*=0.9079 > 0.787) in its `klt yield` report -- "
        "the parametric yield/Cpk figures for that measurement are "
        "indicative only; this report cites the empirical estimate."
    ),
    (
        "SAR sequencer layout LVS does **NOT** match "
        "(`layout/sar-sequencer/reports/20260825-124031-1a2f7c1/record.md`): "
        "device counts match exactly (760/760) but net/device "
        "correspondence resolves 0/0, due to a known `klt extract` pin/net-"
        "name-promotion bug on OpenROAD DEF->GDS-merged layouts (filed "
        "generically upstream). DRC is clean. A real, outstanding LVS gap "
        "for one of five layout sub-blocks -- not a warning-level nit."
    ),
    (
        "Comparator sub-block layout history (superseded): after issue #175 / "
        "DR-004 Amendment A changed the schematic to 11 devices, the then-"
        "current 9-device geometry was a genuine LVS MISMATCH against it "
        "(8 unmatched devices, "
        "`layout/comparator/reports/20260906-064104-eedd532/`). That state is "
        "superseded: issue #180 (closed) re-drew the layout with the two "
        "DIP/DIN precharge PMOS, and `layout/comparator/README.md` records it "
        "as DRC-clean and LVS-clean against the 11-device topology "
        "(`reports/20260915-120705-1e90b14/`, with negative controls). This "
        "is sub-block LVS only: full-block LVS of the composed top level "
        "(`layout/sar-adc-top/README.md`) is NOT clean."
    ),
    (
        "Uncombined evidence legs: `sim/sampling-frontend/` and "
        "`sim/sampling-cdac-handoff/` (interface-correctness diagnostics "
        "for the sampling front end <-> CDAC handoff) are not run at the "
        "full ratified corner set -- mostly tt/27C/1.8V only, with a single "
        "`ss`-corner point run as a directional (non-gating) check that "
        "exceeded half an LSB. Neither carries a `spec/target-spec.md#...` "
        "`Claim` of its own, so neither is cited against any row above; "
        "both remain load-bearing supporting evidence for the front-end/"
        "CDAC interface design that has not been folded into a spec-row "
        "corner campaign."
    ),
    (
        "`V_REF` is asserted, not simulated: DR-003's own scope table "
        "treats it as a fixed design constant. No record measures a "
        "reference-generator circuit's own tolerance (none is ratified)."
    ),
    (
        "Layout evidence cited by this report (sampling-cap row, and the "
        "LVS findings above) has no append-only 'Supersedes' convention "
        "the way `sim/` does (sim/README.md). This report's mechanical "
        "freshness check (see sim/report/generate.py) therefore covers "
        "only the `sim/` citations; layout citations are pinned to the "
        "specific report-directory path shown and are not automatically "
        "re-resolved to 'latest'. Documented gap, not silently assumed "
        "current."
    ),
)

NO_GRANT_STATEMENT = """\
This report records **no grant**. `2AMLogic/product/everyblock/grants.md` is
the authoritative ledger for tier grants (T1/T2/...) and is maintained by
the operator; nothing in this file should be read as, or substituted for,
that ledger. This report aggregates evidence records and their verdicts
only.
"""
