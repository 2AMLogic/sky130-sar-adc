# DR-031: Top-level LVS is graded with `klt lvs` `hints.short_nets` joining `GND` to `VGND` — the DR-012 substrate merge, asserted in the request, against the unmodified reference

- **Status**: accepted — ratified by operator ruling `r41-f05`
  (`/fleet:decide` round `20261212-r41`, posted 2026-12-13;
  [ruling](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7668086341))
  on PR #1272 at head `02d3e251`; that head merged 2026-12-14 as
  `15ed627f`. The EE key approved the head; the market key had not posted
  and the operator ratified without it. It fixes a grading method and no
  value. Only this Status bullet was rewritten after ratification
  (`spec/README.md`'s Status back-pointer carve-out); the rest of the record
  is the ratified text. #103's LVS criterion stays unchecked until the
  pinned-build signoff run of "Open items" exists.
- **Date**: 2026-12-10
- **Decided by**: Builder agent, issue #103 — proposed per the issue's
  2026-12-10 disposition (`r35-q04`, auto-selected under `--yolo`, not an
  operator ruling); the operator's approval of the PR is what ratifies it
- **Supersedes**: none. [DR-012](DR-012-analog-ground-pad.md) stands
  unedited: `GND` and `VGND` remain two ports, two pads and two drawn
  conductors. This record says only how LVS accounts for the merge DR-012
  itself records.
- **Superseded by**: (none while this record stands)
- **Related**: #103 (this decision, and the "Final signoff" remainder it
  leaves open);
  [the 2026-12-10 diagnostic](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-7578620845)
  and [the disposition that called for this record](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-7585241373);
  `layout/sar-adc-top/reports/20261203-015327-2ebfc40f/` (`reports/LATEST`:
  `lvs.json`, `lvs.request.json`, and the two netlists every figure below
  is measured on); `layout/sar-adc-top/README.md`, "Update (2026-10-14)" (the
  four-way probe that first isolated the merge);
  `layout/sar-adc-top/bin/run-flow.sh` step 7,
  `layout/sar-adc-top/bin/generate-lvs-reference.py`,
  `layout/requirements.txt`;
  [DR-010](DR-010-digital-supply-domain-partition.md),
  [DR-012](DR-012-analog-ground-pad.md),
  [DR-013](DR-013-analog-ground-mesh.md); #729, #734, #785 (what stands
  before a pinned-build signoff run), #121 (downstream sign-off);
  `2AMLogic/klayout-tools` `docs/cli/lvs.md` at `v0.10.0`
  ("`hints.short_nets_applied`"), `docs/design-evidence-tiers.md` T1 item 4,
  klayout-tools#9675.

## Context

Five of #103's six acceptance criteria are checked. The sixth, "LVS clean
against the netlist derived from `design/sar_adc_top.spice`", is not: on the
pinned flow `klt lvs` reports `mismatch` with **66 errors** (`reports/LATEST`,
`klayout-tools==0.6.0`: 49 `device.unmatched`, 9 `net.merged`, 8
`net.split`). Routing is not the cause — the same record finds every top-level
net where the interconnect table puts it, by unfiltered extraction. The cause
is a difference this bulk layout does not express. DR-012 keeps `GND` (analog
return) and `VGND` (digital return) as two nets in the schematic, two drawn
conductors and two pads, joined only off-die. In bulk sky130 the p-substrate
ties both to `cdac_array`'s own `VSS` terminal (its fourth port, on `GND` in
the schematic; a drawn substrate tap since DR-013). The flat extraction
therefore returns **one** net, `GND|VGND|VSS`, where the reference has
**two**, and a top circuit of 21 pins where the reference's has 22.

This repo has recorded the remaining mismatch as the `combine_devices`
scoping gap (klayout-tools#1878). The 2026-10-14 probe showed otherwise: flat
or hierarchical, a reference differing from the real one only by that one
merged net reached `match` with 0 errors. That was a **modified** reference,
which the operator's hold of 2026-10-17 (reaffirmed 2026-12-06) does not
accept: it waits for a supported method against the real one. The 2026-12-10
diagnostic, authorized for that question, found one.

### The 2026-12-10 diagnostic

**Inputs**, unmodified: the two netlists the `LATEST` record's own LVS
compared, in `layout/sar-adc-top/reports/20261203-015327-2ebfc40f/` at
`d60d60a0`.

- layout side, `sar_adc_top.extract.lvs.spice`, sha256 `fba43021b71a4ea8…` —
  the pinned 0.6.0 extraction after `restore-cap-device-class.py`
- reference side, `sar_adc_top.lvs-reference.spice`, sha256
  `65b2805f6683ecce…` — what `generate-lvs-reference.py` derives from
  `design/sar_adc_top.spice`: a 22-port `.SUBCKT sar_adc_top` with `GND` and
  `VGND` as separate ports

Both equal the hashes in that record's `lvs.json` `environment`. **The GDS
was not re-extracted**; these runs compare existing netlists.

**Request**: that record's own `lvs.request.json` plus one key — no
`devices` key, no second group, no other hint:

```json
{
  "schema": "klt.lvs.request/1",
  "engine": "klayout",
  "layout": { "netlist": "sar_adc_top.extract.lvs.spice", "top": "gen_compose_0" },
  "reference": { "netlist": "sar_adc_top.lvs-reference.spice", "top": "sar_adc_top" },
  "options": { "combine_devices": true, "flatten_reference": true },
  "hints": { "short_nets": { "nets": [["GND", "VGND"]] } }
}
```

**Tool**: `klt` 0.10.0 from PyPI (tag `v0.10.0`, commit `9152898a`) on
klayout 0.30.12, as `layout/requirements.txt` pins, and again on 0.30.13, the
version that build was tested against:

```bash
PDK=sky130A uvx --from "klayout-tools==0.10.0" --with "klayout==0.30.12" klt lvs probe.request.json --format json > probe.json
```

**Results**, all on the inputs above:

| run | klt / klayout | `hints.short_nets` | status | exit | devices lay/ref/matched | nets lay/ref/matched | pins lay/ref/matched | errors |
|---|---|---|---|---|---|---|---|---|
| `LATEST` record | 0.6.0 / 0.30.12 | none | `mismatch` | — | 1095/1095/1046 | 554/555/519 | 21/22/22 | 66 |
| control | 0.10.0 / 0.30.12 | none | `mismatch` | 3 | 1095/1095/1046 | 554/555/519 | 21/22/22 | 66 |
| **hinted** | 0.10.0 / 0.30.12 | `GND`+`VGND` | **`match`** | 0 | 1095/1095/1095 | 554/554/554 | 21/21/21 | **0** |
| control | 0.10.0 / 0.30.13 | none | `mismatch` | 3 | 1095/1095/1046 | 554/555/519 | 21/22/22 | 66 |
| **hinted** | 0.10.0 / 0.30.13 | `GND`+`VGND` | **`match`** | 0 | 1095/1095/1095 | 554/554/554 | 21/21/21 | **0** |
| hinted request on the pin | 0.6.0 / 0.30.12 | dropped | `mismatch` | 3 | 1095/1095/1046 | 554/555/519 | 21/22/22 | 66 |

The 0.10.0 control carries the same 66 errors as the `LATEST` record, entry
for entry. The author of this record re-ran the 0.30.12 control, the 0.30.12
hinted request and the 0.6.0 run on 2026-12-10 and got the same status,
counts and error entries; the 0.6.0 report was byte-identical to the
`LATEST` record's `lvs.json`. The 0.30.13 rows are the diagnostic's. No run's
outputs are committed; every row reproduces from the request and command
above (the control is the same command on the record's own
`lvs.request.json`; the 0.6.0 row uses `--from "klayout-tools==0.6.0"`).

**What the hinted `match` contains.** Its `mismatches[]` holds three entries,
all `severity: "warning"`, so `error_count` is 0:

1. `hints.short_nets_applied` — "merged 1 reference net group(s) (['GND',
   'VGND'] -> 'GND|VGND')", `dropped_devices: []`, and, in the tool's words:
   "this resolution was asserted by the request, not read from the reference
   netlist's own device values, so this dimension of the compare is not
   independently verified". **LVS did not check the join. The request told
   it to make it.**
2. `device.geometry_not_compared` — the MiM capacitor class is compared on
   `C` only; its secondary `A` and `P` take no part, 28 devices per side. The
   control carries the same warning.
3. `topology.flattened` — as in every run in the table, from
   `flatten_reference: true`.

The merged node corresponds as a pin pair, layout `GND|VGND|VSS` against
reference `GND|VGND`: 21 pin pairs in all, the reference's 22 ports folding
to 21 as the hint joins the two ground pins. The report's `hints_applied`
field stays `null`; the `mismatches[]` entry is the disclosure.

**The pinned build cannot express it.** On `klayout-tools==0.6.0` the same
request exits 3 with no `hints.short_nets_applied` entry. The key first
shipped in 0.7.0; 0.6.0 drops it with no error and no disclosure. Filed
as klayout-tools#9675 and closed the same day by #9691, which makes an
unknown key an application error — unreleased when this was written, so
0.10.0 still accepts one silently.

**Verified**, each against a named artefact: the `LATEST` verdict, counts and
input hashes (this tree); the 0.10.0 control and hinted results on klayout
0.30.12 and the 0.6.0 drop (the diagnostic, reproduced as above); the hint's
semantics (`docs/cli/lvs.md` at `v0.10.0`). **Not verified**: any
re-extraction of the GDS or DRC under a newer deck (#729); the hint on a
`klt` release from 0.7.0 to 0.9.2; the join itself, which is asserted.

## Decision

**"LVS clean against the netlist derived from `design/sar_adc_top.spice`" —
#103's remaining criterion, T1 item 4 — is met by a `klt lvs` run that
reports `status: "match"` with `error_count: 0` and satisfies all the
following conditions.**

1. **The reference is unmodified.** It is the netlist
   `layout/sar-adc-top/bin/generate-lvs-reference.py` derives from
   `design/sar_adc_top.spice` on that run — the 22-port `.SUBCKT sar_adc_top`,
   `GND` and `VGND` separate — compared as generated. Nothing is edited in
   the file to express the join.
2. **The layout side is the flow's own extraction** of the composed GDS on
   the repository's pinned build: `run-flow.sh` step 7,
   `--pin-source-cells`, and `restore-cap-device-class.py` for as long as
   that step is load-bearing.
3. **The request is the flow's request plus exactly one hint**: `options` as
   today, and `"hints": {"short_nets": {"nets": [["GND", "VGND"]]}}` — one
   group, those two names, no `devices` key, no other hint.
4. **The record shows the hint was applied.** Its `lvs.json` carries a
   `mismatches[]` entry of category `hints.short_nets_applied` naming exactly
   `['GND', 'VGND'] -> 'GND|VGND'`, with `dropped_devices: []`. Without that
   entry the report is the unhinted compare whatever its `status`: on 0.6.0
   the key is dropped with no error and no disclosure, and a `mismatch` read
   as a layout finding may be only a dropped hint.
5. **The join travels with the verdict.** The result is stated as a match
   modulo the asserted `GND` = `VGND` join. "LVS clean" unqualified, or "LVS
   clean against `design/sar_adc_top.spice`", overstates it: LVS did not
   verify that the two are one node.
6. **The ground pads reach distinct drawn conductors.** Check the same
   composed GDS used for the LVS extraction. Match the ERC and extraction
   reports' `provenance.input.content_hash`. Locate both top-level pad labels
   on their respective metal shapes and record their layers and coordinates.
   With the sky130 conductor/via stack and both grounds declared as supplies,
   require each pad to resolve to one island and require the two islands to
   be distinct. A missing pad, an unresolved label, or an
   `erc.supply_short` between the grounds fails this condition. Keep the ERC
   report with the run. The bridge control below demonstrates the check.
7. **The same `lvs.json` must report `power_connectivity.status != "mismatch"`.**
   Record the status and reason. For the plain-element SPICE reference the
   status is `unchecked` (inapplicable) because the ordinary LVS comparison
   already includes the power and ground pins. A missing status or a
   `mismatch` fails this condition even if the top-level status is `match`.

**What this record does not do.** It sets no number, edits no row, changes
no request file, supersedes no record, and does not check #103's criterion.
On the pinned `klayout-tools==0.6.0` point 4 cannot be met, so signoff waits
on #729 and the pin bump (#734, #785) and is a separate run record.

### Ground-pad bridge control (2026-12-11)

The December 3 extraction and the control ERC both identify
`sar_adc_top.gds` by SHA-256
`7f768bb1e1057db08cba2590a028e3ed0989556589f07848169f12ba4d2a9625`.
In its placed route cell the `GND` label lies on met4 at (101.5, 170) µm
and `VGND` on met5 at (18, −133.68) µm. A scratch copy adds a via4 at the
analog pad and a met5 wire to the digital pad. Its only overlap with existing
met5 is on the `VGND` rail. A drawn bridge bypasses the finite substrate
resistance between the returns.

| Input to `klt erc` | `GND` / `VGND` matched islands | `erc_status` | `erc_findings` |
|---|---|---|---|
| Recorded GDS | 1 / 1 | `clean` | Empty |
| Same GDS with the bridge | 1 / 1 | `violations` | One `erc.supply_short`, `net=GND`, `other_net=VGND` |

To reproduce from the repository root with the ERC pin (`klt` 0.8.0,
KLayout 0.30.12), use the graded supply spec for both inputs. The
`--findings-only` run exits 4 with a clean ERC result because it skips
antenna grading. It exits 3 for the short.

```bash
block=layout/sar-adc-top
gds="$block/reports/20261203-015327-2ebfc40f/sar_adc_top.gds"
spec="$block/erc-reports/20261021-104830-ddc1d72/erc-supply-spec.graded.json"
scratch=$(mktemp -d)
erc_env=(uv run --no-project --with-requirements layout/erc-requirements.txt)
"${erc_env[@]}" python - "$gds" "$scratch/bridged.gds" <<'PY'
import sys
import klayout.db as db

layout = db.Layout()
layout.read(sys.argv[1])
top = layout.top_cell()

def check_pad(name, metal, x, y):
    point = db.DPoint(x, y).to_itype(layout.dbu)
    area = db.Box(point, point)
    pins = top.begin_shapes_rec_touching(layout.layer(metal, 5), area)
    assert any(it.cell().name == "route__SAR_ADC_TOP_ROUTE" and it.shape().is_text()
               and it.shape().text_string == name and it.trans() * it.shape().text_pos == point
               for it in pins.each()), f"Missing pad label: {name}"
    shapes = top.begin_shapes_rec_touching(layout.layer(metal, 20), area)
    assert any((it.trans() * it.shape().polygon).inside(point) for it in shapes.each()), name

check_pad("GND", 71, 101.5, 170)
check_pad("VGND", 72, 18, -133.68)
top.shapes(layout.layer(71, 44)).insert(db.DBox(101.1, 169.6, 101.9, 170.4))
points = [(101.5, 170), (10, 170), (10, -133.68), (18, -133.68)]
wire = db.DPath([db.DPoint(x, y) for x, y in points], 1.6, 0.8, 0.8)
top.shapes(layout.layer(72, 20)).insert(wire)
layout.write(sys.argv[2])
PY
for input in "$gds" "$scratch/bridged.gds"; do
  report="$scratch/$(basename "$input").json"
  rc=0
  "${erc_env[@]}" klt erc "$input" "$spec" --top gen_compose_0 --deck sky130 \
    --findings-only --omit-antenna-tables --format json > "$report" || rc=$?
  case "$input:$rc" in "$gds:4"|"$scratch/bridged.gds:3") ;; *) exit 1 ;; esac
  jq '{erc_status, erc_findings, grounds: [.nets[] | select(.name == "GND" or .name == "VGND") | [.name, .matched_islands]]}' "$report"
done
```

## Alternatives considered

- **Keep the unhinted compare and wait for a tool change**, as the
  2026-10-17 hold did. Not chosen. Hierarchical extraction
  (klayout-tools#2722) was measured on 2026-10-14 and left the verdict at 67
  errors; the control above shows combine scoping (klayout-tools#1878) is
  not what separates this composition from a match. The cost of not choosing
  the hint is that #103 and the #121 sign-off stay open on a difference the
  tool can already express.
- **Edit the reference — merge or rename `GND` into `VGND` in the
  `.SUBCKT sar_adc_top` wrapper.** This is the "diagnostic reference" of the
  2026-10-14 probes; it also reached `match`. Rejected by the operator's
  hold: a modified reference is not "the netlist derived from
  `design/sar_adc_top.spice`". It also leaves the assertion where no report
  discloses it, in a file that no longer equals what the generator emits.
  The cost of not choosing it is one hint key in a request.
- **Edit the schematic so `GND` and `VGND` are one net.** Rejected: it
  reverses DR-010 and DR-012 — two pads, two drawn conductors, one off-die
  star point — takes the interface from 22 ports to 21, and re-opens the
  supply-return evidence that drives the four terminals separately
  (`sim/supply-impedance-sensitivity/`).
- **Isolate the analog ground with a deep n-well, so the layout has two
  nets.** Rejected in DR-012 and unchanged: it re-opens every closed
  sub-block layout and buys partial isolation.
- **`hints.layout_short_nets`**, the layout-side dual of this hint. Not
  needed: the layout side is already one net, so there is nothing to merge.
- **`hints.same_nets`.** Not applicable: it pairs a layout net with a
  reference net and cannot join two reference nets.
- **Grade on the `--abstract-cells` compare.** Not chosen. On the pinned
  build it is itself a `mismatch` (9 errors, same record), and where it
  reached `match` it compared a hollow reference with the macro internals
  removed — a modified reference again.
- **Close #103 on assembly and DRC and track top-level LVS separately.**
  Rejected: it moves the criterion instead of meeting it.

## Spec lines affected

**No row of `spec/target-spec.md` changes**, none is added, and no value
moves. What this record fixes is the method behind one requirement that file
states without a method — "What T1 (bronze) will require of this block": "LVS
match". At the top level that is read per Decisions 1–7. The tier's own item
4 (`docs/design-evidence-tiers.md` at `v0.10.0`) asks for `status: match`
against the item-1 netlist and a `power_connectivity.status` that is not
`"mismatch"`; it does not mention hints, and the hinted report's
`power_connectivity.status` is `unchecked`, which that item reads as "does
not apply".

- DR-010, DR-012 and DR-013 stand unedited, and so does #103's criterion
  text: the reference is still the netlist derived from
  `design/sar_adc_top.spice`.
- Port parity: no row is ported. `2AMLogic/gf180-sar-adc` states its top
  level as LVS-matched against its own netlist (`layout/README.md`); none of
  its record titles concerns LVS grading, and this record departs from none
  of them.

## Consequences

- **The method needs no layout, schematic, reference or tool change.** On
  the committed netlists the one hint takes the compare from 66 errors to 0,
  with `combine_devices: true` unchanged and the layout side still one flat
  circuit. The attribution `layout/sar-adc-top/README.md`'s "LVS
  device/topology blocker" sections carry — combine scoping as the open
  blocker — does not describe what separates this composition from a match,
  and needs a dated update (Open items). DR-012's `21/22/22` pin readout
  becomes `21/21/21` under the hinted compare; its explanation of the
  asymmetry still describes the unhinted one.
- **The hinted compare relies on a separate physical check.** Both ground
  pads map to the same node in LVS. The bridge control gives one island per
  name in both layouts. The cross-supply short finding distinguishes them.
- **The join is this repo's assertion, and holds only while the layout keeps
  it.** It rests on DR-012's extraction fact. A later layout that isolated
  the grounds would need the hint removed, or LVS would join a reference the
  layout keeps apart and could hide a real mismatch.
- **On a build that predates the key it fails silently, as a false
  failure.** 0.6.0 returns the unhinted `mismatch` for the hinted request
  with nothing to say the hint was dropped. This composition's unhinted
  compare does not match, so the failure is visible as a `mismatch` — but it
  would be read as a layout or tool defect. Decision 4 tells the two apart.
- **The tool documents this hint for another purpose**, resolving a
  mask-option reference. Its disclosure text says "mask-option state", which
  is not what was joined here; the facts it reports are right all the same.
  A later release could tighten the hint's validation, which is one more
  reason the signoff run checks Decision 4 on its own build rather than
  relying on this record's 0.10.0 measurement.
- **The `match` is narrower than the word suggests.** The MiM class is
  compared on `C` only, 28 devices per side. And `mismatch_count` is 3, not
  0, because warnings count there. The LVS grade also requires the power
  status in Decision 7.
- **It is a method, not a signoff.** The measurement is of the
  `20261203-015327-2ebfc40f` composition. #785 reports a different mismatch
  population (144) for a 0.8.0 run composed of stale children; whether the
  hint clears that composition is unmeasured. No committed record carries a
  hinted verdict. #103's criterion stays unchecked and #121 stays gated
  until the run record of "Open items" exists.

## Open items

- **The pinned-build signoff run** (#103's "Final signoff"). After #729 and
  the pin bump (#734, with #785's regenerated-children re-run), put the hint
  into `run-flow.sh` step 7's request, re-run the flow, and record the
  build, request, extraction, reference, disclosed join, same-GDS pad check
  and LVS verdict with its power status in a new run record that satisfies
  Decisions 1–7. This evidence belongs to the final signoff work in #103.
- **The MiM capacitors' `A` and `P`** are outside the compare.
  `options.compare_parameters` can name them; whether they then agree is
  untested. Owner: the signoff run.
- **The README's blocker attribution.** Owner: the signoff PR, as a dated
  update.
- **`klt` releases 0.7.0 to 0.9.2** carry the key but were not run on this
  design; 0.10.0 was. Owner: whichever release the pin lands on.
