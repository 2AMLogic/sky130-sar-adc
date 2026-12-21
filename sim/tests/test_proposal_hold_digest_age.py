"""Guard Section 7 item 24's 2026-12-21 12:28Z forge re-read (issue #121).

PR #1308 merged at 12:25:37Z. It landed the 11:38Z to 11:42Z observations
and the guard that pins them, and it changed nothing else.

Hold digest #94 was rewritten at 12:13:29Z, between that read and that
merge. Compared line by line with the 10:33:59Z revision, three of its lines
differ: the "Last updated" stamp, the aggregate, whose "oldest 28d" becomes
"oldest 29d", and one sentence, which is replaced. Its two held rows, their
bases, both conflict-since markers and its empty aged-sequencing table are
unchanged. The forge entry records that change, may not present the 28d
aggregate or the replaced sentence as the digest's current reading, and
records the forge around it, which did not move. The criterion-4 entry
records that all thirteen Chipalooza pages match §2.2.8's fetch table and
gives the four harness branch heads. Each entry follows its 11:38Z and
11:39Z predecessor and permits later readings on the same day.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import textwrap
import unittest
from pathlib import Path

if __package__:
    from .proposal_text import numbered_items, visible_text
else:
    from proposal_text import numbered_items, visible_text

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"

READ_ON = "2026-12-21"
FORGE_READ = "2026-12-21, 12:28Z to 12:32Z"
CRITERION_READ = "2026-12-21, 12:31Z to 12:32Z"
PR1308_MERGED_AT = "2026-12-21T12:25:37Z"
PR1308_MERGE_COMMIT = "6478d2a2"
PR1308_HEAD = "00e0b023"
CI_RUN = "50800210552"
DIGEST_BODY_UPDATED_AT = "2026-12-21T12:13:29Z"
DIGEST_EDITED_AT = "2026-12-21T12:13:29Z"
PRIOR_DIGEST_UPDATED_AT = "2026-12-21T10:33:59Z"
THIRD_DIGEST_UPDATED_AT = "2026-12-21T08:54:14Z"
CONFLICT_SINCE = "2026-12-21T10:33:59Z"
AGGREGATE_STEM = "Merge-risk holds: 2 open PR(s) — "
UNCHANGED_PART = "2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor, "
NEW_AGGREGATE = UNCHANGED_PART + "oldest 29d"
OLD_AGGREGATE = UNCHANGED_PART + "oldest 28d"
HELD_ROW = '"CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor"'
REPLACED_SENTENCE = (
    "\"The conflict clocks begin with this pass's live observations of the two "
    'PRs out at Doctor. Both carry operator holds."'
)
REPLACEMENT_SENTENCE = (
    '"Both PRs remain conflicting and carry operator ratification holds. The '
    'conflict clocks retain the first observed timestamps."'
)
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

FORGE_HEADING = f"- **Forge re-read ({FORGE_READ}).**"
CRITERION_HEADING = (
    f"- **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict moves.**"
)
PRIOR_FORGE_HEADING = "- **Forge re-read (2026-12-21, 11:38Z to 11:42Z).**"
PRIOR_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-21, 11:39Z to 11:40Z) and why no §4 "
    "verdict moves.**"
)
EARLIER_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-20) and why no §4 verdict moves.**"
)
AFFIRMATIVE_VERB = r"(?<!\bno longer )(?<!\bnever )\b"
QUOTING_VERB = AFFIRMATIVE_VERB + r"(?:reads|carries|shows|adds|contains) "
STALE_AGGREGATE_RE = re.compile(
    QUOTING_VERB + rf'"(?:{re.escape(AGGREGATE_STEM + OLD_AGGREGATE)}|oldest 28d)"',
    re.IGNORECASE,
)
STALE_SENTENCE_RE = re.compile(
    QUOTING_VERB + re.escape(REPLACED_SENTENCE), re.IGNORECASE
)
SAME_AGGREGATE_RE = re.compile(
    AFFIRMATIVE_VERB + r"carries the same aggregate\b", re.IGNORECASE
)

FORGE_FACTS = (
    (
        "PR #1308's merge",
        (
            f"PR #1308 merged at {PR1308_MERGED_AT} (merge commit "
            f"`{PR1308_MERGE_COMMIT}`) at head `{PR1308_HEAD}`"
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
        "`sim/tests/test_proposal_hold_digest_refresh.py`",
    ),
    (
        "what the merge left unchanged",
        "No record, decision record or spec row changed",
    ),
    ("DR-007's status", "`DR-007`'s Status line is still `proposed`"),
    (
        "CI on the merge commit",
        f"CI run {CI_RUN} (`CI`, push) on `{PR1308_MERGE_COMMIT}` reads `success`",
    ),
    ("the unread job list", "its job list was not read"),
    ("why the job list is unread", "the jobs endpoint returned HTTP 401 twice"),
    (
        "the hold digest's rewrite",
        f"Hold digest #94 was rewritten at {DIGEST_EDITED_AT}",
    ),
    (
        "the rewrite's place between the read and the merge",
        (
            "before that merge and after the read the 11:38Z to 11:42Z forge bullet "
            "records"
        ),
    ),
    (
        "the earlier digest body",
        (
            f"body last updated {PRIOR_DIGEST_UPDATED_AT} as the 11:38Z to 11:42Z "
            "forge bullet describes it"
        ),
    ),
    (
        "the digest's last-updated time",
        f'"Last updated: {DIGEST_BODY_UPDATED_AT}"',
    ),
    (
        "how the two revisions were compared",
        "Comparing the two revisions line by line, three lines differ",
    ),
    ("the final newline", "the later body adds a final newline"),
    (
        "what the aggregate moved from",
        'The aggregate moves from "oldest 28d" to "oldest 29d"',
    ),
    (
        "the digest's aggregate",
        f'the later body reads "{AGGREGATE_STEM}{NEW_AGGREGATE}"',
    ),
    (
        "the earlier aggregate",
        (
            f"where the {PRIOR_DIGEST_UPDATED_AT} body read "
            f'"{AGGREGATE_STEM}{OLD_AGGREGATE}"'
        ),
    ),
    (
        "the replaced sentence",
        f"The sentence {REPLACED_SENTENCE} is replaced by {REPLACEMENT_SENTENCE}",
    ),
    (
        "the digest's held rows",
        f"still lists #1049 and #1121, each {HELD_ROW}",
    ),
    ("the rows' base", '"DIRTY (conflicts with base)"'),
    (
        "the two conflict-since markers",
        (f"both `champion:conflict-since` markers still read `TS={CONFLICT_SINCE}`"),
    ),
    (
        "which table lists none",
        'Only its "Aged bare sequencing holds" table lists none',
    ),
    (
        "the two differing figures",
        '"oldest 29d" and each row\'s "0d" are different figures',
    ),
    (
        "the third revision",
        (
            f"The edit history's {THIRD_DIGEST_UPDATED_AT} revision reads the "
            "aggregate and the two rows the 10:27Z and 11:38Z forge bullets attribute "
            "to it"
        ),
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
        "No issue or pull request was opened after 11:42Z other than PR #1308",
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
    ("when the harness was read", "`git ls-remote` at 12:32:13Z gives"),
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


def check_hold_digest_age(proposal_text: str) -> list[str]:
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
                    f"Section 7 item 24's {READ_ON} 12:28Z forge re-read omits "
                    f"{fact}: expected {phrase!r}"
                )
        if STALE_AGGREGATE_RE.search(forge[0]):
            misses.append(
                f"Section 7 item 24's {READ_ON} 12:28Z forge re-read presents the "
                "28d aggregate as the digest's current reading"
            )
        if STALE_SENTENCE_RE.search(forge[0]):
            misses.append(
                f"Section 7 item 24's {READ_ON} 12:28Z forge re-read presents the "
                "replaced sentence as still in the digest"
            )
        if SAME_AGGREGATE_RE.search(forge[0]):
            misses.append(
                f"Section 7 item 24's {READ_ON} 12:28Z forge re-read says the digest "
                "carries the same aggregate"
            )
        if not prior_forge:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 11:38Z forge predecessor"
            )
        elif bullets.index(forge[0]) < prior_forge[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} 12:28Z forge re-read precedes the "
                "2026-12-21 11:38Z bullet"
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
                    f"Section 7 item 24's {READ_ON} 12:31Z criterion-4 re-check omits "
                    f"{fact}: expected {phrase!r}"
                )
        if not prior_criterion:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 11:39Z criterion-4 predecessor"
            )
        elif bullets.index(criterion[0]) < prior_criterion[0]:
            misses.append(
                f"Section 7 item 24's {READ_ON} 12:31Z criterion-4 re-check precedes "
                "the 2026-12-21 11:39Z bullet"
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
        observed: list[tuple[str, str]] = []
        if prior_criterion:
            observed.append(
                ("2026-12-21 11:39Z criterion-4 re-check", bullets[prior_criterion[0]])
            )
        if earlier:
            observed.append(("2026-12-20 21:02Z criterion-4 re-check", earlier[0]))
        for name, bullet in observed:
            for fact, phrase in HARNESS_FACTS:
                if phrase not in bullet:
                    misses.append(
                        f"Section 7 item 24's {name} omits {fact}: expected {phrase!r}"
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
    "    - **Forge re-read (2026-12-21, 11:38Z to 11:42Z).** PR #1307 merged.\n"
    "      Hold digest #94, last updated 2026-12-21T10:33:59Z, moved the\n"
    "      aggregate and the rows.\n"
    "    - **Criterion-4 live re-check (2026-12-21, 11:39Z to 11:40Z) and why\n"
    "      no §4 verdict moves.** Pages fetched. `git ls-remote` gives\n"
    "      `sky130_ocd_chipalooza` `main` `408929052ca2`;\n"
    "      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`; and\n"
    "      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and `tapeout_dec_2026`\n"
    "      `ff49afe5477c`.\n"
)
WRAP_WIDTH = 77


def wrapped(bullet: str) -> str:
    """The flattened bullet, wrapped the way the document wraps its own."""
    return (
        textwrap.fill(
            bullet,
            width=WRAP_WIDTH,
            initial_indent="    ",
            subsequent_indent="      ",
            break_long_words=False,
            break_on_hyphens=False,
        )
        + "\n"
    )


FORGE_BULLET = wrapped(
    f"- **Forge re-read ({FORGE_READ}).** Read live between 12:28Z and 12:32Z."
    " One merge since the 11:38Z to 11:42Z forge bullet: PR #1308 merged at"
    f" {PR1308_MERGED_AT} (merge commit `{PR1308_MERGE_COMMIT}`) at head"
    f" `{PR1308_HEAD}`. It changes this document and one new guard module under"
    " `sim/tests/`, and nothing else: the two bullets above and the guard that"
    " pins them, `sim/tests/test_proposal_hold_digest_refresh.py`. No record,"
    " decision record or spec row changed, and `DR-007`'s Status line is still"
    f" `proposed`. CI run {CI_RUN} (`CI`, push) on `{PR1308_MERGE_COMMIT}` reads"
    " `success`; its job list was not read, because the jobs endpoint returned"
    " HTTP 401 twice while `gh run list` at 12:31:08Z and the `klayout-tools`"
    " release and tag reads at 12:31Z succeeded. Hold digest #94 was rewritten"
    f" at {DIGEST_EDITED_AT}, before that merge and after the read the 11:38Z to"
    " 11:42Z forge bullet records. Its edit history shows the body last updated"
    f" {PRIOR_DIGEST_UPDATED_AT} as the 11:38Z to 11:42Z forge bullet describes"
    f' it, and the later body reads "Last updated: {DIGEST_BODY_UPDATED_AT}".'
    " Comparing the two revisions line by line, three lines differ and the later"
    ' body adds a final newline. The aggregate moves from "oldest 28d" to'
    ' "oldest 29d" and otherwise reads the same: the later body reads'
    f' "{AGGREGATE_STEM}{NEW_AGGREGATE}", where the {PRIOR_DIGEST_UPDATED_AT} body'
    f' read "{AGGREGATE_STEM}{OLD_AGGREGATE}". The sentence {REPLACED_SENTENCE}'
    f" is replaced by {REPLACEMENT_SENTENCE} The third differing line is the"
    ' "Last updated" stamp. Its table of held pull requests still lists #1049'
    f' and #1121, each {HELD_ROW}, on base "DIRTY (conflicts with base)", and'
    " both `champion:conflict-since` markers still read"
    f' `TS={CONFLICT_SINCE}`. Only its "Aged bare sequencing holds" table lists'
    ' none. The aggregate\'s "oldest 29d" and each row\'s "0d" are different'
    f" figures. The edit history's {THIRD_DIGEST_UPDATED_AT} revision reads the"
    " aggregate and the two rows the 10:27Z and 11:38Z forge bullets attribute"
    " to it. Everything else reads as the 11:38Z to 11:42Z forge bullet leaves"
    " it. #103 is open and `loom:blocked`, its park record on #729 still dated"
    " 2026-12-14T17:38:37Z and the 06:17:32Z lease release still its latest"
    " comment; #729, #734, #785 and #743 are open and `loom:blocked`; #784 is"
    " open with `loom:issue`; PR #788 is `CONFLICTING` at `b179ecb5`; PR #798 is"
    " `MERGEABLE` at `1b67eade` with `loom:pr`, on base `feature/issue-784`."
    " #1036, #1049 and #1121 are open at unchanged heads (`51de0d87`,"
    " `b49e0d5c`, `e4df91eb`), each `CONFLICTING`; those three and PR #788 each"
    " returned `UNKNOWN` on a first read and `CONFLICTING` on a second."
    " `layout/requirements.txt` still pins `klayout-tools==0.6.0`. No issue or"
    " pull request was opened after 11:42Z other than PR #1308."
)
CRITERION_BULLET = wrapped(
    f"- **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict"
    " moves.** All thirteen Chipalooza pages were fetched from"
    " `https://opencircuitdesign.com/chipalooza/` between 12:31:19Z and"
    " 12:31:26Z and match"
    " §2.2.8's fetch table in status, byte count, SHA-256 prefix and"
    " `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026"
    " 02:26:14 GMT); the eight full digests match too. `sitemap.xml` returns"
    " 404, and `index.html` and `challenge-4.html` link no `.html` page outside"
    " the thirteen. `git ls-remote` at 12:32:13Z gives `sky130_ocd_chipalooza`"
    " `main` `408929052ca2`, that repository's only branch, with no tags;"
    " `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`; and"
    " `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and `tapeout_dec_2026`"
    " `ff49afe5477c`. So the Sky130 harness still publishes no slot wrapper,"
    " pad map or `config.txt`. §2.2.8 stands, no §4 verdict moves, no spec row"
    " is relaxed, and acceptance criterion 3 remains unmet on #103's three"
    " remaining items."
)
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


class TestHoldDigestAge(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_hold_digest_age(proposal_fixture()), [])

    def test_missing_item_24_fails(self) -> None:
        bare = "## 7. Open items\n\n23. **One item.**\n"
        self.assertEqual(
            check_hold_digest_age(bare), ["proposal is missing Section 7 item 24"]
        )

    def test_missing_forge_re_read_fails(self) -> None:
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=""))
        self.assertEqual(
            misses,
            [f"Section 7 item 24 has no forge re-read dated {FORGE_READ}"],
        )

    def test_missing_criterion_re_check_fails(self) -> None:
        misses = check_hold_digest_age(proposal_fixture(criterion_bullet=""))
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
                misses = check_hold_digest_age(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_criterion_re_check_must_carry_every_fact(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for fact, phrase in CRITERION_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(phrase, flat)
                bad = proposal_fixture(criterion_bullet=flat.replace(phrase, "etc."))
                misses = check_hold_digest_age(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_a_different_hold_digest_fails(self) -> None:
        forge = self.flattened(FORGE_BULLET).replace(
            "Hold digest #94", "Hold digest #95"
        )
        self.assertNotEqual(forge, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=forge))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the hold digest's rewrite", misses[0])

    def test_the_old_aggregate_as_the_current_reading_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        stale = flat.replace(
            f'the later body reads "{AGGREGATE_STEM}{NEW_AGGREGATE}"',
            f'the later body reads "{AGGREGATE_STEM}{OLD_AGGREGATE}"',
        )
        self.assertNotEqual(stale, flat)
        self.assertIn(f'reads "{AGGREGATE_STEM}{OLD_AGGREGATE}"', stale)
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=stale))
        self.assertEqual(len(misses), 2, misses)
        self.assertIn(
            "Section 7 item 24's 2026-12-21 12:28Z forge re-read presents the 28d "
            "aggregate as the digest's current reading",
            misses,
        )

    def test_a_stale_aggregate_sentence_beside_the_new_one_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        full = AGGREGATE_STEM + OLD_AGGREGATE
        for verb, value in (
            ("reads", "oldest 28d"),
            ("contains", "oldest 28d"),
            ("still reads", full),
            ("carries", full),
            ("shows", full),
        ):
            with self.subTest(verb=verb, value=value):
                stale = flat.replace(
                    "The third differing line",
                    f'The later body {verb} "{value}". The third differing line',
                )
                self.assertNotEqual(stale, flat)
                misses = check_hold_digest_age(proposal_fixture(forge_bullet=stale))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("presents the 28d aggregate", misses[0])

    def test_the_past_tense_reading_of_the_old_aggregate_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        self.assertIn(f'body read "{AGGREGATE_STEM}{OLD_AGGREGATE}"', flat)
        self.assertIsNone(STALE_AGGREGATE_RE.search(flat))

    def test_explicitly_negated_stale_quotes_pass(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for claim in (
            f'no longer reads "{AGGREGATE_STEM}{OLD_AGGREGATE}"',
            'no longer reads "oldest 28d"',
            'never shows "oldest 28d"',
            f"no longer contains {REPLACED_SENTENCE}",
            f"never carries {REPLACED_SENTENCE}",
        ):
            with self.subTest(claim=claim):
                amended = flat.replace(
                    "The third differing line",
                    f"The later body {claim}. The third differing line",
                )
                self.assertNotEqual(amended, flat)
                self.assertEqual(
                    check_hold_digest_age(proposal_fixture(forge_bullet=amended)), []
                )

    def test_the_old_aggregate_in_place_of_both_readings_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            f'the later body reads "{AGGREGATE_STEM}{NEW_AGGREGATE}"', ""
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the digest's aggregate", misses[0])

    def test_the_entry_must_say_what_the_aggregate_moved_from(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for original, fact in (
            (
                'The aggregate moves from "oldest 28d" to "oldest 29d"',
                "what the aggregate moved from",
            ),
            (
                (
                    f"where the {PRIOR_DIGEST_UPDATED_AT} body read "
                    f'"{AGGREGATE_STEM}{OLD_AGGREGATE}"'
                ),
                "the earlier aggregate",
            ),
        ):
            with self.subTest(fact=fact):
                self.assertIn(original, flat)
                misses = check_hold_digest_age(
                    proposal_fixture(forge_bullet=flat.replace(original, ""))
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

    def test_same_aggregate_claim_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        stale = flat.replace(
            "The third differing line",
            "It still carries the same aggregate as the 10:33:59Z body. "
            "The third differing line",
        )
        self.assertNotEqual(stale, flat)
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=stale))
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 12:28Z forge re-read says the "
                    "digest carries the same aggregate"
                )
            ],
        )

    def test_negated_same_aggregate_claim_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for qualifier in ("no longer", "never"):
            with self.subTest(qualifier=qualifier):
                amended = flat.replace(
                    "The third differing line",
                    f"The later body {qualifier} carries the same aggregate. "
                    "The third differing line",
                )
                self.assertNotEqual(amended, flat)
                self.assertEqual(
                    check_hold_digest_age(proposal_fixture(forge_bullet=amended)),
                    [],
                )

    def test_replaced_sentence_must_name_both_texts(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for original in (REPLACED_SENTENCE, REPLACEMENT_SENTENCE):
            with self.subTest(sentence=original[:30]):
                self.assertIn(
                    f"The sentence {REPLACED_SENTENCE} is replaced by "
                    f"{REPLACEMENT_SENTENCE}",
                    flat,
                )
                misses = check_hold_digest_age(
                    proposal_fixture(forge_bullet=flat.replace(original, '"etc."'))
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits the replaced sentence", misses[0])

    def test_the_replaced_sentence_as_still_present_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for stale in (
            f"The body still reads {REPLACED_SENTENCE}",
            f"The body adds {REPLACED_SENTENCE}",
            f"The body carries {REPLACED_SENTENCE}",
            f"The later body still contains {REPLACED_SENTENCE}",
            f"The later body shows {REPLACED_SENTENCE}",
        ):
            with self.subTest(stale=stale[:24]):
                amended = flat.replace(
                    "The third differing line", f"{stale}. The third differing line"
                )
                self.assertNotEqual(amended, flat)
                misses = check_hold_digest_age(proposal_fixture(forge_bullet=amended))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("presents the replaced sentence", misses[0])

    def test_the_replacement_sentence_as_present_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        amended = flat.replace(
            "The third differing line",
            f"The body reads {REPLACEMENT_SENTENCE} The third differing line",
        )
        self.assertNotEqual(amended, flat)
        self.assertEqual(
            check_hold_digest_age(proposal_fixture(forge_bullet=amended)), []
        )

    def test_the_rewrite_must_sit_between_the_read_and_the_merge(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for replacement in (
            "after that merge and before the read",
            "before that merge and before the read",
            "after that merge and after the read",
        ):
            with self.subTest(replacement=replacement):
                wrong = flat.replace(
                    "before that merge and after the read", replacement
                )
                self.assertNotEqual(wrong, flat)
                misses = check_hold_digest_age(proposal_fixture(forge_bullet=wrong))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(
                    "the rewrite's place between the read and the merge", misses[0]
                )

    def test_swapped_merge_facts_fail(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        swapped = flat.replace(PR1308_MERGE_COMMIT, "TEMP")
        swapped = swapped.replace(PR1308_HEAD, PR1308_MERGE_COMMIT)
        swapped = swapped.replace("TEMP", PR1308_HEAD)
        self.assertNotEqual(swapped, flat)
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=swapped))
        self.assertTrue(misses, "swapping the merge commit and head changed nothing")
        self.assertTrue(
            any("omits PR #1308's merge" in miss for miss in misses), misses
        )

    def test_a_failed_ci_run_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "reads `success`", "reads `failure`"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits CI on the merge commit", misses[0])

    def test_a_read_job_list_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "its job list was not read", "its job list was read"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_age(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the unread job list", misses[0])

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
                misses = check_hold_digest_age(
                    proposal_fixture(criterion_bullet=criterion)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

    def test_line_wrapping_does_not_matter(self) -> None:
        for bullet in (FORGE_BULLET, CRITERION_BULLET):
            with self.subTest(bullet=bullet[:34]):
                line, rest = bullet.split("\n      ", 1)
                before, last_word = line.rsplit(" ", 1)
                rewrapped = f"{before}\n      {last_word} {rest}"
                self.assertNotEqual(rewrapped, bullet)
                self.assertEqual(" ".join(rewrapped.split()), " ".join(bullet.split()))
        self.assertEqual(
            check_hold_digest_age(
                proposal_fixture(
                    forge_bullet=self.flattened(FORGE_BULLET),
                    criterion_bullet=rewrapped,
                )
            ),
            [],
        )

    def test_forge_re_read_before_the_1138z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{FORGE_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{CRITERION_BULLET}"
        )
        misses = check_hold_digest_age(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 12:28Z forge re-read precedes the "
                    "2026-12-21 11:38Z bullet"
                )
            ],
        )

    def test_criterion_re_check_before_the_1139z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{CRITERION_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{FORGE_BULLET}"
        )
        misses = check_hold_digest_age(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 12:31Z criterion-4 re-check precedes "
                    "the 2026-12-21 11:39Z bullet"
                )
            ],
        )

    def test_without_the_21_02z_bullet_the_heads_cannot_be_checked(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("(2026-12-20)", "(2026-12-19)")
        )
        self.assertEqual(
            check_hold_digest_age(bad),
            [
                (
                    "Section 7 item 24 has no 2026-12-20 21:02Z criterion-4 bullet "
                    "to check the harness heads against"
                )
            ],
        )

    def test_a_harness_head_any_observation_does_not_name_fails(self) -> None:
        for field, observation in (
            ("prior_bullets", PRIOR_BULLETS),
            ("criterion_bullet", CRITERION_BULLET),
        ):
            for first, second, fact in (
                ("408929052ca2", "000000000000", "the Sky130 harness head"),
                ("2ef5a86964b4", "111111111111", "the SG13 harness head"),
            ):
                with self.subTest(field=field, first=first):
                    changed = observation.replace(first, second, 1)
                    self.assertNotEqual(changed, observation)
                    misses = check_hold_digest_age(proposal_fixture(**{field: changed}))
                    self.assertTrue(misses, "each commit must identify its own read")
                    self.assertTrue(
                        any(f"omits {fact}" in miss for miss in misses), misses
                    )

    def test_swapping_harness_commits_between_repositories_fails(self) -> None:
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
                    misses = check_hold_digest_age(proposal_fixture(**{field: swapped}))
                    self.assertTrue(
                        misses, "each commit must identify its repository and branch"
                    )

    def test_bullets_in_another_item_do_not_count(self) -> None:
        misses = check_hold_digest_age(proposal_fixture(new_bullets_in_item=23))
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
        misses = check_hold_digest_age(fixture)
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
        misses = check_hold_digest_age(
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
            check_hold_digest_age(
                proposal_fixture(criterion_bullet=CRITERION_BULLET + later)
            ),
            [],
        )

    def test_later_readings_cannot_replace_the_noon_observations(self) -> None:
        later = NEW_BULLETS.replace("12:28Z to 12:32Z", "15:00Z").replace(
            "12:31Z to 12:32Z", "15:00Z"
        )
        misses = check_hold_digest_age(proposal_fixture().replace(NEW_BULLETS, later))
        self.assertEqual(len(misses), 2, misses)

    def test_redating_either_predecessor_fails(self) -> None:
        for heading in ("Forge re-read", "Criterion-4 live re-check"):
            with self.subTest(heading=heading):
                prior = PRIOR_BULLETS.replace(
                    f"{heading} (2026-12-21, 11:", f"{heading} (2026-12-19, 11:"
                )
                self.assertNotEqual(prior, PRIOR_BULLETS)
                misses = check_hold_digest_age(proposal_fixture(prior_bullets=prior))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("2026-12-21 11:", misses[0])

    def test_two_forge_re_reads_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_age(
            proposal_fixture(forge_bullet=FORGE_BULLET + FORGE_BULLET)
        )
        self.assertEqual(
            misses, [f"Section 7 item 24 has 2 forge re-reads dated {FORGE_READ}"]
        )

    def test_two_criterion_re_checks_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_age(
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
    def test_the_real_proposal_records_the_2026_12_21_1228z_reads(self) -> None:
        misses = check_hold_digest_age(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
