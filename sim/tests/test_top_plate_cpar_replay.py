"""PDK-free unit tests for the --replay path of
sim/top-plate-cpar/run_top_plate_cpar.py (issue #811): the archived inputs a
replay accepts, the report checks that gate a successor, the old-vs-new
comparison, and the superseding record. The fixtures are the November record
and its December successor. Tests write into temporary directories and use
mocked batch submissions."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "tests"))
sys.path.insert(0, str(SIM_DIR / "top-plate-cpar"))

import provenance_fixture  # noqa: E402
import run_top_plate_cpar as m  # noqa: E402
from harness import pdk  # noqa: E402

PREDECESSOR = "20261101-183325-60421e38"
SUCCESSOR = "20261227-190923-ace0b254"
FAMILY_DIR = m.EXPERIMENT_DIR
TARGET_PIN = pdk.resolve().open_pdks_commit_expected
TARGET_PDK = f"sky130A @ {TARGET_PIN}"
NG47_BANNER = "******\n** ngspice-47 : Circuit level simulation program\n******\n"
DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64
JOB_IDS = {v: f"klt-sim-{i:012x}" for i, v in enumerate(m.VARIANTS)}


def _report(pdk_stamp: str = f"open_pdks {TARGET_PIN}", banner: str = NG47_BANNER,
            digest: str | None = DIGEST, deck_sha: str | None = None, variant: str = "as-committed") -> dict:
    """A `klt sim` batch report for the 13-corner as-committed request: every
    measurement finite, every worker fact filled in unless a test blanks it."""
    w = 2 * 3.141592653589793 * m.FREQ_HZ
    cids = m.corner_ids()
    corners = []
    for i, cid in enumerate(cids):
        proc, temp, sup = m.corners_mod.parse_corner_id(cid)
        measurements = []
        for v in m.BIASES_V:
            for side in ("p", "n"):
                measurements += [
                    {"name": f"{m.step_name(side, v)}.ctop", "value": (4303.36 + 33.3 + i) * 1e-15, "step": m.step_name(side, v)},
                    {"name": f"{m.step_name(side, v)}.cref", "value": 4303.36e-15, "step": m.step_name(side, v)},
                ]
        corners.append({"corner_id": f"{proc}/{sup:.3f}V/{temp:g}C", "process": proc,
                        "temperature_c": temp, "supply_v": {"vsup": sup}, "status": "pass",
                        "measurements": measurements})
    return {
        "status": "pass",
        "environment": {
            "engine_host": "worker",
            "engine_build": {"version_banner": banner, "binary_sha256": digest, "probe": "ok",
                             "reason": None if digest else "not_collected"},
            "backend": {"resolved": "batch", "source": "request"},
            "remote": {
                "provider": "aws-batch-fleet", "job_id": JOB_IDS[variant], "state": "done",
                "exit_code": "0", "instance_type": "m6i.4xlarge", "lifecycle": "spot",
                "elapsed_seconds": 95, "runner_klt_version": "0.10.0",
                "client_klt_version": "0.10.14.dev890+g7f510ae0cc2a", "runner_compatibility": "match",
                "worker_environment": {"pdk": {"variant": "sky130A", "stamp_text": pdk_stamp},
                                       "simulator": {"version_banner": banner, "binary_sha256": digest}},
            },
        },
        "provenance": {"input": {"content_hash": f"sha256:{deck_sha}"} if deck_sha else {}},
        "corners": corners,
    }


def _analysis(reports: dict[str, dict]) -> dict:
    cids = m.corner_ids()
    return m.analyze(m.assemble({v: m.read_report(r) for v, r in reports.items()}, cids, "batch",
                                echo=False), cids)


class TestReferenceForms(unittest.TestCase):
    def test_bare_id_path_and_link_forms(self):
        for form in (PREDECESSOR, f"records/{PREDECESSOR}.md",
                     f"[`records/{PREDECESSOR}.md`]({PREDECESSOR}.md)",
                     f"[records/{PREDECESSOR}.md](records/{PREDECESSOR}.md)",
                     f"`{PREDECESSOR}` -- a trailing note is dropped"):
            with self.subTest(form=form):
                self.assertEqual(m.parse_record_id(form), PREDECESSOR)

    def test_anything_else_is_refused(self):
        for form in ("", "20261101", "records/x/y.md", f"records/{PREDECESSOR}.txt", "x -- " + PREDECESSOR):
            with self.subTest(form=form):
                with self.assertRaises(ValueError):
                    m.parse_record_id(form)


class TestReplayCLI(unittest.TestCase):
    def test_conflicting_modes_are_refused_at_parse_time(self):
        for mode in ("--dry-run", "--check-env", "--probe", "--record"):
            with self.subTest(mode=mode), mock.patch.object(m, "run_replay") as replay:
                with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stop:
                    m.main([mode, "--replay", "--supersedes", PREDECESSOR])
                self.assertEqual(stop.exception.code, 2)
                self.assertIn("not allowed with argument", err.getvalue())
                replay.assert_not_called()


class TestRealPredecessor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = m.load_replay_predecessor(PREDECESSOR)

    def test_loads_the_committed_november_record(self):
        old = self.old
        self.assertEqual(old.record_id, PREDECESSOR)
        self.assertEqual(m.evidence.sha256_text(old.snapshot),
                         m._record_field(old.text, "DUT netlist sha256").strip("`"))
        self.assertEqual(sorted(old.decks), sorted(m.VARIANTS))
        self.assertEqual(old.decks["as-committed"], old.snapshot.encode())
        self.assertEqual(m._record_field(old.text, "PDK"),
                         "sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b")
        self.assertEqual(m._record_field(old.text, "ngspice"), "ngspice-46")
        self.assertEqual(m._writer_command(old.text), m.WRITER)

    def test_archived_reports_reproduce_the_printed_tables(self):
        """`load_replay_predecessor` already ran `check_printed_figures`; this
        pins the tt figure the record and its README both quote."""
        s = m._summary(self.old.analysis, "tt_27c_1.80v")
        self.assertEqual(m._ff(s["mean_f"]), "33.299")
        self.assertEqual(f"{s['mean_cu']:.3f}", "3.962")
        self.assertEqual(m._ff(s["c_u_mean_f"]), "8.405")
        self.assertTrue(all(self.old.analysis[c]["complete"] for c in m.corner_ids()))

    def test_one_digit_moved_in_the_record_is_refused(self):
        text = self.old.text.replace("| 33.299 | 32.978..33.679 |", "| 33.290 | 32.978..33.679 |", 1)
        self.assertNotEqual(text, self.old.text)
        with self.assertRaisesRegex(ValueError, "total row at `tt_27c_1.80v`|tt_27c_1.80v"):
            m.check_printed_figures(text, self.old.analysis, m.corner_ids())

    def test_selected_replay_has_its_own_environment_and_worker_digest(self):
        prior = m.load_replay_predecessor(SUCCESSOR)
        infos = m._replay_infos(prior.reports)
        text = "\n".join(m.difference_lines(prior, infos, "NEXT"))
        self.assertIn("- **PDK**: sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7 there", text)
        digest = prior.reports["as-committed"]["environment"]["engine_build"]["binary_sha256"]
        self.assertIn(f"- **Simulator**: ngspice-47 there (worker SHA-256 `{digest}`)", text)
        self.assertNotIn("c6d73a3", text)
        self.assertNotIn("ngspice-46", text)

    def test_legacy_summary_with_a_matching_banner_still_has_no_worker_digest(self):
        reports = copy.deepcopy(self.old.reports)
        for report in reports.values():
            env = report["environment"]
            simulator = env["remote"]["worker_environment"]["simulator"]
            self.assertNotIn("binary_sha256", simulator)
            env["engine_build"]["version_banner"] = simulator["version_banner"]
        infos = m._replay_infos(reports)
        self.assertIsNone(m.campaign_digest(infos))
        for info in infos.values():
            self.assertIsNone(info["worker_ngspice_binary_sha256"])
            self.assertEqual(info["worker_ngspice_binary_sha256_reason"],
                             "worker capture has no binary_sha256")

    def test_each_run_uses_its_own_reported_ceiling(self):
        reports = copy.deepcopy(self.old.reports)
        for report in reports.values():
            report["environment"]["remote"]["job_ceiling"]["max_job_seconds"] = 23520
        del reports["no-msw"]["environment"]["remote"]["job_ceiling"]
        text = "\n".join(m.difference_lines(self.old, m._replay_infos(reports), "NEXT"))
        self.assertIn("23520 s exceeds the fleet's whole-job ceiling of 3600 s", text)
        self.assertIn("23520 s fits within the fleet's whole-job ceiling of 23520 s", text)
        self.assertIn("no-msw: the report lacks a numeric job bound or ceiling", text)

    def test_compares_generated_decks_to_archived_decks(self):
        source = m.DUT_NETLIST.read_text()
        decks = {v: m.build_body(source, v).encode() for v in m.VARIANTS}
        old = self.old._replace(decks=decks)
        self.assertIn("reproduces all six archived bodies", m._current_deck_comparison(old))
        decks["no-msw"] += b"* different deck\n"
        self.assertIn("differ for no-msw.", m._current_deck_comparison(old))

    def test_an_incomplete_corner_is_refused(self):
        analysis = copy.deepcopy(self.old.analysis)
        analysis["hh_27c_1.80v"] = {"complete": False}
        with self.assertRaisesRegex(ValueError, "hh_27c_1.80v incomplete"):
            m.check_printed_figures(self.old.text, analysis, m.corner_ids())


class TestTamperedInputs(unittest.TestCase):
    """Every archived input the replay trusts is checked before an evidence
    id is allocated or anything is submitted."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "top-plate-cpar"
        # Copy only the predecessor so the test controls which successors exist.
        self._copy_record(PREDECESSOR)
        experiment_dir = mock.patch.object(m, "EXPERIMENT_DIR", self.dir)
        experiment_dir.start()
        self.addCleanup(experiment_dir.stop)
        # Exercise the real cache reader. A cache miss must never launch klt
        # from a unit test, including when the behavior under test regresses.
        self.fleet = mock.Mock(side_effect=AssertionError("unexpected fleet submission"))
        offline = mock.patch.object(m.klt_sim, "submit", partial(m.klt_sim.submit, runner=self.fleet))
        offline.start()
        self.addCleanup(offline.stop)

    def _path(self, *parts: str) -> Path:
        return self.dir.joinpath(*parts)

    def _copy_record(self, record_id):
        for archive_file in (Path("records") / f"{record_id}.md",
                             Path("netlist-snapshots") / f"{record_id}.spice"):
            target = self.dir / archive_file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FAMILY_DIR / archive_file, target)
        archive_dir = Path("corners") / record_id
        shutil.copytree(FAMILY_DIR / archive_dir, self.dir / archive_dir)
        self._path("records", "LATEST").write_text(f"{record_id}.md\n")

    def _cached_workdir(self, backend=None, timeout_s=None) -> Path:
        workdir = Path(self.tmp.name) / "workdir"
        archive = FAMILY_DIR / "corners" / SUCCESSOR
        for v in m.VARIANTS:
            dest = workdir / v
            inputs = archive / "requests"
            request = json.loads((inputs / f"{v}.request.json").read_bytes())
            if backend:
                request["backend"] = backend
            if timeout_s is not None:
                request["options"]["timeout_s"] = float(timeout_s)
            m.klt_sim.write_inputs(dest, {
                "tb.spice": (inputs / f"{v}.tb.spice").read_text(),
                "request.json": json.dumps(request, indent=1) + "\n",
            })
            source = archive / f"{v}.report.json"
            if timeout_s is None:
                shutil.copyfile(source, dest / "report.json")
                continue
            report = json.loads(source.read_bytes())
            ceiling = report["environment"]["remote"]["job_ceiling"]
            bound = timeout_s * ceiling["job_unit_count"] + ceiling["overhead_s"]
            ceiling.update(per_unit_timeout_s=timeout_s, job_bound_s=bound,
                           exceeds_ceiling=bound > ceiling["max_job_seconds"])
            if not ceiling["exceeds_ceiling"]:
                ceiling.pop("warning", None)
            (dest / "report.json").write_text(json.dumps(report))
        return workdir

    def _archive_bytes(self) -> dict:
        return {p.relative_to(self.dir): p.read_bytes() if p.is_file() else None
                for p in self.dir.rglob("*")}

    def test_id_collisions_preserve_each_existing_artifact(self):
        workdir = self._cached_workdir()

        def cached_report(request, outdir, **kwargs):
            # The normal writer may consume its cache. A replay has no reason
            # to reach submission once it sees the occupied ID.
            self.assertNotIn("report_path", kwargs)
            return json.loads((request.parent / "report.json").read_bytes())

        # An older or interrupted run may have left only one of the three names.
        for i, occupied in enumerate(("record", "snapshot", "corners", "all")):
            record_id = f"20261228-00000{i}-abcdef01"
            if occupied in ("record", "all"):
                self._path("records", f"{record_id}.md").write_bytes(b"existing record\n")
            if occupied in ("snapshot", "all"):
                self._path("netlist-snapshots", f"{record_id}.spice").write_bytes(b"* different deck\n")
            if occupied in ("corners", "all"):
                corners = self._path("corners", record_id)
                corners.mkdir()
                (corners / "as-committed.report.json").write_bytes(b"original report")
            before = self._archive_bytes()
            for mode in ("--replay", "--record"):
                with (
                    self.subTest(occupied=occupied, mode=mode),
                    mock.patch.object(m.evidence, "new_record_id", return_value=record_id),
                    mock.patch.object(m.toolchain, "preflight", return_value=None),
                    mock.patch.object(m.evidence, "resolve_provenance",
                                      wraps=m.evidence.resolve_provenance) as snapshot,
                    mock.patch.object(m.klt_sim, "submit", side_effect=cached_report),
                    contextlib.redirect_stderr(io.StringIO()) as err,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(m.main([mode, "--supersedes", PREDECESSOR,
                                             "--workdir", str(workdir)]), 1)
                    self.assertIn(record_id, err.getvalue())
                    snapshot.assert_not_called()
                    self.assertEqual(self._archive_bytes(), before)

    def test_snapshot_byte(self):
        p = self._path("netlist-snapshots", f"{PREDECESSOR}.spice")
        p.write_text(p.read_text().replace("AC 1", "AC 2", 1))
        with self.assertRaisesRegex(ValueError, "differs from its recorded SHA-256"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_variant_deck_gains_an_instance_back(self):
        p = self._path("corners", PREDECESSOR, "requests", "no-choff.tb.spice")
        kept = self._path("corners", PREDECESSOR, "requests", "as-committed.tb.spice").read_text()
        p.write_text(kept.replace("variant as-committed", "variant no-choff", 1))
        with self.assertRaisesRegex(ValueError, "no-choff.tb.spice is not the as-committed deck"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_predecessor_report_must_identify_its_own_deck_before_dispatch(self):
        path = self._path("corners", PREDECESSOR, "all-removed.report.json")
        report = json.loads(path.read_bytes())
        other = self._path("corners", PREDECESSOR, "as-committed.report.json")
        report["provenance"]["input"] = json.loads(other.read_bytes())["provenance"]["input"]
        path.write_text(json.dumps(report))
        before = self._archive_bytes()
        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "new_record_id", side_effect=AssertionError("allocated")) as allocate,
            mock.patch.object(m.klt_sim, "submit", side_effect=AssertionError("submitted")) as submit,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(m.run_replay(PREDECESSOR), 1)
        self.assertIn("all-removed: the report's input hash", err.getvalue())
        allocate.assert_not_called()
        submit.assert_not_called()
        self.assertEqual(self._archive_bytes(), before)

    def test_request_loses_a_corner(self):
        p = self._path("corners", PREDECESSOR, "requests", "as-committed.request.json")
        req = json.loads(p.read_text())
        req["corners"]["process"].remove("hh")
        p.write_text(json.dumps(req, indent=1) + "\n")
        with self.assertRaisesRegex(ValueError, "not identical across the six variants"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_one_request_with_different_line_endings_is_refused(self):
        path = self._path("corners", PREDECESSOR, "requests", "no-msw.request.json")
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(ValueError, "not identical across the six variants"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_all_six_requests_changed_alike(self):
        req_dir = self._path("corners", PREDECESSOR, "requests")
        for v in m.VARIANTS:
            p = req_dir / f"{v}.request.json"
            req = json.loads(p.read_text())
            req["analysis_steps"][0]["alter"]["vtp"] = 0.5
            p.write_text(json.dumps(req, indent=1) + "\n")
        with self.assertRaisesRegex(ValueError, "is not the request this campaign builds"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_report_measurement_moved(self):
        p = self._path("corners", PREDECESSOR, "as-committed.report.json")
        rep = json.loads(p.read_text())
        rep["corners"][0]["measurements"][0]["value"] *= 1.01
        p.write_text(json.dumps(rep))
        with self.assertRaisesRegex(ValueError, "do not reproduce the record's"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_swapped_bias_readings_are_refused_even_when_averages_match(self):
        path = self._path("corners", PREDECESSOR, "as-committed.report.json")
        report = json.loads(path.read_bytes())
        tt = next(c for c in report["corners"] if c["corner_id"] == "tt/1.800V/27C")
        measures = {row["name"]: row for row in tt["measurements"]}
        for side in ("p", "n"):
            low, high = measures[f"{side}565.ctop"], measures[f"{side}871.ctop"]
            low["value"], high["value"] = high["value"], low["value"]
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, r"C\(V\) curves.*tt_27c_1.80v"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_validated_bytes_are_submitted_and_saved_after_archive_changes(self):
        inputs = self._path("corners", PREDECESSOR, "requests")
        # Whitespace is part of the input. A JSON re-serialization or newline
        # conversion would still parse correctly but would lose these bytes.
        for request in inputs.glob("*.request.json"):
            request.write_bytes(request.read_bytes().replace(b"\n", b"\r\n"))
        expected = {path.name: path.read_bytes() for path in inputs.iterdir()}
        captured = {}
        record_id = "20261228-123456-abcdef01"

        def allocate():
            # run_replay has finished validation but has not staged any jobs.
            (inputs / "no-choff.request.json").write_bytes(b"{}")
            (inputs / "no-choff.tb.spice").write_bytes(b"* changed\n")
            return record_id

        def submit(request, outdir, *, report_path, **kwargs):
            variant = request.parent.name
            captured[f"{variant}.request.json"] = request.read_bytes()
            captured[f"{variant}.tb.spice"] = (request.parent / "tb.spice").read_bytes()
            shutil.copyfile(FAMILY_DIR / "corners" / SUCCESSOR / f"{variant}.report.json", report_path)
            return json.loads(report_path.read_bytes())

        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "new_record_id", side_effect=allocate),
            mock.patch.object(m.klt_sim, "submit", side_effect=submit),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(m.main(["--replay", "--supersedes", PREDECESSOR]), 0)
        saved = self._path("corners", record_id, "requests")
        self.assertEqual(captured, expected)
        self.assertEqual({p.name: p.read_bytes() for p in saved.iterdir()}, expected)
        self.assertEqual(self._path("records", "LATEST").read_text().strip(), f"{record_id}.md")
        successor = m.load_replay_predecessor(record_id)
        self.assertEqual(successor.request_bytes, expected["as-committed.request.json"])

    def test_explicit_batch_record_can_be_replayed_byte_for_byte(self):
        workdir = self._cached_workdir(backend="batch", timeout_s=120)
        record_id, replay_id = "20261228-010000-abcdef01", "20261228-020000-abcdef01"
        expected = (workdir / "as-committed" / "request.json").read_bytes()
        self.assertEqual(json.loads(expected)["backend"], "batch")
        with (
            mock.patch.object(m.evidence, "new_record_id", return_value=record_id),
            mock.patch.object(m.klt_sim, "client_version", return_value="test"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(m.main(["--record", "--backend", "batch", "--timeout-s", "120", "--workdir", str(workdir),
                                     "--supersedes", PREDECESSOR]), 0)
        self.fleet.assert_not_called()

        def replay_submit(request, outdir, *, backend, report_path, **kwargs):
            self.assertEqual(backend, "batch")
            self.assertEqual(request.read_bytes(), expected)
            variant = request.parent.name
            report = json.loads((workdir / variant / "report.json").read_bytes())
            report["environment"]["remote"]["job_id"] = JOB_IDS[variant]
            report_path.write_text(json.dumps(report))
            return report

        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "new_record_id", return_value=replay_id),
            mock.patch.object(m.klt_sim, "submit", side_effect=replay_submit) as submit,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(m.main(["--replay", "--supersedes", record_id]), 0)
        self.assertEqual(submit.call_count, len(m.VARIANTS))
        replay = m.load_replay_predecessor(replay_id)
        self.assertEqual(replay.request_bytes, expected)
        self.assertIn("1680 s fits within the fleet's whole-job ceiling of 3600 s", replay.text)
        self.assertNotIn("exceeds the fleet's whole-job ceiling", replay.text)
        self.assertEqual(self._path("records", "LATEST").read_text(), f"{replay_id}.md\n")

    def _assert_replay_refuses_report(self, alter_report, reason, *, predecessor=PREDECESSOR):
        record_id = "20261228-123456-abcdef01"

        def submit(request, outdir, *, report_path, **kwargs):
            variant = request.parent.name
            shutil.copyfile(FAMILY_DIR / "corners" / SUCCESSOR / f"{variant}.report.json", report_path)
            report = json.loads(report_path.read_bytes())
            if alter_report is not None:
                alter_report(variant, report)
                report_path.write_text(json.dumps(report))
            return report

        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "new_record_id", return_value=record_id),
            mock.patch.object(m.klt_sim, "submit", side_effect=submit),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(m.main(["--replay", "--supersedes", predecessor]), 1)
        self.assertIn(reason, err.getvalue())
        self.assertEqual(self._path("records", "LATEST").read_text(), f"{predecessor}.md\n")
        self.assertFalse(self._path("records", f"{record_id}.md").exists())
        self.assertFalse(self._path("netlist-snapshots", f"{record_id}.spice").exists())

    def test_replay_refuses_unmodified_reports_from_the_selected_predecessor(self):
        self._copy_record(SUCCESSOR)
        self._assert_replay_refuses_report(None, "already used by the predecessor", predecessor=SUCCESSOR)

    def test_replay_refuses_duplicate_job_ids_across_variants(self):
        other = FAMILY_DIR / "corners" / SUCCESSOR / "as-committed.report.json"
        job_id = json.loads(other.read_bytes())["environment"]["remote"]["job_id"]

        def duplicate_job(variant, report):
            if variant == "no-msw":
                report["environment"]["remote"]["job_id"] = job_id

        self._assert_replay_refuses_report(duplicate_job, f"no-msw: job {job_id} already used by as-committed")

    def test_replay_refuses_one_predecessor_job_from_another_variant(self):
        other = self._path("corners", PREDECESSOR, "no-choff.report.json")
        job_id = json.loads(other.read_bytes())["environment"]["remote"]["job_id"]

        def reuse_job(variant, report):
            if variant == "all-removed":
                report["environment"]["remote"]["job_id"] = job_id

        self._assert_replay_refuses_report(reuse_job, f"all-removed: job {job_id} already used by the predecessor")

    def test_replay_refuses_swapped_names_even_when_the_step_values_are_unchanged(self):
        def swap_names(variant, report):
            if variant == "as-committed":
                tt = next(c for c in report["corners"] if c["corner_id"] == "tt/1.800V/27C")
                measures = {row["name"]: row for row in tt["measurements"]}
                for side in ("p", "n"):
                    low, high = measures[f"{side}565.ctop"], measures[f"{side}871.ctop"]
                    low["name"], high["name"] = high["name"], low["name"]

        self._assert_replay_refuses_report(swap_names, "tt/1.800V/27C: unexpected measurement 'p871.ctop' for step 'p565'")
        path = self._path("corners", PREDECESSOR, "as-committed.report.json")
        archived = json.loads(path.read_bytes())
        swap_names("as-committed", archived)
        path.write_text(json.dumps(archived))
        with self.assertRaisesRegex(ValueError, "unexpected measurement"):
            m.load_replay_predecessor(PREDECESSOR)

    def test_missing_job_provenance_preserves_the_previous_latest(self):
        def remove_version(variant, report):
            if variant == "all-removed":
                del report["environment"]["remote"]["runner_klt_version"]

        self._assert_replay_refuses_report(remove_version, "all-removed: missing runner_klt_version")

    def test_client_digest_with_the_same_version_is_refused(self):
        def substitute_client_build(variant, report):
            env = report["environment"]
            self.assertEqual(env["engine_build"]["version_banner"], env["client_engine_build"]["version_banner"])
            self.assertNotEqual(env["engine_build"]["binary_sha256"], env["client_engine_build"]["binary_sha256"])
            env["engine_build"] = env["client_engine_build"]

        self._assert_replay_refuses_report(substitute_client_build, "engine_build digest differs from the worker capture")

    def test_rounded_voltage_alias_is_refused_in_new_and_archived_reports(self):
        def change_voltage(variant, report):
            if variant == "as-committed":
                tt = next(c for c in report["corners"] if c["corner_id"] == "tt/1.800V/27C")
                tt["supply_v"]["vsup"] = 1.804
                tt["corner_id"] = "tt/1.804V/27C"

        reason = "unrequested: [('tt', 27.0, 1.804)]"
        self._assert_replay_refuses_report(change_voltage, reason)
        path = self._path("corners", PREDECESSOR, "as-committed.report.json")
        archived = json.loads(path.read_bytes())
        change_voltage("as-committed", archived)
        path.write_text(json.dumps(archived))
        with self.assertRaisesRegex(ValueError, re.escape(reason)):
            m.load_replay_predecessor(PREDECESSOR)

    def test_cached_record_refuses_an_unrequested_supply(self):
        workdir = self._cached_workdir()
        path = workdir / "as-committed" / "report.json"
        report = json.loads(path.read_bytes())
        corner = next(c for c in report["corners"] if c["corner_id"] == "tt/1.800V/27C")
        corner.update(supply_v={"vsup": 1.804}, corner_id="tt/1.804V/27C")
        path.write_text(json.dumps(report))
        before = self._archive_bytes()
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(["--record", "--supersedes", PREDECESSOR, "--workdir", str(workdir)]), 1)
        self.assertIn("unrequested: [('tt', 27.0, 1.804)]", err.getvalue())
        self.assertEqual(self._archive_bytes(), before)

    def test_in_grid_voltage_swap_is_refused_before_decoding(self):
        def swap_supplies(variant, report):
            if variant == "as-committed":
                rows = {row["corner_id"]: row for row in report["corners"]}
                lo, hi = rows["tt/1.620V/27C"], rows["tt/1.980V/27C"]
                lo["supply_v"], hi["supply_v"] = hi["supply_v"], lo["supply_v"]

        reason = "as-committed: corner ID 'tt/1.620V/27C'"
        self._assert_replay_refuses_report(swap_supplies, reason)
        workdir = self._cached_workdir()
        for path in (self._path("corners", PREDECESSOR, "as-committed.report.json"),
                     workdir / "as-committed" / "report.json"):
            report = json.loads(path.read_bytes())
            swap_supplies("as-committed", report)
            path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, re.escape(reason)):
            m.load_replay_predecessor(PREDECESSOR)
        before = self._archive_bytes()
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(["--record", "--supersedes", PREDECESSOR, "--workdir", str(workdir)]), 1)
        self.assertIn(reason, err.getvalue())
        self.assertEqual(self._archive_bytes(), before)

    def test_record_resubmits_after_either_input_changes(self):
        for change in ("deck", "request", "unfingerprinted"):
            with self.subTest(change=change):
                workdir = self._cached_workdir()
                cached = workdir / "as-committed"
                old_report = (cached / "report.json").read_bytes()
                dut = Path(self.tmp.name) / "dut.spice"
                dut.write_text(m.DUT_NETLIST.read_text() + ("* changed deck\n" if change == "deck" else ""))
                args = ["--record", "--supersedes", PREDECESSOR, "--workdir", str(workdir)]
                if change == "request":
                    args += ["--timeout-s", "1200"]
                if change == "unfingerprinted":
                    (cached / "inputs.sha256").unlink()
                # Stop at the first real cache miss, before invoking the fleet.
                run = mock.Mock(side_effect=m.klt_sim.SubmitError("offline cache miss"))
                before = self._archive_bytes()
                with (
                    mock.patch.object(m, "DUT_NETLIST", dut),
                    mock.patch.object(m.klt_sim, "submit", partial(m.klt_sim.submit, runner=run)),
                    contextlib.redirect_stderr(io.StringIO()) as err,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(m.main(args), 1)
                run.assert_called_once()
                self.assertIn("offline cache miss", err.getvalue())
                self.assertFalse((cached / "report.json").exists())
                self.assertIn(old_report, [p.read_bytes() for p in cached.glob("report.stale-*.json")])
                self.assertEqual(self._archive_bytes(), before)

    def test_record_uses_one_dut_read_for_all_jobs_and_the_snapshot(self):
        workdir = self._cached_workdir()
        dut = Path(self.tmp.name) / "dut.spice"
        shutil.copyfile(m.DUT_NETLIST, dut)
        submit = m.klt_sim.submit

        def change_checkout(request, outdir, **kwargs):
            if request.parent.name == "as-committed":
                dut.write_text("* checkout changed after the first deck was staged\n")
            return submit(request, outdir, **kwargs)

        record_id = "20261228-000000-abcdef01"
        with (
            mock.patch.object(m, "DUT_NETLIST", dut),
            mock.patch.object(m.evidence, "new_record_id", return_value=record_id),
            mock.patch.object(m.klt_sim, "submit", side_effect=change_checkout),
            mock.patch.object(m.klt_sim, "client_version", return_value="test"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(m.main(["--record", "--workdir", str(workdir), "--supersedes", PREDECESSOR]), 0)
        record = m.load_replay_predecessor(record_id)
        self.assertEqual(record.decks, m.load_replay_predecessor(PREDECESSOR).decks)

    def test_publication_collision_rolls_back_only_the_new_snapshot(self):
        record_id = "20261228-123456-abcdef01"
        with mock.patch.object(m.evidence, "new_record_id", return_value=record_id):
            with m._new_record("* new deck") as (prov, _):
                record = self._path("records", f"{record_id}.md")
                record.write_text("existing evidence\n")
                with self.assertRaises(FileExistsError):
                    m._publish_record(prov, ["new evidence"], PREDECESSOR)
        self.assertEqual(record.read_text(), "existing evidence\n")
        self.assertFalse(self._path("netlist-snapshots", f"{record_id}.spice").exists())
        self.assertEqual(self._path("records", "LATEST").read_text(), f"{PREDECESSOR}.md\n")

    def test_run_replay_refuses_before_any_submission(self):
        """The end-to-end guard: a tampered snapshot makes `run_replay` exit 1
        with no `klt sim` call, no snapshot minted and no record written."""
        p = self._path("netlist-snapshots", f"{PREDECESSOR}.spice")
        p.write_text(p.read_text() + "* stray\n")
        before = sorted(str(q) for q in self.dir.rglob("*"))
        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.klt_sim, "submit", side_effect=AssertionError("submitted")) as submit,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(m.run_replay(PREDECESSOR), 1)
        submit.assert_not_called()
        self.assertIn("differs from its recorded SHA-256", err.getvalue())
        self.assertEqual(sorted(str(q) for q in self.dir.rglob("*")), before)

    def test_a_second_successor_is_refused(self):
        successor = "20261227-000000-abcdef1"
        self._path("records", f"{successor}.md").write_text(
            f"# Record {successor}\n\n- **Record ID**: {successor}\n"
            f"- **Supersedes**: {PREDECESSOR}\n"
        )
        workdir = self._cached_workdir()
        before = self._archive_bytes()
        for mode in ("--record", "--replay"):
            with (
                self.subTest(mode=mode),
                mock.patch.object(m.toolchain, "preflight", return_value=None),
                mock.patch.object(m.evidence, "new_record_id") as allocate,
                mock.patch.object(m.klt_sim, "submit", side_effect=AssertionError("submitted")) as submit,
                contextlib.redirect_stderr(io.StringIO()) as err,
            ):
                self.assertEqual(m.main([mode, "--supersedes", f"records/{PREDECESSOR}.md",
                                         "--workdir", str(workdir)]), 1)
                self.assertIn(f"{successor}.md already does", err.getvalue())
                allocate.assert_not_called()
                submit.assert_not_called()
                self.assertEqual(self._archive_bytes(), before)

    def test_record_and_replay_can_publish_only_one_direct_successor(self):
        # Both modes have passed their pre-submit check and finished their jobs
        # before either attempts publication. Force contention on the same chain.
        ids = ("20261228-000000-abcdef01", "20261228-000001-abcdef01")
        ready = threading.Barrier(2, timeout=20)
        publish_record = m._publish_record
        workdir = self._cached_workdir()

        def publish_together(*args):
            ready.wait()
            return publish_record(*args)

        def submit(request, outdir, *, report_path=None, **kwargs):
            cached = workdir / request.parent.name / "report.json"
            if report_path is not None:
                shutil.copyfile(cached, report_path)
            return json.loads(cached.read_bytes())

        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "new_record_id", side_effect=ids),
            mock.patch.object(m.klt_sim, "submit", side_effect=submit),
            mock.patch.object(m.klt_sim, "client_version", return_value="test"),
            mock.patch.object(m, "_publish_record", side_effect=publish_together),
            contextlib.redirect_stderr(io.StringIO()) as err,
            contextlib.redirect_stdout(io.StringIO()),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            futures = [pool.submit(m.main, [mode, "--supersedes", PREDECESSOR, "--workdir", str(workdir)])
                       for mode in ("--record", "--replay")]
            self.assertCountEqual([f.result() for f in futures], [0, 1])
        winner = self._path("records", "LATEST").read_text().strip().removesuffix(".md")
        self.assertIn(winner, ids)
        self.assertIn(f"{winner}.md already does", err.getvalue())
        for record_id in ids:
            self.assertEqual(self._path("records", f"{record_id}.md").exists(), record_id == winner)
            self.assertEqual(self._path("netlist-snapshots", f"{record_id}.spice").exists(), record_id == winner)
        self.assertEqual(m.load_replay_predecessor(winner).record_id, winner)

    def test_missing_toolchain_skips_before_loading_archive(self):
        missing = m.toolchain.CheckResult(status=3, messages=["ngspice not found on PATH"])
        with (
            mock.patch.object(m.toolchain, "check_env", return_value=missing),
            mock.patch.object(m, "load_replay_predecessor") as load,
            mock.patch.object(m.klt_sim, "submit") as submit,
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(m.run_replay(PREDECESSOR), 0)
        self.assertIn("SKIP: ngspice or the pinned PDK is not installed", out.getvalue())
        load.assert_not_called()
        submit.assert_not_called()

    def test_capacity_wait_and_backend_are_pinned(self):
        submit = mock.patch.object(m.klt_sim, "submit", side_effect=AssertionError("submitted"))
        with submit as spy, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(m.run_replay(PREDECESSOR, capacity_wait_s=599), 1)
            self.assertEqual(m.run_replay(PREDECESSOR, capacity_wait_s=None), 1)
            self.assertEqual(m.run_replay(PREDECESSOR, backend="local"), 1)
        spy.assert_not_called()


class TestReportChecks(unittest.TestCase):
    def setUp(self):
        self.cids = m.corner_ids()

    def test_explicit_backend_preserves_stimulus_and_grid_checks(self):
        request = m.build_request("tb.spice", self.cids, backend="batch")
        wrong_stimulus = copy.deepcopy(request)
        wrong_stimulus["analysis_steps"][0]["alter"]["vtp"] = 0.5
        wrong_grid = copy.deepcopy(request)
        wrong_grid["exclude"].pop()
        for invalid in (wrong_stimulus, wrong_grid, {**request, "backend": "local"}, {**request, "backend": None}):
            with self.assertRaisesRegex(ValueError, "is not the request this campaign builds"):
                m.check_archived_request(invalid, self.cids, "archived request")

    def test_corner_identities(self):
        rep = _report()
        self.assertIsNone(m.check_corner_identities(rep, self.cids))
        dropped = copy.deepcopy(rep)
        dropped["corners"].pop(4)
        msg = m.check_corner_identities(dropped, self.cids)
        self.assertIn(f"missing: [{m.corners_mod.parse_corner_id(self.cids[4])!r}]", msg)
        dup = copy.deepcopy(rep)
        dup["corners"][1] = copy.deepcopy(dup["corners"][0])
        self.assertIn(f"duplicated: [{m.corners_mod.parse_corner_id(self.cids[0])!r}]", m.check_corner_identities(dup, self.cids))
        extra = copy.deepcopy(rep)
        extra["corners"].append({**extra["corners"][0], "supply_v": {"vsup": 1.7}, "corner_id": "tt/1.700V/27C"})
        self.assertIn("unrequested: [('tt', 27.0, 1.7)]", m.check_corner_identities(extra, self.cids))
        nosupply = copy.deepcopy(rep)
        nosupply["corners"][0].pop("supply_v")
        self.assertIn("reports neither supply_v", m.check_corner_identities(nosupply, self.cids))

    def test_measurement_pairs_are_unique_and_complete_per_corner(self):
        report = _report()
        steps = m.build_request("tb.spice", self.cids)["analysis_steps"]
        rows = report["corners"][0]["measurements"]
        rows.reverse()
        self.assertIsNone(m.check_measurement_steps(report, steps))
        rows.append(rows[0].copy())
        self.assertIn("duplicate measurement", m.check_measurement_steps(report, steps))
        rows.pop()
        rows.pop()
        self.assertIn("missing measurements", m.check_measurement_steps(report, steps))
        self.assertIsNone(m.check_measurement_steps(report, steps, allow_missing=True))
        del rows[0]["step"]
        self.assertIn("unexpected measurement", m.check_measurement_steps(report, steps, allow_missing=True))

    def test_input_hash(self):
        deck = b"V1 a 0 1\n"
        rep = _report(deck_sha=hashlib.sha256(deck).hexdigest())
        self.assertIsNone(m.check_input_hash(rep, deck))
        rep = _report(deck_sha="0" * 64)
        self.assertRegex(m.check_input_hash(rep, deck), re.escape(f"sha256:{hashlib.sha256(deck).hexdigest()}"))

    def test_target_pdk_line_names_the_requests_pdk_at_the_pin(self):
        self.assertEqual(m.target_pdk_line({"models": {"pdk": "sky130A"}}), TARGET_PDK)
        self.assertEqual(m.target_pdk_line({"models": {"pdk": "other"}}), f"other @ {TARGET_PIN}")

    def test_clean_reports_have_no_shortfalls(self):
        decks = {v: f"deck {v}\n".encode() for v in m.VARIANTS}
        reports = {v: _report(variant=v, deck_sha=hashlib.sha256(decks[v]).hexdigest()) for v in m.VARIANTS}
        self.assertEqual(m.replay_shortfalls(reports, decks, self.cids, _analysis(reports), TARGET_PDK), [])
        self.assertEqual(m.campaign_digest(m._replay_infos(reports)), DIGEST)

    def test_shortfalls_name_each_unmet_condition(self):
        decks = {v: f"deck {v}\n".encode() for v in m.VARIANTS}
        base = {v: _report(variant=v, deck_sha=hashlib.sha256(decks[v]).hexdigest()) for v in m.VARIANTS}
        cases = []
        r = copy.deepcopy(base)
        r["no-msw"] = _report(variant="no-msw", pdk_stamp="open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b",
                              deck_sha=hashlib.sha256(decks["no-msw"]).hexdigest())
        cases.append((r, [f"no-msw: executing-worker PDK is not `{TARGET_PDK}` (seen: ['sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b'])"]))
        r = copy.deepcopy(base)
        r["all-removed"]["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
        cases.append((r, ["all-removed: the report's input hash"]))
        r = copy.deepcopy(base)
        r["no-csamp"]["corners"].pop(4)
        missing = m.corners_mod.parse_corner_id(self.cids[4])
        cases.append((r, [f"no-csamp: report corners do not match the request (duplicated: none; missing: [{missing!r}]; unrequested: none)",
                          f"corners incomplete in at least one variant: {self.cids[4]}"]))
        r = copy.deepcopy(base)
        r["as-committed"]["corners"][3]["measurements"][2]["value"] = None
        cases.append((r, [f"corners incomplete in at least one variant: {self.cids[3]}"]))
        r = copy.deepcopy(base)
        for c in r["no-csamp"]["corners"]:
            for meas in c["measurements"]:
                meas["value"] = meas["value"] if "ctop" not in meas["name"] else None
        cases.append((r, ["corners incomplete in at least one variant: " + ", ".join(self.cids)]))
        r = copy.deepcopy(base)
        r["no-choff"]["environment"]["engine_build"]["binary_sha256"] = None
        r["no-choff"]["environment"]["engine_build"]["reason"] = "not_collected"
        cases.append((r, ["no single executing-worker ngspice binary sha256 across the six variants (seen: "
                          + repr(DIGEST) + ", null (not_collected))"]))
        r = copy.deepcopy(base)
        r["no-choff"]["environment"]["engine_build"]["binary_sha256"] = OTHER_DIGEST
        r["no-choff"]["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = OTHER_DIGEST
        cases.append((r, ["no single executing-worker ngspice binary sha256 across the six variants (seen: "
                          + repr(DIGEST) + ", " + repr(OTHER_DIGEST) + ")"]))
        r = copy.deepcopy(base)
        r["no-choff"]["environment"]["remote"]["worker_environment"]["simulator"]["version_banner"] = \
            "** ngspice-46 : Circuit level simulation program\n"
        cases.append((r, ["no single executing-worker ngspice version across the six variants (seen: ['ngspice-46', 'ngspice-47'])"]))
        r = copy.deepcopy(base)
        r["no-choff"]["environment"]["remote"]["worker_environment"]["simulator"]["version_banner"] = ""
        cases.append((r, ["no-choff: no single executing-worker ngspice version",
                          "no single executing-worker ngspice version across the six variants"]))
        r = copy.deepcopy(base)
        remote = r["no-choff"]["environment"]["remote"]
        r["no-choff"]["environment"]["remote"] = {"fleet": [remote, {**remote, "job_id": None}]}
        cases.append((r, ["no-choff: expected one unsharded batch job with a job_id"]))
        for field in ("job_id", "client_klt_version", "runner_klt_version"):
            r = copy.deepcopy(base)
            del r["no-csamp"]["environment"]["remote"][field]
            message = "expected one unsharded batch job with a job_id" if field == "job_id" else f"missing {field}"
            cases.append((r, [f"no-csamp: {message}"]))
        r = copy.deepcopy(base)
        r["no-msw"]["environment"]["remote"]["exit_code"] = "1"
        cases.append((r, [f"no-msw: job {JOB_IDS['no-msw']} reported state done, exit 1"]))
        for i, (reports, expected) in enumerate(cases):
            with self.subTest(case=i):
                problems = m.replay_shortfalls(reports, decks, self.cids, _analysis(reports), TARGET_PDK)
                for text in expected:
                    self.assertTrue(any(text in p for p in problems), (text, problems))
        # A moved capacitance is a result, never a shortfall.
        r = copy.deepcopy(base)
        for c in r["as-committed"]["corners"]:
            for meas in c["measurements"]:
                meas["value"] *= 1.02
        self.assertEqual(m.replay_shortfalls(r, decks, self.cids, _analysis(r), TARGET_PDK), [])


class TestComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = m.load_replay_predecessor(PREDECESSOR)
        cls.cids = m.corner_ids()

    def _rows(self, lines: list[str]) -> list[str]:
        """The data rows of the first comparison table (up to its blank line)."""
        header = next(i for i, ln in enumerate(lines) if ln.startswith("| corner-id | C_u old (fF)"))
        rows = []
        for ln in lines[header + 2:]:
            if not ln.startswith("| `"):
                break
            rows.append(ln)
        return rows

    def test_identical_analyses_render_zero_deltas_and_full_agreement(self):
        lines = m.comparison_lines(self.old, self.old.analysis, self.cids, "NEW")
        self.assertEqual(lines[0], f"## Comparison with the superseded record (`{PREDECESSOR}`, issue #811)")
        rows = self._rows(lines)
        self.assertEqual(len(rows), 13)
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertEqual(cells[5], "+0.000", row)
            self.assertEqual(cells[8], "+0.000", row)
            self.assertEqual((cells[9], cells[10]), ("yes", "yes"), row)
        text = "\n".join(lines)
        self.assertIn("13/13 corners complete in all six variants here; 13/13 there", text)
        self.assertIn("13/13 corners within the 0.001 fF tolerance.", text)
        self.assertIn("13/13 corners within the 0.001 C_u tolerance.", text)
        self.assertIn("13/13 corners rank the four contributors in the same order", text)
        self.assertIn("13/13 corners keep the four contributors summing to C_par", text)
        self.assertIn("same in both records at 2/2 corners", text)
        self.assertIn("informational reading", text)
        self.assertIn("The comparison tolerance is 0.001 fF (0.001 C_u), the predecessor's printed resolution", text)
        self.assertIn("this run's six under `corners/NEW/`", text)
        self.assertNotIn("<this record>", text)
        self.assertNotIn("FAIL", text)
        self.assertNotIn("MOVED", text)

    def test_a_moved_capacitance_is_listed_not_graded(self):
        new = copy.deepcopy(self.old.analysis)
        # hh_27c_1.80v: +0.002 fF on C_par (past the fF tolerance) with C_u unchanged,
        # so C_par in C_u moves by ~0.0002 -- inside the C_u tolerance.
        for pt in new["hh_27c_1.80v"]["p"] + new["hh_27c_1.80v"]["n"]:
            pt["c_par_f"] += 2e-18 + 0.0
            pt["c_node_f"] += 2e-18
        new["hh_27c_1.80v"]["p_summary"] = m.summarize(new["hh_27c_1.80v"]["p"])
        new["hh_27c_1.80v"]["n_summary"] = m.summarize(new["hh_27c_1.80v"]["n"])
        lines = m.comparison_lines(self.old, new, self.cids, "NEW")
        text = "\n".join(lines)
        row = next(r for r in self._rows(lines) if r.startswith("| `hh_27c_1.80v`"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        self.assertEqual(cells[5], "+0.002")
        self.assertEqual(cells[9], "MOVED")
        self.assertIn("largest |delta| 0.002 at `hh_27c_1.80v`; 12/13 corners within the 0.001 fF tolerance "
                      "(moved at `hh_27c_1.80v`)", text)
        self.assertNotIn("FAIL", text)
        # The composition table still renders that corner from its own analysis.
        comp_rows = [r for r in lines if r.startswith("| `hh_27c_1.80v` |")]
        self.assertEqual(len(comp_rows), 2)

    def test_an_incomplete_corner_here_is_reported(self):
        new = copy.deepcopy(self.old.analysis)
        new["ll_27c_1.80v"] = {"complete": False}
        lines = m.comparison_lines(self.old, new, self.cids, "NEW")
        text = "\n".join(lines)
        self.assertIn("12/13 corners complete in all six variants here; 13/13 there. Incomplete here: `ll_27c_1.80v`", text)
        self.assertIn("| `ll_27c_1.80v` | -- | -- | -- | -- | -- | -- | -- | -- | -- | INCOMPLETE (here) |", text)
        self.assertIn("12/12 corners within the 0.001 fF tolerance", text)


class TestReplayWriter(unittest.TestCase):
    def test_successor_record_names_the_predecessor_and_the_worker(self):
        old = m.load_replay_predecessor(PREDECESSOR)
        cids = m.corner_ids()
        reports = m.load_replay_predecessor(SUCCESSOR).reports
        data = m.assemble({v: m.read_report(r) for v, r in reports.items()}, cids, "batch", echo=False)
        analysis = m.analyze(data, cids)
        with tempfile.TemporaryDirectory() as tmp:
            prov = provenance_fixture.make_fake_resolve()(Path(tmp), old.snapshot)
            text = "\n".join(m._replay_record_lines(old, analysis, data, cids, reports, prov))
        self.assertTrue(text.startswith("# CDAC top-plate parasitic capacitance C_par -- replay on the batch fleet -- REC\n"))
        self.assertIn("- **Record ID**: REC", text)
        self.assertIn(f"supersedes [`records/{PREDECESSOR}.md`]({PREDECESSOR}.md) for the same claim", text)
        self.assertIn(f"- **Supersedes**: {PREDECESSOR}", text)
        self.assertIn(f"Written by `{m.WRITER} --replay`.", text)
        self.assertIn("- **Overall**: COMPLETE", text)
        self.assertIn("from the predecessor's archived decks in hold", text)
        # The predecessor's own four tables, rendered from the replayed reports.
        for title in ("## Total `C_par` per corner", "## C(V) curves", "## Composition (testbench-only leave-one-out",
                      "## Cross-check against DR-022"):
            self.assertIn(title, text)
        # The `klt sim` block: one row per variant, the worker digest line.
        self.assertIn("## `klt sim` runs", text)
        for v in m.VARIANTS:
            self.assertRegex(text, rf"\| `{v}` \| `klt-sim-[0-9a-f]+` \| `done` \| `0` \|")
        self.assertIn("executing ngspice binary sha256 (worker, one digest across all six jobs): `", text)
        self.assertIn("sourced from each report's `environment.engine_build.binary_sha256`", text)
        # The comparison and the disclosed differences.
        self.assertIn(f"## Comparison with the superseded record (`{PREDECESSOR}`, issue #811)", text)
        self.assertIn("### Differences from the superseded record that bear on the comparison", text)
        self.assertIn("- **PDK**: sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", text)
        self.assertIn("no common worker SHA-256 established", text)
        self.assertIn("engine_build identifies ngspice-42, worker reports ngspice-46", text)
        self.assertIn("23520 s exceeds the fleet's whole-job ceiling of 3600 s", text)
        self.assertRegex(text, r"The slowest of the six jobs here finished in \d+ s \(there: \d+ s\)")
        self.assertIn("No request field was changed to make the replay fit.", text)
        self.assertIn("## Environment", text)
        self.assertIn(f"- klt (client): {reports['as-committed']['environment']['remote']['client_klt_version']}", text)


if __name__ == "__main__":
    unittest.main()
