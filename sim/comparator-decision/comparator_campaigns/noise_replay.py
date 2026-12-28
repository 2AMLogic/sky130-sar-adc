"""Replay of a `noise-corners` record on the batch fleet (issue #811, split of #709).

Issue #811 requalifies every multi-corner simulation record under the current
`open_pdks` pin by minting an append-only successor per target: the same DUT,
stimulus, corner IDs and measurement cards, executed by `klt sim` on the batch
fleet, with the executing worker's PDK, ngspice version and ngspice binary
SHA-256 read off the batch report. This module is that replay for the
comparator input-referred noise campaign.

What "the same" is checked against, before anything is allocated or submitted
(`load_predecessor()`):

* the predecessor's archived deck snapshot
  `netlist-snapshots/<id>.spice` (its tt/27C/1.8V deck), whose SHA-256 must
  equal the one its record states, and which `noise._noise_deck()` must still
  reproduce byte for byte at the historical `.lib` path -- so the generator
  that built its other eight decks is the one this replay inspects;
* each of the nine generated decks: its title must equal the title in the
  predecessor's own committed log for that corner, and its circuit must
  reduce to ONE shared body once the request-owned cards are removed and the
  common-mode literal is spelled as the supply parameter;
* that shared body must be the circuit of `testbench/klt/tb_body.spice`, the
  deck body the T1 sign-off envelope and the DR-029 diagnostic ran;
* the predecessor's `.control` block, which the request's `analysis_steps`
  transcribe analysis for analysis and `print` for measurement.

The predecessor committed per-corner logs, not decks, and those logs carry
its five readings at full printed precision; the replay checks that they
reproduce the record's printed table before using them as the old side of the
old-vs-new comparison.

The claim, the `sqrt(2) x inoise_total` definition and the graded verdict
against the ratified baseline are the predecessor's own. The DR-029
reconciliation (`records/20261204-100428-0cb59e70.md`, `Status: proposed`)
is a separate diagnostic that supersedes nothing; per #811 it is not folded
into this replay.

Stdlib plus harness siblings only; the submit path is `klt_sim.submit()` and
the subprocess runner is injectable there, so every check is unit-testable
without `klt`, the PDK or the fleet.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

from . import noise as cd_noise
from .common import (
    EXPERIMENT_DIR,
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
from .noise_drive import DRIVE_SINGLE_ENDED, NGSPICE_INIT
from harness import corners as corners_mod, evidence, klt_sim, pdk, toolchain
from report.supersession import find_superseding_sibling

#: What a replayed record names as its writer, and what its predecessor must.
WRITER = "sim/comparator-decision/run.py noise-corners-replay"
PREDECESSOR_WRITER = "sim/comparator-decision/run.py noise-corners"

#: The deck body every replay submits: the single-ended-drive circuit of the
#: T1 sign-off request (`testbench/klt/request.json`) and of the DR-029
#: diagnostic. `load_predecessor()` proves it is the predecessor's circuit.
KLT_BODY = TESTBENCH_DIR / "klt" / "tb_body.spice"
BODY_NAME = KLT_BODY.name
REQUEST_NAME = "request.json"
SUPPLY_KEY = "vdd_val"

#: The `.lib` path the predecessor's decks named: the original operator's
#: PDK install. `_noise_deck()` spells `info.ngspice_lib` verbatim, so the
#: archived decks are regenerated against this path and nothing else.
HISTORICAL_LIB = "/Users/rwalters/.volare/sky130A/libs.tech/combined/sky130.lib.spice"

#: The predecessor's `.control` block, analysis for analysis: `op` and its
#: three node voltages, then the `.noise` sweep and its two totals. The
#: request's `analysis_steps` are this list with the `print`s read as
#: `measurements[].expr` on the same vectors.
NOISE_ARGS = f"v(dip,din) Vinp dec 20 {NOISE_FSTART_HZ:g} {NOISE_FSTOP_HZ:g} 20"
EXPECTED_CONTROL = [
    "option sparse",
    "op",
    "print v(TAIL) v(DIP) v(DIN)",
    f"noise {NOISE_ARGS}",
    "print inoise_total onoise_total",
]
#: `sqrt(2) x inoise_total`, the predecessor's differential estimate.
SQRT2 = 2 ** 0.5

#: Per-unit timeout of the archived sign-off and DR-029 requests. Nine AC
#: noise units finished in 14 s of job time on that route.
TIMEOUT_S = 300.0

#: Comparison resolution of the old-vs-new tables: the predecessor's printed
#: resolution (4 decimal places of mV rms). Two readings that print alike at
#: it are "unchanged"; a delta resolved at it is listed, never graded.
PRINTED_DP = 4
PRINTED_RESOLUTION_MV = 10.0 ** -PRINTED_DP

_RECORD_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,}")
_TITLE_RE = re.compile(r"corner=(\S+) temp=(-?[0-9.]+)c supply=([0-9.]+)v", re.IGNORECASE)
_LOG_VALUE_RE = re.compile(r"^(v\(tail\)|v\(dip\)|v\(din\)|inoise_total|onoise_total) = (\S+)", re.IGNORECASE | re.M)
_LOG_KEYS = {"v(tail)": "tail", "v(dip)": "dip", "v(din)": "din", "inoise_total": "se", "onoise_total": "on"}
_MEASUREMENTS = {"nz.inoise": "se", "nz.onoise": "on", "op.v_tail": "tail", "op.v_dip": "dip", "op.v_din": "din"}
READING_KEYS = ("se", "on", "tail", "dip", "din")


def analysis_steps() -> list[dict]:
    """The predecessor's `.control` block as `klt sim` steps, same order."""
    return [
        {
            "name": "op",
            "analysis": {"kind": "op", "args": ""},
            "measurements": [
                {"name": "v_tail", "expr": "v(tail)", "unit": "V"},
                {"name": "v_dip", "expr": "v(dip)", "unit": "V"},
                {"name": "v_din", "expr": "v(din)", "unit": "V"},
            ],
        },
        {
            "name": "nz",
            "analysis": {"kind": "noise", "args": NOISE_ARGS},
            "measurements": [
                {"name": "inoise", "expr": "inoise_total", "unit": "V"},
                {"name": "onoise", "expr": "onoise_total", "unit": "V"},
            ],
        },
    ]


def corner_points() -> list[tuple[str, str, float, float]]:
    """The ratified nine-point OAT star as `(corner_id, process, temp_c,
    supply_v)`, in the predecessor's grid order and with the grid's own
    axis values -- so a deck regenerated from a point spells its `.temp` and
    title exactly as the predecessor's generator did."""
    grid = corners_mod.ratified_oat_grid(VDD, SUPPLY_TOLERANCE, PROCESS_CORNERS, TEMPS_C)
    return [(corners_mod.corner_id(p, t, v), p, t, v) for p, t, v in grid]


def corner_ids() -> list[str]:
    """The nine corner IDs of `corner_points()`, in that order."""
    return [cid for cid, _p, _t, _v in corner_points()]


def historical_deck(process: str, temp_c: float, supply_v: float) -> str:
    """`noise._noise_deck()` at the predecessor's own `.lib` path."""
    info = pdk.PdkInfo(
        root=Path("/nonexistent"), variant="sky130A", variant_dir=Path("/nonexistent/sky130A"),
        ngspice_lib=Path(HISTORICAL_LIB), open_pdks_commit_expected="", found=False,
    )
    return cd_noise._noise_deck(info, process, temp_c, supply_v, drive=DRIVE_SINGLE_ENDED)


def parse_record_id(supersedes: str) -> str:
    """The record ID out of `--supersedes`: a bare ID, a `records/<id>.md`
    path, or the Markdown link a record's own text carries."""
    reference = supersedes.partition(" -- ")[0].strip()
    link = re.fullmatch(r"\[`?records/([^/]+)\.md`?\]\((?:records/)?\1\.md\)", reference)
    value = link.group(1) if link else reference.strip("`")
    record_id = value.removeprefix("records/").removesuffix(".md")
    if not _RECORD_ID_RE.fullmatch(record_id) or value not in (record_id, f"records/{record_id}.md"):
        raise ValueError("expected a record ID or a records/<id>.md reference")
    return record_id


def record_field(record_text: str, label: str) -> str | None:
    """A record's `- **<label>**: <value>` or Environment `- <label>: <value>`
    line, or None."""
    match = re.search(rf"^- (?:\*\*{re.escape(label)}\*\*|{re.escape(label)}): (.+)$", record_text, re.M)
    return match.group(1).strip() if match else None


def section(record_text: str, title_prefix: str) -> str:
    """The body of the `## <title_prefix>...` section, up to the next `## `."""
    return record_text.partition(f"\n## {title_prefix}")[2].partition("\n## ")[0]


def control_block(deck_text: str) -> list[str]:
    """The lines between `.control` and `.endc`, stripped, of a deck."""
    lines = deck_text.splitlines()
    try:
        begin, end = lines.index(".control"), lines.index(".endc")
    except ValueError as exc:
        raise ValueError("the deck has no .control ... .endc block") from exc
    return [line.strip() for line in lines[begin + 1:end] if line.strip()]


def circuit_lines(deck_text: str) -> list[list[str]]:
    """A predecessor deck's circuit, as the shared `klt sim` body spells it.

    Everything the request owns is dropped: the title comment, the `.lib`
    card, `.temp` and `.param vdd_val`. The two input sources' common-mode
    literal is rewritten as `{vdd_val/2}`, after checking that it IS the
    deck's own supply over two -- exactly, so the parameter evaluates to the
    committed number (halving is exact in binary floating point). Each line
    is returned as its whitespace-separated tokens, so a body's alignment
    columns are not a difference.
    """
    lines = deck_text.splitlines()
    try:
        param = next(i for i, line in enumerate(lines) if line.startswith(".param vdd_val = "))
        control = lines.index(".control")
    except (StopIteration, ValueError) as exc:
        raise ValueError("the deck has no .param vdd_val card before .control") from exc
    supply = float(lines[param].split("=", 1)[1])
    circuit: list[list[str]] = []
    for line in lines[param + 1:control]:
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*(Vin[pn]\s+VIN[PN]\s+0\s+dc\s+)(\S+)(\s+AC\s+1)?\s*", line)
        if match:
            if float(match.group(2)) != supply / 2:
                raise ValueError(f"{line!r}: common mode is not half of the deck's own supply {supply:g} V")
            line = f"{match.group(1)}{{vdd_val/2}}{match.group(3) or ''}"
        circuit.append(line.split())
    return circuit


def body_circuit(body_text: str) -> list[list[str]]:
    """The circuit of a `klt sim` deck body: its non-comment, non-blank lines
    after the `.param vdd_val` card, each as its whitespace-separated tokens."""
    lines = [line for line in body_text.splitlines() if line.strip() and not line.lstrip().startswith("*")]
    try:
        param = next(i for i, line in enumerate(lines) if line.startswith(".param vdd_val = "))
    except StopIteration as exc:
        raise ValueError("the deck body has no .param vdd_val card") from exc
    if any(line.startswith(".") for line in lines[param + 1:]):
        raise ValueError("the deck body carries a dot-card after its .param vdd_val card")
    return [line.split() for line in lines[param + 1:]]


def build_request(cids: list[str], *, timeout_s: float = TIMEOUT_S, backend: str | None = None) -> dict:
    """One `klt sim` request: the nine corners as a 5x3x3 cross product less
    its excludes, the predecessor's two analyses, the sign-off init list."""
    req = klt_sim.build_oat_request(
        BODY_NAME, cids, SUPPLY_KEY,
        analysis_steps=analysis_steps(), timeout_s=timeout_s, backend=backend,
        supply_axis="params",
    )
    req["options"]["ngspice_init"] = list(NGSPICE_INIT)
    return req


def target_pdk_line(request: dict) -> str:
    """The PDK line every executing worker must report: the request's PDK at
    the `sim/pdk.json` pin."""
    return f"{request['models']['pdk']} @ {pdk.resolve().open_pdks_commit_expected}"


def parse_log(log_text: str, cid: str) -> dict[str, float]:
    """A predecessor log's five readings, after checking that its title names
    `cid`'s own PVT point. The title is echoed lowercased by ngspice."""
    process, temp_c, supply_v = corners_mod.parse_corner_id(cid)
    titles = _TITLE_RE.findall(log_text)
    if len(titles) != 1:
        raise ValueError(f"{cid}: its log does not carry exactly one corner title")
    got = titles[0]
    if got[0].lower() != process or float(got[1]) != temp_c or float(got[2]) != supply_v:
        raise ValueError(f"{cid}: its log is titled corner={got[0]} temp={got[1]}c supply={got[2]}v")
    readings: dict[str, float] = {}
    for name, value in _LOG_VALUE_RE.findall(log_text):
        key = _LOG_KEYS[name.lower()]
        if key in readings:
            raise ValueError(f"{cid}: its log prints {name} twice")
        readings[key] = float(value)
    missing = [key for key in READING_KEYS if key not in readings]
    if missing:
        raise ValueError(f"{cid}: its log prints no value for {', '.join(missing)}")
    if not all(math.isfinite(v) for v in readings.values()):
        raise ValueError(f"{cid}: its log prints a non-finite value")
    return readings


def with_differential(readings: dict[str, float]) -> dict[str, float]:
    """The readings plus `diff`, the predecessor's `sqrt(2) x inoise_total`."""
    return {**readings, "diff": readings["se"] * SQRT2}


def printed_row(cid: str, values: dict[str, float]) -> str:
    """The predecessor writer's per-corner table row for one corner."""
    verdict = "PASS" if values["diff"] <= NOISE_BUDGET_BASELINE_V else "FAIL"
    return f"| `{cid}` | {values['se'] * 1000:.4f} | {values['diff'] * 1000:.4f} | {verdict} |"


class Predecessor(NamedTuple):
    record_id: str
    text: str
    snapshot: str
    body: bytes
    cids: list[str]
    old: dict[str, dict[str, float]]  # cid -> readings incl. diff
    binding_cid: str


def load_predecessor(supersedes: str) -> Predecessor:
    """Resolve and validate every replay input before allocating an evidence
    id or submitting."""
    record_id = parse_record_id(supersedes)
    record_path = EXPERIMENT_DIR / "records" / f"{record_id}.md"
    text = record_path.read_text()
    if f"- **Record ID**: {record_id}" not in text.splitlines():
        raise ValueError("record ID differs from the requested predecessor")
    if record_field(text, "Supersedes") is None:
        raise ValueError("the predecessor record has no Supersedes field")
    writer = re.search(r"^Written by `([^`]+)`", text, re.M)
    if writer is None or writer.group(1) != PREDECESSOR_WRITER:
        raise ValueError(f"the predecessor was not written by `{PREDECESSOR_WRITER}`")
    for label in ("Claim", "Noise methodology", "Netlist provenance", "Binding corner", "Overall"):
        if not record_field(text, label):
            raise ValueError(f"the predecessor record has no **{label}** line")
    environment = section(text, "Environment")
    if not all(record_field(environment, field) for field in ("PDK", "ngspice", "DUT netlist sha256")):
        raise ValueError("missing PDK, ngspice or DUT netlist sha256 in the predecessor's Environment block")

    snapshot = (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").read_bytes().decode("utf-8")
    if record_field(environment, "DUT netlist sha256") != f"`{evidence.sha256_text(snapshot)}`":
        raise ValueError(f"DUT snapshot {record_id}.spice differs from its recorded SHA-256")
    if historical_deck("tt", 27.0, VDD) != snapshot:
        raise ValueError("noise._noise_deck() no longer reproduces the predecessor's snapshot byte for byte")
    if control_block(snapshot) != EXPECTED_CONTROL:
        raise ValueError("the predecessor's .control block is not `op` then the single-ended .noise sweep")

    body = KLT_BODY.read_bytes()
    body_circuit_lines = body_circuit(body.decode("utf-8"))
    if not body_circuit_lines:
        raise ValueError(f"{BODY_NAME} carries no circuit")

    archived = EXPERIMENT_DIR / "corners" / record_id
    cids: list[str] = []
    old: dict[str, dict[str, float]] = {}
    for cid, process, temp_c, supply_v in corner_points():
        cids.append(cid)
        deck = historical_deck(process, temp_c, supply_v)
        circuit = circuit_lines(deck)
        if circuit != body_circuit_lines:
            raise ValueError(f"{cid}: the predecessor's circuit, spelled on the supply parameter, is not {BODY_NAME}'s circuit")
        log_path = archived / f"{cid}.log"
        if not log_path.is_file():
            raise ValueError(f"the predecessor committed no log for {cid}")
        values = with_differential(parse_log(log_path.read_text(), cid))
        if printed_row(cid, values) not in text.splitlines():
            raise ValueError(f"{cid}: its committed log does not reproduce the record's printed table row")
        old[cid] = values

    binding = max(cids, key=lambda c: old[c]["diff"])
    if not record_field(text, "Binding corner").startswith(f"`{binding}`"):
        raise ValueError("the predecessor's binding corner is not the largest differential noise among its logs")
    return Predecessor(record_id, text, snapshot, body, cids, old, binding)


# ---------------------------------------------------------------------------
# Report reading and gates
# ---------------------------------------------------------------------------


def read_report(report: dict) -> dict[str, dict[str, float]]:
    """`{corner_id: readings}` off a replay report; every reading finite."""
    measured, _info = klt_sim.measurements_by_corner(report, SUPPLY_KEY)
    out: dict[str, dict[str, float]] = {}
    for cid, values in measured.items():
        readings: dict[str, float] = {}
        for name, key in _MEASUREMENTS.items():
            value = values.get(name)
            if not klt_sim.finite(value):
                raise ValueError(f"{cid}: no finite {name}")
            readings[key] = float(value)
        out[cid] = with_differential(readings)
    return out


def replay_info(report: dict) -> dict:
    """`klt_sim.run_info()` with the worker digest kept only when the
    report's own three captures of it agree."""
    info = klt_sim.run_info(report)
    build = (report.get("environment") or {}).get("engine_build") or {}
    banner = klt_sim.ngspice_from_banner(build.get("version_banner")) if isinstance(build, dict) else None
    capture = ((info["remote"] or {}).get("worker_environment") or {}).get("simulator") or {}
    captured_digest = capture.get("binary_sha256")
    worker = info["worker_ngspice"]
    digest = info["worker_ngspice_binary_sha256"]
    if banner and worker and banner != worker:
        info["worker_ngspice_binary_sha256"] = None
        info["worker_ngspice_binary_sha256_reason"] = f"engine_build identifies {banner}, worker reports {worker}"
    elif digest is not None and digest != captured_digest:
        info["worker_ngspice_binary_sha256"] = None
        info["worker_ngspice_binary_sha256_reason"] = (
            "worker capture has no binary_sha256" if captured_digest is None
            else "engine_build digest differs from the worker capture"
        )
    return info


def requested_points(cids: list[str]) -> set[tuple[str, float, float]]:
    return {corners_mod.parse_corner_id(cid) for cid in cids}


def check_corner_identities(report: dict, cids: list[str]) -> str | None:
    """Each klt row's `params`-axis ID must agree with its own coordinates,
    and the rows must be exactly the requested grid."""
    expected = requested_points(cids)
    counts: dict[tuple[str, float, float], int] = {}
    for c in klt_sim.report_corners(report):
        supply = (c.get("params") or {}).get(SUPPLY_KEY)
        process, temp = c.get("process"), c.get("temperature_c")
        if not isinstance(process, str) or not klt_sim.finite(temp) or not klt_sim.finite(supply):
            return f"corner {c.get('corner_id')!r} does not report process, temperature_c and params[{SUPPLY_KEY!r}]"
        expected_id = f"{process}/novdd/{temp:g}C/params:{SUPPLY_KEY}={supply:g}"
        if c.get("corner_id") != expected_id:
            return f"corner ID {c.get('corner_id')!r} disagrees with its coordinates (expected {expected_id!r})"
        point = (process, float(temp), float(supply))
        counts[point] = counts.get(point, 0) + 1
    duplicates = sorted(point for point, count in counts.items() if count > 1)
    missing = sorted(expected - counts.keys())
    extra = sorted(counts.keys() - expected)
    if duplicates or missing or extra:
        return ("report corners do not match the request (duplicated: "
                f"{[corners_mod.corner_id(*p) for p in duplicates] or 'none'}; missing: "
                f"{[corners_mod.corner_id(*p) for p in missing] or 'none'}; unrequested: "
                f"{[corners_mod.corner_id(*p) for p in extra] or 'none'})")
    return None


def check_input_hash(report: dict, deck: bytes) -> str | None:
    """None when the report's input hash is the submitted deck's."""
    submitted = f"sha256:{hashlib.sha256(deck).hexdigest()}"
    measured = ((report.get("provenance") or {}).get("input") or {}).get("content_hash")
    return None if measured == submitted else f"the report's input hash ({measured}) is not the submitted deck's ({submitted})"


def check_measurement_steps(report: dict, steps: list[dict]) -> str | None:
    """Each corner carries exactly the requested measurements, each bound to
    its own step, each a finite number, at a corner that passed."""
    expected = {
        f"{step['name']}.{measurement['name']}": step["name"]
        for step in steps for measurement in step["measurements"]
    }
    for corner in klt_sim.report_corners(report):
        cid = corner.get("corner_id")
        remaining = dict(expected)
        for row in corner.get("measurements") or []:
            if not isinstance(row, dict):
                return f"{cid}: invalid measurement row {row!r}"
            name, step = row.get("name"), row.get("step")
            if not isinstance(name, str) or name not in expected or step != expected[name]:
                return f"{cid}: unexpected measurement {name!r} for step {step!r}"
            if name not in remaining:
                return f"{cid}: duplicate measurement {name!r} for step {step!r}"
            if row.get("status", "pass") != "pass" or not klt_sim.finite(row.get("value")):
                return f"{cid}: {name} did not produce a finite value (status {row.get('status')!r})"
            del remaining[name]
        if remaining:
            return f"{cid}: missing measurements: {', '.join(sorted(remaining))}"
        if corner.get("status") != "pass":
            return f"{cid}: corner status {corner.get('status')!r}"
        if corner.get("engine_exit_code") != 0:
            return f"{cid}: engine exit code {corner.get('engine_exit_code')!r}"
    return None


def replay_shortfalls(report: dict, deck: bytes, request: dict, target: str, cids: list[str]) -> list[str]:
    """Job provenance, corner coordinates and measurement completeness, before
    anything is decoded into a record. An empty list is a qualifying replay."""
    problems: list[str] = []
    if report.get("status") != "pass":
        problems.append(f"report status is {report.get('status')!r}, not 'pass'")
    info = replay_info(report)
    if info["sharded"] or len(info["jobs"]) != 1:
        problems.append("expected one unsharded batch job with a job_id")
    else:
        job = info["jobs"][0]
        for field in ("job_id", "runner_klt_version", "client_klt_version"):
            value = job[field]
            if not isinstance(value, str) or value.strip().lower() in ("", "unknown", "none"):
                problems.append(f"missing {field}")
        if job["state"] != "done" or str(job["exit_code"]) != "0":
            problems.append(f"job {job['job_id']} reported state {job['state']}, exit {job['exit_code']}")
    if info["worker_pdk"] != target:
        problems.append(f"executing-worker PDK is not `{target}` (seen: {info['worker_pdks_seen'] or 'none'})")
    if not info["worker_ngspice"]:
        problems.append(f"no single executing-worker ngspice version (seen: {info['worker_ngspice_seen'] or 'none'})")
    if info["worker_ngspice_binary_sha256"] is None:
        reason = info["worker_ngspice_binary_sha256_reason"]
        problems.append("no executing-worker ngspice binary sha256" + (f" ({reason})" if reason else ""))
    for check in (lambda: check_input_hash(report, deck),
                  lambda: check_corner_identities(report, cids),
                  lambda: check_measurement_steps(report, request["analysis_steps"])):
        problem = check()
        if problem:
            problems.append(problem)
    return problems


def require_chain_head(record_id: str) -> None:
    """Refuse when some sibling already supersedes `record_id`."""
    if record_id in ("", "(none)"):
        return
    successor = find_superseding_sibling(EXPERIMENT_DIR / "records" / f"{record_id}.md")
    if successor is not None:
        raise ValueError(f"Refusing to supersede {record_id}: {successor.name} already does.")


# ---------------------------------------------------------------------------
# Old vs new
# ---------------------------------------------------------------------------


def _mv(value: float) -> str:
    return f"{value * 1000:.{PRINTED_DP}f}"


def _delta_mv(new: float, old: float) -> str:
    return f"{(new - old) * 1000:+.{PRINTED_DP}f}"


def _unchanged(new: float, old: float) -> bool:
    return _mv(new) == _mv(old)


def _passes(values: dict[str, float]) -> tuple[bool, bool]:
    return values["diff"] <= NOISE_BUDGET_BASELINE_V, values["diff"] <= NOISE_BUDGET_STRETCH_V


def _largest(cids: list[str], key: str, new: dict, old: dict) -> tuple[str, float]:
    """The corner with the largest |delta| of `key`, and that delta."""
    deltas = {cid: new[cid][key] - old[cid][key] for cid in cids}
    cid = max(cids, key=lambda c: (abs(deltas[c]), c))
    return cid, deltas[cid]


def comparison_lines(old: Predecessor, new: dict[str, dict[str, float]], record_id: str) -> list[str]:
    """Old vs new per corner at the predecessor's printed resolution. The old
    figures are its committed logs' own values; the new ones this run's
    report's. The campaign's tolerance is the ratified spec row; the printed
    resolution only decides whether a reading moved."""
    cids = old.cids
    new_binding = max(cids, key=lambda c: new[c]["diff"])
    old_pass = sum(1 for c in cids if _passes(old.old[c])[0])
    new_pass = sum(1 for c in cids if _passes(new[c])[0])
    old_stretch = sum(1 for c in cids if _passes(old.old[c])[1])
    new_stretch = sum(1 for c in cids if _passes(new[c])[1])
    d_cid, d_delta = _largest(cids, "diff", new, old.old)
    s_cid, s_delta = _largest(cids, "se", new, old.old)
    baseline_mv, stretch_mv = NOISE_BUDGET_BASELINE_V * 1000, NOISE_BUDGET_STRETCH_V * 1000
    res_mv = f"{PRINTED_RESOLUTION_MV:.4f}"
    tolerance = (f"ratified baseline <= {baseline_mv:.4f} mV rms and stretch <= {stretch_mv:.4f} mV rms "
                 f"(DR-003); readings compared at {res_mv} mV, the predecessor's printed resolution")
    lines = [
        f"## Comparison with the superseded record (`{old.record_id}`, issue #811)", "",
        f"The old values are the predecessor's own committed logs (`corners/{old.record_id}/<corner>.log`, "
        "`print`ed by ngspice at seven significant digits), checked to reproduce its printed table at "
        f"{PRINTED_DP} decimal places before use; the new values are this run's `klt sim` report "
        f"(`corners/{record_id}/report.json`). Deltas are new minus old, from those values. The campaign is "
        "graded: its tolerance is the ratified row quoted in the Claim, and the binding corner's "
        "verdict against it is the verdict of the record. Between the two records a reading counts as "
        f"unchanged when both print alike at {res_mv} mV; a reading that moved is listed, not graded.", "",
        "| record IDs | metric | units | old value | new value | delta | campaign tolerance |",
        "|---|---|---|---|---|---|---|",
        f"| `{old.record_id}` -> `{record_id}` | differential input-referred noise at the binding corner "
        f"(`{new_binding}`) | mV rms | {_mv(old.old[new_binding]['diff'])} | {_mv(new[new_binding]['diff'])} | "
        f"{_delta_mv(new[new_binding]['diff'], old.old[new_binding]['diff'])} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | differential input-referred noise per corner, largest |delta| "
        f"(`{d_cid}`) | mV rms | {_mv(old.old[d_cid]['diff'])} | {_mv(new[d_cid]['diff'])} | "
        f"{_delta_mv(new[d_cid]['diff'], old.old[d_cid]['diff'])} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | single-ended `inoise_total` per corner, largest |delta| "
        f"(`{s_cid}`) | mV rms | {_mv(old.old[s_cid]['se'])} | {_mv(new[s_cid]['se'])} | "
        f"{_delta_mv(new[s_cid]['se'], old.old[s_cid]['se'])} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | corners at or under the ratified baseline | count of 9 | "
        f"{old_pass} | {new_pass} | {new_pass - old_pass:+d} | {baseline_mv:.4f} mV rms (DR-003) |",
        f"| `{old.record_id}` -> `{record_id}` | corners at or under the stretch threshold | count of 9 | "
        f"{old_stretch} | {new_stretch} | {new_stretch - old_stretch:+d} | {stretch_mv:.4f} mV rms (DR-003) |",
        "",
        "| corner-id | old single-ended (mV rms) | new single-ended (mV rms) | delta (mV rms) | "
        "old differential (mV rms) | new differential (mV rms) | delta (mV rms) | "
        f"single-ended unchanged at {res_mv} mV | differential unchanged at {res_mv} mV | "
        "old vs baseline | new vs baseline | old vs stretch | new vs stretch |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    se_moved, diff_moved, verdict_changed, rank_changed = [], [], [], []
    old_order = sorted(cids, key=lambda c: -old.old[c]["diff"])
    new_order = sorted(cids, key=lambda c: -new[c]["diff"])
    for cid in old_order:
        o, n = old.old[cid], new[cid]
        op, os_ = _passes(o)
        np_, ns = _passes(n)
        if not _unchanged(n["se"], o["se"]):
            se_moved.append(cid)
        if not _unchanged(n["diff"], o["diff"]):
            diff_moved.append(cid)
        if (op, os_) != (np_, ns):
            verdict_changed.append(cid)
        lines.append(
            f"| `{cid}` | {_mv(o['se'])} | {_mv(n['se'])} | {_delta_mv(n['se'], o['se'])} | "
            f"{_mv(o['diff'])} | {_mv(n['diff'])} | {_delta_mv(n['diff'], o['diff'])} | "
            f"{'yes' if _unchanged(n['se'], o['se']) else 'MOVED'} | "
            f"{'yes' if _unchanged(n['diff'], o['diff']) else 'MOVED'} | "
            f"{'PASS' if op else 'FAIL'} | {'PASS' if np_ else 'FAIL'} | "
            f"{'meets' if os_ else 'not met'} | {'meets' if ns else 'not met'} |")
    if new_order != old_order:
        rank_changed.append(f"{old_order[0]} -> {new_order[0]}")
    lines += [
        "",
        f"- **Measurement completeness**: {len(new)}/{len(cids)} corners produced both analyses and all "
        f"five readings here; {len(old.old)}/{len(cids)} there.",
        f"- **Binding corner**: `{old.binding_cid}` there, `{new_binding}` here"
        + (" -- the same corner." if new_binding == old.binding_cid else " -- a different corner."),
        f"- **Differential input-referred noise (the graded quantity)**: largest |delta| "
        f"{abs(d_delta) * 1000:.{PRINTED_DP}f} mV at `{d_cid}`; "
        f"{len(cids) - len(diff_moved)}/{len(cids)} corners unchanged at {res_mv} mV"
        + (" (moved at " + ", ".join(f"`{c}`" for c in diff_moved) + ")." if diff_moved else "."),
        f"- **Single-ended `inoise_total`**: largest |delta| {abs(s_delta) * 1000:.{PRINTED_DP}f} mV at "
        f"`{s_cid}`; {len(cids) - len(se_moved)}/{len(cids)} corners unchanged at {res_mv} mV"
        + (" (moved at " + ", ".join(f"`{c}`" for c in se_moved) + ")." if se_moved else "."),
        f"- **Verdict against the ratified row**: {len(cids) - len(verdict_changed)}/{len(cids)} corners read "
        "the same side of both thresholds in both records"
        + (" (changed at " + ", ".join(f"`{c}`" for c in verdict_changed) + ")." if verdict_changed else "."),
        f"- **Ranking by differential noise**: the per-corner order is "
        + ("the same in both records." if new_order == old_order else "not the same (largest: " + ", ".join(rank_changed) + ")."),
        "",
        "Operating point of the reduced sub-model, old -> new (V, as printed at seven significant digits; "
        "informational, it is the bias the `.noise` analysis linearized at):", "",
        "| corner-id | v(TAIL) old | v(TAIL) new | v(DIP) old | v(DIP) new | v(DIN) old | v(DIN) new | max abs delta (V) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cid in old_order:
        o, n = old.old[cid], new[cid]
        worst = max(abs(n[k] - o[k]) for k in ("tail", "dip", "din"))
        lines.append(
            f"| `{cid}` | {o['tail']:.6e} | {n['tail']:.6e} | {o['dip']:.6e} | {n['dip']:.6e} | "
            f"{o['din']:.6e} | {n['din']:.6e} | {worst:.2e} |")
    lines.append("")
    return lines


def _klt_versions(infos: list[dict], field: str) -> str:
    versions = {job.get(field) or "unknown" for info in infos for job in (info["jobs"] or [{}])}
    return ", ".join(sorted(versions))


def difference_lines(old: Predecessor, info: dict, record_id: str) -> list[str]:
    """The predecessor's environment against this run's, from its record and
    this run's report."""
    old_env = section(old.text, "Environment")
    job = info["jobs"][0]
    old_binary = "no binary digest recorded"
    return [
        "",
        "### Differences from the superseded record that bear on the comparison", "",
        f"- **PDK**: {record_field(old_env, 'PDK')} there, `{info['worker_pdk']}` here, on the executing worker.",
        f"- **Simulator**: {record_field(old_env, 'ngspice')} there ({old_binary}). Here: "
        f"`{info['worker_ngspice']}`, executing ngspice binary sha256 "
        f"`{info['worker_ngspice_binary_sha256']}` (`environment.engine_build.binary_sha256`).",
        f"- **Execution**: the predecessor ran `sim/comparator-decision/run.py noise-corners`, a local "
        "ngspice loop over nine per-point decks (one-at-a-time star), one `ngspice -b` each. Here the "
        f"same nine points are one `klt sim` corner request on the batch fleet (job `{job['job_id']}`, "
        f"`{job['instance_type']}`, nine units), client klt `{job['client_klt_version']}` "
        f"(`{job['runner_compatibility']}`), runner klt `{job['runner_klt_version']}`.",
        f"- **DUT**: the predecessor's snapshot `netlist-snapshots/{old.record_id}.spice`, byte-identical "
        f"here as `netlist-snapshots/{record_id}.spice` (sha256 `{evidence.sha256_text(old.snapshot)}`) -- "
        "no re-netlisting. The batch jobs ran `corners/" + f"{record_id}/requests/{BODY_NAME}` (sha256 "
        f"`{hashlib.sha256(old.body).hexdigest()}`), whose circuit is every one of the nine decks' "
        "circuit once the request-owned cards are removed (checked before submission).",
        f"- **Stimulus and measurement cards**: the predecessor's own. Each of its nine decks was "
        "regenerated with `noise._noise_deck()` at its historical `.lib` path; the tt/27C/1.8V one is "
        "the snapshot byte for byte, and each deck's title equals the title in the predecessor's "
        "committed log for that corner. The request's `analysis_steps` transcribe the snapshot's "
        "`.control` block analysis for analysis (`op`, then the single-ended `.noise` sweep), and each "
        "`print`ed vector is the corresponding measurement's `expr`. See the deck differences below.",
        f"- **Per-unit provenance**: the report's `provenance.input.content_hash` is the SHA-256 of the "
        "submitted body, and each corner row carries the parameter it was asked to run (both checked "
        "before grading).",
        "",
    ]


def deck_difference_lines(old: Predecessor) -> list[str]:
    """What differs between a predecessor deck and the deck a unit ran, each
    a consequence of one shared body with the corner applied as an axis."""
    return [
        "## Deck differences from the predecessor's decks", "",
        "Each is a consequence of one shared deck body with the corner applied as an axis, not a change "
        "of circuit, stimulus or measurement:", "",
        f"- **Model library card.** each committed deck named the model library by an absolute path into "
        f"the original operator's PDK install (`{HISTORICAL_LIB}`). A fleet run cannot carry that path: "
        "the request names the same library file and section through `models`, and `klt sim` emits the "
        "`.lib` card per corner, expanded by the executing worker against its own PDK_ROOT.",
        "- **Common-mode literal as a parameter.** each committed deck baked its supply into the "
        "common-mode level of `Vinp`/`Vinn` (`dc 0.9`, `dc 0.81`, `dc 0.99`). The shared body spells "
        "each as `dc {vdd_val/2}`, and `corners.params` carries every supply's own value, so each card "
        "evaluates to the committed number: halving is exact in binary floating point, checked at every "
        "supply before submission. The VDD and CLK sources already read `{vdd_val}`.",
        "- **Deck mechanics owned by the request.** the `.temp` card and the `.param vdd_val` card moved "
        "into the request's `corners` axes, and the `.control` block into `analysis_steps`: `op` with "
        "`v(tail)`, `v(dip)`, `v(din)`, then `noise v(dip,din) Vinp dec 20 1000 1e+09 20` with "
        "`inoise_total` and `onoise_total` -- the predecessor's two analyses in its order, on the same "
        "output, referral source and sweep. `klt sim` owns the `.control` wrapper and its `reset`.",
        "- **Solver and init.** `option sparse` in both (the predecessor inside its `.control` block, "
        "overriding the repo `.spiceinit`'s `option klu`, which `.noise` does not support; here through "
        "`options.ngspice_init`, so `option klu` is never set). The repo `.spiceinit`'s other four "
        "settings (`set ngbehavior=hsa`, `set skywaterpdk`, `set ng_nomodcheck`, `option noinit`) are "
        "carried in `ngspice_init` unchanged; `klt sim` adds `set num_threads=1`.",
        "- **Title.** the predecessor's per-deck title comment named its corner; the generated deck "
        "carries `klt sim`'s own header and the corner in its `corner_id`.",
        "",
    ]


def record_lines(old: Predecessor, new: dict[str, dict[str, float]], report: dict,
                 prov: evidence.ProvenanceInfo, log_names: list[str], deck_names: list[str]) -> list[str]:
    """The superseding record, from the replayed batch report."""
    record_id = prov.record_id
    info = replay_info(report)
    job = info["jobs"][0]
    cids = old.cids
    binding = max(cids, key=lambda c: new[c]["diff"])
    base_ok, stretch_ok = _passes(new[binding])
    lines: list[str] = []
    a = lines.append
    a("# Comparator input-referred noise across the ratified corner set -- replay on the batch fleet -- " + record_id)
    a("")
    a(f"- **Record ID**: {record_id}")
    a(f"- **Claim**: {record_field(old.text, 'Claim')}")
    a(
        f"- **Supersession**: issue #811's requalification under the current `open_pdks` pin: this record "
        f"supersedes [`records/{old.record_id}.md`]({old.record_id}.md) for the same claim. It replays that "
        "record's own circuit, stimulus and measurement cards at its own nine corners -- submitted as one "
        "`klt sim` corner request on the batch fleet, nine units -- and the section \"Comparison with the "
        "superseded record\" below states what the two runs share and what differs between them. The "
        "differential figure keeps the predecessor's `sqrt(2) x inoise_total` definition: the DR-029 "
        "reconciliation (`records/20261204-100428-0cb59e70.md`, `Status: proposed`) is a separate "
        "diagnostic that supersedes nothing and is not folded into this replay."
    )
    a(
        f"- **Netlist provenance**: archived DUT `netlist-snapshots/{old.record_id}.spice` (the predecessor's "
        f"own snapshot of its tt/27C/1.8V deck, byte-identical here as `netlist-snapshots/{record_id}.spice`) "
        "-- no re-netlisting. The deck body and request every unit ran are committed under "
        f"`corners/{record_id}/requests/`; the predecessor's committed evidence is its nine logs."
    )
    a(f"- **Corner matrix run**: {record_field(old.text, 'Corner matrix run')}")
    a(f"- **Noise methodology**: {record_field(old.text, 'Noise methodology')}")
    a(
        "- **Note**: the device set is the predecessor's own -- both records measure the DR-004 Amendment "
        "A 11-device sub-model (`netlist-snapshots/" + f"{old.record_id}.spice`, byte-identical here); the "
        "predecessor's note about the 9-device set it replaced is history, not a difference between the "
        "two records compared here."
    )
    a(
        f"- **Binding corner**: `{binding}` (worst-case differential input-referred noise = "
        f"{new[binding]['diff'] * 1000:.4f} mV rms) -- recorded regardless of pass/fail, per sim/README.md's "
        "per-row binding-corner convention."
    )
    a(
        f"- **Overall**: {'PASS' if base_ok else 'FAIL'} vs. the ratified baseline threshold "
        f"({NOISE_BUDGET_BASELINE_V * 1000:.4f} mV rms); {'also meets' if stretch_ok else 'does NOT meet'} "
        f"the stretch threshold ({NOISE_BUDGET_STRETCH_V * 1000:.4f} mV rms) at the binding corner."
    )
    a("")
    lines += [
        "## `klt sim` runs", "",
        "| job | state | exit | instance | elapsed (s) | runner klt | client klt | compatibility | "
        "executing PDK | executing simulator |",
        "|---|---|---|---|---|---|---|---|---|---|",
        f"| `{job['job_id']}` | `{job['state']}` | `{job['exit_code']}` | `{job['instance_type']}` | "
        f"{job['elapsed_seconds']} | `{job['runner_klt_version']}` | `{job['client_klt_version']}` | "
        f"`{job['runner_compatibility']}` | `{info['worker_pdk']}` | `{info['worker_ngspice']}` |",
        "",
        f"- report status: `{report.get('status')}`; backend `{info['resolved_backend']}`; "
        f"{len(klt_sim.report_corners(report))} units",
        f"- request and deck body: `corners/{record_id}/requests/{REQUEST_NAME}` and `{BODY_NAME}`; raw "
        f"report: `corners/{record_id}/report.json`",
        f"- executing ngspice binary sha256 (worker): `{info['worker_ngspice_binary_sha256']}`, sourced "
        "from the report's `environment.engine_build.binary_sha256` and equal to the worker capture's",
        "",
        "## Per-corner differential input-referred noise", "",
        "| corner-id | single-ended noise (mV rms) | differential noise (mV rms) | vs. baseline (<=1.0148 mV) |",
        "|---|---|---|---|",
    ]
    for cid in sorted(cids, key=lambda c: -new[c]["diff"]):
        a(printed_row(cid, new[cid]))
    a("")
    a(
        "No spec row is relaxed to make this result pass or fail -- the ratified baseline/stretch "
        "thresholds above are quoted verbatim from spec/target-spec.md, per CLAUDE.md's 'do not relax a "
        "spec line to make a result pass' rule. Reconciliation pointer (issue #1213): "
        "`sim/comparator-decision/records/20261204-100428-0cb59e70.md` and "
        "`spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md` "
        "(`Status: proposed`) show `sqrt(2) x inoise_total` double-counts by `sqrt(2)` against a coupled "
        "+/-0.5 V differential drive; this replay keeps the predecessor's definition and verdict rule."
    )
    a("")
    a("- **Data provenance**: model-card-monte-carlo (sky130A BSIM4 device noise models via ngspice's "
      "`.noise` analysis; no literature/foundry-doc noise figure used)")
    a("")
    lines += comparison_lines(old, new, record_id)
    lines += difference_lines(old, info, record_id)
    lines += deck_difference_lines(old)
    a("## Raw evidence archived from the batch run")
    a("")
    a(f"- ngspice log, one file per unit ({len(log_names)}): " + ", ".join(f"`corners/{record_id}/logs/{n}`" for n in log_names))
    a(f"- the deck each unit ran (`corner.cir`, {len(deck_names)}): " + ", ".join(f"`corners/{record_id}/decks/{n}`" for n in deck_names))
    a("")
    env = klt_sim.executing_environment(prov, [info])
    a("**Uncontrolled difference.** " + env["note"])
    a("")
    lines += evidence.environment_block(
        env["pdk"], env["ngspice"], prov.netlist_sha,
        {"klt (client)": job["client_klt_version"], "klt (fleet runner)": job["runner_klt_version"],
         **env["attribution_extra"]})
    a("")
    lines += evidence.footer_lines(WRITER, old.record_id)
    return lines


# ---------------------------------------------------------------------------
# Submission and publication
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def publication_lock():
    """Exclusive advisory lock on `records/` itself, so no lock file is left
    in the evidence tree."""
    records_dir = EXPERIMENT_DIR / "records"
    records_dir.mkdir(exist_ok=True)
    fd = os.open(records_dir, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def new_record(snapshot: str):
    """Reserve the shared ID by exclusive mkdir. Keep the snapshot private
    until publication."""
    record_id = evidence.new_record_id()
    for path in (EXPERIMENT_DIR / "records" / f"{record_id}.md",
                 EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice"):
        if os.path.lexists(path):
            raise FileExistsError(f"Evidence already exists: {path}")
    corners_dir = EXPERIMENT_DIR / "corners" / record_id
    corners_dir.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=".noise-replay-", dir=EXPERIMENT_DIR) as staging:
        prov = evidence.resolve_provenance(Path(staging), snapshot, record_id=record_id)
        try:
            yield prov, corners_dir
        except (OSError, ValueError, klt_sim.SubmitError):
            print(f"Run artifacts are kept in {corners_dir}.", file=sys.stderr)
            raise


def publish_record(prov: evidence.ProvenanceInfo, lines: list[str], supersedes: str) -> Path:
    """Install completed files under the chain lock, rolling back on failure."""
    staging = prov.record_path.parent.parent
    prov.record_path.write_text("\n".join(lines) + "\n")
    snapshot = Path("netlist-snapshots") / f"{prov.record_id}.spice"
    record = Path("records") / prov.record_path.name
    with publication_lock(), contextlib.ExitStack() as rollback:
        require_chain_head(supersedes)
        (EXPERIMENT_DIR / snapshot.parent).mkdir(exist_ok=True)
        for relative in (snapshot, record):
            destination = EXPERIMENT_DIR / relative
            os.link(staging / relative, destination)
            rollback.callback(destination.unlink)
        rollback.pop_all()
    path = EXPERIMENT_DIR / record
    print(f"\nRecord written: {os.path.relpath(path, evidence.REPO_ROOT)}")
    return path


def write_request_inputs(corners_dir: Path, old: Predecessor, request: dict) -> None:
    """Commit the deck body and request under `corners/<id>/requests/`."""
    requests_dir = corners_dir / "requests"
    requests_dir.mkdir()
    (requests_dir / BODY_NAME).write_bytes(old.body)
    (requests_dir / REQUEST_NAME).write_text(json.dumps(request, indent=2) + "\n")


def archive_units(report: dict, corners_dir: Path) -> tuple[list[str], list[str]]:
    """Copy each unit's ngspice log and generated deck into the evidence
    directory before the scratch context closes. Never overwrites."""
    logs_dir, decks_dir = corners_dir / "logs", corners_dir / "decks"
    logs_dir.mkdir(exist_ok=True)
    decks_dir.mkdir(exist_ok=True)
    logs, decks = [], []
    seen: set[str] = set()
    for corner in klt_sim.report_corners(report):
        name = _unit_name(corner)
        if name in seen:
            raise ValueError(f"two report corners name unit {name!r}")
        seen.add(name)
        artifacts = corner.get("artifacts") or {}
        for kind, directory, suffix, names in (("log", logs_dir, ".ngspice.log", logs),
                                               ("deck", decks_dir, ".corner.cir", decks)):
            source = Path(artifacts.get(kind) or "")
            if not artifacts.get(kind) or not source.is_file():
                continue
            target = directory / f"{name}{suffix}"
            if not target.exists():
                target.write_bytes(source.read_bytes())
            names.append(target.name)
    return sorted(logs), sorted(decks)


def _unit_name(corner: dict) -> str:
    """A report corner's harness corner id (`tt_27c_1.80v`), the name the
    predecessor's own logs carry; the artifact directory's name when the row
    reports no coordinates to build one from."""
    try:
        supply = (corner.get("params") or {}).get(SUPPLY_KEY)
        return corners_mod.corner_id(corner["process"], float(corner["temperature_c"]), float(supply))
    except (KeyError, TypeError, ValueError):
        return Path(((corner.get("artifacts") or {}).get("log")) or corner.get("slug") or "unit").parent.name


def run_noise_corners_replay(supersedes: str, backend: str | None = None,
               capacity_wait_s: float = klt_sim.DEFAULT_CAPACITY_WAIT_S) -> int:
    """Replay a `noise-corners` record on the batch fleet under the current
    PDK pin and mint its superseding record (issue #811).

    Every archived input is validated before anything is allocated or
    submitted. Publication requires one fresh job reporting the submitted
    body and all five readings at the nine corners, whose worker reports the
    target PDK pin, one ngspice version and one binary digest.
    `capacity_wait_s` may lengthen the harness's `--wait-for-capacity` but
    never shorten or drop it: a superseding grid requires the batch backend."""
    floor = klt_sim.DEFAULT_CAPACITY_WAIT_S
    if capacity_wait_s is None or not math.isfinite(capacity_wait_s) or capacity_wait_s < floor:
        print(f"Refusing capacity wait {capacity_wait_s!r}: it must be a finite number of seconds, at least {floor:g}.",
              file=sys.stderr)
        return 1
    if backend not in (None, "batch"):
        print("A superseding grid requires the batch backend.", file=sys.stderr)
        return 1
    gate = toolchain.preflight()
    if gate is not None:
        return gate
    try:
        old = load_predecessor(supersedes)
        require_chain_head(old.record_id)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot replay predecessor {supersedes!r}: {exc}", file=sys.stderr)
        return 1
    request = build_request(old.cids, backend="batch")

    try:
        with new_record(old.snapshot) as (prov, corners_dir):
            _replay(old, prov, corners_dir, request, capacity_wait_s)
    except (OSError, ValueError, klt_sim.SubmitError) as exc:
        print(f"Cannot publish a successor to {old.record_id}: {exc}", file=sys.stderr)
        return 1
    return 0


def _replay(old: Predecessor, prov: evidence.ProvenanceInfo, corners_dir: Path,
            request: dict, capacity_wait_s: float) -> None:
    record_id = prov.record_id
    write_request_inputs(corners_dir, old, request)
    with tempfile.TemporaryDirectory(prefix="comparator-noise-replay-") as scratch:
        stage = Path(scratch)
        (stage / BODY_NAME).write_bytes(old.body)
        (stage / REQUEST_NAME).write_text(json.dumps(request, indent=2) + "\n")
        report = klt_sim.submit(
            stage / REQUEST_NAME, stage / "out", backend="batch",
            capacity_wait_s=capacity_wait_s, label="comparator noise replay",
            report_path=corners_dir / "report.json",
        )
        log_names, deck_names = archive_units(report, corners_dir)

    shortfalls = replay_shortfalls(
        report, old.body, request, target_pdk_line(request), old.cids)
    if shortfalls:
        raise ValueError("; ".join(shortfalls))
    new = read_report(report)
    for cid in old.cids:
        print(f"  {cid}: inoise_total {new[cid]['se'] * 1000:.4f} mV rms, "
              f"differential (x sqrt(2)) {new[cid]['diff'] * 1000:.4f} mV rms")
    lines = record_lines(old, new, report, prov, log_names, deck_names)
    publish_record(prov, lines, old.record_id)
    binding = max(old.cids, key=lambda c: new[c]["diff"])
    print(f"\nOVERALL: {'PASS' if _passes(new[binding])[0] else 'FAIL'} vs. the ratified baseline "
          f"(binding corner {binding})")
