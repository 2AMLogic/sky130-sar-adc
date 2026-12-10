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

This test reads EVERY unit-cap card inside the design's `cdac_array`
subcircuit, whatever its instance name, and classifies it by its actual plate
nets (top plate -> side, bottom plate -> bit slot or the VREFN termination);
a cap on an unexpected net or a cross-connected side is a problem, and the
per-side population must be exactly 512 unit caps. Every code/side copy in the
fragment must then carry the same model, `W`, `L`, `MF` and `m`, classified
from its own nets the same way.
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


def _cap_role(top: str, bottom: str, top_re: str, bot_re: str):
    """(key, problem) from a capacitor's ACTUAL plate nets, never its name.

    key = (side, slot): side comes from the top-plate net, slot from the
    bottom-plate net ('term' for VREFN, 'bit<i>' for the bit's own BOT net).
    A bottom net whose side letter disagrees with the top plate (a
    cross-connected cap) is reported as a problem.
    """
    t = re.fullmatch(top_re, top)
    if not t:
        return None, f"top plate on unexpected net {top!r}"
    side = t.group("side")
    if bottom == "vrefn":
        return (t.groupdict().get("code"), side, "term"), None
    b = re.fullmatch(bot_re, bottom)
    if not b:
        return None, f"bottom plate on unexpected net {bottom!r}"
    if b.group("side") != side or b.groupdict().get("code") != t.groupdict().get("code"):
        return None, f"bottom net {bottom!r} is cross-connected to top net {top!r}"
    return (t.groupdict().get("code"), side, f"bit{b.group('bit')}"), None


def _cdac_array_body(design_text: str) -> str:
    match = re.search(r"(?ims)^\.subckt\s+cdac_array\b.*?^\.ends\b", design_text)
    if not match:
        raise AssertionError("design has no cdac_array subcircuit")
    return match.group(0)


def design_signatures(design_text: str) -> dict[tuple[str, str], tuple]:
    """{(side, 'bit<i>' | 'term'): (signature, top, bottom)} for EVERY unit-cap
    card in `cdac_array`, whatever its instance name, keyed by its connections."""
    found: dict[tuple[str, str], tuple] = {}
    problems: list[str] = []
    for fields in _cards(_cdac_array_body(design_text)):
        if not fields[0].startswith("x") or MODEL not in fields or len(fields) < 4:
            continue
        key, problem = _cap_role(fields[2], fields[1], r"top_(?P<side>[pn])",
                                 r"bot_(?P<side>[pn])(?P<bit>\d)")
        if problem:
            problems.append(f"{fields[0]}: {problem}")
            continue
        key = key[1:]
        if key in found:
            problems.append(f"{fields[0]}: duplicate capacitor for {key}")
            continue
        found[key] = _signature(fields)
    if problems:
        raise AssertionError("design CDAC capacitor problems: " + "; ".join(problems))
    return found


def fragment_signatures(fragment_text: str) -> dict[tuple[str, str, str], tuple]:
    """{(code, side, 'bit<i>' | 'term'): signature}, keyed by actual plate nets."""
    found: dict[tuple[str, str, str], tuple] = {}
    problems: list[str] = []
    for fields in _cards(fragment_text):
        if not fields[0].startswith("x") or MODEL not in fields or len(fields) < 4:
            continue
        key, problem = _cap_role(fields[2], fields[1], r"top_(?P<code>\d+)(?P<side>[pn])",
                                 r"bot_(?P<code>\d+)(?P<side>[pn])(?P<bit>\d)")
        if problem:
            problems.append(f"{fields[0]}: {problem}")
            continue
        if key in found:
            problems.append(f"{fields[0]}: duplicate capacitor for {key}")
            continue
        found[key] = _signature(fields)
    if problems:
        raise AssertionError("fragment CDAC capacitor problems: " + "; ".join(problems))
    return found


def parity_problems(design_text: str, fragment_text: str) -> list[str]:
    try:
        design = design_signatures(design_text)
    except AssertionError as exc:
        return [str(exc)]
    expected_keys = {(s, f"bit{i}") for s in "pn" for i in BITS} | {(s, "term") for s in "pn"}
    problems = []
    for key in sorted(expected_keys - design.keys()):
        problems.append(f"design is missing CDAC capacitor {key}")
    for key in sorted(design.keys() - expected_keys):
        problems.append(f"design has unexpected CDAC capacitor {key}")
    # Per-side population straight from the design: 512 unit caps on each top plate.
    for side in "pn":
        total = sum(int(sig[4]) for (s, _), sig in design.items() if s == side and sig[4])
        if total != 512:
            problems.append(f"design side {side} unit-cap population {total} != 512 (bits 1+2+...+256 plus 1 termination)")
    try:
        fragment = fragment_signatures(fragment_text)
    except AssertionError as exc:
        return problems + [str(exc)]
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

    def test_design_cross_connected_msb_fails(self):
        # XCp8's top plate moved to the other side: 256 on TOP_P, 768 on TOP_N.
        mutated = self.design.replace("XCp8 BOT_p8 TOP_P ", "XCp8 BOT_p8 TOP_N ")
        self.assertNotEqual(mutated, self.design)
        self.assertTrue(parity_problems(mutated, self.fragment))

    def test_design_extra_unit_cap_fails_whatever_its_name(self):
        # One extra 1-unit MiM inside cdac_array on the positive plate.
        anchor = "XCp_term VREFN TOP_P "
        for name in ("Xspare", "XCp_term2", "XCp9"):
            mutated = self.design.replace(
                anchor, f"{name} BOT_p0 TOP_P sky130_fd_pr__cap_mim_m3_1 W=1.9000 L=1.9000 MF=1 m=1\n" + anchor)
            self.assertNotEqual(mutated, self.design)
            self.assertTrue(parity_problems(mutated, self.fragment), name)

    def test_every_single_terminal_mutation_fails(self):
        # Swap each plate net of every bit card and both terminations.
        count = 0
        for side in "pn":
            top = "TOP_P" if side == "p" else "TOP_N"
            other = "TOP_N" if side == "p" else "TOP_P"
            for slot in [f"{i}" for i in BITS] + ["_term"]:
                bottom = f"BOT_{side}{slot}" if slot != "_term" else "VREFN"
                card = f"XC{side}{slot} {bottom} {top} "
                self.assertIn(card, self.design)
                for new in (f"XC{side}{slot} {bottom} {other} ",
                            f"XC{side}{slot} VREFP {top} ",
                            f"XC{side}{slot} {top} {bottom} "):
                    mutated = self.design.replace(card, new)
                    self.assertNotEqual(mutated, self.design)
                    self.assertTrue(parity_problems(mutated, self.fragment), new)
                    count += 1
        self.assertEqual(count, 60)

    def test_cap_outside_cdac_array_is_not_counted(self):
        # The sampling-frontend / decap MiMs live outside cdac_array and must not trip parity.
        self.assertEqual(parity_problems(self.design, self.fragment), [])

    def test_fragment_drift_fails(self):
        mutated = self.fragment.replace("MF=256 m=256", "MF=255 m=255", 1)
        self.assertNotEqual(mutated, self.fragment)
        self.assertTrue(parity_problems(self.design, mutated))


if __name__ == "__main__":
    unittest.main()
