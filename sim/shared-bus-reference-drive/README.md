# `sim/shared-bus-reference-drive/` — VREFP/VREFN behind a shared analog bus

Can the `VREFP` / `VREFN` reference be delivered over a **shared analog
bus** — a switch of at most 5 Ω (the published ceiling of "less than 5
ohms"), a bus capacitance and a bus-side source impedance — without moving
the converter's captured output codes, at every ratified PVT corner
(issue #836)?

## Why this campaign exists

It is the first action of the 2026-12-19 operator ruling on #836: the
shared-analog-bus route (route (iii) of
`docs/chipalooza/challenge-4-proposal.md` §7 item 11) was missing its
reference-drive campaign, and the ruling ordered it run so `VINP`/`VINN`/
`VCM` can fit a three-dedicated-pad slot **if** shared-bus reference
decoupling passes.

`sim/reference-drive-budget/` (#841) swept a **series resistance only** and
says so in its own README: it does not answer the shared bus beyond the
series term. As recorded there, 5 Ω is inside the 0-LSB tier at all nine
corners, but at `ff_27c_1.80v` and `tt_27c_1.98v` it *is* the 0-LSB budget,
so a switch at the published ceiling sits on the edge of that tier — and no
campaign had put a bus capacitance or a source impedance behind it.

**No value for the bus capacitance, the decoupling or the other projects'
loading is published.** `c_bus` and `r_src` are therefore swept axes, and no
swept value is a claim about the bus.

It produces **evidence only**. It changes no `spec/target-spec.md` row
(DRAFT until #1), chooses no route of §7 item 11 and files no exception.

## Cold start

One-time machine bootstrap is `docs/environment-setup.md` sections 1–3.
Then:

```
source sim/env.sh
python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --check-env
python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --record --backend batch
```

The documented corner-campaign invocation is:

    python3 sim/shared-bus-reference-drive/run_shared_bus_reference_drive.py --record --backend batch

Other modes:

| Mode | What it does |
|---|---|
| `--check-env` | resolve the PDK and exit |
| `--dry-run --workdir DIR` | write the deck + `klt sim` request and stop; no simulation |
| `--probe` | ONE unit (`tt`/27 °C/1.80 V) through `klt sim --backend local`, at `--probe-c-bus-f` / `--probe-r-src-ohm` (default `c_bus = 0`, `r_src = 195 Ω`, which is #841's `R_ref = 200 Ω` row and is compared against that record row) |
| `--record` | submit the whole grid (batch backend by default) and mint an evidence record |

`--c-bus-f`, `--r-src-ohm`, `--r-sw-ohm`, `--timeout-s`, `--hosts`,
`--wait-for-capacity`, `--capacity-retries` and `--backend` override the
sweep and the submission; `--supersedes` names the prior record of this
experiment a new one replaces. The grid defaults to `batch` even when
`KLT_SIM_BACKEND` is unset.

For a reused `--workdir`, the runner fingerprints the deck and request on
both dry runs and submissions. Matching inputs resume from `report.json`.
Changed inputs or an absent fingerprint cause the old report to be archived
as `report.stale-*.json` before the new inputs are written.

## What it measures

- **DUT**: `design/sar_adc_top.spice`, as committed — the whole converter,
  for the reason `sim/reference-drive-budget/` records: the reference
  current is the charge the whole array moves.
- **Stimulus**: `sim/full-conversion-transient/testbench/full_conversion_tb_fragment.spice`,
  read in place and used **verbatim** except for the two reference source
  cards. The clock (DR-006 worst case `f_clk = 12 MHz`), the reset, the five
  DC differential inputs, the `.tran` card and all 175 `.meas` cards are that
  campaign's own. Solver settings are DR-023's reference policy
  (`.options reltol=1e-4 method=gear`).
- **The only edit**: `VVREFP` / `VVREFN` are re-pointed from the die node to
  a drive node, and a three-element network is inserted between that node
  and the die, the same on both pads:

  ```
  VVREFP VREFP_DRV 0 DC {vdd_val}
  RSRCP  VREFP_DRV VREFP_BUS {r_src}     the bus-side source impedance
  CBUSP  VREFP_BUS 0 {c_bus}             the bus / decoupling capacitance
  RSWP   VREFP_BUS VREFP {r_sw}          the slot switch
  ```

  The source *instance* names do not move, so the fragment's own
  `.meas tran i_vrefp avg i(vvrefp)` cards still measure the current the
  source delivers. `VCM`, `VDD`, `VPWR` and `VGND` stay ideal at the die.
- **Observable**: the captured output code of each of the five inputs, read
  mid-`PH_EOC`, decoded by `sim/full-conversion-transient/run_conversion.py`'s
  own decoder.

### The switch is fixed; the bus is swept

`r_sw` is fixed across the swept rows. Its default is the published ceiling
of 5 Ω, and `--r-sw-ohm` accepts values in `(0, 5]`. The control row uses
`r_sw = r_src = 0` and `c_bus = 0`, the same ideal drive as
`sim/reference-drive-budget/`.

The swept grid is the product of two ladders, `c_bus` = 0, 10 pF, 100 pF,
1 nF, 10 nF and `r_src` = 0, 45, 195, 795, 3195 Ω, less the pairs excluded
below. The `r_src` rungs are #841's rungs minus 5 Ω, so the **`c_bus = 0`
column is that campaign's series sweep re-measured in this run** at
`R_ref = r_sw + r_src` — 5, 50, 200, 800 and 3200 Ω — and the record
cross-checks it row for row against that record's codes and source current.
Only matching rows with readable codes and valid phase timing in both
campaigns enter the comparison. The record and probe identify matching rows
with invalid captures separately from points absent from the reference grid.
That comparison checks the network wiring, and this is the bare
series drive every `c_bus > 0` row is compared with.

### Transient stimulus and grid selection

The window is the committed fragment's 6.3 µs: one discarded start-up
conversion (1000 ns from the first CLK edge) followed by one capture at
each of five input levels.

The grid selects pairs with `tau = r_src * c_bus <= 200 ns`, which fits at
least five nominal source-RC time constants into the discarded conversion.
In the isolated RC model, an initial perturbation decays to e⁻⁵ (about
0.7%) or less of its initial amplitude in that window. The request saves
neither bus-node voltage and includes no cycle-to-cycle convergence check.
The seven ladder pairs excluded by the grid rule are listed in the record.

| `c_bus` | `r_src` rungs not swept |
|---|---|
| 100 pF | 3195 Ω |
| 1 nF | 795, 3195 Ω |
| 10 nF | 45, 195, 795, 3195 Ω |

The upshot is that a column's top rung differs between columns, and a
right-censored cell is censored at *that column's* top rung — it is not a
statement that more capacitance tolerates less impedance.

### The control is per corner, not the ideal code

Every corner carries its own control row, and every delta is the code
difference from **that** row — for the reason `sim/reference-drive-budget/`
records. The full-conversion corner record `20261011-112119-188e94c` is
71–124 LSB off at `-0.78·V_REF` and 112 LSB off at `+0.78·V_REF` across
the ratified corners (the near-full-scale common-mode droop DR-021 proposes
to fix). Referencing the ideal code would charge that pre-existing defect
to the reference drive.
The cross-check against the full-conversion record compares readable codes
only when both captures have valid timing for all five inputs.

### Code movement at a rail

`+0.78·V_REF` reads `1023` in every control row of the committed grids (the
same DR-021 droop). An unchanged rail code prints **`pin`**. An inward
departure from either rail prints its signed delta and counts toward both
the tier budget and the first movement summary. A rail code cannot reveal
movement farther out of range.

`r_sw = 0` and `r_src = 0` are simulated as ngspice's own zero-resistor
floor (it rewrites a 0 Ω resistor to 1 × 10⁻¹² Ω with a warning), and
`c_bus = 0` is a literal 0 F capacitor — an open, for which ngspice raises
nothing — so the control row's topology is identical to every swept row's.

### Budget tiers, and what the capacitance changes

The runner grades a capture only when it and its corner's control have
readable codes and valid BUSY and sampling phase timing. For each swept
`c_bus`, the record reports the largest `r_src` whose codes move from the
control by at most 0 (**0 LSB tier**) or 1 LSB (**1 LSB tier**). The joint
budget takes the highest rung in the intersection of the usable corners'
passing sets. **Right-censored** marks a pass at the column's top rung.
**Non-monotone** marks a measured failure below a verified pass.
**None passes** means every swept rung has a measured failure. **Unknown**
means there is no verified pass and part or all of the column could not be
graded. A column can also show its highest verified pass alongside unknown
rungs. The summary
attributes a change in the joint budget to capacitance only when there is a
joint pass on one side and a measured tier failure on the other at the
higher impedance. Missing joint comparisons are reported separately. A
column can end at the selected ladder's top rung or at the RC grid bound.

Because `c_bus` is a second axis, the record also states what the
capacitance changes (`capacitance_effect()`). Every (corner, `r_src`) pair is
graded by its **bare series drive** — its `c_bus = 0` row — and then by the
`c_bus > 0` rows at the same `r_src`:

- **rescued**: the bare drive fails the tier and some `c_bus > 0` passes
  (the smallest such capacitance is named);
- **broken**: the bare drive passes and some `c_bus > 0` fails.

A pair the bare drive already passes is **never counted as rescued** — the
rule `sim/vcm-drive-budget/` records (issue #874). The record counts
comparisons with readable captures on both sides of the pair. With zero
readable comparisons, the capacitance effect is undetermined. The record
calls the effect non-monotone when the same corner and impedance change
grade twice as capacitance increases. Both sides
come from the same request, which records its batch jobs and their reported
PDKs.

## Execution: one `klt sim` request

The grid is expressed as a request, never as a loop over `ngspice`:

- the ratified 9-point one-at-a-time PVT star as `corners.process` ×
  `corners.temperature_c`, with `exclude` dropping the full-factorial points
  the star does not contain;
- the **supply as a `corners.params` axis** (`vdd_val`), not
  `corners.supply_v`, for the reason `sim/reference-drive-budget/`'s README
  records;
- `r_sw`, `c_bus` and `r_src` zipped against the supply in the same
  `corners.params` rows: per supply point, one control row then one row per
  swept pair.

The default grid is 9 × (1 + 18) = **171 units**. `options.save_vectors`
keeps only the signals the `.meas` cards read.

### Sharding

One unit is the same whole-ADC 6.3 µs transient as #841 (485 s measured for
`tt`/27 °C/1.80 V on an 8-vCPU host), so the shard sizing is that
campaign's own (`shard_count()`): `remote.hosts` is sized from the measured
runtime so that every shard fits the fleet's whole-job ceiling even run
serially, because a job killed at the ceiling loses every unit in it. The
default grid shards into 35 jobs.

Submission passes `--wait-for-capacity 600` (and sets
`batch.capacity_wait_s`), so a burst that meets `batch_no_capacity` waits
with backoff instead of failing the step, and adds up to
`--capacity-retries` (default 2) bounded re-submits to the **same batch
backend** for a refusal that outwaits the flag. A failed submit is reported,
never replaced by a local grid.

## What this testbench does **not** model

Read this before quoting any number from it.

- **A fixed switch resistance.** The swept rows use one selected value on
  each pad, up to the published ceiling of 5 Ω. The ideal-drive control
  uses `r_sw = r_src = 0` and `c_bus = 0`.
- **Two RC networks, the same on both pads.** No bond or trace inductance,
  no on-chip reference buffer, and no distinction between the two reference
  pads — whether `VREFN` would be a bus line or a ground return is not
  modelled.
- **Nothing else on the net.** No other load, no other project's switching
  activity, no high-frequency behaviour of a shared bus. The page's "should
  not be relied on for high-frequency analog signaling" is not answered
  here; only the RC terms of the bus are.
- **One transient input sequence.** Each input level has one measured
  conversion. The request includes no measurement of periodic convergence
  at a fixed input.
- **`VCM` and all four supply terminals stay ideal at the die.**
- **DC inputs** — five levels, one conversion each, plus a discarded
  start-up conversion. Not a dynamic input and not a Monte Carlo draw.
- **One conversion rate** — `f_clk = 12 MHz`, `f_s = 1 MS/s`.
- **Outward movement from a code rail** is invisible. The control at
  `+0.78·V_REF` is at the upper rail in all nine saved corners.
- **Neither cross-check is controlled for toolchain.** The
  `reference-drive-budget` record and the full-conversion record were
  produced under their own `open_pdks` commits, and this campaign submits
  from one host while the units execute on batch workers. The record names
  both PDK commits wherever it states a comparison, and names the
  disagreements as well as the agreements.

## Files

| Path | What it is |
|---|---|
| `run_shared_bus_reference_drive.py` | the runner: deck assembly, grid, request builder, report reader, per-column budgets, cross-checks, record writer |
| `records/` | dated, append-only evidence records; `records/LATEST` names the current one |
| `corners/<record-id>/` | that record's raw `klt sim` report, the request and the submitted deck |
| `netlist-snapshots/<record-id>.spice` | the assembled circuit body that run simulated |
| `sim/tests/test_shared_bus_reference_drive.py` | PDK-free unit tests (deck edits, grid and its time-constant bound, request shape, report reading, budget arithmetic, the rescue/broken grading, cross-check readers, record rendering) |

The runner imports `sim/reference-drive-budget/run_reference_drive_budget.py`
and reuses its DUT binding, fragment split, request conventions, pinned-input
rule, ideal-drive cross-check readers and shard sizing rather than copying
them; nothing in that module is modified by this one.

Records are **append-only**: a re-run mints a new record-id and points back
through **Supersedes**, never edits an existing one (`sim/README.md`).
