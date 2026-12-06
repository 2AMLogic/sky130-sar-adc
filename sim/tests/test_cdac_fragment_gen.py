"""Unit test for sim/cdac-array-transfer/gen_fragment.py -- pure text
generation, no ngspice/PDK required (mirrors sim/tests/test_harness.py's
PDK-free unit-test convention; see sim/selftest.sh stage 1/4).

This is the load-bearing check for issue #29's CDAC Monte Carlo campaign
(sim/cdac-array-transfer/run_mc.py): the generator MUST reproduce #53's
hand-authored testbench/tb_cdac_array_transfer.spice byte-for-byte for that
fragment's own 5 codes before it is trusted to generate the larger code set
run_mc.py actually simulates -- a generator bug here would silently corrupt
every downstream Monte Carlo draw."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SIM_DIR = Path(__file__).resolve().parent.parent
CDAC_DIR = SIM_DIR / "cdac-array-transfer"
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(CDAC_DIR))

from gen_fragment import gen_fragment, SLOT_NS  # noqa: E402


class TestGenFragmentMatchesHandAuthored(unittest.TestCase):
    def test_matches_tb_cdac_array_transfer_spice_byte_for_byte(self):
        reference_path = CDAC_DIR / "testbench" / "tb_cdac_array_transfer.spice"
        reference = reference_path.read_text()
        generated = gen_fragment([0, 128, 256, 384, 511])
        self.assertEqual(
            generated, reference,
            "gen_fragment() diverged from the hand-authored #53 fragment for its "
            "own 5 codes -- fix the generator before trusting it for any other "
            "code list (see this module's docstring)",
        )


class TestGenFragmentStructural(unittest.TestCase):
    def test_every_cap_instance_passes_the_cards_mult_parameter(self):
        """Issue #1118 Step 0: the card inside the `.lib tt_mm` closure
        (combined/continuous/models_capacitors.spice) declares `mult` and
        NOT `mf`; an `MF=` token is undeclared there and leaves every bit at
        single-unit fractional mismatch. The generator must pass `mult=` on
        every cap instance and never a bare `MF=` (Step 0 record
        20261130-221608-fe40fcad: sigma_abs ~ wt^1.000 with MF=, ~ wt^0.506
        with mult=)."""
        from gen_fragment import gen_fragment as gf

        text = gf([0, 1, 255, 256, 511])
        cap_lines = [ln for ln in text.splitlines() if "cap_mim_m3_1" in ln]
        self.assertEqual(len(cap_lines), 5 * 2 * 10)  # 9 bits + 1 termination, per side
        for ln in cap_lines:
            toks = ln.split()
            self.assertTrue(any(t.startswith("mult=") for t in toks), f"cap instance without mult= : {ln!r}")
            self.assertFalse(any(t.startswith("MF=") for t in toks), f"bare MF= on cap instance: {ln!r}")

    def test_square_root_scaling_gives_half_for_both_exponent_estimates(self):
        import probe_bit_weight_scaling as probe

        nominal = {i: float(i.wt) for i in probe.instances(2)}
        values = {i: v + (1 if i.replica % 2 else -1) * i.wt ** 0.5 / 100 for i, v in nominal.items()}
        runs = [probe.Run(probe.MISMATCH_CORNER, 1, label, "", "", values) for label in ("mm_seed1", "mm_seed1_repeat")]
        runs.append(probe.Run(probe.PLAIN_CORNER, 1, "plain_seed1", "", "", nominal))
        for fit in probe.analyze(runs, 2).fits.values():
            self.assertAlmostEqual(fit["log2_sigma_ratio_256_1"], 4.0)
            self.assertAlmostEqual(fit["alpha_two_point"], 0.5)
            self.assertAlmostEqual(fit["alpha_fit"], 0.5)

    def test_probe_distinguishes_shared_per_parse_draws_from_independent_draws(self):
        import random
        from types import SimpleNamespace
        import probe_bit_weight_scaling as probe

        replicas = 4
        seeds = [1, 2, 3, 4]
        insts = probe.instances(replicas)
        c_u = 8.405e-15
        nominal = {i: i.wt * c_u for i in insts}
        card = {"sw_cap_mim_ca": 2e-15, "sw_cap_mim_dw": 1.5e-7, "sw_mm_cmim": 4.7e-3}

        def make_runs(shared: bool) -> list:
            rng = random.Random(20261206)
            seed_devs = [-0.003, -0.001, 0.001, 0.003]
            mm_runs = []
            for seed, sdev in zip(seeds, seed_devs):
                vals = {}
                for i in insts:
                    dev = sdev if shared else rng.gauss(0.0, 0.0023)
                    scale = (1.0 / (i.wt ** 0.5)) if i.form in ("deck", "mult") else 1.0
                    vals[i] = nominal[i] * (1.0 + dev * scale)
                mm_runs.append(probe.Run(probe.MISMATCH_CORNER, seed, f"mm_seed{seed}", "* deck", "", vals))
            runs = list(mm_runs)
            runs.append(probe.Run(probe.MISMATCH_CORNER, seeds[0], f"mm_seed{seeds[0]}_repeat", "* deck", "", dict(mm_runs[0].values)))
            for seed in seeds[:2]:
                runs.append(probe.Run(probe.PLAIN_CORNER, seed, f"plain_seed{seed}", "* plain", "", dict(nominal)))
            return runs

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            vroot = root / "pdk"
            model_file = vroot / "models_capacitors.spice"
            model_file.parent.mkdir(parents=True)
            info = SimpleNamespace(variant_dir=vroot)
            card_defs = [(model_file, 101, ".subckt sky130_fd_pr__cap_mim_m3_1 c0 c1 mult=1")]

            with (patch.object(probe, "EXPERIMENT_DIR", root),
                  patch.object(probe.evidence, "new_record_id", side_effect=["shared-run", "indep-run"])):
                shared_runs = make_runs(shared=True)
                an_shared = probe.analyze(shared_runs, replicas)
                self.assertAlmostEqual(an_shared.fits["deck"]["alpha_fit"], 0.5, places=6)
                self.assertAlmostEqual(an_shared.fits["mult"]["alpha_fit"], 0.5, places=6)
                self.assertAlmostEqual(an_shared.fits["mf"]["alpha_fit"], 1.0, places=6)
                self.assertFalse(an_shared.independence["within_seed_positive"])
                self.assertFalse(an_shared.independence["uncorrelated_deck_vs_mult"])
                self.assertFalse(an_shared.independence["pass"])
                self.assertFalse(an_shared.overall_pass)
                md_shared = probe.write_record(
                    shared_runs, "", "", an_shared, card_defs, card, info, replicas, seeds, "", ""
                ).read_text()
                self.assertIn("per-instance independence FAIL", md_shared)
                self.assertIn("Per-instance draw independence NOT confirmed", md_shared)
                self.assertIn("independence NOT confirmed", md_shared)
                self.assertNotIn("never 0", md_shared)
                self.assertNotIn("consistent with independent draws", md_shared)
                self.assertNotIn("two independent populations", md_shared)

                indep_runs = make_runs(shared=False)
                an_indep = probe.analyze(indep_runs, replicas)
                self.assertTrue(an_indep.independence["within_seed_positive"])
                self.assertTrue(an_indep.independence["uncorrelated_deck_vs_mult"])
                self.assertTrue(an_indep.independence["pass"])
                self.assertTrue(an_indep.overall_pass)
                md_indep = probe.write_record(
                    indep_runs, "", "", an_indep, card_defs, card, info, replicas, seeds, "", ""
                ).read_text()
                self.assertIn("per-instance independence PASS", md_indep)
                self.assertIn("Draws are per instance, not per parse", md_indep)
                self.assertIn("two independent populations", md_indep)
                self.assertIn("never 0", md_indep)
                self.assertIn("consistent with independent draws", md_indep)

    def test_weight_parameter_matches_the_installed_mismatch_corner(self):
        import probe_bit_weight_scaling as probe

        info = probe.pdk.resolve()
        if not info.found:
            self.skipTest("sky130A model library unavailable")
        probe.audit_weight_parameter(probe.lib_closure_defines(info, probe.MISMATCH_CORNER))

    def test_rejects_a_changed_card_signature(self):
        import probe_bit_weight_scaling as probe

        for params in ("mf=1", "multiplicity=1", "mult=1 mf=1"):
            with self.subTest(params=params), self.assertRaises(ValueError):
                probe.audit_weight_parameter([(Path("model.spice"), 1, f".subckt cap a b {params}")])

    def test_every_code_emits_both_sides_and_all_nodes_referenced(self):
        from gen_fragment import gen_fragment as gf

        codes = [0, 1, 2, 3, 511]
        text = gf(codes)
        for code in codes:
            self.assertIn(f"top_{code}p", text)
            self.assertIn(f"top_{code}n", text)
            # every code contributes exactly 9 cap instances per side
            self.assertEqual(text.count(f"Xc_{code}p"), 9)
            self.assertEqual(text.count(f"Xc_{code}n"), 9)

    def test_side_p_and_side_n_are_bitwise_complementary(self):
        """Side P is driven directly by `code`; side N by its 9-bit
        complement `511-code` -- verify no Vsel source exists for a bit
        position whose side_code bit is 0, and one DOES exist where it is
        1, for a spot-checked code (matches #53's own documented pattern)."""
        from gen_fragment import gen_fragment as gf

        code = 100  # bits lsb-first: 100 = 0b001100100
        text = gf([code])
        side_code_p = code
        side_code_n = 511 - code
        for i in range(9):
            bit_p = (side_code_p >> i) & 1
            bit_n = (side_code_n >> i) & 1
            self.assertEqual(f"Vsel_{code}p{i} " in text, bool(bit_p))
            self.assertEqual(f"Vsel_{code}n{i} " in text, bool(bit_n))


class TestSequentialSingleArray(unittest.TestCase):
    """Issue #1118 review: one physical P/N array per Monte Carlo draw."""

    CODES = [0, 1, 2, 3, 4, 100, 510, 511]

    def test_each_physical_cap_is_instantiated_exactly_once(self):
        from gen_fragment import gen_sequential_fragment

        text = gen_sequential_fragment(self.CODES)
        caps = [ln.split()[0] for ln in text.splitlines() if ln.startswith(("Xc_", "Xterm_"))]
        self.assertEqual(len(caps), 20)  # (9 bits + 1 termination) x 2 sides, independent of the code count
        self.assertEqual(len(set(caps)), 20)
        self.assertEqual(set(caps), {f"Xc_{s}{i}" for s in "pn" for i in range(9)} | {"Xterm_p", "Xterm_n"})

    def test_every_code_is_measured_inside_its_own_slot_in_order(self):
        import gen_fragment as g

        times = [g.slot_measure_time_ns(k) for k in range(len(self.CODES))]
        self.assertEqual(times, sorted(times))
        for k, t in enumerate(times):
            self.assertTrue(k * g.SLOT_NS < t < (k + 1) * g.SLOT_NS)
        self.assertGreater(g.sequential_stop_time_ns(len(self.CODES)), times[-1])

    def test_pwl_times_strictly_increase_and_drive_matches_the_side_code(self):
        import re
        from gen_fragment import SLOT_NS, gen_sequential_fragment

        text = gen_sequential_fragment(self.CODES)
        waveforms = {}
        for line in text.splitlines():
            if line.startswith(("Vsel_", "Vctrl_reset")):
                points = re.findall(r"([0-9.]+)n (0|\{vdd_val\})", line)
                times = [float(t) for t, _ in points]
                self.assertEqual(times, sorted(set(times)), line[:40])
                waveforms[line.split()[0]] = {float(t): v for t, v in points}

        hi = "{vdd_val}"
        reset = waveforms["Vctrl_reset"]
        for k, code in enumerate(self.CODES):
            t0 = k * SLOT_NS
            # Reset must be open throughout selection, sampling and restoration.
            self.assertEqual(reset[t0 + 1.1], "0")
            self.assertEqual(reset[t0 + 508.0], "0")
            self.assertEqual(reset[t0 + 509.0], hi)
            for side, side_code in (("p", code), ("n", 511 - code)):
                for i in range(9):
                    sel = waveforms[f"Vsel_{side}{i}"]
                    level = "0" if (side_code >> i) & 1 else hi
                    self.assertEqual(sel[t0 + 3.9], hi)
                    self.assertEqual(sel[t0 + 4.1], level)
                    self.assertEqual(sel[t0 + 505.0], level)
                    self.assertEqual(sel[t0 + 506.0], hi)


class TestRunTransferStructuralSizing(unittest.TestCase):
    def test_hand_authored_fragment_parses_to_the_ratified_512_units_per_side(self):
        import run_transfer

        ok, problems = run_transfer.check_structural_sizing()
        self.assertTrue(ok, f"check_structural_sizing failed on the committed fragment: {problems}")

    def test_rejects_incorrect_weights_at_their_bit_positions(self):
        import run_transfer

        fragment = run_transfer.FRAGMENT.read_text()
        pairs = {"mult=128 m=128": "mult=256 m=256", "mult=256 m=256": "mult=128 m=128"}
        swapped = re.sub(r"mult=128 m=128|mult=256 m=256", lambda m: pairs[m[0]], fragment)
        cases = [
            (fragment.replace("mult=256 m=256", "mult=256 m=1"), "xc_0p8: expected m=256"),
            (swapped, "xc_0p7: expected mult=128"),
            (re.sub(r"(Xterm_0p .* mult=1) m=1", r"\1 m=2", fragment), "xterm_0p: expected m=1"),
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fragment.spice"
            for changed, problem in cases:
                with self.subTest(problem=problem), patch.object(run_transfer, "FRAGMENT", path):
                    path.write_text(changed)
                    ok, problems = run_transfer.check_structural_sizing()
                    self.assertFalse(ok)
                    self.assertTrue(any(problem in message for message in problems), problems)


if __name__ == "__main__":
    unittest.main()
