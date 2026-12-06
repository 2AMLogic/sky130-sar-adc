# sim/cdac-array-transfer — CDAC array DAC transfer characteristic (issue #53)

Standalone experiment: exercises `design/cdac/cdac_array.sch`'s own
code-vs-output linearity, in isolation from the sampling front end,
comparator, and SAR logic (none of which exist yet — see issue #53's
"Dependencies: none").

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
full ratified corner set and graded against the ratified `V_REF` / LSB /
CDAC unit-cap-and-array-size rows, written as its own record (`--record`
above still writes only the pre-ratification informational record; the two
are independent flags, not a superseding pair):

```sh
python3 sim/cdac-array-transfer/run_transfer.py --ratified-record
```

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
run. The defaults (±1 LSB and 0.99 yield) are the historical #29 criterion
retained by #1118. The current DR-007 DRAFT row proposes ±2.0 LSB.

### Mismatch gain error (issue #756)

`run_mc.py --reanalyze <record-id> --gain-error --record` mints a record of the
endpoint-span diagnostic from an existing per-code campaign's committed
logs (no new ngspice run; the code-0 and code-511 levels are already in every
log). Per draw, the diagnostic is (mismatch-corner code-0→511 span − plain-corner span of the
same seed) / 3.5156 mV, so the systematic `C_par` term cancels and is reported
separately. The record reports mean/stdev/3σ (with N and the stdev's standard
error) as a diagnostic only: the two endpoints come from separately sampled
arrays, so it issues no verdict on DR-003 Item 3's analytic figure and adds no
spec row. A single-array measurement is needed to grade gain error. The
process corner comes from the source record's preserved deck; a conflicting
`--corner` is rejected. Spans are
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

### Bit-weight mismatch scaling of the deck (issue #1118)

`probe_bit_weight_scaling.py` measures what the Monte Carlo deck actually
does to each bit's mismatch: for every weight 1..256 it instantiates
replicas of the generator's own unit-cap emission (`gen_fragment.cap_params`)
beside literal `mult=` and `MF=` forms and a bank of independent units, reads
each instance's evaluated effective capacitance (`@c.<x>.c1[c]`), and fits
`sigma_abs ~ wt^alpha` (`0.5` = the sqrt(wt) averaging an array of wt identical
units gives; `1` = a single unit's fractional sigma scaled by `m`). It also
records which `cap_mim_m3_1` card the `.lib tt_mm` closure defines, checks
the plain corner reads exactly nominal, re-runs the first seed for
determinism, and tests per-instance vs per-parse `AGAUSS`. A single-corner
debug probe: a handful of `ngspice -b` load-and-print runs, no grid.

```sh
source sim/env.sh
python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --check-env
python3 sim/cdac-array-transfer/probe_bit_weight_scaling.py --record [--supersedes <record-id>]
```

Step 0 used open_pdks `f6eeac7` and ngspice 47. Its combined-library
card (`libs.tech/combined/continuous/models_capacitors.spice`) declares
`mult`. On this card the legacy `MF={wt} m={wt}` spelling gave
`sigma_abs ~ wt^1.000` (record `20261130-221608-fe40fcad`).
The corrected `mult={wt} m={wt}` gave `wt^0.500` (record
`20261130-222103-8c4420e3`). The original #29 and #498 simulations used
`c6d73a3` and ngspice 46. Their snapshots establish the per-code topology
and `MF=` spelling. The archived `c6d73a3` combined card has the same
`mult=1` default and mismatch equation. The measured exponents above are
from the ngspice 47 probe. [Card comparison in DR-028](../../spec/decision-records/DR-028-cdac-mc-deck-mult-weighting.md#decision)

#### Recomputing the Step 0 exponents

The before/after runs use the same seeds and replica positions. Each fit uses
256 samples per weight. The corrected records give the two-point exponent for
all three forms. [Original deck](records/20261203-213020-9b29f439.md) · [Corrected deck](records/20261203-213021-9b29f439.md)

From the repository root, this prints the nine-weight fit, the raw log ratio and the
two-point exponent from each original sample file.

```sh
python3 - <<'PYTHON'
import csv, math, statistics
from collections import defaultdict
from pathlib import Path

for path in sorted(Path("sim/cdac-array-transfer/diagnostics").glob("20261130-22*/samples.csv")):
    groups = defaultdict(list)
    with path.open() as samples:
        for row in csv.DictReader(samples):
            if row["corner"] == "tt_mm" and not row["label"].endswith("_repeat"):
                groups[row["form"], int(row["weight"])].append(float(row["c_eff_f"]))
    weights = [2**i for i in range(9)]
    for form in ("deck", "mult", "mf"):
        sigma = [statistics.stdev(groups[form, w]) for w in weights]
        fit = statistics.linear_regression(list(map(math.log2, weights)), list(map(math.log2, sigma)))
        ratio = math.log2(sigma[-1] / sigma[0])
        print(path.parent.name, form, f"{fit.slope:.4f} {ratio:.4f} {ratio / 8:.4f}")
PYTHON
```

### DNL/INL Monte Carlo on the batch fleet (issue #1118)

`run_mc_klt.py` runs the same code set and per-draw `dnl_inl_from_vdiff`
metric through `klt sim` on the batch fleet,
which host rules require for the N a `klt yield` 0.99 claim needs (368 draws
at a 100 % pass rate) -- `run_mc.py`'s one-local-`ngspice`-per-draw loop is
for debug-size N only. The fleet deck is built by
`gen_fragment.gen_sequential_fragment(CODES_MC)`: ONE P and ONE N array per
draw, stepped through the codes in 520 ns slots, so each physical capacitor
has one sampled value across all codes of a draw. `run_mc.py`'s local deck
(`gen_fragment(CODES_MC)`) still instantiates a separate array per code and
so samples separate devices per code; its records are evidence about that
deck form only.

**The submission below is diagnostic.** At 125 °C both mismatch-disabled
seeds gave 0.4395 ADC LSB peak INL, above the 0.25 ADC LSB budget. A repeat
on the fleet leaves hot INL and hot joint yield inconclusive. The overall grade is
`insufficient_evidence` unless another row fails on qualified evidence, which keeps it `fail`.
The confirming run stays open under #1118. Before submitting it, resolve the
hot control in #1230 on the ratified grid, which includes 125 °C. A narrower
diagnostic supports only its sampled temperatures. Changing the ratified grid
requires a decision record. Choose the draw count for the assumed yield and required confidence.

```sh
python3 sim/cdac-array-transfer/run_mc_klt.py --build --n 368 --seed 1   # bodies + requests under testbench/klt/
python3 sim/cdac-array-transfer/run_mc_klt.py --dry-run --n 368 --seed 1  # unit_count + n/seed check, no simulation
python3 sim/cdac-array-transfer/run_mc_klt.py --run --n 368 --seed 1 --wait-for-capacity 600  # submit the three diagnostic requests
python3 sim/cdac-array-transfer/run_mc_klt.py --record --run-dir "$run_dir" \
    --klt-yield-bin "$klt_yield_bin"
```

For recording, set `run_dir` to the directory printed by `--run` and
`klt_yield_bin` to the `klt` executable installed from `sim/yield-requirements.txt`.

The nominal request uses the corrected deck (`mult=`, `tt_mm` at three temperatures) and the control uses
the AS-BUILT `MF=` deck as `klt yield`'s known-bad negative control
(`mc_body_mf.spice`, generated by renaming the cap lines -- never a design
deck). Each draw measures 22 of 512 sub-array codes. INL covers those
codes and DNL their measured adjacent pairs. The joint yield counts draws
meeting both sampled ±1 LSB limits. The record also reports the individual
metric yields at each temperature. Temperatures share the same seeds, so the
pooled result is a descriptive pass fraction. A third request runs two
seeds at each of the three temperatures with mismatch disabled on the corrected deck. The recorder
reports both disabled DNL and INL peaks. Each must repeat across seeds
(agreeing within each draw's print-rounding interval) and stay within 0.25 ADC LSB,
a quarter of the campaign limit. The enabled DNL and INL peaks must each differ
across seeds by more than their print-rounding intervals at every graded temperature.
The DNL and INL control comparisons each use 368 nominal and 368 control
draws at `tt_mm`, 27 °C and 1.8 V. All requested control draws must be measurable and both comparisons must report `detected`.

`--run` submits all three requests from the new run's `inputs/` directory.
For manual collection, attach using those saved requests and the original
job ID or shard map. Keep each report, corner deck and ngspice log at the
paths recorded in `corners[].artifacts`. Pass `--nominal-report`, `--control-report` and `--zero-report`
to `--record` with that run directory. For each member the recorder
verifies the body hash, draw grid, shared sequential seeds, temperature,
model section, mismatch switch, transient and measurement cards for each passing draw. It checks the circuit fingerprint and voltages in
the ngspice log and saves the verified decks and logs in the member's
`execution.zip`. The 0.47 %·µm coefficient belongs to
the Step 0 PDK revision. The Environment section reports worker provenance
for the fleet data when available.

The recorder archives all nine sample series. A row with zero or one usable
nominal draw reports its count, an unavailable interval and
`insufficient_evidence`. The native grader evaluates the remaining rows.
A legacy control with fewer than two usable draws has an unavailable comparison.
If every measured draw in a member straddles its limit at the logged precision,
the recorder still archives the logs and reports the available intervals for
other rows. A member with no complete plate-voltage measurements prevents publication.
When the grader uses a subset, the run directory retains its exact input in
`grader-input.json`.
If the grader itself fails, correct the inputs or tool and retry the same run ID.
The campaign JSON retains the native grade over the submitted rows in
`klt_status` (null when none could be graded). Its
`status` and all nine measurement statuses read `insufficient_evidence`
if the 27 °C activity check fails, the legacy control has missing draws,
either marginal comparison is undetected, or any member or shard lacks a verified match to the executed Step 0 sky130A
revision (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`). An image stamp for a staged model cannot
identify that revision. The `mismatch_controls` field records the reasons,
worker revisions, control draw counts and disabled peaks alongside the measured yields.
In `nominal_draws_by_temp_c` and `legacy_control_draws`, a draw is measurable when
both its DNL and its INL are decided. Each yield estimate and interval uses its own
decided draws, counted in `decided_by_metric`. A definite failure of either marginal
decides the joint outcome even when the other marginal is ambiguous.
For each incomplete DNL, INL or joint row with at least two requested draws, `requested_draw_yield_bounds` reports the
empirical yield and 95% interval over all requested draws with every missing outcome
counted first as a failure and then as a pass. If only the latter case supports
99% yield at 95% confidence, that row reads `insufficient_evidence`. For example,
with 368 draws per temperature and qualified controls, one missing hot DNL outcome
among 367 passes puts the 95% lower bound at 0.984953 or 0.990026. The hot DNL
row is inconclusive. If the cold DNL row has one definite failure among 368 draws,
its lower bound is 0.984953 and the overall campaign reads `fail`.

A failed disabled baseline or flat enabled series at −40 or 125 °C makes the
affected metric and its joint yield at that temperature inconclusive. In both
cases, a qualified failure on another row determines the campaign grade.

A completed record ID is immutable. To correct a record using the same
simulation, copy its `inputs/` to a fresh run directory. Pass that directory,
`--supersedes <old-id>`, and the original `mc_fixed/report.json`,
`mc_mf/report.json` and `mc_zero/report.json` to `--record` using
`--nominal-report`, `--control-report` and `--zero-report`, respectively.
Keep each published report beside its `execution.zip`. The recorder rechecks
the archived decks and logs and saves the verified evidence under the new ID.

### Disabled-control baseline

The historical voltage CSV identifies `tt_mm`, 1.8 V and seeds 1 and 2.
It is the only surviving output of the original disabled-mismatch run.
Its simulator, PDK revision and wrapper version are unverified. Both
seeds gave the same sampled peaks at each temperature. In the shipped
deck, reset opens by 1.1 ns, selection starts at 3.9 ns and the top
plates are sampled at 500 ns in each slot.

| Temperature | Peak DNL (ADC LSB) | Peak INL (ADC LSB) |
|---:|---:|---:|
| −40 °C | 0.0089 | 0.0081 |
| 27 °C | 0.0366 | 0.0618 |
| 125 °C | 0.2272 | 0.4395 |

At 125 °C the disabled INL exceeds the 0.25-LSB budget. A repeat of this
result on fleet workers disqualifies the hot INL and joint mismatch yields.
The sampled voltages for both sides of every code are in the
[disabled-control CSV](diagnostics/20261204-115447-f0dfb80e/disabled-control.csv),
recorded in [`20261204-115447-f0dfb80e`](records/20261204-115447-f0dfb80e.md).
That record's raw output is the CSV alone, and it states which provenance fields were not kept.

Because the campaign inputs are known to fail this control at 125 °C, the
shipped `run_mc_klt.py --run` is expected to return an inconclusive hot INL
and joint-yield grade; the inputs are not claimed to give a 125 °C grade.
At 125 °C and seed 1, a replay with `NGSPICE_MEAS_PRECISION=13` gave
peak DNL / INL of 0.2294 / 0.4424 ADC LSB (four decimals; the replay's divisor is the rounded 3.5156 mV LSB) at the design switch widths
(1/2 µm NMOS/PMOS) and 0.00223 / 0.00181 ADC LSB at 10/20 µm. Both
sampled at 500 ns on the same reset waveform. In the earlier six-digit
reports, voltage rounding alone allowed ±0.00569 LSB at the widened deck’s
reported peak DNL transition. Across five offsets from 50 to 500 ns,
design-width peak INL spanned 0.4342–0.4424 ADC LSB at 125 °C and
0.06203–0.06447 at 27 °C (ngspice 47, open_pdks `f6eeac7`). Interactions
with reset and settling remain open. The campaign uses the design widths.
[Precision replay, raw logs and commands](records/20261206-130142-835b0a09.md)

To repeat the original three-temperature request, run this from the repository
root with the pinned PDK and ngspice installed.

```sh
source sim/env.sh
out=$(mktemp -d)
klt sim sim/cdac-array-transfer/testbench/klt/mc_zero.request.json \
  --backend local --pdk-root "$PDK_ROOT" -o "$out" --report-out "$out/report.json"
PYTHONPATH=sim/cdac-array-transfer python3 - "$out/report.json" <<'PYTHON'
import json, sys
from run_mc_klt import parse_report

with open(sys.argv[1]) as f:
    for row in parse_report(json.load(f)):
        print(row["temp_c"], row["index"], row["dnl"], row["inl"])
PYTHON
```
