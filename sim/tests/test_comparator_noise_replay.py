"""PDK-free unit tests for `noise-corners-replay`, the issue #811 replay of the
comparator input-referred noise corner campaign
(sim/comparator-decision/comparator_campaigns/noise_replay.py).

The failure class the issue names (#1101's review outcome): a "successor"
that measured a revised deck, a record citing a worker the report never
established, or an old-vs-new table whose old side is a re-reading of a
printed table nobody checked. So these pin the archived inputs a replay
accepts (the September record's snapshot, its nine committed logs, the
sign-off deck body), the report checks that gate a successor, the
old-vs-new comparison, and the record. The fixtures are the committed
record `20260906-065109-eedd532` and its committed evidence; fleet
submissions are mocked.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "tests"))
sys.path.insert(0, str(SIM_DIR / "comparator-decision"))

import provenance_fixture  # noqa: E402
from comparator_campaigns import noise_replay as m  # noqa: E402
from harness import pdk  # noqa: E402

PREDECESSOR = "20260906-065109-eedd532"
#: The DR-029 diagnostic that ran the same single-ended body on batch; its
#: report's input hash is the body this replay submits.
DR029_REPORT = (SIM_DIR / "comparator-decision" / "klt-sim" / "20261204-100428-0cb59e70"
                / "single-ended" / "report.json")
TARGET_PIN = pdk.resolve().open_pdks_commit_expected
TARGET_PDK = f"sky130A @ {TARGET_PIN}"
NG47_BANNER = "******\n** ngspice-47 : Circuit level simulation program\n******\n"
DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64
JOB_ID = "klt-sim-0123456789ab"
LOG_TAIL = "v(tail) = 2.873874e-02\n"


def _slug(cid: str) -> str:
    process, temp, sup = m.corners_mod.parse_corner_id(cid)
    return f"{process}_novdd_{'n' if temp < 0 else ''}{abs(temp):g}C_params_{'x' * 64}"


def _report(readings: dict[str, dict[str, float]], *, pdk_stamp: str = f"open_pdks {TARGET_PIN}",
            banner: str = NG47_BANNER, digest: str | None = DIGEST, deck_sha: str | None = None,
            scratch: Path | None = None) -> dict:
    """A `klt sim` batch report for the nine-corner replay request: every
    reading taken from `readings`, every worker fact filled in unless a test
    blanks it. With `scratch`, each unit's log and deck artifacts exist."""
    corners = []
    for cid, values in readings.items():
        process, temp, sup = m.corners_mod.parse_corner_id(cid)
        slug = _slug(cid)
        artifacts = {"log": None, "deck": None}
        if scratch is not None:
            unit = scratch / slug
            unit.mkdir(parents=True, exist_ok=True)
            (unit / "ngspice.log").write_text(f"* title\n{LOG_TAIL}")
            (unit / "corner.cir").write_text("* klt sim -- generated corner deck\n.end\n")
            artifacts = {"log": str(unit / "ngspice.log"), "deck": str(unit / "corner.cir")}
        measurements = [
            {"name": "op.v_tail", "value": values["tail"], "unit": "V", "status": "pass", "margin": None, "step": "op"},
            {"name": "op.v_dip", "value": values["dip"], "unit": "V", "status": "pass", "margin": None, "step": "op"},
            {"name": "op.v_din", "value": values["din"], "unit": "V", "status": "pass", "margin": None, "step": "op"},
            {"name": "nz.inoise", "value": values["se"], "unit": "V", "status": "pass", "margin": None, "step": "nz"},
            {"name": "nz.onoise", "value": values["on"], "unit": "V", "status": "pass", "margin": None, "step": "nz"},
        ]
        corners.append({
            "corner_id": f"{process}/novdd/{temp:g}C/params:vdd_val={sup:g}", "slug": slug,
            "process": process, "temperature_c": temp, "supply_v": {}, "params": {"vdd_val": sup},
            "status": "pass", "engine_exit_code": 0, "engine_killed_by_signal": None,
            "measurements": measurements, "diagnostics": [], "artifacts": artifacts,
            "steps": [{"name": "op", "kind": "op", "status": "ok"}, {"name": "nz", "kind": "noise", "status": "ok"}],
        })
    return {
        "schema_version": 3, "status": "pass", "corner_count": len(corners),
        "environment": {
            "engine_host": "worker",
            "engine_build": {"version_banner": banner, "binary_sha256": digest, "probe": "ok",
                             "reason": None if digest else "not_collected"},
            "backend": {"resolved": "batch", "source": "request"},
            "remote": {
                "provider": "aws-batch-fleet", "job_id": JOB_ID, "state": "done", "exit_code": "0",
                "instance_type": "c7i.4xlarge", "lifecycle": "spot", "elapsed_seconds": 14,
                "runner_klt_version": "0.10.0", "client_klt_version": "0.10.15.dev183+ge5995b9c21b3",
                "runner_compatibility": "match",
                "worker_environment": {"pdk": {"variant": "sky130A", "stamp_text": pdk_stamp},
                                       "simulator": {"version_banner": banner, "binary_sha256": digest}},
            },
        },
        "provenance": {"input": {"content_hash": f"sha256:{deck_sha}"} if deck_sha else {}},
        "corners": corners,
    }


def _clean(old: m.Predecessor) -> dict:
    report = _report(old.old, deck_sha=hashlib.sha256(old.body).hexdigest())
    assert m.replay_shortfalls(report, old.body, m.build_request(old.cids), TARGET_PDK, old.cids) == []
    return report


class TestReferenceForms(unittest.TestCase):
    def test_bare_id_path_and_link_forms(self):
        for form in (PREDECESSOR, f"records/{PREDECESSOR}.md",
                     f"[`records/{PREDECESSOR}.md`]({PREDECESSOR}.md)",
                     f"`{PREDECESSOR}` -- a trailing note is dropped"):
            with self.subTest(form=form):
                self.assertEqual(m.parse_record_id(form), PREDECESSOR)

    def test_anything_else_is_refused(self):
        for form in ("", "20260906", "records/x/y.md", f"records/{PREDECESSOR}.txt", "x -- " + PREDECESSOR):
            with self.subTest(form=form):
                with self.assertRaises(ValueError):
                    m.parse_record_id(form)


class TestRealPredecessor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = m.load_predecessor(PREDECESSOR)

    def test_loads_the_committed_september_record(self):
        old = self.old
        self.assertEqual(old.record_id, PREDECESSOR)
        self.assertEqual(len(old.cids), 9)
        self.assertEqual(old.binding_cid, "tt_125c_1.80v")
        self.assertEqual(m.evidence.sha256_text(old.snapshot),
                         m.record_field(m.section(old.text, "Environment"), "DUT netlist sha256").strip("`"))
        self.assertEqual(m.record_field(m.section(old.text, "Environment"), "PDK"),
                         "sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b")
        self.assertEqual(m.record_field(m.section(old.text, "Environment"), "ngspice"), "ngspice-46")
        self.assertIn(f"Written by `{m.PREDECESSOR_WRITER}`", old.text)

    def test_snapshot_is_the_generator_output_and_the_control_block_transcribes(self):
        old = self.old
        self.assertEqual(m.historical_deck("tt", 27.0, m.VDD), old.snapshot)
        self.assertEqual(m.record_field(old.text, "Corner matrix run"),
                         "process=['ff', 'fs', 'sf', 'ss', 'tt'], temperature_c=[-40, 27.0, 125], supply_v=[1.62, 1.8, 1.98] (9 points, one-at-a-time per sim/README.md)")
        self.assertEqual(m.control_block(old.snapshot), m.EXPECTED_CONTROL)
        steps = m.analysis_steps()
        self.assertEqual([s["name"] for s in steps], ["op", "nz"])
        self.assertEqual(steps[1]["analysis"]["args"], m.EXPECTED_CONTROL[3].removeprefix("noise "))
        self.assertEqual([meas["expr"] for s in steps for meas in s["measurements"]],
                         ["v(tail)", "v(dip)", "v(din)", "inoise_total", "onoise_total"])

    def test_every_deck_reduces_to_the_sign_off_body(self):
        body = m.body_circuit(m.KLT_BODY.read_text())
        self.assertEqual(len(body), 9)
        for cid, process, temp, sup in m.corner_points():
            with self.subTest(cid=cid):
                self.assertEqual(m.circuit_lines(m.historical_deck(process, temp, sup)), body)
                title = m.historical_deck(process, temp, sup).splitlines()[0]
                log = (m.EXPERIMENT_DIR / "corners" / PREDECESSOR / f"{cid}.log").read_text()
                self.assertEqual([t.lower() for t in m._TITLE_RE.findall(title)[0]],
                                 [t.lower() for t in m._TITLE_RE.findall(log)[0]])
        self.assertIn(".temp -40\n", m.historical_deck("tt", -40, 1.8))
        self.assertIn(".temp 27.0\n", m.historical_deck("tt", 27.0, 1.8))
        self.assertEqual([c for c, *_ in m.corner_points()], m.corner_ids())
        self.assertIn(["Vinp", "VINP", "0", "dc", "{vdd_val/2}", "AC", "1"], body)
        self.assertIn(["Vinn", "VINN", "0", "dc", "{vdd_val/2}"], body)

    def test_body_is_the_deck_the_dr029_diagnostic_ran(self):
        digest = "sha256:" + hashlib.sha256(self.old.body).hexdigest()
        self.assertEqual(json.loads(DR029_REPORT.read_text())["provenance"]["input"]["content_hash"], digest)

    def test_old_readings_are_the_logs_and_reproduce_the_printed_table(self):
        old = self.old
        worst = old.old["tt_125c_1.80v"]
        self.assertEqual(worst["se"], 6.111325e-04)
        self.assertEqual(worst["diff"], worst["se"] * m.SQRT2)
        self.assertEqual(m._mv(worst["diff"]), "0.8643")
        self.assertEqual(m._mv(old.old["tt_-40c_1.80v"]["diff"]), "0.5563")
        self.assertEqual(m.printed_row("tt_125c_1.80v", worst), "| `tt_125c_1.80v` | 0.6111 | 0.8643 | PASS |")
        self.assertEqual(sum(1 for c in old.cids if m._passes(old.old[c])[0]), 9)
        self.assertEqual(sum(1 for c in old.cids if m._passes(old.old[c])[1]), 1)   # tt_-40c_1.80v
        self.assertIn(m.record_field(old.text, "Claim"), old.text)
        self.assertTrue(m.record_field(old.text, "Claim").startswith("`spec/target-spec.md#numeric-rows--ratified-2026-08-19`"))

    def test_record_fields_the_successor_reuses_are_present(self):
        for label in ("Claim", "Corner matrix run", "Noise methodology", "Note", "Netlist provenance"):
            with self.subTest(label=label):
                self.assertTrue(m.record_field(self.old.text, label))


class TestLogParsing(unittest.TestCase):
    def test_readings_and_titles(self):
        log = (m.EXPERIMENT_DIR / "corners" / PREDECESSOR / "tt_-40c_1.80v.log").read_text()
        values = m.parse_log(log, "tt_-40c_1.80v")
        self.assertEqual(values, {"tail": 2.008217e-02, "dip": 0.323863, "din": 0.323863,
                                  "se": 3.933826e-04, "on": 6.990928e-04})

    def test_a_log_for_another_corner_is_refused(self):
        log = (m.EXPERIMENT_DIR / "corners" / PREDECESSOR / "tt_125c_1.80v.log").read_text()
        with self.assertRaisesRegex(ValueError, "titled corner=tt temp=125c supply=1.8v"):
            m.parse_log(log, "tt_27c_1.80v")

    def test_missing_duplicate_or_nonfinite_values_are_refused(self):
        log = (m.EXPERIMENT_DIR / "corners" / PREDECESSOR / "tt_27c_1.80v.log").read_text()
        with self.assertRaisesRegex(ValueError, "no value for se"):
            m.parse_log(log.replace("inoise_total = 4.814330e-04\n", ""), "tt_27c_1.80v")
        with self.assertRaisesRegex(ValueError, "prints inoise_total twice"):
            m.parse_log(log.replace("onoise_total", "inoise_total"), "tt_27c_1.80v")
        with self.assertRaisesRegex(ValueError, "non-finite"):
            m.parse_log(log.replace("4.814330e-04", "nan"), "tt_27c_1.80v")


class TestTamperedPredecessor(unittest.TestCase):
    """Each archived input, changed one at a time in a scratch copy of the
    family directory, is refused before anything is allocated."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="noise-replay-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        src = m.EXPERIMENT_DIR
        for rel in (f"records/{PREDECESSOR}.md", f"netlist-snapshots/{PREDECESSOR}.spice",
                    f"corners/{PREDECESSOR}", "testbench/klt/tb_body.spice"):
            dst = self.tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if (src / rel).is_dir():
                shutil.copytree(src / rel, dst)
            else:
                shutil.copyfile(src / rel, dst)
        self.patches = [mock.patch.object(m, "EXPERIMENT_DIR", self.tmp),
                        mock.patch.object(m, "KLT_BODY", self.tmp / "testbench/klt/tb_body.spice")]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        m.load_predecessor(PREDECESSOR)  # the scratch copy loads as-is

    def _record(self) -> Path:
        return self.tmp / f"records/{PREDECESSOR}.md"

    def test_snapshot_byte(self):
        p = self.tmp / f"netlist-snapshots/{PREDECESSOR}.spice"
        p.write_text(p.read_text().replace("W=8 nf=1", "W=9 nf=1"))
        with self.assertRaisesRegex(ValueError, "differs from its recorded SHA-256"):
            m.load_predecessor(PREDECESSOR)

    def test_a_record_digit_moved_against_its_logs(self):
        p = self._record()
        p.write_text(p.read_text().replace("| 0.6111 | 0.8643 | PASS |", "| 0.6111 | 0.8644 | PASS |", 1))
        with self.assertRaisesRegex(ValueError, "does not reproduce the record's printed table row"):
            m.load_predecessor(PREDECESSOR)

    def test_a_binding_corner_that_is_not_the_largest(self):
        p = self._record()
        p.write_text(p.read_text().replace("- **Binding corner**: `tt_125c_1.80v`", "- **Binding corner**: `tt_27c_1.62v`", 1))
        with self.assertRaisesRegex(ValueError, "binding corner is not the largest"):
            m.load_predecessor(PREDECESSOR)

    def test_another_writers_record(self):
        p = self._record()
        p.write_text(p.read_text().replace(f"Written by `{m.PREDECESSOR_WRITER}`", "Written by `sim/comparator-decision/run.py noise-drive`", 1))
        with self.assertRaisesRegex(ValueError, "was not written by"):
            m.load_predecessor(PREDECESSOR)

    def test_a_log_swapped_between_corners(self):
        d = self.tmp / f"corners/{PREDECESSOR}"
        a, b = d / "tt_27c_1.80v.log", d / "tt_27c_1.62v.log"
        a_text, b_text = a.read_text(), b.read_text()
        a.write_text(b_text)
        b.write_text(a_text)
        with self.assertRaisesRegex(ValueError, "titled corner=tt temp=27.0c supply=1.62v"):
            m.load_predecessor(PREDECESSOR)

    def test_a_missing_log(self):
        (self.tmp / f"corners/{PREDECESSOR}/fs_27c_1.80v.log").unlink()
        with self.assertRaisesRegex(ValueError, "committed no log for fs_27c_1.80v"):
            m.load_predecessor(PREDECESSOR)

    def test_a_body_that_is_not_the_predecessors_circuit(self):
        p = self.tmp / "testbench/klt/tb_body.spice"
        before = p.read_text()
        p.write_text(before.replace("L=0.5 W=8 nf=1", "L=0.5 W=9 nf=1", 1))
        self.assertNotEqual(p.read_text(), before)
        with self.assertRaisesRegex(ValueError, "tt_27c_1.80v: the predecessor's circuit, spelled on the supply parameter, is not tb_body.spice's circuit"):
            m.load_predecessor(PREDECESSOR)

    def test_a_body_with_a_dot_card_after_the_param_is_refused(self):
        p = self.tmp / "testbench/klt/tb_body.spice"
        p.write_text(p.read_text() + ".tran 1n\n")
        with self.assertRaisesRegex(ValueError, "carries a dot-card"):
            m.body_circuit(p.read_text())

    def test_a_common_mode_that_is_not_half_the_supply(self):
        deck = m.historical_deck("tt", 27.0, 1.62).replace("dc 0.81 AC 1", "dc 0.9 AC 1")
        with self.assertRaisesRegex(ValueError, "common mode is not half of the deck's own supply 1.62 V"):
            m.circuit_lines(deck)

    def test_a_control_block_with_another_sweep(self):
        deck = m.historical_deck("tt", 27.0, 1.8).replace("dec 20 1000 1e+09 20", "dec 10 1000 1e+09 20")
        self.assertNotEqual(m.control_block(deck), m.EXPECTED_CONTROL)

    def test_a_second_successor_is_refused(self):
        """Loading the archived inputs stays possible (tests and readers use
        it once a successor exists); the entry point and the publication
        step are what refuse a second direct successor."""
        (self.tmp / f"records/20261228-000000-abcdef0.md").write_text(
            f"# Record\n\n- **Record ID**: 20261228-000000-abcdef0\n\n- **Supersedes**: {PREDECESSOR}\n")
        self.assertEqual(m.load_predecessor(PREDECESSOR).record_id, PREDECESSOR)
        records = self.tmp / "records"
        with self.assertRaisesRegex(ValueError, "20261228-000000-abcdef0.md already does"):
            m.require_chain_head(records, PREDECESSOR)
        m.require_chain_head(records, "")
        m.require_chain_head(records, "(none)")


class TestRequest(unittest.TestCase):
    def test_request_is_the_nine_point_star_with_the_predecessors_analyses(self):
        cids = m.corner_ids()
        req = m.build_request(cids, backend="batch")
        self.assertEqual(req["netlist"], "tb_body.spice")
        self.assertEqual(req["engine"], "ngspice")
        self.assertEqual(req["models"], {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"})
        self.assertEqual(req["corners"], {"process": ["ff", "fs", "sf", "ss", "tt"],
                                          "params": {"vdd_val": [1.62, 1.8, 1.98]},
                                          "temperature_c": [-40.0, 27.0, 125.0]})
        self.assertEqual(len(req["exclude"]), 5 * 3 * 3 - 9)
        self.assertEqual(req["analysis_steps"], m.analysis_steps())
        self.assertEqual(req["options"]["ngspice_init"], list(m.NGSPICE_INIT))
        self.assertIn("option sparse", req["options"]["ngspice_init"])
        self.assertEqual(req["options"]["timeout_s"], m.TIMEOUT_S)
        self.assertTrue(req["options"]["keep_artifacts"])
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(m.target_pdk_line(req), TARGET_PDK)
        self.assertNotIn("supply_v", req["corners"])


class TestReportChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = m.load_predecessor(PREDECESSOR)
        cls.request = m.build_request(cls.old.cids)

    def _shortfalls(self, report):
        return m.replay_shortfalls(report, self.old.body, self.request, TARGET_PDK, self.old.cids)

    def test_clean_report_has_no_shortfalls_and_reads_back(self):
        report = _clean(self.old)
        self.assertEqual(self._shortfalls(report), [])
        new = m.read_report(report)
        self.assertEqual(sorted(new), sorted(self.old.cids))
        for cid in self.old.cids:
            for key in m.READING_KEYS:
                self.assertEqual(new[cid][key], self.old.old[cid][key], (cid, key))

    def test_shortfalls_name_each_unmet_condition(self):
        cases = {
            "report status is 'error'": lambda r: r.__setitem__("status", "error"),
            "expected one unsharded batch job": lambda r: r["environment"]["remote"].__setitem__("fleet", [{}]),
            "missing job_id": lambda r: r["environment"]["remote"].__setitem__("job_id", "unknown"),
            "reported state running": lambda r: r["environment"]["remote"].__setitem__("state", "running"),
            "exit 4": lambda r: r["environment"]["remote"].__setitem__("exit_code", "4"),
            "PDK is not": lambda r: r["environment"]["remote"]["worker_environment"]["pdk"].__setitem__(
                "stamp_text", "open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b"),
            "no executing-worker ngspice binary sha256": lambda r: _blank_digest(r),
            "engine_build digest differs from the worker capture": lambda r: r["environment"]["remote"][
                "worker_environment"]["simulator"].__setitem__("binary_sha256", OTHER_DIGEST),
            "engine_build identifies ngspice-46": lambda r: r["environment"]["engine_build"].__setitem__(
                "version_banner", NG47_BANNER.replace("47", "46")),
            "input hash": lambda r: r["provenance"]["input"].__setitem__("content_hash", "sha256:" + "c" * 64),
            "missing: ['tt_27c_1.80v']": lambda r: r["corners"].pop(0),
            "duplicated: ['tt_27c_1.80v']": lambda r: r["corners"].append(copy.deepcopy(r["corners"][0])),
            "disagrees with its coordinates": lambda r: r["corners"][0].__setitem__("temperature_c", 125.0),
            "does not report process": lambda r: r["corners"][0].__setitem__("params", {}),
            "missing measurements: nz.inoise": lambda r: r["corners"][0]["measurements"].pop(3),
            "unexpected measurement 'nz.inoise' for step 'op'": lambda r: r["corners"][0]["measurements"][3].__setitem__("step", "op"),
            "duplicate measurement": lambda r: r["corners"][0]["measurements"].append(dict(r["corners"][0]["measurements"][3])),
            "nz.inoise did not produce a finite value": lambda r: r["corners"][0]["measurements"][3].__setitem__("value", None),
            "corner status 'error'": lambda r: r["corners"][0].__setitem__("status", "error"),
            "engine exit code 3": lambda r: r["corners"][0].__setitem__("engine_exit_code", 3),
        }
        for text, tamper in cases.items():
            with self.subTest(text=text):
                report = _clean(self.old)
                tamper(report)
                problems = self._shortfalls(report)
                self.assertTrue(any(text in p for p in problems), problems)

    def test_a_digest_on_the_client_side_only_is_no_worker_digest(self):
        report = _clean(self.old)
        report["environment"]["engine_host"] = "local"
        self.assertIn("no executing-worker ngspice binary sha256", self._shortfalls(report))

    def test_old_readings_need_not_be_reproduced_to_qualify(self):
        """The gates establish what ran, not what it read: a moved reading is
        the comparison's business, never a shortfall."""
        report = _clean(self.old)
        report["corners"][0]["measurements"][3]["value"] = 1.0e-3
        self.assertEqual(self._shortfalls(report), [])

    def test_read_report_refuses_a_missing_reading(self):
        report = _clean(self.old)
        report["corners"][2]["measurements"][1]["value"] = None
        with self.assertRaisesRegex(ValueError, "no finite op.v_dip"):
            m.read_report(report)


def _blank_digest(report: dict) -> None:
    env = report["environment"]
    env["engine_build"]["binary_sha256"] = None
    env["engine_build"]["reason"] = "not_collected"
    del env["remote"]["worker_environment"]["simulator"]["binary_sha256"]


class TestComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = m.load_predecessor(PREDECESSOR)

    def test_identical_readings_render_zero_deltas_and_full_agreement(self):
        text = "\n".join(m.comparison_lines(self.old, copy.deepcopy(self.old.old), "NEXT"))
        self.assertIn(f"## Comparison with the superseded record (`{PREDECESSOR}`, issue #811)", text)
        self.assertIn(f"| `{PREDECESSOR}` -> `NEXT` | differential input-referred noise at the binding corner (`tt_125c_1.80v`) | mV rms | 0.8643 | 0.8643 | +0.0000 |", text)
        self.assertIn("| 9 | 9 | +0 | 1.0148 mV rms (DR-003) |", text)
        self.assertIn("| 1 | 1 | +0 | 0.5859 mV rms (DR-003) |", text)
        self.assertIn("largest |delta| 0.0000 mV at `tt_27c_1.98v`; 9/9 corners unchanged at 0.0001 mV.", text)
        self.assertIn("`tt_125c_1.80v` there, `tt_125c_1.80v` here -- the same corner.", text)
        self.assertIn("9/9 corners read the same side of both thresholds in both records.", text)
        self.assertNotIn("MOVED", text)
        self.assertIn("ratified baseline <= 1.0148 mV rms and stretch <= 0.5859 mV rms (DR-003)", text)

    def test_a_moved_reading_is_listed_not_graded(self):
        new = copy.deepcopy(self.old.old)
        cid = "ff_27c_1.80v"
        new[cid] = m.with_differential({**new[cid], "se": new[cid]["se"] + 1e-6})   # +0.0010 mV
        text = "\n".join(m.comparison_lines(self.old, new, "NEXT"))
        self.assertIn("| `ff_27c_1.80v` | 0.4666 | 0.4676 | +0.0010 | 0.6599 | 0.6613 | +0.0014 | MOVED | MOVED | PASS | PASS | not met | not met |", text)
        self.assertIn("largest |delta| 0.0014 mV at `ff_27c_1.80v`; 8/9 corners unchanged at 0.0001 mV (moved at `ff_27c_1.80v`).", text)
        self.assertIn("largest |delta| 0.0010 mV at `ff_27c_1.80v`; 8/9", text)
        self.assertIn("9/9 corners read the same side of both thresholds", text)
        self.assertIn(f"largest |delta| (`{cid}`) | mV rms | 0.6599 | 0.6613 | +0.0014 |", text)
        self.assertIn("| `ff_27c_1.80v` | 3.134842e-02 | 3.134842e-02 | 3.747819e-01 | 3.747819e-01 | 3.747819e-01 | 3.747819e-01 | 0.00e+00 |", text)

    def test_a_sub_resolution_change_is_unchanged_and_shows_no_delta(self):
        new = copy.deepcopy(self.old.old)
        new["ff_27c_1.80v"] = m.with_differential({**new["ff_27c_1.80v"], "se": new["ff_27c_1.80v"]["se"] + 1e-9})
        text = "\n".join(m.comparison_lines(self.old, new, "NEXT"))
        self.assertNotIn("MOVED", text)
        self.assertIn("9/9 corners unchanged at 0.0001 mV", text)

    def test_a_verdict_flip_is_counted_and_the_binding_corner_follows_the_noise(self):
        new = copy.deepcopy(self.old.old)
        new["tt_27c_1.62v"] = m.with_differential({**new["tt_27c_1.62v"], "se": 1.0e-3})   # diff 1.4142 mV
        text = "\n".join(m.comparison_lines(self.old, new, "NEXT"))
        self.assertIn("`tt_125c_1.80v` there, `tt_27c_1.62v` here -- a different corner.", text)
        self.assertIn("8/9 corners read the same side of both thresholds in both records (changed at `tt_27c_1.62v`).", text)
        self.assertIn("| 9 | 8 | -1 | 1.0148 mV rms (DR-003) |", text)
        self.assertIn("largest |delta| 0.6238 mV at `tt_27c_1.62v`; 8/9 corners unchanged at 0.0001 mV (moved at `tt_27c_1.62v`).", text)
        self.assertIn("| `tt_27c_1.62v` | 0.5589 | 1.0000 | +0.4411 | 0.7904 | 1.4142 | +0.6238 | MOVED | MOVED | PASS | FAIL | not met | not met |", text)
        self.assertIn("is not the same (largest: tt_125c_1.80v -> tt_27c_1.62v)", text)


class TestReplay(unittest.TestCase):
    """The submit path end to end against a scratch copy of the family
    directory, with `klt sim` and the provenance probe mocked."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="noise-replay-run-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        src = m.EXPERIMENT_DIR
        for rel in (f"records/{PREDECESSOR}.md", f"netlist-snapshots/{PREDECESSOR}.spice",
                    f"corners/{PREDECESSOR}", "testbench/klt/tb_body.spice"):
            dst = self.tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if (src / rel).is_dir():
                shutil.copytree(src / rel, dst)
            else:
                shutil.copyfile(src / rel, dst)
        self.scratch = self.tmp / "scratch"
        self.scratch.mkdir()
        patches = [mock.patch.object(m, "EXPERIMENT_DIR", self.tmp),
                   mock.patch.object(m, "KLT_BODY", self.tmp / "testbench/klt/tb_body.spice"),
                   mock.patch.object(m.toolchain, "preflight", return_value=None),
                   mock.patch.object(m.evidence, "resolve_provenance", provenance_fixture.make_fake_resolve()),
                   mock.patch.object(m.evidence, "new_record_id", return_value="20261228-060000-abc1234")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.old = m.load_predecessor(PREDECESSOR)
        self.submits: list[dict] = []

    def _fake_submit(self, readings=None, **report_kwargs):
        def submit(request_path, outdir, *, backend, capacity_wait_s, label, report_path):
            self.assertEqual(backend, "batch")
            self.assertEqual(json.loads(Path(request_path).read_text()), m.build_request(self.old.cids, backend="batch"))
            self.assertEqual((Path(request_path).parent / "tb_body.spice").read_bytes(), self.old.body)
            self.submits.append({"capacity_wait_s": capacity_wait_s, "label": label})
            report = _report(readings or self.old.old, deck_sha=hashlib.sha256(self.old.body).hexdigest(),
                             scratch=self.scratch, **report_kwargs)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, indent=1) + "\n")
            return report
        return submit

    def _run(self, submit, *, wait=1800.0, supersedes=PREDECESSOR):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(m.klt_sim, "submit", submit), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = m.run_noise_corners_replay(supersedes, capacity_wait_s=wait)
        return rc, out.getvalue() + err.getvalue()

    def _unpublish(self):
        """Remove a run's unpublished evidence so the next run in the same
        test meets the chain-head guard again."""
        for rel in ("records/20261228-060000-abc1234.md", "netlist-snapshots/20261228-060000-abc1234.spice"):
            (self.tmp / rel).unlink(missing_ok=True)
        shutil.rmtree(self.tmp / "corners/20261228-060000-abc1234", ignore_errors=True)

    def test_successor_record_names_the_predecessor_the_job_and_the_worker(self):
        rc, out = self._run(self._fake_submit())
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.submits, [{"capacity_wait_s": 1800.0, "label": "comparator noise replay"}])
        record = self.tmp / "records/20261228-060000-abc1234.md"
        text = record.read_text()
        self.assertIn("- **Record ID**: 20261228-060000-abc1234", text)
        self.assertIn(f"- **Supersedes**: {PREDECESSOR}", text)
        self.assertIn(f"supersedes [`records/{PREDECESSOR}.md`]({PREDECESSOR}.md) for the same claim", text)
        self.assertIn(f"Written by `{m.WRITER}`", text)
        self.assertIn(f"| `{JOB_ID}` | `done` | `0` | `c7i.4xlarge` | 14 | `0.10.0` | `0.10.15.dev183+ge5995b9c21b3` | `match` | `{TARGET_PDK}` | `ngspice-47` |", text)
        self.assertIn(f"executing ngspice binary sha256 (worker): `{DIGEST}`", text)
        self.assertIn(f"- PDK: {TARGET_PDK}", text)
        self.assertIn("- ngspice: ngspice-47", text)
        self.assertIn("- klt (client): 0.10.15.dev183+ge5995b9c21b3", text)
        self.assertIn("- klt (fleet runner): 0.10.0", text)
        self.assertIn("- **Claim**: " + m.record_field(self.old.text, "Claim"), text)
        self.assertIn("- **Noise methodology**: " + m.record_field(self.old.text, "Noise methodology"), text)
        self.assertIn("- **Binding corner**: `tt_125c_1.80v` (worst-case differential input-referred noise = 0.8643 mV rms)", text)
        self.assertIn("- **Overall**: PASS vs. the ratified baseline threshold (1.0148 mV rms); does NOT meet the stretch threshold (0.5859 mV rms)", text)
        self.assertIn("| `tt_125c_1.80v` | 0.6111 | 0.8643 | PASS |", text)
        self.assertIn("9/9 corners unchanged at 0.0001 mV", text)
        self.assertIn(f"`netlist-snapshots/{PREDECESSOR}.spice`, byte-identical here as `netlist-snapshots/20261228-060000-abc1234.spice`", text)
        self.assertNotIn("c6d73a3", text.split("### Differences")[0])
        self.assertIn("**PDK**: sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", text)
        self.assertIn("OVERALL: PASS vs. the ratified baseline (binding corner tt_125c_1.80v)", out)
        snapshot = self.tmp / "netlist-snapshots/20261228-060000-abc1234.spice"
        self.assertEqual(snapshot.read_bytes(), self.old.snapshot.encode())
        self.assertEqual((self.tmp / "netlist-snapshots" / PREDECESSOR).with_suffix(".spice").read_text(), self.old.snapshot)
        self.assertFalse((self.tmp / "records/LATEST").exists())

    def test_evidence_tree_and_archived_units(self):
        rc, out = self._run(self._fake_submit())
        self.assertEqual(rc, 0, out)
        cid_dir = self.tmp / "corners/20261228-060000-abc1234"
        self.assertEqual((cid_dir / "requests/tb_body.spice").read_bytes(), self.old.body)
        req = json.loads((cid_dir / "requests/request.json").read_text())
        self.assertEqual(req, m.build_request(self.old.cids, backend="batch"))
        self.assertTrue((cid_dir / "report.json").is_file())
        logs = sorted(p.name for p in (cid_dir / "logs").iterdir())
        decks = sorted(p.name for p in (cid_dir / "decks").iterdir())
        self.assertEqual(len(logs), 9)
        self.assertEqual([n.removesuffix(".ngspice.log") for n in logs], [n.removesuffix(".corner.cir") for n in decks])
        self.assertEqual((cid_dir / "logs" / logs[0]).read_text(), f"* title\n{LOG_TAIL}")
        text = (self.tmp / "records/20261228-060000-abc1234.md").read_text()
        self.assertEqual(logs[0], "ff_27c_1.80v.ngspice.log")
        self.assertEqual(decks[-1], "tt_27c_1.98v.corner.cir")
        self.assertEqual((cid_dir / "logs" / "tt_125c_1.80v.ngspice.log").read_text(), f"* title\n{LOG_TAIL}")
        self.assertIn(f"- ngspice log, one file per unit (9): `corners/20261228-060000-abc1234/logs/ff_27c_1.80v.ngspice.log`", text)
        self.assertIn(f"- the deck each unit ran (`corner.cir`, 9): `corners/20261228-060000-abc1234/decks/{decks[0]}`", text)
        self.assertIn("- **Corner matrix run**: process=['ff', 'fs', 'sf', 'ss', 'tt'], temperature_c=[-40, 27.0, 125], supply_v=[1.62, 1.8, 1.98] (9 points, one-at-a-time per sim/README.md)", text)
        self.assertIn("- **Note**: the device set is the predecessor's own", text)
        self.assertNotIn("the superseded record measured the 9-device set", text)

    def test_no_unit_artifacts_is_reported_not_invented(self):
        def submit(request_path, outdir, *, backend, capacity_wait_s, label, report_path):
            return _report(self.old.old, deck_sha=hashlib.sha256(self.old.body).hexdigest())  # no scratch: no artifacts
        rc, out = self._run(submit)
        self.assertEqual(rc, 0, out)
        text = (self.tmp / "records/20261228-060000-abc1234.md").read_text()
        self.assertIn("- ngspice log, one file per unit (0): ", text)
        self.assertIn("- the deck each unit ran (`corner.cir`, 0): ", text)

    def test_a_failing_gate_keeps_the_artifacts_and_writes_no_record(self):
        rc, out = self._run(self._fake_submit(pdk_stamp="open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b"))
        self.assertEqual(rc, 1)
        self.assertIn(f"Cannot publish a successor to {PREDECESSOR}: executing-worker PDK is not `{TARGET_PDK}`", out)
        self.assertFalse((self.tmp / "records/20261228-060000-abc1234.md").exists())
        self.assertFalse((self.tmp / "netlist-snapshots/20261228-060000-abc1234.spice").exists())
        self.assertTrue((self.tmp / "corners/20261228-060000-abc1234/report.json").is_file())
        self.assertIn("Run artifacts are kept in", out)

    def test_a_missing_worker_digest_is_refused(self):
        rc, out = self._run(self._fake_submit(digest=None))
        self.assertEqual(rc, 1)
        self.assertIn("no executing-worker ngspice binary sha256 (not_collected)", out)
        self.assertFalse((self.tmp / "records/20261228-060000-abc1234.md").exists())

    def test_a_moved_reading_still_publishes_and_reports_the_verdict(self):
        new = copy.deepcopy(self.old.old)
        new["tt_125c_1.80v"]["se"] = 6.5e-4                      # diff 0.9192 mV: still PASS, moved
        rc, out = self._run(self._fake_submit(new))
        self.assertEqual(rc, 0, out)
        self.assertIn("OVERALL: PASS vs. the ratified baseline (binding corner tt_125c_1.80v)", out)
        self._unpublish()
        new["tt_125c_1.80v"]["se"] = 8.0e-4                      # diff 1.1314 mV: FAIL
        rc, out = self._run(self._fake_submit(new))
        self.assertEqual(rc, 0, out)
        self.assertIn("OVERALL: FAIL vs. the ratified baseline (binding corner tt_125c_1.80v)", out)
        self.assertIn("- **Overall**: FAIL vs. the ratified baseline threshold (1.0148 mV rms)", (self.tmp / "records/20261228-060000-abc1234.md").read_text())

    def test_two_units_of_one_name_are_refused_before_archiving(self):
        def submit(request_path, outdir, *, backend, capacity_wait_s, label, report_path):
            report = _report(self.old.old, deck_sha=hashlib.sha256(self.old.body).hexdigest(), scratch=self.scratch)
            report["corners"].append(copy.deepcopy(report["corners"][0]))
            return report
        rc, out = self._run(submit)
        self.assertEqual(rc, 1)
        self.assertIn("two report corners name unit 'tt_27c_1.80v'", out)
        self.assertFalse((self.tmp / "records/20261228-060000-abc1234.md").exists())

    def test_capacity_wait_and_backend_are_pinned(self):
        for wait in (None, 0.0, 599.0, float("nan")):
            with self.subTest(wait=wait), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.run_noise_corners_replay(PREDECESSOR, capacity_wait_s=wait), 1)
                self.assertIn("Refusing capacity wait", err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(m.run_noise_corners_replay(PREDECESSOR, backend="local", capacity_wait_s=1800.0), 1)
            self.assertIn("requires the batch backend", err.getvalue())
        self.assertEqual(self.submits, [])

    def test_refuses_before_any_submission(self):
        shutil.copyfile(SIM_DIR / "comparator-decision/records/20260906-064530-eedd532.md",
                        self.tmp / "records/20260906-064530-eedd532.md")
        for supersedes, message in (("records/20260906-064530-eedd532.md", "was not written by"),
                                    (PREDECESSOR + "9", "No such file"),
                                    ("20260906", "expected a record ID"),
                                    ("", "expected a record ID")):
            with self.subTest(supersedes=supersedes), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.run_noise_corners_replay(supersedes, capacity_wait_s=1800.0), 1)
                self.assertIn(message, err.getvalue())
        self.assertEqual(self.submits, [])
        (self.tmp / f"records/20261228-000000-abcdef0.md").write_text(
            f"- **Record ID**: 20261228-000000-abcdef0\n- **Supersedes**: {PREDECESSOR}\n")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(m.run_noise_corners_replay(PREDECESSOR, capacity_wait_s=1800.0), 1)
            self.assertIn("20261228-000000-abcdef0.md already does", err.getvalue())
        self.assertEqual(self.submits, [])

    def test_a_snapshot_that_already_exists_is_never_overwritten(self):
        (self.tmp / "netlist-snapshots/20261228-060000-abc1234.spice").write_text("occupied")
        with self.assertRaises(FileExistsError):
            with m.new_record(self.old.snapshot):
                pass
        self.assertEqual((self.tmp / "netlist-snapshots/20261228-060000-abc1234.spice").read_text(), "occupied")

    def test_cli_modes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("comparator_decision_run", SIM_DIR / "comparator-decision/run.py")
        run_py = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_py)
        self.assertIn("noise-corners-replay", run_py.main.__doc__ if run_py.main.__doc__ else "noise-corners-replay")
        with mock.patch.object(run_py, "run_noise_corners_replay", return_value=0) as replay:
            self.assertEqual(run_py.main(["noise-corners-replay", "--supersedes", PREDECESSOR, "--wait-for-capacity", "1800"]), 0)
            replay.assert_called_once_with(PREDECESSOR, backend=None, capacity_wait_s=1800.0)
            replay.reset_mock()
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(run_py.main(["noise-corners-replay"]), 2)
                self.assertIn("--supersedes", err.getvalue())
            replay.assert_not_called()


if __name__ == "__main__":
    unittest.main()
