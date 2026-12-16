"""Guard the proposal's record of the 2026-12-16 Chipalooza republish (issue #121).

Section 2.2.7 of ``docs/chipalooza/challenge-4-proposal.md`` pinned thirteen
Chipalooza pages as fetched on 2026-12-06. Subsequent checks through
2026-12-14 matched that reading. The 2026-12-16 fetch recorded changes on
eight pages, including the first observed change to ``rules-4.html``.
What moved is the review list: the schematic design review is now the week of
January 4, 2027, the layout design review the week of February 8, 2027 and
the final design review the week of March 8, 2027. The resource list, the
one-to-three dedicated-pin ceiling and every other figure the earlier passes
graded from the rules page are unchanged on it. Section 2.2.8 records the
fetch, and the dated readings in Section 2.2.1 and Section 2.2.5 are left as
written with a pointer to it.

No check in the frozen citation gate (``docs/citation-gate.md``) reads a
Chipalooza page or a review date, so nothing would fail if a later pass
restated the old weeks as current or let the three tables drift apart.
This module guards, offline:

1. Section 2.2.8's fetch table carries the thirteen pages with the bytes,
   digest prefixes and ``Last-Modified`` values read on 2026-12-16, and each
   republished page's full digest is stated beside it.
2. Section 2.2.8's changed-page table agrees with Section 2.2.7's table on
   what was recorded before and with its own fetch table on what was fetched,
   and lists exactly the pages whose ``Last-Modified`` moved.
3. Sections 2.2.5 and 2.2.8 each give the twelve milestones and their dates
   as recorded on 2026-12-03 and 2026-12-16 respectively.
4. Section 2.2.8's review table pairs each historical week with the one on
   the republished page. The table and the front matter's 2026-12-16 update
   name the three moved weeks, and Section 2.2.8 quotes the schedule page's
   own statement of the change in full.
5. The earlier readings are superseded and not edited: Section 2.2.1's
   Schedule row and Section 2.2.5's milestone table still carry the earlier
   dates, each with exactly one dated pointer to Section 2.2.8. Section 7
   item 7 carries a 2026-12-16 re-check, item 11 a 2026-12-16 schedule note
   and item 24 a 2026-12-16 criterion-4 re-check, each stating what it read.
6. Section 2.2.8 states no forge label. Check 27 of the citation gate allows
   exactly one copy of a live label, in Section 7.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"

READ_ON = "2026-12-16"
REPUBLISHED = "Wed, 16 Dec 2026 02:26:14"
RECORDED_THROUGH = "2026-12-14"
SUBSECTION = "2.2.8"
POINTER = f"**Update ({READ_ON}, §{SUBSECTION})"

# page -> (bytes, sha256 prefix, server Last-Modified) as fetched on READ_ON
FETCHED = {
    "rules-4.html": ("13 701", "92e04951", REPUBLISHED),
    "challenge-4.html": ("4 818", "1b214033", REPUBLISHED),
    "get-involved.html": ("4 210", "67caf18b", REPUBLISHED),
    "index.html": ("8 243", "0636e0ff", REPUBLISHED),
    "schedule-4.html": ("3 445", "62275fc7", REPUBLISHED),
    "faq.html": ("15 787", "296a19f4", "Sun, 23 Aug 2026 22:09:26"),
    "challenge-2.html": ("4 698", "5d3dcfcd", "Mon, 09 Nov 2026 18:11:30"),
    "challenge-1.html": ("10 276", "446b6f10", "Mon, 09 Nov 2026 18:13:28"),
    "challenge-3.html": ("5 138", "e02607cc", REPUBLISHED),
    "challenge-5.html": ("1 547", "a9ca222e", REPUBLISHED),
    "challenge-6.html": ("1 439", "f42c2eba", "Mon, 09 Nov 2026 18:14:22"),
    "rules-2.html": ("9 276", "045fedd5", "Sun, 23 Aug 2026 21:44:38"),
    "leaderboard-4.html": ("11 453", "f743cd55", REPUBLISHED),
}
FULL_DIGESTS = {
    "rules-4.html": "92e049516e7f40ad8c8819d9a36fe114056622e18ad259f09750faac4039f0f2",
    "challenge-4.html": "1b214033dfcbbb061b914e29fb81d11701f2ecdcb1e56fb375c577d2d0bedba2",
    "get-involved.html": "67caf18bccf355a014acd5a832fb9ad36795bbed58110d0cf12f07928f2c5404",
    "index.html": "0636e0ff95b43b6bb752f58755a7478cb484564cc2be11a2e89d8c616b1f6833",
    "schedule-4.html": "62275fc7452d4aac874f5604063cd47ae7d0c854c5c453cf474e035000ba805b",
    "challenge-3.html": "e02607cc09a3dfeadca82fd486b8306b654b4717fb555598e083863db2278560",
    "challenge-5.html": "a9ca222ef9099668c576ca1b81860c3e9cd03548125b511865ef9610b3dfc3ac",
    "leaderboard-4.html": "f743cd55de50333510240b768572dd219ef0bac34a6a0375fceec24da25361bd",
}
MILESTONES = [
    ("Nov 9, 2026", "Challenge launches"),
    ("Nov 9–23, 2026", "Write proposals"),
    ("Nov 23, 2026", "Proposals due"),
    ("Week of Nov 23, 2026", "Proposal review"),
    ("Nov 23, 2026–Jan 4, 2027", "Schematic design & pre-layout verification"),
    ("Week of Jan 4, 2027", "Schematic design review"),
    ("Jan 4–Feb 8, 2027", "Layout & post-layout verification"),
    ("Week of Feb 8, 2027", "Layout design review; slot assignments"),
    ("Feb 8–Mar 8, 2027", "Slot integration"),
    ("Week of Mar 8, 2027", "Final design review"),
    ("Mar 8–May 19, 2027", "Chip top-level integration"),
    ("May 19, 2027", "Chip Foundry tapeout"),
]
# Seven milestones had different dates on the 2026-12-03 schedule.
EARLIER_DATES = {
    "Schematic design & pre-layout verification": "Nov 23–Dec 28, 2026",
    "Schematic design review": "Week of Dec 28, 2026",
    "Layout & post-layout verification": "Dec 28, 2026–Feb 1, 2027",
    "Layout design review; slot assignments": "Week of Feb 1, 2027",
    "Slot integration": "Feb 1–22, 2027",
    "Final design review": "Week of Feb 22, 2027",
    "Chip top-level integration": "Feb 22–May 19, 2027",
}
EARLIER_MILESTONES = [
    (EARLIER_DATES.get(milestone, dates), milestone) for dates, milestone in MILESTONES
]
REVIEWS = {
    "Proposal review": ("week of November 23", "week of November 23"),
    "Schematic design and pre-layout simulation review": (
        "week of 2026-12-28",
        "week of Jan. 4, 2027",
    ),
    "Layout design and post-layout simulation review": (
        "week of 2027-02-01",
        "week of Feb. 8, 2027",
    ),
    "Final design review": ("week of 2027-02-22", "week of March 8, 2027"),
}
MOVED_WEEKS = ("January 4, 2027", "February 8, 2027", "March 8, 2027")
SCHEDULE_CHANGE_QUOTE = (
    "Schedule change (December 15, 2026): The schematic design review has "
    "moved from the week of December 28 to the week of January 4, 2027, to "
    "avoid the New Year's holiday. The layout design review is now the week of "
    "February 8, and the final design review is now the week of March 8. The "
    "tapeout date has not changed."
)
ITEM_NOTES = {
    "7": (f"**{READ_ON} re-check.**", ("13 701 bytes", "review list", "§2.2.8")),
    "11": (
        f"**Schedule notes for #836 ({READ_ON}, §{SUBSECTION}).**",
        ("February 8, 2027", "March 8, 2027", "one to three"),
    ),
    "24": (
        f"**Criterion-4 live re-check ({READ_ON}) and why no §4 verdict moves.**",
        ("13 701", "`92e04951`", f"§{SUBSECTION}"),
    ),
}

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
HEADING_RE = re.compile(r"^(#{2,3}) (\d+(?:\.\d+)*)\.?[ \t]", re.MULTILINE)
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)
LABEL_RE = re.compile(r"\bloom:[a-z][a-z0-9-]*")
FETCH_HEADER = [
    "Page",
    "Reached from",
    "HTTP",
    "Bytes",
    "SHA-256 prefix",
    "Server `Last-Modified` (GMT)",
]
CHANGED_HEADER = [
    "Page",
    f"As recorded through {RECORDED_THROUGH}",
    f"As fetched on {READ_ON}",
]
MILESTONE_HEADER = ["Dates", "Milestone, as published"]
REVIEW_HEADER = [
    "Review, as published",
    "This document had recorded",
    f"On the {READ_ON} page",
]


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )


def flatten(text: str) -> str:
    """Whitespace-collapsed text, with blockquote markers removed."""
    return " ".join(re.sub(r"(?m)^\s*>\s?", "", text).split())


def numbered_section(text: str, number: str) -> str:
    """The body of the ``##``/``###`` section numbered ``number``.

    The body runs from the heading to the next heading of the same or a
    higher level, so ``2.2.8`` stops at the next ``##`` or ``###`` heading
    and ``7`` at ``## 8``.
    """
    for match in HEADING_RE.finditer(text):
        if match.group(2) != number:
            continue
        rest = text[match.end() :]
        following = re.search(rf"^#{{2,{len(match.group(1))}}} \d", rest, re.MULTILINE)
        return rest[: following.start()] if following else rest
    return ""


def tables(section: str) -> list[list[list[str]]]:
    """Every pipe table of ``section`` as a list of rows of stripped cells."""
    found: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in section.splitlines():
        if not line.lstrip().startswith("|"):
            if current:
                found.append(current)
            current = []
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        current.append(cells)
    if current:
        found.append(current)
    return found


def table_with_header(section: str, header: list[str]) -> list[list[str]] | None:
    for table in tables(section):
        if table and table[0] == header:
            return table[1:]
    return None


def cell(text: str) -> str:
    match = re.fullmatch(r"`([^`]+)`", text)
    return match.group(1) if match else text


def page_table(section: str) -> dict[str, tuple[str, str, str, str]] | None:
    """``page -> (HTTP, bytes, prefix, Last-Modified)`` of a fetch table."""
    rows = table_with_header(section, FETCH_HEADER)
    if rows is None:
        return None
    return {cell(row[0]): (row[2], row[3], cell(row[4]), row[5]) for row in rows}


def section_7_items(text: str) -> dict[str, str]:
    """Section 7's items by number, each from its heading to the next one."""
    body = numbered_section(text, "7")
    headings = list(ITEM_HEADING_RE.finditer(body))
    items: dict[str, str] = {}
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        items.setdefault(heading.group(1), body[heading.start() : end])
    return items


def note_paragraph(body: str, marker: str) -> str:
    """The paragraph of ``body`` that opens with ``marker``, or ""."""
    start = body.find(marker)
    if start < 0:
        return ""
    rest = body[start + len(marker) :]
    following = re.search(r"\n[ \t]*\n[ \t]*\*\*", rest)
    return rest[: following.start()] if following else rest


def check_review_schedule(proposal_text: str) -> list[str]:
    visible = visible_text(proposal_text)
    misses: list[str] = []

    subsection = numbered_section(visible, SUBSECTION)
    if not subsection:
        return [f"proposal is missing Section {SUBSECTION}"]

    # 1. The fetch table.
    fetched = page_table(subsection)
    if fetched is None:
        misses.append(
            f"Section {SUBSECTION} has no thirteen-page fetch table with the "
            "columns Section 2.2.7 uses"
        )
    else:
        if set(fetched) != set(FETCHED):
            misses.append(
                f"Section {SUBSECTION}'s fetch table names {len(fetched)} pages; "
                f"missing {sorted(set(FETCHED) - set(fetched))}, unexpected "
                f"{sorted(set(fetched) - set(FETCHED))}"
            )
        for page, (size, prefix, modified) in FETCHED.items():
            row = fetched.get(page)
            if row is None:
                continue
            if row[0] != "200":
                misses.append(
                    f"Section {SUBSECTION}'s fetch table gives HTTP {row[0]} for "
                    f"`{page}`; the {READ_ON} fetch returned 200"
                )
            if (row[1], row[2], row[3]) != (size, prefix, modified):
                misses.append(
                    f"Section {SUBSECTION}'s fetch table gives {row[1]} bytes, "
                    f"`{row[2]}`, {row[3]} for `{page}`; the {READ_ON} fetch read "
                    f"{size} bytes, `{prefix}`, {modified}"
                )

    # 2. The changed-page table and the full digests.
    previous = page_table(numbered_section(visible, "2.2.7"))
    changed = table_with_header(subsection, CHANGED_HEADER)
    if changed is None:
        misses.append(
            f"Section {SUBSECTION} has no changed-page table headed "
            f'"{CHANGED_HEADER[1]}" / "{CHANGED_HEADER[2]}"'
        )
    elif previous is None or fetched is None:
        misses.append("Section 2.2.7 has no fetch table to compare against")
    else:
        republished = {
            page
            for page, row in fetched.items()
            if page in previous and previous[page][3] != row[3]
        }
        if not republished:
            misses.append(
                "Section 2.2.8's fetch table matches Section 2.2.7's Last-Modified "
                "on every page, so it records no republish"
            )
        listed = {cell(row[0]) for row in changed}
        if listed != republished:
            misses.append(
                f"Section {SUBSECTION}'s changed-page table lists {sorted(listed)}; "
                "the pages whose Last-Modified moved from Section 2.2.7's table "
                f"are {sorted(republished)}"
            )
        for row in changed:
            page = cell(row[0])
            before, after = previous.get(page), fetched.get(page)
            if before is None or after is None:
                continue
            recorded = f"{before[1]} bytes, `{before[2]}`, {before[3]}"
            as_fetched = f"{after[1]} bytes, `{after[2]}`, {after[3]}"
            if row[1] != recorded:
                misses.append(
                    f"Section {SUBSECTION}'s changed-page table records `{page}` as "
                    f'"{row[1]}"; Section 2.2.7 recorded "{recorded}"'
                )
            if row[2] != as_fetched:
                misses.append(
                    f"Section {SUBSECTION}'s changed-page table fetches `{page}` as "
                    f'"{row[2]}"; its own fetch table says "{as_fetched}"'
                )
    digest_text = flatten(subsection)
    for page, digest in FULL_DIGESTS.items():
        size = FETCHED[page][0]
        if f"`{page}` sha256 `{digest}` ({size} bytes)" not in digest_text:
            misses.append(
                f"Section {SUBSECTION} does not give the recorded full digest and "
                f"byte count of `{page}`"
            )

    # 3. Each milestone table preserves its dated reading.
    for number, expected, date in (
        ("2.2.5", EARLIER_MILESTONES, "2026-12-03"),
        (SUBSECTION, MILESTONES, READ_ON),
    ):
        rows = table_with_header(numbered_section(visible, number), MILESTONE_HEADER)
        if rows is None:
            misses.append(f"Section {number} has no milestone table")
            continue
        if len(rows) != len(expected):
            misses.append(
                f"Section {number}'s milestone table has {len(rows)} rows, "
                f"expected {len(expected)} for {date}"
            )
        for index, (row, (dates, milestone)) in enumerate(zip(rows, expected), start=1):
            if row != [dates, milestone]:
                misses.append(
                    f"Section {number}'s milestone row {index} is {row}, "
                    f'expected "{milestone}" with dates "{dates}" for {date}'
                )

    # 4. The review table, the quoted change and the front matter.
    review_rows = table_with_header(subsection, REVIEW_HEADER)
    if review_rows is None:
        misses.append(f"Section {SUBSECTION} has no review table")
    else:
        weeks_by_review = {row[0]: row[1:] for row in review_rows}
        for review, (prior_week, current_week) in REVIEWS.items():
            weeks = weeks_by_review.get(review)
            if weeks != [prior_week, current_week]:
                misses.append(
                    f'Section {SUBSECTION}\'s review table gives {weeks} for "{review}". '
                    f'The prior reading is "{prior_week}" and the {READ_ON} page '
                    f'says "{current_week}"'
                )
    if flatten(SCHEDULE_CHANGE_QUOTE) not in flatten(subsection):
        misses.append(
            f"Section {SUBSECTION} does not quote the schedule page's "
            '"Schedule change (December 15, 2026)" note in full'
        )
    split = visible.find("\n## ")
    front = visible[:split] if split >= 0 else visible
    if f"Update {READ_ON}:" not in front:
        misses.append(f"the front matter has no Update {READ_ON}: entry")
    else:
        entry = front[front.index(f"Update {READ_ON}:") :]
        entry = re.split(r"Update \d{4}-\d{2}-\d{2}:", entry, maxsplit=2)[1]
        for week in MOVED_WEEKS:
            if week not in entry:
                misses.append(
                    f"the front matter's Update {READ_ON} entry does not name {week}"
                )
        if f"§{SUBSECTION}" not in entry:
            misses.append(
                f"the front matter's Update {READ_ON} entry does not point at "
                f"Section {SUBSECTION}"
            )

    # 5. Superseded, not edited.
    for earlier_section, old_dates in (
        (
            "2.2.1",
            ("week of 2026-12-28", "week of 2027-02-01", "week of 2027-02-22"),
        ),
        ("2.2.5", ()),
    ):
        body = numbered_section(visible, earlier_section)
        pointers = body.count(POINTER)
        if pointers != 1:
            misses.append(
                f"Section {earlier_section} carries {pointers} copies of "
                f'"{POINTER}"; the earlier reading needs exactly one pointer'
            )
        for old_date in old_dates:
            if old_date not in body:
                misses.append(
                    f'Section {earlier_section} no longer carries "{old_date}"; the '
                    f"earlier reading is superseded by Section {SUBSECTION}, not edited"
                )
    items = section_7_items(visible)
    for item, (marker, facts) in ITEM_NOTES.items():
        note = note_paragraph(items.get(item, ""), marker)
        if not note:
            misses.append(
                f"Section 7 item {item} has no {marker}; the schedule change bears "
                "on what that item records"
            )
            continue
        for fact in facts:
            if fact not in flatten(note):
                misses.append(
                    f'Section 7 item {item}\'s {marker} does not state "{fact}"'
                )

    # 6. No forge label outside Section 7 (check 27's rule).
    labels = sorted(set(LABEL_RE.findall(subsection)))
    if labels:
        misses.append(
            f"Section {SUBSECTION} states forge label(s) {labels}; a live label "
            "belongs in Section 7 only"
        )
    return misses


def proposal_fixture(milestones: list[tuple[str, str]] | None = None) -> str:
    """A minimal document that passes, built from the same constants."""
    if milestones is None:
        milestones = MILESTONES
    old_pages = dict(FETCHED)
    for page in FULL_DIGESTS:
        size, prefix, _ = old_pages[page]
        old_pages[page] = (size, prefix, "Mon, 09 Nov 2026 18:49:58")
    fetch_row = "| `{0}` | §2.2.1 | 200 | {1} | `{2}` | {3} |"
    digests = " ".join(
        f"`{page}` sha256 `{digest}` ({FETCHED[page][0]} bytes)."
        for page, digest in FULL_DIGESTS.items()
    )
    return (
        "Update 2026-12-06: §2.2.7 re-fetches all twelve pages.\n"
        f"Update {READ_ON}: §{SUBSECTION} re-fetches all thirteen pages. The "
        f"schematic design review is the week of {MOVED_WEEKS[0]}, the layout design "
        f"review the week of {MOVED_WEEKS[1]} and the final design review the week "
        f"of {MOVED_WEEKS[2]}.\n"
        "\n"
        "## 2. I/O list\n"
        "\n"
        "### 2.2.1 Reconciliation\n"
        "\n"
        "| Item | Assumed | says | Effect |\n"
        "|---|---|---|---|\n"
        "| Schedule | not stated | review week of 2026-12-28; week of 2027-02-01; "
        "week of 2027-02-22 | none |\n"
        "\n"
        f"{POINTER}: the Schedule row's three review weeks have moved.** The row is "
        "the 2026-11-10 reading.\n"
        "\n"
        "### 2.2.5 Fourth pass\n"
        "\n"
        "| Dates | Milestone, as published |\n"
        "|---|---|\n"
        + "\n".join(f"| {dates} | {text} |" for dates, text in EARLIER_MILESTONES)
        + "\n\n"
        f"{POINTER}: the review weeks in the table above have moved.** The table is "
        "the 2026-12-03 reading.\n"
        "\n"
        "### 2.2.7 Sixth pass\n"
        "\n"
        "| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |\n"
        "|---|---|---|---:|---:|---|\n"
        + "\n".join(fetch_row.format(page, *row) for page, row in old_pages.items())
        + "\n\n"
        f"### {SUBSECTION} Seventh reconciliation pass ({READ_ON})\n"
        "\n"
        "| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |\n"
        "|---|---|---|---:|---:|---|\n"
        + "\n".join(fetch_row.format(page, *row) for page, row in FETCHED.items())
        + "\n\n"
        f"| Page | As recorded through {RECORDED_THROUGH} | As fetched on {READ_ON} |\n"
        "|---|---|---|\n"
        + "\n".join(
            f"| `{page}` | {old_pages[page][0]} bytes, `{old_pages[page][1]}`, "
            f"{old_pages[page][2]} | {FETCHED[page][0]} bytes, `{FETCHED[page][1]}`, "
            f"{FETCHED[page][2]} |"
            for page in FULL_DIGESTS
        )
        + "\n\n"
        f"{digests}\n"
        "\n"
        f'> "{SCHEDULE_CHANGE_QUOTE}"\n'
        "\n"
        "| Dates | Milestone, as published |\n"
        "|---|---|\n"
        + "\n".join(f"| {dates} | {text} |" for dates, text in milestones)
        + "\n\n"
        "| Review, as published | This document had recorded | On the 2026-12-16 page |\n"
        "|---|---|---|\n"
        + "\n".join(
            f"| {review} | {prior} | {current} |"
            for review, (prior, current) in REVIEWS.items()
        )
        + "\n\n"
        "### 2.3 Port list\n"
        "\n"
        "## 7. Open items\n"
        "\n"
        "7. **`rules-4.html` had not published.**\n"
        "\n"
        f"    **{READ_ON} re-check.** The page is 13 701 bytes. Only the review "
        "list moved; see §2.2.8.\n"
        "\n"
        "    **An earlier note.** Nothing here.\n"
        "\n"
        "11. **Two conflicts with the published text.**\n"
        "\n"
        f"    **Schedule notes for #836 ({READ_ON}, §{SUBSECTION}).** The layout "
        f"design review is the week of {MOVED_WEEKS[1]} and the final review the week "
        f"of {MOVED_WEEKS[2]}; slots may still have from one to three dedicated pins.\n"
        "\n"
        "12. **Next item.**\n"
        "\n"
        "24. **Pull request #842 merged.**\n"
        "\n"
        f"    **Criterion-4 live re-check ({READ_ON}) and why no §4 verdict "
        f"moves.** `rules-4.html` is 13 701 bytes, `92e04951`; the fetch is "
        f"§{SUBSECTION}.\n"
        "\n"
        "None of the above is treated as blocking.\n"
    )


HEADING = f"### {SUBSECTION} Seventh reconciliation pass ({READ_ON})\n"
SUBSECTION_RE = re.compile(
    rf"^### {re.escape(SUBSECTION)} [^\n]*\n.*?(?=^#{{2,3}} \d)",
    re.MULTILINE | re.DOTALL,
)


def subsection_block(text: str) -> str:
    """The raw text of the fixture's Section 2.2.8, heading line included."""
    match = SUBSECTION_RE.search(text)
    assert match is not None
    return match.group(0)


def replace_in_note(text: str, marker: str, old: str, new: str) -> str:
    """Replace ``old`` inside the paragraph that opens with ``marker``."""
    start = text.index(marker)
    end = text.index("\n\n", start)
    paragraph = text[start:end]
    assert old in paragraph, (marker, old)
    return text[:start] + paragraph.replace(old, new, 1) + text[end:]


class TestProposalReviewSchedule(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = proposal_fixture()
        self.check = check_review_schedule

    def assert_single_miss(self, text: str, fragment: str) -> str:
        self.assertNotEqual(text, self.fixture)
        misses = self.check(text)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(fragment, misses[0])
        return misses[0]

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(self.check(self.fixture), [])

    def test_missing_subsection_is_reported_once(self) -> None:
        renamed = self.fixture.replace(f"### {SUBSECTION} Seventh", "### 2.2.9 Seventh")
        self.assertEqual(
            self.check(renamed), [f"proposal is missing Section {SUBSECTION}"]
        )
        block = subsection_block(self.fixture)
        commented = self.fixture.replace(block, f"<!-- {block}-->")
        self.assertEqual(
            self.check(commented), [f"proposal is missing Section {SUBSECTION}"]
        )

    def test_fetch_table_drift_is_reported_against_the_read(self) -> None:
        block = subsection_block(self.fixture)
        for page, (size, prefix, modified) in FETCHED.items():
            row = f"| `{page}` | §2.2.1 | 200 | {size} | `{prefix}` | {modified} |"
            for replacement, expected in (
                (row.replace("| 200 |", "| 404 |"), "gives HTTP 404"),
                (row.replace(f"| {size} |", "| 13 704 |"), "gives 13 704 bytes"),
                (row.replace(f"`{prefix}`", "`deadbeef`"), "`deadbeef`"),
                (
                    row.replace(modified, "Thu, 17 Dec 2026 00:00:00"),
                    "Thu, 17 Dec 2026 00:00:00",
                ),
            ):
                with self.subTest(page=page, expected=expected):
                    self.assertEqual(block.count(row), 1)
                    text = self.fixture.replace(
                        block, block.replace(row, replacement, 1)
                    )
                    misses = [
                        miss
                        for miss in self.check(text)
                        if "fetch table gives" in miss and f"`{page}`" in miss
                    ]
                    self.assertEqual(len(misses), 1, misses)
                    self.assertIn(expected, misses[0])
                    self.assertIn(
                        f"the {READ_ON} fetch "
                        f"{'returned 200' if 'HTTP' in expected else 'read'}",
                        misses[0],
                    )

    def test_dropped_page_fails(self) -> None:
        block = subsection_block(self.fixture)
        row = "| `faq.html` | §2.2.1 | 200 | 15 787 | `296a19f4` | Sun, 23 Aug 2026 22:09:26 |\n"
        self.assertEqual(block.count(row), 1)
        self.assert_single_miss(
            self.fixture.replace(block, block.replace(row, "", 1)),
            "names 12 pages; missing ['faq.html'], unexpected []",
        )

    def test_changed_table_must_match_both_sides(self) -> None:
        recorded = "13 701 bytes, `92e04951`, Mon, 09 Nov 2026 18:49:58"
        fetched_cell = "13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14"
        row = f"| `rules-4.html` | {recorded} | {fetched_cell} |"
        self.assertEqual(self.fixture.count(row), 1)
        stale = "13 704 bytes, `120db18a`, Mon, 09 Nov 2026 18:49:58"
        for side, replacement, expected in (
            (
                "recorded",
                f"| `rules-4.html` | {stale} | {fetched_cell} |",
                'Section 2.2.7 recorded "13 701 bytes, `92e04951`',
            ),
            (
                "fetched",
                f"| `rules-4.html` | {recorded} | {stale} |",
                'its own fetch table says "13 701 bytes, `92e04951`',
            ),
        ):
            with self.subTest(side=side):
                self.assert_single_miss(
                    self.fixture.replace(row, replacement), expected
                )

    def test_changed_table_lists_exactly_the_republished_pages(self) -> None:
        rules_row = (
            "| `rules-4.html` | 13 701 bytes, `92e04951`, Mon, 09 Nov 2026 18:49:58 | "
            "13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14 |"
        )
        schedule_row = (
            "| `schedule-4.html` | 3 445 bytes, `62275fc7`, Mon, 09 Nov 2026 18:49:58 | "
            "3 445 bytes, `62275fc7`, Wed, 16 Dec 2026 02:26:14 |"
        )
        self.assertEqual(self.fixture.count(rules_row), 1)
        self.assertEqual(self.fixture.count(schedule_row), 1)
        republished = set(FULL_DIGESTS)
        for label, text, listed in (
            (
                "an unchanged page listed",
                self.fixture.replace(
                    schedule_row, schedule_row + "\n| `faq.html` | a | b |"
                ),
                republished | {"faq.html"},
            ),
            (
                "a republished page omitted",
                self.fixture.replace(
                    rules_row, rules_row.replace("`rules-4.html`", "`other-4.html`")
                ),
                (republished - {"rules-4.html"}) | {"other-4.html"},
            ),
        ):
            with self.subTest(label=label):
                self.assertNotEqual(text, self.fixture)
                hits = [
                    miss
                    for miss in self.check(text)
                    if "changed-page table lists" in miss
                ]
                self.assertEqual(len(hits), 1, hits)
                self.assertIn(f"changed-page table lists {sorted(listed)};", hits[0])
                self.assertIn(f"table are {sorted(republished)}", hits[0])

    def test_a_fetch_table_with_no_republish_fails(self) -> None:
        block = subsection_block(self.fixture)
        head, _, tail = block.partition("| Page | As recorded through")
        for page in FULL_DIGESTS:
            size, prefix, modified = FETCHED[page]
            head = head.replace(
                f"| `{page}` | §2.2.1 | 200 | {size} | `{prefix}` | {modified} |",
                f"| `{page}` | §2.2.1 | 200 | {size} | `{prefix}` | "
                "Mon, 09 Nov 2026 18:49:58 |",
            )
        text = self.fixture.replace(block, head + "| Page | As recorded through" + tail)
        self.assertIn(
            "Section 2.2.8's fetch table matches Section 2.2.7's Last-Modified on "
            "every page, so it records no republish",
            self.check(text),
        )

    def test_missing_full_digest_fails(self) -> None:
        digest = f"`schedule-4.html` sha256 `{FULL_DIGESTS['schedule-4.html']}` (3 445 bytes)."
        self.assert_single_miss(
            self.fixture.replace(digest, ""),
            "full digest and byte count of `schedule-4.html`",
        )

    def test_changed_pages_require_their_full_digest_and_size(self) -> None:
        for page, digest in FULL_DIGESTS.items():
            size = FETCHED[page][0]
            record = f"`{page}` sha256 `{digest}` ({size} bytes)"
            for corrupted in (
                record.replace(digest, digest[:8] + "0" * 56),
                record.replace(page, "another-page.html"),
                record.replace(f"({size} bytes)", "(1 byte)"),
            ):
                with self.subTest(page=page, corrupted=corrupted):
                    self.assert_single_miss(
                        self.fixture.replace(record, corrupted),
                        f"full digest and byte count of `{page}`",
                    )

    def test_missing_historical_milestone_table_fails(self) -> None:
        start = self.fixture.index("| Dates | Milestone, as published |")
        end = self.fixture.index("\n\n", start)
        self.assert_single_miss(
            self.fixture[:start] + self.fixture[end:],
            "Section 2.2.5 has no milestone table",
        )

    def test_milestone_table_drift_fails(self) -> None:
        stale = list(MILESTONES)
        stale[9] = ("Week of Feb 22, 2027", "Final design review")
        fixture = proposal_fixture(stale)
        self.assertNotEqual(fixture, self.fixture)
        misses = self.check(fixture)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("Week of Mar 8, 2027", misses[0])
        self.assertIn("Final design review", misses[0])

    def test_review_table_drift_fails(self) -> None:
        row = (
            "| Layout design and post-layout simulation review | week of 2027-02-01 | "
            "week of Feb. 8, 2027 |"
        )
        self.assertEqual(self.fixture.count(row), 1)
        self.assert_single_miss(
            self.fixture.replace(row, row.replace("Feb. 8", "Feb. 1")),
            'the 2026-12-16 page says "week of Feb. 8, 2027"',
        )

        self.assert_single_miss(
            self.fixture.replace(row, row.replace("2027-02-01", "2027-02-15")),
            'The prior reading is "week of 2027-02-01"',
        )

    def test_schedule_change_quote_must_be_complete(self) -> None:
        for quote in (
            SCHEDULE_CHANGE_QUOTE.replace("The tapeout date has not changed.", ""),
            SCHEDULE_CHANGE_QUOTE.replace("New Year's holiday", "holiday"),
        ):
            with self.subTest(quote=quote[:70]):
                self.assert_single_miss(
                    self.fixture.replace(f'> "{SCHEDULE_CHANGE_QUOTE}"', f"> {quote}"),
                    '"Schedule change (December 15, 2026)" note in full',
                )

    def test_front_matter_update_is_required(self) -> None:
        misses = self.check(
            self.fixture.replace(f"Update {READ_ON}:", "Update 2026-12-15:")
        )
        self.assertEqual(misses, [f"the front matter has no Update {READ_ON}: entry"])

    def test_front_matter_update_must_name_each_moved_week(self) -> None:
        for week in MOVED_WEEKS:
            with self.subTest(week=week):
                self.assert_single_miss(
                    self.fixture.replace(f"week of {week}", "week of earlier", 1),
                    f"does not name {week}",
                )

    def test_front_matter_update_must_point_at_the_subsection(self) -> None:
        self.assert_single_miss(
            self.fixture.replace(f"§{SUBSECTION} re-fetches", "It re-fetches"),
            "does not point at",
        )

    def test_earlier_reading_is_kept_and_pointed_at(self) -> None:
        first_pointer = self.fixture.index(POINTER)
        unchanged_row = "| May 19, 2027 | Chip Foundry tapeout |\n\n" + POINTER
        self.assertEqual(self.fixture.count(unchanged_row), 1)
        cases = {
            "pointer missing": (
                self.fixture[:first_pointer]
                + self.fixture[first_pointer:].replace(POINTER, "**Update.**", 1),
                "Section 2.2.1 carries 0 copies",
            ),
            "pointer duplicated": (
                self.fixture.replace(
                    f"{POINTER}: the Schedule row",
                    f"{POINTER}: again.**\n\n{POINTER}: the Schedule row",
                ),
                "Section 2.2.1 carries 2 copies",
            ),
            "old date edited": (
                self.fixture.replace("week of 2026-12-28", "week of 2027-01-04", 1),
                'Section 2.2.1 no longer carries "week of 2026-12-28"',
            ),
            "old milestone edited": (
                self.fixture.replace(
                    "| Week of Feb 1, 2027 |", "| Week of Feb 15, 2027 |"
                ),
                'expected "Layout design review; slot assignments" with dates "Week of Feb 1, 2027"',
            ),
            "unchanged milestone edited": (
                self.fixture.replace(
                    unchanged_row,
                    "| May 20, 2027 | Chip Foundry tapeout |\n\n" + POINTER,
                ),
                'expected "Chip Foundry tapeout" with dates "May 19, 2027"',
            ),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(label=label):
                self.assert_single_miss(text, expected)

    def test_section_7_notes_are_required_in_their_own_items(self) -> None:
        for item, (marker, _) in ITEM_NOTES.items():
            with self.subTest(item=item):
                self.assertEqual(self.fixture.count(marker), 1)
                self.assert_single_miss(
                    self.fixture.replace(marker, "**A note.**"),
                    f"Section 7 item {item} has no {marker}",
                )
        marker = ITEM_NOTES["11"][0]
        paragraph = (
            f"    {marker} The layout design review is the week of {MOVED_WEEKS[1]} and "
            f"the final review the week of {MOVED_WEEKS[2]}; slots may still have from "
            "one to three dedicated pins.\n"
        )
        self.assertEqual(self.fixture.count(paragraph), 1)
        moved = self.fixture.replace(paragraph, "").replace(
            "12. **Next item.**\n", f"12. **Next item.**\n\n    {marker} Moved.\n"
        )
        self.assert_single_miss(moved, "Section 7 item 11 has no")

    def test_each_fact_must_be_in_the_note_paragraph(self) -> None:
        for item, (marker, facts) in ITEM_NOTES.items():
            for fact in facts:
                with self.subTest(item=item, fact=fact):
                    self.assert_single_miss(
                        replace_in_note(self.fixture, marker, fact, "otherwise"),
                        f'Section 7 item {item}\'s {marker} does not state "{fact}"',
                    )

    def test_fact_in_a_later_paragraph_does_not_count(self) -> None:
        marker, _ = ITEM_NOTES["7"]
        before = (
            f"    **{READ_ON} re-check.** The page is 13 701 bytes. Only the review "
            "list moved; see §2.2.8.\n"
            "\n"
            "    **An earlier note.** Nothing here.\n"
        )
        self.assertEqual(self.fixture.count(before), 1)
        after = (
            f"    **{READ_ON} re-check.** Only the review list moved; see §2.2.8.\n"
            "\n"
            "    **An earlier note.** The page is 13 701 bytes.\n"
        )
        self.assert_single_miss(
            self.fixture.replace(before, after), 'does not state "13 701 bytes"'
        )
        self.assertEqual(marker, f"**{READ_ON} re-check.**")

    def test_forge_label_in_the_subsection_fails(self) -> None:
        self.assert_single_miss(
            self.fixture.replace(
                f'> "{SCHEDULE_CHANGE_QUOTE}"',
                f'> "{SCHEDULE_CHANGE_QUOTE}"\n\nIssue #103 is `loom:blocked`, '
                "and #729 carries loom:changes-requested.",
            ),
            "forge label(s) ['loom:blocked', 'loom:changes-requested']",
        )


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_the_2026_12_16_schedule_change(self) -> None:
        misses = check_review_schedule(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
