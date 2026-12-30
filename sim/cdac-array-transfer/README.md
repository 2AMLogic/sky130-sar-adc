# sim/cdac-array-transfer — CDAC array DAC transfer characteristic (issue #53)

Standalone experiment: exercises `design/cdac/cdac_array.sch`'s own
code-vs-output linearity, in isolation from the sampling front end,
comparator, and SAR logic.

## Why this experiment does NOT have a `testbench/tb.json`

Every other experiment under `sim/` (`harness-corner-smoke/`, `mc-smoke/`)
follows the generic manifest convention `sim/README.md` documents:
`testbench/tb.json` + a fragment, run through `sim/run_corners.py` /
`sim/monte_carlo.py`, both of which unconditionally emit `.control op ...` —
a bare DC operating-point analysis (`sim/harness/testbench.py`'s
`_render_body()`).

That is correct for a DUT with a real DC operating point. **This DUT does
not have one worth measuring**: the CDAC array's `TOP_P`/`TOP_N` nodes are
purely capacitive (no resistive path except the RC-time-constant-only leak
resistor the testbench fragment adds for numerical solvability). At true DC
steady state an ideal capacitor is an open circuit, so `.op` alone reports
whatever the leak-resistor network implies — **not** the code-dependent
charge-redistribution voltage the array actually produces. Deliberately
running this experiment through `run_corners.py` would not error; it would
silently report a wrong, code-independent number (every code would read
back as `Vcm`, the leak resistor's bias point). That failure mode is exactly
why this experiment ships its own runner instead of a `tb.json` — a `tb.json`
present here would be an invitation to exactly that misuse.

**Use `run_transfer.py` instead**:

```sh
source sim/env.sh
python3 sim/cdac-array-transfer/run_transfer.py --check-env
python3 sim/cdac-array-transfer/run_transfer.py --record
```

**Ratified-spec-row campaign (issue #28)** — the same DUT swept across the
full ratified corner set for structural and five-code functional checks. It
writes its own record (`--record`
above still writes only the pre-ratification informational record; the two
are independent flags, not a superseding pair):

```sh
python3 sim/cdac-array-transfer/run_transfer.py --ratified-record
```

Three of the rows it is indexed for (`V_REF`, `LSB (differential)` and
`Sampling cap (CDAC unit × array)`) are declared gaps (issue #1021, DR-034):
the record it writes scopes its `Overall` to the structural census and the
monotonicity / polarity checks and states those gaps. The census reads the
bench fragment; `sim/tests/test_cdac_fragment_design_parity.py` compares that
fragment's capacitors with `design/sar_adc_top.spice`.

**Nominal LSB and sampling-cap structure (#1021).** A second runner records
DR-034's first-ranked options without simulating: the LSB derived from the
ratified span and resolution, and the plate side and array positions checked in
the bench fragment, the design netlist and the layout record:

```sh
python3 sim/cdac-array-transfer/grade_derivation.py --record
```

DR-034 and the `V_REF` budget drafted in DR-036 are both `proposed`, so all
three rows remain declared gaps.

That is the cold-start invocation `sim/spec-coverage.json` indexes for those
three spec rows; `sim/check_spec_coverage.py` checks this file still
documents it verbatim.

It reuses `sim/harness/pdk.py`, `sim/harness/toolchain.py`,
`sim/harness/measure.py`, and `sim/harness/evidence.py` unmodified (same PDK
resolution, ngspice invocation/timeout/`.spiceinit` handling, `name = value`
log parsing, and append-only evidence-record format as every other
experiment) — only the analysis type (`tran`, not `op`) and the
netlist-assembly/measurement logic are experiment-specific, so it lives next
to its own fragment rather than inside the shared harness modules.

## Method

See `testbench/tb_cdac_array_transfer.spice`'s own header for the full
derivation: five representative 9-bit sub-array codes (0, 128, 256, 384,
511) are each given their own copy of the array (both differential sides),
reset to `Vcm` via an ideal testbench-only switch, then released to their
target code through the design's real `nfet_01v8`/`pfet_01v8` bottom-plate
switches; the settled top-plate voltage is compared against the ideal
charge-redistribution value computed independently in `run_transfer.py`.

## Directory layout

Follows `sim/README.md`'s convention (`testbench/`, `netlist-snapshots/`,
`corners/`, `records/`) except for the `tb.json` omission explained above.

## Monte Carlo DNL/INL campaign (issue #29)

`run_mc.py` (a third, separate driver, alongside `run_transfer.py` above)
extends this same DUT with a mismatch (`tt_mm`) Monte Carlo campaign over a
larger, programmatically generated code set (`gen_fragment.py` — verified
byte-for-byte against `testbench/tb_cdac_array_transfer.spice`'s own 5-code
hand-authored fragment by `sim/tests/test_cdac_fragment_gen.py`, then reused
to generate the additional major-carry-transition codes a real DNL/INL
Monte Carlo needs, which the original quartile-spaced 5-code set cannot
express — see `run_mc.py`'s own module docstring for the full derivation):

```sh
source sim/env.sh
python3 sim/cdac-array-transfer/run_mc.py --check-env
python3 sim/cdac-array-transfer/run_mc.py --n 40 --seed 1 --record
```

Writes into this same directory's `mc-draws/`, `netlist-snapshots/`,
`records/`, and (new) `yield-reports/` — a `klt yield` JSON report per
record, see `sim/README.md`'s "Statistical-row Monte Carlo campaigns"
section for the machine-checkable-evidence convention this follows.

### Re-scoring an existing campaign against a candidate target (issue #129)

`run_mc.py` also supports **re-analyzing a PRIOR record's already-committed
`mc-draws/<record-id>/` logs against a different candidate INL/DNL bound**,
with NO new ngspice invocation — used by
`spec/decision-records/DR-007-revised-enob-inl-dnl-targets.md` to evidence a
candidate revised target from the SAME draws issue #29 already collected,
rather than re-running a ~35-minute N=40 campaign for numbers that would come
out identical:

```sh
source sim/env.sh
python3 sim/cdac-array-transfer/run_mc.py \
  --reanalyze 20260828-005006-0c70212 \
  --target-limit-lsb 2.0 --target-yield 0.99 \
  --record
```

This mints a new (append-only) record whose `## DNL/INL distributions` table
reproduces the source record's statistics exactly (same draws, re-scored),
with its `Claim`/`klt yield` sections framed against the candidate target
instead of `spec/target-spec.md`'s row — see
`sim/tests/test_cdac_mc_reanalyze.py` for the byte-for-byte reproduction
check. `--target-limit-lsb`/`--target-yield` also apply to a **fresh** `--n`
run (default `1.0`/`0.99`, matching the DRAFT spec row), for evaluating a
brand-new campaign against a non-default candidate directly.

### Mismatch gain error (issue #756)

`run_mc.py --reanalyze <record-id> --gain-error --record` mints a record of the
mismatch half of the CDAC gain error from an existing campaign's committed
logs (no new ngspice run; the code-0 and code-511 levels are already in every
log). Per draw, gain error = (`tt_mm` code-0→511 span − plain-`tt` span of the
same seed) / 3.5156 mV, so the systematic `C_par` term cancels and is reported
separately. The record compares mean/stdev/3σ (with N and the stdev's standard
error) to DR-003 Item 3's analytic figure and adds no spec row. Spans are
quantized at the 6-significant-digit `.meas` print resolution (~0.0028 LSB).

## `klt sim` pilot (issue #564)

A first `klt sim` request for the ratified-corner transfer campaign (the same
9-point one-at-a-time star as `--ratified-record`) lives in
`testbench/klt/request.json` (+ `tb_body.spice`, which `.include`s the fragment
above). It is a pilot beside, not a replacement for, `run_transfer.py`.

```sh
uvx --from "klayout-tools==0.8.0" klt sim sim/cdac-array-transfer/testbench/klt/request.json --dry-run --format json   # expect unit_count: 9
uvx --from "klayout-tools==0.8.0" klt sim sim/cdac-array-transfer/testbench/klt/request.json -o OUTDIR --report-out OUTDIR/report.json.gz --format json
python3 sim/cdac-array-transfer/compare_klt_envelope.py OUTDIR/report.json.gz   # 90 pairs, |delta| <= 2e-5 V vs record 20261001-120402-d24f700
```

Result so far: record `records/20261106-180843-15ea2ea.md` (NOT RUN -- the
fleet refused the job on a client/runner version mismatch; no comparison was
possible). Raw report: `klt-sim/20261106-180843-15ea2ea/`.

## CDAC stimulus, transfer and sizing checks (issue #1021)

`testbench/klt/request-graded.json` (driven by `run_klt_graded.py`) is the
graded sibling of the pilot request above: same DUT (`tb_body.spice` ->
`tb_cdac_array_transfer.spice`), same 9-point ratified OAT corner grid, same
ten raw top-plate FINDs, plus the stimulus and transfer observables. For
the indexed offline replay, this is the interpretation request (SHA-256
`c1fff1ed…`). The archived batch submitted request SHA-256 `1e882a41…`.
Its archived per-corner decks match the interpretation request.

| Row | Observable in the envelope | Pass condition | Status |
|---|---|---|---|
| `V_REF` | `vref_ratio = (VREFP − VREFN) / VDD` and `v_vrefn` read ideal voltage sources. The DUT cannot change either result. | Stimulus checks only. The untagged limits are 1 ± 1e-5 on the ratio and ±1e-5 V on VREFN. At six significant digits the step above unity is 1e-5. | **Gap** (#1021). All nine corners read 1 and 0 V. Coverage requires evidence of the reference delivered under load. |
| LSB (differential) | The reference span and 10-bit resolution give the nominal ADC LSB. The bench drives complementary subarray codes. Each increment changes the ideal differential level by two ADC LSBs. | The four untagged `mono_step_*` limits accept nonnegative voltage steps. The writer separately requires strict increase across spans of 256, 256, 256 and 254 ideal ADC LSBs. The bench measures no adjacent converter thresholds. | **Gap** (#1021). Proposed DR-034 considers a derived grade or converter threshold measurements with an independently budgeted limit. |
| Sampling cap | Structural census (`run_transfer.check_structural_sizing()`, exact values) + untagged `q_vrefp` reference-charge integral -> per-corner `cu_elec` in the record | Structural: plate side exactly `1.9000 um`, per-side weights `1,2,4,...,256` + termination = `512`/side (ratified, DR-003/DR-019; corner-invariant). Electrical `cu_elec` (8.59-9.54 fF over the 9 corners; a 500 ns charge-transfer figure, not a unit capacitance -- the deck's MiM unit is 8.4050 fF at every corner, vs the ratified "≈ 8.66 fF" drawn-area estimate): **no ratified tolerance** -> informational only, no tag, no limits | **Structural graded; electrical gap** -- same DR-034 decision; row stays `ratified-gap` |

The `q_vrefp` -> `cu_elec` derivation (full arithmetic in
`run_klt_graded.py`'s `SWITCHED_UNITS_EQ`): for one array side with `sw`
switched unit positions, the ideal charge drawn from VREFP is
`C_u*vdd*sw*(1 - sw/512)`, where `C_u` is the MiM device capacitance.
The five-code set's equivalent is `S = 328699/512 = 641.990234375` unit
positions. `q_vrefp` integrates all VREFP source current from 0 to 500 ns.
The charge-transfer figure `cu_elec = |q_vrefp| / (vdd * S)` uses that
integral. The graded request uses a 0.05 ns transient step. The 0.5 ns
pilot measured top-plate voltages only. DR-034 discusses a timestep spot check
and the limits of attributing the spread.

Reproduce the indexed results from the committed raw batch with Python alone.
The command writes a new record and preserves the original report.

```sh
python3 sim/cdac-array-transfer/run_klt_graded.py --reanalyze 20261122-103440-000e61e7
```

Submit a fresh batch with the configured simulator and PDK:

```sh
source sim/env.sh
python3 sim/cdac-array-transfer/run_klt_graded.py --record
```

A `--dry-run` first (no simulation, schema/corner-grid validation):

```sh
uvx --from "klayout-tools==0.9.0" klt sim sim/cdac-array-transfer/testbench/klt/request-graded.json --backend batch --wait-for-capacity 600 --dry-run --format json   # expect unit_count: 9
```

The record command selects the batch backend by default and passes
`--wait-for-capacity 600`. It collects worker output in the git-ignored
`sim/.work/cdac-array-transfer/<record-id>/` directory. After validation it
publishes the batch under `klt-sim/<record-id>/`. The report uses
repository-relative artifact paths. The decks retain the selected model library,
process and DUT filename with placeholders for the external roots. Published
diagnostics omit host paths and storage bucket names, and the batch metadata
omits cloud instance, image and availability-zone identifiers.
The nine worker logs of the 2026-11-22 batch are unavailable; see
`klt-sim/20261122-103440-000e61e7/ARTIFACTS.md`. Retrying after an interruption with a new
record ID submits a new job, even if the previous report was saved.

Recording and replay require a zero simulator exit code, no terminating signal
and no error-severity diagnostic at every corner. Every worker must report the
pinned PDK with `stamp_scope="executed"` and `models_staged=false`, and meet
the ngspice version floor from `sim/toolchain.json`. The PDK revision includes both
legacy and combined MiM libraries. Before submission the runner checks the request against
`sim/pdk.json`’s `variant` and `ngspice_lib`. For both submission and replay,
it checks the combined library path and process section in each worker deck
before reporting the modeled capacitance. It also
requires each deck's temperature, supply override and transient to match the
reported corner, and the sampled `v(vdd)` to match that supply. A full-grid record requires the
committed graded request and one result for each ratified process, temperature
and supply combination in the OAT grid. Run a subset request directly with
`klt sim` for debugging. The corrected record is
`records/20261204-045217-87d8e418.md`. It reinterprets the archived batch under
`klt-sim/20261122-103440-000e61e7/`. The correction preserves the withdrawal of
V_REF coverage and distinguishes the five array levels from ADC code widths.
The #811 baseline-agreement probe
(`compare_klt_envelope.py`) is reported inside that record informationally:
the 0.5 ns pilot and 0.05 ns graded batch differ from the baseline by up to
30 µV and 120 µV respectively. Both exceed the 20 µV limit. The comparisons
leave the cause of the graded discrepancy, including a timestep contribution,
unresolved.

## Replay the two archived PVT grids (#811)

Each command uses the named record's frozen DUT, the nine PVT points in its
corner logs, and its five-code transient. The August record uses 1.8988 µm
plates and reports transfer error informationally. The October record uses
1.9000 µm plates and grades sizing, monotonicity and polarity.

Both replays landed on 2026-12-28: `20261228-161817-c98d27e1` supersedes
`20260821-062504-433a294` (batch job `klt-sim-727161a7be0b`) and
`20261228-162006-c98d27e1` supersedes `20261001-120402-d24f700` (batch job
`klt-sim-945f45da7eda`). Each ran as one nine-unit job under open_pdks
`f6eeac7` on ngspice-47, and all 90 top-plate readings per grid equal the
predecessor's at their printed digits, so the two commands below now refuse
as non-chain-heads. They stay as the worked example for a future re-run of
the same two grids.

Run from the repository root on a host configured for batch submission, with
the pinned sky130A PDK available to the client. Both request expansions were
verified with klt `0.10.15.dev183+ge5995b9c21b3`. Use one scratch directory
per target. The default capacity wait is 1,800 seconds.

```sh
work=$(mktemp -d)
python3 sim/cdac-array-transfer/replay_transfer.py \
  --supersedes 20260821-062504-433a294 --work-dir "$work/august"
python3 sim/cdac-array-transfer/replay_transfer.py \
  --supersedes 20261001-120402-d24f700 --work-dir "$work/october"
```

Add `--prepare-only` to inspect the request and DUT before submission.
`klt sim "$work/august/request.json" --backend batch --dry-run --format json`
shows the nine expanded units. The working directory retains the batch report
and raw artifacts so a retry can reuse a completed job.

A successor requires a complete batch report under open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, one executing worker digest,
and agreement between the worker decks, logs and all 90 reported voltages.
The writer checks the supersession chain again at publication. Under
`corners/<new-id>/` it archives the request, submitted circuit, worker report,
generated decks, raw logs and `compare.json`.

The exit status also covers the pilot comparison. A complete run outside
the 20 µV pilot tolerance writes its measured record and exits 1. File and
link the discrepancy using the corner and measurement names in `compare.json`.
When a cited record is superseded, update its report, plot, signoff and
proposal references in the same evidence PR.

## Monte Carlo batch replays (issue #811)

`replay_mc.py` re-simulates an archived mismatch campaign (40 `tt_mm` draws and
40 mismatch-off `tt` draws, seeds 1-40) as one `klt sim` deck-list job, using the
source record's archived seed-1 deck rather than the current `design/` or
generator. Records `20261228-204505-5db9aaa5` (supersedes
`20260828-005006-0c70212`) and `20261228-204819-976fcee7` (supersedes
`20261115-014818-7adcfe77`) were minted this way. Each target can be superseded
once, so the runner now refuses both. The yield step needs the pin in
`sim/yield-requirements.txt`, passed as `--yield-bin`.
