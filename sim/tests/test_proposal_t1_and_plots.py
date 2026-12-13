"""Guard Section 7 T1 scorecard and summary-plot claims in the proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` summarizes two committed headless
manifests in Section 7: ``signoff/t1-report.json`` (item 10) and
``docs/plots/manifest.json`` (item 13 and Section 2.2.2). Check 17 of
``docs/chipalooza/check_proposal_citations.py`` verifies only item 10's single
quoted readout sentence, and ``sim/report/plots.py --check`` verifies only the
SVGs against ``docs/plots/manifest.json`` -- neither reads the surrounding
proposal prose:

- Item 10's bold heading and closing paragraph still stated ``3 of 22`` /
  ``3-of-22``, its "Four things that readout states" bullets still described
  the 2026-09-24 3-of-22 / 4-``check_failed`` / 15-``no_evidence`` snapshot,
  and its 2026-11-20 update still ended in present tense with "three cite
  nothing", whereas ``signoff/t1-report.json`` grades ``13`` of ``22`` met,
  ``6`` ``check_failed``, ``1`` ``partial_coverage`` (``5 analog``), and ``2``
  ``no_evidence`` (``6 digital``, ``7 analog``).
- Item 13 still described the CDAC Monte Carlo yield report's persisted
  ``samples`` path in present tense as "a scratch file", whereas
  ``docs/plots/manifest.json`` now cites
  ``sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json``,
  whose ``samples`` field is the committed file
  ``sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.samples.json``.

This module guards those invariants dynamically against ``signoff/t1-report.json``
and ``docs/plots/manifest.json`` without adding a 39th ``check_*`` function to
the frozen citation gate (``docs/citation-gate.md``). Fixtures and the
live-tree check run offline.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_RE_TEMPLATE = r"^##[ \t]+{num}\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)"
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)

COUNT_WORDS: dict[str, int] = {
    "zero": 0,
    "no": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "twenty-one": 21,
    "twenty-two": 22,
}

ITEM10_HEADING_GRADE_RE = re.compile(
    r"^10\.[ \t]+\*\*[^*]*?\bit\s+reads\s+(?P<met>\d+)\s+of\s+(?P<total>\d+)\b",
    re.MULTILINE | re.IGNORECASE,
)
ITEM10_CLOSING_GRADE_RE = re.compile(
    r"\bA\s+(?P<met>\d+)-of-(?P<total>\d+)\s+T1\s+grade\s+is\s+not\s+a\s+brief\s+verdict\b",
    re.IGNORECASE,
)
ITEM10_PRESENT_GRADE_ABOVE_RE = re.compile(
    r"\bthe\s+(?P<met>\d+)-of-(?P<total>\d+)\s+grade\s+above\s+is\b",
    re.IGNORECASE,
)
ITEM10_PRESENT_CITE_NOTHING_RE = re.compile(
    r"\b(?P<count>[A-Za-z0-9-]+)(?:\s+(?:unmet\s+)?rows?)?\s+cite\s+nothing\b",
    re.IGNORECASE,
)
ITEM10_FOUR_THINGS_RE = re.compile(
    r"Four\s+things\s+that\s+readout\s+states[^:]*:\s*\n(.*?)(?=\n[ \t]*\*\*No\s+§4\s+verdict|\Z)",
    re.DOTALL,
)
MET_BULLET_HEADING_RE = re.compile(
    r"^[ \t]*-\s+\*\*(?P<met>[A-Za-z0-9-]+)\s+of\s+(?P<total>[A-Za-z0-9-]+)"
    r"(?:\s+met)?\.\*\*",
    re.MULTILINE | re.IGNORECASE,
)
MET_ROWS_LIST_RE = re.compile(
    r"\bthe\s+(?P<count>\d+)\s+`met`\s+rows\s+are\s+(?P<rows>(?:`\d+\s+(?:analog|digital)`(?:,\s*)?)+)",
    re.IGNORECASE,
)
REMAINING_UNMET_RE = re.compile(
    r"\bThe\s+remaining\s+(?P<count>\d+)\s+rows\s+stay\s+`unmet`",
    re.IGNORECASE,
)
REASON_BUCKET_RE = re.compile(
    r"\*\*(?P<count>\d+)\*\*\s+`(?P<reason>[a-z_]+)`\s+rows?\s+—\s+"
    r"(?P<rows>(?:`\d+\s+(?:analog|digital)`(?:,\s*)?)+)\s+—",
    re.IGNORECASE,
)
ROW_TOKEN_RE = re.compile(r"`(\d+)\s+(analog|digital)`")
PARTIAL_GAPS_RE = re.compile(
    r"carrying\s+(?P<gap_count>\d+)\s+declared\s+gaps?\s*"
    r"\((?P<gaps>[^)]+)\)\s+and\s+(?P<unratified>\d+)\s+unratified\s+DRAFT\s+rows?",
    re.IGNORECASE,
)
BACKTICK_ID_RE = re.compile(r"`([a-z0-9_]+)`")
DIGITAL_ITEM5_CITS_RE = re.compile(
    r"Full\s+corner\s+verification\s+on\s+digital\s+across\s+"
    r"(?P<count>[A-Za-z0-9-]+)\s+citations?\b",
    re.IGNORECASE,
)
BLOCK_TIER_BULLET_RE = re.compile(
    r"^[ \t]*-\s+\*\*Block\s+tier\s+`(?P<tier>[^`]+)`\.\*\*",
    re.MULTILINE,
)

SEC222_PLOTS_ROW_RE = re.compile(
    r'^\|[ \t]*"Avoid putting unnecessary data dumps[^\n]+$',
    re.MULTILINE,
)
SEC222_FIGURE_COUNT_RE = re.compile(
    r"\b(?P<count>[A-Za-z0-9-]+)\s+summary\s+figures?\s+are\s+tracked\s+under\s+"
    r"\[`docs/plots/`\]",
    re.IGNORECASE,
)
SEC222_LS_FILES_COUNT_RE = re.compile(
    r"`git\s+ls-files`[^:)]*:\s*(?P<count>\d+)\s+as\s+of\b",
    re.IGNORECASE,
)
ITEM13_FIGURE_COUNT_RE = re.compile(
    r"\b(?P<count>[A-Za-z0-9-]+)\s+figures?\s+now\s+land\s+under\s+\[`docs/plots/`\]",
    re.IGNORECASE,
)
PLOT_SVG_LINK_RE = re.compile(r"\(\.\./plots/([a-z0-9_-]+\.svg)\)")
STALE_SCRATCH_SAMPLES_RE = re.compile(
    r"persisted\s+samples\s+path(?:,\s+which)?\s+is\s+a\s+scratch\s+file\b",
    re.IGNORECASE,
)


def parse_count(token: str) -> int | None:
    lowered = token.strip().lower()
    if lowered.isdigit():
        return int(lowered)
    return COUNT_WORDS.get(lowered)


def visible_text(proposal_text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), proposal_text
    )


def section_body(proposal_text: str, section_num: int) -> str:
    visible = visible_text(proposal_text)
    pattern = re.compile(
        SECTION_RE_TEMPLATE.format(num=section_num), re.MULTILINE | re.DOTALL
    )
    match = pattern.search(visible)
    if not match:
        raise AssertionError(
            f"proposal has no visible Section {section_num} (`## {section_num}. ...`)"
        )
    return match.group(1)


def section_7_item(proposal_text: str, item_num: int) -> str:
    body = section_body(proposal_text, 7)
    matches = list(ITEM_HEADING_RE.finditer(body))
    for index, match in enumerate(matches):
        if int(match.group(1)) == item_num:
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
            return body[start:end]
    raise AssertionError(f"proposal Section 7 has no visible item {item_num}")


def load_t1_state(repo_root: Path) -> dict:
    report_path = repo_root / "signoff" / "t1-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    t1_items = [
        item
        for item in report.get("items", [])
        if isinstance(item, dict) and item.get("tier") == "T1"
    ]
    met_rows = sorted(
        (int(item["id"]), str(item["partition"]))
        for item in t1_items
        if item.get("status") == "met"
    )
    unmet_by_reason: dict[str, list[tuple[int, str]]] = {}
    partial_details: dict[tuple[int, str], dict] = {}
    digital_item5_citations: int | None = None
    for item in t1_items:
        key = (int(item["id"]), str(item["partition"]))
        if key == (5, "digital") and isinstance(item.get("citations_graded"), list):
            digital_item5_citations = len(item["citations_graded"])
        if item.get("status") != "met":
            reason = str(item.get("reason") or "unknown")
            unmet_by_reason.setdefault(reason, []).append(key)
            if reason == "partial_coverage":
                detail = item.get("detail") or {}
                partial_details[key] = {
                    "declared_gaps": sorted(
                        str(entry["id"])
                        for entry in detail.get("declared_gaps", [])
                        if isinstance(entry, dict) and "id" in entry
                    ),
                    "unratified_rows": sorted(
                        str(r) for r in detail.get("unratified_rows", [])
                    ),
                    "citations": sorted(
                        str(entry["citation"])
                        for entry in item.get("citations_graded", [])
                        if isinstance(entry, dict) and "citation" in entry
                    ),
                }
    for rows in unmet_by_reason.values():
        rows.sort()

    met_count = int(report["t1_met_count"])
    total_count = int(report["t1_item_count"])
    if len(met_rows) != met_count:
        raise AssertionError(
            f"{report_path} t1_met_count={met_count} disagrees with "
            f"{len(met_rows)} met T1 rows"
        )
    if len(t1_items) != total_count:
        raise AssertionError(
            f"{report_path} t1_item_count={total_count} disagrees with "
            f"{len(t1_items)} T1 rows"
        )
    tier = "none" if report.get("tier") is None else str(report["tier"])
    return {
        "met_count": met_count,
        "total_count": total_count,
        "tier": tier,
        "met_rows": met_rows,
        "unmet_by_reason": unmet_by_reason,
        "partial_details": partial_details,
        "digital_item5_citations": digital_item5_citations,
    }


def load_plots_state(repo_root: Path) -> dict:
    manifest_path = repo_root / "docs" / "plots" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plots = manifest.get("plots") or {}
    manifest_svgs = sorted(Path(entry["file"]).name for entry in plots.values())
    disk_svgs = sorted(p.name for p in (repo_root / "docs" / "plots").glob("*.svg"))

    cdac_entry = plots.get("cdac-inl-distribution") or {}
    cdac_yield_samples: str | None = None
    cdac_yield_report: str | None = None
    for rel_input in cdac_entry.get("inputs", {}):
        if rel_input.startswith(
            "sim/cdac-array-transfer/yield-reports/"
        ) and rel_input.endswith(".json"):
            yield_doc = json.loads((repo_root / rel_input).read_text(encoding="utf-8"))
            if isinstance(yield_doc.get("samples"), str):
                cdac_yield_report = rel_input
                cdac_yield_samples = yield_doc["samples"]
                break

    samples_committed = bool(
        cdac_yield_samples
        and not Path(cdac_yield_samples).is_absolute()
        and (repo_root / cdac_yield_samples).is_file()
    )
    return {
        "manifest_svgs": manifest_svgs,
        "disk_svgs": disk_svgs,
        "cdac_yield_report": cdac_yield_report,
        "cdac_yield_samples": cdac_yield_samples,
        "cdac_samples_committed": samples_committed,
    }


def _parse_row_tokens(text: str) -> list[tuple[int, str]]:
    return sorted((int(i), p) for i, p in ROW_TOKEN_RE.findall(text))


def check_item10_t1_scorecard(proposal_text: str, repo_root: Path) -> list[str]:
    state = load_t1_state(repo_root)
    item10 = section_7_item(proposal_text, 10)
    misses: list[str] = []

    heading = ITEM10_HEADING_GRADE_RE.search(item10)
    if not heading:
        misses.append(
            "Section 7 item 10 bold heading does not state `it reads <M> of <T>`"
        )
    else:
        claimed_met = int(heading.group("met"))
        claimed_total = int(heading.group("total"))
        if (claimed_met, claimed_total) != (state["met_count"], state["total_count"]):
            misses.append(
                f"Section 7 item 10 heading states `{claimed_met} of {claimed_total}`, "
                f"but `signoff/t1-report.json` grades {state['met_count']} of "
                f"{state['total_count']}"
            )

    closing = ITEM10_CLOSING_GRADE_RE.search(item10)
    if not closing:
        misses.append(
            "Section 7 item 10 closing paragraph does not state "
            "`A <M>-of-<T> T1 grade is not a brief verdict`"
        )
    else:
        claimed_met = int(closing.group("met"))
        claimed_total = int(closing.group("total"))
        if (claimed_met, claimed_total) != (state["met_count"], state["total_count"]):
            misses.append(
                f"Section 7 item 10 closing paragraph states "
                f"`{claimed_met}-of-{claimed_total}`, but `signoff/t1-report.json` "
                f"grades {state['met_count']}-of-{state['total_count']}"
            )

    for match in ITEM10_PRESENT_GRADE_ABOVE_RE.finditer(item10):
        claimed_met = int(match.group("met"))
        claimed_total = int(match.group("total"))
        if (claimed_met, claimed_total) != (state["met_count"], state["total_count"]):
            misses.append(
                f"Section 7 item 10 says `the {claimed_met}-of-{claimed_total} "
                f"grade above is`, contradicting `signoff/t1-report.json` "
                f"({state['met_count']}-of-{state['total_count']})"
            )

    no_evidence_count = len(state["unmet_by_reason"].get("no_evidence", []))
    for match in ITEM10_PRESENT_CITE_NOTHING_RE.finditer(item10):
        claimed = parse_count(match.group("count"))
        if claimed is not None and claimed != no_evidence_count:
            misses.append(
                f"Section 7 item 10 says in present tense `{match.group(0)}`, "
                f"but `signoff/t1-report.json` has {no_evidence_count} "
                f"`no_evidence` row(s)"
            )

    four_things = ITEM10_FOUR_THINGS_RE.search(item10)
    if not four_things:
        misses.append(
            "Section 7 item 10 is missing the `Four things that readout states` block"
        )
        return misses

    bullets = four_things.group(1)

    met_bullet = MET_BULLET_HEADING_RE.search(bullets)
    if not met_bullet:
        misses.append(
            "Section 7 item 10 readout bullets are missing the `<M> of <T> met` bullet"
        )
    else:
        claimed_met = parse_count(met_bullet.group("met"))
        claimed_total = parse_count(met_bullet.group("total"))
        if (claimed_met, claimed_total) != (state["met_count"], state["total_count"]):
            misses.append(
                f"Section 7 item 10 met-row bullet header states "
                f"`{met_bullet.group('met')} of {met_bullet.group('total')}`, "
                f"but `signoff/t1-report.json` grades {state['met_count']} of "
                f"{state['total_count']}"
            )

    met_list = MET_ROWS_LIST_RE.search(bullets)
    if not met_list:
        misses.append(
            "Section 7 item 10 met-row bullet does not enumerate `the <M> `met` rows are ...`"
        )
    else:
        stated_n = int(met_list.group("count"))
        listed_rows = _parse_row_tokens(met_list.group("rows"))
        if stated_n != state["met_count"]:
            misses.append(
                f"Section 7 item 10 met-row enumeration says {stated_n} `met` rows, "
                f"but `signoff/t1-report.json` has {state['met_count']}"
            )
        if listed_rows != state["met_rows"]:
            misses.append(
                f"Section 7 item 10 met-row enumeration lists {listed_rows}, "
                f"but `signoff/t1-report.json` grades {state['met_rows']} met"
            )

    rem = REMAINING_UNMET_RE.search(bullets)
    expected_unmet = state["total_count"] - state["met_count"]
    if not rem:
        misses.append(
            "Section 7 item 10 met-row bullet does not state "
            "`The remaining <U> rows stay `unmet``"
        )
    elif int(rem.group("count")) != expected_unmet:
        misses.append(
            f"Section 7 item 10 says {rem.group('count')} remaining `unmet` rows, "
            f"but `signoff/t1-report.json` has {expected_unmet}"
        )

    if state["digital_item5_citations"] is not None:
        d5_match = DIGITAL_ITEM5_CITS_RE.search(bullets)
        if not d5_match:
            misses.append(
                "Section 7 item 10 met-row bullet does not state the `5 digital` "
                "citation count (`Full corner verification on digital across <N> citations`)"
            )
        else:
            claimed_d5 = parse_count(d5_match.group("count"))
            if claimed_d5 != state["digital_item5_citations"]:
                misses.append(
                    f"Section 7 item 10 states `5 digital` across "
                    f"`{d5_match.group('count')}` citations, but "
                    f"`signoff/t1-report.json` grades "
                    f"{state['digital_item5_citations']}"
                )

    stated_reasons: dict[str, tuple[int, list[tuple[int, str]]]] = {}
    for match in REASON_BUCKET_RE.finditer(bullets):
        reason = match.group("reason")
        if reason in stated_reasons:
            misses.append(f"Section 7 item 10 unmet-row breakdown repeats `{reason}`")
            continue
        stated_reasons[reason] = (
            int(match.group("count")),
            _parse_row_tokens(match.group("rows")),
        )

    actual_reasons = state["unmet_by_reason"]
    if set(stated_reasons) != set(actual_reasons):
        misses.append(
            f"Section 7 item 10 unmet-row breakdown covers reasons "
            f"{sorted(stated_reasons)}, but `signoff/t1-report.json` has "
            f"{sorted(actual_reasons)}"
        )
    for reason, actual_rows in sorted(actual_reasons.items()):
        if reason not in stated_reasons:
            continue
        claimed_n, claimed_rows = stated_reasons[reason]
        if claimed_n != len(actual_rows):
            misses.append(
                f"Section 7 item 10 states {claimed_n} `{reason}` row(s), "
                f"but `signoff/t1-report.json` has {len(actual_rows)}"
            )
        if claimed_rows != actual_rows:
            misses.append(
                f"Section 7 item 10 lists `{reason}` rows {claimed_rows}, "
                f"but `signoff/t1-report.json` reports {actual_rows}"
            )

    if (5, "analog") in state["partial_details"]:
        expected_detail = state["partial_details"][(5, "analog")]
        for cit_path in expected_detail["citations"]:
            if cit_path not in bullets:
                misses.append(
                    f"Section 7 item 10 `partial_coverage` bullet does not name "
                    f"the `5 analog` citation `{cit_path}` from `signoff/t1-report.json`"
                )
        pg = PARTIAL_GAPS_RE.search(bullets)
        if not pg:
            misses.append(
                "Section 7 item 10 `partial_coverage` bullet does not state the "
                "`5 analog` declared gaps and unratified DRAFT row count"
            )
        else:
            gap_count = int(pg.group("gap_count"))
            gap_ids = sorted(BACKTICK_ID_RE.findall(pg.group("gaps")))
            unratified_count = int(pg.group("unratified"))
            if gap_count != len(expected_detail["declared_gaps"]) or (
                gap_ids != expected_detail["declared_gaps"]
            ):
                misses.append(
                    f"Section 7 item 10 states {gap_count} `5 analog` declared "
                    f"gap(s) {gap_ids}, but `signoff/t1-report.json` reports "
                    f"{len(expected_detail['declared_gaps'])}: "
                    f"{expected_detail['declared_gaps']}"
                )
            if unratified_count != len(expected_detail["unratified_rows"]):
                misses.append(
                    f"Section 7 item 10 states {unratified_count} unratified DRAFT "
                    f"row(s) on `5 analog`, but `signoff/t1-report.json` reports "
                    f"{len(expected_detail['unratified_rows'])}"
                )

    tier_match = BLOCK_TIER_BULLET_RE.search(bullets)
    if not tier_match:
        misses.append(
            "Section 7 item 10 readout bullets are missing the `Block tier` bullet"
        )
    elif tier_match.group("tier") != state["tier"]:
        misses.append(
            f"Section 7 item 10 states Block tier `{tier_match.group('tier')}`, "
            f"but `signoff/t1-report.json` reports `{state['tier']}`"
        )

    return misses


def check_summary_plots_claims(proposal_text: str, repo_root: Path) -> list[str]:
    state = load_plots_state(repo_root)
    expected_svgs = state["manifest_svgs"]
    expected_count = len(expected_svgs)
    misses: list[str] = []

    if state["manifest_svgs"] != state["disk_svgs"]:
        misses.append(
            f"`docs/plots/manifest.json` lists {state['manifest_svgs']}, "
            f"but `docs/plots/*.svg` on disk has {state['disk_svgs']}"
        )

    sec2 = section_body(proposal_text, 2)
    row_match = SEC222_PLOTS_ROW_RE.search(sec2)
    if not row_match:
        misses.append("Section 2.2.2 is missing the summary-plots table row")
    else:
        row_text = row_match.group(0)
        fig_match = SEC222_FIGURE_COUNT_RE.search(row_text)
        if not fig_match:
            misses.append(
                "Section 2.2.2 summary-plots row does not state `<N> summary figures are tracked under`"
            )
        else:
            claimed = parse_count(fig_match.group("count"))
            if claimed != expected_count:
                misses.append(
                    f"Section 2.2.2 states `{fig_match.group('count')}` summary "
                    f"figures, but `docs/plots/manifest.json` tracks {expected_count}"
                )
        ls_match = SEC222_LS_FILES_COUNT_RE.search(row_text)
        if not ls_match:
            misses.append(
                "Section 2.2.2 summary-plots row does not state the `git ls-files` figure count"
            )
        elif int(ls_match.group("count")) != expected_count:
            misses.append(
                f"Section 2.2.2 `git ls-files` readout states {ls_match.group('count')}, "
                f"but `docs/plots/manifest.json` tracks {expected_count}"
            )

    item13 = section_7_item(proposal_text, 13)
    item13_count = ITEM13_FIGURE_COUNT_RE.search(item13)
    if not item13_count:
        misses.append(
            "Section 7 item 13 does not state `<N> figures now land under [`docs/plots/`]`"
        )
    else:
        claimed = parse_count(item13_count.group("count"))
        if claimed != expected_count:
            misses.append(
                f"Section 7 item 13 states `{item13_count.group('count')}` figures, "
                f"but `docs/plots/manifest.json` tracks {expected_count}"
            )

    linked_svgs = sorted(set(PLOT_SVG_LINK_RE.findall(item13)))
    if linked_svgs != expected_svgs:
        misses.append(
            f"Section 7 item 13 links SVGs {linked_svgs}, "
            f"but `docs/plots/manifest.json` tracks {expected_svgs}"
        )

    if state["cdac_yield_report"] is None:
        misses.append(
            "`docs/plots/manifest.json` `cdac-inl-distribution` has no yield report "
            "JSON with a `samples` field"
        )
    elif state["cdac_samples_committed"]:
        if STALE_SCRATCH_SAMPLES_RE.search(item13):
            misses.append(
                "Section 7 item 13 still calls the CDAC yield report's persisted "
                f"samples path a scratch file, but `{state['cdac_yield_report']}` "
                f"points to committed `{state['cdac_yield_samples']}`"
            )
        if state["cdac_yield_samples"] not in item13:
            misses.append(
                "Section 7 item 13 does not name the committed CDAC yield samples "
                f"file `{state['cdac_yield_samples']}` referenced by "
                f"`{state['cdac_yield_report']}`"
            )

    return misses


def check_all(proposal_text: str, repo_root: Path) -> list[str]:
    return check_item10_t1_scorecard(
        proposal_text, repo_root
    ) + check_summary_plots_claims(proposal_text, repo_root)


def _write_fixture_repo(
    root: Path,
    *,
    met_rows: list[tuple[int, str]] | None = None,
    unmet_rows: list[tuple[int, str, str]] | None = None,
    tier: str | None = None,
    plot_svgs: list[str] | None = None,
    cdac_samples_rel: str = "sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.samples.json",
    create_samples_file: bool = True,
) -> None:
    if met_rows is None:
        met_rows = [
            (1, "analog"),
            (2, "analog"),
            (2, "digital"),
            (3, "analog"),
            (3, "digital"),
            (5, "digital"),
            (7, "digital"),
            (8, "analog"),
            (8, "digital"),
            (9, "analog"),
            (9, "digital"),
            (10, "analog"),
            (10, "digital"),
        ]
    if unmet_rows is None:
        unmet_rows = [
            (1, "digital", "check_failed"),
            (4, "analog", "check_failed"),
            (4, "digital", "check_failed"),
            (5, "analog", "partial_coverage"),
            (6, "analog", "check_failed"),
            (6, "digital", "no_evidence"),
            (7, "analog", "no_evidence"),
            (11, "analog", "check_failed"),
            (11, "digital", "check_failed"),
        ]
    if plot_svgs is None:
        plot_svgs = [
            "bit-trial-settling-corners.svg",
            "cdac-inl-distribution.svg",
            "cdac-transfer-spot-check.svg",
            "coherent-sine-spectrum.svg",
            "enob-distribution.svg",
        ]

    items = []
    for item_id, partition in met_rows:
        met_entry: dict = {
            "tier": "T1",
            "id": item_id,
            "partition": partition,
            "status": "met",
            "reason": None,
        }
        if (item_id, partition) == (5, "digital"):
            met_entry["citations_graded"] = [
                {"citation": f"sim/digital-cit-{idx}.json", "status": "met"}
                for idx in range(5)
            ]
        items.append(met_entry)
    for item_id, partition, reason in unmet_rows:
        entry: dict = {
            "tier": "T1",
            "id": item_id,
            "partition": partition,
            "status": "unmet",
            "reason": reason,
        }
        if (item_id, partition) == (5, "analog") and reason == "partial_coverage":
            entry["citations_graded"] = [
                {
                    "citation": "sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json",
                    "rows": ["comparator_noise"],
                    "status": "met",
                }
            ]
            entry["detail"] = {
                "declared_gaps": [
                    {"id": "v_ref"},
                    {"id": "lsb"},
                    {"id": "sampling_cap"},
                    {"id": "corners"},
                ],
                "unratified_rows": [
                    "architecture",
                    "sample_rate",
                    "enob",
                    "inl_dnl",
                    "kickback",
                    "gain_error",
                    "power",
                ],
            }
        items.append(entry)

    signoff_dir = root / "signoff"
    signoff_dir.mkdir(parents=True, exist_ok=True)
    (signoff_dir / "t1-report.json").write_text(
        json.dumps(
            {
                "tier": tier,
                "t1_met_count": len(met_rows),
                "t1_item_count": len(met_rows) + len(unmet_rows),
                "items": items,
            }
        ),
        encoding="utf-8",
    )

    plots_dir = root / "docs" / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)
    yield_rel = "sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json"
    yield_path = root / yield_rel
    yield_path.parent.mkdir(parents=True, exist_ok=True)
    yield_path.write_text(
        json.dumps({"samples": cdac_samples_rel}),
        encoding="utf-8",
    )
    if create_samples_file and not Path(cdac_samples_rel).is_absolute():
        samples_path = root / cdac_samples_rel
        samples_path.parent.mkdir(parents=True, exist_ok=True)
        samples_path.write_text("{}", encoding="utf-8")

    plots_manifest = {}
    for svg_name in plot_svgs:
        (plots_dir / svg_name).write_text("<svg/>", encoding="utf-8")
        key = svg_name.removesuffix(".svg")
        inputs = {yield_rel: "deadbeef"} if key == "cdac-inl-distribution" else {}
        plots_manifest[key] = {
            "file": f"docs/plots/{svg_name}",
            "inputs": inputs,
        }
    (plots_dir / "manifest.json").write_text(
        json.dumps({"plots": plots_manifest}),
        encoding="utf-8",
    )


VALID_PROPOSAL = """\
## 2. I/O list, including test ports

### 2.2.2 Second reconciliation pass

| Requirement | Where | Verdict |
|---|---|---|
| "Avoid putting unnecessary data dumps into the repository" | Five summary figures are tracked under [`docs/plots/`](../plots/) (`git ls-files` filtered on `*.svg`: 5 as of this pass). | **MET** |

## 7. Open items before this design would be ready for the brief's sign-off bar

10. **The repository's own T1 evidence-tier scorecard is machine-graded, and
    it reads 13 of 22 — stated here because this document had been quoting one
    row of it and not the total (originally 3 of 22 on 2026-09-24).**

    **Update (2026-10-03, later):** So the then-current 3-of-22 grade was the
    grade of the superseded record.

    **Update (2026-11-20, issue #1015):** On 2026-11-20, six rows cited
    evidence that failed and three cited nothing.

    Four things that readout states, each read out of the committed report
    rather than asserted here:

    - **13 of 22 met.** On the committed report, the 13 `met` rows are
      `1 analog`, `2 analog`, `2 digital`, `3 analog`, `3 digital`,
      `5 digital`, `7 digital`, `8 analog`, `8 digital`, `9 analog`,
      `9 digital`, `10 analog`, `10 digital` (including provisional Full
      corner verification on digital across five citations). The remaining 9
      rows stay `unmet`.
    - **Unmet rows split across `check_failed`, `partial_coverage`, and
      `no_evidence`.** On the committed report, **6** `check_failed` rows —
      `1 digital`, `4 analog`, `4 digital`, `6 analog`, `11 analog`,
      `11 digital` — failed; **1** `partial_coverage` row — `5 analog` —
      cites `sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json`
      while carrying 4 declared gaps (`v_ref`, `lsb`, `sampling_cap`,
      `corners`) and 7 unratified DRAFT rows; and **2** `no_evidence` rows —
      `6 digital`, `7 analog` — cite nothing.
    - **Block tier `none`.** `klt signoff` awards no tier.

    **No §4 verdict moves because of this item**, and none is claimed to. A
    13-of-22 T1 grade is not a brief verdict.

13. **Simulation results are now summarized in plots.** Five figures now land
    under [`docs/plots/`](../plots/):
    [`enob-distribution.svg`](../plots/enob-distribution.svg),
    [`cdac-inl-distribution.svg`](../plots/cdac-inl-distribution.svg),
    [`cdac-transfer-spot-check.svg`](../plots/cdac-transfer-spot-check.svg),
    [`bit-trial-settling-corners.svg`](../plots/bit-trial-settling-corners.svg),
    and [`coherent-sine-spectrum.svg`](../plots/coherent-sine-spectrum.svg).
    (Both Monte Carlo series are re-derived from the 40 raw logs rather than
    from the yield report's persisted samples path; that path was a scratch
    file before #912 and is now the committed file
    `sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.samples.json`.)

## 8. Licensing and EDA flow
"""


class TestProposalT1AndPlotsFixtures(unittest.TestCase):
    def _run_on_fixture(self, proposal_text: str, **repo_kwargs) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_fixture_repo(root, **repo_kwargs)
            return check_all(proposal_text, root)

    def test_valid_fixture_passes(self) -> None:
        self.assertEqual(self._run_on_fixture(VALID_PROPOSAL), [])

    def test_stale_item10_heading_fails(self) -> None:
        bad = VALID_PROPOSAL.replace("it reads 13 of 22", "it reads 3 of 22", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("heading states `3 of 22`" in m for m in misses), misses)

    def test_stale_item10_closing_grade_fails(self) -> None:
        bad = VALID_PROPOSAL.replace("13-of-22 T1 grade", "3-of-22 T1 grade", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("closing paragraph states `3-of-22`" in m for m in misses), misses
        )

    def test_stale_present_tense_grade_above_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "So the then-current 3-of-22 grade was",
            "So the 3-of-22 grade above is",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("3-of-22 grade above is" in m for m in misses), misses)

    def test_stale_present_tense_three_cite_nothing_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "and three cited nothing.", "and three cite nothing.", 1
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("three cite nothing" in m for m in misses), misses)

    def test_stale_fifteen_unmet_rows_cite_nothing_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "and three cited nothing.",
            "The other fifteen unmet rows cite nothing at all.",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("fifteen unmet rows cite nothing" in m for m in misses), misses
        )

    def test_wrong_remaining_unmet_count_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "The remaining 9\n      rows stay", "The remaining 8\n      rows stay", 1
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("8 remaining `unmet` rows" in m for m in misses), misses)

    def test_wrong_digital_item5_citation_count_fails(self) -> None:
        bad = VALID_PROPOSAL.replace("across five citations", "across one citation", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("`5 digital` across `one` citations" in m for m in misses), misses
        )

    def test_wrong_partial_coverage_citation_path_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json",
            "sim/comparator-decision/klt-sim/20260906-065109-eedd532/report.json",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("does not name the `5 analog` citation" in m for m in misses), misses
        )

    def test_duplicate_reason_bucket_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "cite nothing.",
            "cite nothing; **2** `no_evidence` rows — `6 digital`, `7 analog` — repeated.",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("repeats `no_evidence`" in m for m in misses), misses)

    def test_wrong_sec222_ls_files_count_fails(self) -> None:
        bad = VALID_PROPOSAL.replace("*.svg`: 5 as of", "*.svg`: 4 as of", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("`git ls-files` readout states 4" in m for m in misses), misses
        )

    def test_wrong_met_row_set_fails(self) -> None:
        bad = VALID_PROPOSAL.replace("`5 digital`, ", "`5 analog`, ", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("met-row enumeration lists" in m for m in misses), misses)

    def test_missing_partial_coverage_bucket_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "and **2** `no_evidence` rows —\n      `6 digital`, `7 analog` —",
            "and **3** `no_evidence` rows —\n      `5 analog`, `6 digital`, `7 analog` —",
            1,
        ).replace("**1** `partial_coverage` row — `5 analog` —", "one partial row", 1)
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any("unmet-row breakdown covers reasons" in m for m in misses), misses
        )
        self.assertTrue(any("states 3 `no_evidence`" in m for m in misses), misses)

    def test_wrong_partial_coverage_gap_list_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "(`v_ref`, `lsb`, `sampling_cap`,\n      `corners`)",
            "(`v_ref`, `lsb`, `sampling_cap`,\n      `power`)",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(any("`5 analog` declared gap" in m for m in misses), misses)

    def test_untracked_disk_svg_mismatch_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_fixture_repo(root)
            (root / "docs" / "plots" / "stray.svg").write_text(
                "<svg/>", encoding="utf-8"
            )
            misses = check_all(VALID_PROPOSAL, root)
        self.assertTrue(any("`docs/plots/*.svg` on disk" in m for m in misses), misses)

    def test_wrong_block_tier_fails(self) -> None:
        misses = self._run_on_fixture(VALID_PROPOSAL, tier="T1")
        self.assertTrue(any("Block tier `none`" in m for m in misses), misses)

    def test_extra_plot_in_manifest_fails(self) -> None:
        misses = self._run_on_fixture(
            VALID_PROPOSAL,
            plot_svgs=[
                "bit-trial-settling-corners.svg",
                "cdac-inl-distribution.svg",
                "cdac-transfer-spot-check.svg",
                "coherent-sine-spectrum.svg",
                "enob-distribution.svg",
                "extra-figure.svg",
            ],
        )
        self.assertTrue(any("Section 2.2.2 states `Five`" in m for m in misses), misses)
        self.assertTrue(
            any("Section 7 item 13 states `Five`" in m for m in misses), misses
        )
        self.assertTrue(
            any("Section 7 item 13 links SVGs" in m for m in misses), misses
        )

    def test_stale_scratch_file_claim_fails(self) -> None:
        bad = VALID_PROPOSAL.replace(
            "rather than\n    from the yield report's persisted samples path; that path was a scratch\n    file before #912",
            "not from the yield report's persisted samples path, which is a scratch file; see",
            1,
        )
        misses = self._run_on_fixture(bad)
        self.assertTrue(
            any(
                "still calls the CDAC yield report's persisted samples path a scratch file"
                in m
                for m in misses
            ),
            misses,
        )

    def test_stale_cdac_samples_filename_fails(self) -> None:
        misses = self._run_on_fixture(
            VALID_PROPOSAL,
            cdac_samples_rel="sim/cdac-array-transfer/yield-reports/20261299-000000-abcdef01.samples.json",
        )
        self.assertTrue(
            any(
                "does not name the committed CDAC yield samples file" in m
                for m in misses
            ),
            misses,
        )


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_t1_scorecard_and_plots_match_the_tree(self) -> None:
        proposal_text = PROPOSAL_PATH.read_text(encoding="utf-8")
        misses = check_all(proposal_text, REPO_ROOT)
        self.assertEqual(
            misses,
            [],
            "Proposal Section 7 T1 scorecard / summary-plot claims disagree with "
            "signoff/t1-report.json or docs/plots/manifest.json:\n- "
            + "\n- ".join(misses),
        )


if __name__ == "__main__":
    unittest.main()
