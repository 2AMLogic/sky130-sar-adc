"""PDK-free replay of the four digital STA requests through the documented driver.

Every run, minted or refused, must leave no `klt-sta-*` scratch directory
behind under the fixture's TMPDIR and must not touch an unrelated directory
with that prefix (issue #1405); `run_driver` checks that right after each
subprocess.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SIM = Path(__file__).resolve().parents[1]
STA = SIM / "digital-sta"
ARCHIVE = STA / "runs/20261017-194050-9522693"
NAMES = [f"{macro}.{case}.json" for macro in ("sar-sequencer", "top-glue")
         for case in ("12mhz", "negative-control-6ghz")]
UNRELATED = "klt-sta-unrelated"

MOCK_KLT = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

cmd, filename, *flags = sys.argv[1:]
assert cmd == "sta" and flags == ["--format", "json"]
path = Path(filename)
request = json.loads(path.read_text())
staged = Path(request["def"])
source = Path.cwd() / staged.relative_to(path.parent.parent)
assert staged.read_bytes() == source.read_bytes()
with open(os.environ["CALLS"], "a") as log:
    print(json.dumps([path.name, request]), file=log)
report = (Path(os.environ["REPORTS"]) / path.name).read_text()
fails = os.environ.get("MOCK_KLT_FAILS")
if fails == "error":
    sys.exit("klt sta: mock failure")
if fails == "garbage":
    report = "this is not JSON"
print(report)
"""


class DigitalStaRecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / "repo"
        self.sta = self.root / "sim/digital-sta"
        self.requests = self.sta / "requests"
        shutil.copytree(STA / "requests", self.requests)
        shutil.copytree(SIM / "harness", self.root / "sim/harness")
        shutil.copy2(STA / "corner-set.json", self.sta)
        self.driver = self.sta / "bin/run-record.py"
        self.driver.parent.mkdir()
        shutil.copy2(STA / "bin/run-record.py", self.driver)
        self.reports = self.tmp / "reports"
        shutil.copytree(ARCHIVE, self.reports)
        for name in NAMES:
            source = json.loads((self.requests / name).read_text())["def"]
            dest = (self.requests / source).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(STA / "requests" / source, dest)
        self.klt = self.tmp / "klt"
        self.klt.write_text(MOCK_KLT)
        self.klt.chmod(0o755)
        self.log = self.tmp / "calls.jsonl"
        self.unrelated = self.tmp / UNRELATED
        self.unrelated.mkdir()
        (self.unrelated / "keep").write_text("another run's scratch\n")

    def run_driver(self, klt_fails=""):
        env = dict(os.environ, KLT=str(self.klt), CALLS=str(self.log), REPORTS=str(self.reports),
                   TMPDIR=str(self.tmp), MOCK_KLT_FAILS=klt_fails)
        result = subprocess.run([sys.executable, "-I", self.driver], cwd=self.root,
                                env=env, text=True, capture_output=True)
        self.assertEqual(sorted(p.name for p in self.tmp.glob("klt-sta-*")), [UNRELATED], result.stderr)
        return result

    def assert_replay(self):
        result = self.run_driver()
        self.assertEqual(result.returncode, 0, result.stderr)
        rid = result.stdout.strip()
        run = self.sta / "runs" / rid
        self.assertTrue((self.sta / "records" / f"{rid}.md").is_file())
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([name for name, _ in calls], NAMES)
        for name, submitted in calls:
            saved = json.loads((run / "executed-requests" / name).read_text())
            self.assertEqual(saved, submitted)
            self.assertEqual(json.loads((run / name).read_text()), json.loads((ARCHIVE / name).read_text()))
            source = json.loads((self.requests / name).read_text())
            relative_def = (self.requests / source["def"]).resolve().relative_to(self.root)
            scratch, *suffix = Path(submitted["def"]).relative_to(self.tmp).parts
            self.assertTrue(scratch.startswith("klt-sta-"))
            self.assertEqual(Path(*suffix), relative_def)
            self.assertEqual(submitted, {**source, "def": submitted["def"]})

    def assert_refused(self, message):
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse(list((self.sta / "runs").glob("*")))
        self.assertFalse(list((self.sta / "records").glob("*")))

    def test_checked_in_request_pairs(self):
        self.assert_replay()

    def test_archived_requests_and_reports(self):
        # Recreate the source paths from this dated run so future reroutes can
        # update the live request pair without changing this historical replay.
        for name in NAMES:
            doc = json.loads((ARCHIVE / "executed-requests" / name).read_text())
            scratch, *suffix = Path(doc["def"]).relative_to("/tmp").parts
            self.assertTrue(scratch.startswith("klt-sta-"))
            dest = self.root.joinpath(*suffix)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SIM.parent.joinpath(*suffix), dest)
            doc["def"] = os.path.relpath(dest, self.requests)
            (self.requests / name).write_text(json.dumps(doc))
        self.assert_replay()

    def test_reroute_requires_both_requests_to_name_the_new_def(self):
        base, control = (self.requests / name for name in NAMES[2:])
        doc = json.loads(base.read_text())
        new_def = self.root / "layout/rerouted/top_glue.def"
        new_def.parent.mkdir()
        new_def.write_bytes((self.requests / doc["def"]).read_bytes() + b"\n")
        doc["def"] = os.path.relpath(new_def, self.requests)
        base.write_text(json.dumps(doc))
        self.assert_refused("top-glue: 12mhz and negative-control-6ghz requests")
        self.assertFalse(self.log.exists())

        control_doc = json.loads(control.read_text())
        control_doc["def"] = doc["def"]
        control.write_text(json.dumps(control_doc))
        self.assert_replay()

    def test_nested_and_extra_settings_must_match(self):
        control = self.requests / NAMES[1]
        original = control.read_text()
        for section, key, value in (("constraints", "clock_port", "CLKN"),
                                    ("pdk", "cell_library", "other"),
                                    (None, "spef", "other.spef")):
            with self.subTest(field=key):
                doc = json.loads(original)
                target = doc if section is None else doc[section]
                target[key] = value
                control.write_text(json.dumps(doc))
                self.assert_refused("sar-sequencer: 12mhz and negative-control-6ghz requests")
                self.assertFalse(self.log.exists())

    def test_shared_numbers_compare_by_value_but_not_with_booleans(self):
        base, control = (self.requests / name for name in NAMES[2:])
        for path, load in ((base, 1), (control, 1.0)):
            doc = json.loads(path.read_text())
            doc["constraints"]["output_load_pf"] = load
            path.write_text(json.dumps(doc))
        self.assert_replay()

        self.log.unlink()
        shutil.rmtree(self.sta / "runs")
        shutil.rmtree(self.sta / "records")
        doc["constraints"]["output_load_pf"] = True
        control.write_text(json.dumps(doc))
        self.assert_refused("top-glue: 12mhz and negative-control-6ghz requests")
        self.assertFalse(self.log.exists())

    def test_matching_requests_still_require_the_declared_corner_order(self):
        for name in NAMES[2:]:
            path = self.requests / name
            doc = json.loads(path.read_text())
            doc["pdk"]["corners"].reverse()
            path.write_text(json.dumps(doc))
        self.assert_refused("pdk.corners differs from corner-set.json")
        self.assertFalse(self.log.exists())

    def test_control_requires_negative_slack_and_setup_violations_at_every_corner(self):
        report = self.reports / NAMES[-1]
        original = report.read_text()
        for key in ("worst_slack_ns", "setup_violation_count"):
            with self.subTest(field=key):
                doc = json.loads(original)
                doc["corners"][-1][key] = 0
                report.write_text(json.dumps(doc))
                self.assert_refused("unexpected outcome top-glue negative-control-6ghz")

    def test_a_failing_klt_leaves_no_staged_def_behind(self):
        for mode, message in (("error", "klt sta sar-sequencer.12mhz.json failed rc=1"),
                              ("garbage", "json.decoder.JSONDecodeError")):
            with self.subTest(mode=mode):
                self.log.unlink(missing_ok=True)
                result = self.run_driver(klt_fails=mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertEqual([json.loads(line)[0] for line in self.log.read_text().splitlines()], NAMES[:1])


class DigitalStaTempdirTest(unittest.TestCase):
    def test_replay_with_symlinked_tmpdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            physical = Path(tmp) / "scratch"
            physical.mkdir()
            alias = Path(tmp) / "linked-tmp"
            alias.symlink_to(physical, target_is_directory=True)
            result = subprocess.run(
                [sys.executable, "-m", "unittest",
                 "test_digital_sta_record.DigitalStaRecordTest.test_checked_in_request_pairs"],
                cwd=SIM / "tests", env={**os.environ, "TMPDIR": str(alias)},
                text=True, capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
