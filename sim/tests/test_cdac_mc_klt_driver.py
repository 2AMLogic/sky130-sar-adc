"""Submission, report provenance and matched-PVT control checks for the CDAC fleet campaign."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "cdac-array-transfer"))

import run_mc_klt  # noqa: E402


def _write(d: Path, n: int, seed: int, control_seed: int | None = None):
    for name, body, temps, _ in run_mc_klt.MEMBERS:
        sd = (control_seed or seed) if name == run_mc_klt.CONTROL_REQUEST else seed
        (d / name).write_text(json.dumps(run_mc_klt.member_request(name, body, temps, n, sd)))


class TestValidateRequests(unittest.TestCase):
    def test_matching_request_has_no_problems(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42)
            self.assertEqual(run_mc_klt.validate_requests(4, 42, Path(t)), [])

    def test_n_and_seed_mismatch_are_both_reported_per_request(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 368, 1)
            problems = run_mc_klt.validate_requests(1, 42, Path(t))
            self.assertEqual(len(problems), 3)
            self.assertTrue(all("seed=1" in p and "--n 1 --seed 42" in p for p in problems))

    def test_control_seed_drift_is_caught_and_missing_files_reported(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42, control_seed=7)
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 1)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 3)


class TestBodiesAreSingleArray(unittest.TestCase):
    def test_nominal_and_control_bodies_hold_20_cap_instances_and_distinct_spellings(self):
        nom, ctl = run_mc_klt.fixed_body_text(), run_mc_klt.control_body_text()
        for text in (nom, ctl):
            self.assertEqual(sum(1 for l in text.splitlines() if l.startswith(("Xc_", "Xterm_"))), 20)
        self.assertEqual(sum(1 for l in nom.splitlines() if not l.startswith("*") and " MF=" in l), 0)
        self.assertEqual(sum(1 for l in ctl.splitlines() if not l.startswith("*") and " mult=" in l), 0)

    def test_measure_cards_cover_every_code_on_both_sides_at_distinct_times(self):
        ms = run_mc_klt.measurements()
        self.assertEqual(len(ms), 2 * len(run_mc_klt.run_mc.CODES_MC))
        self.assertEqual(len({m["spice"].split("AT=")[1] for m in ms if "vtop_p_" in m["name"]}), len(run_mc_klt.run_mc.CODES_MC))


class TestCampaignRecord(unittest.TestCase):
    PDK_SHA = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.run = self.root / "klt-sim" / "test-run"
        self.inputs = self.run / "inputs"
        self.inputs.mkdir(parents=True)
        self.yields = self.root / "yield-reports"
        self.enterContext(patch.object(run_mc_klt, "EXPERIMENT_DIR", self.root))
        self.enterContext(patch.object(run_mc_klt, "YIELD_DIR", self.yields))
        self.make_reports(n=2)
        # Report/provenance tests only need the sample document. The integration
        # test below exercises the production grader with the pinned native tool.
        self.grader = patch.object(run_mc_klt, "run_yield", side_effect=self.fixture_yield)
        self.grader.start()
        self.addCleanup(self.grader.stop)

    def make_reports(self, n):
        self.reports = {}
        for name, body, temps, _ in run_mc_klt.MEMBERS:
            shutil.copyfile(run_mc_klt.REQUEST_DIR / body, self.inputs / body)
            req = run_mc_klt.member_request(name, body, temps, n=n, seed=41)
            mc = req["monte_carlo"]
            (self.inputs / name).write_text(json.dumps(req))
            stem = name.removesuffix(".request.json")
            corners = []
            for temp in temps:
                for i in range(mc["n"]):
                    volts = {c: c * run_mc_klt.run_mc.ARRAY_IDEAL_STEP_V for c in run_mc_klt.run_mc.CODES_MC}
                    if i == 1 and mc["mismatch_scale"]:
                        volts[1] += 0.02 if temp == 27 else 0.0002
                    deck = self.root / stem / f"{temp}-{i}" / "corner.cir"
                    deck.parent.mkdir(parents=True, exist_ok=True)
                    deck.write_text("\n".join([
                        f".options seed={41 + i}", f".param mc_sample_index={i}",
                        ".param mc_process_seed=713", f".param mc_mismatch_seed={101+i}",
                        ".lib /pdk/sky130A/libs.tech/combined/sky130.lib.spice tt_mm",
                        f".include {self.inputs / body}", f".param mc_mm_switch={mc['mismatch_scale']}", f".temp {temp}",
                        *(m["spice"] for m in req["measurements"]),
                        ".control", "alterparam vdd_val=1.8", "reset", "save all",
                        "tran " + req["analysis"]["args"], "quit", ".endc", ".end",
                    ]))
                    corners.append({
                        "artifacts": {"deck": str(deck), "log": str(deck.with_suffix(".log"))},
                        "process": "tt_mm", "temperature_c": temp, "params": {"vdd_val": 1.8},
                        "monte_carlo": {"sample_index": i, "seed": 41 + i, "process_seed": 713, "mismatch_seed": 101+i,
                                        "mismatch_scale": mc["mismatch_scale"], "seed_mode": "sequential", "seed_scope": "shared"}, "status": "pass",
                        "measurements": [{"name": f"vtop_{s}_{c}", "value": volts[c] if s == "p" else 0}
                                         for c in volts for s in "pn"],
                    })
            self.reports[stem] = {"corners": corners, "environment": {
                "remote": {"worker_environment": {"pdk": {"variant": "sky130A", "models_staged": False,
                                                         "stamp_text": f"open_pdks {self.PDK_SHA}"}}},
                "monte_carlo": {**mc, "mismatch_param": "mc_mm_switch"},
                "netlist_sha256": run_mc_klt.evidence.sha256_bytes_file(self.inputs / body),
            }}

        self.write_logs()

    @staticmethod
    def fixture_yield(doc, sample_path, klt_bin):
        # A statistically passing result isolates the campaign-specific gates.
        sample_path.write_text(json.dumps(doc))
        return {"status": "pass", "measurements": [
            {"name": m["name"], "status": "pass",
             "yield": {"empirical": {"estimate": 1.0, "confidence_interval": {"low": 0.0, "high": 1.0}}},
             "negative_control": {"verdict": "detected"} if "negative_control" in m else None}
            for m in doc["measurements"]
        ]}

    def grade(self, record_id="test-run"):
        return json.loads((self.yields / f"{record_id}.json").read_text())

    def assert_inconclusive(self, grade):
        self.assertEqual(grade["klt_status"], "pass")
        self.assertEqual(grade["status"], "insufficient_evidence")
        self.assertEqual(len(grade["measurements"]), 9)
        for row in grade["measurements"]:
            self.assertEqual(row["status"], "insufficient_evidence")
            self.assertEqual(row["klt_status"], "pass")

    def write_log(self, stem, corner, precision):
        body = run_mc_klt.CONTROL_BODY if stem == "mc_mf" else run_mc_klt.FIXED_BODY
        marker = (self.inputs / body).read_text().splitlines()[-1].split()[2]
        lines = [f"Doing analysis at TEMP = {corner['temperature_c']:f} and TNOM = 27.000000"]
        for m in corner["measurements"]:
            token = format(m["value"], precision)
            lines.append(f"{m['name']} = {token}")
            m["value"] = float(token)
        lines.append(f"{marker} = 1.8")
        Path(corner["artifacts"]["log"]).write_text("\n".join(lines) + "\n")

    def write_logs(self, precision=".16e"):
        for stem, report in self.reports.items():
            for corner in report["corners"]:
                self.write_log(stem, corner, precision)

    def record(self, run=None, supersedes="", klt_bin=None):
        paths = []
        for stem, report in self.reports.items():
            path = self.root / (stem + ".json")
            path.write_text(json.dumps(report))
            paths.append(path)
        return run_mc_klt.cmd_record(run or self.run, "", supersedes, klt_bin, *paths)

    def assert_refused(self, pattern):
        with self.assertRaisesRegex(SystemExit, pattern):
            self.record()
        for path in (self.run / "mc_fixed", self.run / "mc_mf", self.run / "mc_zero", self.yields,
                     self.root / "records", self.root / "netlist-snapshots"):
            self.assertFalse(path.exists(), path)

    def test_log_analysis_temperature_must_match_the_reported_corner(self):
        corner = next(c for c in self.reports["mc_zero"]["corners"] if c["temperature_c"] == 125)
        log = Path(corner["artifacts"]["log"])
        original = log.read_text()
        banner, body = original.split("\n", 1)
        other = banner.replace("TEMP = 125.000000", "TEMP = 27.000000")
        # The wrapper and reported voltages stay correct; only the log's TEMP differs.
        for text, message in (
            (f"{other}\n{body}", "differs from the reported corner"),
            (f"{banner}\n{other}\n{body}", "differs from the reported corner"),
            (body, "does not state its analysis TEMP"),
        ):
            with self.subTest(text=text.splitlines()[:2]):
                log.write_text(text)
                self.assert_refused(f"125C/mc.*{message}")
        log.write_text(original)
        self.assertEqual(self.record(), 0)

    def test_requires_original_single_array_inputs_even_if_report_matches_legacy_body(self):
        self.inputs.rename(self.run / "unrelated")
        self.assert_refused("original inputs")
        (self.run / "unrelated").rename(self.inputs)
        for stem, body in (("mc_fixed", run_mc_klt.FIXED_BODY), ("mc_mf", run_mc_klt.CONTROL_BODY)):
            with self.subTest(stem=stem):
                original = (self.inputs / body).read_bytes()
                (self.inputs / body).write_text("* old per-code array deck")
                env = self.reports[stem]["environment"]
                with patch.dict(env, netlist_sha256=run_mc_klt.evidence.sha256_bytes_file(self.inputs / body)):
                    self.assert_refused("single-array")
                (self.inputs / body).write_bytes(original)

    def test_each_report_must_identify_its_own_deck(self):
        for stem, other in (("mc_fixed", "mc_mf"), ("mc_mf", "mc_fixed")):
            for sha in (None, "old-deck", self.reports[other]["environment"]["netlist_sha256"]):
                with self.subTest(stem=stem, sha=sha), patch.dict(self.reports[stem]["environment"], netlist_sha256=sha):
                    self.assert_refused(f"{stem}.*netlist_sha256")

    def test_rejects_unmeasurable_member_before_writing_any_evidence(self):
        for stem, report in self.reports.items():
            with self.subTest(stem=stem), patch.dict(report, corners=[{**c, "measurements": []} for c in report["corners"]]):
                self.write_logs()
                self.assert_refused(f"{stem}.*zero measurable")

    def test_entirely_ambiguous_legacy_control_preserves_nominal_series_and_logs(self):
        self.make_reports(n=3)
        volts = TestRoundingAwareDecisions.plate_voltages()
        corners = self.reports["mc_mf"]["corners"]
        for corner in corners:
            corner["measurements"] = [{"name": name, "value": v} for name, v in volts.items()]
            self.write_log("mc_mf", corner, ".5e")

        self.assertEqual(self.record(), 0)
        grade = self.grade()
        self.assert_inconclusive(grade)
        samples = json.loads((self.yields / "test-run.samples.json").read_text())
        for point in samples["measurements"]:
            self.assertEqual(len(point["samples"]), 3)
            self.assertNotIn(None, point["samples"])
            if "negative_control" in point:
                self.assertEqual(point["negative_control"]["samples"], [None] * 3)
        for row in grade["measurements"]:
            if row["name"].endswith("_27c"):
                self.assertEqual(row["negative_control"], {"verdict": "inconclusive", "n": 0})
        self.assertEqual(grade["mismatch_controls"]["legacy_control_draws"], {"requested": 3, "measurable": 0})
        with zipfile.ZipFile(self.run / "mc_mf" / "execution.zip") as archive:
            for corner in corners:
                idx = corner["monte_carlo"]["sample_index"]
                self.assertEqual(archive.read(f"27C/mc{idx}.log"), Path(corner["artifacts"]["log"]).read_bytes())

    def test_report_must_match_run_seed_and_sample_grid(self):
        nominal = self.reports["mc_fixed"]
        with patch.dict(nominal["environment"]["monte_carlo"], seed=1):
            self.assert_refused("mc_fixed.*Monte Carlo")
        with patch.dict(nominal, corners=nominal["corners"][1:]):
            self.assert_refused("mc_fixed.*PVT")

    def test_records_completed_draws_with_unrun_fleet_rows(self):
        for stem, code in (("mc_fixed", "lost_shard"), ("mc_mf", "budget_exceeded"),
                           ("mc_zero", "batch_poll_timeout")):
            corners = self.reports[stem]["corners"]
            corner = corners[0]
            mc = dict(corner["monte_carlo"])
            del mc["mismatch_scale"]
            # KLT's unrun corner report retains request identity and seed data.
            corners[0] = {
                **corner,
                "status": "error",
                "runtime_s": 0.0,
                "engine_exit_code": None,
                "engine_killed_by_signal": None,
                "diagnostics": [{"severity": "error", "code": code, "message": code}],
                "artifacts": {"log": None, "raw": None, "waveform": None, "deck": None},
                "measurements": [
                    {"name": m["name"], "value": None, "unit": "V", "status": "error", "margin": None}
                    for m in corner["measurements"]
                ],
                "monte_carlo": mc,
            }

        self.assertEqual(self.record(), 0)
        controls = self.grade()["mismatch_controls"]
        self.assertEqual(controls["nominal_draws_by_temp_c"]["-40"], {"requested": 2, "measurable": 1})
        self.assertEqual(controls["legacy_control_draws"], {"requested": 2, "measurable": 1})
        self.assertIsNone(controls["activity"]["dnl"]["by_temp_c"]["-40"]["disabled_peaks_lsb"][0])
        samples = json.loads((self.yields / "test-run.samples.json").read_text())
        nominal = next(row for row in samples["measurements"] if row["name"] == "sampled_dnl_max_lsb_-40c")
        self.assertIsNone(nominal["samples"][0])
        self.assertIsNotNone(nominal["samples"][1])
        with zipfile.ZipFile(self.run / "mc_fixed" / "execution.zip") as archive:
            self.assertNotIn("-40C/mc0.log", archive.namelist())
            self.assertIn("-40C/mc1.log", archive.namelist())

    def test_rejects_missing_or_wrong_scale_outside_the_unrun_exception(self):
        corner = self.reports["mc_fixed"]["corners"][0]
        mc = dict(corner["monte_carlo"])
        del mc["mismatch_scale"]
        unrun = {"status": "error", "diagnostics": [{"code": "lost_shard"}]}
        for overrides in (
            {"monte_carlo": {**mc, "mismatch_scale": 0}},
            {"monte_carlo": mc, "diagnostics": unrun["diagnostics"]},
            {"monte_carlo": mc, "status": "error", "diagnostics": [{"code": "ngspice_error"}]},
            {**unrun, "monte_carlo": {**mc, "mismatch_scale": 0}},
            {**unrun, "monte_carlo": {**mc, "seed": mc["seed"] + 1}},
        ):
            with self.subTest(overrides=overrides), patch.dict(corner, overrides):
                self.assert_refused("mc_fixed.*draw Monte Carlo settings")

    def test_peak_tables_include_measured_ambiguous_draws(self):
        # Draw 0 is ideal. Draw 1 has no measurements at two nominal points.
        # At 125 C and in the legacy control both measured peaks round just
        # above 1 LSB, with intervals that straddle the limit.
        volts = TestRoundingAwareDecisions.plate_voltages(dnl_error_v=1.002 * run_mc_klt.GRADING_LSB_V)
        for stem in ("mc_fixed", "mc_mf"):
            for corner in self.reports[stem]["corners"]:
                if corner["monte_carlo"]["sample_index"] == 0:
                    continue
                if stem == "mc_fixed" and corner["temperature_c"] != 125:
                    corner["status"] = "error"
                else:
                    corner["measurements"] = [{"name": k, "value": v} for k, v in volts.items()]
                    self.write_log(stem, corner, ".5e")

        # Samples land under the temp root; make it the evidence root so the
        # published report cites a repository-relative path.
        env = run_mc_klt.evidence
        with patch.object(env, "git_info", return_value=env.git_info()), \
                patch.object(env, "REPO_ROOT", self.root), \
                patch.object(run_mc_klt, "nominal_yield_bounds", return_value={}):
            self.assertEqual(self.record(), 0)
        md = (self.root / "records/test-run.md").read_text()
        for metric, peak in (("DNL", 1.000747), ("INL", 1.000325)):
            with self.subTest(metric=metric):
                row = f"| sampled max\\|{metric}\\|"
                # Pooled peaks [0, 0, 0, peak] and control peaks [0, peak].
                self.assertIn(f"{row} | 4 / 6 | {peak / 4:.4f} | {peak / 2:.4f} | 0.0000 | {peak:.4f} | 0 / 3 |", md)
                self.assertIn(f"{row} | 2 / 2 | {peak / 2:.4f} | {peak / math.sqrt(2):.4f} | 0.0000 | {peak:.4f} | 0 / 1 |", md)
        self.assertIn("| tt_mm/125.0C/vdd=1.8 | 2 / 2 | 0.5004 | 0.7076 | 0.5002 | 0.7073 |", md)
        self.assertIn("| tt_mm/-40.0C/vdd=1.8 | 1 / 2 | 0.0000 | n/a | 0.0000 | n/a |", md)

    def test_ambiguous_peak_still_shows_mismatch_activity_against_a_failing_peak(self):
        # At -40 C draw 0's DNL peak rounds just above 1 LSB with an interval
        # straddling the limit (ambiguous); the other draws fail outright. The
        # intervals are disjoint, so the seed visibly changes the result even
        # though the ambiguous draw is not decided.
        for corner in self.reports["mc_fixed"]["corners"]:
            if corner["temperature_c"] != -40:
                continue
            error = 1.002 if corner["monte_carlo"]["sample_index"] == 0 else 1.3
            volts = TestRoundingAwareDecisions.plate_voltages(dnl_error_v=error * run_mc_klt.GRADING_LSB_V)
            corner["measurements"] = [{"name": k, "value": v} for k, v in volts.items()]
            self.write_log("mc_fixed", corner, ".5e")
        env = run_mc_klt.evidence
        with patch.object(env, "git_info", return_value=env.git_info()), \
                patch.object(env, "REPO_ROOT", self.root), \
                patch.object(run_mc_klt, "nominal_yield_bounds", return_value={}):
            self.assertEqual(self.record(), 0)
        cold = self.grade()["mismatch_controls"]["activity"]["dnl"]["by_temp_c"]["-40"]
        self.assertTrue(cold["enabled_variation_resolved"])
        self.assertEqual(cold["distinct_enabled_peaks"], 2)
        self.assertEqual(cold["verdict"], "detected")

    def test_enabled_members_reject_a_report_or_deck_with_disabled_mismatch(self):
        for stem in ("mc_fixed", "mc_mf"):
            report = self.reports[stem]
            with self.subTest(stem=stem), patch.dict(report["environment"]["monte_carlo"],
                                                     mismatch_scale=0.0, mismatch_param="mc_mm_switch"):
                self.assert_refused(f"{stem}.*Monte Carlo")
            deck = Path(report["corners"][0]["artifacts"]["deck"])
            original = deck.read_text()
            deck.write_text(original.replace(".control", ".param mc_mm_switch=0\n.control"))
            self.assert_refused(f"{stem}.*executed")
            deck.write_text(original)

    def test_checks_executed_schedule_of_every_draw_in_both_members(self):
        for stem, report in self.reports.items():
            deck = Path(report["corners"][-1]["artifacts"]["deck"])
            original = deck.read_text()
            wrong_times = "\n".join(line.split(" AT=")[0] + " AT=500n" if " AT=" in line else line
                                    for line in original.splitlines())
            short_tran = original.replace(run_mc_klt.STOP_T, "501n")
            for altered in (wrong_times, short_tran, wrong_times.replace(run_mc_klt.STOP_T, "501n")):
                with self.subTest(stem=stem):
                    deck.write_text(altered)
                    self.assert_refused(f"{stem}.*executed")
            deck.unlink()
            self.assert_refused(f"{stem}.*executed")
            deck.write_text(original)
            with patch.dict(report["corners"][-1]["measurements"][0], value=5.0):
                self.assert_refused(f"{stem}.*executed corner log")

    def test_rejects_changed_model_temperature_body_or_draw_settings(self):
        for stem, report in self.reports.items():
            c = report["corners"][0]
            deck = Path(c["artifacts"]["deck"])
            original = deck.read_text()
            for changed in (original.replace(" tt_mm", " tt"), original.replace("sky130.lib", "other.lib"),
                            original.replace(".temp ", ".temp 0\n.temp "),
                            original.replace(".include ", ".include unexpected\n.include ")):
                with self.subTest(stem=stem):
                    deck.write_text(changed)
                    self.assert_refused(f"{stem}.*executed")
            deck.write_text(original)
            log = Path(c["artifacts"]["log"])
            before = log.read_text()
            log.write_text(before.replace("cdac_body_", "different_body_"))
            self.assert_refused(f"{stem}.*CDAC body")
            log.write_text(before)
            with patch.dict(c["monte_carlo"], seed_scope="per_corner"):
                self.assert_refused(f"{stem}.*Monte Carlo")

    def test_detects_edited_staged_body_with_an_old_measurement_fingerprint(self):
        staged = self.root / "netlist.cir"
        saved = self.inputs / run_mc_klt.FIXED_BODY
        staged.write_bytes(saved.read_bytes().replace(b"mult=256", b"mult=1"))
        deck = Path(self.reports["mc_fixed"]["corners"][0]["artifacts"]["deck"])
        deck.write_text(deck.read_text().replace(str(saved), str(staged)))
        self.assert_refused("mc_fixed.*executed CDAC body")
        staged.write_bytes(saved.read_bytes())
        self.assertEqual(self.record(), 0)

    def test_inactive_mismatch_is_reported_as_unconfirmed(self):
        for c in self.reports["mc_fixed"]["corners"]:
            if c["temperature_c"] == 27:
                c["measurements"] = self.reports["mc_zero"]["corners"][0]["measurements"]
        self.write_logs()
        self.assertEqual(self.record(), 0)
        md = (self.root / "records/test-run.md").read_text()
        for metric in ("DNL", "INL"):
            self.assertIn(f"{metric}: unconfirmed", md)
        self.assert_inconclusive(self.grade())
        self.assertEqual(self.grade()["mismatch_controls"]["activity"]["dnl"]["distinct_enabled_peaks"], 1)

    def test_large_repeatable_disabled_error_invalidates_the_control(self):
        for corner in self.reports["mc_zero"]["corners"]:
            level = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            level["value"] += 0.30 * run_mc_klt.GRADING_LSB_V
        self.write_logs()
        self.record()
        md = (self.root / "records/test-run.md").read_text()
        grade = self.grade()
        self.assert_inconclusive(grade)
        self.assertEqual(grade["mismatch_controls"]["disabled_peak_limit_lsb"], 0.25)
        self.assertIn("≤ 0.25 LSB", md)
        for metric in ("DNL", "INL"):
            self.assertIn(f"{metric}: unconfirmed (disabled peaks [0.3, 0.3] LSB", md)
            for peak in grade["mismatch_controls"]["activity"][metric.lower()]["disabled_peaks_lsb"]:
                self.assertAlmostEqual(peak, 0.30)

    def write_alternating_precision(self, enabled_pairs=(".13e", ".5e"), zero_pairs=(".13e", ".5e")):
        """Print the same plate voltages at two precisions across draws of each member."""
        for stem, report in self.reports.items():
            formats = zero_pairs if stem == "mc_zero" else enabled_pairs
            for corner in report["corners"]:
                self.write_log(stem, corner, formats[corner["monte_carlo"]["sample_index"] % 2])

    def test_print_precision_alone_does_not_certify_mismatch_activity(self):
        # Every enabled draw is the same trace; only the printed digits differ.
        zero = self.reports["mc_zero"]["corners"][0]["measurements"]
        for corner in self.reports["mc_fixed"]["corners"]:
            corner["measurements"] = [dict(m) for m in zero]
        self.write_alternating_precision()
        self.assertEqual(self.record(), 0)
        controls = self.grade()["mismatch_controls"]["activity"]
        for metric in ("dnl", "inl"):
            for temp, check in controls[metric]["by_temp_c"].items():
                self.assertFalse(check["enabled_variation_resolved"], (metric, temp))
                self.assertEqual(check["verdict"], "unconfirmed", (metric, temp))
        self.assert_inconclusive(self.grade())

    def test_disabled_repeats_printed_at_different_precision_are_consistent(self):
        self.write_alternating_precision()
        self.assertEqual(self.record(), 0)
        grade = self.grade()
        for metric in ("dnl", "inl"):
            for temp, check in grade["mismatch_controls"]["activity"][metric]["by_temp_c"].items():
                self.assertTrue(check["disabled_repeats_agree"], (metric, temp))
                self.assertTrue(check["enabled_variation_resolved"], (metric, temp))
                self.assertEqual(check["verdict"], "detected", (metric, temp))
        self.assertEqual(grade["status"], "pass")

    def test_disabled_repeats_that_differ_beyond_their_rounding_are_unconfirmed(self):
        corner = next(c for c in self.reports["mc_zero"]["corners"]
                      if c["temperature_c"] == 27 and c["monte_carlo"]["sample_index"] == 1)
        next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")["value"] += 0.05 * run_mc_klt.GRADING_LSB_V
        self.write_alternating_precision()
        self.assertEqual(self.record(), 0)
        for metric in ("dnl", "inl"):
            check = self.grade()["mismatch_controls"]["activity"][metric]["by_temp_c"]["27"]
            self.assertFalse(check["disabled_repeats_agree"])
            self.assertEqual(check["verdict"], "unconfirmed")

    def test_disabled_peak_whose_rounding_interval_crosses_the_limit_is_unconfirmed(self):
        # One 27 °C disabled draw has a central peak (0.246 LSB) under 0.25, but printed at
        # six digits its rounding interval (±0.0057 LSB) reaches past the limit: the draw is
        # undecided, so the disabled baseline cannot qualify the control at that temperature.
        corner = next(c for c in self.reports["mc_zero"]["corners"]
                      if c["temperature_c"] == 27 and c["monte_carlo"]["sample_index"] == 1)
        next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")["value"] += (
            0.246 * run_mc_klt.GRADING_LSB_V)
        self.write_alternating_precision(zero_pairs=(".5e", ".5e"))
        self.assertEqual(self.record(), 0)
        for metric in ("dnl", "inl"):
            check = self.grade()["mismatch_controls"]["activity"][metric]["by_temp_c"]["27"]
            self.assertIn(None, check["disabled_peaks_lsb"], metric)
            self.assertEqual(check["verdict"], "unconfirmed", metric)
        self.assert_inconclusive(self.grade())

    def test_qualified_failure_is_kept_when_a_hot_control_is_inconclusive(self):
        # A cold DNL failure with confirmed controls stays a failure beside an
        # inconclusive hot INL row; the campaign grade is `fail`, not inconclusive.
        def graded(doc, sample_path, klt_bin):
            report = self.fixture_yield(doc, sample_path, klt_bin)
            for row in report["measurements"]:
                if row["name"] == "sampled_dnl_max_lsb_-40c":
                    row["status"] = "fail"
            report["status"] = "fail"
            return report

        for corner in self.reports["mc_zero"]["corners"]:
            if corner["temperature_c"] == 125:
                for m in corner["measurements"]:
                    if m["name"] in ("vtop_p_127", "vtop_p_128"):
                        m["value"] += 0.44 * run_mc_klt.GRADING_LSB_V
        self.write_logs()
        with patch.object(run_mc_klt, "run_yield", side_effect=graded):
            self.assertEqual(self.record(), 0)
        rows = {row["name"]: row["status"] for row in self.grade()["measurements"]}
        self.assertEqual(self.grade()["status"], "fail")
        self.assertEqual(rows["sampled_dnl_max_lsb_-40c"], "fail")
        self.assertEqual(rows["sampled_inl_max_lsb_125c"], "insufficient_evidence")
        self.assertEqual(rows["sampled_joint_max_lsb_125c"], "insufficient_evidence")

    def test_hot_disabled_inl_over_budget_invalidates_only_hot_inl_and_joint(self):
        # Equal shifts at an isolated adjacent pair leave its DNL unchanged.
        for corner in self.reports["mc_zero"]["corners"]:
            if corner["temperature_c"] == 125:
                for m in corner["measurements"]:
                    if m["name"] in ("vtop_p_127", "vtop_p_128"):
                        m["value"] += 0.44 * run_mc_klt.GRADING_LSB_V
        self.write_logs()
        self.record()
        grade = self.grade()
        self.assertEqual(grade["status"], "insufficient_evidence")
        for row in grade["measurements"]:
            hot_inl = row["name"] in ("sampled_inl_max_lsb_125c", "sampled_joint_max_lsb_125c")
            self.assertEqual(row["status"], "insufficient_evidence" if hot_inl else "pass")
        check = grade["mismatch_controls"]["activity"]["inl"]["by_temp_c"]["125"]
        self.assertEqual(check["verdict"], "unconfirmed")
        for peak in check["disabled_peaks_lsb"]:
            self.assertAlmostEqual(peak, 0.44)

    def test_flat_metric_at_one_temperature_invalidates_its_joint_yield(self):
        # Shift both ends of an isolated adjacent pair equally to vary only INL.
        for corner in self.reports["mc_fixed"]["corners"]:
            if corner["temperature_c"] == -40 and corner["monte_carlo"]["sample_index"] == 1:
                for m in corner["measurements"]:
                    code = int(m["name"].split("_")[-1])
                    if m["name"].startswith("vtop_p_"):
                        m["value"] = code * run_mc_klt.run_mc.ARRAY_IDEAL_STEP_V
                        if code in (127, 128):
                            m["value"] += 0.0002
            if corner["temperature_c"] == 125:
                corner["measurements"] = self.reports["mc_zero"]["corners"][0]["measurements"]
        self.write_logs()
        self.record()
        grade = self.grade()
        self.assertEqual(grade["status"], "insufficient_evidence")
        md = (self.root / "records/test-run.md").read_text()
        for row in grade["measurements"]:
            flat = "125c" in row["name"] or row["name"] in ("sampled_dnl_max_lsb_-40c", "sampled_joint_max_lsb_-40c")
            self.assertEqual(row["status"], "insufficient_evidence" if flat else "pass")
            self.assertIn(f"| `{row['name']}` | {row['status']} |", md)

    def test_partial_control_cannot_qualify_a_passing_raw_grade(self):
        self.reports["mc_mf"]["corners"][0]["status"] = "error"
        self.record()
        grade = self.grade()
        self.assert_inconclusive(grade)
        self.assertEqual(grade["mismatch_controls"]["legacy_control_draws"], {"measurable": 1, "requested": 2})
        for row in grade["measurements"]:
            if row["negative_control"]:
                self.assertEqual(row["negative_control"], {"verdict": "inconclusive", "n": 1})

    def passing_nominal_with_native_grader(self, n):
        self.grader.stop()
        env = run_mc_klt.evidence
        self.enterContext(patch.object(env, "git_info", return_value=env.git_info()))
        self.enterContext(patch.object(env, "REPO_ROOT", self.root))
        self.make_reports(n=n)
        for corner in self.reports["mc_fixed"]["corners"] + self.reports["mc_mf"]["corners"]:
            index = corner["monte_carlo"]["sample_index"]
            error_lsb = 0.1 + 0.0001 * index
            peak = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            peak["value"] = run_mc_klt.run_mc.ARRAY_IDEAL_STEP_V + error_lsb * run_mc_klt.GRADING_LSB_V
        return Path(os.environ["CDAC_KLT_YIELD_BIN"]).resolve()

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_missing_nominal_draws_cannot_qualify_a_conditional_pass(self):
        klt = self.passing_nominal_with_native_grader(n=400)
        for corner in self.reports["mc_mf"]["corners"]:
            peak = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            peak["value"] += 2 * run_mc_klt.GRADING_LSB_V
        for corner in self.reports["mc_fixed"]["corners"]:
            if corner["temperature_c"] == 27 and corner["monte_carlo"]["sample_index"] >= 368:
                corner["status"] = "error"
        self.write_logs()
        self.assertEqual(self.record(klt_bin=klt), 0)
        grade = self.grade()
        self.assertEqual(grade["klt_status"], "pass")
        self.assertEqual(grade["status"], "insufficient_evidence")
        controls = grade["mismatch_controls"]
        self.assertEqual(controls["nominal_draws_by_temp_c"], {
            "-40": {"measurable": 400, "requested": 400},
            "27": {"measurable": 368, "requested": 400},
            "125": {"measurable": 400, "requested": 400},
        })
        self.assertEqual(len(controls["reasons"]), 1)
        md = (self.root / "records/test-run.md").read_text()
        self.assertIn(controls["reasons"][0], md)
        for row in grade["measurements"]:
            if row["name"].endswith("_27c"):
                self.assertEqual(row["klt_status"], "pass")
                self.assertEqual(row["status"], "insufficient_evidence")
                empirical = row["yield"]["empirical"]
                self.assertEqual((empirical["n"], empirical["estimate"]), (368, 1.0))
                self.assertGreaterEqual(empirical["confidence_interval"]["low"], run_mc_klt.TARGET_YIELD)
                self.assertEqual(row["negative_control"]["verdict"], "detected")
                bounds = row["requested_draw_yield_bounds"]
                worst, best = bounds["missing_fail"], bounds["missing_pass"]
                self.assertEqual((worst["n"], worst["estimate"]), (400, 0.92))
                self.assertEqual((best["n"], best["estimate"]), (400, 1.0))
                self.assertLess(worst["confidence_interval"]["low"], run_mc_klt.TARGET_YIELD)
                self.assertGreaterEqual(best["confidence_interval"]["low"], run_mc_klt.TARGET_YIELD)
                self.assertEqual(worst["negative_control_verdict"], "detected")
            else:
                self.assertEqual(row["status"], "pass")
                self.assertNotIn("requested_draw_yield_bounds", row)
            self.assertIn(f"| `{row['name']}` | {row['status']} |", md)

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_one_missing_nominal_draw_cannot_qualify_an_inconclusive_control(self):
        klt = self.passing_nominal_with_native_grader(n=600)
        for corner in self.reports["mc_mf"]["corners"][:9]:
            peak = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            peak["value"] += 2 * run_mc_klt.GRADING_LSB_V
        last_27 = next(c for c in self.reports["mc_fixed"]["corners"]
                       if c["temperature_c"] == 27 and c["monte_carlo"]["sample_index"] == 599)
        orig_peak = next(m for m in last_27["measurements"] if m["name"] == "vtop_p_1")["value"]
        for label, status, extra_lsb, raw_ctl, pub_ctl, raw_grade in (
            ("missing", "error", 0.0, "detected", "inconclusive", "pass"),
            ("outside_limit", "pass", 2.0, "not_detected", "not_detected", "pass"),
        ):
            with self.subTest(label=label):
                run = self.run.with_name(f"control-nom-{label}")
                shutil.copytree(self.inputs, run / "inputs")
                last_27["status"] = status
                next(m for m in last_27["measurements"] if m["name"] == "vtop_p_1")["value"] = (
                    orig_peak + extra_lsb * run_mc_klt.GRADING_LSB_V
                )
                self.write_logs()
                self.assertEqual(self.record(run, klt_bin=klt), 0)
                grade = self.grade(run.name)
                self.assertEqual(grade["klt_status"], raw_grade)
                self.assertEqual(grade["status"], "insufficient_evidence")
                for row in grade["measurements"]:
                    self.assertEqual(row["status"], "insufficient_evidence")
                    if row["name"].endswith("_27c"):
                        ctl = row["negative_control"]
                        self.assertEqual(ctl.get("klt_verdict", ctl["verdict"]), raw_ctl)
                        self.assertEqual(ctl["verdict"], pub_ctl)
                        if label == "missing":
                            bounds = row["requested_draw_yield_bounds"]
                            self.assertGreaterEqual(bounds["missing_fail"]["confidence_interval"]["low"],
                                                    run_mc_klt.TARGET_YIELD)
                            self.assertGreaterEqual(bounds["missing_pass"]["confidence_interval"]["low"],
                                                    run_mc_klt.TARGET_YIELD)
                            self.assertEqual(bounds["missing_fail"]["negative_control_verdict"], "not_detected")
                            self.assertEqual(bounds["missing_pass"]["negative_control_verdict"], "detected")

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_logged_precision_controls_the_published_campaign_grade(self):
        klt = self.passing_nominal_with_native_grader(n=368)
        for corner in self.reports["mc_mf"]["corners"]:
            peak = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            peak["value"] += 2 * run_mc_klt.GRADING_LSB_V
        self.write_logs()
        draw = next(c for c in self.reports["mc_fixed"]["corners"] if c["temperature_c"] == 27)
        for precision, expected in ((13, "fail"), (3, "insufficient_evidence")):
            with self.subTest(precision=precision):
                run = self.run.with_name(f"precision-{precision}")
                shutil.copytree(self.inputs, run / "inputs")
                volts = TestRoundingAwareDecisions.plate_voltages(dnl_error_v=1.01 * run_mc_klt.GRADING_LSB_V)
                draw["measurements"] = [{"name": name, "value": value} for name, value in volts.items()]
                self.write_log("mc_fixed", draw, f".{precision}e")
                self.assertEqual(self.record(run, klt_bin=klt), 0)
                samples = json.loads((self.yields / f"{run.name}.samples.json").read_text())
                joint = next(m for m in samples["measurements"] if m["name"] == "sampled_joint_max_lsb_27c")
                if precision == 13:
                    self.assertAlmostEqual(joint["samples"][0], 1.01, places=5)
                else:
                    self.assertIsNone(joint["samples"][0])
                self.assertEqual(self.grade(run.name)["status"], expected)

    def test_missing_nominal_draw_invalidates_ambiguous_control_without_native_tool(self):
        self.make_reports(n=3)
        last_27 = next(c for c in self.reports["mc_fixed"]["corners"]
                       if c["temperature_c"] == 27 and c["monte_carlo"]["sample_index"] == 2)
        last_27["status"] = "error"
        self.write_logs()

        def scripted_yield(doc, sample_path, klt_bin):
            sample_path.write_text(json.dumps(doc))
            rows = []
            for m in doc["measurements"]:
                name = m["name"]
                if name.endswith(".missing_fail"):
                    rows.append({
                        "name": name, "status": "pass",
                        "yield": {"empirical": {"n": 600, "estimate": 599 / 600,
                                                "confidence_interval": {"low": 0.990749, "high": 0.999958}}},
                        "negative_control": {"verdict": "not_detected"} if "negative_control" in m else None,
                    })
                elif name.endswith(".missing_pass"):
                    rows.append({
                        "name": name, "status": "pass",
                        "yield": {"empirical": {"n": 600, "estimate": 1.0,
                                                "confidence_interval": {"low": 0.993871, "high": 1.0}}},
                        "negative_control": {"verdict": "detected"} if "negative_control" in m else None,
                    })
                else:
                    rows.append({
                        "name": name, "status": "pass",
                        "yield": {"empirical": {"n": 599 if name.endswith("_27c") else 600, "estimate": 1.0,
                                                "confidence_interval": {"low": 0.993861, "high": 1.0}}},
                        "negative_control": ({
                            "verdict": "detected",
                            "yield": {"empirical": {"n": 600, "estimate": 591 / 600,
                                                    "confidence_interval": {"low": 0.971717, "high": 0.993119}}},
                        } if "negative_control" in m else None),
                    })
            return {"status": "pass", "measurements": rows}

        self.grader.stop()
        with patch.object(run_mc_klt, "run_yield", side_effect=scripted_yield):
            self.assertEqual(self.record(), 0)
        grade = self.grade()
        self.assert_inconclusive(grade)
        for row in grade["measurements"]:
            if row["name"].endswith("_27c"):
                self.assertEqual(row["negative_control"]["klt_verdict"], "detected")
                self.assertEqual(row["negative_control"]["verdict"], "inconclusive")
                self.assertEqual(row["requested_draw_yield_bounds"]["missing_fail"]["negative_control_verdict"],
                                 "not_detected")
        md = (self.root / "records/test-run.md").read_text()
        self.assertIn("legacy-deck control comparison inconclusive", md)
        self.assertIn("not_detected", md)

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_two_failed_controls_with_366_missing_or_within_limit(self):
        klt = self.passing_nominal_with_native_grader(n=368)
        controls = self.reports["mc_mf"]["corners"]
        for corner in controls[:2]:
            peak = next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")
            peak["value"] += 2 * run_mc_klt.GRADING_LSB_V
        self.write_logs()
        for status, count, raw in (("error", 2, "detected"), ("pass", 368, "not_detected")):
            with self.subTest(status=status):
                run = self.run.with_name(f"control-{status}")
                shutil.copytree(self.inputs, run / "inputs")
                for corner in controls[2:]:
                    corner["status"] = status
                self.assertEqual(self.record(run, klt_bin=klt), 0)
                grade = self.grade(run.name)
                self.assertEqual(grade["status"], "insufficient_evidence")
                self.assertEqual(grade["mismatch_controls"]["legacy_control_draws"],
                                 {"measurable": count, "requested": 368})
                comparisons = [row["negative_control"] for row in grade["measurements"] if row.get("negative_control")]
                self.assertEqual(len(comparisons), 3)
                for ctl in comparisons:
                    self.assertEqual(ctl.get("klt_verdict", ctl["verdict"]), raw)
                    self.assertEqual(ctl["verdict"], "inconclusive" if count == 2 else raw)
                if count == 2:
                    self.assertEqual(grade["klt_status"], "pass")

    def test_missing_grader_leaves_run_id_available_for_retry(self):
        self.grader.stop()
        with self.assertRaisesRegex(SystemExit, "cannot grade the campaign"):
            self.record()
        self.assertFalse((self.root / "records/test-run.md").exists())
        self.assertFalse((self.root / "netlist-snapshots/test-run.spice").exists())
        self.assertTrue((self.inputs / run_mc_klt.FIXED_REQUEST).exists())

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_sparse_nominal_rows_preserve_observations_and_qualified_failures(self):
        klt = self.passing_nominal_with_native_grader(n=368)
        cold = self.reports["mc_fixed"]["corners"][0]
        self.assertEqual(cold["temperature_c"], -40)
        for corner in [cold, *self.reports["mc_mf"]["corners"]]:
            next(m for m in corner["measurements"] if m["name"] == "vtop_p_1")["value"] += 0.010
        self.write_logs()
        for temp, usable in ((125, 0), (125, 1), (27, 0)):
            with self.subTest(temp=temp, usable=usable):
                for corner in self.reports["mc_fixed"]["corners"]:
                    missing = corner["temperature_c"] == temp and corner["monte_carlo"]["sample_index"] >= usable
                    corner["status"] = "error" if missing else "pass"
                run = self.run.with_name(f"sparse-{temp}-{usable}")
                shutil.copytree(self.inputs, run / "inputs")
                self.assertEqual(self.record(run, klt_bin=klt), 0)
                report = self.grade(run.name)
                rows = {m["name"]: m for m in report["measurements"]}
                samples = json.loads((self.yields / f"{run.name}.samples.json").read_text())
                archive = {m["name"]: m["samples"] for m in samples["measurements"]}
                md = (self.root / "records" / f"{run.name}.md").read_text()
                self.assertEqual(len(rows), 9)
                self.assertEqual(rows.keys(), archive.keys())
                self.assertEqual(self.root / report["samples"], run / "grader-input.json")
                submitted = json.loads((run / "grader-input.json").read_text())
                self.assertEqual(len(submitted["measurements"]), 6)
                self.assertTrue(all(not m["name"].endswith(f"_{temp}c") for m in submitted["measurements"]))
                for metric in ("dnl", "inl", "joint"):
                    name = f"sampled_{metric}_max_lsb_{temp}c"
                    row = rows[name]
                    self.assertEqual(len(archive[name]), 368)
                    self.assertEqual(archive[name].count(None), 368 - usable)
                    self.assertEqual(row["status"], "insufficient_evidence")
                    self.assertEqual(row["n"], usable)
                    self.assertIsNone(row["yield"]["empirical"]["confidence_interval"])
                    self.assertIsNone(row["klt_status"])
                    self.assertIn(f"| `{name}` | insufficient_evidence | {usable} | unavailable", md)
                cold_row = rows["sampled_dnl_max_lsb_-40c"]
                self.assertLess(cold_row["yield"]["empirical"]["confidence_interval"]["low"], 0.99)
                if temp == 27:
                    self.assertEqual(cold_row["klt_status"], "fail")
                    self.assertEqual(report["status"], "insufficient_evidence")
                    self.assertEqual(rows["sampled_dnl_max_lsb_27c"]["negative_control"]["verdict"], "inconclusive")
                else:
                    self.assertEqual(cold_row["status"], "fail")
                    self.assertEqual(report["status"], "fail")

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_sparse_control_and_mixed_metric_counts_keep_available_intervals(self):
        klt = self.passing_nominal_with_native_grader(n=3)
        self.write_logs()
        # One hot draw has an ambiguous DNL and a definite INL failure. Joint is decided.
        hot = [c for c in self.reports["mc_fixed"]["corners"] if c["temperature_c"] == 125]
        volts = TestRoundingAwareDecisions.plate_voltages(extra_inl_lsb=1.2)
        hot[0]["measurements"] = [{"name": name, "value": value} for name, value in volts.items()]
        self.write_log("mc_fixed", hot[0], ".5e")
        hot[2]["status"] = "error"
        for corner in self.reports["mc_mf"]["corners"][1:]:
            corner["status"] = "error"
        self.assertEqual(self.record(klt_bin=klt), 0)
        report = self.grade()
        rows = {m["name"]: m for m in report["measurements"]}
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertEqual(report["klt_measurement_count"], 8)
        for metric, n in (("dnl", 1), ("inl", 2), ("joint", 2)):
            row = rows[f"sampled_{metric}_max_lsb_125c"]
            self.assertEqual(row["n"], n)
            self.assertEqual(row["yield"]["empirical"]["confidence_interval"] is None, n == 1)
            matched = rows[f"sampled_{metric}_max_lsb_27c"]
            self.assertIsNotNone(matched["yield"]["empirical"]["confidence_interval"])
            self.assertEqual(matched["negative_control"], {"verdict": "inconclusive", "n": 1})

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_one_requested_draw_preserves_all_rows_without_a_native_grade(self):
        klt = self.passing_nominal_with_native_grader(n=1)
        self.write_logs()
        self.assertEqual(self.record(klt_bin=klt), 0)
        report = self.grade()
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIsNone(report["klt_status"])
        self.assertEqual(report["klt_measurement_count"], 0)
        self.assertEqual(len(report["measurements"]), 9)
        self.assertTrue(all(row["n"] == 1 and row["klt_status"] is None for row in report["measurements"]))
        self.assertFalse((self.run / "grader-input.json").exists())

    @unittest.skipUnless(os.environ.get("CDAC_KLT_YIELD_BIN"), "requires the pinned native yield tool")
    def test_grader_execution_error_rolls_back_and_can_retry(self):
        klt = self.passing_nominal_with_native_grader(n=2)
        self.write_logs()
        self.reports["mc_fixed"]["corners"][0]["status"] = "error"
        with self.assertRaisesRegex(SystemExit, "klt yield failed"):
            self.record(klt_bin=Path(shutil.which("false")))
        self.assertFalse((self.run / "grader-input.json").exists())
        self.assertTrue(self.inputs.is_dir())
        self.assertTrue((self.root / "mc_fixed.json").is_file())
        for directory in ("records", "netlist-snapshots", "yield-reports"):
            self.assertFalse(any((self.root / directory).glob("test-run.*")))
        self.assertEqual(self.record(klt_bin=klt), 0)
        self.assertEqual(len(self.grade()["measurements"]), 9)

    def test_sampled_inl_can_miss_full_code_peak(self):
        mc = run_mc_klt.run_mc
        errors = [sum((0.3 if bit % 2 == 0 else -0.3) for bit in range(8) if code & (1 << bit))
                  for code in range(512)]
        for corner in self.reports["mc_fixed"]["corners"]:
            for m in corner["measurements"]:
                side, code = m["name"].split("_")[1:]
                code = int(code)
                m["value"] = (code * mc.ARRAY_IDEAL_STEP_V + errors[code] * run_mc_klt.GRADING_LSB_V
                              if side == "p" else 0)
        self.write_logs()
        self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        sampled = next(m for m in doc["measurements"] if m["name"] == "sampled_inl_max_lsb_27c")
        self.assertAlmostEqual(sampled["samples"][0], 0.30)
        self.assertAlmostEqual(abs(errors[170]), 1.20)
        md = (self.root / "records/test-run.md").read_text()
        self.assertIn("22 of 512", md)
        self.assertNotIn("worst-case per draw", md)

    def test_joint_yield_grades_both_limits_on_the_same_draw(self):
        mc = run_mc_klt.run_mc
        for corner in self.reports["mc_fixed"]["corners"]:
            i = corner["monte_carlo"]["sample_index"]
            for m in corner["measurements"]:
                side, code = m["name"].split("_")[1:]
                code = int(code)
                # A slope error fails DNL only. A broad peak away from
                # any measured unit step fails INL only.
                error = (1.1 * code if i == 0 else (1.1 if code in (127, 128) else 0))
                m["value"] = code * mc.ARRAY_IDEAL_STEP_V + error * run_mc_klt.GRADING_LSB_V if side == "p" else 0
        self.write_logs()
        self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        by_name = {m["name"]: m["samples"] for m in doc["measurements"]}
        for point in ("-40c", "27c", "125c"):
            for metric in ("dnl", "inl"):
                vals = by_name[f"sampled_{metric}_max_lsb_{point}"]
                self.assertEqual(sum(v <= 1 for v in vals), len(vals) // 2)
            self.assertTrue(all(v > 1 for v in by_name[f"sampled_joint_max_lsb_{point}"]))

    def test_completed_record_is_immutable_on_retry(self):
        self.assertEqual(self.record(), 0)
        first = {p: p.read_bytes() for base in (self.run, self.yields, self.root / "records",
                                                 self.root / "netlist-snapshots")
                 for p in base.rglob("*") if p.is_file()}
        self.reports["mc_fixed"]["corners"][0]["measurements"][0]["value"] += 0.5
        with self.assertRaisesRegex(SystemExit, "fresh run ID"):
            self.record()
        self.write_logs()
        correction = self.run.with_name("corrected")
        shutil.copytree(self.inputs, correction / "inputs")
        self.assertEqual(self.record(correction, self.run.name), 0)
        self.assertIn("**Supersedes**: test-run", (self.root / "records/corrected.md").read_text())
        self.assertEqual({p: p.read_bytes() for p in first}, first)

    def test_correction_replays_published_reports_without_worker_files(self):
        self.assertEqual(self.record(), 0)
        correction = self.run.with_name("corrected")
        shutil.copytree(self.inputs, correction / "inputs")
        reports = [self.run / stem / "report.json" for stem in self.reports]
        for stem in self.reports:
            shutil.rmtree(self.root / stem)

        self.assertEqual(run_mc_klt.cmd_record(correction, "", self.run.name, None, *reports), 0)
        self.assertEqual(self.grade(correction.name), self.grade())
        self.assertIn("**Supersedes**: test-run", (self.root / "records/corrected.md").read_text())
        for stem in self.reports:
            for name in ("report.json", "execution.zip"):
                self.assertEqual((correction / stem / name).read_bytes(), (self.run / stem / name).read_bytes())

    def test_record_refuses_run_dir_outside_klt_sim_before_writing(self):
        self.assertEqual(self.record(), 0)
        correction = self.root / "manual-collection" / "correction-2"
        shutil.copytree(self.inputs, correction / "inputs")
        reports = [self.run / stem / "report.json" for stem in self.reports]
        with self.assertRaisesRegex(SystemExit, "direct child of .*klt-sim"):
            run_mc_klt.cmd_record(correction, "", self.run.name, None, *reports)
        self.assertEqual(list(correction.iterdir()), [correction / "inputs"])
        self.assertFalse((self.root / "records/correction-2.md").exists())

    def test_correction_rechecks_archived_measurements_before_publication(self):
        self.assertEqual(self.record(), 0)
        correction = self.run.with_name("corrected")
        shutil.copytree(self.inputs, correction / "inputs")
        reports = [self.run / stem / "report.json" for stem in self.reports]
        copied_member = self.root / "copied-zero"
        shutil.copytree(reports[-1].parent, copied_member)
        reports[-1] = copied_member / "report.json"
        report = json.loads(reports[-1].read_bytes())
        report["corners"][-1]["measurements"][0]["value"] += 0.5
        reports[-1].write_text(json.dumps(report))
        shutil.rmtree(self.root / "mc_zero")

        with self.assertRaisesRegex(SystemExit, "mc_zero.*reported measurements differ"):
            run_mc_klt.cmd_record(correction, "", self.run.name, None, *reports)
        self.assertEqual(list(correction.iterdir()), [correction / "inputs"])
        self.assertFalse((self.root / "records/corrected.md").exists())

    def test_interrupted_record_can_retry_and_preserves_collected_report(self):
        dest = self.run / "mc_fixed/report.json"
        dest.parent.mkdir()
        original = json.dumps(self.reports["mc_fixed"]).encode()
        dest.write_bytes(original)
        with patch.object(run_mc_klt, "run_yield", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.record()
        self.assertEqual(dest.read_bytes(), original)
        self.assertFalse((self.run / "mc_mf/report.json").exists())
        self.assertEqual(self.record(), 0)
        for stem, report in self.reports.items():
            with zipfile.ZipFile(self.run / stem / "execution.zip") as archive:
                self.assertEqual(len(archive.namelist()), 2 * len(report["corners"]))
                for corner in report["corners"]:
                    path = f'{corner["temperature_c"]:g}C/mc{corner["monte_carlo"]["sample_index"]}.cir'
                    self.assertEqual(archive.read(path), Path(corner["artifacts"]["deck"]).read_bytes())

    def test_preserves_hash_of_equivalent_deck_with_original_header(self):
        body = self.inputs / run_mc_klt.FIXED_BODY
        body.write_bytes(b"* prior single-array header\n" + body.read_bytes())
        original_sha = run_mc_klt.evidence.sha256_bytes_file(body)
        self.assert_refused("mc_fixed.*netlist_sha256")
        for stem in ("mc_fixed", "mc_zero"):
            self.reports[stem]["environment"]["netlist_sha256"] = original_sha
        self.assertEqual(self.record(), 0)
        self.assertEqual((self.root / "netlist-snapshots/test-run.spice").read_bytes(), body.read_bytes())

    def test_matched_control_and_worker_provenance(self):
        worker = {"pdk": {"variant": "sky130A", "stamp_scope": "executed",
                          "stamp_text": f"open_pdks {self.PDK_SHA}\nmagic {'a' * 40}"},
                  "simulator": {"version_banner": "** ngspice-47 : simulator"}}
        self.reports["mc_fixed"]["environment"]["remote"] = {"fleet": [
            {"job_id": job, "worker_environment": worker} for job in ("nom-a", "nom-b")]}
        self.reports["mc_mf"]["environment"]["remote"] = {"job_id": "ctrl", "worker_environment": worker}
        self.reports["mc_zero"]["environment"]["remote"] = {"job_id": "off", "worker_environment": worker}
        self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        measurements = {m["name"]: m for m in doc["measurements"]}
        grade = self.grade()
        self.assertEqual(grade["status"], "pass")
        self.assertEqual(grade["mismatch_controls"]["reasons"], [])
        self.assertEqual(set(grade["mismatch_controls"]["executed_pdks"].values()), {f"sky130A @ {self.PDK_SHA}"})
        for metric in ("dnl", "inl", "joint"):
            matched = measurements[f"sampled_{metric}_max_lsb_27c"]
            self.assertNotIn(f"sampled_{metric}_max_lsb_pooled", measurements)
            self.assertEqual(matched["samples"], matched["negative_control"]["samples"])
            self.assertEqual(sum(v <= 1 for v in matched["samples"]), 1)
            self.assertEqual(matched["source_corners"], ["tt_mm/27.0C/vdd=1.8"])
            for temp in (-40, 125):
                point = measurements[f"sampled_{metric}_max_lsb_{temp}c"]
                self.assertNotIn("negative_control", point)
                self.assertEqual(len(point["samples"]), 2)
        md = (self.root / "records" / "test-run.md").read_text()
        for metric in ("DNL", "INL"):
            self.assertRegex(md, rf"{metric}: detected \(disabled peaks \[.*?\] LSB, 2 distinct enabled peaks\)")
            self.assertIn(f"{metric}: 5/6 (83.33%)", md)
        for value in ("nom-a, nom-b", "ctrl", f"- PDK: sky130A @ {self.PDK_SHA}", "- ngspice: ngspice-47",
                      "as run by the executing worker", self.reports["mc_mf"]["environment"]["netlist_sha256"]):
            self.assertIn(value, md)

    def test_inconclusive_when_members_or_shards_lack_a_matching_executed_revision(self):
        for i, (member, change) in enumerate((
            ("mc_mf", {"stamp_text": "open_pdks " + "a" * 40}),
            ("mc_zero", {"stamp_text": "open_pdks unknown"}),
            ("mc_zero", {"models_staged": True, "stamp_scope": "image"}),
            ("mc_fixed", {"stamp_text": "open_pdks " + "a" * 40}),
            ("mc_fixed", {"stamp_text": ""}),
        )):
            with self.subTest(member=member, change=change):
                env = self.reports[member]["environment"]
                pdk = env["remote"]["worker_environment"]["pdk"]
                changed = {"worker_environment": {"pdk": {**pdk, **change}}}
                remote = {"fleet": [env["remote"], changed]} if member == "mc_fixed" else changed
                run = self.run.with_name(f"revision-{i}")
                shutil.copytree(self.inputs, run / "inputs")
                with patch.dict(env, remote=remote):
                    self.assertEqual(self.record(run), 0)
                grade = self.grade(run.name)
                self.assert_inconclusive(grade)
                for row in grade["measurements"]:
                    if row["negative_control"]:
                        self.assertEqual(row["negative_control"]["verdict"], "inconclusive")
                self.assertTrue((run / member / "execution.zip").is_file())

    def test_consensus_on_an_unprobed_model_cannot_confirm_the_campaign(self):
        for report in self.reports.values():
            worker = report["environment"]["remote"]["worker_environment"]
            worker["pdk"]["stamp_text"] = "open_pdks " + "a" * 40
        self.assertEqual(self.record(), 0)
        report = self.grade()
        self.assert_inconclusive(report)
        self.assertIn("f6eeac7", " ".join(report["mismatch_controls"]["reasons"]))

    def test_missing_listed_worker_invalidates_the_grade(self):
        env = self.reports["mc_fixed"]["environment"]
        env["remote"] = {"job_ids": ["first", "second"], "fleet": [{"job_id": "first", **env["remote"]}]}
        self.assertEqual(self.record(), 0)
        self.assert_inconclusive(self.grade())
        self.assertIsNone(self.grade()["mismatch_controls"]["executed_pdks"]["mc_fixed"])

    def test_missing_worker_attribution_is_labelled(self):
        for report in self.reports.values():
            del report["environment"]["remote"]
        (self.inputs / "submitter.json").write_text(json.dumps({"pdk": "saved submitter PDK", "ngspice": "ngspice-46"}))
        self.assertEqual(self.record(), 0)
        md = (self.root / "records" / "test-run.md").read_text()
        self.assert_inconclusive(self.grade())
        self.assertIn("submitting host (worker environment unknown)", md)
        self.assertIn("- PDK: saved submitter PDK", md)
        self.assertIn("mc_fixed worker jobs: unreported", md)
        self.assertNotIn("sw_mm_cmim", next(line for line in md.splitlines() if "**Claim**" in line))
        self.assertIn("Step 0", next(line for line in md.splitlines() if "sw_mm_cmim" in line))

    def test_batch_set_receives_snapshots(self):
        with patch.object(run_mc_klt, "REQUEST_DIR", self.inputs), patch.object(run_mc_klt, "KLT_SIM_DIR", self.root), \
                patch.object(run_mc_klt.evidence, "new_record_id", return_value="submitted"), \
                patch.object(run_mc_klt.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "{}", "")) as submit:
            self.assertEqual(run_mc_klt.cmd_run(2, 41, 600, 2), 0)
        argv = submit.call_args.args[0]
        for name, body, _, _ in run_mc_klt.MEMBERS:
            snapshot = self.root / "submitted" / "inputs"
            self.assertIn(str(snapshot / name), argv)
            self.assertEqual((snapshot / body).read_bytes(), (self.inputs / body).read_bytes())


    def test_measurable_draws_require_both_marginals_on_the_same_draw(self):
        self.make_reports(n=3)
        # Each draw has one ambiguous marginal and one definite failure.
        offsets = (
            {1: 1.0002, 127: 1.2, 128: 1.2},
            {63: -0.65, 64: 0.65, 127: 1.0002, 128: 1.0002},
        )
        for stem in ("mc_fixed", "mc_mf"):
            for corner in self.reports[stem]["corners"]:
                index = corner["monte_carlo"]["sample_index"]
                if corner["temperature_c"] != 27 or index >= len(offsets):
                    continue
                for m in corner["measurements"]:
                    _, side, code = m["name"].split("_")
                    c = int(code)
                    m["value"] = 0.9 + (c if side == "p" else 511 - c) * 1.8 / 512
                    if side == "p":
                        m["value"] += offsets[index].get(c, 0) * run_mc_klt.GRADING_LSB_V
                self.write_log(stem, corner, ".5e")

        # The counts come from draw decisions, independently of confidence bounds.
        with patch.object(run_mc_klt, "nominal_yield_bounds", return_value={}):
            self.assertEqual(self.record(), 0)
        controls = self.grade()["mismatch_controls"]
        counts = controls["decided_by_metric"]
        for name, totals, decided in (
            ("nominal", controls["nominal_draws_by_temp_c"]["27"], counts["nominal_by_temp_c"]["27"]),
            ("legacy", controls["legacy_control_draws"], counts["legacy_control"]),
        ):
            with self.subTest(report=name):
                self.assertEqual(decided, {"dnl": 2, "inl": 2, "joint": 3})
                self.assertEqual(totals, {"measurable": 1, "requested": 3})
        record = (self.root / "records/test-run.md").read_text()
        self.assertIn("1/3 draws with both marginals decided (DNL 2, INL 2, joint 3)", record)

    def test_per_metric_rounding_preserves_definite_inl_and_joint_failures(self):
        self.make_reports(n=3)
        # Draw 0 at 27 C: ambiguous DNL (~1.0002 LSB at 6 digits) + definite-fail INL (1.2 LSB).
        c0 = next(c for c in self.reports["mc_fixed"]["corners"]
                  if c["temperature_c"] == 27 and c["monte_carlo"]["sample_index"] == 0)
        for m in c0["measurements"]:
            side, code = m["name"].split("_")[1:]
            code = int(code)
            val = 0.9 + (code if side == "p" else 511 - code) * 1.8 / 512
            if side == "p" and code == 1:
                val += 1.0002 * run_mc_klt.GRADING_LSB_V
            if side == "p" and code in (127, 128):
                val += 1.2 * run_mc_klt.GRADING_LSB_V
            m["value"] = float(f"{val:.6g}")
        self.write_logs(".5e")

        def scripted_yield(doc, sample_path, klt_bin):
            sample_path.write_text(json.dumps(doc))
            rows = []
            for m in doc["measurements"]:
                name = m["name"]
                if name.endswith(".missing_fail"):
                    rows.append({
                        "name": name, "status": "fail",
                        "yield": {"empirical": {"n": 368, "estimate": 367 / 368,
                                                "confidence_interval": {"low": 0.984953, "high": 0.999931}}},
                        "negative_control": {"verdict": "detected"} if "negative_control" in m else None,
                    })
                elif name.endswith(".missing_pass"):
                    rows.append({
                        "name": name, "status": "pass",
                        "yield": {"empirical": {"n": 368, "estimate": 1.0,
                                                "confidence_interval": {"low": 0.990026, "high": 1.0}}},
                        "negative_control": {"verdict": "detected"} if "negative_control" in m else None,
                    })
                else:
                    has_fail = any(v is not None and v > 1.0 for v in m["samples"])
                    rows.append({
                        "name": name, "status": "fail" if has_fail else "pass",
                        "negative_control": {"verdict": "detected"} if "negative_control" in m else None,
                    })
            overall = "fail" if any(r["status"] == "fail" for r in rows) else "pass"
            return {"status": overall, "measurements": rows}

        self.grader.stop()
        with patch.object(run_mc_klt, "run_yield", side_effect=scripted_yield):
            self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        samples_by_name = {m["name"]: m["samples"] for m in doc["measurements"]}
        self.assertIsNone(samples_by_name["sampled_dnl_max_lsb_27c"][0])
        self.assertGreater(samples_by_name["sampled_inl_max_lsb_27c"][0], 1.1)
        self.assertGreater(samples_by_name["sampled_joint_max_lsb_27c"][0], 1.1)
        md = (self.root / "records" / "test-run.md").read_text()
        row = next(line for line in md.splitlines() if line.startswith("| tt_mm/27.0C/vdd=1.8 |"))
        columns = [cell.strip() for cell in row.strip("|").split("|")]
        self.assertEqual(columns[1], "3 / 3")
        grade = self.grade()
        by_name = {r["name"]: r for r in grade["measurements"]}
        self.assertEqual(by_name["sampled_dnl_max_lsb_27c"]["status"], "insufficient_evidence")
        self.assertIn("requested_draw_yield_bounds", by_name["sampled_dnl_max_lsb_27c"])
        self.assertEqual(by_name["sampled_inl_max_lsb_27c"]["status"], "fail")
        self.assertNotIn("requested_draw_yield_bounds", by_name["sampled_inl_max_lsb_27c"])
        self.assertEqual(by_name["sampled_joint_max_lsb_27c"]["status"], "fail")
        self.assertNotIn("requested_draw_yield_bounds", by_name["sampled_joint_max_lsb_27c"])
        self.assertEqual(grade["status"], "fail")

    def test_per_metric_rounding_applies_to_legacy_and_disabled_controls(self):
        # Legacy control draw 0: ambiguous DNL (~1.0002 LSB at 6 digits) + definite-fail INL (1.2 LSB).
        ctl0 = self.reports["mc_mf"]["corners"][0]
        for m in ctl0["measurements"]:
            side, code = m["name"].split("_")[1:]
            code = int(code)
            val = 0.9 + (code if side == "p" else 511 - code) * 1.8 / 512
            if side == "p" and code == 1:
                val += 1.0002 * run_mc_klt.GRADING_LSB_V
            if side == "p" and code in (127, 128):
                val += 1.2 * run_mc_klt.GRADING_LSB_V
            m["value"] = float(f"{val:.6g}")
        # Disabled control at -40 C: ambiguous DNL (~0.2495 LSB at 6 digits) + definite-pass INL (0.06 LSB).
        for corner in self.reports["mc_zero"]["corners"]:
            if corner["temperature_c"] == -40:
                for m in corner["measurements"]:
                    side, code = m["name"].split("_")[1:]
                    code = int(code)
                    val = 0.9 + (code if side == "p" else 511 - code) * 1.8 / 512
                    if side == "p":
                        val += code * 0.2495 * run_mc_klt.GRADING_LSB_V
                        if code in (127, 128):
                            val += 0.06 * run_mc_klt.GRADING_LSB_V
                    m["value"] = float(f"{val:.6g}")
        self.write_logs(".5e")
        self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        ctl_samples = {m["name"]: m["negative_control"]["samples"]
                       for m in doc["measurements"] if "negative_control" in m}
        self.assertIsNone(ctl_samples["sampled_dnl_max_lsb_27c"][0])
        self.assertGreater(ctl_samples["sampled_inl_max_lsb_27c"][0], 1.1)
        self.assertGreater(ctl_samples["sampled_joint_max_lsb_27c"][0], 1.1)
        grade = self.grade()
        by_name = {r["name"]: r for r in grade["measurements"]}
        self.assertEqual(by_name["sampled_dnl_max_lsb_27c"]["negative_control"]["verdict"], "inconclusive")
        self.assertEqual(by_name["sampled_inl_max_lsb_27c"]["negative_control"]["verdict"], "detected")
        self.assertEqual(by_name["sampled_joint_max_lsb_27c"]["negative_control"]["verdict"], "detected")
        act = grade["mismatch_controls"]["activity"]
        self.assertEqual(act["dnl"]["by_temp_c"]["-40"]["verdict"], "unconfirmed")
        self.assertEqual(act["dnl"]["by_temp_c"]["-40"]["disabled_peaks_lsb"], [None, None])
        self.assertEqual(act["inl"]["by_temp_c"]["-40"]["verdict"], "detected")
        for peak in act["inl"]["by_temp_c"]["-40"]["disabled_peaks_lsb"]:
            self.assertIsNotNone(peak)
            self.assertAlmostEqual(peak, 0.06, places=2)


class TestRoundingAwareDecisions(unittest.TestCase):
    """Printed-voltage rounding must not turn a failing draw into a pass (#1118 review)."""

    @staticmethod
    def plate_voltages(*, extra_inl_lsb: float = 0.0, dnl_error_v: float | None = None):
        mc = run_mc_klt.run_mc
        # A sub-nanovolt offset keeps every value from being a short exact decimal,
        # so full-precision logs really carry their 14 digits.
        jitter = {c: 1e-10 * (1 + (c * 7919) % 997) / 997 for c in mc.CODES_MC}
        vp = {c: 0.9 + c * 1.8 / 512 + jitter[c] for c in mc.CODES_MC}
        vn = {c: 0.9 + (511 - c) * 1.8 / 512 - jitter[c] for c in mc.CODES_MC}
        vp[1] += dnl_error_v if dnl_error_v is not None else 1.0008 * run_mc_klt.GRADING_LSB_V
        if extra_inl_lsb:
            vp[127] += extra_inl_lsb * run_mc_klt.GRADING_LSB_V
            vp[128] += extra_inl_lsb * run_mc_klt.GRADING_LSB_V
        return {f"vtop_{side}_{c}": plate[c] for side, plate in (("p", vp), ("n", vn)) for c in mc.CODES_MC}

    def draw(self, digits, limit=run_mc_klt.TARGET_LIMIT_LSB, **kwargs):
        tokens = {name: format(v, f".{digits - 1}e") for name, v in self.plate_voltages(**kwargs).items()}
        corner = {"status": "pass", "measurements": [{"name": k, "value": float(v)} for k, v in tokens.items()]}
        return run_mc_klt.parse_draw(corner, tokens, limit)

    def test_rounding_step_retains_trailing_zeros_and_exponent(self):
        for token, half_step in (("9.0e-1", 0.005), ("9.0000e-1", 0.000005),
                                 ("-0.000E+2", 0.05), ("0", 0.5)):
            with self.subTest(token=token):
                self.assertEqual(run_mc_klt._half_ulp(token), half_step)

    def test_full_precision_failure_is_decided(self):
        draw = self.draw(14)
        self.assertTrue(draw["ok"])
        self.assertGreater(draw["dnl"], 1.0)

    def test_six_digit_print_near_limit_is_not_a_pass(self):
        draw = self.draw(6)
        self.assertTrue(draw["ambiguous"])
        self.assertFalse(draw["ok"])

    def test_ambiguous_dnl_with_definite_inl_failure_decides_inl_and_joint(self):
        draw = self.draw(6, extra_inl_lsb=1.2)
        self.assertEqual(draw["decided"], {"dnl": False, "inl": True, "joint": True})
        self.assertEqual(draw["ambiguous_by_metric"], {"dnl": True, "inl": False, "joint": False})
        self.assertGreater(draw["inl"], 1.1)
        self.assertGreater(draw["joint"], 1.1)
        self.assertFalse(draw["ok"])
        self.assertTrue(draw["ambiguous"])

    def test_defined_lsb_divisor_passes_resolved_error_below_exact_lsb(self):
        self.assertEqual(run_mc_klt.GRADING_LSB_V, 2 * 1.8 / 1024)
        self.assertEqual(run_mc_klt.GRADING_LSB_V, 3.515625e-3)
        # 3.515610 mV is strictly inside 3.515625 mV (2*V_REF/1024) but above the rounded 3.5156 mV.
        draw = self.draw(14, dnl_error_v=3.51561e-3)
        self.assertTrue(draw["ok"])
        self.assertEqual(draw["decided"], {"dnl": True, "inl": True, "joint": True})
        self.assertLess(draw["dnl"], 1.0)
        self.assertLess(draw["inl"], 1.0)
        self.assertLess(draw["joint"], 1.0)
        # Historical replay path retains the stated rounded 3.5156 mV divisor.
        mc = run_mc_klt.run_mc
        vdiff = {c: c * mc.ARRAY_IDEAL_STEP_V + (3.51561e-3 if c == 1 else 0.0) for c in mc.CODES_MC}
        hist_dnl, _ = mc.dnl_inl_from_vdiff(vdiff)
        self.assertGreater(hist_dnl, 1.0)

    def test_disabled_control_limit_uses_its_own_threshold(self):
        draw = self.draw(6, run_mc_klt.ZERO_PEAK_LIMIT_LSB)
        self.assertFalse(draw["ambiguous"])


if __name__ == "__main__":
    unittest.main()
