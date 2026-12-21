"""Guard Section 7 item 24's 2026-12-21 forge re-read (issue #121).

The edit history for hold digest #94 confirms both December 20 readings.
Each revision showed two empty tables. On December 21 the aggregate stayed
the same and the held-PR table listed #1049 and #1121 as "UNKNOWN, out at
Doctor". The aged-sequencing table still listed none.

The 10:27Z to 10:36Z forge entry records that change and the two tests-only
merges into ``main`` after PR #1303 landed the December 20 observations. The
10:26Z to 10:36Z criterion-4 entry records that all thirteen Chipalooza
pages match §2.2.8's fetch table and gives the four harness branch heads.
Each entry follows its December 20 predecessor. The guard checks each
repository, branch and commit in the December 21 and December 20 21:02Z
observations and permits subsequent readings on the same day.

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
PR1304_MERGED_AT = "2026-12-21T02:39:38Z"
PR1304_MERGE_COMMIT = "ba35eed6"
PR1304_HEAD = "360fed0c"
ISSUE1302_CLOSED_AT = "02:39:39Z"
PR1306_MERGED_AT = "2026-12-21T07:27:31Z"
PR1306_MERGE_COMMIT = "5145d7cf"
PR1306_HEAD = "80eb3afe"
ISSUE1305_CLOSED_AT = "07:27:32Z"
DIGEST_UPDATED_AT = "2026-12-21T08:54:14Z"
HARNESS_FACTS = (
    ("the Sky130 harness head", "`sky130_ocd_chipalooza` `main` `408929052ca2`"),
    (
        "the SG13 harness head",
        "`sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`",
    ),
    (
        "the two GF180 harness heads",
        "`gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and "
        "`tapeout_dec_2026` `ff49afe5477c`",
    ),
)

FORGE_READ = f"{READ_ON}, 10:27Z to 10:36Z"
CRITERION_READ = f"{READ_ON}, 10:26Z to 10:36Z"
FORGE_HEADING = f"- **Forge re-read ({FORGE_READ}).**"
CRITERION_HEADING = (
    f"- **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict moves.**"
)
PRIOR_FORGE_HEADING = "- **Forge re-read (2026-12-20, 22:39Z to 22:47Z).**"
PRIOR_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-20, 22:37Z) and why no §4 verdict moves.**"
)
EARLIER_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-20) and why no §4 verdict moves.**"
)

FORGE_FACTS = (
    (
        "the merge that landed the preceding observations",
        "PR #1303 merged at 2026-12-20T23:24:45Z (merge commit `dd0541f5`) and "
        "landed the December 20 observations above. The next two merges touched only tests.",
    ),
    (
        "PR #1304's merge",
        f"PR #1304 merged at {PR1304_MERGED_AT} (merge commit "
        f"`{PR1304_MERGE_COMMIT}`) at head `{PR1304_HEAD}`, and #1302 closed "
        f"with it at {ISSUE1302_CLOSED_AT}",
    ),
    (
        "PR #1306's merge",
        f"PR #1306 merged at {PR1306_MERGED_AT} (merge commit "
        f"`{PR1306_MERGE_COMMIT}`) at head `{PR1306_HEAD}`, and #1305 closed "
        f"with it at {ISSUE1305_CLOSED_AT}",
    ),
    ("the scope of the change", "changes twelve files, all under `sim/tests/`"),
    (
        "what the merges left unchanged",
        "No record, decision record, spec row, `layout/` path or `signoff/` "
        "path changed",
    ),
    ("the earlier guard count", "763 between them"),
    ("the helper's tests", "`test_proposal_text.py` adds 25"),
    ("the suite readout", "reads 788 tests OK"),
    (
        "CI on the two merge commits",
        "CI runs 50715798343 (on `ba35eed6`) and 50751378005 (on `5145d7cf`) "
        "each read `success`",
    ),
    ("DR-007's status", "`DR-007`'s Status line is still `proposed`"),
    ("the layout pin", "`layout/requirements.txt` still pins `klayout-tools==0.6.0`"),
    ("#103's park", "park record on #729 still dated 2026-12-14T17:38:37Z"),
    ("the hold digest's identity", "edit history for hold digest #94 confirms"),
    ("the digest's last-updated time", f"last updated {DIGEST_UPDATED_AT}"),
    (
        "the digest's aggregate",
        "the same aggregate the 20:58Z to 21:09Z bullet quotes",
    ),
    (
        "the digest's held rows",
        '#1049 ("Ratification by merge for DR-026") and #1121 ("Ratification '
        'by merge for DR-007 and DR-028"), each "UNKNOWN, out at Doctor"',
    ),
    (
        "which table lists none",
        'Only its "Aged bare sequencing holds" table lists none',
    ),
    (
        "the two December 20 digest revisions",
        "The revisions at 2026-12-20T20:54:02Z and 2026-12-20T22:33:37Z "
        "each show an empty row in both tables",
    ),
    (
        "the December 20 body timestamps",
        "Their body timestamps are 20:54:01Z and 22:33:36Z, respectively",
    ),
)

CRITERION_FACTS = (
    ("the number of pages fetched", "All thirteen Chipalooza pages were fetched"),
    ("the fetch source", "from `https://opencircuitdesign.com/chipalooza/`"),
    (
        "the comparison with §2.2.8's fetch table",
        "and match §2.2.8's fetch table in status, byte count, SHA-256 prefix "
        "and `Last-Modified`",
    ),
    (
        "the rules page as fetched",
        "`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14 GMT",
    ),
    ("the eight full digests", "the eight full digests match"),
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


def check_hold_digest_read(proposal_text: str) -> list[str]:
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
                    f"Section 7 item 24's {READ_ON} forge re-read omits {fact}: "
                    f"expected {phrase!r}"
                )
        if not prior_forge:
            misses.append(
                "Section 7 item 24 has no 2026-12-20 22:39Z forge predecessor"
            )
        elif bullets.index(forge[0]) < prior_forge[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} forge re-read precedes the "
                "2026-12-20 22:39Z bullet"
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
                    f"Section 7 item 24's {READ_ON} criterion-4 re-check omits "
                    f"{fact}: expected {phrase!r}"
                )
        if not prior_criterion:
            misses.append(
                "Section 7 item 24 has no 2026-12-20 22:37Z criterion-4 predecessor"
            )
        elif bullets.index(criterion[0]) < prior_criterion[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} criterion-4 re-check precedes the "
                "2026-12-20 22:37Z bullet"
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
    "    - **Forge re-read (2026-12-20, 22:39Z to 22:47Z).** Hold digest #94\n"
    "      reads the same aggregate, and both of its tables list none.\n"
    "    - **Criterion-4 live re-check (2026-12-20, 22:37Z) and why no §4\n"
    "      verdict moves.** All thirteen pages match.\n"
)
FORGE_BULLET = f"""\
    - **Forge re-read ({READ_ON}, 10:27Z to 10:36Z).** PR #1303 merged at
      2026-12-20T23:24:45Z (merge commit `dd0541f5`) and landed the December
      20 observations above. The next two merges touched only tests.
      PR #1304 merged at {PR1304_MERGED_AT} (merge commit
      `{PR1304_MERGE_COMMIT}`) at head `{PR1304_HEAD}`, and #1302 closed with
      it at {ISSUE1302_CLOSED_AT}; PR #1306 merged at {PR1306_MERGED_AT}
      (merge commit `{PR1306_MERGE_COMMIT}`) at head `{PR1306_HEAD}`, and
      #1305 closed with it at {ISSUE1305_CLOSED_AT}. From `dd0541f5` to
      `5145d7cf` the tree changes twelve files, all under `sim/tests/`. No
      record, decision record, spec row, `layout/` path or `signoff/` path
      changed. Each guard module still defines the number of tests it defined
      then, 763 between them, and `test_proposal_text.py` adds 25; the suite
      reads 788 tests OK. CI runs 50715798343 (on `ba35eed6`) and 50751378005
      (on `5145d7cf`) each read `success`. `DR-007`'s Status line is still
      `proposed`, and `layout/requirements.txt` still pins
      `klayout-tools==0.6.0`; #103's park record on #729 still dated
      2026-12-14T17:38:37Z. GitHub's edit history for hold digest #94 confirms
      the December 20 readings. The digest, last updated {DIGEST_UPDATED_AT},
      carries the same aggregate the 20:58Z to 21:09Z bullet quotes, and its
      table of held pull requests has two rows, #1049 ("Ratification by merge
      for DR-026") and #1121 ("Ratification by merge for DR-007 and DR-028"),
      each "UNKNOWN, out at Doctor". Only its "Aged bare sequencing holds"
      table lists none. The revisions at 2026-12-20T20:54:02Z and
      2026-12-20T22:33:37Z each show an empty row in both tables. Their body
      timestamps are 20:54:01Z and 22:33:36Z, respectively.
"""
CRITERION_BULLET = f"""\
    - **Criterion-4 live re-check ({READ_ON}, 10:26Z to 10:36Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched at
      10:26:58Z from `https://opencircuitdesign.com/chipalooza/` and match
      §2.2.8's fetch table in status, byte count, SHA-256 prefix and
      `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026
      02:26:14 GMT), and the eight full digests match. `sitemap.xml` returns
      404, and `index.html` and `challenge-4.html` link no `.html` page
      outside the thirteen. `git ls-remote` gives `sky130_ocd_chipalooza`
      `main` `408929052ca2`, `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026`
      `2ef5a86964b4`, and `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb`
      and `tapeout_dec_2026` `ff49afe5477c`, so the Sky130
      harness still publishes no slot wrapper, pad map or `config.txt`. No
      §4 verdict moves, and acceptance criterion 3 remains unmet on #103's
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


class TestHoldDigestRead(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_hold_digest_read(proposal_fixture()), [])

    def test_missing_item_24_fails(self) -> None:
        bare = "## 7. Open items\n\n23. **One item.**\n"
        self.assertEqual(
            check_hold_digest_read(bare), ["proposal is missing Section 7 item 24"]
        )

    def test_missing_forge_re_read_fails(self) -> None:
        misses = check_hold_digest_read(proposal_fixture(forge_bullet=""))
        self.assertEqual(
            misses,
            [f"Section 7 item 24 has no forge re-read dated {FORGE_READ}"],
        )

    def test_missing_criterion_re_check_fails(self) -> None:
        misses = check_hold_digest_read(proposal_fixture(criterion_bullet=""))
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no criterion-4 live re-check dated {CRITERION_READ}"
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
                misses = check_hold_digest_read(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_criterion_re_check_must_carry_every_fact(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for fact, phrase in CRITERION_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(phrase, flat)
                bad = proposal_fixture(criterion_bullet=flat.replace(phrase, "etc."))
                misses = check_hold_digest_read(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_a_different_hold_digest_fails(self) -> None:
        forge = FORGE_BULLET.replace("hold digest #94", "hold digest #95")
        self.assertNotEqual(forge, FORGE_BULLET)
        misses = check_hold_digest_read(proposal_fixture(forge_bullet=forge))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the hold digest's identity", misses[0])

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
                misses = check_hold_digest_read(
                    proposal_fixture(criterion_bullet=criterion)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

    def test_line_wrapping_does_not_matter(self) -> None:
        rewrapped = CRITERION_BULLET.replace(
            "Wed, 16 Dec 2026\n      02:26:14", "Wed,\n      16 Dec 2026 02:26:14"
        )
        self.assertNotEqual(rewrapped, CRITERION_BULLET)
        self.assertEqual(
            check_hold_digest_read(
                proposal_fixture(
                    forge_bullet=self.flattened(FORGE_BULLET),
                    criterion_bullet=rewrapped,
                )
            ),
            [],
        )

    def test_swapped_merges_fail(self) -> None:
        swapped = self.flattened(FORGE_BULLET).replace(PR1304_MERGE_COMMIT, "TEMP")
        swapped = swapped.replace(PR1306_MERGE_COMMIT, PR1304_MERGE_COMMIT)
        swapped = swapped.replace("TEMP", PR1306_MERGE_COMMIT)
        misses = check_hold_digest_read(proposal_fixture(forge_bullet=swapped))
        self.assertTrue(misses, "swapping the merge commits changed nothing")
        for miss in misses:
            with self.subTest(miss=miss):
                self.assertIn(" omits ", miss)
        for merge in ("PR #1304's merge", "PR #1306's merge"):
            with self.subTest(merge=merge):
                self.assertTrue(
                    any(f"omits {merge}" in miss for miss in misses), misses
                )

    def test_a_digest_with_no_held_rows_is_not_what_was_read(self) -> None:
        rows = dict(FORGE_FACTS)["the digest's held rows"]
        empty_tables = self.flattened(FORGE_BULLET).replace(
            'each "UNKNOWN, out at Doctor"', "none"
        )
        self.assertNotIn(rows, empty_tables)
        misses = check_hold_digest_read(proposal_fixture(forge_bullet=empty_tables))
        self.assertEqual(
            misses,
            [
                "Section 7 item 24's 2026-12-21 forge re-read omits the digest's "
                f"held rows: expected {rows!r}"
            ],
        )

    def test_forge_re_read_before_the_2026_12_20_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{FORGE_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{CRITERION_BULLET}"
        )
        misses = check_hold_digest_read(moved)
        self.assertEqual(
            misses,
            [
                "Section 7 item 24's 2026-12-21 forge re-read precedes the "
                "2026-12-20 22:39Z bullet"
            ],
        )

    def test_criterion_re_check_before_the_2026_12_20_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{CRITERION_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{FORGE_BULLET}"
        )
        misses = check_hold_digest_read(moved)
        self.assertEqual(
            misses,
            [
                "Section 7 item 24's 2026-12-21 criterion-4 re-check precedes the "
                "2026-12-20 22:37Z bullet"
            ],
        )

    def test_a_harness_head_the_21_02z_bullet_does_not_name_fails(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("`2ef5a86964b4`", "`000000000000`")
        )
        self.assertEqual(
            check_hold_digest_read(bad),
            [
                "Section 7 item 24's 2026-12-20 21:02Z criterion-4 re-check omits "
                "the SG13 harness head: expected '`sg13cmos5l_ocd_chipalooza` "
                "`tapeout_nov_2026` `2ef5a86964b4`'"
            ],
        )

    def test_without_the_21_02z_bullet_the_heads_cannot_be_checked(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("(2026-12-20)", "(2026-12-19)")
        )
        self.assertEqual(
            check_hold_digest_read(bad),
            [
                "Section 7 item 24 has no 2026-12-20 21:02Z criterion-4 bullet "
                "to check the harness heads against"
            ],
        )

    def test_bullets_in_another_item_do_not_count(self) -> None:
        misses = check_hold_digest_read(proposal_fixture(new_bullets_in_item=23))
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                f"Section 7 item 24 has no criterion-4 live re-check dated {CRITERION_READ}",
            ],
        )

    def test_commented_out_bullets_are_ignored(self) -> None:
        commented = f"<!--\n{NEW_BULLETS}-->\n"
        fixture = proposal_fixture().replace(NEW_BULLETS, commented)
        self.assertIn("<!--", fixture)
        misses = check_hold_digest_read(fixture)
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                f"Section 7 item 24 has no criterion-4 live re-check dated {CRITERION_READ}",
            ],
        )

    def test_another_days_re_read_does_not_count(self) -> None:
        other_day = NEW_BULLETS.replace(f"({READ_ON},", "(2026-12-22,")
        misses = check_hold_digest_read(
            proposal_fixture().replace(NEW_BULLETS, other_day)
        )
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has no forge re-read dated {FORGE_READ}",
                f"Section 7 item 24 has no criterion-4 live re-check dated {CRITERION_READ}",
            ],
        )

    def test_later_same_day_readings_can_be_appended(self) -> None:
        later = (
            "    - **Forge re-read (2026-12-21, 15:00Z).** Afternoon observation.\n"
            "    - **Criterion-4 live re-check (2026-12-21, 15:00Z) and why no "
            "§4 verdict moves.** Afternoon observation.\n"
        )
        self.assertEqual(
            check_hold_digest_read(
                proposal_fixture(criterion_bullet=CRITERION_BULLET + later)
            ),
            [],
        )

    def test_later_readings_cannot_replace_the_morning_observations(self) -> None:
        later = NEW_BULLETS.replace("10:27Z to 10:36Z", "15:00Z").replace(
            "10:26Z to 10:36Z", "15:00Z"
        )
        misses = check_hold_digest_read(proposal_fixture().replace(NEW_BULLETS, later))
        self.assertEqual(len(misses), 2, misses)

    def test_redating_either_predecessor_fails(self) -> None:
        for heading in ("Forge re-read", "Criterion-4 live re-check"):
            with self.subTest(heading=heading):
                prior = PRIOR_BULLETS.replace(
                    f"{heading} (2026-12-20, 22:", f"{heading} (2026-12-19, 22:"
                )
                misses = check_hold_digest_read(proposal_fixture(prior_bullets=prior))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("2026-12-20", misses[0])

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
                    misses = check_hold_digest_read(
                        proposal_fixture(**{field: swapped})
                    )
                    self.assertTrue(
                        misses, "each commit must identify its repository and branch"
                    )

    def test_two_forge_re_reads_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_read(
            proposal_fixture(forge_bullet=FORGE_BULLET + FORGE_BULLET)
        )
        self.assertEqual(
            misses, [f"Section 7 item 24 has 2 forge re-reads dated {FORGE_READ}"]
        )

    def test_two_criterion_re_checks_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_read(
            proposal_fixture(criterion_bullet=CRITERION_BULLET + CRITERION_BULLET)
        )
        self.assertEqual(
            misses,
            [
                f"Section 7 item 24 has 2 criterion-4 live re-checks dated {CRITERION_READ}"
            ],
        )


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_the_2026_12_21_reads(self) -> None:
        misses = check_hold_digest_read(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
