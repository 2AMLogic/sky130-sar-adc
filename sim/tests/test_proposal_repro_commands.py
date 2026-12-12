"""Guard the Section 4 reproduction instructions in the Chipalooza proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` Section 4's "Reproducing this table"
subsection tells a reviewer how to re-run the evidence cited in the spec table.
Since PR #140 (2026-09-05), those lines claimed that
``python3 sim/run_corners.py --list`` enumerates the cited corner-run
experiments, that ``python3 sim/monte_carlo.py --list`` enumerates the Monte
Carlo campaigns for the ENOB and INL/DNL rows, and that
``docs/environment-setup.md`` alone suffices for every cited record.

In reality, both ``--list`` commands call ``sim.harness.testbench.experiments()``
and print only directories carrying ``sim/<exp>/testbench/tb.json`` -- the two
harness self-tests (``harness-corner-smoke`` and ``mc-smoke``) -- while all 18
ADC characterization ``sim/`` campaigns use per-campaign drivers, ``layout/``
flows bootstrap through ``layout/README.md``, analog PEX runs use
``layout/*/pex/run_pex.py``, and ``klt yield`` envelopes pin their environment
in ``sim/yield-requirements.txt``.

This test guards those cold-start reproduction claims against the live tree
without adding a 39th ``check_*`` function to the frozen citation gate
(``docs/citation-gate.md``). Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

REPO_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = REPO_ROOT / "sim"
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness import testbench

PROPOSAL_PATH = REPO_ROOT / "docs" / "chipalooza" / "challenge-4-proposal.md"
COVERAGE_JSON_PATH = REPO_ROOT / "sim" / "spec-coverage.json"

SECTION_4_RE = re.compile(
    r"^##[ \t]+4\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)", re.MULTILINE | re.DOTALL
)
REPRO_SUBSECTION_RE = re.compile(
    r"^###[ \t]+Reproducing this table\b[^\n]*\n(.*?)(?=^#{1,3}[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SIM_RECORD_RE = re.compile(r"sim/([a-z0-9-]+)/records/")
LAYOUT_REPORT_RE = re.compile(r"layout/([a-z0-9-]+)/reports/")
HARNESS_LIST_CMD_RE = re.compile(r"sim/(?:run_corners|monte_carlo)\.py\s+--list\b")
FALSE_ENUM_CLAIM_RE = re.compile(
    r"\b(?:enumerates?|lists?)\s+(?:all\s+)?(?:the\s+)?"
    r"(?:corner-run|Monte\s+Carlo|ENOB|INL|DNL)\b",
    re.IGNORECASE,
)
PYTHON_SCRIPT_CMD_RE = re.compile(
    r"\bpython3(?:\s+-[A-Za-z]+)*\s+([A-Za-z0-9_./-]+\.py)(?=\s|$)"
)
SDF_DRIVERS = {
    "digital-sta": "sim/digital-sta/bin/run-sdf.py",
    "digital-functional": "sim/digital-functional/bin/run-sdf-record.py",
}


def section_4_body(proposal_text: str) -> str:
    cleaned = STRIP_COMMENTS_AND_FENCES_RE.sub(" ", proposal_text)
    match = SECTION_4_RE.search(cleaned)
    if not match:
        raise AssertionError("proposal has no visible Section 4 (`## 4. ...`)")
    return match.group(1)


def section_4_table(proposal_text: str) -> str:
    body = section_4_body(proposal_text)
    repro_match = REPRO_SUBSECTION_RE.search(body)
    head = body[: repro_match.start()] if repro_match else body
    rows = [
        line
        for line in head.splitlines()
        if line.startswith("|")
        and not line.startswith("| Parameter ")
        and not re.fullmatch(r"\|(?:\s*:?-{2,}:?\s*\|)+", line.strip())
    ]
    if not rows:
        raise AssertionError("Section 4 contains no specification table rows")
    return "\n".join(rows)


def reproducing_subsection(proposal_text: str) -> str:
    body = section_4_body(proposal_text)
    match = REPRO_SUBSECTION_RE.search(body)
    if not match:
        raise AssertionError(
            "Section 4 has no visible `### Reproducing this table` subsection"
        )
    return match.group(1)


def cited_sim_campaigns(table_text: str) -> set[str]:
    return set(SIM_RECORD_RE.findall(table_text))


def cited_layout_blocks(table_text: str) -> set[str]:
    return set(LAYOUT_REPORT_RE.findall(table_text))


def indexed_sim_campaigns(coverage: dict) -> set[str]:
    campaigns: set[str] = set()
    for row in coverage.get("rows", []):
        for bench in row.get("benches", []):
            for rec in bench.get("records", []):
                match = SIM_RECORD_RE.search(rec)
                if match:
                    campaigns.add(match.group(1))
    return campaigns


def _sentences_with_harness_list(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z`\[])", flat)
    return [s for s in sentences if HARNESS_LIST_CMD_RE.search(s)]


def assert_repro_instructions_match_repo(
    proposal_text: str,
    repo_root: Path,
    harness_experiments: list[str],
    coverage: dict,
) -> None:
    table = section_4_table(proposal_text)
    repro = reproducing_subsection(proposal_text)

    s4_sim = cited_sim_campaigns(table)
    s4_layout = cited_layout_blocks(table)
    indexed_sim = indexed_sim_campaigns(coverage)
    harness_set = set(harness_experiments)
    unlisted = sorted(s4_sim - harness_set)

    for sentence in _sentences_with_harness_list(repro):
        if unlisted and FALSE_ENUM_CLAIM_RE.search(sentence):
            raise AssertionError(
                "Section 4 `Reproducing this table` claims "
                "`sim/run_corners.py --list` or `sim/monte_carlo.py --list` "
                "enumerates the cited corner-run or Monte Carlo campaigns, "
                f"but {len(unlisted)} cited sim/ campaign(s) have no "
                f"testbench/tb.json manifest ({', '.join(unlisted[:5])}...)"
            )
        missing_exps = [exp for exp in sorted(harness_set) if exp not in sentence]
        if unlisted and missing_exps:
            raise AssertionError(
                "Section 4 `Reproducing this table` cites a harness `--list` "
                "command without naming every manifest-backed experiment it "
                f"actually prints: missing {', '.join(missing_exps)}"
            )

    if s4_sim & indexed_sim:
        if "sim/spec-coverage.md" not in repro:
            raise AssertionError(
                "Section 4 cites sim/ campaigns indexed in sim/spec-coverage.json "
                "but `Reproducing this table` does not point readers to "
                "`sim/spec-coverage.md`"
            )
        if not (repo_root / "sim" / "spec-coverage.md").is_file():
            raise AssertionError(
                "`sim/spec-coverage.md` referenced by `Reproducing this table` "
                "does not exist"
            )

    scripts: set[str] = set()
    for snippet in re.findall(r"`([^`]+)`", repro):
        if re.fullmatch(r"sim/[A-Za-z0-9_./-]+\.py", snippet):
            scripts.add(snippet)
        scripts.update(PYTHON_SCRIPT_CMD_RE.findall(snippet))
    for script in sorted(scripts):
        if not (repo_root / script).is_file():
            raise AssertionError(f"Referenced Python script `{script}` does not exist")

    for campaign, driver in SDF_DRIVERS.items():
        if campaign in s4_sim and driver not in scripts:
            raise AssertionError(f"Missing digital SDF driver `{driver}`")

    non_spice_s4 = sorted(s4_sim - indexed_sim - harness_set - SDF_DRIVERS.keys())
    for campaign in non_spice_s4:
        if f"sim/{campaign}/" not in repro:
            raise AssertionError(
                f"Section 4 cites `sim/{campaign}/` outside "
                "sim/spec-coverage.json's rows, but `Reproducing this table` "
                f"names no runner or doc under `sim/{campaign}/`"
            )

    if s4_layout:
        if "layout/README.md" not in repro:
            raise AssertionError(
                "Section 4 cites `layout/` flow records, but "
                "`Reproducing this table` does not reference `layout/README.md`"
            )
        if not (repo_root / "layout" / "README.md").is_file():
            raise AssertionError("`layout/README.md` does not exist")
        for block in sorted(s4_layout):
            flow_script = f"layout/{block}/bin/run-flow.sh"
            if (repo_root / flow_script).is_file() and flow_script not in repro:
                raise AssertionError(
                    f"Section 4 cites `layout/{block}/` reports, but "
                    f"`Reproducing this table` does not name `{flow_script}`"
                )
            pex_script = f"layout/{block}/pex/run_pex.py"
            if (repo_root / pex_script).is_file() and pex_script not in repro:
                raise AssertionError(
                    f"Section 4 cites `layout/{block}/` with a PEX driver, "
                    f"but `Reproducing this table` does not name `{pex_script}`"
                )

    if "yield-reports/" in table:
        if "sim/yield-requirements.txt" not in repro:
            raise AssertionError(
                "Section 4 cites `yield-reports/` envelopes, but "
                "`Reproducing this table` does not reference "
                "`sim/yield-requirements.txt`"
            )
        if not (repo_root / "sim" / "yield-requirements.txt").is_file():
            raise AssertionError("`sim/yield-requirements.txt` does not exist")


class TestProposalReproInstructions(unittest.TestCase):
    """Fixture assertions verifying each failure mode bites."""

    COVERAGE: ClassVar[dict] = {
        "rows": [
            {
                "spec_row": "INL / DNL",
                "benches": [
                    {
                        "records": [
                            "sim/cdac-array-transfer/records/20261001-124049-5207381.md"
                        ]
                    }
                ],
            },
            {
                "spec_row": "ENOB",
                "benches": [
                    {
                        "records": [
                            "sim/enob-estimate/records/20261008-233032-8bc3d1f.md"
                        ]
                    }
                ],
            },
        ]
    }
    HARNESS_EXPS: ClassVar[list[str]] = ["harness-corner-smoke", "mc-smoke"]

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for rel in [
            "sim/spec-coverage.md",
            "sim/yield-requirements.txt",
            "sim/run_corners.py",
            "sim/monte_carlo.py",
            "sim/report/generate.py",
            "sim/cdac-array-transfer/run_mc.py",
            "sim/enob-estimate/run_enob.py",
            "sim/digital-sta/bin/run-sdf.py",
            "sim/digital-functional/bin/run-sdf-record.py",
            "sim/digital-functional/bin/run-record.py",
            "layout/README.md",
            "layout/cdac-array/bin/run-flow.sh",
            "layout/cdac-array/pex/run_pex.py",
        ]:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# stub\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _doc(self, repro_body: str) -> str:
        return (
            "## 4. Target specification\n\n"
            "| Parameter | Target | Status | Verdict | Source |\n"
            "|---|---|---|---|---|\n"
            "| Corners | grid | RATIFIED | MET | "
            "`sim/harness-corner-smoke/records/20260814-020959-98d9186.md`, "
            "`sim/mc-smoke/records/20260814-021002-98d9186.md` |\n"
            "| INL / DNL | <= 2 LSB | DRAFT | Informational | "
            "`sim/cdac-array-transfer/records/20261001-124049-5207381.md`, "
            "`sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json` |\n"
            "| ENOB | > 7.5 bit | DRAFT | Informational | "
            "`sim/enob-estimate/records/20261008-233032-8bc3d1f.md` |\n"
            "| Post-layout | bar | — | UNMET | "
            "`layout/cdac-array/reports/20261027-193302-4433671f/record.md`, "
            "`sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md`, "
            "`sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md` |\n\n"
            "### Reproducing this table\n\n"
            f"{repro_body}\n"
        )

    def _valid_repro(self) -> str:
        return (
            "Schematic SPICE campaigns use `docs/environment-setup.md` and "
            "the per-bench commands indexed in `sim/spec-coverage.md` "
            "including `sim/cdac-array-transfer/run_mc.py` and "
            "`sim/enob-estimate/run_enob.py` "
            "(with `sim/yield-requirements.txt` for `klt yield`). "
            "`python3 sim/run_corners.py --list` and "
            "`python3 sim/monte_carlo.py --list` list only the two "
            "manifest-backed harness self-tests (`harness-corner-smoke` and "
            "`mc-smoke`). "
            "Read SDF results under `sim/digital-sta/runs/sta-id/` and "
            "`sim/digital-functional/runs/functional-id/`.\n"
            "- Digital SDF runs use `sim/digital-sta/bin/run-sdf.py` and "
            "`sim/digital-functional/bin/run-sdf-record.py`.\n"
            "Layout flows follow `layout/README.md` via "
            "`layout/cdac-array/bin/run-flow.sh`, and analog PEX uses "
            "`layout/cdac-array/pex/run_pex.py`. "
            "Check freshness with `python3 sim/report/generate.py --check`."
        )

    def test_accurate_reproduction_instructions_pass(self) -> None:
        assert_repro_instructions_match_repo(
            self._doc(self._valid_repro()),
            self.root,
            self.HARNESS_EXPS,
            self.COVERAGE,
        )

    def test_pre_fix_false_list_enumeration_claim_is_rejected(self) -> None:
        stale = (
            "Every citation above is re-runnable from a clean clone with the "
            "PDK installed, per `docs/environment-setup.md`. "
            "`python3 sim/run_corners.py --list` enumerates the corner-run "
            "experiments cited; `python3 sim/monte_carlo.py --list` enumerates "
            "the Monte Carlo campaigns (ENOB/INL/DNL rows). " + self._valid_repro()
        )
        with self.assertRaises(AssertionError) as caught:
            assert_repro_instructions_match_repo(
                self._doc(stale),
                self.root,
                self.HARNESS_EXPS,
                self.COVERAGE,
            )
        self.assertIn("testbench/tb.json", str(caught.exception))

    def test_harness_list_mention_must_name_all_actual_experiments(
        self,
    ) -> None:
        repro = self._valid_repro().replace("`mc-smoke`", "the smoke suite")
        with self.assertRaises(AssertionError) as caught:
            assert_repro_instructions_match_repo(
                self._doc(repro),
                self.root,
                self.HARNESS_EXPS,
                self.COVERAGE,
            )
        self.assertIn("mc-smoke", str(caught.exception))

    def test_missing_spec_coverage_index_fails(self) -> None:
        repro = self._valid_repro().replace("sim/spec-coverage.md", "sim/README.md")
        with self.assertRaises(AssertionError) as caught:
            assert_repro_instructions_match_repo(
                self._doc(repro),
                self.root,
                self.HARNESS_EXPS,
                self.COVERAGE,
            )
        self.assertIn("sim/spec-coverage.md", str(caught.exception))

    def test_archive_paths_do_not_replace_digital_runners(self) -> None:
        repro = "\n".join(
            line
            for line in self._valid_repro().splitlines()
            if not line.startswith("- Digital SDF")
        )
        with self.assertRaisesRegex(AssertionError, "sim/digital-"):
            assert_repro_instructions_match_repo(
                self._doc(repro), self.root, self.HARNESS_EXPS, self.COVERAGE
            )

    def test_zero_delay_runner_does_not_replace_sdf_runner(self) -> None:
        repro = self._valid_repro().replace(
            "bin/run-sdf-record.py", "bin/run-record.py"
        )
        with self.assertRaisesRegex(AssertionError, "run-sdf-record"):
            assert_repro_instructions_match_repo(
                self._doc(repro), self.root, self.HARNESS_EXPS, self.COVERAGE
            )

    def test_bare_driver_paths_must_exist(self) -> None:
        for runner in (
            "sim/cdac-array-transfer/run_mc.py",
            "sim/enob-estimate/run_enob.py",
            "sim/digital-sta/bin/run-sdf.py",
            "sim/digital-functional/bin/run-sdf-record.py",
        ):
            with self.subTest(runner=runner):
                typo = str(Path(runner).with_name("missing.py"))
                repro = self._valid_repro().replace(runner, typo)
                with self.assertRaisesRegex(AssertionError, re.escape(typo)):
                    assert_repro_instructions_match_repo(
                        self._doc(repro), self.root, self.HARNESS_EXPS, self.COVERAGE
                    )

    def test_missing_layout_readme_or_scripts_fails(self) -> None:
        for needle in (
            "layout/README.md",
            "layout/cdac-array/bin/run-flow.sh",
            "layout/cdac-array/pex/run_pex.py",
        ):
            with self.subTest(omitted=needle):
                repro = self._valid_repro().replace(needle, "other/file.txt")
                with self.assertRaises(AssertionError) as caught:
                    assert_repro_instructions_match_repo(
                        self._doc(repro),
                        self.root,
                        self.HARNESS_EXPS,
                        self.COVERAGE,
                    )
                self.assertIn(needle, str(caught.exception))

    def test_missing_yield_requirements_fails(self) -> None:
        repro = self._valid_repro().replace(
            "sim/yield-requirements.txt", "layout/requirements.txt"
        )
        with self.assertRaises(AssertionError) as caught:
            assert_repro_instructions_match_repo(
                self._doc(repro),
                self.root,
                self.HARNESS_EXPS,
                self.COVERAGE,
            )
        self.assertIn("sim/yield-requirements.txt", str(caught.exception))

    def test_nonexistent_python_script_in_command_fails(self) -> None:
        repro = self._valid_repro() + " Run `python3 sim/does_not_exist.py --check`."
        with self.assertRaises(AssertionError) as caught:
            assert_repro_instructions_match_repo(
                self._doc(repro),
                self.root,
                self.HARNESS_EXPS,
                self.COVERAGE,
            )
        self.assertIn("sim/does_not_exist.py", str(caught.exception))


class TestLiveTree(unittest.TestCase):
    """Live-tree check graded by CI."""

    def test_the_real_proposal_repro_instructions_match_the_tree(self) -> None:
        coverage = json.loads(COVERAGE_JSON_PATH.read_text())
        assert_repro_instructions_match_repo(
            PROPOSAL_PATH.read_text(),
            REPO_ROOT,
            testbench.experiments(),
            coverage,
        )


if __name__ == "__main__":
    unittest.main()
