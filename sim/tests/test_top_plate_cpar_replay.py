"""PDK-free unit tests for the --replay path of
sim/top-plate-cpar/run_top_plate_cpar.py (issue #811): the archived inputs a
replay accepts, the report checks that gate a successor, the old-vs-new
comparison, and the superseding record -- all against the committed record
`20261101-183325-60421e38` and its archived requests and reports, which are
deterministic evidence. Nothing under sim/top-plate-cpar/ is written and no
`klt sim` is run."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "tests"))
sys.path.insert(0, str(SIM_DIR / "top-plate-cpar"))

import provenance_fixture  # noqa: E402
import run_top_plate_cpar as m  # noqa: E402
from harness import evidence, klt_sim, pdk  # noqa: E402

PREDECESSOR = "20261101-183325-60421e38"
TARGET_PIN = pdk.resolve().open_pdks_commit_expected
TARGET_PDK = f"sky130A @ {TARGET_PIN}"
NG47_BANNER = "******\n** ngspice-47 : Circuit level simulation program\n******\n"
DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64


def _report(pdk_stamp: str = f"open_pdks {TARGET_PIN}", banner: str = NG47_BANNER,
            digest: str | None = DIGEST, deck_sha: str | None = None) -> dict:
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
                "provider": "aws-batch-fleet", "job_id": "klt-sim-000000000000", "state": "done",
                "exit_code": "0", "instance_type": "m6i.4xlarge", "lifecycle": "spot",
                "elapsed_seconds": 95, "runner_klt_version": "0.10.0",
                "client_klt_version": "0.10.14.dev890+g7f510ae0cc2a", "runner_compatibility": "match",
                "worker_environment": {"pdk": {"variant": "sky130A", "stamp_text": pdk_stamp},
                                       "simulator": {"version_banner": banner}},
            },
        },
        "provenance": {"input": {"content_hash": f"sha256:{deck_sha}"} if deck_sha else {}},
        "corners": corners,
    }


def _reports(**kw) -> dict[str, dict]:
    return {v: _report(**kw) for v in m.VARIANTS}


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
        self.assertEqual(old.decks["as-committed"], old.snapshot)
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
        for archive_file in (Path("records") / f"{PREDECESSOR}.md",
                             Path("netlist-snapshots") / f"{PREDECESSOR}.spice"):
            target = self.dir / archive_file
            target.parent.mkdir(parents=True)
            shutil.copyfile(m.EXPERIMENT_DIR / archive_file, target)
        archive_dir = Path("corners") / PREDECESSOR
        shutil.copytree(m.EXPERIMENT_DIR / archive_dir, self.dir / archive_dir)
        experiment_dir = mock.patch.object(m, "EXPERIMENT_DIR", self.dir)
        experiment_dir.start()
        self.addCleanup(experiment_dir.stop)

    def _path(self, *parts: str) -> Path:
        return self.dir.joinpath(*parts)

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

    def test_request_loses_a_corner(self):
        p = self._path("corners", PREDECESSOR, "requests", "as-committed.request.json")
        req = json.loads(p.read_text())
        req["corners"]["process"].remove("hh")
        p.write_text(json.dumps(req, indent=1) + "\n")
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
        with (
            mock.patch.object(m.toolchain, "preflight", return_value=None),
            mock.patch.object(m.evidence, "resolve_provenance") as allocate,
            mock.patch.object(m.klt_sim, "submit", side_effect=AssertionError("submitted")) as submit,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(m.run_replay(PREDECESSOR), 1)
        self.assertIn(f"{successor}.md already does", err.getvalue())
        allocate.assert_not_called()
        submit.assert_not_called()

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

    def test_corner_identities(self):
        rep = _report()
        self.assertIsNone(m.check_corner_identities(rep, self.cids))
        dropped = copy.deepcopy(rep)
        dropped["corners"].pop(4)
        msg = m.check_corner_identities(dropped, self.cids)
        self.assertIn(f"missing: ['{self.cids[4]}']", msg)
        dup = copy.deepcopy(rep)
        dup["corners"][1] = copy.deepcopy(dup["corners"][0])
        self.assertIn(f"duplicated: ['{self.cids[0]}']", m.check_corner_identities(dup, self.cids))
        extra = copy.deepcopy(rep)
        extra["corners"].append({**copy.deepcopy(extra["corners"][0]), "supply_v": {"vsup": 1.7}})
        self.assertIn("unrequested: ['tt_27c_1.70v']", m.check_corner_identities(extra, self.cids))
        nosupply = copy.deepcopy(rep)
        nosupply["corners"][0].pop("supply_v")
        self.assertIn("reports neither supply_v", m.check_corner_identities(nosupply, self.cids))

    def test_input_hash(self):
        deck = "V1 a 0 1\n"
        rep = _report(deck_sha=evidence.sha256_text(deck))
        self.assertIsNone(m.check_input_hash(rep, deck))
        rep = _report(deck_sha="0" * 64)
        self.assertRegex(m.check_input_hash(rep, deck), re.escape(f"sha256:{evidence.sha256_text(deck)}"))

    def test_target_pdk_line_names_the_requests_pdk_at_the_pin(self):
        self.assertEqual(m.target_pdk_line({"models": {"pdk": "sky130A"}}), TARGET_PDK)
        self.assertEqual(m.target_pdk_line({"models": {"pdk": "other"}}), f"other @ {TARGET_PIN}")

    def test_clean_reports_have_no_shortfalls(self):
        decks = {v: f"deck {v}\n" for v in m.VARIANTS}
        reports = {v: _report(deck_sha=evidence.sha256_text(decks[v])) for v in m.VARIANTS}
        self.assertEqual(m.replay_shortfalls(reports, decks, self.cids, _analysis(reports), TARGET_PDK), [])
        self.assertEqual(m.campaign_digest(reports), DIGEST)

    def test_shortfalls_name_each_unmet_condition(self):
        decks = {v: f"deck {v}\n" for v in m.VARIANTS}
        base = {v: _report(deck_sha=evidence.sha256_text(decks[v])) for v in m.VARIANTS}
        cases = []
        r = copy.deepcopy(base)
        r["no-msw"] = _report(pdk_stamp="open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b",
                              deck_sha=evidence.sha256_text(decks["no-msw"]))
        cases.append((r, [f"no-msw: executing-worker PDK is not `{TARGET_PDK}` (seen: ['sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b'])"]))
        r = copy.deepcopy(base)
        r["all-removed"]["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
        cases.append((r, ["all-removed: the report's input hash"]))
        r = copy.deepcopy(base)
        r["no-csamp"]["corners"].pop(4)
        cases.append((r, [f"no-csamp: report corners do not match the request (duplicated: none; missing: ['{self.cids[4]}']; unrequested: none)",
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
        reports = old.reports
        data = m.assemble({v: m.read_report(r) for v, r in reports.items()}, cids, "batch", echo=False)
        analysis = m.analyze(data, cids)
        with tempfile.TemporaryDirectory() as tmp:
            prov = provenance_fixture.make_fake_resolve()(Path(tmp), old.snapshot)
            out = contextlib.redirect_stdout(io.StringIO())
            with out:
                path = m.write_replay_record(old, analysis, data, cids, reports, prov)
            text = path.read_text()
            self.assertEqual(sorted(p.name for p in Path(tmp).rglob("*") if p.is_file()),
                             ["REC.md", "REC.spice"])
            self.assertEqual((Path(tmp) / "netlist-snapshots" / "REC.spice").read_text(), old.snapshot)
        self.assertTrue(text.startswith("# CDAC top-plate parasitic capacitance C_par -- replay on the batch fleet -- REC\n"))
        self.assertIn("- **Record ID**: REC", text)
        self.assertIn(f"supersedes [`records/{PREDECESSOR}.md`]({PREDECESSOR}.md) for the same claim", text)
        self.assertIn(f"- **Supersedes**: {PREDECESSOR}", text)
        self.assertIn(f"Written by `{m.WRITER} --replay`.", text)
        self.assertIn("- **Overall**: COMPLETE", text)
        self.assertIn("as netlisted for the predecessor (archived; not re-netlisted here) in hold", text)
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
        self.assertIn("The predecessor recorded no worker binary digest, and none is claimed for it", text)
        self.assertIn("whose own `worker_environment.simulator` banner reads ngspice-46, so that digest is not the executing worker's", text)
        self.assertIn("re-netlisted", text)
        self.assertRegex(text, r"the slowest of the six jobs here finished in \d+ s \(there: \d+ s\)")
        self.assertIn("No request field was changed to make the replay fit.", text)
        self.assertIn("## Environment", text)
        self.assertIn(f"- klt (client): {old.reports['as-committed']['environment']['remote']['client_klt_version']}", text)


if __name__ == "__main__":
    unittest.main()
