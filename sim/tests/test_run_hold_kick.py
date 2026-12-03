"""Regression test for sim/sampling-frontend/run_hold_kick.py's deck-builder
functions -- pure text generation, no ngspice/PDK required (mirrors
sim/tests/test_harness.py's PDK-free unit-test convention; see
sim/selftest.sh stage 1/4).

Issue #296: PR #289 (issue #205) consolidated every deck-builder's own
``_preamble()`` helper onto the shared ``toolchain.deck_preamble()`` and
deleted the local ``def _preamble(...)`` from this file, but migrated only
the ``build_transient()`` call site -- leaving ``build_ac_capacitance()``
and ``build_full_load_transient()`` calling the now-undefined ``_preamble``
name. Both are live, CLI-reachable via this script's own ``argparse
choices=`` list (``cap-extract`` and ``full-load``), so the bug was a
``NameError`` the instant either experiment ran -- not caught by any
existing test because nothing actually called these two functions.

This module closes that gap by calling every ``build_*`` deck assembler in
sim/sampling-frontend/run_hold_kick.py at least once and asserting each
returns deck text, rather than raising.

``TestWriteRecordReportsOnlyTheExperimentsRun`` (issue #1177) covers the
record writer. ``-e <experiment>`` filters the measurement tables to the
experiments selected, but the ``- **Claim**``, ``- **Point/corner matrix**``
and ``## Result`` summaries used to be written unconditionally -- so a
``-e timestep --record`` run declared "Root cause: CONFIRMED", quoted a
load-sweep ``R^2 > 0.98`` and a sub-LSB full-load residual it never
measured. Three fixtures drive ``write_record()`` over synthetic result
rows with no simulator: timestep-only, full-load-only and the default
all-six selection. Output goes to a temp dir through
sim/tests/provenance_fixture.py; nothing under sim/sampling-frontend/ is
written."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
HOLD_KICK_DIR = SIM_DIR / "sampling-frontend"
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(HOLD_KICK_DIR))

import provenance_fixture  # noqa: E402
import run_hold_kick as hk  # noqa: E402


class TestDeckBuildersDoNotRaise(unittest.TestCase):
    """Every experiment's netlist-assembly function must at least run to
    completion and hand back a non-empty deck -- the class of bug #296 fixed
    (an undefined name inside the function body) is only caught by actually
    calling it, not merely importing the module."""

    def test_build_transient_returns_a_deck(self):
        deck = hk.build_transient(vinp=1.6, vinn=0.2)
        self.assertIsInstance(deck, str)
        self.assertIn(".lib", deck)
        self.assertIn(".end", deck)

    def test_build_ac_capacitance_returns_a_deck(self):
        # Regression for #296: this call site referenced the deleted
        # module-local _preamble() and raised NameError before the fix.
        bias = {node: 0.9 for node in hk.DUT_NODES}
        deck = hk.build_ac_capacitance(bias=bias, driven=["TOP_P", "TOP_N"])
        self.assertIsInstance(deck, str)
        self.assertIn(".lib", deck)
        self.assertIn("ac lin 1", deck)

    def test_build_full_load_transient_returns_a_deck(self):
        # Regression for #296: this call site also referenced the deleted
        # module-local _preamble() and raised NameError before the fix.
        deck = hk.build_full_load_transient(
            vinp=1.6, vinn=0.2, code_bits=[0] * 9,
        )
        self.assertIsInstance(deck, str)
        self.assertIn(".lib", deck)
        self.assertIn(".end", deck)


# ---------------------------------------------------------------------------
# Record writer (issue #1177)
# ---------------------------------------------------------------------------
LSB = hk.LSB_DIFF_MV_PROVISIONAL


def _metrics(se_p_mv: float, se_n_mv: float, diff_err_mv: float,
             diff_err_late_mv: float) -> dict:
    """The subset of metrics() the record writer reads."""
    return {"se_p_mv": se_p_mv, "se_n_mv": se_n_mv, "diff_err_mv": diff_err_mv,
            "diff_err_late_mv": diff_err_late_mv}


def _timestep() -> dict:
    return {"rows": [
        {"step_ps": 100.0, **_metrics(-580.0, 10.0, 590.0, 585.0)},
        {"step_ps": 10.0, **_metrics(-598.8, 12.3, 611.1, 600.0)},
    ]}


def _full_load() -> dict:
    return {"rows": [
        {"point": "common_mode", "code": "prev_code_zero", "vinp": 0.9,
         "vinn": 0.9, **_metrics(-0.0123, 0.0234, 0.0357, -0.0102)},
        {"point": "worst_case_pp", "code": "prev_code_alt", "vinp": 1.6,
         "vinn": 0.2, **_metrics(-0.0731, 0.0701, 0.0735, -0.0102)},
    ]}


def _cap_extract() -> dict:
    out: dict = {"measured": _metrics(-598.8, 12.3, 611.1, 600.0)}
    for suffix in ("end", "hold"):
        for side in ("p", "n"):
            out[f"c_island_{side}_{suffix}"] = 15.0e-15
            out[f"q_inj_{side}_{suffix}"] = -6.0e-15
            out[f"pred_dv_{side}_{suffix}"] = -6.0e-15 / 15.0e-15
    return out


def _load_sweep() -> dict:
    rows = [{"cadd_f": c, **_metrics(d, -d / 50, d, d)}
            for c, d in ((0.0, -598.8), (5e-15, -300.0), (5e-14, -50.0))]
    fits = {side: {"q_inj_c": -6.0e-15, "c_island_f": 10.0e-15,
                   "r2": r2, "pred_dv_mv": -600.0}
            for side, r2 in (("p", 0.991234), ("n", 0.987654))}
    return {"rows": rows, "fits": fits}


def _handoff() -> dict:
    """Mirrors HANDOFF_DELAYS_NS's population: the as-drawn floating
    baseline (None), the "driven throughout" sentinel (delay_ns < 0) and
    the finite float windows -- only the last of which are windows."""
    return {"rows": [
        {"delay_ns": None, "label": "floating (as-drawn)",
         **_metrics(-590.0, 11.0, 601.0, 595.0)},
        {"delay_ns": -1e9, "label": "driven throughout",
         **_metrics(-2.0, 0.5, 2.5, 2.0)},
        {"delay_ns": 0.0, "label": "float 0 ns",
         **_metrics(-45.0, 1.0, 46.0, 44.0)},
        {"delay_ns": 5.0, "label": "float 5 ns",
         **_metrics(-40.0, 1.0, 41.0, 42.0)},
    ]}


def _dead_time() -> dict:
    return {"rows": [
        {"dead_time_ns": 0.0, "bp_driven": False,
         **_metrics(-595.0, 11.5, 606.5, 600.0)},
        {"dead_time_ns": 10.0, "bp_driven": True,
         **_metrics(-35.0, 0.5, 35.5, 36.0)},
    ]}


ALL_SIX = {
    "timestep": _timestep(), "cap_extract": _cap_extract(),
    "load_sweep": _load_sweep(), "handoff": _handoff(),
    "dead_time": _dead_time(), "full_load": _full_load(),
}


class TestWriteRecordReportsOnlyTheExperimentsRun(unittest.TestCase):
    """Every summary the record writes -- the Claim, the point/corner
    matrix and the Result section -- names only the experiments present in
    ``results`` and quotes only their rows. A record must not assert a
    measurement for an experiment the invocation skipped."""

    def _record(self, results: dict) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            with provenance_fixture.fake_provenance(hk, Path(tmp)):
                with mock.patch.object(
                    hk.toolchain, "check_env",
                    return_value=hk.toolchain.CheckResult(status=0),
                ):
                    hk.write_record(dict(results, point="worst_case_pp"))
                record = Path(tmp) / "records" / f"{provenance_fixture.RECORD_ID}.md"
                return record.read_text()

    @staticmethod
    def _headings(text: str) -> list[str]:
        return [ln for ln in text.splitlines() if ln.startswith("## Experiment")]

    @staticmethod
    def _bullet(text: str, name: str) -> str:
        (line,) = [ln for ln in text.splitlines() if ln.startswith(f"- **{name}**:")]
        return line

    @staticmethod
    def _result(text: str) -> str:
        return text.split("## Result", 1)[1].split("## Environment", 1)[0]

    def test_timestep_only_record_reports_only_the_timestep_sweep(self):
        text = self._record({"timestep": _timestep()})
        self.assertEqual(
            self._headings(text),
            ["## Experiment 5: transient timestep convergence"],
        )
        self.assertIn("| 10 ps | -598.800 mV | +12.300 mV | +611.100 mV |", text)
        claim, matrix, result = (
            self._bullet(text, "Claim"), self._bullet(text, "Point/corner matrix"),
            self._result(text),
        )
        for summary in (claim, matrix):
            self.assertIn("Experiment 5 (timestep)", summary)
        self.assertIn("-598.800 mV", claim)
        self.assertIn("`worst_case_pp`", matrix)
        for summary in (claim, matrix, result):
            for absent in ("R^2", "Root cause", "CONFIRMED", "LSB", "CDAC",
                           "Experiment 1", "Experiments 1-5", "Experiment 6",
                           "full-load"):
                self.assertNotIn(absent, summary)

    def test_full_load_only_record_reports_its_measured_error_alone(self):
        text = self._record({"full_load": _full_load()})
        self.assertEqual(
            self._headings(text),
            ["## Experiment 6: full-load -- the real CDAC array attached (THE RESULT)"],
        )
        self.assertIn(
            "| worst_case_pp | prev_code_alt | -0.0731 mV | +0.0701 mV | "
            "+0.0735 mV | 0.021 | -0.0102 mV |",
            text,
        )
        claim, matrix, result = (
            self._bullet(text, "Claim"), self._bullet(text, "Point/corner matrix"),
            self._result(text),
        )
        for summary in (claim, matrix, result):
            self.assertIn("Experiment 6", summary)
            for absent in ("Root cause", "CONFIRMED", "R^2", "two independent",
                           "Experiments 1-4", "Experiment 1", "Experiments 1-5",
                           "hundreds of mV", "three orders of magnitude",
                           "isolation artifact", "the same mechanism"):
                self.assertNotIn(absent, summary)
        for summary in (claim, matrix):
            self.assertIn("Experiment 6 (full-load)", summary)
        for summary in (claim, result):
            self.assertIn("0.021 LSB", summary)
            self.assertIn(f"provisional LSB = {LSB} mV", summary)
        self.assertIn("inside the provisional differential LSB", result)
        self.assertIn(
            "Experiment 6 (full-load) covers 2 test points "
            "(common_mode/worst_case_pp) x 2 CDAC 'previous code' states "
            "(prev_code_zero/prev_code_alt), tt/27C/1.8V only",
            matrix,
        )

    def test_default_selection_preserves_the_six_experiment_record(self):
        text = self._record(ALL_SIX)
        self.assertEqual(self._headings(text), [
            "## Experiment 1: capacitance extraction of the floating island",
            "## Experiment 2: added-load sweep (independent confirmation)",
            "## Experiment 3: bottom-plate hand-off (testbench-only fix, for reference)",
            "## Experiment 4: SAMPLE/SAMPLEB dead time, with and without the hand-off",
            "## Experiment 5: transient timestep convergence",
            "## Experiment 6: full-load -- the real CDAC array attached (THE RESULT)",
        ])
        for measured in (
            "| hold | p | +15.000 fF | -6.000 fC | -400.0 mV | -598.8 mV |",
            "| 5.0 fF | -300.000 mV | +6.000 mV | -300.000 mV |",
            "| p | -6.000 fC | +10.000 fF | 0.991234 | -600.0 mV | -598.8 mV |",
            "| driven throughout | -2.000 mV | +0.500 mV | +2.500 mV | 0.71 | +2.000 mV |",
            "| float 5 ns | -40.000 mV | +1.000 mV | +41.000 mV | 11.66 | +42.000 mV |",
            "| driven | 10.0 ns | -35.000 mV | +35.500 mV | 10.10 |",
            "| 10 ps | -598.800 mV | +12.300 mV | +611.100 mV |",
            "| worst_case_pp | prev_code_alt | -0.0731 mV | +0.0701 mV | "
            "+0.0735 mV | 0.021 | -0.0102 mV |",
        ):
            self.assertIn(measured, text)
        for finding in (
            "Experiment 1's small-signal `.ac` extraction predicts a hold-bias "
            "dV of -400.0 mV (P) / -400.0 mV (N) against a measured "
            "-598.8 mV (P) / +12.3 mV (N)",
            "Experiment 2's added-load fit gives R^2 = 0.9912 (P) / 0.9877 (N)",
            "Experiment 3 sweeps 2 `BPREF_x` hand-off float windows from 0 ns "
            "to 5 ns, alongside `floating (as-drawn)` and `driven throughout`",
            "Experiment 4 sweeps SAMPLE/SAMPLEB dead time from 0 ns to 10 ns "
            "with `BPREF_x` floating and driven",
            "Experiment 5's finest step (10 ps) measures dV_TOP_P = -598.800 mV",
        ):
            self.assertIn(finding, self._bullet(text, "Claim"))
        for provenance in (
            "- **Record ID**: REC",
            "- **Netlist provenance**: design/sampling_frontend.sch (#52)",
            "- PDK: sky130A @ testing",
            f"- ngspice: {provenance_fixture.NG_VERSION}",
            f"- DUT netlist sha256: `{provenance_fixture.NETLIST_SHA}`",
            "- Toolchain check: PASS",
            "- **Supersedes**: (none)",
        ):
            self.assertIn(provenance, text)
        result = self._result(text)
        self.assertIn("Root cause: CONFIRMED", result)
        self.assertIn("R^2 = 0.9912 (P) / 0.9877 (N)", result)
        self.assertIn("0.021 LSB", result)
        self.assertIn(
            "170.3 LSB single-ended droop (+598.8 mV) that Experiment 2 "
            "(load-sweep) measures at its as-drawn, zero-modification baseline",
            result,
        )
        self.assertIn("170.3 LSB single-ended, +598.8 mV, Experiment 2 "
                      "(load-sweep)'s baseline", result)
        self.assertNotIn("Acceptance-criteria bookkeeping", text)
        self.assertNotIn("Feed into #55", text)

    def test_full_load_with_dead_time_attributes_the_baseline_it_ran(self):
        """With Experiment 4 the only isolated experiment present, the
        as-drawn droop the full-load result is compared against is
        Experiment 4's own baseline row -- never Experiment 2's or 3's."""
        text = self._record({"dead_time": _dead_time(), "full_load": _full_load()})
        claim, matrix, result = (
            self._bullet(text, "Claim"), self._bullet(text, "Point/corner matrix"),
            self._result(text),
        )
        for summary in (claim, matrix, result):
            self.assertNotIn("Root cause", summary)
            for absent in ("Experiment 1", "Experiment 2", "Experiment 3",
                           "Experiment 5", "Experiments 1-5", "R^2"):
                self.assertNotIn(absent, summary)
        self.assertIn("Experiments 4 (dead-time) and 6 (full-load)", claim)
        self.assertIn("169.2 LSB single-ended droop (+595.0 mV) that Experiment 4 "
                      "(dead-time) measures", result)
        self.assertIn("169.2 LSB single-ended, +595.0 mV, Experiment 4 "
                      "(dead-time)'s baseline", result)

    def test_root_cause_needs_both_methods_and_stops_there(self):
        """Experiments 1 and 2 alone support the two-method root-cause
        paragraph, with the fit values from their rows -- and nothing about
        the full-load residual, which was not measured."""
        text = self._record(
            {"cap_extract": _cap_extract(), "load_sweep": _load_sweep()}
        )
        claim, result = self._bullet(text, "Claim"), self._result(text)
        self.assertIn("Root cause: CONFIRMED", result)
        self.assertIn("R^2 = 0.9912 (P) / 0.9877 (N)", result)
        self.assertIn("R^2 = 0.9912 (P) / 0.9877 (N)", claim)
        for summary in (claim, result):
            for absent in ("LSB", "CDAC", "full-load", "Experiment 5",
                           "Experiment 6", "Experiments 1-5"):
                self.assertNotIn(absent, summary)

    def test_one_method_alone_draws_no_root_cause(self):
        for lone in ({"cap_extract": _cap_extract()}, {"load_sweep": _load_sweep()}):
            with self.subTest(lone=list(lone)):
                result = self._result(self._record(lone))
                self.assertNotIn("Root cause", result)
                self.assertIn("draws none that needs an experiment this "
                              "invocation skipped", result)

    def test_diagnostics_only_record_names_both_and_draws_no_conclusion(self):
        text = self._record({"handoff": _handoff(), "dead_time": _dead_time()})
        self.assertIn(
            "Experiments 3 (handoff) and 4 (dead-time) at `worst_case_pp` "
            "(tt/27C/1.8V) only -- these are mechanism-isolating diagnostics",
            self._bullet(text, "Point/corner matrix"),
        )
        self.assertEqual(
            self._result(text).strip(),
            "This record ran only Experiments 3 (handoff) and 4 (dead-time): "
            "its conclusions are confined to the experiment sections above, "
            "and it draws none that needs an experiment this invocation skipped.",
        )

    def test_no_path_under_the_real_experiment_dir_is_written(self):
        """sim/ evidence is append-only; these fixtures must mint nothing."""
        before = sorted(p.name for p in (hk.EXPERIMENT_DIR / "records").iterdir())
        self._record(ALL_SIX)
        after = sorted(p.name for p in (hk.EXPERIMENT_DIR / "records").iterdir())
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
