"""Unit coverage for `layout/comparator/pex/run_pex.py`'s AC4 record block
(issue #1142) -- pure stdlib, no `klt`/PDK/ngspice: the committed JSON
envelopes of one PEX record are replayed through `analyse()` and
`write_record()` into a temporary directory, so the test mints no evidence
(same PDK-free unit-test convention as sim/tests/test_pex_flow.py).

These live under sim/tests/ because that is this repo's only unittest root
(`npm run test:unit` discovers from there), not because this record writer
belongs to the simulation harness -- it renders `layout/` evidence.

Why this exists
---------------
AC4 publishes the grid's worst routing-driven offset as a percentage of the
device-mismatch-only offset's mean and stdev. The writer then divided by
that same worst offset to state the comparison in reverse, chose a
magnitude phrase from the resulting multiples, and always closed with a
standing engineering verdict and a floorplan recommendation. Two defects
came with that shape:

* a worst offset of exactly 0 mV raised `ZeroDivisionError` before the
  record was written;
* the verdict did not follow the measurement: a 100 mV worst offset
  (283.768% of the mean, 103.008% of the stdev) was still called
  "noise ... not material", followed by "No floorplan change is warranted".

The operator ruling on #1142 (option `a`) keeps the measurements -- worst
corner, signed offset, mismatch reference, both percentages -- and leaves
the floorplan judgment to the reviewer. The tests replay the committed
record `layout/comparator/reports/20261121-103712-a71fe14a` (append-only;
its envelopes are the inputs) and drive the same writer with the issue's
two synthetic worst offsets. Restoring the reciprocal calculation, the
magnitude phrase or the verdict turns them red.

Earlier records keep their recorded engineering judgment: this module
writes only to a temporary directory, never under `layout/`.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RECORD_DIR = (
    REPO_ROOT / "layout" / "comparator" / "reports" / "20261121-103712-a71fe14a"
)
LAYOUT_ID = "20261027-183338-b96026c2"

RUNNER = REPO_ROOT / "layout" / "comparator" / "pex" / "run_pex.py"
_spec = importlib.util.spec_from_file_location("run_pex_under_test", RUNNER)
run_pex = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = run_pex
_spec.loader.exec_module(run_pex)

KEPT_MEASUREMENTS = (
    (
        "**Worst-case input-referred parasitic-driven offset across the ratified "
        "grid: -1.07481 mV**"
    ),
    "worst-case at `tt/vdd=1.620_vinn=0.810_vinp=0.810V/27C`",
    (
        "device-mismatch-only offset "
        "`sim/comparator-decision/records/20260821-071918-433a294.md` reports "
        "(`tt_mm`, N=16, seed=1): mean **35.24 mV**, stdev **97.08 mV**"
    ),
    (
        "The worst-case magnitude 1.07481 mV is 3.050% of the mismatch record's mean "
        "and 1.107% of its stdev"
    ),
)

VERDICT_PHRASES = (
    "i.e. the mean is",
    "Conclusion at the ratified grid",
    "not material",
    "noise against the device-mismatch term",
    "orders of magnitude",
    "x smaller",
    "x larger",
    "floorplan",
)


def _results() -> dict:
    return {
        tag: json.loads((RECORD_DIR / f"pex_{tag}.json").read_text())
        for tag in ("zero", "cal")
    }


def _synthetic(offset_mv: float) -> dict:
    """The committed analysis with every corner's offset replaced -- the only
    input the issue varies."""
    analysis = run_pex.analyse(_results())
    for entry in analysis.values():
        entry["parasitic_offset_mv"] = offset_mv
    return analysis


def _render(analysis: dict) -> str:
    """`write_record` over the committed envelopes and *analysis*, in a
    temporary directory named like the committed record; returns record.md."""
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / RECORD_DIR.name
        work.mkdir()
        shutil.copy(RECORD_DIR / "comparator.pex-extract.spice", work)
        extract_json = json.loads((RECORD_DIR / "extract.json").read_text())
        path = run_pex.write_record(work, LAYOUT_ID, extract_json, _results(), analysis)
        return path.read_text()


def _section(text: str, heading: str, next_heading: str) -> str:
    return text[text.index(heading) : text.index(next_heading)]


def _ac4(body: str) -> str:
    return _section(body, "## AC4", "## Files")


class _RecordTestCase(unittest.TestCase):
    def assert_no_verdict(self, ac4: str) -> None:
        for phrase in VERDICT_PHRASES:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, ac4)


class TestCommittedEnvelopesReplay(_RecordTestCase):
    def setUp(self) -> None:
        self.committed = (RECORD_DIR / "record.md").read_text()
        self.replayed = _render(run_pex.analyse(_results()))

    def test_ac3_renders_exactly_as_committed(self):
        self.assertEqual(
            _section(self.replayed, "## AC3", "## AC4"),
            _section(self.committed, "## AC3", "## AC4"),
        )

    def test_kept_measurements_match_the_record(self):
        for measurement in KEPT_MEASUREMENTS:
            with self.subTest(measurement=measurement):
                self.assertIn(measurement, self.committed)
                self.assertIn(measurement, self.replayed)

    def test_reciprocal_and_verdict_are_gone(self):
        self.assert_no_verdict(_ac4(self.replayed))


class TestSyntheticWorstOffset(_RecordTestCase):
    def test_100mv_renders_both_percentages_and_no_verdict(self):
        ac4 = _ac4(_render(_synthetic(100.0)))
        self.assertIn(
            "**Worst-case input-referred parasitic-driven offset across the ratified "
            "grid: +100.00000 mV**",
            ac4,
        )
        self.assertIn(
            "- The worst-case magnitude 100.00000 mV is 283.768% of the mismatch "
            "record's mean and 103.008% of its stdev.",
            ac4.splitlines(),
        )
        self.assert_no_verdict(ac4)

    def test_0mv_renders_two_zero_percentages_and_no_verdict(self):
        ac4 = _ac4(_render(_synthetic(0.0)))
        self.assertIn(
            "**Worst-case input-referred parasitic-driven offset across the ratified "
            "grid: +0.00000 mV**",
            ac4,
        )
        self.assertIn(
            "- The worst-case magnitude 0.00000 mV is 0.000% of the mismatch "
            "record's mean and 0.000% of its stdev.",
            ac4.splitlines(),
        )
        self.assert_no_verdict(ac4)


if __name__ == "__main__":
    unittest.main()
