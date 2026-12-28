"""PDK-free tests for the digital-partition characterization tooling (issue #619).

No ngspice, no PDK, no network: bracket search, grading, power arithmetic,
deck/request construction, report parsing, area derivation and the freshness /
checklist predicates are all exercised against synthetic fixtures and the
committed repo artifacts."""

from __future__ import annotations

import builtins
import contextlib
import hashlib
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
REPO = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "digital-partition"))

from harness import corners as corners_mod, klt_sim  # noqa: E402
import provenance_fixture  # noqa: E402
from report import generate  # noqa: E402
import digital_area as da  # noqa: E402
import digital_char as dc  # noqa: E402
import digital_report as dr  # noqa: E402
import run_digital_partition as rdp  # noqa: E402

CORNERS = [
    "tt_27c_1.80v", "ss_27c_1.80v", "ff_27c_1.80v", "sf_27c_1.80v", "fs_27c_1.80v",
    "tt_-40c_1.80v", "tt_125c_1.80v", "tt_27c_1.62v", "tt_27c_1.98v",
]


def perfect_values(codes=dc.CODES):
    return {c.name: c.expected for c in dc.expected_checks(codes)}


class TestGrid(unittest.TestCase):
    def test_base_and_octaves(self):
        self.assertEqual(dc.freq_mhz(0), 12.0)
        self.assertAlmostEqual(dc.freq_mhz(8), 24.0)
        self.assertAlmostEqual(dc.freq_mhz(dc.CEILING_INDEX), 12.0 * 128)
        self.assertAlmostEqual(dc.tolerance_pct(), 9.05, places=1)


class TestCornerSearch(unittest.TestCase):
    def drive(self, fmax_idx, ceiling=dc.CEILING_INDEX):
        s = dc.CornerSearch("c", ceiling)
        order = []
        while not s.done():
            i = s.next_index()
            order.append(i)
            s.record(i, i <= fmax_idx)
        return s, order

    def test_bracket_found_adjacent(self):
        s, order = self.drive(27)
        r = s.result()
        self.assertEqual(r["state"], dc.STATE_BRACKET)
        self.assertEqual(r["f_pass_mhz"], dc.freq_mhz(27))
        self.assertEqual(r["f_fail_mhz"], dc.freq_mhz(28))
        self.assertEqual(order[:4], [0, 8, 16, 24])
        self.assertEqual(order[4], 32)  # first coarse fail
        self.assertLess(len(order), 12)  # coarse ladder + <=3 bisection probes

    def test_exact_octave_boundary(self):
        s, _ = self.drive(16)
        r = s.result()
        self.assertEqual((r["f_pass_mhz"], r["f_fail_mhz"]), (dc.freq_mhz(16), dc.freq_mhz(17)))

    def test_never_fails_is_censored_lower_bound(self):
        s, order = self.drive(10**6)
        r = s.result()
        self.assertEqual(r["state"], dc.STATE_CENSORED)
        self.assertIsNone(r["f_fail_mhz"])
        self.assertEqual(r["f_pass_mhz"], dc.freq_mhz(dc.CEILING_INDEX))
        self.assertEqual(order[-1], dc.CEILING_INDEX)

    def test_fails_at_floor(self):
        s, order = self.drive(-1)
        self.assertEqual(order, [0])
        self.assertEqual(s.result()["state"], dc.STATE_FLOOR_FAIL)
        self.assertIsNone(s.result()["f_pass_mhz"])

    def test_invalid_probe_freezes_as_inconclusive(self):
        s = dc.CornerSearch("c")
        s.record(0, True)
        s.record(8, None)
        self.assertEqual(s.state(), dc.STATE_INVALID)
        self.assertIsNone(s.next_index())

    def test_non_monotone_flagged(self):
        s = dc.CornerSearch("c")
        for i, ok in ((0, True), (8, False), (4, True), (6, False), (5, True)):
            s.record(i, ok)
        # a later (higher) pass than the lowest fail is flagged
        s2 = dc.CornerSearch("c")
        for i, ok in ((0, True), (8, True), (16, False), (20, True)):
            s2.record(i, ok)
        self.assertTrue(s2.non_monotone())
        self.assertFalse(s.non_monotone())

    def test_double_observation_rejected(self):
        s = dc.CornerSearch("c")
        s.record(0, True)
        with self.assertRaises(ValueError):
            s.record(0, True)

    def test_plan_round_groups_shared_frequencies(self):
        a, b, c = (dc.CornerSearch(n) for n in "abc")
        a.record(0, True)
        b.record(0, True)
        c.record(0, True)
        c.record(8, False)
        plan = dc.plan_round([a, b, c])
        self.assertEqual(plan, {4: ["c"], 8: ["a", "b"]})

    def test_run_search_with_synthetic_fmax(self):
        fmax = {cid: 14 + 3 * i for i, cid in enumerate(CORNERS)}
        calls = []

        def submit(f, cids):
            calls.append((f, list(cids)))
            out = {}
            for cid in cids:
                idx = round(8 * math.log2(f / dc.F_BASE_MHZ))
                vals = perfect_values() if idx <= fmax[cid] else {k: 0.0 for k in perfect_values()}
                out[cid] = dc.UnitResult(cid, "pass", vals, [])
            return out, {"remote": {"job_id": "x"}, "status": "pass"}

        searches, log, units = dc.run_search(CORNERS, submit, max_workers=2)
        for cid, s in searches.items():
            r = s.result()
            self.assertEqual(r["state"], dc.STATE_BRACKET, cid)
            self.assertEqual(r["f_pass_mhz"], dc.freq_mhz(fmax[cid]))
        self.assertEqual(len(log), len(calls))
        # the first request covers every corner at the floor frequency
        self.assertEqual(calls[0][0], 12.0)
        self.assertEqual(sorted(calls[0][1]), sorted(CORNERS))
        # frequencies are shared: far fewer requests than corner-probes
        self.assertLess(len(calls), sum(len(s.obs) for s in searches.values()))
        self.assertIn(0, units["tt_27c_1.80v"])

    def test_all_invalid_request_stops_campaign(self):
        def submit(f, cids):
            return ({c: dc.UnitResult(c, "error", {}, ["batch_job_failed"], ["runner version skew"])
                     for c in cids}, {"status": "error"})

        with self.assertRaises(dc.InfrastructureError) as ctx:
            dc.run_search(CORNERS, submit)
        self.assertIn("runner version skew", str(ctx.exception))


class TestGrading(unittest.TestCase):
    def test_perfect_values_pass(self):
        g = dc.grade_values(perfect_values())
        self.assertTrue(g.passed)
        self.assertEqual(g.n_checks, len(dc.expected_checks()))

    def test_wrong_phase_fails(self):
        v = perfect_values()
        v["pc_c2_j5"] += 1.0
        g = dc.grade_values(v)
        self.assertIs(g.passed, False)
        self.assertTrue(any("pc_c2_j5" in f for f in g.failures))

    def test_wrong_bit_capture_fails(self):
        v = perfect_values()
        v["dout_c3"] -= 1.0
        self.assertIs(dc.grade_values(v).passed, False)

    def test_wrong_recode_and_sel_fail(self):
        for name in ("adc_c1", "seln_c0", "selp_c0"):
            v = perfect_values()
            v[name] += 2.0
            self.assertIs(dc.grade_values(v).passed, False, name)

    def test_wrong_control_output_fails(self):
        v = perfect_values()
        v["ctl_c0_j3"] = 5.0
        self.assertIs(dc.grade_values(v).passed, False)

    def test_missing_measurement_is_invalid_not_pass(self):
        v = perfect_values()
        del v["pc_c0_j0"]
        g = dc.grade_values(v)
        self.assertIsNone(g.passed)
        self.assertEqual(g.invalid, ["pc_c0_j0"])

    def test_nonfinite_measurement_is_invalid(self):
        for bad in (float("nan"), float("inf"), None, "x", True):
            v = perfect_values()
            v["dout_c0"] = bad
            self.assertIsNone(dc.grade_values(v).passed, repr(bad))

    def test_definite_failure_beats_a_missing_value(self):
        v = perfect_values()
        del v["pc_c0_j0"]
        v["dout_c1"] = 0.0
        self.assertIs(dc.grade_values(v).passed, False)

    def test_all_zero_values_fail(self):
        self.assertIs(dc.grade_values({k: 0.0 for k in perfect_values()}).passed, False)

    def test_grade_unit_error_status_is_invalid(self):
        u = dc.UnitResult("c", "error", perfect_values(), ["singular_matrix"])
        self.assertIsNone(dc.grade_unit(u).passed)
        self.assertIsNone(dc.grade_unit(None).passed)
        self.assertTrue(dc.grade_unit(dc.UnitResult("c", "pass", perfect_values(), [])).passed)

    def test_negative_control(self):
        fail = dc.ProbeGrade(False, ["x"], [], 1)
        ok = dc.ProbeGrade(True, [], [], 1)
        inv = dc.ProbeGrade(None, [], ["x"], 1)
        self.assertTrue(dc.negative_control_ok({"a": fail, "b": fail}))
        self.assertFalse(dc.negative_control_ok({"a": fail, "b": ok}))
        self.assertFalse(dc.negative_control_ok({"a": fail, "b": inv}))
        self.assertFalse(dc.negative_control_ok({}))


class TestExpectations(unittest.TestCase):
    def setUp(self):
        self.by = {c.name: c for c in dc.expected_checks()}

    def test_check_count(self):
        self.assertEqual(len(self.by), 2 + len(dc.CODES) * (2 * 12 + 4))

    def test_phase_sequence_one_hot(self):
        self.assertEqual(self.by["pc_rst"].expected, 1)
        self.assertEqual(self.by["pc_c0_j0"].expected, 2)      # ph_b9
        self.assertEqual(self.by["pc_c0_j10"].expected, 2048)  # ph_eoc
        self.assertEqual(self.by["pc_c0_j11"].expected, 1)     # restart: ph_sample
        self.assertEqual(self.by["pc_c3_j0"].expected, 2)      # auto-restart on every conversion

    def test_control_outputs(self):
        self.assertEqual(self.by["ctl_rst"].expected, 4)
        self.assertEqual(self.by["ctl_c0_j0"].expected, 5)   # BUSY, HALF_LSB_EN off (PH_B9)
        self.assertEqual(self.by["ctl_c0_j5"].expected, 3)
        self.assertEqual(self.by["ctl_c0_j11"].expected, 4)

    def test_recode_expectations(self):
        # 811 = 0b1100101011 : b9=1, low bits 100101011
        self.assertEqual(self.by["dout_c0"].expected, 811)
        self.assertEqual(self.by["selp_c0"].expected, 0b100101011)
        self.assertEqual(self.by["seln_c0"].expected, 0)
        self.assertEqual(self.by["adc_c0"].expected, 0b100101011)
        # 212 = 0b0011010100 : b9=0 ; ADCOUT_i = DOUT_i XNOR DOUT9 = NOT bit
        self.assertEqual(self.by["seln_c1"].expected, 0b011010100)
        self.assertEqual(self.by["selp_c1"].expected, 0)
        self.assertEqual(self.by["adc_c1"].expected, 0b100101011)

    def test_sample_times_precede_next_edge(self):
        f = 12.0
        for c in self.by.values():
            k, off = c.t_s_per_period
            self.assertLess(off, 1.0)
            self.assertGreater(dc.check_time_s(c, f), dc.edge_start_s(k, f))
        # reset checks happen before RST_B release
        rel = dc.RST_RELEASE_T * dc.period_s(f)
        self.assertLess(dc.check_time_s(self.by["pc_rst"], f), rel)

    def test_comp_events_follow_comp_eff_polarity(self):
        ev = dc.comp_events()
        by_edge = {k: lv for k, _d, lv in ev}
        # code 811 (b9=1): driven level == target bit; first bit (b9)=1
        self.assertEqual(by_edge[dc.edge_index(0, 0)], 1)
        self.assertEqual(by_edge[dc.edge_index(0, 1)], 1)  # b8 of 811
        self.assertEqual(by_edge[dc.edge_index(0, 2)], 0)  # b7
        # code 212 (b9=0): bits 8..0 are driven INVERTED
        self.assertEqual(by_edge[dc.edge_index(1, 0)], 0)  # b9 direct
        self.assertEqual(by_edge[dc.edge_index(1, 2)], 0)  # b7 target 1 -> driven 0

    def test_pwl_is_monotone_and_deduplicated(self):
        pts = dc.pwl_points(dc.comp_events(), 12.0, dc.t_stop_s(12.0))
        times = [t for t, _ in pts]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(times), len(set(times)))

    def test_power_windows_are_whole_periods(self):
        w = dc.power_windows(12.0)
        T = dc.period_s(12.0)
        self.assertAlmostEqual((w["reset"][1] - w["reset"][0]) / T, 2.0)
        self.assertAlmostEqual((w["active"][1] - w["active"][0]) / T,
                               dc.EDGES_PER_CONVERSION * w["active"][2])
        self.assertLess(w["active"][1], dc.t_stop_s(12.0))


class TestPower(unittest.TestCase):
    def test_sign_convention(self):
        self.assertAlmostEqual(dc.power_from_avg_current(-5e-6, 1.8), 9e-6)

    def test_rejects_bad_readings(self):
        for i in (None, float("nan"), float("inf"), 0.0, +3e-6):
            self.assertIsNone(dc.power_from_avg_current(i, 1.8), i)
        self.assertIsNone(dc.power_from_avg_current(-1e-6, float("nan")))

    def test_energy_per_conversion(self):
        e = dc.energy_per_conversion_j(10e-6, 12.0)
        self.assertAlmostEqual(e, 10e-6 * 12 / 12e6)
        self.assertIsNone(dc.energy_per_conversion_j(None, 12.0))

    def test_op_point_flags_nonfunctional(self):
        u = dc.UnitResult("tt_27c_1.80v", "pass", {"iavg_active": -6e-6, "iavg_reset": -3e-6}, [])
        bad = dc.ProbeGrade(False, ["x"], [], 1)
        p = dc.op_point_power(u, "tt_27c_1.80v", bad)
        self.assertIs(p["functional_at_op"], False)
        self.assertAlmostEqual(p["p_active_w"], 6e-6 * 1.8)
        missing = dc.op_point_power(dc.UnitResult("tt_27c_1.80v", "pass", {}, []), "tt_27c_1.80v", None)
        self.assertIsNone(missing["p_active_w"])
        self.assertIsNone(missing["energy_per_conversion_j"])


class TestDeckAndRequest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())

    def test_extracts_the_declared_partition(self):
        self.assertEqual(len(self.dut["glue"]), dc.GLUE_EXPECTED_INSTANCES)
        self.assertEqual(len(self.dut["sequencer_pins"]), 26)
        self.assertTrue(self.dut["sequencer"][-1].lower().startswith(".ends"))
        self.assertTrue(all("sky130_fd_sc_hd__" in ln for ln in self.dut["glue"]))
        self.assertFalse(any(" sar_sequencer" in ln for ln in self.dut["glue"]))

    def test_extract_rejects_netlist_without_sequencer(self):
        with self.assertRaises(ValueError):
            dc.extract_dut(".subckt other a b\n.ends\n")

    def test_deck_is_a_circuit_body(self):
        deck = dc.build_netlist(12.0, self.dut)
        low = [ln.strip().lower() for ln in deck.splitlines()]
        self.assertNotIn(".end", low)
        self.assertFalse(any(ln.startswith(".control") for ln in low))
        self.assertIn(".global vpwr vgnd", low)
        self.assertIn(".options num_threads=1", low)
        self.assertTrue(any(ln.startswith("vdig vpwr 0 dc") for ln in low))
        self.assertTrue(any(ln.startswith("xseq ") for ln in low))
        for pin in self.dut["sequencer_pins"]:
            self.assertIn(pin, deck)
        # every declared output has a load
        for net in ("CLKN", "HALF_LSB_EN", "HALF_LSB_ENN", "BUSY", "PH_SAMPLE", "SELn8", "SELp0", "ADCOUT8", "DOUT9"):
            self.assertTrue(any(ln.startswith("cld") and f" {net.lower()} " in ln + " " for ln in low), net)

    def test_deck_scales_stimulus_with_frequency(self):
        a = dc.build_netlist(12.0, self.dut)
        b = dc.build_netlist(24.0, self.dut)
        self.assertNotEqual(a, b)
        self.assertIn("8.333333e-08", a)  # 1/12 MHz

    def test_request_corner_subset_via_exclude(self):
        req = dc.build_request("tb.spice", 12.0, ["tt_27c_1.80v", "ss_27c_1.80v", "tt_125c_1.62v"], backend="batch")
        self.assertEqual(req["corners"]["process"], ["ss", "tt"])
        self.assertEqual(req["corners"]["supply_v"], {"vdig": [1.62, 1.8]})
        self.assertEqual(req["corners"]["temperature_c"], [27.0, 125.0])
        # product is 2*2*2 = 8 points, 3 wanted -> 5 excluded
        self.assertEqual(len(req["exclude"]), 5)
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(req["analysis"]["kind"], "tran")
        names = [m["name"] for m in req["measurements"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("iavg_active", names)
        self.assertIn("iavg_reset", names)

    def test_single_corner_request_has_no_exclude(self):
        req = dc.build_request("tb.spice", 12.0, ["tt_27c_1.80v"])
        self.assertNotIn("exclude", req)
        self.assertNotIn("backend", req)

    def test_batch_options_pass_through(self):
        req = dc.build_request("tb.spice", 12.0, ["tt_27c_1.80v"], batch={"capacity_wait_s": 5})
        self.assertEqual(req["batch"], {"capacity_wait_s": 5})

    def test_edges_stay_within_the_library_transition_limit(self):
        for f in (12.0, 24.0, 96.0, 1536.0, 6000.0):
            self.assertLessEqual(dc.rise_time_s(f), 0.3e-9 + 1e-18)
            self.assertGreaterEqual(dc.rise_time_s(f), 10e-12 - 1e-18)

    def test_time_step_is_tied_to_the_edge_not_the_period(self):
        # the solver step follows the (capped) edge time at every frequency
        for f in (12.0, 100.0, 1536.0, 6000.0):
            self.assertLessEqual(dc.max_step_s(f), dc.rise_time_s(f) / dc.STEP_DIVISOR + 1e-18)
            self.assertLessEqual(dc.max_step_s(f), dc.period_s(f) / 30.0 + 1e-18)
        self.assertAlmostEqual(dc.max_step_s(12.0), 0.15e-9, delta=1e-12)
        args = dc.analysis_args(12.0).split()
        self.assertEqual(float(args[0]), float(args[3]))

    def test_corner_id_round_trip(self):
        for cid in CORNERS:
            self.assertEqual(corners_mod.corner_id(*corners_mod.parse_corner_id(cid)), cid)
        with self.assertRaises(ValueError):
            corners_mod.parse_corner_id("nonsense")

    def test_ratified_grid_matches_corner_ids(self):
        self.assertEqual(rdp.ratified_corner_ids(), CORNERS)


def klt_report(units, remote=None):
    corners = []
    for cid, (status, vals, diags) in units.items():
        p, t, v = corners_mod.parse_corner_id(cid)
        corners.append({
            "corner_id": f"{p}/{v:.3f}V/{t:g}C", "process": p, "temperature_c": t,
            "supply_v": {"vdig": v}, "status": status,
            "measurements": [{"name": k, "value": x} for k, x in vals.items()],
            "diagnostics": diags,
        })
    return {"status": "pass", "corners": corners, "environment": {"remote": remote or {"job_id": "j1"}}}


def report_job(path: Path) -> str:
    """The job id a report on disk came from."""
    return json.loads(path.read_text())["environment"]["remote"]["job_id"]


def fleet_shard(job, runner="0.9.0", client="0.9.0", compat="match"):
    """One `environment.remote.fleet[]` entry, keyed as the fleet writes it.

    The version keys live HERE on a sharded run and nowhere on
    `environment.remote` -- the shape issue #888 is about."""
    return {"job_id": job, "state": "done", "exit_code": "0",
            "instance_type": "c7i.8xlarge", "elapsed_seconds": 258,
            "runner_klt_version": runner, "client_klt_version": client,
            "runner_compatibility": compat}


def committed_sharded_report() -> tuple[Path, dict] | None:
    """The first committed `klt sim` report that actually went out sharded.

    A real artifact rather than a hand-built one: the fleet, not this test
    file, decided which keys a shard entry carries. Only the
    reference-drive-budget driver requests `remote.hosts`, so that is where
    the shape is committed."""
    for q in sorted(REPO.glob("sim/reference-drive-budget/corners/*/report.json")):
        raw = json.loads(q.read_text())
        if ((raw.get("environment") or {}).get("remote") or {}).get("fleet"):
            return q, raw
    return None


class TestReportReading(unittest.TestCase):
    def test_reads_corners_and_remote(self):
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        res, info = dc.read_report(rep)
        self.assertEqual(list(res), ["tt_27c_1.80v"])
        self.assertEqual(info["remote"], {"job_id": "j1"})
        self.assertTrue(dc.grade_unit(res["tt_27c_1.80v"]).passed)

    def test_run_info_is_the_shared_harness_reader(self):
        """Issue #888: the run-level facts are whatever
        `harness.klt_sim.run_info()` makes of the report -- for the sharded
        shape as much as the single-job one -- not a private dict built from
        `environment.remote` alone."""
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        self.assertEqual(dc.read_report(rep)[1], klt_sim.run_info(rep))
        rep["environment"]["remote"] = {"fleet": [fleet_shard("a"), fleet_shard("b")]}
        _, info = dc.read_report(rep)
        self.assertEqual(info, klt_sim.run_info(rep))
        self.assertTrue(info["sharded"])
        self.assertEqual([j["job_id"] for j in info["jobs"]], ["a", "b"])

    def test_error_envelope_raises(self):
        with self.assertRaises(ValueError):
            dc.read_report({"error": {"message": "boom"}})
        with self.assertRaises(ValueError):
            dc.read_report({"status": "pass"})

    def test_corner_without_supply_raises(self):
        rep = klt_report({"tt_27c_1.80v": ("pass", {}, [])})
        rep["corners"][0]["supply_v"] = {}
        with self.assertRaises(ValueError):
            dc.read_report(rep)

    def test_error_diagnostic_makes_unit_invalid(self):
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(),
                                           [{"severity": "error", "code": "nonconvergence", "message": "m"}])})
        res, _ = dc.read_report(rep)
        self.assertIsNone(dc.grade_unit(res["tt_27c_1.80v"]).passed)


class TestSubmitter(unittest.TestCase):
    def setUp(self):
        """`harness.klt_sim.submit()` echoes the argv it runs and prints a
        notice per capacity retry; neither belongs in the suite's output."""
        quiet = contextlib.ExitStack()
        quiet.enter_context(contextlib.redirect_stdout(io.StringIO()))
        quiet.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.addCleanup(quiet.close)

    def test_capacity_refusal_is_retried_on_the_same_backend_only(self):
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        refusal = json.dumps({"error": {"message": "launch failed: 8 instance(s) already running + 1 "
                                        "requested exceeds BATCH_MAX_CONCURRENT_INSTANCES=8"}})
        outs = [refusal, refusal, json.dumps(rep)]
        calls, naps = [], []

        def runner(argv):
            calls.append(argv)
            o = outs.pop(0)
            # the real client writes its error envelope to STDERR with rc 1
            return (1, "", o) if o is refusal else (0, o, "")

        with tempfile.TemporaryDirectory() as td:
            sub = rdp.make_submitter(Path(td), dut, "batch", runner, retry_wait_s=7, sleep=naps.append)
            res, _ = sub(12.0, ["tt_27c_1.80v"])
            self.assertTrue(dc.grade_unit(res["tt_27c_1.80v"]).passed)
            self.assertEqual(naps, [7, 7])
            self.assertTrue(all(c[c.index("--backend") + 1] == "batch" for c in calls))
            # the retry loop sits ON TOP OF the shared --wait-for-capacity
            self.assertTrue(all("--wait-for-capacity" in c for c in calls))
            # retries are bounded, then the campaign stops with the fleet's own message
            bad = rdp.make_submitter(Path(td) / "x", dut, "batch", lambda a: (1, "", refusal),
                                     capacity_retries=2, sleep=lambda s: None)
            with self.assertRaises(rdp.SubmitError) as ctx:
                bad(12.0, ["tt_27c_1.80v"])
            self.assertIn("BATCH_MAX_CONCURRENT_INSTANCES", str(ctx.exception))


    def test_the_capacity_flag_names_the_requests_own_budget(self):
        """`--wait-for-capacity` and `batch.capacity_wait_s` are the SAME
        budget: the flag is derived from the request, so `--capacity-wait-s`
        cannot be contradicted on the fleet by a second number (#865)."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        calls = []

        def runner(argv):
            calls.append(argv)
            return 0, json.dumps(rep), ""

        with tempfile.TemporaryDirectory() as td:
            rdp.make_submitter(Path(td), dut, "batch", runner,
                               batch={"capacity_wait_s": 3600.0})(12.0, ["tt_27c_1.80v"])
            self.assertEqual(calls[0][calls[0].index("--wait-for-capacity") + 1], "3600")
            req = json.loads(next(Path(td).glob("f*/request.json")).read_text())
            self.assertEqual(req["batch"]["capacity_wait_s"], 3600.0)

            # no `batch` key -> the shared harness default, still passed
            rdp.make_submitter(Path(td) / "d", dut, "batch", runner)(12.0, ["tt_27c_1.80v"])
            self.assertEqual(calls[1][calls[1].index("--wait-for-capacity") + 1], "600")

    def test_a_local_probe_asks_for_no_wait(self):
        """There is no fleet to wait for on `--backend local`."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        calls = []

        def runner(argv):
            calls.append(argv)
            return 0, json.dumps(rep), ""

        with tempfile.TemporaryDirectory() as td:
            rdp.make_submitter(Path(td), dut, "local", runner,
                               batch={"capacity_wait_s": 3600.0})(12.0, ["tt_27c_1.80v"])
        self.assertNotIn("--wait-for-capacity", calls[0])

    def test_runs_caches_and_reports_errors(self):
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])})
        calls = []

        def runner(argv):
            calls.append(argv)
            return 0, json.dumps(rep), ""

        with tempfile.TemporaryDirectory() as td:
            sub = rdp.make_submitter(Path(td), dut, "batch", runner)
            res, info = sub(12.0, ["tt_27c_1.80v"])
            self.assertTrue(dc.grade_unit(res["tt_27c_1.80v"]).passed)
            self.assertEqual(info["backend"], "batch")
            self.assertIn("--backend", calls[0])
            self.assertEqual(calls[0][calls[0].index("--backend") + 1], "batch")
            sub(12.0, ["tt_27c_1.80v"])
            self.assertEqual(len(calls), 1, "completed probe must be served from cache")

            bad = rdp.make_submitter(Path(td) / "b", dut, "batch", lambda argv: (1, "not json", "boom"))
            with self.assertRaises(rdp.SubmitError):
                bad(12.0, ["tt_27c_1.80v"])
            env = rdp.make_submitter(Path(td) / "c", dut, "batch",
                                     lambda argv: (1, json.dumps({"error": {"message": "capacity"}}), ""))
            with self.assertRaises(rdp.SubmitError):
                env(12.0, ["tt_27c_1.80v"])

    def _job_runner(self, calls):
        """A runner answering each call with a passing report that carries its
        own job id, so a test can tell which submission a report came from."""
        def runner(argv):
            calls.append(argv)
            rep = klt_report({"tt_27c_1.80v": ("pass", perfect_values(), [])},
                             remote={"job_id": f"job-{len(calls)}"})
            return 0, json.dumps(rep), ""

        return runner

    def test_an_identical_probe_costs_one_fleet_job(self):
        """The resume promise the fingerprint must leave intact: a probe
        whose deck and request are byte-identical to a completed one is
        served from the cache (#1212)."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        calls = []
        with tempfile.TemporaryDirectory() as td:
            for _ in range(2):
                _, info = rdp.make_submitter(Path(td), dut, "batch", self._job_runner(calls))(12.0, ["tt_27c_1.80v"])
                self.assertEqual(info["job_id"], "job-1")
        self.assertEqual(len(calls), 1)

    def test_a_changed_request_resubmits_and_keeps_the_earlier_report(self):
        """A probe directory is keyed by (frequency, corner set) only, so a
        request edit lands beside a completed job's report. That report
        belongs to the earlier request: it is set aside, and the new request
        gets its own fleet job (#1212)."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        calls = []
        runner = self._job_runner(calls)
        skew = {"capacity_wait_s": 3600.0, "runner_version_check": "warn"}
        default = {"capacity_wait_s": 3600.0}  # `--allow-runner-skew` absent
        with tempfile.TemporaryDirectory() as td:
            _, info = rdp.make_submitter(Path(td), dut, "batch", runner, batch=skew)(12.0, ["tt_27c_1.80v"])
            self.assertEqual((len(calls), info["job_id"]), (1, "job-1"))
            for _ in range(2):
                _, info = rdp.make_submitter(Path(td), dut, "batch", runner, batch=default)(12.0, ["tt_27c_1.80v"])
                self.assertEqual((len(calls), info["job_id"]), (2, "job-2"))
            probe, = Path(td).glob("f*")
            self.assertEqual(report_job(probe / "report.json"), "job-2")
            stale, = probe.glob("report.stale-*.json")
            self.assertEqual(report_job(stale), "job-1")
            self.assertNotIn("runner_version_check", json.loads((probe / "request.json").read_text())["batch"])

    def test_a_changed_deck_resubmits_and_keeps_the_earlier_report(self):
        """The same directory and request with different deck text (a
        partition netlist or deck-generator edit between runs) must not be
        answered with the earlier deck's report (#1212)."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        calls = []
        runner = self._job_runner(calls)
        deck = dc.build_netlist
        with tempfile.TemporaryDirectory() as td:
            rdp.make_submitter(Path(td), dut, "batch", runner)(12.0, ["tt_27c_1.80v"])
            with mock.patch.object(dc, "build_netlist", side_effect=lambda f, d: deck(f, d) + "* deck edit\n"):
                _, info = rdp.make_submitter(Path(td), dut, "batch", runner)(12.0, ["tt_27c_1.80v"])
            self.assertEqual((len(calls), info["job_id"]), (2, "job-2"))
            probe, = Path(td).glob("f*")
            self.assertEqual(report_job(probe / "report.json"), "job-2")
            stale, = probe.glob("report.stale-*.json")
            self.assertEqual(report_job(stale), "job-1")
            self.assertTrue((probe / "tb.spice").read_text().endswith("* deck edit\n"))

    def test_a_report_left_unstamped_is_not_trusted(self):
        """A directory written before inputs were fingerprinted holds a
        report nothing can vouch for: it is set aside and the probe is
        submitted once more, then cached normally (#1212)."""
        dut = dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text())
        calls = []
        with tempfile.TemporaryDirectory() as td:
            rdp.make_submitter(Path(td), dut, "batch", self._job_runner(calls))(12.0, ["tt_27c_1.80v"])
            probe, = Path(td).glob("f*")
            (probe / "inputs.sha256").unlink()
            _, info = rdp.make_submitter(Path(td), dut, "batch", self._job_runner(calls))(12.0, ["tt_27c_1.80v"])
            self.assertEqual((len(calls), info["job_id"]), (2, "job-2"))
            stale, = probe.glob("report.stale-*.json")
            self.assertEqual(report_job(stale), "job-1")
            _, info = rdp.make_submitter(Path(td), dut, "batch", self._job_runner(calls))(12.0, ["tt_27c_1.80v"])
            self.assertEqual((len(calls), info["job_id"]), (2, "job-2"))


DEF_FIXTURE = """VERSION 5.8 ;
DESIGN blk ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 10000 20000 ) ;
COMPONENTS 3 ;
    - FILLER_0 sky130_fd_sc_hd__fill_1 + SOURCE DIST + PLACED ( 0 0 ) N ;
    - u1 sky130_fd_sc_hd__inv_1 + PLACED ( 0 0 ) N ;
    - u2 sky130_fd_sc_hd__dfrtp_1 + PLACED ( 0 0 ) N ;
END COMPONENTS
"""
LEF_FIXTURE = """MACRO sky130_fd_sc_hd__fill_1
  SIZE 0.46 BY 2.72 ;
END sky130_fd_sc_hd__fill_1
MACRO sky130_fd_sc_hd__inv_1
  SIZE 1.38 BY 2.72 ;
END sky130_fd_sc_hd__inv_1
MACRO sky130_fd_sc_hd__dfrtp_1
  SIZE 11.96 BY 2.72 ;
END sky130_fd_sc_hd__dfrtp_1
"""


class TestArea(unittest.TestCase):
    def test_parse_def(self):
        d = da.parse_def(DEF_FIXTURE)
        self.assertEqual(d.design, "blk")
        self.assertEqual(d.die_size_um, (10.0, 20.0))
        self.assertAlmostEqual(d.die_area_um2, 200.0)
        self.assertEqual(len(d.components), 3)

    def test_component_count_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            da.parse_def(DEF_FIXTURE.replace("COMPONENTS 3", "COMPONENTS 4"))

    def test_cell_area_splits_physical_only(self):
        d = da.parse_def(DEF_FIXTURE)
        a = da.placed_cell_area(d, da.parse_lef_sizes(LEF_FIXTURE))
        self.assertAlmostEqual(a["logic_cell_area_um2"], (1.38 + 11.96) * 2.72, places=3)
        self.assertAlmostEqual(a["physical_only_area_um2"], 0.46 * 2.72, places=3)
        self.assertEqual(a["physical_only_count"], 1)

    def test_missing_lef_cell_raises(self):
        with self.assertRaises(KeyError):
            da.placed_cell_area(da.parse_def(DEF_FIXTURE), {})

    def test_footprint_of_disjoint_macros(self):
        fp = da.compose_footprint({"a": (0, 0, 10, 10), "b": (20, 0, 30, 10)})
        self.assertEqual(fp["composed_footprint_um2"], 300.0)
        self.assertEqual(fp["sum_of_macro_areas_um2"], 200.0)

    def test_overlapping_macros_refuse_to_sum(self):
        with self.assertRaises(ValueError):
            da.compose_footprint({"a": (0, 0, 10, 10), "b": (5, 5, 15, 15)})
        # touching edges are not an overlap
        da.compose_footprint({"a": (0, 0, 10, 10), "b": (10, 0, 20, 10)})

    def test_derive_from_committed_artifacts(self):
        a = da.derive(REPO)
        self.assertEqual(set(a["macros"]), {"sar_sequencer", "top_glue"})
        self.assertAlmostEqual(a["macros"]["sar_sequencer"]["macro_area_um2"], 42.57 * 42.57, places=1)
        self.assertAlmostEqual(a["macros"]["top_glue"]["macro_area_um2"], 71.855 * 71.855, places=1)
        self.assertGreater(a["composed_footprint_um2"], a["macro_area_um2"])
        self.assertTrue(a["disjoint"])
        for macro in ("sar_sequencer", "top_glue"):
            self.assertTrue(a["sources"][macro]["def_sha256"].startswith("sha256:"))
        self.assertEqual(set(a["sources"]["composition"]["origins_um"]), {"sar_sequencer", "top_glue"})

    def test_read_once_decodes_as_read_text_and_digests_the_raw_bytes(self):
        """`read_once` hands back the text `Path.read_text()` would (locale
        decoding, universal newlines) beside the digest of the raw bytes --
        CRLF and lone CR included -- the digest `sha256_prefixed` streams from
        the same, unchanged file."""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.def"
            p.write_bytes(b"VERSION 5.8 ;\r\nDESIGN blk ;\rDIEAREA ( 0 0 )\n")
            text, sha = da.read_once(p)
            self.assertEqual(text, p.read_text())
            self.assertEqual(text, "VERSION 5.8 ;\nDESIGN blk ;\nDIEAREA ( 0 0 )\n")
            self.assertEqual(sha, "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertEqual(sha, da.sha256_prefixed(p))


LAYOUT_BLOCKS = {"sar_sequencer": ("layout/sar-sequencer", "sar_sequencer.def"),
          "top_glue": ("layout/top-glue", "top_glue.def")}
COMPOSED_TOP = "layout/sar-adc-top"


def routed_def(macro: str, tag: str, die_um=(10.0, 20.0)) -> str:
    """A parseable routed DEF for `macro` whose text is distinct per `tag`."""
    w, h = (round(v * 1000) for v in die_um)
    return (DEF_FIXTURE.replace("DESIGN blk", f"DESIGN {macro}_{tag}")
            .replace("( 10000 20000 )", f"( {w} {h} )"))


def routed_artifacts(rdir: Path, macro: str, tag: str, *, stem=None, die_um=(10.0, 20.0)) -> None:
    """A routed DEF / GDS pair for `macro` in `rdir`, named `<stem>.def` /
    `<stem>.gds` -- the writer's default names when `stem` is not given."""
    stem = stem or LAYOUT_BLOCKS[macro][1].removesuffix(".def")
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / f"{stem}.def").write_text(routed_def(macro, tag, die_um))
    (rdir / f"{stem}.gds").write_text(f"GDS {macro} {tag}\n")


def compose_request_text(glue_x=100.0) -> str:
    """The composed top's `compose.request.json` text, placing `sar_sequencer`
    at the origin and `top_glue` `glue_x` um to its right."""
    return json.dumps({"placement": {"origins_um": {
        "sar_sequencer": {"x": 0.0, "y": 0.0}, "top_glue": {"x": glue_x, "y": 0.0}}}})


def compose_record(repo: Path, record: str, *, glue_x=100.0, point=True) -> None:
    """The composed top's `compose.request.json` (`compose_request_text`) in
    `reports/<record>/`; `reports/LATEST` names the record unless `point` is
    false."""
    top = repo / COMPOSED_TOP / "reports" / record
    top.mkdir(parents=True)
    (top / "compose.request.json").write_text(compose_request_text(glue_x))
    if point:
        (repo / COMPOSED_TOP / "reports/LATEST").write_text(f"{record}\n")


def layout_record(repo: Path, record: str, *, die_um=(10.0, 20.0), glue_x=100.0, point=True) -> None:
    """One layout record under `repo` for every block the area tooling reads:
    each macro's default-named routed pair under `layout/<block>/reports/
    <record>/` and the composed top's request, with every `reports/LATEST`
    naming the record unless `point` is false."""
    for macro, (d, _fname) in LAYOUT_BLOCKS.items():
        routed_artifacts(repo / d / "reports" / record, macro, record, die_um=die_um)
        if point:
            (repo / d / "reports/LATEST").write_text(f"{record}\n")
    compose_record(repo, record, glue_x=glue_x, point=point)


@contextlib.contextmanager
def replaced_after_first_open(replacements: dict[Path, bytes]):
    """Yield a per-path count of read-mode opens while `open` -- both the
    builtin `sha256_bytes_file` uses and `io.open`, which `Path.read_bytes` /
    `read_text` go through -- is patched so that the FIRST read-mode open of
    each `replacements` path hands back the file as it is and, before that
    open returns, atomically replaces it on disk (`os.replace`: the open
    handle keeps the original inode and reads the original bytes in full;
    every later open sees the replacement). A reader that opens one of these
    files twice reads two different files; one that reads it once counts 1."""
    real_open = builtins.open
    opens: dict[Path, int] = {}
    targets = {Path(p) for p in replacements}

    def spy(file, mode="r", *args, **kwargs):
        fh = real_open(file, mode, *args, **kwargs)
        if "r" in mode and isinstance(file, (str, os.PathLike)):
            p = Path(file)
            if p in targets:
                opens[p] = opens.get(p, 0) + 1
                if opens[p] == 1:
                    tmp = p.with_name(p.name + ".replacement")
                    tmp.write_bytes(replacements[p])
                    os.replace(tmp, p)
        return fh

    with mock.patch("builtins.open", spy), mock.patch("io.open", spy):
        yield opens


class TestLayoutPointers(unittest.TestCase):
    """The area writer (`digital_area.derive`) and the freshness check
    (`digital_report.freshness_problems`) name a layout report through one
    macro table and one `reports/LATEST` resolver (#1255), exercised on a
    fixture repo whose pointers move -- the committed tree's never do."""

    POINTERS = ("layout/sar-sequencer", "layout/top-glue", "layout/sar-adc-top")

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.repo = Path(td.name)
        (self.repo / "design").mkdir()
        (self.repo / "design/sar_adc_top.spice").symlink_to(REPO / "design/sar_adc_top.spice")

    def campaign(self, sources=None) -> dict:
        """A fresh campaign for the fixture repo: the current partition-netlist
        pin and either `sources` or the ones the writer records right now."""
        return {"summary": {"area": {"sources": sources if sources is not None else da.derive(self.repo)["sources"]}},
                "pins": {"digital partition netlist sha256":
                         dc.partition_netlist_sha(dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text()))}}

    def test_the_resolver_returns_the_record_a_pointer_names(self):
        layout_record(self.repo, "R1")
        compose_record(self.repo, "R2", point=False)
        self.assertEqual(da.latest_report_dir(self.repo, "layout/sar-sequencer"),
                         self.repo / "layout/sar-sequencer/reports/R1")
        self.assertEqual(da.compose_request_path(self.repo),
                         self.repo / "layout/sar-adc-top/reports/R1/compose.request.json")
        (self.repo / "layout/sar-adc-top/reports/LATEST").write_text("R2\n")
        self.assertEqual(da.compose_request_path(self.repo),
                         self.repo / "layout/sar-adc-top/reports/R2/compose.request.json")

    def test_both_callers_name_a_report_only_through_the_one_resolver(self):
        """Every pointer the writer and the check read -- each macro's and the
        composition's -- is resolved by `latest_report_dir`, so the two cannot
        be given different report rules."""
        layout_record(self.repo, "R1")
        camp = self.campaign()
        real, seen = da.latest_report_dir, []

        def spy(repo, layout_dir):
            seen.append(layout_dir)
            return real(repo, layout_dir)

        with mock.patch.object(da, "latest_report_dir", spy):
            da.derive(self.repo)
            self.assertEqual(dr.freshness_problems(camp, self.repo), [])
        self.assertEqual(seen, list(self.POINTERS) * 2)

    def test_the_writer_records_what_each_pointer_names(self):
        """The writer records each macro's DEF / GDS and the compose request
        in the record its pointer names, with the hashes of those files; a
        re-route of one macro moves only that macro's source."""
        layout_record(self.repo, "R1")
        layout_record(self.repo, "R2", die_um=(12.0, 20.0), point=False)
        s = da.derive(self.repo)["sources"]
        for macro, (d, fname) in LAYOUT_BLOCKS.items():
            self.assertEqual(s[macro]["report"], f"{d}/reports/R1")
            self.assertEqual(s[macro]["def"], f"{d}/reports/R1/{fname}")
            self.assertEqual(s[macro]["gds"], f"{d}/reports/R1/{fname.replace('.def', '.gds')}")
            for kind in ("def", "gds"):
                self.assertEqual(s[macro][f"{kind}_sha256"], da.sha256_prefixed(self.repo / s[macro][kind]))
        self.assertEqual(s["composition"]["compose_request"], f"{COMPOSED_TOP}/reports/R1/compose.request.json")
        self.assertEqual(s["composition"]["compose_request_sha256"],
                         da.sha256_prefixed(self.repo / s["composition"]["compose_request"]))
        self.assertEqual(da.parse_def((self.repo / s["sar_sequencer"]["def"]).read_text()).design,
                         "sar_sequencer_R1")
        (self.repo / "layout/sar-sequencer/reports/LATEST").write_text("R2\n")
        s2 = da.derive(self.repo)["sources"]
        self.assertEqual(s2["sar_sequencer"]["def"], "layout/sar-sequencer/reports/R2/sar_sequencer.def")
        self.assertEqual(da.parse_def((self.repo / s2["sar_sequencer"]["def"]).read_text()).design,
                         "sar_sequencer_R2")
        self.assertNotEqual(s2["sar_sequencer"]["def_sha256"], s["sar_sequencer"]["def_sha256"])
        self.assertEqual(s2["top_glue"], s["top_glue"])
        self.assertEqual(s2["composition"], s["composition"])

    def test_each_parsed_input_is_read_once(self):
        """The writer parses each routed DEF, the compose request and the
        optional LEF from ONE read and takes that input's digest from the
        same bytes: with every one of them replaced on disk right after its
        first open, each recorded digest and each derived number describes the
        FIRST bytes -- never one file's geometry under another's digest
        (#1363). The sequencer DEF and the LEF are CRLF on disk: parsed as
        `read_text()` parses them (newlines translated), digested as the raw
        bytes."""
        layout_record(self.repo, "R1")

        def in_record(block_dir, name):
            return self.repo / block_dir / "reports/R1" / name

        seq = in_record(*LAYOUT_BLOCKS["sar_sequencer"])
        glue = in_record(*LAYOUT_BLOCKS["top_glue"])
        creq = in_record(COMPOSED_TOP, "compose.request.json")
        lef = self.repo / "cells.lef"
        seq.write_bytes(seq.read_bytes().replace(b"\n", b"\r\n"))
        lef.write_bytes(LEF_FIXTURE.replace("\n", "\r\n").encode())
        parsed = (seq, glue, creq, lef)
        first = {p: p.read_bytes() for p in parsed}
        later = {seq: routed_def("sar_sequencer", "replaced", die_um=(12.0, 20.0)).encode(),
                 glue: routed_def("top_glue", "replaced", die_um=(10.0, 30.0)).encode(),
                 creq: compose_request_text(glue_x=110.0).encode(),
                 lef: LEF_FIXTURE.replace("0.46 BY", "9.99 BY").encode()}
        with replaced_after_first_open(later) as opens:
            a = da.derive(self.repo, lef_path=lef)
        self.assertEqual({p: p.read_bytes() for p in parsed}, later)
        self.assertEqual(opens, {p: 1 for p in parsed})
        srcs = a["sources"]
        for entry, key, p in ((srcs["sar_sequencer"], "def_sha256", seq),
                              (srcs["top_glue"], "def_sha256", glue),
                              (srcs["composition"], "compose_request_sha256", creq),
                              (a, "lef_sha256", lef)):
            self.assertEqual(entry[key], "sha256:" + hashlib.sha256(first[p]).hexdigest())
        self.assertNotEqual(srcs["sar_sequencer"]["def_sha256"],
                            "sha256:" + hashlib.sha256(first[seq].replace(b"\r\n", b"\n")).hexdigest())
        self.assertEqual(a["macros"]["sar_sequencer"]["die_um"], [10.0, 20.0])
        self.assertEqual(a["macros"]["top_glue"]["die_um"], [10.0, 20.0])
        self.assertEqual(srcs["composition"]["origins_um"]["top_glue"], {"x": 100.0, "y": 0.0})
        self.assertEqual((a["macro_area_um2"], a["composed_footprint_um2"]), (400.0, 2200.0))
        # both macros place the three LEF_FIXTURE cells: (0.46 + 1.38 + 11.96) x 2.72 each
        self.assertEqual(a["placed_cell_area_um2"], round(2 * 13.8 * 2.72, 4))

    def test_a_missing_source_is_named_not_skipped(self):
        """A pointer or a routed artifact that is not there stops the writer
        and the check with the missing path, rather than reading as fresh."""
        layout_record(self.repo, "R1")
        camp = self.campaign()
        pointer = self.repo / "layout/top-glue/reports/LATEST"
        pointer.unlink()
        for probe in (lambda: da.derive(self.repo), lambda: dr.freshness_problems(camp, self.repo)):
            with self.assertRaises(FileNotFoundError) as cm:
                probe()
            self.assertIn("layout/top-glue/reports/LATEST", str(cm.exception))
        pointer.write_text("GONE\n")
        for probe in (lambda: da.derive(self.repo), lambda: dr.freshness_problems(camp, self.repo)):
            with self.assertRaises(FileNotFoundError) as cm:
                probe()
            self.assertIn("layout/top-glue/reports/GONE/top_glue.def", str(cm.exception))

    def test_the_check_reads_the_basename_the_campaign_recorded(self):
        """A campaign may record its routed artifacts under basenames other
        than the writer's defaults. The check re-hashes exactly those, in the
        record the pointer names now; the default-named files are never
        consulted, and a re-route that advances the pointer is read in the new
        record under the recorded basename."""
        layout_record(self.repo, "R1")
        srcs = da.derive(self.repo)["sources"]
        for macro, (d, _fname) in LAYOUT_BLOCKS.items():
            routed_artifacts(self.repo / d / "reports/R1", macro, "as-recorded", stem=f"routed_{macro}")
            for kind in ("def", "gds"):
                srcs[macro][kind] = f"{srcs[macro]['report']}/routed_{macro}.{kind}"
                srcs[macro][f"{kind}_sha256"] = da.sha256_prefixed(self.repo / srcs[macro][kind])
        camp = self.campaign(sources=srcs)
        self.assertEqual(dr.freshness_problems(camp, self.repo), [])
        for macro, (d, _fname) in LAYOUT_BLOCKS.items():
            routed_artifacts(self.repo / d / "reports/R1", macro, "re-routed-in-place")
        self.assertEqual(dr.freshness_problems(camp, self.repo), [])
        (self.repo / "layout/top-glue/reports/R1/routed_top_glue.gds").write_text("GDS top_glue edited\n")
        problems = dr.freshness_problems(camp, self.repo)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("top_glue routed GDS changed since the campaign", problems[0])
        routed_artifacts(self.repo / "layout/top-glue/reports/R2", "top_glue", "R2", stem="routed_top_glue")
        (self.repo / "layout/top-glue/reports/LATEST").write_text("R2\n")
        problems = dr.freshness_problems(camp, self.repo)
        self.assertEqual(len(problems), 2, problems)
        self.assertEqual(sorted(p.split(" changed since")[0] for p in problems),
                         ["top_glue routed DEF", "top_glue routed GDS"])

    def test_a_recomposed_top_is_reported_through_the_pointer(self):
        layout_record(self.repo, "R1")
        camp = self.campaign()
        self.assertEqual(dr.freshness_problems(camp, self.repo), [])
        compose_record(self.repo, "R2", glue_x=120.0)
        self.assertEqual(dr.freshness_problems(camp, self.repo),
                         [("composed placement of top_glue changed since the campaign "
                           "({'x': 100.0, 'y': 0.0} -> {'x': 120.0, 'y': 0.0})")])

    def test_a_campaign_without_a_macro_source_is_reported(self):
        layout_record(self.repo, "R1")
        srcs = da.derive(self.repo)["sources"]
        del srcs["top_glue"]
        self.assertEqual(dr.freshness_problems(self.campaign(sources=srcs), self.repo),
                         ["campaign has no area source for top_glue"])


def synthetic_campaign(meets=True):
    searches = {c: dc.CornerSearch(c) for c in CORNERS}
    for s in searches.values():
        for i, ok in ((0, True), (8, True), (16, False), (12, True), (14, True), (15, False)):
            s.record(i, ok)
    units = {c: {0: dc.UnitResult(c, "pass", dict(perfect_values(), iavg_active=-6e-6, iavg_reset=-3e-6), [])}
             for c in CORNERS}
    neg = {c: dc.ProbeGrade(False, ["x"], [], 1) for c in CORNERS}
    area = {"composed_footprint_um2": 100.0, "macro_area_um2": 80.0}
    if not meets:
        neg = {}
    return dc.summarize(searches, units, neg, area)


class TestChecklist(unittest.TestCase):
    def test_complete_campaign_meets(self):
        s = synthetic_campaign()
        self.assertTrue(s["checklist"]["meets"], s["checklist"]["reasons"])
        self.assertEqual(s["results"]["tt_27c_1.80v"]["f_pass_mhz"], dc.freq_mhz(14))

    def test_missing_negative_control_does_not_meet(self):
        s = synthetic_campaign(meets=False)
        self.assertFalse(s["checklist"]["meets"])
        self.assertTrue(any("negative control" in r for r in s["checklist"]["reasons"]))

    def test_each_gap_is_reported(self):
        s = synthetic_campaign()
        r = s["results"]
        p = s["power"]
        base = dict(corner_ids=CORNERS, results=r, power=p, area={"composed_footprint_um2": 1.0},
                    negative_control=True)
        self.assertTrue(dc.checklist_verdict(**base).meets)
        # nonfunctional corner
        r2 = dict(r)
        r2["ss_27c_1.80v"] = dict(r["ss_27c_1.80v"], state=dc.STATE_FLOOR_FAIL)
        v = dc.checklist_verdict(**dict(base, results=r2))
        self.assertFalse(v.meets)
        self.assertTrue(any("nonfunctional" in x for x in v.reasons))
        # invalid power
        p2 = dict(p)
        p2["ff_27c_1.80v"] = dict(p["ff_27c_1.80v"], p_active_w=None)
        self.assertFalse(dc.checklist_verdict(**dict(base, power=p2)).meets)
        # missing corner
        r3 = {k: v for k, v in r.items() if k != "tt_125c_1.80v"}
        self.assertFalse(dc.checklist_verdict(**dict(base, results=r3)).meets)
        # no area / non-monotone / inconclusive
        self.assertFalse(dc.checklist_verdict(**dict(base, area=None)).meets)
        r4 = dict(r)
        r4["fs_27c_1.80v"] = dict(r["fs_27c_1.80v"], non_monotone=True)
        self.assertFalse(dc.checklist_verdict(**dict(base, results=r4)).meets)
        r5 = dict(r)
        r5["fs_27c_1.80v"] = dict(r["fs_27c_1.80v"], state=dc.STATE_INVALID)
        self.assertFalse(dc.checklist_verdict(**dict(base, results=r5)).meets)
        # nonfunctional at operating point
        p3 = dict(p)
        p3["tt_27c_1.80v"] = dict(p["tt_27c_1.80v"], functional_at_op=False)
        self.assertFalse(dc.checklist_verdict(**dict(base, power=p3)).meets)

    def test_censored_lower_bound_is_acceptable_but_disclosed(self):
        s = synthetic_campaign()
        r = dict(s["results"])
        r["tt_27c_1.80v"] = dict(r["tt_27c_1.80v"], state=dc.STATE_CENSORED, f_fail_mhz=None)
        v = dc.checklist_verdict(corner_ids=CORNERS, results=r, power=s["power"],
                                 area={"composed_footprint_um2": 1.0}, negative_control=True)
        self.assertTrue(v.meets)


class TestRunnerSkew(unittest.TestCase):
    def test_reports_only_mismatching_runs(self):
        log = [{"run": {"remote": {"runner_klt_version": "0.5.0", "client_klt_version": "0.7.0",
                                   "runner_compatibility": "mismatch"}}},
               {"run": {"remote": {"runner_klt_version": "0.7.0", "client_klt_version": "0.7.0"}}},
               {"run": {"remote": None}}, {"run": {}}]
        self.assertEqual(dc.runner_skew(log), ["fleet runner klt 0.5.0 vs submitting client klt 0.7.0"])
        self.assertEqual(dc.runner_skew(log[1:]), [])

    def _sharded_run(self, *shards) -> dict:
        """A `run` block as `read_report()` produces one for a sharded run."""
        return klt_sim.run_info({"status": "pass", "corners": [],
                                 "environment": {"remote": {"fleet": list(shards)}}})

    def test_one_mismatching_shard_is_reported(self):
        """Issue #888: a sharded run has one runner per shard, so every shard
        is examined -- a single disagreeing one is a disclosure."""
        run = self._sharded_run(fleet_shard("a"), fleet_shard("b"),
                                fleet_shard("c", runner="0.5.0", compat="mismatch"))
        self.assertEqual(dc.runner_skew([{"run": run}]),
                         ["fleet runner klt 0.5.0 vs submitting client klt 0.9.0"])

    def test_an_all_matching_fleet_reports_nothing(self):
        run = self._sharded_run(fleet_shard("a"), fleet_shard("b"), fleet_shard("c"))
        self.assertEqual(dc.runner_skew([{"run": run}]), [])

    def test_a_skewing_fleet_is_reported_once_per_distinct_pair(self):
        """Eleven shards on the same lagging image are one statement, not
        eleven; two different lagging versions are two."""
        run = self._sharded_run(*[fleet_shard(str(i), runner="0.9.0", client="0.9.2")
                                  for i in range(11)],
                                fleet_shard("odd", runner="0.8.0", client="0.9.2"))
        self.assertEqual(dc.runner_skew([{"run": run}]),
                         ["fleet runner klt 0.9.0 vs submitting client klt 0.9.2",
                          "fleet runner klt 0.8.0 vs submitting client klt 0.9.2"])

    def test_extra_runs_are_examined_sharded_too(self):
        """The negative control is passed as an `extra_runs` entry, not in the
        probe log, so it must be walked the same way."""
        run = self._sharded_run(fleet_shard("nc", runner="0.5.0"))
        self.assertEqual(dc.runner_skew([], [run]),
                         ["fleet runner klt 0.5.0 vs submitting client klt 0.9.0"])

    def test_a_pre_888_campaign_file_still_discloses_its_skew(self):
        """Committed `campaign.json` run blocks carry the single-job `remote`
        dict and no `jobs[]`; those records are append-only evidence and are
        not re-minted, so they must keep reading."""
        run = {"backend": "batch", "status": "pass",
               "remote": {"job_id": "j", "runner_klt_version": "0.5.0",
                          "client_klt_version": "0.7.0", "runner_compatibility": "mismatch"}}
        self.assertEqual(dc.runner_skew([{"run": run}]),
                         ["fleet runner klt 0.5.0 vs submitting client klt 0.7.0"])

    def test_committed_sharded_report_discloses_its_skew(self):
        """The real fleet-written sharded shape, read end to end:
        `read_report()` -> `runner_skew()`. Before #888 this returned `[]`
        however the shards disagreed, because the version keys are not on
        `environment.remote` at all."""
        found = committed_sharded_report()
        self.assertIsNotNone(found, "no committed sharded report to read")
        path, raw = found
        remote = raw["environment"]["remote"]
        for key in ("runner_klt_version", "client_klt_version", "runner_compatibility"):
            self.assertNotIn(key, remote, f"{path.name} is not the sharded shape")
        shards = remote["fleet"]
        self.assertGreater(len(shards), 1)
        pairs = {(s["runner_klt_version"], s["client_klt_version"]) for s in shards}
        self.assertEqual(len(pairs), 1, "fixture assumes one runner image")
        runner, client = pairs.pop()
        self.assertNotEqual(runner, client, "fixture assumes the image lagged the client")
        # The digital reader does not care about the corner payload; only the
        # environment shape is under test, so the corners are dropped.
        _, info = dc.read_report({"status": raw.get("status"), "corners": [],
                                  "environment": raw["environment"]})
        self.assertEqual(dc.runner_skew([{"run": info}]),
                         [f"fleet runner klt {runner} vs submitting client klt {client}"])


class TestRecordRendering(unittest.TestCase):
    def test_campaign_records_local_klt_version(self):
        # A failed measurement at the first frequency ends the synthetic search.
        report = klt_report({cid: ("pass", {"dout_c0": 0.0}, []) for cid in CORNERS})
        unavailable = klt_sim.CLIENT_VERSION_UNAVAILABLE
        for result, expected in (
            (FileNotFoundError("klt"), unavailable),
            ((0, "", ""), unavailable),
            ((1, "usage error", ""), unavailable),
            ((0, "klt 0.9.3\n", ""), "klt 0.9.3"),
        ):

            def runner(argv, version_result=result):
                if argv[:2] == ["klt", "sim"]:
                    return 0, json.dumps(report), ""
                self.assertEqual(argv, ["klt", "--version"])
                if isinstance(version_result, OSError):
                    raise version_result
                return version_result

            with self.subTest(result=result), tempfile.TemporaryDirectory() as td:
                camp = rdp.run_campaign("local", Path(td), max_workers=1, runner=runner)
                self.assertEqual(camp["environment"]["klt"], expected)

    def test_campaign_pins_describe_the_netlist_the_decks_were_built_from(self):
        """Issue #1350: the top netlist is read once, before the first probe
        is submitted. A checkout or regeneration that replaces the file
        during the (fleet) wait must leave both netlist pins describing the
        bytes the campaign started from -- the DUT every deck was built
        from -- never the replacement."""
        original = (REPO / "design/sar_adc_top.spice").read_bytes()
        edit = original.decode().replace("xringb9 CLK", "xringb9 CLKX", 1)
        self.assertNotEqual(edit, original.decode())
        whole_file = "design/sar_adc_top.spice sha256 (informational; whole file incl. analog)"
        report = klt_report({cid: ("pass", {"dout_c0": 0.0}, []) for cid in CORNERS})
        with tempfile.TemporaryDirectory() as td:
            top = Path(td) / "sar_adc_top.spice"
            top.write_bytes(original)
            work = Path(td) / "work"
            submits = []

            def runner(argv):
                if argv[:2] == ["klt", "sim"]:
                    submits.append(argv)
                    if len(submits) == 1:
                        top.write_text(edit)
                    return 0, json.dumps(report), ""
                return 0, "klt 0.9.3\n", ""

            with mock.patch.object(rdp, "TOP_NETLIST", top):
                camp = rdp.run_campaign("local", work, max_workers=1, runner=runner)
            self.assertGreater(len(submits), 1)
            decks = [p.read_text() for p in sorted(work.glob("*/tb.spice"))]
            self.assertEqual(len(decks), len(submits))
            for deck in decks:
                self.assertIn("xringb9 CLK ", deck)
                self.assertNotIn("xringb9 CLKX", deck)
            self.assertEqual(top.read_text(), edit)
            pins = camp["pins"]
            self.assertEqual(pins["digital partition netlist sha256"],
                             dc.partition_netlist_sha(dc.extract_dut(original.decode())))
            self.assertEqual(pins[whole_file], "sha256:" + hashlib.sha256(original).hexdigest())
            self.assertNotEqual(pins["digital partition netlist sha256"],
                                dc.partition_netlist_sha(dc.extract_dut(edit)))
            self.assertNotEqual(pins[whole_file], "sha256:" + hashlib.sha256(edit.encode()).hexdigest())

    def test_record_has_required_fields_and_disclosures(self):
        summ = synthetic_campaign()
        summ["area"] = dict(da.derive(REPO))
        camp = {
            "summary": summ,
            "probe_log": [{"index": 0, "f_mhz": 12.0, "corners": CORNERS,
                           "run": {"backend": "batch", "remote": {"job_id": "j"}, "status": "pass"}}],
            "negative_control_run": {"backend": "batch", "remote": {"job_id": "n"}, "status": "pass"},
            "pins": {"PDK": "sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7", "x": "y"},
            "environment": {"ngspice line": "ngspice-46", "12 MHz tt deck netlist sha256": "a" * 64,
                            "backend": "batch"},
        }
        text = "\n".join(rdp.render_record("R1", camp, "", "sim/digital-partition/run_digital_partition.py"))
        for needle in ("**Record ID**: R1", "**Claim**", "**Overall**", "**Supersedes**: (none)",
                       "- PDK: sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7",
                       "- ngspice: ngspice-46", "- DUT netlist sha256: `" + "a" * 64 + "`",
                       "Negative control", "NOT the ADC sample rate", "NOT extracted timing",
                       "Outside the DUT boundary", "Supply polarity", "Composed footprint", "\"job_id\": \"j\""):
            self.assertIn(needle, text)
        for cid in CORNERS:
            self.assertIn(f"`{cid}`", text)


def write_probe(probe_dir: Path, name: str, report) -> Path:
    """One probe directory under `probe_dir` holding a minimal deck and
    `report` as its `report.json`: an object is JSON-encoded, a `str` is
    written verbatim (so a test can hand over a malformed report) and `None`
    writes no report at all."""
    d = probe_dir / name
    d.mkdir(parents=True)
    (d / "tb.spice").write_text("* deck\n")
    if report is not None:
        (d / "report.json").write_text(report if isinstance(report, str) else json.dumps(report))
    return d


class TestReportEngines(unittest.TestCase):
    """The record's two engine-provenance fields (`engine (from reports)`,
    `ngspice line`), each probe report being read once (#1211)."""

    def test_committed_campaign_is_reproduced_with_one_read_per_report(self):
        """Both stored strings come back from the committed reports, and every
        report is read and decoded exactly once (the writer used to read each
        one twice)."""
        rid, stored = dr.latest_record(REPO)
        corners = rdp.EXPERIMENT_DIR / "corners" / rid
        reports = sorted(corners.glob("*/report.json"))
        self.assertTrue(reports, f"no committed probe reports under {corners}")
        read_text, reads = Path.read_text, []

        def counted(self, *args, **kwargs):
            reads.append(self.name)
            return read_text(self, *args, **kwargs)

        with mock.patch.object(Path, "read_text", counted), \
                mock.patch.object(json, "loads", wraps=json.loads) as loads:
            got = rdp.report_engines(corners)
        self.assertEqual(reads, ["report.json"] * len(reports))
        self.assertEqual(loads.call_count, len(reports))
        self.assertEqual(got, {"engine (from reports)": stored["environment"]["engine (from reports)"],
                               "ngspice line": stored["environment"]["ngspice line"]})

    def test_repeated_and_mixed_versions_are_deduplicated_and_sorted_as_text(self):
        with tempfile.TemporaryDirectory() as td:
            for i, version in enumerate(("46", "46", "9", "47", "46")):
                write_probe(Path(td), f"f{i:04.1f}MHz_p",
                            {"environment": {"engine": "ngspice", "engine_version": version}})
            got = rdp.report_engines(Path(td))
        self.assertEqual(got, {"engine (from reports)": "ngspice 46, ngspice 47, ngspice 9",
                               "ngspice line": "ngspice-46, ngspice-47, ngspice-9"})

    def test_no_report_leaves_the_engine_blank_and_the_version_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            write_probe(Path(td), "f0012.0000MHz_p", None)
            got = rdp.report_engines(Path(td))
        self.assertEqual(got, {"engine (from reports)": "", "ngspice line": "unknown"})

    def test_missing_engine_keys_are_recorded_as_none_not_rejected(self):
        """A report with no `environment` object, or one without the engine
        keys, names no engine: the record says so rather than failing or
        guessing one."""
        with tempfile.TemporaryDirectory() as td:
            write_probe(Path(td), "f0012.0000MHz_p", {"status": "pass"})
            write_probe(Path(td), "f0024.0000MHz_p", {"environment": {}})
            got = rdp.report_engines(Path(td))
        self.assertEqual(got, {"engine (from reports)": "None None", "ngspice line": "ngspice-None"})

    def test_a_malformed_report_stops_minting_before_anything_is_published(self):
        """Corrupt JSON, or a report whose `environment` is not an object, is
        rejected by name: a record must not describe an engine it could not
        read. The rejection precedes the first write of `mint_record()`, so an
        aborted mint leaves the experiment directory exactly as found
        (`netlist-snapshots/` is append-only: an orphan could not be removed)."""
        for label, report in (
            ("truncated JSON", '{"status": "pass", "corners": ['),
            ("environment is not an object", '{"environment": "ngspice 46"}'),
            ("report is not an object", "[]"),
        ):
            with self.subTest(report=label), tempfile.TemporaryDirectory() as td:
                experiment, probes = Path(td) / "experiment", Path(td) / "probes"
                (experiment / "records").mkdir(parents=True)
                (experiment / "records" / "LATEST").write_text("OLD.md\n")
                write_probe(probes, "f0012.0000MHz_bad", report)

                def tree():
                    return sorted(str(p.relative_to(experiment)) for p in experiment.rglob("*"))

                before = tree()
                with mock.patch.object(rdp, "EXPERIMENT_DIR", experiment):
                    with self.assertRaises(ValueError) as raised:
                        rdp.mint_record({"environment": {}, "pins": {}}, "", probes)
                self.assertIn(str(probes / "f0012.0000MHz_bad" / "report.json"), str(raised.exception))
                self.assertEqual(tree(), before)

    def test_minted_record_carries_both_fields_from_its_reports(self):
        summ = synthetic_campaign()
        summ["area"] = dict(da.derive(REPO))
        camp = {
            "summary": summ,
            "probe_log": [{"index": 0, "f_mhz": 12.0, "corners": CORNERS,
                           "run": {"backend": "batch", "remote": {"job_id": "j"}, "status": "pass"}}],
            "negative_control_run": {"backend": "batch", "remote": {"job_id": "n"}, "status": "pass"},
            "pins": {"PDK": "sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"},
            "environment": {"backend": "batch"},
        }
        with tempfile.TemporaryDirectory() as td:
            experiment, probes = Path(td) / "experiment", Path(td) / "probes"
            for name, version in (("f0012.0000MHz_p", "46"), ("f0024.0000MHz_p", "46"), ("f0096.0000MHz_p", "47")):
                write_probe(probes, name, {"environment": {"engine": "ngspice", "engine_version": version}})
            with provenance_fixture.fake_provenance(rdp, experiment, record_id="R1"):
                rdp.mint_record(camp, "", probes)
            stored = json.loads((experiment / "runs" / "R1" / "campaign.json").read_text())["environment"]
            record = (experiment / "records" / "R1.md").read_text()
            self.assertEqual((experiment / "records" / "LATEST").read_text(), "R1.md\n")
        expected = {"engine (from reports)": "ngspice 46, ngspice 47",
                    "ngspice line": "ngspice-46, ngspice-47"}
        self.assertEqual({k: stored[k] for k in expected}, expected)
        self.assertIn("- ngspice: ngspice-46, ngspice-47\n", record)
        self.assertIn("- engine (from reports): ngspice 46, ngspice 47\n", record)


class TestReportAndEnvelope(unittest.TestCase):
    def make_repo(self, td: Path, meets=True):
        (td / "sim/digital-partition/records").mkdir(parents=True)
        (td / "sim/digital-partition/runs/R1").mkdir(parents=True)
        (td / "sim/digital-partition/records/R1.md").write_text("- **Record ID**: R1\n- **Supersedes**: (none)\n")
        (td / "sim/digital-partition/records/LATEST").write_text("R1.md\n")
        camp = {"summary": synthetic_campaign(meets), "pins": {"digital partition netlist sha256": "sha256:x"}}
        (td / "sim/digital-partition/runs/R1/campaign.json").write_text(json.dumps(camp))
        return dr.latest_record(td)

    def test_no_record_states_the_gap(self):
        with tempfile.TemporaryDirectory() as td:
            selection = dr.latest_record(Path(td))
            text = dr.render(selection)
            with self.assertRaises(ValueError):
                dr.build_envelope(selection, "sha256:abc")
        self.assertIn("no digital characterization record minted", text)
        self.assertIn("unmeasured", text)

    def test_report_distinguishes_digital_from_adc_capability(self):
        with tempfile.TemporaryDirectory() as td:
            text = dr.render(self.make_repo(Path(td)))
        self.assertIn("is not the ADC's", text)
        self.assertIn("records/R1.md", text)
        self.assertIn("MET", text)

    def test_unmet_campaign_reports_reasons_and_refuses_envelope(self):
        with tempfile.TemporaryDirectory() as td:
            selection = self.make_repo(Path(td), meets=False)
            text = dr.render(selection)
            self.assertIn("NOT MET", text)
            self.assertIn("unmet:", text)
            with self.assertRaises(ValueError):
                dr.build_envelope(selection, "sha256:abc")

    def test_envelope_shape_when_met(self):
        with tempfile.TemporaryDirectory() as td:
            env = dr.build_envelope(self.make_repo(Path(td)), "sha256:abc")
        self.assertEqual(env["kind"], "generic")
        self.assertEqual(env["status"], "pass")
        self.assertEqual(env["source"], dr.DOC_REL)
        self.assertEqual(env["provenance"]["input"]["content_hash"], "sha256:abc")

    def test_render_and_envelope_follow_the_selection_not_the_pointer(self):
        """Neither reads `records/LATEST`: both describe the campaign they
        were handed even after a re-mint moved the pointer (#1252)."""
        with tempfile.TemporaryDirectory() as td:
            selection = self.make_repo(Path(td))
            (Path(td) / "sim/digital-partition/records/LATEST").write_text("GONE.md\n")
            self.assertIn("records/R1.md", dr.render(selection))
            env = dr.build_envelope(selection, "sha256:abc")
        self.assertIn("sim/digital-partition/records/R1.md", "\n".join(env["_comment"]))

    def test_partition_hash_ignores_analog_only_edits(self):
        def pin(text):
            return dc.partition_netlist_sha(dc.extract_dut(text))

        text = (REPO / "design/sar_adc_top.spice").read_text()
        dut = dc.extract_dut(text)
        body = "\n".join(dut["sequencer"] + dut["glue"]) + "\n"
        self.assertEqual(dc.partition_netlist_sha(dut), "sha256:" + hashlib.sha256(body.encode()).hexdigest())
        base = pin(text)
        analog_edit = text.replace(".subckt comparator", ".subckt comparator_renamed", 1)
        self.assertNotEqual(analog_edit, text)
        self.assertEqual(pin(analog_edit), base)
        glue_edit = text.replace("sky130_fd_sc_hd__and2_1", "sky130_fd_sc_hd__and2_2", 1)
        self.assertNotEqual(pin(glue_edit), base)
        seq_edit = text.replace("xringb9 CLK", "xringb9 CLKX", 1)
        self.assertNotEqual(pin(seq_edit), base)

    def test_freshness_rejects_changed_netlist_and_layout(self):
        area = da.derive(REPO)
        camp = {"summary": {"area": area},
                "pins": {"digital partition netlist sha256":
                         dc.partition_netlist_sha(dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text()))}}
        self.assertEqual(dr.freshness_problems(camp, REPO), [])
        stale = json.loads(json.dumps(camp))
        stale["pins"]["digital partition netlist sha256"] = "sha256:deadbeef"
        self.assertTrue(any("netlist changed" in p for p in dr.freshness_problems(stale, REPO)))
        stale = json.loads(json.dumps(camp))
        stale["summary"]["area"]["sources"]["top_glue"]["def_sha256"] = "sha256:00"
        self.assertTrue(any("top_glue routed DEF changed" in p for p in dr.freshness_problems(stale, REPO)))
        stale = json.loads(json.dumps(camp))
        stale["summary"]["area"]["sources"]["sar_sequencer"]["gds_sha256"] = "sha256:00"
        self.assertTrue(any("sar_sequencer routed GDS changed" in p for p in dr.freshness_problems(stale, REPO)))
        stale = json.loads(json.dumps(camp))
        stale["summary"]["area"]["sources"]["composition"]["origins_um"]["top_glue"] = {"x": 0, "y": 0}
        self.assertTrue(any("composed placement" in p for p in dr.freshness_problems(stale, REPO)))


class TestCliSelection(unittest.TestCase):
    """`sim/report/generate.py` selects the digital campaign once per
    invocation (#1252). An evidence re-mint can advance `records/LATEST` while
    a report is being written; the freshness check, the rendered document and
    the envelope must then all keep describing the campaign that was selected,
    never a later one."""

    ANALOG_DOC = "# analog characterization report (fixture)\n"

    @classmethod
    def setUpClass(cls):
        cls.area = dict(da.derive(REPO))
        cls.pin = dc.partition_netlist_sha(dc.extract_dut((REPO / "design/sar_adc_top.spice").read_text()))

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.repo = Path(td.name)
        self.exp = self.repo / "sim/digital-partition"
        (self.exp / "records").mkdir(parents=True)
        (self.exp / "runs").mkdir()
        (self.repo / "docs").mkdir()
        (self.repo / "signoff/evidence").mkdir(parents=True)
        (self.repo / "design").mkdir()
        (self.repo / "design/sar_adc_top.spice").symlink_to(REPO / "design/sar_adc_top.spice")
        (self.repo / "layout").symlink_to(REPO / "layout", target_is_directory=True)
        (self.repo / "docs/characterization-report.md").write_text(self.ANALOG_DOC)
        self.report = self.repo / "docs/characterization-report-digital.md"
        self.envelope = self.repo / "signoff/evidence/digital-characterization.generic.json"

    def mint(self, rid: str, meets: bool, supersedes="(none)", pointer=True, pin=None):
        """Commit one campaign record the way `mint_record()` does: the
        campaign under `runs/<rid>/`, the record under `records/` and, unless
        `pointer` is false, `records/LATEST` naming it. The campaign carries
        the repo's current partition-netlist pin and routed-layout sources, so
        it is fresh."""
        camp = {"summary": {**synthetic_campaign(meets), "area": self.area},
                "pins": {"digital partition netlist sha256": self.pin if pin is None else pin}}
        (self.exp / "runs" / rid).mkdir()
        (self.exp / "runs" / rid / "campaign.json").write_text(json.dumps(camp))
        (self.exp / "records" / f"{rid}.md").write_text(
            f"- **Record ID**: {rid}\n- **Supersedes**: {supersedes}\n")
        if pointer:
            (self.exp / "records/LATEST").write_text(f"{rid}.md\n")
        return camp

    def cli(self, argv, remint=None):
        """Run the real `generate.main(argv)` against the fixture repo. The
        analog-report stages are stubbed; they never read the digital
        campaign. `remint()` runs once the digital document has been rendered
        and before the envelope is built from it, standing in for a re-mint
        that lands mid-invocation. Returns `(exit status, stdout, stderr,
        record ids selected)`."""
        latest, render, selected = dr.latest_record, dr.render, []

        def select(repo):
            got = latest(repo)
            selected.append(None if got is None else got[0])
            return got

        def render_then_remint(selection):
            text = render(selection)
            if remint is not None:
                remint()
            return text

        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, value in (("REPO_ROOT", self.repo),
                                ("REPORT_PATH", self.repo / "docs/characterization-report.md"),
                                ("DIGITAL_REPORT_PATH", self.report),
                                ("DIGITAL_ENVELOPE_PATH", self.envelope)):
                stack.enter_context(mock.patch.object(generate, name, value))
            stack.enter_context(mock.patch.object(generate, "check_freshness", return_value=[]))
            stack.enter_context(mock.patch.object(generate, "render_report", return_value=self.ANALOG_DOC))
            stack.enter_context(mock.patch.object(generate.plots, "check", return_value=[]))
            stack.enter_context(mock.patch.object(dr, "latest_record", select))
            stack.enter_context(mock.patch.object(dr, "render", render_then_remint))
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = generate.main(argv)
        return rc, out.getvalue(), err.getvalue(), selected

    def test_a_re_mint_landing_after_selection_cannot_lend_its_met_checklist(self):
        """A is selected with its checklist unmet; B (passing) lands once A's
        document is rendered and before the envelope is built. No envelope
        may name B over A's report."""
        self.mint("A", meets=False)
        rc, _, err, selected = self.cli(["--write-envelope"], remint=lambda: self.mint("B", meets=True))
        self.assertEqual(rc, 1, err)
        self.assertFalse(self.envelope.exists())
        self.assertIn("refusing to write the digital envelope: campaign does not meet", err)
        doc = self.report.read_text()
        self.assertIn("records/A.md", doc)
        self.assertIn("NOT MET", doc)
        self.assertEqual((self.exp / "records/LATEST").read_text(), "B.md\n")
        self.assertEqual(selected, ["A"])

    def test_envelope_names_the_selected_campaign_and_hashes_its_report(self):
        """B (passing) is selected; an unmet A lands once B's document is
        rendered. The envelope still names B and hashes that document."""
        self.mint("B", meets=True)
        rc, _, err, selected = self.cli(["--write-envelope"], remint=lambda: self.mint("A", meets=False))
        self.assertEqual(rc, 0, err)
        self.assertEqual(selected, ["B"])
        self.assertEqual((self.exp / "records/LATEST").read_text(), "A.md\n")
        doc = self.report.read_text()
        self.assertIn("records/B.md", doc)
        env = json.loads(self.envelope.read_text())
        comment = "\n".join(env["_comment"])
        self.assertIn("sim/digital-partition/records/B.md", comment)
        self.assertNotIn("records/A.md", comment)
        self.assertEqual(env["status"], "pass")
        self.assertEqual(env["provenance"]["input"]["content_hash"],
                         "sha256:" + hashlib.sha256(doc.encode()).hexdigest())

    def test_no_record_states_the_gap_and_refuses_the_envelope(self):
        rc, _, err, _ = self.cli(["--write"])
        self.assertEqual(rc, 0, err)
        rc, _, err, _ = self.cli(["--check"])
        self.assertEqual(rc, 0, err)
        self.assertIn("no digital characterization record minted", self.report.read_text())
        rc, _, err, selected = self.cli(["--write-envelope"])
        self.assertEqual(selected, [None])
        self.assertEqual(rc, 1, err)
        self.assertIn("refusing to write the digital envelope: no digital characterization record", err)
        self.assertFalse(self.envelope.exists())

    def test_superseded_selected_record_is_refused_before_anything_is_written(self):
        self.mint("A", meets=True)
        self.mint("B", meets=True, supersedes="A", pointer=False)
        rc, _, err, selected = self.cli(["--write-envelope"])
        self.assertEqual(selected, ["A"])
        self.assertEqual(rc, 1, err)
        self.assertIn("[digital] A.md has been superseded by B.md", err)
        self.assertFalse(self.report.exists())
        self.assertFalse(self.envelope.exists())

    def test_a_supersession_with_whitespace_before_the_colon_is_refused_too(self):
        """Issue #1298: the digital leg reads `Supersedes` through the same
        lookup as the analog report and the plot gate, so a space before the
        colon cannot keep a superseded campaign selectable."""
        self.mint("A", meets=True)
        self.mint("B", meets=True, supersedes="A", pointer=False)
        (self.exp / "records" / "B.md").write_text(
            "- **Record ID**: B\n- **Supersedes** : A\n")
        rc, _, err, selected = self.cli(["--write-envelope"])
        self.assertEqual(selected, ["A"])
        self.assertEqual(rc, 1, err)
        self.assertIn("[digital] A.md has been superseded by B.md", err)
        self.assertFalse(self.report.exists())
        self.assertFalse(self.envelope.exists())

    def test_changed_pin_is_refused_before_anything_is_written(self):
        self.mint("A", meets=True, pin="sha256:deadbeef")
        rc, _, err, selected = self.cli(["--write-envelope"])
        self.assertEqual(selected, ["A"])
        self.assertEqual(rc, 1, err)
        self.assertIn("[digital] digital partition netlist changed since the campaign", err)
        self.assertFalse(self.report.exists())
        self.assertFalse(self.envelope.exists())


if __name__ == "__main__":
    unittest.main()
