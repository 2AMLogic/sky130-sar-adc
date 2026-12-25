"""Unit tests for sim/supply-impedance-sensitivity/ (issue #378, DR-012's own
open item) -- pure deck assembly and arithmetic; no ngspice/PDK required, per
the PDK-free unit-test convention sim/tests/test_harness.py and
sim/tests/test_full_conversion.py established (sim/selftest.sh stage 1/4).

This campaign is unusually easy to get silently wrong, because every failure
mode below still *simulates cleanly* and still writes a plausible record. Each
test here pins one of them:

1. **The `GND` rename is load-bearing, not cosmetic.** ngspice aliases a node
   literally named `gnd` onto the global ground node `0`. A series element on a
   net still called `GND` is therefore shorted out, and every bonded arm would
   quietly reproduce the ideal case -- a whole campaign of four identical
   answers, with nothing in the log to say so. So: the rename happens on device
   cards, and no bare `GND` token survives on one.

2. **The package values must match the decision record that ratifies them.**
   `spec/decision-records/DR-015-package-parasitic-assumption.md` states the
   R/L table; the runner computes it. A transcription drift between the two is
   exactly the "folklore" failure mode DR-015's own Context section names, and
   the draft of that record shipped with precisely that bug (its bond-wire row
   quoted the package total, 1.914 nH, instead of the wire's own 1.414 nH).
   So: the numbers in the record are parsed back out of the Markdown and
   compared against the code that produced them.

3. **The textbook formulas must be the textbook formulas.** Recomputed here
   from the constants, independently of the runner's own helpers.

4. **`package` and `package-r-only` must differ in exactly one element.** The
   bond-inductance ablation the record reports is only an ablation if that is
   true; if a later edit changed the resistance too, the record would keep
   calling a two-element difference a single-mechanism number.

5. **The control arm must really be zero-impedance.** `ideal` must place every
   source on the die node itself, and must leave the committed fragment's own
   supply cards untouched -- otherwise the baseline this campaign measures
   everything against is not the baseline every other `sim/` campaign runs.

6. **The stimulus must be the committed fragment, verbatim.** The value of this
   campaign is that it changes the supply network and nothing else, so the
   assembled deck is checked to still carry the fragment's `.tran` card and its
   code-reading `.meas` cards unmodified.
"""

from __future__ import annotations

import json
import math
import re
import sys
import unittest
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
EXPERIMENT_DIR = SIM_DIR / "supply-impedance-sensitivity"
FULL_CONVERSION_DIR = SIM_DIR / "full-conversion-transient"
CHIPALOOZA_DIR = REPO_ROOT / "docs" / "chipalooza"
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(FULL_CONVERSION_DIR))
sys.path.insert(0, str(EXPERIMENT_DIR))
sys.path.insert(0, str(CHIPALOOZA_DIR))

# The CLI entry point, plus the per-campaign modules issue #848 split out of
# it. Each name is addressed through its OWNING module rather than re-exported
# by the entry point, so a reader of a failure sees which campaign owns the
# thing that broke -- and so that rebinding `si_common.EXPERIMENT_DIR` below
# (the record-writer tests' temp-directory redirect) reaches every writer,
# which a `from ... import EXPERIMENT_DIR` copy would not.
import check_proposal_citations as checker  # noqa: E402
import provenance_fixture  # noqa: E402
import run_supply_impedance as si  # noqa: E402
from supply_impedance_campaigns import arm_comparison as si_arm  # noqa: E402
from supply_impedance_campaigns import common as si_common  # noqa: E402
from supply_impedance_campaigns import decap_esr as si_decap  # noqa: E402
from supply_impedance_campaigns import midscale_probe as si_probe  # noqa: E402
from supply_impedance_campaigns import null_sweep as si_null_sweep  # noqa: E402
from supply_impedance_campaigns import sweep as si_sweep  # noqa: E402

DR015 = REPO_ROOT / "spec" / "decision-records" / "DR-015-package-parasitic-assumption.md"
DR012 = REPO_ROOT / "spec" / "decision-records" / "DR-012-analog-ground-pad.md"


class TestGroundRename(unittest.TestCase):
    """The rename that keeps a series element in the ground return from being
    shorted onto ngspice's global node 0."""

    def setUp(self) -> None:
        self.dut = si_common.fc.dut_text()

    def test_rename_happens_on_device_cards(self) -> None:
        patched, hits = si_common.patch_dut_ground(self.dut)
        self.assertGreater(hits, 0, "no GND net reference was renamed")
        self.assertIn(si_common.GND_DIE, patched)

    def test_no_bare_gnd_token_survives_on_a_device_card(self) -> None:
        """The whole campaign rests on this: a surviving bare `GND` token on a
        device card is a node ngspice silently merges with `0`."""
        patched, _hits = si_common.patch_dut_ground(self.dut)
        offenders = [
            line
            for line in patched.splitlines()
            if not line.lstrip().startswith("*")
            and re.search(r"(?<![\w.$])GND(?![\w.$])", line, re.IGNORECASE)
        ]
        self.assertEqual(offenders, [], f"bare GND token survived on: {offenders[:3]}")

    def test_vgnd_is_not_collateral_damage(self) -> None:
        """`VGND` is the *digital* ground and a different net; the rename must
        not touch it, or the two domains DR-010 partitions would be merged."""
        patched, _hits = si_common.patch_dut_ground(self.dut)
        self.assertIn("VGND", patched)
        self.assertNotIn("V" + si_common.GND_DIE, patched)

    def test_a_netlist_without_a_gnd_port_is_refused(self) -> None:
        """If `design/sar_adc_top.spice` ever stops declaring the `GND` port,
        DR-012's subject has changed and this campaign must be re-derived
        rather than quietly run against a different interface."""
        with self.assertRaises(RuntimeError):
            si_common.patch_dut_ground("**.subckt sar_adc_top VDD VPWR VGND\nM1 a b c d nfet\n.end\n")


class TestPdkBareGndGuard(unittest.TestCase):
    """The PDK is the one body of SPICE this campaign includes but does not
    rewrite. A `GND`-named node in there would reach global `0` directly and
    bypass the series network, so the guard is exercised here against a fake
    PDK tree -- no real PDK needed, per this file's PDK-free convention."""

    class _FakePdk:
        def __init__(self, variant_dir: Path) -> None:
            self.variant_dir = variant_dir

    def _tree(self, tmp: Path, stdcell_body: str, model_body: str) -> "_FakePdk":  # type: ignore[name-defined]
        spice = tmp / "libs.ref" / "sky130_fd_sc_hd" / "spice"
        spice.mkdir(parents=True)
        (spice / "sky130_fd_sc_hd.spice").write_text(stdcell_body)
        models = tmp / "libs.tech" / "ngspice"
        models.mkdir(parents=True)
        (models / "sky130.lib.spice").write_text(model_body)
        return self._FakePdk(tmp)

    def test_a_clean_pdk_reports_no_offenders(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            info = self._tree(
                Path(d),
                ".subckt inv A Y VPWR VGND VPB VNB\nM1 Y A VGND VNB nfet\n.ends\n",
                ".model nfet nmos level=54\n",
            )
            self.assertEqual(si_common.check_pdk_has_no_bare_gnd_node(info), [])

    def test_a_gnd_node_in_the_standard_cells_is_caught(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            info = self._tree(
                Path(d),
                ".subckt inv A Y VPWR VGND\nM1 Y A GND GND nfet\n.ends\n",
                ".model nfet nmos level=54\n",
            )
            self.assertTrue(si_common.check_pdk_has_no_bare_gnd_node(info))

    def test_a_gnd_node_in_the_model_library_is_caught(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            info = self._tree(
                Path(d),
                ".subckt inv A Y VPWR VGND\n.ends\n",
                ".subckt nfet_01v8 d g s\nM1 d g s GND nmos\n.ends\n",
            )
            self.assertTrue(si_common.check_pdk_has_no_bare_gnd_node(info))

    def test_a_gnd_mention_in_a_comment_is_not_an_offender(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            info = self._tree(
                Path(d),
                "* this cell ties its bulk to GND conceptually\n.subckt inv A Y\n.ends\n",
                "; GND is mentioned here too\n.model nfet nmos\n",
            )
            self.assertEqual(si_common.check_pdk_has_no_bare_gnd_node(info), [])

    def test_vgnd_is_not_mistaken_for_gnd(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            info = self._tree(
                Path(d),
                ".subckt inv A Y VPWR VGND\nM1 Y A VGND VGND nfet\n.ends\n",
                ".model nfet nmos\n",
            )
            self.assertEqual(si_common.check_pdk_has_no_bare_gnd_node(info), [])


class TestPackageAssumptionMatchesDR015(unittest.TestCase):
    """The runner's constants and DR-015's table are one fact stated twice."""

    def setUp(self) -> None:
        self.text = DR015.read_text()

    def _nh(self, pattern: str) -> float:
        m = re.search(pattern, self.text)
        self.assertIsNotNone(m, f"DR-015 no longer states {pattern!r}")
        return float(m.group(1))

    def test_dr015_exists_and_is_referenced_by_the_runner(self) -> None:
        self.assertTrue(DR015.is_file(), "DR-015 is missing; the values are unratified")
        self.assertIn("DR-015", (EXPERIMENT_DIR / "run_supply_impedance.py").read_text())
        self.assertIn("DR-015", (EXPERIMENT_DIR / "README.md").read_text())

    def test_bond_wire_inductance_row_matches_the_code(self) -> None:
        stated = self._nh(r"bond wire.*?`L = ([0-9.]+) nH`")
        self.assertAlmostEqual(stated, si_common.BOND_L_H * 1e9, places=2)

    def test_bond_wire_resistance_row_matches_the_code(self) -> None:
        m = re.search(r"bond wire.*?`R = ([0-9.]+) m", self.text)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(float(m.group(1)), si_common.BOND_R_OHM * 1e3, places=1)

    def test_per_terminal_total_row_matches_the_code(self) -> None:
        stated_l = self._nh(r"total, per terminal.*?`L = ([0-9.]+) nH")
        m = re.search(r"total, per terminal.*?R = ([0-9.]+) m", self.text)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(stated_l, si_common.PACKAGE_L_H * 1e9, places=2)
        self.assertAlmostEqual(float(m.group(1)), si_common.PACKAGE_R_OHM * 1e3, places=1)

    def test_total_is_the_wire_plus_the_stated_allowance(self) -> None:
        """The table is an addition; check it adds up rather than trusting it."""
        self.assertAlmostEqual(
            si_common.PACKAGE_L_H, si_common.BOND_L_H + si_common.LEAD_FRAME_L_NH * 1e-9, places=15
        )
        self.assertAlmostEqual(
            si_common.PACKAGE_R_OHM, si_common.BOND_R_OHM + si_common.LEAD_FRAME_R_MOHM * 1e-3, places=12
        )

    def test_substrate_stand_ins_match_the_code(self) -> None:
        m = re.search(r"`R_SUB = ([0-9.]+) ", self.text)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(float(m.group(1)), si_common.R_SUB_OHM, places=3)
        self.assertIn("R_SUBX", self.text)

    def test_dr015_does_not_claim_to_be_a_package_selection(self) -> None:
        """CLAUDE.md's clean-room rule: these values may not be presented as a
        real package's parasitics, and the record must say so in its own text."""
        self.assertIn("not a package selection", self.text)


class TestBondWireArithmetic(unittest.TestCase):
    """The textbook expressions, recomputed independently of the runner."""

    def test_round_wire_self_inductance(self) -> None:
        length_m = si_common.BOND_WIRE_LENGTH_MM * 1e-3
        radius_m = 0.5 * si_common.BOND_WIRE_DIAMETER_UM * 1e-6
        expected = (
            (4.0e-7 * math.pi) * length_m / (2.0 * math.pi)
        ) * (math.log(2.0 * length_m / radius_m) - 0.75)
        self.assertAlmostEqual(si_common.BOND_L_H, expected, places=15)

    def test_wire_resistance_is_rho_l_over_area(self) -> None:
        radius_m = 0.5 * si_common.BOND_WIRE_DIAMETER_UM * 1e-6
        expected = (
            si_common.GOLD_RESISTIVITY_OHM_M * (si_common.BOND_WIRE_LENGTH_MM * 1e-3) / (math.pi * radius_m**2)
        )
        self.assertAlmostEqual(si_common.BOND_R_OHM, expected, places=15)

    def test_values_are_physically_plausible_for_a_short_fine_bond_wire(self) -> None:
        """A sanity band, not a spec: a ~1.5 mm 1-mil wire is order-1 nH and
        order-100 mOhm. A value outside this means a unit slipped."""
        self.assertTrue(0.5e-9 < si_common.BOND_L_H < 5e-9, si_common.BOND_L_H)
        self.assertTrue(10e-3 < si_common.BOND_R_OHM < 1.0, si_common.BOND_R_OHM)


class TestArms(unittest.TestCase):
    def test_network_match_ignores_arm_name_and_summary(self) -> None:
        base = si_common.ARMS_BY_NAME["package"]
        renamed = replace(base, name="fixture", summary="same circuit")
        self.assertTrue(si_common.arm_networks_match(base, renamed))

    def test_network_match_detects_a_changed_card(self) -> None:
        self.assertFalse(
            si_common.arm_networks_match(
                si_null_sweep.null_sweep_arm(3.0),
                si_null_sweep.null_sweep_arm(30.0),
            )
        )

    def test_control_arm_is_truly_zero_impedance(self) -> None:
        ideal = si_common.ARMS_BY_NAME[si_common.CONTROL_ARM]
        self.assertEqual(set(ideal.bonds), set(si_common.TERMINAL_ORDER))
        for terminal, bond in ideal.bonds.items():
            self.assertIsNone(bond, f"{terminal} carries an impedance in the control arm")

    def test_control_arm_leaves_the_committed_fragment_untouched(self) -> None:
        fragment = si_common.tb.FRAGMENT_PATH.read_text()
        self.assertEqual(
            si_common.patch_fragment_supplies(fragment, si_common.ARMS_BY_NAME[si_common.CONTROL_ARM]),
            fragment,
            "the control arm re-pointed a supply source it should have left alone",
        )

    def test_control_arm_emits_a_die_side_ground_source_and_no_series_element(self) -> None:
        cards = si_common.arm_network_lines(si_common.ARMS_BY_NAME[si_common.CONTROL_ARM])
        self.assertIn(f"VGNDA {si_common.GND_DIE} 0 DC 0", cards)
        self.assertEqual([c for c in cards if re.match(r"^L[A-Z]", c)], [])

    def test_package_and_package_r_only_differ_in_exactly_one_element(self) -> None:
        """The bond-inductance single-mechanism number depends on this."""
        full = si_common.ARMS_BY_NAME["package"]
        r_only = si_common.ARMS_BY_NAME["package-r-only"]
        self.assertEqual(set(full.bonds), set(r_only.bonds))
        self.assertEqual(full.substrate, r_only.substrate)
        for terminal in full.bonds:
            self.assertAlmostEqual(
                full.bonds[terminal].r_ohm, r_only.bonds[terminal].r_ohm, places=12
            )
            self.assertGreater(full.bonds[terminal].l_h, 0.0)
            self.assertEqual(r_only.bonds[terminal].l_h, 0.0)

    def test_substrate_arm_is_not_presented_as_an_ablation_of_package(self) -> None:
        """Its resistance is orders of magnitude larger, so a difference against
        `package` would confound two changes. The code must say so."""
        self.assertGreater(si_common.R_SUB_OHM, 10.0 * si_common.PACKAGE_R_OHM)
        self.assertIn("not an ablation", si_common.ARMS_BY_NAME["substrate"].summary.lower())

    def test_no_gnd_pad_arm_gives_gnd_no_bond_of_its_own(self) -> None:
        arm = si_common.ARMS_BY_NAME["no-gnd-pad"]
        self.assertNotIn("GND", arm.bonds)
        for terminal in ("VDD", "VPWR", "VGND"):
            self.assertIsNotNone(arm.bonds[terminal])
        cards = si_common.arm_network_lines(arm)
        self.assertEqual([c for c in cards if c.startswith("VGNDA ")], [])
        self.assertTrue(any(c.startswith(f"RSUBX {si_common.GND_DIE} VGND") for c in cards))

    def test_every_arm_carries_the_substrate_link_dr012_measured(self) -> None:
        for arm in si_common.ARMS:
            self.assertEqual(
                arm.substrate,
                (("RSUBX", si_common.GND_DIE, "VGND", si_common.R_SUBX_OHM),),
                f"arm {arm.name} does not carry the GND/VGND substrate link",
            )

    def test_a_resistance_only_bond_emits_a_resistor_not_a_zero_inductor(self) -> None:
        for name in ("package-r-only", "substrate"):
            cards = si_common.arm_network_lines(si_common.ARMS_BY_NAME[name])
            self.assertEqual([c for c in cards if re.match(r"^L[A-Z]", c)], [], name)
            self.assertTrue(any(re.match(r"^R(VDD|VGND|GND|VPWR)\b", c) for c in cards), name)

    def test_bonded_arms_repoint_only_the_fragment_cards_they_bond(self) -> None:
        fragment = si_common.tb.FRAGMENT_PATH.read_text()
        patched = si_common.patch_fragment_supplies(fragment, si_common.ARMS_BY_NAME["package"])
        for terminal in ("VDD", "VPWR", "VGND"):
            spec = si_common.TERMINALS[terminal]
            self.assertIn(f"{spec['source']} {spec['board']} 0 ", patched)
            self.assertNotIn(spec["card"], patched)
        # The reference sources are a different experiment and stay at the die.
        for card in ("VVREFP", "VVCM", "VVREFN"):
            if card in fragment:
                self.assertIn(card, patched)

    def test_source_instance_names_are_preserved_so_meas_cards_still_work(self) -> None:
        """The fragment's own `.meas tran i_vdd avg i(vvdd)` cards must keep
        measuring the current delivered from the board."""
        patched = si_common.patch_fragment_supplies(
            si_common.tb.FRAGMENT_PATH.read_text(), si_common.ARMS_BY_NAME["package"]
        )
        for source in ("VVDD", "VVPWR", "VVGND"):
            self.assertRegex(patched, rf"(?m)^{source}\s")

    def test_substrate_link_carries_no_current_in_the_control(self) -> None:
        """Both of its ends are ideal-source-held at 0 V in `ideal`, which is
        what makes the control a clean baseline rather than a fifth network."""
        ideal = si_common.ARMS_BY_NAME[si_common.CONTROL_ARM]
        self.assertIsNone(ideal.bonds["GND"])
        self.assertIsNone(ideal.bonds["VGND"])


class TestGroundPadAblation(unittest.TestCase):
    """`no-gnd-pad` vs `package` is the pair DR-012 actually decided between,
    and the record may only present it as an ablation if the two decks really
    do differ in exactly one element (issue #409, item 2)."""

    def _point(self, arm: str, cid: str, codes: list[int], gnd_pp: float) -> dict:
        return {
            "arm": arm,
            "corner_id": cid,
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, codes))
            ],
            "extras": {"gnd_die_pp": gnd_pp},
        }

    def test_no_gnd_pad_and_package_differ_in_exactly_one_element(self) -> None:
        null_opt = si_common.ARMS_BY_NAME["no-gnd-pad"]
        as_built = si_common.ARMS_BY_NAME["package"]
        # The one element: GND's own bond, present in one arm and absent in the
        # other. Everything else -- the other three bonds and the substrate
        # link -- must be identical, or the difference confounds two changes.
        self.assertEqual(set(as_built.bonds) - set(null_opt.bonds), {"GND"})
        self.assertEqual(null_opt.substrate, as_built.substrate)
        for terminal in null_opt.bonds:
            self.assertAlmostEqual(
                null_opt.bonds[terminal].r_ohm, as_built.bonds[terminal].r_ohm, places=12
            )
            self.assertAlmostEqual(
                null_opt.bonds[terminal].l_h, as_built.bonds[terminal].l_h, places=15
            )

    def test_the_two_decks_differ_only_in_the_ground_terminal_s_cards(self) -> None:
        """The same claim one level down: on the cards themselves, not just on
        the dataclass."""
        null_cards = set(si_common.arm_network_lines(si_common.ARMS_BY_NAME["no-gnd-pad"]))
        built_cards = set(si_common.arm_network_lines(si_common.ARMS_BY_NAME["package"]))
        only_in_as_built = {c for c in built_cards - null_cards if not c.startswith("*")}
        self.assertTrue(
            all(re.match(r"^(VGNDA|LGND|RGND)\b", c) for c in only_in_as_built),
            f"the two arms differ in more than GND's own cards: {only_in_as_built}",
        )

    def test_the_ablation_is_reported_when_both_arms_ran(self) -> None:
        points = [
            self._point("package", "tt_27c_1.80v", [10, 20, 30, 40, 50], 37.0e-3),
            self._point("no-gnd-pad", "tt_27c_1.80v", [10, 20, 33, 40, 50], 74.0e-3),
        ]
        lines = si_arm.gnd_pad_ablation_lines(points, ["package", "no-gnd-pad"], ["tt_27c_1.80v"])
        self.assertEqual(len(lines), 1)
        self.assertIn("3 LSB", lines[0])
        self.assertIn("74.000 mV vs 37.000 mV", lines[0])
        self.assertIn("2.0x", lines[0])

    def test_a_record_without_the_null_option_says_nothing_about_the_pad(self) -> None:
        """No noise in the records that omit the expensive arm: the omission
        section already explains it."""
        self.assertEqual(si_arm.gnd_pad_ablation_lines([], ["ideal", "package"], ["tt_27c_1.80v"]), [])

    def test_the_null_option_without_its_as_built_twin_is_not_an_ablation(self) -> None:
        lines = si_arm.gnd_pad_ablation_lines([], ["ideal", "no-gnd-pad"], ["tt_27c_1.80v"])
        self.assertEqual(len(lines), 1)
        self.assertIn("not available", lines[0])

    def test_the_bond_ablation_drops_its_uniqueness_claim_when_this_one_also_ran(self) -> None:
        """Records are append-only, so an unconditional "this is the only
        single-mechanism number" would be permanently false in any record that
        also carries the ground-pad ablation. It must be conditional."""
        points = [
            self._point("package", "tt_27c_1.80v", [10, 20, 30, 40, 50], 37.0e-3),
            self._point("package-r-only", "tt_27c_1.80v", [10, 20, 30, 40, 50], 0.059e-3),
            self._point("no-gnd-pad", "tt_27c_1.80v", [10, 20, 33, 40, 50], 74.0e-3),
        ]
        arms = ["ideal", "package-r-only", "package", "no-gnd-pad"]
        bond = si_arm.ablation_lines(points, arms, ["tt_27c_1.80v"])
        self.assertEqual(len(bond), 1)
        self.assertNotIn("only single-mechanism number", bond[0])
        self.assertIn("two single-mechanism numbers in this record", bond[0])
        # and the sibling it now names is actually emitted into the same record
        self.assertTrue(si_arm.gnd_pad_ablation_lines(points, arms, ["tt_27c_1.80v"]))

    def test_the_bond_ablation_keeps_its_uniqueness_claim_when_it_stands_alone(self) -> None:
        """The committed four-arm record really does carry exactly one
        single-mechanism number, and must keep saying so."""
        points = [
            self._point("package", "tt_27c_1.80v", [10, 20, 30, 40, 50], 37.0e-3),
            self._point("package-r-only", "tt_27c_1.80v", [10, 20, 30, 40, 50], 0.059e-3),
        ]
        arms = ["ideal", "package-r-only", "package", "substrate"]
        bond = si_arm.ablation_lines(points, arms, ["tt_27c_1.80v"])
        self.assertEqual(len(bond), 1)
        self.assertIn("This is the only single-mechanism number in this record.", bond[0])
        self.assertEqual(si_arm.gnd_pad_ablation_lines(points, arms, ["tt_27c_1.80v"]), [])

    def test_every_arm_has_a_standing_omission_reason(self) -> None:
        """A record that omits an arm must be able to say why -- an unexplained
        omission is not a valid record (`sim/README.md`)."""
        for arm in si_common.ARMS:
            if arm.name == si_common.CONTROL_ARM:
                continue  # the control can never be omitted (the CLI refuses)
            self.assertIn(arm.name, si_common.ARM_OMISSION_NOTES)
            self.assertTrue(si_common.ARM_OMISSION_NOTES[arm.name].strip())


class TestExtraMeasurements(unittest.TestCase):
    def test_rail_probes_watch_the_die_side_nodes(self) -> None:
        nodes = {node for _name, node, _label in si_common.RAIL_PROBES}
        self.assertEqual(nodes, {si_common.GND_DIE, "VGND", "VDD", "VPWR"})

    def test_ground_bond_current_is_measured_only_where_a_bond_exists(self) -> None:
        self.assertIn("i_gnda", si_common.extra_measure_names(si_common.ARMS_BY_NAME["package"]))
        self.assertNotIn("i_gnda", si_common.extra_measure_names(si_common.ARMS_BY_NAME["no-gnd-pad"]))

    def test_excursion_window_is_the_fragment_s_own_current_averaging_window(self) -> None:
        """One window for every number in the record, so a rail excursion and a
        supply current in the same row describe the same instant of time."""
        t0, t1 = si_common._idd_window_ns()
        self.assertLess(t0, t1)
        self.assertAlmostEqual(
            t0, si_common.tb.t_edge_ns(si_common.tb.PHASES_PER_CONVERSION * si_common.tb.IDD_CONVERSION), places=6
        )
        for line in si_common.extra_measure_lines(si_common.ARMS_BY_NAME["package"]):
            if line.startswith(".meas"):
                self.assertIn(f"from={t0:.4f}n", line)
                self.assertIn(f"to={t1:.4f}n", line)


class TestCodeComparison(unittest.TestCase):
    def _point(self, codes: list[int | None]) -> dict:
        return {
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, codes))
            ]
        }

    def test_near_full_scale_inputs_are_excluded_from_the_delta(self) -> None:
        """They are already wrong by ~100 LSB at every corner (issue #267), so a
        change there cannot be attributed to supply impedance."""
        point = self._point([0] * len(si_common.tb.INPUT_FRACTIONS))
        kept = {cv["fraction"] for cv in si_common.mid_scale_conversions(point)}
        self.assertTrue(all(abs(f) <= 0.5 for f in kept))
        self.assertTrue(any(abs(f) > 0.5 for f in si_common.tb.INPUT_FRACTIONS))

    def test_worst_mid_scale_delta_ignores_the_excluded_columns(self) -> None:
        control = self._point([100 if abs(f) > 0.5 else 500 for f in si_common.tb.INPUT_FRACTIONS])
        point = self._point(
            [900 if abs(f) > 0.5 else 502 for f in si_common.tb.INPUT_FRACTIONS]
        )
        self.assertEqual(si_common.worst_mid_scale_delta(point, control), 2)

    def test_a_missing_code_is_reported_as_none_not_as_zero(self) -> None:
        control = self._point([500] * len(si_common.tb.INPUT_FRACTIONS))
        point = self._point([None] * len(si_common.tb.INPUT_FRACTIONS))
        self.assertIsNone(si_common.worst_mid_scale_delta(point, control))


class TestLogCache(unittest.TestCase):
    """`--log-cache` makes an interrupted campaign restartable. Its whole value
    rests on the identity gate: a cached log is reusable ONLY if it provably
    belongs to the same deck on the same toolchain, or the cache becomes a route
    by which a stale number reaches an append-only record."""

    class _FakePdk:
        variant = "sky130A"
        open_pdks_commit_expected = "b" * 40

        def __init__(self, tmp: Path) -> None:
            self.variant_dir = tmp

    def setUp(self) -> None:
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self._tmp.name)
        self.deck = "* deck\n.end\n"
        self.pdk = self._FakePdk(self.cache)
        self._orig_commit = si_common.pdk.resolved_commit_verified
        self._orig_ngspice = si_common.toolchain._ngspice_version
        si_common.pdk.resolved_commit_verified = lambda _info: "commit-a"  # type: ignore[assignment]
        si_common.toolchain._ngspice_version = lambda: "ngspice-46"  # type: ignore[assignment]

    def tearDown(self) -> None:
        si_common.pdk.resolved_commit_verified = self._orig_commit  # type: ignore[assignment]
        si_common.toolchain._ngspice_version = self._orig_ngspice  # type: ignore[assignment]
        self._tmp.cleanup()

    def test_no_cache_directory_means_never_reuse(self) -> None:
        self.assertIsNone(si_common.load_cached_run(None, "ideal@c", self.deck, self.pdk))

    def test_a_stored_log_round_trips_with_its_wall_clock(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 12.5)
        self.assertEqual(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk), ("LOG", 12.5))

    def test_a_changed_deck_is_not_reused(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        self.assertIsNone(
            si_common.load_cached_run(self.cache, "ideal@c", self.deck + "* edited\n", self.pdk)
        )

    def test_a_different_open_pdks_commit_is_not_reused(self) -> None:
        """Records from different model libraries are not comparable
        (`sim/README.md`), so neither are their logs."""
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        si_common.pdk.resolved_commit_verified = lambda _info: "commit-b"  # type: ignore[assignment]
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))

    def test_a_different_ngspice_version_is_not_reused(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        si_common.toolchain._ngspice_version = lambda: "ngspice-47"  # type: ignore[assignment]
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))

    def test_a_corrupt_sidecar_is_not_reused(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        (self.cache / "ideal__c.json").write_text("{not json")
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))

    def test_a_log_without_its_sidecar_is_not_reused(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        (self.cache / "ideal__c.json").unlink()
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))

    def test_the_sidecar_records_every_identity_field_it_gates_on(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        meta = json.loads((self.cache / "ideal__c.json").read_text())
        for field in ("deck_sha256", "open_pdks_commit", "pdk_variant", "ngspice"):
            self.assertIn(field, meta)

    def test_arms_do_not_collide_in_the_cache(self) -> None:
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "A", 1.0)
        si_common.store_cached_run(self.cache, "package@c", self.deck, self.pdk, "B", 2.0)
        self.assertEqual(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk)[0], "A")
        self.assertEqual(si_common.load_cached_run(self.cache, "package@c", self.deck, self.pdk)[0], "B")

    def test_a_sidecar_without_a_usable_wall_clock_is_not_reused(self) -> None:
        """A missing `wall_s` is a malformed sidecar, not a run that took 0 s:
        defaulting it would land `0` and `0.00x` in the record's wall-clock
        table as if measured."""
        for bad in ({}, {"wall_s": None}, {"wall_s": "ages"}):
            with self.subTest(bad=bad):
                si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
                meta = json.loads((self.cache / "ideal__c.json").read_text())
                meta.pop("wall_s")
                meta.update(bad)
                (self.cache / "ideal__c.json").write_text(json.dumps(meta))
                self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))


class TestLogCacheRefusesUnverifiableProvenance(unittest.TestCase):
    """The identity gate must act on `pdk.resolved_commit_verified()`, never on
    `pdk.resolved_commit()`.

    `resolved_commit()` is a *display* string whose own docstring forbids
    treating it as proof of the install: for any non-volare install -- which
    `toolchain.check_env()` only *warns* about, so it reaches a real run -- it
    returns the same constant fallback whatever library is actually installed.
    A gate keyed on it would hand back library A's log for a run against
    library B, which is exactly the stale number `sim/README.md`'s append-only
    records must never absorb."""

    def setUp(self) -> None:
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self._tmp.name)
        self.deck = "* deck\n.end\n"
        self.pdk = TestLogCache._FakePdk(self.cache)
        self._orig_verified = si_common.pdk.resolved_commit_verified
        self._orig_display = si_common.pdk.resolved_commit
        self._orig_ngspice = si_common.toolchain._ngspice_version
        si_common.toolchain._ngspice_version = lambda: "ngspice-46"  # type: ignore[assignment]

    def tearDown(self) -> None:
        si_common.pdk.resolved_commit_verified = self._orig_verified  # type: ignore[assignment]
        si_common.pdk.resolved_commit = self._orig_display  # type: ignore[assignment]
        si_common.toolchain._ngspice_version = self._orig_ngspice  # type: ignore[assignment]
        self._tmp.cleanup()

    def test_the_display_fallback_really_is_the_same_string_for_two_installs(self) -> None:
        """The premise, checked against the real `pdk` functions rather than a
        stub: two different non-volare installs are indistinguishable through
        `resolved_commit()` and both unverifiable through
        `resolved_commit_verified()`."""
        a = TestLogCache._FakePdk(self.cache / "install-a")
        b = TestLogCache._FakePdk(self.cache / "install-b")
        self.assertEqual(si_common.pdk.resolved_commit(a), si_common.pdk.resolved_commit(b))
        self.assertIn("unverified", si_common.pdk.resolved_commit(a))
        self.assertIsNone(si_common.pdk.resolved_commit_verified(a))
        self.assertIsNone(si_common.pdk.resolved_commit_verified(b))

    def test_an_unverifiable_pdk_provenance_has_no_cache_identity(self) -> None:
        si_common.pdk.resolved_commit_verified = lambda _info: None  # type: ignore[assignment]
        self.assertIsNone(si_common._cache_identity(self.deck, self.pdk))

    def test_an_unverifiable_pdk_provenance_is_never_reused(self) -> None:
        """Stored while provenance was verifiable, read back after the install
        became one this harness cannot vouch for: a miss, not a match."""
        si_common.pdk.resolved_commit_verified = lambda _info: "c" * 40  # type: ignore[assignment]
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        si_common.pdk.resolved_commit_verified = lambda _info: None  # type: ignore[assignment]
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))

    def test_two_different_unverifiable_installs_do_not_false_match(self) -> None:
        """The concrete failure the gate exists to prevent, written as the
        pre-fix cache would have written it: a sidecar carrying the display
        fallback string, read on a *different* non-volare install that produces
        that identical string. Gating on the display value would reuse library
        A's log for a run against library B."""
        display = si_common.pdk.resolved_commit(self.pdk)
        meta = {
            "deck_sha256": si_common.evidence.sha256_text(self.deck),
            "open_pdks_commit": display,  # what the display-string gate stored
            "pdk_variant": self.pdk.variant,
            "ngspice": "ngspice-46",
            "wall_s": 1.0,
            "point_id": "ideal@c",
        }
        (self.cache / "ideal__c.log").write_text("LOG FROM LIBRARY A")
        (self.cache / "ideal__c.json").write_text(json.dumps(meta))

        other = TestLogCache._FakePdk(self.cache / "some-other-hand-install")
        self.assertEqual(si_common.pdk.resolved_commit(other), display)  # indistinguishable
        si_common.pdk.resolved_commit_verified = lambda _info: None  # type: ignore[assignment]
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, other))

    def test_an_unverifiable_pdk_provenance_is_never_stored(self) -> None:
        """A log with no provable identity is not worth keeping: storing it
        could only ever be cashed in by weakening the gate later."""
        si_common.pdk.resolved_commit_verified = lambda _info: None  # type: ignore[assignment]
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), [])

    def test_an_unreported_ngspice_version_is_neither_stored_nor_reused(self) -> None:
        """"unknown" == "unknown" is not a match; it is two hosts that both
        failed to answer."""
        si_common.pdk.resolved_commit_verified = lambda _info: "c" * 40  # type: ignore[assignment]
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 1.0)
        si_common.toolchain._ngspice_version = lambda: None  # type: ignore[assignment]
        self.assertIsNone(si_common._cache_identity(self.deck, self.pdk))
        self.assertIsNone(si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk))
        si_common.store_cached_run(self.cache, "package@c", self.deck, self.pdk, "LOG", 1.0)
        self.assertFalse((self.cache / "package__c.log").exists())

    def test_a_verified_install_still_round_trips(self) -> None:
        """The gate tightened, not broke: the ordinary volare-verified path is
        untouched."""
        si_common.pdk.resolved_commit_verified = lambda _info: "c" * 40  # type: ignore[assignment]
        si_common.store_cached_run(self.cache, "ideal@c", self.deck, self.pdk, "LOG", 7.5)
        self.assertEqual(
            si_common.load_cached_run(self.cache, "ideal@c", self.deck, self.pdk), ("LOG", 7.5)
        )
        meta = json.loads((self.cache / "ideal__c.json").read_text())
        self.assertEqual(meta["open_pdks_commit"], "c" * 40)
        self.assertNotIn("unverified", meta["open_pdks_commit"])


class TestInvocationFooter(unittest.TestCase):
    """`sim/check_spec_coverage.py` reads the footer to tie a record to its
    runner, and `sim/README.md` makes records non-rewritable -- so the footer
    must state the invocation that actually ran."""

    def test_default_arm_set_renders_the_canonical_command(self) -> None:
        line = si_arm.invocation_line([arm.name for arm in si_common.ARMS], False, "")
        self.assertEqual(
            line, "sim/supply-impedance-sensitivity/run_supply_impedance.py --record"
        )

    def test_a_subset_run_names_its_arms(self) -> None:
        line = si_arm.invocation_line(["ideal", "package"], False, "")
        self.assertIn("--arms ideal,package", line)

    def test_corners_and_supersedes_are_recorded(self) -> None:
        line = si_arm.invocation_line([arm.name for arm in si_common.ARMS], True, "20260101-000000-abcdef0")
        self.assertIn("--corners", line)
        self.assertIn("--supersedes 20260101-000000-abcdef0", line)

    def test_the_footer_stays_inside_the_indexed_cold_start_command(self) -> None:
        """`check_spec_coverage.py` fails `cold-start-record-mismatch` if the
        footer carries any token the indexed bench's documented `cold_start`
        does not. That is why a scheduling-only flag (`--log-cache`, whose
        argument is one machine's scratch directory) must never reach the
        footer, and why a record minted with a different `--arms` list needs its
        own bench entry rather than a quietly softened footer -- a failure that
        would otherwise only surface after the hours-long run that minted it."""
        index = json.loads((REPO_ROOT / "sim" / "spec-coverage.json").read_text())
        runner = "sim/supply-impedance-sensitivity/run_supply_impedance.py"
        benches = [
            bench
            for row in index["rows"]
            for bench in row.get("benches", [])
            if bench.get("runner") == runner
        ]
        self.assertTrue(benches, f"{runner} is not indexed in sim/spec-coverage.json")
        for bench in benches:
            tokens = bench["cold_start"].split()
            cold_tokens = set(tokens)
            if "--decap-esr" in cold_tokens:
                # The decoupling-tie ladder mints through its own writer and its
                # own footer function; the same gate applies to it, and its one
                # ladder flag must stay inside the indexed command.
                mults = (
                    tuple(
                        float(v)
                        for v in tokens[tokens.index("--decap-esr-mult") + 1].split(",")
                    )
                    if "--decap-esr-mult" in tokens
                    else si_decap.DECAP_ESR_MULTIPLIERS
                )
                footer = si_decap.decap_esr_invocation_line(mults, "")
            elif "--null-sweep" in cold_tokens:
                # The null-option ladder mints through its own writer and its
                # own footer function; the same gate applies to it, and its one
                # axis flag must stay inside the indexed command.
                rsub = (
                    tuple(
                        float(v)
                        for v in tokens[tokens.index("--null-sweep-rsub") + 1].split(",")
                    )
                    if "--null-sweep-rsub" in tokens
                    else si_null_sweep.NULL_SWEEP_RSUBX_OHM
                )
                footer = si_null_sweep.null_sweep_invocation_line(rsub, "")
            elif "--sweep" in cold_tokens:
                # The sweep mints through its own writer and its own footer
                # function; the same gate applies to it, and it has its own
                # pair of axis flags that must stay inside the indexed command.
                l_mults = (
                    tuple(float(v) for v in tokens[tokens.index("--sweep-l-mult") + 1].split(","))
                    if "--sweep-l-mult" in tokens
                    else si_sweep.SWEEP_L_MULTIPLIERS
                )
                rsubx = (
                    tuple(float(v) for v in tokens[tokens.index("--sweep-rsubx") + 1].split(","))
                    if "--sweep-rsubx" in tokens
                    else si_sweep.SWEEP_RSUBX_OHM
                )
                footer = si_sweep.sweep_invocation_line(l_mults, rsubx, "")
            else:
                arm_names = (
                    tokens[tokens.index("--arms") + 1].split(",")
                    if "--arms" in tokens
                    else [arm.name for arm in si_common.ARMS]
                )
                # A corner subset is part of the record's identity, so it
                # reaches the footer and must be inside the indexed command
                # too -- the same gate the arm list is held to.
                corner_points = (
                    tokens[tokens.index("--corner-points") + 1].split(",")
                    if "--corner-points" in tokens
                    else []
                )
                footer = si_arm.invocation_line(
                    arm_names, "--corners" in cold_tokens, "", corner_points
                )
            missing = [tok for tok in footer.split()[1:] if tok not in cold_tokens]
            self.assertEqual(
                missing, [], f"the footer would carry {missing}, absent from {bench['cold_start']}"
            )

    def test_the_documented_sweep_command_is_the_footer_the_sweep_would_write(self) -> None:
        """The half of the gate that CAN be checked before the run, is.

        `--sweep --record` is not in `sim/spec-coverage.json` yet, and cannot be:
        `check_spec_coverage.py` fails a bench entry that lists no evidence
        record (`bench-has-no-record`), so the entry lands with the record it
        names. That leaves `cold-start-undocumented` -- "the indexed command must
        appear verbatim in `documented_in`" -- checkable now against the README
        the entry will point at, which is the difference between discovering a
        drifted command before the hours and after them.
        """
        readme = (EXPERIMENT_DIR / "README.md").read_text()
        footer = si_sweep.sweep_invocation_line(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM, "")
        self.assertIn(
            f"python3 {footer}",
            readme,
            "the README does not document the exact command the default sweep would "
            "record in its own footer -- indexing that record would fail "
            "cold-start-undocumented",
        )

    def test_the_documented_null_sweep_command_is_the_footer_it_would_write(self) -> None:
        """Same pre-run half of the gate as the sweep's, for the same reason:
        `cold-start-undocumented` ("the indexed command must appear verbatim in
        `documented_in`") is checkable against the README before the hours are
        spent, and is the difference between finding a drifted command before
        the run and after it."""
        readme = (EXPERIMENT_DIR / "README.md").read_text()
        footer = si_null_sweep.null_sweep_invocation_line(si_null_sweep.NULL_SWEEP_RSUBX_OHM, "")
        self.assertIn(
            f"python3 {footer}",
            readme,
            "the README does not document the exact command the default "
            "null-option ladder would record in its own footer -- indexing that "
            "record would fail cold-start-undocumented",
        )

    def test_the_documented_decap_esr_command_is_the_footer_it_would_write(self) -> None:
        """Same pre-run half of the `cold-start-undocumented` gate the sweeps are
        held to, for the same reason: checkable before the hours, not after."""
        readme = (EXPERIMENT_DIR / "README.md").read_text()
        footer = si_decap.decap_esr_invocation_line(si_decap.DECAP_ESR_MULTIPLIERS, "")
        self.assertIn(
            f"python3 {footer}",
            readme,
            "the README does not document the exact command the default "
            "decoupling-tie ESR ladder would record in its own footer -- indexing "
            "that record would fail cold-start-undocumented",
        )

    def test_a_non_default_ladder_reaches_the_footer(self) -> None:
        line = si_decap.decap_esr_invocation_line((0.0, 0.33, 1.0), "")
        self.assertIn("--decap-esr-mult 0,0.33,1", line)

    def test_a_corner_subset_reaches_the_footer(self) -> None:
        """`--corner-points` changes WHAT WAS SIMULATED, so it is part of the
        record's identity and is stated -- the same rule that puts `--arms` in
        the footer and keeps `--log-cache` out of it."""
        line = si_arm.invocation_line(
            ["ideal", "package"], False, "", ["tt_27c_1.80v", "ss_27c_1.80v"]
        )
        self.assertIn("--corner-points tt_27c_1.80v,ss_27c_1.80v", line)
        self.assertNotIn("--corners ", line + " ")

    def test_a_full_grid_run_says_corners_not_a_nine_point_list(self) -> None:
        """The two flags are the same axis stated two ways; the footer names
        whichever one the run used, and never both."""
        line = si_arm.invocation_line([arm.name for arm in si_common.ARMS], True, "")
        self.assertIn("--corners", line)
        self.assertNotIn("--corner-points", line)

    def test_the_documented_corner_slice_command_is_the_footer_it_would_write(self) -> None:
        """Same pre-run half of the `cold-start-undocumented` gate the sweep and
        the null-option ladder are held to. The corner axis is the one that will
        keep widening (issue #409 item 1), so every widening is a new documented
        command -- checked here against the README before the hours are spent,
        not after."""
        readme = (EXPERIMENT_DIR / "README.md").read_text()
        footer = si_arm.invocation_line(
            ["ideal", "package"], False, "", ["tt_27c_1.80v", "ss_27c_1.80v"]
        )
        self.assertIn(
            f"python3 {footer}",
            readme,
            "the README does not document the exact command the committed corner "
            "slice recorded in its own footer -- indexing that record would fail "
            "cold-start-undocumented",
        )

    def test_the_runner_path_is_always_present(self) -> None:
        """The spec-coverage check matches the record's runner by this token."""
        for arms in (["ideal"], [arm.name for arm in si_common.ARMS]):
            self.assertIn(
                "sim/supply-impedance-sensitivity/run_supply_impedance.py",
                si_arm.invocation_line(arms, False, ""),
            )


class TestCornerSubsetSelection(unittest.TestCase):
    """`--corner-points` exists so the ratified grid can be advanced in
    session-sized pieces (issue #409 item 1). The one property that makes that
    safe is that it can only ever NARROW the ratified set."""

    def test_no_selection_is_the_baseline_corner(self) -> None:
        self.assertEqual(si_common.resolve_grid(False, []), [si_common.BASELINE_CORNER])

    def test_corners_is_the_whole_ratified_grid(self) -> None:
        grid = si_common.resolve_grid(True, [])
        self.assertEqual(len(grid), 9)
        self.assertEqual(grid, si_common.full_ratified_grid())

    def test_a_named_subset_is_a_subset_of_the_ratified_grid(self) -> None:
        grid = si_common.resolve_grid(False, ["ss_27c_1.80v", "tt_27c_1.80v"])
        self.assertEqual(len(grid), 2)
        for point in grid:
            self.assertIn(point, si_common.full_ratified_grid())

    def test_the_subset_is_returned_in_ratified_grid_order(self) -> None:
        """Not the order the caller typed: the footer, the record's tables and
        the grid itself must agree on an ordering, and the ratified grid owns
        it."""
        typed_backwards = si_common.resolve_grid(False, ["ff_27c_1.80v", "tt_27c_1.80v"])
        ratified_order = [
            point
            for point in si_common.full_ratified_grid()
            if si_common.corners_mod.corner_id(*point) in {"ff_27c_1.80v", "tt_27c_1.80v"}
        ]
        self.assertEqual(typed_backwards, ratified_order)

    def test_a_point_outside_the_ratified_grid_is_refused(self) -> None:
        """The flag narrows the ratified corner set; it may not invent a corner
        the spec never ratified -- that would be a testbench choosing its own
        PVT points, which `sim/README.md` does not allow."""
        with self.assertRaises(ValueError) as caught:
            si_common.resolve_grid(False, ["tt_27c_1.80v", "tt_85c_1.80v"])
        self.assertIn("tt_85c_1.80v", str(caught.exception))

    def test_every_documented_subset_point_exists(self) -> None:
        """Guards the README's own corner-ids against a grid change."""
        ids = {si_common.corners_mod.corner_id(*point) for point in si_common.full_ratified_grid()}
        for cid in ("tt_27c_1.80v", "ss_27c_1.80v"):
            self.assertIn(cid, ids)


class TestDeckAssemblyUsesTheCommittedStimulus(unittest.TestCase):
    """The campaign's whole value is that it changes the supply network and
    nothing else, so the fragment's own cards must survive into the deck."""

    def test_arm_table_renders_a_row_per_arm(self) -> None:
        table = "\n".join(si_common.arm_table_lines(list(si_common.ARMS)))
        for arm in si_common.ARMS:
            self.assertIn(f"| `{arm.name}` |", table)

    def test_arm_table_states_no_bond_for_the_null_option(self) -> None:
        table = "\n".join(si_common.arm_table_lines([si_common.ARMS_BY_NAME["no-gnd-pad"]]))
        self.assertIn("no bond", table)

    def test_every_arm_is_reachable_from_the_cli_default(self) -> None:
        self.assertEqual(sorted(si_common.ARMS_BY_NAME), sorted(arm.name for arm in si_common.ARMS))
        self.assertIn(si_common.CONTROL_ARM, si_common.ARMS_BY_NAME)


class TestBoundedRLSweep(unittest.TestCase):
    """`--sweep` (issue #409 item 3; DR-015's own "No `R`/`L` sweep" open item).

    A sweep is only a sweep of *one* element per axis, and it is only a walk
    around the campaign's assumption point if its centre really is that point.
    Both are properties a later edit could break while every run still
    completed and still wrote a plausible record, so both are pinned here.
    """

    def test_the_anchor_point_is_the_committed_as_built_arm(self) -> None:
        """The `1x` / DR-015-`R_SUBX` grid point must be, card for card, the
        `package` arm the campaign already recorded -- otherwise the grid is a
        box around nothing in particular."""
        self.assertTrue(si_sweep.sweep_anchor_matches_base_arm())
        anchor = [
            c
            for c in si_common.arm_network_lines(si_sweep.sweep_arm(1.0, si_common.R_SUBX_OHM))
            if c and not c.startswith("*")
        ]
        base = [
            c
            for c in si_common.arm_network_lines(si_common.ARMS_BY_NAME[si_common.SWEEP_BASE_ARM])
            if c and not c.startswith("*")
        ]
        self.assertEqual(anchor, base)

    def test_the_zero_inductance_point_is_the_committed_r_only_arm(self) -> None:
        """The other tie to the existing record: the bottom of the `L` ladder
        is electrically `package-r-only`, the arm that record's bond-inductance
        ablation is taken against."""
        zero = [
            c
            for c in si_common.arm_network_lines(si_sweep.sweep_arm(0.0, si_common.R_SUBX_OHM))
            if c and not c.startswith("*")
        ]
        r_only = [
            c
            for c in si_common.arm_network_lines(si_common.ARMS_BY_NAME["package-r-only"])
            if c and not c.startswith("*")
        ]
        self.assertEqual(zero, r_only)

    def test_a_row_of_the_grid_moves_only_the_inductance(self) -> None:
        """DR-015 item 5: an effect may be attributed to an element only by a
        difference that moves that element and nothing else."""
        for rsubx in si_sweep.SWEEP_RSUBX_OHM:
            arms = [si_sweep.sweep_arm(m, rsubx) for m in si_sweep.SWEEP_L_MULTIPLIERS]
            for arm in arms[1:]:
                self.assertEqual(set(arm.bonds), set(arms[0].bonds))
                self.assertEqual(arm.substrate, arms[0].substrate)
                for terminal in arm.bonds:
                    self.assertAlmostEqual(
                        arm.bonds[terminal].r_ohm, arms[0].bonds[terminal].r_ohm, places=12
                    )
            inductances = [a.bonds["GND"].l_h for a in arms]
            self.assertEqual(inductances, sorted(inductances))
            self.assertEqual(len(set(inductances)), len(inductances))

    def test_a_column_of_the_grid_moves_only_the_substrate_link(self) -> None:
        for mult in si_sweep.SWEEP_L_MULTIPLIERS:
            arms = [si_sweep.sweep_arm(mult, r) for r in si_sweep.SWEEP_RSUBX_OHM]
            for arm in arms[1:]:
                self.assertEqual(arm.bonds, arms[0].bonds)
            values = [a.substrate[0][3] for a in arms]
            self.assertEqual(values, list(si_sweep.SWEEP_RSUBX_OHM))
            self.assertEqual([a.substrate[0][:3] for a in arms], [("RSUBX", si_common.GND_DIE, "VGND")] * 3)

    def test_the_default_box_brackets_dr015s_assumption_point(self) -> None:
        """A sweep whose box sits entirely to one side of the assumption point
        could not say whether that point is near a threshold."""
        self.assertIn(1.0, si_sweep.SWEEP_L_MULTIPLIERS)
        self.assertIn(si_common.R_SUBX_OHM, si_sweep.SWEEP_RSUBX_OHM)
        self.assertLess(min(si_sweep.SWEEP_RSUBX_OHM), si_common.R_SUBX_OHM)
        self.assertGreater(max(si_sweep.SWEEP_RSUBX_OHM), si_common.R_SUBX_OHM)
        self.assertGreater(max(si_sweep.SWEEP_L_MULTIPLIERS), 1.0)
        self.assertEqual(min(si_sweep.SWEEP_L_MULTIPLIERS), 0.0)

    def test_grid_point_names_are_unique_and_usable_as_filenames(self) -> None:
        """A grid point's name is also its log/deck filename and its log-cache
        key, so a collision would silently overwrite another point's evidence."""
        names = [a.name for a in si_sweep.sweep_arms(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), len(si_sweep.SWEEP_L_MULTIPLIERS) * len(si_sweep.SWEEP_RSUBX_OHM))
        for name in names:
            self.assertRegex(name, r"^[A-Za-z0-9._-]+$")
            self.assertNotIn(name, si_common.ARMS_BY_NAME, "a grid point shadows a named arm")

    def test_the_cheap_points_run_first(self) -> None:
        """An inductance-free bond has nothing to ring and finishes quickly, so
        an interrupted sweep should leave the reusable points on disk."""
        arms = si_sweep.sweep_arms(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)
        self.assertEqual(
            [a.bonds["GND"].l_h for a in arms],
            sorted(a.bonds["GND"].l_h for a in arms),
        )

    def test_unphysical_sweep_points_are_refused(self) -> None:
        for l_mult, rsubx in ((-1.0, 30.0), (1.0, 0.0), (1.0, -30.0)):
            with self.subTest(point=(l_mult, rsubx)):
                with self.assertRaises(RuntimeError):
                    si_sweep.sweep_arm(l_mult, rsubx)

    def test_a_base_arm_that_is_no_longer_fully_bonded_is_refused(self) -> None:
        """The sweep claims to move around the AS-BUILT network. If the arm it
        sweeps stopped being that, the run must fail rather than silently
        sweep a different topology."""
        original = si_common.ARMS_BY_NAME[si_common.SWEEP_BASE_ARM]
        broken = si_common.Arm(
            name=original.name,
            summary=original.summary,
            bonds={**original.bonds, "GND": si_common.IDEAL},
            substrate=original.substrate,
        )
        si_common.ARMS_BY_NAME[si_common.SWEEP_BASE_ARM] = broken
        try:
            with self.assertRaises(RuntimeError):
                si_sweep.sweep_arm(1.0, si_common.R_SUBX_OHM)
        finally:
            si_common.ARMS_BY_NAME[si_common.SWEEP_BASE_ARM] = original

    def test_sweep_footer_states_the_box_only_when_it_departs_from_the_default(self) -> None:
        self.assertEqual(
            si_sweep.sweep_invocation_line(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM, ""),
            f"{si_common.RUNNER_REL} --sweep --record",
        )
        wider = si_sweep.sweep_invocation_line((0.0, 1.0, 3.0, 10.0), si_sweep.SWEEP_RSUBX_OHM, "")
        self.assertIn("--sweep-l-mult 0,1,3,10", wider)
        other_r = si_sweep.sweep_invocation_line(si_sweep.SWEEP_L_MULTIPLIERS, (10.0, 100.0), "")
        self.assertIn("--sweep-rsubx 10,100", other_r)
        self.assertIn(
            "--supersedes 20260101-000000-abcdef0",
            si_sweep.sweep_invocation_line(
                si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM, "20260101-000000-abcdef0"
            ),
        )


class TestBoundedNullOptionSubstrateLadder(unittest.TestCase):
    """`--null-sweep` (issue #409; the residual of DR-015's substrate item).

    DR-015 says in prose that the `no-gnd-pad` arm is "*entirely* a function of
    `R_SUB`: with a small `R_SUB` it looks harmless, with a large one it looks
    fatal". This ladder is what measures that, and it is only that measurement
    if two things hold: the swept element really is the analog ground's whole
    return (which is true only on a topology where `GND` has no bond), and the
    ladder's centre really is the point the campaign already recorded. Both are
    properties a later edit could break while every run still completed and
    still wrote a plausible record.
    """

    def test_the_anchor_point_is_the_committed_null_option_arm(self) -> None:
        self.assertTrue(si_null_sweep.null_sweep_anchor_matches_base_arm())
        anchor = [
            c
            for c in si_common.arm_network_lines(si_null_sweep.null_sweep_arm(si_common.R_SUBX_OHM))
            if c and not c.startswith("*")
        ]
        base = [
            c
            for c in si_common.arm_network_lines(si_common.ARMS_BY_NAME[si_null_sweep.NULL_SWEEP_BASE_ARM])
            if c and not c.startswith("*")
        ]
        self.assertEqual(anchor, base)

    def test_the_swept_element_is_the_analog_grounds_only_return(self) -> None:
        """What makes this ladder a different experiment from `--sweep` rather
        than a re-run of it: on the as-built topology `GND` is bonded and the
        swept resistor is a shunt; here `GND` has no bond at all, so that same
        resistor carries the entire analog-ground return current."""
        for r in si_null_sweep.NULL_SWEEP_RSUBX_OHM:
            arm = si_null_sweep.null_sweep_arm(r)
            self.assertNotIn("GND", arm.bonds, "the null option must leave `GND` unbonded")
            self.assertEqual(len(arm.substrate), 1)
            inst, node_a, node_b, ohm = arm.substrate[0]
            self.assertEqual((inst, node_a, node_b), ("RSUBX", si_common.GND_DIE, "VGND"))
            self.assertEqual(ohm, r)
        # ... whereas the 2-D sweep's points bond every terminal.
        self.assertEqual(
            set(si_sweep.sweep_arm(1.0, si_common.R_SUBX_OHM).bonds), set(si_common.TERMINAL_ORDER)
        )

    def test_the_ladder_moves_one_element_and_nothing_else(self) -> None:
        """DR-015 item 5: an effect may be attributed to an element only by a
        difference that moves that element and nothing else."""
        arms = si_null_sweep.null_sweep_arms(si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        for arm in arms[1:]:
            self.assertEqual(arm.bonds, arms[0].bonds)
        values = [a.substrate[0][3] for a in arms]
        self.assertEqual(values, list(si_null_sweep.NULL_SWEEP_RSUBX_OHM))
        self.assertEqual(len(set(values)), len(values))

    def test_the_bonded_terminals_stay_at_dr015s_stated_values(self) -> None:
        """This is a one-axis ladder, not a second 2-D box: the three bonded
        terminals must be DR-015's R+L at every point, so a result here is a
        statement about the substrate return at DR-015's bond."""
        for r in si_null_sweep.NULL_SWEEP_RSUBX_OHM:
            for terminal, bond in si_null_sweep.null_sweep_arm(r).bonds.items():
                with self.subTest(r=r, terminal=terminal):
                    self.assertAlmostEqual(bond.r_ohm, si_common.PACKAGE_R_OHM, places=12)
                    self.assertAlmostEqual(bond.l_h, si_common.PACKAGE_L_H, places=15)

    def test_the_default_ladder_brackets_dr015s_assumption_point(self) -> None:
        """A ladder sitting entirely to one side of the assumption point could
        not say whether that point is near a threshold -- which is the whole
        question DR-015's 'harmless ... fatal' sentence poses."""
        self.assertIn(si_common.R_SUBX_OHM, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        self.assertLess(min(si_null_sweep.NULL_SWEEP_RSUBX_OHM), si_common.R_SUBX_OHM)
        self.assertGreater(max(si_null_sweep.NULL_SWEEP_RSUBX_OHM), si_common.R_SUBX_OHM)

    def test_ladder_point_names_are_unique_and_do_not_collide_with_the_2d_box(self) -> None:
        """A point's name is also its log/deck filename and its log-cache key,
        so a collision with a named arm or with a `--sweep` grid point would
        silently overwrite another run's evidence."""
        names = [a.name for a in si_null_sweep.null_sweep_arms(si_null_sweep.NULL_SWEEP_RSUBX_OHM)]
        self.assertEqual(len(names), len(set(names)))
        box = {a.name for a in si_sweep.sweep_arms(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)}
        for name in names:
            self.assertRegex(name, r"^[A-Za-z0-9._-]+$")
            self.assertNotIn(name, si_common.ARMS_BY_NAME, "a ladder point shadows a named arm")
            self.assertNotIn(name, box, "a ladder point collides with a --sweep grid point")

    def test_unphysical_ladder_points_are_refused(self) -> None:
        for r in (0.0, -30.0):
            with self.subTest(r=r):
                with self.assertRaises(RuntimeError):
                    si_null_sweep.null_sweep_arm(r)

    def test_a_base_arm_that_regained_a_ground_bond_is_refused(self) -> None:
        """If the arm this ladder sweeps stopped being DR-012's rejected null
        option, the run must fail rather than silently sweep a shunt and report
        it as a return."""
        original = si_common.ARMS_BY_NAME[si_null_sweep.NULL_SWEEP_BASE_ARM]
        broken = si_common.Arm(
            name=original.name,
            summary=original.summary,
            bonds={**original.bonds, "GND": si_common.Bond(si_common.PACKAGE_R_OHM, si_common.PACKAGE_L_H)},
            substrate=original.substrate,
        )
        si_common.ARMS_BY_NAME[si_null_sweep.NULL_SWEEP_BASE_ARM] = broken
        try:
            with self.assertRaises(RuntimeError):
                si_null_sweep.null_sweep_arm(si_common.R_SUBX_OHM)
        finally:
            si_common.ARMS_BY_NAME[si_null_sweep.NULL_SWEEP_BASE_ARM] = original

    def test_footer_states_the_ladder_only_when_it_departs_from_the_default(self) -> None:
        self.assertEqual(
            si_null_sweep.null_sweep_invocation_line(si_null_sweep.NULL_SWEEP_RSUBX_OHM, ""),
            f"{si_common.RUNNER_REL} --null-sweep --record",
        )
        self.assertIn(
            "--null-sweep-rsub 1,10,100",
            si_null_sweep.null_sweep_invocation_line((1.0, 10.0, 100.0), ""),
        )
        self.assertIn(
            "--supersedes 20260101-000000-abcdef0",
            si_null_sweep.null_sweep_invocation_line(
                si_null_sweep.NULL_SWEEP_RSUBX_OHM, "20260101-000000-abcdef0"
            ),
        )


class TestNullOptionLadderFindings(unittest.TestCase):
    """The sentences the null-option record states about magnitudes. A ladder
    that reported "no code moved" while one had -- or that located a threshold
    at the wrong rung -- would be a wrong claim in an append-only record."""

    def _point(self, rsub: float, gnd_pp: float, codes: list[int]) -> dict:
        return {
            "arm": si_null_sweep.null_sweep_arm_name(rsub),
            "corner_id": "tt_27c_1.80v",
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, codes))
            ],
            "extras": {"gnd_die_pp": gnd_pp},
            "missing": [],
        }

    def _ladder(self, mover: float | None) -> tuple[list[dict], dict]:
        base = [214, 383, 511, 641, 1023]
        control = self._point(0.0, 0.0, base)
        control["arm"] = si_common.CONTROL_ARM
        points = [control]
        for r in si_null_sweep.NULL_SWEEP_RSUBX_OHM:
            codes = list(base)
            if mover is not None and r >= mover:
                codes[2] += 3
            points.append(self._point(r, 0.001 * r, codes))
        return points, control

    def test_a_bounded_null_is_stated_as_bounded(self) -> None:
        points, control = self._ladder(None)
        text = "\n".join(
            si_null_sweep.null_sweep_findings_lines(points, control, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        )
        self.assertIn("bounded null result", text)
        self.assertIn("0 LSB", text)
        self.assertIn("outside** this ladder", text)
        # A null on the CODE row must not be reported as "the pad does not matter".
        self.assertIn("NOT a finding that the pad does not matter", text)

    def test_a_threshold_inside_the_ladder_is_located(self) -> None:
        points, control = self._ladder(300.0)
        text = "\n".join(
            si_null_sweep.null_sweep_findings_lines(points, control, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        )
        self.assertIn("moves inside this ladder", text)
        self.assertIn("**300 Ohm**", text)
        self.assertIn("3 LSB", text)
        self.assertIn("1 of 3 points", text)

    def test_the_sensitivity_dr015_asserted_is_reported_as_a_measured_ratio(self) -> None:
        """The one number this record exists to produce."""
        points, control = self._ladder(None)
        text = "\n".join(
            si_null_sweep.null_sweep_findings_lines(points, control, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        )
        self.assertIn("How sensitive the rejected option actually is", text)
        self.assertIn("100x change", text)  # 3 Ohm -> 300 Ohm
        self.assertIn("100.00x", text)  # the excursion ratio of this fixture
        self.assertIn("argument from one point", text)

    def test_the_ladder_is_anchored_to_the_committed_arm_record(self) -> None:
        points, control = self._ladder(None)
        lines = si_null_sweep.null_sweep_findings_lines(points, control, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        self.assertIn("anchored to the committed ground-pad ablation", lines[0])
        self.assertIn("card for card", lines[0])

    def test_the_worst_excursion_is_converted_to_lsb(self) -> None:
        points, control = self._ladder(None)
        text = "\n".join(
            si_null_sweep.null_sweep_findings_lines(points, control, si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        )
        self.assertIn("Worst die-side analog-ground excursion on the ladder", text)
        self.assertIn("LSB at the nominal supply", text)
        self.assertIn("upper bound rather than a prediction", text)


class TestSweepFindings(unittest.TestCase):
    """The sentences the sweep record states about magnitudes. A sweep that
    reported "no code moved" while one had -- or a threshold at the wrong
    point -- would be a wrong claim in an append-only record."""

    def _point(self, l_mult: float, rsubx: float, gnd_pp: float, codes: list[int]) -> dict:
        return {
            "arm": si_sweep.sweep_arm_name(l_mult, rsubx),
            "corner_id": "tt_27c_1.80v",
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, codes))
            ],
            "extras": {"gnd_die_pp": gnd_pp},
            "missing": [],
        }

    def _grid(self, mover: tuple[float, float] | None) -> tuple[list[dict], dict]:
        base = [214, 383, 511, 641, 1023]
        control = self._point(0.0, 0.0, 0.0, base)
        control["arm"] = si_common.CONTROL_ARM
        points = [control]
        for m in si_sweep.SWEEP_L_MULTIPLIERS:
            for r in si_sweep.SWEEP_RSUBX_OHM:
                codes = list(base)
                if mover is not None and (m, r) >= mover:
                    codes[2] += 4
                points.append(self._point(m, r, 0.001 + m * 0.037, codes))
        return points, control

    def test_a_bounded_null_is_stated_as_bounded(self) -> None:
        points, control = self._grid(None)
        text = "\n".join(
            si_sweep.sweep_findings_lines(points, control, si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)
        )
        self.assertIn("bounded null result", text)
        self.assertIn("0 LSB", text)
        self.assertIn("outside the box", text)

    def test_a_threshold_inside_the_box_is_located(self) -> None:
        points, control = self._grid((10.0, 30.0))
        text = "\n".join(
            si_sweep.sweep_findings_lines(points, control, si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)
        )
        self.assertIn("moves inside this box", text)
        self.assertIn("`L = 10x`, `R_SUBX = 30 Ohm`", text)
        self.assertIn("4 LSB", text)
        self.assertIn("2 of 9 grid points", text)

    def test_each_axis_is_read_one_element_at_a_time(self) -> None:
        points, control = self._grid(None)
        lines = si_sweep.sweep_findings_lines(
            points, control, si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM
        )
        rows = [ln for ln in lines if ln.startswith("- **Bond inductance at")]
        cols = [ln for ln in lines if ln.startswith("- **Substrate link at")]
        self.assertEqual(len(rows), len(si_sweep.SWEEP_RSUBX_OHM))
        self.assertEqual(len(cols), len(si_sweep.SWEEP_L_MULTIPLIERS))
        for line in rows + cols:
            self.assertIn("Only", line)

    def test_the_worst_excursion_is_converted_to_lsb(self) -> None:
        points, control = self._grid(None)
        text = "\n".join(
            si_sweep.sweep_findings_lines(points, control, si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)
        )
        self.assertIn("Worst die-side analog-ground excursion in the box", text)
        self.assertIn("LSB at the nominal supply", text)
        self.assertIn("upper bound rather than a prediction", text)


class TestCornersEnvironmentBlock(unittest.TestCase):
    def test_shared_fields_precede_campaign_fields_in_insertion_order(self) -> None:
        import tempfile

        evidence = si_common.evidence
        resolve = provenance_fixture.make_fake_resolve(
            pdk_line="test PDK", ng_version="test ngspice", netlist_sha="netlist"
        )
        with tempfile.TemporaryDirectory() as tmp:
            prov = resolve(Path(tmp), "* test netlist\n")
        expected = evidence.environment_block("test PDK", "test ngspice", "netlist") + [
            f"- tran step: {si_common.tb.TRAN_STEP_NS} ns",
            f"- simulated span: {si_common.tb.t_stop_ns():.1f} ns per run",
            "- runs: 2 arms",
            f"- testbench fragment sha256: `{evidence.sha256_file(si_common.tb.FRAGMENT_PATH)}`",
        ]
        self.assertEqual(si_common._corners_environment_block(prov, "2 arms"), expected)
        self.assertEqual(
            si_common._corners_environment_block(prov, "2 arms", {"ladder": "3", "band": "2%"}),
            expected + ["- ladder: 3", "- band: 2%"],
        )


class TestSharedRecordTableHelpers(unittest.TestCase):
    """The three table-rendering helpers issue #486 extracted out of
    `write_sweep_record`, `write_null_sweep_record`, and
    `write_decap_esr_record`'s hand-copied blocks
    (`_captured_code_table_lines`, `_rail_current_table_lines`,
    `_wall_clock_table_lines`). Pinned directly against synthetic points here,
    independent of any one writer's own fixture, so a content regression in a
    shared helper is caught even if a particular writer's own test happens
    not to exercise the changed cell. The per-writer test classes below add
    the complementary check that each writer is actually wired to call these
    helpers with the right `row_label`.
    """

    def _point(self, arm: str, code_offset: int = 0, **overrides) -> dict:
        base_codes = [214, 383, 511, 641, 1023]
        codes = [c + code_offset for c in base_codes]
        point = {
            "arm": arm,
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, codes))
            ],
            "currents": {"i_vdd": 1e-6, "i_vpwr": 2e-6},
            "power_w": 27.9e-6,
            "extras": {"gnd_die_pp": 0.010, "i_gnda": 2.2e-6},
            "wall_s": 500.0,
            "reused": False,
        }
        point.update(overrides)
        return point

    def test_captured_code_table_uses_the_row_label_and_pins_the_delta_suffix(self) -> None:
        control = self._point(si_common.CONTROL_ARM)
        swept = self._point("some-arm", code_offset=3)
        table = "\n".join(si_common._captured_code_table_lines([control, swept], control, "rung"))
        self.assertIn("| rung | ", table)
        self.assertIn("| `ideal` | 214 | 383 | 511 | 641 | 1023 | -- (control) |", table)
        self.assertIn(
            "| `some-arm` | 217 (+3) | 386 (+3) | 514 (+3) | 644 (+3) | 1026 (+3) | 3 |",
            table,
        )

    def test_rail_current_table_carries_the_extra_note_only_when_given(self) -> None:
        control = self._point(si_common.CONTROL_ARM)
        without_note = "\n".join(si_common._rail_current_table_lines([control], "point"))
        self.assertIn(
            "| `ideal` | 10.000 | n/a | n/a | n/a | 1.000 | 2.000 | 2.200 | 27.900 |",
            without_note,
        )
        self.assertNotIn("no bond current", without_note)
        with_note = "\n".join(
            si_common._rail_current_table_lines([control], "point", extra_note="EXTRA NOTE TEXT")
        )
        self.assertIn("EXTRA NOTE TEXT", with_note)

    def test_wall_clock_table_reconciles_the_full_cache_reuse_note(self) -> None:
        """Pins the FULL four-sentence cache-reuse note -- the two sweep
        writers' own copy before this helper existed, not
        `write_decap_esr_record`'s shorter one, which had silently dropped
        the last two sentences (issue #486). Because `write_decap_esr_record`
        now calls this same helper, this also guards its own rendered output
        against the drift recurring."""
        control = self._point(si_common.CONTROL_ARM)
        reused = self._point("rung-a", wall_s=100.0, reused=True)
        table = "\n".join(si_common._wall_clock_table_lines([control, reused], control, "rung"))
        self.assertIn("| rung | wall clock (s) | x the `ideal` control |", table)
        self.assertIn("| `ideal` | 500 | 1.00x |", table)
        self.assertIn("| `rung-a` | 100 (log reused from cache) | 0.20x |", table)
        self.assertIn("log reused from cache", table)
        self.assertIn("A mismatch on any identity field re-simulates", table)
        self.assertIn(
            "a host that cannot verify its own open_pdks commit or ngspice "
            "version never reuses at all",
            table,
        )


def _fixture_record_digest(write: Callable[[], tuple[Path, Path]]) -> str:
    """Compare complete Markdown against pre-refactor bytes with fixed git provenance."""
    evidence = si_common.evidence
    with patch.object(
        evidence, "git_info", return_value=evidence.GitInfo("fixture", "main", False)
    ):
        record, _ = write()
    return evidence.sha256_bytes_file(record)


def _record_point(
    arm: str,
    gnd_pp: float,
    *,
    corner: tuple[str, float, float] = ("tt", 27.0, 1.8),
    **overrides,
) -> dict:
    """One fresh synthetic run for the record-writer tests below: the five
    captured codes at `corner`, the die-ground bounce `gnd_pp`, and the
    readings every one of those writers shares. A writer's own readings --
    another corner, other supply currents, other probes -- stay beside that
    writer and replace the shared ones by key through `overrides`, so a
    change to the common shape lands in one place (issue #1172). Each
    writer's complete-record digest is what proves its bytes did not move."""
    process, temp, supply = corner
    cid = si_common.corners_mod.corner_id(*corner)
    point = {
        "arm": arm,
        "corner_id": cid,
        "process_corner": process,
        "temp_c": temp,
        "supply_v": supply,
        "point_id": f"{arm}@{cid}",
        "conversions": [
            {"conversion": i + 1, "fraction": f, "code": c}
            for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, [214, 383, 511, 641, 1023]))
        ],
        "currents": {"i_vdd": 1e-6, "i_vpwr": 2e-6},
        "power_w": 27.9e-6,
        "extras": {"gnd_die_pp": gnd_pp, "i_gnda": 2.2e-6},
        "missing": [],
        "log_text": "LOG\n",
        "deck_text": "* deck\n",
        "wall_s": 600.0,
        "reused": False,
    }
    point.update(overrides)
    return point


class TestSweepRecordIsNotTheCampaignsCurrentRecord(unittest.TestCase):
    """The sweep writes its own record and must NOT move `records/LATEST`.

    That pointer names the record the campaign's cited claim rests on -- the
    arm comparison DR-012 and `docs/chipalooza/challenge-4-proposal.md`'s Power
    row cite by record-id. The sweep supersedes none of it: it asks a different
    question about the same DUT. Moving the pointer would make a citation of
    the still-current arm-comparison record read as *stale* to this repo's
    citation gate while nothing had actually superseded it -- the same
    disposition, for the same reason, as `run_conversion.py`'s diagnostic
    record writers.
    """

    def _write(self) -> tuple[Path, Path]:
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)

        points = [_record_point(si_common.CONTROL_ARM, 0.0)] + [
            _record_point(arm.name, 0.037)
            for arm in si_sweep.sweep_arms(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)
        ]
        with provenance_fixture.fake_provenance(si_common, tmp_dir):
            path = si_sweep.write_sweep_record(
                points, "* netlist\n", si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM
            )
        return path, tmp_dir

    def test_complete_record_bytes(self) -> None:
        self.assertEqual(
            _fixture_record_digest(self._write),
            "e9e8a51ed40ec8e53c3576d068c19bc07e650e794e2de742103430a46e9edb50",
        )

    def test_the_latest_pointer_is_not_moved(self) -> None:
        _path, tmp_dir = self._write()
        self.assertFalse((tmp_dir / "records" / "LATEST").exists())

    def test_the_record_says_it_supersedes_nothing_and_why(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("- **Supersedes**: (none)", text)
        self.assertIn("does not supersede the campaign's arm-comparison record", text)

    def test_the_record_carries_both_matrices_and_its_scope_caveats(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("## Die-side analog-ground excursion over the swept box", text)
        self.assertIn("## Worst mid-scale |delta code| vs the control, over the swept box", text)
        self.assertIn("## What this sweep does not cover", text)
        self.assertIn("## Subset-corner justification", text)
        # The two elements the sweep does NOT move must be named, not implied.
        self.assertIn("The substrate-only RETURN is not swept here", text)
        self.assertIn("`--null-sweep`", text)
        self.assertIn("No extracted substrate network", text)
        self.assertIn(
            "Written by `sim/supply-impedance-sensitivity/run_supply_impedance.py "
            "--sweep --record`",
            text,
        )

    def test_every_run_appears_with_its_raw_log_and_deck(self) -> None:
        _path, tmp_dir = self._write()
        dumped = sorted(p.name for p in (tmp_dir / "corners" / "REC").iterdir())
        expected = len(si_sweep.SWEEP_L_MULTIPLIERS) * len(si_sweep.SWEEP_RSUBX_OHM) + 1
        self.assertEqual(len(dumped), 2 * expected, dumped)

    def test_the_citation_gate_can_recognise_this_record_as_a_sweep_record(self) -> None:
        """The pointer this record must NOT move is why check 32 exists.

        `docs/chipalooza/challenge-4-proposal.md` §7 bounds DR-012's
        retirement on this box being unwalked, and check 32 of the citation
        gate is what re-derives that from the tree. Because this writer
        deliberately leaves `records/LATEST` alone, the ONLY thing that tells
        the gate a sweep record has arrived is this record's own `- **Grid**:`
        header line -- so the gate's parse of it is asserted here, against
        what this writer actually emits, rather than against a fixture in the
        gate's own test file. A writer that reworded that line would otherwise
        make check 32 silently unable to see the very event it grades.
        """
        sys.path.insert(0, str(REPO_ROOT / "docs" / "chipalooza"))
        import check_proposal_citations as gate  # noqa: PLC0415

        path, _tmp = self._write()
        grid = gate.SWEEP_RECORD_GRID_RE.search(path.read_text())
        self.assertIsNotNone(
            grid,
            "the citation gate cannot identify this record as a sweep record -- "
            "check 32 would not fire on the day the box is walked",
        )
        self.assertEqual(
            int(grid.group("points")),
            len(si_sweep.SWEEP_L_MULTIPLIERS) * len(si_sweep.SWEEP_RSUBX_OHM),
        )

    def test_the_three_shared_tables_render_their_actual_rows(self) -> None:
        """Pins actual row content (not just the section heading) for all
        three tables issue #486 extracted into `_captured_code_table_lines`,
        `_rail_current_table_lines`, and `_wall_clock_table_lines` -- would
        catch this writer silently stopping calling one of them, or calling
        it with the wrong arguments."""
        path, _tmp = self._write()
        text = path.read_text()
        first_swept = si_sweep.sweep_arms(si_sweep.SWEEP_L_MULTIPLIERS, si_sweep.SWEEP_RSUBX_OHM)[0].name
        self.assertIn("| `ideal` | 214 | 383 | 511 | 641 | 1023 | -- (control) |", text)
        self.assertIn(
            f"| `{first_swept}` | 214 (+0) | 383 (+0) | 511 (+0) | 641 (+0) | "
            "1023 (+0) | 0 |",
            text,
        )
        self.assertIn(
            "| `ideal` | 0.000 | n/a | n/a | n/a | 1.000 | 2.000 | 2.200 | 27.900 |", text
        )
        self.assertIn(
            f"| `{first_swept}` | 37.000 | n/a | n/a | n/a | 1.000 | 2.000 | "
            "2.200 | 27.900 |",
            text,
        )
        self.assertIn("| `ideal` | 600 | 1.00x |", text)


class TestCornerSliceRecordDoesNotMoveThePointer(unittest.TestCase):
    """A corner-axis record mints and does not repoint (issue #409 item 1).

    `records/LATEST` names the record this campaign's cited claim rests on --
    the baseline-corner arm comparison DR-012 and
    `docs/chipalooza/challenge-4-proposal.md`'s Power row cite by id -- and
    moving it is exactly what makes a citing document stale to this repo's
    citation gate. A corner slice supersedes none of that: it asks whether the
    corner axis moves the answer, on a REDUCED arm set whose dropped arms are
    where the bond-inductance ablation and the substrate arm live. Same
    disposition as the sweep and the null-option ladder, and asserted here so
    a later edit cannot quietly restore the repoint.
    """

    def _write(self, corner_ids: list[str]) -> tuple[Path, Path]:
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)

        def point(arm: str, cid: str, gnd_pp: float) -> dict:
            corner = next(
                p for p in si_common.full_ratified_grid() if si_common.corners_mod.corner_id(*p) == cid
            )
            result = _record_point(arm, gnd_pp, corner=corner)
            if cid == "tt_27c_1.80v":
                low, high = (0.0, 0.0) if arm == "ideal" else (-0.003, -0.0045)
                result["extras"].update(clk_low_min=low, clk_high_min=high)
            return result

        points = [
            point(arm, cid, 0.0 if arm == si_common.CONTROL_ARM else 0.037)
            for arm in ("ideal", "package")
            for cid in corner_ids
        ]
        with provenance_fixture.fake_provenance(si_common, tmp_dir):
            path = si_arm.write_record(
                points,
                "* netlist\n",
                False,
                ["ideal", "package"],
                "",
                corner_ids if corner_ids != ["tt_27c_1.80v"] else [],
            )
        return path, tmp_dir

    def test_a_corner_slice_leaves_the_pointer_alone(self) -> None:
        _path, tmp_dir = self._write(["tt_27c_1.80v", "ss_27c_1.80v"])
        self.assertFalse((tmp_dir / "records" / "LATEST").exists())

    def test_complete_record_bytes(self) -> None:
        self.assertEqual(
            _fixture_record_digest(lambda: self._write(["tt_27c_1.80v", "ss_27c_1.80v"])),
            "b4f0e99fe130cfd4115b70d667ec92b71890050fa034c2d0f66b512eafbbaced",
        )

    def test_a_baseline_corner_record_still_moves_the_pointer(self) -> None:
        path, tmp_dir = self._write(["tt_27c_1.80v"])
        self.assertEqual((tmp_dir / "records" / "LATEST").read_text().strip(), path.name)
        self.assertIn(
            "Written by `sim/supply-impedance-sensitivity/run_supply_impedance.py "
            "--arms ideal,package --record`",
            path.read_text(),
        )

    def test_single_nonbaseline_corner_is_named_correctly(self) -> None:
        path, _tmp = self._write(["ss_27c_1.80v"])
        text = path.read_text()
        self.assertIn("1 point(s) of the ratified corner set (`ss_27c_1.80v`)", text)
        self.assertNotIn("at the baseline corner", text)

    def test_the_slice_record_states_its_subset_justification(self) -> None:
        path, _tmp = self._write(["tt_27c_1.80v", "ss_27c_1.80v"])
        text = path.read_text()
        self.assertIn("## Subset-corner justification", text)
        self.assertIn("2 point(s) of the ratified corner set", text)
        self.assertIn("requires 18 whole-ADC transients", text)
        self.assertIn("measured times for the listed runs", text)
        self.assertIn("This record covers 2 of the nine PVT points.", text)
        self.assertNotIn("tracked in issue #409", text)
        self.assertIn("`tt_27c_1.80v`", text)
        self.assertIn("`ss_27c_1.80v`", text)
        self.assertIn(
            "Written by `sim/supply-impedance-sensitivity/run_supply_impedance.py "
            "--arms ideal,package --corner-points tt_27c_1.80v,ss_27c_1.80v --record`",
            text,
        )

    def test_the_retired_host_policy_reason_is_named_not_reused(self) -> None:
        """The reason this record does NOT give is load-bearing: the earlier
        wording ("this host may not run a multi-corner grid at all") was
        re-checked and retired, and a record that silently swapped its
        justification would be indistinguishable from one that never looked."""
        path, _tmp = self._write(["tt_27c_1.80v", "ss_27c_1.80v"])
        text = path.read_text()
        self.assertIn("What is NOT a constraint, and used to be stated as one", text)
        self.assertNotIn("operating rules forbid running a", text)
        self.assertIn("long-running-compute.md", text)


class TestNullOptionRecordIsNotTheCampaignsCurrentRecord(unittest.TestCase):
    """The null-option ladder writes its own record and must NOT move
    `records/LATEST`, for the same reason the 2-D sweep must not: that pointer
    names this flow's newest ARM-COMPARISON record, which is what the citation
    gate's arm census (check 31) reads. This record carries no arm census to
    offer -- it is one topology at three magnitudes -- and it supersedes
    nothing, so moving the pointer onto it would make a citation of a record
    nothing had superseded read as stale.

    It must also stay invisible to the *sweep* census (check 32), which counts
    grid points of the 2-D box: a ladder record that matched that parse would
    inflate a census of a box it is not a point of.
    """

    def _write(self) -> tuple[Path, Path]:
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)

        def point(arm: str, gnd_pp: float, bonded_gnd: bool) -> dict:
            return _record_point(
                arm,
                gnd_pp,
                power_w=27.3e-6,
                wall_s=500.0,
                extras=(
                    {"gnd_die_pp": gnd_pp, "vgnd_die_pp": 0.004, "i_gnda": 2.2e-6}
                    if bonded_gnd
                    else {"gnd_die_pp": gnd_pp, "vgnd_die_pp": 0.004}
                ),
            )

        points = [point(si_common.CONTROL_ARM, 0.0, True)] + [
            point(arm.name, 0.065, False) for arm in si_null_sweep.null_sweep_arms(si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        ]
        with provenance_fixture.fake_provenance(si_common, tmp_dir):
            path = si_null_sweep.write_null_sweep_record(points, "* netlist\n", si_null_sweep.NULL_SWEEP_RSUBX_OHM)
        return path, tmp_dir

    def test_complete_record_bytes(self) -> None:
        self.assertEqual(
            _fixture_record_digest(self._write),
            "d43a742da4d1fdd4c9384b5857afa39147175285f7658d179a4fdfec21788b5d",
        )

    def test_the_latest_pointer_is_not_moved(self) -> None:
        _path, tmp_dir = self._write()
        self.assertFalse((tmp_dir / "records" / "LATEST").exists())

    def test_the_record_says_it_supersedes_nothing_and_why(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("- **Supersedes**: (none)", text)
        self.assertIn("It supersedes nothing, and is not a re-run of the 2-D sweep", text)

    def test_the_record_names_which_stand_in_it_moved(self) -> None:
        """The naming precision this record exists to keep: DR-015 calls the
        rejected arm a function of `R_SUB`, while the deck instance that plays
        that role in it is named `RSUBX`. A record that swept "the substrate
        resistance" without saying which element moved would be unreadable
        against the 2-D box, which moved an element of the same name in a
        topology where it does something else."""
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("## Which stand-in this ladder moves, and what it is called", text)
        self.assertIn("one resistor", text)
        self.assertIn("`R_SUB`'s role", text)

    def test_the_record_carries_its_scope_caveats(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("## Die-side analog-ground excursion along the ladder", text)
        self.assertIn("## What this ladder does not cover", text)
        self.assertIn("## Subset-corner justification", text)
        self.assertIn("No extracted substrate network", text)
        self.assertIn("The bond inductance is not crossed with this axis", text)
        self.assertIn(
            "Written by `sim/supply-impedance-sensitivity/run_supply_impedance.py "
            "--null-sweep --record`",
            text,
        )

    def test_every_run_appears_with_its_raw_log_and_deck(self) -> None:
        _path, tmp_dir = self._write()
        dumped = sorted(p.name for p in (tmp_dir / "corners" / "REC").iterdir())
        self.assertEqual(len(dumped), 2 * (len(si_null_sweep.NULL_SWEEP_RSUBX_OHM) + 1), dumped)

    def test_the_citation_gates_two_censuses_do_not_see_this_record(self) -> None:
        """Neither the arm census (check 31) nor the sweep census (check 32)
        may count a ladder record: it is not an arm comparison and it is not a
        point of the 2-D box. Both are parsed off a header line this writer
        deliberately spells differently (`- **Ladder**:`), so the parse is
        asserted here against what the writer actually emits."""
        sys.path.insert(0, str(REPO_ROOT / "docs" / "chipalooza"))
        import check_proposal_citations as gate  # noqa: PLC0415

        path, _tmp = self._write()
        text = path.read_text()
        self.assertIsNone(gate.SWEEP_RECORD_GRID_RE.search(text))
        self.assertIsNone(gate.ARM_RECORD_RE.search(text))
        self.assertIn("- **Ladder**:", text)

    def test_the_citation_gates_ladder_census_does_see_this_record(self) -> None:
        """The POSITIVE half of the guard above -- the one check 34 needs.

        The two negatives above are what keep checks 31 and 32 from
        miscounting a ladder record, and that deliberate invisibility is
        precisely why check 34 exists: a ladder record is the union of every
        other check's blind spot, so its own `- **Ladder**:` header is the ONLY
        thing that tells the gate one has arrived. Asserting the negatives
        without the positive leaves the worst outcome reachable -- a writer
        that reworded that header would keep passing the three assertions above
        while silently making check 34 blind to the very event it grades, which
        is the state the gate was in for the four minutes between PR #445 and
        PR #446.

        So the gate's own regex is run against what this writer actually emits,
        rather than against a fixture in the gate's test file -- the same
        cross-file guard `TestSweepRecord` already carries for check 32.

        The RUNG COUNT is asserted too, not merely the match. The header states
        both the rungs and the transient total (`rungs + 1`, the `ideal`
        control), and a gate that read the total would overstate the ladder's
        coverage by exactly one on every record.
        """
        sys.path.insert(0, str(REPO_ROOT / "docs" / "chipalooza"))
        import check_proposal_citations as gate  # noqa: PLC0415

        path, _tmp = self._write()
        ladder = gate.NULL_SWEEP_RECORD_RE.search(path.read_text())
        self.assertIsNotNone(
            ladder,
            "the citation gate cannot identify this record as a ladder record -- "
            "check 34 would not fire on the day the ladder is walked or widened",
        )
        self.assertEqual(int(ladder.group("rungs")), len(si_null_sweep.NULL_SWEEP_RSUBX_OHM))

    def test_the_three_shared_tables_render_their_actual_rows(self) -> None:
        """Same guard as the 2-D sweep's own version, plus the one thing
        that differs between the two writers' rail table: the extra
        `I(GND)` no-bond note this writer alone passes to
        `_rail_current_table_lines` -- pinned here so a future edit cannot
        silently drop it while the shared table itself keeps rendering."""
        path, _tmp = self._write()
        text = path.read_text()
        first_swept = si_null_sweep.null_sweep_arms(si_null_sweep.NULL_SWEEP_RSUBX_OHM)[0].name
        self.assertIn("| `ideal` | 214 | 383 | 511 | 641 | 1023 | -- (control) |", text)
        self.assertIn(
            f"| `{first_swept}` | 214 (+0) | 383 (+0) | 511 (+0) | 641 (+0) | "
            "1023 (+0) | 0 |",
            text,
        )
        self.assertIn(
            "| `ideal` | 0.000 | 4.000 | n/a | n/a | 1.000 | 2.000 | 2.200 | 27.300 |", text
        )
        self.assertIn(
            f"| `{first_swept}` | 65.000 | 4.000 | n/a | n/a | 1.000 | 2.000 | "
            "n/a (no bond) | 27.300 |",
            text,
        )
        self.assertIn(
            "`I(GND)` is `n/a (no bond)` on every swept row by construction", text
        )
        self.assertIn("| `ideal` | 500 | 1.00x |", text)


class TestCostProbe(unittest.TestCase):
    """`--cost-probe` (the price of the sweep box, before it is paid).

    A probe is a *truncated* run of the real deck, which makes it two things at
    once: the only cheap way to know what the box costs and whether its
    off-anchor points converge at all -- and, if anything ever let one reach a
    record, a run whose `.meas` cards never fired masquerading as evidence. So
    the tests below pin the truncation itself and the refusals that keep a
    probe's log out of both the record path and the restart cache.
    """

    def _deck(self, arm_name: str = "package") -> str:
        """A deck-shaped string with exactly the committed fragment's `.tran`."""
        return (
            f"* arm={arm_name}\n"
            ".include foo.spice\n"
            + si_common.tb.FRAGMENT_PATH.read_text()
            + ".end\n"
        )

    def test_the_truncated_deck_differs_only_in_the_tran_stop_time(self) -> None:
        deck = self._deck()
        sliced = si_common.truncate_tran(deck, 400.0)
        before = [ln for ln in deck.splitlines() if not ln.startswith(".tran ")]
        after = [ln for ln in sliced.splitlines() if not ln.startswith(".tran ")]
        self.assertEqual(before, after, "a cost probe changed something besides .tran")
        self.assertIn(".tran 0.5n 400n", sliced)

    def test_the_requested_timestep_is_preserved(self) -> None:
        """The probe measures solver work per simulated nanosecond, so changing
        the requested step would change the very thing being priced."""
        step = si_common.RE_TRAN_CARD.findall(self._deck())[0][0]
        self.assertEqual(si_common.RE_TRAN_CARD.findall(si_common.truncate_tran(self._deck(), 400.0))[0][0], step)

    def test_a_probe_must_be_shorter_than_the_run_it_prices(self) -> None:
        stop_ns = si_common.fragment_tran_stop_ns()
        self.assertIsNotNone(stop_ns)
        for slice_ns in (stop_ns, stop_ns + 1.0, 0.0, -1.0):
            with self.subTest(slice_ns=slice_ns):
                with self.assertRaises(RuntimeError):
                    si_common.truncate_tran(self._deck(), slice_ns)

    def test_an_ambiguous_deck_is_refused_rather_than_guessed(self) -> None:
        for deck in (self._deck() + ".tran 0.5n 100n\n", "* no tran here\n.end\n"):
            with self.subTest(deck=deck[:20]):
                with self.assertRaises(RuntimeError):
                    si_common.truncate_tran(deck, 400.0)

    def test_the_fragment_stop_time_is_read_from_the_fragment(self) -> None:
        """Not restated in the runner: a probe's bound must follow the stimulus
        it prices rather than a constant that can drift from it."""
        self.assertAlmostEqual(si_common.fragment_tran_stop_ns(), 6283.3333, places=3)
        self.assertIn(f"{si_common.fragment_tran_stop_ns():.4f}n", si_common.tb.FRAGMENT_PATH.read_text())

    def test_spice_time_values_parse_or_decline(self) -> None:
        self.assertAlmostEqual(si_common._spice_time_ns("6283.3333n"), 6283.3333, places=4)
        self.assertAlmostEqual(si_common._spice_time_ns("1u"), 1000.0)
        self.assertAlmostEqual(si_common._spice_time_ns("1ms"), 1e6)
        self.assertAlmostEqual(si_common._spice_time_ns("2e-9"), 2.0)
        for bad in ("", "abc", "6283x", "$(pwd)"):
            self.assertIsNone(si_common._spice_time_ns(bad), bad)

    def test_measurement_failures_are_not_reported_as_solver_trouble(self) -> None:
        """A truncated run misses every `.meas` by construction. Treating that
        as trouble would drown the one signal the probe exists to give."""
        log = (
            "Measurement d9_c1 FAILED\n"
            "MIF-ERROR: no such measurement\n"
            "Total analysis time (seconds) = 12\n"
        )
        self.assertEqual(si_common.solver_trouble_lines(log), [])

    def test_solver_trouble_is_reported(self) -> None:
        for line in (
            "Warning: Timestep too small; time = 1.2e-09",
            "doAnalyses: TRAN:  Timestep too small",
            "ERROR: singular matrix: check node vdd_board",
            "Fatal error: no convergence in dcop",
        ):
            with self.subTest(line=line):
                self.assertEqual(si_common.solver_trouble_lines(f"ok\n{line}\nok\n"), [line])

    def test_the_probe_table_ratios_against_the_anchor_point(self) -> None:
        anchor = si_sweep.sweep_arm_name(1.0, si_common.R_SUBX_OHM)
        rows = [
            {"arm": si_common.CONTROL_ARM, "wall_s": 50.0, "trouble": []},
            {"arm": anchor, "wall_s": 200.0, "trouble": []},
            {"arm": si_sweep.sweep_arm_name(10.0, si_common.R_SUBX_OHM), "wall_s": 100.0, "trouble": []},
        ]
        text = "\n".join(si_common.cost_probe_lines(rows, 400.0, anchor))
        self.assertIn("NOT A MEASUREMENT", text)
        self.assertIn("| 1.00x |", text)
        self.assertIn("| 0.50x |", text)
        self.assertIn("| 0.25x |", text)
        self.assertIn(f"The anchor point is `{anchor}`", text)

    def test_a_box_without_the_anchor_says_it_cannot_be_projected(self) -> None:
        anchor = si_sweep.sweep_arm_name(1.0, si_common.R_SUBX_OHM)
        rows = [{"arm": si_sweep.sweep_arm_name(10.0, 3.0), "wall_s": 100.0, "trouble": []}]
        text = "\n".join(si_common.cost_probe_lines(rows, 400.0, anchor))
        self.assertIn("does not contain the anchor point", text)
        self.assertIn("| n/a |", text)

    def test_a_troubled_point_is_called_out_separately(self) -> None:
        anchor = si_sweep.sweep_arm_name(1.0, si_common.R_SUBX_OHM)
        rows = [
            {"arm": anchor, "wall_s": 200.0, "trouble": []},
            {
                "arm": si_sweep.sweep_arm_name(10.0, 300.0),
                "wall_s": 9.0,
                "trouble": ["Timestep too small"],
            },
        ]
        text = "\n".join(si_common.cost_probe_lines(rows, 400.0, anchor))
        self.assertIn("The solver had trouble at:", text)
        self.assertIn("NOT known to be runnable over the full stimulus", text)

    def test_the_cli_refuses_every_way_a_probe_could_become_evidence(self) -> None:
        """A probe measures nothing, so `--record` must be impossible; and its
        log shares a point-id with the real run of the same point, so caching it
        would overwrite the log a restarted campaign reuses."""
        import subprocess

        for extra in (
            ["--record"],
            ["--log-cache", "/tmp/should-not-be-used"],
            ["--supersedes", "20260101-000000-abcdef0"],
        ):
            with self.subTest(extra=extra):
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(si_common.EXPERIMENT_DIR / "run_supply_impedance.py"),
                        "--sweep",
                        "--cost-probe",
                        "400",
                        *extra,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn("refused", proc.stderr)

    def test_the_documented_probe_command_is_one_the_runner_accepts(self) -> None:
        """The README quotes a probe invocation and reports numbers from it, so a
        renamed flag must fail here rather than leave a documented command that
        no longer runs."""
        readme = (EXPERIMENT_DIR / "README.md").read_text()
        match = re.search(
            r"run_supply_impedance\.py --sweep --cost-probe (\d+(?:\.\d+)?)", readme
        )
        self.assertIsNotNone(match, "the README documents no --cost-probe invocation")
        slice_ns = float(match.group(1))
        self.assertGreater(slice_ns, 0.0)
        self.assertLess(slice_ns, si_common.fragment_tran_stop_ns())
        runner_src = (EXPERIMENT_DIR / "run_supply_impedance.py").read_text()
        for flag in ("--cost-probe", "--sweep"):
            self.assertIn(f'"{flag}"', runner_src)

    def test_the_cli_refuses_a_probe_without_a_box_to_price(self) -> None:
        import subprocess

        proc = subprocess.run(
            [
                sys.executable,
                str(si_common.EXPERIMENT_DIR / "run_supply_impedance.py"),
                "--cost-probe",
                "400",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("--sweep", proc.stderr)


class TestMidscaleBoundaryProbe(unittest.TestCase):
    """The probe that says what this campaign's mid-scale code comparison means
    (issue #455). Every failure mode here also simulates cleanly and writes a
    plausible record, which is why each is pinned:

    1. The perturbations must be supply-UNRELATED. If an input offset silently
       edited the PWL schedule's breakpoint times, or the timestep perturbation
       moved the stop time, the probe would be comparing two different
       experiments and its whole conclusion would be unsupported.
    2. The measurement cards must land before the deck's FINAL `.end`, not
       before the first `.ends` subcircuit terminator -- the failure this
       probe's own development actually hit.
    3. The control variant is mandatory: without it there is no reproduction
       row, and every perturbation row is a delta against nothing.
    4. The findings may state only what the captured codes support. A
       perturbed variant whose own arm's `as-committed` run is absent has no
       baseline, so it is a comparison unavailable -- not a code that moved
       against `None`; and off-boundary codes that differ between variants are
       printed as the codes each variant captured, never as inputs that "do
       not move" (issue #1184).
    """

    FRAGMENT = (
        FULL_CONVERSION_DIR / "testbench" / "full_conversion_tb_fragment.spice"
    )

    def _fake_deck(self) -> str:
        """A deck with the shape the probe's patches depend on: the fragment's
        own input/tran cards, a subcircuit terminator to be left alone, and a
        final `.end`."""
        return (
            "* header\n"
            ".subckt dummy a b\n"
            "R1 a b 1k\n"
            ".ends\n"
            "VINP VINP 0 PWL(0.0000n {vdd_val*0.11} 1950.0000n {vdd_val*0.11})\n"
            "VINN VINN 0 PWL(0.0000n {vdd_val*0.89} 1950.0000n {vdd_val*0.89})\n"
            ".tran 0.5n 6283.3333n\n"
            ".meas tran d9_c3 find v(dout9) at=4075.0000n\n"
            ".end\n"
        )

    def test_probe_cards_land_before_the_final_end_only(self) -> None:
        out = si_probe.insert_before_end(self._fake_deck(), [".meas tran probe find v(x) at=1n"])
        lines = out.splitlines()
        self.assertEqual(lines[-1], ".end")
        self.assertEqual(lines[-2], ".meas tran probe find v(x) at=1n")
        # the subcircuit terminator is untouched, and there is exactly one copy
        # of the inserted card anywhere in the deck
        self.assertEqual(out.count(".ends"), 1)
        self.assertEqual(out.count(".meas tran probe find"), 1)

    def test_a_deck_without_a_final_end_is_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            si_probe.insert_before_end("* header\n.ends\n", [".meas tran x find v(y) at=1n"])

    def _levels(self, deck: str, pin: str) -> list[float]:
        line = next(l for l in deck.splitlines() if l.startswith(f"{pin} "))
        return [float(m.group("frac")) for m in si_probe._PWL_VALUE_RE.finditer(line)]

    def test_input_offset_is_differential_and_leaves_the_pwl_schedule_alone(self) -> None:
        deck = self._fake_deck()
        out = si_probe.offset_vin(deck, +0.1, 1.8)
        # every breakpoint TIME is untouched: blanking the value expressions
        # makes the two cards byte-identical
        for pin in ("VINP", "VINN"):
            before = next(l for l in deck.splitlines() if l.startswith(f"{pin} "))
            after = next(l for l in out.splitlines() if l.startswith(f"{pin} "))
            self.assertEqual(
                si_probe._PWL_VALUE_RE.sub("{}", before), si_probe._PWL_VALUE_RE.sub("{}", after)
            )
        # and the node set is untouched -- no series source, no extra node
        self.assertNotIn("_OFS", out)
        # +0.1 LSB differential, common mode held, at every breakpoint
        dfrac = 0.1 / 1024
        for pin, sign in (("VINP", +1.0), ("VINN", -1.0)):
            before, after = self._levels(deck, pin), self._levels(out, pin)
            self.assertEqual(len(before), len(after))
            for b, a in zip(before, after):
                self.assertAlmostEqual(a - b, sign * dfrac, places=12)

    def test_the_offset_is_rail_referenced_so_it_tracks_the_supply(self) -> None:
        """`1 LSB_diff = 2*V_REF/2^N` with `V_REF = V_DD` (DR-003), so a
        fraction-of-rail shift is the same number of LSB at every supply."""
        out = si_probe.offset_vin(self._fake_deck(), +0.1, 1.8)
        for supply_v in (1.62, 1.8, 1.98):
            one_lsb = 2.0 * supply_v / 1024
            diff_v = supply_v * (
                (self._levels(out, "VINP")[0] - self._levels(out, "VINN")[0])
                - (
                    self._levels(self._fake_deck(), "VINP")[0]
                    - self._levels(self._fake_deck(), "VINN")[0]
                )
            )
            self.assertAlmostEqual(diff_v / one_lsb, 0.1, places=9)

    def test_a_zero_offset_is_the_identity(self) -> None:
        deck = self._fake_deck()
        self.assertEqual(si_probe.offset_vin(deck, 0.0, 1.8), deck)

    def test_an_input_offset_refuses_a_deck_whose_source_cards_moved(self) -> None:
        with self.assertRaises(RuntimeError):
            si_probe.offset_vin(self._fake_deck().replace("VINP VINP 0", "VIP VINP 0"), 0.1, 1.8)

    def test_the_timestep_perturbation_moves_the_step_and_nothing_else(self) -> None:
        out = si_probe.retime_tran(self._fake_deck(), 0.25)
        self.assertIn(".tran 0.25n 6283.3333n", out)
        self.assertEqual(
            [l for l in out.splitlines() if not l.startswith(".tran")],
            [l for l in self._fake_deck().splitlines() if not l.startswith(".tran")],
        )

    def test_a_deck_without_a_tran_card_is_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            si_probe.retime_tran("* header\n.end\n", 0.25)

    def test_every_default_variant_names_a_real_arm_and_perturbation(self) -> None:
        for spec in si_probe.MIDSCALE_PROBE_VARIANTS:
            arm, sep, pert = spec.partition(":")
            self.assertTrue(sep, f"{spec!r} is not `arm:perturbation`")
            self.assertIn(arm, si_common.ARMS_BY_NAME)
            self.assertIn(pert, si_probe.PERTURBATIONS_BY_NAME)

    def test_the_default_variants_carry_the_control_and_the_anomaly_arm(self) -> None:
        self.assertIn(f"{si_common.CONTROL_ARM}:as-committed", si_probe.MIDSCALE_PROBE_VARIANTS)
        self.assertIn(
            f"{si_probe.MIDSCALE_PROBE_ARM}:as-committed", si_probe.MIDSCALE_PROBE_VARIANTS
        )

    def test_as_committed_perturbs_nothing(self) -> None:
        self.assertTrue(si_probe.AS_COMMITTED.is_as_committed)
        self.assertEqual(
            [p.name for p in si_probe.PERTURBATIONS if p.is_as_committed], ["as-committed"]
        )

    def test_the_probe_traces_the_conversion_the_anomaly_is_on(self) -> None:
        self.assertIn(si_probe.MIDSCALE_CONVERSION, si_probe.MIDSCALE_PROBE_CONVERSIONS)
        self.assertEqual(si_common.tb.input_fraction(si_probe.MIDSCALE_CONVERSION), 0.0)

    def test_the_probe_corner_is_the_corner_the_anomaly_was_recorded_at(self) -> None:
        self.assertEqual(
            si_common.corners_mod.corner_id(*si_probe.MIDSCALE_PROBE_CORNER), "fs_27c_1.80v"
        )

    def test_the_reference_record_and_its_logs_are_in_the_repo(self) -> None:
        """The probe reproduces against committed logs, so those logs -- not
        just the record's Markdown tables -- have to be present."""
        rid = si_probe.MIDSCALE_PROBE_REFERENCE_RECORD
        self.assertTrue((EXPERIMENT_DIR / "records" / f"{rid}.md").is_file())
        for arm in (si_common.CONTROL_ARM, si_probe.MIDSCALE_PROBE_ARM):
            self.assertTrue(
                (EXPERIMENT_DIR / "corners" / rid / f"{arm}__fs_27c_1.80v.log").is_file(),
                f"{arm}@fs_27c_1.80v has no committed log in record {rid}",
            )

    def test_the_anomaly_the_probe_exists_for_is_still_in_that_record(self) -> None:
        """If a later record ever supersedes this one with a reproducible
        number, this test is the tripwire that says the probe's premise moved."""
        control = si_probe.committed_reference_point(
            si_probe.MIDSCALE_PROBE_REFERENCE_RECORD, si_common.CONTROL_ARM, "fs_27c_1.80v"
        )
        arm = si_probe.committed_reference_point(
            si_probe.MIDSCALE_PROBE_REFERENCE_RECORD, si_probe.MIDSCALE_PROBE_ARM, "fs_27c_1.80v"
        )
        self.assertIsNotNone(control)
        self.assertIsNotNone(arm)
        self.assertEqual(si_probe._conv_code(control, si_probe.MIDSCALE_CONVERSION), 511)
        self.assertEqual(si_probe._conv_code(arm, si_probe.MIDSCALE_CONVERSION), 505)

    def test_the_closest_trial_is_the_one_a_perturbation_could_flip(self) -> None:
        trials = [
            {
                "conversion": si_probe.MIDSCALE_CONVERSION,
                "trials": [
                    {"bit": 9, "missing": False, "v_in_mv": -0.001, "v_in_lsb": -0.0003,
                     "decision": 0, "dout": 0},
                    {"bit": 8, "missing": False, "v_in_mv": 894.2, "v_in_lsb": 254.4,
                     "decision": 1, "dout": 0},
                ],
            }
        ]
        worst = si_probe.closest_trial(trials, si_probe.MIDSCALE_CONVERSION)
        self.assertEqual(worst["bit"], 9)

    @staticmethod
    def _probe_point(variant: str, codes: dict[int, int | None]) -> dict:
        """A probe point carrying only what the findings formatter reads: the
        variant's name, its arm, its perturbation and the mid-scale codes it
        captured (per conversion; `None` for an unmeasured one)."""
        arm, _, pert = variant.partition(":")
        return dict(
            variant=variant,
            arm=arm,
            perturbation=pert,
            corner_id="fs_27c_1.80v",
            supply_v=1.8,
            lsb_mv=2.0 * 1.8 / 1024 * 1e3,
            conversions=[
                dict(conversion=c, fraction=si_common.tb.input_fraction(c), code=codes.get(c))
                for c in si_probe.MIDSCALE_PROBE_CONVERSIONS
            ],
            trials=[],
            extras={},
            missing=[],
            wall_s=0.0,
            reused=False,
        )

    def test_findings_report_perturbation_codes_only_against_a_measured_baseline(self) -> None:
        """A selection the CLI accepts with no `package-r-only:as-committed`
        run (issue #1184): the control's own 511 is NOT that arm's baseline,
        so the stepped variant has an unavailable comparison -- not a code that
        moved against `None`, and not a numeric match against the control."""
        control = self._probe_point("ideal:as-committed", {2: 384, 3: 511, 4: 640})
        stepped = self._probe_point("package-r-only:tran-step-0.25n", {2: 385, 3: 511, 4: 640})
        text = "\n".join(si_probe.midscale_probe_findings_lines([control, stepped]))

        (pert,) = [ln for ln in text.splitlines() if "comparison unavailable" in ln]
        self.assertIn(
            "`package-r-only:tran-step-0.25n` reads 511 -- comparison unavailable: "
            "`package-r-only:as-committed` was not run",
            pert,
        )
        self.assertIn("0 comparable variant–baseline pairs", pert)
        self.assertIn("1 without a comparison", pert)
        # Python's `None` is never rendered as a code value
        self.assertNotIn("None", text.replace("None of these variants changes", ""))
        self.assertNotIn("move this code", text)
        self.assertNotIn("moved the mid-scale", text)

    def test_a_supplied_baseline_still_yields_a_numeric_perturbation_comparison(self) -> None:
        control = self._probe_point("ideal:as-committed", {2: 384, 3: 511, 4: 640})
        held = self._probe_point("ideal:tran-step-0.25n", {2: 384, 3: 511, 4: 640})
        offset = self._probe_point("ideal:vin+0.1lsb", {2: 384, 3: 512, 4: 640})
        text = "\n".join(si_probe.midscale_probe_findings_lines([control, held, offset]))

        self.assertIn(
            "`ideal:vin+0.1lsb` reads 512 against its own arm's as-committed 511 (+1 LSB)",
            text,
        )
        self.assertIn(
            "`ideal:tran-step-0.25n` reads 511 against its own arm's as-committed 511 (+0 LSB)",
            text,
        )
        self.assertIn("1 of 2 comparable variants read a different code than their baseline", text)
        self.assertNotIn("comparison unavailable", text)
        self.assertIn("None of these variants changes the supply network", text)

    def test_an_unmeasured_perturbed_code_is_unavailable_not_a_move(self) -> None:
        control = self._probe_point("ideal:as-committed", {2: 384, 3: 511, 4: 640})
        failed = self._probe_point("ideal:vin+0.1lsb", {2: 384, 3: None, 4: 640})
        (pert,) = [
            ln
            for ln in si_probe.midscale_probe_findings_lines([control, failed])
            if "comparison unavailable" in ln
        ]
        self.assertIn("`ideal:vin+0.1lsb` has no measured mid-scale code", pert)
        self.assertIn("0 comparable variant–baseline pairs", pert)
        self.assertNotIn("None", pert.replace("None of these variants changes", ""))

    def test_off_boundary_findings_print_the_captured_codes_without_a_verdict(self) -> None:
        """The off-boundary codes differ between the two variants here; the
        finding is the two codes, each attributed to the variant that captured
        it -- not "do not move at all"."""
        control = self._probe_point("ideal:as-committed", {2: 384, 3: 511, 4: 640})
        stepped = self._probe_point("package-r-only:tran-step-0.25n", {2: 385, 3: 511, 4: 640})
        (off,) = [
            ln
            for ln in si_probe.midscale_probe_findings_lines([control, stepped])
            if "`-0.25*V_REF`" in ln
        ]
        self.assertIn(
            "`-0.25*V_REF`: 384 (`ideal:as-committed`), 385 (`package-r-only:tran-step-0.25n`)",
            off,
        )
        self.assertIn(
            "`+0.25*V_REF`: 640 (`ideal:as-committed`, `package-r-only:tran-step-0.25n`)", off
        )
        for verdict in ("do not move at all", "not of the deck", "do not move"):
            self.assertNotIn(verdict, off)
        # the mid-scale code itself belongs to the other findings, not here
        self.assertNotIn("`+0.00*V_REF`", off)

    def test_off_boundary_findings_mark_an_unmeasured_code(self) -> None:
        control = self._probe_point("ideal:as-committed", {2: None, 3: 511, 4: 640})
        (off,) = [
            ln
            for ln in si_probe.midscale_probe_findings_lines([control])
            if "`-0.25*V_REF`" in ln
        ]
        self.assertIn("`-0.25*V_REF`: n/a (`ideal:as-committed`)", off)
        self.assertNotIn("None", off)

    def test_findings_say_so_when_no_perturbed_variant_ran(self) -> None:
        control = self._probe_point("ideal:as-committed", {2: 384, 3: 511, 4: 640})
        text = "\n".join(si_probe.midscale_probe_findings_lines([control]))
        self.assertIn("No perturbed variant was run", text)
        self.assertNotIn("moved the mid-scale", text)

    def test_dr018_exists_and_states_the_reading_rule(self) -> None:
        dr = REPO_ROOT / "spec" / "decision-records" / "DR-018-midscale-code-metastable-msb.md"
        self.assertTrue(dr.is_file(), "DR-018 is missing")
        text = dr.read_text()
        self.assertIn("#455", text)
        self.assertIn("+0.00", text)
        for other in ("DR-012", "DR-015", "DR-017", "DR-004"):
            self.assertIn(other, text, f"DR-018 does not relate itself to {other}")

    def test_the_sign_bit_really_gates_every_sel_pair(self) -> None:
        """DR-018's "a disturbed sign trial is not a 1-LSB event" argument reads
        the committed netlist, so the netlist is checked here rather than
        trusted: all nine SELn/SELp pairs must be gated by DOUT9/DOUT9N."""
        netlist = (REPO_ROOT / "design" / "sar_adc_top.spice").read_text()
        seln = re.findall(r"^xand_seln(\d) (\S+) (\S+) ", netlist, re.MULTILINE)
        selp = re.findall(r"^xand_selp(\d) (\S+) (\S+) ", netlist, re.MULTILINE)
        self.assertEqual(len(seln), 9)
        self.assertEqual(len(selp), 9)
        for _bit, a, b in seln:
            self.assertIn("DOUT9N", (a, b))
        for _bit, a, b in selp:
            self.assertIn("DOUT9", (a, b))
        # and the offset-binary recode is the same sign bit again
        self.assertEqual(
            len(re.findall(r"^xxor_code\d DOUT\d DOUT9N ", netlist, re.MULTILINE)), 9
        )


DR017 = REPO_ROOT / "spec" / "decision-records" / "DR-017-on-die-decoupling-budget.md"


class TestDecapTieMeasurement(unittest.TestCase):
    """The decoupling-tie resistances are READ from a committed layout record,
    never typed in (issue #465).

    This is the first thing in `sim/` that puts a number measured in `layout/`
    into a netlist, so the failure mode is new: a hand-copied ohm value drifting
    from the layout record it claims to come from would be invisible in both
    trees. Every guard here refuses rather than degrades, because the
    alternative is an append-only sim record stating a resistance no layout ever
    had.
    """

    def _report(self) -> dict:
        return json.loads(
            (REPO_ROOT / si_common.DECAP_TIE_RECORD / "decap-ties.json").read_text()
        )

    def test_the_pinned_record_is_a_committed_layout_report(self) -> None:
        self.assertTrue(
            (REPO_ROOT / si_common.DECAP_TIE_RECORD / "decap-ties.json").is_file(),
            f"{si_common.DECAP_TIE_RECORD}/decap-ties.json is not in the tree",
        )
        # Pinned by id, not resolved through reports/LATEST: a record is
        # append-only evidence, and the resistance a simulation ran at must stay
        # legible after a later layout record moves that pointer.
        self.assertIn("/reports/", si_common.DECAP_TIE_RECORD)
        self.assertNotIn("LATEST", si_common.DECAP_TIE_RECORD)

    def test_every_ohm_matches_the_layout_record_exactly(self) -> None:
        ties = si_decap.load_decap_ties()
        report = self._report()
        for terminal, key in si_decap.DECAP_TIE_KEYS.items():
            self.assertAlmostEqual(
                ties.tie_ohm[terminal],
                report["ties"][key]["tie_ohm"],
                places=9,
                msg=f"{terminal} drifted from {si_common.DECAP_TIE_RECORD}",
            )
        self.assertEqual(
            ties.esr_ohm, {k: float(v) for k, v in report["per_domain"]["esr_ohm"].items()}
        )
        self.assertAlmostEqual(
            ties.capacitance_f, report["per_domain"]["capacitance_F"], places=18
        )

    def test_each_domains_esr_is_its_two_ties_in_series(self) -> None:
        ties = si_decap.load_decap_ties()
        for _instance, domain, terminals in si_common.DECAP_DEVICES:
            self.assertAlmostEqual(
                sum(ties.tie_ohm[t] for t in terminals), ties.esr_ohm[domain], places=3
            )

    def _write_report(self, mutate) -> str:
        import tempfile

        report = self._report()
        mutate(report)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, tmp, ignore_errors=True)
        (tmp / "decap-ties.json").write_text(json.dumps(report))
        return str(tmp)

    def test_a_probe_that_disowns_its_own_model_is_refused(self) -> None:
        """`model_matches_drawn_geometry` is the probe's statement that each
        segment of its ladder is a rectangle the layout really drew. A report
        that says otherwise describes a layout nobody built."""
        path = self._write_report(
            lambda r: r.update(model_matches_drawn_geometry=False, model_problems=["x"])
        )
        with self.assertRaises(RuntimeError) as cm:
            si_decap.load_decap_ties(path)
        self.assertIn("does NOT match the drawn geometry", str(cm.exception))

    def test_a_schema_bump_is_refused_rather_than_guessed_at(self) -> None:
        path = self._write_report(lambda r: r.update(schema_version=2))
        with self.assertRaises(RuntimeError):
            si_decap.load_decap_ties(path)

    def test_a_report_that_disagrees_with_itself_is_refused(self) -> None:
        """If the per-tie ohms do not sum to the per-domain ESR, the two halves
        of the file disagree about the same domain and neither may be simulated."""
        path = self._write_report(
            lambda r: r["ties"]["VDD (analog supply -> both top plates)"].update(tie_ohm=99.0)
        )
        with self.assertRaises(RuntimeError) as cm:
            si_decap.load_decap_ties(path)
        self.assertIn("disagrees with itself", str(cm.exception))

    def test_a_missing_report_is_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            si_decap.load_decap_ties("layout/sar-adc-top/reports/does-not-exist")


class TestDecapEsrLadder(unittest.TestCase):
    """`--decap-esr` is a strict ONE-element ladder over a measured resistance
    (issue #465), and its whole value rests on two properties: the `0x` rung is
    the committed netlist card for card, and the `1x` rung inserts each tie's
    own resistance into its own leg."""

    def setUp(self) -> None:
        self.ties = si_decap.load_decap_ties()

    def test_the_zero_rung_is_card_for_card_the_package_arm(self) -> None:
        self.assertTrue(
            si_decap.decap_esr_anchor_matches_base_arm(self.ties),
            "the 0x rung is no longer the committed netlist + the `package` arm -- "
            "the ladder would be anchored to nothing",
        )

    def test_the_zero_rung_carries_no_tie_resistors_at_all(self) -> None:
        """Not four zero-valued ones: a 0 Ohm resistor is a different element
        with two extra nodes, and the point of that rung is to BE the committed
        netlist."""
        self.assertEqual(si_decap.decap_esr_arm(0.0, self.ties).decap_ties, ())

    def test_anchor_rejects_changed_dut_ties_with_matching_network_cards(self) -> None:
        rung_with_ties = si_decap.decap_esr_arm(1.0, self.ties)
        with patch.object(si_decap, "decap_esr_arm", return_value=rung_with_ties):
            self.assertFalse(si_decap.decap_esr_anchor_matches_base_arm(self.ties))

    def test_the_ladder_moves_only_the_tie_resistance(self) -> None:
        base = si_common.ARMS_BY_NAME[si_decap.DECAP_ESR_BASE_ARM]
        for mult in (0.0, 1.0, 2.5):
            rung = si_decap.decap_esr_arm(mult, self.ties)
            self.assertEqual(rung.bonds, base.bonds, f"{mult}x moved a bond")
            self.assertEqual(rung.substrate, base.substrate, f"{mult}x moved the substrate link")

    def test_each_tie_resistance_lands_on_its_own_leg(self) -> None:
        rung = si_decap.decap_esr_arm(1.0, self.ties)
        by_key = {(inst, terminal): ohms for inst, terminal, ohms in rung.decap_ties}
        self.assertEqual(len(rung.decap_ties), 4)
        for instance, _domain, terminals in si_common.DECAP_DEVICES:
            for terminal in terminals:
                self.assertAlmostEqual(
                    by_key[(instance, terminal)], self.ties.tie_ohm[terminal], places=9
                )

    def test_a_rung_scales_every_tie_by_the_same_multiplier(self) -> None:
        rung = si_decap.decap_esr_arm(0.25, self.ties)
        for instance, terminal, ohms in rung.decap_ties:
            self.assertAlmostEqual(ohms, self.ties.tie_ohm[terminal] * 0.25, places=9)

    def test_a_negative_multiplier_is_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            si_decap.decap_esr_arm(-1.0, self.ties)

    def _body(self) -> str:
        body, _hits = si_common.patch_dut_ground(si_common.fc.dut_text())
        return body

    def test_the_patch_re_points_only_the_decoupling_cards(self) -> None:
        body = self._body()
        patched, cards = si_common.patch_dut_decap_ties(body, si_decap.decap_esr_arm(1.0, self.ties))
        changed = [
            (a, b)
            for a, b in zip(body.splitlines(), patched.splitlines())
            if a != b
        ]
        self.assertEqual(len(body.splitlines()), len(patched.splitlines()))
        self.assertEqual(len(changed), len(si_common.DECAP_DEVICES), changed)
        for old, _new in changed:
            self.assertTrue(
                any(old.startswith(inst) for inst, _d, _t in si_common.DECAP_DEVICES), old
            )
        self.assertEqual(len(cards), 4)

    def test_the_emitted_resistors_reach_the_right_die_nodes(self) -> None:
        body = self._body()
        _patched, cards = si_common.patch_dut_decap_ties(body, si_decap.decap_esr_arm(1.0, self.ties))
        emitted = {}
        for card in cards:
            inst, node_a, node_b, value = card.split()
            emitted[inst] = (node_a, node_b, float(value))
        for instance, _domain, terminals in si_common.DECAP_DEVICES:
            for terminal in terminals:
                key = f"RTIE_{instance.lstrip('X').upper()}_{terminal}"
                self.assertIn(key, emitted)
                die_node, plate_node, ohms = emitted[key]
                self.assertEqual(die_node, si_common.TERMINALS[terminal]["die"])
                self.assertEqual(plate_node, f"{instance.lstrip('X').upper()}_{terminal}")
                self.assertAlmostEqual(ohms, self.ties.tie_ohm[terminal], places=6)

    def test_the_series_resistance_per_domain_is_the_measured_esr(self) -> None:
        """The number the record reports must be the number the deck contains."""
        rung = si_decap.decap_esr_arm(1.0, self.ties)
        for _instance, domain, terminals in si_common.DECAP_DEVICES:
            in_deck = sum(
                ohms
                for inst, terminal, ohms in rung.decap_ties
                if terminal in terminals
            )
            self.assertAlmostEqual(in_deck, self.ties.esr_ohm[domain], places=3)

    def test_every_named_arm_leaves_the_dut_body_untouched(self) -> None:
        """Which is what keeps all five committed arms' decks byte-identical to
        what they assembled before this transformation existed."""
        body = self._body()
        for arm in si_common.ARMS:
            patched, cards = si_common.patch_dut_decap_ties(body, arm)
            self.assertEqual(patched, body, arm.name)
            self.assertEqual(cards, [], arm.name)

    def test_a_netlist_without_the_decoupling_card_is_refused(self) -> None:
        body = "\n".join(
            line for line in self._body().splitlines() if not line.startswith("XCdecap_a")
        )
        with self.assertRaises(RuntimeError) as cm:
            si_common.patch_dut_decap_ties(body, si_decap.decap_esr_arm(1.0, self.ties))
        self.assertIn("XCdecap_a", str(cm.exception))

    def test_a_swapped_plate_order_is_refused_rather_than_mis_tied(self) -> None:
        """A resistance inserted into the wrong leg would still simulate and
        still write a plausible record."""
        body = self._body().replace(
            f"XCdecap_a {si_common.GND_DIE} VDD ", f"XCdecap_a VDD {si_common.GND_DIE} "
        )
        with self.assertRaises(RuntimeError) as cm:
            si_common.patch_dut_decap_ties(body, si_decap.decap_esr_arm(1.0, self.ties))
        self.assertIn("not the expected", str(cm.exception))

    def test_a_different_decoupling_device_is_refused(self) -> None:
        body = self._body().replace(
            f"XCdecap_a {si_common.GND_DIE} VDD sky130_fd_pr__cap_mim_m3_1",
            f"XCdecap_a {si_common.GND_DIE} VDD some_other_cap",
        )
        with self.assertRaises(RuntimeError) as cm:
            si_common.patch_dut_decap_ties(body, si_decap.decap_esr_arm(1.0, self.ties))
        self.assertIn("no longer a", str(cm.exception))

    def test_rung_names_cannot_collide_with_either_sweep(self) -> None:
        names = {si_decap.decap_esr_arm_name(m) for m in (0.0, 1.0)}
        others = {si_sweep.sweep_arm_name(1.0, 30.0), si_null_sweep.null_sweep_arm_name(30.0)} | {
            arm.name for arm in si_common.ARMS
        }
        self.assertEqual(names & others, set())

    def test_the_default_ladder_contains_the_anchor_rung(self) -> None:
        self.assertIn(0.0, si_decap.DECAP_ESR_MULTIPLIERS)
        self.assertIn(1.0, si_decap.DECAP_ESR_MULTIPLIERS)


class TestDecapEsrVerdict(unittest.TestCase):
    """The verdict is COMPUTED from the two rungs, because it is the whole
    deliverable of issue #465 and a written one could drift from the table it
    sits under."""

    def _points(self, pp_0: dict[str, float], pp_1: dict[str, float]) -> list[dict]:
        def point(arm: str, pps: dict[str, float]) -> dict:
            return {
                "arm": arm,
                "corner_id": "tt_27c_1.80v",
                "conversions": [
                    {"conversion": i + 1, "fraction": f, "code": 100}
                    for i, f in enumerate(si_common.tb.INPUT_FRACTIONS)
                ],
                "extras": {f"{k}_pp": v for k, v in pps.items()},
            }

        return [
            point(si_decap.decap_esr_arm_name(0.0), pp_0),
            point(si_decap.decap_esr_arm_name(1.0), pp_1),
        ]

    def _all(self, value: float) -> dict[str, float]:
        return {probe: value for probe, _n, _l in si_common.RAIL_PROBES}

    def test_a_lower_excursion_with_the_ties_in_is_damping(self) -> None:
        v = si_decap.decap_esr_verdict(self._points(self._all(0.040), self._all(0.030)), (0.0, 1.0))
        self.assertTrue(v["available"])
        self.assertEqual(v["direction"], "damping")

    def test_a_higher_excursion_with_the_ties_in_is_amplifying(self) -> None:
        v = si_decap.decap_esr_verdict(self._points(self._all(0.030), self._all(0.040)), (0.0, 1.0))
        self.assertEqual(v["direction"], "amplifying")

    def test_a_sub_band_difference_is_a_wash(self) -> None:
        v = si_decap.decap_esr_verdict(self._points(self._all(0.030), self._all(0.0303)), (0.0, 1.0))
        self.assertEqual(v["direction"], "wash")

    def test_rails_that_disagree_are_reported_as_mixed(self) -> None:
        pp_0 = self._all(0.030)
        pp_1 = dict(pp_0)
        probes = [probe for probe, _n, _l in si_common.RAIL_PROBES]
        pp_1[probes[0]] = 0.060
        pp_1[probes[1]] = 0.010
        v = si_decap.decap_esr_verdict(self._points(pp_0, pp_1), (0.0, 1.0))
        self.assertEqual(v["direction"], "mixed")

    def test_a_missing_rung_is_unavailable_not_a_verdict(self) -> None:
        points = self._points(self._all(0.030), self._all(0.040))[:1]
        v = si_decap.decap_esr_verdict(points, (0.0, 1.0))
        self.assertFalse(v["available"])
        self.assertEqual(v["direction"], "unavailable")

    def test_every_direction_has_a_via_array_reading(self) -> None:
        """The record's "what this means for the drawn geometry" sentence is
        keyed on the verdict, so a direction with no reading would be a silent
        KeyError after an hours-long run."""
        for direction in ("damping", "amplifying", "wash", "mixed", "unavailable"):
            self.assertIn(direction, si_decap.DECAP_ESR_VIA_ARRAY_READING)
            self.assertTrue(si_decap.DECAP_ESR_VIA_ARRAY_READING[direction].strip())


class TestDecapEsrRecordDoesNotMoveThePointer(unittest.TestCase):
    """The ladder writes its own record and must NOT move `records/LATEST`.

    Same disposition, and the same reason, as the two sweep writers: that
    pointer names the record this campaign's cited claim rests on, and this
    record supersedes none of it -- it asks a different question, on a DUT body
    no other record in this campaign has ever simulated.
    """

    def _write(self) -> tuple[Path, Path]:
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)

        ties = si_decap.load_decap_ties()

        def point(arm: str, pp: float) -> dict:
            return _record_point(
                arm,
                pp,
                currents={"i_vdd": 1e-6, "i_vpwr": 2e-6, "i_vrefp": 1e-6, "i_vcm": 1e-7},
                extras={
                    **{f"{probe}_pp": pp for probe, _n, _l in si_common.RAIL_PROBES},
                    "i_gnda": 2.2e-6,
                },
            )

        points = [point(si_common.CONTROL_ARM, 0.0)] + [
            point(si_decap.decap_esr_arm_name(m), 0.040 - 0.005 * m)
            for m in si_decap.DECAP_ESR_MULTIPLIERS
        ]
        with provenance_fixture.fake_provenance(si_common, tmp_dir):
            path = si_decap.write_decap_esr_record(
                points, "* netlist\n", si_decap.DECAP_ESR_MULTIPLIERS, ties
            )
        return path, tmp_dir

    def test_complete_record_bytes(self) -> None:
        self.assertEqual(
            _fixture_record_digest(self._write),
            "6fa88f66a6466e32200f90f7e0d230d49070812e860b589ff045983d4687e120",
        )

    def test_the_latest_pointer_is_not_moved(self) -> None:
        _path, tmp_dir = self._write()
        self.assertFalse((tmp_dir / "records" / "LATEST").exists())

    def test_the_record_says_it_supersedes_nothing(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("- **Supersedes**: (none)", text)
        self.assertIn("It supersedes nothing", text)

    def test_the_record_states_the_sign_and_what_it_means_for_the_geometry(self) -> None:
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("## The measured decoupling ties (issue #440)", text)
        self.assertIn("## Findings", text)
        self.assertIn("The sign, which is what this record exists to establish", text)
        self.assertIn("What that means for the drawn geometry", text)
        self.assertIn("## What this ladder does not cover", text)
        self.assertIn("## Subset-corner justification", text)
        # The half of DR-017's item this ladder does NOT close must be named.
        self.assertIn("The interconnect INDUCTANCE of the same ties", text)
        self.assertIn(si_common.DECAP_TIE_RECORD, text)
        self.assertIn(
            "Written by `sim/supply-impedance-sensitivity/run_supply_impedance.py "
            "--decap-esr --record`",
            text,
        )

    def test_the_record_cannot_be_mistaken_for_any_other_record_shape(self) -> None:
        """Three record shapes already live in this `records/` tree, and the
        citation gate tells them apart by their own header lines (`- **Arms**:`
        for an arm comparison, `- **Grid**:` for the 2-D sweep, `- **Ladder**: N
        substrate-return resistances` for the null-option ladder). A fourth
        shape that collided with one of them would be miscounted by a check that
        cannot see it."""
        sys.path.insert(0, str(REPO_ROOT / "docs" / "chipalooza"))
        import check_proposal_citations as gate  # noqa: PLC0415

        path, _tmp = self._write()
        text = path.read_text()
        self.assertIsNone(gate.ARM_RECORD_RE.search(text))
        self.assertIsNone(gate.SWEEP_RECORD_GRID_RE.search(text))
        self.assertIsNone(gate.NULL_SWEEP_RECORD_RE.search(text))

    def test_every_run_appears_with_its_raw_log_and_deck(self) -> None:
        _path, tmp_dir = self._write()
        dumped = sorted(p.name for p in (tmp_dir / "corners" / "REC").iterdir())
        self.assertEqual(len(dumped), 2 * (len(si_decap.DECAP_ESR_MULTIPLIERS) + 1), dumped)

    def test_the_shared_tables_use_rung_as_the_row_label_and_render_their_rows(self) -> None:
        """This writer is the one of the three that labels rows `rung` rather
        than `point` -- pinned here so the shared helpers' `row_label`
        parameter is confirmed wired correctly, not just present. Also pins
        that this writer's own copy of the wall-clock cache-reuse note --
        which, before issue #486, silently dropped two sentences the other
        two writers' copies carried -- now renders the same reconciled note
        `TestSharedRecordTableHelpers` pins directly against the helper."""
        path, _tmp = self._write()
        text = path.read_text()
        self.assertIn("## Captured code per rung", text)
        first_rung = si_decap.decap_esr_arm_name(si_decap.DECAP_ESR_MULTIPLIERS[0])
        self.assertIn("| `ideal` | 214 | 383 | 511 | 641 | 1023 | -- (control) |", text)
        self.assertIn(
            f"| `{first_rung}` | 214 (+0) | 383 (+0) | 511 (+0) | 641 (+0) | "
            "1023 (+0) | 0 |",
            text,
        )
        self.assertIn("| rung | wall clock (s) | x the `ideal` control |", text)
        self.assertIn("| `ideal` | 600 | 1.00x |", text)
        self.assertIn(f"| `{first_rung}` | 600 | 1.00x |", text)


class TestDR017RoutingParasiticsItemIsAnswered(unittest.TestCase):
    """DR-017's routing-parasitics open item said the sign of the interconnect
    ESR's net effect was unmeasured and named the run that would settle it
    (issue #465). Once that run exists, the record must say which way it went --
    in DR-017, by record-id, whichever way the measurement came out."""

    def test_dr017_names_the_ladder_that_closes_its_item(self) -> None:
        self.assertIn("--decap-esr", DR017.read_text())

    def test_dr017_cites_a_record_of_this_campaign_by_id(self) -> None:
        text = DR017.read_text()
        ids = {p.stem for p in (EXPERIMENT_DIR / "records").glob("*.md")}
        self.assertTrue(ids, "the campaign has minted no record yet")
        self.assertTrue(
            any(rid in text for rid in ids),
            f"DR-017 cites none of this campaign's records {sorted(ids)}",
        )

    def test_dr017_still_names_the_clause_it_answered(self) -> None:
        """Append-only house style: the clause is answered in place, not
        deleted, so a reader can still see what was once unmeasured."""
        text = DR017.read_text()
        self.assertIn("The sign of the net effect is", text)

class TestDR012OpenItemIsRetired(unittest.TestCase):
    """The acceptance criterion this campaign exists to satisfy: DR-012's
    "the impedance argument is unmeasured" item is retired by citation rather
    than left to be remembered."""

    def test_dr012_cites_this_campaign(self) -> None:
        self.assertTrue(
            "sim/supply-impedance-sensitivity" in DR012.read_text(),
            "DR-012 does not cite sim/supply-impedance-sensitivity/ -- its "
            '"the impedance argument is unmeasured" open item is not retired',
        )

    def test_dr012_cites_a_record_of_this_campaign_by_id(self) -> None:
        """Retired *by citation* means by record-id, not by directory name: a
        reader must be able to open the evidence the item now rests on."""
        text = DR012.read_text()
        ids = {p.stem for p in (EXPERIMENT_DIR / "records").glob("*.md")}
        self.assertTrue(ids, "the campaign has minted no record yet")
        self.assertTrue(
            any(rid in text for rid in ids),
            f"DR-012 cites none of this campaign's records {sorted(ids)}",
        )

    def test_dr012_still_names_the_item_it_retired(self) -> None:
        """Append-only house style: the item is struck through and answered, not
        deleted, so a reader can see what was once open."""
        text = DR012.read_text()
        self.assertIn("The impedance argument is unmeasured", text)
        self.assertIn("#378", text)



class TestUnavailablePowerRendersAsNa(unittest.TestCase):
    """Issues #569/#573: `run_conversion.decode()` now returns
    `power_w=None` (and omits the current from `currents`) when a required
    supply current is missing or non-finite. Every average-current table this
    runner writes must render that as `n/a` -- the convention
    `run_conversion.format_point()`/`write_record()` use -- instead of raising
    `TypeError` on `None * 1e6`. Finite rows must stay byte-identical to the
    pre-fix `f"{p['power_w'] * 1e6:.3f}"` rendering.

    The three fixed sites: `write_record()`'s "Average rail current over the
    same conversion" table, `_rail_current_table_lines()` (both sweep
    writers), and `write_decap_esr_record()`'s "Average rail current per rung"
    table. The two full writers are exercised end-to-end into a temporary
    directory, never the committed evidence tree.
    """

    CID = "tt_27c_1.80v"

    def _point(self, arm: str, *, power_w: float | None, currents: dict | None = None) -> dict:
        return {
            "arm": arm,
            "corner_id": self.CID,
            "process_corner": "tt",
            "temp_c": 27.0,
            "supply_v": 1.8,
            "point_id": f"{arm}@{self.CID}",
            "conversions": [
                {"conversion": i + 1, "fraction": f, "code": c}
                for i, (f, c) in enumerate(zip(si_common.tb.INPUT_FRACTIONS, [214, 383, 511, 641, 1023]))
            ],
            "currents": (
                {"i_vdd": 1e-6, "i_vpwr": 2e-6, "i_vrefp": 1e-6, "i_vcm": 1e-7}
                if currents is None
                else currents
            ),
            "power_w": power_w,
            "extras": {
                **{f"{probe}_pp": 0.010 for probe, _n, _l in si_common.RAIL_PROBES},
                "i_gnda": 2.2e-6,
            },
            "margins": {},
            "all_ok": power_w is not None,
            "missing": [] if power_w is not None else ["i_vdd"],
            "log_text": "LOG\n",
            "deck_text": "* deck\n",
            "wall_s": 600.0,
            "reused": False,
        }

    def _unavailable(self, arm: str) -> dict:
        # i_vdd missing/non-finite: dropped from `currents`, power unavailable.
        return self._point(
            arm,
            power_w=None,
            currents={"i_vpwr": 2e-6, "i_vrefp": 1e-6, "i_vcm": 1e-7},
        )

    def _write(self, writer) -> str:
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)
        with provenance_fixture.fake_provenance(si_common, tmp_dir):
            path = writer()
        self.assertTrue(str(path).startswith(str(tmp_dir)))
        return path.read_text()

    # -- the shared helpers -------------------------------------------------

    def test_uw_renders_none_as_na_and_finite_as_before(self) -> None:
        self.assertEqual(si_common._uw(None), "n/a")
        for value in (27.9e-6, 0.0, 1.23456e-3, -4.5e-9):
            self.assertEqual(si_common._uw(value), f"{value * 1e6:.3f}")

    def test_avg_current_cells_finite_control_is_byte_identical(self) -> None:
        p = self._point(si_common.CONTROL_ARM, power_w=27.9e-6)
        self.assertEqual(
            si_common._avg_current_cells(p), "1.000 | 2.000 | 2.200 | 1.000 | 0.100 | 27.900 |"
        )

    def test_avg_current_cells_unavailable_power(self) -> None:
        cells = si_common._avg_current_cells(self._unavailable("package"))
        self.assertEqual(cells, "n/a | 2.000 | 2.200 | 1.000 | 0.100 | n/a |")

    # -- site 2: _rail_current_table_lines (both sweep writers) -------------

    def test_rail_current_table_finite_control_is_byte_identical(self) -> None:
        p = self._point(si_common.CONTROL_ARM, power_w=27.9e-6)
        rows = si_common._rail_current_table_lines([p], "point")
        pp = " | ".join("10.000" for _ in si_common.RAIL_PROBES)
        self.assertIn(f"| `ideal` | {pp} | 1.000 | 2.000 | 2.200 | 27.900 |", rows)

    def test_rail_current_table_unavailable_power(self) -> None:
        rows = si_common._rail_current_table_lines([self._unavailable("package")], "point")
        pp = " | ".join("10.000" for _ in si_common.RAIL_PROBES)
        self.assertIn(f"| `package` | {pp} | n/a | 2.000 | 2.200 | n/a |", rows)

    # -- site 1: write_record() ---------------------------------------------

    def _write_arm_record(self, other: dict) -> str:
        control = self._point(si_common.CONTROL_ARM, power_w=27.9e-6)
        return self._write(
            lambda: si_arm.write_record(
                [control, other], "* netlist\n", False, [si_common.CONTROL_ARM, other["arm"]]
            )
        )

    def test_write_record_unavailable_power(self) -> None:
        text = self._write_arm_record(self._unavailable("package"))
        self.assertIn(
            f"| `{self.CID}` | `package` | n/a | 2.000 | 2.200 | 1.000 | 0.100 | n/a |", text
        )
        self.assertIn(
            f"| `{self.CID}` | `ideal` | 1.000 | 2.000 | 2.200 | 1.000 | 0.100 | 27.900 |",
            text,
        )

    def test_write_record_finite_control(self) -> None:
        text = self._write_arm_record(self._point("package", power_w=31.25e-6))
        self.assertIn(
            f"| `{self.CID}` | `package` | 1.000 | 2.000 | 2.200 | 1.000 | 0.100 | 31.250 |",
            text,
        )
        self.assertNotIn("| n/a |\n", text.split("## Average rail current")[1].split("##")[0])

    # -- site 3: write_decap_esr_record() -----------------------------------

    def _write_decap_record(self, unavailable: bool) -> str:
        control = self._point(si_common.CONTROL_ARM, power_w=27.9e-6)
        rungs = [
            self._unavailable(si_decap.decap_esr_arm_name(m))
            if unavailable and i == 0
            else self._point(si_decap.decap_esr_arm_name(m), power_w=27.9e-6)
            for i, m in enumerate(si_decap.DECAP_ESR_MULTIPLIERS)
        ]
        ties = si_decap.load_decap_ties()
        return self._write(
            lambda: si_decap.write_decap_esr_record(
                [control] + rungs, "* netlist\n", si_decap.DECAP_ESR_MULTIPLIERS, ties
            )
        )

    def test_write_decap_esr_record_unavailable_power(self) -> None:
        text = self._write_decap_record(unavailable=True)
        first = si_decap.decap_esr_arm_name(si_decap.DECAP_ESR_MULTIPLIERS[0])
        self.assertIn(f"| `{first}` | n/a | 2.000 | 2.200 | 1.000 | 0.100 | n/a |", text)

    def test_write_decap_esr_record_finite_control(self) -> None:
        text = self._write_decap_record(unavailable=False)
        self.assertIn("| `ideal` | 1.000 | 2.000 | 2.200 | 1.000 | 0.100 | 27.900 |", text)
        first = si_decap.decap_esr_arm_name(si_decap.DECAP_ESR_MULTIPLIERS[0])
        self.assertIn(f"| `{first}` | 1.000 | 2.000 | 2.200 | 1.000 | 0.100 | 27.900 |", text)

    def test_no_writer_multiplies_power_w_directly(self) -> None:
        """Every module a record writer could be in, not just the entry point.

        Issue #848 moved all five writers out of `run_supply_impedance.py` and
        into the campaign package; a scan that still read only the entry point
        would pass on an empty file and grade nothing. The file list is derived
        from the imported modules rather than written out, so a campaign module
        added later is scanned without this test being edited.
        """
        sources = [Path(si.__file__)] + sorted(
            Path(si_common.__file__).parent.glob("*.py")
        )
        self.assertGreaterEqual(len(sources), 7, [p.name for p in sources])
        for path in sources:
            with self.subTest(module=path.name):
                self.assertIsNone(re.search(r"power_w['\"]\]\s*\*", path.read_text()))


class TestCitationGateStillReadsTheMovedTables(unittest.TestCase):
    """The proposal-citation gate parses four of this campaign's tables out of
    SOURCE TEXT, and reports a parse that matches nothing as an ungraded
    silence rather than as a failure (`docs/chipalooza/check_proposal_citations
    .py`, checks 31/32/34). That is the right behavior for a document gate --
    and it means a table moving to another file switches its check OFF with
    nothing in the output to say so.

    Issue #848 moved exactly those tables, so the gate now reads them through
    `ARM_TABLE_SOURCE` / `SWEEP_AXES_SOURCE` / `NULL_SWEEP_AXIS_SOURCE` rather
    than through `ARM_RUNNER` (which stays the CLI path the proposal's prose
    cites). These tests pin each parse's answer against the table IMPORTED from
    the package, so the next move that leaves a source-path constant behind
    fails here instead of going quiet.
    """

    def test_each_source_path_constant_names_a_file_that_exists(self) -> None:
        for const in ("ARM_TABLE_SOURCE", "SWEEP_AXES_SOURCE", "NULL_SWEEP_AXIS_SOURCE"):
            with self.subTest(constant=const):
                path = REPO_ROOT / getattr(checker, const)
                self.assertTrue(path.is_file(), f"{const} -> {path} does not exist")

    def test_the_arm_census_is_the_imported_arm_table(self) -> None:
        census = checker.runner_arms()
        self.assertEqual(census, [arm.name for arm in si_common.ARMS])
        self.assertTrue(census, "check 31 went silent: the ARMS parse matched nothing")

    def test_the_sweep_box_is_the_imported_axes(self) -> None:
        box = checker.sweep_box()
        self.assertIsNotNone(box, "check 32 went silent: the axis parse matched nothing")
        self.assertEqual(
            box,
            (len(si_sweep.SWEEP_L_MULTIPLIERS), len(si_sweep.SWEEP_RSUBX_OHM)),
        )

    def test_the_null_sweep_ladder_is_the_imported_ladder(self) -> None:
        rungs = checker.null_sweep_ladder()
        self.assertIsNotNone(rungs, "check 34 went silent: the ladder parse matched nothing")
        self.assertEqual(rungs, len(si_null_sweep.NULL_SWEEP_RSUBX_OHM))

    def test_the_prose_path_is_the_cli_entry_point_not_a_table_module(self) -> None:
        """`ARM_RUNNER` is interpolated into the regexes that match the
        proposal's own sentences, so it must keep naming the path a reader can
        run -- repointing it at a campaign module would make the document wrong
        rather than making the gate right."""
        self.assertEqual(
            checker.ARM_RUNNER, "sim/supply-impedance-sensitivity/run_supply_impedance.py"
        )
        self.assertTrue((REPO_ROOT / checker.ARM_RUNNER).is_file())
        for const in ("ARM_TABLE_SOURCE", "SWEEP_AXES_SOURCE", "NULL_SWEEP_AXIS_SOURCE"):
            with self.subTest(constant=const):
                self.assertNotEqual(getattr(checker, const), checker.ARM_RUNNER)


if __name__ == "__main__":
    unittest.main()
