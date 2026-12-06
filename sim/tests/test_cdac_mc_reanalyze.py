"""Unit test for sim/cdac-array-transfer/run_mc.py's `reanalyze_from_logs()`
(issue #129) -- pure log re-parsing, NO ngspice/PDK required (mirrors
sim/tests/test_harness.py's PDK-free unit-test convention; see
sim/selftest.sh stage 1/4).

`reanalyze_from_logs()` re-derives DNL/INL statistics from a PRIOR record's
already-committed `mc-draws/<record-id>/*.log` files without re-running
ngspice -- this is the mechanism DR-007 (issue #129) uses to evidence a
candidate revised INL/DNL target against the SAME draws issue #29 already
collected. This test asserts the reanalysis reproduces issue #29's own
committed record (`sim/cdac-array-transfer/records/20260828-005006-0c70212.md`)
exactly: a divergence here would mean the reanalysis path silently computes
different numbers than the original run, undermining DR-007's evidence."""

from __future__ import annotations

import hashlib
import math
import shutil
import tempfile
import statistics
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from unittest.mock import patch

SIM_DIR = Path(__file__).resolve().parent.parent
CDAC_DIR = SIM_DIR / "cdac-array-transfer"
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(CDAC_DIR))

import run_mc  # noqa: E402
from run_mc import (  # noqa: E402
    CAMPAIGN_LIMIT_LSB,
    reanalysis_prose_line,
    reanalyze_from_logs,
    target_provenance_prose,
)

SOURCE_RECORD_ID = "20260828-005006-0c70212"


class TestReanalyzeFromLogs(unittest.TestCase):
    def setUp(self):
        draws_dir = CDAC_DIR / "mc-draws" / SOURCE_RECORD_ID
        if not draws_dir.is_dir():
            self.skipTest(f"source mc-draws directory not present: {draws_dir}")

    def test_reproduces_issue_29_recorded_statistics(self):
        result = reanalyze_from_logs(SOURCE_RECORD_ID)
        self.assertEqual(result.n, 40)
        self.assertEqual(result.source_record_id, SOURCE_RECORD_ID)
        self.assertEqual(result.mismatch_corner, "tt_mm")

        dnl = [d.dnl_max_lsb for d in result.draws]
        inl = [d.inl_max_lsb for d in result.draws]

        # From sim/cdac-array-transfer/records/20260828-005006-0c70212.md's
        # own "DNL/INL distributions" table (mean/stdev/min/max, 4 s.f.).
        self.assertAlmostEqual(statistics.fmean(dnl), 0.7833, places=4)
        self.assertAlmostEqual(statistics.pstdev(dnl), 0.3083, places=4)
        self.assertAlmostEqual(min(dnl), 0.3275, places=4)
        self.assertAlmostEqual(max(dnl), 1.9716, places=4)

        self.assertAlmostEqual(statistics.fmean(inl), 0.7191, places=4)
        self.assertAlmostEqual(statistics.pstdev(inl), 0.2058, places=4)
        self.assertAlmostEqual(min(inl), 0.3818, places=4)
        self.assertAlmostEqual(max(inl), 1.3147, places=4)

    def test_negative_control_reproduces_zero_spread(self):
        result = reanalyze_from_logs(SOURCE_RECORD_ID)
        dnl_neg = [d.dnl_max_lsb for d in result.negctrl]
        inl_neg = [d.inl_max_lsb for d in result.negctrl]
        self.assertEqual(statistics.pstdev(dnl_neg), 0.0)
        self.assertEqual(statistics.pstdev(inl_neg), 0.0)

    def test_incomplete_historical_draw_is_rejected_before_computing_peaks(self):
        log = (CDAC_DIR / "mc-draws/20261001-124049-5207381/draw_0_seed1.log").read_text()
        for name in ("vtop_p_385", "vtop_n_0"):
            with self.subTest(name=name):
                partial = "\n".join(line for line in log.splitlines() if line.split("=")[0].strip() != name)
                draw = run_mc._parse_draw(1, partial)
                self.assertTrue(math.isnan(draw.dnl_max_lsb))
                self.assertTrue(math.isnan(draw.inl_max_lsb))
                self.assertEqual(math.isfinite(run_mc.span_v(draw)), name == "vtop_p_385")
                result = run_mc.McResult(1, 1, "tt", "tt_mm", [draw], [draw])
                with self.assertRaisesRegex(ValueError, "incomplete CDAC linearity draw at seed 1"):
                    run_mc.write_evidence(result)

    def test_corner_comes_from_the_source_snapshot_and_conflicts_are_rejected(self):
        result = reanalyze_from_logs(SOURCE_RECORD_ID)
        self.assertEqual((result.corner, result.mismatch_corner), ("tt", "tt_mm"))
        self.assertEqual(reanalyze_from_logs(SOURCE_RECORD_ID, corner="tt").corner, "tt")
        with self.assertRaisesRegex(ValueError, "conflicts with source record"):
            reanalyze_from_logs(SOURCE_RECORD_ID, corner="ss")

    def test_gain_error_record_issues_no_verdict_on_the_analytic_figure(self):
        source = "20261001-124049-5207381"
        result = reanalyze_from_logs(source)
        result.corner, result.mismatch_corner = "ss", "ss_mm"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder, ext in (("netlist-snapshots", "spice"), ("records", "md")):
                (root / folder).mkdir()
                shutil.copyfile(CDAC_DIR / folder / f"{source}.{ext}", root / folder / f"{source}.{ext}")
            with patch.object(run_mc, "EXPERIMENT_DIR", root), patch.object(run_mc.evidence, "run_klt_yield", return_value=None):
                record, _ = run_mc.write_gain_error_evidence(result)
            text = record.read_text()
        definition = next(line for line in text.splitlines() if "**Gain-error definition**" in line)
        self.assertIn("`ss_mm`", definition)
        self.assertIn("plain-`ss`", definition)
        self.assertNotIn("`tt", definition)
        self.assertNotIn("SUPPORTED", text)
        self.assertNotIn("analytic 3-sigma (LSB)", text)
        self.assertIn("NO verdict", text)
        self.assertIn("DR-019 quoted 1.4191 LSB", text)
        self.assertIn("3 × 32 × 0.014737 = 1.4148 LSB", text)
        self.assertIn("DR-022 selected 1.42 LSB", text)

    def test_missing_source_record_raises(self):
        with self.assertRaises(FileNotFoundError):
            reanalyze_from_logs("no-such-record-id")


class TestHistoricalRecordWriters(unittest.TestCase):
    def test_concurrent_reanalyses_cannot_replace_each_others_artifacts(self):
        from probe_bit_weight_scaling import Run, write_record
        import probe_bit_weight_scaling as probe

        sources = (SOURCE_RECORD_ID, "20261001-124049-5207381")
        results = [reanalyze_from_logs(source) for source in sources]
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder, ext in (("netlist-snapshots", "spice"), ("records", "md")):
            (root / folder).mkdir()
            for source in sources:
                shutil.copy(CDAC_DIR / folder / f"{source}.{ext}", root / folder)
        self.enterContext(patch.object(run_mc, "EXPERIMENT_DIR", root))
        self.enterContext(patch.object(probe, "EXPERIMENT_DIR", root))
        self.enterContext(patch.object(run_mc.evidence, "new_record_id", return_value="collision"))
        self.enterContext(patch.object(run_mc.evidence, "run_klt_yield", return_value=None))
        start = Barrier(2)

        def publish(i):
            start.wait(timeout=5)
            writer = (run_mc.write_evidence, run_mc.write_gain_error_evidence)[i]
            try:
                writer(results[i], note=sources[i])
                return i
            except FileExistsError:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            winners = [i for i in workers.map(publish, range(2)) if i is not None]
        self.assertEqual(len(winners), 1)
        winner = winners[0]
        self.assertIn(f"**Note**: {sources[winner]}", (root / "records/collision.md").read_text())
        self.assertEqual((root / "netlist-snapshots/collision.spice").read_bytes(),
                         (root / f"netlist-snapshots/{sources[winner]}.spice").read_bytes())
        self.assertEqual((root / "mc-draws/collision").exists(), winner == 0)

        saved = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        run = Run("tt_mm", 1, "mm_seed1", "different probe deck", "", {})
        with self.assertRaises(FileExistsError):
            write_record([run], "", "", None, [], {}, None, 1, [1], "", "")
        self.assertEqual({p: p.read_bytes() for p in root.rglob("*") if p.is_file()}, saved)

    def test_reanalysis_of_a_reanalysis_uses_the_simulating_host_and_deck(self):
        derived = "20261115-014818-7adcfe77"
        original = "20261001-124049-5207381"
        result = reanalyze_from_logs(derived)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "records").mkdir()
            (root / "netlist-snapshots").mkdir()
            for source in (original, derived):
                shutil.copy(CDAC_DIR / "records" / f"{source}.md", root / "records")
                shutil.copytree(CDAC_DIR / "mc-draws" / source, root / "mc-draws" / source)
            snapshot = CDAC_DIR / "netlist-snapshots" / f"{original}.spice"
            shutil.copy(snapshot, root / "netlist-snapshots")
            with patch.object(run_mc, "EXPERIMENT_DIR", root), patch.object(run_mc.evidence, "run_klt_yield", return_value=None):
                for writer in (run_mc.write_evidence, run_mc.write_gain_error_evidence):
                    with self.subTest(writer=writer.__name__), patch.object(
                        run_mc.evidence, "new_record_id", return_value=writer.__name__
                    ):
                        record, _ = writer(result)
                        self.assertEqual((root / "netlist-snapshots" / f"{record.stem}.spice").read_bytes(),
                                         snapshot.read_bytes())
                        self.assertIn("- ngspice: ngspice-46", record.read_text())
                        self.assertRegex(record.read_text(), r"- PDK: .*c6d73a3")
                log = next((root / "mc-draws" / derived).glob("negctrl_*.log"))
                log.write_bytes(log.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, log.name):
                    run_mc.write_evidence(result)

    def test_both_writers_preserve_the_executed_source_deck(self):
        source = "20261001-124049-5207381"
        result = reanalyze_from_logs(source)
        for writer in (run_mc.write_evidence, run_mc.write_gain_error_evidence):
            with self.subTest(writer=writer.__name__), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for folder, ext in (("netlist-snapshots", "spice"), ("records", "md")):
                    (root / folder).mkdir()
                    shutil.copyfile(CDAC_DIR / folder / f"{source}.{ext}", root / folder / f"{source}.{ext}")
                with patch.object(run_mc, "EXPERIMENT_DIR", root), patch.object(run_mc.evidence, "run_klt_yield", return_value=None):
                    record, _ = writer(result)
                expected = (root / "netlist-snapshots" / f"{source}.spice").read_bytes()
                self.assertEqual((root / "netlist-snapshots" / f"{record.stem}.spice").read_bytes(), expected)
                self.assertIn(f"DUT netlist sha256: `{hashlib.sha256(expected).hexdigest()}`", record.read_text())
                self.assertIn("- ngspice: ngspice-46", record.read_text())


class TestTargetProvenanceProse(unittest.TestCase):
    def test_fresh_and_rescored_records_identify_the_criterion_and_array_scope(self):
        for limit, label in ((CAMPAIGN_LIMIT_LSB, "historical #29 campaign criterion"),
                             (2.0, "DR-007's DRAFT INL/DNL candidate"),
                             (1.5, "caller-selected diagnostic criterion")):
            with self.subTest(limit=limit):
                prose = target_provenance_prose(limit, 0.98)
                self.assertIn(label, prose.target_desc)
                self.assertIn(f"+-{limit:g} LSB", prose.target_desc)
                for claim in (prose.claim_body, prose.fresh_claim_body):
                    self.assertIn(prose.target_desc, claim)
                    self.assertIn("per-code diagnostic", claim)
                    self.assertIn("±2.0 LSB", claim)
                    self.assertIn("0.98", claim)


class TestReanalysisProseLine(unittest.TestCase):
    """The reanalysis bullet is a mechanism description shared by every
    reanalysis mint, so it must be limit-NEUTRAL -- the **Claim** bullet
    directly above it carries the limit-keyed provenance. The pre-#912 text
    hardcoded "the candidate revised limit", which at the DRAFT 1.0 LSB
    default made the record assert (in prose, two lines below a correct
    Claim) that the run was scored against DR-007's candidate; a
    case-SENSITIVE grep for the uppercase constants missed it (issue #912
    review). These guards are case-insensitive for exactly that reason."""

    def test_is_limit_neutral(self):
        line = reanalysis_prose_line("20261001-124049-5207381")
        self.assertIn("against the target limit named above", line)
        lowered = line.lower()
        self.assertNotIn("candidate revised", lowered)
        self.assertNotIn("dr-007", lowered)

    def test_names_the_source_record(self):
        line = reanalysis_prose_line("20261001-124049-5207381")
        self.assertIn("`mc-draws/20261001-124049-5207381/`", line)
        self.assertIn(
            "`sim/cdac-array-transfer/records/20261001-124049-5207381.md`", line
        )
        self.assertIn("NO new ngspice invocation", line)


class TestKltEnvProse(unittest.TestCase):
    """klt_env_prose() must never raise and must always say something honest
    about the klt it found (or did not find); when a klt with the yield pair
    IS on PATH it names all three versions."""

    def test_never_raises_and_names_klt(self):
        prose = run_mc.klt_env_prose()
        self.assertTrue(prose)
        self.assertIn("klt", prose)

    def test_names_yield_pair_when_available(self):
        if shutil.which("klt") is None:
            self.skipTest("no klt on PATH")
        prose = run_mc.klt_env_prose()
        self.assertIn("klt yield envelope", prose)


if __name__ == "__main__":
    unittest.main()
