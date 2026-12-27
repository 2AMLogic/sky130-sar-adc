#!/usr/bin/env python3
"""Digital-partition characterization campaign (issue #619, T1 item 8
digital): maximum functioning clock bracket, rail power / energy per
conversion, and routed area, across the ratified nine-point OAT corner set.

    source sim/env.sh
    python3 sim/digital-partition/run_digital_partition.py --plan
    python3 sim/digital-partition/run_digital_partition.py --record

The partition is the walking-one ring sequencer + 10-bit register
(`design/sar_sequencer.sch`) PLUS the 33 top-level `sky130_fd_sc_hd` glue
instances `design/sar_adc_top.sch` adds directly (DR-008 readout recode and
CDAC drive, DR-009 balance/half-LSB enable) -- the exact partition
`signoff/block-manifest.json` calls digital. The netlist is taken verbatim
from the committed `design/sar_adc_top.spice`, so no schematic is re-netlisted
and the deck cannot drift from the design the rest of the repo verifies. That
file is read once at campaign start: every deck and both netlist pins come
from the one read (issue #1350).

EVERY SIMULATION UNIT GOES THROUGH `klt sim` (this script never invokes
ngspice itself, and never loops it). The frequency search is adaptive per
corner but quantised to one shared grid, so each round submits ONE request per
distinct grid frequency covering every corner that wants it (at most nine
corners per job); the controller runs here, the simulations run on the
backend (default: `$KLT_SIM_BACKEND`, i.e. the Spot batch fleet on a dispatch
worker). A failed submit stops the campaign and is reported; it is never
retried on `local`. `--backend local` is accepted only with `--probe`, a
single-corner debug unit.

Declared limitations travel with every result (see digital_char.py's module
docstring and the record's Assumptions section): schematic-level only, no
extracted parasitics; loads and COMP_OUT arrival are experiment assumptions;
the bracket is a digital-partition bound, not the ADC sample rate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM_DIR = HERE.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(HERE))

import digital_area  # noqa: E402
import digital_char as dc  # noqa: E402
from harness import corners as corners_mod, evidence, klt_sim, pdk  # noqa: E402

EXPERIMENT_DIR = HERE
REPO_ROOT = evidence.REPO_ROOT
TOP_NETLIST = REPO_ROOT / "design" / "sar_adc_top.spice"
CAMPAIGN_FILE = "campaign.json"


#: The submit path itself is `harness.klt_sim` (issue #865), shared with
#: every other batch campaign; this module keeps only what is specific to
#: this campaign (the per-(frequency, corner set) probe cache and the deck).
SubmitError = klt_sim.SubmitError


def ratified_corner_ids() -> list[str]:
    return [cid for _p, _t, _v, cid in corners_mod.sweep(
        1.8, corners_mod.RATIFIED_SUPPLY_TOLERANCE, corners_mod.RATIFIED_PROCESS_CORNERS,
        corners_mod.RATIFIED_TEMPS_C, announce=False)]


#: Bounded client-side retry on a fleet capacity refusal, ON TOP OF the
#: `--wait-for-capacity` every non-`local` submit now carries: `klt sim` does
#: not wait a refusal out itself in every pairing of client and runner, and
#: this campaign's probes are individually cheap but numerous (one submit per
#: grid frequency per round), so a refused probe must wait rather than stop
#: the search. The refusal means "no capacity right now", not "the design
#: failed"; any other submit error stops the campaign.
CAPACITY_RETRIES = 40
RETRY_WAIT_S = 120.0


def make_submitter(workdir: Path, dut: dict, backend: str, runner=klt_sim.default_runner,
                   timeout_s: float = 7200.0, batch: dict | None = None,
                   capacity_retries: int = CAPACITY_RETRIES,
                   retry_wait_s: float = RETRY_WAIT_S, sleep=None):
    """`submit(f_mhz, corner_ids)` -> (UnitResults, run info). Reports are
    cached in `workdir` keyed by (frequency, corner set), so a campaign that
    died partway resumes without re-spending completed fleet jobs. A cached
    report is reused only when the deck and request beside it are unchanged;
    one written beside different inputs is set aside as `report.stale-*.json`
    and the probe is submitted again (issue #1212)."""
    # `--wait-for-capacity` and the request's `batch.capacity_wait_s` name the
    # SAME budget, so the flag is derived from the request rather than set
    # beside it: `--capacity-wait-s` can never be contradicted on the fleet by
    # a second, different number this file chose (issue #865). It is passed
    # only when the backend is not `local` -- `klt_sim.submit_argv()` holds
    # that rule, so a `--probe --backend local` run still asks for no wait.
    capacity_wait_s = (batch or {}).get("capacity_wait_s", klt_sim.DEFAULT_CAPACITY_WAIT_S)

    def submit(f_mhz: float, cids):
        key = hashlib.sha1(",".join(sorted(cids)).encode()).hexdigest()[:8]
        d = workdir / f"f{f_mhz:09.4f}MHz_{key}"
        deck = dc.build_netlist(f_mhz, dut)
        req = dc.build_request("tb.spice", f_mhz, cids, timeout_s=timeout_s, backend=backend, batch=batch)
        klt_sim.write_inputs(d, {"tb.spice": deck, "request.json": dc.dumps(req)})
        report = klt_sim.submit(
            d / "request.json", d / "out", backend=backend,
            capacity_wait_s=capacity_wait_s, runner=runner,
            label=f"{backend} at {f_mhz:.3f} MHz",
            capacity_retries=capacity_retries, retry_wait_s=retry_wait_s, sleep=sleep)
        results, info = dc.read_report(report)
        info = dict(info, backend=backend, request=str(d.name))
        return results, info

    return submit


# --------------------------------------------------------------------------
# Evidence
# --------------------------------------------------------------------------

def _fmt_f(v):
    return "n/a" if v is None else f"{v:.2f}"


def render_record(rec_id: str, camp: dict, supersedes: str, written_by: str) -> list[str]:
    s = camp["summary"]
    L: list[str] = []
    a = L.append
    a(f"# Digital-partition characterization (Fmax bracket, rail power, area) -- {rec_id}")
    a("")
    a(f"- **Record ID**: {rec_id}")
    a("- **Claim**: characterizes the declared digital partition (`design/sar_sequencer.sch` "
      "sequencer + the 33 top-level `sky130_fd_sc_hd` glue instances of `design/sar_adc_top.sch`) "
      "at the ratified nine-point OAT corner set: (1) a measured clock-frequency bracket "
      "(highest tested passing / next failing, or a censored lower bound) under functional "
      "checks over four back-to-back conversions; (2) digital-rail average power, idle/reset "
      "power and energy per conversion at the provisional 12 MHz operating point; (3) routed "
      "area from the committed routed artifacts. Schematic-level, digital-partition-only; "
      "NOT extracted timing, NOT static timing analysis, and NOT the ADC sample rate. No claim "
      "is graded against a ratified spec row (`spec/target-spec.md` is entirely DRAFT).")
    n_ok = sum(1 for r in s["results"].values() if r["state"] in (dc.STATE_BRACKET, dc.STATE_CENSORED))
    a(f"- **Corner matrix run**: process={corners_mod.RATIFIED_PROCESS_CORNERS}, "
      f"temperature_c={corners_mod.RATIFIED_TEMPS_C}, supply_v=[1.62, 1.8, 1.98] "
      f"({len(s['results'])} points, one-at-a-time per sim/README.md)")
    a(f"- **Overall**: {n_ok}/{len(s['results'])} corners yield a bracket or declared lower bound; "
      f"negative control (too-fast {dc.NEGATIVE_CONTROL_MHZ:g} MHz clock) "
      f"{'FAILS at every corner as required' if s['negative_control']['ok'] else 'DID NOT fail everywhere -- checker not trusted'}; "
      f"item-8 digital checklist: {'MET' if s['checklist']['meets'] else 'NOT MET'}.")
    a(f"- **Measured value(s)**: see the per-corner tables below (frequency bracket, power, energy "
      f"per conversion) and the area section; raw data in `runs/{rec_id}/{CAMPAIGN_FILE}`.")
    a("")
    a("## Search declaration")
    a("")
    a(f"- Grid: f = {dc.F_BASE_MHZ:g} MHz x 2^(i/{dc.STEPS_PER_OCTAVE}); adjacent points differ by "
      f"{dc.tolerance_pct():.2f} % (the declared search tolerance).")
    a(f"- Coarse ladder: one octave per rung from {dc.F_BASE_MHZ:g} MHz; ceiling "
      f"{dc.freq_mhz(dc.CEILING_INDEX):g} MHz (index {dc.CEILING_INDEX}). A corner still passing at "
      "the ceiling is reported as a LOWER BOUND (censored), not an Fmax.")
    a("- Then bisection on grid indices between the highest coarse pass and the first coarse fail, "
      "until adjacent grid points bracket the transition. Monotonicity is assumed and CHECKED: any "
      "pass above the lowest fail flags the corner non-monotone.")
    a("- A probe is INVALID (never a pass, never a fail) if any check value is missing or "
      "non-finite, or the simulator reports an error for the corner; an invalid probe freezes that "
      "corner's search as `inconclusive`.")
    a(f"- Checks per probe: {len(dc.expected_checks())} `.meas` values over {len(dc.CODES)} "
      f"conversions: one-hot phase order after every clock edge, reset state, restart (ph_sample "
      f"re-entry), BUSY / HALF_LSB_EN / HALF_LSB_ENN control outputs after every edge, and at "
      f"end-of-conversion the captured code, ADCOUT recode and SELn/SELp. Sampled "
      f"{dc.SAMPLE_T} T after each launching edge.")
    a("")
    a("## Frequency bracket per corner")
    a("")
    a("| Corner | State | Highest passing (MHz) | Next failing (MHz) | Non-monotone | Probes |")
    a("|---|---|---:|---:|---|---:|")
    for cid, r in s["results"].items():
        a(f"| `{cid}` | {r['state']} | {_fmt_f(r['f_pass_mhz'])} | {_fmt_f(r['f_fail_mhz'])} | "
          f"{'YES' if r['non_monotone'] else 'no'} | {r['n_probes']} |")
    a("")
    a("A `censored_lower_bound` row means the corner never failed up to the declared ceiling: its "
      "highest passing frequency is a lower bound on the true limit, not the limit. "
      "`nonfunctional_at_floor` means the partition already fails at the 12 MHz operating point.")
    a("")
    a("## Rail power and energy per conversion (12 MHz operating point)")
    a("")
    a("| Corner | Functional @12 MHz | P_active (uW) | P_idle/reset (uW) | E/conversion (pJ) |")
    a("|---|---|---:|---:|---:|")
    for cid, p in s["power"].items():
        pa = "invalid" if p["p_active_w"] is None else f"{p['p_active_w'] * 1e6:.3f}"
        pr = "invalid" if p["p_reset_w"] is None else f"{p['p_reset_w'] * 1e6:.3f}"
        en = "invalid" if p["energy_per_conversion_j"] is None else f"{p['energy_per_conversion_j'] * 1e12:.3f}"
        fo = {True: "yes", False: "NO (nonfunctional)", None: "unknown"}[p["functional_at_op"]]
        a(f"| `{cid}` | {fo} | {pa} | {pr} | {en} |")
    a("")
    a("- **Supply polarity**: the DUT is powered from the positive digital rail `VPWR` against `VGND` "
      "= 0 V (DR-010 digital domain); the rail source is `Vdig`, and a sourcing supply reads "
      "NEGATIVE `i(Vdig)`, so P = -avg(i(Vdig)) x V.")
    c0, c1 = dc.POWER_WINDOW_CONVERSIONS
    a(f"- **Active window**: whole conversions {c0}..{c1 - 1} ({c1 - c0} conversions, edge to edge, "
      f"codes {', '.join(str(x) for x in dc.CODES[c0:c1])} -- conversion 0 is excluded because its data registers start "
      "from reset). **Idle/reset window**: RST_B asserted with the clock running, two whole periods "
      "(edges 2..4). Clock-stopped static leakage is NOT separately measured.")
    a("- **Switching pattern**: free-running 50 % duty clock at 12 MHz; COMP_OUT driven per the "
      f"deterministic code sequence {dc.CODES} so the data registers toggle (all-ones / all-zeros codes are not exercised); "
      f"COMP_OUT changes {dc.COMP_DELAY_T} T after each launching edge.")
    a("- **Interface loads (assumptions, not spec values)**: " +
      ", ".join(f"{k} {v * 1e15:g} fF" for k, v in dc.LOADS_F.items()) +
      ". The energy delivered into these loads is INSIDE the measurement (drawn through `Vdig`).")
    a("- **Outside the DUT boundary**: the CLK, RST_B and COMP_OUT input drivers (ideal behavioural "
      "sources) and the monitor nodes (high impedance); their energy is not in any power figure.")
    a("")
    a("## Area (geometry-derived; independent of electrical corner)")
    a("")
    ar = s["area"]
    if ar:
        a(f"- **Composed footprint**: {ar['composed_footprint_um2']:.1f} um^2 -- bounding box of the two routed "
          f"macros as placed in the composed top (includes the gap between them).")
        a(f"- **Macro area (sum, macros proven disjoint)**: {ar['macro_area_um2']:.1f} um^2 -- DEF DIEAREA of "
          "`sar_sequencer` + `top_glue` (includes the placer's core margin and unused sites).")
        if "placed_cell_area_um2" in ar:
            a(f"- **Placed-cell area**: {ar['placed_cell_area_um2']:.1f} um^2 (logic cells "
              f"{ar['logic_cell_area_um2']:.1f} um^2; remainder is fill/tap) -- LEF footprints of every routed component.")
        for m, info in ar["macros"].items():
            a(f"  - `{m}`: die {info['die_um'][0]:.3f} x {info['die_um'][1]:.3f} um, "
              f"{info['component_count']} routed components, origin {info['origin_um']}")
        for n in ar["metric_notes"]:
            a(f"- {n}")
    else:
        a("- area derivation not available")
    a("")
    a("## Negative control")
    a("")
    nc = s["negative_control"]
    a(f"A {nc['f_mhz']:g} MHz clock (far beyond what the partition can follow) was run at every "
      "corner through the same checks. It must be graded FAIL everywhere; a pass would mean the "
      "checks cannot detect failure.")
    a("")
    a("| Corner | Graded |")
    a("|---|---|")
    for cid, g in nc["per_corner"].items():
        a(f"| `{cid}` | {'FAIL (as required)' if g['passed'] is False else ('PASS (CHECKER BROKEN)' if g['passed'] else 'INVALID')} |")
    a("")
    a("## Assumptions and limitations")
    a("")
    a("- Schematic-level transistor SPICE of `design/sar_adc_top.spice` cells: no extracted "
      "parasitics, no routing RC. Post-layout verification of the digital partition remains a "
      "separate requirement; this record does not claim extracted timing.")
    a("- The bracket is a functional limit of the digital partition alone under the stated loads "
      "and COMP_OUT arrival (ideal source, 0.25 T after the launching edge: the comparator "
      "decision time is not included). It is NOT the reciprocal of any one propagation delay, "
      "and digital Fmax does not set the ADC sample rate (which also depends on the sampling "
      "front end, the CDAC and the comparator).")
    a(f"- Input edges (CLK, RST_B, COMP_OUT): 5 % of the period, clamped to [{dc.RISE_MIN_S * 1e12:g} ps, "
      f"{dc.RISE_MAX_S * 1e9:g} ns]; solver max step = edge time / {dc.STEP_DIVISOR:g}. Slower (1-2 ns) edges were found "
      "to corrupt cold-corner register captures in this deck and are not used; RST_B is released 0.3 T "
      "before the first advancing clock edge (clock-low phase).")
    a("- Checks sample at 0.9 T after each launching edge, so 'passing' means settled one tenth of "
      "a period before the next edge.")
    a("- No mid-conversion asynchronous reset is injected: reset coverage is the power-up reset "
      "state, release, and the automatic restart after each conversion.")
    a("- The 12 MHz point is the existing PROVISIONAL operating point (DR-006-derived), not a "
      "ratified spec value; the sample-rate target remains DRAFT.")
    a("")
    a("## Provenance")
    a("")
    for k, v in camp["pins"].items():
        a(f"- {k}: `{v}`" if not isinstance(v, (dict, list)) else f"- {k}: `{json.dumps(v, sort_keys=True)}`")
    a("")
    skew = dc.runner_skew(camp["probe_log"], [camp.get("negative_control_run") or {}])
    if skew:
        a("### Runner / client version skew (disclosed)")
        a("")
        for m in skew:
            a(f"- {m}; the campaign ran with `batch.runner_version_check: warn` "
              "(`--allow-runner-skew`) because the fleet image lags the client. The request uses only "
              "features present in both (circuit-body netlist, `.meas` cards, supply `alter`, `exclude`); "
              "every probe is graded by this repository's own checks rather than by the runner's status "
              "(the per-probe `report.json` measurements under `corners/<record>/`), and the negative "
              "control fails at every corner under the same runner. No same-version re-run is part of "
              "this record: the results stand on the committed fleet reports alone.")
        a("")
    a("### Submissions")
    a("")
    for e in camp["probe_log"]:
        run = e["run"]
        a(f"- idx {e['index']} ({e['f_mhz']:.3f} MHz), {len(e['corners'])} corner(s): backend "
          f"`{run.get('backend')}`, remote `{json.dumps(run.get('remote'), sort_keys=True)}`, "
          f"status `{run.get('status')}`")
    nc_run = camp.get("negative_control_run")
    if nc_run:
        a(f"- negative control ({nc['f_mhz']:g} MHz), all corners: backend `{nc_run.get('backend')}`, "
          f"remote `{json.dumps(nc_run.get('remote'), sort_keys=True)}`, status `{nc_run.get('status')}`")
    a("")
    if not s["checklist"]["meets"]:
        a("## Unmet checklist items")
        a("")
        for r in s["checklist"]["reasons"]:
            a(f"- {r}")
        a("")
    env = dict(camp["environment"])
    ng = env.pop("ngspice line")
    sha = env.pop("12 MHz tt deck netlist sha256")
    L.extend(evidence.environment_block(camp["pins"]["PDK"], ng, sha, extra=env))
    a("")
    L.extend(evidence.footer_lines(written_by, supersedes))
    return L


def read_top_netlist() -> tuple[bytes, dict]:
    """`design/sar_adc_top.spice`, read ONCE per campaign: its raw bytes and
    the digital partition extracted from them. Every deck and both netlist
    pins derive from this one read, so a checkout or regeneration that
    replaces the file during a fleet wait cannot make the pins describe a
    different DUT from the one measured (issue #1350)."""
    data = TOP_NETLIST.read_bytes()
    return data, dc.extract_dut(data.decode("utf-8"))


def pins(pdk_line: str, dut: dict, top_netlist: bytes) -> dict:
    return {
        "digital partition netlist sha256": dc.partition_netlist_sha(dut),
        "design/sar_adc_top.spice sha256 (informational; whole file incl. analog)":
            "sha256:" + hashlib.sha256(top_netlist).hexdigest(),
        "design/sar_sequencer.sch sha256": digital_area.sha256_prefixed(REPO_ROOT / "design/sar_sequencer.sch"),
        "design/sar_adc_top.sch sha256": digital_area.sha256_prefixed(REPO_ROOT / "design/sar_adc_top.sch"),
        "digital deck generator sha256 (informational)": digital_area.sha256_prefixed(HERE / "digital_char.py"),
        "PDK": pdk_line,
        "frequency grid": f"{dc.F_BASE_MHZ:g} MHz x 2^(i/{dc.STEPS_PER_OCTAVE}), ceiling index {dc.CEILING_INDEX}",
    }


def report_engines(probe_dir: Path) -> dict[str, str]:
    """The record's two engine-provenance environment fields, `engine (from
    reports)` and `ngspice line`, collected from every probe report under
    `probe_dir` with each report read and decoded once (issue #1211). A report
    that is not JSON, or whose `environment` is not an object, is rejected by
    name instead of skipped: a record must not describe an engine it could not
    read. A report without the engine keys names none (`None`, `ngspice-None`);
    no report at all leaves the engine blank and the version `unknown`.
    `mint_record()` calls this before its first write, so a rejected report
    publishes nothing."""
    engines, versions = set(), set()
    for rp in probe_dir.glob("*/report.json"):
        try:
            report = json.loads(rp.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"{rp}: probe report is not valid JSON ({exc})") from exc
        if not isinstance(report, dict):
            raise ValueError(f"{rp}: probe report is not a JSON object")
        env = report.get("environment", {})
        if not isinstance(env, dict):
            raise ValueError(f"{rp}: probe report `environment` is not a JSON object")
        engines.add(f"{env.get('engine')} {env.get('engine_version')}")
        versions.add(str(env.get("engine_version")))
    return {
        "engine (from reports)": ", ".join(sorted(engines)),
        "ngspice line": ", ".join(f"ngspice-{v}" for v in sorted(versions)) if versions else "unknown",
    }


def mint_record(camp: dict, supersedes: str, probe_dir: Path) -> Path:
    deck_12 = (probe_dir / next(p.name for p in sorted(probe_dir.iterdir())
                                if p.name.startswith("f0012.0000MHz")) / "tb.spice").read_text()
    engine_fields = report_engines(probe_dir)
    prov = evidence.resolve_provenance(EXPERIMENT_DIR, deck_12)
    rid = prov.record_id
    camp["record_id"] = rid
    camp["environment"].update({
        "local ngspice (informational; simulations ran on the backend)": prov.ng_version,
        "12 MHz tt deck netlist sha256": prov.netlist_sha,
        **engine_fields,
    })
    camp["pins"]["netlist-snapshot sha256"] = "sha256:" + prov.netlist_sha
    # raw artifacts (append-only dirs)
    cdir = EXPERIMENT_DIR / "corners" / rid
    cdir.mkdir(parents=True, exist_ok=True)
    for d in sorted(probe_dir.iterdir()):
        if not d.is_dir():
            continue
        dest = cdir / d.name
        dest.mkdir(exist_ok=True)
        for fn in ("tb.spice", "request.json", "report.json"):
            if (d / fn).is_file():
                shutil.copy2(d / fn, dest / fn)
        for log in sorted((d / "out").glob("*/ngspice.log")) if (d / "out").is_dir() else []:
            shutil.copy2(log, dest / f"{log.parent.name}.ngspice.log")
    rdir = EXPERIMENT_DIR / "runs" / rid
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / CAMPAIGN_FILE).write_text(dc.dumps(camp))
    lines = render_record(rid, camp, supersedes, "sim/digital-partition/run_digital_partition.py")
    evidence.close_record(prov, lines, "Record")
    evidence.write_latest_pointer(EXPERIMENT_DIR, rid)
    return prov.record_path


def run_campaign(backend: str, probe_dir: Path, max_workers: int, runner=klt_sim.default_runner,
                 batch: dict | None = None) -> dict:
    top_netlist, dut = read_top_netlist()
    if len(dut["glue"]) != dc.GLUE_EXPECTED_INSTANCES:
        raise SystemExit(f"expected {dc.GLUE_EXPECTED_INSTANCES} glue instances, found {len(dut['glue'])}")
    cids = ratified_corner_ids()
    import threading
    raw_submit = make_submitter(probe_dir, dut, backend, runner, batch=batch)
    gate = threading.BoundedSemaphore(max_workers)  # host cap on concurrent submits, search + control combined

    def submit(f_mhz, cs):
        with gate:
            return raw_submit(f_mhz, cs)

    # The too-fast negative control does not depend on the search, so it
    # runs concurrently with it (one extra fleet job, no extra round).
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        nc_future = pool.submit(submit, dc.NEGATIVE_CONTROL_MHZ, cids)
        searches, log, units = dc.run_search(cids, submit, max_workers=max_workers)
        nc_results, nc_info = nc_future.result()
    neg = {c: dc.grade_unit(nc_results.get(c)) for c in cids}
    area = digital_area.derive(
        REPO_ROOT, lef_path=pdk.resolve().variant_dir / "libs.ref" / "sky130_fd_sc_hd" / "lef" / "sky130_fd_sc_hd.lef")
    summary = dc.summarize(searches, units, neg, area)
    info = pdk.resolve()
    pdk_line = f"{info.variant} @ {pdk.resolved_commit(info)}"
    engines = sorted({str(e["run"].get("remote")) for e in log})
    return {
        "summary": summary,
        "probe_log": log,
        "negative_control_run": nc_info,
        "pins": pins(pdk_line, dut, top_netlist),
        "environment": {
            "backend": backend,
            "klt": klt_sim.client_version(runner=runner),
            "remote jobs": ", ".join(engines),
            "batch options": json.dumps(batch or {}, sort_keys=True),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true", help="print the corner list, grid and checks; submit nothing")
    ap.add_argument("--record", action="store_true", help="mint an append-only evidence record")
    ap.add_argument("--backend", default=os.environ.get("KLT_SIM_BACKEND", "batch"))
    ap.add_argument("--workdir", type=Path, default=None,
                    help="probe cache/scratch (resume a partly completed campaign)")
    ap.add_argument("--max-workers", type=int, default=2, help="concurrent submits (host cap: 2)")
    ap.add_argument("--capacity-wait-s", type=float, default=3600.0,
                    help="batch.capacity_wait_s: wait this long out a fleet capacity refusal")
    ap.add_argument("--allow-runner-skew", action="store_true",
                    help="batch.runner_version_check=warn: run on a fleet runner whose klt version "
                         "differs from the client's (disclosed in the record). Default: enforce.")
    ap.add_argument("--probe", nargs=2, metavar=("CORNER_ID", "MHZ"),
                    help="ONE single-corner debug unit (may use --backend local)")
    evidence.add_supersedes_argument(ap)
    args = ap.parse_args()

    if args.plan:
        print("corners:", *ratified_corner_ids())
        print(f"grid: {dc.F_BASE_MHZ:g} MHz x 2^(i/{dc.STEPS_PER_OCTAVE}), ceiling {dc.freq_mhz(dc.CEILING_INDEX):g} MHz, "
              f"tolerance {dc.tolerance_pct():.2f} %, negative control {dc.NEGATIVE_CONTROL_MHZ:g} MHz")
        print(f"checks per probe: {len(dc.expected_checks())}")
        return 0

    if args.max_workers > 2:
        print("--max-workers above 2 is not allowed on a shared dispatch host", file=sys.stderr)
        return 2
    workdir = args.workdir or Path(tempfile.mkdtemp(prefix="digital-partition-"))
    workdir.mkdir(parents=True, exist_ok=True)

    batch = {"capacity_wait_s": args.capacity_wait_s}
    if args.allow_runner_skew:
        batch["runner_version_check"] = "warn"

    if args.probe:
        cid, mhz = args.probe
        dut = dc.extract_dut(TOP_NETLIST.read_text())
        results, info = make_submitter(workdir, dut, args.backend, batch=batch)(float(mhz), [cid])
        g = dc.grade_unit(results.get(cid))
        print(json.dumps({"corner": cid, "f_mhz": float(mhz), "passed": g.passed,
                          "failures": g.failures[:10], "invalid": g.invalid[:5], "run": info}, indent=1))
        return 0 if g.passed else 1

    if args.backend == "local":
        print("refusing to run the corner campaign on `local`: a dispatch worker submits grids to the "
              "batch fleet (use --probe for a single debug unit)", file=sys.stderr)
        return 2
    try:
        camp = run_campaign(args.backend, workdir, args.max_workers, batch=batch)
    except (SubmitError, dc.InfrastructureError, ValueError) as exc:
        print(f"CAMPAIGN STOPPED: {exc}", file=sys.stderr)
        print(f"completed probes are cached in {workdir}; no evidence minted", file=sys.stderr)
        return 3
    s = camp["summary"]
    for cid, r in s["results"].items():
        print(f"{cid}: {r['state']} pass={_fmt_f(r['f_pass_mhz'])} fail={_fmt_f(r['f_fail_mhz'])}")
    print("negative control ok:", s["negative_control"]["ok"])
    print("checklist:", "MET" if s["checklist"]["meets"] else "NOT MET", s["checklist"]["reasons"])
    if args.record:
        mint_record(camp, args.supersedes, workdir)
    return 0 if s["checklist"]["meets"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
