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

TIMESTAMP = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\b"
SURFACE_FIELDS = (
    ("PyPI", rf"\bwheel was uploaded `?{TIMESTAMP}", PYPI_WHEEL_UPLOADED_AT),
    ("GitHub release", r"`releases/latest` is `([^`]+)`", RELEASE_LATEST),
    ("GitHub release", rf"\bpublished `?{TIMESTAMP}", RELEASE_PUBLISHED_AT),
    ("GitHub tags", r"\bThe newest tag is `([^`]+)`", NEWEST_TAG),
    ("GitHub tags", r"\bThe newest tag is `[^`]+` \(`([^`]+)`", NEWEST_TAG_COMMIT),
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
    r"(?:still\s+)?\*{0,2}`?(\d+\.\d+\.\d+)",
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


def release_update_blocks(item_body: str) -> list[str]:
    headings = list(RELEASE_UPDATE_HEADING_RE.finditer(item_body))
    blocks: list[str] = []
    for index, heading in enumerate(headings):
        if heading.group(1) != READ_ON:
            continue
        end = (
            headings[index + 1].start() if index + 1 < len(headings) else len(item_body)
        )
        blocks.append(item_body[heading.start() : end])
    return blocks


def read_layout_pin(requirements_text: str) -> str | None:
    match = LAYOUT_PIN_LINE_RE.search(requirements_text)
    return match.group(1) if match else None


def check_klt_release_gate(proposal_text: str, layout_pin: str | None) -> list[str]:
    visible = visible_text(proposal_text)
    misses: list[str] = []

    claims = pypi_latest_claims(visible)
    newest_claim = max(claims, key=version_key) if claims else None
    if newest_claim != PYPI_LATEST:
        misses.append(
            "the newest release the document calls PyPI's latest is "
            f"{newest_claim or 'none'}; the {READ_ON} read found {PYPI_LATEST}"
        )

    item_1 = section_7_item_1(visible)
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


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_records_the_2026_12_15_release_read(self) -> None:
        misses = check_klt_release_gate(
            PROPOSAL_PATH.read_text(encoding="utf-8"),
            read_layout_pin(LAYOUT_REQUIREMENTS_PATH.read_text(encoding="utf-8")),
        )
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
