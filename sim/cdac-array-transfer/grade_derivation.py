#!/usr/bin/env python3
"""Record the LSB derivation and the structural-only sampling-cap grade (#1021).

These are DR-034's first-ranked options. DR-034 is still `proposed`: this
record changes no claim class and closes no gap. No simulation is run.

    python3 sim/cdac-array-transfer/grade_derivation.py --record

Exit status is non-zero if a check fails.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EXPERIMENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENT_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))
sys.path.insert(0, str(EXPERIMENT_DIR))

import run_transfer  # noqa: E402
from harness import evidence  # noqa: E402

SPEC = REPO_ROOT / "spec" / "target-spec.md"
DESIGN = REPO_ROOT / "design" / "sar_adc_top.spice"
LAYOUT_RECORD = REPO_ROOT / "layout/cdac-array/reports/20261001-133221-7487784/record.md"
SUPPLIES_V = (1.62, 1.8, 1.98)
MODEL = "sky130_fd_pr__cap_mim_m3_1"


def _row(spec_text: str, label: str) -> str:
    rows = [line for line in spec_text.splitlines() if line.startswith(f"| {label} |")]
    if len(rows) != 1 or "**RATIFIED**" not in rows[0]:
        raise ValueError(f"expected exactly one RATIFIED row {label!r} in {SPEC.name}")
    return rows[0].split("|")[2]


def _number(pattern: str, cell: str) -> float:
    match = re.search(pattern, cell)
    if not match:
        raise ValueError(f"cannot read {pattern!r} from spec cell {cell!r}")
    return float(match.group(1))


def ratified_values(spec_text: str) -> dict:
    cap = _row(spec_text, "Sampling cap (CDAC unit × array)")
    return {
        "vref_v": _number(r"`([\d.]+) V` \(= `V_DD`", _row(spec_text, "`V_REF`")),
        "n_bits": int(_number(r"(\d+) bit", _row(spec_text, "Resolution `N`"))),
        "lsb_mv": _number(r"`2·V_REF/2\^N = ([\d.]+) mV`", _row(spec_text, "LSB (differential)")),
        "side_um": _number(r"`([\d.]+) µm` square plate", cap),
        "positions": 2 ** int(_number(r"`2\^(\d+) = \d+` positions/side", cap)),
    }


def lsb_derivation(values: dict) -> tuple[bool, list[tuple[float, float]]]:
    """(nominal row reproduced, [(supply V, LSB mV)]) with V_REF = V_DD."""
    table = [(v, 2.0 * v / 2 ** values["n_bits"] * 1e3) for v in SUPPLIES_V]
    nominal = 2.0 * values["vref_v"] / 2 ** values["n_bits"] * 1e3
    return round(nominal, 4) == values["lsb_mv"], table


def design_census(design_text: str, side_um: float, positions: int) -> list[str]:
    """Every capacitor inside the design's `cdac_array`, per side and slot."""
    block = re.search(r"(?ims)^\.subckt\s+cdac_array\b.*?^\.ends", design_text)
    if not block:
        return ["no .subckt cdac_array in the design netlist"]
    text = re.sub(r"(?m)^\*[^\n]*", "", block.group(0).lower())
    expected = {}
    for side in "pn":
        for bit in range(positions.bit_length() - 1):
            expected[(f"top_{side}", f"bot_{side}{bit}")] = 2 ** bit
        expected[(f"top_{side}", "vrefn")] = 1
    problems, seen = [], set()
    for card in re.sub(r"\n\+", " ", text).splitlines():
        fields = card.split()
        if not fields or MODEL not in fields:
            continue
        key = (fields[2], fields[1])
        if key not in expected or key in seen:
            problems.append(f"unexpected or duplicate capacitor {fields[0]}")
            continue
        seen.add(key)
        params = dict(token.split("=", 1) for token in fields[4:] if "=" in token)
        want = {"w": side_um, "l": side_um, "mf": expected[key], "m": expected[key]}
        for name, value in want.items():
            if name not in params or float(params[name]) != value:
                problems.append(f"{fields[0]} requires {name}={value}")
    problems += [f"missing capacitor {top}/{bot}" for top, bot in sorted(expected.keys() - seen)]
    return problems


def evaluate() -> dict:
    values = ratified_values(SPEC.read_text())
    lsb_ok, table = lsb_derivation(values)
    bench_ok, bench_problems = run_transfer.check_structural_sizing()
    design_problems = design_census(DESIGN.read_text(), values["side_um"], values["positions"])
    # The bench census holds its own constants; tie them to the spec row too.
    if (run_transfer.RATIFIED_UNIT_CAP_WL_UM, run_transfer.RATIFIED_ARRAY_SIZE_PER_SIDE) != (
            values["side_um"], values["positions"]):
        bench_problems = bench_problems + ["run_transfer constants differ from the spec row"]
        bench_ok = False
    drawn = re.search(r"unit capacitors drawn: (\d+)", LAYOUT_RECORD.read_text())
    layout_ok = bool(drawn) and int(drawn.group(1)) == 2 * values["positions"]
    return {
        "values": values, "lsb_ok": lsb_ok, "table": table,
        "bench_problems": bench_problems, "design_problems": design_problems,
        "layout_ok": layout_ok,
        "cap_ok": bench_ok and not design_problems and layout_ok,
    }


def _pf(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def record_lines(record_id: str, result: dict, git, supersedes: str) -> list[str]:
    values = result["values"]
    inputs = (SPEC, DESIGN, run_transfer.FRAGMENT, LAYOUT_RECORD)
    lines = [
        f"# Derivation record {record_id}",
        "",
        f"- **Record ID**: {record_id}",
        "- **Claim**: `spec/target-spec.md#target-table`, rows LSB (differential) and "
        "Sampling cap (CDAC unit × array). Records DR-034's first-ranked option for each: "
        "the nominal LSB by derivation and a structural-only sampling-cap grade. DR-034 is "
        "`proposed`; both rows stay `ratified-gap`. Option `a` on issue #1021 was "
        "auto-selected, not an operator ruling.",
        "- **Method**: text checks and arithmetic. No simulation, corner sweep or mismatch "
        "draw; this record supplies no T1 item 5 measured coverage.",
        "",
        "## LSB (differential), nominal scale",
        "",
        f"`2 × V_REF / 2^N` with `V_REF = V_DD` (ratified) and `N = {values['n_bits']}`. "
        f"The row states {values['lsb_mv']} mV at {values['vref_v']} V: "
        f"**{_pf(result['lsb_ok'])}**. The other supplies are derived values only.",
        "",
        "| supply V | derived LSB mV |",
        "|---|---|",
        *[f"| {v:.2f} | {lsb:.4f} |" for v, lsb in result["table"]],
        "",
        "Not established: converter code width. No adjacent output transition thresholds "
        "were measured, and INL/DNL remain separate rows.",
        "",
        "## Sampling cap (CDAC unit × array), structural only",
        "",
        f"Plate side {values['side_um']:.4f} µm square and {values['positions']} "
        "positions per side: "
        f"**{_pf(result['cap_ok'])}**.",
        "",
        f"- Bench fragment census (`run_transfer.check_structural_sizing()`): "
        f"{_pf(not result['bench_problems'])}",
        f"- Design netlist `cdac_array` census: {_pf(not result['design_problems'])}",
        f"- Layout record reports {2 * values['positions']} drawn unit capacitors: "
        f"{_pf(result['layout_ok'])}. That record is cited, not re-run; its DRC/LVS "
        "verdicts are its own.",
        *[f"- problem: {p}" for p in result["bench_problems"] + result["design_problems"]],
        "",
        "`design/sar_adc_top.spice` also places one unit capacitor per side outside "
        "`cdac_array` (`XChoff_p`, `XChoff_n`, the DR-009 half-LSB offset). They are not "
        "counted in the array positions.",
        "",
        "Not established: electrical capacitance and matching. Both remain declared gaps "
        "(DR-034; matching basis DR-032).",
        "",
        "## Overall",
        "",
        f"- **Overall**: {_pf(result['lsb_ok'] and result['cap_ok'])} for the nominal-LSB "
        "derivation and the plate/population structure only.",
        "",
        "## Inputs",
        "",
        *[f"- `{p.relative_to(REPO_ROOT)}` sha256 `{evidence.sha256_file(p)}`" for p in inputs],
        f"- git: `{git.commit}` on `{git.branch}` ({'dirty' if git.dirty else 'clean'})",
        "",
    ]
    lines.extend(evidence.footer_lines("sim/cdac-array-transfer/grade_derivation.py", supersedes))
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write an evidence record")
    evidence.add_supersedes_argument(parser)
    args = parser.parse_args(argv)
    git = evidence.git_info()
    result = evaluate()
    ok = result["lsb_ok"] and result["cap_ok"]
    print(f"LSB derivation: {_pf(result['lsb_ok'])}; sampling-cap structure: {_pf(result['cap_ok'])}")
    if args.record:
        record_id = evidence.new_record_id()
        path = EXPERIMENT_DIR / "records" / f"{record_id}.md"
        text = "\n".join(record_lines(record_id, result, git, args.supersedes))
        with path.open("x") as handle:
            handle.write(text)
        print(path.relative_to(REPO_ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
