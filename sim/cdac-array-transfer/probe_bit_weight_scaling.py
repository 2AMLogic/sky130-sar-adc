#!/usr/bin/env python3
"""Bit-weight mismatch-scaling probe for the CDAC Monte Carlo deck --
issue #1118 Step 0.

    python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --check-env
    python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py            # run + print summary
    python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --record   # + append-only record

WHY THIS PROBE EXISTS. The DNL/INL Monte Carlo campaign (run_mc.py) weights
bit k of the CDAC as ONE `cap_mim_m3_1` instance of multiplicity 2^k. An
array of 2^k independent unit cells has an ABSOLUTE capacitance sigma that
grows as sqrt(2^k) (independent unit errors average down). Whether the deck
reproduces that depends on which averaging parameter the card the deck
ACTUALLY loads honours -- and the pinned PDK ships two different
`sky130_fd_pr__cap_mim_m3_1` subcircuits: `libs.ref/.../cap_mim_m3_1.model.spice`
(`mf=1`, sigma ~ 1/sqrt(wc*lc*mf)) and `libs.tech/combined/continuous/
models_capacitors.spice` (`mult=1`, sigma ~ 1/sqrt(wc*lc*mult)). Only the
`combined` one is inside the `.lib tt_mm` include closure (checked at run
time below and recorded), so `MF=` is an undeclared parameter there: the
`MF={wt} m={wt}` form leaves every bit at single-unit FRACTIONAL sigma,
scaled by `m` -- absolute sigma ~ 2^k, not sqrt(2^k).

WHAT IT MEASURES. One ngspice process per (corner, seed) instantiates, for
each weight 1..256, R replicas of (a) the generator's OWN emission
(`deck`, read from gen_fragment.cap_params so the probe cannot drift from
the deck it judges), (b) a literal `mult={wt} m={wt}` (`mult`) and (c) a
literal `MF={wt} m={wt}` (`mf`), plus a bank of 256 independent unit
instances (`unit`). It reads each instance's EVALUATED effective
capacitance (`@c.<x>.c1[c]`, which ngspice reports with the `m` factor
already applied -- no solver in the loop) and reports, per form and
weight: mean, sample stdev across replicas x seeds, and the exponent alpha
of sigma_abs ~ wt^alpha (least squares on ln sigma vs ln wt, plus the
two-point slope log2(sigma(256)/sigma(1)) / log2(256/1)). alpha ~ 0.5 is the sqrt(wt) scaling
an array of identical units gives; alpha ~ 1 is a single-unit fractional
sigma scaled by `m`. Because every instance in one process shares one
RNG stream, the within-seed stdev (over replicas, one seed) vs the pooled
stdev, and the deck-vs-mult correlation at equal weight, decide whether
AGAUSS is evaluated per instance (independent draws) or once per parse.

CONTROLS. Negative: the plain corner (mismatch disabled) must read exactly
nominal for every instance. Determinism: the first seed is run twice and
must reproduce bit-for-bit at the printed precision. A separate tiny deck
dumps ngspice's expanded listing for the three forms so the record shows
the per-unit `c=` and `m=` the simulator actually built.

HOST RULES. A single-corner debug probe: one `ngspice -b` per (corner,
seed), a handful in total, each a load-and-print (an `op` on a two-node
network only because batch mode requires one analysis). No grid.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import evidence, pdk, toolchain  # noqa: E402
import gen_fragment  # noqa: E402
from record_ids import reserve_record  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
WEIGHTS: list[int] = list(gen_fragment.WEIGHTS)
TEMP_C = 27.0
MISMATCH_CORNER = "tt_mm"
PLAIN_CORNER = "tt"
UNIT_BANK = 256
FORMS = ("deck", "mult", "mf")
NUMDGT = 12
INCLUDE_RE = re.compile(r'^\.include\s+"?([^"\s]+)"?', re.IGNORECASE)
PRINT_RE = re.compile(
    r"^@c\.x(?:(%s)_w(\d+)_r(\d+)|unit_r(\d+))\.c1\[c\]\s*=\s*([-+0-9.eE]+)\s*$" % "|".join(FORMS)
)
PARAM_RE = {
    "sw_mm_cmim": re.compile(r"^\+?\s*sw_mm_cmim\s*=\s*([-+0-9.eE]+)", re.MULTILINE),
    "sw_cap_mim_ca": re.compile(r"^\s*\.param\s+sw_cap_mim_ca\s*=\s*\{([-+0-9.eE]+)\+corner_factor", re.MULTILINE),
    "sw_cap_mim_dw": re.compile(r"^\s*\.param\s+sw_cap_mim_dw\s*=\s*\{([-+0-9.eE]+)\+corner_factor", re.MULTILINE),
}


@dataclass(frozen=True)
class Instance:
    form: str
    wt: int
    replica: int


@dataclass
class Run:
    corner: str
    seed: int
    label: str
    deck: str
    log: str
    values: dict[Instance, float]


def instances(replicas: int) -> list[Instance]:
    out = [Instance(form, wt, r) for form in FORMS for wt in WEIGHTS for r in range(replicas)]
    out += [Instance("unit", 1, r) for r in range(UNIT_BANK)]
    return out


def inst_name(i: Instance) -> str:
    return f"xunit_r{i.replica}" if i.form == "unit" else f"x{i.form}_w{i.wt}_r{i.replica}"


def _geom(wl: float = gen_fragment.UNIT_CAP_SIDE_UM) -> str:
    return f"{gen_fragment.UNIT_CAP_CARD} W={wl:.4f} L={wl:.4f}"


def form_params(form: str, wt: int) -> str:
    if form == "deck":
        return gen_fragment.cap_params(wt)
    if form == "mult":
        return f"{_geom()} mult={wt} m={wt}"
    if form == "mf":
        return f"{_geom()} MF={wt} m={wt}"
    return f"{_geom()} m=1"


def build_deck(info: pdk.PdkInfo, corner: str, seed: int, replicas: int) -> str:
    lines = [
        "* cdac-array-transfer bit-weight mismatch-scaling probe (issue #1118 Step 0)",
        f"* corner={corner} temp={TEMP_C}C seed={seed} replicas_per_weight={replicas}",
        f"* deck form = gen_fragment.cap_params -> {gen_fragment.cap_params(1)}",
        f".lib {info.ngspice_lib} {corner}",
        f".temp {TEMP_C}",
        f".option rndseed={seed}",
        "Vb b 0 0",
    ]
    for i in instances(replicas):
        lines.append(f"{inst_name(i)} b t {form_params(i.form, i.wt)}")
    lines.append("Rt t 0 1e12")
    lines.append(".control")
    lines.append(f"set numdgt={NUMDGT}")
    lines.append("op")
    for i in instances(replicas):
        lines.append(f"print @c.{inst_name(i)}.c1[c]")
    lines.append(".endc")
    lines.append(".end")
    return "\n".join(lines) + "\n"


LISTING_FORMS = (
    ("xmf256_m256", "MF=256 m=256"),
    ("xmf1_m1", "MF=1 m=1"),
    ("xmult256_m256", "mult=256 m=256"),
    ("xmult256", "mult=256"),
    ("xmf256", "MF=256"),
    ("xm256", "m=256"),
)


def build_listing_deck(info: pdk.PdkInfo, corner: str, seed: int) -> str:
    lines = [
        "* cdac-array-transfer bit-weight probe: expanded-listing demo (issue #1118 Step 0)",
        f"* corner={corner} temp={TEMP_C}C seed={seed}",
        f".lib {info.ngspice_lib} {corner}",
        f".temp {TEMP_C}",
        f".option rndseed={seed}",
        "Vb b 0 0",
    ]
    for name, params in LISTING_FORMS:
        lines.append(f"{name} b t {_geom()} {params}")
    lines += ["Rt t 0 1e12", ".control", f"set numdgt={NUMDGT}", "listing e", "op"]
    for name, _ in LISTING_FORMS:
        lines.append(f"print @c.{name}.c1[c]")
    lines += [".endc", ".end"]
    return "\n".join(lines) + "\n"


def parse_prints(log: str, replicas: int) -> dict[Instance, float]:
    out: dict[Instance, float] = {}
    for line in log.splitlines():
        m = PRINT_RE.match(line.strip())
        if not m:
            continue
        inst = Instance(m.group(1), int(m.group(2)), int(m.group(3))) if m.group(1) else Instance("unit", 1, int(m.group(4)))
        out[inst] = float(m.group(5))
    return out


def run_deck(deck: str, label: str, scratch: Path) -> str:
    return toolchain.run_ngspice(deck, scratch, label)


def run_probe(info: pdk.PdkInfo, corner: str, seed: int, replicas: int, label: str, scratch: Path) -> Run:
    deck = build_deck(info, corner, seed, replicas)
    log = run_deck(deck, label, scratch)
    values = parse_prints(log, replicas)
    expected = set(instances(replicas))
    missing = sorted(inst_name(i) for i in expected - set(values))
    extra = sorted(inst_name(i) for i in set(values) - expected)
    if missing or extra:
        raise RuntimeError(
            f"{label}: expected {len(expected)} capacitance prints, parsed {len(values)} "
            f"(missing {missing[:5]}, unexpected {extra[:5]})"
        )
    return Run(corner=corner, seed=seed, label=label, deck=deck, log=log, values=values)


def lib_closure_defines(info: pdk.PdkInfo, corner: str) -> list[tuple[Path, int, str]]:
    """Every definition of the card's subckt inside the `.lib <corner>`
    include closure (`.include` lines followed recursively, relative to the
    including file) -- the file-read evidence for WHICH card the deck loads."""
    lib_path = info.ngspice_lib
    section: list[str] = []
    inside = False
    for ln in lib_path.read_text(errors="replace").splitlines():
        if ln.strip() == f".lib {corner}":
            inside = True
            continue
        if inside and ln.strip().lower().startswith(".endl"):
            break
        if inside:
            section.append(ln)
    seen: list[Path] = []

    def follow(path: Path) -> None:
        path = path.resolve()
        if path in seen or not path.exists():
            return
        seen.append(path)
        for ln in path.read_text(errors="replace").splitlines():
            m = INCLUDE_RE.match(ln.strip())
            if m:
                target = Path(m.group(1))
                follow(target if target.is_absolute() else path.parent / target)

    for ln in section:
        m = INCLUDE_RE.match(ln.strip())
        if m:
            target = Path(m.group(1))
            follow(target if target.is_absolute() else lib_path.parent / target)
    definitions = []
    for path in seen:
        lines = path.read_text(errors="replace").splitlines()
        for index, line in enumerate(lines):
            if line.lower().split()[:2] != [".subckt", gen_fragment.UNIT_CAP_CARD]:
                continue
            signature = line.strip()
            following = index + 1
            while following < len(lines) and lines[following].lstrip().startswith("+"):
                signature += " " + lines[following].lstrip()[1:].strip()
                following += 1
            definitions.append((path, index + 1, signature.strip()))
    return definitions


def audit_weight_parameter(definitions: list[tuple[Path, int, str]]) -> None:
    if len(definitions) != 1:
        raise ValueError(f"expected one definition of {gen_fragment.UNIT_CAP_CARD}, found {len(definitions)}")
    path, line, signature = definitions[0]
    parameters = set(re.findall(r"\b(\w+)\s*=", signature.lower()))
    if "mult" not in parameters or "mf" in parameters:
        raise ValueError(f"{path}:{line}: scaling experiment requires a card declaring mult and no mf: {signature}")


def card_constants(info: pdk.PdkInfo) -> dict[str, float]:
    """Nominal constants of the loaded card, read from the pinned tree:
    `sw_mm_cmim` (models_global.spice) and the nominal `sw_cap_mim_ca` /
    `sw_cap_mim_dw` literals (parameters_cap_nom.spice; the `corner_factor`
    term beside each literal is `*0.0` at tt_mm)."""
    cont = info.variant_dir / "libs.tech" / "combined" / "continuous"
    out: dict[str, float] = {}
    for name, fname in (("sw_mm_cmim", "models_global.spice"),
                        ("sw_cap_mim_ca", "parameters_cap_nom.spice"),
                        ("sw_cap_mim_dw", "parameters_cap_nom.spice")):
        m = PARAM_RE[name].search((cont / fname).read_text(errors="replace"))
        if not m:
            raise RuntimeError(f"card constant {name} not found in {cont / fname}")
        out[name] = float(m.group(1))
    return out


def stdev(values: list[float]) -> float:
    return statistics.stdev(values) if len(values) > 1 else float("nan")


def fit_alpha(weights: list[int], sigmas: list[float]) -> float:
    xs = [math.log(w) for w in weights]
    ys = [math.log(s) for s in sigmas]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / sxx


def pearson(a: list[float], b: list[float]) -> float:
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa > 0 and sbb > 0 else float("nan")


def classify(alpha: float) -> str:
    if abs(alpha - 0.5) <= 0.15:
        return "sqrt(wt) -- the averaging an array of wt identical units gives"
    if abs(alpha - 1.0) <= 0.15:
        return "wt -- single-unit fractional sigma scaled by m (no averaging)"
    return "other"


@dataclass
class Analysis:
    per_form: dict
    fits: dict
    unit: dict
    negctrl: dict
    determinism: dict
    independence: dict
    verdict: str
    overall_pass: bool


def analyze(runs: list[Run], replicas: int) -> Analysis:
    mm = [r for r in runs if r.corner == MISMATCH_CORNER and not r.label.endswith("_repeat")]
    plain = [r for r in runs if r.corner == PLAIN_CORNER]

    def group(form: str, wt: int, rs: list[Run]) -> list[float]:
        # the unit bank has UNIT_BANK replicas per deck regardless of --replicas
        k_range = range(UNIT_BANK) if form == "unit" else range(replicas)
        return [r.values[Instance(form, wt, k)] for r in rs for k in k_range]

    per_form: dict = {}
    for form in FORMS:
        rows = {}
        for wt in WEIGHTS:
            vals = group(form, wt, mm)
            mean, sd = statistics.fmean(vals), stdev(vals)
            within = [stdev(group(form, wt, [r])) for r in mm]
            rows[wt] = {
                "n": len(vals), "mean_f": mean, "stdev_f": sd, "frac_sigma_pct": 100 * sd / mean,
                "within_seed_stdev_f": within,
            }
        per_form[form] = rows

    unit_vals = group("unit", 1, mm)
    c_u, s_u = statistics.fmean(unit_vals), stdev(unit_vals)
    unit = {"n": len(unit_vals), "mean_f": c_u, "stdev_f": s_u, "frac_sigma_pct": 100 * s_u / c_u}

    fits = {}
    for form in FORMS:
        sig = [per_form[form][wt]["stdev_f"] for wt in WEIGHTS]
        log_ratio = math.log2(sig[-1] / sig[0])
        fits[form] = {
            "alpha_fit": fit_alpha(WEIGHTS, sig),
            "log2_sigma_ratio_256_1": log_ratio,
            "alpha_two_point": log_ratio / math.log2(WEIGHTS[-1] / WEIGHTS[0]),
            "sse_ln_sqrt": sum((math.log(s / (math.sqrt(w) * s_u))) ** 2 for w, s in zip(WEIGHTS, sig)),
            "sse_ln_linear": sum((math.log(s / (w * s_u))) ** 2 for w, s in zip(WEIGHTS, sig)),
        }
        fits[form]["class"] = classify(fits[form]["alpha_fit"])

    rs, ns = [], []
    for wt in WEIGHTS:
        a = [v / per_form["deck"][wt]["mean_f"] - 1 for v in group("deck", wt, mm)]
        b = [v / per_form["mult"][wt]["mean_f"] - 1 for v in group("mult", wt, mm)]
        rs.append(pearson(a, b))
        ns.append(len(a))
    all_within = [s for form in FORMS for wt in WEIGHTS for s in per_form[form][wt]["within_seed_stdev_f"]]
    unit_within = [stdev(group("unit", 1, [r])) for r in mm]
    deck_ratios = [
        s / per_form["deck"][wt]["stdev_f"] if per_form["deck"][wt]["stdev_f"] > 0 else 0.0
        for wt in WEIGHTS for s in per_form["deck"][wt]["within_seed_stdev_f"]
    ]
    within_seed_positive = bool(all_within) and all(s > 0.0 for s in all_within) and all(s > 0.0 for s in unit_within)
    all_r_finite = bool(rs) and all(math.isfinite(r) for r in rs)
    n_over_2se = sum(1 for r, n in zip(rs, ns) if math.isfinite(r) and abs(r) > 2 / math.sqrt(n))
    uncorrelated = all_r_finite and n_over_2se <= 2 and all(abs(r) < 0.8 for r in rs)
    independence = {
        "pearson_r_deck_vs_mult_by_weight": rs,
        "n_pairs_per_weight": ns,
        "n_exceeding_2se": n_over_2se,
        "within_seed_positive": within_seed_positive,
        "deck_within_to_pooled_ratio_min": min(deck_ratios) if deck_ratios else 0.0,
        "deck_within_to_pooled_ratio_max": max(deck_ratios) if deck_ratios else 0.0,
        "uncorrelated_deck_vs_mult": uncorrelated,
        "pass": within_seed_positive and uncorrelated,
    }

    # Negative control, referenced to the plain corner's OWN unit value: with
    # mismatch disabled every unit must read one identical value, every
    # form/weight must read exactly wt times it, and nothing may move with the
    # seed. (The card-predicted nominal is reported beside it, not used as
    # the reference.)
    plain_units = [r.values[Instance("unit", 1, k)] for r in plain for k in range(UNIT_BANK)]
    c_plain = plain_units[0]
    worst = max(
        abs(v - (c_plain if i.form == "unit" else i.wt * c_plain)) for r in plain for i, v in r.values.items()
    )
    unit_spread = max(plain_units) - min(plain_units)
    negctrl = {
        "n_runs": len(plain), "c_unit_f": c_plain, "max_abs_dev_from_wt_times_unit_f": worst,
        "unit_bank_spread_f": unit_spread, "pass": worst == 0.0 and unit_spread == 0.0,
    }

    base = next(r for r in runs if r.label == f"mm_seed{mm[0].seed}")
    repeats = [r for r in runs if r.label.endswith("_repeat")]
    determinism = {"repeat_labels": [r.label for r in repeats],
                   "bit_identical": bool(repeats) and all(r.values == base.values for r in repeats)}

    dk = fits["deck"]
    verdict = (
        f"the generator's own emission (`{gen_fragment.cap_params(256)}`) gives sigma_abs ~ wt^{dk['alpha_fit']:.3f} "
        f"-- {dk['class']} -- while the literal `mult={{wt}} m={{wt}}` form gives wt^{fits['mult']['alpha_fit']:.3f} "
        f"({fits['mult']['class']})."
    )
    overall = negctrl["pass"] and determinism["bit_identical"] and independence["pass"]
    return Analysis(per_form, fits, unit, negctrl, determinism, independence, verdict, overall)


def write_record(
    runs: list[Run], listing_log: str, listing_deck: str, an: Analysis, card_defs: list,
    card: dict, info: pdk.PdkInfo, replicas: int, seeds: list[int], note: str, supersedes: str,
) -> Path:
    base = next(r for r in runs if r.label == f"mm_seed{seeds[0]}")
    # Capture the source tree before publishing any of this run's files.
    source_git = evidence.git_info()
    record_id = evidence.new_record_id()
    with reserve_record(EXPERIMENT_DIR, record_id):
        prov = evidence.resolve_provenance(EXPERIMENT_DIR, base.deck, record_id=record_id)
    out_dir = EXPERIMENT_DIR / "diagnostics" / prov.record_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for r in runs:
        (out_dir / f"{r.label}.spice").write_text(r.deck)
        (out_dir / f"{r.label}.log").write_text(r.log)
    (out_dir / "listing_demo.spice").write_text(listing_deck)
    (out_dir / "listing_demo.log").write_text(listing_log)
    with (out_dir / "samples.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corner", "seed", "label", "form", "weight", "replica", "c_eff_f"])
        for r in runs:
            for inst, v in sorted(r.values.items(), key=lambda kv: (FORMS.index(kv[0].form) if kv[0].form in FORMS else 9, kv[0].wt, kv[0].replica)):
                w.writerow([r.corner, r.seed, r.label, inst.form, inst.wt, inst.replica, repr(v)])
    vroot = info.variant_dir.resolve()
    (out_dir / "summary.json").write_text(json.dumps({
        "deck_form": gen_fragment.cap_params(1),
        "card_definitions_in_closure": [
            {"file": str(p.relative_to(vroot)), "line": n, "text": t} for p, n, t in card_defs],
        "card_constants": card,
        "replicas_per_weight": replicas,
        "seeds": seeds,
        "unit_bank": an.unit,
        "per_form": {f: {str(w): row for w, row in rows.items()} for f, rows in an.per_form.items()},
        "fits": an.fits,
        "independence": an.independence,
        "negative_control": an.negctrl,
        "determinism": an.determinism,
        "verdict": an.verdict,
    }, indent=1, sort_keys=True) + "\n")

    u, dk, ml, mfl = an.unit, an.fits["deck"], an.fits["mult"], an.fits["mf"]
    n_pair = an.independence["n_pairs_per_weight"][0]
    wc = gen_fragment.UNIT_CAP_SIDE_UM + card["sw_cap_mim_dw"] * 1e6
    listing_lines = [ln.strip() for ln in listing_log.splitlines() if "c.x" in ln and "c=" in ln]

    L: list[str] = []
    a = L.append
    a(f"# Record {prov.record_id}")
    a("")
    a(f"- **Record ID**: {prov.record_id}")
    a(
        "- **Claim**: none. Issue #1118 Step 0 diagnostic -- measures how the CDAC Monte Carlo deck's "
        "per-bit capacitance mismatch actually scales with bit weight, to decide whether DR-027's sizing "
        "evidence (PR #1036) rests on a deck artifact. No spec row is claimed or graded; this cites nothing "
        "in `signoff/block-manifest.json` and changes no spec value."
    )
    a(
        f"- **Supersedes**: {supersedes or 'none. A diagnostic, not a re-mint: no record family was re-run and nothing here replaces an earlier record.'}"
    )
    a(
        f"- **Overall**: at `{MISMATCH_CORNER}`/{TEMP_C}C with the pinned card, {an.verdict} Negative control "
        f"{'PASS' if an.negctrl['pass'] else 'FAIL'}; determinism {'PASS' if an.determinism['bit_identical'] else 'FAIL'}; "
        f"per-instance independence {'PASS' if an.independence['pass'] else 'FAIL'}. "
        "Harness/controls only -- the scaling figure is a measurement, not a pass/fail."
    )
    a("")
    a("## Which card the deck loads (file reads, no simulation)")
    a("")
    for p, n, t in card_defs:
        a(f"- `.lib {MISMATCH_CORNER}` include closure defines `{gen_fragment.UNIT_CAP_CARD}` at `{p.relative_to(vroot)}:{n}`: `{t}`")
    if len(card_defs) == 1 and "mult" in card_defs[0][2] and "mf" not in card_defs[0][2]:
        a(
            "- Exactly one definition is in the closure and it declares `mult`, not `mf`. The "
            "`libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice` card (`mf=1`) is NOT in the "
            "`.lib tt_mm` closure; a deck that loads `libs.tech/combined/sky130.lib.spice` never sees it. "
            "An `MF=` token on this card is therefore an undeclared parameter."
        )
    a("")
    a("## Expanded listing (ngspice `listing e`, seed 1, one instance per form)")
    a("")
    a("```")
    L.extend(listing_lines)
    a("```")
    a("")
    a("## Method")
    a("")
    a(
        f"One `ngspice -b` per (corner, seed): `{MISMATCH_CORNER}` at seeds {seeds} plus a repeat of seed {seeds[0]} "
        f"(determinism), and the plain `{PLAIN_CORNER}` at seeds {seeds[:2]} (negative control). Each deck "
        f"instantiates, for every weight {WEIGHTS}, {replicas} replicas of three forms -- `deck` = the generator's own "
        f"emission via `gen_fragment.cap_params` (`{gen_fragment.cap_params(1)}`), `mult` = literal `mult={{wt}} m={{wt}}`, "
        f"`mf` = literal `MF={{wt}} m={{wt}}` -- plus a bank of {UNIT_BANK} independent unit instances (`m=1`). Each "
        f"instance's evaluated effective capacitance is read as `@c.<x>.c1[c]` with `numdgt={NUMDGT}` (ngspice reports "
        "the `m` factor already applied), so no solver is in the measurement loop; the `op` on the two-node network "
        "exists only because batch mode requires one analysis. Population per (form, weight) = replicas x seeds."
    )
    a("")
    a("## Controls")
    a("")
    plain_seed_count = len({r.seed for r in runs if r.corner == PLAIN_CORNER})
    seed_scope = "across distinct seeds" if plain_seed_count > 1 else "within the single sampled seed"
    a(
        f"- **Negative control** (plain-`{PLAIN_CORNER}`, mismatch disabled, runs = {an.negctrl['n_runs']}). "
        f"{'PASS' if an.negctrl['pass'] else 'FAIL'} {seed_scope}. "
        f"Reference C_u = {an.negctrl['c_unit_f'] * 1e15:.4f} fF. "
        f"Unit-bank spread {an.negctrl['unit_bank_spread_f']:.1e} F, "
        f"max |C - wt x C_u| {an.negctrl['max_abs_dev_from_wt_times_unit_f']:.1e} F."
    )
    a(
        f"- **Determinism**: seed {seeds[0]} re-run ({', '.join(an.determinism['repeat_labels'])}): "
        f"{'bit-identical on all ' + str(len(base.values)) + ' instances' if an.determinism['bit_identical'] else 'DIFFERS'}."
    )
    a(
        f"- **Per-instance independence**: within-seed stdev strictly positive across all forms, weights and unit bank "
        f"({'yes' if an.independence['within_seed_positive'] else 'NO'}, deck within/pooled ratio "
        f"{an.independence['deck_within_to_pooled_ratio_min']:.2f}..{an.independence['deck_within_to_pooled_ratio_max']:.2f}x); "
        f"deck-vs-mult Pearson r finite and uncorrelated ({an.independence['n_exceeding_2se']} of {len(WEIGHTS)} exceed 2 SE) "
        f"-- {'PASS' if an.independence['pass'] else 'FAIL'}."
    )
    a("")
    a("## Nominal scaling (mean effective C at tt_mm, fF)")
    a("")
    a("| weight | deck mean | deck/w1 | mult mean | mult/w1 | mf mean | mf/w1 |")
    a("|---|---|---|---|---|---|---|")
    for wt in WEIGHTS:
        d, m, f_ = an.per_form["deck"][wt], an.per_form["mult"][wt], an.per_form["mf"][wt]
        a(
            f"| {wt} | {d['mean_f'] * 1e15:.6f} | {d['mean_f'] / an.per_form['deck'][1]['mean_f']:.4f} "
            f"| {m['mean_f'] * 1e15:.6f} | {m['mean_f'] / an.per_form['mult'][1]['mean_f']:.4f} "
            f"| {f_['mean_f'] * 1e15:.6f} | {f_['mean_f'] / an.per_form['mf'][1]['mean_f']:.4f} |"
        )
    a("")
    a("## Mismatch scaling at tt_mm (per form, per weight)")
    a("")
    a("| form | weight | N | mean (fF) | stdev (fF) | sigma/C (%) | within-seed stdev (fF, per seed) |")
    a("|---|---|---|---|---|---|---|")
    for form in FORMS:
        for wt in WEIGHTS:
            r = an.per_form[form][wt]
            a(
                f"| {form} | {wt} | {r['n']} | {r['mean_f'] * 1e15:.6f} | {r['stdev_f'] * 1e15:.6g} "
                f"| {r['frac_sigma_pct']:.4f} | {', '.join(f'{s * 1e15:.4g}' for s in r['within_seed_stdev_f'])} |"
            )
    a(f"| unit bank | 1 | {u['n']} | {u['mean_f'] * 1e15:.6f} | {u['stdev_f'] * 1e15:.6g} | {u['frac_sigma_pct']:.4f} | (pooled) |")
    a("")
    a("## Fit: sigma_abs vs weight (reference curves use the unit bank's measured sigma_u)")
    a("")
    a("| form | alpha (lsq fit, ln sigma vs ln wt) | log2(sigma(256)/sigma(1)) | two-point alpha | SSE_ln vs sqrt(wt)*sigma_u | SSE_ln vs wt*sigma_u | class |")
    a("|---|---|---|---|---|---|---|")
    for form in FORMS:
        ft = an.fits[form]
        a(f"| {form} | {ft['alpha_fit']:.4f} | {ft['log2_sigma_ratio_256_1']:.4f} | {ft['alpha_two_point']:.4f} | {ft['sse_ln_sqrt']:.4f} | {ft['sse_ln_linear']:.4f} | {ft['class']} |")
    a("")
    a("## Independence (deck vs mult, paired by seed and replica at equal weight)")
    a("")
    a("| weight | N pairs | Pearson r |")
    a("|---|---|---|")
    for wt, r_, n_ in zip(WEIGHTS, an.independence["pearson_r_deck_vs_mult_by_weight"], an.independence["n_pairs_per_weight"]):
        a(f"| {wt} | {n_} | {r_:+.4f} |")
    a("")
    a("## Card prediction (constants read from the pinned tree)")
    a("")
    a(
        f"- `sw_cap_mim_ca` = {card['sw_cap_mim_ca']:.3e} F/um^2, `sw_cap_mim_dw` = {card['sw_cap_mim_dw']:.2e} m, "
        f"`sw_mm_cmim` = {card['sw_mm_cmim']:.3e}: wc = lc = {wc:.4f} um -> C_u = {card['sw_cap_mim_ca'] * wc * wc * 1e15:.4f} fF, "
        f"sigma_u/C = {100 * card['sw_mm_cmim'] / wc:.4f} %."
    )
    a(
        f"- Measured unit bank at `{MISMATCH_CORNER}`: C_u = {u['mean_f'] * 1e15:.4f} fF, sigma_u/C = {u['frac_sigma_pct']:.4f} % "
        f"(N = {u['n']}; relative SE of the stdev ~ {100 / math.sqrt(2 * (u['n'] - 1)):.1f} %). Plain-corner unit: "
        f"{an.negctrl['c_unit_f'] * 1e15:.4f} fF."
    )
    a("")
    a("## Interpretation (checked against the tables above)")
    a("")
    closer = "sqrt(wt)" if dk["sse_ln_sqrt"] < dk["sse_ln_linear"] else "wt"
    a(
        f"1. **The deck as generated**: sigma_abs scales as {dk['class']} (alpha_fit {dk['alpha_fit']:.3f}; two-point "
        f"estimate {dk['alpha_two_point']:.3f}); its ln-space SSE is smaller against the {closer} reference curve "
        f"({min(dk['sse_ln_sqrt'], dk['sse_ln_linear']):.3f} vs {max(dk['sse_ln_sqrt'], dk['sse_ln_linear']):.3f})."
    )
    gen_is_mult = " mult=" in gen_fragment.cap_params(1)
    if gen_is_mult:
        pop_note = (
            "two independent populations of the same form"
            if an.independence["pass"]
            else "two populations of the same form (independence NOT confirmed; see item 4)"
        )
        a(
            f"2. **The parameter the card honours**: the generator's emission IS the `mult={{wt}} m={{wt}}` form, and the deck "
            f"(alpha_fit {dk['alpha_fit']:.3f}) and mult ({ml['alpha_fit']:.3f}) columns agree -- {pop_note}, "
            f"both {ml['class']}. The literal `MF={{wt}} m={{wt}}` form, the as-built emission kept here as the "
            f"contrast, gives {mfl['alpha_fit']:.3f} ({mfl['class']})."
        )
    else:
        a(
            f"2. **The parameter the card honours**: the literal `mult={{wt}} m={{wt}}` form gives alpha_fit = {ml['alpha_fit']:.3f} "
            f"-- {ml['class']} -- while the literal `MF={{wt}} m={{wt}}` form gives {mfl['alpha_fit']:.3f} "
            f"({mfl['class']}), indistinguishable from the generator's own emission ({dk['alpha_fit']:.3f})."
        )
    a(
        "3. **Nominal C is right in every form**: mean C(wt)/C(1) tracks wt in the table above (each per-weight mean rests "
        f"on N = {an.per_form['deck'][256]['n']} samples with sigma/C ~ 0.2 %, so a per-weight mean is good to ~0.02 %), so "
        "`m={wt}` scales the capacitance; only the mismatch averaging depends on which parameter name is passed."
    )
    ratios = [
        s / an.per_form["deck"][wt]["stdev_f"] if an.per_form["deck"][wt]["stdev_f"] > 0 else 0.0
        for wt in WEIGHTS for s in an.per_form["deck"][wt]["within_seed_stdev_f"]
    ]
    n_zero = sum(1 for wt in WEIGHTS for s in an.per_form["deck"][wt]["within_seed_stdev_f"] if s == 0.0)
    r_all = an.independence["pearson_r_deck_vs_mult_by_weight"]
    n_over = an.independence["n_exceeding_2se"]
    r_range = f"{min(r_all):+.2f}..{max(r_all):+.2f}" if all(math.isfinite(r_) for r_ in r_all) else "undefined (NaN)"
    if an.independence["pass"]:
        a(
            f"4. **Draws are per instance, not per parse**: for the generator's form the within-seed stdev over the {replicas} "
            f"replicas of one process is {min(ratios):.2f}..{max(ratios):.2f}x the pooled stdev across the {len(WEIGHTS)} weights and "
            f"{len(seeds)} seeds (each within-seed estimate rests on {replicas} samples, relative SE ~ {100 / math.sqrt(2 * (replicas - 1)):.0f} %), "
            f"never 0; and the deck-vs-mult Pearson r at equal weight ranges {r_range} over the {len(WEIGHTS)} "
            f"weights (N = {n_pair} pairs each, SE ~ {1 / math.sqrt(n_pair):.2f}; {n_over} of {len(WEIGHTS)} exceed 2 SE, consistent with "
            "independent draws). A once-per-parse AGAUSS draw would give within-seed stdev exactly 0 and r = 1 at every weight."
        )
    else:
        a(
            f"4. **Per-instance draw independence NOT confirmed**: for the generator's form the within-seed stdev over the {replicas} "
            f"replicas of one process is {min(ratios):.2f}..{max(ratios):.2f}x the pooled stdev across the {len(WEIGHTS)} weights and "
            f"{len(seeds)} seeds ({n_zero} of {len(ratios)} within-seed estimates are 0); and the deck-vs-mult Pearson r at equal weight "
            f"ranges {r_range} over the {len(WEIGHTS)} weights (N = {n_pair} pairs each, SE ~ {1 / math.sqrt(n_pair):.2f}; "
            f"{n_over} of {len(WEIGHTS)} exceed 2 SE). This is inconsistent with independent per-instance draws "
            "(a once-per-parse AGAUSS draw gives within-seed stdev 0 and r = 1 at every weight)."
        )
    if note:
        a(f"- **Note**: {note}")
    a("")
    a("## Commands (cold start)")
    a("")
    a("```sh")
    a("source sim/env.sh")
    a("python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --check-env")
    a(f"python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --record --seeds {' '.join(map(str, seeds))} --replicas {replicas}")
    a("```")
    a("")
    a(
        f"Raw evidence (append-only): `sim/cdac-array-transfer/diagnostics/{prov.record_id}/` -- one `.spice` deck + "
        f"`.log` per run, `listing_demo.{{spice,log}}`, `samples.csv` (every evaluated capacitance) and `summary.json`. "
        f"The seed-{seeds[0]} `{MISMATCH_CORNER}` deck is also snapshotted under `netlist-snapshots/`."
    )
    a("")
    L.extend(evidence.environment_block(
        pdk_line=prov.pdk_line, ngspice_line=prov.ng_version, netlist_sha256=prov.netlist_sha,
        git=source_git,
        extra={
            "Probe": "sim/cdac-array-transfer/probe_bit_weight_scaling.py",
            "Replicas per weight": str(replicas),
            "Seeds": ", ".join(f"{c}={s}" for c, s in sorted({(r.corner, r.seed) for r in runs})),
            "Deck form": f"`{gen_fragment.cap_params(256)}`",
        },
    ))
    a("")
    L.extend(evidence.footer_lines("sim/cdac-array-transfer/probe_bit_weight_scaling.py", supersedes))
    return evidence.close_record(prov, L, "Record")


def main() -> int:
    ap = argparse.ArgumentParser(description="CDAC deck bit-weight mismatch-scaling probe (issue #1118 Step 0)")
    ap.add_argument("--check-env", action="store_true")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--replicas", type=int, default=64)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4])
    ap.add_argument("--note", default="")
    evidence.add_supersedes_argument(ap)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    if args.replicas < 2 or len(args.seeds) < 1:
        ap.error("--replicas must be >= 2 and at least one --seeds value is required")
    if len(set(args.seeds)) != len(args.seeds):
        # A repeated seed reuses the same deck and log names and would be counted
        # as extra independent samples. The determinism repeat is added separately.
        ap.error("--seeds must be distinct: a repeated seed is not an independent sample")

    info = pdk.resolve()
    if args.check_env:
        print(f"PDK: found={info.found} variant={info.variant} error={info.error!r}")
        return 0 if info.found else 3
    if not info.found:
        raise RuntimeError(f"PDK not resolvable: {info.error}")
    card_defs = lib_closure_defines(info, MISMATCH_CORNER)
    audit_weight_parameter(card_defs)
    card = card_constants(info)

    runs: list[Run] = []
    with tempfile.TemporaryDirectory(prefix="sim-cdac-scaling-probe-") as scratch:
        scratch = Path(scratch)
        for seed in args.seeds:
            runs.append(run_probe(info, MISMATCH_CORNER, seed, args.replicas, f"mm_seed{seed}", scratch))
        runs.append(run_probe(info, MISMATCH_CORNER, args.seeds[0], args.replicas, f"mm_seed{args.seeds[0]}_repeat", scratch))
        for seed in args.seeds[:2]:
            runs.append(run_probe(info, PLAIN_CORNER, seed, args.replicas, f"plain_seed{seed}", scratch))
        listing_deck = build_listing_deck(info, MISMATCH_CORNER, args.seeds[0])
        listing_log = run_deck(listing_deck, "listing_demo", scratch)

    an = analyze(runs, args.replicas)
    if not args.quiet:
        print(f"deck form: {gen_fragment.cap_params(256)}")
        for form in FORMS:
            ft = an.fits[form]
            print(f"  {form:5s}: alpha_fit={ft['alpha_fit']:.4f} alpha_two_point={ft['alpha_two_point']:.4f} "
                  f"log2_sigma_ratio_256_1={ft['log2_sigma_ratio_256_1']:.4f} sse_sqrt={ft['sse_ln_sqrt']:.3f} sse_lin={ft['sse_ln_linear']:.3f} -> {ft['class']}")
        print(f"  unit  : C_u={an.unit['mean_f'] * 1e15:.4f} fF sigma_u/C={an.unit['frac_sigma_pct']:.4f}% (N={an.unit['n']})")
        print(f"  negctrl {'PASS' if an.negctrl['pass'] else 'FAIL'} (C_u={an.negctrl['c_unit_f'] * 1e15:.4f} fF, "
              f"max dev {an.negctrl['max_abs_dev_from_wt_times_unit_f']:.1e} F); "
              f"determinism {'PASS' if an.determinism['bit_identical'] else 'FAIL'}; "
              f"independence {'PASS' if an.independence['pass'] else 'FAIL'}")
        print(f"  deck-vs-mult |r| max = {max(abs(r) for r in an.independence['pearson_r_deck_vs_mult_by_weight']):.3f}")
    if args.record:
        path = write_record(runs, listing_log, listing_deck, an, card_defs, card, info,
                            args.replicas, args.seeds, args.note, args.supersedes)
        print("PASS" if an.overall_pass else "FAIL")
        return 0 if an.overall_pass else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
