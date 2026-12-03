"""run_mc_klt.py's pre-submit request validation (issue #1118 review): the
fleet driver must refuse a submit whose saved requests differ from the
requested n/seed, and the saved decks must hold one array per draw."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "cdac-array-transfer"))

import run_mc_klt  # noqa: E402


def _write(d: Path, n: int, seed: int, control_seed: int | None = None):
    for name, sd in ((run_mc_klt.FIXED_REQUEST, seed), (run_mc_klt.CONTROL_REQUEST, control_seed or seed)):
        (d / name).write_text(json.dumps({"monte_carlo": {"n": n, "seed": sd}}))


class TestValidateRequests(unittest.TestCase):
    def test_matching_request_has_no_problems(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42)
            self.assertEqual(run_mc_klt.validate_requests(4, 42, Path(t)), [])

    def test_n_and_seed_mismatch_are_both_reported_per_request(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 368, 1)
            problems = run_mc_klt.validate_requests(1, 42, Path(t))
            self.assertEqual(len(problems), 2)
            self.assertTrue(all("n=368 seed=1" in p and "--n 1 --seed 42" in p for p in problems))

    def test_control_seed_drift_is_caught_and_missing_files_reported(self):
        with tempfile.TemporaryDirectory() as t:
            _write(Path(t), 4, 42, control_seed=7)
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 1)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(len(run_mc_klt.validate_requests(4, 42, Path(t))), 2)


class TestBodiesAreSingleArray(unittest.TestCase):
    def test_nominal_and_control_bodies_hold_20_cap_instances_and_distinct_spellings(self):
        nom, ctl = run_mc_klt.fixed_body_text(), run_mc_klt.control_body_text()
        for text in (nom, ctl):
            self.assertEqual(sum(1 for l in text.splitlines() if l.startswith(("Xc_", "Xterm_"))), 20)
        self.assertEqual(sum(1 for l in nom.splitlines() if not l.startswith("*") and " MF=" in l), 0)
        self.assertEqual(sum(1 for l in ctl.splitlines() if not l.startswith("*") and " mult=" in l), 0)

    def test_measure_cards_cover_every_code_on_both_sides_at_distinct_times(self):
        ms = run_mc_klt.measurements()
        self.assertEqual(len(ms), 2 * len(run_mc_klt.run_mc.CODES_MC))
        self.assertEqual(len({m["spice"].split("AT=")[1] for m in ms if "vtop_p_" in m["name"]}), len(run_mc_klt.run_mc.CODES_MC))


if __name__ == "__main__":
    unittest.main()
