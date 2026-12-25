"""Behavioral tests for `layout/bin/_record_common_strict.py` (issue #612).

Pure stdlib; every subprocess call is mocked at the helper module boundary, so
no git/klt/PDK is ever invoked -- with one exception, `TestStrictRendererParity`
(issue #1159), which runs the four sub-block `render-record.py` scripts as real
subprocesses over committed report envelopes. That class needs `git` on PATH
and a fake `klt` stand-in it writes itself; no PDK or KLayout is required.
"""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "bin"))

import _record_common_strict as rcs  # noqa: E402

RUN = "_record_common_strict.subprocess.run"


def _completed(stdout: str) -> mock.Mock:
    return mock.Mock(stdout=stdout)


class TestLoadJsonStrict(unittest.TestCase):
    def test_valid_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.json"
            p.write_text(json.dumps({"k": [1, 2]}), encoding="utf-8")
            self.assertEqual(rcs.load_json_strict(p), {"k": [1, 2]})

    def test_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                rcs.load_json_strict(Path(tmp) / "nope.json")

    def test_malformed_json_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            p.write_text("{not json", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                rcs.load_json_strict(p)


class TestGitField(unittest.TestCase):
    def test_argv_flags_and_strip(self):
        with mock.patch(RUN, return_value=_completed("abc123\n")) as run:
            out = rcs.git_field(Path("/repo"), "rev-parse", "HEAD")
        self.assertEqual(out, "abc123")
        run.assert_called_once_with(
            ["git", "-C", "/repo", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_failure_propagates(self):
        err = subprocess.CalledProcessError(128, ["git"])
        with mock.patch(RUN, side_effect=err):
            with self.assertRaises(subprocess.CalledProcessError):
                rcs.git_field(Path("/repo"), "status")

    def test_missing_executable_propagates(self):
        with mock.patch(RUN, side_effect=FileNotFoundError("git")):
            with self.assertRaises(FileNotFoundError):
                rcs.git_field(Path("/repo"), "status")


class TestGitIdentity(unittest.TestCase):
    def test_three_probes_in_provenance_order(self):
        with mock.patch(
            RUN,
            side_effect=[_completed("cafe123\n"), _completed("feature/x\n"), _completed("")],
        ) as run:
            self.assertEqual(
                rcs.git_identity(Path("/repo")), ("cafe123", "feature/x", False)
            )
        self.assertEqual(
            [call.args[0][3:] for call in run.call_args_list],
            [["rev-parse", "HEAD"], ["rev-parse", "--abbrev-ref", "HEAD"], ["status", "--porcelain"]],
        )
        for call in run.call_args_list:
            self.assertEqual(call.args[0][:3], ["git", "-C", "/repo"])

    def test_any_porcelain_output_is_dirty(self):
        for porcelain in (" M a.py", "?? untracked.txt", " M a.py\n?? b.txt\n"):
            with self.subTest(porcelain=porcelain):
                with mock.patch(
                    RUN,
                    side_effect=[
                        _completed("s\n"),
                        _completed("b\n"),
                        _completed(porcelain),
                    ],
                ):
                    self.assertIs(rcs.git_identity(Path("/repo"))[2], True)

    def test_failure_propagates(self):
        err = subprocess.CalledProcessError(128, ["git"])
        with mock.patch(RUN, side_effect=err):
            with self.assertRaises(subprocess.CalledProcessError):
                rcs.git_identity(Path("/repo"))


class TestToolVersionStrict(unittest.TestCase):
    def test_argv_flags_and_strip(self):
        with mock.patch(RUN, return_value=_completed("  klt 1.2.3\n")) as run:
            out = rcs.tool_version_strict("klt", "--version")
        self.assertEqual(out, "klt 1.2.3")
        run.assert_called_once_with(
            ["klt", "--version"], check=True, capture_output=True, text=True
        )

    def test_argv_is_a_list(self):
        with mock.patch(RUN, return_value=_completed("x")) as run:
            rcs.tool_version_strict("a", "b")
        self.assertIsInstance(run.call_args.args[0], list)

    def test_failure_propagates(self):
        err = subprocess.CalledProcessError(1, ["klt", "--version"])
        with mock.patch(RUN, side_effect=err):
            with self.assertRaises(subprocess.CalledProcessError):
                rcs.tool_version_strict("klt", "--version")

    def test_missing_executable_propagates(self):
        with mock.patch(RUN, side_effect=FileNotFoundError("klt")):
            with self.assertRaises(FileNotFoundError):
                rcs.tool_version_strict("klt", "--version")


class TestResolvePdkInfoStrict(unittest.TestCase):
    def test_argv_and_envelope(self):
        env = {"variant": "sky130A", "version": "abc", "resolved_via": "env"}
        with mock.patch(RUN, return_value=_completed(json.dumps(env))) as run:
            out = rcs.resolve_pdk_info_strict("/bin/klt", "sky130A")
        self.assertEqual(out, env)
        run.assert_called_once_with(
            ["/bin/klt", "pdk", "find", "--pdk", "sky130A", "--format", "json"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_subprocess_failure_propagates(self):
        err = subprocess.CalledProcessError(2, ["klt"])
        with mock.patch(RUN, side_effect=err):
            with self.assertRaises(subprocess.CalledProcessError):
                rcs.resolve_pdk_info_strict("klt", "sky130A")

    def test_malformed_json_raises(self):
        with mock.patch(RUN, return_value=_completed("not json")):
            with self.assertRaises(json.JSONDecodeError):
                rcs.resolve_pdk_info_strict("klt", "sky130A")


class TestBuildArgparserStrict(unittest.TestCase):
    ARGV = [
        "--out-dir", "out",
        "--record-id", "rec-1",
        "--repo-root", "/repo",
        "--klt", "klt",
        "--pdk-variant", "sky130A",
    ]  # fmt: skip

    def test_parses_all_five_flags(self):
        ns = rcs.build_argparser_strict().parse_args(self.ARGV)
        self.assertEqual(ns.out_dir, Path("out"))
        self.assertIsInstance(ns.out_dir, Path)
        self.assertEqual(ns.record_id, "rec-1")
        self.assertEqual(ns.repo_root, Path("/repo"))
        self.assertIsInstance(ns.repo_root, Path)
        self.assertEqual(ns.klt, "klt")
        self.assertIsInstance(ns.klt, str)
        self.assertEqual(ns.pdk_variant, "sky130A")

    def test_each_flag_is_required(self):
        flags = self.ARGV[0::2]
        for i, flag in enumerate(flags):
            argv = self.ARGV[: 2 * i] + self.ARGV[2 * i + 2 :]
            with self.subTest(missing=flag):
                with mock.patch("sys.stderr"), self.assertRaises(SystemExit) as cm:
                    rcs.build_argparser_strict().parse_args(argv)
                self.assertEqual(cm.exception.code, 2)


class TestRenderVerdictChecklist(unittest.TestCase):
    def test_all_ok_is_pass(self):
        lines = rcs.render_verdict_checklist([("first", True), ("second", True)])
        self.assertEqual(
            lines,
            [
                "## Overall verdict: PASS",
                "",
                "- [x] first",
                "- [x] second",
                "",
            ],
        )

    def test_any_failure_is_fail_and_marks_only_that_box(self):
        lines = rcs.render_verdict_checklist(
            [("ok one", True), ("broken", False), ("ok two", True)]
        )
        self.assertEqual(lines[0], "## Overall verdict: FAIL")
        self.assertEqual(
            lines[2:5], ["- [x] ok one", "- [ ] broken", "- [x] ok two"]
        )

    def test_empty_checks_is_vacuous_pass(self):
        # `all([])` is True, matching the callers' own exit-status expression.
        self.assertEqual(
            rcs.render_verdict_checklist([]), ["## Overall verdict: PASS", "", ""]
        )

    def test_check_order_preserved(self):
        checks = [(f"check {i}", True) for i in range(5)]
        lines = rcs.render_verdict_checklist(checks)
        self.assertEqual(
            lines[2:-1], [f"- [x] check {i}" for i in range(5)]
        )


class TestRenderProvenanceHeader(unittest.TestCase):
    DRC = {"provenance": {"klayout_version": "0.29.1"}}
    PDK = {"variant": "sky130A", "version": "deadbeef", "resolved_via": "env:PDK_ROOT"}

    def _render(self, dirty):
        return rcs.render_provenance_header(
            "klt 9.9", self.DRC, self.PDK, "cafe123", "feature/x", dirty
        )

    def test_supplied_values_clean(self):
        lines = self._render(False)
        self.assertEqual(lines[0], "## Provenance")
        self.assertEqual(lines[1], "")
        self.assertIn("- `klt` version: klt 9.9", lines)
        self.assertIn("- KLayout engine: 0.29.1", lines)
        self.assertIn("- PDK: sky130A (deadbeef)", lines)
        self.assertIn("- PDK root: resolved via `env:PDK_ROOT`", lines)
        self.assertIn("- repo commit: `cafe123` on `feature/x`", lines)
        self.assertFalse(any("dirty" in line for line in lines))

    def test_dirty_marker(self):
        lines = self._render(True)
        commit = [ln for ln in lines if ln.startswith("- repo commit:")]
        self.assertEqual(len(commit), 1)
        self.assertTrue(commit[0].endswith(" (dirty working tree)"))
        self.assertIn("`cafe123`", commit[0])

    def test_missing_optional_fields_do_not_raise(self):
        lines = rcs.render_provenance_header("v", {}, {}, "s", "b", False)
        self.assertIn("- KLayout engine: None", lines)


class TestRenderBlocksTable(unittest.TestCase):
    HEADER = [
        "## Blocks (`klt gen`)",
        "",
        "| Block | Cell | Devices | bbox (um) | own DRC |",
        "| --- | --- | --- | --- | --- |",
    ]

    def _write(self, tmp, block, payload):
        (Path(tmp) / f"{block}.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )

    def test_row_per_block_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, "tail", {
                "cell_name": "gen_tail", "device_count": 4,
                "bbox_um": {"x0": 0.0, "y0": 0.1, "x1": 2.5, "y1": 3.0},
            })
            self._write(tmp, "inpair", {
                "cell_name": "gen_inpair", "device_count": 2,
                "bbox_um": {"x0": 0, "y0": 0, "x1": 1, "y1": 1},
            })
            lines = rcs.render_blocks_table(
                Path(tmp),
                ("tail", "inpair"),
                {"tail": {"status": "clean"}, "inpair": {"status": "violations"}},
            )
        self.assertEqual(lines[:4], self.HEADER)
        self.assertEqual(
            lines[4:6],
            [
                "| `tail` | `gen_tail` | 4 | 0.0,0.1 .. 2.5,3.0 | clean |",
                "| `inpair` | `gen_inpair` | 2 | 0,0 .. 1,1 | violations |",
            ],
        )
        self.assertEqual(lines[-1], "")
        self.assertEqual(len(lines), 7)

    def test_block_absent_from_block_drc_renders_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, "rst", {"cell_name": "c", "device_count": 1,
                                     "bbox_um": {}})
            lines = rcs.render_blocks_table(Path(tmp), ("rst",), {})
        self.assertEqual(
            lines[4], "| `rst` | `c` | 1 | None,None .. None,None | None |"
        )

    def test_empty_blocks_still_renders_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = rcs.render_blocks_table(Path(tmp), (), {})
        self.assertEqual(lines, self.HEADER + [""])

    def test_missing_envelope_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                rcs.render_blocks_table(Path(tmp), ("absent",), {})

    def test_custom_title_changes_the_heading_and_nothing_else(self):
        payload = {
            "cell_name": "SA_P", "device_count": 1,
            "bbox_um": {"x0": -0.15, "y0": -0.15, "x1": 1.49, "y1": 2.27},
        }
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, "sa_p", payload)
            default = rcs.render_blocks_table(Path(tmp), ("sa_p",), {"sa_p": {"status": "clean"}})
            wells = rcs.render_blocks_table(
                Path(tmp), ("sa_p",), {"sa_p": {"status": "clean"}},
                title="Blocks (`klt gen mos_array`)",
            )
        self.assertEqual(wells[0], "## Blocks (`klt gen mos_array`)")
        self.assertEqual(wells[1:], default[1:])
        self.assertEqual(
            wells[4], "| `sa_p` | `SA_P` | 1 | -0.15,-0.15 .. 1.49,2.27 | clean |"
        )


class TestRenderLvsCountsRow(unittest.TestCase):
    LVS = {
        "status": "match",
        "counts": {
            "devices": {"matched": 30, "reference": 30},
            "nets": {"matched": 12, "reference": 12},
            "pins": {"matched": 6, "reference": 6},
        },
    }

    def test_single_row_with_label_and_counts(self):
        lines = rcs.render_lvs_counts_row(self.LVS, "good reference")
        self.assertEqual(
            lines,
            [
                "| LVS (good reference) | match | devices 30/30 matched, "
                "nets 12/12 matched, pins 6/6 matched |"
            ],
        )

    def test_label_is_the_only_difference(self):
        good = rcs.render_lvs_counts_row(self.LVS, "good reference")[0]
        schematic = rcs.render_lvs_counts_row(
            self.LVS, "schematic-derived reference"
        )[0]
        self.assertNotEqual(good, schematic)
        self.assertEqual(
            good.replace("(good reference)", "(X)"),
            schematic.replace("(schematic-derived reference)", "(X)"),
        )

    def test_unmatched_counts_are_reported_not_hidden(self):
        lvs = {
            "status": "mismatch",
            "counts": {
                "devices": {"matched": 29, "reference": 30},
                "nets": {"matched": 12, "reference": 12},
                "pins": {"matched": 5, "reference": 6},
            },
        }
        row = rcs.render_lvs_counts_row(lvs, "good reference")[0]
        self.assertIn("| mismatch |", row)
        self.assertIn("devices 29/30 matched", row)
        self.assertIn("pins 5/6 matched", row)

    def test_missing_counts_block_renders_none(self):
        row = rcs.render_lvs_counts_row({}, "good reference")[0]
        self.assertEqual(
            row,
            "| LVS (good reference) | None | devices None/None matched, "
            "nets None/None matched, pins None/None matched |",
        )


class TestRenderLvsNegativeControlRows(unittest.TestCase):
    MISMATCH = {
        "status": "mismatch",
        "mismatch_count": 9,
        "category_counts": {"device.property": 5, "topology": 4},
    }
    #: `halflsb-offset`'s swapped-enable control: clean is the expected verdict.
    EXPECTED_MATCH = {"status": "match", "mismatch_count": 1, "category_counts": {"topology": 1}}

    def test_one_row_per_control_in_the_order_given(self):
        lines = rcs.render_lvs_negative_control_rows(
            [
                ("body-tie", self.MISMATCH),
                ("device-parameter", self.MISMATCH),
                ("swapped-enable, EXPECTED to match", self.EXPECTED_MATCH),
            ]
        )
        self.assertEqual(
            lines,
            [
                "| LVS (body-tie negative control) | mismatch | "
                "mismatch_count=9, categories={'device.property': 5, 'topology': 4} |",
                "| LVS (device-parameter negative control) | mismatch | "
                "mismatch_count=9, categories={'device.property': 5, 'topology': 4} |",
                "| LVS (swapped-enable, EXPECTED to match negative control) | match | "
                "mismatch_count=1, categories={'topology': 1} |",
            ],
        )

    def test_label_is_the_parenthesised_name(self):
        (row,) = rcs.render_lvs_negative_control_rows([("capacitor top-plate", self.MISMATCH)])
        self.assertTrue(row.startswith("| LVS (capacitor top-plate negative control) | "))

    def test_status_is_the_envelopes_own_verdict(self):
        # Rendered, not re-derived: a control that comes back `match` says so.
        (row,) = rcs.render_lvs_negative_control_rows([("body-tie", self.EXPECTED_MATCH)])
        self.assertIn("| match | mismatch_count=1, categories={'topology': 1} |", row)

    def test_missing_keys_render_none(self):
        self.assertEqual(
            rcs.render_lvs_negative_control_rows([("body-tie", {})]),
            [
                "| LVS (body-tie negative control) | None | "
                "mismatch_count=None, categories=None |"
            ],
        )

    def test_no_controls_renders_no_rows(self):
        self.assertEqual(rcs.render_lvs_negative_control_rows([]), [])

    def test_rows_are_three_columns_like_the_good_reference_row_above(self):
        rows = rcs.render_lvs_negative_control_rows([("body-tie", self.MISMATCH), ("topology", {})])
        rows += rcs.render_lvs_counts_row({}, "good reference")
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertTrue(row.startswith("| "), row)
            self.assertTrue(row.endswith(" |"), row)
            self.assertEqual(len(row[2:-2].split(" | ")), 3, row)


class TestRenderDrcCoverage(unittest.TestCase):
    COVERAGE = {
        "deck_scope": ["width", "spacing"],
        "layers_checked": ["met1", "met2"],
        "layers_in_stream_without_rules": ["capm"],
        "rules_skipped": 7,
    }

    def test_heading_prose_and_four_bullets(self):
        lines = rcs.render_drc_coverage(self.COVERAGE)
        self.assertEqual(
            lines[0], "## DRC coverage (what the deck did and did not check)"
        )
        self.assertEqual(lines[1], "")
        self.assertIn("`klt drc`'s own `coverage` block", lines[2])
        self.assertEqual(lines[3], "")
        self.assertEqual(
            lines[4:8],
            [
                "- rule families in scope: ['width', 'spacing']",
                "- layers checked: ['met1', 'met2']",
                "- layers present in the stream with **no** rule: ['capm']",
                "- rules skipped (layer absent from the stream): 7",
            ],
        )
        self.assertEqual(lines[-1], "")
        self.assertEqual(len(lines), 9)

    def test_empty_coverage_renders_none_rather_than_omitting_bullets(self):
        lines = rcs.render_drc_coverage({})
        bullets = [ln for ln in lines if ln.startswith("- ")]
        self.assertEqual(len(bullets), 4)
        self.assertTrue(all(ln.endswith("None") for ln in bullets))


class TestRenderNetCorrespondence(unittest.TestCase):
    HEADER = ["## Net correspondence (layout <-> reference)", ""]

    def test_empty(self):
        self.assertEqual(rcs.render_net_correspondence({}), self.HEADER + [""])
        self.assertEqual(
            rcs.render_net_correspondence({"net_correspondence": []}),
            self.HEADER + [""],
        )

    def test_pin_and_internal_in_order(self):
        lvs = {
            "net_correspondence": [
                {"layout": "VIN", "reference": "vin", "pin": True},
                {"layout": "n1", "reference": "net_1", "pin": False},
                {"layout": "n2", "reference": "net_2"},
            ]
        }
        lines = rcs.render_net_correspondence(lvs)
        self.assertEqual(lines[:2], self.HEADER)
        self.assertEqual(
            lines[2:5],
            [
                "- `VIN` <-> `vin` (pin)",
                "- `n1` <-> `net_1` (internal)",
                "- `n2` <-> `net_2` (internal)",
            ],
        )
        self.assertEqual(lines[-1], "")
        self.assertEqual(len(lines), 6)


class TestRenderLvsFindings(unittest.TestCase):
    def test_no_findings_non_match(self):
        lines = rcs.render_lvs_findings({"status": "mismatch"})
        self.assertEqual(lines, ["## Reported LVS findings", "", "- none", ""])

    def test_populated_finding_and_match_status(self):
        lvs = {
            "status": "match",
            "error_count": 3,
            "mismatches": [
                {"severity": "warning", "category": "net", "description": "floating"}
            ],
        }
        lines = rcs.render_lvs_findings(lvs)
        self.assertIn("- [warning] net: floating", lines)
        self.assertNotIn("- none", lines)
        closing = [ln for ln in lines if "error_count" in ln]
        self.assertEqual(len(closing), 1)
        self.assertIn("`error_count = 3`", closing[0])
        self.assertIn("overall verdict for this run is `match`", closing[0])
        self.assertEqual(lines[-1], "")

    def test_non_match_has_no_closing_sentence(self):
        lvs = {
            "status": "mismatch",
            "error_count": 5,
            "mismatches": [{"severity": "error", "category": "c", "description": "d"}],
        }
        lines = rcs.render_lvs_findings(lvs)
        self.assertIn("- [error] c: d", lines)
        self.assertFalse(any("error_count" in ln for ln in lines))

    def test_custom_title(self):
        lines = rcs.render_lvs_findings({}, title="Reported LVS findings (good reference)")
        self.assertEqual(lines[0], "## Reported LVS findings (good reference)")


class TestRenderNwellDomainsTable(unittest.TestCase):
    HEADER = [
        "| Island | tap net | schematic devices | n-well x range (um) | tap (um) |",
        "| --- | --- | --- | --- | --- |",
    ]

    def _summary(self):
        """The shape `_geometry_common.summarize_pfet_domains()` returns,
        as `build_layout.py` writes it to `wells.summary.json`."""
        return {
            "nwell_2a_rule_um": 1.27,
            "well_gap_drawn_um": 1.6,
            "island_gaps_um": [1.6, 1.6],
            "domains": [
                {
                    "id": "boost_p", "tap_net": "BOOST_P", "members": ["sa_p", "se_p"],
                    "schematic_devices": ["Sa_p", "Se_p"],
                    "well_um": {"x0": 0.0, "y0": -2.4, "x1": 6.74, "y1": 2.67},
                    "tap_um": {"x0": 0.4, "x1": 1.0, "y0": -1.8, "y1": -0.6},
                },
                {
                    "id": "vdd", "tap_net": "VDD",
                    "schematic_devices": ["Scp_p", "Invp", "Scp_n"],
                    "well_um": {"x0": 8.34, "y0": -2.4, "x1": 24.68, "y1": 2.67},
                    "tap_um": {"x0": 8.74, "x1": 9.34, "y0": -1.8, "y1": -0.6},
                },
            ],
        }

    def test_table_blank_line_and_gaps_line(self):
        self.assertEqual(
            rcs.render_nwell_domains_table(self._summary()),
            self.HEADER
            + [
                "| `boost_p` | **BOOST_P** | Sa_p, Se_p | 0.0 .. 6.74 | "
                "0.4..1.0 x -1.8..-0.6 |",
                "| `vdd` | **VDD** | Scp_p, Invp, Scp_n | 8.34 .. 24.68 | "
                "8.74..9.34 x -1.8..-0.6 |",
                "",
                "Island-to-island gaps: [1.6, 1.6] um.",
            ],
        )

    def test_row_prints_the_well_x_range_and_the_whole_tap_rectangle(self):
        (row, _) = rcs.render_nwell_domains_table(self._summary())[2:4]
        # The well's y extent is in the envelope but not in the row.
        self.assertNotIn("-2.4", row)
        self.assertNotIn("2.67", row)
        self.assertTrue(row.endswith("| 0.4..1.0 x -1.8..-0.6 |"))

    def test_ends_on_the_gaps_line(self):
        # A caller's own trailing lines (`p-substrate tap ...`) come after it.
        lines = rcs.render_nwell_domains_table(self._summary())
        self.assertTrue(lines[-1].startswith("Island-to-island gaps: "))

    def test_missing_top_level_keys_render_none(self):
        self.assertEqual(
            rcs.render_nwell_domains_table({}),
            self.HEADER + ["", "Island-to-island gaps: None um."],
        )

    def test_no_domains_is_a_header_only_table(self):
        self.assertEqual(
            rcs.render_nwell_domains_table({"domains": [], "island_gaps_um": []}),
            self.HEADER + ["", "Island-to-island gaps: [] um."],
        )

    def test_domain_without_geometry_raises(self):
        for missing in ("well_um", "tap_um"):
            domain = {
                "id": "vdd", "tap_net": "VDD", "schematic_devices": ["Invp"],
                "well_um": {"x0": 8.34, "x1": 24.68},
                "tap_um": {"x0": 8.74, "x1": 9.34, "y0": -1.8, "y1": -0.6},
            }
            del domain[missing]
            with self.subTest(missing=missing):
                with self.assertRaises(KeyError):
                    rcs.render_nwell_domains_table({"domains": [domain]})


class TestRenderExtractedBodyTerminals(unittest.TestCase):
    #: `_pfet_devices.PFET_DEVICES` rows: (block id, name, domain, W, L, D, G, S).
    DEVICES = [
        ("sa_p", "Sa_p", "boost_p", 1.0, 0.5, "BOOST_P", "G_P", "VDD"),
        ("invp", "Invp", "vdd", 2.0, 0.15, "SAMPLEB", "SAMPLE", "VDD"),
        ("se_n", "Se_n", "boost_n", 1.0, 0.15, "G_N", "SAMPLEB", "BOOST_N"),
    ]
    EXPECTED = {"Sa_p": "BOOST_P", "Invp": "VDD", "Se_n": "BOOST_N"}
    PREFIX = [
        "## Extracted body terminals",
        "",
        "`klt extract --deck sky130` derives a PMOS body from the `nwell` island the device actually sits in, "
        "named by whatever the tap inside that island is routed to. No `nwell.pin` (64/5) well label is drawn "
        "anywhere in this layout, deliberately: a drawn label would name the well even if the tap routing "
        "were broken, which would make this table a tautology instead of a measurement.",
        "",
        "| Schematic device | island | expected body | extracted body | |",
        "| --- | --- | --- | --- | --- |",
    ]

    def test_heading_paragraph_header_rows_and_trailing_blank(self):
        lines = rcs.render_extracted_body_terminals(
            self.DEVICES, self.EXPECTED, {"Sa_p": "BOOST_P", "Se_n": "BOOST_N"}
        )
        self.assertEqual(
            lines,
            self.PREFIX
            + [
                "| `Sa_p` | `boost_p` | BOOST_P | BOOST_P | OK |",
                "| `Invp` | `vdd` | VDD | None | WRONG |",
                "| `Se_n` | `boost_n` | BOOST_N | BOOST_N | OK |",
                "",
            ],
        )

    def test_ok_only_when_extracted_equals_expected(self):
        cases = {
            "BOOST_P": "| `Sa_p` | `boost_p` | BOOST_P | BOOST_P | OK |",
            "VDD": "| `Sa_p` | `boost_p` | BOOST_P | VDD | WRONG |",
            "None": "| `Sa_p` | `boost_p` | BOOST_P | None | WRONG |",
        }
        for got, row in cases.items():
            bodies = {} if got == "None" else {"Sa_p": got}
            with self.subTest(extracted=got):
                (line,) = rcs.render_extracted_body_terminals(
                    self.DEVICES[:1], self.EXPECTED, bodies
                )[len(self.PREFIX):len(self.PREFIX) + 1]
                self.assertEqual(line, row)

    def test_rows_use_only_the_first_three_device_columns(self):
        three_column = [row[:3] for row in self.DEVICES]
        full = rcs.render_extracted_body_terminals(self.DEVICES, self.EXPECTED, {})
        short = rcs.render_extracted_body_terminals(three_column, self.EXPECTED, {})
        self.assertEqual(short, full)

    def test_trailing_blank_closes_the_section(self):
        lines = rcs.render_extracted_body_terminals(self.DEVICES, self.EXPECTED, {})
        self.assertEqual(len(lines), len(self.PREFIX) + len(self.DEVICES) + 1)
        self.assertEqual(lines[-1], "")

    def test_device_absent_from_expected_body_raises(self):
        with self.assertRaises(KeyError):
            rcs.render_extracted_body_terminals(self.DEVICES, {"Sa_p": "BOOST_P"}, {})


def _between(lines: list[str], start: str, end: str) -> list[str]:
    """Lines from the first line that begins with *start*, up to but
    excluding the next line that begins with *end*."""
    first = next(i for i, line in enumerate(lines) if line.startswith(start))
    last = next(i for i, line in enumerate(lines) if i > first and line.startswith(end))
    return lines[first:last]


def _through(lines: list[str], start: str, end: str) -> list[str]:
    """`_between`, keeping the *end* line: for a section that ends on its
    last rendered line (the gaps line) rather than on the blank before the
    next heading."""
    first = next(i for i, line in enumerate(lines) if line.startswith(start))
    last = next(i for i, line in enumerate(lines) if i > first and line.startswith(end))
    return lines[first : last + 1]


def _negative_control_rows(lines: list[str]) -> list[str]:
    return [
        line for line in lines
        if line.startswith("| LVS (") and " negative control) |" in line
    ]


def _fake_klt(tmp: str) -> str:
    """Executable stand-in for `klt` answering the two probes the strict
    renderers make. Unlike `test_layout_record_pdk_pin._fake_klt` it must
    answer `--version` too: this module raises on a failed probe instead of
    degrading to a placeholder."""
    path = Path(tmp) / "fake-klt"
    path.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$1" == "--version" ]]; then echo "klt 0.0.0-test-fake"; exit 0; fi\n'
        'if [[ "$1 $2" == "pdk find" ]]; then\n'
        "  cat <<'PDKEOF'\n"
        '{"variant": "sky130A", "version": "deadbeef", "resolved_via": "test fake"}\n'
        "PDKEOF\n"
        "  exit 0\n"
        "fi\n"
        "echo 'fake-klt: unexpected argv: $*' >&2\n"
        "exit 97\n",
        encoding="utf-8",
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


#: Goldens for `TestStrictRendererParity`: the affected sections as the
#: pre-refactor renderers emitted them for the records pinned there, sliced
#: out of their output. Both sampling-frontend flows draw the same nine
#: PFETs with the same well recipe, so the n-well table and the body-terminals
#: section are one golden each, and the parity test proves they still agree.
GOLDEN_NWELL_TABLE = [
    "| Island | tap net | schematic devices | n-well x range (um) | tap (um) |",
    "| --- | --- | --- | --- | --- |",
    "| `boost_p` | **BOOST_P** | Sa_p, Se_p | 0.0 .. 6.74 | 0.4..1.0 x -1.8..-0.6 |",
    "| `vdd` | **VDD** | Scp_p, Cmswp_p, Invp, Cmswp_n, Scp_n | 8.34 .. 24.68 | 8.74..9.34 x -1.8..-0.6 |",
    "| `boost_n` | **BOOST_N** | Se_n, Sa_n | 26.28 .. 33.27 | 26.68..27.28 x -1.8..-0.6 |",
    "",
    "Island-to-island gaps: [1.6, 1.6] um.",
]

GOLDEN_BODY_TERMINALS = [
    "## Extracted body terminals",
    "",
    "`klt extract --deck sky130` derives a PMOS body from the `nwell` island the device actually sits in, "
    "named by whatever the tap inside that island is routed to. No `nwell.pin` (64/5) well label is drawn "
    "anywhere in this layout, deliberately: a drawn label would name the well even if the tap routing were "
    "broken, which would make this table a tautology instead of a measurement.",
    "",
    "| Schematic device | island | expected body | extracted body | |",
    "| --- | --- | --- | --- | --- |",
    "| `Sa_p` | `boost_p` | BOOST_P | BOOST_P | OK |",
    "| `Se_p` | `boost_p` | BOOST_P | BOOST_P | OK |",
    "| `Scp_p` | `vdd` | VDD | VDD | OK |",
    "| `Cmswp_p` | `vdd` | VDD | VDD | OK |",
    "| `Invp` | `vdd` | VDD | VDD | OK |",
    "| `Cmswp_n` | `vdd` | VDD | VDD | OK |",
    "| `Scp_n` | `vdd` | VDD | VDD | OK |",
    "| `Se_n` | `boost_n` | BOOST_N | BOOST_N | OK |",
    "| `Sa_n` | `boost_n` | BOOST_N | BOOST_N | OK |",
    "",
]

GOLDEN_WELLS_BLOCKS = [
    "## Blocks (`klt gen mos_array`)",
    "",
    "| Block | Cell | Devices | bbox (um) | own DRC |",
    "| --- | --- | --- | --- | --- |",
    "| `sa_p` | `SA_P` | 1 | -0.15,-0.15 .. 1.49,2.27 | clean |",
    "| `se_p` | `SE_P` | 1 | -0.15,-0.15 .. 1.24,2.27 | clean |",
    "| `scp_p` | `SCP_P` | 1 | -0.15,-0.15 .. 1.24,2.27 | clean |",
    "| `cmswp_p` | `CMSWP_P` | 1 | -0.15,-0.15 .. 1.24,17.27 | clean |",
    "| `invp` | `INVP` | 1 | -0.15,-0.15 .. 1.24,3.27 | clean |",
    "| `cmswp_n` | `CMSWP_N` | 1 | -0.15,-0.15 .. 1.24,17.27 | clean |",
    "| `scp_n` | `SCP_N` | 1 | -0.15,-0.15 .. 1.24,2.27 | clean |",
    "| `se_n` | `SE_N` | 1 | -0.15,-0.15 .. 1.24,2.27 | clean |",
    "| `sa_n` | `SA_N` | 1 | -0.15,-0.15 .. 1.49,2.27 | clean |",
    "",
]


class TestStrictRendererParity(unittest.TestCase):
    """The four sub-block strict `render-record.py` scripts, run as real
    subprocesses over committed report envelopes, keep rendering the sections
    issue #1159 moved into this module byte-for-byte.

    Why an end-to-end check when every helper above has its own unit test: a
    helper can be correct and still be wired wrong -- two control labels
    swapped in the caller's tuple, the wrong device table passed in, a
    misspelled `title` keyword silently falling back to the default heading.
    Only the composed record shows that. So each case renders one committed
    report directory (append-only evidence, read but never rewritten) and
    compares the affected sections against the `GOLDEN_*` lists, which were
    captured from the renderers as they stood before the refactor
    (`b99af275`). For these four records those sections are also byte-identical
    to the committed `record.md` beside the envelopes.

    The `## Provenance` lines are outside every slice on purpose: they embed
    the original run's `klt` version, PDK install and git identity, which no
    re-render can reproduce.

    The negative-control rows are matched by their own prefix rather than
    sliced between anchors, because the rows that follow them differ per
    block. A slice whose anchors are missing fails with `StopIteration`
    rather than passing vacuously.
    """

    #: block -> committed record id, the negative-control rows it renders and
    #: the sections it exercises as
    #: `(slicer, start anchor, end anchor, expected lines)`.
    CASES = {
    'comparator': {
        'record': '20261027-183338-b96026c2',
        'negative_control_rows': [
            "| LVS (device-parameter negative control) | mismatch | "
            "mismatch_count=8, categories={'device.property': 5, 'topology': 3} |",
            "| LVS (topology negative control) | mismatch | "
            "mismatch_count=3, categories={'device.unmatched': 1, 'topology': 2} |",
        ],
        'sections': [
        ],
    },
    'halflsb-offset': {
        'record': '20261027-183351-b96026c2',
        'negative_control_rows': [
            "| LVS (device-parameter negative control) | mismatch | "
            "mismatch_count=6, categories={'device.property': 5, 'topology': 1} |",
            "| LVS (capacitor top-plate negative control) | mismatch | "
            "mismatch_count=4, categories={'device.unmatched': 1, 'topology': 3} |",
            "| LVS (swapped-enable, EXPECTED to match negative control) | match | "
            "mismatch_count=1, categories={'topology': 1} |",
        ],
        'sections': [
        ],
    },
    'sampling-frontend': {
        'record': '20261027-183401-b96026c2',
        'negative_control_rows': [
            "| LVS (body-tie negative control) | mismatch | "
            "mismatch_count=8, categories={'device.unmatched': 4, 'topology': 4} |",
            "| LVS (device-parameter negative control) | mismatch | "
            "mismatch_count=7, categories={'device.property': 5, 'topology': 2} |",
            "| LVS (capacitor top-plate negative control) | mismatch | "
            "mismatch_count=3, categories={'device.unmatched': 2, 'topology': 1} |",
        ],
        'sections': [
            (
                _through,
                '| Island |',
                'Island-to-island gaps:',
                GOLDEN_NWELL_TABLE,
            ),
            (
                _between,
                '## Extracted body terminals',
                '`unbiased_pmos_body_nets`:',
                GOLDEN_BODY_TERMINALS,
            ),
        ],
    },
    'sampling-frontend-wells': {
        'record': '20261105-191510-bf27ff9d',
        'negative_control_rows': [
            "| LVS (body-tie negative control) | mismatch | "
            "mismatch_count=14, categories={'device.unmatched': 4, 'net.unmatched': 8, 'topology': 2} |",
            "| LVS (device-parameter negative control) | mismatch | "
            "mismatch_count=3, categories={'device.property': 1, 'topology': 2} |",
        ],
        'sections': [
            (
                _through,
                '| Island |',
                'Island-to-island gaps:',
                GOLDEN_NWELL_TABLE,
            ),
            (
                _between,
                '## Extracted body terminals',
                '`unbiased_pmos_body_nets`:',
                GOLDEN_BODY_TERMINALS,
            ),
            (
                _between,
                '## Blocks (`klt gen mos_array`)',
                '## Composition',
                GOLDEN_WELLS_BLOCKS,
            ),
        ],
    },
}

    def _render(self, block: str, record: str) -> list[str]:
        """`render-record.py` of *block*, run over the committed envelopes of
        *record* the way `run-flow.sh` runs it; its stdout as a line list."""
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "layout" / block / "bin" / "render-record.py"),
                    "--out-dir", str(REPO_ROOT / "layout" / block / "reports" / record),
                    "--record-id", record,
                    "--repo-root", str(REPO_ROOT),
                    "--klt", _fake_klt(tmp),
                    "--pdk-variant", "sky130A",
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
        # Every pinned record is a passing one, so a non-zero exit here means
        # the renderer crashed rather than recorded a failing verdict.
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.split("\n")

    def test_every_sub_block_strict_renderer_is_covered(self):
        # Guard the table itself: a block dropped from CASES would leave its
        # renderer unverified while this class stayed green.
        importers = sorted(
            path.parent.parent.name
            for path in (REPO_ROOT / "layout").glob("*/bin/render-record.py")
            if "render_lvs_counts_row" in path.read_text(encoding="utf-8")
        )
        self.assertEqual(sorted(self.CASES), importers)

    def test_pinned_record_directories_exist(self):
        # Committed report directories are append-only evidence; a pinned one
        # going missing is a broken repository, not a reason to skip.
        for block, case in self.CASES.items():
            with self.subTest(block=block):
                self.assertTrue(
                    (REPO_ROOT / "layout" / block / "reports" / case["record"]).is_dir()
                )

    def test_sections_match_the_pre_refactor_renderers(self):
        for block, case in self.CASES.items():
            lines = self._render(block, case["record"])
            with self.subTest(block=block, section="negative_control_rows"):
                self.assertEqual(_negative_control_rows(lines), case["negative_control_rows"])
            for slicer, start, end, expected in case["sections"]:
                with self.subTest(block=block, section=start):
                    self.assertEqual(slicer(lines, start, end), expected)


class TestPrecheckEnvelopeHelpers(unittest.TestCase):
    ENVELOPE = {
        "checks": [
            {"name": "offgrid", "status": "fail", "violations": [
                {"cell": "a", "layer": "capm"},
                {"cell": "a", "layer": "capm"},
                {"cell": "b", "layer": "met1"},
            ]},
            {"name": "antenna", "status": "pass", "violations": []},
            {"name": "floating", "status": "fail", "violations": []},
        ]
    }

    def test_failing_checks_names_sorted(self):
        self.assertEqual(rcs.failing_checks(self.ENVELOPE), ["floating", "offgrid"])

    def test_failing_checks_all_pass_and_empty(self):
        self.assertEqual(rcs.failing_checks({"checks": [{"name": "x", "status": "pass"}]}), [])
        self.assertEqual(rcs.failing_checks({}), [])

    def test_offgrid_census(self):
        self.assertEqual(
            rcs.offgrid_census(self.ENVELOPE), {("a", "capm"): 2, ("b", "met1"): 1}
        )
        self.assertEqual(rcs.offgrid_census({}), {})


if __name__ == "__main__":
    unittest.main()
