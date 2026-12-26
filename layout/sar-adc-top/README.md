# layout/sar-adc-top/ — top-level SAR ADC layout assembly (issues #103, #401)

Top-level routing/assembly of the four sub-block layouts (`layout/sampling-frontend/`
#99, `layout/cdac-array/` #100, `layout/comparator/` #101, `layout/sar-sequencer/`
#102) plus the two glue macros the schematic's own top level specifies
(`layout/top-glue/`, `layout/halflsb-offset/`) into one GDS, per #103's scope:
**placement and interconnect/supply routing only — no sub-block's internal
layout is touched.**

## The composition is derived from the schematic, and gated (issues #387, #401)

**Resolved 2026-10-01 by issue #401.** This banner used to say the opposite, and
what it said is worth keeping in view because it is the failure mode the gate
below exists to prevent.

**What was wrong.** From 2026-09-11 (DR-008, issue #263 / PR #266) until
2026-10-01, this assembly placed `layout/seln-inverters/` — the nine
`SELn<i> = NOT(DOUT<i>)` inverters issue #56 added and
`spec/decision-records/DR-008-cdac-top-level-switching-polarity.md` superseded —
and `bin/generate-lvs-reference.py`'s wrapper was a **string literal** mirroring
that same superseded instance list, wiring each `cdac_array.SELp<i>` pin straight
to `DOUT<i>`. Both sides of `klt lvs` therefore carried the same error, so the
compare agreed with itself for two weeks of DRC/LVS-clean runs while agreeing
with nothing the schematic said. **A clean device-level match on that flow would
not have established that the composed GDS implements the schematic this repo
builds** — which is the whole of issue #387's point.

**What is true now.** `bin/build_layout.py` places `top_glue` (all 33
`sky130_fd_sc_hd` cells across 6 types: `and2_1` ×18, `and2b_1` ×1, `inv_1` ×3,
`mux2_1` ×1, `xnor2_1` ×1, `xor2_1` ×9) and `halflsb_offset` (DR-009's 8
`sky130_fd_pr` primitives across 3 types: `cap_mim_m3_1` ×2, `nfet_01v8` ×2,
`pfet_01v8` ×4), and `bin/generate-lvs-reference.py` **derives** its
`.SUBCKT sar_adc_top` wrapper — every instance, and every net on every one of its
pins — from `design/sar_adc_top.spice` on every run. `seln_inverters` is retired
from the composition; its records stay as append-only history and its own README
carries a RETIRED banner.

**Why that is a gate rather than a correction.** A one-off fix decays exactly as
the 2026-09-11 one did, so the derivation is asserted mechanically:

- **`bin/check-composition-parity.py`** — the placed block set, the net on every
  one of their pins, this assembly's own top-level port set (read from the labels
  `build_layout.build()` actually draws) and the composition the LVS reference
  emits are all re-derived from `design/sar_adc_top.spice` and diffed against it.
  Any top-level card that belongs to no placed block is fatal, so a new instance
  must be given an owner by a human rather than landing in nobody's layout.
  Wired into `npm run check:ci` as `check:composition-parity` **and** run as a
  **hard gate before `bin/run-flow.sh` mints a record at all** — a drifted
  composition produces no record to cite.
- **Its own negative control** (`--self-test`) re-runs every check against a
  deliberately-corrupted netlist (one `SELp0` binding moved — #387's own drift
  shape, and invisible to both sibling parity gates) and fails unless the
  corruption is caught. A gate nobody has watched fail is a gate nobody knows
  works.
- `design/sar_adc_top.spice` is itself gated against the schematic sources by
  `design/regen_netlist.sh --check` in CI, so the chain is
  schematic → netlist → generator → reference, with no self-reference anywhere.

**What #401 does NOT do.** It does not close the LVS blocker. `klt lvs` on the
composed GDS still reports a **mismatch**, for the one open reason it already had
— klayout-tools#1878, no per-subcircuit `combine_devices` scoping on a
necessarily-flat extracted netlist (see "LVS device/topology blocker" below).
The two are independent: the mismatch count *falls* from 89 to **67** while both
sides grow from 871 to **1095** devices, which is the arithmetic of a bigger,
better-posed compare, not of a cleared blocker. What #401 buys is that the
verdict will mean something when #1878 clears.

**Numbers that moved, and where they are now current.** The composed extent grows
for the first time since issue #326 — **280.450 × 385.500 µm → 290.500 ×
386.200 µm** (≈ 0.108 → ≈ **0.112 mm²**) — because the glue and its routing are
new silicon rather than a re-draw. `docs/chipalooza/challenge-4-proposal.md` §4's
Area row carries the current readout (machine-checked by that document's own
citation gate), and its long-standing caveat — "the extent of an assembly that
omits this glue, a floor rather than an estimate" — is **discharged**. Every
LVS/DRC/ERC number in the sections below that is stated in the present tense
describes `reports/LATEST`; where a section quotes a dated historical
measurement it says which record carried it.

## Status (as of this record)

**Update (2026-10-01, issue #501): the composition now embeds DR-019's resized
unit capacitor, and nothing else about it moved.** Record
`20261001-211249-1ca34e6` is the current `reports/LATEST` and
`erc-reports/20261001-211722-1ca34e6/` the current ERC record. Both supersede
issue #401's `20261001-022205-455b772` / `20261001-022622-455b772` by one
change: `cdac_array.gds` and `halflsb_offset.gds` are re-copied from their own
flows' current records, which draw
[DR-019](../../spec/decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md)'s
grid-legal plate (`W = L` 1.898 → **1.900 µm** as drawn), so this composition's
`capm` grows **7.793 µm²** across 1026 unit plates and each unit capacitor
extracts at **8.664 fF** instead of 8.647288 fF. Everything a verdict here
grades is field-identical to #401's: DRC **clean, 0 violations**; LVS
`mismatch` at **67** / **66** errors in the same four categories with the
mismatch list identical entry-for-entry; **1095/1095/1046** devices,
**554/555/519** nets, **21/22/22** pins; `klt erc` **`clean`, 0 findings**, four
supplies at one island each; and the composed `bbox_um` unmoved field by field
(**290.500 × 386.200 µm**, ≈ 0.112 mm²) — a 2 nm per-plate growth does not reach
the extent, which was diffed rather than assumed.

**Update (2026-10-01, issue #401): the composition is the schematic's own, and
it is gated.** The assembly
places six sub-blocks — `layout/top-glue/`'s 33 `sky130_fd_sc_hd` cells and
`layout/halflsb-offset/`'s 8 `sky130_fd_pr` primitives in place of the retired
`seln_inverters` bank — and routes **46** top-level nets (36 of them through the
digital channel, against the pre-#401 channel's 19). DRC stays **clean
(0 violations / 52 rules)**. `klt erc` stays **`clean`, 0 findings**, all four
supplies at one island each, on geometry where every one of them gained a
consumer in DR-009's offset network — and the mesh-ablation probe's prediction
sharpens with it (cutting the mesh now splits `GND` into **3** islands, the new
one being `halflsb_offset`'s own ground terminal, so the fourth mesh leg is
load-bearing by the same measurement the other three are). LVS reaches **1095
layout devices against a 1095-device reference** with **1046** matched and
**519/554** nets matched, and the mismatch count **falls from 89 to 67** in the
same four categories at unchanged 21/22/22 pins. The composed extent grows for
the first time since issue #326 — **290.500 × 386.200 µm** (≈ 0.112 mm²), from
280.450 × 385.500 µm (≈ 0.108 mm²) — which is the omitted glue and its routing,
drawn. **The LVS blocker is unchanged and un-narrowed: still klayout-tools#1878
alone.** What changed is that both sides of the compare are now derived from
`design/sar_adc_top.spice` independently, asserted by
`bin/check-composition-parity.py` (with its own negative control) in
`npm run check:ci` and as a hard gate before any record is minted — so when
#1878 clears, the verdict will mean what this flow has always claimed. Two
matched-pair measurements no `klt` verdict can make are recorded beside it in
`composition.json`: DR-009's two offset-cap top-plate legs agree to **0.0000 µm**,
and its dummy comparator load sits **6.5 %** from the live one in drawn
top-level conductor against a declared 10 % bound (see "DR-009's matched pairs").

**Placement + interconnect routing complete and DRC-clean at the top level.
The LVS *pin-declaration* blocker (klayout-tools#1513) is resolved.
`layout/requirements.txt` now pins the officially-released
`klayout-tools==0.5.0` (published 2026-09-15) instead of the unofficial
`SAR_ADC_TOP_KLT` env-var override this flow used to need — that override is
retired. LVS itself still does not reach a clean match, but is now blocked on
exactly **one** open tool gap (klayout-tools#1878): the second gap the 0.5.0
bump exposed (klayout-tools#1876, capacitor device-class identity lost on the
SPICE round-trip) is **worked around locally** by this flow's own
`bin/restore-cap-device-class.py`, which recovers the pre-regression
verdict — 98 mismatches / 412 matched nets, against 124 / 393 without it. A
newly-tried `--abstract-cells` black-boxing shape narrows this further to
**6** mismatches, but rests on a not-yet-understood tool behaviour — a
same-instance pin-to-net binding fault, **not** the klayout-tools#1911/#1934
gap originally suspected (that fix is merged upstream but, per a 2026-09-19
ablation matrix, does not touch this collapse; corrected diagnosis filed as
klayout-tools#2142) — and is recorded as a measurement, not adopted for
signoff — see "LVS device/topology blocker" below for the full, current
trace of both.**

**Update (2026-09-26, issue #440): DR-017's two per-domain decoupling
capacitors are placed, and the layout is no longer stale against the
schematic.** Record `20260926-081248-203cca3` is the current `reports/LATEST`
and `erc-reports/20260926-081822-203cca3/` the current ERC record. `MF = 2` per
domain is drawn as **four** `klt gen cap_array` unit cells (two across
`VDD`/`GND`, two across `VPWR`/`VGND`), generated inside this flow and placed as
four more `blocks[]` entries in the same `klt gen-compose` request. DRC stays
**clean (0 violations / 52 rules)**; `klt erc` stays **`clean`, 0 findings**,
with all four supplies at one island each on the new geometry; LVS reaches
**871 layout devices against an 871-device reference** (`bin/generate-lvs-reference.py`
now emits top-level primitives for the first time) in the **same four mismatch
categories**, the one moved count being `device.unmatched` 66 → 67, which is the
already-tracked DR-012 substrate merge reaching a device. **DR-017's Decision §3
area budget is confirmed placeable and cost no die area at all** — both sites
fall inside the unchanged 280.450 × 385.500 µm bounding box, measured against
the pre-placement die's own back-end occupancy (met3 was 88 % free, met4 97 %).
The residual DR-017 asked to be told about is now quantified rather than
flagged: as first drawn the ties added **13.8 Ω / 13.4 Ω of ESR per domain,
~80 % of it single-cut vias** — and issue #465 has since measured that that
resistance *raises* every die-side rail's excursion (worst rail 1.333×) rather
than usefully damping the package resonance, and drawn 2 × 2 via arrays at all
eight via2/via3 sites in those ties (six via2 and two via3 — the two risers pass
through both levels), taking the ESR to **7.2 Ω / 6.9 Ω per
domain** at an unchanged DRC/LVS/ERC verdict and an unchanged bounding box
(`reports/20260926-184816-e1176e3/`). See "On-die decoupling (DR-017)" below for
both measurements, the corridors, and what remains irreducible.

**Update (2026-09-23): `layout/requirements.txt` now pins
`klayout-tools==0.6.0`, and #103 is still not LVS-clean.** v0.6.0 is the
first release carrying klayout-tools#2147 (commit `3cc085c`, the fix for
#2142), which was this issue's tracked blocker. Record
`20260923-131726-fa1e0af` shows DRC still clean, connectivity still verified,
and the whole-request `klt lvs` verdict field-identical to 0.5.0 (98
mismatches). The `--abstract-cells` collapse is **also unchanged** under
0.6.0. #2147 fixed a real but different bug. The actual mechanism is now
located and filed as klayout-tools#2396: abstraction erases the MiM top
plate but keeps its via, so every capacitor in the black box shorts top to
bottom plate. Two further gaps sit behind it: klayout-tools#2398 (the well
tap is erased, so cdac_array's `VDD` pin is cut off) and
klayout-tools#2397 (0.6.0's reader-side #1876 fix never fires on this
netlist, so `bin/restore-cap-device-class.py` stays load-bearing). See "Update
(2026-09-23): re-measured on `klayout-tools==0.6.0`" below.

**Update (2026-09-24, issue #377): the analog ground pad now has a mesh under
it, and all three analog blocks draw a ground terminal.** Record
`20260924-234053-66dca3c` is the current `reports/LATEST`, and
`erc-reports/20260924-234116-66dca3c/` the current ERC record.
`layout/sampling-frontend/` promotes its existing `GND` track to a pin and
`layout/cdac-array/` draws a new p-substrate tap labelled `VSS` (each with its
own re-verified record); `bin/build_layout.py`'s `analog_ground_mesh()` — a
met3 trunk at `y = 165.0` with three met4 droppers — ties all three to the
DR-012 pad, whose own coordinate is unchanged. DRC stays clean (0 violations,
52 rules) and **LVS is unchanged in every field**: 88 mismatches in the same
four categories, 803/869 devices, 411/443 nets, pins 21/22/22. `klt erc` stays
`clean`, 0 findings, against the same byte-identical spec.

**None of those verdicts is evidence for the mesh**, and this is the second
time in three days that sentence has had to be written here. The substrate
already joined these nets, so the extraction reported one `GND` net before the
mesh existed and reports one after. The evidence that the *drawn* conductor is
what joins them is an ablation:
`bin/probe-ground-mesh.py` rebuilds the assembly with the mesh omitted and
nothing else changed, and `klt erc` then reports `GND` resolving to **2**
disconnected islands. Summary committed at
`erc-reports/20260924-234116-66dca3c/ground-mesh-ablation.json`. The topology
is [`DR-013`](../../spec/decision-records/DR-013-analog-ground-mesh.md), which
closes DR-012's largest open item.

**Update (2026-09-24, issue #362): the analog ground has a drawn pad.** Record
`20260924-214710-b323061` was the `reports/LATEST` of that increment
(superseded by #377's above), and `erc-reports/20260924-214731-b323061/` its
ERC record.
`bin/build_layout.py`'s new `analog_ground_pad()` carries `comparator`'s own
drawn `GND` pin — the only analog-ground conductor any sub-block here exposes —
up to met4 and south, out of that macro's footprint, to a top-level `GND` pin
label; `design/sar_adc_top.sch`/`.sym` gain the matching port (21 → **22**).
The decision this implements, including what the pad is *not* (a second node
beside the p-substrate), is
[`DR-012`](../../spec/decision-records/DR-012-analog-ground-pad.md). DRC stays
clean and the LVS mismatch count is **unchanged at 88**, in the same four
categories, with the same 803/869 devices matched; the pin counts go 21/21/21 →
**21/22/22** — reference 22 because `GND` is now a port, layout still 21 because
`GND` and `VGND` are one extracted net (`GND|VGND`, the shared p-substrate),
`matched` 22 because that one layout pin answers both reference ports. `klt erc`
stays `clean`, 0 findings, on a byte-identical spec: `GND` read "1 island"
before this change too, which is precisely why the "one island ≠ reaches a pad"
caveat had to be retired by moving the layout rather than by re-reading the
report.

**Update (2026-09-24, issue #355): the digital supply rails are routed, and
T1 item 11's continuity half now passes.** Record `20260924-190817-f3622fc` was
the `reports/LATEST` of that increment (superseded by #362's above).
`bin/build_layout.py` ties `sar_sequencer`'s and
the digital glue macro's own met5 PDN straps together and out to two new top-level
supply pins (`VPWR`/`VGND`, per
[`DR-010`](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)),
which is what `klt erc` had graded FAIL as two disconnected islands per rail.
DRC stays clean; the LVS verdict **improves** for the first time in this
flow's history — **21/21/21** pins (was 19/19/19), **88** mismatches (was 98),
**803/869** devices matched (was 794), nets 443/444/411 — because each digital
rail is now one net on both sides instead of a `VPWR_SEQ`/`VPWR_SELN` pair.
The remaining 88 are the *same* klayout-tools#1878 `combine_devices`-scoping
blocker as before; nothing below about that blocker changed. Numbers quoted
further down this document that predate this record (98 mismatches, 19/19/19
pins, 444/446/412 nets) are the state of the record they name and are left
as written.

**Re-run for issue #245** (`layout/sampling-frontend/`'s own re-verification
after issue #236's `Sa`/`Cmsw` sizing change), record
`20260908-072857-80df05e`: DRC is still clean, and the LVS mismatch verdict
is numerically **identical** to the pre-#245 baseline
(`reports/20260907-110058-a546200/`) — devices 869/869/794, nets 444/446/412,
mismatch categories `device.unmatched`=75/`net.merged`=12/`net.split`=10/
`topology.flattened`=1, all unchanged. That identity is itself evidence, not
a coincidence: it confirms `layout/sampling-frontend/`'s re-drawn geometry
(post-#236) recomposes into the assembly exactly as before, once this
sub-block's own new `SAMPLE` pin position — which DID move, from
`x_um=2.67` to `x_um=17.285` in that sub-block's own local frame, because
`Sa_p`/`Sa_n` no longer contribute a `SAMPLE`-net column once their gate net
became `G_P`/`G_N` — is threaded through to this assembly's own hardcoded
per-pin routing table (`bin/build_layout.py`'s `PIN` dict, updated this same
issue). Before that table was updated, a same-day trial run showed exactly
what an un-updated pin coordinate produces: `SAMPLE_INT` disconnected
entirely from the connectivity table (0 matches, where every other net still
matched) and the LVS device-match count dropped by 4 (794 → 790) — a real,
if easily overlooked, consequence of a sub-block's own internal net-label
placement moving that this composition's own hand-transcribed pin table does
not track automatically. **This LVS mismatch remains the SAME pre-existing,
unrelated `combine_devices`-scoping gap** tracked in
`docs/chipalooza/challenge-4-proposal.md` §3/§7 Item 1 and klayout-tools#1552
— issue #245 re-ran this composition as an additional confirming data point
against that already-open finding, not a new or different blocker.

**Re-run for issue #103's own `klayout-tools==0.5.0` pin bump** (retiring the
`SAR_ADC_TOP_KLT` override), record `20260915-213439-bf2256f`: DRC is still
clean (0 violations, unaffected by the bump), the unfiltered connectivity
check still passes net-by-net, and pins still promote 19/19/19. The LVS
mismatch verdict, however, is **not** identical to the pre-bump baseline —
devices 869/869/794 unchanged, but nets 444/446/**393** (down from 412) and
mismatch categories `device.unmatched`=**99** (up from 75)/`net.merged`=12/
`net.split`=10/**`topology`=2** (new)/`topology.flattened`=1 — 124 total
mismatches, up from 98. This is a **genuine, newly-introduced regression**,
not noise: isolated by diffing the extracted netlist's own `C` (capacitor)
device cards byte-for-byte between the pre-bump build and 0.5.0 against the
*same* composed GDS — the pre-bump build wrote `C$866 \$423 TOP_P|VINP
8.647288e-15 sky130_fd_pr__model__cap_mim`; 0.5.0 writes the bare
`C$866 \$423 TOP_P|VINP 8.647288e-15`, with no trailing class-name token at
all. That is klayout-tools#1558/#1564's own (correct, and separately
motivated) fix to stop emitting a `C` card ngspice cannot actually simulate
— but its side effect is that `NetlistSpiceReader` reading that bare card
back in (exactly what this flow's pre-extracted `layout.netlist` LVS shape
does) can no longer recover the capacitor's real device-class name, so it no
longer resolves as the same class as the reference netlist's own explicitly-named
capacitor devices. Filed generically as klayout-tools#1876. Separately,
klayout-tools#1552 (this repo's own prior report of the `combine_devices`
scoping gap) is closed upstream via #1556's new
`options.combine_devices_per_circuit` — tried directly against this
composition and found not to help: `klt extract`'s layout-side output for a
`klt gen-compose`d GDS is always one flat circuit (no hierarchical
extraction mode exists, #1085), so the option has no per-macro subcircuit
boundary to scope against on that side, and a direct trial reached a
*worse* result (1154 mismatches) than the existing whole-request
`combine_devices: true` compromise this flow keeps using. Filed generically
as klayout-tools#1878. See "LVS device/topology blocker" below for the full,
current writeup of both gaps.

**Re-run for issue #326's minimum-area fix**, record
`20260918-191315-935ce76`: DRC stays clean and the LVS verdict is
field-identical to `20260915-234004-76f48b9` (98 mismatches, 869/869/794
devices, 444/446/412 nets, 19/19/19 pins, same four categories). What changed
is geometry `klt drc` structurally could not see at the `klt 0.5.0` pin of the
day — see "Minimum-area rules: in the deck since `klt 0.6.0`, and clean"
below, which also corrects that section's counts. The composition's own
top-level `bbox_um` moves for the first time since PR #174, by 0.05 um in `x0`
only (-20.200 -> -20.250), because the external `VDD` pin's label-only met4
landing pad widened from 0.36 to 0.50 um; that pad is the composition's
leftmost shape. This re-run also picked up `layout/cdac-array/`'s,
`layout/sar-sequencer/`'s and `layout/seln-inverters/`'s own PR #327 records
and `layout/sampling-frontend/`'s new `20260918-191227-935ce76`, so all five
composition inputs are again each flow's current `reports/LATEST`.

### Minimum-area rules: in the deck since `klt 0.6.0`, and clean

**Premise update (issue #363).** This section used to open "the deck has
none", and that was true of `klayout-tools==0.5.0`: 47 rules across five kinds
(`width`, `space`, `enclosing`, `separation`, `isolated`) and **no `area`-kind
rule at all**, so sky130A's own metal minimum-area rules — `m1.6` 0.083,
`m2.6` 0.0676, `m3.6` 0.240, `m4.4a` 0.240, `m5.4` 4.0 um^2, all five in the
pinned PDK's own `libs.tech/klayout/drc/sky130A_mr.drc` — had never looked at
this layout, and a `status: "clean"` verdict said nothing about them.

That gap closed when `layout/requirements.txt` moved to
`klayout-tools==0.6.0` (issue #103, 2026-09-23), which contains
klayout-tools#1989 (commit `50cc29c3`). **The pinned deck now authors 52 rules
including `met1.area.1` … `met5.area.1` and `met1.holes_area.1` …
`met5.holes_area.1`** — read them out of this record's own
`reports/20260924-214710-b323061/drc.json` `coverage.rules_checked` (52 rules,
the ten `met*.area.1`/`met*.holes_area.1` among them, field-identical to the
superseded `20260924-190817-f3622fc`'s), which reports **0 violations**. Minimum area is a first-class part of this flow's
`klt drc` verdict again, not an out-of-band footnote.

`docs/chipalooza/measure_metal_min_area.py` is kept as an **independent
cross-check** rather than retired. It reads the thresholds and layer numbers
out of the pinned PDK's own deck (never transcribed) and applies KLayout's own
`Region#with_area` — the same primitive the deck's rule text calls — to each
flow's current record:

```
layout/bin/setup-venv.sh                                    # once
layout/.venv/bin/python docs/chipalooza/measure_metal_min_area.py
```

Issue #326 found **17 shapes below `m3.6`/`m4.4a`** in the composed GDS that
this repo's own generators drew: 12 met3 + 1 met4 from this flow's via risers,
4 met3 from `layout/sampling-frontend/`'s stacked-via pads. All were **pads on
a layer a via riser merely passes through** (or, for the one met4 island, a
landing that carries only a pin label) — exactly the pads nothing else merges
with, which is why a `PAD_UM`-sized 0.1296 um^2 square was fine everywhere
else and a violation there. `bin/build_layout.py` now sizes such a pad from
`MIN_METAL_AREA_UM2` (`_pad_side()`/`Canvas.riser()`'s `isolated_ends`), so it
clears its own layer's rule unaided; every pad that merges into one of this
module's own wires keeps `PAD_UM` and none of the empirically-tuned clearances
documented below moves. The composed GDS now measures **0** shapes below
`m3.6`/`m4.4a`.

**Nothing remains below threshold. The "145 residual shapes" this section
used to report never existed** — they were an artifact of the measuring
script, corrected under issue #363.

That figure claimed 145 shapes on met1/met2/met3/met5 emitted by `klt`'s own
place-and-route inside `sar_sequencer`/`seln_inverters` (generated via cells
`VIA_L1M1_PR_MR` met1 0.290×0.230 um, `VIA_M2M3_PR` met3 0.330×0.330 um,
`VIA_via5_6_*` met5 1.420×1.600 um, plus router-drawn stubs), split 112 +
33 across the two producing flows. Every one of them is **fully merged into a
wire or a PDN strap on its own layer** in the drawn GDS, which is exactly what
the PDK's tech-LEF expects of a via enclosure — so none of them is below
anything. The script under-merged: it built its region with
`kdb.Region(); region.insert(iter); region.merge()`, and
`Region#insert(RecursiveShapeIterator)` carries each shape's GDS user
properties across, where KLayout's merge is property-aware and refuses to
merge polygons whose properties differ. This repo's routed GDS attaches a
net-name property (`[[1, "VPWR"]]`, `[[1, "VGND"]]`) to each PDN strap and
none to the via cells inside it, so covered pads stayed separate polygons and
were counted as standalone violations. On this record's met5 the two
constructions read 24 polygons / 1058.75 um^2 (buggy) against 5 polygons /
896.09 um^2 (correct) — and a merged region's area *is* its union area, so the
larger number is a double count.

**Two independent measurements now agree at zero**, which is how the defect
was caught in the first place:

| Measurement | `m1.6` | `m2.6` | `m3.6` | `m4.4a` | `m5.4` |
| --- | --- | --- | --- | --- | --- |
| `drc.json`'s own `met*.area.1` (record `20260924-214710-b323061`) | 0 | 0 | 0 | 0 | 0 |
| `measure_metal_min_area.py`, corrected (same record, re-run under #362) | 0 | 0 | 0 | 0 | 0 |
| `measure_metal_min_area.py`, pre-#363 (**wrong**) | 114 | 6 | 8 | 0 | 15 |

The same correction applies to the two producing flows measured on their own
GDS: `layout/sar-sequencer/` 112 → **0**, `layout/seln-inverters/` 33 → **0**.
Issue #333's waiver over those residuals is therefore **withdrawn, not
reaffirmed** — there was nothing to waive. The upstream filings that rested on
the same count (klayout-tools#2072/#2075, klayout-tools#2139) are noted as
superseded in each flow's README.

**That zero is now enforced in CI, not just recorded here** (issue #338).
`docs/chipalooza/measure_metal_min_area.py` runs as a step of
`.github/workflows/ci.yml`'s PDK-gated `pdk-smoke` job — nightly, on
`workflow_dispatch`, and on any PR labelled `run-pdk-smoke` — against the
already-committed GDS in each flow's current `reports/LATEST` record, so it
re-runs no layout flow and costs seconds. Two invocations, in this order:

```
layout/.venv/bin/python docs/chipalooza/measure_metal_min_area.py --self-test
layout/.venv/bin/python docs/chipalooza/measure_metal_min_area.py
```

`--self-test` is the negative control this repo applies to every other layout
verdict (see verdict 3 in the trivial-cell proof): it measures a
deliberately-illegal fixture — one isolated square sized from the deck's own
`m3.6` threshold, attributed to `cdac-array` — and exits non-zero unless the
gate catches it, so a clean verdict from the second invocation cannot be
vacuous.

**The gate is zero-tolerance, with no baseline or waiver file.** The
"one judgement call" this issue was filed against — how to keep a real,
filed, not-ours residual (issue #333's 145 shapes) from permanently
red-lining CI — has no live case to design against: #333 closed under this
same section's retraction above, and both independent measurements agree at
**0** across every target today. Building a waiver mechanism now, keyed to a
defect that no longer measures anything, would ship exactly the kind of
carve-out that outlives its own finding — so the gate is a plain "any shape
below threshold fails" check instead. A new isolated pad from any of this
repo's own generators, in any of the six measured targets, turns CI red on
the next push; if a genuine tool-emitted residual reappears in the future,
the per-target/per-rule shape this script already reports is enough to scope
a fresh, explicitly-tracked exception at that time.

The regression is pinned by `sim/tests/test_measure_metal_min_area.py`, which
reproduces the two constructions on a synthetic fixture where they disagree
(a property-bearing strap covering a sub-threshold via pad) and asserts the
corrected one; CI's headless `checks` job runs it against the pinned KLayout
engine.

`reports/20260918-191315-935ce76/minimum-area.json` — that script's `--json`
output against the superseded 2026-09-18 record — is **pre-#363 output and its
`below_min_area` counts are wrong**. It is kept, not rewritten:
`layout/` evidence is append-only, and a record says what was measured at the
time. Read it only through this section.

`layout/sar-adc-top/bin/build_layout.py` places all **six** sub-blocks (since
issue #401: `top_glue` and `halflsb_offset` in place of the retired
`seln_inverters`) — plus, since issue #440, the four `DECAP_UNIT` cells DR-017's
per-domain decoupling is drawn as — with `klt gen-compose` (explicit placement,
each named as a `blocks[].cell` entry per #1189), and hand-routes every net
`design/sar_adc_top.sch` calls for (`klt draw`), following the floorplan/routing plan this document works out below.
`klt drc` on the composed layout is **clean (0 violations)**. A
full-hierarchy, unfiltered `klt extract` is checked net-by-net
against the intended interconnect (see the latest
`reports/<record-id>/record.md`'s own "Connectivity verification" table) —
every one of the **46** top-level nets this assembly routes (was ~30 before
#401) extracts as its own distinct, correctly-scoped net, with exactly the
intended cross-sub-block membership and no unintended shorts. **Since #401 that
table also carries its own complement**: a per-pair distinctness check over all
30 `DOUT<i>`/`SELp<i>`, `DOUT<i>`/`SELn<i>`, `SELp<i>`/`SELn<i>`, `CLK`/`CLKN`,
`COMP_OUT`/`OUTN_NC` and `HALF_LSB_EN`/`HALF_LSB_ENN` pairs. That addition is not
decoration: the pre-#401 table reported "found: yes" for every row of a
composition in which `DOUT<i>` and `SELp<i>` were *literally one net*, because
one merged net satisfies both rows at once. Together they are the direct evidence
backing this flow's own DRC/interconnect-correctness claims.

`klt extract --pin-source-cells` (klayout-tools#1515, merged 2026-09-06)
now promotes exactly this design's own intended 19 top-level pins — 19/19/19
promoted/reference/matched, where none of `--top-cell-pins`/`--pins`/
`--def-pins` could reach better than a 23-vs-19 over-promotion (see "LVS pin
declaration: resolved" below for the fix and why it works). `klt lvs`
itself still reports a **mismatch**, but for an unrelated reason discovered
only once the pin blocker cleared: `options.combine_devices` has no
per-subcircuit scoping, and this design's already-independently-verified
sub-blocks need *opposing* settings (see "LVS device/topology blocker"
below). Neither blocker reflects a routing defect — the connectivity table
above and the resolved pin counts are independent, positive evidence the
composition and its interconnect are correct.

<details>
<summary>Historical trace: why `--top-cell-pins`/`--pins`/`--def-pins` each failed (kept for the record; resolved by `--pin-source-cells`, see below)</summary>

`klt lvs` itself still reports a mismatch, but not because the routing is
wrong: no available `klt extract` declared-pin mechanism
(`--top-cell-pins`/`--pins`/`--def-pins`) reproducibly promotes *exactly*
this design's own intended 19-port top-level interface once composed from
five independently-labeled sub-blocks with no governing top-level DEF (two
of the five are placed-and-routed standard-cell macros carrying their own
internal, generic net labels — `A`, `X`, `Q`, `Y`, `D`, `S` — that collide
with this design's own port names once everything is flattened for
extraction). Filed generically at klayout-tools#1513 (see "LVS pin
declaration blocker" below for the full trace of why each of the three
mechanisms fails differently). This mirrors, one level up, the exact class
of gap `layout/sar-sequencer/`'s own `--def-pins` fix (klayout-tools#1390)
already resolved for a *single* placed-and-routed macro — this is the same
root cause recurring at the *composition* scale, where there is no single
governing DEF to anchor it on.

</details>

An earlier increment of this issue (previous revision of this document)
found and fixed a real sub-block-layout completeness gap while working out
this same floorplan: two of `cdac_array`'s pins (#100) had **no drawn
conductor a top-level assembly could physically contact**. That gap was
filed and closed as **#165** (`cdac_array: VDD (nwell) and SELp/SELn (poly
gate) pins have no externally-contactable landing geometry`) before this
increment's own routing pass began; the section immediately below is kept
for the record of what that investigation found. See "GND / VPWR / VGND"
and "Recommended composition mechanism" further down for the routing detail
that followed once #165 landed; the short version of the original finding:

- `cdac_array.VDD` is a bare `nwell` rectangle with a text label and **zero**
  drawn `tap`/`licon1`/`li1`/metal anywhere on it (`cdac_layout.py`'s own
  `stamp()`/pfet-well code draws no tap at all). Unlike the p-substrate
  (`GND`), which has a real chip-wide auto-merge fallback in `klt extract`'s
  sky130 deck (every untapped NMOS body resolves to one shared `vsubs` net
  regardless of drawn geometry — the mechanism the "GND / VPWR / VGND"
  section below already described), an n-well is a genuinely isolated tub
  with **no such global fallback**: `cdac_array.VDD` LVS-matches at the
  sub-block level (the reference subckt's `VDD` port only has to resolve to
  *some* named node) while being physically unreachable from outside the
  block.
- `cdac_array`'s `SELp<i>`/`SELn<i>` (i=0..8) are bare-poly gate straps held
  at **exactly** the transistor channel width end to end, by the generator's
  own deliberate design (`cdac_layout.py`'s own comment: a wider strap would
  silently grow the extracted device L). Direct geometry inspection around
  one such pin (`SELp0`) found real diffusion within ~0.5 um of the pin's own
  declared position — i.e. the labelled point sits near the channel-diffusion
  overlap, not in a safe field-poly extension. Landing a contact there risks
  silently corrupting the extracted L (an electrical defect that would not
  necessarily fail DRC, and might not fail LVS either if parameter tolerance
  is loose) — precisely the "passes DRC/LVS clean while degrading whole-chip
  spec" failure mode #103's own Curator complexity note warns about, so this
  issue does not attempt it blind.

Every *other* top-level pin was independently verified to have real,
externally-reachable drawn conductor during this same investigation:
`sampling_frontend`/`comparator`'s `VDD` (both are real device source/drain
nets with real diffusion contacts, unlike `cdac_array`'s body-only `VDD`),
`cdac_array`'s own `TOP_P`/`TOP_N`/`VREFP`/`VREFN` (real met4/met1/met2
conductor confirmed at each pin's exact declared position), and every
`sar_sequencer`/`top_glue` digital I/O pin (ordinary `klt
place-and-route` output, always real metal by construction). So the
composition/routing plan below is otherwise ready to execute once #165
lands — this issue is blocked on that dependency for the `VDD` and
`SELp`/`SELn` nets specifically, not on any remaining floorplan/routing
uncertainty.

This is deliberately not attempted blind: getting a first heterogeneous
5-block (4 full-custom analog + 1 std-cell digital) composition to a correct,
DRC-legal, LVS-matching result on the first attempt is realistic to expect to
take several iterations, mirroring every sub-block's own report history
(`layout/comparator/reports/`, `layout/sampling-frontend/reports/`, etc. each
carry multiple records from get-it-working passes) — this document exists so
that iteration starts from real, already-verified data instead of
re-deriving it.

## Per-block pin geometry (source of truth for the routing pass)

Extracted directly from each block's own committed GDS (`klt cells`/a
`klayout.db` label dump; DEF `PINS` sections for the two std-cell macros,
which is what `--def-pins` already treats as authoritative — see
`layout/sar-sequencer/README.md`). All coordinates are in that block's own
**local** cell coordinate system (origin at the block's own `(0,0)` corner as
committed), in micrometers, and must be translated by whatever placement
offset the composition finally chooses.

### `sampling_frontend` (top cell in `layout/sampling-frontend/reports/20260915-120718-1e90b14/sampling_frontend.gds`, re-verified post-issue-#236/#245 and post-`klayout-tools==0.5.0`)

bbox: `(0.0, -2.4)` to `(195.56, 58.97)`. All pins on layer `69/5` (met2.pin).
`GND` had **no drawn pin** here until issue #377 added one (record
`20260924-232823-66dca3c`); the table below carries it, and the sentence this
line used to end on — "see GND/substrate below" — now points at a closed gap
rather than an open one.

**Every `y_um` below is +0.92 µm vs. the klt-0.4.0 era, as of issue #103's
`klayout-tools` 0.4.0 → 0.5.0 bump.** klt 0.5.0 builds this sub-block's own
`cboot`/`csamp` MIM cap arrays 0.92 µm taller than 0.4.0 did. `csamp` is
this sub-block's own tallest block, and its own `build_layout.py` stacks the
shared met2 routing channel directly on top of the tallest block, so
`track_y0_um` rides up with it — `49.9 → 50.82` in the record's own
`layout.summary.json` — and so does the block's own top edge
(`58.05 → 58.97`). `x_um` is unchanged for every pin (the cap arrays grew
only in `y`; this generator draws `W` vertically).

This is exactly the kind of sub-block-internal move this composition's own
hand-transcribed pin table does not track automatically — the same failure
mode issue #245 hit (see the `SAMPLE` note below). Leaving the pre-bump `y`
values in `bin/build_layout.py` put this assembly's top-level landing pads
0.92 µm below the pins they were meant to contact, which showed up as
4 × `met2.space.1` against the neighbouring track (0.07–0.09 µm gaps) and
LVS 128; re-reading the table off the current GDS restores DRC-clean and the
124-mismatch verdict documented above.

**SAMPLE's own `x_um` moved from `2.67` to `17.285` as of issue #245** (a
separate, earlier move, unrelated to the klt bump): this sub-block's own
`build_layout.py` always labels a net's met2.pin at that net's *leftmost*
contributing column (`xs[0]`), and issue #236 moved `Sa_p`/`Sa_n`'s gate
from `SAMPLE` to `G_P`/`G_N` — the two devices that used to supply
`SAMPLE`'s own leftmost column (2.67, in `Sa_p`'s own PFET-row position).
That issue's own `Cmswn`/`Cmswp` widening did *not* move the track band
(those two grew in `y` but never overtook `Csamp`); klt 0.5.0's taller
`csamp` is what finally did.

Read directly off layer `69/5` text in the record's own
`sampling_frontend.gds`, cross-checked against its `layout.summary.json`
`nets.<net>.track_y_um` / `columns_um[0]`:

| Pin | x_um | y_um |
| --- | --- | --- |
| VDD | 1.76 | 51.82 |
| GND | 39.97 | 52.32 |
| SAMPLE | 17.285 | 51.32 |
| BOOST_P | 0.70 | 53.32 |
| VINP | 10.10 | 54.32 |
| VCM | 13.30 | 52.82 |
| BPREF_P | 14.87 | 57.32 |
| VINN | 22.90 | 54.82 |
| BPREF_N | 21.27 | 57.82 |
| BOOST_N | 26.98 | 53.82 |
| TOP_P | 42.23 | 58.32 |
| TOP_N | 44.52 | 58.82 |

`GND`'s own x is that net's leftmost contributing column — the p-substrate
tap's own column, 39.97 — which is why it sits well to the right of the other
supply pins; its y is track 3 of the shared band (50.82 + 3 × 0.50).

Used by this assembly: `VDD`, `GND` (-> the analog ground mesh, #377),
`SAMPLE` (<- sequencer's `PH_SAMPLE`, net
`SAMPLE_INT`), `VINP`/`VINN` (<- top-level external pins), `VCM` (<-
top-level external pin), `TOP_P`/`TOP_N` (<-> cdac_array/comparator).
`BOOST_P`/`BOOST_N`/`BPREF_P`/`BPREF_N` are internal to this sub-block (per
DR-004/DR-007 and `design/sar_adc_top.sch`'s own "known integration gap"
note — `BPREF_P`/`BPREF_N` are deliberately left dead-ended, not routed to
anything else).

### `cdac_array` (top cell in `layout/cdac-array/reports/20260905-220338-9fb9b04/cdac_array.gds`, `reports/LATEST` as of this record — geometry/pin positions re-verified identical to the earlier `20260825-132454-51cbdd4` record this table was originally transcribed from)

bbox: `(-4.5, -35.0)` to `(218.7, 55.85)`.

| Pin | x_um | y_um | layer/datatype |
| --- | --- | --- | --- |
| VDD | -2.50 | -26.37 | 64/5 (nwell.pin) |
| VREFP | -2.00 | -34.80 | 68/5 (met1.pin) |
| VREFN | -2.00 | -33.40 | 69/5 (met2.pin) |
| TOP_P | -2.40 | 27.55 | 71/5 (met4.pin) |
| TOP_N | 216.80 | 27.55 | 71/5 (met4.pin) |
| SELp0..SELp8 | 4.545, 15.545, 26.545, 37.545, 48.545, 59.545, 70.545, 81.545, 92.545 | -27.08 | 66/5 (poly.pin) |
| SELn0..SELn8 | 103.545, 114.545, 125.545, 136.545, 147.545, 158.545, 169.545, 180.545, 191.545 | -27.08 | 66/5 (poly.pin) |
| VSS | 1.00 | -31.60 | 68/5 (met1.pin) — **added by issue #377** |

The `VSS` row is new. This block used to have **no `GND`/`VSS` pin at all**:
its 4th port was a literal `vsubs` connection with no drawn label, so the
reference netlist renamed the schematic's `VSS` to the deck's synthesized
global. Issue #377 drew a real p-substrate tap (below the `VDD` n-well tap,
sharing its x) up to a met1 landing pad and labelled it `VSS`, and the
reference now says `VSS` too — see `layout/cdac-array/README.md`'s "`VSS`
landing geometry". `TOP_P`/`TOP_N` sit on
**opposite edges** (left/right) at the same `y`, ~221 µm apart — the CDAC
array is far wider than either of its two abutting neighbors (sampling
front end, comparator), which is the central floorplan constraint this
composition has to resolve (see "Open floorplan questions" below).
`VDD`'s pin sits on the **well** layer (64/5), not a metal, and — verified by
direct GDS inspection, not just inferred from the pin's layer — **there is no
tap or metal anywhere on that well at all** (`cdac_layout.py` draws no tap
for this net). This is not a "which metal is it via-stacked to" question;
routing this net requires a new landing pad that does not yet exist. See
"Status" above and #165. `SELp0..SELp8`/`SELn0..SELn8` have the same
"pin sits on bare drawn geometry" shape (poly, not metal) but a
*different* underlying issue — see #165's device-L-safety concern, also
summarized in "Status" above and in "Recommended composition mechanism"
below.

### `comparator` (top cell `gen_compose_0` in `layout/comparator/reports/20260915-120705-1e90b14/comparator.gds`)

bbox: `(0.0, 2.5)` to `(26.6, 38.65)` -- widened from `(24.0, 38.65)` by
issue #180's re-draw (the sixth `klt gen` block, `rstd`, and the `DIP`/`DIN`
precharge devices it added, per DR-004 Amendment A). All pins on layer `68/5`
(met1.pin).

| Pin | x_um | y_um |
| --- | --- | --- |
| GND | 1.30 | 20.00 |
| VINN | 4.90 | 20.00 |
| VINP | 9.10 | 20.00 |
| OUTP | 10.10 | 17.50 |
| OUTN | 10.60 | 22.50 |
| VDD | 17.90 | 15.00 |
| CLK | 1.90 | 24.50 |

OUTP/OUTN moved (18.50->17.50, 18.00->22.50 in y) as a direct consequence of
#180's re-route: those nets' `NET_PINS` no longer start with the input
pair's own drain pins (moved to the new internal `DIP`/`DIN` nodes), which
changes which pin the greedy router processes -- and therefore which y-track
it lands on -- first. `DIP`/`DIN` themselves are not top-level pins (internal
nodes, like `TAIL`), so they do not appear in this table.

Unlike the other three full-custom blocks, `comparator` has a **real drawn
`GND` pin** (7-port reference, `.SUBCKT comparator VDD GND CLK VINP VINN OUTP
OUTN`) rather than relying only on the deck's substrate auto-merge — see
below. Since issue **#362** that pin is also what the block's own top-level
analog ground pad is built on: it is the only analog-ground conductor any
sub-block in this composition draws, so `bin/build_layout.py`'s
`analog_ground_pad()` risers off it (see "The analog ground pad" below).
Direct inspection of this macro's own GDS around that pin, for the record:
met1 `(0.15, 19.85)–(2.36, 20.15)` carrying the label, a via1 up to a
`(1.15, 19.85)–(1.45, 20.15)` met2 landing, and a `tap.drawing` (65/44)
rectangle `(0.0, 17.0)–(0.6, 23.0)` underneath — and **no met3 or met4
anywhere in this macro at all**, which is what makes a met4 stub over its own
footprint safe.

### `sar_sequencer` (top cell `sar_sequencer` in `layout/sar-sequencer/reports/20260905-191258-4c6c655/sar_sequencer.gds`)

bbox: `(0.0, 0.0)` to `(42.57, 42.57)`. Signal pins from the routed DEF's own
`PINS` section (`sar_sequencer.def`), all on `met1`, all at `x = 42.272`
(the block's right-edge I/O column):

| Pin | y_um | direction |
| --- | --- | --- |
| PH_SAMPLE | 17.85 | output (net `SAMPLE_INT` at this integration level) |
| CLK | 21.25 | input |
| RST_B | 22.61 | input |
| COMP_OUT | 26.01 | input |
| DOUT0..DOUT9 | 21.93, 19.89, 19.21, 29.41, 26.69, 18.53, 17.17, 16.49, 23.29, 28.73 | output |
| BUSY | 30.09 | output |

(`PH_B9..PH_B0`/`PH_EOC` are also real DEF pins at this same `x`, but are
intentionally left unconnected at this integration level per
`design/sar_adc_top.sch`'s own header — not needed by this assembly.)

`VPWR`/`VGND` are **buried met5 straps**, not edge pins:

| Net | x range (um) | y (um) |
| --- | --- | --- |
| VPWR | 2.30 .. 40.48 | 29.92 |
| VGND | 2.30 .. 40.48 | 16.32 |

Landing a connection on these means overlapping a drawn met5 rectangle
somewhere inside that x range at that exact y — not a simple edge abutment.

### `top_glue` (top cell `top_glue` in `layout/top-glue/reports/LATEST/top_glue.gds`) — placed since issue #401

bbox: `(0.0, 0.0)` to `(71.855, 71.855)`, read off `top_glue.def`'s own
`DIEAREA` `(0 0) (71855 71855)` and cross-checked against the committed GDS's
top-cell `dbbox()`.

**All 46 signal pins share one y and one layer**: `y = 71.612`, `met2`, on the
macro's own **top** edge, on a 0.92 µm lattice. That is `klt place-and-route`'s
own choice, not this flow's, and it is what makes the open band between this
macro's top and `cdac_array`'s bottom the natural channel for every one of them
(the pre-#401 channel was the ~24 µm sliver *between* the two standard-cell
macros, because `seln_inverters` exposed its I/O on its left edge instead).

The authoritative source is that macro's own routed DEF `PINS` section — its GDS
labels also carry every internal std-cell pin name, so the DEF is the only
unambiguous reader. `build_layout.TOP_GLUE_PIN_X` transcribes all 46 x values and
`bin/check-composition-parity.py` asserts each one names a net
`design/sar_adc_top.spice` actually puts on one of this macro's cards:

| Pins | x_um (in DEF pin order within each group) |
| --- | --- |
| `DOUT0..DOUT9` | 23.23, 40.71, 45.31, 32.43, 18.63, 22.31, 48.07, 31.51, 48.99, 49.91 |
| `SELp0..SELp8` | 25.07, 34.27, 26.91, 51.75, 56.35, 44.39, 25.99, 46.23, 43.47 |
| `SELn0..SELn8` | 52.67, 47.15, 37.03, 28.75, 53.59, 54.51, 55.43, 27.83, 20.47 |
| `ADCOUT0..ADCOUT8` | 14.95, 36.11, 15.87, 19.55, 37.95, 38.87, 39.79, 24.15, 16.79 |
| `CLK`, `CLKN` | 42.55, 33.35 |
| `PH_B9`, `BUSY` | 29.67, 41.63 |
| `OUTN_NC` | 35.19 |
| `HALF_LSB_EN`, `HALF_LSB_ENN` | 21.39, 17.71 |
| `DUMLOAD_MUX_NC`, `DUMLOAD_XNOR_NC` | 50.83, 30.59 |

Nine of those are **deliberately unrouted at this level**: the nine `ADCOUT<i>`
(DR-008's offset-binary readout recode, which has no top-level port yet) and the
two `DUMLOAD_*_NC` dummy-load outputs (DR-009's matched load exists to present a
load, not to drive anything). They dead-end at the macro boundary, and
`check-composition-parity.py` establishes that this is correct rather than an
omission: a net named only by this macro's own cards and by no `sar_adc_top` port
is internal to it by derivation.

`VPWR`/`VGND` are **buried met5 straps**, not edge pins — two stripes each,
spanning `x = 2.30 .. 69.46`, at the same y bands `sar_sequencer` uses (which is
why `digital_supply_rail()` reaches both macros with one colinear met5 rectangle
per rail and no via; it asserts that coincidence rather than assuming it):

| Net | x range (um) | y bands (um) |
| --- | --- | --- |
| VPWR | 2.30 .. 69.46 | 29.12 .. 30.72, 56.32 .. 57.92 |
| VGND | 2.30 .. 69.46 | 15.52 .. 17.12, 42.72 .. 44.32 |

### `halflsb_offset` (top cell `gen_compose_0` in `layout/halflsb-offset/reports/LATEST/halflsb_offset.gds`) — placed since issue #401

bbox: `(-0.4, -2.4)` to `(30.63, 17.04)`. `x0`/`y0` are negative because that
flow's own origin is the `_n`-side cap's plate edge, not its bbox corner.

All twelve pins are `met2`, in one 0.5 µm-pitch track band at the top of the
cell — read directly off layer 69/5 (met2.pin) text in the committed GDS and
cross-checked against that record's own `layout.summary.json`:

| Pin | x_um | y_um | Note |
| --- | --- | --- | --- |
| `VDD` | 8.89 | 11.33 | DR-009's three `pfet_01v8` bodies/sources |
| `GND` | 3.70 | 11.83 | the **fourth** member of the analog ground mesh (issue #377) |
| `VREFP` | 9.65 | 12.33 | the injected reference |
| `VCM` | 4.96 | 12.83 | the idle/common-mode leg |
| `HALF_LSB_EN` | 5.745 | 13.33 | DR-009's `BUSY AND NOT(PH_B9)` enable |
| `VGND` | 21.745 | 13.83 | `XMoff_p_refp`'s gate — holds the matching dummy off |
| `HALF_LSB_ENN` | 13.635 | 14.33 | the complement |
| `VPWR` | 29.635 | 14.83 | `XMoff_p_cmp`'s gate — ditto |
| `BOT_OFF_N` | −0.25 | 15.33 | **not routed**: all four of this net's terminals are inside the block |
| `BOT_OFF_P` | 15.75 | 15.83 | ditto |
| `TOP_N` | 1.45 | 16.33 | the `_n` offset cap's top plate — on `comparator.VINN`'s own node |
| `TOP_P` | 17.45 | 16.83 | the `_p` dummy's top plate — on `comparator.VINP`'s own node |

`BOT_OFF_N`/`BOT_OFF_P` are listed and deliberately not routed for the same
derived reason the `ADCOUT<i>` are: DR-009 gives each exactly four terminals (one
offset cap plus three switches) and all four are inside this block.
`check-composition-parity.py` asserts that absence against the schematic rather
than leaving it a silent omission.

`TOP_N` and `TOP_P` are a **fixed 16.0 µm apart** (DR-009's matched-pair
translation pitch), which is what makes `HALFLSB_OFFSET`'s own `dx` a solved
quantity rather than a chosen one — see "DR-009's matched pairs" below.

### `DECAP_UNIT` (generated by this flow, not a committed sub-block — issue #440)

The one cell in this table that has no `layout/<block>/` directory behind it:
`run-flow.sh` step 2b generates it with `klt gen cap_array` from
`build_layout.py`'s own `DECAP_GEN_PARAMS`, and step 4 places it **four** times.
Its numbers therefore come from the generator's own report
(`reports/<record>/decap.json`) rather than from a committed GDS, and
`build_layout.py --verify-decap` re-asserts every one of them against that
report on every run — a `klt` bump that moves the cell fails the flow instead of
silently mis-tieing four capacitors.

bbox: `(0.0, 0.0)` to `(47.9, 48.82)` — `x1 = 47.9` is the met3 bottom plate
(0.5 µm wider than the 46.9 µm `capm` plate on each side, per `capm.3`);
`y1 = 48.82` is the met4 top-plate lead escaping the cell's top edge. Contents:
one 46.9 µm `capm` plate (89/44), one 47.9 µm met3 plate (70/20), **one** via3
cut at the plate centre (70/44), and three met4 shapes (71/20) forming the
0.42 µm lead.

| Port | x_um | y_um | Layer | Note |
| --- | --- | --- | --- | --- |
| `C0_BOT` | 0.0 | 23.95 | met3 (70/20) | the plate's own **left edge**, not a landing point — the 47.9 µm plate *is* the terminal. Every via2 into it is stepped `DECAP_VIA2_INSET_UM` = 2.0 µm inside the footprint instead, or `met3.enclosing.via2.1` fails |
| `C0_TOP` | 23.95 | 48.61 | met4 (71/20) | the 0.42 µm met4 lead the generator runs from the centre via3 out through the cell's top edge, so a top-plate tie arrives from the north on met4 and needs **no via at all**. The reported y is half the lead's width inside the bbox top (48.82) |

## Net list this assembly must route

Beyond each block's own already-closed internal wiring, per
`design/sar_adc_top.sch` / `design/sar_adc_top.spice`:

| Net | Members |
| --- | --- |
| `VINP` | external pin -> `sampling_frontend.VINP` |
| `VINN` | external pin -> `sampling_frontend.VINN` |
| `VDD` (analog) | external pin, `sampling_frontend.VDD`, `cdac_array.VDD`, `comparator.VDD`, `halflsb_offset.VDD` (since issue #401) |
| `VREFP` | external pin, `cdac_array.VREFP`, `halflsb_offset.VREFP` (since issue #401 — DR-009 injects the half-LSB step from this reference) |
| `VREFN` | external pin -> `cdac_array.VREFN` |
| `VCM` | external pin, `sampling_frontend.VCM`, `halflsb_offset.VCM` (since issue #401 — DR-009's idle leg) |
| `CLK` | external pin -> `sar_sequencer.CLK`, `top_glue.CLK` (since issue #401 the comparator is reached through `CLKN`, not directly — DR-008's `xinv_clkcap` sits in between) |
| `CLKN` | `top_glue.CLKN` -> `comparator.CLK` |
| `RST_B` | external pin -> `sar_sequencer.RST_B` |
| `TOP_P` | `sampling_frontend.TOP_P`, `cdac_array.TOP_P`, `comparator.VINP`, `halflsb_offset.TOP_P` (DR-009's matching dummy) |
| `TOP_N` | `sampling_frontend.TOP_N`, `cdac_array.TOP_N`, `comparator.VINN`, `halflsb_offset.TOP_N` (DR-009's offset injection) |
| `COMP_OUT` | `comparator.OUTP` -> `sar_sequencer.COMP_OUT` |
| `OUTN_NC` | `comparator.OUTN` -> `top_glue.OUTN_NC` (DR-009's matched dummy load; **no longer a dead end** — and route length/parasitics on it are a design concern, see "DR-009's matched pairs") |
| `SAMPLE_INT` | `sar_sequencer.PH_SAMPLE` -> `sampling_frontend.SAMPLE` |
| `DOUT<i>` (i=0..9) | `sar_sequencer.DOUT<i>` -> `top_glue.DOUT<i>` **and** external output pin `DOUT<i>`. `DOUT9` is in this row for the first time since issue #401: DR-008/DR-009 give it consumers (`xinv_dout9n`, the nine `xand_selp<i>`, `xdum_mux_n`, `xdum_xnor_n`) where under issue #56 it reached nothing but its own pad. **No `DOUT<i>` drives `cdac_array.SELp<i>` any more** — that was the pre-DR-008 unconditional drive |
| `SELp<i>` (i=0..8) | `top_glue.SELp<i>` -> `cdac_array.SELp<i>` (DR-008: `SELp<i> = DOUT9 AND DOUT<i>`, an `and2_1` output) |
| `SELn<i>` (i=0..8) | `top_glue.SELn<i>` -> `cdac_array.SELn<i>` (DR-008: `SELn<i> = DOUT9N AND DOUT<i>`) |
| `PH_B9` | `sar_sequencer.PH_B9` -> `top_glue.PH_B9`. **Previously dead-ended as `PH_B9_NC`**; DR-009 makes it half the half-LSB enable (`HALF_LSB_EN = BUSY AND NOT(PH_B9)`). Its nine siblings `PH_B8..PH_B0` and `PH_EOC` are still real DEF pins and still deliberately unconnected |
| `BUSY` | `sar_sequencer.BUSY` -> `top_glue.BUSY` **and** external output pin |
| `HALF_LSB_EN` / `HALF_LSB_ENN` | `top_glue.HALF_LSB_EN`/`ENN` -> `halflsb_offset.HALF_LSB_EN`/`ENN` |
| `DOUT9N` | **internal to `top_glue`** — `xinv_dout9n`'s output feeds the nine `xand_seln<i>` and nine `xxor_code<i>` inside that macro, so this level routes nothing |
| `ADCOUT<i>` (i=0..8), `DUMLOAD_MUX_NC`, `DUMLOAD_XNOR_NC` | `top_glue` outputs with no top-level port and no second consumer — they dead-end at the macro boundary by derivation, not by omission (see that macro's pin table) |
| `BOT_OFF_N` / `BOT_OFF_P` | **internal to `halflsb_offset`** — four terminals each, all inside the block |
| `VPWR` (digital) | external pin, `sar_sequencer`'s met5 PDN strap, `top_glue`'s met5 PDN straps, **and** `halflsb_offset.VPWR` since issue #401 (`XMoff_p_cmp`'s gate) (issue #355 — one net, **not** tied to analog `VDD`; see DR-010) |
| `VGND` (digital) | external pin, `sar_sequencer`'s met5 PDN strap, `top_glue`'s met5 PDN straps, **and** `halflsb_offset.VGND` since issue #401 (`XMoff_p_refp`'s gate) (issue #355 — one net, **not** tied to analog `GND` *in metal*; see DR-010 and, for what the substrate does regardless, DR-012) |
| `GND` (analog) | external pin, `comparator.GND`, `sampling_frontend.GND`, `cdac_array.VSS`, `halflsb_offset.GND` (issue #362 drew the pad on the first of those, then the only drawn analog-ground conductor here; issue #377 added the next two inside their own sub-block layouts and the met3/met4 mesh that joins them; issue #401 added the fourth, teeing onto the same `cdac_array` corridor conductor that block's own `VSS` tap uses, and the mesh-ablation probe confirms it is load-bearing — cutting the mesh takes `GND` from one island to **three**, the new one being this terminal. The substrate joins them regardless — that is DR-012's point, not this route's; what the mesh adds is a drawn path `klt drc` grades. See DR-012 and DR-013) |
| `Cdecap_a` (`VDD`/`GND`) | **two** placed `cap_mim_m3_1` unit cells across the analog pair — `MF = 2`, 8.870 pF, DR-017, placed by issue #440. The only devices this assembly's own top level instantiates; every other row here routes between sub-blocks. Bottom plates tap `comparator.GND`'s own met4 stub on met2; top plates tap `comparator.VDD`'s own met4 column on met4. See "On-die decoupling (DR-017)" |
| `Cdecap_d` (`VPWR`/`VGND`) | **two** placed `cap_mim_m3_1` unit cells across the digital pair — same size and value, same record. Each reaches its own met5 rail through one via4. See "On-die decoupling (DR-017)" |

**22** top-level external chip pins in total: `VINP, VINN, VDD, VREFP, VREFN,
VCM, CLK, RST_B, DOUT9..DOUT0, BUSY, VPWR, VGND, GND` (matching
`design/sar_adc_top.sym`'s own pin list exactly, in order). `VPWR`/`VGND` were
added by issue #355 and `GND` by issue #362; before #355 this list read
"Twenty … pins in total" and then named nineteen, which the LVS pin counts
(19/19/19) had always reported correctly.

The layout side still promotes **21** of those 22, and that is not a missing
pin: `GND` and `VGND` are one extracted net (`GND|VGND|VSS` since issue #377
joined `cdac_array`'s own `VSS` label to it — the shared p-substrate), so one
promoted layout pin answers both reference ports, which the LVS `matched=22`
count records. See DR-012 and DR-013.

## DR-009's matched pairs: two things no verdict here can grade (issue #401)

`klt drc` grades shapes. `klt lvs` grades devices and nets. `klt erc` grades
connectivity. **All three report an identical result for a matched pair and a
scattered one**, and DR-009 adds two matched pairs to this level. So each gets
its own standing assertion in `bin/build_layout.py`, measured from the geometry
that module actually draws and written into the record's own
`composition.json` — not argued in prose, because prose is what decayed last
time.

### The two offset-cap top-plate legs (`TOP_N` / `TOP_P`)

DR-009's `_p`-side network injects nothing: `XMoff_p_refp`'s gate is tied to
`VGND` and `XMoff_p_cmp`'s to `VPWR`, so it is held off. Its only job is that
**both** comparator top plates see the same capacitance and the same switch
junction parasitics. A route that reaches one of them 10 µm sooner than the other
re-introduces exactly the imbalance the dummy exists to remove.

`halflsb_offset`'s own `TOP_N`/`TOP_P` pins are a fixed 16.0 µm apart (DR-009's
matched-pair translation pitch), and the two nets' nearest existing conductors
are `cdac_array`'s own `TOP_P` met4 escape at x = −2.4 and this module's own
`TOP_N` met4 column at x = 260.0 — i.e. in opposite directions. So
`HALFLSB_OFFSET`'s `dx` is **solved**, not chosen: it is the value that equalises
the two legs' drawn length. `_check_halflsb_symmetry()` recomputes both from the
drawn coordinates on every run and raises unless they agree to within
`HALFLSB_TOP_LEG_TOLERANCE_UM` = 0.01 µm (ten database units). On the current
record both are **165.430 µm**, delta **0.0000 µm**.

`layout/halflsb-offset/README.md`'s own "Matching is a construction property, not
a claim" argues the `_n`/`_p` congruence *inside* that block and explicitly stops
at its boundary. This is the composition-level half of the same argument.

### The dummy comparator load (`COMP_OUT` / `OUTN_NC`)

DR-009's `xdum_mux_n` (`mux2_1`) and `xdum_xnor_n` (`xnor2_1`) exist so
`comparator.OUTN` sees the same load as `comparator.OUTP`. The **gate** half of
that match is identical by construction — the same two cell types on the same two
input pins, which `bin/check-composition-parity.py` asserts against
`design/sar_adc_top.spice` — so what is left to go wrong is the **wire** half,
which is this composition's own doing and nothing else's. DR-009's Consequences
section says exactly that: *"Routing parasitics on `COMP_OUT` and `OUTN_NC` are
not in this netlist and will not match by default; layout (#103) must treat the
two comparator output nets as a matched pair."*

It is treated as one, and it cannot be driven to zero. `OUTN_NC` is routed as a
deliberate near-mirror of `COMP_OUT` — its own exclusive west corridor
(x = −18.0, beside `COMP_OUT`'s −12.0), its own jog row (224.4, beside
`COMP_OUT`'s 223.7) — but the two have different destinations: `COMP_OUT` ends at
`sar_sequencer`'s own right-edge I/O column 150 µm south of the comparator,
`OUTN_NC` at a `top_glue` top-edge pin 56 µm further east and 81 µm north of it.
Mirror-shaped is not congruent.

So the shorter net carries a **solved matching extension**: its own met4 corridor
column, continued south past its channel row into free field, of the length that
equalises the pair's drawn conductor (`_outn_match_stub_y()`). That tail is
dead-ended, so it costs this net no resistance; what it adds is the capacitance
the two paths otherwise differ by. Its southern limit, `OUTN_MATCH_STUB_Y_MIN` =
−155.0 µm, is bounded by three facts and no preferences: it is north of both
`sar_cross_to_analog` basement legs (−160.7, −161.4, whose westward runs end at
x = −12.0 and −14.0, so this column never meets either on any layer); it is
inside the composition's own existing extent (y0 = −161.600), so the extension
grows no die; and the nearest met4 in that y band is 10 µm away.

On the current record the extension bottoms out at that limit and the residual is
**6.5 %** of the larger net's drawn top-level conductor (`COMP_OUT` 258.271 µm²,
`OUTN_NC` 241.379 µm², per-layer breakdown in `composition.json`), against a
declared bound of **10 %**. The bound is set from the achieved residual with
headroom, **not** from a specification: its only job is to make the next
floorplan change that *widens* the imbalance fail loudly. Narrowing it further is
a routing change, and would need a serpentine rather than a straight tail.

**This figure bounds the geometry; it does not stand in for the electrical
check.** DR-009 asks for a post-extraction re-run of
`sim/full-conversion-transient/`, which is not this flow's to run and has not
been run — see "Remaining work" below.

## GND / VPWR / VGND: not a routing job (mostly)

Worked out from `klt extract --deck sky130`'s own documented substrate
synthesis (`layout/sampling-frontend-wells/README.md`, `layout/sampling-frontend/reference.spice`'s
header) plus `design/sar_adc_top.spice`'s own `.GLOBAL GND`/`.GLOBAL VDD`
declarations and its item-2 "known integration gap" note:

- **Analog `GND` needs no wire between the three blocks to reach a matching
  LVS verdict — and is wired between them anyway, on purpose (issues #362 and
  #377, [`DR-012`](../../spec/decision-records/DR-012-analog-ground-pad.md) and
  [`DR-013`](../../spec/decision-records/DR-013-analog-ground-mesh.md)).**
  `klt extract`'s sky130 deck synthesizes every NMOS/PMOS-body's p-substrate
  connection as one globally-shared substrate net *regardless of drawn
  geometry* — so before #377, `sampling_frontend`'s GND (no drawn pin at all)
  and `cdac_array`'s VSS (also no drawn pin) reported as the same net the deck
  assigns `comparator`'s real, drawn `GND` pin to, with **no wire required
  between the three blocks for this assembly to reach a matching verdict** on
  that specific net.

  That is a statement about the *verdict*, and it was allowed to stand in for
  a statement about the *design* for too long. The return path the deck was
  papering over is p-substrate resistance under the one device whose decision
  is referenced to it. Since #377 all three blocks draw a real ground terminal
  (`sampling_frontend.GND`, `cdac_array.VSS` — both added in those sub-block
  layouts) and this module ties them into one drawn conductor; the LVS verdict
  is unchanged by that, which is exactly why the mesh carries its own
  ablation evidence rather than pointing at a clean report. See "The analog
  ground pad and mesh" below.

  **Confirmed on the composed extraction, not just inferred from the per-block
  READMEs** (the caveat this paragraph used to carry):
  `reports/20260924-234053-66dca3c/extract.json` reports one net named
  `GND|VGND|VSS` carrying **692 devices** — the analog ground, the standard
  cells' substrate ties and the p-substrate, all one node, with
  `merged_net_labels` naming all three labels on it (it read `GND|VGND` at 692
  devices in the pre-#377 record; the third label is `cdac_array`'s own new
  `VSS` pin joining the merge, not a new node). That is the mechanism working
  as documented, one level up, and it is also the reason DR-010's domain
  partition can only ever be about *metal return paths and pads*, never about
  galvanic isolation.

  What the auto-merge never supplied is a **terminal**. Until #362 this block
  had `.GLOBAL GND` and no top-level `GND` pin anywhere, so the one net every
  analog device returns through had nothing a package could bond to, while
  `VDD` did. `klt erc` cannot see that distinction (one island is one island,
  pin or no pin), which is why it passed throughout. See "The analog ground
  pad" below for the geometry and DR-012 for the decision.
- **`VDD` (analog) is a real net and must be routed** between
  `sampling_frontend`, `cdac_array`, and `comparator` (and the external
  `VDD` pin) — it is not part of the substrate auto-merge.
- **Digital `VPWR`/`VGND` are ONE independent supply domain with their own
  top-level pins — resolved 2026-09-24 by issue #355 and
  [`DR-010`](../../spec/decision-records/DR-010-digital-supply-domain-partition.md).**
  They are **not** tied to the analog `VDD`/`GND` anywhere on-die; they are
  two distinct `.GLOBAL` nets (`design/sar_adc_top.spice` lines 323–324, since
  issue #258), each now also a formal top-level port of `sar_adc_top`, and the
  layout ties `sar_sequencer`'s and the digital glue macro's own met5 PDN straps
  together and out to a pin of that name. Both domains sit at the same 1.8 V
  supply point (DR-001); the partition is of *domains and pins*, not voltages,
  and the star point between them is off-die. Read DR-010 for the
  substrate/supply-noise reasoning and for what that reasoning does **not**
  claim (nothing in `sim/` measures the coupling).

  <details>
  <summary>Superseded reading (pre-#355), kept because several documents still
  cite it</summary>

  This section used to say: "*Neither `VPWR` nor `VGND` is declared `.GLOBAL`
  in `design/sar_adc_top.spice`, and neither is a formal port of the
  `sar_sequencer` subckt call at the top level — so by ordinary SPICE hierarchy
  scoping, `sar_sequencer`'s own internal `VPWR`/`VGND` is a different net from
  the glue macro's. **Do not tie them together.**"

  Two things were wrong with it by the time #355 read it. The `.GLOBAL` half
  had been **false since issue #258** (which added the `lvpwr1`/`lvgnd1`
  `global=true` label instances precisely so each rail would be one net across
  the hierarchy) — the prose was never updated, and
  `bin/generate-lvs-reference.py` had encoded the stale reading as
  `VPWR_SEQ`/`VPWR_SELN`. The "do not tie them" half was a *scoping* claim
  doing duty as a *physical* one: schematic scoping says nothing about whether
  a laid-out block is powerable, and item 11 graded the physical question FAIL.

  </details>

**Graded: the supply-continuity half now passes; item 11 as a whole is still
unmet (2026-09-24).** T1 checklist item 11 (Power delivery — structural,
klayout-tools#2025) grades the *physical* question — is the supply connected to
what it powers. Its first run (issue #344,
`erc-reports/20260923-143401-1ee4ba8/`) came back FAIL: `VPWR` and `VGND` each
resolved to **two** disconnected electrical islands, neither reaching a
top-level supply. Issue #355 fixed the layout, not the gate (the spec's graded
fields hash identically on every run — see the table below), and
`erc-reports/20260924-190825-f3622fc/` reported `erc_status: clean`, 0
findings — all four declared supplies at exactly one island each, no
`erc.supply_short`. The current record,
`erc-reports/20260924-230820-3e79547/` (issue #364), reports the same on the
layout that now also carries a drawn analog `GND` pad. **The item still does not
render `met`**:
`klt signoff` renders it `unmet` / `check_failed`, because its grading path
(`_grade_power_delivery`) checks the cited LVS part *first* and item 4's LVS is
still `mismatch` (klayout-tools#1878) — so the continuity half being clean is
not what the reason is about. Behind that sits a second, latent reason the run
never gets to: the item also requires zero `erc.missing_tie` from a tie the run
actually checked. Since issue #677 the spec declares n-well `ties[]` (klayout-tools#2169
is fixed in the pinned 0.6.0) and `erc-reports/20261017-193237-9522693e/` computes them: 28
`erc.missing_tie` findings, no false `erc.supply_short` — see that record's
`record.md` for what the 28 are. See "Structural supply check
(`klt erc`, T1 item 11)" below.

### The digital-rail route itself (issue #355)

`bin/build_layout.py`'s `digital_supply_rail()` — **one met5 rectangle per
rail, no via anywhere.** This is what open question 2 below had left untried.
The two macros are placed at the same `dy` (`OFFSETS`), so `sar_sequencer`'s
met5 strap for a rail and at least one of `top_glue`'s straps for the same
rail occupy the *same* global y band:

| Rail | Global y band (µm) | `sar_sequencer` strap x | `top_glue` strap x | Rail rectangle x |
|---|---|---|---|---|
| `VPWR` | −120.88 … −119.28 | 23.4175 … 61.5975 | 86.055 … 153.215 | 15.0 … 187.0 |
| `VGND` | −134.48 … −132.88 | 23.4175 … 61.5975 | 86.055 … 153.215 | 15.0 … 192.0 |

(Updated for issue #401's re-composition; the glue macro in the third column was
`seln_inverters` at 89.9875 … 172.2075 / 171.8675 before it. `top_glue` carries
**two** stripes per rail rather than one — its second pair sits at
−93.68 … −92.08 (`VPWR`) and −107.28 … −105.68 (`VGND`), well inside this
rectangle's own y band's clearance, and `_check_digital_rail_clearance()` grades
every one of them. The rail rectangles reach further east than the macro straps
because each also has to give its own decoupling pair's via4 a landing in open
field — see "On-die decoupling (DR-017)".)

A rectangle spanning that band is therefore *colinear* with both straps — same
layer, same 1.6 µm width (`m5.1`'s own minimum, which is what both macros'
`klt place-and-route` drew) — so it merges into one polygon rather than
landing on anything. Three consequences, none cosmetic:

- **No via4 riser is needed**, so nothing has to satisfy `m5.3` (0.31 µm met5
  enclosure of via4) or `m5.4` (4.0 µm² minimum area — sixteen times the area
  of this module's own `ISLAND_PAD_UM` pad) on a freestanding pad. This module
  draws no met5 pad at all, and `MET5` is deliberately left out of
  `build_layout.py`'s `_METAL_CHAIN` so a future `riser(..., MET5)` fails loudly
  instead of minting an illegal pad.
- **No new spacing relation appears inside either macro.** Over each macro's
  own footprint the rectangle is geometrically identical to the strap it merges
  with, so the merged polygon's edges are the strap's own — already legal
  against that macro's own neighbouring straps, which sit 12.0 µm away in y
  (7.5× `m5.2`).
- **It crosses no other net.** The rectangle is horizontal and every strap is
  horizontal; `_check_digital_rail_clearance()` asserts every *other* strap's y
  band clears this one by at least `m5.2`, and that neither rail's west stub
  enters any other placed block's bbox. It passes *over* both macros' met4 PDN
  columns, which is not a connection without a via4.

The top-level `VPWR`/`VGND` pin labels land at `x = 18.0`, on the stretch of
each rectangle that lies west of both macros' footprints — so the promoted pin
is unambiguously on conductor this module drew (`--pin-source-cells` would not
promote a macro-internal label anyway). Top-level pins go 19 → **21**.

`klt drc` grades this geometry rather than the README arguing it: the pinned
0.6.0 deck authors `met5.width.1` / `met5.space.1` / `met5.area.1` (see
`reports/20260924-190817-f3622fc/drc.json`'s `coverage.rules_checked`) and the
record is clean, 0 violations. The `klt erc` cross-checks that show the met5
rectangle is what actually joins the two islands — including an ablation
against the pre-#355 GDS — are in `erc-reports/20260924-190825-f3622fc/`'s own
"Cross-checks".

### The analog ground pad (issue #362) and mesh (issue #377)

`bin/build_layout.py`'s `analog_ground_mesh()` — **one met3 trunk, three met4
droppers, one met3-column-plus-met1-row half-LSB leg, one pad label**, joining
**four** members. Issue #362 drew the pad alone (a via riser on
`comparator`'s own `GND` met1 pin, global `(101.5, 193.8)`, plus a met4 stub
running **south** to `y = 170.0` where the top-level `GND` pin label sits);
issue #377 added the mesh below it, joining the two analog blocks whose own
ground terminals that same issue drew inside their sub-block layouts
(`sampling_frontend.GND`, `cdac_array.VSS`) to the same conductor; issue #401
added a fourth member, `halflsb_offset`'s own `GND` terminal, which tees onto
the `cdac_array` corridor column rather than onto the trunk. The pad's own
coordinate did not move.

| | |
|---|---|
| Members | `comparator.GND` met1 local `(1.3, 20.0)` → global `(101.5, 193.8)`; `sampling_frontend.GND` met2 local `(39.97, 52.32)` → global `(103.795, 140.57)`; `cdac_array.VSS` met1 local `(1.00, −31.60)` → global, same (that block is the floorplan's origin); `halflsb_offset.GND` met2 local `(3.70, 11.83)` → global `(123.151, 78.83)` (issue #401) |
| Trunk | met3 at `y = 165.0`, `x` −16.2 … 104.0 — in the open channel between `sampling_frontend`'s top edge (147.22) and `comparator`'s bottom edge (176.3) |
| Droppers | met4 at `x` 101.5 (comparator, `y` 164.8 … 194.0), `x` 103.795 (sampling_frontend, `y` 140.37 … 165.2), `x` −16.0 (the cdac corridor, `y` −31.8 … 165.2) |
| cdac escape | met3 at `y = −31.6`, `x` −16.2 … 1.2 — inside the array's confirmed-clear switch-row band |
| half-LSB leg (issue #401) | **not** a trunk dropper: `halflsb_leg("GND")`'s own two-segment shape — met3 column at `x = 123.151`, `y` 58.9 … 79.03 (down out of that block's footprint), then met1 row at `y = 59.1`, `x` −16.2 … 123.351, running **west** onto the same `x = −16.0` cdac corridor column `cdac_array.VSS` already climbs, with a met1 → met4 riser at that landing. Recorded in `analog_ground_mesh()`'s own `segments` as `halflsb_column` / `halflsb_row` |
| Pin label | met4.pin (`71/5`) at `(101.5, 170.0)`, unchanged from #362 |

Five things about that shape are load-bearing:

- **The trunk is met3 and every dropper is met4.** Four of
  `sampling_frontend`'s own pins (`TOP_P`, `TOP_N`, `VDD`, `SAMPLE`) cross this
  channel northbound on met4 at `x` 65.585 … 108.345; a met4 trunk would short
  every one of them. This is `analog_leg()`'s own layer-split rule, and the
  mesh is literally built from two `analog_leg()` calls sharing `GND_MESH_Y`
  as their jog row — the same primitive every other analog-region net here
  uses, including the degenerate `(x, y) → (x, y)` form that tees the
  comparator dropper in.
- **The cdac leg goes the long way round, for the same reason `VDD`'s does.**
  That block's `VSS` tap sits ~200 µm south, deep inside the array's own
  footprint, so the leg risers to met3 *inside* the switch-row band (verified
  free of that macro's own met3/met4 across its full width, re-confirmed
  against the post-#377 GDS), exits west past the array's edge, and climbs an
  exclusive met4 corridor track at `x = −16.0` — 2.0 µm west of
  `SAMPLE_INT`'s own crossing column, 4.0 µm east of the external `VDD` pin's
  met4 landing.

- **South, not north.** Every other analog net leaves its pin northward into a
  per-net `analog_leg` jog row. `GND` cannot: `comparator`'s own `CLK` column
  rises to met4 at `x = 102.1` and runs north from `y = 198.3`, **0.6 µm** from
  this pin's own x — two 0.4 µm met4 wires sharing that gap leave 0.2 µm, and
  `m4.2` needs 0.30 µm. Running south instead puts the two columns' `y` spans
  4.1 µm apart, so they never face each other at all. Issue #362 asserted that
  as a pin-y-ordering argument; since #377 `_check_analog_ground_mesh()`
  asserts the thing itself, **geometrically**: every met3/met4 shape the mesh
  draws is checked against every met3/met4 shape the rest of this module draws
  and must clear it by `m3.2`/`m4.2` — with *touching* an explicit failure,
  because a mesh shape that touches another net's shape has merged `GND` with
  it. That covers the `CLK` case exactly (their real separation is 4.2 µm)
  instead of re-deriving it, and it covers the other 700-odd shapes too. A
  future re-route fails in `build_layout.py` rather than in `klt drc` — and
  the check is live, not decorative: moving the mesh corridor onto
  `SAMPLE_INT`'s column raises "they TOUCH, which merges GND with another
  net", and moving it 0.02 µm inside the limit raises the spacing message.
- **It crosses nothing on the way out.** `comparator` draws **no met3 and no
  met4 at all** (direct merged-`Region` dump of its committed GDS: layers
  65/20, 66/20, 66/44, 67/20, 67/44, 68/20, 68/44, 69/20, 64/20, 65/44 only),
  so the stub passes over that macro's own footprint on an empty level, and the
  stretch below it — `y` 147.22 … 176.3, the channel between `sampling_frontend`
  and `comparator` — holds no block bbox. The same assertion checks the label
  lands in that channel rather than inside either macro.
- **The pad still has no horizontal leg of its own.** The mesh trunk is not
  one: it runs 5 µm *below* the label, joining the three blocks whose legs land
  on it (the fourth member's leg lands on the cdac corridor column instead),
  and is not in series with the pad. Grouping this pin with the other analog
  supply pins in the west corridor would still cost ~130 µm of met3 on a new
  exclusive jog row, crossing four met4 corridor columns, in series with the
  one net where series metal buys nothing. There is no pad ring in this
  composition — every pin label sits where its own net's conductor already is
  — so the grouping has no consumer yet. DR-012 records the trade and marks the
  position provisional.

`klt drc` grades this geometry rather than the README arguing it:
`reports/20260924-234053-66dca3c/drc.json` is clean, 0 violations — and since
the pinned 0.6.0 deck authors `met1.area.1` … `met5.area.1` (see "Minimum-area
rules" above), that verdict now covers minimum area too. The independent
cross-check agrees, re-run on this record's own GDS after issue #363 corrected
the script's property-aware-merge bug: **0** shapes below every one of
`m1.6`/`m2.6`/`m3.6`/`m4.4a`/`m5.4`, the same **0** the pre-#377 GDS
(`reports/20260924-214710-b323061/`) measures under the same corrected script.
The mesh shows up in that readout only as polygon counts — met1 1503 → 1504,
met2 1518 → 1519, met3 1342 → 1345, met4 29 → 31 — all above threshold, because
every riser pad that stands alone on its own layer is `ISLAND_PAD_UM`-sized for
exactly this reason.

### Why the mesh needs an ablation, and what it showed

A clean DRC/LVS/ERC pass is **not** evidence that this mesh exists, let alone
that it works, and saying so is the whole point of recording it this way.
`klt extract`'s sky130 deck ties every NMOS body to one synthesized global
substrate net regardless of drawn geometry, so the composed layout reported a
single 692-device `GND|VGND` net *before* the mesh was drawn
(`reports/20260924-214710-b323061/extract.json`) and reports the same
692-device net after it — now named `GND|VGND|VSS`, the only visible
difference being that `cdac_array`'s newly drawn `VSS` label joined the
merge. `klt erc`'s "one island" verdict
on `GND` likewise read `1` before and reads `1` after. Reading either as proof
that this assembly's analog blocks' grounds are joined *in metal* is exactly the
reading error DR-012 exists to retire, one level down.

`bin/probe-ground-mesh.py` is the measurement that separates the two claims.
It rebuilds this assembly twice from the record's own committed sub-block GDS
— once as shipped, once with `build_layout.py --ablate-ground-mesh`, which
draws DR-012's pad exactly as #362 shipped it and omits *only* the mesh: #377's
droppers, trunk and sub-block risers, and the fourth leg issue #401 teed onto it
— and grades both against the byte-identical ERC supply spec:

| Variant | `erc_status` | `GND` |
|---|---|---|
| full (as shipped) | `clean`, 0 findings | one island |
| mesh ablated | `violations`, 1 finding | `erc.unconnected_net`: *"declared net 'GND' resolves to 3 disconnected electrical islands (expected exactly one)"* |

The ablated run names **three** islands. The record states each one's layer,
bbox (in nm; converted to µm below) and shape count but not which block it
belongs to — the attribution column is this composition's own placement
arithmetic (`OFFSETS` / `BBOX` in `bin/build_layout.py`), not prose:

| # | Layer | bbox (µm) | shapes | The drawn terminal left stranded |
|---|---|---|---|---|
| 1 | `met1` | 122.851 … 139.451 × 65.2 … 78.98 | 5 | `halflsb_offset`'s own `GND` — the **fourth member, added by issue #401**; this bbox sits inside that block's placed footprint (x 119.051 … 150.081, y 64.6 … 84.04) |
| 2 | `met1` | 103.495 … 130.115 × 86.45 … 140.72 | 13 | `sampling_frontend`'s own ground — the one island carried over unchanged from the #377-era readout |
| 3 | `met3` | 100.2 … 227.9 × 150.0 … 197.9 | 10 | `comparator`'s ground with DR-012's pad, **plus the two analog decap bottom plates that tap it** (DR-017, placed by issue #440): `decap_a1`'s own met3 bottom plate is what carries this island's right, bottom and top edges (180.0 + 47.9 = 227.9; y 150.0 … 197.9), and `--ablate-ground-mesh` still draws the met4 stub those plates reach |

`VDD`, `VPWR` and `VGND` are unmoved between the variants, as controls, and the
full variant's recomposed GDS is **byte-identical** (sha256) to the record's own
— so the two runs differ by the mesh and nothing else.

**Only one of those three islands is one the earlier, 2-island readout named.**
That superseded measurement is still committed, at
`erc-reports/20260924-234116-66dca3c/ground-mesh-ablation.json` (issue #377's
record — `erc-reports/` is append-only, so the pre-#401 reading stays readable
rather than being overwritten), and it reported island 2 at exactly the bbox
above plus one other: `met4`, 100.2 … 102.62 × 169.8 … 197.8, 6 shapes. The
current 3 are **not** "those 2 plus a new one": island 1 did not exist then —
#401's leg is what the ablation now also removes, stranding that block's own
terminal — and island 3 is that met4 comparator island **grown**, onto met3 and
across to x = 227.9, by #440's two decap cells joining it. Reading the new count
as an unchanged pair with a third appended would get island 3's layer and extent
both wrong.

**That island count covers three of the mesh's four legs, not four**, and the
gap is a naming one rather than a wiring one: `comparator`, `sampling_frontend`
and — since #401 — `halflsb_offset` all label their terminal `GND`, while
`cdac_array`'s is labelled `VSS` (its own schematic port name), which the graded
ERC spec does not declare — so that leg's orphaned island in the ablated run has
no declared name for `klt erc` to report. The mesh grew a fourth leg between the
two readouts, but the mechanism did not change: the uncounted leg is still
`cdac_array`'s, for the same reason. Reading the 3-island finding as covering all
four would be a smaller copy of exactly the over-read this whole section
exists to retire, so the probe asks a second question. It re-grades the same
two GDS against a **scratch** spec — the graded one plus a `VSS` supply entry,
written to the work directory and never committed:

| Variant | graded spec | scratch spec (`+VSS`, diagnostic) |
|---|---|---|
| full (as shipped) | `clean` | `erc.supply_short`: *"declared nets 'GND' and 'VSS' are electrically the same net (shorted together)"* |
| mesh ablated | `GND` splits into 3 islands | no `GND`/`VSS` short — `GND` splits into the same 3 islands instead |

A short between two declared supplies is normally a defect; here it is the
measurement. `klt erc` sees drawn conductor and nothing else, so "these two
labels are one electrical net" is a statement about *metal* — which is
precisely what the `cdac_array` leg claims, and it is present only when the
mesh is. The graded spec deliberately does **not** declare `VSS`: doing so
would turn this block's own T1 item 11 record red over a short that is the
design.

The summary of both passes is committed at
`erc-reports/20261001-211722-1ca34e6/ground-mesh-ablation.json` (the ablation is
not re-minted by later ERC records: see `erc-reports/20261017-193237-9522693e/record.md`), which is where every number stated in the present tense above comes
from; the script exits 3 if **either** prediction fails, so a mesh that stopped
mattering — in whole or in that one leg — would turn the check red rather than
quietly passing.

The earlier, narrower ablation from #362 — cut `via3` and the pad separates
from `comparator`'s ground — is in the previous ERC record's own
"Cross-checks".

### On-die decoupling (DR-017)

[`DR-017`](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)
(issue #431, PR #449) sizes **one `sky130_fd_pr__cap_mim_m3_1` per supply
domain at `W = L = 46.9 µm`, `MF = 2` → 8.870 pF each**: `Cdecap_a` across the
analog `VDD`/`GND` pair, `Cdecap_d` across the digital `VPWR`/`VGND` pair, both
in `design/sar_adc_top.sch`/`.spice`. That record deliberately left the layout
to a separate pass — issue #440, whose record is
`reports/20260926-081248-203cca3/` and whose ERC record is
`erc-reports/20260926-081822-203cca3/`.

**`MF = 2` is drawn as what it is: two matched 46.9 µm unit cells per domain,
four placements in all.** The unit is `klt gen cap_array` at `num = 1`, the same
generator at the same plate size that `layout/sampling-frontend/` already ships
DRC-clean for its own `Csamp_{p,n}`. The two shapes issue #440 named were (a)
teach `bin/build_layout.py` to draw the met3/`capm`/via3/met4 stack by hand, or
(b) build the decap as its own sub-block with its own generator and DRC record.
**Neither was chosen; a third was.** The cell is generated *inside this flow*
(`run-flow.sh` step 2b, from `build_layout.py`'s own `DECAP_GEN_PARAMS` via
`decap.request.json`) and placed as four more `blocks[]` entries in the same
`klt gen-compose` request the six sub-blocks use. That buys (a)'s single flow
and single record without (a)'s hand-drawn MiM stack, and it buys (b)'s
already-proven generator without a fifth directory whose only content would be
one 47.9 µm cell. `--verify-decap` then asserts the generator's own reported
bbox and both port positions against the placement tables on every run, so a
`klt` bump that moves the cell fails the flow instead of silently mis-tieing
four capacitors.

#### The met3/met4 real-estate question, answered by measurement

DR-017's Decision §3 allocates 8798.44 µm² of `capm` — 8.14 % of the composed
die — on the argument that a MiM cap is a **back-end** device and can therefore
sit *over* sub-blocks that route below met3. Its own "Open items" says that
argument was never checked against the composed die's actual back-end
occupancy. `bin/probe-decap-sites.py` checks it:

```
layout/sar-adc-top/bin/probe-decap-sites.py \
  --record   layout/sar-adc-top/reports/20260926-081248-203cca3 \
  --baseline layout/sar-adc-top/reports/20260924-234053-66dca3c
```

committed as `reports/20260926-081248-203cca3/decap-ties.json`. Back-end
occupancy of the **last pre-placement** composed die (`...-66dca3c`), against
its own 280.450 × 385.500 µm = 108113.475 µm² bounding box:

| layer | shapes | merged area | share of die |
|---|---|---|---|
| met3 | 1639 | 12996.221 µm² | 12.02 % |
| via3 | 1487 | 59.354 µm² | 0.06 % |
| met4 | 235 | 3526.432 µm² | 3.26 % |
| via4 | 17 | 10.880 µm² | 0.01 % |
| met5 | 33 | 896.090 µm² | 0.83 % |
| `capm` | 1028 | 8280.162 µm² | 7.66 % |

**So the budget is confirmed placeable, and it is not close.** met3 — the
tightest of the six, because it is both a routing plane *and* the MiM bottom
plate — was 88 % free; met4 was 97 % free. Two free rectangles hold all four
units with a 1.0 µm keep-out and **zero** clash against any of those layers:

| corridor | rectangle | size | units that fit | clash |
|---|---|---|---|---|
| analog — east of `comparator`, north of `sampling_frontend` | (120.0, 139.5)–(258.5, 219.5) | 138.5 × 80.0 µm | 2 × 1 | 0 µm² |
| digital — east of `top_glue`, south of `cdac_array` | (193.0, −165.0)–(260.2, −6.0) | 67.2 × 159.0 µm | 1 × 3 | 0 µm² |

The digital pair is stacked in *y* rather than side by side because that
corridor is 67.2 µm wide: one 47.9 µm unit fits across it, two do not. The four
placed footprints (`decap_a0` (128.0, 150.0), `decap_a1` (180.0, 150.0),
`decap_d0` (196.0, −150.0), `decap_d1` (196.0, −98.0)) each report **CLEAR**
against the pre-placement geometry grown by the keep-out.

**Two consequences worth stating plainly.** First, **the allocation cost no die
area at all**: both sites are inside the *pre-existing* bounding box, which the
new record reports unchanged at 280.450 × 385.500 µm, so nothing was displaced
and nothing grew. DR-017's "8.14 % of the die" is therefore an overstatement of
the cost in the only currency that matters here — it is 8.14 % of the die's
*`capm` layer*, not 8.14 % of its area budget. Second, **finding more free
met3/met4 than DR-017 assumed is not licence to raise `MF`.** DR-017 Amendment A
(issue #431) measures the response as *saturating*: `MF = 2` already captures
98.2 % of what `MF = 32` achieves, so the extra capacitance the free field could
hold buys 0.495 mV. The measurement above closes the area question; it does not
reopen the sizing one.

#### How each capacitor reaches its domain

The two terminals are reached on **different layers, for a deck reason rather
than a floorplan one**. sky130's extraction deck removes every met3 shape that
interacts with a `capm` plate from generic met3↔met4 (via3) connectivity — that
exclusion is what stops the cap's own DRM-required centre via3 from reading as a
plate-to-plate short. So a **bottom plate is reachable only from below**
(via2 from met2) and a **top plate only from above** (met4, merging with the
unit's own met4 lead); a new met3 shape anywhere inside a unit's footprint would
short the two plates outright.

| tie | path | conductor |
|---|---|---|
| `Cdecap_a` return (`GND`) | met4→met2 riser on `comparator.GND`'s own met4 stub at y = 172.0, met2 east under both units, via2 up 2.0 µm inside each bottom plate's west edge | met2, 2.0 µm |
| `Cdecap_a` supply (`VDD`) | met4 strap at y = 216.0 east from `comparator.VDD`'s own met4 column, one met4 column down onto each unit's own top-plate lead — **no via on this net** | met4, 2.0 µm |
| `Cdecap_d` supply (`VPWR`) | one via4 off the met5 rail at x = 185.0, met4 strap east, one met4 column north through both leads | met4, 2.0 µm |
| `Cdecap_d` return (`VGND`) | one via4 off the met5 rail at x = 190.0, met4→met2 riser, an L of met2 (east, then north), via2 up into each bottom plate | met2, 2.0 µm |

Every conductor here is **2.0 µm wide — 5× this module's own `WIRE_W`** — and
both digital ties leave their rail at the rail's own centre-line y, so neither
adds a bend the rail does not already have. `DIG_RAIL_EAST_X` extends each met5
rail east past the glue macro's own strap to give the via4 a landing in open
field; that is the same same-layer merge the rails' west stretch already is, so
it creates no new met5 spacing relation and needs no via of its own.

The analog return deliberately taps **`comparator.GND`'s own met4 stub**, not
the mesh trunk. Two reasons, both asserted in `_check_decoupling_caps()` rather
than left to this prose: it is the shortest path to the comparator, whose
decision reference is the node DR-012 and DR-017 both care about; and it is the
one piece of analog-ground conductor `--ablate-ground-mesh` still draws, so the
decoupling pair is **identical in both build variants** and
`bin/probe-ground-mesh.py`'s two arms still differ by the mesh and nothing else.
That is confirmed in the new ERC record, not just argued: `controls_unmoved:
true` / `controls_moved: []` — ablating the mesh moves `VDD`, `VPWR` and
`VGND`'s island counts not at all, which it would not if either digital tie had
accidentally reached analog ground.

#### What the placement costs in series resistance — DR-017's own open residual

DR-017's measured benefit was obtained with an **ideal** capacitor, and its
closing open item names the series resistance of the route as the one thing that
can erode it. Nothing this flow grades can see it: `klt drc` grades shapes,
`klt erc` is a connectivity model with no resistance in it, and LVS here is a
pre-existing mismatch. `probe-decap-sites.py` therefore builds a lumped DC
ladder for each tie from the **same `build_layout.py` constants
`decoupling_caps()` draws from**, evaluates it with the PDK's own
`libs.tech/ngspice/r+c/res_typical__cap_typical.spice` values
(`rm2 = 0.125`, `rm3 = rm4 = 0.047 Ω/sq`; `rcvia2 = rcvia3 = 3.41 Ω/cut`,
`rcvia4 = 0.38 Ω/cut`), and — the part that makes it worth reading — **verifies
every wire segment against the rectangles the record's own `draw.request.json`
actually carries**, failing the flow if the model has drifted from the layout.
(That check earns its keep: it rejected a first draft of the probe that used one
rail y for both digital returns.)

As drawn today, with every via2/via3 in the four ties a **2 × 2 array of four
cuts** (issue #465, `DECAP_VIA_ARRAY`; `reports/20260926-184816-e1176e3/`):

| tie | shared leg | near / far branch | tie total | as single cuts (#440) |
|---|---|---|---|---|
| `VDD` (analog supply) | 0.795 Ω | 3.842 / 5.064 Ω | **2.980 Ω** | 2.980 Ω (unchanged) |
| `GND` (analog return) | 3.486 Ω | 0.853 / 4.103 Ω | **4.192 Ω** | 10.857 Ω |
| `VPWR` (digital supply) | 1.641 Ω | 3.410 / 4.632 Ω | **3.605 Ω** | 3.605 Ω (unchanged) |
| `VGND` (digital return) | 2.585 Ω | 0.853 / 3.208 Ω | **3.258 Ω** | 9.843 Ω |

| domain | C | ESR | Q at the 1221.5 MHz DR-015 resonance | ESR = X_C at | as single cuts (#440) |
|---|---|---|---|---|---|
| analog (`VDD`/`GND`) | 8.870 pF | **7.172 Ω** | 2.05 | 2.502 GHz | 13.837 Ω, Q 1.06 |
| digital (`VPWR`/`VGND`) | 8.870 pF | **6.863 Ω** | 2.14 | 2.615 GHz | 13.448 Ω, Q 1.09 |

**What these ties are made of is vias, not metal**, at `rcvia2`/`rcvia3` =
3.41 Ω per cut against 0.047–0.125 Ω/sq on 2.0 µm conductor. Each *return* path
crosses three of those levels (the met4→met2 riser's two, plus the via2 into each
plate) against each *supply* path's one — which is why, when all eight were single
cuts, the return ties were 3.6× and 2.7× their own domain's supply tie *despite*
the wide conductor, and 6.82 Ω of the analog return's then-8.601 Ω shared leg was
two via cuts against 1.781 Ω of 28.5 µm of met2.

### Why the arrays were drawn, and why only 1.95× (issue #465)

Widening the straps was never the lever; #440 said so and left the arrays
undrawn on purpose, because **the sign of the benefit was not obvious**. The pair
behaves as a capacitor over the whole band the bounce lives in — ESR did not
reach its own reactance until ~1.3 GHz even at 13.8 Ω — but at the 1221.5 MHz
resonance that 8.870 pF forms with DR-015's 1.914 nH per-terminal package
inductance, Q was ≈ 1.06. The ties were *comparable to* the reactance there, and
a Q near 1 **damps** a resonance. Cutting the resistance raises Q as much as it
lowers the impedance at resonance, so it could plausibly have made the peak
excursion worse.

That is a simulation question, and #465 measured it before drawing anything:
`sim/supply-impedance-sensitivity/records/20260926-183200-e8fa47c.md` ran the
as-built `package` topology at `tt_27c_1.80v` twice, moving only these four
resistors — a `0x` rung that is the committed netlist card for card, and a `1x`
rung at the measured resistance. **Adding the drawn resistance raises all four
die-side rails**: `GND_DIE` 9.854 → 9.975 mV, `VGND_DIE` 11.326 → 12.658 mV,
`VDD_DIE` 9.156 → 10.123 mV, `VPWR_DIE` 12.135 → **16.180 mV** peak-to-peak
(1.333×), at a ±2 % reading band, with 0 LSB of mid-scale code change between
the rungs. Verdict **amplifying**, unanimous across four rails in two domains:
the damping reading lost.

**1.95×, not the ≈3× #440 projected**, and the shortfall is itself the finding —
the arrays divide only the cuts this composer draws. Three cuts in these paths
stay single, each for its own reason:

- **the two via4 landings off the met5 rails.** `rcvia4` is 0.38 Ω/cut, 9×
  below `rcvia2`/`rcvia3`, so this level is 2.8 % of the digital return tie; and
  `via4.space.1` is 0.80 µm at a 0.80 µm cut, so a 2 × 2 grid spans 2.40 µm in
  both axes where the met5 rail it lands on is 1.6 µm wide — a second cut across
  the rail cannot be enclosed by `m5.3` at all.
- **each `klt gen cap_array` unit cell's own centre via3 into `capm`** — 3.41 Ω,
  and now the largest single term in *both* supply ties (it is why `VDD`'s
  2.980 Ω does not move at all). That cut is inside the generated cell;
  `build_layout.py` does not draw it and cannot widen it. Lowering it is a
  generator change.

Past the vias, the **metal** half of each ladder stays: 1.781 Ω of met2 on the
analog return, 1.222–2.355 µm-scale met4 runs on the digital ties. So the arrays
could never have reached the `0x` rung, and what fraction of the measured 1.333×
they actually recover is **bounded but not simulated** — #465's ladder has two
rungs, not a third at the array value. That residual is recorded in DR-017's
routing-parasitics open item rather than implied to be closed.

**Geometry cost: none measurable.** The pitch is
`cut + that cut layer's own minimum space` read out of the pinned deck
(`_via_array_pitch_um()`), 0.40 µm for both via2 and via3, and each landing pad
grows by 0.20 µm to keep the same enclosure. DRC stays clean (0 violations /
52 rules), `klt erc` stays clean with all four supplies at one island each
(`erc-reports/20260926-184830-e1176e3/`), LVS is field-identical (89 mismatches,
871/871/804), and the composed bounding box is unchanged at
280.450 × 385.500 µm.

**A latent under-check this found.** `DECAP_SPACE_UM[VIA2]` had been 0.17 µm
since #440, but the pinned deck's `via2.space.1` is **0.20 µm** (`threshold_dbu=200`,
sky130A_mr.drc "via2.2") — identical to `via3.space.1`, not tighter. So
`_check_decoupling_caps()` assertion 2 would have passed a 0.18 µm via2 gap the
deck rejects. Found the direct way: the first array pitched from 0.17 produced 24
`via2.space.1` violations. `VIA2_SPACE_UM` is corrected, and the assertion table
now reads from it.

## Structural supply check (`klt erc`, T1 item 11)

| | |
|---|---|
| Spec | `layout/sar-adc-top/erc-supply-spec.json` |
| Runner | `layout/sar-adc-top/bin/run-erc.sh` (after `layout/bin/setup-venv.sh`) |
| Records | `layout/sar-adc-top/erc-reports/<record-id>/` (`erc.json` + `record.md`), `erc-reports/LATEST` |
| Tool pin | `layout/requirements.txt` → `klayout-tools==0.6.0` / `klayout==0.30.12` |
| Current record | `erc-reports/20260926-184830-e1176e3/` — `erc_status: clean`, 0 findings, grading `reports/20260926-184816-e1176e3/sar_adc_top.gds` (issue #465's via arrays; the second ERC record in this chain graded on **different geometry** rather than re-minted prose) |

| Record | Graded GDS | Supply continuity | Item 11 as graded |
|---|---|---|---|
| `20260923-143401-1ee4ba8` (issue #344, first run) | `reports/20260919-050355-fb11617/` | **FAIL** — `VPWR`/`VGND` 2 islands each | `unmet` |
| `20260924-190825-f3622fc` (issue #355) | `reports/20260924-190817-f3622fc/` | **PASS** — all four supplies 1 island each, 0 findings | `unmet` — `erc.missing_tie` is not computed (below) |
| `20260924-214731-b323061` (issue #362) | `reports/20260924-214710-b323061/` | **PASS** — unchanged, all four supplies 1 island each, 0 findings | `unmet` — same two reasons |
| `20260924-234116-66dca3c` (issue #377, ground mesh) | `reports/20260924-234053-66dca3c/` | **PASS** — unchanged, all four supplies 1 island each, 0 findings (evidence for the mesh is the ablation above, not this row) | `unmet` — same two reasons |
| `20260925-011943-f981dc9` (issue #364, prose re-mint) | `reports/20260924-234053-66dca3c/` | **PASS** — same bytes, same report | `unmet` — same two reasons |
| `20260925-044420-f039594` (issue #364, second prose re-mint) | `reports/20260924-234053-66dca3c/` | **PASS** — same bytes, same report | `unmet` — same two reasons |
| `20260926-081822-203cca3` (issue #440, DR-017 decoupling placed) | `reports/20260926-081248-203cca3/` | **PASS** — all four supplies 1 island each, 0 findings, on a GDS that gained four capacitors and four new conductors onto already-declared supplies | `unmet` — same two reasons |
| `20260926-184830-e1176e3` (issue #465, decoupling-tie via arrays) | `reports/20260926-184816-e1176e3/` | **PASS** — unchanged, all four supplies 1 island each, 0 findings, on a GDS in which eight via stacks on those supplies' own drawn paths went from one cut to four | `unmet` — same two reasons |

**The gate has not moved across any of those eight runs, and that is checkable.**
`klt erc` grades `stackup`, `vias`, `nets[]` and `ties_disclosure.kind`; it
ignores `_comment` keys and treats `ties_disclosure.reason` as a string to echo.
Canonicalising exactly that graded subset and hashing it gives
`7f48fd89387b64b24c379baff04e6ef38361610240eac2c2d0adb8470584d982` on **every**
revision of the spec from #344 to today — `run-erc.sh` prints it
(`graded-spec subset sha256=…`) on each run, so it is re-derived rather than
transcribed. The whole-file `provenance.spec.content_hash` carried that argument
for the first four rows (`sha256:fd4f5a93…`, byte-identical); issue **#364**
refreshed the spec's stale prose comments three times — once before the mesh
landed, once after (row 5), and once more (row 6) to correct two GDS-specific
shape counts a Judge round found the row-5 re-mint had left describing the
superseded `…-b323061` run instead of the graded `…-66dca3c` one — since none
of the three changed the graded *layout*, only the spec. The whole-file hash
moved to `sha256:9224444c…` for row 5 and `sha256:429841c8…` for row 6 while
leaving the graded digest fixed both times. The verdict moved exactly twice:
once because the layout moved (row 4, issue #377), and never because the gate
did.

The third through sixth rows are the ones worth reading carefully, for
different reasons. In the third, the number did **not** move and issue #362
nevertheless changed something real: `GND` resolved to one island before it had
any top-level pin and resolves to one island now that it has one, because "one
island" and "reaches a pad" are different claims and a geometric connectivity
model makes only the first. In the fourth, the number *again* did not move, and
issue #377 nevertheless changed something real in the same way: `GND` read one
island before three sub-blocks' grounds were meshed in drawn metal and reads
one island after — the evidence for the mesh is the ablation in that record's
own "Cross-checks", not this row. Both cases are why a passing supply row here
must be read with the cited ERC record's own "Why `GND`'s pass must be read
narrowly" section beside it. In the fifth and sixth, *nothing* about the layout
or the graded spec moved: a recursive field diff of any two adjacent records'
`erc.json` files among rows 4-6 differs in exactly the leaves
`provenance.spec.content_hash` and (for row 6 vs. row 5) `ties_disclosure.reason`
— the record's own "The non-tuning argument" section carries the command.

This is a verdict **about** one `reports/<record-id>/` GDS, pinned to it by
content hash; it regenerates no geometry, which is why it lives in its own
`erc-reports/` tree rather than inside a `reports/` record (those are
append-only). It runs from the same `layout/.venv` as the DRC/LVS flows
(`layout/requirements.txt`, `klayout-tools==0.6.0`). It originally ran from a
separate venv and `layout/erc-requirements.txt`, because the DRC/LVS pin was
then `0.5.0`, whose `klt erc` emitted no `provenance` block and so could not
pin a report to its input at all; once both pins named 0.6.0 that second pin
was retired (issue #648). The older `erc-reports/` records still cite
`layout/erc-requirements.txt` as their tool pin; they are append-only and
were not edited.

`erc.missing_tie` is computed for the **n-well half** since issue #677: two
`ties[]` entries (`nwell_tap_vdd`, `nwell_tap_vpwr`, `tap.drawing 65/44` in
`nwell.drawing 64/20`, up to `li1`) in `erc-supply-spec.json`, replacing the
`ties_disclosed_tool_limitation` disclosure (klayout-tools#2169 is fixed in the
pinned 0.6.0). Record `erc-reports/20261017-193237-9522693e/` is the first to carry them.
Earlier records keep their `tool_limitation` text; they are append-only.

Since issue #1323 the **p-substrate half** is declared too
(`substrate_tap_gnd`, `substrate_tap_vgnd`, using
`ties[].well_complement_of`); record `erc-reports/20261225-094321-217c6f19/`
is the first to carry it, and reports no findings. A substrate pass means at
least one qualifying tap in the substrate region reaches the net. It does
**not** say every tap, or every NMOS body, reaches `GND`/`VGND`.

Since issue #684 two further `ties[]` entries (`nwell_tap_boost_p`,
`nwell_tap_boost_n`) grade the two boosted-side wells against `BOOST_P` /
`BOOST_N` (DR-024), selected by caller-named boxes because no drawn layer
separates them; record `erc-reports/20261018-005757-5d07fe65/` is the first to
carry them and lists the affected entries under `checked_by_well_assertion`.

## Composition mechanism actually used: `klt gen-compose` as a pure placer

The section below is kept as the *investigation record* that led to this
decision; what `layout/sar-adc-top/bin/build_layout.py` actually implements
resolved open question 4 the other way from what this section originally
proposed: `klt gen-compose` is used **purely as a placer**
(`connectivity: []`, every block a `blocks[].cell` entry per #1189), and
**every** net — digital and analog alike, not just `TOP_P`/`TOP_N`/`VDD` —
is hand-routed via `klt draw`, matching every other full-custom flow in this
repo (`comparator/`, `sampling-frontend/`, `sampling-frontend-wells/`) for
the same reason: `klt gen-compose`'s own bundle router's geometry is
advisory (`klt drc` remains the authority), and this composition's own
mixed digital/analog, multi-metal-layer interconnect needs the same
explicit layer-alternation control (met1/met2 in the digital channel,
met3/met4 in the analog crossings — see `build_layout.py`'s own docstring)
that made getting a first attempt to a clean `klt drc` verdict tractable at
all. Once #165 landed, the two originally-blocked nets (`VDD`,
`SELp<i>`/`SELn<i>`) routed the same way as everything else — no separate
mechanism was needed for them specifically.

Open questions this investigation worked through before that implementation
(kept for the record):

1. ~~`cdac_array.VDD`'s pin sits on the well layer...~~ **Resolved (by
   investigation, not by a fix): not a "which layer does `gen-compose`
   expect" question at all.** Direct GDS inspection found `cdac_array.VDD`
   has no drawn conductor whatsoever, on any layer — see the "Status"
   section above and #165. Routing this net is not possible until #165 adds
   a real tap-to-metal landing pad; there is no alternative landing point on
   the *same physically-connected net* to fall back to, because no metal
   touches that net anywhere in the block.
2. `sar_sequencer.VPWR`/`VGND` and the glue macro's own `VPWR`/`VGND` are buried
   met5 straps well inside each macro's own footprint, not edge-abutting
   pins — reaching them means a routed wire's own met5 geometry has to
   extend into (and overlap) that macro's own bounding box at the exact
   strap coordinates above, which is legal (same-layer overlap merges,
   rather than violating spacing) but has not been tried here. **Update
   (2026-09-19, superseded):** it read "neither `VPWR` nor `VGND` is a formal
   port of either macro's subckt call at the top level — so this issue does not
   need to reach these straps at all; they stay self-contained per-macro
   rails." **Resolved the other way, 2026-09-24 (issue #355, DR-010): the
   straps ARE reached, and the original prediction above was the right one.**
   Same-layer overlap does merge; it needs no via and no pad, and DRC is clean.
   What the superseded update got wrong was treating a schematic-scoping
   argument as settling a physical question — `klt erc` then graded the
   physical question FAIL (two disconnected islands per rail, neither reaching
   a top-level supply). See "The digital-rail route itself (issue #355)" above
   for the geometry, and DR-010 for why the rails are one independent domain
   rather than being tied to analog `VDD`/`GND`.
3. `cdac_array` (223 µm wide) is far wider than `sampling_frontend` (196 µm)
   or `comparator` (24 µm), and its `TOP_P`/`TOP_N` sit on opposite edges
   ~221 µm apart while `sampling_frontend`/`comparator`'s own `TOP_P`/`TOP_N`
   sit within a ~45 µm span. **Resolved floorplan strategy:** since
   `cdac_array`'s own two pins are fixed by its already-closed #100 layout
   (not something #103 may touch), the only lever left is *where* the other
   two blocks' matching `TOP_P`/`TOP_N` pin pair sits along that same span.
   Centring `sampling_frontend`'s (and `comparator`'s) own `TOP_P`/`TOP_N`
   pair on `cdac_array`'s own `TOP_P`/`TOP_N` **midpoint**
   (`x = (-2.4 + 216.8) / 2 = 107.2` µm in `cdac_array`'s local frame) makes
   the routed `TOP_P` leg and the routed `TOP_N` leg equal length (~109 µm
   each) by construction — the best available mitigation for the Curator's
   "IR-drop/coupling into matching-critical sub-blocks" concern, given
   `cdac_array`'s own pin placement cannot be revisited here. A single
   left-to-right row placement (`gen-compose`'s `"row"` strategy) cannot
   express this — it needs `"explicit"` placement with a hand-computed
   per-block origin, which is what every existing full-custom flow in this
   repo already uses gen-compose for (see below).
4. Whether `klt gen-compose`'s bundle router can be trusted for the analog
   `TOP_P`/`TOP_N`/`VDD` nets without introducing IR-drop/coupling risk the
   Curator flagged (#103's own complexity note) — likely needs a manually
   reviewed placement/routing plan for those specific nets even if the
   purely-digital nets (`DOUT<i>`/`SELn<i>`/`COMP_OUT`/`SAMPLE_INT`/`CLK`/
   `RST_B`) route automatically. Given #165's `VDD` finding, `VDD` will need
   hand-drawn routing (`klt draw`, the same escape hatch
   `layout/comparator/bin/build_layout.py` already documents and uses) once
   a real landing pad exists — `gen-compose`'s own bundle router only routes
   between *already-real* metal ports, never manufactures a landing point on
   a bare well/poly shape.

## LVS pin declaration: resolved (klayout-tools#1513 → #1515)

**Resolved.** `klt extract --pin-source-cells route__SAR_ADC_TOP_ROUTE`
(klayout-tools#1515, merged 2026-09-06) now promotes exactly this design's
own intended 19 top-level pins — 19/19/19 promoted/reference/matched, per
every record from `reports/20260907-110058-a546200/` onward. Two changes
were needed together, both in `layout/sar-adc-top/bin/run-flow.sh`:

1. **`--pin-source-cells <cell>`** resolves a named cell's own drawn pin
   labels to their real net *by position*, not by name — sidestepping every
   failure mode the three name-matching mechanisms hit (below). This
   flow's own 19 external-pin labels are all drawn directly in the routing
   cell `build_layout.py`'s own interconnect populates (step 3 of
   `run-flow.sh`), so naming that one cell as the pin source is exactly the
   filter this composition needs.
2. **The routing cell needed a globally-unique name first.** Every other
   `bin/build_layout.py` flow in this repo (`comparator/`,
   `sampling-frontend/`) also names its own internal routing cell `ROUTE`
   by convention — so once every sub-block GDS file is merged into one
   composed layout, there are *three* distinct cells that could answer to
   that name (this flow's own top-level one, plus one buried inside each of
   `comparator`'s and `sampling_frontend`'s own internal composition).
   `--pin-source-cells ROUTE` matched **none** of them (0 pins promoted) —
   `klt gen-compose`'s own deterministic `"<block-id>__<cell-name>"` naming
   (docs/cli/gen-compose.md, #1189) means none of the three is literally
   named `ROUTE` after composition; each is `<block>__ROUTE` (or
   `<block>__ROUTE$N` where a same-named cell from a different source GDS
   also collided during the underlying GDS merge). Renaming this flow's own
   cell to `SAR_ADC_TOP_ROUTE` (via `klt draw --cell-name`) makes it
   globally unique, so `--pin-source-cells route__SAR_ADC_TOP_ROUTE`
   (the block id `route` this flow's own compose request already uses,
   `__`, the new cell name) resolves unambiguously — confirmed empirically:
   the ambiguous `ROUTE` name promotes 0 pins; the disambiguated
   `route__SAR_ADC_TOP_ROUTE` promotes exactly 19.

Requires a `klt` build with klayout-tools#1515. Originally reached only via
the (now-retired) `SAR_ADC_TOP_KLT` env-var override, since the fix postdated
`layout/requirements.txt`'s then-pinned `klayout-tools==0.4.0`; the officially
released `klayout-tools==0.5.0` (published 2026-09-15, now the pinned
version) carries it, so this step runs on the pinned
`layout/.venv/bin/klt`. The override is back for step 7c only (issue #103,
klayout-tools#2396/#2398), see "Update (2026-10-03)". See also "Provenance"
below.

<details>
<summary>Historical trace: why <code>--top-cell-pins</code>/<code>--pins</code>/<code>--def-pins</code> each failed (kept for the record)</summary>

`layout/sar-adc-top/bin/run-flow.sh` used to try each of `klt extract`'s
three *name-matching* declared-top-level-pin mechanisms in sequence, and
none reproduced exactly this design's intended 19-port interface once the
five sub-blocks were composed and flattened:

- **`--top-cell-pins`**: demotes this flow's *own* genuine top-level pin
  labels too, since `build_layout.py`'s own `route` block — where every one
  of them lives — is an *instanced* sub-cell of the composed top cell, not
  the literal top cell itself (the same shape `layout/comparator/bin/
  build_layout.py`'s own comment already documents choosing *not* to use
  `--top-cell-pins` for, for the identical reason — but that flow's own five
  sub-blocks are freshly-generated `klt gen` device primitives with no
  competing internal pin labels of their own, so it never hits the
  *over*-promotion problem below either).
- **`--pins`** (issue #514): does an exact string match against each
  promoted net's own name — but once a genuine top-level port merges with an
  internal macro's own generic pin label (e.g. `sar_sequencer`'s own first
  clock-buffer gate, literally named `A` in its post-route netlist, sharing
  a net with this design's own `CLK`), `klt extract`'s own net-naming joins
  every label found on that net into one string (`A,CLK` internally) — and
  there is no way to express an already-comma-joined name as a single
  `--pins` token, since `--pins`'s own argument syntax uses that same comma
  as its *item* separator. Confirmed empirically: `--pins CLK` reports "0
  declared pin names matched," full stop.
- **`--def-pins`** (issue #1390): the automatic, DEF-derived counterpart —
  works around `--pins`'s limitation by matching *any* comma-joined
  component instead of the whole string, so declaring `CLK` alone does
  reach the `A,CLK` net above. But two of this design's five sub-blocks are
  independently-synthesized standard-cell macros, each free to reuse the
  same generic labels (`A`/`X`/`Q`/`Y`) for *unrelated* internal nodes — a
  downstream, already-buffered copy of the clock net, entirely internal to
  `sar_sequencer`, also happens to carry `CLK` as one of *its own* joined
  labels (an artifact of the same generic reuse, not an actual electrical
  connection to this design's own top-level `CLK` port — see this
  investigation's own connectivity-verification table, which shows the true
  `CLK` net's device count separately and correctly). `--def-pins CLK`
  cannot distinguish "the net whose only relevant label is `CLK`" from "any
  net with `CLK` among several labels," so it over-promotes: the composed
  layout ends up with 23 promoted pins against this design's own 19,
  guaranteeing an `LVS` pin-count mismatch regardless of how correct the
  underlying routing is.

Filed generically (no design-specific detail) at
[klayout-tools#1513](https://github.com/2AMLogic/klayout-tools/issues/1513)
per `CLAUDE.md`'s friction protocol — the same protocol, and the same class
of gap, that produced klayout-tools#1385/#1390 for a single placed-and-routed
macro (`layout/sar-sequencer/`'s own LVS reference provenance section); this
is that same gap recurring one composition level up, where there is no
single top-level DEF left to anchor `--def-pins` on. Closed by
[klayout-tools#1515](https://github.com/2AMLogic/klayout-tools/issues/1515),
merged 2026-09-06 — see above.

</details>

## LVS device/topology blocker (klayout-tools#1552, now #1878 + #1876)

**Tracking update (2026-10-03):** klayout-tools#1878 is CLOSED, but it was
closed as a documentation-accuracy fix only -- the underlying gap (`klt extract`
has no hierarchical, per-cell subcircuit output, so `combine_devices_per_circuit`
cannot scope the layout side) was not changed, and no open upstream issue tracked
it. It is now tracked, filed generically, as
[klayout-tools#2722](https://github.com/2AMLogic/klayout-tools/issues/2722).
The blocker described in this section is therefore still live and now maps to
#2722 (plus #1876's workaround). The latest record
(`reports/20261003-041400-571f036`) is unchanged: whole-request LVS `mismatch`,
`--abstract-cells` compare `match`.

**Historical measurement below is against `klayout-tools==0.4.0`
(via the since-retired `SAR_ADC_TOP_KLT` override) — see "Update: re-run
against the officially pinned `klayout-tools==0.5.0`" further down for the
intermediate numbers and the two upstream issues that replaced this section's
original #1552.**

**Everything in this section up to "Update (2026-10-01)" was also measured
against the PRE-#401 composition** — the one that placed `seln_inverters` and
compared against a hand-written wrapper — so its per-sub-block mismatch
attributions name that assembly's blocks and its counts are that assembly's.
The blocker itself is unchanged by #401 (it is a property of `klt lvs`'s request
schema, not of this layout); the numbers are not. Read the 2026-10-01 update at
the end of this section for the current ones.

Reaching 19/19/19 pins was necessary but not sufficient for a
`klt lvs` **match**. With `--pin-source-cells` wired in and
`options.combine_devices: true` (the same top-level LVS request
`run-flow.sh` already used), `klt lvs` reports:

| | layout | reference | matched |
| --- | --- | --- | --- |
| pins | 19 | 19 | 19 |
| devices | 869 | 869 | 794 |
| nets | 444 | 446 | 412 |

— `status: mismatch`, `device.unmatched: 75`, `net.merged: 12`,
`net.split: 10`, `topology.flattened: 1` (see the latest
`reports/<record-id>/lvs.json` for the full per-mismatch detail).

**Root cause: `options.combine_devices` has no per-subcircuit scoping, and
this design's sub-blocks need opposing settings.** Each sub-block's own
already-closed, already-independently-verified LVS record was reached with
its own deliberately-chosen `combine_devices` setting:

| Sub-block | `combine_devices` | Why |
| --- | --- | --- |
| `cdac_array` | `false` | Its own reference emits one uncombined unit `C` card per physically-drawn MiM cap (issue #148) specifically to avoid `Netlist.combine_devices()`'s documented nondeterminism on large parallel-capacitor groups (klayout-tools#1497) — `true` risks silently corrupting an already-verified array. |
| `sampling_frontend` | `false` | No parallel devices to fold (each of its 24 devices is schematically distinct) — a deliberate no-op choice, not a requirement, per that flow's own `run-flow.sh` comment. |
| `comparator` | `true` | Its own layout genuinely draws split/interleaved unit-width legs (e.g. the input pair's four common-centroid `W=2u` legs) that must be re-lumped to match the reference's lumped `W=4u` devices. |
| `sar_sequencer` | `true` | Folded/multi-finger standard cells need re-lumping the same way. |
| `top_glue` | `true` | Same as `sar_sequencer` — the glue macro this composition places since issue #401, in the row `seln_inverters` used to occupy. |
| `halflsb_offset` | either | Nothing to fold: all eight of DR-009's cards are `m = MF = 1`, so this block is a no-op under both settings (added by issue #401). |

`klt lvs`'s `options.combine_devices` is a single flag applied once to the
*whole* (flattened) compared netlist — there is no way to apply `false` to
the `cdac_array`/`sampling_frontend` region and `true` to the
`comparator`/`sar_sequencer`/`top_glue` region of the same compare.
Both global settings were measured directly against this composition:

- `combine_devices: true` (the setting `run-flow.sh` uses, since it is the
  *less-wrong* of the two): 98 mismatches, the table above. The 75
  `device.unmatched` entries concentrate almost entirely in `cdac_array` (38
  devices — reintroducing klayout-tools#1497's own already-tracked
  nondeterminism) and `sampling_frontend` (23 devices, which have nothing of
  their own to fold — `combine_devices()` appears to consider parallel-device
  groups across the *whole* flattened netlist, not scoped to within a
  sub-block's own original hierarchy boundary, so a shared top-level rail
  connecting unrelated sub-blocks is enough to perturb a sub-block that was
  independently verified device-for-device correct in isolation), plus 5 in
  `comparator` and 9 in `seln_inverters`.
- `combine_devices: false`: 2197 mismatches (2168 `device.unmatched`) — as
  expected, since `comparator`/`sar_sequencer`/`seln_inverters` genuinely
  need the folding this setting disables.

Neither setting is correct for this composition, and no third option exists
in `klt lvs`'s current request schema. This does not indicate a routing
defect: the pin declaration above and the unfiltered, net-by-net
connectivity check both independently confirm the composition's own new
interconnect is correct: what remains unverified by a `klt lvs` **match**
specifically is each sub-block's *own* internal device-level correctness at
the composed scale — already independently verified at each sub-block's own
scope (#99–#102's own closed, clean LVS records), which this blocker
prevents from being *re-confirmed* in the composed context, not from being
verified at all for the first time.

Filed generically (no design-specific detail) at
[klayout-tools#1552](https://github.com/2AMLogic/klayout-tools/issues/1552)
per `CLAUDE.md`'s friction protocol, proposing (in increasing order of
effort): per-subcircuit `combine_devices` scoping in the `klt lvs` request;
hierarchy-preserving extraction/comparison (the "real fix" klayout-tools#1085
named but did not implement, choosing `options.flatten_reference` instead);
or a documented `--abstract-cells` + matching hand-authored reference recipe
that would let this design's own five already-verified sub-blocks be
compared as opaque, pinned black boxes at the top level — reducing the
top-level compare to pure interconnect/topology, where `combine_devices` has
nothing left to disagree about.

### Update: re-run against the officially pinned `klayout-tools==0.5.0`

`klayout-tools` v0.5.0 (published 2026-09-15) is the first PyPI release
carrying `#1556`'s new `options.combine_devices_per_circuit` — i.e. the
"per-subcircuit `combine_devices` scoping" fix this section's original
klayout-tools#1552 report proposed as its first, lowest-effort suggested
fix. `layout/requirements.txt` bumped to it and `run-flow.sh`'s
`SAR_ADC_TOP_KLT` override was retired, so this flow now runs entirely on
the officially pinned `klt` — but re-running the full flow against it did
**not** reach a clean match, for two separate reasons, both filed
generically upstream:

1. **`options.combine_devices_per_circuit` does not actually help this
   composition.** It is only useful when both sides of the compare already
   have separate per-macro subcircuit boundaries to scope patterns against.
   The reference side does (`generate-lvs-reference.py` emits one `.subckt`
   per sub-block); the layout side never does, because `klt extract`'s
   output for a `klt gen-compose`d GDS is always exactly one flat circuit —
   hierarchical extraction still doesn't exist (klayout-tools#1085 remains
   open, unchanged since the original #1552 report named it as a blocker).
   Tried directly with a real per-macro mapping (`false` for `cdac_array`/
   `sampling_frontend`, `true` for `comparator`/`sar_sequencer`/
   `seln_inverters`, on the reference side; the layout side necessarily
   collapsed to one blanket setting since only one circuit exists there):
   **1154 mismatches** (reference device count nearly doubled, to 1873) —
   substantially worse than the existing whole-request `combine_devices:
   true` compromise below, not better. Filed generically as
   [klayout-tools#1878](https://github.com/2AMLogic/klayout-tools/issues/1878).
2. **A separate, newly-introduced regression in the same release.**
   klayout-tools#1558/#1564 ("write bare `C` cards for unbound
   capacitors") — an unrelated, independently-motivated fix to stop `klt
   extract` writing a `C` card ngspice cannot actually simulate — has the
   side effect of dropping the capacitor device class's own name from the
   written SPICE text entirely. `NetlistSpiceReader` reading that bare card
   back in (exactly what this flow's pre-extracted `layout.netlist` LVS
   shape does) can no longer recover that class name, so it registers under
   KLayout's own anonymous capacitor class instead of the reference
   netlist's own explicitly-named one — breaking device-class
   correspondence for capacitors specifically. Confirmed directly: the same
   composed GDS, extracted once with a pre-#1558 `klt` build and once with
   0.5.0, produces byte-identical `C` cards except for that one trailing
   token (`... 8.647288e-15 sky130_fd_pr__model__cap_mim` vs. `...
   8.647288e-15`). Filed generically as
   [klayout-tools#1876](https://github.com/2AMLogic/klayout-tools/issues/1876).

Re-running with the existing whole-request `options.combine_devices: true`
(unchanged from before the bump — the `combine_devices_per_circuit` trial
above was strictly worse, so `run-flow.sh` keeps the old setting) against
0.5.0:

| | layout | reference | matched |
| --- | --- | --- | --- |
| pins | 19 | 19 | 19 |
| devices | 869 | 869 | 794 |
| nets | 444 | 446 | 393 |

— `status: mismatch`, `device.unmatched: 99` (up from 75), `net.merged: 12`,
`net.split: 10`, `topology: 2` (new — "device class could not be mapped to a
counterpart", the #1876 capacitor regression above), `topology.flattened: 1`
— 124 total mismatches, up from 98 pre-bump. The extra 24 `device.unmatched`
entries and the 2 new `topology` entries are exactly the #1876 capacitor
regression; the original 75/12/10/1 breakdown (the #1878-tracked
`combine_devices` scoping gap) is otherwise unchanged. See the latest
`reports/<record-id>/lvs.json` for the full per-mismatch detail.

None of this indicates a routing defect: the pin declaration and the
unfiltered, net-by-net connectivity check both still independently confirm
the composition's own new interconnect is correct — what remains unverified
by a `klt lvs` **match** is still each sub-block's *own* internal
device-level correctness at the composed scale (already independently
verified at each sub-block's own scope, #99–#102's own closed, clean LVS
records), now blocked on two upstream tool gaps instead of one.

### Update: klayout-tools#1876 worked around locally; one blocker left

Gap 2 above (the capacitor device-class token) turned out to be **locally
recoverable without touching `klt`**, so this flow no longer carries it.
`klt extract` still *states* every extracted instance's device class — in
that instance's own provenance comment, written immediately above the card
it describes:

```
* device instance $866 r0 *1 0,0.35 sky130_fd_pr__model__cap_mim
C$866 \$423 TOP_P|VINP 8.647288e-15
```

`bin/restore-cap-device-class.py` (added this increment, run by `run-flow.sh`
between step 7's `klt extract` and its `klt lvs`) copies that class name —
the extractor's own statement of the class, not an assumption made here —
back onto the `C` card, reproducing byte-for-byte the shape `klt extract`
itself wrote before #1558. Three properties make this a workaround rather
than a fudge:

- **It only ever appends a class token to a `C` card** whose last field is a
  bare numeric value, taken from the `* device instance` comment for *that
  same instance name*; a mismatch or a missing comment is a hard error
  (exit 1), never a guess. Every other line is copied verbatim.
- **It writes a separate artifact.** The record keeps `klt extract`'s own
  unmodified `sar_adc_top.extract.spice` *and* the annotated
  `sar_adc_top.extract.lvs.spice` the LVS request consumes, so the whole
  transformation is a one-token-per-`C`-card diff a reviewer can audit.
- **It retires itself.** A card that already carries its class is left
  alone, so the step becomes a no-op the moment klayout-tools#1876 is fixed
  upstream — `capclass.json`'s `"restored": 0` / `"noop": true` is the
  signal that the flow can drop it, with no behavioural change in between.

With it in place, against the same officially pinned 0.5.0 build
(`reports/20260915-222624-10afb15/`):

| | layout | reference | matched |
| --- | --- | --- | --- |
| pins | 19 | 19 | 19 |
| devices | 869 | 869 | 794 |
| nets | 444 | 446 | **412** |

— `status: mismatch`, `device.unmatched: 75`, `net.merged: 12`,
`net.split: 10`, `topology.flattened: 1`; **98 total mismatches**, and the
`topology: 2` ("device class could not be mapped to a counterpart") category
is gone entirely. That is *exactly* the pre-0.5.0 breakdown — i.e. the #1876
regression is fully accounted for and neutralised locally, and what remains
is the single, long-standing `combine_devices`-scoping gap
(klayout-tools#1878). The remaining 75 unmatched devices are **all
reference-side**, and break down exactly along that gap's own
opposing-settings fault line: 43 NFETs (9 in `seln_inverters`, 18
`cdac_array` bit-cell devices, 11 in `sampling_frontend`, 5 in
`comparator`), 24 MiM capacitors (20 of `cdac_array`'s weighted/terminating
caps plus `sampling_frontend`'s 4 boot/sample caps), and 8
`sampling_frontend` PFETs — i.e. the blocks that need folding and the blocks
that must *not* be folded, both mis-served by one whole-request flag.

Two further shapes were measured this increment and are recorded here so a
later pass does not re-try them blind:

- **Class-scoped `combine_devices: ["NFET","PFET"]`** (klayout-tools#1370's
  device-class restriction — the closest thing `klt lvs` has to scoping that
  is *not* per-circuit): **126 mismatches**, with device matching identical
  (794/869). Device class cannot separate the FET legs that need folding
  from the ones that must not be folded, because both families are FETs.
- **`klt lvs`'s inline-extraction shape** (`layout.file` + `deck` +
  `pin_source_cells`, which would sidestep #1876's SPICE round-trip
  altogether, and which `layout/sampling-frontend/` uses at its own scope):
  **2199 mismatches**, `status: inconclusive`, with a
  `device.combine_incomplete` warning. It compares the *raw* extracted
  netlist (1893 devices) on which KLayout's own `Netlist.combine_devices()`
  exhausts its retry budget, where the pre-extracted shape starts from `klt
  extract`'s own already-folded 869 devices. So the inline shape is not a
  substitute here even though it avoids #1876 — which is why the workaround
  above, not a shape change, is the right fix for that gap in this flow.

### A fourth shape measured: `--abstract-cells` black-boxing (klayout-tools#620) — promising, but blocked on a newly-found gap

klayout-tools#1878's own "what would actually close it" section names a
third option beyond the two already tried above: `--abstract-cells` +
a matching hand-authored reference, letting this design's own
already-independently-verified sub-blocks be compared as opaque, pinned
black boxes at the top level instead of flattened devices — "reducing the
top-level compare to pure interconnect/topology, where `combine_devices`
has nothing left to disagree about." `--abstract-cells` (issue #620) was
never tried against this composition before this pass; it already ships in
`klayout-tools==0.5.0`, the pin at the time (no version bump needed; now 0.6.0).

**Mechanism.** `klt extract --abstract-cells '<qualified-cell-name>'`
(repeatable) treats every instance of a matched cell **type** as an opaque
subcircuit boundary instead of flattening its devices into the top circuit,
resolving that boundary's pins from the cell's own drawn labels. The
composed GDS's direct children carry `klt gen-compose`'s own deterministic
`<block-id>__<cell-name>` qualified names (`klt cells sar_adc_top.gds`):
`cdac_array__cdac_array`, `sar_sequencer__sar_sequencer`,
`seln_inverters__seln_inverters` each draw their own pin labels directly on
their own top cell and abstract cleanly; `comparator__gen_compose_0` and
`sampling_frontend__gen_compose_0` do not (their pin labels live one level
deeper, in their own internal `ROUTE` sub-cell — `--abstract-cells`
resolves pins only from labels drawn *directly* in the matched cell's own
definition) and were left flat.

To compare a partially-abstracted layout netlist against a reference with
the matching shape, the reference's own already-verified, already-committed
sub-block subckts for exactly those three macros are **renamed** to the same
`<block-id>__<cell-name>` qualifiers (so `NetlistComparer`'s own circuit
correspondence pairs them by name — verified necessary: leaving the
reference-side names as-is, or feeding the full (non-abstracted) sub-block
device lists under the renamed headers, both fail outright, see below) and
**hollowed** (header + `.ENDS` only, no devices — matching the layout side's
own now-opaque boundary; comparing a real device-level reference subckt
against a genuinely-empty black box is not "pure interconnect", it is
comparing zero devices against hundreds, and fails completely). Comparator
and sampling_frontend's own reference subckts are inlined (their device
cards copied in with each port substituted for its top-level net,
`M`/`C` device designators kept as the first character so
`NetlistSpiceReader` still classifies them correctly, everything else
prefixed with the instance name for uniqueness) directly into the top
`.SUBCKT sar_adc_top`, matching the layout side's own flat top-circuit
device set. `options.flatten_reference: false` (not the flow's existing
`true`) is required so the reference keeps these three circuit boundaries
instead of erasing them before comparing.

**Result.** Against the same composed GDS as the 98-mismatch baseline
above: **6 mismatches** (`device.unmatched: 3`, `net.merged: 2`,
`topology: 1`; nets 59/61/128 pins 19/19/92, devices 35/35/32 — the small
absolute counts are `gen_compose_0`'s own flat portion only, once
cdac_array/sar_sequencer/seln_inverters are opaque). A **75 -> 3** and
**98 -> 6** mismatch reduction, by removing exactly the sub-blocks whose own
`combine_devices` need conflicted with the rest (cdac_array,
sar_sequencer, seln_inverters no longer contribute any devices to fold at
all).

**Why this is not adopted for signoff, and is not the flow's default.** All
6 remaining mismatches trace to one thing: three of `cdac_array__cdac_array`'s
own separately-declared pins (`TOP_N`, `TOP_P`, `VREFN`) get resolved onto
**one** synthesized net, which additionally absorbs the (already
legitimately dual-labelled, see the connectivity table's `TOP_N`/`TOP_P`
rows) `VINN`/`VINP` net — `TOP_N|TOP_P|VINN|VINP|VREFN`, one composite label
where five should exist. `klt extract`'s own `warnings[]` output names this
directly: *"1 --abstract-cells instance(s) resolved two or more of their
separately declared pins onto the same net: ... pins TOP_N, TOP_P, VREFN ->
net '...' ... this ... is also the signature of a pin-to-net binding
fault"*.

**Update (2026-09-19): the original diagnosis above was wrong.** The
original recording of this section attributed the collapse to
`cdac_array__cdac_array`'s 4th schematic port (a body/bulk tie with no
drawn label, resolved only through the sky130 deck's global-net fallback)
being silently dropped (23 resolved pins, not the reference's 24), and
filed that as klayout-tools#1911. #1911 got an upstream fix (merged as
commit `ad3f836`/PR #1934, not yet released as of this update) that indeed
closes a real bug — but a **different** one: #1934's own PR description
traces it to a black-boxed cell's *erased nwell/tap geometry* silently
reclassifying a substrate tie *elsewhere in the design*, through the deck's
whole-layout body-identity classification pass. That is a cross-instance,
classification-side effect, and it is not what this section's 6 mismatches
trace to.

An ablation matrix (`layout/sar-adc-top/bin/probe-abstract-cells.py`,
committed alongside this update and later removed by issue #1324 — it
hardcoded the pre-#401 macro set, so it survives only in git history;
results in each record's own `abstract-probe.<klt-version>.summary.json`)
re-measured the collapse directly against the fix's own targets and found
neither one changes it:

- Supplying `cdac_array`'s missing 4th port with a drawn tie (so the macro
  now resolves all 24 of its schematic pins, not 23 — the exact condition
  #1911's original diagnosis says should matter) leaves the composite net
  **byte-for-byte unchanged**.
- Stripping `cdac_array`'s own nwell/tap geometry (the exact geometry
  #1934's classification-pass fix reasons about) also leaves the composite
  net **unchanged**.
- Turning `--pin-source-cells` off changes nothing either (this mechanism
  was never about declared-pin sourcing).
- Abstracting a *different* macro (`sar_sequencer`/`seln_inverters`
  together, `cdac_array` left flat) reproduces only the design's own
  legitimate `TOP_N|VINN`/`TOP_P|VINP` dual-label pair — the same pair a
  fully flat (no `--abstract-cells` at all) extraction already reports —
  and nothing more.

So the currently-cited blocker rationale ("wait for a klayout-tools release
containing #1934") does not actually apply here: once released, #1934 will
not change this section's 6 mismatches, because the mechanism it fixes is
not the one producing them. Filed the corrected diagnosis generically as
[klayout-tools#2142](https://github.com/2AMLogic/klayout-tools/issues/2142)
(closes-relationship to #1911/#1934 noted there as "related, different
mechanism" rather than superseding — #1911/#1934 is a real, separate fix
that this repo has no reason to distrust on its own terms).

Until #2142 is understood/fixed, this repo has no way to independently
confirm the 6 remaining mismatches are the cosmetic label artefact they
appear to be, rather than a real connectivity defect the corrupted names
happen to mask — so, per CLAUDE.md's "Verification is the product" (no
claim without a testbench this repo can actually audit), this shape is
**recorded here as a measurement, not adopted**: `run-flow.sh` keeps using
the already-audited 98-mismatch `combine_devices: true` /
`flatten_reference: true` whole-request compare above as its signoff
attempt. Once #2142 is resolved upstream, re-run
`run-flow.sh` step 7c (the `--abstract-cells` extraction and
hollow-reference compare on the current macro set) first — if the
composite net resolves to exactly the 3 pins it should split back into,
this is still the shortest path to a full LVS match this issue has found
so far.

**Update (2026-09-23): re-measured on `klayout-tools==0.6.0`. #2147 does
not resolve the collapse, and the actual mechanism is now located.**
klayout-tools v0.6.0 (PyPI, 2026-09-22) is the first release containing
#2147 (commit `3cc085c`; `gh api .../compare/v0.6.0...3cc085c` reports
ahead_by 0). #2147 fixed two real probe-layer defects: a pin's probe layer
was tracked per pin rather than per access point, and nwell/tap could act
as a fallback answer. Its reproduced signature, though, is a macro's pins
collapsing onto a **parent power strap**. The probe re-run on
record `20260923-131726-fa1e0af`
(`abstract-probe.klt-0.6.0.summary.json`) reproduces this repo's collapse
**byte for byte** on 0.6.0, in all four `cdac_array`-abstracted variants.
Only the warning text changed.

The collapse is a merge of the parent's own nets, not a pin-binding
fault. In the extracted top circuit, `TOP_N|VINN`, `TOP_P|VINP` and `VREFN`,
three separate nets in the flat extraction, become one net, and the black
box's pins then correctly bind to it. The flat netlist shows how that can
happen: exactly one unit cap connects `VREFN` to `TOP_N|VINN`, and exactly
one connects `VREFN` to `TOP_P|VINP`. Shorting every cap's top plate to its
bottom plate merges precisely those three nets and leaves `VREFP` alone,
which is exactly the observed shape. Reading klt 0.6.0's
`extract_abstract.py`/`extract.py` explains it:
`_abstract_cell_mask_layers()` erases every connectivity layer that is not
contact/metal/via/label, which includes the MiM top plate (`capm`). But the
deck's top-plate-via exclusion (#364/#1388) is scoped to
`bottom_plate.interacting(top_plate)`, so it becomes empty once `capm` is
gone. Every one of the 1024 via3 top-plate vias then reads as an ordinary
met3→met4 via. The probe's new `cdac-no-capm-via` ablation confirms it: on
a variant GDS with **only** those 1024 interior via3-on-capm shapes deleted,
the composite net splits back into exactly the legitimate `TOP_N|VINN` /
`TOP_P|VINP` pair, net count goes 425 → 427, and the tied-pin warning
disappears. Filed generically as
[klayout-tools#2396](https://github.com/2AMLogic/klayout-tools/issues/2396).

**What would remain once #2396 is fixed (diagnostic, not signoff).** Re-running
the 2026-09-15 hollow-reference compare
(`reports/20260915-234004-76f48b9/abstract-cells-experiment.reference-hollow.spice`,
`options.flatten_reference: false`) against a three-cell abstraction of
that via3-stripped variant, after `restore-cap-device-class.py`, gives **2
mismatches** (down from 6). Devices are 35/35/35 and pins 19/19. Both
remaining entries are the `cdac_array` instance: a `topology` entry plus
one unmatched layout net. The instance line shows why. The black box's
`VDD` pin binds to a single-terminal net `$283` that appears nowhere else,
and not to the routed `VDD`. `cdac_array.VDD` is a well-labelled pin
whose only drawn route to the parent is #165's tap→licon→li1→mcon→met1
landing (one `tap` shape in the well). Abstraction erases `tap`
(klayout-tools#2082 restores the well itself, not the tap), so that route
is severed. Filed generically as
[klayout-tools#2398](https://github.com/2AMLogic/klayout-tools/issues/2398).
Stacking the probe's `cdac-tied` substrate-tie variant on top as well gives
3 mismatches (the tie's own `vsubs` pin becomes a second isolated net for
the same reason), so that is not a route to a match either. `vsubs`
still needs `--abstract-cell-lef` or a reference-side decision. None of these
modified-GDS numbers is signoff evidence: this repo does not edit
already-verified sub-block geometry to pass a compare.
The unmodified-GDS `--abstract-cells` shape stays **not adopted**, for the
same reason as before. `run-flow.sh`'s signoff attempt stays the whole-request
compare.

### Update (2026-10-01, issue #401): re-measured on the re-composed assembly

Everything above was measured against the pre-#401 composition. The blocker is
unchanged — `options.combine_devices` is still one flag over one flattened
compare, and klayout-tools#1878 is still the reason no setting can be right for
every sub-block at once — but the compare it applies to is now a different,
larger, correctly-posed one, so the numbers are restated here rather than left
to be inferred:

| Quantity | Pre-#401 (`20260926-184816-e1176e3`) | #401 (`20261001-022205-455b772`), field-identical on the current `20261001-211249-1ca34e6` |
|---|---:|---:|
| `klt drc` | clean, 0 violations / 52 rules | clean, 0 violations / 52 rules |
| `klt lvs` verdict | `mismatch` | `mismatch` |
| mismatches / errors | 89 / 88 | **67 / 66** |
| devices layout / reference / matched | 871 / 871 / 804 | **1095 / 1095 / 1046** |
| nets layout / reference / matched | 443 / 444 / 411 | **554 / 555 / 519** |
| pins layout / reference / matched | 21 / 22 / 22 | 21 / 22 / 22 |
| `device.unmatched` | 67 | **49** |
| `net.merged` / `net.split` | 11 / 10 | **9 / 8** |
| `topology.flattened` | 1 | 1 |

Three readings, none of which should be over-claimed:

- **The compare got bigger and the mismatch count got smaller.** Both sides gain
  the 33 standard cells and 8 primitives the assembly had been omitting, and 242
  more devices match than before while 18 fewer fail. A re-scoring would not do
  that; a better-posed compare does.
- **The nine `net.merged` / eight `net.split` entries are all `sampling_frontend`'s
  own reference-port shape** (`BOOST_*`, `BPREF_*`, `FE_G_*`, `FE_BSBOT_*`, plus
  the DR-012 `GND` merge) — the same pre-existing items the earlier records
  carried, two fewer of each because the composition no longer carries
  `seln_inverters`' own copies. Not introduced by #401 and not fixed by it.
- **It is still a `mismatch`, and #401 was not scoped to change that.** What
  changed is that the two sides are now independently derived — see this
  document's own opening section — so this blocker's eventual clearance will
  produce a verdict that means what this flow has always claimed it would. That
  was issue #387's entire point, and it is what #401 delivers.

The 2026-10-03 update below supersedes the "not adopted" line above for the
unmodified-GDS `--abstract-cells` shape.

### Update (2026-10-03, issue #103): `--abstract-cells` reaches `match` on an unreleased klt with the #2396/#2398 fixes

The measurement used `klt 0.6.0+g3c0a6c3991f0`. That is klayout-tools `main` at
`3c0a6c3`, which carries the #2396 fix (PR #2433) and the #2398 fix (PR #2434).
The build sits in a throwaway, gitignored `layout/.venv-klt-head` and is reached
through the restored `SAR_ADC_TOP_KLT` override (operator-approved
2026-09-09). The PyPI pin in `layout/requirements.txt` is unchanged.

**Composition caveat.** These three records were measured on issue #103's
branch, which forked before #401. They are records of the **pre-#401
composition**, with `seln_inverters` in the slot `top_glue` now holds and no
`halflsb_offset` or decoupling cells. None of them is `reports/LATEST`, which
still names `20261001-211249-1ca34e6`, the newest record of the composition
this tree builds. The flow reads LATEST, as the decap probe's baseline and as
`run-erc.sh`'s input, so pointing it at a record of a retired composition
would grade the wrong layout. All three records are kept unchanged as
evidence for the claims below.

Record `reports/20261003-000826-5b86886/` covers the **unmodified GDS**:

- The `--abstract-cells` compare runs on the three macros (`abstract-cells.*`
  artifacts). The watched-pin collapse is gone: `TOP_N|VINN` and `TOP_P|VINP`
  stay separate. The hollow-reference `klt lvs` returns **`match`**, with
  devices 35/35/35, nets 61/61, pins 19/19 and no error-severity mismatch. The
  one remaining entry is a `device.geometry_not_compared` *warning*. KLayout's
  comparer treats MiM `A`/`P` as secondary parameters and compares only `C`.
- The probe ablations all agree. Every variant keeps the legitimate dual-label
  pair, and `cdac_array.VDD` binds to the routed net.
- The whole-request flat compare (no abstraction) is still a mismatch
  (klayout-tools#1878). The same **97 error-severity entries** appear as on
  0.6.0: 75 `device.unmatched`, 12 `net.merged`, 10 `net.split`. The black-boxed
  shape is therefore the signoff shape, and each sub-block's own LVS record
  covers its macro internals. *Counting convention:* this README and the PR
  quote that compare as "98 mismatches", the 0.6.0-era figure (97 errors plus
  1 `topology.flattened` warning). The record's own `lvs.json` reports
  `mismatch_count: 99` because the unreleased build adds one more *warning*,
  the same `device.geometry_not_compared` entry described above. The
  error-severity content is identical, so the 98-versus-99 difference is a
  warning-counting difference only.
- The hollow reference is now generated by `bin/generate-hollow-reference.py`.
  Apart from ordering it is byte-equivalent to the hand-built 2026-09-15
  reference, and the script still reproduces this record's reference from its
  own full reference. The compare is `run-flow.sh` **step 7c**. Step 7b is
  #440's decap probe, which landed on `main` in the meantime.
- New upstream DRC rules (`*.ongrid.1`, on the 0.005 um manufacturing grid)
  flagged 63,814 vertices on the first run. The two digital macros' placement
  x origins were 2.5 nm off-grid, and six escape-lead edges followed. Both are
  defects in this repo and are fixed in `bin/build_layout.py`: the origins
  are snapped (21.1175 -> 21.12 um for `sar_sequencer`, 87.6875 -> 87.69 um for
  the since-retired `seln_inverters` slot), and the escape-lead far edge is
  snapped. Record `20261003-000530-629f2e6` keeps the pre-fix measurement,
  `20261003-000742-5b86886` the intermediate 6-violation one, and
  `20261003-000826-5b86886` is DRC clean.
- *Provenance note on `(dirty)`:* `20261003-000826-5b86886/record.md` reads
  `repo commit 5b86886... (dirty)`. The uncommitted change in the tree at that
  moment was the on-grid fix to `bin/build_layout.py` (plus this README text
  and a `run-flow.sh` header comment), committed seconds later as `f611e6c`.
  The record's GDS is therefore `5b86886` + `f611e6c`'s `build_layout.py`.
  The record is append-only and is explained here, not regenerated.

**Merged onto the post-#401 composition (2026-10-03, not recorded).** When
`main` was merged in, the on-grid snap was kept for `sar_sequencer`. The
`seln_inverters` entry was dropped because #401 retired that macro.
`top_glue`'s `83.755` is already on the 0.005 um grid. Step 7c now
black-boxes `cdac_array`/`sar_sequencer`/`top_glue` and inlines
`halflsb_offset`. A single scratch run of the merged flow on the same
unreleased build was made only to check the conflict resolution. It was
deliberately **not** committed as a record, because the change under review
is a merge, not a measurement. That run gave the following:

- The `--abstract-cells` compare is **`match`**, with devices 45/45/45 and 0
  errors.
- The flat compare is unchanged from LATEST in every error field (66 errors;
  1095/1095/1046 devices).
- No DRC rule other than `*.ongrid.1` fired; the 988 flagged vertices were
  fixed and re-measured, see the 2026-10-03 re-measurement below.

Caveat: this needs an unreleased `klt`. A plain `run-flow.sh` on the pinned
0.6.0 will not reproduce the `match`, and it does not carry the ongrid rules
either. That holds until a release carries #2396/#2398.

### Update (2026-10-03, issue #103): re-measured on the post-#401 composition; DRC clean with the ongrid rules, `--abstract-cells` `match`

Record `reports/20261003-041400-571f036/` (now `reports/LATEST`) is the first
record of the **post-#401 composition** (six blocks, four decap cells) measured
on a `klt` carrying the #2396/#2398 fixes: `klt 0.6.0+g65b1b4d9b6e6`, klayout-tools
`main` at `65b1b4d` (a superset of the `3c0a6c3` the earlier records used). It
was built in a throwaway, gitignored `layout/.venv-klt-head` and reached through
`SAR_ADC_TOP_KLT`. The PyPI pin in `layout/requirements.txt` is unchanged.

- **DRC: clean, 0 violations**, on that build, whose deck includes the
  `*.ongrid.1` rules. The 988 ongrid vertices the previous section left open were
  one defect: `HALFLSB_OFFSET`'s dx was 119.451, 1 nm off the 0.005 um grid, so
  every vertex of `halflsb_offset` (all of its own geometry is on-grid in its
  local frame) and of the routes landing on it was off-grid. dx is now 119.45.
  `HALFLSB_PIN`'s `TOP_N`/`TOP_P` x had been transcribed 1 nm off the pin met2
  shapes' real centres (1.449/17.449 against 1.24..1.66 and 17.24..17.66, i.e.
  1.45/17.45), which is what the old dx had been compensating; both are corrected.
  Both legs move together, so DR-009's equality is unchanged (165.430 / 165.430 um,
  delta 0.0000) and the dummy-load figures are unchanged. A `klt 0.5.0` build (the
  one in the main checkout's `layout/.venv`; no ongrid rules) also reports clean on
  the new GDS. 0.6.0 itself was not re-run on it.
- **`--abstract-cells` compare (step 7c): `match`**, devices 45/45/45, nets 84/84,
  0 error-severity entries; one `device.geometry_not_compared` warning (KLayout
  compares only `C` on MiM).
- **Whole-netlist flat compare (step 7): still `mismatch`** -- 66 error-severity
  entries (49 `device.unmatched`, 9 `net.merged`, 8 `net.split`) plus 2 warnings,
  1095/1095/1046 devices, nets 554/555/519. Same blocker as before
  (klayout-tools#1878). The #2396/#2398 fixes concern the abstracted shape and do
  not change it. **Top-level LVS against the full flattened netlist is therefore
  not clean on any klt build tried.**
- **The `restore-cap-device-class.py` workaround is no longer needed on this
  build.** Ablation (scratch, not recorded; the extractor's raw
  `sar_adc_top.extract.spice` and `abstract-cells.extract.spice` fed straight to
  `klt lvs` with the same requests): flat 68 entries / 1046 devices matched, hollow
  `match` 45/45/45 -- identical to the restored netlists. It is still needed on the
  pinned 0.6.0 (#2397's fix is not in a release), so it stays in the flow and
  retires with the pin bump. `capclass.json` still reports `restored: 1034`
  because the extractor still writes bare `C` cards.
- `probe-abstract-cells.py` was a one-off ablation harness for the pre-fix gap; it
  was not run by `run-flow.sh` and was not needed for this measurement. Issue
  #1324 removed it -- it hardcoded the retired `seln_inverters` macro -- so it
  is in git history only; its results stay in each record's own
  `abstract-probe.*.summary.json`.

`20261003-041400-571f036/record.md` reads `repo commit 571f036... (dirty)`: the
uncommitted tree was the `build_layout.py` grid fix plus this text, committed
right after, so the record's GDS is `571f036` + that commit's `build_layout.py`.

Records `20261003-000530-629f2e6`, `-000742-5b86886` and `-000826-5b86886` are
the retired pre-#401 composition and are kept unchanged as evidence.

### Update (2026-10-14, issue #103): hierarchical extract does not clear the whole-netlist mismatch -- the mismatch is DR-012's substrate merge, not the combine scoping

klayout-tools#2722 (`klt extract --hierarchical-cells`, per-cell `.SUBCKT`
output so `options.combine_devices_per_circuit` can scope the layout side) was
merged upstream as #3096 on 2026-10-11T07:32Z. **It is not in any release:**
`klayout-tools==0.7.0` was published 2026-10-08T17:37Z, three days earlier, its
`klt extract --help` has no such flag, and `v0.7.0...6bbed29` is 60 commits
ahead. The PyPI pin in `layout/requirements.txt` therefore stays at 0.6.0 and no
flow record was minted. The measurement below used a throwaway venv (outside the
repo) built from klayout-tools `main` at `6bbed29`
(`klt 0.7.1.dev380+g6bbed29ae978`, klayout 0.30.12).

`bin/probe-hierarchical-lvs.sh` (new in `51263071`; it read a flow record and
wrote only a new append-only `probe-reports/<id>/`. Since removed by #1328,
after DR-031 ratified a grading method that does not use it -- it is in git
history at that commit) ran four LVS compares on the composed GDS of
record `20261003-041400-571f036` in one tool build
(`probe-reports/20261014-054828-aa2a164/summary.txt`). "Hierarchical" = the six sub-block cells selected with
`--hierarchical-cells`, the per-circuit settings the `run-flow.sh` step-7
comment documents (comparator/sar_sequencer/top_glue `true`;
cdac_array/sampling_frontend/halflsb_offset `false`), then flattened. "Flat" =
`run-flow.sh` step 7's shape. "Diagnostic reference" = the real reference with
the top-level `GND` net renamed `VGND` inside `.SUBCKT sar_adc_top` only -- the
merge DR-012 records, nothing else. It is **not** a signoff reference.

| | layout | reference | status | devices lay/ref/matched | nets lay/ref/matched | errors |
|---|---|---|---|---|---|---|
| A | hierarchical, per-circuit combine | real | `mismatch` | 2101/2101/2051 | 554/555/519 | 50 `device.unmatched`, 9 `net.merged`, 8 `net.split` |
| B | hierarchical, per-circuit combine | diagnostic | **`match`** | 2101/2101/2101 | 554/555/555 | 0 |
| C | flat, `combine_devices` | diagnostic | **`match`** | 1095/1095/1095 | 554/555/555 | 0 |
| D | flat, `combine_devices` | real | `mismatch` | 1095/1095/1046 | 554/555/519 | 49 `device.unmatched`, 9 `net.merged`, 8 `net.split` |

D reproduces the `20261003-041400-571f036` record's own verdict (66 errors, same
counts) on the newer build. What the table supports, and no more:

- Hierarchical extraction **works as a mechanism** here: the per-circuit compare
  runs and reproduces D's matched population (`top_glue` and `sar_sequencer`
  contribute no unmatched device in either A or D; A's unmatched devices are in
  `sampling_frontend`, `cdac_array`, `comparator`, `halflsb_offset` and the
  decaps, as D's are).
- It **does not change the verdict**: A and D carry the same 9 `net.merged` and
  8 `net.split`, and A has one more `device.unmatched` than D (50 vs 49). The
  extra entry is the second analog decap (`DECAP_A1`): D's whole-request combine
  folds the two analog decaps into one device, while A's per-circuit mode leaves
  the top-level circuit uncombined.
- The mismatch is **not** attributable to combine scoping (the premise of
  klayout-tools#1878/#2722 as this README recorded it): C and B, both against a
  reference that differs from the real one only by that one renamed net, reach
  `match` with **0 error-severity entries** -- flat and hierarchical alike, so
  hierarchical extraction is not needed for the match either.
- What the table does **not** show: that the design is LVS clean against
  `design/sar_adc_top.spice`. B and C compare against a modified reference. The
  real reference keeps `GND` and `VGND` as distinct ports, per the schematic and
  DR-012; the layout cannot (shared p-substrate). Whether a compare modulo that
  declared merge satisfies the acceptance criterion (for example via `klt lvs`'s
  documented `hints`) is a spec-level decision for the operator, so **no
  acceptance box is ticked** and the pin is not bumped.

### Update (2026-10-14, issue #103): the hierarchical-extract probe re-run on the host `klt` build -- field-identical

The host `klt` (`klt 0.7.1.dev428+gc68a2198cafc`, newer than the `6bbed29` build
the previous update measured) now lists `klt extract --hierarchical-cells`.
`bin/probe-hierarchical-lvs.sh` (since removed by #1328, see above) re-run
unchanged on the same GDS (record `20261003-041400-571f036`) wrote
`probe-reports/20261014-212619-4e58071/`. Result, same four measurements:

| | status | devices lay/ref/matched | nets lay/ref/matched | errors |
|---|---|---|---|---|
| A hier / real ref | `mismatch` | 2101/2101/2051 | 554/555/519 | 50 `device.unmatched`, 9 `net.merged`, 8 `net.split` |
| B hier / diagnostic ref | `match` | 2101/2101/2101 | 554/555/555 | 0 |
| C flat / diagnostic ref | `match` | 1095/1095/1095 | 554/555/555 | 0 |
| D flat / real ref | `mismatch` | 1095/1095/1046 | 554/555/519 | 49 `device.unmatched`, 9 `net.merged`, 8 `net.split` |

Every count equals the `20261014-054828-aa2a164` probe's. The conclusion
stands unchanged: the only difference between match and mismatch is the
`GND`/`VGND` merge DR-012 records (diagnostic reference, not a signoff
reference). **No acceptance box is ticked and the pin stays at 0.6.0.** The
remaining step is an operator/spec-level decision on whether LVS modulo that
declared merge satisfies "LVS clean against `design/sar_adc_top.spice`"; no
agent may relax that criterion or the reference. No new klt gap was found, so
nothing was filed at klayout-tools.

## Remaining work (tracked against #103)

- [x] Place all **six** blocks via `klt gen-compose` `placement.strategy:
      "explicit"`, each sourced as a `blocks[].cell` entry (#1189). Five until
      issue #401, which swapped the retired `seln_inverters` for `top_glue` +
      `halflsb_offset`.
- [x] **Re-compose against the current schematic and re-derive the LVS
      reference from it (issue #401, the third and last piece of #387).**
      `bin/build_layout.py` places `top_glue` and `halflsb_offset`;
      `bin/generate-lvs-reference.py`'s `.SUBCKT sar_adc_top` wrapper is derived
      from `design/sar_adc_top.spice` on every run instead of being a string
      literal; `seln_inverters` is retired from the composition. DRC re-run clean
      (0 / 52 rules), `klt erc` re-run clean (0 findings, four supplies at one
      island each), LVS re-run against a regenerated **1095**-device reference
      with **1046** matched and **67** mismatches in the same four categories
      (`reports/20261001-022205-455b772/`,
      `erc-reports/20261001-022622-455b772/`). The composed extent grows to
      290.500 × 386.200 µm, which is the omitted glue drawn.
- [x] **Gate the derivation, not just fix it (issue #401).**
      `bin/check-composition-parity.py` asserts the placed block set, the net on
      every one of their pins, this assembly's own top-level port set and the
      composition the LVS reference emits are all re-derived from
      `design/sar_adc_top.spice` — with a negative control (`--self-test`, a
      moved `SELp0` binding) that must be caught. Wired into `npm run check:ci`
      as `check:composition-parity` and run as a hard gate before `run-flow.sh`
      mints any record.
- [ ] **Re-run `sim/full-conversion-transient/` on an extracted netlist, which
      is what DR-009 asks for and what no verdict in this directory can
      substitute for.** Issue #401 bounds DR-009's dummy-load imbalance
      geometrically (6.5 % of drawn top-level conductor, against a declared
      10 %; see "DR-009's matched pairs") and makes the matching an asserted
      construction property rather than prose — but DR-009's Consequences
      section asks for a post-extraction re-simulation, and that is still owed.
      Blocked in practice on the same thing T1 item 7 is: a usable `klt pex`
      path on this composition (see the last item in this list).
- [x] **Place DR-017's on-die decoupling (issue #440).** `Cdecap_a`/`Cdecap_d`
      are drawn as four `klt gen cap_array` unit cells (two per domain,
      `MF = 2`) and tied across their own domains' supply/return conductors;
      DRC re-run clean (0 / 52 rules), `klt erc` re-run clean (0 findings, all
      four supplies at one island on the new geometry), LVS re-run against a
      regenerated **871**-device reference in the same four mismatch
      categories. DR-017's Decision §3 area budget is **confirmed placeable at
      `MF = 2`** against a direct back-end occupancy measurement, and cost no
      die area — so no superseding record was needed. See "On-die decoupling
      (DR-017)" above, including the ESR the ties cost (DR-017's own open
      residual, quantified by that pass at 13.8 Ω / 13.4 Ω per domain, ~80 % of
      it single-cut vias).
- [x] **Cut that ESR with via arrays — on a measurement, not on the
      projection (issue #465).** Whether lowering the ties' resistance helps was
      genuinely ambiguous (Q ≈ 1.06 damping vs. sharpening the DR-015
      resonance), so it was simulated first:
      `sim/supply-impedance-sensitivity/records/20260926-183200-e8fa47c.md`
      measured the drawn resistance *raising* all four die-side rails, worst rail
      12.135 → 16.180 mV pp (1.333×) at `tt_27c_1.80v`. Every via2/via3 in the
      four ties is now a 2 × 2 array of four cuts, taking the ESR to
      **7.172 Ω / 6.863 Ω per domain** at DRC clean (0 / 52 rules), `klt erc`
      clean (0 findings, four supplies at one island each), a field-identical
      LVS verdict (89 mismatches, 871/871/804) and an unchanged bounding box
      (`reports/20260926-184816-e1176e3/`,
      `erc-reports/20260926-184830-e1176e3/`). **Still open, and not implied
      closed**: the reduced value has not been re-simulated (that ladder has two
      rungs, not a third at the array value), and the interconnect *inductance*
      half of DR-017's item needs `klt pex` (klayout-tools#1878).
- [x] Hand-route (`klt draw`) every net in the interconnect table above.
      `layout/sar-adc-top/bin/build_layout.py` documents the concrete
      floorplan/layer-alternation scheme that made this tractable (met1
      horizontals / met2 verticals in the dense digital channel, met3
      horizontals / met4 verticals in the analog-region crossings — see that
      module's own docstring and its `analog_leg()`/`DROP_X` comments for
      the specific same-layer collisions found and fixed along the way).
- [x] Produce and commit the composed top-level GDS under this directory,
      following the `layout/trivial-cell/` record convention
      (`reports/<timestamp>-<sha>/` with `draw.json`/`compose.json`,
      `drc.json`, `extract.json`/`extract.unfiltered.json`, `lvs.json`,
      `record.md`).
- [x] `klt drc` clean at the top level (0 violations).
- [x] Build the top-level LVS reference (`layout/sar-adc-top/bin/
      generate-lvs-reference.py`): a hierarchical SPICE netlist calling each
      sub-block's own already-generated flat reference subckt plus the
      top-level interconnect, run through `klt lvs` with
      `options.flatten_reference: true` (issue #1085).
- [x] `klt extract --pin-source-cells` reaches 19/19/19 promoted/reference/
      matched top-level pins (klayout-tools#1513/#1515, resolved).
- [x] `layout/requirements.txt` bumped to the officially released
      `klayout-tools==0.5.0`, which retired the `SAR_ADC_TOP_KLT` override
      for step 7. It was re-instated 2026-10-03 for step 7c's
      `--abstract-cells` compare only, until a release carries
      klayout-tools#2396/#2398.
- [ ] **Blocked on klayout-tools#1878 and klayout-tools#1876** (see "Update:
      re-run against the officially pinned `klayout-tools==0.5.0`" above) for
      an actual `klt lvs` **match** verdict — the connectivity itself is
      verified correct by the unfiltered-extraction, net-by-net check in each
      record's own `record.md`, and the pin declaration is exact; what
      remains is (1) a `combine_devices` scoping gap the 0.5.0-era
      `combine_devices_per_circuit` feature does not actually close for this
      composition's flat layout-side extraction (klayout-tools#1878,
      superseding the now-closed klayout-tools#1552), and (2) a newly
      surfaced capacitor device-class round-trip regression
      (klayout-tools#1876) — neither is fixable by this repo alone.
- [x] `layout/requirements.txt` bumped to `klayout-tools==0.6.0` (2026-09-23,
      the first release carrying #2147/`3cc085c`). Re-measured: whole-request
      compare unchanged (98), `--abstract-cells` collapse unchanged, mechanism
      located (see "Update (2026-09-23)" above).
- [ ] **klayout-tools#2396 and #2398 are fixed upstream (merged 2026-09-24,
      not yet released).** Re-measured on the post-#401 composition on `main`
      @ `65b1b4d` via `SAR_ADC_TOP_KLT` (record `20261003-041400-571f036`): the
      `--abstract-cells` compare returns `match` and DRC is clean with the
      ongrid rules (the `HALFLSB_OFFSET` grid snap is done). Still open: a
      release that carries both fixes, then a pin bump, then a re-run on that
      release. #2397 is also fixed in that build; the cap-class workaround
      measured as a no-op there and retires with the pin bump.
      Original text: **Blocked on klayout-tools#2396** (MiM top-plate short inside an
      `--abstract-cells` black box) **and klayout-tools#2398** (well-tap
      erasure cutting off `cdac_array.VDD`) for the `--abstract-cells` path.
      Once both ship in a release, re-run `run-flow.sh` step 7c — the
      `--abstract-cells` extraction and hollow-reference compare on the
      unmodified GDS. If that reaches `match`, promote it into
      `run-flow.sh` as the signoff shape.
      Separately, klayout-tools#2397 decides when
      `bin/restore-cap-device-class.py` can retire. `capclass.json`'s
      `noop: true` can no longer be the trigger, because #1876 was fixed on
      the reader side.
- [ ] Once an actual `match` verdict is reached, revisit whether `klt pex` (now
      implemented, unlike the tooling gap #103's own body anticipated) is
      usable for T1 item 7's post-layout verification — not attempted this
      increment, since `klt pex` presumes a device/net correspondence to
      attach parasitics onto, which does not yet exist here.

### T1 items 3/4/7: what this issue makes checkable at the top level

Per #103's own acceptance criteria, this is the accounting of which items
this issue's work makes checkable (run, with a real verdict) versus which
remain tool-blocked, as of this record:

- **Item 3 (DRC clean)**: **checkable and clean.** `klt drc` reports 0
  violations on the fully composed 5-block layout (unchanged since PR #174).
- **Item 4 (LVS clean)**: **checkable, not yet clean.** The pin-declaration
  blocker (klayout-tools#1513) was resolved (via the now-retired
  `SAR_ADC_TOP_KLT` override, and since this issue's own `klayout-tools==0.5.0`
  pin bump, via the officially pinned `klt`) — `klt lvs` runs with an exact
  19/19/19 pin correspondence instead of refusing to seed a comparison at
  all. It still reports `mismatch`, now blocked on exactly one gap: the
  original `combine_devices` scoping gap (klayout-tools#1552) is closed
  upstream but its fix (`combine_devices_per_circuit`) does not actually
  apply to this composition's flat layout-side extraction
  (klayout-tools#1878). The capacitor device-class round-trip regression
  0.5.0 additionally introduced (klayout-tools#1876) no longer contributes:
  `bin/restore-cap-device-class.py` neutralises it locally and
  self-retires once it is fixed upstream (98 mismatches / 412 matched nets,
  back to the pre-regression breakdown). **Re-checked 2026-09-23 on
  `klayout-tools==0.6.0`: still checkable, still not clean.** The
  whole-request compare is unchanged at 98. The `--abstract-cells` path,
  the only shape that has come close, is now blocked on klayout-tools#2396
  and #2398, not #2142. #2142 is fixed in 0.6.0 but was not this collapse's
  cause.
- **Item 7 (post-layout verification via `klt pex`)**: **not attempted,
  blocked on item 4.** `klt pex` is implemented upstream (unlike the tooling
  gap #103's own body anticipated when filed), but extracting parasitics
  presumes the device/net correspondence a clean LVS match would establish;
  running it against a netlist `klt lvs` itself cannot yet confirm
  corresponds to the schematic would not produce meaningful top-level
  evidence. Left for the follow-up that resolves klayout-tools#1878.

## Provenance

Clean room: this document only records geometry already drawn by this
repo's own sub-block flows (#99–#102, plus `layout/top-glue/`'s PR #402 and
`layout/halflsb-offset/`'s PR #497, which replaced this flow's own earlier
`layout/seln-inverters/` macro at issue #401) — no third-party layout,
floorplan, or netlist was consulted. Every coordinate in the pin tables above
was read directly off one of those committed artefacts (`klt cells`, a
`klayout.db` shape/label dump, or a routed DEF's own `PINS` section), and
`bin/check-composition-parity.py` re-derives the *composition* from this repo's
own schematic netlist on every run.

### `klt` build required: resolved — pinned `klayout-tools` (0.5.0, now 0.6.0), no override needed

`reports/20260907-110058-a546200/` through `reports/20260908-072857-80df05e/`
were generated with a `klt` build from klayout-tools commit
[`2313dd0301b2dd90e4cad9a2cf1c62ff36d3a9b5`](https://github.com/2AMLogic/klayout-tools/commit/2313dd0301b2dd90e4cad9a2cf1c62ff36d3a9b5)
(#1515, "feat(extract): add `--pin-source-cells` for gen-compose'd
multi-macro pin declaration", merged 2026-09-06), via the `SAR_ADC_TOP_KLT`
env-var override — `layout/requirements.txt` pinned `klayout-tools==0.4.0`
at the time, and PyPI had not yet published a release newer than that.

`klayout-tools` v0.5.0 published to PyPI 2026-09-15T02:19:49Z, confirmed
(via `gh api .../compare`) to contain both `2313dd0301b2dd90e4cad9a2cf1c62ff36d3a9b5`
(#1515) and commit `5598e540` (#1556, `options.combine_devices_per_circuit`)
as ancestors. `layout/requirements.txt` now pins `klayout-tools==0.5.0`, and
`layout/sar-adc-top/bin/run-flow.sh`'s `SAR_ADC_TOP_KLT` override is
retired — `reports/20260915-120341-1e90b14/` onward (current:
`reports/20260915-222624-10afb15/`) is generated entirely
from the officially pinned `layout/.venv/bin/klt`, reproducible by any third
party via the ordinary `layout/bin/setup-venv.sh` + `layout/sar-adc-top/bin/
run-flow.sh` invocation, with no extra build step. See "Update: re-run
against the officially pinned `klayout-tools==0.5.0`" above for what that
re-run found: DRC and the unfiltered connectivity check are unaffected, but
the `klt lvs` verdict is not — bumping past 0.4.0 also picked up
klayout-tools#1558's capacitor SPICE-writer change, which regresses this
flow's specific pre-extracted-netlist LVS shape (klayout-tools#1876), and
`combine_devices_per_circuit` itself does not close the original
`combine_devices` scoping gap for this composition's flat layout-side
extraction (klayout-tools#1878). Both are real, currently-open upstream
gaps, not resolved by this pin bump alone — but only #1878 still costs this
flow anything: #1876 is neutralised locally by
`bin/restore-cap-device-class.py` (see "Update: klayout-tools#1876 worked
around locally" above), which needs no `klt` build change and retires itself
when the upstream fix lands.

`klayout-tools` v0.6.0 published to PyPI 2026-09-22T18:52:45Z and contains
`3cc085c` (#2147) and #1921 (#1876's reader-side fix).
`layout/requirements.txt` has pinned `klayout-tools==0.6.0` since
2026-09-23; `reports/20260923-131726-fa1e0af/` onward is generated from that
pin. That record, and the trivial-cell regression record
`layout/trivial-cell/reports/20260923-131710-fa1e0af/`, were produced inside
a Linux container (`python:3.14-bookworm`, the same pinned `klt`/`klayout`
wheels, the same pinned sky130A PDK mounted read-only, and the worktree
bind-mounted so `run-flow.sh` ran unmodified). The macOS host this
session ran on was failing library validation for every native Python
extension (`library load mig callout failed`), a host fault rather than a
flow change. The DRC/extract/LVS verdicts match the macOS-generated 0.5.0
records field for field wherever the tool behavior did not change.
