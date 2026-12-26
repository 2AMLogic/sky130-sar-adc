"""PDK-free unit tests for
sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py (issue #836).

Everything here runs without ngspice, without a PDK and without network: deck
assembly against the real committed fragment and DUT netlist, the swept grid
and its time-constant bound, the `klt sim` request shape (corner coverage,
the four `corners.params` axes, the measurement and saved-vector sets),
report reading, the per-column budget arithmetic, the "what the capacitance
changes" grading (including issue #874's no-rescue-where-nothing-failed rule),
the cross-check readers, and record rendering into a temp directory.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from functools import partial
from io import StringIO
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "shared-bus-reference-drive"))

import provenance_fixture  # noqa: E402
# The #841 test module imports the #841 runner and exposes its `_corner`-style
# fixtures and its `BASE` codes, which this suite reuses for its own reports.
import test_reference_drive_budget as rdb_tests  # noqa: E402
import run_shared_bus_reference_drive as m  # noqa: E402

FRAGMENT = m.tb.FRAGMENT_PATH.read_text()
DUT = m.DUT_NETLIST.read_text()
N_INPUTS = len(m.tb.measured_conversions())
BASE = rdb_tests.BASE            # the committed tt/27C/1.80V row, fifth input pinned
PINNED_INDEX = N_INPUTS - 1
MOVED1 = [BASE[0] + 1, *BASE[1:]]   # one countable input, +1 LSB
MOVED3 = [BASE[0] + 3, *BASE[1:]]   # one countable input, +3 LSB
C_VALS = list(m.DEFAULT_C_BUS_F)
R_VALS = list(m.DEFAULT_R_SRC_OHM)
GRID = m.swept_grid(C_VALS, R_VALS)


def _corner(process, temp, vdd, r_sw, c_bus, r_src, values, status="pass", diagnostics=None):
    params = {m.VDD_PARAM: vdd, m.R_SW_PARAM: r_sw, m.C_BUS_PARAM: c_bus,
              m.R_SRC_PARAM: r_src}
    return {
        "process": process, "temperature_c": temp, "params": params,
        "status": status,
        "measurements": [{"name": k, "value": v} for k, v in values.items()],
        "diagnostics": diagnostics or [],
    }


def _codes(values_by_point, point=None):
    """The codes a test assigned to `point` (`None` = the corner's control
    row, which shares `(0, 0)` with the switch-only swept row and so has its
    own key), defaulting to BASE."""
    return values_by_point.get(point, BASE)


def _units(points, codes_by_corner, c_values=C_VALS, r_values=R_VALS, r_sw=5.0,
           drop=(), currents=None):
    """Report units for `points` x (control + grid). `codes_by_corner` maps a
    corner-id to {None: control codes, (c, r): swept codes}; a key absent
    there reads BASE. `currents` maps (corner-id, c, r) to an `i_vrefp` value
    in amps for the swept row at that point."""
    currents = currents or {}
    corners = []
    for p, t, v in points:
        cid = m.corners_mod.corner_id(p, t, v)
        table = codes_by_corner.get(cid, {})
        corners.append(_corner(p, t, v, 0.0, 0.0, 0.0, rdb_tests._code_values(_codes(table), v)))
        for c, r in m.swept_grid(c_values, r_values):
            if (p, t, v, c, r) in drop:
                continue
            values = rdb_tests._code_values(_codes(table, (c, r)), v)
            if (cid, c, r) in currents:
                values["i_vrefp"] = currents[(cid, c, r)]
            corners.append(_corner(p, t, v, r_sw, c, r, values))
    units, _info = m.read_report({"corners": corners})
    return units


def _analysis(points, codes_by_corner, **kwargs):
    grid = m.swept_grid(kwargs.get("c_values", C_VALS), kwargs.get("r_values", R_VALS))
    units = _units(points, codes_by_corner, c_values=kwargs.get("c_values", C_VALS),
                   r_values=kwargs.get("r_values", R_VALS), r_sw=kwargs.get("r_sw", 5.0),
                   drop=kwargs.get("drop", ()), currents=kwargs.get("currents"))
    return m.analyze(units, points, grid, kwargs.get("r_sw", 5.0))


def _single(codes_by_point, c_values=(0.0, 1e-10, 1e-9), r_values=(0.0, 45.0, 195.0, 795.0)):
    """One corner's analysis over a small ladder."""
    points = [("tt", 27.0, 1.8)]
    a = _analysis(points, {"tt_27c_1.80v": codes_by_point},
                  c_values=list(c_values), r_values=list(r_values))
    return a[points[0]], points


def _hold_busy_low(unit):
    for conv in m.tb.measured_conversions():
        for name in m.tb.busy_measure_names(conv):
            unit.values[name] = 0.0


# --------------------------------------------------------------------------
# Deck assembly
# --------------------------------------------------------------------------
class TestDeck(unittest.TestCase):
    def setUp(self):
        self.body, _meas, _tran = m.split_fragment(FRAGMENT)
        self.patched = m.patch_reference_sources(self.body)
        self.deck = m.build_body(DUT, FRAGMENT)

    def test_splits_the_committed_fragment(self):
        body, meas, tran = m.split_fragment(FRAGMENT)
        self.assertEqual(sorted(c.split()[2] for c in meas),
                         sorted(m.tb.all_measure_names()))
        self.assertEqual(tran, "0.5n 6283.3333n")
        for line in body.splitlines():
            self.assertFalse(line.strip().lower().startswith((".meas", ".tran")), line)

    def test_sources_repointed_and_bus_network_inserted(self):
        self.assertIn(f"VVREFP {m.VREFP_DRIVE_NODE} 0 DC {{vdd_val}}", self.patched)
        self.assertIn(f"VVREFN {m.VREFN_DRIVE_NODE} 0 DC 0", self.patched)
        for card in m.bus_network_lines():
            if not card.startswith("*"):
                self.assertIn(card, self.patched)

    def test_the_network_is_source_rsrc_bus_cbus_and_rsw_to_the_die(self):
        """Order matters: the capacitance must sit on the BUS node, between
        the source impedance and the switch."""
        lines = [ln for ln in self.patched.splitlines() if ln and not ln.startswith("*")]
        i = next(k for k, ln in enumerate(lines) if ln.startswith("RSRCP "))
        self.assertEqual(lines[i], f"RSRCP {m.VREFP_DRIVE_NODE} {m.VREFP_BUS_NODE} {{r_src}}")
        self.assertEqual(lines[i + 1], f"CBUSP {m.VREFP_BUS_NODE} 0 {{c_bus}}")
        self.assertEqual(lines[i + 2], f"RSWP {m.VREFP_BUS_NODE} VREFP {{r_sw}}")
        self.assertEqual(lines[i + 3], f"RSRCN {m.VREFN_DRIVE_NODE} {m.VREFN_BUS_NODE} {{r_src}}")
        self.assertEqual(lines[i + 4], f"CBUSN {m.VREFN_BUS_NODE} 0 {{c_bus}}")
        self.assertEqual(lines[i + 5], f"RSWN {m.VREFN_BUS_NODE} VREFN {{r_sw}}")

    def test_no_ideal_reference_source_is_left_on_the_die_node(self):
        self.assertNotIn(m.VREFP_CARD, self.patched)
        self.assertNotIn(m.VREFN_CARD, self.patched)
        for line in self.patched.splitlines():
            if line.startswith("V") and not line.startswith("*"):
                self.assertFalse(" VREFP 0 " in line or " VREFN 0 " in line, line)

    def test_source_instance_names_unchanged_so_current_meas_still_read(self):
        for inst in ("VVREFP", "VVREFN"):
            self.assertEqual(self.patched.count(f"\n{inst} "), 1, inst)

    def test_every_other_source_is_untouched(self):
        for card in ("VVDD VDD 0 DC {vdd_val}", "VVPWR VPWR 0 DC {vdd_val}",
                     "VVGND VGND 0 DC 0", "VVCM VCM 0 DC {vdd_val*0.5}",
                     "VCLK CLK 0 PULSE(", "VINP VINP 0 PWL("):
            self.assertIn(card, self.body)
            self.assertIn(card, self.patched)

    def test_changed_fragment_shape_refused(self):
        with self.assertRaises(RuntimeError):
            m.patch_reference_sources("* no reference sources here\n")
        with self.assertRaises(RuntimeError):
            m.patch_reference_sources(f"{m.VREFP_CARD}\n{m.VREFP_CARD}\n{m.VREFN_CARD}\n")

    def test_is_a_circuit_body_not_a_deck(self):
        cards = [ln.strip().lower().split()[0] for ln in self.deck.splitlines()
                 if ln.strip().startswith(".")]
        for forbidden in (".lib", ".temp", ".end", ".control", ".endc", ".meas", ".tran"):
            self.assertNotIn(forbidden, cards)
        self.assertIn(".ends", cards)

    def test_declares_the_four_corners_params_axes_at_the_control_values(self):
        decls = {}
        for ln in self.deck.splitlines():
            if ln.strip().lower().startswith(".param"):
                tokens = ln.strip().split()
                decls[tokens[1].lower()] = float(tokens[3])
        self.assertEqual(sorted(decls), sorted(m.PARAM_NAMES))
        for name in (m.R_SW_PARAM, m.R_SRC_PARAM, m.C_BUS_PARAM):
            self.assertEqual(decls[name], 0.0)
        self.assertEqual(decls[m.VDD_PARAM], m.NOMINAL_SUPPLY_V)

    def test_carries_the_reference_solver_policy_and_the_dut(self):
        self.assertIn(m.fc.solver_options_card(m.SOLVER_PROFILE), self.deck)
        self.assertIn("xfe VINP VINN SAMPLE_INT ", self.deck)
        self.assertIn(f".include {m.STDCELL_INCLUDE}", self.deck)
        self.assertIn(".global VPWR VGND", self.deck)

    def test_dut_netlist_is_otherwise_verbatim(self):
        dut_lines = [ln for ln in DUT.splitlines() if ln.strip().lower() != ".end"]
        body_lines = self.deck.splitlines()
        start = body_lines.index(dut_lines[0])
        self.assertEqual(body_lines[start:start + len(dut_lines)], dut_lines)

    def test_the_start_up_window_is_the_fragment_discarded_conversion(self):
        self.assertAlmostEqual(m.STARTUP_WINDOW_S, 1000e-9)
        self.assertAlmostEqual(m.TAU_MAX_S, 200e-9)


# --------------------------------------------------------------------------
# The swept grid
# --------------------------------------------------------------------------
class TestGrid(unittest.TestCase):
    def test_default_grid_is_the_ladder_product_less_the_long_tau_pairs(self):
        grid = m.swept_grid(C_VALS, R_VALS)
        self.assertEqual(len(grid), 18)
        self.assertEqual(len(grid) + len(m.excluded_pairs(C_VALS, R_VALS)), 25)
        self.assertEqual(
            sorted(m.excluded_pairs(C_VALS, R_VALS)),
            sorted([(1e-10, 3195.0), (1e-9, 795.0), (1e-9, 3195.0), (1e-8, 45.0),
                    (1e-8, 195.0), (1e-8, 795.0), (1e-8, 3195.0)]))

    def test_every_swept_pair_is_inside_the_time_constant_bound(self):
        for c, r in m.swept_grid(C_VALS, R_VALS):
            self.assertLessEqual(m.tau_s(r, c), m.TAU_MAX_S)

    def test_a_pair_exactly_on_the_bound_is_inside(self):
        self.assertEqual(m.swept_grid([0.0, 1e-8], [0.0, 20.0]), [(0.0, 0.0), (0.0, 20.0), (1e-8, 0.0), (1e-8, 20.0)])

    def test_grid_is_ordered_by_capacitance_then_impedance(self):
        self.assertEqual(m.swept_grid(C_VALS, R_VALS), sorted(m.swept_grid(C_VALS, R_VALS)))

    def test_the_bare_drive_and_the_switch_alone_are_mandatory_for_a_record(self):
        with self.assertRaises(ValueError):
            m.check_grid([1e-12, 1e-9], R_VALS, 5.0)          # no c_bus = 0
        with self.assertRaises(ValueError):
            m.check_grid(C_VALS, [45.0, 195.0], 5.0)          # no r_src = 0
        grid, excluded, r_sw = m.check_grid([1e-9, 0.0, 0.0], [0.0, 45.0, 45.0], 5.0)
        self.assertEqual(grid, [(0.0, 0.0), (0.0, 45.0), (1e-9, 0.0), (1e-9, 45.0)])
        self.assertEqual(excluded, [])
        self.assertEqual(r_sw, 5.0)

    def test_switch_is_above_zero_and_at_most_the_published_ceiling(self):
        for bad in (0.0, -1.0, 5.5, 50.0):
            with self.subTest(r_sw=bad), self.assertRaises(ValueError):
                m.check_r_sw(bad)
        self.assertEqual(m.check_r_sw(5.0), 5.0)
        self.assertEqual(m.check_r_sw(2.0), 2.0)

    def test_negative_and_empty_ladders_refused(self):
        with self.assertRaises(ValueError):
            m.check_grid([-1e-12, 0.0], R_VALS, 5.0)
        with self.assertRaises(ValueError):
            m.check_grid([], R_VALS, 5.0)
        with self.assertRaises(ValueError):
            m.check_grid(C_VALS, [], 5.0)

    def test_a_ladder_entirely_outside_the_bound_sweeps_nothing(self):
        self.assertEqual(m.swept_grid([1e-6], [45.0], tau_max_s=1e-9), [])
        self.assertEqual(m.excluded_pairs([1e-6], [45.0], tau_max_s=1e-9), [(1e-6, 45.0)])


# --------------------------------------------------------------------------
# Request
# --------------------------------------------------------------------------
class TestRequest(unittest.TestCase):
    def setUp(self):
        self.points = m.ratified_points()
        _body, self.meas, self.tran = m.split_fragment(FRAGMENT)
        self.grid = m.swept_grid(C_VALS, R_VALS)
        self.req = m.build_request("tb.spice", self.points, self.grid, 5.0,
                                   self.meas, self.tran)

    def test_ratified_grid_is_the_nine_point_oat_star(self):
        self.assertEqual(len(self.points), 9)
        self.assertIn(("tt", 27.0, m.NOMINAL_SUPPLY_V), self.points)

    def test_expansion_minus_exclude_is_exactly_the_wanted_points(self):
        c = self.req["corners"]
        procs, temps = c["process"], c["temperature_c"]
        vdds = sorted(set(c["params"][m.VDD_PARAM]))
        full = {(p, t, v) for p in procs for t in temps for v in vdds}
        dropped = {(e["process"], e["temperature_c"], e["params"][m.VDD_PARAM])
                   for e in self.req["exclude"]}
        self.assertEqual(full - dropped, set(self.points))

    def test_exclude_is_the_harness_expansion_spelled_like_the_corners_block(self):
        """#1341: `exclude` is the harness's one copy of the expansion, and
        it spells every axis value exactly as the `corners` block beside it
        -- the corner-id round trip would have said -40.0 where the block
        says -40, so the request would not have been the same file. A single
        point covers its own product, so it carries no rule at all."""
        c = self.req["corners"]
        self.assertEqual(
            {json.dumps(e["temperature_c"]) for e in self.req["exclude"]},
            {json.dumps(t) for t in c["temperature_c"]},
        )
        self.assertEqual(
            {json.dumps(e["params"][m.VDD_PARAM]) for e in self.req["exclude"]},
            {json.dumps(v) for v in set(c["params"][m.VDD_PARAM])},
        )
        probe = m.build_request("tb.spice", self.points[:1], self.grid, 5.0,
                                self.meas, self.tran)
        self.assertNotIn("exclude", probe)
        self.assertEqual(probe["corners"]["process"], ["tt"])

    def test_one_control_plus_the_grid_per_supply_point(self):
        p = self.req["corners"]["params"]
        rows = list(zip(p[m.VDD_PARAM], p[m.R_SW_PARAM], p[m.C_BUS_PARAM],
                        p[m.R_SRC_PARAM], strict=True))
        self.assertEqual(len(rows), len(set(rows)))
        # one row-set per SUPPLY point; the process x temperature expansion
        # makes them 9 x 19 units
        self.assertEqual(len(rows), 3 * (1 + len(self.grid)))
        self.assertEqual(len(self.points) * (1 + len(self.grid)), 9 * (1 + len(self.grid)))
        for v in (1.62, 1.8, 1.98):
            mine = [row for row in rows if row[0] == v]
            self.assertEqual(len(mine), 1 + len(self.grid))
            self.assertEqual(mine[0], (v, 0.0, 0.0, 0.0))              # the control
            self.assertEqual([(c, r) for _v, sw, c, r in mine[1:]], self.grid)
            self.assertTrue(all(sw == 5.0 for _v, sw, _c, _r in mine[1:]))

    def test_every_swept_row_is_inside_the_time_constant_bound(self):
        p = self.req["corners"]["params"]
        for c, r in zip(p[m.C_BUS_PARAM], p[m.R_SRC_PARAM], strict=True):
            self.assertLessEqual(m.tau_s(r, c), m.TAU_MAX_S)

    def test_supply_is_a_param_axis_not_a_supply_v_axis(self):
        self.assertNotIn("supply_v", self.req["corners"])
        self.assertEqual(sorted(self.req["corners"]["params"]), sorted(m.PARAM_NAMES))

    def test_measurements_are_the_committed_meas_cards(self):
        names = [e["name"] for e in self.req["measurements"]]
        self.assertEqual(sorted(names), sorted(m.tb.all_measure_names()))
        for entry in self.req["measurements"]:
            self.assertEqual(entry["spice"].split()[2], entry["name"])

    def test_saved_vectors_cover_every_measured_signal(self):
        saved = set(self.req["options"]["save_vectors"])
        self.assertIn("v(dout9)", saved)
        self.assertIn("v(busy)", saved)
        for name, src, _pot in m.tb.SUPPLY_SOURCES:
            self.assertIn(f"i({src.lower()})", saved)

    def test_analysis_is_the_committed_tran_card(self):
        self.assertEqual(self.req["analysis"], {"kind": "tran", "args": self.tran})

    def test_batch_submit_waits_for_capacity_and_shards(self):
        req = m.build_request("tb.spice", self.points, self.grid, 5.0, self.meas,
                              self.tran, capacity_wait_s=600.0, hosts=35)
        self.assertEqual(req["batch"]["capacity_wait_s"], 600.0)
        self.assertEqual(req["remote"]["hosts"], 35)

    def test_single_shard_declares_no_hosts(self):
        req = m.build_request("tb.spice", self.points, self.grid, 5.0, self.meas,
                              self.tran, hosts=1)
        self.assertNotIn("remote", req)

    def test_probe_request_carries_the_swept_unit_alone(self):
        """The single-unit probe compares its codes against the #841 record's
        own control, so it submits no control row of its own."""
        req = m.build_request("tb.spice", [("tt", 27.0, 1.8)], [(1e-10, 195.0)], 5.0,
                              self.meas, self.tran, with_control=False)
        p = req["corners"]["params"]
        self.assertEqual(
            list(zip(p[m.VDD_PARAM], p[m.R_SW_PARAM], p[m.C_BUS_PARAM], p[m.R_SRC_PARAM])),
            [(1.8, 5.0, 1e-10, 195.0)])

    def test_round_trips_through_json(self):
        self.assertEqual(json.loads(json.dumps(self.req)), self.req)


class TestResume(unittest.TestCase):
    def setUp(self):
        self.workdir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.points = [("tt", 27.0, 1.8)]
        self.grid = [(0.0, 0.0), (0.0, 45.0)]
        self.report_path = self.workdir / "grid" / "report.json"
        self.runner = mock.Mock(return_value=(0, json.dumps({"status": "pass", "corners": []}), ""))
        submit = partial(m.klt_sim.submit, runner=self.runner, echo=False)
        self.enterContext(mock.patch.object(m.klt_sim, "submit", side_effect=submit))

    def submit_grid(self):
        return m.submit(self.points, self.grid, 5.0, self.workdir, backend="batch",
                        timeout_s=m.DEFAULT_TIMEOUT_S, hosts=1,
                        capacity_wait_s=m.DEFAULT_CAPACITY_WAIT_S, capacity_retries=0)

    def dry_run(self, r_values):
        with mock.patch.object(m, "ratified_points", return_value=self.points):
            return m.main(["--dry-run", "--workdir", str(self.workdir),
                           "--c-bus-f", "0", "--r-src-ohm", r_values])

    def test_grid_defaults_to_batch_without_environment_configuration(self):
        with mock.patch.dict(os.environ), redirect_stdout(StringIO()):
            os.environ.pop("KLT_SIM_BACKEND", None)
            self.assertEqual(self.dry_run("0,45"), 0)
            request = self.workdir / "grid" / "request.json"
            self.assertEqual(json.loads(request.read_text())["backend"], "batch")
            with mock.patch.object(m, "ratified_points", return_value=self.points), \
                    mock.patch.object(m, "write_record"):
                self.assertEqual(m.main(["--record", "--workdir", str(self.workdir),
                                         "--c-bus-f", "0", "--r-src-ohm", "0,45"]), 0)
        argv = self.runner.call_args.args[0]
        self.assertEqual(argv[argv.index("--backend") + 1], "batch")
        self.assertEqual(argv[argv.index("--wait-for-capacity") + 1], "600")

    def test_submit_reuses_only_identical_inputs(self):
        first = self.submit_grid()
        original = self.report_path.read_bytes()
        stamp = self.report_path.with_name("inputs.sha256")
        first_fingerprint = stamp.read_text().strip()
        self.assertEqual(self.submit_grid(), first)
        self.assertEqual(self.runner.call_count, 1)
        self.assertEqual(stamp.read_text().strip(), first_fingerprint)

        changed_dut = self.workdir / "dut.spice"
        changed_dut.write_text(DUT + "\n* Revised DUT for resume test\n")
        with mock.patch.object(m, "DUT_NETLIST", changed_dut):
            self.submit_grid()
        self.assertEqual(self.runner.call_count, 2)
        self.assertNotEqual(stamp.read_text().strip(), first_fingerprint)
        archive = self.report_path.with_name(f"report.stale-{first_fingerprint[:12]}.json")
        self.assertEqual(archive.read_bytes(), original)

    def test_dry_run_keeps_identical_report_and_archives_changed_request(self):
        self.submit_grid()
        original = self.report_path.read_bytes()
        stamp = self.report_path.with_name("inputs.sha256")
        first_fingerprint = stamp.read_text().strip()
        with redirect_stdout(StringIO()):
            self.assertEqual(self.dry_run("0,45"), 0)
            self.assertEqual(self.report_path.read_bytes(), original)
            self.assertEqual(stamp.read_text().strip(), first_fingerprint)
            self.assertEqual(self.dry_run("0,195"), 0)
        self.assertFalse(self.report_path.exists())
        archive = self.report_path.with_name(f"report.stale-{first_fingerprint[:12]}.json")
        self.assertEqual(archive.read_bytes(), original)
        self.assertNotEqual(stamp.read_text().strip(), first_fingerprint)
        self.assertEqual(self.runner.call_count, 1)
        self.grid = [(0.0, 0.0), (0.0, 195.0)]
        self.submit_grid()
        self.assertEqual(self.runner.call_count, 2)


class TestShardSizing(unittest.TestCase):
    def test_every_shard_fits_the_ceiling_run_serially(self):
        for n_units in (1, 9, 171, 400):
            hosts = m.shard_count(n_units)
            largest = -(-n_units // hosts)
            self.assertLessEqual(largest * m.rdb.SHARD_SERIAL_BUDGET_S
                                 + m.rdb.FLEET_JOB_OVERHEAD_S, m.rdb.FLEET_JOB_CEILING_S)

    def test_default_grid_shards(self):
        self.assertEqual(m.shard_count(9 * (1 + len(GRID))), 35)

    def test_never_zero_shards(self):
        self.assertEqual(m.shard_count(1), 1)


# --------------------------------------------------------------------------
# Report reading
# --------------------------------------------------------------------------
class TestReadReport(unittest.TestCase):
    def test_error_envelope_refused(self):
        with self.assertRaises(ValueError):
            m.read_report({"error": {"code": "batch_no_capacity"}})

    def test_report_without_corners_refused(self):
        with self.assertRaises(ValueError):
            m.read_report({"status": "pass"})

    def test_worker_that_dropped_any_param_axis_refused(self):
        full = _corner("tt", 27.0, 1.8, 5.0, 1e-10, 45.0, {})
        for name in (m.R_SW_PARAM, m.R_SRC_PARAM, m.C_BUS_PARAM, m.VDD_PARAM):
            c = json.loads(json.dumps(full))
            del c["params"][name]
            with self.subTest(dropped=name), self.assertRaises(ValueError):
                m.read_report({"corners": [c]})

    def test_duplicate_unit_refused(self):
        c = _corner("tt", 27.0, 1.8, 5.0, 0.0, 45.0, {})
        with self.assertRaises(ValueError):
            m.read_report({"corners": [c, dict(c)]})

    def test_keys_and_run_info(self):
        report = {
            "status": "pass",
            "corners": [_corner("tt", 27.0, 1.8, 5.0, 1e-10, 45.0,
                                rdb_tests._code_values(BASE))],
            "environment": {"remote": {
                "job_id": "klt-sim-abc",
                "worker_environment": {
                    "pdk": {"stamp_text": "sky130A @ deadbeef"},
                    "simulator": {"version_banner": "* ngspice-47 compiled"},
                },
            }},
        }
        units, info = m.read_report(report)
        unit = units[("tt", 27.0, 1.8, 5.0, 45.0, 1e-10)]
        self.assertEqual(unit.grid_point, (1e-10, 45.0))
        self.assertEqual(unit.point, ("tt", 27.0, 1.8))
        self.assertEqual(info["job_id"], "klt-sim-abc")
        self.assertEqual(info["worker_pdk"], "sky130A @ deadbeef")

    def test_error_status_and_diagnostics_make_a_unit_unusable(self):
        units, _ = m.read_report({"corners": [
            _corner("tt", 27.0, 1.8, 0.0, 0.0, 0.0, rdb_tests._code_values(BASE), status="error"),
            _corner("ss", 27.0, 1.8, 0.0, 0.0, 0.0, rdb_tests._code_values(BASE),
                    diagnostics=[{"severity": "error", "code": "timeout"}]),
        ]})
        self.assertFalse(units[("tt", 27.0, 1.8, 0.0, 0.0, 0.0)].usable)
        self.assertFalse(units[("ss", 27.0, 1.8, 0.0, 0.0, 0.0)].usable)


# --------------------------------------------------------------------------
# Budget arithmetic
# --------------------------------------------------------------------------
class TestControlAndColumnBudgets(unittest.TestCase):
    def test_delta_is_against_the_corners_own_control_not_the_ideal_code(self):
        a, _ = _single({})
        self.assertNotEqual(BASE, m.ideal_codes())
        self.assertTrue(a["control_complete"])
        self.assertTrue(a["control"]["is_control"])
        for row in a["rows"]:
            self.assertEqual(row["max_abs_delta"], 0)

    def test_tiers_pick_the_largest_passing_r_src_per_column(self):
        a, _ = _single({
            (1e-10, 45.0): MOVED1, (1e-10, 195.0): MOVED1, (1e-10, 795.0): MOVED3,
            (1e-9, 195.0): MOVED3,
        })
        b0 = m.column_budget(a, 1e-10, 0.0)
        self.assertEqual((b0["r_src_ohm"], b0["censored"], b0["monotone"]), (0.0, False, True))
        b1 = m.column_budget(a, 1e-10, 1.0)
        self.assertEqual((b1["r_src_ohm"], b1["censored"], b1["monotone"]), (195.0, False, True))
        self.assertEqual(m.column_budget(a, 1e-9, 1.0)["r_src_ohm"], 45.0)
        # the c_bus = 0 column is untouched and is right-censored at its top rung
        self.assertEqual(m.column_budget(a, 0.0, 0.0),
                         {"r_src_ohm": 795.0, "censored": True, "monotone": True,
                          "top_ohm": 795.0, "unknown_rungs": set()})

    def test_nothing_passing_is_not_a_budget_of_zero(self):
        a, _ = _single({(1e-9, 0.0): MOVED3, (1e-9, 45.0): MOVED3, (1e-9, 195.0): MOVED3})
        b = m.column_budget(a, 1e-9, 1.0)
        self.assertIsNone(b["r_src_ohm"])
        self.assertEqual(m._budget_cell(b), "none passes")

    def test_non_monotone_column_is_flagged_not_hidden(self):
        a, _ = _single({(0.0, 45.0): MOVED3, (0.0, 195.0): BASE})
        b = m.column_budget(a, 0.0, 0.0)
        self.assertEqual(b["r_src_ohm"], 795.0)          # same rule as vcm-drive-budget
        self.assertTrue(b["censored"])
        self.assertFalse(b["monotone"])
        self.assertIn("non-monotone", m._budget_cell(b))
        self.assertIn("right-censored", m._budget_cell(b))

    def test_unusable_control_yields_no_budget_and_no_deltas(self):
        points = [("tt", 27.0, 1.8)]
        corners = [_corner("tt", 27.0, 1.8, 5.0, c, r, rdb_tests._code_values(BASE))
                   for c, r in m.swept_grid([0.0, 1e-10], [0.0, 45.0])]
        units, _ = m.read_report({"corners": corners})
        a = m.analyze(units, points, m.swept_grid([0.0, 1e-10], [0.0, 45.0]), 5.0)[points[0]]
        self.assertFalse(a["control_complete"])
        for row in a["rows"]:
            self.assertIsNone(row["deltas"])
        self.assertIsNone(m.column_budget(a, 0.0, 0.0))
        self.assertEqual(m._budget_cell(None), "n/a")

    def test_an_incomplete_row_is_never_a_pass(self):
        points = [("tt", 27.0, 1.8)]
        grid = [(0.0, 0.0), (0.0, 45.0), (0.0, 195.0)]
        units = _units(points, {}, c_values=[0.0], r_values=[0.0, 45.0, 195.0],
                       drop=[("tt", 27.0, 1.8, 0.0, 45.0)])
        a = m.analyze(units, points, grid, 5.0)[points[0]]
        at45 = m.row_at(a, 0.0, 45.0)
        self.assertEqual(at45["status"], "missing")
        self.assertIsNone(at45["max_abs_delta"])
        self.assertEqual(a["missing"], [(0.0, 45.0)])
        self.assertFalse(a["complete"])
        self.assertEqual(m.column_budget(a, 0.0, 0.0)["r_src_ohm"], 195.0)
        budget = m.column_budget(a, 0.0, 0.0)
        self.assertTrue(budget["monotone"])
        self.assertEqual(budget["unknown_rungs"], {45.0})
        self.assertEqual(m._budget_cell(budget), "195 Ohm (right-censored) (unknown rungs)")
        joint = m.worst_corner_budget({points[0]: a}, points, 0.0, 0.0)
        self.assertTrue(joint["monotone"])
        self.assertEqual(m._budget_cell(joint), m._budget_cell(budget))

    def test_readable_codes_with_bad_phase_timing_do_not_qualify(self):
        point = ("tt", 27.0, 1.8)
        grid = [(0.0, 0.0), (0.0, 45.0)]
        for r_sw, r_src in ((5.0, 45.0), (0.0, 0.0)):
            with self.subTest(control=r_sw == 0.0):
                units = _units([point], {}, c_values=[0.0], r_values=[0.0, 45.0])
                _hold_busy_low(units[(*point, r_sw, r_src, 0.0)])
                result = m.analyze(units, [point], grid, 5.0)
                corner = result[point]
                row = corner["control"] if r_sw == 0.0 else m.row_at(corner, 0.0, 45.0)
                self.assertEqual(row["codes"], BASE)
                self.assertEqual(row["phase_ok"], [False] * N_INPUTS)
                self.assertIsNone(row["deltas"])
                self.assertFalse(corner["complete"])
                self.assertIn("| n/a | FAIL |", "\n".join(m.row_table(result, [point])))
                budget = m.column_budget(corner, 0.0, 0.0)
                if r_sw == 0.0:
                    self.assertIsNone(budget)
                    self.assertIsNone(m.row_at(corner, 0.0, 0.0)["deltas"])
                else:
                    self.assertEqual(budget["r_src_ohm"], 0.0)

    def test_probe_fails_with_bad_phase_timing_even_when_codes_decode(self):
        point = ("tt", 27.0, 1.8)
        unit = _units([point], {}, c_values=[0.0], r_values=[195.0])[(*point, 5.0, 195.0, 0.0)]
        with tempfile.TemporaryDirectory() as workdir:
            for phase_ok in (True, False):
                if not phase_ok:
                    _hold_busy_low(unit)
                with self.subTest(phase_ok=phase_ok), redirect_stdout(StringIO()) as out:
                    with mock.patch.object(m, "submit", return_value=({
                        (*point, 5.0, 195.0, 0.0): unit,
                    }, {}, {})):
                        self.assertEqual(m.main(["--probe", "--workdir", workdir]), int(not phase_ok))
                    self.assertIn(f"codes={BASE} phase_ok={phase_ok}", out.getvalue())

    def test_control_codes_compared_with_ideal_is_context_only(self):
        a, _ = _single({})
        self.assertFalse(a["control_ideal_match"])
        self.assertTrue(a["control_complete"])

    def test_budget_cell_markers(self):
        budget = {"r_src_ohm": 45.0, "censored": False, "monotone": True, "unknown_rungs": set()}
        self.assertEqual(m._budget_cell(budget), "45 Ohm")
        self.assertEqual(m._budget_cell({**budget, "censored": True, "monotone": False}),
                         "45 Ohm (right-censored) (non-monotone)")


class TestWorstCornerBudget(unittest.TestCase):
    def test_intersects_passing_rungs_across_corners(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {
            # tt: 0 and 45 pass, 195 fails -> 45.  ss: 0 passes, 45 fails,
            # 195 passes -> 195 (the LAST passing rung, non-monotone).
            "tt_27c_1.80v": {(0.0, 195.0): MOVED1},
            "ss_27c_1.80v": {(0.0, 45.0): MOVED1},
        }, c_values=[0.0], r_values=[0.0, 45.0, 195.0])
        w = m.worst_corner_budget(a, points, 0.0, 0.0)
        self.assertEqual(w["r_src_ohm"], 0.0)
        self.assertEqual(w["set_by"], ["ss_27c_1.80v"])
        self.assertFalse(w["censored"])
        self.assertTrue(w["monotone"])
        self.assertEqual(m.worst_corner_budget(a, points, 0.0, 1.0)["r_src_ohm"], 195.0)
        self.assertTrue(m.worst_corner_budget(a, points, 0.0, 1.0)["censored"])

    def test_disjoint_passing_sets_have_no_joint_budget(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {
            "tt_27c_1.80v": {(0.0, 45.0): MOVED3},
            "ss_27c_1.80v": {(0.0, 0.0): MOVED3},
        }, c_values=[0.0], r_values=[0.0, 45.0])
        w = m.worst_corner_budget(a, points, 0.0, 0.0)
        self.assertIsNone(w["r_src_ohm"])
        self.assertEqual(w["set_by"], ["ss_27c_1.80v"])
        text = "\n".join(m._every_corner_summary(a, points, [0.0]))
        self.assertIn("no swept `r_src` passes jointly at `0 F`", text)

    def test_joint_gap_can_come_from_a_corner_passing_above_joint_budget(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {
            "tt_27c_1.80v": {(0.0, 795.0): MOVED3},
            "ss_27c_1.80v": {(0.0, 45.0): MOVED3},
        }, c_values=[0.0], r_values=[0.0, 45.0, 195.0, 795.0])
        w = m.worst_corner_budget(a, points, 0.0, 0.0)
        self.assertEqual((w["r_src_ohm"], w["set_by"]), (195.0, ["tt_27c_1.80v"]))
        self.assertFalse(w["monotone"])
        self.assertIn("195 Ohm (non-monotone)", "\n".join(m.worst_corner_table(a, points, [0.0])))
        self.assertIn("Measured failures occur below a joint pass at `0 F`",
                      "\n".join(m._every_corner_summary(a, points, [0.0])))

    def test_none_when_any_corner_has_no_passing_row(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {"ss_27c_1.80v": {(0.0, 0.0): MOVED3, (0.0, 45.0): MOVED3}},
                      c_values=[0.0], r_values=[0.0, 45.0])
        self.assertIsNone(m.column_budget(a[points[1]], 0.0, 1.0)["r_src_ohm"])
        w = m.worst_corner_budget(a, points, 0.0, 1.0)
        self.assertIsNone(w["r_src_ohm"])
        self.assertEqual(m._budget_cell(w), "none passes")

    def test_censored_only_when_every_corner_passes_the_top_rung(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {"ss_27c_1.80v": {(0.0, 195.0): MOVED1}},
                      c_values=[0.0], r_values=[0.0, 45.0, 195.0])
        w = m.worst_corner_budget(a, points, 0.0, 0.0)
        self.assertEqual(w["r_src_ohm"], 45.0)
        self.assertFalse(w["censored"])
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0, 45.0, 195.0])
        self.assertTrue(m.worst_corner_budget(a, points, 0.0, 0.0)["censored"])

    def test_no_usable_corner_is_none(self):
        points = m.ratified_points()
        self.assertIsNone(m.worst_corner_budget(m.analyze({}, points, GRID, 5.0), points, 0.0, 0.0))


class TestCapacitanceEffect(unittest.TestCase):
    def test_a_pair_the_bare_drive_fails_and_a_capacitance_passes_is_rescued(self):
        a, points = _single({
            (0.0, 795.0): MOVED3, (1e-10, 795.0): BASE, (1e-9, 795.0): BASE,
        }, c_values=(0.0, 1e-10, 1e-9), r_values=(0.0, 795.0))
        e = m.capacitance_effect({points[0]: a}, points, [0.0, 1e-10, 1e-9], [0.0, 795.0], 1.0)
        self.assertEqual(e["failing"], [("tt_27c_1.80v", 795.0)])
        self.assertEqual(e["rescued"], [("tt_27c_1.80v", 795.0, 1e-10)])
        self.assertEqual(e["broken"], [])
        self.assertEqual(sorted(e["passing"]), [("tt_27c_1.80v", 0.0)])

    def test_a_pair_the_bare_drive_already_passes_is_never_a_rescue(self):
        """Issue #874: a decoupling verdict is not counted where nothing was
        failing."""
        a, points = _single({}, c_values=(0.0, 1e-10), r_values=(0.0, 45.0))
        e = m.capacitance_effect({points[0]: a}, points, [0.0, 1e-10], [0.0, 45.0], 0.0)
        self.assertEqual((e["failing"], e["rescued"], e["broken"]), ([], [], []))
        self.assertEqual(sorted(e["passing"]), [("tt_27c_1.80v", 0.0), ("tt_27c_1.80v", 45.0)])

    def test_a_capacitance_that_breaks_a_passing_pair_is_reported(self):
        a, points = _single({(1e-10, 45.0): MOVED3, (1e-9, 45.0): MOVED1},
                            c_values=(0.0, 1e-10, 1e-9), r_values=(0.0, 45.0))
        e = m.capacitance_effect({points[0]: a}, points, [0.0, 1e-10, 1e-9], [0.0, 45.0], 0.0)
        self.assertEqual(e["broken"], [("tt_27c_1.80v", 45.0, [1e-10, 1e-9])])

    def test_the_smallest_rescuing_capacitance_is_named(self):
        a, points = _single({
            (0.0, 45.0): MOVED3, (1e-10, 45.0): MOVED3, (1e-9, 45.0): BASE,
        }, c_values=(0.0, 1e-10, 1e-9), r_values=(0.0, 45.0))
        e = m.capacitance_effect({points[0]: a}, points, [0.0, 1e-10, 1e-9], [0.0, 45.0], 1.0)
        self.assertEqual(e["rescued"], [("tt_27c_1.80v", 45.0, 1e-9)])

    def test_an_unreadable_bare_row_is_graded_neither_way(self):
        points = [("tt", 27.0, 1.8)]
        grid = [(0.0, 0.0), (0.0, 45.0), (1e-10, 45.0)]
        units = _units(points, {}, c_values=[0.0, 1e-10], r_values=[0.0, 45.0],
                       drop=[("tt", 27.0, 1.8, 0.0, 45.0)])
        a = m.analyze(units, points, grid, 5.0)[points[0]]
        e = m.capacitance_effect({points[0]: a}, points, [0.0, 1e-10], [0.0, 45.0], 0.0)
        self.assertEqual(e["unreadable"], [("tt_27c_1.80v", 45.0)])
        self.assertEqual((e["failing"], e["rescued"], e["broken"]), ([], [], []))


# --------------------------------------------------------------------------
# Pinned inputs (the #841 convention)
# --------------------------------------------------------------------------
class TestPinnedInputs(unittest.TestCase):
    def test_analyze_reports_the_pinned_input_and_pin_cells(self):
        a, _ = _single({})
        self.assertEqual(a["pinned_inputs"], [PINNED_INDEX])
        row = m.row_at(a, 0.0, 45.0)
        cells = m._delta_cells(row, a["pinned_inputs"]).split(", ")
        self.assertEqual(cells[PINNED_INDEX], "pin")
        self.assertEqual(cells[:PINNED_INDEX], ["+0"] * PINNED_INDEX)

    def test_inward_movement_from_either_rail_sets_the_budget_and_first_mover(self):
        control = [0, *BASE[1:]]
        for index, delta in ((0, 3), (PINNED_INDEX, -3)):
            with self.subTest(index=index):
                inward = control.copy()
                inward[index] += delta
                a, points = _single({None: control, (0.0, 0.0): control, (0.0, 45.0): inward},
                                    c_values=[0.0], r_values=[0.0, 45.0])
                row = m.row_at(a, 0.0, 45.0)
                self.assertEqual(m._delta_cells(row, a["pinned_inputs"]).split(", ")[index], f"{delta:+d}")
                self.assertEqual(row["max_abs_delta"], 3)
                self.assertEqual(m.column_budget(a, 0.0, 1.0)["r_src_ohm"], 0.0)
                self.assertEqual(a["first_mover_series"], {"r_src_ohm": 45.0, "inputs": [index]})
                text = "\n".join(m.pinned_input_limit_lines({points[0]: a}, points))
                self.assertIn(f"inputs that move are {m._input_label(index)} at 1/1", text)

    def test_series_first_mover_is_read_off_the_bare_column(self):
        a, _ = _single({(0.0, 45.0): MOVED1, (0.0, 195.0): MOVED3})
        self.assertEqual(a["first_mover_series"], {"r_src_ohm": 45.0, "inputs": [0]})
        a, _ = _single({(1e-10, 45.0): MOVED1})
        self.assertIsNone(a["first_mover_series"])

    def test_limit_section_names_the_pinned_input_and_describes_blind_direction(self):
        a, points = _single({(0.0, 45.0): MOVED1})
        text = "\n".join(m.pinned_input_limit_lines({points[0]: a}, points))
        self.assertIn("already at a code rail", text)
        self.assertIn("+0.78*V_REF", text)
        self.assertIn("Movement farther out of range is invisible", text)
        self.assertIn("`-0.78*V_REF` at 1/1 usable corners", text)

    def test_no_section_at_all_when_nothing_is_pinned(self):
        ideal = m.ideal_codes()
        a, points = _single({**{None: ideal},
                             **{(c, r): ideal for c, r in m.swept_grid([0.0], [0.0, 45.0])}},
                            c_values=(0.0,), r_values=(0.0, 45.0))
        self.assertEqual(m.pinned_input_limit_lines({points[0]: a}, points), [])

    def test_a_sweep_that_never_moves_says_so(self):
        a, points = _single({})
        text = "\n".join(m.pinned_input_limit_lines({points[0]: a}, points))
        self.assertIn("valid bare-drive captures (`c_bus = 0`) show no code changes", text)


# --------------------------------------------------------------------------
# Interpretation
# --------------------------------------------------------------------------
class TestInterpretation(unittest.TestCase):
    def test_says_nothing_when_no_corner_is_readable(self):
        points = m.ratified_points()
        text = "\n".join(m.interpretation_lines(m.analyze({}, points, GRID, 5.0), points,
                                                C_VALS, R_VALS, 5.0))
        self.assertIn("**Not readable.**", text)
        self.assertNotIn("EXTENDS", text)
        self.assertNotIn("NEITHER", text)

    def test_states_the_fixed_switch_the_unknowns_and_the_bound(self):
        a, points = _single({})
        text = "\n".join(m.interpretation_lines({points[0]: a}, points,
                                                [0.0, 1e-10, 1e-9], [0.0, 45.0, 195.0, 795.0], 5.0))
        self.assertIn("fixed at `5` Ohm on each pad for every swept row", text)
        self.assertIn("The published ceiling is `5` Ohm", text)
        self.assertIn("No value for the bus capacitance, the decoupling or the other projects' "
                      "loading is published", text)
        self.assertIn("no swept value is a claim about the bus", text)
        self.assertIn("`200` ns", text)
        self.assertIn("says nothing about a shared analog bus", text)
        self.assertIn("largest bus-side source impedance that passes at EVERY corner", text)

    def test_nothing_to_extend_when_the_bare_drive_passes_everywhere(self):
        a, points = _single({}, c_values=(0.0, 1e-10), r_values=(0.0, 45.0))
        text = "\n".join(m.interpretation_lines({points[0]: a}, points,
                                                [0.0, 1e-10], [0.0, 45.0], 5.0))
        self.assertIn("there is nothing for bus capacitance to extend", text)
        self.assertIn("joint bare-drive budget is right-censored at `45` Ohm", text)
        self.assertIn("NEITHER EXTENDS NOR BREAKS", text)
        self.assertIn("issue #874", text)

    def test_failed_timing_cannot_establish_a_sweep_limit_or_a_capacitance_effect(self):
        point = ("tt", 27.0, 1.8)
        points, c_values, r_values = [point], [0.0, 1e-10], [0.0, 45.0]
        grid = m.swept_grid(c_values, r_values)
        for readable_cap_at_zero in (False, True):
            with self.subTest(readable_cap_at_zero=readable_cap_at_zero):
                units = _units(points, {}, c_values=c_values, r_values=r_values)
                for c, r in grid:
                    if r == 45.0 or (c > 0 and not readable_cap_at_zero):
                        _hold_busy_low(units[(*point, 5.0, r, c)])
                a = m.analyze(units, points, grid, 5.0)
                effect = m.capacitance_effect(a, points, c_values, r_values, 0.0)
                self.assertEqual(effect["comparable"], int(readable_cap_at_zero))
                text = "\n".join(m.interpretation_lines(a, points, c_values, r_values, 5.0))
                self.assertNotIn("right-censored at", text)
                if readable_cap_at_zero:
                    self.assertIn("NEITHER EXTENDS NOR BREAKS the source-impedance "
                                  "tolerance in the readable comparisons", text)
                else:
                    self.assertEqual(text.count("effect of bus capacitance is undetermined"), 2)
                    self.assertNotIn("NEITHER EXTENDS NOR BREAKS", text)

    def test_rescue_and_break_verdicts(self):
        c_vals, r_vals = [0.0, 1e-10, 1e-9], [0.0, 45.0, 795.0]
        rescued, points = _single({
            (0.0, 795.0): MOVED3, (1e-10, 795.0): BASE, (1e-9, 795.0): BASE,
        }, c_values=tuple(c_vals), r_values=tuple(r_vals))
        text = "\n".join(m.interpretation_lines({points[0]: rescued}, points, c_vals, r_vals, 5.0))
        self.assertIn("**1** PASS at some swept `c_bus > 0` (the smallest rescuing capacitance being `100 pF`)", text)
        self.assertIn("EXTENDS the source-impedance tolerance beyond the bare series drive", text)
        self.assertIn("breaks no pair that drive passes", text)

        both, points = _single({
            (0.0, 795.0): MOVED3, (1e-9, 795.0): BASE, (1e-10, 45.0): MOVED3,
        }, c_values=tuple(c_vals), r_values=tuple(r_vals))
        text = "\n".join(m.interpretation_lines({points[0]: both}, points, c_vals, r_vals, 5.0))
        self.assertIn("BREAKS others it passes", text)
        self.assertIn("not monotone in `c_bus`", text)
        self.assertIn("changes grade twice", "\n".join(
            m.capacitance_effect_lines({points[0]: both}, points, c_vals, r_vals, None)))

        c_vals, r_vals = [0.0, 1e-10], [0.0, 45.0]
        broken, points = _single({(1e-10, 45.0): MOVED3}, c_values=c_vals, r_values=r_vals)
        text = "\n".join(m.interpretation_lines({points[0]: broken}, points, c_vals, r_vals, 5.0))
        self.assertIn("DOES NOT EXTEND the source-impedance tolerance", text)
        self.assertIn("BREAKS some pair that drive passes", text)
        self.assertNotIn("not monotone in `c_bus`", text)
        self.assertNotIn("not monotone in `c_bus`", "\n".join(
            m.capacitance_effect_lines({points[0]: broken}, points, c_vals, r_vals, None)))

        mixed, points = _single({(0.0, 0.0): MOVED3, (1e-10, 45.0): MOVED3},
                                c_values=c_vals, r_values=r_vals)
        text = "\n".join(m.interpretation_lines({points[0]: mixed}, points, c_vals, r_vals, 5.0))
        self.assertIn("BREAKS others it passes", text)
        self.assertNotIn("not monotone in `c_bus`", text)


# --------------------------------------------------------------------------
# Cross-check readers
# --------------------------------------------------------------------------
class TestSeriesDriveReference(unittest.TestCase):
    def test_reads_every_corner_and_rung_of_the_committed_record(self):
        ref = m.series_drive_reference()
        self.assertIsNotNone(ref)
        rec_id, rows = ref
        self.assertEqual((m.REFERENCE_DRIVE_RECORDS / "LATEST").read_text().strip(), f"{rec_id}.md")
        for point in m.ratified_points():
            table = rows[m.corners_mod.corner_id(*point)]
            self.assertEqual(sorted(table), [0.0, 5.0, 50.0, 200.0, 800.0, 3200.0])
            self.assertEqual(len(table[200.0]["codes"]), N_INPUTS)
            self.assertIsNone(table[0.0]["i_vrefp_a"])          # the `(*)` control
            self.assertGreater(abs(table[200.0]["i_vrefp_a"]), 0.0)
            self.assertLess(abs(table[200.0]["i_vrefp_a"]), 1e-3)

    def test_locates_columns_by_header_and_marks_the_starred_cell_unreadable(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "r.md").write_text(
                "# Record r\n\n| corner | R_ref (Ohm) | codes | delta vs control | "
                "max abs delta (LSB) | phase structure | avg i(VREFP) (uA) | "
                "avg i(VREFN) (uA) | status |\n|---|---|---|---|---|---|---|---|---|\n"
                "| `tt_27c_1.80v` | 0 (control) | 214, 383, 511, 641, 1023 | +0, +0 | 0 | ok | +460.329 (*) | +6.479 (*) | `pass` |\n"
                "| `tt_27c_1.80v` | 200 | 214, 383, 511, 641, 1023 | +0, +0 | 0 | ok | -6.493 | +6.481 | `pass` |\n\n"
                "## next\n\n| corner | other |\n|---|---|\n| `tt_27c_1.80v` | 1 |\n"
            )
            (d / "LATEST").write_text("r.md\n")
            rec_id, rows = m.series_drive_reference(d)
            self.assertEqual(rec_id, "r")
            self.assertEqual(sorted(rows["tt_27c_1.80v"]), [0.0, 200.0])
            self.assertIsNone(rows["tt_27c_1.80v"][0.0]["i_vrefp_a"])
            self.assertAlmostEqual(rows["tt_27c_1.80v"][200.0]["i_vrefp_a"], -6.493e-6)
            self.assertAlmostEqual(rows["tt_27c_1.80v"][200.0]["i_vrefn_a"], 6.481e-6)

    def test_incomplete_reference_rows_do_not_become_code_matches(self):
        point = ("tt", 27.0, 1.8)
        cid = "tt_27c_1.80v"
        points = [point]
        grid = [(0.0, 0.0), (0.0, 45.0)]
        record = m.REFERENCE_DRIVE_RECORDS / (m.REFERENCE_DRIVE_RECORDS / "LATEST").read_text().strip()
        original = record.read_text()
        reader = m.series_drive_reference
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0, 45.0])
        unit = _units(points, {}, c_values=[0.0], r_values=[0.0])[(*point, 5.0, 0.0, 0.0)]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "LATEST").write_text("r.md\n")
            for cell, replacement in (
                    (2, "n/a, 383, 511, 641, 1023"),
                    (2, "214, 383, 511, 641"),
                    (2, "214, 383, 511, 641, 1024"),
                    (5, "FAIL"),
                    (5, "n/a"),
                    (8, "`error`"),
                    (8, "`pass` ['timeout']")):
                with self.subTest(cell=cell, replacement=replacement):
                    lines = original.splitlines()
                    index = next(i for i, line in enumerate(lines)
                                 if line.startswith(f"| `{cid}` | 5 |"))
                    cells = lines[index].strip("|").split("|")
                    cells[cell] = f" {replacement} "
                    lines[index] = "|" + "|".join(cells) + "|"
                    (d / "r.md").write_text("\n".join(lines) + "\n")
                    rec_id, rows = reader(d)
                    self.assertEqual(rec_id, "r")
                    self.assertIn(5.0, rows[cid])
                    self.assertIsNone(rows[cid][5.0])
                    self.assertEqual(rows[cid][50.0]["codes"], BASE)
                    with mock.patch.object(m, "series_drive_reference", return_value=(rec_id, rows)):
                        text = "\n".join(m.series_drive_crosscheck_lines(
                            a, points, grid, 5.0, TestSeriesDriveCrossCheck.ENV))
                        self.assertIn("| `0` | `5` | 0 | 0 | none | n/a |", text)
                        self.assertIn("Over the 1 shared (corner, `r_src`) rows, **1 agree", text)
                        self.assertIn("Skipped 1 matching (corner, impedance)", text)
                        invalid = "\n".join(m.series_drive_crosscheck_lines(
                            a, points, [grid[0]], 5.0, TestSeriesDriveCrossCheck.ENV))
                        self.assertIn("No valid comparison", invalid)
                        absent = "\n".join(m.series_drive_crosscheck_lines(
                            a, points, [grid[0]], 4.0, TestSeriesDriveCrossCheck.ENV))
                        self.assertIn("No `c_bus = 0` row of this run has a counterpart", absent)
                        with mock.patch.object(m, "submit", return_value=({
                                (*point, 5.0, 0.0, 0.0): unit,
                        }, {}, {})), redirect_stdout(StringIO()) as out:
                            self.assertEqual(m.main(["--probe", "--probe-c-bus-f", "0",
                                                     "--probe-r-src-ohm", "0",
                                                     "--workdir", tmp]), 0)
                        self.assertIn("no valid comparison at R_ref = 5 Ohm", out.getvalue())
                        self.assertNotIn("MATCH", out.getvalue())

    def test_a_record_without_that_table_or_no_record_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.assertIsNone(m.series_drive_reference(d))
            (d / "LATEST").write_text("absent.md\n")
            self.assertIsNone(m.series_drive_reference(d))
            (d / "r.md").write_text("| corner | I(VREFP) (uA) |\n|---|---|\n| `tt` | 6.49 |\n")
            self.assertIsNone(m.series_drive_reference(d))


class TestRecordEnvironmentLine(unittest.TestCase):
    def test_reads_only_the_environment_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "r.md").write_text(
                "## Run\n\n- PDK: decoy\n\n## Environment\n\n- PDK: sky130A @ abc\n"
                "- ngspice: ngspice-47\n- design/sar_adc_top.spice sha256: `deadbeef`\n\n"
                "## Next\n\n- PDK: also-decoy\n")
            self.assertEqual(m.record_environment_line(d / "r.md", "PDK"), "sky130A @ abc")
            self.assertEqual(m.record_environment_line(d / "r.md", "design/sar_adc_top.spice sha256"), "`deadbeef`")
            self.assertIsNone(m.record_environment_line(d / "r.md", "absent"))


class TestSeriesDriveCrossCheck(unittest.TestCase):
    ENV = {"known": True, "pdk": "sky130A @ " + "f" * 40, "ngspice": "ngspice-47"}

    def _lines(self, codes_by_corner, currents=None):
        points = m.ratified_points()
        a = _analysis(points, codes_by_corner, c_values=[0.0], r_values=R_VALS, currents=currents)
        grid = m.swept_grid([0.0], R_VALS)
        return "\n".join(m.series_drive_crosscheck_lines(a, points, grid, 5.0, self.ENV))

    def test_the_bare_column_reproduces_the_record_row_for_row(self):
        """Build this run's `c_bus = 0` column FROM the #841 record at
        `R_ref = r_sw + r_src`: every row must then agree."""
        codes, currents = self._from_record()
        text = self._lines(codes, currents)
        self.assertIn(f"Over the {9 * 5} shared (corner, `r_src`) rows, **{9 * 5} agree on every input** and **0 do not**", text)
        self.assertIn("NOT controlled for PDK commit", text)
        self.assertIn("f" * 40, text)
        self.assertIn(m.series_drive_reference()[0], text)

    @staticmethod
    def _from_record():
        _rec_id, theirs = m.series_drive_reference()
        return ({cid: {(0.0, r_ref - 5.0): list(row["codes"]) for r_ref, row in table.items()
                       if r_ref >= 5.0} for cid, table in theirs.items()},
                {(cid, 0.0, r_ref - 5.0): row["i_vrefp_a"] for cid, table in theirs.items()
                 for r_ref, row in table.items() if r_ref >= 5.0})

    def test_a_disagreeing_row_is_listed_per_corner_and_input(self):
        mine, _cur = self._from_record()
        mine["tt_27c_1.80v"][(0.0, 195.0)][0] += 1
        text = self._lines(mine)
        self.assertIn("**44 agree on every input** and **1 does not**", text)
        self.assertIn("`tt_27c_1.80v` (`-0.78*V_REF`: 215 here, 214 there, +1 LSB)", text)

    def test_the_worst_current_difference_is_reported(self):
        mine, currents = self._from_record()
        self.assertIn("Worst absolute difference in `avg i(VREFP)`", self._lines(mine))
        self.assertIn("**0.000 uA**", self._lines(mine, currents))
        shifted = {key: value + 1e-7 for key, value in currents.items()}
        self.assertIn("**0.100 uA**", self._lines(mine, shifted))

    def test_zero_source_resistance_has_no_readable_current_comparison(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0])
        text = "\n".join(m.series_drive_crosscheck_lines(
            a, points, [(0.0, 0.0)], 5.0, self.ENV))
        self.assertRegex(text, r"\| `0` \| `5` \| 1 \| .* \| n/a \|")
        self.assertIn("of this run has none; see below): **n/a**.", text)
        self.assertNotIn("**0.000 uA**", text)

    def test_unknown_worker_environment_is_said_not_invented(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0, 45.0])
        text = "\n".join(m.series_drive_crosscheck_lines(
            a, points, [(0.0, 0.0), (0.0, 45.0)], 5.0,
            {"known": False, "pdk": "x", "ngspice": "y"}))
        self.assertIn("Uncontrolled difference not statable", text)


class TestControlVsIdealDriveSection(unittest.TestCase):
    def _analysis(self, control_by_corner):
        points = m.ratified_points()
        return _analysis(points, {cid: {None: codes} for cid, codes in control_by_corner.items()},
                         c_values=[0.0], r_values=[0.0, 45.0]), points

    def test_reports_the_whole_population_not_the_corner_that_matches(self):
        _rec_id, theirs = m.rdb.full_conversion_captured_codes()
        mine = {cid: list(codes) for cid, codes in theirs.items()}
        mine["sf_27c_1.80v"] = [theirs["sf_27c_1.80v"][0] + 1, *theirs["sf_27c_1.80v"][1:]]
        text = "\n".join(m.control_vs_ideal_drive_lines(*self._analysis(mine), [0.0]))
        self.assertIn("Over the 9 shared corners", text)
        self.assertIn("**8 agree on every input**", text)
        self.assertIn("**1 does not**", text)
        self.assertIn("`sf_27c_1.80v`", text)
        self.assertIn("+1 LSB", text)
        self.assertIn("What that bounds", text)
        self.assertIn("(corner, `c_bus`) columns the 0 LSB budget is ended by", text)
        self.assertIn("separates NEITHER", text)

    def test_full_agreement_states_it_without_a_caveat_paragraph(self):
        _rec_id, theirs = m.rdb.full_conversion_captured_codes()
        text = "\n".join(m.control_vs_ideal_drive_lines(
            *self._analysis({cid: list(c) for cid, c in theirs.items()}), [0.0]))
        self.assertIn("**9 agree on every input**", text)
        self.assertIn("**0 do not**", text)
        self.assertNotIn("What that bounds", text)

    def test_invalid_reference_phase_is_excluded_even_with_matching_codes(self):
        cid = "tt_27c_1.80v"
        saved = m.rdb.FULL_CONVERSION_RECORDS / "20261011-112119-188e94c.md"
        original = saved.read_text()
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "LATEST").write_text("r.md\n")
            (d / "r.md").write_text(original)
            _, codes = m.rdb.full_conversion_captured_codes(d)
            a, points = self._analysis(codes)
            # All nine saved reference verdicts are FAIL on code accuracy;
            # their capture timing is valid and all nine must be compared.
            valid = "\n".join(m.control_vs_ideal_drive_lines(a, points, [0.0], records_dir=d))
            self.assertIn("**9 agree on every input**", valid)
            for replacement in ("4/5", "4/4", "n/a"):
                with self.subTest(phase_count=replacement):
                    before = f"| `{cid}` | 3/5 | 5/5 |"
                    self.assertIn(before, original)
                    (d / "r.md").write_text(original.replace(
                        before, f"| `{cid}` | 3/5 | {replacement} |", 1))
                    _, reference = m.ideal_drive_reference(d)
                    self.assertIsNone(reference[cid])
                    self.assertEqual(reference["ss_27c_1.80v"], codes["ss_27c_1.80v"])
                    text = "\n".join(m.control_vs_ideal_drive_lines(a, points, [0.0], records_dir=d))
                    self.assertIn("Over the 8 shared corners with valid captures", text)
                    self.assertIn("**8 agree on every input**", text)
                    self.assertIn("**0 do not**", text)
                    self.assertIn("Skipped invalid ideal-drive reference captures", text)
                    self.assertIn(f"at `{cid}`.", text)
                    tt = [("tt", 27.0, 1.8)]
                    no_match = "\n".join(m.control_vs_ideal_drive_lines(a, tt, [0.0], records_dir=d))
                    self.assertIn("No valid comparison", no_match)
                    self.assertIn("Skipped invalid ideal-drive reference captures", no_match)
                    self.assertNotIn("agree on every input", no_match)

    def test_the_section_marks_the_control_current_and_names_the_record(self):
        a, points = self._analysis({})
        text = "\n".join(m.control_crosscheck_section(
            {p: a[p] for p in points}, points, [0.0],
            {"known": True, "pdk": provenance_fixture.PDK_LINE, "ngspice": "ngspice-46"}))
        self.assertIn("NOT a measurement", text)
        self.assertIn("No budget in this record depends on them", text)
        self.assertIn("sim/full-conversion-transient/records/", text)


# --------------------------------------------------------------------------
# Not-modelled section
# --------------------------------------------------------------------------
class TestNotModelled(unittest.TestCase):
    def test_names_every_thing_the_testbench_leaves_out(self):
        a, points = _single({})
        text = "\n".join(m.not_modelled_lines({points[0]: a}, points, 5.0,
                                              m.excluded_pairs(C_VALS, R_VALS)))
        for phrase in ("A fixed switch resistance", "Two RC networks, the same on both pads",
                       "inductance", "Nothing else on the net", "other project's switching",
                       "high-frequency behaviour of a shared bus", "Start-up and input sequence",
                       "no cycle-to-cycle convergence check",
                       "are NOT swept", "VCM` and the supplies stay ideal at the die",
                       "DC inputs", "One conversion rate", "zero-resistor floor",
                       "literal 0 F capacitor"):
            self.assertIn(phrase, text)
        self.assertIn("`r_src` = 795, 3195 Ohm at `c_bus` = 1 nF", text)
        self.assertIn("`r_src` = 45, 195, 795, 3195 Ohm at `c_bus` = 10 nF", text)

    def test_no_excluded_pairs_no_exclusion_sentence(self):
        a, points = _single({})
        text = "\n".join(m.not_modelled_lines({points[0]: a}, points, 5.0, []))
        self.assertNotIn("are NOT swept", text)


# --------------------------------------------------------------------------
# Record rendering (provenance stubbed into a temp directory)
# --------------------------------------------------------------------------
def _write_record(a, points, grid, c_values, r_values, excluded, tmp_dir, req=None, report=None,
                  r_sw=5.0):
    tag_dir = tmp_dir / "work" / "grid"
    tag_dir.mkdir(parents=True, exist_ok=True)
    if report is None:
        report = {"status": "pass", "corners": [],
                  "environment": {"remote": {
                      "job_id": "klt-sim-abc",
                      "worker_environment": {
                          "pdk": {"stamp_text": "open_pdks f6eeac7", "variant": "sky130A"},
                          "simulator": {"version_banner": "** ngspice-47 : Circuit level"},
                      },
                  }, "backend": {"resolved": "batch"}}}
    (tag_dir / "report.json").write_text(json.dumps(report))
    _units_, info = m.read_report(report)
    if req is None:
        _body, meas, tran = m.split_fragment(FRAGMENT)
        req = m.build_request("tb.spice", points, grid, r_sw, meas, tran)
    (tag_dir / "request.json").write_text(json.dumps(req))
    (tag_dir / "tb.spice").write_text(m.build_body(DUT, FRAGMENT))
    with provenance_fixture.fake_provenance(m, tmp_dir / "experiment"):
        path = m.write_record(a, points, grid, r_sw, c_values, r_values, excluded, info, req,
                              tmp_dir / "work", supersedes="(none)")
    return path


class TestWriteRecord(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.before = sorted(p.name for p in m.EXPERIMENT_DIR.iterdir()) \
            if m.EXPERIMENT_DIR.exists() else []

    def test_renders_every_section_and_writes_nothing_under_the_real_experiment(self):
        points = m.ratified_points()
        a = _analysis(points, {"tt_27c_1.80v": {(0.0, 795.0): MOVED1, (1e-10, 795.0): BASE}})
        path = _write_record(a, points, GRID, C_VALS, R_VALS,
                             m.excluded_pairs(C_VALS, R_VALS), self.tmp)
        text = path.read_text()
        for heading in (
            "## Tolerable bus-side source impedance per corner and swept bus capacitance",
            "### 0 LSB tier", "### 1 LSB tier",
            "## Captured codes and movement from the control, per corner and swept point",
            "## Does bus capacitance change what the source impedance tolerates?",
            "## Cross-checks against `sim/reference-drive-budget/records/",
            "## The control rows against the ideal-drive record",
            "## Is the shared-analog-bus reference drive inside the tolerance?",
            "## What this testbench does not model", "## Run", "## Environment",
        ):
            self.assertIn(heading, text)
        self.assertIn(f"Written by `{m.RUNNER_REL}`", text)
        self.assertIn("- **Supersedes**: (none)", text)
        self.assertIn(f"{9 * (1 + len(GRID))} simulation units in one `klt sim` request", text)
        self.assertIn("- **Issue**: #836", text)
        self.assertIn("no route of Section 7 Item 11 is chosen and no exception is filed", text)
        # one table row per simulated unit
        self.assertEqual(text.count("| `tt_27c_1.80v` | control |"), 1)
        self.assertEqual(text.count("| `tt_27c_1.80v` | swept |"), len(GRID))
        self.assertIn("| `tt_27c_1.80v` | swept | 0 F | 795 | 5 | 0 |", text)
        self.assertIn("(*)", text)
        self.assertEqual(path.name, f"{provenance_fixture.RECORD_ID}.md")
        self.assertTrue((self.tmp / "experiment" / "corners" / provenance_fixture.RECORD_ID
                         / "report.json").is_file())
        self.assertEqual((self.tmp / "experiment" / "records" / "LATEST").read_text().strip(),
                         f"{provenance_fixture.RECORD_ID}.md")
        after = sorted(p.name for p in m.EXPERIMENT_DIR.iterdir()) if m.EXPERIMENT_DIR.exists() else []
        self.assertEqual(after, self.before)

    def test_the_capacitance_effect_table_counts_rescues_per_tier(self):
        points = m.ratified_points()
        a = _analysis(points, {"tt_27c_1.80v": {(0.0, 795.0): MOVED1, (1e-10, 795.0): BASE}})
        path = _write_record(a, points, GRID, C_VALS, R_VALS,
                             m.excluded_pairs(C_VALS, R_VALS), self.tmp)
        text = path.read_text()
        self.assertIn("| 0 LSB | 1 | 1 | 44 | 0 | 0 | 117 |", text)
        self.assertIn("**0 LSB tier, rescued.** `tt_27c_1.80v` at `795` Ohm by `10 pF`", text)
        self.assertIn("| 1 LSB | 0 | 0 | 45 | 0 | 0 | 117 |", text)
        self.assertNotIn("tier, broken.", text)

    def test_failed_record_write_preserves_latest(self):
        records = self.tmp / "experiment" / "records"
        records.mkdir(parents=True)
        previous = records / "previous.md"
        previous.write_text("A usable record\n")
        m.evidence.write_latest_pointer(records.parent, previous.stem)
        points = [("tt", 27.0, 1.8)]
        grid = [(0.0, 0.0)]
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0])
        with mock.patch.object(m.evidence, "close_record", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                _write_record(a, points, grid, [0.0], [0.0], [], self.tmp)
        self.assertEqual(m._latest_record(records), previous)
        self.assertEqual(previous.read_text(), "A usable record\n")
        self.assertFalse((records / f"{provenance_fixture.RECORD_ID}.md").exists())

    def test_the_selected_switch_and_published_ceiling_are_reported_separately(self):
        points = [("tt", 27.0, 1.8)]
        c_values, r_values = [0.0], [0.0]
        a = _analysis(points, {}, c_values=c_values, r_values=r_values, r_sw=2.0)
        path = _write_record(a, points, [(0.0, 0.0)], c_values, r_values, [], self.tmp,
                             r_sw=2.0)
        text = path.read_text()
        self.assertIn("the swept rows use `r_sw` = 2 Ohm on each pad. "
                      "The published ceiling is 5 Ohm", text)
        self.assertIn("The switch is fixed at `2` Ohm on each pad for every swept row. "
                      "The published ceiling is `5` Ohm", text)
        self.assertIn("The swept rows use `r_sw = 2 Ohm` on each pad. "
                      "The published ceiling is `5 Ohm`", text)

    def test_the_record_names_the_pairs_it_did_not_sweep(self):
        points = [("tt", 27.0, 1.8)]
        grid = m.swept_grid(C_VALS, R_VALS)
        a = _analysis(points, {})
        path = _write_record(a, points, grid, C_VALS, R_VALS,
                             m.excluded_pairs(C_VALS, R_VALS), self.tmp)
        self.assertIn("Not swept: `r_src` = 3195 Ohm at `c_bus` = 100 pF; "
                      "`r_src` = 795, 3195 Ohm at `c_bus` = 1 nF; "
                      "`r_src` = 45, 195, 795, 3195 Ohm at `c_bus` = 10 nF.", path.read_text())

    def test_a_missing_klt_client_cannot_abort_rendering(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {})
        bare = self.tmp / "bare-path"
        bare.mkdir()
        git = shutil.which("git")
        (bare / "git").symlink_to(git)
        with mock.patch.dict(os.environ, {"PATH": str(bare)}):
            path = _write_record(a, points, GRID, C_VALS, R_VALS,
                                 m.excluded_pairs(C_VALS, R_VALS), self.tmp)
        self.assertIn("- klt: (klt --version unavailable)", path.read_text())


class TestRerenderOfCommittedRecord(unittest.TestCase):
    """The committed record must be reproducible from its own committed
    `report.json`: every decoded section re-renders byte-for-byte. Provenance
    is stubbed into a temp dir, so nothing under sim/shared-bus-reference-drive/
    is written."""

    SAVED_RECORD_ID = "20261219-213927-64744b17"

    @staticmethod
    def _section(text: str, heading: str) -> str:
        marker = f"## {heading}\n"
        start = text.index(marker)
        rest = text[start + len(marker):]
        end = rest.find("\n## ")
        return marker + (rest if end == -1 else rest[:end])

    def test_saved_report_renders_the_committed_record_section_for_section(self):
        saved_dir = m.EXPERIMENT_DIR / "corners" / self.SAVED_RECORD_ID
        committed_md = (m.EXPERIMENT_DIR / "records" / f"{self.SAVED_RECORD_ID}.md").read_text()
        report = json.loads((saved_dir / "report.json").read_text())
        req = json.loads((saved_dir / "request.json").read_text())
        points = m.ratified_points()
        grid, excluded, r_sw = m.check_grid(list(m.DEFAULT_C_BUS_F), list(m.DEFAULT_R_SRC_OHM),
                                            m.DEFAULT_R_SW_OHM)
        self.assertEqual(grid, GRID)
        units, _info = m.read_report(report)
        self.assertEqual(len(units), 171)
        a = m.analyze(units, points, grid, r_sw)
        self.assertTrue(all(a[p]["complete"] for p in points))

        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = _write_record(a, points, grid, C_VALS, R_VALS, excluded, tmp, req=req,
                             report=report)
        rendered = path.read_text()
        for heading in (
            "Tolerable bus-side source impedance per corner and swept bus capacitance",
            "Captured codes and movement from the control, per corner and swept point",
            "Does bus capacitance change what the source impedance tolerates?",
            "Is the shared-analog-bus reference drive inside the tolerance?",
            "What this testbench does not model",
        ):
            with self.subTest(heading=heading):
                self.assertEqual(self._section(rendered, heading),
                                 self._section(committed_md, heading))
        # The Run section's job table is the worker's own; only its closing
        # "uncontrolled difference" sentence depends on the stubbed provenance.
        jobs = [ln for ln in self._section(committed_md, "Run").splitlines()
                if ln.startswith("| `klt-sim-")]
        self.assertEqual(len(jobs), 35)
        for ln in jobs:
            self.assertIn(ln, self._section(rendered, "Run"))
        # the worker's own metadata, not the stub's, reaches the Environment block
        self.assertIn("- PDK: sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7", rendered)
        self.assertIn("- ngspice: ngspice-47", rendered)
        self.assertIn("| `0.10.0` |", rendered)

    def test_the_committed_record_states_the_run_it_was(self):
        committed_md = (m.EXPERIMENT_DIR / "records" / f"{self.SAVED_RECORD_ID}.md").read_text()
        self.assertIn("171 simulation units in one `klt sim` request", committed_md)
        self.assertIn("- **Corners**: 9/9 complete at every swept point", committed_md)
        self.assertIn("- **Overall**: COMPLETE", committed_md)
        self.assertIn("sharded into 35 batch job(s)", committed_md)
        self.assertIn(f"Written by `{m.RUNNER_REL}`", committed_md)


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------
class TestFormatting(unittest.TestCase):
    def test_farad_and_ohm_and_ns(self):
        self.assertEqual([m._farad(c) for c in C_VALS], ["0 F", "10 pF", "100 pF", "1 nF", "10 nF"])
        self.assertEqual(m._farad(1.5e-9), "1.5 nF")
        self.assertEqual(m._farad(2e-6), "2 uF")
        self.assertEqual(m._ohm(3195.0), "3195")
        self.assertEqual(m._ns(200e-9), "200")
        self.assertEqual(m._ns(19.5e-9), "19.5")
        self.assertEqual(m._ua(None), "n/a")
        self.assertEqual(m._ua(-6.49e-6), "-6.490")


# --------------------------------------------------------------------------
# The source current is readable only where r_src > 0
# --------------------------------------------------------------------------
class TestCurrentReadability(unittest.TestCase):
    def test_every_r_src_zero_row_has_an_unreadable_current_control_included(self):
        a, _ = _single({})
        self.assertFalse(m._current_is_readable(a["control"]))
        for c, r in m.swept_grid([0.0, 1e-10], [0.0, 45.0]):
            self.assertEqual(m._current_is_readable(m.row_at(a, c, r)), r != 0.0, (c, r))

    def test_the_row_table_marks_every_r_src_zero_row(self):
        a, points = _single({})
        table = "\n".join(m.row_table({points[0]: a}, points))
        swept_rows = [ln for ln in table.splitlines() if "| swept |" in ln]
        marked = [ln for ln in swept_rows if "(*)" in ln]
        # one switch-alone row per column (0 F, 100 pF, 1 nF), two cells each
        self.assertEqual(len(marked), 3)
        for ln in swept_rows:
            self.assertEqual("(*)" in ln, ln.split(" | ")[3] == "0", ln)
        self.assertEqual(sum(ln.count("(*)") for ln in table.splitlines()
                             if "| control |" in ln), 2)

    def test_the_cross_check_compares_currents_only_where_this_run_has_one(self):
        """A wild current on an `r_src = 0` row is the ill-conditioned floor,
        not a disagreement with the #841 record."""
        _rec_id, theirs = m.series_drive_reference()
        mine = {cid: {(0.0, r_ref - 5.0): list(row["codes"]) for r_ref, row in table.items()
                      if r_ref >= 5.0} for cid, table in theirs.items()}
        currents = {(cid, 0.0, r_ref - 5.0): row["i_vrefp_a"] for cid, table in theirs.items()
                    for r_ref, row in table.items() if r_ref >= 5.0}
        wild = {**currents, **{key: -224.111e-6 for key in currents if key[2] == 0.0}}
        points = m.ratified_points()
        grid = [(0.0, r) for r in R_VALS]
        texts = []
        for cur in (currents, wild):
            a = _analysis(points, mine, c_values=[0.0], r_values=R_VALS, currents=cur)
            texts.append("\n".join(m.series_drive_crosscheck_lines(a, points, grid, 5.0, TestSeriesDriveCrossCheck.ENV)))
        self.assertIn("**0.000 uA**", texts[0])
        self.assertIn("**0.000 uA**", texts[1])
        self.assertIn("| `0` | `5` | 9 | 9 | none | n/a |", texts[1])
        self.assertNotIn("224", texts[1])


# --------------------------------------------------------------------------
# The every-corner map and its summary
# --------------------------------------------------------------------------
class TestEveryCornerSummary(unittest.TestCase):
    def test_no_verified_pass_with_unknown_rungs_is_not_a_failed_column(self):
        point = ("tt", 27.0, 1.8)
        points, c_values, r_values = [point], [0.0, 1e-10], [0.0, 45.0]
        for all_missing in (True, False):
            with self.subTest(all_missing=all_missing):
                drop = [(*point, 1e-10, r) for r in (r_values if all_missing else [45.0])]
                a = _analysis(points, {"tt_27c_1.80v": {(1e-10, 0.0): MOVED3}},
                              c_values=c_values, r_values=r_values, drop=drop)
                for tier in m.TIER_LSB:
                    per_corner = m.column_budget(a[point], 1e-10, tier)
                    joint = m.worst_corner_budget(a, points, 1e-10, tier)
                    self.assertIsNone(per_corner["r_src_ohm"])
                    self.assertEqual(per_corner["unknown_rungs"], {r for *_point, _c, r in drop})
                    self.assertEqual(joint["unknown_rungs"], per_corner["unknown_rungs"])
                    self.assertEqual(joint["failed_rungs"], set() if all_missing else {0.0})
                tables = "\n".join(m.budget_tables(a, points, c_values, 5.0))
                self.assertEqual(
                    tables.count("| `tt_27c_1.80v` | yes | 45 Ohm (right-censored) | unknown |"), 2)
                limit = "unknown" if all_missing else "every usable corner"
                joint_table = "\n".join(m.worst_corner_table(a, points, c_values))
                self.assertIn(f"| `100 pF` | unknown | unknown | {limit} | {limit} |", joint_table)
                text = "\n".join(m._every_corner_summary(a, points, c_values))
                self.assertIn("no joint pass was verified at `100 pF`", text)
                self.assertNotIn("no swept `r_src` passes jointly at `100 pF`", text)

    def test_names_the_binding_corners_and_says_no_capacitance_raises_the_budget(self):
        points = [("tt", 27.0, 1.8), ("sf", 27.0, 1.8)]
        a = _analysis(points, {"sf_27c_1.80v": {(0.0, 45.0): MOVED1, (1e-10, 45.0): MOVED1}},
                      c_values=[0.0, 1e-10], r_values=[0.0, 45.0])
        bullets = m._every_corner_summary(a, points, [0.0, 1e-10])
        text = bullets[0]
        self.assertTrue(text.startswith("- 0 LSB tier, at every corner:"))
        self.assertIn("the largest passing `r_src` is `0` Ohm with no bus capacitance and "
                      "`0` Ohm at `100 pF`.", text)
        self.assertIn("No swept bus capacitance raises it.", text)
        self.assertIn("no swept bus capacitance lets a source impedance above zero hold "
                      "the tier at every corner behind the switch", text)
        self.assertIn("limiting the next rung in each uncensored column with a joint pass "
                      "include `sf_27c_1.80v`", text)
        self.assertNotIn("`tt_27c_1.80v`", text)

    def test_a_raising_capacitance_is_named_and_a_capped_column_is_not_a_lowering(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {"tt_27c_1.80v": {(0.0, 195.0): MOVED1, (1e-9, 195.0): MOVED1}},
                      c_values=[0.0, 1e-10, 1e-9, 1e-8], r_values=[0.0, 45.0, 195.0])
        text = m._every_corner_summary(a, points, [0.0, 1e-10, 1e-9, 1e-8])[0]
        self.assertIn("It is raised, to `195` Ohm at `100 pF`.", text)
        self.assertIn("only `r_src` up to `0` Ohm is swept (the time-constant bound), so "
                      "that column states nothing above it", text)
        self.assertNotIn("LOWERED", text)

    def test_a_lowering_is_reported_when_the_higher_rung_was_swept(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {"tt_27c_1.80v": {(1e-10, 195.0): MOVED3, (1e-10, 795.0): MOVED3}},
                      c_values=[0.0, 1e-10], r_values=[0.0, 195.0, 795.0])
        text = "\n".join(m._every_corner_summary(a, points, [0.0, 1e-10]))
        self.assertIn("It is LOWERED, to `0` Ohm at `100 pF`", text)

    def test_a_capped_column_can_have_a_failing_top_rung_below_the_bare_budget(self):
        points = [("tt", 27.0, 1.8)]
        a = _analysis(points, {"tt_27c_1.80v": {(1e-9, 195.0): MOVED3}},
                      c_values=[0.0, 1e-9], r_values=[0.0, 195.0, 795.0])
        text = m._every_corner_summary(a, points, [0.0, 1e-9])[0]
        self.assertIn("only `r_src` up to `195` Ohm is swept", text)
        self.assertNotIn("LOWERED", text)

    def test_missing_higher_rung_cannot_raise_or_lower_joint_budget(self):
        point = ("tt", 27.0, 1.8)
        points, c_values, r_values = [point], [0.0, 1e-10], [0.0, 45.0]
        grid = m.swept_grid(c_values, r_values)
        for missing_c in c_values:
            for invalidate_timing in (False, True):
                with self.subTest(missing_c=missing_c, invalidate_timing=invalidate_timing):
                    units = _units(points, {}, c_values=c_values, r_values=r_values)
                    key = (*point, 5.0, 45.0, missing_c)
                    if invalidate_timing:
                        _hold_busy_low(units[key])
                    else:
                        del units[key]
                    a = m.analyze(units, points, grid, 5.0)
                    for tier in m.TIER_LSB:
                        missing = m.worst_corner_budget(a, points, missing_c, tier)
                        other_c = next(c for c in c_values if c != missing_c)
                        other = m.worst_corner_budget(a, points, other_c, tier)
                        self.assertEqual(missing["r_src_ohm"], 0.0)
                        self.assertEqual(missing["unknown_rungs"], {45.0})
                        self.assertEqual(missing["failed_rungs"], set())
                        self.assertEqual(other["r_src_ohm"], 45.0)
                    text = "\n".join(m.interpretation_lines(a, points, c_values, r_values, 5.0))
                    self.assertIn("joint comparison unavailable at `100 pF`, `r_src` = `45` Ohm", text)
                    self.assertNotIn("It is raised", text)
                    self.assertNotIn("LOWERED", text)
                    self.assertNotIn("No swept bus capacitance raises it", text)
                    self.assertIn("NEITHER EXTENDS NOR BREAKS", text)

    def test_a_measured_failure_establishes_joint_failure_even_with_another_missing_corner(self):
        points = [("tt", 27.0, 1.8), ("ss", 27.0, 1.8)]
        a = _analysis(points, {"tt_27c_1.80v": {(0.0, 45.0): MOVED3}},
                      c_values=[0.0, 1e-10], r_values=[0.0, 45.0],
                      drop=[(*points[1], 0.0, 45.0)])
        bare = m.worst_corner_budget(a, points, 0.0, 1.0)
        self.assertEqual(bare["failed_rungs"], {45.0})
        self.assertEqual(bare["unknown_rungs"], set())
        text = "\n".join(m._every_corner_summary(a, points, [0.0, 1e-10]))
        self.assertIn("It is raised, to `45` Ohm at `100 pF`.", text)

    def test_a_top_rung_on_an_unfiltered_ladder_is_not_rc_limited(self):
        c_values, r_values = [0.0, 1e-10], [0.0, 45.0]
        a, points = _single({}, c_values=c_values, r_values=r_values)
        self.assertEqual(m.excluded_pairs(c_values, r_values), [])
        text = "\n".join(m._every_corner_summary({points[0]: a}, points, c_values))
        self.assertIn("both columns pass the selected ladder's top rung, `45` Ohm", text)
        self.assertNotIn("time-constant bound", text)

    def test_the_worst_corner_table_has_a_set_by_column(self):
        points = [("tt", 27.0, 1.8), ("sf", 27.0, 1.8)]
        a = _analysis(points, {"sf_27c_1.80v": {(0.0, 45.0): MOVED1}},
                      c_values=[0.0], r_values=[0.0, 45.0])
        text = "\n".join(m.worst_corner_table(a, points, [0.0]))
        self.assertIn("| set by (0 LSB tier) |", text)
        self.assertIn("| `0 F` | 0 Ohm | 45 Ohm (right-censored) | `sf_27c_1.80v` |", text)
        a = _analysis(points, {}, c_values=[0.0], r_values=[0.0, 45.0])
        text = "\n".join(m.worst_corner_table(a, points, [0.0]))
        self.assertIn("| `0 F` | 45 Ohm (right-censored) | 45 Ohm (right-censored) | "
                      "sweep limit | sweep limit |", text)
        w = m.worst_corner_budget(a, points, 0.0, 0.0)
        self.assertEqual(w["set_by"], [])


if __name__ == "__main__":
    unittest.main()
