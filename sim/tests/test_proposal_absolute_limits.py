"""Guard DR-026 absolute-limits parity and #844 correction-note currency (issue #121).

``spec/decision-records/DR-026-absolute-maximum-ratings.md`` Consequences #5
notes that absolute limits sit outside ``spec/target-spec.md``'s bench-gated
``## Target table``, so neither ``sim/check_spec_coverage.py`` nor the frozen
38-check citation gate (``docs/citation-gate.md``) enforces parity across:

1. ``spec/decision-records/DR-026-absolute-maximum-ratings.md`` (``## Decision``),
2. ``spec/target-spec.md`` (``## Absolute limits``),
3. ``docs/chipalooza/challenge-4-proposal.md`` (§4 ``### Absolute limits``), and
4. ``design/sar_adc_top.spice`` (live ``cap_mim_m3_1`` and ``dfrtp_1`` counts).

In addition, when PR #1275 (issue #844) appended ``## Correction note
(2026-12-11, issue #844)`` to ``DR-026`` on ``main``, ``challenge-4-proposal.md``
§7 item 24 still asserted in present tense that #844 remains open with PR #1275
held pending market-key review. This module guards both invariants offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DR26_PATH = (
    REPO_ROOT
    / "spec"
    / "decision-records"
    / "DR-026-absolute-maximum-ratings.md"
)
TARGET_SPEC_PATH = REPO_ROOT / "spec" / "target-spec.md"
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
TOP_NETLIST_PATH = REPO_ROOT / "design" / "sar_adc_top.spice"

SPECIAL_NFETS_PER_DFRTP1 = 4

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
DR26_DECISION_RE = re.compile(
    r"^##[ \t]+Decision[ \t]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
SPEC_ABS_RE = re.compile(
    r"^##[ \t]+Absolute limits[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
PROPOSAL_ABS_RE = re.compile(
    r"^###[ \t]+Absolute limits[ \t]*\n(.*?)(?=^---[ \t]*$|^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_7_RE = re.compile(
    r"^##[ \t]+7\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)
CORRECTION_NOTE_RE = re.compile(
    r"^##[ \t]+Correction note \(2026-12-11,\s*issue #844\)[ \t]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
MIM_INSTANCE_RE = re.compile(
    r"^\s*[xXcC]\S+.*\bsky130_fd_pr__cap_mim_m3_1\b",
    re.MULTILINE,
)
DFRTP1_INSTANCE_RE = re.compile(
    r"^\s*[xX]\S+.*\bsky130_fd_sc_hd__dfrtp_1\b",
    re.MULTILINE,
)
OPEN_LIMIT_RE = re.compile(r"^\*\*open\b", re.IGNORECASE)
STALE_844_OPEN_RE = re.compile(
    r"(?:\[?#844\]?(?:\([^)]+\))?\s+remains\s+open\b"
    r"|\[?#1275\]?(?:\([^)]+\))?\s*\([^)]*(?:ratification\s+hold|market\s+key\s+pending)[^)]*\))",
    re.IGNORECASE,
)
CORRECTION_NOTE_LINK_RE = re.compile(
    r"DR-026-absolute-maximum-ratings\.md#correction-note-2026-12-11-issue-844\b"
    r"|Correction note \(2026-12-11,\s*issue #844\)",
    re.IGNORECASE,
)

PROPOSAL_REQUIRED_BOUNDED_GROUPS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("VDD", re.compile(r"-\s+\*\*`VDD`\s*\(analog supply\)\*\*")),
    ("VPWR", re.compile(r"-\s+\*\*`VPWR`\s*\(digital supply\)\*\*")),
    ("VINP/VINN/VCM", re.compile(r"-\s+\*\*`VINP`,\s*`VINN`\s+and\s+`VCM`\*\*")),
    ("VREFP/VREFN", re.compile(r"-\s+\*\*`VREFP`,\s*`VREFN`\*\*")),
    ("CLK/RST_B", re.compile(r"-\s+\*\*`CLK`,\s*`RST_B`\*\*")),
    ("DOUT9..DOUT0/BUSY", re.compile(r"\*\*`DOUT9\.\.DOUT0`\s+and\s+`BUSY`\*\*")),
    ("MiM capacitors", re.compile(r"-\s+\*\*MiM capacitors\.\*\*")),
)

PROPOSAL_REQUIRED_OPEN_TOPICS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("die-return offset", re.compile(r"\*\*Die-return offset\.\*\*[^.]*\*\*open\*\*", re.IGNORECASE | re.DOTALL)),
    ("pin undershoot", re.compile(r"pin undershoot below the domain return", re.IGNORECASE)),
    ("operating temperature", re.compile(r"operating temperature", re.IGNORECASE)),
    ("storage temperature", re.compile(r"storage temperature", re.IGNORECASE)),
    ("ESD and latch-up", re.compile(r"ESD\s*\(HBM/CDM\)\s+plus\s+latch-up\s+current", re.IGNORECASE)),
    ("bootstrap nodes", re.compile(r"internal bootstrap nodes", re.IGNORECASE)),
    ("special_nfet_01v8", re.compile(r"sky130_fd_pr__special_nfet_01v8", re.IGNORECASE)),
    ("TOP_P/TOP_N", re.compile(r"`TOP_P`\s*/\s*`TOP_N`")),
    ("res_generic_po", re.compile(r"sky130_fd_pr__res_generic_po")),
)

PROPOSAL_OPEN_BULLET_RE = re.compile(
    r"-\s+\*\*Open,\s+with\s+no\s+number\s+stated\*\*:(.*?)(?=\n\n|\Z)",
    re.DOTALL,
)


def strip_invisible(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(" ", text)


def parse_markdown_table_rows(section_text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for raw_line in section_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells:
            continue
        first = cells[0].lower()
        if first.startswith("---") or first.startswith("pin / quantity"):
            continue
        rows.append(cells)
    return rows


def normalize_row_key(label: str) -> str:
    base = re.sub(r"\s*\([^)]*\)", "", label)
    base = base.replace("`", "").replace("−", "-")
    base = re.sub(r"^\d+[a-z]?\.\s*", "", base.strip())
    base = re.sub(r"\s+", " ", base).strip().lower()
    return base


def extract_sections(
    dr26_text: str, spec_text: str, proposal_text: str
) -> tuple[str | None, str | None, str | None, list[str]]:
    misses: list[str] = []
    dr_m = DR26_DECISION_RE.search(strip_invisible(dr26_text))
    spec_m = SPEC_ABS_RE.search(strip_invisible(spec_text))
    prop_m = PROPOSAL_ABS_RE.search(strip_invisible(proposal_text))
    if not dr_m:
        misses.append("DR-026 has no visible `## Decision` section")
    if not spec_m:
        misses.append("spec/target-spec.md has no visible `## Absolute limits` section")
    if not prop_m:
        misses.append(
            "docs/chipalooza/challenge-4-proposal.md has no visible `### Absolute limits` section"
        )
    return (
        dr_m.group(1) if dr_m else None,
        spec_m.group(1) if spec_m else None,
        prop_m.group(1) if prop_m else None,
        misses,
    )


def extract_key_figures_from_dr26(dr26_text: str, dr26_decision: str) -> dict[str, str]:
    visible = strip_invisible(dr26_text)
    figures: dict[str, str] = {}
    decision_patterns = {
        "core_fet_ceiling": r"0 to \*\*(\d+\.\d+\s*V)\*\*",
        "mim_ceiling": r"abs\(Vplate1\s*[−-]\s*Vplate2\)\s*≤\s*(\d+\.\d+\s*V)",
        "grid_top_supply": r"`1\.62`,\s*`1\.80`\s+and\s+`(\d+\.\d+\s*V)`",
        "die_return_alloc": r"Informational historical allocation of \*\*(±\d+\s*mV)\*\*",
        "boost_p_pex_schem": r"\((\d+\.\d+\s*V)\s+schematic,\s*\d+\.\d+\s*V\s+extracted\)",
        "boost_p_pex_ext": r"\(\d+\.\d+\s*V\s+schematic,\s*(\d+\.\d+\s*V)\s+extracted\)",
    }
    for key, pattern in decision_patterns.items():
        match = re.search(pattern, dr26_decision)
        if match:
            figures[key] = match.group(1)

    body_patterns = {
        "clk_vgnd_margin": r"`min\(CLK\s*[−-]\s*VGND\)`\s*=\s*([−-]\d+\.\d+\s*mV)",
        "vpwr_clk_margin": r"`min\(VPWR\s*[−-]\s*CLK\)`\s*=\s*([−-]\d+\.\d+\s*mV)",
        "vrefp_excursion": r"\|\s*`VREFP`\s*\|\s*1\.800\s*V\s*\|\s*(\d+\.\d+)\s*mV",
        "vrefn_excursion": r"\|\s*`VREFN`\s*\|\s*0\s*V\s*\|\s*(\d+\.\d+)\s*mV",
        "rstb_excursion": r"\|\s*`RST_B`\s*\|\s*1\.800\s*V\s*\|\s*(\d+\.\d+)\s*mV",
    }
    for key, pattern in body_patterns.items():
        match = re.search(pattern, visible)
        if match:
            figures[key] = match.group(1)
    return figures


def normalize_minus(text: str) -> str:
    return text.replace("−", "-")


def check_table_parity(dr26_decision: str, spec_abs: str) -> list[str]:
    misses: list[str] = []
    dr_rows = parse_markdown_table_rows(dr26_decision)
    spec_rows = parse_markdown_table_rows(spec_abs)
    if not dr_rows:
        misses.append("DR-026 `## Decision` table has no parsed rows")
        return misses
    if not spec_rows:
        misses.append("spec/target-spec.md `## Absolute limits` table has no parsed rows")
        return misses
    if len(dr_rows) != len(spec_rows):
        misses.append(
            f"DR-026 Decision table has {len(dr_rows)} rows, but "
            f"spec/target-spec.md `## Absolute limits` has {len(spec_rows)}"
        )
        return misses

    for idx, (dr_row, spec_row) in enumerate(zip(dr_rows, spec_rows), start=1):
        dr_key = normalize_row_key(dr_row[0])
        spec_key = normalize_row_key(spec_row[0])
        if dr_key != spec_key:
            misses.append(
                f"Absolute-limits table row {idx}: DR-026 names {dr_row[0]!r} "
                f"({dr_key!r}) while spec/target-spec.md names {spec_row[0]!r} ({spec_key!r})"
            )
        dr_open = bool(OPEN_LIMIT_RE.match(dr_row[1]))
        spec_open = bool(OPEN_LIMIT_RE.match(spec_row[1]))
        if dr_open != spec_open:
            misses.append(
                f"Absolute-limits table row {idx} ({dr_row[0]}): open-status mismatch "
                f"(DR-026 open={dr_open}, spec/target-spec.md open={spec_open})"
            )
    return misses


def check_key_figures_parity(
    dr26_text: str, dr26_decision: str, spec_abs: str, proposal_abs: str
) -> list[str]:
    misses: list[str] = []
    figures = extract_key_figures_from_dr26(dr26_text, dr26_decision)
    expected_keys = {
        "core_fet_ceiling",
        "mim_ceiling",
        "grid_top_supply",
        "die_return_alloc",
        "clk_vgnd_margin",
        "vpwr_clk_margin",
        "boost_p_pex_schem",
        "boost_p_pex_ext",
        "vrefp_excursion",
        "vrefn_excursion",
        "rstb_excursion",
    }
    missing_from_dr = sorted(expected_keys - figures.keys())
    if missing_from_dr:
        misses.append(
            "DR-026 is missing expected key absolute-limit figures: "
            + ", ".join(missing_from_dr)
        )

    spec_norm = normalize_minus(spec_abs)
    prop_norm = normalize_minus(proposal_abs)
    for key, value in sorted(figures.items()):
        val_norm = normalize_minus(value)
        if val_norm not in spec_norm:
            misses.append(
                f"spec/target-spec.md `## Absolute limits` omits DR-026 {key} ({value})"
            )
        if val_norm not in prop_norm:
            misses.append(
                f"challenge-4-proposal.md `### Absolute limits` omits DR-026 {key} ({value})"
            )
    return misses


def check_proposal_abs_coverage(proposal_abs: str) -> list[str]:
    misses: list[str] = []
    for label, pattern in PROPOSAL_REQUIRED_BOUNDED_GROUPS:
        if not pattern.search(proposal_abs):
            misses.append(
                f"challenge-4-proposal.md `### Absolute limits` omits bounded pin/device group {label}"
            )
    open_bullet = PROPOSAL_OPEN_BULLET_RE.search(proposal_abs)
    if not open_bullet:
        misses.append(
            "challenge-4-proposal.md `### Absolute limits` is missing its "
            "`- **Open, with no number stated**:` bullet"
        )
    for label, pattern in PROPOSAL_REQUIRED_OPEN_TOPICS:
        search_area = proposal_abs if label == "die-return offset" else (
            open_bullet.group(1) if open_bullet else ""
        )
        if not pattern.search(search_area):
            misses.append(
                f"challenge-4-proposal.md `### Absolute limits` omits open item {label}"
            )
    return misses


def check_netlist_device_counts(
    netlist_text: str,
    dr26_decision: str,
    spec_abs: str,
    proposal_abs: str,
) -> list[str]:
    misses: list[str] = []
    mim_count = len(MIM_INSTANCE_RE.findall(netlist_text))
    dfrtp1_count = len(DFRTP1_INSTANCE_RE.findall(netlist_text))
    special_nfet_count = dfrtp1_count * SPECIAL_NFETS_PER_DFRTP1

    mim_pat = re.compile(rf"\b(?:all\s+)?{mim_count}\s+`sky130_fd_pr__cap_mim_m3_1`\s+instance\s+lines\b", re.IGNORECASE)
    special_pat = re.compile(
        rf"(?:\({special_nfet_count}\s+devices\s+in\s+`dfrtp_1`|\b{special_nfet_count}\s+`?sky130_fd_pr__special_nfet_01v8`?|\b{special_nfet_count}\s+special\s+NFETs\b)",
        re.IGNORECASE,
    )

    for doc_name, text in (
        ("DR-026 `## Decision`", dr26_decision),
        ("spec/target-spec.md `## Absolute limits`", spec_abs),
        ("challenge-4-proposal.md `### Absolute limits`", proposal_abs),
    ):
        if not mim_pat.search(text):
            misses.append(
                f"{doc_name} does not state the live netlist count of {mim_count} "
                "`sky130_fd_pr__cap_mim_m3_1` instance lines"
            )
        if not special_pat.search(text):
            misses.append(
                f"{doc_name} does not state the live netlist count of {special_nfet_count} "
                f"`special_nfet_01v8` devices ({dfrtp1_count} `dfrtp_1` × {SPECIAL_NFETS_PER_DFRTP1})"
            )
    return misses


def section_7_items(proposal_text: str) -> dict[int, str]:
    visible = strip_invisible(proposal_text)
    match = SECTION_7_RE.search(visible)
    if not match:
        raise AssertionError("proposal has no visible Section 7 (`## 7. ...`)")
    body = match.group(1)
    headings = list(ITEM_HEADING_RE.finditer(body))
    items: dict[int, str] = {}
    for index, heading in enumerate(headings):
        num = int(heading.group(1))
        start = heading.start()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        items[num] = body[start:end]
    return items


def parse_dr26_correction_note(dr26_text: str) -> dict[str, str] | None:
    match = CORRECTION_NOTE_RE.search(strip_invisible(dr26_text))
    if not match:
        return None
    body = match.group(1)
    extracted: dict[str, str] = {}
    patterns = {
        "orig_count": r"`(\d+)`\s+total",
        "curator_total": r"returned\s+\*\*(\d+)\*\*",
        "unpacked_count": r"identifying\s+`(\d+)`\s+as\s+the\s+unpacked-tree\s+count",
        "doc_count": r"still\s+returned\s+\*\*(\d+)\*\*",
    }
    for key, pattern in patterns.items():
        m = re.search(pattern, body)
        if m:
            extracted[key] = m.group(1)
    return extracted


def check_correction_note_reconciliation(
    dr26_text: str, proposal_text: str
) -> list[str]:
    note = parse_dr26_correction_note(dr26_text)
    if note is None:
        return []

    misses: list[str] = []
    items = section_7_items(proposal_text)
    for item_num, item_text in sorted(items.items()):
        for match in STALE_844_OPEN_RE.finditer(item_text):
            misses.append(
                f"Section 7 item {item_num}: DR-026 already carries its #844 "
                f"Correction note on main, but prose still states {match.group(0)!r}"
            )

    sec7_visible = "\n".join(items.values())
    if not CORRECTION_NOTE_LINK_RE.search(sec7_visible):
        misses.append(
            "Section 7 does not reference DR-026's appended "
            "`## Correction note (2026-12-11, issue #844)`"
        )
        return misses

    matching_items = [
        text
        for text in items.values()
        if CORRECTION_NOTE_LINK_RE.search(text)
    ]
    note_context = "\n".join(matching_items)
    for key, label in (
        ("orig_count", "original worker count"),
        ("curator_total", "Curator total count"),
        ("unpacked_count", "unpacked-tree count"),
        ("doc_count", "documentation-file count"),
    ):
        expected = note.get(key)
        if expected and not re.search(rf"\b{re.escape(expected)}\b", note_context):
            misses.append(
                f"Section 7's DR-026 #844 correction-note summary omits "
                f"the {label} ({expected})"
            )
    if not re.search(
        r"(?:(?:`0`|\b0)\s+(?:files|hits)\b|\bzero\s+matches\b)",
        note_context,
        re.IGNORECASE,
    ):
        misses.append(
            "Section 7's DR-026 #844 correction-note summary omits the zero keyword-sweep hits result"
        )
    if not re.search(r"item\s+12\(a\)\s+is\s+updated", note_context, re.IGNORECASE):
        misses.append(
            "Section 7's DR-026 #844 correction-note summary omits the "
            '`"§7 item 12(a) is updated"` wording correction'
        )
    return misses


def check_all(
    dr26_text: str,
    spec_text: str,
    proposal_text: str,
    netlist_text: str,
) -> list[str]:
    dr_dec, spec_abs, prop_abs, misses = extract_sections(
        dr26_text, spec_text, proposal_text
    )
    if misses:
        return misses
    assert dr_dec is not None and spec_abs is not None and prop_abs is not None
    return (
        check_table_parity(dr_dec, spec_abs)
        + check_key_figures_parity(dr26_text, dr_dec, spec_abs, prop_abs)
        + check_proposal_abs_coverage(prop_abs)
        + check_netlist_device_counts(netlist_text, dr_dec, spec_abs, prop_abs)
        + check_correction_note_reconciliation(dr26_text, proposal_text)
    )


class TestProposalAbsoluteLimits(unittest.TestCase):
    def _fixture_texts(self) -> tuple[str, str, str, str]:
        dr26 = (
            "# DR-026\n\n"
            "## Decision\n\n"
            "| Pin / quantity | Limit | Basis |\n"
            "|---|---|---|\n"
            "| `VDD` (analog supply) | 0 to **1.95 V** above `GND` | model |\n"
            "| All 28 `sky130_fd_pr__cap_mim_m3_1` instance lines | `abs(Vplate1 − Vplate2) ≤ 5.0 V` | model |\n"
            "| Pin undershoot below the domain return | **OPEN — no PDK-published rating** | open |\n"
            "| Internal bootstrap nodes (`G_P`/`G_N`) | **OPEN** — TT/27 °C/1.98 V (3.45918 V schematic, 2.98896 V extracted) | open |\n"
            "| `VGND` − `GND` at the die pins | **OPEN** | Informational historical allocation of **±15 mV** |\n"
            "| `sky130_fd_pr__special_nfet_01v8` (84 devices in `dfrtp_1` on `VPWR`) | **OPEN — bound not carried** | open |\n\n"
            "Grid `1.62`, `1.80` and `1.98 V`.\n\n"
            "## Alternatives considered\n\n"
            "## Open items\n\n"
            "3.28856 V schematic and 2.83668 V extracted at nominal.\n"
            "| `VREFP` | 1.800 V | 5.19 mV |\n"
            "| `VREFN` | 0 V | 4.51 mV |\n"
            "| `RST_B` | 1.800 V | 5.34 mV |\n"
            "`min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV.\n\n"
            "## Correction note (2026-12-11, issue #844)\n\n"
            "1. The earlier draft's `8380` total ... returned **8381** ... "
            "identifying `8374` as the unpacked-tree count ... still returned **17**.\n"
            '2. Corrected to "§7 item 12(a) is updated".\n'
        )
        spec = (
            "# Target spec\n\n"
            "## Absolute limits — PROPOSED 2026-11-13 (DR-026 via #834)\n\n"
            "| Pin / quantity | Limit | Kind |\n"
            "|---|---|---|\n"
            "| `VDD` (analog supply) | 0 to `1.95 V` above `GND` | span |\n"
            "| All 28 `sky130_fd_pr__cap_mim_m3_1` instance lines | `abs(Vplate1 − Vplate2) ≤ 5.0 V` | model |\n"
            "| Pin undershoot below the domain return | **open — no PDK-published rating** | — |\n"
            "| Internal bootstrap nodes (`G_P`/`G_N`) | **open** — 3.45918 V schematic, 2.98896 V extracted | open |\n"
            "| `VGND` − `GND` at the die pins | **open** | ±15 mV historical allocation |\n"
            "| `sky130_fd_pr__special_nfet_01v8` (84 devices in `dfrtp_1` on `VPWR`) | **open — bound not carried by DR-026** | — |\n\n"
            "1.98 V exceeds 1.95 V; −3.771 mV; −4.566 mV; "
            "5.19 mV, 4.51 mV, 5.34 mV.\n\n"
            "## What T1\n"
        )
        proposal = (
            "## 4. Target specification\n\n"
            "### Absolute limits\n\n"
            "- **`VDD` (analog supply)** — 0 to `1.95 V` above `GND`.\n"
            "- **`VPWR` (digital supply)** — 0 to `1.95 V` above `VGND`; 84 special NFETs open.\n"
            "- **`VINP`, `VINN` and `VCM`** — 0 to `1.95 V`.\n"
            "- **`VREFP`, `VREFN`** — 0 to `1.95 V`.\n"
            "- **`CLK`, `RST_B`** — between `VGND` and `VPWR`. For **`DOUT9..DOUT0` and `BUSY`**, powered rail window.\n"
            "- **MiM capacitors.** `abs(Vplate1 − Vplate2) ≤ 5.0 V` on all 28 `sky130_fd_pr__cap_mim_m3_1` instance lines.\n"
            "- **Die-return offset.** The limit for the current design with compliant\n"
            "  pin drives is **open**; historical **±15 mV**, "
            "5.19, 4.51 and 5.34 mV, `min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV.\n"
            "- **Open, with no number stated**: pin undershoot below the domain return; "
            "operating temperature; storage temperature; ESD (HBM/CDM) plus latch-up current; "
            "internal bootstrap nodes (**3.45918 V schematic and 2.98896 V extracted**); "
            "84 `sky130_fd_pr__special_nfet_01v8` devices; `TOP_P` / `TOP_N`; "
            "`sky130_fd_pr__res_generic_po`.\n\n"
            "Grid top `1.98 V`.\n\n"
            "---\n\n"
            "## 7. Open items\n\n"
            "20. **Follow-ups.** On 2026-12-12 #844 remained open (see item 24).\n\n"
            "24. **Reconciliation.** PR #1275 merged, closing #844 and appending "
            "[DR-026's Correction note](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844) "
            "(original 8380 unverified, Curator 8381 with 8374 unpacked files, 0 hits, 17 docs, "
            'and "§7 gains item 12" corrected to "§7 item 12(a) is updated").\n\n'
            "## 8. Licensing\n"
        )
        netlist = (
            "".join(
                f"XC{i} n1 n2 sky130_fd_pr__cap_mim_m3_1 W=1.9 L=1.9 MF=1\n"
                for i in range(28)
            )
            + "".join(
                f"Xff{i} clk d q vgnd vgnd vpwr vpwr sky130_fd_sc_hd__dfrtp_1\n"
                for i in range(21)
            )
        )
        return dr26, spec, proposal, netlist

    def test_consistent_fixture_passes(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        self.assertEqual(check_all(dr26, spec, proposal, netlist), [])

    def test_promoted_open_row_in_target_spec_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_spec = spec.replace(
            "**open — no PDK-published rating**",
            "-0.3 V below GND",
        )
        misses = check_all(dr26, bad_spec, proposal, netlist)
        self.assertTrue(any("open-status mismatch" in m for m in misses), misses)

    def test_row_count_drift_between_dr26_and_spec_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_spec = spec.replace(
            "| Pin undershoot below the domain return | **open — no PDK-published rating** | — |\n",
            "",
        )
        misses = check_all(dr26, bad_spec, proposal, netlist)
        self.assertTrue(any("6 rows, but spec/target-spec.md" in m for m in misses), misses)

    def test_drifted_ceiling_in_proposal_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace("5.0 V", "5.5 V")
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("mim_ceiling" in m for m in misses), misses)

    def test_missing_open_item_in_proposal_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace("storage temperature; ", "")
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("storage temperature" in m for m in misses), misses)

    def test_netlist_device_count_drift_fails_across_all_three_docs(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_netlist = netlist + "XC28 n1 n2 sky130_fd_pr__cap_mim_m3_1 W=1.9 L=1.9 MF=1\n"
        misses = check_all(dr26, spec, proposal, bad_netlist)
        self.assertEqual(len(misses), 3, misses)
        self.assertTrue(all("29 `sky130_fd_pr__cap_mim_m3_1`" in m for m in misses), misses)

    def test_dfrtp1_count_drift_fails_special_nfet_check(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_netlist = netlist + "Xff21 clk d q vgnd vgnd vpwr vpwr sky130_fd_sc_hd__dfrtp_1\n"
        misses = check_all(dr26, spec, proposal, bad_netlist)
        self.assertEqual(len(misses), 3, misses)
        self.assertTrue(all("88 `special_nfet_01v8`" in m for m in misses), misses)

    def test_stale_844_remains_open_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace(
            "On 2026-12-12 #844 remained open",
            "[#844](https://github.com/2AMLogic/sky130-sar-adc/issues/844) remains open",
        )
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("remains open" in m for m in misses), misses)

    def test_stale_1275_ratification_hold_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace(
            "PR #1275 merged",
            "PR [#1275](https://github.com/2AMLogic/sky130-sar-adc/pull/1275) (`loom:pr`, `loom:blocked` on ratification hold, market key pending) merged",
        )
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("ratification hold" in m for m in misses), misses)

    def test_missing_or_commented_correction_note_reference_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace(
            "DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844",
            "DR-026-absolute-maximum-ratings.md",
        )
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("does not reference DR-026's appended" in m for m in misses), misses)

        commented = proposal.replace(
            "[DR-026's Correction note](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844)",
            "<!-- DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844 -->",
        )
        misses_commented = check_all(dr26, spec, commented, netlist)
        self.assertTrue(
            any("does not reference DR-026's appended" in m for m in misses_commented),
            misses_commented,
        )

    def test_missing_correction_note_number_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace("8374 unpacked files", "unpacked files")
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("unpacked-tree count (8374)" in m for m in misses), misses)

    def test_missing_zero_hits_in_correction_note_summary_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace("0 hits, ", "")
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("zero keyword-sweep hits" in m for m in misses), misses)

    def test_renamed_row_in_target_spec_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_spec = spec.replace("`VDD` (analog supply)", "`VDDA` (analog supply)")
        misses = check_all(dr26, bad_spec, proposal, netlist)
        self.assertTrue(any("row 1: DR-026 names" in m for m in misses), misses)

    def test_drifted_ceiling_in_target_spec_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_spec = spec.replace("1.95 V", "1.92 V")
        misses = check_all(dr26, bad_spec, proposal, netlist)
        self.assertTrue(any("spec/target-spec.md `## Absolute limits` omits DR-026 core_fet_ceiling" in m for m in misses), misses)

    def test_no_correction_note_in_dr26_skips_correction_note_gate(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        dr26_without_note = dr26.split("## Correction note")[0]
        proposal_without_note = proposal.replace(
            "DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844",
            "DR-026-absolute-maximum-ratings.md",
        )
        self.assertEqual(check_all(dr26_without_note, spec, proposal_without_note, netlist), [])


class TestLiveTree(unittest.TestCase):
    def test_live_repo_absolute_limits_and_dr26_correction_note(self) -> None:
        misses = check_all(
            DR26_PATH.read_text(encoding="utf-8"),
            TARGET_SPEC_PATH.read_text(encoding="utf-8"),
            PROPOSAL_PATH.read_text(encoding="utf-8"),
            TOP_NETLIST_PATH.read_text(encoding="utf-8"),
        )
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
