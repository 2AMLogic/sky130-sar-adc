"""PDK-free unit tests for the `--replay-end-of-sample` mode of
sim/sampling-cdac-handoff/run_handoff.py (issue #811).

Everything here runs without ngspice, without a PDK, without `klt` and
without network: the predecessor's checks (its snapshot at its recorded hash,
split into the two fragments the archived writer concatenated; its printed
table in the archived writer's run order with its own arithmetic; its Result
figures against that table), the ten rebuilt decks and their requests (each
body its own deck's circuit, verbatim), the report decoder, the supersession
shortfalls, the old-vs-new comparison at the predecessor's printed
resolution, and the real `--replay-end-of-sample --supersedes <id>` writer
with the toolchain preflight and the `klt sim` submit stubbed. The
superseded record and its snapshot are this campaign's real committed August
set, copied into a fixture experiment dir.
"""

from __future__ import annotations

import contextlib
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

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "handoff_end_of_sample_replay_under_test",
    SIM_DIR / "sampling-cdac-handoff" / "handoff_end_of_sample_replay.py",
)
er = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(er)
hr = er.hr

import provenance_fixture  # noqa: E402
import run_handoff  # noqa: E402
from report import generate  # noqa: E402

OLD_RECORD = "20260824-231304-144edeb"
_FAMILY = SIM_DIR / "sampling-cdac-handoff"
OLD_RECORD_PATH = _FAMILY / "records" / f"{OLD_RECORD}.md"
OLD_SNAPSHOT_PATH = _FAMILY / "netlist-snapshots" / f"{OLD_RECORD}.spice"
TARGET_COMMIT = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
TARGET_PDK = f"sky130A @ {TARGET_COMMIT}"
WORKER_DIGEST = "b" * 64
SUCCESSOR = "20261228-000000-beefcafe"
N_UNITS = 10
KEYS = [
    "common_mode_prev_code_zero_tt", "common_mode_prev_code_one_tt", "common_mode_prev_code_alt_tt",
    "worst_case_pp_prev_code_zero_tt", "worst_case_pp_prev_code_one_tt", "worst_case_pp_prev_code_alt_tt",
    "worst_case_np_prev_code_zero_tt", "worst_case_np_prev_code_one_tt", "worst_case_np_prev_code_alt_tt",
    "worst_case_pp_prev_code_one_ss",
]
OLD_TABLE = {
    # key: (top_p, top_n, err_p, err_n)
    "common_mode_prev_code_zero_tt": (0.899968, 0.899968, -0.0320, -0.0320),
    "common_mode_prev_code_one_tt": (0.899968, 0.899968, -0.0320, -0.0320),
    "common_mode_prev_code_alt_tt": (0.899968, 0.899968, -0.0320, -0.0320),
    "worst_case_pp_prev_code_zero_tt": (1.599270, 0.199994, -0.7300, -0.0060),
    "worst_case_pp_prev_code_one_tt": (1.599280, 0.199994, -0.7200, -0.0060),
    "worst_case_pp_prev_code_alt_tt": (1.599270, 0.199994, -0.7300, -0.0060),
    "worst_case_np_prev_code_zero_tt": (0.199994, 1.599280, -0.0060, -0.7200),
    "worst_case_np_prev_code_one_tt": (0.199994, 1.599270, -0.0060, -0.7300),
    "worst_case_np_prev_code_alt_tt": (0.199994, 1.599280, -0.0060, -0.7200),
    "worst_case_pp_prev_code_one_ss": (1.594670, 0.199857, -5.3300, -0.1430),
}


def synthetic_pdk(tmp: Path) -> hr.pdk.PdkInfo:
    variant_dir = Path(tmp) / "sky130A"
    return hr.pdk.PdkInfo(
        root=Path(tmp), variant="sky130A", variant_dir=variant_dir,
        ngspice_lib=variant_dir / "libs.tech" / "combined" / "sky130.lib.spice",
        open_pdks_commit_expected=TARGET_COMMIT, found=True,
    )


class _PdkFixture:
    """Redirect `EXPERIMENT_DIR` at a copy of the committed August set and
    point `pdk.resolve()` at a synthetic install."""

    def __init__(self, tmp: str):
        self.root = Path(tmp)
        self.pdk = synthetic_pdk(Path(tmp) / "pdk")

    def __enter__(self):
        (self.root / "records").mkdir(parents=True, exist_ok=True)
        (self.root / "netlist-snapshots").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OLD_RECORD_PATH, self.root / "records" / f"{OLD_RECORD}.md")
        shutil.copyfile(OLD_SNAPSHOT_PATH, self.root / "netlist-snapshots" / f"{OLD_RECORD}.spice")
        # `new_record`, `publish_record` and `require_chain_head` are the
        # sibling module's and read ITS `EXPERIMENT_DIR`, so both are
        # redirected -- or a test's `corners/<id>/` lands in the real tree.
        self._patches = [
            mock.patch.object(er, "EXPERIMENT_DIR", self.root),
            mock.patch.object(hr, "EXPERIMENT_DIR", self.root),
            mock.patch.object(hr.pdk, "resolve", return_value=self.pdk),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self._patches):
            patch.stop()
        return False


def _old_values(unit: er.Unit) -> dict[str, float]:
    """Readings that reproduce the predecessor's printed settled volts."""
    top_p, top_n, _e, _f = OLD_TABLE[unit.key]
    return {"top_p_end": top_p, "top_n_end": top_n}


def _fake_report(req: er.Request, *, scratch: Path | None = None, pdk: str | None = TARGET_PDK,
                 digest: str | None = WORKER_DIGEST, job_id: str | None = None,
                 readings: dict | None = None, process: str | None = None,
                 temperature_c: float | None = None, params: dict | None = None,
                 engine_exit_code: int = 0) -> dict:
    """A one-job batch corner report in the shape `run_info()` and the
    decoder read, for one single-unit request, with its log written under
    `scratch`."""
    unit = req.units[0]
    worker_env: dict = {}
    if pdk:
        variant, _at, stamp = pdk.partition(" @ ")
        worker_env["pdk"] = {
            "variant": variant, "stamp_text": f"open_pdks {stamp}",
            "stamp_scope": "executed", "models_staged": False,
        }
    worker_env["simulator"] = {
        "version_banner": "** ngspice-47 : Circuit level simulation program",
        "binary_sha256": digest,
    }
    worker_env["ngspice_init"] = {"source": "request", "lines": hr.harness_init_lines()}
    remote = {
        "job_id": job_id or f"klt-sim-{req.name}", "state": "done", "exit_code": "0",
        "instance_type": "m6i.4xlarge", "elapsed_seconds": 15,
        "runner_klt_version": "0.10.0", "client_klt_version": "0.10.15.dev",
        "runner_compatibility": "match", "worker_environment": worker_env,
    }
    readings = readings if readings is not None else _old_values(unit)
    measurements = [
        {"name": name, "value": readings[name], "unit": "V", "status": "pass", "margin": None}
        for name in er.CARD_ORDER
    ]
    slug = f"{unit.process}_27C"
    artifacts = {}
    if scratch is not None:
        (scratch / slug).mkdir(parents=True, exist_ok=True)
        (scratch / slug / "ngspice.log").write_text(f"** ngspice-47\nUsing KLU as Direct Linear Solver\n{slug}\n")
        (scratch / slug / "corner.cir").write_text(f"* klt sim -- generated corner deck\n{slug}\n")
        artifacts = {"log": str(scratch / slug / "ngspice.log"), "deck": str(scratch / slug / "corner.cir")}
    corner = {
        "corner_id": f"{unit.process}/novdd/27C", "process": process or unit.process,
        "temperature_c": er.TEMP_C if temperature_c is None else temperature_c,
        "params": {} if params is None else params, "supply_v": {},
        "status": "pass" if all(m["value"] is not None for m in measurements) else "inconclusive",
        "engine_exit_code": engine_exit_code, "runtime_s": 3.1,
        "measurements": measurements, "artifacts": artifacts, "diagnostics": [],
    }
    return {
        "schema_version": 4,
        "status": "pass" if corner["status"] == "pass" else "inconclusive",
        "corners": [corner],
        "provenance": {
            "klt_version": "0.10.15.dev",
            "input": {"content_hash": "sha256:" + hr.evidence.sha256_text(req.body), "role": "netlist"},
        },
        "environment": {
            "backend": {"resolved": "batch"},
            "engine": "ngspice", "engine_host": "worker",
            "engine_build": {"binary_sha256": digest, "probe": "ok",
                             "version_banner": worker_env["simulator"]["version_banner"]},
            "remote": remote,
        },
    }


def _fake_submit(seen: dict, requests: list[er.Request], after_fresh=None, readings_for=None):
    """A stand-in for `klt_sim.submit()`: match the staged body to its
    request, write the corner's log under the scratch outdir, and return the
    corner report a real batch run reports -- then let `after_fresh` tamper
    with it."""
    by_body = {req.body: req for req in requests}

    def submit(request_path, outdir, **kwargs):
        body = (Path(request_path).parent / hr.BODY_NAME).read_text()
        req = by_body[body]
        seen.setdefault("submits", []).append({
            "name": req.name, "kwargs": kwargs,
            "request": json.loads(Path(request_path).read_text()),
        })
        out = Path(outdir)
        out.mkdir(parents=True)
        report = _fake_report(req, scratch=out, readings=readings_for(req.units[0]) if readings_for else None)
        if after_fresh is not None:
            after_fresh(req, report)
        Path(kwargs["report_path"]).parent.mkdir(parents=True, exist_ok=True)
        Path(kwargs["report_path"]).write_text(json.dumps(report))
        return report
    return submit


def _points(requests: list[er.Request], readings_for=None) -> list[dict]:
    points = []
    for req in requests:
        report = _fake_report(req, readings=readings_for(req.units[0]) if readings_for else None)
        points.append(er.decode_point(req, er.decode_report(report, req)))
    return points


class TestPredecessor(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)

    def test_loads_the_committed_record_its_snapshot_and_its_table(self):
        old = er.load_predecessor(OLD_RECORD)
        self.assertEqual(old.record_id, OLD_RECORD)
        self.assertEqual(old.tt_verdict, "PASS")
        self.assertEqual(old.tt_max_mv, "0.7300")
        self.assertEqual(old.other_max_mv, "5.3300")
        self.assertEqual([er.unit_key(r["point"], r["code"], r["corner"]) for r in old.rows], KEYS)
        self.assertEqual(sorted(old.decks), sorted(KEYS))
        self.assertEqual(hr.evidence.sha256_text(old.snapshot),
                         "20e99428e306757bd4dbb464c21213b67af0af33dc6adf13c7ad049c15729298")
        self.assertEqual(old.fe_frag + "\n\n" + old.cdac_frag, old.snapshot)
        self.assertIn("W=1.8988", old.cdac_frag)
        self.assertIn("XSa_p BOOST_P SAMPLE VDD BOOST_P", old.fe_frag)
        self.assertEqual(er.parse_record_id(f"[`records/{OLD_RECORD}.md`]({OLD_RECORD}.md)"), OLD_RECORD)
        self.assertEqual(er.parse_record_id(f"records/{OLD_RECORD}.md -- a qualifier"), OLD_RECORD)
        with self.assertRaises(ValueError):
            er.parse_record_id("records/not-a-record.md")

    def test_replay_units_are_the_archived_writers_run_order(self):
        self.assertEqual(er.replay_units()[-1], ("worst_case_pp", "prev_code_one", "ss"))
        self.assertEqual(len(er.replay_units()), 10)
        self.assertEqual(er.CODE_STATES["prev_code_alt"], [0, 1, 0, 1, 0, 1, 0, 1, 0])
        self.assertEqual(er.replay_job_bound_s(), 420.0)

    def test_a_tampered_snapshot_is_refused(self):
        snapshot = self._fx.root / "netlist-snapshots" / f"{OLD_RECORD}.spice"
        snapshot.write_text(snapshot.read_text() + "* edited\n")
        with self.assertRaisesRegex(ValueError, "DUT netlist sha256"):
            er.load_predecessor(OLD_RECORD)

    def test_an_edited_table_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        text = record.read_text()
        self.assertIn("| worst_case_pp | prev_code_one | ss | 1.6 | 0.2 | 1.594670 | 0.199857 | -5.3300 | -0.1430 |", text)
        record.write_text(text.replace("| -5.3300 | -0.1430 |", "| -5.3301 | -0.1430 |", 1))
        with self.assertRaisesRegex(ValueError, "Err p is not its settled value"):
            er.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("| 1.594670 | 0.199857 | -5.3300 |", "| 1.594680 | 0.199857 | -5.3300 |", 1))
        with self.assertRaisesRegex(ValueError, "Err p is not its settled value"):
            er.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("| common_mode | prev_code_zero | tt | 0.9 | 0.9 |", "| common_mode | prev_code_zero | tt | 0.2 | 0.9 |", 1))
        with self.assertRaisesRegex(ValueError, "differs from the archived test point"):
            er.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("| common_mode | prev_code_zero | tt | 0.9 | 0.9 | 0.899968 | 0.899968 | -0.0320 | -0.0320 |\n", "", 1))
        with self.assertRaisesRegex(ValueError, "ten points in its run order"):
            er.load_predecessor(OLD_RECORD)

    def test_an_edited_result_figure_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        text = record.read_text()
        record.write_text(text.replace("settle to within 0.7300 mV", "settle to within 0.7200 mV", 1))
        with self.assertRaisesRegex(ValueError, "tt figure is not its table's"):
            er.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("flag): 5.3300 mV.**", "flag): 5.3301 mV.**", 1))
        with self.assertRaisesRegex(ValueError, "non-tt figure is not its table's"):
            er.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("**tt/27C: PASS.**", "**tt/27C: FAIL.**", 1))
        with self.assertRaisesRegex(ValueError, "does not follow its own half-LSB rule"):
            er.load_predecessor(OLD_RECORD)

    def test_a_record_by_another_writer_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        record.write_text(record.read_text().replace(f"`{er.PREDECESSOR_WRITER}`", "`sim/other/run.py`"))
        with self.assertRaisesRegex(ValueError, "not written by"):
            er.load_predecessor(OLD_RECORD)

    def test_a_snapshot_without_the_cdac_header_once_is_refused(self):
        with self.assertRaisesRegex(ValueError, "exactly once"):
            er.split_snapshot("* front\n\n* other\n")


class TestReplayRequest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = er.load_predecessor(OLD_RECORD)
        self.requests = er.build_replay(self.old)

    def test_ten_requests_one_per_deck_each_body_its_own_circuit(self):
        self.assertEqual([r.name for r in self.requests], KEYS)
        self.assertEqual(len({r.body for r in self.requests}), N_UNITS)
        for req in self.requests:
            unit = req.units[0]
            self.assertEqual(len(req.units), 1)
            self.assertEqual(unit.deck, self.old.decks[unit.key])
            circuit = hr.deck_circuit_lines(unit.deck)
            self.assertTrue(req.body.endswith("\n".join(circuit) + "\n"))
            header = req.body.split("\n")[:4]
            self.assertIn(f"* The circuit below is the archived writer's `{unit.key}` deck, verbatim, after its", header)
            self.assertTrue(all(line.startswith("* ") for line in header))

    def test_the_rebuilt_decks_are_the_archived_writers_shape(self):
        deck = self.old.decks["worst_case_pp_prev_code_one_ss"]
        self.assertTrue(deck.startswith("* sampling-cdac-handoff verification (issue #95) -- corner=ss temp=27.0C\n"))
        self.assertIn(f".lib {hr.HISTORICAL_LIB} ss\n.temp 27.0\n", deck)
        self.assertIn("Vinp VINP 0 dc 1.6\nVinn VINN 0 dc 0.2\n", deck)
        self.assertIn("Vsample SAMPLE 0 pulse(0 1.8 10n 1n 1n 400n 800n)", deck)
        self.assertIn("Vselp0 SELp0 0 dc 1.8\nVseln0 SELn0 0 dc 0.0\n", deck)
        self.assertIn("\n.control\ntran 1n 500n\nmeas tran top_p_end find v(TOP_P) at=409.0n\n"
                      "meas tran top_n_end find v(TOP_N) at=409.0n\n.endc\n.end\n", deck)
        self.assertEqual(er.deck_measure_cards(deck), [".meas tran top_p_end find v(TOP_P) at=409.0n",
                                                        ".meas tran top_n_end find v(TOP_N) at=409.0n"])
        alt = self.old.decks["worst_case_pp_prev_code_alt_tt"]
        self.assertIn("Vselp1 SELp1 0 dc 1.8\nVseln1 SELn1 0 dc 0.0\nVselp2 SELp2 0 dc 0.0", alt)
        self.assertIn("Vinp VINP 0 dc 0.9", self.old.decks["common_mode_prev_code_zero_tt"])
        # the nine tt decks differ from one another only on the input and SEL lines
        base = hr.deck_circuit_lines(self.old.decks[KEYS[0]])
        for key in KEYS[1:9]:
            circuit = hr.deck_circuit_lines(self.old.decks[key])
            self.assertEqual(len(circuit), len(base))
            for a, b in zip(circuit, base):
                if a != b:
                    self.assertTrue(a.startswith(("Vinp ", "Vinn ", "Vselp", "Vseln")), a)
                    self.assertTrue(b.startswith(("Vinp ", "Vinn ", "Vselp", "Vseln")), b)

    def test_the_request_shape_names_batch_and_carries_the_solver_init(self):
        for req in self.requests:
            unit = req.units[0]
            request = req.request
            self.assertEqual(request["netlist"], hr.BODY_NAME)
            self.assertEqual(request["engine"], "ngspice")
            self.assertEqual(request["models"], {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"})
            self.assertEqual(request["corners"], {"process": [unit.process], "temperature_c": [27.0]})
            self.assertEqual(request["analysis"], {"kind": "tran", "args": "1n 500n"})
            self.assertEqual([m["name"] for m in request["measurements"]], list(er.CARD_ORDER))
            self.assertEqual([m["spice"] for m in request["measurements"]], er.deck_measure_cards(unit.deck))
            self.assertEqual(request["options"]["ngspice_init"], hr.harness_init_lines())
            self.assertEqual(request["options"]["save_vectors"], ["v(top_n)", "v(top_p)"])
            self.assertEqual(request["options"]["timeout_s"], 300.0)
            self.assertTrue(request["options"]["keep_artifacts"])
            self.assertEqual(request["backend"], "batch")
            self.assertNotIn("exclude", request)
            self.assertNotIn("params", request["corners"])
        self.assertEqual(er.target_pdk_line(self.requests[0].request), TARGET_PDK)


class TestDecodeAndShortfalls(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = er.load_predecessor(OLD_RECORD)
        self.requests = er.build_replay(self.old)
        self.req = self.requests[9]

    def _shortfalls(self, **kwargs):
        report = _fake_report(self.req, **kwargs)
        point = er.decode_point(self.req, er.decode_report(report, self.req) if kwargs.get("engine_exit_code", 0) == 0
                                and kwargs.get("params") in (None, {}) and kwargs.get("process") is None else {"top_p_end": None, "top_n_end": None})
        return er.replay_shortfalls(report, self.req, TARGET_PDK, point)

    def test_a_faithful_report_is_a_qualifying_replay(self):
        self.assertEqual(self._shortfalls(), [])
        for req in self.requests:
            self.assertEqual(er.replay_shortfalls(_fake_report(req), req, TARGET_PDK,
                                                  er.decode_point(req, er.decode_report(_fake_report(req), req))), [])

    def test_points_carry_the_archived_writers_row_shape(self):
        for point in _points(self.requests):
            top_p, top_n, err_p, err_n = OLD_TABLE[point["key"]]
            self.assertEqual(point["top_p"], top_p)
            self.assertEqual(point["top_n"], top_n)
            self.assertAlmostEqual(point["err_p_mv"], err_p, places=6)
            self.assertAlmostEqual(point["err_n_mv"], err_n, places=6)
            self.assertTrue(point["complete"])
            self.assertEqual((point["vinp"], point["vinn"]), er.TEST_POINTS[point["point"]])

    def test_the_decoder_refuses_a_unit_that_is_not_the_decks(self):
        report = _fake_report(self.req)
        self.assertEqual(er.decode_report(report, self.req), {"top_p_end": 1.59467, "top_n_end": 0.199857})
        with self.assertRaisesRegex(ValueError, "not the deck's"):
            er.decode_report(_fake_report(self.req, process="tt"), self.req)
        with self.assertRaisesRegex(ValueError, "not the deck's"):
            er.decode_report(_fake_report(self.req, temperature_c=125.0), self.req)
        with self.assertRaisesRegex(ValueError, "no parameter"):
            er.decode_report(_fake_report(self.req, params={"vdd_val": 1.8}), self.req)
        with self.assertRaisesRegex(ValueError, "engine exit"):
            er.decode_report(_fake_report(self.req, engine_exit_code=1), self.req)
        two = _fake_report(self.req)
        two["corners"] = two["corners"] * 2
        with self.assertRaisesRegex(ValueError, "expected one corner unit, found 2"):
            er.decode_report(two, self.req)
        bad = _fake_report(self.req)
        bad["corners"][0]["measurements"][0]["name"] = "budget_p"
        with self.assertRaisesRegex(ValueError, "unrequested measurement"):
            er.decode_report(bad, self.req)
        bad = _fake_report(self.req)
        bad["corners"][0]["measurements"].append(dict(bad["corners"][0]["measurements"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate measurement"):
            er.decode_report(bad, self.req)
        bad = _fake_report(self.req)
        bad["corners"][0]["measurements"].pop()
        with self.assertRaisesRegex(ValueError, "missing measurements"):
            er.decode_report(bad, self.req)

    def test_a_missing_read_is_a_shortfall(self):
        problems = self._shortfalls(readings={"top_p_end": None, "top_n_end": 0.199857})
        self.assertTrue(any("err_p_mv produced no read" in p for p in problems))
        self.assertTrue(any("corner status 'inconclusive'" in p for p in problems))
        point = er.decode_point(self.req, {"top_p_end": None, "top_n_end": 0.2})
        self.assertFalse(point["complete"])
        self.assertIsNone(point["err_p_mv"])

    def test_unmet_provenance_conditions_are_named(self):
        problems = self._shortfalls(pdk="sky130A @ " + "c" * 40)
        self.assertTrue(any("executing-worker PDK is not" in p for p in problems))
        for field in ("stamp_scope", "models_staged"):
            with self.subTest(missing=field):
                report = _fake_report(self.req)
                report["environment"]["remote"]["worker_environment"]["pdk"].pop(field)
                point = er.decode_point(self.req, er.decode_report(report, self.req))
                problems = er.replay_shortfalls(report, self.req, TARGET_PDK, point)
                self.assertEqual(len(problems), 1)
                self.assertIn("does not establish the executed PDK pin", problems[0])
        problems = self._shortfalls(digest=None)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("worst_case_pp_prev_code_one_ss: no executing-worker ngspice binary sha256"))
        report = _fake_report(self.req)
        report["environment"]["engine_build"]["version_banner"] = "** ngspice-46 : x"
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(problems, ["worst_case_pp_prev_code_one_ss: no executing-worker ngspice binary sha256 (engine_build identifies ngspice-46, worker reports ngspice-47)"])
        report = _fake_report(self.req)
        report["environment"]["engine_build"]["binary_sha256"] = "d" * 64
        point = er.decode_point(self.req, er.decode_report(report, self.req))
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, point)
        self.assertEqual(len(problems), 1)
        self.assertIn("engine_build digest differs from the worker capture", problems[0])

    def test_a_worker_init_without_a_predecessor_setting_is_a_shortfall(self):
        report = _fake_report(self.req)
        report["environment"]["remote"]["worker_environment"]["ngspice_init"]["lines"] = ["option klu"]
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(len(problems), 1)
        self.assertIn("does not carry the predecessor's setting lines: set ngbehavior=hsa", problems[0])
        self.assertEqual(er.klt_sim.runner_added_init(report, self.req.request), ["option klu"])
        self.assertIn("plus the runner's own `option klu`", er.klt_sim.solver_init_sentence(report, self.req.request))

    def test_a_local_run_is_not_a_qualifying_replay(self):
        report = _fake_report(self.req)
        report["environment"]["backend"] = {"resolved": "local"}
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(len(problems), 1)
        self.assertIn("expected the batch backend, got 'local'", problems[0])
        report = _fake_report(self.req)
        report["environment"]["remote"]["state"] = "failed"
        report["environment"]["remote"]["exit_code"] = 4
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(len(problems), 1)
        self.assertIn("reported state failed, exit 4", problems[0])
        report = _fake_report(self.req)
        report["environment"]["remote"]["job_id"] = None
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(len(problems), 1)
        self.assertIn("expected one unsharded batch job with a job_id", problems[0])

    def test_a_wrong_input_hash_is_not_graded(self):
        report = _fake_report(self.req)
        report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
        problems = er.replay_shortfalls(report, self.req, TARGET_PDK, er.decode_point(self.req, er.decode_report(report, self.req)))
        self.assertEqual(len(problems), 1)
        self.assertIn("input hash", problems[0])

    def test_mixed_jobs_are_named(self):
        infos = [er.replay_info(_fake_report(self.req)), er.replay_info(_fake_report(self.requests[0], digest="e" * 64))]
        self.assertEqual(er.fleet_shortfalls(infos), ["the jobs report a mixed ngspice binary sha256: " + "b" * 64 + ", " + "e" * 64])
        self.assertEqual(er.fleet_shortfalls(infos[:1] * 2), [])


class TestComparison(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = er.load_predecessor(OLD_RECORD)
        self.requests = er.build_replay(self.old)

    def _lines(self, readings_for=None):
        return "\n".join(er.comparison_lines(self.old, _points(self.requests, readings_for), SUCCESSOR))

    def test_identical_readings_render_zero_deltas_and_full_agreement(self):
        text = self._lines()
        self.assertIn(f"`{OLD_RECORD}` -> `{SUCCESSOR}` | largest tt single-ended error (the predecessor's tt figure) | mV | 0.7300 | 0.7300 | +0.0000 |", text)
        self.assertIn("ss directional point: largest single-ended error (`worst_case_pp_prev_code_one_ss`) | mV | 5.3300 | 5.3300 | +0.0000 |", text)
        spread = next(line for line in text.splitlines() if "| code-state spread:" in line)
        cells = [cell.strip() for cell in spread.strip("|").split("|")]
        self.assertEqual(len(cells), 7)
        self.assertEqual(cells[2:6], ["mV", "0.0100", "0.0100", "+0.0000"])
        self.assertIn("| PASS/FAIL | PASS | PASS | 0 |", text)
        self.assertIn("| count of 10 | 10 | 10 | +0 |", text)
        self.assertIn("| `worst_case_pp_prev_code_one_ss` | 1.594670 | 1.594670 | 0.199857 | 0.199857 | -5.3300 | -5.3300 | +0.0000 | -0.1430 | -0.1430 | +0.0000 | yes |", text)
        self.assertEqual(text.count("| yes |"), N_UNITS)
        self.assertNotIn("MOVED", text)
        self.assertIn("- **tt verdict**: PASS there, PASS here -- the same verdict.", text)
        self.assertIn("- **Largest tt error**: 0.7300 mV there, 0.7300 mV here at `worst_case_pp_prev_code_zero_tt`, `TOP_P`, "
                      "`worst_case_pp_prev_code_alt_tt`, `TOP_P`, `worst_case_np_prev_code_one_tt`, `TOP_N` "
                      "-- the binding tt reading.", text)
        self.assertIn("- **ss directional point**: 5.3300 mV there, 5.3300 mV here.", text)
        self.assertIn("- **Per-side errors**: largest |delta| 0.0000 mV at `common_mode_prev_code_zero_tt`; 10/10 compared decks unchanged at 0.0001 mV.", text)
        self.assertIn("- **Settled volts**: 10/10 compared decks print the same settled `TOP_P`/`TOP_N` at 6 decimal places.", text)
        self.assertIn("`common_mode` 0.0000 mV there, 0.0000 mV here; `worst_case_pp` 0.0100 mV there, 0.0100 mV here; "
                      "`worst_case_np` 0.0100 mV there, 0.0100 mV here.", text)

    def test_a_moved_reading_is_named_and_listed(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "worst_case_pp_prev_code_one_ss":
                values["top_p_end"] = 1.5947
            if unit.key == "common_mode_prev_code_zero_tt":
                values["top_n_end"] = 0.8998
            return values
        text = self._lines(readings)
        self.assertIn("| -5.3300 | -5.3000 | +0.0300 | -0.1430 | -0.1430 | +0.0000 | MOVED |", text)
        self.assertIn("| -0.0320 | -0.0320 | +0.0000 | -0.0320 | -0.2000 | -0.1680 | MOVED |", text)
        self.assertIn("8/10 compared decks unchanged at 0.0001 mV (moved at `common_mode_prev_code_zero_tt`, `worst_case_pp_prev_code_one_ss`).", text)
        self.assertIn("- **ss directional point**: 5.3300 mV there, 5.3000 mV here.", text)
        self.assertIn("- **Largest tt error**: 0.7300 mV there, 0.7300 mV here at `worst_case_pp_prev_code_zero_tt`, `TOP_P`, "
                      "`worst_case_pp_prev_code_alt_tt`, `TOP_P`, `worst_case_np_prev_code_one_tt`, `TOP_N` -- "
                      "the binding tt reading.", text)
        self.assertIn("- **Per-side errors**: largest |delta| 0.1680 mV at `common_mode_prev_code_zero_tt`; ", text)
        self.assertEqual(er.code_state_spread_mv(_points(self.requests, readings), "common_mode"), 0.1680)

    def test_a_flipped_tt_verdict_is_a_different_verdict(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "worst_case_pp_prev_code_zero_tt":
                values["top_p_end"] = 1.5
            return values
        text = self._lines(readings)
        record = "\n".join(er.record_lines(self.old, _points(self.requests, readings), self.requests,
                                          {r.name: _fake_report(r) for r in self.requests},
                                          [er.replay_info(_fake_report(r)) for r in self.requests],
                                          self._prov(), {r.name: {"log": [r.name], "deck": [r.name]} for r in self.requests}))
        self.assertIn("**tt/27C: FAIL.**", record)
        self.assertIn("- **Overall**: tt/27C FAIL (10/10 decks produced both reads: 9/9 tt decks, 1/1 non-tt)", record)
        self.assertIn("| PASS/FAIL | PASS | FAIL | 1 |", text)
        self.assertIn("- **tt verdict**: PASS there, FAIL here -- a different verdict.", text)

    @staticmethod
    def _prov():
        from types import SimpleNamespace
        return SimpleNamespace(record_id=SUCCESSOR, record_path=Path("/tmp/x/records/x.md"), pdk_line="sky130A @ x", ng_version="ngspice-47")


class TestReplayWriter(unittest.TestCase):
    """The real `--replay-end-of-sample --supersedes <id>` path with
    preflight, provenance and the `klt sim` submit stubbed, against a copy of
    the committed August set."""

    def _run(self, *, capacity_wait_s=None, backend=None, successor_before=False,
             dry_run=False, workdir=None, after_fresh=None, readings_for=None,
             record_id=provenance_fixture.RECORD_ID):
        seen: dict = {}
        kwargs = {} if capacity_wait_s is None else {"capacity_wait_s": capacity_wait_s}
        if backend is not None:
            kwargs["backend"] = backend
        if dry_run:
            kwargs["dry_run"] = True
            kwargs["workdir"] = workdir or (Path(self._tmp) / "stage")
        old = er.load_predecessor(OLD_RECORD)
        requests = er.build_replay(old)
        with _PdkFixture(self._tmp) as fx, \
                provenance_fixture.fake_provenance(er, fx.root), \
                mock.patch.object(er.evidence, "new_record_id", return_value=record_id), \
                mock.patch.object(er.toolchain, "preflight", return_value=None), \
                mock.patch.object(er.klt_sim, "submit",
                                  side_effect=_fake_submit(seen, requests, after_fresh, readings_for)) as submitted, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            if successor_before:
                (fx.root / "records" / f"{SUCCESSOR}.md").write_text(
                    f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
                )
            rc = er.run_replay(OLD_RECORD, **kwargs)
            rec = fx.root / "records" / f"{record_id}.md"
            evidence_dir = fx.root / "corners" / record_id
            stage_dir = Path(workdir or (Path(self._tmp) / "stage"))
            self.state = {
                "record": rec.read_text() if rec.is_file() else "",
                "latest": (fx.root / "records" / "LATEST").read_text()
                if (fx.root / "records" / "LATEST").is_file() else None,
                "snapshot": (fx.root / "netlist-snapshots" / f"{record_id}.spice").read_text()
                if (fx.root / "netlist-snapshots" / f"{record_id}.spice").is_file() else None,
                "reports": sorted(p.name for p in (evidence_dir / "reports").glob("*.json"))
                if (evidence_dir / "reports").is_dir() else [],
                "requests": sorted(p.name for p in (evidence_dir / "requests").iterdir())
                if (evidence_dir / "requests").is_dir() else [],
                "logs": sorted(p.name for p in evidence_dir.glob("logs/*.ngspice.log")) if evidence_dir.is_dir() else [],
                "decks": sorted(p.name for p in evidence_dir.glob("decks/*.corner.cir")) if evidence_dir.is_dir() else [],
                "stderr": err.getvalue(),
                "seen": seen,
                "submissions": submitted.call_count,
                "records": sorted(p.name for p in (fx.root / "records").glob("*.md")),
                "stage": sorted(p.name for p in stage_dir.iterdir()) if stage_dir.is_dir() else [],
            }
            return self.state["record"], rc

    def setUp(self):
        self._tmp = tempfile.mkdtemp()

    def test_successor_record_names_the_predecessor_and_the_worker(self):
        record, rc = self._run()
        self.assertEqual(rc, 0, record[-2500:])
        self.assertIn(f"- **Record ID**: {provenance_fixture.RECORD_ID}", record)
        self.assertIn(f"- **Supersedes**: {OLD_RECORD}", record)
        self.assertIn("- **Claim**: the same claim as [`records/20260824-231304-144edeb.md`](20260824-231304-144edeb.md) -- "
                      "Resolves issue #95 (sampling-frontend/CDAC-array bottom-plate reference mismatch) via path (a):", record)
        self.assertIn("- **Overall**: tt/27C PASS (10/10 decks produced both reads: 9/9 tt decks, 1/1 non-tt)", record)
        self.assertIn("- **Binding tt reading (largest single-ended error)**: `worst_case_pp_prev_code_zero_tt`, `TOP_P`, "
                      "`worst_case_pp_prev_code_alt_tt`, `TOP_P`, `worst_case_np_prev_code_one_tt`, `TOP_N` "
                      "0.7300 mV -- recorded regardless of outcome.", record)
        self.assertIn("## `klt sim` runs\n", record)
        self.assertEqual(record.count("| `done` | `0` | `m6i.4xlarge` | 15 | 1 | `0.10.0` | `0.10.15.dev` | `match` |"), N_UNITS)
        self.assertIn("| `common_mode_prev_code_zero_tt` | `klt-sim-common_mode_prev_code_zero_tt` | `done` | `0` |", record)
        self.assertIn("| `worst_case_pp_prev_code_one_ss` | `klt-sim-worst_case_pp_prev_code_one_ss` | `done` | `0` |", record)
        self.assertIn("- report statuses: `common_mode_prev_code_zero_tt` `pass`", record)
        self.assertIn("backend `batch`; 10 units in all", record)
        self.assertIn(f"executing ngspice binary sha256 (worker): `{WORKER_DIGEST}`", record)
        self.assertIn(f"PDK: {TARGET_PDK}\n", record)
        self.assertIn("- ngspice: ngspice-47\n", record)
        self.assertIn("- PDK / ngspice above: as run by the executing worker", record)
        self.assertIn("- klt (client): 0.10.15.dev", record)
        self.assertIn("- klt (fleet runner): 0.10.0", record)
        self.assertIn("- tran step: 1 ns", record)
        self.assertIn(f"- Archived writer: `sim/sampling-cdac-handoff/run_handoff.py` at `{er.ARCHIVED_GENERATOR_COMMIT}`", record)
        self.assertIn("| common_mode | prev_code_zero | tt | 0.9 | 0.9 | 0.899968 | 0.899968 | -0.0320 | -0.0320 |", record)
        self.assertIn("| worst_case_pp | prev_code_one | ss | 1.6 | 0.2 | 1.594670 | 0.199857 | -5.3300 | -0.1430 |", record)
        self.assertIn("'previous code' state, is 0.7300 mV, under the draft half-LSB (1.7578 mV", record)
        self.assertIn("`common_mode` 0.0000 mV, `worst_case_pp` 0.0100 mV, `worst_case_np` 0.0100 mV.", record)
        self.assertIn("With BPREF wired as in the archived DUT, the largest observed change across previous codes "
                      "was 0.0100 mV, below the draft half-LSB.", record)
        self.assertIn("**Non-tt corner(s) (directional check only, NOT a pass/fail gate): 5.3300 mV.** This EXCEEDS", record)
        self.assertIn("**Uncontrolled difference.**", record)
        self.assertIn("the worker's report shows its `.spiceinit` (`source: request`) as those 5 lines.", record)
        self.assertIn("a local ngspice loop over ten per-point decks, one `ngspice -b` each", record)
        self.assertIn("ten single-unit `klt sim` requests on the batch fleet, each naming `--backend batch` explicitly, on `m6i.4xlarge`", record)
        self.assertIn("- **Measurement completeness**: 10/10 decks produced both reads here; 10/10 there.", record)
        self.assertIn("| count of 10 | 10 | 10 | +0 |", record)
        self.assertIn("## Deck differences from the predecessor's decks", record)
        self.assertIn("- **No literal rewritten.**", record)
        self.assertIn("### Differences from the superseded record that bear on the comparison", record)
        self.assertIn("sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", record)
        self.assertIn("ngspice-46 there (no binary digest recorded)", record)
        self.assertIn(f"`{TARGET_PDK}` here, on the executing worker.", record)
        self.assertIn(f"`{er.ARCHIVED_GENERATOR_COMMIT}` and transcribed verbatim into `handoff_end_of_sample_replay.py`", record)
        self.assertEqual(record.count("\n## Environment\n"), 1)
        self.assertIn("Written by `sim/sampling-cdac-handoff/run_handoff.py --replay-end-of-sample`", record)
        self.assertIn("DUT netlist sha256: `20e99428e306757bd4dbb464c21213b67af0af33dc6adf13c7ad049c15729298`", record)
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["reports"], [f"{k}.json" for k in sorted(KEYS)])
        self.assertEqual(self.state["requests"], sorted(KEYS))
        self.assertEqual(self.state["logs"], [f"{k}.ngspice.log" for k in sorted(KEYS)])
        self.assertEqual(self.state["decks"], [f"{k}.corner.cir" for k in sorted(KEYS)])
        self.assertEqual(self.state["submissions"], N_UNITS)
        for seen in self.state["seen"]["submits"]:
            self.assertEqual(seen["kwargs"]["backend"], "batch")
            self.assertEqual(seen["kwargs"]["capacity_wait_s"], er.klt_sim.DEFAULT_CAPACITY_WAIT_S)
            self.assertEqual(seen["request"]["backend"], "batch")
            self.assertEqual(seen["request"]["corners"], {"process": [seen["name"].rsplit("_", 1)[1]], "temperature_c": [27.0]})

    def test_the_record_stays_readable_by_the_report_gates(self):
        record, rc = self._run()
        self.assertEqual(rc, 0)
        self.assertEqual(generate.extract_field(record, "Record ID"), provenance_fixture.RECORD_ID)
        self.assertTrue(generate.extract_field(record, "Overall").startswith("tt/27C PASS (10/10"))
        self.assertEqual(generate.extract_field(record, "Supersedes"), OLD_RECORD)
        self.assertTrue(generate.extract_field(record, "Claim").endswith(
            "-- " + generate.extract_field(OLD_RECORD_PATH.read_text(), "Claim")))
        self.assertEqual(generate.extract_field(record, "DUT netlist sha256"),
                         generate.extract_field(OLD_RECORD_PATH.read_text(), "DUT netlist sha256"))

    def test_a_missing_read_publishes_nothing(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "common_mode_prev_code_alt_tt":
                values["top_n_end"] = None
            return values
        record, rc = self._run(readings_for=readings)
        self.assertEqual((record, rc), ("", 1))
        self.assertIn("common_mode_prev_code_alt_tt: err_n_mv produced no read", self.state["stderr"])

    def test_dry_run_stages_the_requests_and_submits_nothing(self):
        record, rc = self._run(dry_run=True)
        self.assertEqual((record, rc), ("", 0))
        self.assertEqual(self.state["stage"], sorted(KEYS))
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])
        staged = json.loads((Path(self._tmp) / "stage" / KEYS[9] / "request.json").read_text())
        self.assertEqual(staged["corners"], {"process": ["ss"], "temperature_c": [27.0]})
        self.assertIn("Vinp VINP 0 dc 1.6", (Path(self._tmp) / "stage" / KEYS[9] / "tb_body.spice").read_text())

    def test_a_successor_published_during_the_job_wins(self):
        record, rc = self._run(successor_before=True)
        self.assertEqual((record, rc), ("", 1))
        self.assertIn("Refusing to supersede", self.state["stderr"])
        self.assertEqual(self.state["submissions"], 0)

    def test_a_digest_that_differs_between_jobs_publishes_nothing(self):
        def after_fresh(req, report):
            if req.name == KEYS[0]:
                report["environment"]["engine_build"]["binary_sha256"] = "e" * 64
                report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = "e" * 64
        record, rc = self._run(after_fresh=after_fresh)
        self.assertEqual((record, rc), ("", 1))
        self.assertIn("the jobs report a mixed ngspice binary sha256", self.state["stderr"])

    def test_a_wrong_input_hash_is_not_graded(self):
        def after_fresh(req, report):
            if req.name == KEYS[3]:
                report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
        record, rc = self._run(after_fresh=after_fresh)
        self.assertEqual((record, rc), ("", 1))
        self.assertIn(f"{KEYS[3]}: the report's input hash", self.state["stderr"])

    def test_unverified_pdk_or_unrequested_corner_leaves_the_predecessor_replayable(self):
        def staged_models(report):
            worker = report["environment"]["remote"]["worker_environment"]
            worker["pdk"].update(models_staged=True, stamp_scope="image")
            worker["pdk_stamp_comparison"] = {"status": "mismatch", "basis": "staged_model_inputs"}

        def supply_override(report):
            corner = report["corners"][0]
            corner.update(corner_id="tt/1.620V/27C", supply_v={"Vdd": 1.62})
            wrapper = Path(corner["artifacts"]["deck"])
            with wrapper.open("a") as deck:
                deck.write("alter Vdd=1.62\n")

        cases = (
            ("staged models", staged_models, "does not establish the executed PDK pin"),
            ("override in both fields", supply_override, "supply override"),
            ("override in ID only", lambda r: r["corners"][0].update(corner_id="tt/1.620V/27C"), "corner ID"),
            ("override in axes only", lambda r: r["corners"][0].update(supply_v={"Vdd": 1.8}), "supply override"),
        )
        for name, tamper, diagnostic in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                self._tmp = tmp
                pointer = Path(tmp) / "records" / "LATEST"
                pointer.parent.mkdir()
                pointer.write_text(f"{OLD_RECORD}.md\n")

                def after_fresh(req, report):
                    if req.name == KEYS[0]:
                        tamper(report)

                record, rc = self._run(after_fresh=after_fresh)
                self.assertEqual((record, rc), ("", 1))
                self.assertIn(KEYS[0], self.state["stderr"])
                self.assertIn(diagnostic, self.state["stderr"])
                self.assertEqual(self.state["latest"], f"{OLD_RECORD}.md\n")
                self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])
                self.assertIsNone(self.state["snapshot"])

                _, rc = self._run(record_id=SUCCESSOR)
                self.assertEqual(rc, 0, self.state["stderr"])
                self.assertEqual(self.state["latest"], f"{SUCCESSOR}.md\n")

    def test_capacity_wait_and_backend_guards(self):
        record, rc = self._run(capacity_wait_s=599)
        self.assertEqual((record, rc), ("", 1))
        self.assertIn("Refusing capacity wait 599", self.state["stderr"])
        record, rc = self._run(backend="local")
        self.assertEqual((record, rc), ("", 1))
        self.assertIn("A superseding replay requires the batch backend.", self.state["stderr"])

    def test_an_errored_or_inconclusive_solve_publishes_nothing(self):
        def report_error(report):
            report["status"] = "error"

        def corner_inconclusive(report):
            report["corners"][0]["status"] = "inconclusive"

        def measurement_error(report):
            report["corners"][0]["measurements"][0]["status"] = "error"

        def diagnostic_error(report):
            report["corners"][0]["diagnostics"] = [{"code": "solver", "severity": "error"}]

        for index, tamper in enumerate((report_error, corner_inconclusive, measurement_error, diagnostic_error)):
            with self.subTest(tamper.__name__):
                self._tmp = tempfile.mkdtemp()
                record, rc = self._run(after_fresh=lambda req, report: tamper(report) if req.name == KEYS[0] else None)
                self.assertEqual((record, rc), ("", 1))
                self.assertIsNone(self.state["latest"])
                self.assertIn(f"{KEYS[0]}: ", self.state["stderr"])

    def test_a_completed_solve_over_the_limit_is_recorded_as_fail(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "worst_case_pp_prev_code_zero_tt":
                values["top_p_end"] = 1.5
            return values

        def after_fresh(req, report):
            if req.name == "worst_case_pp_prev_code_zero_tt":
                report["status"] = report["corners"][0]["status"] = "fail"

        record, _rc = self._run(readings_for=readings, after_fresh=after_fresh)
        self.assertIn("**tt/27C: FAIL.**", record)
        self.assertIn("`worst_case_pp` 99.2800 mV", record)
        self.assertIn("was 99.2800 mV, at or above the draft half-LSB.", record)
        self.assertNotIn("at most 0.0100 mV", record)

    def test_the_verdict_is_graded_from_the_unrounded_error(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "worst_case_pp_prev_code_zero_tt":
                values["top_p_end"] = 1.6 - 1.75776e-3
            return values

        record, rc = self._run(readings_for=readings)
        self.assertEqual(rc, 0)
        self.assertIn("**tt/27C: PASS.**", record)
        self.assertIn("| PASS/FAIL | PASS | PASS | 0 |", record)

    def test_the_delta_summary_covers_the_directional_point(self):
        def readings(unit):
            values = _old_values(unit)
            if unit.key == "worst_case_pp_prev_code_one_ss":
                values["top_p_end"] += 1e-3
            return values

        record, rc = self._run(readings_for=readings)
        self.assertEqual(rc, 0)
        self.assertIn("largest |delta| 1.0000 mV at `worst_case_pp_prev_code_one_ss`", record)

    def test_the_record_does_not_claim_the_settings_were_applied(self):
        def after_fresh(req, report):
            report["diagnostics"] = [{"code": "batch_ngspice_init_unverified", "severity": "warning"}]

        record, rc = self._run(after_fresh=after_fresh)
        self.assertEqual(rc, 0)
        self.assertIn("10/10 reports carry `batch_ngspice_init_unverified`", record)
        self.assertIn("`set ng_nomodcheck` included, is unverified", record)
        self.assertNotIn("`reset`", record)

    def test_an_incomplete_or_foreign_archive_publishes_nothing(self):
        outside = Path(tempfile.mkdtemp()) / "ngspice.log"
        outside.write_text("Using KLU as Direct Linear Solver\n")
        cases = {
            "names no log": lambda a: a.pop("log"),
            "names no deck": lambda a: a.pop("deck"),
            "the log is outside": lambda a: a.update(log=str(outside)),
            "the deck is missing": lambda a: a.update(deck=a["deck"] + ".gone"),
        }
        for message, tamper in cases.items():
            with self.subTest(message):
                self._tmp = tempfile.mkdtemp()
                record, rc = self._run(after_fresh=lambda req, report: (
                    tamper(report["corners"][0]["artifacts"]) if req.name == KEYS[0] else None))
                self.assertEqual((record, rc), ("", 1))
                self.assertIsNone(self.state["latest"])
                self.assertIn(message, self.state["stderr"])

    def test_a_failed_latest_replacement_rolls_the_record_back(self):
        replace = Path.replace

        def failing(path, target):
            if Path(target).name == "LATEST":
                raise OSError("injected")
            return replace(path, target)

        with mock.patch.object(Path, "replace", failing):
            record, rc = self._run()
        self.assertEqual((record, rc), ("", 1))
        self.assertIsNone(self.state["snapshot"])
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])
        record, rc = self._run(record_id=SUCCESSOR)
        self.assertEqual(rc, 0, self.state["stderr"])

    def test_the_cli_requires_supersedes_and_one_replay_mode(self):
        import subprocess
        run = [sys.executable, str(SIM_DIR / "sampling-cdac-handoff" / "run_handoff.py")]
        for argv, message in (
            (["--replay-end-of-sample"], "--replay-end-of-sample replays the end-of-SAMPLE record: pass --supersedes <record-id>"),
            (["--replay-end-of-sample", "--replay", "--supersedes", OLD_RECORD],
             "--replay and --replay-end-of-sample are separate campaigns"),
            (["--replay-end-of-sample", "--supersedes", OLD_RECORD, "--corners"],
             "--replay-end-of-sample is its own campaign"),
        ):
            proc = subprocess.run(run + argv, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, argv)
            self.assertIn(message, proc.stderr)

    def test_corners_replay_rejects_the_end_of_sample_record(self):
        argv = ["run_handoff.py", "--replay", "--supersedes", OLD_RECORD, "--dry-run"]
        with (
            _PdkFixture(self._tmp),
            mock.patch.object(hr.toolchain, "preflight", return_value=None),
            mock.patch.object(sys, "argv", argv),
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(run_handoff.main(), 1)
        self.assertIn(
            f"Cannot replay predecessor {OLD_RECORD!r}: the predecessor record has no **Corner matrix run** line",
            err.getvalue(),
        )


if __name__ == "__main__":
    unittest.main()
