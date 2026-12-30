# sim/ — harness and evidence-record format

This directory holds the simulation harness (`sim/harness/`, driven by
`sim/run_corners.py` and `sim/monte_carlo.py`), the testbenches it runs, and
the results those runs produce.

Results are **append-only evidence**: once a record is written it is never
edited or deleted. A re-run — even one that corrects a mistake — mints a new
record with a new ID; a correction references the record it supersedes rather
than overwriting it in place.

This convention exists because `CLAUDE.md` commits this repo to two rules that
need a concrete schema to be enforceable:

- **Verification is the product.** No claim without a testbench. PVT corners
  on every recorded result (see "Corner matrix run" below).
- **`sim/` results are append-only evidence.** Re-runs get new records;
  records are never edited or deleted.

Issue #1257 identified 161 files containing absolute paths into a builder's
home directory. The operator accepted these paths as historical, hygiene-only
artifacts. They identify a local account and directory layout and disclose
no credential, bucket or hostname.
Git history retains the original strings even if a later run supersedes a
record. Use repository-relative paths for files in this checkout. On pull
requests, CI scans changed record Markdown, `klt-sim/` artifacts, netlist
snapshots and files under `signoff/` for home-directory paths.
[DR-035](../spec/decision-records/DR-035-historical-host-paths.md)

## Provenance

Per `CLAUDE.md`'s "Harness bootstrap" rule, this format and the harness that
writes it are **ported from the sibling canaries rather than designed from
scratch**:

| Piece | Ported from | Commit |
| --- | --- | --- |
| Record format, `<record-id>` / `<corner-id>` schemes, append-only + `Supersedes` semantics, ADC-specific field groups | `2AMLogic/gf180-sar-adc` `sim/README.md` | `f613571aee5b80eff1eea37bdce9dfc88c5cf396` |
| `sim/run_corners.py` / `sim/harness/*` module split, `sim/toolchain.json` pin-check convention, `sim/env.sh` | `2AMLogic/gf180-sar-adc` `sim/` | `f613571aee5b80eff1eea37bdce9dfc88c5cf396` |
| sky130 PDK plumbing: `sim/pdk.json`, `sim/spiceinit`, `sim/xschemrc`, `docs/environment-setup.md` | `2AMLogic/sky130-bandgap` | `1f04e8524cc2d8c2c7154773749b1b2d3be2ce64` |

Divergences from those sources, each deliberate:

1. **The corner matrix is not fixed to a numeric list here.** `spec/target-spec.md`
   is DRAFT until issue #1 ratifies it, and `CLAUDE.md` forbids encoding an
   unratified spec value as a pass/fail threshold. So `sim/harness/corners.py`
   supplies only the *axis lists* that are properties of the PDK and of repo
   convention (which `.lib` process-corner sections exist; the canary-standard
   −40/27/125 °C and ±10 % default sweep); every testbench manifest states its
   own `nominal_supply_v` and its own checks. The "Corner matrix run" field
   below is normative on *what a record must state*, not on a specific numeric
   list. When #1 (and `spec/decision-records/DR-001-supply-flavor-scope.md`)
   ratifies the supply flavor, a manifest's `nominal_supply_v` is the single
   place that changes — no harness code does.
2. **A first-class Monte Carlo runner** (`sim/monte_carlo.py`) with a
   *mechanical* negative control. gf180-sar-adc's `sim/README.md` documents a
   Monte Carlo *record convention*; this repo also ships the runner that
   produces one, because ENOB / INL / DNL / offset are distributions rather
   than corner points. See "Monte Carlo records" below.
3. **`sim/harness/` is a Python package, not `sim/bin/corner-run.py`.**
   sky130-bandgap uses a single script; splitting the corner runner and the MC
   runner over shared `pdk`/`toolchain`/`testbench`/`measure`/`evidence`
   modules keeps the two runners from drifting apart in how they resolve the
   PDK or stamp a record. Stdlib only, no virtualenv, in both repos.

## Batch campaign submits go through one helper (issue #865)

A campaign whose corner grid is a `klt sim` request (`top-plate-cpar`,
`reference-drive-budget`, `shared-bus-reference-drive`, `input-drive-budget`,
`digital-partition`) builds its
own deck and request and decodes its own measurements — but the step in
between is **`sim/harness/klt_sim.py`**, not a per-campaign copy:

- `submit(request, outdir, backend=..., capacity_wait_s=...)` writes the argv,
  runs `klt sim`, reads the JSON report off stdout (or off stderr, where the
  client writes its error envelope), refuses an error ENVELOPE rather than
  reading it as zero corners, and caches `report.json` beside the request by
  default. A retry that uses the same report path reuses the saved result.
- **One fleet-capacity policy.** `--wait-for-capacity` (default 600 s) is
  passed on every submit that is not explicitly `--backend local`, per
  `CLAUDE.md`'s host rule: the Spot fleet is vCPU-budgeted, so a burst is
  refused with `batch_no_capacity`, and that refusal means "no capacity right
  now", never "the design failed". `capacity_retries=` adds a bounded
  client-side retry on top, for the client/runner pairings where the flag
  alone does not wait a refusal out (`digital-partition` uses it).
- `run_info(report)` reads run-level facts from **either** batch report
  shape — a one-job run's `environment.remote`, or a sharded run's
  `environment.remote.fleet[]` — and reports the executing PDK and simulator
  only when every shard agrees. Reading only the single-job shape is how a
  sharded record ends up reporting `job None`.
- `executing_environment(prov, info)` (issue #1094) turns `run_info()` into
  what a record's Environment block prints: the executing worker's PDK and
  simulator when every run reported both and they agree, otherwise the
  submitting host's pair; plus the two extras that say whose they are and the
  prose sentence that says the same. `info` is one `run_info()` dict or one
  per variant run. Block and prose are rendered from one dict, so a record
  cannot say the block names the SUBMITTING host while it stamps the
  worker's values, nor stamp one of the two from each.
- `copy_corner_logs(report, corners_dir)` (issue #1345) archives each
  unit's raw ngspice log out of the scratch artifacts dir into the
  evidence directory before the scratch context closes, and returns the
  sorted basenames a record's log inventory lists. The basename is the
  corner's `slug`, falling back to the source log's parent directory; a
  corner with no log artifact, or whose log is no longer a file, is
  skipped, and a log already archived at the target is kept as it is. The
  two sequencer campaigns had each carried a private copy.

The subprocess runner is injectable, so `sim/tests/test_harness_klt_sim.py`
exercises all of it without `klt`, the PDK or the fleet. That file's last test
class is a structural guard: it fails if a driver grows its own `klt sim` argv,
`SubmitError` or capacity-marker list again, which is how the four copies this
helper replaced had drifted to three different capacity policies (one of them
none at all).

## Record-writer tests stub provenance through one fixture (issue #914)

A record-writer unit test runs with no PDK and no ngspice, which it buys by
replacing `harness.evidence.resolve_provenance()` — the one step in a writer
that needs both — and redirecting the campaign module's `EXPERIMENT_DIR` into
a temp dir, so the test mints nothing under `sim/`. That replacement is
**`sim/tests/provenance_fixture.py`**, not a per-file copy:

- `make_fake_resolve(...)` returns the stub. Its filesystem side effects are
  the real `evidence.write_netlist_snapshot_text()` — the helper production
  `resolve_provenance()` itself calls — so the directories it creates, the
  snapshot it writes and the `records/<record-id>.md` path it returns are
  production behaviour. Only the four fields that need a toolchain to resolve
  (`record_id`, `netlist_sha`, `pdk_line`, `ng_version`) are faked, and each
  is overridable by keyword.
- `fake_provenance(module, tmp_dir)` is the context manager for the common
  case: it patches `<module>.EXPERIMENT_DIR` and `evidence.resolve_provenance`
  together with `mock.patch.object`, so the restore is not a `try:`/`finally:`
  pair re-typed at each call site.
- **One stubbed ngspice version.** `ngspice-46`, which
  `sim/tests/test_harness.py` asserts on directly — so that assertion pins the
  fixture's default. A test needing another version passes `ng_version=` and
  says why.

`sim/tests/test_provenance_fixture.py` covers the fixture (including that both
patched names are restored when the writer under test raises) and ends in a
structural guard: it fails if any `sim/tests/test_*.py` defines its own
`fake_resolve`, builds its own `evidence.ProvenanceInfo`, or rebinds either
name by hand. That is how the thirteen copies this fixture replaced had
drifted — twelve returned `ngspice-46` and one `ngspice-47`, on a field
nothing asserted on at that site.

## Quick start

```sh
python3 sim/run_corners.py --check-env        # toolchain + PDK pin check
python3 sim/run_corners.py --list             # available experiments
source sim/env.sh                             # export PDK_ROOT / PDK

python3 sim/run_corners.py <experiment> --record
python3 sim/monte_carlo.py  <experiment> --seed 1 --n 100 --record

sim/selftest.sh                               # the harness acceptance test
```

`--check-env` distinguishes its failure modes on purpose: exit **3** means a
tool or the PDK is simply *missing* (skippable on an unbootstrapped machine),
exit **1** means everything is installed but a pinned version *drifted* — a
real problem, because results from a drifted toolchain are not comparable with
the records already in this directory.

## Harness self-test experiments

Two of the experiment directories here are **harness proofs, not design
claims**, and neither will ever substantiate a spec row:

- **`harness-corner-smoke/`** — an ideal resistive divider (PVT-invariant
  control) plus a diode-connected `nfet_01v8` at a fixed 10 µA bias
  (process/temperature-sensitive probe). Its per-axis sensitivity checks prove
  the corner runner actually switches the `.lib` process-corner section, the
  `.temp` card, and `vdd_val` — independently, so a bug on one axis cannot
  hide behind a pass on another.
- **`mc-smoke/`** — one small diode-connected `nfet_01v8`, drawn N times at
  the `tt_mm` local-mismatch corner, with N deterministic draws at the plain
  `tt` corner as the negative control.

They exist because issue #2 stands the harness up *before* any ADC schematic
exists. Once a real testbench lands, it adds an experiment directory alongside
these and reuses the same two runners unchanged; these two stay as the
regression that proves the plumbing still works.

That exclusion is enforced, not merely stated: `sim/check_spec_coverage.py`
fails if either experiment is listed as the bench for a spec row, or if either
one's `tb.json` `claim` stops starting with `None` (see the next section).

## Spec-row coverage index (T1 item 9)

**Which spec row is addressed by which testbench, resting on which record, run
with which command:** [`sim/spec-coverage.md`](spec-coverage.md), generated
from [`sim/spec-coverage.json`](spec-coverage.json). Read that instead of
opening every directory here.

`klayout-tools/docs/design-evidence-tiers.md` item 9 grades three things no
single campaign owns — **completeness** (a bench for every claimed row, no
claim resting on prose), **cold start** (a documented invocation a third party
can run from `docs/environment-setup.md`), and **pinning** (the PDK revision
and tool versions each bench is claimed against). All three regress *silently*:
adding one more claimed spec row without its bench fails the item while every
individual campaign still looks green. So they are checked mechanically:

```sh
npm run check:spec-coverage      # part of npm run check:ci; no PDK needed
npm run render:spec-coverage     # regenerate sim/spec-coverage.md after editing the JSON
```

What the check enforces (each failure mode has its own unit test in
`sim/tests/test_spec_coverage.py` — a completeness check that cannot be made to
fail proves nothing):

- Every row of `spec/target-spec.md`'s **Target table** is indexed, with a
  status matching what the spec itself says. A newly-added spec row fails until
  it is indexed.
- Every row carrying a claim has **≥ 1 committed bench and ≥ 1 committed
  record**, and for numeric rows at least one of those records must cite
  `spec/target-spec.md` in its own **Claim** field — the index cannot attach a
  record to a row the record does not claim.
- The one class allowed to have no bench (`unbenched`) is allowed **only on a
  DRAFT row**, and only with a stated reason. Ratifying a row therefore
  mechanically obliges a bench for it. `Sample rate` and `Power` were the two
  rows in that state; as of issue #274 **no row is**, because the campaigns
  their stated reasons said were missing have since been run and are now
  indexed — `draft-informational`, the same class `ENOB` and `INL / DNL` carry,
  so the evidence is recorded without being graded against an unratified
  number. Neither row is thereby closed: see each row's `note` in
  `sim/spec-coverage.json`.
- A RATIFIED row with a bench and insufficient evidence to grade its full
  claim is `ratified-gap`. The index requires a `gap_owner` entry naming the
  tracking issue or decision record.
  The CDAC bench checks an ideal reference stimulus. Issue #1021 tracks
  the V_REF evidence gap. The five isolated CDAC levels supply no adjacent
  converter threshold measurements. The electrical `cu_elec` figure is a 500 ns
  charge-transfer observable, not a unit capacitance (the deck's MiM unit is
  corner-invariant), and has no ratified tolerance. The grading options for both rows are proposed in
  `spec/decision-records/DR-034-cdac-row-tolerance-decisions.md`.
- Each bench's **cold-start invocation** appears verbatim in the file the index
  says documents it, passes only flags/subcommands its runner actually accepts,
  and names the same script the record's own `Written by` footer names — so the
  documented command cannot drift away from the private one an agent ran. That
  last one is a question about the *file*, not about how a footer spells its
  path: a bare file name, cited from inside that runner's own experiment
  directory, resolves to exactly one script and is accepted (`same_runner()`).
- Every indexed record **pins** its PDK variant + `open_pdks` commit against
  `sim/pdk.json`, its ngspice major against `sim/toolchain.json`'s floor, and
  carries its DUT netlist SHA-256 (the per-record, xschem-side provenance —
  stage 2's rule that an xschem version difference is a warning while the
  netlist hash is the real pin).
- A single record that ran no simulation inside a SPICE campaign (a derivation
  or a text check) is declared in `non_spice_records` with a reason. It carries
  no ngspice or PDK pin and is left out of the ngspice provenance population. A
  record naming an `ngspice` version cannot be declared. Campaigns that never run
  ngspice are listed in `non_spice_campaigns` instead.
- The two harness proofs above are never counted, and any experiment directory
  that has minted records but appears nowhere in the index is reported as an
  **orphan** — a bench indexed by nothing is the same gap as a row benched by
  nothing.

What the check *cannot* tell you is whether a documented command reaches a
result on **your** machine: `sim/harness/toolchain.py` enforces a hardcoded
120 s ngspice timeout, and the `sar-sequencer-behavioral` transient exceeds it
on a host slower than the one that minted its records (#133). That is a runner
portability gap, not a gap in the evidence.

No spec *value* lives in the checker. Row names and statuses come from
`spec/target-spec.md`, the process-corner list from `sim/pdk.json`, and the
ratified corner row is checked by *shape* (every PDK process corner; three
points on each of the temperature and supply axes) rather than by a hardcoded
−40/27/125 or 1.62/1.8/1.98 — `sim/harness/corners.py`'s own docstring rules
out putting ratified spec numbers in harness code, and this check follows it.

## Directory / naming convention

```
sim/
  <experiment-slug>/                 # e.g. inl-dnl, enob-fft, comparator-noise,
                                     # mc-cdac-mismatch, harness-corner-smoke
    testbench/
      tb.json                        # manifest: netlist fragment, PVT axes,
                                     # measurements, checks
      <fragment>.spice               # SPICE fragment (devices/sources only)
    netlist-snapshots/
      <record-id>.spice              # frozen DUT netlist used for this record
    corners/
      <record-id>/
        <corner-id>.log              # raw ngspice output per PVT point
    mc-draws/
      <record-id>/
        draw_<i>_seed<n>.log         # raw ngspice output per Monte Carlo draw
        negctrl_<i>_seed<n>.log      # ... and per negative-control draw
    records/
      <record-id>.md                 # append-only summary record
```

- **`<experiment-slug>`** — short kebab-case name for *what is being
  verified*, one directory per distinct claim, not per run.
- **`<record-id>`** — `<YYYYMMDD>-<HHMMSS>-<short-git-sha>`, e.g.
  `20260813-143000-9f2a1cd`. Minted by `sim/harness/evidence.py`. The same
  `<record-id>` ties together the netlist snapshot, the raw logs, and the
  summary record for one run.
- **`<corner-id>`** — `<process>_<temp>c_<supply>v`, e.g. `ss_-40c_1.62v`,
  `tt_27c_1.80v`.
- **`testbench/`** is *not* versioned per record; it holds the current
  testbench. If it changes in a way that affects comparability across records,
  say so in the new record's note. (The per-record `netlist-snapshots/` copy
  and the netlist SHA-256 stamped into every record are what make a stale
  comparison detectable.)

### `tb.json` manifest

```jsonc
{
  "name": "<experiment-slug>",
  "description": "...",
  "claim": "spec/<file>.md#<anchor> — ... (or: None — harness self-test)",
  "netlist_fragment": "<fragment>.spice",
  "nominal_supply_v": 1.8,          // stated per testbench, never in harness code
  "supply_tolerance": 0.10,
  "temperatures_c": [-40, 27, 125],
  "process_corners": ["tt", "ss", "ff", "sf", "fs"],
  "measure": { "<name>": "<ngspice expression>" },
  "checks": {
    "<name>": {
      "min": 0.3, "max": 1.2,
      "min_spread_pct_by_axis": { "process": 1.0, "temperature": 3.0 },
      "max_spread_pct_by_axis": { "supply": 0.001 },
      "description": "why this check exists"
    }
  }
}
```

The fragment is a plain SPICE deck fragment (devices and sources only) that
refers to `{vdd_val}` for its supply. The harness prepends the `.lib` corner
include, `.temp`, `.param vdd_val`, and (for Monte Carlo) `.option rndseed`,
and appends the `.control`/`let`/`print` block built from `measure`.

`min_spread_pct_by_axis` is this repo's sharpest tool and deserves a note: it
asserts a measurement *must* move by at least some amount along a given PVT
axis. That is what catches the failure mode a corner runner is most prone to —
silently simulating typical everywhere while printing a plausible-looking
table. `sim/selftest.sh` stage 4 exercises exactly this (see below). The axis
keys of `min_spread_pct_by_axis` / `max_spread_pct_by_axis` are validated at
manifest load: an axis outside `process` / `temperature` / `supply` raises
`ValueError` rather than silently grading as if the floor were not there.

### Corner-grid shape (one-at-a-time, not full factorial)

`sim/run_corners.py` runs a baseline point plus, for each axis in turn, every
other value on that axis with the remaining two axes held at baseline. This is
precisely the set the per-axis sensitivity computation consumes, and a single
ngspice invocation against sky130's combined model library is dominated by
library load, not the simulation (~2.9 s per invocation measured on a
GitHub-hosted `ubuntu-latest` runner with the pinned toolchain, 2026-11-15,
`pdk-smoke` run 43718624521). A record
therefore states 9 points where a full grid would state 45, at no loss of
per-axis signal. A record whose claim genuinely needs corner *interactions*
(e.g. worst-case ss/−40 °C/low-supply simultaneously) must say so and run
those points explicitly — the OAT default is a cost choice, not a statement
that interactions do not exist.

## Summary record format

Each run writes one `records/<record-id>.md`. All records carry the base
fields; records substantiating a particular kind of claim also carry the
matching extension fields.

### Base fields

- **Record ID** — matches the filename and the `netlist-snapshots/` /
  `corners/` / `mc-draws/` subdirectory names.
- **Claim** — which spec parameter/line this record substantiates
  (`spec/<file>.md#<anchor>`), or an explicit "None — harness self-test".
  Until #1 ratifies `spec/target-spec.md`, a claim naming a draft row must say
  `pending #1`; a DRAFT value is never quoted as if settled.
- **Netlist provenance** — `schematic` (`design/...`) or `extracted`
  (post-layout, `layout/...`).
- **Corner matrix run** — the explicit (process, temperature, supply) points
  actually executed, with a count.
- **Statistical convention** — for Monte Carlo records; see below.
- **Result** — per-corner pass/fail plus an overall verdict.
- **Environment** — PDK variant + resolved open_pdks commit, ngspice version,
  harness version, git commit + branch + **dirty flag**, and the DUT netlist's
  **SHA-256**. Written by `sim/harness/evidence.py`; a record produced from a
  dirty tree says so rather than pretending otherwise.
- **Supersedes** — the prior `<record-id>` this record replaces, or `(none)`.

gf180-sar-adc's schema also lists *Timestamp / author* and *Links* as separate
fields. They are not separate fields here because the harness already carries
both structurally and a hand-typed copy could disagree with the machine-written
one: the UTC timestamp is the first two components of the `<record-id>`, the
author is the git commit in **Environment**, and the links are the
`corners/<record-id>/`, `mc-draws/<record-id>/` and
`netlist-snapshots/<record-id>.spice` paths that the same `<record-id>` names
by construction.

#### Subset-corner justification

A record may legitimately run fewer than the full matrix (a mismatch
distribution at nominal PVT only, a bounded sweep to keep runtime tractable).
That is allowed, but the record must **state which corners ran and why the
rest were omitted**. An unexplained subset is not a valid record.

#### Correction-supersession vs distinct-claim

`Supersedes` is only for a record that **replaces** a prior result for the
*same claim* (a correction, or a schematic → extracted re-run). A record
testing a *different* claim about the same DUT leaves `Supersedes` empty, even
when the two are closely related.

#### Every runner can set it, and that is checked (issue #502)

Because `Supersedes` is the *only* machine-readable statement of replacement,
a runner that writes a record but cannot populate it does not make the two
citation gates below **fail** — it makes them **stay quiet**, which reads
exactly like "the citation is fresh". That is how issue #498's re-runs went:
four of six new records could not say what they displaced, and the stale
citations had to be found by hand.

So every record-writing runner accepts `--supersedes <record-id>`, declared
from the one shared helper `harness.evidence.add_supersedes_argument()`, and
threads it to `harness.evidence.footer_lines()` on **every** write path it has
(a runner with a `--corners` or `--ratified-record` mode has more than one).
`npm run check:supersedes` (`sim/check_supersedes_capability.py`, in
`npm run check:ci`) enforces both halves and fails CI otherwise:

- a runner whose usage advertises `--record` but not `--supersedes`;
- a `footer_lines()` call site passing a bare literal `""`, which is
  indistinguishable from a forgotten flag — issue #498's actual bug, where
  `run_transfer.py` declared the flag and honoured it on only one of its two
  writers. A path that supersedes nothing *by construction* (the
  `diagnostics/` writers in `sim/full-conversion-transient/`) says so by name
  with `evidence.NEVER_SUPERSEDES` — same bytes in the record, but a
  deliberate and reviewable statement.

A write path whose supersession is a *fixed historical fact* (it displaced one
specific record once, and its record's **Supersedes** field narrates why) keeps
that narrative as the **default** of its `supersedes` argument, never as the
only value it can take — `supersedes = supersedes or <default narrative>` at
the top of the writer, with `--supersedes` still declared and threaded
(`sim/sampling-acquisition-settling/`, `sim/vcm-drive-budget/`; issue #513).
Omitting the flag reproduces the earlier bytes exactly; a re-run that displaces
a *different* record re-aims the pointer on the command line instead of editing
the runner. Those runners pass `add_supersedes_argument(..., extra_help=…)` so
`--help` says what omitting the flag actually writes there (a narrative, not
`(none)`).

## Monte Carlo records

`sim/monte_carlo.py` writes a record that additionally states:

- **Statistical convention** — the mismatch corner used (`<corner>_mm`), the
  **sample count N**, the **base seed** (draws use `seed, seed+1, …,
  seed+N−1`, so the exact draw set is reconstructible), and the fixed PVT
  point the draws were taken at.
- **Distributions** — per measurement: N, mean, stdev, min, max. A
  distribution, not a corner point; ENOB, INL, DNL and offset are statistical
  rows and a single number does not substantiate them.
- **Negative control** — N draws at the *plain* (non-`_mm`) corner with the
  same seed sequence, which must reproduce every measurement **exactly**
  (stdev == 0).

The negative control is the load-bearing part. sky130's per-instance mismatch
is gated by `MC_MM_SWITCH`, entered through the `_mm` `.lib` sections; at a
plain corner the `AGAUSS()` terms inside the device subcircuits are disabled,
so `rndseed` has no effect at all. A nonzero negative-control stdev therefore
means either mismatch leaked into the disabled corner or the measurement is
seed-sensitive for some unrelated reason — either way the accompanying
distribution is not trustworthy and the record is marked FAIL. Conversely a
zero-stdev control alongside a nonzero-stdev `_mm` distribution is direct
evidence that the spread reported is device mismatch and not harness noise.

When ADC statistical rows land, a Monte Carlo record also states:

- **Scope** — `mismatch-only` or `mismatch+process`.
- **Sigma level** — the sigma the pass/fail criterion corresponds to.
- **N justification** — why N is large enough for the sigma claimed.

## Statistical-row Monte Carlo campaigns (issue #29)

Issue #29 applies the Monte Carlo machinery above (proven by `mc-smoke`) to
the three statistical rows T1 item 6 names: ENOB, INL/DNL, and
comparator/ADC offset. Distinct from `mc-smoke` (a harness self-test) and
from issue #28's PVT corner campaigns (which validate the RATIFIED
deterministic rows — `V_REF`/LSB/`N`/CDAC sizing/comparator noise — against
process/temperature/supply, not mismatch): these records combine WITH that
corner evidence rather than substituting for it, per each record's own
"Statistical convention" / "Subset-corner justification" text.

- **`sim/top-plate-cpar/`** — CDAC top-plate parasitic capacitance `C_par`
  (issue #754): AC C(V) extraction on `TOP_P`/`TOP_N` in hold, leave-one-out
  composition, PVT plus MiM r+c corners, run through `klt sim`. Own runner
  (`run_top_plate_cpar.py`); see its README.
- **`sim/reference-drive-budget/`** — how much series source resistance the
  `VREFP`/`VREFN` pads tolerate before the captured codes move (issue #841).
  Like `top-plate-cpar` above this is a deterministic PVT campaign with its
  own runner rather than a Monte Carlo one, listed here because it is another
  campaign whose grid is a `klt sim` request: the whole
  `design/sar_adc_top.spice` driven by `sim/full-conversion-transient/`'s
  committed fragment, used verbatim except for an ideal source plus `R_ref`
  in series on each reference pad, with `R_ref` and the supply carried as
  `corners.params` axes. Every error is referenced to that corner's own
  `R_ref = 0` control row, never to the ideal code. Own runner
  (`run_reference_drive_budget.py`); see its README for what the testbench
  does not model.
- **`sim/shared-bus-reference-drive/`** — whether `VREFP`/`VREFN` can be
  delivered over a shared analog bus without moving the captured codes
  (issue #836): the same whole-`design/sar_adc_top.spice` deck as
  `reference-drive-budget` above, with each reference pad driven through a
  fixed 5 Ω switch (the published ceiling), a swept bus capacitance
  `c_bus` and a swept bus-side source impedance `r_src`, both carried as
  `corners.params` axes beside the supply. The `c_bus = 0` column re-measures
  that campaign's series sweep within the same request. The grid selects
  pairs with `r_src * c_bus` at most one fifth of the discarded start-up
  conversion. The captured codes describe the five-input transient
  stimulus. Each graded capture is referenced to its corner's own
  ideal-drive control row. The record also grades what the capacitance
  changes against the bare series drive, never counting a pair the bare
  drive already passes as rescued (issue #874's rule). Own runner
  (`run_shared_bus_reference_drive.py`); see its README.
- **`sim/input-drive-budget/`** — how much series source resistance the
  `VINP`/`VINN` signal-input pads tolerate while the sampling front end still
  acquires a new full-scale differential input inside the acquisition window
  (issue #847). The signal-input counterpart of `reference-drive-budget` above,
  and likewise a deterministic PVT campaign with its own runner rather than a
  Monte Carlo one, listed here because its grid too is a `klt sim` request:
  one submission of 9 corner units, each running 16 transient steps (2
  acquisition windows x 8 source resistances) against
  `sim/sampling-frontend/`'s DUT read in place, the only signal-path addition
  being one ideal source plus one series resistor per input pin. Every corner
  and window carries its own `R_source = 0` control row, and every budget is
  computed on the error relative to that row. It grades no spec row. Own runner
  (`run_input_drive_budget.py`); see its README for what the testbench does not
  model, and `records/LATEST` for the figures.
- **`sim/cdac-array-transfer/run_mc.py`** — Monte Carlo DNL/INL campaign.
  Extends #53/#28's deterministic 5-code transfer-curve experiment (same
  directory) with mismatch draws (`tt_mm`) over a larger, programmatically
  generated code set (`sim/cdac-array-transfer/gen_fragment.py`, verified
  byte-for-byte against the hand-authored 5-code fragment by
  `sim/tests/test_cdac_fragment_gen.py`) covering every major-carry
  transition — the textbook worst-DNL location for a binary-weighted CDAC.
  Reports max|DNL| / max|INL| distributions in ratified-LSB units, against
  the target-spec.md's DRAFT (not ratified) `<= 1 LSB` target row,
  informationally.
- **`sim/comparator-decision/run.py offset`** (existing driver, reused) —
  re-run at a CI-justified `N` (see each record's own N-justification
  field, computed by the same relative-standard-error formula
  `cdac-array-transfer/run_mc.py` uses) rather than issue #54's original
  N=16 first-pass. No ratified (or even DRAFT) numeric offset row exists
  in target-spec.md, so this stays a distribution-only characterization
  (no `klt yield` step — see that record for why a limit-less measurement
  cannot feed one).
- **`sim/enob-estimate/run_enob.py`** — a new experiment directory. A
  `behavioral-accelerated` ENOB estimate (sim/README.md's own Linearity/
  Dynamic-test methodology vocabulary) composing quantization noise
  (analytic), comparator input-referred noise (issue #28's ratified corner
  campaign, NOT re-simulated), CDAC-mismatch nonlinearity (this issue's own
  `cdac-array-transfer` Monte Carlo campaign), and kT/C sampling noise
  (analytic) in quadrature via the same `SNR = 6.02·ENOB + 1.76 dB`
  relationship `spec/dr-003-support/calc.py` already uses in the forward
  direction. Explicitly NOT a dynamic-test (FFT) measurement — see the
  script's module docstring for why a full-chip transient FFT campaign
  (needing a top-level testbench that does not exist yet) is out of scope,
  and the record's own "LIMITATIONS" field for what this estimate excludes.

### `klt yield` — machine-checkable yield evidence

Per `klayout-tools/docs/design-evidence-tiers.md` item 6, a statistical
row's machine-checkable evidence is a `klt yield` JSON report: yield
estimate + confidence interval + sample-size verdict + Cpk/sigma-to-spec
against the row's own limits. The records above invoke it directly
(`klt yield <sample-set.json> --format json`), writing the raw JSON report
under `sim/<experiment>/yield-reports/<record-id>.json` alongside a summary
table in the `.md` record. Because ENOB and INL/DNL are still DRAFT (not
ratified) target-spec.md rows, these `klt yield` invocations use the DRAFT
target values as an **informational** limit — explicitly labeled DRAFT
throughout, never presented as a pass/fail against a ratified line, per
`CLAUDE.md`'s "do not invent settled numbers to replace the drafts" rule.
Comparator offset has no numeric row at all (not even DRAFT), so it gets no
`klt yield` step — a limit-less measurement is a `klt yield` input error by
design, not a tool gap.

`klt yield`'s native `klt_yield_native` extension (the Rust statistics core
behind the yield/Cpk math) is not published as a prebuilt wheel — a fresh
`uv tool install klayout-tools@git+...` install (this repo's documented
`klt` install path) hits `the klt_yield_native extension is not installed`
until it is built from a `2AMLogic/klayout-tools` source checkout via
`maturin develop --release` inside `native/yield/` (matching the Python
interpreter `klt`'s own install actually runs on — a `uv tool install`
resolves its own pinned interpreter, which may differ from the system
default; `maturin build --release --interpreter <that interpreter>` plus
`uv pip install --python <that interpreter> <wheel>` handles the mismatch).
This exact packaging gap is already filed and tracked generically at
`2AMLogic/klayout-tools#1061` (closed `COMPLETED`, documents this same
build-from-checkout remediation) per `CLAUDE.md`'s friction protocol — this
record does not re-file it.

## ADC-specific extensions (ported from gf180-sar-adc)

Required only on records substantiating the corresponding kind of claim; kept
verbatim in intent from the ported source so the two ports read alike.

- **Dynamic-test (FFT) metadata** — on any FFT-derived claim (ENOB, SNDR,
  SFDR, THD): N samples (FFT record length); input frequency and the integer
  coherent bin (`f_in = bin · f_s / N`, `bin` coprime to `N`); window (`none`
  for coherent sampling — the preferred method — otherwise the window name and
  why coherent sampling was not used); sampling rate `f_s`. The repo's
  dynamic-test bench is `sim/full-conversion-transient/run_conversion.py
  --coherent-sine`. Its stdlib-only analyzer
  (`sim/full-conversion-transient/dynamic_enob.py`) excludes DC and uses
  the same `SNR = 6.02·ENOB + 1.76 dB` relationship as the
  `behavioral-accelerated` ENOB estimate, so the two can be compared
  directly.
- **Linearity methodology** — on any INL/DNL record, one of
  `full-<n>-code-ramp`, `reduced-code-set-major-carry`, `code-density`,
  `behavioral-accelerated`, followed by the exact code count / transition list
  / acceleration method used.
- **Noise methodology** — on any noise-budget record: `transient-noise` (with
  seed and a duration justification), `ac-based` (with integration bandwidth),
  or `both` (with how they were reconciled).
- **Characterization-record variant** — records that report *measured values
  under stated conditions* rather than pass/fail against a ratified line
  replace **Result** with **Measured value(s)** (each paired with its corner
  condition) and add **Data provenance** (`model-card-monte-carlo`,
  `foundry-documentation`, `literature-assumption-with-derating`, naming the
  specific source and any derating applied).

## Extracted vs schematic semantics

**Netlist provenance** states `schematic` or `extracted`. A post-layout
extracted re-run of an existing claim lives in the *same* experiment directory
with its own `<record-id>`, `Netlist provenance: extracted`, and a
`Supersedes` field, carrying the schematic-vs-extracted delta in its Result
section. The extracted record **appends alongside** the schematic one; it
never replaces or edits it.

## Stored evidence (artifact store, issue #717)

New runs can store their raw bytes (per-corner logs, netlist snapshot) in the
fleet artifact store instead of committing them:

    python3 sim/run_corners.py <experiment> --record --store

The bytes are staged in the git-ignored `sim/.work/`, stored with
`klt artifact put`, and only `manifests/artifacts/<experiment>-<record-id>.manifest.json`
plus the record (with a "Stored evidence" table of name, size and sha256 per
object) are written. The record keeps every field `check_spec_coverage.py` and
`report/generate.py --check` read (e.g. `DUT netlist sha256`); the raw files
are simply not under `corners/` / `netlist-snapshots/`.

**Fail closed.** With `$KLT_ARTIFACT_BROKER` unset, no `klt` with `artifact put`,
or an unreachable/refusing broker, the run exits nonzero before simulating (or,
if the store fails afterwards, with nothing written under `manifests/` or
`sim/`; the staged bytes stay in `sim/.work/`). There is no flag to commit the
bytes instead.

**Client.** `layout/requirements.txt` pins `klayout-tools==0.6.0`, which has no
`artifact` verb, and that pin is deliberately not bumped here. Use a separate
client at klayout-tools `7e3561f` or later (a venv inside your worktree, or
`uvx --from ...`), first on `PATH`; never a host-wide install. The broker URL
comes from the environment only.

Only `sim/run_corners.py` is wired so far. The Monte Carlo runner, the per-block
`run_*.py` writers and the `layout/*/bin/run-flow.sh` flows still commit bytes
(follow-up). Already-committed evidence is untouched (manifest-forward only).
Checks: `npm run check:artifact-manifests` (schema, `artifact:` URIs only, no
stored bytes also committed; it does not contact the broker) and
`klt artifact verify <manifest>` from a fleet worker.

## Append-only rule

`records/*.md` are never edited or deleted after creation, and neither are the
raw logs under `corners/` / `mc-draws/` or the snapshots under
`netlist-snapshots/`. This applies even to typo fixes: the append-only
guarantee is what makes `sim/` usable as an evidence trail, and "just fixing"
a record in place defeats it. Note that `.gitignore` carves `*.log` exceptions
for `sim/*/corners/**` and `sim/*/mc-draws/**` precisely so this raw evidence
is committed rather than swept up by the generic log-ignore rule.

### The mechanical gate (`npm run check:append-only`, issue #599)

`sim/check_append_only.py` enforces this rule in CI. It compares two committed
trees with `git diff --name-status -z --find-renames=100%` and fails if any path
that already existed in the base tree, and is protected, was modified (`M`),
deleted (`D`), renamed (`R`) or type-changed (`T`). A rename fails on its
source path even when the destination is outside the protected set. A rename
that also edits the file shows up as `D` + `A` and fails on the `D`.

The checker protects the repository-relative paths below. Each `<experiment>`
is one directory directly below `sim/`.

| Class | Path |
|---|---|
| Summary records | `sim/<experiment>/records/*.md` (direct children only) |
| Raw corner logs | `sim/<experiment>/corners/**` |
| Monte Carlo draws | `sim/<experiment>/mc-draws/**` |
| Frozen netlists | `sim/<experiment>/netlist-snapshots/**` |
| Diagnostics | `sim/<experiment>/diagnostics/**` |
| Run logs | `sim/<experiment>/runs/**` |
| Yield envelopes and samples | `sim/<experiment>/yield-reports/**` |
| Stored-evidence manifests | `manifests/artifacts/<name>.manifest.json` (direct children only) |

The six artifact directories are protected recursively, with no extension
filter. Each stored-evidence manifest identifies the bytes kept in the
[artifact store](#stored-evidence-artifact-store-issue-717). The policy
constants at the top of `sim/check_append_only.py` define these path rules.

**Not protected:** `records/LATEST`, which is meant to move (see the next
section). There is no `LATEST` exemption inside the artifact directories.
Experiment READMEs, `testbench/`, runner and harness sources, `sim/pdk.json`,
the spec-coverage files, `sim/tests/` and `docs/characterization-report.md`
are also outside the gate. This gate covers **simulation evidence only**.
`layout/<flow>/reports/` and `erc-reports/` follow their own append-only
convention, and `signoff/` is deliberately regenerated, but this gate does not
check either of them.

**Allowed:** additions, including a record that a branch adds and then edits
again before merge (it is absent from the base tree), `records/LATEST` moves,
and renaming an unprotected file into a new protected path. The checker treats
a Git copy (`C`) as an addition because the source stays intact.

**Correcting a result:** mint a new record whose **Supersedes** field names the
record it replaces (`--supersedes` on every runner, see
`sim/check_supersedes_capability.py`). The characterization report check
(`sim/report/generate.py`) looks for a sibling record whose **Supersedes**
field names a cited record to detect stale citations; for a simulation flow
that publishes `records/LATEST`, the proposal's Section 4 citation check
(`docs/chipalooza/check_proposal_citations.py`) compares cited record IDs
against that pointer (see the next section). The gate has no override flag.

**Which trees are compared.** Only committed trees are checked. Staged and
unstaged changes are not, so commit before running it, or compare them some
other way.

| Invocation | Base | Head |
|---|---|---|
| Local, no flags (`npm run check:append-only`) | `git merge-base origin/main HEAD` | `HEAD` |
| `--base REV` / `$APPEND_ONLY_BASE` | `REV`, compared directly | `--head` / `$APPEND_ONLY_HEAD` / `HEAD` |
| `--merge-base-of REV` / `$APPEND_ONLY_MERGE_BASE_OF` | `git merge-base REV <head>` | same |
| CI `pull_request` | merge-base of the PR base SHA and the PR head SHA | PR head SHA (not the synthetic merge commit) |
| CI `push` to main | `github.event.before`, directly | `github.sha` |
| CI `merge_group` | `merge_group.base_sha`, directly | `merge_group.head_sha` |
| CI `schedule` / `workflow_dispatch` | local default | `HEAD` |

CLI flags take precedence over the environment variables. The CI workflow sets
the variables per event, so `check:ci` invokes the checker once. Comparing the
trees before and after a push covers the whole push, including evidence lost
in a history rewrite. When `HEAD` matches `origin/main`, the local default
compares a commit to itself and reports that it checked no history.

The script never fetches. A revision that does not resolve, an all-zero base
(a branch-creation push), a missing merge-base, a merge-base request in a
shallow clone, an empty `APPEND_ONLY_*` variable, or any git failure exits
nonzero (exit 2) with a diagnostic. An unrecognised Git status or malformed
diff output also exits 2. A change to existing protected evidence exits 1.
CI checks out with `fetch-depth: 0` to supply the history. The checker and
`sim/tests/test_append_only.py` run locally with Python and Git.

## The `records/LATEST` pointer (issue #405)

Some experiment directories publish a `records/LATEST` file: one line naming
`<record-id>.md`, the record that flow's own runner script most recently
wrote. `docs/chipalooza/check_proposal_citations.py` (this repo's citation
gate) resolves "the current record" of a `sim/` flow from this pointer: any
Section 4 table row of `docs/chipalooza/challenge-4-proposal.md` that cites
only a *stale* stamp of a pointer-publishing flow fails the gate (check 3),
and a flow that publishes no pointer is silently excluded from that check
instead — a smaller, honestly-stated gap rather than a false pass, gated in
turn by that document's own check 18/25 coverage census.

**Convention, identical for every publishing campaign** — do not invent a
per-campaign variant:

- The pointer is written by the runner's own record-writing code, in the same
  function and at the same moment it writes `records/<record-id>.md`, through
  the one shared harness helper — never a hand-rolled `LATEST` write (issue
  #482), e.g. `sim/sequencer-logic-delay/run_sequencer_logic_delay.py`:
  ```python
  record_path.write_text("\n".join(lines) + "\n")
  evidence.write_latest_pointer(EXPERIMENT_DIR, record_id)
  ```
  `evidence.write_latest_pointer()` owns the pointer's path and its exact
  one-line `<record-id>.md` payload, so a new campaign bootstrapped by copying
  a sibling runner cannot drift from this convention. It deliberately does not
  create a missing `records/` — every caller writes its record there first.
- A flow whose runner mints records through more than one code path (e.g. a
  single-corner mode and a `--corners` full-grid mode) writes `LATEST`
  unconditionally at **every** successful record-write site, so the pointer
  always names whichever record that flow's runner most recently produced —
  it is never hand-maintained.
- Like `records/*.md` itself, `LATEST` is a build artifact of a real run, not
  authored by an agent; a freshly-added `LATEST` for a flow with pre-existing
  records is backfilled by literally re-running that flow's own runner where
  that is cheap (as `sim/enob-estimate/run_enob.py` is — no ngspice), or, when
  a live re-run is genuinely infeasible on the host at hand (as a `--corners`
  9-point PVT sweep can be — see `sim/selftest.sh`'s own note on issue #133's
  slow-host timeout), by naming the flow's actual most-recently-written
  *existing* record, i.e. exactly the value the runner's own selection rule
  above already implies. Either way the value is never an arbitrary or
  invented stamp.

**Which campaigns publish a pointer, and why two `sim/` campaigns
deliberately do not.** As of issue #405, every `layout/` flow and every
`sim/` campaign publishes `records/LATEST` **except** `sim/comparator-decision`
and `sim/cdac-array-transfer`. A pointer means "this tree has exactly one
record that is *the* current one for whatever it's cited for" — true for a
campaign whose records form a single supersession lineage (each later record
either replaces an earlier one via **Supersedes**, or is a distinct-but-
unambiguous re-run cited from exactly one place), and **false** for a
campaign whose records are genuinely several *distinct, non-superseding*
claims about the same DUT (`Supersedes: (none)` on each, per "Correction-
supersession vs distinct-claim" above) that different document rows cite
*separately*. Minting a single tree-wide pointer for the second kind forces a
false "superseded" reading on whichever row's citation the pointer does not
happen to land on — not a freshness bug the citation gate should report, but
a modeling mismatch between "one pointer per tree" and "more than one current
claim per tree". Two `sim/` campaigns are in that second class, for two
different reasons, both discovered/confirmed empirically rather than assumed:

- **`sim/comparator-decision`** mints records in several distinct modes
  (`noise`, `kickback`, common-mode trace, node trace — see `run.py`'s own
  mode dispatch) that measure different quantities. Section 4's comparator
  input-referred-noise row and Kickback row correctly cite different current
  records of this flow; a `kickback` record does not supersede a `noise`
  record, so no single `LATEST` could serve both rows.
- **`sim/cdac-array-transfer`** looks single-mode at first glance (one
  `run_transfer.py` plus one Monte Carlo companion, `run_mc.py`, sharing one
  `records/` tree) but is not: its four committed records are a ratified
  V_REF/LSB structural-and-functional check (cited alone by the `V_REF` row)
  and two INL/DNL Monte Carlo scorings against two different DRAFT target
  candidates (cited together by the `INL / DNL` row) — three distinct claims,
  none superseding another. Issue #405 set out to mint this flow's pointer
  alongside `sim/enob-estimate`'s and `sim/sar-sequencer-behavioral`'s (all
  three were filed as "single-mode, unambiguous"); implementing it showed
  `sim/cdac-array-transfer` shares `sim/comparator-decision`'s ambiguity
  along a different axis (per-claim rather than per-mode), so it stays
  pointerless too rather than being forced into a shape it does not have.
  `sim/enob-estimate` and `sim/sar-sequencer-behavioral` really are
  single-current-record (each cited from exactly one Section 4 row) and now
  publish `records/LATEST`.

Resolving either exception the "clean" way — a per-mode/per-claim pointer
convention (e.g. `records/LATEST-kickback`), or splitting the tree into one
experiment directory per measured quantity — is a deliberate change to this
convention and to the citation gate's own resolution rule, not a documentation
fix; it is out of scope for issue #405 and any future issue doing it should
say so explicitly rather than mint a pointer that silences one of these two
flows' rows by accident.

**Docs prose citing a record must name the pointer in the same bullet.**
Where `README.md` or `docs/ROADMAP.md` cites a
`sim/<campaign>/records/<stamp>.md` record in a top-level bullet, that bullet
must also name that campaign's `records/LATEST` pointer, and at least one
stamp the bullet cites must be what the pointer resolves to — informational
or superseded records may be cited additionally (this is
`docs/citation-gate.md` check 3's shape), campaigns publishing no pointer are
exempt, and `layout/<block>/reports/` citations are out of its scope. The
gate is `sim/tests/test_doc_pointer_claims.py`: a bullet citing only a stamp
id fails `npm run test:unit`, so "the newest record" prose cannot go stale
silently. Issue #974 was filed on exactly that defect — `docs/ROADMAP.md`'s
Conversion bullet named a record id and never the pointer — and PR #973's
hand correction is the shape this convention now imposes mechanically.

## The aggregated characterization report (issue #30)

`records/*.md` are the append-only evidence trail; `docs/characterization-
report.md` is the **aggregated, generated artifact** that ties every
`spec/target-spec.md` Target-table row (including DRAFT/unratified/
unmeasured rows -- coverage is stated honestly, not just the rows that
pass) to the specific record(s) its verdict rests on, per
`klayout-tools/docs/design-evidence-tiers.md` T1 item 8.

- **Generator**: `sim/report/generate.py`, driven by the row-to-citation
  data in `sim/report/manifest.py`. Every citation's `Record ID`,
  `Overall`/`Statistical convention`/`Measured value(s)`, `Corner matrix
  run`, and `Supersedes` fields are re-extracted from the cited record file
  at generation time rather than hand-transcribed, so the report cannot
  silently drift from what a cited record currently says.
- **Mechanical freshness**: `sim/report/generate.py --check` (wired into
  `npm run check:report`, part of `npm run check:ci`) regenerates the
  report in memory and fails if it differs from the committed
  `docs/characterization-report.md`, if a cited record path no longer
  exists, or if any cited record has been superseded by a sibling record in
  the same `records/` directory (via that sibling's own **Supersedes**
  field) -- see `find_superseding_sibling()`/`check_freshness()` in that
  module.
- **Regenerate after any evidence change**: `python3 sim/report/generate.py
  --write`, then re-run `--check` before committing.
- This report records no operator grant; see its own "No-grant statement"
  section.
- **Digital partition (issue #619)**: the digital half of T1 item 8 (Fmax,
  power and area across the corner set) is rendered by the same generator into
  its own document, `docs/characterization-report-digital.md`, from
  `sim/digital-partition/runs/<record>/campaign.json` (the record `records/
  LATEST` names). `--check` additionally fails if the partition's netlist text
  (the `sar_sequencer` subcircuit + top-level standard-cell glue in
  `design/sar_adc_top.spice`) or the routed DEF/GDS / composed placement the
  area was derived from changed without a regenerated campaign. With no record
  minted the document says the characterization is absent. The generic
  envelope `signoff/evidence/digital-characterization.generic.json` is written
  only by `python3 sim/report/generate.py --write-envelope`, which refuses
  unless the campaign meets the checklist. See
  [`sim/digital-partition/README.md`](digital-partition/README.md).

## Summary plots (`docs/plots/`, issue #835)

The published Chipalooza brief asks that "simulation results should be
summarized in plots, not raw data", while also requiring the raw data stay
reproducible. This directory's append-only convention over-meets the second
half; `docs/plots/` is the first half. The plots are rendered **from evidence
that is already committed** — no run, no network, no display — by
`sim/report/plots.py`.

```bash
# Regenerate (needs the pin; see sim/report/plots-requirements.txt)
python3 -m venv .venv-plots
.venv-plots/bin/pip install -r sim/report/plots-requirements.txt
.venv-plots/bin/python sim/report/plots.py --render

# What is plotted, and from what
python3 sim/report/plots.py --list

# The gate CI runs (stdlib only, no matplotlib needed)
python3 sim/report/plots.py --check
```

### The three decisions, recorded

1. **Location: `docs/plots/`, regenerable, outside every evidence gate.** A
   plot is a *derived view* of evidence, never evidence: it is overwritten on
   regeneration and is not cited by `signoff/block-manifest.json`.
   `sim/check_append_only.py` protects `sim/<experiment>/records/*.md` and the
   `corners` / `mc-draws` / `netlist-snapshots` / `diagnostics` / `runs` /
   `yield-reports` artifact directories; `docs/plots/` is outside that set (the
   same way `docs/characterization-report.md` is), so a re-render can never
   churn an evidence hash. **No plot is ever written inside a `records/` tree.**
2. **Format: SVG**, written head-less with `svg.fonttype = "none"` — reviewable
   text with greppable labels, not an opaque binary diff.
3. **Gate: input-hash staleness, stdlib only.** `--render` records, per figure,
   the SHA-256 of every committed file it read, of `sim/report/plots.py`, and
   of the SVG it wrote, into `docs/plots/manifest.json`. `--check` re-hashes
   those and fails on a mismatch, on a committed SVG no manifest entry claims,
   and on a manifest entry with no file. It is reached from `python3
   sim/report/generate.py --check` (`npm run check:report`, part of `npm run
   check:ci`), so it needs no new `package.json` script and no CI dependency.

   `--check` deliberately does **not** re-render and compare bytes. SVG output
   is not expected to be stable across matplotlib and font versions, so a
   byte-comparison gate would need matplotlib pinned into CI and would still be
   fragile. (Within one matplotlib version output *is* byte-stable — a fixed
   `svg.hashsalt` and `metadata={"Date": None}` — so a second `--render` on an
   unchanged tree leaves `git status` clean.)

### The second half of the gate: provenance cross-checks

Hashes alone only prove nothing moved. Each loader also re-derives, from the
raw artifact, a number the **record** states in prose, and fails if the two
disagree — the coherent-sine FFT's SNDR/ENOB/SFDR/spur bin, the transfer
bench's per-corner minimum adjacent-code gap, the Monte Carlo max|INL| *and*
max|DNL| mean/stdev/min/max. Those loaders are stdlib-only, so `--check` runs
them too, and
`--check` additionally fails if a figure's source record has been **superseded**
by a sibling (the same `Supersedes` read `sim/report/generate.py` does). A
figure therefore cannot keep asserting a record's authority once that record's
own numbers stop reproducing, or once a later record replaces it.

Every figure prints its source **Record ID** and the record's own corner set /
statistical convention onto its own face, so a plot cannot outlive the PVT
context it was measured in, and a DRAFT row's figure says DRAFT.

A number a record states with a particular estimator is drawn with **that**
estimator, and every σ a figure prints names which one it is. The CDAC Monte
Carlo σ values are the *population* ones `sim/cdac-array-transfer/run_mc.py`
prints into the record's own table (`statistics.pstdev`), not the sample (n−1)
values the campaign's `klt yield` report carries; the ENOB figure's σ is the
yield report's sample (n−1) value, because that record states no σ of its own.
Both are labelled on the figure, so the two conventions cannot be read as one.

### What is plotted

| Figure | Spec row | What it shows |
| --- | --- | --- |
| `enob-distribution.svg` | ENOB | per-draw achieved ENOB (N=40) against the DRAFT lower limit |
| `cdac-inl-distribution.svg` | INL / DNL | per-draw worst-case \|INL\| and \|DNL\| (N=40, one panel each) against the DRAFT ±1 LSB target |
| `cdac-transfer-spot-check.svg` | Sampling cap | measured differential level at each of 5 codes, all 9 corners, plus the per-corner monotonicity margin |
| `bit-trial-settling-corners.svg` | Sample rate | worst-case `t_settle_99%` per corner against the DR-006 phase budget |
| `coherent-sine-spectrum.svg` | ENOB | single-sided spectrum of the captured 32-code record, measured vs ideal quantizer |

The exact inputs of each figure — its source record and every raw file it
reads — are pinned per figure in the committed manifest
[`docs/plots/manifest.json`](../docs/plots/manifest.json), which is the copy
`--check` actually gates; `python3 sim/report/plots.py --list` prints the same
from the rendering configuration. This table deliberately does not repeat the
record IDs or draw-log paths: a hand-maintained second copy of them here went
stale the moment a source record was superseded (#1010).

Both CDAC Monte Carlo series are re-derived from that campaign's own 40
committed raw draw logs (paths pinned in the manifest) by its own
`run_mc._parse_draw()` — the same pure parser `run_mc.reanalyze_from_logs()`
and `sim/enob-estimate/run_enob.py` use, and the same computation that minted
the record's table. Those logs, that parser and `sim/harness/measure.py` are
hashed inputs of the figure, so a change to any of them fails `--check`. The
campaign's `klt yield` report supplies only the DRAFT limit, the empirical
yields and their Clopper-Pearson intervals; its persisted `samples` path is a
scratch file, which costs the figure nothing because the per-draw values are
not read from it.

Deliberately **not** plotted:

- **Linearity from the 5-code transfer bench.** That record states DR-003
  defers the formal DNL/INL budget to the Monte Carlo campaign; the transfer
  figure plots measured levels and the monotonicity margin only, and says so on
  its face.
- **Anything needing a new run.** A candidate with no parseable committed
  source is listed here as not plotted, never filled in by simulating.

Rendering is **not** a CI dependency: matplotlib is pinned in
`sim/report/plots-requirements.txt` and installed by whoever regenerates. CI
only runs the stdlib `--check`.

## The harness acceptance test (`sim/selftest.sh`)

`sim/selftest.sh` is the harness's own gate, wired into `npm run check:ci`:

| Stage | What it proves | Needs PDK? |
| --- | --- | --- |
| 1/4 | the `sim/tests` unit suite -- all of it, not just `sim/harness/*`: that directory is the repo's only unittest root | no |
| 2/4 | toolchain + PDK pin match `sim/toolchain.json` | — |
| 3/4 | `harness-corner-smoke` PVT run and `mc-smoke` Monte Carlo run (incl. its negative control) both pass end to end | yes |
| 4/4 | **negative control**: re-running `harness-corner-smoke` with `--sabotage-corners` (the process-corner `.lib` section forced to `tt`, everything else untouched) must **FAIL** its process-axis sensitivity floor | yes |

Stage 1 is where `npm run check:ci` runs the unit suite — the only place it
does, since issue #889 removed the chain's second, identical run via
`npm run test`. The PDK-gated `pdk-smoke` job also invokes
`./sim/selftest.sh --require-pdk` directly rather than `check:ci`, so this
stage is that job's only unit-suite run as well, and the suite's only CI run
on a machine that has ngspice. `sim/tests/test_check_ci_unit_suite_once.py`
holds both facts.

Stage 4 is the one that matters most. Stages 1–3 can all pass while the corner
runner silently simulates typical everywhere — every number would look
plausible and every downstream record would be worthless. Stage 4 is the check
that a pass means something.

On a machine without ngspice or the pinned PDK, stages 3–4 **skip** (exit 0
with a loud SKIP) so headless CI stays useful; `--require-pdk` turns that skip
into a failure, and `--quick` stops after stage 2. A *drifted* toolchain never
skips — it fails.

Stage 2 distinguishes drift from a warning by asking which tool the evidence
depends on. ngspice below the pinned floor, or a different open_pdks commit,
is **fatal**: every number under `sim/` comes out of ngspice reading the PDK
model library, so those make records incomparable. A differing **xschem**
version is a **warning**: xschem only turns a schematic into a netlist, and
each record already pins the exact netlist it ran by SHA-256, so the drift is
reported and recorded without blocking a PVT run.

Runtime: the default run is 17 ngspice invocations, dominated by sky130
model-library load (largely independent of the circuit). Measured on a
GitHub-hosted `ubuntu-latest` runner with the pinned toolchain
(2026-11-15, `pdk-smoke` run 43718624521): the 17-invocation simulation
stages took ~49 s (≈2.9 s per invocation) and the whole script 73.9 s,
24.9 s of which is the stage-1 unit suite. This repo defines no
"reference host" — the only formal reference is `sim/toolchain.json`'s
version pins, which that run satisfies — so attribute any runtime figure
to the hardware and date it was measured on. `--full` runs the complete
corner grid and a larger Monte Carlo N and is meant as a deliberate
periodic deeper pass. On a runner without ngspice or the PDK it costs
seconds.

## Bootstrap smoke test

`sim/smoke_test.spice` and `sim/smoke_test.ngspice.out` are the committed
output of the one-off xschem → ngspice bootstrap described in
`docs/environment-setup.md` §4 (netlisted from `design/smoke_test.sch`, a
throwaway resistor divider with no design content). They are kept as the
first, simplest proof that this machine's toolchain resolves sky130 models at
all — the same artifacts `2AMLogic/sky130-bandgap` commits for the same
reason. The generated netlist carries the absolute PDK path of the machine
that produced it; that is a property of xschem's netlister and is exactly the
provenance detail the file is here to record.
