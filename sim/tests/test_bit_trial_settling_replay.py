"""PDK-free unit tests for the `--replay` mode of
sim/cdac-bit-trial-settling/run_bit_trial_settling.py (issue #811).

Everything here runs without ngspice, without a PDK, without `klt` and
without network: the committed-deck checks, the `.lib` re-spelling, the
parametrized body and its line-for-line reproduction of the generated decks,
the zipped `corners.params` request shape and its serial job bound, the
report decoder, the supersession shortfalls, the comparison table, and the
real `--replay --supersedes <id>` writer with the toolchain preflight and
the `klt sim` submit stubbed. The superseded record, its snapshot and its
nine committed decks are this campaign's real committed October set, copied
into a fixture experiment dir; `build_transient()` runs for real against a
synthetic PDK info so the faithfulness checks are exercised on the genuine
generator.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import re
import shutil
import subprocess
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
    "run_bit_trial_settling_replay_under_test",
    SIM_DIR / "cdac-bit-trial-settling" / "run_bit_trial_settling.py",
)
rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rt)

import provenance_fixture  # noqa: E402
from report import generate, plots  # noqa: E402

OLD_RECORD = "20261001-140017-7487784"
_FAMILY = SIM_DIR / "cdac-bit-trial-settling"
OLD_RECORD_PATH = _FAMILY / "records" / f"{OLD_RECORD}.md"
OLD_SNAPSHOT_PATH = _FAMILY / "netlist-snapshots" / f"{OLD_RECORD}.spice"
OLD_DECKS_DIR = _FAMILY / "corners" / OLD_RECORD

TARGET_COMMIT = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
TARGET_PDK = f"sky130A @ {TARGET_COMMIT}"
WORKER_DIGEST = "b" * 64
N_DECKS = 54
N_ROWS = 6


def oat_points() -> list[tuple[str, float, float, str]]:
    return rt.replay_points()


def archived_rows() -> list[rt.ReplayRow]:
    return rt.build_replay_rows(rt.load_predecessor(OLD_RECORD))


def synthetic_pdk(tmp: Path) -> rt.pdk.PdkInfo:
    """A PDK info whose library path has the committed shape, so that
    `build_transient()` emits the archived decks modulo the install prefix."""
    variant_dir = Path(tmp) / "sky130A"
    return rt.pdk.PdkInfo(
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
            mock.patch.object(rt, "EXPERIMENT_DIR", self.root),
            mock.patch.object(rt.pdk, "resolve", return_value=self.pdk),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self._patches):
            patch.stop()
        return False


class TestPortLibLine(unittest.TestCase):
    def test_only_the_lib_line_moves(self):
        deck = (
            "* title\n.lib /home/someone/.volare/sky130A/libs.tech/combined/sky130.lib.spice ss\n"
            ".temp 27.0\nVdd VDD 0 dc 1.8\n"
        )
        self.assertEqual(
            rt.port_lib_line(deck),
            f"* title\n.lib $PDK_ROOT/{rt.KLT_MODELS['pdk']}/{rt.KLT_MODELS['lib']} ss\n"
            ".temp 27.0\nVdd VDD 0 dc 1.8\n",
        )

    def test_refuses_a_deck_that_is_not_that_shape(self):
        good = ".lib /x/sky130A/libs.tech/combined/sky130.lib.spice tt\n"
        with self.assertRaises(ValueError):
            rt.port_lib_line("Vdd VDD 0 dc 1.8\n")  # no .lib card
        with self.assertRaises(ValueError):
            rt.port_lib_line(good + good)  # two .lib cards
        with self.assertRaises(ValueError):
            rt.port_lib_line(".lib /x/sky130A/libs.tech/combined/sky130.lib.spice\n")  # no section
        with self.assertRaises(ValueError):
            rt.port_lib_line(".lib /x/other_pdk/libs.tech/combined/sky130.lib.spice tt\n")

    def test_local_record_hash_keeps_the_selected_pdk_variant(self):
        lib = "sky130B/libs.tech/combined/sky130.lib.spice"
        deck = f"* title\n.lib /install/{lib} tt\n"
        self.assertEqual(rt.port_lib_line(deck, lib), f"* title\n.lib $PDK_ROOT/{lib} tt\n")


class TestDeckTitle(unittest.TestCase):
    def test_parses_the_committed_title(self):
        title = rt.parse_deck_title(
            "* issue #121 CDAC bit-trial settling -- corner=tt temp=-40C vdd=1.62 "
            "test_bit=4 direction=fall\n.lib x tt\n"
        )
        self.assertEqual(
            (title["corner"], title["temp_c"], title["supply_v"], title["test_bit"], title["direction"]),
            ("tt", -40.0, 1.62, 4, "fall"),
        )
        with self.assertRaises(ValueError):
            rt.parse_deck_title("* some other deck\n")


class TestPredecessorTable(unittest.TestCase):
    def test_the_committed_table_is_read_as_printed(self):
        table = rt.parse_predecessor_table(OLD_RECORD_PATH.read_text())
        self.assertEqual(len(table), 9)
        self.assertEqual(table["tt_27c_1.62v"]["worst_t_ns"], 13.2466)
        self.assertEqual(
            (table["tt_27c_1.62v"]["worst_bit"], table["tt_27c_1.62v"]["worst_direction"]),
            (8, "rise"),
        )
        self.assertEqual(table["ff_27c_1.80v"]["n_valid"], 4)
        self.assertEqual(table["ff_27c_1.80v"]["missing"], ["bit0/fall", "bit0/rise"])
        self.assertEqual(table["tt_27c_1.80v"]["missing"], [])


class TestLoadPredecessor(unittest.TestCase):
    def test_loads_the_committed_october_set(self):
        with _PdkFixture(tempfile.mkdtemp()) as fx:
            old = rt.load_predecessor(OLD_RECORD)
            self.assertEqual(old.record_id, OLD_RECORD)
            self.assertEqual(old.pdk_line, "sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b")
            self.assertEqual(old.ngspice_line, "ngspice-46")
            self.assertEqual(sorted(old.decks), sorted(p[3] for p in oat_points()))
            self.assertEqual(old.snapshot, OLD_SNAPSHOT_PATH.read_text())
            for cid, deck in old.decks.items():
                title = rt.parse_deck_title(deck)
                self.assertEqual((title["test_bit"], title["direction"]), (8, "rise"))
            for reference in (OLD_RECORD, f"records/{OLD_RECORD}.md",
                              f"[`records/{OLD_RECORD}.md`]({OLD_RECORD}.md)",
                              f"{OLD_RECORD} -- free text is ignored"):
                self.assertEqual(rt.load_predecessor(reference).record_id, OLD_RECORD)
            with self.assertRaises(ValueError):
                rt.load_predecessor("not-a-record-id")

    def test_a_tampered_input_is_refused_before_any_submission(self):
        with _PdkFixture(tempfile.mkdtemp()) as fx:
            rec = fx.root / "records" / f"{OLD_RECORD}.md"
            text = rec.read_text()
            snapshot = fx.root / "netlist-snapshots" / f"{OLD_RECORD}.spice"
            deck = fx.root / "corners" / OLD_RECORD / "tt_27c_1.80v.spice"

            rec.write_text("\n".join(l for l in text.splitlines() if "`ff_27c_1.80v` | 8" not in l) + "\n")
            with self.assertRaisesRegex(ValueError, "nine-corner OAT star"):
                rt.load_predecessor(OLD_RECORD)
            rec.write_text(text.replace(f"- **Record ID**: {OLD_RECORD}", "- **Record ID**: 20260101-000000-deadbee", 1))
            with self.assertRaisesRegex(ValueError, "differs from the requested predecessor"):
                rt.load_predecessor(OLD_RECORD)
            rec.write_text(text.replace("- tran window: 40 ns", "- tran window: 100 ns", 1))
            with self.assertRaisesRegex(ValueError, "window or step differs"):
                rt.load_predecessor(OLD_RECORD)
            rec.write_text(text)
            snapshot.write_text(snapshot.read_text() + "* edited\n")
            with self.assertRaisesRegex(ValueError, "recorded SHA-256"):
                rt.load_predecessor(OLD_RECORD)
            shutil.copyfile(OLD_SNAPSHOT_PATH, snapshot)
            deck.write_text(deck.read_text().replace("test_bit=8 direction=rise", "test_bit=4 direction=rise", 1))
            with self.assertRaisesRegex(ValueError, "MSB/rise representative"):
                rt.load_predecessor(OLD_RECORD)
            shutil.copyfile(OLD_DECKS_DIR / "tt_27c_1.80v.spice", deck)
            # another campaign's record (the DR-027 candidate study) is not a replayable predecessor
            shutil.copyfile(
                _FAMILY / "records" / "20261123-000415-d1ce38af.md",
                fx.root / "records" / "20261123-000415-d1ce38af.md",
            )
            with self.assertRaises(ValueError):
                rt.load_predecessor("20261123-000415-d1ce38af")
            self.assertEqual(rt.load_predecessor(OLD_RECORD).record_id, OLD_RECORD)


class TestGeneratorFaithfulness(unittest.TestCase):
    def test_the_generator_reproduces_the_committed_decks(self):
        with _PdkFixture(tempfile.mkdtemp()):
            archived_rows()

    def test_an_edited_committed_deck_fails_the_check(self):
        with _PdkFixture(tempfile.mkdtemp()) as fx:
            deck = fx.root / "corners" / OLD_RECORD / "fs_27c_1.80v.spice"
            deck.write_text(deck.read_text().replace("VAL=1.35 CROSS=1", "VAL=1.36 CROSS=1", 1))
            with self.assertRaisesRegex(ValueError, r"corners/.*/fs_27c_1\.80v\.spice"):
                archived_rows()


    def test_changed_unarchived_row_is_refused_before_allocation_or_submit(self):
        original = rt.build_transient

        def change_bit4(**kwargs):
            deck, analytics = original(**kwargs)
            if kwargs["test_bit"] == 4:
                deck = deck.replace("Xc_term VREFN TOP", "Xc_term VREFP TOP")
            return deck, analytics

        with (
            tempfile.TemporaryDirectory() as tmp,
            _PdkFixture(tmp),
            mock.patch.object(rt, "build_transient", side_effect=change_bit4),
            mock.patch.object(rt.toolchain, "preflight", return_value=None),
            mock.patch.object(rt.evidence, "new_record_id") as allocate,
            mock.patch.object(rt.klt_sim, "submit") as submit,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(rt.run_replay(OLD_RECORD), 1)
            self.assertIn("differs from its historical hash", err.getvalue())
            allocate.assert_not_called()
            submit.assert_not_called()

    def test_new_corners_records_pin_the_decks_they_ran(self):
        new_id = "20261228-000000-abc1234"
        measurements = dict(t_settle_50=1e-9, t_settle_90=2e-9, t_settle_99=3e-9, vtop_confirm=1.0)
        with (
            tempfile.TemporaryDirectory() as tmp,
            _PdkFixture(tmp) as fx,
            mock.patch.object(rt, "_run", return_value=measurements),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            points = rt.run_corners(fx.root, quiet=True)
            sha = rt.evidence.sha256_text(points[0]["netlist"])
            with provenance_fixture.fake_provenance(rt, fx.root, record_id=new_id, netlist_sha=sha):
                rt.write_corners_record(points)
            predecessor = rt.load_predecessor(new_id)
            self.assertEqual(len(rt.build_replay_rows(predecessor)), N_ROWS)
            field = "- Normalized deck set sha256: "
            self.assertIn(field + rt._LEGACY_DECK_SETS[OLD_RECORD], predecessor.text)
            path = fx.root / "records" / f"{new_id}.md"
            path.write_text(predecessor.text.replace(field + predecessor.deck_set_sha, field + "0" * 64))
            with self.assertRaisesRegex(ValueError, "differs from its historical hash"):
                rt.build_replay_rows(rt.load_predecessor(new_id))


class TestReplayRows(unittest.TestCase):
    """The parametrized body, its zipped parameter rows and the request."""

    def setUp(self):
        self._fx = _PdkFixture(tempfile.mkdtemp())
        self._fx.__enter__()
        self.rows = archived_rows()

    def tearDown(self):
        self._fx.__exit__()

    def test_six_rows_and_their_names(self):
        self.assertEqual(
            [(r.test_bit, r.direction) for r in self.rows],
            [(bit, d) for bit in rt.TEST_BITS for d in rt.DIRECTIONS],
        )
        self.assertEqual(rt.replay_row_tag(8, "rise"), "bit8_rise")

    def test_body_is_the_committed_circuit_with_parameters(self):
        row = self.rows[-1]  # bit 8 / rise
        for card in ("\n.lib ", "\n.temp ", "\n.control", "\n.tran", "\n.meas", "\n.end", ".volare"):
            self.assertNotIn(card, row.body)
        self.assertIn("\n.options num_threads=1\n", row.body)
        self.assertIn("\n.param vdd_val = 1.8\n.param vcm_val = 0.9\n.param th50_val = 1.35\n"
                      ".param th90_val = 1.71\n.param th99_val = 1.791\n", row.body)
        self.assertIn("\nVdd VDD 0 dc {vdd_val}\n", row.body)
        self.assertIn("\nVcm VCM 0 dc {vcm_val}\n", row.body)
        self.assertIn("\nVctrl_reset NCTRL_RESET 0 pwl(0 {vdd_val} 0.9n {vdd_val} 1.1n 0 40.0n 0)\n", row.body)
        self.assertIn("\nVsel_test SEL_TEST 0 pwl(0 {vdd_val} 0.9n {vdd_val} 1.1n 0.0 40.0n 0.0)\n", row.body)
        self.assertIn("\n.model SWMOD SW(Ron=1 Roff=1e12 Vt=0.9 Vh=0.05)\n", row.body)  # untouched
        fall = self.rows[-2]  # bit 8 / fall: SEL goes 0 -> vdd
        self.assertIn("\nVsel_test SEL_TEST 0 pwl(0 0.0 0.9n 0.0 1.1n {vdd_val} 40.0n {vdd_val})\n", fall.body)

    def test_parameter_rows_carry_the_committed_literals(self):
        row = self.rows[-1]
        self.assertEqual(list(row.params), list(rt.PARAM_ORDER))
        self.assertEqual(row.params["vdd_val"], [1.62, 1.8, 1.98])
        self.assertEqual(row.params["vcm_val"], [0.81, 0.9, 0.99])
        self.assertEqual(row.params["th99_val"], [1.6119, 1.791, 1.9701])
        # the %.8g rounding of the committed thresholds is carried, not re-derived
        bit0 = self.rows[0]
        self.assertEqual(bit0.params["th99_val"], [0.80686758, 0.89651953, 0.98617148])
        self.assertNotEqual(bit0.params["th99_val"][1], 0.9 - 0.99 * 1.8 / 512)

    def test_the_body_reproduces_every_generated_deck(self):
        for row in self.rows:
            lines = row.body.rstrip("\n").split("\n")
            circuit = lines[1 + max(i for i, line in enumerate(lines) if line.startswith(".param ")):]
            for supply in rt.replay_supplies():
                deck, _ = rt._row_deck(row.test_bit, row.direction, supply, "ss", 125.0)
                rendered = rt.render(circuit, rt.supply_literals(deck))
                self.assertEqual(rendered, rt.deck_circuit_lines(deck), (row.test_bit, row.direction, supply))
                for measurement in row.measurements:
                    self.assertIn(rt.render([measurement["spice"]], rt.supply_literals(deck))[0], deck.replace("\nmeas ", "\n.meas "))

    def test_supply_literals_are_the_printed_ones_and_round_trip(self):
        deck, _ = rt._row_deck(4, "fall", 1.62)
        literals = rt.supply_literals(deck)
        self.assertEqual(literals[rt.VDD_PARAM], "1.62")
        self.assertEqual(literals[rt.VCM_PARAM], "0.81")
        self.assertEqual(literals["th50_val"], f"{0.81 - 0.5 * 0.03125 * 1.62:.8g}")
        with self.assertRaises(ValueError):
            rt.supply_literals(deck.replace("Vcm VCM 0 dc 0.81", "Vcm VCM 0 dc", 1))

    def test_request_is_the_nine_point_star_with_zipped_parameters(self):
        row = self.rows[-1]
        request = rt.build_replay_request(row)
        self.assertEqual(request["netlist"], "bit8_rise.tb.spice")
        self.assertEqual(request["models"], rt.KLT_MODELS)
        self.assertEqual(request["corners"]["process"], ["ff", "fs", "sf", "ss", "tt"])
        self.assertEqual(request["corners"]["temperature_c"], [-40, 27.0, 125])
        self.assertEqual(request["corners"]["params"], row.params)
        self.assertEqual(len(request["exclude"]), 5 * 3 * 3 - 9)
        self.assertEqual(request["exclude"][0], {"process": "ff", "temperature_c": -40, "params": {"vdd_val": 1.62}})
        self.assertEqual(request["analysis"], {"kind": "tran", "args": "5.0p 40.0n"})
        self.assertEqual(
            [m["spice"] for m in request["measurements"]],
            [
                f".meas tran t_settle_50 TRIG AT=1.0n TARG V(TOP) VAL={{th50_val}} CROSS=1",
                f".meas tran t_settle_90 TRIG AT=1.0n TARG V(TOP) VAL={{th90_val}} CROSS=1",
                f".meas tran t_settle_99 TRIG AT=1.0n TARG V(TOP) VAL={{th99_val}} CROSS=1",
                ".meas tran vtop_confirm find v(TOP) at=39.0n",
            ],
        )
        self.assertEqual([m["unit"] for m in request["measurements"]], ["s", "s", "s", "V"])
        self.assertEqual(
            [m.get("on_unreached") for m in request["measurements"]],
            ["null", "null", "null", None],
        )
        self.assertEqual(request["options"]["timeout_s"], rt.KLT_TIMEOUT_S)
        self.assertEqual(request["options"]["save_vectors"], ["v(top)"])
        self.assertEqual(rt.replay_job_bound_s(9), 2820.0)
        self.assertLess(rt.replay_job_bound_s(9), rt.FLEET_MAX_JOB_S)


def _t99_ns(corner_id: str, bit: int, direction: str) -> float | None:
    """A synthetic worst-case reading per unit: bit 8 scales with the
    corner's supply, bit 4 is slower than bit 0; a bit-0 row never crosses at
    one corner to exercise the missing-row path."""
    if bit == 0 and corner_id == "ff_27c_1.80v":
        return None
    supply = float(corner_id.split("_")[2].rstrip("v"))
    if bit == 8:
        # the MSB/rise row is the worst at every corner, as in the predecessor
        return (24.0 if direction == "rise" else 20.0) / supply
    return 6.0 if bit == 4 else 3.0


def _corner(point: tuple[str, float, float, str], row: rt.ReplayRow, scratch: Path | None, index: int) -> dict:
    process, temp_c, supply_v, cid = point
    zipped = {name: values[rt.replay_supplies().index(supply_v)] for name, values in row.params.items()}
    measurements = []
    for name in rt.TRIG_TARG_NAMES + rt.MEASURE_NAMES:
        t99 = _t99_ns(cid, row.test_bit, row.direction)
        if name == rt.MEASURE_PREFIX_CONFIRM:
            value, unit = 1.791, "V"
        else:
            frac = int(name.rsplit("_", 1)[1]) / 100.0
            value = None if t99 is None else t99 * frac * 1e-9
            unit = "s"
        measurements.append({
            "name": name, "value": value, "unit": unit,
            "status": "pass" if value is not None else "fail", "margin": None,
        })
    slug = f"{process}_{temp_c:g}C_params_{index:032x}"
    if scratch is not None:
        (scratch / slug).mkdir(parents=True, exist_ok=True)
        (scratch / slug / "ngspice.log").write_text(f"** ngspice-47\n{slug}\n")
    return {
        "corner_id": f"{process}/params:vdd_val={supply_v:g}/{temp_c:g}C",
        "process": process, "temperature_c": temp_c, "params": zipped, "supply_v": {},
        "status": "pass" if all(m["value"] is not None for m in measurements) else "fail",
        "engine_exit_code": 0, "runtime_s": 3.1,
        "measurements": measurements,
        "artifacts": {"log": str(scratch / slug / "ngspice.log")} if scratch is not None else {},
        "diagnostics": [],
    }


def _fake_report(row: rt.ReplayRow, body: str, *, scratch: Path | None = None,
                 pdk: str | None = TARGET_PDK, digest: str | None = WORKER_DIGEST,
                 job_id: str | None = None) -> dict:
    """A one-job batch corner report in the shape `run_info()` and the
    decoder read, with each corner's log written under `scratch`."""
    worker_env: dict = {}
    if pdk:
        variant, _at, stamp = pdk.partition(" @ ")
        worker_env["pdk"] = {"variant": variant, "stamp_text": f"open_pdks {stamp}"}
    worker_env["simulator"] = {
        "version_banner": "** ngspice-47 : Circuit level simulation program",
        "binary_sha256": digest,
    }
    remote = {
        "job_id": job_id or f"klt-sim-{rt.replay_row_tag(row.test_bit, row.direction)}",
        "state": "done",
        "exit_code": "0",
        "instance_type": "m6i.4xlarge",
        "elapsed_seconds": 40,
        "runner_klt_version": "0.10.0",
        "client_klt_version": "0.10.14.dev",
        "runner_compatibility": "match",
        "worker_environment": worker_env,
    }
    corners = []
    for index, point in enumerate(oat_points()):
        corner = _corner(point, row, scratch, index)
        if scratch is None:
            corner["artifacts"] = {}
        corners.append(corner)
    return {
        "schema_version": 4,
        "status": "pass" if all(c["status"] == "pass" for c in corners) else "error",
        "corners": corners,
        "provenance": {
            "klt_version": "0.10.14.dev",
            "input": {"content_hash": "sha256:" + rt.evidence.sha256_text(body), "role": "netlist"},
        },
        "environment": {
            "backend": {"resolved": "batch"},
            "engine": "ngspice",
            "engine_host": "worker",
            "engine_build": {
                "binary_sha256": digest, "probe": "ok",
                "version_banner": worker_env["simulator"]["version_banner"],
            },
            "remote": remote,
        },
    }


def _fake_reports(**kwargs) -> dict[str, dict]:
    return {
        rt.replay_row_tag(row.test_bit, row.direction): _fake_report(row, row.body, **kwargs)
        for row in archived_rows()
    }


class TestDecodeReplayReport(unittest.TestCase):
    def setUp(self):
        self._fx = _PdkFixture(tempfile.mkdtemp())
        self._fx.__enter__()
        self.rows = archived_rows()
        self.reports = _fake_reports()

    def tearDown(self):
        self._fx.__exit__()

    def test_gives_the_corners_writer_point_shape(self):
        points = rt.decode_replay_points(self.rows, self.reports)
        self.assertEqual([p["corner_id"] for p in points], [p[3] for p in oat_points()])
        by_cid = {p["corner_id"]: p for p in points}
        p = by_cid["tt_27c_1.62v"]
        self.assertEqual((p["worst_bit"], p["worst_direction"]), (8, "rise"))
        self.assertAlmostEqual(p["worst_t_settle_99_ns"], 24.0 / 1.62 * 0.99, places=9)
        self.assertTrue(p["complete"])
        self.assertEqual(len(p["rows"]), 6)
        self.assertEqual(p["n_valid"], 6)
        self.assertEqual(p["missing_rows"], [])
        self.assertEqual(p["corner"], "tt")
        self.assertEqual(p["netlist"], self.rows[-1].body)
        row = next(r for r in p["rows"] if r["test_bit"] == 8 and r["direction"] == "rise")
        self.assertIn("v_top_final_ideal", row)
        self.assertIsNotNone(row["confirm_err_mv"])

    def test_a_missing_crossing_is_a_missing_row_not_a_failure(self):
        points = rt.decode_replay_points(self.rows, self.reports)
        p = next(p for p in points if p["corner_id"] == "ff_27c_1.80v")
        self.assertEqual(p["missing_rows"], [(0, "fall"), (0, "rise")])
        self.assertEqual(p["n_valid"], 4)
        self.assertTrue(p["complete"])  # the MSB rows crossed

    def test_an_msb_row_without_a_crossing_is_incomplete(self):
        report = self.reports["bit8_fall"]
        for corner in report["corners"]:
            if corner["process"] == "ss" and corner["temperature_c"] == 27.0 and corner["supply_v"] == {}:
                corner["measurements"][2]["value"] = None
        points = rt.decode_replay_points(self.rows, self.reports)
        p = next(p for p in points if p["corner_id"] == "ss_27c_1.80v")
        self.assertFalse(p["complete"])
        self.assertIn((8, "fall"), p["missing_rows"])
        self.assertEqual(p["worst_bit"], 8)

    def test_refuses_a_mismatched_or_tampered_report(self):
        row = self.rows[0]
        with self.assertRaisesRegex(ValueError, "error envelope"):
            rt.decode_replay_report({"error": {"code": "batch_no_capacity"}}, row)
        missing = json.loads(json.dumps(self.reports["bit0_fall"]))
        missing["corners"].pop()
        with self.assertRaisesRegex(ValueError, r"missing: \['tt_27c_1\.98v'\]"):
            rt.decode_replay_report(missing, row)
        echoed = json.loads(json.dumps(self.reports["bit0_fall"]))
        echoed["corners"][0]["params"]["th99_val"] = 0.5
        with self.assertRaisesRegex(ValueError, "not the committed literals"):
            rt.decode_replay_report(echoed, row)
        silent = json.loads(json.dumps(self.reports["bit0_fall"]))
        silent["corners"][0]["params"].pop("vdd_val")
        with self.assertRaisesRegex(ValueError, r"echoes no vdd_val"):
            rt.decode_replay_report(silent, row)


class TestShortfalls(unittest.TestCase):
    def setUp(self):
        self._fx = _PdkFixture(tempfile.mkdtemp())
        self._fx.__enter__()
        self.rows = archived_rows()

    def tearDown(self):
        self._fx.__exit__()

    def _points(self, reports):
        return rt.decode_replay_points(self.rows, reports)

    def test_name_the_unmet_conditions(self):
        reports = _fake_reports(pdk="sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b")
        problems = rt.supersession_shortfalls(reports, self._points(reports))
        self.assertEqual(len(problems), N_ROWS)
        self.assertTrue(all("executing-worker PDK" in p for p in problems))
        self.assertEqual(problems[0], "bit0_fall: executing-worker PDK is not `" + TARGET_PDK + "` (seen: ['sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b'])")

        reports = _fake_reports(digest=None)
        reports["bit8_rise"]["environment"]["engine_build"]["binary_sha256"] = WORKER_DIGEST
        problems = rt.supersession_shortfalls(reports, self._points(reports))
        self.assertEqual(len(problems), N_ROWS)
        self.assertIn("worker capture has no binary_sha256", problems[-1])

        reports = _fake_reports()
        reports["bit8_rise"]["environment"]["engine_build"]["binary_sha256"] = "c" * 64
        reports["bit8_rise"]["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = "c" * 64
        problems = rt.supersession_shortfalls(reports, self._points(reports))
        self.assertEqual(problems, ["the jobs ran different worker ngspice binaries: `" + WORKER_DIGEST + "`, `" + "c" * 64 + "`"])

        reports = _fake_reports()
        other_banner = "** ngspice-46 : Circuit level simulation program"
        reports["bit8_rise"]["environment"]["remote"]["worker_environment"]["simulator"]["version_banner"] = other_banner
        reports["bit8_rise"]["environment"]["engine_build"]["version_banner"] = other_banner
        problems = rt.supersession_shortfalls(reports, self._points(reports))
        self.assertEqual(problems, ["the jobs ran different ngspice versions: ngspice-46, ngspice-47"])

        reports = _fake_reports()
        for corner in reports["bit4_fall"]["corners"][:1]:
            corner["measurements"][3]["value"] = None  # no fixed-time read: the transient never finished
            corner["status"] = "timeout"
        problems = rt.supersession_shortfalls(reports, self._points(reports))
        self.assertEqual(len(problems), 1)
        self.assertIn("1 unit(s) produced no fixed-time read", problems[0])
        self.assertIn("tt_27c_1.80v bit4_fall", problems[0])

        self.assertEqual(rt.supersession_shortfalls(_fake_reports(), self._points(_fake_reports())), [])

    def test_worker_digest_line_never_fills_in_a_host_digest(self):
        reports = _fake_reports()
        infos = rt.replay_infos(reports)
        self.assertEqual(
            rt.worker_digest_line(infos),
            f"executing ngspice binary sha256 (worker, the same on all 6 jobs): `{WORKER_DIGEST}`",
        )
        reports["bit8_rise"]["environment"]["engine_build"] = {"binary_sha256": None, "reason": "runner_predates_digest"}
        line = rt.worker_digest_line(rt.replay_infos(reports))
        self.assertIn("NOT REPORTED", line)
        self.assertIn("runner_predates_digest", line)
        # a digest reported for a LOCAL engine is not a worker digest
        reports = _fake_reports()
        reports["bit8_rise"]["environment"]["engine_host"] = "local"
        self.assertIn("NOT REPORTED", rt.worker_digest_line(rt.replay_infos(reports)))
        reports = _fake_reports()
        reports["bit8_rise"]["environment"]["engine_build"]["binary_sha256"] = "c" * 64
        reports["bit8_rise"]["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = "c" * 64
        self.assertIn("MIXED", rt.worker_digest_line(rt.replay_infos(reports)))


def identical_points(old: rt.CornersPredecessor) -> list[dict]:
    """New points whose every reading is the predecessor's printed value and
    whose missing rows are the predecessor's, graded through the shared
    `corner_point()` rule -- the baseline for the comparison tests."""
    measured = rt.decode_replay_points(rt.build_replay_rows(old), _fake_reports())
    points = []
    for p in measured:
        o = old.table[p["corner_id"]]
        for r in p["rows"]:
            key = (r["test_bit"], r["direction"])
            missing = f"bit{r['test_bit']}/{r['direction']}" in o["missing"]
            r["t_settle_99_ns"] = None if missing else (
                o["worst_t_ns"] if key == (o["worst_bit"], o["worst_direction"])
                else o["worst_t_ns"] * 0.5
            )
        points.append(rt.corner_point(p["corner"], p["temp_c"], p["supply_v"], p["corner_id"], p["rows"]))
    return points


class TestComparison(unittest.TestCase):
    def setUp(self):
        self._fx = _PdkFixture(tempfile.mkdtemp())
        self._fx.__enter__()
        self.old = rt.load_predecessor(OLD_RECORD)

    def tearDown(self):
        self._fx.__exit__()

    def test_identical_readings_render_zero_deltas_and_full_agreement(self):
        text = "\n".join(rt.comparison_lines(self.old, identical_points(self.old)))
        self.assertIn(f"## Comparison with the superseded record (`{OLD_RECORD}`, issue #811)", text)
        corner_rows = [line for line in text.splitlines() if line.startswith("| `") and line.endswith("| yes |")]
        self.assertEqual(len(corner_rows), 9)
        self.assertTrue(all("| +0.00000 |" in line for line in corner_rows), corner_rows[0])
        self.assertIn("9/9 corner points produced the MSB (bit 8) 99% crossing in both directions here; 9/9 there", text)
        self.assertIn("9/9 compared corners unchanged at the 0.00001 ns printed resolution", text)
        self.assertNotIn("resolved differences", text)
        self.assertIn("**Binding corner**: `tt_27c_1.62v` there, `tt_27c_1.62v` here -- the same corners", text)
        self.assertIn("9/9 compared corners name the same worst row in both records", text)
        self.assertIn("9/9 corners report the same count and the same missing-row set in both records", text)
        self.assertIn("9/9 compared corners read the same side of it in both records", text)
        # the comparison threshold is stated and explained, and the campaign is informational
        self.assertIn("This campaign has no ratified pass/fail threshold", text)
        self.assertIn("The comparison tolerance is 0.00001 ns, the predecessor's printed resolution", text)
        self.assertIn("it is not a pass or fail, and no spec line is read against it", text)
        # the headline rows carry record IDs, metric, units, old, new, delta and the tolerance
        self.assertIn(
            f"| `{OLD_RECORD}` -> this record | worst-case t_settle_99% at the binding corner (`tt_27c_1.62v`) | ns | "
            "13.24660 | 13.24660 | +0.00000 | 0.00001 ns (the predecessor's printed resolution; informational) |",
            text,
        )
        self.assertEqual(text.count("| record IDs | metric | units |"), 1)

    def test_changed_readings_are_named(self):
        points = identical_points(self.old)
        by = {p["corner_id"]: p for p in points}
        by["tt_27c_1.62v"].update(worst_t_settle_99_ns=13.5, worst_bit=8, worst_direction="fall")
        by["tt_27c_1.98v"].update(worst_t_settle_99_ns=90.0)  # past the DRAFT budget
        by["ss_27c_1.80v"].update(missing_rows=[(0, "fall")], n_valid=5)
        text = "\n".join(rt.comparison_lines(self.old, points))
        self.assertIn("`tt_27c_1.62v` 13.24660 -> 13.50000 ns (+0.25340 ns)", text)
        self.assertIn("`tt_27c_1.98v` 10.31380 -> 90.00000 ns (+79.68620 ns)", text)
        self.assertIn("7/9 compared corners unchanged at the 0.00001 ns printed resolution", text)
        self.assertIn("| `tt_27c_1.62v` | 8/rise | 8/fall | 13.24660 | 13.50000 | +0.25340 | 6/6 | 6/6 | yes | yes | no |", text)
        self.assertIn("| `tt_27c_1.98v` | 8/rise | 8/rise | 10.31380 | 90.00000 | +79.68620 | 4/6 | 4/6 | yes | no | no |", text)
        self.assertIn("differing: `ss_27c_1.80v` (6/6, --) -> (5/6, bit0/fall)", text)
        self.assertIn("8/9 compared corners name the same worst row in both records", text)
        self.assertIn("8/9 compared corners read the same side of it in both records", text)
        self.assertIn("(old at `tt_27c_1.62v`, new at `tt_27c_1.98v`)", text)


def _fake_submit(seen: dict, after_fresh=None, scratch_holder: dict | None = None):
    """A stand-in for `klt_sim.submit()`: read the staged body, write each
    corner's log under the scratch outdir, and return the corner report a
    real batch run reports for that row -- then let `after_fresh` tamper with
    it (a lost unit, a missing digest, a sibling published meanwhile)."""
    rows = {rt.replay_row_tag(row.test_bit, row.direction): row for row in archived_rows()}

    def submit(request_path, outdir, **kwargs):
        tag = Path(request_path).name.removesuffix(".request.json")
        body = (Path(request_path).parent / f"{tag}.tb.spice").read_text()
        seen.setdefault("submits", []).append({
            "tag": tag, "kwargs": kwargs,
            "request": json.loads(Path(request_path).read_text()),
            "body_is_row_body": body == rows[tag].body,
        })
        out = Path(outdir)
        out.mkdir(parents=True)
        report = _fake_report(rows[tag], body, scratch=out, job_id=f"klt-sim-{tag}")
        if after_fresh is not None:
            after_fresh(report, tag)
        Path(kwargs["report_path"]).write_text(json.dumps(report))
        return report
    return submit


def _no_worker_digest(report: dict, _tag: str) -> None:
    report["environment"]["engine_build"] = {"binary_sha256": None, "reason": "synthetic"}
    report["environment"]["remote"]["worker_environment"]["simulator"]["binary_sha256"] = None


def _lose_fixed_time_read(report: dict, _tag: str) -> None:
    report["corners"][0]["measurements"][3]["value"] = None
    report["corners"][0]["status"] = "timeout"


def _wrong_input_hash(report: dict, _tag: str) -> None:
    report["provenance"]["input"]["content_hash"] = "sha256:" + "f" * 64


SUCCESSOR = "20261228-000000-beefcafe"


class TestReplayWriter(unittest.TestCase):
    """The real `--replay --supersedes <id>` path with preflight, provenance
    and the `klt sim` submit stubbed, against a copy of the committed October
    set."""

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
                provenance_fixture.fake_provenance(rt, fx.root), \
                mock.patch.object(rt.evidence, "new_record_id", return_value=record_id), \
                mock.patch.object(rt.toolchain, "preflight", return_value=None), \
                mock.patch.object(rt.klt_sim, "submit", side_effect=_fake_submit(seen, after_fresh)) as submitted, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            if successor_before:
                (fx.root / "records" / f"{SUCCESSOR}.md").write_text(
                    f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
                )
            rc = rt.run_replay(OLD_RECORD, **kwargs)
            rec = fx.root / "records" / f"{record_id}.md"
            evidence = fx.root / "corners" / record_id
            self.state = {
                "record": rec.read_text() if rec.is_file() else "",
                "latest": (fx.root / "records" / "LATEST").read_text()
                if (fx.root / "records" / "LATEST").is_file() else None,
                "snapshot": (fx.root / "netlist-snapshots" / f"{record_id}.spice").read_text()
                if (fx.root / "netlist-snapshots" / f"{record_id}.spice").is_file() else None,
                "reports": sorted(p.name for p in evidence.glob("*.report.json")) if evidence.is_dir() else [],
                "requests": sorted(p.name for p in (evidence / "requests").iterdir()) if (evidence / "requests").is_dir() else [],
                "logs": sorted(str(p.relative_to(evidence)) for p in evidence.glob("logs/*/*.ngspice.log")) if evidence.is_dir() else [],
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
        self.assertIn(f"- **Supersedes**: {OLD_RECORD}", record)
        self.assertIn("- **Overall**: PASS (9/9", record)
        self.assertIn("## `klt sim` runs\n", record)
        self.assertEqual(record.count("| `klt-sim-bit"), N_ROWS)
        self.assertIn("| `bit8_rise` | `klt-sim-bit8_rise` | `done` | 0 | `m6i.4xlarge` | 40 | `0.10.0` | `0.10.14.dev` | `match` |", record)
        self.assertIn(f"PDK: {TARGET_PDK}\n", record)
        self.assertIn("- ngspice: ngspice-47\n", record)
        self.assertIn("- PDK / ngspice above: as run by the executing worker", record)
        self.assertIn(f"executing ngspice binary sha256 (worker, the same on all 6 jobs): `{WORKER_DIGEST}`", record)
        self.assertIn(f"`{TARGET_PDK}` here, on every job.", record)
        self.assertIn("Here: `ngspice-47`, executing ngspice binary sha256", record)
        self.assertIn("Here the same 54 decks are 6 `klt sim` corner requests on the batch fleet (one per (test_bit, direction) row, nine units each), 54 units in all.", record)
        self.assertIn("- klt (client): 0.10.14.dev", record)
        self.assertIn("- klt (fleet runner): 0.10.0", record)
        self.assertIn("Written by `sim/cdac-bit-trial-settling/run_bit_trial_settling.py --replay`", record)
        self.assertIn(f"DUT netlist sha256: `{provenance_fixture.NETLIST_SHA}`", record)
        self.assertIn("## Deck differences from the predecessor's committed decks", record)
        self.assertIn("Supply-derived literals as parameters", record)
        self.assertIn("## Comparison with the superseded record", record)
        self.assertIn("### Differences from the superseded record that bear on the comparison", record)
        self.assertIn("sky130A @ c6d73a35f524070e85faff4a6a9eef49553ebc2b there", record)
        self.assertIn("ngspice-46 there (no binary digest recorded)", record)
        self.assertIn("**Uncontrolled difference.**", record)
        self.assertEqual(record.count("\n## Environment\n"), 1)
        # the other mechanisms' status is not this campaign's observation
        self.assertIn("It does not re-measure the comparator decision delay", record)
        # the predecessor's causal explanation of its missing rows is not re-asserted
        self.assertNotIn("charge-injection/subthreshold-leakage", record)
        self.assertIn("this replay does not re-establish that explanation", record)
        self.assertIn("bit 0/fall at `ff_27c_1.80v`; bit 0/rise at `ff_27c_1.80v`", record)
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["reports"], sorted(f"bit{b}_{d}.report.json" for b in (0, 4, 8) for d in ("fall", "rise")))
        self.assertEqual(len(self.state["requests"]), 2 * N_ROWS)
        self.assertEqual(len(self.state["logs"]), N_DECKS)
        self.assertEqual(self.state["submissions"], N_ROWS)
        seen = self.state["seen"]["submits"]
        self.assertTrue(all(s["body_is_row_body"] for s in seen))
        self.assertTrue(all(s["kwargs"]["backend"] == "batch" for s in seen))
        self.assertTrue(all(s["kwargs"]["capacity_wait_s"] == rt.klt_sim.DEFAULT_CAPACITY_WAIT_S for s in seen))
        self.assertEqual([s["tag"] for s in seen], [f"bit{b}_{d}" for b in (0, 4, 8) for d in ("fall", "rise")])
        self.assertEqual(seen[-1]["request"]["netlist"], "bit8_rise.tb.spice")

    def test_the_record_stays_readable_by_the_plot_and_report_gates(self):
        record, rc = self._run()
        self.assertEqual(rc, 0)
        root = Path(self._tmp)
        rel = f"records/{provenance_fixture.RECORD_ID}.md"
        path = root / rel
        with mock.patch.object(plots, "REPO_ROOT", root):
            data = plots.load_bit_trial_settling(rel)
        self.assertEqual(sorted(p["corner"] for p in data["points"]), sorted(p[3] for p in oat_points()))
        self.assertEqual(data["budget_ns"], 83.333)
        tt = next(p for p in data["points"] if p["corner"] == "tt_27c_1.62v")
        self.assertEqual(tt["bit"], "8")
        self.assertEqual(tt["t_settle_ns"], 14.66667)  # 24/1.62 x 0.99, the row's 99% reading
        self.assertEqual(tt["margin"], round(83.333 / 14.66667, 1))
        text = path.read_text()
        self.assertEqual(generate.extract_field(text, "Record ID"), provenance_fixture.RECORD_ID)
        self.assertTrue(generate.extract_field(text, "Overall").startswith("PASS (9/9"))
        self.assertEqual(generate.extract_field(text, "Supersedes"), OLD_RECORD)
        self.assertEqual(
            generate.extract_field(text, "Corner matrix run"),
            generate.extract_field(OLD_RECORD_PATH.read_text(), "Corner matrix run"),
        )

    def test_dry_run_stages_the_requests_and_submits_nothing(self):
        record, rc = self._run(dry_run=True)
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(record, "")
        self.assertEqual(sorted(self.state["stage"]), sorted(
            f"bit{b}_{d}.{ext}" for b in (0, 4, 8) for d in ("fall", "rise") for ext in ("tb.spice", "request.json")
        ))
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md"])

    def test_a_retry_after_publication_submits_nothing(self):
        _record, rc = self._run(successor_before=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(self.state["records"], [f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"])

    def test_a_successor_published_during_the_jobs_wins(self):
        def publish_elsewhere(report: dict, tag: str) -> None:
            if tag == "bit4_fall":
                (Path(self._tmp) / "records" / f"{SUCCESSOR}.md").write_text(
                    f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
                )
        _record, rc = self._run(after_fresh=publish_elsewhere)
        self.assertEqual(rc, 1)
        self.assertEqual(record_state(self.state), (False, False, None))
        self.assertEqual(self.state["submissions"], N_ROWS)
        self.assertIn(f"{SUCCESSOR}.md", self.state["records"])

    def test_colliding_replay_cannot_delete_the_winning_snapshot(self):
        def collide(_report, tag):
            if tag == "bit0_fall":
                snapshot = Path(self._tmp) / "netlist-snapshots" / f"{provenance_fixture.RECORD_ID}.spice"
                self.assertFalse(snapshot.exists())  # still private while the first job is in flight
                self.assertEqual(rt.run_replay(OLD_RECORD), 1)
                self.assertFalse(snapshot.exists())

        _, rc = self._run(after_fresh=collide)
        self.assertEqual(rc, 0, self.state["stderr"])
        self.assertEqual(self.state["submissions"], N_ROWS)
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")

    def test_failed_latest_replacement_rolls_back_and_allows_retry(self):
        records = Path(self._tmp) / "records"
        records.mkdir()
        latest = records / "LATEST"
        latest.write_text(f"{OLD_RECORD}.md\n")
        with mock.patch.object(Path, "replace", side_effect=OSError("pointer write failed")):
            _, rc = self._run()
        self.assertEqual(rc, 1)
        self.assertIn("pointer write failed", self.state["stderr"])
        self.assertEqual(record_state(self.state), (False, False, f"{OLD_RECORD}.md\n"))
        self.assertEqual(len(self.state["reports"]), N_ROWS)
        _, rc = self._run(record_id=SUCCESSOR)
        self.assertEqual(rc, 0, self.state["stderr"])
        self.assertEqual(self.state["latest"], f"{SUCCESSOR}.md\n")
        self.assertEqual(self.state["snapshot"], OLD_SNAPSHOT_PATH.read_text())

    def test_occupied_evidence_is_preserved_before_submission(self):
        record_id = provenance_fixture.RECORD_ID
        paths = (("netlist-snapshots", f"{record_id}.spice"), ("records", f"{record_id}.md"),
                 ("corners", f"{record_id}/note"))
        for folder, filename in paths:
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as self._tmp:
                occupied = Path(self._tmp) / folder / filename
                occupied.parent.mkdir(parents=True)
                occupied.write_text("existing evidence\n")
                _, rc = self._run()
                self.assertEqual(rc, 1)
                self.assertEqual(self.state["submissions"], 0)
                self.assertEqual(occupied.read_text(), "existing evidence\n")

    def test_conflicting_or_absent_units_and_measurements_cannot_publish(self):
        def duplicate_corner(report):
            duplicate = copy.deepcopy(report["corners"][0])
            duplicate["measurements"][2]["value"] = 26e-9
            report["corners"].append(duplicate)

        def duplicate_measurement(report):
            measurements = report["corners"][0]["measurements"]
            measurements.append({**measurements[2], "value": 26e-9})

        def omit_crossings(report):
            for corner in report["corners"]:
                del corner["measurements"][:2]

        cases = (
            ("duplicate corner", duplicate_corner),
            ("duplicate measurement", duplicate_measurement),
            ("missing measurements: t_settle_50, t_settle_90", omit_crossings),
            ("unrequested corner coordinates", lambda r: r["corners"][0].update(temperature_c=27.000001)),
            ("has no value field", lambda r: r["corners"][0]["measurements"][0].pop("value")),
            ("invalid value", lambda r: r["corners"][0]["measurements"][0].update(value=True)),
            ("invalid corner unit", lambda r: r["corners"].append("bad unit")),
            ("transient engine exit", lambda r: r["corners"][0].update(engine_exit_code=4)),
        )
        for reason, mutate in cases:
            self._assert_report_refused(mutate, reason)

    def _assert_report_refused(self, mutate, reason):
        def alter(report, tag):
            if tag == "bit8_rise":
                mutate(report)

        with self.subTest(reason=reason), tempfile.TemporaryDirectory() as self._tmp:
            _, rc = self._run(after_fresh=alter)
            self.assertEqual(rc, 1)
            self.assertIn(reason, self.state["stderr"])
            self.assertEqual(record_state(self.state), (False, False, None))

    def test_incomplete_job_or_inconsistent_worker_provenance_cannot_publish(self):
        cases = (
            ("reported state failed, exit 4", lambda e: e["remote"].update(state="failed", exit_code=4)),
            ("unsharded batch job with a job_id", lambda e: e["remote"].pop("job_id")),
            ("already used by bit0_fall", lambda e: e["remote"].update(job_id="klt-sim-bit0_fall")),
            ("missing runner_klt_version", lambda e: e["remote"].pop("runner_klt_version")),
            ("missing client_klt_version", lambda e: e["remote"].update(client_klt_version="unknown")),
            ("expected batch backend", lambda e: e["backend"].update(resolved="local")),
            ("expected batch backend", lambda e: e.update(backend={"requested": "batch"})),
            ("engine_build digest differs", lambda e: e["remote"]["worker_environment"]["simulator"].update(
                binary_sha256="f" * 64)),
            ("invalid batch environment", lambda e: e["remote"].update(worker_environment=["invalid"])),
            ("engine_build identifies ngspice-42", lambda e: e["engine_build"].update(version_banner="** ngspice-42")),
            ("both identify the executing ngspice", lambda e: e["engine_build"].pop("version_banner")),
        )
        for reason, mutate in cases:
            self._assert_report_refused(lambda r: mutate(r["environment"]), reason)

    def test_a_longer_capacity_wait_is_passed_through_and_a_short_one_refused(self):
        _record, rc = self._run(capacity_wait_s=1200.0)
        self.assertEqual(rc, 0)
        self.assertTrue(all(s["kwargs"]["capacity_wait_s"] == 1200.0 for s in self.state["seen"]["submits"]))
        for bad in (0.0, 599.0, float("nan")):
            self._tmp = tempfile.mkdtemp()
            _record, rc = self._run(capacity_wait_s=bad)
            self.assertEqual(rc, 1)
            self.assertEqual(self.state["submissions"], 0)
        self._tmp = tempfile.mkdtemp()
        _record, rc = self._run(backend="local")
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 0)

    def test_a_missing_or_mixed_digest_or_an_unfinished_unit_publishes_nothing(self):
        for hook, submissions in ((_no_worker_digest, N_ROWS), (_lose_fixed_time_read, N_ROWS)):
            self._tmp = tempfile.mkdtemp()
            _record, rc = self._run(after_fresh=hook)
            self.assertEqual(rc, 1)
            self.assertEqual(record_state(self.state), (False, False, None))
            # the run's artifacts are kept for the PR, the withheld id's snapshot is not
            self.assertEqual(len(self.state["reports"]), N_ROWS)
            self.assertEqual(len(self.state["logs"]), N_DECKS)
            self.assertEqual(self.state["submissions"], submissions)

    def test_an_input_hash_mismatch_is_not_graded(self):
        self._tmp = tempfile.mkdtemp()
        _record, rc = self._run(after_fresh=_wrong_input_hash)
        self.assertEqual(rc, 1)
        self.assertEqual(record_state(self.state), (False, False, None))
        self.assertEqual(self.state["submissions"], 1)  # stopped at the first report

    def test_cli_requires_supersedes_for_the_replay(self):
        for argv in (["--replay"], ["--replay", "--supersedes", OLD_RECORD, "--dr027-candidate"]):
            with mock.patch.object(sys, "argv", ["run_bit_trial_settling.py", *argv]), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit):
                    rt.main()
            self.assertIn("error:", err.getvalue())


class TestSettlingDiagnostic(unittest.TestCase):
    record_id = "20261228-042707-988d7651"
    evidence = _FAMILY / "diagnostics" / record_id

    def test_archived_legs_reproduce_the_record_without_a_pdk(self):
        record = (_FAMILY / "records" / f"{self.record_id}.md").read_text()
        table = record.split("| leg |", 1)[1].split("\n\n", 1)[0]
        output = subprocess.check_output(
            [sys.executable, self.evidence / "summarize.py"], text=True
        )
        self.assertEqual(output.split("\n\n", 1)[0], "| leg |" + table)

    def test_replay_and_single_unit_probe_have_distinct_worker_init(self):
        replay = _FAMILY / "corners" / "20261228-034633-3bb89eb7"
        report = json.loads((replay / "bit8_rise.report.json").read_text())
        worker = report["environment"]["remote"]["worker_environment"]
        self.assertEqual(worker["ngspice_init"]["lines"], ["set num_threads=1"])
        probe = self.evidence / "ff_27c_1.80v.B1_klt-batch-no-init.summary.json"
        summary = json.loads(probe.read_text())
        self.assertEqual(summary["remote"]["worker_environment"]["ngspice_init"]["source"], "none")
        corner = next(
            c for c in report["corners"]
            if c["process"] == "ff" and c["params"]["vdd_val"] == 1.8
        )
        t99 = next(m["value"] for m in corner["measurements"] if m["name"] == "t_settle_99")
        self.assertEqual(t99, summary["values_s"]["t_settle_99"])


def record_state(state: dict) -> tuple[bool, bool, str | None]:
    return (bool(state["record"]), state["snapshot"] is not None, state["latest"])


if __name__ == "__main__":
    unittest.main()
