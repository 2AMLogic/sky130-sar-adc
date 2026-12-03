"""Shared "strict discipline" helpers for the layout `render-record.py`
scripts that require every stage to have already completed before rendering
runs.

Used by `layout/bin/render-record.py` (trivial-cell), `layout/comparator/bin/
render-record.py`, `layout/sampling-frontend/bin/render-record.py`,
`layout/sampling-frontend-wells/bin/render-record.py`, and
`layout/halflsb-offset/bin/render-record.py` -- each imports this module via a
`sys.path` insert (see any of the five scripts' own header) rather than a
package install, matching sim/harness/'s no-extra-runtime-dependency
convention.

Deliberately a **separate** module from `layout/bin/_record_common.py`, not a
merge into it. That module's docstring documents an intentional split: its
`load_json`/git helpers are lenient and missing-file-tolerant, for flows
(`layout/cdac-array/`, `layout/sar-sequencer/`) that are honest about
partial/blocked completion, where a missing JSON envelope means "that stage
hasn't run yet" rather than "something is broken". The five flows this
module serves are the opposite: they require full completion, so a missing or
malformed envelope should raise rather than degrade to `{}`. Folding either
flavor into the other would blur that intentional difference -- see
`_record_common.py`'s own docstring for the fuller rationale. The
`tool_version_strict`/`resolve_pdk_info_strict` pair below is this module's
own strict analogue of that module's best-effort
`tool_version`/`resolve_pdk_commit` pair, for the same reason.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path


def load_json_strict(path: Path) -> dict:
    """Parse *path* as JSON, raising `FileNotFoundError`/`JSONDecodeError` if
    it is missing or malformed.

    Every stage that would write *path* is assumed to have already run to
    completion; callers that need lenient, missing-file-tolerant loading
    should use `_record_common.load_json` instead.
    """
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def git_field(repo_root: Path, *args: str) -> str:
    """Run `git -C <repo_root> <*args>`, raising on a nonzero exit, and
    return its stripped stdout."""
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def git_identity(repo_root: Path) -> tuple[str, str, bool]:
    """Return `(sha, branch, dirty)` for the working tree at *repo_root*.

    The three `git_field` probes every strict `render-record.py` runs before
    rendering, in the order `render_provenance_header` consumes them. `dirty`
    is `True` whenever `git status --porcelain` reports anything at all, so an
    untracked file counts as a dirty tree just as a modified tracked one does
    -- a record minted from a tree carrying either cannot be reproduced from
    its named commit alone, which is what the provenance line warns about.
    """
    return (
        git_field(repo_root, "rev-parse", "HEAD"),
        git_field(repo_root, "rev-parse", "--abbrev-ref", "HEAD"),
        git_field(repo_root, "status", "--porcelain") != "",
    )


def tool_version_strict(*args: str) -> str:
    """Run `<*args>` (e.g. `klt --version`), raising on a nonzero exit, and
    return its stripped stdout as a one-line provenance string.

    The strict counterpart of `_record_common.tool_version`, which degrades a
    failed probe to `"(unresolvable)"`. A flow using this module has already
    run every stage to completion against some tool install; if that install
    can no longer be interrogated, the record cannot honestly name what
    produced it, so rendering aborts rather than stamping a placeholder.

    `[*args]` rather than `args`: a `CalledProcessError` renders the argv it
    was handed verbatim, so passing a list keeps the failure message
    character-identical to the inlined `subprocess.run([...])` calls this
    helper replaced.
    """
    return subprocess.run(
        [*args], check=True, capture_output=True, text=True
    ).stdout.strip()


def resolve_pdk_info_strict(klt: str, pdk_variant: str) -> dict:
    """Return the parsed `klt pdk find --pdk <pdk_variant> --format json`
    envelope, raising on a nonzero exit or malformed JSON.

    The strict counterpart of `_record_common.resolve_pdk_commit`, which
    returns only the resolved `open_pdks` commit and degrades to
    `"(unresolvable)"`. The flows using this module print several of the
    envelope's fields (`variant`, `version`, `resolved_via`), so the whole
    dict is returned; and, per this module's discipline, an unresolvable PDK
    aborts rendering rather than being papered over -- the PDK pin (issue
    #407) is evidence, not a nicety.
    """
    return json.loads(
        subprocess.run(
            [klt, "pdk", "find", "--pdk", pdk_variant, "--format", "json"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )


def build_argparser_strict() -> argparse.ArgumentParser:
    """The five-flag skeleton shared by the strict-discipline
    `render-record.py` scripts."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--record-id", required=True)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--klt", required=True)
    parser.add_argument("--pdk-variant", required=True)
    return parser


def render_verdict_checklist(checks: list[tuple[str, bool]]) -> list[str]:
    """Return the `## Overall verdict` heading and its checkbox list, shared
    byte-for-byte by all five strict `render-record.py` flows.

    *checks* stays in the caller -- each flow's `[(description, ok), ...]` list
    is its own verdict set, and which checks a flow asserts is the one thing
    about this section that must not be shared. Only the rendering is.

    The heading says `PASS` only when every entry is `ok`, re-derived here from
    *checks* with the same `all(...)` the callers use for their exit status, so
    the printed verdict and the exit code cannot disagree.
    """
    lines = ["## Overall verdict: " + ("PASS" if all(ok for _, ok in checks) else "FAIL"), ""]
    for desc, ok in checks:
        lines.append(f"- [{'x' if ok else ' '}] {desc}")
    lines.append("")
    return lines


def render_provenance_header(
    klt_version: str,
    drc: dict,
    pdk_info: dict,
    sha: str,
    branch: str,
    dirty: bool,
) -> list[str]:
    """Return the `## Provenance` header lines shared byte-for-byte by the
    `comparator`/`sampling-frontend`/`sampling-frontend-wells` flows: the
    section title and the four `klt`/KLayout/PDK/repo-commit bullets.

    Each caller's own DRC-deck bullet (and any further deck-specific lines)
    legitimately differ -- e.g. `sampling-frontend-wells` cites the n-well
    isolation rules its curated deck carries -- so those are appended by the
    caller after this header, not folded in here.
    """
    return [
        "## Provenance",
        "",
        f"- `klt` version: {klt_version}",
        f"- KLayout engine: {drc.get('provenance', {}).get('klayout_version')}",
        f"- PDK: {pdk_info.get('variant')} ({pdk_info.get('version')})",
        f"- PDK root: resolved via `{pdk_info.get('resolved_via')}`",
        f"- repo commit: `{sha}` on `{branch}`{' (dirty working tree)' if dirty else ''}",
    ]


def render_blocks_table(
    out_dir: Path,
    blocks: tuple[str, ...],
    block_drc: dict,
    title: str = "Blocks (`klt gen`)",
) -> list[str]:
    """Return the ``## Blocks (...)`` table shared byte-for-byte by the
    `comparator`/`sampling-frontend`/`sampling-frontend-wells`/`halflsb-offset`
    flows: one row per entry of *blocks*, read from that block's own
    `<block>.json` `klt gen` envelope under *out_dir*, with its per-block DRC
    status looked up in *block_drc*.

    `title` covers the one heading difference, the way `render_lvs_findings`
    takes one: `sampling-frontend-wells` titles the section ``Blocks (`klt gen
    mos_array`)``, naming the generator its nine blocks all come from, while
    the other three flows keep the default.

    Each envelope is read with `load_json_strict`, so a block named in *blocks*
    whose `klt gen` envelope is missing aborts rendering rather than emitting a
    row of `None`s -- these flows have already generated every block they list.
    """
    lines = [
        f"## {title}",
        "",
        "| Block | Cell | Devices | bbox (um) | own DRC |",
        "| --- | --- | --- | --- | --- |",
    ]
    for block in blocks:
        report = load_json_strict(out_dir / f"{block}.json")
        bbox = report.get("bbox_um", {})
        lines.append(
            f"| `{block}` | `{report.get('cell_name')}` | "
            f"{report.get('device_count')} | "
            f"{bbox.get('x0')},{bbox.get('y0')} .. {bbox.get('x1')},{bbox.get('y1')} | "
            f"{block_drc.get(block, {}).get('status')} |"
        )
    lines.append("")
    return lines


def render_lvs_counts_row(lvs: dict, label: str) -> list[str]:
    """Return the matched-counts results-table row the `comparator`/
    `sampling-frontend`/`sampling-frontend-wells`/`halflsb-offset` flows render
    for their good-reference LVS run: the envelope's `status` verdict plus
    `matched`/`reference` device, net and pin counts from its `counts` block.

    `label` is the row's parenthesised reference name -- the only thing that
    differs across the four. Three title it `LVS (good reference)`; the
    `halflsb-offset` flow titles it `LVS (schematic-derived reference)`, naming
    where its reference netlist comes from. Required rather than defaulted, so
    a new caller has to state which reference its row is reporting on.

    Returned as a one-element `list[str]`, like the other `render_*` helpers,
    to keep the `for line in render_...(): a(line)` call sites uniform.
    """
    counts = lvs.get("counts", {})
    return [
        f"| LVS ({label}) | {lvs.get('status')} | "
        f"devices {counts.get('devices', {}).get('matched')}/"
        f"{counts.get('devices', {}).get('reference')} matched, "
        f"nets {counts.get('nets', {}).get('matched')}/"
        f"{counts.get('nets', {}).get('reference')} matched, "
        f"pins {counts.get('pins', {}).get('matched')}/"
        f"{counts.get('pins', {}).get('reference')} matched |"
    ]


def render_lvs_negative_control_rows(
    controls: Sequence[tuple[str, dict]]
) -> list[str]:
    """Return the results-table rows the `comparator`/`sampling-frontend`/
    `sampling-frontend-wells`/`halflsb-offset` flows render for their LVS
    negative controls: one ``| LVS ({label} negative control) | {status} |
    mismatch_count=..., categories=... |`` row per `(label, envelope)` pair,
    in the order given, directly beneath the `render_lvs_counts_row` row.

    *label* is the parenthesised control name and goes in verbatim, which is
    how the `halflsb-offset` flow spells its one control that is expected to
    come back clean: ``swapped-enable, EXPECTED to match``. *status* is the
    envelope's own verdict, never re-derived here -- whether a control's
    outcome is acceptable is that flow's verdict check, not this row's -- and
    a missing key prints `None` like the other `klt` envelope fields these
    rows sit beside.
    """
    return [
        f"| LVS ({label} negative control) | {envelope.get('status')} | "
        f"mismatch_count={envelope.get('mismatch_count')}, "
        f"categories={envelope.get('category_counts')} |"
        for label, envelope in controls
    ]


def render_drc_coverage(coverage: dict) -> list[str]:
    """Return the `## DRC coverage` section shared byte-for-byte by the
    `sampling-frontend`/`halflsb-offset` flows: the heading, the sentence
    recording that these numbers are `klt drc`'s own `coverage` block rather
    than a prose assertion, and the four scope/skip bullets read from it.

    *coverage* is the envelope's `coverage` sub-dict (`drc.get("coverage")`),
    not the whole DRC envelope.
    """
    return [
        "## DRC coverage (what the deck did and did not check)",
        "",
        "Recorded straight from `klt drc`'s own `coverage` block rather than "
        "asserted in prose, so a later deck release changing it shows up as a "
        "diff in the next record.",
        "",
        f"- rule families in scope: {coverage.get('deck_scope')}",
        f"- layers checked: {coverage.get('layers_checked')}",
        "- layers present in the stream with **no** rule: "
        f"{coverage.get('layers_in_stream_without_rules')}",
        f"- rules skipped (layer absent from the stream): {coverage.get('rules_skipped')}",
        "",
    ]


def render_net_correspondence(lvs: dict) -> list[str]:
    """Return the `## Net correspondence (layout <-> reference)` section,
    byte-identical across the `comparator`/`sampling-frontend`/
    `sampling-frontend-wells` flows."""
    lines = ["## Net correspondence (layout <-> reference)", ""]
    for entry in lvs.get("net_correspondence", []):
        marker = "pin" if entry.get("pin") else "internal"
        lines.append(f"- `{entry.get('layout')}` <-> `{entry.get('reference')}` ({marker})")
    lines.append("")
    return lines


def render_lvs_findings(lvs: dict, title: str = "Reported LVS findings") -> list[str]:
    """Return the LVS findings section shared by the `comparator`/
    `sampling-frontend`/`sampling-frontend-wells` flows: a `## {title}`
    header, the `mismatches` list (or `- none`), and, on a `match` verdict, a
    closing sentence naming the interpolated `error_count`.

    `title` covers the header wording difference: `sampling-frontend` and
    `sampling-frontend-wells` both title this "Reported LVS findings (good
    reference)"; `comparator` omits the "(good reference)" suffix, since its
    LVS stage runs against only one reference, not a good/bad pair.
    """
    lines = [f"## {title}", ""]
    findings = lvs.get("mismatches", [])
    if not findings:
        lines.append("- none")
    for finding in findings:
        lines.append(
            f"- [{finding.get('severity')}] {finding.get('category')}: "
            f"{finding.get('description')}"
        )
    if lvs.get("status") == "match":
        lines.append("")
        lines.append(
            "Every finding above is reported at `severity: warning` with "
            f"`error_count = {lvs.get('error_count')}`; `klt lvs`'s own overall "
            f"verdict for this run is `{lvs.get('status')}`."
        )
    lines.append("")
    return lines


def render_nwell_domains_table(summary: dict) -> list[str]:
    """Return the n-well domain partition table and its `Island-to-island
    gaps:` line, byte-identical across the `sampling-frontend`/
    `sampling-frontend-wells` flows: one row per domain, a blank line, then
    the gaps line, which is where the returned list ends.

    *summary* is the dict `build_layout.py` writes (`layout.summary.json` /
    `wells.summary.json`); its `domains` and `island_gaps_um` are what
    `_geometry_common.summarize_pfet_domains()` returned. A missing top-level
    key degrades the way the inlined code did -- no `domains` is a header-only
    table, no `island_gaps_um` prints `None` -- but a domain entry without its
    `well_um`/`tap_um` geometry raises `KeyError`, also as the inlined code
    did: the row prints both rectangles.

    Each flow's own trailing lines -- `sampling-frontend`'s `p-substrate tap`
    -- follow the gaps line and stay in the caller.
    """
    lines = [
        "| Island | tap net | schematic devices | n-well x range (um) | tap (um) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for domain in summary.get("domains", []):
        well = domain["well_um"]
        tap = domain["tap_um"]
        lines.append(
            f"| `{domain['id']}` | **{domain['tap_net']}** | "
            f"{', '.join(domain['schematic_devices'])} | "
            f"{well['x0']} .. {well['x1']} | "
            f"{tap['x0']}..{tap['x1']} x {tap['y0']}..{tap['y1']} |"
        )
    lines.append("")
    lines.append(f"Island-to-island gaps: {summary.get('island_gaps_um')} um.")
    return lines


def render_extracted_body_terminals(
    devices: Sequence[tuple],
    expected_body: Mapping[str, str],
    bodies: Mapping[str, str | None],
) -> list[str]:
    """Return the `## Extracted body terminals` section, byte-identical across
    the `sampling-frontend`/`sampling-frontend-wells` flows: the heading, the
    methodology paragraph, the five-column device table and its closing blank
    line.

    *devices* is a `_pfet_devices.PFET_DEVICES`-shaped table, of which only
    columns 1 and 2 are read (schematic name, island). *expected_body* maps
    that name to the net its island's tap is routed to, and *bodies* is what
    the caller's own `_extracted_bodies` matched. A device *bodies* does not
    mention prints `None` and `WRONG` rather than being skipped: an
    unrecognised extraction is a failed body tie as far as this table is
    concerned, which is how the caller's verdict already scores it.

    The count lines that follow the table (`unbiased_pmos_body_nets`,
    `single_terminal_nets`) differ per flow and stay in the caller.
    """
    lines = [
        "## Extracted body terminals",
        "",
        "`klt extract --deck sky130` derives a PMOS body from the `nwell` "
        "island the device actually sits in, named by whatever the tap inside "
        "that island is routed to. No `nwell.pin` (64/5) well label is drawn "
        "anywhere in this layout, deliberately: a drawn label would name the "
        "well even if the tap routing were broken, which would make this "
        "table a tautology instead of a measurement.",
        "",
        "| Schematic device | island | expected body | extracted body | |",
        "| --- | --- | --- | --- | --- |",
    ]
    for _bid, name, domain, *_rest in devices:
        expected = expected_body[name]
        got = bodies.get(name)
        lines.append(
            f"| `{name}` | `{domain}` | {expected} | "
            f"{got} | {'OK' if got == expected else 'WRONG'} |"
        )
    lines.append("")
    return lines


def failing_checks(precheck: dict) -> list[str]:
    """Sorted names of every `klt precheck` check that reported `fail`.

    The envelope's per-check key is `name` (not `check`).
    """
    return sorted(
        str(check.get("name"))
        for check in precheck.get("checks", [])
        if check.get("status") == "fail"
    )


def offgrid_census(precheck: dict) -> dict[tuple[str, str], int]:
    """`{(cell, layer): count}` for the `offgrid` check's own violations.

    Empty on a passing run. Kept (rather than reporting a bare count) so a
    future regression names the layer it is on, which is what decides whether
    it is a MiM-plate consequence or a routing defect -- the same census shape
    `layout/halflsb-offset/bin/render-record.py` renders.
    """
    census: dict[tuple[str, str], int] = {}
    for check in precheck.get("checks", []):
        if check.get("name") != "offgrid":
            continue
        for violation in check.get("violations", []):
            key = (str(violation.get("cell")), str(violation.get("layer")))
            census[key] = census.get(key, 0) + 1
    return census
