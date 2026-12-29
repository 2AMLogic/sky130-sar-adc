"""Unit test for sim/enob-estimate/run_enob.py's `achieved_enob()` -- pure
math, no ngspice/PDK required (mirrors sim/tests/test_harness.py's PDK-free
unit-test convention; see sim/selftest.sh stage 1/4).

`achieved_enob()` is documented as the algebraic inverse of
spec/dr-003-support/calc.py's `total_budget()` (target ENOB -> required
noise budget). This test re-implements `total_budget()`'s formula
independently (not by importing calc.py, whose top-level prints make it
unsuitable as a library import) and checks the round trip: for a range of
target ENOB values, `total_budget()` -> `achieved_enob()` must recover the
original target exactly. A round-trip failure here would mean the two
scripts' formulas have silently diverged -- exactly the failure mode a
"combine with the ratified/DR-003 methodology, don't reinvent it" claim
needs caught mechanically, not by inspection."""

from __future__ import annotations

import io
import json
import math
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
ENOB_DIR = SIM_DIR / "enob-estimate"
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(ENOB_DIR))

import run_enob  # noqa: E402
from run_enob import LSB_V, achieved_enob, load_cdac_draws, per_draw_enob, sigma_quant  # noqa: E402


def _total_budget_reference(lsb: float, enob_target: float, n_bits: int = 10) -> float:
    """Independent re-implementation of spec/dr-003-support/calc.py's
    total_budget(), for round-trip testing only."""
    sq = sigma_quant(lsb)
    db_backoff = 6.02 * (n_bits - enob_target)
    power_ratio = 10 ** (db_backoff / 10)
    n_nonquant_over_n_quant = power_ratio - 1
    return sq * math.sqrt(n_nonquant_over_n_quant)


class TestAchievedEnobRoundTrip(unittest.TestCase):
    def test_round_trips_dr003_targets(self):
        for target in (8.0, 8.5, 9.0, 9.5, 10.0):
            sigma = _total_budget_reference(LSB_V, target)
            back = achieved_enob(sigma, LSB_V)
            self.assertAlmostEqual(back, target, places=9)

    def test_zero_nonquant_noise_gives_ideal_enob(self):
        # With sigma_nonquant = 0, achieved ENOB must equal N bits exactly
        # (an ideal quantizer's SNR IS the N-bit ideal).
        self.assertAlmostEqual(achieved_enob(0.0, LSB_V, n_bits=10), 10.0, places=9)

    def test_more_noise_means_fewer_bits(self):
        low = achieved_enob(0.1e-3, LSB_V)
        high = achieved_enob(1.0e-3, LSB_V)
        self.assertGreater(low, high)


def _write_draw_log(path: Path, offset_v: float) -> None:
    """Minimal ngspice-style log: a straight-line transfer with code 511 bowed
    by `offset_v` at the mid codes is awkward to fake, so give each draw a
    distinct deviation at ONE interior code; max|INL| is then known in closed
    form (see _expected_inl_lsb)."""
    mc = _mc()
    lines = []
    for code in mc.CODES_MC:
        v = 0.001 * code
        if code == mc.CODES_MC[len(mc.CODES_MC) // 2]:
            v += offset_v
        lines.append(f"vtop_p_{code} = {v / 2:.12e}")
        lines.append(f"vtop_n_{code} = {-v / 2:.12e}")
    path.write_text("\n".join(lines) + "\n")


_MC = None


def _mc():
    global _MC
    if _MC is None:
        import run_enob
        _MC = run_enob._load_run_mc()
    return _MC


def _expected_inl_lsb(offset_v: float) -> float:
    """Independent: deviation d at an interior code of an otherwise exactly
    linear transfer shifts the endpoint line by 0 (endpoints untouched), so
    max|INL| = |d| / LSB."""
    return abs(offset_v) / LSB_V


class TestPerDrawEnob(unittest.TestCase):
    OFFSETS = (0.4e-3, 1.1e-3, -2.0e-3, 3.3e-3)
    CMP = 0.8643e-3
    KTC = 0.1e-3

    def _make(self, root: Path, rid: str = "rec", offsets=None, extra_negctrl=True) -> None:
        d = root / rid
        d.mkdir(parents=True)
        for i, off in enumerate(self.OFFSETS if offsets is None else offsets):
            _write_draw_log(d / f"draw_{i}_seed{10 + i}.log", off)
            if extra_negctrl:
                _write_draw_log(d / f"negctrl_{i}_seed{10 + i}.log", 0.0)

    def test_one_sample_per_draw_with_traceability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root)
            draws = load_cdac_draws("rec", expected_n=4, draws_root=root)
        self.assertEqual([d["index"] for d in draws], [0, 1, 2, 3])
        self.assertEqual([d["seed"] for d in draws], [10, 11, 12, 13])
        for d, off in zip(draws, self.OFFSETS):
            self.assertAlmostEqual(d["inl_max_lsb"], _expected_inl_lsb(off), places=4)
        est = per_draw_enob(draws, self.CMP, self.KTC)
        self.assertEqual(len(est), 4)
        self.assertEqual(len({round(e["enob_bit"], 9) for e in est}), 4)

    def test_per_draw_enob_matches_independent_calculation(self):
        draws = [{"index": i, "seed": i, "inl_max_lsb": v} for i, v in enumerate((0.3, 0.72, 1.3147))]
        for e in per_draw_enob(draws, self.CMP, self.KTC):
            sq2 = LSB_V ** 2 / 12
            nonq2 = self.CMP ** 2 + self.KTC ** 2 + (e["inl_max_lsb"] * LSB_V) ** 2
            expect = 10 - 10 * math.log10((sq2 + nonq2) / sq2) / 6.02
            self.assertAlmostEqual(e["enob_bit"], expect, places=9)

    def test_missing_directory_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_cdac_draws("nope", draws_root=Path(tmp))

    def test_incomplete_draw_set_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root)
            with self.assertRaises(ValueError):
                load_cdac_draws("rec", expected_n=5, draws_root=root)

    def test_gap_in_indices_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root)
            (root / "rec" / "draw_1_seed11.log").unlink()
            with self.assertRaises(ValueError):
                load_cdac_draws("rec", draws_root=root)

    def test_missing_measurement_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root)
            log = root / "rec" / "draw_2_seed12.log"
            log.write_text("\n".join(l for l in log.read_text().splitlines() if "vtop_p_511" not in l) + "\n")
            with self.assertRaises(ValueError):
                load_cdac_draws("rec", expected_n=4, draws_root=root)

    def test_non_finite_and_empty_inputs_fail(self):
        with self.assertRaises(ValueError):
            per_draw_enob([{"index": 0, "seed": 1, "inl_max_lsb": float("nan")}], self.CMP, self.KTC)
        with self.assertRaises(ValueError):
            per_draw_enob([], self.CMP, self.KTC)


class TestSuccessorInputs(unittest.TestCase):
    """Issue #811: a composite record attributes each input to its own batch
    report and compares against the record it supersedes."""

    PREDECESSOR = "20260828-005033-0c70212"
    SUCCESSOR = "20261228-222245-36de747f"
    CDAC_REPLAY = "20261228-204505-5db9aaa5"

    def test_input_provenance_from_committed_batch_reports(self):
        for record in (
            run_enob.COMPARATOR_NOISE_SOURCE_RECORD,
            f"sim/cdac-array-transfer/records/{self.CDAC_REPLAY}.md",
        ):
            prov = run_enob.read_input_provenance(record)
            self.assertRegex(prov["binary_sha256"], r"^[0-9a-f]{64}$")
            self.assertIn("f6eeac7", prov["pdk"])

    def test_local_input_has_no_batch_provenance(self):
        self.assertIsNone(run_enob.read_input_provenance(
            "sim/cdac-array-transfer/records/20260828-005006-0c70212.md"))

    def test_partial_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "exp" / "corners" / "rec" / "report.json"
            report.parent.mkdir(parents=True)
            report.write_text('{"environment": {"engine_version": "47"}}')
            with mock.patch.object(run_enob.evidence, "REPO_ROOT", Path(tmp)):
                with self.assertRaises(ValueError):
                    run_enob.read_input_provenance("exp/records/rec.md")

    def test_digest_must_be_from_the_executing_worker_and_match_its_capture(self):
        record = Path(run_enob.COMPARATOR_NOISE_SOURCE_RECORD)
        report_rel = record.parent.parent / "corners" / record.stem / "report.json"
        report = json.loads((run_enob.evidence.REPO_ROOT / report_rel).read_text())
        env = report["environment"]
        simulator = env["remote"]["worker_environment"]["simulator"]
        with tempfile.TemporaryDirectory() as tmp:
            changed_report = Path(tmp) / report_rel
            changed_report.parent.mkdir(parents=True)
            cases = (
                ("local engine", env, {"engine_host": "local"}),
                ("unknown digest", env["engine_build"], {"binary_sha256": "unknown"}),
                ("mismatched digest", env["engine_build"], {"binary_sha256": "0" * 64}),
                ("missing capture digest", simulator, {"binary_sha256": None}),
            )
            for name, section, changes in cases:
                with self.subTest(name=name), mock.patch.dict(section, changes):
                    changed_report.write_text(json.dumps(report))
                    with mock.patch.object(run_enob.evidence, "REPO_ROOT", Path(tmp)):
                        with self.assertRaisesRegex(ValueError, "executing worker binary SHA-256"):
                            run_enob.read_input_provenance(str(record))

    def test_version_and_job_must_agree_with_the_capture_and_record(self):
        record = Path(run_enob.COMPARATOR_NOISE_SOURCE_RECORD)
        report_rel = record.parent.parent / "corners" / record.stem / "report.json"
        report = json.loads((run_enob.evidence.REPO_ROOT / report_rel).read_text())
        env = report["environment"]
        cases = (
            ("report version", env, {"engine_version": "46"}, "ngspice version"),
            ("build banner", env["engine_build"], {"version_banner": "** ngspice-46 :"}, "ngspice version"),
            ("capture banner", env["remote"]["worker_environment"]["simulator"],
             {"version_banner": ""}, "ngspice version"),
            ("other job", env["remote"], {"job_id": "klt-sim-000000000000"}, "is not named by"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for rel in (record, report_rel):
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / record).write_bytes((run_enob.evidence.REPO_ROOT / record).read_bytes())
            for name, section, changes, message in cases:
                with self.subTest(name=name), mock.patch.dict(section, changes):
                    (Path(tmp) / report_rel).write_text(json.dumps(report))
                    with mock.patch.object(run_enob.evidence, "REPO_ROOT", Path(tmp)):
                        with self.assertRaisesRegex(ValueError, message):
                            run_enob.read_input_provenance(str(record))

    def test_rejected_batch_reports_leave_the_predecessor_available_for_retry(self):
        source = run_enob.CDAC_DIR / "corners" / self.CDAC_REPLAY / "report.json"
        report = json.loads(source.read_text())
        remote = report["environment"]["remote"]
        pdk = remote["worker_environment"]["pdk"]
        with self.subTest(report="missing"):
            self._assert_corrected_retry(source, None, "names a batch job")
        for section, changes, message in (
            (pdk, {"stamp_scope": "image", "models_staged": True}, "PDK stamp"),
            (pdk, {"stamp_scope": "image"}, "PDK stamp"),
            (pdk, {"models_staged": True}, "PDK stamp"),
            (pdk, {"models_staged": None}, "PDK stamp"),
            (pdk, {"models_staged": 0}, "PDK stamp"),
            (pdk, {"stamp_text": "  "}, "PDK stamp"),
            (remote, {"client_klt_version": "unknown"}, "client_klt_version"),
            (remote, {"runner_klt_version": " NoNe "}, "runner_klt_version"),
            (remote, {"client_klt_version": "  "}, "client_klt_version"),
            (remote, {"runner_klt_version": 10}, "runner_klt_version"),
            (remote, {"state": "failed"}, "batch job incomplete"),
            (remote, {"exit_code": "1"}, "batch job incomplete"),
            (report, {"error": "job failed"}, "batch job incomplete"),
            (report, {"status": "error"}, "batch job incomplete"),
            (pdk, {"variant": "sky130B"}, "executed PDK"),
            (pdk, {"stamp_text": "open_pdks " + "0" * 40}, "executed PDK"),
        ):
            with self.subTest(changes=changes), mock.patch.dict(section, changes):
                self._assert_corrected_retry(source, report, message)

    def _assert_corrected_retry(self, source, invalid_report, message):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            family = tree / "sim" / ENOB_DIR.name
            predecessor = family / "records" / f"{self.PREDECESSOR}.md"
            predecessor.parent.mkdir(parents=True)
            predecessor.write_bytes((ENOB_DIR / "records" / predecessor.name).read_bytes())

            # Only the CDAC report and ENOB outputs vary. Read the real input
            # records, parser and draw logs from the checkout.
            cdac = tree / "sim" / run_enob.CDAC_DIR.name
            report_path = cdac / source.relative_to(run_enob.CDAC_DIR)
            report_path.parent.mkdir(parents=True)
            for name in ("records", "mc-draws", "run_mc.py", "gen_fragment.py"):
                (cdac / name).symlink_to(run_enob.CDAC_DIR / name)
            (tree / "sim" / run_enob.COMPARATOR_DIR.name).symlink_to(run_enob.COMPARATOR_DIR)
            if invalid_report is not None:
                report_path.write_text(json.dumps(invalid_report))

            argv = ["run_enob.py", "--cdac-mc-record", self.CDAC_REPLAY,
                    "--supersedes", self.PREDECESSOR, "--ktc-cu-ff", "8.65",
                    "--keep-latest", "--record"]
            with (mock.patch.object(sys, "argv", argv),
                  mock.patch.object(run_enob, "EXPERIMENT_DIR", family),
                  mock.patch.object(run_enob, "CDAC_DIR", cdac),
                  mock.patch.object(run_enob.evidence, "REPO_ROOT", tree),
                  mock.patch.object(run_enob.evidence, "new_record_id", return_value=self.SUCCESSOR),
                  mock.patch.object(run_enob.evidence, "git_info",
                                    return_value=run_enob.evidence.GitInfo("abc1234", "test", False)),
                  mock.patch.dict(os.environ, {"PATH": str(tree / "no-klt")}),
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as stderr):
                self.assertEqual(run_enob.main(), 1)
                self.assertIn(message, stderr.getvalue())
                self.assertEqual(list(predecessor.parent.iterdir()), [predecessor])
                self.assertFalse((family / "yield-reports").exists())

                report_path.write_bytes(source.read_bytes())
                self.assertEqual(run_enob.main(), 0, stderr.getvalue())
                self.assertEqual(run_enob.find_superseding_sibling(predecessor),
                                 predecessor.parent / f"{self.SUCCESSOR}.md")
                samples = Path("yield-reports") / f"{self.SUCCESSOR}.samples.json"
                self.assertEqual((family / samples).read_bytes(), (ENOB_DIR / samples).read_bytes())

    def test_toolchain_lines_claim_only_an_agreed_pair(self):
        one = {"pdk": "open_pdks abc", "ngspice_version": "47"}
        pdk_line, ng_line = run_enob.toolchain_lines([one, dict(one)])
        self.assertTrue(pdk_line.startswith("open_pdks abc (executing workers"))
        self.assertTrue(ng_line.startswith("ngspice-47 (executing workers"))
        for mixed in ([one, None], [one, {**one, "ngspice_version": "46"}]):
            self.assertTrue(run_enob.toolchain_lines(mixed)[0].startswith("no single value"))

    def test_reads_superseded_record(self):
        for ref in (self.PREDECESSOR, f"records/{self.PREDECESSOR}.md",
                    f"[records/{self.PREDECESSOR}.md]({self.PREDECESSOR}.md)"):
            with self.subTest(ref=ref):
                old = run_enob.read_superseded(ref)
                self.assertEqual(old["record_id"], self.PREDECESSOR)
                self.assertEqual(old["headline"], {"mean": 8.491, "worst": 7.749})
                self.assertEqual(old["inputs"]["comparator_noise_diff_v"], 0.0009591)

    def test_retry_reports_existing_successor_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            family = Path(tmp)
            paths = (
                f"records/{self.PREDECESSOR}.md",
                f"records/{self.SUCCESSOR}.md",
                "records/LATEST",
                f"yield-reports/{self.SUCCESSOR}.json",
                f"yield-reports/{self.SUCCESSOR}.samples.json",
            )
            before = {path: (ENOB_DIR / path).read_bytes() for path in paths}
            for path, data in before.items():
                output = family / path
                output.parent.mkdir(exist_ok=True)
                output.write_bytes(data)
            argv = ["run_enob.py", "--cdac-mc-record", self.CDAC_REPLAY,
                    "--supersedes", self.PREDECESSOR, "--ktc-cu-ff", "8.65",
                    "--keep-latest", "--record"]
            stderr = io.StringIO()
            with (mock.patch.object(sys, "argv", argv),
                  mock.patch.object(run_enob, "EXPERIMENT_DIR", family),
                  mock.patch.object(run_enob.evidence, "run_klt_yield", return_value=None) as run_yield,
                  redirect_stdout(io.StringIO()), redirect_stderr(stderr)):
                self.assertEqual(run_enob.main(), 1)
            self.assertIn(f"{self.SUCCESSOR}.md already supersedes {self.PREDECESSOR}", stderr.getvalue())
            run_yield.assert_not_called()
            after = {str(path.relative_to(family)): path.read_bytes()
                     for path in family.rglob("*") if path.is_file()}
            self.assertEqual(after, before)

    def test_invalid_capacitance_is_rejected_before_reading_inputs(self):
        for capacitance in ("inf", "-inf", "nan", "0", "-1", "1e-320"):
            argv = ["run_enob.py", "--cdac-mc-record", self.CDAC_REPLAY,
                    f"--ktc-cu-ff={capacitance}", "--record"]
            with (self.subTest(capacitance=capacitance),
                  mock.patch.object(sys, "argv", argv),
                  mock.patch.object(run_enob, "read_cdac_mc_inl") as read_cdac,
                  redirect_stderr(io.StringIO()) as stderr):
                with self.assertRaises(SystemExit) as exit_info:
                    run_enob.main()
                self.assertEqual(exit_info.exception.code, 2)
                self.assertIn("--ktc-cu-ff must be finite and positive", stderr.getvalue())
                read_cdac.assert_not_called()


if __name__ == "__main__":
    unittest.main()
