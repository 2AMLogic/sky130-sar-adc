#!/usr/bin/env python3
"""Replay of a `--corners` acquisition-settling record on the batch fleet
(issue #811, family `sampling-acquisition-settling`).

Issue #811 requalifies every multi-corner simulation record under the current
`open_pdks` pin by minting an append-only successor per target: the same DUT,
stimulus, corner IDs and measurement cards, executed by `klt sim` on the batch
fleet, with the executing worker's PDK, ngspice version and ngspice binary
SHA-256 read off the batch report. This module is that replay for the sampling
front end's acquisition-window settling campaign.

What "the same" is checked against, before anything is allocated or submitted
(`load_predecessor()`):

* the predecessor's record, its printed per-corner table (the only old values
  that exist: it committed decks, not logs) and its netlist snapshot, whose
  SHA-256 must equal the one its record states and which must be its committed
  tt/27C/1.8V deck byte for byte;
* each of its nine committed decks under `corners/<id>/`: `build_transient()`
  must still reproduce it byte for byte at the deck's own historical `.lib`
  path, so the generator this replay inspects is the one that built it.

The request is then built from the decks themselves (`build_replay()`): one
shared body whose only supply-derived literals (the VDD source and the SAMPLE
pulse high level) are spelled on a `corners.params` parameter, checked at
every supply to reproduce that supply's committed deck line for line, with
the eight `.meas` cards and the `.tran` arguments transcribed verbatim.

The predecessor's solver settings are carried, not re-derived: its runner
copied `sim/spiceinit` into every scratch run directory, so the request
declares the same five setting lines through `options.ngspice_init` (the
#1361 diagnostic found that dropping `set ng_nomodcheck` moves a settled
reading at the `ff` corner).

The old-vs-new comparison is at the predecessor's printed resolution (four
decimal places of mV). The campaign is informational -- no ratified spec row
is graded -- and the half-LSB figure is the DRAFT DR-003 reference scale the
predecessor quoted, so a reading that moved is listed, never graded.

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

SIM_DIR = Path(__file__).resolve().parent.parent
for _entry in (str(SIM_DIR), str(Path(__file__).resolve().parent)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import run_acquisition_settling as ras  # noqa: E402
from harness import corners as corners_mod, evidence, klt_sim, pdk, toolchain  # noqa: E402
from report.supersession import find_superseding_sibling  # noqa: E402

#: What a replayed record names as its writer, and what its predecessor must.
WRITER = "sim/sampling-acquisition-settling/run_acquisition_settling.py --replay"
PREDECESSOR_WRITER = "sim/sampling-acquisition-settling/run_acquisition_settling.py"

#: The evidence directory, the runner's own (tests redirect it).
EXPERIMENT_DIR = ras.EXPERIMENT_DIR

BODY_NAME = "tb_body.spice"
REQUEST_NAME = "request.json"
KLT_MODELS = {"pdk": "sky130A", "lib": "libs.tech/combined/sky130.lib.spice"}
#: The `corners.params` axis: the one supply-derived literal the body spells.
SUPPLY_KEY = "vdd_val"

#: The `.lib` path the predecessor's committed decks named: the harness's
#: install on the host that minted them. `build_transient()` spells
#: `info.ngspice_lib` verbatim, so the archived decks are regenerated against
#: this path and nothing else.
HISTORICAL_LIB = "/home/ubuntu/.volare/sky130A/libs.tech/combined/sky130.lib.spice"

#: Per-unit wall-clock budget, the sibling replays' value. A nine-unit
#: request's serial bound is 9 x 300 s + 120 s = 2820 s, under the fleet's
#: 3600 s whole-job ceiling.
TIMEOUT_S = 300.0
FLEET_MAX_JOB_S = 3600.0
FLEET_JOB_OVERHEAD_S = 120.0

#: The predecessor prints its residuals at 4 decimal places of mV. That
#: printed resolution is the replay's comparison tolerance: the predecessor
#: committed decks, not logs, so no finer old value exists to compare with.
PRINTED_DP = 4
PRINTED_RESOLUTION_MV = 10.0 ** -PRINTED_DP

CROSSING_NAMES = tuple(ras.TRIG_TARG_NAMES)
FIND_NAMES = tuple(ras.MEASURE_NAMES)
#: The eight `meas tran` cards in the order the committed decks carry them.
CARD_ORDER = (
    *CROSSING_NAMES[:2], *FIND_NAMES[:2], *CROSSING_NAMES[2:], *FIND_NAMES[2:],
)
HALF_LSB_MV = ras.LSB_DIFF_MV_PROVISIONAL / 2

_TITLE_RE = re.compile(
    r"^\* sampling-frontend acquisition-window settling \(issue #121\) -- "
    r"corner=(\S+) temp=(-?[0-9.]+)C$"
)
_RECORD_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,}")
_SIGNED_MV_RE = re.compile(r"[+-]\d+\.\d{4}")
_RATIO_RE = re.compile(r"\d+\.\dx")
_BINDING_RE = re.compile(
    r"\*\*Binding corner \(largest residual\): `([^`]+)`\*\*.*?"
    r"Best corner: `([^`]+)`", re.S
)


def replay_points() -> list[tuple[str, str, float, float]]:
    """The ratified nine-point OAT star as `(corner_id, process, temp_c,
    supply_v)`, in `corners_mod.sweep()` order -- the order the predecessor's
    table lists its corners in."""
    return [
        (cid, process, temp_c, supply_v)
        for process, temp_c, supply_v, cid in corners_mod.sweep(
            ras.VDD, ras.SUPPLY_TOLERANCE, ras.PROCESS_CORNERS, ras.TEMPS_C, quiet=True
        )
    ]


def replay_supplies() -> list[float]:
    """The grid's distinct supplies, ascending -- the `corners.params` row."""
    return sorted({supply_v for _cid, _p, _t, supply_v in replay_points()})


def baseline_cid() -> str:
    return corners_mod.corner_id("tt", 27.0, ras.VDD)


def replay_job_bound_s(n_units: int, timeout_s: float = TIMEOUT_S) -> float:
    """The fleet's whole-job bound for one request: every unit's timeout,
    serially, plus its fixed overhead."""
    return n_units * timeout_s + FLEET_JOB_OVERHEAD_S


def historical_pdk_info() -> pdk.PdkInfo:
    """A PDK info whose library path is the predecessor's own."""
    root = Path("/nonexistent")
    return pdk.PdkInfo(
        root=root, variant="sky130A", variant_dir=root / "sky130A",
        ngspice_lib=Path(HISTORICAL_LIB), open_pdks_commit_expected="", found=False,
    )


def historical_deck(process: str, temp_c: float, supply_v: float) -> str:
    """`build_transient()` at the predecessor's own `.lib` path."""
    return ras.build_transient(
        corner=process, temp_c=temp_c, vdd=supply_v, info=historical_pdk_info()
    )


def harness_init_lines() -> list[str]:
    """The setting lines of `sim/spiceinit`, verbatim: what the predecessor's
    runner copied into its scratch run directory as `.spiceinit`."""
    return [
        line for line in (SIM_DIR / "spiceinit").read_text().split("\n")
        if line and not line.startswith("*")
    ]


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


def _table_rows(text: str, header_contains: str) -> list[list[str]]:
    """The body rows of the first Markdown table whose header row contains
    `header_contains`, each row as a list of stripped cells."""
    rows: list[list[str]] = []
    in_table = False
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|"):
            if in_table:
                break
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not in_table:
            if header_contains in stripped:
                in_table = True
            continue
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def parse_predecessor_table(text: str) -> dict[str, dict]:
    """The predecessor's per-corner worst-node table: `corner_id -> row`, with
    each residual exactly as printed and its half-LSB ratio. A corner the
    predecessor marked INCOMPLETE has no old value to compare with."""
    table: dict[str, dict] = {}
    for cells in _table_rows(text, "Residual @ budget (mV)"):
        if len(cells) != 5:
            raise ValueError("a per-corner worst-node row does not have 5 cells")
        cid = cells[0].strip("`")
        if cells[2] == "INCOMPLETE" or cells[3] == "INCOMPLETE":
            raise ValueError(f"{cid}: the predecessor recorded an incomplete corner")
        if not (_SIGNED_MV_RE.fullmatch(cells[2]) and _SIGNED_MV_RE.fullmatch(cells[3])
                and _RATIO_RE.fullmatch(cells[4])):
            raise ValueError(f"{cid}: the predecessor's row is not printed at its own format")
        table[cid] = {
            "worst_node": cells[1].strip("`"), "budget": cells[2],
            "confirm": cells[3], "ratio": cells[4],
        }
    return table


def deck_title(deck: str) -> tuple[str, float]:
    """The process corner and temperature a committed deck's title names."""
    match = _TITLE_RE.match(deck.split("\n", 1)[0])
    if match is None:
        raise ValueError("deck title is not the committed --corners shape")
    return match.group(1), float(match.group(2))


def deck_circuit_lines(deck: str) -> list[str]:
    """The deck's circuit lines, none of which `klt sim` owns: everything
    after the `.temp` card up to `.control`, blanks dropped -- the five
    sources, the DUT fragment with its own header comments and `.GLOBAL`."""
    lines = deck.split("\n")
    try:
        begin = next(i for i, line in enumerate(lines) if line.startswith(".temp "))
        end = lines.index(".control")
    except (StopIteration, ValueError) as exc:
        raise ValueError("the deck has no .temp card before a .control block") from exc
    return [line for line in lines[begin + 1:end] if line.strip()]


def deck_measure_cards(deck: str) -> tuple[list[str], str]:
    """The deck's `.tran` arguments and its eight `meas tran` commands as
    `.meas` cards, in the committed order."""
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
    names = [card.split()[2] for card in cards]
    if tran_args is None or tuple(names) != CARD_ORDER:
        raise ValueError("committed deck does not carry one tran and the campaign's eight meas cards")
    return cards, tran_args


def supply_literal(deck: str) -> str:
    """The deck's supply as its own cards spell it: the VDD source literal,
    which the SAMPLE pulse's high level must repeat exactly. It must
    round-trip through a float, since `corners.params` carries numbers and
    `klt sim` writes them back in shortest-repr form."""
    vdd: str | None = None
    for line in deck.split("\n"):
        stripped = line.strip()
        if stripped.startswith("Vdd VDD 0 dc "):
            vdd = stripped.rsplit(None, 1)[1]
        elif stripped.startswith("Vsample SAMPLE 0 pwl("):
            levels = [tok for tok in stripped.removeprefix("Vsample SAMPLE 0 pwl(").rstrip(")").split()
                      if not tok.endswith("n")]
            if any(level != "0" for level in levels) and set(levels) - {"0"} != {vdd}:
                raise ValueError(f"{stripped!r}: SAMPLE high level is not the deck's own supply")
    if vdd is None:
        raise ValueError("deck spells no Vdd VDD 0 dc literal")
    if repr(float(vdd)) != vdd:
        raise ValueError(f"literal {vdd!r} does not round-trip through a float")
    return vdd


def parametrized_circuit_lines(lines: list[str], vdd: str) -> list[str]:
    """The circuit lines with the supply-derived literals spelled as the
    parameter: the VDD source and the SAMPLE pulse's high level, each
    rewritten from its own recognized shape, never by a global replace."""
    reference = "{" + SUPPLY_KEY + "}"
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped == f"Vdd VDD 0 dc {vdd}":
            out.append(line.replace(vdd, reference))
        elif stripped.startswith("Vsample SAMPLE 0 pwl("):
            match = re.search(r"pwl\((.*)\)\s*$", stripped)
            tokens = [reference if token == vdd else token for token in match.group(1).split()]
            out.append(line[: line.index("pwl(")] + "pwl(" + " ".join(tokens) + ")")
        else:
            out.append(line)
    return out


def render(lines: list[str], literal: str) -> list[str]:
    """`lines` with the parameter reference replaced by `literal`."""
    return [line.replace("{" + SUPPLY_KEY + "}", literal) for line in lines]


class Predecessor(NamedTuple):
    record_id: str
    text: str
    snapshot: str
    table: dict[str, dict]
    points: list[tuple[str, str, float, float]]
    decks: dict[str, str]
    binding_cid: str
    best_cid: str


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
    for label in ("Claim", "Netlist provenance", "Corner matrix run"):
        if not record_field(text, label):
            raise ValueError(f"the predecessor record has no **{label}** line")
    environment = section(text, "Environment")
    for label in ("PDK", "ngspice", "DUT netlist sha256", "tran step"):
        if not record_field(environment, label):
            raise ValueError(f"missing {label} in the predecessor's Environment block")
    if record_field(environment, "tran step") != f"{ras.TRAN_STEP_NS} ns":
        raise ValueError("the predecessor's tran step differs from this runner's")

    table = parse_predecessor_table(text)
    points = replay_points()
    want = [cid for cid, _p, _t, _v in points]
    if sorted(table) != sorted(want) or len(table) != len(want):
        raise ValueError("the predecessor's per-corner table is not the nine-corner OAT star")
    binding = max(table, key=lambda c: abs(float(table[c]["budget"])))
    best = min(table, key=lambda c: abs(float(table[c]["budget"])))
    match = _BINDING_RE.search(section(text, "Result"))
    if match is None or (match.group(1), match.group(2)) != (binding, best):
        raise ValueError("the predecessor's binding/best corners are not its table's extremes")

    snapshot = (EXPERIMENT_DIR / "netlist-snapshots" / f"{record_id}.spice").read_text()
    if record_field(environment, "DUT netlist sha256") != f"`{evidence.sha256_text(snapshot)}`":
        raise ValueError(f"DUT snapshot {record_id}.spice differs from its recorded SHA-256")
    decks: dict[str, str] = {}
    for cid, process, temp_c, supply_v in points:
        deck = (EXPERIMENT_DIR / "corners" / record_id / f"{cid}.spice").read_text()
        title = deck_title(deck)
        if (title[0], title[1]) != (process, temp_c):
            raise ValueError(f"committed deck {cid}.spice carries a different corner than its name")
        if historical_deck(process, temp_c, supply_v) != deck:
            raise ValueError(f"build_transient() does not reproduce corners/{record_id}/{cid}.spice byte for byte")
        decks[cid] = deck
    if decks[baseline_cid()] != snapshot:
        raise ValueError(f"committed deck {baseline_cid()}.spice is not the record's netlist snapshot")
    return Predecessor(record_id, text, snapshot, table, points, decks, binding, best)


class Replay(NamedTuple):
    """The `klt sim` request inputs: the shared deck body and the request."""
    body: str
    request: dict


def build_replay(old: Predecessor) -> Replay:
    """Build the shared body and request, checking the body's circuit and
    measurement cards against every committed deck."""
    nominal = old.decks[baseline_cid()]
    literal = supply_literal(nominal)
    circuit = parametrized_circuit_lines(deck_circuit_lines(nominal), literal)
    cards, tran_args = deck_measure_cards(nominal)
    for cid, process, temp_c, supply_v in old.points:
        deck = old.decks[cid]
        where = f"{cid}"
        if render(circuit, supply_literal(deck)) != deck_circuit_lines(deck):
            raise ValueError(f"the parametrized body does not reproduce the committed deck ({where})")
        supply_cards, supply_tran = deck_measure_cards(deck)
        if supply_tran != tran_args or supply_cards != cards:
            raise ValueError(f"the measurement cards or tran arguments differ across corners ({where})")
    header = [
        "* sim/sampling-acquisition-settling -- `klt sim` replay deck body (issue #811).",
        "* The circuit below is the predecessor's committed deck body with",
        "* its supply-derived literals (the VDD source and the SAMPLE pulse",
        "* high level) spelled as a parameter; corners.params carries each",
        "* supply's own committed literal, so every card evaluates to the",
        "* number the committed deck held. klt sim supplies the .lib corner",
        "* section, .temp, the .tran analysis and the .meas cards.",
        f".param {SUPPLY_KEY} = {literal}",
    ]
    body = "\n".join(header + circuit) + "\n"
    corners, exclude = klt_sim.oat_corners_from_points(
        [(process, temp_c, supply_v) for _cid, process, temp_c, supply_v in old.points],
        SUPPLY_KEY, axis="params",
    )
    corners["params"] = {SUPPLY_KEY: replay_supplies()}
    measurements = []
    for name, card in zip(CARD_ORDER, cards):
        measurement = {"name": name, "spice": card, "unit": "s" if name in CROSSING_NAMES else "V"}
        if name in CROSSING_NAMES:
            measurement["on_unreached"] = "null"
        measurements.append(measurement)
    request = {
        "netlist": BODY_NAME,
        "engine": "ngspice",
        "models": dict(KLT_MODELS),
        "corners": corners,
        "analysis": {"kind": "tran", "args": tran_args},
        "measurements": measurements,
        "options": {
            "timeout_s": TIMEOUT_S, "keep_artifacts": True,
            "save_vectors": klt_sim.saved_vectors(cards),
            "ngspice_init": harness_init_lines(),
        },
    }
    if exclude:
        request["exclude"] = exclude
    return Replay(body, request)


def target_pdk_line(request: dict) -> str:
    """The PDK line every executing worker must report: the request's PDK at
    the `sim/pdk.json` pin."""
    return f"{request['models']['pdk']} @ {pdk.resolve().open_pdks_commit_expected}"


# ---------------------------------------------------------------------------
# Report reading and gates
# ---------------------------------------------------------------------------


def _unit_measurements(corner: dict, cid: str) -> dict[str, float | None]:
    """Read each requested .meas exactly once, retaining a null crossing."""
    measurements = corner.get("measurements")
    if not isinstance(measurements, list):
        raise ValueError(f"{cid}: missing measurements array")
    values: dict[str, float | None] = {}
    for measurement in measurements:
        if not isinstance(measurement, dict):
            raise ValueError(f"{cid}: invalid measurement {measurement!r}")
        name = measurement.get("name")
        if not isinstance(name, str) or name not in CARD_ORDER:
            raise ValueError(f"{cid}: unrequested measurement {name!r}")
        if name in values:
            raise ValueError(f"{cid}: duplicate measurement {name}")
        if "value" not in measurement:
            raise ValueError(f"{cid}: measurement {name} has no value field")
        value = measurement["value"]
        if value is not None and not klt_sim.finite(value):
            raise ValueError(f"{cid}: invalid value for {name}: {value!r}")
        values[name] = value
    missing = set(CARD_ORDER) - values.keys()
    if missing:
        raise ValueError(f"{cid}: missing measurements: {', '.join(sorted(missing))}")
    return values


def decode_report(report: dict) -> dict[str, dict[str, float | None]]:
    """`{corner_id: readings}` off a replay report, each unit matched to its
    requested coordinates and its parameter row before being indexed."""
    requested = {(process, temp_c, supply_v): cid for cid, process, temp_c, supply_v in replay_points()}
    results: dict[str, dict[str, float | None]] = {}
    for corner in klt_sim.report_corners(report):
        if not isinstance(corner, dict):
            raise ValueError(f"invalid corner unit {corner!r}")
        echoed = corner.get("params")
        if not isinstance(echoed, dict) or SUPPLY_KEY not in echoed:
            raise ValueError(f"corner {corner.get('corner_id')!r} echoes no {SUPPLY_KEY}")
        process, temp, supply = corner.get("process"), corner.get("temperature_c"), echoed[SUPPLY_KEY]
        if not isinstance(process, str) or not klt_sim.finite(temp) or not klt_sim.finite(supply):
            raise ValueError(f"invalid corner coordinates: {(process, temp, supply)!r}")
        cid = requested.get((process, float(temp), float(supply)))
        if cid is None:
            raise ValueError(f"unrequested corner coordinates: {(process, temp, supply)!r}")
        if cid in results:
            raise ValueError(f"duplicate corner {cid}")
        if echoed != {SUPPLY_KEY: float(supply)}:
            raise ValueError(f"corner {cid} ran parameter row {echoed}, not the committed literal")
        if str(corner.get("engine_exit_code")) != "0":
            raise ValueError(f"{cid}: transient engine exit {corner.get('engine_exit_code')!r}")
        results[cid] = _unit_measurements(corner, cid)
    missing = set(requested.values()) - results.keys()
    if missing:
        raise ValueError(f"report corners do not match the request (missing: {sorted(missing)})")
    return results


def decode_points(readings: dict[str, dict[str, float | None]]) -> list[dict]:
    """The `run_corners()` point shape from the report's readings."""
    points = []
    for cid, process, temp_c, supply_v in replay_points():
        crossing_rows, budget_rows = ras.reading_rows(readings[cid])
        points.append(ras.corner_point(process, temp_c, supply_v, cid, crossing_rows, budget_rows))
    return points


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


def worker_init(report: dict) -> dict | None:
    """The `.spiceinit` the worker reports it applied (`source` and `lines`),
    or None when the report carries none."""
    init = (((report.get("environment") or {}).get("remote") or {}).get("worker_environment") or {}).get("ngspice_init")
    if not isinstance(init, dict) or not isinstance(init.get("lines"), list):
        return None
    if not all(isinstance(line, str) for line in init["lines"]):
        return None
    return {"source": init.get("source"), "lines": list(init["lines"])}


def check_worker_init(report: dict, request: dict) -> str | None:
    """None when the worker's `.spiceinit` carries every setting line the
    request declared (the predecessor's `sim/spiceinit`); the runner may add
    its own lines on top, which are reported, not refused."""
    applied = worker_init(report)
    if applied is None:
        return "the worker reported no .spiceinit"
    missing = [line for line in request["options"]["ngspice_init"] if line not in applied["lines"]]
    if missing:
        return "the worker's .spiceinit does not carry the predecessor's setting lines: " + "; ".join(missing)
    return None


def check_input_hash(report: dict, body: str) -> str | None:
    """None when the report's input hash is the submitted body's."""
    submitted = f"sha256:{hashlib.sha256(body.encode('utf-8')).hexdigest()}"
    measured = ((report.get("provenance") or {}).get("input") or {}).get("content_hash")
    return None if measured == submitted else f"the report's input hash ({measured}) is not the submitted body's ({submitted})"


def replay_shortfalls(report: dict, body: str, request: dict, target: str, points: list[dict]) -> list[str]:
    """Why this run may NOT be published as a successor record (issue #811).
    An empty list is a qualifying replay. A crossing that never happens is
    not a shortfall -- it is an incomplete point the record reports, as the
    predecessor's own runner would -- but a unit without its fixed-time reads
    did not finish its transient, which is an infrastructure loss."""
    problems: list[str] = []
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
    if info["resolved_backend"] != "batch":
        problems.append(f"expected the batch backend, got {info['resolved_backend']!r}")
    if info["worker_pdk"] != target:
        problems.append(f"executing-worker PDK is not `{target}` (seen: {info['worker_pdks_seen'] or 'none'})")
    if not info["worker_ngspice"]:
        problems.append(f"no single executing-worker ngspice version (seen: {info['worker_ngspice_seen'] or 'none'})")
    if info["worker_ngspice_binary_sha256"] is None:
        reason = info["worker_ngspice_binary_sha256_reason"]
        problems.append("no executing-worker ngspice binary sha256" + (f" ({reason})" if reason else ""))
    for check in (lambda: check_input_hash(report, body), lambda: check_worker_init(report, request)):
        problem = check()
        if problem:
            problems.append(problem)
    try:
        decode_report(report)
    except ValueError as exc:
        problems.append(str(exc))
    for p in points:
        for row in p["budget_rows"]:
            for key in ("budget_err_mv", "confirm_err_mv"):
                if row[key] is None:
                    problems.append(
                        f"{p['corner_id']} {row['node']} produced no {key.partition('_')[0]} read, "
                        "so its transient did not complete"
                    )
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
    return f"{value:+.{PRINTED_DP}f}"


def _same(new: float, old: str) -> bool:
    """True when `new` prints as the predecessor's printed `old` (its sign
    included, except that a zero is a zero at this resolution)."""
    return float(_mv(new)) == float(old)


def _delta(new: float, old: str) -> float:
    return float(_mv(new)) - float(old)


def _ratio(value: float) -> str:
    return f"{abs(value) / HALF_LSB_MV:.1f}x"


def comparison_lines(old: Predecessor, points: list[dict], record_id: str) -> list[str]:
    """Old vs new per corner at the predecessor's printed resolution."""
    by_cid = {p["corner_id"]: p for p in points}
    cids = [cid for cid, _p, _t, _v in old.points]
    done = [c for c in cids if by_cid[c]["complete"]]
    if not done:
        raise ValueError("no corner point produced all eight readings; nothing to compare")
    new_binding = max(done, key=lambda c: abs(by_cid[c]["worst_budget_err_mv"]))
    new_best = min(done, key=lambda c: abs(by_cid[c]["worst_budget_err_mv"]))
    budget_moved = [c for c in done if not _same(by_cid[c]["worst_budget_err_mv"], old.table[c]["budget"])]
    confirm_moved = [c for c in done if not _same(by_cid[c]["worst_confirm_err_mv"], old.table[c]["confirm"])]
    node_changed = [c for c in done if by_cid[c]["worst_node"] != old.table[c]["worst_node"]]
    old_inside = sum(1 for c in cids if float(old.table[c]["ratio"].rstrip("x")) <= 1.0)
    new_inside = sum(1 for c in done if abs(by_cid[c]["worst_budget_err_mv"]) <= HALF_LSB_MV)
    old_complete = len(old.table)
    new_complete = len(done)
    b_cid = max(done, key=lambda c: abs(_delta(by_cid[c]["worst_budget_err_mv"], old.table[c]["budget"])))
    c_cid = max(done, key=lambda c: abs(_delta(by_cid[c]["worst_confirm_err_mv"], old.table[c]["confirm"])))
    res = f"{PRINTED_RESOLUTION_MV:.4f}"
    tolerance = (f"{res} mV, the predecessor's printed resolution; informational, no ratified "
                 f"tolerance (the sample-rate row is DRAFT; half-LSB reference scale {HALF_LSB_MV:.4f} mV, DR-003 Item 2)")
    lines = [
        f"## Comparison with the superseded record (`{old.record_id}`, issue #811)", "",
        "This campaign has no ratified pass/fail threshold and no graded verdict: its result is "
        "informational, and the half-LSB figure it quotes is the DRAFT DR-003 reference scale, "
        "not a spec line. The old values are the predecessor's own printed per-corner table at "
        f"its {PRINTED_DP} decimal places of mV (it committed decks, not logs, so no finer old "
        "value exists); the new values are this run's `klt sim` report (`corners/" + record_id + "/report.json`), "
        "the worst node's residual as the predecessor's own `reading_rows()` computes it, printed "
        f"the same way. Deltas are new minus old at that resolution. A reading counts as unchanged "
        f"when both print alike at {res} mV; a reading that moved is a resolved difference between "
        "the two records and is listed, never graded.", "",
        "| record IDs | metric | units | old value | new value | delta | campaign tolerance |",
        "|---|---|---|---|---|---|---|",
        f"| `{old.record_id}` -> `{record_id}` | worst-node residual at the budget read, binding corner "
        f"(`{new_binding}`) | mV | {old.table[new_binding]['budget']} | {_mv(by_cid[new_binding]['worst_budget_err_mv'])} | "
        f"{_delta(by_cid[new_binding]['worst_budget_err_mv'], old.table[new_binding]['budget']):+.{PRINTED_DP}f} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | worst-node residual at the budget read, per corner, largest "
        f"|delta| (at `{b_cid}`) | mV | {old.table[b_cid]['budget']} | {_mv(by_cid[b_cid]['worst_budget_err_mv'])} | "
        f"{_delta(by_cid[b_cid]['worst_budget_err_mv'], old.table[b_cid]['budget']):+.{PRINTED_DP}f} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | worst-node residual at the confirm read, per corner, largest "
        f"|delta| (at `{c_cid}`) | mV | {old.table[c_cid]['confirm']} | {_mv(by_cid[c_cid]['worst_confirm_err_mv'])} | "
        f"{_delta(by_cid[c_cid]['worst_confirm_err_mv'], old.table[c_cid]['confirm']):+.{PRINTED_DP}f} | {tolerance} |",
        f"| `{old.record_id}` -> `{record_id}` | corners inside the provisional half-LSB reference scale at the "
        f"budget read | count of {len(cids)} | {old_inside} | {new_inside} | {new_inside - old_inside:+d} | "
        f"{HALF_LSB_MV:.4f} mV (DR-003 Item 2, DRAFT; informational) |",
        f"| `{old.record_id}` -> `{record_id}` | corners with all four crossings and both fixed-time reads "
        f"| count of {len(cids)} | {old_complete} | {new_complete} | {new_complete - old_complete:+d} | "
        "complete measurements at every corner (the predecessor's own completeness rule) |",
        "",
        "| corner-id | old worst node | new worst node | old @ budget (mV) | new @ budget (mV) | delta (mV) | "
        "old @ confirm (mV) | new @ confirm (mV) | delta (mV) | old x half-LSB | new x half-LSB | "
        f"unchanged at {res} mV |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cid in cids:
        o, n = old.table[cid], by_cid[cid]
        if not n["complete"]:
            lines.append(
                f"| `{cid}` | `{o['worst_node']}` | -- | {o['budget']} | INCOMPLETE | -- | {o['confirm']} | "
                "INCOMPLETE | -- | " + o["ratio"] + " | -- | INCOMPLETE |"
            )
            continue
        same = _same(n["worst_budget_err_mv"], o["budget"]) and _same(n["worst_confirm_err_mv"], o["confirm"])
        lines.append(
            f"| `{cid}` | `{o['worst_node']}` | `{n['worst_node']}` | {o['budget']} | "
            f"{_mv(n['worst_budget_err_mv'])} | {_delta(n['worst_budget_err_mv'], o['budget']):+.{PRINTED_DP}f} | "
            f"{o['confirm']} | {_mv(n['worst_confirm_err_mv'])} | "
            f"{_delta(n['worst_confirm_err_mv'], o['confirm']):+.{PRINTED_DP}f} | {o['ratio']} | "
            f"{_ratio(n['worst_budget_err_mv'])} | {'yes' if same else 'MOVED'} |"
        )
    compared = len(done)
    incomplete = [c for c in cids if c not in done]
    lines += [
        "",
        f"- **Measurement completeness**: {new_complete}/{len(cids)} corner points produced all four "
        f"crossings and both fixed-time reads here; {old_complete}/{len(cids)} there."
        + (" The incomplete point is listed in the table, not compared." if incomplete else ""),
        f"- **Binding corner**: `{old.binding_cid}` there, `{new_binding}` here"
        + (" -- the same corner." if new_binding == old.binding_cid else " -- a different corner."),
        f"- **Best corner**: `{old.best_cid}` there, `{new_best}` here"
        + (" -- the same corner." if new_best == old.best_cid else " -- a different corner."),
        f"- **Worst node per corner**: {compared - len(node_changed)}/{compared} compared corners name the same "
        "worst node in both records" + (" (changed at " + ", ".join(f"`{c}`" for c in node_changed) + ")." if node_changed else "."),
        f"- **Worst-node residual at the budget read**: largest |delta| "
        f"{abs(_delta(by_cid[b_cid]['worst_budget_err_mv'], old.table[b_cid]['budget'])):.{PRINTED_DP}f} mV at "
        f"`{b_cid}`; {compared - len(budget_moved)}/{compared} compared corners unchanged at {res} mV"
        + (" (moved at " + ", ".join(f"`{c}`" for c in budget_moved) + ")." if budget_moved else "."),
        f"- **Worst-node residual at the confirm read**: largest |delta| "
        f"{abs(_delta(by_cid[c_cid]['worst_confirm_err_mv'], old.table[c_cid]['confirm'])):.{PRINTED_DP}f} mV at "
        f"`{c_cid}`; {compared - len(confirm_moved)}/{compared} compared corners unchanged at {res} mV"
        + (" (moved at " + ", ".join(f"`{c}`" for c in confirm_moved) + ")." if confirm_moved else "."),
        f"- **Half-LSB reference scale ({HALF_LSB_MV:.4f} mV, DRAFT)**: {old_inside}/{len(cids)} corners "
        f"inside it there, {new_inside}/{compared} compared corners here"
        + (" -- the same side at every compared corner." if old_inside == new_inside else " -- a corner changed sides."),
        "",
        "Fast early settling, this run only (the four TRIG/TARG crossings, ns at 5 decimal places). The "
        "predecessor measured them to grade completeness but printed none, so there is no old value "
        "to compare; they are recorded here, not graded:", "",
        "| corner-id | t_settle_p_50 (ns) | t_settle_p_90 (ns) | t_settle_n_50 (ns) | t_settle_n_90 (ns) |",
        "|---|---|---|---|---|",
    ]
    for cid in cids:
        delays = {r["side"] + str(int(r["fraction"] * 100)): r["delay_ns"] for r in by_cid[cid]["crossing_rows"]}
        cells = [f"{delays[s + f]:.5f}" if delays[s + f] is not None else "no crossing"
                 for s in ("p", "n") for f in ("50", "90")]
        lines.append(f"| `{cid}` | " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def runner_added_init(report: dict, request: dict) -> list[str]:
    """The `.spiceinit` lines the worker applied beyond the request's own."""
    applied = worker_init(report) or {"lines": []}
    return [line for line in applied["lines"] if line not in request["options"]["ngspice_init"]]


def solver_init_sentence(report: dict, request: dict) -> str:
    """What the worker applied as its `.spiceinit`, relative to the request."""
    applied = worker_init(report) or {"source": None, "lines": []}
    added = runner_added_init(report, request)
    text = (f"the worker's report shows its `.spiceinit` (`source: {applied['source']}`) as those "
            f"{len(request['options']['ngspice_init'])} lines")
    if added:
        text += (f" plus the runner's own {', '.join(f'`{line}`' for line in added)} "
                 "(a thread pin the predecessor's run never recorded)")
    return text + "."


def difference_lines(old: Predecessor, info: dict, record_id: str, replay: Replay,
                    report: dict) -> list[str]:
    """The predecessor's environment against this run's, from its record and
    this run's report."""
    old_env = section(old.text, "Environment")
    job = info["jobs"][0]
    return [
        "",
        "### Differences from the superseded record that bear on the comparison", "",
        f"- **PDK**: {record_field(old_env, 'PDK')} there, `{info['worker_pdk']}` here, on the executing worker.",
        f"- **Simulator**: {record_field(old_env, 'ngspice')} there (no binary digest recorded). Here: "
        f"`{info['worker_ngspice']}`, executing ngspice binary sha256 "
        f"`{info['worker_ngspice_binary_sha256']}` (`environment.engine_build.binary_sha256`).",
        "- **Execution**: the predecessor ran the `--corners` mode of "
        "`sim/sampling-acquisition-settling/run_acquisition_settling.py`, a local ngspice loop over nine "
        "per-point decks (one-at-a-time star), one `ngspice -b` each. Here the same nine points are one "
        f"`klt sim` corner request on the batch fleet (job "
        f"`{job['job_id']}`, `{job['instance_type']}`, nine units), client klt `{job['client_klt_version']}` "
        f"(`{job['runner_compatibility']}`), runner klt `{job['runner_klt_version']}`.",
        f"- **DUT**: the predecessor's snapshot `netlist-snapshots/{old.record_id}.spice`, byte-identical "
        f"here as `netlist-snapshots/{record_id}.spice` (sha256 `{evidence.sha256_text(old.snapshot)}`) -- "
        "no re-netlisting. It is the post-issue-#236 `design/sampling_frontend.sch` fragment, unchanged. "
        f"The batch jobs ran `corners/{record_id}/requests/{BODY_NAME}` (sha256 "
        f"`{hashlib.sha256(replay.body.encode('utf-8')).hexdigest()}`), whose circuit is every "
        "one of the nine committed decks' circuit once the request-owned cards are removed.",
        "- **Stimulus and measurement cards**: the predecessor's own. Checked before submission: "
        "`build_transient()` reproduces all nine committed decks under "
        f"`corners/{old.record_id}/` byte for byte at their historical `.lib` path, and the parametrized "
        "body, with a supply's literal substituted, reproduces that supply's committed deck line for line "
        "at all three supplies. The eight `.meas` cards and the `.tran` arguments are transcribed verbatim "
        "into the request. See the deck differences below.",
        "- **Solver settings**: the predecessor's own. Its runner copied `sim/spiceinit` into its scratch "
        "run directory (`set ngbehavior=hsa`, `set skywaterpdk`, `set ng_nomodcheck`, `option noinit`, "
        "`option klu`); the request declares the same five setting lines through `options.ngspice_init`, "
        f"and {solver_init_sentence(report, replay.request)} No setting was dropped, so the #1361 finding "
        "(`set ng_nomodcheck` moves a settled reading at the `ff` corner) does not stand between these "
        "two records.",
        f"- **Per-unit provenance**: the report's `provenance.input.content_hash` is the SHA-256 of the "
        "submitted body, and each corner row carries the supply parameter it was asked to run (both "
        "checked before grading).",
        "",
    ]


def deck_difference_lines(report: dict, replay: Replay) -> list[str]:
    """What differs between a predecessor deck and the deck a unit ran, each
    a consequence of one shared body with the corner applied as an axis."""
    return [
        "## Deck differences from the predecessor's committed decks", "",
        "Each is a consequence of one shared deck body with the corner applied as an axis, not a change "
        "of circuit, stimulus or measurement:", "",
        f"- **Model library card.** each committed deck named the model library by an absolute path into "
        f"the harness's install on the host that minted it (`{HISTORICAL_LIB}`). A fleet run cannot "
        "carry that path: the request names the same library file and section through `models`, and "
        "`klt sim` emits the `.lib` card per corner, expanded by the executing worker against its own "
        "PDK_ROOT.",
        "- **Supply-derived literals as a parameter.** each committed deck baked its supply into two "
        "literals -- `Vdd VDD 0 dc` and the SAMPLE pulse's high level. The shared body spells each as "
        "`{vdd_val}`, and `corners.params` carries every supply's own committed literal, so each card "
        "evaluates to the committed number (checked at every supply before submission). `Vvcm VCM 0 dc 0.9` "
        "and the input PWL levels are not supply-derived and are unchanged.",
        "- **Deck mechanics owned by the request.** the `.temp` card and the `.param vdd_val` card moved "
        "into the request's `corners` axes, the `tran` arguments into `analysis`, and the `.control` "
        "block's eight `meas tran` commands into `measurements[].spice` as the same `.meas` cards in the "
        "same order -- the four TRIG/TARG crossings with their `TD=` qualifiers, then the fixed-time "
        "`find` reads. `klt sim` owns the `.control` wrapper, its `reset` and the `save` set, which is "
        "exactly the two vectors the cards read (`v(TOP_P)`, `v(TOP_N)`).",
        "- **An unreached crossing is graded as data.** each crossing card carries `on_unreached: \"null\"` "
        "in the request, so a crossing the completed transient never reaches is a missing reading -- an "
        "incomplete point the record reports, as the predecessor's own runner would -- rather than a "
        "solver failure that fails the job. The fixed-time reads carry no such flag: a unit without them "
        "did not finish its transient. The `.meas` text and the value ngspice computes are unchanged.",
        "- **Solver and init.** the predecessor's `sim/spiceinit` is carried verbatim through "
        "`options.ngspice_init`, so the KLU solver and the model-check setting are the predecessor's; "
        f"{solver_init_sentence(report, replay.request)} The predecessor ran its decks one at a time and "
        "recorded no thread setting; here the nine units share one worker.",
        "- **Title.** the predecessor's per-deck title comment named its corner; the generated deck "
        "carries `klt sim`'s own header and the corner in its `corner_id`.",
        "",
    ]


def record_lines(old: Predecessor, points: list[dict], report: dict, replay: Replay,
                 prov: evidence.ProvenanceInfo, log_names: list[str], deck_names: list[str]) -> list[str]:
    """The superseding record, from the replayed batch report."""
    record_id = prov.record_id
    info = replay_info(report)
    job = info["jobs"][0]
    cids = [cid for cid, _p, _t, _v in old.points]
    by_cid = {p["corner_id"]: p for p in points}
    complete = [p for p in points if p["complete"]]
    if not complete:
        raise ValueError("no corner point produced all eight readings; nothing to record")
    binding = max(complete, key=lambda p: abs(p["worst_budget_err_mv"]))
    best = min(complete, key=lambda p: abs(p["worst_budget_err_mv"]))
    all_under = all(abs(p["worst_budget_err_mv"]) <= HALF_LSB_MV for p in complete)
    lines: list[str] = []
    a = lines.append
    a("# Sampling front end acquisition-window settling budget -- replay on the batch fleet -- " + record_id)
    a("")
    a(f"- **Record ID**: {record_id}")
    a(
        f"- **Claim**: the same claim as [`records/{old.record_id}.md`]({old.record_id}.md) -- "
        "re-measures, at the FULL ratified PVT corner set (spec/target-spec.md's \"Numeric rows -- "
        "RATIFIED 2026-08-19\" section: -40/27/125C, +-10% supply, sky130 process corners -- the same OAT "
        "grid sim/comparator-decision/'s own regen-corners campaign sweeps), how far "
        "`design/sampling_frontend.sch`'s own bootstrapped sampling switch is from a NEW, worst-case "
        "(rail-to-rail differential) input value at the end of the DR-006 worst-case (12 MHz) phase "
        "budget. Stimulus and measurement methodology are the predecessor's own, replayed unchanged. No "
        "claim here is graded against a ratified spec row: `spec/target-spec.md`'s sample-rate row is "
        "entirely DRAFT (#1/#27), and the DR-006 phase-period figures quoted below are themselves "
        "downstream of that DRAFT row."
    )
    a(
        "- **Supersession**: issue #811's requalification under the current `open_pdks` pin: this record "
        f"supersedes [`records/{old.record_id}.md`]({old.record_id}.md) for the same claim. It replays that "
        "record's own nine committed decks -- their circuit, stimulus and `.meas` cards, with each "
        "supply-derived literal carried as a per-corner parameter so every card evaluates to the "
        "committed number -- submitted as one `klt sim` corner request on the batch fleet, nine units, "
        "and the section \"Comparison with the superseded record\" below states what the two runs share "
        "and what differs between them."
    )
    a(
        f"- **Netlist provenance**: archived DUT `netlist-snapshots/{old.record_id}.spice` (the "
        f"predecessor's own snapshot of its tt/27C/1.8V deck, byte-identical here as "
        f"`netlist-snapshots/{record_id}.spice`) -- no re-netlisting. The deck body and request every "
        f"unit ran are committed under `corners/{record_id}/requests/`; the predecessor's committed "
        "evidence is its nine decks and its printed table."
    )
    a(f"- **Corner matrix run**: {record_field(old.text, 'Corner matrix run')}")
    a(
        f"- **Note**: the DUT is the post-issue-#236 `design/sampling_frontend.sch` fragment the "
        "predecessor measured, unchanged; its record's account of what that fix changed is history, not "
        "a difference between the two records compared here."
    )
    a(
        f"- **Binding corner (largest residual)**: `{binding['corner_id']}`, `{binding['worst_node']}` "
        f"{abs(binding['worst_budget_err_mv']):.4f} mV from its ideal target value at the budget read "
        "-- recorded regardless of outcome, per sim/README.md's per-row binding-corner convention."
    )
    a(
        f"- **Overall**: {'PASS' if len(complete) == len(points) else 'FAIL'} ({len(complete)}/{len(points)} "
        "corner points produced all four crossings and both fixed-time reads). Informational: no ratified "
        "spec row is graded."
    )
    a("")
    a("## `klt sim` runs")
    a("")
    a("| job | state | exit | instance | elapsed (s) | runner klt | client klt | compatibility | "
      "executing PDK | executing simulator |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    a(
        f"| `{job['job_id']}` | `{job['state']}` | `{job['exit_code']}` | `{job['instance_type']}` | "
        f"{job['elapsed_seconds']} | `{job['runner_klt_version']}` | `{job['client_klt_version']}` | "
        f"`{job['runner_compatibility']}` | `{info['worker_pdk']}` | `{info['worker_ngspice']}` |"
    )
    a("")
    a(f"- report status: `{report.get('status')}`; backend `{info['resolved_backend']}`; "
      f"{len(klt_sim.report_corners(report))} units")
    a(f"- request and deck body: `corners/{record_id}/requests/{REQUEST_NAME}` and `{BODY_NAME}`; raw "
      f"report: `corners/{record_id}/report.json`")
    a(f"- executing ngspice binary sha256 (worker): `{info['worker_ngspice_binary_sha256']}`, sourced "
      "from the report's `environment.engine_build.binary_sha256` and equal to the worker capture's")
    a("")
    lines += deck_difference_lines(report, replay)
    a("## Worst-node residual at the DR-006 worst-case phase budget, per corner")
    a("")
    a(
        f"Same fixed-time read as the predecessor, taken {ras.T_PHASE_WORST_NS:.3f} ns (worst case, "
        "f_clk=12 MHz) after SAMPLE pulse #2's own trigger point, at every corner. \"Worst node\" is "
        "whichever of `TOP_P`/`TOP_N` has the larger-magnitude residual at that corner."
    )
    a("")
    a("| Corner | Worst node | Residual @ budget (mV) | Residual @ confirm (mV) | x half-LSB |")
    a("|---|---|---|---|---|")
    for cid in cids:
        p = by_cid[cid]
        if not p["complete"]:
            a(f"| `{cid}` | -- | INCOMPLETE | INCOMPLETE | -- |")
            continue
        a(
            f"| `{cid}` | `{p['worst_node']}` | {_mv(p['worst_budget_err_mv'])} | "
            f"{_mv(p['worst_confirm_err_mv'])} | {_ratio(p['worst_budget_err_mv'])} |"
        )
    a("")
    a("## Result")
    a("")
    if len(complete) < len(points):
        bad = ", ".join(f"`{p['corner_id']}`" for p in points if not p["complete"])
        a(
            f"- **{len(points) - len(complete)}/{len(points)} corner points produced incomplete "
            f"measurements ({bad})** -- partial evidence at those points, not a passing or a failing "
            "result, until re-run clean."
        )
    a(
        f"- **Binding corner (largest residual): `{binding['corner_id']}`**, `{binding['worst_node']}` still "
        f"{abs(binding['worst_budget_err_mv']):.3f} mV from its ideal target value "
        f"{ras.T_PHASE_WORST_NS:.3f} ns after the acquiring edge -- ~{_ratio(binding['worst_budget_err_mv'])} "
        "the provisional differential LSB's half-step. "
        f"Best corner: `{best['corner_id']}`, {abs(best['worst_budget_err_mv']):.3f} mV "
        f"(~{_ratio(best['worst_budget_err_mv'])})."
    )
    if all_under and len(complete) == len(points):
        a(
            f"- **All {len(complete)}/{len(points)} ratified corner points land INSIDE the provisional "
            "differential LSB's half-step at the DR-006 worst-case phase budget** -- the mechanism this "
            "experiment isolates clears that reference scale everywhere on the ratified PVT grid. This is "
            "still NOT a pass against a ratified spec row -- `spec/target-spec.md`'s sample-rate row is "
            "entirely DRAFT (#1/#27) and the half-LSB figure is DR-003 Item 2's provisional value quoted "
            "as a reference scale."
        )
    else:
        a(
            "- **Not every corner point lands inside the provisional differential LSB's half-step at the "
            "DR-006 worst-case phase budget** -- the mechanism's severity varies across the PVT grid, or "
            "a point is incomplete; see the per-corner table above. Still not a verdict against a "
            "ratified spec row: the sample-rate row is DRAFT and the half-LSB figure is a reference scale."
        )
    a(
        "- This campaign measures the SAME single mechanism (the sampling front end's own acquisition of "
        "a new worst-case input value once SAMPLE re-asserts) across the full ratified PVT grid. It does "
        "not re-measure the CDAC bit-trial settling, the comparator decision delay or the sequencer logic "
        "delay, and states nothing about an end-to-end sample-rate figure."
    )
    a("")
    lines += comparison_lines(old, points, record_id)
    lines += difference_lines(old, info, record_id, replay, report)
    a("## Raw evidence archived from the batch run")
    a("")
    a(f"- ngspice log, one file per unit ({len(log_names)}): "
      + ", ".join(f"`corners/{record_id}/logs/{n}`" for n in log_names))
    a(f"- the deck each unit ran (`corner.cir`, {len(deck_names)}): "
      + ", ".join(f"`corners/{record_id}/decks/{n}`" for n in deck_names))
    a("")
    env = klt_sim.executing_environment(prov, [info])
    a("**Uncontrolled difference.** " + env["note"])
    a("")
    lines += evidence.environment_block(
        env["pdk"], env["ngspice"], prov.netlist_sha,
        {"tran step": f"{ras.TRAN_STEP_NS} ns",
         "klt (client)": job["client_klt_version"], "klt (fleet runner)": job["runner_klt_version"],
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
    with tempfile.TemporaryDirectory(prefix=".acquisition-replay-", dir=EXPERIMENT_DIR) as staging:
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
    latest = evidence.write_latest_pointer(staging, prov.record_id)
    with publication_lock(), contextlib.ExitStack() as rollback:
        require_chain_head(supersedes)
        (EXPERIMENT_DIR / snapshot.parent).mkdir(exist_ok=True)
        for relative in (snapshot, record):
            destination = EXPERIMENT_DIR / relative
            os.link(staging / relative, destination)
            rollback.callback(destination.unlink)
        rollback.pop_all()
        latest.replace(EXPERIMENT_DIR / "records" / "LATEST")
    path = EXPERIMENT_DIR / record
    print(f"\nRecord written: {os.path.relpath(path, evidence.REPO_ROOT)}")
    return path


def write_request_inputs(corners_dir: Path, replay: Replay) -> None:
    """Commit the deck body and request under `corners/<id>/requests/`."""
    requests_dir = corners_dir / "requests"
    requests_dir.mkdir()
    (requests_dir / BODY_NAME).write_text(replay.body)
    (requests_dir / REQUEST_NAME).write_text(json.dumps(replay.request, indent=2) + "\n")


def _unit_name(corner: dict) -> str | None:
    """Name each unit by its corner id when the report supplies coordinates."""
    try:
        supply = corner["params"][SUPPLY_KEY]
        return corners_mod.corner_id(corner["process"], float(corner["temperature_c"]), float(supply))
    except (KeyError, TypeError, ValueError):
        return None


def run_replay(
    supersedes: str, *, backend: str | None = None, quiet: bool = False,
    capacity_wait_s: float = klt_sim.DEFAULT_CAPACITY_WAIT_S,
    dry_run: bool = False, workdir: Path | None = None,
) -> int:
    """Replay a `--corners` record's nine decks as one `klt sim` request on
    the batch fleet and mint its superseding record (issue #811).

    The predecessor and the generator's faithfulness to it are validated
    before anything is allocated or submitted; the record is published only
    when the report's input hash is the submitted body's, the corners are
    exactly the nine-point star running the committed literals, every unit
    completed its transient, and the worker reported the target PDK pin, one
    ngspice version and one binary digest. `capacity_wait_s` may lengthen the
    harness's `--wait-for-capacity` but never shorten or drop it: a
    superseding grid requires the batch backend. `dry_run` stages the request
    under `workdir` and stops."""
    floor = klt_sim.DEFAULT_CAPACITY_WAIT_S
    if capacity_wait_s is None or not math.isfinite(capacity_wait_s) or capacity_wait_s < floor:
        print(
            f"Refusing capacity wait {capacity_wait_s!r}: it must be a finite number of seconds, "
            f"at least {floor:g}.", file=sys.stderr,
        )
        return 1
    if backend not in (None, "batch"):
        print("A superseding grid requires the batch backend.", file=sys.stderr)
        return 1
    gate = toolchain.preflight()
    if gate is not None:
        return gate
    try:
        old = load_predecessor(supersedes)
        if not dry_run:
            require_chain_head(old.record_id)
        replay = build_replay(old)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot replay predecessor {supersedes!r}: {exc}", file=sys.stderr)
        return 1
    bound = replay_job_bound_s(len(old.points))
    if bound > FLEET_MAX_JOB_S:
        print(
            f"Refusing to submit: the serial job bound {bound:g} s exceeds the fleet ceiling "
            f"{FLEET_MAX_JOB_S:g} s.", file=sys.stderr,
        )
        return 1
    if dry_run:
        stage = workdir or Path(tempfile.mkdtemp(prefix="acquisition-replay-"))
        stage.mkdir(parents=True, exist_ok=True)
        (stage / BODY_NAME).write_text(replay.body)
        (stage / REQUEST_NAME).write_text(json.dumps(replay.request, indent=2) + "\n")
        print(f"wrote the deck body and request under {stage}")
        print(f"serial job bound {bound:g} s against the fleet ceiling {FLEET_MAX_JOB_S:g} s")
        return 0

    try:
        with new_record(old.snapshot) as (prov, corners_dir):
            return _run_job(old, replay, prov, corners_dir, capacity_wait_s, quiet)
    except (OSError, ValueError, klt_sim.SubmitError) as exc:
        print(f"Cannot publish a successor to {old.record_id}: {exc}", file=sys.stderr)
        return 1


def _run_job(old: Predecessor, replay: Replay, prov: evidence.ProvenanceInfo,
             corners_dir: Path, capacity_wait_s: float, quiet: bool) -> int:
    record_id = prov.record_id
    write_request_inputs(corners_dir, replay)
    with tempfile.TemporaryDirectory(prefix="acquisition-replay-") as scratch:
        stage = Path(scratch)
        (stage / BODY_NAME).write_text(replay.body)
        (stage / REQUEST_NAME).write_text(json.dumps(replay.request, indent=2) + "\n")
        report = klt_sim.submit(
            stage / REQUEST_NAME, stage / "out", backend="batch",
            capacity_wait_s=capacity_wait_s, label="acquisition settling replay",
            report_path=corners_dir / "report.json",
        )
        archived = klt_sim.copy_corner_artifacts(
            report, {"log": corners_dir / "logs", "deck": corners_dir / "decks"}, unit_name=_unit_name,
        )

    points = decode_points(decode_report(report))
    shortfalls = replay_shortfalls(report, replay.body, replay.request, target_pdk_line(replay.request), points)
    if shortfalls:
        raise ValueError("; ".join(shortfalls))

    if not quiet:
        for p in points:
            if not p["complete"]:
                print(f"  {p['corner_id']}: INCOMPLETE (a crossing or a fixed-time read is missing)")
                continue
            print(
                f"  {p['corner_id']}: worst node {p['worst_node']} residual@budget="
                f"{p['worst_budget_err_mv']:+.4f} mV residual@confirm={p['worst_confirm_err_mv']:+.4f} mV"
            )
    lines = record_lines(old, points, report, replay, prov, archived["log"], archived["deck"])
    publish_record(prov, lines, old.record_id)
    complete = [p for p in points if p["complete"]]
    print(
        f"\nOVERALL: {'PASS' if len(complete) == len(points) else 'FAIL'} "
        f"({len(complete)}/{len(points)} corner points produced all four crossings and both fixed-time reads)"
    )
    return 0 if len(complete) == len(points) else 1


if __name__ == "__main__":
    raise SystemExit(run_replay(sys.argv[1] if len(sys.argv) > 1 else ""))
