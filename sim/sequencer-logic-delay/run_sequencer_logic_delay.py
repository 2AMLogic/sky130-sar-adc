#!/usr/bin/env python3
"""SAR sequencer CLK-to-phase-output propagation-delay budget (issue #121,
Epic #542 Phase 4B follow-up).

`docs/chipalooza/challenge-4-proposal.md` Section 7 Item 2 names three
still-unmeasured contributors to the DRAFT sample-rate row after
`sim/cdac-bit-trial-settling/` (CDAC array switch-settling, tt/27C/1.8V, one
corner) and `sim/comparator-decision/` (comparator decision delay, full
ratified PVT grid) each narrowed the gap: "the sequencer's logic delay and
the sampling front end's acquisition remain wholly unmeasured". This script
takes the first concrete step on the sequencer half of that remaining pair:
it isolates and quantifies how long `design/sar_sequencer.sch`'s own
walking-one ring sequencer takes, after each CLK rising edge, to produce a
valid (0.9 V / Vdd/2 crossing) one-hot phase-select output -- at a single
corner, the same "first-pass, single-corner budget" precedent
`sim/vcm-drive-budget/run_vcm_drive_budget.py` and
`sim/cdac-bit-trial-settling/run_bit_trial_settling.py` already established.
It does NOT close the sample-rate open item: the sampling front end's own
acquisition-window timing remains wholly unmeasured, and this experiment
runs at a single corner only (tt/27C/1.8V) even though real standard-cell
gate delay -- unlike an ideal digital-logic abstraction -- varies materially
with process/temperature/supply, the same class of gap #28's corner
campaigns already cover elsewhere in this design.

WHAT IS BEING MEASURED AND WHY IT IS SEPARABLE FROM
`sim/sar-sequencer-behavioral/`'s EXISTING FUNCTIONAL TESTBENCH.
`sim/sar-sequencer-behavioral/run_testbench.py` already proves this DUT's
bit-by-bit capture, phase timing, and auto-restart are functionally correct
at CLK=10 MHz (100 ns period) -- but it checks values at FIXED windows well
inside each phase (its own `.meas ... find ... at=<t>` style), which proves
"the right value has landed by this point in the period", not "how long
after the triggering CLK edge did it land". This experiment adds the
missing measurement: for each of the sequencer's 11 one-hot ring phases
(`ph_b9`..`ph_b0`, `ph_eoc`), it measures the wall-clock delay from the
50% (Vdd/2) crossing of the CLK rising edge that advances the ring into that
phase, to the 50% crossing of that phase's own output node -- a standard
propagation-delay convention, and the same TRIG(AT=)/TARG(CROSS=) `.meas`
idiom `sim/cdac-bit-trial-settling/`'s own `t_settle_*` measures already
use. `COMP_OUT` is tied to a fixed DC level here (0 V) rather than driven
with the two-cycle bit-pattern stimulus
`sim/sar-sequencer-behavioral/testbench/sar_sequencer_tb_fragment.spice`
uses: this experiment does not care about `DOUT*` correctness (already
proven functionally correct elsewhere) and `design/sar_sequencer.sch`'s own
one-hot ring/phase-generator chain (the dfrtp_1 flip-flops driving
`ph_sample`/`ph_b9..ph_b0`/`ph_eoc`) does not depend on `COMP_OUT` at all --
only the separate `DOUT*` capture registers (each gated by a mux2_1 through
its own bit's phase) do.

WHICH CLK EDGE ADVANCES WHICH PHASE. Derived directly from
`design/sar_sequencer.sch`'s own topology (an (N+2)-stage, N=10, one-hot
walking-ring shift chain: `RST_B` asynchronously presets the chain to
`ph_sample=1`/everything else 0, and every subsequent CLK rising edge shifts
the single set bit one stage forward), not asserted from a behavioral
testbench's timing table alone. With this experiment's own fixed CLK
stimulus -- `PULSE(0 Vdd 50n 1n 1n 50n 100n)` (first rising edge starts at
t=50 ns, 100 ns period) and `RST_B` released at t=221 ns, the same
convention `sar_sequencer_tb_fragment.spice` already uses -- the first CLK
rising edge strictly after `RST_B` releases is the 3rd (t=250 ns), and it is
this edge that shifts `ph_sample`->0, `ph_b9`->1. Every following edge
advances one more phase: edge k (k=3..13) drives (in order)
`ph_b9, ph_b8, ..., ph_b1, ph_b0, ph_eoc`. This mapping is cross-checked,
not just derived: `sar_sequencer_tb_fragment.spice`'s own static probe
times (e.g. its `phb9_c1`/`phb0_c1`/`pheoc_c1` `.meas ... find ... at=`
windows) land strictly inside, never straddling, the edge times this
script's own `_edge_time_ns()` computes for the same transitions.

No claim here is graded against a ratified spec row: `spec/target-spec.md`
is entirely DRAFT (#1/#27); the DR-006 phase-period figures quoted for
comparison are themselves downstream of the DRAFT sample-rate row (Section
7 Item 2), the same convention `sim/cdac-bit-trial-settling/`'s own record
already follows.

FULL-PVT-GRID MODE (``--corners``, added 2026-09-06). The single-corner
caveat above is what the ``--corners`` mode exists to close: it re-runs the
IDENTICAL stimulus and the identical 11 TRIG/TARG `.meas` statements at each
of the 9 one-at-a-time points of this repo's ratified corner set
(spec/target-spec.md's "Numeric rows -- RATIFIED 2026-08-19" section:
process `{tt, ss, ff, sf, fs}` x temperature `{-40, 27, 125} C` x supply
`{1.62, 1.8, 1.98} V`), the same OAT grid `sim/comparator-decision/`'s own
`regen-corners` campaign and `sim/sampling-acquisition-settling/`'s own
`--corners` mode already sweep. Only the `.lib` corner, `.temp`, and the
`vdd_val` parameter change per point -- the DUT netlist, the stimulus
shape, and the measurement convention are byte-identical to the
single-corner default. The 50% threshold tracks the supply at each point
(`vdd/2`), which is the standard propagation-delay convention, not a
per-corner threshold relaxation. The single-corner default behavior is
unchanged; `--corners` is purely additive.

Usage (from the repo root, after ``source sim/env.sh``)::

    python3 sim/sequencer-logic-delay/run_sequencer_logic_delay.py
    python3 sim/sequencer-logic-delay/run_sequencer_logic_delay.py --record
    # Full ratified PVT grid (9 OAT points) instead of the single
    # tt/27C/1.8V corner above:
    python3 sim/sequencer-logic-delay/run_sequencer_logic_delay.py --corners --record
    # Replay of a --corners record's committed DUT, stimulus and .meas cards
    # as ONE `klt sim` request on the batch fleet, written as its superseding
    # record (issue #811) -- see run_klt_corners_replay(). Refused, with
    # nothing submitted, once the named record already has a successor:
    python3 sim/sequencer-logic-delay/run_sequencer_logic_delay.py --klt-corners --supersedes 20260906-230516-0904419

A slower-but-progressing host may need a larger toolchain timeout budget
(the sky130_fd_sc_hd "combined" corner .lib carries a large fixed
per-invocation parse cost, ~13 s, the same fixed cost every sim/ experiment
against this cell library pays -- see
`sim/sar-sequencer-behavioral/run_testbench.py`'s own module docstring):

    SIM_NGSPICE_TIMEOUT_S=300 python3 sim/sequencer-logic-delay/run_sequencer_logic_delay.py --record
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
EXPERIMENT_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(SIM_DIR))
from harness import corners as corners_mod, evidence, klt_sim, measure, pdk, toolchain  # noqa: E402
from report.supersession import find_superseding_sibling  # noqa: E402

DESIGN_SCH = REPO_ROOT / "design" / "sar_sequencer.sch"
XSCHEMRC = REPO_ROOT / "sim" / "xschemrc"

VDD = 1.8
CORNER = "tt"
TEMP_C = 27.0

# Ratified corner-set axes (issue #28), per spec/target-spec.md's "Numeric
# rows -- RATIFIED 2026-08-19" section: -40/27/125C, +-10% supply, sky130
# process corners -- the same axes sim/comparator-decision/'s own
# regen-corners campaign and sim/sampling-acquisition-settling/'s own
# --corners mode sweep. Used only by the optional --corners mode below; the
# single-corner (tt/27C/1.8V) default behavior above is unchanged.
SUPPLY_TOLERANCE = corners_mod.RATIFIED_SUPPLY_TOLERANCE
TEMPS_C = corners_mod.RATIFIED_TEMPS_C
PROCESS_CORNERS = corners_mod.RATIFIED_PROCESS_CORNERS

# The single-corner (tt/27C/1.8V) record --corners's own evidence record
# cross-references as "the finding this campaign extends" -- PR #203,
# sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md.
SINGLE_CORNER_SEED_RECORD = "20260906-192230-1b5c996"

# CLK/RST_B stimulus -- same shape and relative timing as
# sim/sar-sequencer-behavioral/testbench/sar_sequencer_tb_fragment.spice's
# own convention (same DUT), so this experiment's own edge-to-phase mapping
# is directly comparable to that already-verified functional testbench,
# not built against a new, unrelated stimulus.
CLK_PERIOD_NS = 100.0
CLK_FIRST_EDGE_NS = 50.0
CLK_RISE_FALL_NS = 1.0
CLK_PULSE_WIDTH_NS = 50.0
RSTB_RELEASE_START_NS = 219.0
RSTB_RELEASE_END_NS = 221.0

FIRST_ADVANCING_EDGE_INDEX = 3  # 1-based CLK rising-edge count from t=0
# 11 one-hot ring phases, in shift order (ph_sample -> ph_b9 -> ... ->
# ph_b0 -> ph_eoc); ph_sample itself is reset-preset, not CLK-edge-driven,
# so it is not included here -- see module docstring.
PHASE_NODES = [f"ph_b{9 - j}" for j in range(10)] + ["ph_eoc"]


def _edge_time_ns(edge_index_1based: int) -> float:
    """Absolute time (ns) of the 50% (rising, Vdd/2) crossing of the k-th
    CLK pulse (k 1-based, counted from t=0) for this script's own fixed
    PULSE(...) stimulus."""
    edge_start = CLK_FIRST_EDGE_NS + (edge_index_1based - 1) * CLK_PERIOD_NS
    return edge_start + CLK_RISE_FALL_NS / 2.0


TRAN_STOP_NS = _edge_time_ns(FIRST_ADVANCING_EDGE_INDEX + len(PHASE_NODES) - 1) + 30.0
TRAN_STEP_NS = 0.1

# DR-006-derived per-phase clock budget (1 CLK period per bit-trial phase,
# uniform allocation) -- same reference points sim/cdac-bit-trial-settling/
# already quotes, for comparison only, not a pass/fail gate against a
# ratified row.
T_PHASE_WORST_NS = 1.0e3 / 12.0   # 83.333... ns @ f_clk_max = 12 MHz
T_PHASE_SLOW_NS = 1.0e3 / 1.2     # 833.33... ns @ f_clk_min = 1.2 MHz

MEASURE_NAMES = [f"delay_{node[3:]}" for node in PHASE_NODES]  # "delay_b9".."delay_b0","delay_eoc"


def netlist_dut(scratch_dir: Path) -> Path:
    """Netlist design/sar_sequencer.sch with xschem (headless), returning the
    path to the generated .spice file. Raises RuntimeError on any xschem
    error/nonzero exit. Thin wrapper around toolchain.netlist_with_xschem()
    (issue #205), the same helper
    sim/sar-sequencer-behavioral/run_testbench.py's own `netlist_dut()` now
    uses for the identical DUT/output-filename pair."""
    return toolchain.netlist_with_xschem(
        DESIGN_SCH, scratch_dir, XSCHEMRC, "sar_sequencer.spice"
    )


def build_transient(
    dut_netlist_text: str,
    *,
    corner: str = CORNER,
    temp_c: float = TEMP_C,
    vdd: float = VDD,
) -> tuple[str, dict[str, float]]:
    """One transient deck: the freshly-netlisted DUT plus a fixed CLK/RST_B/
    COMP_OUT stimulus and one TRIG(AT=)/TARG(CROSS=1) `.meas` per ring
    phase. Returns (netlist_text, edge_times) where edge_times maps each
    `.meas` name to the CLK-edge trigger time it is measured from (ns)."""
    info = pdk.resolve()
    stdcell_spice = (
        info.variant_dir / "libs.ref" / "sky130_fd_sc_hd" / "spice" / "sky130_fd_sc_hd.spice"
    )
    if not stdcell_spice.is_file():
        raise RuntimeError(f"sky130_fd_sc_hd combined SPICE deck not found at {stdcell_spice}")

    dut_lines = [ln for ln in dut_netlist_text.splitlines() if ln.strip() != ".end"]
    vth = round(vdd / 2, 6)

    lines = [
        "* sequencer-logic-delay -- standalone CLK-to-phase-output",
        "* propagation-delay testbench (issue #121), NOT routed through",
        "* sim/run_corners.py / sim/monte_carlo.py -- same divergence",
        "* sim/sar-sequencer-behavioral/run_testbench.py's own module",
        "* docstring already documents (their shared .control block only",
        "* supports .op analysis; this is a transient/digital timing check).",
        f"* corner={corner} temp={temp_c}C supply={vdd}V",
        f".lib {info.ngspice_lib} {corner}",
        f".temp {temp_c}",
        f".param vdd_val = {vdd}",
        f".include {stdcell_spice}",
        "",
        *dut_lines,
        "",
        "VVPWR VPWR 0 DC {vdd_val}",
        "VVGND VGND 0 DC 0",
        "VCLK CLK 0 PULSE(0 {vdd_val} "
        f"{CLK_FIRST_EDGE_NS}n {CLK_RISE_FALL_NS}n {CLK_RISE_FALL_NS}n "
        f"{CLK_PULSE_WIDTH_NS}n {CLK_PERIOD_NS}n)",
        "VRSTB RST_B 0 PWL(0 0 "
        f"{RSTB_RELEASE_START_NS}n 0 {RSTB_RELEASE_END_NS}n {{vdd_val}} "
        f"{TRAN_STOP_NS}n {{vdd_val}})",
        "* Tied fixed -- design/sar_sequencer.sch's own ring/phase-generator",
        "* chain (ph_sample/ph_b9..ph_b0/ph_eoc) does not depend on",
        "* COMP_OUT at all; only the separate DOUT* capture registers do",
        "* (see module docstring). DOUT*/COMP_OUT correctness is out of",
        "* this experiment's scope -- already proven by",
        "* sim/sar-sequencer-behavioral/.",
        "VCOMP COMP_OUT 0 DC 0",
        "",
        f".tran {TRAN_STEP_NS}n {TRAN_STOP_NS}n",
    ]

    edge_times: dict[str, float] = {}
    for j, node in enumerate(PHASE_NODES):
        edge_idx = FIRST_ADVANCING_EDGE_INDEX + j
        trig_t = _edge_time_ns(edge_idx)
        name = f"delay_{node[3:]}"
        lines.append(
            f".meas tran {name} TRIG AT={trig_t}n TARG V({node}) VAL={vth} CROSS=1"
        )
        edge_times[name] = trig_t
    lines.append(".end")

    return "\n".join(lines) + "\n", edge_times


def _run(netlist: str, scratch: Path, tag: str) -> dict[str, float]:
    """Retry policy documented once in toolchain.run_ngspice_with_retry()."""
    log_text = toolchain.run_ngspice_with_retry(netlist, scratch, tag)
    return measure.parse(log_text, MEASURE_NAMES, anchored=False)


def netlist_and_check(scratch: Path, quiet: bool = False) -> str:
    """Netlist the DUT once and assert every instance resolves to
    sky130_fd_sc_hd. Split out of run_all() so the --corners campaign can
    reuse ONE netlisting step across all 9 corner points -- the schematic
    does not depend on the corner, only the `.lib`/`.temp`/`vdd_val` lines
    the transient deck adds around it do."""
    dut_path = netlist_dut(scratch / "netlist")
    dut_text = dut_path.read_text()
    if not quiet:
        print(f"OK: {DESIGN_SCH.relative_to(REPO_ROOT)} netlisted cleanly ({dut_path}).")

    non_hd = [
        ln for ln in dut_text.splitlines()
        if ln.strip().startswith("x") and "sky130_fd_sc_hd__" not in ln
    ]
    if non_hd:
        raise RuntimeError(
            "instance(s) not resolving to sky130_fd_sc_hd found in the DUT "
            f"netlist: {non_hd}"
        )
    n_instances = len([ln for ln in dut_text.splitlines() if ln.strip().startswith("x")])
    if not quiet:
        print(f"OK: all {n_instances} standard-cell instances resolve to sky130_fd_sc_hd.")
    return dut_text


def run_point(
    scratch: Path,
    dut_text: str,
    *,
    corner: str = CORNER,
    temp_c: float = TEMP_C,
    vdd: float = VDD,
    quiet: bool = False,
    tag: str = "sequencer_logic_delay",
) -> tuple[list[dict], str]:
    """One PVT point: build the transient deck around an already-netlisted
    DUT, run it, and return (per-phase rows, deck text)."""
    netlist, edge_times = build_transient(dut_text, corner=corner, temp_c=temp_c, vdd=vdd)
    m = _run(netlist, scratch, tag)

    rows = []
    for name in MEASURE_NAMES:
        delay_s = m.get(name)
        delay_ns = delay_s * 1e9 if delay_s is not None else None
        rows.append({
            "name": name,
            "phase": name[len("delay_"):],
            "trig_edge_ns": edge_times[name],
            "delay_ns": delay_ns,
        })
        if not quiet:
            delay_str = (
                f"{delay_ns:.5f} ns" if delay_ns is not None else "N/A (no crossing found)"
            )
            print(f"{name}: trig_edge={edge_times[name]:.1f}ns  delay={delay_str}")

    return rows, netlist


def run_all(scratch: Path) -> tuple[list[dict], str]:
    """Single-corner (tt/27C/1.8V) default path -- unchanged behavior."""
    dut_text = netlist_and_check(scratch)
    return run_point(scratch, dut_text)


def run_corners(scratch: Path, quiet: bool = False) -> list[dict]:
    """Full ratified-corner-set OAT sweep of run_point(): the same PVT grid
    sim/comparator-decision/'s own regen-corners campaign and
    sim/sampling-acquisition-settling/'s own --corners mode use
    (spec/target-spec.md's "Numeric rows -- RATIFIED 2026-08-19" section:
    -40/27/125C, +-10% supply, sky130 process corners), applied to this
    experiment's own per-phase CLK-to-phase-output propagation delay. This
    does NOT change the mechanism measured -- it re-runs the identical
    stimulus and the identical 11 `.meas` statements at 9 PVT points instead
    of 1, to see whether the tt/27C/1.8V finding (266.9x margin inside the
    DR-006-derived worst-case phase budget) holds, worsens, or improves
    across process/temperature/supply. Real standard-cell gate delay varies
    materially with all three axes, which is exactly why the single-corner
    record declined to call itself PVT-complete.
    """
    pdk.resolve_or_raise()
    dut_text = netlist_and_check(scratch, quiet=quiet)

    points: list[dict] = []
    for process_corner, temp_c, supply_v, cid in corners_mod.sweep(
        VDD, SUPPLY_TOLERANCE, PROCESS_CORNERS, TEMPS_C, quiet=quiet
    ):
        rows, netlist = run_point(
            scratch, dut_text, corner=process_corner, temp_c=temp_c, vdd=supply_v,
            quiet=True, tag=f"sequencer_logic_delay_{cid}",
        )
        valid = [r for r in rows if r["delay_ns"] is not None]
        complete = len(valid) == len(rows)
        worst = max(valid, key=lambda r: r["delay_ns"]) if valid else None
        points.append({
            "corner": process_corner, "temp_c": temp_c, "supply_v": supply_v,
            "corner_id": cid, "complete": complete, "rows": rows,
            "worst_phase": worst["phase"] if worst else None,
            "worst_delay_ns": worst["delay_ns"] if worst else None,
            "netlist": netlist,
        })
        if not quiet:
            if worst is not None:
                print(
                    f"  worst phase `{worst['phase']}`: "
                    f"delay={worst['delay_ns']:.5f} ns "
                    f"({T_PHASE_WORST_NS / worst['delay_ns']:.1f}x inside the "
                    f"{T_PHASE_WORST_NS:.3f} ns DR-006 budget)"
                    + ("" if complete else "  [INCOMPLETE: some phases had no crossing]")
                )
            else:
                print("  INCOMPLETE: no phase produced a TRIG/TARG crossing")
    return points


def write_record(
    rows: list[dict], netlist_sample: str, supersedes: str = ""
) -> None:
    prov = evidence.resolve_provenance(EXPERIMENT_DIR, netlist_sample)
    record_id = prov.record_id
    netlist_sha = prov.netlist_sha
    pdk_line = prov.pdk_line
    ng_version = prov.ng_version

    lines: list[str] = []
    a = lines.append
    a(f"# SAR sequencer CLK-to-phase-output propagation-delay budget -- {record_id}")
    a("")
    a("- **Record ID**: " + record_id)
    a(
        "- **Claim**: quantifies, for the first time in this repo, how long "
        "`design/sar_sequencer.sch`'s own walking-one ring sequencer takes, "
        "after each CLK rising edge, to produce a valid one-hot phase-select "
        "output -- isolating the sequencer's own logic-delay mechanism from "
        "every other sample-rate contributor (CDAC array switch settling, "
        "comparator decision delay, sampling front end acquisition). Answers "
        "`docs/chipalooza/challenge-4-proposal.md` Section 7 Item 2 in "
        "part -- one more input to a full sample-rate re-derivation, not "
        "that re-derivation itself. No claim against a ratified spec row: "
        "`spec/target-spec.md` is entirely DRAFT (#1/#27); the DR-006 "
        "phase-period figures quoted below are themselves downstream of "
        "the DRAFT sample-rate row."
    )
    a(
        "- **Netlist provenance**: `design/sar_sequencer.sch`, netlisted "
        "fresh by `xschem` on every run (same DUT, same netlisting step "
        "`sim/sar-sequencer-behavioral/run_testbench.py` already uses and "
        "verifies functionally); this script adds only the CLK/RST_B/"
        "COMP_OUT stimulus and the TRIG/TARG propagation-delay `.meas` "
        "statements, no schematic change."
    )
    a(
        "- **Point/corner matrix**: `tt`/27C/1.8V only -- a mechanism-"
        "isolating, single-corner first-pass budget, the same precedent "
        "`sim/vcm-drive-budget/run_vcm_drive_budget.py` and "
        "`sim/cdac-bit-trial-settling/run_bit_trial_settling.py` already "
        "established. Real standard-cell gate delay varies materially with "
        "process/temperature/supply; full PVT coverage of this same budget "
        "is open, same class of gap as #28's corner campaigns elsewhere in "
        "this design."
    )
    a(
        "- **Phases measured**: all 11 CLK-edge-driven ring phases "
        "(`ph_b9`..`ph_b0`, `ph_eoc`) -- every phase transition this "
        "design's own (N+2)-stage, N=10, one-hot ring produces after its "
        "reset-preset `ph_sample` state. `ph_sample` itself is excluded: it "
        "is asynchronously reset-preset, not CLK-edge-driven, a different "
        "mechanism than the logic delay measured here."
    )
    a(
        "- **DR-006 phase-period reference points**: "
        f"{T_PHASE_WORST_NS:.3f} ns (worst case, f_clk=12 MHz, one CLK "
        f"period per bit-trial phase) and {T_PHASE_SLOW_NS:.2f} ns (slow "
        "end, f_clk=1.2 MHz) -- quoted for comparison only, not a pass/"
        "fail gate against a ratified row."
    )
    a("")
    a("## CLK-to-phase-output propagation delay")
    a("")
    a(
        "Delay is measured from the 50% (Vdd/2) crossing of the CLK rising "
        "edge that advances the ring into each phase, to the 50% crossing "
        "of that phase's own output node -- ngspice's own "
        "`TRIG AT=... TARG ... CROSS=1` measure result, already "
        "`(targ_time - trig_time)`, the same convention "
        "`sim/cdac-bit-trial-settling/`'s own `t_settle_*` measures use."
    )
    a("")
    a("| Phase | Triggering CLK edge (ns) | Delay (ns) |")
    a("|---|---|---|")
    for r in rows:
        delay_str = f"{r['delay_ns']:.5f}" if r["delay_ns"] is not None else "N/A"
        a(f"| `{r['phase']}` | {r['trig_edge_ns']:.1f} | {delay_str} |")
    a("")

    valid_rows = [r for r in rows if r["delay_ns"] is not None]
    notes = []
    if valid_rows:
        worst = max(valid_rows, key=lambda r: r["delay_ns"])
        margin_worst = T_PHASE_WORST_NS / worst["delay_ns"]
        notes.append(
            f"Worst case across all {len(valid_rows)}/{len(rows)} phases "
            f"measured: `{worst['phase']}`, delay = {worst['delay_ns']:.4f} "
            f"ns -- {margin_worst:.1f}x margin inside the DR-006-derived "
            f"worst-case (12 MHz) {T_PHASE_WORST_NS:.3f} ns phase budget, "
            "isolating the sequencer's own logic delay alone (no CDAC "
            "settling, no comparator decision time, no sampling front-end "
            "acquisition time included)."
        )
    if len(valid_rows) < len(rows):
        missing = [r["phase"] for r in rows if r["delay_ns"] is None]
        notes.append(
            f"{len(rows) - len(valid_rows)}/{len(rows)} phase(s) produced no "
            f"TRIG/TARG crossing: {missing} -- treat this record as "
            "incomplete evidence, not a passing result, until re-run "
            "clean."
        )
    notes.append(
        "This is a first-pass, single-corner (tt/27C/1.8V) budget that "
        "isolates ONE mechanism only (the sequencer's own CLK-to-phase-"
        "output logic delay, `design/sar_sequencer.sch`). It does NOT "
        "include CDAC array switch-settling time "
        "(`sim/cdac-bit-trial-settling/`), comparator decision delay "
        "(`sim/comparator-decision/`), sampling front-end acquisition time "
        "(still wholly unmeasured), or any PVT corner beyond tt/27C/1.8V. "
        "A full sample-rate re-derivation "
        "(`docs/chipalooza/challenge-4-proposal.md` Section 7 Item 2) needs "
        "all of those combined, over the full PVT grid, which remains "
        "open. What this record newly establishes is that the sequencer's "
        "own logic-delay contribution, at this corner, is not the "
        "bottleneck relative to the DR-006-derived phase budget -- "
        "narrowing, not closing, the open item."
    )

    a("## Result")
    a("")
    for n in notes:
        a("- " + n)
    a("")

    lines.extend(evidence.environment_block(
        pdk_line, ng_version, netlist_sha,
        extra={
            "Corner/temp/VDD": "tt / 27C / 1.8V (single point, first-pass)",
            "tran step": f"{TRAN_STEP_NS} ns",
        },
    ))
    a("")
    lines.extend(evidence.footer_lines(
        "sim/sequencer-logic-delay/run_sequencer_logic_delay.py", supersedes
    ))

    evidence.close_record(prov, lines, "Record")
    evidence.write_latest_pointer(EXPERIMENT_DIR, record_id)


def write_corners_record(points: list[dict], supersedes: str = "") -> Path:
    """Evidence record for the full ratified-PVT-grid --corners campaign,
    same `corners/<record_id>/` per-point-deck layout
    sim/comparator-decision/'s own regen-corners campaign and
    sim/sampling-acquisition-settling/'s own --corners mode already use."""
    # Netlist snapshot: the tt/27C/1.8V baseline point's own deck, the same
    # single-point convention write_record() above uses, so a reader can
    # diff it directly against the single-corner record's own snapshot.
    run = evidence.resolve_corners_provenance(EXPERIMENT_DIR, points, VDD)
    record_id = run.record_id
    record_path = run.record_path
    netlist_sha = run.netlist_sha
    pdk_line = run.pdk_line
    ng_version = run.ng_version
    process_corners_run = run.process_corners_run
    temps_run = run.temps_run
    supplies_run = run.supplies_run

    lines: list[str] = []
    a = lines.append
    a(
        "# SAR sequencer CLK-to-phase-output propagation-delay budget -- "
        f"full PVT grid -- {record_id}"
    )
    a("")
    a(f"- **Record ID**: {record_id}")
    a(
        "- **Claim**: extends the single-corner (tt/27C/1.8V) finding in "
        f"[`records/{SINGLE_CORNER_SEED_RECORD}.md`]"
        f"({SINGLE_CORNER_SEED_RECORD}.md) -- that "
        "`design/sar_sequencer.sch`'s own walking-one ring sequencer "
        "produces a valid one-hot phase-select output far inside the "
        "DR-006-derived worst-case (12 MHz) bit-trial phase budget -- to "
        "the FULL ratified PVT corner set (spec/target-spec.md's \"Numeric "
        "rows -- RATIFIED 2026-08-19\" section: -40/27/125C, +-10% supply, "
        "sky130 process corners), the same OAT grid "
        "sim/comparator-decision/'s own regen-corners campaign and "
        "sim/sampling-acquisition-settling/'s own --corners mode sweep. "
        "Identical stimulus, identical DUT, and the identical 11 TRIG/TARG "
        "`.meas` statements as the single-corner record (see that record "
        "and this script's own module docstring for the edge-to-phase "
        "mapping derivation) -- only the corner point changes per run. No "
        "claim here is graded against a ratified spec row: "
        "`spec/target-spec.md`'s sample-rate row is entirely DRAFT "
        "(#1/#27), and the DR-006 phase-period figures quoted below are "
        "themselves downstream of that DRAFT row."
    )
    a(
        "- **Netlist provenance**: `design/sar_sequencer.sch`, netlisted "
        "fresh by `xschem` ONCE per campaign run and reused unchanged at "
        "every corner point (the schematic does not depend on the corner) "
        "-- only `.lib`/`.temp`/`vdd_val` vary per point. No schematic "
        "change; this script adds only the CLK/RST_B/COMP_OUT stimulus and "
        "the propagation-delay `.meas` statements. Netlist snapshot above "
        "is the tt/27C/1.8V baseline point's deck; every point's own deck "
        f"is committed under `corners/{record_id}/`."
    )
    a(
        corners_mod.corner_matrix_summary_line(
            process_corners_run, temps_run, supplies_run, len(points)
        )
    )
    a(
        "- **Threshold convention**: the 50% crossing threshold is `vdd/2` "
        "at each point, tracking that point's own supply (1.62/1.8/1.98 V "
        "-> 0.81/0.9/0.99 V). That is the standard propagation-delay "
        "convention, not a per-corner threshold relaxation."
    )
    a(
        "- **Phases measured**: all 11 CLK-edge-driven ring phases "
        "(`ph_b9`..`ph_b0`, `ph_eoc`) at every corner point -- "
        f"{11 * len(points)} phase measurements in total. `ph_sample` is "
        "excluded at every point for the same reason as the single-corner "
        "record: it is asynchronously reset-preset, not CLK-edge-driven."
    )
    a(
        "- **DR-006 phase-period reference points**: "
        f"{T_PHASE_WORST_NS:.3f} ns (worst case, f_clk=12 MHz, one CLK "
        f"period per bit-trial phase) and {T_PHASE_SLOW_NS:.2f} ns (slow "
        "end, f_clk=1.2 MHz) -- quoted for comparison only, not a pass/"
        "fail gate against a ratified row."
    )
    a("")
    lines.extend(worst_phase_result_lines(points))

    lines.extend(evidence.environment_block(
        pdk_line, ng_version, netlist_sha,
        extra={"tran step": f"{TRAN_STEP_NS} ns"},
    ))
    a("")
    lines.extend(evidence.footer_lines(
        "sim/sequencer-logic-delay/run_sequencer_logic_delay.py", supersedes
    ))

    evidence.close_record(run, lines, "Record")
    evidence.write_latest_pointer(EXPERIMENT_DIR, record_id)
    return record_path


def worst_phase_result_lines(points: list[dict]) -> list[str]:
    """The per-corner worst-phase table and the "## Result" notes every
    corners-shaped record of this campaign carries -- shared by the local
    --corners writer and the issue #811 replay writer so the two records
    cannot drift in how they state the same table."""
    incomplete = [p for p in points if not p["complete"]]
    complete_points = [p for p in points if p["complete"]]
    out: list[str] = []
    a = out.append
    a("## Worst-phase CLK-to-phase-output delay, per corner")
    a("")
    a(
        "\"Worst phase\" is whichever of the 11 ring phases has the largest "
        "delay at that corner (not necessarily the same phase at every "
        "corner). Margin is the DR-006-derived worst-case (12 MHz) "
        f"{T_PHASE_WORST_NS:.3f} ns phase budget divided by that delay."
    )
    a("")
    a("| Corner | Worst phase | Worst delay (ns) | Margin vs. DR-006 budget | Phases measured |")
    a("|---|---|---|---|---|")
    for p in points:
        n_valid = len([r for r in p["rows"] if r["delay_ns"] is not None])
        if p["worst_delay_ns"] is None:
            a(f"| `{p['corner_id']}` | -- | INCOMPLETE | -- | {n_valid}/{len(p['rows'])} |")
            continue
        margin = T_PHASE_WORST_NS / p["worst_delay_ns"]
        a(
            f"| `{p['corner_id']}` | `{p['worst_phase']}` | "
            f"{p['worst_delay_ns']:.5f} | {margin:.1f}x | "
            f"{n_valid}/{len(p['rows'])} |"
        )
    a("")

    notes: list[str] = []
    if incomplete:
        bad = ", ".join(p["corner_id"] for p in incomplete)
        notes.append(
            f"**{len(incomplete)}/{len(points)} corner points produced "
            f"incomplete measurements ({bad})** -- treat this record as "
            "partial evidence at those points, not a passing or failing "
            "result, until re-run clean."
        )
    if complete_points:
        binding = max(complete_points, key=lambda p: p["worst_delay_ns"])
        best = min(complete_points, key=lambda p: p["worst_delay_ns"])
        binding_margin = T_PHASE_WORST_NS / binding["worst_delay_ns"]
        spread = binding["worst_delay_ns"] / best["worst_delay_ns"]
        all_clear = all(
            p["worst_delay_ns"] < T_PHASE_WORST_NS for p in complete_points
        )
        notes.append(
            f"**Binding corner (largest delay): `{binding['corner_id']}`**, "
            f"phase `{binding['worst_phase']}` at "
            f"{binding['worst_delay_ns']:.4f} ns -- {binding_margin:.1f}x "
            f"inside the DR-006-derived worst-case (12 MHz) "
            f"{T_PHASE_WORST_NS:.3f} ns phase budget. Fastest corner: "
            f"`{best['corner_id']}`, {best['worst_delay_ns']:.4f} ns "
            f"({T_PHASE_WORST_NS / best['worst_delay_ns']:.1f}x). "
            f"Worst-to-best spread across the ratified grid: {spread:.2f}x."
        )
        if all_clear:
            notes.append(
                f"**All {len(complete_points)}/{len(points)} ratified corner "
                "points clear the DR-006-derived worst-case phase budget**, "
                "every one of them by more than two orders of magnitude -- "
                "the single-corner (tt/27C/1.8V) finding was not a "
                "corner-specific artifact, and the sequencer's own "
                "logic delay is not the sample-rate bottleneck anywhere on "
                "this design's ratified PVT grid. This raises the weight of "
                "that finding from \"one corner, narrows the open item\" to "
                "\"every ratified corner, same conclusion\", and takes this "
                "mechanism from single-corner to PVT-complete. Headroom "
                "against a DRAFT, not-yet-ratified figure -- not a pass "
                "against a ratified spec line."
            )
        else:
            over = ", ".join(
                p["corner_id"] for p in complete_points
                if p["worst_delay_ns"] >= T_PHASE_WORST_NS
            )
            notes.append(
                f"**Not every corner point clears the DR-006-derived "
                f"worst-case phase budget** ({over} exceed it) -- the "
                "single-corner (tt/27C/1.8V) margin did NOT hold across the "
                "ratified PVT grid; see the per-corner table above."
            )
    # The status of the other three mechanisms is not this campaign's
    # observation, so it is not restated here (the predecessor's September
    # wording described them as they stood then); the proposal's Section 7
    # Item 2 tracks each by its own record.
    notes.append(
        "This campaign measures ONE mechanism (the sequencer's own "
        "CLK-to-phase-output logic delay, `design/sar_sequencer.sch`) "
        "across the full ratified PVT grid -- it does NOT combine with the "
        "other three named mechanisms (CDAC array switch settling, "
        "comparator decision delay, sampling front-end acquisition) into an "
        "end-to-end sample-rate figure, and it does not re-measure them: "
        "each of those is recorded by its own campaign "
        "(`docs/chipalooza/challenge-4-proposal.md` Section 7 Item 2). A "
        "full sample-rate re-derivation still needs all four combined, "
        "over the full PVT grid, which remains open."
    )

    a("## Result")
    a("")
    for n in notes:
        a("- " + n)
    a("")
    return out


# --------------------------------------------------------------------------- #
# Issue #811: a --corners record replayed on the batch fleet as ONE
# `klt sim` request, written as the SUPERSEDING record of the earlier one.
#
# The --corners writer above netlists the current schematic and assembles a
# deck per corner locally. A requalification under a new PDK pin has to
# measure the SAME circuit and stimulus the earlier record measured, so
# this mode reads the predecessor's nine committed per-corner decks out of
# `corners/<record-id>/` and replays them: their circuit body (the DUT and
# the CLK/RST_B/COMP_OUT sources, byte-identical in all nine) becomes the
# one shared deck body, and the `.lib`/`.temp`/`.tran`/`.meas` cards move
# into the request, where `klt sim` applies them as axes. Everything is
# validated before an evidence id is allocated or anything is submitted.
# --------------------------------------------------------------------------- #

#: `models` of the `klt sim` request: the PDK-relative spelling every other
#: klt campaign in this repo uses, resolved by the executing worker against
#: its own PDK_ROOT.
KLT_MODELS = {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"}

#: The standard-cell subcircuit deck the DUT's `sky130_fd_sc_hd__*`
#: instances resolve to, expanded by `klt sim` on the box that runs the deck.
STDCELL_INCLUDE = "$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice"

#: The deck's own supply parameter, swept as the `corners.params` axis (every
#: source card is an expression in `{vdd_val}`, and `corners.supply_v`
#: `alter`s a source INSTANCE -- klt refuses it for a PWL/PULSE source).
VDD_PARAM = "vdd_val"

#: How one shared `.meas` set follows the supply axis. Each committed deck
#: carries the literal `vdd/2` of its own supply (0.81/0.9/0.99 V); a
#: `klt sim` measurement card is static, so the threshold is spelled as the
#: expression ngspice evaluates per corner -- the same three values.
THRESHOLD_EXPR = "{0.5*vdd_val}"

#: Per-unit `klt sim` kill. The fleet compares a request's conservative
#: fully-serial bound, `timeout_s * units + overhead`, with its whole-job
#: ceiling and kills a job still running at the ceiling; 300 s holds the
#: nine-unit bound at 2820 s, inside the 3600 s ceiling and in ONE job.
KLT_TIMEOUT_S = 300.0
FLEET_MAX_JOB_S = 3600.0
FLEET_JOB_OVERHEAD_S = 120.0

#: Precision both records' delays are compared at: the per-corner table's own
#: five decimals, the only precision the superseded evidence carries.
_DELAY_DP = 5

_RECORD_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,}")

#: One row of a corners record's own per-corner table:
#: `| `tt_27c_1.80v` | `b1` | 0.31227 | 266.9x | 11/11 |`.
_TABLE_ROW_RE = re.compile(
    r"^\| `(?P<corner>[a-z]+_-?\d+c_\d+(?:\.\d+)?v)` \| `(?P<phase>\w+)` \| "
    r"(?P<delay>\d+(?:\.\d+)?) \| (?P<margin>\d+(?:\.\d+)?)x \| (?P<n>\d+)/(?P<total>\d+) \|$",
    re.M,
)

#: One `.meas` card of a committed deck:
#: `.meas tran delay_b9 TRIG AT=250.5n TARG V(ph_b9) VAL=0.9 CROSS=1`.
_MEAS_RE = re.compile(
    r"^\.meas\s+tran\s+(\w+)\s+TRIG\s+AT=(\S+)\s+TARG\s+V\((\w+)\)\s+VAL=(\S+)\s+CROSS=1$",
    re.IGNORECASE,
)


def _record_field(record_text: str, label: str) -> str | None:
    """A record's `- **<label>**: <value>` or Environment `- <label>: <value>`
    line, or None."""
    match = re.search(
        rf"^- (?:\*\*{re.escape(label)}\*\*|{re.escape(label)}): (.+)$", record_text, re.M
    )
    return match.group(1).strip() if match else None


def _writer_command(record_text: str) -> str | None:
    """The command a record's own `Written by `...`` footer names, or None."""
    match = re.search(r"^Written by `([^`]+)`", record_text, re.M)
    return match.group(1) if match else None


def instance_cards(netlist_text: str) -> list[str]:
    """A netlist's instance cards (its `x...` lines) -- the line set two
    snapshots of a DUT are compared by."""
    return [
        ln.strip() for ln in netlist_text.splitlines()
        if ln.strip().lower().startswith("x")
    ]


def parse_corner_table(record_text: str) -> dict[str, tuple[str, float]]:
    """`{corner_id: (worst_phase, worst_delay_ns)}` read from a corners
    record's per-corner table -- the figures exactly as that record PRINTED
    them."""
    section = record_text.partition(
        "\n## Worst-phase CLK-to-phase-output delay, per corner\n"
    )[2].partition("\n## ")[0]
    return {
        match.group("corner"): (match.group("phase"), float(match.group("delay")))
        for match in _TABLE_ROW_RE.finditer(section)
    }


def parse_meas_card(card: str) -> tuple[str, str, str, str, str]:
    """A committed deck's `.meas` card as `(name, at, node, val, card)`. A
    card that is not this campaign's TRIG(AT=)/TARG(CROSS=1) form fails here
    instead of producing a request that measures something else."""
    match = _MEAS_RE.match(card.strip())
    if match is None:
        raise ValueError(f"unparsed .meas card in a committed deck: {card!r}")
    return (*match.groups(), card.strip())


def check_meas_cards(meas: list[tuple], supply_v: float) -> None:
    """The 11 cards must be this campaign's own: one per ring phase in shift
    order, each triggered at that phase's advancing CLK edge, each at the
    literal `vdd/2` of the deck's own supply."""
    if len(meas) != len(PHASE_NODES):
        raise ValueError(f"expected {len(PHASE_NODES)} .meas cards, found {len(meas)}")
    for j, (name, at, node, val, _card) in enumerate(meas):
        edge = _edge_time_ns(FIRST_ADVANCING_EDGE_INDEX + j)
        if (
            name != MEASURE_NAMES[j]
            or node != PHASE_NODES[j]
            or float(at.rstrip("n")) != edge
            or float(val) != round(supply_v / 2, 6)
        ):
            raise ValueError(
                f".meas card {j} differs from this campaign's: "
                f"{name} AT={at} V({node}) VAL={val}"
            )


def parse_committed_deck(text: str) -> dict:
    """Split one committed per-corner deck into its corner cards, its
    circuit body (the lines between the `.include` and the `.tran`), its
    `.meas` cards and its `.tran` arguments -- the pieces a `klt sim`
    request is built from."""
    lines = text.splitlines()

    def one(prefix: str) -> str:
        hits = [ln for ln in lines if ln.startswith(prefix)]
        if len(hits) != 1:
            raise ValueError(f"expected exactly one {prefix.strip()!r} card, found {len(hits)}")
        return hits[0]

    if lines[-1].strip() != ".end" or [ln.strip() for ln in lines].count(".end") != 1:
        raise ValueError("a committed deck does not end with its single .end card")
    return {
        "process": one(".lib ").split()[2],
        "temp_c": float(one(".temp ").split()[1]),
        "supply_v": float(one(f".param {VDD_PARAM} =").partition("=")[2]),
        "tran_args": one(".tran ").split(None, 1)[1].strip(),
        "meas": [parse_meas_card(ln) for ln in lines if ln.startswith(".meas ")],
        "body": "\n".join(lines[lines.index(one(".include ")) + 1: lines.index(one(".tran "))]) + "\n",
    }


class CornersPredecessor(NamedTuple):
    record_id: str
    text: str
    table: dict[str, tuple[str, float]]
    snapshot: str
    body: str
    meas: list[tuple]
    tran_args: str
    points: list[tuple[str, float, float]]
    decks: dict[str, str]


def load_corners_predecessor(supersedes: str) -> CornersPredecessor:
    """Resolve and validate every replay input before allocating an evidence
    id or submitting: the record, its table, its netlist snapshot and the
    nine committed per-corner decks the snapshot was taken from."""
    reference = supersedes.partition(" -- ")[0].strip()
    link = re.fullmatch(r"\[`?records/([^/]+)\.md`?\]\((?:records/)?\1\.md\)", reference)
    value = link.group(1) if link else reference.strip("`")
    record_id = value.removeprefix("records/").removesuffix(".md")
    if not _RECORD_ID_RE.fullmatch(record_id) or value not in (record_id, f"records/{record_id}.md"):
        raise ValueError("expected a record ID or a records/<id>.md reference")
    text = (EXPERIMENT_DIR / "records" / f"{record_id}.md").read_text()
    if f"- **Record ID**: {record_id}" not in text.splitlines():
        raise ValueError("record ID differs from the requested predecessor")
    if not all(_record_field(text, field) for field in ("PDK", "ngspice")):
        raise ValueError("missing PDK or ngspice in the predecessor's Environment block")
    # The --corners writer's footer names the runner without the flag, so a
    # corners record is recognised by what only it carries: the per-corner
    # table over the full OAT star and the nine committed decks under it.
    if (_writer_command(text) or "").split()[:1] != ["sim/sequencer-logic-delay/run_sequencer_logic_delay.py"]:
        raise ValueError("the predecessor was not written by this campaign's runner")
    grid = corners_mod.ratified_oat_grid(VDD, SUPPLY_TOLERANCE, PROCESS_CORNERS, TEMPS_C)
    want = {corners_mod.corner_id(*point): point for point in grid}
    table = parse_corner_table(text)
    if set(table) != set(want) or len(_TABLE_ROW_RE.findall(text)) != len(want):
        raise ValueError("the predecessor's per-corner table is not the nine-corner OAT star")
    snapshot = (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").read_text()
    if _record_field(text, "DUT netlist sha256") != f"`{evidence.sha256_text(snapshot)}`":
        raise ValueError(f"DUT snapshot {record_id}.spice differs from its recorded SHA-256")
    decks_dir = EXPERIMENT_DIR / "corners" / record_id
    decks: dict[str, str] = {}
    parsed: dict[str, dict] = {}
    points: list[tuple[str, float, float]] = []
    for cid, point in sorted(want.items()):
        deck = (decks_dir / f"{cid}.spice").read_text()
        decks[cid] = deck
        parsed[cid] = parse_committed_deck(deck)
        if (parsed[cid]["process"], parsed[cid]["temp_c"], parsed[cid]["supply_v"]) != point:
            raise ValueError(f"committed deck {cid}.spice carries a different corner than its name")
        check_meas_cards(parsed[cid]["meas"], point[2])
        points.append(point)
    bodies = {d["body"] for d in parsed.values()}
    tran_args = {d["tran_args"] for d in parsed.values()}
    if len(bodies) != 1 or len(tran_args) != 1:
        raise ValueError("the committed per-corner decks do not share one circuit body and analysis")
    body = bodies.pop()
    if instance_cards(body) != instance_cards(snapshot):
        raise ValueError("the committed decks' DUT differs from the record's netlist snapshot")
    baseline = corners_mod.corner_id(CORNER, TEMP_C, VDD)
    if decks[baseline] != snapshot:
        raise ValueError(f"committed deck {baseline}.spice is not the record's netlist snapshot")
    return CornersPredecessor(
        record_id, text, table, snapshot, body, parsed[baseline]["meas"],
        tran_args.pop(), points, decks,
    )


def replay_meas_card(meas: tuple[str, str, str, str, str]) -> str:
    """A committed `.meas` card with its literal `vdd/2` threshold spelled
    as THRESHOLD_EXPR; everything else on the card is unchanged."""
    name, _at, _node, val, card = meas
    rewritten = card.replace(f"VAL={val}", f"VAL={THRESHOLD_EXPR}")
    if rewritten == card or not rewritten.endswith(f"VAL={THRESHOLD_EXPR} CROSS=1"):
        raise RuntimeError(f"failed to re-spell the threshold of .meas card {name}: {card!r}")
    return rewritten


def build_replay_body(body: str) -> str:
    """The circuit BODY `klt sim` wraps: the committed decks' own body,
    byte for byte, behind the `.param` the corner axis addresses and the
    `$PDK_ROOT`-relative standard-cell include. No `.lib`, no `.temp`, no
    `.tran`, no `.meas`, no `.control`, no `.end` -- those come from the
    request."""
    return "\n".join([
        "* sequencer-logic-delay -- `klt sim` replay deck body (issue #811).",
        "* The DUT and the CLK/RST_B/COMP_OUT stimulus below are the",
        "* predecessor's committed per-corner decks' own circuit body, byte",
        "* for byte. klt sim supplies the .lib corner section, .temp, the",
        "* .tran analysis and the .meas cards, and sets vdd_val per corner.",
        "* One solver thread per unit: concurrent units on a shared runner",
        "* must not oversubscribe it.",
        ".options num_threads=1",
        f".param {VDD_PARAM} = {VDD:g}",
        f".include {STDCELL_INCLUDE}",
        body,
    ])


def build_replay_request(meas: list[tuple], tran_args: str, points: list[tuple]) -> dict:
    """The ONE `klt sim` request covering exactly `points`, with the
    committed `.meas` cards (threshold re-spelled) as its measurements."""
    corners, exclude = klt_sim.oat_corners(
        [corners_mod.corner_id(*point) for point in points], VDD_PARAM, axis="params"
    )
    cards = [replay_meas_card(m) for m in meas]
    request: dict = {
        "netlist": "tb.spice",
        "engine": "ngspice",
        "models": dict(KLT_MODELS),
        "corners": corners,
        "analysis": {"kind": "tran", "args": tran_args},
        "measurements": [
            {"name": name, "spice": card, "unit": "s"}
            for (name, _at, _node, _val, _card), card in zip(meas, cards)
        ],
        "options": {
            "timeout_s": KLT_TIMEOUT_S,
            "keep_artifacts": True,
            "save_vectors": klt_sim.saved_vectors(cards),
            "ngspice_init": ["set numdgt=10"],
        },
    }
    if exclude:
        request["exclude"] = exclude
    return request


def decode_replay_report(report: dict, meas: list[tuple]) -> list[dict]:
    """Decode a replay report into the --corners writer's own point shape
    (`corner`/`temp_c`/`supply_v`/`corner_id`/`complete`/`rows`/
    `worst_phase`/`worst_delay_ns`), so both records render from one table
    writer. The supply must be explicit in each corner's params (never
    assumed nominal); a reading that is absent or non-finite is reported
    missing, never zero."""
    points: list[dict] = []
    for corner in klt_sim.report_corners(report):
        params = corner.get("params") or {}
        if VDD_PARAM not in params or not klt_sim.finite(params[VDD_PARAM]):
            raise ValueError(
                f"corner {corner.get('corner_id')!r} carries no explicit "
                f"`{VDD_PARAM}` supply in its params -- refusing to assume nominal"
            )
        supply_v = float(params[VDD_PARAM])
        temp_c = float(corner["temperature_c"])
        values = klt_sim.corner_measurements(corner)
        rows = []
        for name, at, node, _val, _card in meas:
            value = values.get(name)
            rows.append({
                "name": name,
                "phase": node[len("ph_"):],
                "trig_edge_ns": float(at.rstrip("n")),
                "delay_ns": value * 1e9 if klt_sim.finite(value) else None,
            })
        valid = [r for r in rows if r["delay_ns"] is not None]
        worst = max(valid, key=lambda r: r["delay_ns"]) if valid else None
        points.append({
            "corner": corner["process"],
            "temp_c": temp_c,
            "supply_v": supply_v,
            "corner_id": corners_mod.corner_id(corner["process"], temp_c, supply_v),
            "complete": len(valid) == len(rows),
            "rows": rows,
            "worst_phase": worst["phase"] if worst else None,
            "worst_delay_ns": worst["delay_ns"] if worst else None,
            "status": corner.get("status"),
        })
    return points


def check_corner_identities(points: list[dict], grid: list[tuple]) -> str | None:
    """None when `points` holds exactly one result per grid point;
    otherwise a one-line reason. Guards against a count-only check passing
    a report that duplicates one corner and omits another."""
    want = sorted(corners_mod.corner_id(*point) for point in grid)
    got = sorted(p["corner_id"] for p in points)
    if got == want:
        return None
    dupes = sorted({c for c in got if got.count(c) > 1})
    missing = sorted(set(want) - set(got))
    extra = sorted(set(got) - set(want))
    return (
        f"report corners do not match the request (duplicated: {dupes or 'none'}; "
        f"missing: {missing or 'none'}; unrequested: {extra or 'none'})"
    )


def supersession_shortfalls(report: dict, points: list[dict]) -> list[str]:
    """Why this run may NOT be published as a successor record (issue #811):
    the worker must report the full target PDK pin, one ngspice version and
    one ngspice binary digest, and every phase at every corner must carry a
    measurement. A delay that clears (or misses) the DRAFT reference budget
    is not a shortfall."""
    info = klt_sim.run_info(report)
    target = f"{KLT_MODELS['pdk']} @ {pdk.resolve().open_pdks_commit_expected}"
    problems = []
    if info["worker_pdk"] != target:
        problems.append(
            f"executing-worker PDK is not `{target}` (seen: {info['worker_pdks_seen'] or 'none'})"
        )
    if not info["worker_ngspice"]:
        problems.append("no single executing-worker ngspice version")
    if info["worker_ngspice_binary_sha256"] is None:
        problems.append("no single executing-worker ngspice binary sha256")
    if any(row["delay_ns"] is None for p in points for row in p["rows"]):
        problems.append("at least one phase carries no measurement")
    return problems


def worker_digest_line(report: dict) -> str:
    """The record's one line on the executing worker's ngspice executable:
    the sha256 `klt sim`'s collector reported, or an explicit statement that
    none was. Never the submitting host's own binary standing in for a
    worker that did not report one."""
    info = klt_sim.run_info(report)
    digest = info["worker_ngspice_binary_sha256"]
    if digest is not None:
        return f"executing ngspice binary sha256 (worker): `{digest}`"
    reason = info["worker_ngspice_binary_sha256_reason"]
    return (
        "executing ngspice binary sha256 (worker): NOT REPORTED by the batch "
        "report (`environment.engine_build.binary_sha256` is "
        + (f"null, reason `{reason}`" if reason else "absent or null")
        + ") -- the worker-hash provenance condition is NOT met"
    )


def _copy_corner_logs(report: dict, corners_dir: Path) -> list[str]:
    """Copy each unit's ngspice log out of the (scratch) artifacts dir into
    `corners_dir` as committed raw evidence, returning the basenames."""
    copied = []
    for corner in report.get("corners") or []:
        log = ((corner.get("artifacts") or {}).get("log")) or ""
        if not log:
            continue
        source = Path(log)
        if not source.is_file():
            continue
        target = corners_dir / f"{corner.get('slug') or source.parent.name}.ngspice.log"
        if not target.exists():
            target.write_bytes(source.read_bytes())
        copied.append(target.name)
    return sorted(copied)


def _klt_run_lines(report: dict, request_rel: str, report_rel: str) -> list[str]:
    """The record's `## `klt sim` run` block: the batch job, the executing
    PDK/simulator, the tool versions and where the committed inputs live."""
    info = klt_sim.run_info(report)
    lines = []
    for job in info["jobs"] or [{}]:
        lines.append(
            f"- job `{job.get('job_id')}`, status `{info['status']}`, backend "
            f"`{info['resolved_backend']}`, executing PDK `{info['worker_pdk']}`, "
            f"executing simulator `{info['worker_ngspice']}`"
        )
        lines.append(
            f"- job `{job.get('job_id')}`: state `{job.get('state')}`, exit "
            f"`{job.get('exit_code')}`, runner klt `{job.get('runner_klt_version')}`, "
            f"client klt `{job.get('client_klt_version')}` (`{job.get('runner_compatibility')}`)"
        )
    lines.append(f"- request and deck body: `{request_rel}`; raw report: `{report_rel}`")
    lines.append(worker_digest_line(report))
    return lines


#: Deck differences from the committed per-corner decks, stated once here
#: and rendered into the record.
REPLAY_PORT_NOTES = [
    (
        "Threshold as an expression",
        "each committed deck carried the literal `vdd/2` of its own supply "
        "(0.81/0.9/0.99 V) on every `.meas` card; a `klt sim` measurement "
        f"card is static, so the one shared set spells it `{THRESHOLD_EXPR}`, "
        "which ngspice evaluates per corner to the same three values. The "
        "trigger times, the measured nodes and `CROSS=1` are unchanged."
    ),
    (
        "Standard-cell library include",
        f"`{STDCELL_INCLUDE}`, expanded by the executing worker against its "
        "own PDK_ROOT, in place of the committed decks' absolute path into "
        "the original operator's PDK install."
    ),
    (
        "Deck mechanics owned by the request",
        "`.options num_threads=1` (one solver thread per unit), the `.tran` "
        "arguments, the `.temp` and the `.meas` cards moved from the deck "
        "into the request's `corners`/`analysis`/`measurements` fields -- "
        "`klt sim` owns the `.control` wrapper. The request also asks for "
        "`set numdgt=10`, but that did not widen the `.meas` results: the "
        "worker logs and report carry each delay at six significant digits."
    ),
]


def comparison_lines(old: CornersPredecessor, points: list[dict]) -> list[str]:
    """Compare the measured delays at the precision published by the
    predecessor. The campaign has no ratified pass/fail threshold: the
    DR-006 phase budget it quotes is DRAFT, so every delay is an
    informational reading and the verdict of interest is whether each
    corner still measured all 11 phases inside it."""
    lines = [
        f"## Comparison with the superseded record (`{old.record_id}`, issue #811)",
        "",
        "This campaign has no ratified pass/fail threshold; its verdict is "
        "whether every phase at every corner produced a crossing, and the "
        "delays are informational readings. Deltas use the "
        f"{_DELAY_DP} decimal places printed by the predecessor; a worst-phase "
        "change names which phase was slowest, not a pass or fail. New "
        "delays are each reported value in seconds times 1e9 as a binary "
        f"(binary64) float, rounded to {_DELAY_DP} decimal places from that "
        "float's exact value (Python `round`), so a reading that is a decimal "
        "midpoint can differ in the last digit from decimal half-even "
        "rounding (`4.23475e-10` s prints as 0.42347 ns, not 0.42348).",
        "",
        "| corner-id | old worst phase | new worst phase | old worst delay (ns) | new worst delay (ns) | delta (ns) | old clears DR-006 budget | new clears DR-006 budget |",
        "|---|---|---|---|---|---|---|---|",
    ]
    deltas = []
    changed_phase = []
    changed_clear = []
    # A corner that missed any phase is incomplete whether or not its other
    # phases produced a worst-phase reading; the delta row stays blank for it.
    incomplete = [p["corner_id"] for p in points if not p["complete"]]
    for point in sorted(points, key=lambda p: p["corner_id"]):
        cid = point["corner_id"]
        old_phase, old_delay = old.table[cid]
        if not point["complete"]:
            n_valid = len([r for r in point["rows"] if r["delay_ns"] is not None])
            lines.append(
                f"| `{cid}` | `{old_phase}` | -- | {old_delay:.5f} | INCOMPLETE ({n_valid}/{len(PHASE_NODES)} phases) | -- | "
                f"{'yes' if old_delay < T_PHASE_WORST_NS else 'no'} | -- |"
            )
            continue
        new_delay = round(point["worst_delay_ns"], _DELAY_DP)
        delta = new_delay - old_delay
        deltas.append((abs(delta), cid))
        old_clears = old_delay < T_PHASE_WORST_NS
        new_clears = point["worst_delay_ns"] < T_PHASE_WORST_NS
        if old_phase != point["worst_phase"]:
            changed_phase.append(f"`{cid}` (`{old_phase}` there, `{point['worst_phase']}` here)")
        if old_clears != new_clears:
            changed_clear.append(f"`{cid}` ({'clears' if old_clears else 'misses'} there, {'clears' if new_clears else 'misses'} here)")
        lines.append(
            f"| `{cid}` | `{old_phase}` | `{point['worst_phase']}` | {old_delay:.5f} | "
            f"{new_delay:.5f} | {delta:+.5f} | {'yes' if old_clears else 'no'} | "
            f"{'yes' if new_clears else 'no'} |"
        )
    n = len(points)
    lines.append("")
    lines.append(
        f"- **Measurement completeness**: {n - len(incomplete)}/{n} corners measured all "
        f"{len(PHASE_NODES)} phases in this run."
        + (" Incomplete: " + ", ".join(f"`{c}`" for c in incomplete) + " -- the verdict of "
           "this record is FAIL at those corners." if incomplete else "")
    )
    if deltas:
        largest, where = max(deltas)
        lines.append(
            f"- **Delay delta** (informational): largest |delta| {largest:.5f} ns at `{where}`."
        )
    lines.append(
        f"- **Worst-phase agreement**: {n - len(changed_phase)}/{n} corners name the same "
        "slowest phase in both records."
        + (" Changed at " + ", ".join(changed_phase) + "." if changed_phase else "")
    )
    lines.append(
        f"- **DR-006 reference budget ({T_PHASE_WORST_NS:.3f} ns, DRAFT)**: "
        f"{n - len(changed_clear)}/{n} corners read the same side of it in both records."
        + (" Changed at " + ", ".join(changed_clear) + "." if changed_clear else "")
    )
    return lines


def difference_lines(old: CornersPredecessor, report: dict, body: str) -> list[str]:
    """What the two runs share and what differs between them, every `old`
    value read out of the superseded record."""
    info = klt_sim.run_info(report)
    cards_sha = evidence.sha256_text("\n".join(m[4] for m in old.meas) + "\n")
    return [
        "",
        "### Differences from the superseded record that bear on the comparison",
        "",
        f"- **PDK**: {_record_field(old.text, 'PDK')} there, `{info['worker_pdk']}` here.",
        f"- **Simulator**: {_record_field(old.text, 'ngspice')} there (no binary digest "
        f"recorded). Here: {info['worker_ngspice']}, {worker_digest_line(report)}.",
        f"- **Execution**: the predecessor names `{_writer_command(old.text)}`, a local "
        "ngspice loop over nine per-corner decks. Here the same nine points are ONE "
        "`klt sim` request on the batch fleet; see the job and tool versions above.",
        f"- **DUT**: replay of `netlist-snapshots/{old.record_id}.spice` "
        f"({len(instance_cards(old.snapshot))} instance cards, snapshot SHA-256 "
        f"`{evidence.sha256_text(old.snapshot)}`), the `tt`/27C/{VDD:.2f} V point's own "
        "committed deck.",
        f"- **Stimulus**: the committed decks' circuit body (`corners/{old.record_id}/*.spice`, "
        f"byte-identical in all nine; body SHA-256 `{evidence.sha256_text(old.body)}`), "
        "used verbatim.",
        f"- **Measurement cards**: the committed decks' own 11 cards "
        f"(SHA-256 `{cards_sha}`), threshold re-spelled as "
        f"`{THRESHOLD_EXPR}` -- see the deck differences below.",
        f"- **Replayed deck**: SHA-256 `{evidence.sha256_text(body)}`; the writer publishes "
        "a successor only when the submitted deck and request are this replay.",
        "",
    ]


def write_klt_corners_record(
    old: CornersPredecessor, points: list[dict], report: dict, body: str,
    prov: evidence.ProvenanceInfo, request_rel: str, report_rel: str, logs: list[str],
) -> Path:
    """The superseding record of a --corners record, from a batch replay."""
    record_id = prov.record_id
    incomplete = [p for p in points if not p["complete"]]
    complete_points = [p for p in points if p["complete"]]
    info = klt_sim.run_info(report)

    lines: list[str] = []
    a = lines.append
    a("# SAR sequencer CLK-to-phase-output propagation-delay budget -- replay on the batch fleet -- " + record_id)
    a("")
    a(f"- **Record ID**: {record_id}")
    a(
        "- **Claim**: the same claim as "
        f"[`records/{old.record_id}.md`]({old.record_id}.md) -- that "
        "`design/sar_sequencer.sch`'s own walking-one ring sequencer produces a "
        "valid one-hot phase-select output far inside the DR-006-derived "
        "worst-case (12 MHz) bit-trial phase budget at every point of the "
        "FULL ratified PVT corner set (spec/target-spec.md's \"Numeric rows "
        "-- RATIFIED 2026-08-19\" section), extending the single-corner "
        f"finding in [`records/{SINGLE_CORNER_SEED_RECORD}.md`]({SINGLE_CORNER_SEED_RECORD}.md). "
        "Issue #811's requalification under the current `open_pdks` pin: this "
        f"record supersedes `records/{old.record_id}.md` for the same claim, "
        "and the section \"Comparison with the superseded record\" below "
        "states what the two runs share and what differs between them. No "
        "claim here is graded against a ratified spec row: the sample-rate "
        "row is DRAFT (#1/#27), and the DR-006 phase-period figures quoted "
        "below are themselves downstream of that DRAFT row."
    )
    a(
        f"- **Netlist provenance**: archived DUT `netlist-snapshots/{old.record_id}.spice` "
        "(the predecessor's own snapshot, byte-identical) -- no re-netlisting. "
        "Every point's deck in the predecessor's run is committed under "
        f"`corners/{old.record_id}/`; this run's one shared deck body and "
        f"request are committed under `corners/{record_id}/request/`."
    )
    a(
        corners_mod.corner_matrix_summary_line(
            sorted({p["corner"] for p in points}),
            sorted({p["temp_c"] for p in points}),
            sorted({p["supply_v"] for p in points}),
            len(points),
        )
    )
    a(
        "- **Threshold convention**: the 50% crossing threshold is `vdd/2` "
        "at each point, tracking that point's own supply (1.62/1.8/1.98 V "
        "-> 0.81/0.9/0.99 V), exactly as in the predecessor's committed "
        f"decks; here it is spelled `{THRESHOLD_EXPR}` on the shared cards."
    )
    a(
        "- **Phases measured**: all 11 CLK-edge-driven ring phases "
        f"(`ph_b9`..`ph_b0`, `ph_eoc`) at every corner point -- "
        f"{11 * len(points)} phase measurements in total. `ph_sample` is "
        "excluded at every point for the same reason as the single-corner "
        "record: it is asynchronously reset-preset, not CLK-edge-driven."
    )
    a(
        "- **DR-006 phase-period reference points**: "
        f"{T_PHASE_WORST_NS:.3f} ns (worst case, f_clk=12 MHz, one CLK "
        f"period per bit-trial phase) and {T_PHASE_SLOW_NS:.2f} ns (slow "
        "end, f_clk=1.2 MHz) -- quoted for comparison only, not a pass/"
        "fail gate against a ratified row."
    )
    a(
        f"- **Overall**: {'PASS' if not incomplete else 'FAIL'} "
        f"({len(complete_points)}/{len(points)} corner points produced all "
        f"{len(MEASURE_NAMES)} phase delays)"
    )
    a("")
    lines.extend(worst_phase_result_lines(points))
    if logs:
        a("## Raw per-corner ngspice logs")
        a("")
        for name in logs:
            a(f"- `corners/{record_id}/{name}`")
        a("")
    a("## `klt sim` run")
    a("")
    lines.extend(_klt_run_lines(report, request_rel, report_rel))
    a("")
    a("## Deck differences from the predecessor's committed per-corner decks")
    a("")
    a("Each is a consequence of one shared deck body with the corner applied as an axis, not a change of mechanism:")
    a("")
    for title, note in REPLAY_PORT_NOTES:
        a(f"- **{title}.** {note}")
    lines.extend(comparison_lines(old, points))
    lines.extend(difference_lines(old, report, body))
    # `environment_block` opens its own `## Environment` header.
    lines.extend(
        evidence.environment_block(
            f"{info['worker_pdk']} (executing worker)" if info["worker_pdk"] else prov.pdk_line,
            f"{info['worker_ngspice']} (executing worker)" if info["worker_ngspice"] else prov.ng_version,
            prov.netlist_sha,
            extra={
                "klt (client)": report.get("provenance", {}).get("klt_version", "unknown"),
                "klt (fleet runner)": (
                    (info["jobs"] or [{}])[0].get("runner_klt_version") or "unknown"
                ),
                "Submitting host (not the executor)": f"{prov.pdk_line} / {prov.ng_version}",
                "tran step": f"{TRAN_STEP_NS} ns",
            },
        )
    )
    a("")
    lines.extend(evidence.footer_lines(
        "sim/sequencer-logic-delay/run_sequencer_logic_delay.py --klt-corners", old.record_id
    ))
    return evidence.close_record(prov, lines, "Record")


def _refuse_second_successor(record_id: str) -> bool:
    """Whether `record_id` already has a successor, saying so on stderr."""
    successor = find_superseding_sibling(EXPERIMENT_DIR / "records" / f"{record_id}.md")
    if successor is None:
        return False
    print(
        f"Refusing to supersede {record_id}: {successor.name} already does.",
        file=sys.stderr,
    )
    return True


@contextlib.contextmanager
def _publication_lock():
    """Exclusive advisory lock on `records/` itself, so no lock file is left
    in the evidence tree."""
    fd = os.open(EXPERIMENT_DIR / "records", os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def run_klt_corners_replay(
    supersedes: str, backend: str | None = None, quiet: bool = False,
    capacity_wait_s: float = klt_sim.DEFAULT_CAPACITY_WAIT_S,
) -> int:
    """Replay a --corners record's committed decks as ONE `klt sim` request
    on the batch fleet and mint its superseding record (issue #811).

    The predecessor's snapshot, decks, table and comparison inputs are
    validated before anything is allocated or submitted; the record is
    published only when the report's input hash is the submitted deck's,
    the report covers exactly the predecessor's nine corners, and the
    worker reported the target PDK pin, one ngspice version and one binary
    digest. `capacity_wait_s` may lengthen the harness's
    `--wait-for-capacity` but never shorten or drop it: a superseding grid
    requires the batch backend."""
    floor = klt_sim.DEFAULT_CAPACITY_WAIT_S
    if capacity_wait_s is None or not math.isfinite(capacity_wait_s) or capacity_wait_s < floor:
        print(
            f"Refusing capacity wait {capacity_wait_s!r}: it must be a finite "
            f"number of seconds, at least {floor:g}.",
            file=sys.stderr,
        )
        return 1
    if backend not in (None, "batch"):
        print("A superseding grid requires the batch backend.", file=sys.stderr)
        return 1
    gate = toolchain.preflight()
    if gate is not None:
        return gate
    try:
        old = load_corners_predecessor(supersedes)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot replay predecessor {supersedes!r}: {exc}", file=sys.stderr)
        return 1
    # Checked before anything is allocated or submitted (and again at
    # publication): a record gets one direct successor.
    if _refuse_second_successor(old.record_id):
        return 1
    grid = corners_mod.ratified_oat_grid(VDD, SUPPLY_TOLERANCE, PROCESS_CORNERS, TEMPS_C)
    body = build_replay_body(old.body)
    request = build_replay_request(old.meas, old.tran_args, old.points)

    prov = evidence.resolve_provenance(EXPERIMENT_DIR, old.snapshot)
    record_id = prov.record_id
    corners_dir = EXPERIMENT_DIR / "corners" / record_id
    request_dir = corners_dir / "request"
    # `klt_sim.submit()` reuses a report.json by path alone, so an existing
    # directory could attach old results to these inputs.
    try:
        corners_dir.mkdir(parents=True)
    except FileExistsError:
        print(f"Refusing to reuse evidence directory {corners_dir}.", file=sys.stderr)
        return 1
    request_dir.mkdir()
    (request_dir / "tb.spice").write_text(body)
    (request_dir / "request.json").write_text(json.dumps(request, indent=1) + "\n")

    with tempfile.TemporaryDirectory(prefix="sequencer-logic-delay-klt-") as scratch:
        try:
            report = klt_sim.submit(
                request_dir / "request.json",
                Path(scratch) / "out",
                backend="batch",
                capacity_wait_s=capacity_wait_s,
                label="sequencer-logic-delay corners replay",
                report_path=corners_dir / "report.json",
            )
        except klt_sim.SubmitError as exc:
            print(f"Submission failed for {request_dir}: {exc}", file=sys.stderr)
            return 1
        logs = _copy_corner_logs(report, corners_dir)

    submitted = f"sha256:{evidence.sha256_text(body)}"
    measured = ((report.get("provenance") or {}).get("input") or {}).get("content_hash")
    if measured != submitted:
        print(
            f"FAIL: the report's input hash ({measured}) is not the submitted "
            f"deck's ({submitted}) -- refusing to grade it.",
            file=sys.stderr,
        )
        return 1
    try:
        points = decode_replay_report(report, old.meas)
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    mismatch = check_corner_identities(points, grid)
    if mismatch is not None:
        print(f"FAIL: {mismatch} -- refusing to grade a mismatched grid.", file=sys.stderr)
        return 1

    incomplete = [p for p in points if not p["complete"]]
    for p in sorted(points, key=lambda p: p["corner_id"]):
        if quiet:
            continue
        if p["worst_delay_ns"] is None:
            print(f"  {p['corner_id']}: INCOMPLETE (no phase produced a TRIG/TARG crossing)")
            continue
        print(
            f"  {p['corner_id']}: worst phase `{p['worst_phase']}`: "
            f"delay={p['worst_delay_ns']:.5f} ns "
            f"({T_PHASE_WORST_NS / p['worst_delay_ns']:.1f}x inside the "
            f"{T_PHASE_WORST_NS:.3f} ns DR-006 budget)"
        )
    shortfalls = supersession_shortfalls(report, points)
    if shortfalls:
        # No record is written, so the id's snapshot is not evidence either.
        (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").unlink(missing_ok=True)
        print(
            f"Not publishing a successor to {old.record_id}: " + "; ".join(shortfalls)
            + f". Run artifacts are kept in {corners_dir}.",
            file=sys.stderr,
        )
        return 1
    # The job can take long enough for another run to publish meanwhile; the
    # lock makes the re-check and the publication one step on this checkout.
    with _publication_lock():
        if _refuse_second_successor(old.record_id):
            (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").unlink(missing_ok=True)
            print(f"Run artifacts are kept in {corners_dir}.", file=sys.stderr)
            return 1
        write_klt_corners_record(
            old, points, report, body, prov, f"corners/{record_id}/request",
            f"corners/{record_id}/report.json", logs,
        )
        evidence.write_latest_pointer(EXPERIMENT_DIR, record_id)
    print(
        f"\nOVERALL: {'PASS' if not incomplete else 'FAIL'} ({len(points) - len(incomplete)}/{len(points)} "
        f"corner points produced all {len(MEASURE_NAMES)} phase delays)"
    )
    return 0 if not incomplete else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="write an evidence record")
    parser.add_argument(
        "--corners", action="store_true",
        help="run the full ratified PVT grid (9 OAT points) instead of the "
        "single tt/27C/1.8V corner",
    )
    parser.add_argument(
        "--klt-corners", action="store_true",
        help="replay a --corners record's committed decks as ONE `klt sim` "
        "request on the batch fleet and write its superseding record "
        "(issue #811); requires --supersedes <record-id>",
    )
    parser.add_argument(
        "--backend", default=None,
        help="backend override for --klt-corners (default: klt's own / $KLT_SIM_BACKEND)",
    )
    parser.add_argument(
        "--capacity-wait-s", type=float, default=klt_sim.DEFAULT_CAPACITY_WAIT_S,
        help="seconds --wait-for-capacity waits out a batch_no_capacity refusal "
             "(default and minimum: the harness's 600)",
    )
    evidence.add_supersedes_argument(parser)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if args.klt_corners:
        if not args.supersedes:
            parser.error("--klt-corners replays a --corners record: pass --supersedes <record-id>")
        return run_klt_corners_replay(
            args.supersedes, backend=args.backend, quiet=args.quiet,
            capacity_wait_s=args.capacity_wait_s,
        )

    gate = toolchain.preflight()
    if gate is not None:
        return gate

    with tempfile.TemporaryDirectory(prefix="sequencer-logic-delay-") as tmp:
        scratch = Path(tmp)

        if args.corners:
            points = run_corners(scratch, quiet=args.quiet)
            incomplete = [p for p in points if not p["complete"]]
            if incomplete:
                print(
                    f"FAIL: {len(incomplete)}/{len(points)} corner points "
                    "produced incomplete measurements."
                )
                if args.record:
                    write_corners_record(points, supersedes=args.supersedes)
                return 1
            print(
                f"\nOVERALL: PASS (all {len(points)} corner points produced "
                f"all {len(MEASURE_NAMES)} phase delays)"
            )
            if args.record:
                write_corners_record(points, supersedes=args.supersedes)
            return 0

        rows, netlist_sample = run_all(scratch)

        if any(r["delay_ns"] is None for r in rows):
            print("FAIL: one or more phases produced no TRIG/TARG crossing.")
            if args.record:
                write_record(rows, netlist_sample, supersedes=args.supersedes)
            return 1

        print("\nOVERALL: PASS (all 11 phases produced a valid crossing)")
        if args.record:
            write_record(rows, netlist_sample, supersedes=args.supersedes)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
