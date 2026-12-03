#!/usr/bin/env python3
"""CDAC DNL/INL Monte Carlo campaign through `klt sim` on the batch fleet --
issue #1118's confirming campaign for the `mult=`-weighted deck.

    python3 sim/cdac-array-transfer/run_mc_klt.py --build
    python3 sim/cdac-array-transfer/run_mc_klt.py --dry-run
    python3 sim/cdac-array-transfer/run_mc_klt.py --run --n 368 --wait-for-capacity 600
    python3 sim/cdac-array-transfer/run_mc_klt.py --record --run-dir sim/cdac-array-transfer/klt-sim/<id> [--supersedes ID]

WHY A FLEET DRIVER. run_mc.py drives one local `ngspice -b` per draw, which
host rules allow only for a handful of debug units; a campaign at the N
`klt yield` needs for a 0.99 claim (368 draws at a 100 % pass rate) is a
grid and belongs on the batch fleet (`klt sim ... --backend batch
--wait-for-capacity 600`). The deck, code set and per-draw DNL/INL metric
are run_mc.py's, but the body is `gen_fragment.gen_sequential_fragment(CODES_MC)`:
ONE P and ONE N array per Monte Carlo draw, visited through the codes in time
slots, so every code of a draw reads the same sampled capacitor values (the
local-campaign form, gen_fragment(), instantiates a separate array per code
and therefore samples separate devices per code). Every sample's
sampled DNL and INL peaks come from `run_mc.dnl_inl_from_vdiff`.

TWO REQUESTS, ONE NEGATIVE CONTROL. `mc_fixed.request.json` runs the
generator's deck (since b92a8012 `mult={wt} m={wt}`) at the mismatch
corners; `mc_mf.request.json` runs the AS-BUILT `MF={wt} m={wt}` deck -- the
form every CDAC Monte Carlo record before issue #1118 simulated, which
Step 0 (records 20261130-221608-fe40fcad / -222103-8c4420e3) showed carries
single-unit fractional mismatch on every bit -- as the known-bad variant.
`klt yield` must report the control `detected` (its Clopper-Pearson yield
interval disjoint from the nominal's) for the envelope to count as evidence.

PVT. Each request declares its PVT axes explicitly and the record pools the
nominal samples over them (`source_corners`); the control runs at the
nominal point only. Its verdict uses nominal draws at that same point.
The per-draw metric is unchanged from run_mc.py, whose
UNITS / scope note applies verbatim (array-only, 9-bit sub-array, ratified
ADC LSB).
"""

from __future__ import annotations

import argparse
import fcntl
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import zipfile
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import evidence, klt_sim, measure, pdk, toolchain  # noqa: E402
import gen_fragment  # noqa: E402
import run_mc  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
REQUEST_DIR = EXPERIMENT_DIR / "testbench" / "klt"
KLT_SIM_DIR = EXPERIMENT_DIR / "klt-sim"
YIELD_DIR = EXPERIMENT_DIR / "yield-reports"
STOP_T = f"{gen_fragment.sequential_stop_time_ns(len(run_mc.CODES_MC)):g}n"
FIXED_BODY = "mc_body.spice"
CONTROL_BODY = "mc_body_mf.spice"
FIXED_REQUEST = "mc_fixed.request.json"
CONTROL_REQUEST = "mc_mf.request.json"
NOMINAL_PROCESS = ["tt_mm"]
NOMINAL_TEMP_C = [-40.0, 27.0, 125.0]
CONTROL_TEMP_C = [27.0]
SUPPLY_V = run_mc.NOMINAL_SUPPLY_V
DEFAULT_N = 368
DEFAULT_SEED = 1
TARGET_LIMIT_LSB = run_mc.DRAFT_INL_DNL_TARGET_LSB
TARGET_YIELD = 0.99
KLT_YIELD = shutil.which("klt") and Path(shutil.which("klt"))


def measurements() -> list[dict]:
    return [
        {"name": f"vtop_{s}_{c}", "unit": "V",
         "spice": f".meas tran vtop_{s}_{c} FIND v(top_{s}) AT={gen_fragment.slot_measure_time_ns(k):g}n"}
        for k, c in enumerate(run_mc.CODES_MC) for s in "pn"
    ]


def _body(text: str, head: list[str]) -> str:
    return "\n".join(head + [f"* gen_fragment.gen_sequential_fragment(run_mc.CODES_MC), {len(run_mc.CODES_MC)} codes in one array; klt sim supplies",
                                "* the .lib section, .temp, .options seed, tran and .meas cards and alters the",
                                "* top-level vdd_val below per corner.", "",
                                f".param vdd_val = {SUPPLY_V}", ""]) + text


def fixed_body_text() -> str:
    return _body(
        gen_fragment.gen_sequential_fragment(run_mc.CODES_MC),
        ["* CDAC array transfer fragment for the issue #1118 fleet Monte Carlo (nominal deck).",
         f"* Unit-cap form as emitted by gen_fragment.cap_params: {gen_fragment.cap_params(1)}."],
    )


def control_body_text() -> str:
    """The AS-BUILT deck (every CDAC MC record before issue #1118): the same
    fragment with the unit-cap instances back on the inert `MF=` spelling.
    Only device lines carry ` mult=` (comments excluded; the FET lines have no
    such token), so the substitution count is exact and asserted."""
    lines = gen_fragment.gen_sequential_fragment(run_mc.CODES_MC).splitlines()
    n = 0
    out = []
    for ln in lines:
        if not ln.startswith("*") and " mult=" in ln:
            n += ln.count(" mult=")
            ln = ln.replace(" mult=", " MF=")
        out.append(ln)
    expected = 2 * (len(gen_fragment.WEIGHTS) + 1)  # one array per side, shared by every code
    if n != expected:
        raise RuntimeError(f"control substitution count {n} != {expected} cap instances")
    return _body(
        "\n".join(out),
        ["* KNOWN-BAD CONTROL for the issue #1118 fleet Monte Carlo: the AS-BUILT deck, with every unit-cap",
         "* instance on the inert MF= spelling (single-unit fractional mismatch on every bit -- Step 0 record",
         "* 20261130-221608-fe40fcad). Generated by run_mc_klt.py --build from the nominal body; not a design deck."],
    )


def request(netlist: str, temps: list[float], n: int, seed: int, hosts: int = 1, timeout_s: int = 180) -> dict:
    # max_workers: the worker's default pool is cpu_count // 8 (2 on a 16-vCPU
    # c7i.4xlarge), which makes a 368-draw campaign a multi-hour job; each
    # ngspice worker is pinned to one thread, so one worker per vCPU is safe.
    req = {
        "netlist": netlist,
        "engine": "ngspice",
        "backend": "batch",
        "models": {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"},
        "analysis": {"kind": "tran", "args": f"{run_mc.TRAN_STEP} {STOP_T}"},
        "corners": {"process": NOMINAL_PROCESS, "temperature_c": temps, "params": {"vdd_val": [SUPPLY_V]}},
        "monte_carlo": {"n": n, "seed": seed, "vary": "mismatch"},
        "measurements": measurements(),
        "options": {"keep_artifacts": True, "timeout_s": timeout_s, "max_workers": 16},
    }
    if hosts > 1:
        req["remote"] = {"hosts": hosts}
    return req


def cmd_build(n: int, seed: int) -> None:
    REQUEST_DIR.mkdir(parents=True, exist_ok=True)
    (REQUEST_DIR / FIXED_BODY).write_text(fixed_body_text())
    (REQUEST_DIR / CONTROL_BODY).write_text(control_body_text())
    (REQUEST_DIR / FIXED_REQUEST).write_text(json.dumps(request(FIXED_BODY, NOMINAL_TEMP_C, n, seed, hosts=2), indent=2) + "\n")
    (REQUEST_DIR / CONTROL_REQUEST).write_text(json.dumps(request(CONTROL_BODY, CONTROL_TEMP_C, n, seed), indent=2) + "\n")
    print(f"wrote {REQUEST_DIR}/{FIXED_BODY}, {CONTROL_BODY}, {FIXED_REQUEST}, {CONTROL_REQUEST} (n={n}, seed={seed})")


def request_mc(request_dir: Path, name: str) -> tuple[int, int]:
    """(n, seed) the saved request actually carries."""
    mc = json.loads((request_dir / name).read_text())["monte_carlo"]
    return int(mc["n"]), int(mc["seed"])


def validate_requests(n: int, seed: int, request_dir: Path = REQUEST_DIR) -> list[str]:
    """Problems (empty = fine) between the requested n/seed and the saved
    request files, so nothing is submitted that differs from what the caller
    asked for."""
    problems = []
    for name in (FIXED_REQUEST, CONTROL_REQUEST):
        if not (request_dir / name).exists():
            problems.append(f"{name} is missing")
            continue
        got = request_mc(request_dir, name)
        if got != (n, seed):
            problems.append(f"{name} carries n={got[0]} seed={got[1]}, but n={n} seed={seed} was requested "
                            f"(re-run --build --n {n} --seed {seed})")
    return problems


def cmd_dry_run(n: int, seed: int) -> int:
    rc = 0
    problems = validate_requests(n, seed)
    for pr in problems:
        print(f"FAIL: {pr}")
    if problems:
        return 1
    for name in (FIXED_REQUEST, CONTROL_REQUEST):
        proc = subprocess.run(klt_sim.dry_run_argv(REQUEST_DIR / name),
                              capture_output=True, text=True, timeout=300)
        try:
            out = json.loads(proc.stdout)
            units = out.get("unit_count")
        except json.JSONDecodeError:
            out, units = {}, None
        expected = len(NOMINAL_TEMP_C if name == FIXED_REQUEST else CONTROL_TEMP_C) * n
        ok = proc.returncode == 0 and units == expected
        print(f"{name}: exit {proc.returncode}, unit_count={units} (expected {expected}) -> {'OK' if ok else 'FAIL'}")
        if not ok:
            print((proc.stdout + proc.stderr)[-1500:])
            rc = 1
    return rc


def cmd_run(n: int, seed: int, wait_s: int, max_in_flight: int) -> int:
    problems = validate_requests(n, seed, REQUEST_DIR)
    if problems:
        raise SystemExit("refusing to submit (nothing sent): " + "; ".join(problems))
    record_id = evidence.new_record_id()
    out_dir = KLT_SIM_DIR / record_id
    inputs = out_dir / "inputs"
    inputs.mkdir(parents=True, exist_ok=False)
    for name in (FIXED_BODY, CONTROL_BODY, FIXED_REQUEST, CONTROL_REQUEST):
        shutil.copyfile(REQUEST_DIR / name, inputs / name)
    try:
        for name, body, temps, generate in MEMBERS:
            load_campaign_body(inputs, name, body, temps, generate, n, seed)
    except (ValueError, OSError) as err:
        raise SystemExit(f"refusing to submit: {err}") from err
    info = pdk.resolve()
    (inputs / "submitter.json").write_text(json.dumps({
        "pdk": f"{info.variant} @ {pdk.resolved_commit(info)}",
        "ngspice": toolchain._ngspice_version() or "unknown",
    }, indent=2) + "\n")
    cmd = klt_sim.batch_set_argv(
        [inputs / FIXED_REQUEST, inputs / CONTROL_REQUEST], out_dir,
        max_in_flight=max_in_flight, capacity_wait_s=wait_s)
    print(f"run id {record_id}\n$ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (out_dir / "client-stdout.json").write_text(proc.stdout)
    (out_dir / "client-stderr.txt").write_text(proc.stderr)
    print(f"klt sim exit {proc.returncode}; see {out_dir}", flush=True)
    try:
        env = json.loads(proc.stdout)
        for req in env.get("requests", []):
            print(f"  {req.get('request')}: status={req.get('status')} report={req.get('report')} error={req.get('error')}")
    except json.JSONDecodeError:
        print(proc.stderr[-2000:])
    return proc.returncode


MEMBERS = (
    (FIXED_REQUEST, FIXED_BODY, NOMINAL_TEMP_C, fixed_body_text),
    (CONTROL_REQUEST, CONTROL_BODY, CONTROL_TEMP_C, control_body_text),
)


def load_campaign_body(inputs: Path, name: str, body: str, temps: list[float],
                       generate: Callable[[], str], n: int, seed: int) -> str:
    """Bind each role to the single-array experiment described by this recorder."""
    req = json.loads((inputs / name).read_text())
    expected = request(body, temps, n, seed)
    for key in ("netlist", "models", "engine", "analysis", "corners", "monte_carlo", "measurements"):
        if req.get(key) != expected[key]:
            raise ValueError(f"{name}: saved {key} differs from the confirming campaign")
    deck = (inputs / body).read_bytes().decode("utf-8")
    # An older header can describe the same circuit. The report must still
    # match the hash of the exact submitted bytes, including that header.
    def statements(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.strip() and not line.startswith("*")]

    if statements(deck) != statements(generate()):
        raise ValueError(f"{body}: saved deck differs from the single-array {name} deck")
    return deck


def parse_report(report: dict) -> list[dict]:
    """Keep the PVT point, draw index and linearity metrics for every sample,
    including errored draws, so yield accounts for missing measurements."""
    out = []
    for c in report.get("corners", []):
        vals = {m["name"]: m.get("value") for m in c.get("measurements", [])}
        vdiff = {}
        ok = c.get("status") == "pass"
        for code in run_mc.CODES_MC:
            vp, vn = vals.get(f"vtop_p_{code}"), vals.get(f"vtop_n_{code}")
            if not (klt_sim.finite(vp) and klt_sim.finite(vn)):
                ok = False
                vdiff[code] = float("nan")
            else:
                vdiff[code] = vp - vn
        dnl, inl = run_mc.dnl_inl_from_vdiff(vdiff) if ok else (float("nan"), float("nan"))
        out.append({"process": c.get("process"), "temp_c": c.get("temperature_c"),
                    "vdd": (c.get("params") or {}).get("vdd_val"),
                    "index": (c.get("monte_carlo") or {}).get("sample_index"),
                    "dnl": dnl, "inl": inl, "joint": max(dnl, inl), "ok": ok})
    return out


def checked_draws(report: dict, deck_sha: str, temps: list[float], n: int, seed: int) -> list[dict]:
    env = report.get("environment") or {}
    if env.get("netlist_sha256") != deck_sha:
        raise ValueError("report netlist_sha256 differs from the saved deck")
    mc = env.get("monte_carlo") or {}
    if (mc.get("n"), mc.get("seed"), mc.get("vary")) != (n, seed, "mismatch"):
        raise ValueError("report Monte Carlo settings differ from the saved request")
    draws = parse_report(report)
    if not any(s["ok"] for s in draws):
        raise ValueError("zero measurable draws")
    expected = {(p, t, SUPPLY_V, i) for p in NOMINAL_PROCESS for t in temps for i in range(n)}
    observed = {(s["process"], s["temp_c"], s["vdd"], s["index"]) for s in draws}
    if observed != expected or len(draws) != len(expected):
        raise ValueError("report draw indices or PVT points differ from the saved request")
    return draws


def execution_archive(report: dict, report_dir: Path) -> bytes:
    """Verify the worker's corner decks and keep them with the collected report."""
    specs = measurements()
    names = [m["name"] for m in specs]
    expected_cards = [m["spice"].lower() for m in specs]
    expected_control = [".control", f"alterparam vdd_val={SUPPLY_V:g}", "reset", "save all",
                        f"tran {run_mc.TRAN_STEP} {STOP_T}", "quit", ".endc", ".end"]
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as decks:
        for corner in report["corners"]:
            if corner["status"] != "pass":
                continue  # No values from an errored draw enter the yield calculation.
            mc = corner["monte_carlo"]
            point = f'{corner["temperature_c"]:g}C/mc{mc["sample_index"]}'
            artifacts = corner.get("artifacts") or {}
            try:
                raw = (report_dir / artifacts["deck"]).read_bytes()
                log = (report_dir / artifacts["log"]).read_bytes()
            except (KeyError, OSError, TypeError) as err:
                raise ValueError(f"{point}: cannot read executed corner deck and log: {err}") from err
            lines = [" ".join(line.lower().split()) for line in raw.decode().splitlines()
                     if line.strip() and not line.lstrip().startswith("*")]
            # klt emits the file-scope measurement cards followed by its control
            # block. Check the whole block so a second analysis or measurement
            # cannot replace one of the requested results.
            cards = [line for line in lines if line.startswith((".meas", ".tran"))]
            control = lines[lines.index(".control"):] if ".control" in lines else []
            if cards != expected_cards or control != expected_control:
                raise ValueError(f"{point}: executed analysis or measurement cards differ from the saved request")
            if (f".param mc_sample_index={mc['sample_index']}" not in lines
                    or f".options seed={mc.get('seed')}" not in lines):
                raise ValueError(f"{point}: executed deck differs from the report's draw index or seed")
            # Collection paths can be reused. A correct deck from a later run
            # cannot authenticate older voltages that differ from its log.
            logged = measure.parse(log.decode(errors="replace"), names)
            reported = {m["name"]: m.get("value") for m in corner["measurements"]}
            if any(logged.get(name) != reported.get(name) for name in names):
                raise ValueError(f"{point}: reported measurements differ from the executed corner log")
            for suffix, contents in (("cir", raw), ("log", log)):
                decks.writestr(zipfile.ZipInfo(f"{point}.{suffix}"), contents, compress_type=zipfile.ZIP_DEFLATED)
    return archive.getvalue()


def klt_env_prose(klt_bin: Path | None) -> str:
    if not klt_bin:
        return "klt: not on PATH (no envelope could be minted)"
    ver = str(klt_bin.name)
    try:
        ver = subprocess.run([str(klt_bin), "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
        py = Path(klt_bin.read_text(errors="replace").splitlines()[0][2:].strip())
        q = "import importlib.metadata as m; print(m.version('klayout-tools'), m.version('klt-yield-native'))"
        pv = subprocess.run([str(py), "-c", q], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return f"{ver} (klt yield envelope)"
    return f"{ver} (klayout-tools {pv[0]}, klt-yield-native {pv[1]}; klt yield envelope; pin sim/yield-requirements.txt)" if len(pv) == 2 else f"{ver} (klt yield envelope)"


def run_yield(doc: dict, out_json: Path, klt_bin: Path | None) -> dict | None:
    sample_path = out_json.with_name(out_json.stem + ".samples.json")
    sample_path.write_text(json.dumps(doc, indent=2))
    if not klt_bin:
        return None
    cite = str(sample_path.resolve().relative_to(evidence.REPO_ROOT))
    proc = subprocess.run([str(klt_bin), "yield", cite, "--format", "json"], capture_output=True, text=True,
                          timeout=120, cwd=evidence.REPO_ROOT)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(f"klt yield produced no JSON (exit {proc.returncode}): {proc.stderr.strip()}", file=sys.stderr)
        return None
    if "error" in report:
        print(f"klt yield error: {report['error']}", file=sys.stderr)
        return None
    out_json.write_text(json.dumps(report, indent=2))
    return report


def provenance_for(record_id: str, netlist_text: str, submitter: dict) -> evidence.ProvenanceInfo:
    record_path = evidence.write_netlist_snapshot_text(EXPERIMENT_DIR, record_id, netlist_text)
    return evidence.ProvenanceInfo(
        record_id=record_id, record_path=record_path, netlist_sha=evidence.sha256_text(netlist_text),
        pdk_line=submitter.get("pdk") or "unknown",
        ng_version=submitter.get("ngspice") or "unknown",
    )


def cmd_record(run_dir: Path, note: str, supersedes: str, klt_bin: Path | None,
               nominal_report: Path | None = None, control_report: Path | None = None) -> int:
    """Publish one immutable set of artifacts per run ID, with the record written last."""
    run_dir = run_dir.resolve()
    record_id = run_dir.name
    outputs = [EXPERIMENT_DIR / "records" / f"{record_id}.md",
               EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice",
               YIELD_DIR / f"{record_id}.samples.json", YIELD_DIR / f"{record_id}.json"]
    # The output ID is shared even by different run directories with the same
    # basename. Lock the experiment directory without creating a stale lockfile.
    with ExitStack() as lock, ExitStack() as rollback:
        fd = os.open(EXPERIMENT_DIR, os.O_RDONLY)
        lock.callback(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        for path in outputs:
            if path.exists():
                raise SystemExit(f"refusing to replace {path.name}; use a fresh run ID and --supersedes {record_id}")
        for path in outputs:
            rollback.callback(path.unlink, missing_ok=True)
        rc = _record(run_dir, note, supersedes, klt_bin, nominal_report, control_report, rollback)
        rollback.pop_all()
        return rc


def _record(run_dir: Path, note: str, supersedes: str, klt_bin: Path | None,
            nominal_report: Path | None, control_report: Path | None, rollback: ExitStack) -> int:
    """Mint the record. Report sources, in order: explicit --nominal-report /
    --control-report (what `klt sim --attach` collects, one file per job), else
    the `--batch-set` envelope the client wrote to client-stdout.json."""
    inputs = run_dir / "inputs"
    if not inputs.is_dir():
        raise SystemExit("missing original inputs/ snapshot; legacy jobs cannot confirm the single-array campaign")
    if nominal_report and control_report:
        reports = {"mc_fixed": nominal_report, "mc_mf": control_report}
    else:
        env = json.loads((run_dir / "client-stdout.json").read_text())
        reports = {}
        for req in env.get("requests", []):
            stem = Path(str(req.get("request", ""))).name.replace(".request.json", "")
            reports[stem] = Path(req["report"]) if req.get("report") else None
    samples, runs, decks, attachments = {}, {}, {}, {}
    try:
        host_file = inputs / "submitter.json"
        submitter = json.loads(host_file.read_text()) if host_file.exists() else {}
        n_req, seed = request_mc(inputs, FIXED_REQUEST)
        for name, body, temps, generate in MEMBERS:
            stem = name.removesuffix(".request.json")
            decks[stem] = load_campaign_body(inputs, name, body, temps, generate, n_req, seed)
            path = reports.get(stem)
            if not path:
                raise ValueError(f"missing {stem} report")
            raw = path.read_bytes()
            report = json.loads(raw)
            try:
                samples[stem] = checked_draws(report, evidence.sha256_text(decks[stem]), temps, n_req, seed)
                attachments[run_dir / stem / "execution.zip"] = execution_archive(report, path.parent)
            except ValueError as err:
                raise ValueError(f"{stem}: {err}") from err
            runs[stem] = klt_sim.run_info(report)
            dest = run_dir / stem / "report.json"
            if path.resolve() != dest.resolve():
                attachments[dest] = raw
    except (ValueError, KeyError, OSError) as err:
        raise SystemExit(f"refusing to record: {err}") from err
    fixed, control = samples["mc_fixed"], samples["mc_mf"]
    matched = [s for s in fixed if s["temp_c"] in CONTROL_TEMP_C]
    if not any(s["ok"] for s in matched):
        raise SystemExit("refusing to record: mc_fixed has zero measurable draws at the control PVT point")
    for dest, raw in attachments.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if dest.read_bytes() != raw:
                raise SystemExit(f"refusing to replace {dest}; use a fresh run ID")
            continue
        with dest.open("xb") as out:
            rollback.callback(dest.unlink, missing_ok=True)
            out.write(raw)
    fixed_ok = [s for s in fixed if s["ok"]]
    control_ok = [s for s in control if s["ok"]]
    record_id = run_dir.name
    prov = provenance_for(record_id, decks["mc_fixed"], submitter)
    YIELD_DIR.mkdir(parents=True, exist_ok=True)
    yield_json = YIELD_DIR / f"{record_id}.json"

    nominal_corners = sorted({f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" for s in fixed})
    control_corners = sorted({f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" for s in control})
    per_point = {pt: sum(1 for s in fixed if f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" == pt) for pt in nominal_corners}
    desc = (
        "the as-built MF={wt} m={wt} deck (every CDAC MC record before issue #1118; single-unit "
        "fractional mismatch on every bit per Step 0 record 20261130-221608-fe40fcad)"
    )
    doc = {"measurements": []}
    for metric in ("dnl", "inl", "joint"):
        pooled = {
            "name": f"sampled_{metric}_max_lsb_pooled", "unit": "LSB",
            "samples": [s[metric] if s["ok"] else None for s in fixed],
            "limits": {"min": -TARGET_LIMIT_LSB, "max": TARGET_LIMIT_LSB, "target_yield": TARGET_YIELD},
            "source_corners": nominal_corners,
        }
        doc["measurements"].append(pooled)
        for temp in NOMINAL_TEMP_C:
            point = {
                **pooled, "name": f"sampled_{metric}_max_lsb_{temp:g}c",
                "source_corners": [f"{NOMINAL_PROCESS[0]}/{temp}C/vdd={SUPPLY_V}"],
                "samples": [s[metric] if s["ok"] else None for s in fixed if s["temp_c"] == temp],
            }
            if temp in CONTROL_TEMP_C:
                point["negative_control"] = {
                    "samples": [s[metric] if s["ok"] else None for s in control], "description": desc,
                }
            doc["measurements"].append(point)
    yield_report = run_yield(doc, yield_json, klt_bin)

    def stats(vals):
        return (statistics.fmean(vals), statistics.stdev(vals) if len(vals) > 1 else float("nan"), min(vals), max(vals))

    d_all = [s["dnl"] for s in fixed_ok]
    i_all = [s["inl"] for s in fixed_ok]
    d_ctl = [s["dnl"] for s in control_ok]
    i_ctl = [s["inl"] for s in control_ok]
    n_total = len(fixed)
    executing = klt_sim.executing_environment(prov, runs.values())

    L: list[str] = []
    a = L.append
    a(f"# Monte Carlo record {record_id}")
    a("")
    a(f"- **Record ID**: {record_id}")
    a(
        f"- **Claim**: issue #1118's campaign criterion `<= +-{TARGET_LIMIT_LSB:g} LSB` (the former DRAFT INL/DNL value; "
        "`spec/target-spec.md#target-table` now lists DR-007's `<= +-2.0 LSB` candidate, NOT ratified, and this record "
        "does not test that candidate) evaluated on the `mult=`-weighted CDAC deck (issue #1118 fix, commit b92a8012) at the "
        f"as-built 1.9000 um plate. INL covers {len(run_mc.CODES_MC)} of 512 sub-array codes. DNL covers the "
        f"{len(run_mc.ADJACENT_PAIRS_MC)} adjacent pairs in that set. Joint yield counts draws meeting both sampled limits. "
        "Full-code and end-to-end ADC linearity remain open."
    )
    a(f"- **Supersedes**: {supersedes or 'none. First fleet campaign of this deck; the local-campaign records stay as evidence of the as-built (MF=) deck.'}")
    a(
        "- **Netlist provenance**: schematic, generated (`sim/cdac-array-transfer/gen_fragment.py` via "
        f"`run_mc_klt.py --build`; saved body `klt-sim/{record_id}/inputs/{FIXED_BODY}`, unit-cap form `{gen_fragment.cap_params(1)}`); "
        f"per-draw metric `run_mc.dnl_inl_from_vdiff` over codes {run_mc.CODES_MC}"
    )
    a(
        f"- **Statistical convention**: `klt sim` monte_carlo n={sorted(set(per_point.values()))} per PVT point, "
        f"seed {seed} (klt derives per-sample seeds, `monte_carlo` block in the request), vary=mismatch, "
        f"PVT points {nominal_corners} ({len(nominal_corners)} temperature x 1 supply x `{NOMINAL_PROCESS[0]}`); samples are "
        "graded per point and pooled across the three temperatures (`source_corners`). Process axis limited to the typical corner: the "
        "ss/ff/sf/fs `_mm` sections are not in this campaign; the deterministic PVT axis for this DUT is covered by the 9-point "
        "transfer sweep (record 20261001-120402-d24f700)."
    )
    a(
        f"- **N justification**: {len(fixed)} pooled draws per measurement ({sorted(set(per_point.values()))} per PVT point). "
        "`klt yield`'s own sample-size verdict is reported below (required_n for the +-1 % interval and required_n_for_target "
        "for the 0.99 lower-bound claim at 95 % confidence); 368 per point is the count the as-built record's envelope named, "
        "and the verdict is read, not assumed."
    )
    a(
        f"- **Negative control**: {len(control)} draws of {desc} at {control_corners}, seed {seed}. `klt yield` verdict "
        "uses nominal draws at that same PVT point. The DNL and INL comparisons must both read `detected`. "
        "The joint row also reports its control verdict."
    )
    if note:
        a(f"- **Note**: {note}")
    a("- **Bit-weight cross-check** (Step 0 record `20261130-222103-8c4420e3`, tt_mm/27 °C): "
      "the Step 0 model (open_pdks `f6eeac7`) had `sw_mm_cmim = 0.47 %·um`. "
      "Its measured unit spread was 0.0198877 fF. Independent units predict "
      "sqrt(256) × 0.0198877 = 0.3182 fF for the MSB. The fixed generator measured "
      "0.315782 fF (measured/predicted 0.992). This checks the card's capacitance scaling. "
      "The transfer and yield tables below use this run's reported voltages.")
    a("")
    a("## Sampled DNL and INL peaks per draw (nominal deck, pooled over PVT points)")
    a("")
    a("| statistic | N used / N | mean (LSB) | stdev (LSB) | min (LSB) | max (LSB) | draws over the +-1 LSB limit |")
    a("|---|---|---|---|---|---|---|")
    for name, vals in (("sampled max\\|DNL\\|", d_all), ("sampled max\\|INL\\|", i_all)):
        m, sd, lo, hi = stats(vals)
        a(f"| {name} | {len(vals)} / {n_total} | {m:.4f} | {sd:.4f} | {lo:.4f} | {hi:.4f} | {sum(1 for v in vals if v > TARGET_LIMIT_LSB)} |")
    a("")
    a("## Negative control (as-built MF= deck, same N and seed at the nominal point)")
    a("")
    a("| statistic | N used / N | mean (LSB) | stdev (LSB) | min (LSB) | max (LSB) | draws over the +-1 LSB limit |")
    a("|---|---|---|---|---|---|---|")
    for name, vals in (("sampled max\\|DNL\\|", d_ctl), ("sampled max\\|INL\\|", i_ctl)):
        m, sd, lo, hi = stats(vals)
        a(f"| {name} | {len(vals)} / {len(control)} | {m:.4f} | {sd:.4f} | {lo:.4f} | {hi:.4f} | {sum(1 for v in vals if v > TARGET_LIMIT_LSB)} |")
    a("")
    a("## Sampled peaks at each PVT point (nominal deck)")
    a("")
    a("| PVT point | N used / N | max\\|DNL\\| mean (LSB) | max\\|DNL\\| stdev | max\\|INL\\| mean (LSB) | max\\|INL\\| stdev |")
    a("|---|---|---|---|---|---|")
    for pt in nominal_corners:
        sub = [s for s in fixed if f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" == pt]
        subok = [s for s in sub if s["ok"]]
        if len(subok) > 1:
            dm, ds, _, _ = stats([s["dnl"] for s in subok])
            im, is_, _, _ = stats([s["inl"] for s in subok])
            a(f"| {pt} | {len(subok)} / {len(sub)} | {dm:.4f} | {ds:.4f} | {im:.4f} | {is_:.4f} |")
        else:
            a(f"| {pt} | {len(subok)} / {len(sub)} | n/a | n/a | n/a | n/a |")
    a("")
    a("## Sampled-code yield (`klt yield`)")
    a("")
    if yield_report:
        a(
            f"Against issue #1118's campaign criterion (`<= +-{TARGET_LIMIT_LSB:g} LSB`, the former DRAFT INL/DNL value; the current "
            "DRAFT row is DR-007's `<= +-2.0 LSB` candidate and is not what is tested here), "
            f"target_yield={TARGET_YIELD:g}, 95% confidence. INFORMATIONAL toward a future ratification decision record, "
            f"NOT a pass/fail against a ratified line. The composite ENOB estimate (DR-007) uses a mismatch INL from this deck form. Full JSON: `sim/cdac-array-transfer/yield-reports/{record_id}.json`, "
            f"samples `{record_id}.samples.json`."
        )
        a("")
        a("The joint measurement grades the larger absolute peak for each individual draw across the sampled codes and transitions.")
        a("")
        a("| measurement | n | yield (empirical, 95% CI) | Cpk | sigma-to-spec | sample-size verdict | negative control (yield, CI, verdict) |")
        a("|---|---|---|---|---|---|---|")
        for m in yield_report.get("measurements", []):
            emp = (m.get("yield") or {}).get("empirical") or {}
            ci = emp.get("confidence_interval") or {}
            cap = m.get("capability") or {}
            ss = m.get("sample_size") or {}
            nc = m.get("negative_control") or {}
            ncy = ((nc.get("yield") or {}).get("empirical") or {})
            ncci = ncy.get("confidence_interval") or {}
            comparison = (f"{ncy.get('estimate', float('nan')):.4f} [{ncci.get('low', float('nan')):.4f}, "
                          f"{ncci.get('high', float('nan')):.4f}] **{nc.get('verdict')}**" if nc else "—")
            a(
                f"| `{m.get('name')}` | {m.get('n')} | {emp.get('estimate', float('nan')):.4f} [{ci.get('low', float('nan')):.4f}, "
                f"{ci.get('high', float('nan')):.4f}] | {cap.get('cpk')} | {cap.get('sigma_to_spec')} | {ss.get('verdict')} "
                f"(required_n={ss.get('required_n')}, required_n_for_target={ss.get('required_n_for_target')}, method={ss.get('method')}) | "
                f"{comparison} |"
            )
        a("")
        for w in yield_report.get("warnings", []):
            a(f"- klt yield warning: {w}")
        for m in yield_report.get("measurements", []):
            for w in m.get("warnings", []):
                a(f"- klt yield warning (`{m.get('name')}`): {w}")
        a("")
    else:
        a("The yield tool produced no envelope for these samples. The sample file is available for inspection.")
        a("")
    a("## Interpretation (checked against the tables above)")
    a("")
    dm, ds, _, dhi = stats(d_all)
    im, is_, _, ihi = stats(i_all)
    cdm, cds, _, cdhi = stats(d_ctl)
    cim, cis, _, cihi = stats(i_ctl)
    a(
        f"1. On the `mult=`-weighted deck at the as-built 1.9000 um plate, pooled over {nominal_corners}, sampled max|DNL| is "
        f"{dm:.4f} +- {ds:.4f} LSB (mean +- stdev, worst draw {dhi:.4f}) and sampled max|INL| {im:.4f} +- {is_:.4f} LSB (worst {ihi:.4f}); "
        f"{sum(1 for v in d_all if v > TARGET_LIMIT_LSB)} of {len(d_all)} draws exceed +-{TARGET_LIMIT_LSB:g} LSB on DNL and "
        f"{sum(1 for v in i_all if v > TARGET_LIMIT_LSB)} on INL."
    )
    a(
        f"2. The as-built `MF=` deck under the same N and seed at {control_corners} gives "
        f"sampled max|DNL| {cdm:.4f} +- {cds:.4f} LSB (worst {cdhi:.4f}) and sampled max|INL| {cim:.4f} +- {cis:.4f} LSB (worst {cihi:.4f}); "
        f"{sum(1 for v in d_ctl if v > TARGET_LIMIT_LSB)} of {len(d_ctl)} and {sum(1 for v in i_ctl if v > TARGET_LIMIT_LSB)} of {len(i_ctl)} "
        "draws exceed the limit. The control keeps the `MF=` spelling the earlier records used but in the single-array form, so "
        "it differs from them in the array form too; the `mult=`-vs-`MF=` contrast above is within one array form."
    )
    if yield_report:
        vs = [(m.get("name"), (m.get("negative_control") or {}).get("verdict"), (m.get("sample_size") or {}).get("verdict"))
              for m in yield_report["measurements"]]
        a(
            f"3. `klt yield`: sample-size verdicts {[(n, v) for n, _, v in vs]}; negative-control verdicts "
            f"{[(n, v) for n, v, _ in vs if v]} (matched PVT point)."
        )
    a(
        "4. Scope: array-only, 9-bit sub-array, DNL/INL in ratified ADC LSB (run_mc.py UNITS note); process axis at the typical "
        "corner only; the per-draw metric and code set are run_mc.py's, but this deck holds one P/N array per draw (codes in "
        "time slots) where the local-campaign records used a separate array per code, so the two differ in that respect "
        "as well as in the `mult=`/`MF=` spelling and are not a like-for-like comparison."
    )
    a("")
    a("## Commands (cold start)")
    a("")
    a("```sh")
    a(f"python3 sim/cdac-array-transfer/run_mc_klt.py --build --n {n_req} --seed {seed}")
    a(f"python3 sim/cdac-array-transfer/run_mc_klt.py --dry-run --n {n_req} --seed {seed}")
    a(f"python3 sim/cdac-array-transfer/run_mc_klt.py --run --n {n_req} --seed {seed} --wait-for-capacity 600")
    a("# Use the run directory printed by --run. For manual collection, pass both matching --*-report paths.")
    a("python3 sim/cdac-array-transfer/run_mc_klt.py --record --run-dir sim/cdac-array-transfer/klt-sim/<run-id>")
    a("```")
    a("")
    a(
        f"Raw evidence (append-only): `sim/cdac-array-transfer/klt-sim/{record_id}/` -- the two member reports "
        "`mc_fixed/report.json` and `mc_mf/report.json` (per-sample measurements, worker environment, job id), plus the "
        "batch-set client envelope when submitted as a set. Each member's `execution.zip` preserves the verified "
        "corner decks and measurement logs by temperature and draw index. The submitted bodies and requests are under `inputs/`."
    )
    a("")
    a(executing["note"])
    a("")
    L.extend(evidence.environment_block(
        pdk_line=executing["pdk"], ngspice_line=executing["ngspice"], netlist_sha256=prov.netlist_sha,
        extra={
            **executing["attribution_extra"],
            **{f"{stem} worker jobs": ", ".join(j["job_id"] for j in info["jobs"]) or "unreported"
               for stem, info in runs.items()},
            "klt": klt_env_prose(klt_bin),
            "MC seed": str(seed),
            "Control netlist sha256": f"`{evidence.sha256_text(decks['mc_mf'])}`",
        },
    ))
    a("")
    L.extend(evidence.footer_lines("sim/cdac-array-transfer/run_mc_klt.py", supersedes))
    evidence.close_record(prov, L, "Record")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="CDAC DNL/INL Monte Carlo via klt sim on the batch fleet (issue #1118)")
    ap.add_argument("--build", action="store_true", help="write the request bodies and request JSON files")
    ap.add_argument("--dry-run", action="store_true", help="klt sim --dry-run on both requests and check unit_count")
    ap.add_argument("--run", action="store_true", help="submit both requests to the batch fleet and collect")
    ap.add_argument("--record", action="store_true", help="mint the record from a collected run")
    ap.add_argument("--run-dir", type=Path, default=None)
    ap.add_argument("--nominal-report", type=Path, default=None,
                    help="report.json collected by `klt sim --attach` for the nominal job (with --control-report)")
    ap.add_argument("--control-report", type=Path, default=None,
                    help="report.json collected by `klt sim --attach` for the control job (with --nominal-report)")
    ap.add_argument("--n", type=int, default=DEFAULT_N)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--wait-for-capacity", type=int, default=600)
    ap.add_argument("--max-in-flight", type=int, default=2)
    ap.add_argument("--klt-yield-bin", type=Path, default=KLT_YIELD and Path(KLT_YIELD),
                    help="klt binary with the native yield extension (default: klt on PATH)")
    ap.add_argument("--note", default="")
    evidence.add_supersedes_argument(ap)
    args = ap.parse_args()
    if args.build:
        cmd_build(args.n, args.seed)
    if args.dry_run:
        return cmd_dry_run(args.n, args.seed)
    if args.run:
        return cmd_run(args.n, args.seed, args.wait_for_capacity, args.max_in_flight)
    if args.record:
        if not args.run_dir:
            ap.error("--record needs --run-dir")
        if (args.nominal_report is None) != (args.control_report is None):
            ap.error("--nominal-report and --control-report go together")
        return cmd_record(args.run_dir, args.note, args.supersedes, args.klt_yield_bin,
                          args.nominal_report, args.control_report)
    if not any((args.build, args.dry_run, args.run, args.record)):
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
