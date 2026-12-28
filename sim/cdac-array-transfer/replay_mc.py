#!/usr/bin/env python3
"""Replay an archived CDAC mismatch Monte Carlo campaign on the batch fleet (#811).

Each campaign is 40 `tt_mm` draws plus 40 mismatch-off `tt` draws, seeds 1-40.
The decks are rebuilt from the source record's archived netlist snapshot (its
seed-1 `tt_mm` deck), NOT from the current generator: only the header comment,
the `.lib` section, the `rndseed` value and the spelling of the PDK root change.
All 80 ship as one `klt sim` deck-list request.

`--yield-bin` names a venv's bin directory holding the pinned `klt yield`
(sim/yield-requirements.txt):

    python3 sim/cdac-array-transfer/replay_mc.py \\
        --supersedes 20260828-005006-0c70212 --work-dir /some/dir \\
        --yield-bin /path/to/.venv-yield/bin
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

import replay_transfer as transfer_replay
import run_mc as mc
from harness import evidence, klt_sim
from report.supersession import find_superseding_sibling

FAMILY = mc.EXPERIMENT_DIR
AUGUST = "20260828-005006-0c70212"
REGRADE = "20261115-014818-7adcfe77"
#: target record -> the record whose simulated inputs and draw logs it rests on
SOURCES = {AUGUST: AUGUST, REGRADE: "20261001-124049-5207381"}
TARGET_PDK = transfer_replay.TARGET_PDK
WRITER = "sim/cdac-array-transfer/replay_mc.py"
N = 40
SEEDS = tuple(range(1, N + 1))
LIB = "$PDK_ROOT/sky130A/libs.tech/combined/sky130.lib.spice"
UNIT_TIMEOUT_S = 40
#: One solver thread per draw: eight draws share the worker, and the fleet runner adds no pin to
#: a deck list, so without this every unit runs into its time limit.
THREAD_PIN = "set num_threads=1"
KINDS = (("draw", "tt_mm"), ("negctrl", "tt"))
REPLAY_LIMIT_LSB = 1.0  # Frozen grading limit in both archived yield envelopes.
DR007_LIMIT_LSB = 2.0
# Each nine-point PVT campaign checks the plate dimensions in its own frozen DUT.
PVT_BY_GEOMETRY = {(1.8988, 1.8988): "20260827-213107-e13bc1e",
                   (1.9000, 1.9000): "20261228-162006-c98d27e1"}
#: Lines ngspice prints when the archived solver settings took effect.
INIT_EVIDENCE = ("Compatibility modes selected: hs a", "Using KLU as Direct Linear Solver")


def require_head(target):
    if target not in SOURCES:
        raise ValueError(f"unsupported Monte Carlo record: {target}")
    record = FAMILY / "records" / f"{target}.md"
    successor = find_superseding_sibling(record)
    if successor:
        raise ValueError(f"{successor.name} already supersedes {target}")
    return record


def archived_deck(source):
    """The source record's seed-1 `tt_mm` deck, bound to its recorded SHA-256."""
    path = FAMILY / "netlist-snapshots" / f"{source}.spice"
    record = (FAMILY / "records" / f"{source}.md").read_text().splitlines()
    if f"- DUT netlist sha256: `{evidence.sha256_file(path)}`" not in record:
        raise ValueError(f"{source}: archived deck differs from the record's SHA-256")
    return path.read_text()


def draw_deck(base, corner, seed):
    """`base` at another section and seed. Each edited line must occur exactly once."""
    deck = base
    for pattern, new in (
        (r"^(\* cdac-array-transfer Monte Carlo -- corner=)tt_mm( .*seed=)1( .*)$",
         rf"\g<1>{corner}\g<2>{seed}\g<3>"),
        (r"^\.lib \S+/sky130A/libs\.tech/combined/sky130\.lib\.spice tt_mm$", f".lib {LIB} {corner}"),
        (r"^\.option rndseed=1$", f".option rndseed={seed}"),
    ):
        deck, count = re.subn(pattern, new, deck, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"archived deck: expected one line matching {pattern!r}, found {count}")
    return deck


def unit_ids():
    """(unit id, kind, section, seed), in the archive's own `<kind>_<index>_seed<seed>` naming."""
    return [(f"{kind}_{i}_seed{seed}", kind, corner, seed)
            for kind, corner in KINDS for i, seed in enumerate(SEEDS)]


def build_inputs(target):
    require_head(target)
    base = archived_deck(SOURCES[target])
    files = {"spiceinit": f"{THREAD_PIN}\n" + (mc.SIM_DIR / "spiceinit").read_text()}
    decks = []
    for uid, _, corner, seed in unit_ids():
        files[f"{uid}.spice"] = draw_deck(base, corner, seed)
        decks.append({"id": uid, "deck": f"{uid}.spice", "timeout_s": UNIT_TIMEOUT_S,
                      "inputs": [{"path": "spiceinit", "name": ".spiceinit"}]})
    request = {"backend": "batch", "models": {"pdk": "sky130A"}, "decks": decks, "options": {}}
    files["request.json"] = json.dumps(request, indent=2) + "\n"
    return files


def worker_info(report):
    """Run-level facts of one complete batch job on the target PDK, or raise."""
    info = klt_sim.run_info(report)
    if info["resolved_backend"] not in ("batch", None) or info["sharded"] or not info["job_id"]:
        raise ValueError("expected a single batch job with a job ID")
    job, remote = info["jobs"][0], info["remote"]
    if remote.get("provider") != "aws-batch-fleet" or report.get("mode") != "decks":
        raise ValueError("expected a batch deck-list report")
    if job["state"] != "done" or str(job["exit_code"]) != "0" or report.get("error"):
        raise ValueError(f"batch job incomplete ({job['state']}, exit {job['exit_code']})")
    for name in ("client_klt_version", "runner_klt_version"):
        if str(job[name]).strip().lower() in ("", "unknown", "none"):
            raise ValueError(f"missing {name}")
    waited = (remote.get("capacity_wait") or {}).get("requested_s")
    if not klt_sim.finite(waited) or waited < 600:
        raise ValueError("missing batch capacity wait of at least 600 seconds")
    worker = remote["worker_environment"]
    if info["worker_pdk"] != TARGET_PDK or worker["pdk"].get("stamp_scope") != "executed":
        raise ValueError(f"expected executing PDK {TARGET_PDK}, got {info['worker_pdk']}")
    digest = info["worker_ngspice_binary_sha256"]
    if not digest or digest != worker["simulator"].get("binary_sha256"):
        raise ValueError("missing or inconsistent executing worker binary SHA-256")
    version = info["worker_ngspice"]
    floor = json.loads((mc.SIM_DIR / "toolchain.json").read_text())["ngspice_min_major"]
    if not re.fullmatch(r"ngspice-\d+", version or "") or int(version.split("-")[1]) < floor:
        raise ValueError("missing or unsupported executing ngspice version")
    return info


def unit_log(unit, out, deck):
    """Read this unit's streams and match ngspice's circuit title to the submitted deck."""
    uid = unit["id"]
    unit_dir = out.resolve() / uid
    streams = []
    for stream in ("stdout", "stderr"):
        name = unit.get(stream)
        if not isinstance(name, str) or not name:
            raise ValueError(f"{uid}: missing {stream} path")
        path = (out / name).resolve()
        if not path.is_relative_to(unit_dir) or not path.is_file():
            raise ValueError(f"{uid}: expected {stream} in {unit_dir}")
        streams.append(path)
    if streams[0].samefile(streams[1]):
        raise ValueError(f"{uid}: stdout and stderr name the same file")
    text = "".join(path.read_text() for path in streams)
    titles = [line.casefold() for line in text.splitlines() if line.casefold().startswith("circuit:")]
    if titles != ["circuit: " + deck.split("\n", 1)[0].casefold()]:
        raise ValueError(f"{uid}: circuit header differs from the submitted deck")
    return text


def read_draws(report, out, files):
    """Every requested unit, from the submitted deck, with all 44 levels read."""
    units = {u["id"]: u for u in report.get("units") or []}
    expected = [uid for uid, *_ in unit_ids()]
    if len(report["units"]) != len(expected) or set(units) != set(expected):
        raise ValueError("report units differ from the 80 requested draws")
    logs, draws = {}, {"draw": [], "negctrl": []}
    for uid, kind, _, seed in unit_ids():
        unit = units[uid]
        if unit.get("status") != "pass" or unit.get("exit_code") != 0 or unit.get("timed_out"):
            raise ValueError(f"{uid}: unit did not complete ({unit.get('status')})")
        deck = files[f"{uid}.spice"]
        if unit.get("deck_sha256") != evidence.sha256_text(deck):
            raise ValueError(f"{uid}: worker ran a different deck")
        text = unit_log(unit, out, deck)
        if any(line not in text for line in INIT_EVIDENCE):
            raise ValueError(f"{uid}: log does not show the archived solver settings")
        draw = mc._parse_draw(seed, text)
        if any(not math.isfinite(v) for v in draw.vdiff.values()):
            raise ValueError(f"{uid}: missing measurement")
        logs[uid] = text
        draws[kind].append(draw)
    result = mc.McResult(seed=SEEDS[0], n=N, corner=mc.BASE_CORNER, mismatch_corner="tt_mm",
                         draws=draws["draw"], negctrl=draws["negctrl"])
    return result, logs


def compare(source, logs):
    """Every printed level of every draw against the source record's own logs."""
    names = mc.measure_names()
    pairs, differing, largest, where = 0, 0, 0.0, None
    for uid, *_ in unit_ids():
        old = mc.measure.parse((FAMILY / "mc-draws" / source / f"{uid}.log").read_text(), names)
        new = mc.measure.parse(logs[uid], names)
        for name in names:
            if old.get(name) is None or new.get(name) is None:
                raise ValueError(f"{uid}/{name}: missing on one side of the comparison")
            delta = abs(new[name] - old[name])
            pairs += 1
            differing += delta != 0
            if delta > largest:
                largest, where = delta, f"{uid}/{name}"
    return {"source": source, "pairs_compared": pairs, "pairs_differing": differing,
            "max_abs_delta_v": largest, "max_at": where}


def statistics_of(draws):
    values = {"dnl": [d.dnl_max_lsb for d in draws], "inl": [d.inl_max_lsb for d in draws]}
    return {k: {"mean": statistics.fmean(v), "stdev": statistics.pstdev(v), "min": min(v), "max": max(v)}
            for k, v in values.items()}


def pvt_citation(deck):
    """Select nine-point coverage for the replayed unit-cap geometry."""
    geometries = set()
    for line in deck.splitlines():
        tokens = line.lower().split()
        if tokens and tokens[0].startswith("x") and "sky130_fd_pr__cap_mim_m3_1" in tokens:
            params = dict(token.split("=", 1) for token in tokens if "=" in token)
            geometries.add((float(params["w"]), float(params["l"])))
    if len(geometries) != 1 or next(iter(geometries)) not in PVT_BY_GEOMETRY:
        raise ValueError(f"no matching PVT campaign for unit-cap geometries {sorted(geometries)}")
    geometry = geometries.pop()
    return f"[nine-point PVT record](../records/{PVT_BY_GEOMETRY[geometry]}.md) (W=L={geometry[0]:.4f} µm)"


def carried_bullets(source):
    """Copy the source's netlist, measurement and unit definitions."""
    lines = (FAMILY / "records" / f"{source}.md").read_text().splitlines()
    out = []
    for label in ("Netlist provenance", "Linearity methodology", "UNITS / scope note"):
        found = [line for line in lines if line.startswith(f"- **{label}**:")]
        if len(found) != 1:
            raise ValueError(f"{source}: expected one '{label}' bullet")
        out.append(found[0])
    return out


def empirical_yields(report):
    return {m["name"]: m["yield"]["empirical"]["estimate"] for m in report["measurements"]}


def record_lines(target, record_id, result, comparison, old_stats, old_yields, yield_report, deck):
    source = SOURCES[target]
    new, neg = statistics_of(result.draws), statistics_of(result.negctrl)
    negctrl_ok = neg["dnl"]["stdev"] == 0.0 and neg["inl"]["stdev"] == 0.0
    positive_ok = new["dnl"]["stdev"] > 0 and new["inl"]["stdev"] > 0
    ok = negctrl_ok and positive_ok
    L = [f"# Monte Carlo record {record_id}", "", f"- **Record ID**: {record_id}"]
    L += [
        ("- **Claim**: Mismatch-driven DNL/INL of the isolated 9-bit CDAC sub-array. "
         f"The replay retains the historical ±{REPLAY_LIMIT_LSB:g} LSB grading limit. "
         f"The current DR-007 candidate in `spec/target-spec.md#target-table` is ±{DR007_LIMIT_LSB:.1f} LSB "
         "and awaits ratification. End-to-end ADC linearity requires a converter-level measurement."),
        (f"- **Statistical convention**: mismatch corner `tt_mm`, N={N}, seeds {SEEDS[0]}–{SEEDS[-1]}, "
         "PVT point process=tt temp=27.0C supply=1.8V. **Subset-corner justification**: mismatch "
         f"was sampled at nominal PVT. The {pvt_citation(deck)} checks structural sizing and "
         "monotonicity across PVT for this plate geometry."),
        (f"- **N justification**: The replay preserves the source campaign's N={N}. For an "
         f"approximately Gaussian per-draw statistic, SE(s)/s ≈ 1/√(2(N−1)) = "
         f"{1 / math.sqrt(2 * (N - 1)):.2%}, above the 10% relative precision goal for the "
         "estimated standard deviation. The formula requires at least 51 draws for that goal."),
    ]
    L += carried_bullets(source)
    L += [
        (f"- **Negative control**: N={N} draws at the plain `tt` corner (mismatch DISABLED), same seed "
         "sequence -- " + ("PASS (stdev == 0 on both DNLmax and INLmax)" if negctrl_ok else
                           f"FAIL: DNLmax stdev={neg['dnl']['stdev']:.6g}, INLmax stdev={neg['inl']['stdev']:.6g}")),
        (f"- **Positive control**: N={N} draws at the `tt_mm` corner (mismatch ENABLED) -- DNLmax "
         f"stdev={new['dnl']['stdev']:.6g} LSB, INLmax stdev={new['inl']['stdev']:.6g} LSB "
         + ("(> 0, shows genuine spread -- PASS)" if positive_ok else "(FAIL: zero spread)")),
        (f"- **Replay**: {2 * N} new simulations of `{source}`'s campaign on the batch fleet. The decks are "
         f"rebuilt from that record's archived seed-1 deck (`netlist-snapshots/{source}.spice`), changing "
         "only the header comment, the `.lib` section, the `rndseed` value and the spelling of the PDK root. "
         f"The DUT, netlist provenance, linearity methodology and units are those of `{source}`."),
    ]
    if target != source:
        L.append(
            f"- **Why this supersedes `{target}`**: that record re-graded `{source}`'s committed draws "
            "without simulating. Its simulated inputs are therefore that source's, and this record re-runs "
            "them and re-grades the new draws."
        )
    L += [
        (f"- **Overall**: {'PASS' if ok else 'FAIL'} on the positive and negative controls. "
         "The DNL/INL yields below are informational."),
        "",
        "## DNL/INL distributions (mismatch-enabled draws, worst-case per draw across the sampled code set)",
        "",
        "| statistic | N | mean (LSB) | stdev (LSB) | min (LSB) | max (LSB) |",
        "|---|---|---|---|---|---|",
    ]
    for key, label in (("dnl", "max\\|DNL\\|"), ("inl", "max\\|INL\\|")):
        s = new[key]
        L.append(f"| {label} | {N} | {s['mean']:.4f} | {s['stdev']:.4f} | {s['min']:.4f} | {s['max']:.4f} |")
    L += ["", "## Negative control (mismatch-disabled, same seed sequence)", "",
          "| statistic | N | mean (LSB) | stdev (LSB, must be 0) |", "|---|---|---|---|"]
    for key, label in (("dnl", "max\\|DNL\\|"), ("inl", "max\\|INL\\|")):
        L.append(f"| {label} | {N} | {neg[key]['mean']:.4f} | {neg[key]['stdev']:.6g} |")
    L += [
        "", "## Machine-checkable yield evidence (`klt yield`)", "",
        (f"The yield table and its 95% confidence intervals use the historical ±{REPLAY_LIMIT_LSB:g} LSB "
         f"limit and target yield of 0.99. [Full yield report](../yield-reports/{record_id}.json)."),
        "",
        "| measurement | n | yield (empirical, 95% CI) | Cpk | sigma-to-spec | sample-size verdict |",
        "|---|---|---|---|---|---|",
    ]
    for m in yield_report["measurements"]:
        emp = m["yield"]["empirical"]
        ci, cap, ss = emp["confidence_interval"], m["capability"], m["sample_size"]
        L.append(f"| `{m['name']}` | {m['n']} | {emp['estimate']:.4f} [{ci['low']:.4f}, {ci['high']:.4f}] | "
                 f"{cap.get('cpk')} | {cap.get('sigma_to_spec')} | {ss.get('verdict')} "
                 f"(required_n_for_target={ss.get('required_n_for_target')}) |")
    L.append("")
    for label, limit in (("historical", REPLAY_LIMIT_LSB), ("DR-007 candidate", DR007_LIMIT_LSB)):
        dnl_count = sum(d.dnl_max_lsb <= limit for d in result.draws)
        inl_count = sum(d.inl_max_lsb <= limit for d in result.draws)
        L.append(f"- At the {label} limit (±{limit:.1f} LSB), {dnl_count}/{N} draws are within "
                 f"the DNL limit and {inl_count}/{N} within the INL limit.")
    L.append("")
    L += [f"- klt yield warning: {w}" for w in yield_report.get("warnings", [])]
    L += [f"- klt yield warning (`{m['name']}`): {w}"
          for m in yield_report["measurements"] for w in m.get("warnings", [])]
    L += [
        "", "## Replay comparison", "",
        (f"All {comparison['pairs_compared']} printed top-plate levels ({2 * N} draws x "
         f"{len(mc.measure_names())}) were compared with `{source}`'s committed logs: "
         f"{comparison['pairs_differing']} differ, largest absolute difference "
         f"{comparison['max_abs_delta_v']:g} V"
         + (f" at `{comparison['max_at']}`" if comparison["max_at"] else "")
         + ". ngspice prints these levels to 6 significant digits. The campaign's verdict is informational "
           "(it gates only the two controls), so it defines no numeric tolerance. "
         f"[Comparison](../corners/{record_id}/compare.json)."),
        "",
        f"| Metric | Unit | Old `{source}` | New `{record_id}` | Delta |",
        "|---|---|---:|---:|---:|",
    ]
    for key, label in (("dnl", "max\\|DNL\\|"), ("inl", "max\\|INL\\|")):
        for stat in ("mean", "stdev", "min", "max"):
            a, b = old_stats[key][stat], new[key][stat]
            L.append(f"| {label} {stat} | LSB | {a:.6f} | {b:.6f} | {b - a:+.6f} |")
    for name, value in empirical_yields(yield_report).items():
        a = old_yields[name]
        L.append(f"| `{name}` empirical yield | fraction | {a:.4f} | {value:.4f} | {value - a:+.4f} |")
    L.append("")
    return L, ok


def old_yield_values(target):
    return empirical_yields(json.loads((FAMILY / "yield-reports" / f"{target}.json").read_text()))


def publish(target, work, files, report):
    info = worker_info(report)
    result, logs = read_draws(report, work / "out", files)
    source = SOURCES[target]
    comparison = compare(source, logs)
    old_stats = statistics_of(mc.reanalyze_from_logs(source).draws)
    record_id = evidence.new_record_id()
    snapshot = files[f"draw_0_seed{SEEDS[0]}.spice"]
    job = info["jobs"][0]
    # Capture the checkout before this run creates any files in it.
    environment = evidence.environment_block(
        info["worker_pdk"], info["worker_ngspice"], evidence.sha256_text(snapshot), extra={
            "MC seed": str(SEEDS[0]),
            "MC N": str(N),
            "Batch job": f"`{job['job_id']}`",
            "Worker binary SHA-256 (environment.engine_build.binary_sha256)": info["worker_ngspice_binary_sha256"],
            "klt client / runner": f"{job['client_klt_version']} / {job['runner_klt_version']}",
            "klt (yield step)": mc.klt_env_prose(),
            "Worker .spiceinit": f"`sim/spiceinit` behind one added `{THREAD_PIN}` line, staged into each unit",
        },
    )

    archive = FAMILY / "corners" / record_id
    draws_dir = FAMILY / "mc-draws" / record_id
    yield_json = FAMILY / "yield-reports" / f"{record_id}.json"
    snapshot_path = FAMILY / "netlist-snapshots" / f"{record_id}.spice"
    record = FAMILY / "records" / f"{record_id}.md"
    with transfer_replay.directory_lock(record.parent), contextlib.ExitStack() as rollback:
        require_head(target)
        for directory in (draws_dir, archive):
            directory.mkdir()
            rollback.callback(shutil.rmtree, directory)
        # klt cites the final samples path. Claim both of its output files before invoking it.
        for path in (yield_json, yield_json.with_suffix(".samples.json")):
            path.touch(exist_ok=False)
            rollback.callback(path.unlink, missing_ok=True)
        for uid, text in logs.items():
            (draws_dir / f"{uid}.log").write_text(text)
        samples = {"dnl_max_lsb": [d.dnl_max_lsb for d in result.draws],
                   "inl_max_lsb": [d.inl_max_lsb for d in result.draws]}
        yield_report = evidence.run_klt_yield(
            [{"name": name, "unit": "LSB", "samples": values,
              "limits": {"min": -REPLAY_LIMIT_LSB, "max": REPLAY_LIMIT_LSB, "target_yield": 0.99}}
             for name, values in samples.items()], yield_json)
        if yield_report is None:
            raise ValueError("klt yield produced no report (see sim/yield-requirements.txt)")
        lines, ok = record_lines(target, record_id, result, comparison, old_stats,
                                 old_yield_values(target), yield_report, snapshot)
        lines += environment + [""] + evidence.footer_lines(WRITER, target)
        shutil.copyfile(work / "request.json", archive / "request.json")
        shutil.copyfile(work / "report.json", archive / "report.json")
        (archive / "compare.json").write_text(json.dumps(comparison, indent=2) + "\n")
        with snapshot_path.open("x") as fh:
            rollback.callback(snapshot_path.unlink)
            fh.write(snapshot)
        # Linking a complete record last makes it visible in one step and refuses an existing ID.
        with tempfile.TemporaryDirectory(dir=FAMILY) as stage:
            staged_record = Path(stage) / "record.md"
            staged_record.write_text("\n".join(lines))
            os.link(staged_record, record)
            rollback.pop_all()
    print(record)
    return ok


def run(target, work, capacity_wait_s, prepare_only=False, yield_bin=None):
    if not prepare_only and not (yield_bin and (yield_bin / "klt").is_file()):
        raise ValueError("--yield-bin must hold the pinned klt (sim/yield-requirements.txt)")
    if not math.isfinite(capacity_wait_s) or capacity_wait_s < 600:
        raise ValueError("capacity wait must be at least 600 seconds")
    files = build_inputs(target)
    work = work.resolve()
    if work.is_relative_to(FAMILY):
        raise ValueError("use a working directory outside the evidence archive")
    work.mkdir(parents=True, exist_ok=True)
    with transfer_replay.directory_lock(work):
        klt_sim.write_inputs(work, files)
        if prepare_only:
            print(work / "request.json")
            return 0
        report = klt_sim.submit(work / "request.json", work / "out", backend="batch",
                                capacity_wait_s=capacity_wait_s, label=target)
        print(f"{target}: batch job {klt_sim.run_info(report)['job_id'] or '(unreported)'}", flush=True)
        # `klt sim` above is the host's client; only the yield step uses the pinned build.
        path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{yield_bin.resolve()}{os.pathsep}{path}"
        try:
            return 0 if publish(target, work, files, report) else 1
        finally:
            os.environ["PATH"] = path


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--supersedes", required=True, choices=tuple(SOURCES))
    ap.add_argument("--work-dir", type=Path, required=True, help="dedicated directory for the request and worker artifacts")
    ap.add_argument("--capacity-wait-s", type=float, default=1800)
    ap.add_argument("--yield-bin", type=Path, help="bin directory holding the pinned `klt` used for `klt yield`")
    ap.add_argument("--prepare-only", action="store_true", help="stage the request without submitting or writing a record")
    args = ap.parse_args()
    try:
        return run(args.supersedes, args.work_dir, args.capacity_wait_s, args.prepare_only, args.yield_bin)
    except (klt_sim.SubmitError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"{args.supersedes}: {exc} (working files: {args.work_dir})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
