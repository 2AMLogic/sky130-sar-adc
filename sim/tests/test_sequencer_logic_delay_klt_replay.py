"""PDK-free unit tests for the `--klt-corners` replay mode of
sim/sequencer-logic-delay/run_sequencer_logic_delay.py (issue #811).

Everything here runs without ngspice, without a PDK, without `klt` and
without network: the committed-deck parser against synthetic decks, the
`.meas` card checks, the request shape (the nine-point OAT star on the
`corners.params` supply axis, the committed cards with the threshold
re-spelled), the report decoder, the comparison table, the supersession
shortfalls, and the real `--klt-corners --supersedes <id>` writer with the
toolchain preflight and the `klt sim` submit stubbed. The superseded record,
its snapshot and its nine committed decks are this campaign's real committed
September set, copied into a fixture experiment dir.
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
    "run_sequencer_logic_delay", SIM_DIR / "sequencer-logic-delay" / "run_sequencer_logic_delay.py"
)
rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rt)

import provenance_fixture  # noqa: E402

OLD_RECORD = "20260906-230516-0904419"
_OLD_FAMILY = SIM_DIR / "sequencer-logic-delay"
OLD_RECORD_PATH = _OLD_FAMILY / "records" / f"{OLD_RECORD}.md"
OLD_SNAPSHOT_PATH = _OLD_FAMILY / "netlist-snapshots" / f"{OLD_RECORD}.spice"
OLD_DECKS_DIR = _OLD_FAMILY / "corners" / OLD_RECORD

TARGET_PDK = "sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
WORKER_DIGEST = "b" * 64


def oat_grid() -> list[tuple[str, float, float]]:
    return rt.corners_mod.ratified_oat_grid(
        rt.VDD, rt.SUPPLY_TOLERANCE, rt.PROCESS_CORNERS, rt.TEMPS_C
    )


def synthetic_deck(corner: str = "tt", temp: float = 27.0, vdd: float = 1.8) -> str:
    """A deck in the committed per-corner shape, built by the campaign's own
    `build_transient()` around a stub DUT and a synthetic PDK info."""
    with tempfile.TemporaryDirectory() as td:
        variant_dir = Path(td) / "sky130A"
        stdcell = variant_dir / "libs.ref" / "sky130_fd_sc_hd" / "spice" / "sky130_fd_sc_hd.spice"
        stdcell.parent.mkdir(parents=True)
        stdcell.write_text("")
        info = rt.pdk.PdkInfo(
            root=Path(td), variant="sky130A", variant_dir=variant_dir,
            ngspice_lib=variant_dir / "libs.tech" / "ngspice" / "sky130.lib.spice",
            open_pdks_commit_expected="synthetic", found=True,
        )
        with mock.patch.object(rt.pdk, "resolve", return_value=info):
            deck, _edges = rt.build_transient(
                "STUB_DUT_LINE\nx1 a b sky130_fd_sc_hd__inv_1\n.end\n", corner=corner, temp_c=temp, vdd=vdd
    )
    return deck


def committed_meas() -> list[tuple]:
    """The 11 parsed `.meas` cards of a synthetic committed deck."""
    return rt.parse_committed_deck(synthetic_deck())["meas"]


def _fake_report(
    corners: list[dict], *, pdk: str | None = TARGET_PDK, digest: str | None = WORKER_DIGEST
) -> dict:
    """A one-job batch report in the shape `klt_sim.run_info()` reads."""
    worker_env: dict = {}
    if pdk:
        variant, _at, stamp = pdk.partition(" @ ")
        worker_env["pdk"] = {"variant": variant, "stamp_text": f"open_pdks {stamp}"}
    worker_env["simulator"] = {
        "version_banner": "** ngspice-47 : Circuit level simulation program",
        "binary_sha256": digest,
    }
    remote = {
        "job_id": "klt-sim-test",
        "state": "done",
        "exit_code": "0",
        "instance_type": "m6i.4xlarge",
        "elapsed_seconds": 90,
        "runner_klt_version": "0.10.0",
        "client_klt_version": "0.10.11.dev",
        "runner_compatibility": "match",
        "worker_environment": worker_env,
    }
    return {
        "status": "pass" if all(c.get("status") == "pass" for c in corners) else "fail",
        "corners": corners,
        "environment": {
            "backend": {"resolved": "batch"},
            "engine_host": "worker",
            "engine_build": {"binary_sha256": digest},
            "remote": remote,
        },
        "provenance": {"klt_version": "0.10.11.dev", "input": {"content_hash": "sha256:x"}},
    }


def _corner(
    point: tuple[str, float, float], delay_s: float = 3.12274e-10,
    worst_phase: str = "b9", **overrides
) -> dict:
    """One reported corner whose slowest phase is `worst_phase` at `delay_s`
    (every other phase reads 90 % of it)."""
    proc, temp, vdd = point
    corner = {
        "corner_id": f"{proc}/params:vdd_val={vdd}/{temp:g}C",
        "process": proc,
        "temperature_c": temp,
        "params": {"vdd_val": vdd},
        "status": "pass",
        "measurements": [
            {"name": name, "value": delay_s if name == f"delay_{worst_phase}" else delay_s * 0.9,
             "unit": "s", "status": "pass"}
            for name in rt.MEASURE_NAMES
        ],
        "artifacts": {},
    }
    corner.update(overrides)
    return corner


def _nine_corners(**overrides) -> list[dict]:
    return [_corner(point, **overrides) for point in oat_grid()]


class TestCommittedDeckParser(unittest.TestCase):
    def test_splits_a_committed_deck_into_request_pieces(self):
        d = rt.parse_committed_deck(synthetic_deck("ss", 125.0, 1.62))
        self.assertEqual((d["process"], d["temp_c"], d["supply_v"]), ("ss", 125.0, 1.62))
        self.assertEqual(d["tran_args"], f"{rt.TRAN_STEP_NS}n {rt.TRAN_STOP_NS}n")
        self.assertEqual(len(d["meas"]), len(rt.PHASE_NODES))
        self.assertIn("STUB_DUT_LINE", d["body"])
        self.assertIn("VCLK CLK 0 PULSE", d["body"])
        self.assertNotIn(".lib", d["body"])
        self.assertTrue(d["body"].endswith("VCOMP COMP_OUT 0 DC 0\n\n"))

    def test_the_literal_threshold_is_the_supply_half(self):
        for vdd, literal in ((1.62, "0.81"), (1.8, "0.9"), (1.98, "0.99")):
            d = rt.parse_committed_deck(synthetic_deck(vdd=vdd))
            self.assertEqual({m[3] for m in d["meas"]}, {literal})

    def test_rejects_a_deck_that_is_not_the_committed_shape(self):
        deck = synthetic_deck()
        with self.assertRaises(ValueError):
            rt.parse_committed_deck(deck + ".end\n")
        with self.assertRaises(ValueError):
            rt.parse_committed_deck(deck.replace(".lib ", ".LIB ", 1))
        stripped = rt.parse_committed_deck("\n".join(l for l in deck.splitlines() if ".meas" not in l) + "\n")
        self.assertEqual(stripped["meas"], [])
        with self.assertRaises(ValueError):
            rt.check_meas_cards(stripped["meas"], 1.8)

    def test_meas_cards_are_checked_against_the_campaign(self):
        d = rt.parse_committed_deck(synthetic_deck(vdd=1.62))
        rt.check_meas_cards(d["meas"], 1.62)
        with self.assertRaises(ValueError):
            rt.check_meas_cards(d["meas"], 1.8)
        wrong_edge = list(d["meas"])
        wrong_edge[0] = (wrong_edge[0][0], "250.6n", *wrong_edge[0][2:])
        with self.assertRaises(ValueError):
            rt.check_meas_cards(wrong_edge, 1.62)
        with self.assertRaises(ValueError):
            rt.check_meas_cards(d["meas"][:-1], 1.62)

    def test_unparsed_meas_card_is_refused(self):
        with self.assertRaises(ValueError):
            rt.parse_meas_card(".meas tran delay_b9 TRIG V(clk) VAL=0.9 TARG V(ph_b9) VAL=0.9")


class TestReplayDeckAndRequest(unittest.TestCase):
    def setUp(self):
        self.meas = rt.parse_committed_deck(synthetic_deck())["meas"]
        self.body = rt.parse_committed_deck(synthetic_deck())["body"]

    def test_threshold_is_respelled_and_nothing_else_moves(self):
        card = rt.replay_meas_card(self.meas[0])
        self.assertEqual(
            card,
            f".meas tran delay_b9 TRIG AT=250.5n TARG V(ph_b9) VAL={rt.THRESHOLD_EXPR} CROSS=1",
        )
        with self.assertRaises(RuntimeError):
            rt.replay_meas_card((*self.meas[0][:3], "0.9", ".meas tran delay_b9 TRIG AT=250.5n"))

    def test_body_is_the_committed_body_behind_the_param_and_include(self):
        body = rt.build_replay_body(self.body)
        self.assertTrue(body.endswith(self.body))
        self.assertIn(f".param {rt.VDD_PARAM} = 1.8\n", body)
        self.assertIn(f".include {rt.STDCELL_INCLUDE}\n", body)
        self.assertIn(".options num_threads=1\n", body)
        for card in (".lib ", ".temp ", ".tran ", ".meas ", ".control", ".end"):
            self.assertNotIn("\n" + card, body)

    def test_request_covers_the_nine_point_star_on_the_param_axis(self):
        request = rt.build_replay_request(self.meas, "0.1n 1280.5n", oat_grid())
        self.assertEqual(request["corners"]["params"], {rt.VDD_PARAM: [1.62, 1.8, 1.98]})
        self.assertEqual(request["corners"]["process"], ["ff", "fs", "sf", "ss", "tt"])
        self.assertEqual(request["corners"]["temperature_c"], [-40.0, 27.0, 125.0])
        self.assertEqual(len(request["exclude"]), 5 * 3 * 3 - 9)
        self.assertEqual(request["analysis"], {"kind": "tran", "args": "0.1n 1280.5n"})
        self.assertEqual([m["name"] for m in request["measurements"]], rt.MEASURE_NAMES)
        self.assertTrue(all(m["spice"].endswith(f"VAL={rt.THRESHOLD_EXPR} CROSS=1") for m in request["measurements"]))
        self.assertEqual(request["options"]["save_vectors"], sorted(f"v({n})" for n in rt.PHASE_NODES))
        self.assertEqual(request["options"]["timeout_s"], rt.KLT_TIMEOUT_S)
        self.assertLess(
            rt.KLT_TIMEOUT_S * len(oat_grid()) + rt.FLEET_JOB_OVERHEAD_S, rt.FLEET_MAX_JOB_S
        )
        self.assertEqual(request["models"], rt.KLT_MODELS)


class TestDecodeAndCompare(unittest.TestCase):
    def setUp(self):
        self.meas = rt.parse_committed_deck(synthetic_deck())["meas"]

    def test_decode_gives_the_corners_writer_point_shape(self):
        report = _fake_report([_corner(("ss", 27.0, 1.8), 4.2369e-10)])
        points = rt.decode_replay_report(report, self.meas)
        self.assertEqual(len(points), 1)
        p = points[0]
        self.assertEqual(p["corner_id"], "ss_27c_1.80v")
        self.assertEqual((p["corner"], p["temp_c"], p["supply_v"]), ("ss", 27.0, 1.8))
        self.assertEqual(p["worst_phase"], "b9")
        self.assertAlmostEqual(p["worst_delay_ns"], 0.42369)
        self.assertTrue(p["complete"])
        self.assertEqual(len(p["rows"]), 11)
        self.assertEqual(p["rows"][0]["trig_edge_ns"], 250.5)
        self.assertEqual(p["rows"][-1]["phase"], "eoc")

    def test_a_missing_reading_is_incomplete_not_zero(self):
        corner = _corner(("tt", 27.0, 1.8))
        corner["measurements"][3]["value"] = None
        points = rt.decode_replay_report(_fake_report([corner]), self.meas)
        self.assertFalse(points[0]["complete"])
        self.assertIsNone(points[0]["rows"][3]["delay_ns"])

    def test_a_corner_without_an_explicit_supply_is_refused(self):
        corner = _corner(("tt", 27.0, 1.8))
        del corner["params"]
        with self.assertRaises(ValueError):
            rt.decode_replay_report(_fake_report([corner]), self.meas)

    def test_corner_identities(self):
        grid = oat_grid()
        self.assertIsNone(rt.check_corner_identities(
            rt.decode_replay_report(_fake_report(_nine_corners()), self.meas), grid
        ))
        short = rt.decode_replay_report(_fake_report(_nine_corners()[:-1]), self.meas), grid
        message = rt.check_corner_identities(*short)
        self.assertIn("missing: ['tt_27c_1.98v']", message)

    def test_shortfalls_name_the_unmet_conditions(self):
        points = rt.decode_replay_report(_fake_report(_nine_corners()), self.meas)
        with mock.patch.object(rt.pdk, "resolve") as resolve:
            resolve.return_value.open_pdks_commit_expected = TARGET_PDK.partition(" @ ")[2]
            self.assertEqual(rt.supersession_shortfalls(_fake_report(_nine_corners()), points), [])
            self.assertEqual(
                rt.supersession_shortfalls(_fake_report(_nine_corners(), digest=None), points),
                ["no single executing-worker ngspice binary sha256"],
            )
            self.assertEqual(
                rt.supersession_shortfalls(_fake_report(_nine_corners(), pdk="sky130A @ c6d73a3"), points),
                ["executing-worker PDK is not `sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` "
                 "(seen: ['sky130A @ c6d73a3'])"],
            )
        corner = _corner(("tt", 27.0, 1.8))
        corner["measurements"][0]["value"] = None
        bad = rt.decode_replay_report(_fake_report([corner]), self.meas)
        self.assertEqual(rt.supersession_shortfalls(_fake_report([corner]), bad)[-1],
                         "at least one phase carries no measurement")

    def test_worker_digest_line_never_fills_in_a_host_digest(self):
        line = rt.worker_digest_line(_fake_report(_nine_corners()))
        self.assertEqual(line, f"executing ngspice binary sha256 (worker): `{WORKER_DIGEST}`")
        missing = rt.worker_digest_line(_fake_report(_nine_corners(), digest=None))
        self.assertIn("NOT REPORTED", missing)
        self.assertIn("NOT met", missing)


class TestComparison(unittest.TestCase):
    def _old(self):
        return rt.CornersPredecessor(
            OLD_RECORD, OLD_RECORD_PATH.read_text(), rt.parse_corner_table(OLD_RECORD_PATH.read_text()),
            OLD_SNAPSHOT_PATH.read_text(), "body", committed_meas(), "0.1n 1280.5n", oat_grid(), {},
        )

    def _points(self, corners: list[dict]) -> list[dict]:
        return rt.decode_replay_report(_fake_report(corners), committed_meas())

    def test_real_table_is_read_as_printed(self):
        table = rt.parse_corner_table(OLD_RECORD_PATH.read_text())
        self.assertEqual(set(table), {rt.corners_mod.corner_id(*p) for p in oat_grid()})
        self.assertEqual(table["ss_27c_1.80v"], ("b1", 0.42369))
        self.assertEqual(table["fs_27c_1.80v"], ("b5", 0.36106))

    def test_identical_delays_render_zero_deltas_and_full_agreement(self):
        corners = []
        for point in oat_grid():
            cid = rt.corners_mod.corner_id(*point)
            phase, delay = self._old().table[cid]
            corners.append(_corner(point, delay * 1e-9, worst_phase=phase))
        lines = "\n".join(rt.comparison_lines(self._old(), self._points(corners)))
        self.assertIn("| `ss_27c_1.80v` | `b1` | `b1` | 0.42369 | 0.42369 | +0.00000 | yes | yes |", lines)
        self.assertIn("**Measurement completeness**: 9/9", lines)
        self.assertIn("largest |delta| 0.00000 ns", lines)
        self.assertIn("**Worst-phase agreement**: 9/9", lines)
        self.assertIn("9/9 corners read the same side of it", lines)
        self.assertIn("informational", lines)

    def test_a_changed_worst_phase_and_budget_side_are_named(self):
        corners = []
        for point in oat_grid():
            cid = rt.corners_mod.corner_id(*point)
            phase, _delay = self._old().table[cid]
            if cid == "ss_27c_1.80v":
                corners.append(_corner(point, 9e-8, worst_phase="b9"))  # 90 ns: past the 83.333 ns DRAFT budget
            else:
                corners.append(_corner(point, 3e-10, worst_phase=phase))
        lines = "\n".join(rt.comparison_lines(self._old(), self._points(corners)))
        self.assertIn("| `ss_27c_1.80v` | `b1` | `b9` | 0.42369 | 90.00000 | +89.57631 | yes | no |", lines)
        self.assertIn("Changed at `ss_27c_1.80v` (`b1` there, `b9` here)", lines)
        self.assertIn("8/9 corners read the same side of it", lines)
        self.assertIn("Changed at `ss_27c_1.80v` (clears there, misses here)", lines)

    def test_an_incomplete_corner_is_reported_not_graded(self):
        corners = _nine_corners()
        corners[0]["measurements"][2]["value"] = None
        lines = "\n".join(rt.comparison_lines(self._old(), self._points(corners)))
        self.assertIn("| INCOMPLETE (10/11 phases) | -- |", lines)
        self.assertIn("**Measurement completeness**: 8/9", lines)
        self.assertIn("the verdict of this record is FAIL at those corners", lines)


class TestRealPredecessor(unittest.TestCase):
    def test_loads_the_committed_september_set(self):
        old = rt.load_corners_predecessor(f"records/{OLD_RECORD}.md")
        self.assertEqual(old.record_id, OLD_RECORD)
        self.assertEqual(sorted(old.points), sorted(oat_grid()))
        self.assertEqual(len(old.decks), 9)
        self.assertEqual(len(old.meas), 11)
        self.assertEqual(old.tran_args, "0.1n 1280.5n")
        self.assertIn("VCOMP COMP_OUT 0 DC 0", old.body)
        self.assertEqual(rt.evidence.sha256_text(old.snapshot),
                         "699c60e1250bcc58a5fd95f583f1efde9ce4283056313cf65949dfb7a4a5bf6e")
        self.assertEqual(rt.instance_cards(old.snapshot), rt.instance_cards(old.body))

    def test_reference_forms(self):
        self.assertEqual(rt.load_corners_predecessor(OLD_RECORD).record_id, OLD_RECORD)
        self.assertEqual(
            rt.load_corners_predecessor(f"[`records/{OLD_RECORD}.md`]({OLD_RECORD}.md)").record_id,
            OLD_RECORD,
        )
        with self.assertRaises(ValueError):
            rt.load_corners_predecessor("not-a-record")

    def _copy_tree(self, tmp: str) -> Path:
        root = Path(tmp)
        (root / "records").mkdir()
        (root / "netlist-snapshots").mkdir()
        shutil.copyfile(OLD_RECORD_PATH, root / "records" / f"{OLD_RECORD}.md")
        shutil.copyfile(OLD_SNAPSHOT_PATH, root / "netlist-snapshots" / f"{OLD_RECORD}.spice")
        shutil.copytree(OLD_DECKS_DIR, root / "corners" / OLD_RECORD)
        return root

    def test_a_tampered_input_is_refused_before_any_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_tree(tmp)
            deck = root / "corners" / OLD_RECORD / "ss_27c_1.80v.spice"
            deck.write_text(deck.read_text().replace("VAL=0.9 CROSS=1", "VAL=0.95 CROSS=1", 1))
            with mock.patch.object(rt, "EXPERIMENT_DIR", root), self.assertRaises(ValueError):
                rt.load_corners_predecessor(OLD_RECORD)
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_tree(tmp)
            snap = root / "netlist-snapshots" / f"{OLD_RECORD}.spice"
            snap.write_text(snap.read_text() + "* edited\n")
            with mock.patch.object(rt, "EXPERIMENT_DIR", root), self.assertRaises(ValueError):
                rt.load_corners_predecessor(OLD_RECORD)
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_tree(tmp)
            rec = root / "records" / f"{OLD_RECORD}.md"
            text = rec.read_text()
            rec.write_text("\n".join(l for l in text.splitlines() if "`ss_27c_1.80v` | `b1`" not in l) + "\n")
            with mock.patch.object(rt, "EXPERIMENT_DIR", root), self.assertRaises(ValueError):
                rt.load_corners_predecessor(OLD_RECORD)
            rec.write_text(text.replace(f"- **Record ID**: {OLD_RECORD}", "- **Record ID**: 20260101-000000-deadbee", 1))
            with mock.patch.object(rt, "EXPERIMENT_DIR", root), self.assertRaises(ValueError):
                rt.load_corners_predecessor(OLD_RECORD)


def _fake_submit(report: dict, seen: dict):
    def submit(request_path, outdir, **kwargs):
        seen["kwargs"] = kwargs
        seen["request"] = json.loads(Path(request_path).read_text())
        seen["body"] = (Path(request_path).parent / "tb.spice").read_text()
        report["provenance"]["input"]["content_hash"] = "sha256:" + rt.evidence.sha256_text(seen["body"])
        Path(kwargs["report_path"]).write_text(json.dumps(report))
        return report
    return submit


SUCCESSOR = "20261227-160801-b37a77b5"


class TestReplayWriter(unittest.TestCase):
    """The real `--klt-corners --supersedes <id>` path with preflight and the
    `klt sim` submit stubbed, against a copy of the committed September set."""

    def _run(self, report: dict, capacity_wait_s=None, backend=None,
             successor_before=False, successor_during=False):
        seen: dict = {}
        kwargs = {} if capacity_wait_s is None else {"capacity_wait_s": capacity_wait_s}
        if backend is not None:
            kwargs["backend"] = backend
        fake = _fake_submit(report, seen)

        def add_successor(root: Path):
            (root / "records" / f"{SUCCESSOR}.md").write_text(
                f"- **Record ID**: {SUCCESSOR}\n- **Supersedes**: {OLD_RECORD}\n"
            )
            (root / "records" / "LATEST").write_text(f"{SUCCESSOR}.md\n")

        def submit(request_path, outdir, **kwargs):
            result = fake(request_path, outdir, **kwargs)
            if successor_during:
                add_successor(Path(tmp))
            return result

        with tempfile.TemporaryDirectory() as tmp, \
                provenance_fixture.fake_provenance(rt, tmp), \
                mock.patch.object(rt.toolchain, "preflight", return_value=None), \
                mock.patch.object(rt.pdk, "resolve") as resolve, \
                mock.patch.object(rt.klt_sim, "submit", side_effect=submit) as submitted, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            resolve.return_value.open_pdks_commit_expected = TARGET_PDK.partition(" @ ")[2]
            root = Path(tmp)
            (root / "records").mkdir()
            (root / "netlist-snapshots").mkdir()
            shutil.copyfile(OLD_RECORD_PATH, root / "records" / f"{OLD_RECORD}.md")
            shutil.copyfile(OLD_SNAPSHOT_PATH, root / "netlist-snapshots" / f"{OLD_RECORD}.spice")
            shutil.copytree(OLD_DECKS_DIR, root / "corners" / OLD_RECORD)
            if successor_before:
                add_successor(root)
            rc = rt.run_klt_corners_replay(OLD_RECORD, **kwargs)
            record_path = root / "records" / f"{provenance_fixture.RECORD_ID}.md"
            self.state = {
                "record": record_path.read_text() if record_path.is_file() else "",
                "latest": (root / "records" / "LATEST").read_text()
                if (root / "records" / "LATEST").is_file() else None,
                "snapshot_exists": (root / "netlist-snapshots" / f"{provenance_fixture.RECORD_ID}.spice").is_file(),
                "report_exists": (root / "corners" / provenance_fixture.RECORD_ID / "report.json").is_file(),
                "seen": seen,
                "submissions": submitted.call_count,
                "records": sorted(p.name for p in (root / "records").glob("*.md")),
                "corner_dirs": sorted(p.name for p in (root / "corners").iterdir()),
                "archived_logs": {
                    p.name: p.read_bytes()
                    for p in (root / "corners" / provenance_fixture.RECORD_ID).glob("*.ngspice.log")
                },
            }
            return self.state["record"], rc

    def test_successor_record_names_the_predecessor_and_the_worker(self):
        record, rc = self._run(_fake_report(_nine_corners()))
        self.assertEqual(rc, 0)
        self.assertIn(f"- **Supersedes**: {OLD_RECORD}", record)
        self.assertIn("- **Overall**: PASS (9/9", record)
        self.assertIn(f"- PDK: {TARGET_PDK} (executing worker)", record)
        self.assertIn("- ngspice: ngspice-47 (executing worker)", record)
        self.assertIn(f"executing ngspice binary sha256 (worker): `{WORKER_DIGEST}`", record)
        self.assertIn("- job `klt-sim-test`, status `pass`, backend `batch`", record)
        self.assertIn("runner klt `0.10.0`, client klt `0.10.11.dev`", record)
        self.assertIn("Written by `sim/sequencer-logic-delay/run_sequencer_logic_delay.py --klt-corners`", record)
        self.assertIn(f"DUT netlist sha256: `{provenance_fixture.NETLIST_SHA}`", record)
        self.assertIn("## Comparison with the superseded record", record)
        self.assertIn("### Differences from the superseded record", record)
        # `environment_block` opens the header itself; the writer must not
        # add a second one above it.
        self.assertEqual(record.count("\n## Environment\n"), 1)
        # The other three mechanisms' status is not this campaign's
        # observation; the predecessor's September wording is not replayed.
        self.assertNotIn("remains single-corner only", record)
        self.assertNotIn("does NOT clear this same budget", record)
        self.assertIn("it does not re-measure them", record)
        self.assertEqual(self.state["latest"], f"{provenance_fixture.RECORD_ID}.md\n")
        seen = self.state["seen"]
        self.assertEqual(seen["kwargs"]["backend"], "batch")
        self.assertEqual(seen["kwargs"]["capacity_wait_s"], rt.klt_sim.DEFAULT_CAPACITY_WAIT_S)
        self.assertEqual(seen["request"]["measurements"][0]["spice"][-len(f"VAL={rt.THRESHOLD_EXPR} CROSS=1"):],
                         f"VAL={rt.THRESHOLD_EXPR} CROSS=1")
        self.assertTrue(seen["body"].endswith(rt.load_corners_predecessor(OLD_RECORD).body))
        self.assertTrue(self.state["snapshot_exists"] and self.state["report_exists"])

    def test_scratch_logs_are_archived_raw_and_listed_in_the_record(self):
        """Issue #1345: each unit's ngspice log lives in the scratch artifacts
        dir, gone when the campaign returns. The real `--klt-corners` writer
        must copy it into the evidence directory through
        `harness.klt_sim.copy_corner_logs()` -- raw bytes, slug-named -- and
        list exactly what it copied. One corner's log has vanished and one
        carries none; neither may be archived or listed."""
        corners = _nine_corners()
        payloads = {}
        with tempfile.TemporaryDirectory() as scratch:
            for index, corner in enumerate(corners):
                corner["slug"] = f"unit-{index}"
                unit = Path(scratch) / "out" / f"unit-{index}"
                if index == 0:
                    continue  # no log artifact at all
                if index != 1:  # unit-1's log is named but has vanished
                    unit.mkdir(parents=True)
                    payloads[corner["corner_id"]] = (
                        b"\xff\xfe** ngspice-47\r\n\x00" + bytes([index]) + b"\n"
                    )
                    (unit / "ngspice.log").write_bytes(payloads[corner["corner_id"]])
                corner["artifacts"] = {"log": str(unit / "ngspice.log")}
            record, rc = self._run(_fake_report(corners))
        self.assertEqual(rc, 0)
        archived = self.state["archived_logs"]
        self.assertEqual(sorted(archived), [f"unit-{i}.ngspice.log" for i in range(2, 9)])
        for name, data in archived.items():
            cid = next(c["corner_id"] for c in corners
                       if c["slug"] == name[:-len(".ngspice.log")])
            self.assertEqual(data, payloads[cid], name)
        listed = re.findall(r"^- `corners/[^`]+/([^`/]+\.ngspice\.log)`$", record, re.M)
        self.assertEqual(listed, sorted(archived))
        self.assertEqual(record.count("## Raw per-corner ngspice logs"), 1)

    def test_a_report_with_no_logs_renders_no_inventory_section(self):
        """The section is conditional on the helper's return: the fixtures
        before this issue carry no log artifact and must not grow a heading."""
        record, rc = self._run(_fake_report(_nine_corners()))
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["archived_logs"], {})
        self.assertNotIn("## Raw per-corner ngspice logs", record)

    def test_a_retry_after_publication_submits_nothing(self):
        _record, rc = self._run(_fake_report(_nine_corners()), successor_before=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 0)
        self.assertEqual(self.state["records"], sorted([f"{OLD_RECORD}.md", f"{SUCCESSOR}.md"]))
        self.assertEqual(self.state["corner_dirs"], [OLD_RECORD])
        self.assertFalse(self.state["snapshot_exists"])
        self.assertEqual(self.state["latest"], f"{SUCCESSOR}.md\n")

    def test_a_successor_published_during_the_job_wins(self):
        record, rc = self._run(_fake_report(_nine_corners()), successor_during=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["submissions"], 1)
        self.assertEqual(record, "")
        self.assertFalse(self.state["snapshot_exists"])
        self.assertEqual(self.state["latest"], f"{SUCCESSOR}.md\n")

    def test_a_longer_capacity_wait_is_passed_through(self):
        _record, rc = self._run(_fake_report(_nine_corners()), capacity_wait_s=3000)
        self.assertEqual(rc, 0)
        self.assertEqual(self.state["seen"]["kwargs"]["capacity_wait_s"], 3000)

    def test_a_short_capacity_wait_or_a_local_backend_is_refused(self):
        for bad in (0, 599, float("nan")):
            _record, rc = self._run(_fake_report(_nine_corners()), capacity_wait_s=bad)
            self.assertEqual(rc, 1)
            self.assertEqual(self.state["seen"], {})
        _record, rc = self._run(_fake_report(_nine_corners()), backend="local")
        self.assertEqual(rc, 1)
        self.assertEqual(self.state["seen"], {})

    def test_a_report_without_a_worker_digest_publishes_nothing(self):
        record, rc = self._run(_fake_report(_nine_corners(), digest=None))
        self.assertEqual(rc, 1)
        self.assertEqual(record, "")
        self.assertFalse(self.state["snapshot_exists"])
        self.assertIsNone(self.state["latest"])
        self.assertTrue(self.state["report_exists"])

    def test_an_input_hash_mismatch_is_not_graded(self):
        report = _fake_report(_nine_corners())

        def other_hash(request_path, outdir, **kwargs):
            seen = {}
            _fake_submit(report, seen)(request_path, outdir, **kwargs)
            report["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
            Path(kwargs["report_path"]).write_text(json.dumps(report))
            return report

        with tempfile.TemporaryDirectory() as tmp, provenance_fixture.fake_provenance(rt, tmp), \
                mock.patch.object(rt.toolchain, "preflight", return_value=None), \
                mock.patch.object(rt.klt_sim, "submit", side_effect=other_hash), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            root = Path(tmp)
            (root / "records").mkdir()
            (root / "netlist-snapshots").mkdir()
            shutil.copyfile(OLD_RECORD_PATH, root / "records" / f"{OLD_RECORD}.md")
            shutil.copyfile(OLD_SNAPSHOT_PATH, root / "netlist-snapshots" / f"{OLD_RECORD}.spice")
            shutil.copytree(OLD_DECKS_DIR, root / "corners" / OLD_RECORD)
            rc = rt.run_klt_corners_replay(OLD_RECORD)
            self.assertEqual(rc, 1)
            self.assertFalse((root / "records" / f"{provenance_fixture.RECORD_ID}.md").exists())

    def test_cli_requires_supersedes_for_the_replay(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            sys.argv = ["run", "--klt-corners"]
            rt.main()
        self.assertEqual(cm.exception.code, 2)


class TestSharedTableWriter(unittest.TestCase):
    def test_local_corners_writer_still_renders_the_same_table(self):
        points = []
        for point in oat_grid():
            cid = rt.corners_mod.corner_id(*point)
            phase, delay = rt.parse_corner_table(OLD_RECORD_PATH.read_text())[cid]
            rows = [{"name": n, "phase": n[6:], "trig_edge_ns": 0.0, "delay_ns": delay if n == f"delay_{phase}" else delay / 2}
                    for n in rt.MEASURE_NAMES]
            points.append({"corner": point[0], "temp_c": point[1], "supply_v": point[2], "corner_id": cid,
                           "complete": True, "rows": rows, "worst_phase": phase, "worst_delay_ns": delay})
        lines = rt.worst_phase_result_lines(points)
        text = "\n".join(lines)
        self.assertIn("| `ss_27c_1.80v` | `b1` | 0.42369 | 196.7x | 11/11 |", text)
        self.assertIn("**Binding corner (largest delay): `ss_27c_1.80v`**", text)
        self.assertIn("**All 9/9 ratified corner points clear", text)
        src = (SIM_DIR / "sequencer-logic-delay" / "run_sequencer_logic_delay.py").read_text()
        self.assertIn("lines.extend(worst_phase_result_lines(points))", src)


if __name__ == "__main__":
    unittest.main()
