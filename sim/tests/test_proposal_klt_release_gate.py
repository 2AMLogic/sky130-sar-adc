"""Guard the proposal's read of the published ``klayout-tools`` releases (issue #121).

Section 7 item 1 of ``docs/chipalooza/challenge-4-proposal.md`` records, in
dated updates, which ``klayout-tools`` release each pass could pin. Its
2026-12-04 update read PyPI's latest as 0.9.2. PyPI published 0.10.0 on
2026-12-05T04:29:50Z, the 2026-12-10 diagnostic that item 1 and ``DR-031``
record ran on 0.10.0, and no later pass refreshed the release read. The
document therefore named a run on a release newer than the one it called
PyPI's latest. None of the 38 checks in the frozen citation gate
(``docs/citation-gate.md``) reads a version, so the drift failed nothing.

This module guards, offline:

1. The newest release the document calls PyPI's latest is the one the
   2026-12-15 read found, and Section 7 item 1 carries that read with its
   upload time and the two GitHub surfaces.
2. In item 1's December 10 diagnostic paragraph and December 15 release
   update, reported runs use that release or an earlier one. Newer versions
   may appear as tags.
3. The update's statement of the layout pin agrees with
   ``layout/requirements.txt``.

The 2026-12-15 read named ``v0.10.4`` as the newest tag. Tag ``v0.10.5``
was committed thirteen minutes after it. Item 1's 2026-12-16 update records
that read, and the same module guards it:

4. The 2026-12-16 update names ``v0.10.5`` and its commit, still reads
   0.10.0 as PyPI's latest and ``v0.10.0`` as the latest release, records
   no run on a later release, and states the layout pin.

Tags ``v0.10.8`` and ``v0.10.9`` were committed on 2026-12-20, and the
repository's tag list carried neither ``v0.10.6`` nor ``v0.10.7``. Item 1's
2026-12-20 update records that read and leaves the 2026-12-16 one in place.
The same grade applies to it, with one more fact:

5. The 2026-12-20 update names ``v0.10.9``, its commit and its commit time,
   and ``v0.10.8`` as the tag below it; it reads the two release surfaces as
   unchanged, records no run on a later release, and states the layout pin.
   A document carrying only the 2026-12-20 update fails the 2026-12-16
   grade: a later read supersedes an earlier one and does not replace it.

PyPI uploaded 0.10.1 through 0.10.5, 0.10.8 and 0.10.9 at 21:42Z and 21:43Z
on 2026-12-20, after both of that day's reads and before PR #1301 merged at
22:31Z, and the seven GitHub releases followed in the same minute. Item 1's
late 2026-12-20 update records that read and leaves the three earlier ones
in place. The same grade applies to it, with the release statement inverted
and one more fact:

6. The late 2026-12-20 update names 0.10.9 as PyPI's latest with its wheel
   upload time and ``v0.10.9`` as the latest release with its publish time,
   names the seven published versions on each release surface, says that
   0.10.6 and 0.10.7 were not published and that ``v0.10.9`` now has a
   release and a distribution,
   records no run on a later release, and states the layout pin. With that
   read in item 1 the newest release the document may call PyPI's latest is
   0.10.9; without it a 0.10.9 claim fails the first grade, because no
   dated read stands behind it.

Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
LAYOUT_REQUIREMENTS_PATH = REPO_ROOT / "layout" / "requirements.txt"

READ_ON = "2026-12-15"
PYPI_LATEST = "0.10.0"
PYPI_WHEEL_UPLOADED_AT = "2026-12-05T04:29:50Z"
RELEASE_LATEST = "v0.10.0"
RELEASE_PUBLISHED_AT = "2026-12-05T04:30:12Z"
NEWEST_TAG = "v0.10.4"
NEWEST_TAG_COMMIT = "0d935c6c53e4"
LATER_READ_ON = "2026-12-16"
LATER_NEWEST_TAG = "v0.10.5"
LATER_NEWEST_TAG_COMMIT = "627d00007aab"
LATER_NEWEST_TAG_COMMITTED_AT = "2026-12-15T06:55:11Z"
# The 2026-12-20 read names a newest tag and the one below it.
LATEST_READ_ON = "2026-12-20"
LATEST_NEWEST_TAG = "v0.10.9"
LATEST_NEWEST_TAG_COMMIT = "af4268097dde"
LATEST_NEWEST_TAG_COMMITTED_AT = "2026-12-20T15:28:52Z"
LATEST_PRIOR_TAG = "v0.10.8"
LATEST_PRIOR_TAG_COMMIT = "205088af99a3"
PUBLISH_READ_HEADING = "Update (2026-12-20, late)"
PUBLISH_PYPI_LATEST = "0.10.9"
PUBLISH_PYPI_WHEEL_UPLOADED_AT = "2026-12-20T21:42:53Z"
PUBLISH_RELEASE_LATEST = "v0.10.9"
PUBLISH_RELEASE_PUBLISHED_AT = "2026-12-20T21:43:31Z"
PUBLISHED_VERSIONS = (
    "0.10.1",
    "0.10.2",
    "0.10.3",
    "0.10.4",
    "0.10.5",
    "0.10.8",
    "0.10.9",
)
UNPUBLISHED_VERSIONS = ("0.10.6", "0.10.7")

TIMESTAMP = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\b"
# Capture suffixes too, stopping at a Markdown/prose delimiter. A period
# followed by whitespace or end of text is sentence punctuation.
VERSION_TOKEN = r"(\d[\w.+!-]*?)(?=`|[\s,;:*)]|\.(?=\s|$)|$)"
SURFACE_FIELDS = (
    ("PyPI", rf"\bwheel was uploaded `?{TIMESTAMP}", PYPI_WHEEL_UPLOADED_AT),
    ("GitHub release", r"`releases/latest` is `([^`]+)`", RELEASE_LATEST),
    ("GitHub release", rf"\bpublished `?{TIMESTAMP}", RELEASE_PUBLISHED_AT),
    ("GitHub tags", r"\bThe newest tag is `([^`]+)`", NEWEST_TAG),
    ("GitHub tags", r"\bThe newest tag is `[^`]+` \(`([^`]+)`", NEWEST_TAG_COMMIT),
)
PUBLISH_SURFACE_FIELDS = (
    ("PyPI", rf"latest is `?{VERSION_TOKEN}`?", PUBLISH_PYPI_LATEST),
    ("PyPI", rf"\bwheel was uploaded `?{TIMESTAMP}", PUBLISH_PYPI_WHEEL_UPLOADED_AT),
    ("GitHub release", r"`releases/latest` is `([^`]+)`", PUBLISH_RELEASE_LATEST),
    (
        "GitHub release",
        rf"\bpublished `?{TIMESTAMP}",
        PUBLISH_RELEASE_PUBLISHED_AT,
    ),
    ("GitHub tags", r"The newest tag is still `([^`]+)`", PUBLISH_RELEASE_LATEST),
    (
        "GitHub tags",
        r"The newest tag is still `[^`]+` \(`([^`]+)`",
        LATEST_NEWEST_TAG_COMMIT,
    ),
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
PYPI_LATEST_CLAIM_RE = re.compile(
    r"PyPI(?:'s|\s+still\b)?"
    r"(?:\s+`?klayout-tools`?(?:\s+package|\s+releases)?)?"
    r"(?:\s+still)?\s+(?:tops?\s+out\s+at|latest\s+is|gives)\s+"
    rf"(?:still\s+)?\*{{0,2}}`?{VERSION_TOKEN}",
    re.IGNORECASE,
)
# A release bullet may describe a run or simply name an available tag.
KLT_VERSION = r"\b(?:klt|klayout-tools)`?(?:\s*==\s*|\s+)`?(\d+\.\d+\.\d+)\b`?"
KLT_RESULT_RE = re.compile(
    KLT_VERSION
    + r"\s+(?:again\s+)?(?:reports?|reported|reproduced|ignored|found|matched|"
    r"returned|applied|dropped|(?:re-)?run)\b",
    re.IGNORECASE,
)
RUN_ON_KLT_RE = re.compile(
    r"\b(?:ran|run|built|graded)(?: of the flow)? (?:on|under|via|at) "
    r"(?:the )?(?:pinned |released |throwaway )?`?" + KLT_VERSION,
    re.IGNORECASE,
)
DIAGNOSTIC_VERSION_RE = re.compile(
    r"\bdiagnostic(?: at the head of this item)? ran on `?(\d+\.\d+\.\d+)\b"
)
RELEASE_SURFACE_BULLET_RE = re.compile(
    r"^(?P<indent>[ \t]*)-[ \t]+\*\*(?P<surface>PyPI|GitHub release|GitHub tags)\.\*\*"
    r"(?P<body>[^\n]*(?:\n(?P=indent)[ \t]+[^ \t\n][^\n]*)*)",
    re.MULTILINE,
)
RELEASE_UPDATE_HEADING_RE = re.compile(
    r"^[ \t]*\*\*Update \((\d{4}-\d{2}-\d{2})(?=[,)])", re.MULTILINE
)
PIN_IN_UPDATE_RE = re.compile(r"`klayout-tools==(\d+\.\d+\.\d+)`")
LAYOUT_PIN_LINE_RE = re.compile(r"^klayout-tools==(\d+\.\d+\.\d+)\s*$", re.MULTILINE)
LATER_TAG_RE = re.compile(r"Tag `([^`]+)` \(`([^`]+)`")
PUBLISH_READ_HEADING_RE = re.compile(
    r"^[ \t]*\*\*" + re.escape(PUBLISH_READ_HEADING) + r"(?=[:)])", re.MULTILINE
)
UNPUBLISHED_STATEMENT_RE = re.compile(
    rf"\bno `?{VERSION_TOKEN}`? or `?{VERSION_TOKEN}`?"
)
PYPI_UPLOAD_LIST_RE = re.compile(
    r"\bPyPI (?:has since )?uploaded (?P<versions>.+?)(?=, each as\b|\.(?: |$))"
)
GITHUB_RELEASE_LIST_RE = re.compile(
    r"\. (?P<versions>.+?) have published releases as well\b"
)


def tag_fields(newest_tag: str) -> tuple[tuple[str, str, str], ...]:
    """The three surface facts a dated tag read must report, for ``newest_tag``."""
    return (
        ("PyPI", rf"latest is (?:still )?`?{VERSION_TOKEN}`?", PYPI_LATEST),
        ("GitHub release", r"`releases/latest` is (?:still )?`([^`]+)`", RELEASE_LATEST),
        ("GitHub tags", r"The newest tag is now `([^`]+)`", newest_tag),
    )


def visible_text(text: str) -> str:
    return STRIP_COMMENTS_AND_FENCES_RE.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)), text
    )


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def pypi_latest_claims(visible: str) -> list[str]:
    flattened = re.sub(r"\s+", " ", visible)
    return [match.group(1) for match in PYPI_LATEST_CLAIM_RE.finditer(flattened)]


def klt_run_versions(passage: str) -> list[str]:
    flattened = " ".join(passage.split())
    versions = {
        version
        for pattern in (KLT_RESULT_RE, RUN_ON_KLT_RE, DIAGNOSTIC_VERSION_RE)
        for version in pattern.findall(flattened)
    }
    return sorted(versions, key=version_key)


def section_7_item_1(visible: str) -> str:
    body = dict(SECTION_RE.findall(visible)).get("7", "")
    headings = list(ITEM_HEADING_RE.finditer(body))
    for index, heading in enumerate(headings):
        if heading.group(1) != "1":
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        return body[heading.start() : end]
    return ""


def release_update_blocks(item_body: str, read_on: str = READ_ON) -> list[str]:
    """Item 1's ``**Update (<read_on>)`` paragraphs, each to the next update."""
    headings = list(RELEASE_UPDATE_HEADING_RE.finditer(item_body))
    blocks: list[str] = []
    for index, heading in enumerate(headings):
        if heading.group(1) != read_on:
            continue
        end = (
            headings[index + 1].start() if index + 1 < len(headings) else len(item_body)
        )
        blocks.append(item_body[heading.start() : end])
    return blocks


def publish_read_block(item_body: str) -> str | None:
    """Item 1's ``Update (2026-12-20, late)`` paragraph, to the next update."""
    heading = PUBLISH_READ_HEADING_RE.search(item_body)
    if heading is None:
        return None
    following = RELEASE_UPDATE_HEADING_RE.search(item_body, heading.end())
    end = following.start() if following else len(item_body)
    return item_body[heading.start() : end]


def read_layout_pin(requirements_text: str) -> str | None:
    match = LAYOUT_PIN_LINE_RE.search(requirements_text)
    return match.group(1) if match else None


def check_klt_release_gate(proposal_text: str, layout_pin: str | None) -> list[str]:
    visible = visible_text(proposal_text)
    misses: list[str] = []

    item_1 = section_7_item_1(visible)
    read_on, found = READ_ON, PYPI_LATEST
    if publish_read_block(item_1) is not None:
        read_on, found = PUBLISH_READ_HEADING, PUBLISH_PYPI_LATEST

    claims = pypi_latest_claims(visible)
    release_claims = [
        claim for claim in claims if re.fullmatch(r"\d+\.\d+\.\d+", claim)
    ]
    for claim in claims:
        if claim not in release_claims:
            misses.append(
                f"the document calls `{claim}` PyPI's latest; "
                "the dated reads name three-component release versions"
            )
    newest_claim = max(release_claims, key=version_key) if release_claims else None
    if newest_claim != found:
        misses.append(
            "the newest release the document calls PyPI's latest is "
            f"{newest_claim or 'none'}; the {read_on} read found {found}"
        )

    if not item_1:
        misses.append("proposal is missing Section 7 item 1")
        return misses
    blocks = release_update_blocks(item_1)
    if not blocks:
        misses.append(f"Section 7 item 1 has no Update ({READ_ON}) release read")
        return misses

    block = blocks[0]
    opening = RELEASE_UPDATE_HEADING_RE.split(item_1, maxsplit=1)[0]
    diagnostic = next(
        (
            paragraph
            for paragraph in re.split(r"\n[ \t]*\n", opening)
            if " ".join(paragraph.split()).startswith("The December 10 diagnostic ")
        ),
        "",
    )
    if not diagnostic:
        misses.append(
            "Section 7 item 1 is missing the December 10 diagnostic paragraph"
        )
    for label, passage in (
        ("December 10 diagnostic", diagnostic),
        (f"Update ({READ_ON})", block),
    ):
        newer_runs = [
            version
            for version in klt_run_versions(passage)
            if version_key(version) > version_key(PYPI_LATEST)
        ]
        if newer_runs:
            versions = ", ".join(f"`klt` {version}" for version in newer_runs)
            misses.append(
                f"Section 7 item 1's {label} records a run on {versions}, newer than "
                f"the {READ_ON} read of PyPI's latest ({PYPI_LATEST}); refresh the release read"
            )

    bullets = {
        match["surface"]: " ".join(match["body"].split())
        for match in RELEASE_SURFACE_BULLET_RE.finditer(block)
    }
    if pypi_latest_claims(bullets.get("PyPI", ""))[:1] != [PYPI_LATEST]:
        misses.append(
            f"Section 7 item 1's Update ({READ_ON}) does not name {PYPI_LATEST} as "
            "PyPI's latest `klayout-tools`"
        )
    for surface, pattern, expected in SURFACE_FIELDS:
        observed = re.search(pattern, bullets.get(surface, ""))
        if observed is None or observed[1] != expected:
            misses.append(
                f"Section 7 item 1's Update ({READ_ON}) should report `{expected}` "
                f"in the {surface} bullet"
            )

    pin_match = PIN_IN_UPDATE_RE.search(block)
    if not pin_match:
        misses.append(
            f"Section 7 item 1's Update ({READ_ON}) does not state the layout pin "
            "as `klayout-tools==<version>`"
        )
    elif layout_pin is None:
        misses.append("layout/requirements.txt carries no `klayout-tools==` pin")
    elif pin_match.group(1) != layout_pin:
        misses.append(
            f"Section 7 item 1's Update ({READ_ON}) states `klayout-tools=="
            f"{pin_match.group(1)}` but layout/requirements.txt pins "
            f"`klayout-tools=={layout_pin}`"
        )
    return misses


def check_dated_tag_read(
    proposal_text: str,
    layout_pin: str | None,
    read_on: str,
    newest_tag: str,
    newest_tag_commit: str,
    newest_tag_committed_at: str,
    prior_tag: tuple[str, str] | None = None,
) -> list[str]:
    """Grade item 1's ``Update (<read_on>)`` tag read against one live read.

    ``prior_tag``, when given, is the ``(tag, commit)`` the read names
    directly below the newest tag.
    """
    visible = visible_text(proposal_text)
    item_1 = section_7_item_1(visible)
    if not item_1:
        return ["proposal is missing Section 7 item 1"]
    blocks = [
        block
        for block in release_update_blocks(item_1, read_on)
        if not block.lstrip().startswith(f"**{PUBLISH_READ_HEADING}")
    ]
    if not blocks:
        return [f"Section 7 item 1 has no Update ({read_on}) tag read"]
    block = blocks[0]
    misses: list[str] = []

    observed = LATER_TAG_RE.search(block)
    if observed is None or observed.groups() != (newest_tag, newest_tag_commit):
        misses.append(
            f"Section 7 item 1's Update ({read_on}) should name tag "
            f"`{newest_tag}` as `Tag `{newest_tag}` "
            f"(`{newest_tag_commit}`)`"
        )
    committed = re.search(rf"\bcommitted\s+(?:at\s+)?`?{TIMESTAMP}", block)
    if committed is None or committed.group(1) != newest_tag_committed_at:
        misses.append(
            f"Section 7 item 1's Update ({read_on}) should give the commit "
            f"time of tag `{newest_tag}` as `{newest_tag_committed_at}`"
        )
    flat = " ".join(block.split())
    if "has no published release and no PyPI distribution" not in flat:
        misses.append(
            f"Section 7 item 1's Update ({read_on}) should say that tag "
            f"`{newest_tag}` has no published release and no PyPI "
            "distribution"
        )
    if prior_tag is not None and (
        f"above `{prior_tag[0]}` (`{prior_tag[1]}`" not in flat
    ):
        misses.append(
            f"Section 7 item 1's Update ({read_on}) should name tag "
            f"`{prior_tag[0]}` (`{prior_tag[1]}`) as the one below "
            f"`{newest_tag}`"
        )

    bullets = {
        match["surface"]: " ".join(match["body"].split())
        for match in RELEASE_SURFACE_BULLET_RE.finditer(block)
    }
    for surface, pattern, expected in tag_fields(newest_tag):
        observed = re.search(pattern, bullets.get(surface, ""))
        if observed is None or observed[1] != expected:
            misses.append(
                f"Section 7 item 1's Update ({read_on}) should report "
                f"`{expected}` in the {surface} bullet"
            )

    newer_runs = [
        version
        for version in klt_run_versions(block)
        if version_key(version) > version_key(PYPI_LATEST)
    ]
    if newer_runs:
        versions = ", ".join(f"`klt` {version}" for version in newer_runs)
        misses.append(
            f"Section 7 item 1's Update ({read_on}) records a run on "
            f"{versions}, newer than PyPI's latest ({PYPI_LATEST}); refresh the "
            "release read"
        )

    pin_match = PIN_IN_UPDATE_RE.search(block)
    if not pin_match:
        misses.append(
            f"Section 7 item 1's Update ({read_on}) does not state the "
            "layout pin as `klayout-tools==<version>`"
        )
    elif layout_pin is None:
        misses.append("layout/requirements.txt carries no `klayout-tools==` pin")
    elif pin_match.group(1) != layout_pin:
        misses.append(
            f"Section 7 item 1's Update ({read_on}) states "
            f"`klayout-tools=={pin_match.group(1)}` but layout/requirements.txt "
            f"pins `klayout-tools=={layout_pin}`"
        )
    return misses


def check_klt_tag_read(proposal_text: str, layout_pin: str | None) -> list[str]:
    """The 2026-12-16 tag read: item 1's second release update."""
    return check_dated_tag_read(
        proposal_text,
        layout_pin,
        LATER_READ_ON,
        LATER_NEWEST_TAG,
        LATER_NEWEST_TAG_COMMIT,
        LATER_NEWEST_TAG_COMMITTED_AT,
    )


def check_klt_latest_tag_read(proposal_text: str, layout_pin: str | None) -> list[str]:
    """The 2026-12-20 tag read: item 1's third release update."""
    return check_dated_tag_read(
        proposal_text,
        layout_pin,
        LATEST_READ_ON,
        LATEST_NEWEST_TAG,
        LATEST_NEWEST_TAG_COMMIT,
        LATEST_NEWEST_TAG_COMMITTED_AT,
        (LATEST_PRIOR_TAG, LATEST_PRIOR_TAG_COMMIT),
    )


def check_klt_publish_read(proposal_text: str, layout_pin: str | None) -> list[str]:
    """The late 2026-12-20 read: item 1's fourth release update."""
    visible = visible_text(proposal_text)
    item_1 = section_7_item_1(visible)
    if not item_1:
        return ["proposal is missing Section 7 item 1"]
    block = publish_read_block(item_1)
    if block is None:
        return [f"Section 7 item 1 has no {PUBLISH_READ_HEADING} release read"]
    misses: list[str] = []

    bullets = {
        match["surface"]: " ".join(match["body"].split())
        for match in RELEASE_SURFACE_BULLET_RE.finditer(block)
    }
    for surface, pattern, expected in PUBLISH_SURFACE_FIELDS:
        observed = re.search(pattern, bullets.get(surface, ""))
        if observed is None or observed[1] != expected:
            misses.append(
                f"Section 7 item 1's {PUBLISH_READ_HEADING} should report "
                f"`{expected}` in the {surface} bullet"
            )

    flat = " ".join(block.split())
    if "now has a published release and a PyPI distribution" not in flat:
        misses.append(
            f"Section 7 item 1's {PUBLISH_READ_HEADING} should say that tag "
            f"`{PUBLISH_RELEASE_LATEST}` now has a published release and a "
            "PyPI distribution"
        )
    # PyPI's upload list and GitHub's sibling releases must independently
    # agree with the dated read. GitHub's latest release is checked above.
    for surface, match, expected_versions in (
        ("PyPI upload list", PYPI_UPLOAD_LIST_RE.search(flat), set(PUBLISHED_VERSIONS)),
        (
            "GitHub release list",
            GITHUB_RELEASE_LIST_RE.search(bullets.get("GitHub release", "")),
            {
                f"v{version}"
                for version in PUBLISHED_VERSIONS
                if version != PUBLISH_PYPI_LATEST
            },
        ),
    ):
        observed_versions = (
            {
                token.strip("`")
                for token in re.split(r", (?:and )?| and ", match["versions"])
            }
            if match
            else set()
        )
        for version in sorted(expected_versions - observed_versions):
            misses.append(
                f"Section 7 item 1's {PUBLISH_READ_HEADING} {surface} does not name "
                f"published release `{version}`"
            )
        for version in sorted(observed_versions - expected_versions):
            misses.append(
                f"Section 7 item 1's {PUBLISH_READ_HEADING} {surface} names "
                f"unexpected published release `{version}`"
            )
    absence = UNPUBLISHED_STATEMENT_RE.search(bullets.get("PyPI", ""))
    if absence is None or absence.groups() != UNPUBLISHED_VERSIONS:
        misses.append(
            f"Section 7 item 1's {PUBLISH_READ_HEADING} should say that "
            f"`{UNPUBLISHED_VERSIONS[0]}` and `{UNPUBLISHED_VERSIONS[1]}` "
            "were not published"
        )

    newer_runs = [
        version
        for version in klt_run_versions(block)
        if version_key(version) > version_key(PUBLISH_PYPI_LATEST)
    ]
    if newer_runs:
        versions = ", ".join(f"`klt` {version}" for version in newer_runs)
        misses.append(
            f"Section 7 item 1's {PUBLISH_READ_HEADING} records a run on "
            f"{versions}, newer than PyPI's latest ({PUBLISH_PYPI_LATEST}); "
            "refresh the release read"
        )

    pin_match = PIN_IN_UPDATE_RE.search(block)
    if not pin_match:
        misses.append(
            f"Section 7 item 1's {PUBLISH_READ_HEADING} does not state the "
            "layout pin as `klayout-tools==<version>`"
        )
    elif layout_pin is None:
        misses.append("layout/requirements.txt carries no `klayout-tools==` pin")
    elif pin_match.group(1) != layout_pin:
        misses.append(
            f"Section 7 item 1's {PUBLISH_READ_HEADING} states "
            f"`klayout-tools=={pin_match.group(1)}` but layout/requirements.txt "
            f"pins `klayout-tools=={layout_pin}`"
        )
    return misses


def later_update_fixture() -> str:
    return (
        f"    **Update ({LATER_READ_ON}): the tag read above is one bump behind.**\n"
        f"    Tag `{LATER_NEWEST_TAG}` (`{LATER_NEWEST_TAG_COMMIT}`) was\n"
        f"    committed {LATER_NEWEST_TAG_COMMITTED_AT}.\n"
        "\n"
        f"    - **PyPI.** PyPI's `klayout-tools` latest is still `{PYPI_LATEST}`.\n"
        f"    - **GitHub release.** `releases/latest` is still `{RELEASE_LATEST}`.\n"
        f"    - **GitHub tags.** The newest tag is now `{LATER_NEWEST_TAG}`. It\n"
        "      has no published release and no PyPI distribution.\n"
        "\n"
        "    **What this does not change.** `layout/requirements.txt` still pins\n"
        "    `klayout-tools==0.6.0`.\n"
    )


def latest_update_fixture() -> str:
    return (
        f"    **Update ({LATEST_READ_ON}): the tag read above is two tags behind.**\n"
        f"    Tag `{LATEST_NEWEST_TAG}` (`{LATEST_NEWEST_TAG_COMMIT}`) was\n"
        f"    committed at {LATEST_NEWEST_TAG_COMMITTED_AT}, above\n"
        f"    `{LATEST_PRIOR_TAG}` (`{LATEST_PRIOR_TAG_COMMIT}`).\n"
        "\n"
        f"    - **PyPI.** PyPI's `klayout-tools` latest is still `{PYPI_LATEST}`.\n"
        f"    - **GitHub release.** `releases/latest` is still `{RELEASE_LATEST}`.\n"
        f"    - **GitHub tags.** The newest tag is now `{LATEST_NEWEST_TAG}`. It\n"
        "      has no published release and no PyPI distribution.\n"
        "\n"
        "    **What this does not change.** `layout/requirements.txt` still pins\n"
        "    `klayout-tools==0.6.0`.\n"
    )


def publish_update_fixture() -> str:
    sibling_releases = ", ".join(f"`v{version}`" for version in PUBLISHED_VERSIONS[:-1])
    return (
        f"    **{PUBLISH_READ_HEADING}: the release read above went stale.**\n"
        f"    PyPI uploaded {', '.join(PUBLISHED_VERSIONS)}.\n"
        "\n"
        f"    - **PyPI.** PyPI's `klayout-tools` latest is `{PUBLISH_PYPI_LATEST}`; its wheel\n"
        f"      was uploaded {PUBLISH_PYPI_WHEEL_UPLOADED_AT}. The file lists\n"
        f"      no {UNPUBLISHED_VERSIONS[0]} or {UNPUBLISHED_VERSIONS[1]}.\n"
        f"    - **GitHub release.** `releases/latest` is `{PUBLISH_RELEASE_LATEST}`, published\n"
        f"      {PUBLISH_RELEASE_PUBLISHED_AT}. {sibling_releases}\n"
        "      have published releases as well.\n"
        f"    - **GitHub tags.** The newest tag is still `{PUBLISH_RELEASE_LATEST}`\n"
        f"      (`{LATEST_NEWEST_TAG_COMMIT}`). It now has a published release and a PyPI\n"
        "      distribution.\n"
        "\n"
        "    **What this does not change.** `layout/requirements.txt` still pins\n"
        "    `klayout-tools==0.6.0`.\n"
    )


def with_tag_reads(*updates: str) -> str:
    """The base fixture with each dated tag-read update appended to item 1."""
    text = proposal_fixture()
    for update in updates:
        text = text.replace(
            "2. **Sample rate is not re-derived.**\n",
            update + "2. **Sample rate is not re-derived.**\n",
        )
    return text


def proposal_fixture(update_block: str | None = None) -> str:
    if update_block is None:
        update_block = (
            f"    **Update ({READ_ON}): the release read above is stale.**\n"
            "    The December 10 diagnostic at the head of this item ran on\n"
            f"    {PYPI_LATEST}.\n"
            "\n"
            f"    - **PyPI.** PyPI's `klayout-tools` latest is `{PYPI_LATEST}`; its wheel\n"
            f"      was uploaded {PYPI_WHEEL_UPLOADED_AT}.\n"
            f"    - **GitHub release.** `releases/latest` is `{RELEASE_LATEST}`, published\n"
            f"      {RELEASE_PUBLISHED_AT}.\n"
            f"    - **GitHub tags.** The newest tag is `{NEWEST_TAG}`\n"
            f"      (`{NEWEST_TAG_COMMIT}`).\n"
            "\n"
            "    **What this does not change.** `layout/requirements.txt` still pins\n"
            "    `klayout-tools==0.6.0`.\n"
            "    DR-031 records the same hinted request on two builds. "
            "`klt` 0.6.0 dropped the hint and reported 66 errors. Only\n"
            "    `klt` 0.10.0 applied the hint and matched with zero errors.\n"
        )
    return (
        "## 7. Open items\n"
        "\n"
        "1. **Top-level layout.**\n"
        "\n"
        "   The December 10 diagnostic reused the December 3 extraction. "
        "With KLayout 0.30.12, klt\n"
        "   0.10.0 reported 66 errors on the original request.\n"
        "\n"
        "    **Update (2026-12-04): residue.**\n"
        "\n"
        "    **What this does not change.** 0.8.0 has been on PyPI since\n"
        "    2026-10-24T15:40:48Z, and PyPI's latest\n"
        "    is 0.9.2 (2026-11-14T07:48:37Z).\n"
        "\n"
        f"{update_block}"
        "\n"
        "2. **Sample rate is not re-derived.**\n"
    )


class TestProposalKltReleaseGate(unittest.TestCase):
    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_klt_release_gate(proposal_fixture(), "0.6.0"), [])

    def test_stale_release_read_without_the_update_fails(self) -> None:
        misses = check_klt_release_gate(proposal_fixture(""), "0.6.0")
        self.assertEqual(len(misses), 2, misses)
        self.assertIn("PyPI's latest is 0.9.2", misses[0])
        self.assertIn(f"no Update ({READ_ON}) release read", misses[1])

    def test_stale_release_read_beside_the_update_fails(self) -> None:
        bad = proposal_fixture().replace(
            f"PyPI's `klayout-tools` latest is `{PYPI_LATEST}`",
            "PyPI's `klayout-tools` latest is `0.9.2`",
        )
        misses = check_klt_release_gate(bad, "0.6.0")
        self.assertEqual(len(misses), 2, misses)
        self.assertIn("PyPI's latest is 0.9.2", misses[0])
        self.assertIn(f"does not name {PYPI_LATEST} as", misses[1])

    def test_newer_run_added_to_the_diagnostic_fails(self) -> None:
        for result in (
            "klt 0.10.4 reports 66 errors.",
            "`klayout-tools 0.10.4` reproduced the 66-error control.",
            "The flow was re-run under the pinned `klt 0.10.4`.",
        ):
            with self.subTest(result=result):
                bad = proposal_fixture().replace(
                    "original request.", f"original request. {result}"
                )
                misses = check_klt_release_gate(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("`klt` 0.10.4", misses[0])
                self.assertIn("refresh the release read", misses[0])

    def test_diagnostic_on_a_release_newer_than_the_read_fails(self) -> None:
        text = proposal_fixture()
        for original, newer in (
            ("0.10.0 reported", "0.10.4 reported"),
            ("ran on\n    0.10.0", "ran on\n    0.10.4"),
            ("0.6.0 dropped", "0.10.4 dropped"),
            ("0.10.0 applied", "0.10.4 applied"),
        ):
            with self.subTest(original=original):
                self.assertEqual(text.count(original), 1)
                bad = text.replace(original, newer)
                misses = check_klt_release_gate(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("records a run on `klt` 0.10.4", misses[0])

    def test_missing_opening_diagnostic_is_reported(self) -> None:
        text = proposal_fixture().replace(
            "The December 10 diagnostic reused", "We reused"
        )
        self.assertEqual(
            check_klt_release_gate(text, "0.6.0"),
            ["Section 7 item 1 is missing the December 10 diagnostic paragraph"],
        )

    def test_runs_in_other_passages_are_out_of_scope(self) -> None:
        text = proposal_fixture()
        for anchor, new_passage in (
            ("1. **Top-level layout.**", "An earlier run"),
            ("**Update (2026-12-04): residue.**", "An older update"),
            ("2. **Sample rate is not re-derived.**", "Another item"),
            (
                "matched with zero errors.",
                "**Update (2026-12-16, later): another read.**",
            ),
        ):
            with self.subTest(anchor=anchor):
                self.assertEqual(text.count(anchor), 1)
                changed = text.replace(
                    anchor,
                    f"{anchor}\n\n    {new_passage} — klt 0.10.4 reported 66 errors.",
                )
                self.assertEqual(check_klt_release_gate(changed, "0.6.0"), [])

    def test_newer_tag_mention_does_not_count_as_a_run(self) -> None:
        tag_only = proposal_fixture().replace(
            f"(`{NEWEST_TAG_COMMIT}`).",
            f"(`{NEWEST_TAG_COMMIT}`, klayout-tools {NEWEST_TAG[1:]}).",
        )
        self.assertEqual(check_klt_release_gate(tag_only, "0.6.0"), [])

    def test_run_result_and_tag_description_in_each_location(self) -> None:
        proposal = proposal_fixture()
        for anchor in (
            f"was uploaded {PYPI_WHEEL_UPLOADED_AT}.",
            f"{RELEASE_PUBLISHED_AT}.",
            f"(`{NEWEST_TAG_COMMIT}`).",
            "`klayout-tools==0.6.0`.",
        ):
            self.assertEqual(proposal.count(anchor), 1)
            for sentence, is_run in (
                ("klt 0.10.4 reported 66 errors.", True),
                ("The newest tag is v0.10.4 (klayout-tools 0.10.4).", False),
            ):
                with self.subTest(anchor=anchor, sentence=sentence):
                    text = proposal.replace(anchor, f"{anchor} {sentence}")
                    misses = check_klt_release_gate(text, "0.6.0")
                    if is_run:
                        self.assertEqual(len(misses), 1, misses)
                        self.assertIn("records a run on `klt` 0.10.4", misses[0])
                    else:
                        self.assertEqual(misses, [])

    def test_older_dated_reads_do_not_fail(self) -> None:
        dated = proposal_fixture().replace(
            "    **Update (2026-12-04): residue.**",
            "    **Update (2026-09-24): gate.** PyPI's `klayout-tools` package still\n"
            "    tops out at 0.6.0, and PyPI still gives `0.6.0` as the latest\n"
            "    `klayout-tools`.\n"
            "\n"
            "    **Update (2026-12-04): residue.**",
        )
        self.assertEqual(check_klt_release_gate(dated, "0.6.0"), [])

    def test_missing_surface_fact_fails(self) -> None:
        for _, _, fact in SURFACE_FIELDS:
            with self.subTest(fact=fact):
                bad = proposal_fixture().replace(fact, "undated", 1)
                misses = check_klt_release_gate(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"`{fact}`", misses[0])

    def test_transposed_surface_facts_fail(self) -> None:
        for first, second in (
            (RELEASE_LATEST, NEWEST_TAG),
            (PYPI_WHEEL_UPLOADED_AT, RELEASE_PUBLISHED_AT),
        ):
            with self.subTest(first=first, second=second):
                bad = (
                    proposal_fixture()
                    .replace(first, "<swap>")
                    .replace(second, first)
                    .replace("<swap>", second)
                )
                misses = check_klt_release_gate(bad, "0.6.0")
                self.assertEqual(len(misses), 2, misses)
                self.assertTrue(any(f"`{first}`" in miss for miss in misses), misses)
                self.assertTrue(any(f"`{second}`" in miss for miss in misses), misses)

    def test_tag_version_elsewhere_in_the_bullet_does_not_count(self) -> None:
        bad = (
            proposal_fixture()
            .replace(
                f"The newest tag is `{NEWEST_TAG}`",
                "The newest tag is `v0.10.3`",
            )
            .replace(
                f"(`{NEWEST_TAG_COMMIT}`).",
                f"(`{NEWEST_TAG_COMMIT}`), above `{NEWEST_TAG}`.",
            )
        )
        misses = check_klt_release_gate(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"`{NEWEST_TAG}` in the GitHub tags bullet", misses[0])

    def test_update_without_the_pin_fails(self) -> None:
        bad = proposal_fixture().replace("`klayout-tools==0.6.0`", "the 0.6.0 pin")
        misses = check_klt_release_gate(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not state the layout pin", misses[0])

    def test_pin_disagreeing_with_requirements_fails(self) -> None:
        misses = check_klt_release_gate(proposal_fixture(), "0.8.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(
            "klayout-tools==0.6.0` but layout/requirements.txt pins", misses[0]
        )
        self.assertIn("`klayout-tools==0.8.0`", misses[0])

    def test_missing_requirements_pin_fails(self) -> None:
        misses = check_klt_release_gate(proposal_fixture(), None)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("carries no `klayout-tools==` pin", misses[0])

    def test_update_in_another_item_does_not_count(self) -> None:
        moved = proposal_fixture("").replace(
            "2. **Sample rate is not re-derived.**\n",
            "2. **Sample rate is not re-derived.**\n"
            f"    **Update ({READ_ON}): the release read.** PyPI's `klayout-tools`\n"
            f"    latest is `{PYPI_LATEST}`, and `layout/requirements.txt` pins\n"
            "    `klayout-tools==0.6.0`.\n",
        )
        misses = check_klt_release_gate(moved, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"no Update ({READ_ON}) release read", misses[0])

    def test_commented_out_read_is_ignored(self) -> None:
        commented = proposal_fixture().replace(
            f"    - **PyPI.** PyPI's `klayout-tools` latest is `{PYPI_LATEST}`;",
            f"    <!-- PyPI's `klayout-tools` latest is `{PYPI_LATEST}`; -->\n"
            "    - **PyPI.**",
        )
        misses = check_klt_release_gate(commented, "0.6.0")
        self.assertEqual(len(misses), 2, misses)
        self.assertIn("PyPI's latest is 0.9.2", misses[0])
        self.assertIn(f"does not name {PYPI_LATEST} as", misses[1])

    def test_read_layout_pin(self) -> None:
        self.assertEqual(
            read_layout_pin("foo==1\nklayout-tools==0.6.0\nbar==2\n"), "0.6.0"
        )
        self.assertIsNone(read_layout_pin("klayout-tools==0.6.0  # pinned\nfoo==1\n"))


class TestProposalKltTagRead(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = proposal_fixture().replace(
            "2. **Sample rate is not re-derived.**\n",
            later_update_fixture() + "2. **Sample rate is not re-derived.**\n",
        )
        self.check = check_klt_tag_read

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(self.check(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_release_gate(self.fixture, "0.6.0"), [])

    def test_earlier_tag_read_must_also_name_the_complete_release(self) -> None:
        bad = self.fixture.replace(
            f"latest is still `{PYPI_LATEST}`",
            f"latest is still `{PYPI_LATEST}.post1`",
        )
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("in the PyPI bullet", misses[0])

    def test_missing_update_fails(self) -> None:
        self.assertEqual(
            self.check(proposal_fixture(), "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATER_READ_ON}) tag read"],
        )

    def test_stale_tag_fails(self) -> None:
        bad = self.fixture.replace(
            f"Tag `{LATER_NEWEST_TAG}`", f"Tag `{NEWEST_TAG}`"
        ).replace(f"now `{LATER_NEWEST_TAG}`", f"now `{NEWEST_TAG}`")
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 2, misses)
        self.assertIn(f"should name tag `{LATER_NEWEST_TAG}`", misses[0])
        self.assertIn(f"`{LATER_NEWEST_TAG}` in the GitHub tags bullet", misses[1])

    def test_wrong_commit_fails(self) -> None:
        bad = self.fixture.replace(
            f"(`{LATER_NEWEST_TAG_COMMIT}`)", f"(`{NEWEST_TAG_COMMIT}`)"
        )
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"(`{LATER_NEWEST_TAG_COMMIT}`)`", misses[0])

    def test_missing_or_wrong_commit_time_fails(self) -> None:
        for value in ("earlier", "2000-01-01T00:00:00Z"):
            with self.subTest(value=value):
                bad = self.fixture.replace(LATER_NEWEST_TAG_COMMITTED_AT, value)
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(LATER_NEWEST_TAG_COMMITTED_AT, misses[0])

    def test_missing_release_statement_fails(self) -> None:
        bad = self.fixture.replace(
            "has no published release and no PyPI distribution", "is unreleased"
        )
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("has no published release and no PyPI distribution", misses[0])

    def test_transposed_surface_facts_fail(self) -> None:
        for first, second in (
            (PYPI_LATEST, RELEASE_LATEST),
            (RELEASE_LATEST, LATER_NEWEST_TAG),
        ):
            with self.subTest(first=first):
                bad = (
                    self.fixture.replace(first, "<swap>")
                    .replace(second, first)
                    .replace("<swap>", second)
                )
                misses = [
                    miss for miss in self.check(bad, "0.6.0") if "should report" in miss
                ]
                self.assertEqual(len(misses), 2, misses)
                self.assertTrue(any(f"`{first}`" in miss for miss in misses))
                self.assertTrue(any(f"`{second}`" in miss for miss in misses))

    def test_run_on_a_later_release_fails(self) -> None:
        bad = self.fixture.replace(
            "has no published release and no PyPI distribution.",
            "has no published release and no PyPI distribution. klt 0.10.5 reported 66 errors.",
        )
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("records a run on `klt` 0.10.5", misses[0])

    def test_pin_disagreement_fails(self) -> None:
        misses = self.check(self.fixture, "0.8.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(
            "klayout-tools==0.6.0` but layout/requirements.txt pins", misses[0]
        )
        unpinned = proposal_fixture().replace(
            "2. **Sample rate is not re-derived.**\n",
            later_update_fixture().replace("`klayout-tools==0.6.0`", "the pin")
            + "2. **Sample rate is not re-derived.**\n",
        )
        self.assertNotEqual(unpinned, self.fixture)
        misses = self.check(unpinned, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not state the layout pin", misses[0])

    def test_update_in_another_item_does_not_count(self) -> None:
        moved = proposal_fixture().replace(
            "2. **Sample rate is not re-derived.**\n",
            "2. **Sample rate is not re-derived.**\n" + later_update_fixture(),
        )
        self.assertEqual(
            self.check(moved, "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATER_READ_ON}) tag read"],
        )


class TestProposalKltLatestTagRead(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = with_tag_reads(later_update_fixture(), latest_update_fixture())
        self.check = check_klt_latest_tag_read

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(self.check(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_tag_read(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_release_gate(self.fixture, "0.6.0"), [])

    def test_missing_update_fails(self) -> None:
        self.assertEqual(
            self.check(with_tag_reads(later_update_fixture()), "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATEST_READ_ON}) tag read"],
        )

    def test_the_latest_read_does_not_replace_the_earlier_one(self) -> None:
        only_latest = with_tag_reads(latest_update_fixture())
        self.assertEqual(self.check(only_latest, "0.6.0"), [])
        self.assertEqual(
            check_klt_tag_read(only_latest, "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATER_READ_ON}) tag read"],
        )

    def test_stale_tag_fails(self) -> None:
        bad = self.fixture.replace(
            f"Tag `{LATEST_NEWEST_TAG}`", f"Tag `{LATER_NEWEST_TAG}`"
        ).replace(f"now `{LATEST_NEWEST_TAG}`", f"now `{LATER_NEWEST_TAG}`")
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 2, misses)
        self.assertIn(f"should name tag `{LATEST_NEWEST_TAG}`", misses[0])
        self.assertIn(f"`{LATEST_NEWEST_TAG}` in the GitHub tags bullet", misses[1])

    def test_wrong_commit_fails(self) -> None:
        bad = self.fixture.replace(
            f"Tag `{LATEST_NEWEST_TAG}` (`{LATEST_NEWEST_TAG_COMMIT}`)",
            f"Tag `{LATEST_NEWEST_TAG}` (`{LATEST_PRIOR_TAG_COMMIT}`)",
        )
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"(`{LATEST_NEWEST_TAG_COMMIT}`)`", misses[0])

    def test_missing_or_wrong_commit_time_fails(self) -> None:
        for value in ("earlier", "2000-01-01T00:00:00Z", "2026-12-20T12:05:30Z"):
            with self.subTest(value=value):
                bad = self.fixture.replace(LATEST_NEWEST_TAG_COMMITTED_AT, value)
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(LATEST_NEWEST_TAG_COMMITTED_AT, misses[0])

    def test_prior_tag_cannot_be_omitted_or_rewritten(self) -> None:
        for prior in (
            "",
            f"`{LATER_NEWEST_TAG}` (`{LATER_NEWEST_TAG_COMMIT}`",
            f"`{LATEST_PRIOR_TAG}` (`{LATER_NEWEST_TAG_COMMIT}`",
            f"`{LATEST_NEWEST_TAG}` (`{LATEST_PRIOR_TAG_COMMIT}`",
        ):
            with self.subTest(prior=prior):
                bad = self.fixture.replace(
                    f"`{LATEST_PRIOR_TAG}` (`{LATEST_PRIOR_TAG_COMMIT}`)", prior
                )
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(
                    f"should name tag `{LATEST_PRIOR_TAG}` "
                    f"(`{LATEST_PRIOR_TAG_COMMIT}`) as the one below",
                    misses[0],
                )

    def test_missing_release_statement_fails(self) -> None:
        # Both tag-read updates carry the statement; drop it from the later one.
        head, _, tail = self.fixture.rpartition(
            "has no published release and no PyPI distribution"
        )
        bad = head + "is unreleased" + tail
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("has no published release and no PyPI distribution", misses[0])

    def test_transposed_surface_facts_fail(self) -> None:
        for first, second in (
            (PYPI_LATEST, RELEASE_LATEST),
            (RELEASE_LATEST, LATEST_NEWEST_TAG),
        ):
            with self.subTest(first=first):
                head, _, tail = self.fixture.rpartition(
                    f"    **Update ({LATEST_READ_ON})"
                )
                block = tail.replace(first, "<swap>")
                block = block.replace(second, first).replace("<swap>", second)
                bad = head + f"    **Update ({LATEST_READ_ON})" + block
                self.assertNotEqual(bad, self.fixture)
                misses = [
                    miss for miss in self.check(bad, "0.6.0") if "should report" in miss
                ]
                self.assertEqual(len(misses), 2, misses)
                self.assertTrue(any(f"`{first}`" in miss for miss in misses))
                self.assertTrue(any(f"`{second}`" in miss for miss in misses))

    def test_run_on_a_later_release_fails(self) -> None:
        head, _, tail = self.fixture.rpartition(
            "has no published release and no PyPI distribution."
        )
        bad = (
            head
            + "has no published release and no PyPI distribution. "
            + f"klt {LATEST_NEWEST_TAG[1:]} reported 66 errors."
            + tail
        )
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"records a run on `klt` {LATEST_NEWEST_TAG[1:]}", misses[0])

    def test_pin_disagreement_fails(self) -> None:
        misses = self.check(self.fixture, "0.8.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(
            "klayout-tools==0.6.0` but layout/requirements.txt pins", misses[0]
        )
        unpinned = with_tag_reads(
            later_update_fixture(),
            latest_update_fixture().replace("`klayout-tools==0.6.0`", "the pin"),
        )
        self.assertNotEqual(unpinned, self.fixture)
        misses = self.check(unpinned, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not state the layout pin", misses[0])

    def test_update_in_another_item_does_not_count(self) -> None:
        moved = proposal_fixture().replace(
            "2. **Sample rate is not re-derived.**\n",
            "2. **Sample rate is not re-derived.**\n" + latest_update_fixture(),
        )
        self.assertEqual(
            self.check(moved, "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATEST_READ_ON}) tag read"],
        )


class TestProposalKltPublishRead(unittest.TestCase):
    def setUp(self) -> None:
        self.without = with_tag_reads(
            later_update_fixture(), latest_update_fixture()
        )
        self.fixture = with_tag_reads(
            later_update_fixture(), latest_update_fixture(), publish_update_fixture()
        )
        self.check = check_klt_publish_read

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(self.check(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_release_gate(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_tag_read(self.fixture, "0.6.0"), [])
        self.assertEqual(check_klt_latest_tag_read(self.fixture, "0.6.0"), [])

    def test_missing_update_fails(self) -> None:
        self.assertEqual(
            self.check(self.without, "0.6.0"),
            [f"Section 7 item 1 has no {PUBLISH_READ_HEADING} release read"],
        )
        self.assertEqual(check_klt_release_gate(self.without, "0.6.0"), [])

    def test_a_newer_claim_without_the_read_fails(self) -> None:
        head, _, tail = self.without.rpartition("latest is still `0.10.0`")
        claimed = head + "latest is `0.10.9`" + tail
        self.assertNotEqual(claimed, self.without)
        misses = check_klt_release_gate(claimed, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("PyPI's latest is 0.10.9", misses[0])
        self.assertIn(f"the {READ_ON} read found {PYPI_LATEST}", misses[0])

    def test_the_late_read_does_not_replace_the_earlier_ones(self) -> None:
        only_late = with_tag_reads(publish_update_fixture())
        self.assertEqual(self.check(only_late, "0.6.0"), [])
        self.assertEqual(
            check_klt_latest_tag_read(only_late, "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATEST_READ_ON}) tag read"],
        )
        self.assertEqual(
            check_klt_tag_read(only_late, "0.6.0"),
            [f"Section 7 item 1 has no Update ({LATER_READ_ON}) tag read"],
        )

    def test_stale_pypi_latest_fails(self) -> None:
        head, _, tail = self.fixture.rpartition(f"latest is `{PUBLISH_PYPI_LATEST}`")
        bad = head + f"latest is still `{PYPI_LATEST}`" + tail
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"`{PUBLISH_PYPI_LATEST}` in the PyPI bullet", misses[0])
        misses = check_klt_release_gate(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"PyPI's latest is {PYPI_LATEST}", misses[0])
        self.assertIn(
            f"the {PUBLISH_READ_HEADING} read found {PUBLISH_PYPI_LATEST}",
            misses[0],
        )

    def test_wrong_upload_or_publish_time_fails(self) -> None:
        for fact in (PUBLISH_PYPI_WHEEL_UPLOADED_AT, PUBLISH_RELEASE_PUBLISHED_AT):
            with self.subTest(fact=fact):
                bad = self.fixture.replace(fact, "undated")
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"`{fact}`", misses[0])

    def test_wrong_release_latest_fails(self) -> None:
        bad = self.fixture.replace(
            f"`releases/latest` is `{PUBLISH_RELEASE_LATEST}`, published",
            f"`releases/latest` is `{RELEASE_LATEST}`, published",
        )
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(
            f"`{PUBLISH_RELEASE_LATEST}` in the GitHub release bullet", misses[0]
        )

    def test_wrong_tag_or_commit_fails(self) -> None:
        for original, wrong in (
            (
                f"The newest tag is still `{PUBLISH_RELEASE_LATEST}`",
                f"The newest tag is still `{LATEST_PRIOR_TAG}`",
            ),
            (
                f"(`{LATEST_NEWEST_TAG_COMMIT}`). It now has",
                f"(`{LATEST_PRIOR_TAG_COMMIT}`). It now has",
            ),
        ):
            with self.subTest(wrong=wrong):
                bad = self.fixture.replace(original, wrong)
                self.assertNotEqual(bad, self.fixture)
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)

    def test_missing_release_statement_fails(self) -> None:
        bad = self.fixture.replace(
            "It now has a published release and a PyPI", "It is available"
        )
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("now has a published release and a PyPI distribution", misses[0])

    def test_missing_published_version_fails(self) -> None:
        for versions, surface in (
            (PUBLISHED_VERSIONS, "PyPI upload list"),
            (
                tuple(f"`v{version}`" for version in PUBLISHED_VERSIONS[:-1]),
                "GitHub release list",
            ),
        ):
            for token in versions:
                with self.subTest(token=token, surface=surface):
                    original = f", {token}" if token == versions[-1] else f"{token}, "
                    bad = self.fixture.replace(original, "", 1)
                    self.assertNotEqual(bad, self.fixture)
                    misses = self.check(bad, "0.6.0")
                    self.assertEqual(len(misses), 1, misses)
                    self.assertIn(surface, misses[0])
                    version = token.strip("`")
                    self.assertIn(f"published release `{version}`", misses[0])

    def test_each_source_must_name_the_exact_published_versions(self) -> None:
        for token, replacement, surface in (
            ("0.10.5, ", "0.10.6, ", "PyPI upload list"),
            ("0.10.5, ", "0.10.5, 0.10.7, ", "PyPI upload list"),
            ("0.10.5, ", "0.10.5rc1, ", "PyPI upload list"),
            ("`v0.10.5`, ", "`v0.10.6`, ", "GitHub release list"),
            ("`v0.10.5`, ", "`v0.10.5`, `v0.10.7`, ", "GitHub release list"),
            ("`v0.10.5`, ", "`v0.10.5.post1`, ", "GitHub release list"),
        ):
            with self.subTest(replacement=replacement):
                bad = self.fixture.replace(token, replacement, 1)
                self.assertNotEqual(bad, self.fixture)
                misses = self.check(bad, "0.6.0")
                self.assertTrue(misses)
                self.assertTrue(all(surface in miss for miss in misses), misses)

    def test_complete_pypi_latest_version_is_checked(self) -> None:
        for suffix in ("rc1", ".post1", ".dev1", "+local", "0"):
            for quote in ("", "`"):
                with self.subTest(suffix=suffix, quote=quote):
                    bad = self.fixture.replace(
                        f"latest is `{PUBLISH_PYPI_LATEST}`",
                        f"latest is {quote}{PUBLISH_PYPI_LATEST}{suffix}{quote}",
                    )
                    self.assertNotEqual(bad, self.fixture)
                    misses = self.check(bad, "0.6.0")
                    self.assertEqual(len(misses), 1, misses)
                    self.assertIn("in the PyPI bullet", misses[0])
                    misses = check_klt_release_gate(bad, "0.6.0")
                    self.assertTrue(
                        any(PUBLISH_PYPI_LATEST + suffix in miss for miss in misses),
                        misses,
                    )

    def test_another_claim_cannot_hide_behind_the_correct_latest_read(self) -> None:
        bad = self.fixture + "\nPyPI's latest is 0.10.9rc1.\n"
        self.assertEqual(self.check(bad, "0.6.0"), [])
        misses = check_klt_release_gate(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("0.10.9rc1", misses[0])

    def test_complete_absent_versions_are_checked(self) -> None:
        for original, wrong in (
            ("0.10.6", "0x10x6"),
            ("0.10.7", "0.10.70"),
            ("0.10.7", "0x10x7"),
            ("0.10.7", "0.10.7rc1"),
            ("0.10.7", "0.10.7.post1"),
        ):
            with self.subTest(wrong=wrong):
                bad = self.fixture.replace(original, wrong, 1)
                self.assertNotEqual(bad, self.fixture)
                misses = self.check(bad, "0.6.0")
                self.assertEqual(len(misses), 1, misses)
                self.assertIn("were not published", misses[0])

    def test_missing_absence_statement_fails(self) -> None:
        statement = f"no {UNPUBLISHED_VERSIONS[0]} or {UNPUBLISHED_VERSIONS[1]}"
        bad = self.fixture.replace(statement, "no gaps")
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("were not published", misses[0])

    def test_transposed_surface_facts_fail(self) -> None:
        first, second = PUBLISH_PYPI_WHEEL_UPLOADED_AT, PUBLISH_RELEASE_PUBLISHED_AT
        bad = (
            self.fixture.replace(first, "<swap>")
            .replace(second, first)
            .replace("<swap>", second)
        )
        self.assertNotEqual(bad, self.fixture)
        misses = [
            miss for miss in self.check(bad, "0.6.0") if "should report" in miss
        ]
        self.assertEqual(len(misses), 2, misses)

    def test_run_on_a_later_release_fails(self) -> None:
        head, _, tail = self.fixture.rpartition("distribution.")
        bad = head + "distribution. klt 0.10.10 reported 66 errors." + tail
        self.assertNotEqual(bad, self.fixture)
        misses = self.check(bad, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("records a run on `klt` 0.10.10", misses[0])
        self.assertEqual(check_klt_release_gate(bad, "0.6.0"), [])

    def test_a_run_on_the_read_release_is_not_a_later_release(self) -> None:
        head, _, tail = self.fixture.rpartition("distribution.")
        bad = head + f"distribution. `klt` {PUBLISH_PYPI_LATEST} reported 66 errors."
        bad += tail
        self.assertNotEqual(bad, self.fixture)
        self.assertEqual(self.check(bad, "0.6.0"), [])

    def test_pin_disagreement_fails(self) -> None:
        misses = self.check(self.fixture, "0.8.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(
            "klayout-tools==0.6.0` but layout/requirements.txt pins", misses[0]
        )
        unpinned = with_tag_reads(
            later_update_fixture(),
            latest_update_fixture(),
            publish_update_fixture().replace("`klayout-tools==0.6.0`", "the pin"),
        )
        self.assertNotEqual(unpinned, self.fixture)
        misses = self.check(unpinned, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("does not state the layout pin", misses[0])

    def test_update_in_another_item_does_not_count(self) -> None:
        moved = proposal_fixture().replace(
            "2. **Sample rate is not re-derived.**\n",
            "2. **Sample rate is not re-derived.**\n" + publish_update_fixture(),
        )
        self.assertEqual(
            self.check(moved, "0.6.0"),
            [f"Section 7 item 1 has no {PUBLISH_READ_HEADING} release read"],
        )
        misses = check_klt_release_gate(moved, "0.6.0")
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("PyPI's latest is 0.10.9", misses[0])


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_the_2026_12_15_release_read(self) -> None:
        proposal = PROPOSAL_PATH.read_text(encoding="utf-8")
        pin = read_layout_pin(LAYOUT_REQUIREMENTS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(check_klt_release_gate(proposal, pin), [])
        self.assertEqual(check_klt_tag_read(proposal, pin), [])
        self.assertEqual(check_klt_latest_tag_read(proposal, pin), [])

    def test_the_real_proposal_records_the_2026_12_20_publish_read(self) -> None:
        proposal = PROPOSAL_PATH.read_text(encoding="utf-8")
        pin = read_layout_pin(LAYOUT_REQUIREMENTS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(check_klt_publish_read(proposal, pin), [])
        self.assertEqual(check_klt_release_gate(proposal, pin), [])


if __name__ == "__main__":
    unittest.main()
