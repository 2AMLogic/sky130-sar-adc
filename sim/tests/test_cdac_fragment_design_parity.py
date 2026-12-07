"""Parity between the CDAC bench fragment's capacitors and the design netlist.

WHAT IS PINNED HERE
-------------------
`run_transfer.check_structural_sizing()` is an exact per-instance census, but
its only input is the bench fragment
(`sim/cdac-array-transfer/testbench/tb_cdac_array_transfer.spice`). Its
expected set is built from the ratified constants, not from the design. Without
this file nothing compares the fragment's replica to `design/sar_adc_top.spice`,
so an edit to the design alone (a changed `MF` on a bit, a dropped termination
unit) would leave the census green.

This test reads the design's own CDAC capacitor cards (`XCp0`-`XCp8`,
`XCn0`-`XCn8`, `XCp_term`, `XCn_term`) and requires every code/side copy in the
fragment to carry the same model, nodes-by-role, `W`, `L`, `MF` and `m`.
Pure text parsing; no ngspice or PDK needed.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
CDAC_DIR = SIM_DIR / "cdac-array-transfer"
DESIGN = REPO_ROOT / "design" / "sar_adc_top.spice"
FRAGMENT = CDAC_DIR / "testbench" / "tb_cdac_array_transfer.spice"
MODEL = "sky130_fd_pr__cap_mim_m3_1"
BITS = range(9)


def _cards(text: str) -> list[list[str]]:
    # SPICE is case-insensitive; '+' continues a card; ';'/'$' start comments.
    text = re.sub(r"(?m)[;$].*$|^\s*\*[^\n]*", "", text.lower())
    out = []
    for card in re.sub(r"\n[ \t]*\+", " ", text).splitlines():
        fields = re.sub(r"\s*=\s*", "=", card).split()
        if fields:
            out.append(fields)
    return out


def _params(fields: list[str]) -> dict[str, list[str]]:
    params: dict[str, list[str]] = {}
    for token in fields[4:]:
        key, eq, value = token.partition("=")
        if eq:
            params.setdefault(key, []).append(value)
    return params


def _signature(fields: list[str]):
    """(model, w, l, mf, m) with every parameter required exactly once."""
    params = _params(fields)
    sig = [fields[3] if len(fields) > 3 else None]
    for key in ("w", "l", "mf", "m"):
        values = params.get(key, [])
        sig.append(float(values[0]) if len(values) == 1 else None)
    return tuple(sig)


def design_signatures(design_text: str) -> dict[tuple[str, str], tuple]:
    """{(side, 'bit<i>' | 'term'): signature}, requiring each card exactly once."""
    found: dict[tuple[str, str], tuple] = {}
    counts: dict[tuple[str, str], int] = {}
    for fields in _cards(design_text):
        match = re.fullmatch(r"xc([pn])(?:(\d+)|_term)", fields[0])
        if not match or MODEL not in fields:
            continue
        key = (match.group(1), f"bit{match.group(2)}" if match.group(2) else "term")
        counts[key] = counts.get(key, 0) + 1
        found[key] = _signature(fields)
    dupes = sorted(k for k, n in counts.items() if n > 1)
    if dupes:
        raise AssertionError(f"duplicate design CDAC cards: {dupes}")
    return found


def fragment_signatures(fragment_text: str) -> dict[tuple[str, str, str], tuple]:
    """{(code, side, 'bit<i>' | 'term'): signature} for the fragment's capacitors."""
    found: dict[tuple[str, str, str], tuple] = {}
    for fields in _cards(fragment_text):
        match = re.fullmatch(r"xc_(\d+)([pn])(\d)|xterm_(\d+)([pn])", fields[0])
        if not match or MODEL not in fields:
            continue
        if match.group(1) is not None:
            key = (match.group(1), match.group(2), f"bit{match.group(3)}")
        else:
            key = (match.group(4), match.group(5), "term")
        if key in found:
            raise AssertionError(f"duplicate fragment capacitor {fields[0]}")
        found[key] = _signature(fields)
    return found


def parity_problems(design_text: str, fragment_text: str) -> list[str]:
    design = design_signatures(design_text)
    expected_keys = {(s, f"bit{i}") for s in "pn" for i in BITS} | {(s, "term") for s in "pn"}
    problems = []
    for key in sorted(expected_keys - design.keys()):
        problems.append(f"design is missing CDAC capacitor {key}")
    for key in sorted(design.keys() - expected_keys):
        problems.append(f"design has unexpected CDAC capacitor {key}")
    fragment = fragment_signatures(fragment_text)
    if not fragment:
        problems.append("fragment has no CDAC capacitors")
    codes = {code for code, _, _ in fragment}
    for code in sorted(codes, key=int):
        for side, slot in sorted(expected_keys):
            got = fragment.get((code, side, slot))
            want = design.get((side, slot))
            if got != want:
                problems.append(f"code {code} side {side} {slot}: fragment {got} != design {want}")
    return problems


class TestCdacFragmentMatchesDesign(unittest.TestCase):
    def setUp(self):
        self.design = DESIGN.read_text()
        self.fragment = FRAGMENT.read_text()

    def test_committed_fragment_matches_design_capacitors(self):
        # Anti-vacuity half: the real files must parse to a full, matching set.
        self.assertEqual(parity_problems(self.design, self.fragment), [])
        self.assertEqual(len(design_signatures(self.design)), 20)

    def test_design_bit_weight_drift_fails(self):
        mutated = self.design.replace(
            "XCp3 BOT_p3 TOP_P sky130_fd_pr__cap_mim_m3_1 W=1.9000 L=1.9000 MF=8 m=8",
            "XCp3 BOT_p3 TOP_P sky130_fd_pr__cap_mim_m3_1 W=1.9000 L=1.9000 MF=7 m=7")
        self.assertNotEqual(mutated, self.design)
        self.assertTrue(parity_problems(mutated, self.fragment))

    def test_design_dropped_termination_fails(self):
        mutated = re.sub(r"(?m)^XCn_term .*\n", "", self.design)
        self.assertNotEqual(mutated, self.design)
        self.assertTrue(any("missing" in p for p in parity_problems(mutated, self.fragment)))

    def test_design_plate_size_drift_fails(self):
        mutated = self.design.replace("XCp8 BOT_p8 TOP_P sky130_fd_pr__cap_mim_m3_1 W=1.9000",
                                      "XCp8 BOT_p8 TOP_P sky130_fd_pr__cap_mim_m3_1 W=2.0000")
        self.assertNotEqual(mutated, self.design)
        self.assertTrue(parity_problems(mutated, self.fragment))

    def test_fragment_drift_fails(self):
        mutated = self.fragment.replace("MF=256 m=256", "MF=255 m=255", 1)
        self.assertNotEqual(mutated, self.fragment)
        self.assertTrue(parity_problems(self.design, mutated))


if __name__ == "__main__":
    unittest.main()
