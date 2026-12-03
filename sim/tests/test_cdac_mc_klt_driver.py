"""Submission, report provenance and matched-PVT control checks for the CDAC fleet campaign."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "cdac-array-transfer"))

import run_mc_klt  # noqa: E402


def _write(d: Path, n: int, seed: int, control_seed: int | None = None):
    for name, sd in ((run_mc_klt.FIXED_REQUEST, seed), (run_mc_klt.CONTROL_REQUEST, control_seed or seed)):
        (d / name).write_text(json.dumps({"monte_carlo": {"n": n, "seed": sd}}))


class TestValidateRequests(unittest.TestCase):
    def test_matching_request_has_no_problems(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42)
            self.assertEqual(run_mc_klt.validate_requests(4, 42, Path(t)), [])

    def test_n_and_seed_mismatch_are_both_reported_per_request(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 368, 1)
            problems = run_mc_klt.validate_requests(1, 42, Path(t))
            self.assertEqual(len(problems), 2)
            self.assertTrue(all("n=368 seed=1" in p and "--n 1 --seed 42" in p for p in problems))

    def test_control_seed_drift_is_caught_and_missing_files_reported(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42, control_seed=7)
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 1)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 2)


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
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.run = self.root / "klt-sim" / "test-run"
        self.inputs = self.run / "inputs"
        self.inputs.mkdir(parents=True)
        self.yields = self.root / "yield-reports"
        self.enterContext(patch.object(run_mc_klt, "EXPERIMENT_DIR", self.root))
        self.enterContext(patch.object(run_mc_klt, "YIELD_DIR", self.yields))
        self.reports = {}
        for name, body, temps, _ in run_mc_klt.MEMBERS:
            shutil.copyfile(run_mc_klt.REQUEST_DIR / body, self.inputs / body)
            req = run_mc_klt.request(body, temps, n=2, seed=41)
            (self.inputs / name).write_text(json.dumps(req))
            stem = name.removesuffix(".request.json")
            corners = []
            for temp in temps:
                for i in range(2):
                    # Both decks have the same error at 27 C, other temperatures are ideal.
                    volts = {c: c * run_mc_klt.run_mc.ARRAY_IDEAL_STEP_V for c in run_mc_klt.run_mc.CODES_MC}
                    if temp == 27 and i == 1:
                        volts[1] += 0.02
                    corners.append({
                        "process": "tt_mm", "temperature_c": temp, "params": {"vdd_val": 1.8},
                        "monte_carlo": {"sample_index": i}, "status": "pass",
                        "measurements": [{"name": f"vtop_{s}_{c}", "value": volts[c] if s == "p" else 0}
                                         for c in volts for s in "pn"],
                    })
            self.reports[stem] = {"corners": corners, "environment": {
                "monte_carlo": req["monte_carlo"],
                "netlist_sha256": run_mc_klt.evidence.sha256_bytes_file(self.inputs / body),
            }}

    def record(self):
        paths = []
        for stem, report in self.reports.items():
            path = self.root / (stem + ".json")
            path.write_text(json.dumps(report))
            paths.append(path)
        return run_mc_klt.cmd_record(self.run, "", "", None, *paths)

    def assert_refused(self, pattern):
        with self.assertRaisesRegex(SystemExit, pattern):
            self.record()
        for path in (self.run / "mc_fixed", self.run / "mc_mf", self.yields,
                     self.root / "records", self.root / "netlist-snapshots"):
            self.assertFalse(path.exists(), path)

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
                self.assert_refused(f"{stem}.*zero measurable")

    def test_report_must_match_run_seed_and_sample_grid(self):
        nominal = self.reports["mc_fixed"]
        with patch.dict(nominal["environment"]["monte_carlo"], seed=1):
            self.assert_refused("mc_fixed.*Monte Carlo")
        with patch.dict(nominal, corners=nominal["corners"][1:]):
            self.assert_refused("mc_fixed.*PVT")

    def test_preserves_hash_of_equivalent_deck_with_original_header(self):
        body = self.inputs / run_mc_klt.FIXED_BODY
        body.write_bytes(b"* prior single-array header\n" + body.read_bytes())
        original_sha = run_mc_klt.evidence.sha256_bytes_file(body)
        self.assert_refused("mc_fixed.*netlist_sha256")
        self.reports["mc_fixed"]["environment"]["netlist_sha256"] = original_sha
        self.assertEqual(self.record(), 0)
        self.assertEqual((self.root / "netlist-snapshots/test-run.spice").read_bytes(), body.read_bytes())

    def test_matched_control_and_worker_provenance(self):
        worker = {"pdk": {"variant": "sky130A", "stamp_text": "open_pdks abc123"},
                  "simulator": {"version_banner": "** ngspice-47 : simulator"}}
        self.reports["mc_fixed"]["environment"]["remote"] = {"fleet": [
            {"job_id": job, "worker_environment": worker} for job in ("nom-a", "nom-b")]}
        self.reports["mc_mf"]["environment"]["remote"] = {"job_id": "ctrl", "worker_environment": worker}
        self.assertEqual(self.record(), 0)
        doc = json.loads((self.yields / "test-run.samples.json").read_text())
        measurements = {m["name"]: m for m in doc["measurements"]}
        for metric in ("dnl", "inl"):
            matched = measurements[f"{metric}_max_lsb_27c"]
            pooled = measurements[f"{metric}_max_lsb_pooled"]
            self.assertEqual(matched["samples"], matched["negative_control"]["samples"])
            self.assertEqual(sum(v <= 1 for v in matched["samples"]), 1)
            self.assertEqual(sum(v <= 1 for v in pooled["samples"]), 5)
            self.assertNotIn("negative_control", pooled)
            self.assertEqual(matched["source_corners"], ["tt_mm/27.0C/vdd=1.8"])
            for temp in (-40, 125):
                point = measurements[f"{metric}_max_lsb_{temp}c"]
                self.assertNotIn("negative_control", point)
                self.assertEqual(len(point["samples"]), 2)
        md = (self.root / "records" / "test-run.md").read_text()
        for value in ("nom-a, nom-b", "ctrl", "- PDK: sky130A @ abc123", "- ngspice: ngspice-47",
                      "as run by the executing worker", self.reports["mc_mf"]["environment"]["netlist_sha256"]):
            self.assertIn(value, md)

    def test_missing_worker_attribution_is_labelled(self):
        (self.inputs / "submitter.json").write_text(json.dumps({"pdk": "saved submitter PDK", "ngspice": "ngspice-46"}))
        self.assertEqual(self.record(), 0)
        md = (self.root / "records" / "test-run.md").read_text()
        self.assertIn("submitting host (worker environment unknown)", md)
        self.assertIn("- PDK: saved submitter PDK", md)
        self.assertIn("mc_fixed worker jobs: unreported", md)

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


if __name__ == "__main__":
    unittest.main()
