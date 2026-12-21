"""Guard Section 7 item 24's 2026-12-21 11:38Z forge re-read (issue #121).

PR #1307 merged at 11:31:20Z. It landed the 10:27Z to 10:36Z observations
and the guard that pins them, and it changed nothing else.

The edit history for hold digest #94 shows the 08:54:14Z body as the earlier
bullet describes it, and a later revision edited at 10:34:00Z. The later
body moves the aggregate from 0 conflicting and oldest 0d to 2 conflicting
and oldest 28d, and its two held rows from "UNKNOWN, out at Doctor" to
"CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor". The forge entry
records that change and the unchanged forge around it, and may not say the
digest still carries the morning aggregate. The criterion-4 entry records
that all thirteen Chipalooza pages match §2.2.8's fetch table and gives the
four harness branch heads. Each entry follows its 10:27Z and 10:26Z
predecessor and permits later readings on the same day.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

if __package__:
    from .proposal_text import numbered_items, visible_text
else:
    from proposal_text import numbered_items, visible_text

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"

READ_ON = "2026-12-21"
PR1307_MERGED_AT = "2026-12-21T11:31:20Z"
PR1307_MERGE_COMMIT = "ce1ade3f"
PR1307_HEAD = "dcf10a20"
CI_RUN = "50791129662"
DIGEST_BODY_UPDATED_AT = "2026-12-21T10:33:59Z"
DIGEST_EDITED_AT = "2026-12-21T10:34:00Z"
PRIOR_DIGEST_UPDATED_AT = "2026-12-21T08:54:14Z"
NEW_AGGREGATE = "2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor, oldest 28d"
OLD_AGGREGATE = "0 conflicting (0 rotting >=3d, 0 clean), 2 out at Doctor, oldest 0d"
NEW_ROW = '"CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor"'
OLD_ROW = '"UNKNOWN, out at Doctor"'
HARNESS_FACTS = (
    ("the Sky130 harness head", "`sky130_ocd_chipalooza` `main` `408929052ca2`"),
    (
        "the SG13 harness head",
        "`sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`",
    ),
    (
        "the two GF180 harness heads",
        (
            "`gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and "
            "`tapeout_dec_2026` `ff49afe5477c`"
        ),
    ),
)

FORGE_READ = "2026-12-21, 11:38Z to 11:42Z"
CRITERION_READ = "2026-12-21, 11:39Z to 11:40Z"
FORGE_HEADING = f"- **Forge re-read ({FORGE_READ}).**"
CRITERION_HEADING = (
    f"- **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict moves.**"
)
PRIOR_FORGE_HEADING = "- **Forge re-read (2026-12-21, 10:27Z to 10:36Z).**"
PRIOR_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-21, 10:26Z to 10:36Z) and why no §4 "
    "verdict moves.**"
)
EARLIER_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-20) and why no §4 verdict moves.**"
)
STALE_AGGREGATE_CLAIM_RE = re.compile(
    r"(?<!\bno longer )(?<!\bnever )\bcarries the same aggregate\b",
    re.IGNORECASE,
)

FORGE_FACTS = (
    (
        "PR #1307's merge",
        (
            f"PR #1307 merged at {PR1307_MERGED_AT} (merge commit "
            f"`{PR1307_MERGE_COMMIT}`) at head `{PR1307_HEAD}`"
        ),
    ),
    (
        "the scope of the change",
        (
            "changes this document and one new guard module under `sim/tests/`, and "
            "nothing else"
        ),
    ),
    (
        "the guard that pins the earlier bullets",
        "`sim/tests/test_proposal_hold_digest_read.py`",
    ),
    (
        "what the merge left unchanged",
        "No record, decision record or spec row changed",
    ),
    ("DR-007's status", "`DR-007`'s Status line is still `proposed`"),
    (
        "CI on the merge commit",
        f"CI run {CI_RUN} (`CI`, push) on `{PR1307_MERGE_COMMIT}` reads `success`",
    ),
    ("the unread job list", "its job list was not read"),
    (
        "the hold digest's identity",
        "Hold digest #94 was rewritten after the read the bullet above records",
    ),
    (
        "the earlier digest body",
        f"body last updated {PRIOR_DIGEST_UPDATED_AT} as that bullet describes it",
    ),
    ("the digest's edit time", f"revision edited at {DIGEST_EDITED_AT}"),
    ("the digest's last-updated time", f'"Last updated: {DIGEST_BODY_UPDATED_AT}"'),
    ("the digest's aggregate", f"2 open PR(s) — {NEW_AGGREGATE}"),
    (
        "the earlier aggregate",
        f'where the {PRIOR_DIGEST_UPDATED_AT} body read "{OLD_AGGREGATE}"',
    ),
    ("the digest's held rows", f"#1049 and #1121, each {NEW_ROW}"),
    ("the rows' base", '"DIRTY (conflicts with base)"'),
    (
        "the earlier rows",
        f"where the {PRIOR_DIGEST_UPDATED_AT} body listed each {OLD_ROW}",
    ),
    (
        "the conflict-clock sentence",
        (
            "\"The conflict clocks begin with this pass's live observations of the two "
            'PRs out at Doctor"'
        ),
    ),
    (
        "the two conflict-since markers",
        (
            "`champion:conflict-since:PR=1049` and `champion:conflict-since:PR=1121`, "
            f"each at `TS={DIGEST_BODY_UPDATED_AT}`"
        ),
    ),
    (
        "which table lists none",
        'Only its "Aged bare sequencing holds" table lists none',
    ),
    (
        "the two differing figures",
        '"oldest 28d" and each row\'s "0d" are different figures',
    ),
    ("#103's park", "park record on #729 still dated 2026-12-14T17:38:37Z"),
    ("#103's latest comment", "06:17:32Z lease release still its latest comment"),
    ("the blocked issues", "#729, #734, #785 and #743 are open and `loom:blocked`"),
    ("#784", "#784 is open with `loom:issue`"),
    ("PR #788", "PR #788 is `CONFLICTING` at `b179ecb5`"),
    (
        "PR #798",
        (
            "PR #798 is `MERGEABLE` at `1b67eade` with `loom:pr`, on base "
            "`feature/issue-784`"
        ),
    ),
    (
        "the three held pull requests",
        (
            "#1036, #1049 and #1121 are open at unchanged heads (`51de0d87`, "
            "`b49e0d5c`, `e4df91eb`), each `CONFLICTING`"
        ),
    ),
    (
        "the first read",
        "each returned `UNKNOWN` on a first read and `CONFLICTING` on a second",
    ),
    ("the layout pin", "`layout/requirements.txt` still pins `klayout-tools==0.6.0`"),
    (
        "nothing else opened",
        "No issue or pull request was opened after 10:36Z other than PR #1307",
    ),
)

CRITERION_FACTS = (
    ("the number of pages fetched", "All thirteen Chipalooza pages were fetched"),
    ("the fetch source", "from `https://opencircuitdesign.com/chipalooza/`"),
    (
        "the comparison with §2.2.8's fetch table",
        (
            "and match §2.2.8's fetch table in status, byte count, SHA-256 prefix "
            "and `Last-Modified`"
        ),
    ),
    (
        "the rules page as fetched",
        "`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14 GMT",
    ),
    ("the eight full digests", "the eight full digests match too"),
    ("the sitemap", "`sitemap.xml` returns 404"),
    ("the linked pages", "link no `.html` page outside the thirteen"),
    (
        "what the harness still does not publish",
        "still publishes no slot wrapper, pad map or `config.txt`",
    ),
    (
        "criterion 3",
        "acceptance criterion 3 remains unmet on #103's three remaining items",
    ),
) + HARNESS_FACTS

SECTION_RE = re.compile(
    r"^##[ \t]+(\d+)\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)


def item_bullets(item_body: str) -> list[str]:
    """The item's bullets, each whitespace-flattened, in document order."""
    chunks = re.split(r"\n(?=[ \t]+- \*\*)", item_body)
    return [" ".join(chunk.split()) for chunk in chunks[1:]]


def check_hold_digest_refresh(proposal_text: str) -> list[str]:
    visible = visible_text(proposal_text)
    sections = dict(SECTION_RE.findall(visible))
    items = {
        int(number): text for number, text in numbered_items(sections.get("7", ""))
    }
    item_24 = items.get(24, "")
    if not item_24:
        return ["proposal is missing Section 7 item 24"]

    bullets = item_bullets(item_24)
    misses: list[str] = []

    forge = [bullet for bullet in bullets if bullet.startswith(FORGE_HEADING)]
    prior_forge = [
        index
        for index, bullet in enumerate(bullets)
        if bullet.startswith(PRIOR_FORGE_HEADING)
    ]
    if not forge:
        misses.append(f"Section 7 item 24 has no forge re-read dated {FORGE_READ}")
    else:
        if len(forge) > 1:
            misses.append(
                f"Section 7 item 24 has {len(forge)} forge re-reads dated {FORGE_READ}"
            )
        for fact, phrase in FORGE_FACTS:
            if phrase not in forge[0]:
                misses.append(
                    f"Section 7 item 24's {READ_ON} 11:38Z forge re-read omits "
                    f"{fact}: expected {phrase!r}"
                )
        if STALE_AGGREGATE_CLAIM_RE.search(forge[0]):
            misses.append(
                f"Section 7 item 24's {READ_ON} 11:38Z forge re-read still says the "
                "digest carries the morning aggregate"
            )
        if not prior_forge:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 10:27Z forge predecessor"
            )
        elif bullets.index(forge[0]) < prior_forge[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} 11:38Z forge re-read precedes the "
                "2026-12-21 10:27Z bullet"
            )

    criterion = [bullet for bullet in bullets if bullet.startswith(CRITERION_HEADING)]
    prior_criterion = [
        index
        for index, bullet in enumerate(bullets)
        if bullet.startswith(PRIOR_CRITERION_HEADING)
    ]
    if not criterion:
        misses.append(
            f"Section 7 item 24 has no criterion-4 live re-check dated {CRITERION_READ}"
        )
    else:
        if len(criterion) > 1:
            misses.append(
                f"Section 7 item 24 has {len(criterion)} criterion-4 live "
                f"re-checks dated {CRITERION_READ}"
            )
        for fact, phrase in CRITERION_FACTS:
            if phrase not in criterion[0]:
                misses.append(
                    f"Section 7 item 24's {READ_ON} 11:39Z criterion-4 re-check omits "
                    f"{fact}: expected {phrase!r}"
                )
        if not prior_criterion:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 10:26Z criterion-4 predecessor"
            )
        elif bullets.index(criterion[0]) < prior_criterion[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} 11:39Z criterion-4 re-check precedes "
                "the 2026-12-21 10:26Z bullet"
            )
        earlier = [
            bullet
            for bullet in bullets
            if bullet.startswith(EARLIER_CRITERION_HEADING)
            and "fetched at 21:02Z" in bullet
        ]
        if not earlier:
            misses.append(
                "Section 7 item 24 has no 2026-12-20 21:02Z criterion-4 bullet "
                "to check the harness heads against"
            )
        else:
            for fact, phrase in HARNESS_FACTS:
                if phrase not in earlier[0]:
                    misses.append(
                        f"Section 7 item 24's 2026-12-20 21:02Z criterion-4 "
                        f"re-check omits {fact}: expected {phrase!r}"
                    )

    return misses


PRIOR_BULLETS = (
    "    - **Criterion-4 live re-check (2026-12-20) and why no §4 verdict\n"
    "      moves.** All thirteen pages were fetched at 21:02Z:\n"
    "      `sky130_ocd_chipalooza` `main` `408929052ca2` and\n"
    "      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`.\n"
    "      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and\n"
    "      `tapeout_dec_2026` `ff49afe5477c`.\n"
    "    - **Forge re-read (2026-12-21, 10:27Z to 10:36Z).** PR #1304 and PR\n"
    "      #1306 merged. Hold digest #94, last updated 2026-12-21T08:54:14Z,\n"
    "      carries the same aggregate the 20:58Z to 21:09Z bullet quotes.\n"
    "    - **Criterion-4 live re-check (2026-12-21, 10:26Z to 10:36Z) and why\n"
    "      no §4 verdict moves.** All thirteen Chipalooza pages were fetched at\n"
    "      10:26:58Z and match. `git ls-remote` at 10:36:08Z gives\n"
    "      `sky130_ocd_chipalooza` `main` `408929052ca2`,\n"
    "      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`, and\n"
    "      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and\n"
    "      `tapeout_dec_2026` `ff49afe5477c`.\n"
)
FORGE_BULLET = f"""\
    - **Forge re-read ({FORGE_READ}).** Read live between 11:38Z and 11:42Z.
      One merge since the bullet above: PR #1307 merged at {PR1307_MERGED_AT}
      (merge commit `{PR1307_MERGE_COMMIT}`) at head `{PR1307_HEAD}`. It
      changes this document and one new guard module under `sim/tests/`, and
      nothing else: the two bullets above and the guard that pins them,
      `sim/tests/test_proposal_hold_digest_read.py`. No record, decision
      record or spec row changed, and `DR-007`'s Status line is still
      `proposed`. CI run {CI_RUN} (`CI`, push) on `{PR1307_MERGE_COMMIT}`
      reads `success`; its job list was not read. Hold digest #94 was
      rewritten after the read the bullet above records. Its edit history
      shows the body last updated {PRIOR_DIGEST_UPDATED_AT} as that bullet
      describes it, and a later revision edited at {DIGEST_EDITED_AT} whose
      body reads "Last updated: {DIGEST_BODY_UPDATED_AT}". That body's
      aggregate reads "Merge-risk holds: 2 open PR(s) — {NEW_AGGREGATE}",
      where the {PRIOR_DIGEST_UPDATED_AT} body read "{OLD_AGGREGATE}". Its
      table of held pull requests lists #1049 and #1121, each {NEW_ROW}, on
      base "DIRTY (conflicts with base)", where the {PRIOR_DIGEST_UPDATED_AT}
      body listed each {OLD_ROW}. The body adds "The conflict clocks begin
      with this pass's live observations of the two PRs out at Doctor" and
      two markers, `champion:conflict-since:PR=1049` and
      `champion:conflict-since:PR=1121`, each at `TS={DIGEST_BODY_UPDATED_AT}`.
      Only its "Aged bare sequencing holds" table lists none. The
      aggregate's "oldest 28d" and each row's "0d" are different figures.
      Everything else reads as the 10:27Z to 10:36Z bullet leaves it. #103
      is open and `loom:blocked`, its park record on #729 still dated
      2026-12-14T17:38:37Z and the 06:17:32Z lease release still its latest
      comment; #729, #734, #785 and #743 are open and `loom:blocked`; #784
      is open with `loom:issue`; PR #788 is `CONFLICTING` at `b179ecb5`; PR
      #798 is `MERGEABLE` at `1b67eade` with `loom:pr`, on base
      `feature/issue-784`. #1036, #1049 and #1121 are open at unchanged
      heads (`51de0d87`, `b49e0d5c`, `e4df91eb`), each `CONFLICTING`; those
      three and PR #788 each returned `UNKNOWN` on a first read and
      `CONFLICTING` on a second. `layout/requirements.txt` still pins
      `klayout-tools==0.6.0`. No issue or pull request was opened after
      10:36Z other than PR #1307.
"""
CRITERION_BULLET = f"""\
    - **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict
      moves.** All thirteen Chipalooza pages were fetched at 11:39:41Z from
      `https://opencircuitdesign.com/chipalooza/` and match §2.2.8's fetch
      table in status, byte count, SHA-256 prefix and `Last-Modified`
      (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14
      GMT); the eight full digests match too. `sitemap.xml` returns 404, and
      `index.html` and `challenge-4.html` link no `.html` page outside the
      thirteen. `git ls-remote` at 11:40:21Z gives `sky130_ocd_chipalooza`
      `main` `408929052ca2`, that repository's only branch, with no tags;
      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`; and
      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and `tapeout_dec_2026`
      `ff49afe5477c`. So the Sky130 harness still publishes no slot wrapper,
      pad map or `config.txt`. §2.2.8 stands, no §4 verdict moves, no spec
      row is relaxed, and acceptance criterion 3 remains unmet on #103's
      three remaining items.
"""
NEW_BULLETS = FORGE_BULLET + CRITERION_BULLET


def proposal_fixture(
    forge_bullet: str | None = None,
    criterion_bullet: str | None = None,
    new_bullets_in_item: int = 24,
    prior_bullets: str = PRIOR_BULLETS,
) -> str:
    if forge_bullet is None:
        forge_bullet = FORGE_BULLET
    if criterion_bullet is None:
        criterion_bullet = CRITERION_BULLET
    new_bullets = forge_bullet + criterion_bullet
    other = new_bullets if new_bullets_in_item == 23 else ""
    item_24_new = new_bullets if new_bullets_in_item == 24 else ""
    return (
        "## 7. Open items\n"
        "\n"
        "23. **The operator has ruled.**\n"
        "\n"
        f"{other}"
        "\n"
        "24. **Pull request #842 merged.**\n"
        "\n"
        f"{prior_bullets}"
        f"{item_24_new}"
        "\n"
        "None of the above is treated as blocking.\n"
        "\n"
        "## 8. Licensing and EDA flow\n"
    )


class TestHoldDigestRefresh(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_hold_digest_refresh(proposal_fixture()), [])

    def test_missing_item_24_fails(self) -> None:
        bare = "## 7. Open items\n\n23. **One item.**\n"
        self.assertEqual(
            check_hold_digest_refresh(bare), ["proposal is missing Section 7 item 24"]
        )

    def test_missing_forge_re_read_fails(self) -> None:
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=""))
        self.assertEqual(
            misses,
            [f"Section 7 item 24 has no forge re-read dated {FORGE_READ}"],
        )

    def test_missing_criterion_re_check_fails(self) -> None:
        misses = check_hold_digest_refresh(proposal_fixture(criterion_bullet=""))
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24 has no criterion-4 live re-check dated "
                    f"{CRITERION_READ}"
                )
            ],
        )

    @staticmethod
    def flattened(bullet: str) -> str:
        return "    " + " ".join(bullet.split()) + "\n"

    def test_forge_re_read_must_carry_every_fact(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for fact, phrase in FORGE_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(phrase, flat)
                bad = proposal_fixture(forge_bullet=flat.replace(phrase, "etc."))
                misses = check_hold_digest_refresh(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_criterion_re_check_must_carry_every_fact(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for fact, phrase in CRITERION_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(phrase, flat)
                bad = proposal_fixture(criterion_bullet=flat.replace(phrase, "etc."))
                misses = check_hold_digest_refresh(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_a_different_hold_digest_fails(self) -> None:
        forge = FORGE_BULLET.replace("Hold digest #94", "Hold digest #95")
        self.assertNotEqual(forge, FORGE_BULLET)
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=forge))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the hold digest's identity", misses[0])

    def test_stale_aggregate_claim_fails(self) -> None:
        stale = FORGE_BULLET.replace(
            f"2 open PR(s) — {NEW_AGGREGATE}",
            f'2 open PR(s) — {NEW_AGGREGATE}", and it still carries the same aggregate "',
        )
        self.assertNotEqual(stale, FORGE_BULLET)
        self.assertIn(NEW_AGGREGATE, stale)
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=stale))
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 11:38Z forge re-read still says the "
                    "digest carries the morning aggregate"
                )
            ],
        )

    def test_negated_stale_aggregate_claim_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for qualifier in ("no longer", "never"):
            with self.subTest(qualifier=qualifier):
                amended = flat.replace(
                    "That body's aggregate reads",
                    f"The later digest {qualifier} carries the same aggregate. "
                    "That body's aggregate reads",
                )
                self.assertNotEqual(amended, flat)
                self.assertEqual(
                    check_hold_digest_refresh(proposal_fixture(forge_bullet=amended)),
                    [],
                )

    def test_old_aggregate_in_place_of_the_new_one_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            f"2 open PR(s) — {NEW_AGGREGATE}", f"2 open PR(s) — {OLD_AGGREGATE}"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the digest's aggregate", misses[0])

    def test_old_rows_in_place_of_the_new_ones_fail(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            f"#1049 and #1121, each {NEW_ROW}", f"#1049 and #1121, each {OLD_ROW}"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the digest's held rows", misses[0])

    def test_earlier_rows_must_belong_to_the_earlier_revision(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        swapped = flat.replace(
            f"where the {PRIOR_DIGEST_UPDATED_AT} body listed each {OLD_ROW}",
            f"where the {DIGEST_BODY_UPDATED_AT} body listed each {OLD_ROW}",
        )
        self.assertNotEqual(swapped, flat)
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=swapped))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the earlier rows", misses[0])

    def test_entry_must_say_what_the_aggregate_moved_from(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            f'where the {PRIOR_DIGEST_UPDATED_AT} body read "{OLD_AGGREGATE}"', ""
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the earlier aggregate", misses[0])

    def test_a_failed_ci_run_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "reads `success`", "reads `failure`"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits CI on the merge commit", misses[0])

    def test_changed_page_count_or_fetch_outcome_fails(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for original, replacement, fact in (
            (
                "All thirteen Chipalooza pages were fetched",
                "Only two Chipalooza pages were fetched",
                "the number of pages fetched",
            ),
            (
                "and match §2.2.8's fetch",
                "and differ from §2.2.8's fetch",
                "the comparison with §2.2.8's fetch table",
            ),
            (
                "and match §2.2.8's fetch",
                "and do not match §2.2.8's fetch",
                "the comparison with §2.2.8's fetch table",
            ),
        ):
            with self.subTest(replacement=replacement):
                self.assertIn(original, flat)
                criterion = flat.replace(original, replacement)
                misses = check_hold_digest_refresh(
                    proposal_fixture(criterion_bullet=criterion)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

    def test_line_wrapping_does_not_matter(self) -> None:
        rewrapped = CRITERION_BULLET.replace(
            "Wed, 16 Dec 2026 02:26:14\n      GMT",
            "Wed,\n      16 Dec 2026 02:26:14 GMT",
        )
        self.assertNotEqual(rewrapped, CRITERION_BULLET)
        self.assertEqual(
            check_hold_digest_refresh(
                proposal_fixture(
                    forge_bullet=self.flattened(FORGE_BULLET),
                    criterion_bullet=rewrapped,
                )
            ),
            [],
        )

    def test_swapped_merge_facts_fail(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        swapped = flat.replace(PR1307_MERGE_COMMIT, "TEMP")
        swapped = swapped.replace(PR1307_HEAD, PR1307_MERGE_COMMIT)
        swapped = swapped.replace("TEMP", PR1307_HEAD)
        self.assertNotEqual(swapped, flat)
        misses = check_hold_digest_refresh(proposal_fixture(forge_bullet=swapped))
        self.assertTrue(misses, "swapping the merge commit and head changed nothing")
        self.assertTrue(
            any("omits PR #1307's merge" in miss for miss in misses), misses
        )

    def test_forge_re_read_before_the_10_27z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{FORGE_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{CRITERION_BULLET}"
        )
        misses = check_hold_digest_refresh(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 11:38Z forge re-read precedes the "
                    "2026-12-21 10:27Z bullet"
                )
            ],
        )

    def test_criterion_re_check_before_the_10_26z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{CRITERION_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{FORGE_BULLET}"
        )
        misses = check_hold_digest_refresh(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 11:39Z criterion-4 re-check precedes "
                    "the 2026-12-21 10:26Z bullet"
                )
            ],
        )

    def test_a_harness_head_the_21_02z_bullet_does_not_name_fails(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("`2ef5a86964b4`", "`000000000000`", 1)
        )
        self.assertEqual(
            check_hold_digest_refresh(bad),
            [
                (
                    "Section 7 item 24's 2026-12-20 21:02Z criterion-4 re-check omits "
                    "the SG13 harness head: expected '`sg13cmos5l_ocd_chipalooza` "
                    "`tapeout_nov_2026` `2ef5a86964b4`'"
                )
            ],
        )

    def test_without_the_21_02z_bullet_the_heads_cannot_be_checked(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("(2026-12-20)", "(2026-12-19)")
        )
        self.assertEqual(
            check_hold_digest_refresh(bad),
            [
                (
                    "Section 7 item 24 has no 2026-12-20 21:02Z criterion-4 bullet "
                    "to check the harness heads against"
                )
            ],
        )

    def test_bullets_in_another_item_do_not_count(self) -> None:
        misses = check_hold_digest_refresh(proposal_fixture(new_bullets_in_item=23))
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                (
                    "Section 7 item 24 has no criterion-4 live re-check dated "
                    f"{CRITERION_READ}"
                ),
            ],
        )

    def test_commented_out_bullets_are_ignored(self) -> None:
        commented = f"<!--\n{NEW_BULLETS}-->\n"
        fixture = proposal_fixture().replace(NEW_BULLETS, commented)
        self.assertIn("<!--", fixture)
        misses = check_hold_digest_refresh(fixture)
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                (
                    "Section 7 item 24 has no criterion-4 live re-check dated "
                    f"{CRITERION_READ}"
                ),
            ],
        )

    def test_another_days_re_read_does_not_count(self) -> None:
        other_day = NEW_BULLETS.replace(f"({READ_ON},", "(2026-12-22,")
        misses = check_hold_digest_refresh(
            proposal_fixture().replace(NEW_BULLETS, other_day)
        )
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                (
                    "Section 7 item 24 has no criterion-4 live re-check dated "
                    f"{CRITERION_READ}"
                ),
            ],
        )

    def test_later_same_day_readings_can_be_appended(self) -> None:
        later = (
            "    - **Forge re-read (2026-12-21, 15:00Z).** Afternoon observation.\n"
            "    - **Criterion-4 live re-check (2026-12-21, 15:00Z) and why no "
            "§4 verdict moves.** Afternoon observation.\n"
        )
        self.assertEqual(
            check_hold_digest_refresh(
                proposal_fixture(criterion_bullet=CRITERION_BULLET + later)
            ),
            [],
        )

    def test_later_readings_cannot_replace_the_morning_observations(self) -> None:
        later = NEW_BULLETS.replace("11:38Z to 11:42Z", "15:00Z").replace(
            "11:39Z to 11:40Z", "15:00Z"
        )
        misses = check_hold_digest_refresh(
            proposal_fixture().replace(NEW_BULLETS, later)
        )
        self.assertEqual(len(misses), 2, misses)

    def test_redating_either_predecessor_fails(self) -> None:
        for heading in ("Forge re-read", "Criterion-4 live re-check"):
            with self.subTest(heading=heading):
                prior = PRIOR_BULLETS.replace(
                    f"{heading} (2026-12-21, 10:", f"{heading} (2026-12-19, 10:"
                )
                self.assertNotEqual(prior, PRIOR_BULLETS)
                misses = check_hold_digest_refresh(
                    proposal_fixture(prior_bullets=prior)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("2026-12-21 10:", misses[0])

    def test_swapping_harness_commits_in_either_observation_fails(self) -> None:
        for first, second in (
            ("408929052ca2", "2ef5a86964b4"),
            ("521f53d8e8cb", "ff49afe5477c"),
        ):
            for field, observation in (
                ("prior_bullets", PRIOR_BULLETS),
                ("criterion_bullet", CRITERION_BULLET),
            ):
                with self.subTest(first=first, second=second, field=field):
                    swapped = observation.replace(first, "TEMP").replace(second, first)
                    swapped = swapped.replace("TEMP", second)
                    misses = check_hold_digest_refresh(
                        proposal_fixture(**{field: swapped})
                    )
                    self.assertTrue(
                        misses, "each commit must identify its repository and branch"
                    )

    def test_two_forge_re_reads_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_refresh(
            proposal_fixture(forge_bullet=FORGE_BULLET + FORGE_BULLET)
        )
        self.assertEqual(
            misses, [f"Section 7 item 24 has 2 forge re-reads dated {FORGE_READ}"]
        )

    def test_two_criterion_re_checks_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_refresh(
            proposal_fixture(criterion_bullet=CRITERION_BULLET + CRITERION_BULLET)
        )
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24 has 2 criterion-4 live re-checks dated "
                    f"{CRITERION_READ}"
                )
            ],
        )


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_the_2026_12_21_1138z_reads(self) -> None:
        misses = check_hold_digest_refresh(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
