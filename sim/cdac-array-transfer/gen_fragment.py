#!/usr/bin/env python3
"""Programmatic generator for the CDAC array transfer-characteristic
testbench fragment -- issue #29's Monte Carlo extension of #53's hand-
authored `testbench/tb_cdac_array_transfer.spice`.

WHY A GENERATOR, NOT MORE HAND-AUTHORED TEXT. #53's fragment hand-writes one
"code copy" block (27 device/source lines per side, two sides per code) for
each of 5 representative codes. Issue #29 needs many more codes -- a proper
INL/DNL Monte-Carlo campaign needs code-to-code (not just quartile-spaced)
coverage at the major-carry transitions, where a binary-weighted CDAC's worst
DNL structurally occurs -- and hand-authoring dozens of copies of the same
27-line block is exactly the kind of mechanical duplication a generator
should own instead. This module reproduces the SAME per-bit unit-cell
pattern #53's fragment uses, verified byte-for-byte against that
hand-authored file for its own 5 codes (see
sim/tests/test_cdac_fragment_gen.py) before being trusted for any other code
list -- so a bug in the generator cannot silently diverge from the
hand-verified pattern without failing that test first.

PATTERN (read off tb_cdac_array_transfer.spice's own text): for a "side" at
`side_code` (the code driving that side -- P side uses `code` directly, N
side uses its 9-bit complement `511-code`), bit position `i` (0..8, lsb
first, weight `2**i`):
  - bit==0: the pass-gate pair's gate is tied STATICALLY to `vdd` (nfet
    permanently selects vrefn, pfet permanently off) -- no Vsel source line.
  - bit==1: a `Vsel_<code><side><i>` pwl source (high before the shared
    t=1n reset release, low after) drives the gate, switching that unit
    cell's bottom plate from vrefn (baseline) to vrefp at reset release.
Every side additionally gets one non-switching mult=1 termination cap tied to
vrefn, plus the shared ideal reset switch + a 1T DC leak resistor to vcm
(both testbench-only, per #53's own header note).
"""

from __future__ import annotations

WEIGHTS = [1, 2, 4, 8, 16, 32, 64, 128, 256]  # bit i (lsb-first) -> mult

UNIT_CAP_CARD = "sky130_fd_pr__cap_mim_m3_1"
UNIT_CAP_SIDE_UM = 1.9000  # DR-019 as-built plate (was 1.8988 until #496)


def cap_params(wt: int) -> str:
    """Card name plus every instance parameter of one weight-`wt` unit-cap
    instance, exactly as the array deck emits it. The campaign deck loads the
    combined-library card (`.lib tt_mm` -> `continuous/models_capacitors.spice`),
    whose mismatch term averages as 1/sqrt(wc*lc*mult): `mult={wt}` is what
    makes bit k's mismatch that of 2^k independent units, and `m={wt}` is
    ngspice's own subcircuit multiplicity that scales the capacitance. (An
    `MF=` token is undeclared on that card -- the `mf` spelling belongs to the
    `libs.ref` card that is NOT in the closure -- and leaves every bit at
    single-unit fractional mismatch; issue #1118, Step 0 record
    20261130-221608-fe40fcad.) Exposed as a function so a probe can measure
    the generator's OWN emission rather than a hand-copied twin of it."""
    return f"{UNIT_CAP_CARD} W={UNIT_CAP_SIDE_UM:.4f} L={UNIT_CAP_SIDE_UM:.4f} mult={wt} m={wt}"


def gen_side(code: int, side: str, side_code: int) -> str:
    """Emit one side ('p' or 'n') of one code's array copy. `side_code` is
    the 9-bit value actually driving this side's bits (== `code` for side
    'p', == `511 - code` for side 'n', by construction of the differential
    mirrored-drive convention #53's fragment documents)."""
    bits = [(side_code >> i) & 1 for i in range(9)]
    side_label = "P" if side == "p" else "N"
    lines = [f"* ---- code={code} side={side_label} (side_code={side_code}, bits lsb-first={bits})"]
    for i in range(9):
        bit = bits[i]
        wt = WEIGHTS[i]
        cname = f"bot_{code}{side}{i}"
        top = f"top_{code}{side}"
        cap = f"Xc_{code}{side}{i}  {cname} {top}   {cap_params(wt)}"
        if bit == 0:
            lines.append(cap)
            lines.append(f"Xn_{code}{side}{i}  {cname} vdd vrefn vss sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1")
            lines.append(f"Xp_{code}{side}{i}  {cname} vdd vrefp vdd  sky130_fd_pr__pfet_01v8 L=0.15 W=2 nf=1")
        else:
            selnode = f"sel_{code}{side}{i}"
            lines.append(f"Vsel_{code}{side}{i} {selnode} 0 pwl(0 {{vdd_val}} 0.9n {{vdd_val}} 1.1n 0 500n 0)")
            lines.append(cap)
            lines.append(f"Xn_{code}{side}{i}  {cname} {selnode} vrefn vss sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1")
            lines.append(f"Xp_{code}{side}{i}  {cname} {selnode} vrefp vdd  sky130_fd_pr__pfet_01v8 L=0.15 W=2 nf=1")
    lines.append(f"Xterm_{code}{side} vrefn top_{code}{side} {cap_params(1)}")
    lines.append(f"Sreset_{code}{side} top_{code}{side} vcm nctrl_reset 0 SWMOD")
    lines.append(f"Rdc_{code}{side} top_{code}{side} vcm 1T")
    return "\n".join(lines)


def gen_code_block(code: int) -> str:
    """Both sides (P driven by `code`, N driven by its complement
    `511-code`) for one code, blank-line separated exactly as the
    hand-authored fragment does between code blocks."""
    p = gen_side(code, "p", code)
    n = gen_side(code, "n", 511 - code)
    return p + "\n\n" + n


SUPPLIES = """Vrefp vrefp 0 dc {vdd_val}
Vrefn vrefn 0 dc 0
Vdd    vdd   0 dc {vdd_val}
Vss    vss   0 dc 0
Vcm    vcm   0 dc {vdd_val/2}"""


HEADER = """* tb_cdac_array_transfer -- CDAC array DAC transfer characteristic (issue #53).
*
* Netlist FRAGMENT. sim/cdac-array-transfer/run_transfer.py supplies the
* .lib corner section, .temp, .param vdd_val, and the .control/.measure
* block; this fragment is transient-analysis-only (the harness's generic
* run_corners.py/tb.json path only emits `.control op`, which cannot
* express charge redistribution on a floating capacitor network -- see
* spec/decision-records/DR-005-cdac-array-design.md and
* sim/cdac-array-transfer/README.md for why this experiment ships its own
* small runner instead of reusing run_corners.py directly).
*
* METHOD. Each of the 5 representative 9-bit sub-array codes below (0,
* 128, 256, 384, 511 -- spanning the code range; the omitted 507 codes
* are, by construction, the same cap+2-switch unit-cell pattern per bit,
* per design/cdac/cdac_array.sch) gets its OWN copy of the array, on
* BOTH sides (P side driven with the code directly, N side driven with
* its 9-bit complement, 511-code, i.e. the standard differential-CDAC
* mirrored drive) so all 5 points are measured in ONE transient run.
* Every copy shares one reset event at t=1n: an IDEAL testbench-only
* switch (NOT part of the design source -- issue #53's acceptance
* criteria explicitly allow an ideal switch model for this exact
* purpose) pins each copy's top-plate node to Vcm while every bit's
* bottom plate sits at its pre-code baseline (all bits = 0, i.e. all
* bottom plates at VREFN); at t=1n the ideal switch opens and, in the
* SAME instant, every bit position whose target code bit is 1 transitions
* its REAL nfet_01v8/pfet_01v8 switch pair (design/cdac/cdac_unit_cell.sch's
* pattern) from VREFN to VREFP. Bit positions whose target bit is 0 never
* move (their SEL gate is tied directly to the vdd rail throughout, since
* SEL=1 is this array's 'bit=0 -> VREFN' state -- see
* design/cdac/cdac_unit_cell.sch header). The resulting top-plate voltage
* at t=500n (>>RC of any path active in this circuit) is the array's DAC
* output for that code, read via .measure.
*
* IDEAL EXPECTED VALUE (derived from charge conservation, VREFN=0,
* Vcm=vdd_val/2, C_total=512 unit caps/side per DR-003 Item 3):
*   vdiff_ideal(code) = vdd_val * (2*code - 511) / 512
* computed independently in Python by run_transfer.py and compared
* against the measured vdiff_<code> below.

""" + SUPPLIES + """

* Shared ideal reset switch control (testbench-only, NOT a design
* device): high (closed) before t=1n pins every top_<code><side> node to
* Vcm; low (open) after t=1n lets each float and redistribute charge as
* its bit-1 positions step to VREFP.
Vctrl_reset nctrl_reset 0 pwl(0 {vdd_val} 0.9n {vdd_val} 1.1n 0 500n 0)
.model SWMOD SW(Ron=1 Roff=1e12 Vt={vdd_val/2} Vh=0.05)
"""


def gen_fragment(codes: list[int]) -> str:
    """Full fragment text (header + one block per code, in the order
    given), matching #53's hand-authored file's own formatting exactly
    (verified for codes=[0,128,256,384,511] by
    sim/tests/test_cdac_fragment_gen.py)."""
    parts = [HEADER.rstrip("\n")]
    for code in codes:
        parts.append("")
        parts.append(gen_code_block(code))
    return "\n".join(parts) + "\n\n"


# ---- Single-array, time-multiplexed form (issue #1118 review) ----------------
#
# gen_fragment() above builds one array copy PER CODE, so under a mismatch
# corner every copy samples its own device values: the "same" physical bit
# differs between codes and a DNL step subtracts two different devices. The
# generator below instead builds ONE P and ONE N array (9 bit caps + 1
# termination cap per side) and steps through the codes in time slots, so a
# Monte Carlo draw is one physical device and every code reads the same
# sampled capacitor values. Each slot: reset (top plate pinned to vcm, all
# bottom plates at vrefn), release, switch the code's bit-1 cells to vrefp,
# settle, measure, then restore the baseline.
SLOT_NS = 520.0       # slot pitch
SETTLE_NS = 500.0     # measure instant inside a slot (same settling as the per-code form)


def slot_measure_time_ns(slot: int) -> float:
    return slot * SLOT_NS + SETTLE_NS


def sequential_stop_time_ns(n_codes: int) -> float:
    return n_codes * SLOT_NS


def _pwl(points: list[tuple[float, str]]) -> str:
    return "pwl(" + " ".join(f"{t:.1f}n {v}" for t, v in points) + ")"


def gen_sequential_fragment(codes: list[int]) -> str:
    """One P/N array, `codes` visited in order (slot k = codes[k])."""
    hi = "{vdd_val}"
    ctrl = [(0.0, hi)]
    for k in range(len(codes)):
        t0 = k * SLOT_NS
        if k:
            ctrl.append((t0 + 0.1, hi))
        ctrl += [(t0 + 0.9, hi), (t0 + 1.1, "0"), (t0 + 508.0, "0"), (t0 + 509.0, hi)]
    ctrl.append((len(codes) * SLOT_NS, hi))
    parts = [SUPPLIES, "",
             "* SINGLE-ARRAY TIME-MULTIPLEXED FORM (gen_sequential_fragment): one P and one N array",
             f"* visited through codes {codes} in {SLOT_NS:g} ns slots; the top-plate voltage of slot k is",
             f"* measured at t = k*{SLOT_NS:g}n + {SETTLE_NS:g}n. Every device is instantiated once, so a",
             "* mismatch draw gives each physical bit one value across all codes.",
             f"Vctrl_reset nctrl_reset 0 {_pwl(ctrl)}",
             ".model SWMOD SW(Ron=1 Roff=1e12 Vt={vdd_val/2} Vh=0.05)", ""]
    for side in "pn":
        label = "P" if side == "p" else "N"
        parts.append(f"* ---- side {label}: bit i is 1 in slot k when bit i of the side code ({'code' if side == 'p' else '511-code'}) is 1")
        for i in range(9):
            wt = WEIGHTS[i]
            pts = [(0.0, hi)]
            for k, code in enumerate(codes):
                sc = code if side == "p" else 511 - code
                t0 = k * SLOT_NS
                lvl = "0" if (sc >> i) & 1 else hi
                if k:
                    pts.append((t0 + 0.1, hi))
                # Start selection after reset is fully open (1.1 ns).
                pts += [(t0 + 3.9, hi), (t0 + 4.1, lvl), (t0 + 505.0, lvl), (t0 + 506.0, hi)]
            pts.append((len(codes) * SLOT_NS, hi))
            c, top = f"bot_{side}{i}", f"top_{side}"
            parts += [f"Vsel_{side}{i} sel_{side}{i} 0 {_pwl(pts)}",
                      f"Xc_{side}{i}  {c} {top}   {cap_params(wt)}",
                      f"Xn_{side}{i}  {c} sel_{side}{i} vrefn vss sky130_fd_pr__nfet_01v8 L=0.15 W=1 nf=1",
                      f"Xp_{side}{i}  {c} sel_{side}{i} vrefp vdd  sky130_fd_pr__pfet_01v8 L=0.15 W=2 nf=1"]
        parts += [f"Xterm_{side} vrefn top_{side} {cap_params(1)}",
                  f"Sreset_{side} top_{side} vcm nctrl_reset 0 SWMOD",
                  f"Rdc_{side} top_{side} vcm 1T", ""]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    import sys
    from pathlib import Path

    codes = [0, 128, 256, 384, 511]
    generated = gen_fragment(codes)
    reference = (Path(__file__).resolve().parent / "testbench" / "tb_cdac_array_transfer.spice").read_text()
    if generated == reference:
        print("OK: generator output matches tb_cdac_array_transfer.spice byte-for-byte for codes=[0,128,256,384,511]")
        sys.exit(0)
    else:
        print("MISMATCH vs tb_cdac_array_transfer.spice")
        import difflib
        diff = difflib.unified_diff(reference.splitlines(), generated.splitlines(), lineterm="")
        for line in list(diff)[:80]:
            print(line)
        sys.exit(1)
