"""PDK-free tests for the `regen-corners` record writer's control verdicts
(issue #1083).

The failure class: a report that states more than its data shows. A
Vindiff = 0 mV reset-integrity control with no pre-edge waveform classifies
`NO-DATA`, yet `write_regen_corners_evidence()` grouped every control other
than `CONTROL-OK` together. That absent sample was written up as
**NOT HELD**, the record's Overall line read FAIL (DESIGN FINDING), and the
body carried a fixed explanation of a latch wiring the current testbench no
longer has (issue #175 returned the latch NMOS sources to DIP/DIN) plus a
proposed repair for it.

These tests pin the corrected contract by driving the real writer over
synthetic `RegenCornerPoint`s:

  - only a MEASURED reset violation (`RESET-NOT-HELD`) reports reset loss;
  - an absent sample (`NO-DATA`) is missing coverage and prevents a PASS;
  - a held control with a decided input still reports its delay.

No ngspice and no PDK: provenance is stubbed into a temp dir through
sim/tests/provenance_fixture.py, and the last test holds from the outside
that nothing under sim/comparator-decision/ is minted or edited.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "tests"))
sys.path.insert(0, str(SIM_DIR / "comparator-decision"))

import provenance_fixture  # noqa: E402
from comparator_campaigns import regen_corners as cd_regen_corners  # noqa: E402

#: Sentences of the writer's former built-in diagnosis: a fixed explanation
#: of the pre-#175 latch wiring, its consequence for the ADC and a proposed
#: repair. None of it describes the current testbench, so none of it may be
#: printed again, whatever the data shows.
OBSOLETE_DIAGNOSIS = (
    "Mechanism, read off this same data",
    "tied directly to GND",
    "XM_LATN_P",
    "UNSTABLE equilibrium",
    "Consequence for the ADC",
    "Not fixed here",
    "textbook remedy",
    "clocked internal node",
)

#: The three applied-input columns, in the writer's own table order.
INPUTS_MV = cd_regen_corners.CORNERS_VINDIFF_SWEEP_MV[1:]
DECIDED_DELAYS_NS = (1.3975, 1.1575, 0.8325)
WINDOW_NS = cd_regen_corners.CORNERS_EVALUATE_NS
RESET_NS = cd_regen_corners.RESET_NS


def _point(vindiff_mv, corner="tt", temp_c=27.0, supply_v=1.8, *, regen_ns=None,
           pre=None, final=None, onset=None, idd=None):
    return cd_regen_corners.RegenCornerPoint(
        corner=corner, temp_c=temp_c, supply_v=supply_v, vindiff_mv=vindiff_mv,
        regen_time_ns=regen_ns, log_text="synthetic",
        pre_edge_diff_v=pre, final_diff_v=final,
        reset_divergence_onset_ns=onset, reset_static_idd_a=idd,
    )


def _held_control(corner="tt", temp_c=27.0):
    return _point(0.0, corner, temp_c, pre=0.0, final=0.0, idd=0.0)


def _decided_inputs(corner="tt", temp_c=27.0):
    """A corner whose reset held at every applied input and whose latch
    decided each time."""
    return [
        _point(v, corner, temp_c, regen_ns=d, pre=0.0, final=1.8)
        for v, d in zip(INPUTS_MV, DECIDED_DELAYS_NS)
    ]


def _violated_corner(corner="tt", temp_c=-40.0):
    """A control that separated during reset, by -1.4892 V at 2.746 ns, and
    whose three applied-input runs did the same."""
    separated = {"pre": -1.4892, "onset": 2.746, "final": -1.4892}
    return [
        _point(0.0, corner, temp_c, idd=623.39e-6, **separated),
        *(_point(v, corner, temp_c, **separated) for v in INPUTS_MV),
    ]


def _only_line(text: str, needle: str) -> str:
    """The one record line containing `needle` -- a second match means the
    writer said the same thing twice."""
    lines = [line for line in text.splitlines() if needle in line]
    if len(lines) != 1:
        raise AssertionError(f"{len(lines)} lines contain {needle!r}: {lines}")
    return lines[0]


class TestRegenCornersControlVerdicts(unittest.TestCase):
    def _write(self, points) -> str:
        with TemporaryDirectory() as tmp:
            with provenance_fixture.fake_provenance(cd_regen_corners, Path(tmp)):
                text = cd_regen_corners.write_regen_corners_evidence(points).read_text()
        self.assertNotIn("\n\n\n", text, "paragraphs are separated by one blank line")
        return text

    def assert_no_obsolete_diagnosis(self, text: str) -> None:
        found = [phrase for phrase in OBSOLETE_DIAGNOSIS if phrase in text]
        self.assertEqual(found, [], "obsolete latch diagnosis is back in the report")

    def test_missing_control_sample_is_coverage_not_reset_loss(self):
        text = self._write([_point(0.0), *_decided_inputs()])

        overall = _only_line(text, "- **Overall**:")
        self.assertIn(
            f"INCOMPLETE (3/3 input-driven points decided within the {WINDOW_NS}ns "
            "evaluate window; 0/1 reset-integrity controls held; "
            "1/1 control points produced no pre-edge sample)", overall)
        self.assertNotIn("PASS", overall)
        self.assertNotIn("FAIL", overall)

        self.assertIn("| `tt_27c_1.80v` | n/a | n/a | n/a | **NO-DATA** |", text)
        self.assertIn("**Reset-integrity coverage is incomplete.** 1 of 1 control points "
                      "produced no pre-edge sample (`tt_27c_1.80v`).", text)
        self.assertIn("missing coverage, not a measured reset loss", text)

        self.assertNotIn("**NOT HELD**", text)
        self.assertNotIn("reset-not-held run", text)
        self.assertNotIn("Earliest observed divergence", text)
        self.assert_no_obsolete_diagnosis(text)

    def test_measured_violation_is_reported_as_reset_loss(self):
        text = self._write(_violated_corner())

        overall = _only_line(text, "- **Overall**:")
        self.assertIn("FAIL (DESIGN FINDING) -- the reset-integrity control fails at "
                      "1 of 1 ratified corner points (`tt_-40c_1.80v`)", overall)
        self.assertIn("1 of 1 corner points show at least one reset-not-held run "
                      "(3 of 3 input-driven runs)", overall)
        self.assertIn("A PVT-complete decision-delay figure therefore does not exist "
                      "yet and is NOT reported by this record", overall)
        self.assertNotIn("produced no pre-edge sample", overall)

        self.assertIn("| `tt_-40c_1.80v` | -1.4892 | 2.746 | 623.39 | **NOT HELD** |", text)
        self.assertIn("Earliest observed divergence: `tt_-40c_1.80v` at t = 2.746 ns into "
                      f"a {RESET_NS} ns reset phase, reaching -1.4892 V by the evaluate edge.",
                      text)
        self.assertIn("| `tt_-40c_1.80v` | RESET-NOT-HELD | RESET-NOT-HELD | RESET-NOT-HELD |",
                      text)

        self.assertNotIn("**NO-DATA**", text)
        self.assertNotIn("coverage is incomplete", text)
        self.assert_no_obsolete_diagnosis(text)

    def test_held_control_with_a_decided_input_still_reports_its_delay(self):
        text = self._write([_held_control(), *_decided_inputs()])

        overall = _only_line(text, "- **Overall**:")
        self.assertIn(f"PASS (3/3 input-driven points decided within the {WINDOW_NS}ns "
                      "evaluate window; 1/1 reset-integrity controls held)", overall)
        self.assertNotIn("INCOMPLETE", overall)
        self.assertNotIn("FAIL", overall)
        self.assertNotIn("no pre-edge sample", overall)

        self.assertIn("| `tt_27c_1.80v` | +0.0000 | -- (never) | 0.00 | HELD |", text)
        self.assertIn("**Binding corner (slowest of the 3 decided input-driven "
                      "points)**: `tt_27c_1.80v` at Vindiff = +0.5000 mV, decision delay "
                      "1.3975 ns", text)
        self.assertIn("Each of those points passed its own pre-edge reset check", text)
        self.assertNotIn("reset control held", text)
        self.assertIn("| `tt_27c_1.80v` | 1.3975 | 1.1575 | 0.8325 |", text)
        self.assert_no_obsolete_diagnosis(text)

    def test_only_the_measured_violation_is_named_as_reset_loss(self):
        """The reproduction from the issue: a missing sample and a measured
        violation in one record. The missing point must not swell the reset
        finding, and the delays measured beside it must not be dropped."""
        text = self._write([_point(0.0), *_decided_inputs(), *_violated_corner()])

        overall = _only_line(text, "- **Overall**:")
        self.assertIn("FAIL (DESIGN FINDING) -- the reset-integrity control fails at "
                      "1 of 2 ratified corner points (`tt_-40c_1.80v`).", overall)
        self.assertIn("1 of 2 control points produced no pre-edge sample "
                      "(`tt_27c_1.80v`) -- missing coverage, not a reset finding.", overall)

        self.assertIn("| `tt_27c_1.80v` | n/a | n/a | n/a | **NO-DATA** |", text)
        self.assertIn("| `tt_-40c_1.80v` | -1.4892 | 2.746 | 623.39 | **NOT HELD** |", text)
        self.assertIn("| `tt_27c_1.80v` | 1.3975 | 1.1575 | 0.8325 |", text)
        self.assertIn("| `tt_-40c_1.80v` | RESET-NOT-HELD | RESET-NOT-HELD | RESET-NOT-HELD |",
                      text)
        divergence = _only_line(text, "Earliest observed divergence")
        self.assertIn("`tt_-40c_1.80v` at t = 2.746 ns", divergence)
        self.assertNotIn("tt_27c", divergence)
        self.assert_no_obsolete_diagnosis(text)

    def test_input_runs_that_separate_under_a_held_control_are_still_named(self):
        """The 'necessary, not sufficient' reading rests on measured input
        runs, not on the removed wiring explanation: it must survive the
        removal and still name the corner whose control held."""
        separated = {"pre": -1.1794, "onset": 0.0, "final": -1.1794}
        text = self._write([
            _held_control("fs"),
            _violated_corner()[0],
            _point(0.5, "fs", **separated),
            _point(10.0, "fs", **separated),
        ])

        self.assertIn("**A held control is necessary, not sufficient.** 1 corner point "
                      "passes the Vindiff = 0 mV control yet still fail with an input "
                      "applied (`fs_27c_1.80v`)", text)
        self.assertIn("At those points the divergence onset is t = 0.000 ns", text)
        self.assertIn("Worst case here: `fs_27c_1.80v` with +0.5000 mV applied starts "
                      "the evaluate phase at -1.1794 V -- committed AGAINST the applied "
                      "input.", text)
        self.assert_no_obsolete_diagnosis(text)

    def test_nothing_is_minted_under_the_real_experiment_dir(self):
        """`sim/` evidence is append-only; these tests must mint nothing."""
        experiment = cd_regen_corners.EXPERIMENT_DIR

        def state():
            return sorted(
                (str(p.relative_to(experiment)), p.stat().st_size, p.stat().st_mtime_ns)
                for sub in ("records", "corners", "netlist-snapshots")
                for p in (experiment / sub).rglob("*")
                if p.is_file()
            )

        before = state()
        for points in (
            [_point(0.0), *_decided_inputs()],
            _violated_corner(),
            [_held_control(), *_decided_inputs()],
        ):
            self._write(points)
        self.assertEqual(state(), before)


if __name__ == "__main__":
    unittest.main()
