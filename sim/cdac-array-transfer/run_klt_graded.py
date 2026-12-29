#!/usr/bin/env python3
"""Graded `klt sim` campaign for the three ratified CDAC rows (issue #1021).

`testbench/klt/request.json` (issue #564's pilot) measures ten top-plate
voltages per corner with NO limits and NO spec_row tag, so it grades no spec
row: three RATIFIED rows (`V_REF`, LSB, Sampling cap) cite it only through
`run_transfer.py --ratified-record`'s structural + functional/monotonicity
record, whose own Claim says no numeric error-tolerance is ratified. This
runner drives the SIBLING request `testbench/klt/request-graded.json` --
same DUT, same 9-point ratified OAT corner grid -- which adds the row
observables and machine-evaluates what can be machine-evaluated without
inventing a tolerance (CLAUDE.md: agents do not choose spec tolerances):

  V_REF        Harness check only. Three ideal sources set VREFP, VREFN
               and VDD. The ratio and VREFN limits check their applied
               values across the corner grid. The DUT cannot affect
               either voltage readback, so V_REF is a coverage gap (#1021).
  LSB          The reference span and 10-bit resolution give the ideal ADC
               LSB. The five complementary subarray codes sample CDAC levels
               at intervals of 256, 256, 256 and 254 ADC LSBs. Their level
               and interval errors are informational. The monotonicity checks
               carry no spec_row tag. DR-034 proposes how to grade the ADC row.
  Sampling cap NOT graded in-envelope. The exact structural values (plate
               side 1.9000 um, 512 positions/side) are re-checked by this
               runner via run_transfer.check_structural_sizing(); the
               informational 500 ns charge-transfer figure is
               cu_elec = |q_vrefp| / (vdd * S). q_vrefp integrates all
               VREFP source current from 0 to 500 ns. S is the ideal
               charge-equivalent switched-unit count (SWITCHED_UNITS_EQ).
               The pinned MiM device model gives C_u = 8.4050 fF across
               the grid. Switch charge injection, overlap current and
               leakage can contribute to the integral. Attributing the
               spread requires a control or separate current measurements.
               The ratified "C_u ~= 8.66 fF" quotes the legacy drawn-area
               estimate. The electrical grade remains open in DR-034.

Usage:
    python3 sim/cdac-array-transfer/run_klt_graded.py --record
    python3 sim/cdac-array-transfer/run_klt_graded.py --reanalyze 20261122-103440-000e61e7

The record command selects the batch backend with `--wait-for-capacity 600`.
Validated results are published in `klt-sim/<record-id>/`. Rerunning after an
interruption with a new timestamped record ID submits a new job, even if
the previous report was saved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from contextlib import ExitStack
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import corners as corners_mod  # noqa: E402
from harness import evidence, klt_sim, pdk  # noqa: E402
import run_transfer  # noqa: E402
from replay_transfer import check_deck  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
REQUEST = EXPERIMENT_DIR / "testbench" / "klt" / "request-graded.json"
TB_BODY = EXPERIMENT_DIR / "testbench" / "klt" / "tb_body.spice"
FRAGMENT = run_transfer.FRAGMENT
CODES = run_transfer.CODES
VREF_BOUNDS = {
    "vref_ratio": ("ratio", {"min": 0.99999, "max": 1.00001}),
    "v_vrefn": ("V", {"min": -1e-5, "max": 1e-5}),
}

STEP_EXPRESSIONS = {
    f"mono_step_{lo}_{hi}": f"v(top_{hi}p,top_{hi}n)-v(top_{lo}p,top_{lo}n)"
    for lo, hi in zip(CODES, CODES[1:])
}
STEP_BOUNDS = {name: ("V", {"min": 0}) for name in STEP_EXPRESSIONS}
CHECK_BOUNDS = {**VREF_BOUNDS, **STEP_BOUNDS}
INFORMATIONAL_VOLTAGES = {
    **{f"vtop_{side}_{code}": f"v(top_{code}{side})" for code in CODES for side in ("p", "n")},
    "v_vdd": "v(vdd)",
    "v_vrefp": "v(vrefp)",
    "vref_diff": "par('v(vrefp,vrefn)')",
}
MEASUREMENT_BOUNDS = {
    **dict.fromkeys(INFORMATIONAL_VOLTAGES, ("V", None)),
    "q_vrefp": ("C", None),
    **CHECK_BOUNDS,
}

#: Charge-equivalent switched-unit count for `q_vrefp`. For one array side
#: whose `sw` of 512 unit positions step their bottom plates from VREFN to
#: VREFP, charge conservation on the (floating) top plate gives
#: dv_top = sw*vdd/512, so the charge drawn from VREFP is
#: C_u * (sw*vdd - sw*dv_top) = C_u*vdd*sw*(1 - sw/512) per side -- NOT
#: C_u*vdd*sw: the top-plate redistribution returns most of it. (In the
#: netlist each top plate is reset to Vcm = vdd/2, not 0, with every bottom
#: plate at VREFN; the Vcm terms cancel -- per switched unit the charge from
#: VREFP is C_u*(vdd - v_top_final) - C_u*(0 - Vcm) = C_u*vdd*(1 - sw/512)
#: -- so the shorthand above reaches the same result.) Each
#: measured code drives the P side with `code` and the N side with
#: `511 - code` switched units; the five codes are parallel array copies
#: sharing one reset event, so the whole-transient integral is a sum of five
#: independent single-switch events and the five-code set's exact equivalent
#: is the sum below (328699/512 = 641.990234375 unit positions). This is an
#: analytic derivation only: no calibration deck or run checks it, and none
#: is committed.
SWITCHED_UNITS_EQ = sum(
    sw * (1 - sw / 512.0) + (511 - sw) * (1 - (511 - sw) / 512.0)
    for sw in CODES
)

#: Allowed difference between a corner's supply and its sampled `v(vdd)`.
RAIL_TOLERANCE_V = 1e-5

BASELINE_RECORD = "20261001-120402-d24f700"


def _baseline_pdk_commit(record_id: str) -> str:
    """PDK commit stamped in the baseline record's own `- PDK:` line."""
    text = (EXPERIMENT_DIR / "records" / f"{record_id}.md").read_text()
    m = re.search(r"^- PDK: \S+ @ ([0-9a-f]{40})\s*$", text, re.M)
    return m.group(1) if m else "unknown"


def _baseline_cid(corner: dict) -> str:
    vdd = (corner.get("params") or {}).get("vdd_val")
    return corners_mod.corner_id(
        corner["process"], float(corner["temperature_c"]), float(vdd)
    )


def _named_measurements(container: dict, source: str, names):
    if not isinstance(container, dict) or not isinstance(container.get("measurements"), list):
        raise ValueError(f"{source} requires a measurements list")
    by_name = {}
    for measurement in container["measurements"]:
        if not isinstance(measurement, dict) or not isinstance(measurement.get("name"), str):
            raise ValueError(f"{source} requires a named measurement")
        name = measurement["name"]
        if name in by_name:
            raise ValueError(f"{source} must contain exactly one {name} measurement")
        if "spec_row" in measurement:
            raise ValueError(f"{source} {name} must be untagged")
        if name not in CHECK_BOUNDS and (
            measurement.get("limits") is not None or measurement.get("margin") is not None
        ):
            raise ValueError(f"{source} {name} is informational and must have no limits or margin")
        by_name[name] = measurement
    for name in names:
        if name not in by_name:
            raise ValueError(f"{source} must contain exactly one {name} measurement")
        yield name, by_name[name]


def _measurements(container: dict, source: str, bounds=MEASUREMENT_BOUNDS):
    for name, measurement in _named_measurements(container, source, bounds):
        unit, limits = bounds[name]
        if measurement.get("unit") != unit:
            raise ValueError(f"{source} {name} must use unit {unit}")
        yield name, limits, measurement


def _check_definitions(container: dict, source: str) -> None:
    for name, limits, measurement in _measurements(container, source):
        if source == "report" and not measurement.get("status"):
            raise ValueError(f"{source} {name} requires a measurement status")
        if measurement.get("limits") != limits:
            raise ValueError(f"{source} {name} must use limits {limits}")


def _graded_request_sha256() -> str:
    text = REQUEST.read_text()
    request = json.loads(text)
    pins = pdk.load_pdk_json()
    if request.get("models") != {"pdk": pins["variant"], "lib": pins["ngspice_lib"]}:
        raise ValueError("graded request models must match sim/pdk.json variant and ngspice_lib")
    _check_definitions(request, "request")
    analysis = request.get("analysis")
    if (not isinstance(analysis, dict) or analysis.get("kind") != "tran"
            or str(analysis.get("args")).lower().split() != ["0.05n", "500n"]
            or "analysis_steps" in request):
        raise ValueError("graded request requires a single tran analysis with args 0.05n 500n")

    samples = {
        **INFORMATIONAL_VOLTAGES,
        "v_vrefn": "v(vrefn)",
        "vref_ratio": "par('v(vrefp,vrefn)/v(vdd)')",
        **{name: f"par('{expr}')" for name, expr in STEP_EXPRESSIONS.items()},
    }
    operations = {name: f"FIND {expr} AT=500n" for name, expr in samples.items()}
    operations["q_vrefp"] = "INTEG i(Vrefp) FROM=0 TO=500n"
    for name, measurement in _named_measurements(request, "request", operations):
        card = f".meas tran {name} {operations[name]}"
        spice = measurement.get("spice")
        if not isinstance(spice, str) or spice.lower().split() != card.lower().split():
            raise ValueError(f"graded request requires {card}")
    return evidence.sha256_text(text)


def _check_results(corner: dict) -> None:
    source = f"corner {corner.get('corner_id')}"
    for name, limits, result in _measurements(corner, source):
        value = result.get("value")
        if not klt_sim.finite(value) or not result.get("status"):
            raise ValueError(f"{source} {name} requires a finite value and measurement status")
        if limits is None:
            if result["status"] != "pass":
                raise ValueError(f"{source} {name} measurement status is {result['status']!r}")
        elif result["status"] == "pass":
            if value < limits["min"] or ("max" in limits and value > limits["max"]):
                raise ValueError(f"{source} {name} reports pass with value {value} outside {limits}")
            margin = result.get("margin")
            if not klt_sim.finite(margin) or margin < 0:
                raise ValueError(f"{source} {name} reports pass without a finite nonnegative margin")


def _check_conditions(corner: dict, deck: Path, request: dict) -> str:
    """Require the deck and measured rail to match the corner the report names.

    The grid census reads the report's coordinates, so those coordinates must
    be tied to the temperature, supply override and transient that ran.
    """
    tag = corner.get("corner_id") or "unnamed corner"
    temp = corner.get("temperature_c")
    supply = (corner.get("params") or {}).get("vdd_val")
    if not klt_sim.finite(temp) or not klt_sim.finite(supply):
        raise ValueError(f"{tag}: the report requires a finite temperature and vdd_val")
    # The batch worker stages the DUT body as netlist.cir; its content is
    # bound separately by the reported netlist closure.
    try:
        portable_deck = check_deck(deck, request, (corner.get("process"), temp, supply),
                                   body_names=(request["netlist"], "netlist.cir"))
    except ValueError as exc:
        raise ValueError(f"{tag}: {exc}") from exc
    measured = {m["name"]: m["value"] for m in corner["measurements"]}["v_vdd"]
    if abs(measured - supply) > RAIL_TOLERANCE_V:
        raise ValueError(f"{tag}: measured v_vdd {measured} V differs from the {supply} V corner")
    return portable_deck


def _prepare_archive(report: dict, stage: Path, archive: Path, decks: dict[Path, str]) -> None:
    """Prepare the validated batch in the ignored staging area before publishing it."""
    root = EXPERIMENT_DIR.parents[1]
    out = stage / "out"
    published = klt_sim.portable_report(report, root, out, publish_to=archive / "out")
    (stage / "report.json").write_text(json.dumps(published, indent=1) + "\n")
    for path in [stage / "client-stderr.txt", *out.rglob("*")]:
        if not path.resolve().is_relative_to(stage.resolve()):
            raise ValueError(f"batch artifact {path.name} is outside the submission directory")
        if not path.is_file():
            continue
        if path.suffix == ".json":
            metadata = json.loads(path.read_text())
            portable = klt_sim.portable_metadata(metadata, root, out, archive / "out")
            if metadata != portable:
                path.write_text(json.dumps(portable, indent=2) + "\n")
        elif path in decks:
            path.write_text(klt_sim.portable_text(decks[path], root))
        elif path.suffix in {".log", ".txt"} or path.name in {".spiceinit", "bsim4v5.out"}:
            path.write_text(klt_sim.portable_text(path.read_text(), root))


def _unsuccessful_jobs(info: dict) -> list[str]:
    """Why batch execution does not support a PASS; empty when every job does.

    A shard that reported no job ID is missing from `info["jobs"]`, so the
    job count is checked against the fleet's size.
    """
    jobs = info.get("jobs") or []
    expected = info["job_count"]
    problems = [
        f"job `{job['job_id']}` state `{job['state']}` exit `{job['exit_code']}`"
        for job in jobs
        if job["state"] != "done" or str(job["exit_code"]) != "0"
    ]
    if len(jobs) != expected:
        problems.append(f"{len(jobs)} of {expected} batch job(s) reported")
    return problems


def run(backend: str | None, request: Path, stage: Path) -> dict:
    """Submit into a git-ignored staging directory, keeping raw diagnostics for triage."""
    def tee_runner(argv):
        rc, out, err = klt_sim.default_runner(argv)
        (stage / "client-stderr.txt").write_text(err)
        return rc, out, err

    return klt_sim.submit(
        request, stage / "out", backend=backend, report_path=stage / "report.json",
        label="cdac-graded", runner=tee_runner,
    )


def load_archived_report(raw_run_id: str, request_sha256: str) -> tuple[dict, str]:
    """Load the raw measurements and verify the request used for replay."""
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{7,40}", raw_run_id):
        raise ValueError("expected a timestamped batch record ID")
    archive = EXPERIMENT_DIR / "klt-sim" / raw_run_id
    raw = (archive / "report.json").read_bytes()
    report_sha = hashlib.sha256(raw).hexdigest()
    report = json.loads(raw)
    note = f"Offline replay of batch `{raw_run_id}` (report SHA-256 `{report_sha}`)."
    if raw_run_id == "20261122-103440-000e61e7":
        # This batch predates request snapshots. Pin the published report with
        # normalized path metadata and the request used for interpretation.
        if (report_sha != "f30f6229638190ec7e7554a28eb3ec0d856e2c9ff8cb772636876a695591f926"
                or request_sha256 != "c1fff1ed5732f604b920a39a19c753ae505f9b080ed5b080c5253b9fa808ce51"):
            raise ValueError("historical report or interpretation request differs from the archived correction")
        for measurement in report["measurements"]:
            if measurement["name"] in VREF_BOUNDS:
                del measurement["spec_row"]
        note += (" The published report uses repo-relative artifact paths and omits external "
                 "install locations and cloud instance identifiers. The submitted request SHA-256 was "
                 "`1e882a41dc72c28b03239694c216ff903629263c46514a6b57f8a178d16a17d6`. "
                 "This interpretation withdraws its two historical `v_ref` tags in memory.")
    elif evidence.sha256_bytes_file(archive / "request-graded.json") != request_sha256:
        raise ValueError("archived request differs from the current graded request")
    return report, note


def write_record(
    report: dict,
    source: Path,
    record_id: str,
    *,
    request_sha256: str,
    raw_run_id: str,
    replay: bool = False,
    note: str = "",
    supersedes: str = "",
) -> tuple[Path, bool, str]:
    info = klt_sim.run_info(report)
    corners = report.get("corners", [])

    # Check the submission, full-grid census and worker pins before writing evidence.
    pdk_raw = pdk.load_pdk_json()
    tc_raw = json.loads((SIM_DIR / "toolchain.json").read_text())
    worker_pdk = info.get("worker_pdk")
    worker_ng = info.get("worker_ngspice")
    problems: list[str] = []
    try:
        if request_sha256 != _graded_request_sha256():
            problems.append("graded request differs from the submission")
        closure = report.get("environment", {}).get("netlist_closure", [])
        archived = {entry["path"]: entry["sha256"] for entry in closure if entry.get("scope") == "repo"}
        for netlist in (TB_BODY, FRAGMENT):
            if archived.get(str(netlist.relative_to(REPO_ROOT))) != evidence.sha256_file(netlist):
                problems.append(f"{netlist.name} differs from the reported netlist closure")
        _check_definitions(report, "report")
        out = source / "out"
        decks = {}
        request = json.loads(REQUEST.read_text())
        for corner in corners:
            klt_sim.require_corner_engine_success(corner)
            _check_results(corner)
            deck = klt_sim.require_unit_artifacts(
                corner, out, ("deck",), corner["corner_id"], relative_root=EXPERIMENT_DIR.parents[1],
            )["deck"]
            if deck in decks:
                raise ValueError(f"multiple corners cite the same worker deck: {deck}")
            decks[deck] = _check_conditions(corner, deck, request)
    except ValueError as exc:
        problems.append(str(exc))
    expected = corners_mod.ratified_oat_grid(
        run_transfer.NOMINAL_SUPPLY_V, run_transfer.SUPPLY_TOLERANCE,
        run_transfer.PROCESS_CORNERS, run_transfer.TEMPS_C,
    )
    observed = [
        (c.get("process"), c.get("temperature_c"), (c.get("params") or {}).get("vdd_val"))
        for c in corners
    ]
    if len(observed) != len(expected) or set(observed) != set(expected):
        problems.append("report must contain each ratified process/temperature/supply point exactly once")
    passed = sum(c.get("status") == "pass" for c in corners)
    if report.get("corner_count") != len(corners) or report.get("passed") != passed:
        problems.append("reported corner counts disagree with per-corner statuses")

    variant, stamp = info["worker_executed_pdk"] or (None, "")
    expected_stamp = f"open_pdks {pdk_raw['open_pdks_commit']}"
    if variant != pdk_raw["variant"] or stamp.lower() != expected_stamp.lower():
        problems.append(f"every worker must report the executed PDK {pdk_raw['variant']} @ "
                        f"{expected_stamp} with staging disabled; agreed stamp: {info['worker_executed_pdk']!r}")
    if not worker_ng:
        problems.append("worker ngspice banner not reported (or shards disagree)")
    else:
        major = int(worker_ng.split("-")[-1])
        if major < int(tc_raw["ngspice_min_major"]):
            problems.append(
                f"worker {worker_ng} below sim/toolchain.json floor "
                f"{tc_raw['ngspice_min_major']}"
            )
    if problems:
        return (EXPERIMENT_DIR / "records" / f"{record_id}.md"), False, "; ".join(problems)

    archive = EXPERIMENT_DIR / "klt-sim" / raw_run_id
    if not replay:
        _prepare_archive(report, source, archive, decks)

    # ---- structural census (the sampling-cap row's exact, corner-invariant part)
    struct_ok, struct_problems = run_transfer.check_structural_sizing()

    # ---- per-corner decoding
    rows = []
    for corner in corners:
        cid = _baseline_cid(corner)
        m = {mm["name"]: mm for mm in corner.get("measurements", [])}
        vdd = float((corner.get("params") or {}).get("vdd_val"))
        per_code = {}
        for code in CODES:
            vp, vn = m[f"vtop_p_{code}"]["value"], m[f"vtop_n_{code}"]["value"]
            vdiff = vp - vn
            ideal = run_transfer.ideal_vdiff(code, vdd)
            per_code[code] = dict(
                vtop_p=vp, vtop_n=vn, vdiff=vdiff,
                ideal=ideal,
                err_mv=(vdiff - ideal) * 1000.0,
            )
        vals = [per_code[c]["vdiff"] for c in CODES]
        gaps = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
        rows.append(dict(
            corner_id=cid, cid_klt=corner["corner_id"], vdd=vdd, m=m, per_code=per_code,
            monotonic=all(g > 0 for g in gaps),
            correct_sign=vals[0] < 0 < vals[-1],
            min_gap=min(gaps),
            vref_ratio=m["vref_ratio"]["value"],
            vref_ratio_status=m["vref_ratio"]["status"],
            v_vrefn=m["v_vrefn"]["value"],
            v_vrefn_status=m["v_vrefn"]["status"],
            lsb_derived_mv=2 * (m["v_vrefp"]["value"] - m["v_vrefn"]["value"]) / 1024 * 1000.0,
            interval_error_pct=max(
                abs((per_code[c2]["vdiff"] - per_code[c1]["vdiff"])
                    / (per_code[c2]["ideal"] - per_code[c1]["ideal"]) - 1.0) * 100.0
                for c1, c2 in zip(CODES, CODES[1:])
            ),
            cu_elec_ff=abs(m["q_vrefp"]["value"]) / (vdd * SWITCHED_UNITS_EQ) * 1e15,
        ))

    stimulus_ok = all(
        m.get("status") == "pass" for _, _, m in _measurements(report, "report", VREF_BOUNDS)
    ) and all(
        r["vref_ratio_status"] == "pass" and r["v_vrefn_status"] == "pass" for r in rows
    )
    functional_ok = all(r["monotonic"] and r["correct_sign"] for r in rows)
    steps_ok = all(
        m["status"] == "pass" for _, _, m in _measurements(report, "report", STEP_BOUNDS)
    ) and all(row["m"][name]["status"] == "pass" for row in rows for name in STEP_BOUNDS)
    report_pass = report.get("status") == "pass" and passed == len(corners)
    job_problems = _unsuccessful_jobs(info)
    overall_ok = (report_pass and not job_problems and stimulus_ok and steps_ok
                  and functional_ok and struct_ok)

    # ---- baseline-agreement probe (issue #564's comparator; #811's gate, informational here)
    from compare_klt_envelope import load_baseline, compare

    cmp_res = compare(report, load_baseline(BASELINE_RECORD))

    # ---- derived-quantity bookkeeping for the record text
    max_err_mv = max(abs(r["per_code"][c]["err_mv"]) for r in rows for c in CODES)
    cu_min = min(r["cu_elec_ff"] for r in rows)
    cu_max = max(r["cu_elec_ff"] for r in rows)

    netlist_sha = evidence.sha256_file(FRAGMENT)

    process_corners_run = sorted({c["process"] for c in corners})
    temps_run = sorted({float(c["temperature_c"]) for c in corners})
    supplies_run = sorted({float((c.get("params") or {}).get("vdd_val")) for c in corners})

    lines: list[str] = []
    a = lines.append
    a(f"# Record {record_id}")
    a("")
    a(f"- **Record ID**: {record_id}")
    a(
        "- **Claim**: `spec/target-spec.md#numeric-rows--ratified-2026-08-19` -- "
        "checks the applied reference, CDAC structure and five-code transfer "
        "over the ratified corner set. V_REF coverage is a GAP (#1021): "
        "ideal sources set VREFP, VREFN and VDD independently of the CDAC. "
        "The reference readbacks check the stimulus configuration. "
        "The ideal ADC LSB is derived from the applied reference span. "
        "The isolated CDAC bench measures five levels and no converter thresholds. "
        "Differential LSB and electrical sampling capacitance remain coverage "
        "gaps pending proposed DR-034."
    )
    a(
        "- **Netlist provenance**: same DUT as the pilot request -- "
        "`sim/cdac-array-transfer/testbench/klt/tb_body.spice` (two-line "
        "wrapper) `.include`ing the hand-authored "
        "`sim/cdac-array-transfer/testbench/tb_cdac_array_transfer.spice` "
        "(which matches `design/cdac/cdac_array.sch`'s unit-cell pattern "
        f"and sizing). {'Interpretation request' if replay else 'Request'}: `sim/cdac-array-transfer/testbench/klt/"
        "request-graded.json` (sha256 "
        f"`{request_sha256}`); analysis tran step 0.05n "
        "(the pilot uses 0.5n). The top-plate voltage samples are taken at 500 ns."
    )
    a(
        corners_mod.corner_matrix_summary_line(
            process_corners_run, temps_run, supplies_run, len(corners)
        )
    )
    a(
        f"- **Structural check**: run_transfer.check_structural_sizing() on the "
        f"committed fragment -- {'PASS' if struct_ok else 'FAIL: ' + '; '.join(struct_problems)} "
        f"(ratified: cap_mim_m3_1 W=L={run_transfer.RATIFIED_UNIT_CAP_WL_UM:.4f} um, "
        f"weights {run_transfer.RATIFIED_BINARY_WEIGHTS}+"
        f"{run_transfer.RATIFIED_TERMINATION_WEIGHT}(term)="
        f"{run_transfer.RATIFIED_ARRAY_SIZE_PER_SIDE}/side). This is the "
        "sampling-cap row's exact structural part of the bench fragment; it is "
        "corner-invariant. The fragment is compared with design/sar_adc_top.spice's "
        "CDAC capacitor cards by sim/tests/test_cdac_fragment_design_parity.py, "
        "not by this runner."
    )
    stimulus_verdict = f"PASS at all {len(rows)} corners" if stimulus_ok else "FAIL"
    a(
        f"- **Stimulus check**: `vref_ratio` and `v_vrefn` {stimulus_verdict}. "
        "The ratio bound is 1 +/- 1e-5 and the VREFN bound is +/- 1e-5 V. "
        "At six significant digits the step immediately above unity is 1e-5. "
        "These bounds allow for numerical precision when reading the ideal sources."
    )
    a(
        "- **Functional check**: strict monotonicity (vdiff strictly "
        "increasing with code) AND correct polarity (code 0 < 0 < code 511) "
        f"from the sampled top-plate voltages at every corner -- {'PASS' if functional_ok else 'FAIL'}. "
        "Separately, the four untagged `mono_step_*` measurements require "
        f"nonnegative voltage steps (inclusive 0 V minimum) -- {'PASS' if steps_ok else 'FAIL'}."
    )
    a(
        "- **Informational (no ratified tolerance -> not graded)**: max "
        f"sampled voltage-level error |vdiff - ideal| = {max_err_mv:.4f} mV across "
        "corners/codes. The table separately gives the largest relative interval "
        "error at each corner, comparing each measured voltage difference with "
        "the ideal difference at its two subarray codes. One complementary subarray "
        "increment is two ideal ADC LSBs. The four intervals span 256, 256, 256 "
        "and 254 ADC LSBs. The per-corner LSB derived from the applied reference "
        "(`2*(v_vrefp-v_vrefn)/2^N`) and the 500 ns charge-transfer figure "
        "`cu_elec` are tabulated below. `q_vrefp` integrates all VREFP source "
        "current from 0 to 500 ns. The ideal per-side charge for `sw` switched "
        "units is `C_u*vdd*sw*(1 - sw/512)`, where `C_u` is the MiM device "
        "capacitance. Summing the switched-unit equivalents gives "
        f"`S = {SWITCHED_UNITS_EQ:.9f}` for the five-code set. "
        "The charge-transfer figure is `cu_elec = |q_vrefp| / (vdd * S)`, the "
        "charge magnitude divided by the supply voltage and the equivalent "
        f"switched-unit count. It spans {cu_min:.4f}–{cu_max:.4f} fF. "
        "The pinned continuous MiM model gives `C_u = 8.4050 fF` "
        "(4.3034 pF per side) at all nine points. Switch charge injection, "
        "overlap current and leakage are possible contributors. The total "
        "current integral alone cannot attribute the spread. The ratified "
        "`C_u ~= 8.66 fF` quotes the legacy drawn-area estimate (DR-019)."
    )
    if note:
        a(f"- **Note**: {note}")
    binding_corners = []
    for name, target, unit in (("vref_ratio", 1, ""), ("v_vrefn", 0, " V")):
        errors = [(r["corner_id"], abs(r[name] - target)) for r in rows]
        max_error = max(error for _, error in errors)
        tied = [f"`{cid}`" for cid, error in errors if error == max_error]
        locations = f"all {len(rows)} corners" if len(tied) == len(rows) else ", ".join(tied)
        binding_corners.append(
            f"`{name}` at {locations} (max deviation from {target}{unit} = {max_error:.6g}{unit})"
        )
    a("- **Binding corner**: " + ". ".join(binding_corners) + ".")
    if job_problems:
        a(f"- **Batch execution**: FAIL -- {'; '.join(job_problems)}.")
    a(
        f"- **Overall**: {'PASS' if overall_ok else 'FAIL'} for the stimulus, plate census and five-code "
        f"transfer checks only (envelope status "
        f"{report.get('status')!r}, {report.get('passed')}/{report.get('corner_count')} "
        "corners passed). V_REF, differential LSB and electrical sampling capacitance remain gaps."
    )
    a("")
    a("## `klt sim` run")
    a("")
    jobs = info.get("jobs") or []
    a(
        f"- backend resolved: {info.get('resolved_backend')}; "
        f"{len(jobs)} job(s); "
        + (f"job `{jobs[0]['job_id']}` state `{jobs[0]['state']}` exit "
           f"`{jobs[0]['exit_code']}` elapsed {jobs[0]['elapsed_seconds']}s; "
           if len(jobs) == 1 and jobs[0].get("job_id") else "")
        + f"runner klt {jobs[0].get('runner_klt_version') if jobs else '?'} / "
        f"client {jobs[0].get('client_klt_version') if jobs else '?'} "
        f"({jobs[0].get('runner_compatibility') if jobs else '?'})"
    )
    a(f"- worker ngspice: {worker_ng}; worker PDK: {worker_pdk}")
    a(f"- model library checked in every worker deck: `{pdk_raw['ngspice_lib']}`")
    a(
        f"- raw outputs: [report.json](../klt-sim/{raw_run_id}/report.json) "
        f"and [per-corner artifacts](../klt-sim/{raw_run_id}/out/)"
    )
    a("")
    a("## Per-corner results")
    a("")
    a("| corner-id | vref_ratio (status) | v_vrefn V (status) | LSB derived mV | max interval error % | cu_elec fF (500 ns charge transfer) | monotonic | polarity | min gap V |")
    a("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        a(
            f"| `{r['corner_id']}` | {r['vref_ratio']:.6g} ({r['vref_ratio_status']}) "
            f"| {r['v_vrefn']:.6g} ({r['v_vrefn_status']}) | {r['lsb_derived_mv']:.4f} "
            f"| {r['interval_error_pct']:.3f} | {r['cu_elec_ff']:.4f} "
            f"| {'YES' if r['monotonic'] else 'NO'} | {'YES' if r['correct_sign'] else 'NO'} "
            f"| {r['min_gap']:.6g} |"
        )
    a("")
    a("## Baseline-agreement probe (informational)")
    a("")
    if cmp_res.get("passed"):
        a(
            f"- compare_klt_envelope.py vs record `{BASELINE_RECORD}`: PASS "
            f"({cmp_res.get('pairs_compared', '?')} pairs, max |delta| "
            f"{cmp_res.get('max_abs_delta_v') or 0:.3g} V)"
        )
    else:
        a(
            f"- compare_klt_envelope.py vs record `{BASELINE_RECORD}`: FAIL "
            "under the pilot's |delta| <= 2e-5 V rule "
            f"({cmp_res.get('pairs_compared', '?')} pairs, max |delta| "
            f"{cmp_res.get('max_abs_delta_v') or float('nan'):.3g} V). That rule "
            "is the #811 comparison limit. The pilot (20261106-190301-7bdf8c4) "
            "recorded a 30 µV maximum at ff/27 °C/1.8 V using the baseline's "
            "0.5 ns step. This graded request uses 0.05 ns. Its worker PDK pin "
            f"is {worker_pdk.rpartition(' @ ')[2][:8]} (baseline "
            f"{_baseline_pdk_commit(BASELINE_RECORD)[:8]}). The comparisons do "
            "not isolate timestep, models, host or simulator build. The cause "
            "of the present discrepancy, including any timestep contribution, "
            "remains unresolved."
        )
    a("")
    lines.extend(evidence.environment_block(
        pdk_line=worker_pdk,
        ngspice_line=worker_ng,
        netlist_sha256=netlist_sha,
        extra={
            "klt (client)": str(
                (jobs[0] or {}).get("client_klt_version", "unknown") if jobs else "unknown"
            ),
        },
    ))
    a("")
    mode = f"--reanalyze {raw_run_id}" if replay else "--record"
    lines.extend(evidence.footer_lines(f"sim/cdac-array-transfer/run_klt_graded.py {mode}", supersedes))

    record_path = EXPERIMENT_DIR / "records" / f"{record_id}.md"
    snapshot = EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    # On a collision or write error, roll back only this invocation's files.
    with ExitStack() as rollback:
        with record_path.open("x") as record:
            rollback.callback(record_path.unlink)
            with snapshot.open("x") as netlist:
                rollback.callback(snapshot.unlink)
                netlist.write(FRAGMENT.read_text())
            record.write("\n".join(lines))
        if not replay:
            archive.parent.mkdir(parents=True, exist_ok=True)
            source.rename(archive)
        rollback.pop_all()
    return record_path, overall_ok, ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--reanalyze", metavar="RAW_RUN_ID",
                       help="mint a record from an archived graded batch without submitting a job")
    modes.add_argument("--record", action="store_true",
                    help="submit the graded request and mint the evidence record")
    ap.add_argument("--backend", default="batch", help="klt sim backend (default: batch)")
    ap.add_argument("--request", default=str(REQUEST),
                    help="full-grid records require the committed request-graded.json")
    ap.add_argument("--note", default="")
    ap.add_argument("--supersedes", default="")
    args = ap.parse_args(argv)

    if not (args.record or args.reanalyze):
        ap.print_usage()
        print("nothing to do: pass --record or --reanalyze RAW_RUN_ID (this runner has no --check-env; "
              "the submit itself fails loudly on a missing PDK or klt)")
        return 2

    request = Path(args.request).resolve()
    if request != REQUEST:
        print(f"REFUSING to mint full-grid evidence from {request}. "
              f"Use {REQUEST.name} for --record or klt sim for a debug request.")
        return 3
    try:
        request_sha256 = _graded_request_sha256()
    except ValueError as exc:
        print(f"REFUSING to submit {request}: {exc}")
        return 3
    record_id = evidence.new_record_id()
    raw_run_id = args.reanalyze or record_id
    archive = EXPERIMENT_DIR / "klt-sim" / raw_run_id
    try:
        if args.reanalyze:
            source = archive
            report, provenance = load_archived_report(raw_run_id, request_sha256)
            note = " ".join(filter(None, (provenance, args.note)))
        else:
            source = EXPERIMENT_DIR.parent / ".work" / EXPERIMENT_DIR.name / record_id
            if archive.exists():
                raise FileExistsError(f"batch archive already exists: {archive}")
            source.mkdir(parents=True, exist_ok=False)
            (source / "request-graded.json").write_bytes(request.read_bytes())
            report = run(args.backend, request, source)
            note = args.note
        record_path, ok, problem = write_record(
            report, source, record_id, request_sha256=request_sha256, raw_run_id=raw_run_id,
            replay=bool(args.reanalyze), note=note, supersedes=args.supersedes,
        )
    except (OSError, ValueError) as exc:
        print(f"REFUSING to mint {record_id}: {exc}")
        return 3
    if problem:
        print(f"REFUSING to mint {record_path}: {problem}")
        print(f"batch outputs for triage: {source}")
        return 3
    print(f"wrote {record_path}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
