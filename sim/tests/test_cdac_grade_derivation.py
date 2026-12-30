"""LSB derivation and structural sampling-cap grade (#1021). No PDK needed."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

CDAC_DIR = Path(__file__).resolve().parent.parent / "cdac-array-transfer"
sys.path.insert(0, str(CDAC_DIR))

import grade_derivation as gd  # noqa: E402


class GradeDerivationTest(unittest.TestCase):
    def setUp(self):
        self.values = gd.ratified_values(gd.SPEC.read_text())
        self.design = gd.DESIGN.read_text()

    def census(self, design):
        return gd.design_census(design, self.values["side_um"], self.values["positions"])

    def test_committed_tree_passes(self):
        result = gd.evaluate()
        self.assertTrue(result["lsb_ok"])
        self.assertTrue(result["cap_ok"], result)
        self.assertEqual([round(lsb, 4) for _, lsb in result["table"]], [3.1641, 3.5156, 3.8672])

    def test_wrong_resolution_fails_the_derivation(self):
        self.assertFalse(gd.lsb_derivation(dict(self.values, n_bits=9))[0])

    def test_unratified_row_is_refused(self):
        spec = gd.SPEC.read_text().replace("**RATIFIED**", "DRAFT")
        with self.assertRaises(ValueError):
            gd.ratified_values(spec)

    def test_design_census_rejects_changed_plate_weight_or_population(self):
        card = "XCp3 BOT_p3 TOP_P sky130_fd_pr__cap_mim_m3_1 W=1.9000 L=1.9000 MF=8 m=8"
        self.assertIn(card, self.design)
        for bad in (card.replace("W=1.9000", "W=1.8980"), card.replace("m=8", "m=7"),
                    "", f"{card}\n{card}"):
            with self.subTest(bad=bad):
                self.assertTrue(self.census(self.design.replace(card, bad)))


if __name__ == "__main__":
    unittest.main()
