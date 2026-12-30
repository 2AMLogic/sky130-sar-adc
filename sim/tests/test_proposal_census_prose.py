"""Guard ungated census narrative prose in the Chipalooza proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` carries machine-checked blockquotes
for checks 13, 15, 26, 28, and 30 in ``docs/chipalooza/check_proposal_citations.py``.
Those checks grade only their own fixed blockquote/readout sentences, leaving
adjacent present-tense summaries unguarded when the tree advances:

- Section 4's PVT corner-grid breakdown (directly below check 28's blockquote)
  still described the 2026-09-25 snapshot (eight single-point records, two
  derived no-PVT-point-set records, ten pairs across four rows graded
  UNMEASURED or Informational only), whereas check 28's live census grades 34
  non-full-grid pairs (29 subset-grid + 5 no-PVT-point-set) across 9 rows,
  including two RATIFIED MET rows that also cite full-grid records.
- Section 4's "Reproducing this table" rationale still stated present-tense
  Check 13 (`≈ 0.108 mm²`) and Check 15 (`all ten records ... DR-001 and
  DR-003 accepted, the other eight proposed`) figures from September 2026,
  whereas the composed area is `0.112 mm²` and `spec/decision-records/` holds
  30 records (`DR-001`, `DR-003`, `DR-022` accepted; 27 proposed).
- Section 8's provenance and renderer narrative (below checks 26 and 30)
  accounted for only two of the five unpinned `sim/` records, still called
  `layout/top-glue/` and `layout/halflsb-offset/` "the tenth" and "the
  eleventh" entry points after #782 lowered the total to 10, and still stated
  in present tense `34 of 67` and `9 of 9` beside the live `84 of 122` /
  `10 of 10` censuses.

This module guards those narrative summaries dynamically against the live tree
without adding a 39th ``check_*`` function to the frozen citation gate
(``docs/citation-gate.md``). Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import contextlib
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHIPALOOZA_DIR = REPO_ROOT / "docs" / "chipalooza"
if str(CHIPALOOZA_DIR) not in sys.path:
    sys.path.insert(0, str(CHIPALOOZA_DIR))

import check_proposal_citations as checker

if __package__:
    from .proposal_text import visible_text
else:
    from proposal_text import visible_text

PROPOSAL_PATH = CHIPALOOZA_DIR / "challenge-4-proposal.md"

SECTION_RE_TEMPLATE = r"^##[ \t]+{num}\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)"

SUBSET_JUSTIFICATION_RE = re.compile(r"subset[- ]corner\s+justification", re.IGNORECASE)
LEADING_VERDICT_RE = re.compile(
    r"^\*\*(MET|UNMET|PARTIAL|UNMEASURED|Informational only)\b"
)

CORNER_BREAKDOWN_BLOCK_RE = re.compile(
    r"\*\*No cited record hides this — the sentence above them did\.\*\*(.*?)(?=The verdict column below|\Z)",
    re.DOTALL,
)
CORNER_LEAD_RE = re.compile(
    r"Across\s+the\s+\*\*(?P<nonfull>\d+)\*\*\s+non-full-grid\s+pairs\s+"
    r"\(\*\*(?P<subset>\d+)\*\*\s+subset-grid\s+and\s+\*\*(?P<unstated>\d+)\*\*\s+declaring\s+no\s+PVT\s+point\s+set\)\s+"
    r"across\s+\*\*(?P<rows>\d+)\*\*\s+rows\b",
    re.IGNORECASE,
)
CORNER_SUBSET_SHAPES_RE = re.compile(
    r"(?P<one>\d+)\s+single-point,\s+(?P<two>\d+)\s+two-point,\s+and\s+(?P<four>\d+)\s+four-point",
    re.IGNORECASE,
)
CORNER_JUST_SPLIT_RE = re.compile(
    r"\*\*(?P<with_j>\d+)\*\*\s+of\s+the\s+(?P<total>\d+)\s+subset-grid\s+records?\s+carry\s+a\s+`Subset-corner\s+justification`\s+header"
    r".*?\bthe\s+other\s+\*\*(?P<without_j>\d+)\*\*",
    re.IGNORECASE | re.DOTALL,
)
CORNER_UNSTATED_CAMPAIGN_RE = re.compile(
    r"\*\*(?P<count>\d+)\*\*\s+`sim/(?P<campaign>[a-z0-9-]+)/`"
)
CORNER_ROW_BULLET_RE = re.compile(
    r"^[ \t]*-[ \t]+\*\*(?P<row>[^*\n]+?)\*\*\s+\((?:\*\*)?(?P<count>\d+)(?:\*\*)?\s+pairs?\)"
    r"(?P<body>.*?)(?=^[ \t]*-[ \t]+\*\*|^[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
CORNER_RECORD_GROUP_RE = re.compile(
    r"(?:(?P<points>single|two|four)-point\s+records?"
    r"|records?\s+without\s+a\s+declared\s+PVT\s+point\s+set)"
    r"\s+\((?P<records>[^)]*)\)",
    re.IGNORECASE,
)
CORNER_POINT_COUNTS = {"single": 1, "two": 2, "four": 4, "": 0}
CORNER_CLOSING_SUMMARY_RE = re.compile(
    r"Across\s+those\s+\*\*(?P<rows>\d+)\*\*\s+rows\s+carrying\s+the\s+\*\*(?P<nonfull>\d+)\*\*\s+non-full-grid\s+pairs:\s+"
    r"\*\*(?P<unm_info>\d+)\*\*\s+are\s+graded\s+UNMEASURED\s+or\s+Informational\s+only,\s+"
    r"\*\*(?P<unmet>\d+)\*\*\s+is\s+graded\s+UNMET,\s+"
    r"\*\*(?P<draft_met>\d+)\*\*\s+is\s+a\s+DRAFT\s+descriptive\s+row\s+graded\s+MET,\s+and\s+"
    r"\*\*(?P<rat_met>\d+)\*\*\s+are\s+RATIFIED\s+rows\s+graded\s+MET"
    r"(?:\s*\((?P<named>[^)]*)\))?",
    re.IGNORECASE,
)
CORNER_REPEAT_UNSTATED_RE = re.compile(
    r"The\s+\*\*(?P<count>\d+)\*\*\s+records\s+declaring\s+no\s+PVT\s+point\s+set\s+of\s+their\s+own\s+are\b",
    re.IGNORECASE,
)
CORNER_REPEAT_PAIRS_RE = re.compile(
    r"Which\s+rows\s+those\s+\*\*(?P<count>\d+)\*\*\s+pairs\s+sit\s+under\b",
    re.IGNORECASE,
)
# A record stamp as a bullet names it: bare, or as a link/path stem (with the
# optional `-sdf`-style suffix that the evidence-path grammar also accepts).
BULLET_STAMP_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]+(?:-[a-z][a-z0-9-]*(?=\.md\b))?")
# Only the visible label of a Markdown link belongs to the enumeration.
BULLET_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# A link presented as a record identifier must open the record it displays.
BULLET_LINK_TARGET_RE = re.compile(r"\[(?P<label>[^\]]*)\]\((?P<dest>[^)]*)\)")
SEC8_RECORD_PATH_RE = re.compile(
    r"(?:sim/[A-Za-z0-9._-]+/records/[A-Za-z0-9._-]+\.md"
    r"|layout/[A-Za-z0-9._-]+/(?:reports|erc-reports)/[A-Za-z0-9._-]+/record\.md)"
)
STALE_CORNER_PROSE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\bEach\s+of\s+the\s+eight\s+single-point\s+records\b", re.IGNORECASE
        ),
        "stale 'Each of the eight single-point records' present-tense claim",
    ),
    (
        re.compile(
            r"\bWhich\s+rows\s+the\s+ten\s+pairs\s+sit\s+under\b", re.IGNORECASE
        ),
        "stale 'Which rows the ten pairs sit under' lead",
    ),
    (
        re.compile(
            r"\bthe\s+four\s+rows\s+carrying\s+those\s+ten\s+pairs\b", re.IGNORECASE
        ),
        "stale 'the four rows carrying those ten pairs' verdict summary",
    ),
    (
        re.compile(
            r"\bthe\s+two\s+that\s+declare\s+no\s+PVT\s+point\s+set\s+of\s+their\s+own\s+are\b",
            re.IGNORECASE,
        ),
        "stale 'the two that declare no PVT point set of their own are' present-tense claim",
    ),
]

CHECK13_PARAGRAPH_RE = re.compile(
    r"\*\*No\s+verdict\s+moves\s+because\s+of\s+check\s+13\s+either\*\*:(.*?)(?=\n\n|\Z)",
    re.DOTALL,
)
CHECK13_PRESENT_AREA_RE = re.compile(
    r"\bthe\s+Area\s+readout\s+above\s+now\s+states\s+"
    r"\*\*(?P<w>\d+\.\d{3})\*\*\s*µm\s*×\s*\*\*(?P<h>\d+\.\d{3})\*\*\s*µm\s*≈\s*\*\*(?P<area>\d+\.\d{3})\*\*\s*mm²",
    re.IGNORECASE,
)
STALE_CHECK13_PRESENT_RE = re.compile(
    r"\bthe\s+readout\s+states\s+the\s+same\s+bounding\s+box\s+and\s+the\s+same\s+≈\s*(?P<area>\d+\.\d{3})\s*mm²",
    re.IGNORECASE,
)

CHECK15_PARAGRAPH_RE = re.compile(
    r"\*\*Check\s+15\s+gates\s+the\s+Status\s+column's\s+upstream\*\*(.*?)(?=\n###[ \t]|\Z)",
    re.DOTALL,
)
CHECK15_DR_SUMMARY_RE = re.compile(
    r"`spec/decision-records/`\s+holds\s+\*\*(?P<total>\d+)\*\*\s+decision\s+records:\s+"
    r"\*\*(?P<accepted>\d+)\*\*\s+`accepted`\s+\((?P<acc_list>[^)]+)\)\s+and\s+"
    r"\*\*(?P<proposed>\d+)\*\*\s+`proposed`",
    re.IGNORECASE,
)
STALE_CHECK15_TEN_RE = re.compile(
    r"\ball\s+ten\s+records\s+report\s+the\s+same\s+statuses\b",
    re.IGNORECASE,
)
DR_NUM_RE = re.compile(r"\bDR-\d+\b")

SEC8_SHORTFALL_PARAGRAPH_RE = re.compile(
    r"\*\*Current\s+shortfall\s+breakdown\b.*?\*\*(?P<body>.*?)(?=\n[ \t]*\n|\Z)",
    re.DOTALL,
)
SEC8_SHORTFALL_SUMMARY_RE = re.compile(
    r"Currently\s+\*\*(?P<sim_short>\d+)\*\*\s+of\s+the\s+\*\*(?P<sim_total>\d+)\*\*\s+`sim/`\s+records\s+"
    r"fall\s+short\s+of\s+the\s+first\s+column:\s+"
    r"\*\*(?P<non_ng>\d+)\*\*\s+non-ngspice\s+(?:digital\s+)?records\s+\((?P<non_ng_paths>[^)]*)\)\s+plus\s+"
    r"\*\*(?P<ng_unpinned>\d+)\*\*\s+ngspice\s+record(?:s)?\s+without\s+a\s+40-hex\s+commit\s+"
    r"\((?P<unpinned_ng_paths>`[^`\n]+`(?:,?\s+(?:and\s+)?`[^`\n]+`)*)\)\.\s+"
    r"\*\*(?P<ng_pinned>\d+)\*\*\s+of\s+\*\*(?P<ng_total>\d+)\*\*\s+ngspice\s+records\s+are\s+pinned\.\s+"
    r"on\s+the\s+`layout/`\s+side,\s+\*\*(?P<no_klt>\d+)\*\*\s+of\s+\*\*(?P<lay_total>\d+)\*\*\s+records?\s+"
    r"names?\s+no\s+`klt`\s+version\s+\((?P<no_klt_paths>[^)]*)\)\s+and\s+\*\*(?P<no_pdk>\d+)\*\*\s+of\s+(?P<lay_total2>\d+)\s+"
    r"name\s+no\s+40-hex\s+`open_pdks`\s+commit\s+across\s+\*\*(?P<flows>\d+)\*\*\s+flows",
    re.IGNORECASE | re.DOTALL,
)
SEC8_TWO_CENSUSES_RE = re.compile(
    r"\*\*The\s+two\s+censuses\s+above\s+are\s+deliberately\s+not\s+the\s+same\s+number.*?\*\*(.*?)(?=\n[ \t]*\*\*That\s+retirement|\Z)",
    re.DOTALL,
)
SEC8_CURRENT_COMPARISON_RE = re.compile(
    r"the\s+live\s+\*\*(?P<lay_pdk>\d+)\s+of\s+(?P<lay_total>\d+)\*\*\s+figure\s+"
    r"\(\*\*(?P<lay_short>\d+)\*\*\s+pre-#420\s*/\s*pre-rebase\s+historical\s+records\s+still\s+naming\s+none\)\s+"
    r"sits\s+beside\s+a\s+renderer\s+census\s+reading\s+\*\*(?P<rend_pin>\d+)\s+of\s+(?P<rend_total>\d+)\*\*",
    re.IGNORECASE,
)
STALE_SEC8_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\bthe\s+\*\*34\s+of\s+67\*\*\s+figure\s+is\s+a\s+statement\s+about\s+history\b",
            re.IGNORECASE,
        ),
        "stale undated present-tense '34 of 67' layout provenance figure",
    ),
    (
        re.compile(
            r"\bwhile\s+the\s+renderer\s+census\s+reads\s+9\s+of\s+9\b", re.IGNORECASE
        ),
        "stale present-tense 'renderer census reads 9 of 9'",
    ),
    (
        re.compile(r"\bThe\s+tenth\s+entry\s+point\s+is\b"),
        "stale present-tense 'The tenth entry point is' (post-#782 total is not 11)",
    ),
    (
        re.compile(r"\bThe\s+eleventh\s+is\b"),
        "stale present-tense 'The eleventh is' (post-#782 total is not 11)",
    ),
]


@contextlib.contextmanager
def _checker_repo_root(repo_root: Path):
    prev = checker.REPO_ROOT
    checker.REPO_ROOT = repo_root
    try:
        yield
    finally:
        checker.REPO_ROOT = prev


def section_match(proposal_text: str, section_num: int) -> re.Match[str]:
    visible = visible_text(proposal_text)
    pattern = re.compile(
        SECTION_RE_TEMPLATE.format(num=section_num), re.MULTILINE | re.DOTALL
    )
    match = pattern.search(visible)
    if not match:
        raise AssertionError(
            f"proposal has no visible Section {section_num} (`## {section_num}. ...`)"
        )
    return match


def section_body(proposal_text: str, section_num: int) -> str:
    return section_match(proposal_text, section_num).group(1)


def _normalize_row_name(raw: str) -> str:
    cleaned = raw.replace("**", "").replace("`", "").strip()
    return re.sub(r"\s+", " ", cleaned)


def load_corner_grid_state(proposal_text: str, repo_root: Path) -> dict:
    with _checker_repo_root(repo_root):
        grid = checker.stated_corner_grid(proposal_text)
        if grid is None:
            raise AssertionError("proposal states no Section 4 corner grid")
        required = set(
            checker.oat_grid(
                "tt", 27.0, 1.8, grid["process"], grid["temps"], grid["supplies"]
            )
        )
        subset_count = 0
        unstated_count = 0
        subset_by_points: Counter[int] = Counter()
        with_justification = 0
        without_justification = 0
        unstated_by_campaign: Counter[str] = Counter()
        nonfull_by_row: dict[str, dict] = {}

        for _line_number, row in checker.spec_table_rows(proposal_text):
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(cells) < 5:
                continue
            row_name = _normalize_row_name(cells[0])
            status_cell = cells[2]
            verdict_cell = cells[3]
            verdict_match = LEADING_VERDICT_RE.search(verdict_cell)
            verdict_kind = verdict_match.group(1) if verdict_match else "UNKNOWN"
            # The leading word only: "DRAFT (not ratified ...)" is a draft row.
            status_kind = checker._status_kind(status_cell)
            is_ratified = status_kind == "RATIFIED"
            is_draft = status_kind == "DRAFT"

            cited_records: set[Path] = set()
            row_records_by_points: dict[int, set[str]] = {}
            row_subset = 0
            row_unstated = 0
            row_full = 0
            for cite in checker.EVIDENCE_PATH_RE.finditer(row):
                if cite.group("top") != "sim":
                    continue
                block, stamp = cite.group("block"), cite.group("stamp")
                record = Path("sim", block, "records", f"{stamp}.md")
                if record in cited_records:
                    continue
                cited_records.add(record)
                body = checker._sim_record_text(block, stamp)
                declared = (
                    checker.declared_pvt_points(body) if body is not None else None
                )
                if declared is None:
                    unstated_count += 1
                    row_unstated += 1
                    unstated_by_campaign[block] += 1
                    row_records_by_points.setdefault(0, set()).add(stamp)
                    continue
                if "coordinates" in declared:
                    covers = required <= declared["coordinates"]
                else:
                    covers = all(
                        declared[k] == grid[k]
                        for k in ("points", "process", "temps", "supplies")
                    )
                if covers:
                    row_full += 1
                    continue
                subset_count += 1
                row_subset += 1
                points = int(declared["points"])
                row_records_by_points.setdefault(points, set()).add(stamp)
                subset_by_points[points] += 1
                if body is not None and SUBSET_JUSTIFICATION_RE.search(body):
                    with_justification += 1
                else:
                    without_justification += 1

            row_nonfull = row_subset + row_unstated
            if row_nonfull > 0:
                nonfull_by_row[row_name] = {
                    "nonfull": row_nonfull,
                    "subset": row_subset,
                    "unstated": row_unstated,
                    "verdict": verdict_kind,
                    "ratified": is_ratified,
                    "draft": is_draft,
                    "records_by_points": row_records_by_points,
                    "cited_records": cited_records,
                    "full_cited": row_full,
                }

    verdict_buckets = Counter()
    for info in nonfull_by_row.values():
        v = info["verdict"]
        if v in ("UNMEASURED", "Informational only"):
            verdict_buckets["unmeasured_or_info"] += 1
        elif v == "UNMET":
            verdict_buckets["unmet"] += 1
        elif v == "MET" and info["ratified"]:
            verdict_buckets["ratified_met"] += 1
        elif v == "MET" and info["draft"]:
            verdict_buckets["draft_met"] += 1
        else:
            verdict_buckets[f"other:{v}"] += 1

    return {
        "subset": subset_count,
        "unstated": unstated_count,
        "nonfull": subset_count + unstated_count,
        "subset_by_points": dict(subset_by_points),
        "with_justification": with_justification,
        "without_justification": without_justification,
        "unstated_by_campaign": dict(unstated_by_campaign),
        "nonfull_by_row": nonfull_by_row,
        "verdict_buckets": dict(verdict_buckets),
    }


def load_repro_summary_state(repo_root: Path) -> dict:
    with _checker_repo_root(repo_root):
        area = checker.area_readout("sar-adc-top")
        if area is None:
            raise AssertionError(
                "layout/sar-adc-top/reports/LATEST has no readable area readout"
            )
        records = checker.decision_records()
        accepted: list[str] = []
        proposed: list[str] = []
        other: list[tuple[str, str | None]] = []
        for name in sorted(records):
            status = checker.decision_record_status(name)
            m = checker.DECISION_RECORD_FILE_RE.fullmatch(name)
            num = f"DR-{m.group('number')}" if m else name
            if status == "accepted":
                accepted.append(num)
            elif status == "proposed":
                proposed.append(num)
            else:
                other.append((num, status))
    return {
        "area_width_um": f"{area['width']:.3f}",
        "area_height_um": f"{area['height']:.3f}",
        "area_mm2": f"{area['area_mm2']:.3f}",
        "dr_total": len(records),
        "dr_accepted": accepted,
        "dr_proposed_count": len(proposed),
        "dr_other": other,
    }


def load_provenance_state(repo_root: Path) -> dict:
    with _checker_repo_root(repo_root):
        prov = checker.provenance_census()
        rend = checker.renderer_census()
        sim_paths = sorted(repo_root.glob(checker.PROVENANCE_SIM_GLOB))
        ng_total = 0
        ng_pinned = 0
        non_ng_paths: set[str] = set()
        unpinned_ng_paths: set[str] = set()
        no_klt_paths: set[str] = set()
        for p in sim_paths:
            txt = p.read_text(encoding="utf-8")
            rel = p.relative_to(repo_root).as_posix()
            has_ng = bool(checker.PROVENANCE_NGSPICE_RE.search(txt))
            has_pdk = checker._names_pdk_commit(txt)
            if has_ng:
                ng_total += 1
                if has_pdk:
                    ng_pinned += 1
                else:
                    unpinned_ng_paths.add(rel)
            else:
                non_ng_paths.add(rel)
        for p in sorted(
            q for glob in checker.PROVENANCE_LAYOUT_GLOBS for q in repo_root.glob(glob)
        ):
            if not checker.PROVENANCE_KLT_RE.search(p.read_text(encoding="utf-8")):
                no_klt_paths.add(p.relative_to(repo_root).as_posix())
    return {
        "sim_total": prov["sim_records"],
        "sim_pinned": prov["sim_pinned"],
        "sim_shortfall": prov["sim_records"] - prov["sim_pinned"],
        "sim_non_ngspice": len(non_ng_paths),
        "sim_ngspice_total": ng_total,
        "sim_ngspice_pinned": ng_pinned,
        "sim_ngspice_unpinned": len(unpinned_ng_paths),
        "layout_total": prov["layout_records"],
        "layout_klt": prov["layout_klt"],
        "layout_no_klt": prov["layout_records"] - prov["layout_klt"],
        "layout_pdk": prov["layout_pdk"],
        "layout_no_pdk": prov["layout_records"] - prov["layout_pdk"],
        "layout_unpinned_flows": len(prov["unpinned"]),
        "renderer_pinning": rend["pinning"],
        "renderer_total": rend["entry_points"],
        "non_ng_paths": non_ng_paths,
        "unpinned_ng_paths": unpinned_ng_paths,
        "no_klt_paths": no_klt_paths,
    }


def check_section4_corner_grid_prose(proposal_text: str, state: dict) -> list[str]:
    sec4 = section_body(proposal_text, 4)
    misses: list[str] = []
    block_match = CORNER_BREAKDOWN_BLOCK_RE.search(sec4)
    if not block_match:
        return ["Section 4 is missing the corner-grid non-full-grid breakdown block"]
    block = block_match.group(1)

    for pat, label in STALE_CORNER_PROSE_PATTERNS:
        if pat.search(block):
            misses.append(f"Section 4 corner-grid breakdown carries {label}")

    lead = CORNER_LEAD_RE.search(block)
    if not lead:
        misses.append(
            "Section 4 corner-grid breakdown lacks the reconciled lead sentence "
            "`Across the **<N>** non-full-grid pairs (**<S>** subset-grid and **<U>** declaring no PVT point set) across **<R>** rows`"
        )
    else:
        stated_nonfull = int(lead.group("nonfull"))
        stated_subset = int(lead.group("subset"))
        stated_unstated = int(lead.group("unstated"))
        stated_rows = int(lead.group("rows"))
        expected = (
            state["nonfull"],
            state["subset"],
            state["unstated"],
            len(state["nonfull_by_row"]),
        )
        if (stated_nonfull, stated_subset, stated_unstated, stated_rows) != expected:
            misses.append(
                f"Section 4 corner-grid lead states {stated_nonfull} non-full-grid "
                f"({stated_subset} subset + {stated_unstated} unstated) across {stated_rows} rows, "
                f"but the table has {expected[0]} ({expected[1]} subset + {expected[2]} unstated) "
                f"across {expected[3]} rows"
            )

    shapes = CORNER_SUBSET_SHAPES_RE.search(block)
    if not shapes:
        misses.append(
            "Section 4 corner-grid breakdown does not state the subset-grid point-count split "
            "`<N1> single-point, <N2> two-point, and <N4> four-point`"
        )
    else:
        by_pts = state["subset_by_points"]
        actual_shapes = (by_pts.get(1, 0), by_pts.get(2, 0), by_pts.get(4, 0))
        stated_shapes = (
            int(shapes.group("one")),
            int(shapes.group("two")),
            int(shapes.group("four")),
        )
        if stated_shapes != actual_shapes or sum(actual_shapes) != state["subset"]:
            misses.append(
                f"Section 4 corner-grid subset-point split states {stated_shapes}, "
                f"but live subset records break down as {by_pts} (total {state['subset']})"
            )

    just = CORNER_JUST_SPLIT_RE.search(block)
    if not just:
        misses.append(
            "Section 4 corner-grid breakdown does not state how many subset-grid records carry "
            "a `Subset-corner justification` header vs the other records"
        )
    else:
        stated_j = (
            int(just.group("with_j")),
            int(just.group("total")),
            int(just.group("without_j")),
        )
        actual_j = (
            state["with_justification"],
            state["subset"],
            state["without_justification"],
        )
        if stated_j != actual_j:
            misses.append(
                f"Section 4 corner-grid `Subset-corner justification` split states "
                f"{stated_j[0]} of {stated_j[1]} (other {stated_j[2]}), "
                f"but live records have {actual_j[0]} of {actual_j[1]} (other {actual_j[2]})"
            )

    lead_area = block.split("\n- **", 1)[0]
    stated_unstated_campaigns = {
        m.group("campaign"): int(m.group("count"))
        for m in CORNER_UNSTATED_CAMPAIGN_RE.finditer(lead_area)
    }
    if stated_unstated_campaigns != state["unstated_by_campaign"]:
        misses.append(
            f"Section 4 corner-grid no-PVT-point-set campaign breakdown states "
            f"{stated_unstated_campaigns}, expected {state['unstated_by_campaign']}"
        )

    for regex, key, label in (
        (CORNER_REPEAT_UNSTATED_RE, "unstated", "no-PVT-point-set record count"),
        (CORNER_REPEAT_PAIRS_RE, "nonfull", "non-full-grid pair count"),
    ):
        repeat = regex.search(block)
        if not repeat:
            misses.append(
                f"Section 4 corner-grid breakdown lacks its repeated {label} sentence"
            )
        elif int(repeat.group("count")) != state[key]:
            misses.append(
                f"Section 4 corner-grid repeated {label} states "
                f"{repeat.group('count')}, but the table has {state[key]}"
            )

    stated_bullets: dict[str, int] = {}
    duplicate_rows: list[str] = []
    bullets = list(CORNER_ROW_BULLET_RE.finditer(block))
    for bullet in bullets:
        row_name = _normalize_row_name(bullet["row"])
        if row_name in stated_bullets:
            duplicate_rows.append(row_name)
        stated_bullets[row_name] = int(bullet["count"])
    if duplicate_rows:
        misses.append(
            f"Section 4 corner-grid breakdown lists duplicate row bullet(s): {duplicate_rows}"
        )

    expected_bullets = {
        name: info["nonfull"] for name, info in state["nonfull_by_row"].items()
    }
    for row_name, exp_count in sorted(expected_bullets.items()):
        if row_name not in stated_bullets:
            misses.append(
                f"Section 4 corner-grid breakdown omits row `{row_name}` (expected {exp_count} pair(s))"
            )
        elif stated_bullets[row_name] != exp_count:
            misses.append(
                f"Section 4 corner-grid breakdown states `{row_name}` ({stated_bullets[row_name]}), "
                f"expected {exp_count}"
            )
    for row_name in sorted(stated_bullets):
        if row_name not in expected_bullets:
            misses.append(
                f"Section 4 corner-grid breakdown lists unexpected row `{row_name}` "
                f"({stated_bullets[row_name]}), which has 0 non-full-grid pairs"
            )

    doc = checker.REPO_ROOT / PROPOSAL_PATH.relative_to(REPO_ROOT)
    for bullet in bullets:
        row = _normalize_row_name(bullet["row"])
        info = state["nonfull_by_row"].get(row)
        if info is None or "cited_records" not in info:
            continue
        cited_records = info["cited_records"]
        for link in BULLET_LINK_TARGET_RE.finditer(bullet["body"]):
            label = link["label"].strip("` ")
            if not BULLET_STAMP_RE.search(label):
                continue  # descriptive cross-reference, not a record identifier
            dest = link["dest"].strip()
            target = checker._resolve(doc, dest)
            if not any(
                label in (record.stem, record.as_posix())
                and target == checker.REPO_ROOT / record
                for record in cited_records
            ):
                misses.append(
                    f"Section 4 corner-grid bullet `{row}` links `{label}` "
                    f"to `{dest}`, which is not that record"
                )
        body = BULLET_LINK_RE.sub(r"\1", bullet["body"])
        named = set(BULLET_STAMP_RE.findall(body))
        foreign = sorted(named - {record.stem for record in cited_records})
        if foreign:
            misses.append(
                f"Section 4 corner-grid bullet `{row}` names record(s) {foreign} that the row does not cite"
            )
        stated_by_points: dict[int, set[str]] = {}
        for group in CORNER_RECORD_GROUP_RE.finditer(body):
            points = CORNER_POINT_COUNTS[(group["points"] or "").lower()]
            stated_by_points.setdefault(points, set()).update(
                BULLET_STAMP_RE.findall(group["records"])
            )
        unclassified = named - set().union(*stated_by_points.values())
        if unclassified:
            misses.append(
                f"Section 4 corner-grid bullet `{row}` names records outside its coverage lists "
                f"{sorted(unclassified)}"
            )
        expected_by_points = info["records_by_points"]
        for points in sorted(stated_by_points.keys() | expected_by_points.keys()):
            stated = stated_by_points.get(points, set())
            expected = expected_by_points.get(points, set())
            if stated != expected:
                label = (
                    f"{points} PVT point(s)" if points else "no declared PVT point set"
                )
                misses.append(
                    f"Section 4 corner-grid bullet `{row}` lists {sorted(stated)} under "
                    f"{label}, expected {sorted(expected)}"
                )

    closing = CORNER_CLOSING_SUMMARY_RE.search(block)
    if not closing:
        misses.append(
            "Section 4 corner-grid breakdown lacks the reconciled verdict-class closing summary"
        )
    else:
        vb = state["verdict_buckets"]
        stated_closing = (
            int(closing.group("rows")),
            int(closing.group("nonfull")),
            int(closing.group("unm_info")),
            int(closing.group("unmet")),
            int(closing.group("draft_met")),
            int(closing.group("rat_met")),
        )
        expected_closing = (
            len(state["nonfull_by_row"]),
            state["nonfull"],
            vb.get("unmeasured_or_info", 0),
            vb.get("unmet", 0),
            vb.get("draft_met", 0),
            vb.get("ratified_met", 0),
        )
        if stated_closing != expected_closing or sum(expected_closing[2:]) != len(
            state["nonfull_by_row"]
        ):
            misses.append(
                f"Section 4 corner-grid closing summary states {stated_closing}, "
                f"expected {expected_closing} (verdict buckets: {vb})"
            )
        if closing.group("named") is not None:
            named_rows = {
                _normalize_row_name(n)
                for n in re.findall(r"`([^`]+)`", closing.group("named"))
            }
            ratified_met = {
                name
                for name, info in state["nonfull_by_row"].items()
                if info["verdict"] == "MET" and info["ratified"]
            }
            if named_rows != ratified_met:
                misses.append(
                    f"Section 4 corner-grid closing summary names {sorted(named_rows)} "
                    f"as the RATIFIED rows graded MET, expected {sorted(ratified_met)}"
                )
            if re.search(r"\bfull\b", closing.group("named"), re.IGNORECASE):
                unbacked = sorted(
                    name
                    for name in named_rows & ratified_met
                    if not state["nonfull_by_row"][name].get("full_cited")
                )
                if unbacked:
                    misses.append(
                        f"Section 4 corner-grid closing summary claims full-grid backing "
                        f"for {unbacked}, but those rows cite no full-grid record"
                    )

    return misses


def check_section4_repro_prose(proposal_text: str, state: dict) -> list[str]:
    sec4 = section_body(proposal_text, 4)
    misses: list[str] = []

    c13_match = CHECK13_PARAGRAPH_RE.search(sec4)
    if not c13_match:
        misses.append("Section 4 Check 13 closing paragraph not found")
    else:
        c13_text = c13_match.group(1)
        stale_c13 = STALE_CHECK13_PRESENT_RE.search(c13_text)
        if stale_c13 and stale_c13.group("area") != state["area_mm2"]:
            misses.append(
                f"Section 4 Check 13 paragraph states in present tense `{stale_c13.group('area')} mm²`, "
                f"but current composed area is `{state['area_mm2']} mm²`"
            )
        curr_c13 = CHECK13_PRESENT_AREA_RE.search(c13_text)
        if not curr_c13:
            misses.append(
                "Section 4 Check 13 paragraph does not state the current live composed extent "
                "`the Area readout above now states **<W>** µm × **<H>** µm ≈ **<A>** mm²`"
            )
        else:
            stated_dims = (
                curr_c13.group("w"),
                curr_c13.group("h"),
                curr_c13.group("area"),
            )
            actual_dims = (
                state["area_width_um"],
                state["area_height_um"],
                state["area_mm2"],
            )
            if stated_dims != actual_dims:
                misses.append(
                    f"Section 4 Check 13 paragraph states {stated_dims}, "
                    f"expected live composed area {actual_dims}"
                )

    c15_match = CHECK15_PARAGRAPH_RE.search(sec4)
    if not c15_match:
        misses.append("Section 4 Check 15 paragraph not found")
    else:
        c15_text = c15_match.group(1)
        if STALE_CHECK15_TEN_RE.search(c15_text):
            misses.append(
                "Section 4 Check 15 paragraph still carries present-tense `all ten records report the same statuses`"
            )
        dr_sum = CHECK15_DR_SUMMARY_RE.search(c15_text)
        if not dr_sum:
            misses.append(
                "Section 4 Check 15 paragraph does not state the live `spec/decision-records/` census "
                "`holds **<T>** decision records: **<A>** `accepted` (<DRs>) and **<P>** `proposed``"
            )
        else:
            stated_total = int(dr_sum.group("total"))
            stated_acc = int(dr_sum.group("accepted"))
            stated_prop = int(dr_sum.group("proposed"))
            stated_acc_list = sorted(DR_NUM_RE.findall(dr_sum.group("acc_list")))
            expected_acc_list = sorted(state["dr_accepted"])
            if state["dr_other"] or (stated_total, stated_acc, stated_prop) != (
                state["dr_total"],
                len(expected_acc_list),
                state["dr_proposed_count"],
            ):
                misses.append(
                    f"Section 4 Check 15 summary states {stated_total} records "
                    f"({stated_acc} accepted, {stated_prop} proposed), "
                    f"but `spec/decision-records/` has {state['dr_total']} "
                    f"({len(expected_acc_list)} accepted, {state['dr_proposed_count']} proposed, "
                    f"other={state['dr_other']})"
                )
            if stated_acc_list != expected_acc_list:
                misses.append(
                    f"Section 4 Check 15 summary lists accepted records {stated_acc_list}, "
                    f"expected {expected_acc_list}"
                )

    return misses


def check_section8_provenance_prose(proposal_text: str, state: dict) -> list[str]:
    sec8 = section_body(proposal_text, 8)
    misses: list[str] = []

    for pat, label in STALE_SEC8_PATTERNS:
        if pat.search(sec8):
            misses.append(f"Section 8 carries {label}")

    paragraph = SEC8_SHORTFALL_PARAGRAPH_RE.search(sec8)
    shortfall = (
        SEC8_SHORTFALL_SUMMARY_RE.search(paragraph["body"]) if paragraph else None
    )
    if not shortfall:
        misses.append(
            "Section 8 does not state the reconciled shortfall breakdown for both `sim/` "
            "(non-ngspice + unpinned ngspice) and `layout/` (no-klt + no-pdk across flows)"
        )
    else:
        stated_sf = (
            int(shortfall.group("sim_short")),
            int(shortfall.group("sim_total")),
            int(shortfall.group("non_ng")),
            int(shortfall.group("ng_unpinned")),
            int(shortfall.group("ng_pinned")),
            int(shortfall.group("ng_total")),
            int(shortfall.group("no_klt")),
            int(shortfall.group("lay_total")),
            int(shortfall.group("no_pdk")),
            int(shortfall.group("lay_total2")),
            int(shortfall.group("flows")),
        )
        expected_sf = (
            state["sim_shortfall"],
            state["sim_total"],
            state["sim_non_ngspice"],
            state["sim_ngspice_unpinned"],
            state["sim_ngspice_pinned"],
            state["sim_ngspice_total"],
            state["layout_no_klt"],
            state["layout_total"],
            state["layout_no_pdk"],
            state["layout_total"],
            state["layout_unpinned_flows"],
        )
        if stated_sf != expected_sf:
            misses.append(
                f"Section 8 shortfall summary states {stated_sf}, expected {expected_sf}"
            )

        for group, label in (
            ("non_ng_paths", "non-ngspice digital"),
            ("unpinned_ng_paths", "ngspice without a 40-hex commit"),
            ("no_klt_paths", "layout without a klt version"),
        ):
            named_paths = set(SEC8_RECORD_PATH_RE.findall(shortfall[group]))
            if named_paths != state[group]:
                misses.append(
                    f"Section 8 shortfall paragraph names {sorted(named_paths)} as records "
                    f"{label}, expected {sorted(state[group])}"
                )

    two_c = SEC8_TWO_CENSUSES_RE.search(sec8)
    if not two_c:
        misses.append("Section 8 'The two censuses above' paragraph not found")
    else:
        cmp_match = SEC8_CURRENT_COMPARISON_RE.search(two_c.group(1))
        if not cmp_match:
            misses.append(
                "Section 8 'The two censuses above' paragraph lacks the reconciled live "
                "layout-vs-renderer comparison (`the live **<P> of <T>** figure (**<U>** "
                "pre-#420 / pre-rebase historical records still naming none) sits beside a "
                "renderer census reading **<RP> of <RT>**`)"
            )
        else:
            stated_cmp = (
                int(cmp_match.group("lay_pdk")),
                int(cmp_match.group("lay_total")),
                int(cmp_match.group("lay_short")),
                int(cmp_match.group("rend_pin")),
                int(cmp_match.group("rend_total")),
            )
            expected_cmp = (
                state["layout_pdk"],
                state["layout_total"],
                state["layout_no_pdk"],
                state["renderer_pinning"],
                state["renderer_total"],
            )
            if stated_cmp != expected_cmp:
                misses.append(
                    f"Section 8 two-census comparison states {stated_cmp}, expected {expected_cmp}"
                )

    return misses


def check_proposal_census_prose(proposal_text: str, repo_root: Path) -> list[str]:
    corner_state = load_corner_grid_state(proposal_text, repo_root)
    with _checker_repo_root(repo_root.resolve()):
        misses = check_section4_corner_grid_prose(proposal_text, corner_state)
    misses.extend(
        check_section4_repro_prose(proposal_text, load_repro_summary_state(repo_root))
    )
    misses.extend(
        check_section8_provenance_prose(proposal_text, load_provenance_state(repo_root))
    )
    return misses


def _sample_corner_state() -> dict:
    return {
        "subset": 29,
        "unstated": 5,
        "nonfull": 34,
        "subset_by_points": {1: 26, 2: 1, 4: 2},
        "with_justification": 16,
        "without_justification": 13,
        "unstated_by_campaign": {"enob-estimate": 3, "sar-sequencer-behavioral": 2},
        "nonfull_by_row": {
            "Architecture": {
                "nonfull": 2,
                "subset": 2,
                "unstated": 0,
                "verdict": "MET",
                "ratified": False,
                "draft": True,
                "records_by_points": {1: {"20260821-072657-433a294"}},
                "cited_records": {
                    Path("sim/sampling-frontend/records/20260821-072657-433a294.md"),
                    Path(
                        "sim/sar-sequencer-behavioral/records/20260912-004028-9aaf1ca.md"
                    ),
                },
            },
            "Resolution N": {
                "nonfull": 2,
                "subset": 0,
                "unstated": 2,
                "verdict": "MET",
                "ratified": True,
                "draft": False,
                "full_cited": 2,
            },
            "Kickback": {
                "nonfull": 4,
                "subset": 4,
                "unstated": 0,
                "verdict": "Informational only",
                "ratified": False,
                "draft": True,
            },
            "Corners": {
                "nonfull": 1,
                "subset": 1,
                "unstated": 0,
                "verdict": "MET",
                "ratified": True,
                "draft": False,
                "full_cited": 2,
            },
            "Sample rate": {
                "nonfull": 4,
                "subset": 4,
                "unstated": 0,
                "verdict": "UNMEASURED",
                "ratified": False,
                "draft": True,
            },
            "ENOB": {
                "nonfull": 10,
                "subset": 7,
                "unstated": 3,
                "verdict": "Informational only",
                "ratified": False,
                "draft": True,
                "records_by_points": {
                    0: {"20260906-082749-7724af3"},
                    1: {"20261010-070734-f968286"},
                },
                "cited_records": {
                    Path("sim/enob-estimate/records/20260906-082749-7724af3.md"),
                    Path(
                        "sim/full-conversion-transient/records/20261010-070734-f968286.md"
                    ),
                    Path(
                        "sim/full-conversion-transient/records/20261011-021527-8d0c19a.md"
                    ),
                },
            },
            "INL / DNL": {
                "nonfull": 4,
                "subset": 4,
                "unstated": 0,
                "verdict": "Informational only",
                "ratified": False,
                "draft": True,
            },
            "Power": {
                "nonfull": 5,
                "subset": 5,
                "unstated": 0,
                "verdict": "UNMEASURED",
                "ratified": False,
                "draft": True,
            },
            "Post-layout PVT simulation, full ADC": {
                "nonfull": 2,
                "subset": 2,
                "unstated": 0,
                "verdict": "UNMET",
                "ratified": False,
                "draft": False,
            },
        },
        "verdict_buckets": {
            "unmeasured_or_info": 5,
            "unmet": 1,
            "draft_met": 1,
            "ratified_met": 2,
        },
    }


def _valid_corner_proposal() -> str:
    return (
        "## 4. Target specification\n\n"
        "**No cited record hides this — the sentence above them did.** "
        "Across the **34** non-full-grid pairs (**29** subset-grid and **5** declaring no PVT point set) "
        "across **9** rows (26 single-point, 1 two-point, and 2 four-point): **16** of the 29 subset-grid "
        "records carry a `Subset-corner justification` header while the other **13** declare scope in their own headers. "
        "The **5** records declaring no PVT point set of their own are "
        "**3** `sim/enob-estimate/` derived records and **2** `sim/sar-sequencer-behavioral/` records. "
        "Which rows those **34** pairs sit under, and what each costs:\n\n"
        "- **Architecture** (**2** pairs) — single-point record (`20260821-072657-433a294`) tests isolation.\n"
        "- **Resolution `N`** (**2** pairs) — behavioral and correction records.\n"
        "- **Kickback** (**4** pairs) — single-corner baselines.\n"
        "- **Corners** (**1** pair) — mismatch smoke self-test.\n"
        "- **Sample rate** (**4** pairs) — first-pass mechanism budgets.\n"
        "- **ENOB** (**10** pairs) — records without a declared PVT point set "
        "(`20260906-082749-7724af3`) are derived. "
        "Single-point records "
        "([`sim/full-conversion-transient/records/20261010-070734-f968286.md`]"
        "(../../sim/full-conversion-transient/records/20261010-070734-f968286.md)) "
        "cover coherent-sine traces. See also [a prose link](../y/20260926-050045-8e62675.md).\n"
        "- **INL / DNL** (**4** pairs) — mismatch MC records.\n"
        "- **Power** (**5** pairs) — supply-impedance sensitivity records.\n"
        "- **Post-layout PVT simulation, full ADC** (**2** pairs) — digital SDF records.\n\n"
        "Across those **9** rows carrying the **34** non-full-grid pairs: "
        "**5** are graded UNMEASURED or Informational only, **1** is graded UNMET, "
        "**1** is a DRAFT descriptive row graded MET, and **2** are RATIFIED rows graded MET (`Resolution N` and `Corners`, each backed by full 9-point records).\n\n"
        "The verdict column below states one of five kinds.\n"
    )


def _sample_repro_state() -> dict:
    return {
        "area_width_um": "290.500",
        "area_height_um": "386.200",
        "area_mm2": "0.112",
        "dr_total": 30,
        "dr_accepted": ["DR-001", "DR-003", "DR-022"],
        "dr_proposed_count": 27,
        "dr_other": [],
    }


def _valid_repro_proposal() -> str:
    return (
        "## 4. Target specification\n\n"
        "**No verdict moves because of check 13 either**: when added on 2026-09-17, the readout stated "
        "≈ 0.108 mm²; since #401, the Area readout above now states **290.500** µm × **386.200** µm ≈ **0.112** mm².\n\n"
        "**Check 15 gates the Status column's upstream** (added 2026-09-18). "
        "Reconciled against the live directory, `spec/decision-records/` holds **30** decision records: "
        "**3** `accepted` (`DR-001`, `DR-003`, `DR-022`) and **27** `proposed`.\n\n"
        "### Absolute limits\n"
    )


_SHORTFALL_PATHS = (
    "sim/digital-functional/records/20261017-193811-9522693.md",
    "sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md",
    "sim/digital-sta/records/20261017-194050-9522693.md",
    "sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md",
    "sim/cdac-array-transfer/records/20261106-190301-7bdf8c4.md",
    "layout/comparator/reports/20260906-144802-eace0b6/record.md",
)


def _sample_provenance_state() -> dict:
    return {
        "sim_total": 132,
        "sim_pinned": 127,
        "sim_shortfall": 5,
        "sim_non_ngspice": 4,
        "sim_ngspice_total": 128,
        "sim_ngspice_pinned": 127,
        "sim_ngspice_unpinned": 1,
        "layout_total": 122,
        "layout_klt": 121,
        "layout_no_klt": 1,
        "layout_pdk": 84,
        "layout_no_pdk": 38,
        "layout_unpinned_flows": 7,
        "renderer_pinning": 10,
        "renderer_total": 10,
        "non_ng_paths": set(_SHORTFALL_PATHS[:4]),
        "unpinned_ng_paths": {_SHORTFALL_PATHS[4]},
        "no_klt_paths": {_SHORTFALL_PATHS[5]},
    }


def _valid_section8_proposal() -> str:
    return (
        "## 8. Licensing and EDA flow\n\n"
        "  **Current shortfall breakdown.** Currently **5** of the **132** `sim/` records fall short of the first column: "
        f"**4** non-ngspice digital records (`{_SHORTFALL_PATHS[0]}`, `{_SHORTFALL_PATHS[1]}`, "
        f"`{_SHORTFALL_PATHS[2]}`, and `{_SHORTFALL_PATHS[3]}`) "
        f"plus **1** ngspice record without a 40-hex commit (`{_SHORTFALL_PATHS[4]}`). "
        "**127** of **128** ngspice records are pinned. "
        f"On the `layout/` side, **1** of **122** records names no `klt` version "
        f"(`{_SHORTFALL_PATHS[5]}`) and **38** of 122 "
        "name no 40-hex `open_pdks` commit across **7** flows.\n\n"
        "  **The two censuses above are deliberately not the same number, and moved at different times.** "
        "Records are append-only: the live **84 of 122** figure (**38** pre-#420 / pre-rebase historical "
        "records still naming none) sits beside a renderer census reading **10 of 10**.\n\n"
        "  **That retirement-by-re-run is visible.**\n"
    )


class TestCornerGridProse(unittest.TestCase):
    def test_valid_corner_grid_prose_passes(self) -> None:
        self.assertEqual(
            check_section4_corner_grid_prose(
                _valid_corner_proposal(), _sample_corner_state()
            ),
            [],
        )

    def test_stale_20260925_phrases_fail(self) -> None:
        doc = _valid_corner_proposal().replace(
            "tests isolation",
            "Each of the eight single-point records; Which rows the ten pairs sit under; "
            "the four rows carrying those ten pairs; the two that declare no PVT point set of their own are derived "
            "`20260821-072657-433a294`.",
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertEqual(len(misses), 4)

    def test_wrong_lead_totals_fail(self) -> None:
        doc = _valid_corner_proposal().replace("Across the **34**", "Across the **33**")
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("33 non-full-grid" in m for m in misses), misses)

    def test_wrong_subset_point_split_fails(self) -> None:
        doc = _valid_corner_proposal().replace("26 single-point", "25 single-point")
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("subset-point split" in m for m in misses), misses)

    def test_wrong_justification_split_fails(self) -> None:
        doc = _valid_corner_proposal().replace("**16** of the 29", "**15** of the 29")
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("Subset-corner justification" in m for m in misses), misses)

    def test_wrong_unstated_campaign_count_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "**2** `sim/sar-sequencer-behavioral/`",
            "**1** `sim/sar-sequencer-behavioral/`",
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("no-PVT-point-set campaign" in m for m in misses), misses)

    def test_omitted_row_bullet_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "- **Corners** (**1** pair) — mismatch smoke self-test.\n", ""
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("omits row `Corners`" in m for m in misses), misses)

    def test_wrong_row_bullet_count_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "- **Power** (**5** pairs)", "- **Power** (**1** pair)"
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("`Power` (1)" in m for m in misses), misses)

    def test_unexpected_zero_row_bullet_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "- **Power** (**5** pairs) — supply-impedance sensitivity records.\n",
            "- **Power** (**5** pairs) — supply-impedance sensitivity records.\n"
            "- **V_REF** (**1** pair) — bogus.\n",
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("unexpected row `V_REF`" in m for m in misses), misses)

    def test_wrong_closing_verdict_summary_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "**2** are RATIFIED rows graded MET", "**1** are RATIFIED rows graded MET"
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("closing summary" in m for m in misses), misses)

    def test_closing_summary_must_name_the_ratified_met_rows(self) -> None:
        doc = _valid_corner_proposal().replace(
            "(`Resolution N` and `Corners`", "(`Sample rate` and `Power`"
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("closing summary names" in m for m in misses), misses)

    def test_closing_summary_full_grid_claim_needs_a_full_grid_citation(self) -> None:
        state = _sample_corner_state()
        state["nonfull_by_row"]["Resolution N"]["full_cited"] = 0
        misses = check_section4_corner_grid_prose(_valid_corner_proposal(), state)
        self.assertTrue(any("cite no full-grid record" in m for m in misses), misses)

    def test_misdirected_record_link_fails(self) -> None:
        doc = _valid_corner_proposal().replace(
            "(../../sim/full-conversion-transient/records/20261010-070734-f968286.md)",
            "(../../sim/full-conversion-transient/records/20260906-202424-cb7e7aa.md)",
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("which is not that record" in m for m in misses), misses)

    def test_record_link_rejects_same_id_netlist(self) -> None:
        record = Path(
            "sim/full-conversion-transient/records/20261010-070734-f968286.md"
        )
        netlist = record.parents[1] / "netlist-snapshots" / f"{record.stem}.spice"
        self.assertTrue((REPO_ROOT / record).is_file())
        self.assertTrue((REPO_ROOT / netlist).is_file())
        original = f"[`{record}`](../../{record})"
        proposal = _valid_corner_proposal()
        self.assertIn(original, proposal)
        for label in (record.stem, record.as_posix()):
            with self.subTest(label=label):
                link = f"[`{label}`](../../{record})"
                correct = proposal.replace(original, link)
                state = _sample_corner_state()
                self.assertEqual(check_section4_corner_grid_prose(correct, state), [])
                wrong = correct.replace(link, f"[`{label}`](../../{netlist})")
                misses = check_section4_corner_grid_prose(wrong, state)
                self.assertTrue(
                    any("which is not that record" in m for m in misses), misses
                )

    def test_commented_out_breakdown_fails(self) -> None:
        doc = (
            "## 4. Target specification\n\n<!--\n"
            + _valid_corner_proposal()
            + "\n-->\n"
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        self.assertTrue(any("missing" in m for m in misses), misses)


class TestReproSummaryProse(unittest.TestCase):
    def test_valid_repro_prose_passes(self) -> None:
        self.assertEqual(
            check_section4_repro_prose(_valid_repro_proposal(), _sample_repro_state()),
            [],
        )

    def test_stale_check13_area_present_tense_fails(self) -> None:
        doc = _valid_repro_proposal().replace(
            "when added on 2026-09-17, the readout stated ≈ 0.108 mm²;",
            "the readout states the same bounding box and the same ≈ 0.108 mm²;",
        )
        misses = check_section4_repro_prose(doc, _sample_repro_state())
        self.assertTrue(any("0.108 mm²" in m for m in misses), misses)

    def test_wrong_check13_live_area_fails(self) -> None:
        doc = _valid_repro_proposal().replace("**0.112** mm²", "**0.108** mm²")
        misses = check_section4_repro_prose(doc, _sample_repro_state())
        self.assertTrue(any("0.108" in m for m in misses), misses)

    def test_stale_check15_ten_records_fails(self) -> None:
        doc = _valid_repro_proposal().replace(
            "Reconciled against",
            "all ten records report the same statuses; reconciled against",
        )
        misses = check_section4_repro_prose(doc, _sample_repro_state())
        self.assertTrue(any("all ten records" in m for m in misses), misses)

    def test_wrong_check15_dr_counts_or_accepted_list_fail(self) -> None:
        doc = _valid_repro_proposal().replace(
            "**30** decision records", "**29** decision records"
        )
        misses = check_section4_repro_prose(doc, _sample_repro_state())
        self.assertTrue(any("29 records" in m for m in misses), misses)

        doc2 = _valid_repro_proposal().replace(
            "`DR-001`, `DR-003`, `DR-022`", "`DR-001`, `DR-003`"
        )
        misses2 = check_section4_repro_prose(doc2, _sample_repro_state())
        self.assertTrue(any("accepted records" in m for m in misses2), misses2)

    def test_stale_check15_proposed_count_fails_with_correct_total(self) -> None:
        doc = _valid_repro_proposal().replace("**27** `proposed`", "**26** `proposed`")
        misses = check_section4_repro_prose(doc, _sample_repro_state())
        self.assertTrue(any("26 proposed" in miss for miss in misses), misses)


class TestProvenanceProse(unittest.TestCase):
    def test_valid_section8_prose_passes(self) -> None:
        self.assertEqual(
            check_section8_provenance_prose(
                _valid_section8_proposal(), _sample_provenance_state()
            ),
            [],
        )

    def test_stale_section8_phrases_fail(self) -> None:
        doc = (
            _valid_section8_proposal()
            + "\nThe tenth entry point is x. The eleventh is y. "
            + "the **34 of 67** figure is a statement about history while the renderer census reads 9 of 9.\n"
        )
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertEqual(len(misses), 4)

    def test_wrong_shortfall_counts_fail(self) -> None:
        doc = _valid_section8_proposal().replace("Currently **5**", "Currently **2**")
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertTrue(any("shortfall summary" in m for m in misses), misses)

    def test_stale_ngspice_counts_fail_even_when_the_shortfall_is_correct(self) -> None:
        doc = _valid_section8_proposal().replace(
            "**127** of **128** ngspice records", "**126** of **127** ngspice records"
        )
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertTrue(any("shortfall summary" in m for m in misses), misses)

    def test_wrong_two_census_comparison_fails(self) -> None:
        doc = _valid_section8_proposal().replace("**84 of 122**", "**80 of 122**")
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertTrue(any("two-census comparison" in m for m in misses), misses)


class TestNamedRecordsAndRepeatedFigures(unittest.TestCase):
    def _corner(self, old: str, new: str) -> list[str]:
        doc = _valid_corner_proposal()
        self.assertIn(old, doc)
        return check_section4_corner_grid_prose(
            doc.replace(old, new, 1), _sample_corner_state()
        )

    def test_fixture_passes_with_named_records(self) -> None:
        self.assertEqual(
            self._corner("**5** records declaring", "**5** records declaring"), []
        )

    def test_repeated_unstated_count_must_match(self) -> None:
        misses = self._corner(
            "The **5** records declaring", "The **6** records declaring"
        )
        self.assertTrue(
            any("no-PVT-point-set record count" in m for m in misses), misses
        )

    def test_repeated_pair_count_must_match(self) -> None:
        misses = self._corner("those **34** pairs", "those **33** pairs")
        self.assertTrue(any("non-full-grid pair count" in m for m in misses), misses)

    def test_substituted_record_not_cited_by_row_fails(self) -> None:
        misses = self._corner("`20260906-082749-7724af3`", "`20260828-024246-f36913e`")
        self.assertTrue(
            any("under no declared PVT point set" in m for m in misses), misses
        )
        self.assertTrue(any("that the row does not cite" in m for m in misses), misses)

    def test_dropping_a_nonfull_record_fails(self) -> None:
        misses = self._corner(
            "single-point record (`20260821-072657-433a294`)", "isolation record"
        )
        self.assertTrue(
            any("`Architecture` lists [] under 1 PVT point" in m for m in misses),
            misses,
        )

    def test_enob_records_swapped_between_coverage_groups_fail(self) -> None:
        derived = "20260906-082749-7724af3"
        single = "20261010-070734-f968286"
        doc = (
            _valid_corner_proposal()
            .replace(derived, "{derived}")
            .replace(single, derived)
            .replace("{derived}", single)
        )
        misses = check_section4_corner_grid_prose(doc, _sample_corner_state())
        lists = [m for m in misses if "`ENOB` lists" in m]
        self.assertEqual(len(lists), 2, misses)

    def test_substituted_shortfall_record_fails(self) -> None:
        doc = _valid_section8_proposal().replace(
            _SHORTFALL_PATHS[4],
            "sim/cdac-array-transfer/records/20261106-180843-15ea2ea.md",
        )
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertTrue(any("shortfall paragraph names" in m for m in misses), misses)

    def test_shortfall_records_swapped_between_categories_fail(self) -> None:
        digital, unpinned = _SHORTFALL_PATHS[0], _SHORTFALL_PATHS[4]
        doc = (
            _valid_section8_proposal()
            .replace(digital, "{digital}")
            .replace(unpinned, digital)
            .replace("{digital}", unpinned)
        )
        misses = check_section8_provenance_prose(doc, _sample_provenance_state())
        self.assertEqual(len(misses), 2, misses)
        self.assertTrue(all("shortfall paragraph names" in m for m in misses), misses)

    def test_shortfall_does_not_attribute_a_pdk_stamp_to_the_run(self) -> None:
        record = f"`{_SHORTFALL_PATHS[4]}`"
        for stamp in ("f6eeac7d", "c6d73a35", "20261001", "f6eeac7ddeadbeef"):
            with self.subTest(stamp=stamp):
                doc = _valid_section8_proposal().replace(
                    record, f"{record}, which carries an abbreviated `{stamp}...` stamp"
                )
                misses = check_section8_provenance_prose(
                    doc, _sample_provenance_state()
                )
                self.assertTrue(any("shortfall breakdown" in m for m in misses), misses)


def _mutate_group(
    text: str, match: re.Match[str] | None, group: str, new: str | None = None
) -> str:
    """Replace a matched passage, or increment a count parsed from it."""
    if match is None:
        raise AssertionError(f"live proposal no longer matches the {group!r} mutation")
    if new is None:
        new = str(int(match[group]) + 1)
    if new == match[group]:
        raise AssertionError(f"mutation did not change the {group!r} text")
    # visible_text masks hidden text without changing its offsets.
    return text[: match.start(group)] + new + text[match.end(group) :]


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_census_prose_matches_the_tree(self) -> None:
        proposal_text = PROPOSAL_PATH.read_text(encoding="utf-8")
        misses = check_proposal_census_prose(proposal_text, REPO_ROOT)
        self.assertEqual(
            misses,
            [],
            "Proposal census narrative prose drifted from the live tree:\n  - "
            + "\n  - ".join(misses),
        )

    def test_live_loaders_are_non_vacuous_and_mutations_fail(self) -> None:
        proposal_text = PROPOSAL_PATH.read_text(encoding="utf-8")
        corner_state = load_corner_grid_state(proposal_text, REPO_ROOT)
        repro_state = load_repro_summary_state(REPO_ROOT)
        prov_state = load_provenance_state(REPO_ROOT)

        self.assertGreater(corner_state["nonfull"], 0)
        self.assertGreater(len(corner_state["nonfull_by_row"]), 0)
        self.assertGreater(repro_state["dr_total"], 0)
        self.assertGreater(prov_state["sim_total"], 0)
        self.assertGreater(prov_state["layout_total"], 0)

        sec4 = section_match(proposal_text, 4)
        block = CORNER_BREAKDOWN_BLOCK_RE.search(sec4.string, *sec4.span(1))
        self.assertIsNotNone(block)
        enob_bullet = next(
            bullet
            for bullet in CORNER_ROW_BULLET_RE.finditer(block.string, *block.span(1))
            if _normalize_row_name(bullet["row"]) == "ENOB"
        )
        mutated_corner = _mutate_group(proposal_text, enob_bullet, "count")
        self.assertTrue(
            any(
                "ENOB" in m
                for m in check_section4_corner_grid_prose(mutated_corner, corner_state)
            ),
            "mutating a live Section 4 row count must fail the guard",
        )

        for regex, label in (
            (CORNER_REPEAT_UNSTATED_RE, "no-PVT-point-set record count"),
            (CORNER_REPEAT_PAIRS_RE, "non-full-grid pair count"),
        ):
            mutated = _mutate_group(
                proposal_text, regex.search(block.string, *block.span(1)), "count"
            )
            self.assertTrue(
                any(
                    label in m
                    for m in check_section4_corner_grid_prose(mutated, corner_state)
                ),
                f"mutating the live repeated {label} must fail the guard",
            )

        enob = corner_state["nonfull_by_row"]["ENOB"]
        victim = min(set().union(*enob["records_by_points"].values()))
        enob_stamps = {record.stem for record in enob["cited_records"]}
        foreign = min(
            record.stem
            for name, info in corner_state["nonfull_by_row"].items()
            if name != "ENOB"
            for record in info["cited_records"]
            if record.stem not in enob_stamps
        )
        self.assertIn(victim, enob_bullet["body"])
        swapped = _mutate_group(
            proposal_text,
            enob_bullet,
            "body",
            enob_bullet["body"].replace(victim, foreign, 1),
        )
        self.assertTrue(
            any(
                "ENOB" in m
                for m in check_section4_corner_grid_prose(swapped, corner_state)
            ),
            "substituting a record the ENOB row does not cite must fail the guard",
        )

        closing = CORNER_CLOSING_SUMMARY_RE.search(block.string, *block.span(1))
        self.assertIsNotNone(closing)
        self.assertIsNotNone(closing["named"], "live closing summary names its rows")
        ratified_met = sorted(
            n
            for n, info in corner_state["nonfull_by_row"].items()
            if info["verdict"] == "MET" and info["ratified"]
        )
        self.assertTrue(ratified_met)
        for name in ratified_met:
            self.assertGreater(
                corner_state["nonfull_by_row"][name]["full_cited"], 0, name
            )
        wrong_rows = next(
            n for n in corner_state["nonfull_by_row"] if n not in ratified_met
        )
        mutated_named = _mutate_group(
            proposal_text,
            closing,
            "named",
            closing["named"].replace(ratified_met[0], wrong_rows, 1),
        )
        self.assertTrue(
            any(
                "closing summary names" in m
                for m in check_section4_corner_grid_prose(mutated_named, corner_state)
            ),
            "naming a non-RATIFIED/MET row in the closing summary must fail the guard",
        )

        link = next(
            m
            for bullet in CORNER_ROW_BULLET_RE.finditer(block.string, *block.span(1))
            for m in BULLET_LINK_TARGET_RE.finditer(bullet["body"])
            if BULLET_STAMP_RE.search(m["label"])
        )
        other_stamp = "20260906-202424-cb7e7aa"
        self.assertNotIn(other_stamp, link["dest"])
        retargeted = (
            proposal_text[: block.start(1)]
            + block[1].replace(link["dest"], f"../../sim/x/records/{other_stamp}.md", 1)
            + proposal_text[block.end(1) :]
        )
        self.assertNotEqual(retargeted, proposal_text)
        self.assertTrue(
            any(
                "which is not that record" in m
                for m in check_section4_corner_grid_prose(retargeted, corner_state)
            ),
            "retargeting a live record link must fail the guard",
        )

        check15 = CHECK15_PARAGRAPH_RE.search(sec4.string, *sec4.span(1))
        self.assertIsNotNone(check15)
        mutated_dr = _mutate_group(
            proposal_text,
            CHECK15_DR_SUMMARY_RE.search(check15.string, *check15.span(1)),
            "total",
        )
        self.assertTrue(
            check_section4_repro_prose(mutated_dr, repro_state),
            "mutating the live Section 4 Check 15 DR total must fail the guard",
        )

        sec8 = section_match(proposal_text, 8)
        two_c = SEC8_TWO_CENSUSES_RE.search(sec8.string, *sec8.span(1))
        self.assertIsNotNone(two_c)
        mutated_s8 = _mutate_group(
            proposal_text,
            SEC8_CURRENT_COMPARISON_RE.search(two_c.string, *two_c.span(1)),
            "lay_pdk",
        )
        self.assertTrue(
            any(
                "two-census comparison" in m
                for m in check_section8_provenance_prose(mutated_s8, prov_state)
            ),
            "mutating the live Section 8 layout census must fail the guard",
        )

        paragraph = SEC8_SHORTFALL_PARAGRAPH_RE.search(sec8.string, *sec8.span(1))
        self.assertIsNotNone(paragraph)
        shortfall = SEC8_SHORTFALL_SUMMARY_RE.search(
            paragraph.string, *paragraph.span("body")
        )
        self.assertIsNotNone(shortfall)
        unpinned = min(prov_state["unpinned_ng_paths"])
        other = min(prov_state["non_ng_paths"])
        self.assertIn(unpinned, shortfall["unpinned_ng_paths"])
        mutated_path = _mutate_group(
            proposal_text,
            shortfall,
            "unpinned_ng_paths",
            shortfall["unpinned_ng_paths"].replace(unpinned, other, 1),
        )
        self.assertTrue(
            any(
                "as records ngspice without a 40-hex commit" in m
                for m in check_section8_provenance_prose(mutated_path, prov_state)
            ),
            "substituting the live unpinned ngspice record must fail the guard",
        )

    def test_edge_cases_for_new_buckets_or_statuses(self) -> None:
        state_3pt = _sample_corner_state()
        state_3pt["subset_by_points"] = {1: 25, 2: 1, 3: 1, 4: 2}
        self.assertTrue(
            check_section4_corner_grid_prose(_valid_corner_proposal(), state_3pt)
        )

        state_other_verdict = _sample_corner_state()
        state_other_verdict["verdict_buckets"] = {
            "unmeasured_or_info": 5,
            "unmet": 1,
            "draft_met": 1,
            "ratified_met": 1,
            "other:PARTIAL": 1,
        }
        self.assertTrue(
            check_section4_corner_grid_prose(
                _valid_corner_proposal(), state_other_verdict
            )
        )

        state_other_dr = _sample_repro_state()
        state_other_dr["dr_other"] = [("DR-099", "superseded")]
        self.assertTrue(
            check_section4_repro_prose(_valid_repro_proposal(), state_other_dr)
        )


if __name__ == "__main__":
    unittest.main()
