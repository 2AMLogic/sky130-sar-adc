"""PDK-free unit tests for the `--replay` mode of
sim/sampling-cdac-handoff/run_handoff.py (issue #811).

Everything here runs without ngspice, without a PDK, without `klt` and
without network: the committed-deck checks, the parametrized bodies and their
line-for-line reproduction of the committed decks, the control decks'
relationship to the grid's baseline deck, the three requests' shape with the
predecessor's solver init, the report decoder, the supersession shortfalls,
the old-vs-new comparison at the predecessor's printed resolution, and the
real `--replay --supersedes <id>` writer with the toolchain preflight and the
`klt sim` submit stubbed. The superseded record, its snapshot and its nine
committed decks are this campaign's real committed October set, copied into a
fixture experiment dir; `build_acquisition_netlist()` runs for real against
the historical library path so the faithfulness checks are exercised on the
genuine generator.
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
    "handoff_replay_under_test",
    SIM_DIR / "sampling-cdac-handoff" / "handoff_replay.py",
)
hr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hr)
rh = hr.rh

import provenance_fixture  # noqa: E402
from report import generate  # noqa: E402

OLD_RECORD = "20261001-135431-7487784"
_FAMILY = SIM_DIR / "sampling-cdac-handoff"
OLD_RECORD_PATH = _FAMILY / "records" / f"{OLD_RECORD}.md"
OLD_SNAPSHOT_PATH = _FAMILY / "netlist-snapshots" / f"{OLD_RECORD}.spice"
OLD_DECKS_DIR = _FAMILY / "corners" / OLD_RECORD
TARGET_COMMIT = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
TARGET_PDK = f"sky130A @ {TARGET_COMMIT}"
WORKER_DIGEST = "b" * 64
SUCCESSOR = "20261228-000000-beefcafe"
N_GRID = 9
N_UNITS = 11


def synthetic_pdk(tmp: Path) -> hr.pdk.PdkInfo:
    variant_dir = Path(tmp) / "sky130A"
    return hr.pdk.PdkInfo(
        root=Path(tmp), variant="sky130A", variant_dir=variant_dir,
        ngspice_lib=variant_dir / "libs.tech" / "combined" / "sky130.lib.spice",
        open_pdks_commit_expected=TARGET_COMMIT, found=True,
    )


class _PdkFixture:
    """Redirect `EXPERIMENT_DIR` at a copy of the committed October set and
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


def _old_values(old: hr.Predecessor, unit: hr.Unit) -> dict[str, float]:
    """Readings that reproduce the predecessor's printed row for `unit`: the
    grid points from its per-corner table, the controls from its control
    table, with the other side carrying a smaller residual of its own."""
    values: dict[str, float] = {}
    if unit.committed and unit.cid != hr.baseline_cid():
        # Only the worst node is printed for a non-baseline grid point; the
        # other side carries a smaller residual of its own.
        row = old.table[unit.cid]
        for side, (name, _v_initial, v_final) in rh.SIDES.items():
            own = name == row["worst_node"]
            budget = float(row["budget"]) / 1000
            confirm = float(row["confirm"]) / 1000
            values[f"budget_{side}"] = v_final + (budget if own else budget / 3)
            values[f"confirm_{side}"] = v_final + (confirm if own else confirm / 3)
        return values
    # The baseline corner's grid point and the controls are all printed per
    # side in the predecessor's control table.
    for side, (name, _v_initial, v_final) in rh.SIDES.items():
        row = old.control[(unit.code, name)]
        values[f"budget_{side}"] = v_final + float(row["budget"]) / 1000
        values[f"confirm_{side}"] = v_final + float(row["confirm"]) / 1000
    return values


def _corner(unit: hr.Unit, readings: dict[str, float], scratch: Path | None, index: int) -> dict:
    measurements = [
        {"name": name, "value": readings[name], "unit": "V", "status": "pass", "margin": None}
        for name in hr.CARD_ORDER
    ]
    slug = f"{unit.process}_{unit.temp_c:g}C_params_{index:032x}"
    if scratch is not None:
        (scratch / slug).mkdir(parents=True, exist_ok=True)
        (scratch / slug / "ngspice.log").write_text(f"** ngspice-47\n{slug}\n")
        (scratch / slug / "corner.cir").write_text(f"* klt sim -- generated corner deck\n{slug}\n")
    return {
        "corner_id": f"{unit.process}/novdd/{unit.temp_c:g}C/params:vdd_val={unit.supply_v:g}",
        "process": unit.process, "temperature_c": unit.temp_c,
        "params": {"vdd_val": unit.supply_v}, "supply_v": {},
        "status": "pass" if all(m["value"] is not None for m in measurements) else "inconclusive",
        "engine_exit_code": 0, "runtime_s": 3.1,
        "measurements": measurements,
        "artifacts": {"log": str(scratch / slug / "ngspice.log"),
                      "deck": str(scratch / slug / "corner.cir")} if scratch is not None else {},
        "diagnostics": [],
    }


def _fake_report(old: hr.Predecessor, req: hr.Request, *, scratch: Path | None = None,
                 pdk: str | None = TARGET_PDK, digest: str | None = WORKER_DIGEST,
                 job_id: str | None = None, readings_for=None) -> dict:
    """A one-job batch corner report in the shape `run_info()` and the
    decoder read, for one request's units, with each unit's log written under
    `scratch`."""
    worker_env: dict = {}
    if pdk:
        variant, _at, stamp = pdk.partition(" @ ")
        worker_env["pdk"] = {"variant": variant, "stamp_text": f"open_pdks {stamp}"}
    worker_env["simulator"] = {
        "version_banner": "** ngspice-47 : Circuit level simulation program",
        "binary_sha256": digest,
    }
    worker_env["ngspice_init"] = {"source": "request", "lines": ["set num_threads=1", *hr.harness_init_lines()]}
    remote = {
        "job_id": job_id or f"klt-sim-{req.name}", "state": "done", "exit_code": "0",
        "instance_type": "m6i.4xlarge", "elapsed_seconds": 20,
        "runner_klt_version": "0.10.0", "client_klt_version": "0.10.15.dev",
        "runner_compatibility": "match", "worker_environment": worker_env,
    }
    readings_for = readings_for or (lambda unit: _old_values(old, unit))
    corners = []
    for index, unit in enumerate(req.units):
        corner = _corner(unit, readings_for(unit), scratch, index)
        if scratch is None:
            corner["artifacts"] = {}
        corners.append(corner)
    return {
        "schema_version": 4,
        "status": "pass" if all(c["status"] == "pass" for c in corners) else "inconclusive",
        "corners": corners,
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


def _all_points(old: hr.Predecessor, requests: list[hr.Request], readings_for=None) -> list[dict]:
    points = []
    for req in requests:
        report = _fake_report(old, req, readings_for=readings_for)
        points.extend(hr.decode_points(hr.decode_report(report, req.units), req.units))
    return points


def _fake_submit(seen: dict, old: hr.Predecessor, requests: list[hr.Request], after_fresh=None):
    """A stand-in for `klt_sim.submit()`: match the staged body to its
    request, write each corner's log under the scratch outdir, and return the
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
        report = _fake_report(old, req, scratch=out)
        if after_fresh is not None:
            after_fresh(req, report)
        Path(kwargs["report_path"]).parent.mkdir(parents=True, exist_ok=True)
        Path(kwargs["report_path"]).write_text(json.dumps(report))
        return report
    return submit


class TestPredecessor(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)

    def test_loads_the_committed_record_and_its_tables_as_printed(self):
        old = hr.load_predecessor(OLD_RECORD)
        self.assertEqual(old.record_id, OLD_RECORD)
        self.assertEqual(old.binding_cid, "tt_27c_1.62v")
        self.assertEqual(old.best_cid, "tt_27c_1.98v")
        self.assertEqual([cid for cid, _p, _t, _v in old.points], list(old.table))
        self.assertEqual(old.table["tt_27c_1.62v"], {
            "worst_node": "TOP_N", "budget": "+0.9280", "confirm": "+0.0290", "ratio": "0.53x",
        })
        self.assertEqual(old.table["tt_27c_1.98v"]["worst_node"], "TOP_P")
        self.assertEqual(old.control[("prev_code_zero", "TOP_P")], {"budget": "-0.0200", "confirm": "+0.0000"})
        self.assertEqual(old.control[("prev_code_alt", "TOP_N")], {"budget": "+0.0030", "confirm": "+0.0010"})
        self.assertEqual(len(old.control), 6)
        self.assertEqual(old.code_spread_mv, "0.0100")
        self.assertEqual(old.decks["tt_27c_1.80v"], old.snapshot)
        self.assertEqual(sorted(old.control_decks), ["prev_code_alt", "prev_code_zero"])
        self.assertEqual(hr.parse_record_id(f"[`records/{OLD_RECORD}.md`]({OLD_RECORD}.md)"), OLD_RECORD)
        self.assertEqual(hr.parse_record_id(f"records/{OLD_RECORD}.md -- a qualifier"), OLD_RECORD)
        with self.assertRaises(ValueError):
            hr.parse_record_id("records/not-a-record.md")

    def test_a_tampered_snapshot_or_deck_is_refused(self):
        snapshot = self._fx.root / "netlist-snapshots" / f"{OLD_RECORD}.spice"
        snapshot.write_text(snapshot.read_text() + "* edited\n")
        with self.assertRaisesRegex(ValueError, "baseline deck SHA-256"):
            hr.load_predecessor(OLD_RECORD)
        shutil.copyfile(OLD_SNAPSHOT_PATH, snapshot)
        deck = self._fx.root / "corners" / OLD_RECORD / "ff_27c_1.80v.spice"
        deck.write_text(deck.read_text().replace("dc 0.9", "dc 0.91", 1))
        with self.assertRaisesRegex(ValueError, "does not reproduce corners"):
            hr.load_predecessor(OLD_RECORD)

    def test_an_edited_printed_table_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        text = record.read_text()
        self.assertIn("| `tt_27c_1.62v` | `TOP_N` | +0.9280 | +0.0290 | 0.53x |", text)
        record.write_text(text.replace("| +0.0120 | +0.0010 |", "| +0.0121 | +0.0010 |", 1))
        with self.assertRaisesRegex(ValueError, "disagrees with its per-corner table"):
            hr.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("| -0.0200 | +0.0000 |", "| -0.5000 | +0.0000 |", 1))
        hr.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("| -0.0200 | +0.0000 |", "| -0.02 | +0.0000 |", 1))
        with self.assertRaisesRegex(ValueError, "own format"):
            hr.load_predecessor(OLD_RECORD)
        record.write_text(text.replace("+0.9280 | +0.0290", "+0.928 | +0.0290", 1))
        with self.assertRaises(ValueError):
            hr.load_predecessor(OLD_RECORD)

    def test_a_record_by_another_writer_is_refused(self):
        record = self._fx.root / "records" / f"{OLD_RECORD}.md"
        record.write_text(record.read_text().replace(hr.PREDECESSOR_WRITER, "sim/other/run.py"))
        with self.assertRaisesRegex(ValueError, "not written by"):
            hr.load_predecessor(OLD_RECORD)


class TestReplayRequest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = hr.load_predecessor(OLD_RECORD)
        self.requests = hr.build_replay(self.old)
        self.grid, self.controls = self.requests[0], self.requests[1:]

    def test_the_generator_reproduces_the_committed_decks(self):
        for cid, process, temp_c, supply_v in self.old.points:
            self.assertEqual(hr.historical_deck(process, temp_c, supply_v), self.old.decks[cid])
        self.assertIn(str(hr.HISTORICAL_LIB), self.old.decks["tt_27c_1.80v"])
        self.assertEqual(
            [r.name for r in self.requests], ["grid", "prev_code_zero", "prev_code_alt"]
        )
        self.assertEqual(len(self.grid.units), N_GRID)
        self.assertTrue(all(len(r.units) == 1 for r in self.controls))

    def test_the_control_decks_differ_from_the_baseline_only_on_sel_lines(self):
        baseline = hr.deck_circuit_lines(self.old.decks["tt_27c_1.80v"])
        for code, deck in self.old.control_decks.items():
            circuit = hr.deck_circuit_lines(deck)
            differing = [(a, b) for a, b in zip(circuit, baseline) if a != b]
            self.assertEqual(len(circuit), len(baseline))
            self.assertTrue(differing)
            self.assertTrue(all(hr._SEL_LINE_RE.match(a) and hr._SEL_LINE_RE.match(b) for a, b in differing))
        self.assertIn("Vselp0 SELp0 0 dc 0.0\nVseln0 SELn0 0 dc 1.8", self.old.control_decks["prev_code_zero"])
        self.assertIn("Vselp1 SELp1 0 dc 1.8\nVseln1 SELn1 0 dc 0.0", self.old.control_decks["prev_code_alt"])

    def test_the_body_is_the_committed_circuit_on_the_supply_parameter(self):
        nominal = self.old.decks["tt_27c_1.80v"]
        literal = hr.supply_literal(nominal)
        self.assertEqual(literal, "1.8")
        circuit = hr.deck_circuit_lines(nominal)
        parametrized = hr.parametrized_circuit_lines(circuit, literal)
        self.assertEqual(parametrized[0], "Vdd VDD 0 dc {vdd_val}")
        self.assertEqual(parametrized[2], "Vrefp VREFP 0 dc {vdd_val}")
        self.assertEqual(parametrized[3], "Vrefn VREFN 0 dc 0")
        self.assertEqual(parametrized[4], "Vvcm VCM 0 dc 0.9")
        self.assertEqual(parametrized[7], "Vsample SAMPLE 0 pwl(0n 0 10n 0 10.2n {vdd_val} 110n {vdd_val} "
                         "110.2n 0 160n 0 160.2n {vdd_val} 310n {vdd_val} 310.2n 0 330n 0)")
        self.assertEqual(parametrized[11], "Vselp0 SELp0 0 dc {vdd_val}")
        self.assertEqual(parametrized[12], "Vseln0 SELn0 0 dc 0.0")
        self.assertEqual(parametrized.count("Vselp8 SELp8 0 dc {vdd_val}"), 1)
        for cid, _p, _t, _v in self.old.points:
            lit = hr.supply_literal(self.old.decks[cid])
            self.assertEqual(ar_render(parametrized, lit), hr.deck_circuit_lines(self.old.decks[cid]))
        self.assertEqual(self.grid.body.splitlines()[-len(circuit):], parametrized)
        self.assertIn(".param vdd_val = 1.8\n", self.grid.body)
        self.assertNotIn(".control", self.grid.body)
        self.assertFalse(any(line.startswith((".temp", ".lib", ".control", ".meas")) for line in self.grid.body.splitlines()))
        self.assertEqual(hr.supply_literal(self.old.decks["tt_27c_1.62v"]), "1.62")

    def test_the_measure_cards_are_transcribed_verbatim(self):
        cards, tran_args = hr.deck_measure_cards(self.old.decks["tt_27c_1.62v"])
        self.assertEqual(tran_args, "0.2n 330.0n")
        self.assertEqual(cards, [
            ".meas tran budget_p find v(TOP_P) at=243.43333333333334n",
            ".meas tran confirm_p find v(TOP_P) at=305.0n",
            ".meas tran budget_n find v(TOP_N) at=243.43333333333334n",
            ".meas tran confirm_n find v(TOP_N) at=305.0n",
        ])
        for req in self.requests:
            request = req.request
            self.assertEqual([m["name"] for m in request["measurements"]], list(hr.CARD_ORDER))
            self.assertEqual([m["spice"] for m in request["measurements"]], cards)
            self.assertEqual(request["analysis"], {"kind": "tran", "args": tran_args})
            self.assertEqual(request["options"]["save_vectors"], ["v(top_n)", "v(top_p)"])
            self.assertTrue(all(m["unit"] == "V" and "on_unreached" not in m for m in request["measurements"]))

    def test_the_grid_request_is_the_nine_point_star_on_the_params_axis(self):
        request = self.grid.request
        corners = request["corners"]
        self.assertEqual(corners["process"], ["ff", "fs", "sf", "ss", "tt"])
        self.assertEqual(corners["temperature_c"], [-40, 27.0, 125])
        self.assertEqual(corners["params"], {"vdd_val": [1.62, 1.8, 1.98]})
        self.assertEqual(len(request["exclude"]), 15 * 3 - N_GRID)
        self.assertEqual(request["models"], {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"})
        self.assertEqual(request["options"]["timeout_s"], hr.TIMEOUT_S)
        self.assertEqual(request["netlist"], hr.BODY_NAME)
        self.assertEqual(request["engine"], "ngspice")

    def test_the_control_requests_name_batch_explicitly(self):
        for req in self.controls:
            request = req.request
            self.assertEqual(request["corners"], {"process": ["tt"], "params": {"vdd_val": [1.8]},
                                                  "temperature_c": [27.0]})
            self.assertNotIn("exclude", request)
            self.assertEqual(request["backend"], "batch")
        self.assertEqual(self.grid.request["backend"], "batch")
        self.assertLessEqual(hr.replay_job_bound_s(N_GRID), hr.FLEET_MAX_JOB_S)

    def test_the_predecessors_solver_init_is_carried(self):
        for req in self.requests:
            self.assertEqual(req.request["options"]["ngspice_init"], hr.harness_init_lines())
            self.assertEqual(len(hr.harness_init_lines()), 5)
            self.assertTrue(any(line.startswith("set ng_nomodcheck") for line in hr.harness_init_lines()))
        self.assertEqual(hr.target_pdk_line(self.grid.request), TARGET_PDK)


def ar_render(lines, literal):
    return hr.render(lines, literal)


class TestDecodeAndShortfalls(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = hr.load_predecessor(OLD_RECORD)
        self.requests = hr.build_replay(self.old)
        self.grid, self.controls = self.requests[0], self.requests[1:]

    def _shortfalls(self, req, **kwargs):
        report = _fake_report(self.old, req, **kwargs)
        points = hr.decode_points(hr.decode_report(report, req.units), req.units)
        return hr.replay_shortfalls(report, req, TARGET_PDK, points), report, points

    def test_a_faithful_report_is_a_qualifying_replay(self):
        for req in self.requests:
            problems, _report, points = self._shortfalls(req)
            self.assertEqual(problems, [])
            self.assertTrue(all(p["complete"] for p in points))
        infos = [hr.replay_info(_fake_report(self.old, req)) for req in self.requests]
        self.assertEqual(hr.fleet_shortfalls(infos), [])
        self.assertEqual({i["worker_ngspice_binary_sha256"] for i in infos}, {WORKER_DIGEST})

    def test_points_carry_the_predecessors_row_shape(self):
        points = _all_points(self.old, self.requests)
        self.assertEqual(len(points), N_UNITS)
        by_key = hr._by_key(points)
        binding = by_key["tt_27c_1.62v"]
        self.assertEqual(binding["worst_node"], "TOP_N")
        self.assertAlmostEqual(binding["worst_budget_err_mv"], 0.928, places=9)
        self.assertAlmostEqual(binding["worst_confirm_err_mv"], 0.029, places=9)
        self.assertEqual(binding["rows"][0]["node"], "TOP_P")
        self.assertEqual(binding["rows"][0]["v_initial"], 0.2)
        self.assertEqual(by_key["tt_27c_1.80v_prev_code_zero"]["code"], "prev_code_zero")
        self.assertAlmostEqual(hr.code_spread_mv(points), 0.0100, places=6)

    def test_a_missing_fixed_time_read_is_a_shortfall(self):
        def readings(unit):
            values = _old_values(self.old, unit)
            if unit.key == "tt_27c_1.80v_prev_code_alt":
                values["confirm_n"] = None
            return values

        problems, _report, points = self._shortfalls(self.requests[2], readings_for=readings)
        self.assertEqual(len(problems), 1)
        self.assertIn("prev_code_alt] TOP_N produced no confirm read", problems[0])
        self.assertFalse(points[0]["complete"])

    def test_unmet_provenance_conditions_are_named(self):
        problems, _report, _points = self._shortfalls(self.grid, pdk="sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b",
                                                      digest=None, job_id="unknown")
        self.assertTrue(any("executing-worker PDK is not" in p for p in problems))
        self.assertTrue(any("no executing-worker ngspice binary sha256" in p for p in problems))
        self.assertTrue(any("missing job_id" in p for p in problems))
        self.assertTrue(all(p.startswith("grid: ") for p in problems))

    def test_a_worker_init_without_a_predecessor_setting_is_a_shortfall(self):
        report = _fake_report(self.old, self.grid)
        report["environment"]["remote"]["worker_environment"]["ngspice_init"]["lines"] = ["set num_threads=1"]
        points = hr.decode_points(hr.decode_report(report, self.grid.units), self.grid.units)
        problems = hr.replay_shortfalls(report, self.grid, TARGET_PDK, points)
        self.assertEqual(len(problems), 1)
        self.assertIn("does not carry the predecessor's setting lines", problems[0])

    def test_a_local_run_is_not_a_qualifying_replay(self):
        report = _fake_report(self.old, self.controls[0])
        report["environment"]["backend"] = {"resolved": "local"}
        report["environment"]["engine_host"] = "local"
        points = hr.decode_points(hr.decode_report(report, self.controls[0].units), self.controls[0].units)
        problems = hr.replay_shortfalls(report, self.controls[0], TARGET_PDK, points)
        self.assertIn("prev_code_zero: expected the batch backend, got 'local'", problems)
        self.assertIn("prev_code_zero: no executing-worker ngspice binary sha256", problems)

    def test_mixed_jobs_are_named(self):
        infos = [hr.replay_info(_fake_report(self.old, req)) for req in self.requests]
        self.assertEqual(hr.fleet_shortfalls(infos), [])
        other = hr.replay_info(_fake_report(self.old, self.requests[1], digest="c" * 64))
        problems = hr.fleet_shortfalls([infos[0], other])
        self.assertEqual(problems, ["the jobs report a mixed ngspice binary sha256: " + ", ".join(sorted([WORKER_DIGEST, "c" * 64]))])
        other = hr.replay_info(_fake_report(self.old, self.requests[1], pdk="sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b"))
        self.assertEqual(len(hr.fleet_shortfalls([infos[0], other])), 1)
        self.assertIn("mixed PDK", hr.fleet_shortfalls([infos[0], other])[0])

    def test_the_decoder_refuses_unrequested_or_mis_parametrized_units(self):
        report = _fake_report(self.old, self.grid)
        report["corners"][0]["params"] = {"vdd_val": 1.5}
        with self.assertRaisesRegex(ValueError, "unrequested corner coordinates"):
            hr.decode_report(report, self.grid.units)
        report = _fake_report(self.old, self.grid)
        report["corners"][0]["params"] = {"vdd_val": 1.98}
        with self.assertRaisesRegex(ValueError, "duplicate corner tt_27c_1.98v"):
            hr.decode_report(report, self.grid.units)
        report = _fake_report(self.old, self.grid)
        report["corners"].pop()
        with self.assertRaisesRegex(ValueError, "do not match the request"):
            hr.decode_report(report, self.grid.units)


class TestComparison(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._fx = _PdkFixture(self._tmp).__enter__()
        self.addCleanup(self._fx.__exit__, None, None, None)
        self.old = hr.load_predecessor(OLD_RECORD)
        self.requests = hr.build_replay(self.old)

    def _lines(self, readings_for=None):
        points = _all_points(self.old, self.requests, readings_for)
        return hr.comparison_lines(self.old, points, SUCCESSOR), points

    def test_identical_readings_render_zero_deltas_and_full_agreement(self):
        lines, _points = self._lines()
        text = "\n".join(lines)
        self.assertIn(f"## Comparison with the superseded record (`{OLD_RECORD}`, issue #811)", text)
        self.assertIn("| `tt_27c_1.62v` | `TOP_N` | `TOP_N` | +0.9280 | +0.9280 | +0.0000 | +0.0290 | +0.0290 | "
                      "+0.0000 | 0.53x | 0.53x | yes |", text)
        self.assertIn("| `tt_27c_1.98v` | `TOP_P` | `TOP_P` | +0.0000 | +0.0000 |", text)
        self.assertIn("| +0.9280 | +0.9280 | +0.0000 | 0.0001 mV", text)
        self.assertIn("| 0.0100 | 0.0100 | +0.0000 |", text)
        self.assertIn("| count of 9 | 9 | 9 | +0 | 1.7578 mV (DR-003 Item 2, DRAFT; informational) |", text)
        self.assertIn("| count of 11 | 11 | 11 | +0 |", text)
        self.assertIn("| `prev_code_one` | `TOP_N` | +0.0120 | +0.0120 | +0.0000 | +0.0010 | +0.0010 | "
                      "+0.0000 | yes |", text)
        self.assertIn("| `prev_code_zero` | `TOP_P` | -0.0200 | -0.0200 | +0.0000 | +0.0000 | +0.0000 | "
                      "+0.0000 | yes |", text)
        self.assertIn("| `prev_code_alt` | `TOP_N` | +0.0030 | +0.0030 |", text)
        self.assertIn("- **Measurement completeness**: 11/11 transient runs produced both fixed-time reads on "
                      "both sides here (9/9 grid points, 2/2 controls); 11/11 there.", text)
        self.assertEqual(text.count("9/9 compared corners unchanged at 0.0001 mV."), 2)
        self.assertIn("- **Worst node per corner**: 9/9 compared corners name the same worst node in both records.", text)
        self.assertIn("- **Code-state control**: the worst-node residual varies by 0.0100 mV there and 0.0100 mV "
                      "here across the three states; 6/6 per-side readings unchanged.", text)
        self.assertNotIn("-0.0000", text)
        self.assertIn("9/9 corners inside it there, 9/9 compared corners here -- the same side at every compared corner.", text)
        self.assertNotIn("MOVED", text)
        self.assertNotIn("12/11", text)
        self.assertIn("- **Binding corner**: `tt_27c_1.62v` there, `tt_27c_1.62v` here -- the same corner.", text)
        self.assertIn("- **Best corner**: `tt_27c_1.98v` there, `tt_27c_1.98v` here -- the same corner.", text)
        self.assertIn("informational", text)

    def test_a_moved_reading_is_named_and_listed(self):
        def readings(unit):
            values = _old_values(self.old, unit)
            if unit.key == "ff_27c_1.80v":
                values["budget_p"] = 1.6 + 0.0031 / 1000
            if unit.key == "tt_27c_1.62v":
                values["confirm_n"] = 0.2 + 0.0190 / 1000
            if unit.key == "tt_27c_1.80v_prev_code_zero":
                values["budget_p"] = 1.6 - 0.0300 / 1000
            return values

        lines, points = self._lines(readings)
        text = "\n".join(lines)
        self.assertIn("| `ff_27c_1.80v` | `TOP_N` | `TOP_P` | +0.0030 | +0.0031 | +0.0001 | +0.0010 | +0.0003 | "
                      "-0.0007 | 0.00x | 0.00x | MOVED |", text)
        self.assertIn("| `tt_27c_1.62v` | `TOP_N` | `TOP_N` | +0.9280 | +0.9280 | +0.0000 | +0.0290 | +0.0190 | "
                      "-0.0100 | 0.53x | 0.53x | MOVED |", text)
        self.assertIn("| `prev_code_zero` | `TOP_P` | -0.0200 | -0.0300 | -0.0100 | +0.0000 | +0.0000 | "
                      "+0.0000 | MOVED |", text)
        self.assertIn("- **Worst node per corner**: 8/9 compared corners name the same worst node in both "
                      "records (changed at `ff_27c_1.80v`).", text)
        self.assertIn("largest |delta| 0.0001 mV at `ff_27c_1.80v`; 8/9 compared corners unchanged at 0.0001 mV "
                      "(moved at `ff_27c_1.80v`).", text)
        self.assertIn("largest |delta| 0.0100 mV at `tt_27c_1.62v`; 7/9 compared corners unchanged at 0.0001 mV "
                      "(moved at `ff_27c_1.80v`, `tt_27c_1.62v`).", text)
        self.assertIn("5/6 per-side readings unchanged (moved at `prev_code_zero/TOP_P`).", text)
        self.assertIn("| 0.0100 | 0.0200 | +0.0100 |", text)
        self.assertTrue(all(p["complete"] for p in points))


class TestReplayWriter(unittest.TestCase):
    """The real `--replay --supersedes <id>` path with preflight, provenance
    and the `klt sim` submit stubbed, against a copy of the committed
    October set."""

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
                provenance_fixture.fake_provenance(hr, fx.root), \
                mock.patch.object(hr.evidence, "new_record_id", return_value=record_id), \
                mock.patch.object(hr.toolchain, "preflight", return_value=None), \
                mock.patch.object(hr.klt_sim, "submit",
                                  side_effect=_fake_submit(seen, hr.load_predecessor(OLD_RECORD),
                                                           hr.build_replay(hr.load_predecessor(OLD_RECORD)),
                                                           after_fresh)) as submitted, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            if successor_before:
                (fx.root / "records" / f"{SUCCESSOR}.md").write_text(
                    f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
                )
            rc = hr.run_replay(OLD_RECORD, **kwargs)
            rec = fx.root / "records" / f"{record_id}.md"
            evidence = fx.root / "corners" / record_id
            self.state = {
                "record": rec.read_text() if rec.is_file() else "",
                "latest": (fx.root / "records" / "LATEST").read_text()
                if (fx.root / "records" / "LATEST").is_file() else None,
                "snapshot": (fx.root / "netlist-snapshots" / f"{record_id}.spice").read_text()
                if (fx.root / "netlist-snapshots" / f"{record_id}.spice").is_file() else None,
                "reports": sorted(p.name for p in (evidence / "reports").glob("*.json"))
                if (evidence / "reports").is_dir() else [],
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
        self.assertIn("- **Overall**: PASS (11/11 transient runs produced both fixed-time reads on both sides: "
                      "9/9 grid points, 2/2 code-state controls)", record)
        self.assertIn("## `klt sim` runs\n", record)
        self.assertIn("| `grid` | `klt-sim-grid` | `done` | `0` | `m6i.4xlarge` | 20 | 9 | `0.10.0` | `0.10.15.dev` | `match` |", record)
        self.assertIn("| `prev_code_alt` | `klt-sim-prev_code_alt` | `done` | `0` | `m6i.4xlarge` | 20 | 1 |", record)
        self.assertIn("- report statuses: `grid` `pass`, `prev_code_zero` `pass`, `prev_code_alt` `pass`; backend `batch`; 11 units in all", record)
        self.assertIn(f"executing ngspice binary sha256 (worker): `{WORKER_DIGEST}`", record)
        self.assertIn(f"PDK: {TARGET_PDK}\n", record)
        self.assertIn("- ngspice: ngspice-47\n", record)
        self.assertIn("- PDK / ngspice above: as run by the executing worker", record)
        self.assertIn("- klt (client): 0.10.15.dev", record)
        self.assertIn("- klt (fleet runner): 0.10.0", record)
        self.assertIn("- tran step: 0.2 ns", record)
        self.assertIn(f"- **Binding corner (largest residual)**: `tt_27c_1.62v`, `TOP_N` 0.9280 mV", record)
        self.assertIn("| `tt_27c_1.62v` | `TOP_N` | +0.9280 | +0.0290 | 0.53x |", record)
        self.assertIn("| `tt_27c_1.98v` | `TOP_P` | +0.0000 | +0.0000 | 0.00x |", record)
        self.assertIn("| `prev_code_zero` | `TOP_N` | 1.6 -> 0.2 | +0.0020 | +0.0010 |", record)
        self.assertIn("- **Binding corner (largest residual): `tt_27c_1.62v`**, `TOP_N` still 0.9280 mV", record)
        self.assertIn("Best corner: `tt_27c_1.98v` at 0.0000 mV (0.00x).", record)
        self.assertIn("- **All 9/9 ratified corner points land INSIDE the provisional differential half-LSB", record)
        self.assertIn("\n- **Code-state independence control (this record's own, not inherited).** Across all 3 CDAC", record)
        self.assertIn("the worst-node residual varies by 0.0100 mV (0.006x the half-LSB reference scale) -- consistent with", record)
        self.assertIn("\n- **Sensitivity shape.**", record)
        self.assertIn("\n- **What this record does NOT do.**", record)
        self.assertIn("**Uncontrolled difference.**", record)
        self.assertIn("the worker's report shows its `.spiceinit` (`source: request`) as those 5 lines plus "
                      "the runner's own `set num_threads=1` (a thread pin the predecessor's run never recorded).",
                      record)
        self.assertIn("a local ngspice loop over eleven per-point decks", record)
        self.assertIn("The shared body spells each as `{vdd_val}`, and `corners.params`", record)
        self.assertIn("- **Measurement completeness**: 11/11 transient runs", record)
        self.assertNotIn("12/11", record)
        self.assertIn("| count of 11 | 11 | 11 | +0 |", record)
        self.assertIn("- `prev_code_zero` (1 unit): ", record)
        self.assertIn("- `grid` (9 units): ", record)
        self.assertEqual(record.count("\n## Environment\n"), 1)
        self.assertIn("Written by `sim/sampling-cdac-handoff/run_handoff.py --replay`", record)
        self.assertIn(f"DUT netlist sha256: `0a2a3c98390e811d6925406365f4be3c9cc2ea08cf482338196d56f2462b0c7e`", record)
        self.assertIn("- Baseline deck sha256 (`tt_27c_1.80v`): `897aff98d687e62f9d25c8d19b70871a4162599a1ffcb57ebf848988f7221d69`", record)
        self.assertIn("## Deck differences from the predecessor's decks", record)
        self.assertIn("### Differences from the superseded record that bear on the comparison", record)
        self.assertIn("sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", record)
        self.assertIn("ngspice-46 there (no binary digest recorded)", record)
        self.assertIn(f"`{TARGET_PDK}` here, on the executing worker.", record)
        self.assertIn("(the grid as job `klt-sim-grid`", record)
        self.assertIn("one single-unit job per control, each naming `--backend batch` explicitly)", record)
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["reports"], ["grid.json", "prev_code_alt.json", "prev_code_zero.json"])
        self.assertEqual(self.state["requests"], ["grid", "prev_code_alt", "prev_code_zero"])
        self.assertEqual(len(self.state["logs"]), N_UNITS)
        self.assertEqual(len(self.state["decks"]), N_UNITS)
        self.assertIn("tt_27c_1.62v.ngspice.log", self.state["logs"])
        self.assertIn("tt_27c_1.80v_prev_code_alt.corner.cir", self.state["decks"])
        self.assertEqual(self.state["submissions"], 3)
        for seen in self.state["seen"]["submits"]:
            self.assertEqual(seen["kwargs"]["backend"], "batch")
            self.assertEqual(seen["kwargs"]["capacity_wait_s"], hr.klt_sim.DEFAULT_CAPACITY_WAIT_S)
            self.assertEqual(seen["request"]["netlist"], hr.BODY_NAME)
            self.assertEqual(seen["request"]["backend"], "batch")

    def test_the_record_stays_readable_by_the_report_gates(self):
        record, rc = self._run()
        self.assertEqual(rc, 0)
        self.assertEqual(generate.extract_field(record, "Record ID"), provenance_fixture.RECORD_ID)
        self.assertTrue(generate.extract_field(record, "Overall").startswith("PASS (11/11"))
        self.assertEqual(generate.extract_field(record, "Supersedes"), OLD_RECORD)
        self.assertEqual(
            generate.extract_field(record, "Corner matrix run"),
            generate.extract_field(OLD_RECORD_PATH.read_text(), "Corner matrix run"),
        )
        self.assertTrue(generate.extract_field(record, "Claim").startswith("the same claim as"))

    def test_an_incomplete_control_publishes_a_fail_verdict(self):
        def readings(unit):
            values = _old_values(self.old_by_key(), unit)
            if unit.key == "tt_27c_1.80v_prev_code_zero":
                values["budget_p"] = None
            return values

        record, rc = self._run(after_fresh=None)
        self.assertEqual(rc, 0)
        old = hr.load_predecessor(OLD_RECORD)
        requests = hr.build_replay(old)
        points = []
        for req in requests:
            readings_for = readings if req.name == "prev_code_zero" else None
            report = _fake_report(old, req, readings_for=readings_for)
            points.extend(hr.decode_points(hr.decode_report(report, req.units), req.units))
        self.assertTrue(any(p["key"] == "tt_27c_1.80v_prev_code_zero" and not p["complete"] for p in points))
        lines = hr.record_lines(old, points, requests, {r.name: _fake_report(old, r) for r in requests},
                                [hr.replay_info(_fake_report(old, r)) for r in requests],
                                provenance_fixture.make_fake_resolve()(Path(self._tmp), requests[0].body),
                                {r.name: {"log": [], "deck": []} for r in requests})
        text = "\n".join(lines)
        self.assertIn("- **Overall**: FAIL (10/11 transient runs", text)
        self.assertIn("| `prev_code_zero` | `TOP_P` | 0.2 -> 1.6 | N/A | +0.0000 |", text)
        self.assertIn("1/11 transient runs produced incomplete measurements (`tt_27c_1.80v`[prev_code_zero])", text)
        self.assertIn("- **All 9/9 ratified corner points land INSIDE", text)
        self.assertIn("| nan | +nan |", text)
        self.assertIn("- **Measurement completeness**: 10/11 transient runs", text)
        self.assertIn("| count of 11 | 11 | 10 | -1 |", text)
        self.assertIn("the worst-node residual varies by", text)

    @staticmethod
    def old_by_key():
        return hr.load_predecessor(OLD_RECORD)

    def test_dry_run_stages_the_requests_and_submits_nothing(self):
        record, rc = self._run(dry_run=True)
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(record, "")
        self.assertEqual(self.state["stage"], ["grid", "prev_code_alt", "prev_code_zero"])
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])

    def test_a_retry_after_publication_submits_nothing(self):
        _record, rc = self._run(successor_before=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"])

    def test_a_successor_published_during_the_job_wins(self):
        def publish_elsewhere(_req, _report):
            (Path(self._tmp) / "records" / f"{SUCCESSOR}.md").write_text(
                f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
            )

        _record, rc = self._run(after_fresh=publish_elsewhere)
        self.assertEqual(rc, 1)
        self.assertIn("already does", self.state["stderr"])
        self.assertEqual(self.state["submissions"], 3)
        self.assertEqual(self.state["record"], "")
        self.assertIsNone(self.state["snapshot"])
        self.assertIsNone(self.state["latest"])
        self.assertEqual(sorted(self.state["records"]), [f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"])

    def test_a_shortfall_publishes_nothing(self):
        def lose_digest(_req, report):
            report["environment"]["engine_build"]["binary_sha256"] = None
            report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = None

        _record, rc = self._run(after_fresh=lose_digest)
        self.assertEqual(rc, 1)
        self.assertIn("no executing-worker ngspice binary sha256", self.state["stderr"])
        self.assertEqual(self.state["record"], "")
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])

    def test_a_digest_that_differs_between_jobs_publishes_nothing(self):
        def other_digest(req, report):
            if req.name != "grid":
                report["environment"]["engine_build"]["binary_sha256"] = "c" * 64
                report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = "c" * 64

        _record, rc = self._run(after_fresh=other_digest)
        self.assertEqual(rc, 1)
        self.assertIn("mixed ngspice binary sha256", self.state["stderr"])
        self.assertEqual(self.state["record"], "")

    def test_a_wrong_input_hash_is_not_graded(self):
        def wrong_hash(_req, report):
            report["provenance"]["input"]["content_hash"] = "sha256:" + "f" * 64

        _record, rc = self._run(after_fresh=wrong_hash)
        self.assertEqual(rc, 1)
        self.assertIn("grid: the report's input hash", self.state["stderr"])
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
        argv = ["run_handoff.py", "--replay"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as stop:
                rh.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("--replay replays a --corners record: pass --supersedes <record-id>", err.getvalue())
        argv = ["run_handoff.py", "--replay", "--supersedes", OLD_RECORD, "--corners"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as stop:
                rh.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("--replay is its own campaign", err.getvalue())

    def test_a_colliding_replay_cannot_delete_the_winning_snapshot(self):
        requests = hr.build_replay(hr.load_predecessor(OLD_RECORD))

        def collide(_req, _report):
            snapshot = Path(self._tmp) / "netlist-snapshots" / f"{provenance_fixture.RECORD_ID}.spice"
            self.assertFalse(snapshot.exists())
            self.assertEqual(hr.run_replay(OLD_RECORD), 1)
            self.assertFalse(snapshot.exists())

        _, rc = self._run(after_fresh=collide)
        self.assertEqual(rc, 0, self.state["stderr"])
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertTrue(requests[0].body.startswith("* sim/sampling-cdac-handoff"))


class TestDeckPreamble(unittest.TestCase):
    def test_the_preamble_takes_the_library_install_from_info(self):
        info = hr.historical_pdk_info()
        lines = hr.toolchain.deck_preamble("tt", 27.0, "title", info=info)
        self.assertEqual(lines, [f"* title", f".lib {hr.HISTORICAL_LIB} tt", ".temp 27.0", ""])
        with mock.patch.object(hr.pdk, "resolve", return_value=info) as resolve:
            self.assertEqual(hr.toolchain.deck_preamble("ss", -40.0, "t"), ["* t", f".lib {hr.HISTORICAL_LIB} ss", ".temp -40.0", ""])
            resolve.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
