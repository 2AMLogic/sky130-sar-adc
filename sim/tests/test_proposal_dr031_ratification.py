"""Guard the proposal's record of PR #1272 and the DR-031 ratification (issue #121).

PR #1272 resubmitted the ``proposed`` decision record ``DR-031`` for
ratification and merged on 2026-12-14 at head ``02d3e251`` (merge commit
``15ed627f``), after the operator's ``r41-f05`` ruling ratified that head
without the market key. While the pull request was open, Section 3, Section 7
item 1 and Section 7 item 24 of ``docs/chipalooza/challenge-4-proposal.md``
stated that issue #103 waits on that ratification and that PR #1272 awaits
Champion hold release and merge. None of the 38 checks in the frozen citation
gate (``docs/citation-gate.md``) reads a pull request's state, so the merge
left those statements stale without failing anything.

This module guards, offline:

1. The proposal carries no present-tense statement presenting PR #1272 as
   open or awaiting merge. Section 3 and Section 7 item 1 treat ratification
   as a resolved dependency of issue #103.
2. Section 7 item 24 records the merge with its head, merge commit and time.
3. The merge record gives the ratified revision's count of seven conditions
   for a zero-error match and names the report keys of the two additions.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
PR1272_HEAD = "02d3e251"
PR1272_MERGE_COMMIT = "15ed627f"
PR1272_MERGED_AT = "2026-12-14T16:47:13Z"
PR1272_LINK_RE = re.compile(r"\]\(https://github\.com/[^)\s]+/pull/1272\)")

# DR-031's Decision at merge commit 15ed627f84dd2fa79b16d2feffd897e594d949f7.
# Keep these facts available in shallow checkouts and source archives.
RATIFIED_CONDITION_COUNT = "seven"
RATIFIED_ADDED_CONDITION_KEYS = ("erc.supply_short", "power_connectivity.status")

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_RE = re.compile(
    r"^##[ \t]+(\d+)\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)
MARKDOWN_LINK_RE = re.compile(r"\[([^\]\n]+)\]\([^\s)]+\)")

STALE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "presents PR #1272 as an open pull request",
        re.compile(r"(?<!then[-‐‑])\bopen\s+PR\s+\[?#1272\b", re.IGNORECASE),
    ),
    (
        "presents PR #1272 as still open, pending or awaiting merge",
        re.compile(
            r"#1272(?:\]\([^)\s]*\))?(?:\s*\([^)\n]*\))?"
            r"\s+(?:\bis\s+|\bremains\s+|\bstill\s+){0,2}(?:awaiting|pending|open)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "lists PR #1272 as a ratification merge issue #103 still waits on",
        re.compile(r"`DR-031`\s+ratification\s+merge\s+in\s+PR\s+#1272", re.IGNORECASE),
    ),
)
CURRENT_RATIFICATION_BLOCKER_RE = re.compile(
    r"#103\b(?:\s+itself)?\s+(?:(?:currently|now|still)\s+)*"
    r"(?:requires|awaits|depends\s+on|(?:waits|is\s+waiting)\s+(?:on|for)"
    r"|is\s+(?:blocked|held)\s+on)\s+"
    r"(?:(?:the|two-key)\s+)*(?:ratification\s+of\s+DR-031\b"
    r"|DR-031(?:['’]s)?\s+ratification\b)",
    re.IGNORECASE,
)
CONDITION_COUNT_RE = re.compile(
    r"grew\s+from\s+five\s+conditions\s+to\s+(\w+)", re.IGNORECASE
)


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )


def section_7_items(body: str) -> dict[int, str]:
    headings = list(ITEM_HEADING_RE.finditer(body))
    items: dict[int, str] = {}
    for index, heading in enumerate(headings):
        start = heading.start()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        items[int(heading.group(1))] = body[start:end]
    return items


def check_pr1272_currency(proposal_text: str) -> list[str]:
    visible = visible_text(proposal_text)
    misses: list[str] = []
    for claim, pattern in STALE_PATTERNS:
        for match in pattern.finditer(visible):
            line_num = visible.count("\n", 0, match.start()) + 1
            misses.append(
                f"line ~{line_num}: {claim} ({match.group(0)!r}), but PR #1272 "
                f"merged at {PR1272_MERGED_AT} (merge commit {PR1272_MERGE_COMMIT})"
            )

    sections = dict(SECTION_RE.findall(visible))
    items = section_7_items(sections.get("7", ""))
    for location, body in (
        ("Section 3", sections.get("3")),
        ("Section 7 item 1", items.get(1)),
    ):
        if not body:
            misses.append(f"proposal is missing {location}")
            continue
        prose = MARKDOWN_LINK_RE.sub(r"\1", body).replace("`", "").replace("*", "")
        if match := CURRENT_RATIFICATION_BLOCKER_RE.search(prose):
            misses.append(
                f"{location} still treats DR-031 ratification as a blocker for "
                f"issue #103 ({' '.join(match.group(0).split())!r})"
            )

    bullets = re.split(r"\n[ \t]+- \*\*", items.get(24, ""))
    merge_bullets = [bullet for bullet in bullets if PR1272_LINK_RE.search(bullet)]
    if not merge_bullets:
        misses.append("Section 7 item 24 does not link PR #1272")
        return misses

    recorded = [
        bullet
        for bullet in merge_bullets
        if all(
            token in bullet
            for token in (PR1272_HEAD, PR1272_MERGE_COMMIT, PR1272_MERGED_AT)
        )
    ]
    if not recorded:
        misses.append(
            "Section 7 item 24 links PR #1272 but no bullet records the merge "
            f"with head {PR1272_HEAD}, merge commit {PR1272_MERGE_COMMIT} and "
            f"time {PR1272_MERGED_AT}"
        )
        return misses

    bullet = recorded[0]
    count_match = CONDITION_COUNT_RE.search(bullet)
    if not count_match or count_match.group(1).lower() != RATIFIED_CONDITION_COUNT:
        misses.append(
            "Section 7 item 24's PR #1272 merge record must state that DR-031's "
            f"zero-error-match conditions grew from five conditions to "
            f"{RATIFIED_CONDITION_COUNT} at {PR1272_MERGE_COMMIT}"
        )
    if not count_match:
        return misses

    conditions = bullet[count_match.end() :]
    for key in RATIFIED_ADDED_CONDITION_KEYS:
        if f"`{key}`" not in conditions:
            misses.append(
                "Section 7 item 24's PR #1272 merge record omits "
                f"`{key}` from the added conditions at {PR1272_MERGE_COMMIT}"
            )
    return misses


def proposal_fixture(merge_record: str | None = None) -> str:
    if merge_record is None:
        merge_record = (
            f"[#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) merged "
            f"at {PR1272_MERGED_AT} (merge commit `{PR1272_MERGE_COMMIT}`) at head "
            f"`{PR1272_HEAD}`. The record's zero-error match grew from five "
            "conditions to seven: condition 6 fails on an `erc.supply_short` "
            "between the grounds and condition 7 requires a "
            "`power_connectivity.status` that is neither missing nor `mismatch`."
        )
    return (
        "## 3. Functional description\n"
        "\n"
        "Issue #103 then required ratification of DR-031, submitted in PR #1272, "
        "which merged on 2026-12-14.\n"
        "\n"
        "## 7. Open items\n"
        "\n"
        "1. **Top-level layout.** Issue #103 required ratification of DR-031.\n"
        "   Issue #103 now requires #729.\n"
        "\n"
        "24. **Milestones.**\n"
        "\n"
        "    - **PR #1272 merged (read live 2026-12-14).**\n"
        f"      {merge_record}\n"
        "\n"
        "    - **Criterion-4 live re-check.** Thirteen pages match.\n"
    )


class TestProposalDr031Ratification(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_pr1272_currency(proposal_fixture()), [])

    def test_open_pull_request_in_section_3_fails(self) -> None:
        bad = proposal_fixture().replace(
            "submitted in PR #1272", "submitted in open PR #1272"
        )
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("open pull request", misses[0])

    def test_open_pull_request_in_section_7_fails(self) -> None:
        bad = proposal_fixture().replace(
            "Issue #103 required ratification of DR-031.",
            "Issue #103 required ratification of DR-031 (submitted in open\n"
            "      PR [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272)).",
        )
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("open pull request", misses[0])

    def test_ratification_as_a_current_dependency_fails(self) -> None:
        for old, current, section in (
            (
                "#103 then required ratification of DR-031",
                (
                    "#103 now requires two-key ratification of\n"
                    "[DR-031](../../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md)"
                ),
                "Section 3",
            ),
            (
                "Issue #103 required ratification of DR-031",
                "Issue #103 requires ratification of DR-031",
                "Section 7 item 1",
            ),
        ):
            with self.subTest(section=section):
                bad = proposal_fixture().replace(old, current)
                misses = check_pr1272_currency(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(section, misses[0])

    def test_awaiting_merge_fails(self) -> None:
        for stale in (
            "leaving #1272 awaiting Champion hold release and merge",
            "which left PR [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) pending",
            "#1272 is still open",
        ):
            with self.subTest(stale=stale):
                bad = proposal_fixture().replace("Thirteen pages match.", stale)
                misses = check_pr1272_currency(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("awaiting merge", misses[0])

    def test_ratification_merge_listed_as_outstanding_fails(self) -> None:
        bad = proposal_fixture().replace(
            "Thirteen pages match.",
            "held on #103 (`DR-031` ratification merge in PR #1272, and #729).",
        )
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("still waits on", misses[0])

    def test_dated_past_tense_reads_pass(self) -> None:
        dated = proposal_fixture().replace(
            "Thirteen pages match.",
            "and, open at that read, PR "
            "[#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272), "
            "which at that read left #1272 short of the merge.",
        )
        self.assertEqual(check_pr1272_currency(dated), [])

    def test_dated_then_open_pull_request_passes(self) -> None:
        dated = proposal_fixture().replace(
            "    - **Criterion-4 live re-check.** Thirteen pages match.",
            "    - **Snapshot (2026-12-13).** The then-open PR #1272, which "
            "merged on 2026-12-14, was awaiting Champion hold release.",
        )
        self.assertEqual(check_pr1272_currency(dated), [])

    def test_missing_merge_record_in_item_24_fails(self) -> None:
        for record in (
            "[#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) merged on 2026-12-14.",
            (
                f"[#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) merged at "
                f"{PR1272_MERGED_AT} (merge commit `deadbeef`) at head `{PR1272_HEAD}`. "
                "The record's zero-error match grew from five conditions to seven: "
                "an `erc.supply_short` and a `power_connectivity.status`."
            ),
        ):
            with self.subTest(record=record[:60]):
                misses = check_pr1272_currency(proposal_fixture(record))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("no bullet records the merge", misses[0])

    def test_item_24_without_a_pr1272_link_fails(self) -> None:
        bad = proposal_fixture().replace("/pull/1272)", "/pull/1266)")
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not link PR #1272", misses[0])

    def test_merge_count_cannot_be_omitted_or_rewritten(self) -> None:
        for wording in (
            "grew",
            "grew from five conditions to six",
            "grew from five conditions to eight",
        ):
            with self.subTest(wording=wording):
                bad = proposal_fixture().replace(
                    "grew from five conditions to seven", wording
                )
                misses = check_pr1272_currency(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("grew from five conditions to seven", misses[0])
                self.assertIn(PR1272_MERGE_COMMIT, misses[0])

    def test_record_key_missing_from_the_merge_record_fails(self) -> None:
        bad = proposal_fixture().replace(
            "a `power_connectivity.status` that", "a status that"
        )
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("`power_connectivity.status`", misses[0])

    def test_report_key_in_review_trail_cannot_substitute_for_a_condition(self) -> None:
        bad = (
            proposal_fixture()
            .replace(
                "The record's zero-error match",
                "Review cited `erc.supply_short`. The record's zero-error match",
            )
            .replace(
                "an `erc.supply_short` between the grounds",
                "a bridge between the grounds",
            )
        )
        misses = check_pr1272_currency(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("`erc.supply_short`", misses[0])

    def test_commented_out_stale_claim_is_ignored(self) -> None:
        commented = proposal_fixture().replace(
            "Thirteen pages match.",
            "<!-- open PR #1272 --> Thirteen pages match.",
        )
        self.assertEqual(check_pr1272_currency(commented), [])


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_pr1272_as_merged(self) -> None:
        misses = check_pr1272_currency(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
