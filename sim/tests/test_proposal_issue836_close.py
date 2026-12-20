"""Guard the proposal's record of issue #836's close (issue #121).

Issue #836 held the operator decision for Section 7 item 11's two conflicts
with ``rules-4.html``: (a) the five-versus-three dedicated-pad overrun and
(b) the 3.3 V padframe overvoltage protection. The operator ruled
(``d19-w7-f7``, 2026-12-19) that the shared-analog-bus reference-drive
campaign run first, and #836 was re-scoped to that campaign alone. PR #1297
landed the campaign and merged on 2026-12-19 at head ``19b3872f`` (merge
commit ``efd4b8e0``) with a closing reference to #836, which closed as
completed one second after the merge. The campaign's record does not show
shared-bus reference decoupling passing, so by #836's own scope the route
choice stayed with the operator -- in an issue that had just closed. The
ruling's deferral of (b) to the Sky130 harness ``config.txt`` lost its
tracker in the same close.

None of the 38 checks in the frozen citation gate (``docs/citation-gate.md``)
reads an issue's state, so the close left Section 7 item 11 pointing at a
closed issue without failing anything.

This module guards, offline:

1. Section 7 item 11 carries a 2026-12-20 note recording the close with its
   time, pull request, merge commit and head, placed after the 2026-12-19
   ruling-and-campaign paragraph it qualifies.
2. The note states the deferral's trigger head and that no open issue holds
   the decision, names its own search limits, and says the document records
   the gap without filling it.
3. Section 7 item 24 links this repository's PR #1297 and attributes its
   head, merge commit and merge time to that PR, followed by #836's close time.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"

ISSUE836_CLOSED_AT = "2026-12-19T23:20:18Z"
PR1297_MERGED_AT = "2026-12-19T23:20:17Z"
PR1297_MERGE_COMMIT = "efd4b8e0"
PR1297_HEAD = "19b3872f"
PR1297_LINK = "[#1297](https://github.com/2AMLogic/sky130-sar-adc/pull/1297)"

RULING_HEADING = "**Operator ruling and its first campaign (2026-12-19, #836).**"
CLOSE_HEADING_RE = re.compile(
    r"^[ \t]*(?P<heading>\*\*#836 closed[^*\n]*(?:\n[ \t]*)?[^*\n]*\(2026-12-20\)\.\*\*)",
    re.MULTILINE,
)
CLOSE_FACTS = (
    ("issue closure", f"#836 closed as completed at {ISSUE836_CLOSED_AT},"),
    (
        "pull request merge",
        f"PR #1297 merged ({PR1297_MERGED_AT}, merge commit "
        f"`{PR1297_MERGE_COMMIT}`, head `{PR1297_HEAD}`)",
    ),
)
NOTE_FACTS = (
    ("the deferral's trigger head", "`408929052ca2`"),
    ("the finding", "no open issue holds the decision"),
    ("the search limit", "lexical"),
    ("the scope of the note", "records the gap and does not fill it"),
)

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


def check_issue836_close(proposal_text: str) -> list[str]:
    visible = visible_text(proposal_text)
    sections = dict(SECTION_RE.findall(visible))
    items = section_7_items(sections.get("7", ""))
    misses: list[str] = []

    item_11 = items.get(11, "")
    if not item_11:
        return ["proposal is missing Section 7 item 11"]

    close = CLOSE_HEADING_RE.search(item_11)
    if close is None:
        misses.append(
            "Section 7 item 11 has no 2026-12-20 note recording that #836 closed"
        )
    else:
        ruling = item_11.find(RULING_HEADING)
        if ruling < 0:
            misses.append(
                "Section 7 item 11 has no 2026-12-19 ruling-and-campaign paragraph "
                "for the #836 close note to qualify"
            )
        elif ruling > close.start():
            misses.append(
                "Section 7 item 11's #836 close note precedes the 2026-12-19 "
                "ruling-and-campaign paragraph it qualifies"
            )
        note = " ".join(item_11[close.start() :].split())
        for fact, citation in CLOSE_FACTS:
            if citation not in note:
                misses.append(
                    f"Section 7 item 11's #836 close note omits the {fact}: "
                    f"expected {citation}"
                )
        for fact, phrase in NOTE_FACTS:
            if phrase not in note:
                misses.append(
                    f"Section 7 item 11's #836 close note does not state {fact} "
                    f"({phrase!r})"
                )

    bullets = re.split(r"\n[ \t]+- \*\*", items.get(24, ""))
    merge_bullets = [
        " ".join(bullet.split()) for bullet in bullets if PR1297_LINK in bullet
    ]
    if not merge_bullets:
        misses.append("Section 7 item 24 does not link PR #1297")
        return misses
    close_time = ISSUE836_CLOSED_AT.partition("T")[2]
    citation = (
        f"{PR1297_LINK} merged at {PR1297_MERGED_AT} (merge commit "
        f"`{PR1297_MERGE_COMMIT}`) at head `{PR1297_HEAD}`, "
        f"and #836 closed as completed at {close_time}"
    )
    if not any(citation in bullet for bullet in merge_bullets):
        misses.append(
            "Section 7 item 24 links PR #1297 but no bullet records the merge "
            f"with head {PR1297_HEAD}, merge commit {PR1297_MERGE_COMMIT} and "
            f"time {PR1297_MERGED_AT}, followed by #836's close at {close_time}"
        )
    return misses


RULING_NOTE = (
    "    **Operator ruling and its first campaign (2026-12-19, #836).** The\n"
    "    operator ruled (`d19-w7-f7`). The record chooses no route.\n"
)
CLOSE_NOTE = f"""\
    **#836 closed; the route choice and (b) have no open tracker
    (2026-12-20).** #836 closed as completed at {ISSUE836_CLOSED_AT},
    one second after PR #1297 merged ({PR1297_MERGED_AT}, merge commit
    `{PR1297_MERGE_COMMIT}`, head `{PR1297_HEAD}`).
    (b) waits on `config.txt`, and `main` is still `408929052ca2`,
    so no open issue holds the decision; the searches are lexical.
    This document records the gap and does not fill it.
"""
MERGE_RECORD = (
    "[#1297](https://github.com/2AMLogic/sky130-sar-adc/pull/1297) merged "
    f"at {PR1297_MERGED_AT} (merge commit `{PR1297_MERGE_COMMIT}`) at "
    f"head `{PR1297_HEAD}`, and #836 closed as completed at 23:20:18Z."
)


def proposal_fixture(
    close_note: str | None = None, merge_record: str | None = None
) -> str:
    if close_note is None:
        close_note = CLOSE_NOTE
    if merge_record is None:
        merge_record = MERGE_RECORD
    return (
        "## 7. Open items\n"
        "\n"
        "11. **Two conflicts with the published rules.**\n"
        "\n"
        f"{RULING_NOTE}"
        "\n"
        f"{close_note}"
        "\n"
        "12. **Three brief requirements.**\n"
        "\n"
        "24. **Milestones.**\n"
        "\n"
        "    - **Forge re-read (2026-12-20).**\n"
        f"      {merge_record}\n"
    )


class TestProposalIssue836Close(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_issue836_close(proposal_fixture()), [])

    def test_missing_close_note_fails(self) -> None:
        misses = check_issue836_close(proposal_fixture(close_note=""))
        self.assertEqual(
            misses,
            ["Section 7 item 11 has no 2026-12-20 note recording that #836 closed"],
        )

    def test_close_note_must_carry_every_merge_fact(self) -> None:
        for token in (
            ISSUE836_CLOSED_AT,
            "PR #1297",
            f"`{PR1297_MERGE_COMMIT}`",
            f"`{PR1297_HEAD}`",
        ):
            with self.subTest(token=token):
                bad = proposal_fixture(close_note=CLOSE_NOTE.replace(token, "that time"))
                misses = check_issue836_close(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(token, misses[0])

    def test_line_wrapped_merge_facts_pass(self) -> None:
        wrapped = proposal_fixture(
            close_note=CLOSE_NOTE.replace(
                "second after PR #1297 merged", "second after PR\n    #1297 merged"
            )
        )
        self.assertEqual(check_issue836_close(wrapped), [])

    def test_swapped_head_and_merge_commit_fail_in_each_item(self) -> None:
        swapped = proposal_fixture().replace(PR1297_HEAD, "TEMP_HEAD")
        swapped = swapped.replace(PR1297_MERGE_COMMIT, PR1297_HEAD)
        misses = check_issue836_close(swapped.replace("TEMP_HEAD", PR1297_MERGE_COMMIT))
        for item in (11, 24):
            with self.subTest(item=item):
                self.assertTrue(any(f"item {item}" in miss for miss in misses), misses)

    def test_wrong_merge_date_in_item_11_fails(self) -> None:
        wrong_date = CLOSE_NOTE.replace(PR1297_MERGED_AT, "2026-12-18T23:20:17Z")
        misses = check_issue836_close(proposal_fixture(close_note=wrong_date))
        self.assertTrue(any("item 11" in miss for miss in misses), misses)

    def test_close_and_merge_times_cannot_be_exchanged(self) -> None:
        swapped = CLOSE_NOTE.replace(ISSUE836_CLOSED_AT, "TEMP_CLOSED")
        swapped = swapped.replace(PR1297_MERGED_AT, ISSUE836_CLOSED_AT)
        swapped = swapped.replace("TEMP_CLOSED", PR1297_MERGED_AT)
        misses = check_issue836_close(proposal_fixture(close_note=swapped))
        self.assertTrue(any("item 11" in miss for miss in misses), misses)

    def test_close_note_must_state_the_untracked_decision(self) -> None:
        for phrase in (
            "`408929052ca2`",
            "no open issue holds the decision",
            "lexical",
            "records the gap and does not fill it",
        ):
            with self.subTest(phrase=phrase):
                bad = proposal_fixture(close_note=CLOSE_NOTE.replace(phrase, "etc."))
                misses = check_issue836_close(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(repr(phrase), misses[0])

    def test_note_fact_in_the_ruling_paragraph_does_not_count(self) -> None:
        bad = proposal_fixture(
            close_note=CLOSE_NOTE.replace("lexical", "the ruling")
        ).replace(
            "The operator ruled", "The searches are lexical. The operator ruled"
        )
        self.assertNotEqual(bad, proposal_fixture())
        misses = check_issue836_close(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("the search limit", misses[0])

    def test_note_must_follow_the_ruling_paragraph(self) -> None:
        swapped = proposal_fixture().replace(
            f"{RULING_NOTE}\n{CLOSE_NOTE}", f"{CLOSE_NOTE}\n{RULING_NOTE}"
        )
        self.assertNotEqual(swapped, proposal_fixture())
        misses = check_issue836_close(swapped)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("precedes the 2026-12-19", misses[0])

    def test_missing_ruling_paragraph_fails(self) -> None:
        misses = check_issue836_close(proposal_fixture().replace(RULING_NOTE, ""))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("no 2026-12-19 ruling-and-campaign paragraph", misses[0])

    def test_note_cannot_be_undated(self) -> None:
        bad = proposal_fixture(close_note=CLOSE_NOTE.replace("(2026-12-20)", "(later)"))
        self.assertEqual(
            check_issue836_close(bad),
            ["Section 7 item 11 has no 2026-12-20 note recording that #836 closed"],
        )

    def test_fact_in_a_later_item_does_not_count(self) -> None:
        bad = proposal_fixture(
            close_note=CLOSE_NOTE.replace("`408929052ca2`", "the harness head")
        ).replace(
            "12. **Three brief requirements.**",
            "12. **Three brief requirements.** `main` is still `408929052ca2`.",
        )
        misses = check_issue836_close(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("the deferral's trigger head", misses[0])

    def test_item_24_without_a_pr1297_link_fails(self) -> None:
        bad = proposal_fixture().replace("/pull/1297)", "/pull/1298)")
        misses = check_issue836_close(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not link PR #1297", misses[0])

    def test_item_24_link_to_another_repository_fails(self) -> None:
        wrong_repo = MERGE_RECORD.replace(
            "2AMLogic/sky130-sar-adc", "2AMLogic/gf180-sar-adc"
        )
        misses = check_issue836_close(proposal_fixture(merge_record=wrong_repo))
        self.assertTrue(any("does not link PR #1297" in miss for miss in misses), misses)

    def test_another_pr_in_the_same_bullet_cannot_supply_the_merge_facts(self) -> None:
        record = MERGE_RECORD.replace("merged at", "merged. PR #1300 merged at")
        misses = check_issue836_close(proposal_fixture(merge_record=record))
        self.assertTrue(any("item 24" in miss for miss in misses), misses)

    def test_wrong_issue_close_time_in_item_24_fails(self) -> None:
        wrong_time = MERGE_RECORD.replace("23:20:18Z", "23:20:17Z")
        misses = check_issue836_close(proposal_fixture(merge_record=wrong_time))
        self.assertTrue(any("item 24" in miss for miss in misses), misses)

    def test_item_24_merge_record_cannot_be_omitted_or_partial(self) -> None:
        for record in (
            "[#1297](https://github.com/2AMLogic/sky130-sar-adc/pull/1297) merged.",
            MERGE_RECORD.replace(PR1297_MERGE_COMMIT, "deadbeef"),
            MERGE_RECORD.replace(f" at {PR1297_MERGED_AT}", ""),
        ):
            with self.subTest(record=record[:50]):
                misses = check_issue836_close(proposal_fixture(merge_record=record))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("no bullet records the merge", misses[0])

    def test_merge_record_in_another_item_does_not_count(self) -> None:
        bad = proposal_fixture(merge_record="Nothing merged.").replace(
            "12. **Three brief requirements.**",
            f"12. **Three brief requirements.** {MERGE_RECORD}",
        )
        misses = check_issue836_close(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("Section 7 item 24 does not link PR #1297", misses[0])

    def test_commented_out_note_is_ignored(self) -> None:
        commented = proposal_fixture(
            close_note=f"<!-- {CLOSE_NOTE} -->\n"
            + CLOSE_NOTE.replace("PR #1297", "its pull request")
        )
        misses = check_issue836_close(commented)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the pull request", misses[0])


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_issue836_as_closed(self) -> None:
        misses = check_issue836_close(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
