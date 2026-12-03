"""Guard the PDK-installer statement in the Chipalooza proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` Section 8 opens with a hand-kept
"Flow" bullet that tells a reader which tool fetches and pins the sky130A PDK.
It named **volare** from its first version (PR #140, 2026-09-05) until
2026-12-03. That was true when written: ``sim/pdk.json`` read
``install_command: volare enable --pdk sky130 c6d73a3...``. Commit ``7e426b55``
(issue #669, phase 1 of #668, 2026-10-15) re-pinned ``open_pdks`` to
``f6eeac7...`` and moved the installer with it -- the CI PDK install, the docs
and the harness search root all moved to ciel -- across 26 files, and the
proposal was not one of them. From that date the bullet pointed at
``docs/environment-setup.md`` and ``sim/pdk.json`` as its reference while both
described the tool it said to use.

Nothing noticed because nothing graded the sentence. The citation gate
resolves the two paths the clause cites and no word of the tool it names, and
that checker is frozen (operator ruling of 2026-11-10 on issue #820), so the
gate is this module, in the shape this repo established for hand-kept prose
(``sim/tests/test_readme_t1_count.py``, issue #911).

``sim/pdk.json`` is the source of truth and is read directly: the first token
of its ``install_command`` is the installer, never a name remembered here. The
unit of analysis is the document's machine-shaped claim -- the anchor phrase
``fetched and pinned via`` followed by a Markdown link whose label is the
installer, with free whitespace at every seam because the proposal hard-wraps
inside the phrase -- and every occurrence is graded, not only the first. A
deleted or reworded claim fails rather than disabling the gate, and a pin file
without an ``install_command`` fails loudly rather than leaving the statement
unguarded.

Per this repo's test convention the gate is proven to **bite on synthetic
fixtures**, not merely to agree with the live tree. It is PDK-free and
network-free (pure file reads).
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
PDK_JSON_PATH = REPO_ROOT / "sim" / "pdk.json"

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
    stated = stated_installers(proposal_text)
    if not stated:
        raise AssertionError(
            "the proposal states no 'fetched and pinned via [<name>](...)' "
            "claim; its PDK-installer statement is unguarded"
        )
    stale = sorted(set(stated) - {expected})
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
        """Keeping the anchor phrase but dropping the link is still no claim."""
        with self.assertRaises(AssertionError):
            assert_statement_matches_pin(
                "the sky130A PDK fetched and pinned via `ciel`\n", self.PIN
            )

    def test_every_claim_is_graded_not_only_the_first(self):
        text = self.bullet("ciel") + self.bullet("volare")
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
