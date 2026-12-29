#!/usr/bin/env python3
"""CDAC DNL/INL Monte Carlo campaign through `klt sim` on the batch fleet --
issue #1118's single-array experiment for the `mult=`-weighted deck.
The shipped inputs are diagnostic. At 125 °C the disabled control exceeds
the INL budget. See #1230 and the README before planning a confirming run.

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

CAMPAIGN AND CONTROLS. `mc_fixed.request.json` runs the
generator's deck (since b92a8012 `mult={wt} m={wt}`) at the mismatch
corners. `mc_mf.request.json` applies the legacy `MF={wt} m={wt}` spelling to
the same single-array circuit. Step 0 measured single-unit fractional mismatch
with that spelling on open_pdks f6eeac7 and ngspice 47. The earlier per-code
simulations used c6d73a3 and ngspice 46.
`klt yield` must report the control `detected` (its Clopper-Pearson yield
interval disjoint from the nominal's) for both marginal metrics, with every
requested legacy control draw measurable.
The third request, mc_zero, checks for repeatable peaks with mismatch disabled
within the deterministic error budget on the fixed deck at each graded temperature. The enabled
DNL and INL peaks must each vary across seeds at every graded temperature.

PVT. Shared seeds pair the two controls with the nominal member at 27 °C.
Confidence intervals use the draws at each temperature. The pooled pass
fraction is descriptive because each temperature repeats the same seeds.
The per-draw metric is unchanged from run_mc.py, whose
UNITS / scope note applies verbatim (array-only, 9-bit sub-array, ratified
ADC LSB).
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import evidence, klt_sim, measure, pdk, toolchain  # noqa: E402
import gen_fragment  # noqa: E402
import run_mc  # noqa: E402
from record_ids import reserve_record  # noqa: E402

EXPERIMENT_DIR = Path(__file__).resolve().parent
REQUEST_DIR = EXPERIMENT_DIR / "testbench" / "klt"
KLT_SIM_DIR = EXPERIMENT_DIR / "klt-sim"
YIELD_DIR = EXPERIMENT_DIR / "yield-reports"
STOP_T = f"{gen_fragment.sequential_stop_time_ns(len(run_mc.CODES_MC)):g}n"
FIXED_BODY = "mc_body.spice"
CONTROL_BODY = "mc_body_mf.spice"
FIXED_REQUEST = "mc_fixed.request.json"
CONTROL_REQUEST = "mc_mf.request.json"
ZERO_REQUEST = "mc_zero.request.json"
STEP_ZERO_PDK = "sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
ZERO_DRAWS = 2
NOMINAL_PROCESS = ["tt_mm"]
NOMINAL_TEMP_C = [-40.0, 27.0, 125.0]
CONTROL_TEMP_C = [27.0]
SUPPLY_V = run_mc.NOMINAL_SUPPLY_V
GRADING_LSB_V = 2 * SUPPLY_V / (2 ** 10)  # 3.515625 mV exact ratified formula (2*V_REF/2^10); display rounds to 3.5156 mV
DEFAULT_N = 368
DEFAULT_SEED = 1
TARGET_LIMIT_LSB = run_mc.CAMPAIGN_LIMIT_LSB
LOG_TEMP_RE = re.compile(r"^Doing analysis at TEMP = (\S+)", re.M)
# Allow up to one quarter of the campaign's 1 LSB limit for deterministic error.
ZERO_PEAK_LIMIT_LSB = 0.25
TARGET_YIELD = 0.99
MIN_YIELD_SAMPLES = 2  # hard floor for nominal and control intervals in klt 0.8.0
KLT_YIELD = shutil.which("klt") and Path(shutil.which("klt"))
UNRUN_DRAW_CODES = frozenset({
    "batch_job_failed", "batch_job_interrupted", "batch_job_timeout", "batch_poll_timeout",
    "budget_exceeded", "lost_shard", "orphaned", "timeout_budget_unreachable",
})


def measurements() -> list[dict]:
    return [
        {"name": f"vtop_{s}_{c}", "unit": "V",
         "spice": f".meas tran vtop_{s}_{c} FIND v(top_{s}) AT={gen_fragment.slot_measure_time_ns(k):g}n"}
        for k, c in enumerate(run_mc.CODES_MC) for s in "pn"
    ]


def _body(text: str, head: list[str]) -> str:
    # A batch worker stages every body as netlist.cir. Emit the circuit's
    # fingerprint from inside that body so the ngspice log identifies it.
    marker = "cdac_body_" + evidence.sha256_text(text.rstrip())
    header = "\n".join(head + [f"* gen_fragment.gen_sequential_fragment(run_mc.CODES_MC), {len(run_mc.CODES_MC)} codes in one array; klt sim supplies",
                                "* the .lib section, .temp, .options seed, tran and .meas cards and alters the",
                                "* top-level vdd_val below per corner.", "",
                                f".param vdd_val = {SUPPLY_V}", ""])
    stamp = f".meas tran {marker} FIND v(vdd) AT={gen_fragment.slot_measure_time_ns(0):g}n"
    return f"{header}{text.rstrip()}\n{stamp}\n"


def fixed_body_text() -> str:
    return _body(
        gen_fragment.gen_sequential_fragment(run_mc.CODES_MC),
        ["* CDAC array transfer fragment for the issue #1118 fleet Monte Carlo (nominal deck).",
         f"* Unit-cap form as emitted by gen_fragment.cap_params: {gen_fragment.cap_params(1)}."],
    )


def control_body_text() -> str:
    """Single-array control using the historical unit-cap `MF=` spelling.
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
        ["* Single-array negative control using the legacy MF= spelling on every unit-cap instance.",
         "* Step 0 (20261130-221608-fe40fcad) measured single-unit fractional mismatch with MF= on",
         "* open_pdks f6eeac7 and ngspice 47. Generated from the nominal body by run_mc_klt.py --build."],
    )


def request(netlist: str, temps: list[float], n: int, seed: int, hosts: int = 1, timeout_s: int = 180,
            mismatch_scale: int = 1) -> dict:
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
        "monte_carlo": {"n": n, "seed": seed, "vary": "mismatch", "seed_scope": "shared",
                        "seed_mode": "sequential", "mismatch_scale": mismatch_scale},
        "measurements": measurements(),
        "options": {"keep_artifacts": True, "timeout_s": timeout_s, "max_workers": 16},
    }
    if hosts > 1:
        req["remote"] = {"hosts": hosts}
    return req


MEMBERS = (
    (FIXED_REQUEST, FIXED_BODY, NOMINAL_TEMP_C, fixed_body_text),
    (CONTROL_REQUEST, CONTROL_BODY, CONTROL_TEMP_C, control_body_text),
    (ZERO_REQUEST, FIXED_BODY, NOMINAL_TEMP_C, fixed_body_text),
)


def member_request(name: str, body: str, temps: list[float], n: int, seed: int) -> dict:
    return request(body, temps, ZERO_DRAWS if name == ZERO_REQUEST else n, seed,
                   hosts=2 if name == FIXED_REQUEST else 1, mismatch_scale=int(name != ZERO_REQUEST))


def cmd_build(n: int, seed: int) -> None:
    REQUEST_DIR.mkdir(parents=True, exist_ok=True)
    (REQUEST_DIR / FIXED_BODY).write_text(fixed_body_text())
    (REQUEST_DIR / CONTROL_BODY).write_text(control_body_text())
    for name, body, temps, _ in MEMBERS:
        req = member_request(name, body, temps, n, seed)
        (REQUEST_DIR / name).write_text(json.dumps(req, indent=2) + "\n")
        print(f"wrote {name} ({req['monte_carlo']})")


def request_mc(request_dir: Path, name: str) -> tuple[int, int]:
    """(n, seed) the saved request actually carries."""
    mc = json.loads((request_dir / name).read_text())["monte_carlo"]
    return int(mc["n"]), int(mc["seed"])


def validate_requests(n: int, seed: int, request_dir: Path = REQUEST_DIR) -> list[str]:
    """Problems (empty = fine) between the requested n/seed and the saved
    request files, so nothing is submitted that differs from what the caller
    asked for."""
    problems = []
    for name, _, _, _ in MEMBERS:
        if not (request_dir / name).exists():
            problems.append(f"{name} is missing")
            continue
        got = request_mc(request_dir, name)
        expected_n = ZERO_DRAWS if name == ZERO_REQUEST else n
        if got != (expected_n, seed):
            problems.append(f"{name} carries n={got[0]} seed={got[1]}, but n={expected_n} seed={seed} was requested "
                            f"(re-run --build --n {n} --seed {seed})")
    return problems


def cmd_dry_run(n: int, seed: int) -> int:
    rc = 0
    problems = validate_requests(n, seed)
    for pr in problems:
        print(f"FAIL: {pr}")
    if problems:
        return 1
    for name, _, temps, _ in MEMBERS:
        proc = subprocess.run(klt_sim.dry_run_argv(REQUEST_DIR / name),
                              capture_output=True, text=True, timeout=300)
        try:
            out = json.loads(proc.stdout)
            units = out.get("unit_count")
        except json.JSONDecodeError:
            out, units = {}, None
        expected = len(temps) * (ZERO_DRAWS if name == ZERO_REQUEST else n)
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
    with reserve_record(EXPERIMENT_DIR, record_id):
        inputs.mkdir(parents=True, exist_ok=False)
    for name in (FIXED_BODY, CONTROL_BODY, *(name for name, _, _, _ in MEMBERS)):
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
        [inputs / name for name, _, _, _ in MEMBERS], out_dir,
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


def load_campaign_body(inputs: Path, name: str, body: str, temps: list[float],
                       generate: Callable[[], str], n: int, seed: int) -> tuple[str, dict]:
    """Bind each role to the single-array experiment described by this recorder."""
    req = json.loads((inputs / name).read_text())
    expected = member_request(name, body, temps, n, seed)
    for key in ("netlist", "models", "engine", "analysis", "corners", "monte_carlo", "measurements"):
        if req.get(key) != expected[key]:
            raise ValueError(f"{name}: saved {key} differs from the single-array campaign")
    deck = (inputs / body).read_bytes().decode("utf-8")
    # An older header can describe the same circuit. The report must still
    # match the hash of the exact submitted bytes, including that header.
    def statements(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.strip() and not line.startswith("*")]

    if statements(deck) != statements(generate()):
        raise ValueError(f"{body}: saved deck differs from the single-array {name} deck")
    return deck, req["monte_carlo"]


def _half_ulp(token: str) -> float:
    """Half a unit in the last decimal place printed by ngspice."""
    exponent = Decimal(token).as_tuple().exponent
    return float(f"5e{exponent - 1}")


def rounding_uncertainty_lsb(half: dict[int, float], lsb_v: float = GRADING_LSB_V) -> tuple[float, float]:
    """Worst-case DNL and INL peak error (ADC LSB) from voltage print rounding.

    `half[code]` is the summed half-step of that code's P and N plate voltages.
    """
    lo, hi = run_mc.ENDPOINT_LO, run_mc.ENDPOINT_HI
    dnl = max((half[c1] + half[c2] for c1, c2 in run_mc.ADJACENT_PAIRS_MC), default=0.0)
    inl = max((half[c] + (1 - f) * half[lo] + f * half[hi]
               for c in run_mc.CODES_MC for f in [(c - lo) / (hi - lo)]), default=0.0)
    return dnl / lsb_v, inl / lsb_v


def _metric_decision(value: float, uncertainty: float, limit_lsb: float) -> str:
    """Classify a non-negative peak metric against `limit_lsb` using its rounding interval."""
    if value + uncertainty < limit_lsb:
        return "pass"
    if value - uncertainty > limit_lsb:
        return "fail"
    return "ambiguous"


def peaks_resolved_apart(peaks: list[tuple[float, float]]) -> bool:
    """True when some two (value, rounding half-width) peaks differ by more than their intervals allow."""
    return len(peaks) > 1 and max(v - u for v, u in peaks) > min(v + u for v, u in peaks)


def parse_draw(c: dict, logged: dict[str, str], limit_lsb: float = TARGET_LIMIT_LSB) -> dict:
    """Grade each metric using the precision of this draw's verified plate voltages."""
    vals = {m["name"]: m.get("value") for m in c.get("measurements", [])}
    vdiff, half = {}, {}
    measured = c.get("status") == "pass"
    for code in run_mc.CODES_MC:
        vp, vn = vals.get(f"vtop_p_{code}"), vals.get(f"vtop_n_{code}")
        if not measured or not (klt_sim.finite(vp) and klt_sim.finite(vn)):
            measured = False
            break
        vdiff[code] = vp - vn
        half[code] = _half_ulp(logged[f"vtop_p_{code}"]) + _half_ulp(logged[f"vtop_n_{code}"])
    if measured:
        dnl, inl = run_mc.dnl_inl_from_vdiff(vdiff, lsb_v=GRADING_LSB_V)
        u_dnl, u_inl = rounding_uncertainty_lsb(half, lsb_v=GRADING_LSB_V)
        d_dnl = _metric_decision(dnl, u_dnl, limit_lsb)
        d_inl = _metric_decision(inl, u_inl, limit_lsb)
        if d_dnl == "fail" or d_inl == "fail":
            d_joint = "fail"
        elif d_dnl == "pass" and d_inl == "pass":
            d_joint = "pass"
        else:
            d_joint = "ambiguous"
        uncertainty = {"dnl": u_dnl, "inl": u_inl}
        decisions = {"dnl": d_dnl, "inl": d_inl, "joint": d_joint}
        decided = {m: decisions[m] != "ambiguous" for m in ("dnl", "inl", "joint")}
        ambiguous_by_metric = {m: decisions[m] == "ambiguous" for m in ("dnl", "inl", "joint")}
    else:
        dnl, inl = float("nan"), float("nan")
        uncertainty = {"dnl": float("nan"), "inl": float("nan")}
        decided = {"dnl": False, "inl": False, "joint": False}
        ambiguous_by_metric = {"dnl": False, "inl": False, "joint": False}
    return {"process": c.get("process"), "temp_c": c.get("temperature_c"),
            "vdd": (c.get("params") or {}).get("vdd_val"),
            "index": (c.get("monte_carlo") or {}).get("sample_index"),
            "dnl": dnl, "inl": inl, "joint": max(dnl, inl),
            # Worst-case print-rounding half-width of each peak (ADC LSB).
            "u_dnl": uncertainty["dnl"], "u_inl": uncertainty["inl"],
            "measured": measured, "decided": decided,
            "ambiguous_by_metric": ambiguous_by_metric,
            "ok": all(decided.values()), "ambiguous": any(ambiguous_by_metric.values())}


def verify_report(report: dict, deck_sha: str, temps: list[float], settings: dict) -> None:
    n = settings["n"]
    env = report.get("environment") or {}
    if env.get("netlist_sha256") != deck_sha:
        raise ValueError("report netlist_sha256 differs from the saved deck")
    mc = env.get("monte_carlo") or {}
    # family_mismatch describes PDK capabilities. All other MC fields in
    # these requests affect sampling or identify the switch ngspice used.
    reported_settings = {k: v for k, v in mc.items() if k != "family_mismatch"}
    if reported_settings != {**settings, "mismatch_param": "mc_mm_switch"}:
        raise ValueError("report Monte Carlo settings differ from the saved request")
    corners = report["corners"]
    expected = {(p, t, SUPPLY_V, i) for p in NOMINAL_PROCESS for t in temps for i in range(n)}
    observed = {(c.get("process"), c.get("temperature_c"), (c.get("params") or {}).get("vdd_val"),
                 (c.get("monte_carlo") or {}).get("sample_index")) for c in corners}
    if observed != expected or len(corners) != len(expected):
        raise ValueError("report draw indices or PVT points differ from the saved request")
    for c in corners:
        draw = c["monte_carlo"]
        # KLT's unrun error placeholders omit the per-draw execution scale.
        keys = ("seed_scope", "seed_mode")
        if ("mismatch_scale" in draw or c.get("status") != "error"
                or not any(d.get("code") in UNRUN_DRAW_CODES for d in (c.get("diagnostics") or []))):
            keys += ("mismatch_scale",)
        if (any(draw.get(k) != settings[k] for k in keys)
                or draw.get("seed") != settings["seed"] + draw["sample_index"]):
            raise ValueError("draw Monte Carlo settings differ from the saved request")


def verify_corner_deck(text: str, corner: dict, body: str, settings: dict,
                       cards: list[str], control: list[str]) -> Path:
    """Verify the complete wrapper around the single staged CDAC body."""
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip() and not line.lstrip().startswith("*")]
    mc = corner["monte_carlo"]
    point = f'{corner["temperature_c"]:g}C/mc{mc["sample_index"]}'
    if len(lines) != 8 + len(cards) + len(control):
        raise ValueError(f"{point}: executed deck has missing or extra cards")

    lib, inc, temp = (shlex.split(lines[i]) for i in (4, 5, 7))
    model_path = Path("sky130A/libs.tech/combined/sky130.lib.spice")
    if (len(lib) != 3 or lib[0] != ".lib"
            or Path(lib[1]).parts[-len(model_path.parts):] != model_path.parts or lib[2] != corner["process"]):
        raise ValueError(f"{point}: executed model library or section differs from the saved request")
    # Batch workers stage the body as netlist.cir. Its fingerprint is
    # emitted by the .meas in the included body and checked in the log.
    if len(inc) != 2 or inc[0] != ".include" or Path(inc[1]).name not in (body, "netlist.cir"):
        raise ValueError(f"{point}: executed CDAC include differs from the saved request")
    if len(temp) != 2 or temp[0] != ".temp" or float(temp[1]) != corner["temperature_c"]:
        raise ValueError(f"{point}: executed temperature differs from the saved request")

    expected = [
        f".options seed={mc['seed']}", f".param mc_sample_index={mc['sample_index']}",
        f".param mc_process_seed={mc['process_seed']}", f".param mc_mismatch_seed={mc['mismatch_seed']}",
        lines[4], lines[5], f".param mc_mm_switch={settings['mismatch_scale']:g}", lines[7],
        *cards, *control,
    ]
    if [line.lower() for line in lines] != [line.lower() for line in expected]:
        raise ValueError(f"{point}: executed deck differs from the saved request")
    return Path(inc[1])


def verify_log_temperature(log: str, corner: dict) -> None:
    """Require every analysis temperature ngspice printed to equal the reported corner."""
    temps = LOG_TEMP_RE.findall(log)
    point = f'{corner["temperature_c"]:g}C/mc{corner["monte_carlo"]["sample_index"]}'
    if not temps:
        raise ValueError(f"{point}: executed log does not state its analysis TEMP")
    try:
        matches = all(float(t) == corner["temperature_c"] for t in temps)
    except ValueError:
        matches = False
    if not matches:
        raise ValueError(f"{point}: executed log analysis TEMP {', '.join(temps)} differs from the reported corner")


def execution_archive(report: dict, report_path: Path, body: str, deck: str, settings: dict,
                      limit_lsb: float, *, correction: bool) -> tuple[bytes, list[dict]]:
    """Verify each passing draw from its worker files or a published member archive."""
    marker = next(line.split()[2] for line in deck.splitlines() if line.startswith(".meas tran cdac_body_"))
    specs = measurements()
    names = [m["name"] for m in specs]
    expected_cards = [m["spice"].lower() for m in specs]
    expected_control = [".control", f"alterparam vdd_val={SUPPLY_V:g}", "reset", "save all",
                        f"tran {run_mc.TRAN_STEP} {STOP_T}", "quit", ".endc", ".end"]
    draws = []
    archive = io.BytesIO()
    with ExitStack() as stack:
        decks = stack.enter_context(zipfile.ZipFile(archive, "w"))
        published = None
        source = report_path.with_name("execution.zip")
        if correction and report_path.name == "report.json" and source.is_file():
            published = stack.enter_context(zipfile.ZipFile(source))
        for corner in report["corners"]:
            if corner["status"] != "pass":
                draws.append(parse_draw(corner, {}, limit_lsb))
                continue
            mc = corner["monte_carlo"]
            point = f'{corner["temperature_c"]:g}C/mc{mc["sample_index"]}'
            try:
                if published is None:
                    artifacts = corner.get("artifacts") or {}
                    raw = (report_path.parent / artifacts["deck"]).read_bytes()
                    log = (report_path.parent / artifacts["log"]).read_bytes()
                else:
                    raw = published.read(f"{point}.cir")
                    log = published.read(f"{point}.log")
            except (KeyError, OSError, TypeError) as err:
                raise ValueError(f"{point}: cannot read executed corner deck and log: {err}") from err
            included = verify_corner_deck(raw.decode(), corner, body, settings, expected_cards, expected_control)
            # The absolute include in a published deck belongs to the original worker.
            if (published is None and included.is_absolute() and included.is_file()
                    and included.read_bytes() != deck.encode("utf-8")):
                raise ValueError(f"{point}: executed CDAC body differs from the saved deck")
            text = log.decode(errors="replace")
            verify_log_temperature(text, corner)
            logged = measure.parse_tokens(text, [*names, marker])
            if marker not in logged or float(logged[marker]) != SUPPLY_V:
                raise ValueError(f"{point}: executed log lacks the saved CDAC body's measurement")
            reported = {m["name"]: m.get("value") for m in corner["measurements"]}
            if any((float(logged[name]) if name in logged else None) != reported.get(name) for name in names):
                raise ValueError(f"{point}: reported measurements differ from the executed corner log")
            draws.append(parse_draw(corner, logged, limit_lsb))
            for suffix, contents in (("cir", raw), ("log", log)):
                decks.writestr(zipfile.ZipInfo(f"{point}.{suffix}"), contents, compress_type=zipfile.ZIP_DEFLATED)
    if not any(s["measured"] for s in draws):
        raise ValueError("zero measurable draws")
    return archive.getvalue(), draws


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


def run_yield(doc: dict, sample_path: Path, klt_bin: Path | None) -> dict:
    if not klt_bin:
        raise SystemExit("cannot grade the campaign: install sim/yield-requirements.txt and pass --klt-yield-bin")
    sample_path.write_text(json.dumps(doc, indent=2))
    cite = str(sample_path.resolve().relative_to(evidence.REPO_ROOT))
    proc = subprocess.run([str(klt_bin), "yield", cite, "--format", "json"], capture_output=True, text=True,
                          timeout=120, cwd=evidence.REPO_ROOT)
    # klt 0.8.0 returns a completed grade for a missed target (3) and
    # insufficient evidence (4). An execution error (1) produces no grade.
    statuses = {0: "pass", 3: "fail", 4: "insufficient_evidence"}
    if proc.returncode not in statuses:
        raise SystemExit(f"klt yield failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        report = json.loads(proc.stdout)
        names = sorted(m["name"] for m in report["measurements"])
        if report["status"] != statuses[proc.returncode] or names != sorted(m["name"] for m in doc["measurements"]):
            raise ValueError("grade or measurements differ from the requested campaign")
    except (ValueError, KeyError, TypeError) as err:
        raise SystemExit(f"invalid klt yield envelope: {err}") from err
    return report


def usable_samples(point: dict) -> int:
    return len(point["samples"]) - point["samples"].count(None)


def grade_campaign_rows(doc: dict, sample_path: Path, grader_input: Path, klt_bin: Path | None) -> dict:
    """Submit only estimable distributions to klt and archive every observed outcome."""
    eligible = []
    rows = {}
    unavailable_controls = {}
    points = doc["measurements"]
    for point in points:
        name = point["name"]
        n = usable_samples(point)
        control = point.get("negative_control")
        if control and (n < MIN_YIELD_SAMPLES or usable_samples(control) < MIN_YIELD_SAMPLES):
            unavailable_controls[name] = {"verdict": "inconclusive", "n": usable_samples(control)}
        if n < MIN_YIELD_SAMPLES:
            rows[name] = {
                "name": name, "unit": point["unit"], "limits": point["limits"],
                "source_corners": point["source_corners"], "n": n, "errored": point["samples"].count(None),
                "yield": {"empirical": {"n": n, "confidence_interval": None}},
                "status": "insufficient_evidence", "klt_status": None,
            }
        elif name in unavailable_controls:
            eligible.append({k: v for k, v in point.items() if k != "negative_control"})
        else:
            eligible.append(point)

    if not rows and not unavailable_controls:
        return run_yield(doc, sample_path, klt_bin)
    sample_path.write_text(json.dumps(doc, indent=2))
    if eligible:
        report = run_yield({"measurements": eligible}, grader_input, klt_bin)
        rows.update((row["name"], row) for row in report["measurements"])
    else:
        report = {"samples": str(sample_path.resolve().relative_to(evidence.REPO_ROOT)), "status": None}
    for name, comparison in unavailable_controls.items():
        rows[name]["negative_control"] = comparison
    report["measurements"] = [rows[point["name"]] for point in points]
    report["measurement_count"] = len(points)
    report["klt_measurement_count"] = len(eligible)
    return report


def nominal_yield_bounds(doc: dict, directory: Path, klt_bin: Path | None) -> dict:
    """Grade binary limit outcomes over *all* requested draws at incomplete points."""
    scenarios = []
    for point in doc["measurements"]:
        values = point["samples"]
        missing = values.count(None)
        if not missing or len(values) < MIN_YIELD_SAMPLES:
            continue
        name = point["name"]
        limits = point["limits"]
        observed = [int(limits["min"] <= v <= limits["max"]) for v in values if v is not None]
        ctl = point.get("negative_control")
        ctl_bin = None
        if ctl and usable_samples(ctl) >= MIN_YIELD_SAMPLES:
            ctl_bin = {
                "samples": [int(limits["min"] <= v <= limits["max"]) if v is not None else None for v in ctl["samples"]],
                "description": ctl["description"],
            }
        for case, outcome in (("missing_fail", 0), ("missing_pass", 1)):
            scenario = {"name": f"{name}.{case}", "unit": "within limit",
                        "limits": {"min": 1, "target_yield": limits["target_yield"]},
                        "samples": observed + [outcome] * missing}
            if ctl_bin is not None:
                scenario["negative_control"] = ctl_bin
            scenarios.append(scenario)
    if not scenarios:
        return {}
    # These are hypothetical limit outcomes. Keep the archived voltage-derived
    # samples and their native grade intact, including the missing entries.
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        report = run_yield({"measurements": scenarios}, Path(tmp) / "bounds.json", klt_bin)
    bounds = {}
    for row in report["measurements"]:
        name, case = row["name"].rsplit(".", 1)
        entry = dict(row["yield"]["empirical"])
        if row.get("negative_control") is not None:
            entry["negative_control_verdict"] = row["negative_control"]["verdict"]
        bounds.setdefault(name, {})[case] = entry
    return bounds


def qualify_mismatch_grade(report: dict, samples: dict, runs: dict, bounds: dict) -> None:
    """Apply the campaign controls before publishing any statistical grade."""
    reasons = []
    models = {name: info["executed_pdk"] for name, info in runs.items()}
    comparable = set(models.values()) == {STEP_ZERO_PDK}
    if not comparable:
        reasons.append(f"All workers must use the Step 0 model ({STEP_ZERO_PDK}) to confirm this campaign.")

    control = samples["mc_mf"]  # verify_report checked the full requested grid
    control_decided = {m: sum(s["decided"][m] for s in control) for m in ("dnl", "inl", "joint")}
    measurable = sum(s["ok"] for s in control)
    complete_by_metric = {m: control_decided[m] == len(control) for m in ("dnl", "inl", "joint")}
    complete = all(complete_by_metric.values())
    if not complete:
        if len(set(control_decided.values())) == 1:
            reasons.append(f"Only {measurable}/{len(control)} legacy-deck control draws had both marginals decided at 27 °C.")
        else:
            incomplete_parts = [f"{m.upper()} {control_decided[m]}/{len(control)}"
                                for m in ("dnl", "inl", "joint") if not complete_by_metric[m]]
            reasons.append(
                f"Legacy-deck control draws were incomplete at 27 °C ({', '.join(incomplete_parts)} decided)."
            )

    nominal_by_temp = {t: [s for s in samples["mc_fixed"] if s["temp_c"] == t] for t in NOMINAL_TEMP_C}
    activity = {}
    by_name = {m["name"]: m for m in report["measurements"]}
    invalid_rows = set()
    invalid_points = []
    inconclusive_controls = set()
    uncertain_marginal_controls = []
    for metric in ("dnl", "inl", "joint"):
        name = f"sampled_{metric}_max_lsb_27c"
        comparison = by_name[name].get("negative_control") or {}
        if comparison.get("verdict") == "detected" and name in bounds:
            worst_case = bounds[name]["missing_fail"]
            worst_ctl = worst_case.get("negative_control_verdict")
            if worst_ctl is None:
                ctl_high = (((comparison.get("yield") or {}).get("empirical") or {})
                            .get("confidence_interval") or {}).get("high")
                worst_low = (worst_case.get("confidence_interval") or {}).get("low")
                if ctl_high is not None and worst_low is not None:
                    worst_ctl = "detected" if worst_low > ctl_high else "not_detected"
            if worst_ctl is not None and worst_ctl != "detected":
                inconclusive_controls.add(name)
                if metric in ("dnl", "inl"):
                    uncertain_marginal_controls.append(metric.upper())
    if uncertain_marginal_controls:
        draws_27 = nominal_by_temp[27]
        counts_27 = {m: sum(s["decided"][m] for s in draws_27) for m in ("dnl", "inl")}
        parts = ", ".join(f"{m} {counts_27[m.lower()]}/{len(draws_27)}" for m in uncertain_marginal_controls)
        reasons.append(
            f"Nominal draws were incomplete at 27 °C ({parts} decided). "
            f"Assigning missing outcomes as failures leaves the 27 °C {', '.join(uncertain_marginal_controls)} "
            "legacy-deck control comparison inconclusive."
        )
    for metric in ("dnl", "inl"):
        comparison = by_name[f"sampled_{metric}_max_lsb_27c"].get("negative_control") or {}
        if comparison.get("verdict") == "inconclusive":
            reasons.append(f"The 27 °C {metric.upper()} legacy-deck comparison lacks enough usable draws for an interval.")
        elif comparison.get("verdict") != "detected":
            reasons.append(f"The 27 °C {metric.upper()} legacy-deck comparison did not detect the control.")
        by_temp = {}
        for temp in NOMINAL_TEMP_C:
            zero_draws = [s for s in samples["mc_zero"] if s["temp_c"] == temp]
            disabled = [s[metric] if s["decided"][metric] else None for s in zero_draws]
            enabled = [(s[metric], s[f"u_{metric}"]) for s in nominal_by_temp[temp] if s["measured"]]
            distinct = len({v for v, _ in enabled})
            # Peaks differing only within their print-rounding intervals neither
            # show mismatch activity nor contradict a repeat of the same trace.
            resolved = peaks_resolved_apart(enabled)
            repeats_agree = not peaks_resolved_apart(
                [(s[metric], s[f"u_{metric}"]) for s in zero_draws if s["decided"][metric]])
            confirmed = (len(disabled) == ZERO_DRAWS and None not in disabled and repeats_agree
                         and max(disabled) <= ZERO_PEAK_LIMIT_LSB and resolved)
            by_temp[f"{temp:g}"] = {"disabled_peaks_lsb": disabled, "distinct_enabled_peaks": distinct,
                                    "enabled_variation_resolved": resolved, "disabled_repeats_agree": repeats_agree,
                                    "verdict": "detected" if confirmed else "unconfirmed"}
            if not confirmed:
                invalid_points.append(f"{metric.upper()} mismatch activity or disabled baseline is unconfirmed at {temp:g} °C.")
                invalid_rows.update((f"sampled_{metric}_max_lsb_{temp:g}c", f"sampled_joint_max_lsb_{temp:g}c"))
        # Retain the original 27 °C fields for readers of the campaign envelope.
        activity[metric] = {**by_temp["27"], "by_temp_c": by_temp,
                            "distinct_enabled_peaks_by_temp_c": {t: v["distinct_enabled_peaks"] for t, v in by_temp.items()}}
    if reasons or any(check["verdict"] == "unconfirmed" for check in activity.values()):
        invalid_rows.update(by_name)
    reasons.extend(invalid_points)

    nominal_draws = {}
    nominal_decided_by_temp = {}
    for temp, draws in nominal_by_temp.items():
        decided_counts = {m: sum(s["decided"][m] for s in draws) for m in ("dnl", "inl", "joint")}
        nominal_decided_by_temp[f"{temp:g}"] = decided_counts
        count = sum(s["ok"] for s in draws)
        nominal_draws[f"{temp:g}"] = {"requested": len(draws), "measurable": count}
        uncertain = []
        for metric in ("dnl", "inl", "joint"):
            name = f"sampled_{metric}_max_lsb_{temp:g}c"
            if decided_counts[metric] < MIN_YIELD_SAMPLES:
                invalid_rows.add(name)
                reasons.append(f"{metric.upper()} at {temp:g} °C has {decided_counts[metric]} usable draws. "
                               f"A yield interval requires at least {MIN_YIELD_SAMPLES}.")
            if name not in bounds:
                continue
            cases = bounds[name]
            by_name[name]["requested_draw_yield_bounds"] = cases
            worst = cases["missing_fail"]["confidence_interval"]["low"]
            best = cases["missing_pass"]["confidence_interval"]["low"]
            if worst < TARGET_YIELD <= best:
                invalid_rows.add(name)
                uncertain.append(metric.upper())
        if uncertain:
            parts = ", ".join(f"{m} {decided_counts[m.lower()]}/{len(draws)}" for m in uncertain)
            reasons.append(f"Nominal draws were incomplete at {temp:g} °C ({parts} decided). "
                           f"The missing outcomes determine whether {', '.join(uncertain)} can meet "
                           f"the {TARGET_YIELD:.0%} yield target at 95% confidence.")

    report["mismatch_controls"] = {"executed_pdks": models, "disabled_peak_limit_lsb": ZERO_PEAK_LIMIT_LSB,
                                   "nominal_draws_by_temp_c": nominal_draws,
                                   "legacy_control_draws": {"requested": len(control), "measurable": measurable},
                                   "decided_by_metric": {
                                       "nominal_by_temp_c": nominal_decided_by_temp,
                                       "legacy_control": control_decided,
                                   },
                                   "activity": activity, "reasons": reasons}
    report["klt_status"] = report["status"]
    if reasons:
        for name in invalid_rows:
            row = by_name[name]
            row.setdefault("klt_status", row["status"])
            row["status"] = "insufficient_evidence"
        report["status"] = "fail" if any(row["status"] == "fail" for row in by_name.values()) else "insufficient_evidence"
    for name, row in by_name.items():
        comparison = row.get("negative_control")
        metric = name.split("_")[1]
        if comparison and comparison["verdict"] != "inconclusive" and (not comparable or not complete_by_metric[metric] or name in inconclusive_controls):
            comparison["klt_verdict"] = comparison["verdict"]
            comparison["verdict"] = "inconclusive"


def provenance_for(record_id: str, netlist_text: str, submitter: dict) -> evidence.ProvenanceInfo:
    record_path = evidence.write_netlist_snapshot_text(EXPERIMENT_DIR, record_id, netlist_text)
    return evidence.ProvenanceInfo(
        record_id=record_id, record_path=record_path, netlist_sha=evidence.sha256_text(netlist_text),
        pdk_line=submitter.get("pdk") or "unknown",
        ng_version=submitter.get("ngspice") or "unknown",
    )


def cmd_record(run_dir: Path, note: str, supersedes: str, klt_bin: Path | None,
               nominal_report: Path | None = None, control_report: Path | None = None,
               zero_report: Path | None = None) -> int:
    """Publish one immutable set of artifacts per run ID, with the record written last."""
    run_dir = run_dir.resolve()
    record_id = run_dir.name
    # The record cites klt-sim/<id>/ for its deck and raw evidence, so the run
    # directory must be exactly that path or those citations would dangle.
    if run_dir.parent != (EXPERIMENT_DIR / "klt-sim").resolve():
        raise SystemExit(
            f"--run-dir must be a direct child of {EXPERIMENT_DIR / 'klt-sim'} so the published "
            f"record's klt-sim/{record_id}/ citations resolve; got {run_dir}")
    try:
        with reserve_record(EXPERIMENT_DIR, record_id, run_dir=run_dir) as outputs, ExitStack() as rollback:
            for path in outputs:
                rollback.callback(path.unlink, missing_ok=True)
            rc = _record(run_dir, note, supersedes, klt_bin, nominal_report, control_report, zero_report, rollback)
            rollback.pop_all()
            return rc
    except FileExistsError as err:
        raise SystemExit(str(err)) from err


def _record(run_dir: Path, note: str, supersedes: str, klt_bin: Path | None,
            nominal_report: Path | None, control_report: Path | None, zero_report: Path | None, rollback: ExitStack) -> int:
    """Collect the three attached reports or the client's batch-set envelope."""
    inputs = run_dir / "inputs"
    if not inputs.is_dir():
        raise SystemExit("missing original inputs/ snapshot; legacy jobs cannot confirm the single-array campaign")
    if any((nominal_report, control_report, zero_report)):
        reports = {"mc_fixed": nominal_report, "mc_mf": control_report, "mc_zero": zero_report}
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
            decks[stem], settings = load_campaign_body(inputs, name, body, temps, generate, n_req, seed)
            path = reports.get(stem)
            if not path:
                raise ValueError(f"missing {stem} report")
            raw = path.read_bytes()
            report = json.loads(raw)
            try:
                verify_report(report, evidence.sha256_text(decks[stem]), temps, settings)
                limit = ZERO_PEAK_LIMIT_LSB if stem == "mc_zero" else TARGET_LIMIT_LSB
                archive, samples[stem] = execution_archive(report, path, body, decks[stem], settings,
                                                           limit, correction=bool(supersedes))
                attachments[run_dir / stem / "execution.zip"] = archive
            except (ValueError, zipfile.BadZipFile) as err:
                raise ValueError(f"{stem}: {err}") from err
            runs[stem] = klt_sim.run_info(report)
            # The Environment block must name the models used by the simulation.
            runs[stem]["worker_pdk"] = runs[stem]["executed_pdk"]
            dest = run_dir / stem / "report.json"
            if path.resolve() != dest.resolve():
                attachments[dest] = raw
    except (ValueError, KeyError, OSError) as err:
        raise SystemExit(f"refusing to record: {err}") from err
    fixed, control = samples["mc_fixed"], samples["mc_mf"]
    for dest, raw in attachments.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if dest.read_bytes() != raw:
                raise SystemExit(f"refusing to replace {dest}; use a fresh run ID")
            continue
        with dest.open("xb") as out:
            rollback.callback(dest.unlink, missing_ok=True)
            out.write(raw)
    record_id = run_dir.name
    prov = provenance_for(record_id, decks["mc_fixed"], submitter)
    YIELD_DIR.mkdir(parents=True, exist_ok=True)
    yield_json = YIELD_DIR / f"{record_id}.json"

    nominal_corners = sorted({f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" for s in fixed})
    control_corners = sorted({f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" for s in control})
    desc = (
        "a single-array control using the legacy MF={wt} m={wt} spelling. Step 0 measured "
        "single-unit fractional mismatch with this spelling on open_pdks f6eeac7 and ngspice 47 "
        "(20261130-221608-fe40fcad). The original per-code simulations used c6d73a3 and ngspice 46"
    )
    doc = {"measurements": []}
    for metric in ("dnl", "inl", "joint"):
        for temp in NOMINAL_TEMP_C:
            point = {
                "name": f"sampled_{metric}_max_lsb_{temp:g}c", "unit": "LSB",
                "limits": {"min": -TARGET_LIMIT_LSB, "max": TARGET_LIMIT_LSB, "target_yield": TARGET_YIELD},
                "source_corners": [f"{NOMINAL_PROCESS[0]}/{temp}C/vdd={SUPPLY_V}"],
                "samples": [s[metric] if s["decided"][metric] else None for s in fixed if s["temp_c"] == temp],
            }
            if temp in CONTROL_TEMP_C:
                point["negative_control"] = {
                    "samples": [s[metric] if s["decided"][metric] else None for s in control], "description": desc,
                }
            doc["measurements"].append(point)
    yield_report = grade_campaign_rows(doc, yield_json.with_suffix(".samples.json"), run_dir / "grader-input.json", klt_bin)
    bounds = nominal_yield_bounds(doc, YIELD_DIR, klt_bin)
    qualify_mismatch_grade(yield_report, samples, runs, bounds)
    yield_json.write_text(json.dumps(yield_report, indent=2))
    controls = yield_report["mismatch_controls"]

    def stats(vals):
        if not vals:
            return ("n/a",) * 4
        sd = f"{statistics.stdev(vals):.4f}" if len(vals) > 1 else "n/a"
        return f"{statistics.fmean(vals):.4f}", sd, f"{min(vals):.4f}", f"{max(vals):.4f}"

    ctl_dec = controls["decided_by_metric"]["legacy_control"]
    ctl_summary = f"{controls['legacy_control_draws']['measurable']}/{len(control)} draws with both marginals decided"
    if any(count != controls["legacy_control_draws"]["measurable"] for count in ctl_dec.values()):
        ctl_summary += f" (DNL {ctl_dec['dnl']}, INL {ctl_dec['inl']}, joint {ctl_dec['joint']})"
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
        f"per-draw metric `run_mc.dnl_inl_from_vdiff` with exact defined ADC LSB `2*V_REF/2^10 = {GRADING_LSB_V * 1e3:.6f} mV` "
        f"over codes {run_mc.CODES_MC}"
    )
    a(
        f"- **Statistical convention**: `klt sim` monte_carlo n={n_req} per PVT point, "
        f"base seed {seed}, seed_scope=shared, seed_mode=sequential (seed + draw index), vary=mismatch, "
        f"PVT points {nominal_corners} ({len(nominal_corners)} temperature x 1 supply x `{NOMINAL_PROCESS[0]}`); samples are "
        "graded per point. Peak statistics include every draw with complete plate-voltage measurements, "
        "including draws whose rounding interval contains the grading limit. Temperatures repeat the same "
        "mismatch seeds, so only per-temperature yields carry confidence intervals. Process axis limited to the typical corner: the "
        "ss/ff/sf/fs `_mm` sections are not in this campaign; the deterministic PVT axis for this DUT is covered by the 9-point "
        "transfer sweep (record 20261001-120402-d24f700)."
    )
    a(
        f"- **N justification**: {len(fixed)} temperature/draw observations ({n_req} per PVT point). "
        "`klt yield`'s own sample-size verdict is reported below (required_n for the +-1 % interval and required_n_for_target "
        "for the 0.99 lower-bound claim at 95 % confidence); 368 per point is the count the as-built record's envelope named, "
        "and the verdict is read, not assumed."
    )
    a(
        f"- **Negative control**: {ctl_summary} for {desc} at {control_corners}, seed {seed}. `klt yield` verdict "
        "uses nominal draws at that same PVT point. The DNL and INL comparisons must both read `detected`. "
        "Every requested control draw must be measurable. The joint row also reports its control verdict."
    )
    a(f"- **Mismatch activity**: {ZERO_DRAWS} fixed-deck draws per temperature at mismatch_scale=0, "
      "compared with the enabled fixed deck at the same PVT point. All disabled draws must be measurable "
      "and agree within their print rounding, and the enabled draws must differ across seeds by more than "
      "their print rounding. "
      f"Each disabled peak must be ≤ {ZERO_PEAK_LIMIT_LSB:g} LSB (one quarter of the sampled limit). "
      "An unconfirmed control precludes using the yields as mismatch evidence.")
    for metric, check in controls["activity"].items():
        for temp, point in check["by_temp_c"].items():
            peaks = ", ".join(f"{v:.6g}" if v is not None else "unmeasurable" for v in point["disabled_peaks_lsb"])
            a(f"  - {temp} °C {metric.upper()}: {point['verdict']} "
              f"(disabled peaks [{peaks}] LSB, {point['distinct_enabled_peaks']} distinct enabled peaks).")
    native_grade = yield_report["klt_status"] or "unavailable"
    native_count = yield_report.get("klt_measurement_count", len(yield_report["measurements"]))
    a(f"- **Mismatch yield grade** is `{yield_report['status']}`. "
      f"The statistical grade from `klt yield` is `{native_grade}` ({native_count} of 9 rows graded).")
    for reason in controls["reasons"]:
        a(f"  - {reason}")
    for member, model in controls["executed_pdks"].items():
        a(f"  - The executing PDK for `{member}` is `{model or 'unconfirmed'}`.")
    a("- **Pooled fractions** across repeated seeds and three temperatures (descriptive only; "
      "the confirmed-pass count is a lower bound, and unresolved draws could still be passes):")
    for metric in ("dnl", "inl", "joint"):
        passed = sum(s["decided"][metric] and s[metric] <= TARGET_LIMIT_LSB for s in fixed)
        unresolved = sum(not s["decided"][metric] for s in fixed)
        a(f"  - {metric.upper()}: {passed}/{len(fixed)} ({passed/len(fixed):.2%}) confirmed within the sampled limit; "
          f"{unresolved} unresolved ({(passed + unresolved)/len(fixed):.2%} if all unresolved passed).")
    if note:
        a(f"- **Note**: {note}")
    a("- **Bit-weight cross-check** (Step 0 record `20261130-222103-8c4420e3`, tt_mm/27 °C): "
      "the Step 0 model (open_pdks `f6eeac7`) had `sw_mm_cmim = 0.47 %·um`. "
      "Its measured unit spread was 0.0198877 fF. Independent units predict "
      "sqrt(256) × 0.0198877 = 0.3182 fF for the MSB. The fixed generator measured "
      "0.315782 fF (measured/predicted 0.992). This checks the card's capacitance scaling. "
      "The transfer and yield tables below use this run's reported voltages.")
    a("")
    peak_interpretation = []
    for heading, label, points, draws in (
        ("Sampled DNL and INL peaks per draw (nominal deck, pooled over PVT points)",
         "Nominal `mult=` deck", nominal_corners, fixed),
        ("Negative control (as-built MF= deck, same N and seed at the nominal point)",
         "Legacy `MF=` control", control_corners, control),
    ):
        a(f"## {heading}")
        a("")
        a("| statistic | measured / requested | mean (LSB) | stdev (LSB) | min (LSB) | max (LSB) | "
          f"confirmed over the +-{TARGET_LIMIT_LSB:g} LSB limit / decided |")
        a("|---|---|---|---|---|---|---|")
        peak_interpretation.append(f"- {label}, pooled over {points}:")
        for metric in ("dnl", "inl"):
            measured = [s[metric] for s in draws if s["measured"]]
            decided = [s[metric] for s in draws if s["decided"][metric]]
            above = sum(v > TARGET_LIMIT_LSB for v in decided)
            mean, sd, lo, hi = stats(measured)
            a(f"| sampled max\\|{metric.upper()}\\| | {len(measured)} / {len(draws)} | {mean} | {sd} | {lo} | {hi} | "
              f"{above} / {len(decided)} |")
            outcome = (f"{above} of {len(decided)} decided draws exceed the sampled limit" if decided
                       else "zero decided draws at the logged precision")
            peak_interpretation.append(f"  - {metric.upper()}: {outcome}. The largest measured peak is {hi} LSB.")
        a("")
    a("## Sampled peaks at each PVT point (nominal deck)")
    a("")
    a("| PVT point | measured / requested | max\\|DNL\\| mean (LSB) | max\\|DNL\\| stdev (LSB) | "
      "max\\|INL\\| mean (LSB) | max\\|INL\\| stdev (LSB) |")
    a("|---|---|---|---|---|---|")
    for pt in nominal_corners:
        sub = [s for s in fixed if f"{s['process']}/{s['temp_c']}C/vdd={SUPPLY_V}" == pt]
        measured_draws = [s for s in sub if s["measured"]]
        cells = [pt, f"{len(measured_draws)} / {len(sub)}"]
        for metric in ("dnl", "inl"):
            mean, stdev, _, _ = stats([s[metric] for s in measured_draws])
            cells.extend([mean, stdev])
        a("| " + " | ".join(cells) + " |")
    a("")
    a("## Sampled-code yield (`klt yield`)")
    a("")
    a(
        f"Against issue #1118's campaign criterion (`<= +-{TARGET_LIMIT_LSB:g} LSB`, the former DRAFT INL/DNL value; the current "
        "DRAFT row is DR-007's `<= +-2.0 LSB` candidate and is not what is tested here), "
        f"target_yield={TARGET_YIELD:g}, 95% confidence. INFORMATIONAL toward a future ratification decision record, "
        f"NOT a pass/fail against a ratified line. DR-007’s composite ENOB estimate used the earlier per-code MF deck. Full JSON: `sim/cdac-array-transfer/yield-reports/{record_id}.json`, "
        f"samples `{record_id}.samples.json`."
    )
    a("")
    a("The joint measurement grades the larger absolute peak for each individual draw across the sampled codes and transitions.")
    a("")
    a("| measurement | qualified status | n | yield on measurable draws (empirical, 95% CI) | Cpk | sigma-to-spec | sample-size verdict | negative control (yield, CI, verdict) |")
    a("|---|---|---|---|---|---|---|---|")
    for m in yield_report.get("measurements", []):
        emp = (m.get("yield") or {}).get("empirical") or {}
        ci = emp.get("confidence_interval") or {}
        cap = m.get("capability") or {}
        ss = m.get("sample_size") or {}
        nc = m.get("negative_control") or {}
        ncy = ((nc.get("yield") or {}).get("empirical") or {})
        ncci = ncy.get("confidence_interval") or {}
        comparison = "—"
        if nc:
            comparison = (f"{ncy['estimate']:.4f} [{ncci['low']:.4f}, {ncci['high']:.4f}]"
                          if ncci else "unavailable")
            comparison += f" **{nc['verdict']}**"
        interval = f"{emp['estimate']:.4f} [{ci['low']:.4f}, {ci['high']:.4f}]" if ci else "unavailable"
        size = (f"{ss['verdict']} (required_n={ss.get('required_n')}, required_n_for_target={ss.get('required_n_for_target')}, "
                f"method={ss.get('method')})" if ss else "—")
        a(f"| `{m['name']}` | {m['status']} | {m.get('n')} | {interval} | {cap.get('cpk', '—')} | "
          f"{cap.get('sigma_to_spec', '—')} | {size} | {comparison} |")
    a("")
    if bounds:
        a("The following 95% lower confidence limits use every requested nominal draw. "
          "The two cases assign all missing outcomes outside or inside the sampled limit; "
          "the conservative case also qualifies the 27 °C legacy-deck control comparisons.")
        a("")
        a("| measurement | all missing fail | all missing pass | control under all missing fail |")
        a("|---|---:|---:|---|")
        for name, cases in bounds.items():
            ctl_v = cases["missing_fail"].get("negative_control_verdict") or "—"
            a(f"| `{name}` | {cases['missing_fail']['confidence_interval']['low']:.6f} | "
              f"{cases['missing_pass']['confidence_interval']['low']:.6f} | {ctl_v} |")
        a("")
    for w in yield_report.get("warnings", []):
        a(f"- klt yield warning: {w}")
    for m in yield_report.get("measurements", []):
        for w in m.get("warnings", []):
            a(f"- klt yield warning (`{m.get('name')}`): {w}")
    a("")
    a("## Interpretation (checked against the tables above)")
    a("")
    L.extend(peak_interpretation)
    vs = [(m.get("name"), (m.get("negative_control") or {}).get("verdict"), (m.get("sample_size") or {}).get("verdict"))
          for m in yield_report["measurements"]]
    a(
        f"- Sample-size verdicts are {[(n, v) for n, _, v in vs]}. Negative-control verdicts are "
        f"{[(n, v) for n, v, _ in vs if v]} (matched PVT point)."
    )
    a(
        "- Scope: array-only, 9-bit sub-array, DNL/INL in ratified ADC LSB (run_mc.py UNITS note); process axis at the typical "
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
    a("# Use the run directory printed by --run. For manual collection, pass all three matching --*-report paths.")
    a("python3 sim/cdac-array-transfer/run_mc_klt.py --record --run-dir sim/cdac-array-transfer/klt-sim/<run-id>")
    a("```")
    a("")
    a(
        f"Raw evidence (append-only): `sim/cdac-array-transfer/klt-sim/{record_id}/` -- the three member reports "
        "`mc_fixed/report.json`, `mc_mf/report.json` and `mc_zero/report.json` (per-sample measurements, worker environment, job id), plus the "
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
    ap.add_argument("--dry-run", action="store_true", help="klt sim --dry-run on all three requests and check unit_count")
    ap.add_argument("--run", action="store_true", help="submit the three diagnostic requests to the batch fleet and collect")
    ap.add_argument("--record", action="store_true", help="mint the record from a collected run")
    ap.add_argument("--run-dir", type=Path, default=None)
    ap.add_argument("--nominal-report", type=Path, default=None,
                    help="report.json collected by `klt sim --attach` for the nominal job (with --control-report and --zero-report)")
    ap.add_argument("--control-report", type=Path, default=None,
                    help="report.json collected by `klt sim --attach` for the control job (with --nominal-report and --zero-report)")
    ap.add_argument("--zero-report", type=Path, help="attached report for the disabled-mismatch diagnostic")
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
        paths = (args.nominal_report, args.control_report, args.zero_report)
        if any(paths) and not all(paths):
            ap.error("manual collection needs --nominal-report, --control-report and --zero-report")
        return cmd_record(args.run_dir, args.note, args.supersedes, args.klt_yield_bin,
                          *paths)
    if not any((args.build, args.dry_run, args.run, args.record)):
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
