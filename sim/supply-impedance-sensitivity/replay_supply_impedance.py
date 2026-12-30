#!/usr/bin/env python3
"""Replay an archived supply-impedance corner campaign on the batch fleet (#811).

    python3 sim/supply-impedance-sensitivity/replay_supply_impedance.py \
        --supersedes 20260926-012944-a966fdf --work-dir /tmp/supply-replay

The submitted decks are the predecessor's committed `corners/<record>/*.cir`,
with only the two PDK library roots redirected to the worker's `$PDK_ROOT` and
a replay title line prepended. The units go to the fleet as a few `klt sim`
deck-list jobs, each holding up to three corner points. `records/LATEST` is not moved: it names a run of a later netlist.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from supply_impedance_campaigns import common
from supply_impedance_campaigns.arm_comparison import findings_lines
from harness import corners, deck_replay, evidence, klt_sim, measure
from report.supersession import find_superseding_sibling

fc = common.fc
FAMILY = common.EXPERIMENT_DIR
RUNNER = "sim/supply-impedance-sensitivity/replay_supply_impedance.py"
GRID = "20260926-050045-8e62675"
PAIR = "20260926-012944-a966fdf"
TARGETS = (GRID, PAIR)
OPEN_PDKS = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
CAPACITY_WAIT_S = 3600
#: A job's units run concurrently (one per physical core), so the job bound is
#: stated directly instead of the fully-serial sum of the unit budgets.
JOB_TIMEOUT_S = 3600
UNIT_TIMEOUT_S = 3000
CORNERS_PER_JOB = 3
HISTORICAL_LIB = re.compile(r"^(\.(?:lib|include)) \S+?/sky130A/", re.MULTILINE)
# The five sim/spiceinit settings the predecessors ran under, plus one solver
# thread per deck because a worker runs several transients at once.
SPICEINIT = "\n".join([
    "set num_threads=1", "set ngbehavior=hsa", "set skywaterpdk", "set ng_nomodcheck",
    "option noinit", "option klu",
]) + "\n"


def require_head(target: str) -> str:
    if target not in TARGETS:
        raise ValueError(f"unsupported supply-impedance target: {target}")
    record = FAMILY / "records" / f"{target}.md"
    successor = find_superseding_sibling(record)
    if successor:
        raise ValueError(f"{successor.name} already supersedes {target}")
    return record.read_text()


def campaign_units(target: str) -> list[tuple[str, str]]:
    """`(arm, corner-id)` in the predecessor's own order."""
    if target == GRID:
        arms = [arm.name for arm in common.ARMS]
        cids = [corners.corner_id(*point) for point in common.full_ratified_grid()]
    else:
        arms = ["ideal", "package"]
        cids = ["ss_27c_1.80v", "tt_27c_1.80v"]
    return [(arm, cid) for arm in arms for cid in cids]


def campaign_jobs(target: str) -> dict[str, list[tuple[str, str]]]:
    """Units of each batch job, keyed by job name."""
    units = campaign_units(target)
    cids = list(dict.fromkeys(cid for _arm, cid in units))
    jobs: dict[str, list[tuple[str, str]]] = {}
    for arm, cid in units:
        jobs.setdefault(f"job{cids.index(cid) // CORNERS_PER_JOB + 1}", []).append((arm, cid))
    return jobs


def unit_id(arm: str, cid: str) -> str:
    return f"{arm}__{cid}"


def snapshot_text(target: str) -> str:
    record = require_head(target)
    text = (FAMILY / "netlist-snapshots" / f"{target}.spice").read_text()
    if evidence.record_field(record, "DUT netlist sha256") != f"`{evidence.sha256_text(text)}`":
        raise ValueError(f"{target}: netlist snapshot differs from the record's digest")
    return text


def make_inputs(target: str) -> dict[str, dict[str, str]]:
    """Input files of each job, keyed by job name."""
    body = common.patch_dut_ground(snapshot_text(target))[0]
    archive = FAMILY / "corners" / target
    units = campaign_units(target)
    ids = {unit_id(*u) for u in units}
    for suffix in ("cir", "log"):
        if {p.stem for p in archive.glob(f"*.{suffix}")} != ids:
            raise ValueError(f"{target}: requested units differ from the archived .{suffix} set")

    jobs: dict[str, dict[str, str]] = {}
    for job, (arm, cid) in ((job, u) for job, members in campaign_jobs(target).items() for u in members):
        uid = unit_id(arm, cid)
        archived = (archive / f"{uid}.cir").read_text()
        if body not in archived:
            raise ValueError(f"{uid}: archived deck does not contain the recorded DUT")
        deck, hits = HISTORICAL_LIB.subn(r"\1 $PDK_ROOT/sky130A/", archived)
        if hits != 2:
            raise ValueError(f"{uid}: expected two PDK library cards, found {hits}")
        files = jobs.setdefault(job, {"spiceinit": SPICEINIT})
        files[f"{uid}.cir"] = f"* replay {target} {uid}\n" + deck
    for files in jobs.values():
        request = {
            "backend": "batch",
            "batch": {"capacity_wait_s": CAPACITY_WAIT_S, "job_timeout_s": JOB_TIMEOUT_S},
            "models": {"pdk": "sky130A"},
            "decks": [
                {"id": name[:-4], "deck": name,
                 "inputs": [{"path": "spiceinit", "name": ".spiceinit"}],
                 "timeout_s": UNIT_TIMEOUT_S}
                for name in files if name.endswith(".cir")
            ],
        }
        files["request.json"] = json.dumps(request, indent=2) + "\n"
    return jobs


def decode(log: str, deck: str, arm: str, cid: str) -> dict:
    """The point dict `common.run_point()` builds, from one ngspice log."""
    names = [line.split()[2] for line in deck.splitlines() if line.lower().startswith(".meas ")]
    parsed = measure.parse(log, names, anchored=False)
    missing = measure.missing(parsed, names)
    if missing:
        raise ValueError(f"{unit_id(arm, cid)}: missing measurement {missing[0]}")
    supply_v = corners.parse_corner_id(cid)[2]
    point = fc.decode(parsed, supply_v)
    point.update(
        arm=arm, corner_id=cid, point_id=f"{arm}@{cid}", supply_v=supply_v, missing=missing,
        extras={name: parsed[name] for name in names
                if name not in common.tb.all_measure_names()},
    )
    return point


def read_job(target: str, job: str, files: dict, report: dict, out: Path, version: str):
    """`(old points, new points, logs)` of one job, or raise."""
    members = campaign_jobs(target)[job]
    expected = {unit_id(*u) for u in members}
    units = {u["id"]: u for u in report.get("units", [])}
    if (report.get("engine") != "ngspice" or report.get("unit_count") != len(expected)
            or len(report["units"]) != len(expected) or units.keys() != expected):
        raise ValueError(f"{job}: batch report differs from the requested unit list")
    old, new, logs = [], [], {}
    for arm, cid in members:
        uid = unit_id(arm, cid)
        unit, name = units[uid], f"{uid}.cir"
        deck = files[name]
        if (unit.get("status") != "pass" or unit.get("exit_code") != 0
                or unit.get("timed_out") is not False or unit.get("missing_outputs")):
            raise ValueError(f"{uid}: incomplete deck execution")
        if unit.get("deck") != name or unit.get("deck_sha256") != evidence.sha256_text(deck):
            raise ValueError(f"{uid}: worker deck differs from the replay input")
        if unit.get("engine_version") != version.removeprefix("ngspice-"):
            raise ValueError(f"{uid}: unit ngspice version differs from the worker banner")
        digests = unit.get("input_sha256")
        if digests is not None and digests != {".spiceinit": evidence.sha256_text(files["spiceinit"])}:
            raise ValueError(f"{uid}: worker .spiceinit differs from the replay input")
        text = deck_replay.unit_log(unit, out, deck)
        if "Compatibility modes selected: hs a" not in text or "Using KLU as Direct Linear Solver" not in text:
            raise ValueError(f"{uid}: missing solver settings in the log")
        previous = (FAMILY / "corners" / target / f"{uid}.log").read_text()
        old.append(decode(previous, deck, arm, cid))
        new.append(decode(text, deck, arm, cid))
        logs[f"{uid}.log"] = text
    return old, new, logs


def metrics(point: dict) -> dict:
    """`(metric, unit) -> value` for the old-vs-new comparison."""
    out = {}
    for cv in point["conversions"]:
        label = f"Code at {cv['fraction']:+.2f}·V_REF"
        if cv["fraction"] == 0:
            label += f" (MSB boundary observation, {common.DR018})"
        out[(label, "code")] = cv["code"]
    for probe, _node, _label in common.RAIL_PROBES:
        value = point["extras"].get(f"{probe}_pp")
        out[(f"{probe} peak-to-peak", "mV")] = None if value is None else value * 1e3
    power = point["power_w"]
    out[("Average total power", "µW")] = None if power is None else power * 1e6
    for name, _expr in common.CLK_MARGIN_PROBES:
        if name in point["extras"]:
            out[(f"{name}", "mV")] = point["extras"][name] * 1e3
    return out


def comparison(old: list[dict], new: list[dict]) -> tuple[list[tuple], list[str]]:
    """Every `(unit, metric, units, old, new, delta)` row, and a per-metric summary."""
    rows = []
    for before, after in zip(old, new, strict=True):
        current = metrics(after)
        for (metric, units), was in metrics(before).items():
            now = current[(metric, units)]
            delta = None if was is None or now is None else now - was
            rows.append((after["point_id"], metric, units, was, now, delta))
    summary = ["| Metric | Units | Points | Points with a changed value | Largest absolute delta | At | Old | New |",
               "|---|---|---:|---:|---:|---|---:|---:|"]
    for metric, units in dict.fromkeys((r[1], r[2]) for r in rows):
        group = [r for r in rows if (r[1], r[2]) == (metric, units) and r[5] is not None]
        if not group:
            continue
        worst = max(group, key=lambda r: abs(r[5]))
        changed = sum(abs(r[5]) > 0 for r in group)
        where = f"`{worst[0]}`" if changed else "—"
        summary.append(
            f"| {metric} | {units} | {len(group)} | {changed} | {abs(worst[5]):.4g} | {where} | "
            + (f"{worst[3]:.7g} | {worst[4]:.7g} |" if changed else "— | — |"))
    return rows, summary


def point_tables(points: list[dict]) -> list[str]:
    controls = {p["corner_id"]: p for p in points if p["arm"] == common.CONTROL_ARM}
    fractions = common.tb.INPUT_FRACTIONS
    lines = ["## Captured code per arm", "",
             "| corner-id | arm | " + " | ".join(
                 f"`{f:+.2f}*V_REF` (ideal {common.tb.ideal_code(f)})" for f in fractions)
             + " | worst \\|delta code\\| vs `ideal` at ±0.25·V_REF |",
             "|---" * (len(fractions) + 3) + "|"]
    for p in points:
        control = controls[p["corner_id"]]
        deltas = common.code_delta(p, control)
        cells = [
            str(cv["code"]) + ("" if p is control or deltas[cv["conversion"]] is None
                               else f" ({deltas[cv['conversion']]:+d})")
            for cv in p["conversions"]]
        worst = "-- (control)" if p is control else common.worst_mid_scale_delta(p, control)
        lines.append(f"| `{p['corner_id']}` | `{p['arm']}` | " + " | ".join(cells) + f" | {worst} |")
    lines += ["", common.CODE_COMPARISON_NOTE, "",
              "## Die-side rail excursion and average current", "",
              "| corner-id | arm | gnd_die pp (mV) | vgnd_die pp (mV) | vdd_die pp (mV) | "
              "vpwr_die pp (mV) | I(VDD) (uA) | I(VPWR) (uA) | I(GND) (uA) | I(VREFP) (uA) | "
              "I(VCM) (uA) | total power (uW) |",
              "|---" * 12 + "|"]
    for p in points:
        rails = " | ".join(common._mv(p["extras"].get(f"{n}_pp")) for n, _d, _l in common.RAIL_PROBES)
        lines.append(f"| `{p['corner_id']}` | `{p['arm']}` | {rails} | {common._avg_current_cells(p)}")
    return lines


def record_text(target: str, record_id: str, old: list, new: list, jobs: dict, snapshot: str) -> str:
    previous = (FAMILY / "records" / f"{target}.md").read_text()
    arms = list(dict.fromkeys(p["arm"] for p in new))
    cids = list(dict.fromkeys(p["corner_id"] for p in new))
    controls = {p["corner_id"]: p for p in new if p["arm"] == common.CONTROL_ARM}
    path = f"../corners/{record_id}"
    rows, summary = comparison(old, new)
    code_changes = [r for r in rows if r[2] == "code" and r[5]]
    infos = list(jobs.values())
    first = infos[0]
    versions = {klt_sim.job_klt_versions(i["jobs"][0]) for i in infos}
    lines = [
        f"# Record {record_id}", "", f"- **Record ID**: {record_id}",
        f"- **Claim**: {evidence.record_field(previous, 'Claim')}",
        f"- **Netlist provenance**: schematic snapshot and testbench transformations of "
        f"[the predecessor](../records/{target}.md), replayed from its committed decks.",
        f"- **Corner matrix run**: {evidence.record_field(previous, 'Corner matrix run')}",
        f"- **Arms**: {evidence.record_field(previous, 'Arms')}",
        f"- **Stimulus**: {evidence.record_field(previous, 'Stimulus')}",
        f"- **Overall**: INFORMATIONAL. {len(new)}/{len(new)} transients completed with every "
        f"measurement present. {len(code_changes)} of {sum(r[2] == 'code' for r in rows)} captured "
        "codes differ from the predecessor.", "",
        "## Arms and package assumption", "",
        *common.arm_table_lines([common.ARMS_BY_NAME[name] for name in arms]), "",
        "The series R and L and the lumped substrate resistors are the DR-015 assumptions the "
        "predecessor states, not measurements of a package or substrate.", "",
        *point_tables(new), "",
        "## Findings", "", *findings_lines(new, controls, arms, cids), "",
        "## Replay comparison", "",
        f"Old is `{target}`, re-read from its committed logs; new is `{record_id}`. The campaign "
        "is informational and declares no tolerance, so no delta is graded.", "",
        *summary, "",
    ]
    if code_changes:
        lines += ["### Changed codes", "",
                  f"| Point | Input | Old `{target}` | New `{record_id}` | Delta (LSB) | Campaign tolerance |",
                  "|---|---|---:|---:|---:|---|"]
        lines += [f"| `{r[0]}` | {r[1].removeprefix('Code at ')} | {r[3]} | {r[4]} | {r[5]:+d} | none (informational) |"
                  for r in code_changes]
        lines.append("")
    lines += [
        "## Differences from the predecessor", "",
        f"- PDK: {evidence.record_field(previous, 'PDK')} → {first['worker_pdk']}.",
        f"- ngspice: {evidence.record_field(previous, 'ngspice')} → {first['worker_ngspice']}, on batch workers.",
        "- Each deck is the committed one with the two PDK library roots redirected to the "
        "worker's `$PDK_ROOT` and a replay title line prepended.",
        "- `.spiceinit` carries the five `sim/spiceinit` settings plus `num_threads=1`.",
        "- Because PDK, simulator build and thread count changed together, a delta is not "
        "attributable to any one of them.",
        "- `records/LATEST` is not moved: it names a run of a later netlist.", "",
        "## Batch jobs", "",
        "| corner-ids | job | instance | request | report |", "|---|---|---|---|---|",
    ]
    for name, info in jobs.items():
        job = info["jobs"][0]
        members = ", ".join(f"`{c}`" for c in dict.fromkeys(c for _a, c in campaign_jobs(target)[name]))
        lines.append(f"| {members} | `{job['job_id']}` | {job['instance_type']} | "
                     f"[request]({path}/request-{name}.json) | [report]({path}/report-{name}.json) |")
    lines.append("")
    lines.extend(evidence.environment_block(
        first["worker_pdk"], first["worker_ngspice"], evidence.sha256_text(snapshot), extra={
            "Worker binary SHA-256 (environment.engine_build.binary_sha256)":
                first["worker_ngspice_binary_sha256"],
            "klt client / runner": ", ".join(f"{c} / {r}" for c, r in sorted(versions)),
            "testbench fragment sha256": evidence.record_field(previous, "testbench fragment sha256"),
            "tran step": evidence.record_field(previous, "tran step"),
            "package assumption": evidence.record_field(previous, "package assumption"),
        },
    ))
    lines.append("")
    lines.extend(evidence.footer_lines(RUNNER, target))
    return "\n".join(lines)


def publish(target: str, work: Path, inputs: dict, reports: dict) -> Path:
    """Validate every job before installing any evidence."""
    if inputs != make_inputs(target):
        raise ValueError("replay inputs differ from the archived campaign")
    infos, points, logs = {}, {}, {}
    for job, files in inputs.items():
        info = deck_replay.worker_info(reports[job], "sky130A", OPEN_PDKS)
        old, new, job_logs = read_job(
            target, job, files, reports[job], work / job / "out", info["worker_ngspice"])
        infos[job] = info
        logs.update(job_logs)
        for before, after in zip(old, new, strict=True):
            points[(after["arm"], after["corner_id"])] = (before, after)
    for key in ("worker_pdk", "worker_ngspice", "worker_ngspice_binary_sha256"):
        if len({info[key] for info in infos.values()}) != 1:
            raise ValueError(f"jobs disagree on {key}")
    old, new = zip(*(points[u] for u in campaign_units(target)), strict=True)
    # Tables read corner by corner, arms in campaign order.
    cids = list(dict.fromkeys(cid for _arm, cid in campaign_units(target)))
    order = sorted(range(len(new)), key=lambda i: cids.index(new[i]["corner_id"]))
    old, new = [old[i] for i in order], [new[i] for i in order]
    snapshot = snapshot_text(target)
    record_id = evidence.new_record_id()
    record = record_text(target, record_id, old, new, infos, snapshot)
    records = FAMILY / "records"
    archive = FAMILY / "corners" / record_id
    dest = records / f"{record_id}.md"
    with tempfile.TemporaryDirectory(dir=FAMILY) as scratch:
        stage = Path(scratch)
        data = stage / "archive"
        data.mkdir()
        (data / "spiceinit").write_text(SPICEINIT)
        for job, files in inputs.items():
            for name, content in files.items():
                if name.endswith(".cir"):
                    (data / name).write_text(content)
            (data / f"request-{job}.json").write_text(files["request.json"])
            (data / f"report-{job}.json").write_text(json.dumps(reports[job], indent=2) + "\n")
        for name, content in logs.items():
            (data / name).write_text(content)
        (stage / "snapshot.spice").write_text(snapshot)
        (stage / "record.md").write_text(record)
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
            rollback.pop_all()
    print(f"{dest}\n{evidence.record_field(record, 'Overall')}")
    return dest


def run(target: str, work_dir: Path, capacity_wait_s: float, prepare_only: bool = False) -> None:
    if not math.isfinite(capacity_wait_s) or capacity_wait_s < 600:
        raise ValueError("the batch capacity wait must be at least 600 seconds")
    work = (work_dir / target).resolve()
    if work.is_relative_to(FAMILY):
        raise ValueError("choose a working directory outside the experiment")
    inputs = make_inputs(target)
    for job, files in inputs.items():
        (work / job).mkdir(parents=True, exist_ok=True)
        klt_sim.write_inputs(work / job, files)
    if prepare_only:
        print(work)
        return

    def submit(job: str) -> dict:
        report = klt_sim.submit(work / job / "request.json", work / job / "out", backend="batch",
                                capacity_wait_s=capacity_wait_s, label=f"{target} {job}")
        print(f"{target} {job}: job {klt_sim.run_info(report)['job_id']}", flush=True)
        return report

    with evidence.directory_lock(work):
        with ThreadPoolExecutor(max_workers=len(inputs)) as pool:
            futures = {job: pool.submit(submit, job) for job in inputs}
        failures = {job: f.exception() for job, f in futures.items() if f.exception()}
        if failures:
            raise RuntimeError("; ".join(f"{job}: {exc}" for job, exc in failures.items()))
        publish(target, work, inputs, {job: f.result() for job, f in futures.items()})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supersedes", choices=TARGETS, required=True)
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
