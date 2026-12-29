#!/usr/bin/env python3
"""Replay the archived full-conversion PVT grid or decision-margin trace on batch."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from full_conversion_campaigns import common, dc_codes, decision_margin
from harness import corners, deck_replay, evidence, klt_sim, measure
from report.supersession import find_superseding_sibling

FAMILY = common.EXPERIMENT_DIR
GRID = "20261011-112119-188e94c"
TRACE = "20260912-011519-9aaf1ca"
WORKER_PDK = Path("$PDK_ROOT/sky130A")
OPEN_PDKS = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
CAPACITY_WAIT_S = 1800


@dataclass(frozen=True)
class Campaign:
    archive: str
    solver_profile: str
    unit_timeout_s: int


# The two lists fit the fleet's 3600 s serial ceiling, including 120 s for startup.
CAMPAIGNS = {
    GRID: Campaign("corners", "reltol-gear", 380),
    TRACE: Campaign("diagnostics", "ngspice-default", 850),
}


def require_head(target):
    if target not in CAMPAIGNS:
        raise ValueError(f"unsupported full-conversion target: {target}")
    record = FAMILY / "records" / f"{target}.md"
    successor = find_superseding_sibling(record)
    if successor:
        raise ValueError(f"{successor.name} already supersedes {target}")
    return record.read_text()


def archived_text(record, label, path):
    data = path.read_text()
    if evidence.record_field(record, label) != f"`{evidence.sha256_text(data)}`":
        raise ValueError(f"{path.name} differs from the predecessor's {label}")
    return data


def campaign_units(target):
    if target == GRID:
        ids = corners.ratified_corner_ids(common.NOMINAL_SUPPLY_V, common.SUPPLY_TOLERANCE,
                                          common.PROCESS_CORNERS, common.TEMPS_C)
        return [(cid, "", cid) for cid in ids]
    return [(f"decision-margin-{variant}-{cid}", variant, cid)
            for variant in ("as-committed", "unbalanced-control") for cid in ("tt_27c_1.80v", "tt_27c_1.62v")]


def make_inputs(target):
    record = require_head(target)
    dut = archived_text(record, "DUT netlist sha256", FAMILY / "netlist-snapshots" / f"{target}.spice")
    fragment = archived_text(record, "testbench fragment sha256", common.tb.FRAGMENT_PATH)
    units = campaign_units(target)
    log_dir = FAMILY / CAMPAIGNS[target].archive / target
    if {p.stem for p in log_dir.glob("*.log")} != {uid for uid, _, _ in units}:
        raise ValueError(f"{target}: requested units differ from the archived campaign")

    spec = CAMPAIGNS[target]
    solver_lines = common.solver_profile_deck_lines(spec.solver_profile)
    probes, probe_names = (decision_margin.decision_margin_measure_lines((2, 3, 4))
                           if target == TRACE else ([], []))
    names = common.tb.all_measure_names() + probe_names
    # Both predecessors used the five sim/spiceinit settings. Pin one solver thread
    # per deck as each worker handles several simultaneous whole-ADC transients.
    init = ["set num_threads=1", "set ngbehavior=hsa", "set skywaterpdk", "set ng_nomodcheck",
            "option noinit", "option klu"]
    files = {"spiceinit": "\n".join(init) + "\n"}
    decks = []
    for uid, variant, cid in units:
        baseline = measure.parse((log_dir / f"{uid}.log").read_text(), names, anchored=False)
        if measure.missing(baseline, names):
            raise ValueError(f"{uid}: incomplete predecessor measurements")
        netlist = decision_margin._strip_balance_dummies(dut) if variant == "unbalanced-control" else dut
        deck = common.render_deck(
            netlist, WORKER_PDK / "libs.tech/combined/sky130.lib.spice",
            WORKER_PDK / common.STDCELL_SPICE, *corners.parse_corner_id(cid), fragment, solver_lines, probes,
        )
        name = f"{uid}.cir"
        files[name] = f"* replay {target} {uid}\n" + deck
        decks.append({"id": uid, "deck": name, "inputs": [{"path": "spiceinit", "name": ".spiceinit"}],
                      "timeout_s": spec.unit_timeout_s})
    request = {"backend": "batch", "batch": {"capacity_wait_s": CAPACITY_WAIT_S},
               "models": {"pdk": "sky130A"}, "decks": decks}
    files["request.json"] = json.dumps(request, indent=2) + "\n"
    return files


def decode(target, log, names, variant, cid):
    readings = measure.parse(log, names, anchored=False)
    missing = measure.missing(readings, names)
    if missing:
        raise ValueError(f"{cid}: missing measurement {missing[0]}")
    _, _, vdd = corners.parse_corner_id(cid)
    if target == TRACE:
        return decision_margin.decode_margin(readings, cid, vdd, variant)
    return dict(common.decode(readings, vdd), corner_id=cid)


def read_results(target, files, report, out, version):
    expected = campaign_units(target)
    if report.get("engine") != "ngspice" or report.get("unit_count") != len(expected):
        raise ValueError("unexpected batch engine or unit count")
    units = {u["id"]: u for u in report["units"]}
    if len(report["units"]) != len(expected) or units.keys() != {uid for uid, _, _ in expected}:
        raise ValueError("batch report differs from the requested unit list")
    archive_dir = FAMILY / CAMPAIGNS[target].archive / target
    old, new, logs = {}, {}, {}
    for uid, variant, cid in expected:
        unit = units[uid]
        name = f"{uid}.cir"
        deck = files[name]
        if (unit.get("status") != "pass" or unit.get("exit_code") != 0
                or unit.get("timed_out") is not False or unit.get("missing_outputs")):
            raise ValueError(f"{uid}: incomplete deck execution")
        if unit.get("deck") != name or unit.get("deck_sha256") != evidence.sha256_text(deck):
            raise ValueError(f"{uid}: worker deck differs from the replay input")
        if unit.get("engine_version") != version.removeprefix("ngspice-"):
            raise ValueError(f"{uid}: unit ngspice version differs from the worker banner")
        input_hash = unit.get("input_sha256")
        if input_hash is not None and input_hash != {".spiceinit": evidence.sha256_text(files["spiceinit"])}:
            raise ValueError(f"{uid}: worker .spiceinit differs from the replay input")
        text = deck_replay.unit_log(unit, out, deck)
        if "Compatibility modes selected: hs a" not in text or "Using KLU as Direct Linear Solver" not in text:
            raise ValueError(f"{uid}: missing solver settings in the log")
        names = [line.split()[2] for line in deck.splitlines() if line.lower().startswith(".meas ")]
        key = f"{variant}@{cid}" if variant else cid
        old[key] = decode(target, (archive_dir / f"{uid}.log").read_text(), names, variant, cid)
        new[key] = decode(target, text, names, variant, cid)
        logs[f"{uid}.log"] = text
    return old, new, logs


def metrics(target, point):
    """Values and original grading rules for one conversion grid point or diagnostic arm."""
    if target == GRID:
        return {
            ("Inputs within one LSB", "inputs", "5/5"): point["n_code_ok"],
            ("Correct 12-period phase sequences", "conversions", "5/5"): point["n_phase_ok"],
            ("Worst absolute code error", "LSB", "≤ 1 LSB from ideal"): point["worst_error_lsb"],
            ("Least digital margin", "V", "Informational"): point["worst_margin_v"],
            ("Average core power", "µW", "Informational"): point["power_w"] * 1e6,
        }
    return {
        ("Decision/sign disagreements outside noise band", "trials", "Diagnostic"): len(
            decision_margin._decision_mismatches(point)),
        ("Trials inside 1.0148 mV noise band", "trials", "Excluded from disagreement count"): len(
            decision_margin._noise_band_trials(point)),
        ("Smallest correctly resolved input outside band", "LSB", "Diagnostic"):
            decision_margin._worst_correct_margin_lsb(point),
    }


def comparison_lines(target, record_id, old, new):
    lines = ["## Replay comparison", "",
             ("The grid grades each code against its ideal value and checks each phase sequence. "
              "Power and margin are informational." if target == GRID else
              "The comparison uses the original noise band. The trace has no inter-run tolerance."), "",
             f"| Unit | Metric | Units | Old `{target}` | New `{record_id}` | Delta | Campaign criterion |",
             "|---|---|---|---:|---:|---:|---|"]
    for uid in old:
        before, after = metrics(target, old[uid]), metrics(target, new[uid])
        for key, previous in before.items():
            current = after[key]
            metric, unit, rule = key
            old_cell = "n/a" if previous is None else f"{previous:.7g}"
            new_cell = "n/a" if current is None else f"{current:.7g}"
            delta = "n/a" if previous is None or current is None else f"{current - previous:+.7g}"
            lines.append(f"| `{uid}` | {metric} | {unit} | {old_cell} | {new_cell} | {delta} | {rule} |")
    return lines


def record_text(target, record_id, old, new, info, snapshot):
    previous = (FAMILY / "records" / f"{target}.md").read_text()
    job = info["jobs"][0]
    client, runner = klt_sim.job_klt_versions(job)
    folder = CAMPAIGNS[target].archive
    path = f"../{folder}/{record_id}"
    lines = [
        f"# Record {record_id}", "", f"- **Record ID**: {record_id}",
        f"- **Netlist provenance**: schematic snapshot from [the predecessor](../records/{target}.md).",
        ("- **Stimulus**: six 12-period conversions at 12 MHz. The first is discarded. "
         "The five measured inputs are −0.78, −0.25, 0, +0.25 and +0.78 times V_REF."),
    ]
    if target == GRID:
        points = list(new.values())
        binding = common.binding_point(points)
        n_ok = sum(point["all_ok"] for point in points)
        lines += [
            "- **Claim**: informational sample-rate and core-power evidence for the DRAFT rows.",
            f"- **Corner matrix run**: {evidence.record_field(previous, 'Corner matrix run')}",
            (f"- **Binding corner**: `{binding['corner_id']}`, worst absolute code error "
             f"{binding['worst_error_lsb']} LSB, least digital margin {binding['worst_margin_v']:.4f} V."),
            (f"- **Overall**: {'PASS' if n_ok == len(points) else 'FAIL'} "
             f"({n_ok}/{len(points)} corners meet the campaign's ±1 LSB and phase criteria)."),
            ("- **Measured value(s)**: the Power table gives the currents and average core power "
             "over conversion 3 at each corner."), "",
        ]
        lines.extend(dc_codes.result_lines(points, binding))
    else:
        lines += [
            ("- **Claim**: informational DR-009 decision-margin diagnostic at tt, 27 °C, "
             "1.80 V and 1.62 V. Each variant traces all ten bit trials in conversions 2, 3 and 4."),
            ("- **Variants**: the archived schematic and its unbalanced control, which removes "
             "the two comparator-output dummy instances `xdum_mux_n` and `xdum_xnor_n`."),
            f"- **Probe instants**: {evidence.record_field(previous, 'Probe instants')}",
            ("- **Overall**: INFORMATIONAL. The tables count decision/sign disagreements "
             "outside the predecessor’s 1.0148 mV noise band."), "",
        ]
        lines.extend(decision_margin.margin_table_lines(new))
    lines.extend(comparison_lines(target, record_id, old, new))
    lines += [
        "",
        (f"The predecessor used {evidence.record_field(previous, 'ngspice')} and "
         f"{evidence.record_field(previous, 'PDK')}. The replay resolves both libraries through "
         "the worker’s PDK_ROOT and stages the historical initialization settings plus one solver "
         "thread per deck. Each log reports hs a compatibility mode and KLU. "
         f"Batch job `{job['job_id']}`: [request]({path}/request.json), [report]({path}/report.json)."),
        "",
    ]
    lines.extend(evidence.environment_block(
        info["worker_pdk"], info["worker_ngspice"], evidence.sha256_text(snapshot), extra={
            "Worker binary SHA-256 (environment.engine_build.binary_sha256)": info["worker_ngspice_binary_sha256"],
            "klt client / runner": f"{client} / {runner}",
            "testbench fragment sha256": evidence.record_field(previous, "testbench fragment sha256"),
            "simulator options": common.solver_settings_text(CAMPAIGNS[target].solver_profile),
        },
    ))
    lines.append("")
    lines.extend(evidence.footer_lines("sim/full-conversion-transient/replay_conversion.py", target))
    return "\n".join(lines)


def publish(target, work, files, report):
    """Validate the whole campaign before installing any evidence or moving LATEST."""
    if files != make_inputs(target):
        raise ValueError("replay inputs differ from the archived campaign")
    info = deck_replay.worker_info(report, WORKER_PDK.name, OPEN_PDKS)
    old, new, logs = read_results(target, files, report, work / "out", info["worker_ngspice"])
    snapshot = archived_text(require_head(target), "DUT netlist sha256",
                             FAMILY / "netlist-snapshots" / f"{target}.spice")
    record_id = evidence.new_record_id()
    record = record_text(target, record_id, old, new, info, snapshot)
    records = FAMILY / "records"
    folder = CAMPAIGNS[target].archive
    archive = FAMILY / folder / record_id
    dest = records / f"{record_id}.md"
    with tempfile.TemporaryDirectory(dir=FAMILY) as scratch:
        stage = Path(scratch)
        data = stage / "archive"
        data.mkdir()
        for name, content in (files | logs).items():
            (data / name).write_text(content)
        (data / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        (stage / "snapshot.spice").write_text(snapshot)
        (stage / "record.md").write_text(record)
        if target == GRID:
            (stage / "records").mkdir()
            latest = evidence.write_latest_pointer(stage, record_id)
        with evidence.directory_lock(records), contextlib.ExitStack() as rollback:
            require_head(target)
            if archive.exists():
                raise FileExistsError(archive)
            data.rename(archive)
            rollback.callback(shutil.rmtree, archive)
            for src, path in ((stage / "snapshot.spice", FAMILY / "netlist-snapshots" / f"{record_id}.spice"),
                              (stage / "record.md", dest)):
                os.link(src, path)
                rollback.callback(path.unlink)
            if target == GRID:
                latest.replace(records / "LATEST")
            rollback.pop_all()
    print(f"{dest}\n{evidence.record_field(record, 'Overall')}")
    return dest


def run(target, work_dir, capacity_wait_s, prepare_only=False):
    if not math.isfinite(capacity_wait_s) or capacity_wait_s < 600:
        raise ValueError("the batch capacity wait must be at least 600 seconds")
    work = (work_dir / target).resolve()
    if work.is_relative_to(FAMILY):
        raise ValueError("choose a working directory outside the experiment")
    files = make_inputs(target)
    work.mkdir(parents=True, exist_ok=True)
    with evidence.directory_lock(work):
        klt_sim.write_inputs(work, files)
        if prepare_only:
            print(work / "request.json")
            return
        report = klt_sim.submit(work / "request.json", work / "out", backend="batch",
                                capacity_wait_s=capacity_wait_s, label=target)
        print(f"{target}: job {klt_sim.run_info(report)['job_id']}, report {work / 'report.json'}", flush=True)
        publish(target, work, files, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supersedes", choices=tuple(CAMPAIGNS), required=True)
    parser.add_argument("--work-dir", type=Path, required=True, help="parent of the per-target working directory")
    parser.add_argument("--capacity-wait-s", type=float, default=CAPACITY_WAIT_S)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    try:
        run(args.supersedes, args.work_dir, args.capacity_wait_s, args.prepare_only)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"{args.supersedes}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
