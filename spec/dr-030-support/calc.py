#!/usr/bin/env python3
"""DR-030 support script: reproduces every number in spec/cdac-mim-model-memo.md
and the figures DR-030 quotes for the three sky130 MiM unit-capacitor models
behind the ratified 1.9000 um square plate.

  A. DR-019's drawn-side hand model (legacy coefficients, no edge term)
  B. the legacy libs.ref card with its own edge correction (m3_dw, tol_m3)
  C. the combined "continuous" card that sim/pdk.json's pinned library loads

Run: python3 spec/dr-030-support/calc.py            (file reads + arithmetic)
     python3 spec/dr-030-support/calc.py --ngspice  (also evaluate both cards)

Every coefficient is parsed from the installed sky130A tree at sim/pdk.json's
pinned open_pdks commit (checked against the variant's SOURCES file); nothing
is transcribed. --ngspice evaluates each card in ngspice at its capacitor
corners and exits 1 on a mismatch with the arithmetic. Its Monte Carlo rows
are a seeded single-run check of each card's analytic sigma, not a yield
record.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLATE_UM = 1.9000
N_BITS = 10
GRID_UM = 0.005
MC_INSTANCES = 512
MC_SEED = 1
V_REF_V = 1.8
K_B = 1.380649e-23
T_HOT_K = 125.0 + 273.15
ENOB_BASELINE = 9.0
COMBINED_LIB = "libs.tech/combined/sky130.lib.spice"
LEGACY_LIB = "libs.tech/ngspice/sky130.lib.spice"
LEGACY_CARD = "libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice"
LEGACY_RC_MODEL = "libs.tech/ngspice/sky130_fd_pr__model__r+c.model.spice"
COMBINED_CARD = "libs.tech/combined/continuous/models_capacitors.spice"
COMBINED_GLOBAL = "libs.tech/combined/continuous/models_global.spice"
LEGACY_MC_PARAMS = "libs.tech/ngspice/parameters/montecarlo.spice"
NUM_EXPR = re.compile(r"^[0-9eE+\-*/(). ]+$")


def num(expr: str) -> float:
    expr = expr.strip()
    if not NUM_EXPR.match(expr):
        sys.exit(f"refusing to evaluate {expr!r}")
    return float(eval(expr, {"__builtins__": {}}))


def resolve_pdk(allow_drift: bool) -> Path:
    cfg = json.loads((REPO_ROOT / "sim" / "pdk.json").read_text())
    pin = cfg["open_pdks_commit"]
    roots = [os.environ.get("PDK_ROOT"), os.path.expanduser(cfg["default_pdk_root"])]
    roots += [os.path.expanduser(r) for r in cfg.get("fallback_pdk_roots", [])]
    for root in roots:
        variant = Path(root) / cfg["variant"] if root else None
        sources = variant / "SOURCES" if variant else None
        if sources is None or not sources.is_file():
            continue
        commit = sources.read_text().split()[1]
        if commit != pin and not allow_drift:
            sys.exit(f"{variant} is open_pdks {commit}; sim/pdk.json pins {pin}")
        print(f"PDK: {cfg['variant']} at {variant} (open_pdks {commit}, pin {pin[:7]})")
        return variant
    sys.exit("no sky130A install with a SOURCES file; set PDK_ROOT")


class Pdk:
    def __init__(self, root: Path):
        self.root = root

    def text(self, rel: str) -> str:
        return (self.root / rel).read_text()

    def locate(self, rel: str, pattern: str, what: str) -> re.Match:
        text = self.text(rel)
        m = re.search(pattern, text, re.M)
        if not m:
            sys.exit(f"{rel}: cannot find {what}")
        lineno = text.count("\n", 0, m.start()) + 1
        shown = " ".join(m.group(0).split())
        print(f"  {rel}:{lineno}: {shown[:108]}")
        return m

    def find(self, rel: str, pattern: str, what: str) -> str:
        return self.locate(rel, pattern, what).group(1)

    def require(self, rel: str, needle: str) -> None:
        if needle not in self.text(rel):
            sys.exit(f"{rel}: expected text {needle!r} is gone; this script's arithmetic is stale")

    def lib_section(self, rel: str, section: str) -> str:
        m = re.search(rf"^\.lib {section}\n(.*?)^\.endl {section}", self.text(rel), re.M | re.S)
        if not m:
            sys.exit(f"{rel}: no .lib {section} section")
        return m.group(1)


def combined_model(pdk: Pdk) -> dict:
    print("Combined card (what the pinned library loads):")
    pdk.find(COMBINED_CARD, r"^(\.subckt\s+sky130_fd_pr__cap_mim_m3_1 .*)$", "the combined card")
    for needle in (
        "wc = {w+sw_cap_mim_dw*1e6}",
        "carea = {sw_cap_mim_ca*wc*lc*(1+mismatch_factor*MC_MM_SWITCH*AGAUSS(0,1.0,1)*sw_mm_cmim/sqrt(wc*lc*mult))}",
    ):
        pdk.require(COMBINED_CARD, needle)
    ac_um = 100.0 * float(pdk.find(COMBINED_GLOBAL, r"^\+\s*sw_mm_cmim\s*=\s*([0-9.eE+-]+)", "sw_mm_cmim"))
    corners = {}
    for name in ("nom", "low", "high"):
        rel = f"libs.tech/combined/continuous/parameters_cap_{name}.spice"
        vals = []
        for param in ("sw_cap_mim_ca", "sw_cap_mim_dw"):
            inner = pdk.find(rel, rf"{param}\s*=\s*\{{([^}}]+)\}}", param)
            nominal, delta = inner.split("+corner_factor*")
            vals.append((num(nominal), num(delta)))
        corners[name] = {"ca": vals[0][0] + vals[0][1], "dw_um": (vals[1][0] + vals[1][1]) * 1e6}
    sections = {}
    for section in ("tt", "hl", "lh"):
        inc = re.search(r"continuous/parameters_cap_(\w+)\.spice", pdk.lib_section(COMBINED_LIB, section))
        sections[section] = inc.group(1)
    return {"ac_um": ac_um, "corners": corners, "sections": sections}


def legacy_model(pdk: Pdk) -> dict:
    print("Legacy card (libs.ref):")
    pdk.find(LEGACY_CARD, r"^(\.subckt\s+sky130_fd_pr__cap_mim_m3_1 .*)$", "the legacy card")
    for needle in (
        "wc = 'w+m3_dw*1e6+tol_m3*1e6'",
        "carea = 'camimc*(wc)*(lc)'",
        "cperim = 'cpmimc*((wc)+(lc))*2'",
        "AGAUSS(0,1.0,1)*0.01*2.8*(carea + cperim)/sqrt(wc*lc*mf)",
    ):
        pdk.require(LEGACY_CARD, needle)
    card_text = pdk.text(LEGACY_CARD)
    lineno = card_text.count("\n", 0, card_text.index("0.01*2.8")) + 1
    print(f"  {LEGACY_CARD}:{lineno}: mismatch constant 0.01*2.8 -> A_C = 2.8 %*um")
    ca0 = num(pdk.find(LEGACY_MC_PARAMS, r"^\+\s*camimc\s*=\s*'([^']+)'", "camimc").replace("mim", "0"))
    cp0 = num(pdk.find(LEGACY_MC_PARAMS, r"^\+\s*cpmimc\s*=\s*'([^']+)'", "cpmimc").replace("mim", "0"))
    m3_dw_um = float(pdk.find(LEGACY_RC_MODEL, r"^\+\s*m3_dw\s*=\s*([-+0-9.eE]+)u", "m3_dw"))
    corners, sections = {}, {}
    for section in ("tt", "hl", "hh", "ll", "lh"):
        base = re.search(r"r\+c/(res_\w+__cap_\w+)\.spice", pdk.lib_section(LEGACY_LIB, section)).group(1)
        sections[section] = base
        tol_m = pdk.locate(f"libs.tech/ngspice/r+c/{base}.spice", r"^\+\s*tol_m3\s*=\s*([-+0-9.eE]+)([a-zA-Z]*)", "tol_m3")
        tol, tol_suffix = tol_m.group(1), tol_m.group(2)
        if tol_suffix not in ("u", "") or (tol_suffix == "" and float(tol) != 0.0):
            sys.exit(f"tol_m3 = {tol}{tol_suffix}: not a micrometre value this script understands")
        lin = f"libs.tech/ngspice/r+c/{base}__lin.spice"
        ca = float(pdk.find(lin, r"^\+\s*camimc\s*=\s*([-+0-9.eE]+)", "camimc"))
        cp = float(pdk.find(lin, r"^\+\s*cpmimc\s*=\s*([-+0-9.eE]+)", "cpmimc"))
        corners[base] = {"ca": ca, "cp": cp, "tol_um": float(tol)}
    return {"ac_um": 2.8, "ca0": ca0, "cp0": cp0, "m3_dw_um": m3_dw_um, "corners": corners, "sections": sections}


def combined_cu_ff(ca: float, dw_um: float, side_um: float = PLATE_UM) -> float:
    return ca * (side_um + dw_um) ** 2 * 1e15


def combined_sigma_pct(ac_um: float, dw_um: float, side_um: float = PLATE_UM) -> float:
    return ac_um / (side_um + dw_um)


def legacy_cu_ff(ca: float, cp: float, m3_dw_um: float, tol_um: float, side_um: float = PLATE_UM) -> float:
    eff = side_um + m3_dw_um + tol_um
    return (ca * eff * eff + cp * 2.0 * (eff + eff)) * 1e15


def legacy_sigma_pct(ac_um: float, m3_dw_um: float, tol_um: float, side_um: float = PLATE_UM) -> float:
    return ac_um / (side_um + m3_dw_um + tol_um)


def grid_up(side_um: float) -> float:
    return math.ceil(side_um / GRID_UM - 1e-12) * GRID_UM


def check(label: str, got: float, want: float, tol: float, fmt: str) -> None:
    if abs(got - want) > tol:
        sys.exit(f"MISMATCH: {label} = {got:.8g}, expected {want:.8g}")
    print(f"  ok  {label:<48s}{got:{fmt}}")


def kt_c_floor_ff() -> float:
    lsb = 2.0 * V_REF_V / 2.0 ** N_BITS
    ratio = 10.0 ** (6.02 * (N_BITS - ENOB_BASELINE) / 10.0)
    share = lsb / math.sqrt(12.0) * math.sqrt(ratio - 1.0) / math.sqrt(3.0)
    return 2.0 * K_B * T_HOT_K / share ** 2 / 2.0 ** (N_BITS - 1) * 1e15


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ngspice", action="store_true", help="also evaluate both cards in ngspice")
    parser.add_argument("--allow-pdk-drift", action="store_true", help="do not refuse a PDK install at another commit")
    args = parser.parse_args()
    pdk = Pdk(resolve_pdk(args.allow_pdk_drift))
    cmb = combined_model(pdk)
    leg = legacy_model(pdk)

    print("\n== Three results for the 1.9000 um plate: C_u and fractional unit mismatch ==")
    typ = leg["corners"]["res_typical__cap_typical"]
    nom = cmb["corners"]["nom"]
    a_c = legacy_cu_ff(leg["ca0"], leg["cp0"], 0.0, 0.0)
    a_s = legacy_sigma_pct(leg["ac_um"], 0.0, 0.0)
    b_c = legacy_cu_ff(leg["ca0"], leg["cp0"], leg["m3_dw_um"], 0.0)
    b_s = legacy_sigma_pct(leg["ac_um"], leg["m3_dw_um"], 0.0)
    c_c = combined_cu_ff(nom["ca"], nom["dw_um"])
    c_s = combined_sigma_pct(cmb["ac_um"], nom["dw_um"])
    for label, got, want, tol, fmt in (
        ("A  DR-019 drawn-side hand model, C_u fF", a_c, 8.6640, 5e-5, ".4f"),
        ("A  DR-019 drawn-side hand model, sigma_u %", a_s, 1.4737, 5e-5, ".4f"),
        ("B  legacy card, tol_m3 = 0, C_u fF", b_c, 8.45625, 5e-6, ".5f"),
        ("B  legacy card, tol_m3 = 0, sigma_u %", b_s, 1.4933, 5e-5, ".4f"),
        ("C  combined card, cap_nom, C_u fF", c_c, 8.4050, 5e-5, ".4f"),
        ("C  combined card, cap_nom, sigma_u %", c_s, 0.2293, 5e-5, ".4f"),
        ("B  typical corner camimc = montecarlo.spice, F", typ["ca"], leg["ca0"], 1e-25, ".5e"),
        ("B  typical corner cpmimc = montecarlo.spice, F", typ["cp"], leg["cp0"], 1e-26, ".5e"),
    ):
        check(label, got, want, tol, fmt)
    print(f"  capacitance: B vs A {(b_c / a_c - 1) * 100:+.2f} %, C vs A {(c_c / a_c - 1) * 100:+.2f} %, C vs B {(c_c / b_c - 1) * 100:+.2f} %")
    print(f"  mismatch coefficient: legacy {leg['ac_um']:.2f} %*um, combined {cmb['ac_um']:.2f} %*um, ratio {leg['ac_um'] / cmb['ac_um']:.2f}x")

    print("\n== Combined card: capacitor corners (MC_MM_SWITCH = 0 for C_u; sigma_u from the card) ==")
    print(f"  {'section':<8s}{'cap set':<8s}{'ca fF/um2':>10s}{'dw um':>7s}{'s_eff um':>10s}{'C_u fF':>10s}{'vs nom':>8s}{'sigma_u %':>11s}")
    cmb_rows = []
    for section in ("tt", "hl", "lh"):
        c = cmb["corners"][cmb["sections"][section]]
        cu = combined_cu_ff(c["ca"], c["dw_um"])
        cmb_rows.append((section, cu, combined_sigma_pct(cmb["ac_um"], c["dw_um"])))
        print(f"  {section:<8s}{cmb['sections'][section]:<8s}{c['ca'] * 1e15:>10.3f}{c['dw_um']:>7.3f}{PLATE_UM + c['dw_um']:>10.3f}{cu:>10.4f}{(cu / c_c - 1) * 100:>+7.1f}%{cmb_rows[-1][2]:>11.4f}")

    print("\n== Legacy card: r+c corners (camimc, cpmimc and tol_m3 all move) ==")
    print(f"  {'section':<8s}{'corner file':<26s}{'tol um':>8s}{'s_eff um':>10s}{'C_u fF':>10s}{'vs typ':>8s}{'sigma_u %':>11s}")
    leg_rows = []
    for section in ("lh", "ll", "tt", "hh", "hl"):
        c = leg["corners"][leg["sections"][section]]
        cu = legacy_cu_ff(c["ca"], c["cp"], leg["m3_dw_um"], c["tol_um"])
        leg_rows.append((section, cu, legacy_sigma_pct(leg["ac_um"], leg["m3_dw_um"], c["tol_um"])))
        print(f"  {section:<8s}{leg['sections'][section]:<26s}{c['tol_um']:>+8.4f}{PLATE_UM + leg['m3_dw_um'] + c['tol_um']:>10.4f}{cu:>10.4f}{(cu / b_c - 1) * 100:>+7.1f}%{leg_rows[-1][2]:>11.4f}")

    m = 2 ** (N_BITS - 1)
    dnl_k = math.sqrt(m - 1)
    gain_k = math.sqrt(2 * m)
    print(f"\n== DR-003 Item 3 budget: sigma(DNL) = sqrt({m - 1}) * sigma_u = {dnl_k:.4f} * sigma_u; gain = sqrt(2*{m}) = {gain_k:.0f} * sigma_u ==")
    print(f"  {'model / corner':<40s}{'sigma_u %':>10s}{'3sig DNL':>10s}{'3sig gain':>11s}")
    budget = [("A  DR-019 hand model", a_s), ("B  legacy, typical", b_s)]
    budget += [(f"B  legacy, {r[0]} ({leg['sections'][r[0]]})", r[2]) for r in leg_rows if r[0] in ("lh", "hl")]
    budget += [(f"C  combined, {r[0]}_mm", r[2]) for r in cmb_rows]
    for label, s in budget:
        print(f"  {label:<40s}{s:>10.4f}{3 * dnl_k * s / 100:>10.4f}{3 * gain_k * s / 100:>11.4f}")
    print(f"  DR-019 prints 1.4191 LSB for its 3-sigma gain figure; 3 * 32 * 1.4737 % = {3 * gain_k * a_s / 100:.4f} LSB")

    print("\n== Matching floor: effective side that just meets a DNL criterion, per coefficient ==")
    worst_tol = min(c["tol_um"] for c in leg["corners"].values())
    worst_dw = min(c["dw_um"] for c in cmb["corners"].values())
    for target_lsb in (1.0, 2.0):
        s_max = target_lsb / 3.0 / dnl_k * 100
        print(f"  3sigma(DNL) <= {target_lsb:.1f} LSB -> sigma_u <= {s_max:.4f} %")
        for label, ac, off_nom, off_worst in (
            ("A,B  legacy, 2.8 %*um", leg["ac_um"], leg["m3_dw_um"], leg["m3_dw_um"] + worst_tol),
            ("C     combined, 0.47 %*um", cmb["ac_um"], nom["dw_um"], worst_dw),
        ):
            eff_min = ac / s_max
            print(f"    {label}: s_eff >= {eff_min:.4f} um; drawn >= {eff_min - off_nom:.4f} -> {grid_up(eff_min - off_nom):.3f} um at the nominal "
                  f"capacitor corner, {grid_up(eff_min - off_worst):.3f} um at the worst; the ratified plate's nominal s_eff is "
                  f"{(PLATE_UM + off_nom) / eff_min:.2f}x that minimum")

    floor = kt_c_floor_ff()
    lo = min(r[1] for r in cmb_rows)
    print(f"\n== kT/C floor (DR-003 Item 3 formula, ENOB > {ENOB_BASELINE}, {T_HOT_K:.2f} K): C_u,min = {floor:.5f} fF ==")
    print(f"  margin: A {a_c / floor:.0f}x, B {b_c / floor:.0f}x, C nominal {c_c / floor:.0f}x, C cap_low {lo / floor:.0f}x")

    if not args.ngspice:
        return 0
    return ngspice_crosscheck(pdk, cmb_rows, leg_rows)


def deck_op(lib: Path, section: str) -> str:
    return "\n".join([
        f"* DR-030 probe: {lib.name} section {section}, w=l={PLATE_UM}",
        f'.lib "{lib}" {section}',
        f"x1 0 t1 sky130_fd_pr__cap_mim_m3_1 w={PLATE_UM} l={PLATE_UM}",
        "v1 t1 0 dc 0 ac 1",
        ".ac lin 1 1k 1k",
        ".control",
        "run",
        "show c.x1.c1",
        ".endc",
        ".end",
        "",
    ])


def deck_mc(lib: Path, section: str, out: Path, n: int) -> str:
    lines = [f"* DR-030 probe: {lib.name} section {section}, {n} unit instances, seed {MC_SEED}",
             f'.lib "{lib}" {section}', f".option seed={MC_SEED}"]
    for i in range(1, n + 1):
        lines += [f"x{i} 0 t{i} sky130_fd_pr__cap_mim_m3_1 w={PLATE_UM} l={PLATE_UM}", f"v{i} t{i} 0 dc 0 ac 1"]
    lines += [".ac lin 1 1k 1k", ".control", "set filetype=ascii", "run",
              " ".join([f"wrdata {out}"] + [f"i(v{i})" for i in range(1, n + 1)]), ".endc", ".end", ""]
    return "\n".join(lines)


def run_ngspice(work: Path, name: str, deck: str) -> str:
    if shutil.which("ngspice") is None:
        sys.exit("ngspice not found; the --ngspice cross-check was not performed")
    path, log = work / f"{name}.spice", work / f"{name}.log"
    path.write_text(deck)
    subprocess.run(["ngspice", "-b", "-o", str(log), str(path)], check=False, capture_output=True, text=True, timeout=600)
    return log.read_text(errors="replace")


def parse_capacitance(log: str) -> float:
    m = re.search(r"^capacitance\s+([-+0-9.eE]+)", log, re.M)
    if not m:
        sys.exit(f"ngspice gave no capacitance:\n{log[-600:]}")
    return float(m.group(1))


def parse_mc(out: Path, n: int) -> tuple[float, float]:
    toks = out.read_text().split()
    if len(toks) != 3 * n:
        sys.exit(f"{out}: expected {3 * n} tokens, got {len(toks)}")
    caps = [abs(float(toks[k])) / (2.0 * math.pi * 1e3) for k in range(2, len(toks), 3)]
    mean = sum(caps) / n
    sd = math.sqrt(sum((c - mean) ** 2 for c in caps) / (n - 1))
    return mean, sd


def ngspice_crosscheck(pdk: Pdk, cmb_rows: list, leg_rows: list) -> int:
    print(f"\n== ngspice cross-check (plain sections are deterministic; _mm rows: {MC_INSTANCES} instances, seed {MC_SEED}) ==")
    failures = 0
    with tempfile.TemporaryDirectory(prefix="dr030-") as tmp:
        work = Path(tmp)
        for title, lib, rows in (("combined", pdk.root / COMBINED_LIB, cmb_rows), ("legacy", pdk.root / LEGACY_LIB, leg_rows)):
            for section, cu, sigma in rows:
                meas = parse_capacitance(run_ngspice(work, f"{title}_{section}", deck_op(lib, section))) * 1e15
                out = work / f"{title}_{section}_mm.txt"
                log = run_ngspice(work, f"{title}_{section}_mm", deck_mc(lib, f"{section}_mm", out, MC_INSTANCES))
                mean, sd = parse_mc(out, MC_INSTANCES)
                meas_s = sd / mean * 100.0
                se = meas_s / math.sqrt(2.0 * (MC_INSTANCES - 1))
                ok = abs(meas / cu - 1.0) <= 1e-5 and abs(meas_s - sigma) <= 4.0 * se and "Error" not in log
                failures += not ok
                print(f"  {'ok ' if ok else 'FAIL'} {title:<9s}{section:<4s}C_u card {cu:9.4f} ngspice {meas:9.4f} fF | "
                      f"{section}_mm sigma_u card {sigma:.4f} ngspice {meas_s:.4f} +- {se:.4f} %")
                if not ok:
                    print(log[-600:])
    print("FAIL: at least one ngspice row disagrees with the arithmetic" if failures else "all ngspice rows agree with the arithmetic")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
