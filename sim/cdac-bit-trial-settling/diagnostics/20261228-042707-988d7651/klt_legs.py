#!/usr/bin/env python3
"""Issue #1361 `klt sim` legs: ONE unit (ff / 27 C / 1.80 V, bit 8 / rise) of
the issue #811 replay request, submitted through `klt sim` on a chosen
backend, with the report, the raw ngspice log and the executed deck kept
beside this record.

Usage: python3 klt_legs.py <leg> <outdir> [--backend local|batch] [--init harness]

The request is `build_replay_request()` of the bit 8/rise replay row with its
corner axes reduced to the single point, so the body is the replay's own
parametrized body (`.options num_threads=1`, `.param` cards) and klt owns the
`.lib`/`.temp`/`.tran`/`.meas` cards exactly as it did for the replay. With
`--init harness`, `options.ngspice_init` additionally declares the five
setting lines of `sim/spiceinit`, so klt writes them into the worker's
`.spiceinit`; without it the request declares no init, like the replay.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = HERE.parents[3]
SIM = WT / "sim"
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "cdac-bit-trial-settling"))

from harness import klt_sim  # noqa: E402
import run_bit_trial_settling as rbs  # noqa: E402

PREDECESSOR = "20261001-140017-7487784"
POINT = ("ff", 27.0, 1.8)
CID = "ff_27c_1.80v"
NAMES = ["t_settle_50", "t_settle_90", "t_settle_99", "vtop_confirm"]


def harness_setting_lines() -> list[str]:
    """The five setting lines of sim/spiceinit, verbatim (comments included)."""
    return [line for line in (SIM / "spiceinit").read_text().split("\n")
            if line and not line.startswith("*")]


def single_point_request(row: rbs.ReplayRow) -> dict:
    """The replay request with its axes reduced to POINT."""
    request = rbs.build_replay_request(row)
    corners = request["corners"]
    supplies = rbs.replay_supplies()
    index = supplies.index(POINT[2])
    corners["process"] = [POINT[0]]
    corners["temperature_c"] = [POINT[1]]
    corners["params"] = {name: [values[index]] for name, values in row.params.items()}
    request.pop("exclude", None)
    return request


def main() -> int:
    leg, outdir = sys.argv[1], Path(sys.argv[2]).resolve()
    backend = sys.argv[sys.argv.index("--backend") + 1] if "--backend" in sys.argv else "local"
    declared = "--init" in sys.argv and sys.argv[sys.argv.index("--init") + 1] == "harness"
    outdir.mkdir(parents=True, exist_ok=True)
    rows = rbs.build_replay_rows(rbs.load_predecessor(PREDECESSOR))
    row = next(r for r in rows if (r.test_bit, r.direction) == (8, "rise"))
    request = single_point_request(row)
    if declared:
        request["options"]["ngspice_init"] = harness_setting_lines()
    tag = rbs.replay_row_tag(row.test_bit, row.direction)
    workdir = outdir / f"klt-work-{leg}"
    klt_sim.write_inputs(workdir, {f"{tag}.tb.spice": row.body,
                                   "request.json": json.dumps(request, indent=1) + "\n"})
    report = klt_sim.submit(workdir / "request.json", workdir / "out", backend=backend, label=leg)
    (outdir / f"{CID}.{leg}.report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    shutil.copyfile(workdir / "request.json", outdir / f"{CID}.{leg}.request.json")
    (outdir / f"{CID}.{leg}.tb.spice").write_text(row.body)
    corners = klt_sim.report_corners(report)
    assert len(corners) == 1, len(corners)
    corner = corners[0]
    values = {m["name"]: m.get("value") for m in corner.get("measurements") or []}
    for kind, path in sorted((corner.get("artifacts") or {}).items()):
        if isinstance(path, str) and Path(path).is_file():
            target = Path(path)
            shutil.copyfile(target, outdir / f"{CID}.{leg}.klt-{kind}-{target.name}")
    env = report.get("environment") or {}
    summary = {
        "leg": leg, "backend_requested": backend,
        "backend_resolved": env.get("backend"),
        "values_s": values,
        "engine_exit_code": corner.get("engine_exit_code"),
        "status": corner.get("status"),
        "corner_params": corner.get("params"),
        "ngspice_init": env.get("ngspice_init"),
        "remote": {k: v for k, v in (env.get("remote") or {}).items() if k != "request"},
        "client_simulator": env.get("simulator"),
        "threads_per_worker": env.get("threads_per_worker"),
    }
    (outdir / f"{CID}.{leg}.summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    t99 = values.get("t_settle_99")
    ns = f"{t99 * 1e9:.5f} ns" if t99 is not None else "MISSING"
    print(f"{leg}: backend={summary['backend_resolved']} status={corner.get('status')} "
          f"exit={corner.get('engine_exit_code')} t_settle_99 = {ns}")
    print("  ngspice_init:", json.dumps(env.get("ngspice_init")))
    print("  remote keys:", sorted(summary["remote"].keys()))
    return 0 if t99 is not None else 1


if __name__ == "__main__":
    sys.exit(main())
