"""The two #811 PVT targets use different DUTs, but the same five-code grid."""
import contextlib
import copy
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
FAMILY = SIM / "cdac-array-transfer"
sys.path.insert(0, str(FAMILY))
import replay_transfer as replay


class PrivateFamily(unittest.TestCase):
    """Render fixtures only in a private family copy. Never simulate or publish into sim/."""

    def setUp(self):
        self.contexts = contextlib.ExitStack()
        self.addCleanup(self.contexts.close)
        # The runner resolves its work directory, so hold the physical spelling of a symlinked TMPDIR.
        self.tmp = Path(self.contexts.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.family = self.tmp / "sim" / FAMILY.name
        for target in (replay.SPOT, replay.RATIFIED):
            for directory, suffix in (("records", "md"), ("netlist-snapshots", "spice")):
                dest = self.family / directory
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy(FAMILY / directory / f"{target}.{suffix}", dest)
            shutil.copytree(FAMILY / "corners" / target, self.family / "corners" / target)
        self.contexts.enter_context(patch.object(replay, "FAMILY", self.family))
        self.contexts.enter_context(patch.object(replay.transfer, "REPO_ROOT", self.tmp))
        self.contexts.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.work = self.tmp / "job"


class PrepareTest(PrivateFamily):
    """The live tree already holds both successors, so prepare against the two archived heads only."""

    def test_each_request_uses_its_own_frozen_fragment(self):
        for target in (replay.SPOT, replay.RATIFIED):
            with self.subTest(target=target):
                work = self.tmp / f"prepare-{target}"
                submit = patch.object(replay.klt_sim, "submit", side_effect=AssertionError)
                with submit, contextlib.redirect_stdout(io.StringIO()):
                    replay.run(target, work, 600, prepare_only=True)
                request = json.loads((work / "request.json").read_text())
                fragment = (FAMILY / "netlist-snapshots" / f"{target}.spice").read_bytes()
                self.assertEqual((work / request["netlist"]).read_bytes(),
                                 b".param vdd_val = 1.8\n" + fragment)
                self.assertEqual(request["analysis"], {"kind": "tran", "args": "0.5n 500n"})
                self.assertEqual(request["backend"], "batch")
                original = json.loads((FAMILY / "testbench/klt/request.json").read_text())
                self.assertEqual(request["measurements"], original["measurements"])
                self.assertEqual(request["options"]["ngspice_init"], [
                    line.partition(";")[0].strip() for line in (SIM / "spiceinit").read_text().splitlines()
                    if line.strip() and not line.startswith("*")
                ])
                self.assertEqual(request["corners"]["process"],
                                 ["ff", "fs", "sf", "ss", "tt"])
                self.assertIn("option klu", "\n".join(request["options"]["ngspice_init"]))
                self.assertFalse((work / "report.json").exists())


class LandedReplayTest(unittest.TestCase):
    """The live tree: each #811 PVT target has a batch successor whose archive re-qualifies."""

    def test_each_target_has_a_qualifying_successor_on_this_tree(self):
        for target in (replay.SPOT, replay.RATIFIED):
            with self.subTest(target=target):
                successor = replay.find_superseding_sibling(FAMILY / "records" / f"{target}.md")
                self.assertIsNotNone(successor)
                with self.assertRaisesRegex(ValueError, "already supersedes"):
                    replay.require_head(target)
                record = successor.read_text()
                self.assertIn(f"**Supersedes**: {target}", record)
                self.assertIn(replay.TARGET_PDK, record)
                self.assertIn("**Overall**: PASS", record)
                archive = FAMILY / "corners" / successor.stem
                report = json.loads((archive / "report.json").read_text())
                replay.worker_info(report, json.loads((archive / "request.json").read_text()),
                                   (archive / "tb_body.spice").read_text())
                self.assertEqual(len(replay.klt_sim.report_corners(report)), 9)
                self.assertEqual(len(list((archive / "decks").glob("*.cir"))), 9)
                comparison = json.loads((archive / "compare.json").read_text())
                self.assertTrue(comparison["passed"])
                self.assertEqual(comparison["pairs_compared"], 90)
                self.assertEqual(replay.pilot.load_baseline(successor.stem, FAMILY),
                                 replay.pilot.load_baseline(target, FAMILY))


class ReplayTest(PrivateFamily):
    def fixture(self, target):
        """Reuse baseline log bytes as *test* readings and synthetic worker metadata."""
        _, baseline, request, body = replay.replay_inputs(target)
        report = {
            "status": "pass", "corners": [],
            "provenance": {"input": {"content_hash": "sha256:" + replay.evidence.sha256_text(body)}},
            "environment": {
                "engine_host": "worker", "backend": {"resolved": "batch"},
                "engine_build": {"binary_sha256": "a" * 64, "version_banner": "ngspice-47"},
                "remote": {
                    "job_id": "fixture-only", "state": "done", "exit_code": 0,
                    "runner_klt_version": "0.10.0", "client_klt_version": "0.10.15",
                    "runner_netlist_closure": [{"sha256": replay.evidence.sha256_text(body)}],
                    "capacity_wait": {"requested_s": 1800},
                    "worker_environment": {
                        "simulator": {"binary_sha256": "a" * 64, "version_banner": "ngspice-47"},
                        "pdk": {"variant": "sky130A", "stamp_scope": "executed",
                                "stamp_text": "open_pdks " + replay.TARGET_PDK.split()[-1]},
                        "ngspice_init": {"lines": request["options"]["ngspice_init"]},
                    },
                },
            },
        }
        for cid, values in baseline.items():
            process, temp, supply = replay.corners.parse_corner_id(cid)
            out = self.work / "out" / cid
            out.mkdir(parents=True)
            log = out / "ngspice.log"
            shutil.copy(self.family / "corners" / target / f"{cid}.log", log)
            deck = out / "corner.cir"
            cards = [
                f".lib /opt/pdk/sky130A/libs.tech/combined/sky130.lib.spice {process}",
                f".include {self.work / 'tb_body.spice'}", f".temp {temp}",
                *(m["spice"] for m in request["measurements"]),
                ".control", f"alterparam vdd_val={supply:g}", "reset", "save all",
                "tran 0.5n 500n", "quit", ".endc", ".end",
            ]
            deck.write_text("\n".join(cards) + "\n")
            report["corners"].append({
                "process": process, "temperature_c": temp, "params": {"vdd_val": supply},
                "status": "pass", "engine_exit_code": 0, "artifacts": {"deck": str(deck), "log": str(log)},
                "measurements": [{"name": name, "value": value, "unit": "V", "status": "pass"}
                                 for name, value in values.items()],
            })
        return report

    def run_fixture(self, target, report):
        def submit(path, out, *, backend, capacity_wait_s, label):
            self.assertEqual(path, self.work / "request.json")
            self.assertEqual((out, backend, capacity_wait_s, label), (self.work / "out", "batch", 1800, target))
            (self.work / "report.json").write_text(json.dumps(report))
            return report

        with patch.object(replay.klt_sim, "submit", side_effect=submit):
            return replay.run(target, self.work, 1800)

    def prepare_fixture(self, target):
        replay.run(target, self.work, 1800, prepare_only=True)
        return self.fixture(target)

    def assert_published(self, target, metric):
        report = self.prepare_fixture(target)
        self.assertEqual(self.run_fixture(target, report), 0)
        successor = replay.find_superseding_sibling(self.family / "records" / f"{target}.md")
        record = successor.read_text()
        self.assertIn(metric, record)
        self.assertIn(replay.TARGET_PDK, record)
        self.assertIn("a" * 64, record)
        self.assertIn("fixture-only", record)
        self.assertIn("0.10.15 / 0.10.0", record)
        self.assertIn(f"**Supersedes**: {target}", record)
        self.assertIn("**Overall**: PASS", record)
        archive = self.family / "corners" / successor.stem
        self.assertEqual(len(list((archive / "decks").glob("*.cir"))), 9)
        self.assertEqual(replay.pilot.load_baseline(successor.stem, self.family),
                         replay.pilot.load_baseline(target, self.family))
        self.assertEqual((self.family / "netlist-snapshots" / f"{successor.stem}.spice").read_bytes(),
                         (self.family / "netlist-snapshots" / f"{target}.spice").read_bytes())
        comparison = json.loads((archive / "compare.json").read_text())
        self.assertEqual(comparison["pairs_compared"], 90)
        self.assertEqual(comparison["max_abs_delta_v"], 0)
        with self.assertRaisesRegex(ValueError, "already supersedes"):
            replay.run(target, self.work, 1800)

    def test_august_record_uses_informational_spot_check(self):
        self.assert_published(replay.SPOT, "max |error| = 1.1656 mV")

    def test_october_record_reproduces_ratified_grade_and_binding_corner(self):
        self.assert_published(replay.RATIFIED, "smallest adjacent-code vdiff gap = 0.80505 V")

    def test_wrong_dut_and_short_capacity_wait_refused_before_submit(self):
        fragment = self.family / "netlist-snapshots" / f"{replay.SPOT}.spice"
        shutil.copy(self.family / "netlist-snapshots" / f"{replay.RATIFIED}.spice", fragment)
        with patch.object(replay.klt_sim, "submit", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                replay.run(replay.SPOT, self.work, 1800)
            with self.assertRaisesRegex(ValueError, "at least 600"):
                replay.run(replay.RATIFIED, self.work, 599)

    def test_pilot_report_without_executing_digest_cannot_qualify(self):
        report_path = FAMILY / "klt-sim/20261106-190301-7bdf8c4/report.json.gz"
        with gzip.open(report_path, "rt") as source:
            report = json.load(source)
        self.assertEqual(replay.pilot.compare(report, replay.pilot.load_baseline(replay.RATIFIED))["pairs_compared"], 90)
        _, _, request, body = replay.replay_inputs(replay.RATIFIED)
        with self.assertRaises(ValueError):
            replay.worker_info(report, request, body)

    def test_incomplete_wrong_or_mixed_worker_provenance_refused(self):
        report = self.prepare_fixture(replay.RATIFIED)
        _, _, req, body = replay.replay_inputs(replay.RATIFIED)
        for field, value in (
            ("environment.engine_build.binary_sha256", None),
            ("environment.engine_build.binary_sha256", "b" * 64),
            ("environment.engine_host", "local"),
            ("environment.remote.worker_environment.pdk.stamp_scope", "client"),
            ("environment.remote.worker_environment.pdk.stamp_text", "open_pdks wrong"),
            ("environment.remote.worker_environment.ngspice_init.lines", []),
            ("environment.remote.worker_environment.simulator.version_banner", "ngspice-46"),
            ("environment.remote.runner_netlist_closure", []),
            ("environment.remote.capacity_wait.requested_s", 599),
            ("environment.remote.runner_klt_version", None),
            ("environment.remote.client_klt_version", "unknown"),
            ("environment.remote.state", "failed"),
            ("provenance.input.content_hash", None),
        ):
            with self.subTest(field=field, value=value):
                edited = copy.deepcopy(report)
                *keys, last = field.split(".")
                obj = edited
                for key in keys:
                    obj = obj[key]
                obj[last] = value
                with self.assertRaises(ValueError):
                    replay.worker_info(edited, req, body)

    def test_failed_partial_or_duplicate_measurements_never_mint(self):
        report = self.prepare_fixture(replay.SPOT)
        for kind in ("missing point", "duplicate point", "wrong supply", "missing read",
                     "duplicate read", "failed read", "non-finite", "log disagreement"):
            with self.subTest(kind=kind):
                edited = copy.deepcopy(report)
                row = edited["corners"][0]
                readings = row["measurements"]
                if kind == "missing point":
                    edited["corners"].pop()
                elif kind == "duplicate point":
                    edited["corners"][-1] = row
                elif kind == "wrong supply":
                    row["params"]["vdd_val"] += 0.001
                elif kind == "missing read":
                    readings.pop()
                elif kind == "duplicate read":
                    readings[-1] = readings[0]
                elif kind == "failed read":
                    readings[0]["status"] = "error"
                elif kind == "non-finite":
                    readings[0]["value"] = float("nan")
                else:
                    readings[0]["value"] += 0.01
                with self.assertRaises(ValueError):
                    self.run_fixture(replay.SPOT, edited)
                self.assertEqual(len(list((self.family / "records").glob("*.md"))), 2)
                self.assertEqual(len(list((self.family / "corners").iterdir())), 2)

    def test_pre_admission_refusal_leaves_only_the_prepared_request(self):
        refusal = replay.klt_sim.SubmitError("no submitter")
        submit = patch.object(replay.klt_sim, "submit", side_effect=refusal)
        with submit, self.assertRaisesRegex(replay.klt_sim.SubmitError, "no submitter"):
            replay.run(replay.SPOT, self.work, 1800)
        self.assertTrue((self.work / "request.json").is_file())
        self.assertFalse((self.work / "report.json").exists())
        self.assertIsNone(replay.find_superseding_sibling(self.family / "records" / f"{replay.SPOT}.md"))

    def test_supersession_during_submission_cannot_fork_chain(self):
        report = self.prepare_fixture(replay.SPOT)

        def submit(*_args, **_kwargs):
            (self.family / "records/peer.md").write_text(f"- **Supersedes**: {replay.SPOT}\n")
            (self.work / "report.json").write_text(json.dumps(report))
            return report

        call = patch.object(replay.klt_sim, "submit", side_effect=submit)
        with call, self.assertRaisesRegex(ValueError, "peer.md already supersedes"):
            replay.run(replay.SPOT, self.work, 1800)
        self.assertEqual(len(list((self.family / "corners").iterdir())), 2)

    def test_changed_transient_window_in_worker_deck_refused(self):
        report = self.prepare_fixture(replay.SPOT)
        deck = Path(report["corners"][0]["artifacts"]["deck"])
        deck.write_text(deck.read_text().replace("tran 0.5n 500n", "tran 0.5n 499n"))
        with self.assertRaisesRegex(ValueError, "worker deck"):
            self.run_fixture(replay.SPOT, report)

    def test_failing_monotonicity_and_pilot_miss_are_recorded(self):
        report = self.prepare_fixture(replay.RATIFIED)
        row = report["corners"][0]
        readings = replay.klt_sim.corner_measurements(row)
        readings["vtop_p_256"] = 0.0
        for m in row["measurements"]:
            m["value"] = readings[m["name"]]
        Path(row["artifacts"]["log"]).write_text("".join(f"{k} = {v}\n" for k, v in readings.items()))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_fixture(replay.RATIFIED, report), 1)
        successor = replay.find_superseding_sibling(self.family / "records" / f"{replay.RATIFIED}.md")
        self.assertIn("**Overall**: FAIL", successor.read_text())
        self.assertIn("Pilot comparison: FAIL", successor.read_text())

    def test_publication_collision_preserves_existing_evidence(self):
        report = self.prepare_fixture(replay.SPOT)
        snapshot = self.family / "netlist-snapshots/collision.spice"
        snapshot.write_text("existing bytes")
        fixed_id = patch.object(replay.evidence, "new_record_id", return_value="collision")
        with fixed_id, self.assertRaises(FileExistsError):
            self.run_fixture(replay.SPOT, report)
        self.assertEqual(snapshot.read_text(), "existing bytes")
        self.assertFalse((self.family / "records/collision.md").exists())
        self.assertFalse((self.family / "corners/collision").exists())


class SymlinkedTmpdirTest(unittest.TestCase):
    """The fixtures must hold under either spelling of one temporary directory (#1409)."""

    def test_private_family_tests_pass_with_symlinked_tmpdir(self):
        module = Path(__file__).stem
        with tempfile.TemporaryDirectory() as tmp:
            physical = Path(tmp) / "physical"
            physical.mkdir()
            alias = Path(tmp) / "alias"
            alias.symlink_to(physical, target_is_directory=True)
            result = subprocess.run(
                [sys.executable, "-m", "unittest", f"{module}.PrepareTest", f"{module}.ReplayTest"],
                cwd=SIM / "tests", env={**os.environ, "TMPDIR": str(alias)},
                text=True, capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
