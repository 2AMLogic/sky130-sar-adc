"""Evidence-record helpers shared by the PVT corner runner and the Monte
Carlo runner -- see sim/README.md for the append-only convention this
implements: every record pins PDK version, ngspice version, the DUT
netlist's SHA-256, the repo commit + dirty flag, and (for MC records) the
seed + sample count. A re-run never edits a prior record; it mints a new
<record-id> and, if it corrects or replaces a prior one, names it via
"Supersedes".
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import pdk, toolchain

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


@contextmanager
def directory_lock(path: Path):
    """Serialize writers on an existing directory without creating a lock file."""
    import fcntl

    fd = os.open(path, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextmanager
def publication_lock(records_dir: Path):
    """Create the records directory if needed and lock it for publication."""
    records_dir.mkdir(exist_ok=True)
    with directory_lock(records_dir):
        yield


@dataclass
class GitInfo:
    commit: str
    branch: str
    dirty: bool


def git_info() -> GitInfo:
    def _run(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    commit = _run("rev-parse", "HEAD")
    branch = _run("rev-parse", "--abbrev-ref", "HEAD")
    dirty = _run("status", "--porcelain") != ""
    return GitInfo(commit=commit, branch=branch, dirty=dirty)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    """SHA-256 of the file decoded as text and re-encoded as UTF-8 (netlists).
    Not binary-safe -- use sha256_bytes_file for GDS/DEF/SPEF/SDF inputs."""
    return sha256_text(path.read_text())


def sha256_bytes_file(path: Path | str) -> str:
    """Binary-safe SHA-256 of the file's raw bytes, streamed in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def new_record_id() -> str:
    """<YYYYMMDD>-<HHMMSS>-<short-git-sha> -- gf180-sar-adc's sim/README.md
    <record-id> scheme, unchanged (see sim/README.md "Provenance")."""
    ts = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    try:
        sha = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        sha = "nogit"
    return f"{ts}-{sha}"


def environment_block(
    pdk_line: str,
    ngspice_line: str,
    netlist_sha256: str,
    extra: dict[str, str] | None = None,
) -> list[str]:
    git = git_info()
    lines = [
        "## Environment",
        "",
        f"- PDK: {pdk_line}",
        f"- ngspice: {ngspice_line}",
        f"- Harness: sim/harness {_harness_version()}",
        f"- git: `{git.commit}` on `{git.branch}`" + (" (dirty)" if git.dirty else " (clean)"),
        f"- DUT netlist sha256: `{netlist_sha256}`",
    ]
    if extra:
        for k, v in extra.items():
            lines.append(f"- {k}: {v}")
    return lines


def _harness_version() -> str:
    from . import __version__

    return __version__


#: The grammar of a record ID as new_record_id() mints it:
#: `<YYYYMMDD>-<HHMMSS>-<short-git-sha>`. Shared by every #811 replay runner
#: that resolves a `--supersedes` predecessor (issue #1370).
RECORD_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,}")


def parse_record_id(supersedes: str) -> str:
    """The record ID out of `--supersedes`: a bare ID, a `records/<id>.md`
    path, or the Markdown link a record's own text carries."""
    reference = supersedes.partition(" -- ")[0].strip()
    link = re.fullmatch(r"\[`?records/([^/]+)\.md`?\]\((?:records/)?\1\.md\)", reference)
    value = link.group(1) if link else reference.strip("`")
    record_id = value.removeprefix("records/").removesuffix(".md")
    if not RECORD_ID_RE.fullmatch(record_id) or value not in (record_id, f"records/{record_id}.md"):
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


def table_rows(text: str, header_contains: str) -> list[list[str]]:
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


def write_netlist_snapshot_text(experiment_dir: Path, record_id: str, netlist_text: str) -> Path:
    """Text-accepting sibling of write_netlist_snapshot(), for netlists that
    are generated text (e.g. a derived reduced sub-model deck) rather than a
    static on-disk fragment. Snapshot the netlist under
    <experiment_dir>/netlist-snapshots/ and set up <experiment_dir>/records/,
    returning the path the caller's evidence record should be written to."""
    snapshots_dir = experiment_dir / "netlist-snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    (snapshots_dir / f"{record_id}.spice").write_text(netlist_text)

    records_dir = experiment_dir / "records"
    records_dir.mkdir(parents=True, exist_ok=True)
    return records_dir / f"{record_id}.md"


def write_netlist_snapshot(experiment_dir: Path, record_id: str, netlist_fragment: Path) -> Path:
    """Snapshot the DUT netlist under <experiment_dir>/netlist-snapshots/ and
    set up <experiment_dir>/records/, returning the path the caller's
    evidence record should be written to. Shared by both write_evidence()
    implementations (PVT corner runner and Monte Carlo runner) -- see
    module docstring."""
    return write_netlist_snapshot_text(experiment_dir, record_id, netlist_fragment.read_text())


@dataclass
class ProvenanceInfo:
    record_id: str
    record_path: Path
    netlist_sha: str
    pdk_line: str
    ng_version: str


def resolve_provenance(
    experiment_dir: Path, netlist_text: str, *, record_id: str | None = None
) -> ProvenanceInfo:
    """Mint a record-id, snapshot `netlist_text` under `experiment_dir`, and
    resolve the PDK/ngspice provenance line -- the ~6-line preamble every
    per-block `sim/*/run_*.py` write_record() repeated identically before
    rendering its own Markdown body (issue #235; sibling extraction to #20's
    write_evidence() boilerplate dedup and #217's ratified_oat_grid()).
    Callers snapshotting a netlist fragment already on disk should pass
    `fragment.read_text()` -- byte-identical to the older
    write_netlist_snapshot() + sha256_file() pairing this replaces.
    A writer that already reserved an ID can stage its snapshot under that ID."""
    if record_id is None:
        record_id = new_record_id()
    record_path = write_netlist_snapshot_text(experiment_dir, record_id, netlist_text)
    netlist_sha = sha256_text(netlist_text)
    info = pdk.resolve()
    pdk_line = f"{info.variant} @ {pdk.resolved_commit(info)}"
    ng_version = toolchain._ngspice_version() or "unknown"
    return ProvenanceInfo(
        record_id=record_id,
        record_path=record_path,
        netlist_sha=netlist_sha,
        pdk_line=pdk_line,
        ng_version=ng_version,
    )


def open_record(
    experiment_dir: Path,
    netlist_text: str,
    subdir: str,
    raw_logs: dict[str, str],
) -> tuple[ProvenanceInfo, list[str]]:
    """resolve_provenance() plus the raw-log-dump + Markdown-header preamble
    every `sim/full-conversion-transient/run_conversion.py` writer repeated
    identically before rendering its own body (issue #314): mint `prov`,
    create `<experiment_dir>/<subdir>/<record_id>/`, write each
    `raw_logs` entry there keyed by filename, and start the `lines` list
    with the `# Record <record_id>` / `- **Record ID**: <record_id>` header.
    Callers with more than one raw-log subdirectory to populate for the same
    record (`write_record()`'s corners+diagnostics dual dump) call this once
    for the primary one and write the rest inline as an explicit extra step."""
    prov = resolve_provenance(experiment_dir, netlist_text)
    log_dir = experiment_dir / subdir / prov.record_id
    log_dir.mkdir(parents=True, exist_ok=True)
    for filename, log_text in raw_logs.items():
        (log_dir / filename).write_text(log_text)

    lines: list[str] = []
    lines.append(f"# Record {prov.record_id}")
    lines.append("")
    lines.append(f"- **Record ID**: {prov.record_id}")
    return prov, lines


def close_record(prov: ProvenanceInfo, lines: list[str], label: str) -> Path:
    """Write `lines` to `prov.record_path` and print the `"<label> written:
    ..."` confirmation every `sim/full-conversion-transient/run_conversion.py`
    writer emits (`label` is the full prefix, e.g. `"Record"` or
    `"Node-trace record"`), returning the path (issue #314's close half of
    open_record())."""
    prov.record_path.write_text("\n".join(lines) + "\n")
    print(f"\n{label} written: {os.path.relpath(prov.record_path, REPO_ROOT)}")
    return prov.record_path


def write_latest_pointer(experiment_dir: Path, record_id: str) -> Path:
    """Point `<experiment_dir>/records/LATEST` at `<record_id>.md` and return
    that pointer's path (issue #482). Records are append-only; this pointer is
    not -- it names whichever record is current, so a later run overwrites it.

    This is the two-line idiom every `sim/*/run_*.py` record writer repeated
    verbatim after writing its record, and is the last piece of per-record
    bookkeeping to move into this module (cf. resolve_provenance(), issue #235;
    open_record()/close_record(), issue #314). Deliberately does NOT create a
    missing `records/`: every caller writes its record there first, so an
    absent directory means a mis-wired caller, not a directory to mint. Writers
    that deliberately do not move the pointer -- the supplementary sweeps in
    sim/supply-impedance-sensitivity/run_supply_impedance.py -- simply do not
    call this, exactly as before."""
    latest_path = experiment_dir / "records" / "LATEST"
    latest_path.write_text(f"{record_id}.md\n")
    return latest_path


@dataclass
class CornersProvenanceInfo(ProvenanceInfo):
    """ProvenanceInfo plus the per-campaign values every `--corners` record
    writer derives alongside it -- see resolve_corners_provenance()."""

    corners_dir: Path
    process_corners_run: list[str]
    temps_run: list[float]
    supplies_run: list[float]
    incomplete: list[dict]
    complete_points: list[dict]


def resolve_corners_provenance(
    experiment_dir: Path, points: list[dict], nominal_supply_v: float
) -> CornersProvenanceInfo:
    """resolve_provenance() for a full `--corners` campaign: pick the
    ratified tt/27C/nominal baseline point (falling back to the first point),
    snapshot ITS netlist as the record's single-point snapshot, bootstrap
    `<experiment_dir>/corners/<record-id>/` with every point's own deck, and
    derive the run-summary axis sets plus the complete/incomplete split.

    The ~23-line block this replaces was byte-identical in the
    write_corners_record() of sim/sampling-acquisition-settling/,
    sim/sequencer-logic-delay/, and sim/cdac-bit-trial-settling/ (issue #283)
    -- the corners-shaped layer above the write_record() preamble
    resolve_provenance() already deduped for #235, and the same copy-paste
    drift #211/#214/#217 closed for corners.ratified_oat_grid(). Each
    `points` entry is a per-point dict keyed "corner"/"temp_c"/"supply_v"/
    "corner_id"/"netlist"/"complete"; the two `--corners` writers that do not
    share that exact shape (sim/vcm-drive-budget/, which snapshots its DUT
    fragment directly, and sim/cdac-array-transfer/, whose point dicts are
    keyed "process_corner") keep their own inline versions."""
    baseline = next(
        (
            p
            for p in points
            if p["corner"] == "tt" and p["temp_c"] == 27.0 and p["supply_v"] == nominal_supply_v
        ),
        points[0],
    )
    prov = resolve_provenance(experiment_dir, baseline["netlist"])

    corners_dir = experiment_dir / "corners" / prov.record_id
    corners_dir.mkdir(parents=True, exist_ok=True)
    for p in points:
        (corners_dir / f"{p['corner_id']}.spice").write_text(p["netlist"])

    return CornersProvenanceInfo(
        record_id=prov.record_id,
        record_path=prov.record_path,
        netlist_sha=prov.netlist_sha,
        pdk_line=prov.pdk_line,
        ng_version=prov.ng_version,
        corners_dir=corners_dir,
        process_corners_run=sorted({p["corner"] for p in points}),
        temps_run=sorted({p["temp_c"] for p in points}),
        supplies_run=sorted({p["supply_v"] for p in points}),
        incomplete=[p for p in points if not p["complete"]],
        complete_points=[p for p in points if p["complete"]],
    )


YIELD_REQUIREMENTS = REPO_ROOT / "sim" / "yield-requirements.txt"


def _yield_pin(requirements: Path = YIELD_REQUIREMENTS) -> str | None:
    """The `klayout-tools[yield]==X` line from the requirements file, or None
    if it is unreadable or absent (so the hint cannot drift from the pin)."""
    try:
        for line in requirements.read_text().splitlines():
            line = line.strip()
            if line.startswith("klayout-tools[yield]=="):
                return line
    except OSError:
        pass
    return None


def yield_pin_hint(requirements: Path = YIELD_REQUIREMENTS) -> str:
    pin = _yield_pin(requirements)
    what = f"expected pin is {pin} per" if pin else "expected pin is in"
    return (
        f"{what} sim/yield-requirements.txt "
        "(native yield extension required; no verdict recorded)"
    )


#: What environment is expected to mint `klt yield` envelopes (checked
#: statement, issue #625); the pin lives in sim/yield-requirements.txt.
YIELD_PIN_HINT = yield_pin_hint()


def run_klt_yield(measurements: list[dict], out_json_path: Path) -> dict | None:
    """Invoke `klt yield` against an already-built `measurements` list (each
    caller constructs its own `"name"`/`"unit"`/`"samples"`/`"limits"`
    entries -- see sim/cdac-array-transfer/run_mc.py and
    sim/enob-estimate/run_enob.py for the two current callers), persisting the
    samples document as `<out_json_path stem>.samples.json` beside the
    report (cited repo-relative by the report) and the parsed report to
    `out_json_path`. Returns the parsed JSON report, or None if `klt` / its
    native yield extension is unavailable, its output isn't valid JSON, or
    the report itself carries an `"error"` key (recorded as an honest gap
    in the calling record rather than silently skipped).

    Extracted (issue #131) from the two byte-identical `_run_klt_yield`
    private helpers PR #130 introduced independently in both callers -- only
    this tempfile/subprocess/parse/cleanup plumbing was shared; each
    caller's own `measurements`-list construction stays at its call site."""
    doc = {"measurements": measurements}
    # Persist the samples document beside the report (issue #563) so the
    # report's `"samples"` field cites a committed, hashable file instead of a
    # deleted /tmp path. Repo-relative when under REPO_ROOT.
    sample_path = out_json_path.with_name(out_json_path.stem + ".samples.json")
    try:
        cite = str(sample_path.resolve().relative_to(REPO_ROOT))
        cwd = REPO_ROOT
    except ValueError:
        cite = str(sample_path.resolve())
        cwd = None
    sample_path.parent.mkdir(parents=True, exist_ok=True)
    sample_path.write_text(json.dumps(doc, indent=2))
    try:
        proc = subprocess.run(
            ["klt", "yield", cite, "--format", "json"],
            capture_output=True, text=True, timeout=60, cwd=cwd,
        )
        try:
            report = json.loads(proc.stdout)
        except json.JSONDecodeError:
            sample_path.unlink(missing_ok=True)
            print(f"warning: klt yield produced no JSON; {YIELD_PIN_HINT}",
                  file=sys.stderr)
            return None
        out_json_path.write_text(json.dumps(report, indent=2))
        if "error" in report:
            print(f"warning: klt yield error: {report['error']}; {YIELD_PIN_HINT}",
                  file=sys.stderr)
            return None
        return report
    except (FileNotFoundError, subprocess.TimeoutExpired):
        sample_path.unlink(missing_ok=True)
        print(f"warning: klt yield unavailable or timed out; {YIELD_PIN_HINT}",
              file=sys.stderr)
        return None


#: The explicit, greppable way a record-writing path says "this record
#: replaces nothing, by construction" -- a diagnostic/investigation record
#: that extends prior evidence without invalidating it (see the three
#: `diagnostics/` writers in sim/full-conversion-transient/run_conversion.py,
#: whose own comments explain why naming a record here would make
#: sim/report/generate.py's find_superseding_sibling() misread them).
#:
#: Its value is the same empty string footer_lines() renders as `(none)`, so
#: using it changes no record's bytes. What it changes is auditability: a bare
#: `""` at a call site is indistinguishable from a runner that FORGOT to
#: thread its --supersedes flag (issue #498's bug shape, issue #502's gap), so
#: sim/check_supersedes_capability.py rejects the bare literal and accepts this
#: name. Every opt-out is therefore a deliberate, reviewable statement.
NEVER_SUPERSEDES = ""

SUPERSEDES_ARG_HELP = (
    "record-id (or `records/<id>.md` link text) of the prior record of THIS "
    "experiment that the new record replaces for the same claim. Written "
    "verbatim into the record's machine-readable **Supersedes** footer field "
    "-- the field sim/report/generate.py --check and "
    "docs/chipalooza/check_proposal_citations.py read to detect a citation of "
    "a record a later one has displaced. Omit it for a record that replaces "
    "nothing (the footer then reads `(none)`, exactly as before this flag "
    "existed)."
)


def add_supersedes_argument(
    parser: argparse.ArgumentParser, *, extra_help: str = ""
) -> None:
    """Declare the standard `--supersedes` flag on `parser`.

    One declaration shared by every record-writing runner that does not need
    campaign-specific help text, so the flag's name, default and documented
    meaning cannot drift between runners (issue #502; same consolidation
    motive as issue #299's `_run_ngspice()` retry loops). The older
    declarations in sim/harness/cli.py, sim/harness/mc_cli.py,
    sim/cdac-array-transfer/run_transfer.py,
    sim/full-conversion-transient/run_conversion.py,
    sim/comparator-decision/run.py and
    sim/supply-impedance-sensitivity/run_supply_impedance.py keep their own
    hand-written help strings (each says something campaign-specific); what
    matters to the gates, and to sim/check_supersedes_capability.py, is that
    the flag exists and reaches footer_lines() on EVERY write path.

    Declaring the flag is only half the contract: issue #498 found
    run_transfer.py declaring it once and threading it into only one of its
    two record writers, so --ratified-record accepted the flag and silently
    wrote `Supersedes: (none)`. sim/check_supersedes_capability.py now fails
    CI on that shape -- a footer_lines() call site whose `supersedes`
    argument is a literal empty string.

    `extra_help` appends one campaign-specific sentence to the shared help
    text, for the runner whose write paths fall back to a hardcoded
    supersession narrative rather than to `(none)` when the flag is omitted
    (sim/sampling-acquisition-settling/ and sim/vcm-drive-budget/ -- issue
    #513). Those runners' omit-the-flag behaviour is NOT what the shared text's
    last sentence describes, and saying so in `--help` is the whole point of
    the flag there: the person re-running is the one who must know that
    omitting it re-states a fixed historical pointer. It changes nothing for
    the callers that omit it."""
    help_text = SUPERSEDES_ARG_HELP
    if extra_help:
        help_text = f"{help_text} {extra_help}"
    parser.add_argument("--supersedes", default="", help=help_text)


def footer_lines(written_by: str, supersedes: str) -> list[str]:
    """The **Supersedes** + append-only boilerplate every evidence record
    ends with, parameterized by the calling script's path (e.g.
    `sim/run_corners.py` or `sim/monte_carlo.py`).

    `supersedes` must reach here from the calling runner's own
    `--supersedes` flag (see add_supersedes_argument()) on every record-
    writing path that runner has, or be a non-empty literal the runner
    hardcodes because the supersession is a fixed historical fact. A literal
    `""` at a call site means that write path can never declare supersession
    and is rejected by sim/check_supersedes_capability.py."""
    return [
        f"- **Supersedes**: {supersedes or '(none)'}",
        "",
        (
            f"Written by `{written_by}`. Append-only: never edit or delete "
            "this file -- a re-run or correction mints a new record-id and "
            "points back here via **Supersedes** (see `sim/README.md`)."
        ),
        "",
    ]
