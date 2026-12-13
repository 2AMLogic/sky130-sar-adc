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
from collections import Counter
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
FILE_OR_DEVICE_COUNT = r"(?<![\w.,])(-?(?:\d{1,3}(?:,\d{3})+|\d+))"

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

PROPOSAL_BULLET_RE = re.compile(
    r"^- \*\*([^\n]+?)\*\*(.*?)(?=^\S|\Z)", re.MULTILINE | re.DOTALL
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
        if first.startswith(("---", "pin / quantity")):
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


def normalize_prose(text: str) -> str:
    return " ".join(text.replace("−", "-").replace("`", "").replace("**", "").split())


def voltage_interval_pattern(lower: str, quantity: str, upper: str) -> str:
    # A word boundary alone can split a signed decimal at its sign or point.
    # Allow sentence punctuation after the upper endpoint.
    return rf"(?<![\w.,+-]){lower} ≤ {quantity} ≤ {upper}\b(?![.,]\d)"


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
        if len(dr_row) < 2 or len(spec_row) < 2:
            misses.append(f"Absolute-limits table row {idx} is missing a limit cell")
            continue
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
        return [
            "DR-026 is missing expected key absolute-limit figures: "
            + ", ".join(missing_from_dr)
        ]

    figure = {key: re.escape(normalize_prose(value)) for key, value in figures.items()}
    core = figure["core_fet_ceiling"]
    core_volts = re.escape(
        normalize_prose(figures["core_fet_ceiling"]).removesuffix(" V")
    )
    mim = figure["mim_ceiling"]
    analog = rf"0 to {core} above GND, never above VDD\b"
    clock = rf"[Bb]etween VGND and VPWR, at most {core} above VGND\b"
    vdd_crossing = rf"\bVDD - VGND ≤ {core}\b"
    vpwr_crossing = rf"\bVPWR - GND ≤ {core}\b"
    zero = r"[+-]?0(?:\.0+)?"
    fixed_gate = voltage_interval_pattern(zero, "VREFP - VGND", core)
    mim_formula = rf"abs\(Vplate1 - Vplate2\) ≤ {mim}\b"
    output_window = "VGND ≤ Vout ≤ VPWR"
    output_span = rf"span ≤\s*{core}\b"

    bullets = {
        normalize_prose(label): normalize_prose(body)
        for label, body in PROPOSAL_BULLET_RE.findall(proposal_abs)
    }
    proposal_outputs = re.search(
        r"^For `DOUT9\.\.DOUT0`[^\n]*(?:\n(?!\s*\n)[^\n]+)*",
        proposal_abs,
        re.MULTILINE,
    )
    prop_doc = "challenge-4-proposal.md `### Absolute limits`"
    spec_doc = "spec/target-spec.md `## Absolute limits`"
    misses: list[str] = []

    def require(document: str, label: str, statement: str, *patterns: str) -> None:
        for pattern in patterns:
            if not re.search(pattern, statement):
                misses.append(f"{document}: {label} disagrees with DR-026 (expected /{pattern}/)")

    rows_by_document = {
        document: {
            normalize_row_key(row[0]): normalize_prose(" ".join(row[1:3]))
            for row in parse_markdown_table_rows(section)
        }
        for document, section in (
            ("DR-026 `## Decision`", dr26_decision),
            (spec_doc, spec_abs),
        )
    }

    # Require each bound in its own limit cell or bullet.
    pin_windows = (
        ("VDD core_fet_ceiling", ("vdd",), "VDD (analog supply)", rf"0 to {core} above GND\b", (vdd_crossing,)),
        ("VPWR core_fet_ceiling", ("vpwr",), "VPWR (digital supply)", rf"0 to {core} above VGND\b", (vpwr_crossing,)),
        ("VINP/VINN/VCM", ("vinp, vinn", "vcm"), "VINP, VINN and VCM", analog, ()),
        ("VREFP/VREFN", ("vrefp, vrefn",), "VREFP, VREFN", analog, (fixed_gate,)),
        ("CLK/RST_B", ("clk, rst_b",), "CLK, RST_B", clock, ()),
    )
    output_label = "DOUT9..DOUT0/BUSY"
    for document, rows in rows_by_document.items():
        for label, keys, _, opening, constraints in pin_windows:
            for key in keys:
                require(document, label, rows.get(key, ""), rf"^{opening}", *constraints)
        mim_row = next((row for key, row in rows.items() if "cap_mim_m3_1" in key), "")
        require(document, "MiM mim_ceiling", mim_row, rf"^{mim_formula}")
        require(document, output_label, rows.get("dout9..dout0, busy", ""), output_window, output_span)

    for label, _, bullet, opening, constraints in pin_windows:
        require(prop_doc, label, bullets.get(bullet, ""), rf"^— {opening}", *constraints)
    require(prop_doc, "MiM mim_ceiling", bullets.get("MiM capacitors.", ""), mim_formula)

    spec_rows = rows_by_document[spec_doc]
    require(
        spec_doc, output_label, spec_rows.get("dout9..dout0, busy", ""),
        rf"\bVout - VPWR in \[-{core_volts}, 0\] V for the PFET\b",
        rf"\bVout - VGND in \[0, {core_volts}\] V for the NFET\b",
    )
    require(
        prop_doc, output_label, bullets.get("CLK, RST_B", ""),
        r"\bFor DOUT9\.\.DOUT0 and BUSY, this powered rail window\b",
    )
    require(
        prop_doc, output_label,
        normalize_prose(proposal_outputs.group()) if proposal_outputs else "",
        rf"between the instantaneous powered rails with VPWR - VGND ≤ {core}\b",
        voltage_interval_pattern(f"-{core}", "Vout - VPWR", zero),
        voltage_interval_pattern(zero, "Vout - VGND", core),
    )

    grid = figure["grid_top_supply"]
    alloc = figure["die_return_alloc"]
    clk_low = figure["clk_vgnd_margin"]
    clk_high = figure["vpwr_clk_margin"]
    pex_schem = figure["boost_p_pex_schem"]
    pex_ext = figure["boost_p_pex_ext"]
    vrefp = figure["vrefp_excursion"]
    vrefn = figure["vrefn_excursion"]
    rstb = figure["rstb_excursion"]
    prop_return = bullets.get("Die-return offset.", "")
    spec_return = spec_rows.get("vgnd - gnd at the die pins", "")
    spec_prose = normalize_prose(spec_abs)

    for document, statement in ((spec_doc, spec_return), (prop_doc, prop_return)):
        require(document, "die_return_alloc", statement, rf"[Hh]istorical allocation of {alloc}\b")
        require(document, "clk_vgnd_margin", statement, rf"min\(CLK - VGND\) = {clk_low}\b")
        require(document, "vpwr_clk_margin", statement, rf"min\(VPWR - CLK\) = {clk_high}\b")

    require(spec_doc, "grid_top_supply", spec_prose, rf"supply points are 1\.62, 1\.80 and {grid}\b")
    require(prop_doc, "grid_top_supply", normalize_prose(proposal_abs), rf"grid's top supply point, {grid}\b")
    require(
        spec_doc, "bootstrap schematic/extracted peaks", spec_rows.get("internal bootstrap nodes", ""),
        rf"(?<![\w.+-]){pex_schem} schematic, {pex_ext} extracted\b",
    )
    require(
        prop_doc, "bootstrap schematic/extracted peaks", bullets.get("Open, with no number stated", ""),
        rf"(?<![\w.+-]){pex_schem} schematic and {pex_ext} extracted\b",
    )
    require(
        spec_doc, "clock lower/upper margins", spec_prose,
        rf"clock margins of {clk_low} at the lower bound and {clk_high} at the upper bound\b",
    )
    require(
        spec_doc, "VREFP/VREFN/RST_B excursions", spec_prose,
        rf"fixed drives missed by {vrefp} mV \(VREFP\), {vrefn} mV \(VREFN\) and {rstb} mV \(RST_B\)",
    )
    require(
        prop_doc, "VREFP/VREFN/RST_B excursions", prop_return,
        rf"VREFP, VREFN and RST_B cross their chosen die-pin windows by {vrefp}, {vrefn} and {rstb} mV respectively\b",
    )
    return misses


def check_proposal_abs_coverage(proposal_abs: str) -> list[str]:
    misses: list[str] = []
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


def spice_model_counts(netlist: str) -> Counter[tuple[str, str]]:
    """Count X and C cards by device letter and model, folding xschem's '+' lines."""
    cards: list[str] = []
    for raw in netlist.splitlines():
        line = re.split(r";|//|(?:^|\s)\$", raw, maxsplit=1)[0].strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+") and cards:
            cards[-1] += " " + line[1:].strip()
        else:
            cards.append(line)

    counts: Counter[tuple[str, str]] = Counter()
    for card in cards:
        letter = card[0].lower()
        if letter in ("x", "c"):
            # The model is the last positional field before any parameter assignments.
            positional = re.split(r"\s+(?:params:|[^\s=]+\s*=)", card.lower(), maxsplit=1)[0]
            model = positional.split()[-1]
            counts[letter, model] += 1
    return counts


def check_netlist_device_counts(
    netlist_text: str,
    dr26_decision: str,
    spec_abs: str,
    proposal_abs: str,
    correction_summary: str,
) -> list[str]:
    misses: list[str] = []
    counts = spice_model_counts(netlist_text)
    mim_model = "sky130_fd_pr__cap_mim_m3_1"
    mim_count = counts["x", mim_model] + counts["c", mim_model]
    dfrtp1_count = counts["x", "sky130_fd_sc_hd__dfrtp_1"]
    special_nfet_count = dfrtp1_count * SPECIAL_NFETS_PER_DFRTP1

    count = FILE_OR_DEVICE_COUNT
    mim_pat = re.compile(rf"{count} (?:sky130_fd_pr__)?cap_mim_m3_1\b", re.IGNORECASE)
    special_pat = re.compile(
        rf"{count} (?:devices in dfrtp_1|(?:sky130_fd_pr__)?special_nfet_01v8|special NFETs)\b",
        re.IGNORECASE,
    )
    dfrtp_pat = re.compile(rf"{count} dfrtp_1\b", re.IGNORECASE)

    sections = (
        ("DR-026 `## Decision`", dr26_decision, True),
        ("spec/target-spec.md `## Absolute limits`", spec_abs, True),
        ("challenge-4-proposal.md `### Absolute limits`", proposal_abs, True),
        ("challenge-4-proposal.md §7 item 24", correction_summary, False),
    )
    claims = (
        (mim_pat, mim_count, "`sky130_fd_pr__cap_mim_m3_1`"),
        (special_pat, special_nfet_count, "`special_nfet_01v8`"),
        (dfrtp_pat, dfrtp1_count, "`dfrtp_1`"),
    )
    for doc_name, text, require_counts in sections:
        prose = normalize_prose(text)
        for pattern, expected, model in claims:
            matches = list(pattern.finditer(prose))
            if not matches and require_counts and pattern != dfrtp_pat:
                misses.append(f"{doc_name} omits the live netlist count of {expected} {model}")
            for match in matches:
                if int(match.group(1).replace(",", "")) != expected:
                    misses.append(
                        f"{doc_name} states {match.group()!r}, but the live netlist has {expected} {model}"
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


def correction_note_summary(items: dict[int, str]) -> str:
    bullets = re.split(r"\n[ \t]+- \*\*", items.get(24, ""))
    return next((bullet for bullet in bullets if CORRECTION_NOTE_LINK_RE.search(bullet)), "")


def check_correction_note_reconciliation(
    dr26_text: str, items: dict[int, str], summary: str
) -> list[str]:
    note = CORRECTION_NOTE_RE.search(strip_invisible(dr26_text))
    if note is None:
        return []

    misses: list[str] = []
    for item_num, item_text in sorted(items.items()):
        for match in STALE_844_OPEN_RE.finditer(item_text):
            misses.append(
                f"Section 7 item {item_num}: DR-026 already carries its #844 "
                f"Correction note on main, but prose still states {match.group(0)!r}"
            )

    if not summary:
        misses.append(
            "Section 7 does not reference DR-026's appended "
            "`## Correction note (2026-12-11, issue #844)`"
        )
        return misses

    dr_prose = normalize_prose(note.group(1))
    note_context = normalize_prose(summary)
    number = FILE_OR_DEVICE_COUNT
    for label, source_pattern, summary_pattern in (
        ("original worker count", rf"earlier draft's {number} total", rf"{number} as the original worker's unverified observation"),
        ("Curator total count", rf"returned {number} \(a third total count\)", rf"\(from {number} total"),
        ("unpacked-tree count", rf"identifying {number} as the unpacked-tree count", rf"{number} as the Curator worker's unpacked-tree count"),
        ("documentation-file count", rf"documentation-file count .*? still returned {number}", rf"documentation-file count still returned {number}"),
        ("zero keyword-sweep hits", rf"keyword sweeps still returned zero matches \({number} files\)", rf"keyword sweeps still returned {number} files"),
    ):
        expected = re.search(source_pattern, dr_prose)
        observed = re.search(summary_pattern, note_context)
        if not expected:
            misses.append(f"DR-026's #844 correction note omits the {label}")
        elif not observed or int(observed.group(1).replace(",", "")) != int(expected.group(1).replace(",", "")):
            misses.append(
                f"Section 7's DR-026 #844 correction-note summary must state "
                f"the {label} ({expected.group(1)})"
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
    items = section_7_items(proposal_text) if CORRECTION_NOTE_RE.search(strip_invisible(dr26_text)) else {}
    summary = correction_note_summary(items)
    return (
        check_table_parity(dr_dec, spec_abs)
        + check_key_figures_parity(dr26_text, dr_dec, spec_abs, prop_abs)
        + check_proposal_abs_coverage(prop_abs)
        + check_netlist_device_counts(netlist_text, dr_dec, spec_abs, prop_abs, summary)
        + check_correction_note_reconciliation(dr26_text, items, summary)
    )


class TestProposalAbsoluteLimits(unittest.TestCase):
    def _fixture_texts(self) -> tuple[str, str, str, str]:
        pin_rows = (
            "| `VPWR` (digital supply) | 0 to `1.95 V` above `VGND` | `VPWR − GND ≤ 1.95 V`; 84 special NFETs remain open |\n"
            "| 3a. `VINP`, `VINN` | 0 to `1.95 V` above `GND`, never above `VDD` | model |\n"
            "| 3b. `VCM` | 0 to `1.95 V` above `GND`, never above `VDD` | model |\n"
            "| `VREFP`, `VREFN` | 0 to `1.95 V` above `GND`, never above `VDD`. Keep `0 ≤ VREFP − VGND ≤ 1.95 V`. | model |\n"
            "| `CLK`, `RST_B` | Between `VGND` and `VPWR`, at most `1.95 V` above `VGND` | model |\n"
            "| `DOUT9..DOUT0`, `BUSY` | `VGND ≤ Vout ≤ VPWR` on powered rails with span ≤1.95 V. "
            "`Vout − VPWR` in [−1.95, 0] V for the PFET and `Vout − VGND` in [0, 1.95] V for the NFET. | model |\n"
        )
        clock_margins = "`min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV."
        dr26 = (
            "# DR-026\n\n"
            "## Decision\n\n"
            "| Pin / quantity | Limit | Basis |\n"
            "|---|---|---|\n"
            "| `VDD` (analog supply) | 0 to **1.95 V** above `GND` | `VDD − VGND ≤ 1.95 V` |\n"
            f"{pin_rows}"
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
            f"{clock_margins}\n\n"
            "## Correction note (2026-12-11, issue #844)\n\n"
            "1. The earlier draft's `8380` total ... returned **8381** (a third total count), "
            "identifying `8374` as the unpacked-tree count. Both keyword sweeps still returned "
            "**zero matches (0 files)** and the documentation-file count (`*.md`) still returned **17**.\n"
            '2. Corrected to "§7 item 12(a) is updated".\n'
        )
        spec = (
            "# Target spec\n\n"
            "## Absolute limits — PROPOSED 2026-11-13 (DR-026 via #834)\n\n"
            "| Pin / quantity | Limit | Kind |\n"
            "|---|---|---|\n"
            "| `VDD` (analog supply) | 0 to `1.95 V` above `GND` | `VDD − VGND ≤ 1.95 V` |\n"
            f"{pin_rows}"
            "| All 28 `sky130_fd_pr__cap_mim_m3_1` instance lines | `abs(Vplate1 − Vplate2) ≤ 5.0 V` | model |\n"
            "| Pin undershoot below the domain return | **open — no PDK-published rating** | — |\n"
            "| Internal bootstrap nodes (`G_P`/`G_N`) | **open** — 3.45918 V schematic, 2.98896 V extracted | open |\n"
            "| `VGND` − `GND` at the die pins | **open** | "
            f"Historical allocation of ±15 mV. {clock_margins} |\n"
            "| `sky130_fd_pr__special_nfet_01v8` (84 devices in `dfrtp_1` on `VPWR`) | **open — bound not carried by DR-026** | — |\n\n"
            "The ratified supply points are `1.62`, `1.80` and `1.98 V`.\n"
            "The clock margins of −3.771 mV at the lower bound and −4.566 mV at the upper bound were informational.\n"
            "The fixed drives missed by 5.19 mV (`VREFP`), 4.51 mV (`VREFN`) and 5.34 mV (`RST_B`).\n\n"
            "## What T1\n"
        )
        proposal = (
            "## 4. Target specification\n\n"
            "### Absolute limits\n\n"
            "The grid's top supply point, `1.98 V`, exceeds the published ceiling.\n\n"
            "- **`VDD` (analog supply)** — 0 to `1.95 V` above `GND`; `VDD − VGND ≤ 1.95 V`.\n"
            "- **`VPWR` (digital supply)** — 0 to `1.95 V` above `VGND`; `VPWR − GND ≤ 1.95 V`. 84 special NFETs remain open.\n"
            "- **`VINP`, `VINN` and `VCM`** — 0 to `1.95 V` above `GND`, never above `VDD`.\n"
            "- **`VREFP`, `VREFN`** — 0 to `1.95 V` above `GND`, never above `VDD`. Keep `0 ≤ VREFP − VGND ≤ 1.95 V`.\n"
            "- **`CLK`, `RST_B`** — between `VGND` and `VPWR`, at most `1.95 V` above `VGND`.\n"
            "  For **`DOUT9..DOUT0` and `BUSY`**, this powered rail window applies.\n"
            "- **MiM capacitors.** `abs(Vplate1 − Vplate2) ≤ 5.0 V` on all 28 `sky130_fd_pr__cap_mim_m3_1` instance lines.\n"
            "- **Die-return offset.** The limit for the current design with compliant\n"
            "  pin drives is **open**; historical allocation of **±15 mV**. "
            "`VREFP`, `VREFN` and `RST_B` cross their chosen die-pin windows by 5.19, 4.51 and 5.34 mV respectively.\n"
            f"  {clock_margins}\n"
            "- **Open, with no number stated**: pin undershoot below the domain return; "
            "operating temperature; storage temperature; ESD (HBM/CDM) plus latch-up current; "
            "internal bootstrap nodes (**3.45918 V schematic and 2.98896 V extracted**); "
            "84 `sky130_fd_pr__special_nfet_01v8` devices; `TOP_P` / `TOP_N`; "
            "`sky130_fd_pr__res_generic_po`.\n\n"
            "For `DOUT9..DOUT0` and `BUSY`, let the output lie between the instantaneous powered rails with `VPWR − VGND ≤ 1.95 V`.\n"
            "The PFET requires `−1.95 V ≤ Vout − VPWR ≤ 0`. The NFET requires `0 ≤ Vout − VGND ≤ 1.95 V`.\n\n"
            "---\n\n"
            "## 7. Open items\n\n"
            "20. **Follow-ups.** On 2026-12-12 #844 remained open (see item 24).\n\n"
            "24. **Reconciliation.** PR #1275 merged, closing #844 and appending "
            "[DR-026's Correction note](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844) "
            "without altering earlier text. It identifies 8380 as the original worker's unverified observation "
            "and 8374 as the Curator worker's unpacked-tree count (from 8381 total), confirms both keyword "
            "sweeps still returned 0 files and the documentation-file count still returned 17, "
            'and corrects "§7 gains item 12" to "§7 item 12(a) is updated".\n'
            "    The live netlist has `28` `cap_mim_m3_1` / `21` `dfrtp_1` (`84` `special_nfet_01v8`).\n"
            "    - **Other updates.** See item 17.\n\n"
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
        self.assertTrue(any("12 rows, but spec/target-spec.md" in m for m in misses), misses)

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
        self.assertEqual(len(misses), 4, misses)
        self.assertTrue(all("29 `sky130_fd_pr__cap_mim_m3_1`" in m for m in misses), misses)

    def test_dfrtp1_count_drift_fails_special_nfet_check(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_netlist = netlist + "Xff21 clk d q vgnd vgnd vpwr vpwr sky130_fd_sc_hd__dfrtp_1\n"
        misses = check_all(dr26, spec, proposal, bad_netlist)
        self.assertEqual(len(misses), 8, misses)
        self.assertEqual(sum("88 `special_nfet_01v8`" in m for m in misses), 7, misses)
        self.assertEqual(sum("22 `dfrtp_1`" in m for m in misses), 1, misses)

    def test_added_device_reports_same_drift_across_spice_spellings(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        for pins, model, params in (
            ("XChoff_extra BOT_OFF_N TOP_N", "sky130_fd_pr__cap_mim_m3_1", " W=1.9 L=1.9"),
            ("xring_extra CLK PH_SAMPLE RST_B VGND VGND VPWR VPWR PH_B9", "sky130_fd_sc_hd__dfrtp_1", ""),
        ):
            card = f"{pins} {model}{params}\n"
            expected = check_all(dr26, spec, proposal, netlist + card)
            self.assertTrue(expected, card)
            for separator in (" ", "\n+ ", "\n* wrapped instance\n+ "):
                for spelling in (model, model.upper()):
                    with self.subTest(model=spelling, separator=separator):
                        card = f"{pins}{separator}{spelling}{params}\n"
                        self.assertEqual(check_all(dr26, spec, proposal, netlist + card), expected)

    def test_spice_census_counts_only_the_model_field(self) -> None:
        model = "sky130_fd_pr__cap_mim_m3_1"
        deck = (
            f"Creal top bot\n+ {model.upper()}\n+ W=1.9 L=1.9\n"
            f"* Xdisabled top bot {model}\n"
            f"Xother {model} bot other_cell params: label={model} $ {model}\n"
        )
        self.assertEqual(spice_model_counts(deck), {("c", model): 1, ("x", "other_cell"): 1})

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
        bad_proposal = proposal.replace("8374 as the Curator", "the Curator")
        misses = check_all(dr26, spec, bad_proposal, netlist)
        self.assertTrue(any("unpacked-tree count (8374)" in m for m in misses), misses)

    def test_missing_zero_hits_in_correction_note_summary_fails(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        bad_proposal = proposal.replace("0 files", "1 file")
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
        self.assertTrue(any("spec/target-spec.md `## Absolute limits`: VDD core_fet_ceiling" in m for m in misses), misses)

    def test_no_correction_note_in_dr26_skips_correction_note_gate(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        dr26_without_note = dr26.split("## Correction note")[0]
        proposal_without_note = proposal.replace(
            "DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844",
            "DR-026-absolute-maximum-ratings.md",
        )
        self.assertEqual(check_all(dr26_without_note, spec, proposal_without_note, netlist), [])


    def assert_drift_detected(
        self, document: int, original: str, replacement: str, *findings: str
    ) -> None:
        texts = list(self._fixture_texts())
        self.assertEqual(texts[document].count(original), 1, original)
        texts[document] = texts[document].replace(original, replacement)
        misses = check_all(*texts)
        for finding in findings:
            self.assertIn(finding, "\n".join(misses))

    def test_one_pin_limit_drifts_while_other_pins_keep_the_ceiling(self) -> None:
        for document, statement in (
            (1, "| `VDD` (analog supply) | 0 to `1.95 V` above `GND` |"),
            (2, "- **`VDD` (analog supply)** — 0 to `1.95 V` above `GND`;"),
        ):
            with self.subTest(document=document):
                self.assert_drift_detected(document, statement, statement.replace("1.95", "2.50"), "VDD")

    def test_reference_input_bound_keeps_its_unit_and_rail(self) -> None:
        original = "Keep `0 ≤ VREFP − VGND ≤ 1.95 V`."
        for incorrect in ("0 ≤ VREFP − VGND ≤ 1.95 mV", "0 ≤ VREFP − GND ≤ 1.95 V"):
            with self.subTest(incorrect=incorrect):
                self.assert_drift_detected(
                    2, original, f"Keep `{incorrect}`.", "VREFP/VREFN"
                )

    def test_output_transistor_span_keeps_its_signed_endpoint(self) -> None:
        self.assert_drift_detected(
            1, "[−1.95, 0] V for the PFET", "[1.95, 0] V for the PFET", "DOUT9..DOUT0/BUSY"
        )

    def test_proposal_voltage_inequalities_use_the_entire_endpoint(self) -> None:
        for original, incorrect, finding in (
            ("Vout − VPWR ≤ 0", "Vout − VPWR ≤ 0.5 V", "DOUT9..DOUT0/BUSY"),
            ("0 ≤ Vout − VGND", "−1.0 ≤ Vout − VGND", "DOUT9..DOUT0/BUSY"),
            ("0 ≤ VREFP − VGND", "−1.0 ≤ VREFP − VGND", "VREFP/VREFN"),
        ):
            with self.subTest(incorrect=incorrect):
                self.assert_drift_detected(2, original, incorrect, finding)

    def test_signed_decimal_zero_is_a_valid_endpoint(self) -> None:
        dr26, spec, proposal, netlist = self._fixture_texts()
        proposal = proposal.replace("Vout − VPWR ≤ 0", "Vout − VPWR ≤ +0.00 V")
        proposal = proposal.replace("0 ≤ Vout − VGND", "−0.00 ≤ Vout − VGND")
        self.assertEqual(check_all(dr26, spec, proposal, netlist), [])

    def test_clock_margins_cannot_swap_between_rails(self) -> None:
        original = "`min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV."
        swapped = "`min(CLK − VGND)` = −4.566 mV and `min(VPWR − CLK)` = −3.771 mV."
        self.assert_drift_detected(2, original, swapped, "clk_vgnd_margin", "vpwr_clk_margin")

    def test_duplicate_special_nfet_counts_cannot_disagree(self) -> None:
        original = "84 devices in `dfrtp_1` on `VPWR`"
        self.assert_drift_detected(1, original, original.replace("84", "83"), "83", "84", "special_nfet_01v8")

    def test_correction_summary_device_count_uses_the_live_netlist(self) -> None:
        self.assert_drift_detected(
            2, "`21` `dfrtp_1`", "`20` `dfrtp_1`", "§7 item 24", "20 dfrtp_1", "21 `dfrtp_1`"
        )

    def test_correction_note_documentation_count_cannot_match_item_number(self) -> None:
        original = "documentation-file count still returned 17"
        self.assert_drift_detected(
            2, original, original.replace("17", "18"), "documentation-file count (17)"
        )

    def test_correction_note_total_and_unpacked_counts_cannot_swap(self) -> None:
        original = "8374 as the Curator worker's unpacked-tree count (from 8381 total)"
        swapped = original.replace("8374", "8,381").replace("8381", "8,374")
        self.assert_drift_detected(
            2, original, swapped, "Curator total count (8381)", "unpacked-tree count (8374)"
        )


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
