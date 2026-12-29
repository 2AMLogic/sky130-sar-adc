#!/usr/bin/env python3
"""Replay an archived five-code CDAC transfer grid on the batch fleet (#811)."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import compare_klt_envelope as pilot
import run_transfer as transfer
from harness import corners, evidence, klt_sim, measure
from harness.evidence import directory_lock
from report.supersession import find_superseding_sibling

FAMILY = transfer.EXPERIMENT_DIR
SPOT = "20260821-062504-433a294"
RATIFIED = "20261001-120402-d24f700"
TARGET_PDK = "sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
WRITER = "sim/cdac-array-transfer/replay_transfer.py"


def require_head(target):
    if target not in (SPOT, RATIFIED):
        raise ValueError(f"unsupported five-code PVT record: {target}")
    record = FAMILY / "records" / f"{target}.md"
    successor = find_superseding_sibling(record)
    if successor:
        raise ValueError(f"{successor.name} already supersedes {target}")
    return record


def replay_inputs(target):
    record = require_head(target)
    fragment = FAMILY / "netlist-snapshots" / f"{target}.spice"
    digest = evidence.sha256_file(fragment)
    if f"- DUT netlist sha256: `{digest}`" not in record.read_text().splitlines():
        raise ValueError(f"{target}: archived DUT differs from the record's SHA-256")

    baseline = pilot.load_baseline(target, FAMILY)
    expected = corners.ratified_corner_ids(transfer.NOMINAL_SUPPLY_V, transfer.SUPPLY_TOLERANCE,
                                           transfer.PROCESS_CORNERS, transfer.TEMPS_C)
    if set(baseline) != set(expected) or any(set(row) != set(pilot.NAMES) for row in baseline.values()):
        raise ValueError(f"{target}: incomplete predecessor grid or measurements")

    # Both archived control blocks ran "tran 0.5n 500n" and read both plates
    # at 500 ns. Keep that contract independent of future changes to the pilot.
    measurements = [
        {"name": f"vtop_{side}_{code}", "unit": "V",
         "spice": f".meas tran vtop_{side}_{code} FIND v(top_{code}{side}) AT=500n"}
        for code in (0, 128, 256, 384, 511) for side in "pn"
    ]
    request = klt_sim.build_oat_request(
        "tb_body.spice", sorted(baseline), "vdd_val", supply_axis="params", backend="batch",
        analysis={"kind": "tran", "args": "0.5n 500n"}, measurements=measurements, timeout_s=180,
    )
    # The effective sim/spiceinit settings at both original campaign commits.
    request["options"]["ngspice_init"] = [
        "set ngbehavior=hsa", "set skywaterpdk", "set ng_nomodcheck", "option noinit", "option klu",
    ]
    body = ".param vdd_val = 1.8\n" + fragment.read_text()
    return fragment, {cid: baseline[cid] for cid in expected}, request, body


def worker_info(report, request, body):
    info = klt_sim.run_info(report)
    if info["resolved_backend"] != "batch" or info["sharded"] or not info["job_id"]:
        raise ValueError("expected a single batch job with a job ID")
    job = info["jobs"][0]
    if job["state"] != "done" or str(job["exit_code"]) != "0" or report.get("status") != "pass" or report.get("error"):
        raise ValueError(f"batch job or measurement incomplete ({job['state']}, exit {job['exit_code']})")
    for name in ("client_klt_version", "runner_klt_version"):
        if not isinstance(job[name], str) or job[name].strip().lower() in ("", "unknown", "none"):
            raise ValueError(f"missing {name}")
    remote = info["remote"]
    waited = (remote.get("capacity_wait") or {}).get("requested_s")
    if not klt_sim.finite(waited) or waited < 600:
        raise ValueError("missing batch capacity wait of at least 600 seconds")
    worker = remote["worker_environment"]
    if info["worker_pdk"] != TARGET_PDK or worker["pdk"].get("stamp_scope") != "executed":
        raise ValueError(f"expected executing PDK {TARGET_PDK}, got {info['worker_pdk']}")
    build = report["environment"].get("engine_build") or {}
    digest = info["worker_ngspice_binary_sha256"]
    if not digest or digest != worker["simulator"].get("binary_sha256"):
        raise ValueError("missing or inconsistent executing worker binary SHA-256")
    version = info["worker_ngspice"]
    floor = json.loads((transfer.SIM_DIR / "toolchain.json").read_text())["ngspice_min_major"]
    if (not re.fullmatch(r"ngspice-\d+", version or "")
            or int(version.split("-")[1]) < floor
            or klt_sim.ngspice_from_banner(build.get("version_banner") or "") != version):
        raise ValueError("missing, unsupported or inconsistent executing ngspice version")

    body_hash = evidence.sha256_text(body)
    if (report["provenance"]["input"].get("content_hash") != f"sha256:{body_hash}"
            or [entry.get("sha256") for entry in remote.get("runner_netlist_closure") or []] != [body_hash]):
        raise ValueError("reported input or worker netlist closure differs from submitted DUT body")
    init = (worker.get("ngspice_init") or {}).get("lines") or []
    if not isinstance(init, list) or any(line not in init for line in request["options"]["ngspice_init"]):
        raise ValueError("worker did not apply the archived solver settings")
    return info


def check_deck(deck, request, coords, body_names=None):
    """Check the executed cards and return the deck with portable input paths."""
    process, temp, supply = coords
    contents = deck.read_text().splitlines(keepends=True)
    cards = [i for i, line in enumerate(contents) if line.strip() and not line.lstrip().startswith("*")]
    lines = [contents[i] for i in cards]
    if len(lines) < 3:
        raise ValueError(f"{deck.name}: incomplete worker deck")
    lib, include = (shlex.split(line) for line in lines[:2])
    temperature = lines[2].split()
    model = request["models"]
    library = f"/{model['pdk']}/{model['lib']}"
    if (len(lib) != 3 or lib[0].lower() != ".lib" or lib[2] != process
            or not lib[1].endswith(library)):
        raise ValueError(f"{deck.name}: expected one .lib selecting {library} {process}")
    if (len(include) != 2 or include[0].lower() != ".include"
            or Path(include[1]).name not in (body_names or (request["netlist"],))
            or len(temperature) != 2 or temperature[0].lower() != ".temp" or float(temperature[1]) != temp):
        raise ValueError(f"{deck.name}: wrong DUT body or temperature")

    expected = [m["spice"] for m in request["measurements"]] + [
        ".control", f"alterparam vdd_val={supply:g}", "reset", "save all",
        f"tran {request['analysis']['args']}", "quit", ".endc", ".end",
    ]
    if [" ".join(line.lower().split()) for line in lines[3:]] != [s.lower() for s in expected]:
        raise ValueError(f"{deck.name}: worker deck differs from the requested {coords} transient")
    contents[cards[0]] = f'.lib "<pdk-root>{library}" {process}\n'
    contents[cards[1]] = f'.include "<staged-input>/{Path(include[1]).name}"\n'
    return "".join(contents)


def read_points(report, out, baseline, request, archive):
    """Require the original coordinate tuples and all ten worker log measurements."""
    points = {}
    remaining = {corners.parse_corner_id(cid) for cid in baseline}
    (archive / "decks").mkdir()
    for row in klt_sim.report_corners(report):
        params = row["params"]
        coords = (row["process"], row["temperature_c"], params["vdd_val"])
        if coords not in remaining or set(params) != {"vdd_val"} or row.get("supply_v") or row.get("monte_carlo"):
            raise ValueError(f"duplicate or unexpected PVT point: {coords}")
        remaining.remove(coords)
        cid = corners.corner_id(*coords)
        readings = row["measurements"]
        klt_sim.require_corner_engine_success(row)
        if (row.get("status") != "pass"
                or sorted(m["name"] for m in readings) != sorted(pilot.NAMES)
                or any(m.get("unit") != "V" or m.get("status") != "pass"
                       or not klt_sim.finite(m.get("value")) for m in readings)):
            raise ValueError(f"{cid}: incomplete or invalid measurements")
        files = klt_sim.require_unit_artifacts(row, out, ("deck", "log"), cid)
        check_deck(files["deck"], request, coords)
        log_text = files["log"].read_text()
        if measure.parse(log_text, pilot.NAMES) != klt_sim.corner_measurements(row):
            raise ValueError(f"{cid}: raw log and report measurements disagree")
        points[cid] = transfer.transfer_point(*coords, log_text)
        shutil.copyfile(files["log"], archive / f"{cid}.log")
        shutil.copyfile(files["deck"], archive / "decks" / f"{cid}.cir")
    if remaining:
        raise ValueError(f"missing PVT points: {sorted(remaining)}")
    return [points[cid] for cid in baseline]


def campaign_metric(target, values):
    """The quantity used in the original spot check or ratified-grid verdict."""
    extremes = []
    for cid, row in values.items():
        _, _, supply = corners.parse_corner_id(cid)
        levels = [row[f"vtop_p_{c}"] - row[f"vtop_n_{c}"] for c in transfer.CODES]
        if target == SPOT:
            errors = [1000 * abs(v - transfer.ideal_vdiff(c, supply)) for c, v in zip(transfer.CODES, levels)]
            extremes.append(max(errors))
        else:
            extremes.append(min(b - a for a, b in zip(levels, levels[1:])))
    return max(extremes) if target == SPOT else min(extremes)


def comparison_lines(target, record_id, comparison, baseline, report):
    observed = pilot.envelope_values(report)
    cid, name = comparison["max_at"].split("/")
    before = baseline[cid][name]
    after = observed[cid][name]
    old_metric = campaign_metric(target, baseline)
    new_metric = campaign_metric(target, observed)
    if target == SPOT:
        metric, units, rule = "Maximum absolute differential error", "mV", "Informational"
    else:
        metric, units, rule = "Smallest adjacent-code gap", "V", "> 0 at every corner"
    return [
        "## Replay comparison",
        "",
        (f"All {comparison['pairs_compared']} top-plate voltages were compared with the predecessor logs. "
         "The pilot's 20 µV limit applies to individual readings."),
        "",
        f"| Metric | Unit | Old `{target}` | New `{record_id}` | Delta | Comparison rule |",
        "|---|---|---:|---:|---:|---|",
        f"| {metric} | {units} | {old_metric:.6g} | {new_metric:.6g} | {new_metric - old_metric:+.6g} | {rule} |",
        (f"| Largest change at `{cid}/{name}` | V | {before:.6g} | {after:.6g} | "
         f"{after - before:+.6g} | Absolute delta ≤ {comparison['tolerance_v']:g} V |"),
        "",
        (f"Pilot comparison: {'PASS' if comparison['passed'] else 'FAIL'}. "
         f"[Pair comparison](../corners/{record_id}/compare.json)."),
        "",
    ]


def publish(target, record_id, stage):
    """Publish the complete archive first and the record last, without forking a chain."""
    with directory_lock(FAMILY / "records"), contextlib.ExitStack() as rollback:
        require_head(target)
        archive = FAMILY / "corners" / record_id
        if archive.exists():
            raise FileExistsError(archive)
        (stage / "archive").rename(archive)
        rollback.callback(shutil.rmtree, archive)
        for source, dest in ((stage / "fragment.spice", FAMILY / "netlist-snapshots" / f"{record_id}.spice"),
                             (stage / "record.md", FAMILY / "records" / f"{record_id}.md")):
            os.link(source, dest)
            rollback.callback(dest.unlink)
        rollback.pop_all()


def run(target, work, capacity_wait_s, prepare_only=False):
    if not math.isfinite(capacity_wait_s) or capacity_wait_s < 600:
        raise ValueError("capacity wait must be at least 600 seconds")
    fragment, baseline, request, body = replay_inputs(target)
    work = work.resolve()
    if any(work.is_relative_to(FAMILY / name) for name in ("records", "corners", "netlist-snapshots", "mc-draws",
                                                           "yield-reports", "diagnostics", "klt-sim")):
        raise ValueError("use a working directory outside the evidence archive")
    work.mkdir(parents=True, exist_ok=True)
    with directory_lock(work):
        inputs = {request["netlist"]: body, "request.json": json.dumps(request, indent=2) + "\n"}
        if any(work.iterdir()) and any(not (work / name).is_file() or (work / name).read_text() != data
                                       for name, data in inputs.items()):
            raise ValueError("work directory already contains other inputs; use a fresh directory")
        klt_sim.write_inputs(work, inputs)
        if prepare_only:
            print(work / "request.json")
            return 0
        report = klt_sim.submit(work / "request.json", work / "out", backend="batch",
                                capacity_wait_s=capacity_wait_s, label=target)
        info = klt_sim.run_info(report)
        print(f"{target}: batch job {info['job_id'] or '(unreported)'}, report {work / 'report.json'}", flush=True)
        ok, comparison = record_replay(target, work, fragment, request, body, baseline, report)
        if not comparison["passed"]:
            print("Pilot tolerance exceeded. File and link the comparison findings from compare.json.", file=sys.stderr)
        return 0 if ok and comparison["passed"] else 1


def record_replay(target, work, fragment, request, body, baseline, report):
    info = worker_info(report, request, body)
    record_id = evidence.new_record_id()
    job = info["jobs"][0]
    # Capture the checkout before creating any staging files in it.
    environment = evidence.environment_block(
        info["worker_pdk"], info["worker_ngspice"], evidence.sha256_file(fragment), extra={
            "Batch job": f"`{job['job_id']}`",
            "Worker binary SHA-256 (environment.engine_build.binary_sha256)": info["worker_ngspice_binary_sha256"],
            "klt client / runner": f"{job['client_klt_version']} / {job['runner_klt_version']}",
            "Worker .spiceinit": ", ".join(f"`{s}`" for s in info["remote"]["worker_environment"]["ngspice_init"]["lines"]),
        },
    )
    with tempfile.TemporaryDirectory(dir=FAMILY, prefix=".transfer-replay-") as tmp:
        stage = Path(tmp)
        archive = stage / "archive"
        archive.mkdir()
        points = read_points(report, work / "out", baseline, request, archive)
        comparison = pilot.compare(report, baseline)
        for filename in (request["netlist"], "request.json", "report.json"):
            shutil.copyfile(work / filename, archive / filename)
        (archive / "compare.json").write_text(json.dumps(comparison, indent=2) + "\n")
        snapshot = stage / "fragment.spice"
        shutil.copyfile(fragment, snapshot)
        if ".param vdd_val = 1.8\n" + snapshot.read_text() != body:
            raise ValueError("archived DUT changed during submission")
        note = (f"Replay of `{target}` from its frozen fragment. The predecessor used local ngspice-46 "
                "and open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b. The batch wrapper selects "
                "the same library section and temperature, sets vdd_val with alterparam/reset, and "
                "runs the same 0.5 ns step to 500 ns with ten FIND measurements at 500 ns. "
                f"[Request](../corners/{record_id}/request.json) · [worker report](../corners/{record_id}/report.json).")
        render = transfer.ratified_lines if target == RATIFIED else transfer.spot_check_lines
        lines, ok = render(record_id, points, fragment, note)
        lines.extend(comparison_lines(target, record_id, comparison, baseline, report))
        lines.extend(environment)
        lines.append("")
        lines.extend(evidence.footer_lines(WRITER, target))
        (stage / "record.md").write_text("\n".join(lines))
        publish(target, record_id, stage)
    print(FAMILY / "records" / f"{record_id}.md")
    return ok, comparison


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--supersedes", required=True, choices=(SPOT, RATIFIED))
    ap.add_argument("--work-dir", type=Path, required=True, help="dedicated directory for request, report and worker artifacts")
    ap.add_argument("--capacity-wait-s", type=float, default=1800)
    ap.add_argument("--prepare-only", action="store_true", help="stage the request without submitting or writing a record")
    args = ap.parse_args()
    try:
        return run(args.supersedes, args.work_dir, args.capacity_wait_s, args.prepare_only)
    except (klt_sim.SubmitError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"{args.supersedes}: {exc} (working files: {args.work_dir})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
