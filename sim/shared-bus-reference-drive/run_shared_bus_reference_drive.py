#!/usr/bin/env python3
"""Shared-analog-bus reference drive of the assembled ADC (issue #836).

    source sim/env.sh
    python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --check-env
    python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --probe
    python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --record --backend batch

WHAT THIS MEASURES. Whether the `VREFP`/`VREFN` reference can be delivered
over a shared analog bus -- a switch of at most 5 Ohm (the published ceiling
of "less than 5 ohms"), a bus capacitance and a bus-side source impedance --
without moving the converter's captured output codes, at every ratified PVT
corner. It is the first action of the 2026-12-19 operator ruling on #836: the
reference-drive campaign route (iii) of the Challenge #4 proposal's Section 7
Item 11 was missing, run so `VINP`/`VINN`/`VCM` can fit a three-dedicated-pad
slot IF shared-bus reference decoupling passes. It produces evidence only: it
chooses no route, edits no `spec/target-spec.md` row (DRAFT until #1) and
files no exception.

WHY A SECOND CAMPAIGN. `sim/reference-drive-budget/` (issue #841) swept a
series resistance only and says in its own README that it does not answer the
shared bus beyond the series term. As recorded there, 5 Ohm is inside the
0 LSB tier at all 9 corners but at two of them it IS the 0 LSB budget, so a
switch at the published ceiling sits on the edge of that tier -- and no
campaign had put a bus capacitance or a source impedance behind it. No value
for the bus capacitance, the decoupling or the other projects' loading is
published, so `c_bus` and `r_src` are SWEPT AXES here: no swept value is a
claim about the bus.

THE MODEL, PER PAD. The committed fragment's `VVREFP`/`VVREFN` (instance
names unchanged, so its own `i(vvrefp)`/`i(vvrefn)` cards still read the
SOURCE current) drive a bus node through `r_src`; the bus node carries
`c_bus` to ground; `r_sw` connects it to the die. The same network on both
pads. `r_sw` is FIXED at 5 Ohm and is not a swept axis; the control row is
`r_sw = r_src = 0`, `c_bus = 0`, the ideal drive -- the same control
`sim/reference-drive-budget/` uses. The `c_bus = 0` column is that campaign's
series sweep re-measured in this run at `R_ref = r_sw + r_src`, which is what
shows the network is wired as described, and the bare series drive every
`c_bus > 0` row is compared with.

TRANSIENT AND GRID SELECTION. The committed fragment runs for 6.3 us with
one discarded start-up conversion followed by one capture at each of five
input levels. The grid selects pairs with `r_src * c_bus <= TAU_MAX_S`
(one fifth of the discarded start-up conversion). In an isolated RC model
this allows an initial perturbation to decay to e^-5 or less of its initial
amplitude during start-up. The captured codes describe this input sequence.
The request saves neither bus-node voltage and includes no cycle-to-cycle
convergence measurement. The record lists the excluded ladder pairs.

THE CONTROL IS PER CORNER, NOT THE IDEAL CODE. Every corner carries its own
ideal-drive row and every delta is the code difference from THAT row, for the
reason `sim/reference-drive-budget/` records. The full-conversion record
`20261011-112119-188e94c` is 71-124 LSB off at `-0.78*V_REF` and 112 LSB
off at `+0.78*V_REF` across the ratified corners (the DR-021 droop).
Referencing the ideal code would charge that pre-existing defect to the
reference drive.

BUDGET TIERS. The control and swept captures must have valid phase timing.
For each swept `c_bus`, the largest `r_src` whose captured codes move from
the control by at most 0 (`0 LSB` tier) or 1 LSB (`1 LSB` tier) at every
input -- the same rule `sim/reference-drive-budget/` uses
(last passing rung in ascending order, right-censored at the column's top
rung, non-monotone flagged rather than hidden). The joint budget takes the
highest rung in the intersection of the passing sets. Because `c_bus` is a second
axis, the record ALSO states what the capacitance changes: which
(corner, r_src) pairs the bare series drive fails that some `c_bus > 0`
rescues, and which it passes that some `c_bus > 0` breaks. A pair the bare
drive already passes is never counted as a rescue (issue #874's rule).

CODE MOVEMENT AT A RAIL. `+0.78*V_REF` reads full scale in every control
row of the committed grids. An unchanged rail code prints `pin` and cannot
reveal movement farther out of range. An inward departure from either rail
prints its signed delta and counts toward the tier and first-movement
summary (issue #841 review).

WHAT THE TESTBENCH DOES NOT MODEL. Two RC networks and a switch resistance,
the same on both pads: no bond or trace inductance, no other load, no other
project's switching, no high-frequency behaviour of a shared bus, no
on-chip reference buffer. `VCM` and the supplies stay ideal at the die. The
inputs are DC (five levels, one conversion each) and the clock is the DR-006
worst case `f_clk = 12 MHz`. The results describe this network, sweep,
input sequence and conversion rate.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

EXPERIMENT_DIR = Path(__file__).resolve().parent
#: This runner's repo-relative path, as the record's `Written by` footer and
#: `sim/spec-coverage.json`'s bench index must spell it.
RUNNER_REL = "sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py"
SIM_DIR = EXPERIMENT_DIR.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "full-conversion-transient"))
sys.path.insert(0, str(SIM_DIR / "reference-drive-budget"))

# The DUT, the stimulus, the decoder, the solver policy, the ratified corner
# set, the OAT request shape and the ideal-drive cross-check readers are the
# #841 campaign's own: that module is imported and reused rather than copied,
# and nothing in it is modified by this one.
import run_reference_drive_budget as rdb  # noqa: E402

tb = rdb.tb
fc = rdb.fc
corners_mod = rdb.corners_mod
evidence = rdb.evidence
klt_sim = rdb.klt_sim
DUT_NETLIST = rdb.DUT_NETLIST
NOMINAL_SUPPLY_V = rdb.NOMINAL_SUPPLY_V
SOLVER_PROFILE = rdb.SOLVER_PROFILE
STDCELL_INCLUDE = rdb.STDCELL_INCLUDE
MODELS = dict(rdb.MODELS)
VDD_PARAM = rdb.VDD_PARAM
VREFP_CARD = rdb.VREFP_CARD
VREFN_CARD = rdb.VREFN_CARD
VREFP_DRIVE_NODE = rdb.VREFP_DRIVE_NODE
VREFN_DRIVE_NODE = rdb.VREFN_DRIVE_NODE

#: The three `corners.params` axis names this campaign adds to the fragment's
#: own supply parameter. `corners.params` addresses an existing top-level
#: `.param`, so all four are declared by `build_body()`.
R_SW_PARAM = "r_sw"
R_SRC_PARAM = "r_src"
C_BUS_PARAM = "c_bus"
PARAM_NAMES = (VDD_PARAM, R_SW_PARAM, R_SRC_PARAM, C_BUS_PARAM)

VREFP_BUS_NODE = "VREFP_BUS"
VREFN_BUS_NODE = "VREFN_BUS"

#: The published ceiling on the slot switch ("less than 5 ohms",
#: rules-4.html as quoted in the proposal's Section 7 Item 11 route (iii)).
#: The selected `r_sw` is held fixed across the swept rows and may not exceed
#: this ceiling.
MAX_R_SW_OHM = 5.0
DEFAULT_R_SW_OHM = 5.0
CONTROL_R_SW_OHM = 0.0
CONTROL_R_SRC_OHM = 0.0
CONTROL_C_BUS_F = 0.0

#: Swept bus capacitance per pad, farads: a decade ladder from a parasitic
#: scale (10 pF, a few times the array's own ~4.3 pF side) to a decoupling
#: scale (10 nF). `0` is REQUIRED (the bare series drive every `c_bus > 0`
#: row is compared against). No rung is a claim about the bus: none is
#: published, which is why the axis is swept at all.
DEFAULT_C_BUS_F: tuple[float, ...] = (0.0, 10e-12, 100e-12, 1e-9, 10e-9)
#: Swept bus-side source impedance per pad, Ohm. `0` is REQUIRED (the switch
#: alone). Above it the ladder is `sim/reference-drive-budget/`'s rungs minus
#: `r_sw` (5 Ohm), so the `c_bus = 0` column re-measures that campaign's
#: 50 / 200 / 800 / 3200 Ohm rows exactly -- in this run, on this fleet, under
#: one PDK commit.
DEFAULT_R_SRC_OHM: tuple[float, ...] = (0.0, 45.0, 195.0, 795.0, 3195.0)

#: Duration of the discarded start-up conversion, from the fragment.
STARTUP_WINDOW_S = tb.STARTUP_CONVERSIONS * tb.PHASES_PER_CONVERSION * tb.T_CLK_NS * 1e-9
#: Grid selection requires five nominal source-RC time constants to fit
#: inside the discarded start-up conversion.
STARTUP_TIME_CONSTANTS = 5
TAU_MAX_S = STARTUP_WINDOW_S / STARTUP_TIME_CONSTANTS

#: Budget tiers, in LSB of captured-code movement from the corner's own
#: control row (the #841 convention). The code-rail blindness rule is
#: `rdb.pinned_inputs()` / `rdb._delta_cells()`, reused as is.
TIER_LSB: tuple[float, ...] = tuple(rdb.TIER_LSB)

#: Per-UNIT kill and shard sizing: the same unit (a whole-ADC 6.3 us
#: transient) as `sim/reference-drive-budget/`, so the same numbers.
DEFAULT_TIMEOUT_S = rdb.DEFAULT_TIMEOUT_S
DEFAULT_CAPACITY_WAIT_S = klt_sim.DEFAULT_CAPACITY_WAIT_S
#: Bounded client-side re-submits to the SAME batch backend on a capacity
#: refusal, on top of `--wait-for-capacity` (`klt_sim.submit()`'s own knob):
#: this grid is three times that campaign's, and a burst that outwaits the
#: flag should wait again, not fail the step.
DEFAULT_CAPACITY_RETRIES = 2

GridPoint = tuple[float, float]  # (c_bus_f, r_src_ohm)


# --------------------------------------------------------------------------
# Deck assembly (pure; no PDK, no ngspice, no network)
# --------------------------------------------------------------------------
def split_fragment(fragment_text: str) -> tuple[str, list[str], str]:
    """The committed full-conversion fragment's three pieces -- the shared
    `harness.klt_sim.split_fragment()` the #841 campaign already binds to
    that fragment's own measurement names."""
    return rdb.split_fragment(fragment_text)


def bus_network_lines() -> list[str]:
    """The per-pad network this campaign inserts between the re-pointed
    source and the die."""
    return [
        "* --- issue #836: shared-analog-bus reference drive, per pad ---------",
        "* VVREFP/VVREFN keep their instance names, so the fragment's own",
        "* i(vvrefp)/i(vvrefn) cards still read the SOURCE current. Each",
        "* drives a bus node through r_src (bus-side source impedance); the",
        "* bus node carries c_bus (bus + decoupling capacitance) to ground;",
        "* r_sw (the slot switch) connects it to the die. Same values on",
        "* both pads. At r_sw = 0 or r_src = 0 ngspice rewrites the card to",
        "* its own 1e-12 Ohm floor (with a warning); at c_bus = 0 the",
        "* capacitor is a literal 0 F (an open; ngspice raises nothing), so",
        "* the control row's TOPOLOGY is identical to every swept row's.",
        f"RSRCP {VREFP_DRIVE_NODE} {VREFP_BUS_NODE} {{{R_SRC_PARAM}}}",
        f"CBUSP {VREFP_BUS_NODE} 0 {{{C_BUS_PARAM}}}",
        f"RSWP {VREFP_BUS_NODE} VREFP {{{R_SW_PARAM}}}",
        f"RSRCN {VREFN_DRIVE_NODE} {VREFN_BUS_NODE} {{{R_SRC_PARAM}}}",
        f"CBUSN {VREFN_BUS_NODE} 0 {{{C_BUS_PARAM}}}",
        f"RSWN {VREFN_BUS_NODE} VREFN {{{R_SW_PARAM}}}",
    ]


def patch_reference_sources(fragment_body: str) -> str:
    """Re-point the committed fragment's own `VVREFP`/`VVREFN` source cards
    at a drive-side node and insert the bus network between them and the die.

    The source INSTANCE names are unchanged, so the fragment's own
    `.meas tran i_vrefp avg i(vvrefp)` cards still measure the current the
    source delivers. Every other line of the fragment -- the clock, the
    reset, the input schedule, `VCM` and all four supply terminals -- is
    used verbatim."""
    text = fragment_body
    patched_refp = VREFP_CARD.replace(" VREFP 0 ", f" {VREFP_DRIVE_NODE} 0 ", 1)
    patched_refn = VREFN_CARD.replace(" VREFN 0 ", f" {VREFN_DRIVE_NODE} 0 ", 1)
    for old, new in ((VREFP_CARD, patched_refp), (VREFN_CARD, patched_refn)):
        if text.count(old) != 1:
            raise RuntimeError(
                f"expected exactly one `{old}` card in the committed fragment, found "
                f"{text.count(old)} -- the fragment changed shape; re-derive this campaign's "
                "reference re-pointing."
            )
        text = text.replace(old, new, 1)
    return text.replace(
        patched_refn, "\n".join([patched_refn, "", *bus_network_lines()]), 1
    )


def build_body(dut_text: str, fragment_text: str, *,
                stdcell_include: str = STDCELL_INCLUDE) -> str:
    """The circuit BODY `klt sim` wraps: no `.lib`, no `.temp`, no `.meas`,
    no `.tran`, no `.control`, no `.end` (docs/cli/sim.md, "Netlist
    convention"). `vdd_val`, `r_sw`, `r_src` and `c_bus` are declared at the
    control values because `corners.params` addresses an existing top-level
    `.param`."""
    frag_body, _meas, _tran = split_fragment(fragment_text)
    frag_body = patch_reference_sources(frag_body)
    dut_lines = [ln for ln in dut_text.splitlines() if ln.strip().lower() != ".end"]
    lines = [
        "* sim/shared-bus-reference-drive -- VREFP/VREFN behind a shared",
        "* analog bus (switch r_sw <= 5 Ohm, bus capacitance c_bus, bus-side",
        "* source impedance r_src) driving design/sar_adc_top.spice (issue",
        f"* #836). Assembled by {RUNNER_REL}.",
        "* Circuit body only: klt sim supplies the .lib corner section, .temp,",
        "* the .meas cards, the .tran analysis and the .control wrapper.",
        "* The stimulus/measurement fragment is sim/full-conversion-transient's,",
        "* used verbatim except for the two reference source cards.",
        f".param {VDD_PARAM} = {NOMINAL_SUPPLY_V:g}",
        f".param {R_SW_PARAM} = {CONTROL_R_SW_OHM:g}",
        f".param {R_SRC_PARAM} = {CONTROL_R_SRC_OHM:g}",
        f".param {C_BUS_PARAM} = {CONTROL_C_BUS_F:g}",
        f".include {stdcell_include}",
        "* VPWR/VGND have no schematic-graph node inside sar_sequencer (see",
        "* design/sar_adc_top.sch's header); the testbench ties them here.",
        ".global VPWR VGND",
        "",
        *dut_lines,
        "",
        frag_body,
        *fc.solver_profile_deck_lines(SOLVER_PROFILE),
    ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# The swept grid
# --------------------------------------------------------------------------
def _normalize(values: list[float], name: str) -> list[float]:
    """Sorted, de-duplicated, non-negative."""
    vals = sorted(set(float(v) for v in values))
    if not vals:
        raise ValueError(f"the swept {name} list is empty")
    if vals[0] < 0:
        raise ValueError(f"{name} values must be >= 0, got {vals[0]}")
    return vals


def tau_s(r_src_ohm: float, c_bus_f: float) -> float:
    """The bus replenishment time constant `r_src * c_bus`, seconds."""
    return r_src_ohm * c_bus_f


def _within_tau_bound(r_src_ohm: float, c_bus_f: float, tau_max_s: float) -> bool:
    return tau_s(r_src_ohm, c_bus_f) <= tau_max_s * (1.0 + 1e-9)


def swept_grid(c_values: list[float], r_values: list[float], *,
               tau_max_s: float = TAU_MAX_S) -> list[GridPoint]:
    """The `(c_bus, r_src)` pairs simulated at the fixed switch resistance:
    the product of the two ladders, less every pair whose replenishment time
    constant exceeds the grid-selection bound `tau_max_s`. Ordered by
    capacitance, then impedance."""
    return [(c, r) for c in c_values for r in r_values
            if _within_tau_bound(r, c, tau_max_s)]


def excluded_pairs(c_values: list[float], r_values: list[float], *,
                   tau_max_s: float = TAU_MAX_S) -> list[GridPoint]:
    """The ladder pairs `swept_grid()` leaves out, for the record to name."""
    return [(c, r) for c in c_values for r in r_values
            if not _within_tau_bound(r, c, tau_max_s)]


def check_r_sw(r_sw_ohm: float) -> float:
    """The switch resistance every swept row carries: above 0 (so a swept row
    is never the control) and no more than the published ceiling."""
    r_sw = float(r_sw_ohm)
    if not 0.0 < r_sw <= MAX_R_SW_OHM:
        raise ValueError(
            f"r_sw must be in (0, {MAX_R_SW_OHM:g}] Ohm -- above 0 so a swept row is "
            f"never the control, and at most the published ceiling; got {r_sw:g}"
        )
    return r_sw


def check_grid(c_values: list[float], r_values: list[float], r_sw_ohm: float,
               *, tau_max_s: float = TAU_MAX_S
               ) -> tuple[list[GridPoint], list[GridPoint], float]:
    """normalize both ladders, check the switch, and require that a recorded
    sweep carries `c_bus = 0` (the bare series drive every other column is
    compared against) and `r_src = 0` (the switch alone), so neither is
    reached by interpolation. Returns `(grid, excluded pairs, r_sw)`."""
    c_values = _normalize(c_values, "c_bus")
    r_values = _normalize(r_values, "r_src")
    missing = [name for name, vals, want in (
        ("c_bus", c_values, CONTROL_C_BUS_F), ("r_src", r_values, CONTROL_R_SRC_OHM))
        if want not in vals]
    if missing:
        raise ValueError(
            f"a recorded sweep must contain {CONTROL_C_BUS_F:g} F on c_bus (the bare "
            f"series drive) and {CONTROL_R_SRC_OHM:g} Ohm on r_src (the switch alone); "
            f"missing {missing}"
        )
    grid = swept_grid(c_values, r_values, tau_max_s=tau_max_s)
    if not grid:
        raise ValueError("no (c_bus, r_src) pair of the sweep is inside the time-constant bound")
    return grid, excluded_pairs(c_values, r_values, tau_max_s=tau_max_s), check_r_sw(r_sw_ohm)


def shard_count(n_units: int) -> int:
    """The #841 campaign's own shard sizing: the same unit, the same fleet
    ceiling, the same conservative serial budget."""
    return rdb.shard_count(n_units)


# --------------------------------------------------------------------------
# `klt sim` request
# --------------------------------------------------------------------------
def build_request(
    netlist_name: str,
    points: list[tuple[str, float, float]],
    grid: list[GridPoint],
    r_sw_ohm: float,
    meas_cards: list[str],
    tran_args: str,
    *,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    backend: str | None = None,
    capacity_wait_s: float | None = None,
    hosts: int | None = None,
    with_control: bool = True,
) -> dict:
    """ONE request covering exactly `points` x (control + `grid`).

    Per supply point the `corners.params` rows are the corner's own ideal-drive
    CONTROL row (`r_sw = r_src = 0`, `c_bus = 0`) followed by one row per
    swept pair at the fixed switch resistance, so the rows are the full
    supply x row product. The PVT star is the cross product of its distinct
    process and temperature values with the points it does not contain
    removed by `exclude`; the supply is a `corners.params` row rather than a
    `corners.supply_v` axis because every source in the committed fragment
    reads `{vdd_val}` and `alter` addresses instances, never a `.param`
    (docs/cli/sim.md, "Corner axes"). The `corners` block stays here because
    the rows are this campaign's own; `exclude` is the harness's one copy of
    that expansion (issue #1341).

    `with_control=False` drops the control rows: the single-unit `--probe`
    compares its codes against the #841 record's own rows and needs no
    control of its own. A recorded sweep never drops them."""
    procs = sorted({p for p, _, _ in points})
    temps = sorted({t for _, t, _ in points})
    vdds = sorted({v for _, _, v in points})
    rows = []
    for v in vdds:
        if with_control:
            rows.append((v, CONTROL_R_SW_OHM, CONTROL_C_BUS_F, CONTROL_R_SRC_OHM))
        rows += [(v, r_sw_ohm, c, r) for c, r in grid]
    _, exclude = klt_sim.oat_corners_from_points(points, VDD_PARAM, axis="params")
    req: dict = {
        "netlist": netlist_name,
        "engine": "ngspice",
        "models": dict(MODELS),
        "corners": {
            "process": procs,
            "temperature_c": temps,
            "params": {
                VDD_PARAM: [row[0] for row in rows],
                R_SW_PARAM: [row[1] for row in rows],
                C_BUS_PARAM: [row[2] for row in rows],
                R_SRC_PARAM: [row[3] for row in rows],
            },
        },
        "analysis": {"kind": "tran", "args": tran_args},
        "measurements": rdb.measurement_entries(meas_cards),
        "options": {
            "timeout_s": timeout_s,
            "keep_artifacts": True,
            "save_vectors": klt_sim.saved_vectors(meas_cards),
        },
    }
    if exclude:
        req["exclude"] = exclude
    if backend:
        req["backend"] = backend
    if hosts and hosts > 1:
        req["remote"] = {"hosts": hosts}
    if capacity_wait_s is not None:
        req["batch"] = {"capacity_wait_s": capacity_wait_s}
    return req


def ratified_points() -> list[tuple[str, float, float]]:
    """The ratified 9-point one-at-a-time PVT star (sim/harness/corners.py)."""
    return rdb.ratified_points()


# --------------------------------------------------------------------------
# Report reading (refuses an error envelope rather than inventing numbers)
# --------------------------------------------------------------------------
@dataclass
class BusUnit:
    process: str
    temp_c: float
    supply_v: float
    r_sw_ohm: float
    r_src_ohm: float
    c_bus_f: float
    status: str
    values: dict[str, float | None]
    errors: list[str] = field(default_factory=list)

    @property
    def point(self) -> tuple[str, float, float]:
        return (self.process, self.temp_c, self.supply_v)

    @property
    def grid_point(self) -> GridPoint:
        return (self.c_bus_f, self.r_src_ohm)

    @property
    def usable(self) -> bool:
        return self.status not in ("error", "inconclusive") and not self.errors


def read_report(report: dict) -> tuple[dict[tuple, BusUnit], dict]:
    """`{(process, temp_c, supply_v, r_sw, r_src, c_bus): BusUnit}` plus run
    info.

    Raises on an error envelope or a report with no `corners[]`, and refuses
    any corner that does not echo back all four `corners.params`: a campaign
    stops on those rather than reporting a budget it did not measure."""
    out: dict[tuple, BusUnit] = {}
    for c in klt_sim.report_corners(report):
        params = c.get("params") or {}
        missing = [name for name in PARAM_NAMES if name not in params]
        if missing:
            raise ValueError(
                f"corner {c.get('corner_id')!r} echoes no {missing} params -- the worker "
                "image does not implement corners.params; no result is read from it."
            )
        unit = BusUnit(
            process=str(c.get("process")),
            temp_c=float(c["temperature_c"]),
            supply_v=float(params[VDD_PARAM]),
            r_sw_ohm=float(params[R_SW_PARAM]),
            r_src_ohm=float(params[R_SRC_PARAM]),
            c_bus_f=float(params[C_BUS_PARAM]),
            status=str(c.get("status")),
            values=klt_sim.corner_measurements(c),
            errors=klt_sim.corner_error_codes(c),
        )
        key = (unit.process, unit.temp_c, unit.supply_v,
               unit.r_sw_ohm, unit.r_src_ohm, unit.c_bus_f)
        if key in out:
            raise ValueError(f"klt sim report has two corners at {key}")
        out[key] = unit
    return out, klt_sim.run_info(report)


# --------------------------------------------------------------------------
# Analysis: per-corner rows, deltas against that corner's own control, tiers
# --------------------------------------------------------------------------
def decode_row(unit: BusUnit) -> dict:
    """Captured codes + phase verdicts for one unit, using the full-conversion
    campaign's own decoder (same threshold, same MSB-first bit order)."""
    stream = fc.decode_code_stream(unit.values, unit.supply_v, tb.measured_conversions())
    codes = stream["codes"]
    all_phase_ok = all(stream["phase_ok"])
    return {
        "r_sw_ohm": unit.r_sw_ohm,
        "r_src_ohm": unit.r_src_ohm,
        "c_bus_f": unit.c_bus_f,
        "tau_s": tau_s(unit.r_src_ohm, unit.c_bus_f),
        "status": unit.status,
        "errors": list(unit.errors),
        "codes": codes,
        "phase_ok": stream["phase_ok"],
        "all_phase_ok": all_phase_ok,
        "complete": unit.usable and all_phase_ok and all(c is not None for c in codes),
        "i_vrefp_a": unit.values.get("i_vrefp"),
        "i_vrefn_a": unit.values.get("i_vrefn"),
    }


def _missing_row(r_sw_ohm: float, c_bus_f: float, r_src_ohm: float) -> dict:
    return {
        "r_sw_ohm": r_sw_ohm, "r_src_ohm": r_src_ohm, "c_bus_f": c_bus_f,
        "tau_s": tau_s(r_src_ohm, c_bus_f),
        "status": "missing", "errors": [], "codes": [None] * len(tb.measured_conversions()),
        "phase_ok": [], "all_phase_ok": False, "complete": False,
        "i_vrefp_a": None, "i_vrefn_a": None,
    }


def apply_control(rows: list[dict]) -> list[dict]:
    """Attach each row's code deltas against the SAME corner's control row
    (the one whose `r_sw` is 0). `deltas`/`max_abs_delta` are None wherever
    the control or the row itself is incomplete -- never zero, which would
    read as "no movement"."""
    control = next((r for r in rows if r["r_sw_ohm"] == CONTROL_R_SW_OHM), None)
    for row in rows:
        row["is_control"] = control is not None and row is control
        if control is None or not control["complete"] or not row["complete"]:
            row["deltas"] = None
            row["max_abs_delta"] = None
            continue
        deltas = [c - b for c, b in zip(row["codes"], control["codes"], strict=True)]
        row["deltas"] = deltas
        row["max_abs_delta"] = max(abs(d) for d in deltas)
    return rows


def row_at(corner: dict, c_bus_f: float, r_src_ohm: float) -> dict | None:
    """The swept row of `corner` at `(c_bus, r_src)`, or None when that pair
    is not in the grid."""
    return corner["rows_by_point"].get((c_bus_f, r_src_ohm))


def column_rows(corner: dict, c_bus_f: float) -> list[dict]:
    """The swept rows of `corner` at `c_bus`, ascending in `r_src`. The
    control row is not part of any column."""
    return sorted((r for (c, _r), r in corner["rows_by_point"].items() if c == c_bus_f),
                  key=lambda r: r["r_src_ohm"])


def _passes(row: dict, tier: float) -> bool:
    return row["max_abs_delta"] is not None and row["max_abs_delta"] <= tier


def column_budget(corner: dict, c_bus_f: float, tier: float) -> dict | None:
    """The largest swept `r_src` at this `c_bus` whose code movement from the
    control stays within `tier`.

    None when the corner's control is unusable or the column is empty. The
    largest verified pass is right-censored at the column's top rung.
    A measured failure below that pass makes the result non-monotone.
    Unknown rungs are tracked separately, including when no pass is verified.
    """
    col = column_rows(corner, c_bus_f)
    if not col or not corner["control_complete"]:
        return None
    highest = max((r["r_src_ohm"] for r in col if _passes(r, tier)), default=None)
    top = col[-1]["r_src_ohm"]
    return {
        "r_src_ohm": highest,
        "censored": highest == top,
        "monotone": highest is None or not any(
            r["r_src_ohm"] < highest and r["max_abs_delta"] is not None and not _passes(r, tier)
            for r in col),
        "top_ohm": top,
        "unknown_rungs": {r["r_src_ohm"] for r in col if r["max_abs_delta"] is None},
    }


def worst_corner_budget(analysis: dict, points: list, c_bus_f: float, tier: float
                        ) -> dict | None:
    """Largest swept rung that passes at every corner with a usable control.

    None when there is no usable corner or the column was not swept.
    `r_src_ohm` is None when the intersection is empty. A measured failure
    below a joint pass makes the result non-monotone. `set_by` lists the
    corners with a measured failure at the next swept rung (the first rung
    when the intersection is empty). At the sweep limit there is no next rung.
    `failed_rungs` have a measured tier failure at one or more corners;
    `unknown_rungs` have neither a joint pass nor a measured failure.
    """
    passing_by_corner = {}
    swept_rungs = set()
    failed_by_corner = {}
    for p in usable_points(analysis, points):
        corner = analysis[p]
        rows = column_rows(corner, c_bus_f)
        swept_rungs.update(row["r_src_ohm"] for row in rows)
        failed_by_corner[corner["corner_id"]] = {
            row["r_src_ohm"] for row in rows
            if row["max_abs_delta"] is not None and not _passes(row, tier)
        }
        passing_by_corner[corner["corner_id"]] = {
            row["r_src_ohm"] for row in rows if _passes(row, tier)
        }
    if not swept_rungs:
        return None
    joint_passes = set.intersection(*passing_by_corner.values())
    failed_rungs = set.union(*failed_by_corner.values())
    highest = max(joint_passes, default=None)
    top = max(swept_rungs)
    next_rung = min((r for r in swept_rungs if highest is None or r > highest),
                    default=None)
    return {
        "r_src_ohm": highest,
        "censored": highest == top,
        "monotone": highest is None or all(r >= highest for r in failed_rungs),
        "top_ohm": top,
        "failed_rungs": failed_rungs,
        "unknown_rungs": swept_rungs - joint_passes - failed_rungs,
        "set_by": [cid for cid, failures in failed_by_corner.items() if next_rung in failures],
    }


def first_movers(rows: list[dict]) -> dict | None:
    """The first rung with a verified code change, including inward rail movement.

    `rows` are ascending in `r_src`.
    """
    for row in rows:
        if row.get("deltas") is None or row.get("is_control"):
            continue
        movers = [i for i, d in enumerate(row["deltas"]) if d != 0]
        if movers:
            return {"r_src_ohm": row["r_src_ohm"], "inputs": movers}
    return None


def ideal_codes() -> list[int]:
    return rdb.ideal_codes()


def usable_points(analysis: dict, points: list) -> list:
    return [p for p in points if analysis[p]["control_complete"]]


def analyze(units: dict[tuple, BusUnit], points: list[tuple[str, float, float]],
            grid: list[GridPoint], r_sw_ohm: float) -> dict:
    """Per-corner rows, control, pinned inputs and completeness. A missing
    unit is reported as missing; it is never treated as a pass. The budgets
    are read off `rows_by_point` by `column_budget()` / `worst_corner_budget()`."""
    out: dict[tuple, dict] = {}
    for point in points:
        rows, missing = [], []
        control = units.get((point[0], point[1], point[2],
                             CONTROL_R_SW_OHM, CONTROL_R_SRC_OHM, CONTROL_C_BUS_F))
        rows.append(decode_row(control) if control else
                    _missing_row(CONTROL_R_SW_OHM, CONTROL_C_BUS_F, CONTROL_R_SRC_OHM))
        for c, r in grid:
            unit = units.get((point[0], point[1], point[2], r_sw_ohm, r, c))
            if unit is None:
                missing.append((c, r))
                rows.append(_missing_row(r_sw_ohm, c, r))
            else:
                rows.append(decode_row(unit))
        rows = apply_control(rows)
        ctl = rows[0]
        pinned = rdb.pinned_inputs(ctl["codes"]) if ctl["complete"] else []
        rows_by_point = {(row["c_bus_f"], row["r_src_ohm"]): row
                         for row in rows if not row["is_control"]}
        out[point] = {
            "corner_id": corners_mod.corner_id(*point),
            "rows": rows,
            "rows_by_point": rows_by_point,
            "control": ctl,
            "missing": missing,
            "control_complete": bool(ctl["complete"]),
            "control_codes": ctl["codes"],
            "pinned_inputs": pinned,
            # The earliest observed code movement on the bare series drive.
            "first_mover_series": first_movers(
                column_rows({"rows_by_point": rows_by_point}, CONTROL_C_BUS_F)),
            "control_ideal_match": (
                ctl["codes"] == ideal_codes() if ctl["complete"] else None),
            "complete": all(r["complete"] for r in rows),
        }
    return out


# --------------------------------------------------------------------------
# What the capacitance changes (issue #874: no rescue where nothing failed)
# --------------------------------------------------------------------------
def capacitance_effect(analysis: dict, points: list, c_values: list[float],
                       r_values: list[float], tier: float) -> dict:
    """Grade every (corner, r_src) pair by its BARE series drive (`c_bus = 0`
    row, i.e. `r_sw + r_src` in series), then ask what the `c_bus > 0` rows
    at the same `r_src` do.

    `failing`: pairs the bare drive fails. `rescued`: of those, the pairs
    some swept `c_bus > 0` passes, with the smallest such capacitance.
    `passing`: pairs the bare drive already passes. `broken`: of those, the
    pairs some swept `c_bus > 0` fails, with every capacitance that fails. A
    pair the bare drive already passes is never counted as rescued -- the
    rule `sim/vcm-drive-budget/` records (issue #874). Pairs whose bare row
    is unreadable are counted in `unreadable` and graded neither way.
    `comparable` counts individual bare/capacitive comparisons in which both
    rows are readable. `reversal` marks a pass/fail/pass or fail/pass/fail
    sequence at increasing measured capacitances for a readable bare pair.
    """
    failing, passing, rescued, broken, unreadable = [], [], [], [], []
    comparable = 0
    reversal = False
    positive_caps = sorted(c for c in c_values if c > 0)
    for p in usable_points(analysis, points):
        a = analysis[p]
        for r in r_values:
            bare = row_at(a, CONTROL_C_BUS_F, r)
            if bare is None or bare["max_abs_delta"] is None:
                unreadable.append((a["corner_id"], r))
                continue
            cap_passes = {
                c: _passes(row, tier) for c in positive_caps
                if (row := row_at(a, c, r)) is not None and row["max_abs_delta"] is not None
            }
            comparable += len(cap_passes)
            bare_passes = _passes(bare, tier)
            grades = [bare_passes, *cap_passes.values()]
            reversal = reversal or sum(before != after for before, after in zip(grades, grades[1:])) >= 2
            changed_caps = [c for c, passes in cap_passes.items() if passes != bare_passes]
            if bare_passes:
                passing.append((a["corner_id"], r))
                if changed_caps:
                    broken.append((a["corner_id"], r, changed_caps))
            else:
                failing.append((a["corner_id"], r))
                if changed_caps:
                    rescued.append((a["corner_id"], r, changed_caps[0]))
    return {"failing": failing, "rescued": rescued, "passing": passing,
            "broken": broken, "unreadable": unreadable, "comparable": comparable,
            "reversal": reversal}


# --------------------------------------------------------------------------
# Cross-check readers: the #841 record, read at write time
# --------------------------------------------------------------------------
#: `sim/reference-drive-budget/`'s committed records -- the series-resistance
#: sweep this campaign's `c_bus = 0` column re-measures.
REFERENCE_DRIVE_RECORDS = rdb.EXPERIMENT_DIR / "records"

_CURRENT_CELL = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*(\(\*\))?$")


def _latest_record(records_dir: Path) -> Path | None:
    """The record `<records_dir>/LATEST` points at, or None when either the
    pointer or the record it names is absent."""
    latest = records_dir / "LATEST"
    if not latest.is_file():
        return None
    record = records_dir / latest.read_text().strip()
    return record if record.is_file() else None


def _current_amps(cell: str) -> float | None:
    """A `+6.479` / `-6.490` uA cell in amps, or None for a cell the record
    marks `(*)` or leaves unreadable."""
    match = _CURRENT_CELL.match(cell.strip())
    if match is None or match.group(2):
        return None
    return float(match.group(1)) * 1e-6


def series_drive_reference(records_dir: Path = REFERENCE_DRIVE_RECORDS
                           ) -> tuple[str, dict[str, dict[float, dict | None]]] | None:
    """Read the series campaign's per-corner table or return None if absent.

    Each corner and impedance maps to its codes and source currents, or None
    when the row exists but cannot supply a valid capture. Retaining the key
    distinguishes an invalid comparison from an impedance absent from the grid.

    That campaign drives the SAME DUT with the SAME fragment through ONE
    series resistance per pad, so this campaign's `c_bus = 0` row at `r_src`
    is its `R_ref = r_sw + r_src` row. Only compare complete, phase-valid
    captures. A current cell marked `(*)` reads as None.
    """
    record = _latest_record(records_dir)
    if record is None:
        return None
    required = {"corner", "R_ref (Ohm)", "codes", "phase structure", "status",
                "avg i(VREFP) (uA)", "avg i(VREFN) (uA)"}
    col: dict[str, int] | None = None
    out: dict[str, dict[float, dict | None]] = {}
    for line in record.read_text().splitlines():
        if not line.startswith("|"):
            if col is not None and out:
                break           # the table ended
            col = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if col is None:
            if required.issubset(cells):
                col = {name: i for i, name in enumerate(cells)}
            continue
        if set(cells[0]) <= set("-: ") or len(cells) != len(col):
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?: \(control\))?",
                             cells[col["R_ref (Ohm)"]])
        if match is None:
            continue
        table = out.setdefault(cells[col["corner"]].strip("`"), {})
        r_ref = float(match.group(1))
        table[r_ref] = None
        if cells[col["phase structure"]] != "ok" or cells[col["status"]] not in ("`pass`", "`fail`"):
            continue
        try:
            codes = [int(x) for x in cells[col["codes"]].split(",")]
        except ValueError:
            continue
        if len(codes) != len(tb.measured_conversions()) or any(
                not 0 <= code <= fc.FULL_SCALE_CODE for code in codes):
            continue
        table[r_ref] = {
            "codes": codes,
            "i_vrefp_a": _current_amps(cells[col["avg i(VREFP) (uA)"]]),
            "i_vrefn_a": _current_amps(cells[col["avg i(VREFN) (uA)"]]),
        }
    return (record.stem, out) if out else None


def record_environment_line(record: Path, label: str) -> str | None:
    """The value of `- <label>: <value>` in a record's `## Environment`
    block, or None. Read off the compared record itself so an uncontrolled
    difference is stated from its source rather than transcribed here."""
    in_env = False
    for line in record.read_text().splitlines():
        if line.startswith("## "):
            in_env = line.strip() == "## Environment"
            continue
        if not in_env or not line.startswith("- "):
            continue
        this_label, _, value = line[2:].partition(":")
        if this_label.strip() == label:
            return value.strip()
    return None


# --------------------------------------------------------------------------
# Record rendering
# --------------------------------------------------------------------------
def _ohm(r: float) -> str:
    return f"{r:g}"


def _farad(c: float) -> str:
    if c == 0.0:
        return "0 F"
    for scale, suffix in ((1e-6, "uF"), (1e-9, "nF"), (1e-12, "pF")):
        if c >= scale:
            return f"{c / scale:g} {suffix}"
    return f"{c:.3g} F"


def _ns(seconds: float) -> str:
    return f"{seconds * 1e9:g}"


def _ua(a: float | None) -> str:
    return "n/a" if a is None else f"{a * 1e6:+.3f}"


def _delta_cells(row: dict, pinned: list[int]) -> str:
    """The #841 record's own `pin` cell convention: an input whose control
    code is at a rail renders `pin`, never `+0`; one that moves inward still
    prints its signed delta."""
    return rdb._delta_cells(row, pinned)


def _budget_cell(b: dict | None) -> str:
    if b is None:
        return "n/a"
    if b["r_src_ohm"] is None:
        return "unknown" if b["unknown_rungs"] else "none passes"
    cell = f"{_ohm(b['r_src_ohm'])} Ohm"
    if b["censored"]:
        cell += " (right-censored)"
    if not b["monotone"]:
        cell += " (non-monotone)"
    if b["unknown_rungs"]:
        cell += " (unknown rungs)"
    return cell


def _input_label(i: int) -> str:
    return f"`{tb.input_fraction(tb.measured_conversions()[i]):+.2f}*V_REF`"


def _code_disagreements(mine: list[int], theirs: list[int]) -> str:
    return ", ".join(
        f"{_input_label(i)}: {m} here, {t} there, {m - t:+d} LSB"
        for i, (m, t) in enumerate(zip(mine, theirs, strict=True)) if m != t)


def _sweep_bullet(grid: list[GridPoint], r_sw_ohm: float, c_values: list[float],
                  r_values: list[float], excluded: list[GridPoint], n_points: int) -> str:
    bullet = (
        f"`c_bus` = {', '.join(_farad(c) for c in c_values)} x `r_src` = "
        f"{', '.join(_ohm(r) for r in r_values)} Ohm, less the {len(excluded)} ladder "
        f"pair(s) whose replenishment time constant `r_src * c_bus` exceeds "
        f"{_ns(TAU_MAX_S)} ns, with `r_sw` fixed at {_ohm(r_sw_ohm)} Ohm on each pad "
        f"(the same network on both pads), at each of {n_points} ratified PVT corners, "
        f"plus one control row per corner (`r_sw = r_src = 0`, `c_bus = 0`): "
        f"{n_points * (1 + len(grid))} simulation units in one `klt sim` request."
    )
    if excluded:
        by_c: dict[float, list[float]] = {}
        for c, r in excluded:
            by_c.setdefault(c, []).append(r)
        bullet += (" Not swept: " + "; ".join(
            f"`r_src` = {', '.join(_ohm(r) for r in by_c[c])} Ohm at `c_bus` = {_farad(c)}"
            for c in sorted(by_c)) + ".")
    return bullet


def budget_tables(analysis: dict, points: list, c_values: list[float],
                  r_sw_ohm: float) -> list[str]:
    """One table per tier: per corner, the largest passing `r_src` at every
    swept `c_bus`."""
    lines: list[str] = []
    for tier in TIER_LSB:
        lines += [
            f"### {tier:g} LSB tier",
            "",
            f"Largest `r_src` per swept `c_bus` whose captured codes move from that "
            f"corner's own control by at most {tier:g} LSB. Every swept row carries "
            f"`r_sw = {_ohm(r_sw_ohm)} Ohm`. `right-censored`: the budget equals the "
            "column's top rung. `Non-monotone` marks a measured failure below a pass. "
            "`None passes` means every swept rung failed. `Unknown` means no pass was "
            "verified and some captures were missing or invalid. A verified passing "
            "rung can also have `unknown rungs` elsewhere in the column. `n/a` means "
            "the corner's control was unusable or the column was outside the grid.",
            "",
            "| corner | control usable | "
            + " | ".join(f"`c_bus = {_farad(c)}`" for c in c_values) + " |",
            "|---|---|" + "---|" * len(c_values),
        ]
        for p in points:
            a = analysis[p]
            lines.append(
                f"| `{a['corner_id']}` | {'yes' if a['control_complete'] else 'NO'} | "
                + " | ".join(_budget_cell(column_budget(a, c, tier)) for c in c_values)
                + " |")
        lines.append("")
    return lines


def worst_corner_table(analysis: dict, points: list, c_values: list[float]) -> list[str]:
    """The joint budget and limiting corners per capacitance and tier."""
    n_usable = len(usable_points(analysis, points))
    lines = [
        "**The largest bus-side source impedance that passes at EVERY corner with a "
        "usable control** comes from the intersection of passing rungs at each "
        "swept `c_bus`.",
        "",
        "| `c_bus` | "
        + " | ".join(f"{t:g} LSB tier" for t in TIER_LSB)
        + " | " + " | ".join(f"set by ({t:g} LSB tier)" for t in TIER_LSB) + " |",
        "|---|" + "---|" * (2 * len(TIER_LSB)),
    ]
    for c in c_values:
        budgets = [worst_corner_budget(analysis, points, c, t) for t in TIER_LSB]
        limits = []
        for budget in budgets:
            if budget is None:
                limits.append("n/a")
            elif budget["censored"]:
                limits.append("sweep limit")
            elif not budget["set_by"]:
                limits.append("unknown")
            elif len(budget["set_by"]) == n_usable:
                limits.append("every usable corner")
            else:
                limits.append(", ".join(f"`{cid}`" for cid in budget["set_by"]))
        cells = [f"`{_farad(c)}`", *(_budget_cell(b) for b in budgets), *limits]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        f"The intersection covers {n_usable} of {len(points)} corners with a usable "
        "control. `set by` lists the corners with a measured failure at the next "
        "swept rung above the joint budget (at the first rung if no joint pass was "
        "verified). A joint rung is unknown when it has neither a joint pass nor "
        "a measured failure. `None passes` means every rung has a measured failure. "
        "`right-censored` marks a joint pass at the column's grid limit. "
        "`non-monotone` marks a measured failure below a joint pass.",
        "",
    ]
    return lines


def _current_is_readable(row: dict) -> bool:
    """False for a row whose SOURCE-side series element is ngspice's 1e-12 Ohm
    floor: every `r_src = 0` row, the control included. `avg i(vvrefp)` is
    taken across that near-short and is numerically ill-conditioned there --
    the same effect `sim/reference-drive-budget/` records of its control
    row -- whatever `r_sw` and `c_bus` are."""
    return row["r_src_ohm"] != CONTROL_R_SRC_OHM


def row_table(analysis: dict, points: list) -> list[str]:
    """Every simulated row: codes, deltas against the control, phase
    structure and source currents."""
    lines = [
        "## Captured codes and movement from the control, per corner and swept point",
        "",
        f"Ideal codes for the {len(tb.measured_conversions())} inputs ("
        + ", ".join(f"{tb.input_fraction(c):+.2f}*V_REF" for c in tb.measured_conversions())
        + f"): {ideal_codes()}. `delta` is captured minus the SAME corner's control row "
        "(`r_sw = r_src = 0`, `c_bus = 0`). `tau` is `r_src * c_bus`.",
        "",
        "Grading requires valid phase timing and readable codes in both rows. The "
        "table shows decoded codes and phase verdicts even for ungraded captures.",
        "",
        "A delta cell reads `pin` if the capture and its control share the same "
        f"rail code (`0` or full scale `{fc.FULL_SCALE_CODE}`). The rail obscures "
        "outward movement. An inward departure appears as a signed delta and "
        "contributes to `max abs delta` and the movement summary.",
        "",
        "| corner | row | `c_bus` | `r_src` (Ohm) | `r_sw` (Ohm) | `tau` (ns) | codes | "
        "delta vs control | max abs delta (LSB) | phase structure | avg i(VREFP) (uA) | "
        "avg i(VREFN) (uA) | status |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for p in points:
        a = analysis[p]
        for row in a["rows"]:
            codes = ", ".join("n/a" if c is None else str(c) for c in row["codes"])
            md = "n/a" if row["max_abs_delta"] is None else str(row["max_abs_delta"])
            phase = "ok" if row["all_phase_ok"] else ("FAIL" if row["phase_ok"] else "n/a")
            # On every r_src = 0 row the SOURCE-side series element is
            # ngspice's 1e-12 Ohm floor, so the source branch current through
            # it is ill-conditioned BY CONSTRUCTION. The value is still
            # printed (it is in report.json either way) but is marked so it
            # cannot be read as a measurement.
            mark = "" if _current_is_readable(row) else " (*)"
            lines.append(
                f"| `{a['corner_id']}` | {'control' if row['is_control'] else 'swept'} | "
                f"{_farad(row['c_bus_f'])} | {_ohm(row['r_src_ohm'])} | "
                f"{_ohm(row['r_sw_ohm'])} | {_ns(row['tau_s'])} | {codes} | "
                f"{_delta_cells(row, a['pinned_inputs'])} | {md} | {phase} | "
                f"{_ua(row['i_vrefp_a'])}{mark} | {_ua(row['i_vrefn_a'])}{mark} | "
                f"`{row['status']}`"
                + (f" {sorted(set(row['errors']))}" if row["errors"] else "")
                + " |"
            )
    lines.append("")
    return lines


def capacitance_effect_lines(analysis: dict, points: list, c_values: list[float],
                             r_values: list[float], worker_pdk: str | None) -> list[str]:
    """What the capacitance changes, computed from the rows rather than
    asserted (issue #874: no rescue where nothing was failing)."""
    lines = [
        "## Does bus capacitance change what the source impedance tolerates?",
        "",
        "Each (corner, `r_src`) pair is graded by its BARE series drive -- its "
        "`c_bus = 0` row, `r_sw + r_src` in series -- and then by the swept `c_bus > 0` "
        "rows at the same `r_src`. A pair the bare drive already passes is never counted "
        "as rescued (`sim/vcm-drive-budget/`'s rule, issue #874); a pair whose bare row "
        "is unreadable is graded neither way. Each counted comparison uses a readable "
        "bare row and a readable positive-capacitance row. Both rows come from the same "
        "`klt sim` request. The Run section lists the batch jobs and their reported PDKs."
        + (f" The workers reported `{worker_pdk}`." if worker_pdk else ""),
        "",
        "| tier | bare drive fails | of those, some `c_bus > 0` passes | bare drive "
        "passes | of those, some `c_bus > 0` fails | bare row unreadable | "
        "readable bare/capacitive comparisons |",
        "|---|---|---|---|---|---|---|",
    ]
    effects = {tier: capacitance_effect(analysis, points, c_values, r_values, tier)
               for tier in TIER_LSB}
    for tier in TIER_LSB:
        e = effects[tier]
        lines.append(
            f"| {tier:g} LSB | {len(e['failing'])} | {len(e['rescued'])} | "
            f"{len(e['passing'])} | {len(e['broken'])} | {len(e['unreadable'])} | "
            f"{e['comparable']} |")
    lines.append("")
    for tier in TIER_LSB:
        e = effects[tier]
        if e["rescued"]:
            lines += [
                f"**{tier:g} LSB tier, rescued.** "
                + "; ".join(f"`{cid}` at `{_ohm(r)}` Ohm by `{_farad(c)}` (the smallest "
                            "swept capacitance that passes there)"
                            for cid, r, c in e["rescued"]) + ".",
                "",
            ]
        if e["broken"]:
            lines += [
                f"**{tier:g} LSB tier, broken.** "
                + "; ".join(f"`{cid}` at `{_ohm(r)}` Ohm by "
                            + ", ".join(f"`{_farad(c)}`" for c in cs)
                            for cid, r, cs in e["broken"])
                + ".",
                "",
            ]
        if e["reversal"]:
            lines += [f"**{tier:g} LSB tier.** A readable pair changes grade twice as "
                      "capacitance increases, so the effect is not monotone in `c_bus`.", ""]
    return lines


def series_drive_crosscheck_lines(analysis: dict, points: list, grid: list[GridPoint],
                                  r_sw_ohm: float, env: dict) -> list[str]:
    """This run's `c_bus = 0` column against the #841 campaign's own record:
    codes and source current at `R_ref = r_sw + r_src`, at every shared
    corner."""
    ref = series_drive_reference()
    if ref is None:
        return [
            "## Cross-checks against `sim/reference-drive-budget/`",
            "",
            "**Cross-check not run.** `sim/reference-drive-budget/records/LATEST` could "
            "not be read, so this record states no comparison with the "
            "series-resistance campaign.",
            "",
        ]
    rec_id, theirs = ref
    lines = [
        f"## Cross-checks against `sim/reference-drive-budget/records/{rec_id}.md`",
        "",
        "That campaign drives the same DUT with the same fragment through ONE series "
        "resistance per pad. Every row of this run's `c_bus = 0` column is that circuit "
        "at `R_ref = r_sw + r_src`, so the two should agree exactly wherever they share "
        "a corner and an `R_ref` -- which is what shows the bus network is wired as "
        "described. This run's `c_bus > 0` rows have no counterpart there.",
        "",
        "| this run, `c_bus = 0` row: `r_src` (Ohm) | equivalent `R_ref` (Ohm) | corners "
        "shared | agree on every input | disagreeing corners | worst abs difference in "
        "`avg i(VREFP)` (uA) |",
        "|---|---|---|---|---|---|",
    ]
    series_r = sorted({r for c, r in grid if c == CONTROL_C_BUS_F})
    total_matched = total_shared = total_same = 0
    current_diffs: list[float] = []
    disagreements: list[tuple[str, list[int], list[int]]] = []
    for r in series_r:
        r_ref = r_sw_ohm + r
        shared = same = 0
        diffs, here_diffs = [], []
        for p in points:
            a = analysis[p]
            cid = a["corner_id"]
            mine = row_at(a, CONTROL_C_BUS_F, r)
            if r_ref not in theirs.get(cid, {}):
                continue
            total_matched += 1
            their_row = theirs[cid][r_ref]
            if mine is None or not mine["complete"] or their_row is None:
                continue
            shared += 1
            if mine["codes"] == their_row["codes"]:
                same += 1
            else:
                diffs.append(f"`{cid}` (" + _code_disagreements(mine["codes"],
                                                               their_row["codes"]) + ")")
                disagreements.append((cid, mine["codes"], their_row["codes"]))
            # A row whose source-side element is the 1e-12 Ohm floor carries
            # no readable current; it is compared on its CODES only.
            if (their_row["i_vrefp_a"] is not None and mine["i_vrefp_a"] is not None
                    and _current_is_readable(mine)):
                here_diffs.append(abs(abs(mine["i_vrefp_a"]) - abs(their_row["i_vrefp_a"])))
        total_shared += shared
        total_same += same
        current_diffs += here_diffs
        lines.append(
            f"| `{_ohm(r)}` | `{_ohm(r_ref)}` | {shared} | {same} | "
            + ("none" if not diffs else "; ".join(diffs)) + " | "
            + (f"{max(here_diffs) * 1e6:.3f}" if here_diffs else "n/a") + " |")
    lines.append("")
    if total_matched == 0:
        lines += [
            "No `c_bus = 0` row of this run has a counterpart at the same corner "
            "and `R_ref = r_sw + r_src` in that record, so no comparison is stated.",
            "",
        ]
    elif total_shared == 0:
        lines += [
            f"No valid comparison: {total_matched} matching (corner, impedance) "
            "rows exist but each pair lacks at least one valid capture.",
            "",
        ]
    else:
        n_diff = total_shared - total_same
        worst_current = f"{max(current_diffs) * 1e6:.3f} uA" if current_diffs else "n/a"
        lines += [
            f"Over the {total_shared} shared (corner, `r_src`) rows, **{total_same} agree "
            f"on every input** and **{n_diff} do{'es' if n_diff == 1 else ''} not**"
            + ("." if n_diff == 0 else " -- each disagreement is listed per corner and "
               "input above.") + " Worst absolute difference in `avg i(VREFP)` over the "
            "shared rows with a readable current on both sides (every `r_src = 0` row "
            "of this run has none; see below): "
            f"**{worst_current}**. That current is the "
            "SOURCE current, so it is compared in magnitude.",
            "",
        ]
        if disagreements:
            worst = max(abs(m - t) for _cid, mine_c, their_c in disagreements
                        for m, t in zip(mine_c, their_c, strict=True))
            # How many (corner, c_bus) columns' 0 LSB budget is decided by a
            # movement no larger than that disagreement -- counted, not asserted.
            columns = [(p, c) for p in usable_points(analysis, points)
                       for c in sorted({c for c, _r in grid})
                       if column_budget(analysis[p], c, 0.0) is not None]
            knife_edge = sum(1 for p, c in columns
                             if _column_decided_by(analysis[p], c, 0.0, worst))
            lines += [
                "**What a disagreement bounds.** "
                f"A {worst} LSB disagreement between two runs of the same circuit "
                + "is the SAME size as the movements the 0 LSB tier in this record "
                f"turns on -- at {knife_edge} of {len(columns)} (corner, `c_bus`) columns "
                f"the 0 LSB budget is ended by a movement of no more than {worst} LSB at "
                "the next rung. So the 0 LSB tier's boundary at such a column is "
                "uncertain by that much, and the multi-LSB movements at the top of the "
                "ladder are well clear of it.",
                "",
            ]
    if 0 < total_shared < total_matched:
        lines += [
            f"Skipped {total_matched - total_shared} matching (corner, impedance) "
            "rows because at least one capture was invalid.",
            "",
        ]
    lines += _series_drive_uncontrolled_lines(env)
    return lines


def _series_drive_uncontrolled_lines(env: dict) -> list[str]:
    """The uncontrolled differences between THIS run and the #841 record the
    cross-check above is made against, read off that record itself."""
    record = _latest_record(REFERENCE_DRIVE_RECORDS)
    if record is None:
        return []
    them_pdk = record_environment_line(record, "PDK")
    them_ng = record_environment_line(record, "ngspice")
    them_dut = record_environment_line(record, "design/sar_adc_top.spice sha256")
    if them_pdk is None or not env["known"]:
        return [
            "**Uncontrolled difference not statable.** Either the compared record's "
            "Environment block could not be read or this run's executing worker did not "
            "report a single PDK and simulator pair, so this record does not say what "
            "the two runs differ in beyond the drive topology under test.",
            "",
        ]
    same_pdk = klt_sim.pdk_commit_token(env["pdk"]) == klt_sim.pdk_commit_token(them_pdk)
    same_ng = env["ngspice"].strip() == (them_ng or "").strip("`").strip()
    same_dut = them_dut is not None and them_dut.strip("`") == evidence.sha256_file(DUT_NETLIST)
    return [
        ("**That comparison is NOT controlled for PDK commit.**" if not same_pdk
         else "Both runs report the same PDK commit.")
        + f" This run executed on `{env['pdk']}`; the reference-drive-budget record was "
        f"produced on `{them_pdk.strip('`')}`"
        + (f" with `{them_ng.strip('`')}`" if them_ng else "")
        + (" and the same simulator" if same_ng else
           ", and this run's simulator differs" if them_ng else "")
        + (", and against the same `design/sar_adc_top.spice` (sha256 "
           f"`{them_dut.strip('`')}`)" if same_dut else
           ", and against a DIFFERENT `design/sar_adc_top.spice` than this run"
           if them_dut else "")
        + ". The two runs also differ in the batch workers that executed them and in "
        "the client that submitted; and on this run's `r_src = 0` rows a 1e-12 Ohm "
        "source-side element stands in for `r_src = 0` that has no counterpart in that "
        "record's deck. A code disagreement between the two is therefore not "
        "attributed to any one of these by this record.",
        "",
    ]


def _column_decided_by(corner: dict, c_bus_f: float, tier: float, lsb: int) -> bool:
    """True when `tier`'s budget in this (corner, `c_bus`) column is ended by
    a movement of no more than `lsb` LSB -- i.e. the first rung above the
    budget fails the tier by that little. A censored budget is never decided
    by anything and returns False."""
    budget = column_budget(corner, c_bus_f, tier)
    if budget is None or budget["censored"] or budget["r_src_ohm"] is None:
        return False
    nxt = next((r for r in column_rows(corner, c_bus_f)
                if r["r_src_ohm"] > budget["r_src_ohm"] and not _passes(r, tier)), None)
    return nxt is not None and nxt["max_abs_delta"] is not None \
        and nxt["max_abs_delta"] <= lsb


def ideal_drive_reference(records_dir: Path = rdb.FULL_CONVERSION_RECORDS
                          ) -> tuple[str, dict[str, list[int] | None]] | None:
    """Read the full-conversion codes and validate each corner's phase count.

    Its overall verdict also grades code accuracy, so a FAIL can still have
    valid capture timing. Keep invalid corners as None, distinct from an
    absent corner, so the comparison can report which captures were skipped.
    """
    ref = rdb.full_conversion_captured_codes(records_dir)
    if ref is None:
        return None
    rec_id, codes = ref
    record = records_dir / f"{rec_id}.md"
    required = {"corner-id", "12-period phase structure"}
    col: dict[str, int] | None = None
    out: dict[str, list[int] | None] = dict.fromkeys(codes)
    n_inputs = len(tb.measured_conversions())
    for line in record.read_text().splitlines():
        if not line.startswith("|"):
            if col is not None:
                break
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if col is None:
            if required.issubset(cells):
                col = {name: i for i, name in enumerate(cells)}
            continue
        if len(cells) != len(col) or set(cells[0]) <= set("-: "):
            continue
        cid = cells[col["corner-id"]].strip("`")
        captured = codes.get(cid)
        out[cid] = None
        if (cells[col["12-period phase structure"]] == f"{n_inputs}/{n_inputs}"
                and captured is not None and len(captured) == n_inputs
                and all(0 <= code <= fc.FULL_SCALE_CODE for code in captured)):
            out[cid] = captured
    return rec_id, out


def control_vs_ideal_drive_lines(analysis: dict, points: list,
                                 c_values: list[float], *,
                                 records_dir: Path = rdb.FULL_CONVERSION_RECORDS) -> list[str]:
    """Compare THIS run's control codes against the committed full-conversion
    record's captured codes at EVERY shared corner.

    Both are nominally-identical ideal-drive runs of the same DUT, so the
    corners where they disagree bound how much weight a small movement in
    this record can carry: a budget here can turn on a single `+1`, so a
    1 LSB disagreement between two runs that should agree exactly is the same
    size as the signal (issue #841 review)."""
    ref = ideal_drive_reference(records_dir)
    if ref is None:
        return ["**Cross-check of the control codes not run.** The committed "
                "full-conversion record's captured-code table could not be read, so this "
                "record compares its control rows with nothing.", ""]
    rec_id, theirs = ref
    shared, same, diff = 0, 0, []
    invalid_reference = []
    invalid_control = []
    for p in points:
        a = analysis[p]
        cid = a["corner_id"]
        if cid not in theirs:
            continue
        reference_codes = theirs[cid]
        if reference_codes is None:
            invalid_reference.append(cid)
            continue
        mine = a["control_codes"] if a["control_complete"] else None
        if mine is None or len(reference_codes) != len(mine):
            invalid_control.append(cid)
            continue
        shared += 1
        if mine == reference_codes:
            same += 1
        else:
            diff.append((cid, _code_disagreements(mine, reference_codes),
                         max(abs(m - t) for m, t in zip(mine, reference_codes, strict=True))))
    skipped = []
    if invalid_reference:
        skipped.append("Skipped invalid ideal-drive reference captures (unreadable codes or "
                       "incomplete phase timing) at "
                       + ", ".join(f"`{cid}`" for cid in invalid_reference) + ".")
    if invalid_control:
        skipped.append("Skipped invalid shared-bus control captures at "
                       + ", ".join(f"`{cid}`" for cid in invalid_control) + ".")
    if not shared:
        return ["**Cross-check of the control codes not run.** No valid comparison with "
                f"`sim/full-conversion-transient/records/{rec_id}.md`'s captured-code "
                "table.", *skipped]
    scope = f"{shared} shared corners" + (" with valid captures" if skipped else "")
    lines = [
        f"**The control codes against the ideal-drive record, at every shared corner.** "
        f"`sim/full-conversion-transient/records/{rec_id}.md` drives the same DUT with "
        f"the same fragment from IDEAL reference sources, so its captured codes and this "
        f"run's control rows should agree exactly. Over the {scope}, "
        f"**{same} agree on every input** and **{len(diff)} "
        f"do{'es' if len(diff) == 1 else ''} not**"
        + ("." if not diff else ": "
           + "; ".join(f"`{cid}` ({cells})" for cid, cells, _w in diff) + "."),
    ]
    if skipped:
        lines += ["", *skipped]
    if diff:
        worst = max(w for _cid, _cells, w in diff)
        # How many (corner, c_bus) columns' 0 LSB budget is decided by a
        # movement no larger than that disagreement -- counted, not asserted.
        columns = [(p, c) for p in usable_points(analysis, points) for c in c_values
                   if column_budget(analysis[p], c, 0.0) is not None]
        knife_edge = sum(1 for p, c in columns
                         if _column_decided_by(analysis[p], c, 0.0, worst))
        lines += [
            "",
            f"**What that bounds.** A {worst} LSB disagreement between two runs that "
            "should agree exactly is the SAME size as the movements the tiers in this "
            f"record turn on -- at {knife_edge} of {len(columns)} (corner, `c_bus`) "
            f"columns the 0 LSB budget is ended by a movement of no more than {worst} LSB "
            "at the next rung. So a 1 LSB movement here is not resolved beyond the "
            "run-to-run agreement of the two campaigns themselves, and the 0 LSB tier's "
            "boundary at such a column is uncertain by that much. The multi-LSB movements "
            "at the top of the ladder are well clear of it. This comparison separates "
            "NEITHER the effect of a possible PDK-commit difference nor the effect of the "
            "1e-12 Ohm series elements that stand in for `r_sw = r_src = 0` here but are "
            "absent from that record's deck.",
        ]
    return lines


def control_crosscheck_section(analysis: dict, points: list, c_values: list[float],
                               env: dict) -> list[str]:
    lines = [
        "## The control rows against the ideal-drive record",
        "",
        *control_vs_ideal_drive_lines(analysis, points, c_values),
        "",
        "**`(*)` -- the current cells of every `r_src = 0` row are NOT a measurement.** "
        "On those rows -- the control and the switch-alone row of every column -- the "
        "source-side series element is ngspice's own 1e-12 Ohm resistor floor, so "
        "`avg i(vvrefp)` across that near-short is numerically ill-conditioned, as "
        "`sim/reference-drive-budget/` records of its control row. The values are "
        "printed because they are in the raw report either way; they are marked so they "
        "cannot be read as measurements. **No budget in this record depends on them**: "
        "every budget is computed from the captured CODES.",
        "",
    ]
    fc_env = rdb.full_conversion_environment()
    if fc_env.get("pdk") and env["known"]:
        same_pdk = klt_sim.pdk_commit_token(env["pdk"]) == klt_sim.pdk_commit_token(fc_env["pdk"])
        same_dut = fc_env.get("dut_sha256") == evidence.sha256_file(DUT_NETLIST)
        lines += [
            ("**That comparison is NOT controlled for PDK commit.**" if not same_pdk
             else "Both runs report the same PDK commit.")
            + f" This run executed on `{env['pdk']}`; the full-conversion record was "
            f"produced on `{fc_env['pdk']}`"
            + (f" with `{fc_env['ngspice']}`" if fc_env.get("ngspice") else "")
            + (", and against the same `design/sar_adc_top.spice`" if same_dut
               else ", and against a DIFFERENT `design/sar_adc_top.spice` than this run")
            + ". The two runs also differ in execution route.",
            "",
        ]
    return lines


def _every_corner_summary(analysis: dict, points: list, c_values: list[float]) -> list[str]:
    """Summarize joint budgets and recurring next-rung limits per tier."""
    out: list[str] = []
    usable = usable_points(analysis, points)
    scope = "every corner" if len(usable) == len(points) else "every usable corner"
    for tier in TIER_LSB:
        budgets = {c: w for c in c_values
                   if (w := worst_corner_budget(analysis, points, c, tier)) is not None}
        if not budgets:
            continue
        prefix = f"- {tier:g} LSB tier, at {scope}: "
        empty = [c for c, w in budgets.items()
                 if w["r_src_ohm"] is None and not w["unknown_rungs"]]
        no_verified_pass = [c for c, w in budgets.items()
                            if w["r_src_ohm"] is None and w["unknown_rungs"]]
        passing = {c: w for c, w in budgets.items() if w["r_src_ohm"] is not None}
        if empty:
            out.append(prefix + "no swept `r_src` passes jointly at "
                       + ", ".join(f"`{_farad(c)}`" for c in empty) + ".")
        if no_verified_pass:
            out.append(prefix + "no joint pass was verified at "
                       + ", ".join(f"`{_farad(c)}`" for c in no_verified_pass)
                       + " and one or more rungs are unknown.")
        # A lack of a joint pass is not a measured failure. Identify common
        # rungs where either column's joint outcome is unknown.
        bare_budget = budgets.get(CONTROL_C_BUS_F)
        missing_comparisons = {}
        if bare_budget is not None:
            for c, w in budgets.items():
                if c == CONTROL_C_BUS_F:
                    continue
                common_top = min(bare_budget["top_ohm"], w["top_ohm"])
                unknown = sorted(r for r in bare_budget["unknown_rungs"] | w["unknown_rungs"]
                                 if r <= common_top)
                if unknown:
                    missing_comparisons[c] = unknown
        if missing_comparisons:
            out.append(prefix + "joint comparison unavailable at "
                       + "; ".join(
                           f"`{_farad(c)}`, `r_src` = "
                           + ", ".join(f"`{_ohm(r)}`" for r in rs) + " Ohm"
                           for c, rs in missing_comparisons.items())
                       + " because at least one column lacks sufficient valid captures.")
        if not passing:
            continue
        with_c = {c: w for c, w in passing.items() if c != CONTROL_C_BUS_F}
        bare = passing.get(CONTROL_C_BUS_F)
        text = prefix + "the largest passing `r_src` is "
        if bare is not None:
            text += f"`{_ohm(bare['r_src_ohm'])}` Ohm with no bus capacitance"
            if with_c:
                text += " and " + ", ".join(f"`{_ohm(w['r_src_ohm'])}` Ohm at `{_farad(c)}`"
                                           for c, w in with_c.items())
            text += ". "
        else:
            text += ", ".join(f"`{_ohm(w['r_src_ohm'])}` Ohm at `{_farad(c)}`"
                              for c, w in with_c.items()) + ". "
        if with_c and bare is not None:
            bare_v = bare["r_src_ohm"]
            raised = [c for c, w in with_c.items()
                      if w["r_src_ohm"] > bare_v and w["r_src_ohm"] in bare["failed_rungs"]]
            lowered = [c for c, w in with_c.items()
                       if w["r_src_ohm"] < bare_v and bare_v in w["failed_rungs"]]
            short = [c for c, w in with_c.items() if w["top_ohm"] < bare_v]
            capped_equal = [c for c, w in with_c.items()
                            if w["r_src_ohm"] == bare_v and w["censored"]]
            if raised:
                text += ("It is raised, to " + ", ".join(
                    f"`{_ohm(with_c[c]['r_src_ohm'])}` Ohm at `{_farad(c)}`"
                    for c in raised) + ". ")
            elif not missing_comparisons:
                text += "No swept bus capacitance raises it. "
                if bare_v == 0.0:
                    text += ("On this grid no swept bus capacitance lets a source "
                             f"impedance above zero hold the tier at {scope} behind the "
                             "switch. ")
            if lowered:
                text += ("It is LOWERED, to " + ", ".join(
                    f"`{_ohm(with_c[c]['r_src_ohm'])}` Ohm at `{_farad(c)}`"
                    for c in lowered)
                    + " where the bare drive passes more. ")
            for c in short:
                text += (f"At `{_farad(c)}` only `r_src` up to "
                         f"`{_ohm(with_c[c]['top_ohm'])}` Ohm is swept (the "
                         "time-constant bound), so that column states nothing above "
                         "it. ")
            for c in capped_equal:
                if with_c[c]["top_ohm"] < bare["top_ohm"]:
                    text += (f"At `{_farad(c)}` only `r_src` up to "
                             f"`{_ohm(with_c[c]['r_src_ohm'])}` Ohm is swept (the "
                             "time-constant bound), so that column could tolerate more "
                             "than the bare drive without this run showing it. ")
                else:
                    text += (f"At `{_farad(c)}` both columns pass the selected ladder's "
                             f"top rung, `{_ohm(bare_v)}` Ohm; neither column establishes "
                             "a limit beyond that rung. ")
        gap_columns = [c for c, w in passing.items() if not w["monotone"]]
        if gap_columns:
            text += ("Measured failures occur below a joint pass at "
                     + ", ".join(f"`{_farad(c)}`" for c in gap_columns) + ". ")
        incomplete = [c for c, w in passing.items() if w["unknown_rungs"]]
        if incomplete:
            text += ("Some swept rungs have unknown joint outcomes at "
                     + ", ".join(f"`{_farad(c)}`" for c in incomplete) + ". ")
        limits = [w["set_by"] for w in passing.values() if not w["censored"]]
        if limits and all(limits):
            binding = [cid for cid in limits[0] if all(cid in cs for cs in limits)]
            if binding:
                text += ("Corners limiting the next rung in each uncensored column "
                         "with a joint pass include "
                         + ", ".join(f"`{cid}`" for cid in binding) + ".")
        out.append(text.rstrip())
    return out


def interpretation_lines(analysis: dict, points: list, c_values: list[float],
                         r_values: list[float], r_sw_ohm: float) -> list[str]:
    """The statement the ruling asks for, made only as far as the swept grid
    supports it."""
    lines = [
        "## Is the shared-analog-bus reference drive inside the tolerance?",
        "",
        f"- The switch is fixed at `{_ohm(r_sw_ohm)}` Ohm on each pad for every swept row. "
        f"The published ceiling is `{_ohm(MAX_R_SW_OHM)}` Ohm (\"less than 5 ohms\"). "
        "The control uses `r_sw = r_src = 0` and `c_bus = 0`.",
        "- No value for the bus capacitance, the decoupling or the other projects' "
        "loading is published. `c_bus` and `r_src` are swept because of that, and no "
        "swept value is a claim about the bus.",
        f"- The grid selects pairs with `r_src * c_bus` <= `{_ns(TAU_MAX_S)}` ns. "
        f"At that limit {STARTUP_TIME_CONSTANTS} nominal source-RC time constants fit "
        f"in the `{_ns(STARTUP_WINDOW_S)}` ns discarded start-up conversion. The codes "
        "describe one capture at each input level in the transient stimulus.",
        "",
        *worst_corner_table(analysis, points, c_values),
        *_every_corner_summary(analysis, points, c_values),
        "",
    ]
    usable = usable_points(analysis, points)
    if not usable:
        return lines + [
            "**Not readable.** No corner produced a usable control row, so this record "
            "states nothing about the shared-analog-bus reference drive.",
            "",
        ]
    effects = {tier: capacitance_effect(analysis, points, c_values, r_values, tier)
               for tier in TIER_LSB}
    lines.append("**What bus capacitance changes.** Each (corner, `r_src`) pair is graded "
                 "by its bare series drive (`c_bus = 0`) and then by the swept "
                 "`c_bus > 0` rows at the same `r_src` (the table is in the section "
                 "above).")
    lines.append("")
    verdicts = []
    for tier in TIER_LSB:
        e = effects[tier]
        n_bare = len(e["failing"]) + len(e["passing"])
        if e["comparable"] == 0:
            verdicts.append(
                f"- {tier:g} LSB tier: the effect of bus capacitance is undetermined "
                "because there are no readable bare/capacitive comparisons.")
            continue
        if not e["failing"]:
            text = (f"- {tier:g} LSB tier: the bare series drive passes at all {n_bare} "
                    "readable (corner, `r_src`) pairs, so there is nothing for bus "
                    "capacitance to extend among those pairs (issue #874). "
                    f"Of those pairs, {len(e['broken'])} fail at some readable "
                    "`c_bus > 0` row.")
            bare_budget = worst_corner_budget(analysis, points, CONTROL_C_BUS_F, tier)
            if bare_budget is not None and bare_budget["censored"]:
                text += (" The joint bare-drive budget is right-censored at "
                         f"`{_ohm(bare_budget['r_src_ohm'])}` Ohm of `r_src`.")
            verdicts.append(text)
            continue
        text = (f"- {tier:g} LSB tier: of the {len(e['failing'])} readable (corner, "
                f"`r_src`) pairs the bare series drive FAILS, **{len(e['rescued'])}** "
                "PASS at some swept `c_bus > 0`")
        if e["rescued"]:
            smallest = min(c for _cid, _r, c in e["rescued"])
            text += f" (the smallest rescuing capacitance being `{_farad(smallest)}`)"
        text += (f"; of the {len(e['passing'])} pairs it passes, "
                 f"**{len(e['broken'])}** FAIL at some swept `c_bus > 0`.")
        verdicts.append(text)
    lines += verdicts
    lines.append("")

    any_rescued = any(e["rescued"] for e in effects.values())
    any_broken = any(e["broken"] for e in effects.values())
    if not any(e["comparable"] for e in effects.values()):
        return lines
    if any_rescued and not any_broken:
        verdict = ("bus capacitance EXTENDS the source-impedance tolerance beyond the bare "
                   "series drive, and breaks no pair that drive passes")
    elif any_rescued:
        verdict = ("bus capacitance EXTENDS the source-impedance tolerance beyond the bare "
                   "series drive at some pairs and BREAKS others it passes")
    elif any_broken:
        verdict = ("bus capacitance DOES NOT EXTEND the source-impedance tolerance beyond "
                   "the bare series drive in the readable comparisons, and BREAKS some pair "
                   "that drive passes")
    else:
        verdict = ("bus capacitance NEITHER EXTENDS NOR BREAKS the source-impedance "
                   "tolerance in the readable comparisons")
    reversal = (" At least one measured pair changes grade twice as capacitance increases, "
                "so the effect is not monotone in `c_bus`."
                if any(e["reversal"] for e in effects.values()) else "")
    lines += [
        f"- For this input sequence and conversion rate, {verdict}. The comparison "
        "uses readable bare and capacitive captures." + reversal,
        "",
        "**This says nothing about a shared analog bus.** The testbench models two RC "
        "networks and a switch resistance. It does not model the other loading such a "
        "bus would carry (the other projects sharing it, their switching activity, or "
        "any high-frequency behaviour), nor inductance, nor an on-chip reference buffer, "
        "nor a `VREFN` that is a ground return rather than a bus line. A bus whose "
        "capacitance and source impedance fall inside the passing cells above is not "
        "thereby shown to be usable here; only the RC terms of it are addressed.",
        "",
    ]
    return lines


def pinned_input_limit_lines(analysis: dict, points: list) -> list[str]:
    """The limitation the `pin` cells carry, computed from the rows rather
    than asserted."""
    usable = usable_points(analysis, points)
    counts: dict[int, int] = {}
    for p in usable:
        for i in analysis[p]["pinned_inputs"]:
            counts[i] = counts.get(i, 0) + 1
    if not usable or not counts:
        return []
    movers: dict[int, int] = {}
    for p in usable:
        fm = analysis[p]["first_mover_series"]
        for i in (fm or {}).get("inputs", []):
            movers[i] = movers.get(i, 0) + 1
    if movers:
        ranked = sorted(movers, key=lambda i: (-movers[i], i))
        first_line = (
            "On the bare series drive (`c_bus = 0`), at the lowest swept `r_src` where "
            "any verified code changes, the inputs that move are "
            + ", ".join(f"{_input_label(i)} at {movers[i]}/{len(usable)} usable corners"
                        for i in ranked)
            + ".")
    elif any(row["deltas"] is not None
             for p in usable for row in column_rows(analysis[p], CONTROL_C_BUS_F)):
        first_line = ("The valid bare-drive captures (`c_bus = 0`) show no code changes.")
    else:
        first_line = ("The bare-drive column (`c_bus = 0`) has no valid capture "
                      "to identify first movement.")
    return [
        "- **An input already at a code rail can only register inward movement.** "
        + "; ".join(f"{_input_label(i)} sits at a rail of the code space in the control "
                    f"row at {counts[i]}/{len(usable)} usable corners" for i in sorted(counts))
        + ". The near-full-scale clipping is the pre-existing DR-021 droop. "
        "The budgets and movement counts include departures from either rail. "
        "Movement farther out of range is invisible, so the budgets can be optimistic "
        "by an amount this run cannot measure. " + first_line,
    ]


def not_modelled_lines(analysis: dict, points: list, r_sw_ohm: float,
                       excluded: list[GridPoint]) -> list[str]:
    lines = [*pinned_input_limit_lines(analysis, points)]
    excluded_line = ""
    if excluded:
        by_c: dict[float, list[float]] = {}
        for c, r in excluded:
            by_c.setdefault(c, []).append(r)
        excluded_line = (" The " + str(len(excluded)) + " ladder pair(s) outside the bound ("
                         + "; ".join(f"`r_src` = {', '.join(_ohm(r) for r in by_c[c])} Ohm "
                                     f"at `c_bus` = {_farad(c)}" for c in sorted(by_c))
                         + ") are NOT swept.")
    lines += [
        f"- **A fixed switch resistance.** The swept rows use `r_sw = {_ohm(r_sw_ohm)} "
        f"Ohm` on each pad. The published ceiling is `{_ohm(MAX_R_SW_OHM)} Ohm`. "
        "The ideal-drive control uses `r_sw = r_src = 0` and `c_bus = 0`.",
        "- **Two RC networks, the same on both pads.** No bond or trace inductance, no "
        "on-chip reference buffer, and no distinction between the two reference pads: "
        "whether `VREFN` would be a bus line or a ground return is not modelled.",
        "- **Nothing else on the net.** No other load, no other project's switching "
        "activity, no high-frequency behaviour of a shared bus.",
        "- **Start-up and input sequence.** The isolated source RC model gives a "
        "decay factor of e⁻⁵ or less for an initial perturbation over the discarded "
        f"conversion at `r_src * c_bus` <= `{_ns(TAU_MAX_S)}` ns. The request saves "
        "neither bus-node voltage and includes no cycle-to-cycle convergence check."
        + excluded_line,
        "- **`VCM` and the supplies stay ideal at the die**, so the reference is the only "
        "non-ideal drive in the deck.",
        f"- **DC inputs.** {len(tb.measured_conversions())} DC differential levels, one "
        "conversion each, plus a discarded start-up conversion -- not a dynamic input.",
        f"- **One conversion rate.** `f_clk = {tb.F_CLK_HZ / 1e6:g}` MHz (DR-006 worst "
        f"case), `f_s = f_clk/{tb.PHASES_PER_CONVERSION} = "
        f"{tb.F_CLK_HZ / tb.PHASES_PER_CONVERSION / 1e6:g}` MS/s.",
        "- **`r_sw = 0` and `r_src = 0` are ngspice's zero-resistor floor** (1e-12 Ohm, "
        "rewritten with a warning), and `c_bus = 0` is a literal 0 F capacitor (an "
        "open; ngspice raises nothing for it) -- not removed elements.",
    ]
    return lines


def write_record(analysis: dict, points: list, grid: list[GridPoint], r_sw_ohm: float,
                 c_values: list[float], r_values: list[float], excluded: list[GridPoint],
                 info: dict, req: dict, workdir: Path, supersedes: str,
                 tag: str = "grid") -> Path:
    body = (workdir / tag / "tb.spice").read_text()
    prov, lines = evidence.open_record(
        EXPERIMENT_DIR, body, "corners",
        {"report.json": (workdir / tag / "report.json").read_text()},
    )
    record_dir = EXPERIMENT_DIR / "corners" / prov.record_id
    (record_dir / "request.json").write_text((workdir / tag / "request.json").read_text())
    (record_dir / "tb.spice").write_text(body)

    complete = [p for p in points if analysis[p]["complete"]]
    usable = usable_points(analysis, points)
    n_units = len(points) * (1 + len(grid))
    lines += [
        "- **Claim**: none -- characterization. Executes the first action of the "
        "2026-12-19 operator ruling on #836 (the shared-analog-bus reference-drive "
        "campaign route (iii) of the proposal's Section 7 Item 11 needed before "
        "`VINP`/`VINN`/`VCM` can be put in a three-dedicated-pad slot). "
        "`spec/target-spec.md` is untouched (DRAFT until #1); no route of Section 7 "
        "Item 11 is chosen and no exception is filed.",
        "- **Issue**: #836",
        "- **DUT**: `design/sar_adc_top.spice` as committed at the `git` commit named in "
        "Environment below, driven by `sim/full-conversion-transient/testbench/"
        "full_conversion_tb_fragment.spice` used verbatim except for the two reference "
        "source cards (`VVREFP`/`VVREFN` re-pointed to a drive node; `r_src` from there "
        "to a bus node, `c_bus` from the bus node to ground, `r_sw` from the bus node "
        "to the die -- the same network on both pads). `VCM`, `VDD`, `VPWR` and `VGND` "
        "stay ideal at the die.",
        f"- **Observable**: the captured output code of each of the "
        f"{len(tb.measured_conversions())} DC differential inputs, read mid-`PH_EOC`, "
        "compared with the SAME corner's own control row (`r_sw = r_src = 0`, "
        "`c_bus = 0`: the ideal drive) -- never with the ideal code.",
        f"- **Switch**: the swept rows use `r_sw` = {_ohm(r_sw_ohm)} Ohm on each pad. "
        f"The published ceiling is {_ohm(MAX_R_SW_OHM)} Ohm (\"less than 5 ohms\" in "
        "rules-4.html as quoted in Section 7 Item 11 route (iii)).",
        "- **Sweep**: " + _sweep_bullet(grid, r_sw_ohm, c_values, r_values, excluded,
                                        len(points)),
        "- **Unknown by publication**: no value for the bus capacitance, the decoupling "
        "or the other projects' loading is published; `c_bus` and `r_src` are swept "
        "axes and no swept value is a claim about the bus.",
        corners_mod.corner_matrix_summary_line(
            sorted({p for p, _, _ in points}),
            sorted({t for _, t, _ in points}),
            sorted({v for _, _, v in points}),
            len(points),
        ),
        f"- **Budget tiers**: per swept `c_bus`, the largest `r_src` whose captured codes "
        f"move by at most {', '.join(f'{t:g}' for t in TIER_LSB)} LSB from that corner's "
        "control, with valid phase timing in both captures. A budget equal to the "
        "column's top rung is reported as right-censored "
        "(`sim/vcm-drive-budget/`'s convention).",
        f"- **Corners**: {len(complete)}/{len(points)} complete at every swept point; "
        f"{len(usable)}/{len(points)} with a usable control row",
        "- **Overall**: " + ("COMPLETE" if len(complete) == len(points) else "INCOMPLETE"),
        "",
        "## Tolerable bus-side source impedance per corner and swept bus capacitance",
        "",
        *budget_tables(analysis, points, c_values, r_sw_ohm),
        *row_table(analysis, points),
        *capacitance_effect_lines(analysis, points, c_values, r_values,
                                  info.get("worker_pdk")),
    ]
    env = klt_sim.executing_environment(prov, info)
    lines += series_drive_crosscheck_lines(analysis, points, grid, r_sw_ohm, env)
    lines += ["", *control_crosscheck_section(analysis, points, c_values, env)]
    lines += ["", *interpretation_lines(analysis, points, c_values, r_values, r_sw_ohm)]
    lines += [
        "",
        "## What this testbench does not model",
        "",
        *not_modelled_lines(analysis, points, r_sw_ohm, excluded),
        "",
        "## Run",
        "",
        f"- ONE `klt sim` request, {n_units} units, status `{info.get('status')}`, "
        f"backend `{info.get('resolved_backend')}`, sharded into "
        f"{len(info.get('jobs') or [])} batch job(s) (`remote.hosts`).",
        f"- PDKs reported by shards: {info.get('worker_pdks_seen') or []}. "
        f"Simulator versions reported: {info.get('worker_ngspice_seen') or []}.",
        f"- `corners.params` support on the worker image: "
        f"`{info.get('request_feature_status')}`. klt refuses rather than silently "
        "ignoring the axis, and this reader additionally refuses any corner that does "
        "not echo back its own `params`.",
        f"- request `corners/{prov.record_id}/request.json`, deck "
        f"`corners/{prov.record_id}/tb.spice`, report `corners/{prov.record_id}/report.json`",
        "",
        *klt_sim.shard_jobs_table(info),
        "",
        "**Uncontrolled difference.** " + env["note"],
        "",
    ]
    klt_version = klt_sim.client_version()
    lines += evidence.environment_block(
        env["pdk"],
        env["ngspice"],
        prov.netlist_sha,
        {
            "klt": klt_version,
            "solver options": fc.solver_settings_text(SOLVER_PROFILE),
            "tran card": f"`.tran {req['analysis']['args']}`",
            "testbench fragment sha256": f"`{evidence.sha256_file(tb.FRAGMENT_PATH)}`",
            "DUT netlist sha256 above": "the assembled circuit body, not design/sar_adc_top.spice alone",
            "design/sar_adc_top.spice sha256": f"`{evidence.sha256_file(DUT_NETLIST)}`",
            **env["attribution_extra"],
        },
    )
    lines += [""]
    lines += evidence.footer_lines(RUNNER_REL, supersedes)
    record_path = evidence.close_record(prov, lines, "Record")
    evidence.write_latest_pointer(EXPERIMENT_DIR, prov.record_id)
    return record_path


# --------------------------------------------------------------------------
# Submission -- every simulation unit goes through `klt sim`
# --------------------------------------------------------------------------
SubmitError = klt_sim.SubmitError


def write_sim_inputs(directory: Path, points: list[tuple[str, float, float]],
                     grid: list[GridPoint], r_sw_ohm: float, *, backend: str | None,
                     timeout_s: float, capacity_wait_s: float | None, hosts: int | None,
                     with_control: bool = True) -> dict:
    """Write the same fingerprinted deck and request for dry runs and submits."""
    fragment_text = tb.FRAGMENT_PATH.read_text()
    _body, meas_cards, tran_args = split_fragment(fragment_text)
    deck = build_body(DUT_NETLIST.read_text(), fragment_text)
    req = build_request("tb.spice", points, grid, r_sw_ohm, meas_cards, tran_args,
                        timeout_s=timeout_s, backend=backend,
                        capacity_wait_s=capacity_wait_s, hosts=hosts,
                        with_control=with_control)
    klt_sim.write_inputs(directory, {
        "tb.spice": deck,
        "request.json": json.dumps(req, indent=1) + "\n",
    })
    return req


def submit(points: list[tuple[str, float, float]], grid: list[GridPoint], r_sw_ohm: float,
           workdir: Path, *, backend: str | None, timeout_s: float,
           capacity_wait_s: float | None, capacity_retries: int, hosts: int | None,
           tag: str = "grid", with_control: bool = True
           ) -> tuple[dict[tuple, BusUnit], dict, dict]:
    """Submit the deck and request through `klt sim`, resuming a cached
    report when both inputs match."""
    d = workdir / tag
    req = write_sim_inputs(d, points, grid, r_sw_ohm, backend=backend, timeout_s=timeout_s,
                           capacity_wait_s=capacity_wait_s, hosts=hosts, with_control=with_control)
    report = klt_sim.submit(d / "request.json", d / "out", backend=backend,
                            capacity_wait_s=capacity_wait_s, label=tag,
                            capacity_retries=capacity_retries)
    units, info = read_report(report)
    info = dict(info, backend=backend or "(klt default / KLT_SIM_BACKEND)")
    return units, info, req


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _num_list(text: str) -> list[float]:
    return [float(tok) for tok in text.replace(",", " ").split()]


def main(argv: list[str] | None = None) -> int:
    from harness import pdk

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check-env", action="store_true",
                    help="resolve the PDK and exit")
    ap.add_argument("--dry-run", action="store_true",
                    help="write the deck + request to --workdir and stop (no simulation)")
    ap.add_argument("--probe", action="store_true",
                    help="ONE unit (tt/27C/1.80V at --probe-c-bus-f / --probe-r-src-ohm) "
                         "through `klt sim --backend local`, printing the captured "
                         "codes -- the single-corner check that the assembled deck runs "
                         "before the grid is submitted")
    ap.add_argument("--record", action="store_true",
                    help="submit the full grid and mint an evidence record")
    ap.add_argument("--r-sw-ohm", type=float, default=DEFAULT_R_SW_OHM,
                    help="switch resistance per pad, Ohm, fixed for every swept row "
                         f"(default: {DEFAULT_R_SW_OHM:g}; must be in (0, {MAX_R_SW_OHM:g}])")
    ap.add_argument("--c-bus-f", type=_num_list, default=list(DEFAULT_C_BUS_F),
                    help="comma/space separated c_bus sweep in farads (default: "
                         f"{', '.join(_farad(c) for c in DEFAULT_C_BUS_F)}); must contain 0")
    ap.add_argument("--r-src-ohm", type=_num_list, default=list(DEFAULT_R_SRC_OHM),
                    help="comma/space separated r_src sweep in Ohm (default: "
                         f"{', '.join(_ohm(r) for r in DEFAULT_R_SRC_OHM)}); must contain 0")
    ap.add_argument("--probe-c-bus-f", type=float, default=CONTROL_C_BUS_F,
                    help="--probe only: the unit's c_bus in farads (default: 0)")
    ap.add_argument("--probe-r-src-ohm", type=float, default=195.0,
                    help="--probe only: the unit's r_src in Ohm (default: 195, the "
                         "c_bus = 0 counterpart of reference-drive-budget's 200 Ohm row)")
    ap.add_argument("--backend", default="batch",
                    help="klt sim backend (default: batch for the multi-corner grid). "
                         "The single-unit probe uses local explicitly.")
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--timeout-s", type=float, default=DEFAULT_TIMEOUT_S,
                    help="options.timeout_s, the per-UNIT limit (default: "
                         f"{DEFAULT_TIMEOUT_S:g})")
    ap.add_argument("--wait-for-capacity", type=float, default=DEFAULT_CAPACITY_WAIT_S,
                    help="seconds to wait for batch fleet capacity instead of failing the "
                         f"submit (default: {DEFAULT_CAPACITY_WAIT_S:g})")
    ap.add_argument("--capacity-retries", type=int, default=DEFAULT_CAPACITY_RETRIES,
                    help="bounded re-submits to the SAME batch backend on a capacity "
                         "refusal that outwaits --wait-for-capacity (default: "
                         f"{DEFAULT_CAPACITY_RETRIES})")
    ap.add_argument("--hosts", type=int, default=None,
                    help="remote.hosts: how many batch jobs to shard the grid into "
                         "(default: the fewest whose shards fit the fleet's whole-job "
                         "ceiling even run serially -- see shard_count())")
    evidence.add_supersedes_argument(ap)
    args = ap.parse_args(argv)

    if args.check_env:
        info = pdk.resolve()
        print(f"PDK: {info.variant if info.found else info.error}")
        return 0 if info.found else 1

    r_sw_ohm = check_r_sw(args.r_sw_ohm)
    points = ratified_points()
    workdir = args.workdir or Path(tempfile.mkdtemp(prefix="sim-shared-bus-reference-drive-"))

    if args.probe:
        c, r = args.probe_c_bus_f, args.probe_r_src_ohm
        grid = [(c, r)]
        print(f"probe: {corners_mod.corner_id('tt', 27.0, NOMINAL_SUPPLY_V)} c_bus={_farad(c)} "
              f"r_src={_ohm(r)} Ohm r_sw={_ohm(r_sw_ohm)} Ohm "
              f"tau={_ns(tau_s(r, c))} ns", flush=True)
        units, _info, _req = submit(
            [("tt", 27.0, NOMINAL_SUPPLY_V)], grid, r_sw_ohm, workdir,
            backend="local", timeout_s=args.timeout_s, capacity_wait_s=None,
            capacity_retries=0, hosts=None, tag="probe", with_control=False)
        unit = units.get(("tt", 27.0, NOMINAL_SUPPLY_V, r_sw_ohm, r, c))
        if unit is None:
            print("probe: no unit in the report", file=sys.stderr)
            return 1
        row = decode_row(unit)
        print(f"status={row['status']} codes={row['codes']} phase_ok={row['all_phase_ok']}")
        print(f"ideal codes: {ideal_codes()}")
        ref = series_drive_reference()
        if row["complete"] and c == CONTROL_C_BUS_F and ref is not None:
            rec_id, theirs = ref
            table = theirs.get("tt_27c_1.80v", {})
            their_row = table.get(r_sw_ohm + r)
            if r_sw_ohm + r not in table:
                print(f"reference-drive-budget record {rec_id}: no row at "
                      f"R_ref = {_ohm(r_sw_ohm + r)} Ohm to compare against")
            elif their_row is None:
                print(f"reference-drive-budget record {rec_id}: no valid comparison at "
                      f"R_ref = {_ohm(r_sw_ohm + r)} Ohm (invalid reference capture)")
            else:
                verdict = ("MATCH" if row["codes"] == their_row["codes"] else "DIFFER")
                print(f"reference-drive-budget record {rec_id}, R_ref = "
                      f"{_ohm(r_sw_ohm + r)} Ohm row: {their_row['codes']} -> {verdict}")
        return 0 if row["complete"] else 1

    if args.dry_run:
        grid, _excluded, _ = check_grid(args.c_bus_f, args.r_src_ohm, r_sw_ohm)
        d = workdir / "grid"
        write_sim_inputs(d, points, grid, r_sw_ohm, backend=args.backend,
                         timeout_s=args.timeout_s, capacity_wait_s=args.wait_for_capacity,
                         hosts=args.hosts or shard_count(len(points) * (1 + len(grid))))
        print(f"wrote deck + request for {len(points) * (1 + len(grid))} units under {d}")
        return 0

    if args.record:
        grid, excluded, _ = check_grid(args.c_bus_f, args.r_src_ohm, r_sw_ohm)
        units, info, req = submit(
            points, grid, r_sw_ohm, workdir, backend=args.backend,
            timeout_s=args.timeout_s, capacity_wait_s=args.wait_for_capacity,
            capacity_retries=args.capacity_retries,
            hosts=args.hosts or shard_count(len(points) * (1 + len(grid))))
        result = analyze(units, points, grid, r_sw_ohm)
        c_vals = sorted({c for c, _ in grid})
        for point in points:
            a = result[point]
            print(f"[{a['corner_id']}] control="
                  f"{'ok' if a['control_complete'] else 'UNUSABLE'}  "
                  + "  ".join(
                      f"c_bus={_farad(c)}: 0LSB={_budget_cell(column_budget(a, c, 0.0))}"
                      f" 1LSB={_budget_cell(column_budget(a, c, 1.0))}"
                      for c in c_vals),
                  flush=True)
        write_record(result, points, grid, r_sw_ohm, c_vals,
                     sorted({r for _, r in grid}), excluded, info, req, workdir,
                     args.supersedes)
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
