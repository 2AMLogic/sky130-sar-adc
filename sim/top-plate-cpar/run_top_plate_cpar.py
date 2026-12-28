#!/usr/bin/env python3
"""Standalone runner for sim/top-plate-cpar/ -- the CDAC top-plate parasitic
capacitance C_par, measured per corner (issue #754; follow-on from DR-022
Open item 1).

WHAT IT MEASURES. The small-signal capacitance seen at `TOP_P` and `TOP_N` of
the as-committed `design/sar_adc_top.spice` in the hold state, at several DC
bias points over the top-plate common-mode range DR-022 traced
(565-871 mV at 1.8 V), per PVT corner and per MiM r+c corner:

    C_par = C_node - 512 * C_u

`C_node` is read from an AC analysis (a 1 V small-signal source on the node,
`C = -Im(I) / (2 pi f)`); `512 * C_u` is read in the SAME deck, at the same bias
and corner, from an isolated reference branch holding `XCuref` (the array's
unit cap, `MF=512`), so the subtraction never mixes a corner's array with
another corner's unit cap.

WHY AC, NOT TRANSIENT. `C_par` is ~0.8 % of `C_node`. A transient ramp reads a
displacement current whose relative accuracy is bounded by the solver's
`reltol` (1e-3), which is the same size as the number sought. An AC analysis is
a direct linear solve at the operating point, so the difference of two
~4.3 pF values resolves to well under 0.01 fF.

WHY ITS OWN RUNNER. Same reason as sim/cdac-array-transfer/: the shared
`.op`-only harness cannot express this measurement. This one goes through
`klt sim` (`analysis_steps[]`: one AC step per side and bias, `alter`ing the
bias sources between steps) so that the corner grid is a single request per
deck variant that `klt sim` dispatches to the batch fleet. This script never
loops `ngspice` itself.

TESTBENCH-ONLY DECK EDITS (the DUT netlist is otherwise byte-for-byte the
committed one; every edit is asserted to hit exactly the named line):
  * `xfe ... SAMPLE_INT ...` is re-pointed at `SAMPLE_HOLD`, tied low, so the
    sampling switch is in hold regardless of the sequencer;
  * leave-one-out variants delete exactly the named instances (DR-022's
    `unbalanced-control` technique).
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from itertools import product
from pathlib import Path
from typing import NamedTuple

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))

from harness import corners as corners_mod, evidence, klt_sim, pdk, toolchain  # noqa: E402
from report.supersession import find_superseding_sibling  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
DUT_NETLIST = REPO_ROOT / "design" / "sar_adc_top.spice"

NOMINAL_SUPPLY_V = 1.8
SUPPLY_KEY = "vsup"
#: Quasi-static: in a one-off local probe (tt, 27 C, 1.8 V, 800 mV, 10 GOhm bias
#: resistors) C_node fell by 1.7 fF (0.04 % of C_node, ~5 % of C_par) between
#: 100 kHz and 1 MHz, from the array's own RC roll-off; assuming the f^2 law that
#: implies ~0.02 fF at 10 kHz (see README, "Frequency choice").
FREQ_HZ = 1.0e4
#: Testbench-only DC-bias resistor on each floating BPREF_x node. At FREQ_HZ the
#: 10 GOhm is >1e3 times the impedance of any capacitance on that node, so it
#: pins the DC level without conducting small-signal current.
R_BIAS = "10G"
#: Top-plate DC bias points: the endpoints of DR-022's traced common-mode range
#: (565-871 mV at 1.8 V) and three evenly spaced points between them.
BIASES_V = [0.565, 0.6415, 0.718, 0.7945, 0.871]
N_UNITS = 512  # array side: 511 weighted + 1 termination unit cap (DR-005)
CU_W_UM = 1.9000

#: MiM r+c corners the PDK ships (libs.tech/ngspice/sky130.lib.spice `.lib`
#: sections, tt devices + the named r+c file). The five tt/ss/ff/sf/fs libs all
#: load res_typical__cap_typical.
RC_CORNERS = {
    "ll": "res_low__cap_low",
    "hh": "res_high__cap_high",
    "hl": "res_high__cap_low",
    "lh": "res_low__cap_high",
}

#: variant name -> instance names deleted (testbench-only).
LEAVE_ONE_OUT = {
    "no-choff": ["XChoff_p", "XChoff_n"],
    "no-csamp": ["XCsamp_p", "XCsamp_n"],
    "no-msw": ["XMsw_p", "XMsw_n"],
    "no-cmp-input": ["XM_INP", "XM_INN"],
}
ALL_REMOVED = [n for names in LEAVE_ONE_OUT.values() for n in names]
VARIANTS = ["as-committed", *LEAVE_ONE_OUT, "all-removed"]
CONTRIBUTORS = {
    "no-choff": "Choff_x (half-LSB cell cap)",
    "no-csamp": "Csamp_x / BPREF_x branch",
    "no-msw": "Msw_x (sampling switch)",
    "no-cmp-input": "comparator input pair",
}

STDCELL_INCLUDE = "$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice"


# --------------------------------------------------------------------------
# Pure helpers (no PDK / ngspice needed; unit-tested)
# --------------------------------------------------------------------------
def remove_instances(netlist_text: str, names: list[str]) -> str:
    """Delete the line of each instance in `names` (first token, exact,
    case-sensitive). Raises unless EVERY name matches exactly one line."""
    remaining = set(names)
    hits: dict[str, int] = {n: 0 for n in names}
    kept = []
    for ln in netlist_text.splitlines():
        tok = ln.split(None, 1)[0] if ln.strip() else ""
        if tok in remaining:
            hits[tok] += 1
            continue
        kept.append(ln)
    bad = {n: c for n, c in hits.items() if c != 1}
    if bad:
        raise RuntimeError(
            f"leave-one-out: expected exactly one line per instance, got {bad} in the DUT "
            "netlist -- it changed shape; re-derive this experiment."
        )
    return "\n".join(kept) + "\n"


def apply_hold_override(netlist_text: str) -> str:
    old = "xfe VINP VINN SAMPLE_INT "
    if netlist_text.count(old) != 1:
        raise RuntimeError(f"expected exactly one {old!r} line in the DUT netlist")
    return netlist_text.replace(old, "xfe VINP VINN SAMPLE_HOLD ", 1)


def variant_netlist(netlist_text: str, variant: str) -> str:
    if variant == "as-committed":
        return netlist_text
    if variant == "all-removed":
        return remove_instances(netlist_text, ALL_REMOVED)
    if variant in LEAVE_ONE_OUT:
        return remove_instances(netlist_text, LEAVE_ONE_OUT[variant])
    raise ValueError(f"unknown variant {variant!r}")


def _deck_title(variant: str) -> str:
    return f"* sim/top-plate-cpar deck body -- variant {variant} (issue #754)"


def build_body(dut_text: str, variant: str, stdcell_include: str = STDCELL_INCLUDE) -> str:
    """Circuit BODY for `klt sim` (no `.lib`/`.temp`/`.end`/`.control`)."""
    lines = [ln for ln in dut_text.splitlines() if ln.strip().lower() != ".end"]
    dut = apply_hold_override("\n".join(lines) + "\n")
    dut = variant_netlist(dut, variant)
    b0 = f"{BIASES_V[0]:g}"
    out = [
        _deck_title(variant),
        "* hold state: SAMPLE_HOLD=0, RST_B asserted, CLK high (comparator tail off).",
        ".options num_threads=1",
        ".global VPWR VGND",
        f".include {stdcell_include}",
        "",
        dut,
        "* --- testbench-only sources (supply tracks the `vsup` corner axis) ---",
        f"Vsup VDD 0 DC {NOMINAL_SUPPLY_V}",
        "Vpwr VPWR VDD DC 0",
        "Vgnd VGND 0 DC 0",
        "Bvcm VCM 0 V=v(VDD)/2",
        "Brefp VREFP 0 V=v(VDD)",
        "Vrefn VREFN 0 DC 0",
        "Bclk CLK 0 V=v(VDD)",
        "Vrst RST_B 0 DC 0",
        "Vsh SAMPLE_HOLD 0 DC 0",
        "Vinp VINP 0 DC 0.9",
        "Vinn VINN 0 DC 0.9",
        "* --- measurement sources: bias (DC) + small-signal (AC, set per step) ---",
        f"Vtp TOP_P 0 DC {b0} AC 0",
        f"Vtn TOP_N 0 DC {b0} AC 0",
        f"Rbp BPREF_P_NC bp {R_BIAS}",
        f"Rbn BPREF_N_NC bn {R_BIAS}",
        f"Vbp bp 0 DC {b0}",
        f"Vbn bn 0 DC {b0}",
        "* --- reference branch: the array's 512 unit caps alone, same corner/bias ---",
        f"Vcu cu 0 DC {b0} AC 1",
        f"XCuref cu 0 sky130_fd_pr__cap_mim_m3_1 W={CU_W_UM:.4f} L={CU_W_UM:.4f} "
        f"MF={N_UNITS} m={N_UNITS}",
        "",
    ]
    return "\n".join(out)


def bias_tag(v: float) -> str:
    return f"{round(v * 1000)}"


def step_name(side: str, v: float) -> str:
    return f"{side}{bias_tag(v)}"


def analysis_steps() -> list[dict]:
    steps = []
    w = f"2*pi*{FREQ_HZ:g}"
    for v in BIASES_V:
        for side, src, other in (("p", "vtp", "vtn"), ("n", "vtn", "vtp")):
            steps.append({
                "name": step_name(side, v),
                "analysis": {"kind": "ac", "args": f"lin 1 {FREQ_HZ:g} {FREQ_HZ:g}"},
                "alter": {"vtp": v, "vtn": v, "vbp": v, "vbn": v, "vcu": v,
                          f"{src}.ac": 1, f"{other}.ac": 0},
                "measurements": [
                    {"name": "ctop", "expr": f"-imag(i({src}))/({w})", "unit": "F"},
                    {"name": "cref", "expr": f"-imag(i(vcu))/({w})", "unit": "F"},
                ],
            })
    return steps


def corner_ids() -> list[str]:
    grid = corners_mod.ratified_oat_grid(
        NOMINAL_SUPPLY_V, corners_mod.RATIFIED_SUPPLY_TOLERANCE,
        corners_mod.RATIFIED_PROCESS_CORNERS, corners_mod.RATIFIED_TEMPS_C)
    ids = [corners_mod.corner_id(p, t, v) for p, t, v in grid]
    ids += [corners_mod.corner_id(rc, 27.0, NOMINAL_SUPPLY_V) for rc in RC_CORNERS]
    return ids


def build_request(netlist_name: str, cids: list[str], *, timeout_s: float = 1800.0,
                  backend: str | None = None) -> dict:
    """One `klt sim` request -- the shared OAT assembly on harness.klt_sim
    (issue #1052)."""
    return klt_sim.build_oat_request(
        netlist_name, cids, SUPPLY_KEY,
        analysis_steps=analysis_steps(),
        timeout_s=timeout_s, backend=backend,
    )


def read_report(report: dict) -> tuple[dict[str, dict[str, float | None]], dict]:
    """`({corner_id: {"<step>.<name>": value}}, run info)` -- the shared
    reader `harness.klt_sim.measurements_by_corner`, which this campaign's
    contract has always been (issue #904)."""
    return klt_sim.measurements_by_corner(report, SUPPLY_KEY)


#: The shared guarded finite: this driver's private copy was the one the
#: others were copied FROM, and it never picked up their
#: `not isinstance(x, bool)` hardening (issue #904).
_finite = klt_sim.finite


def curve(values: dict[str, float | None], side: str) -> list[dict] | None:
    """C(V) points for one side from one unit's measurements; None when any
    point is missing / non-finite (never a partial curve)."""
    pts = []
    for v in BIASES_V:
        ct = values.get(f"{step_name(side, v)}.ctop")
        cr = values.get(f"{step_name(side, v)}.cref")
        if not (_finite(ct) and _finite(cr)):
            return None
        pts.append({"v": v, "c_node_f": ct, "c_array_f": cr, "c_u_f": cr / N_UNITS,
                    "c_par_f": ct - cr})
    return pts


def summarize(pts: list[dict]) -> dict:
    par = [p["c_par_f"] for p in pts]
    par_cu = [p["c_par_f"] / p["c_u_f"] for p in pts]
    return {
        "mean_f": sum(par) / len(par), "min_f": min(par), "max_f": max(par),
        "mean_cu": sum(par_cu) / len(par_cu), "min_cu": min(par_cu), "max_cu": max(par_cu),
        "c_u_mean_f": sum(p["c_u_f"] for p in pts) / len(pts),
    }


def two_side_mean(pp: list[dict], pn: list[dict]) -> list[dict]:
    return [{k: (a[k] + b[k]) / 2 for k in a} for a, b in zip(pp, pn, strict=True)]


def composition(per_variant: dict[str, list[dict]]) -> dict:
    """Leave-one-out composition from per-variant C(V) curves (the side-mean
    curve). delta_i = C_node(as-committed) - C_node(variant i), per bias, then
    averaged. `residual` = C_par(as-committed) - sum(delta_i); `remainder` =
    C_par(all-removed) -- C_node with every named load deleted, minus 512*C_u."""
    base = per_variant["as-committed"]
    n = len(base)
    deltas = {}
    for name in LEAVE_ONE_OUT:
        cur = per_variant[name]
        deltas[name] = [base[i]["c_node_f"] - cur[i]["c_node_f"] for i in range(n)]
    sum_delta = [sum(deltas[k][i] for k in deltas) for i in range(n)]
    par = [base[i]["c_par_f"] for i in range(n)]
    rem = [per_variant["all-removed"][i]["c_par_f"] for i in range(n)]
    cu = [base[i]["c_u_f"] for i in range(n)]
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    out = {
        "par_f": mean(par), "par_cu": mean([p / c for p, c in zip(par, cu, strict=True)]),
        "c_u_f": mean(cu),
        "sum_delta_f": mean(sum_delta),
        "residual_f": mean([p - s for p, s in zip(par, sum_delta, strict=True)]),
        "remainder_f": mean(rem),
        "contrib_f": {k: mean(v) for k, v in deltas.items()},
    }
    out["contrib_cu"] = {k: v / out["c_u_f"] for k, v in out["contrib_f"].items()}
    out["residual_cu"] = out["residual_f"] / out["c_u_f"]
    out["remainder_cu"] = out["remainder_f"] / out["c_u_f"]
    return out


# --------------------------------------------------------------------------
# Submission (every simulation unit goes through `klt sim`)
# --------------------------------------------------------------------------
#: The write-request / run-`klt sim` / read-report step is `harness.klt_sim`
#: (issue #865), so this campaign carries the same fleet-capacity policy as
#: every other batch campaign instead of its own copy -- it previously passed
#: no capacity flag at all, which made a `batch_no_capacity` refusal a hard
#: campaign failure rather than a wait.
SubmitError = klt_sim.SubmitError


def _write_variant_inputs(directory: Path, dut_text: str, variant: str, request: dict) -> bytes:
    deck = build_body(dut_text, variant)
    klt_sim.write_inputs(directory, {
        "tb.spice": deck,
        "request.json": json.dumps(request, indent=1) + "\n",
    })
    return deck.encode("utf-8")


def submit_variant(variant: str, cids: list[str], workdir: Path, backend: str | None,
                   timeout_s: float, *,
                   capacity_wait_s: float | None = klt_sim.DEFAULT_CAPACITY_WAIT_S,
                   dut_text: str | None = None,
                   ) -> tuple[dict, dict, dict]:
    d = workdir / variant
    req = build_request("tb.spice", cids, timeout_s=timeout_s, backend=backend)
    if dut_text is None:
        dut_text = DUT_NETLIST.read_text()
    deck = _write_variant_inputs(d, dut_text, variant, req)
    report = klt_sim.submit(d / "request.json", d / "out", backend=backend,
                            capacity_wait_s=capacity_wait_s, label=variant)
    # Fresh characterizations may record a missing unit as INCOMPLETE. Every
    # unit they do report must still belong to the request before it is indexed.
    problems = _report_input_shortfalls(variant, report, deck, req, allow_missing=True)
    if problems:
        raise ValueError("; ".join(problems))
    results, info = read_report(report)
    return results, info, req


def decode_variant(results: dict, cids: list[str]) -> dict:
    """`{cid: {"p": pts|None, "n": pts|None}}` from one variant's
    `{corner_id: {"<step>.<name>": value}}`; a corner the report omits, or
    one with a missing point, is None on both sides, never a partial curve."""
    per = {}
    for cid in cids:
        vals = results.get(cid)
        per[cid] = ({"p": curve(vals, "p"), "n": curve(vals, "n")} if vals is not None
                    else {"p": None, "n": None})
    return per


def assemble(results_by_variant: dict[str, tuple[dict, dict]], cids: list[str],
             backend_label: str, *, echo: bool = True) -> dict:
    """The `data` shape `analyze()` reads -- `{variant: {cid: {...}}}` plus
    each variant's run info -- from already-decoded reports, so a replay
    decodes its archived and its fresh reports by this one function."""
    data: dict = {"curves": {}, "runs": {}}
    for variant in VARIANTS:
        results, info = results_by_variant[variant]
        info = dict(info, backend=backend_label)
        data["runs"][variant] = info
        data["curves"][variant] = decode_variant(results, cids)
        if echo:
            done = sum(1 for c in data["curves"][variant].values() if c["p"] and c["n"])
            print(f"[{variant}] {done}/{len(cids)} corners complete "
                  f"(job={info.get('job_id')})", flush=True)
    return data


def collect(cids: list[str], workdir: Path, backend: str | None, timeout_s: float,
            *, capacity_wait_s: float | None = klt_sim.DEFAULT_CAPACITY_WAIT_S) -> dict:
    """{variant: {cid: {"p": pts|None, "n": pts|None}}} + run info per variant."""
    data: dict = {"curves": {}, "runs": {}}
    dut_text = DUT_NETLIST.read_text()
    for variant in VARIANTS:
        results, info, _req = submit_variant(variant, cids, workdir, backend, timeout_s,
                                             capacity_wait_s=capacity_wait_s, dut_text=dut_text)
        info = dict(info, backend=backend or "(klt default / KLT_SIM_BACKEND)")
        data["runs"][variant] = info
        per = decode_variant(results, cids)
        data["curves"][variant] = per
        print(f"[{variant}] {sum(1 for c in per.values() if c['p'] and c['n'])}/{len(cids)} "
              f"corners complete (job={info.get('job_id')})", flush=True)
    return data


def analyze(data: dict, cids: list[str]) -> dict:
    out = {}
    for cid in cids:
        sides = {}
        ok = True
        for variant in VARIANTS:
            c = data["curves"][variant][cid]
            if not (c["p"] and c["n"]):
                ok = False
                break
            sides[variant] = c
        if not ok:
            out[cid] = {"complete": False}
            continue
        mean_curves = {v: two_side_mean(sides[v]["p"], sides[v]["n"]) for v in VARIANTS}
        out[cid] = {
            "complete": True,
            "p": sides["as-committed"]["p"], "n": sides["as-committed"]["n"],
            "p_summary": summarize(sides["as-committed"]["p"]),
            "n_summary": summarize(sides["as-committed"]["n"]),
            "composition": composition(mean_curves),
        }
    return out


# --------------------------------------------------------------------------
# Record
# --------------------------------------------------------------------------
DR022 = {"tt_27c_1.80v": 4.13, "tt_27c_1.62v": 4.18}


def _ff(x: float) -> str:
    return f"{x * 1e15:.3f}"


def _headline_lines(complete: list[str], cids: list[str], dut_note: str = "") -> list[str]:
    """The Claim / Method / Corners / Overall lines both record writers open
    with -- the same claim, whether the grid was netlisted fresh or replayed.
    `dut_note` is appended to the Method line's DUT (the replay's says the
    netlist is the predecessor's, not a fresh one)."""
    return [
        "- **Claim**: none -- characterization. Replaces DR-022's *estimated* split of `C_par` "
        "with a measured one; `spec/target-spec.md` is untouched (DRAFT until #1).",
        "- **Issue**: #754 (follow-on from DR-022 Open item 1)",
        f"- **Method**: AC analysis at {FREQ_HZ:g} Hz on `TOP_P`/`TOP_N` of the as-committed "
        "`design/sar_adc_top.spice`" + f"{dut_note} in hold (`C = -Im(I)/(2 pi f)`); "
        f"`C_par = C_node - 512*C_u`, `C_u` from the same deck's isolated `XCuref` (MF=512). "
        f"Bias points {', '.join(f'{b * 1000:g}' for b in BIASES_V)} mV.",
        f"- **Corners**: {len(complete)}/{len(cids)} complete: {', '.join(cids)}",
        "- **Overall**: " + ("COMPLETE" if len(complete) == len(cids) else "INCOMPLETE"),
    ]


def _result_tables(analysis: dict, cids: list[str]) -> list[str]:
    """The four per-corner tables: total C_par, the C(V) curves, the
    leave-one-out composition and the DR-022 cross-check."""
    lines = [
        "",
        "## Total `C_par` per corner (as-committed; mean of TOP_P/TOP_N, over the traced range)",
        "",
        "| corner | C_u (fF) | C_par mean (fF) | C_par min..max over bias (fF) | "
        "C_par (C_u) mean | min..max (C_u) | max abs P-N (fF) |",
        "|---|---|---|---|---|---|---|",
    ]
    for cid in cids:
        a = analysis[cid]
        if not a["complete"]:
            lines.append(f"| `{cid}` | INCOMPLETE | | | | | |")
            continue
        m = two_side_mean(a["p"], a["n"])
        s = summarize(m)
        pn = max(abs(p["c_par_f"] - n["c_par_f"]) for p, n in zip(a["p"], a["n"], strict=True))
        lines.append(
            f"| `{cid}` | {_ff(s['c_u_mean_f'])} | {_ff(s['mean_f'])} | "
            f"{_ff(s['min_f'])}..{_ff(s['max_f'])} | {s['mean_cu']:.3f} | "
            f"{s['min_cu']:.3f}..{s['max_cu']:.3f} | {_ff(pn)} |")
    lines += ["", "## C(V) curves (as-committed; per side, per corner)", "",
              "| corner | side | V_top (mV) | C_node (fF) | 512*C_u (fF) | C_par (fF) | C_par (C_u) |",
              "|---|---|---|---|---|---|---|"]
    for cid in cids:
        a = analysis[cid]
        if not a["complete"]:
            continue
        for side in ("p", "n"):
            for pt in a[side]:
                lines.append(
                    f"| `{cid}` | TOP_{side.upper()} | {pt['v'] * 1000:g} | {_ff(pt['c_node_f'])} | "
                    f"{_ff(pt['c_array_f'])} | {_ff(pt['c_par_f'])} | "
                    f"{pt['c_par_f'] / pt['c_u_f']:.3f} |")
    lines += ["", "## Composition (testbench-only leave-one-out; mean of sides, mean over bias)", "",
              "Each contributor = C_node(as-committed) - C_node(variant with that load deleted), "
              "in C_u of that corner. `residual` = C_par - sum(contributors) (non-additivity); "
              "`remainder` = C_par with ALL four loads deleted (loads not named here).", "",
              "| corner | " + " | ".join(f"{CONTRIBUTORS[k]} (fF / C_u)" for k in LEAVE_ONE_OUT)
              + " | sum (fF) | C_par (fF / C_u) | residual (fF / C_u) | remainder (fF / C_u) |",
              "|---|" + "---|" * (len(LEAVE_ONE_OUT) + 4)]
    for cid in cids:
        a = analysis[cid]
        if not a["complete"]:
            continue
        c = a["composition"]
        cells = " | ".join(f"{_ff(c['contrib_f'][k])} / {c['contrib_cu'][k]:.3f}"
                           for k in LEAVE_ONE_OUT)
        lines.append(
            f"| `{cid}` | {cells} | {_ff(c['sum_delta_f'])} | {_ff(c['par_f'])} / {c['par_cu']:.3f}"
            f" | {_ff(c['residual_f'])} / {c['residual_cu']:.3f}"
            f" | {_ff(c['remainder_f'])} / {c['remainder_cu']:.3f} |")
    lines += ["", "## Cross-check against DR-022", "",
              "| corner | measured C_par (C_u), mean over bias | DR-022 | measured - DR-022 (C_u) |",
              "|---|---|---|---|"]
    for cid, ref in DR022.items():
        a = analysis.get(cid)
        if not a or not a["complete"]:
            lines.append(f"| `{cid}` | INCOMPLETE | {ref} | |")
            continue
        s = summarize(two_side_mean(a["p"], a["n"]))
        lines.append(f"| `{cid}` | {s['mean_cu']:.3f} (range {s['min_cu']:.3f}..{s['max_cu']:.3f}) "
                     f"| {ref} | {s['mean_cu'] - ref:+.3f} |")
    return lines


def _runs_lines(data: dict) -> list[str]:
    """The `## Runs` block: one line per variant's `klt sim` job."""
    lines = ["", "## Runs", ""]
    for v in VARIANTS:
        r = data["runs"][v]
        lines.append(f"- `{v}`: job `{r.get('job_id')}`, status `{r.get('status')}`, backend "
                     f"`{r.get('backend')}`, executing PDK `{r.get('worker_pdk')}`, "
                     f"executing simulator `{r.get('worker_ngspice')}`")
    return lines


def write_record(analysis: dict, data: dict, cids: list[str], supersedes: str,
                 workdir: Path) -> Path:
    netlist_text = (workdir / "as-committed" / "tb.spice").read_bytes().decode("utf-8")
    with _new_record(netlist_text) as (prov, corners_dir):
        requests = corners_dir / "requests"
        requests.mkdir()
        for v in VARIANTS:
            source = workdir / v
            (corners_dir / f"{v}.report.json").write_bytes((source / "report.json").read_bytes())
            for filename in ("request.json", "tb.spice"):
                (requests / f"{v}.{filename}").write_bytes((source / filename).read_bytes())
        lines = _record_lines(analysis, data, cids, supersedes, prov)
        return _publish_record(prov, lines, supersedes)


def _record_lines(analysis: dict, data: dict, cids: list[str], supersedes: str,
                  prov: evidence.ProvenanceInfo) -> list[str]:
    lines = [f"# Record {prov.record_id}", "", f"- **Record ID**: {prov.record_id}"]
    complete = [c for c in cids if analysis[c]["complete"]]
    lines += _headline_lines(complete, cids)
    lines += _result_tables(analysis, cids)
    lines += _runs_lines(data)
    # The numbers come from the EXECUTING workers, so the PDK / simulator lines
    # name theirs only when every variant's run reports the same pair; the
    # submitting host's own are listed as extras.
    env = klt_sim.executing_environment(prov, [data["runs"][v] for v in VARIANTS])
    lines += ["", "**Uncontrolled difference.** " + env["note"]]
    klt = klt_sim.client_version()
    lines += [""]
    lines += evidence.environment_block(
        env["pdk"], env["ngspice"], prov.netlist_sha,
        {"klt": klt, "AC frequency": f"{FREQ_HZ:g} Hz", "BPREF bias resistor": R_BIAS,
         **env["attribution_extra"]})
    lines += [""]
    lines += evidence.footer_lines("sim/top-plate-cpar/run_top_plate_cpar.py", supersedes)
    return lines


# --------------------------------------------------------------------------
# Replay (issue #811): resubmit a record's archived requests, byte for byte,
# on the batch fleet under the current PDK pin and mint its successor
# --------------------------------------------------------------------------
#: What a record of this campaign names as its writer.
WRITER = "sim/top-plate-cpar/run_top_plate_cpar.py"

#: Comparison tolerance of the old-vs-new table: the predecessor's printed
#: resolution. Its README records that a local probe under THIS run's PDK pin
#: reproduced its `tt_27c_1.80v` C_par to 0.001 fF, so a larger delta at a
#: corner is a resolved difference between the two records, not a rounding
#: artifact. It compares informational readings and grades nothing.
REPLAY_TOLERANCE_F = 1e-18
REPLAY_TOLERANCE_CU = 1e-3

#: Closure tolerance: the predecessor states its four contributors sum to
#: C_par "within 0.001 fF" and its two sides agree "to under 0.001 fF". At
#: its printed resolution that is a residual, remainder or P-N split that
#: prints as +-0.001 fF or less (a raw -0.0011 fF prints as -0.001 fF).
CLOSURE_TOLERANCE_F = 1.5e-18

_RECORD_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,}")


def _record_field(record_text: str, label: str) -> str | None:
    """A record's `- **<label>**: <value>` or Environment `- <label>: <value>`
    line, or None."""
    match = re.search(
        rf"^- (?:\*\*{re.escape(label)}\*\*|{re.escape(label)}): (.+)$", record_text, re.M
    )
    return match.group(1).strip() if match else None


def _writer_command(record_text: str) -> str | None:
    """The command a record's own ``Written by `...` `` footer names, or None."""
    match = re.search(r"^Written by `([^`]+)`", record_text, re.M)
    return match.group(1) if match else None


def _section(record_text: str, title_prefix: str) -> str:
    """The body of the `## <title_prefix>...` section, up to the next `## `."""
    return record_text.partition(f"\n## {title_prefix}")[2].partition("\n## ")[0]


def parse_record_id(supersedes: str) -> str:
    """The record ID out of `--supersedes`: a bare ID, a `records/<id>.md`
    path, or the Markdown link a record's own text carries."""
    reference = supersedes.partition(" -- ")[0].strip()
    link = re.fullmatch(r"\[`?records/([^/]+)\.md`?\]\((?:records/)?\1\.md\)", reference)
    value = link.group(1) if link else reference.strip("`")
    record_id = value.removeprefix("records/").removesuffix(".md")
    if not _RECORD_ID_RE.fullmatch(record_id) or value not in (record_id, f"records/{record_id}.md"):
        raise ValueError("expected a record ID or a records/<id>.md reference")
    return record_id


def check_archived_request(request: dict, cids: list[str], name: str) -> None:
    """The archived request must be the one this campaign builds today for
    `cids` at its own per-unit timeout, so the replay measures the same
    corners through the same ten AC steps."""
    timeout_s = (request.get("options") or {}).get("timeout_s")
    if not klt_sim.finite(timeout_s) or timeout_s <= 0:
        raise ValueError(f"{name}: no positive options.timeout_s")
    expected = build_request("tb.spice", cids, timeout_s=float(timeout_s))
    if request not in (expected, {**expected, "backend": "batch"}):
        raise ValueError(f"{name}: is not the request this campaign builds for its 13 corners")


def check_printed_figures(record_text: str, analysis: dict, cids: list[str]) -> None:
    """Compare all four measurement tables using the record writer's precision."""
    for cid in cids:
        if not analysis[cid]["complete"]:
            raise ValueError(f"the archived reports leave {cid} incomplete; the record printed it complete")

    tables = _result_tables(analysis, cids)
    rendered = "\n".join(tables)
    for heading in tables:
        if heading.startswith("## "):
            title = heading.removeprefix("## ")
            expected = Counter(line for line in _section(rendered, title).splitlines() if line.startswith("|"))
            recorded = Counter(line for line in _section(record_text, title).splitlines() if line.startswith("|"))
            if expected != recorded:
                row = next(iter((expected - recorded) or (recorded - expected)))
                raise ValueError(f"the archived reports do not reproduce the record's {title} table: {row}")


class ReplayPredecessor(NamedTuple):
    record_id: str
    text: str
    snapshot: str
    decks: dict[str, bytes]
    request_bytes: bytes
    request: dict
    reports: dict[str, dict]
    analysis: dict


def load_replay_predecessor(supersedes: str) -> ReplayPredecessor:
    """Resolve and validate every replay input before allocating an evidence
    id or submitting: the record, its netlist snapshot, the six archived
    deck + request pairs under `corners/<id>/requests/`, and the six archived
    reports beside them."""
    record_id = parse_record_id(supersedes)
    text = (EXPERIMENT_DIR / "records" / f"{record_id}.md").read_text()
    if f"- **Record ID**: {record_id}" not in text.splitlines():
        raise ValueError("record ID differs from the requested predecessor")
    environment = _section(text, "Environment")
    if not all(_record_field(environment, field) for field in ("PDK", "ngspice")):
        raise ValueError("missing PDK or ngspice in the predecessor's Environment block")
    if _writer_command(text) not in (WRITER, WRITER + " --replay"):
        raise ValueError("the predecessor was not written by this campaign's runner")
    snapshot = (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").read_bytes().decode("utf-8")
    if _record_field(environment, "DUT netlist sha256") != f"`{evidence.sha256_text(snapshot)}`":
        raise ValueError(f"DUT snapshot {record_id}.spice differs from its recorded SHA-256")
    archived = EXPERIMENT_DIR / "corners" / record_id
    cids = corner_ids()
    inputs = archived / "requests"
    decks = {v: (inputs / f"{v}.tb.spice").read_bytes() for v in VARIANTS}
    request_payloads = {(inputs / f"{v}.request.json").read_bytes() for v in VARIANTS}
    if len(request_payloads) != 1:
        raise ValueError("the archived requests are not identical across the six variants")
    request_bytes = request_payloads.pop()
    request = json.loads(request_bytes)
    check_archived_request(request, cids, "archived request")
    reports = {v: json.loads((archived / f"{v}.report.json").read_text()) for v in VARIANTS}
    # One DUT and one stimulus: the as-committed deck IS the snapshot (its
    # first line is the deck title), and every other deck is that deck minus
    # exactly its named instance lines, behind the title naming the variant.
    if decks["as-committed"] != snapshot.encode("utf-8") or snapshot.partition("\n")[0] != _deck_title("as-committed"):
        raise ValueError("the archived as-committed deck is not this campaign's record snapshot")
    for v, names in {**LEAVE_ONE_OUT, "all-removed": ALL_REMOVED}.items():
        expected = _deck_title(v) + "\n" + remove_instances(snapshot, names).partition("\n")[2]
        if decks[v] != expected.encode("utf-8"):
            raise ValueError(f"archived deck {v}.tb.spice is not the as-committed deck minus its named instances")
    for v, report in reports.items():
        problems = _report_input_shortfalls(v, report, decks[v], request)
        if problems:
            raise ValueError("; ".join(problems))
    data = assemble({v: read_report(reports[v]) for v in VARIANTS}, cids, "batch", echo=False)
    analysis = analyze(data, cids)
    check_printed_figures(text, analysis, cids)
    return ReplayPredecessor(record_id, text, snapshot, decks, request_bytes, request, reports, analysis)


def _requested_points(request: dict) -> set[tuple[str, float, float]]:
    axes = request["corners"]
    points = product(axes["process"], axes["temperature_c"], axes["supply_v"][SUPPLY_KEY])
    excluded = {(c["process"], c["temperature_c"], c["supply_v"][SUPPLY_KEY]) for c in request.get("exclude", [])}
    return set(points) - excluded


def check_corner_identities(report: dict, cids: list[str] | dict, *,
                            allow_missing: bool = False) -> str | None:
    """Match each klt row's single-supply ID to its coordinates and the exact requested grid."""
    expected = (_requested_points(cids) if isinstance(cids, dict)
                else {corners_mod.parse_corner_id(cid) for cid in cids})
    counts: Counter[tuple[str, float, float]] = Counter()
    for c in klt_sim.report_corners(report):
        supply = (c.get("supply_v") or {}).get(SUPPLY_KEY)
        if supply is None:
            supply = (c.get("params") or {}).get(SUPPLY_KEY)
        if supply is None:
            return f"corner {c.get('corner_id')!r} reports neither supply_v[{SUPPLY_KEY!r}] nor params[{SUPPLY_KEY!r}]"
        process, temp = c.get("process"), c.get("temperature_c")
        if not isinstance(process, str) or not klt_sim.finite(temp) or not klt_sim.finite(supply):
            return f"invalid corner coordinates: {(process, temp, supply)!r}"
        expected_id = f"{process}/{supply:.3f}V/{temp:g}C"
        if c.get("corner_id") != expected_id:
            return f"corner ID {c.get('corner_id')!r} disagrees with its coordinates (expected {expected_id!r})"
        counts[(process, temp, supply)] += 1
    duplicates = sorted(point for point, count in counts.items() if count > 1)
    missing = [] if allow_missing else sorted(expected - counts.keys())
    extra = sorted(counts.keys() - expected)
    if duplicates or missing or extra:
        return (f"report corners do not match the request (duplicated: {duplicates or 'none'}; "
                f"missing: {missing or 'none'}; unrequested: {extra or 'none'})")
    return None


def check_input_hash(report: dict, deck: bytes) -> str | None:
    """None when the report's input hash is the submitted deck's; otherwise
    the mismatch. A report of some other deck never becomes evidence."""
    submitted = f"sha256:{hashlib.sha256(deck).hexdigest()}"
    measured = ((report.get("provenance") or {}).get("input") or {}).get("content_hash")
    return None if measured == submitted else f"the report's input hash ({measured}) is not the submitted deck's ({submitted})"


def check_measurement_steps(report: dict, steps: list[dict], *, allow_missing: bool = False) -> str | None:
    """Bind each qualified measurement name to its AC step before indexing by name."""
    expected = {
        f"{step['name']}.{measurement['name']}": step["name"]
        for step in steps for measurement in step["measurements"]
    }
    for corner in klt_sim.report_corners(report):
        cid = corner.get("corner_id")
        remaining = expected.copy()
        for row in corner.get("measurements") or []:
            if not isinstance(row, dict):
                return f"{cid}: invalid measurement row {row!r}"
            name, step = row.get("name"), row.get("step")
            if not isinstance(name, str) or name not in expected or step != expected[name]:
                return f"{cid}: unexpected measurement {name!r} for step {step!r}"
            if name not in remaining:
                return f"{cid}: duplicate measurement {name!r} for step {step!r}"
            del remaining[name]
        if remaining and not allow_missing:
            return f"{cid}: missing measurements: {', '.join(sorted(remaining))}"
    return None


def _report_input_shortfalls(variant: str, report: dict, deck: bytes, request: dict,
                             *, allow_missing: bool = False) -> list[str]:
    checks = (
        check_input_hash(report, deck),
        check_corner_identities(report, request, allow_missing=allow_missing),
        check_measurement_steps(report, request["analysis_steps"], allow_missing=allow_missing),
    )
    return [f"{variant}: {problem}" for problem in checks if problem]


def target_pdk_line(request: dict) -> str:
    """The PDK line every executing worker must report for a replay of
    `request`: the PDK the request itself names, at the `sim/pdk.json` pin."""
    return f"{request['models']['pdk']} @ {pdk.resolve().open_pdks_commit_expected}"


def _replay_infos(reports: dict[str, dict]) -> dict[str, dict]:
    """Read each job's provenance, including older reports that hashed the client binary."""
    infos = {}
    for v, report in reports.items():
        info = klt_sim.run_info(report)
        build = (report.get("environment") or {}).get("engine_build") or {}
        banner = klt_sim.ngspice_from_banner(build.get("version_banner")) if isinstance(build, dict) else None
        capture = ((info["remote"] or {}).get("worker_environment") or {}).get("simulator") or {}
        captured_digest = capture.get("binary_sha256")
        worker = info["worker_ngspice"]
        digest = info["worker_ngspice_binary_sha256"]
        if banner and worker and banner != worker:
            info["worker_ngspice_binary_sha256"] = None
            info["worker_ngspice_binary_sha256_reason"] = f"engine_build identifies {banner}, worker reports {worker}"
        elif digest is not None and digest != captured_digest:
            info["worker_ngspice_binary_sha256"] = None
            info["worker_ngspice_binary_sha256_reason"] = (
                "worker capture has no binary_sha256" if captured_digest is None else
                "engine_build digest differs from the worker capture"
            )
        infos[v] = info
    return infos


def replay_shortfalls(reports: dict[str, dict], decks: dict[str, bytes], cids: list[str],
                      analysis: dict | None, target: str, *, request: dict | None = None,
                      predecessor_jobs: set[str] | None = None) -> list[str]:
    """Check job provenance, corner coordinates and AC steps before decoding.
    Callers with a decoded analysis can check measurement completeness here too."""
    if request is None:
        request = build_request("tb.spice", cids)
    infos = _replay_infos(reports)
    job_owners = dict.fromkeys(predecessor_jobs or (), "the predecessor")
    problems = []
    for v in VARIANTS:
        info = infos[v]
        # The archived single-job requests produce one job row per variant.
        if info["sharded"] or len(info["jobs"]) != 1:
            problems.append(f"{v}: expected one unsharded batch job with a job_id")
        else:
            job = info["jobs"][0]
            for field in ("job_id", "runner_klt_version", "client_klt_version"):
                value = job[field]
                if not isinstance(value, str) or value.strip().lower() in ("", "unknown", "none"):
                    problems.append(f"{v}: missing {field}")
                elif field == "job_id":
                    job_id = value.strip()
                    if job_id in job_owners:
                        problems.append(f"{v}: job {job_id} already used by {job_owners[job_id]}")
                    else:
                        job_owners[job_id] = v
            if job["state"] != "done" or str(job["exit_code"]) != "0":
                problems.append(f"{v}: job {job['job_id']} reported state {job['state']}, exit {job['exit_code']}")
        if info["worker_pdk"] != target:
            problems.append(f"{v}: executing-worker PDK is not `{target}` (seen: {info['worker_pdks_seen'] or 'none'})")
        if not info["worker_ngspice"]:
            problems.append(f"{v}: no single executing-worker ngspice version")
        problems.extend(_report_input_shortfalls(v, reports[v], decks[v], request))
    ngs = {infos[v]["worker_ngspice"] for v in VARIANTS}
    if len(ngs) != 1 or None in ngs:
        problems.append(f"no single executing-worker ngspice version across the six variants (seen: {sorted(str(x) for x in ngs)})")
    digests = {infos[v]["worker_ngspice_binary_sha256"] for v in VARIANTS}
    if len(digests) != 1 or None in digests:
        seen: set[str] = set()
        for v in VARIANTS:
            d = infos[v]["worker_ngspice_binary_sha256"]
            reason = infos[v]["worker_ngspice_binary_sha256_reason"]
            seen.add(repr(d) if d is not None else (f"null ({reason})" if reason else "null"))
        problems.append("no single executing-worker ngspice binary sha256 across the six variants (seen: "
                        + ", ".join(sorted(seen)) + ")")
    if analysis is not None:
        incomplete = _measurement_shortfall(analysis, cids)
        if incomplete:
            problems.append(incomplete)
    return problems


def _measurement_shortfall(analysis: dict, cids: list[str]) -> str | None:
    incomplete = [c for c in cids if not analysis[c]["complete"]]
    if incomplete:
        return "corners incomplete in at least one variant: " + ", ".join(incomplete)
    return None


def campaign_digest(infos: dict[str, dict]) -> str | None:
    """The worker digest common to all six reports, if established."""
    digests = {info["worker_ngspice_binary_sha256"] for info in infos.values()}
    return digests.pop() if len(digests) == 1 else None


def _klt_versions(infos: dict[str, dict], field: str) -> str:
    versions = {job.get(field) or "unknown" for info in infos.values() for job in (info["jobs"] or [{}])}
    return ", ".join(sorted(versions))


def _klt_run_lines(infos: dict[str, dict], record_id: str) -> list[str]:
    """The record's `## klt sim runs` block: per variant, the batch job, the
    executing PDK/simulator, the tool versions and the worker digest."""
    lines = [
        "## `klt sim` runs", "",
        "| variant | job | state | exit | elapsed (s) | runner klt | client klt | executing PDK | executing simulator | worker ngspice sha256 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for v in VARIANTS:
        info = infos[v]
        job = info["jobs"][0]
        lines.append(
            f"| `{v}` | `{job.get('job_id')}` | `{job.get('state')}` | `{job.get('exit_code')}` | "
            f"{job.get('elapsed_seconds')} | `{job.get('runner_klt_version')}` | "
            f"`{job.get('client_klt_version')}` (`{job.get('runner_compatibility')}`) | "
            f"`{info['worker_pdk']}` | `{info['worker_ngspice']}` | `{info['worker_ngspice_binary_sha256']}` |")
    lines += [
        "",
        f"- request and deck per variant: `corners/{record_id}/requests/<variant>.request.json` "
        f"and `<variant>.tb.spice`; raw report per variant: `corners/{record_id}/<variant>.report.json`",
        f"- executing ngspice binary sha256 (worker, one digest across all six jobs): `{campaign_digest(infos)}`, "
        "sourced from each report's `environment.engine_build.binary_sha256`",
        "",
    ]
    return lines


def _summary(analysis: dict, cid: str) -> dict | None:
    a = analysis[cid]
    return summarize(two_side_mean(a["p"], a["n"])) if a["complete"] else None


def _max_pn(analysis: dict, cid: str) -> float | None:
    a = analysis[cid]
    if not a["complete"]:
        return None
    return max(abs(p["c_par_f"] - n["c_par_f"]) for p, n in zip(a["p"], a["n"], strict=True))


def _within(values: list[tuple[float, str]], tolerance: float) -> tuple[list[str], list[str]]:
    within = [cid for d, cid in values if abs(d) <= tolerance]
    moved = [(d, cid) for d, cid in values if abs(d) > tolerance]
    return within, [cid for _, cid in moved]


def comparison_lines(old: ReplayPredecessor, new_analysis: dict, cids: list[str],
                     record_id: str) -> list[str]:
    """Old vs new per corner at the predecessor's printed precision, every
    figure computed by this runner's `analyze()` from the two records' own
    committed reports. The campaign has no pass/fail threshold; the verdict
    of interest is completeness, and what the deltas show is how much the
    PDK pin (and simulator) change moved each reading."""
    tol_f, tol_cu = REPLAY_TOLERANCE_F, REPLAY_TOLERANCE_CU
    tol_f_ff, tol_cu_txt = tol_f * 1e15, f"{tol_cu:g}"
    lines = [
        f"## Comparison with the superseded record (`{old.record_id}`, issue #811)", "",
        "Both sides are computed by this runner's own `analyze()` from the two records' "
        "committed batch reports -- the predecessor's six under "
        f"`corners/{old.record_id}/`, this run's six under `corners/{record_id}/` -- so the "
        "old figures are the archived measurements at full precision, not a re-reading "
        "of its printed tables (which they reproduce at the printed three decimals; the "
        "replay refuses to proceed otherwise). This campaign has no ratified pass/fail "
        "threshold: its verdict is whether all 13 corners are complete, and every "
        "capacitance is an informational reading. Deltas are new minus old. The "
        f"comparison tolerance is {tol_f_ff:g} fF ({tol_cu_txt} C_u), the predecessor's "
        "printed resolution. A delta beyond it "
        "is a resolved difference between the two records and is listed; it is not a pass "
        "or fail, and no spec line is read against it.", "",
        "| corner-id | C_u old (fF) | C_u new (fF) | C_par old (fF) | C_par new (fF) | delta (fF) | "
        f"C_par old (C_u) | C_par new (C_u) | delta (C_u) | C_par within {tol_f_ff:g} fF | C_par within {tol_cu_txt} C_u |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    d_par_f: list[tuple[float, str]] = []
    d_par_cu: list[tuple[float, str]] = []
    d_cu: list[tuple[float, str]] = []
    incomplete: list[str] = []
    for cid in cids:
        o, n = _summary(old.analysis, cid), _summary(new_analysis, cid)
        if o is None or n is None:
            incomplete.append(cid)
            lines.append(f"| `{cid}` | -- | -- | -- | -- | -- | -- | -- | -- | -- | INCOMPLETE ({'there' if o is None else 'here'}) |")
            continue
        f_delta, cu_delta, cap_delta = n["mean_f"] - o["mean_f"], n["mean_cu"] - o["mean_cu"], n["c_u_mean_f"] - o["c_u_mean_f"]
        d_par_f.append((f_delta, cid)); d_par_cu.append((cu_delta, cid)); d_cu.append((cap_delta, cid))
        ok_f, ok_cu = abs(f_delta) <= tol_f, abs(cu_delta) <= tol_cu
        lines.append(
            f"| `{cid}` | {_ff(o['c_u_mean_f'])} | {_ff(n['c_u_mean_f'])} | {_ff(o['mean_f'])} | {_ff(n['mean_f'])} | "
            f"{f_delta * 1e15:+.3f} | {o['mean_cu']:.3f} | {n['mean_cu']:.3f} | {cu_delta:+.3f} | {'yes' if ok_f else 'MOVED'} | {'yes' if ok_cu else 'MOVED'} |")
    n_ok = len(cids) - len(incomplete)
    lines.append("")
    lines.append(f"- **Measurement completeness**: {n_ok}/{len(cids)} corners complete in all six variants here; "
                 f"{sum(1 for c in cids if old.analysis[c]['complete'])}/{len(cids)} there."
                 + (" Incomplete here: " + ", ".join(f"`{c}`" for c in incomplete) + "." if incomplete else ""))
    for label, values, unit, tol in (("C_u, the array's unit cap", d_cu, "fF", tol_f),
                                     ("C_par mean", d_par_f, "fF", tol_f),
                                     ("C_par mean", d_par_cu, "C_u", tol_cu)):
        if values:
            largest, where = max(values, key=lambda x: abs(x[0]))
            within, moved = _within(values, tol)
            tol_txt = tol * 1e15 if unit == "fF" else tol
            lines.append(f"- **{label} ({unit})**: largest |delta| {abs(largest) * (1e15 if unit == 'fF' else 1.0):.3f} at `{where}`; "
                         f"{len(within)}/{len(values)} corners within the {tol_txt:g} {unit} tolerance"
                         + (" (moved at " + ", ".join(f"`{c}`" for c in moved) + ")." if moved else "."))
    # Contributor deltas and ranking, per corner.
    lines += [
        "",
        "| corner-id | " + " | ".join(f"delta {CONTRIBUTORS[k]} (fF)" for k in LEAVE_ONE_OUT)
        + " | contributor ranking | residual old -> new (fF) | remainder old -> new (fF) | max abs P-N old -> new (fF) |",
        "|---|" + "---|" * (len(LEAVE_ONE_OUT) + 4),
    ]
    ranking_changed: list[str] = []
    closure_bad: list[str] = []
    for cid in cids:
        if cid in incomplete or not old.analysis[cid]["complete"]:
            lines.append(f"| `{cid}` | -- | -- | -- | -- | -- | -- | -- | -- |")
            continue
        oc, nc = old.analysis[cid]["composition"], new_analysis[cid]["composition"]
        order = sorted(LEAVE_ONE_OUT, key=lambda k: -oc["contrib_f"][k])
        if sorted(LEAVE_ONE_OUT, key=lambda k: -nc["contrib_f"][k]) != order:
            ranking_changed.append(cid)
        closure_ok = (abs(nc["residual_f"]) <= CLOSURE_TOLERANCE_F
                      and abs(nc["remainder_f"]) <= CLOSURE_TOLERANCE_F
                      and (_max_pn(new_analysis, cid) or 0.0) <= CLOSURE_TOLERANCE_F)
        if not closure_ok:
            closure_bad.append(cid)
        cells = " | ".join(f"{(nc['contrib_f'][k] - oc['contrib_f'][k]) * 1e15:+.3f}" for k in LEAVE_ONE_OUT)
        lines.append(
            f"| `{cid}` | {cells} | {'same' if cid not in ranking_changed else 'CHANGED'} | "
            f"{_ff(oc['residual_f'])} -> {_ff(nc['residual_f'])} | {_ff(oc['remainder_f'])} -> {_ff(nc['remainder_f'])} | "
            f"{_ff(_max_pn(old.analysis, cid))} -> {_ff(_max_pn(new_analysis, cid))} |")
    compared = [c for c in cids if c not in incomplete and old.analysis[c]["complete"]]
    lines += [
        "",
        f"- **Contributor ranking**: {len(compared) - len(ranking_changed)}/{len(compared)} corners rank the four "
        "contributors in the same order in both records"
        + (" (changed at " + ", ".join(f"`{c}`" for c in ranking_changed) + ")." if ranking_changed else "."),
        f"- **Closure (the campaign's own checks, 0.001 fF as printed)**: {len(compared) - len(closure_bad)}/{len(compared)} "
        "corners keep the four contributors summing to C_par within the residual, the all-removed remainder "
        "inside tolerance, and the two sides agreeing"
        + (" (outside at " + ", ".join(f"`{c}`" for c in closure_bad) + ")." if closure_bad else "."),
    ]
    dr_changed = []
    for cid, ref in DR022.items():
        o, n = _summary(old.analysis, cid), _summary(new_analysis, cid)
        if o is None or n is None:
            continue
        if (o["mean_cu"] - ref > 0) != (n["mean_cu"] - ref > 0):
            dr_changed.append(cid)
    lines.append(
        f"- **DR-022 cross-check**: the sign of (measured - DR-022) in C_u is the same in both records at "
        f"{len(DR022) - len(dr_changed)}/{len(DR022)} corners" + (" (changed at " + ", ".join(f"`{c}`" for c in dr_changed) + ")." if dr_changed else "."))
    return lines


def _current_deck_comparison(old: ReplayPredecessor) -> str:
    """Compare generated deck bodies with archived bodies independently of the batch inputs."""
    try:
        dut = DUT_NETLIST.read_text()
        changed = [v for v in VARIANTS if build_body(dut, v).encode("utf-8") != old.decks[v]]
    except (OSError, ValueError, RuntimeError) as exc:
        return f"The current checkout could not generate comparable deck bodies ({exc})."
    if changed:
        return "Deck bodies generated from the current checkout differ for " + ", ".join(changed) + "."
    return ("Generating the six deck bodies from this checkout's `design/sar_adc_top.spice` "
            "reproduces all six archived bodies byte for byte.")


def _job_ceiling_summary(infos: dict[str, dict]) -> str:
    """Describe each reported bound against its own ceiling, grouping identical results."""
    summaries: dict[str, list[str]] = {}
    for variant, info in infos.items():
        ceiling = (info["remote"] or {}).get("job_ceiling") or {}
        bound, limit = ceiling.get("job_bound_s"), ceiling.get("max_job_seconds")
        if klt_sim.finite(bound) and klt_sim.finite(limit):
            relation = "exceeds" if bound > limit else "fits within"
            summary = (f"the conservative serial bound of {bound:g} s {relation} "
                       f"the fleet's whole-job ceiling of {limit:g} s")
            if ceiling.get("check"):
                summary += f" (`job_ceiling_check` set to `{ceiling['check']}`)"
        else:
            summary = "the report lacks a numeric job bound or ceiling"
        summaries.setdefault(summary, []).append(variant)
    if len(summaries) == 1:
        return next(iter(summaries))
    return "; ".join(f"{', '.join(variants)}: {summary}" for summary, variants in summaries.items())


def difference_lines(old: ReplayPredecessor, infos: dict[str, dict], record_id: str) -> list[str]:
    """Compare the selected predecessor's environment and batch reports with this run."""
    old_env = _section(old.text, "Environment")
    old_info = _replay_infos(old.reports)
    old_digest = campaign_digest(old_info)
    if old_digest:
        old_binary = f"worker SHA-256 `{old_digest}`"
    else:
        reasons = {i["worker_ngspice_binary_sha256_reason"] for i in old_info.values()}
        detail = ", ".join(sorted(r for r in reasons if r))
        old_binary = "no common worker SHA-256 established" + (f": {detail}" if detail else "")
    old_ceiling = _job_ceiling_summary(old_info)
    new_ceiling = _job_ceiling_summary(infos)
    ceilings = (f"In both runs, {new_ceiling}." if old_ceiling == new_ceiling else
                f"For the predecessor, {old_ceiling}. For the replay, {new_ceiling}.")
    timeout_s = old.request["options"]["timeout_s"]

    def slowest(infos: dict[str, dict]) -> int:
        return max((j.get("elapsed_seconds") or 0) for i in infos.values() for j in (i["jobs"] or [{}]))

    return [
        "",
        "### Differences from the superseded record that bear on the comparison", "",
        f"- **PDK**: {_record_field(old_env, 'PDK')} there and `{infos['as-committed']['worker_pdk']}` "
        "here, the current sim/pdk.json pin on all six workers.",
        f"- **Simulator**: {_record_field(old_env, 'ngspice')} there ({old_binary}). This run used "
        f"`{infos['as-committed']['worker_ngspice']}` with worker SHA-256 `{campaign_digest(infos)}`.",
        f"- **Execution**: the predecessor submitted the six requests from client klt "
        f"`{_klt_versions(old_info, 'client_klt_version')}` to runner klt `{_klt_versions(old_info, 'runner_klt_version')}`. "
        f"This replay used client klt `{_klt_versions(infos, 'client_klt_version')}` and runner klt "
        f"`{_klt_versions(infos, 'runner_klt_version')}`, one batch job per archived request.",
        "- **DUT**: the batch jobs used the archived deck bodies. The as-committed deck and both snapshots "
        f"(`netlist-snapshots/{old.record_id}.spice` and `netlist-snapshots/{record_id}.spice`) have SHA-256 "
        f"`{evidence.sha256_text(old.snapshot)}`. " + _current_deck_comparison(old),
        f"- **Stimulus and ablation decks**: the six archived `corners/{old.record_id}/requests/<variant>.tb.spice`, "
        "byte for byte. Checked before submission: the as-committed deck is the snapshot, and each leave-one-out "
        "deck is that deck minus exactly its named instance lines.",
        f"- **Request**: the archived `corners/{old.record_id}/requests/<variant>.request.json`, byte for byte and "
        "identical for all six variants (checked): the 13 corners as a 9x3x3 cross product less its excludes, the "
        f"ten AC steps, `options.timeout_s` {timeout_s:g}. {ceilings} "
        f"The slowest of the six jobs here finished in {slowest(infos)} s (there: {slowest(old_info)} s). "
        "No request field was changed to make the replay fit.",
        "",
    ]


def _replay_record_lines(old: ReplayPredecessor, analysis: dict, data: dict, cids: list[str],
                         reports: dict[str, dict], prov: evidence.ProvenanceInfo) -> list[str]:
    """The superseding record, from the replayed batch reports."""
    record_id = prov.record_id
    complete = [c for c in cids if analysis[c]["complete"]]
    infos = _replay_infos(reports)

    lines: list[str] = []
    a = lines.append
    a("# CDAC top-plate parasitic capacitance C_par -- replay on the batch fleet -- " + record_id)
    a("")
    a(f"- **Record ID**: {record_id}")
    lines += _headline_lines(complete, cids, dut_note=" from the predecessor's archived decks")
    a(
        f"- **Supersession**: issue #811's requalification under the current `open_pdks` pin: this record "
        f"supersedes [`records/{old.record_id}.md`]({old.record_id}.md) for the same claim. It replays that "
        "record's own DUT and stimulus -- its six archived deck + request pairs, byte for byte, six `klt sim` "
        "jobs on the batch fleet -- and the section \"Comparison with the superseded record\" below states what "
        "the two runs share and what differs between them."
    )
    a(
        f"- **Netlist provenance**: archived DUT `netlist-snapshots/{old.record_id}.spice` (the predecessor's "
        "own snapshot of the as-committed `design/sar_adc_top.spice` deck body, byte-identical here as "
        f"`netlist-snapshots/{record_id}.spice`). The six replayed decks and requests are "
        f"committed under `corners/{record_id}/requests/`."
    )
    lines += _result_tables(analysis, cids)
    lines += _runs_lines(data)
    a("")
    lines += _klt_run_lines(infos, record_id)
    lines += comparison_lines(old, analysis, cids, record_id)
    lines += difference_lines(old, infos, record_id)
    env = klt_sim.executing_environment(prov, list(infos.values()))
    lines.append("**Uncontrolled difference.** " + env["note"])
    a("")
    lines += evidence.environment_block(
        env["pdk"], env["ngspice"], prov.netlist_sha,
        {"klt (client)": _klt_versions(infos, "client_klt_version"),
         "klt (fleet runner)": _klt_versions(infos, "runner_klt_version"),
         "AC frequency": f"{FREQ_HZ:g} Hz", "BPREF bias resistor": R_BIAS,
         **env["attribution_extra"]})
    a("")
    lines += evidence.footer_lines(WRITER + " --replay", old.record_id)
    return lines


def _require_chain_head(supersedes: str) -> None:
    if supersedes in ("", "(none)"):
        return
    record_id = parse_record_id(supersedes)
    successor = find_superseding_sibling(EXPERIMENT_DIR / "records" / f"{record_id}.md")
    if successor is not None:
        raise ValueError(f"Refusing to supersede {record_id}: {successor.name} already does.")


@contextlib.contextmanager
def _publication_lock():
    """Exclusive advisory lock on `records/` itself, so no lock file is left
    in the evidence tree."""
    records_dir = EXPERIMENT_DIR / "records"
    records_dir.mkdir(exist_ok=True)
    fd = os.open(records_dir, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def _new_record(netlist_text: str):
    """Reserve the shared ID by exclusive mkdir. Keep the snapshot private until publication."""
    record_id = evidence.new_record_id()
    for path in (EXPERIMENT_DIR / "records" / f"{record_id}.md",
                 EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice"):
        if os.path.lexists(path):
            raise FileExistsError(f"Evidence already exists: {path}")
    # Both writers must own this directory before writing any evidence for the ID.
    # A failed submission leaves the directory reserved with its diagnostic artifacts.
    corners_dir = EXPERIMENT_DIR / "corners" / record_id
    corners_dir.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=".top-plate-", dir=EXPERIMENT_DIR) as staging:
        prov = evidence.resolve_provenance(Path(staging), netlist_text, record_id=record_id)
        try:
            yield prov, corners_dir
        except (OSError, ValueError, klt_sim.SubmitError):
            print(f"Run artifacts are kept in {corners_dir}.", file=sys.stderr)
            raise


def _publish_record(prov: evidence.ProvenanceInfo, lines: list[str], supersedes: str) -> Path:
    """Install completed files under the chain lock, then atomically advance LATEST."""
    staging = prov.record_path.parent.parent
    prov.record_path.write_text("\n".join(lines) + "\n")
    latest = evidence.write_latest_pointer(staging, prov.record_id)
    snapshot = Path("netlist-snapshots") / f"{prov.record_id}.spice"
    record = Path("records") / prov.record_path.name
    with _publication_lock(), contextlib.ExitStack() as rollback:
        _require_chain_head(supersedes)
        (EXPERIMENT_DIR / snapshot.parent).mkdir(exist_ok=True)
        for relative in (snapshot, record):
            destination = EXPERIMENT_DIR / relative
            os.link(staging / relative, destination)
            rollback.callback(destination.unlink)
        latest.replace(EXPERIMENT_DIR / "records" / "LATEST")
        rollback.pop_all()
    path = EXPERIMENT_DIR / record
    print(f"\nRecord written: {os.path.relpath(path, REPO_ROOT)}")
    return path


def run_replay(supersedes: str, backend: str | None = None,
               capacity_wait_s: float = klt_sim.DEFAULT_CAPACITY_WAIT_S) -> int:
    """Replay a record's six archived deck + request pairs on the batch fleet
    under the current PDK pin and mint its superseding record (issue #811).

    Every archived input is validated before anything is allocated or
    submitted. Publication requires six fresh jobs, each reporting the
    submitted deck and every requested measurement at all 13 corners.
    The six workers must agree on the target PDK pin, one ngspice version and one
    binary digest. `capacity_wait_s` may lengthen the harness's
    `--wait-for-capacity` but never shorten or drop it: a superseding grid
    requires the batch backend."""
    floor = klt_sim.DEFAULT_CAPACITY_WAIT_S
    if capacity_wait_s is None or not math.isfinite(capacity_wait_s) or capacity_wait_s < floor:
        print(f"Refusing capacity wait {capacity_wait_s!r}: it must be a finite number of seconds, at least {floor:g}.",
              file=sys.stderr)
        return 1
    if backend not in (None, "batch"):
        print("A superseding grid requires the batch backend.", file=sys.stderr)
        return 1
    gate = toolchain.preflight()
    if gate is not None:
        return gate
    try:
        old = load_replay_predecessor(supersedes)
        _require_chain_head(old.record_id)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot replay predecessor {supersedes!r}: {exc}", file=sys.stderr)
        return 1

    try:
        with _new_record(old.snapshot) as (prov, corners_dir):
            _replay_jobs(old, prov, corners_dir, capacity_wait_s)
    except (OSError, ValueError, klt_sim.SubmitError) as exc:
        print(f"Cannot publish a successor to {old.record_id}: {exc}", file=sys.stderr)
        return 1
    return 0


def _replay_jobs(old: ReplayPredecessor, prov: evidence.ProvenanceInfo, corners_dir: Path,
                 capacity_wait_s: float) -> None:
    cids = corner_ids()
    requests_dir = corners_dir / "requests"
    requests_dir.mkdir()
    for v in VARIANTS:
        (requests_dir / f"{v}.tb.spice").write_bytes(old.decks[v])
        (requests_dir / f"{v}.request.json").write_bytes(old.request_bytes)

    reports: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="top-plate-cpar-replay-") as scratch:
        for v in VARIANTS:
            stage = Path(scratch) / v
            stage.mkdir()
            (stage / "tb.spice").write_bytes(old.decks[v])
            (stage / "request.json").write_bytes(old.request_bytes)
            reports[v] = klt_sim.submit(
                stage / "request.json", stage / "out", backend="batch",
                capacity_wait_s=capacity_wait_s, label=f"top-plate-cpar replay {v}",
                report_path=corners_dir / f"{v}.report.json",
            )

    predecessor_jobs = {
        job["job_id"].strip() for report in old.reports.values()
        for job in klt_sim.run_info(report)["jobs"] if isinstance(job["job_id"], str)
    }
    shortfalls = replay_shortfalls(reports, old.decks, cids, None, target_pdk_line(old.request),
                                   request=old.request, predecessor_jobs=predecessor_jobs)
    if shortfalls:
        raise ValueError("; ".join(shortfalls))
    data = assemble({v: read_report(reports[v]) for v in VARIANTS}, cids, "batch")
    analysis = analyze(data, cids)
    for cid in cids:
        s = _summary(analysis, cid)
        print(f"  {cid}: " + ("INCOMPLETE" if s is None else
                               f"C_par mean {_ff(s['mean_f'])} fF ({s['mean_cu']:.3f} C_u), C_u {_ff(s['c_u_mean_f'])} fF"))
    incomplete = _measurement_shortfall(analysis, cids)
    if incomplete:
        raise ValueError(incomplete)
    lines = _replay_record_lines(old, analysis, data, cids, reports, prov)
    _publish_record(prov, lines, old.record_id)
    print(f"\nOVERALL: COMPLETE ({len(cids)}/{len(cids)})")


def main(argv: list[str] | None = None) -> int:
    from harness import pdk

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--check-env", action="store_true")
    modes.add_argument("--replay", action="store_true",
                       help="resubmit a record's six archived deck + request pairs, byte for byte, on the "
                            "batch fleet under the current PDK pin and write its superseding record "
                            "(issue #811); requires --supersedes <record-id>")
    modes.add_argument("--dry-run", action="store_true",
                       help="write the decks + requests to --workdir and stop (no simulation)")
    modes.add_argument("--probe", action="store_true",
                       help="ONE corner (tt_27c_1.80v), as-committed only, local backend")
    modes.add_argument("--record", action="store_true", help="run the full grid and mint a record")
    ap.add_argument("--backend", default=None,
                    help="klt sim backend (default: klt's own / KLT_SIM_BACKEND; a multi-corner "
                         "grid must go to the batch fleet, never be looped locally)")
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--timeout-s", type=float, default=1800.0)
    ap.add_argument("--wait-for-capacity", type=float, default=klt_sim.DEFAULT_CAPACITY_WAIT_S,
                    help="seconds to wait for batch fleet capacity instead of failing the "
                         f"submit (default: {klt_sim.DEFAULT_CAPACITY_WAIT_S:g}; the host rule "
                         "in CLAUDE.md). Not passed on --backend local.")
    evidence.add_supersedes_argument(ap)
    args = ap.parse_args(argv)

    if args.replay:
        if not args.supersedes:
            ap.error("--replay replays a record's archived requests: pass --supersedes <record-id>")
        return run_replay(args.supersedes, backend=args.backend, capacity_wait_s=args.wait_for_capacity)

    info = pdk.resolve()
    if args.check_env:
        print(f"PDK: {info.variant if info.found else info.error}")
        return 0 if info.found else 1
    if not (args.dry_run or args.probe or args.record):
        ap.print_help()
        return 2
    workdir = args.workdir or Path(tempfile.mkdtemp(prefix="sim-top-plate-cpar-"))
    try:
        workdir.mkdir(parents=True, exist_ok=True)
        # write_inputs and submit share one mutable cache. Keep ownership
        # until the validated inputs and reports have been copied to evidence.
        with (workdir / ".top-plate-cpar.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return _run_from_checkout(args, workdir)
    except (OSError, ValueError, klt_sim.SubmitError) as exc:
        print(f"Cannot complete top-plate run: {exc}", file=sys.stderr)
        return 1


def _run_from_checkout(args: argparse.Namespace, workdir: Path) -> int:
    cids = corner_ids()

    if args.dry_run:
        dut_text = DUT_NETLIST.read_text()
        req = build_request("tb.spice", cids, timeout_s=args.timeout_s, backend=args.backend)
        for v in VARIANTS:
            _write_variant_inputs(workdir / v, dut_text, v, req)
        print(f"wrote {len(VARIANTS)} decks + requests under {workdir}")
        return 0

    if args.probe:
        cid = corners_mod.corner_id("tt", 27.0, NOMINAL_SUPPLY_V)
        results, _info, _req = submit_variant("as-committed", [cid], workdir, "local",
                                              args.timeout_s, capacity_wait_s=None)
        for side in ("p", "n"):
            pts = curve(results[cid], side)
            if pts is None:
                print(f"{cid} side {side}: INCOMPLETE")
                return 1
            s = summarize(pts)
            print(f"{cid} TOP_{side.upper()}: C_par mean {_ff(s['mean_f'])} fF "
                  f"({s['mean_cu']:.3f} C_u), C_u {_ff(s['c_u_mean_f'])} fF")
        return 0

    _require_chain_head(args.supersedes)
    data = collect(cids, workdir, args.backend, args.timeout_s,
                   capacity_wait_s=args.wait_for_capacity)
    write_record(analyze(data, cids), data, cids, args.supersedes, workdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
