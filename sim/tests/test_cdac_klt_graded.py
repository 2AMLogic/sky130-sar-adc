"""Full-grid evidence regressions for the graded CDAC campaign."""

import copy
import io
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

BENCH = Path(__file__).resolve().parents[1] / "cdac-array-transfer"
sys.path.insert(0, str(BENCH))
import run_klt_graded as graded  # noqa: E402

ARCHIVE = BENCH / "klt-sim/20261122-103440-000e61e7/report.json"


def untagged_report():
    """Model the current request using the archived batch's values and limits."""
    report = json.loads(ARCHIVE.read_text())
    for measurement in report["measurements"]:
        if measurement["name"] in ("vref_ratio", "v_vrefn"):
            del measurement["spec_row"]
    return report


class GradedRecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Match the runner's resolved request path and the harness's deck keys.
        self.scratch = Path(tmp.name).resolve()
        self.work = self.scratch
        self.record_id = "test"
        self.report = untagged_report()
        self.client_stderr = ""
        self.decks = {
            c["artifacts"]["deck"]: (graded.REPO_ROOT / c["artifacts"]["deck"]).read_text()
            for c in self.report["corners"]
        }

    def record(self, *args, mode="--record"):
        # Isolate repeated calls in subtests, including append-only outputs.
        self.work = Path(tempfile.mkdtemp(dir=self.scratch)) / "sim/cdac-array-transfer"
        (self.work / "records").mkdir(parents=True)
        baseline = f"{graded.BASELINE_RECORD}.md"
        (self.work / "records" / baseline).symlink_to(BENCH / "records" / baseline)
        if mode == "--reanalyze":
            archive = self.work / "klt-sim" / args[0]
            archive.mkdir(parents=True)
            report = self.populate_decks(archive / "out")
            if args[0] == ARCHIVE.parent.name:
                (archive / "report.json").write_bytes(ARCHIVE.read_bytes())
            else:
                (archive / "report.json").write_text(json.dumps(report))
                (archive / "request-graded.json").write_bytes(graded.REQUEST.read_bytes())

        def submit_batch(argv):
            out = Path(argv[argv.index("-o") + 1])
            return 0, json.dumps(self.populate_decks(out)), self.client_stderr

        self.stdout = io.StringIO()
        with (
            patch.object(graded, "EXPERIMENT_DIR", self.work),
            patch.object(graded.klt_sim, "default_runner", side_effect=submit_batch) as submit,
            patch.object(graded.evidence, "new_record_id", return_value=self.record_id),
            redirect_stdout(self.stdout),
        ):
            self.status = graded.main([mode, *args])
        return submit

    def populate_decks(self, out):
        report = copy.deepcopy(self.report)
        for corner in report["corners"]:
            artifact = corner["artifacts"].get("deck")
            if artifact in self.decks:
                deck = out / Path(artifact).parent.name / "corner.cir"
                deck.parent.mkdir(parents=True, exist_ok=True)
                deck.write_text(self.decks[artifact])
                corner["artifacts"]["deck"] = str(deck)
        return report

    def assert_refused(self):
        self.assertEqual(self.status, 3, self.stdout.getvalue())
        self.assertFalse((self.work / "records/test.md").exists())
        self.assertFalse((self.work / "netlist-snapshots").exists())
        self.assertFalse((self.work / "klt-sim" / self.record_id).exists())

    def test_replay_reproduces_archived_figures_without_submitting(self):
        raw_id = ARCHIVE.parent.name
        submit = self.record(raw_id, mode="--reanalyze")
        self.assertEqual(self.status, 0, self.stdout.getvalue())
        submit.assert_not_called()
        record = (self.work / "records/test.md").read_text()
        self.assertIn(f"--reanalyze {raw_id}", record)
        self.assertIn("1.1556 mV", record)
        self.assertIn("500 ns charge-transfer figure `cu_elec`", record)
        self.assertIn("libs.tech/combined/sky130.lib.spice", record)
        self.assertIn("The total current integral alone cannot attribute the spread.", record)
        rows = [line.split("|") for line in record.splitlines() if line.startswith("| `")]
        self.assertEqual(len(rows), 9)
        for column, expected in ((5, (0.012, 0.191)), (6, (8.5926, 9.5367))):
            values = [float(row[column]) for row in rows]
            self.assertEqual((min(values), max(values)), expected)
        self.assertEqual((self.work / "klt-sim" / raw_id / "report.json").read_bytes(), ARCHIVE.read_bytes())

    def test_each_worker_deck_must_run_the_reported_conditions(self):
        hot = next(c for c in self.report["corners"] if c["temperature_c"] == 125)
        deck = hot["artifacts"]["deck"]
        original = self.decks[deck]
        for old, new in ((".temp 125", ".temp 27"),
                         ("alterparam vdd_val=1.8", "alterparam vdd_val=1.62"),
                         ("tran 0.05n 500n", "tran 0.5n 500n")):
            for mode, args in (("--record", ()), ("--reanalyze", ("20260101-000000-abcdef0",))):
                with self.subTest(new=new, mode=mode):
                    self.assertIn(old, original)
                    self.decks[deck] = original.replace(old, new)
                    self.record(*args, mode=mode)
                    self.assert_refused()

    def test_measured_rail_must_match_the_corner_supply(self):
        low = next(c for c in self.report["corners"] if c["params"]["vdd_val"] == 1.62)
        next(m for m in low["measurements"] if m["name"] == "v_vdd")["value"] = 1.8
        self.record()
        self.assert_refused()
        self.assertIn("measured v_vdd", self.stdout.getvalue())

    def test_fresh_record_replays_from_another_checkout(self):
        populate = self.populate_decks
        logged = self.report["corners"][0]["corner_id"]

        self.client_stderr = (
            "klt: warning: read /home/client/.ciel/sky130A, skipped /home/client/.volare/sky130A.\n"
            "klt: submitting to s3://example-private-bucket/jobs/batch-id\n"
            "klt sim: batch job batch-id: done\n"
        )
        for path, deck in self.decks.items():
            self.decks[path] = (deck.replace("<pdk-root>", "/opt/worker-pdk")
                                    .replace("<staged-input>", "/home/worker/staged inputs"))
        cloud = {"instance_id": "i-example-private", "ami_id": "ami-example-private",
                 "availability_zone": "example-private-zone"}

        def live(out):
            report = populate(out)
            environment = report["environment"]
            environment["ngspice_binary"] = "/usr/local/bin/ngspice"
            environment["remote"].update(cloud)
            (out / "batch-receipt.json").write_text(json.dumps({"job_id": "batch-id", **cloud}))
            worker = environment["remote"]["worker_environment"]
            worker["simulator"]["selected_path"] = "/usr/local/bin/ngspice"
            worker["pdk"]["root"] = "/opt/pdk"
            for corner in report["corners"]:
                log = Path(corner["artifacts"]["deck"]).with_name("ngspice.log")
                corner["artifacts"]["log"] = str(log)
                if corner["corner_id"] == logged:
                    log.write_text("loaded /home/worker/staged-input/netlist.cir\nv_vdd = 1.8\n")
            return report

        raw_id = self.record_id = "20260101-000000-abcdef0"
        with patch.object(self, "populate_decks", side_effect=live):
            self.record()
        self.assertEqual(self.status, 0, self.stdout.getvalue())
        first = self.work.parents[1]
        archive = self.work / "klt-sim" / raw_id
        published = (archive / "report.json").read_text()
        self.assertNotIn(str(first), published)
        report = json.loads(published)
        self.assertEqual(report["measurements"], self.report["measurements"])
        self.assertEqual([c["measurements"] for c in report["corners"]],
                         [c["measurements"] for c in self.report["corners"]])
        environment = report["environment"]
        self.assertEqual(environment["engine_build"], self.report["environment"]["engine_build"])
        self.assertTrue(cloud.keys().isdisjoint(environment["remote"]))
        worker = environment["remote"]["worker_environment"]
        self.assertIsNone(environment["ngspice_binary"])
        self.assertIsNone(worker["simulator"]["selected_path"])
        self.assertIsNone(worker["pdk"]["root"])
        self.assertEqual(worker["simulator"]["version_banner"],
                         self.report["environment"]["remote"]["worker_environment"]
                         ["simulator"]["version_banner"])
        files = sorted(path for path in archive.rglob("*") if path.is_file())
        files.append(self.work / "records" / f"{raw_id}.md")
        for path in files:
            contents = path.read_text()
            for private in ("/home/client", "/home/worker", "/opt/worker-pdk",
                            "example-private-bucket", *cloud.values()):
                self.assertNotIn(private, contents, path.name)
        self.assertIn("batch job batch-id: done", (archive / "client-stderr.txt").read_text())
        for deck in archive.rglob("corner.cir"):
            self.assertIn('"<pdk-root>/sky130A/libs.tech/combined/sky130.lib.spice"', deck.read_text())
            self.assertIn('"<staged-input>/netlist.cir"', deck.read_text())
        self.assertEqual(json.loads((archive / "out/batch-receipt.json").read_text()), {"job_id": "batch-id"})
        self.assertIn("v_vdd = 1.8", next(archive.rglob("ngspice.log")).read_text())

        # CI's signoff job runs both commands with its pinned grader.
        klt = os.environ.get("KLT") or shutil.which("klt")
        if klt:
            for command, inputs in (("scan", files), ("lint-envelope", [archive / "report.json"])):
                check = subprocess.run(
                    [klt, "env-provenance", command, "--format", "json", "--", *inputs],
                    capture_output=True, text=True,
                )
                self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        logs = [c["artifacts"]["log"] for c in report["corners"]]
        self.assertEqual(sum(log is not None for log in logs), 1)

        second = self.scratch / "second-checkout"
        shutil.copytree(first, second, symlinks=True)
        shutil.rmtree(first)
        work = second / "sim/cdac-array-transfer"
        with (
            patch.object(graded, "EXPERIMENT_DIR", work),
            patch.object(graded.evidence, "new_record_id", return_value="replayed"),
            redirect_stdout(io.StringIO()) as stdout,
        ):
            status = graded.main(["--reanalyze", raw_id])
        self.assertEqual(status, 0, stdout.getvalue())

    def test_unsuccessful_batch_job_prevents_an_overall_pass(self):
        remote = self.report["environment"]["remote"]
        raw_id = self.record_id = "20260101-000000-abcdef0"
        for change in ({"state": "failed"}, {"exit_code": "1"}, {"job_id": None}):
            with self.subTest(change=change):
                self.report["environment"]["remote"] = {**remote, **change}
                self.record()
                submitted = (self.work / "records" / f"{raw_id}.md").read_text()
                self.assertEqual(self.status, 1, self.stdout.getvalue())
                with (
                    patch.object(graded, "EXPERIMENT_DIR", self.work),
                    patch.object(graded.evidence, "new_record_id", return_value="replayed"),
                    redirect_stdout(io.StringIO()) as stdout,
                ):
                    status = graded.main(["--reanalyze", raw_id])
                self.assertEqual(status, 1, stdout.getvalue())
                for record in (submitted, (self.work / "records/replayed.md").read_text()):
                    self.assertIn("**Overall**: FAIL", record)
                    self.assertIn("**Batch execution**: FAIL", record)

    def test_every_shard_must_succeed_for_an_overall_pass(self):
        remote = self.report["environment"]["remote"]
        for second in ({**remote, "job_id": "second", "state": "failed"}, None):
            with self.subTest(second=second and second["job_id"]):
                self.report["environment"]["remote"] = {"fleet": [remote, second]}
                self.record()
                self.assertNotEqual(self.status, 0, self.stdout.getvalue())

    def test_every_worker_must_attest_the_models_it_executed(self):
        raw_id = "20260101-000000-abcdef0"
        original = self.report["environment"]["remote"]
        for sharded in (False, True):
            for change in ({"stamp_scope": "image", "models_staged": True},
                           {"stamp_scope": "executed", "models_staged": True},
                           {"stamp_scope": None}, {"models_staged": None},
                           {"variant": "sky130B"}, {"stamp_text": "open_pdks different"}):
                worker = copy.deepcopy(original)
                worker["worker_environment"]["pdk"].update(change)
                if sharded:
                    worker["job_id"] = "second"
                self.report["environment"]["remote"] = {"fleet": [original, worker]} if sharded else worker
                for mode, args in (("--record", ()), ("--reanalyze", (raw_id,))):
                    with self.subTest(sharded=sharded, change=change, mode=mode):
                        self.record(*args, mode=mode)
                        self.assert_refused()
                        self.assertIn("executed PDK", self.stdout.getvalue())

    def test_executed_stamps_and_warning_diagnostics_allow_a_valid_fleet(self):
        remote = self.report["environment"]["remote"]
        self.report["environment"]["remote"] = {"fleet": [remote, {**remote, "job_id": "second"}]}
        self.report["corners"][0]["diagnostics"] = [{"code": "model_warning", "severity": "warning"}]
        self.record()
        self.assertEqual(self.status, 0, self.stdout.getvalue())

    def test_failed_corner_engine_cannot_supply_graded_measurements(self):
        raw_id = "20260101-000000-abcdef0"
        for change, reason in (
            ({"engine_exit_code": 1}, "exit"),
            ({"engine_exit_code": None}, "exit"),
            ({"engine_killed_by_signal": "SIGTERM"}, "SIGTERM"),
            ({"diagnostics": [{"severity": "error", "code": "aborted"}]}, "aborted"),
        ):
            self.report = untagged_report()
            corner = self.report["corners"][-1]
            corner.update(change)
            for mode, args in (("--record", ()), ("--reanalyze", (raw_id,))):
                with self.subTest(change=change, mode=mode):
                    self.record(*args, mode=mode)
                    self.assert_refused()
                    self.assertIn(corner["corner_id"], self.stdout.getvalue())
                    self.assertIn(reason, self.stdout.getvalue())

    def test_replay_requires_the_archived_request_and_dut(self):
        with patch.object(graded, "_graded_request_sha256", return_value="different"):
            self.record(ARCHIVE.parent.name, mode="--reanalyze").assert_not_called()
        self.assert_refused()
        self.report["environment"]["netlist_closure"][1]["sha256"] = "different"
        self.record()
        self.assert_refused()

    def test_census_checks_every_plate_and_weight_by_instance(self):
        deck = graded.FRAGMENT.read_text()
        fragment = self.work / "fragment.spice"
        first = next(line for line in deck.splitlines() if line.startswith("Xc_0p0 "))
        term = next(line for line in deck.splitlines() if line.startswith("Xterm_511n "))
        cases = [
            (deck.lower(), True),
            (deck.replace(first, first.replace("W=1.9000", "w=3.8000")), False),
            (deck.replace(term, term.replace("L=1.9000", "")), False),
            (deck.replace(first, first.replace("MF=1", "mf=bad")), False),
            (deck.replace(term, term.replace("m=1", "m=2")), False),
            (deck.replace("MF=2 m=2", "MF=3 m=3", 1)
                 .replace("MF=4 m=4", "MF=3 m=3", 1), False),
            (deck.replace(term, ""), False),
            (deck.replace(first, first + "\n" + first), False),
            (deck.replace("Xterm_511n", "Xterm_512n"), False),
        ]
        with patch.object(graded.run_transfer, "FRAGMENT", fragment):
            for index, (modified, expected) in enumerate(cases):
                with self.subTest(index=index):
                    fragment.write_text(modified)
                    ok, problems = graded.run_transfer.check_structural_sizing()
                    self.assertEqual(ok, expected, problems)

    def test_census_requires_the_wired_plates_of_each_bit_and_termination(self):
        deck = graded.FRAGMENT.read_text()
        fragment = self.scratch / "fragment.spice"
        with patch.object(graded.run_transfer, "FRAGMENT", fragment):
            for name, old_node, new_node in (
                ("Xterm_0p", "top_0p", "top_0n"),
                ("Xc_0p8", "top_0p", "top_0n"),
                ("Xc_384n0", "top_384n", "top_128n"),
                ("Xterm_511n", "vrefn", "top_511p"),
                ("Xc_128p4", "bot_128p4", "bot_128p3"),
            ):
                with self.subTest(name=name, node=new_node):
                    card = next(line for line in deck.splitlines() if line.startswith(name + " "))
                    fragment.write_text(deck.replace(card, card.replace(old_node, new_node)))
                    ok, problems = graded.run_transfer.check_structural_sizing()
                    self.assertFalse(ok)
                    self.assertIn(name.lower(), " ".join(problems))

    def test_record_requires_each_untagged_envelope_step(self):
        for lo, hi in zip(graded.CODES, graded.CODES[1:]):
            name = f"mono_step_{lo}_{hi}"
            for fault in ("missing definition", "tag", "limit", "missing result", "margin", "value"):
                with self.subTest(name=name, fault=fault):
                    self.report = untagged_report()
                    definitions = self.report["measurements"]
                    results = self.report["corners"][-1]["measurements"]
                    definition = next(m for m in definitions if m["name"] == name)
                    result = next(m for m in results if m["name"] == name)
                    if fault == "missing definition":
                        definitions.remove(definition)
                    elif fault == "tag":
                        definition["spec_row"] = "lsb"
                    elif fault == "limit":
                        del definition["limits"]
                    elif fault == "missing result":
                        results.remove(result)
                    elif fault == "margin":
                        result["margin"] = None
                    else:
                        result["value"] = -0.01
                    self.record()
                    self.assert_refused()

    def test_legacy_library_at_same_pdk_revision_refused_before_submission(self):
        request = self.scratch / "request-graded.json"
        data = json.loads(graded.REQUEST.read_text())
        data["models"]["lib"] = "libs.tech/ngspice/sky130.lib.spice"
        request.write_text(json.dumps(data))
        with patch.object(graded, "REQUEST", request):
            self.record().assert_not_called()
        self.assert_refused()
        self.assertIn("ngspice_lib", self.stdout.getvalue())

    def test_each_worker_deck_must_select_the_pinned_library_and_process(self):
        corner = self.report["corners"][-1]
        path = corner["artifacts"]["deck"]
        original = self.decks[path]
        card = original.splitlines()[1]
        for replacement in (
            card.replace("libs.tech/combined", "libs.tech/ngspice"),
            card + "x",
            "",
            card + "\n" + card,
        ):
            with self.subTest(replacement=replacement):
                self.decks[path] = original.replace(card, replacement)
                self.record().assert_called_once()
                self.assert_refused()
                self.assertIn(corner["corner_id"], self.stdout.getvalue())
        self.decks[path] = original
        corner["artifacts"]["deck"] = self.report["corners"][0]["artifacts"]["deck"]
        self.record()
        self.assert_refused()
        del corner["artifacts"]["deck"]
        self.record()
        self.assert_refused()

    def test_replay_refuses_a_legacy_worker_deck_even_with_the_pinned_report(self):
        path = self.report["corners"][0]["artifacts"]["deck"]
        self.decks[path] = self.decks[path].replace("libs.tech/combined", "libs.tech/ngspice")
        self.record(ARCHIVE.parent.name, mode="--reanalyze").assert_not_called()
        self.assert_refused()
        self.assertIn("expected one .lib", self.stdout.getvalue())

    def test_request_must_measure_the_named_step_before_submission(self):
        request = self.scratch / "request-graded.json"
        data = json.loads(graded.REQUEST.read_text())
        step = next(m for m in data["measurements"] if m["name"] == "mono_step_256_384")
        step["spice"] = step["spice"].replace("top_384p", "top_256p")
        request.write_text(json.dumps(data))
        with patch.object(graded, "REQUEST", request):
            self.record().assert_not_called()
        self.assert_refused()
        self.assertIn(".meas tran mono_step_256_384", self.stdout.getvalue())

    def test_request_requires_the_recorded_transient_before_submission(self):
        request = self.scratch / "request-graded.json"
        data = json.loads(graded.REQUEST.read_text())
        for kind, args in (("tran", "0.5n 500n"), ("tran", "0.05n 600n"), ("dc", "0.05n 500n")):
            with self.subTest(kind=kind, args=args), patch.object(graded, "REQUEST", request):
                data["analysis"] = {"kind": kind, "args": args}
                request.write_text(json.dumps(data))
                self.record().assert_not_called()
                self.assert_refused()
                self.assertIn("requires a single tran analysis", self.stdout.getvalue())

    def test_request_requires_each_sample_time_and_the_full_charge_window(self):
        request = self.scratch / "request-graded.json"
        original = json.loads(graded.REQUEST.read_text())
        for index, measurement in enumerate(original["measurements"]):
            if measurement["name"] == "q_vrefp":
                changes = (("FROM=0", "FROM=100n"), ("TO=500n", "TO=450n"))
            else:
                changes = (("AT=500n", "AT=450n"),)
            for before, after in changes:
                with self.subTest(name=measurement["name"], changed=after):
                    data = copy.deepcopy(original)
                    card = measurement["spice"]
                    self.assertIn(before, card)
                    data["measurements"][index]["spice"] = card.replace(before, after)
                    request.write_text(json.dumps(data))
                    with patch.object(graded, "REQUEST", request):
                        self.record().assert_not_called()
                    self.assert_refused()
                    self.assertIn(f".meas tran {measurement['name']}", self.stdout.getvalue())

    def test_failed_envelope_step_prevents_an_overall_pass(self):
        step = next(m for m in self.report["corners"][-1]["measurements"]
                    if m["name"] == "mono_step_384_511")
        step.update(status="fail", value=-0.01, margin=-0.01)
        self.record()
        self.assertEqual(self.status, 1)
        self.assertIn("**Overall**: FAIL", (self.work / "records/test.md").read_text())

    def test_equal_levels_fail_strict_check_even_when_envelope_accepts_zero(self):
        results = {m["name"]: m for m in self.report["corners"][0]["measurements"]}
        for side in ("p", "n"):
            results[f"vtop_{side}_128"]["value"] = results[f"vtop_{side}_0"]["value"]
        results["mono_step_0_128"].update(value=0.0, margin=0.0)
        self.record()
        self.assertEqual(self.status, 1)
        record = (self.work / "records/test.md").read_text()
        self.assertIn("nonnegative", record)
        self.assertIn("strict", record)

    def test_ideal_source_voltage_readbacks_cannot_claim_a_spec_row(self):
        deck = graded.FRAGMENT.read_text().lower()
        clamped = set(re.findall(r"^v\S+\s+(\S+)\s+0\s+", deck, re.MULTILINE)) | {"0"}
        self.assertTrue({"vrefp", "vrefn", "vdd"} <= clamped)
        guards = set()
        for measurement in json.loads(graded.REQUEST.read_text())["measurements"]:
            expr = measurement["spice"].lower()
            probes = re.findall(r"\bv\(([^)]+)\)", expr)
            nodes = {node.strip() for probe in probes for node in probe.split(",")}
            if nodes and nodes <= clamped and "i(" not in expr:
                guards.add(measurement["name"])
                self.assertNotIn("spec_row", measurement, measurement["name"])
        self.assertTrue({"vref_ratio", "v_vrefn"} <= guards)

    def test_t1_does_not_credit_the_historical_reference_tags(self):
        t1 = json.loads((BENCH.parents[1] / "signoff/t1-report.json").read_text())
        item = next(i for i in t1["items"] if i["id"] == 5 and i["partition"] == "analog")
        self.assertNotIn("v_ref", item["detail"]["row_sources"])
        gap = next(g for g in item["detail"]["declared_gaps"] if g["id"] == "v_ref")
        self.assertIn("#1021", gap["gap"])

    def test_record_defaults_to_batch(self):
        submit = self.record()
        argv, = submit.call_args.args
        self.assertEqual(argv[argv.index("--backend") + 1], "batch")

    def test_debug_request_refused_before_submission(self):
        quick = self.work / "quick.json"
        req = json.loads(graded.REQUEST.read_text())
        req["corners"] = {"process": ["tt"], "temperature_c": [27],
                          "params": {"vdd_val": [1.8]}}
        quick.write_text(json.dumps(req))
        submit = self.record("--request", str(quick))
        self.assert_refused()
        submit.assert_not_called()
        self.assertIn(f"REFUSING to mint full-grid evidence from {quick}", self.stdout.getvalue())

    def test_edited_request_at_canonical_path_refused_before_submission(self):
        request = self.work / "request-graded.json"
        original = graded.REQUEST.read_text()
        with patch.object(graded, "REQUEST", request):
            for name in ("vref_ratio", "v_vrefn"):
                for field in ("spec_row", "limits"):
                    with self.subTest(name=name, field=field):
                        data = json.loads(original)
                        meas = next(m for m in data["measurements"] if m["name"] == name)
                        if field == "spec_row":
                            meas[field] = "v_ref"
                        else:
                            del meas[field]
                        request.write_text(json.dumps(data))
                        submit = self.record()
                        self.assert_refused()
                        submit.assert_not_called()
                        self.assertIn(f"request {name}", self.stdout.getvalue())

    def test_report_must_check_both_untagged_references_with_the_documented_limits(self):
        for name in ("vref_ratio", "v_vrefn"):
            for fault in ("informational", "wrong tag", "widened limits", "duplicate"):
                with self.subTest(name=name, fault=fault):
                    self.report = untagged_report()
                    definitions = self.report["measurements"]
                    meas = next(m for m in definitions if m["name"] == name)
                    if fault == "informational":
                        del meas["limits"]
                        for corner in self.report["corners"]:
                            result = next(m for m in corner["measurements"] if m["name"] == name)
                            result["margin"] = None  # klt still reports status "pass"
                    elif fault == "wrong tag":
                        meas["spec_row"] = "v_ref"
                    elif fault == "widened limits":
                        meas["limits"]["min"] -= 0.1
                    else:
                        definitions.append(meas.copy())
                    self.record()
                    self.assert_refused()

    def test_charge_sign_cannot_grade_sampling_cap_on_submission_or_replay(self):
        request = json.loads(graded.REQUEST.read_text())
        grading = {"spec_row": "sampling_cap", "limits": {"max": 0}}
        next(m for m in request["measurements"] if m["name"] == "q_vrefp").update(grading)
        edited = self.scratch / "request-graded.json"
        edited.write_text(json.dumps(request))
        with patch.object(graded, "REQUEST", edited):
            self.record().assert_not_called()
            self.assert_refused()
            self.assertIn("request q_vrefp", self.stdout.getvalue())

        definition = next(m for m in self.report["measurements"] if m["name"] == "q_vrefp")
        definition.update(grading)
        self.record("20261204-000000-abcdef0", mode="--reanalyze").assert_not_called()
        self.assert_refused()
        self.assertIn("report q_vrefp", self.stdout.getvalue())

    def test_informational_measurements_require_their_units_and_reject_grading(self):
        for source, container in (("request", json.loads(graded.REQUEST.read_text())),
                                  ("report", self.report)):
            for measurement in container["measurements"]:
                if measurement.get("limits") is not None:
                    continue
                for change in ({"unit": "s"}, {"limits": {"max": 0}}, {"spec_row": "sampling_cap"}):
                    name = measurement["name"]
                    with self.subTest(source=source, name=name, change=change):
                        with patch.dict(measurement, change), self.assertRaisesRegex(
                            ValueError, f"{source} {name}"
                        ):
                            graded._check_definitions(container, source)

    def test_partial_batch_refuses_incomplete_measurements_before_arithmetic(self):
        self.report.update(status="error", passed=8, errored=1)
        corner = self.report["corners"][-1]
        corner["status"] = "error"
        for result in corner["measurements"]:
            with self.subTest(name=result["name"]), patch.dict(result, status="error", value=None):
                self.record()
                self.assert_refused()
                self.assertIn(f"corner {corner['corner_id']} {result['name']}", self.stdout.getvalue())

    def test_informational_corner_requires_one_valid_ungraded_result(self):
        corner = self.report["corners"][0]
        results = corner["measurements"]
        charge = next(m for m in results if m["name"] == "q_vrefp")
        for change in ({"value": True}, {"value": float("nan")}, {"value": float("inf")},
                       {"unit": "V"}, {"status": "error"}, {"margin": 0},
                       {"spec_row": "sampling_cap"}):
            with self.subTest(change=change), patch.dict(charge, change):
                self.record()
                self.assert_refused()
                self.assertIn(f"corner {corner['corner_id']} q_vrefp", self.stdout.getvalue())
        results.remove(charge)
        self.record()
        self.assert_refused()
        self.assertIn(corner["corner_id"], self.stdout.getvalue())
        self.assertIn("exactly one q_vrefp", self.stdout.getvalue())

    def test_passing_corner_requires_finite_in_range_reference_measurements(self):
        for name, value in (("vref_ratio", 0.9), ("vref_ratio", 1.00002),
                            ("v_vrefn", -2e-5), ("v_vrefn", 2e-5),
                            ("vref_ratio", True), ("v_vrefn", None),
                            ("vref_ratio", float("nan")), ("v_vrefn", float("inf"))):
            with self.subTest(name=name, value=value):
                self.report = untagged_report()
                measurements = self.report["corners"][-1]["measurements"]
                next(m for m in measurements if m["name"] == name)["value"] = value
                self.record()
                self.assert_refused()

    def test_reference_limit_endpoints_pass(self):
        for corner, ratio, vrefn in zip(self.report["corners"], (0.99999, 1.00001),
                                        (-1e-5, 1e-5)):
            measurements = {m["name"]: m for m in corner["measurements"]}
            measurements["vref_ratio"].update(value=ratio, margin=0)
            measurements["v_vrefn"].update(value=vrefn, margin=0)
        self.record()
        self.assertEqual(self.status, 0, self.stdout.getvalue())

    def test_in_range_informational_corner_refused_even_with_graded_definitions(self):
        results = self.report["corners"][-1]["measurements"]
        next(m for m in results if m["name"] == "vref_ratio")["margin"] = None
        self.record()
        self.assert_refused()
        self.assertIn("margin", self.stdout.getvalue())

    def test_genuine_reference_failure_is_recorded(self):
        for name, value, margin in (("vref_ratio", 0.9, -0.09999), ("v_vrefn", 2e-5, -1e-5)):
            with self.subTest(name=name):
                self.report = untagged_report()
                self.report.update(status="fail", passed=8, failed=1)
                corner = next(
                    c for c in self.report["corners"]
                    if c["corner_id"] == "tt/novdd/27C/params:vdd_val=1.8"
                )
                corner["status"] = "fail"
                result = next(m for m in corner["measurements"] if m["name"] == name)
                result.update(value=value, status="fail", margin=margin)
                definition = next(m for m in self.report["measurements"] if m["name"] == name)
                definition["status"] = "fail"
                self.record()
                self.assertEqual(self.status, 1, self.stdout.getvalue())
                record = (self.work / "records/test.md").read_text()
                self.assertIn("**Overall**: FAIL", record)
                self.assertIn("8/9 corners passed", record)
                self.assertNotIn("FAIL at all 9 corners", record)
                binding = next(line for line in record.splitlines() if "**Binding corner**" in line)
                self.assertIn(f"`{name}` at `tt_27c_1.80v`", binding)
                other = "vref_ratio" if name == "v_vrefn" else "v_vrefn"
                self.assertIn(f"`{other}` at all 9 corners", binding)

    def test_missing_duplicate_and_wrong_corner_refused(self):
        for fault in ("subset", "duplicate", "wrong supply"):
            with self.subTest(fault=fault):
                self.report = untagged_report()
                corners = self.report["corners"]
                if fault == "subset":
                    del corners[1:]
                elif fault == "duplicate":
                    corners[0] = copy.deepcopy(corners[-1])
                else:
                    corners[0]["params"]["vdd_val"] += 0.001
                self.report["passed"] = self.report["corner_count"] = len(corners)
                self.record()
                self.assert_refused()

    def test_isolated_array_intervals_do_not_credit_the_adc_lsb(self):
        request = json.loads(graded.REQUEST.read_text())
        self.assertNotIn("lsb", [m.get("spec_row") for m in request["measurements"]])
        for supply in (1.62, 1.8, 1.98):
            adc_lsb = 2 * supply / 1024
            levels = [graded.run_transfer.ideal_vdiff(code, supply) for code in graded.CODES]
            for lo, hi, span in zip(levels[:-1], levels[1:], (256, 256, 256, 254), strict=True):
                self.assertAlmostEqual((hi - lo) / adc_lsb, span)

    def test_ideal_five_codes_have_zero_interval_error(self):
        for corner in self.report["corners"]:
            vdd = corner["params"]["vdd_val"]
            measurements = {m["name"]: m for m in corner["measurements"]}
            for code in graded.CODES:
                measurements[f"vtop_p_{code}"]["value"] = graded.run_transfer.ideal_vdiff(code, vdd)
                measurements[f"vtop_n_{code}"]["value"] = 0.0
        self.record()
        self.assertEqual(self.status, 0, self.stdout.getvalue())
        record = (self.work / "records/test.md").read_text()
        rows = [line.split("|") for line in record.splitlines() if line.startswith("| `")]
        self.assertEqual([row[5].strip() for row in rows], ["0.000"] * 9)
