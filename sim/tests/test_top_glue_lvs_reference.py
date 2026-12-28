"""Regression tests for layout/top-glue/bin/generate-lvs-reference.py's
instance-census gate (issue #1357).

The generator used to parse the routed Verilog itself, in its own
`check_census()`, and then hand the same path to the shared emitter, which
opened and parsed it a second time to flatten. The census therefore gated one
read of the file while the reference was minted from another: a netlist that
changed between the two reads got a reference nobody had checked. Since #1357
the generator hands its `EXPECTED_CENSUS` to the emitter, which parses once,
asserts the census on those instances and flattens those same instances.

What is pinned here, against the generator's own `main()` over a recorded
routed netlist and a synthetic fixture PDK (`PDK_ROOT`; no real PDK needed, so
this file runs in the headless unit tier):

* `test_cell_types_are_the_expected_census_keys` -- one list, not two:
  `CELL_TYPES` is `EXPECTED_CENSUS`'s own keys, in order, so the parser's
  regex recognizes exactly the types the census counts.
* `test_routed_netlist_passes_census_with_one_parse` -- the recorded
  post-route netlist parses exactly once, before the PDK is resolved, passes
  the census and emits a 33-instance reference.
* `test_dropped_instance_refuses_before_the_pdk_is_resolved` /
  `test_extra_instance_refuses_before_the_pdk_is_resolved` -- census drift in
  either direction: exit 1, the census diagnostic, no reference written and
  the PDK never resolved, so a missing CDL cannot mask a bad census.
* `test_reference_is_built_from_the_instances_the_census_checked` -- the
  netlist file is rewritten behind the resolver's back after the census
  passed; the reference still carries the 33 instances that were checked.
* `test_missing_netlist_names_this_blocks_run_flow` -- the shared emitter's
  not-found diagnostic carries this block's own hint, exactly as the
  generator's own (now removed) check did.
* `test_cli_contract_is_preserved` -- the positional netlist argument's
  default and the reference's location.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
BLOCK_DIR = REPO_ROOT / "layout" / "top-glue"
GENERATOR = BLOCK_DIR / "bin" / "generate-lvs-reference.py"
ROUTED = (
    BLOCK_DIR
    / "reports"
    / (BLOCK_DIR / "reports" / "LATEST").read_text(encoding="utf-8").strip()
    / "top_glue_post_route.v"
)

sys.path.insert(0, str(REPO_ROOT / "layout" / "bin"))
import _lvs_reference_common as lrc  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "top_glue_generate_lvs_reference", GENERATOR
)
gen = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(gen)

#: One NMOS and one PMOS per cell, so a 33-instance reference carries 66.
SYNTHETIC_CDL = "\n".join(
    line
    for i, cell in enumerate(gen.CELL_TYPES)
    for line in (
        f".SUBCKT {cell} A VGND VNB VPB VPWR Y",
        f"M{i}N Y A VGND VNB sky130_fd_pr__nfet_01v8 w=0.65 l=0.15",
        f"M{i}P Y A VPWR VPB sky130_fd_pr__pfet_01v8 w=1 l=0.15",
        f".ENDS {cell}",
    )
) + "\n"

INV = "sky130_fd_sc_hd__inv_1 "


def _first_inv_statement(text: str) -> str:
    """The first `inv_1` instance statement in `text`, through its `;`."""
    start = text.index(INV)
    return text[start : text.index(";", start) + 1]


def _body(reference: str) -> str:
    """A reference's netlist body: everything from the `.SUBCKT` line on,
    i.e. without the header whose 'Topology source' line names the path."""
    return reference[reference.index(".SUBCKT") :]


class TopGlueLvsReferenceCensus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        cdl = self.tmp / "pdk" / "sky130A" / "libs.ref" / "sky130_fd_sc_hd" / "cdl"
        cdl.mkdir(parents=True)
        (cdl / "sky130_fd_sc_hd.cdl").write_text(SYNTHETIC_CDL, encoding="utf-8")
        self.out = self.tmp / "reference" / "top_glue.lvs-reference.spice"

    def run_generator(self, *argv: Path, after_resolve=None):
        """The generator's own `main()` with ``argv`` as its positional
        arguments, against the fixture PDK.

        Returns ``(rc, stdout, stderr, events)``, where `events` records the
        order the shared module parsed the netlist and resolved the PDK.
        `after_resolve` runs once the PDK is resolved, before the CDL is read.
        """
        events = []
        real_parse, real_resolve = lrc.parse_verilog_netlist, lrc._resolve_pdk_root

        def parse(path, cell_types):
            events.append("parse")
            return real_parse(path, cell_types)

        def resolve():
            events.append("resolve")
            root = real_resolve()
            if after_resolve is not None:
                after_resolve()
            return root

        out, err = io.StringIO(), io.StringIO()
        pdk_root = str(self.tmp / "pdk")
        argv = [str(GENERATOR), *map(str, argv)]
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, PDK_ROOT=pdk_root))
            stack.enter_context(mock.patch.object(lrc, "parse_verilog_netlist", parse))
            stack.enter_context(mock.patch.object(lrc, "_resolve_pdk_root", resolve))
            stack.enter_context(mock.patch.object(gen, "OUT_PATH", str(self.out)))
            stack.enter_context(mock.patch.object(sys, "argv", argv))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            rc = gen.main()
        return rc, out.getvalue(), err.getvalue(), events

    def write_netlist(self, name: str, text: str) -> Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def assert_census_refused(self, result, netlist: Path, found_inv: int):
        rc, out, err, events = result
        self.assertEqual((rc, out, events), (1, "", ["parse"]))
        lines = err.splitlines()
        self.assertEqual(len(lines), 4)
        self.assertEqual(
            lines[0],
            "generate-lvs-reference.py: instance census does not match "
            "design/sar_adc_top.spice's own top-level glue",
        )
        self.assertEqual(lines[1], f"  expected: {gen.EXPECTED_CENSUS}")
        self.assertTrue(lines[2].startswith("  found:    {"), lines[2])
        self.assertIn(f"'sky130_fd_sc_hd__inv_1': {found_inv}", lines[2])
        self.assertEqual(lines[3], f"  netlist:  {netlist}")
        self.assertFalse(self.out.exists())

    def test_cell_types_are_the_expected_census_keys(self):
        self.assertEqual(gen.CELL_TYPES, tuple(gen.EXPECTED_CENSUS))
        self.assertEqual(sum(gen.EXPECTED_CENSUS.values()), 33)

    def test_routed_netlist_passes_census_with_one_parse(self):
        rc, out, err, events = self.run_generator(ROUTED)
        self.assertEqual((rc, err, events), (0, "", ["parse", "resolve"]))
        self.assertIn(
            f"wrote {self.out} (33 instances, 66 devices)", out
        )
        reference = self.out.read_text(encoding="utf-8")
        self.assertTrue(
            reference.startswith("* LVS reference for the SAR ADC"), reference
        )
        self.assertIn(f".SUBCKT top_glue CLK DOUT9 ", _body(reference))
        mcards = sum(line.startswith("M") for line in reference.splitlines())
        self.assertEqual(mcards, 66)
        self.assertTrue(_body(reference).rstrip().endswith(".ENDS top_glue"))

    def test_dropped_instance_refuses_before_the_pdk_is_resolved(self):
        routed = ROUTED.read_text(encoding="utf-8")
        dropped = self.write_netlist(
            "dropped.v", routed.replace(_first_inv_statement(routed), "", 1)
        )
        self.assert_census_refused(self.run_generator(dropped), dropped, found_inv=2)

    def test_extra_instance_refuses_before_the_pdk_is_resolved(self):
        routed = ROUTED.read_text(encoding="utf-8")
        statement = _first_inv_statement(routed)
        renamed = re.sub(r"^(\S+\s+)(\S+)", r"\1\2_dup", statement, count=1)
        extra = self.write_netlist(
            "extra.v", routed.replace(statement, statement + renamed, 1)
        )
        self.assert_census_refused(self.run_generator(extra), extra, found_inv=4)

    def test_reference_is_built_from_the_instances_the_census_checked(self):
        rc, _, err, _ = self.run_generator(ROUTED)
        self.assertEqual((rc, err), (0, ""))
        stable = _body(self.out.read_text(encoding="utf-8"))
        netlist = self.write_netlist("mutating.v", ROUTED.read_text(encoding="utf-8"))

        def drop_one_behind_the_census():
            """The file changes between the census check and the emission --
            the window the old second parse used to read from."""
            text = netlist.read_text(encoding="utf-8")
            netlist.write_text(
                text.replace(_first_inv_statement(text), "", 1), encoding="utf-8"
            )

        rc, out, err, events = self.run_generator(
            netlist, after_resolve=drop_one_behind_the_census
        )
        self.assertEqual((rc, err, events), (0, "", ["parse", "resolve"]))
        self.assertIn("(33 instances, 66 devices)", out)
        self.assertEqual(_body(self.out.read_text(encoding="utf-8")), stable)

    def test_missing_netlist_names_this_blocks_run_flow(self):
        missing = self.tmp / "does-not-exist.v"
        rc, out, err, events = self.run_generator(missing)
        self.assertEqual((rc, out, events), (1, "", []))
        self.assertEqual(
            err,
            f"generate-lvs-reference.py: netlist not found: {missing}\n"
            "  (run layout/top-glue/bin/run-flow.sh first, or pass an explicit path)\n",
        )

    def test_cli_contract_is_preserved(self):
        self.assertEqual(
            gen.DEFAULT_NETLIST,
            str(BLOCK_DIR / "requests" / ".klt" / "place-and-route")
            + "/top_glue_post_route.v",
        )
        self.assertEqual(
            gen.OUT_PATH,
            str(BLOCK_DIR / "reference" / "top_glue.lvs-reference.spice"),
        )
        # No positional argument: `DEFAULT_NETLIST` is the path diagnosed
        # (pointed at a nonexistent fixture so a host that has run the flow
        # and left the real default behind cannot change the outcome).
        default = self.tmp / "default.v"
        with mock.patch.object(gen, "DEFAULT_NETLIST", str(default)):
            rc, out, err, events = self.run_generator()
        self.assertEqual((rc, out, events), (1, "", []))
        self.assertEqual(
            err,
            f"generate-lvs-reference.py: netlist not found: {default}\n"
            "  (run layout/top-glue/bin/run-flow.sh first, or pass an explicit path)\n",
        )


if __name__ == "__main__":
    unittest.main()
