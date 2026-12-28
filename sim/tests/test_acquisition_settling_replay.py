"""PDK-free unit tests for the `--replay` mode of
sim/sampling-acquisition-settling/run_acquisition_settling.py (issue #811).

Everything here runs without ngspice, without a PDK, without `klt` and
without network: the committed-deck checks, the parametrized body and its
line-for-line reproduction of the committed decks, the `corners.params`
request shape with the predecessor's solver init, the report decoder, the
supersession shortfalls, the old-vs-new comparison at the predecessor's
printed resolution, and the real `--replay --supersedes <id>` writer with the
toolchain preflight and the `klt sim` submit stubbed. The superseded record,
its snapshot and its nine committed decks are this campaign's real committed
September set, copied into a fixture experiment dir; `build_transient()` runs
for real against the historical library path so the faithfulness checks are
exercised on the genuine generator.
"""

from __future__ import annotations

import contextlib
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

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "acquisition_replay_under_test",
    SIM_DIR / "sampling-acquisition-settling" / "acquisition_replay.py",
)
ar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ar)
ras = ar.ras

import provenance_fixture  # noqa: E402
from report import generate  # noqa: E402

OLD_RECORD = "20260908-051436-6ccd72d"
_FAMILY = SIM_DIR / "sampling-acquisition-settling"
OLD_RECORD_PATH = _FAMILY / "records" / f"{OLD_RECORD}.md"
OLD_SNAPSHOT_PATH = _FAMILY / "netlist-snapshots" / f"{OLD_RECORD}.spice"
OLD_DECKS_DIR = _FAMILY / "corners" / OLD_RECORD
TARGET_COMMIT = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
TARGET_PDK = f"sky130A @ {TARGET_COMMIT}"
WORKER_DIGEST = "b" * 64
SUCCESSOR = "20261228-000000-beefcafe"
N_POINTS = 9


def synthetic_pdk(tmp: Path) -> ras.pdk.PdkInfo:
    variant_dir = Path(tmp) / "sky130A"
    return ras.pdk.PdkInfo(
        root=Path(tmp), variant="sky130A", variant_dir=variant_dir,
        ngspice_lib=variant_dir / "libs.tech" / "combined" / "sky130.lib.spice",
        open_pdks_commit_expected=TARGET_COMMIT, found=True,
    )


class _PdkFixture:
    """Redirect `EXPERIMENT_DIR` at a copy of the committed September set and
    point `pdk.resolve()` at a synthetic install."""

    def __init__(self, tmp: str):
        self.root = Path(tmp)
        self.pdk = synthetic_pdk(Path(tmp) / "pdk")

    def __enter__(self):
        (self.root / "records").mkdir(parents=True, exist_ok=True)
        (self.root / "netlist-snapshots").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OLD_RECORD_PATH, self.root / "records" / f"{OLD_RECORD}.md")
        shutil.copyfile(OLD_SNAPSHOT_PATH, self.root / "netlist-snapshots" / f"{OLD_RECORD}.spice")
        shutil.copytree(OLD_DECKS_DIR, self.root / "corners" / OLD_RECORD, dirs_exist_ok=True)
        self._patches = [
            mock.patch.object(ar, "EXPERIMENT_DIR", self.root),
            mock.patch.object(ar.pdk, "resolve", return_value=self.pdk),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self._patches):
            patch.stop()
        return False


def _old_values(cid: str) -> dict[str, float | None]:
    """Readings that reproduce the predecessor's printed row for `cid`:
    the worst node carries its printed residuals, the other node a smaller
    one; every crossing found."""
    row = ar.load_predecessor(OLD_RECORD).table[cid]
    node = row["worst_node"]
    budget = float(row["budget"]) / 1000
    confirm = float(row["confirm"]) / 1000
    readings = {}
    for side, (name, _v_initial, v_final) in ras.SIDES.items():
        own = name == node
        readings[f"budget_{side}"] = v_final + (budget if own else budget / 3)
        readings[f"confirm_{side}"] = v_final + (confirm if own else confirm / 3)
        readings[f"t_settle_{side}_50"] = 0.8e-9
        readings[f"t_settle_{side}_90"] = 8.0e-9
    return readings


def _corner(cid: str, readings: dict[str, float | None], scratch: Path | None, index: int) -> dict:
    process, temp_c, supply_v = ras.corners_mod.parse_corner_id(cid)
    measurements = [
        {"name": name, "value": readings[name], "unit": "s" if name in ar.CROSSING_NAMES else "V",
         "status": "pass" if readings[name] is not None else "fail", "margin": None}
        for name in ar.CARD_ORDER
    ]
    slug = f"{process}_{temp_c:g}C_params_{index:032x}"
    if scratch is not None:
        (scratch / slug).mkdir(parents=True, exist_ok=True)
        (scratch / slug / "ngspice.log").write_text(f"** ngspice-47\n{slug}\n")
        (scratch / slug / "corner.cir").write_text(f"* klt sim -- generated corner deck\n{slug}\n")
    complete = all(m["value"] is not None for m in measurements)
    return {
        "corner_id": f"{process}/novdd/{temp_c:g}C/params:vdd_val={supply_v:g}",
        "process": process, "temperature_c": temp_c,
        "params": {"vdd_val": supply_v}, "supply_v": {},
        "status": "pass" if complete else "inconclusive",
        "engine_exit_code": 0, "runtime_s": 3.1,
        "measurements": measurements,
        "artifacts": {"log": str(scratch / slug / "ngspice.log"),
                      "deck": str(scratch / slug / "corner.cir")} if scratch is not None else {},
        "diagnostics": [],
    }


def _fake_report(body: str, *, scratch: Path | None = None, pdk: str | None = TARGET_PDK,
                 digest: str | None = WORKER_DIGEST, job_id: str = "klt-sim-acquisition",
                 readings_for=None) -> dict:
    """A one-job batch corner report in the shape `run_info()` and the
    decoder read, with each unit's log written under `scratch`."""
    worker_env: dict = {}
    if pdk:
        variant, _at, stamp = pdk.partition(" @ ")
        worker_env["pdk"] = {"variant": variant, "stamp_text": f"open_pdks {stamp}"}
    worker_env["simulator"] = {
        "version_banner": "** ngspice-47 : Circuit level simulation program",
        "binary_sha256": digest,
    }
    worker_env["ngspice_init"] = {"source": "request", "lines": ["set num_threads=1", *ar.harness_init_lines()]}
    remote = {
        "job_id": job_id, "state": "done", "exit_code": "0",
        "instance_type": "m6i.4xlarge", "elapsed_seconds": 20,
        "runner_klt_version": "0.10.0", "client_klt_version": "0.10.14.dev",
        "runner_compatibility": "match", "worker_environment": worker_env,
    }
    readings_for = readings_for or _old_values
    corners = []
    for index, (cid, _p, _t, _v) in enumerate(ar.replay_points()):
        corner = _corner(cid, readings_for(cid), scratch, index)
        if scratch is None:
            corner["artifacts"] = {}
        if corner["status"] != "pass":
            corner["diagnostics"] = [{"severity": "warning", "code": "meas_unreached"}]
        corners.append(corner)
    return {
        "schema_version": 4,
        "status": "pass" if all(c["status"] == "pass" for c in corners) else "inconclusive",
        "corners": corners,
        "provenance": {
            "klt_version": "0.10.14.dev",
            "input": {"content_hash": "sha256:" + ar.evidence.sha256_text(body), "role": "netlist"},
        },
        "environment": {
            "backend": {"resolved": "batch"},
            "engine": "ngspice", "engine_host": "worker",
            "engine_build": {"binary_sha256": digest, "probe": "ok",
                             "version_banner": worker_env["simulator"]["version_banner"]},
            "remote": remote,
        },
    }


class TestPredecessor(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)

    def test_loads_the_committed_record_and_its_table_as_printed(self):
        old = ar.load_predecessor(OLD_RECORD)
        self.assertEqual(old.record_id, OLD_RECORD)
        self.assertEqual(old.binding_cid, "tt_27c_1.62v")
        self.assertEqual(old.best_cid, "tt_27c_1.80v")
        self.assertEqual([cid for cid, _p, _t, _v in old.points], list(old.table))
        self.assertEqual(old.table["tt_27c_1.62v"], {
            "worst_node": "TOP_P", "budget": "-0.3800", "confirm": "-0.0100", "ratio": "0.2x",
        })
        self.assertEqual(old.table["tt_-40c_1.80v"]["worst_node"], "TOP_N")
        self.assertEqual(old.decks["tt_27c_1.80v"], old.snapshot)
        self.assertEqual(ar.parse_record_id(f"[`records/{OLD_RECORD}.md`]({OLD_RECORD}.md)"), OLD_RECORD)
        self.assertEqual(ar.parse_record_id(f"records/{OLD_RECORD}.md -- a qualifier"), OLD_RECORD)
        with self.assertRaises(ValueError):
            ar.parse_record_id("records/not-a-record.md")

    def test_a_tampered_snapshot_or_deck_is_refused(self):
        snapshot = self._fx.root / "netlist-snapshots" / f"{OLD_RECORD}.spice"
        snapshot.write_text(snapshot.read_text() + "* edited\n")
        with self.assertRaisesRegex(ValueError, "recorded SHA-256"):
            ar.load_predecessor(OLD_RECORD)
        shutil.copyfile(OLD_SNAPSHOT_PATH, snapshot)
        deck = self._fx.root / "corners" / OLD_RECORD / "ff_27c_1.80v.spice"
        deck.write_text(deck.read_text().replace("dc 0.9", "dc 0.91", 1))
        with self.assertRaisesRegex(ValueError, "does not reproduce corners"):
            ar.load_predecessor(OLD_RECORD)

    def test_an_edited_printed_table_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        text = record.read_text()
        self.assertIn("| `tt_27c_1.62v` | `TOP_P` | -0.3800 | -0.0100 | 0.2x |", text)
        record.write_text(text.replace("| -0.0010 | +0.0000 | 0.0x |", "| -0.5000 | +0.0000 | 0.3x |"))
        with self.assertRaisesRegex(ValueError, "extremes"):
            ar.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("-0.3800 | -0.0100", "-0.38 | -0.0100"))
        with self.assertRaises(ValueError):
            ar.load_predecessor(OLD_RECORD)

    def test_a_record_by_another_writer_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        record.write_text(record.read_text().replace(ar.PREDECESSOR_WRITER, "sim/other/run.py"))
        with self.assertRaisesRegex(ValueError, "not written by"):
            ar.load_predecessor(OLD_RECORD)


class TestReplayRequest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = ar.load_predecessor(OLD_RECORD)
        self.replay = ar.build_replay(self.old)

    def test_the_generator_reproduces_the_committed_decks(self):
        for cid, process, temp_c, supply_v in self.old.points:
            self.assertEqual(ar.historical_deck(process, temp_c, supply_v), self.old.decks[cid])
        self.assertIn(str(ar.HISTORICAL_LIB), self.old.decks["tt_27c_1.80v"])

    def test_the_body_is_the_committed_circuit_on_the_supply_parameter(self):
        nominal = self.old.decks["tt_27c_1.80v"]
        literal = ar.supply_literal(nominal)
        self.assertEqual(literal, "1.8")
        circuit = ar.deck_circuit_lines(nominal)
        parametrized = ar.parametrized_circuit_lines(circuit, literal)
        self.assertEqual(parametrized[0], "Vdd VDD 0 dc {vdd_val}")
        self.assertEqual(parametrized[4], "Vsample SAMPLE 0 pwl(0n 0 10n 0 10.2n {vdd_val} 110n {vdd_val} "
                         "110.2n 0 160n 0 160.2n {vdd_val} 310n {vdd_val} 310.2n 0 330n 0)")
        self.assertEqual(parametrized[1], "Vvcm VCM 0 dc 0.9")
        self.assertEqual(parametrized[2], "Vinp VINP 0 pwl(0n 0.2 130n 0.2 130.2n 1.6 330n 1.6)")
        for cid, _p, _t, _v in self.old.points:
            lit = ar.supply_literal(self.old.decks[cid])
            self.assertEqual(ar.render(parametrized, lit), ar.deck_circuit_lines(self.old.decks[cid]))
        self.assertEqual(self.replay.body.splitlines()[-len(circuit):], parametrized)
        self.assertIn(f".param vdd_val = 1.8\n", self.replay.body)
        self.assertNotIn(".control", self.replay.body)
        self.assertFalse(any(line.startswith((".temp", ".lib", ".control", ".meas")) for line in self.replay.body.splitlines()))
        self.assertIn(".GLOBAL GND", self.replay.body.splitlines()[-1])

    def test_the_measure_cards_are_transcribed_verbatim(self):
        cards, tran_args = ar.deck_measure_cards(self.old.decks["tt_27c_1.62v"])
        self.assertEqual(tran_args, "0.02n 330.0n")
        self.assertEqual(cards[0], ".meas tran t_settle_p_50 TRIG AT=160.1n TARG V(TOP_P) VAL=0.9 TD=160.1n CROSS=1")
        self.assertEqual(cards[2], ".meas tran budget_p find v(TOP_P) at=243.43333333333334n")
        self.assertEqual(cards[-1], ".meas tran confirm_n find v(TOP_N) at=305.0n")
        request = self.replay.request
        self.assertEqual([m["name"] for m in request["measurements"]], list(ar.CARD_ORDER))
        self.assertEqual([m["spice"] for m in request["measurements"]], cards)
        self.assertEqual(request["analysis"], {"kind": "tran", "args": tran_args})
        for measurement in request["measurements"]:
            self.assertEqual("on_unreached" in measurement, measurement["name"] in ar.CROSSING_NAMES)
            self.assertEqual(measurement["unit"], "s" if measurement["name"] in ar.CROSSING_NAMES else "V")

    def test_the_request_is_the_nine_point_star_on_the_params_axis(self):
        request = self.replay.request
        corners = request["corners"]
        self.assertEqual(corners["process"], ["ff", "fs", "sf", "ss", "tt"])
        self.assertEqual(corners["temperature_c"], [-40, 27.0, 125])
        self.assertEqual(corners["params"], {"vdd_val": [1.62, 1.8, 1.98]})
        wanted = {(p, t, v) for _cid, p, t, v in self.old.points}
        excluded = {(e["process"], e["temperature_c"], e["params"]["vdd_val"]) for e in request["exclude"]}
        product = {(p, t, v) for p in corners["process"] for t in corners["temperature_c"]
                   for v in corners["params"]["vdd_val"]}
        self.assertEqual(len(request["exclude"]), 45 - N_POINTS)
        self.assertEqual(product - excluded, wanted)
        self.assertFalse(excluded & wanted)

    def test_the_predecessors_solver_init_is_carried(self):
        init = self.replay.request["options"]["ngspice_init"]
        self.assertEqual(init, ar.harness_init_lines())
        self.assertEqual([line.split()[1] for line in init],
                         ["ngbehavior=hsa", "skywaterpdk", "ng_nomodcheck", "noinit", "klu"])
        self.assertEqual(self.replay.request["options"]["timeout_s"], ar.TIMEOUT_S)
        self.assertEqual(self.replay.request["options"]["save_vectors"], ["v(top_n)", "v(top_p)"])
        self.assertEqual(self.replay.request["netlist"], ar.BODY_NAME)
        self.assertEqual(self.replay.request["models"], ar.KLT_MODELS)
        self.assertLessEqual(ar.replay_job_bound_s(N_POINTS), ar.FLEET_MAX_JOB_S)


class TestDecodeAndShortfalls(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = ar.load_predecessor(OLD_RECORD)
        self.replay = ar.build_replay(self.old)

    def _shortfalls(self, report):
        try:
            points = ar.decode_points(ar.decode_report(report))
        except ValueError:
            points = []
        return ar.replay_shortfalls(report, self.replay.body, self.replay.request, TARGET_PDK, points)

    def test_a_faithful_report_is_a_qualifying_replay(self):
        report = _fake_report(self.replay.body)
        readings = ar.decode_report(report)
        self.assertEqual(sorted(readings), sorted(cid for cid, _p, _t, _v in self.old.points))
        points = ar.decode_points(readings)
        self.assertTrue(all(p["complete"] for p in points))
        self.assertEqual([p["corner_id"] for p in points], [cid for cid, _p, _t, _v in self.old.points])
        binding = next(p for p in points if p["corner_id"] == "tt_27c_1.62v")
        self.assertEqual(binding["worst_node"], "TOP_P")
        self.assertAlmostEqual(binding["worst_budget_err_mv"], -0.38)
        self.assertAlmostEqual(binding["worst_confirm_err_mv"], -0.01)
        self.assertEqual(self._shortfalls(report), [])

    def test_a_missing_crossing_is_an_incomplete_point_not_a_shortfall(self):
        def readings(cid):
            values = _old_values(cid)
            if cid == "ff_27c_1.80v":
                values["t_settle_p_90"] = None
            return values

        report = _fake_report(self.replay.body, readings_for=readings)
        self.assertEqual(report["status"], "inconclusive")
        self.assertEqual(self._shortfalls(report), [])
        point = next(p for p in ar.decode_points(ar.decode_report(report)) if p["corner_id"] == "ff_27c_1.80v")
        self.assertFalse(point["complete"])
        self.assertIsNone(point["worst_node"])

    def test_a_missing_fixed_time_read_is_a_shortfall(self):
        def readings(cid):
            values = _old_values(cid)
            if cid == "ss_27c_1.80v":
                values["confirm_n"] = None
            return values

        problems = self._shortfalls(_fake_report(self.replay.body, readings_for=readings))
        self.assertEqual(len(problems), 1)
        self.assertIn("ss_27c_1.80v TOP_N produced no confirm read", problems[0])

    def test_unmet_provenance_conditions_are_named(self):
        report = _fake_report(self.replay.body)
        report["status"] = "error"
        report["environment"]["remote"]["state"] = "failed"
        report["environment"]["remote"]["exit_code"] = "4"
        report["environment"]["remote"]["client_klt_version"] = "unknown"
        report["environment"]["remote"]["worker_environment"]["pdk"]["stamp_text"] = "open_pdks c6d73a3"
        report["environment"]["engine_build"]["binary_sha256"] = None
        report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = None
        report["environment"]["remote"]["worker_environment"]["ngspice_init"] = {"source": "none", "lines": None}
        report["provenance"]["input"]["content_hash"] = "sha256:" + "f" * 64
        report["corners"][0]["params"] = {"vdd_val": 1.98}
        problems = self._shortfalls(report)
        joined = "\n".join(problems)
        for expected in ("missing client_klt_version",
                         "reported state failed, exit 4", "executing-worker PDK is not",
                         "no executing-worker ngspice binary sha256", "input hash",
                         "the worker reported no .spiceinit"):
            self.assertIn(expected, joined)
        self.assertIn("duplicate corner", joined)
        self.assertEqual(len(problems), 7, problems)
        report = _fake_report(self.replay.body)
        report["environment"]["remote"]["job_id"] = ""
        self.assertIn("expected one unsharded batch job with a job_id", "\n".join(self._shortfalls(report)))

    def test_a_worker_init_without_a_predecessor_setting_is_a_shortfall(self):
        report = _fake_report(self.replay.body)
        lines = report["environment"]["remote"]["worker_environment"]["ngspice_init"]["lines"]
        report["environment"]["remote"]["worker_environment"]["ngspice_init"]["lines"] = [
            line for line in lines if "ng_nomodcheck" not in line
        ]
        problems = self._shortfalls(report)
        self.assertEqual(problems, ["the worker's .spiceinit does not carry the predecessor's setting lines: "
                                    "set ng_nomodcheck      ; do not check model parameters"])
        self.assertEqual(ar.runner_added_init(_fake_report(self.replay.body), self.replay.request),
                         ["set num_threads=1"])

    def test_a_local_run_is_not_a_qualifying_replay(self):
        report = _fake_report(self.replay.body)
        report["environment"]["backend"] = {"resolved": "local"}
        report["environment"]["engine_host"] = "local"
        self.assertTrue(any("batch backend" in p for p in self._shortfalls(report)))


class TestComparison(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = ar.load_predecessor(OLD_RECORD)

    def _lines(self, readings_for=None):
        replay = ar.build_replay(self.old)
        points = ar.decode_points(ar.decode_report(_fake_report(replay.body, readings_for=readings_for)))
        return ar.comparison_lines(self.old, points, SUCCESSOR), points

    def test_identical_readings_render_zero_deltas_and_full_agreement(self):
        lines, _points = self._lines()
        text = "\n".join(lines)
        self.assertIn(f"## Comparison with the superseded record (`{OLD_RECORD}`, issue #811)", text)
        self.assertIn("| `tt_27c_1.62v` | `TOP_P` | `TOP_P` | -0.3800 | -0.3800 | +0.0000 | -0.0100 | -0.0100 | "
                      "+0.0000 | 0.2x | 0.2x | yes |", text)
        self.assertIn("| `tt_-40c_1.80v` | `TOP_N` | `TOP_N` | -0.0010 | -0.0010 | +0.0000 |", text)
        self.assertIn("| -0.3800 | -0.3800 | +0.0000 | 0.0001 mV", text)
        self.assertIn("9/9 compared corners unchanged at 0.0001 mV.", text)
        self.assertEqual(text.count("9/9 compared corners unchanged at 0.0001 mV."), 2)
        self.assertIn("- **Worst node per corner**: 9/9 compared corners name the same worst node in both records.", text)
        self.assertIn("9/9 corners inside it there, 9/9 compared corners here -- the same side at every compared corner.", text)
        self.assertNotIn("MOVED", text)
        self.assertIn("- **Binding corner**: `tt_27c_1.62v` there, `tt_27c_1.62v` here -- the same corner.", text)
        self.assertIn("- **Best corner**: `tt_27c_1.80v` there, `tt_27c_1.80v` here -- the same corner.", text)
        self.assertIn("informational", text)
        self.assertIn("| count of 9 | 9 | 9 | +0 | 1.7578 mV (DR-003 Item 2, DRAFT; informational) |", text)
        self.assertIn("Fast early settling, this run only", text)
        self.assertIn("| `tt_27c_1.80v` | 0.80000 | 8.00000 | 0.80000 | 8.00000 |", text)

    def test_a_moved_reading_is_named_and_listed(self):
        def readings(cid):
            values = _old_values(cid)
            if cid == "ff_27c_1.80v":
                values["budget_p"] = 1.6 + 0.0021 / 1000
            if cid == "tt_27c_1.62v":
                values["confirm_p"] = 1.6 - 0.02 / 1000
            if cid == "tt_125c_1.80v":
                values["budget_n"] = 0.2 + 0.0030 / 1000
            return values

        lines, points = self._lines(readings)
        text = "\n".join(lines)
        self.assertIn("| `ff_27c_1.80v` | `TOP_P` | `TOP_P` | +0.0000 | +0.0021 | +0.0021 | +0.0000 | +0.0000 | "
                      "+0.0000 | 0.0x | 0.0x | MOVED |", text)
        self.assertIn("| `tt_27c_1.62v` | `TOP_P` | `TOP_P` | -0.3800 | -0.3800 | +0.0000 | -0.0100 | -0.0200 | "
                      "-0.0100 | 0.2x | 0.2x | MOVED |", text)
        self.assertIn("| `tt_125c_1.80v` | `TOP_P` | `TOP_N` | +0.0000 | +0.0030 | +0.0030 | +0.0000 | +0.0000 | "
                      "+0.0000 | 0.0x | 0.0x | MOVED |", text)
        self.assertIn("- **Worst node per corner**: 8/9 compared corners name the same worst node in both "
                      "records (changed at `tt_125c_1.80v`).", text)
        self.assertIn("largest |delta| 0.0030 mV at `tt_125c_1.80v`; 7/9 compared corners unchanged at 0.0001 mV "
                      "(moved at `ff_27c_1.80v`, `tt_125c_1.80v`).", text)
        self.assertIn("largest |delta| 0.0100 mV at `tt_27c_1.62v`; 8/9 compared corners unchanged at 0.0001 mV "
                      "(moved at `tt_27c_1.62v`).", text)
        self.assertTrue(all(p["complete"] for p in points))


def _fake_submit(seen: dict, replay: ar.Replay, after_fresh=None):
    """A stand-in for `klt_sim.submit()`: read the staged body, write each
    corner's log under the scratch outdir, and return the corner report a
    real batch run reports -- then let `after_fresh` tamper with it."""
    def submit(request_path, outdir, **kwargs):
        body = (Path(request_path).parent / ar.BODY_NAME).read_text()
        seen.setdefault("submits", []).append({
            "kwargs": kwargs, "request": json.loads(Path(request_path).read_text()),
            "body_is_replay_body": body == replay.body,
        })
        out = Path(outdir)
        out.mkdir(parents=True)
        report = _fake_report(body, scratch=out)
        if after_fresh is not None:
            after_fresh(report)
        Path(kwargs["report_path"]).write_text(json.dumps(report))
        return report
    return submit


class TestReplayWriter(unittest.TestCase):
    """The real `--replay --supersedes <id>` path with preflight, provenance
    and the `klt sim` submit stubbed, against a copy of the committed
    September set."""

    def _run(self, *, capacity_wait_s=None, backend=None, successor_before=False,
             dry_run=False, workdir=None, after_fresh=None, record_id=provenance_fixture.RECORD_ID):
        seen: dict = {}
        kwargs = {} if capacity_wait_s is None else {"capacity_wait_s": capacity_wait_s}
        if backend is not None:
            kwargs["backend"] = backend
        if dry_run:
            kwargs["dry_run"] = True
            kwargs["workdir"] = workdir or (Path(self._tmp) / "stage")
        with _PdkFixture(self._tmp) as fx, \
                provenance_fixture.fake_provenance(ar, fx.root), \
                mock.patch.object(ar.evidence, "new_record_id", return_value=record_id), \
                mock.patch.object(ar.toolchain, "preflight", return_value=None), \
                mock.patch.object(ar.klt_sim, "submit",
                                  side_effect=_fake_submit(seen, ar.build_replay(ar.load_predecessor(OLD_RECORD)),
                                                           after_fresh)) as submitted, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            if successor_before:
                (fx.root / "records" / f"{SUCCESSOR}.md").write_text(
                    f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
                )
            rc = ar.run_replay(OLD_RECORD, **kwargs)
            rec = fx.root / "records" / f"{record_id}.md"
            evidence = fx.root / "corners" / record_id
            self.state = {
                "record": rec.read_text() if rec.is_file() else "",
                "latest": (fx.root / "records" / "LATEST").read_text()
                if (fx.root / "records" / "LATEST").is_file() else None,
                "snapshot": (fx.root / "netlist-snapshots" / f"{record_id}.spice").read_text()
                if (fx.root / "netlist-snapshots" / f"{record_id}.spice").is_file() else None,
                "reports": sorted(p.name for p in evidence.glob("report.json")) if evidence.is_dir() else [],
                "requests": sorted(p.name for p in (evidence / "requests").iterdir())
                if (evidence / "requests").is_dir() else [],
                "logs": sorted(p.name for p in evidence.glob("logs/*.ngspice.log")) if evidence.is_dir() else [],
                "decks": sorted(p.name for p in evidence.glob("decks/*.corner.cir")) if evidence.is_dir() else [],
                "stderr": err.getvalue(),
                "seen": seen,
                "submissions": submitted.call_count,
                "records": sorted(p.name for p in (fx.root / "records").glob("*.md")),
                "stage": sorted(p.name for p in Path(workdir or (Path(self._tmp) / "stage")).iterdir())
                if Path(workdir or (Path(self._tmp) / "stage")).is_dir() else [],
            }
            return self.state["record"], rc

    def setUp(self):
        self._tmp = tempfile.mkdtemp()

    def test_successor_record_names_the_predecessor_and_the_worker(self):
        record, rc = self._run()
        self.assertEqual(rc, 0, record[-2500:])
        self.assertIn(f"- **Record ID**: {provenance_fixture.RECORD_ID}", record)
        self.assertIn(f"- **Supersedes**: {OLD_RECORD}", record)
        self.assertIn("- **Overall**: PASS (9/9 corner points produced all four crossings and both fixed-time reads)", record)
        self.assertIn("## `klt sim` runs\n", record)
        self.assertIn("| `klt-sim-acquisition` | `done` | `0` | `m6i.4xlarge` | 20 | `0.10.0` | `0.10.14.dev` | `match` |", record)
        self.assertIn(f"- report status: `pass`; backend `batch`; 9 units", record)
        self.assertIn(f"executing ngspice binary sha256 (worker): `{WORKER_DIGEST}`", record)
        self.assertIn(f"PDK: {TARGET_PDK}\n", record)
        self.assertIn("- ngspice: ngspice-47\n", record)
        self.assertIn("- PDK / ngspice above: as run by the executing worker", record)
        self.assertIn("- klt (client): 0.10.14.dev", record)
        self.assertIn("- klt (fleet runner): 0.10.0", record)
        self.assertIn("- tran step: 0.02 ns", record)
        self.assertIn(f"- **Binding corner (largest residual)**: `tt_27c_1.62v`, `TOP_P` 0.3800 mV", record)
        self.assertIn("| `tt_27c_1.62v` | `TOP_P` | -0.3800 | -0.0100 | 0.2x |", record)
        self.assertIn("| `tt_-40c_1.80v` | `TOP_N` | -0.0010 | +0.0000 | 0.0x |", record)
        self.assertIn("**Binding corner (largest residual): `tt_27c_1.62v`**, `TOP_P` still 0.380 mV", record)
        self.assertIn("Best corner: `tt_27c_1.80v`, 0.000 mV", record)
        self.assertIn("**All 9/9 ratified corner points land INSIDE the provisional differential LSB's half-step", record)
        self.assertIn("**Uncontrolled difference.**", record)
        self.assertIn("the worker's report shows its `.spiceinit` (`source: request`) as those 5 lines plus "
                      "the runner's own `set num_threads=1` (a thread pin the predecessor's run never recorded).",
                      record)
        self.assertIn("the predecessor ran the `--corners` mode of "
                      "`sim/sampling-acquisition-settling/run_acquisition_settling.py`, a local ngspice loop",
                      record)
        self.assertIn("largest |delta| 0.0000 mV at `tt_27c_1.80v`; 9/9 compared corners unchanged", record)
        self.assertEqual(record.count("\n## Environment\n"), 1)
        self.assertIn("Written by `sim/sampling-acquisition-settling/run_acquisition_settling.py --replay`", record)
        self.assertIn(f"DUT netlist sha256: `{provenance_fixture.NETLIST_SHA}`", record)
        self.assertIn("## Deck differences from the predecessor's committed decks", record)
        self.assertIn("### Differences from the superseded record that bear on the comparison", record)
        self.assertIn("sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", record)
        self.assertIn("ngspice ngspice-46 there (no binary digest recorded)", record)
        self.assertIn(f"`{TARGET_PDK}` here, on the executing worker.", record)
        self.assertIn("one `klt sim` corner request on the batch fleet (job `klt-sim-acquisition`", record)
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["reports"], ["report.json"])
        self.assertEqual(self.state["requests"], ["request.json", "tb_body.spice"])
        self.assertEqual(len(self.state["logs"]), N_POINTS)
        self.assertEqual(len(self.state["decks"]), N_POINTS)
        self.assertIn("tt_27c_1.62v.ngspice.log", self.state["logs"])
        self.assertEqual(self.state["submissions"], 1)
        seen = self.state["seen"]["submits"][0]
        self.assertTrue(seen["body_is_replay_body"])
        self.assertEqual(seen["kwargs"]["backend"], "batch")
        self.assertEqual(seen["kwargs"]["capacity_wait_s"], ar.klt_sim.DEFAULT_CAPACITY_WAIT_S)
        self.assertEqual(seen["request"]["netlist"], ar.BODY_NAME)

    def test_the_record_stays_readable_by_the_report_gates(self):
        record, rc = self._run()
        self.assertEqual(rc, 0)
        self.assertEqual(generate.extract_field(record, "Record ID"), provenance_fixture.RECORD_ID)
        self.assertTrue(generate.extract_field(record, "Overall").startswith("PASS (9/9"))
        self.assertEqual(generate.extract_field(record, "Supersedes"), OLD_RECORD)
        self.assertEqual(
            generate.extract_field(record, "Corner matrix run"),
            generate.extract_field(OLD_RECORD_PATH.read_text(), "Corner matrix run"),
        )
        self.assertTrue(generate.extract_field(record, "Claim").startswith("the same claim as"))

    def test_an_incomplete_corner_publishes_a_fail_verdict(self):
        def readings_for(cid):
            values = _old_values(cid)
            if cid == "fs_27c_1.80v":
                values["t_settle_n_90"] = None
            return values

        record, rc = self._run(after_fresh=None)
        self.assertEqual(rc, 0)
        replay = ar.build_replay(ar.load_predecessor(OLD_RECORD))
        report = _fake_report(replay.body, readings_for=readings_for)
        points = ar.decode_points(ar.decode_report(report))
        self.assertEqual(ar.replay_shortfalls(report, replay.body, replay.request, TARGET_PDK, points), [])
        lines = ar.record_lines(ar.load_predecessor(OLD_RECORD), points, report, replay,
                                provenance_fixture.make_fake_resolve()(Path(self._tmp), replay.body),
                                [], [])
        text = "\n".join(lines)
        self.assertIn("- **Overall**: FAIL (8/9 corner points", text)
        self.assertIn("| `fs_27c_1.80v` | -- | INCOMPLETE | INCOMPLETE | -- |", text)
        self.assertIn("1/9 corner points produced incomplete measurements (`fs_27c_1.80v`)", text)
        self.assertIn("Not every corner point lands inside", text)

    def test_dry_run_stages_the_request_and_submits_nothing(self):
        record, rc = self._run(dry_run=True)
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(record, "")
        self.assertEqual(self.state["stage"], ["request.json", "tb_body.spice"])
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])

    def test_a_retry_after_publication_submits_nothing(self):
        _record, rc = self._run(successor_before=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"])

    def test_a_successor_published_during_the_job_wins(self):
        def publish_elsewhere(report):
            (Path(self._tmp) / "records" / f"{SUCCESSOR}.md").write_text(
                f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
            )

        _record, rc = self._run(after_fresh=publish_elsewhere)
        self.assertEqual(rc, 1)
        self.assertIn("already does", self.state["stderr"])
        self.assertEqual(self.state["submissions"], 1)
        self.assertEqual(self.state["record"], "")
        self.assertIsNone(self.state["snapshot"])
        self.assertIsNone(self.state["latest"])
        self.assertEqual(sorted(self.state["records"]), [f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"])

    def test_a_shortfall_publishes_nothing(self):
        def lose_digest(report):
            report["environment"]["engine_build"]["binary_sha256"] = None
            report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = None

        _record, rc = self._run(after_fresh=lose_digest)
        self.assertEqual(rc, 1)
        self.assertIn("no executing-worker ngspice binary sha256", self.state["stderr"])
        self.assertEqual(self.state["record"], "")
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])
        self.assertEqual(self.state["reports"], ["report.json"])

    def test_a_wrong_input_hash_is_not_graded(self):
        def wrong_hash(report):
            report["provenance"]["input"]["content_hash"] = "sha256:" + "f" * 64

        _record, rc = self._run(after_fresh=wrong_hash)
        self.assertEqual(rc, 1)
        self.assertIn("input hash", self.state["stderr"])
        self.assertEqual(self.state["record"], "")

    def test_capacity_wait_and_backend_guards(self):
        _record, rc = self._run(capacity_wait_s=599)
        self.assertEqual(rc, 1)
        self.assertIn("Refusing capacity wait 599", self.state["stderr"])
        _record, rc = self._run(capacity_wait_s=1500)
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["seen"]["submits"][0]["kwargs"]["capacity_wait_s"], 1500)
        _record, rc = self._run(backend="local")
        self.assertEqual(rc, 1)
        self.assertIn("requires the batch backend", self.state["stderr"])

    def test_the_cli_requires_supersedes_for_the_replay(self):
        argv = ["run_acquisition_settling.py", "--replay"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as stop:
                ras.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("--replay replays a --corners record: pass --supersedes <record-id>", err.getvalue())
        argv = ["run_acquisition_settling.py", "--replay", "--supersedes", OLD_RECORD, "--corners"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as stop:
                ras.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("--replay is its own campaign", err.getvalue())

    def test_a_colliding_replay_cannot_delete_the_winning_snapshot(self):
        replay = ar.build_replay(ar.load_predecessor(OLD_RECORD))

        def collide(_report):
            snapshot = Path(self._tmp) / "netlist-snapshots" / f"{provenance_fixture.RECORD_ID}.spice"
            self.assertFalse(snapshot.exists())
            self.assertEqual(ar.run_replay(OLD_RECORD), 1)
            self.assertFalse(snapshot.exists())

        _, rc = self._run(after_fresh=collide)
        self.assertEqual(rc, 0, self.state["stderr"])
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertTrue(replay.body.startswith("* sim/sampling-acquisition-settling"))


if __name__ == "__main__":
    unittest.main()
