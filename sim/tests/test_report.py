"""Unit tests for sim/report/generate.py (issue #30, T1 item 8: aggregated
characterization report). No ngspice/PDK required -- pure text/filesystem
logic, mirroring sim/tests/test_harness.py's PDK-free unit-test convention.

Covers the two acceptance criteria that are directly mechanically checkable:

- "Freshness is mechanical": find_superseding_sibling()/check_freshness()
  must detect a record that a sibling's own Supersedes field names, using a
  synthetic fixture directory (independent of this repo's real sim/ state,
  so this test cannot pass by accident just because nothing is stale today).
- "covering every ratified spec row": every Parameter row in
  spec/target-spec.md's own Target table must appear in
  sim/report/manifest.ROWS -- this is the guard against a future spec-table
  edit silently going un-aggregated.

Also regression-tests that the committed docs/characterization-report.md is
exactly what sim/report/generate.py would currently produce (the same check
`npm run check:report` runs in CI), so `test:unit` catches drift too.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))

from report import generate, manifest, plots, supersession  # noqa: E402


class TestExtractField(unittest.TestCase):
    def test_extracts_simple_field(self):
        text = "- **Record ID**: 20260101-000000-abcdef1\n- **Overall**: PASS\n"
        self.assertEqual(generate.extract_field(text, "Record ID"), "20260101-000000-abcdef1")
        self.assertEqual(generate.extract_field(text, "Overall"), "PASS")

    def test_missing_field_returns_none(self):
        text = "- **Record ID**: 20260101-000000-abcdef1\n"
        self.assertIsNone(generate.extract_field(text, "Overall"))

    def test_field_name_with_parens_is_escaped(self):
        text = "- **Measured value(s)**: achieved ENOB = 8.491 bit\n"
        self.assertEqual(
            generate.extract_field(text, "Measured value(s)"),
            "achieved ENOB = 8.491 bit",
        )


class TestFindSupersedingSibling(unittest.TestCase):
    """Synthetic records/ directory -- does not touch this repo's real sim/
    state, so a future real supersession event cannot silently make this
    test start (or stop) exercising the code path it's checking."""

    def _write(
        self, records_dir: Path, record_id: str, supersedes: str = "(none)", pad: bool = False
    ) -> Path:
        """`pad` renders the field as `- **Supersedes** : ...`, with a space
        before the colon -- the same replacement, in a spacing variant the
        plot gate's field reader already accepted."""
        records_dir.mkdir(parents=True, exist_ok=True)
        path = records_dir / f"{record_id}.md"
        path.write_text(
            f"# Record {record_id}\n\n"
            f"- **Record ID**: {record_id}\n"
            "- **Claim**: synthetic fixture record, not real evidence\n"
            "- **Overall**: PASS\n"
            f"- **Supersedes**{' ' if pad else ''}: {supersedes}\n"
        )
        return path

    def test_no_superseder_returns_none(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            self._write(records_dir, "20260102-000000-bbbbbbb")  # unrelated, does not supersede
            self.assertIsNone(generate.find_superseding_sibling(old))

    def test_detects_direct_superseder(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            newer = self._write(
                records_dir, "20260102-000000-bbbbbbb", supersedes="20260101-000000-aaaaaaa"
            )
            found = generate.find_superseding_sibling(old)
            self.assertEqual(found, newer)

    def test_detects_superseder_when_whitespace_precedes_the_colon(self):
        """Issue #1298: `- **Supersedes** : old` names the same replacement
        as the canonical line. The report's own lookup used to require the
        colon straight after the bold name, so this line superseded a cited
        record as far as the plot gate was concerned and left the report
        citing it."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            newer = self._write(
                records_dir,
                "20260102-000000-bbbbbbb",
                supersedes="20260101-000000-aaaaaaa",
                pad=True,
            )
            self.assertEqual(generate.find_superseding_sibling(old), newer)

    def test_falls_back_to_the_filename_stem_when_the_record_states_no_id(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = records_dir / "20260101-000000-aaaaaaa.md"
            old.parent.mkdir(parents=True)
            old.write_text("# A record that states no Record ID field\n\n- **Overall**: PASS\n")
            newer = self._write(
                records_dir, "20260102-000000-bbbbbbb", supersedes="20260101-000000-aaaaaaa"
            )
            self.assertEqual(generate.find_superseding_sibling(old), newer)

    def test_returns_the_first_sorted_match_when_two_siblings_supersede_it(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            self._write(
                records_dir, "20260103-000000-ccccccc", supersedes="20260101-000000-aaaaaaa"
            )
            first = self._write(
                records_dir, "20260102-000000-bbbbbbb", supersedes="20260101-000000-aaaaaaa"
            )
            self.assertEqual(generate.find_superseding_sibling(old), first)

    def test_searches_only_the_records_own_directory(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "experiment" / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            elsewhere = Path(tmp) / "another-experiment" / "records"
            self._write(
                elsewhere, "20260102-000000-bbbbbbb", supersedes="20260101-000000-aaaaaaa"
            )
            self.assertIsNone(generate.find_superseding_sibling(old))

    def test_check_freshness_reports_stale_citation(self):
        """End-to-end through check_freshness() with a fabricated Row
        pointing at the synthetic fixture, proving the CI-facing entry
        point (not just the low-level helper) surfaces the problem.
        `REPO_ROOT / <absolute path>` collapses to the absolute path
        (stdlib pathlib join semantics), so an absolute fixture path works
        as a "sim_citations" entry without needing to monkeypatch
        generate.REPO_ROOT."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            self._write(
                records_dir, "20260102-000000-bbbbbbb", supersedes="20260101-000000-aaaaaaa"
            )
            fake_row = manifest.Row(
                id="fixture-row",
                spec_row="Fixture row",
                status="RATIFIED",
                conditions="n/a",
                verdict="n/a",
                notes="",
                sim_citations=(str(old),),
            )
            problems = generate.check_freshness(rows=(fake_row,))
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("superseded", problems[0])
            self.assertIn("fixture-row", problems[0])

    def test_check_freshness_reports_a_padded_supersession(self):
        """The CI-facing entry point, not just the lookup: a sibling whose
        `Supersedes` line carries a space before its colon is reported with
        the diagnostic a canonical one gets."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp) / "records"
            old = self._write(records_dir, "20260101-000000-aaaaaaa")
            newer = self._write(
                records_dir,
                "20260102-000000-bbbbbbb",
                supersedes="20260101-000000-aaaaaaa",
                pad=True,
            )
            fake_row = manifest.Row(
                id="fixture-row",
                spec_row="Fixture row",
                status="RATIFIED",
                conditions="n/a",
                verdict="n/a",
                notes="",
                sim_citations=(str(old),),
            )
            problems = generate.check_freshness(rows=(fake_row,))
            self.assertEqual(len(problems), 1, problems)
            self.assertEqual(
                problems[0],
                f"[fixture-row] {old} has been superseded by {newer} -- update the "
                "citation in sim/report/manifest.py.",
            )

    def test_check_freshness_reports_missing_citation(self):
        fake_row = manifest.Row(
            id="missing-row",
            spec_row="Missing row",
            status="RATIFIED",
            conditions="n/a",
            verdict="n/a",
            notes="",
            sim_citations=("sim/does-not-exist/records/nope.md",),
        )
        problems = generate.check_freshness(rows=(fake_row,))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("does not exist", problems[0])


class TestOneSupersedingLookup(unittest.TestCase):
    """Issue #1298: the characterization report and the summary-plot gate
    ask the same question -- "has a sibling record superseded this one?" --
    and must ask it of one lookup. They each carried a copy, and the copies
    read the `Supersedes` field with different syntax, so one replacement
    could be stale for a figure and fresh for the report."""

    def test_both_gates_call_the_same_lookup(self):
        from report import supersession  # noqa: PLC0415

        self.assertIs(supersession.find_superseding_sibling, generate.find_superseding_sibling)
        self.assertIs(supersession.find_superseding_sibling, plots.find_superseding_sibling)


class TestRequireChainHead(unittest.TestCase):
    """Issue #1403: the one guard a replay asks before it replaces a record
    -- once before it submits, once under the publication lock. Synthetic
    records/ directory, as in TestFindSupersedingSibling above; each replay's
    own suite drives the guard through its two check points."""

    OLD = "20260101-000000-aaaaaaa"
    NEW = "20260102-000000-bbbbbbb"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.records = Path(tmp.name) / "experiment" / "records"

    def _write(self, record_id: str, supersedes: str = "(none)", *, records: Path | None = None,
               field: str = "- **Supersedes**:") -> None:
        records = records or self.records
        records.mkdir(parents=True, exist_ok=True)
        (records / f"{record_id}.md").write_text(
            f"# Record {record_id}\n\n- **Record ID**: {record_id}\n{field} {supersedes}\n"
        )

    def test_a_record_no_sibling_supersedes_passes(self):
        self._write(self.OLD)
        self._write(self.NEW)  # unrelated: it replaces nothing
        self.assertIsNone(supersession.require_chain_head(self.records, self.OLD))

    def test_an_existing_successor_is_refused_by_name(self):
        self._write(self.OLD)
        self._write(self.NEW, supersedes=self.OLD)
        with self.assertRaises(ValueError) as caught:
            supersession.require_chain_head(self.records, self.OLD)
        self.assertEqual(
            str(caught.exception),
            f"Refusing to supersede {self.OLD}: {self.NEW}.md already does.",
        )

    def test_a_padded_supersedes_field_is_refused_too(self):
        self._write(self.OLD)
        self._write(self.NEW, supersedes=self.OLD, field="- **Supersedes** :")
        with self.assertRaisesRegex(ValueError, f"{self.NEW}.md already does"):
            supersession.require_chain_head(self.records, self.OLD)

    def test_the_first_sorted_successor_is_the_one_named(self):
        self._write(self.OLD)
        self._write("20260103-000000-ccccccc", supersedes=self.OLD)
        self._write(self.NEW, supersedes=self.OLD)
        with self.assertRaisesRegex(ValueError, f": {self.NEW}.md already does"):
            supersession.require_chain_head(self.records, self.OLD)

    def test_only_the_given_directory_is_searched(self):
        self._write(self.OLD)
        elsewhere = self.records.parent.parent / "another-experiment" / "records"
        self._write(self.NEW, supersedes=self.OLD, records=elsewhere)
        self.assertIsNone(supersession.require_chain_head(self.records, self.OLD))

    def test_a_record_that_replaces_nothing_needs_no_lookup(self):
        """An empty ID and `(none)` name no predecessor, so nothing is read
        -- not even a `records/` directory that does not exist."""
        for record_id in ("", "(none)"):
            with self.subTest(record_id=record_id):
                self.assertFalse(self.records.exists())
                self.assertIsNone(supersession.require_chain_head(self.records, record_id))

    def test_a_predecessor_with_no_record_file_raises_the_lookups_error(self):
        """The callers report an `OSError` as a predecessor they cannot
        replay; the guard does not turn a missing file into a pass."""
        self._write(self.NEW, supersedes=self.OLD)
        with self.assertRaises(FileNotFoundError):
            supersession.require_chain_head(self.records, self.OLD)


class TestManifestAgainstRealRepo(unittest.TestCase):
    """These touch the real repo state (unlike TestFindSupersedingSibling
    above) -- they are the "does the manifest still describe reality"
    regression tests."""

    def test_no_stale_citations_in_committed_manifest(self):
        problems = generate.check_freshness()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_target_table_row_is_covered(self):
        spec_path = REPO_ROOT / "spec" / "target-spec.md"
        text = spec_path.read_text()
        section = text.split("## Target table", 1)[1]
        section = section.split("\n## ", 1)[0]
        rows = []
        for line in section.splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not cells or cells[0] in ("Parameter", ""):
                continue
            if re.match(r"^-+$", cells[0].replace(" ", "")):
                continue
            rows.append(cells[0])
        self.assertTrue(rows, "failed to parse any rows out of spec/target-spec.md's Target table")

        manifest_rows = {row.spec_row for row in manifest.ROWS}
        missing = [r for r in rows if r not in manifest_rows]
        self.assertEqual(
            missing,
            [],
            f"spec/target-spec.md Target-table row(s) not covered by "
            f"sim/report/manifest.ROWS: {missing}",
        )

    def test_report_file_matches_generator_output(self):
        self.assertTrue(
            generate.REPORT_PATH.is_file(),
            f"{generate.REPORT_PATH} does not exist -- run "
            "`python3 sim/report/generate.py --write`",
        )
        committed = generate.REPORT_PATH.read_text()
        current = generate.render_report()
        self.assertEqual(
            committed,
            current,
            "docs/characterization-report.md is out of date -- run "
            "`python3 sim/report/generate.py --write` and commit the result",
        )

    def test_every_sim_citation_file_exists(self):
        for row in manifest.ROWS:
            for rel_path in row.sim_citations:
                self.assertTrue(
                    (REPO_ROOT / rel_path).is_file(), f"[{row.id}] missing citation {rel_path}"
                )
            for rel_path in row.layout_citations:
                self.assertTrue(
                    (REPO_ROOT / rel_path).is_file(),
                    f"[{row.id}] missing layout citation {rel_path}",
                )

    def test_gap_declared_rows_do_not_read_as_full_pass(self):
        """Issue #1021's AC: a row the coverage index declares `ratified-gap`
        (no ratified tolerance for its measured quantity) must not render a
        verdict that reads as an unqualified PASS -- the manifest's verdict
        has to carry the GAP statement so the aggregated report cannot
        restate an ungraded measurement as coverage."""
        index = json.loads((REPO_ROOT / "sim" / "spec-coverage.json").read_text())
        gap_rows = {
            row["parameter"]
            for row in index.get("rows", [])
            if row.get("claim_class") == "ratified-gap"
        }
        self.assertTrue(gap_rows, "no ratified-gap rows indexed -- stale test?")
        for row in manifest.ROWS:
            if row.spec_row not in gap_rows:
                continue
            self.assertIn(
                "GAP",
                row.verdict.upper(),
                f"[{row.id}] spec-coverage.json declares this row a gap but "
                f"manifest.py's verdict reads as a pass: {row.verdict!r}",
            )


if __name__ == "__main__":
    unittest.main()
