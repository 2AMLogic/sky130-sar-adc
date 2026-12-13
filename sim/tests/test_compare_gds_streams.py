"""Guard the stream comparison in the Chipalooza proposal's item 9 (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` item 9 used to say of each later
top-level ``sar_adc_top.gds`` that it was "not compared to the graded one",
the file ``erc-reports/LATEST`` last graded. Its 2026-12-13 update compares
them with ``docs/chipalooza/compare_gds_streams.py`` and quotes figures that
this module re-derives from three places:

- the cited ERC and layout records and the sha256 prefixes of their streams;
- the two records' own ``extract.json`` tables (reported device and net fields);
- the geometry itself (per-layer shape counts and areas), which needs the
  ``klayout`` module.

As with ``test_measure_metal_min_area.py``, CI's headless ``checks`` job runs
this module with ``layout/requirements.txt``'s ``klayout==`` pin installed in
a throwaway venv; ``npm run test:unit``'s klayout-free interpreter skips the
geometry classes and runs the rest. No PDK is needed: the comparison reads
committed GDS files and writes nothing.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
CHIPALOOZA_DIR = REPO_ROOT / "docs" / "chipalooza"
sys.path.insert(0, str(CHIPALOOZA_DIR))

import check_proposal_citations as citations  # noqa: E402
import compare_gds_streams as comparer  # noqa: E402

try:
    import klayout.db as kdb
except ImportError:  # pragma: no cover - environment-dependent
    kdb = None

PROPOSAL_PATH = CHIPALOOZA_DIR / "challenge-4-proposal.md"
TOP_DIR = REPO_ROOT / "layout" / "sar-adc-top"
HISTORICAL_ERC = "20261021-104830-ddc1d72"
HISTORICAL_LAYOUT = "20261203-015327-2ebfc40f"
START = "**Update (2026-12-13, issue #121): the later streams are now compared"
END = "that stream."
MET1, MET2 = "68/20", "69/20"
GEOMETRY_GROUPS = frozenset(
    {"layer pairs", "met1", "met2", "merged polygons", "labels", "first addition",
     "second addition"}
)


GEOMETRY_KEYS = (
    "pairs_differ", "pairs_total", "pairs_empty", "pairs_same", "met1_shapes_a",
    "met1_shapes_b", "met1_area_a", "met1_area_b", "met1_gain", "met2_shapes_a",
    "met2_shapes_b", "met2_area_a", "met2_area_b", "met2_gain", "met1_merged",
    "met2_merged", "labels", "step1_met1", "step1_met2", "step2_met2",
)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _area(value: float) -> str:
    return f"{value:.4f}"


def groups(facts: dict) -> list[tuple[str, str, str]]:
    """(name, regex, the span it must match) for every figure the paragraph quotes."""
    return [
        (
            "layer pairs",
            r"\*\*\d+ of the \d+ layer/datatype pairs differ, and only by added conductor\.\*\*"
            r" \d+ hold no shape in either file and \d+ hold the same shapes\.",
            f"**{facts['pairs_differ']} of the {facts['pairs_total']} layer/datatype pairs differ,"
            f" and only by added conductor.** {facts['pairs_empty']} hold no shape in either"
            f" file and {facts['pairs_same']} hold the same shapes.",
        ),
        (
            "met1",
            r"`met1` \(68/20\) goes from \d+ to \d+ drawn shapes and from [\d.]+ to [\d.]+ µm²"
            r" \(\+[\d.]+ µm²\);",
            f"`met1` (68/20) goes from {facts['met1_shapes_a']} to {facts['met1_shapes_b']} drawn"
            f" shapes and from {_area(facts['met1_area_a'])} to {_area(facts['met1_area_b'])} µm²"
            f" (+{_area(facts['met1_gain'])} µm²);",
        ),
        (
            "met2",
            r"`met2` \(69/20\) from \d+ to \d+ shapes and from [\d.]+ to [\d.]+ µm²"
            r" \(\+[\d.]+ µm²\)\.",
            f"`met2` (69/20) from {facts['met2_shapes_a']} to {facts['met2_shapes_b']} shapes and"
            f" from {_area(facts['met2_area_a'])} to {_area(facts['met2_area_b'])} µm²"
            f" (+{_area(facts['met2_gain'])} µm²).",
        ),
        (
            "merged polygons",
            r"both files still count \d+ polygons on `met1` and \d+ on `met2`\.",
            f"both files still count {facts['met1_merged']} polygons on `met1` and"
            f" {facts['met2_merged']} on `met2`.",
        ),
        (
            "labels",
            r"all \d+ text labels agree in layer, string and position\.",
            f"all {facts['labels']} text labels agree in layer, string and position.",
        ),
        (
            "first addition",
            r"the streams gain [\d.]+ µm² on `met1` and [\d.]+ µm² on `met2`\.",
            f"the streams gain {_area(facts['step1_met1'])} µm² on `met1` and"
            f" {_area(facts['step1_met2'])} µm² on `met2`.",
        ),
        (
            "second addition",
            r"they gain the other [\d.]+ µm² on `met2`, with the shape count unchanged\.",
            f"they gain the other {_area(facts['step2_met2'])} µm² on `met2`, with the shape"
            " count unchanged.",
        ),
        (
            "digests",
            r"ERC record `[^`]+` grades the first stream \(`sha256:[0-9a-f]+…`\)\. "
            r"Layout record `[^`]+` holds the second stream \(`sha256:[0-9a-f]+…`\)\.",
            f"ERC record `{facts['erc_record']}` grades the first stream"
            f" (`sha256:{facts['graded_sha8']}…`). Layout record `{facts['layout_record']}`"
            f" holds the second stream (`sha256:{facts['current_sha8']}…`).",
        ),
        (
            "command paths",
            r"compare_gds_streams\.py \\ (\S+) \\ (\S+)",
            f"compare_gds_streams.py \\ {facts['graded_gds']} \\ {facts['current_gds']}",
        ),
        (
            "devices",
            r"the \d+ devices \(\d+ `nfet`, \d+ `pfet`, \d+ `cap_mim`\)",
            f"the {facts['devices']} devices ({facts['nfet']} `nfet`, {facts['pfet']} `pfet`,"
            f" {facts['cap_mim']} `cap_mim`)",
        ),
        (
            "nets",
            r"The \d+ net rows agree in name, device count, pin fields and label positions\.",
            f"The {facts['nets']} net rows agree in name, device count, pin fields and label positions.",
        ),
        (
            "substrate",
            r"one substrate row named `GND\|VGND\|VSS` with \d+ devices\.",
            f"one substrate row named `GND|VGND|VSS` with {facts['substrate_devices']} devices.",
        ),
        (
            "cut layers",
            r"The graded ERC spec's cut layers \([^)]+\) hold the same shapes in both files,",
            f"The graded ERC spec's cut layers ({facts['cut_names']}) hold the same shapes in both files,",
        ),
    ]


def problems(text: str, facts: dict, skip: frozenset[str] = frozenset()) -> list[str]:
    """Names of the groups whose phrase is missing from `text` or differs from `facts`.

    A geometry figure absent from `facts` reads as 0, which only a skipped
    group renders, so a klayout-free run needs none of them.
    """
    found = []
    for name, pattern, span in groups({**dict.fromkeys(GEOMETRY_KEYS, 0), **facts}):
        if name not in skip:
            match = re.search(pattern, text)
            if match is None or match.group(0) != span:
                found.append(name)
    return found


def paragraph(text: str) -> str:
    """The 2026-12-13 update as one line, or an assertion that it is missing or ambiguous."""
    starts = [m.start() for m in re.finditer(re.escape(START), text)]
    if len(starts) != 1:
        raise AssertionError("the 2026-12-13 stream-comparison update is missing or ambiguous")
    end = text.index(END, starts[0])
    lines = [line.strip() for line in text[starts[0] : end + len(END)].splitlines()]
    return re.sub(r"\s+", " ", " ".join(lines))


def step_records(text: str) -> dict[str, tuple[str, str]]:
    """Issue number -> (record id, commit) for the two additions the paragraph names."""
    found = re.findall(r"`(\d{8}-\d{6}-[0-9a-f]+)` \(commit `([0-9a-f]+)`, issue #(\d+)", text)
    return {issue: (record, commit) for record, commit, issue in found}


def comparison_facts(top_dir: Path = TOP_DIR) -> dict:
    """Read the two records cited in the December 13 update."""
    root = top_dir.parents[1]
    current_gds = top_dir / "reports" / HISTORICAL_LAYOUT / "sar_adc_top.gds"
    erc_dir = top_dir / "erc-reports" / HISTORICAL_ERC
    erc = _read_json(erc_dir / "erc.json")
    graded_gds = root / erc["file"]
    cuts = _read_json(erc_dir / "erc-supply-spec.graded.json")["vias"]
    cut_names = [f"`{via['name']}`" for via in cuts]
    return {
        "erc_record": erc_dir.name,
        "layout_record": current_gds.parent.name,
        "erc_input_hash": erc["provenance"]["input"]["content_hash"],
        "graded_gds_path": graded_gds,
        "current_gds_path": current_gds,
        "graded_sha8": hashlib.sha256(graded_gds.read_bytes()).hexdigest()[:8],
        "current_sha8": hashlib.sha256(current_gds.read_bytes()).hexdigest()[:8],
        "graded_gds": graded_gds.relative_to(root).as_posix(),
        "current_gds": current_gds.relative_to(root).as_posix(),
        "cut_layers": {via["layer"] for via in cuts},
        "cut_names": ", ".join(cut_names[:-1]) + " and " + cut_names[-1],
    }


def _reported_name(name: str) -> str | None:
    return None if name.startswith("\\$") else name


def _net_rows(data: dict) -> collections.Counter:
    """Count rows by reported fields, preserving repeated display names."""
    return collections.Counter(
        (
            _reported_name(net["name"]),
            net["device_count"],
            net["pin"],
            net["pin_index"],
            tuple(sorted((p["text"], p["x_um"], p["y_um"]) for p in net["label_positions_um"])),
        )
        for net in data["nets"]
    )


def extraction_facts(a: dict, b: dict) -> dict:
    [substrate] = [net for net in a["nets"] if net["name"] == "GND|VGND|VSS"]

    def devices_without_nets(data: dict) -> list:
        return [{k: v for k, v in device.items() if k != "nets"} for device in data["devices"]]

    def terminal_names(data: dict) -> list:
        # Terminals carry display names, which can name more than one net row.
        return [
            {terminal: _reported_name(name) for terminal, name in device["nets"].items()}
            for device in data["devices"]
        ]

    return {
        "devices": a["device_count"],
        "nfet": a["device_counts"]["nfet"],
        "pfet": a["device_counts"]["pfet"],
        "cap_mim": a["device_counts"]["sky130_fd_pr__model__cap_mim"],
        "nets": len(a["nets"]),
        "substrate_devices": substrate["device_count"],
        "same_devices": devices_without_nets(a) == devices_without_nets(b),
        "same_tables": _net_rows(a) == _net_rows(b),
        "same_terminal_names": terminal_names(a) == terminal_names(b),
        "no_single_terminal_or_dead_metal": not any(
            data["single_terminal_nets"] or data["dead_metal"] for data in (a, b)
        ),
    }


def geometry_facts(facts: dict, text: str) -> dict:
    steps = step_records(text)
    graded, current = facts["graded_gds_path"], facts["current_gds_path"]
    step1, step2 = (
        graded.parents[1] / steps[issue][0] / "sar_adc_top.gds" for issue in ("733", "738")
    )

    def row(report: dict, layer: str) -> dict:
        return next(r for r in report["layers"] if r["layer"] == layer)

    whole = comparer.compare(graded, current)
    met1, met2 = row(whole, MET1), row(whole, MET2)
    differing = set(whole["differing_layers"])
    first, second, third = (
        comparer.compare(graded, step1),
        comparer.compare(step1, step2),
        comparer.compare(step2, current),
    )
    step2_met2 = row(second, MET2)
    return {
        "pairs_differ": len(whole["differing_layers"]),
        "pairs_total": whole["layer_count"],
        "pairs_empty": whole["empty_layers"],
        "pairs_same": sum(
            1 for r in whole["layers"]
            if r["layer"] not in differing and (r["a"]["shapes"] or r["b"]["shapes"])
        ),
        "met1_shapes_a": met1["a"]["shapes"],
        "met1_shapes_b": met1["b"]["shapes"],
        "met1_area_a": met1["a"]["area_um2"],
        "met1_area_b": met1["b"]["area_um2"],
        "met1_gain": met1["only_b_area_um2"],
        "met2_shapes_a": met2["a"]["shapes"],
        "met2_shapes_b": met2["b"]["shapes"],
        "met2_area_a": met2["a"]["area_um2"],
        "met2_area_b": met2["b"]["area_um2"],
        "met2_gain": met2["only_b_area_um2"],
        "met1_merged": met1["a"]["merged"],
        "met2_merged": met2["a"]["merged"],
        "labels": whole["text_count_a"],
        "step1_met1": row(first, MET1)["only_b_area_um2"],
        "step1_met2": row(first, MET2)["only_b_area_um2"],
        "step2_met2": step2_met2["only_b_area_um2"],
        "merged_counts_unchanged": met1["a"]["merged"] == met1["b"]["merged"]
        and met2["a"]["merged"] == met2["b"]["merged"],
        "step2_shapes_unchanged": step2_met2["a"]["shapes"] == step2_met2["b"]["shapes"],
        "december_same_as_step2": not third["differing_layers"],
        "nothing_removed": whole["only_a_area_um2"] == 0,
        "added_touches_graded": whole["added_detached_area_um2"] == 0,
        "texts_identical": whole["texts_identical"]
        and whole["text_count_a"] == whole["text_count_b"],
        "cut_layers_same": facts["cut_layers"] <= {r["layer"] for r in whole["layers"]}
        and differing.isdisjoint(facts["cut_layers"]),
        "only_met1_and_met2_grew": differing == {MET1, MET2}
        and all(r["only_b_area_um2"] > 0 for r in (met1, met2)),
    }


def _mutate(value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return value + 0.5
    return str(value) + "0"


FIXTURE_FACTS = {
    "pairs_differ": 2, "pairs_total": 39, "pairs_empty": 9, "pairs_same": 28,
    "met1_shapes_a": 10, "met1_shapes_b": 12, "met1_area_a": 1.5, "met1_area_b": 3.25,
    "met1_gain": 1.75, "met2_shapes_a": 7, "met2_shapes_b": 9, "met2_area_a": 2.5,
    "met2_area_b": 4.0, "met2_gain": 1.5, "met1_merged": 4, "met2_merged": 5, "labels": 100,
    "step1_met1": 1.0, "step1_met2": 0.25, "step2_met2": 0.5, "graded_sha8": "0123abcd",
    "current_sha8": "89abcdef", "graded_gds": "a/graded.gds", "current_gds": "b/current.gds",
    "erc_record": "erc-record", "layout_record": "layout-record",
    "devices": 30, "nfet": 11, "pfet": 10, "cap_mim": 9, "nets": 20,
    "substrate_devices": 12, "cut_names": "`mcon` and `via`",
}


class CheckerTest(unittest.TestCase):
    """Every regex reads back the span it renders, and every figure is read."""

    @staticmethod
    def rendered(exclude: str | None = None) -> str:
        return " ".join(span for name, _, span in groups(FIXTURE_FACTS) if name != exclude)

    def test_the_regexes_read_the_spans_rendered_from_facts(self) -> None:
        self.assertEqual(problems(self.rendered(), FIXTURE_FACTS), [])

    def test_a_changed_figure_is_reported(self) -> None:
        text = self.rendered()
        for key in FIXTURE_FACTS:
            changed = dict(FIXTURE_FACTS, **{key: _mutate(FIXTURE_FACTS[key])})
            self.assertTrue(problems(text, changed), f"{key} changed and nothing noticed")

    def test_a_dropped_span_is_reported(self) -> None:
        for name, _, _ in groups(FIXTURE_FACTS):
            self.assertEqual(problems(self.rendered(exclude=name), FIXTURE_FACTS), [name])


class TreeFactsTest(unittest.TestCase):
    """Facts the proposal paragraph states, re-derived without the KLayout engine."""

    def setUp(self) -> None:
        self.facts = comparison_facts()
        self.graded_extract, self.current_extract = (
            _read_json(self.facts[key].with_name("extract.json"))
            for key in ("graded_gds_path", "current_gds_path")
        )
        self.extraction = extraction_facts(self.graded_extract, self.current_extract)

    def test_the_graded_file_is_the_one_the_erc_record_hashed(self) -> None:
        graded = REPO_ROOT / self.facts["graded_gds"]
        self.assertEqual(self.facts["erc_input_hash"], "sha256:" + hashlib.sha256(graded.read_bytes()).hexdigest())

    def test_the_extractions_agree_as_stated(self) -> None:
        for key in ("same_devices", "same_tables", "same_terminal_names",
                    "no_single_terminal_or_dead_metal"):
            self.assertTrue(self.extraction[key], key)

    def test_reordering_duplicate_names_preserves_rows_and_terminal_names(self) -> None:
        self.current_extract["nets"].reverse()
        self.assertEqual(extraction_facts(self.graded_extract, self.current_extract), self.extraction)

        duplicate = next(net for net in self.current_extract["nets"] if net["name"] == "D|X")
        duplicate["device_count"] += 1
        changed = extraction_facts(self.graded_extract, self.current_extract)
        self.assertFalse(changed["same_tables"])
        self.assertTrue(changed["same_terminal_names"])

    def test_the_paragraph_matches_cited_records_and_extractions(self) -> None:
        text = paragraph(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(problems(text, self.facts | self.extraction, skip=GEOMETRY_GROUPS), [])

    def test_live_erc_can_catch_up_without_changing_the_historical_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            top = root / TOP_DIR.relative_to(REPO_ROOT)
            reports, erc_reports = top / "reports", top / "erc-reports"
            reports.mkdir(parents=True)
            erc_reports.mkdir()
            for key in ("graded_gds_path", "current_gds_path"):
                record = self.facts[key].parent
                (reports / record.name).symlink_to(record, target_is_directory=True)
            historical_erc = TOP_DIR / "erc-reports" / HISTORICAL_ERC
            (erc_reports / HISTORICAL_ERC).symlink_to(historical_erc, target_is_directory=True)
            (reports / "LATEST").write_text(HISTORICAL_LAYOUT + "\n", encoding="utf-8")
            erc_latest = erc_reports / "LATEST"
            erc_latest.write_text(HISTORICAL_ERC + "\n", encoding="utf-8")

            with mock.patch.object(citations, "REPO_ROOT", root):
                before = comparison_facts(top)
                stale = citations.erc_readout(TOP_DIR.name)
                self.assertEqual(stale["status"], "stale")

                refreshed = erc_reports / "20261213-100000-abcdef12"
                refreshed.mkdir()
                report = _read_json(historical_erc / "erc.json")
                report["file"] = self.facts["current_gds"]
                report["provenance"]["input"]["content_hash"] = (
                    "sha256:" + hashlib.sha256(self.facts["current_gds_path"].read_bytes()).hexdigest()
                )
                (refreshed / "erc.json").write_text(json.dumps(report), encoding="utf-8")
                erc_latest.write_text(refreshed.name + "\n", encoding="utf-8")

                current = citations.erc_readout(TOP_DIR.name)
                self.assertEqual(current["status"], "current")
                self.assertEqual(current["graded"], HISTORICAL_LAYOUT)
                old_readout = "> " + citations.erc_sentence(TOP_DIR.name, stale)
                new_readout = "> " + citations.erc_sentence(TOP_DIR.name, current)
                self.assertTrue(citations.check_erc_readout(PROPOSAL_PATH, old_readout))
                self.assertEqual(citations.check_erc_readout(PROPOSAL_PATH, new_readout), [])

            self.assertEqual(comparison_facts(top), before)


class CommitAttributionTest(unittest.TestCase):
    def test_each_step_record_was_added_by_the_commit_the_paragraph_names(self) -> None:
        def git(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=False)

        probe = git("rev-parse", "--is-shallow-repository")
        if probe.returncode != 0 or probe.stdout.strip() != "false":
            self.skipTest("needs a full, non-shallow git history")
        text = paragraph(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.assertEqual(sorted(step_records(text)), ["733", "738"])
        for issue, (record, commit) in step_records(text).items():
            adding = git(
                "log", "--diff-filter=A", "--format=%H", "--",
                f"layout/sar-adc-top/reports/{record}/record.md",
            ).stdout.split()
            self.assertEqual(len(adding), 1, issue)
            self.assertTrue(adding[0].startswith(commit), issue)


@unittest.skipIf(kdb is None, "the `klayout` python module is not importable")
class GeometryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = paragraph(PROPOSAL_PATH.read_text(encoding="utf-8"))
        self.facts = comparison_facts()

    def test_the_paragraph_matches_both_files(self) -> None:
        self.facts.update(geometry_facts(self.facts, self.text))
        extraction = extraction_facts(*(
            _read_json(self.facts[key].with_name("extract.json"))
            for key in ("graded_gds_path", "current_gds_path")
        ))
        self.assertEqual(problems(self.text, self.facts | extraction), [])

    def test_the_claimed_properties_hold(self) -> None:
        geo = geometry_facts(self.facts, self.text)
        for key in (
            "merged_counts_unchanged", "step2_shapes_unchanged", "december_same_as_step2",
            "nothing_removed", "added_touches_graded", "texts_identical", "cut_layers_same",
            "only_met1_and_met2_grew",
        ):
            self.assertTrue(geo[key], key)
        self.assertAlmostEqual(
            geo["met1_gain"] + geo["met2_gain"],
            geo["step1_met1"] + geo["step1_met2"] + geo["step2_met2"],
            places=9,
        )

    def test_script_self_test_passes(self) -> None:
        self.assertEqual(comparer.self_test(), [])

    def test_half_database_unit_square_survives_both_comparison_directions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain, changed = Path(tmp) / "plain.gds", Path(tmp) / "changed.gds"
            layout = kdb.Layout()
            layout.dbu = 0.001
            shapes = layout.create_cell("top").shapes(layout.layer(68, 20))
            shapes.insert(kdb.Box(10, 10, 12, 12))
            layout.write(str(plain))
            shapes.insert(kdb.Polygon([kdb.Point(0, 0), kdb.Point(1, 0), kdb.Point(0, 1)]))
            layout.write(str(changed))

            half_square = layout.dbu ** 2 / 2
            for a, b, removed, added in (
                (plain, changed, 0.0, half_square),
                (changed, plain, half_square, 0.0),
            ):
                with self.subTest(removed=removed, added=added):
                    report = comparer.compare(a, b)
                    self.assertEqual(report["differing_layers"], [MET1])
                    [layer] = report["layers"]
                    self.assertAlmostEqual(layer["a"]["area_um2"], 8 * half_square + removed, places=14)
                    self.assertAlmostEqual(layer["b"]["area_um2"], 8 * half_square + added, places=14)
                    self.assertAlmostEqual(layer["xor_area_um2"], half_square, places=14)
                    for key, expected in (
                        ("only_a_area_um2", removed),
                        ("only_b_area_um2", added),
                        ("added_detached_area_um2", added),
                    ):
                        self.assertAlmostEqual(layer[key], expected, places=14)
                        self.assertAlmostEqual(report[key], expected, places=14)


@unittest.skipIf(kdb is None, "the `klayout` python module is not importable")
class PropertyDisciplineTest(unittest.TestCase):
    """The script's own fixture must be one where keeping properties is wrong."""

    def test_keeping_properties_double_counts_the_covered_pad(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture.gds"
            comparer.write_fixture(
                fixture, remove_box=False, add_touching=False, add_detached=False, label_dx=0
            )
            met1 = next(
                r for r in comparer.compare(fixture, fixture)["layers"] if r["layer"] == MET1
            )
            layout = kdb.Layout()
            layout.read(str(fixture))
            kept = kdb.Region()
            kept.insert(layout.top_cell().begin_shapes_rec(layout.find_layer(68, 20)))
            kept.merge()
        self.assertEqual((met1["a"]["shapes"], met1["a"]["merged"]), (3, 2))
        self.assertAlmostEqual(met1["a"]["area_um2"], 20.0, places=9)
        self.assertEqual((kept.count(), round(kept.area() * 1e-6, 6)), (3, 21.68))


if __name__ == "__main__":
    unittest.main()
