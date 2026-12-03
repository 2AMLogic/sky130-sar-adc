"""Guard the PDK-installer statement in the Chipalooza proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` Section 8 opens with a hand-kept
"Flow" bullet that tells a reader which tool fetches and pins the sky130A PDK.
Commit ``7e426b55`` (2026-10-15) switched ``sim/pdk.json`` and
``docs/environment-setup.md`` to ciel while the proposal still named volare.

The citation gate checks the paths in the proposal. This test checks the
installer in the opening paragraph of the Section 8 Flow bullet against the
first word of the pin's ``install_command``. It also checks repeated installer
claims elsewhere in the prose. Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
PDK_JSON_PATH = REPO_ROOT / "sim" / "pdk.json"

# The proposal uses a numbered ATX heading and a top-level, bold Flow label.
# Read the instruction up to the next paragraph, list item or block quote.
SECTION_8 = re.compile(
    r"^##[ \t]+8\.[ \t]+[^\n]*\n(.*?)(?=^#{1,2}[ \t]|\Z)", re.M | re.S
)
FLOW_PARAGRAPH = re.compile(
    r"^[-*+] \*\*Flow\*\*:[^\n]*(?:\n  (?![-*+] |\d+[.)] |>)\S[^\n]*)*", re.M
)

# Ignore HTML comments, fenced examples and inline code when locating claims.
NON_PROSE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)"
    r"|(?<!`)(?P<span>`+)(?!`).*?(?<!`)(?P=span)(?!`)",
    re.M | re.S,
)
INSTALLER_CLAIM = re.compile(
    r"fetched\s+and\s+pinned\s+via\s+\[(?P<label>[^\]]+)\]\(([^)]*)\)"
)


def pinned_installer(pdk: dict) -> str:
    """Return the installer ``sim/pdk.json``'s ``install_command`` names.

    Fails loudly when the command is absent, not a string, or blank: a gate
    that quietly skipped would leave the proposal's statement unguarded.
    """
    command = pdk.get("install_command")
    if not isinstance(command, str) or not command.split():
        raise AssertionError(
            "sim/pdk.json states no `install_command`; the proposal's "
            "PDK-installer statement is unguarded"
        )
    return command.split()[0]


def stated_installers(proposal_text: str) -> list[str]:
    """Return the installer every claim phrase in ``proposal_text`` links to."""
    return [match.group("label") for match in INSTALLER_CLAIM.finditer(proposal_text)]


def assert_statement_matches_pin(proposal_text: str, pdk: dict) -> None:
    """Assert the proposal names the pinned installer, and names no other."""
    expected = pinned_installer(pdk)
    prose = NON_PROSE.sub(" ", proposal_text)
    section = SECTION_8.search(prose)
    flow = FLOW_PARAGRAPH.search(section.group(1)) if section else None
    if not flow or not stated_installers(flow.group()):
        raise AssertionError(
            "the Section 8 Flow bullet states no visible "
            "'fetched and pinned via [<name>](...)' claim"
        )
    stale = sorted(set(stated_installers(prose)) - {expected})
    if stale:
        named = ", ".join(repr(name) for name in stale)
        raise AssertionError(
            f"the proposal says the PDK is fetched and pinned via {named} but "
            f"sim/pdk.json's install_command names {expected!r}: the "
            "statement is stale"
        )


class TestInstallerStatement(unittest.TestCase):
    """Fixture assertions: each way the claim can lie must be reported.

    ``PIN`` is the live pin's own shape, abbreviated: the installer, its
    default root, and the retired tool surviving only as a fallback search
    root -- which is what let the old name stay plausible in prose.
    """

    PIN = {
        "install_command": "ciel enable --pdk-family sky130 -l sky130_fd_pr f6eeac7",
        "default_pdk_root": "~/.ciel",
        "fallback_pdk_roots": ["~/.volare"],
    }

    def bullet(self, name: str) -> str:
        return (
            "## 8. Licensing and EDA flow\n"
            "\n"
            "- **Flow**: fully open-source; the sky130A PDK fetched and pinned\n"
            f"  via [{name}](https://example.invalid/{name})\n"
            "  (`docs/environment-setup.md`, `sim/pdk.json`).\n"
        )

    def test_a_statement_naming_the_pinned_installer_passes(self):
        assert_statement_matches_pin(self.bullet("ciel"), self.PIN)

    def test_the_real_drift_is_reported(self):
        """volare against a ciel pin -- the exact defect, with its pin shape."""
        with self.assertRaises(AssertionError) as caught:
            assert_statement_matches_pin(self.bullet("volare"), self.PIN)
        message = str(caught.exception)
        self.assertIn("'volare'", message)
        self.assertIn("'ciel'", message)
        self.assertIn("install_command", message)

    def test_the_pinned_installer_is_read_from_the_pin_not_remembered(self):
        """A moved pin must move the gate: the same text fails once it moves."""
        text = self.bullet("ciel")
        assert_statement_matches_pin(text, self.PIN)
        moved = dict(self.PIN, install_command="volare enable --pdk sky130 abcdef1")
        with self.assertRaises(AssertionError):
            assert_statement_matches_pin(text, moved)

    def test_a_deleted_claim_is_not_a_way_to_pass(self):
        with self.assertRaises(AssertionError) as caught:
            assert_statement_matches_pin(
                "## 8. Licensing and EDA flow\n\n- **Flow**: fully open-source.\n",
                self.PIN,
            )
        self.assertIn("states no", str(caught.exception))

    def test_a_claim_whose_link_is_gone_is_not_a_way_to_pass(self):
        text = self.bullet("ciel").replace(
            "[ciel](https://example.invalid/ciel)", "`ciel`"
        )
        with self.assertRaisesRegex(AssertionError, "states no"):
            assert_statement_matches_pin(text, self.PIN)

    def test_the_flow_clause_must_be_visible(self):
        text = self.bullet("ciel")
        for opening, closing in [("<!--", "-->"), ("`", "`")]:
            with self.subTest(opening=opening):
                hidden = text.replace("fetched and", opening + "fetched and").replace(
                    "invalid/ciel)", "invalid/ciel)" + closing
                )
                with self.assertRaisesRegex(AssertionError, "states no"):
                    assert_statement_matches_pin(hidden, self.PIN)

    def test_only_the_section_8_flow_instruction_can_supply_the_claim(self):
        text = self.bullet("ciel")
        heading, _, flow = text.partition("\n\n")
        empty_flow = "- **Flow**: fully open-source."
        instruction = flow.removeprefix("- **Flow**: ")
        for misplaced in [
            text.replace("## 8.", "## 7."),
            text.replace("- **Flow**:", "- **License**:"),
            f"{heading}\n\n{empty_flow}\n\n## 9. Appendix\n\n{flow}",
            f"{heading}\n\n{empty_flow}\n\n  Historical wording: {instruction}",
            f"{heading}\n\n```markdown\n{flow}```\n",
        ]:
            with self.subTest(misplaced=misplaced):
                with self.assertRaisesRegex(AssertionError, "states no"):
                    assert_statement_matches_pin(misplaced, self.PIN)

    def test_every_claim_is_graded_not_only_the_first(self):
        text = (
            self.bullet("ciel")
            + "\n## 9. Appendix\n\n"
            + (
                "The sky130A PDK is fetched and pinned via [volare](https://example.invalid)."
            )
        )
        with self.assertRaises(AssertionError) as caught:
            assert_statement_matches_pin(text, self.PIN)
        self.assertIn("'volare'", str(caught.exception))

    def test_the_anchor_tolerates_a_wrap_at_any_of_its_words(self):
        unwrapped = "fetched and pinned via [ciel](https://example.invalid/ciel)"
        for index in range(1, 4):
            words = unwrapped.split(" ")
            wrapped = " ".join(words[:index]) + "\n  " + " ".join(words[index:])
            for text in (unwrapped, wrapped):
                with self.subTest(text=text):
                    self.assertEqual(stated_installers(text), ["ciel"])

    def test_a_pin_file_without_an_install_command_fails_loudly(self):
        for pdk in ({}, {"install_command": ""}, {"install_command": ["ciel"]}):
            with self.subTest(pdk=pdk):
                with self.assertRaises(AssertionError) as caught:
                    assert_statement_matches_pin(self.bullet("ciel"), pdk)
                self.assertIn("unguarded", str(caught.exception))


class TestLiveTree(unittest.TestCase):
    """The live pair, not a fixture: this is what CI actually grades."""

    def test_the_real_proposal_and_the_real_pin_agree(self):
        pdk = json.loads(PDK_JSON_PATH.read_text())
        assert_statement_matches_pin(PROPOSAL_PATH.read_text(), pdk)


if __name__ == "__main__":
    unittest.main()
