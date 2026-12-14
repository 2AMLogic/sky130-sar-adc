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
   open, as awaiting merge, or as a merge issue #103 still waits on.
2. Section 7 item 24 records the merge with its head, merge commit and time.
3. That record states how many conditions
   ``spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md`` lists
   for a zero-error match on this tree, and names each report key its added
   conditions turn on.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
DR031_PATH = (
    REPO_ROOT / "spec" / "decision-records" / "DR-031-top-level-lvs-ground-join-hint.md"
)

PR1272_HEAD = "02d3e251"
PR1272_MERGE_COMMIT = "15ed627f"
PR1272_MERGED_AT = "2026-12-14T16:47:13Z"
PR1272_LINK_RE = re.compile(r"\]\(https://github\.com/[^)\s]+/pull/1272\)")

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_7_RE = re.compile(
    r"^##[ \t]+7\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)

STALE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "presents PR #1272 as an open pull request",
        re.compile(r"open\s+PR\s+\[?#1272\b", re.IGNORECASE),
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
CONDITION_COUNT_RE = re.compile(
    r"grew\s+from\s+five\s+conditions\s+to\s+(?P<count>\w+)", re.IGNORECASE
)
DECISION_RE = re.compile(
    r"^##[ \t]+Decision[ \t]*\n(.*?)(?=^##[ \t]|\Z)", re.MULTILINE | re.DOTALL
)
NUMBERED_CONDITION_RE = re.compile(r"^\d+\.[ \t]+\*\*", re.MULTILINE)
COUNT_WORDS = {
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
ADDED_CONDITION_KEYS: tuple[str, ...] = (
    "erc.supply_short",
    "power_connectivity.status",
)


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )


def section_7_items(proposal_text: str) -> dict[int, str]:
    visible = visible_text(proposal_text)
    match = SECTION_7_RE.search(visible)
    if not match:
        raise AssertionError("proposal has no visible Section 7 (`## 7. ...`)")
    body = match.group(1)
    headings = list(ITEM_HEADING_RE.finditer(body))
    items: dict[int, str] = {}
    for index, heading in enumerate(headings):
        start = heading.start()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        items[int(heading.group(1))] = body[start:end]
    return items


def decision_condition_count(dr031_text: str) -> int:
    match = DECISION_RE.search(visible_text(dr031_text))
    if not match:
        raise AssertionError("DR-031 has no visible `## Decision` section")
    return len(NUMBERED_CONDITION_RE.findall(match.group(1)))


def check_pr1272_currency(proposal_text: str, dr031_text: str) -> list[str]:
    visible = visible_text(proposal_text)
    misses: list[str] = []
    for claim, pattern in STALE_PATTERNS:
        for match in pattern.finditer(visible):
            line_num = visible.count("\n", 0, match.start()) + 1
            misses.append(
                f"line ~{line_num}: {claim} ({match.group(0)!r}), but PR #1272 "
                f"merged at {PR1272_MERGED_AT} (merge commit {PR1272_MERGE_COMMIT})"
            )

    bullets = re.split(r"\n[ \t]+- \*\*", section_7_items(proposal_text).get(24, ""))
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
    expected_count = decision_condition_count(dr031_text)
    count_match = CONDITION_COUNT_RE.search(bullet)
    stated_count = (
        COUNT_WORDS.get(count_match.group("count").lower()) if count_match else None
    )
    if stated_count != expected_count:
        misses.append(
            "Section 7 item 24's PR #1272 merge record must state that DR-031's "
            f"zero-error-match conditions grew from five to {expected_count} "
            f"(`grew from five conditions to ...`), as "
            f"`spec/decision-records/{DR031_PATH.name}` lists on this tree"
        )

    dr_visible = visible_text(dr031_text)
    for key in ADDED_CONDITION_KEYS:
        if key in dr_visible and key not in bullet:
            misses.append(
                "Section 7 item 24's PR #1272 merge record omits "
                f"`{key}`, a report key DR-031's added conditions name"
            )
    return misses


def dr031_fixture(condition_count: int = 7) -> str:
    headings = [
        "The reference is unmodified.",
        "The layout side is the flow's own extraction.",
        "The request is the flow's request plus exactly one hint.",
        "The record shows the hint was applied.",
        "The join travels with the verdict.",
        "The ground pads reach distinct drawn conductors.",
        'The same `lvs.json` must report `power_connectivity.status != "mismatch"`.',
        "A later condition.",
    ]
    conditions = "\n".join(
        f"{number}. **{heading}** An `erc.supply_short` fails this condition."
        for number, heading in enumerate(headings[:condition_count], start=1)
    )
    return (
        "# DR-031\n"
        "\n"
        "- **Status**: proposed — ratification is the operator's approval of this PR\n"
        "\n"
        "## Decision\n"
        "\n"
        f"{conditions}\n"
        "\n"
        "## Alternatives considered\n"
    )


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
        "1. **Top-level layout.** Issue #103 now requires #729.\n"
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
        self.assertEqual(check_pr1272_currency(proposal_fixture(), dr031_fixture()), [])

    def test_open_pull_request_in_section_3_fails(self) -> None:
        bad = proposal_fixture().replace(
            "submitted in PR #1272", "submitted in open PR #1272"
        )
        misses = check_pr1272_currency(bad, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("open pull request", misses[0])

    def test_open_pull_request_in_section_7_fails(self) -> None:
        bad = proposal_fixture().replace(
            "Issue #103 now requires #729.",
            "Issue #103 requires ratification of DR-031 (submitted in open\n"
            "      PR [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272)).",
        )
        misses = check_pr1272_currency(bad, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("open pull request", misses[0])

    def test_awaiting_merge_fails(self) -> None:
        for stale in (
            "leaving #1272 awaiting Champion hold release and merge",
            "which left PR [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) pending",
            "#1272 is still open",
        ):
            with self.subTest(stale=stale):
                bad = proposal_fixture().replace("Thirteen pages match.", stale)
                misses = check_pr1272_currency(bad, dr031_fixture())
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("awaiting merge", misses[0])

    def test_ratification_merge_listed_as_outstanding_fails(self) -> None:
        bad = proposal_fixture().replace(
            "Thirteen pages match.",
            "held on #103 (`DR-031` ratification merge in PR #1272, and #729).",
        )
        misses = check_pr1272_currency(bad, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("still waits on", misses[0])

    def test_dated_past_tense_reads_pass(self) -> None:
        dated = proposal_fixture().replace(
            "Thirteen pages match.",
            "and, open at that read, PR "
            "[#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272), "
            "which at that read left #1272 short of the merge.",
        )
        self.assertEqual(check_pr1272_currency(dated, dr031_fixture()), [])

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
                misses = check_pr1272_currency(
                    proposal_fixture(record), dr031_fixture()
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("no bullet records the merge", misses[0])

    def test_item_24_without_a_pr1272_link_fails(self) -> None:
        bad = proposal_fixture().replace("/pull/1272)", "/pull/1266)")
        misses = check_pr1272_currency(bad, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not link PR #1272", misses[0])

    def test_condition_count_drift_fails_both_ways(self) -> None:
        wrong_doc = proposal_fixture().replace("to seven", "to six")
        misses = check_pr1272_currency(wrong_doc, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("grew from five to 7", misses[0])

        misses = check_pr1272_currency(proposal_fixture(), dr031_fixture(8))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("grew from five to 8", misses[0])

        unstated = proposal_fixture().replace(
            "grew from five conditions to seven", "grew"
        )
        misses = check_pr1272_currency(unstated, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("grew from five to 7", misses[0])

    def test_record_key_missing_from_the_merge_record_fails(self) -> None:
        bad = proposal_fixture().replace(
            "a `power_connectivity.status` that", "a status that"
        )
        misses = check_pr1272_currency(bad, dr031_fixture())
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("`power_connectivity.status`", misses[0])

    def test_record_key_absent_from_dr031_is_not_required(self) -> None:
        doc = proposal_fixture().replace(
            "an `erc.supply_short` between the grounds and",
            "a bridge between the grounds and",
        )
        record = dr031_fixture().replace("`erc.supply_short` fails", "a bridge fails")
        self.assertEqual(check_pr1272_currency(doc, record), [])

    def test_commented_out_stale_claim_is_ignored(self) -> None:
        commented = proposal_fixture().replace(
            "Thirteen pages match.",
            "<!-- open PR #1272 --> Thirteen pages match.",
        )
        self.assertEqual(check_pr1272_currency(commented, dr031_fixture()), [])

    def test_record_without_a_decision_section_raises(self) -> None:
        with self.assertRaises(AssertionError):
            check_pr1272_currency(proposal_fixture(), "# DR-031\n")


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_pr1272_as_merged(self) -> None:
        misses = check_pr1272_currency(
            PROPOSAL_PATH.read_text(encoding="utf-8"),
            DR031_PATH.read_text(encoding="utf-8"),
        )
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
