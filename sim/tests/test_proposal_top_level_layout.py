"""Guard top-level composed layout facts in the Chipalooza proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` states top-level layout facts in
Sections 2, 3, 5, and 7 that fell behind ``layout/sar-adc-top/reports/LATEST``
without tripping the 38 checks in ``docs/chipalooza/check_proposal_citations.py``:

- Section 2.2's ``VPWR``/``VGND`` row still named the retired
  ``seln_inverters`` macro instead of ``top_glue`` (replaced by issue #401).
- Sections 2.2, 5, and 7 item 9 still stated ``692 devices`` (and Section 5
  still wrote ``GND|VGND`` instead of ``GND|VGND|VSS``) from the pre-#440/#401
  extraction, whereas ``reports/LATEST/extract.json`` reports ``GND|VGND|VSS``
  with ``884`` devices.
- Section 3 still asserted that DR-017's decoupling capacitors exist in
  ``design/`` only and are not placed in ``layout/sar-adc-top/`` (placed since
  issue #440), that the ``SELn<i>`` inverter staleness still costs the composed
  top-level GDS (closed by issue #401), and that #103 still waits on a
  ``klayout-tools`` release per the 2026-10-03 update (superseded by DR-031).
- Sections 3 and 7 item 1 still called superseded ``20261027-183429-b96026c2``
  "the current record" beside "67 mismatches", carried "89 on the current
  record" without the word "mismatches", and stated that the ``0.108 mm²``
  readout "stands on the current record" (area is ``0.112 mm²`` since #401).

This module guards those invariants against ``layout/sar-adc-top/reports/LATEST``
without adding a 39th ``check_*`` function to the frozen citation gate
(``docs/citation-gate.md``). Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import json
import re
import runpy
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
STD_CELL_MACROS = runpy.run_path(
    str(REPO_ROOT / "layout" / "sar-adc-top" / "bin" / "build_layout.py")
)["STD_CELL_MACROS"]

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_RE_TEMPLATE = r"^##[ \t]+{num}\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)"

VPWR_VGND_ROW_RE = re.compile(
    r"^\|[ \t]*`VPWR`,[ \t]*`VGND`[ \t]*\|(?P<rest>[^\n]+)$",
    re.MULTILINE,
)
STD_CELL_MACROS_RE = re.compile(
    r"(?:(?P<count>one|two|three|four|five|\d+)\s+`?sky130_fd_sc_hd`?\s+)?"
    r"standard-cell\s+macros\s*\((?P<macros>[^)]+)\)",
    re.IGNORECASE,
)
COUNT_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}
BACKTICK_IDENT_RE = re.compile(r"`([A-Za-z0-9_]+)`")
DECAP_PLACEMENTS_RE = re.compile(
    r"\bplaced\s+(?P<count>\w+)\s+decoupling\s+unit\s+cells\s*\((?P<cells>[^)]+)\)",
    re.IGNORECASE,
)

EXTRACTION_GROUND_NET_RE = re.compile(
    r"(?:(?:composed|composition's\s+own)\s+extraction\s+reports\s+[^.\n]{0,80}?"
    r"`(?P<net1>GND\|VGND(?:\|[A-Za-z0-9_]+)*)`\s*(?:,\s*|\(\s*)(?P<count1>\d+)\s+devices"
    r"|`(?P<net2>GND\|VGND(?:\|[A-Za-z0-9_]+)*)`\s+on\s+the\s+current\s+record"
    r"(?:\s*\(`[^`]+`\))?,\s*(?P<count2>\d+)\s+devices)",
    re.IGNORECASE | re.DOTALL,
)

DECAP_UNPLACED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        'claims DR-017 decap devices "exist in `design/` only"',
        re.compile(r"\*\*They\s+exist\s+in\s+`design/`\s+only\*\*", re.IGNORECASE),
    ),
    (
        'claims "no `layout/sar-adc-top/` composition places them yet"',
        re.compile(
            r"no\s+`layout/sar-adc-top/`\s+composition\s+places\s+them\s+yet\b",
            re.IGNORECASE,
        ),
    ),
    (
        'claims "every DRC/LVS record under that directory predates them"',
        re.compile(
            r"every\s+DRC/LVS\s+record\s+under\s+that\s+directory\s+predates\s+them\b",
            re.IGNORECASE,
        ),
    ),
)

CURRENT_RECORD_STAMP_RE = re.compile(
    r"\bon\s+(?:the\s+current\s+record|`layout/sar-adc-top/reports/LATEST`)"
    r"\s*(?:,\s*|\(\s*)`(?P<stamp>\d{8}-\d{6}-[0-9a-f]+)`",
    re.IGNORECASE,
)
SHORTHAND_MISMATCH_CURRENT_RE = re.compile(
    r"\b(?:and\s+)?(?P<count>\d+)(?:\s+mismatches)?\s+on\s+the\s+current\s+record\b",
    re.IGNORECASE,
)
CURRENT_AREA_STANDS_RE = re.compile(
    r"the\s+≈\s*(?P<area>\d+\.\d+)\s*mm²\s+readout\s+stands\s+on\s+the\s+current\s+record\b",
    re.IGNORECASE,
)
STALE_SELN_TOP_GAP_RE = re.compile(
    r"still\s+costs\s+`layout/seln-inverters/`\s+and\s+the\s+composed\s+top-level\s+GDS\b",
    re.IGNORECASE,
)
STALE_KLT_RELEASE_WAIT_RE = re.compile(
    r"waits\s+on\s+a\s+`klayout-tools`\s+release\s*\(§7\s+Item\s+1,\s*2026-10-03\s+update\)",
    re.IGNORECASE,
)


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


def load_top_level_artifacts(repo_root: Path) -> dict:
    top_reports = repo_root / "layout" / "sar-adc-top" / "reports"
    latest_id = (top_reports / "LATEST").read_text(encoding="utf-8").strip()
    report_dir = top_reports / latest_id
    compose = json.loads((report_dir / "compose.json").read_text(encoding="utf-8"))
    extract = json.loads((report_dir / "extract.json").read_text(encoding="utf-8"))
    lvs = json.loads((report_dir / "lvs.json").read_text(encoding="utf-8"))

    cell_blocks = {
        b["id"] for b in compose.get("blocks", []) if b.get("source") == "cell"
    }
    decap_blocks = [
        b["id"]
        for b in compose.get("blocks", [])
        if b.get("generator") == "cap_array" and b["id"].startswith("decap_")
    ]
    bbox = compose["bbox_um"]
    area_mm2 = ((bbox["x1"] - bbox["x0"]) * (bbox["y1"] - bbox["y0"])) / 1_000_000.0

    ground_nets = [
        n
        for n in extract.get("nets", [])
        if "GND" in n.get("name", "").split("|")
        and "VGND" in n.get("name", "").split("|")
    ]
    if len(ground_nets) != 1:
        raise AssertionError(
            f"expected exactly one merged GND/VGND net in {report_dir / 'extract.json'}, "
            f"found {len(ground_nets)}"
        )

    return {
        "latest_id": latest_id,
        "cell_blocks": cell_blocks,
        "decap_blocks": decap_blocks,
        "area_mm2_str": f"{area_mm2:.3f}",
        "ground_net_name": ground_nets[0]["name"],
        "ground_net_devices": int(ground_nets[0]["device_count"]),
        "mismatch_count": int(lvs["mismatch_count"]),
    }


def stated_count(token: str) -> int | None:
    return int(token) if token.isdigit() else COUNT_WORDS.get(token.lower())


def check_vpwr_vgnd_macro_list(proposal_text: str, repo_root: Path) -> list[str]:
    artifacts = load_top_level_artifacts(repo_root)
    sec2 = section_body(proposal_text, 2)
    row_match = VPWR_VGND_ROW_RE.search(sec2)
    if not row_match:
        return ["Section 2.2 has no visible `VPWR`, `VGND` pad-table row"]
    macro_match = STD_CELL_MACROS_RE.search(row_match.group("rest"))
    if not macro_match:
        return [
            (
                "Section 2.2 `VPWR`, `VGND` row does not state its "
                "`standard-cell macros (...)` list"
            )
        ]
    named = BACKTICK_IDENT_RE.findall(macro_match.group("macros"))
    if not named:
        return [
            (
                "Section 2.2 `VPWR`, `VGND` `standard-cell macros (...)` list names "
                "no backticked macro identifiers"
            )
        ]
    misses: list[str] = []
    count_token = macro_match.group("count")
    if count_token is not None:
        expected_count = stated_count(count_token)
        if expected_count is not None and len(set(named)) != expected_count:
            misses.append(
                f"Section 2.2 `VPWR`, `VGND` row declares {count_token} "
                f"standard-cell macro(s), but lists {len(set(named))} distinct "
                f"identifier(s): {named}"
            )
    if sorted(named) != sorted(STD_CELL_MACROS):
        misses.append(
            f"Section 2.2 `VPWR`, `VGND` row lists {named} as standard-cell "
            f"macros, but the layout declares {list(STD_CELL_MACROS)}"
        )
    unplaced = set(STD_CELL_MACROS) - artifacts["cell_blocks"]
    if unplaced:
        misses.append(
            f"Standard-cell macros {sorted(unplaced)} are missing from "
            f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/compose.json`"
        )
    return misses


def check_merged_ground_net_claims(proposal_text: str, repo_root: Path) -> list[str]:
    artifacts = load_top_level_artifacts(repo_root)
    expected_net = artifacts["ground_net_name"]
    expected_count = artifacts["ground_net_devices"]
    # GFM removes the escape on pipes inside table cells before rendering code.
    visible = re.sub(
        r"^\|.*$",
        lambda row: row[0].replace(r"\|", "|"),
        visible_text(proposal_text),
        flags=re.MULTILINE,
    )

    matches = list(EXTRACTION_GROUND_NET_RE.finditer(visible))
    if not matches:
        return [
            (
                "proposal contains no visible present-tense merged `GND`/`VGND` "
                "composed-extraction net/device-count statement to verify"
            )
        ]

    misses: list[str] = []
    row = re.search(
        r"^\|[ \t]*`GND`[ \t]*\|.*$", section_body(proposal_text, 2), re.MULTILINE
    )
    cells = (
        re.split(r"(?<!\\)\|", row[0].rstrip().removeprefix("|").removesuffix("|"))
        if row
        else []
    )
    if len(cells) != 5:
        misses.append("Section 2.2 `GND` pad-table row must have five columns")
    elif not EXTRACTION_GROUND_NET_RE.search(cells[-1].replace(r"\|", "|")):
        misses.append(
            "Section 2.2 `GND` Notes cell is missing the merged net and device count"
        )
    for match in matches:
        net = match.group("net1") or match.group("net2")
        count = int(match.group("count1") or match.group("count2"))
        line_num = visible.count("\n", 0, match.start()) + 1
        if net != expected_net:
            misses.append(
                f"line ~{line_num}: states merged ground net `{net}`, but "
                f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/extract.json` "
                f"reports `{expected_net}`"
            )
        if count != expected_count:
            misses.append(
                f"line ~{line_num}: states `{net}` has {count} devices, but "
                f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/extract.json` "
                f"reports {expected_count} devices"
            )
    return misses


def check_decap_placement_claims(proposal_text: str, repo_root: Path) -> list[str]:
    artifacts = load_top_level_artifacts(repo_root)
    placed = artifacts["decap_blocks"]
    sec3 = section_body(proposal_text, 3)
    misses: list[str] = []
    claim = DECAP_PLACEMENTS_RE.search(sec3)
    if not claim:
        misses.append(
            "Section 3 is missing the decoupling unit cell count and placement list"
        )
    else:
        named = BACKTICK_IDENT_RE.findall(claim["cells"])
        count = stated_count(claim["count"])
        if count != len(placed) or sorted(named) != sorted(placed):
            misses.append(
                f"Section 3 claims {claim['count']} decoupling unit cells {named}, but "
                f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/compose.json` "
                f"places {len(placed)}: {sorted(placed)}"
            )
    for label, pattern in DECAP_UNPLACED_PATTERNS:
        if placed and pattern.search(sec3):
            misses.append(
                f"Section 3 {label}, but "
                f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/compose.json` "
                f"places {len(artifacts['decap_blocks'])} decoupling cell(s): "
                f"{artifacts['decap_blocks']}"
            )
    return misses


def check_current_record_prose_claims(proposal_text: str, repo_root: Path) -> list[str]:
    artifacts = load_top_level_artifacts(repo_root)
    latest_id = artifacts["latest_id"]
    mismatch_count = artifacts["mismatch_count"]
    expected_area = artifacts["area_mm2_str"]
    visible = visible_text(proposal_text)

    misses: list[str] = []
    for match in CURRENT_RECORD_STAMP_RE.finditer(visible):
        stamp = match.group("stamp")
        if stamp != latest_id:
            line_num = visible.count("\n", 0, match.start()) + 1
            misses.append(
                f"line ~{line_num}: calls `{stamp}` the current record, but "
                f"`layout/sar-adc-top/reports/LATEST` resolves to `{latest_id}`"
            )

    for match in SHORTHAND_MISMATCH_CURRENT_RE.finditer(visible):
        claimed = int(match.group("count"))
        if claimed != mismatch_count:
            line_num = visible.count("\n", 0, match.start()) + 1
            misses.append(
                f"line ~{line_num}: states `{match.group(0)}`, but "
                f"`layout/sar-adc-top/reports/{latest_id}/lvs.json` reports "
                f"{mismatch_count} mismatches"
            )

    for match in CURRENT_AREA_STANDS_RE.finditer(visible):
        claimed_area = match.group("area")
        if claimed_area != expected_area:
            line_num = visible.count("\n", 0, match.start()) + 1
            misses.append(
                f"line ~{line_num}: states the ≈ {claimed_area} mm² readout "
                f"stands on the current record, but "
                f"`layout/sar-adc-top/reports/{latest_id}/compose.json` spans "
                f"≈ {expected_area} mm²"
            )
    return misses


def check_section_3_composition_status(
    proposal_text: str, repo_root: Path
) -> list[str]:
    artifacts = load_top_level_artifacts(repo_root)
    sec3 = section_body(proposal_text, 3)
    misses: list[str] = []

    if (
        "top_glue" in artifacts["cell_blocks"]
        and "seln_inverters" not in artifacts["cell_blocks"]
        and STALE_SELN_TOP_GAP_RE.search(sec3)
    ):
        misses.append(
            "Section 3 still states that `SELn<i>` inverter staleness costs "
            "`layout/seln-inverters/` and the composed top-level GDS, but "
            f"`layout/sar-adc-top/reports/{artifacts['latest_id']}/compose.json` "
            "composes `top_glue` instead of `seln_inverters`"
        )

    dr031_files = sorted((repo_root / "spec" / "decision-records").glob("DR-031-*.md"))
    if dr031_files and STALE_KLT_RELEASE_WAIT_RE.search(sec3):
        misses.append(
            "Section 3 still states #103 waits on a `klayout-tools` release "
            "(2026-10-03 update), superseded by "
            f"`spec/decision-records/{dr031_files[0].name}`"
        )
    return misses


def check_all(proposal_text: str, repo_root: Path) -> list[str]:
    return (
        check_vpwr_vgnd_macro_list(proposal_text, repo_root)
        + check_merged_ground_net_claims(proposal_text, repo_root)
        + check_decap_placement_claims(proposal_text, repo_root)
        + check_current_record_prose_claims(proposal_text, repo_root)
        + check_section_3_composition_status(proposal_text, repo_root)
    )


class TestProposalTopLevelLayout(unittest.TestCase):
    LATEST = "20261203-015327-2ebfc40f"

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        report_dir = self.root / "layout" / "sar-adc-top" / "reports" / self.LATEST
        report_dir.mkdir(parents=True)
        (report_dir.parent / "LATEST").write_text(f"{self.LATEST}\n", encoding="utf-8")
        self.compose_path = report_dir / "compose.json"
        self.compose_path.write_text(
            json.dumps(
                {
                    "bbox_um": {"x0": -30.25, "y0": -161.6, "x1": 260.25, "y1": 224.6},
                    "blocks": [
                        {"id": "cdac_array", "source": "cell"},
                        {"id": "sampling_frontend", "source": "cell"},
                        {"id": "comparator", "source": "cell"},
                        {"id": "sar_sequencer", "source": "cell"},
                        {"id": "top_glue", "source": "cell"},
                        {"id": "halflsb_offset", "source": "cell"},
                        *[
                            {
                                "id": name,
                                "source": "generator_report",
                                "generator": "cap_array",
                            }
                            for name in ("decap_a0", "decap_a1", "decap_d0", "decap_d1")
                        ],
                    ],
                }
            ),
            encoding="utf-8",
        )
        (report_dir / "extract.json").write_text(
            json.dumps(
                {
                    "nets": [
                        {"name": "VDD", "device_count": 44},
                        {"name": "GND|VGND|VSS", "device_count": 884},
                    ]
                }
            ),
            encoding="utf-8",
        )
        (report_dir / "lvs.json").write_text(
            json.dumps({"status": "mismatch", "mismatch_count": 67, "error_count": 66}),
            encoding="utf-8",
        )
        dr_dir = self.root / "spec" / "decision-records"
        dr_dir.mkdir(parents=True)
        (dr_dir / "DR-031-top-level-lvs-ground-join-hint.md").write_text(
            "# DR-031\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _valid_doc(self) -> str:
        return (
            "## 2. I/O list\n"
            "\n"
            "| Signal | Dir | Slot | Count | Notes |\n"
            "|---|---|---|---|---|\n"
            "| `VPWR`, `VGND` | supply | rail | — | Digital supply for the two "
            "`sky130_fd_sc_hd` standard-cell macros (`sar_sequencer`, `top_glue`). |\n"
            "| `GND` | supply | return | — | This block's own composed extraction "
            r"reports `GND` and `VGND` as one net (`GND\|VGND\|VSS`, 884 devices "
            f"on `layout/sar-adc-top/reports/LATEST`, `{self.LATEST}` — "
            "was 692 devices before #440/#401). |\n"
            "\n"
            "## 3. Functional description\n"
            "\n"
            "DR-017 decoupling caps are placed in `layout/sar-adc-top/`.\n"
            "Issue #440 (`20260926-081248-203cca3`) placed four decoupling unit cells\n"
            "(`decap_a0`/`decap_a1` and `decap_d0`/`decap_d1`). "
            f"The measured ESR is on `layout/sar-adc-top/reports/LATEST`, `{self.LATEST}`.\n"
            "Stays UNMET/BLOCKED (67 mismatches on the current record, "
            f"`{self.LATEST}`).\n"
            "\n"
            "## 5. Test-plan outline\n"
            "\n"
            "This composition's own extraction reports them as the single net "
            f"`GND|VGND|VSS` (884 devices on `layout/sar-adc-top/reports/LATEST`, `{self.LATEST}`; "
            "was `GND|VGND`, 692 devices in DR-012's pre-#377/#440/#401 baseline).\n"
            "\n"
            "## 7. Open items\n"
            "\n"
            f"1. **Top-level layout.** 67 mismatches on the current record, `{self.LATEST}`.\n"
            "   The ≈ 0.108 mm² readout stood on the then-current record.\n"
            f"9. **ERC.** (`GND|VGND|VSS` on the current record (`{self.LATEST}`), "
            "884 devices).\n"
        )

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_all(self._valid_doc(), self.root), [])

    def test_retired_seln_inverters_in_vpwr_row_fails(self) -> None:
        bad = self._valid_doc().replace("`top_glue`", "`seln_inverters`")
        misses = check_vpwr_vgnd_macro_list(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("seln_inverters", misses[0])

    def test_dropped_macro_in_vpwr_row_fails(self) -> None:
        bad = self._valid_doc().replace(
            "(`sar_sequencer`, `top_glue`)", "(`sar_sequencer`)"
        )
        misses = check_vpwr_vgnd_macro_list(bad, self.root)
        self.assertTrue(any("declares two" in miss for miss in misses), misses)

    def test_analog_cell_cannot_replace_a_digital_macro(self) -> None:
        bad = self._valid_doc().replace("`top_glue`", "`comparator`")
        misses = check_vpwr_vgnd_macro_list(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("comparator", misses[0])
        self.assertIn("top_glue", misses[0])

    def test_unescaped_ground_net_splits_the_notes_cell(self) -> None:
        bad = self._valid_doc().replace(r"GND\|VGND\|VSS", "GND|VGND|VSS")
        misses = check_merged_ground_net_claims(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("five columns", misses[0])

    def test_stale_ground_net_device_count_fails(self) -> None:
        bad = self._valid_doc().replace("884 devices", "692 devices")
        misses = check_merged_ground_net_claims(bad, self.root)
        self.assertEqual(len(misses), 3, misses)
        for miss in misses:
            self.assertIn("692", miss)
            self.assertIn("884", miss)

    def test_stale_ground_net_name_without_vss_fails(self) -> None:
        bad = self._valid_doc().replace(
            "the single net `GND|VGND|VSS` (884",
            "the single net `GND|VGND` (884",
        )
        misses = check_merged_ground_net_claims(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("`GND|VGND`", misses[0])
        self.assertIn("`GND|VGND|VSS`", misses[0])

    def test_missing_ground_net_claims_fails_non_vacuously(self) -> None:
        bad = self._valid_doc().replace("884 devices", "eight hundred devices")
        misses = check_merged_ground_net_claims(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("no visible present-tense", misses[0])

    def test_unplaced_decap_claims_in_section_3_fail(self) -> None:
        bad = self._valid_doc().replace(
            "DR-017 decoupling caps are placed in `layout/sar-adc-top/`.",
            "**They exist in `design/` only**: no `layout/sar-adc-top/` "
            "composition places them yet, so every DRC/LVS record under that "
            "directory predates them.",
        )
        misses = check_decap_placement_claims(bad, self.root)
        self.assertEqual(len(misses), 3, misses)

    def test_missing_decap_placements_fail(self) -> None:
        compose = json.loads(self.compose_path.read_text())
        for missing in ({"decap_a0"}, {"decap_a0", "decap_a1", "decap_d0", "decap_d1"}):
            with self.subTest(missing=missing):
                blocks = [b for b in compose["blocks"] if b["id"] not in missing]
                self.compose_path.write_text(json.dumps({**compose, "blocks": blocks}))
                misses = check_decap_placement_claims(self._valid_doc(), self.root)
                self.assertTrue(misses)
                self.assertIn("decap_a0", " ".join(misses))

    def test_wrong_decap_placement_list_or_count_fails(self) -> None:
        for old, new in (("`decap_a1`", "`decap_d1`"), ("placed four", "placed three")):
            with self.subTest(new=new):
                bad = self._valid_doc().replace(old, new)
                self.assertTrue(check_decap_placement_claims(bad, self.root))

    def test_stale_current_record_stamp_fails(self) -> None:
        bad = self._valid_doc().replace(self.LATEST, "20261027-183429-b96026c2")
        misses = check_current_record_prose_claims(bad, self.root)
        self.assertEqual(len(misses), 6, misses)
        for miss in misses:
            self.assertIn("20261027-183429-b96026c2", miss)
            self.assertIn(self.LATEST, miss)

    def test_explicit_latest_citations_fail_individually(self) -> None:
        doc = self._valid_doc()
        citation = f"`layout/sar-adc-top/reports/LATEST`, `{self.LATEST}`"
        starts = [m.start() for m in re.finditer(re.escape(citation), doc)]
        self.assertEqual(len(starts), 3)
        for start in starts:
            with self.subTest(start=start):
                bad = doc[:start] + doc[start:].replace(
                    self.LATEST, "20261027-183429-b96026c2", 1
                )
                misses = check_current_record_prose_claims(bad, self.root)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("20261027-183429-b96026c2", misses[0])

    def test_shorthand_stale_mismatch_count_on_current_record_fails(self) -> None:
        bad = self._valid_doc().replace(
            "1. **Top-level layout.**",
            "1. **Top-level layout.** (88 on old, and 89 on the current record).",
        )
        misses = check_current_record_prose_claims(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("89 on the current record", misses[0])
        self.assertIn("67 mismatches", misses[0])

    def test_stale_area_stands_on_current_record_fails(self) -> None:
        bad = self._valid_doc().replace(
            "The ≈ 0.108 mm² readout stood on the then-current record.",
            "The ≈ 0.108 mm² readout stands on the current record.",
        )
        misses = check_current_record_prose_claims(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("0.108", misses[0])
        self.assertIn("0.112", misses[0])

    def test_stale_section_3_seln_gap_and_klt_release_wait_fail(self) -> None:
        bad = self._valid_doc().replace(
            "DR-017 decoupling caps are placed in `layout/sar-adc-top/`.",
            "See §7 Item 1 for what that same staleness still costs "
            "`layout/seln-inverters/` and the composed top-level GDS. "
            "It waits on a `klayout-tools` release (§7 Item 1, 2026-10-03 update).",
        )
        misses = check_section_3_composition_status(bad, self.root)
        self.assertEqual(len(misses), 2, misses)
        self.assertIn("seln_inverters", misses[0])
        self.assertIn("DR-031", misses[1])


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_top_level_layout_matches_the_tree(self) -> None:
        misses = check_all(PROPOSAL_PATH.read_text(encoding="utf-8"), REPO_ROOT)
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
