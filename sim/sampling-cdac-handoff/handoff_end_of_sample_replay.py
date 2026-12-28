#!/usr/bin/env python3
"""Replay of the pre-#236 end-of-SAMPLE handoff record on the batch fleet
(issue #811, family `sampling-cdac-handoff`, target 2 of 2).

Issue #811 requalifies every multi-corner simulation record under the current
`open_pdks` pin by minting an append-only successor per target: the same DUT,
stimulus, points and measurement cards, executed by `klt sim` on the batch
fleet, with the executing worker's PDK, ngspice version and ngspice binary
SHA-256 read off the batch report. This module is that replay for issue #95's
own record (`records/20260824-231304-144edeb.md`): does the CDAC array's
"previous code" -- held on the `SELp<i>`/`SELn<i>` bottom-plate switches
throughout SAMPLE -- corrupt the value the front end leaves on `TOP_P`/`TOP_N`
at the END of a 400 ns SAMPLE window. Ten decks: three differential input
points x three previous-code states at tt/27C/1.8V, plus the runner's `--full`
point (`worst_case_pp`, `prev_code_one`, ss). Each reads `v(TOP_P)` and
`v(TOP_N)` at 409 ns.

What the predecessor committed, and what this replay therefore checks against
(`load_predecessor()`):

* its record and its one printed table -- the only old values that exist: the
  predecessor archived no deck and no log, so the comparison is at its
  printed resolution (4 decimal places of mV on the Err columns, 6 on the
  settled volts);
* its netlist snapshot `netlist-snapshots/<id>.spice`, which must hash to the
  `DUT netlist sha256` its record states. The snapshot is the concatenation
  the archived writer built, the front-end fragment, two newlines, the CDAC
  fragment, and it is split again on the CDAC fragment's own header line, so
  the DUT every deck carries is the archived snapshot and nothing else.

The decks are rebuilt by the archived generator itself: the writer that
produced the record was committed, together with the record, its snapshot and
the two fragments, at `a237c79b1ea3eec8afbafaf655ba01c0d9f6a38f`, and its
`build_netlist()`, with the test points, code states, supplies, SAMPLE pulse
and `.control` block, is transcribed here verbatim. Nothing can check the
rebuilt decks against a committed deck -- none was committed -- so the record
says so, and the only faithfulness claims made are the two that are checked:
the DUT text is the snapshot at its recorded hash, and the rebuilt deck's
printed table is the record's.

Ten `klt sim` requests, one per deck, each naming `--backend batch`
explicitly (a single-unit request would otherwise step back to the local
backend and carry no worker digest): a request has one deck body, and the ten
decks differ in the body -- the two input source cards per test point and the
eighteen `SEL` drivers per code state. Each body is its deck's own circuit,
after the `.temp` card and before `.control`, with no literal rewritten; the
`.lib` card is request-owned and expanded by the executing worker against its
own PDK_ROOT. The two `.meas` cards and the `.tran` arguments are transcribed
verbatim. The predecessor's solver settings are carried, not re-derived: its
runner copied `sim/spiceinit` into every scratch run directory, so each
request declares the same five setting lines through `options.ngspice_init`.

The old-vs-new comparison is at the predecessor's printed resolution. The
campaign's one rule is its own: the tt points PASS when the largest
single-ended error is under half the provisional differential LSB (1.7578 mV,
DR-003 Item 2, DRAFT); the ss point is directional and ungated. A reading that
moved is listed, never graded.

Stdlib plus harness siblings only; the submit path is `klt_sim.submit()` and
the subprocess runner is injectable there, so every check is unit-testable
without `klt`, the PDK or the fleet.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple
SIM_DIR = Path(__file__).resolve().parent.parent
for _entry in (str(SIM_DIR), str(Path(__file__).resolve().parent)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
import handoff_replay as hr  # noqa: E402
from harness import evidence, klt_sim, toolchain  # noqa: E402
#: What a replayed record names as its writer, and what its predecessor must.
WRITER = "sim/sampling-cdac-handoff/run_handoff.py --replay-end-of-sample"
PREDECESSOR_WRITER = "sim/sampling-cdac-handoff/run_handoff.py"
#: The evidence directory, the runner's own (tests redirect it).
EXPERIMENT_DIR = hr.EXPERIMENT_DIR
BODY_NAME = hr.BODY_NAME
REQUEST_NAME = hr.REQUEST_NAME
KLT_MODELS = hr.KLT_MODELS
#: The commit that landed the predecessor's record, its snapshot, its two
#: fragments and the writer that produced them -- the generator transcribed
#: below.
ARCHIVED_GENERATOR_COMMIT = "a237c79b1ea3eec8afbafaf655ba01c0d9f6a38f"
#: The archived writer's own constants, verbatim.
TEST_POINTS = {
    "common_mode": (0.9, 0.9),
    "worst_case_pp": (1.6, 0.2),
    "worst_case_np": (0.2, 1.6),
}
CODE_STATES = {
    "prev_code_zero": [0] * 9,
    "prev_code_one": [1] * 9,
    "prev_code_alt": [i % 2 for i in range(9)],
}
VDD = 1.8
VCM = 0.9
TEMP_C = 27.0
LSB_DIFF_MV_PROVISIONAL = 3.5156
HALF_LSB_MV = LSB_DIFF_MV_PROVISIONAL / 2
SAMPLE_END_NS = 409.0
#: The `--full` point the archived writer added after its nine tt decks.
FULL_POINT = ("worst_case_pp", "prev_code_one", "ss")
#: The two `meas tran ... find` cards in the order the archived `.control`
#: block carries them.
CARD_ORDER = ("top_p_end", "top_n_end")
TRAN_ARGS = "1n 500n"
#: Per-unit wall-clock budget: one 500 ns transient on the front end and the
#: array, the sibling replay's own value (which drives three per unit).
TIMEOUT_S = 300.0
FLEET_MAX_JOB_S = hr.FLEET_MAX_JOB_S
FLEET_JOB_OVERHEAD_S = hr.FLEET_JOB_OVERHEAD_S
#: The predecessor prints Err at 4 decimal places of mV and the settled volts
#: at 6. Those printed resolutions are the replay's comparison tolerances: it
#: committed no log, so no finer old value exists to compare with.
PRINTED_DP = 4
PRINTED_RESOLUTION_MV = 10.0 ** -PRINTED_DP
SETTLED_DP = 6
CDAC_HEADER = "* cdac_array_dut.spice -- regenerated netlist FRAGMENT (devices only) for"
_RECORD_ID_RE = hr._RECORD_ID_RE
_ROW_RE = re.compile(
    r"^\| (?P<point>[a-z_]+) \| (?P<code>[a-z_]+) \| (?P<corner>tt|ss) \| (?P<vinp>[0-9.]+) \| "
    r"(?P<vinn>[0-9.]+) \| (?P<top_p>-?[0-9.]+) \| (?P<top_n>-?[0-9.]+) \| "
    r"(?P<err_p>-?[0-9.]+) \| (?P<err_n>-?[0-9.]+) \|$", re.M,
)
_TT_RESULT_RE = re.compile(
    r"\*\*tt/27C: (?P<verdict>PASS|FAIL)\.\*\* TOP_P/TOP_N settle to within (?P<tt_max>[0-9.]+) mV "
)
_OTHER_RESULT_RE = re.compile(r"flag\): (?P<other_max>[0-9.]+) mV\.\*\*")


def replay_units() -> list[tuple[str, str, str]]:
    """The predecessor's ten `(test point, code state, process corner)`
    decks, in the archived writer's own run order: the nine tt decks, then
    the `--full` ss point."""
    units = [(point, code, "tt") for point in TEST_POINTS for code in CODE_STATES]
    return [*units, FULL_POINT]


def unit_key(point: str, code: str, corner: str) -> str:
    """The archived writer's own `log_name` for a deck."""
    return f"{point}_{code}_{corner}"


def replay_job_bound_s(timeout_s: float = TIMEOUT_S) -> float:
    """The fleet's whole-job bound for one single-unit request."""
    return timeout_s + FLEET_JOB_OVERHEAD_S


def archived_deck(point: str, code: str, corner: str, fe_frag: str, cdac_frag: str, lib_path: str) -> str:
    """The archived writer's `build_netlist()`, verbatim, on the archived
    fragments. `lib_path` is the model library the `.lib` card names -- a card
    the request owns in the replay, so its path there is immaterial."""
    vinp, vinn = TEST_POINTS[point]
    code_bits = CODE_STATES[code]
    temp_c = TEMP_C
    lines = [
        f"* sampling-cdac-handoff verification (issue #95) -- corner={corner} temp={temp_c}C",
        f".lib {lib_path} {corner}",
        f".temp {temp_c}",
        "",
        f"Vdd VDD 0 dc {VDD}",
        "Vvss VSS 0 dc 0",
        f"Vrefp VREFP 0 dc {VDD}",
        "Vrefn VREFN 0 dc 0",
        f"Vinp VINP 0 dc {vinp}",
        f"Vinn VINN 0 dc {vinn}",
        f"Vvcm VCM 0 dc {VCM}",
        # SAMPLE: 0 (hold) -> VDD (sample) at 10ns, width 400ns, period 800ns
        # -- identical pulse shape to sim/sampling-frontend/run_transient.py.
        f"Vsample SAMPLE 0 pulse(0 {VDD} 10n 1n 1n 400n 800n)",
        "",
        "* SELp<i>/SELn<i>: ideal DC sources standing in for the SAR",
        "* sequencer's DOUT<i> register held at a fixed previous-conversion",
        "* code throughout SAMPLE (see module docstring).",
    ]
    for i, bit in enumerate(code_bits):
        selp = VDD if bit else 0.0
        seln = 0.0 if bit else VDD
        lines.append(f"Vselp{i} SELp{i} 0 dc {selp}")
        lines.append(f"Vseln{i} SELn{i} 0 dc {seln}")
    lines += [
        "",
        fe_frag,
        "",
        cdac_frag,
        "",
        ".control",
        f"tran {TRAN_ARGS}",
        f"meas tran top_p_end find v(TOP_P) at={SAMPLE_END_NS}n",
        f"meas tran top_n_end find v(TOP_N) at={SAMPLE_END_NS}n",
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def deck_measure_cards(deck: str) -> list[str]:
    """The deck's two `meas tran` commands as `.meas` cards, in the archived
    order, with its `.tran` arguments checked."""
    lines = deck.split("\n")
    try:
        begin, end = lines.index(".control"), lines.index(".endc")
    except ValueError as exc:
        raise ValueError("the deck has no .control ... .endc block") from exc
    cards: list[str] = []
    tran_args: str | None = None
    for line in lines[begin + 1:end]:
        stripped = line.strip()
        if stripped.startswith("tran "):
            tran_args = stripped.split(None, 1)[1].strip()
        elif stripped.startswith("meas tran "):
            cards.append("." + stripped)
    if tran_args != TRAN_ARGS or tuple(card.split()[2] for card in cards) != CARD_ORDER:
        raise ValueError("the deck does not carry the campaign's tran and two meas cards")
    return cards


def split_snapshot(snapshot: str) -> tuple[str, str]:
    """The archived writer's two fragments out of its combined snapshot: the
    front-end fragment, then two newlines, then the CDAC fragment from its own
    header line. Anything else is refused."""
    marker = "\n\n" + CDAC_HEADER
    if snapshot.count(marker) != 1:
        raise ValueError("the snapshot does not carry the CDAC fragment's header exactly once")
    index = snapshot.index(marker)
    fe_frag, cdac_frag = snapshot[:index], snapshot[index + 2:]
    if fe_frag + marker + cdac_frag[len(CDAC_HEADER):] != snapshot:
        raise ValueError("the snapshot does not split into the two fragments")
    return fe_frag, cdac_frag


def section(record_text: str, title_prefix: str) -> str:
    return hr.section(record_text, title_prefix)


def record_field(record_text: str, label: str) -> str | None:
    return hr.record_field(record_text, label)


def parse_record_id(supersedes: str) -> str:
    return hr.parse_record_id(supersedes)


def parse_predecessor_table(text: str) -> list[dict]:
    """The predecessor's ten test-point rows, as printed, checked against the
    archived writer's own run order, test points and arithmetic."""
    rows = [
        {k: (v if k in ("point", "code", "corner") else float(v)) for k, v in match.groupdict().items()}
        for match in _ROW_RE.finditer(section(text, "Test points"))
    ]
    keys = [unit_key(r["point"], r["code"], r["corner"]) for r in rows]
    want = [unit_key(*u) for u in replay_units()]
    if keys != want:
        raise ValueError("the predecessor's table is not the archived writer's ten points in its run order")
    for row in rows:
        if (row["vinp"], row["vinn"]) != TEST_POINTS[row["point"]]:
            raise ValueError(f"{row['point']}: the table's input differs from the archived test point")
        for side in ("p", "n"):
            err = (row[f"top_{side}"] - row[f"vin{side}"]) * 1000
            if f"{err:.{PRINTED_DP}f}" != f"{row[f'err_{side}']:.{PRINTED_DP}f}":
                raise ValueError(f"{row['point']}/{row['code']}/{row['corner']}: Err {side} is not its settled value less its input")
    return rows


def _abs_err(row: dict) -> float:
    """A row's larger-magnitude single-ended error in mV, read from the
    predecessor's printed columns or a replayed point's own."""
    return max(abs(row["err_p_mv"]), abs(row["err_n_mv"])) if "err_p_mv" in row else max(abs(row["err_p"]), abs(row["err_n"]))


class Predecessor(NamedTuple):
    record_id: str
    text: str
    snapshot: str
    fe_frag: str
    cdac_frag: str
    rows: list[dict]
    tt_verdict: str
    tt_max_mv: str
    other_max_mv: str | None
    decks: dict[str, str]


def tt_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["corner"] == "tt"]


def other_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["corner"] != "tt"]


def load_predecessor(supersedes: str) -> Predecessor:
    """Resolve and validate every replay input before allocating an evidence
    id or submitting."""
    record_id = parse_record_id(supersedes)
    text = (EXPERIMENT_DIR / "records" / f"{record_id}.md").read_text()
    if f"- **Record ID**: {record_id}" not in text.splitlines():
        raise ValueError("record ID differs from the requested predecessor")
    writer = re.search(r"^Written by `([^`]+)`", text, re.M)
    if writer is None or writer.group(1) != PREDECESSOR_WRITER:
        raise ValueError(f"the predecessor was not written by `{PREDECESSOR_WRITER}`")
    for label in ("Claim", "Netlist provenance", "Corner/point matrix", "Subset-corner justification"):
        if not record_field(text, label):
            raise ValueError(f"the predecessor record has no **{label}** line")
    environment = section(text, "Environment")
    for label in ("PDK", "ngspice", "DUT netlist sha256"):
        if not record_field(environment, label):
            raise ValueError(f"missing {label} in the predecessor's Environment block")
    snapshot = (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").read_text()
    if record_field(environment, "DUT netlist sha256") != f"`{evidence.sha256_text(snapshot)}`":
        raise ValueError("the committed snapshot differs from the predecessor's DUT netlist sha256")
    fe_frag, cdac_frag = split_snapshot(snapshot)
    if not fe_frag.startswith("* sampling_frontend_dut.spice -- regenerated netlist FRAGMENT"):
        raise ValueError("the snapshot's front-end half is not the front-end fragment")
    rows = parse_predecessor_table(text)
    tt = tt_rows(rows)
    if len(tt) != len(TEST_POINTS) * len(CODE_STATES):
        raise ValueError("the predecessor's tt rows are not the three test points at all three code states")
    result = section(text, "Result")
    match = _TT_RESULT_RE.search(result)
    if match is None:
        raise ValueError("the predecessor's Result states no tt verdict")
    tt_max = f"{max(_abs_err(r) for r in tt):.{PRINTED_DP}f}"
    if match.group("tt_max") != tt_max:
        raise ValueError("the predecessor's tt figure is not its table's largest tt error")
    verdict = "PASS" if float(tt_max) < HALF_LSB_MV else "FAIL"
    if match.group("verdict") != verdict:
        raise ValueError("the predecessor's tt verdict does not follow its own half-LSB rule")
    other_max = None
    others = other_rows(rows)
    if others:
        other_match = _OTHER_RESULT_RE.search(result)
        if other_match is None:
            raise ValueError("the predecessor's Result states no non-tt figure")
        other_max = f"{max(_abs_err(r) for r in others):.{PRINTED_DP}f}"
        if other_match.group("other_max") != other_max:
            raise ValueError("the predecessor's non-tt figure is not its table's largest non-tt error")
    decks = {
        unit_key(*unit): archived_deck(*unit, fe_frag, cdac_frag, hr.HISTORICAL_LIB)
        for unit in replay_units()
    }
    return Predecessor(record_id, text, snapshot, fe_frag, cdac_frag, rows, verdict, tt_max, other_max, decks)


class Unit(NamedTuple):
    """One replayed deck: its key, what it varies, and the deck it must run."""
    key: str
    point: str
    code: str
    process: str
    deck: str


class Request(NamedTuple):
    """One `klt sim` request: its name, the deck body, the request, and the
    unit it must return."""
    name: str
    body: str
    request: dict
    units: list[Unit]


def units(old: Predecessor) -> list[Unit]:
    return [Unit(unit_key(*u), u[0], u[1], u[2], old.decks[unit_key(*u)]) for u in replay_units()]


def body_text(circuit: list[str], key: str) -> str:
    """The deck body a request submits: a header saying what it is, then the
    archived deck's circuit, verbatim."""
    header = [
        "* sim/sampling-cdac-handoff -- `klt sim` replay deck body (issue #811, end-of-SAMPLE check).",
        f"* The circuit below is the archived writer's `{key}` deck, verbatim, after its",
        "* `.temp` card and before its `.control` block. klt sim supplies the .lib corner",
        "* section, .temp, the .tran analysis and the .meas cards.",
    ]
    return "\n".join(header + circuit) + "\n"


def build_request(unit: Unit) -> Request:
    deck = unit.deck
    cards = deck_measure_cards(deck)
    circuit = hr.deck_circuit_lines(deck)
    request: dict = {
        "netlist": BODY_NAME,
        "engine": "ngspice",
        "models": dict(KLT_MODELS),
        "corners": {"process": [unit.process], "temperature_c": [TEMP_C]},
        "analysis": {"kind": "tran", "args": TRAN_ARGS},
        "measurements": [{"name": name_, "spice": card, "unit": "V"} for name_, card in zip(CARD_ORDER, cards)],
        "options": {
            "timeout_s": TIMEOUT_S, "keep_artifacts": True,
            "save_vectors": klt_sim.saved_vectors(cards),
            "ngspice_init": hr.harness_init_lines(),
        },
        "backend": "batch",
    }
    return Request(unit.key, body_text(circuit, unit.key), request, [unit])


def build_replay(old: Predecessor) -> list[Request]:
    """Build the ten requests, one per deck, each body checked to be its own
    deck's circuit."""
    requests = [build_request(unit) for unit in units(old)]
    keys = [r.name for r in requests]
    if len(set(keys)) != len(keys) or len({r.body for r in requests}) != len(requests):
        raise ValueError("two decks share a key or a body")
    for req in requests:
        circuit = hr.deck_circuit_lines(req.units[0].deck)
        if req.body.split("\n")[len(req.body.split("\n")) - len(circuit) - 1:-1] != circuit:
            raise ValueError(f"the body does not carry its deck's circuit ({req.name})")
    return requests


def target_pdk_line(request: dict) -> str:
    return hr.target_pdk_line(request)

# ---------------------------------------------------------------------------
# Report reading and gates
# ---------------------------------------------------------------------------


def _unit_measurements(corner: dict, key: str) -> dict[str, float | None]:
    """Read each requested .meas exactly once."""
    measurements = corner.get("measurements")
    if not isinstance(measurements, list):
        raise ValueError(f"{key}: missing measurements array")
    values: dict[str, float | None] = {}
    for measurement in measurements:
        if not isinstance(measurement, dict):
            raise ValueError(f"{key}: invalid measurement {measurement!r}")
        name = measurement.get("name")
        if not isinstance(name, str) or name not in CARD_ORDER:
            raise ValueError(f"{key}: unrequested measurement {name!r}")
        if name in values:
            raise ValueError(f"{key}: duplicate measurement {name}")
        if "value" not in measurement:
            raise ValueError(f"{key}: measurement {name} has no value field")
        value = measurement["value"]
        if value is not None and not klt_sim.finite(value):
            raise ValueError(f"{key}: invalid value for {name}: {value!r}")
        values[name] = value
    missing = set(CARD_ORDER) - values.keys()
    if missing:
        raise ValueError(f"{key}: missing measurements: {', '.join(sorted(missing))}")
    return values


def decode_report(report: dict, req: Request) -> dict[str, float | None]:
    """One single-unit request's readings, matched to the requested corner
    before being returned."""
    unit = req.units[0]
    corners = klt_sim.report_corners(report)
    if len(corners) != 1:
        raise ValueError(f"{req.name}: expected one corner unit, found {len(corners)}")
    corner = corners[0]
    if not isinstance(corner, dict):
        raise ValueError(f"{req.name}: invalid corner unit {corner!r}")
    process, temp = corner.get("process"), corner.get("temperature_c")
    if process != unit.process or not klt_sim.finite(temp) or float(temp) != TEMP_C:
        raise ValueError(f"{req.name}: ran corner coordinates {(process, temp)!r}, not the deck's")
    supply, params = corner.get("supply_v"), corner.get("params")
    if supply != {}:
        raise ValueError(f"{req.name}: expected an empty supply override map, got {supply!r}")
    if params not in (None, {}):
        raise ValueError(f"{req.name}: ran parameter row {params!r}; the deck has no parameter")
    expected_id = f"{unit.process}/novdd/{TEMP_C:g}C"
    if corner.get("corner_id") != expected_id:
        raise ValueError(f"{req.name}: ran corner ID {corner.get('corner_id')!r}, expected {expected_id!r}")
    if str(corner.get("engine_exit_code")) != "0":
        raise ValueError(f"{req.name}: transient engine exit {corner.get('engine_exit_code')!r}")
    return _unit_measurements(corner, req.name)


def decode_point(req: Request, readings: dict[str, float | None]) -> dict:
    """The archived writer's own per-deck row: the settled volts and the
    single-ended errors in mV, as its table prints them."""
    unit = req.units[0]
    vinp, vinn = TEST_POINTS[unit.point]
    top_p, top_n = readings.get("top_p_end"), readings.get("top_n_end")
    complete = top_p is not None and top_n is not None
    return {
        "key": unit.key, "point": unit.point, "code": unit.code, "corner": unit.process,
        "vinp": vinp, "vinn": vinn, "top_p": top_p, "top_n": top_n, "complete": complete,
        "err_p_mv": None if top_p is None else (top_p - vinp) * 1000,
        "err_n_mv": None if top_n is None else (top_n - vinn) * 1000,
        "netlist": unit.deck,
    }


#: A solve that completed. `fail` is a completed solve outside a limit, which
#: stays eligible for a scientific FAIL record; `error`, `inconclusive` or no
#: status at all does not.
COMPLETED_STATUSES = ("pass", "fail")
KLU_LOG_LINE = "Using KLU as Direct Linear Solver"
INIT_UNVERIFIED_CODE = "batch_ngspice_init_unverified"


def solve_problems(report: dict, tag: str) -> list[str]:
    """Why the report does not describe a completed, error-free solve."""
    scopes = [("report", report)]
    for corner in klt_sim.report_corners(report):
        if not isinstance(corner, dict):
            continue
        scopes.append(("corner", corner))
        scopes += [(f"measurement {m.get('name')}", m)
                   for m in corner.get("measurements") or [] if isinstance(m, dict)]
    problems = []
    for scope, item in scopes:
        if item.get("status") not in COMPLETED_STATUSES:
            problems.append(f"{tag}: {scope} status {item.get('status')!r} is not a completed solve")
        for diagnostic in item.get("diagnostics") or []:
            if isinstance(diagnostic, dict) and diagnostic.get("severity") == "error":
                problems.append(f"{tag}: {scope} carries error diagnostic {diagnostic.get('code')!r}")
    return problems


def check_artifacts(report: dict, out_dir: Path, tag: str) -> None:
    """Require the unit's own log and deck, both inside this submission's
    output directory, and the log to name the KLU solver."""
    corners = [c for c in klt_sim.report_corners(report) if isinstance(c, dict)]
    if len(corners) != 1:
        raise ValueError(f"{tag}: expected one corner unit, found {len(corners)}")
    sources = klt_sim.require_unit_artifacts(corners[0], out_dir, ("log", "deck"), tag)
    if KLU_LOG_LINE not in sources["log"].read_text(errors="replace"):
        raise ValueError(f"{tag}: the log does not name the KLU solver")


def replay_info(report: dict) -> dict:
    return hr.replay_info(report)


def replay_shortfalls(report: dict, req: Request, target: str, point: dict) -> list[str]:
    """Why one request's report may NOT be published as part of a successor
    record (issue #811). An empty list is a qualifying report."""
    problems: list[str] = []
    tag = req.name
    info = replay_info(report)
    if info["sharded"] or len(info["jobs"]) != 1:
        problems.append(f"{tag}: expected one unsharded batch job with a job_id")
    else:
        job = info["jobs"][0]
        for field in ("job_id", "runner_klt_version", "client_klt_version"):
            value = job[field]
            if not isinstance(value, str) or value.strip().lower() in ("", "unknown", "none"):
                problems.append(f"{tag}: missing {field}")
        if job["state"] != "done" or str(job["exit_code"]) != "0":
            problems.append(f"{tag}: job {job['job_id']} reported state {job['state']}, exit {job['exit_code']}")
    if info["resolved_backend"] != "batch":
        problems.append(f"{tag}: expected the batch backend, got {info['resolved_backend']!r}")
    if info["worker_pdk"] != target:
        problems.append(f"{tag}: executing-worker PDK is not `{target}` (seen: {info['worker_pdks_seen'] or 'none'})")
    else:
        # This request selects the installed PDK. When models are staged, the
        # image stamp describes a different source from the models that ran.
        worker = (info["remote"] or {}).get("worker_environment") or {}
        pdk = worker.get("pdk") or {}
        stamp_scope, models_staged = pdk.get("stamp_scope"), pdk.get("models_staged")
        if stamp_scope != "executed" or models_staged is not False:
            problems.append(
                f"{tag}: worker PDK stamp does not establish the executed PDK pin "
                f"(stamp_scope={stamp_scope!r}, models_staged={models_staged!r})"
            )
    if not info["worker_ngspice"]:
        problems.append(f"{tag}: no single executing-worker ngspice version (seen: {info['worker_ngspice_seen'] or 'none'})")
    if info["worker_ngspice_binary_sha256"] is None:
        reason = info["worker_ngspice_binary_sha256_reason"]
        problems.append(f"{tag}: no executing-worker ngspice binary sha256" + (f" ({reason})" if reason else ""))
    for check in (lambda: hr.check_input_hash(report, req.body), lambda: hr.check_worker_init(report, req.request)):
        problem = check()
        if problem:
            problems.append(f"{tag}: {problem}")
    problems.extend(solve_problems(report, tag))
    try:
        decode_report(report, req)
    except ValueError as exc:
        problems.append(f"{tag}: {exc}")
    for key in ("err_p_mv", "err_n_mv"):
        if point[key] is None:
            problems.append(f"{tag}: {key} produced no read, so its transient did not complete")
    return problems


fleet_shortfalls = hr.fleet_shortfalls
require_chain_head = hr.require_chain_head

# ---------------------------------------------------------------------------
# Old vs new
# ---------------------------------------------------------------------------


def _mv(value: float) -> str:
    return f"{value:+.{PRINTED_DP}f}"


def _v(value: float) -> str:
    return f"{value:.{SETTLED_DP}f}"


def _same_mv(new: float, old: float) -> bool:
    return float(_mv(new)) == float(f"{old:.{PRINTED_DP}f}")


def _same_v(new: float, old: float) -> bool:
    return _v(new) == f"{old:.{SETTLED_DP}f}"


def _delta_mv(new: float, old: float) -> float:
    return float(_mv(new)) - float(f"{old:.{PRINTED_DP}f}")


def _by_key(points: list[dict]) -> dict[str, dict]:
    return {p["key"]: p for p in points}


def _worst(rows: list[dict], side_of: str = "err") -> tuple[dict, str, float]:
    """The row and side carrying the largest single-ended error, at the
    printed resolution."""
    best: tuple[dict, str, float] | None = None
    for row in rows:
        for side in ("p", "n"):
            err = row[f"err_{side}_mv"]
            if err is None:
                continue
            value = float(f"{abs(err):.{PRINTED_DP}f}")
            if best is None or value > best[2]:
                best = (row, f"TOP_{side.upper()}", value)
    if best is None:
        raise ValueError("no complete row to find the largest error in")
    return best


def _binding_text(rows: list[dict]) -> str:
    """The reading(s) carrying the largest single-ended error: every deck and
    side tied at the printed resolution, so a tie is named, not hidden."""
    value = _worst(rows)[2]
    ties = [(row["key"], f"TOP_{side.upper()}") for row in rows for side in ("p", "n")
            if row[f"err_{side}_mv"] is not None and float(f"{abs(row[f'err_{side}_mv']):.{PRINTED_DP}f}") == value]
    return ", ".join(f"`{key}`, `{node}`" for key, node in ties)


def code_state_spread_mv(points: list[dict], point_name: str) -> float | None:
    """The largest minus the smallest |Err| across the three code states at
    one tt test point, per side, at the printed resolution -- the figure
    behind the predecessor's "IDENTICAL across all three previous-code
    states"."""
    rows = [p for p in points if p["point"] == point_name and p["corner"] == "tt" and p["complete"]]
    if len(rows) != len(CODE_STATES):
        return None
    spread = 0.0
    for side in ("p", "n"):
        values = [float(f"{abs(r[f'err_{side}_mv']):.{PRINTED_DP}f}") for r in rows]
        spread = max(spread, max(values) - min(values))
    return spread


def code_state_range_mv(points: list[dict], point_name: str) -> float | None:
    """How far the sampled value moves across the three code states at one tt
    test point: the larger side's signed, unrounded range."""
    rows = [p for p in points if p["point"] == point_name and p["corner"] == "tt" and p["complete"]]
    if len(rows) != len(CODE_STATES):
        return None
    return max(max(r[f"err_{s}_mv"] for r in rows) - min(r[f"err_{s}_mv"] for r in rows) for s in ("p", "n"))


def comparison_lines(old: Predecessor, points: list[dict], record_id: str) -> list[str]:
    """Old vs new per deck and for the predecessor's own figures, at its
    printed resolution."""
    by_key = _by_key(points)
    order = [unit_key(*u) for u in replay_units()]
    done = [by_key[k] for k in order if by_key[k]["complete"]]
    if not done:
        raise ValueError("no deck produced its reads; nothing to compare")
    old_by_key = {unit_key(r["point"], r["code"], r["corner"]): r for r in old.rows}
    new_tt = [p for p in done if p["corner"] == "tt"]
    new_other = [p for p in done if p["corner"] != "tt"]
    res = f"{PRINTED_RESOLUTION_MV:.4f}"
    ids = f"`{old.record_id}` -> `{record_id}`"
    rule = (f"{res} mV, the predecessor's printed resolution; its one rule is informational against a DRAFT "
            f"row: largest tt error under half the provisional differential LSB ({HALF_LSB_MV:.4f} mV, DR-003 Item 2)")
    lines = [
        f"## Comparison with the superseded record (`{old.record_id}`, issue #811)", "",
        "The predecessor committed no deck and no log, so its printed table is the only old value that "
        f"exists: the old figures below are that table's, at its {PRINTED_DP} decimal places of mV (Err) and "
        f"{SETTLED_DP} of volts (settled), the new figures are this run's ten `klt sim` reports under "
        f"`corners/{record_id}/reports/`, printed the same way, and deltas are new minus old at that "
        f"resolution. A reading counts as unchanged when both print alike at {res} mV. The campaign's one "
        "rule is the predecessor's own -- the tt points pass when the largest single-ended error is under "
        "half the provisional differential LSB -- and it grades nothing ratified: `spec/target-spec.md` is "
        "DRAFT pending #1/#27, and the ss point is a directional check, not a gate. A reading that moved is "
        "a resolved difference between the two records and is listed, never graded.", "",
        "| record IDs | metric | units | old value | new value | delta | campaign tolerance |",
        "|---|---|---|---|---|---|---|",
    ]
    new_tt_max = max(float(f"{_abs_err(p):.{PRINTED_DP}f}") for p in new_tt) if new_tt else float("nan")
    new_other_max = max(float(f"{_abs_err(p):.{PRINTED_DP}f}") for p in new_other) if new_other else float("nan")
    new_tt_verdict = "PASS" if (new_tt and max(_abs_err(p) for p in new_tt) < HALF_LSB_MV) else "FAIL"
    lines.append(
        f"| {ids} | largest tt single-ended error (the predecessor's tt figure) | mV | {old.tt_max_mv} | "
        f"{new_tt_max:.{PRINTED_DP}f} | {new_tt_max - float(old.tt_max_mv):+.{PRINTED_DP}f} | {rule} |"
    )
    if old.other_max_mv is not None:
        lines.append(
            f"| {ids} | ss directional point: largest single-ended error (`{unit_key(*FULL_POINT)}`) | mV | "
            f"{old.other_max_mv} | {new_other_max:.{PRINTED_DP}f} | "
            f"{new_other_max - float(old.other_max_mv):+.{PRINTED_DP}f} | {res} mV, the predecessor's printed "
            "resolution; directional, ungated |"
        )
    spreads_old = [code_state_spread_mv([dict(r, complete=True, err_p_mv=r["err_p"], err_n_mv=r["err_n"]) for r in old.rows], name)
                   for name in TEST_POINTS]
    spreads_new = [code_state_spread_mv(points, name) for name in TEST_POINTS]
    spread_new_max = max(s for s in spreads_new if s is not None) if any(s is not None for s in spreads_new) else float("nan")
    lines.append(
        f"| {ids} | code-state spread: largest range of absolute error across the three states at any tt test point | mV | "
        f"{max(spreads_old):.{PRINTED_DP}f} | {spread_new_max:.{PRINTED_DP}f} | "
        f"{spread_new_max - max(spreads_old):+.{PRINTED_DP}f} | {res} mV, the predecessor's printed resolution |"
    )
    lines += [
        f"| {ids} | tt verdict against half the provisional LSB ({HALF_LSB_MV:.4f} mV) | PASS/FAIL | "
        f"{old.tt_verdict} | {new_tt_verdict if new_tt else 'INCOMPLETE'} | "
        f"{'0' if (new_tt and new_tt_verdict == old.tt_verdict) else ('--' if not new_tt else '1')} | "
        f"{HALF_LSB_MV:.4f} mV (DR-003 Item 2, DRAFT; the predecessor's own rule) |",
        f"| {ids} | decks with both reads | count of {len(order)} | {len(order)} | {len(done)} | "
        f"{len(done) - len(order):+d} | complete measurements at every deck (the predecessor's own completeness rule) |",
        "",
        "| deck | old TOP_P (V) | new TOP_P (V) | old TOP_N (V) | new TOP_N (V) | old Err P (mV) | new Err P (mV) | "
        f"delta P (mV) | old Err N (mV) | new Err N (mV) | delta N (mV) | unchanged at {res} mV |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    moved = []
    for key in order:
        o, p = old_by_key[key], by_key[key]
        if not p["complete"]:
            lines.append(f"| `{key}` | {_v(o['top_p'])} | INCOMPLETE | {_v(o['top_n'])} | INCOMPLETE | "
                         f"{o['err_p']:+.{PRINTED_DP}f} | -- | -- | {o['err_n']:+.{PRINTED_DP}f} | -- | -- | INCOMPLETE |")
            continue
        same = _same_mv(p["err_p_mv"], o["err_p"]) and _same_mv(p["err_n_mv"], o["err_n"])
        if not same:
            moved.append(key)
        lines.append(
            f"| `{key}` | {_v(o['top_p'])} | {_v(p['top_p'])} | {_v(o['top_n'])} | {_v(p['top_n'])} | "
            f"{o['err_p']:+.{PRINTED_DP}f} | {_mv(p['err_p_mv'])} | {_delta_mv(p['err_p_mv'], o['err_p']):+.{PRINTED_DP}f} | "
            f"{o['err_n']:+.{PRINTED_DP}f} | {_mv(p['err_n_mv'])} | {_delta_mv(p['err_n_mv'], o['err_n']):+.{PRINTED_DP}f} | "
            f"{'yes' if same else 'MOVED'} |"
        )
    largest = max(done, key=lambda p: max(abs(_delta_mv(p["err_p_mv"], old_by_key[p["key"]]["err_p"])),
                                           abs(_delta_mv(p["err_n_mv"], old_by_key[p["key"]]["err_n"]))))
    settled_moved = [p["key"] for p in done
                     if not (_same_v(p["top_p"], old_by_key[p["key"]]["top_p"]) and _same_v(p["top_n"], old_by_key[p["key"]]["top_n"]))]
    lines += [
        "",
        f"- **Measurement completeness**: {len(done)}/{len(order)} decks produced both reads here; {len(order)}/{len(order)} there."
        + ("" if len(done) == len(order) else " The incomplete deck is listed, not compared."),
        f"- **tt verdict**: {old.tt_verdict} there, {new_tt_verdict if new_tt else 'INCOMPLETE'} here"
        + (" -- the same verdict." if new_tt and new_tt_verdict == old.tt_verdict else " -- a different verdict."),
        f"- **Largest tt error**: {old.tt_max_mv} mV there, {new_tt_max:.{PRINTED_DP}f} mV here at "
        f"{_binding_text(new_tt)} -- the binding tt reading.",
        "- **ss directional point**: " + (
            f"{old.other_max_mv} mV there, {new_other_max:.{PRINTED_DP}f} mV here."
            if old.other_max_mv is not None and new_other
            else "not compared (incomplete here)."
        ),
        f"- **Per-side errors**: largest |delta| {max(abs(_delta_mv(largest['err_p_mv'], old_by_key[largest['key']]['err_p'])), abs(_delta_mv(largest['err_n_mv'], old_by_key[largest['key']]['err_n']))):.{PRINTED_DP}f} mV "
        f"at `{largest['key']}`; {len(done) - len(moved)}/{len(done)} compared decks unchanged at {res} mV"
        + (" (moved at " + ", ".join(f"`{k}`" for k in moved) + ")." if moved else "."),
        f"- **Settled volts**: {len(done) - len(settled_moved)}/{len(done)} compared decks print the same settled "
        f"`TOP_P`/`TOP_N` at {SETTLED_DP} decimal places"
        + (" (moved at " + ", ".join(f"`{k}`" for k in settled_moved) + ")." if settled_moved else "."),
        "- **Code-state independence** (the predecessor's \"IDENTICAL across all three previous-code states\" at every "
        "tt input point): " + "; ".join(
            f"`{name}` {a:.{PRINTED_DP}f} mV there, {'--' if b is None else f'{b:.{PRINTED_DP}f} mV'} here"
            for name, a, b in zip(TEST_POINTS, spreads_old, spreads_new)
        ) + ".",
        "",
    ]
    return lines


def runner_added_init(report: dict, request: dict) -> list[str]:
    return hr.runner_added_init(report, request)


def solver_init_sentence(report: dict, request: dict) -> str:
    return hr.solver_init_sentence(report, request)


def init_scope_sentence(reports: dict[str, dict]) -> str:
    """How far the workers' reports and logs go on the solver settings."""
    flagged = sum(
        any(d.get("code") == INIT_UNVERIFIED_CODE for d in r.get("diagnostics") or []) for r in reports.values()
    )
    return (
        "That is the request's contents as the worker reported them, not proof that ngspice applied them"
        + (f" ({flagged}/{len(reports)} reports carry `{INIT_UNVERIFIED_CODE}`)" if flagged else "")
        + ". Each archived log names KLU as the solver; application of the other settings, "
        "`set ng_nomodcheck` included, is unverified."
    )


def difference_lines(old: Predecessor, infos: list[dict], record_id: str, requests: list[Request],
                     reports: dict[str, dict]) -> list[str]:
    """The predecessor's environment against this run's, from its record and
    this run's reports."""
    old_env = section(old.text, "Environment")
    info = infos[0]
    job = info["jobs"][0]
    first = requests[0]
    instances = sorted({i["jobs"][0]["instance_type"] for i in infos if i["jobs"] and i["jobs"][0]["instance_type"]})
    return [
        "",
        "### Differences from the superseded record that bear on the comparison", "",
        f"- **PDK**: {record_field(old_env, 'PDK')} there, `{info['worker_pdk']}` here, on the executing worker.",
        f"- **Simulator**: {record_field(old_env, 'ngspice')} there (no binary digest recorded). Here: "
        f"`{info['worker_ngspice']}`, executing ngspice binary sha256 "
        f"`{info['worker_ngspice_binary_sha256']}` (`environment.engine_build.binary_sha256`), the same "
        "digest on every job of this run.",
        "- **Execution**: the predecessor ran the default mode of `sim/sampling-cdac-handoff/run_handoff.py` "
        "with `--record --full`, a local ngspice loop over ten per-point decks, one `ngspice -b` each. Here "
        "the same ten decks are ten single-unit `klt sim` requests on the batch fleet, each naming "
        f"`--backend batch` explicitly, on `{', '.join(instances)}`; client klt `{job['client_klt_version']}` "
        f"(`{job['runner_compatibility']}`), runner klt `{job['runner_klt_version']}`.",
        f"- **DUT**: the predecessor's snapshot `netlist-snapshots/{old.record_id}.spice`, byte-identical "
        f"here as `netlist-snapshots/{record_id}.spice` (sha256 `{evidence.sha256_text(old.snapshot)}`) -- "
        "no re-netlisting. It is the pre-issue-#236 `design/sampling_frontend.sch` fragment and the "
        "pre-DR-019 `design/cdac/cdac_array.sch` fragment (1.8988 um plates), unchanged; the current "
        "`testbench/*.spice` fragments are later revisions and are NOT used here. The batch jobs ran the "
        f"bodies under `corners/{record_id}/requests/` (ten `tb_body.spice`, each the circuit of its own deck; "
        f"the first, `{first.name}`, sha256 `{hashlib.sha256(first.body.encode('utf-8')).hexdigest()}`).",
        "- **Stimulus and measurement cards**: the archived writer's own. The predecessor committed no deck, "
        "so no committed deck can be reproduced; the decks are rebuilt by the writer that produced the "
        f"record, committed with it at `{ARCHIVED_GENERATOR_COMMIT}` and transcribed verbatim into "
        f"`{Path(__file__).name}` (test points, code states, supplies, SAMPLE pulse, `.tran` arguments and "
        "the two `meas tran` cards), on the byte-verified snapshot. The only faithfulness claims made are the "
        "two that are checked: the DUT text is the snapshot at its recorded hash, and the rebuilt table is "
        "the record's. See the deck differences below.",
        "- **Solver settings**: the predecessor's own. Its runner copied `sim/spiceinit` into its scratch run "
        "directory (`set ngbehavior=hsa`, `set skywaterpdk`, `set ng_nomodcheck`, `option noinit`, "
        "`option klu`), a file unchanged since; every request declares the same five setting lines through "
        f"`options.ngspice_init`, and {solver_init_sentence(reports[first.name], first.request)} "
        f"{init_scope_sentence(reports)} The requests drop none of the predecessor's lines, but this run does "
        "not by itself rule out the #1361 effect (`set ng_nomodcheck` moves a settled reading at the `ff` "
        "corner) as a difference between the two records.",
        "- **Per-unit provenance**: each report names the submitted body's SHA-256 in "
        "`provenance.input.content_hash` and the requested corner ID, "
        f"process and temperature ({TEMP_C:g} C), with no supply or parameter overrides. "
        "Every worker's PDK stamp has `stamp_scope=executed` and `models_staged=false`.",
        "",
    ]


def deck_difference_lines(requests: list[Request], reports: dict[str, dict]) -> list[str]:
    """What differs between an archived deck and the deck a unit ran."""
    first = requests[0]
    return [
        "## Deck differences from the predecessor's decks", "",
        "Each is a consequence of the request owning the corner and the analysis, not a change of circuit, "
        "stimulus or measurement:", "",
        f"- **Model library card.** the archived deck named the model library by an absolute path into the "
        f"harness's install on the host that minted it (`{hr.HISTORICAL_LIB}`); the record states no path, "
        "and a fleet run cannot carry one. The request names the same library file and section through "
        "`models`, and `klt sim` emits the `.lib` card per corner, expanded by the executing worker against "
        "its own PDK_ROOT.",
        "- **No literal rewritten.** unlike a multi-corner body, each request carries one deck, so its body "
        "is that deck's circuit verbatim -- the seven rails and input sources, the SAMPLE pulse, the "
        "eighteen `SEL` drivers and the two DUT fragments with their header comments and `.GLOBAL`. The "
        "ten decks differ in the body, which is why there are ten requests and not one.",
        "- **Deck mechanics owned by the request.** the `.temp` card moved into the request's `corners` axes, "
        "the `tran` arguments into `analysis`, and the `.control` block's two `meas tran` commands into "
        "`measurements[].spice` as the same `.meas` cards in the same order. `klt sim` owns the `.control` "
        "wrapper and the `save` set, which is exactly the two vectors the cards read "
        "(`v(TOP_P)`, `v(TOP_N)`). Both cards are fixed-time `find` reads, so neither carries the "
        "`on_unreached` flag a crossing card would.",
        "- **Solver and init.** the predecessor's `sim/spiceinit` is carried verbatim through "
        "`options.ngspice_init`; "
        f"{solver_init_sentence(reports[first.name], first.request)} {init_scope_sentence(reports)} The predecessor ran its decks one at "
        "a time and recorded no thread setting.",
        "- **Title.** the archived deck's title comment named its corner; the generated deck carries "
        "`klt sim`'s own header and the corner in its `corner_id`.",
        "",
    ]


def record_lines(old: Predecessor, points: list[dict], requests: list[Request], reports: dict[str, dict],
                 infos: list[dict], prov: evidence.ProvenanceInfo, archived: dict[str, dict]) -> list[str]:
    """The superseding record, from the ten replayed batch reports."""
    record_id = prov.record_id
    info = infos[0]
    order = [unit_key(*u) for u in replay_units()]
    by_key = _by_key(points)
    done = [by_key[k] for k in order if by_key[k]["complete"]]
    if not done:
        raise ValueError("no transient produced its reads; nothing to record")
    new_tt = [p for p in done if p["corner"] == "tt"]
    new_other = [p for p in done if p["corner"] != "tt"]
    tt_max = max(float(f"{_abs_err(p):.{PRINTED_DP}f}") for p in new_tt) if new_tt else float("nan")
    tt_under = bool(new_tt) and max(_abs_err(p) for p in new_tt) < HALF_LSB_MV
    tt_verdict = "PASS" if tt_under else ("FAIL" if new_tt else "INCOMPLETE")
    other_max = max(float(f"{_abs_err(p):.{PRINTED_DP}f}") for p in new_other) if new_other else float("nan")
    ranges = {name: code_state_range_mv(points, name) for name in TEST_POINTS}
    lines: list[str] = []
    a = lines.append
    a("# sampling-cdac-handoff -- end-of-SAMPLE check (issue #95) -- replay on the batch fleet -- " + record_id)
    a("")
    a(f"- **Record ID**: {record_id}")
    a(f"- **Claim**: the same claim as [`records/{old.record_id}.md`]({old.record_id}.md) -- "
      + record_field(old.text, "Claim"))
    a(
        "- **Supersession**: issue #811's requalification under the current `open_pdks` pin: this record "
        f"supersedes [`records/{old.record_id}.md`]({old.record_id}.md) for the same claim. It replays that "
        "record's own ten transient decks -- three differential test points at three CDAC previous-code "
        "states at tt/27C/1.8V, plus its `--full` ss point -- rebuilt by the archived writer on its archived "
        "DUT snapshot, their circuit, stimulus and `.meas` cards unchanged, submitted as ten single-unit "
        "`klt sim` requests on the batch fleet, and the section \"Comparison with the superseded record\" "
        "below states what the two runs share and what differs between them."
    )
    a(
        f"- **Netlist provenance**: archived DUT `netlist-snapshots/{old.record_id}.spice` (the predecessor's "
        f"own combined fragment snapshot, byte-identical here as `netlist-snapshots/{record_id}.spice`) -- no "
        "re-netlisting: the pre-#236 front-end fragment and the pre-DR-019 CDAC fragment, not the current "
        f"`testbench/*.spice`. The deck bodies and requests every unit ran are committed under "
        f"`corners/{record_id}/requests/`; the predecessor's committed evidence is its one printed table."
    )
    a(f"- **Corner/point matrix**: {record_field(old.text, 'Corner/point matrix')}")
    a(f"- **Subset-corner justification**: {record_field(old.text, 'Subset-corner justification')}")
    a(
        "- **Binding tt reading (largest single-ended error)**: "
        + (f"{_binding_text(new_tt)} {tt_max:.{PRINTED_DP}f} mV" if new_tt else "INCOMPLETE")
        + " -- recorded regardless of outcome."
    )
    a(
        f"- **Overall**: tt/27C {tt_verdict} ({len(done)}/{len(order)} decks produced both reads: "
        f"{len(new_tt)}/{len(order) - len(other_rows(old.rows))} tt decks, "
        f"{len(new_other)}/{len(other_rows(old.rows))} non-tt). The non-tt point is a directional check, not "
        "a gate. Informational: no ratified spec row is graded."
    )
    a("")
    a("## `klt sim` runs")
    a("")
    a("| request | batch job | state | exit | instance | elapsed (s) | units | runner klt | client klt | "
      "compatibility | executing PDK | executing simulator |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for req, inf in zip(requests, infos):
        job = inf["jobs"][0]
        a(
            f"| `{req.name}` | `{job['job_id']}` | `{job['state']}` | `{job['exit_code']}` | "
            f"`{job['instance_type']}` | {job['elapsed_seconds']} | {len(req.units)} | "
            f"`{job['runner_klt_version']}` | `{job['client_klt_version']}` | `{job['runner_compatibility']}` | "
            f"`{inf['worker_pdk']}` | `{inf['worker_ngspice']}` |"
        )
    a("")
    a("- report statuses: " + ", ".join(f"`{req.name}` `{reports[req.name].get('status')}`" for req in requests)
      + f"; backend `{info['resolved_backend']}`; {len(points)} units in all")
    a(f"- requests and deck bodies: `corners/{record_id}/requests/<request>/{REQUEST_NAME}` and `{BODY_NAME}`; "
      f"raw reports: `corners/{record_id}/reports/<request>.json`")
    a(f"- executing ngspice binary sha256 (worker): `{info['worker_ngspice_binary_sha256']}`, sourced "
      "from each report's `environment.engine_build.binary_sha256`, equal to each worker capture's and "
      "the same on every job")
    a("")
    lines += deck_difference_lines(requests, reports)
    a("## Test points")
    a("")
    a("| Point | Code | Corner | VINP | VINN | TOP_P settled | TOP_N settled | Err P (mV) | Err N (mV) |")
    a("|---|---|---|---|---|---|---|---|---|")
    for key in order:
        p = by_key[key]
        if not p["complete"]:
            a(f"| {p['point']} | {p['code']} | {p['corner']} | {p['vinp']} | {p['vinn']} | INCOMPLETE | INCOMPLETE | -- | -- |")
            continue
        a(f"| {p['point']} | {p['code']} | {p['corner']} | {p['vinp']} | {p['vinn']} | "
          f"{_v(p['top_p'])} | {_v(p['top_n'])} | {_mv(p['err_p_mv'])} | {_mv(p['err_n_mv'])} |")
    a("")
    a(
        f"LSB (differential, provisional per DR-003, pending #27): {LSB_DIFF_MV_PROVISIONAL} mV -- the max "
        f"|TOP_x - VINx| single-ended error across every tt-corner point/code combination above is "
        f"{tt_max:.{PRINTED_DP}f} mV"
        + (f", {'under' if tt_under else 'NOT under'} one provisional half-LSB even single-ended; the largest "
           f"differential error |Err P - Err N| across them is "
           f"{max(abs(p['err_p_mv'] - p['err_n_mv']) for p in new_tt):.{PRINTED_DP}f} mV." if new_tt else ".")
    )
    a("")
    a("## Result")
    a("")
    if len(done) < len(order):
        bad = ", ".join(f"`{k}`" for k in order if not by_key[k]["complete"])
        a(f"- **{len(order) - len(done)}/{len(order)} transient runs produced incomplete measurements ({bad})** "
          "-- partial evidence at those points, not a passing or a failing result, until re-run clean.")
    measured = [r for r in ranges.values() if r is not None]
    bound = max(measured) if len(measured) == len(TEST_POINTS) else None
    if bound is None:
        range_summary = "The code-state range is incomplete."
    else:
        relation = "below" if bound < HALF_LSB_MV else "at or above"
        range_summary = (
            "With BPREF wired as in the archived DUT, the largest observed change across previous codes "
            f"was {bound:.{PRINTED_DP}f} mV, {relation} the draft half-LSB."
        )
    old_points = [dict(r, complete=True, err_p_mv=r["err_p"], err_n_mv=r["err_n"]) for r in old.rows]
    old_bound = max(code_state_range_mv(old_points, name) for name in TEST_POINTS)
    a(
        f"**tt/27C: {tt_verdict}.** At the end of the 400ns SAMPLE window the largest single-ended error of "
        f"TOP_P/TOP_N from their analog inputs, over every tested differential input point and CDAC-array "
        f"'previous code' state, is {tt_max:.{PRINTED_DP}f} mV, {'under' if tt_under else 'NOT under'} the "
        f"draft half-LSB ({HALF_LSB_MV:.4f} mV, DR-003 Item 2). At fixed input the sampled value ranges "
        "across the three previous-code states by "
        + ", ".join(f"`{n}` {'--' if r is None else f'{r:.{PRINTED_DP}f} mV'}" for n, r in ranges.items())
        + f". {range_summary} The predecessor's Result sentence calls the error identical across the states; "
        f"its own table ranges by up to {old_bound:.{PRINTED_DP}f} mV."
    )
    if new_other:
        exceeds = max(_abs_err(p) for p in new_other) >= HALF_LSB_MV
        a("")
        a(
            f"**Non-tt corner(s) (directional check only, NOT a pass/fail gate): {other_max:.{PRINTED_DP}f} mV.** "
            f"This {'EXCEEDS' if exceeds else 'does not exceed'} half the provisional LSB "
            f"({HALF_LSB_MV:.4f} mV) at the ss corner on the worst_case_pp point. This circuit loads TOP_P/TOP_N "
            "with BOTH the front end's own Csamp_p/Csamp_n AND the real CDAC array's bit capacitors, roughly "
            "double the load DR-004's Sa/Sd sizing fix was verified against. "
            + ("It is a settling concern of the pre-#236 schematic this record replays; " if exceeds else
               "This record replays the pre-#236 schematic; ")
            + "the current schematic's assembled-load acquisition is measured by the `--corners` records in this "
            "directory, which read a residual at the DR-006 phase budget, not the error at the end of a 400 ns "
            "window. It does not enter the tt verdict."
        )
    a("")
    lines += comparison_lines(old, points, record_id)
    lines += difference_lines(old, infos, record_id, requests, reports)
    a("## Raw evidence archived from the batch runs")
    a("")
    for name, files in archived.items():
        a(f"- `{name}` ({len(files['log'])} unit{'' if len(files['log']) == 1 else 's'}): "
          + ", ".join(f"`corners/{record_id}/logs/{n}`" for n in files["log"]))
    a(f"- the deck each unit ran (`corner.cir`, {sum(len(f['deck']) for f in archived.values())}): "
      + ", ".join(f"`corners/{record_id}/decks/{n}`" for f in archived.values() for n in f["deck"]))
    a("")
    env = klt_sim.executing_environment(prov, infos)
    a("**Uncontrolled difference.** " + env["note"])
    a("")
    lines += evidence.environment_block(
        env["pdk"], env["ngspice"], evidence.sha256_text(old.snapshot),
        {"DUT netlist sha256 covers": (
            f"the combined front-end + CDAC fragment text of [`records/{old.record_id}.md`]({old.record_id}.md) "
            f"(`netlist-snapshots/{old.record_id}.spice`), so the two are directly comparable"
        ),
         "Archived writer": f"`sim/sampling-cdac-handoff/run_handoff.py` at `{ARCHIVED_GENERATOR_COMMIT}`",
         "tran step": "1 ns",
         "klt (client)": info["jobs"][0]["client_klt_version"],
         "klt (fleet runner)": info["jobs"][0]["runner_klt_version"],
         **env["attribution_extra"]})
    a("")
    lines += evidence.footer_lines(WRITER, old.record_id)
    return lines

# ---------------------------------------------------------------------------
# Submission and publication
# ---------------------------------------------------------------------------


publication_lock = hr.publication_lock
new_record = hr.new_record
publish_record = hr.publish_record
write_request_inputs = hr.write_request_inputs


def _unit_namer(req: Request):
    """Name the unit by its key when the report supplies coordinates."""
    def unit_name(corner: dict) -> str | None:
        try:
            if corner["process"] == req.units[0].process and float(corner["temperature_c"]) == TEMP_C:
                return req.units[0].key
        except (KeyError, TypeError, ValueError):
            return None
        return None
    return unit_name


def run_replay(
    supersedes: str, *, backend: str | None = None, quiet: bool = False,
    capacity_wait_s: float = klt_sim.DEFAULT_CAPACITY_WAIT_S,
    dry_run: bool = False, workdir: Path | None = None,
) -> int:
    """Replay the end-of-SAMPLE record's ten decks as ten single-unit `klt
    sim` requests on the batch fleet and mint its superseding record (issue
    #811).
    The predecessor, its snapshot at its recorded hash and its own table are
    validated before anything is allocated or submitted; the record is
    published only when every report's input hash is its submitted body's,
    every unit ran its deck's corner without supply or parameter overrides and
    completed its transient, and all ten jobs establish the same executing
    PDK pin, ngspice version and binary digest.
    `capacity_wait_s` may lengthen the harness's `--wait-for-capacity` but
    never shorten or drop it: a superseding replay requires the batch
    backend. `dry_run` stages the requests under `workdir` and stops."""
    floor = klt_sim.DEFAULT_CAPACITY_WAIT_S
    if capacity_wait_s is None or not math.isfinite(capacity_wait_s) or capacity_wait_s < floor:
        print(
            f"Refusing capacity wait {capacity_wait_s!r}: it must be a finite number of seconds, "
            f"at least {floor:g}.", file=sys.stderr,
        )
        return 1
    if backend not in (None, "batch"):
        print("A superseding replay requires the batch backend.", file=sys.stderr)
        return 1
    gate = toolchain.preflight()
    if gate is not None:
        return gate
    try:
        old = load_predecessor(supersedes)
        if not dry_run:
            require_chain_head(old.record_id)
        requests = build_replay(old)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot replay predecessor {supersedes!r}: {exc}", file=sys.stderr)
        return 1
    bound = replay_job_bound_s()
    if bound > FLEET_MAX_JOB_S:
        print(f"Refusing to submit: the job bound {bound:g} s exceeds the fleet ceiling {FLEET_MAX_JOB_S:g} s.",
              file=sys.stderr)
        return 1
    if dry_run:
        stage = workdir or Path(tempfile.mkdtemp(prefix="handoff-end-of-sample-replay-"))
        stage.mkdir(parents=True, exist_ok=True)
        for req in requests:
            write_request_inputs(stage, req)
        print(f"wrote {len(requests)} deck bodies and requests under {stage}")
        return 0
    try:
        with new_record(old.snapshot) as (prov, corners_dir):
            return _run_jobs(old, requests, prov, corners_dir, capacity_wait_s, quiet)
    except (OSError, ValueError, klt_sim.SubmitError) as exc:
        print(f"Cannot publish a successor to {old.record_id}: {exc}", file=sys.stderr)
        return 1


def _run_jobs(old: Predecessor, requests: list[Request], prov: evidence.ProvenanceInfo,
              corners_dir: Path, capacity_wait_s: float, quiet: bool) -> int:
    points: list[dict] = []
    reports: dict[str, dict] = {}
    infos: list[dict] = []
    shortfalls: list[str] = []
    archived: dict[str, dict] = {}
    target = target_pdk_line(requests[0].request)
    for req in requests:
        write_request_inputs(corners_dir / "requests", req)
        with tempfile.TemporaryDirectory(prefix="handoff-end-of-sample-replay-") as scratch:
            stage = Path(scratch)
            (stage / BODY_NAME).write_text(req.body)
            (stage / REQUEST_NAME).write_text(json.dumps(req.request, indent=2) + "\n")
            report = klt_sim.submit(
                stage / REQUEST_NAME, stage / "out", backend="batch",
                capacity_wait_s=capacity_wait_s, label=f"handoff end-of-SAMPLE replay ({req.name})",
                report_path=corners_dir / "reports" / f"{req.name}.json",
            )
            check_artifacts(report, stage / "out", req.name)
            archived[req.name] = klt_sim.copy_corner_artifacts(
                report, {"log": corners_dir / "logs", "deck": corners_dir / "decks"},
                unit_name=_unit_namer(req),
            )
        reports[req.name] = report
        infos.append(replay_info(report))
        point = decode_point(req, decode_report(report, req))
        points.append(point)
        shortfalls.extend(replay_shortfalls(report, req, target, point))
    shortfalls.extend(fleet_shortfalls(infos))
    if shortfalls:
        raise ValueError("; ".join(shortfalls))
    if not quiet:
        for p in points:
            if not p["complete"]:
                print(f"  {p['key']}: INCOMPLETE (a read is missing)")
                continue
            print(f"  {p['key']}: TOP_P {p['top_p']:.6f} V ({p['err_p_mv']:+.4f} mV), "
                  f"TOP_N {p['top_n']:.6f} V ({p['err_n_mv']:+.4f} mV)")
    lines = record_lines(old, points, requests, reports, infos, prov, archived)
    publish_record(prov, lines, old.record_id)
    complete = [p for p in points if p["complete"]]
    print(
        f"\nOVERALL: {'PASS' if len(complete) == len(points) else 'FAIL'} "
        f"({len(complete)}/{len(points)} transient runs produced both reads)"
    )
    return 0 if len(complete) == len(points) else 1


if __name__ == "__main__":
    raise SystemExit(run_replay(sys.argv[1] if len(sys.argv) > 1 else ""))
