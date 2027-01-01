"""Offline checks for the Sky130 slot interface at a6eeddf5f875 (issue #121)."""

import unittest
from pathlib import Path

if __package__:
    from .proposal_text import visible_text
else:
    from proposal_text import visible_text

PROPOSAL = Path(__file__).resolve().parents[2] / "docs/chipalooza/challenge-4-proposal.md"
HARNESS = "a6eeddf5f875c51599c2df584be6ebd200103e89"


class TestSky130Harness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = visible_text(PROPOSAL.read_text(encoding="utf-8"))
        section = text.partition("\n### 2.2.9 ")[2].partition("\n### ")[0]
        cls.paragraphs = [
            " ".join(p.split()) for p in section.split("\n\n") if not p.startswith("|")
        ]
        cls.rows = [line for line in section.splitlines() if line.startswith("|")]

    def row_containing(self, marker):
        rows = [row for row in self.rows if marker in row]
        self.assertEqual(len(rows), 1, f"expected one §2.2.9 row for {marker}")
        return rows[0]

    def test_power_pin_guard_in_port_list_and_supply_row(self):
        ports = next((p for p in self.paragraphs if "`vdd_3v3`" in p), "")
        for name in ("vdd_3v3", "vdd_1v8", "vss_3v3", "vss_1v8"):
            self.assertIn(f"`{name}`", ports)
        condition = "only when `USE_POWER_PINS` is defined"
        self.assertIn(condition, ports)
        self.assertIn(condition, self.row_containing("§7 item 9"))

    def test_documented_defaults_and_configured_pads(self):
        # The list and prose disagree. All 46 explicit entries match the list.
        for lines, label, pad in (
            ("L51", "default", "sky130_fd_io__top_analog_pad"),
            ("L58-L59", "default", "sky130_ef_io__analog_pad"),
            ("L139-L184", "46", "sky130_fd_io__top_analog_pad"),
        ):
            with self.subTest(lines=lines):
                row = self.row_containing(f"{HARNESS}/config.txt#{lines})")
                source, value = row.strip("|").split("|")
                self.assertIn(label, source.lower())
                self.assertEqual(value.strip(), f"`{pad}`")

    def test_control_budget_and_separate_clock_reset(self):
        row = self.row_containing("`clk`")
        self.assertIn("`reset`", row)
        self.assertIn("2 of 24", row)
        self.assertIn("zero `dig_in` bits", row)
