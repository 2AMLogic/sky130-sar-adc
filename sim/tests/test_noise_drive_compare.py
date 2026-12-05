"""PDK-free unit tests for the comparator-noise drive comparison (issue #1213).

The failure class: a noise figure whose LABEL asserts more than its
referral supports, or a balanced-drive comparison whose `.noise` deck
silently fails to excite the second input.

1. The existing comparator-decision noise bench drives 1 V AC into VINP with
   VINN at AC ground, takes the DIFFERENTIAL output `v(dip,din)` and refers it
   through `Vinp` -- already a 1 V differential input -- and every committed
   record then multiplies ngspice's `inoise_total` by `sqrt(2)`.
2. In ngspice, `noise v(dip,din) <insrc>` ignores every independent source's
   `AC` magnitude and excites 1 V ONLY on `<insrc>` with all other independent
   voltage sources shorted to AC ground. Putting `AC 0.5` on `Vinp` and
   `AC -0.5` on `Vinn` while running `noise v(dip,din) Vinp` therefore leaves
   `VINN` unexcited during `.noise` even though `.ac` excites both. The
   balanced variant must couple `VINP` (+0.5) and `VINN` (-0.5) to a single
   differential source `Vdiff` via ideal noiseless VCVS (`Evinp`/`Evinn`) and
   refer through `Vdiff`, and the campaign cross-checks `.noise`'s own
   `onoise_spectrum / inoise_spectrum` ratio against `.ac`'s `mag(v(dip,din))`
   at both band edges at every corner.

These tests pin the decks, the `klt sim` requests, the reduction + referral
guard, the record writer, and the CLI without a PDK, ngspice, or the fleet.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR / "tests"))
sys.path.insert(0, str(SIM_DIR / "comparator-decision"))

import provenance_fixture  # noqa: E402
from comparator_campaigns import noise as cd_noise  # noqa: E402
from comparator_campaigns import noise_drive as m  # noqa: E402
from harness import corners as corners_mod, pdk  # noqa: E402

INFO = pdk.PdkInfo(
    root=Path("/pdk"), variant="sky130A", variant_dir=Path("/pdk/sky130A"),
    ngspice_lib=Path("/pdk/sky130A/libs.tech/combined/sky130.lib.spice"),
    open_pdks_commit_expected="0" * 40, found=True,
)

#: sha256 of the deck `noise._noise_deck()` returned BEFORE the `drive`
#: keyword existed, for the same fixed `PdkInfo` (pinned 2026-12-04 against
#: `ab667e75`). Every committed comparator-noise record's deck is this text
#: up to its own `.lib` line; the keyword must not move a byte of it.
PRE_1213_DECK_SHA256 = {
    ("tt", 27.0, 1.8): "5b1df8eff157b0f1e500b632591a6b41efb9e28ec4240e6b6e4841ba06a98b44",
    ("ss", -40.0, 1.62): "20409d69de5c3b7be24fe654240c1c916204a8c0aba4cd49fbe3b1bafed214d1",
    ("ff", 125.0, 1.98): "18e760cda1d6f4a5a0fab3d4df9373fe59a7fe1570c3b000030bb041788ebbaa",
    ("fs", 27.0, 1.8): "f35a585a9b2f62c3741d43de4c08f249eefd52eea077eddf14576b9e1c379da1",
}

#: The `klt sim` deck body the graded sign-off envelope (record
#: 20261121-010219-75b91e8) was minted from; signoff/ pins the same hash.
GRADED_BODY_SHA256 = "6bfd21b5e2e27c02e903d2a77b9023c862519325b04c6e97f2023a781f22847b"

GAIN = 1.699254
GAIN_FSTOP = 1.647406
INOISE = 4.814330e-4
ONOISE = 8.098448e-4
CIDS = [
    "tt_27c_1.80v", "ss_27c_1.80v", "ff_27c_1.80v", "sf_27c_1.80v", "fs_27c_1.80v",
    "tt_-40c_1.80v", "tt_125c_1.80v", "tt_27c_1.62v", "tt_27c_1.98v",
]


def _deck(corner="tt", temp_c=27.0, supply_v=1.8, **kw):
    return cd_noise._noise_deck(INFO, corner, temp_c, supply_v, **kw)


def _drive_vals(gain_fstart=GAIN, gain_fstop=GAIN_FSTOP, inoise=INOISE, onoise=ONOISE,
                ref_gain_fstart=None, ref_gain_fstop=None,
                op_tail=0.02873874, op_dip=0.3824062, op_din=0.3824062):
    return {
        "ac.gain_fstart": gain_fstart,
        "ac.gain_fstop": gain_fstop,
        "nz.inoise": inoise,
        "nz.onoise": onoise,
        "op.v_tail": op_tail,
        "op.v_dip": op_dip,
        "op.v_din": op_din,
        "op.ref_gain_fstart": gain_fstart if ref_gain_fstart is None else ref_gain_fstart,
        "op.ref_gain_fstop": gain_fstop if ref_gain_fstop is None else ref_gain_fstop,
    }


def _report(values, cids, statuses=None):
    corners = []
    for cid in cids:
        proc, temp, vdd = corners_mod.parse_corner_id(cid)
        corners.append({
            "corner_id": cid, "process": proc, "temperature_c": temp,
            "supply_v": {}, "params": {m.SUPPLY_KEY: vdd},
            "status": (statuses or {}).get(cid, "pass"),
            "measurements": [
                {"name": name, "value": value, "unit": "V", "status": "pass"}
                for name, value in values[cid].items()
            ],
            "diagnostics": [],
        })
    return {"schema_version": 3, "status": "pass", "corner_count": len(cids),
            "corners": corners}


def _compared(se_kw=None, bal_kw=None):
    se_vals = {cid: _drive_vals(**(se_kw or {})) for cid in CIDS}
    bal_vals = {cid: _drive_vals(**(bal_kw or {})) for cid in CIDS}
    se_res, _ = m.read_report(_report(se_vals, CIDS))
    bal_res, _ = m.read_report(_report(bal_vals, CIDS))
    return m.compare(se_res, bal_res, CIDS)


class TestDeckDrives(unittest.TestCase):
    def test_default_deck_is_byte_identical_to_the_pre_1213_deck(self):
        for (corner, temp_c, supply_v), sha in PRE_1213_DECK_SHA256.items():
            with self.subTest(corner=corner, temp_c=temp_c, supply_v=supply_v):
                deck = _deck(corner, temp_c, supply_v)
                self.assertEqual(hashlib.sha256(deck.encode()).hexdigest(), sha)
                self.assertEqual(
                    _deck(corner, temp_c, supply_v, drive=cd_noise.DRIVE_SINGLE_ENDED),
                    deck,
                )

    def test_balanced_drive_couples_half_and_minus_half_through_vdiff(self):
        """ngspice's `.noise v(dip,din) <insrc>` excites ONLY `<insrc>` and
        shorts all other independent voltage sources, so a balanced `.noise`
        deck must drive VINP (+0.5) and VINN (-0.5) from one `Vdiff` via ideal
        noiseless VCVS rather than two independent `Vinp`/`Vinn` sources."""
        se = _deck().splitlines()
        bal = _deck(corner="ss", temp_c=-40.0, supply_v=1.62,
                    drive=cd_noise.DRIVE_BALANCED).splitlines()
        self.assertIn("[drive=balanced", bal[0])
        self.assertIn("Vcm VCM 0 dc 0.81", bal)
        self.assertIn("Vdiff VDIFF 0 dc 0 AC 1", bal)
        self.assertIn("Evinp VINP VCM VDIFF 0 0.5", bal)
        self.assertIn("Evinn VINN VCM VDIFF 0 -0.5", bal)
        self.assertFalse(any(ln.startswith("Vinp ") for ln in bal))
        self.assertFalse(any(ln.startswith("Vinn ") for ln in bal))
        noise_line = next(ln for ln in bal if ln.startswith("noise "))
        self.assertEqual(noise_line, "noise v(dip,din) Vdiff dec 20 1000 1e+09 20")
        for device in (ln for ln in se if ln.startswith("XM_")):
            self.assertIn(device, bal)

    def test_unknown_drive_is_refused(self):
        with self.assertRaises(ValueError):
            _deck(drive="differential-ish")

    def test_run_noise_threads_the_drive_into_the_deck(self):
        seen = {}

        def fake_run(deck_text, scratch_dir, log_name):
            seen["deck"] = deck_text
            return ("v(tail) = 2.873874e-02\nv(dip) = 3.824062e-01\nv(din) = 3.824062e-01\n"
                    "inoise_total = 4.814330e-04\nonoise_total = 8.098448e-04\n")

        with mock.patch.object(cd_noise.pdk, "resolve_or_raise", return_value=INFO), \
                mock.patch.object(cd_noise, "_run", fake_run):
            result = cd_noise.run_noise(drive=cd_noise.DRIVE_BALANCED, quiet=True)
        self.assertIn("Evinp VINP VCM VDIFF 0 0.5", seen["deck"])
        self.assertIn("noise v(dip,din) Vdiff ", seen["deck"])
        self.assertAlmostEqual(result.single_ended_rms_v, INOISE, places=12)


class TestKltBodyParity(unittest.TestCase):
    def test_committed_single_ended_body_is_untouched(self):
        """The comparison must leave `tb_body.spice` byte-identical to the
        sign-off envelope's input hash."""
        self.assertEqual(hashlib.sha256(m.KLT_BODY.read_bytes()).hexdigest(),
                         GRADED_BODY_SHA256)

    def test_balanced_body_shares_bias_and_devices_and_couples_inputs_to_vdiff(self):
        se_lines = [ln.strip() for ln in m.KLT_BODY.read_text().splitlines()
                    if ln.strip() and not ln.strip().startswith("*")]
        bal_lines = [ln.strip() for ln in m.KLT_BODY_BALANCED.read_text().splitlines()
                     if ln.strip() and not ln.strip().startswith("*")]
        se_xm = [" ".join(ln.split()) for ln in se_lines if ln.startswith("XM_")]
        bal_xm = [" ".join(ln.split()) for ln in bal_lines if ln.startswith("XM_")]
        self.assertEqual(se_xm, bal_xm)
        self.assertEqual(len(bal_xm), 5)
        joined = "\n".join(" ".join(ln.split()) for ln in bal_lines)
        for expected in (
            ".param vdd_val = 1.8",
            "Vdd VDD 0 dc {vdd_val}",
            "Vclkfix CLK 0 dc {vdd_val}",
            "Vcm VCM 0 dc {vdd_val/2}",
            "Vdiff VDIFF 0 dc 0 AC 1",
            "Evinp VINP VCM VDIFF 0 0.5",
            "Evinn VINN VCM VDIFF 0 -0.5",
        ):
            self.assertIn(expected, joined)


class TestRequest(unittest.TestCase):
    def setUp(self):
        self.graded = json.loads((m.KLT_DIR / "request.json").read_text())
        self.req_se = m.build_request(cd_noise.DRIVE_SINGLE_ENDED, m.corner_ids())
        self.req_bal = m.build_request(cd_noise.DRIVE_BALANCED, m.corner_ids())

    def test_each_drive_runs_ac_noise_and_op_referral_check(self):
        for drive, req, src in (
            (cd_noise.DRIVE_SINGLE_ENDED, self.req_se, "Vinp"),
            (cd_noise.DRIVE_BALANCED, self.req_bal, "Vdiff"),
        ):
            with self.subTest(drive=drive):
                steps = req["analysis_steps"]
                self.assertEqual([s["name"] for s in steps], ["ac", "nz", "op"])
                self.assertEqual([s["analysis"]["kind"] for s in steps], ["ac", "noise", "op"])
                nz_args = steps[1]["analysis"]["args"].split()
                want = self.graded["analysis"]["args"].split()
                self.assertEqual(nz_args[0], want[0])
                self.assertEqual(nz_args[1], src)
                self.assertEqual((nz_args[2], int(nz_args[3])), (want[2], int(want[3])))
                self.assertEqual((float(nz_args[4]), float(nz_args[5]), int(nz_args[6])),
                                 (float(want[4]), float(want[5]), int(want[6])))
                ac_args = steps[0]["analysis"]["args"].split()
                self.assertEqual(ac_args[:2], ["dec", "20"])
                self.assertEqual((float(ac_args[2]), float(ac_args[3])),
                                 (cd_noise.NOISE_FSTART_HZ, cd_noise.NOISE_FSTOP_HZ))

    def test_request_runs_the_graded_request_grid(self):
        graded = self.graded["corners"]
        self.assertEqual(set(self.req_bal["corners"]), {"process", "params", "temperature_c"})
        self.assertEqual(sorted(self.req_bal["corners"]["process"]), sorted(graded["process"]))
        self.assertEqual(sorted(self.req_bal["corners"]["temperature_c"]),
                         sorted(graded["temperature_c"]))
        self.assertEqual(self.req_bal["corners"]["params"], graded["params"])

        def points(corners, excludes):
            ran = {(p, t, v) for p in corners["process"]
                   for t in corners["temperature_c"]
                   for v in corners["params"][m.SUPPLY_KEY]}
            for ex in excludes:
                for pt in list(ran):
                    if (("process" not in ex or pt[0] == ex["process"])
                            and ("temperature_c" not in ex or pt[1] == ex["temperature_c"])
                            and ("params" not in ex or pt[2] == ex["params"][m.SUPPLY_KEY])):
                        ran.discard(pt)
            return ran

        ran_mine = points(self.req_bal["corners"], self.req_bal["exclude"])
        self.assertEqual(ran_mine, points(graded, self.graded["exclude"]))
        self.assertEqual(
            sorted(ran_mine),
            sorted(corners_mod.ratified_oat_grid(
                cd_noise.VDD, cd_noise.SUPPLY_TOLERANCE, cd_noise.PROCESS_CORNERS,
                cd_noise.TEMPS_C)),
        )
        self.assertEqual(m.corner_ids(), CIDS)

    def test_a_single_corner_probe_request_has_nothing_to_exclude(self):
        req = m.build_request(cd_noise.DRIVE_BALANCED, CIDS[:1], backend="local")
        self.assertEqual(req["corners"], {"process": ["tt"], "temperature_c": [27.0],
                                          "params": {"vdd_val": [1.8]}})
        self.assertNotIn("exclude", req)
        self.assertEqual(req["backend"], "local")

    def test_request_keeps_the_graded_solver_settings_and_grades_nothing(self):
        for req in (self.req_se, self.req_bal):
            self.assertEqual(req["options"]["ngspice_init"],
                             self.graded["options"]["ngspice_init"])
            self.assertIn("option sparse", req["options"]["ngspice_init"])
            self.assertTrue(req["options"]["keep_artifacts"])
            self.assertNotIn("measurements", req)
            self.assertNotIn("analysis", req)
            self.assertNotIn("backend", req)
            for step in req["analysis_steps"]:
                for meas in step["measurements"]:
                    self.assertNotIn("limits", meas)
                    self.assertNotIn("spec_row", meas)


class TestCompare(unittest.TestCase):
    def test_equal_drives_are_replaced(self):
        comparison = _compared()
        summary = m.summarize(comparison)
        rec = m.reconciliation(comparison, summary)
        self.assertEqual(rec["verdict"], "replaced")
        self.assertEqual(summary["complete"], len(CIDS))
        self.assertEqual(summary["max_gain_delta_rel"], 0.0)
        self.assertEqual(summary["max_inoise_delta_rel"], 0.0)
        self.assertEqual(summary["max_ref_gain_err_rel"], 0.0)
        self.assertIn("replaced", rec["headline"].lower())
        self.assertTrue(any("sqrt(2)" in sentence for sentence in rec["sentences"]))

    def test_a_one_sided_figure_would_keep_the_factor(self):
        """The branch that would have vindicated the committed conversion:
        the balanced drive measuring sqrt(2) x the single-ended figure."""
        comparison = _compared(se_kw={"inoise": INOISE / 2 ** 0.5})
        rec = m.reconciliation(comparison, m.summarize(comparison))
        self.assertEqual(rec["verdict"], "stays_valid")

    def test_anything_else_changes(self):
        for se_kw, bal_kw in (
            ({}, {"inoise": INOISE * 1.2}),
            ({}, {"inoise": INOISE * 0.5}),
            ({"inoise": INOISE / 2 ** 0.5}, {"inoise": INOISE * 1.2}),
        ):
            with self.subTest(se_kw=se_kw, bal_kw=bal_kw):
                comparison = _compared(se_kw=se_kw, bal_kw=bal_kw)
                rec = m.reconciliation(comparison, m.summarize(comparison))
                self.assertEqual(rec["verdict"], "changes")

    def test_a_referral_gain_mismatch_is_inconclusive(self):
        """Negative control for the ngspice single-source referral caveat: if
        `.noise`'s `onoise_spectrum / inoise_spectrum` disagrees with `.ac`'s
        `mag(v(dip,din))` (as happens when two independent AC sources are used
        on an asymmetric path), `reconciliation()` refuses a verdict."""
        comparison = _compared(bal_kw={"ref_gain_fstart": 1.287308, "gain_fstart": 1.469300})
        summary = m.summarize(comparison)
        rec = m.reconciliation(comparison, summary)
        self.assertEqual(rec["verdict"], "inconclusive")
        self.assertGreater(summary["max_ref_gain_err_rel"], 0.1)

    def test_an_incomplete_corner_is_inconclusive_and_never_rendered_as_zero(self):
        se_vals = {cid: _drive_vals() for cid in CIDS}
        bal_vals = {cid: _drive_vals() for cid in CIDS}
        del bal_vals["tt_125c_1.80v"]["nz.inoise"]
        se_vals["ss_27c_1.80v"]["nz.inoise"] = None
        se_res, _ = m.read_report(_report(se_vals, CIDS, {"ff_27c_1.80v": "error"}))
        bal_res, _ = m.read_report(_report(bal_vals, CIDS))
        comparison = m.compare(se_res, bal_res, CIDS)
        self.assertFalse(comparison["tt_125c_1.80v"].complete)
        self.assertIsNone(comparison["tt_125c_1.80v"].inoise_bal)
        self.assertFalse(comparison["ss_27c_1.80v"].complete)
        self.assertFalse(comparison["ff_27c_1.80v"].complete)
        summary = m.summarize(comparison)
        self.assertEqual(summary["complete"], len(CIDS) - 3)
        self.assertEqual(m.reconciliation(comparison, summary)["verdict"], "inconclusive")
        text = "\n".join(m.comparison_rows(comparison, CIDS))
        for bad in ("| 0.0000 |", "| 0 |", "| nan |", "| None |"):
            self.assertNotIn(bad, text)

    def test_hand_referral_and_margins_are_computed_for_both_drives(self):
        base, stretch = cd_noise.NOISE_BUDGET_BASELINE_V, cd_noise.NOISE_BUDGET_STRETCH_V
        comparison = _compared()
        row = comparison["tt_27c_1.80v"]
        self.assertAlmostEqual(row.hand_referral_se, ONOISE / GAIN, places=15)
        self.assertAlmostEqual(row.hand_referral_bal, ONOISE / GAIN, places=15)
        self.assertAlmostEqual(row.legacy_se, INOISE * 2 ** 0.5, places=15)
        summary = m.summarize(comparison)
        self.assertTrue(INOISE < stretch < INOISE * 2 ** 0.5 < base)
        self.assertEqual(summary["meets_baseline"], len(CIDS))
        self.assertEqual(summary["meets_stretch"], len(CIDS))
        self.assertEqual(summary["legacy_meets_baseline"], len(CIDS))
        self.assertEqual(summary["legacy_meets_stretch"], 0)


class TestRecordWriter(unittest.TestCase):
    def _write(self, supersedes="", se_kw=None, bal_kw=None):
        se_vals = {cid: _drive_vals(**(se_kw or {})) for cid in CIDS}
        bal_vals = {cid: _drive_vals(**(bal_kw or {})) for cid in CIDS}
        rep_se = _report(se_vals, CIDS)
        rep_bal = _report(bal_vals, CIDS)
        se_res, info_se = m.read_report(rep_se)
        bal_res, info_bal = m.read_report(rep_bal)
        comparison = m.compare(se_res, bal_res, CIDS)
        data = {
            "runs": {
                cd_noise.DRIVE_SINGLE_ENDED: info_se,
                cd_noise.DRIVE_BALANCED: info_bal,
            },
            "reports": {
                cd_noise.DRIVE_SINGLE_ENDED: rep_se,
                cd_noise.DRIVE_BALANCED: rep_bal,
            },
            "requests": {
                cd_noise.DRIVE_SINGLE_ENDED: {"netlist": "tb_body.spice"},
                cd_noise.DRIVE_BALANCED: {"netlist": "tb_body_balanced.spice"},
            },
        }
        with tempfile.TemporaryDirectory() as td, \
                provenance_fixture.fake_provenance(m, Path(td)), \
                mock.patch.object(m.klt_sim, "client_version", return_value="klt 0.0.0"):
            path = m.write_noise_drive_evidence(
                comparison, data, supersedes=supersedes, workdir=Path(td) / "work",
            )
            files = sorted(
                p.relative_to(td).as_posix()
                for p in Path(td).rglob("*")
                if p.is_file()
            )
            return path.read_text(), files

    def test_record_carries_the_side_by_side_tables_and_the_verdict(self):
        text, files = self._write()
        self.assertEqual(text.splitlines()[0], "# Record REC")
        self.assertIn("- **Claim**:", text)
        self.assertIn("- **Netlist provenance**:", text)
        self.assertIn("- **Corner matrix run**:", text)
        self.assertIn(f"({len(CIDS)} points, one-at-a-time per sim/README.md)", text)
        self.assertIn("## Differential gain and raw `inoise_total`, per drive", text)
        self.assertIn("## Referral checks and the `sqrt(2)` reconciliation", text)
        for cid in CIDS:
            self.assertIn(f"| `{cid}` |", text)
        self.assertIn("0.4814", text)          # inoise_total in mV rms
        self.assertIn("0.6808", text)          # ... times sqrt(2)
        self.assertIn("1.6993", text)          # gain in V/V
        self.assertIn("**Verdict**: replaced", text)
        self.assertIn("- **Supersedes**: (none)", text)
        self.assertIn("Written by `sim/comparator-decision/run.py noise-drive`", text)
        self.assertIn("klt 0.0.0", text)
        self.assertIn("klt-sim/REC/single-ended/report.json", files)
        self.assertIn("klt-sim/REC/single-ended/request.json", files)
        self.assertIn("klt-sim/REC/balanced/report.json", files)
        self.assertIn("klt-sim/REC/balanced/request.json", files)
        self.assertIn("netlist-snapshots/REC.spice", files)
        for bad in ("| nan |", "| None |"):
            self.assertNotIn(bad, text)

    def test_record_carries_the_band_limit_null_statistic_and_both_deck_hashes(self):
        # Append-only evidence must carry the caveats itself, not point at a
        # mutable decision record (EE-key / Judge findings on #1219).
        text, _ = self._write()
        self.assertIn("Null statistic, not the basis of the verdict", text)
        self.assertIn("Band-limit caveat", text)
        self.assertIn("NOT evidence of convergence", text)
        self.assertNotIn("rolls off slightly", text)
        for drive, body in m.DRIVE_BODIES.items():
            digest = hashlib.sha256(body.read_bytes()).hexdigest()
            self.assertIn(f"`{drive}`: `{body.name}` sha256 `{digest}`", text)

    def test_band_limit_estimate_is_one_signed_and_names_the_baseline_consequence(self):
        # GAIN 1.699254 -> GAIN_FSTOP 1.647406: single pole near 3.5 GHz, so
        # a 1 GHz edge truncates the passband and the estimate exceeds the
        # band-limited figure (never falls below it).
        comparison = _compared()
        est = m.band_limit_estimate(comparison)
        self.assertIsNotNone(est)
        row = comparison[CIDS[0]]
        self.assertGreater(est["extrap_min_v"], row.hand_referral_bal)
        self.assertGreater(est["f_p_min_hz"], m.NOISE_FSTOP_HZ)
        text, _ = self._write()
        self.assertIn("one-signed", text)
        self.assertIn(f"above the ratified `<= {m.NOISE_BUDGET_BASELINE_V * 1e3:.4f} mV rms` baseline at", text)

    def test_band_limit_estimate_is_withheld_without_a_rolling_off_gain(self):
        flat = _compared(se_kw={"gain_fstop": GAIN}, bal_kw={"gain_fstop": GAIN})
        self.assertIsNone(m.band_limit_estimate(flat))

    def test_verdict_text_follows_the_numbers(self):
        text, _ = self._write(se_kw={"inoise": INOISE / 2 ** 0.5})
        self.assertIn("**Verdict**: stays_valid", text)
        text, _ = self._write(bal_kw={"inoise": INOISE * 1.2})
        self.assertIn("**Verdict**: changes", text)
        text, _ = self._write(bal_kw={"ref_gain_fstart": 1.287308, "gain_fstart": 1.469300})
        self.assertIn("**Verdict**: inconclusive", text)

    def test_supersedes_is_threaded_into_the_footer(self):
        text, _ = self._write(supersedes="20000101-000000-abcdef0")
        self.assertIn("- **Supersedes**: 20000101-000000-abcdef0", text)

    def test_corner_artifacts_keep_decks_and_drop_logs_and_rawfiles(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out" / "tt_27c_1.80v"
            out.mkdir(parents=True)
            (out / "corner.cir").write_text("* deck\n")
            (out / "corner.json").write_text("{}\n")
            (out / ".spiceinit").write_text("option sparse\n")
            (out / "ngspice.log").write_text("log\n")
            (out / "waveform.raw").write_text("raw\n")
            (Path(td) / "out" / "batch-receipt.json").write_text("{}\n")
            dest = Path(td) / "dest"
            kept = m.collect_corner_artifacts(Path(td) / "out", dest)
            self.assertEqual(kept, [
                "batch-receipt.json", "tt_27c_1.80v/.spiceinit",
                "tt_27c_1.80v/corner.cir", "tt_27c_1.80v/corner.json",
            ])
            self.assertEqual(
                (dest / "tt_27c_1.80v" / "corner.cir").read_text(), "* deck\n")
            self.assertFalse((dest / "tt_27c_1.80v" / "ngspice.log").exists())
            self.assertFalse((dest / "tt_27c_1.80v" / "waveform.raw").exists())
            self.assertEqual(m.collect_corner_artifacts(Path(td) / "missing", dest), [])


class TestCli(unittest.TestCase):
    def test_run_py_advertises_noise_drive(self):
        proc = subprocess.run(
            [sys.executable, str(SIM_DIR / "comparator-decision" / "run.py"), "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("noise-drive", proc.stdout)
        for flag in ("--drive", "--probe", "--dry-run", "--backend", "--wait-for-capacity"):
            self.assertIn(flag, proc.stdout)


if __name__ == "__main__":
    unittest.main()
