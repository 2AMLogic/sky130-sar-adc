"""Archived deck equivalence and batch publication for the two #811 conversion targets."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
SOURCE = SIM / "full-conversion-transient"
sys.path.insert(0, str(SOURCE))
import replay_conversion as replay


class ReplayTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name) / "work"
        self.family = Path(scratch.name) / "family"
        for target, spec in replay.CAMPAIGNS.items():
            shutil.copytree(SOURCE / spec.archive / target, self.family / spec.archive / target)
            for folder, ext in (("records", "md"), ("netlist-snapshots", "spice")):
                (self.family / folder).mkdir(exist_ok=True)
                shutil.copyfile(SOURCE / folder / f"{target}.{ext}", self.family / folder / f"{target}.{ext}")
        self.latest = self.family / "records/LATEST"
        self.latest.write_text("existing.md\n")
        self.enterContext(patch.object(replay, "FAMILY", self.family))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_electrical_cards_match_historical_deck_assembly(self):
        # Generated independently with the local runners in the commits importing
        # each record (26766adf and 9a256a18), at the archived corners, normalizing
        # only the library root and dropping blank/comment lines.
        expected = {
            replay.GRID: (9, 175, "4bb8d8ded84afccceb7f85aa46c213f4ad691de44822072ac119649122e558ed"),
            replay.TRACE: (4, 325, "b0bcd82941f6e7ae65a70673ea3baa1710ffcc45e7df9ebc90d9edb53f214eae"),
        }
        for target, (count, probes, digest) in expected.items():
            with self.subTest(target=target):
                files = replay.make_inputs(target)
                request = json.loads(files["request.json"])
                self.assertEqual(request["backend"], "batch")
                self.assertGreaterEqual(request["batch"]["capacity_wait_s"], 600)
                self.assertEqual(len(request["decks"]), count)
                circuits = {}
                for unit in request["decks"]:
                    self.assertEqual(unit["inputs"], [{"path": "spiceinit", "name": ".spiceinit"}])
                    lines = files[unit["deck"]].splitlines()
                    self.assertEqual(sum(line.startswith(".meas ") for line in lines), probes)
                    circuits[unit["id"]] = "\n".join(line.strip() for line in lines
                                                     if line.strip() and not line.lstrip().startswith("*"))
                self.assertEqual(replay.evidence.sha256_text(json.dumps(circuits, sort_keys=True)), digest)
                self.assertEqual(files["spiceinit"].splitlines(), [
                    "set num_threads=1", "set ngbehavior=hsa", "set skywaterpdk",
                    "set ng_nomodcheck", "option noinit", "option klu",
                ])

    def fixture(self, target):
        """Exercise the real reader/writer in a private tree with synthetic batch metadata."""
        files = replay.make_inputs(target)
        out = self.work / target / "out"
        units = []
        for uid, _, _ in replay.campaign_units(target):
            name = f"{uid}.cir"
            prior = self.family / replay.CAMPAIGNS[target].archive / target / f"{uid}.log"
            lines = prior.read_text().splitlines(keepends=True)
            title = files[name].splitlines()[0]
            log = "".join(f"Circuit: {title}\n" if line.startswith("Circuit:") else line for line in lines)
            (out / uid).mkdir(parents=True)
            (out / uid / "stdout").write_text(log)
            (out / uid / "stderr").touch()
            units.append({"id": uid, "deck": name, "deck_sha256": replay.evidence.sha256_text(files[name]),
                          "stdout": f"{uid}/stdout", "stderr": f"{uid}/stderr", "engine_version": "47",
                          "exit_code": 0, "status": "pass", "timed_out": False})
        worker_build = {"version_banner": "** ngspice-47 : test fixture", "binary_sha256": "1" * 64}
        return {
            "backend": "batch", "mode": "decks", "engine": "ngspice", "status": "pass",
            "unit_count": len(units), "units": units,
            "environment": {"engine_host": "worker", "engine_build": worker_build, "remote": {
                "job_id": "fixture-job", "provider": "aws-batch-fleet", "state": "done", "exit_code": 0,
                "client_klt_version": "0.10.15", "runner_klt_version": "0.10.0",
                "capacity_wait": {"requested_s": 1800},
                "worker_environment": {
                    "pdk": {"variant": "sky130A", "stamp_scope": "executed", "models_staged": False,
                            "stamp_text": f"open_pdks {replay.OPEN_PDKS}"},
                    "simulator": dict(worker_build),
                },
            }},
        }

    def test_both_campaigns_publish_only_complete_unit_bound_results(self):
        for target, spec in replay.CAMPAIGNS.items():
            with self.subTest(target=target):
                report = self.fixture(target)
                rid = f"successor-{target}"
                with patch.object(replay.klt_sim, "submit") as submit:
                    replay.run(target, self.work, 1800, prepare_only=True)
                    submit.assert_not_called()
                # Use the normal completed-report cache, as after a restart.
                (self.work / target / "report.json").write_text(json.dumps(report))
                with patch.object(replay.evidence, "new_record_id", return_value=rid):
                    replay.run(target, self.work, 1800)
                record = (self.family / "records" / f"{rid}.md").read_text()
                self.assertIn(f"**Supersedes**: {target}", record)
                self.assertIn("fixture-job", record)
                self.assertIn("1" * 64, record)
                archive = self.family / spec.archive / rid
                self.assertEqual(json.loads((archive / "report.json").read_text()), report)
                self.assertEqual({p.stem for p in archive.glob("*.log")}, {u["id"] for u in report["units"]})
                self.assertEqual((self.family / "netlist-snapshots" / f"{rid}.spice").read_bytes(),
                                 (self.family / "netlist-snapshots" / f"{target}.spice").read_bytes())
                if target == replay.GRID:
                    self.assertIn("**Overall**: FAIL (0/9", record)
                    self.assertIn("worst absolute code error 124 LSB", record)
                    baseline = "tt_27c_1.80v"
                    self.assertIn(f"| `{baseline}` | Inputs within one LSB | inputs | 3 | 3 | +0 |", record)
                else:
                    self.assertIn("**Overall**: INFORMATIONAL", record)
                    self.assertIn("## `unbalanced-control@tt_27c_1.62v`", record)
                    self.assertIn("Decision/sign disagreements outside noise band | trials | 4 | 4 | +0", record)
                self.assertEqual(self.latest.read_text(), f"successor-{replay.GRID}.md\n")
                with self.assertRaisesRegex(ValueError, "already supersedes"):
                    replay.run(target, self.work, 1800)

    def test_foreign_incomplete_or_inconsistent_results_leave_no_successor(self):
        target = replay.GRID
        report = self.fixture(target)
        bad_log = self.work / target / "out" / report["units"][0]["stdout"]
        for field, wrong in (("deck_sha256", "0" * 64), ("engine_version", "46"), ("status", "timeout"),
                             ("stdout", report["units"][1]["stdout"]), ("input_sha256", {".spiceinit": "0" * 64})):
            with self.subTest(field=field), patch.dict(report["units"][0], {field: wrong}), \
                 patch.object(replay.klt_sim, "submit", return_value=report), self.assertRaises(ValueError):
                replay.run(target, self.work, 1800)
        for obj, fields in ((report, {"units": report["units"][:-1]}),
                            (report["environment"]["remote"]["worker_environment"]["pdk"], {"models_staged": True}),
                            (report["environment"]["engine_build"], {"binary_sha256": "a" * 64})):
            with self.subTest(fields=fields.keys()), patch.dict(obj, fields), \
                 patch.object(replay.klt_sim, "submit", return_value=report), self.assertRaises(ValueError):
                replay.run(target, self.work, 1800)
        bad_log.write_text(bad_log.read_text().replace("i_vdd ", "omitted "))
        with patch.object(replay.klt_sim, "submit", return_value=report), self.assertRaisesRegex(ValueError, "i_vdd"):
            replay.run(target, self.work, 1800)
        self.assertEqual(sorted(p.stem for p in (self.family / "records").glob("*.md")), sorted(replay.CAMPAIGNS))
        self.assertEqual(self.latest.read_text(), "existing.md\n")

    def test_archive_collision_rolls_back(self):
        target = replay.GRID
        report = self.fixture(target)
        (self.family / "netlist-snapshots/collision.spice").write_text("existing")
        with patch.object(replay.klt_sim, "submit", return_value=report), \
             patch.object(replay.evidence, "new_record_id", return_value="collision"), self.assertRaises(FileExistsError):
            replay.run(target, self.work, 1800)
        self.assertFalse((self.family / "corners/collision").exists())
        self.assertFalse((self.family / "records/collision.md").exists())
        self.assertEqual((self.family / "netlist-snapshots/collision.spice").read_text(), "existing")
        self.assertEqual(self.latest.read_text(), "existing.md\n")

    def test_source_hash_and_capacity_wait_checked_before_submit(self):
        (self.family / "netlist-snapshots" / f"{replay.GRID}.spice").write_text("changed")
        with patch.object(replay.klt_sim, "submit") as submit:
            with self.assertRaisesRegex(ValueError, "DUT netlist sha256"):
                replay.run(replay.GRID, self.work, 600)
            with self.assertRaisesRegex(ValueError, "capacity wait"):
                replay.run(replay.TRACE, self.work, 599)
            submit.assert_not_called()
