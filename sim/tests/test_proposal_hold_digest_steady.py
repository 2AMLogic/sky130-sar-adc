"""Guard Section 7 item 24's 2026-12-21 13:25Z forge re-read (issue #121).

PR #1309 merged at 13:22:38Z. It landed the 12:28Z to 12:32Z observations
and the guard that pins them, and it changed nothing else.

Hold digest #94 was not rewritten between that read and this one: its edit
history still ends at the 12:13:29Z revision, whose body the 12:28Z forge
bullet records. The forge entry says so, confirms that bullet rather than
correcting it, and may not present a later rewrite, a later "Last updated"
stamp or the 28d aggregate as the digest's current reading. The rest of the
forge did not move and the entry records it. The criterion-4 entry records
that all thirteen Chipalooza pages match §2.2.8's fetch table on two passes
and gives the four harness branch heads. Each entry follows its 12:28Z and
12:31Z predecessor and permits later readings on the same day.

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
FORGE_READ = "2026-12-21, 13:25Z to 13:29Z"
CRITERION_READ = "2026-12-21, 13:27Z to 13:29Z"
FORGE_SHORT = "13:25Z"
CRITERION_SHORT = "13:27Z"
PR1309_MERGED_AT = "2026-12-21T13:22:38Z"
PR1309_MERGE_COMMIT = "225d75d7"
PR1309_HEAD = "f7eeebbc"
CI_RUN = "50810179546"
DIGEST_UPDATED_AT = "2026-12-21T12:13:29Z"
PRIOR_REVISION_EDITED_AT = "2026-12-21T10:34:00Z"
CONFLICT_SINCE = "2026-12-21T10:33:59Z"
AGGREGATE_STEM = "Merge-risk holds: 2 open PR(s) — "
NEW_AGGREGATE = (
    AGGREGATE_STEM
    + "2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor, oldest 29d"
)
OLD_AGGREGATE = (
    AGGREGATE_STEM
    + "2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor, oldest 28d"
)
HELD_ROW = '"CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor"'
NOT_REWRITTEN = (
    "Hold digest #94 was not rewritten between the read the 12:28Z to 12:32Z "
    "forge bullet records and this one"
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
PRIOR_FORGE_HEADING = "- **Forge re-read (2026-12-21, 12:28Z to 12:32Z).**"
PRIOR_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-21, 12:31Z to 12:32Z) and why no §4 "
    "verdict moves.**"
)
EARLIER_CRITERION_HEADING = (
    "- **Criterion-4 live re-check (2026-12-20) and why no §4 verdict moves.**"
)
AFFIRMATIVE_VERB = r"(?<!\bno longer )(?<!\bnever )\b"
QUOTING_VERB = AFFIRMATIVE_VERB + r"(?:reads|carries|shows|adds|contains) "
STALE_AGGREGATE_RE = re.compile(
    QUOTING_VERB + rf'"(?:{re.escape(OLD_AGGREGATE)}|oldest 28d)"',
    re.IGNORECASE,
)
LATER_REWRITE_RE = re.compile(
    rf"was rewritten at (?!(?:{re.escape(DIGEST_UPDATED_AT)}|"
    rf"{re.escape(PRIOR_REVISION_EDITED_AT)})\b)\S+"
    r"|a later revision edited at \S+"
    rf'|"Last updated: (?!{re.escape(DIGEST_UPDATED_AT)}")',
    re.IGNORECASE,
)
QUALIFIED_SECOND_PASS_RE = re.compile(
    r"reads the same(?:\.\S|,? (?:except|but|other than|aside from|save for)\b)",
    re.IGNORECASE,
)

FORGE_FACTS = (
    ("when the forge was read", "Read live between 13:25:59Z and 13:29:47Z."),
    (
        "PR #1309's merge",
        (
            f"PR #1309 merged at {PR1309_MERGED_AT} (merge commit "
            f"`{PR1309_MERGE_COMMIT}`) at head `{PR1309_HEAD}`"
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
        "`sim/tests/test_proposal_hold_digest_age.py`",
    ),
    (
        "what the merge left unchanged",
        "No record, decision record or spec row changed",
    ),
    ("DR-007's status", "`DR-007`'s Status line is still `proposed`"),
    (
        "CI on the merge commit",
        f"CI run {CI_RUN} (`CI`, push) on `{PR1309_MERGE_COMMIT}` reads `success`",
    ),
    ("the unread job list", "its job list was not read"),
    ("why the job list is unread", "the jobs endpoint returned HTTP 401 twice"),
    ("the digest not rewritten", NOT_REWRITTEN),
    (
        "the latest digest revision",
        f"Its edit history ends at the body last updated {DIGEST_UPDATED_AT},",
    ),
    ("no later revision", "and no later revision"),
    (
        "the preceding digest revision",
        f"the revision before it is the {PRIOR_REVISION_EDITED_AT} edit",
    ),
    ("the digest's last-updated time", f'"Last updated: {DIGEST_UPDATED_AT}"'),
    ("the digest's aggregate", f'its aggregate reads "{NEW_AGGREGATE}"'),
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
    ("the earlier bullet stands", "that bullet is confirmed rather than corrected"),
    ("#103's status", "#103 is open and `loom:blocked`"),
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
        "No issue or pull request was opened after 12:32Z other than PR #1309",
    ),
)

CRITERION_FACTS = (
    ("the number of pages fetched", "All thirteen Chipalooza pages were fetched"),
    ("the fetch source", "from `https://opencircuitdesign.com/chipalooza/`"),
    ("when the pages were first fetched", "between 13:27:25Z and 13:27:26Z"),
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
    (
        "the second pass",
        (
            "A second pass between 13:29:40Z and 13:29:41Z, for status, byte count, "
            "SHA-256 prefix and `Last-Modified`, reads the same."
        ),
    ),
    ("the sitemap", "`sitemap.xml` returns 404"),
    ("the linked pages", "link no `.html` page outside the thirteen"),
    ("when the harness was read", "`git ls-remote` at 13:27:41Z gives"),
    (
        "what the harness still does not publish",
        "still publishes no slot wrapper, pad map or `config.txt`",
    ),
    ("the §4 verdicts", "§2.2.8 stands, no §4 verdict moves,"),
    ("the spec rows", "no spec row is relaxed,"),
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


def check_hold_digest_steady(proposal_text: str) -> list[str]:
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
    forge_label = f"Section 7 item 24's {READ_ON} {FORGE_SHORT} forge re-read"
    criterion_label = (
        f"Section 7 item 24's {READ_ON} {CRITERION_SHORT} criterion-4 re-check"
    )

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
                misses.append(f"{forge_label} omits {fact}: expected {phrase!r}")
        if LATER_REWRITE_RE.search(forge[0]):
            misses.append(
                f"{forge_label} presents a hold-digest rewrite its edit history "
                "does not show"
            )
        if STALE_AGGREGATE_RE.search(forge[0]):
            misses.append(
                f"{forge_label} presents the 28d aggregate as the digest's current "
                "reading"
            )
        if not prior_forge:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 12:28Z forge predecessor"
            )
        elif bullets.index(forge[0]) < prior_forge[0]:
            misses.append(f"{forge_label} precedes the 2026-12-21 12:28Z bullet")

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
                misses.append(f"{criterion_label} omits {fact}: expected {phrase!r}")
        if QUALIFIED_SECOND_PASS_RE.search(criterion[0]):
            misses.append(f"{criterion_label} qualifies its second pass")
        if not prior_criterion:
            misses.append(
                "Section 7 item 24 has no 2026-12-21 12:31Z criterion-4 predecessor"
            )
        elif bullets.index(criterion[0]) < prior_criterion[0]:
            misses.append(f"{criterion_label} precedes the 2026-12-21 12:31Z bullet")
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
                ("2026-12-21 12:31Z criterion-4 re-check", bullets[prior_criterion[0]])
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
    "    - **Forge re-read (2026-12-21, 12:28Z to 12:32Z).** PR #1308 merged.\n"
    "      Hold digest #94 was rewritten at 2026-12-21T12:13:29Z.\n"
    "    - **Criterion-4 live re-check (2026-12-21, 12:31Z to 12:32Z) and why\n"
    "      no §4 verdict moves.** All thirteen Chipalooza pages were fetched\n"
    "      from `https://opencircuitdesign.com/chipalooza/`. `git ls-remote`\n"
    "      at 12:32:13Z gives `sky130_ocd_chipalooza` `main` `408929052ca2`;\n"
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
    f"- **Forge re-read ({FORGE_READ}).** Read live between 13:25:59Z and"
    " 13:29:47Z. One merge since the 12:28Z to 12:32Z forge bullet: PR #1309"
    f" merged at {PR1309_MERGED_AT} (merge commit `{PR1309_MERGE_COMMIT}`) at"
    f" head `{PR1309_HEAD}`. It changes this document and one new guard module"
    " under `sim/tests/`, and nothing else: the two bullets above and the guard"
    " that pins them, `sim/tests/test_proposal_hold_digest_age.py`. No record,"
    " decision record or spec row changed, and `DR-007`'s Status line is still"
    f" `proposed`. CI run {CI_RUN} (`CI`, push) on `{PR1309_MERGE_COMMIT}` reads"
    " `success`; its job list was not read, because the jobs endpoint returned"
    " HTTP 401 twice while `gh run list` at 13:26:00Z succeeded. Hold digest #94"
    " was not rewritten between the read the 12:28Z to 12:32Z forge bullet"
    " records and this one. Its edit history ends at the body last updated"
    f" {DIGEST_UPDATED_AT}, the revision that bullet describes, and no later"
    " revision; the revision before it is the"
    f" {PRIOR_REVISION_EDITED_AT} edit the 11:38Z to 11:42Z forge bullet names."
    " The body reads"
    f' "Last updated: {DIGEST_UPDATED_AT}"; its aggregate reads'
    f' "{NEW_AGGREGATE}"; and its table of held pull requests still lists #1049'
    f" and #1121, each {HELD_ROW}, on base"
    ' "DIRTY (conflicts with base)", and both `champion:conflict-since` markers'
    f' still read `TS={CONFLICT_SINCE}`. Only its "Aged bare sequencing'
    ' holds" table lists none. So that bullet is confirmed rather than'
    " corrected. Everything else reads as it leaves it. #103 is open and"
    " `loom:blocked`, its park record on #729 still dated 2026-12-14T17:38:37Z"
    " and the 06:17:32Z lease release still its latest comment; #729, #734,"
    " #785 and #743 are open and `loom:blocked`; #784 is open with"
    " `loom:issue`; PR #788 is `CONFLICTING` at `b179ecb5`; PR #798 is"
    " `MERGEABLE` at `1b67eade` with `loom:pr`, on base `feature/issue-784`."
    " #1036, #1049 and #1121 are open at unchanged heads (`51de0d87`,"
    " `b49e0d5c`, `e4df91eb`), each `CONFLICTING`; those three and PR #788 each"
    " returned `UNKNOWN` on a first read and `CONFLICTING` on a second."
    " `layout/requirements.txt` still pins `klayout-tools==0.6.0`. No issue or"
    " pull request was opened after 12:32Z other than PR #1309."
)
CRITERION_BULLET = wrapped(
    f"- **Criterion-4 live re-check ({CRITERION_READ}) and why no §4 verdict"
    " moves.** All thirteen Chipalooza pages were fetched from"
    " `https://opencircuitdesign.com/chipalooza/` between 13:27:25Z and"
    " 13:27:26Z and match"
    " §2.2.8's fetch table in status, byte count, SHA-256 prefix and"
    " `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026"
    " 02:26:14 GMT); the eight full digests match too. A second pass between"
    " 13:29:40Z and 13:29:41Z, for status, byte count, SHA-256 prefix and"
    " `Last-Modified`, reads the same. `sitemap.xml` returns"
    " 404, and `index.html` and `challenge-4.html` link no `.html` page outside"
    " the thirteen. `git ls-remote` at 13:27:41Z gives `sky130_ocd_chipalooza`"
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


class TestHoldDigestSteady(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_hold_digest_steady(proposal_fixture()), [])

    def test_missing_item_24_fails(self) -> None:
        bare = "## 7. Open items\n\n23. **One item.**\n"
        self.assertEqual(
            check_hold_digest_steady(bare), ["proposal is missing Section 7 item 24"]
        )

    def test_missing_forge_re_read_fails(self) -> None:
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=""))
        self.assertEqual(
            misses,
            [f"Section 7 item 24 has no forge re-read dated {FORGE_READ}"],
        )

    def test_missing_criterion_re_check_fails(self) -> None:
        misses = check_hold_digest_steady(proposal_fixture(criterion_bullet=""))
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
                misses = check_hold_digest_steady(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_criterion_re_check_must_carry_every_fact(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for fact, phrase in CRITERION_FACTS:
            with self.subTest(fact=fact):
                self.assertIn(phrase, flat)
                bad = proposal_fixture(criterion_bullet=flat.replace(phrase, "etc."))
                misses = check_hold_digest_steady(bad)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])
                self.assertIn(repr(phrase), misses[0])

    def test_a_different_hold_digest_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for number in ("95", "#94a"):
            with self.subTest(number=number):
                forge = flat.replace("Hold digest #94", f"Hold digest {number}")
                self.assertNotEqual(forge, flat)
                misses = check_hold_digest_steady(proposal_fixture(forge_bullet=forge))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits the digest not rewritten", misses[0])

    def test_a_rewrite_after_the_noon_read_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for stamp in ("2026-12-21T13:20:00Z", "2026-12-21T12:13:30Z"):
            with self.subTest(stamp=stamp):
                rewritten = flat.replace(
                    NOT_REWRITTEN, f"Hold digest #94 was rewritten at {stamp}"
                )
                self.assertNotEqual(rewritten, flat)
                misses = check_hold_digest_steady(
                    proposal_fixture(forge_bullet=rewritten)
                )
                self.assertEqual(len(misses), 2, misses)
                self.assertIn("omits the digest not rewritten", misses[0])
                self.assertIn(
                    "presents a hold-digest rewrite its edit history does not show",
                    misses[1],
                )

    def test_revision_dates_must_match_their_roles(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for original, replacement in (
            (
                "ends at the body last updated 2026-12-21T12:13:29Z",
                "ends at the body last updated 2026-12-21T13:20:00Z",
            ),
            (
                "the revision before it is the 2026-12-21T10:34:00Z edit",
                "the revision before it is the 2026-12-21T11:34:00Z edit",
            ),
        ):
            with self.subTest(original=original):
                self.assertIn(original, flat)
                forge = flat.replace(original, replacement)
                self.assertTrue(
                    check_hold_digest_steady(proposal_fixture(forge_bullet=forge))
                )

    def test_known_rewrites_stated_as_history_pass(self) -> None:
        for stamp in (DIGEST_UPDATED_AT, PRIOR_REVISION_EDITED_AT):
            with self.subTest(stamp=stamp):
                forge = (
                    FORGE_BULLET
                    + f"      The digest was rewritten at {stamp}, before both reads.\n"
                )
                self.assertEqual(
                    check_hold_digest_steady(proposal_fixture(forge_bullet=forge)), []
                )

    def test_a_negated_rewrite_claim_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for claim in (
            "was not rewritten at 2026-12-21T13:20:00Z",
            "was never rewritten after 2026-12-21T12:13:29Z",
            "shows no later revision edited at any time",
        ):
            with self.subTest(claim=claim):
                amended = flat.replace(
                    "So that bullet is confirmed",
                    f"The digest {claim}. So that bullet is confirmed",
                )
                self.assertNotEqual(amended, flat)
                self.assertEqual(
                    check_hold_digest_steady(proposal_fixture(forge_bullet=amended)), []
                )

    def test_a_later_revision_claim_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        stale = flat.replace(
            "So that bullet is confirmed",
            "Its edit history shows a later revision edited at 2026-12-21T13:10:00Z. "
            "So that bullet is confirmed",
        )
        self.assertNotEqual(stale, flat)
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=stale))
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 13:25Z forge re-read presents a "
                    "hold-digest rewrite its edit history does not show"
                )
            ],
        )

    def test_a_later_last_updated_stamp_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for stamp in ("2026-12-21T13:11:11Z", "2026-12-21T10:33:59Z"):
            with self.subTest(stamp=stamp):
                stale = flat.replace(
                    f'"Last updated: {DIGEST_UPDATED_AT}"', f'"Last updated: {stamp}"'
                )
                self.assertNotEqual(stale, flat)
                misses = check_hold_digest_steady(proposal_fixture(forge_bullet=stale))
                self.assertEqual(len(misses), 2, misses)
                self.assertIn("omits the digest's last-updated time", misses[0])
                self.assertIn("presents a hold-digest rewrite", misses[1])

    def test_a_different_aggregate_age_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for age in ("oldest 30d", "oldest 0d"):
            with self.subTest(age=age):
                changed = flat.replace(f'"{NEW_AGGREGATE}"', f'"{AGGREGATE_STEM}{age}"')
                self.assertNotEqual(changed, flat)
                misses = check_hold_digest_steady(
                    proposal_fixture(forge_bullet=changed)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits the digest's aggregate", misses[0])

    def test_the_28d_aggregate_as_the_current_reading_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        replaced = flat.replace(f'"{NEW_AGGREGATE}"', f'"{OLD_AGGREGATE}"')
        self.assertNotEqual(replaced, flat)
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=replaced))
        self.assertEqual(len(misses), 2, misses)
        self.assertIn(
            "presents the 28d aggregate as the digest's current reading", misses[1]
        )

    def test_a_stale_aggregate_sentence_beside_the_new_one_fails(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for verb, value in (
            ("reads", "oldest 28d"),
            ("carries", OLD_AGGREGATE),
            ("shows", OLD_AGGREGATE),
            ("contains", OLD_AGGREGATE),
            ("adds", "oldest 28d"),
        ):
            with self.subTest(verb=verb, value=value):
                stale = flat.replace(
                    "So that bullet is confirmed",
                    f'The body {verb} "{value}". So that bullet is confirmed',
                )
                self.assertNotEqual(stale, flat)
                misses = check_hold_digest_steady(proposal_fixture(forge_bullet=stale))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("presents the 28d aggregate", misses[0])

    def test_the_past_tense_reading_of_the_28d_aggregate_passes(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for clause in (
            f'The 2026-12-21T10:33:59Z body read "{OLD_AGGREGATE}".',
            f'no longer reads "{OLD_AGGREGATE}"',
            'never shows "oldest 28d"',
        ):
            with self.subTest(clause=clause[:40]):
                amended = flat.replace(
                    "So that bullet is confirmed",
                    f"{clause} So that bullet is confirmed",
                )
                self.assertNotEqual(amended, flat)
                self.assertEqual(
                    check_hold_digest_steady(proposal_fixture(forge_bullet=amended)), []
                )

    def test_the_digest_must_say_what_was_not_rewritten(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for replacement in (
            NOT_REWRITTEN.replace("Hold digest #94", "Hold digest #95"),
            NOT_REWRITTEN.replace("12:28Z to 12:32Z", "11:38Z to 11:42Z"),
            "The hold digest did not change",
        ):
            with self.subTest(replacement=replacement[:48]):
                wrong = flat.replace(NOT_REWRITTEN, replacement)
                self.assertNotEqual(wrong, flat)
                misses = check_hold_digest_steady(proposal_fixture(forge_bullet=wrong))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits the digest not rewritten", misses[0])

    def test_swapped_merge_facts_fail(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        swapped = flat.replace(PR1309_MERGE_COMMIT, "TEMP")
        swapped = swapped.replace(PR1309_HEAD, PR1309_MERGE_COMMIT)
        swapped = swapped.replace("TEMP", PR1309_HEAD)
        self.assertNotEqual(swapped, flat)
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=swapped))
        self.assertTrue(misses, "swapping the merge commit and head changed nothing")
        self.assertTrue(
            any("omits PR #1309's merge" in miss for miss in misses), misses
        )
        self.assertTrue(
            any("omits CI on the merge commit" in miss for miss in misses), misses
        )

    def test_another_pull_requests_merge_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        for original, replacement in (
            ("PR #1309 merged at", "PR #1308 merged at"),
            (PR1309_MERGED_AT, "2026-12-21T12:25:37Z"),
        ):
            with self.subTest(replacement=replacement):
                wrong = flat.replace(original, replacement)
                self.assertNotEqual(wrong, flat)
                misses = check_hold_digest_steady(proposal_fixture(forge_bullet=wrong))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits PR #1309's merge", misses[0])

    def test_a_failed_ci_run_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "reads `success`", "reads `failure`"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits CI on the merge commit", misses[0])

    def test_a_read_job_list_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "its job list was not read", "its job list was read"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits the unread job list", misses[0])

    def test_a_single_401_is_not_what_was_read(self) -> None:
        flat = self.flattened(FORGE_BULLET).replace(
            "returned HTTP 401 twice", "returned HTTP 401 once"
        )
        self.assertNotEqual(flat, self.flattened(FORGE_BULLET))
        misses = check_hold_digest_steady(proposal_fixture(forge_bullet=flat))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits why the job list is unread", misses[0])

    def test_the_confirmation_must_name_its_bullet(self) -> None:
        flat = self.flattened(FORGE_BULLET)
        self.assertIn("So that bullet is confirmed rather than corrected", flat)
        for original, fact in (
            (
                "that bullet is confirmed rather than corrected",
                "the earlier bullet stands",
            ),
            ("and no later revision", "no later revision"),
        ):
            with self.subTest(fact=fact):
                misses = check_hold_digest_steady(
                    proposal_fixture(forge_bullet=flat.replace(original, ""))
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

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
                misses = check_hold_digest_steady(
                    proposal_fixture(criterion_bullet=criterion)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"omits {fact}", misses[0])

    def test_a_differing_second_pass_fails(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for replacement in ("reads differently", "was not made", "reads another"):
            with self.subTest(replacement=replacement):
                wrong = flat.replace("reads the same", replacement)
                self.assertNotEqual(wrong, flat)
                misses = check_hold_digest_steady(
                    proposal_fixture(criterion_bullet=wrong)
                )
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("omits the second pass", misses[0])

    def test_a_qualified_second_pass_fails(self) -> None:
        flat = self.flattened(CRITERION_BULLET)
        for ending in (
            " except `faq.html`.",
            " but one.",
            " other than two.",
            " aside from one page.",
            ", except for rules-4.html.",
            ", but the byte count changed.",
            " (with one difference).",
            "... with one difference.",
        ):
            with self.subTest(ending=ending):
                qualified = flat.replace("reads the same.", f"reads the same{ending}")
                self.assertNotEqual(qualified, flat)
                misses = check_hold_digest_steady(
                    proposal_fixture(criterion_bullet=qualified)
                )
                self.assertTrue(any("second pass" in miss for miss in misses), misses)

    def test_an_added_exception_contradicts_the_second_pass(self) -> None:
        criterion = (
            CRITERION_BULLET + "      It reads the same, except for rules-4.html.\n"
        )
        misses = check_hold_digest_steady(proposal_fixture(criterion_bullet=criterion))
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("qualifies its second pass", misses[0])

    def test_reversing_signoff_status_fails(self) -> None:
        forge = self.flattened(FORGE_BULLET)
        for wrong_status in ("closed and `loom:blocked`", "open and unblocked"):
            with self.subTest(wrong_status=wrong_status):
                changed = forge.replace(
                    "#103 is open and `loom:blocked`", f"#103 is {wrong_status}"
                )
                self.assertNotEqual(changed, forge)
                self.assertTrue(
                    check_hold_digest_steady(proposal_fixture(forge_bullet=changed))
                )

        criterion = self.flattened(CRITERION_BULLET)
        for original, replacement in (
            ("stands, no §4 verdict moves", "stands, a §4 verdict moves"),
            ("no spec row is relaxed", "a spec row is relaxed"),
        ):
            with self.subTest(replacement=replacement):
                changed = criterion.replace(original, replacement)
                self.assertNotEqual(changed, criterion)
                self.assertTrue(
                    check_hold_digest_steady(proposal_fixture(criterion_bullet=changed))
                )

    def test_line_wrapping_does_not_matter(self) -> None:
        for bullet in (FORGE_BULLET, CRITERION_BULLET):
            with self.subTest(bullet=bullet[:34]):
                line, rest = bullet.split("\n      ", 1)
                before, last_word = line.rsplit(" ", 1)
                rewrapped = f"{before}\n      {last_word} {rest}"
                self.assertNotEqual(rewrapped, bullet)
                self.assertEqual(" ".join(rewrapped.split()), " ".join(bullet.split()))
        self.assertEqual(
            check_hold_digest_steady(
                proposal_fixture(
                    forge_bullet=self.flattened(FORGE_BULLET),
                    criterion_bullet=rewrapped,
                )
            ),
            [],
        )

    def test_forge_re_read_before_the_1228z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{FORGE_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{CRITERION_BULLET}"
        )
        misses = check_hold_digest_steady(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 13:25Z forge re-read precedes the "
                    "2026-12-21 12:28Z bullet"
                )
            ],
        )

    def test_criterion_re_check_before_the_1231z_bullet_fails(self) -> None:
        moved = (
            "## 7. Open items\n\n24. **Milestones.**\n\n"
            f"{CRITERION_BULLET}"
            f"{PRIOR_BULLETS}"
            f"{FORGE_BULLET}"
        )
        misses = check_hold_digest_steady(moved)
        self.assertEqual(
            misses,
            [
                (
                    "Section 7 item 24's 2026-12-21 13:27Z criterion-4 re-check precedes "
                    "the 2026-12-21 12:31Z bullet"
                )
            ],
        )

    def test_without_the_21_02z_bullet_the_heads_cannot_be_checked(self) -> None:
        bad = proposal_fixture(
            prior_bullets=PRIOR_BULLETS.replace("(2026-12-20)", "(2026-12-19)")
        )
        self.assertEqual(
            check_hold_digest_steady(bad),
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
                    misses = check_hold_digest_steady(
                        proposal_fixture(**{field: changed})
                    )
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
                    misses = check_hold_digest_steady(
                        proposal_fixture(**{field: swapped})
                    )
                    self.assertTrue(
                        misses, "each commit must identify its repository and branch"
                    )

    def test_bullets_in_another_item_do_not_count(self) -> None:
        misses = check_hold_digest_steady(proposal_fixture(new_bullets_in_item=23))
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
        misses = check_hold_digest_steady(fixture)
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
        misses = check_hold_digest_steady(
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
            check_hold_digest_steady(
                proposal_fixture(criterion_bullet=CRITERION_BULLET + later)
            ),
            [],
        )

    def test_later_readings_cannot_replace_the_1325z_observations(self) -> None:
        later = NEW_BULLETS.replace("13:25Z to 13:29Z", "15:00Z").replace(
            "13:27Z to 13:29Z", "15:00Z"
        )
        misses = check_hold_digest_steady(
            proposal_fixture().replace(NEW_BULLETS, later)
        )
        self.assertEqual(len(misses), 2, misses)

    def test_redating_either_predecessor_fails(self) -> None:
        for heading in ("Forge re-read", "Criterion-4 live re-check"):
            with self.subTest(heading=heading):
                prior = PRIOR_BULLETS.replace(
                    f"{heading} (2026-12-21, 12:", f"{heading} (2026-12-19, 12:"
                )
                self.assertNotEqual(prior, PRIOR_BULLETS)
                misses = check_hold_digest_steady(proposal_fixture(prior_bullets=prior))
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("2026-12-21 12:", misses[0])

    def test_two_forge_re_reads_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_steady(
            proposal_fixture(forge_bullet=FORGE_BULLET + FORGE_BULLET)
        )
        self.assertEqual(
            misses, [f"Section 7 item 24 has 2 forge re-reads dated {FORGE_READ}"]
        )

    def test_two_criterion_re_checks_in_the_same_window_fail(self) -> None:
        misses = check_hold_digest_steady(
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
    def test_the_real_proposal_records_the_2026_12_21_1325z_reads(self) -> None:
        misses = check_hold_digest_steady(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
