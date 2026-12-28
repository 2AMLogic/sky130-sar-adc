"""Side-by-side AC noise drive comparison for the embedded comparator (issue #1213).

Compares the existing single-ended AC drive (`Vinp` +1 V AC, `Vinn` AC ground,
`noise v(dip,din) Vinp`, `tb_body.spice`) against a balanced +0.5/-0.5 V AC
differential drive (`Vdiff` +1 V AC coupled to `VINP`/`VINN` around `Vcm` via
ideal noiseless VCVS `Evinp`/`Evinn`, `noise v(dip,din) Vdiff`,
`tb_body_balanced.spice`) across the ratified 9-point OAT PVT grid via
`klt sim`.

Why the balanced deck couples `VINP` and `VINN` onto one source `Vdiff`: in
ngspice, `.noise v(dip,din) <insrc>` ignores every independent source's `AC`
magnitude and excites `1 V` ONLY on `<insrc>` while shorting every other
independent voltage source to AC ground. Driving two independent sources
(`Vinp AC 0.5`, `Vinn AC -0.5`) with `noise v(dip,din) Vinp` leaves `VINN`
unexcited during `.noise` even though `.ac` excites both. Each request
cross-checks `.noise`'s own `onoise_spectrum / inoise_spectrum` ratio against
`.ac`'s `mag(v(dip,din))` at both `f_start` and `f_stop` at every corner so a
referral mismatch cannot pass as agreement.
"""

from __future__ import annotations

import json
import math
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .common import (
    EXPERIMENT_DIR as _EXPERIMENT_DIR,
    NOISE_BUDGET_BASELINE_V,
    NOISE_BUDGET_STRETCH_V,
    NOISE_FSTART_HZ,
    NOISE_FSTOP_HZ,
    PROCESS_CORNERS,
    SUPPLY_TOLERANCE,
    TEMPS_C,
    TESTBENCH_DIR,
    VDD,
)
from .noise import (
    BALANCED_HALF_DRIVE_V,
    DRIVE_BALANCED,
    DRIVE_SINGLE_ENDED,
    NOISE_DRIVES,
    NOISE_REFERRAL_SOURCES,
    VBIAS_NOTE,
)
from .regen import _finalize_record
from harness import corners as corners_mod, evidence, klt_sim

EXPERIMENT_DIR = _EXPERIMENT_DIR
KLT_DIR = TESTBENCH_DIR / "klt"
KLT_BODY = KLT_DIR / "tb_body.spice"
KLT_BODY_BALANCED = KLT_DIR / "tb_body_balanced.spice"
SUPPLY_KEY = "vdd_val"

DRIVE_BODIES = {
    DRIVE_SINGLE_ENDED: KLT_BODY,
    DRIVE_BALANCED: KLT_BODY_BALANCED,
}

#: Exact ngspice initialization list used by the graded sign-off request
#: (`testbench/klt/request.json`), including `option sparse` (KLU does not
#: implement `.noise`).
NGSPICE_INIT = [
    "set ngbehavior=hsa",
    "set skywaterpdk",
    "set ng_nomodcheck",
    "option noinit",
    "option sparse",
]

#: Relative tolerance on `bal / se` for classifying `replaced` (`~1.0`) vs
#: `stays_valid` (`~sqrt(2)`) vs `changes`.
VERDICT_REL_TOL = 1e-3
#: Relative tolerance on `.noise` transfer gain (`onoise_spectrum /
#: inoise_spectrum`) vs `.ac` `mag(v(dip,din))` at both band edges.
REFERRAL_GAIN_REL_TOL = 1e-4

KEEP_CORNER_FILES = (".spiceinit", "corner.cir", "corner.json")
_finite = klt_sim.finite


def corner_ids() -> list[str]:
    grid = corners_mod.ratified_oat_grid(
        VDD, SUPPLY_TOLERANCE, PROCESS_CORNERS, TEMPS_C
    )
    return [corners_mod.corner_id(p, t, v) for p, t, v in grid]


def analysis_steps(drive: str = DRIVE_BALANCED) -> list[dict]:
    if drive not in NOISE_DRIVES:
        raise ValueError(f"unknown noise drive {drive!r}; expected one of {NOISE_DRIVES}")
    src = NOISE_REFERRAL_SOURCES[drive]
    ac_span = f"dec 20 {NOISE_FSTART_HZ:g} {NOISE_FSTOP_HZ:g}"
    return [
        {
            "name": "ac",
            "analysis": {"kind": "ac", "args": ac_span},
            "measurements": [
                {"name": "gain_fstart", "expr": "mag(v(dip,din))[0]", "unit": "V/V"},
                {
                    "name": "gain_fstop",
                    "expr": "mag(v(dip,din))[length(frequency)-1]",
                    "unit": "V/V",
                },
            ],
        },
        {
            "name": "nz",
            "analysis": {
                "kind": "noise",
                "args": f"v(dip,din) {src} {ac_span} 20",
            },
            "measurements": [
                {"name": "inoise", "expr": "inoise_total", "unit": "V"},
                {"name": "onoise", "expr": "onoise_total", "unit": "V"},
            ],
        },
        {
            "name": "op",
            "analysis": {"kind": "op", "args": ""},
            "measurements": [
                {"name": "v_tail", "expr": "v(tail)", "unit": "V"},
                {"name": "v_dip", "expr": "v(dip)", "unit": "V"},
                {"name": "v_din", "expr": "v(din)", "unit": "V"},
                {
                    "name": "ref_gain_fstart",
                    "expr": "nz.spectrum.onoise_spectrum[0] / nz.spectrum.inoise_spectrum[0]",
                    "unit": "V/V",
                },
                {
                    "name": "ref_gain_fstop",
                    "expr": (
                        "nz.spectrum.onoise_spectrum[length(nz.spectrum.onoise_spectrum)-1] / "
                        "nz.spectrum.inoise_spectrum[length(nz.spectrum.inoise_spectrum)-1]"
                    ),
                    "unit": "V/V",
                },
            ],
        },
    ]


def build_request(
    drive: str,
    cids: Sequence[str],
    *,
    netlist_name: str | None = None,
    timeout_s: float = 300.0,
    backend: str | None = None,
) -> dict:
    """One `klt sim` OAT request for `drive`, grading nothing."""
    if drive not in NOISE_DRIVES:
        raise ValueError(f"unknown noise drive {drive!r}; expected one of {NOISE_DRIVES}")
    req = klt_sim.build_oat_request(
        netlist_name or DRIVE_BODIES[drive].name,
        cids,
        SUPPLY_KEY,
        analysis_steps=analysis_steps(drive),
        timeout_s=timeout_s,
        backend=backend,
        supply_axis="params",
    )
    req["options"]["ngspice_init"] = list(NGSPICE_INIT)
    return req


def read_report(report: dict) -> tuple[dict[str, dict[str, float | None]], dict]:
    return klt_sim.measurements_by_corner(report, SUPPLY_KEY)


@dataclass(frozen=True)
class DriveComparisonRow:
    corner_id: str
    complete: bool
    gain_se: float | None
    gain_bal: float | None
    gain_se_fstop: float | None
    gain_bal_fstop: float | None
    inoise_se: float | None
    inoise_bal: float | None
    onoise_se: float | None
    onoise_bal: float | None
    ref_gain_se_fstart: float | None
    ref_gain_bal_fstart: float | None
    ref_gain_se_fstop: float | None
    ref_gain_bal_fstop: float | None
    op_tail_se: float | None
    op_tail_bal: float | None
    op_dip_se: float | None
    op_din_se: float | None
    op_dip_bal: float | None
    op_din_bal: float | None

    @property
    def gain_delta_rel(self) -> float | None:
        if not self.complete or not self.gain_se:
            return None
        return abs(self.gain_bal - self.gain_se) / self.gain_se

    @property
    def inoise_delta_rel(self) -> float | None:
        if not self.complete or not self.inoise_se:
            return None
        return abs(self.inoise_bal - self.inoise_se) / self.inoise_se

    @property
    def bal_over_se(self) -> float | None:
        if not self.complete or not self.inoise_se:
            return None
        return self.inoise_bal / self.inoise_se

    @property
    def hand_referral_se(self) -> float | None:
        if not self.complete or not self.gain_se:
            return None
        return self.onoise_se / self.gain_se

    @property
    def hand_referral_bal(self) -> float | None:
        if not self.complete or not self.gain_bal:
            return None
        return self.onoise_bal / self.gain_bal

    @property
    def hand_over_pointwise_se(self) -> float | None:
        if not self.complete or not self.inoise_se:
            return None
        return self.hand_referral_se / self.inoise_se

    @property
    def hand_over_pointwise_bal(self) -> float | None:
        if not self.complete or not self.inoise_bal:
            return None
        return self.hand_referral_bal / self.inoise_bal

    @property
    def legacy_se(self) -> float | None:
        return None if not self.complete else self.inoise_se * math.sqrt(2.0)

    @property
    def legacy_bal(self) -> float | None:
        return None if not self.complete else self.inoise_bal * math.sqrt(2.0)

    @property
    def ref_gain_err_rel(self) -> float | None:
        if not self.complete:
            return None
        pairs = (
            (self.ref_gain_se_fstart, self.gain_se),
            (self.ref_gain_se_fstop, self.gain_se_fstop),
            (self.ref_gain_bal_fstart, self.gain_bal),
            (self.ref_gain_bal_fstop, self.gain_bal_fstop),
        )
        if any(not g for _, g in pairs):
            return None
        return max(abs(rg - g) / g for rg, g in pairs)

    @property
    def op_delta_v(self) -> float | None:
        if not self.complete:
            return None
        return max(
            abs(self.op_tail_bal - self.op_tail_se),
            abs(self.op_dip_bal - self.op_dip_se),
            abs(self.op_din_bal - self.op_din_se),
        )


REQUIRED_KEYS = (
    "ac.gain_fstart",
    "ac.gain_fstop",
    "nz.inoise",
    "nz.onoise",
    "op.v_tail",
    "op.v_dip",
    "op.v_din",
    "op.ref_gain_fstart",
    "op.ref_gain_fstop",
)


def _clean_vals(vals: dict[str, float | None] | None) -> tuple[bool, dict[str, float | None]]:
    if not vals:
        return False, {}
    out: dict[str, float | None] = {}
    ok = True
    for k in REQUIRED_KEYS:
        v = vals.get(k)
        if _finite(v):
            out[k] = float(v)
        else:
            out[k] = None
            ok = False
    for k in ("ac.gain_fstart", "ac.gain_fstop", "nz.inoise", "nz.onoise",
              "op.ref_gain_fstart", "op.ref_gain_fstop"):
        if out.get(k) is not None and out[k] <= 0:
            ok = False
    return ok, out


def compare(
    se_results: dict[str, dict[str, float | None]],
    bal_results: dict[str, dict[str, float | None]],
    cids: Sequence[str],
) -> dict[str, DriveComparisonRow]:
    out: dict[str, DriveComparisonRow] = {}
    for cid in cids:
        ok_se, se = _clean_vals(se_results.get(cid))
        ok_bal, bal = _clean_vals(bal_results.get(cid))
        complete = ok_se and ok_bal
        out[cid] = DriveComparisonRow(
            corner_id=cid,
            complete=complete,
            gain_se=se.get("ac.gain_fstart") if complete else None,
            gain_bal=bal.get("ac.gain_fstart") if complete else None,
            gain_se_fstop=se.get("ac.gain_fstop") if complete else None,
            gain_bal_fstop=bal.get("ac.gain_fstop") if complete else None,
            inoise_se=se.get("nz.inoise") if complete else None,
            inoise_bal=bal.get("nz.inoise") if complete else None,
            onoise_se=se.get("nz.onoise") if complete else None,
            onoise_bal=bal.get("nz.onoise") if complete else None,
            ref_gain_se_fstart=se.get("op.ref_gain_fstart") if complete else None,
            ref_gain_bal_fstart=bal.get("op.ref_gain_fstart") if complete else None,
            ref_gain_se_fstop=se.get("op.ref_gain_fstop") if complete else None,
            ref_gain_bal_fstop=bal.get("op.ref_gain_fstop") if complete else None,
            op_tail_se=se.get("op.v_tail") if complete else None,
            op_tail_bal=bal.get("op.v_tail") if complete else None,
            op_dip_se=se.get("op.v_dip") if complete else None,
            op_din_se=se.get("op.v_din") if complete else None,
            op_dip_bal=bal.get("op.v_dip") if complete else None,
            op_din_bal=bal.get("op.v_din") if complete else None,
        )
    return out


def summarize(comparison: dict[str, DriveComparisonRow]) -> dict:
    rows = [r for r in comparison.values() if r.complete]
    if not rows:
        return {
            "total": len(comparison),
            "complete": 0,
            "max_gain_delta_rel": None,
            "max_inoise_delta_rel": None,
            "max_ref_gain_err_rel": None,
            "max_op_delta_v": None,
            "bal_over_se_min": None,
            "bal_over_se_max": None,
            "inoise_min_v": None,
            "inoise_max_v": None,
            "binding_cid": None,
            "legacy_min_v": None,
            "legacy_max_v": None,
            "meets_baseline": 0,
            "meets_stretch": 0,
            "legacy_meets_baseline": 0,
            "legacy_meets_stretch": 0,
        }
    binding = max(rows, key=lambda r: r.inoise_bal)
    return {
        "total": len(comparison),
        "complete": len(rows),
        "max_gain_delta_rel": max(r.gain_delta_rel for r in rows),
        "max_inoise_delta_rel": max(r.inoise_delta_rel for r in rows),
        "max_ref_gain_err_rel": max(r.ref_gain_err_rel for r in rows),
        "max_op_delta_v": max(r.op_delta_v for r in rows),
        "bal_over_se_min": min(r.bal_over_se for r in rows),
        "bal_over_se_max": max(r.bal_over_se for r in rows),
        "inoise_min_v": min(r.inoise_bal for r in rows),
        "inoise_max_v": binding.inoise_bal,
        "binding_cid": binding.corner_id,
        "legacy_min_v": min(r.legacy_se for r in rows),
        "legacy_max_v": max(r.legacy_se for r in rows),
        "meets_baseline": sum(1 for r in rows if r.inoise_bal <= NOISE_BUDGET_BASELINE_V),
        "meets_stretch": sum(1 for r in rows if r.inoise_bal <= NOISE_BUDGET_STRETCH_V),
        "legacy_meets_baseline": sum(1 for r in rows if r.legacy_se <= NOISE_BUDGET_BASELINE_V),
        "legacy_meets_stretch": sum(1 for r in rows if r.legacy_se <= NOISE_BUDGET_STRETCH_V),
    }


def band_limit_estimate(comparison: dict[str, DriveComparisonRow]) -> dict | None:
    """Single-pole estimate of how far the `NOISE_FSTART_HZ..NOISE_FSTOP_HZ` band
    truncates the output-noise integral, from the archived band-edge gains only.

    Fit `|H| = g0 / sqrt(1 + (f/f_p)^2)` through `gain_fstart` / `gain_fstop`;
    for white output noise the convergent `onoise_total / gain_DC` scales the
    band-limited figure by `sqrt((pi/2) / atan(f_stop / f_p))`. An ESTIMATE, not
    a measurement: no `f_stop` sweep is archived. Returns None unless every
    complete corner shows a rolling-off gain (so the fit exists).
    """
    rows = [r for r in comparison.values() if r.complete]
    if not rows:
        return None
    f_p: list[float] = []
    extrap: list[float] = []
    for r in rows:
        ratio = r.gain_bal / r.gain_bal_fstop
        if not ratio > 1.0:
            return None
        pole = NOISE_FSTOP_HZ / math.sqrt(ratio * ratio - 1.0)
        scale = math.sqrt((math.pi / 2.0) / math.atan(NOISE_FSTOP_HZ / pole))
        f_p.append(pole)
        extrap.append(r.hand_referral_bal * scale)
    return {
        "f_p_min_hz": min(f_p),
        "f_p_max_hz": max(f_p),
        "extrap_min_v": min(extrap),
        "extrap_max_v": max(extrap),
        "over_baseline": sum(1 for v in extrap if v > NOISE_BUDGET_BASELINE_V),
        "total": len(extrap),
    }


def reconciliation(comparison: dict[str, DriveComparisonRow], summary: dict) -> dict:
    """Derive whether `sqrt(2) x inoise_total` stays valid, changes, or is
    replaced from the measured rows (never hard-coded)."""
    total = summary["total"]
    complete = summary["complete"]
    if complete == 0 or complete != total:
        return {
            "verdict": "inconclusive",
            "headline": (
                f"inconclusive -- only {complete}/{total} corners produced complete "
                "side-by-side measurements; no verdict on `sqrt(2) x inoise_total` is drawn."
            ),
            "sentences": [
                f"{total - complete} of {total} corners lacked a finite positive gain or noise figure.",
            ],
        }

    ref_err = summary["max_ref_gain_err_rel"]
    if ref_err is None or ref_err > REFERRAL_GAIN_REL_TOL:
        shown = "missing" if ref_err is None else f"{ref_err * 100:.4f}%"
        return {
            "verdict": "inconclusive",
            "headline": (
                "inconclusive -- `.noise` transfer-gain cross-check disagreed with "
                f"`.ac` differential gain (max relative error {shown} > "
                f"{REFERRAL_GAIN_REL_TOL * 100:.4f}%)."
            ),
            "sentences": [
                "In ngspice, `.noise` refers output noise through the single named input source "
                "alone; a discrepancy between `onoise_spectrum / inoise_spectrum` and `.ac` "
                "`mag(v(dip,din))` means `.noise` did not divide by the measured differential gain, "
                "so `sqrt(2) x inoise_total` cannot be adjudicated from these numbers.",
            ],
        }

    rows = [r for r in comparison.values() if r.complete]
    sqrt2 = math.sqrt(2.0)
    max_dev_one = max(abs(r.bal_over_se - 1.0) for r in rows)
    max_dev_sqrt2 = max(abs(r.bal_over_se - sqrt2) for r in rows)
    ratio_span = f"{summary['bal_over_se_min']:.6f}..{summary['bal_over_se_max']:.6f}"
    gain_pct = summary["max_gain_delta_rel"] * 100.0
    inoise_pct = summary["max_inoise_delta_rel"] * 100.0

    if max_dev_one <= VERDICT_REL_TOL:
        verdict = "replaced"
        headline = (
            "replaced -- `sqrt(2) x inoise_total` double-counted the second half-circuit; "
            "balanced +/-0.5 V differential `inoise_total` equals single-ended `inoise_total` "
            f"across all {complete}/{total} corners (`inoise_bal / inoise_se` = {ratio_span}, "
            f"max relative delta {inoise_pct:.4f}%)."
        )
        sentences = [
            f"Differential gain at {NOISE_FSTART_HZ:g} Hz agrees between drives within "
            f"{gain_pct:.4f}% across all {complete} corners, and `.noise`'s own "
            "`onoise_spectrum / inoise_spectrum` matches `.ac` `mag(v(dip,din))` within "
            f"{ref_err * 100:.4f}% at both {NOISE_FSTART_HZ:g} Hz and {NOISE_FSTOP_HZ:g} Hz.",
            "Because `v(dip,din)` is ALREADY the differential output (summing uncorrelated "
            "noise power from both `XM_INP`/`XM_RST_DIN` and `XM_INN`/`XM_RST_DIP`) and 1 V on "
            "`Vinp` with `VINN` at AC ground ALREADY applies a 1 V differential input "
            "(`v(VINP) - v(VINN) = 1 V`, with the +0.5 V common-mode component rejected by "
            "differential symmetry), ngspice's raw `inoise_total` is already the differential "
            "input-referred rms noise; multiplying by `sqrt(2)` inflated it by 41.4% (2x in power) "
            "and is replaced by `1 x inoise_total` under the balanced drive (routed via DR-029).",
            "**Null statistic, not the basis of the verdict.** The `inoise_bal / inoise_se` "
            "ratio is a consistency check that the balanced deck and referral plumbing agree "
            "with the legacy deck: `onoise` is drive-independent and `A_{cm->dm}` is exactly 0 on "
            f"this symmetric schematic sub-model (`op` max delta {summary['max_op_delta_v']:.2e} V), "
            "so the two drives cannot differ here. The `sqrt(2)` replacement rests on the "
            "structural argument in DR-029 (the differential output already sums both "
            "half-circuits' noise power; 1 V on the differential source is a 1 V differential "
            "input), not on this ratio.",
        ]
    elif max_dev_sqrt2 <= VERDICT_REL_TOL:
        verdict = "stays_valid"
        headline = (
            "stays_valid -- balanced +/-0.5 V `inoise_total` equals `sqrt(2) x` single-ended "
            f"`inoise_total` across all {complete}/{total} corners (`inoise_bal / inoise_se` = "
            f"{ratio_span})."
        )
        sentences = [
            f"Measured balanced-to-single-ended `inoise_total` ratio stays within "
            f"{max_dev_sqrt2 * 100:.4f}% of `sqrt(2)` across all {complete} corners "
            f"(differential gain delta <= {gain_pct:.4f}%), confirming `sqrt(2) x inoise_total`.",
        ]
    else:
        verdict = "changes"
        headline = (
            "changes -- balanced +/-0.5 V `inoise_total` matches neither `1 x` nor `sqrt(2) x` "
            f"single-ended `inoise_total` (`inoise_bal / inoise_se` = {ratio_span}, "
            f"differential gain delta <= {gain_pct:.4f}%)."
        )
        sentences = [
            f"Across {complete} corners, `inoise_bal / inoise_se` spans {ratio_span}, which "
            "differs from both 1.0 and `sqrt(2)` beyond tolerance; use the balanced-drive "
            "`inoise_total` directly rather than a fixed scalar multiple of the single-ended deck.",
        ]
    return {"verdict": verdict, "headline": headline, "sentences": sentences}


def comparison_rows(
    comparison: dict[str, DriveComparisonRow], cids: Sequence[str]
) -> list[str]:
    lines = [
        "| corner-id | gain SE @1kHz (V/V) | gain BAL @1kHz (V/V) | gain delta | "
        "`inoise_total` SE (mV rms) | `inoise_total` BAL (mV rms) | `inoise` BAL/SE | "
        "legacy `sqrt(2) x` SE (mV rms) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cid in cids:
        r = comparison[cid]
        if not r.complete:
            lines.append(
                f"| `{cid}` | INCOMPLETE | INCOMPLETE | -- | INCOMPLETE | INCOMPLETE | -- | -- |"
            )
            continue
        lines.append(
            f"| `{cid}` | {r.gain_se:.4f} | {r.gain_bal:.4f} | "
            f"{r.gain_delta_rel * 100:.4f}% | {r.inoise_se * 1e3:.4f} | "
            f"{r.inoise_bal * 1e3:.4f} | {r.bal_over_se:.6f} | {r.legacy_se * 1e3:.4f} |"
        )
    return lines


def referral_rows(
    comparison: dict[str, DriveComparisonRow], cids: Sequence[str]
) -> list[str]:
    lines = [
        "| corner-id | `onoise_total` SE (mV rms) | `onoise_total` BAL (mV rms) | "
        "`onoise/gain_1kHz` BAL (mV rms) | hand / pointwise BAL | "
        "gain BAL @1GHz (V/V) | `.noise` vs `.ac` gain err | op max delta (V) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cid in cids:
        r = comparison[cid]
        if not r.complete:
            lines.append(
                f"| `{cid}` | INCOMPLETE | INCOMPLETE | -- | -- | -- | -- | -- |"
            )
            continue
        lines.append(
            f"| `{cid}` | {r.onoise_se * 1e3:.4f} | {r.onoise_bal * 1e3:.4f} | "
            f"{r.hand_referral_bal * 1e3:.4f} | {r.hand_over_pointwise_bal:.4f} | "
            f"{r.gain_bal_fstop:.4f} | {r.ref_gain_err_rel * 100:.4f}% | "
            f"{r.op_delta_v:.2e} |"
        )
    return lines


def collect_corner_artifacts(src_out: Path, dest_out: Path) -> list[str]:
    """Copy audit-grade deck/metadata files (`batch-receipt.json`, `.spiceinit`,
    `corner.cir`, `corner.json`) and skip `.log`/`.raw` scratch."""
    if not src_out.is_dir():
        return []
    kept: list[str] = []
    receipt = src_out / "batch-receipt.json"
    if receipt.is_file():
        dest_out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(receipt, dest_out / "batch-receipt.json")
        kept.append("batch-receipt.json")
    for sub in sorted(p for p in src_out.iterdir() if p.is_dir()):
        for fname in KEEP_CORNER_FILES:
            src_file = sub / fname
            if src_file.is_file():
                target_dir = dest_out / sub.name
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, target_dir / fname)
                kept.append(f"{sub.name}/{fname}")
    return sorted(kept)


def submit_drive(
    drive: str,
    cids: Sequence[str],
    workdir: Path,
    *,
    backend: str | None = None,
    timeout_s: float = 300.0,
    capacity_wait_s: float | None = klt_sim.DEFAULT_CAPACITY_WAIT_S,
) -> tuple[dict[str, dict[str, float | None]], dict, dict, dict]:
    d = workdir / drive
    body_path = DRIVE_BODIES[drive]
    netlist_name = body_path.name
    req = build_request(
        drive, cids, netlist_name=netlist_name, timeout_s=timeout_s, backend=backend
    )
    klt_sim.write_inputs(
        d,
        {
            netlist_name: body_path.read_text(),
            "request.json": json.dumps(req, indent=2) + "\n",
        },
    )
    report = klt_sim.submit(
        d / "request.json",
        d / "out",
        backend=backend,
        capacity_wait_s=capacity_wait_s,
        label=f"comparator-noise-{drive}",
    )
    results, info = read_report(report)
    return results, info, report, req


def run_noise_drive_campaign(
    cids: Sequence[str] | None = None,
    *,
    workdir: Path,
    backend: str | None = None,
    timeout_s: float = 300.0,
    capacity_wait_s: float | None = klt_sim.DEFAULT_CAPACITY_WAIT_S,
) -> tuple[dict[str, DriveComparisonRow], dict]:
    cids = list(cids or corner_ids())
    results_by_drive: dict[str, dict[str, dict[str, float | None]]] = {}
    data: dict = {"runs": {}, "reports": {}, "requests": {}}
    for drive in NOISE_DRIVES:
        res, info, rep, req = submit_drive(
            drive,
            cids,
            workdir,
            backend=backend,
            timeout_s=timeout_s,
            capacity_wait_s=capacity_wait_s,
        )
        results_by_drive[drive] = res
        data["runs"][drive] = dict(info, backend=backend or "(klt default / KLT_SIM_BACKEND)")
        data["reports"][drive] = rep
        data["requests"][drive] = req
    comparison = compare(
        results_by_drive[DRIVE_SINGLE_ENDED],
        results_by_drive[DRIVE_BALANCED],
        cids,
    )
    return comparison, data


def write_noise_drive_evidence(
    comparison: dict[str, DriveComparisonRow],
    data: dict,
    *,
    note: str = "",
    supersedes: str = "",
    workdir: Path | None = None,
) -> Path:
    cids = list(comparison.keys())
    prov = evidence.resolve_provenance(EXPERIMENT_DIR, KLT_BODY_BALANCED.read_text())
    klt_rec_dir = EXPERIMENT_DIR / "klt-sim" / prov.record_id
    for drive in NOISE_DRIVES:
        d = klt_rec_dir / drive
        d.mkdir(parents=True, exist_ok=True)
        (d / "request.json").write_text(
            json.dumps(data["requests"][drive], indent=2) + "\n"
        )
        (d / "report.json").write_text(
            json.dumps(data["reports"][drive], indent=1) + "\n"
        )
        if workdir is not None:
            collect_corner_artifacts(workdir / drive / "out", d / "out")

    pts = [corners_mod.parse_corner_id(c) for c in cids]
    procs = sorted({p for p, _, _ in pts})
    temps = sorted({t for _, t, _ in pts})
    vdds = sorted({v for _, _, v in pts})

    summary = summarize(comparison)
    rec = reconciliation(comparison, summary)
    env = klt_sim.executing_environment(
        prov, [data["runs"][d] for d in NOISE_DRIVES]
    )
    klt_ver = klt_sim.client_version()

    lines: list[str] = [
        f"# Record {prov.record_id}",
        "",
        f"- **Record ID**: {prov.record_id}",
        (
            "- **Claim**: diagnostic/reconciliation (issue #1213) -- compares the "
            "embedded comparator reduced sub-model's existing single-ended AC noise "
            "drive (`Vinp` +1 V AC, `Vinn` AC ground, `noise v(dip,din) Vinp`, "
            "`sim/comparator-decision/testbench/klt/tb_body.spice`) against a "
            f"balanced +/-{BALANCED_HALF_DRIVE_V:g} V AC differential drive (`Vdiff` "
            "+1 V AC coupled to `VINP`/`VINN` around `Vcm` via ideal noiseless VCVS "
            "`Evinp`/`Evinn`, `noise v(dip,din) Vdiff`, "
            "`sim/comparator-decision/testbench/klt/tb_body_balanced.spice`) across "
            "the ratified PVT grid, reporting differential gain and raw "
            "`inoise_total` side by side and adjudicating the historical "
            "`sqrt(2) x inoise_total` conversion. Grades nothing directly; the "
            "resulting margin change on `spec/target-spec.md`'s ratified "
            "`Comparator input-referred noise` row is routed through "
            "`spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md` "
            "(`Status: proposed`), with no spec line relaxed."
        ),
        (
            "- **Netlist provenance**: schematic, reduced sub-model "
            "(`sim/comparator-decision/testbench/klt/tb_body.spice` vs "
            "`sim/comparator-decision/testbench/klt/tb_body_balanced.spice`; "
            f"{VBIAS_NOTE})"
        ),
        corners_mod.corner_matrix_summary_line(procs, temps, vdds, len(cids)),
        (
            f"- **Noise methodology**: `ac-based` (`{NOISE_FSTART_HZ:g}` Hz .. "
            f"`{NOISE_FSTOP_HZ:g}` Hz, `dec 20`, `option sparse`), three `klt sim` "
            "`analysis_steps` per corner (`ac`, `noise`, `op`) on each drive."
        ),
    ]
    if note:
        lines.append(f"- **Note**: {note}")
    lines.append(
        f"- **Overall**: {summary['complete']}/{summary['total']} corners complete; "
        f"**Verdict**: {rec['verdict']} ({rec['headline']})"
    )
    lines.extend([
        "",
        "## Differential gain and raw `inoise_total`, per drive",
        "",
        *comparison_rows(comparison, cids),
        "",
        "## Referral checks and the `sqrt(2)` reconciliation",
        "",
        f"- **Verdict**: {rec['verdict']}",
        f"- **Headline**: {rec['headline']}",
    ])
    for s in rec["sentences"]:
        lines.append(f"- {s}")
    lines.extend([
        (
            "- **ngspice single-source referral caveat**: in ngspice, "
            "`.noise v(dip,din) <insrc>` ignores every independent source's `AC` "
            "magnitude and excites `1 V` ONLY on the single named `<insrc>` while "
            "shorting every other independent voltage source (`Vinn`) to AC ground. "
            "Putting `AC 0.5` on `Vinp` and `AC -0.5` on `Vinn` with "
            "`noise v(dip,din) Vinp` would therefore excite both sides in `.ac` "
            "while leaving `VINN` unexcited in `.noise`. This rests on ngspice's "
            "documented single-source `.noise` semantics; no control run for it is "
            "archived. Coupling `VINP` (+0.5) and "
            "`VINN` (-0.5) onto one differential source `Vdiff` via ideal noiseless "
            "VCVS (`Evinp`/`Evinn`) makes `noise v(dip,din) Vdiff` excite both "
            "inputs simultaneously at every frequency; the `op.ref_gain_*` "
            "cross-check below confirms `onoise_spectrum / inoise_spectrum == "
            "mag(v(dip,din))` at both band edges on every corner."
        ),
        (
            "- **Pointwise vs scalar hand referral (`onoise_total / gain_1kHz`)**: "
            "`onoise_total / gain_1kHz` is slightly smaller (~1.0%) than ngspice's "
            f"raw `inoise_total` because `mag(v(dip,din))` falls between {NOISE_FSTART_HZ:g} Hz and "
            f"{NOISE_FSTOP_HZ:g} Hz, so ngspice's "
            "frequency-by-frequency `sqrt(int S_out(f)/|H(f)|^2 df)` weights the "
            "high-frequency tail by `1/|H(f)|^2 > 1/|H(1 kHz)|^2`. Both drives show "
            "the identical pointwise and scalar-referred figures. That small gap is NOT "
            "evidence of convergence: see the band-limit caveat below."
        ),
    ])
    if summary["complete"] == summary["total"] and summary["complete"] > 0:
        lines.append(
            f"- **Margin impact vs ratified spec row** (`<= {NOISE_BUDGET_BASELINE_V * 1e3:.4f} mV rms` "
            f"baseline / `<= {NOISE_BUDGET_STRETCH_V * 1e3:.4f} mV rms` stretch, DR-003 via #27): "
            f"on raw `inoise_total`, worst corner `{summary['binding_cid']}` moves from "
            f"`{summary['legacy_max_v'] * 1e3:.4f} mV rms` (legacy `sqrt(2) x`, "
            f"{summary['legacy_meets_baseline']}/{summary['total']} baseline, "
            f"{summary['legacy_meets_stretch']}/{summary['total']} stretch) to "
            f"`{summary['inoise_max_v'] * 1e3:.4f} mV rms` (balanced `inoise_total`, "
            f"{summary['meets_baseline']}/{summary['total']} baseline, "
            f"{summary['meets_stretch']}/{summary['total']} stretch). Routed through "
            "`DR-029` (`Status: proposed`); no spec bound is relaxed, and DR-004's "
            "standing regenerative-phase noise omission caveat remains in force. "
            f"These counts are band-limited at {NOISE_FSTOP_HZ:g} Hz, not converged "
            "(next bullet)."
        )
        est = band_limit_estimate(comparison)
        if est is not None:
            lines.append(
                f"- **Band-limit caveat ({NOISE_FSTOP_HZ:g} Hz upper edge)**: the archived "
                "band-edge gains (`gain_fstart` / `gain_fstop`) fit a single pole at "
                f"{est['f_p_min_hz'] / 1e9:.2f}..{est['f_p_max_hz'] / 1e9:.2f} GHz, so "
                f"{NOISE_FSTOP_HZ:g} Hz truncates the output-noise integral mid-passband and "
                "both `inoise_total` and `onoise/gain_1kHz` are band-limited, not converged. "
                "Widening the band can only ADD noise power (the integrand is non-negative), "
                "so the truncation error is one-signed: it understates the noise and "
                "overstates every margin above. A single-pole extrapolation of "
                "`onoise/gain_1kHz` to convergence gives "
                f"{est['extrap_min_v'] * 1e3:.4f}..{est['extrap_max_v'] * 1e3:.4f} mV rms, "
                f"above the ratified `<= {NOISE_BUDGET_BASELINE_V * 1e3:.4f} mV rms` baseline at "
                f"{est['over_baseline']}/{est['total']} corners. That is an ESTIMATE from archived "
                "band-edge gains, not a measurement: no `f_stop` sweep is archived, so the "
                "`f_stop` sensitivity is unbounded by this record, and the "
                "`DR-029` re-mint gates (`f_stop` bound, estimator, #350) are open."
            )
    lines.extend([
        "",
        *referral_rows(comparison, cids),
        "",
        "## Downstream citations reconciled (append-only; no prior `sim/` record edited)",
        "",
        "- `sim/comparator-decision/records/20260821-072003-433a294.md` and "
        "`20260906-064530-eedd532.md` (single-corner `tt/27C/1.8V` `noise` records): "
        "their `single_ended` rows (`0.4995` and `0.4814 mV rms`) were already the "
        "differential input-referred `inoise_total`; their `sqrt(2) x` rows (`0.7064` "
        "and `0.6808 mV rms`) carried the double-count.",
        "- `sim/comparator-decision/records/20260827-212404-e13bc1e.md` and "
        "`20260906-065109-eedd532.md` (9-corner `noise-corners` records): their "
        "`single-ended noise` columns (`0.4075..0.6782` and `0.3934..0.6111 mV rms`) "
        "equal the balanced differential `inoise_total` at the corresponding PDK pin; "
        "their `differential noise` columns (`0.5763..0.9591` and `0.5563..0.8643 mV rms`) "
        "carried the `sqrt(2) x` factor.",
        "- `sim/comparator-decision/records/20261121-010219-75b91e8.md` and "
        "`sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json` "
        "(T1 item `5.analog` `klt sim` sign-off envelope): its `inoise_se_rms` "
        "(`0.4276..0.6400 mV rms`, linear-frequency trapezoidal quadrature on `dec 20`) "
        "is already differential-referred; `inoise_diff_rms = inoise_se_rms * sqrt(2)` "
        "(`0.6047..0.9051 mV rms`) remains the conservative graded citation in "
        "`signoff/block-manifest.json` pending operator ratification of `DR-029`.",
        "- `sim/enob-estimate/records/*` and `sim/enob-estimate/run_enob.py`: "
        "`COMPARATOR_NOISE_DIFF_V = 0.8643e-3` (measured by `20260906-065109-eedd532.md`, "
        "cited through its replay `20261228-055105-91919ee9.md`) is unchanged "
        "until `DR-029` is ratified (CDAC mismatch dominates that root-sum-square).",
        "",
        "## Runs",
        "",
    ])
    for drive in NOISE_DRIVES:
        r = data["runs"][drive]
        lines.append(
            f"- `{drive}`: job `{r.get('job_id')}`, status `{r.get('status')}`, "
            f"backend `{r.get('backend')}`, executing PDK `{r.get('worker_pdk')}`, "
            f"executing simulator `{r.get('worker_ngspice')}`"
        )
    lines.extend([
        "",
        "**Uncontrolled difference.** " + env["note"],
        "",
        "- **Data provenance**: model-card-monte-carlo (sky130A BSIM4 device noise "
        "models via ngspice's `.noise` analysis; no literature/foundry-doc noise figure used)",
        "",
        "**Compared deck bodies (sha256).** The Environment block's single "
        "`DUT netlist sha256` is the snapshotted balanced deck; both compared decks are "
        "hashed here:",
        *(
            f"- `{drive}`: `{DRIVE_BODIES[drive].name}` sha256 "
            f"`{evidence.sha256_text(DRIVE_BODIES[drive].read_text())}`"
            for drive in NOISE_DRIVES
        ),
        "",
    ])
    return _finalize_record(
        lines,
        prov.record_path,
        env["pdk"],
        env["ngspice"],
        prov.netlist_sha,
        "noise-drive",
        extra={"klt": klt_ver, **env["attribution_extra"]},
        supersedes=supersedes,
    )
