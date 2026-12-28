"""The #811 replay runners' shared predecessor-record parsing (issue #1370).

`parse_record_id()`, `record_field()` and `section()` were four byte-identical
copies across the replay runners, and a fifth runner forwarded to one of
them. They now have one home, sim/harness/evidence.py, beside the record-ID
scheme and the Environment bullet format they read back. These tests pin what
matters about that move: what the shared definitions accept and refuse (the
behaviour every copy had), and that each replay runner binds those same
definitions instead of a private copy.

PDK-free: stdlib only, no `klt`, no fleet.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
for _entry in (
    SIM_DIR,
    SIM_DIR / "comparator-decision",
    SIM_DIR / "sampling-acquisition-settling",
    SIM_DIR / "sampling-cdac-handoff",
    SIM_DIR / "top-plate-cpar",
):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

from comparator_campaigns import noise_replay  # noqa: E402
from harness import evidence  # noqa: E402
import acquisition_replay  # noqa: E402
import handoff_end_of_sample_replay  # noqa: E402
import handoff_replay  # noqa: E402
import run_top_plate_cpar  # noqa: E402

#: Two committed record IDs, as a `--supersedes` argument carries them.
RECORD = "20260824-231304-144edeb"
OTHER = "20261001-135431-7487784"

#: Every replay runner that resolves a `--supersedes` predecessor, and the
#: name under which each binds the labeled-field and section readers.
RUNNERS = {
    "comparator noise": (noise_replay, "record_field", "section"),
    "acquisition settling": (acquisition_replay, "record_field", "section"),
    "cdac handoff": (handoff_replay, "record_field", "section"),
    "handoff end-of-sample": (handoff_end_of_sample_replay, "record_field", "section"),
    "top-plate capacitance": (run_top_plate_cpar, "_record_field", "_section"),
}

RECORD_TEXT = (
    "# Record x\n"
    "\n"
    "- **Record ID**: x\n"
    "\n"
    "## Environment\n"
    "\n"
    "- PDK: a\n"
    "\n"
    "### Worker\n"
    "\n"
    "- host: h\n"
    "\n"
    "## Result\n"
    "\n"
    "body line\n"
    "## Result (detail)\n"
    "\n"
    "more\n"
    "\n"
    "## Files\n"
    "\n"
    "- f\n"
)


class TestParseRecordId(unittest.TestCase):
    def test_bare_id_path_and_link_forms_are_accepted(self):
        forms = (
            RECORD,
            f"`{RECORD}`",
            f"records/{RECORD}.md",
            f"`records/{RECORD}.md`",
            f"[records/{RECORD}.md]({RECORD}.md)",
            f"[`records/{RECORD}.md`]({RECORD}.md)",
            f"[records/{RECORD}.md](records/{RECORD}.md)",
            f"[`records/{RECORD}.md`](records/{RECORD}.md)",
        )
        for form in forms:
            with self.subTest(form=form):
                self.assertEqual(evidence.parse_record_id(form), RECORD)

    def test_trailing_qualifier_is_dropped_from_every_form(self):
        for form in (
            RECORD,
            f"`{RECORD}`",
            f"records/{RECORD}.md",
            f"[`records/{RECORD}.md`]({RECORD}.md)",
        ):
            with self.subTest(form=form):
                self.assertEqual(evidence.parse_record_id(f"{form} -- a trailing note"), RECORD)

    def test_malformed_references_are_refused(self):
        forms = (
            "",
            "   ",
            "20260824",
            f"records/{RECORD}",
            f"{RECORD}.md",
            f"records/records/{RECORD}.md",
            f"records/x/y.md",
            f"records/{RECORD}.txt",
            f"records/{RECORD}.md extra",
            f"records/{RECORD.upper()}.md",
            "x -- " + RECORD,
        )
        for form in forms:
            with self.subTest(form=form):
                with self.assertRaises(ValueError):
                    evidence.parse_record_id(form)

    def test_a_link_whose_text_and_target_disagree_is_refused(self):
        forms = (
            f"[records/{RECORD}.md]({OTHER}.md)",
            f"[`records/{RECORD}.md`](records/{OTHER}.md)",
            f"[records/{OTHER}.md]({RECORD}.md)",
            f"[{RECORD}.md]({RECORD}.md)",
            f"[records/{RECORD}.md]",
        )
        for form in forms:
            with self.subTest(form=form):
                with self.assertRaises(ValueError):
                    evidence.parse_record_id(form)

    def test_the_grammar_is_the_shared_record_id_scheme(self):
        self.assertEqual(evidence.RECORD_ID_RE.pattern, r"\d{8}-\d{6}-[0-9a-f]{7,}")


class TestRecordField(unittest.TestCase):
    def test_bold_and_plain_bullets_both_match(self):
        self.assertEqual(evidence.record_field(RECORD_TEXT, "Record ID"), "x")
        self.assertEqual(evidence.record_field(RECORD_TEXT, "PDK"), "a")
        self.assertEqual(evidence.record_field(RECORD_TEXT, "host"), "h")

    def test_absent_label_is_none(self):
        self.assertIsNone(evidence.record_field(RECORD_TEXT, "Claim"))

    def test_label_matches_exactly(self):
        text = "- PDK root: /opt/pdk\n- PDK: sky130A\n"
        self.assertEqual(evidence.record_field(text, "PDK"), "sky130A")
        self.assertIsNone(evidence.record_field(text, "PD"))

    def test_label_metacharacters_are_literal(self):
        label = "Baseline deck sha256 (`tt_27C_1.80V`)"
        self.assertEqual(evidence.record_field(f"- {label}: `sha`\n", label), "`sha`")
        self.assertIsNone(evidence.record_field("- PXD: 1\n", "P.D"))

    def test_first_line_wins_and_value_is_stripped(self):
        self.assertEqual(evidence.record_field("- **Supersedes**: a\n- Supersedes: b\n", "Supersedes"), "a")
        self.assertEqual(evidence.record_field("- Claim:   spaced  \n", "Claim"), "spaced")

    def test_an_empty_value_is_none(self):
        self.assertIsNone(evidence.record_field("- Claim: \n", "Claim"))

    def test_only_an_unindented_bullet_matches(self):
        self.assertIsNone(evidence.record_field("  - PDK: nested\n", "PDK"))
        self.assertIsNone(evidence.record_field("prose - PDK: inline\n", "PDK"))


class TestSection(unittest.TestCase):
    def test_body_runs_to_the_next_level_two_heading(self):
        self.assertEqual(evidence.section(RECORD_TEXT, "Files"), "\n\n- f\n")
        self.assertEqual(evidence.section(RECORD_TEXT, "Result"), "\n\nbody line")
        self.assertEqual(evidence.section(RECORD_TEXT, "Result (detail)"), "\n\nmore\n")

    def test_a_level_three_heading_is_not_a_boundary(self):
        self.assertEqual(evidence.section(RECORD_TEXT, "Environment"), "\n\n- PDK: a\n\n### Worker\n\n- host: h\n")

    def test_title_is_a_prefix_and_the_rest_of_the_heading_stays(self):
        self.assertEqual(evidence.section(RECORD_TEXT, "Res"), "ult\n\nbody line")
        self.assertEqual(evidence.section(RECORD_TEXT, "Result ("), "detail)\n\nmore\n")

    def test_an_absent_title_yields_the_empty_body(self):
        self.assertEqual(evidence.section(RECORD_TEXT, "Nope"), "")


class TestReplayRunnersBindTheSharedDefinitions(unittest.TestCase):
    def test_each_runner_resolves_to_the_harness_definitions(self):
        for name, (module, field_name, section_name) in RUNNERS.items():
            with self.subTest(runner=name):
                self.assertIs(module.parse_record_id, evidence.parse_record_id)
                self.assertIs(getattr(module, field_name), evidence.record_field)
                self.assertIs(getattr(module, section_name), evidence.section)

    def test_no_runner_keeps_a_private_record_id_pattern(self):
        for name, (module, _field_name, _section_name) in RUNNERS.items():
            with self.subTest(runner=name):
                self.assertFalse(hasattr(module, "_RECORD_ID_RE"))

    def test_every_runner_still_reads_its_predecessor_through_them(self):
        text = (
            "# Record x\n\n- **Record ID**: x\n\n## Environment\n\n- PDK: a\n"
            "- DUT netlist sha256: `sha`\n\n## Result\n\nr\n"
        )
        for name, (module, field_name, section_name) in RUNNERS.items():
            with self.subTest(runner=name):
                field = getattr(module, field_name)
                self.assertEqual(module.parse_record_id(f"`records/{RECORD}.md` -- note"), RECORD)
                self.assertEqual(field(getattr(module, section_name)(text, "Environment"), "PDK"), "a")


if __name__ == "__main__":
    unittest.main()
