# Chipalooza Challenge #4 (Sky130) — 10-bit SAR ADC proposal

**Status of this document: DRAFT design record, not a submission-ready
proposal.** Open Circuit Design's [Chipalooza Challenge
#4](https://opencircuitdesign.com/chipalooza/) rules page (`rules-4.html`)
had not published as of this document's authoring (2026-09-05); the
epic tracking table (2AMLogic/2am#542) lists a 2026-11-09 publish date.
Per this issue's own acceptance criteria, this document assumes the common
structure shared by Challenges #2/#3 (`rules-2.html`/`rules-3.html`) until
`rules-4.html` publishes, and does not block on the unpublished rules. **When
`rules-4.html` publishes, a follow-up pass must re-verify every slot-budget
number and rail assumption in §2 against the actual text** — nothing here is
final. **Update 2026-11-10: `rules-4.html` is now live (HTTP 200, challenge
start 2026-11-09); the re-verification is §2.2.1, and it changes the
dedicated-pad budget from the assumed 0–4 to the published 1–3. Update
2026-11-13: re-fetched at the same byte count, with a sha256 now pinned in
§2.2.2, so §2.2.1's figures stand; §2.2.2 extends the reconciliation to the
page's proposal-content, repository-hygiene and design-conformance
requirements, which the first pass did not grade. Further update, same day:
§2.2.3 grades `get-involved.html`, a second governing page neither earlier
pass fetched, whose proposal-content I/O item is worded longer than
`rules-4.html`'s — the per-pad special-requirements declaration it asks for
now lives there. §2.2.4 records the four pages checked on 2026-11-13,
including the published launch date and the harness details still pending
at the time. The published proposal deadline was 2026-11-23. Update
2026-12-03: §2.2.5 fetches the two pages the earlier passes did not, the
Challenge #4 schedule page and the series FAQ, and grades ten `rules-4.html`
passages none of them had quoted. The four earlier pages are byte-unchanged,
so every §2.2.1 to §2.2.4 figure stands, and no spec row moves. Update
2026-12-04: §2.2.6 follows the landing page's own pointer to the Challenge
#2 chip and reads, at the slot interface only, the two harness repositories
Challenge #4's harness is developed from. The six pages are byte-unchanged
and no §4 verdict moves. In both predecessors the padframe fixes the slot's pin
count and the wrapper exposes one switched supply per rail. `VINP`, `VINN` and
`VCM` use three dedicated pins. If both references also need dedicated pins,
the ADC needs five, above the published ceiling of three. Update
2026-12-06: §2.2.7 re-fetches all twelve pages. `rules-4.html` is
byte-unchanged; five other pages were republished on 2026-12-05, after the
proposal period closed, and the new Design Status page counts 44 accepted
proposals against up to 18 places on the harness chip. Every passage the
earlier passes quoted is still on its page, no §2 figure moves and no §4
verdict moves. Update 2026-12-16: §2.2.8 re-fetches all thirteen pages.
This is the first recorded change to `rules-4.html` since its publication.
The schematic design review is now the week of January 4, 2027, the layout
design review the week of February 8, 2027 and the final design review the
week of March 8, 2027. Tapeout remains May 19, 2027. Every passage the
earlier passes quoted from the rules page is still on it, so the resource
list and the 1–3 dedicated-pin ceiling stand.
No §4 verdict moves.**

**Source repository**: `2AMLogic/sky130-sar-adc` (`visibility: public`,
flipped 2026-08-25 per Epic #542 Phase 4A — confirmed via `gh repo view`
at authoring time). Every number in §4 is transcribed from this
repository's own append-only `sim/` evidence and from
[`spec/target-spec.md`](../../spec/target-spec.md) /
[`docs/characterization-report.md`](../../docs/characterization-report.md),
with a dated citation to the record it came from. Per `CLAUDE.md`'s
clean-room rule, nothing in this document is derived from, or checked
against, any other party's implementation — every figure traces to this
repo's own design sources or its own re-runnable `sim/` testbenches.

This document reports the design's status **honestly, including where it
falls short of the brief's full sign-off bar** — per `CLAUDE.md`'s "no claim
without a testbench" and "no spec row is relaxed to make a result pass"
rules, and per this issue's own acceptance criteria ("every spec row states
met/unmet... no row is relaxed to make it pass"). It is not written as if it
were submission-ready; it is a snapshot of where the design stands and what
remains before it would be.

---

## 1. Type of IP block

A 10-bit, single-channel, differential, top-plate-sampled
Successive-Approximation-Register (SAR) analog-to-digital converter,
implemented entirely on Sky130's 1.8 V core transistor flavor
(`nfet_01v8`/`pfet_01v8`) plus the MiM capacitor its CDAC array and sampling
front end are built from (`cap_mim_m3_1`), with `sky130_fd_sc_hd` standard
cells for all of its digital logic — the SAR sequencer and the top level's own
SEL-drive/readout glue alike (§3). Provisional sample rate range: 100 kS/s – 1
MS/s (DRAFT, not yet re-derived from settling data — see §4).

**That device inventory is re-derived, not asserted** (check 20 of the
[citation gate](check_proposal_citations.py), added 2026-09-25): this design
instantiates **3** `sky130_fd_pr` primitive flavours — `cap_mim_m3_1`,
`nfet_01v8`, `pfet_01v8` — and that set is compared, in both directions,
against every instance line of
[`design/sar_adc_top.spice`](../../design/sar_adc_top.spice) (the full
hierarchy, not just the top cell). This is the sentence §2.1's rail position
rests on: a thick-oxide `nfet_g5v0d10v5`/`pfet_g5v0d10v5` pass device entering
the netlist — the DR-002 tripwire §2.1 names — fails CI here instead of
leaving §2.1's "no device above the 1.8 V core rail" claim to a reader's
attention. `design/regen_netlist.sh --check` carries its own DR-001
device-flavour gate over the same netlist, against a hard-coded allow-list —
but it runs only in `.github/workflows/ci.yml`'s PDK-gated `pdk-smoke` job
(nightly / `workflow_dispatch` / an opt-in `run-pdk-smoke` label), whereas
this check runs in `Repo checks` on every pull request, and it grades the
*document* rather than the netlist. Neither substitutes for the other.

---

## 2. I/O list, including test ports

### 2.1 Rails: this block is ratified single-supply, 1.8 V core throughout

**This section corrects an assumption in this issue's own filed body.** The
issue that requested this document assumed, as a starting point, "Sky130's
native rails (1.8V digital / 3.3V analog)" — i.e. that the analog signal
path would run on a 3.3 V-class device. That is **not** what this repository
has designed or ratified. Per
[`spec/target-spec.md`](../../spec/target-spec.md) (supply flavor ratified
2026-08-13, [DR-001](../../spec/decision-records/DR-001-supply-flavor-scope.md);
numeric rows ratified 2026-08-19,
[DR-003](../../spec/decision-records/DR-003-numeric-spec-derivation.md)):

- The **entire** signal path — CDAC array, sampling front end, comparator,
  and SAR sequencer — is built on the **1.8 V core** device flavor
  (`nfet_01v8`/`pfet_01v8`), at the same 1.8 V supply point as the digital
  logic. There is no separate 3.3 V (or higher) analog rail anywhere in this
  design. **One voltage, two domains** (issue #355,
  [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)):
  the analog side is on `VDD`/`GND` and the standard cells on `VPWR`/`VGND`,
  which are separate nets with separate top-level pins and are deliberately
  not tied on-die — a partition of supply *domains*, not of supply
  *voltages*, so every §4 row below is still reported at one supply point.
- `V_REF = V_DD = 1.8 V` — **at** the core rail, not above it. Per the
  ratified DR-002 tripwire in `spec/target-spec.md`, a higher-voltage or
  mixed-voltage arrangement (thick-oxide front end, `nfet_g5v0d10v5`/
  `pfet_g5v0d10v5`) is explicitly **deferred**, and would require its own
  ratification (a DR-002 follow-on) before any switch is drawn on it. This
  design has never simulated, laid out, or characterized any device above
  the 1.8 V core rail.
- CLAUDE.md's framing of the pass-device flavor for a "3.3 V input" as "a
  ratification question, not an assumption" describes a decision this repo
  has not had to make, because the ratified full-scale input range never
  exceeds 1.8 V (see §6). If a future Challenge #4 slot budget forces a
  wider input range, that would trip the DR-002 tripwire and require a new
  decision record — it is not assumed here.

Every row in §4 below is therefore reported at a single supply point,
1.8 V ± 10 % (1.62 / 1.80 / 1.98 V), not two rails.

### 2.2 Pad table, mapped to the Challenge #4 slot budget

Budget as published on `rules-4.html` (fetched 2026-11-10, reconciled in
§2.2.1): up to 24 digital control inputs, up to 12 digital test outputs, up
to 4 shared (multiplexed) analog lines, **1–3 dedicated pins**, a
bandgap-referenced bias voltage and up to 2 bandgap-referenced current
sources. (This table was first drafted against the Challenge #2/#3 common
structure's *0–4* dedicated pads, which `rules-4.html` does not repeat.)

| Signal | Dir | Assumed Challenge slot | Count used | Notes |
|---|---|---|---|---|
| `VDD` | supply | 1.8 V analog rail | — (rail, not a slot line item) | The **analog** supply: sampling front end, CDAC array, comparator, and the DR-009 offset network. Same 1.8 V supply point as the digital rail below, but a **separate domain** — see the `VPWR`/`VGND` row and §2.1 |
| `VINP`, `VINN` | in, dedicated (2 pads) | dedicated pad (budget: 1–3) | 2 | Differential analog input, driven onto the sampling front end (`design/sampling_frontend.sch`), 0–`V_REF` single-ended range each side |
| `VREFP`, `VREFN` | in, dedicated (2 pads) | harness-supplied bandgap reference — **mismatch flagged below** | 2 | Differential reference into the CDAC array's bottom-plate switches. **Open item**: this design's reference is differential (two nodes), while the common structure names a single "bias/bandgap reference." Whether the harness can supply a differential pair, or whether this design would need to derive `VREFN` locally from a single-ended harness reference, is unresolved — named here, not guessed (see §7) |
| `VCM` | in, dedicated | dedicated pad (budget: 1–3) | 1 | Common-mode bias, `V_REF/2 = 0.9 V` nominal (`VDD/2` across supply corners). Every functional testbench in this repo still drives it from an ideal source — no on-chip `VCM` buffer/reference network exists in this design. A drive-impedance/decoupling *budget* now exists, full-ratified-PVT-grid on every one of its four legs (bare `R_source` at both the worst-case and legacy windows, `C_decouple` at both windows) — first re-derived on 2026-09-08 against the post-issue-#236 sampling front end (the `Sa` gate-net move and `Cmsw` `W=1 µm`→`W=16 µm` widening that fixed the sampling acquisition-window bottleneck, §4/§7 Item 2, also changed this budget's own DUT netlist, per issues #245/#248 via PRs #249/#250), and then re-run across all four full-grid legs on 2026-11-13 via `klt sim` on the batch fleet under `sky130A @ f6eeac7` / `ngspice-47` (issue #881; same post-#236 DUT fragment sha256 `df68166b…`, with the PDK, simulator, execution-route and shared-deck differences recorded as uncontrolled in each record). All four full-grid legs, at every one of the 9 ratified corners, come back right-censored at ≤ 100 kΩ bare `R_source` (both the 1-LSB and 0.1-LSB thresholds) and ≤ 1000 pF `C_decouple` (1-LSB threshold) — a materially looser, corner-invariant result than the pre-#236 data superseded below (which spanned 1 kΩ–30 kΩ and, at 4/9 legacy-window corners, found no nonzero swept resistance inside 1 LSB at all — the smallest nonzero value that window sweeps being 10 kΩ, so "no positive budget found", not a measured 0 Ω). In both current 2026-11-13 `C_decouple` records every one of the 9 corners is explicitly marked `100000 (fallback)` — the sweep-ceiling value their runner falls back to when no swept bare resistance exceeds 1 LSB (matching their companion bare records' right-censored ≤ 100 kΩ at all 9 corners, both tiers) — and their Result sections state that 9 of 9 ratified corners had nothing for decoupling to rescue, so those two legs bound the error with decoupling added on top of an already-passing resistance rather than rescuing a failing corner (§7 Item 6). Current full-grid records (2026-11-13, issue #881): [`sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md) (`records/LATEST`, bare worst-case), [`sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md) (bare legacy), [`sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md) (`C_decouple` worst-case), [`sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md) (`C_decouple` legacy) — superseding [`sim/vcm-drive-budget/records/20260908-100413-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-100413-f3e2914.md) / [`20260908-101358-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-101358-f3e2914.md) / [`20260908-113002-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-113002-f3e2914.md) / [`20260908-115336-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-115336-f3e2914.md), respectively (each of which superseded its pre-#236 counterpart, [`sim/vcm-drive-budget/records/20260907-052526-f589273.md`](../../sim/vcm-drive-budget/records/20260907-052526-f589273.md) / [`20260907-090200-7768162.md`](../../sim/vcm-drive-budget/records/20260907-090200-7768162.md) / [`20260907-104958-a546200.md`](../../sim/vcm-drive-budget/records/20260907-104958-a546200.md) / [`20260908-021006-f48a228.md`](../../sim/vcm-drive-budget/records/20260908-021006-f48a228.md)); single-corner default-path record (not re-run by #881, `sky130A @ c6d73a35` / `ngspice-46`): [`sim/vcm-drive-budget/records/20260908-074408-80df05e.md`](../../sim/vcm-drive-budget/records/20260908-074408-80df05e.md) (supersedes [`sim/vcm-drive-budget/records/20260905-201703-f012255.md`](../../sim/vcm-drive-budget/records/20260905-201703-f012255.md)), quantifying — not yet closing — the same class of gap the port-parity sibling `gf180-sar-adc` names for its own `V_CM` row (see §7 Item 6) |
| `CLK` | in | digital control input (budget: ≤24) | 1 | Master clock; provisional range 1.2–12 MHz (DRAFT, [DR-006](../../spec/decision-records/DR-006-sar-sequencer-bit-count-and-timing-budget.md), not re-derived from settling data) |
| `RST_B` | in | digital control input | 1 | Active-low asynchronous reset into the ring sequencer |
| `DOUT9..DOUT0` | out | digital test output (budget: ≤12) | 10 | Raw decision register, `DOUT9` = MSB. See §5 step 2 for the offset-binary decode. |
| `BUSY` | out | digital test output | 1 | High through the ten bit trials and end-of-conversion period. Its falling edge marks the start of acquisition. |
| `VPWR`, `VGND` | supply | 1.8 V digital rail + its return | — (rails, not slot line items) | The **digital** supply for the two `sky130_fd_sc_hd` standard-cell macros (`sar_sequencer`, `top_glue`) and DR-017's digital on-die decoupling pair (`Cdecap_d`, placed as `decap_d0`/`decap_d1` by issue #440); issue #401 replaced the retired `seln_inverters` bank in the composition on 2026-10-01. Added to the block's interface on 2026-09-24 by issue #355 / [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md): the rails are deliberately **not** tied to `VDD`/`GND` *in metal* on-die (digital switching is coincident with the comparator decision by construction, so a shared metal rail would put the standard-cell bank's switching current on the comparator's own supply), and before #355 they reached no top-level supply at all — which `klt erc` graded as a structural power-delivery failure (§3, §7 item 9). Same 1.8 V supply point as `VDD`; the star point between the two domains is off-die. `VGND` and `GND` are nevertheless **one electrical node** in bulk sky130 (see the `GND` row) |
| `GND` | supply | analog return | — (rail, not a slot line item) | The **analog** return: the node `sampling_frontend`, `cdac_array`, `comparator`, `halflsb_offset` and DR-017's analog on-die decoupling pair (`Cdecap_a`) all return through. Added to the block's interface on 2026-09-24 by issue #362 / [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) — before it, `VDD` was a port and its return was not, so the block had `.GLOBAL GND` and no terminal a package could bond to. The pad is the **p-substrate node's own drawn front-side terminal, not a second node**: bulk sky130 offers no isolation, and this block's own composed extraction reports `GND` and `VGND` as one net (`GND\|VGND\|VSS`, 884 devices on `layout/sar-adc-top/reports/LATEST`, `20261203-015327-2ebfc40f` — up from 692 before #440 placed the four decoupling unit cells (696) and #401 replaced `seln_inverters` with `top_glue` and `halflsb_offset`; the third label is `cdac_array`'s own ground terminal, drawn by issue #377 / [DR-013](../../spec/decision-records/DR-013-analog-ground-mesh.md), joining the same node, not a new one). Two ground pads on one node is the intended shape — two bond points, so the digital return travels off-die rather than through the die's substrate past the comparator |

**Totals against the assumed budget, machine-checked** (check 10 of the
[citation gate](check_proposal_citations.py), added 2026-09-17): **2** of ≤24
digital control inputs (`CLK`, `RST_B`), **11** of ≤12 digital test outputs
(`DOUT9..DOUT0` + `BUSY`), **3** of 1–3 dedicated pads (`VINP`, `VINN`,
`VCM`), and **2** harness-supplied reference lines (`VREFP`, `VREFN`). Each of
those four counts is recomputed from this table's own Count and slot columns
rather than re-added by hand, so a row added, re-counted, or re-categorised
fails CI here instead of leaving a stale total behind — and a row that is
charged against the budget while matching none of the four categories fails
too, so a new signal cannot slip past the totals by being uncategorised. If
the harness cannot supply a differential reference, its two lines must become
dedicated pads as well — **5 dedicated pads against a 1–3 ceiling**, which
exceeds it (that number is gated too, as the dedicated pads plus the
harness-supplied reference lines). This is stated as an open slot-budget risk,
not resolved by assumption (see §7). `rules-4.html` has now published and
does not remove the risk — it lists a single bias voltage, not a differential
pair, so the two-line reference is still unmatched (§2.2.1).

**Update (2027-01-01, §2.2.9): the Sky130 harness has published its slot
wrapper and `config.txt`.** The budget above is the page's and is left as
written. The published wrapper exposes the twenty-four inputs this table
assumes, sixteen test outputs where the page says twelve, eight shared analog
lines where the page says four, and still a single bias voltage, so the
reference mismatch and the five-pad risk stand. The table, its totals and its
slot mapping are unchanged; §2.2.9 records the reading.

There is **no on-chip SPI interface** in this design — `design/sar_adc_top.sch`
exposes only the parallel `CLK`/`RST_B`/`DOUT*`/`BUSY` port set (see §2.3).
This is a plain design fact (the netlist's own port list,
`design/sar_adc_top.spice`), not a ratified interface-scope decision record
the way the port-parity sibling `gf180-sar-adc` has one (`DR-0005`) — no
equivalent decision record exists in this repo. If Challenge #4's SPI
control interface must reach this block's own control/readback ports rather
than only global harness configuration, a small interface-adapter
sub-block would need to be designed; that is not assumed to already exist.

### 2.2.1 Reconciliation against `rules-4.html` (published 2026-11-09)

Issue #121 acceptance criterion 4. Source: `https://opencircuitdesign.com/chipalooza/rules-4.html`,
fetched 2026-11-10 (HTTP 200, 13 704 bytes). The page is third-party and
mutable; the figures below are what it said on that date, not a pinned
record. Compared against the assumptions §2.2 was drafted under:

| Item | Assumed (Challenge #2/#3 structure) | `rules-4.html` says | Effect on this design |
|---|---|---|---|
| Digital control inputs / test outputs | ≤24 / ≤12 | up to 24 / up to 12 | none — 2 of 24, 11 of 12 |
| Shared analog lines | 4, multiplexed | 4, behind switches of "less than 5 ohms", shared by all eighteen projects, "not … for high-frequency analog signaling" | none for the pad count; no input or reference line is routed through them, so the budget is unused |
| **Dedicated pins** | **0–4** | **one to three**, any signal pad from the pad library | **delta.** `VINP`, `VINN`, `VCM` fill all 3; the differential reference would add 2 more (5 of 3) |
| Reference | "harness-supplied bias/bandgap reference" | one "bandgap-referenced bias voltage" plus up to 2 bandgap-referenced current sources | **no change to the §2.2 open item**: a single bias voltage does not obviously supply a differential `VREFP`/`VREFN` pair. "Any exceptions to the resource list need to be approved" |
| SPI control interface | supplied by the harness | not mentioned on the page; slot size and I/O configuration are "TBD" in the harness repository | unconfirmed either way; the §2.2 no-SPI-in-this-block statement stands unchanged |
| Rails | 1.8 V digital / 3.3 V analog | 1.8 V (digital) and 3.3 V (analog) available; pad library is the dual 1.8 V core / 3.3 V periphery library | consistent with §2.1. **New text**: a design that runs at 1.8 V on-chip but interfaces the padframe "need[s] to ensure overvoltage protection on [its] inputs and outputs". This design is 1.8 V throughout (DR-001/DR-002) and has no input protection network drawn; **not assessed here** — tracked as a new open item in §7 |
| PVT | not stated | post-layout verification over PVT "for commercial spec (maximum 110 °C is acceptable)" | the ratified corner range is −40/27/125 °C (DR-003), which spans that; post-layout PVT itself is still pending (criterion 3) |
| Layout forms | standalone block | two forms: standalone reusable layout **and** the layout inside the slot wrapper; wrapper template and slot size TBD | wrapper cell not started; blocked behind the top-level layout (#103) |
| Licence / repository | Apache 2.0 preferred, public repo | same, plus a repository template "once it has been made available" and sign-off scripts | repo is Apache-2.0 and public; template adoption not yet possible if the template is unpublished — not checked here |
| Capacity | not stated | up to 18 designs per test chip; designs ranked if more complete than fit | none |
| Schedule | not stated | proposals due 2026-11-23; schematic/pre-layout review week of 2026-12-28; layout/post-layout review week of 2027-02-01; final review week of 2027-02-22 | this document is the proposal draft; it still carries DRAFT status and the unmet sign-off rows in §4 |

What this pass does **not** establish: no spec row is changed, none is
relaxed, and no §4 verdict moves. The pad overrun (5 of 3 if the harness
cannot supply a differential reference) is now a stated conflict with a
published limit rather than with an assumed one; resolving it needs either an
approved exception from the organisers or a design change, and that choice is
an operator decision, not made here. `rules-4.html` itself says further
layout and test specifics are still to be announced on the project forum, so
this table is expected to be revisited.

**Update (2026-12-16, §2.2.8): the Schedule row's three review weeks have
moved.** The row is the 2026-11-10 reading and is left as written. On the
rules page as republished on 2026-12-16, the schematic/pre-layout review is
the week of January 4, 2027, the layout/post-layout review the week of
February 8, 2027 and the final review the week of March 8, 2027. The
proposals-due date did not move. Every other row of this table was read
again on the republished page and stands. The current dates are in §2.2.8's
tables.

### 2.2.2 Second reconciliation pass (2026-11-13): the requirements §2.2.1 did not grade

Issue #121 acceptance criterion 4, second pass. Source re-fetched the same
way: `https://opencircuitdesign.com/chipalooza/rules-4.html`, 2026-11-13,
HTTP 200, **13 704 bytes** — the same byte count §2.2.1 recorded on
2026-11-10 — sha256
`120db18a0d7781d7c94680888f79e2158e67327bd90b0c6fbe4ee6f6ddc8b4fb`. §2.2.1
recorded a size and not a digest, so the matching size is evidence that the
page did not change between the two fetches rather than proof of it; the
digest is recorded here so the next pass can compare byte-exactly instead of
by length. **Every §2.2.1 row stands unchanged on this fetch**: no
resource-list, rail, PVT, layout-form, licence, capacity or schedule figure
moved, and the pad-budget delta it reported (published 1–3, assumed 0–4) is
still what the page says. A 2026-12-02 fetch returned HTTP 200 and the same
SHA-256 digest, confirming the published budget still allows 1–3 dedicated pins.

What this pass adds is the *other* half of the page. §2.2.1 reconciled the
**resource list and schedule**; the page also states **proposal-content,
repository-hygiene and design-conformance** requirements that were not graded
there, and several of them land on this document and this repository rather
than on the slot budget. Each is graded below against the current tree, under
the same rule as the rest of this document: nothing is marked met that is not,
and no row of §4 is relaxed or moved by this pass.

| Requirement, as published | Where this repository stands | Verdict |
|---|---|---|
| Proposal states "the type of IP block", and the block "should be … useful within the context of a system-on-chip" | §1 — a 10-bit differential charge-redistribution SAR ADC, a block class an SoC routinely needs; the device inventory behind that description is re-derived from [`design/sar_adc_top.spice`](../../design/sar_adc_top.spice) by check 20 of the [citation gate](check_proposal_citations.py) rather than asserted. The page points participants at the earlier Efabless challenge's designs as a starting point; per `CLAUDE.md`'s clean-room rule this design takes nothing from any of them, which costs nothing here — the page permits reuse, it does not require it | **MET** |
| "List of I/O, including test ports" | §2.2 pad table (every port categorised against a slot) and §2.3's verbatim `.subckt sar_adc_top` port list; both are machine-checked against `design/sar_adc_top.spice` by check 10 of the [citation gate](check_proposal_citations.py), so a port cannot be added, dropped or re-categorised here without failing CI | **MET** for the port list. For the additional clause in `get-involved.html`, see the per-pad declarations in §2.2.3 and the source comparison in §2.2.4. |
| "Functional description of the IP block" | §3 | **MET** |
| "A target specification with all relevant characteristics, including average, minimum, and maximum values (as appropriate), **and absolute limits**" | §4 carries a `Target (min/typ/max)` column and a per-row verdict for every row, traced to [`spec/target-spec.md`](../../spec/target-spec.md) or a dated `sim/` record. §4 and [DR-026](../../spec/decision-records/DR-026-absolute-maximum-ratings.md) apply the 5.0 V model-validity bound across the two plates of every `cap_mim_m3_1` instance (28 netlist lines) and state the external rail-span constraints. The analog gate–source window applies to the comparator clock and sample control. At ideal-rail TT/27 °C/1.80 V with archived ngspice defaults, five of 60 control samples fell below ground and five exceeded supply. These archived samples leave physical rail crossings unresolved (§4). For both comparator outputs, the digital window covers X3/X7 in each XNOR. Switching checks for XNOR X0/X8 and mux X4/X5, joint PVT qualification and the model span of the 84 special NFETs remain open. DR-026 gives rail-tracking input drive windows and checks both output devices’ electrical drain–source spans on powered rails. Host drivers must remain high impedance. Allowable back-drive current and duration are open. Row 14 records an informational historical allocation of ±15 mV for die-return motion during the 12 MHz midscale conversion (3.2–4.2 µs) in the earlier bonded, decoupled package simulation. The current-design repeat covers TT/27 °C/1.80 V only. Joint qualification with the pin windows remains open (§4). Pin undershoot, operating and storage temperature, ESD/latch-up, internal bootstrap nodes, the special NFETs and the CDAC summing nodes remain open. DR-003 requires verification at 1.62, 1.80 and 1.98 V. The top point exceeds the 1.95 V device model ceiling and awaits operator disposition. | **PARTIAL — min/typ/max MET; DR-026 states device-level model-validity bounds (individual transistor biases, drive conditions proposed for the ADC rows, and the 5.0 V MiM-capacitor plate-to-plate figure); ADC pin absolute-maximum stress ratings remain OPEN; remaining rows still open, DR-026 unratified** (§7 item 12) |
| "An outline of a test plan for validating the IP block through measurement" | §5, written against the current port list and gated for port parity by the citation gate's test-plan check | **MET** |
| "List of any equipment available for use in testing" and "CVs of the designers", both "sent separately from the proposal document" | Outside this document by the page's own instruction, and outside what this repository holds: both are operator-held material | **N/A here — operator action** |
| "personal and institutional details are to be left out of the main proposal document" | This document names no individual. The single institutional string in it is §8's Apache-2.0 attribution line ("Copyright 2026 2AM Logic"), which is a licence fact rather than designer identification — removing it would misstate the licence this repository ships under | **Flagged, not changed** — whether the organisers read a licence copyright line as an institutional detail is theirs to say, not this pass's to assume |
| "Avoid putting unnecessary data dumps into the repository … Simulation results should be summarized in plots, not raw data, but it must be possible to reproduce the raw data from the design sources in the repository on demand" | Five summary figures are tracked under [`docs/plots/`](../plots/) (`git ls-files` filtered on `*.png`/`*.svg`/`*.jpg`/`*.jpeg`/`*.pdf`/`*.gif`: 5 as of this pass; this row read **zero** until #835 landed), rendered by [`sim/report/plots.py`](../../sim/report/plots.py) from evidence already committed under `sim/` — no simulation is run to draw them — and re-checked by `sim/report/plots.py --check` through `npm run check:ci`. Every `sim/` result is still reported as Markdown tables inside append-only records, with per-corner raw artifacts committed beside them; reproduction is documented per flow in [`sim/README.md`](../../sim/README.md) | **Reproducibility MET; "summarized in plots" MET for the five figures §7 item 13 lists** — the one summary it deliberately leaves undrawn (linearity from the 5-code transfer bench), and the untouched "avoid unnecessary data dumps" half of the same sentence, are recorded there |
| "Sign-off data is required (i.e., final DRC and LVS results)" | `signoff/` carries the block manifest, the graded [`signoff/t1-report.json`](../../signoff/t1-report.json) and [`signoff/run-signoff.sh`](../../signoff/run-signoff.sh)`--check`, plus the hash re-derivation CI runs over every cited artifact | **Mechanism MET**. DRC passes on the pinned 0.6.0 deck. Device-level LVS and full-ADC post-layout PVT remain UNMET (§4). |
| "Every design should follow the repository template (once it has been made available)", whose "scripts for running basic sign-off verification … must be able to run by anyone cloning the repository and show a verified result" | The Chipalooza template is still unpublished (the page offers the IHP-challenge template as generally applicable). This repository's own equivalent runs from a bare clone today: `signoff/run-signoff.sh --check` needs only the `klt` pin in [`signoff/requirements.txt`](../../signoff/requirements.txt) — no PDK, no KLayout engine — and exits 2 rather than silently passing when `klt` is absent; `npm run check:ci` runs the headless gate set | **Runnable verified result MET; template adoption PENDING publication** |
| "The design must be verifiable with open source EDA tools … AI may be used in support of circuit design but must not be a requirement for the end user of the IP block to use, verify, or modify the IP block" | Directly relevant: this block is AI-designed, which `CLAUDE.md` states openly. Every verification entry point is open-source and agent-free — xschem, ngspice, `klt`/KLayout, driven by committed shell and Python (`package.json`'s `check:ci`, `sim/README.md`'s per-flow cold-start commands, `signoff/run-signoff.sh`). No step of using, verifying or modifying this block requires an AI agent | **MET** — the AI provenance is disclosed, and no verification path depends on it |
| "Changes to the target specification mid-design must be approved" | Two §4 rows are still DRAFT: **Sample rate** (provisional, never re-derived end-to-end) and **ENOB / INL-DNL** (DR-007 still `proposed`). Ratifying either *after* a proposal is submitted is a mid-design specification change in the page's sense, needing organiser approval on top of this repository's own `spec/` decision-record gate | **Exposure noted** (§7 item 12); not resolvable here |
| "Proposals are due two weeks from the beginning of the challenge, which is November 23, 2026", with proposal review the week of November 23 | **10 days after this pass.** This document is still headed "DRAFT design record, not a submission-ready proposal", and two of the rows above (CVs, equipment list) are operator-held material no automation here can produce | **Operator decision** — whether, when and under whose name to submit |

Nothing in this table moves a §4 verdict, and none is claimed to. Three rows
opened genuinely new gaps that were invisible while the rules were unpublished
(absolute limits, plot summaries, the mid-design ratification exposure); they
are carried as §7 item 12 — and the first two as issues #834 and #835 — rather
than folded into §4, because none of them is a spec row. Of those three, the
plot-summary gap is the one this pass closes: #835's rendering step landed as
§7 item 13, and item 12(b) now records it as closed; #834 has since closed via
PR #842 (merged 2026-12-11, landing `DR-026`'s device model-validity bounds and
drive windows in §4 and `spec/target-spec.md`), while ADC pin stress ratings,
the remaining open rows in item 12(a) / item 24, and the mid-design
ratification exposure stay open. The two conflicts
§2.2.1 found are tracked as #836, routed to an operator.

### 2.2.3 Per-pad special requirements (added 2026-11-13): what `get-involved.html` asks for and `rules-4.html` does not

Issue #839. The challenge is published across more than one page, and the page
its own landing page names for *what a proposal must contain* words the I/O
item longer than `rules-4.html` does. Fetched 2026-11-13 from
`https://opencircuitdesign.com/chipalooza/get-involved.html`: HTTP 200,
4 245 bytes, sha256 prefix `6cc41a25`, server `Last-Modified` Mon, 09 Nov 2026
18:14:16 GMT (`Last-Modified` is a server-stated header, trusted exactly that
far; the digest is this pass's own measurement of the bytes received). Its
proposal-content list states:

> "List of I/O, including test ports. **Note any special requirements such as
> low resistance to the pad.**"

`rules-4.html` carries the first sentence and **not** the second. §2.2.2's "List
of I/O" row grades the shorter wording and stands exactly as written; this
section grades the longer one. Against it, §2.2's pad table and §2.3's verbatim
port list categorise every port against a slot but state a *special requirement*
for none of them — no pad was silent about its slot and every pad was silent
about its requirements.

The table below is this document's answer to that clause: one row per port of
§2.3's `.subckt sar_adc_top` list, every port covered exactly once, no cell
blank.

**How to read it.** A *declared requirement* is a constraint this design states
on what the harness or board must provide at that pad. A **figure** appears only
where a dated `sim/` record puts one there. The four supply rows share the
records cited below. **"No evidence"** means the pad plausibly carries a
requirement of this class and no campaign in this repository has measured it;
the row names the issue that would produce the number, and no number is guessed
in its place — per `CLAUDE.md`'s no-claim-without-a-testbench rule, that is the
honest entry, and it is *not* the same entry as "none". Both rows that carried
that entry on 2026-11-13 (`VINP`/`VINN` and `VREFP`/`VREFN`) have since been
superseded by dated updates in their own cells; their retained "No evidence"
wording is historical. **"None declared"** is a statement about the interface's
own shape rather than a measurement, and every such row says what it does not
cover.

**Supply-terminal evidence (2026-12-03).** The four supply rows report simulated
die-side peak-to-peak voltage over one steady-state conversion at a 12 MHz clock.
Each range gives the minimum and maximum for the four-bond `package` network
across the nine ratified PVT points on the September schematic (DUT SHA-256
`6a0be472`, PDK `c6d73a35`). The November run covers tt/27 °C/1.80 V on
schematic `3a519b41` and PDK `f6eeac7d`. Its DUT hash matches
`design/sar_adc_top.spice` as of this update; the two runs differ in both DUT
and PDK revision, so the November values are not points on the September grid.
[September grid](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md) and [November nominal run](../../sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md).

In both runs, the `package` network models a separate 102.2 mΩ + 1.914 nH bond
path per terminal. The `no-gnd-pad` comparison removes only the analog ground
bond, leaving the 30 Ω substrate link to the digital return. These impedances
are model assumptions. At both −0.25 and +0.25 times `V_REF`, the captured codes
match the ideal control at every measured corner in both networks. The
zero-differential input sits at the sign-bit decision boundary, so DR-018
excludes it from the sensitivity comparison; both records also exclude the
`±0.78·V_REF` near-full-scale inputs because they carry pre-existing ~100 LSB
error at every corner (common-mode saturation at large differential input,
tracked under issue #267). [Package model (DR-015)](../../spec/decision-records/DR-015-package-parasitic-assumption.md) and [code interpretation (DR-018)](../../spec/decision-records/DR-018-midscale-code-metastable-msb.md).

| Port | Special requirement | Where it comes from |
|---|---|---|
| `VINP`, `VINN` | **Low source impedance — required, no figure declared.** During the SAMPLE window these two pads charge the CDAC top plates through the sampling switches, so a series source impedance forms an RC with the sampled capacitance inside the acquisition window DR-006 allocates — the same mechanism the `VCM` row below has a measured budget for, on the pads that carry the signal instead of the bias | **"No evidence" as written 2026-11-13 (issue #839) — historical; the dated update at the end of this cell supersedes it.** [`sim/full-conversion-transient/testbench/full_conversion_tb_fragment.spice`](../../sim/full-conversion-transient/testbench/full_conversion_tb_fragment.spice) drives both from ideal `PWL` sources with nothing in series, and at that date no `sim/` campaign swept a source impedance at *these pads*. Two campaigns do put a resistance on nets of the same name one level down, and neither is a budget for this pad: [`sim/comparator-decision/comparator_campaigns/kickback.py`](../../sim/comparator-decision/comparator_campaigns/kickback.py) lands a **fixed 1 kΩ** series `Rsrc` on the *comparator's* own `VINP`/`VINN` input pins (`KICKBACK_RSRC_OHM` — a kickback-stimulus shape at one value, not a sweep), and [`sim/comparator-decision/testbench/comparator_core_extracted.spice`](../../sim/comparator-decision/testbench/comparator_core_extracted.spice) carries ~203 Ω extracted interconnect parasitics inside that same comparator's layout. The campaign named to produce this pad's figure was **#847**. **Update (2026-12-02, issues #121 and #1137).** #847 closed on 2026-11-13. [`sim/input-drive-budget/records/20261113-110421-e03343e.md`](../../sim/input-drive-budget/records/20261113-110421-e03343e.md) puts one ideal source in series with a swept `R_source` on each of these two pads (the same value on both) and measures the **control-relative differential acquisition error** of the sampling front end's own fragment as it acquires a new full-scale differential step — the error against that corner-and-window's own `R_source = 0` row — at the ratified 9 corners and at both acquisition windows. A budget is the largest swept resistance still inside the tier, so it is a lower bound quantised to the sweep list. Every budget falls below the sweep ceiling. At the DR-006 worst-case (12 MHz, 83.333 ns) window the **1-LSB tier** budget is **1 kΩ** at eight corners and **300 Ω** at the binding corner `tt_27c_1.62v`; that window's **0.1-LSB tier** is 1 kΩ at six corners, 300 Ω at `ss_27c_1.80v` and `tt_-40c_1.80v`, and 100 Ω at `tt_27c_1.62v`. At the legacy (400 ns) window the **1-LSB tier** is **10 kΩ** and the **0.1-LSB tier** 3 kΩ, at all nine corners. The campaign uses the 3.5156 mV differential LSB as its reference scale (DR-003 Item 2) — and at that worst-case window's `tt_27c_1.62v` the control row's own raw error (−0.1866 LSB) already sits outside the 0.1-LSB tier, so every figure here is control-relative. **What this is not:** a declared requirement. The record grades no spec row and proposes none; its DUT is the front-end fragment with `Csamp` standing in for the CDAC, not the composed ADC; it models series resistance only, with ideal `VCM`, references and supply (no pad capacitance, ESD, package or bond-wire inductance); and its stimulus is a full-scale step between consecutive samples, the worst case for a near-Nyquist input. §4’s Sample rate row reports the 83.333 ns acquisition result at 1 kΩ of external series resistance per input pad against the 1-LSB tier. The DRAFT Kickback row in [`spec/target-spec.md`](../../spec/target-spec.md) uses a fixed 1 kΩ source at each embedded comparator input to measure peak pin disturbance across a decision edge ([DR-011](../../spec/decision-records/DR-011-comparator-kickback-target-row.md)). Those comparator inputs connect to `TOP_P` and `TOP_N` in the assembled ADC. |
| `VREFP`, `VREFN` | **Low drive impedance — required, no figure declared.** The CDAC draws transient charge from the reference at **every** bit trial, so these are the pads the brief's own example ("low resistance to the pad") lands on most directly. **No ohm value is declared for them**, here or anywhere else in this document | **"No evidence" as written 2026-11-13 (issue #839) — historical; the dated update at the end of this cell supersedes it** — the finding §7 item 11(a)(iii) recorded at that date. [`sim/vcm-drive-budget/`](../../sim/vcm-drive-budget/) budgets `VCM`; [`sim/supply-impedance-sensitivity/run_supply_impedance.py`](../../sim/supply-impedance-sensitivity/run_supply_impedance.py) budgets the four supply terminals and states that `VREFP`/`VREFN`/`VCM` "stay ideal at the die". The campaign named to produce the figure was **#841**, which §7 item 11(a)(iii) waited on before the shared-analog-bus route could be chosen. **Update (2026-12-02, issues #121 and #1137).** #841 closed on 2026-11-13. [`sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`](../../sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md) drives the whole `design/sar_adc_top.spice` through a series `R_ref` on each of these two pads (the same value on both) and measures the **change in captured output code** of five DC differential inputs, each read against the *same corner's own* `R_ref = 0` control row rather than the ideal code, over the nine ratified corners (54 units in one request) at 1 MS/s with a 12 MHz clock (DR-006 worst case). A budget is the largest swept resistance whose code movement stays inside the tier. At the **1-LSB tier** it is **800 Ω** at six corners and **200 Ω** at `ff_27c_1.80v`, `sf_27c_1.80v` and `tt_-40c_1.80v`; at the **0-LSB tier** it is 5–800 Ω per corner. All budgets fall below the 3200 Ω sweep ceiling. At the 0-LSB tier, `5 Ω` is a simulated point that moves no countable code at 9/9 corners. One of the five inputs, `+0.78·V_REF`, is already clipped at full scale by the pre-existing DR-021 droop in every control row, so the record excludes it rather than counting it as a zero: the budgets bound the four inputs that can register movement and say nothing about that one. At `sf_27c_1.80v`, one control code differs by 1 LSB from the ideal-drive record, which limits the precision of the 0-LSB boundary. **What this is not:** a declared requirement. The record grades nothing, changes no spec row and chooses no route, and it models two resistors only — no bus or pad capacitance, inductance, decoupling or other projects' loading — so the high-frequency behavior of the shared analog bus remains unmeasured. §7 item 11(a)(iii) reports the result and the outstanding route decision (#836). |
| `VCM` | **No low-resistance requirement *shown on the sampled differential error*; the common-mode level at the pad is not budgeted.** A source resistance of **100 kΩ** still holds the sampled differential error inside 0.1 provisional LSB at all nine ratified PVT corners, at both acquisition windows — that error is the only quantity the four cited full-grid records budget. 100 kΩ is the largest value swept, so the budget is **right-censored**: the tolerance is at least that and the measurement does not say where it ends. On-die decoupling is right-censored at the 1000 pF top of its own sweep too, on the full grid at both windows — but **at the 1-LSB tier only**, not the 0.1-LSB tier this row's bare-`R_source` sentence covers, and both decoupling records warn the error is **not monotonic** in `C_decouple`, so that censored value is not necessarily the smallest sufficient one. In both current 2026-11-13 decoupling records (issue #881) every one of the 9 corners is explicitly marked `100000 (fallback)` — the sweep-ceiling value their runner falls back to when no swept bare resistance exceeds 1 provisional LSB, matching the two companion bare records' right-censored ≤ 100 kΩ at all 9 corners in both tiers — and their Result sections state that 9 of 9 ratified corners had nothing for decoupling to rescue, so the decoupling column measures what a capacitor does on top of a resistance that was already passing bare, and shows no corner being rescued. **What the same records show at that resistance.** Their `VCM(end)` column — probed at the same end-of-SAMPLE instant (`probe_ns`, two 10 ps transient steps before the SAMPLE pulse ends, per `sim/vcm-drive-budget/run_vcm_drive_budget.py`) as `TOP_P`/`TOP_N`, read at 100 kΩ with `C_decouple = 0.00 pF` (a 1 aF `C_IDEAL_F` card in the shared `klt sim` deck; an omitted card in the superseded 2026-09-08 local-loop runs) — gives **1.566 V to 1.747 V** at eight corners (`1.56618 V` at `tt_27c_1.62v` to `1.74683 V` at `tt_27c_1.98v`) and **0.919 V** (`0.91858 V`) at `tt_125c_1.80v` ([`sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md), worst-case window; identical to three decimals to the superseded `20260908-113002-f3e2914.md`), and **1.342 V to 1.522 V** (`1.34200 V` at `tt_27c_1.62v` to `1.52235 V` at `tt_27c_1.98v`) and **0.913 V** (`0.91308 V`) at `tt_125c_1.80v` ([`sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md), legacy window; matching the superseded `20260908-115336-f3e2914.md` within 10 µV), against each corner's driven `VDD/2` bias (`0.81 V` at `tt_27c_1.62v`, `0.90 V` at the seven `1.80 V` corners, `0.99 V` at `tt_27c_1.98v` — +0.727 V to +0.808 V above `VDD/2` at those eight corners in the worst-case window and +0.511 V to +0.568 V in the legacy window). So at the resistance this row declares acceptable, the bias node sits far from its `VDD/2` target at eight of the nine corners while the differential error stays inside the tier above. **What that departure does to the composed ADC is not measured by this campaign**: its DUT is the sampling front end's own fragment, and [`sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md) (like the superseded `20260908-100413-f3e2914.md`) states it "does not, on its own, establish what R_source/C_decouple an actual on-chip VCM buffer or off-chip reference network would present". No record in this repository shows that departure is harmless, and none shows it breaks anything; why `tt_125c_1.80v` stays near `0.90 V` while the other eight corners depart is untraced here | Measured, full ratified 9-point PVT grid (`klt sim` batch on `sky130A @ f6eeac7` / `ngspice-47`, issue #881; same post-#236 DUT fragment sha256 `df68166b…` as the superseded 2026-09-08 local-loop records, with uncontrolled PDK/simulator/execution-route/shared-deck differences noted in each record): [`sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md) (`records/LATEST`, DR-006 worst-case 83.333 ns window, superseding [`20260908-100413-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-100413-f3e2914.md)) and [`sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md) (legacy 400 ns testbench-convention window, superseding [`20260908-101358-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-101358-f3e2914.md)), both right-censored at the 100 kΩ sweep ceiling at the 1-LSB and 0.1-LSB tiers alike; the decoupling axis on the same grid in [`sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md) (worst-case window, superseding [`20260908-113002-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-113002-f3e2914.md)) and [`sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md) (legacy window, superseding [`20260908-115336-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-115336-f3e2914.md)), each reporting a 1-LSB budget column only. **Scope**: the DUT is the sampling front end's own fragment, not the composed top level, and the budget is the one §2.2's `VCM` row describes |
| `VDD` | **Its own bond, and no on-die metal tie to the digital rail** ([DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)). No resistance figure is declared | With all four bonds, `VDD` spans 8.574–13.200 mV on the September grid. The November nominal value is 8.969 mV. |
| `GND` | **Its own bond to the board star point: this pad may not reach the board only through the p-substrate.** Structural, not numeric — there is no resistance figure to meet, there is a bond to provide | [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) specifies the bond. With it, analog ground spans 7.710–13.964 mV on the September grid. Removing it increases the excursion at all nine points. Both networks reach their maximum at ff/27 °C/1.80 V, where removing the bond raises the excursion from 13.964 to 17.055 mV. In the November nominal run it rises from 9.620 to 13.383 mV. |
| `VPWR` | **Its own bond, kept off `VDD` in metal on-die** (DR-010): the standard-cell bank switches coincident with the comparator decision by construction, so a shared metal rail would put its switching current on the comparator's own supply. No resistance figure is declared | With all four bonds, `VPWR` spans 11.190–15.531 mV on the September grid, peaking at tt/27 °C/1.98 V. Its November nominal value is 13.452 mV, the largest of the four terminals. |
| `VGND` | **Its own bond, so the digital return travels off-die rather than through the die's substrate past the comparator.** One electrical node with `GND` in bulk sky130 — this block's own composed extraction reports them as one net — but a second bond point, which is the intended shape (§2.2). No resistance figure is declared | [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md) gives the digital return its own top-level pin, and [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) records the composed-extraction evidence that `GND` and `VGND` share one p-substrate net. With all four bonds, the digital return spans 9.549–15.162 mV on the September grid. Its November nominal value is 11.612 mV. |
| `CLK` | **None declared.** A static CMOS gate input with no DC path to the pad: at the provisional ≤ 12 MHz clock (DR-006, DRAFT) a pad-scale series resistance costs RC delay against the input capacitance, not conversion accuracy | Design statement, **unmeasured**: every committed `.spice`/`.cir` deck drives `CLK` from an ideal `V` or `B` source with nothing in series. One campaign does put a resistance on a net of this name one level down, and it is not a budget for this pad: [`sim/comparator-decision/testbench/comparator_core_extracted.spice`](../../sim/comparator-decision/testbench/comparator_core_extracted.spice) carries **183–403 Ω** `RCLK_t*` extracted interconnect parasitics on the *comparator's* own clock pin — the same case the `VINP`/`VINN` row names. **What this row does not cover**: an edge-rate or duty-cycle requirement at the pad. This document declares none and no campaign measures one, so the "none" is about resistance to the pad and about nothing else |
| `RST_B` | **None declared**, on the same basis as `CLK` — a static CMOS gate input into the ring sequencer, asserted on the reset sequence rather than per conversion | Design statement, **unmeasured**, with the same uncovered edge-rate question as the `CLK` row |
| `DOUT9..DOUT0` | **None declared on resistance to the pad, and no off-chip load is specified.** These are standard-cell outputs read as digital test outputs; a pad-scale series resistance costs RC delay against whatever the harness presents, not the accuracy of the conversion that produced the code | Design statement, **unmeasured at pad scale**: no deck places an off-chip or pad-scale load on these outputs, and no deck places a series resistance on them at all. The only load any committed deck puts on them is [`sim/digital-partition/`](../../sim/digital-partition/)'s declared **5 fF** per-output interface load ([`records/20261010-132019-f757b0e.md`](../../sim/digital-partition/records/20261010-132019-f757b0e.md), that campaign's current record) (`digital_char.LOADS_F["DOUT"]`, labelled there an *experiment assumption* standing in for the on-die downstream readout gate load — not a ratified spec value and not a pad-scale figure), emitted into that campaign's committed decks as e.g. `Cld14 DOUT0 0 5.0000e-15`. **What this row does not cover**: a maximum harness-side load capacitance the harness's digital output pad may present — none is declared or measured here, and [`sim/digital-sta/`](../../sim/digital-sta/) grades the two digital macros' own routed timing against a Liberty corner set, not an off-chip load |
| `BUSY` | **None declared**, on the same basis as `DOUT9..DOUT0` — a conversion-in-progress strobe out of the same standard-cell bank | Design statement, **unmeasured at pad scale**, on exactly that row's basis: no off-chip or pad-scale load and no series resistance in any deck, and the same declared 5 fF on-die interface load (`digital_char.LOADS_F["BUSY"]`, emitted as `Cld13 BUSY 0 5.0000e-15`), with the same uncovered harness-side-load question |

**Coverage.** Eleven rows covering **22 of 22** ports of §2.3's `.subckt
sar_adc_top` list, each port exactly once: `VINP`/`VINN` (2), `VREFP`/`VREFN`
(2), `VCM` (1), `VDD` (1), `GND` (1), `VPWR` (1), `VGND` (1), `CLK` (1),
`RST_B` (1), `DOUT9..DOUT0` (10), `BUSY` (1). Ports are grouped into one row
only where the declaration and its basis are identical, the same convention
§2.2's pad table uses for `DOUT9..DOUT0`. This is a **separate** table from
§2.2's deliberately: §2.2's columns are what check 10 of the
[citation gate](check_proposal_citations.py) reads port-for-port against
`design/sar_adc_top.spice`, and a declaration column does not belong in a
machine-checked slot categorisation.

**Verdict against `get-involved.html`'s longer wording: PARTIAL.** Every pad
carries a declaration. In the 2026-11-13 assessment (issue #839), nine of the
eleven rows carried either a measured figure or a reasoned "none declared".
For the other two rows it reported that "**no ohm value exists for
`VREFP`/`VREFN`** (#841) **or for `VINP`/`VINN`** (#847), because no campaign
in this repository has measured either, and those two rows say so rather than
borrowing a number." The "less than 5 ohms" rating in `rules-4.html`
for the shared analog multiplexer switches is **not** adopted as this block's
reference requirement: that figure describes the harness's own switches, bussed
to all eighteen projects, and says nothing about what this CDAC needs. Carried as
§7 item 14.

**Update (2026-12-02, issues #121 and #1137).** With #841 and #847 complete,
seven rows now cite measurements and the four digital rows explain why they
declare no resistance requirement. The two pad-pair rows above give the
measured tolerances for reference-drive resistance on the composed ADC and
input-source resistance on the sampling front-end fragment. The verdict stays
**PARTIAL** because the design has yet to declare a numeric resistance
requirement for either pair. §7 item 14 tracks that gap.

**What this section does not establish.** A declared requirement is this
design's statement of what it needs, not an organiser-confirmed property of any
slot. The harness repository's I/O configuration is still TBD (§2.2.1), so a pad
whose requirement the published harness cannot meet would be a new conflict at
that point — the pad-budget conflict already known is §2.2.1's, tracked as #836.
**No §4 verdict moves because of this section, no row of
[`spec/target-spec.md`](../../spec/target-spec.md) changes, and §2.2's pad table
and its machine-checked totals are untouched.**

### 2.2.4 Third reconciliation pass (2026-11-13) across the four Challenge #4 pages

The two earlier checks for #121 (§2.2.1 and §2.2.2) used `rules-4.html`.
The challenge landing page also directs applicants to `get-involved.html`
for the proposal contents. The third pass recorded the following responses
from `https://opencircuitdesign.com/chipalooza/` on 2026-11-13.

| Page | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |
|---|---|---:|---|---|
| `rules-4.html` | 200 | 13 704 | `120db18a` | Mon, 09 Nov 2026 18:49:58 |
| `challenge-4.html` | 200 | 4 770 | `3153de5b` | Mon, 09 Nov 2026 18:12:56 |
| `get-involved.html` | 200 | 4 245 | `6cc41a25` | Mon, 09 Nov 2026 18:14:16 |
| `index.html` | 200 | 8 055 | `241b6b7b` | Mon, 09 Nov 2026 19:10:01 |

The rules digest matched the full SHA-256 in §2.2.2. The server reported
launch day as the last modification. The published ceiling remained 1–3
dedicated pads. The landing page names the SkyWater Sky130 process through
Chip Foundry. Its 1.8 V digital and 3.3 V analog supplies describe the rails the harness offers. This design uses the 1.8 V
core supply throughout (§2.1). The padframe overvoltage decision remains
with the operator (§7 item 11(b), #836).

**Launch and tapeout.** The published landing page confirms the November 9,
2026 launch, settling the year discrepancy in the pre-launch stub (§7 item 7).
It lists up to 18 projects, proposals due November 23, 2026, and final
design review the week of February 22, 2027. The landing page and rules
give May 19, 2027 for tapeout. Counting 27 weeks from launch gives May 17,
two days earlier. The series index describes the foundry date as provisional.
The $1500 award is split equally between tapeout and publication of measurement
results, the work addressed by §5.

**Per-pad requirements.** `rules-4.html` asks for the I/O list.
`get-involved.html` also asks applicants to identify special requirements such as low resistance
to the pad. The original four-page check found this declaration missing and
filed #839. §2.2.3 and §7 item 14 record the resulting declarations for all
22 ports and the evidence available when those declarations were written.
Subsequent simulations swept series resistance at the reference pads
(§7 item 11(a)(iii), #841) and at the sampling inputs (§4, Sample rate,
#847). The reference campaign leaves the shared bus capacitance and loading
from other projects untested, which still bears on the pad decision in #836.

**Submission and term changes.** The landing page and `get-involved.html`
direct applicants to email the proposal to `chipalooza@opencircuitdesign.com`.
The latter page asks for an interest survey even if the proposal is still
in preparation. It also directs applicants to the Chipalooza channel on fossi-chat.org, where
changes to the terms are announced first. The digests above cover only the
HTML received on November 13. Checking for later announcements requires
reading the forum.

### 2.2.5 Fourth reconciliation pass (2026-12-03): the two unfetched pages, and the `rules-4.html` passages the earlier passes did not grade

Issue #121 acceptance criterion 4, fourth pass. Between them the three
earlier passes fetched four pages: `rules-4.html` (§2.2.1, §2.2.2),
`get-involved.html` (§2.2.3), and with `challenge-4.html` and the series
index, the four-page table in §2.2.4. Two more pages are one link away from
those four and no pass fetched either. `challenge-4.html` links a schedule
page from its "Timeline" card, described there as the "Milestone schedule
from proposals through design reviews and Chip Foundry tapeout", and the
series index closes its own schedule table with "See each challenge's own
page above for its full milestone-by-milestone schedule." The series index
also links the FAQ from its site navigation. All six pages were fetched on
2026-12-03 from `https://opencircuitdesign.com/chipalooza/`. They are
third-party and mutable; the figures below are what they said on that date,
not a pinned record.

| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |
|---|---|---|---:|---|---|
| `rules-4.html` | §2.2.1 | 200 | 13 704 | `120db18a` | Mon, 09 Nov 2026 18:49:58 |
| `challenge-4.html` | §2.2.4 | 200 | 4 770 | `3153de5b` | Mon, 09 Nov 2026 18:12:56 |
| `get-involved.html` | §2.2.3 | 200 | 4 245 | `6cc41a25` | Mon, 09 Nov 2026 18:14:16 |
| `index.html` | §2.2.4 | 200 | 8 055 | `241b6b7b` | Mon, 09 Nov 2026 19:10:01 |
| `schedule-4.html` | `challenge-4.html`, "Timeline" card | 200 | 3 066 | `ca642f9a` | Mon, 09 Nov 2026 18:50:02 |
| `faq.html` | `index.html`, site navigation | 200 | 15 787 | `296a19f4` | Sun, 23 Aug 2026 22:09:26 |

**The four earlier pages are unchanged.** Each matches §2.2.4's table in
bytes, digest prefix and `Last-Modified`, and `rules-4.html`'s full digest is
still the one §2.2.2 pinned. Every §2.2.1 to §2.2.4 row stands, including the
published 1–3 dedicated-pin ceiling. For the two new pages, so that the next
pass can compare byte-exactly: `schedule-4.html` sha256
`ca642f9a698f6b4a535f771e9c13857ce632679d35abc59924ffef06c4d2467d`
(3 066 bytes) and `faq.html` sha256
`296a19f413facc69c431c91b03fcc48dd86bc152a06c686b68782c3258458a84`
(15 787 bytes).

**The schedule page dates the work between the review gates.** Its four
review weeks are the ones §2.2.1's Schedule row and §2.2.2's last row already
carry. What it adds is the window that each gate closes:

| Dates | Milestone, as published |
|---|---|
| Nov 9, 2026 | Challenge launches |
| Nov 9–23, 2026 | Write proposals |
| Nov 23, 2026 | Proposals due |
| Week of Nov 23, 2026 | Proposal review |
| Nov 23–Dec 28, 2026 | Schematic design & pre-layout verification |
| Week of Dec 28, 2026 | Schematic design review |
| Dec 28, 2026–Feb 1, 2027 | Layout & post-layout verification |
| Week of Feb 1, 2027 | Layout design review; slot assignments |
| Feb 1–22, 2027 | Slot integration |
| Week of Feb 22, 2027 | Final design review |
| Feb 22–May 19, 2027 | Chip top-level integration |
| May 19, 2027 | Chip Foundry tapeout |

- **Tapeout date.** "The May 19, 2027 tapeout date is taken from the shuttle
  schedule published on the Chip Foundry website, which may still change."
  This is the second page to attribute the date to the foundry, which is the
  two-day gap §2.2.4 recorded: 27 weeks from November 9 end on May 17.
- **Post-tapeout.** "Post-tapeout milestones (return from manufacture,
  packaging, shipping, and testing dates) will be added once set." No testing
  date is published. §5 stays a plan for a packaged part, without a date.
- **The proposal deadline has passed.** §2.2.2's last row recorded November
  23 as ten days away. On the date of this pass it was ten days past. This
  repository records no submission either way, and that row stands: whether
  and under whose name to submit is an operator decision.
- **Where this design stands on 2026-12-03**, inside the "Schematic design &
  pre-layout verification" window and 25 days before the schematic design
  review's week: §4's "Post-layout PVT simulation, full ADC" is UNMET and
  "DRC/LVS-clean GDS, full ADC" is PARTIAL. The page places "Layout &
  post-layout verification" in the window that opens December 28. That is a
  date set against verdicts §4 already carries, not a new verdict.

**The FAQ is the series FAQ, not a Challenge #4 page, and where it differs
from `rules-4.html` the rules page governs.** It says its answers are "drawn
from designer questions on the forum". Its server `Last-Modified` is August
23, 2026, before the Challenge #4 launch; its own navigation links "Challenge
#2" and no other challenge; and many of its answers are given for the IHP
run. It says of pin allocation that it "may vary from challenge to
challenge". It also names where challenge-specific definitions appear: "When
there are updates to the project wrapper definition for a challenge, you will
find them in the 'Rules and Regulations' page of the corresponding
challenge." That is the page §2.2.1, §2.2.2 and §2.2.4 re-fetched. The table groups ten FAQ answers into eight rows.

| What the FAQ says | What it bears on here | Status for Challenge #4 |
|---|---|---|
| "It is very important that your proposal declare how many pads are needed, and if any of the pads must be low resistance and cannot be shared. If too many projects demand exclusive access to pads, some last-minute arbitration is going to happen." The clock-input answer asks designers to list the I/O pins and identify which can be multiplexed. | §2.2 counts three dedicated pads (`VINP`, `VINN`, `VCM`), or five if `VREFP` and `VREFN` also need dedicated pads. §2.2.3 calls for low source impedance on the input and reference pairs. | **Sharing decision open (#836).** The organiser needs to know which pads require exclusive use and which can be shared. Setting numeric resistance limits for the two pairs is the proposal’s own design work (§7 item 14). |
| "This depends on the challenge; For IHP I have budgeted for a 7.5mm² chip area. … a reasonable estimate for project slot size on that would be 520µm × 250µm. If I scale that chip size up to 10mm², the slot size would be around 750µm × 340µm … I will have to see the set of proposals before I make a final decision on that." | These are the only slot-area figures on any of the six pages, and they are IHP estimates. Challenge #4's slot size is still TBD (§2.2.1). For scale only: the composed extent in §4's Area row, 290.500 µm × 386.200 µm, would not fit 520 µm × 250 µm in either orientation, because its shorter side, 290.5 µm, exceeds 250 µm, and would fit 750 µm × 340 µm only rotated | **Not graded.** Neither estimate is a Challenge #4 constraint. Recorded because the slot's aspect ratio, not only its area, is among the TBDs §2.2.1 lists |
| `rules-4.html` lists "A bandgap-referenced bias voltage (see voltage reference specification)" with no link. Of the six pages only the FAQ carries that specification: "Voltage reference: two scales (low scale 0.3V to 2.4V in steps of 0.3V, high scale 0.4V to 3.2V in steps of 0.4V)", prefaced by "I may elect to change the design of either the voltage or current reference", and followed by "You may want to make your circuit block optionally self-biasing based on a configuration input." | §2.2's reference row and §7 items 5 and 11(a)(ii). What the FAQ specifies is one positive voltage, which is how §2.2.1 read the resource list. Its self-biasing suggestion points the way item 11(a)(ii) names, a design change this repository has not made. §5 specifies 0 V for the negative reference on the bench. Across the eight simulation campaigns, the nominal source settings are the corner supply for the positive reference and 0 V for the negative reference ([`sim/full-conversion-transient/gen_full_conversion_tb.py`](../../sim/full-conversion-transient/gen_full_conversion_tb.py), [`sim/reference-drive-budget/run_reference_drive_budget.py`](../../sim/reference-drive-budget/run_reference_drive_budget.py), [`sim/cdac-array-transfer/run_transfer.py`](../../sim/cdac-array-transfer/run_transfer.py), which states its two levels in its own words, and the bit-trial, handoff, hold-kick, top-plate and supply-impedance runners). In #841 the sources set `VREFP_DRV` and `VREFN_DRV`. Each ADC pad voltage depends on the drop across its series resistance (`r_ref`). | **Informational.** Whether the harness's one bias voltage could serve as `VREFP`, with `VREFN` at the ground return, and what that would do to the 5-of-3 pad count, is a design and operator decision (#836) not made here. §2.2's counts and both items stand as written |
| "This is more refined now and is settling to an architecture with 24 bits of digital control (multiplexed between projects) and 12 bits of digital status (also multiplexed between projects)." | §2.2's 2 of ≤24 inputs and 11 of ≤12 outputs | **Consistent** with `rules-4.html` and §2.2.1 |
| "There will be a dedicated power-on signal for every slot driving the power pFET switch." Another answer gives that switch's resistance for the IHP test tapeout as "nominally 1.4 ohms" | `rules-4.html` lists supply voltages for Challenge #4 and names no switch. §7 item 9's campaign models a bond path per supply terminal (§2.2.3's supply-terminal evidence) | **Not graded on 2026-12-03.** The switch and its figure belong to the IHP run. Annotated 2026-12-04: the *switched slot* belongs to both harnesses Challenge #4's is developed from (§2.2.6); only the figure is the IHP run's |
| The shared-line switches on the earlier Sky130 test chips "had a nominal resistance of 220 ohms", to be brought "down to 50 ohms for the IHP tapeout" | §2.2.1's shared-analog-line row and §7 item 11(a)(iii), which quote `rules-4.html`'s "less than 5 ohms" | **Superseded for this challenge** by the rules page's later, challenge-specific figure. Recorded so the two are not confused |
| Testing: "The plan is to have packaged chips assembled onto daughterboards and mailed to the designers along with a test board." | §5 | **Not graded.** The plan is stated for the IHP run |
| Metal use ("Try to keep the block to as few metal layers as you can") and fill ("Large areas of fill block are problematic, so avoid them if possible.") | The layout flows. `rules-4.html` states no metal-stack or fill requirement for Challenge #4 | **Not graded.** The answer is given for the IHP process |

**`rules-4.html` passages that none of the earlier passes quoted.** §2.2.1
graded the resource list and the review dates, §2.2.2 the proposal-content,
repository and AI clauses, and §7 item 11 the pad routes. Ten passages on the
same page appear in none of them. Each is graded here against the tree:

| `rules-4.html` text, as published | Where this repository stands | Verdict |
|---|---|---|
| "The design will need to meet the given specification in post-layout verification." | §4's two sign-off-bar rows: "Post-layout PVT simulation, full ADC" is UNMET and "DRC/LVS-clean GDS, full ADC" is PARTIAL | **UNMET**, as §4 records. This is the sentence acceptance criterion 3 of issue #121 turns on |
| "Slot assignments will be made when the harness chip final design is ready, directly after the layout design review at the latest. The layout design review is for the standalone circuit block, with the final design review for checking the integration of the circuit block into the slot." | The standalone block is the cell `layout/sar-adc-top/` composes, whose extent §4's Area row states and whose LVS device match is UNMET under #103. The slot-integration form has not been started: no wrapper cell exists under [`layout/`](../../layout/), and `challenge-4.html` still lists the wrapper template as forthcoming (§2.2.4) | Standalone form **PARTIAL**; slot-integration form **NOT STARTED**, waiting on the template and on #103 |
| "Designs not ready for tapeout by the final design review may not make it to Chip Foundry tapeout." | Readiness is what the two rows above measure. The final design review is the week of February 22, 2027 | **Exposure noted.** A date, not a verdict, and nothing this document can resolve |
| "The design should not expand to fill the slot simply because the area is available. Extra slot area may be used for artwork provided that density rules are met." | No slot size is published, so there is nothing to expand to. The extent in §4's Area row is the assembly's own bounding box | **No action possible** until the harness repository publishes a slot size |
| "If more than one project shares a slot, each project should still be an independent repository, and only one of them should contain the slot layout" | Applies only to a shared slot. §7 item 11(a)(iv) records why sharing does not relieve this design's pad overrun | **Not applicable as filed.** That item is unchanged |
| "All source files needed to generate all views of the design must be available in the repository. It must be possible for anyone using the design to modify the design as needed for their purposes, using open source EDA tools." | Schematic and netlist: [`design/sar_adc_top.sch`](../../design/sar_adc_top.sch) and [`design/sar_adc_top.spice`](../../design/sar_adc_top.spice), the second regenerated from the schematic hierarchy by [`design/regen_netlist.sh`](../../design/regen_netlist.sh). Layout: composed by [`layout/sar-adc-top/bin/build_layout.py`](../../layout/sar-adc-top/bin/build_layout.py), with its compare reference derived by [`layout/sar-adc-top/bin/generate-lvs-reference.py`](../../layout/sar-adc-top/bin/generate-lvs-reference.py). Simulation: the decks under [`sim/`](../../sim/), entered through [`sim/README.md`](../../sim/README.md) | **MET for the views that exist.** The slot-integration view is the NOT STARTED row above |
| "The full behavioral description of the circuit must be documented, with documentation available in the repository." | §3 of this document, which is in the repository | **MET** by §3's location. §2.2.2 graded the same section as the proposal's functional description |
| "The designer is responsible for wiring up the IP block inside the wrapper cell." | Not started. It needs the wrapper template | **NOT STARTED**, as §2.2.1's Layout forms row says |
| "The design environment and workflow are up to the participant, but the template mentioned above has instructions for using the IIC-OSIC-TOOLS workflow, which is encouraged for participants who don't already have an established analog workflow." | This repository's workflow is §8's | **Optional; not adopted.** Not graded |
| "Designers may work as individuals or as a team. It is preferable to keep teams to three people or fewer, but not a requirement." | Who submits is the operator decision §2.2.2's last row names | **N/A here — operator action** |

**What this pass does not establish.** No §4 verdict moves and no spec row is
relaxed. Nothing on either new page changes a §2.2.1 to §2.2.4 figure: the
resource list, the 1–3 dedicated-pin ceiling and the review weeks are stated
on `rules-4.html` as before, and the schedule page repeats the review weeks.
The FAQ's slot-area figures are not a Challenge #4 slot size, and its
reference figures are the IHP run's. `challenge-4.html` says the harness
repository, slot sizes and I/O configuration "will be posted here when
available", and gives no date. The schedule page places slot assignments in
the week of February 1, 2027, and `rules-4.html` says they fall "directly
after the layout design review at the latest".

**Update (2026-12-16, §2.2.8): the review weeks in the milestone table above
have moved.** The table is the 2026-12-03 reading and is left as written.
The schedule page now carries a note headed "Schedule change (December 15,
2026)": the schematic design review is the week of January 4, 2027, the
layout design review and slot assignments the week of February 8, 2027, and
the final design review the week of March 8, 2027. The tapeout date did not
move. The current table is §2.2.8's.

### 2.2.6 Fifth reconciliation pass (2026-12-04): the harness organisation the Challenge #4 page points to

Issue #121 acceptance criterion 4, fifth pass. `challenge-4.html` has said
since launch how Challenge #4's harness relates to the earlier ones:

> "Unlike Challenge #1, which used the Efabless Caravel harness, Challenge #4
> will use a Sky130 version of the Chipalooza harness chip developed for
> Challenges #2 and #3, with dedicated, user-selectable pads for each slot.
> The harness repository, slot sizes, and I/O configuration will be posted
> here when available. In the meantime, see the Challenge #2 chip for how the
> harness is organized."

§2.2.5 quoted the middle sentence and recorded that the page gives no date.
The last sentence is the page's own interim answer to that gap, and no pass
followed it: before this section neither `challenge-2.html` nor either
harness repository appears in this document. This pass does. All six earlier
pages were re-fetched on 2026-12-04 and match §2.2.5's table in bytes, digest
prefix and `Last-Modified`, so every §2.2.1 to §2.2.5 figure stands and there
is no new slot-budget delta. Five more challenge pages are one link away from
them, and `challenge-2.html` in turn links `rules-2.html`, which the preamble
has named since authoring. All six were fetched the same day from
`https://opencircuitdesign.com/chipalooza/`:

| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |
|---|---|---:|---:|---|---|
| `challenge-2.html` | `challenge-4.html`, `get-involved.html`, `index.html`, `faq.html` | 200 | 4 698 | `5d3dcfcd` | Mon, 09 Nov 2026 18:11:30 |
| `challenge-1.html` | `rules-4.html`, `challenge-4.html`, `get-involved.html`, `index.html` | 200 | 10 276 | `446b6f10` | Mon, 09 Nov 2026 18:13:28 |
| `challenge-3.html` | `index.html` | 200 | 3 648 | `ef4cd69a` | Mon, 09 Nov 2026 19:03:06 |
| `challenge-5.html` | `index.html` | 200 | 1 437 | `d4cdf585` | Mon, 09 Nov 2026 18:14:22 |
| `challenge-6.html` | `index.html` | 200 | 1 439 | `f42c2eba` | Mon, 09 Nov 2026 18:14:22 |
| `rules-2.html` | `challenge-2.html` | 200 | 9 276 | `045fedd5` | Sun, 23 Aug 2026 21:44:38 |

Full digests, so that the next pass can compare byte-exactly: `challenge-2.html` sha256 `5d3dcfcd59469b1e7d30654367887b74d4a7c5c625890370e9014ae14f8515b6` (4 698 bytes), `challenge-1.html` sha256 `446b6f101a70a64caba7f4381dbf97fcc2c996424a2b27e07d677d3937c6f3a5` (10 276 bytes), `challenge-3.html` sha256 `ef4cd69a67b4aec07ee2522edb6075a8ee4c431976c3a4d3675fbe69cf2d72b9` (3 648 bytes), `challenge-5.html` sha256 `d4cdf5858b5fc8e12734dbe083d743a5cfd3086b4f624d5b3f3da4aadff43499` (1 437 bytes), `challenge-6.html` sha256 `f42c2eba7ea5d1c0a95acff25d000028a4306323d9212562328397c851410b73` (1 439 bytes) and `rules-2.html` sha256 `045fedd5999347318e93079132c4aac7f2fb0a496e5fa22bfab479cfdf89ca98` (9 276 bytes).

**`challenge-2.html` is where the landing page sends the reader.** It records
the predecessor as taped out to IHP on November 9, 2026, with "18 analog IP
blocks" out of "38 proposals received" having "made it through schematic,
layout, and final design review and onto the harness chip", and it describes
the harness in one sentence: "The harness chip provides each project with its
own power-switched slot, dedicated pads (of any type the designer chooses,
including custom pads), shared analog buses, programmable bias currents and
voltages, and digital control and readback through an SPI interface. The
entire chip is open source." Its table gives the IHP design name `MPC9639`, a
die of "2.18mm × 3.28mm (without seal ring)", a padframe of "80 pads,
packaged in a 64-pin QFN", 18 user projects and the harness repository
[`sg13cmos5l_ocd_chipalooza`](https://github.com/RTimothyEdwards/sg13cmos5l_ocd_chipalooza)
on branch `tapeout_nov_2026`. `rules-2.html` calls that repository "fully
documented, describing the SPI interface, the allocation of resources to each
project, the chip pinout, and other information". `challenge-3.html` names
the second of the two harnesses,
[`gf180mcu_ocd_chipalooza`](https://github.com/RTimothyEdwards/gf180mcu_ocd_chipalooza),
"ported from the Challenge #2 IHP harness", and says Challenge #3 "follows
the same structure as Challenge #2, with process-specific differences in the
resource list, pin budget, and voltage rails".

Of the other three pages, `challenge-5.html` and `challenge-6.html` are stubs
for rounds on other processes, GF180MCU ("Expected launch: January 4, 2027
(estimate)") and IHP ("Expected launch: June 21, 2027 (estimate)").
`challenge-1.html` indexes the Sky130 IP of the 2024 Efabless challenge, which
`rules-4.html` says participants "are welcome to use existing IP as a
starting point". It was fetched for the table only. None of the design
repositories it links was opened and nothing from the page is used here;
§2.2.2's first row records why.

**What was read in the two harness repositories, and what was not.** A slot
wrapper is the cell a project is placed in, so its ports are what a slot is
given. The files read are these wrappers, each a header comment and a port
list with an empty body; each repository's top-level `README`, and the header
comment and pad-type lines of its `config.txt`; and, in the GF180MCU
repository, `porting.txt`, which records that port as a transfer of the
Challenge #2 files by string substitution. The harness is the organiser's
test structure, not a design of this block, and nothing below the slot
interface was read: neither frame schematic, neither layout, and no
user-project submodule. Nothing below cites a participant's design. A branch
is mutable, as the pages are, so the files are pinned to the commits read:
`tapeout_nov_2026` at `2ef5a86964b4` (2026-11-16) in the first repository
and `main` at `76eea2f5be3c` (2026-12-04) in the second. Where a sentence
below is attributed to `README` without naming a repository, it is in both.

| Repository | File | Bytes | SHA-256 |
|---|---|---:|---|
| Challenge #2 | `README` | 22 353 | `6defdeea0d1df128db991b1b07619990a6a68cfe05b01d264848c2319a196572` |
| Challenge #2 | `config.txt` | 8 292 | `0883405d8280d166941e022b3dac6bdde8d18cbf7c932e8cbc58253920b19413` |
| Challenge #2 | `verilog/rtl/slot1_wrapper.v` | 3 920 | `813c5868f958a91c117a061ba840a21fdac4a6ba88db2c39accdfe4fe3d232ac` |
| Challenge #2 | `verilog/rtl/slot4_wrapper.v` | 3 920 | `3f4676e832166861abb7d706b318e182de587cd1a7996700b06e0a854953734c` |
| Challenge #2 | `verilog/rtl/slot5_wrapper.v` | 3 979 | `ee3fb337fa31ce090a78941063c7963a7464222fe46e39c2db77f09aa67d2557` |
| GF180MCU | `README` | 19 936 | `d0a45557306bd6669b31d57e3d66d7b2fb2501207407962acbd4692777772e93` |
| GF180MCU | `config.txt` | 7 403 | `9d4924acb99bbf9f54c8d31e8ecb5243e341c087314cbbe4c9262bcf2d2536ea` |
| GF180MCU | `verilog/rtl/slot5_wrapper.v` | 3 861 | `a4bcd9127ca83c19bcd29d37a56bfb6c41eae735bb9b8d7cfb1349d600705722` |
| GF180MCU | `porting.txt` | 2 933 | `cf60f31e16e7fbb8abfbce46e8129762d51232b5ba64356d0af17adbd11c656e` |

**How a slot is organised.** The three Challenge #2 wrappers read are for a
one-pin, a two-pin and a three-pin slot. Their port lists differ only in the
width of the dedicated-pad port and in one or two secondary ESD-protected
pins beside it. The GF180MCU wrapper differs from the Challenge #2 wrapper of
the same slot in three things: the rails, named `vdd_5v0` and `vdd_3v3` where
Challenge #2 has `vdd_3v3` and `vdd_1v2`; the width of the dedicated-pad
port, two pads where Challenge #2's slot 5 has three; and the absence of the
secondary ESD-protected pins. Everything else is the same in both, slot to
slot:

- two gated supply inputs and two named return ports. The Challenge #2
  wrapper declares `vdd_3v3`, `vss_3v3`, `vdd_1v2` and `vss_1v2`. Physical
  routing of the returns cannot be inferred from the port list alone.
- `enable`, "project enable"; `clk`, "shared external clock"; and `reset`,
  "digital reset";
- `dig_in`, a "24 digital bit shared bus" in, and `dig_out`, a "12 digital bit
  shared bus" out;
- the dedicated pads themselves, `sN_an` for slot N, of which the wrapper
  says "a dedicated pad runs straight to the bond pad with nothing in
  between";
- `vbias`, "shared voltage bias"; `ibias0` and `ibias1`, "shared current
  bias"; and `analog_bus0` to `analog_bus3`.

**What that bears on here.** Each fact is graded against the tree under the
same rule as the rest of this document: nothing is marked met that is not,
and no row of §4 is moved by this table.

| What the two harnesses show | Where this design stands | Status for this block |
|---|---|---|
| **A slot has one, two or three dedicated pins, and the count is the padframe's to fix.** The wrapper header, in both repositories: "The number of dedicated analog pins is fixed per slot by the padframe and is taken from config.txt (the sN_an[] entries)". Challenge #2's committed configuration lists 36 dedicated pins over its 18 slots, four slots with three, ten with two and four with one; the GF180MCU configuration also lists 36, with two slots at three, fourteen at two and two at one | §2.2 puts `VINP`, `VINN` and `VCM` on all three dedicated pads, and `rules-4.html` says slots "may have from one to three dedicated pins". A three-pin slot meets this pad budget only if neither reference uses a dedicated pad. If both `VREFP` and `VREFN` need dedicated pads, the total is five | **Slot assignment and reference routing are open (§7 item 11(a), #836).** Even with both references supplied another way, the three signals need a three-pin slot. `rules-4.html` makes slot assignments "directly after the layout design review at the latest" |
| **A pad's type is a configuration entry. A slot's pin count is not.** `README`: dedicated pads "can be any pad (from the same foundry I/O set)", and "only the user project dedicated pads can be reassigned", while "the power pads, SPI pins, and the shared analog and digital pins are fixed". The per-slot pin index it documents runs from 0 to 2. `config.txt` warns that pad-type "changes modify a number of cell views, including the project wrapper and its pinout, the padframe and its pinout, and the harness chip core and its pinout" | §7 item 11(a): the block needs a fourth and fifth dedicated pad for `VREFP`/`VREFN` unless the harness supplies a differential reference, and route (i) there calls an approved exception free of technical cost | **Route (i) is annotated, not replaced.** In neither harness is an extra pin per slot something the configuration expresses, and `rules-4.html` names the same mechanism for Challenge #4 ("The pad type will be noted in the harness chip's configuration file and used to build the padframe"). What an exception would cost the organisers is now on record for #836 |
| **The predecessor wrappers expose one gated supply and one named return port per rail.** `challenge-2.html`: "each project with its own power-switched slot". `README`: the frame contains "the project slot power switches". The wrappers take each rail as "gated power (NaN when gated off)" | This block's two domains run at one voltage (§2.1), on four terminals whose star point DR-010 and DR-012 place off-die and whose feeds §5 step 1 keeps separate. `rules-4.html` lists that voltage once, as the 1.8 V digital rail | **Open question, added to §7 item 9.** Sky130 supply and return routing is unpublished. If one 1.8 V feed serves both domains, current flows from the board through the package bond and on-die frame switch before it splits to `VDD` and `VPWR`. Both domains see the switch drop from their combined current. The existing campaign omits that shared switch impedance |
| **Each slot receives one clock, one reset, one enable and two shared digital buses.** Wrapper ports: `clk`, "shared external clock"; `reset`, "digital reset"; `enable`, "project enable"; `dig_in`, "24 digital bit shared bus"; `dig_out`, "12 digital bit shared bus" | §2.2 counts `CLK` and `RST_B` as 2 of ≤24 control inputs and `DOUT9..DOUT0` with `BUSY` as 11 of ≤12 outputs | **Count unchanged.** The shared clock's frequency, the reset's polarity (this block's `RST_B` is active-low and asynchronous) and how the buses reach one project are not published for Challenge #4 |
| **A slot has no SPI port.** The SPI is in the frame: `README` places the "housekeeping" SPI, its registers and sequencer there, and `challenge-2.html` describes "digital control and readback through an SPI interface" as the harness's own | §2.2: "There is **no on-chip SPI interface** in this design", with an interface-adapter sub-block only if the SPI has to reach this block's own ports | **Informational.** Neither harness brings a slot an SPI, so the case §2.2's conditional guards against did not arise in either. For Challenge #4 itself §2.2.1's row stands: unconfirmed either way |
| **One voltage bias, two current biases and four analog bus lines reach a slot, all shared.** Wrapper ports: `vbias`, "shared voltage bias"; `ibias0` and `ibias1`, "shared current bias"; `analog_bus0` to `analog_bus3` | §2.2.1 read `rules-4.html`'s resource list the same way, as one bias voltage, up to two current sources and four shared lines, and §2.2 leaves the shared lines unspent | **Consistent.** A slot has one voltage-bias line in both harnesses, so a two-line reference is not a slot resource in either; §2.2's reference open item stands |
| **The IHP wrapper exposes a direct dedicated-pad connection and separate ESD ports.** Slot 5 declares the direct `s5_an` bus alongside the secondary ESD-protected `s5_an_0_esd` and `s5_an_1_esd` ports. [IHP slot 5 wrapper, lines 62–77](https://github.com/RTimothyEdwards/sg13cmos5l_ocd_chipalooza/blob/2ef5a86964b4f93a5b1e2c9bb8a46edc425cc227/verilog/rtl/slot5_wrapper.v#L62-L77) | The rules require 1.8 V designs interfacing to the padframe to "ensure overvoltage protection on their inputs and outputs". [Challenge #4 rules](https://opencircuitdesign.com/chipalooza/rules-4.html) | **UNMET (§7 item 11(b)).** Verification must show how each selected Sky130 pad connects through the wrapper and that every pad-facing 1.8 V input and output stays within its device voltage limits under the specified test conditions. Protection ownership between the ADC block and wrapper remains an operator decision. [#836](https://github.com/2AMLogic/sky130-sar-adc/issues/836) |
| **The slot layout is one GDS per project, placed before the chip's fill.** `README`: "The GDS views of the slot wrappers are what each user will use to contain the user project"; the assembly step looks for the `slot_<N>.gds` file in each project repository, and fill is generated after the projects are placed. The wrapper is one file per slot, "so that a slot can be changed independently" | §2.2.5: the slot-integration form is NOT STARTED, waiting on the template and on #103 | **Informational.** NOT STARTED stands. Because the wrapper is per slot and the pin count differs by slot, this work also waits on the slot assignment |
| **LVS is the project designer's own.** `README`, in both, lists a "Final LVS" step for the chip and says the process "is highly dependent on what exists in the user project area". Challenge #2's `README` then records: "Note that LVS is never run on the populated chip." "LVS is run independently by the user project designers" | §4: "DRC/LVS-clean GDS, full ADC" is PARTIAL; the device-level match is §7 item 1, under #103 | **Unchanged UNMET.** In the chip that taped out, no integration-time LVS stood in for the block's own |
| **The padframe has more pads than the package has pins.** `challenge-2.html`: "80 pads, packaged in a 64-pin QFN". `README`: "Every specified pad *must* have a wirebond pad, or else the wirebond diagram becomes invalid." | §5 is written against the block's 22 ports and says nothing about the package | **Exposure noted for §5.** A padframe pad is not by itself a package pin. Challenge #4's package and pinout are unpublished |

**What this pass does not establish.** No §4 verdict moves and no spec row is
relaxed. The two predecessors document their own slot interfaces. The organiser
created the public Sky130A harness repository on 2026-11-17. On 2026-12-04
its complete recursive tree at `4089290` contained only `LICENSE`. The
Sky130 slot wrapper, pad map and supply wiring are still unavailable there.
[Sky130A harness repository](https://github.com/RTimothyEdwards/sky130_ocd_chipalooza) ·
[Tree at the checked commit](https://github.com/RTimothyEdwards/sky130_ocd_chipalooza/tree/408929052ca2a69addefa0e795eee78bad2e0dad)

The rules page and the built chip need not agree:
`rules-2.html` offered "0 to 4 dedicated analog pads, depending on the
project slot" and said projects "will necessarily share analog pins through
analog multiplexers", while the chip that challenge taped out gives each slot
one to three dedicated pins. The predecessor is therefore evidence for
Challenge #4's mechanism and not for its budget, which is `rules-4.html`'s
alone.

One exposure is recorded and not resolved. `rules-4.html` says that if more
designs complete than fit, "then designs will be ranked and some designs may
not make it to tapeout". `rules-2.html` said designs that did not fit "may be
delayed to the second IHP challenge"; `rules-4.html` names no later round,
and the series index lists the later rounds for GF180MCU and IHP only.
Challenge #2's 18 of 38 is one outcome, not a forecast.

§2.2.5's finding that of the pages fetched only the FAQ carries a "voltage
reference specification" still holds: none of the six pages above carries
one.

### 2.2.7 Sixth reconciliation pass (2026-12-06): five pages republished after the proposal period closed

Issue #121 acceptance criterion 4, sixth pass. The fifth pass re-fetched the
twelve pages on 2026-12-04 and found each unchanged. All twelve were fetched
again on 2026-12-06 from `https://opencircuitdesign.com/chipalooza/`, and one
page more: `challenge-4.html` now links a Design Status page from its third
card. The server's `Last-Modified` for five of the twelve reads 2026-12-05,
so they were republished between the two passes. `rules-4.html` is not one of
them. They are third-party and mutable; the figures below are what they said
on 2026-12-06, not a pinned record.

| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |
|---|---|---|---:|---|---|
| `rules-4.html` | §2.2.1 | 200 | 13 704 | `120db18a` | Mon, 09 Nov 2026 18:49:58 |
| `challenge-4.html` | §2.2.4 | 200 | 4 826 | `fefa820a` | Sat, 05 Dec 2026 19:59:40 |
| `get-involved.html` | §2.2.3 | 200 | 4 147 | `13bef146` | Sat, 05 Dec 2026 19:59:13 |
| `index.html` | §2.2.4 | 200 | 8 194 | `89bc92d3` | Sat, 05 Dec 2026 19:59:13 |
| `schedule-4.html` | `challenge-4.html`, "Timeline" card | 200 | 3 118 | `2bb42584` | Sat, 05 Dec 2026 19:59:13 |
| `faq.html` | `index.html`, site navigation | 200 | 15 787 | `296a19f4` | Sun, 23 Aug 2026 22:09:26 |
| `challenge-2.html` | `challenge-4.html`, `get-involved.html`, `index.html`, `faq.html` | 200 | 4 698 | `5d3dcfcd` | Mon, 09 Nov 2026 18:11:30 |
| `challenge-1.html` | `rules-4.html`, `challenge-4.html`, `index.html` | 200 | 10 276 | `446b6f10` | Mon, 09 Nov 2026 18:13:28 |
| `challenge-3.html` | `index.html` | 200 | 3 551 | `a8f59f5b` | Sat, 05 Dec 2026 19:59:13 |
| `challenge-5.html` | `index.html` | 200 | 1 437 | `d4cdf585` | Mon, 09 Nov 2026 18:14:22 |
| `challenge-6.html` | `index.html` | 200 | 1 439 | `f42c2eba` | Mon, 09 Nov 2026 18:14:22 |
| `rules-2.html` | `challenge-2.html` | 200 | 9 276 | `045fedd5` | Sun, 23 Aug 2026 21:44:38 |
| `leaderboard-4.html` | `challenge-4.html`, "Design Status" card | 200 | 11 455 | `bdac9e2a` | Sat, 05 Dec 2026 20:14:53 |

**Seven pages are unchanged**, each in bytes, in digest and in
`Last-Modified`: `rules-4.html`, `faq.html`, `challenge-2.html`,
`challenge-1.html`, `challenge-5.html`, `challenge-6.html` and `rules-2.html`.
Their full digests are still the ones §2.2.2, §2.2.5 and §2.2.6 pinned. The
governing page is among them, so every §2.2.1 to §2.2.3 figure stands: the
resource list, the 1–3 dedicated-pin ceiling, the review weeks, and the
proposal-content, repository and AI clauses.

**Five pages changed**, each against the digest this document had recorded:

| Page | As recorded through 2026-12-04 | As fetched on 2026-12-06 |
|---|---|---|
| `challenge-4.html` | 4 770 bytes, `3153de5b`, Mon, 09 Nov 2026 18:12:56 | 4 826 bytes, `fefa820a`, Sat, 05 Dec 2026 19:59:40 |
| `get-involved.html` | 4 245 bytes, `6cc41a25`, Mon, 09 Nov 2026 18:14:16 | 4 147 bytes, `13bef146`, Sat, 05 Dec 2026 19:59:13 |
| `index.html` | 8 055 bytes, `241b6b7b`, Mon, 09 Nov 2026 19:10:01 | 8 194 bytes, `89bc92d3`, Sat, 05 Dec 2026 19:59:13 |
| `schedule-4.html` | 3 066 bytes, `ca642f9a`, Mon, 09 Nov 2026 18:50:02 | 3 118 bytes, `2bb42584`, Sat, 05 Dec 2026 19:59:13 |
| `challenge-3.html` | 3 648 bytes, `ef4cd69a`, Mon, 09 Nov 2026 19:03:06 | 3 551 bytes, `a8f59f5b`, Sat, 05 Dec 2026 19:59:13 |

Full digests of those five and of the new page, so that the next pass can
compare byte-exactly: `challenge-4.html` sha256
`fefa820aa37f6e420bb74b0c4c334937bb7e95cd50cdeecd2947fc495a19e3f5`
(4 826 bytes), `get-involved.html` sha256
`13bef146992a2484d492482d5312e7a017d8af82575cea53f0ca5f7f13c22a4b`
(4 147 bytes), `index.html` sha256
`89bc92d32d1c94e635f7e293328a644baf01dcbe8f6ced47bd92bda23272f6ca`
(8 194 bytes), `schedule-4.html` sha256
`2bb425847875eb85a5fb3cb076a817a01ed4e5db0da3c80396141dc35a168bce`
(3 118 bytes), `challenge-3.html` sha256
`a8f59f5be87af93ed7fa5e7b55e94700f77c921c7d195e87ad6bf7317e60c90e`
(3 551 bytes) and `leaderboard-4.html` sha256
`bdac9e2a3eb437dac118d5de4088c7f5ed8353f7586f1034528414c31f45f920`
(11 455 bytes).

**Every passage the earlier passes quoted from the five pages is still on
its page, word for word.** Each was searched in the new bytes with the markup
removed. On `challenge-4.html`: the harness paragraph §2.2.6 quotes in full,
and the "Timeline" card's "Milestone schedule from proposals through design
reviews and Chip Foundry tapeout". On `get-involved.html`: the two lines
§2.2.3 grades, "List of I/O, including test ports.  Note any special
requirements such as low resistance to the pad." and "A target specification
with all relevant characteristics (average, minimum, maximum values as
appropriate, and absolute limits)". On `schedule-4.html`: the twelve
milestones of §2.2.5's table, row for row. On `index.html`: "See each
challenge's own page above for its full milestone-by-milestone schedule." On
`challenge-3.html`: its two sentences on the second harness. What §2.2.4 to
§2.2.6 paraphrases without quoting was read again. With one exception, below,
it also holds: up to 18 projects, the 1.8 V digital and 3.3 V analog supplies,
the $1500 award split between tapeout and published measurement results,
tapeout on May 19, 2027, the interest survey, the fossi-chat.org channel, and
a foundry date that "may still change".

**What the pages say now that this document did not record.**

- **The proposal period is closed.** `challenge-4.html`: "The proposal
  period is closed." and "44 proposals have been accepted, and the designers
  are now working on schematic design and pre-layout verification, ahead of
  the schematic design review in the week of December 28, 2026." This is the
  one exception above. §2.2.4 recorded that the landing page and
  `get-involved.html` direct applicants to email a proposal; the landing
  page now gives that address only in its footer, for questions. §2.2.5
  recorded the deadline as passed and left submission as an operator
  decision. The organiser has since published the outcome of that period.
- **More proposals were accepted than there are slots.** `leaderboard-4.html`:
  "As noted in the rules, more proposals have been accepted than there are
  slots on the harness chip (up to 18, with some small designs sharing a
  slot), and slot assignments will be made at the layout design review in the
  week of February 1, 2027." That puts numbers on the exposure §2.2.6
  recorded without them: 44 accepted against up to 18 places. The page does
  not say how designs will be ranked. **Status for this block: exposure
  noted, as in §2.2.6, and not a verdict.**
- **The accepted list.** "These are the 44 proposals accepted for Challenge
  #4, listed alphabetically by designer." Every row carries the status
  "Schematic design", and the repository cell of every row reads
  "(repository link coming soon)". Six of the circuit types name an ADC. The
  list names designers and no repository, so whether this block's proposal
  is among the 44 cannot be read from it, and this repository records no
  submission either way, as on 2026-12-03.
- **Where this design stands on 2026-12-06.** Inside the "Schematic design &
  pre-layout verification" window, which closes December 28, and 22 days
  before the schematic design review's week. §4's "Post-layout PVT
  simulation, full ADC" is UNMET and "DRC/LVS-clean GDS, full ADC" is
  PARTIAL, as on 2026-12-03. The review weeks did not move.
- **The harness repositories.** Read with `git ls-remote` on 2026-12-06:
  `sky130_ocd_chipalooza` `main` at `408929052ca2`, the commit §2.2.6 read,
  and `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` at `2ef5a86964b4`, also
  the commit §2.2.6 read. `gf180mcu_ocd_chipalooza` `main` is at
  `64299a0d8c8c`, not the `76eea2f5be3c` §2.2.6 read; none of its files was
  re-read this pass. The Sky130 slot wrapper, pad map and supply wiring are
  therefore still unpublished, and §2.2.6's "What this pass does not
  establish" stands.
- **State of the other challenges**, now on `index.html`, `schedule-4.html`
  and `get-involved.html`: Challenge #2 "Taped out November 9, 2026, with 18
  analog IP blocks on the harness chip", Challenge #3 with a layout freeze on
  December 13 and tapeout on December 14, 2026, and Challenge #5 "launching
  January 4, 2027, with proposals due January 18, 2027". None of it bears on
  this block's figures. `index.html` also says of the series "two more
  rounds each for Sky130, GF180MCU, and IHP SG13CMOS5L", while its schedule
  table lists, after Challenge #4, a GF180MCU round and an IHP round and no
  Sky130 round. §2.2.6 stated its exposure of that table and is left as
  stated.
- **One inconsistency on the organiser's own site, recorded and not
  resolved.** `get-involved.html` still closes its proposal section with
  "Challenge #4, currently accepting proposals", and its callout says
  Challenge #4 "is in the design phase". `challenge-4.html` says the period
  is closed, and `challenge-3.html` says "The proposal periods for Challenge
  #3 and Challenge #4 (Sky130) are closed". The proposal-content list §2.2.3
  grades is unchanged.
- **Pages not fetched.** Six more are one link away, each a page of
  Challenge #2 or #3: `leaderboard-2.html`, `leaderboard-3.html`,
  `projects-2.html`, `rules-3.html`, `schedule-2.html` and `schedule-3.html`.
  A predecessor's rules are evidence for Challenge #4's mechanism and not for
  its budget, as §2.2.6 says of `rules-2.html`.

**What this pass does not establish.** No §4 verdict moves and no spec row
is relaxed. Nothing on the five pages changes a §2.2.1 to §2.2.3 figure. The
earlier passes pinned digests, not copies, so what the old pages said is
known here only through what this document quoted from them; the changes
above are therefore stated as what a page says now that this document did
not record. The Sky130 harness is still unpublished, and the pad decision of
§7 item 11 remains the operator's (#836).

### 2.2.8 Seventh reconciliation pass (2026-12-16): the rules page moves the three design reviews

Issue #121 acceptance criterion 4, seventh pass. §2.2.7's table of thirteen
pages was confirmed unchanged by each later re-check, the latest the one
item 24 records for 2026-12-14. All thirteen were fetched again on
2026-12-16 from `https://opencircuitdesign.com/chipalooza/`, twice, between
20:03Z and 20:04Z, with the same result each time. The server's
`Last-Modified` for eight of the thirteen reads 2026-12-16, so they were
republished after that re-check. `rules-4.html` is one of them. On every
fetch from 2026-11-13 to 2026-12-14 its bytes, digest and `Last-Modified`
were the launch-day ones, so this is the first change to it that any pass
has recorded, and the first to a figure this document takes from §2.2.1 to
§2.2.7. They are third-party and mutable; the figures below are what they
said on 2026-12-16, not a pinned record.

| Page | Reached from | HTTP | Bytes | SHA-256 prefix | Server `Last-Modified` (GMT) |
|---|---|---|---:|---:|---|
| `rules-4.html` | §2.2.1; `challenge-4.html`, `get-involved.html`, `leaderboard-4.html` | 200 | 13 701 | `92e04951` | Wed, 16 Dec 2026 02:26:14 |
| `challenge-4.html` | §2.2.4 | 200 | 4 818 | `1b214033` | Wed, 16 Dec 2026 02:26:14 |
| `get-involved.html` | §2.2.3 | 200 | 4 210 | `67caf18b` | Wed, 16 Dec 2026 02:26:14 |
| `index.html` | §2.2.4; site navigation, "Home" | 200 | 8 243 | `0636e0ff` | Wed, 16 Dec 2026 02:26:14 |
| `schedule-4.html` | `challenge-4.html`, "Timeline" card | 200 | 3 445 | `62275fc7` | Wed, 16 Dec 2026 02:26:14 |
| `faq.html` | `index.html`, `challenge-2.html`, `challenge-3.html` | 200 | 15 787 | `296a19f4` | Sun, 23 Aug 2026 22:09:26 |
| `challenge-2.html` | `challenge-4.html`, `get-involved.html`, `index.html`, `faq.html` | 200 | 4 698 | `5d3dcfcd` | Mon, 09 Nov 2026 18:11:30 |
| `challenge-1.html` | `rules-4.html`, `challenge-4.html`, `index.html` | 200 | 10 276 | `446b6f10` | Mon, 09 Nov 2026 18:13:28 |
| `challenge-3.html` | `get-involved.html`, `index.html` | 200 | 5 138 | `e02607cc` | Wed, 16 Dec 2026 02:26:14 |
| `challenge-5.html` | `index.html`, `challenge-3.html` | 200 | 1 547 | `a9ca222e` | Wed, 16 Dec 2026 02:26:14 |
| `challenge-6.html` | `index.html` | 200 | 1 439 | `f42c2eba` | Mon, 09 Nov 2026 18:14:22 |
| `rules-2.html` | `challenge-2.html` | 200 | 9 276 | `045fedd5` | Sun, 23 Aug 2026 21:44:38 |
| `leaderboard-4.html` | `challenge-4.html`, "44 Designs" card | 200 | 11 453 | `f743cd55` | Wed, 16 Dec 2026 02:26:14 |

**Five pages are unchanged**, each in bytes, in digest and in
`Last-Modified`: `faq.html`, `challenge-2.html`, `challenge-1.html`,
`challenge-6.html` and `rules-2.html`. Their full digests are still the ones
§2.2.5 and §2.2.6 pinned.

**Eight pages changed**, each against the digest this document had recorded:

| Page | As recorded through 2026-12-14 | As fetched on 2026-12-16 |
|---|---|---|
| `rules-4.html` | 13 704 bytes, `120db18a`, Mon, 09 Nov 2026 18:49:58 | 13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14 |
| `challenge-4.html` | 4 826 bytes, `fefa820a`, Sat, 05 Dec 2026 19:59:40 | 4 818 bytes, `1b214033`, Wed, 16 Dec 2026 02:26:14 |
| `get-involved.html` | 4 147 bytes, `13bef146`, Sat, 05 Dec 2026 19:59:13 | 4 210 bytes, `67caf18b`, Wed, 16 Dec 2026 02:26:14 |
| `index.html` | 8 194 bytes, `89bc92d3`, Sat, 05 Dec 2026 19:59:13 | 8 243 bytes, `0636e0ff`, Wed, 16 Dec 2026 02:26:14 |
| `schedule-4.html` | 3 118 bytes, `2bb42584`, Sat, 05 Dec 2026 19:59:13 | 3 445 bytes, `62275fc7`, Wed, 16 Dec 2026 02:26:14 |
| `challenge-3.html` | 3 551 bytes, `a8f59f5b`, Sat, 05 Dec 2026 19:59:13 | 5 138 bytes, `e02607cc`, Wed, 16 Dec 2026 02:26:14 |
| `challenge-5.html` | 1 437 bytes, `d4cdf585`, Mon, 09 Nov 2026 18:14:22 | 1 547 bytes, `a9ca222e`, Wed, 16 Dec 2026 02:26:14 |
| `leaderboard-4.html` | 11 455 bytes, `bdac9e2a`, Sat, 05 Dec 2026 20:14:53 | 11 453 bytes, `f743cd55`, Wed, 16 Dec 2026 02:26:14 |

Full digests of the eight, so that the next pass can compare byte-exactly:
`rules-4.html` sha256
`92e049516e7f40ad8c8819d9a36fe114056622e18ad259f09750faac4039f0f2`
(13 701 bytes), `challenge-4.html` sha256
`1b214033dfcbbb061b914e29fb81d11701f2ecdcb1e56fb375c577d2d0bedba2`
(4 818 bytes), `get-involved.html` sha256
`67caf18bccf355a014acd5a832fb9ad36795bbed58110d0cf12f07928f2c5404`
(4 210 bytes), `index.html` sha256
`0636e0ff95b43b6bb752f58755a7478cb484564cc2be11a2e89d8c616b1f6833`
(8 243 bytes), `schedule-4.html` sha256
`62275fc7452d4aac874f5604063cd47ae7d0c854c5c453cf474e035000ba805b`
(3 445 bytes), `challenge-3.html` sha256
`e02607cc09a3dfeadca82fd486b8306b654b4717fb555598e083863db2278560`
(5 138 bytes), `challenge-5.html` sha256
`a9ca222ef9099668c576ca1b81860c3e9cd03548125b511865ef9610b3dfc3ac`
(1 547 bytes) and `leaderboard-4.html` sha256
`f743cd55de50333510240b768572dd219ef0bac34a6a0375fceec24da25361bd`
(11 453 bytes).

**`rules-4.html`: none of the passages this document quotes from the page
has moved.** Each quoted passage, and each figure §2.2.1 and §2.2.2
paraphrase from it, was searched in the new bytes with the markup removed:
the six-line resource list with "Any exceptions to the resource list need
to be approved"; the dedicated-pin paragraph, from "may have from one to
three dedicated pins" to the configuration-file sentence that builds the
padframe; the shared-line paragraph and its "less than 5 ohms"; the
rails, overvoltage and PVT sentences; the ranking sentence; the
proposal-content list with its absolute-limits item and the
personal-and-institutional sentence; the public-repository,
open-source-EDA and AI clauses; the licence; the template, sign-off script
and data-dump sentences; the mid-design approval sentence; the
slot-assignment and two-layout-forms passages; the custom-pad and
slot-sharing sentences; and the ten passages §2.2.5 graded. The published
ceiling is therefore still one to three dedicated pins, the resource list
still offers one bias voltage and up to two current sources, and the 1.8 V
digital and 3.3 V analog supplies are still the ones §2.2.1 recorded. §2.2.1's
dedicated-pin delta and §7 item 11's two conflicts stand as written.

What the page says now that this document did not record is its review
list, which §2.2.1's Schedule row paraphrased:

| Review, as published | This document had recorded | On the 2026-12-16 page |
|---|---|---|
| Proposal review | week of November 23 | week of November 23 |
| Schematic design and pre-layout simulation review | week of 2026-12-28 | week of Jan. 4, 2027 |
| Layout design and post-layout simulation review | week of 2027-02-01 | week of Feb. 8, 2027 |
| Final design review | week of 2027-02-22 | week of March 8, 2027 |

The page still gives the start date as Monday, November 9, 2026, proposals
due November 23, 2026 and a 27-week challenge, and its third item ends
"ending with final design reviews in early March", a clause this document
had not recorded. The earlier passes pinned digests, not copies, and no
copy of the earlier bytes was found to diff against: a Wayback Machine
capture lookup on 2026-12-16 returned none for the page. It is three bytes
shorter than the page §2.2.2 pinned. So this pass does not say that nothing
else on it moved. It says that none of the passages this document graded
moved, and that the one change it found is the one the schedule page itself
announces.

**`schedule-4.html` states the change as a change.** It now carries a note
dated December 15, 2026:

> "Schedule change (December 15, 2026):  The schematic design review has
> moved from the week of December 28 to the week of January 4, 2027, to
> avoid the New Year's holiday.  The layout design review is now the week of
> February 8, and the final design review is now the week of March 8.  The
> tapeout date has not changed."

Its milestone table, as fetched on 2026-12-16:

| Dates | Milestone, as published |
|---|---|
| Nov 9, 2026 | Challenge launches |
| Nov 9–23, 2026 | Write proposals |
| Nov 23, 2026 | Proposals due |
| Week of Nov 23, 2026 | Proposal review |
| Nov 23, 2026–Jan 4, 2027 | Schematic design & pre-layout verification |
| Week of Jan 4, 2027 | Schematic design review |
| Jan 4–Feb 8, 2027 | Layout & post-layout verification |
| Week of Feb 8, 2027 | Layout design review; slot assignments |
| Feb 8–Mar 8, 2027 | Slot integration |
| Week of Mar 8, 2027 | Final design review |
| Mar 8–May 19, 2027 | Chip top-level integration |
| May 19, 2027 | Chip Foundry tapeout |

Against §2.2.5's table of the same twelve milestones, the first four rows
and the last are identical, and the seven between them differ only in their
dates. The schematic design review moved one week later, the layout design
review one week later and the final design review two weeks later. The
tapeout sentence §2.2.5 quoted, which attributes May 19, 2027 to the Chip
Foundry shuttle schedule, and the post-tapeout sentence beside it are both
still on the page, and no testing date is published.

**`challenge-4.html` lists the schematic review, final review and tapeout.**
Its banner reads "In Progress · Schematic Design". Its status sentence places
the schematic design review "in the week of January 4, 2027". Its
"At a glance" table gives "Week of January 4, 2027", "Week of March 8, 2027"
and "May 19, 2027" for the schematic design review, the final design review
and tapeout. It gives no layout review date. The harness paragraph §2.2.6
quotes in full and the "Timeline" card's "Milestone schedule from proposals
through design reviews and Chip Foundry tapeout" are both still on the page,
so the Sky130 harness repository, slot sizes and I/O configuration are still
to be "posted here when available".

**`leaderboard-4.html` moved one date and not the other.** Its list is as
§2.2.7 recorded: "These are the 44 proposals accepted for Challenge #4,
listed alphabetically by designer.", 44 rows, each "Schematic design" and
each with "(repository link coming soon)" for its repository, six circuit
types naming an ADC. Its second sentence now reads "All are in the schematic
design phase, with the schematic design review in the week of January 4,
2027." It still says "slot assignments will be made at the layout design
review in the week of February 1, 2027". The rules and schedule give the
week of February 8.

**What the pages say now that bears on this block.**

- **Where this design stands on 2026-12-16.** Inside the "Schematic design &
  pre-layout verification" window, which now closes January 4, 2027, and 19
  days before the schematic design review's week. §4's "Post-layout PVT
  simulation, full ADC" is UNMET and "DRC/LVS-clean GDS, full ADC, in-repo"
  is PARTIAL, as on 2026-12-06. The page places "Layout & post-layout
  verification" in the window that opens January 4, 2027. That is a date set
  against verdicts §4 already carries, not a new verdict, and the later
  dates change when the reviews happen and not what §4 records.
- **What moves for the two operator decisions, and what does not.** For the
  pad decision (§7 item 11, #836), the rules page still makes slot
  assignments "directly after the layout design review at the latest", and
  that review is now the week of February 8, 2027, one week later than
  §2.2.5 recorded. The ceiling the overrun is measured against is unchanged
  at one to three dedicated pins, and the decision is unchanged. For
  submission (§2.2.2's last row), the rules page still gives proposals due
  November 23, 2026 and `challenge-4.html` still says "The proposal period
  is closed."; nothing moved.
- **State of the other challenges**, none of it bearing on this block's
  figures: Challenge #3 "taped out on December 15, 2026" with "16 projects
  on the harness chip", where §2.2.7 recorded a layout freeze on December 13
  and tapeout on December 14; Challenge #5 "tentatively launching January
  11, 2027, with proposals due January 25, 2027", where §2.2.7 recorded
  January 4 and January 18; Challenge #6 still "Expected launch: June 21,
  2027 (estimate)" on its own page. `challenge-3.html` is now a tapeout page.
  The two sentences §2.2.6 and §2.2.7 quoted from it, that Challenge #3
  "follows the same structure as Challenge #2" and that "The proposal periods
  for Challenge #3 and Challenge #4 (Sky130) are closed", are no longer on
  it. It now names the GF180MCU harness repository on branch
  `tapeout_dec_2026`.
- **Two inconsistencies on the organiser's own site, recorded and not
  resolved.** `get-involved.html` still closes its proposal section with
  "Challenge #4, currently accepting proposals", as §2.2.7 recorded, while
  `challenge-4.html` says the period is closed; the proposal-content list
  §2.2.3 grades is unchanged on that page. And `leaderboard-4.html` dates
  the layout design review to the week of February 1, 2027. The rules and
  schedule give the week of February 8.
- **The harness repositories.** Read with `git ls-remote` on 2026-12-16 at
  20:12Z: `sky130_ocd_chipalooza` `main` at `408929052ca2`, the commit
  §2.2.6 read; `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` at
  `2ef5a86964b4`, also the commit §2.2.6 read; and `gf180mcu_ocd_chipalooza`
  `main` at `521f53d8e8cb`, the commit item 24's 2026-12-14 read recorded.
  `gf180mcu_ocd_chipalooza` also has a `tapeout_dec_2026` branch at
  `ff49afe5477c`, the branch `challenge-3.html` now names; none of its files
  was re-read. The Sky130 slot wrapper, pad map and supply wiring are
  therefore still unpublished, and §2.2.6's "What this pass does not
  establish" stands.
- **Pages not fetched.** Seven more are one link away, each a page of
  Challenge #2 or #3: the six §2.2.7 named and `projects-3.html`, which the
  rewritten `challenge-3.html` links. None was fetched, for the reason
  §2.2.7 gives.

**What this pass does not establish.** No §4 verdict moves and no spec row
is relaxed. The Challenge #4 design requirements and resource figures in
§2.2.1 through §2.2.7 still hold. The earlier schedule tables preserve the
original review dates and point here for the revised schedule. The Sky130
harness is still unpublished, and the pad decision of §7 item 11 remains
the operator's (#836).

### 2.2.9 Eighth reconciliation pass (2027-01-01): the Sky130 harness publishes its slot wrapper and `config.txt`

Issue #121 acceptance criterion 4, eighth pass. Through §2.2.8 the Sky130
harness repository held one file, and each pass ended by saying so. That has
changed. The thirteen pages were fetched again on 2027-01-01 between 05:59Z
and 06:00Z and match §2.2.8's fetch table in status, byte count, SHA-256
prefix and `Last-Modified` on all thirteen, and in full digest on the eight;
`sitemap.xml` still returns 404, and `index.html` and `challenge-4.html`
still link no `.html` page outside the thirteen. So no figure in §2.2.1 to
§2.2.8 that was read off a page moves, and this pass reads the one source the
earlier passes could not: the Sky130 harness itself.

[Sky130A harness repository](https://github.com/RTimothyEdwards/sky130_ocd_chipalooza) ·
[Tree at the checked commit](https://github.com/RTimothyEdwards/sky130_ocd_chipalooza/tree/a6eeddf5f875c51599c2df584be6ebd200103e89)

**The repository's history since §2.2.6's reading.** `git ls-remote` at
05:59:49Z gives `main` at `a6eeddf5f875`, still its only branch, with no
tags. Its first-parent history is four commits, the first the one every pass
through §2.2.8 read:

| Commit | Committed (UTC) | Subject, opening words |
|---|---|---|
| `408929052ca2` | 2026-11-17T16:17:56Z | Initial commit |
| `bb0b53195879` | 2026-12-21T21:42:05Z | Initial commit of files ported from the IHP version of the Chipalooza harness chip. A moderate effort was taken to make appropriate substitutions where needed, but a number of scripts and files remain to be rewritten for sky130. |
| `3cfc25090523` | 2026-12-29T19:27:28Z | Fixed pad references in the README file and updated to catch changes to the "biasgen" submodule. |
| `a6eeddf5f875` | 2026-12-30T18:40:09Z | A lot of development work, partly by me and mostly by Claude Opus 5.6. This is ongoing work in progress. |

The recursive tree at `a6eeddf5f875` holds 238 entries, 234 files and four
submodules, against the one file at `408929052ca2`. A branch is mutable, as
the pages are, so the figures below are what the repository said at that
commit on 2027-01-01, not a pinned record.

**What was read, and what was not.** The files §2.2.6 read in the two
predecessor repositories, and no others: each slot wrapper's header comment
and port list (all eighteen compared by their port declarations for the
counts below, and slot 1, slot 4 and slot 5 in full, a two-pin, a one-pin and
a three-pin slot); the top-level `README`; the header comment and pad-type
lines of `config.txt`; and `porting.txt`'s opening, which records the Sky130
port as a transfer of the IHP files by string substitution. The harness is
the organiser's test structure, not a design of this block, and nothing below
the slot interface was read: no frame RTL or netlist beyond the wrappers' port
lists, no layout, and no submodule. Nothing below cites a participant's
design. The files read in full are pinned to the commit read:

| File | Bytes | SHA-256 |
|---|---:|---|
| `README` | 18 888 | `77e81a024d625840fead4352e86c13c1b6f8770f9dd167ead112bd0c7bae90fa` |
| `config.txt` | 7 035 | `19e6ba00ecd7816ade5e39c2932e3d1956c87b7dc1ce87d2c9f6564943111a46` |
| `porting.txt` | 4 361 | `2e20e2fedb821909b57ead1fe737992bbd0f56d3fb51b5cac963951bf2cc1767` |
| `verilog/rtl/slot1_wrapper.v` | 4 144 | `1a310a295adcdbce245d8f065661eb8febd21ca55311d74e03b283b83963c808` |
| `verilog/rtl/slot4_wrapper.v` | 4 144 | `f1537310fa36eec6ac373b53eee7da1a17043bf021a0044315b095dca70934ee` |
| `verilog/rtl/slot5_wrapper.v` | 4 203 | `4659ecf5019b200c7184bb38106208480c4f051a4ee9d483b1c19c7df27daef8` |

The head commit's own message calls the work "ongoing work in progress" and
says the "Digital blocks have not yet been synthesized", so this is a reading
of a repository in development, not of a frozen interface.

**How the Sky130 slot is organised.** Against §2.2.6's list for the two
predecessors, the Sky130 wrapper is the same in these, and every one of its
eighteen wrappers declares them identically: two gated supply inputs and two
named return ports (`vdd_3v3`, "3.3V gated power"; `vdd_1v8`, "1.8V gated
power"; `vss_3v3`; `vss_1v8`); `enable`, "project enable"; `clk`, "shared
external clock"; `reset`, "digital reset"; `dig_in`, a "24 digital bit shared
bus" in; the dedicated pads `sN_an`; `vbias`, "shared voltage bias"; `ibias0`
and `ibias1`, "shared current bias"; and the secondary ESD-protected pins
`sN_an_M_esd` beside the dedicated pads, one to three per slot, which the IHP
wrapper also has and the GF180MCU wrapper does not. It differs in two widths:

- `dig_out` is a "16 digital bit shared bus" out, where both predecessors
  declare twelve and `rules-4.html` says "up to 12";
- `analog_bus0` to `analog_bus7` reach the slot, where both predecessors stop
  at `analog_bus3` and `rules-4.html` says four.

The head commit's message attributes both to one change: the housekeeping
block RTL "has been updated to accomodate the expanded digital (16 bits) and
analog (8 bits) buses". `rules-4.html` was republished on 2026-12-16 (§2.2.8),
five days before the first of these commits landed, and still reads twelve
and four.

**Dedicated pads: the wrapper and `config.txt` do not agree.** The wrapper
header says "The number of dedicated analog pins is fixed per slot by the
padframe and is taken from config.txt (the sN_an[] entries)", as it does in
both predecessors. In this repository the two files give different counts for
ten of the eighteen slots:

| Slots | `sN_an` width in the wrapper | `sN_an[]` entries in `config.txt` | Agree |
|---|---:|---:|---|
| 4, 8, 11, 15 | 1 | 3 | no |
| 1, 6, 13, 18 | 2 | 3 | no |
| 5, 14 | 3 | 2 | no |
| 2, 3, 7, 12, 16, 17 | 2 | 2 | yes |
| 9, 10 | 3 | 3 | yes |

The wrappers declare 36 dedicated pads in total and `config.txt` 46. This
document records both counts and chooses neither; which slots carry three
pads is the organiser's to state, and the repository has not yet.

**`config.txt` as published.** `project_id` is `20260908`. Every `sN_source`,
every `sN_version` and every `slot_N` entry reads `-`, so the file assigns no
project to any slot. Each `sN_an[y]` entry pairs a pad type with a core signal
name; every entry in the table has the type `sky130_fd_io__top_analog_pad`.
The header comment says the pad type "is one of 11 valid pad types" and then
lists six, among them `sky130_fd_io__top_gpio_ovtv2` (140um wide),
`sky130_ef_io__analog_noesd_pad` and `sky130_ef_io__analog_esd_pad`; the
default it states for a user project pad, `sky130_ef_io__analog_pad`, is not
the type any entry carries. Of pad-type changes it says: "Changes may *only*
be made in coordination with the slot's project designer, as changes modify a
number of cell views, including the project wrapper and its pinout, the
padframe and its pinout, and the harness chip core and its pinout." `README`:
"only the user project dedicated pads can be reassigned. The power pads, SPI
pins, and the shared analog and digital pins are fixed." `README` gives the
padframe as 80 pins in a 64-pin package, the chip as 3588um x 5188um, and the
number of slots as eighteen; it states no slot dimensions.

**What that bears on here.** Each fact is graded against the tree under the
same rule as the rest of this document: nothing is marked met that is not,
and no row of §4 is moved by this table.

| What the Sky130 harness shows | Where this design stands | Status for this block |
|---|---|---|
| **Twenty-four digital control inputs reach a slot.** Wrapper port: `dig_in`, "24 digital bit shared bus". §2.2.1 recorded "up to 24". | `CLK` and `RST_B` are charged to this budget in §2.2's table: 2 of 24. | unchanged |
| **The wrapper's clock and reset are named lines, not bus bits.** Wrapper ports: `clk`, "shared external clock"; `reset`, "digital reset"; `enable`, "project enable". | §2.2's table charges `CLK` and `RST_B` to the digital-control-input budget. Whether this block's two lines would take the wrapper's `clk` and `reset` is a mapping this pass does not make; the count is 2 of 24 either way. | recorded, not adopted: the table and its machine-checked totals are left as drafted |
| **The wrapper exposes sixteen digital test outputs; the page says up to 12.** Wrapper port: `dig_out`, "16 digital bit shared bus". | `DOUT9..DOUT0` and `BUSY`: 11, within the page's twelve and the wrapper's sixteen. | within both; this document keeps the page's ceiling as the published limit |
| **Eight shared analog lines reach a slot; the page says four.** Wrapper ports: `analog_bus0` to `analog_bus7`. | none used. | none; route (iii) of §7 item 11 is unaffected, its objection being the bus's behaviour and not its count |
| **One voltage bias and two current biases reach a slot.** Wrapper ports: `vbias`; `ibias0`, `ibias1`. | `VREFP`, `VREFN` need a differential reference; a single bias voltage does not supply one. | §2.2's reference mismatch stands; conflict (a) of §7 item 11 is unchanged |
| **Dedicated pads are one to three per slot in the wrapper, and two to three in `config.txt`.** The two disagree for ten slots, as tabulated above. | `VINP`, `VINN`, `VCM` fill all three of a three-pin slot; five with the reference. | unchanged: a three-pin slot is needed, and which slots are three-pin is not yet settled in the repository |
| **A pad's type is a configuration entry, and changing one re-pinouts the wrapper.** `config.txt` and `README`, quoted above. | this block draws no 1.8 V-to-3.3 V padframe protection network (§7 item 11, conflict (b)). | this is the publication the operator's 2026-12-19 ruling deferred (b)'s wrapper-cell clamp design to; item 11 records what it bears |
| **One gated 1.8 V supply and one gated 3.3 V supply reach a slot, each with a named return.** Wrapper ports as listed above, as in both predecessors. | the block is 1.8 V core throughout (§2.1). | §7 item 9's question, how its two 1.8 V domains are fed, stands |
| **`config.txt` assigns no project to any slot.** Every source, version and `slot_N` entry reads `-`. | none. | none; slot sharing and ranking (§2.2.1) are not affected |

**What this pass does not establish.** No §4 verdict moves and no spec row is
relaxed. §2.2's pad table, its totals and the check that recomputes them are
left as drafted. The wrapper's two wider buses are recorded and are not
adopted as this document's budget: `rules-4.html` is the published limit and
it has not moved. The wrapper and `config.txt` disagree on ten slots' pad
counts, and this document does not choose between them. The repository is in
development by its own account. No layout was opened, so no slot dimension and
no pad map was read. `README` places the "housekeeping" SPI, its registers and
sequencer in the frame, as §2.2.6 recorded for both predecessors; this block's
own lack of an SPI port (§2.2) is a fact of its netlist that this pass does
not touch. Whether the wrapper's `clk` and `reset` are the lines this block
would take is not decided here. The dedicated-pad overrun of §2.2.1 remains
unresolved, and the pad decision of §7 item 11 remains the operator's.

### 2.3 What this repo's own port list is, verbatim

`design/sar_adc_top.spice`'s top-level subcircuit port list (regenerated
from `design/sar_adc_top.sch`, staleness-checked in CI by
`design/regen_netlist.sh --check`):

```
.subckt sar_adc_top VINP VINN VDD VREFP VREFN VCM CLK RST_B \
  DOUT9 DOUT8 DOUT7 DOUT6 DOUT5 DOUT4 DOUT3 DOUT2 DOUT1 DOUT0 BUSY VPWR VGND \
  GND
```

Nothing is added or dropped in §2.2's mapping above — it is exactly this
netlist's own external port list, categorized against the assumed slot
budget. **That sentence is now machine-checked rather than asserted** (check
10, added 2026-09-17): the quoted `.subckt` line above is compared port for
port and in order against `design/sar_adc_top.spice`'s own, and §2.2's Signal
column is compared against the same list in both directions — a port with no
row, and a row naming something that is not a port, are each a CI failure
naming the signal. This matters because the netlist is *regenerated* from
`design/sar_adc_top.sch` (staleness-checked in CI by `design/regen_netlist.sh
--check`), and this repo does change that schematic: DR-004 Amendment A moved
the comparator's device count, and DR-008/DR-009 changed sub-block interfaces.
A future port change would previously have left §2 describing an interface
this repo no longer builds, with only a hand re-read to catch it — the same
drift class §4's citation checks already gate one section down.

---

## 3. Functional description

The converter samples a differential input onto a binary-weighted, 512
(unit-cap) positions-per-side capacitive DAC (CDAC) array
(`design/cdac/cdac_array.sch`), then resolves 10 bits by successive
approximation against an internal comparator
(`design/comparator.sch`), using top-plate sampling with a "free" MSB
decision resolved directly from the sampled charge — the sampling front
end (`design/sampling_frontend.sch`) holds the top plate through a
bootstrapped switch network during acquisition, and the CDAC array itself
implements the remaining 9-bit binary-weighted sub-array plus a
non-switching termination unit per side
([DR-005](../../spec/decision-records/DR-005-cdac-array-design.md)). A
synchronous ring sequencer (`design/sar_sequencer.sch`) runs the conversion
over `N + 2 = 12` master-clock periods, provisionally one clock per phase,
uniformly — 1 sample phase, 10 bit-trial phases (MSB first), and 1
end-of-conversion phase
([DR-006](../../spec/decision-records/DR-006-sar-sequencer-bit-count-and-timing-budget.md)).
The full hierarchy is captured in `design/sar_adc_top.sch` and its
regenerated netlist `design/sar_adc_top.spice`.

**The top level's own glue logic, machine-checked** (check 20 of the
[citation gate](check_proposal_citations.py), added 2026-09-25). The four
sub-blocks above are not the whole design: outside every sub-block,
`design/sar_adc_top.sch` adds **33** `sky130_fd_sc_hd` instances of **6** cell
types — `and2_1` **×18**, `and2b_1` **×1**, `inv_1` **×3**, `mux2_1` **×1**,
`xnor2_1` **×1**, `xor2_1` **×9** — and **10** `sky130_fd_pr` instances of
**3** device types — `cap_mim_m3_1` **×4**, `nfet_01v8` **×2**, `pfet_01v8`
**×4**. Both censuses are recomputed from `design/sar_adc_top.spice`'s own
instance lines and graded in both directions, per cell type, so a glue cell
added, removed, or swapped for another fails CI here. **Two of the four
`cap_mim_m3_1` are new this pass** (2026-09-25, issue #431): `Cdecap_a`
(`VDD`/`GND`) and `Cdecap_d` (`VPWR`/`VGND`), the per-domain on-die
decoupling capacitors
[DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)
sizes; the other two (`Choff_n`, `Choff_p`) predate it. What each group is:

- The **eighteen `and2_1`** are
  [DR-008](../../spec/decision-records/DR-008-cdac-top-level-switching-polarity.md)'s
  decision-directed bottom-plate drive, `SELp<i> = DOUT9 AND DOUT<i>` and
  `SELn<i> = DOUT9N AND DOUT<i>` (`i = 0..8`), with one of the three `inv_1`
  (`xinv_dout9n`) producing `DOUT9N`. Exactly one array side moves per bit
  decision, which is what makes the array's native step 1 LSB/bit rather
  than 2.
- The **nine `xor2_1`** are the read-only offset-binary readout recode
  (`ADCOUT<i> = DOUT<i> XOR DOUT9N`); `ADCOUT<i>` is not a top-level port
  (§2.3) and the conversion loop operates on `DOUT<i>`.
- The **`mux2_1` + `xnor2_1`** pair is
  [DR-009](../../spec/decision-records/DR-009-comparator-output-load-balance-and-half-lsb-offset.md)'s
  matched dummy load on the comparator's otherwise-unloaded `OUTN`, and the
  **`and2b_1` + one `inv_1`** (`xand_halflsb`, `xinv_halflsb`) are that same
  record's half-LSB enable and its complement,
  `HALF_LSB_EN = BUSY AND NOT(PH_B9)`.
- The **third `inv_1`** (`xinv_clkcap`) inverts `CLK` to `CLKN` so the
  comparator is strobed at the end of the evaluate phase rather than its start
  (issue #264) — not a DR-008/DR-009 device.
- **Eight of the ten `sky130_fd_pr` instances** are DR-009's half-LSB
  quantizer-offset network (two `cap_mim_m3_1` injection caps and their six
  drive FETs) — the reason §2.2's `VDD` row names "the DR-009 offset network"
  as a load on the analog rail.
- The **remaining two `cap_mim_m3_1`** (`Cdecap_a`, `Cdecap_d`) are
  [DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)'s
  per-domain on-die decoupling, one across `VDD`/`GND` and one across
  `VPWR`/`VGND`. They are not switched by any conversion event and are not
  part of DR-009's network. When issue #431 first added them to
  `design/sar_adc_top.sch` (2026-09-25), they existed in `design/` only; issue
  #440 (2026-09-26, `20260926-081248-203cca3`) placed four decoupling unit cells
  (`decap_a0`/`decap_a1` and `decap_d0`/`decap_d1`) in `layout/sar-adc-top/`,
  giving 8.870 pF per domain. Each cell has a 46.9 × 46.9 µm `capm` plate
  and a 47.9 × 48.82 µm bounding box. The four plates occupy 7.84 % of the
  current 290.500 × 386.200 µm composed die. The four cell footprints occupy
  8.34 %. Issue #465 widened the via2/via3 cuts in the four decoupling ties
  to 2×2 arrays (7.172 / 6.863 Ω domain ESR on
  `layout/sar-adc-top/reports/LATEST`, `20261203-015327-2ebfc40f`; see §7 Item
  1). Together with the eight above they are the only analog devices this
  design draws outside a sub-block.

**None of those 33 cells is a `SELn<i>` inverter.** Issue #56's original
integration drew `SELn<i> = NOT(DOUT<i>)` as nine dedicated `inv_1`
instances; DR-008 (issue #263, PR #266, 2026-09-11) replaced that
unconditional complementary drive with the `and2_1` pairs above, because a
2-LSB native array step cannot represent every ratified `N = 10`
offset-binary code. This census is gated rather than narrated because the
document did not notice: §3 and §7 below each described the top level's glue
as "the nine `SELn<i> = NOT(DOUT<i>)` glue inverters" for two weeks after
DR-008 landed, and nothing in the citation gate could see it — check 10
grades the *port list*, which DR-008 did not move. That layout gap closed on
2026-10-01 under issue #401 (PR #500), which retired `layout/seln-inverters/`
from the top-level composition and replaced it with `layout/top-glue/` (33
standard cells) and `layout/halflsb-offset/` (8 primitives), checked against
`design/sar_adc_top.spice` by `layout/sar-adc-top/bin/check-composition-parity.py`
(`npm run check:composition-parity`; see §7 Item 1).

**Physical readiness, stated plainly**: schematic capture is complete and
regenerates cleanly for every sub-block and the assembled top level. Layout
exists **per sub-block, for all four sub-blocks** — `layout/comparator/`,
`layout/sar-sequencer/` (a standard-cell place-and-route flow),
`layout/cdac-array/`, and `layout/sampling-frontend/` are all DRC-clean and
LVS-clean; #99/#100/#101/#102 (the four sub-block layout issues) are all now
**closed**. `layout/cdac-array/`'s original LVS "match" verdict
(`reports/20260825-132454-51cbdd4/`) did not reproduce against its own
committed artefacts — a regression discovered 2026-09-05 and tracked as
#148 — but #148's own investigation found and fixed the root cause (`klt
lvs`'s `options.combine_devices` unreliably re-summing hundreds of
identical-valued parallel unit capacitors into one combined device; the
fix compares the array's 1024 drawn unit capacitors 1:1 against the
reference instead, with no folding needed on either side) and minted a
fresh record, `reports/20260905-220338-9fb9b04/`, whose LVS match
reproduces on repeat runs. The sampling front end (#99) closed via PR #152
(merged 2026-09-05T23:22:50Z): 24/24 devices, 17/17 nets, 12/12 pins,
DRC-clean and LVS-clean, with three negative-control mismatches confirming
the checker's sensitivity — see
[`layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md`](../../layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; the flow's overall verdict is PASS; against the record it supersedes every file is byte-identical except `record.md`'s record-stamp, PDK-root and repo-commit lines and, in 24 JSON envelopes, the record path they name and `provenance.pdk.source`), superseding [`layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md`](../../layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run; the sub-block flow's overall verdict is PASS, and its `drc.json` and `lvs.json` differ from the record it supersedes only in input hashes, while `compose.json`'s `bbox_um.y1` moves 58.97 → 58.98 µm), superseding [`layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md`](../../layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md)
(previous `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts are identical to [`layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md`](../../layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record), issue #377's `GND` pin promotion — one `PIN_NETS`
entry, no geometry moved, and one LVS finding fewer because the substrate net
now carries a drawn label; supersedes `reports/20260918-191227-935ce76/`
(issue #326's minimum-area rebuild), which superseded
`reports/20260915-120718-1e90b14/` (PR #275's `klayout-tools` `v0.5.0`
rebuild), `reports/20260906-230125-0904419/` and, before it,
`reports/20260905-204934-f012255/`, all four at the identical DRC/LVS
verdict — the #326 record differs from its predecessor in one respect only,
the width of four isolated met3 via-landing pads, see §7 Item 1's
citation-freshness corrections).

The assembled ADC has a routed GDS. Section 4 compares the two DRC decks
run on the same stream and reports pin and device matching separately.
Device-level LVS against the real schematic and post-layout PVT simulation
of the assembled ADC remain open under #103.
§7 Item 1 carries the dated tracking-state trail and is now the only section of this document that names a tracking label at all (check 27 of the
[citation gate](check_proposal_citations.py), added 2026-09-25: until this
pass this sentence carried its own copy of that label, which had been stale
since the escalation, while §7's copy stayed current). All four of
#103's original sub-block dependencies are closed. #103 initially shipped a
fifth composition-level block,
`layout/seln-inverters/` (nine `sky130_fd_sc_hd__inv_1` instances laying out
`SELn<i> = NOT(DOUT<i>)`; DRC-clean and LVS-clean **against its own
hand-written gate-level netlist**, PR #166 — issue #56's top-level glue, which
DR-008 superseded on 2026-09-11 and which issue #401 replaced in the
composition on 2026-10-01 with `layout/top-glue/` and `layout/halflsb-offset/`,
leaving six composed sub-blocks plus the retired inverter bank; see the gated
readouts below and §7 Item 1). That
same PR's floorplan/routing
investigation — direct KLayout-API inspection of every sub-block's own
committed GDS geometry, not just each block's published pin-position table —
found a real sub-block-layout completeness gap: `cdac_array`'s (#100) `VDD`
pin is a bare `nwell` region with no drawn tap/contact anywhere on it, and
its `SELp<i>`/`SELn<i>` pins are bare-poly straps with no safe field-poly
landing area, so neither can be physically contacted by a top-level
composition without risking a silent electrical defect. That gap was
tracked as **#165** and has since **closed** — PR #170 (merged
2026-09-06T02:19:15Z) added a real n-well tap for `VDD` and a poly landing
pad for each of the 18 `SELp<i>`/`SELn<i>` nets, re-ran `cdac_array`'s own
DRC/LVS flow clean, and confirmed via a diff of the extracted netlist that
every switch transistor's `L`/`W`/`AS`/`AD`/`PS`/`PD` is byte-identical to
the prior record (no silent device-sizing change). #103 itself was still
blocked when that gap closed, on its own not-yet-landed dependency re-check
against #165's closure — but every top-level pin,
including these 18 plus `VDD`, has now been independently verified to have
real, externally-reachable conductor, so the composition/routing plan has
been ready to execute since. #103 then required ratification of
[DR-031](../../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md),
submitted in PR #1272, which merged on 2026-12-14 after the operator ratified
head `02d3e251` without the market key (§7 item 24), and #103 now requires
completion of the layout pin work under #729 and a fresh extraction and LVS
run on the pinned build, plus full-ADC post-layout PVT results for the brief
(§7 Item 1; see `layout/sar-adc-top/README.md` for the full per-pin geometry
investigation). All rolled up under layout epic #25
(closed 2026-09-15 as superseded, with #103 carrying the remaining top-level
sign-off scope).

**Sub-block sign-off readouts, machine-checked** (added 2026-09-17). Every
"DRC-clean and LVS-clean" in the paragraph above was, until this pass, prose —
and so was the one §4 row that grades a verdict on it: *Digital
sequencer/output register — physical implementation* reads **MET** on
"place-and-route layout exists and is DRC-clean and LVS-clean", citing only
`layout/sar-sequencer/README.md`, a hand-written file rather than a dated flow
record. No check in this document's [citation gate](check_proposal_citations.py)
could see that claim at all: check 3 grades the records a §4 row cites, and
that row cited none, while check 9 recomputed DRC/LVS figures for exactly one
flow, `layout/sar-adc-top/`. The five sub-block flows the top-level
composition is built from — five as of that date; the list has stated the
six composed flows plus one retired one since the 2026-12-03 correction
below — now state their live verdicts in the same gated sentence form, each
recomputed field by field from that flow's own `reports/LATEST`
`drc.json`/`lvs.json` by check 9 (`python3
docs/chipalooza/check_proposal_citations.py --stats` prints them, so a re-run
that moves a number is pasted back rather than hand-transcribed):

> - on the record `layout/cdac-array/reports/LATEST` resolves to, `klt drc`
> reports status **clean** with **0** violations, and `klt lvs` reports status
> **match** with **1** mismatches and **0** errors; devices **1060** layout /
> **1060** reference / **1060** matched; nets **42** / **42** / **42**
> matched; pins **24** / **24** / **24** matched; by category `topology: 1`.
> - on the record `layout/comparator/reports/LATEST` resolves to, `klt drc`
> reports status **clean** with **0** violations, and `klt lvs` reports status
> **match** with **1** mismatches and **0** errors; devices **11** layout /
> **11** reference / **11** matched; nets **10** / **10** / **10** matched;
> pins **7** / **7** / **7** matched; by category `topology: 1`.
> - on the record `layout/sampling-frontend/reports/LATEST` resolves to, `klt
> drc` reports status **clean** with **0** violations, and `klt lvs` reports
> status **match** with **1** mismatches and **0** errors; devices **24**
> layout / **24** reference / **24** matched; nets **17** / **17** / **17**
> matched; pins **12** / **12** / **12** matched; by category `topology: 1`.
> - on the record `layout/sar-sequencer/reports/LATEST` resolves to, `klt drc`
> reports status **clean** with **0** violations, and `klt lvs` reports status
> **match** with **0** mismatches and **0** errors; devices **760** layout /
> **760** reference / **760** matched; nets **395** / **395** / **395**
> matched; pins **30** / **28** / **30** matched; no mismatch categories.
> - on the record `layout/top-glue/reports/LATEST` resolves to, `klt drc`
> reports status **clean** with **0** violations, and `klt lvs` reports status
> **match** with **9** mismatches and **0** errors; devices **234** layout /
> **234** reference / **234** matched; nets **134** / **134** / **134**
> matched; pins **48** / **48** / **48** matched; by category `topology: 9`.
> - on the record `layout/halflsb-offset/reports/LATEST` resolves to, `klt
> drc` reports status **clean** with **0** violations, and `klt lvs` reports
> status **match** with **1** mismatches and **0** errors; devices **8**
> layout / **8** reference / **8** matched; nets **12** / **12** / **12**
> matched; pins **12** / **12** / **12** matched; by category `topology: 1`.
> - on the record `layout/seln-inverters/reports/LATEST` resolves to, `klt
> drc` reports status **clean** with **0** violations, and `klt lvs` reports
> status **match** with **9** mismatches and **0** errors; devices **18**
> layout / **18** reference / **18** matched; nets **20** / **20** / **20**
> matched; pins **20** / **20** / **20** matched; by category `topology: 9`.

**Corrected 2026-12-03 (issue #121): this list had not followed the
composition.** Issue #401's re-composition (PR #500, merged 2026-10-01) took
`seln_inverters.gds` out of the assembly and put `top_glue.gds` and
`halflsb_offset.gds` in — the "Updated 2026-10-01" paragraph further down
records that for the composition-input readouts, whose census check 14 reads
off `compose.json`. This sign-off readout list had no such mechanism: it kept
the retired inverter bank's line and stated nothing for the two blocks that
replaced it, so for nine weeks their DRC/LVS figures appeared in this
document only as §7 Item 1's dated prose, the form check 9 deliberately does
not grade. The two lines above now carry them, pasted from `--stats`.
`layout/seln-inverters/` stays last on purpose: the paragraph above still
states that flow's verdict in words, so its readout stays gated. The test that
pins this membership
([`sim/tests/test_proposal_citations.py`](../../sim/tests/test_proposal_citations.py))
now derives the sub-block half from the composition-input readouts further
down rather than from a hand-kept list of names, so the next block to enter
or leave the composition fails that test instead of passing it.

**What the two new `match` verdicts establish, and what they do not.** Each
block's own flow documents a compare `klt lvs` cannot close by itself, and
neither caveat is retired by the readout:

- `layout/top-glue/` is compared against a reference generated from the same
  post-route netlist its GDS was routed from, so the two sides of that
  compare are not independent: the `match` establishes layout ≡ netlist, not
  netlist ≡ schematic. The independent anchor is
  `layout/top-glue/bin/check-schematic-parity.py` (wired as
  `npm run check:glue-parity`), which re-derives the expected instance list
  from `design/sar_adc_top.spice` on every run — the gate whose absence let
  the superseded `SELn<i> = NOT(DOUT<i>)` glue stay DRC/LVS-clean for two
  weeks after DR-008 replaced it (§7 Item 1).
- `layout/halflsb-offset/` is compared against a reference generated from
  the schematic, so its reference side is anchored; but `klt lvs` reports the
  same `match` against that flow's own swapped-enable negative control
  (`HALF_LSB_EN` and `HALF_LSB_ENN` exchanged, an isomorphism to
  `NetlistComparer`), so the verdict word does not establish DR-009's
  load-bearing enable polarity. What does is the same record's own
  name-identical net correspondence, which `bin/render-record.py` grades,
  together with `layout/halflsb-offset/bin/check-schematic-parity.py` (wired
  as `npm run check:halflsb-parity`), which compares the drawn device table
  against the schematic's eight top-level primitive cards terminal for terminal.

Three things those readouts state that the prose above does not, each read out
of the records themselves rather than inferred from the verdict word:

- **A `match` verdict with a non-zero mismatch count is this flow's normal
  shape, not a hidden failure.** On the current records six of the seven
  sub-block readouts report mismatch entries while `klt lvs` still returns
  `match` — 9 each for `top-glue` and `seln-inverters`, 1 each for
  `cdac-array`, `comparator`, `sampling-frontend` and `halflsb-offset`, and
  none for `sar-sequencer`. Every one of those entries is `severity: warning`
  against `error_count: 0` and an empty `category_error_counts` — checked in
  each record's own `lvs.json` — and every one is `topology`, in two distinct
  shapes: the two standard-cell macros that report any (`top-glue` and
  `seln-inverters`) read "nets were paired ambiguously; the comparer resolved
  it structurally", while each analog block's single entry reads "device class
  has no counterpart on the other side, but no devices of this class were
  extracted either -- not a real topology mismatch". Stating both numbers is
  the point: an entry that changes *kind*, a warning becoming an error, moves a
  figure this document is now gated on instead of leaving the word "match"
  unchanged. **Corrected 2026-12-03**: this bullet read "Four of the five …
  (9 for `seln-inverters`, 2 each for `cdac-array` and `sampling-frontend`, 1
  for `comparator`) … `topology` (…) or `device.body_unverified` entries",
  which had been stale since 2026-09-24, the day each of those two flows'
  `device.body_unverified` warning left its record. In
  `layout/sampling-frontend/` it left between
  [`20260924-232543-66dca3c`](../../layout/sampling-frontend/reports/20260924-232543-66dca3c/record.md)
  and [`20260924-232823-66dca3c`](../../layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md),
  by issue #377's `GND` pin promotion — the later record's own text says the
  substrate net gained a real name where it had read as the deck's `vsubs`.
  In `layout/cdac-array/` it left between
  [`20260924-232637-66dca3c`](../../layout/cdac-array/reports/20260924-232637-66dca3c/record.md)
  and [`20260924-233231-66dca3c`](../../layout/cdac-array/reports/20260924-233231-66dca3c/record.md),
  two records whose `record.md` files differ only in their own record id, so
  the change is read out of the artifacts: the later record's 18 NFET body
  nets extract as `VSS` where the earlier record's read `vsubs`, its
  `body_verification` reads `verified` where the earlier record's read
  `unverified`, and its `drc.json` differs from the earlier record's only
  in the recorded input hash and file path — `clean`, 0 violations on
  both. The gated sentences above moved with the records each time; this
  ungated gloss did not.
- **`layout/sar-sequencer/`'s pin counts are asymmetric** — 30 layout / 28
  reference / 30 matched — and that is the flow's own `lvs.json`, not a
  transcription slip. Its reference side,
  `sar_sequencer.lvs-reference.spice`'s `.SUBCKT sar_sequencer` line, declares
  28 ports, while the record's pin correspondence carries 30 entries; the two
  extra pairs resolve against post-CTS clock-tree leaf nets
  (`CLKNET_1_0__LEAF_CLK`, `CLKNET_1_1__LEAF_CLK`) that are not ports of that
  subcircuit. Named here rather than smoothed over. **Root-caused (issue
  #322)**: the two extra entries come from `klt extract`'s own net-label-
  merging pin-flagging — a merged net whose constituent GDS labels happen to
  include the real `CLK` port's label alongside internal clock-buffer
  instance labels still gets promoted to a pin, even with `--def-pins`
  supplied and even though that merged net is not itself in the DEF's
  declared 28-pin set (confirmed against this record's own `extract.json`,
  `sar_sequencer.def`, and the reference `.SUBCKT` line). This is a `klt`
  behaviour gap, not a choice in this flow's own request files — filed
  generically at
  [`2AMLogic/klayout-tools#2000`](https://github.com/2AMLogic/klayout-tools/issues/2000)
  — so 30/28/30 is kept as the correct, understood sign-off figure for this
  record rather than hand-corrected; see
  [`layout/sar-sequencer/README.md`](../../layout/sar-sequencer/README.md)'s
  "Why the pin counts read 30/28/30, not 28/28/28" section for the full
  trace.
- **The five records are now all built under the same `klt` build.**
  `layout/comparator/` and `layout/sampling-frontend/` were re-run under
  `klt 0.5.0` first (PR #275, the release `layout/requirements.txt` pins);
  `layout/cdac-array/`, `layout/sar-sequencer/` and `layout/seln-inverters/`
  still signed off on `klt 0.4.0`-built records at that point, as each
  record's own Provenance block stated. That mattered because the
  0.4.0→0.5.0 bump demonstrably changed extraction behaviour on this design
  elsewhere — the sampling front end's MIM-cap arrays grew 0.92 µm in y, and
  the capacitor-device-class regression (klayout-tools#1876) moved the
  *top-level* mismatch count from 98 to 124 before PR #287 neutralised it
  (§7 Item 1) — so the question was open for the three sub-blocks that had
  not yet been re-confirmed under the newer build. **Resolved this pass
  (issue #323)**: all three were re-run under the pinned `klt 0.5.0` and each
  new record's `drc.json`/`lvs.json` is field-identical to its superseded
  `klt 0.4.0` predecessor — same DRC-clean verdict, same LVS verdict, same
  device/net/pin counts, same mismatch categories (see each flow's own
  README for the record-pair comparison). No regression, so no upstream
  `klt` issue was filed for this pass. **As of 2026-12-03** the "same build"
  property still holds across the wider list, at a newer build: all seven
  sub-block records the readouts above name, and the composed record, state
  `klt 0.6.0` and `open_pdks` `f6eeac7d` in their own Provenance blocks —
  the pin `layout/requirements.txt` has carried since its 2026-09-23 bump,
  by that file's own note — so the `0.5.0` in this bullet's narrative is
  history, not the current pin.

**What the composed top level is actually built from, machine-checked** (added
2026-09-18). The seven readouts above are recomputed from each sub-block flow's
*current* record. §4's two sign-off-bar rows and its Area row are graded on a
different artefact — the *composed* record `layout/sar-adc-top/reports/LATEST`
resolves to — and nothing tied the two together.
[`layout/sar-adc-top/bin/run-flow.sh`](../../layout/sar-adc-top/bin/run-flow.sh)
resolves each sub-block's `reports/LATEST` at run time and copies that flow's
top-cell GDS in as `<block>.gds`; which record it took is not recorded anywhere
afterwards, because `klt gen-compose`'s `compose.json` names each block's offset
and bounding box but carries no provenance for the geometry it composed (filed
generically upstream as
[`2AMLogic/klayout-tools#2065`](https://github.com/2AMLogic/klayout-tools/issues/2065)).
So a sub-block could be re-run, its readout above advance, and §4 keep grading a
composition of the superseded geometry — with every other check in the
[citation gate](check_proposal_citations.py) green, because each of those
grades a claim against the record it cites and none of them looks at that
record's inputs.

That was this tree's state on 2026-09-18 (morning): the re-run described in
the bullet above happened on 2026-09-17, while the composition `reports/LATEST`
then resolved to had been built on 2026-09-15. **Issue #326's re-composition
(2026-09-18) cleared it** — that pass re-ran
[`layout/sar-adc-top/bin/run-flow.sh`](../../layout/sar-adc-top/bin/run-flow.sh),
which resolves every sub-block's `reports/LATEST` at run time, so every
input is current by construction (the mechanism this paragraph predicted
would clear them, exercised rather than argued) — and still is after issue
#401's re-composition changed *which* sub-blocks there are. Check 14 states each composed
input's provenance, recomputed per CI run by fingerprinting the embedded copy
against every record of the named flow (`--stats` prints these, so a
re-composition is pasted back rather than hand-transcribed):

> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `cdac_array.gds` that reproduces **1** record of `layout/cdac-array/`,
> newest `20261027-193302-4433671f`, while `reports/LATEST` there names
> `20261027-193302-4433671f`: **current**.
> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `sampling_frontend.gds` that reproduces **2** records of
> `layout/sampling-frontend/`, newest `20261203-015110-2ebfc40f`, while
> `reports/LATEST` there names `20261203-015110-2ebfc40f`: **current**.
> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `comparator.gds` that reproduces **2** records of
> `layout/comparator/`, newest `20261203-015020-2ebfc40f`, while
> `reports/LATEST` there names `20261203-015020-2ebfc40f`: **current**.
> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `sar_sequencer.gds` that reproduces **4** records of `layout/sar-sequencer/`,
> newest `20261021-104530-ddc1d72`, while `reports/LATEST` there names
> `20261021-104530-ddc1d72`: **current**.
> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `top_glue.gds` that reproduces **4** records of `layout/top-glue/`, newest
> `20261021-104637-ddc1d72`, while `reports/LATEST` there names
> `20261021-104637-ddc1d72`: **current**.
> - the composition on `layout/sar-adc-top/reports/LATEST` embeds a
> `halflsb_offset.gds` that reproduces **2** records of
> `layout/halflsb-offset/`, newest `20261203-015130-2ebfc40f`, while
> `reports/LATEST` there names `20261203-015130-2ebfc40f`: **current**.

**Updated 2026-12-03 (issue #1162): three of the six lines above moved, and none
changed its closing word.** `sampling_frontend.gds`, `comparator.gds` and
`halflsb_offset.gds` each now reproduce **2** records of their flow instead of
**1**, because that issue re-ran those three sub-block flows (and the `wells`
flow, which the top level does not compose) after the #1161 stage-helper
refactor and moved each `reports/LATEST` to the new record; each embedded copy
is byte-identical to the October 27 one, so it reproduces both records and
each line's verdict stays `current`. The lines are restated from `--stats`;
`cdac_array.gds`, `sar_sequencer.gds` and `top_glue.gds` did not move.

**Updated 2026-10-01 (issue #401): the fifth line above used to name
`seln_inverters.gds`, and there are now six.** The composition no longer embeds
the DR-008-superseded inverter bank at all; it embeds `top_glue.gds` and
`halflsb_offset.gds`, the two macros `design/sar_adc_top.spice`'s own top level
specifies — on the same mechanism the paragraph above describes,
`run-flow.sh` resolving every sub-block's `reports/LATEST` at run time — and
check 14 enforces the census in both directions, so a composition that silently
dropped one, or kept the retired one, fails CI rather than reading as five tidy
lines.

**Two inputs went SUPERSEDED on 2026-10-01 (issue #498) and were closed out the
same day (issue #501) — the whole round trip is this mechanism working.** #498
carried
[DR-019](../../spec/decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md)'s
grid-legal `C_u` resize through `design/` and re-ran the two sub-block flows that
draw the MiM unit cap — `layout/cdac-array/` (`reports/LATEST` →
`20261001-133221-7487784`) and `layout/halflsb-offset/` (→
`20261001-084713-79abbf8`) — **without** re-composing the top level in the same
pass, deliberately: re-composing cascades into this assembly's own record,
`signoff/block-manifest.json`'s pinned citations and §4's two sign-off-bar rows,
all of which grade a different artefact than the resize touches. Check 14 said
**superseded** on exactly those two lines for the hours in between — which is
what it exists for — and #501 then re-ran
[`layout/sar-adc-top/bin/run-flow.sh`](../../layout/sar-adc-top/bin/run-flow.sh),
minting `20261001-211249-1ca34e6`, so both lines above read **current** again
and no §4 row grades a composition of the pre-DR-019 1.898 µm plate.

**What that re-composition moved, measured artefact-against-artefact rather
than inferred from the resize's intent** (`20261001-211249-1ca34e6` vs. the
`20261001-022205-455b772` it supersedes):

- **`capm` area +7.793 µm²**, 17085.807 → 17093.600 µm² at an unchanged 1034
  shapes — exactly 1026 × (1.900² − 1.898²), the resize and nothing else.
  (1.898 µm, not 1.8988 µm, is what the pre-resize drawing reached on the
  database grid; that is why DR-019 exists.) `met3` moves +0.023 µm²; `via3`,
  `met4`, `via4` and `met5` are identical shape for shape.
- **The composed `bbox_um` does not move, field by field**: `x0` −30.25, `y0`
  −161.6, `x1` 260.25, `y1` 224.6 on both records, i.e. 290.500 × 386.200 µm =
  112191.100 µm². §4's **Area** row is therefore re-pointed, not restated — a
  2 nm per-plate growth inside `cdac_array` does not reach the composition's
  extent, which had to be checked rather than assumed.
- **Not one LVS field moves**: still `mismatch` at **67** mismatches / **66**
  errors, the same four categories (`device.unmatched` 49, `net.merged` 9,
  `net.split` 8, `topology.flattened` 1), the same 1095/1095/**1046** devices,
  554/555/**519** nets and 21/22/22 pins — and the entry list is identical
  entry-for-entry, not merely equal in count. The resize moves no mismatch
  category, and klayout-tools#1878 remains the sole blocker. DRC stays clean at
  0 violations.
- **The extraction does see the resize**, which is what makes the immobility
  above evidence rather than a null result: all 1026 unit caps go from 3.602404
  µm² / 8.647288 fF to 3.610000 µm² / 8.664 fF per plate, matching the figure
  `layout/cdac-array/reports/20261001-133221-7487784` derives from the drawn
  plate.
- `bin/check-composition-parity.py` (and its negative control) passed before
  the record was minted, as the flow's hard gate requires, and `klt erc` was
  re-run on the new GDS (`erc-reports/20261001-211722-1ca34e6`): still `clean`,
  0 findings, all four declared supplies at one island each. Two of 257 gate
  entries move, both by +2 × 10⁻⁵ µm² of cumulative met4 on the comparator's
  own differential inputs; both verdicts stay `pass_partial`.

Five things those lines state, each read out of the artefacts rather than
inferred:

- **"Current" means the flow's own pointer is among the records the embedded
  copy reproduces — not that it is the newest of them.** Those are different
  claims, and `layout/comparator/` is where they come apart: its
  `20260915-121226-1e90b14` record was minted *after* the
  `20260915-120705-1e90b14` its `reports/LATEST` names (a `klt 0.4.0` run from
  a different branch, where the pointer names the `klt 0.5.0` one), and both
  reproduce the composed copy. The input is current because the pointer
  matches; the newest match is reported alongside it rather than instead of
  it, so that discrepancy is visible rather than smoothed away.
- **Every input is current as of issue #501's re-composition
  (2026-10-01), as all six were as of issue #401's earlier that day and all
  five as of issue #326's (2026-09-18).** Two were
  **superseded** when this section was written the morning of that earlier day,
  both of them flows PR #327 re-ran: the composition then embedded
  `sar_sequencer` geometry from `20260905-191258-4c6c655` and `seln_inverters`
  geometry from `20260906-002022-a36e06f`, the `klt 0.4.0`-era
  records their own flows no longer point at. #326's re-run of
  `layout/sar-adc-top/bin/run-flow.sh` picked up both current pointers (and
  `layout/sampling-frontend/`'s own new `20260918-191227-935ce76`) by
  construction. `cdac_array`'s PR #327 re-run, by contrast, reproduced its
  predecessor exactly (which is why that input matches **2** records).
- **No §4 verdict moved when those two lines said superseded, and that was
  verified rather than assumed.** A layer-by-layer XOR of the embedded copy
  against each flow's current record — over every layer present in either
  file, using `klayout`'s own `Region` boolean, run once by hand on the
  2026-09-18 morning pass — was **empty for all five**. It needs the `klayout`
  Python module (`layout/bin/setup-venv.sh`), which is why it is a hand check
  rather than part of the gate:

  ```python
  # A = the composed copy, layout/sar-adc-top/reports/<stamp>/<cell>.gds
  # B = layout/<flow>/reports/<that flow's LATEST>/<cell>.gds
  import klayout.db as db
  la, lb = db.Layout(), db.Layout()
  la.read(A), lb.read(B)
  # By top cell, not by name: two of the five files name their top
  # `gen_compose_0` rather than after the block (`compose.json` records that).
  ca, cb = la.top_cell(), lb.top_cell()
  layers = {(i.layer, i.datatype) for i in
            [la.get_info(x) for x in la.layer_indexes()]
            + [lb.get_info(x) for x in lb.layer_indexes()]}
  for ln, dt in sorted(layers):
      xor = (db.Region(ca.begin_shapes_rec(la.layer(ln, dt)))
             ^ db.Region(cb.begin_shapes_rec(lb.layer(ln, dt))))
      assert xor.is_empty(), (ln, dt, xor.count(), xor.area())
  ```

  Run on that pass over all five inputs: XOR empty over 20 / 16 / 11 / 34 / 34
  layers for `cdac_array` / `sampling_frontend` / `comparator` /
  `sar_sequencer` / `seln_inverters` respectively.

  The two then-superseded inputs were byte-different from their successors but
  *geometrically identical* to them; what had moved is GDS element ordering,
  which a re-run of OpenROAD place-and-route (`layout/sar-sequencer/`,
  `layout/seln-inverters/`) does not reproduce bit-for-bit. So the composed
  GDS §4 graded was already the same geometry the current sub-block records
  hold, and neither the two sign-off-bar rows nor the Area row moved on that
  account — as #326's re-composition then confirmed directly: its DRC verdict,
  LVS verdict, device/net/pin counts and mismatch categories are all identical
  to the superseded record's.
- **The gate cannot make that XOR claim for itself**, which is why the stated
  readout is record identity rather than geometric equivalence: the always-on
  headless CI job installs no PDK and no `klayout` module. The fingerprint is
  exact on everything but the two GDS timestamp records, so it is
  conservative in the safe direction — it reports a re-ordered rebuild as
  **superseded** and asks for the XOR, rather than reporting a real input
  drift as current.
- **What cleared the two superseded lines was a re-composition, not an edit
  here** — as this bullet said it would have to be. #326's re-run of
  `layout/sar-adc-top/bin/run-flow.sh` (2026-09-18) picked up the current
  pointers by construction and the readout above is the recomputed result, not
  a hand-corrected one. This document compiles evidence and does not mint
  layout records, so a future drift here is likewise cleared by re-running
  that flow, never by re-typing these lines.

**Top-level assembly has since landed (PR #174, merged
2026-09-06T04:46:23Z), partially closing that gap.** A composed, routed
`sar_adc_top.gds` now exists at
[`layout/sar-adc-top/reports/20260906-043420-662a84d/sar_adc_top.gds`](../../layout/sar-adc-top/reports/20260906-043420-662a84d/),
placing all five sub-block layouts
(`sampling_frontend`/`cdac_array`/`comparator`/`sar_sequencer`/
`seln_inverters`) via `klt gen-compose` and hand-routing every net
`design/sar_adc_top.sch` calls for via `klt draw`:

- **`klt drc`**: **clean, 0 violations**, on the fully composed top-level
  layout ([`drc.json`](../../layout/sar-adc-top/reports/20260906-043420-662a84d/drc.json)).
- **Connectivity**: verified net-by-net against the intended interconnect via
  an unfiltered `klt extract` (no declared-pin restriction) — every one of
  this design's top-level nets extracts as its own distinct, correctly-scoped
  node with the intended cross-sub-block membership; see the record's own
  connectivity table
  ([`record.md`](../../layout/sar-adc-top/reports/20260906-043420-662a84d/record.md)).
  One row (`CLK`) shows three separate extracted net-name strings rather than
  a single match, which reads as a discrepancy in that table alone — but per
  `layout/sar-adc-top/README.md`'s "LVS pin declaration blocker" section this
  is a net-naming artifact of two sub-blocks' independently-synthesized
  standard-cell macros reusing generic internal labels (`A`/`X`), not a real
  electrical short or open; the true `CLK` net's device count is verified
  separately and correctly in that same investigation.
- **`klt erc` (power delivery, structural)**: **all four declared supplies
  now pass the continuity check; the checklist item as a whole is still
  unmet.** The connectivity bullet above is a *signal*-net check: its net list
  is this design's top-level ports plus `VDD`/`VREFP`/`VREFN`, and it never
  included the standard-cell macros' own `VPWR`/`VGND` rails, so it neither
  confirmed nor contradicted them. A `klt erc` supply run grades exactly that
  question. Its **first** run
  ([`erc-reports/20260923-143401-1ee4ba8/record.md`](../../layout/sar-adc-top/erc-reports/20260923-143401-1ee4ba8/record.md),
  issue #344) found a real gap: `VDD` and `GND` each at exactly one electrical
  island, but `VPWR` and `VGND` each at **two** disconnected islands —
  `sar_sequencer`'s and (as the digital glue macro then was)
  `seln_inverters`' own self-contained rails, neither
  reaching a top-level supply, corroborated independently by that layout
  record's `lvs.json` `net_correspondence` (`VPB|VPWR` ↔ `VPWR_SEQ`,
  `VPB|VPWR$1` ↔ `VPWR_SELN`). It was not tuned away; issue #355 fixed the
  **layout** (the supply spec's *graded* fields — `stackup`, `vias`, `nets[]`,
  `ties_disclosure.kind` — hashed identically across every continuity-only run
  from #344 through #501, `7f48fd89…`; issue #364 refreshed the spec's prose
  comments three times — once before and once after issue #377 drew an analog
  ground mesh, and a third time to correct two GDS-specific shape counts a
  later Judge round found still described the superseded pre-mesh run — which
  moved the whole-file hash and nothing the tool read; #677 then moved the
  graded spec on purpose to `36ade38f…` when retiring `ties_disclosure` and
  adding `ties[]`, #685 moved `erc-supply-spec.graded.json` to `sha256:7053bf86…`
  with `81/4` well selectors, and #684 / DR-024 moved it to `sha256:47f37718…`,
  shared by #708). #1323 then moved
  it to `sha256:0ce5a604…` by adding the two substrate ties. The current run,
  [`erc-reports/20261225-094321-217c6f19/record.md`](../../layout/sar-adc-top/erc-reports/20261225-094321-217c6f19/record.md)
  (#1323, `klt 0.8.0`), grades `reports/LATEST`
  (`20261203-015327-2ebfc40f`, `sha256:7f768bb1…`) and reports `erc_status:
  clean` with 0 findings. The earlier run,
  [`erc-reports/20261021-104830-ddc1d72/record.md`](../../layout/sar-adc-top/erc-reports/20261021-104830-ddc1d72/record.md)
  (#708), graded `reports/20261021-104809-ddc1d72/sar_adc_top.gds`
  (`sha256:a2b58035…`). Its predecessor,
  [`erc-reports/20261018-005757-5d07fe65/record.md`](../../layout/sar-adc-top/erc-reports/20261018-005757-5d07fe65/record.md)
  (#684), graded the `20261001-211249-1ca34e6` GDS (`sha256:9d7c1a4c…`).
  The layout-generation records give the `open_pdks` pins as `c6d73a3`
  for the #684 input and `f6eeac7` for the #708 input. Both ERC runs used
  the same built-in deck (`sha256:f8f2c3f4…`) and graded spec. Both reported
  `erc_status: clean` with 0 findings.

  In #684, DR-024 declared the two boosted-side n-well ties to `BOOST_P` and
  `BOOST_N`. On the same GDS,
  [#685](../../layout/sar-adc-top/erc-reports/20261017-225729-4bb47e17/record.md)
  had used the standard-cell marker `81/4` to separate the VPWR and VDD
  wells on klt 0.7.0, leaving two `erc.missing_tie` findings.
  [#677](../../layout/sar-adc-top/erc-reports/20261017-193237-9522693e/record.md)
  first computed `erc.missing_tie` after klt 0.6.0 fixed klayout-tools#2169.
  It dropped the `tool_limitation` disclosure, declared n-well `ties[]`, and
  found 28 missing ties on that GDS with no false `erc.supply_short`.
  The last continuity-only run was
  [`erc-reports/20261001-211722-1ca34e6/record.md`](../../layout/sar-adc-top/erc-reports/20261001-211722-1ca34e6/record.md)
  (issue #501, the fourth record in this chain graded on *different geometry*
  rather than on re-minted prose — the composition now embeds DR-019's resized
  `cdac_array`/`halflsb_offset`, which grows this layout's `capm` by 7.793 µm²
  across 1026 unit plates and moves exactly two of the 257 gate entries'
  antenna numbers, both by 2 × 10⁻⁵ µm² of cumulative met4 on the comparator's
  own differential inputs, both still `pass_partial`) — which supersedes
  `20261001-022622-455b772`
  (issue #401, the third such record and by far the largest such change — the
  composition then began placing `top_glue` and `halflsb_offset` instead of the
  DR-008-superseded `seln_inverters` bank, and all four declared supplies gained
  a new consumer in DR-009's offset network, two of them through a single via4
  cut off a 1.6 µm met5 rail with the two taps 1.6 µm apart in x),
  `20260926-184830-e1176e3`
  (issue #465, every via2/via3 in the four decoupling ties widened to a 2×2
  array of four cuts, editing a series element in three of the four declared
  supplies' own drawn paths),
  `20260926-081822-203cca3` (issue #440, the first such record: it placed
  DR-017's two per-domain decoupling capacitors, so each of the four declared
  supplies gained drawn conductor),
  `20260925-044420-f039594` (issue #364's third prose re-mint),
  `20260925-011943-f981dc9` (issue #364's second prose
  re-mint), `20260924-234116-66dca3c` (issue #377's analog ground mesh),
  `20260924-214731-b323061` (issue #362's analog ground pad), and
  [`20260924-190825-f3622fc`](../../layout/sar-adc-top/erc-reports/20260924-190825-f3622fc/record.md)
  (issue #355). #401 raised the gate-net count from 210 to 257 and the
  ablated-mesh island count from 2 to 3. The new island was
  `halflsb_offset`'s own ground terminal. #501 retained the 257 gate nets and
  the three ablated islands at the same bounding boxes.
  #344 reported `erc_status: violations` with two continuity findings, one
  each for `VPWR` and `VGND`. From #355 through #501, all four supplies had
  one island each and every run reported `erc_status: clean`, 0 findings.
  From #344 through #501 the spec omitted `ties[]`, so ERC did not check for
  missing ties. The checklist item also requires a tie check with zero
  `erc.missing_tie` findings. #677
  (`20261017-193237-9522693e`) then declared two unselected n-well `ties[]` and
  reported `erc_status: violations` with 28 `erc.missing_tie` (26 distinct
  wells, 2 with no tap on either rail), #685 (on `klt 0.7.0` with drawn marker
  `81/4` well selectors) reported 2 findings, and #684 (DR-024) and #708
  (`20261021-104830-ddc1d72`) declare all four n-well `ties[]`
  entries (`nwell_tap_vpwr` by drawn marker `81/4`, plus `nwell_tap_vdd`,
  `nwell_tap_boost_p` and `nwell_tap_boost_n` under `checked_by_well_assertion`)
  and report `erc_status: clean`, 0 findings (0 `skipped`, 0 `inapplicable`).
  The #1323 run adds `substrate_tap_gnd` and `substrate_tap_vgnd` and reports
  no `erc.missing_tie`. Two caveats keep the item open: (i) a substrate pass
  means only that at least one qualifying tap in the substrate region reaches
  the net, not that every tap or NMOS body does; and (ii)
  `signoff/block-manifest.json` item 11 still pins #677's
  `20261017-193237-9522693e/erc.json` beside
  `reports/20261001-211249-1ca34e6/lvs.json` (`mismatch`), so
  `signoff/t1-report.json` still renders both item-11 rows `unmet` /
  `check_failed`. See §7 item 9.
- **`klt lvs`**: **still reports a mismatch** — not from a routing defect,
  but because no available `klt extract` declared-pin mechanism
  (`--top-cell-pins`/`--pins`/`--def-pins`) reproducibly promotes exactly
  this design's own intended 19-port top-level interface once composed from
  five independently-labeled sub-blocks with no governing top-level DEF (two
  of the five are placed-and-routed standard-cell macros carrying their own
  internal, generic net labels that collide with this design's own ports
  once flattened for extraction: layout=867/reference=867 devices,
  matched=812, 23 pins promoted against an expected 19). Filed generically
  at [klayout-tools#1513](https://github.com/2AMLogic/klayout-tools/issues/1513)
  per this repo's friction protocol — the same class of gap
  klayout-tools#1385/#1390 already fixed for a single placed-and-routed
  macro, recurring one composition level up. **Update this pass**:
  klayout-tools#1513 **closed** 2026-09-06T06:45:36Z, fixed by
  klayout-tools#1515 (merged the same minute) adding `--pin-source-cells`, a
  new `klt extract`/`klt lvs` mechanism that resolves a composed assembly's
  top-level ports by physical label position rather than string matching —
  exactly this gap. **Not yet consumable**: PyPI's `klayout-tools` package
  still tops out at 0.4.0 (`pip index versions klayout-tools` /
  `pypi.org/pypi/klayout-tools/json`, checked 2026-09-06), the same version
  already pinned in `layout/requirements.txt` — the fix is merged to
  `klayout-tools`'s `main` but has not been cut into a release yet.

**#103 itself was open and blocked at that pass** — the Curator's 2026-09-06
dependency re-check confirmed the block reason changed from "no assembly
exists" to "assembly exists, DRC-clean and connectivity-verified, but an
automated LVS **match** verdict is blocked on the upstream klayout-tools#1513
pin-declaration gap," and no post-layout PVT re-simulation of the assembled
top level has been run. The upstream gap itself has since closed (fixed,
unreleased — see above), narrowing the block reason one step further to
"waiting on a `klayout-tools` release newer than the pinned 0.4.0," not an
open upstream question. This narrows, but does not close, the single
largest gap between this design and the brief's sign-off bar (§4, §7).

**Update this pass (2026-09-06)**: the composed layout above has since been
re-verified against a real geometry change, not just re-stated. Issue #175
(DR-004 Amendment A, §7 Item 3) changed `design/comparator.sch`'s device
count (9 → 11), which invalidated `layout/comparator/`'s own LVS match;
issue #180 closed via PR #188 (merged 2026-09-06T12:27:03Z), re-drawing that
sub-block against the amended topology and re-establishing its own LVS
match, then re-running `layout/sar-adc-top/`'s full flow against the updated
geometry. The outcome is unchanged in kind, restated with fresh numbers: DRC
stays clean, connectivity stays independently verified correct, and `klt
lvs` still mismatches for the identical upstream reason (now
layout=869/reference=869 devices, matched=794, 23 pins promoted vs. 19
expected — the small count shift from 867/867/812 tracks the comparator's
own +2-device change, not a new or different defect). See
[`layout/sar-adc-top/reports/20260906-101939-1250ff4/record.md`](../../layout/sar-adc-top/reports/20260906-101939-1250ff4/record.md)
(`reports/LATEST`), which supersedes the `20260906-043420-662a84d` record
cited above for the pre-#180 geometry. §4's rows below now cite this newer
record.

**Update this pass (2026-09-07)**: the klayout-tools#1513 pin-declaration
blocker described above is now resolved, not merely fixed-upstream-but-
unreleased. PR #227 found that this flow's own routing cell was named the
generic `ROUTE`, colliding with `comparator`'s and `sampling_frontend`'s own
internal `ROUTE` cells once all five sub-block GDS files are composed —
exactly what was defeating pin-declaration by physical position. Renaming
this flow's routing cell to a globally-unique `SAR_ADC_TOP_ROUTE` and
signing off with `klt lvs --pin-source-cells route__SAR_ADC_TOP_ROUTE`
(built against klayout-tools commit `2313dd0`, i.e. klayout-tools#1515,
via a `SAR_ADC_TOP_KLT` override — `--pin-source-cells` still predates the
PyPI-pinned `0.4.0`) reaches an exact 19/19/19 promoted/reference/matched
top-level pin correspondence for the first time. `klt lvs` itself still
does not reach a clean device-level match: with the pin gap gone, a second,
distinct gap surfaced — `klt lvs`'s `options.combine_devices` is a single
flag applied to the whole flattened netlist, with no per-subcircuit
scoping, and three of the five sub-blocks (comparator, sar_sequencer,
seln_inverters) need it `true` while the other two (cdac_array,
sampling_frontend) need it `false` — no single top-level setting satisfies
every sub-block's own already-verified requirement at once (devices:
layout=869/reference=869, matched=794 — unchanged from the prior record,
since the same 869/869 flattened netlist is being compared, only the pin
promotion changed). Filed generically at
[klayout-tools#1552](https://github.com/2AMLogic/klayout-tools/issues/1552)
per this repo's friction protocol. That issue has since closed too, fixed
by klayout-tools#1556 (commit `5598e540`) — but like klayout-tools#1515
before it, the fix has not reached a published release: `klayout-tools` is
still at `v0.4.0` on both PyPI and the upstream repo's own tags, predating
both fixes — **no longer true as of 2026-09-15, see the second update
below**. See
[`layout/sar-adc-top/reports/20260907-110058-a546200/record.md`](../../layout/sar-adc-top/reports/20260907-110058-a546200/record.md)
(`reports/LATEST` when this paragraph was written — **itself superseded
since 2026-09-08, see the first update below**), which supersedes the
`20260906-101939-1250ff4` record above.

**Update (2026-09-15), citation freshness — this paragraph and §4's Area
row were one record stale.** `layout/sar-adc-top/reports/LATEST` read
`20260908-072857-80df05e` from 2026-09-08 until PR #275 landed later on
2026-09-15 (it now reads `20260915-213439-bf2256f`; see the third update
below): the post-#236 re-run made by
issue #245 (PR #249), already cited in §4's sample-rate row and §7 Item 1's
own 2026-09-08 update but never propagated here or to the Area row. The
substantive readouts are unchanged, verified by comparing the two records'
artefacts directly rather than assumed from the re-run's intent:

- `compose.json` is **byte-identical** between the two records (`cmp`) — so
  the Area row's bounding box did not move;
- `drc.json` reports `violations: []` in both (the only differences are the
  absolute GDS path and its `content_hash`);
- `lvs.json`'s aggregate verdict fields are identical — `status:
  "mismatch"`, `mismatch_count: 98`, `error_count: 97`, `category_counts:
  {device.unmatched: 75, net.merged: 12, net.split: 10,
  topology.flattened: 1}`. The two files differ only in artefact SHA-256s
  and in anonymous / ordering-dependent net labels (`\$412` → `\$413`,
  `CDAC.P0` ↔ `CDAC.N_TERM`, …), not in any count or category.

This paragraph and §4's Area row cite `20260908-072857-80df05e` as of that
update; §4's two sign-off-bar rows are re-pointed by a separate increment
(see §7 Item 1 for why they are not touched here). **All three citations
have since moved again** — PR #275's merged `v0.5.0` rebuild
(`20260915-213439-bf2256f`) is now `reports/LATEST`; see the third update
below and §7 Item 1.

**Update (2026-09-15), the awaited release has published.**
`2AMLogic/klayout-tools` `v0.5.0` published at 2026-09-15T02:19:49Z (GitHub
Release and PyPI), carrying all three of the commits this paragraph's
blocker chain named as outstanding. The evidence, the ancestry check, and
#103's own resulting label change are recorded once in §7 Item 1 rather
than re-derived here; this note exists so that the "still at `v0.4.0`"
sentence above is not read as current.

**Update (2026-09-15, later), the `v0.5.0` rebuild has landed and
`reports/LATEST` has moved.** #103's PR #275 (merged 2026-09-15T22:00:46Z)
re-ran the whole top-level flow on the officially pinned
`klayout-tools==0.5.0`, minting
[`layout/sar-adc-top/reports/20260915-213439-bf2256f/record.md`](../../layout/sar-adc-top/reports/20260915-213439-bf2256f/record.md),
which `layout/sar-adc-top/reports/LATEST` now resolves to. `klt drc` stays
clean (`violations: []`) and the unfiltered connectivity check is unchanged,
but `klt lvs`'s device-level mismatch did **not** clear — it moved from 98
to 124, root-caused to two newly filed upstream gaps (klayout-tools#1876,
klayout-tools#1878). §4's Area row and its two sign-off-bar rows all cite
this record; the full trace, including why the count regressed, is recorded
once in §7 Item 1 rather than re-derived here. **No §4 verdict moves as a
result of this citation move.**

**Update (2026-09-16), the #1876 regression is neutralised and
`reports/LATEST` has moved twice more.** Two further partial increments on
#103 landed after the paragraph above was written, both `Part of #103`, not
`Closes`: PR #287 (merged 2026-09-15T23:27:08Z) found klayout-tools#1876's
regression is recoverable **locally** (`klt extract` still states every
device's class in its own per-instance provenance comment; a new
`layout/sar-adc-top/bin/restore-cap-device-class.py` restores it onto the
`C` card before the LVS request), re-running the flow on the identical
composed GDS and reproducing the **pre-0.5.0 98-mismatch / 412-matched-net**
baseline exactly (`device.unmatched` back to 75, the spurious
capacitor-class `topology: 2` category gone) —
[`layout/sar-adc-top/reports/20260915-222624-10afb15/record.md`](../../layout/sar-adc-top/reports/20260915-222624-10afb15/record.md).
PR #290 (merged 2026-09-16T00:02:07Z) then *measured, but did not adopt*, a
fourth LVS shape — `--abstract-cells` black-boxing three of the five
sub-blocks (the ones whose `combine_devices` needs conflict with the other
two, klayout-tools#1878's own root cause) plus a matching hollowed
reference — which narrows the same composed GDS to **6 mismatches**
(`device.unmatched: 3`), but traces all 6 to a new, distinct upstream defect
(a label-less 4th `cdac_array` port that `--abstract-cells` silently drops,
corrupting unrelated net names), filed generically as
[klayout-tools#1911](https://github.com/2AMLogic/klayout-tools/issues/1911)
and *not* adopted for signoff pending independent confirmation the
corruption is cosmetic — `run-flow.sh` is unchanged and keeps using the
audited 98-mismatch/412-matched-net compare as the recorded attempt. Both
increments are folded into one record,
[`layout/sar-adc-top/reports/20260915-234004-76f48b9/record.md`](../../layout/sar-adc-top/reports/20260915-234004-76f48b9/record.md)
(superseded on 2026-09-18 by issue #326's minimum-area re-composition,
[`layout/sar-adc-top/reports/20260918-191315-935ce76/record.md`](../../layout/sar-adc-top/reports/20260918-191315-935ce76/record.md),
and in turn on 2026-09-19 by this issue's own `--abstract-cells` ablation-probe
re-run,
[`layout/sar-adc-top/reports/20260919-050355-fb11617/record.md`](../../layout/sar-adc-top/reports/20260919-050355-fb11617/record.md),
and on 2026-09-23 by issue #103's `klayout-tools==0.6.0` pin-bump re-run,
[`layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md`](../../layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md),
and on 2026-09-24 by issue #355's digital supply-rail tie, then by issue
#362's analog ground pad
([`layout/sar-adc-top/reports/20260924-214710-b323061/record.md`](../../layout/sar-adc-top/reports/20260924-214710-b323061/record.md)),
and finally by issue #377's analog ground mesh,
[`layout/sar-adc-top/reports/20260924-234053-66dca3c/record.md`](../../layout/sar-adc-top/reports/20260924-234053-66dca3c/record.md),
and on 2026-09-26 by issue #440's placement of DR-017's two per-domain
decoupling capacitors,
[`layout/sar-adc-top/reports/20260926-081248-203cca3/record.md`](../../layout/sar-adc-top/reports/20260926-081248-203cca3/record.md),
and later the same day by issue #465's 2×2 via arrays at those four
decoupling ties,
[`layout/sar-adc-top/reports/20260926-184816-e1176e3/record.md`](../../layout/sar-adc-top/reports/20260926-184816-e1176e3/record.md)
— which moves **no** DRC or LVS number at all
(clean at 0 violations, still 89 mismatches in the same four categories,
871/871/804 devices, 21/22/22 pins, the same composed bounding box): it lowers
the ties' own measured series resistance from 13.837/13.448 Ω per domain to
**7.172/6.863 Ω** (`decap-ties.json`), which no verdict in this flow can see,
which is exactly why the change rests on a `sim/` record instead
(`sim/supply-impedance-sensitivity/records/20260926-183200-e8fa47c.md`,
issue #465) — and on 2026-10-01 by issue #401's re-composition of the top level
against the current schematic,
[`layout/sar-adc-top/reports/20261001-022205-455b772/record.md`](../../layout/sar-adc-top/reports/20261001-022205-455b772/record.md),
since re-composed later the same day by issue #501 against DR-019's resized
`cdac_array`/`halflsb_offset` as
[`layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md`](../../layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md),
whose every DRC/LVS field and whose composed bounding box are identical to
#401's, and re-measured on 2026-10-03 by #103 (PR #534) on an unreleased
`klt 0.6.0+g65b1b4d9b6e6` build as
[`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `sar_adc_top.gds` is byte-identical to that record's, its `record.md` differs from that record's only in the record-stamp and repo-commit lines, and its `compose.json` `bbox_um` is unchanged), superseding [`layout/sar-adc-top/reports/20261027-193335-4433671f/record.md`](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`: issue #738's 2026-10-27 met2-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `record.md` differs from that record's only in the repo-commit line and the DR-009 dummy-load wire areas (`COMP_OUT` 258.271 → 258.286 µm², `OUTN_NC` 241.379 → 241.394 µm², imbalance 6.5% in both), and its `compose.json` `bbox_um` is unchanged; this pass did not investigate what moves the wire areas), superseding [`layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md`](../../layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins, the same four mismatch categories and the same composed `bbox_um` as the record it supersedes; the one difference in the LVS summary is that the `device.geometry_not_compared` warning is absent, 68 → 67. The record it supersedes and the one before it carry the unreleased `klt 0.6.0+g65b1b4d9b6e6` build string and this one carries `0.6.0`, and the pad geometry also changed, so two things differ and the absence is not attributed to either; issue #733 did not investigate it), superseding [`layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md`](../../layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md),
formerly `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts and composed `bbox_um` are identical to [`layout/sar-adc-top/reports/20261003-041400-571f036/record.md`](../../layout/sar-adc-top/reports/20261003-041400-571f036/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record): the same composition and composed bounding box,
DRC still clean at 0 violations (now including that build's `*.ongrid.1`
rules, after `HALFLSB_OFFSET`'s x origin was snapped 1 nm onto the 0.005 µm
grid), the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins,
and the same 66 errors entry for entry — its 68 mismatches are the 67 below
plus one new `device.geometry_not_compared` warning that build emits for the
MiM capacitor class (§7 Item 1's 2026-10-03 (later) update). #401's hop is
the first that changes *what is composed*
rather than how an already-composed net is drawn: `layout/top-glue/`'s 33
`sky130_fd_sc_hd` cells and `layout/halflsb-offset/`'s 8 `sky130_fd_pr`
primitives replace the DR-008-superseded `seln_inverters` bank, so both sides of
the compare grow (871 → **1095** devices each, 804 → **1046** matched, 443/444 →
**554/555** nets with **519** matched) and the verdict *improves* without
clearing (89 → **67** mismatches, in the same four categories; DRC still clean at
0 violations; pins still 21/22/22; the composed box grows for the first time
since #326, 280.450 × 385.500 → **290.500 × 386.200** µm, because the glue and
its routing are new silicon rather than a re-draw). What it does NOT do is close
klayout-tools#1878 — see §7 Item 1's own 2026-10-01 entry for why the two are
independent, and why a verdict that still says `mismatch` is nonetheless worth
far more than the one it replaces — every hop up to and including 2026-09-23 at an
identical DRC/LVS verdict, identical device/net/pin counts and identical
mismatch categories; the 2026-09-24 hops the first that move them at all, in
the improving direction (`20260924-190817-f3622fc`, issue #355: 19/19/19 →
21/21/21 pins, 98 → 88 mismatches, 794 → 803 devices matched — two new
top-level digital supply pins, and each digital rail one net instead of two;
then `20260924-214710-b323061`, issue #362's analog ground pad, which moved
the pin triple once more, to the 21/22/22 the current record still carries);
and the 2026-09-26 hop the second event to move a count, and the first to move
one by *adding devices* rather than by tying nets (869 → **871** devices on
each side, 803 → **804** matched, 88 → **89** mismatches, the single added
entry being one further `device.unmatched` — see the sign-off-bar readout in
§4, which states the current numbers and, one paragraph below it, this hop's
mechanism); `compose.json`'s
top-level `bbox_um` was in turn byte-identical to `20260915-213439-bf2256f`'s,
verified directly, moved by 0.05 µm in x0 only at the #326 re-composition,
where the external `VDD` pin's own met4 landing pad widened, and is
byte-identical again across the 2026-09-19 re-run), which §4's Area
row and its two sign-off-bar rows are re-pointed onto below. **No §4 verdict moves**: DRC/LVS-clean GDS
stays UNMET/BLOCKED (67 mismatches on the current record, `20261203-015327-2ebfc40f` — 66 errors and one
warning, same on `20261027-193335-4433671f` and `20261027-183429-b96026c2` — 68 on `20261003-041400-571f036` and on `20261021-104926-ddc1d72` (66 errors and two warnings), 67 on `20261001-211249-1ca34e6` and on #401's record before it, 89 on the two
2026-09-26 records, 88 on each of the three 2026-09-24 records and 98 on every record
from `20260915-234004-76f48b9` through 2026-09-23 — better than the 124 this paragraph once
cited, but still not clean), and post-layout PVT stays
UNMET (still no extraction-based re-sim at any corner). #103 itself was
re-blocked at that pass, now specifically on
klayout-tools#1878 (with #1911 as a further, not-yet-actionable open item).

**Update (2026-09-16, later), klayout-tools#1876 and #1878 have both
since closed upstream — one via a real fix, the other confirming a dead
end, neither in a published release yet.** Re-verified live against
`2AMLogic/klayout-tools` this pass (not assumed from #103's own
dependency-recheck comment, though it independently reports the same
facts): `klayout-tools#1876` closed 2026-09-16T03:44:54Z
(`stateReason: COMPLETED`) via
[klayout-tools#1921](https://github.com/2AMLogic/klayout-tools/pull/1921)
("fix: recover capacitor device class across bare-C-card SPICE round
trip", merged 2026-09-16T03:44:53Z, commit `c5438290`) — a genuine
`src/klayout_tools/lvs.py` behavior change, not a docs edit.
`klayout-tools#1878` closed 2026-09-16T03:43:13Z (`stateReason:
COMPLETED`) via
[klayout-tools#1924](https://github.com/2AMLogic/klayout-tools/pull/1924)
("docs(lvs): sharpen `combine_devices_per_circuit` no-op caveat for `klt
extract` composed netlists") — **documentation-only, no code change**;
its own body states this explicitly, and the Curator enhancement that
scoped #1878 before Champion approval confirmed no open klayout-tools
issue tracks giving `klt extract` a real hierarchical (per-macro
subcircuit) output mode, which is what `combine_devices_per_circuit`
would actually need to help this flow's composed netlist. So #1878's
closure resolves a *documentation* gap (the caveat is now written down
correctly) while leaving the *capability* gap it describes — the one
this item's blocker chain depends on — open and, as of this pass,
untracked by any single open klayout-tools issue. Neither fix is
reachable from a published release: `klayout-tools`'s latest tag is
still `v0.5.0` (`6bf56109`), and `gh api
repos/2AMLogic/klayout-tools/compare/v0.5.0...c5438290` reports
`status: "ahead", ahead_by: 48, behind_by: 0` — i.e. `c5438290` is 48
commits ahead of the `v0.5.0` tag, not contained in it.
`klayout-tools#1911` (§ above) remains **OPEN**, independently
reconfirmed this pass. **#103 itself was still blocked at that pass** — its own
2026-09-16T03:53:30Z dependency re-check (the most recent comment on that
issue as of this pass) reaches the identical conclusion and restates the
blocking condition as "a merged-but-unreleased fix for the
capacitor-identity gap [#1876], plus a still-open gap on the alternate
`--abstract-cells` path [#1911]" — this repo's own established practice
(set by #103's PR #275) is to wait for an official release rather than
pin to an unreleased commit or reintroduce an env-var override. **No §4
verdict moves**: DRC/LVS-clean GDS stays UNMET/BLOCKED and post-layout
PVT stays UNMET, unchanged from the paragraph above — this update only
corrects the tracking-issue-status claim ("klayout-tools#1878 ... open")
that paragraph made, which is now stale.

**Update (2026-09-16, yet later): `klayout-tools#1911` has since closed
too, via a genuine code fix — the third and last of this item's three
tracked upstream gaps to close.** Re-verified live:
`gh issue view 1911 --repo 2AMLogic/klayout-tools` reports
`state: CLOSED`, `closedAt: 2026-09-16T09:50:34Z`, closed by
[klayout-tools#1934](https://github.com/2AMLogic/klayout-tools/pull/1934)
("fix(extract): stop `--abstract-cells` from corrupting unrelated net
names"), merged 2026-09-16T09:50:33Z, commit `ad3f8363` — a genuine
`extract_abstract.py`/`extract.py` behavior fix (captures each abstracted
cell's pre-erasure `nwell`/`substrate_isolation` cover and unions it back
into classification only, so black-boxing a cell no longer merges
unrelated substrate-tied nets), with its own regression test, not a docs
edit. **Still not reachable from a published release**: `klayout-tools`'s
latest tag is still `v0.5.0`, and `gh api
repos/2AMLogic/klayout-tools/compare/v0.5.0...ad3f8363` reports
`ahead_by: 61, behind_by: 0`. **#103 itself has not yet caught up**: its
own most recent dependency re-check (2026-09-16T03:53:31Z) predates
#1911's 09:50:34Z closure and still names it as an open gap; #103 remained
blocked. **No §4 verdict moves**: DRC/LVS-clean GDS stays
UNMET/BLOCKED and post-layout PVT stays UNMET — the row's blocker is now
a release gate (three merged, unreleased fixes: #1921, #1924, #1934)
rather than any single open klayout-tools issue. This corrects the
"`klayout-tools#1911` ... remains **OPEN**" claim in the paragraph above,
which is now stale by about six hours as of this pass.

---

## 4. Target specification at Sky130's ratified 1.8 V rail

The reference for corner coverage in this table is the ratified analog PVT grid —
process corners `{ff, fs, sf, ss, tt}`, temperature `{−40, 27, 125} °C`,
supply `{1.62, 1.80, 1.98} V`, one-at-a-time (9 points) — per
`spec/target-spec.md`'s "Numeric rows — RATIFIED 2026-08-19" section and
`sim/README.md`'s "Corner-grid shape." The 1.62 V and 1.98 V points exercise
the ±10 % supply range around the nominal 1.8 V core rail (§2.1).

**How much of this table stands on all nine of those points is counted, not
asserted.** That qualifier is new. Until 2026-09-25 this paragraph opened
"Every row below is reported at this repository's own ratified PVT grid",
and measured against the records the table actually cites, that sentence was
false for **10 of its 22** (spec row, `sim/` record) citation pairs. The
census below — added 2026-09-25 and graded in both directions by check 28 of
the [citation gate](check_proposal_citations.py), whose rationale is in
[`docs/citation-gate.md`](../citation-gate.md) — is what replaces the
blanket claim:

> of the **79** (spec row, `sim/` record) citation pairs in Section 4's table, **42** name a record that declares the full **9**-point grid, **32** name one whose declared points omit at least one grid point, and **5** name one that declares no PVT point set of its own: `sim/cdac-array-transfer/records/20260828-005006-0c70212.md` (**1** point), `sim/cdac-array-transfer/records/20260828-022618-f36913e.md` (**1** point), `sim/cdac-array-transfer/records/20261001-124049-5207381.md` (**1** point), `sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md` (**1** point), `sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md` (**1** point), `sim/cdac-array-transfer/records/20261228-204819-976fcee7.md` (**1** point), `sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md` (**1** point), `sim/comparator-decision/records/20260924-041815-afcb1b5.md` (**1** point), `sim/comparator-decision/records/20260925-050027-0259924.md` (**1** point), `sim/comparator-decision/records/20260925-182138-23ad4d8.md` (**1** point), `sim/comparator-decision/records/20261106-190623-7bdf8c4.md` (**1** point), `sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md` (**4** points), `sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md` (**4** points), `sim/enob-estimate/records/20260906-082749-7724af3.md` (no PVT point set), `sim/enob-estimate/records/20261001-141249-7487784.md` (no PVT point set), `sim/enob-estimate/records/20261008-233032-8bc3d1f.md` (no PVT point set), `sim/full-conversion-transient/records/20261010-070734-f968286.md` (**1** point), `sim/full-conversion-transient/records/20261010-204225-57a55c1.md` (**1** point), `sim/full-conversion-transient/records/20261011-021527-8d0c19a.md` (**1** point), `sim/full-conversion-transient/records/20261011-022915-877794b.md` (**1** point), `sim/full-conversion-transient/records/20261011-023419-877794b.md` (**1** point), `sim/full-conversion-transient/records/20261011-110009-320dbc6.md` (**1** point), `sim/full-conversion-transient/records/20261106-193045-7bdf8c4.md` (**1** point), `sim/mc-smoke/records/20260814-021002-98d9186.md` (**1** point), `sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md` (**1** point), `sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md` (**2** points), `sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md` (**2** points), `sim/sampling-frontend/records/20260821-072657-433a294.md` (**1** point), `sim/sampling-frontend/records/20261106-193500-8d6bce2.md` (**1** point), `sim/sar-sequencer-behavioral/records/20261106-193256-8d6bce2.md` (no PVT point set), `sim/sar-sequencer-behavioral/records/20261123-004316-7795dae0.md` (no PVT point set), `sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md` (**1** point), `sim/supply-impedance-sensitivity/records/20260925-073912-0e385e5.md` (**1** point), `sim/supply-impedance-sensitivity/records/20260925-204633-7339971.md` (**1** point), `sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md` (**1** point), `sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md` (**1** point), `sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md` (**1** point).

The digital STA and functional records each report four stock Liberty corners,
`tt_025C_1v80`, `tt_100C_1v80`, `ss_100C_1v60`, and `ff_n40C_1v95`.
The census counts four distinct points in each record across the two macros.
These corners use a different grid from the nine analog points above.

**Update (2026-12-29, issue #811, `full-conversion-transient`).** 78 → **81**
pairs and 41 → **44** declaring the full grid: the **Sample rate**, **ENOB**
and **Power** rows each now also cite
`sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`, a
nine-point batch replay. Neither exception list changes.

**Update (2026-11-13, issue #841).** 45 → **46** pairs and 19 → **20**
declaring the full grid: the **Sample rate** row now also cites
`sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`, whose own
`Corner matrix run` line declares the ratified nine-point grid, so it joins
the full-grid count rather than either exception list. Neither exception
list changes.

**Update (2026-11-13, issue #847).** 46 → **47** pairs and 20 → **21**
declaring the full grid: the **Sample rate** row also cites
`sim/input-drive-budget/records/20261113-110421-e03343e.md`, whose own
`Corner matrix run` line declares the same ratified nine-point grid, so it
too joins the full-grid count rather than either exception list. Neither
exception list changes. This update and the #841 one above landed on the
same day from the same base, so each census here is the merged total
restated from `--stats`, not either branch's intermediate figure.

**Update (2026-11-23, issue #1023).** 49 → **51** pairs, 23 → **24**
declaring the full grid and 7 → **8** declaring no PVT point set: the
**Resolution `N`** row now cites two records of that flow. The 2026-11-21 run's
`Corner matrix run` line declares the ratified nine-point grid, so it joins the
full-grid count; the 2026-11-23 correction
(`sim/sar-sequencer-behavioral/records/20261123-004316-7795dae0.md`) repeats no
simulation and declares no PVT point set of its own, so it joins the
no-point-set list above.

**Update (2026-12-03, issue #121).** 54 → **56** pairs and 21 → **23**
declaring a smaller PVT point set: the **INL / DNL** row now also cites
`sim/cdac-array-transfer/records/20261001-124049-5207381.md` (the DR-019
`1.9000 µm` N=40 Monte Carlo run) and
`sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md` (issue #912's
reanalysis of the same draws). `docs/characterization-report.md` cites the latter
Markdown record. Item `6.analog` in `signoff/block-manifest.json` cites its yield
envelope, `sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json`.
Both Monte Carlo records declare the nominal single PVT point (`tt`, 27 °C, 1.8 V) for mismatch
Monte Carlo, so both join the smaller-PVT-point-set list above.

**Update (2026-12-19, issue #836).** 62 → **63** pairs and 28 → **29**
declaring the full grid: the **Sample rate** row now also cites
`sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md` (the
shared-analog-bus `VREFP`/`VREFN` reference-drive campaign). Its
`Corner matrix run` line declares the ratified nine-point one-at-a-time grid,
so it joins the full-grid count.

**Update (2026-12-26, issue #757).** 64 → **67** pairs and 30 → **33**
declaring the full grid: the **Sample rate**, **ENOB** and **Power** rows now
also cite `sim/full-conversion-transient/records/20261226-163824-9b7df16.md`
(the nine-corner DC reference campaign re-minted on the current PDK pin).
Its own `Corner matrix run` line declares the same ratified nine-point
one-at-a-time grid, so it joins the full-grid count in each of the three
rows rather than either exception list. Neither exception list changes.

**Update (2026-12-28, issues #811 and #1021).** The **Sampling cap** row
cites the nine-corner structural replay `20261228-162006-c98d27e1`, which
supersedes `20261001-120402-d24f700`. The **V_REF** and **LSB** rows cite
the nine-corner offline correction `20261204-045217-87d8e418`. Each row
contributes one full-grid CDAC citation.

**Update (2026-12-28, issue #811, Monte Carlo replays).** 74 → **76** pairs and
30 → **32** declaring a smaller PVT point set: the **INL / DNL** row now also cites
`sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md` and
`sim/cdac-array-transfer/records/20261228-204819-976fcee7.md`, the batch replays of
the pre-DR-019 and DR-019 mismatch campaigns. Both run the campaigns' single
nominal PVT point (`tt`, 27 °C, 1.8 V). `docs/characterization-report.md`
cites the second replay, and item `6.analog` in `signoff/block-manifest.json`
cites its yield envelope.

The [top-plate capacitance study](../../sim/top-plate-cpar/records/20261101-183325-60421e38.md)
covers the nine ratified points plus four additional MiM resistor-capacitor
corners (`ll`, `hh`, `hl`, `lh`). All 13 have a measured unit capacitance.
The census counts this study once under full coverage for the gain-error row.
The sampling front end exercises three inputs at one PVT point (TT, 27 °C,
1.80 V) in both its August run and its November re-run. The CDAC handoff covers
two points at the same temperature and supply, exercising nine input/code
combinations at TT and one at SS.
[Front-end measurements (Nov)](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md) ·
[Front-end measurements (Aug)](../../sim/sampling-frontend/records/20260821-072657-433a294.md) ·
[Handoff measurements](../../sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md) ·
[Handoff replay (Dec)](../../sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md)

**One name in that list was stale the moment the census landed, and was
re-pointed by #419 later the same day (2026-09-25).** As first written, the
exception list named `sim/enob-estimate/records/20260906-173830-6f04f59.md`
as the second of the two records declaring no PVT point set of their own.
That was right against the tree the census was derived from and wrong against
the tree it merged into, two minutes later: issue #405 had just minted this
flow's first `records/LATEST` pointer and moved the **ENOB** row's
DR-007-candidate citation onto
[`sim/enob-estimate/records/20260925-090023-c3a6872.md`](../../sim/enob-estimate/records/20260925-090023-c3a6872.md)
— a same-inputs re-run whose committed `Composite-inputs manifest` line is
byte-identical to `6f04f59`'s (sha256 of that line, `6022b531…`, is also what
both records carry as their `DUT netlist sha256`) and which reports the same
8.506 / 7.755 bit. Neither change could see the other before merging, and
because check 28 grades the census in **both** directions it reported two
findings rather than one: the superseded record still listed, and the current
record not listed. **#419 made the one-line repair** at 2026-09-25T10:34:50Z,
which is why the list above already names `c3a6872`; this paragraph is the
write-up of the race, not the repair of it. **No count moved** — still **22**
pairs, **12** / **8** / **2** — because the re-run declares no PVT point set
of its own for exactly the reason its predecessor did (it runs no ngspice;
see the paragraph below), and no Section 4 verdict, figure, Target or Status
moved either. The race was reported as #417, which is **closed**
(`completed`, 2026-09-25T11:13:01Z) — closed by PR #421, the write-up this
paragraph began as, not by #419's repair, so its closure marks this record of
the race landing and adds no fix of its own. Nothing about it stays open; the
both-directions rule is what made a two-minute merge race visible at all,
rather than leaving the census quietly one record behind.

**No cited record hides this — the sentence above them did.** Across the
**37** non-full-grid pairs (**32** subset-grid and **5** declaring no PVT point
set) across **9** rows (28 single-point, 2 two-point, and 2 four-point;
originally 10 pairs — 8 single-point and 2 derived — when this breakdown was
first written on 2026-09-25): **19** of the 32 subset-grid records carry a
`Subset-corner justification` header (the phrase is the harness's, not this
document's), while the other **13** declare their single-corner,
four-Liberty-corner, or harness-smoke scope directly in their own headers
(`Point/corner matrix`, `Corner matrix run`, `Statistical convention`, or
`Provenance`). The **5** records declaring no PVT point set of their own are
**3** `sim/enob-estimate/` derived re-analyses that run no ngspice at all
(composing comparator noise with committed CDAC mismatch draws and inheriting
whatever coverage those carry) and **2** `sim/sar-sequencer-behavioral/`
records, a behavioral sequencing check and an append-only correction.
Which rows those **37** pairs sit under, and what each costs
(reconciled 2026-12-13 and guarded dynamically by
`sim/tests/test_proposal_census_prose.py`):

- **Architecture** (**2** pairs) — single-point records
  (`20260821-072657-433a294`, `20261106-193500-8d6bce2`) test the
  sampling front end in isolation at `tt`/27 °C/1.80 V. The row is a DRAFT
  descriptive topology claim graded **MET** on the schematics. The
  isolation bench is non-gating.
- **Resolution `N`** (**2** pairs) — records without a declared PVT point
  set (`20261106-193256-8d6bce2` and `20261123-004316-7795dae0`) cover
  behavioral sequencing and a correction that repeats no simulation. The
  row is **RATIFIED** and **MET** on the nine-point campaigns it cites.
- **Kickback** (**4** pairs) — single-point records
  (`20260924-041815-afcb1b5`, `20260925-050027-0259924`,
  `20260925-182138-23ad4d8`, `20261106-190623-7bdf8c4`) cover
  `sim/comparator-decision/` kickback at `tt`/27 °C/1.80 V. The row is
  informational. [DR-011](../../spec/decision-records/DR-011-comparator-kickback-target-row.md)
  Consequences §5 requires a full-corner campaign before ratification.
- **Corners** (**1** pair) — single-point record
  ([`sim/mc-smoke/records/20260814-021002-98d9186.md`](../../sim/mc-smoke/records/20260814-021002-98d9186.md))
  checks mismatch plumbing at `tt_mm`/27 °C/1.80 V. The row also cites the
  nine-point corner-runner self-test and is **RATIFIED** and **MET**.
- **Sample rate** (**5** pairs) — single-point records
  (`sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md`,
  `sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md`,
  `sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md`) document
  first-pass mechanism budgets. The two-point records
  (`sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md`,
  `sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md`) document
  the pre-#236 handoff and its 2026-12-28 replay under `open_pdks` `f6eeac7`
  (issue #811 -- every reading equal to the August record's printed table;
  the replay is now that flow's `records/LATEST`).
  The current results for mechanisms (a)–(d)
  come from nine-point campaigns cited in the row. The acquisition
  discussion also reports the first-pass 23.43 mV residual measured at
  `tt`/27 °C/1.8 V (§7 Item 2).
- **ENOB** (**10** pairs) — records without a declared PVT point set
  (`20260906-082749-7724af3`, `20261001-141249-7487784`,
  `20261008-233032-8bc3d1f`) are derived `sim/enob-estimate/` re-analyses.
  Single-point records (`20261010-070734-f968286`, `20261010-204225-57a55c1`,
  `20261011-021527-8d0c19a`, `20261011-022915-877794b`,
  `20261011-023419-877794b`, `20261011-110009-320dbc6`,
  `20261106-193045-7bdf8c4`) cover the `sim/full-conversion-transient/`
  coherent-sine captures, traces, solver controls, and PDK re-runs at
  `tt`/27 °C/1.80 V. The row is informational pending a ratified target.
- **INL / DNL** (**6** pairs) — single-point records
  (`20260828-005006-0c70212`, `20260828-022618-f36913e`,
  `20261001-124049-5207381`, `20261115-014818-7adcfe77`,
  `20261228-204505-5db9aaa5`, `20261228-204819-976fcee7`) document two
  `sim/cdac-array-transfer/` Monte Carlo campaigns. The first and third
  records each report 40 mismatch draws at `tt_mm`, 27 °C, 1.80 V. The
  second re-scores the first campaign's draws, and the fourth reuses the
  third record's draws to regenerate its yield report. The fifth and sixth
  re-simulate the first and third campaigns on 2026-12-28 (issue #811), with
  every printed reading equal to the earlier logs. The row is
  informational pending a ratified target.
- **Power** (**5** pairs) — single-point records
  ([`20260925-073912-0e385e5`](../../sim/supply-impedance-sensitivity/records/20260925-073912-0e385e5.md),
  `20260925-204633-7339971`, `20261106-200009-13a2d50`,
  [`20261106-205217-9c9a7c9`](../../sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md),
  and `20261204-090452-2b960af0`) cover supply-impedance sensitivity at
  `tt`/27 °C/1.80 V. They are cited for context, with scope documented
  in issue #1183. The December record supplies the row's nominal-corner
  ideal and package power comparison. The min/typ/max ADC-core power figures
  come from a separate nine-point `sim/full-conversion-transient/` campaign
  cited in the row. The nine-point `sim/digital-partition/` record reports
  the digital rail alone. The
  [September 26 grid](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md)
  compared five supply networks across the ratified points (§2.2.3).
- **Post-layout PVT simulation, full ADC** (**2** pairs) — four-point records
  (`sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md` and
  `sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md`) cover digital
  SDF at stock Liberty corners. The row is graded **UNMET** because no
  full-ADC post-layout PVT simulation has run.

None of this moves a verdict. Across those **9** rows carrying the **37**
non-full-grid pairs: **5** are graded UNMEASURED or Informational only,
**1** is graded UNMET, **1** is a DRAFT descriptive row graded MET, and
**2** are RATIFIED rows graded MET (`Resolution N` and `Corners`, each backed
by full 9-point records cited in its row). What the old blanket sentence
cost was a reader's right to take one sentence at the top of the table as
speaking for every row beneath it.

The verdict column below states one of five kinds, per this issue's own
acceptance criterion ("every spec row states met/unmet... no row is
relaxed"). Every row opens its verdict cell with one of these, and the list
is **machine-checked in both directions** (check 8 of the
[citation gate](check_proposal_citations.py)): a row opening with a kind not
defined here fails CI, and a kind defined here that no row uses fails too —
so the vocabulary cannot drift away from the table, as it had before
2026-09-16 (this list said "three cases", named four kinds, and the table
used six, one of the four being a *Status* value rather than a verdict):
- **MET** — spec row is ratified and evidence shows it passes at every
  bound corner. For the one *descriptive* (non-numeric) spec row —
  Architecture — there is no corner to bound it at, and MET instead means the
  design implements exactly the topology the row describes, evidenced by the
  schematics its Source column names.
- **UNMET** — spec row is ratified and evidence shows a specific,
  named shortfall at a specific corner (not relaxed to hide it).
- **PARTIAL** — the row grades several distinct claims and they do not all
  land the same way; the cell then names each claim's own verdict.
- **UNMEASURED** — the spec row exists but no evidence campaign has produced
  the figure it asks for, as distinct from evidence that fell short.
- **Informational only** — the target-spec row states a number that is not
  yet operator-ratified (its Status is `DRAFT`); evidence may exist and is
  reported, but there is no ratified line to grade a verdict against. This is
  the verdict-column form of a `DRAFT` *numeric* Status, which is why it is
  stated here rather than in the Status column's vocabulary.

A sixth kind, **BLOCKED** ("no evidence exists yet; names the specific issue
that would produce it"), was defined here until 2026-09-17 and is now gone:
the Power row was its last user, and that row turned out to have had
whole-ADC evidence since 2026-09-12 (see its own Correction note, and check
11 below). Deleting the definition rather than leaving it unused is what
check 8's both-directions rule requires — a kind no row is graded with is a
vocabulary this table does not actually use. The word still appears *inside*
the compound verdict of the DRC/LVS sign-off-bar row, describing one
component of a `PARTIAL` grade; that is prose about a blocker, not a row-level
verdict kind, and check 8 grades only the kind a row opens with.

**The Target and Status columns are machine-checked against
[`spec/target-spec.md`](../../spec/target-spec.md) too** (check 7, added
2026-09-16): every row of that file's own Target table must appear below, with
every numeric bound it states (comparator and sign included) still present in
this table's Target cell, and the same leading Status word. That is the
mechanical form of this repository's standing rule that "agents do not relax a
spec line to make a result pass" — a bound softened, re-numbered, or dropped on
one side only is now a CI failure naming the bound, rather than something a
reader has to catch by diffing two tables by hand. It also means DR-007's
eventual ratification cannot pass unnoticed: the moment `spec/target-spec.md`
grades the ENOB and INL/DNL rows `RATIFIED`, the two "Informational only" rows
below fail the gate until they are re-graded to a real verdict.

This table mirrors, and is derived from,
[`docs/characterization-report.md`](../../docs/characterization-report.md) —
a machine-checked, regenerable aggregation (`sim/report/generate.py --check`,
wired into CI) tying every `spec/target-spec.md` row to its evidence. Where
the two differ in wording, `docs/characterization-report.md` is the
authoritative, regenerable source; this table restates it for the Chipalooza
audience with an explicit Challenge-brief verdict column.

**Sampling cap (CDAC unit × array).** The structural pass in this row covers
the 1.9000 µm square plate and 512 unit positions per side. The transfer bench
reads those dimensions and weights from the netlist and tests polarity and
monotonicity at nine corners. Layout extraction counts 1,024 unit capacitors.
The layout record's “drawn” 8.6640 fF is DR-019's estimate from plate area and
perimeter. [Transfer record](../../sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md)
(issue #811's 2026-12-28 batch replay under `open_pdks` `f6eeac7`, superseding
[`20261001-120402-d24f700.md`](../../sim/cdac-array-transfer/records/20261001-120402-d24f700.md);
the same nine corners, and all 90 top-plate readings equal at their printed
digits) ·
[Layout record](../../layout/cdac-array/reports/20261027-193302-4433671f/record.md)

For the same plate, the pinned Sky130 combined MiM model gives **6.8032 fF**
at the low capacitor corner (`hl`), **8.4050 fF** at nominal (`tt`), and
**10.2603 fF** at the high corner (`lh`). All nine points on the standard ADC
sweep use the nominal capacitor section. These figures characterize electrical
capacitance. DR-030 proposes the model and corners for verification, and the
electrical pass condition is open under #1021.
[Simulator cross-check](../../spec/cdac-mim-model-memo.md#5-simulator-cross-check) ·
[Proposed DR-030](../../spec/decision-records/DR-030-cdac-mim-model-and-corners.md) ·
[Issue #1021](https://github.com/2AMLogic/sky130-sar-adc/issues/1021)

| Parameter | Target (min/typ/max) | Status | Verdict at Sky130 1.8 V rail | Source (dated) |
|---|---|---|---|---|
| Architecture | charge-redistribution SAR, differential, top-plate sampling | DRAFT (descriptive) | **MET** — implemented as described: charge-redistribution SAR (`design/cdac/cdac_array.sch`), differential throughout (no single-ended mode exists, §6, [DR-005](../../spec/decision-records/DR-005-cdac-array-design.md)), top-plate sampling (`design/sampling_frontend.sch`). Graded against the descriptive-row form of MET defined above — a topology claim against the schematics, not a bounded number at a corner | `design/sar_adc_top.sch`, `design/cdac/cdac_array.sch`, `design/sampling_frontend.sch`, `design/comparator.sch`, `design/sar_sequencer.sch`; and the bench [`sim/spec-coverage.json`](../../sim/spec-coverage.json) indexes under this row for top-plate sampling, [`sim/sampling-frontend/records/20261106-193500-8d6bce2.md`](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md) (issue #810 re-run under `open_pdks` `f6eeac7` on the current post-#236 schematic, superseding [`sim/sampling-frontend/records/20260821-072657-433a294.md`](../../sim/sampling-frontend/records/20260821-072657-433a294.md); in-sample settling and post-edge hold delta on `TOP_P`/`TOP_N` at tt/27C/1.8V only, an isolation check rather than a grade of this row — hold delta moved from 337.292 mV common-mode and 552.250/515.388 mV worst-case to 94.312 mV and 92.340/92.542 mV with both PDK and netlist changed; issue #814's replay control `20261106-223403-31f2f3f` reproduced the August common-mode delta at `f6eeac7`, attributing the shift there to the netlist change) |
| Resolution `N` | 10 bit | **RATIFIED** (DR-003 via #27) | **MET** — 9/9 corners, correct MSB-first bit-by-bit capture. **Re-pointed 2026-09-25** (issue #405, which minted this flow's first `records/LATEST` pointer): the cited record is now the flow's most recent, `20260912-004028-9aaf1ca` (issue #263's SAR-trial-perturbation / decision-directed-CDAC-switching fix, PR #266) — a re-run of the same ratified claim against the post-#263 schematic, still 9/9 PASS, binding corner and worst digital margin unchanged (`tt_27c_1.62v`, 0.8099 V); the record this row previously cited, `20260827-211956-e13bc1e`, pre-dates that fix. No verdict changes. **Re-pointed 2026-11-21** (issue #1023): the flow's newest record is its first `klt sim`-executed one, minted as the machine-graded `resolution_n` binding for the digital partition's T1 item-5 row set (cited by `signoff/block-manifest.json` since that issue) — same DUT, same 35 checks, same nine PVT points, still 9/9 PASS, binding corner and worst digital margin unchanged (`tt_27c_1.62v`, 0.8099 V); it supersedes nothing, so the records below remain the per-corner reference chain. **Re-pointed 2026-12-26** (issue #811): the flow's newest record is that issue's requalification of the August corner record under the current `open_pdks` pin `f6eeac7` — a batch-fleet `klt sim` replay (job `klt-sim-ff1bf188b644`) of `20260827-211956-e13bc1e`'s archived DUT and stimulus, same 35 checks, same nine PVT points, still 9/9 PASS with the verdict and the worst digital margin unchanged at every corner (binding `tt_27c_1.62v`, 0.8099 V; largest margin delta 0.0000 V at the predecessor's four decimals); it declares `Supersedes: 20260827-211956-e13bc1e`, which closes the metadata gap the last citation below names. No verdict changes. | [`sim/sar-sequencer-behavioral/records/20261226-100508-a6cd11f5.md`](../../sim/sar-sequencer-behavioral/records/20261226-100508-a6cd11f5.md) (current `records/LATEST`; issue #811's superseding batch-fleet replay of `20260827-211956-e13bc1e`, 2026-12-26); [`sim/sar-sequencer-behavioral/records/20261123-004316-7795dae0.md`](../../sim/sar-sequencer-behavioral/records/20261123-004316-7795dae0.md) (`records/LATEST` as of 2026-11-23; issue #1023's 2026-11-23 append-only correction of the record below — it reuses that run's committed report, repeats no simulation, and corrects the same-DUT reference comparison and margin wording); [`sim/sar-sequencer-behavioral/records/20261121-073156-75b91e85.md`](../../sim/sar-sequencer-behavioral/records/20261121-073156-75b91e85.md) (`records/LATEST` as of 2026-11-21 and the source of the nine measured corners; issue #1023's `klt sim` row-evidence run on the batch fleet, client klt 0.9.3.dev / fleet runner klt 0.9.0, superseded in part by the correction above); [`sim/sar-sequencer-behavioral/records/20261106-193256-8d6bce2.md`](../../sim/sar-sequencer-behavioral/records/20261106-193256-8d6bce2.md) (`records/LATEST` as of 2026-11-06; issue #810's re-run under `open_pdks` `f6eeac7`, superseding `20260823-152752-47640c8` and every check in it still PASS; the record this row cited before, [`20260912-004028-9aaf1ca`](../../sim/sar-sequencer-behavioral/records/20260912-004028-9aaf1ca.md), was the flow's `records/LATEST` as of 2026-09-25 and is still the post-#263 re-run described above); [`sim/sar-sequencer-behavioral/records/20260912-004028-9aaf1ca.md`](../../sim/sar-sequencer-behavioral/records/20260912-004028-9aaf1ca.md) (`records/LATEST` as of 2026-09-25; supersedes `20260827-211956-e13bc1e` in substance, though that record's own `Supersedes` field is not set — a pre-existing gap in its own metadata, not touched by this re-point) |
| `V_REF` | `1.8 V` (= `V_DD`, at the rail) | **RATIFIED** (DR-003 via #27) | **UNMEASURED** — the reference delivered under CDAC load has not been measured (#1021). The bench's ideal sources set VREFP, VREFN and VDD independently of the array, so the readbacks (VREFP/VDD ratio of 1, VREFN of 0 V at 9/9 corners) check the applied stimulus, not the delivered reference. The record also reports one structural census and strict transfer monotonicity at all nine corners. | [`sim/cdac-array-transfer/records/20261204-045217-87d8e418.md`](../../sim/cdac-array-transfer/records/20261204-045217-87d8e418.md) |
| LSB (differential) | `2·V_REF/2^N = 3.5156 mV` | **RATIFIED** (DR-003 via #27) | **UNMEASURED** — adjacent converter code widths have not been measured (#1021). The derived nominal LSB, `2·1.8 V/1024 = 3.5156 mV`, stays as the row's target; it is derived from the applied reference span, not measured. The isolated array's five sampled levels span 256, 256, 256 and 254 ideal ADC LSBs between levels and supply no converter thresholds. Whether to grade the ideal unit by derivation or require measured code widths is proposed in [DR-034](../../spec/decision-records/DR-034-cdac-row-tolerance-decisions.md), not ruled. | [`sim/cdac-array-transfer/records/20261204-045217-87d8e418.md`](../../sim/cdac-array-transfer/records/20261204-045217-87d8e418.md) |
| Sampling cap (CDAC unit × array) | `C_u ≈ 8.66 fF` (`1.9000 µm` square plate, 5 nm-grid-legal), `2^9 = 512` positions/side | **RATIFIED** (DR-003 via #27; plate resized to a grid-legal side by DR-019 via #496) | **PARTIAL** — structural/geometry **PASS**, electrical **UNMEASURED**. The plate geometry and population are verified: sim structural check at the ratified `1.9000 µm` plate and `512` positions/side (one corner-invariant census), and layout evidence below. The electrical unit capacitance is not graded: no ratified tolerance exists, `cu_elec` is reported informationally, and the grading decision is proposed in [DR-034](../../spec/decision-records/DR-034-cdac-row-tolerance-decisions.md) (#1021). Layout and structural evidence: independent layout evidence also exists and is now DRC- and LVS-confirmed (drawn `C_u = 8.6640 fF`, unit-cap count 1024 = 512/side × 2). The original record's LVS "match" did not reproduce against its own committed artefacts (#148); #148's fix compares the array's 1024 drawn unit capacitors 1:1 against the reference (no `combine_devices` folding) and its replacement record's match reproduces on repeat runs. **Re-cited 2026-09-17** (issue #323) onto the flow's `klt 0.5.0` re-run, `reports/LATEST` as of this pass: `drc.json`/`lvs.json` are field-identical to the superseded `klt 0.4.0` record this row previously cited — same DRC-clean, same LVS match (2 mismatches, 0 errors), same 1060/1060/1060 device and 42/42/42 net counts — no verdict change. **Re-cited 2026-09-24** (issue #377) onto the flow's first `klt 0.6.0` run, which also draws this block's new `VSS` p-substrate tap and pin: `drc.json` still clean at 0 violations and `lvs.json` still `match`, with the same 1060/1060/1060 device, 42/42/42 net and 24/24/24 pin counts; the mismatch count goes 2 → 1 because the substrate net now carries a drawn `VSS` label and `device.body_unverified` stops firing — a naming fact about the deck's global tie, not a newly verified body tie. The drawn unit capacitance and unit-cap count are untouched, so this row's own quantity does not move. **2026-09-30 (DR-019 via #496)**: the Target cell's plate side/`C_u` moved to the newly ratified grid-legal value above while every record cited here still measured the OLD `1.8988 µm`/`8.6473 fF` drawn plate — recorded at the time as a known, tracked gap (#498) rather than silently inherited. **Gap closed 2026-10-01 (#498)**: the resize is carried through `design/cdac/cdac_unit_cell.sch`, `design/cdac/cdac_array.sch`, `design/sar_adc_top.sch`'s DR-009 offset caps, `layout/cdac-array/` and `layout/halflsb-offset/`, and every record cited in this cell is re-run against it. The layout side's new `reports/LATEST` `20261001-133221-7487784` — a second run of the same flow at the same resized geometry, minted because the first post-resize record (`20261001-084525-79abbf8`, still committed as the append-only evidence it is) had its `record.md` rendered by a pre-final `render-record.py` and so could no longer be reproduced from its own committed JSON envelopes by the committed renderer; all twelve verdicts are identical in both, only the verdict *numbering* differed — draws `CAPM_SIDE = 1.900` µm for a drawn `C_u = 8.6640 fF` — the resize closes the drawn-vs-schematic rounding gap as well as the grid gap, so drawn and schematic now agree exactly — and is still DRC-clean and LVS-**match** at 1060/1060/1060 devices, 42/42/42 nets, 24/24/24 pins and the same single `topology` mismatch. It also runs `klt precheck --grid-um 0.005` for the first time, as a gating verdict per DR-019's standing policy: **0** off-grid shapes on both top cells, against **1024** (`cdac_array`, one per drawn unit) + **1** (`cdac_unit_cell`) measured directly on the superseded 1.898 µm GDS. On the sim side [`sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md`](../../sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md) (supersedes `20260827-213107-e13bc1e`) re-runs the structural + functional check at `W=L=1.9000um`: the structural census and all nine functional checks pass, binding corner unchanged, so the structural PASS is now evidence against the current ratified value rather than the pre-resize one | same record; [`layout/cdac-array/reports/20261027-193302-4433671f/record.md`](../../layout/cdac-array/reports/20261027-193302-4433671f/record.md) (current `reports/LATEST`: issue #738's 2026-10-27 met2-pad-widening re-run at `klt 0.6.0` under `open_pdks` `f6eeac7`; its DRC/LVS verdict fields and counts are identical to the record it supersedes below — DRC clean at 0 violations, LVS `match` with 1 `topology` mismatch, 1060/1060/1060 devices, 42/42/42 nets, 24/24/24 pins, both precheck grids 0 failed, 1024 unit capacitors at the same drawn `C_u = 8.664e-15 F` — so the layout verdict does not move; superseding [`layout/cdac-array/reports/20261021-104707-ddc1d72/record.md`](../../layout/cdac-array/reports/20261021-104707-ddc1d72/record.md) (previous `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts are identical to [`layout/cdac-array/reports/20261001-133221-7487784/record.md`](../../layout/cdac-array/reports/20261001-133221-7487784/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record), issue #498's DR-019 plate resize plus the flow's two new gating `klt precheck` grids; supersedes `reports/20260924-233346-66dca3c/`, issue #377's `VSS` tap, which supersedes `reports/20260917-180543-527ec73/`, the `klt 0.5.0` version-parity re-run, which supersedes `reports/20260906-020815-38cdbd3/`, the `klt 0.4.0`-built record — issue #323's version-parity re-run, no verdict change — which itself supersedes `reports/20260905-220338-9fb9b04/` — issue #165's own tap/landing-pad fix (PR #170) re-ran this flow with an identical extraction/LVS/unit-cap outcome, see §7 Item 1 — which itself supersedes `reports/20260825-132454-51cbdd4/`, see #148) |
| Comparator input-referred noise | `≤ 1.0148 mV rms` (baseline) / `≤ 0.5859 mV rms` (stretch) | **RATIFIED** (DR-003 via #27) | **MET** baseline at 9/9 corners in each pre-layout run. **UNMET** stretch across the grid. The November sign-off run measured **0.6047 / 0.7270 / 0.9051 mV rms** (min / nominal / max, `√2 × inoise_se_rms`), with 0/9 corners meeting stretch. The September campaign measured **0.5563 / 0.6808 / 0.8643 mV rms** (`√2 × inoise_total`), with only the minimum meeting stretch. In both runs these three values occur at TT, 1.80 V, at −40 / 27 / 125 °C respectively. **Balanced-drive reconciliation (2026-12-04, issue #1213, [DR-029](../../spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md) `proposed`):** side-by-side `klt sim` comparison against a coupled `±0.5 V AC` differential drive (`Vdiff` + ideal noiseless VCVS `Evinp`/`Evinn`) measures identical differential gain (`0.0000 %` delta) and identical raw `inoise_total` (**0.3934 / 0.4814 / 0.6111 mV rms**, `inoise_bal / inoise_se = 1.000000` across all 9 corners, a consistency check between drives; **0.4276 / 0.5141 / 0.6400 mV rms** on the November `klt sim` trapezoidal integral); the `× √2` removal rests on the structural argument in DR-029 (`v(dip,din)` already sums both half-circuits), not on that ratio. The `1 kHz`–`1 GHz` band edge sits below the sub-model's own pole (`~2.9–5.0 GHz`), so these figures are band-limited, not converged (DR-029 standing caveat). Both `tt_125c_1.80v` figures (`0.6111` / `0.6400 mV rms`) still exceed the `0.5859 mV rms` stretch limit (8/9 corners below stretch) and DR-004's regenerative-phase omission caveat stands, so **MET** baseline / **UNMET** stretch is unchanged; `signoff/block-manifest.json` retains the conservative November citation pending `DR-029` ratification. **Re-qualified 2026-12-28 (issue #811):** the September campaign was replayed as one `klt sim` batch job (job `klt-sim-03cc10f20b4f`, nine units) under the current `open_pdks` pin `f6eeac7` on `ngspice-47` (worker binary sha256 `b53a1e33…784c9e`, against the September run's `c6d73a3` on `ngspice-46`) from its own archived deck -- the DUT snapshot byte-identical, the circuit of all nine decks reduced to one shared body, the `.op` and `.noise` analyses transcribed card for card -- at the same nine corners; all 45 readings (three node voltages and both noise totals at every corner) reproduced the September logs at their printed digits, so `0.5563 / 0.6808 / 0.8643 mV rms` (`√2 × inoise_total`), the binding corner `tt_125c_1.80v` and **MET** baseline / **UNMET** stretch are unchanged, `sim/report/manifest.py`'s row now cites the replay, and the `√2` definition is kept, so caveat 15 below applies to it unchanged. | [November batch record](../../sim/comparator-decision/records/20261121-010219-75b91e8.md), [graded per-corner report](../../sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json), [September campaign](../../sim/comparator-decision/records/20260906-065109-eedd532.md) (superseded 2026-12-28 by the [December replay](../../sim/comparator-decision/records/20261228-055105-91919ee9.md), issue #811), [December balanced-drive comparison](../../sim/comparator-decision/records/20261204-100428-0cb59e70.md) |
| Kickback | `≤ 5 mV` peak pin disturbance into a `1 kΩ` series source impedance, single decision edge (target); stretch `≤ 2 mV` | DRAFT (new row, DR-011 candidate) | **Informational only — no ratified line exists to grade against.** This row is new as of 2026-09-24 ([DR-011](../../spec/decision-records/DR-011-comparator-kickback-target-row.md) via #361), and its bound is **adopted verbatim** from the sibling `2AMLogic/sky130-comparator` canary's own DR-002-ratified row as a stated interim choice — not derived from this block's own system-level budget (DR-011 "Alternatives considered" names the derivation this repo cannot do yet, and why). Against it, informationally: the cited record measures **73.3673 mV** worst-case peak pin disturbance (`Vindiff = +50 mV`, `VINP` at 5.108 ns), i.e. `≈ 14.7×` the `≤ 5 mV` target and `≈ 36.7×` the `≤ 2 mV` stretch. **Single corner only** (`tt`/27 °C/1.8 V, 1 PVT point) — this is a first-pass baseline, not a corner campaign, so the figure is not a worst-case-over-PVT one. Against the record's own `Vindiff = 0 mV` control row (**−70.3419 mV**, `VINP` at 5.108 ns): `≈ 95.9 %` of that peak is already present with no decision to make, and `3.0254 mV` (`≈ 4.1 %`) is what the `+50 mV` point adds on top of it. **That subtraction is not a common-mode/differential split, and this row does not read it as one** — until 2026-09-25 it stated the `≈ 4.1 %` term as "the decision transient itself", which overstates what a per-pin subtraction can separate: both figures above are the extremum over *either* pin independently (`sim/comparator-decision/run.py`'s `run_kickback_sweep` tracks one maximum and one minimum across `VINP` and `VINN` together), so neither bounds the *differential* part of the disturbance. The cited record now measures that split directly, and this row reads it off the measurement instead of inferring it: the record's own `Measured value(s)` table carries **9** columns — `Vindiff (mV)`, `peak+ (mV)`, `pin / time (ns)`, `peak- (mV)`, `pin / time (ns)`, `CM+ (mV) @ t (ns)`, `CM- (mV) @ t (ns)`, `diff+ (mV) @ t (ns)`, `diff- (mV) @ t (ns)` — at least one of them is a common-mode or differential quantity, so restate the split from the record instead of subtracting per-pin peaks. **The measured split** (issue #390, the first gate [DR-014](../../spec/decision-records/DR-014-comparator-kickback-mitigation-no-static-preamp.md) names, record `20260925-050027-0259924` superseding #346's baseline): the common-mode component barely moves with overdrive — `−70.3419 mV` at the `Vindiff = 0 mV` symmetry-control point, `−70.4415 mV` at `+50 mV` — so essentially all of the `73.3673 mV` per-pin figure is common-mode, which a differential top-plate CDAC rejects to first order. The differential component, which it does not reject and which therefore lands on a decision, is `−10.9153 mV` at `+50 mV` (`≈ 2.2×` the `≤ 5 mV` target) and `+4.1918 mV` at the half-LSB overdrive `+1.7578 mV` that a marginal SAR decision actually presents (`≈ 0.84×` the target, `≈ 2.1×` the `≤ 2 mV` stretch). Both components are back below `0.001 mV` by `t = 10 ns`, about 4.9 ns after the CLK ramp ends. So the `≈ 14.7×` above stands as the multiple on the quantity the row bounds, while the decision-relevant component is a far smaller multiple of it — not negligible, and still over the target at the large-overdrive point. DR-011's Context reads the old subtraction as a clock-coupled/decision-coupled split, and its Consequences §3 draws a mitigation direction from it ("clock-edge and reset/tail-switch shaping … matters far more here"); that direction was read off a per-pin quantity, and the measured split above is what any re-derivation of it now has to rest on. **Mitigation selection is no longer open work on #349.** [DR-014](../../spec/decision-records/DR-014-comparator-kickback-mitigation-no-static-preamp.md) (2026-09-25, the record #349 closed on) answers DR-011's "Mitigation selection" open item by adopting **no** mitigation: a static preamp is not adopted and [DR-004](../../spec/decision-records/DR-004-comparator-topology-and-noise-budget.md) Decision §1 stands, on DR-003 Item 1's `876.9 mV` common-mode headroom stack against a continuously biased stage at this rail, and clock-edge shaping is rejected as a gap-closer in the same record. So the `≈ 14.7×` above is a gap left **unmitigated by decision**, not one awaiting a chosen fix. DR-014's own first gate was #390's split rather than a topology change, and that gate is now measured (above); what remains open on this track is DR-014 Consequences §4 — measuring the headroom-neutral mitigation classes it names, now that the differential component is known to exceed the target at large overdrive. That follow-on was filed as #434 (double-tail latch, cross-coupled neutralization, complementary-clock charge compensation, per DR-014 §(c)/Open items), and one of the three is now measured. **Cross-coupled neutralization** — added to the same 11-device latch as an EXPERIMENTAL, non-adopted DUT variant (`sim/comparator-decision/testbench/comparator_core_neutralized.spice`; no `design/comparator.sch` change), sized from the input pair's own BSIM4 `Cgd` overlap term rather than fitted or hand-tuned — moves the worst-case peak differential deviation from `−10.9153 mV` to `−10.8355 mV` at `Vindiff = +50 mV` (`≈ −0.7 %`; `sim/comparator-decision/records/20260925-182138-23ad4d8.md`, informational, not graded against the DRAFT row per `spec/README.md`), and the worst-case peak per-pin disturbance from `73.3673 mV` to `69.9461 mV` (`≈ −4.7 %`). **[DR-016](../../spec/decision-records/DR-016-kickback-headroom-neutral-mitigation-measurement.md)** (2026-09-25, the record #434 closed on) weighs that result: a `0.7 %` differential reduction does not close enough of the gap to reconsider a mitigation, so **DR-014's Decision stands** — no static preamp, no mitigation adopted — and this measured class is why: the input pair's own coupling capacitance is a small fraction of the charge this latch's larger, `CLK`-gated tail and reset devices inject, so neutralizing only that path barely moves the differential figure. The double-tail latch and complementary-clock charge compensation classes remain unmeasured; per #434's own acceptance criteria, landing one class was sufficient to close it, so it is closed on this evidence rather than left open pending the other two. `sim/spec-coverage.json` carries that disposition too — its Kickback row's `tracking` field now names DR-016 alongside DR-014/#390/#434 — and check 22 of the [citation gate](check_proposal_citations.py) fails this row if it falls behind that field again. Ratification would additionally oblige a full-corner kickback campaign (DR-011 Consequences §5) | [`sim/comparator-decision/records/20260924-041815-afcb1b5.md`](../../sim/comparator-decision/records/20260924-041815-afcb1b5.md) (#346's baseline, superseded 2026-09-25); [`sim/comparator-decision/records/20260925-050027-0259924.md`](../../sim/comparator-decision/records/20260925-050027-0259924.md) (#390's decomposition, superseded 2026-11-06); [`sim/comparator-decision/records/20261106-190623-7bdf8c4.md`](../../sim/comparator-decision/records/20261106-190623-7bdf8c4.md) (issue #810 re-run under `open_pdks` `f6eeac7`, superseding `20260925-050027-0259924`; same DUT netlist sha256 and `ngspice-46`, identical measured figures — the record this row's figures are re-derived from) |
| Corners | −40/27/125 °C, ±10 % supply, sky130 process corners | **RATIFIED** (DR-003 via #27) | **MET** — corner runner switches `.lib` process sections correctly, harness self-test negative control passes | [`sim/harness-corner-smoke/records/20260814-020959-98d9186.md`](../../sim/harness-corner-smoke/records/20260814-020959-98d9186.md), [`sim/mc-smoke/records/20260814-021002-98d9186.md`](../../sim/mc-smoke/records/20260814-021002-98d9186.md) — each campaign's only record, cited by path since 2026-10-03 (this cell named the two `records/` directories until then, which check 37 does not count as a citation) |
| Sample rate | provisional 100 kS/s–1 MS/s | DRAFT | **UNMEASURED as an end-to-end figure (all four constituent mechanisms now checked individually and all four now PVT-complete; the one mechanism previously found NOT to clear the phase budget at any ratified corner has since been fixed by issue #236 and now clears it at all 9/9 — see (d)'s "Update this pass (2026-09-08)")** — **Update this pass (2026-09-15): a full-hierarchy, whole-ADC code-correctness campaign now exists (`sim/full-conversion-transient/`, issue #254) — this row previously stated none did; that is now stale.** Its most recent full-grid run is [`sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`](../../sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md), the current `records/LATEST`: issue #811's 2026-12-29 batch replay of `20261011-112119-188e94c` on `open_pdks` `f6eeac7`, which it supersedes. All 175 measurements at each of the nine corners are identical to that record's logs and to those of `20261226-163824-9b7df16`, so every figure below stands. The run before it ([`sim/full-conversion-transient/records/20261226-163824-9b7df16.md`](../../sim/full-conversion-transient/records/20261226-163824-9b7df16.md), issue #757's 2026-12-26 re-run (CI run 51974098597) on the current `open_pdks` pin `f6eeac7`, with the same DUT netlist sha256, testbench-fragment sha256, pinned ngspice-47 and DR-023 reference solver policy `reltol-gear`; every captured code and per-rail current in it is identical at every corner, at the printed precision, to those of [`records/20261011-112119-188e94c.md`](../../sim/full-conversion-transient/records/20261011-112119-188e94c.md), and its **Supersedes** field reads `(none)` because the approved dispatch named no superseding record; that earlier record was issue #638's re-mint, superseding the pre-DR-023 `ngspice-default` record `20261001-105439-c324f80`, which was issue #498's re-run against DR-019's resized `C_u` and itself superseded `20260912-002315-9aaf1ca`) found 0/9 corners code-correct. Every per-input and per-corner verdict is unchanged from `20261011-112119-188e94c` and, through it, from the record that one superseded: the three mid-scale inputs are within ±1 LSB and the two near-full-scale inputs fail at all nine corners, phase structure is 5/5 everywhere, and the binding corner is still `tt_27c_1.62v` (124 LSB). In that #638 comparison (`20261001-105439-c324f80` → `20261011-112119-188e94c`) five captured codes moved by 1 LSB under the new solver policy and are recorded as solver-sensitive observations of the old policy, not converter changes: `-0.78·V_REF` at `ff_27c_1.80v` (205 → 204) and `sf_27c_1.80v` (201 → 200), and `+0.00·V_REF` 512 → 511 (still within ±1 LSB) at `sf_27c_1.80v`, `tt_-40c_1.80v` and `tt_125c_1.80v`. Issue #498's earlier resize had left every captured code bit-identical, so the resize neither fixes nor worsens this; several of the defects it surfaced have since been fixed (DR-008, DR-009) while the two remaining architecture/top-plate-loading defects still await a ratified circuit change (both #267 and #269 are now closed: #267 closed 2026-10-03 via PR #540 with [DR-021](../../spec/decision-records/DR-021-near-full-scale-common-mode-droop-resolution.md) still `proposed` and unimplemented, while issue #913's baseline-corner boundary sweep in §7 Item 8 maps where the unmodified schematic stops staying within ±1 LSB; #269 closed 2026-11-01 via PR #722 after PR #530 landed [DR-022](../../spec/decision-records/DR-022-cdac-gain-error-specified-not-sized.md), ratifying DR-022 as `accepted` via #722/#753 to add the `Gain error, systematic` row below as `DRAFT` without resizing anything, and issue #755's follow-on closure path [DR-025](../../spec/decision-records/DR-025-cdac-gain-error-closure-path.md) remains `proposed` and unimplemented — §7 Item 8 carries their dated tracking state) before a fresh 9-corner re-run could show a circuit fix. **Citation note (this pass)**: that record is also what `sim/full-conversion-transient/records/LATEST` resolves to (verified against the pointer file this pass); the pointer is `records/LATEST`, not `reports/LATEST` as this row previously wrote it, and this row now cites the record by full path so the citation does not depend on the pointer at all. See §7 Item 8 for the full campaign history and root causes. The four *mechanism-level* timing-budget checks below (a)–(d) are a distinct, narrower claim (does each stage clear its DR-006 phase budget in isolation) from this whole-ADC *code-correctness* campaign (does the assembled loop converge to the right code) — both are now evidenced, and both are open in different ways. The 1.2–12 MHz timing budget itself is still a mechanical consequence of the DRAFT rate range, not independently derived ([DR-006](../../spec/decision-records/DR-006-sar-sequencer-bit-count-and-timing-budget.md)). (a) The CDAC array's own settling is now **PVT-complete** (full ratified OAT grid, 9 corners), and was re-qualified 2026-12-28 on the current `open_pdks` pin by issue #811's batch replay of the same 54 decks (eight corners read the October figures at all five printed decimals; `ff_27c_1.80v` moved 10.5121 → 10.5445 ns, +0.0324 ns, tracked in issue #1361): binding corner `tt_27c_1.62v` at 13.2466 ns (bit 8/MSB, rise), 6.3× inside the DR-006-derived 83.333 ns phase budget; fastest corner `tt_27c_1.98v` at 10.3138 ns (8.1×); worst-to-best spread only 1.28× across the grid, and the tt/27 °C/1.8 V point sits at 11.3994 ns. **Re-measured 2026-10-01 (#498)** against DR-019's grid-legal `C_u` (`W=L=1.8988 → 1.9000 µm`, +0.116% capacitance): this mechanism's own time constant is `tau_i = R_on·C_i·(1 − C_i/C_total)`, linear in `C_u`, so the prediction was +0.116% on every row — measured, the binding corner went 13.2312 → 13.2466 ns (+0.116%) and the tt baseline 11.3861 → 11.3994 ns (+0.117%). Nothing else moved: same binding and fastest corners, same 6.3×/8.1× margins, same 1.28× spread, same 7 bit-0 rows without a crossing. All 9/9 corners clear the budget — not the bottleneck anywhere on the grid. A secondary, non-gating finding: the smallest-swing diagnostic row (bit 0, ~0.2% of VDD swing) failed to produce a 99%-settling crossing at 5/9 corners, root-caused (confirmed window-invariant out to 300 ns, not asserted without evidence) to a small, genuine, already-converged offset between the real simulated circuit and the analytic closed-form ideal — negligible against bit 8's own ~1.8 V swing but exceeding 1% of bit 0's own ~4 mV swing at some corners; bit 8 (the array's own true worst case, confirmed by its own tau_i(i) derivation) crossed cleanly at all 9/9 corners, so this does not affect the worst-case finding (see §7 Item 2 for the full root-cause trace). (b) The comparator's decision delay is now PVT-complete after issue #175 (DR-004 Amendment A) closed the reset-integrity defect: 9/9 corners' Vindiff = 0 mV negative control HELD, all 27/27 input-driven points decided, binding corner `tt_27c_1.62v` at +0.5 mV = 4.3575 ns, 19.1× inside the DR-006 budget (see §7 Item 2 and the now-resolved §7 Item 3). (c) The SAR sequencer's own CLK-to-phase-output logic delay is now **PVT-complete** (full ratified OAT grid, 9 corners), covering all 11 of its own ring-sequencer phase transitions at every corner (99 phase measurements), and was re-qualified 2026-12-27 on the current `open_pdks` pin by issue #811's batch replay of the same decks (seven corners read the September figures at all five printed decimals; `ff_27c_1.80v` moved +0.00145 ns and `ss_27c_1.80v` −0.00022 ns): binding corner `ss_27c_1.80v` at 0.4235 ns (phase `b1`), 196.8× inside the DR-006 budget; fastest corner `tt_27c_1.98v` at 0.2486 ns (335.2×); worst-to-best spread only 1.70× across the grid. All 9/9 corners clear the budget by more than two orders of magnitude — the smallest of the four mechanisms measured, and not the bottleneck at any ratified corner. (d) **The sampling front end's own acquisition of a new, worst-case (rail-to-rail) differential input value is now ALSO PVT-complete (full ratified OAT grid, 9 corners) — and it is the only mechanism of the four found NOT to clear the budget, at EVERY ratified corner**: the single-corner (`tt`/27 °C/1.8 V) finding of a 23.43 mV residual (~13.3× the provisional differential LSB's half-step), traced to the bootstrap precharge PFET `Sa`'s imperfect off-state once `BOOST_x` is boosted above `VDD`, was not a corner-specific artifact — every one of the 9 ratified corners exceeds the half-LSB reference scale, with a binding corner of `tt_27c_1.62v` at 67.19 mV (~38.2× the half-LSB, 2.9× worse than the tt/27 °C/1.8 V baseline) and a best corner of `tt_27c_1.98v` at 9.00 mV (~5.1×). This is the opposite outcome from mechanisms (a)–(c); the front end's own acquisition, not the CDAC, comparator, or sequencer, is the likely bottleneck for an end-to-end sample-rate figure at the fast end of the DRAFT range, across the full ratified PVT grid, not just one corner — strengthening, not merely narrowing, the open item, and consistent with DR-006's own deferred "non-uniform phase allocation" alternative. The design-fix follow-up this finding implies (a topology/sizing fix for the bootstrap precharge PFET `Sa`, or adopting the non-uniform-phase-allocation alternative) is now tracked as issue #236, filed this pass, since this document compiles evidence rather than designing circuit fixes. **Update this pass (2026-09-08): issue #236 closed with a circuit fix, not a phase reallocation — `design/sampling_frontend.sch`'s uniform DR-006 phase budget is UNCHANGED.** Instrumenting `BOOST_x` directly isolated two independent limiters, both fixed: (1) `Sa`'s gate moved from `SAMPLE` to the switch's own gate node `G_{p,n}` — `Sa`'s source is the boosted node itself, so gating it from a VDD-level `SAMPLE` left `V_sg ~= VIN` (an ON device discharging `BOOST_x` throughout the sample phase, not a leaky off one); gating it from `G_{p,n}` instead (GND during hold via `Sd`, shorted to `BOOST_x` by `Se` during sampling) makes `V_sg ~= 0`, genuinely off; (2) once (1) was applied, the common-mode reference transmission gate `Cmswn/Cmswp` — in series with `Csamp` on the acquisition path via the floating `BPREF_x` node — was the limiter that remained, fixed by widening it from W=1 µm to W=16 µm. Re-running the full ratified PVT grid ([`sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md`](../../sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md)) with both fixes applied: **all 9/9 ratified corners now clear the DR-006 worst-case (12 MHz) phase budget, worst case 0.380 mV (`tt_27c_1.62v`, ~0.2× the half-LSB) vs. the pre-fix 67.19 mV (~38.2×) at the same corner** — the sampling front end's own acquisition is no longer the standout bottleneck the pre-#236 schematic made it, alongside mechanisms (a)–(c). **Update (2026-12-28, issue #811): that grid was replayed on the batch fleet under the current `open_pdks` pin, and every corner reads the September record's printed residual** — [`sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md`](../../sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md), now that flow's `records/LATEST`, supersedes the September record above. It is a replay, not a re-measure: the predecessor's nine committed decks supply the circuit body (the archived DUT snapshot, byte-identical), the eight `.meas` cards and the `.tran` arguments, each supply-derived literal carried as a per-corner parameter, and run as ONE `klt sim` request (nine units, 9/9 complete) under the predecessor's own `sim/spiceinit` settings; at all nine corners the worst node and both residuals equal the September figures at all four printed decimals (binding `tt_27c_1.62v`, `TOP_P`, −0.3800 mV at the budget read and −0.0100 mV at the confirm read), so no past-tolerance issue arises. Executing worker: `open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47 (binary sha256 `b53a1e33…784c9e`), against the September run's `c6d73a3` on ngspice-46. **Update this pass (2026-09-26): that grid reads the front-end fragment ALONE, and mechanism (d) has now been re-measured at the load the top level actually presents** — `design/sar_adc_top.sch` ties the same `TOP_P`/`TOP_N` to the CDAC array too, so the assembled top-plate load is the front end's own `Csamp_p`/`Csamp_n` (~4.43 pF/side, DR-004) **plus** the array's own ~4.43 pF/side of bit capacitance: roughly double what the record above was run against. Same stimulus, same two fixed-time probe instants, same 9 ratified OAT points, only the load differs ([`sim/sampling-cdac-handoff/records/20260926-231457-ebf79e8.md`](../../sim/sampling-cdac-handoff/records/20260926-231457-ebf79e8.md), this campaign's own new `--corners` mode; replaced 2026-10-01 by [`sim/sampling-cdac-handoff/records/20261001-135431-7487784.md`](../../sim/sampling-cdac-handoff/records/20261001-135431-7487784.md), issue #498's re-run of that grid against DR-019's resized `C_u` at the production 1.9000 µm plate: the binding-corner residual moves 0.9260 → 0.9280 mV, i.e. very slightly larger as more top-plate capacitance predicts, and all 9/9 corners still land inside the reference scale; that record was this flow's `records/LATEST` until the 2026-11-21 DR-027 candidate-plate study below, and the December replay of it named next holds the pointer again until the end-of-SAMPLE replay cited beside it). **Update (2026-12-28, issue #811): that assembled-load grid was replayed on the batch fleet under the current `open_pdks` pin, and every reading equals the October record's printed tables** — [`sim/sampling-cdac-handoff/records/20261228-090332-48830138.md`](../../sim/sampling-cdac-handoff/records/20261228-090332-48830138.md), that flow's `records/LATEST` from 2026-12-28 until the end-of-SAMPLE replay cited beside it, supersedes the October record above. It is a replay, not a re-measure: the predecessor's nine committed grid decks supply the circuit body (the archived DUT snapshot, byte-identical), the four `.meas` cards and the `.tran` arguments, each supply-derived literal carried as a per-corner parameter, and its two code-state control decks are the unchanged generator's own; the eleven run as three `klt sim` batch requests (nine units plus two single-unit controls, 11/11 complete) under the predecessor's own `sim/spiceinit` settings; all nine corners' worst node and both residuals, and all six per-side control readings, equal the October figures at all four printed decimals (binding `tt_27c_1.62v`, `TOP_N`, +0.9280 mV at the budget read and +0.0290 mV at the confirm read), so no past-tolerance issue arises. Executing workers: `open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47 (binary sha256 `b53a1e33…784c9e`, one digest across the three jobs), against the October run's `c6d73a3` on ngspice-46. **All 9/9 corners still clear the DR-006 worst-case (12 MHz) phase budget at the assembled load**: binding corner `tt_27c_1.62v` at 0.926 mV (0.53× the provisional differential half-LSB reference scale) against the front-end-only grid's 0.380 mV at that same corner — a factor ~2.4 for the doubled load — and every other corner at or below 0.053 mV. So mechanism (d)'s PVT-complete status is now a statement about the assembled load, not only about the front end in isolation; before this pass the qualifier belonged in this cell, and the reason it is gone is a measurement, not a rewording. The one pre-existing combined-load figure in the tree — 5.33 mV single-ended at one directional `ss` point in [`sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md`](../../sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md), which that record itself deferred to "a future timing pass" and which the December end-of-SAMPLE replay cited beside it reproduced reading for reading under the current pin — is retired by the new grid rather than by argument: it predates #236 and measured a different quantity (the error at the end of a 400 ns SAMPLE window, not the residual at the DR-006 budget). The new record **extends rather than supersedes** it, because that record's own question (does the array's previous code corrupt the sampled value) is answered and still stands — the new run reproduces its code-state independence at the baseline corner as its own control (worst-node residual varies by 0.010 mV across all three previous-code states). This does not itself produce an end-to-end sample-rate figure (still open, per the summary cell above). Three things this fix touched were explicitly NOT re-derived by #236 itself: `sim/vcm-drive-budget/`'s R_source/C_decouple budget (the wider `Cmsw` draws more peak current from the shared `VCM` rail), and `layout/sampling-frontend/`'s LVS match and `layout/sar-adc-top/`'s composition of it (both stale against the schematic's new `Sa` gate net and `Cmsw` width) — tracked as follow-up issue #245 (and its own follow-up, #248) rather than asserted clean here. **Update this pass (2026-09-15): all three have since been re-derived (issues #245/#248 via PRs #249/#250, merged 2026-09-08), closing this gap.** `layout/sampling-frontend/`'s reference netlist and drawn geometry were updated to match the post-#236 schematic and re-verified DRC-clean/LVS-clean (24/24 devices, 17/17 nets, 12/12 pins, all three negative-control fixtures still correctly mismatching) — [`layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md`](../../layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md) (issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor, the current `reports/LATEST`; its GDS is byte-identical to the superseded record's and its `drc.json` and `lvs.json` are equal as parsed JSON), which superseded [`layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md`](../../layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md) (issue #733's 2026-10-27 via1-pad-widening re-run, then `reports/LATEST`; its `drc.json` and `lvs.json` differ from the superseded record's only in input hashes), which superseded [`layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md`](../../layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md) (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`, then `reports/LATEST`; its `drc.json` and `lvs.json` are byte-identical to those of [`layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md`](../../layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md), the previous `reports/LATEST`, and only the PDK-commit, PDK-root and repo-commit lines of `record.md` differ), the earlier record having been re-pointed 2026-09-24 onto issue #377's `GND` pin promotion (same 24/24/17/17/12/12 counts; supersedes `20260918-191227-935ce76`). `layout/sar-adc-top/`'s composition was re-run against the updated sub-block GDS — DRC clean, and its LVS device-match verdict came back numerically identical to the pre-#245 baseline (869/869/794 devices, 444/446/412 nets, the same mismatch categories), confirming the pre-existing `combine_devices`-scoping gap (§7 Item 1) is unaffected and no new blocker was introduced — [`layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md`](../../layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md), superseded 2026-09-24 by issue #355's digital supply-rail tie, then by #362's analog ground pad (`20260924-214710-b323061`), then by issue #377's analog ground mesh (`20260924-234053-66dca3c`), then on 2026-09-26 by issue #440's placement of DR-017's two per-domain decoupling capacitors (`20260926-081248-203cca3`), and later the same day by issue #465's 2×2 via arrays at those four decoupling ties (`20260926-184816-e1176e3`), and on 2026-10-01 by issue #401's re-composition of the top level against the current schematic, [`layout/sar-adc-top/reports/20261001-022205-455b772/record.md`](../../layout/sar-adc-top/reports/20261001-022205-455b772/record.md), and later the same day by issue #501's re-composition against DR-019's resized `cdac_array`/`halflsb_offset`, [`layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md`](../../layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md), and on 2026-10-03 by issue #103's re-measurement of that same composition on an unreleased `klt` build (PR #534), [`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `sar_adc_top.gds` is byte-identical to that record's, its `record.md` differs from that record's only in the record-stamp and repo-commit lines, and its `compose.json` `bbox_um` is unchanged), superseding [`layout/sar-adc-top/reports/20261027-193335-4433671f/record.md`](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`: issue #738's 2026-10-27 met2-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `record.md` differs from that record's only in the repo-commit line and the DR-009 dummy-load wire areas (`COMP_OUT` 258.271 → 258.286 µm², `OUTN_NC` 241.379 → 241.394 µm², imbalance 6.5% in both), and its `compose.json` `bbox_um` is unchanged; this pass did not investigate what moves the wire areas), superseding [`layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md`](../../layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins, the same four mismatch categories and the same composed `bbox_um` as the record it supersedes; the one difference in the LVS summary is that the `device.geometry_not_compared` warning is absent, 68 → 67. The record it supersedes and the one before it carry the unreleased `klt 0.6.0+g65b1b4d9b6e6` build string and this one carries `0.6.0`, and the pad geometry also changed, so two things differ and the absence is not attributed to either; issue #733 did not investigate it), superseding [`layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md`](../../layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md), the previous `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts and composed `bbox_um` are identical to [`layout/sar-adc-top/reports/20261003-041400-571f036/record.md`](../../layout/sar-adc-top/reports/20261003-041400-571f036/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) (#355's was the first hop whose DRC/LVS verdict is NOT field-identical: 21/21/21 pins and 88 mismatches, an improvement; #362 moved the pins to 21/22/22; #377 moved nothing at all; #440 moved devices 869 → **871** on both sides with 804 matched and one more `device.unmatched` entry, 88 → **89**; #465 moved nothing; and #401 moved the most of any hop — 871 → **1095** devices on both sides, **1046** matched, 89 → **67** mismatches — because it composes `top_glue` + `halflsb_offset` in place of the DR-008-superseded `seln_inverters` bank, i.e. it changes what the compare is *of* rather than how a net is drawn; and #501 moved not one DRC/LVS field, the mismatch list being identical entry-for-entry; and #103's 2026-10-03 re-measurement moved only the mismatch count, 67 → **68**, by one new `device.geometry_not_compared` warning the newer build emits, every one of the 66 error entries and every device/net/pin count unchanged — and none of the eight is a simulation, so this row's UNMEASURED status is untouched). **Both citations re-pointed 2026-09-16** off the `20260908-070934-80df05e` / `20260908-072857-80df05e` records that originally established these two claims, again 2026-09-18 off `20260915-120718-1e90b14` / `20260915-234004-76f48b9` onto issue #326's minimum-area re-runs (`20260918-191227-935ce76` / `20260918-191315-935ce76`), and the `layout/sar-adc-top/` half once more 2026-09-19 onto this issue's own `--abstract-cells` ablation-probe re-run (`20260919-050355-fb11617`), and 2026-09-23 onto issue #103's `klayout-tools==0.6.0` pin-bump re-run (`20260923-131726-fa1e0af`); each is its own flow's current `reports/LATEST` — every hop again field-identical on `drc.json` and `lvs.json` to the record it supersedes — the first §4 row found stale by this document's new [citation gate](check_proposal_citations.py) rather than by a hand re-read, and stale since 2026-09-08 (every other §4 row had been re-pointed in the meantime; this one, buried mid-narrative in the sample-rate cell, had not). Neither number above moves, and that is verified from the artefacts rather than assumed from the re-runs' intent: `layout/sampling-frontend/`'s `lvs.json` is field-identical across the two records (`status: "match"`, 24/24 devices, 17/17 nets, 12/12 pins, `category_counts: {device.body_unverified: 1, topology: 1}`) with `drc.json` clean in both, and all three negative controls still mismatch in the current record; `layout/sar-adc-top/`'s `lvs.json` is likewise field-identical (`status: "mismatch"`, `mismatch_count: 98`, `error_count: 97`, 869/869/794 devices, 444/446/412 nets, 19/19/19 pins, `category_counts: {device.unmatched: 75, net.merged: 12, net.split: 10, topology.flattened: 1}`) with `drc.json` clean in both. What the newer records add is provenance, not verdicts: both were re-run under `klayout-tools` `v0.5.0` rather than `0.4.0` (the sampling front end's MIM-cap arrays grow 0.92 µm in y under `v0.5.0`, the same growth §4's Area row already tracks — it changes no device, net, or pin count), and the top-level record additionally carries PR #287's capacitor-device-class restore. A follow-up pass (#250) then folded `layout/sampling-frontend-wells/` (issue #122) forward onto the same post-#236 device table too (byte-identical composed GDS confirmed, so `layout/sar-adc-top/`'s own composition needed no further re-run) and took the VCM drive budget's remaining `--corners` legs to the full ratified PVT grid — see §7 Item 6 for that budget's own (materially different, and looser) post-#236 results | [`sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md`](../../sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md) (CDAC mechanism, single-corner first pass); [`sim/cdac-bit-trial-settling/records/20260907-013225-5f176a6.md`](../../sim/cdac-bit-trial-settling/records/20260907-013225-5f176a6.md) (CDAC mechanism, full ratified PVT grid, PVT-complete — extends, does not formally supersede, the single-corner record; itself replaced 2026-10-01 by the DR-019 re-run beside it); [`sim/cdac-bit-trial-settling/records/20261001-140017-7487784.md`](../../sim/cdac-bit-trial-settling/records/20261001-140017-7487784.md) (the production-plate 1.9000 µm grid mechanism (a) above quotes, issue #498's re-run of the identical 54-deck grid against DR-019's resized `C_u` — see (a) for the measured +0.116% and what did not move; it was this flow's `records/LATEST` until the 2026-11-21 candidate study beside it); [`sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md`](../../sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md) (the same 54 committed decks replayed as six `klt sim` batch requests under `open_pdks` `f6eeac7` on 2026-12-28, issue #811 — now that flow's `records/LATEST`, superseding `20261001-140017-7487784`); [`sim/comparator-decision/records/20260906-074451-7724af3.md`](../../sim/comparator-decision/records/20260906-074451-7724af3.md) (comparator mechanism, full grid, PVT-complete); [`sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md`](../../sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md) (sequencer mechanism, single-corner first pass); [`sim/sequencer-logic-delay/records/20260906-230516-0904419.md`](../../sim/sequencer-logic-delay/records/20260906-230516-0904419.md) (sequencer mechanism, full ratified PVT grid, PVT-complete — extends, does not formally supersede, the single-corner record); [`sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md`](../../sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md) (the same nine committed decks replayed as ONE `klt sim` batch request under `open_pdks` `f6eeac7` on 2026-12-27, issue #811 — now that flow's most recent record, superseding `20260906-230516-0904419`); [`sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md`](../../sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md) (front-end acquisition mechanism, single-corner first pass, pre-#236); [`sim/sampling-acquisition-settling/records/20260906-211700-00d26af.md`](../../sim/sampling-acquisition-settling/records/20260906-211700-00d26af.md) (front-end acquisition mechanism, full ratified PVT grid, pre-#236, superseded); [`sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md`](../../sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md) (front-end acquisition mechanism, full ratified PVT grid, post-#236 fix, PVT-complete, all 9/9 corners clear the budget); [`sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md`](../../sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md) (the same nine committed decks replayed as ONE `klt sim` batch request under `open_pdks` `f6eeac7` on 2026-12-28, issue #811 — now that flow's `records/LATEST`, superseding `20260908-051436-6ccd72d`); [`sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md) (the interface *precondition* on mechanism (d) — how much external `VCM` drive resistance the front end tolerates while still acquiring inside these windows; full ratified PVT grid, bare `R_source`, DR-006 worst-case window, post-#236 — the record this campaign's current `records/LATEST` resolves to; it supersedes `20260908-100413-f3e2914`, which it re-ran on the batch fleet under `klt sim` — issue #881 — with no corner's budget changing) and [`sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md) (the same budget's `C_decouple` axis at the legacy window, full grid, post-#236; it supersedes `20260908-115336-f3e2914` under the same issue #881 re-run, and no corner's budget changed. That record's own Result section no longer claims a decoupling rescue: at every ratified corner the bare `R_source` sweep stayed inside 1 provisional LSB, so `marginal_r_source()` returned its fallback and there was nothing for decoupling to rescue; all four post-#236 legs are listed in §7 Item 6, which is also where this budget's own open item lives). This last campaign is indexed under this row in [`sim/spec-coverage.json`](../../sim/spec-coverage.json) — "rather than under a row of its own", since it measures the same quantity as the acquisition bench with the `VCM` drive made non-ideal — and was cited only from §7 until this pass, which check 11 reports as a gap in this row rather than in that section. **Added this pass (2026-11-13, issue #841)**: the same interface precondition on the REFERENCE side is now measured too — [`sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`](../../sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md), the whole `design/sar_adc_top.spice` driven through a series `R_ref` on each of `VREFP`/`VREFN`, 54 units over the full ratified 9-corner grid in one `klt sim` request, every error referenced to that corner's own `R_ref = 0` control row rather than to the ideal code (which matters here precisely because this row's own campaign above reports the two near-full-scale inputs failing at every corner — that pre-existing error sits in both sides of the comparison and is not charged to the reference drive). The tolerated resistance is 200–800 Ω per corner at the 1 LSB tier and 5–800 Ω at the 0 LSB tier; `5 Ω` is a simulated point of the sweep and moves no captured code at 9/9 corners — on the four of five inputs that can register movement, the fifth (`+0.78·V_REF`) being already clipped at full scale in every control row, excluded from the count rather than carried as a zero, and not bounded by this campaign at all. It is informational against this DRAFT row exactly as the `VCM` budget is: it grades nothing, changes no spec row, and bounds only a pure series resistance at the DR-006 worst-case `f_clk` — not bus or pad capacitance, not inductance, not any other loading of a shared line (see §7 Item 11 route (iii), which is what asked for it). **Update (2026-12-19, issue #836):** the reference-side precondition now has its shared-analog-bus extension — [`sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md`](../../sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md): the same DUT with each reference pad behind a fixed 5 Ω switch (the published ceiling of "less than 5 ohms"), a swept bus capacitance and a swept bus-side source impedance, 171 units over the full ratified 9-corner grid in one `klt sim` request, every error referenced to that corner's own ideal-drive control row, and a grid-selection bound of 200 ns on `r_src * c_bus`. The captures describe the five-input transient stimulus. At the 0 LSB tier the largest source impedance passing at every corner is 0 Ω — the switch alone — at every swept capacitance; at the 1 LSB tier it is 195 Ω with no bus capacitance and 795 Ω at 10 pF. The effect can reverse as capacitance increases. At 795 Ω and TT/27 °C/1.80 V, the 0 LSB grade goes fail, pass, fail at 0, 10 and 100 pF. The record's `c_bus = 0` column re-measures the series sweep above inside the same request (44 of 45 rows agree). It is informational against this DRAFT row exactly as its parent is: it grades nothing, changes no spec row, chooses no route of Section 7 Item 11, and models nothing of the other projects' loading or of the bus's high-frequency behaviour (§7 Item 11 reports the result). **Update (2026-11-13, issue #847):** the same interface precondition now has its INPUT-side twin — [`sim/input-drive-budget/records/20261113-110421-e03343e.md`](../../sim/input-drive-budget/records/20261113-110421-e03343e.md) (how much series source resistance the `VINP`/`VINN` pads tolerate while the front end still acquires a new full-scale differential input inside these same windows; full ratified PVT grid, both acquisition windows, 9/9 corners complete). Before it, no `sim/` testbench put any source impedance on the signal inputs at all. At the DR-006 worst-case (83.333 ns) window the 1-LSB budget is **1 kΩ** at eight corners and **300 Ω** at the binding corner `tt_27c_1.62v`; at the legacy (400 ns) window it is 10 kΩ at all nine. At the swept external source resistance of **1 kΩ per input pad**, the magnitude of the sampled differential acquisition error at 83.333 ns is at most 0.1804 LSB at eight corners and 1.67 LSB at `tt_27c_1.62v`, relative to each corner’s zero-resistance control. The DRAFT Kickback row uses a fixed 1 kΩ source at each embedded comparator input (`TOP_P` and `TOP_N` in the assembled ADC) to measure peak pin disturbance. The acquisition campaign grades no spec row and proposes no sample rate. This campaign is likewise indexed under this row rather than one of its own, for the same reason as the `VCM` twin above. **Update (2026-12-28, issue #811): the production-plate grid above was replayed on the batch fleet under the current `open_pdks` pin, and every corner still clears the budget** — [`sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md`](../../sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md), now that flow's `records/LATEST`, supersedes the October record above. It is a replay, not a re-measure: the predecessor's 54 decks supply their circuit body (the archived DUT snapshot, byte-identical) and their TRIG/TARG `.meas` cards, each supply-derived literal carried as a per-corner parameter, and run as six `klt sim` requests (one per (test_bit, direction) row, nine units each, 54/54 complete). The only deck difference that is not a consequence of one shared body per row is that each crossing card declares an unreached target as data rather than as a solver failure, so the predecessor's seven bit-0 non-crossings are reported as missing rows. Executing worker: `open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47 (binary sha256 `b53a1e33…784c9e`), against the October run's `c6d73a3` on ngspice-46. Eight of the nine corners read the October settling time at all five printed decimals; `ff_27c_1.80v` moved 10.51210 → 10.54450 ns (+0.03240 ns, +0.31%), the same corner where the sibling `cdac-array-transfer` bench's batch leg differed from its local baseline (issue #1013's diagnostic `20261120-231147-a71fe14a`, which ruled out the pin bump there and left the cause open); its cause is not attributed here and it is tracked in issue #{1361}. The binding corner is still `tt_27c_1.62v`, bit 8/rise, at 13.2466 ns (6.3×); the fastest corner is still `tt_27c_1.98v` at 10.3138 ns (8.1×); spread 1.28×. **Update (2026-11-23, issue #1033; supersedes this paragraph's 2026-11-21 form, whose records `20261121-092027-7bf45b81` / `20261121-092938-7bf45b81` were minted from decks later found to be wrong — floating CDAC switch bulks, bit-trial deadline reads 1 ns early — and are append-only history only):** this row's DRAFT `100 kS/s–1 MS/s` range now has its first measured re-derivation at a NON-production array size — the DR-027 candidate unit plate (3.3000 µm side, ~12.4 pF/side nominal, the resize the #1016 linearity study proposes), with the SEL/sampling switch sizes and binary weights deliberately UNCHANGED. Two candidate records, both over the full ratified 9-corner OAT grid and both DR-006 deadlines, the two 9-corner grids submitted as `klt sim` batch requests (the two single-corner code-state controls ran on the local backend, per their archived reports): [`sim/cdac-bit-trial-settling/records/20261123-000415-d1ce38af.md`](../../sim/cdac-bit-trial-settling/records/20261123-000415-d1ce38af.md) (that flow's `records/LATEST` from 2026-11-23 until the 2026-12-28 replay cited after it; CDAC bit-trial settling: binding 37.4541 ns, bit 8/rise at `tt_27c_1.62v`, 2.22× inside the 83.333 ns 12 MHz phase budget with the comparator (4.3575 ns) + sequencer (0.4237 ns) binding delays still fitting after it, 22.25× at the 833.333 ns 1.2 MHz end — the C_u-ratio prediction from the 1.9000 µm grid's 13.2466 ns was 37.51 ns, and the measured number matches to 0.2%) and [`sim/sampling-cdac-handoff/records/20261228-090332-48830138.md`](../../sim/sampling-cdac-handoff/records/20261228-090332-48830138.md) (the October assembled-load grid's eleven decks replayed as three `klt sim` batch requests under `open_pdks` `f6eeac7` on 2026-12-28, issue #811 — that flow's `records/LATEST` from 2026-12-28 until the end-of-SAMPLE replay beside it, superseding `20261001-135431-7487784`); [`sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md`](../../sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md) (issue #95's own pre-#236 end-of-SAMPLE check -- does the CDAC array's previous code corrupt the value the front end leaves on `TOP_P`/`TOP_N` at the end of a 400 ns SAMPLE window; replayed 2026-12-28 under `open_pdks` `f6eeac7`, issue #811: ten single-unit `klt sim` batch jobs, each the archived writer's own deck rebuilt on the archived DUT snapshot (the predecessor committed no deck), 10/10 complete, every settled volt and every error equal to the August record's printed table -- `0.7300 mV` at tt, PASS, and the directional `ss` reading `5.3300 mV`; now that flow's `records/LATEST`, superseding `20260824-231304-144edeb`) and [`sim/sampling-cdac-handoff/records/20261123-002026-730a33ea.md`](../../sim/sampling-cdac-handoff/records/20261123-002026-730a33ea.md) (that flow's `records/LATEST` from 2026-11-23 until that replay; the assembled-load acquisition at the same candidate plate, carrying the settling-versus-rate table that links both campaigns and the written verdict on this DRAFT row's endpoints: the **100 kS/s end HOLDS** — differential acquisition error −0.0002 mV at its binding corner `ss_27c_1.80v`, 0.00× the provisional half-LSB; measured time to enter and stay inside the half-LSB band 136.539 ns after the acquiring SAMPLE edge at the binding corner `tt_27c_1.62v`, 0.16× the 833.333 ns deadline but 1.64× the 83.333 ns one — while the **1 MS/s end DOES NOT HOLD**: the differential acquisition error exceeds the half-LSB reference at every one of the 9 corners, binding −23.7933 mV (13.54× the reference) at `tt_27c_1.62v`, with the unchanged sampling switch driving ~2.8× the array capacitance. A measured settling failure is a valid outcome per #1033; the study resizes nothing, and any row change goes through a decision record (DR-027's ratification path), never an edit of this DRAFT row. |
| ENOB | > 7.5 bit (target), stretch > 8.0 (DR-007 candidate, was > 9.0/9.5) | DRAFT (target value, not ratified) | **Informational only — no ratified line exists to grade against.** The current mean-case CDAC mismatch estimate of **8.507 bit** meets both DR-007 candidate targets (> 7.5 bit baseline and > 8.0 bit stretch). The worst-case estimate of **7.755 bit** meets only the baseline. Against the *original*, pre-DR-007 DRAFT row (> 9.0 / > 9.5) neither figure meets either bound. On 2026-09-06, before the DR-019 resize, DR-004 Amendment A's comparator-noise update (0.9591 to 0.8643 mV rms) moved the mean-case / worst-case estimates from 8.491 / 7.749 to 8.506 / 7.755 bit. Both retained the same outcomes against the candidate targets. **Correction**: this row previously headlined "DOES NOT MEET even the un-ratified DR-007 candidate", which overstated the shortfall — the source record's own scoring table marks the worst case as *meeting* the > 7.5 baseline, failing only the > 8.0 stretch (see §7 Item 4). **Re-pointed 2026-09-25** (issue #405, which minted this flow's first `records/LATEST` pointer): the DR-007-candidate citation now names `20260925-090023-c3a6872`, a same-inputs re-run of `20260906-173830-6f04f59` (identical `--cdac-mc-record`/target flags) that reproduces its figures byte-for-byte (8.506 / 7.755 bit) — the prior record is not wrong, just no longer this flow's `records/LATEST`; no verdict changes. **Re-composed 2026-10-01 (#498)** against DR-019's grid-legal `C_u`: this campaign executes no ngspice of its own, and one of its three composed inputs (the CDAC-mismatch term) moved, so it is re-composed on the re-run Monte Carlo record `20261001-124049-5207381`. The mismatch term's mean-case contribution goes 2.5281 → 2.5256 mV rms, total noise 2.8589 → 2.8567 mV rms, and mean-case ENOB **8.506 → 8.507 bit**; worst-case ENOB is unchanged at **7.755 bit** (that draw's max\|INL\| is bit-identical), so both met/unmet verdicts above stand exactly as stated. The new record also carries a `klt yield` table the superseded one could not produce, including its own "n=2, required_n_for_target=368, insufficient" verdict so the two-point set is not mistaken for a yield claim. **Per-draw re-derivation (#587, 2026-10-08) and n=40 yield envelope (#803 / #1015, 2026-11-06 / 2026-11-20)**: `20261008-233032-8bc3d1f.md` replaces the two-point aggregate set with 40 per-draw conditional analytical ENOB estimates from `20261001-124049-5207381`'s committed logs (min **7.755**, mean **8.531**, max **9.101** bit; mean-case / worst-case headline values **8.507 / 7.755** bit). Its markdown record recorded no yield verdict at mint time because `klt-yield-native` was not yet published to PyPI; once `klt-yield-native 0.1.0` published (2026-11-05; `sim/yield-requirements.txt`, `klayout-tools[yield]==0.8.0`), issue #803 (PR #808) minted [`sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json`](../../sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json) from the committed `.samples.json` against DR-007's unratified `min 7.5 bit`, `target_yield 0.99` candidate: all 40 draws pass (empirical yield `1.0000`, Clopper–Pearson 95% CI `[0.9119, 1.0000]`, sample stddev `0.316` bit, Anderson–Darling `A2* = 0.1758 ≤ 0.787` consistent with normal, `Cpk = 1.086`, `sigma_to_spec = 3.258`), yet `klt yield` returns `status: "fail"` with `sample_size.verdict = "insufficient"` (`required_n_for_target = 368` at this pass rate to claim `0.99` at 95% confidence, `required_n = 183` for `±0.01` half-width; no negative control declared). Issue #1015 (PR #1019) cites this envelope in `signoff/block-manifest.json` under `6.analog` (`unmet` / `check_failed`, `enob` unratified) | [`sim/enob-estimate/records/20261008-233032-8bc3d1f.md`](../../sim/enob-estimate/records/20261008-233032-8bc3d1f.md) (current `records/LATEST`; #587's per-draw re-derivation from `20261001-124049-5207381`: 40 conditional analytical ENOB estimates, one per real CDAC mismatch draw, for `klt yield` instead of two aggregates; post-DR-019 **8.507 / 7.755** bit mean-case / worst-case headline values and 7.755–9.101 bit per-draw range, candidate targets unchanged; the markdown record recorded no yield verdict at mint time, and issue #803 subsequently minted the companion [`sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json`](../../sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json) envelope cited by `signoff/block-manifest.json` `6.analog`; a conditional estimate across CDAC mismatch draws only, not a transient/FFT ENOB and not a joint Monte Carlo), superseding [`sim/enob-estimate/records/20261001-141249-7487784.md`](../../sim/enob-estimate/records/20261001-141249-7487784.md) (#498's re-composition on the resized `C_u`, superseding `20260925-090023-c3a6872`, which was itself the DR-007-candidate scoring composed from the post-amendment comparator noise); [`sim/enob-estimate/records/20260906-082749-7724af3.md`](../../sim/enob-estimate/records/20260906-082749-7724af3.md) (pre-DR-019 8.506 / 7.755 bit figures scored against the original > 9.0 / > 9.5 row — the record `docs/characterization-report.md` deliberately pins per #505 until DR-007 ratifies or is superseded); informational dynamic cross-check (issue #605): [`sim/full-conversion-transient/records/20261010-070734-f968286.md`](../../sim/full-conversion-transient/records/20261010-070734-f968286.md) — the first coherent-sine FFT on the whole transistor-level design, pinned ngspice-47, VALIDITY clean. It reports SNDR 2.17 dB / ENOB 0.068 bit at the tone amplitude (ideal quantizer on the same plan: 50.89 dB / 8.161 bit), but that figure is **not a clean converter measurement**: 31 of its 32 captured codes are within ±2 LSB of ideal, and a single conversion (conversion 9, near the zero crossing: 960 against an ideal 522, +438 LSB) dominates the error power and so the reported SNDR/ENOB (and very likely the SFDR). The outlier is tracked in issue #621: the runner now reports a per-code outlier diagnostic (bound 8 LSB; diagnostic-only, not a validity gate) for future records, and the re-run [`sim/full-conversion-transient/records/20261010-204225-57a55c1.md`](../../sim/full-conversion-transient/records/20261010-204225-57a55c1.md) (supersedes it for reporting; bit-identical codes) adds a read-only conversion-9 trace showing the comparator-input top plate TOP_P making the normal bit-4 step (0.860 V at the phase-5 mid-evaluate probe), then dropping to -0.505 V later in that same phase before capture and held below ground thereafter. Root cause (issue #621): the switching-event re-runs [`sim/full-conversion-transient/records/20261011-021527-8d0c19a.md`](../../sim/full-conversion-transient/records/20261011-021527-8d0c19a.md) and [`sim/full-conversion-transient/records/20261011-022915-877794b.md`](../../sim/full-conversion-transient/records/20261011-022915-877794b.md) (default ngspice settings, bit-identical stream, each superseding the previous) observe the already-rejected registers DOUT8/7/6 and DOUT2 switching 0→1 together, with no CLK rising edge, during the comparator's phase-5 regeneration. Their P bottom plates then pull TOP_P below ground. The solver control [`sim/full-conversion-transient/records/20261011-023419-877794b.md`](../../sim/full-conversion-transient/records/20261011-023419-877794b.md) (only `.options reltol=1e-4 method=gear` added) shows no such event: conversion 9 = 521 vs ideal 522, 0 outliers, SNDR 52.00 dB / ENOB 8.345 bit (ideal quantizer 50.89 dB / 8.161 bit on this N=32 plan). The inferred root cause is a numerical artefact of the default solver settings, not a converter decision. The control is a control, not replacement evidence. It grades nothing and no target value changes. **Reference re-mint (issue #638, DR-023):** [`sim/full-conversion-transient/records/20261011-110009-320dbc6.md`](../../sim/full-conversion-transient/records/20261011-110009-320dbc6.md) is the reference coherent-sine capture under `reltol-gear` (pinned ngspice-47, same N=32 / bin 7 / 0.25·V_REF plan), superseding `20261011-022915-877794b`. Its validity gate is clean: 32/32 phase structure, no missing measurement, peak bin = drive bin, no clipping, 0 outliers above 8 LSB, max \|error\| 2 LSB. Its 32 captured codes match the solver control `20261011-023419-877794b` code for code, and they match `20261011-022915-877794b` everywhere except conversion 9 (521 instead of 960). The unmodified stream gives SNDR 52.00 dB / ENOB 8.345 bit / SFDR 54.98 dB, against 50.89 dB / 8.161 bit for the ideal quantizer on this plan, where the excess is short-record estimator variance. This remains informational: one corner, N=32, no noise sources and -12 dBFS, so the DRAFT ENOB row is not graded and no target changes. **PDK re-run (issue #810):** [`sim/full-conversion-transient/records/20261106-193045-7bdf8c4.md`](../../sim/full-conversion-transient/records/20261106-193045-7bdf8c4.md) supersedes `20261011-110009-320dbc6` under `open_pdks` `f6eeac7` and `ngspice-46` (same DUT netlist sha256, coherent-sine fragment sha256, and `reltol-gear` solver policy; wall-clock 1430 s vs. 700 s) and reproduces all 32 captured codes, SNDR 52.00 dB, ENOB 8.345 bit, and SFDR 54.98 dB identically. The capture uses a different stimulus from the DC corner campaign [`sim/full-conversion-transient/records/20261226-163824-9b7df16.md`](../../sim/full-conversion-transient/records/20261226-163824-9b7df16.md) (a 2026-12-26 corner-campaign record; [`sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`](../../sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md) is the flow's current `records/LATEST`, issue #811's batch replay with identical measurements at every corner — issue #757's 2026-12-26 re-run on the current `open_pdks` pin, with captured codes identical at every corner to its predecessor [`sim/full-conversion-transient/records/20261011-112119-188e94c.md`](../../sim/full-conversion-transient/records/20261011-112119-188e94c.md), itself re-minted under the same solver policy; FAIL at every ratified corner), and this one small-amplitude, single-corner capture neither confirms nor retires that campaign's findings |
| INL / DNL | ≤ ±2.0 LSB (target, DR-007 candidate, was ≤ ±1 LSB) | DRAFT (target value, not ratified) | **Informational only**. **Current evidence (#811, 2026-12-28)**: `20261228-204819-976fcee7.md` re-simulates the DR-019 campaign's 80 decks on the batch fleet under `open_pdks` `f6eeac7` (`Supersedes: 20261115-014818-7adcfe77`) and `20261228-204505-5db9aaa5.md` does the same for the pre-DR-019 campaign (`Supersedes: 20260828-005006-0c70212`); all 3520 printed levels in each equal the earlier logs, so the figures that follow are unchanged. Empirical yield 0.8250 `[0.6722, 0.9266]` (DNL) / 0.9250 `[0.7961, 0.9843]` (INL) at N=40 (95% Clopper–Pearson CI) against the *original* ≤ ±1 LSB target's 0.99 yield bar — `klt yield` reports `status: "fail"` and sample-size verdict `insufficient` (`required_n_for_target = null`, because both observed pass rates sit below 0.99; no negative control declared). **Post-DR-019 re-run (#498, 2026-10-01) and freshness-pinnable envelope re-mint (#912 / #1015, 2026-11-15 / 2026-11-20)**: `20261001-124049-5207381.md` re-ran the same N=40, seed=1 `tt_mm` campaign on DR-019's grid-legal `1.9000 µm` plate (`C_u = 8.6640 fF`, replacing `20260828-005006-0c70212.md` in prose), giving mean max\|DNL\| `0.7828` (was `0.7833`), population stdev `0.3080`, max `1.9716` LSB, and mean max\|INL\| `0.7184` (was `0.7191`), population stdev `0.2059`, max `1.3147` LSB, with identical empirical yields (`0.8250` / `0.9250`). Issue #912 (PR #938) re-parsed those identical committed logs with no new ngspice run (`20261115-014818-7adcfe77.md`, `Supersedes: 20261001-124049-5207381`) to mint a freshness-pinnable `klt yield` envelope pinned to a committed `.samples.json` ([`sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json`](../../sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json); `klt 0.8.0` / `klt-yield-native 0.1.0`; sample stdev `n−1`: `0.3120` DNL / `0.2085` INL LSB; `Cpk = 0.2321` with Anderson–Darling `A2* = 0.9110 > 0.787` rejected on DNL, `Cpk = 0.4501` with `A2* = 0.3007` consistent on INL). Until #811's replay, `docs/characterization-report.md` cited that Markdown record and item `6.analog` cited its JSON envelope; both now cite `20261228-204819-976fcee7` (`unmet` / `check_failed`, `inl_dnl` unratified). **DR-007 ±2.0 LSB candidate and `klt_yield_native` wheel status (reconciled 2026-12-03)**: a re-scoring against DR-007's wider ±2.0 LSB candidate exists in-repo (`20260828-022618-f36913e.md`, a pre-DR-019 pure re-parse of `20260828-005006-0c70212`'s 40 draws): every sampled draw falls inside ±2.0 LSB (max\|DNL\| = 1.9716 LSB, max\|INL\| = 1.3147 LSB), and that record produced no `klt yield` JSON when minted because `klt-yield-native` was then unpublished. That upstream wheel-packaging gap is now **closed** — `klayout-tools#2531` closed `completed` on 2026-10-03 (after the 2026-10-02 operator ruling to publish prebuilt wheels), `klayout-tools#2900` closed `completed` on 2026-10-29, `klt-yield-native 0.1.0` published to PyPI on 2026-11-05, and `sim/yield-requirements.txt` (`klayout-tools[yield]==0.8.0`) resolves cleanly — but no `±2.0 LSB` candidate re-parse or `klt yield` envelope has been minted on the DR-019 draws since publication, so there is **still no machine-checked yield-fraction verdict against DR-007's ±2.0 LSB candidate**, and N=40 remains too small for a 0.99 yield claim at 95% confidence in any case (`required_n_for_target = 368` even at 40/40 passing). On DR-007's deferred redesign path toward `≤ ±1 LSB` at 0.99 yield, issues #1016 (CDAC linearity redesign), #1031/#1032 (carry-through and `N ≥ 368` fleet MC campaign, blocked), and #1118 (CDAC MC deck `mult=` bit-weighting audit) remain open. Not graded met/unmet here: the candidate bound is not ratified | [`sim/cdac-array-transfer/records/20261228-204819-976fcee7.md`](../../sim/cdac-array-transfer/records/20261228-204819-976fcee7.md) is the Markdown record cited by `docs/characterization-report.md`. It scores new draws of the DR-019 campaign against the original ≤ ±1 LSB bound. Item `6.analog` in `signoff/block-manifest.json` cites the companion yield envelope [`sim/cdac-array-transfer/yield-reports/20261228-204819-976fcee7.json`](../../sim/cdac-array-transfer/yield-reports/20261228-204819-976fcee7.json). The pre-DR-019 campaign's replay is [`sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md`](../../sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md). Earlier records include [`sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md`](../../sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md) (the #912 re-grade of the #498 draws); [`sim/cdac-array-transfer/records/20261001-124049-5207381.md`](../../sim/cdac-array-transfer/records/20261001-124049-5207381.md) (#498's underlying DR-019 `1.9000 µm` N=40 MC simulation record, prose replacement of the pre-resize run below); [`sim/cdac-array-transfer/records/20260828-005006-0c70212.md`](../../sim/cdac-array-transfer/records/20260828-005006-0c70212.md) (historical pre-DR-019 `1.8988 µm` original ≤ ±1 LSB scoring); [`sim/cdac-array-transfer/records/20260828-022618-f36913e.md`](../../sim/cdac-array-transfer/records/20260828-022618-f36913e.md) (DR-007-candidate ±2.0 LSB re-scoring of those pre-DR-019 draws; no JSON yield envelope) |
| Gain error, systematic | `<= 1.42 LSB` span-referred (`<= 0.139 %` of full scale), untrimmed, excluding `V_REF` error | DRAFT (new row, DR-022 candidate) | **Informational only — no ratified line exists to grade against.** This row is new as of this pass ([DR-022](../../spec/decision-records/DR-022-cdac-gain-error-specified-not-sized.md) via #269); its candidate value is derived from DR-003 Item 3's `1.42 LSB` mismatch term by gf180-sar-adc DR-0012's equal-share method, not fitted to a measurement. Against it, informationally: DR-022 reads the CDAC gain off issue #263's decision-margin trace (the record DR-022's own header names as its evidence) as `g = 0.99200` at `tt_27c_1.80v` and `0.99190` at `tt_27c_1.62v` — a systematic gain error of `0.80 %`/`0.81 %` (`8.2`/`8.3 LSB` span-referred), `≈ 5.8×` the candidate. **Two corners only**, none of the MiM r+c corners the row's binding condition names, and no runner extracts the gain: DR-022 derived it by hand from that trace's tables, so the row is indexed `unbenched` in `sim/spec-coverage.json`. The gap is recorded, not relaxed; DR-022 shows no unit-cap or comparator resize can close it and names the closure options as open items. **Update (issue #754):** the `C_par` that gain figure rests on is no longer only DR-022's estimate: `sim/top-plate-cpar/records/20261101-183325-60421e38.md` measures it (AC capacitance of `TOP_P`/`TOP_N` of the as-committed `design/sar_adc_top.spice` in hold, `13/13` corners complete, including the four MiM r+c corners) at `3.962 C_u` at `tt_27c_1.80v` and `3.998 C_u` at `tt_27c_1.62v`, against DR-022's `4.13`/`4.18 C_u` — that record's own cross-check table. **Update (2026-12-27, issue #811):** that November record was replayed on the batch fleet under the current `open_pdks` pin as [`sim/top-plate-cpar/records/20261227-190923-ace0b254.md`](../../sim/top-plate-cpar/records/20261227-190923-ace0b254.md), now that flow's most recent record, which supersedes it; the replay resubmitted the predecessor's own six archived deck + request pairs byte for byte, and all 1,560 readings reproduced bit-for-bit at every corner (six `klt sim` jobs, executing workers at `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` on ngspice-47 against the November run's `c6d73a3` on ngspice-46), so the figures quoted here are unchanged and the record stays `unbenched` for the gain itself. It measures `C_par`, not the gain, so no runner extracts the gain yet, the row stays `unbenched`, and nothing here is relaxed. **Update (issues #753, #755–#757):** DR-022 itself is `accepted` (`ratified as a DRAFT row` via PR #722 / #753), while ratifying this row's numeric target bound remains open; issue #755 (PR #763) landed [DR-025](../../spec/decision-records/DR-025-cdac-gain-error-closure-path.md) (`proposed`, not yet ratified or implemented), which uses `#754`'s leave-one-out `C_par` decomposition to propose removing the inert `Csamp_x`/`BPREF_x`/`Cmsw*` branch first, gating `Choff_x` folding on a post-change measurement and keeping bottom-plate sampling as the fallback (by subtraction, removing both branches leaves `0.610–0.921 C_u` / `1.22–1.84 LSB` span-referred across the 11 distinct corner points, exceeding the `0.711 C_u` / `1.42 LSB` limit at 10 of 11 and passing only at `hh`/`lh`), issue #756 re-parsed the mismatch half in §7 Item 8, and issue #757 tracks per-corner gain extraction and corrected-code reporting across all 9 corners | [DR-022](../../spec/decision-records/DR-022-cdac-gain-error-specified-not-sized.md) (the derivation and its evidence; the trace it reads the gain from is a diagnostic whose Claim names DR-009, not this row, so it is not cited here; the `C_par` record cited above has Claim `none -- characterization`) |
| Power | provisional, minimise at rate | DRAFT | **UNMEASURED as a spec-row figure** — this row asks for power *at a rate*, and there is neither a ratified power line to grade against nor an established rate to report it at (the Sample rate row above is itself UNMEASURED). What does exist, and is reported here rather than left absent, is the first whole-ADC supply-current measurement on this block — average ADC-core power over one steady-state conversion at the DR-006 worst-case `f_clk = 12 MHz`: min **21.389 µW** at `tt_27c_1.62v`, typ **27.197 µW** at `tt_27c_1.80v`, max **34.136 µW** at `tt_27c_1.98v`, over **9** corners. Those five figures are recomputed from the cited record's own Power table by check 12 of the [citation gate](check_proposal_citations.py) rather than hand-transcribed. **Two scope caveats, both load-bearing**: (i) every rail and reference in that testbench is an *ideal* source and this design has no reference buffer, clock generator or output driver yet, so this is the ADC core only — a real system's reference and clock power is not included; (ii) the same record's code-correctness check FAILS at 9/9 corners (the three mid-scale inputs land within ±1 LSB, the two near-full-scale inputs do not — §7 Item 8: #267 and #269 are both closed, DR-022 added the DRAFT systematic gain-error row without changing the circuit, and the two circuit-change proposals DR-021 and DR-025 remain `proposed` and unimplemented), so these are the currents of a conversion that is not yet correct across its full input range, and a re-measurement is owed once a circuit fix lands. **Correction (2026-09-17)**: this row read "BLOCKED / UNMEASURED — no full-block power campaign exists" until this pass, which had been stale since 2026-09-12 — [`docs/characterization-report.md`](../../docs/characterization-report.md)'s own Power row (the regenerable source this table mirrors) and [`sim/spec-coverage.json`](../../sim/spec-coverage.json) (this repo's spec-row → evidence index) both carried this campaign meanwhile. It was found by check 11, not by a re-read. One non-gating extra, unchanged: `layout/sar-sequencer/`'s OpenROAD PnR static estimate (0.0154 mW) is for the digital sequencer sub-block only, not the full ADC, is not a `sim/` evidence record, and is not tied to the ratified corner set | [`sim/full-conversion-transient/records/20261226-163824-9b7df16.md`](../../sim/full-conversion-transient/records/20261226-163824-9b7df16.md) (superseded as the flow's pointer target by [`sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`](../../sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md), the current `records/LATEST`: issue #811's batch replay, with all 175 measurements at each corner identical; (issue #757's 2026-12-26 re-run under `open_pdks` `f6eeac7`, CI run 51974098597: its per-rail currents and total power are identical at every corner, at the printed precision, to those of [`sim/full-conversion-transient/records/20261011-112119-188e94c.md`](../../sim/full-conversion-transient/records/20261011-112119-188e94c.md), the two records differ only in the PDK-commit and git-commit lines, the record-id, the **Supersedes** field — `(none)`, because the approved dispatch named no superseding record — and the added issue #757 gain section, and the rest of this sentence describes that earlier record); issue #638's re-mint of issue #254's end-to-end campaign under DR-023's reference solver policy `reltol-gear`, superseding the pre-DR-023 `ngspice-default` record `20261001-105439-c324f80`. That record was #498's re-run against DR-019's resized `C_u`, and it superseded `20260912-002315-9aaf1ca`. Both the figures above and the code-correctness caveat are read out of `20261011-112119-188e94c`. Under the new solver policy total power is 0.3–6.4 % lower per corner. The largest drops are `sf_27c_1.80v` (-6.4 %), `tt_-40c_1.80v` (-6.3 %) and `tt_125c_1.80v` (-5.8 %), and the shift is mostly I(VPWR). The superseded record's power figures therefore carried an integration-setting uncertainty of up to about 6 %, larger than the 2.8 % that issue #637's baseline-corner audit could see. No per-input or per-corner verdict moves); `layout/sar-sequencer/reports/20260917-180601-527ec73/record.md` (#102's own LVS-clean record, re-run under `klt 0.5.0` this pass — issue #323, field-identical DRC/LVS to the superseded `klt 0.4.0` record `reports/20260905-191258-4c6c655/`, no verdict change; non-gating, cited for completeness only — supersedes in turn `reports/20260825-124031-1a2f7c1/`, which predates #102's LVS fix and still reports an LVS **mismatch**, see §7 Item 1); `layout/sar-sequencer/reports/20261021-104530-ddc1d72/record.md` (current `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts are identical to [`layout/sar-sequencer/reports/20261012-113813-743bcd0/record.md`](../../layout/sar-sequencer/reports/20261012-113813-743bcd0/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) as of 2026-10-12, PR #651's post-refactor verification record for the flow's P&R-pipeline fold (issue #647) — `record.md` field-identical to the same pass's pre-refactor baseline `reports/20261012-112719-743bcd0/` apart from the record id: same DRC clean, same 0-mismatch LVS match, same 760/760/760 devices and 395/395/395 nets, and the same 0.0154 mW OpenROAD static estimate the non-gating extra above cites; supersedes the `klt 0.5.0` record `reports/20260917-180601-527ec73/` beside it, no verdict change); [`sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md`](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md) (current `records/LATEST`). At TT/27 °C/1.80 V the December run reports 27.986 µW for `ideal` and 27.264 µW for `package` over one steady-state conversion. With default ngspice settings the package clock margins were −3.771 mV to `VGND` and −4.566 mV to `VPWR`. Both lack a solver convergence check. The November ground-pad comparison remains the source for removing the analog ground bond. [`sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md`](../../sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md) (issue #810's 2026-11-06 re-run of the `ideal`/`package`/`no-gnd-pad` run under `open_pdks` `f6eeac7`, superseding `20260925-204633-7339971`. Its decks differ from the superseded record's (DR-017's on-die decap and DR-019's `C_u` resize landed in between), so its figures mix the PDK pin with a design change: at the baseline corner `package` / `no-gnd-pad` `GND_DIE` is 9.620 / 13.383 mV peak-to-peak against 37.590 / 65.237 mV in the superseded record, and the mid-scale code is unchanged against `ideal`. Same non-gating status for this row); [`sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md`](../../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md) (issue #810's 2026-11-06 re-run of the four-arm record below under `open_pdks` `f6eeac7`, superseding `20260925-073912-0e385e5`; decks differ, `package` `GND_DIE` is 9.620 mV peak-to-peak against 37.333 mV; non-gating, cited for completeness only); [`sim/supply-impedance-sensitivity/records/20260925-073912-0e385e5.md`](../../sim/supply-impedance-sensitivity/records/20260925-073912-0e385e5.md) (issue #378's supply-return impedance sensitivity campaign, replaying this same figure's stimulus with DR-015's package-style R+L / lumped-substrate arms driving the four supply terminals instead of ideal sources — DR-012's own "the impedance argument is unmeasured" open item, not a re-measurement of the figures above: at the baseline corner the as-built `package` arm's total power (27.238 µW) is within 3% of the `ideal` control (27.971 µW), while its analog-ground return current rises from 2.177 µA to 2.204 µA and its die-side `GND_DIE` excursion is 37.333 mV peak-to-peak — non-gating for this row, cited for completeness only, per check 11); [`sim/supply-impedance-sensitivity/records/20260925-204633-7339971.md`](../../sim/supply-impedance-sensitivity/records/20260925-204633-7339971.md) (`records/LATEST` as of 2026-09-25, issue #409's item 2 — the same campaign's `ideal`/`package`/`no-gnd-pad` run, which prices DR-012's *rejected* null option: it **supersedes nothing**, and in particular does not replace the four-arm record beside it, which is still where this campaign's bond-inductance ablation lives. It moved the pointer because it is that flow's newest arm-comparison record, which is what the pointer names. Same non-gating status for this row: at the baseline corner the `no-gnd-pad` arm's total power is 27.296 µW against the `package` arm's 27.248 µW and the `ideal` control's 27.957 µW, with no `I(GND)` column at all on that row — the arm has no ground bond for a current to be measured in — while its die-side `GND_DIE` excursion is 65.237 mV peak-to-peak against `package`'s 37.590 mV. Neither figure is a power claim for this row, and the two records' `package` arms differ by 0.010 µW across two hosts) **Digital-rail addendum (issue #619)**: the digital partition alone (sequencer plus top-level glue) is now characterized separately at the same 12 MHz point over the nine ratified corners: `sim/digital-partition/records/20261010-132019-f757b0e.md` reports its average active rail power as 8.333 µW (`tt_27c_1.62v`) to 13.131 µW (`tt_27c_1.98v`) and idle/reset power as 5.073 to 8.043 µW, schematic-level, under declared interface loads and a deterministic COMP_OUT pattern. That is the digital rail only and is not an ADC power figure; it is reported informationally against this DRAFT row. |
| Area | max, not yet specified in `spec/target-spec.md` | Not a spec row yet | **Informational only, not a spec-row verdict** — a composed top-level layout now exists (§3, §7), and its extent is stated here in the fixed form check 13 of the [citation gate](check_proposal_citations.py) recomputes from that record's own `compose.json` (**area readout, machine-checked**): the composed cell `gen_compose_0` on the record `layout/sar-adc-top/reports/LATEST` resolves to spans **-30.250** µm to **260.250** µm in x and **-161.600** µm to **224.600** µm in y, i.e. **290.500** µm × **386.200** µm ≈ **0.112** mm². Every figure in that sentence is recomputed from `compose.json`'s top-level `bbox_um` on each CI run, so the by-hand `cmp`/field-diff verification each re-citation below records is now done by the gate instead. Unchanged by issue #180's comparator re-draw, and unchanged again by PR #227's routing-cell rename: this row now cites the current `reports/LATEST` record, and its `compose.json` bounding box is byte-identical to the superseded `20260906-101939-1250ff4` record's (the only two differences between those two files are a new `dbu_um: 0.001` field and the routing block's `cell_name`, `ROUTE` → `SAR_ADC_TOP_ROUTE` — no `bbox_um` or `offset_um` value moved). Verified by diffing the two artefacts, not assumed from the rename's intent. **Re-cited 2026-09-15** onto `20260908-072857-80df05e`, `reports/LATEST` at that moment (issue #245's post-#236 re-run, PR #249): its `compose.json` is **byte-identical** (`cmp`) to the `20260907-110058-a546200` file previously cited here, so this row's bounding box and area figure are unchanged — again verified by comparing the artefacts, not assumed from the re-run's intent (see §3). **Re-cited again 2026-09-15 (later)** onto the current `reports/LATEST`, `20260915-213439-bf2256f` (PR #275's `klayout-tools` `v0.5.0` rebuild, merged): this `compose.json` is *not* byte-identical to `20260908-072857-80df05e`'s, but the two differ in exactly two fields and neither moves this row's number — the `open_pdks` provenance string, and the `sampling_frontend` sub-block's own `bbox_um.y1` (146.3 → 147.22 µm, the 0.92 µm growth in that block's MIM-cap arrays under `v0.5.0` described in §7 Item 1). The composition's **top-level `bbox_um` is identical** in both (`x0, y0 = -20.2, -161.6` to `x1, y1 = 260.2, 223.9` µm), so 280.4 µm × 385.5 µm ≈ 0.108 mm² stands — verified by diffing the two artefacts field-by-field, not assumed. This is a raw `klt gen-compose` bounding-box readout, not an LVS-clean, sign-off-grade area figure — the composition's `klt lvs` verdict is still a device-level mismatch (see §3, §7 Item 1), and no spec row exists yet to grade this number against. **Re-cited 2026-09-16** onto `20260915-234004-76f48b9`, `reports/LATEST` after two further #103 increments (PR #287's #1876 neutralisation, PR #290's abstract-cells experiment, both `Part of #103` — see §7 Item 1): its `compose.json` top-level `bbox_um` is byte-identical to `20260915-213439-bf2256f`'s, verified directly. **Re-cited again 2026-09-18** onto `20260918-191315-935ce76`, issue #326's minimum-area re-composition — the first re-run since PR #174 on which this box *moves*, and by exactly the amount the fix predicts: `x0` goes −20.200 → **−20.250** µm (width 280.400 → **280.450** µm) because the external `VDD` pin's own met4 landing pad, which carries only that pin's label and so has to clear `m4.4a` (0.240 µm²) unaided, widened from 0.36 to 0.50 µm and that pad is the composition's own leftmost shape. No other coordinate moves, and the mm² figure is unchanged at ≈ 0.108. **Re-cited again 2026-09-19** onto `20260919-050355-fb11617`, this issue's own `--abstract-cells` ablation-probe re-run: its `compose.json` is byte-identical to `20260918-191315-935ce76`'s, verified directly (`diff` over both files), so no coordinate in this row moves at this hop. **Re-cited again 2026-09-24** onto `20260924-234053-66dca3c`, issue #377's analog ground mesh: its `compose.json` top-level `bbox_um` is field-identical to the two records it supersedes (`x0` −20.250, `y0` −161.600, `x1` 260.200, `y1` 223.900, verified directly) — the mesh's westernmost geometry is a met4 corridor track at x = −16.0, 4 µm inside the external `VDD` pin's landing pad that still sets `x0` — so no coordinate in this row moves. **Re-cited again 2026-09-26** onto `20260926-081248-203cca3`, issue #440's placement of DR-017's two per-domain decoupling capacitors: its `compose.json` top-level `bbox_um` is again field-identical (`x0` −20.250, `y0` −161.600, `x1` 260.200, `y1` 223.900, verified directly against the record it supersedes) — **that immobility is this hop's whole finding**, because DR-017's own Decision §3 budgeted 8798.44 µm² of `capm` (8.14 % of this box) as an area *cost*, and both decoupling sites turned out to fit in back-end field already inside the extent, so the allocation grew no die at all; see `layout/sar-adc-top/README.md`'s "On-die decoupling (DR-017)" for the occupancy measurement — so no coordinate in this row moves. **Re-cited again 2026-09-26 (later)** onto `20260926-184816-e1176e3`, issue #465's 2×2 via arrays at those same four decoupling ties: field-identical once more (`x0` −20.250, `y0` −161.600, `x1` 260.200, `y1` 223.900, verified directly), and necessarily so — that hop replaces eight single via cuts with eight four-cut grids on a 0.40 µm pitch, growing each landing pad by 0.20 µm, all of it in the same interior back-end field, so it cannot reach the extent. What it moves is the ties' measured series resistance (13.837/13.448 Ω → **7.172/6.863 Ω** per domain), which is not an area quantity and appears in no column of this row. **Re-cited 2026-10-01** onto `20261001-022205-455b772`, issue #401's re-composition of the top level against the current schematic — **the first hop since PR #174 at which this box moves in more than one coordinate, and the first at which the area figure itself moves**: `x0` −20.250 → **−30.250** µm, `x1` 260.200 → **260.250** µm, `y1` 223.900 → **224.600** µm, so 280.450 × 385.500 µm ≈ 0.108 mm² becomes **290.500 × 386.200** µm ≈ **0.112** mm². All three moves are the glue this composition had been omitting, now drawn: `x0` is set by the westernmost of the five new west-corridor met4 tracks DR-009's offset network and the two digital-rail legs need (`VGND` at −30.0); `x1` and `y1` by `OUTN_NC`'s and the two half-LSB enables' own jog rows above the comparator. **So the long-standing caveat on this row is now discharged rather than repeated**: every earlier readout here was the extent of an assembly that omitted 33 standard cells and 8 primitives — a floor on the real top-level area, as §7 Item 1 said in so many words — and this one is the extent of an assembly that composes them. It is still a raw `klt gen-compose` bounding-box readout and still not a sign-off-grade area figure (the LVS verdict is still a `mismatch`, klayout-tools#1878), and there is still no spec row to grade it against. **Re-cited again 2026-10-01 (later)** onto `20261001-211249-1ca34e6`, issue #501's re-composition against [DR-019](../../spec/decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md)'s resized `cdac_array`/`halflsb_offset`: the top-level `bbox_um` is field-identical (`x0` −30.250, `y0` −161.600, `x1` 260.250, `y1` 224.600, diffed field by field against the record it supersedes rather than inferred from the resize's intent), so no coordinate and no figure in this row moves. That had to be measured, not assumed — the resize grows **1026** unit capacitor plates by 2 nm a side each, `capm` 17085.807 → **17093.600** µm² in total — and the growth stays inside the extent the glue already set. **Re-cited again 2026-10-03** onto `20261003-041400-571f036`, issue #103's re-measurement of the same composition on an unreleased `klt` build (PR #534): the top-level `bbox_um` is again field-identical (diffed field by field against `20261001-211249-1ca34e6`'s), so no figure in this row moves. The only placement changes are two block x origins snapped onto the 0.005 µm manufacturing grid, `halflsb_offset` 119.451 → **119.45** and `sar_sequencer` 21.1175 → **21.12** µm, both well inside the existing extent | [`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/compose.json`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/compose.json) (current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor, whose `compose.json` differs from the superseded record's only in the recorded `source_path` values and `provenance.pdk.source`, so no `bbox_um`, `offset_um` or `source_digest` value moves; superseding [`layout/sar-adc-top/reports/20261027-193335-4433671f/compose.json`](../../layout/sar-adc-top/reports/20261027-193335-4433671f/compose.json) (formerly `reports/LATEST`: issue #738's 2026-10-27 re-run, whose `compose.json` differs from the superseded record's only in the recorded `source_path` values and the `source_digest` of the embedded `cdac_array.gds` and of the `route` entry, so no `bbox_um` or `offset_um` value moves; superseding [`layout/sar-adc-top/reports/20261027-183429-b96026c2/compose.json`](../../layout/sar-adc-top/reports/20261027-183429-b96026c2/compose.json) (formerly `reports/LATEST`: issue #733's 2026-10-27 re-run, whose `compose.json` differs from its own predecessor's only in its `klt_version` and `ambiguous_sources` provenance fields), which supersedes [`layout/sar-adc-top/reports/20261021-104926-ddc1d72/compose.json`](../../layout/sar-adc-top/reports/20261021-104926-ddc1d72/compose.json) (formerly `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts and composed `bbox_um` are identical to [`layout/sar-adc-top/reports/20261003-041400-571f036/compose.json`](../../layout/sar-adc-top/reports/20261003-041400-571f036/compose.json), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record), issue #103's 2026-10-03 re-measurement — field-identical `bbox_um`; supersedes [`20261001-211249-1ca34e6/compose.json`](../../layout/sar-adc-top/reports/20261001-211249-1ca34e6/compose.json), issue #501's re-composition against DR-019's resized sub-blocks — field-identical `bbox_um`; which supersedes [`20261001-022205-455b772/compose.json`](../../layout/sar-adc-top/reports/20261001-022205-455b772/compose.json), issue #401's re-composition against the current schematic — the hop that moves this row's figures; which supersedes `20260926-184816-e1176e3`, issue #465's 2×2 via arrays at the four decoupling ties; supersedes `20260926-081248-203cca3`, issue #440's DR-017 decoupling placement; supersedes `20260924-234053-66dca3c`, issue #377's analog ground mesh; supersedes `20260924-214710-b323061`, issue #362's analog ground pad, and `20260924-190817-f3622fc`, issue #355's digital supply-rail tie, 2026-09-24: the composed `bbox_um` is unchanged by any of them — the two new met5 rails and their pin labels sit well inside the existing extent — so no coordinate in this row moves; it supersedes `20260923-131726-fa1e0af`, issue #103's `klayout-tools==0.6.0` pin-bump re-run of 2026-09-23: identical placement and `bbox_um` to `20260919-050355-fb11617`'s, differing only by the `source_path`/`source_digest` provenance fields 0.6.0's `gen-compose` adds, so no coordinate in this row moves; that record was in turn byte-identical to, and superseded, [`20260918-191315-935ce76/compose.json`](../../layout/sar-adc-top/reports/20260918-191315-935ce76/compose.json), which supersedes [`20260915-234004-76f48b9/compose.json`](../../layout/sar-adc-top/reports/20260915-234004-76f48b9/compose.json), whose top-level `bbox_um` was byte-identical to [`20260915-213439-bf2256f/compose.json`](../../layout/sar-adc-top/reports/20260915-213439-bf2256f/compose.json), which is identical in turn to [`20260908-072857-80df05e/compose.json`](../../layout/sar-adc-top/reports/20260908-072857-80df05e/compose.json), which is byte-identical to [`20260907-110058-a546200/compose.json`](../../layout/sar-adc-top/reports/20260907-110058-a546200/compose.json), which in turn supersedes [`20260906-101939-1250ff4/compose.json`](../../layout/sar-adc-top/reports/20260906-101939-1250ff4/compose.json), same bounding box) |
| Digital sequencer/output register — physical implementation | transistor-level netlist + place-and-route layout | — | **MET** — netlist exists (`design/sar_sequencer.sch`); place-and-route layout exists and is DRC-clean and LVS-clean (#102). **This row's evidence changed shape on 2026-09-17**: it cited only `layout/sar-sequencer/README.md`, a hand-written file, so its DRC/LVS claim was the one §4 verdict no check in the [citation gate](check_proposal_citations.py) could reach — check 3 grades the dated records a row cites, and this row cited none. It now cites that flow's own dated record, and the numbers behind the verdict (`klt drc` clean, 0 violations; `klt lvs` match, 0 mismatches, 0 errors; devices 760/760/760, nets 395/395/395) are recomputed from that record's `drc.json`/`lvs.json` by check 9, in §3's sub-block readout. The verdict itself does not move. One asymmetry that readout surfaces and this row does not hide: the same record's pin counts are 30 layout / 28 reference / 30 matched, traced to two post-CTS clock-tree leaf nets appearing in the pin correspondence but not in the reference `.SUBCKT`'s own 28 ports — root-caused and documented, issue #322: a `klt extract` net-label-merging pin-flagging gap not fully superseded by `--def-pins` (filed generically at `2AMLogic/klayout-tools#2000`), so 30/28/30 stands as the record's own correct figure rather than a hand-corrected one, per `layout/sar-sequencer/README.md`'s own provenance section. **Re-cited 2026-09-17** (issue #323): this flow was re-run under the `klt 0.5.0` this repo now pins, and its `drc.json`/`lvs.json` are field-identical to the superseded `klt 0.4.0` record this row previously cited — same clean DRC, same 0-mismatch LVS match, same 760/760/760 device and 395/395/395 net counts, and the same 30/28/30 pin-count asymmetry issue #322 root-causes (unchanged by the tool bump, so #322's root cause is not `klt`-version-sensitive) | [`layout/sar-sequencer/reports/20260917-180601-527ec73/record.md`](../../layout/sar-sequencer/reports/20260917-180601-527ec73/record.md) (#102's own LVS-clean record, now built under `klt 0.5.0` — supersedes `reports/20260905-191258-4c6c655/`, the `klt 0.4.0`-built record via PR #141, no verdict change, see §3 and issue #323), `layout/sar-sequencer/reports/20261021-104530-ddc1d72/record.md` (current `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts are identical to [`layout/sar-sequencer/reports/20261012-113813-743bcd0/record.md`](../../layout/sar-sequencer/reports/20261012-113813-743bcd0/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) as of 2026-10-12; PR #651's post-refactor verification record for the flow's P&R-pipeline fold (issue #647) — `record.md` field-identical to the same pass's pre-refactor baseline `reports/20261012-112719-743bcd0/` apart from the record id: same clean DRC, same 0-mismatch LVS match, same 760/760/760 device, 395/395/395 net and 30/28/30 pin counts, so the pin asymmetry issue #322 root-causes is unchanged; supersedes the `klt 0.5.0` record `20260917-180601-527ec73/` beside it, no verdict change), [`layout/sar-sequencer/README.md`](../../layout/sar-sequencer/README.md) |
| **Post-layout PVT simulation, full ADC** | brief sign-off bar | — | **UNMET** — no extraction-based re-simulation of the assembled `sar_adc_top` has run at any PVT corner; strict device-level LVS remains open under #103 (epic #25). Analog PEX covers the CDAC array, comparator, and sampling front end. The assembly also includes the DR-009 half-LSB offset network (two MiM capacitors and six switches), which lacks a post-layout PVT result. **CDAC array** (9-corner `klt pex` on the October 27 GDS): `TOP_P`/`TOP_N` routing parasitics 142.8393 / 143.3182 fF (210.11 / 210.30 Ω); endpoint slope shift 3.0696 %–3.1181 % (nominal 3.1026 % at `tt`/27 °C/1.80 V); worst `\|vdiff delta\|` 60.700 mV (15.6962 LSB) at `tt`/27 °C/1.98 V and 15.9649 LSB (50.514 mV) at `tt`/27 °C/1.62 V (nominal 55.831 mV / 15.8808 LSB). **Comparator** (9-corner `klt pex` on the October 27 GDS): `OUTP`/`OUTN` 7.8309 / 7.6794 fF (1.954 % imbalance) and `VINP`/`VINN` 1.4272 / 1.3450 fF (5.933 %); at the 6.3 ns pick-off, signed min / nominal / max parasitic offsets are −1.07481 / −0.88087 / −0.74531 mV using gain `v_cal / 10 mV`. Using `(v_cal − v_zero) / 10 mV` gives −0.97050 / −0.80956 / −0.69361 mV. Both triples are at `tt`, respectively 27 °C/1.62 V, 27 °C/1.80 V, and −40 °C/1.80 V. Separately, there is **1** post-layout-extracted-DUT offset-bisect record (`20261003-084648-c42c815`, on the superseded September 6 extraction, 2 corners, mismatch disabled): +0.6866 ± 0.0275 mV at `tt`/27 °C and +0.5219 ± 0.0275 mV at `ss`/−40 °C, dead band < 0.0549 mV (DR-020 trigger not met). **Sampling front end** (9-corner `klt pex` on the October 27 GDS, standalone `Csamp` load only — combined front-end + CDAC PEX is blocked by single-top `klt pex`, `klayout-tools#5494`): `TOP_P`/`TOP_N` 15.2072 / 19.0099 fF, `BOOST_P`/`BOOST_N` 26.1374 / 25.1172 fF, `BPREF_P`/`BPREF_N` 58.5601 / 62.0948 fF; extracted DR-006 12 MHz `budget_err_P` reaches −2.1000 mV (`tt`/27 °C/1.62 V) and −1.9700 mV (`ss`/27 °C/1.80 V; nominal −0.4900 mV; `budget_err_N` worst +0.1550 mV at `ss`/27 °C/1.80 V), exceeding the 1.7578 mV nominal half-LSB (1.5820 mV at 1.62 V) at those two corners even without the CDAC array load; `t_settle_P_90` increases 7.8293 → 15.5792 ns nominal (8.7921 → 20.7890 ns at 1.62 V). **Analog PEX caveats**: all three ran via throwaway `klt 0.9.0` (while `layout/requirements.txt` pins `0.6.0`, under `open_pdks` `f6eeac7`), emit an untied `.GLOBAL vsubs` (`klayout-tools#7066`; `v(vsubs) = 0.8005 V` at `tt` in the CDAC probe) that mixes substrate motion into extracted voltages, and hold pulsed CDAC `SEL`/reset and front-end `SAMPLE` high at 1.8 V across supply corners. **Digital macros** (four Liberty corners, `klt 0.8.0`): the 12 MHz ideal-clock STA and functional tests cover the routed implementation of the 36-instance `sar-sequencer` input netlist. The post-route netlist contains 167 standard-cell instances, and each sequencer SDF contains 40 standard-cell entries. The current 57-cell schematic includes the DR-008 changes and still needs post-route verification (#680). The routed sequencer has setup slack 59.4831–61.6912 ns and hold slack 0.25885–0.81553 ns. OpenSTA annotated 44/44 design nets and counted 337 SPEF reader warnings per corner. All five sampled warnings at each corner carry code `STA-1656`. For `top-glue`, setup slack is 20.7954–20.8158 ns and hold slack is 20.8429–20.8609 ns (49/49 design nets, 113 SPEF reader warnings per corner). Both macros report `annotation_complete: false`. The SDF-annotated cocotb/Icarus bench used an 84 ns clock period and sampled outputs 40 ns after each edge or input change. The routed sequencer passed 8/8 tests and `top-glue` passed 6/6 at each corner. The 0.1 ns short-settle negative controls failed as expected. Icarus drops 21 `TIMINGCHECK` sections on the sequencer, so only OpenSTA checks setup and hold. | [December 3 assembly record](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor, whose `sar_adc_top.gds` is byte-identical to the October 27 record's), superseding [October 27 assembly record](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`), [CDAC PEX](../../layout/cdac-array/reports/20261121-104134-a71fe14a/record.md), [comparator PEX](../../layout/comparator/reports/20261121-103712-a71fe14a/record.md), [December 3 comparator record](../../layout/comparator/reports/20261203-015020-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; the flow's overall verdict is PASS, and its `comparator.gds` is byte-identical to the `20261027-183338-b96026c2` GDS the PEX record before it names as its layout source), [sampling front-end PEX](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/record.md), [December 3 sampling front-end record](../../layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; the flow's overall verdict is PASS, and its `sampling_frontend.gds` is byte-identical to the `20261027-183401-b96026c2` GDS the PEX record before it names as its layout source), [digital SDF STA](../../sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md), [digital SDF functional](../../sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md) |
| **DRC/LVS-clean GDS, full ADC, in-repo** | brief sign-off bar | — | **PARTIAL**. **DRC MET on the pinned sky130 deck.** klt 0.6.0 reports zero violations on the October 27 GDS. The December 3 re-run (`20261203-015327-2ebfc40f`) composes a byte-identical `sar_adc_top.gds`, and klt 0.6.0 again reports zero violations on it. On that stream klt 0.8.0 reports 101 violations (91 `poly.endcap.diff.1` and 10 `via3.width.1`). **Pin declaration MET.** The extraction promotes 21 layout pins and matches all 22 reference ports. `GND` and `VGND` share the substrate return in the layout. **Device-level LVS UNMET / BLOCKED.** The flat compare matches 1,046 of 1,095 devices and reports 67 mismatches, including 66 errors. On the same netlists, klt 0.10.0 reports 66 errors with the original request and zero with an asserted `GND`/`VGND` join. Section 7 item 1 describes the diagnostic and the pinned run required for sign-off. | [December 3 assembly record](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor, whose `sar_adc_top.gds` is byte-identical to the October 27 record's), [pinned DRC](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/drc.json), [flat LVS](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/lvs.json), superseding [October 27 assembly record](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`), [pinned DRC](../../layout/sar-adc-top/reports/20261027-193335-4433671f/drc.json), [flat LVS](../../layout/sar-adc-top/reports/20261027-193335-4433671f/lvs.json), [0.8.0 DRC on the same stream](../klt-0.8.0-evaluation/fix-via2-adjacent-enclosure-20261027.md) |

### Reproducing this table

For the sampling-cap row, run `python3 spec/dr-030-support/calc.py --ngspice`
from the repository root with the pinned PDK and ngspice-47. Compare the
combined model's `hl`, `tt` and `lh` values with the `C_u (fF)` column of
the November 1 top-plate sweep. That earlier run used open_pdks `c6d73a3`
and ngspice-46. The November 21 unit-cap probe provides a nominal cross-check
at the current pin (`f6eeac7`) and reports 8.405 fF for the 1.9000 µm plate.
[Top-plate sweep](../../sim/top-plate-cpar/records/20261101-183325-60421e38.md) ·
[Unit-cap probe](../../sim/cdac-bit-trial-settling/records/20261121-092027-7bf45b81.md)

For comparator noise, read `inoise_diff_rms` in volts from each corner of
the November report and multiply by 1,000 for the legacy `√2`-scaled mV rms,
or read `inoise_se_rms` directly for the unscaled trapezoidal integral
(`0.4276 / 0.5141 / 0.6400 mV rms`). The baseline is the only limit encoded
in the report. Compare the same values with the ratified stretch limit of
0.5859 mV rms to count the corners that meet it. For the September run,
multiplying each log's `inoise_total` in volts by `1000 × √2` reproduces its
legacy differential column, whereas the December side-by-side comparison
(`20261204-100428-0cb59e70`, coupled `±0.5 V AC` via `Vdiff`) shows `1000 ×
inoise_total` (`0.3934 / 0.4814 / 0.6111 mV rms`) is already the differential
mV rms; replacing the `√2` post-multiplier is routed through
[DR-029](../../spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md)
(`proposed`). The `0.6111` / `0.6400 mV rms` figures are band-limited at the
1 GHz edge, not converged: DR-029's single-pole extrapolation (an estimate;
no `f_stop` sweep is archived) is `~1.02–1.44 mV rms`, above the
`1.0148 mV rms` baseline at 9/9 corners. All three runs integrate 1 kHz–1 GHz
using the reduced integration-phase model, which omits latch regeneration
noise. The simulator build, PDK revision and execution host changed
between the September and November runs, while the December comparison ran
both drives on identical batch workers (`ngspice-47`, `sky130A @ f6eeac7`).
[September logs](../../sim/comparator-decision/corners/20260906-065109-eedd532/) ·
[December comparison](../../sim/comparator-decision/records/20261204-100428-0cb59e70.md) ·
[Model derivation](../../spec/decision-records/DR-004-comparator-topology-and-noise-budget.md).

For the three measured analog blocks, read net R/C from
`parasitics.nets[]` in its November 21 `extract.json` (`capacitance_ff`
plus the sum of `coupled[].capacitance_ff`) and per-corner schematic vs.
extracted metrics from `delta[]` in `pex.json` (CDAC array and sampling
front end) or `pex_zero.json` and `pex_cal.json` (comparator). On the
comparator, `layout/comparator/pex/run_pex.py` computes extracted gain as
`(outp - outn)_cal / 0.010` without subtracting the zero-input pick-off
first; both that figure and the zero-subtracted form are reported above.
For the digital macros, read setup/hold slacks and `spef_annotation` from
`sar-sequencer.sdf-sta.json` and `top-glue.sdf-sta.json` under
`sim/digital-sta/runs/20261029-185629-5bb0e1e/`, and test pass counts and
`environment.sdf` from `sim/digital-functional/runs/20261029-185640-5bb0e1e/`.

Use the flow instructions below for current campaigns. For historical runs,
match the simulator and PDK on the machine that executed the run. The
pre-DR-019 INL/DNL run and the November 1 top-plate sweep both used
ngspice-46 and `open_pdks` `c6d73a3`. Their records identify dirty working
trees, so the exact generating source cannot be recovered from those Git
SHAs alone. The following revisions contain the drivers and archived inputs
for comparison with a fresh run.

- For the pre-DR-019 INL/DNL run, check out `f36913e5` and follow the Monte
  Carlo command in `sim/cdac-array-transfer/README.md` (40 draws, seed 1).
  Compare against the [archived netlist](../../sim/cdac-array-transfer/netlist-snapshots/20260828-005006-0c70212.spice)
  and [per-draw logs](../../sim/cdac-array-transfer/mc-draws/20260828-005006-0c70212/).
- For the November 1 sweep, check out `c5832102` and follow the record
  command in `sim/top-plate-cpar/README.md`. The [sweep archive](../../sim/top-plate-cpar/corners/20261101-183325-60421e38/)
  contains the six submitted decks and requests under `requests/` and the
  corresponding corner reports.

- **Schematic SPICE, composite, and batch simulation (`sim/`)**: bootstrap
  xschem, ngspice, and the pinned sky130A PDK per
  [`docs/environment-setup.md`](../../docs/environment-setup.md), then run
  `source sim/env.sh` and `python3 sim/run_corners.py --check-env`.
  [`sim/spec-coverage.md`](../../sim/spec-coverage.md) (generated from
  [`sim/spec-coverage.json`](../../sim/spec-coverage.json) and checked by
  `npm run check:spec-coverage`) indexes the per-campaign Python drivers and
  verified cold-start commands for the 16 SPICE and derived ADC campaigns
  cited in the table, including `sim/cdac-array-transfer/run_mc.py` (INL/DNL
  Monte Carlo) and `sim/enob-estimate/run_enob.py` (ENOB composition);
  `sim/yield-requirements.txt` pins `klayout-tools[yield]==0.8.0` for the
  `klt yield` envelopes. `python3 sim/run_corners.py --list` and
  `python3 sim/monte_carlo.py --list` both list only the two manifest-backed
  harness self-tests cited on the **Corners** row (`harness-corner-smoke` and
  `mc-smoke`), not the per-campaign ADC drivers (guarded by
  `sim/tests/test_proposal_repro_commands.py`).
- **Digital post-route SDF STA and functional verification**: the two
  non-SPICE campaigns cited on the **Post-layout PVT simulation, full ADC**
  row are driven by `sim/digital-sta/bin/run-sdf.py` and
  `sim/digital-functional/bin/run-sdf-record.py` using the `klt 0.8.0` pin in
  `signoff/requirements.txt`, OpenROAD/OpenSTA, and Icarus Verilog/cocotb
  (see [`sim/digital-sta/README.md`](../../sim/digital-sta/README.md) and
  [`sim/digital-functional/README.md`](../../sim/digital-functional/README.md)).
- **Layout DRC/LVS flows (`layout/`)**: `docs/environment-setup.md` covers
  schematic/sim bootstrap only; set up the pinned `klayout-tools==0.6.0`
  environment (`layout/requirements.txt`, `layout/bin/setup-venv.sh`) per
  [`layout/README.md`](../../layout/README.md). The five layout blocks cited
  in the table run via `layout/cdac-array/bin/run-flow.sh`,
  `layout/comparator/bin/run-flow.sh`,
  `layout/sampling-frontend/bin/run-flow.sh`,
  `layout/sar-sequencer/bin/run-flow.sh`, and
  `layout/sar-adc-top/bin/run-flow.sh`.
- **Analog PEX runs.** The three drivers default to the 0.6.0 executable
  installed by `layout/bin/setup-venv.sh`. For the 0.9.0 runs cited on the
  **Post-layout PVT simulation, full ADC** row, activate a separate virtual
  environment containing `klayout-tools==0.9.0`. From the repository root, run
  `PEX_KLT_BIN="$VIRTUAL_ENV/bin/klt" python3 layout/cdac-array/pex/run_pex.py --record`.
  Use the same `PEX_KLT_BIN` setting and `--record` flag with
  `layout/comparator/pex/run_pex.py` and `layout/sampling-frontend/pex/run_pex.py`.

`python3 sim/report/generate.py --check`
verifies `docs/characterization-report.md` — the machine-checked source this
table restates — is fresh against current `sim/`/`layout/` evidence; it is
run in CI on every pull request, and passes
(`OK: ... is fresh and up to date (13 rows)`).

**That row count is re-derived, not transcribed** (check 24 of the [citation
gate](check_proposal_citations.py), added 2026-09-25). It read `11 rows` from
this document's first pass (PR #140, 2026-09-05) until this one, which was
true when it was written and stopped
being true on 2026-09-24, when commit `86e905e` (PR #366, issue #361) added
the DRAFT Kickback row [DR-011](../../spec/decision-records/DR-011-comparator-kickback-target-row.md)
proposes to `sim/report/manifest.py` — the twelfth row of the report this
table mirrors. Three later passes then edited that same Kickback row in §4
(PRs #393, #395, #396) without the sentence one paragraph above the table
moving, because nothing re-derived it: the quoted line is a *machine output
living in prose*, the same shape as the census two paragraphs below, which
drifted for the same reason and was gated for it. The number now comes from
`sim/report/manifest.py`'s own `ROWS` table, in both directions — a document
that names the command and quotes none of its output fails too, so deleting
the quotation is not a way to pass.

**This document's own citations are now machine-checked too** (added
2026-09-16; `npm run check:proposal-citations`, wired into `npm run check:ci`
and therefore into the always-on headless CI job):
[`docs/chipalooza/check_proposal_citations.py`](check_proposal_citations.py)
checks that cited paths resolve, that each table row cites current evidence
for every flow with a `records/LATEST` (simulation) or `reports/LATEST`
(layout) pointer, and that any `sim/` record superseded via a sibling record's
leading `Supersedes` field is accompanied by a terminal superseding record.
A PEX report inherits freshness from the source GDS. Its
`layout source` line, `extract.json` (`file.path`) and PEX response
(`layout.path` in `pex.json`, or in both `pex_zero.json` and `pex_cal.json`)
must identify the block-level GDS named by the `file` field in the current
layout report's `drc.json`.
Rows may also cite superseded records to show their history. The gate checks
each attached “current” claim against the named pointer itself.

**What pointer-based freshness still excludes, stated rather than glossed over**
(the sentence above read "of each `sim/`/`layout/` flow it draws on" until
2026-09-25, which overstated it in the same way the pointer-claim sentence
further down once did): pointer-based freshness resolves a flow's current
record from its `LATEST` file. On a flow with **no** `LATEST` pointer, check 3
still catches explicit `Supersedes` chains (for example `20260827-213107-e13bc1e`
→ `20261001-120402-d24f700` → `20261228-162006-c98d27e1` or `20260925-050027-0259924` →
`20261106-190623-7bdf8c4`), but cannot tell when a new distinct-claim record or
a re-run with `Supersedes: (none)` lands. **Seven** cited `sim/`
campaigns publish no pointer. Two were in the table on 2026-09-25 (down
from four after #405). The **Architecture** and **Corners** rows added three
on 2026-10-03 (check 37). The **Post-layout PVT simulation, full ADC** row
adds the other two, `sim/digital-sta` and `sim/digital-functional`. The two
campaigns cited in September each contain several independent measurement series.

- On 2026-10-03, `sim/comparator-decision`'s seventeen records covered several
  independent measurement series, including input-referred
  noise (four records, two chains: the nominal-point `20260821-072003-433a294` ->
  `20260906-064530-eedd532` and the corner campaign `20260827-212404-e13bc1e` ->
  `20260906-065109-eedd532`), decision delay (four records, two chains:
  `20260821-065653-433a294` -> `20260906-075157-7724af3` and
  `20260906-052758-662a84d` -> `20260906-074451-7724af3`), mismatch offset
  (six records in five chains: `20260821-071918-433a294` carries
  `Supersedes: (none)`, and `20260828-004101-0c70212` ->
  `20260906-082728-7724af3`; plus three `Supersedes: (none)` records from the
  boundary-bisection `offset-bisect` family, all informational -- DR-020
  declines an offset or dead-band row, so there is nothing for them to grade:
  the schematic-netlist systematic-offset/dead-band record
  `20261002-203719-c898d06` (issue #515), the random-offset smoke record
  `20261003-051649-e123d0e` (issue #524, N=3 draws, no spec row, not a
  converged sigma), and the post-layout extracted-DUT replication
  `20261003-084648-c42c815` (issue #525, §4's post-layout row); no row cites
  any of them as a verdict), and kickback (three records: `20260924-041815-afcb1b5` ->
  `20260925-050027-0259924`, plus `20260925-182138-23ad4d8`, a measurement of
  an experimental neutralized variant, not of the adopted comparator, with
  `Supersedes: (none)`). The rows above cite the noise, delay, and kickback
  records separately, so no single record of that campaign is "the current"
  one and minting a pointer would force a false answer. (Re-derived
  2026-10-03, again later that day against the tree's 17 records -- the three
  `offset-bisect` records above landed in between; the first re-derivation was
  against 14 records; this bullet read "thirteen records
  ... three distinct claims" until then, which undercounted both the records
  and the claim axes: it omitted the offset axis and the neutralized-variant
  kickback record.)
- `sim/cdac-array-transfer`'s twenty records (re-derived 2026-12-29, matching
  check 18's count below; this bullet previously stopped at seven, and at eleven
  on 2026-12-03) are likewise not a single supersession chain, just along different
  claim axes: a pre-ratification functional spot-check (`20260821-062504-433a294`,
  cited by no row) and its 2026-12-28 batch replay under issue #811
  (`20261228-161817-c98d27e1`, `Supersedes: 20260821-062504-433a294`), a ratified
  V_REF/LSB/Sampling-cap structural-and-functional check
  (`20260827-213107-e13bc1e` -> `20261001-120402-d24f700`, the DR-019 re-run,
  with `Supersedes: 20260827-213107-e13bc1e` -> `20261228-162006-c98d27e1`, its
  2026-12-28 batch replay under issue #811, with
  `Supersedes: 20261001-120402-d24f700`), four INL/DNL Monte Carlo records —
  pre-DR-019 against the original DRAFT `≤ ±1 LSB` target
  (`20260828-005006-0c70212`), pre-DR-019 re-parse against DR-007's `±2.0 LSB`
  candidate (`20260828-022618-f36913e`), DR-019 `1.9000 µm` re-run against
  `≤ ±1 LSB` (`20261001-124049-5207381`, which replaces
  `20260828-005006-0c70212` in its **Note** because `run_mc.py` then had no
  `--supersedes` flag), and issue #912's freshness-pinnable `klt yield`
  envelope re-mint on those identical DR-019 draws
  (`20261115-014818-7adcfe77`, `Supersedes: 20261001-124049-5207381`). The
  **INL / DNL** row cites the Monte Carlo replays alongside the historical
  measurements. `docs/characterization-report.md` cites the DR-019 replay,
  and item `6.analog` cites its yield envelope.
  Four more records cover a CDAC gain-error reanalysis of
  `20261001-124049-5207381`'s committed draws (`20261101-181403-60421e3`, issue
  #756), and three `klt sim` batch-route pilot/diagnostic records (`20261106-180843-15ea2ea`,
  issue #564 NOT RUN on `0.8.0`/`0.9.0` client/runner mismatch;
  `20261106-190301-7bdf8c4`, issue #811 Step 1 route probe, 8/9 corners
  bit-identical and 4/90 pairs over `2e-5 V` at `ff_27c_1.80v`; and
  `20261120-231147-a71fe14a`, issue #1013 diagnostic ruling out the
  `c6d73a3` → `f6eeac7` PDK bump on `ff_27c_1.80v`). Issue #811
  adds the Monte Carlo batch replays `20261228-204505-5db9aaa5`
  (superseding `20260828-005006-0c70212`) and `20261228-204819-976fcee7`
  (superseding `20261115-014818-7adcfe77`). Issue #1021 adds a graded batch
  record and four corrections, each of which supersedes the preceding record.
  Ten of the twenty records name a predecessor in `Supersedes`: the DR-019
  re-run, the yield re-mint, the four #811 batch replays and the four #1021
  corrections. Nine list `(none)` or `none`, and
  `20261106-180843-15ea2ea` omits the field.
  On 2026-09-25, issue #405 added `records/LATEST` to `sim/enob-estimate`
  and `sim/sar-sequencer-behavioral` and left `sim/cdac-array-transfer`
  without a pointer. The two rows citing the CDAC flow at the time used
  different records. **V_REF** cited the structural and functional check,
  and **INL / DNL** cited Monte Carlo results. A single pointer would have
  marked a valid citation in at least one row as stale.

The three added on 2026-10-03 are pointerless for narrower reasons, stated
here rather than argued to be the same one:

- `sim/harness-corner-smoke` and `sim/mc-smoke` (both cited by **Corners**)
  each hold exactly one record, a harness self-test that
  [`sim/spec-coverage.json`](../../sim/spec-coverage.json) lists under
  `harness_proofs` rather than under any spec row. With one record there is
  nothing for a citation to be stale against yet; a pointer becomes useful
  only when a second record lands, and minting it is left to that pass.
- On 2026-10-03, `sim/sampling-frontend` (cited by **Architecture**) held two records that,
  like the two flows above, are not a supersession chain: the issue #52
  isolation check this table cites, and the issue #61 hold-kick diagnostic,
  each carrying `Supersedes: (none)`. It stays pointerless on the same
  reasoning as `sim/comparator-decision`.

Check 18 counts the row/flow pairs and lists the campaigns that lack a pointer.

> of the **39** (spec row, evidence flow) citation pairs in Section 4's table, **27** cite flows whose `LATEST` pointer check 3 verifies. The remaining **12** cite flows without a pointer — `sim/cdac-array-transfer` (**21** records), `sim/comparator-decision` (**21** records), `sim/digital-functional` (**2** records), `sim/digital-sta` (**2** records), `sim/harness-corner-smoke` (**1** record), `sim/mc-smoke` (**1** record), `sim/sampling-frontend` (**4** records). Check 3 also follows explicit `Supersedes` links in `sim/` flows in either group.

(30 → **31** pairs and 21 → **22** checked against a pointer on 2026-11-13,
issue #841: the **Sample rate** row's new `sim/reference-drive-budget`
citation names a flow that does publish a `records/LATEST` pointer, so it
joins the set checked against a pointer. 31 → **32** pairs and 22 → **23** the same day,
issue #847: the **Sample rate** row's new `sim/input-drive-budget` citation
also names a flow that publishes a `records/LATEST` pointer.
37 → **38** pairs and 26 → **27** on 2026-12-19, issue #836: the **Sample
rate** row's new `sim/shared-bus-reference-drive` citation likewise names a
flow that publishes a `records/LATEST` pointer.
comparator-decision 18 → **19** on 2026-11-21, issue #1014: the item-5
`klt sim` noise envelope's record
`sim/comparator-decision/records/20261121-010219-75b91e8.md` mints a new
distinct claim beside the campaign record — that flow still publishes no
`LATEST` pointer, so it stays in the pointerless list with one more record.
comparator-decision 19 → **20** on 2026-12-04, issue #1213: the balanced
`±0.5 V` AC noise-drive comparison record
`sim/comparator-decision/records/20261204-100428-0cb59e70.md` adds one more
distinct-claim record in the same pointerless flow.)
Issue #1021 adds the CDAC batch record
`sim/cdac-array-transfer/records/20261122-103440-000e61e7.md` and four
append-only corrections. The corrections clarify the interval errors, withdraw
the V_REF coverage claim, document the unresolved baseline discrepancy, and
verify the four envelope steps and the plate census in the offline replay
`20261204-045217-87d8e418`. Issue #811 adds two five-code PVT replays
(`20261228-161817-c98d27e1` and `20261228-162006-c98d27e1`) and two
Monte Carlo batch replays (`20261228-204505-5db9aaa5` and
`20261228-204819-976fcee7`). Together these add nine records to the previous
eleven. The flow has no `LATEST` pointer.

`python3 docs/chipalooza/check_proposal_citations.py --stats` prints that
sentence live, to be pasted back in when it moves. It is graded in both
directions: a campaign that starts publishing a pointer must leave the list,
and a row that starts citing a pointerless campaign must join it — shrinking
the list is the cheapest way to make this gate's coverage read better than it
is. `sim/cdac-array-transfer` now has twenty records. Four rows cite this flow.
**V_REF** and **LSB (differential)** cite the offline correction of the graded
batch. **Sampling cap** cites the batch replay of the DR-019 structural check.
**INL / DNL** cites the Monte Carlo replays. Check 3 verifies each cited path and
follows explicit `Supersedes` chains even when a flow has no `LATEST` pointer.

`sim/enob-estimate` and `sim/sar-sequencer-behavioral` are the two campaigns
that *did* turn out to be single-current-record, and now publish
`records/LATEST` (issue #405): each is cited from exactly one row above (`ENOB`
and `Resolution N` respectively), so a tree-wide pointer cannot land on two
rows' disjoint stamp sets the way `sim/cdac-array-transfer`'s can. Minting
their pointers surfaced one genuinely stale citation apiece — `Resolution N`
was still citing `sim/sar-sequencer-behavioral`'s pre-#263 record, and `ENOB`
was citing an `sim/enob-estimate` record one re-run behind the flow's own
`records/LATEST` — both re-pointed above, in each case reproducing the same
figures the superseded record already reported (no verdict moved).

**A third census, one level further out (check 37, added 2026-10-03).** The
two above grade *cited* records — whether a citation is current, and what grid
the record it names declares. Neither can see a campaign this document never
cites at all, and nor could anything else here: checks 3/4/5/23 grade
citations that exist, check 6 counts pointer claims, and check 11 grades a row
against [`sim/spec-coverage.json`](../../sim/spec-coverage.json) but skips any
row whose `claim_class` is outside `ratified-measured`/`draft-informational`.
When the check was added, three campaigns holding committed records were cited
by path nowhere in this document: `sim/sampling-frontend/` (indexed only under
the `structural` **Architecture** row, which cited no bench) and the two
harness self-tests `sim/harness-corner-smoke/` and `sim/mc-smoke/` (which the
**Corners** row named only as `records/` directories). All three are now cited
by record path from those two rows, no verdict moving, and the general case is
gated:

> of the **21** campaigns under `sim/` holding at least one committed record,
> **21** are cited by path in this document and **0** are not: **none** — every
> campaign holding a committed record is cited by path

(18 → **19** on 2026-11-13: issue #841's new `sim/reference-drive-budget/`
campaign holds its first committed record, and §7 Item 11's route (iii)
cites it by path. What that record measures is the series source resistance
`VREFP`/`VREFN` tolerate before the captured codes move — the reference-side
counterpart of `sim/vcm-drive-budget/`, which budgets `VCM` — so the count
moves and the "every campaign is cited" qualification does not. 19 → **20**
the same day: issue #847's new `sim/input-drive-budget/` campaign likewise
holds its first committed record, cited by path from the **Sample rate** row
above. What that record measures is the series source resistance `VINP`/`VINN`
tolerate while the front end still acquires inside the DR-006 windows — the
input-side counterpart of the same `VCM` budget — so again the count moves
and the qualification does not. 20 → **21** on 2026-12-19: issue #836's new
`sim/shared-bus-reference-drive/` campaign holds its first committed record,
cited by path from the **Sample rate** row above and from §7 Item 11. What
that record measures is how much bus-side source impedance `VREFP`/`VREFN`
tolerate behind a fixed 5 Ω slot switch at each of several swept bus
capacitances before the captured codes move — the shared-analog-bus
extension of the `VREFP`/`VREFN` budget above — so again the count moves and
the qualification does not.)

`--stats` prints that sentence live too. "Cited by path" deliberately means a
record path, not a mention of the campaign directory: saying a campaign exists
is not saying which of its records a claim rests on, and a gate that accepted
a directory mention would have passed two of those three campaigns as they
stood, since the **Corners** row already named both smoke campaigns' `records/`
directories (`sim/sampling-frontend/` was not mentioned at all). An uncited campaign is not forbidden; it
must be **named** in this sentence with its record count, so the size of the
hole is stated rather than absent.

The same gate also compares this table against
[`spec/target-spec.md`](../../spec/target-spec.md) row by row and grades the
verdict column against the vocabulary the section preamble defines (checks 7
and 8, added 2026-09-16). Those two are described once, in the preamble above
the table, and deliberately not restated here — the census paragraph below is
the standing reminder of what a second, hand-maintained copy of the same fact
does to this document.

As of 2026-09-17 the gate also reaches outside §4: check 10 compares §2's I/O
table, and the `.subckt` line §2.3 quotes, against
`design/sar_adc_top.spice`'s own top-level port list in both directions, and
recomputes §2.2's slot totals from that table's own Count and slot columns.
That one is described once too, in §2.2 and §2.3.

**What "attached" excludes, stated rather than glossed over** (this paragraph
first claimed the pointer check covered *every* such phrase, which overstated
it): a pointer claim is checked only when the phrase directly follows the
record path it is about, with nothing between them but link/quote punctuation
and an optional "the"/"record:" connector.

**Census, machine-checked** (this paragraph counts itself, its own two quoted
examples below included): of the **32** "current `…/LATEST`" phrases in this
document, **19** are attached and therefore checked; of the **13** skipped,
**8** name a record stamp within 200 characters after the phrase, and **5**
name none at all.

(12 → **13** skipped and 4 → **5** on 2026-12-29, issue #811: the dated replay
note in §7 uses the phrase in narration, so the total moved 31 → **32**.)

(17 → **19** attached on 2026-12-03, issue #1162: the five `layout/` flows
that issue re-ran each moved their `reports/LATEST` pointer, and every
supersession chain that named a displaced record was re-pointed at the new one
in place, one attached claim replacing another, so those edits did not move
the count. It moved by two because §4's Post-layout PVT row now also cites the
comparator and sampling-frontend records that issue re-minted, beside the PEX
records measured on their byte-identical GDS, and each of those two citations
is an attached pointer claim. The skipped count did not move; the total moved
with the attached count, 29 → **31**.)

(8 → **9** / 5 → **4** on 2026-11-13, issue #881: the `sim/vcm-drive-budget/`
pointer claim in the Sample-rate row of §4's table moved from the record it
used to name to the one `records/LATEST` now resolves to, and the clause
that supersession added after it names the displaced record's stamp. The
phrase is therefore no longer narration with no record after it; one phrase
changed skipped-shape, and the attached/checked count did not move.)

Those two skipped shapes are skipped for different reasons, and neither is a
gap this document intends to close by rewriting itself:

- The ones naming **no** record are narration of a correction already made
  ("…that citation is now corrected to the current `reports/LATEST`" — the
  quotation in this sentence is itself one of them). There is nothing for a
  checker to resolve them against; matching them anyway would make the gate
  unusable on a document whose style is to narrate its own supersession
  trails.
- The ones naming a record **after** the phrase are genuine forward
  citations, but in this document they are overwhelmingly *dated historical*
  statements — "Re-cited again 2026-09-15 (later) onto the current
  `reports/LATEST`, `20260915-213439-bf2256f`" was true on the date it
  carries and is superseded by a later paragraph in the same item — or a
  contrast *with* the superseded record rather than a citation of the current
  one. Graded as present-tense claims they would fail the gate on prose that
  is correct, and the only way to "fix" that would be to delete the
  supersession trail, which is the opposite of what this gate is for. Where
  such a phrase sits inside a §4 row, that row's verdict is still held to
  current evidence by the spec-table freshness check above, which reads every
  record stamp in the cell wherever it falls.

**The census is gated, because it drifted the first time it was hand-written.**
This paragraph previously read "9 of the 19", and `.github/workflows/ci.yml`
and the checker's own module docstring each repeated that number. PR #312
(2026-09-16) then added two more pointer claims of the skipped kind, and all
three statements silently became wrong — the same "a fact was true when
written, and nothing re-derives it" failure mode the citation gate itself
exists for, one level up. The numbers above are now recomputed and compared by
check 6 of
[`check_proposal_citations.py`](check_proposal_citations.py), so a pass that
adds a pointer claim gets a CI failure naming the field that moved instead of
leaving a stale coverage claim behind; `python3
docs/chipalooza/check_proposal_citations.py --stats` prints the live census in
the same sentence form as above (minus the bold markers), to be pasted back in.
The other two copies of the number have been deleted rather than re-synced, so
this paragraph is the single place the coverage is stated.

This closes a loop rather than adding a new claim: every one of PRs #239,
#242, #276, #282, #295 and #300 was a pass that had to *correct* a citation of
exactly that kind after the fact, found by re-reading the document by hand.
The check was verified against those commits' own pre-fix trees — it flags
each drift at the commit where it existed — and on its first run against the
then-current document it found one more instance still live: §4's sample-rate
row, stale since 2026-09-08, now re-pointed (see that row's own
"Both citations re-pointed 2026-09-16" note, and the verification behind it).

**The sign-off-bar numbers are gated too, not just the citation they hang
off** (check 9, added 2026-09-17). Checks 3 to 5 above gate *which* record a
row cites; until this check they said nothing about the figures the row quotes
*out of* that record — and those are exactly what the brief's two sign-off-bar
rows are graded on. They move: this document has already carried 98, then 128,
then 124, then 98 again as `layout/sar-adc-top/` was re-run against successive
`klt` builds, and on each of those moves it was a human re-read, not a check,
that carried the numbers forward with the citation. The readout below is now
the document's single present-tense statement of them, recomputed from that
record's own `drc.json`/`lvs.json` and compared field by field (including the
whole mismatch-category mapping, in both directions):

> **Sign-off-bar readout, machine-checked:**
> on the record `layout/sar-adc-top/reports/LATEST` resolves to, `klt drc`
> reports status **clean** with **0** violations, and `klt lvs` reports status
> **mismatch** with **67** mismatches and **66** errors; devices **1095**
> layout / **1095** reference / **1046** matched; nets **554** / **555** /
> **519** matched; pins **21** / **22** / **22** matched; by category
> `device.unmatched: 49`, `net.merged: 9`, `net.split: 8`,
> `topology.flattened: 1`.

To reproduce the DRC comparison in the sign-off row, run both commands from
the repository root on the October 27 GDS. Both use the curated sky130 deck
shipped with their respective klt releases and the KLayout 0.30.12 engine
recorded for this comparison.

```sh
gds=layout/sar-adc-top/reports/20261027-193335-4433671f/sar_adc_top.gds
uv run --isolated --no-project --with klayout-tools==0.6.0 --with klayout==0.30.12 klt drc "$gds" --deck sky130 --format json
uv run --isolated --no-project --with klayout-tools==0.8.0 --with klayout==0.30.12 klt drc "$gds" --deck sky130 --format json
```

The first command exits 0 and reproduces the pinned report's engine-version
warning (klt 0.6.0 was tested with KLayout 0.30.10). The second exits 3
with violations. Both reports identify the input by the same SHA-256.

**On October 3 the readout changed by one warning.** Issue
#103's PR #534 re-measured the same post-#401 composition on an unreleased
`klt 0.6.0+g65b1b4d9b6e6` build, minting `20261003-041400-571f036`. Against
`20261001-211249-1ca34e6` every device, net and pin count is unchanged and all
67 earlier entries recur verbatim, so the 66 errors are the same 66. The one new
entry is `device.geometry_not_compared` on the MiM capacitor class: that build
reports, as a warning, that KLayout's comparer treats a capacitor's area and
perimeter as secondary parameters and so does not compare them. It is a
disclosure the pinned 0.6.0 does not make, not a new defect. That takes the
count 67 → **68** and the mismatch categories from four to five. The flat LVS verdict on the October 3 record was `mismatch`. The later
controlled reference comparison is in §7 item 1 (October 15).

**Update (2026-10-27, issue #733): the readout moved by one warning, the other way.** The via1-pad-widening re-run minted `20261027-183429-b96026c2` at the released `klt 0.6.0`: every device, net and pin count is unchanged, the 66 errors are unchanged, and the `device.geometry_not_compared` entry is absent, so 68 → **67** and the mismatch categories go from five to four. The two records that carry that warning were minted on the unreleased `klt 0.6.0+g65b1b4d9b6e6` build; the 2026-10-27 record carries `0.6.0`, and its pad geometry also differs, so the tool build and the geometry both changed between the compared records and the absence is not attributed to either (issue #733 did not investigate it). The flat LVS verdict was `mismatch` in both records.

**The readout above moved most on 2026-10-01**, and for the reason the whole
chain was waiting on: issue #401 re-composed `layout/sar-adc-top/` against the
schematic this repo actually builds, so the compare is for the first time
between two *independently derived* netlists rather than two readings of the same
superseded instance list. Both sides gain the 33 `sky130_fd_sc_hd` glue cells and
8 `sky130_fd_pr` primitives the assembly had been omitting — 871 → **1095**
devices each, 804 → **1046** matched, 443/444/411 → **554/555/519** nets — and
the mismatch count *falls* to **67** from 89, in the same four categories, at an
unchanged clean DRC verdict and unchanged **21/22/22** pins. **The verdict is
still `mismatch`, still for klayout-tools#1878 alone, and #401 was not scoped to
close it** — see §7 Item 1's 2026-10-01 entry. What this readout can now be
trusted to mean is the part that changed: `layout/sar-adc-top/bin/check-composition-parity.py`
asserts, headlessly and on every commit, that the blocks placed, the net on every
one of their pins, this assembly's top-level port set and the composition the LVS
reference emits are all re-derived from `design/sar_adc_top.spice` — so these
numbers describe the current design rather than agreeing with themselves.

**The readout also moved on 2026-09-26**, for a different reason: issue
#440 placed [DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)'s
two per-domain decoupling capacitors in `layout/sar-adc-top/`, so this is the
first hop at which the *composed layout gained devices* rather than being
re-run against a new tool. `bin/generate-lvs-reference.py` emits top-level
primitive devices for the first time, which takes both sides 869 → **871** with
**804** matched, and the compare 88 → **89** — the single added entry being a
`device.unmatched` on the analog pair, whose `GND` return terminal sits on the
reference side of an already-tracked `net.merged` entry and so has no reference
device it can correspond to. The four mismatch *categories* are unchanged, DRC
is still clean at 0 violations across the same 52 rules, and `klt erc` was
re-run on the new geometry (`erc-reports/20260926-081822-203cca3/`) and is still `clean` at 0
findings. This discharges the staleness §7 Item 1 recorded when #431 landed
those two devices at schematic level only.

The readout above moved on 2026-09-24, for the first time in this document's
history in the *improving* direction: issue #355 tied the two standard-cell
macros' own digital supply rails together and out to two new top-level supply
pins (`VPWR`/`VGND`, [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)),
which takes the pin counts from 19/19/19 to **21/21/21** and the compare from
98 mismatches to **88** (nine more devices matched, 794 → 803, and one fewer
`net.merged`). Nothing about the LVS *blocker* changed — the remaining 88 are
the same klayout-tools#1878 `combine_devices`-scoping category mix as before,
now over two fewer nets on each side because each rail is one net instead of
two. What changed is that the digital section is now structurally powerable,
which is a separate claim graded by `klt erc` (§3's ERC bullet and §7 item 9),
not by this readout.

`python3 docs/chipalooza/check_proposal_citations.py --stats` prints that
sentence for every `layout/` flow, so a pass whose re-run moves the numbers
pastes the new one in rather than hand-transcribing it.

**That gate now covers six flows, not one** (2026-09-17). Check 9 grades every
readout the document states, and the document stated exactly one — the composed
top level's, above — which left the five sub-block flows it is composed from
ungated: their verdicts lived in §3 as the words "DRC-clean and LVS-clean", and
the one §4 row that grades on them (*Digital sequencer/output register —
physical implementation*) cited a README rather than a dated record. §3's
"Sub-block sign-off readouts" block now states all five in this same sentence
form, so a sub-block re-run that moves a device count, a category, or a verdict
word fails CI here. That is not a hypothetical drift class for this design:
`layout/cdac-array/`'s first LVS "match" verdict did not reproduce against its
own committed artefacts (#148), and a hand re-read is what caught it. **Since
2026-12-03 it covers eight flows**: issue #401's re-composition (PR #500,
2026-10-01) changed which sub-blocks the composition is built from, and §3's
block now states those six plus the retired inverter bank — see the dated
correction there for how the list came to lag the composition.

What this check deliberately does **not** do is parse figures out of §4's or
§7's prose: those
sections are full of *dated historical* numbers that were true when written
(the 128 and 124 above among them), and grading them as present-tense claims
would fail the gate on correct prose — the same reason checks 4 and 5 skip the
stamp-after-claim form. **No verdict moves because of this check**: the
readout states the same DRC-clean / LVS-mismatch result §4's two sign-off-bar
rows already carry, which is why it could be added without re-grading either.

**One narrow exception to that, added 2026-09-26 (check 36), because the claim
one paragraph above — that this readout is the document's *single*
present-tense statement of these numbers — was not true of the document that
made it.** Six passages in §3 and §7 restated the mismatch count in prose, in
three explicitly present-tense forms (`N mismatches on the current record`,
`currently N mismatches`, `the N-mismatch LVS gap`), and check 9 cannot see
any of them: it matches this blockquote's own sentence and nothing else. When
#440's decoupling placement moved the compare 88 → 89, the readout and §4's
row moved and all six still read 88. Check 36 re-derives exactly those three
forms against the composing flow's current `lvs.json` — the composing flow
being identified from the tree (the one flow whose `compose.json` takes in a
`blocks[]` entry that is a *cell* from a stream its own run did not produce),
never pinned in the script. The *dated* forms stay ungraded for the reason
above: "88 mismatches at the 2026-09-24 hop" was true when written and is a
statement about a superseded record, while the same figure called *current* is
a claim about whatever `reports/LATEST` resolves to today, for which there is
exactly one true value. (The three gated forms are quoted above with their
count elided as `N`, deliberately: spelling one of them out with a digit would
make this paragraph itself a present-tense claim, and the gate would —
correctly — fire on its own explanation. The dated example one sentence back
can carry its real figure precisely because being dated is what puts it out of
scope. Check 35's rationale needed the same care for the same reason.) **No
verdict moves because of this
check either** — the six passages were corrected onto the record §4's readout
already carried, and neither sign-off-bar row's verdict depends on whether the
gap is 88 or 89: it is not zero.

**The gate now also grades what a row does *not* cite** (check 11, added
2026-09-17), because checks 3 to 9 structurally cannot. Each of those grades a
row against the evidence it already cites; none can see the opposite defect —
a row graded while ignoring a campaign this repository has already indexed as
that row's own evidence. That is exactly what had happened to the Power row:
`sim/full-conversion-transient/` had carried a 9-corner whole-ADC power table
since 2026-09-12, indexed under the Power row of
[`sim/spec-coverage.json`](../../sim/spec-coverage.json) and written out in
full in
[`docs/characterization-report.md`](../../docs/characterization-report.md) —
the very source this section says this table is derived from — while this
table still read "no full-block power campaign exists" and cited only a
digital sub-block's PnR estimate. Every other check passed on that row: its
one citation was current, its bounds matched, its status word agreed. The
defect was an *absence*, and an absence cites nothing that can go stale.

Check 11 compares the row set against `sim/spec-coverage.json`, this repo's
own spec-row → bench → evidence-record index (T1 item 9, issue #31, closed
2026-09-14), whose own
completeness and pinning are already gated by `sim/check_spec_coverage.py`:
for every indexed row whose claim rests on committed evidence
(`ratified-measured` / `draft-informational`), the §4 row of the same
parameter must cite a record of every `sim/` campaign indexed under it. That
index is the basis rather than a list inside the checker, so a campaign
indexed under a spec row is discovered here automatically rather than when
someone remembers to add it. `structural` and `methodology` rows are excluded
by *class*, not by name — the index's own vocabulary says they name no DUT
quantity, and their rows cite schematics and corner-harness directories rather
than records — and this table's `| same record |` deferral is resolved rather
than skipped, so inheriting a citation is held to the same parity as making
one.

It found two live gaps, both fixed in the same pass: the Power row above, and
the Sample rate row, which had never cited `sim/vcm-drive-budget/` in §4 even
though the index files that campaign under it (§7 Item 6 cited it; the graded
row did not).

**Check 12 then gates the figures a reporting row carries**, on the same
reasoning as check 9. A min/typ/max readout is hand-copied out of a record
that is re-run whenever the design changes — this campaign alone has already
carried four different power sets as issue #257, DR-008 and DR-009 landed —
and check 3 would dutifully force the *citation* forward while leaving every
number behind it untouched. The Power row therefore states its readout once,
in a fixed form naming the corner each figure was measured at, and check 12
recomputes all of it (lowest, nominal and highest corner, each with its own
power, plus how many corners the table has) from that record's own Power
table. `--stats` prints the live sentence for every `sim/` campaign whose
current record carries one, so a fix there is a paste too.

**Neither check relaxes anything, and the Power row does not become a pass**:
it moves from "BLOCKED — no evidence exists yet" to "UNMEASURED as a spec-row
figure", with informational whole-ADC evidence reported under two stated scope
caveats — which is what `docs/characterization-report.md` already said. It
stays ungraded because no ratified power line exists to grade it against, and
because the conversion those currents were measured on is not yet correct
across its full input range.

**Check 13 closes the last hand-transcribed figure in this table** (added
2026-09-17), on the same reasoning a third time. The Area row quotes a
bounding box out of `layout/sar-adc-top/`'s own `compose.json`, and that flow
has now been re-run five times (`20260906-101939-1250ff4` →
`20260907-110058-a546200` → `20260908-072857-80df05e` →
`20260915-213439-bf2256f` → `20260915-234004-76f48b9`). On every one of those
re-runs check 3 forced the *citation* forward, and a human then established by
hand — `cmp`, or a field-by-field diff of the two artefacts — that the numbers
had not moved; that row's text is a five-deep record of exactly that manual
labour. It is also labour that gets skipped precisely when it matters, because
the one re-run where the box really does change is the one where
"byte-identical, verified directly" is the wrong sentence to carry forward.
That a re-run can move geometry without moving the composed extent is not
hypothetical here: the `v0.5.0` rebuild moved `sampling_frontend`'s own
`bbox_um.y1` (146.3 → 147.22 µm) while leaving the top-level box alone. The
Area row's readout is now this document's single present-tense statement of
the extent, and check 13 recomputes all of it — the composed `cell_name`, the
four `bbox_um` coordinates, and the width, height and mm² derived from them —
from whichever record `reports/LATEST` resolves to. Figures are compared as
*formatted* at the three decimals both the sentence and the records' own
`dbu_um` use, rather than with a numeric tolerance, so a `--stats` paste can
never be rejected by a rounding edge case.

**No verdict moves because of check 13 either**: when added on 2026-09-17, the
readout stated the same bounding box and ≈ 0.108 mm² the Area row already
carried, which is why it could be added without re-grading anything; since
issue #401's re-composition, the Area readout above now states **290.500** µm ×
**386.200** µm ≈ **0.112** mm² (guarded by
`sim/tests/test_proposal_census_prose.py`). That row remains *informational
only* — this is a raw `klt gen-compose` extent, not an LVS-clean sign-off-grade
area figure, and `spec/target-spec.md` states no area line to grade it against.

**Check 14 then grades the composed record's own inputs** (added 2026-09-18),
which is the one thing checks 3–13 structurally cannot see: each of those
grades a claim against the record it cites, and none looks at what that record
was built *from*. Three rows of this table — the two sign-off-bar rows and the
Area row — are graded on `layout/sar-adc-top/`'s composition. As of
2026-12-03, §3 reports seven sub-block sign-off readouts from their flows'
current records. Six cover flows used by the composition and one covers the
retired inverter bank. §4 gives the composed top level's own readout.
A sub-block re-run can advance its §3 figures while §4 still grades a
composition that embeds the older geometry. §3's "What the
composed top level is actually built from" block now states each composed
input's provenance — how many records of its own flow the embedded copy
reproduces, the newest of them, and whether that flow's pointer is among them
— and check 14 recomputes all of it by fingerprint on every CI run. On the
morning of 2026-09-18, two of the five inputs traced to superseded records.
The layer-by-layer XOR recorded in §3 found identical geometry for all five
inputs against their flows' then-current records, so the three row verdicts
stood. As of 2026-12-03, check 14 reports all six composed inputs as
**current**.

**Check 15 gates the Status column's upstream** (added 2026-09-18). Check 7
holds this table's Status cells to `spec/target-spec.md`'s own words, which is
the right comparison but not the *earliest* one: this repo ratifies a numeric
row by the operator approving the PR that carries its decision record, so the
record's own `- **Status**:` field moves from `proposed` to `accepted` first
and the spec table follows. In that window a §4 row can read `DRAFT` against a
spec file that also reads `DRAFT`, with both checks green, while the record
they rest on has already been ratified. Check 15 recomputes every
`spec/decision-records/` record's status from the record itself and compares it
against the readout §7 Item 4 now states, both directions. **No row in this
table is re-graded by it**: on 2026-09-18 all ten records then on disk reported
the same statuses this document assumed — DR-001 and DR-003 `accepted`, the
other eight `proposed`. Reconciled against the live directory (guarded by
`sim/tests/test_proposal_census_prose.py`), `spec/decision-records/` holds
**35** decision records: **6** `accepted` (`DR-001`, `DR-003`, `DR-022`,
`DR-031`, `DR-033`, `DR-035`) and **29** `proposed` — so the two DR-007-gated rows (ENOB, INL/DNL)
stay *Informational only*, exactly as before. What changes is that DR-007's
eventual ratification now fails CI at the moment the record moves, rather than
at the later moment someone edits `spec/target-spec.md`.

### Absolute limits

`rules-4.html` item 4 asks a proposal for "absolute limits" alongside the
target specification, and separately requires conformance to the Sky130
process's own "voltage limits". Until this pass neither this document nor
[`spec/target-spec.md`](../../spec/target-spec.md) stated any — §2.2.2's
content-list reconciliation graded that row PARTIAL on exactly this
shortfall, and §7 item 12(a) tracked it as #834. The Corners row specifies
the PVT points required for verification. Each bench reports its coverage.
For example, the [digital STA record](../../sim/digital-sta/records/20261017-194050-9522693.md)
lists eight `declared_gap` rows (including TT/125 °C) and one
`graded_nearest_stock` row (TT/27 °C/1.80 V mapped to the 25 °C library). The grid's top supply point, `1.98 V`, exceeds
the published `1.95 V` device model ceiling. A qualified operating supply
range for the assembled ADC and absolute-maximum stress ratings for the
packaged pins both remain open.

[DR-026](../../spec/decision-records/DR-026-absolute-maximum-ratings.md)
(**proposed**, 2026-11-13, issue #834) states the limits below. They are
carried in
[`spec/target-spec.md`](../../spec/target-spec.md)'s own "Absolute limits"
section, outside its `## Target table`. These limits specify conditions of
use and have no entry in `sim/spec-coverage.json`. Pin voltages use the pin's
own domain return (`GND` for the analog domain, `VGND` for the digital
domain, per §2.1 and
[DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)):

- **`VDD` (analog supply)** — 0 to `1.95 V` above `GND`. A digital low
  reaching `VGND` also requires `VDD − VGND ≤ 1.95 V`. A 1.95 V local
  analog span and a −15 mV return offset give −1.965 V gate-to-source at
  the comparator reset PFETs. Apply the [receiver checks](../../spec/target-spec.md#internal-receiver-checks)
  at low and high levels in both domains. For either
  `CLKN` at the comparator or `SAMPLE_INT` at the sampling inverter, require
  `max(GND, VDD − 1.95 V) ≤ signal ≤ min(VDD, GND + 1.95 V)`. Use the
  actual low and high levels and instantaneous rails throughout switching.
  With archived ngspice 46 defaults and ideal rails at TT/27 °C/1.80 V,
  five of 60 `SAMPLE_INT` samples fell
  below 0 V and five exceeded 1.80 V. Midscale samples reached −98.2145 µV
  and 1.80004 V. Across all 60 samples, the largest excursions were
  98.4 µV below ground and 40 µV above supply. At those samples one
  inverter gate–source voltage lies beyond its 0 V endpoint. The largest
  sampled gate–source magnitude was about 1.80010 V, below 1.95 V.
  Physical crossings and continuous-time extrema remain unresolved.
  [Archived samples](../../sim/supply-impedance-sensitivity/corners/20261106-200009-13a2d50/ideal__tt_27c_1.80v.log#L3045-L3163)
- **`VPWR` (digital supply)** — 0 to `1.95 V` above `VGND` for rail-to-rail
  clock drive at the flip-flop. This is a necessary receiver bound; the
  maximum supported span of the assembled digital rail is open and may be
  lower. A digital high reaching `VPWR` also requires
  `VPWR − GND ≤ 1.95 V` at the analog receiver. Apply the [receiver checks](../../spec/target-spec.md#internal-receiver-checks)
  at low and high levels in both domains. During reset and evaluation each comparator
  output `Q` (`COMP_OUT` and `OUTN_NC`) must satisfy
  `max(VGND, VPWR − 1.95 V) ≤ Q ≤ min(VPWR, VGND + 1.95 V)` at the X3/X7
  pair in its XNOR. XNOR X0/X8 and mux X4/X5 on both paths have internal
  drawn sources and need switching waveforms. Joint PVT qualification and the
  limiting span for the 84 special NFETs remain open (DR-026, item 8).
- **`VINP`, `VINN` and `VCM`** — 0 to `1.95 V` above `GND`, never above
  `VDD`. Midscale (0.90 V on 0/1.80 V rails) fits these body–source windows.
  In hold the input switches have drawn gate-to-pin differences of −0.90 V
  and +0.90 V. The fixed-gate common-mode switches give the same differences.
  Checking the switch biases through acquisition and hold also requires
  the internal diffusion voltages. For `VCM` these are `BOT_OFF_P` (fixed
  gates), `BOT_OFF_N` (`HALF_LSB_EN`/`HALF_LSB_ENN`) and `BPREF_P`/`BPREF_N`
  (`SAMPLE`/`SAMPLEB`). Full-cycle qualification remains open.
- **`VREFP`, `VREFN`** — 0 to `1.95 V` above `GND`, never above `VDD`.
  Keep `0 ≤ VREFP − VGND ≤ 1.95 V` at the fixed gate of `XMoff_p_refp`.
  Check gate-to-reference and bottom-plate voltages at both CDAC select
  levels and at the offset switch driven by `HALF_LSB_EN`. Switching
  extrema remain open.
- **`CLK`, `RST_B`** — between `VGND` and `VPWR`, at most `1.95 V` above
  `VGND`, for the rail-sourced flip-flop input gates. Reset devices X15,
  X22 and X26 have internal drawn sources. The clock inverter
  meets the electrical gate–source spans in both settled ideal states.
  Switching levels at its gate, output and rails still need checking (below).
  For **`DOUT9..DOUT0` and `BUSY`**, this powered rail window satisfies both
  output devices’ electrical drain–source spans and the PFET body-to-output
  check (derivation below). Keep host drivers high impedance during conversion,
  reset and power-off. Allowable back-drive current and duration remain open.
- **MiM capacitors.** The PDK model requires `abs(Vplate1 − Vplate2) ≤ 5.0 V`
  on all 28 `sky130_fd_pr__cap_mim_m3_1` instance lines. These comprise 20
  CDAC lines, four front-end bootstrap and sampling capacitors, and four
  top-level offset and decoupling capacitors. For each bootstrap capacitor
  compare its `BOOST` and `BSBOT` nodes on the same half at the same instant.
  DR-026 item 9 gives an isolated CDAC termination result. Worst-case
  differentials in the assembled converter remain open.
- **Operating range, model-validity span and stress rating.** These are
  three different things (operator ruling on PR #842, 2026-12-06; DR-026
  Decision). The limits above include device model spans and proposed external
  drive windows. The qualified operating range is open. The grid's `1.62`, `1.80` and `1.98 V` points
  are verification points, and the top one is 30 mV above the `1.95 V` span
  (DR-026 Open item 5). Every stress rating (undershoot, storage
  temperature, ESD and latch-up current, output back-drive) is open.
- **Integration drive rule.** Reference-drive qualification depends on the
  operator's rail and span decision (DR-026 Open item 10). Qualify the clock,
  reset and analog input drives against both instantaneous die-pin bounds
  with positive margin at the ratified corners, and the reference drives once
  that decision is made. Verify the logic levels, reference span
  and input range with the selected pad and package (#836). A full 1.80 V
  reference span leaves zero total headroom on 1.80 V die rails. At nominal
  rail equality the reference PFET has drawn `V_BS = 0 V`, within its model
  span. The operator’s positive-margin requirement creates the conflict with DR-003's
  ratified `V_REF = V_DD` and 3.515625 mV differential LSB. A smaller span
  changes full scale and the LSB. Preserving full scale with positive
  margin requires wider die rails. [DR-026 Open item 10](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#10-reference-span-and-integration-margin)

  A series resistor can damp a clock edge. Crediting it with a settled level shift
  requires current. Crediting a clamp with millivolt margin requires its
  measured I–V response. The informational TT Power experiment below gave
  0.000 mV clock margin on ideal rails.
  The TT deficits below describe the tested board drives. The integrated
  drive margins and pad stress ratings remain open.
- **Die-return offset.** The limit for the current design with compliant pin
  drives is **open**. DR-026 item 7 records an informational historical
  allocation of **±15 mV** for `VGND − GND` with separate bonds and on-die
  decoupling during the 12 MHz
  midscale conversion (3.2–4.2 µs). The [nine-corner run](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md)
  used the earlier netlist and PDK. The [current-design repeat](../../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md)
  covers TT/27 °C/1.80 V only. Nine-corner verification and qualification
  for externally imposed offsets remain open. At a crossing, evaluate each
  pin window against the receiving domain's rails at the same instant. In the TT repeat,
  board-driven `VREFP`, `VREFN` and `RST_B` cross their chosen die-pin
  windows by 5.19, 4.51 and 5.34 mV respectively. For the switching clock,
  an [informational TT Power record](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md)
  minted from a dirty tree at `2b960af0` with ngspice defaults reports
  simultaneous clock-to-rail differences over the conversion window.
  `min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV.
  These margins are not solver-converged. Physical crossings at either rail and
  clock margins at the other eight corners remain unverified (DR-026, item 7).
- **Open, with no number stated**: pin undershoot below the domain return
  (carried open — the PDK publishes no pin rating; the device-pair rule
  gives only a necessary bound of −0.3 V on `VINP`/`VINN`, not promoted to a
  rating, and a packaged-part undershoot rating belongs to whoever builds the
  padframe, DR-026 Open item 1); operating temperature; storage temperature;
  ESD (HBM/CDM) plus latch-up current; the internal bootstrap nodes
  (in the isolated front end at TT/27 °C/1.80 V, `XSd_p` has drain at
  `G_P` and source at `GND`. Its 409 ns sample gives `V_DS = 3.2878 V` at
  `VINP/VINN = 1.6/0.2 V`, above the 1.95 V model ceiling. The nine-corner
  PEX bench measures `BOOST_P` relative to ground during acquisition.
  Its largest sampled value occurs at TT/27 °C/1.98 V, **3.45918 V
  schematic and 2.98896 V extracted**. The gate stress of `XSe_p` depends
  on `SAMPLEB` and its two diffusions at the same instant. Bootstrap
  reliability requires device-specific evidence for the stress duration and
  lifetime, or a circuit change with terminal voltages verified within
  supported limits across inputs, phases and ratified corners.
  [409 ns front-end record](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md) ·
  [PEX results](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) ·
  [DR-026 item 6](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#bootstrap-stress)); the 84 `sky130_fd_pr__special_nfet_01v8` devices in `dfrtp_1` on
  `VPWR`, whose bound the `VPWR` row above does not carry (Open item 8); and
  the `TOP_P` / `TOP_N` summing nodes, for which no bound is stated and which
  stay unbounded here (Open item 9). The PDK publishes no rating for the first
  four, so each is named as a gap rather than filled — per this repository's
  own rule that a value which cannot be sourced is left open. (DR-026 also leaves open
  the terminal voltage of `sky130_fd_pr__res_generic_po`, which bounds
  nothing here: that device appears only in `design/smoke_test.sch`, never
  in `design/sar_adc_top.spice`.)

**What kind of limit `1.95 V` is — the caveat travels with the number.** It
is the ceiling of the span SkyWater's own device documentation publishes
under the heading *"Operating Voltages where SPICE models are valid"* for
`sky130_fd_pr__nfet_01v8` and `sky130_fd_pr__pfet_01v8` (SkyWater SKY130 PDK
documentation, *Device Details*, fetched 2026-11-13, sha256
`506021827f52b26673daf8b580f8d79d408724af3138a65695bde86e5c1c6e49` on the
page's reST source). The **1.95 V core-FET terminal-pair ceiling** and the
**5.0 V MiM plate-to-plate span** describe model validity. SkyWater also
publishes diode breakdown parameters. These entries establish no
absolute-maximum stress rating for the ADC pins. DR-026 records the search
of the pinned install (open_pdks `f6eeac7d`) for such ratings.

For a PFET with source at the supply, a gate at return makes `|V_GS|`
equal the supply-to-return voltage. A drain at return makes `|V_DS|`
equal that voltage. If both gate and drain are at return, both
magnitudes equal the supply span.

The external drive windows use the receiving devices' connections. For
the analog and reference inputs, the chosen `GND`–`VDD` window satisfies
the pin-connected body–source bounds. For digital inputs on `dfrtp_1`,
`CLK − VGND` (X17) and `RST_B − VGND` (X13) must lie in [0, 1.95] V,
and `CLK − VPWR` (X18) in [−1.95, 0] V. Driving the inputs between
instantaneous `VGND` and `VPWR` satisfies these gate–source checks when
the digital supply span is at most 1.95 V. The clock also drives
`xinv_clkcap`, whose X0 and X1 have their drawn sources at `CLKN`. Ideal
`CLK/CLKN` levels of 0/1.80 V give the NFET −1.80 V gate to drawn source.
At 1.80/0 V the HVT PFET sees +1.80 V in that order. X0's other diffusion
is tied to `VGND` and X1's to `VPWR`. Taking the lower diffusion as the
NFET source and the higher as the PFET source gives settled electrical
`V_GS` (X0, X1) of (0, −1.80) V at clock low and (+1.80, 0) V at high.

For `DOUT9..DOUT0` (`dfrtp_1` X19/X5) and `BUSY` (`or3_1` X0/X3),
let the output lie between the instantaneous powered rails with
`VPWR − VGND ≤ 1.95 V`. The output PFET’s electrical source is `VPWR`,
so `−1.95 V ≤ Vout − VPWR ≤ 0`. The NFET’s electrical source is `VGND`,
so `0 ≤ Vout − VGND ≤ 1.95 V`. A 0.90 V output on 0/1.80 V rails gives
−0.90 V and +0.90 V, respectively. The host high-impedance rule applies
until injection or contention current, duration and power-off drive are
qualified for the output state and load.

**One conflict this surfaces, stated and not resolved.** `1.95 V` is `1.5 %`
*below* the ratified grid's top supply point of `1.98 V`
(`sim/harness/corners.py`), and committed evidence exists at that point — the
corner id `tt_27c_1.98v` appears in
[`sim/cdac-array-transfer/records/20261228-161817-c98d27e1.md`](../../sim/cdac-array-transfer/records/20261228-161817-c98d27e1.md) — issue #811's 2026-12-28 batch replay, superseding
[`sim/cdac-array-transfer/records/20260821-062504-433a294.md`](../../sim/cdac-array-transfer/records/20260821-062504-433a294.md) —
among others. So part of this repository's ratified sweep lies outside the
span SkyWater warrants its models over: the devices' documented envelope is
`+8.33 %` of nominal, narrower than the `±10 %` swept. **No row of the table
above is re-graded by this, and the Corners row is not relaxed, narrowed or
re-ratified** — results at `1.98 V` are not asserted to be wrong, only
reported outside the warranted span, which no document in this repository
had previously said. The disposition is the operator's (DR-026 Open item 5);
it is recorded as §7 item 12(a) below.


---

## 5. Test-plan outline (packaged part, if fabricated)

This section is written against this design's *current* port list (§2) and
would need revision once §7's open items (differential-reference budget,
top-level layout) close. **That first claim is machine-checked rather than
asserted** (check 19 of the [citation gate](check_proposal_citations.py), added
2026-09-25): every port of `design/sar_adc_top.spice` must be named somewhere
in this section, so a port added to the block's interface fails CI here instead
of leaving a bench plan that quietly describes an older part. It had gone stale
in exactly that way for a day before this check landed — **three** of the four
supply terminals below joined the interface on 2026-09-24, after this section
was first written (`VPWR`/`VGND` by
[DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)
via issue #355, `GND` by
[DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) via issue
#362), and step 1 went on powering the 19-port block meanwhile.

**Supply terminals, machine-checked too**: this part presents **4** supply
terminals — `VDD`, `VPWR`, `VGND`, `GND` — and that set is recomputed from
§2.2's own rail rows (the rows charged against no slot) in both directions, so
neither a rail dropped from this list nor one invented in it survives CI.

1. **Bring-up / DC sanity.** Feed the **analog** rail `VDD` = 1.8 V and the
   **digital** rail `VPWR` = 1.8 V from the same 1.8 V supply point but on
   separate feeds, and bring the analog return `GND` and the digital return
   `VGND` back separately to a single **off-die** star point. Both
   [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)
   (Decision item 5) and
   [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) (Decision
   item 5) put that star point off-die deliberately and neither specifies it
   further; `sim/full-conversion-transient/`'s own testbench already drives
   `VDD`, `VPWR` and `VGND` as independent sources returning to one node, so
   the bench arrangement mirrors the simulated one rather than inventing a
   second convention. **Do not bond `GND` and `VGND` together at the socket.**
   On-die they are already one node — bulk sky130 offers no isolation, and this
   composition's own extraction reports them as the single net `GND|VGND|VSS`
   (884 devices on `layout/sar-adc-top/reports/LATEST`, `20261203-015327-2ebfc40f`;
   was `GND|VGND`, 692 devices in DR-012's pre-#377/#440/#401 "Verified, not assumed"
   baseline) — so a package-level
   short between them changes nothing electrically *and* destroys the one thing
   the split buys: a digital return that travels off-die instead of through the
   substrate past the comparator. A board that ties them makes DR-010's
   partition unmeasurable on silicon, which is the same reason DR-010 and
   DR-012 both rejected tying them in metal. Inside a Chipalooza harness slot
   the feeds are the harness's to provide: both predecessor harnesses give a
   slot one switched supply per rail (§2.2.6), and whether the Sky130 slot
   separates two domains that share a rail is unpublished (§7 item 9). At
   nominal supply, set `VREFP`
   to 1.8 V, `VREFN` to 0 V and `VCM` to 0.9 V. Drive both `VINP` and
   `VINN` to `VCM` for zero differential input. Measure the idle current
   separately on `VDD` and `VPWR` with `RST_B` asserted and `CLK` held low.
2. **Functional / decode check.** Drive `VINP = VCM + Vdiff/2` and
   `VINN = VCM − Vdiff/2` to hold the input common mode constant.
   The testbench uses −0.78, −0.25, 0, +0.25 and +0.78 times `V_REF`,
   with ideal offset-binary codes 113, 384, 512, 640 and 911, respectively.
   Apply the first level, release `RST_B` before the first rising clock
   edge, and discard the startup conversion. Hold the first level through
   its measured acquisition. [Full-conversion testbench](../../sim/full-conversion-transient/testbench/full_conversion_tb_fragment.spice).

   Record `CLK`, `BUSY` and `DOUT9..0` together. Read the word midway
   through the last clock period with `BUSY` high, half a period before
   its falling edge. At that edge the sequencer clears bits 8 through 0.
   Keep `DOUT9` as bit 9. When it is zero, invert the nine low bits.
   When it is one, use them as captured. This gives the same offset-binary
   word the testbench reads from the internal XOR outputs and `DOUT9`.
   Check that the decoded codes increase across the five inputs and record
   the error from ideal at each.
   [Top-level netlist](../../design/sar_adc_top.spice) and [capture timing](../../sim/full-conversion-transient/README.md).
3. **Static linearity (INL/DNL).** Apply a slow, linear differential ramp
   across the conversion range at fixed common mode. Decode each sample
   as in step 2 and build a code-density histogram. Report missing codes,
   DNL and INL. Compare against the eventual ratified bound
   (currently DRAFT, DR-007 candidate ≤ ±2.0 LSB).
4. **Dynamic performance (ENOB).** Drive a low-distortion differential sine
   near the conversion Nyquist frequency (`f_sample/2`, where
   `f_sample = f_clk/12`). Choose an integer number of tone cycles in the
   capture window and compute SNDR and ENOB from the FFT of the decoded words.
   DR-007's ENOB target is still DRAFT.
5. **Sample-rate / clock-margin sweep.** Sweep `CLK` frequency across the
   provisional 1.2–12 MHz range (§4) and record where functional decode
   first degrades — this is the silicon measurement that would finally
   produce the settling-time evidence `spec/target-spec.md`'s sample-rate row
   is still waiting on.
6. **Power.** Measure supply current **per terminal**, not on `VDD` alone.
   §4's Power row carries a simulated ADC-core figure over the ratified
   9-corner grid to compare a bench measurement against, but that figure is
   a sum over the **5** current columns of
   `sim/full-conversion-transient/records/LATEST`'s own Power table —
   `I(VDD)`, `I(VPWR)`, `I(VREFP)`, `I(VCM)`, `I(VREFN)` — of which `VDD` is
   one term. Meter all five feeds. For comparison with the simulated power,
   use the testbench's input sequence and average each source current over
   all 12 clock periods of conversion 3 (zero differential input at 12 MHz
   master clock). Sum each source voltage times the magnitude of its mean
   current, as in the record. At the specified 0 V, `VREFN` contributes
   zero power even when it carries current. That term list is
   recomputed from the cited record's own Power-table header by check 19, so a
   re-measurement that adds or drops a source cannot leave this step metering a
   different set of terminals than §4 sums over. The comparison's own caveats
   are §4's and are unchanged: the simulated figure is the ADC core only (every
   rail and reference in that testbench is an ideal source — this design has no
   reference buffer, clock generator or output driver yet), and it is the
   current of a conversion that is not yet code-correct across its full input
   range (§7 Item 8), so it is a sanity scale rather than an expected result.

No test-equipment list or bench schedule is proposed here — that is
downstream of a packaged part existing, which is itself downstream of §3/§7's
open layout work.

---

## 6. Input interface note

- **Differential only.** This design has no single-ended mode; the unused
  gf180-sar-adc-style `MODE` pin does not exist here (a design divergence,
  not an oversight — this repo's CDAC/sampling-frontend topology was
  designed differential-only from the start,
  [DR-005](../../spec/decision-records/DR-005-cdac-array-design.md)).
- **Full-scale range**: 0–`V_REF` = 0–1.8 V single-ended per side; the
  differential LSB is `2·V_REF/2^N = 3.5156 mV`, i.e. a `2·V_REF = 3.6 V`
  differential full-scale span. This stays entirely within the 1.8 V core
  rail per §2.1 — it does not, and is not proposed to, extend to any
  higher-voltage rail.
- **Which pads carry the input and reference**: `VINP`/`VINN` (dedicated
  pads) carry the analog input; `VREFP`/`VREFN` set the full-scale
  reference (differential — see §2.2's open item on whether the harness's
  bandgap reference can supply this directly); `VCM` sets the common-mode
  operating point.

---

## 7. Open items before this design would be ready for the brief's sign-off bar

Stated in order of size, and each pointing at the issue that already tracks
it — this document does not invent new tracking for work this repo's issue
tracker already owns.

1. **Top-level layout exists but is neither LVS-clean nor post-layout
   simulated (still the largest gap).** The October 27 `sar_adc_top` GDS passes the
   pinned 0.6.0 DRC deck. The 0.8.0 check of that same stream found
   poly endcap and via3 width violations. Section 4 cites both checks.
   The remaining sign-off work includes a device-level LVS match against
   the real schematic and a post-layout PVT simulation of the assembled ADC.

   The December 10 diagnostic reused the December 3 extraction and its
   unmodified 22-port schematic reference. With KLayout 0.30.12, klt
   0.10.0 reported 66 errors on the original request. Adding only the
   `GND`/`VGND` join matched all 1,095 devices with zero errors. The
   `hints.short_nets_applied` warning identifies that join as an assumption
   supplied by the request. The repository’s pinned klt 0.6.0 ignored the
   hint and reported 66 errors. [Diagnostic and requests](../../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md#the-2026-12-10-diagnostic)

   Issue #103 required ratification of DR-031 (submitted for two-key
   ratification in PR #1272 after PR #1266 merged without triggering the
   hold). The operator ratified head `02d3e251` on 2026-12-13 without the
   market key, and PR #1272 merged on 2026-12-14 (item 24). Issue #103 now
   requires completion of the layout pin
   work under #729 and a fresh extraction and LVS run on the pinned build
   that records the asserted join and a zero-error match under the record's
   conditions. The brief also
   requires post-layout PVT results for the assembled ADC. [Final signoff on #103](https://github.com/2AMLogic/sky130-sar-adc/issues/103)

   Top-level layout is tracked as
   #103 (top-level routing/assembly), which lists #99, #100, #101, and #102
   as its four sub-block dependencies — **all four are now closed.** #99
   (sampling front-end layout) closed via PR #152 (merged
   2026-09-05T23:22:50Z): DRC-clean and LVS-clean, 24/24 devices, 17/17
   nets, 12/12 pins matched, with three negative controls confirming the
   checker catches a body-tie, device-parameter, and capacitor-top-plate-net
   corruption respectively (record:
   [`layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md`](../../layout/sampling-frontend/reports/20261203-015110-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; the flow's overall verdict is PASS; against the record it supersedes every file is byte-identical except `record.md`'s record-stamp, PDK-root and repo-commit lines and, in 24 JSON envelopes, the record path they name and `provenance.pdk.source`), superseding [`layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md`](../../layout/sampling-frontend/reports/20261027-183401-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run; the flow's overall verdict is PASS, its `drc.json` and `lvs.json` differ from the record it supersedes only in input hashes, and `compose.json`'s `bbox_um.y1` moves 58.97 → 58.98 µm), superseding [`layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md`](../../layout/sampling-frontend/reports/20261021-104725-ddc1d72/record.md),
   formerly `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts are identical to [`layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md`](../../layout/sampling-frontend/reports/20260924-232823-66dca3c/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) — issue #377's `GND` pin promotion, which
   supersedes `20260918-191227-935ce76/` (issue #326's minimum-area rebuild,
   itself at a field-identical DRC/LVS verdict to the
   `20260915-120718-1e90b14/` it superseded); see this item's citation-freshness corrections below for why
   that one in turn superseded `reports/20260906-230125-0904419/` and, in
   turn, the originally-cited `reports/20260905-204934-f012255/`).
   #101 (comparator layout — **done**, DRC/LVS-clean) and #102 (SAR
   sequencer layout — **done**, DRC-clean and LVS-clean as of #141) are
   closed and settled. #100 (CDAC array layout) is closed and its layout is
   DRC-clean. Its original committed LVS "match" verdict was found,
   2026-09-05, not to reproduce against its own committed artefacts —
   byte-identical GDS/reference-SPICE inputs, the same toolchain versions
   its own provenance block stamps, reported mismatch (48 errors). That
   regression, tracked as #148, has since been root-caused (`klt lvs`'s
   `options.combine_devices` unreliably re-summing hundreds of
   identical-valued parallel unit capacitors into one combined device) and
   fixed (the array's 1024 drawn unit capacitors now compare 1:1 against
   the reference, with no folding needed); the replacement record's LVS
   match reproduces on repeat runs, so #100 is once again reported
   LVS-clean here. With all four original sub-block dependencies closed,
   #103 was promoted (`loom:issue`, 2026-09-05T23:47:57Z) and claimed by a
   Builder (`loom:building`, lease acquired 2026-09-05T23:52:56Z), which
   shipped a fifth composition-level block the assembly needs directly —
   `layout/seln-inverters/` (nine `sky130_fd_sc_hd__inv_1` instances laying
   out `SELn<i> = NOT(DOUT<i>)`; DRC-clean and LVS-clean against its own
   hand-written gate-level netlist, PR #166 — see "The composed top level
   still implements issue #56's superseded glue" below, added 2026-09-25,
   for why that netlist is no longer this design's top-level glue) — plus a
   floorplan/routing investigation that probed
   every sub-block's own committed GDS geometry directly (not just each
   block's published pin-position table). That investigation found a real
   sub-block-layout completeness gap, not a floorplan/routing question this
   issue can resolve on its own: `cdac_array`'s (#100) `VDD` pin is a bare
   `nwell` region with zero drawn tap/contact, and its `SELp<i>`/`SELn<i>`
   pins are bare-poly straps with no safe field-poly landing area — neither
   can be physically contacted by a top-level composition without risking a
   silent electrical defect (full detail in
   `layout/sar-adc-top/README.md`). That gap was tracked as **#165**
   (`cdac_array: VDD (nwell) and SELp/SELn (poly gate) pins have no
   externally-contactable landing geometry`) and has since **closed**: PR
   #170 (merged 2026-09-06T02:19:15Z) added a real n-well tap (contacted up
   through `licon1`/`mcon` to a met1 landing pad, mirroring
   `layout/comparator/`'s own `tap_shapes()` recipe) for `VDD`, and a poly
   landing pad for each of the 18 `SELp<i>`/`SELn<i>` gate-tie straps,
   placed inside the switch template's own diffusion-free clearance so the
   original channel width — and every switch transistor's extracted
   `L`/`W`/`AS`/`AD`/`PS`/`PD` — is unchanged. `cdac_array`'s own
   DRC/LVS/common-centroid checks were re-run clean against the new
   geometry. Every top-level pin — the 18 SEL nets and `VDD` included — has
   now been independently verified to have real, externally-reachable
   conductor, so the composition/routing plan was ready to execute — and it
   has since been executed. **PR #174 (merged 2026-09-06T04:46:23Z)** placed
   all five sub-block layouts via `klt gen-compose` and hand-routed every net
   `design/sar_adc_top.sch` calls for via `klt draw`, producing a committed
   `sar_adc_top.gds`
   ([`layout/sar-adc-top/reports/20260906-043420-662a84d/`](../../layout/sar-adc-top/reports/20260906-043420-662a84d/)):
   `klt drc` is clean (0 violations), and connectivity is verified net-by-net
   correct via an unfiltered `klt extract` against the intended interconnect.
   `klt lvs` itself still reports a mismatch (867/867 devices, matched 812;
   23 pins promoted vs. the design's own 19) — not from a routing defect, but
   because no `klt extract` declared-pin mechanism reliably promotes exactly
   this design's own top-level interface once composed from five
   independently-labeled sub-blocks with no governing top-level DEF (two of
   the five are placed-and-routed standard-cell macros whose own internal,
   generic net labels collide with this design's ports once flattened).
   Filed generically at
   [klayout-tools#1513](https://github.com/2AMLogic/klayout-tools/issues/1513)
   per this repo's friction protocol — full trace in
   `layout/sar-adc-top/README.md`'s "LVS pin declaration blocker" section.
   **Update this pass**: klayout-tools#1513 **closed** 2026-09-06T06:45:36Z,
   fixed by klayout-tools#1515 (merged the same minute), which adds
   `--pin-source-cells` — a `klt extract`/`klt lvs` mechanism that resolves a
   composed assembly's top-level ports by physical label position instead of
   string-matching internal net labels, exactly the mismatch this issue hit.
   **Not yet actionable**: PyPI's `klayout-tools` package still tops out at
   0.4.0 (checked 2026-09-06 via `pip index versions klayout-tools` and
   `pypi.org/pypi/klayout-tools/json`) — the same version already pinned in
   `layout/requirements.txt` — so the fix is merged to `main` upstream but
   not yet in a cuttable release; bumping the pin today would not pick it up.
   **#103 itself remains open, `loom:blocked`, for a narrower reason than
   before** (the Curator's 2026-09-06 re-checks tracked this in two steps:
   first confirming the block reason moved from "no assembly exists" to
   "assembly exists, DRC-clean and connectivity-verified, but an automated
   LVS match is blocked on klayout-tools#1513," then — once #1513 itself
   closed — confirming the block is "not yet actionable" rather than
   resolved, since the fix has no release to consume yet) — re-check once a
   `klayout-tools` release `> 0.4.0` publishes, then bump the pin and re-run
   `layout/sar-adc-top/`'s `klt lvs` with `--pin-source-cells` naming the two
   placed-and-routed macro sub-cells (`sar_sequencer`, `seln_inverters`) to
   confirm it actually clears the mismatch. All four original sub-block
   issues, #165, #103, and PR #174 roll up under epic #25 / tracker #23. (Epic #25
   itself closed 2026-09-15 as superseded -- its work landed under #99-#103,
   and #103's residual scope stays open; tracker #23 remains open.)
   **#103 is still the blocker for the brief's "post-layout PVT simulation
   and DRC/LVS-clean GDS in-repo" acceptance criterion** — DRC-clean is now
   met, LVS-clean is not, and no post-layout PVT re-simulation of the
   assembled top level has been run; that criterion is marked PARTIAL/UNMET
   in §4, not fabricated or optimistically assumed.

   **Update this pass (2026-09-06, following issue #180's comparator
   re-draw)**: `layout/sar-adc-top/` was re-verified against the amended
   comparator geometry (11-device topology, DR-004 Amendment A) in the same
   PR (#188) that closed #180, minting a fresh record that supersedes
   `reports/20260906-043420-662a84d/`:
   [`layout/sar-adc-top/reports/20260906-101939-1250ff4/record.md`](../../layout/sar-adc-top/reports/20260906-101939-1250ff4/record.md)
   (`reports/LATEST` now points here). Verdicts are unchanged in kind —
   `klt drc` clean (0 violations), connectivity independently verified
   net-by-net correct (same one net-naming artifact on `CLK`, still not a
   real short/open), `klt lvs` still a mismatch for the same upstream
   pin-declaration reason (devices layout=869/reference=869, matched=794;
   23 pins promoted vs. 19 expected — the small device/matched-count shift
   from the prior record's 867/867/812 is the comparator's own +2-device
   topology change (9 → 11) propagating through the composed count, not a
   new or different defect). #103 itself remains open/`loom:blocked`, still
   waiting on a `klayout-tools` release newer than the PyPI-pinned 0.4.0 to
   consume klayout-tools#1515's `--pin-source-cells` fix — unchanged by this
   update.

   **Re-verified 2026-09-06 (this pass, live, no new layout work)**: #103 is
   still open and still carries `loom:blocked`, and PyPI's `klayout-tools`
   still tops out at **0.4.0** — the version `layout/requirements.txt`
   already pins — so klayout-tools#1515's fix remains merged-but-unreleased
   and the LVS-match blocker is unchanged. No new top-level layout record
   was produced this pass, and none is claimed: §4's "post-layout PVT
   simulation, full ADC" row stays **UNMET / BLOCKED** and its "DRC/LVS-clean
   GDS, full ADC" row stays **PARTIAL (DRC met, LVS unmet)**, citing the same
   `20260906-101939-1250ff4` record as before. The brief's sign-off bar
   (acceptance criterion 3) is therefore still not met.

   **Update this pass (2026-09-07, PR #227 — pin-declaration blocker
   resolved, a second, distinct blocker surfaces)**: PR #227 renamed this
   flow's own routing cell from the generic `ROUTE` (which collided with
   `comparator`'s and `sampling_frontend`'s own internal `ROUTE` cells once
   composed) to a globally-unique `SAR_ADC_TOP_ROUTE`, then re-signed off
   with `klt lvs --pin-source-cells route__SAR_ADC_TOP_ROUTE` (built against
   klayout-tools commit `2313dd0`, i.e. klayout-tools#1515, via a new
   `SAR_ADC_TOP_KLT` env override — the PyPI-pinned `0.4.0` in
   `layout/requirements.txt` still predates that commit). This reaches an
   **exact 19/19/19** promoted/reference/matched top-level pin
   correspondence — klayout-tools#1513 is resolved, not merely
   fixed-upstream-but-unreleased as the previous update described. `klt lvs`
   itself still does not reach a clean match: with the pin gap gone, a
   second, distinct gap surfaced — `options.combine_devices` is a single
   flag over the whole flattened netlist with no per-subcircuit scoping,
   and three sub-blocks (comparator, sar_sequencer, seln_inverters) need it
   `true` while the other two (cdac_array, sampling_frontend) need it
   `false`; devices remain layout=869/reference=869, matched=794 (unchanged
   from the prior record — the same flattened netlist, only pin promotion
   changed). Filed generically at
   [klayout-tools#1552](https://github.com/2AMLogic/klayout-tools/issues/1552)
   per this repo's friction protocol. That issue has since closed too,
   fixed by klayout-tools#1556 (commit `5598e540`) — but, like #1515 before
   it, not yet in a published release: `klayout-tools` is still `v0.4.0` on
   both PyPI and the upstream repo's own tags. `#1556`'s own
   `combine_devices_per_circuit` helper was then found to skip the existing
   whole-netlist path's `#559`/`#1497` resistor-offset and capacitor-C
   corrections — an unverified caveat for whether it is safe to adopt for
   this design's CDAC sub-block, filed at
   [klayout-tools#1557](https://github.com/2AMLogic/klayout-tools/issues/1557).
   That issue has since closed too, fixed by klayout-tools#1560 (commit
   `2d603ba5`), again not yet in a published release. New record,
   superseding `20260906-101939-1250ff4`:
   [`layout/sar-adc-top/reports/20260907-110058-a546200/record.md`](../../layout/sar-adc-top/reports/20260907-110058-a546200/record.md)
   (`reports/LATEST` now points here). §4's two blocked rows are updated to
   cite this record and the narrower (device-match-only, not
   pin-declaration) blocker. **#103 remains open, `loom:blocked`** — the
   Curator's 2026-09-07 re-checks confirm the block reason is now "waiting
   on a `klayout-tools` release newer than `v0.4.0` that includes commit
   `2313dd0` (#1515), commit `5598e540` (#1556), and commit `2d603ba5`
   (#1560)," not an open upstream question of any kind. The brief's
   sign-off bar (acceptance criterion 3) is therefore still not met, though
   the remaining gap is narrower than at any prior update in this section.

   **Update this pass (2026-09-15): the release blocker has cleared.**
   `2AMLogic/klayout-tools` published
   [`v0.5.0`](https://github.com/2AMLogic/klayout-tools/releases/tag/v0.5.0)
   at 2026-09-15T02:19:49Z (`gh api repos/2AMLogic/klayout-tools/releases`,
   this pass). Verified, not assumed, that it actually contains all three
   named commits — `gh api
   repos/2AMLogic/klayout-tools/compare/v0.5.0...<commit>` for each of
   `2313dd0` (#1515), `5598e540` (#1556), and `2d603ba5` (#1560) reports
   `status: behind` (each commit is an ancestor of the `v0.5.0` tag), not
   `diverged` or `ahead`. #103 itself has since been reclaimed off
   `loom:blocked` and is `loom:building` again as of this pass (no
   `loom:blocked` label present), consistent with the release landing. This
   document does not itself claim the device-match blocker is *resolved* —
   only that the upstream release gate #103 was waiting on has cleared and
   a build against it is in progress; whether `klt lvs` now reaches a clean
   match against the updated toolchain is #103's own finding to report, not
   this compilation's to anticipate. §4's two sign-off-bar rows below are
   corrected to drop the stale "still pending a klayout-tools release"
   framing accordingly; they are not yet updated to a MET verdict, since no
   new `layout/sar-adc-top/` record exists yet reflecting a v0.5.0-built
   result.

   **Citation-freshness correction (2026-09-08, no new layout work)**: that
   pass re-pointed §4's two sign-off-bar rows at the
   `20260907-110058-a546200` record but left §4's **Area** row still citing
   the superseded `20260906-101939-1250ff4/compose.json` — the last §4 row
   pointing at a superseded top-level layout record. That citation is now
   corrected to the current `reports/LATEST` artefact. The area figure
   itself does not change, and that is verified rather than assumed: a diff
   of the two `compose.json` files differs only in a new `dbu_um: 0.001`
   field and in the routing block's `cell_name` (`ROUTE` →
   `SAR_ADC_TOP_ROUTE`, PR #227's collision fix) — every `bbox_um` and
   `offset_um` value, including the top-level `gen_compose_0` bounding box
   §4 quotes, is identical between them. PR #227's rename therefore moved
   no geometry, and the ≈ 0.108 mm² readout stood on the then-current record
   (before #401 moved the composed box to ≈ 0.112 mm²; see §4's Area row).
   No met/unmet verdict in §4 changes. #103 is unaffected: re-verified live
   this pass, it remains open and `loom:blocked` for the
   klayout-tools-release reason above.

   **Citation-freshness correction (2026-09-08, second pass — three more
   superseded sub-block records)**: the correction immediately above fixed
   §4's Area row; auditing every other `layout/*/reports/LATEST` pointer in
   this repo against what this document actually cites turned up three more
   stale paths, each verified by diffing the superseded record against the
   current one directly rather than assumed from the record IDs alone:

   - `layout/cdac-array/`: `reports/LATEST` is `20260906-020815-38cdbd3`,
     minted by issue #165's own fix (PR #170 — the `VDD` n-well tap and 18
     `SELp`/`SELn` poly landing pads this section already describes above).
     §3 and §4 (the "Sampling cap" row) still cited the pre-#165 record,
     `reports/20260905-220338-9fb9b04/` (the #148 fix's own record, described
     earlier in this same paragraph). Diffing the two `record.md` files (and
     the underlying `extract.json`/`lvs.json`) shows the extraction/LVS
     verdicts, the drawn unit-cap value (8.6473 fF), every device/net count,
     and the common-centroid table are identical — only the drawn GDS
     geometry and the header provenance stamp differ, confirming #165's own
     "every switch transistor's `L`/`W`/`AS`/`AD`/`PS`/`PD` is byte-identical"
     claim from the layout-evidence side too. Both citations now point to
     `reports/20260906-020815-38cdbd3/`.
   - `layout/sampling-frontend/`: `reports/LATEST` was, at the time of this
     2026-09-08 audit, `20260906-230125-0904419`, minted by issue #208's
     refactor (PR #210,
     deduping the hand-transcribed PFET device table across the sub-block's
     own generator scripts). This section and §3 above still cited the
     pre-refactor record, `reports/20260905-204934-f012255/`. Diffing the two
     `record.md` files: identical except the header provenance stamp — the
     refactor changed no device count, DRC/LVS verdict, or pin count. Both
     citations were re-pointed to `reports/20260906-230125-0904419/` then,
     and have since been re-pointed again onto the current `reports/LATEST`
     — see the 2026-09-16 citation-freshness correction at the end of this
     item.
   - `layout/sar-sequencer/`: §4's Power row cited
     `reports/20260825-124031-1a2f7c1/`, which predates issue #102's own LVS
     fix (PR #141, "reach clean LVS for the SAR sequencer layout") and still
     reports an **LVS mismatch** (devices layout=760/reference=760/matched=0;
     nets layout=539/reference=395/matched=0) — a citation that actively
     contradicted this same document's own "#102 — done, DRC-clean and
     LVS-clean" statements elsewhere in this section and in §3. The current
     `reports/LATEST`, `20260905-191258-4c6c655` (#141's own record), reports
     an **LVS match** (devices 760/760/760; nets 395/395/395) and a
     marginally different non-gating power estimate (0.0154 mW vs. the
     stale record's 0.0155 mW, from the same PR's routing/utilization
     re-run, not a design change: utilization 52.9% vs. 51.5%, wirelength
     1260 µm vs. 1288 µm, fmax 713.6 MHz vs. 696.1 MHz). §4's Power row now
     cites this record and the updated 0.0154 mW figure.

   None of these three corrections changes any met/unmet verdict in §4 — the
   Sampling-cap and (implicitly, via §3's narrative) sampling-frontend
   evidence were already graded on a verdict whose substance is unchanged,
   and the Power row's own verdict is, and remains, BLOCKED/UNMEASURED (the
   cited figure is a non-gating data point, not a spec-row pass). Recorded
   here, not silently fixed, per this document's own citation-freshness
   convention established by the Area-row correction immediately above.
   **That last clause is a dated statement, superseded 2026-09-17**: the
   Power row is now graded `UNMEASURED as a spec-row figure` and reports
   9-corner informational whole-ADC power evidence from
   `sim/full-conversion-transient/` (see the row itself, and §4's
   "Reproducing this table" note on check 11, which found the omission). What
   is unchanged is the subject of the correction above: this `layout/`
   estimate stays a non-gating sub-block data point, not spec-row evidence.

   **Update this pass (2026-09-15, post-issue-#236 re-verification, no new
   layout-record citations needed here):** issue #236's sampling-frontend
   circuit fix (§4/§7 Item 2) invalidated `layout/sampling-frontend/`'s own
   LVS reference netlist and, downstream of it, `layout/sar-adc-top/`'s
   composition. Both were re-verified by issues #245/#248 (PRs #249/#250,
   merged 2026-09-08): `layout/sampling-frontend/` is re-confirmed
   DRC-clean/LVS-clean against the current schematic, and
   `layout/sar-adc-top/`'s re-run composition is DRC clean with an LVS
   device-match verdict numerically identical to the pre-#245 baseline
   (869/869/794 devices, 444/446/412 nets, the same mismatch categories) —
   confirming the `combine_devices`-scoping blocker this item already
   describes is unaffected by the sampling-frontend change, not a new or
   different defect. Full citations and the VCM-budget-specific finding are
   in §4's sample-rate row and §7 Item 6, respectively, rather than
   duplicated here. #103 itself, and the acceptance-criterion-3 blocker
   this item exists to track, are unchanged: still `loom:blocked`, still
   waiting on the same `klayout-tools` release described above.

   **Citation freshness, corrected 2026-09-15.** §3 and §4's **Area** row
   were still citing `20260907-110058-a546200` as `reports/LATEST`, one
   record behind: `layout/sar-adc-top/reports/LATEST` read
   `20260908-072857-80df05e` from 2026-09-08 (the re-run this item's own
   2026-09-08 update above already cites in prose) until PR #275 moved it
   again later on 2026-09-15 (see the update below). Both are re-pointed,
   with the equivalence verified artefact-by-artefact — `compose.json`
   byte-identical (`cmp`), `drc.json` `violations: []` in both, `lvs.json`
   aggregate verdict fields identical (`status: "mismatch"`,
   `mismatch_count: 98`, `error_count: 97`, same four `category_counts`);
   full comparison in §3. **No verdict in §4 moves as a result.**
   **Residual, deliberately deferred (2026-09-15) — now resolved (this
   pass).** §4's two sign-off-bar rows (post-layout PVT, DRC/LVS-clean GDS)
   carried the same one-record-old citation at the time the paragraph above
   was written, deferred because an independent, concurrently-open increment
   on this issue (PR #273) was editing those two exact rows for a different
   reason (the `klayout-tools` v0.5.0 release), and re-pointing them there
   would have collided with it rather than composed. PR #273 has since
   merged, and its edits left the record ID untouched exactly as predicted —
   both rows were re-pointed onto what was then `reports/LATEST`
   (`20260908-072857-80df05e`; superseded again later the same day, see the
   update below), with the same artefact-by-artefact
   equivalence check as the Area row above (`compose.json` identical,
   `drc.json` clean in both, `lvs.json` aggregate fields identical). **No
   verdict in §4 moves as a result of this citation move** — #103's own
   status (back in the ready queue, `loom:issue`, no `loom:blocked`, no new
   `layout/sar-adc-top/` record showing a v0.5.0-built device match yet) is
   unchanged.

   **Update this pass (2026-09-15, later): the v0.5.0-built device-match
   result named above as still outstanding has since been produced, in
   #103's own PR #275 — merged 2026-09-15T22:00:46Z.** The build did not
   reach a clean match. Re-running against the officially-pinned
   `klayout-tools==0.5.0` (retiring the `SAR_ADC_TOP_KLT` env override this
   item's own history above needed to reach klayout-tools#1515 pre-release)
   kept DRC clean and connectivity independently verified, but `klt lvs`'s
   device match regressed from the 98 mismatches this item's prior citations
   carried to 124 — after PR #275 first found and fixed an unrelated, real
   defect (a stale hand-transcribed `sampling_frontend` pin table in
   `build_layout.py`, 0.92 µm off the pins the current committed GDS
   actually exposes, contributing 4 of an initial 128). The residual 124 is
   root-caused, per PR #275's own investigation, to two upstream gaps
   distinct from anything named earlier in this item, both filed generically
   this pass per this repo's friction protocol and both still open:
   [klayout-tools#1876](https://github.com/2AMLogic/klayout-tools/issues/1876)
   (klayout-tools#1558/#1564's "write bare `C` cards for unbound capacitors"
   fix — itself a correct, independently-motivated simulatability
   improvement — drops the capacitor device class's own name from the
   extracted SPICE text, so this flow's pre-extracted-netlist `klt lvs`
   shape can no longer resolve capacitor devices to their reference-side
   counterpart by class name; confirmed by diffing the same GDS's extracted
   `C` cards, pre-#1558 build vs. 0.5.0, byte-for-byte) and
   [klayout-tools#1878](https://github.com/2AMLogic/klayout-tools/issues/1878)
   (`options.combine_devices_per_circuit`, klayout-tools#1556's own fix for
   the pin-composition-era blocker this item names above, turns out to be a
   no-op for the layout side of any `klt gen-compose`d netlist: `klt
   extract` has no hierarchical extraction mode — klayout-tools#1085 remains
   open — so its layout-side output is always one flat circuit with no
   per-macro subcircuit boundary left for a per-circuit flag to scope).
   Trying `combine_devices_per_circuit` directly, per PR #275, produced 1154
   mismatches — substantially worse than the existing whole-request
   `combine_devices: true` compromise the flow keeps using instead. #103's
   acceptance criterion for LVS-clean therefore remains explicitly unmet in
   PR #275's own body (left unchecked, not glossed over), and this item's
   blocker chain is now two upstream issues deep rather than one. PR #275
   having merged, its
   [`layout/sar-adc-top/reports/20260915-213439-bf2256f/record.md`](../../layout/sar-adc-top/reports/20260915-213439-bf2256f/record.md)
   build **is** part of this repository's own committed evidence tree and
   `layout/sar-adc-top/reports/LATEST` now resolves to it, so §4's two
   sign-off-bar rows are re-pointed onto that record here — the same
   freshness convention §4's Area row and the §3 paragraph above already
   follow, and the same `reports/LATEST`-tracking move the two rows'
   2026-09-15 re-point (above) made onto the then-current record. **Neither
   row's verdict moves**: post-layout PVT stays UNMET (no extraction-based
   re-sim has been run at any corner) and DRC/LVS-clean stays UNMET/BLOCKED
   (the device match is 124 mismatches, worse than the 98 the superseded
   citation carried) — the citation now names the record that actually
   produced the numbers each row quotes. PR #275's blast-radius re-runs also
   moved three sub-block pointers — `layout/trivial-cell/reports/LATEST` to
   `20260915-120637-1e90b14`, `layout/comparator/reports/LATEST` to
   `20260915-120705-1e90b14`, and `layout/sampling-frontend/reports/LATEST`
   to `20260915-120718-1e90b14` — with **no verdict moved**: all three are
   DRC-clean (`violations: []`) and `klt lvs` `status: "match"` at the same
   counts this item's per-block audit above already reports (sampling
   frontend 24/24 devices, 17/17 nets, 12/12 pins; comparator 11/11, 10/10,
   7/7; trivial cell 4/4, 13/13, 1/1), verified by reading those records'
   own `drc.json`/`lvs.json` rather than inferred from the bump's intent. That
   audit list (and §3) still names the pre-bump record ID for
   `layout/sampling-frontend/`; since its verdict and every count are
   identical, re-pointing it is left to the next pass that touches those
   citations rather than folded into this one. **(Discharged 2026-09-16 —
   see the citation-freshness correction at the end of this item.)**

   **Update this pass (2026-09-16): the 124-mismatch regression named above
   is now neutralised, and a fourth LVS shape has been measured but not
   adopted.** Two further `Part of #103` increments landed after the
   2026-09-15-later update above, neither closing #103: PR #287 (merged
   2026-09-15T23:27:08Z) found klayout-tools#1876's capacitor-device-class
   loss is recoverable locally — `klt extract` still states every device's
   class in its own per-instance provenance comment, so a new
   `layout/sar-adc-top/bin/restore-cap-device-class.py` restores it onto the
   `C` card before the LVS request — and, re-running the identical composed
   GDS through the restored flow, reproduces the pre-0.5.0 baseline exactly:
   98 mismatches, 97 errors, `device.unmatched: 75`/`net.merged: 12`/
   `net.split: 10`/`topology.flattened: 1`, 412/446/444 nets matched, 794/869
   devices matched, 19/19/19 pins
   ([`layout/sar-adc-top/reports/20260915-222624-10afb15/record.md`](../../layout/sar-adc-top/reports/20260915-222624-10afb15/record.md)).
   klayout-tools#1876 is therefore neutralised for this flow's purposes;
   klayout-tools#1878 (the `combine_devices_per_circuit` no-op, unrelated to
   capacitor class names) remains the sole active blocker. PR #290 (merged
   2026-09-16T00:02:07Z) then *measured, without adopting*, a fourth LVS
   shape: `klt extract --abstract-cells` black-boxing the three sub-blocks
   whose `combine_devices` need conflicts with the other two (the same
   klayout-tools#1878 root cause), matched against a hollowed reference of
   equal shape (header + `.ENDS` only for the three abstracted subckts, no
   devices, mirroring the layout side's own opaque boundary), narrows the
   comparison to **6 mismatches** (`device.unmatched: 3`, `net.merged: 2`,
   `topology: 1`; nets 59 layout/61 reference/128 matched, devices
   35/35/32, pins 19/19/92, per the record's own addendum) — but all 6
   trace to a new, distinct upstream defect:
   `--abstract-cells` silently drops `cdac_array`'s label-less 4th port,
   corrupting unrelated net names in the process. Filed generically as
   [klayout-tools#1911](https://github.com/2AMLogic/klayout-tools/issues/1911)
   per this repo's friction protocol, and **not adopted for signoff** pending
   independent confirmation the corruption is cosmetic — `run-flow.sh` is
   unchanged and the flow's own recorded, audited attempt stays the
   98-mismatch/412-matched-net compare above. Both increments' artefacts are
   folded into one record,
   [`layout/sar-adc-top/reports/20260915-234004-76f48b9/record.md`](../../layout/sar-adc-top/reports/20260915-234004-76f48b9/record.md)
   (superseded 2026-09-18 by issue #326's minimum-area re-composition,
   [`layout/sar-adc-top/reports/20260918-191315-935ce76/record.md`](../../layout/sar-adc-top/reports/20260918-191315-935ce76/record.md),
   and in turn 2026-09-19 by this issue's own `--abstract-cells`
   ablation-probe re-run,
   [`layout/sar-adc-top/reports/20260919-050355-fb11617/record.md`](../../layout/sar-adc-top/reports/20260919-050355-fb11617/record.md),
   and on 2026-09-23 by issue #103's `klayout-tools==0.6.0` pin-bump re-run,
   [`layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md`](../../layout/sar-adc-top/reports/20260923-131726-fa1e0af/record.md),
   and on 2026-09-24 by issue #355's digital supply-rail tie, then by #362's
   analog ground pad and #377's analog ground mesh,
   [`layout/sar-adc-top/reports/20260924-234053-66dca3c/record.md`](../../layout/sar-adc-top/reports/20260924-234053-66dca3c/record.md),
   and on 2026-09-26 by issue #440's DR-017 decoupling placement,
   [`layout/sar-adc-top/reports/20260926-081248-203cca3/record.md`](../../layout/sar-adc-top/reports/20260926-081248-203cca3/record.md),
   and later the same day by issue #465's 2×2 via arrays at the four
   decoupling ties,
   [`layout/sar-adc-top/reports/20260926-184816-e1176e3/record.md`](../../layout/sar-adc-top/reports/20260926-184816-e1176e3/record.md),
   and on 2026-10-01 by issue #401's re-composition of the top level against
   the current schematic,
   [`layout/sar-adc-top/reports/20261001-022205-455b772/record.md`](../../layout/sar-adc-top/reports/20261001-022205-455b772/record.md),
   and later the same day by issue #501's re-composition against DR-019's
   resized `cdac_array`/`halflsb_offset`,
   [`layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md`](../../layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md)
   (which moves no DRC/LVS field at all — the mismatch list is identical
   entry-for-entry), and on 2026-10-03 by issue #103's re-measurement of that
   composition on an unreleased `klt` build (PR #534),
   [`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `sar_adc_top.gds` is byte-identical to that record's, its `record.md` differs from that record's only in the record-stamp and repo-commit lines, and its `compose.json` `bbox_um` is unchanged), superseding [`layout/sar-adc-top/reports/20261027-193335-4433671f/record.md`](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`: issue #738's 2026-10-27 met2-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `record.md` differs from that record's only in the repo-commit line and the DR-009 dummy-load wire areas (`COMP_OUT` 258.271 → 258.286 µm², `OUTN_NC` 241.379 → 241.394 µm², imbalance 6.5% in both), and its `compose.json` `bbox_um` is unchanged; this pass did not investigate what moves the wire areas), superseding [`layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md`](../../layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins, the same four mismatch categories and the same composed `bbox_um` as the record it supersedes; the one difference in the LVS summary is that the `device.geometry_not_compared` warning is absent, 68 → 67. The record it supersedes and the one before it carry the unreleased `klt 0.6.0+g65b1b4d9b6e6` build string and this one carries `0.6.0`, and the pad geometry also changed, so two things differ and the absence is not attributed to either; issue #733 did not investigate it), superseding [`layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md`](../../layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md),
   formerly `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts and composed `bbox_um` are identical to [`layout/sar-adc-top/reports/20261003-041400-571f036/record.md`](../../layout/sar-adc-top/reports/20261003-041400-571f036/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) (DRC still clean, now with the `*.ongrid.1`
   rules; the same 66 LVS errors entry for entry, plus one new
   `device.geometry_not_compared` warning, 67 → 68 mismatches) — every hop through 2026-09-23 at a
   field-identical DRC/LVS verdict, and the 2026-09-24 hops the first to move
   it (`20260924-190817-f3622fc`: 21/21/21 pins, 88 mismatches, 803/869
   devices matched; DRC still clean; then #362's ground pad took the pin
   triple to 21/22/22), for a reason that is not about this blocker: the two
   digital rails became one net each with their own top-level pins. The
   2026-09-26 hops moved it again, for a reason that is also not about this
   blocker: #440's two placed decoupling capacitors take both sides to 871
   devices, 804 matched, and the compare to 89 mismatches in the same four
   categories, and #465's via arrays at those same ties then moved **nothing**
   — same 871/871/804, same 89 in the same four categories, DRC still clean.
   The 2026-10-01 hop moved it most, and for a reason that is finally *adjacent*
   to this blocker without being it: #401's re-composition takes both sides to
   **1095** devices with **1046** matched and the compare to **67** mismatches in
   the same four categories, because the composed glue and its generated
   reference are now derived from the same, current schematic — so this
   blocker's own measurement is at last being taken over the right netlist,
   while the blocker itself is untouched;
   `compose.json`'s top-level `bbox_um` was byte-identical to
   `20260915-213439-bf2256f`'s, moved by 0.05 µm in `x0` only at the #326
   re-composition, and is byte-identical again across the 2026-09-19 re-run
   — see §4's Area row). **#103 itself is `loom:blocked` again as of this pass**, per its
   own 2026-09-16 dependency re-check, now specifically on
   klayout-tools#1878 (with #1911 as a further, not-yet-actionable open
   item; both confirmed still **OPEN** upstream as of this check, `gh issue
   view 1876/1878/1911 --repo 2AMLogic/klayout-tools`). §4's two sign-off-bar
   rows are re-pointed onto this record; **no verdict in §4 moves as a
   result** — DRC/LVS-clean GDS stays UNMET/BLOCKED (67 mismatches on the
   current record, `20261203-015327-2ebfc40f`, same on `20261027-193335-4433671f` and `20261027-183429-b96026c2`, 68 on `20261003-041400-571f036` and `20261021-104926-ddc1d72`, 67 on the two 2026-10-01 records, 89 on the two 2026-09-26
   records, 88 on each of the three 2026-09-24 records, 98 on every
   record from `20260915-234004-76f48b9` through
   2026-09-23 —
   better than the 124 this item once cited, but still not clean) and post-layout PVT stays UNMET (still no extraction-based re-sim
   at any corner, regardless of which LVS shape is used).

   **Update (2026-09-16, later): klayout-tools#1876 and #1878 have both
   closed — one with a real fix, one confirming a dead end — and #103's
   own dependency re-check has already caught up to this.** Re-verified
   live: `klayout-tools#1876` closed 2026-09-16T03:44:54Z
   (`stateReason: COMPLETED`) via
   [klayout-tools#1921](https://github.com/2AMLogic/klayout-tools/pull/1921)
   ("fix: recover capacitor device class across bare-C-card SPICE round
   trip", merged, commit `c5438290`) — a genuine `lvs.py` behavior fix, not
   a docs edit. `klayout-tools#1878` closed 2026-09-16T03:43:13Z
   (`stateReason: COMPLETED`) via
   [klayout-tools#1924](https://github.com/2AMLogic/klayout-tools/pull/1924)
   ("docs(lvs): sharpen `combine_devices_per_circuit` no-op caveat for `klt
   extract` composed netlists") — **documentation-only**; its own body
   states no `src/klayout_tools/lvs.py` behavior changed, and the Curator
   pass that scoped #1878 before Champion approval separately confirmed no
   open klayout-tools issue tracks giving `klt extract` a real
   hierarchical/per-macro subcircuit output mode (the capability
   `combine_devices_per_circuit` would actually need). So #1878's closure
   fixes a documentation gap while the *capability* gap this item's
   blocker chain depends on stays open, now untracked by any single open
   klayout-tools issue. Neither fix is reachable from a published release:
   `klayout-tools`'s latest tag is still `v0.5.0` (`6bf56109`), and `gh api
   repos/2AMLogic/klayout-tools/compare/v0.5.0...c5438290` reports
   `ahead_by: 48, behind_by: 0` — `c5438290` postdates the tag by 48
   commits. `klayout-tools#1911` remains **OPEN**, independently
   reconfirmed. **#103 itself is still `loom:blocked`**: its own
   2026-09-16T03:53:30Z dependency re-check (the issue's most recent
   comment as of this pass) reaches the same conclusion and restates the
   block as "a merged-but-unreleased fix for the capacitor-identity gap
   [#1876], plus a still-open gap on the alternate `--abstract-cells` path
   [#1911]" — this repo's own established practice (set by #103's PR #275)
   is to wait for an official release rather than pin to an unreleased
   commit. **No §4 verdict moves**: DRC/LVS-clean GDS stays UNMET/BLOCKED
   and post-layout PVT stays UNMET, unchanged from the paragraph above —
   this update corrects only the "both still open" tracking-issue-status
   claim that paragraph made about klayout-tools#1876/#1878, which is now
   stale.

   **Update (2026-09-16, yet later): klayout-tools#1911 has now closed too,
   via a genuine code fix, independently re-verified live.** `gh issue view
   1911 --repo 2AMLogic/klayout-tools` reports `state: CLOSED`,
   `closedAt: 2026-09-16T09:50:34Z`, closed by
   [klayout-tools#1934](https://github.com/2AMLogic/klayout-tools/pull/1934)
   ("fix(extract): stop `--abstract-cells` from corrupting unrelated net
   names"), merged 2026-09-16T09:50:33Z, commit `ad3f8363`. The fix captures
   each abstracted cell's pre-erasure `nwell`/`substrate_isolation` cover and
   unions it back into the classification-only side before
   `_erase_abstracted_cell_geometry()` runs, so `tap - nwell` (and the
   derived-tap/isolation-island variants) classify as a flat extraction
   would — the same net-corruption defect class #1911 reported for
   `cdac_array`'s label-less 4th port — and ships a regression test
   reproducing the exact cross-net merge. This is the third and last of the
   three upstream gaps this item has tracked (#1876, #1878, #1911) to close.
   **None of the three fixes is reachable from a published release**:
   `klayout-tools`'s latest tag is still `v0.5.0` (unchanged since the prior
   update in this item), and `gh api
   repos/2AMLogic/klayout-tools/compare/v0.5.0...ad3f8363` reports
   `ahead_by: 61, behind_by: 0`. **#103 itself has not yet caught up to this
   closure**: its own most recent dependency re-check (2026-09-16T03:53:31Z)
   predates #1911's 09:50:34Z closure by about six hours and still cites
   #1911 as an open, not-yet-actionable gap; #103 remains `loom:blocked` as
   of this check. **No §4 verdict moves**: DRC/LVS-clean GDS stays
   UNMET/BLOCKED and post-layout PVT stays UNMET — what changes is only that
   the row's blocker is now a release gate (three merged, unreleased fixes)
   rather than any single open upstream issue. This makes the
   `klayout-tools#1911 remains open` claim two paragraphs above stale as of
   this pass, by about six hours.

   **Update (2026-09-16, later still): #103 has now caught up, and its
   blocker is a bare release gate with no open upstream issue behind it.**
   The paragraph immediately above flagged — correctly at the time — that
   #103 "has not yet caught up to this closure," its most recent dependency
   re-check (2026-09-16T03:53:30Z) predating klayout-tools#1911's
   09:50:34Z closure by about six hours. That claim is now itself stale:
   #103 has since posted two further dependency re-checks,
   **2026-09-16T11:42:31Z** (marker
   `103-blocked-pending-klt-release-gt-v0.5.0-incorporating-ad3f8363`) and
   **2026-09-16T12:26:38Z** (marker
   `103-blocked-pending-klt-release-gt-0.5.0-and-gt-ad3f836`), both of which
   record #1911's closure via klayout-tools#1934 (`ad3f8363`) and restate
   the block as, in the first one's words, "a single release gate now — no
   individual open upstream issue remains." The stale claim is superseded
   here rather than edited away, so the dated trail stays readable.

   Every load-bearing fact in that catch-up was re-verified live this pass
   against the forge and PyPI directly, not taken from #103's comment text:

   - All three tracked upstream gaps are **CLOSED**: klayout-tools#1876
     (`closedAt: 2026-09-16T03:44:54Z`), #1878 (`03:43:13Z`), #1911
     (`09:50:34Z`).
   - The release gate holds on all three surfaces, each checked separately
     so that "still `v0.5.0`" does not rest on one endpoint's quirk:
     `gh api repos/2AMLogic/klayout-tools/tags` tops out at **`v0.5.0`**
     (`6bf56109`); `gh api .../releases` tops out at the same **`v0.5.0`**,
     published 2026-09-15T02:19:49Z with `draft: false` and
     `prerelease: false` (read explicitly — so this is a real published
     release, not a draft or pre-release being miscounted in either
     direction); and PyPI's `klayout-tools` latest is **`0.5.0`**, exactly
     what `layout/requirements.txt` already pins. `gh api
     .../compare/v0.5.0...ad3f8363` reports `status: ahead`,
     `ahead_by: 61`, `behind_by: 0`.
   - **The gate is currently untracked upstream**: no *open*
     `2AMLogic/klayout-tools` issue asks for a release past `v0.5.0`
     (searched this pass). The tool's tracker does have closed precedent for
     exactly this friction shape — klayout-tools#342, #953, #1020 and #1249
     were each filed when a release-pinned consumer needed behavior that was
     merged but untagged — so the absence is a tracking gap, not evidence
     that the gate is not real. Filing (or not) is #103's call under the
     friction protocol, not this compilation's.
   - #103 itself is still **OPEN** and still carries `loom:blocked`, and no
     open PR in this repo references it (`closedByPullRequestsReferences`
     returns only the merged #227 and #275, per #103's own re-check).

   **No §4 verdict moves and no new layout or simulation work is claimed
   this pass**: the "DRC/LVS-clean GDS, full ADC" row stays **PARTIAL —
   DRC MET, PIN DECLARATION MET, LVS DEVICE MATCH UNMET/BLOCKED** at 98
   mismatches on the current `reports/LATEST`
   (`20260915-234004-76f48b9`), and "Post-layout PVT simulation, full ADC"
   stays **UNMET** — still no extraction-based re-simulation of the
   assembled top level at any corner, under any of the four LVS shapes
   measured so far. The brief's sign-off bar (acceptance criterion 3) is
   therefore still not met; what changed is only the blocker's tracking
   status.

   **Citation-freshness correction (2026-09-16, third pass — the deferred
   `layout/sampling-frontend/` re-point, plus this item's own stale
   heading).** Two residuals, both internal to this document; **no §4 verdict
   moves and no new layout or simulation work is claimed**:

   - **The deferred re-point is discharged.** The 2026-09-15 update above
     explicitly left `layout/sampling-frontend/`'s citation on the pre-bump
     `20260906-230125-0904419` "to the next pass that touches those
     citations." That pass is this one: §3 and this item's own #99 paragraph
     now cite
     [`layout/sampling-frontend/reports/20260915-120718-1e90b14/record.md`](../../layout/sampling-frontend/reports/20260915-120718-1e90b14/record.md),
     which is what `layout/sampling-frontend/reports/LATEST` actually
     resolves to (read from the pointer file this pass, not assumed).
     Verified by diffing the two records directly rather than trusting the
     earlier "identical counts" summary: the graded verdicts are indeed
     unchanged — DRC clean (`violation_count=0`), `klt lvs` **match** at
     24/24 devices, 17/17 nets, 12/12 pins, and all three negative controls
     (body-tie, device-parameter, capacitor top-plate) still correctly report
     `mismatch`. Three things *do* differ and are recorded here rather than
     glossed: the `klt` stamp (0.4.0 → 0.5.0) and DRC-deck hash, the MiM-cap
     geometry growth already described earlier in this item (the block's own
     compose bbox `y1` 58.05 → 58.97 µm, the same +0.92 µm), and the
     capacitor top-plate negative control's mismatch *count* (9 → 4, category
     mix changed). The last of these is a negative control, so only its
     `mismatch` outcome is load-bearing — it still holds — but the count is
     not identical, which the earlier summary's "at the same counts" wording
     did not distinguish. A superseded record ID remains valid for the
     v0.4.0-era claims it was minted for; `20260915-121529-1e90b14` is *not*
     used here, being a concurrent v0.4.0 run (PR #277) that `reports/LATEST`
     correctly does not point at despite its later wall-clock name.
   - **This item's own heading and lede were stale by ten days.** They read
     "Top-level layout does not exist" / "No assembled, DRC/LVS-clean GDS for
     `sar_adc_top` exists in this repo" — true when first written, false
     since PR #174 (2026-09-06) committed a composed, `klt drc`-clean,
     connectivity-verified `sar_adc_top.gds`, as this item's own update trail
     and §4's Area row have said since. §3 carried the same stale bolded lede
     ("No top-level assembled ADC layout (GDS) exists yet") immediately above
     its own "Top-level assembly has since landed" update. Both are corrected
     to state the *current* gap. This is a presentation fix, not a status
     change: the brief's two sign-off-bar rows in §4 are **UNMET** before and
     after, because what is missing was never the GDS itself but the `klt
     lvs` device-level match (98 mismatches, klayout-tools#1878's capability
     gap) and any post-layout PVT re-simulation (never run, at any corner).
     Correcting a stale heading *upward* is not relaxing a spec row — no
     target was loosened and no unmet row was re-graded.

   **Update (2026-09-16, later still — the release gate is unchanged in kind
   but has grown in content; three further LVS/extract fixes now sit behind
   it, one of them in this item's own module).** The update above recorded
   the gate at `ahead_by: 61` (`v0.5.0`…`ad3f8363`). Re-checked live this
   pass, on all three surfaces separately, as before: `gh api
   repos/2AMLogic/klayout-tools/tags` still tops out at **`v0.5.0`**; `gh api
   .../releases/latest` still returns **`v0.5.0`**, published
   2026-09-15T02:19:49Z; and PyPI's `klayout-tools` latest is still
   **`0.5.0`** (its full release list is `0.1.0`–`0.5.0`, newest uploaded
   2026-09-15T02:19:59Z), exactly what `layout/requirements.txt` pins. **No
   release has happened** — but `gh api .../compare/v0.5.0...main` now
   reports `status: ahead`, **`ahead_by: 79`**, `behind_by: 0`, head
   `208203d6` (2026-09-16T19:28:24Z), so eighteen further commits have landed
   upstream since `ad3f8363`. Three of them touch the LVS/extract surface
   this item's blocker lives on, and each is recorded here with what it does
   **and does not** mean for this design, checked against this repo's own
   artefacts rather than inferred from the commit messages:

   - **[klayout-tools#1944](https://github.com/2AMLogic/klayout-tools/pull/1944)**
     (commit `08dc79e3`, merged 2026-09-16T17:50:33Z, closes
     klayout-tools#1942) — "recognise round-tripped custom device classes as
     devices, not abstract circuits". This is the one that lands in *this
     item's own module*: its file list includes
     `src/klayout_tools/netlist_capacitor_recovery.py`, the module
     klayout-tools#1876's fix (`c5438290`) introduced — i.e. the upstream
     behaviour whose release would retire this repo's local
     `layout/sar-adc-top/bin/restore-cap-device-class.py` workaround. **It
     does not subsume that workaround, and is not claimed to**: its shape is
     a device class with *no native SPICE element letter* round-tripping
     through an `X … PARAMS:` subcircuit-call card (sg13g2's MoM caps,
     klayout-tools#1466). This design's capacitors are not that shape —
     counted directly in the current `reports/LATEST` artefacts this pass,
     `sar_adc_top.extract.spice` carries **1028 bare `C` cards and zero
     `X … PARAMS:` cards**, which is precisely the #1876 bare-`C` shape the
     local script annotates (it appends the extractor's own
     `sky130_fd_pr__model__cap_mim` class token, verified present on the
     restored `…extract.lvs.spice` cards and matching the reference side's).
   - **[klayout-tools#1943](https://github.com/2AMLogic/klayout-tools/pull/1943)**
     (commit `e6fbd17a`, merged 2026-09-16T18:25:21Z, closes
     klayout-tools#1928) — adds `options.compare_parameters` to scope
     device-class parameter compares. Recorded as *present in the gate*, not
     as a fix for anything here: this assembly's 98 mismatches are
     `device.unmatched: 75`, `net.merged: 12`, `net.split: 10`,
     `topology.flattened: 1` (read from the current record's `lvs.json` this
     pass), none of which is a parameter finding. Whether the new option
     bears on the `combine_devices`-scoping gap is #103's to measure, not
     this compilation's to assert.
   - **[klayout-tools#1947](https://github.com/2AMLogic/klayout-tools/pull/1947)**
     (commit `208203d6`, merged 2026-09-16T19:28:24Z, closes
     klayout-tools#1927) — carries a drawn resistor's L/W onto its written
     `R` card, so that reading a pre-extracted `layout.netlist` back through
     `klt lvs` stops producing false `device.property` findings. That is
     exactly this flow's LVS shape, so it is worth stating explicitly that it
     **does not apply to this design**: grepped this pass, all eight netlist
     artefacts in `reports/20260915-234004-76f48b9/` — the four from the
     recorded compare (layout-side extracted, unfiltered, class-restored, and
     the hierarchical reference) plus the four from the abstract-cells
     experiment — contain **zero `R` cards**, and the record carries no
     `device.property` category.

   **No §4 verdict moves, and no new layout or simulation work is claimed
   this pass**: "DRC/LVS-clean GDS, full ADC" stays **PARTIAL — DRC MET, PIN
   DECLARATION MET, LVS DEVICE MATCH UNMET/BLOCKED** at 98 mismatches on
   `20260915-234004-76f48b9`, `reports/LATEST` at the time of this
   2026-09-16 update (since superseded three more times — see the
   2026-09-24 update below for the current pointer), and "Post-layout PVT
   simulation, full ADC" stays **UNMET**. #103 is still **OPEN** and still
   `loom:blocked` (re-read this pass). The blocker remains what the update
   above established — a bare release gate, with no open upstream issue
   behind it (re-searched this pass: zero open `2AMLogic/klayout-tools`
   issues request a release past `v0.5.0`) — and this repo's practice of
   grading against what is *released*, not what is merged, is unchanged.
   What this update adds is only that the gate's contents have grown,
   including in the module the local capacitor-class workaround stands in
   for.

   **Update (2026-09-24): the release gate cleared, the LVS mismatch did
   not, two newly-diagnosed upstream gaps now sit behind the
   `--abstract-cells` path, and #103 itself has been escalated to a human
   operator rather than re-blocked automatically.** `klayout-tools` `v0.6.0`
   published on PyPI 2026-09-22T18:52:45Z, and `gh api
   repos/2AMLogic/klayout-tools/compare/v0.6.0...3cc085c` confirms `3cc085c`
   (the fix this item's prior updates were waiting on, klayout-tools#2142)
   is an ancestor of the tag (`ahead_by: 0, behind_by: 107`) — the bare
   release gate the 2026-09-16 update above named has cleared. #103's own
   PR #352 (`Part of #103`, merged) bumped `layout/requirements.txt`'s pin
   from `0.5.0` to `0.6.0` and re-ran the whole flow on it:

   - The trivial-cell proof still passes all six verdicts on `klt` 0.6.0
     (`layout/trivial-cell/reports/20260923-131710-fa1e0af/`).
   - `sar-adc-top`'s whole-request `klt lvs` is **field-identical to the
     0.5.0 result**: 98 mismatches, 869/869/794 devices, 444/446/412 nets,
     19/19/19 pins, the same four categories
     (`device.unmatched: 75`, `net.merged: 12`, `net.split: 10`,
     `topology.flattened: 1` — read directly from this pass's own
     `lvs.json`). `klt drc` stays clean, 0 violations. So the release did
     not move this row's verdict either way.
   - The `--abstract-cells` collapse this item's earlier updates measured
     but never adopted for signoff **persists on 0.6.0**, and this pass
     locates why klayout-tools#2142's fix (a real bug — macro pins
     collapsing onto a parent power strap) does not touch it: abstraction
     erases a MiM capacitor's top plate but keeps the via that lands on it,
     shorting every unit cap in a black-boxed sub-block's top plate to its
     bottom plate — filed generically as
     [klayout-tools#2396](https://github.com/2AMLogic/klayout-tools/issues/2396).
     Behind that (on the modified GDS this diagnosis produced, not a
     signoff artefact), abstraction also erases a macro's well tap,
     isolating `cdac_array`'s `VDD` body pin from the parent net — filed
     generically as
     [klayout-tools#2398](https://github.com/2AMLogic/klayout-tools/issues/2398).
     Both are open as of this pass. A third finding,
     [klayout-tools#2397](https://github.com/2AMLogic/klayout-tools/issues/2397),
     is not itself a blocker but confirms
     `layout/sar-adc-top/bin/restore-cap-device-class.py` (the
     klayout-tools#1876 local workaround, §7 Item 1 above) stays load-bearing
     on 0.6.0: the upstream #1921 fix keys off a case-sensitive `.SUBCKT`
     name while `klt` upper-cases it, so it recovers 0 of this design's 1028
     capacitors. None of the three is adopted for signoff — `run-flow.sh`'s
     audited whole-request compare stays the recorded attempt, now minted at
     [`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md) (the current `reports/LATEST`: issue #1162's 2026-12-03 re-run of the flow on the pinned `klt 0.6.0` after the #1161 stage-helper refactor; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `sar_adc_top.gds` is byte-identical to that record's, its `record.md` differs from that record's only in the record-stamp and repo-commit lines, and its `compose.json` `bbox_um` is unchanged), superseding [`layout/sar-adc-top/reports/20261027-193335-4433671f/record.md`](../../layout/sar-adc-top/reports/20261027-193335-4433671f/record.md) (the previous `reports/LATEST`: issue #738's 2026-10-27 met2-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins and the same four mismatch categories as the record it supersedes; its `record.md` differs from that record's only in the repo-commit line and the DR-009 dummy-load wire areas (`COMP_OUT` 258.271 → 258.286 µm², `OUTN_NC` 241.379 → 241.394 µm², imbalance 6.5% in both), and its `compose.json` `bbox_um` is unchanged; this pass did not investigate what moves the wire areas), superseding [`layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md`](../../layout/sar-adc-top/reports/20261027-183429-b96026c2/record.md) (the previous `reports/LATEST`: issue #733's 2026-10-27 via1-pad-widening re-run at the released `klt 0.6.0`; DRC clean at 0 violations, LVS `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046 devices, 554/555/519 nets and 21/22/22 pins, the same four mismatch categories and the same composed `bbox_um` as the record it supersedes; the one difference in the LVS summary is that the `device.geometry_not_compared` warning is absent, 68 → 67. The record it supersedes and the one before it carry the unreleased `klt 0.6.0+g65b1b4d9b6e6` build string and this one carries `0.6.0`, and the pad geometry also changed, so two things differ and the absence is not attributed to either; issue #733 did not investigate it), superseding [`layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md`](../../layout/sar-adc-top/reports/20261021-104926-ddc1d72/record.md),
     formerly `reports/LATEST` (issue #708's 2026-10-21 re-run under `open_pdks` `f6eeac7`: its DRC/LVS verdict fields and counts and composed `bbox_um` are identical to [`layout/sar-adc-top/reports/20261003-041400-571f036/record.md`](../../layout/sar-adc-top/reports/20261003-041400-571f036/record.md), the previous `reports/LATEST`, which it supersedes; only the PDK-commit, PDK-root and repo-commit lines and the recorded paths and hashes differ, and the rest of this sentence describes that earlier record) (issue #103's 2026-10-03 re-measurement on an
     unreleased `klt` build, whose 66 errors are entry for entry those of the
     record it supersedes plus one new warning, superseding
     `20261001-211249-1ca34e6`, issue #501's re-composition against DR-019's
     resized `cdac_array`/`halflsb_offset`, whose compare is field-identical to
     the one below, superseding
     [`20261001-022205-455b772/record.md`](../../layout/sar-adc-top/reports/20261001-022205-455b772/record.md),
     issue #401's re-composition against the current schematic, which
     superseded `20260926-184816-e1176e3`, issue
     #465's 2×2 via arrays at the four decoupling ties, which superseded
     `20260926-081248-203cca3`, issue
     #440's DR-017 decoupling placement, which superseded
     `20260924-234053-66dca3c`, issue #377's analog
     ground mesh, which superseded `20260924-214710-b323061`,
     which superseded `20260923-131726-fa1e0af`, which superseded
     `20260919-050355-fb11617`, this item's prior citations).
     Its verdict is **67** mismatches, not the 98 this item's earlier passes
     recorded: issue #355's digital supply-rail tie (DR-010) took the pins
     from 19/19/19 to 21/21/21 and matched nine more devices (98 → 88),
     issue #440's DR-017 decoupling placement then added one more
     `device.unmatched` entry (88 → 89) for the analog pair, whose `GND`
     return terminal sits on the reference side of an already-tracked
     `net.merged` entry and therefore cannot correspond — the DR-012
     substrate merge reaching a device, not a new mismatch category — and
     issue #401's re-composition then took it to **67** on both sides' growth
     to **1095** devices (**1046** matched), the first hop at which the compare
     is between two independently derived netlists rather than two readings of
     one superseded instance list. Issue
     #465's 2×2 via arrays at those same four decoupling ties then moved no
     count at all: still 89, same four categories, same 871/871/804 devices,
     DRC still clean. None of
     the three findings above is affected — the `--abstract-cells` collapse
     and the capacitor-class workaround are unchanged, and the residual
     mismatch is the same klayout-tools#1878 category mix.

   **No §4 verdict moves**: "DRC/LVS-clean GDS, full ADC" stays **PARTIAL —
   DRC MET, PIN DECLARATION MET, LVS DEVICE MATCH UNMET/BLOCKED** and
   "Post-layout PVT simulation, full ADC" stays **UNMET**. **#103's own
   label state no longer reduces to a simple OPEN/`loom:blocked` read,
   though**: a same-day Curator dependency re-check (2026-09-23T20:02:54Z)
   removed `loom:blocked`, but it addressed only the already-resolved
   `3cc085c`/`v0.6.0`-release blocker — a different blocker from
   klayout-tools#2396/#2398, which the same-day Builder re-measurement above
   had already found open. A Champion evaluation (2026-09-23T22:21:05Z)
   caught the contradiction and returned NEEDS REVISION; a second,
   unrevised cycle (2026-09-24T06:38:35Z) escalated to a human operator,
   citing both the unresolved klayout-tools#2396/#2398 gap and this issue's
   own repeated label churn — independently tracked as issue #342
   ("`blocked<->issue` re-check flip-flops on #103"). As of this pass, #103
   carries `loom:operator-only` and `loom:operator-decision` rather than
   `loom:blocked` or `loom:issue`: a human decision, not an automatable
   dependency check. This document (issue #121) is itself gated on #103 for
   acceptance criterion 3 and, per #121's own established convention, does
   not attempt #103's layout-assembly work — this update records the state
   change and the now-current citation rather than acting on it.

   **Update this pass (2026-09-24, later): both klayout-tools#2396 and
   #2398 have since closed, each via a real code fix, but neither fix is in
   a published release yet.** Re-checked live (`gh issue view 2396 2398
   --repo 2AMLogic/klayout-tools`): #2396 closed 2026-09-24T06:04:21Z via
   [klayout-tools#2433](https://github.com/2AMLogic/klayout-tools/pull/2433)
   ("fix(extract): capture the capacitor top-plate-via exclusion before
   `--abstract-cells` erasure", merged, commit `a34fd79`); #2398 closed
   2026-09-24T08:09:47Z via
   [klayout-tools#2434](https://github.com/2AMLogic/klayout-tools/pull/2434)
   ("fix(extract): restore an abstracted macro's own well tie for body
   pins", merged, commit `c01c50c`). Both commits postdate the currently
   published `klayout-tools==0.6.0` (PyPI and the `v0.6.0` tag, both dated
   2026-09-22T18:52:45Z / T18:52:48Z): `gh api
   repos/2AMLogic/klayout-tools/compare/v0.6.0...a34fd79` reports
   `ahead_by: 51, behind_by: 0`, and the same compare against `c01c50c`
   reports `ahead_by: 54, behind_by: 0` — each fix is downstream of the
   tag, not an ancestor of it, so `v0.6.0` (the pin
   `layout/requirements.txt` already carries) does not contain either.
   No newer distribution has appeared since: PyPI still gives `0.6.0` as
   the latest `klayout-tools` (`curl -s
   https://pypi.org/pypi/klayout-tools/json` → `info.version: 0.6.0`,
   with `releases` topping out at the same), and `gh api
   repos/2AMLogic/klayout-tools/tags` still tops out at the `v0.6.0` tag.
   (GitHub's Releases feature is *not* the check to use here: `gh api
   repos/2AMLogic/klayout-tools/releases` / `gh release list --repo
   2AMLogic/klayout-tools` show `v0.5.0` still marked `Latest`, because
   no Release object was ever cut for `v0.6.0` — the tag and the PyPI
   package are what "published" means for the pin this row grades
   against.)
   Per this item's own established practice (set by #103's PR #275,
   restated at every prior upstream-closure update above), the row stays
   graded against what is *released*, not what is merged — so **no §4
   verdict moves**: "DRC/LVS-clean GDS, full ADC" stays PARTIAL — DRC MET,
   LVS DEVICE MATCH UNMET/BLOCKED (88 mismatches on the record current at this
   pass, `20260924-234053-66dca3c`, 89 on the 2026-09-26 records after #440's
   decoupling placement, and 67 mismatches on the current record,
   `20261203-015327-2ebfc40f` — the whole-request compare
   that is this flow's actual signoff attempt at either count), unaffected either way since
   the never-adopted `--abstract-cells` shape is not what grades this row.
   What changes is only the blocker's own bookkeeping: both upstream issues
   are now closed-with-fix-pending-release rather than open, consistent
   with the pattern this item has tracked for every prior upstream gap
   (#1515, #1556/#1560, #1876/#1878/#1911, #2142) — a future pass should
   re-check for a `klayout-tools` release past `v0.6.0` before re-running
   the `--abstract-cells` probe. #103's own state is unchanged by this
   check: still `loom:operator-only`/`loom:operator-decision`, a human
   decision this document does not act on.

   **Update this pass (2026-09-25): the third of PR #352's three findings,
   klayout-tools#2397, closed too — and it closed first, before either of the
   two the paragraph above records.** That paragraph's summary sentence reads
   "both upstream issues are now closed-with-fix-pending-release rather than
   open", which enumerates #2396 and #2398 only, so a reader tracking which of
   the three findings is still open would infer #2397 is. It is not.
   Re-checked live this pass (`gh api
   repos/2AMLogic/klayout-tools/issues/2397`): #2397 closed
   **2026-09-24T02:11:27Z** (`state_reason: completed`) via
   [klayout-tools#2425](https://github.com/2AMLogic/klayout-tools/pull/2425)
   ("fix(lvs): case-fold circuit/device names in capacitor recovery map key",
   merged 2026-09-24T02:11:26Z, commit `2808823`) — about four hours before
   #2396 and six before #2398, and so already closed when the
   2026-09-24T06:38:35Z Champion escalation named that trio's two blockers as
   the live gap. Like both of those, it is **not in a published release**: `gh
   api repos/2AMLogic/klayout-tools/compare/v0.6.0...2808823` reports
   `ahead_by: 43, behind_by: 0` — downstream of the `v0.6.0` tag, not an
   ancestor of it — and PyPI still gives `0.6.0` as the latest
   `klayout-tools` while `gh api repos/2AMLogic/klayout-tools/tags` still
   tops out at that same tag, which is exactly what `layout/requirements.txt`
   pins. So the release gate the paragraph above leaves open is now one gate
   over three commits (`2808823`, `a34fd79`, `c01c50c`), not two.

   **Why this third closure gets its own line rather than a footnote to the
   other two.** #2396 and #2398 sit behind the `--abstract-cells` shape this
   flow has measured but never adopted for signoff, so their release changes
   nothing this document grades until someone re-runs that probe. #2397 sits
   on the **adopted** path: it is the finding that explains why
   klayout-tools#1876's own upstream fix (#1921's reader-side capacitor-class
   recovery) recovers 0 of this design's 1028 capacitors, and the 2026-09-16
   update above had already named that upstream behaviour as the one "whose
   release would retire this repo's local
   `layout/sar-adc-top/bin/restore-cap-device-class.py` workaround" while
   correctly ruling out klayout-tools#1944 as the commit that would do it.
   `2808823` is the commit that would. Until it ships, the workaround stays
   load-bearing — and on the pinned `klayout-tools==0.6.0` that is a property
   of this tree rather than an expectation, read this pass out of the current
   record's own
   [`layout/sar-adc-top/reports/20260926-081248-203cca3/capclass.json`](../../layout/sar-adc-top/reports/20260926-081248-203cca3/capclass.json):
   `c_cards: 1032`, `restored: 1032`, all to
   `sky130_fd_pr__model__cap_mim`, and `noop: false` (1028 → **1032** because
   issue #440 placed DR-017's four decoupling unit cells; the workaround's own
   reach is unchanged — still every `C` card the extractor emits). That last field is the
   one #2397's filing predicted could never read `true` off a reader-side fix,
   so its value here is the direct in-repo evidence that the local script —
   not the pinned tool — is still what resolves this compare's capacitor class
   at all.

   **No §4 verdict moves, and nothing about #103's own state changes.**
   "DRC/LVS-clean GDS, full ADC" stays **PARTIAL — DRC MET, PIN DECLARATION
   MET, LVS DEVICE MATCH UNMET/BLOCKED** at 67 mismatches on the current
   record, `20261203-015327-2ebfc40f` (same on `20261027-193335-4433671f` and
   `20261027-183429-b96026c2`; 68 on the two records that carry the extra warning; 89 on `20260926-081248-203cca3`, the record this update reads the
   capacitor-class field out of) — and "Post-layout PVT simulation, full ADC" stays **UNMET**; per
   this item's established practice the rows stay graded against what is
   *released*, and nothing has been. #103 was re-read live this pass and
   still carries `loom:operator-only` + `loom:operator-decision` — still a
   human ruling, not a queue position and not a self-clearing release wait,
   which is the distinction a reader skimming this item's long
   "waiting-on-a-release" trail is most likely to lose. What this update adds
   is only the third line of the same bookkeeping, and the correction that
   the trio's remaining gate is a single release rather than a partly-open
   upstream investigation.

   **The composed top level still implements issue #56's superseded glue
   (found 2026-09-25, this pass; a layout gap, newly stated here rather than
   newly created).** §3's machine-checked census is what surfaced it. Two
   artefacts of this flow were built 1:1 from the pre-DR-008 top level and
   say so in their own headers, and neither was revisited when DR-008 landed
   (2026-09-11, issue #263 / PR #266):
   `layout/seln-inverters/netlist/seln_inverters.v` ("hand-derived 1:1 from
   `design/sar_adc_top.sch`'s own `xinv_seln0..xinv_seln8` instances"), and
   `layout/sar-adc-top/bin/generate-lvs-reference.py`, whose wrapper states
   it is "mirrored 1:1 from `design/sar_adc_top.spice`'s own
   `xfe`/`xcdac`/`xcmp`/`xseq`/`xinv_seln<i>` instantiation lines" and wires
   each of that instance's `SELp<i>` pins straight to `DOUT<i>`. Neither
   `xinv_seln<i>` nor a `SELp<i> = DOUT<i>` connection exists in
   `design/sar_adc_top.spice` any more. Concretely, the composed
   `sar_adc_top.gds` contains **none** of the 33 `sky130_fd_sc_hd` and 8
   `sky130_fd_pr` instances §3's census reads out of the current schematic —
   DR-008's eighteen `and2_1`, the nine `xor2_1` readout recode, the
   `xinv_dout9n` complement, and DR-009's whole half-LSB offset network are
   absent from it.

   **Partly addressed 2026-09-25 (#387's first increment).** The
   standard-cell half of the missing glue now has drawn geometry:
   [`layout/top-glue/`](../../layout/top-glue/README.md) lays out all 33
   `sky130_fd_sc_hd` instances across the 6 cell types §3's census names, and
   its own record
   ([`layout/top-glue/reports/LATEST`](../../layout/top-glue/reports/)) is
   `klt drc`-CLEAN with a `klt lvs` **match** at 234/234 devices, 134/134 nets
   and 48/48 pins. More importantly for this document's purpose, that flow
   carries the check whose absence let the drift persist:
   `layout/top-glue/bin/check-schematic-parity.py` re-derives the expected
   instance list from `design/sar_adc_top.spice` itself and fails the flow (and
   CI, via `npm run check:glue-parity`) on any instance, pin or net that
   differs — including the polarity swap that is invisible to a
   generated-reference `klt lvs` compare. **Two pieces of the gap remain and
   nothing in this paragraph closes them:** DR-009's 8 `sky130_fd_pr`
   primitives still have no drawn geometry anywhere under `layout/`, and
   `layout/sar-adc-top/` has **not** been re-composed — it still places
   `seln_inverters` and still generates its LVS reference from the same
   superseded wiring. So the "what that does and does not mean" paragraph below
   stands unchanged, as does every §4 verdict.

   **What that does and does not mean.** It is *not* a new cause of the 88
   `klt lvs` mismatches above: the reference and the layout were generated
   from the same superseded wiring, so they agree with each other, and the
   compare cannot see the divergence at all. That is precisely the problem —
   **a clean device-level match on this flow, once klayout-tools#1878 is
   fixed, would not establish that the composed GDS implements the schematic
   this repo now builds.** So the gap is not visible in any number this
   document quotes, and it widens rather than narrows criterion 3: the
   assembly needs the current glue laid out and the reference re-derived from
   `design/sar_adc_top.spice` before an LVS verdict on it means anything. **No
   §4 verdict moves** — "DRC/LVS-clean GDS, full ADC" is already PARTIAL (DRC
   MET, LVS device match UNMET/BLOCKED) and post-layout PVT re-simulation is
   already UNMET, so this adds a reason to an existing shortfall rather than
   changing a grade; nothing is relaxed. One consequence worth stating
   plainly for a reader of §4's Area row: the **0.108 mm²** composed extent it
   quotes is the extent of an assembly that omits this glue, so it is a floor
   on the real top-level area, not an estimate of it.

   Filed as **#387** against the top-level assembly (#103's scope, not this
   document's — this document compiles evidence rather than drawing
   layout), since fixing it means re-laying out the top-level glue bank and
   re-deriving the LVS reference, neither of which a documentation pass can
   do. `layout/seln-inverters/README.md` and `layout/sar-adc-top/README.md`
   carried the same stale description and were left for that issue to correct in
   the same pass that corrects the geometry, rather than edited here into
   agreement with a layout that does not yet exist.

   **#387 is now decomposed into three pieces, none of which has landed in
   this tree (re-checked live against the forge and against `layout/`,
   2026-09-25).** The gap itself is unchanged; what changed is that it has
   named owners instead of one open issue, which is worth recording here
   because a later pass will otherwise re-derive the same split. #387 stays
   open (`loom:blocked`) and keeps the whole gap. Its **first increment** — a
   dedicated place-and-route flow for the standard-cell half of §3's census — is
   open for review as **PR #402** and is **not merged**: no such flow exists
   under [`layout/`](../../layout/) at this document's own HEAD, so there is
   no in-repo record of it to cite — the citation gate's own path check
   refuses one — and nothing in §3 or §4 cites one. That increment's own diff,
   unmerged as it is, already carries two of #387's promised corrections ahead
   of #401 landing: `layout/seln-inverters/README.md` now carries a
   SUPERSEDED banner and `layout/sar-adc-top/README.md` a banner stating its
   composed GDS and LVS reference both implement pre-DR-008 glue, and the same
   fix lands in `signoff/block-manifest.json`'s item-4 partition-boundary
   prose, which had named `seln_inverters` as the layout cell for glue it does
   not contain — none of that is true of this tree until #402 merges.
   **#400** (open)
   carves out the other, non-standard-cell half — DR-009's `sky130_fd_pr`
   primitives, which a `klt place-and-route` flow structurally cannot draw
   (no MiM capacitor, no hand-sized analog switch, and the wrong floorplan
   home: those devices hang off the comparator's own `TOP_P`/`TOP_N` nodes).
   **#401** (open, and dependent on #400) is the composition itself:
   re-placing `layout/sar-adc-top/` against the current schematic and
   re-deriving its LVS reference from `design/sar_adc_top.spice` instead of
   from the superseded instance list — the piece that actually makes this
   flow's two compare sides independent, and therefore the piece criterion 3
   waits on. **Nothing a number in this document depends on moves**: the
   composed extent §4's Area row quotes is still the extent of an assembly
   that omits this glue (a floor, not an estimate), the LVS mismatch count is
   the same category mix over the same nets, and both §4 sign-off-bar rows
   keep the verdicts they already carry. As with #103 itself, this document
   records the state rather than acting on it — laying out a glue bank is not
   something a documentation pass does.

   **Update (2026-10-01): all three pieces of #387 have landed, and the gap this
   item has tracked since 2026-09-25 is closed.** The paragraph above is now
   history, and so is the caveat it put on §4's Area row. In order:

   - **#387's first increment** landed as **PR #402** (merged 2026-09-30):
     [`layout/top-glue/`](../../layout/top-glue/README.md) lays out all 33
     `sky130_fd_sc_hd` instances of §3's census, DRC-clean with a `klt lvs`
     **match** at 234/234 devices, 134/134 nets and 48/48 pins, gated
     instance-for-instance against `design/sar_adc_top.spice` by its own
     `bin/check-schematic-parity.py` (`npm run check:glue-parity`).
   - **#387's second** landed as **PR #497** (merged 2026-09-30, closing #495 —
     the corrected refiling of #400, which Champion had closed on its draft's own
     inaccurate citations rather than on the work being unnecessary):
     [`layout/halflsb-offset/`](../../layout/halflsb-offset/README.md) draws
     DR-009's 8 `sky130_fd_pr` primitives, DRC-clean, `klt lvs` **match** at
     8/8 devices, 12/12 nets and 12/12 pins, gated terminal-for-terminal by its
     own `bin/check-schematic-parity.py` (`npm run check:halflsb-parity`) with
     both LVS negative controls correctly reporting mismatch.
   - **#387's third and last** is **#401**, this update's own occasion:
     `layout/sar-adc-top/` is re-composed. `bin/build_layout.py` places
     `top_glue` and `halflsb_offset` instead of `seln_inverters`, routing 36
     nets through the digital channel where the old composition routed 19 —
     including the eighteen `SELp<i>`/`SELn<i>` drivers DR-008 derives, `DOUT9`
     and `PH_B9` (both previously dead ends), `CLKN`, `OUTN_NC`, and
     DR-009's `HALF_LSB_EN`/`ENN` plus its `BOT_OFF_*`→`TOP_*` analog pair.
     `bin/generate-lvs-reference.py`'s wrapper is **derived from
     `design/sar_adc_top.spice` on every run**, not a string literal. The
     record is
     [`layout/sar-adc-top/reports/20261001-022205-455b772/record.md`](../../layout/sar-adc-top/reports/20261001-022205-455b772/record.md).

   **What that does and does not change, stated as precisely as the paragraph
   it supersedes stated the gap.** It does change three things this item said
   were waiting:

   1. **§4's Area row is no longer a floor.** Its readout moves for the first
      time since PR #174 in more than one coordinate — 280.450 × 385.500 µm ≈
      0.108 mm² becomes **290.500 × 386.200 µm ≈ 0.112 mm²** — and the increase
      *is* the omitted glue plus its routing. The caveat ("the extent of an
      assembly that omits this glue, so it is a floor, not an estimate") is
      discharged, not restated.
   2. **The two sides of `klt lvs` are now independent.** That was the whole of
      #387's load-bearing point. The mismatch count falls 89 → **67** in the
      same four categories while both sides grow 871 → **1095** devices
      (**1046** matched), which is the arithmetic of a compare that got bigger
      and better rather than one that was re-scored.
   3. **The drift class is now gated, not merely fixed.** A one-off correction
      would decay exactly as the 2026-09-11 one did.
      [`layout/sar-adc-top/bin/check-composition-parity.py`](../../layout/sar-adc-top/bin/check-composition-parity.py)
      asserts, headless, in `npm run check:ci` and as a hard gate before
      `run-flow.sh` mints any record, that the placed block set, the net on every
      one of their pins, this assembly's own top-level port set and the
      composition the LVS reference emits are all re-derived from the netlist —
      with a negative control (`--self-test`, a moved `SELp0` binding, i.e.
      #387's own drift shape) that must be caught or the gate fails.

   It does **not** change the one thing it was never scoped to: **criterion 3
   is still UNMET/BLOCKED on klayout-tools#1878**, and §4's two sign-off-bar
   rows keep the verdicts they carry. The two were always independent — this
   item said so when it filed the gap — and the honest summary is that #401
   makes criterion 3's eventual pass *mean* something, not that it delivers it.
   Post-layout PVT simulation of the assembled top level also stays **UNMET**;
   what moved there is that the netlist such a re-sim would extract now carries
   the glue, so the run would for the first time exercise the schematic this
   repo builds.

   **Update this pass (2026-09-25): #103's tracking state re-verified live,
   and this item is now the only place in the document that states it.**
   `gh api repos/2AMLogic/sky130-sar-adc/issues/103` returns `state: open`
   with `loom:operator-only`, `loom:operator-decision`, `loom:curated` and
   `tier:goal-advancing`, last touched 2026-09-24T06:38:37Z — unchanged from
   the 2026-09-24 escalation above, and confirming that no automated
   re-check has flipped it since. That re-verification is why this pass
   found a drift worth fixing outside this item: **§3 still read "#103 …
   still open and `loom:blocked`" and §4's two sign-off-bar rows still read
   "#103 is back in the ready queue" as their newest word on the issue** —
   two independent copies of a live forge fact, both left behind while this
   item's dated trail moved on. Both are corrected in place (no verdict
   moves in either row; the correction is to the *kind* of blocker reported,
   from a queue position to a human ruling), and the recurrence is closed
   structurally rather than by care: **check 27** of the [citation
   gate](check_proposal_citations.py) now fails CI on any `loom:` label
   stated outside this section, so a second copy cannot be started again.
   The gate cannot read the forge — nothing offline can — so what it
   enforces is that there is exactly one copy to keep current, in the
   section whose whole job is to narrate tracking state paragraph by
   paragraph and date.

   **Update this pass (2026-09-25, later): #387's three-way split has lost
   one of its three named owners, and not because that third of the work was
   done.** #400 — the carve-out for DR-009's `sky130_fd_pr` primitives, which
   a `klt place-and-route` flow structurally cannot draw — was **closed
   `not_planned`** at 2026-09-25T08:32:09Z (`gh api
   repos/2AMLogic/sky130-sar-adc/issues/400` → `state: closed`,
   `state_reason: not_planned`, read this pass). The closure grades that
   proposal draft's own citations, not the gap it describes: the draft
   presented the first increment as landed and pointed a Builder at
   `layout/top-glue/bin/check-schematic-parity.py` as an existing precedent
   to copy when it was not yet landed, and the closing comment re-verified
   against `origin/main` that it was not there at the time — true of
   `origin/main` still, though PR #402's own diff has since added the path.
   That comment says the rest in terms —
   the underlying gap, the eight undrawn primitives in
   [`design/sar_adc_top.spice`](../../design/sar_adc_top.spice), is "still
   real and still worth tracking", and a revised draft would be promotable.
   So the carve-out is now **unowned**, falling back to #387, which keeps the
   whole gap and stays open (`loom:blocked`). What a later pass must not read
   into this closure is that a third of the gap closed with it.

   The other two owners, both re-read live this pass. **#401** — the
   composition, and the piece acceptance criterion 3 actually waits on — is
   still open and still `loom:blocked`. Its checklist declares **two**
   blockers, and the closure moved only one of them: the first — PR #402, the
   first increment, must merge — is still an open blocker and still clears
   the ordinary way, by that PR landing; the second, the half-LSB-offset
   carve-out, was tracked by #400 alone, and #400 closing `not_planned` left
   it with no open issue to clear at all. So the accurate statement is not
   that #401 has no open blocker left — it has one, and it is clearable —
   but that it has **no route by which it self-clears**: even after #402
   merges, a fresh proposal for the carve-out has to be filed and land
   first. **PR #402**, the first increment, is still open and still unmerged
   (`merged_at: null`), and its label state has moved again since the last
   pass recorded it here — this paragraph's own prior word (cleared back to
   `loom:review-requested` at 2026-09-25T09:30:02Z) is exactly the kind of
   live-state sentence that rots the moment written, which is why it is
   corrected in place rather than left to compound. Re-checked live this
   pass (`gh api repos/2AMLogic/sky130-sar-adc/issues/402/events`,
   2026-09-25T15:53Z): a second merge-conflict rejection and Doctor fix
   cycle (07:27Z-11:30Z) reached Judge approval and `loom:pr` at 11:49:56Z,
   then Champion's critical-file hold added `loom:operator` at 12:22:45Z —
   `.github/workflows/ci.yml`'s diff is comment-only (documenting the new
   `check:glue-parity` step, no job/step logic touched), but the
   version-only carve-out this repo's Champion config exempts is scoped to
   six named version-bearing files and does not extend to workflow files,
   so the hold is a hard fail on the path alone and stands until a human
   runs `./.loom/scripts/merge-pr.sh 402`. Champion's own automated
   re-check additionally flagged, at 15:00:40Z, that `main` has since moved
   underneath the held PR (`mergeStateStatus: DIRTY` against merge base
   `0d5a4ff5`, 3 shared files, classified "possible structural overlap" —
   a rebase read, not necessarily a conflict) without itself acting on it —
   a read that has since hardened into an actual conflict (see the
   2026-09-26 update at the end of this item).
   None of this changed what #401 waited on: PR #402 still had to merge, by a
   human, and this document only reported that state rather than acting on it,
   the same restraint it already states for #103.

   **Both of those absences have since ended** (2026-09-30). PR #402 was merged
   by a human at 12:48Z, landing `layout/top-glue/`; `layout/halflsb-offset/`
   followed as issue #495 (refiled from the closed #400), which draws DR-009's
   eight-primitive half-LSB offset network and reaches `klt drc` CLEAN and `klt
   lvs` `match` against a reference derived from `design/sar_adc_top.spice`.
   Both paths are now ordinary citations that check 2 resolves, which is why the
   "not in this tree" marker each carried is gone — check 29 (below) is what
   forced this paragraph to be restated rather than rotting.
   §3 and §4 still cite no record from either flow, and that part has **not**
   changed: what is still missing is #401, the re-composition of
   `layout/sar-adc-top/` that has to place both blocks and re-derive the
   top-level LVS reference in one pass. Until that runs, the composed extent
   §4's Area row quotes remains the extent of an assembly that omits both.

   **Nothing a number in this document depends on moves**, for the same
   reason the split itself moved none when it was recorded: the composed
   extent §4's Area row quotes is still the extent of an assembly that omits
   this glue (a floor on the real top-level area, not an estimate), the LVS
   mismatch count is the same category mix over the same nets, and both §4
   sign-off-bar rows keep the verdicts they already carry — and that is still
   true now that both blocks have landed, because #401's re-composition is
   what would move them and it has not run. What changed at the pass that
   recorded the split is that the two then-absent paths above were **named
   rather than gestured at, and their absence machine-checked** — a check that
   has since fired, which is what forced the restatement above. Until that
   pass they could not be named: the citation gate's own path check (check 2) fails on any backticked
   path into this repo's trees that does not resolve, so the only sayable form
   was the vague "no such flow exists under [`layout/`](../../layout/)" the
   paragraph above uses — and a vague absence claim is exactly the kind that
   rots unnoticed, because on the day PR #402 merges and the path appears,
   nothing here can tell. **Check 29** of the [citation
   gate](check_proposal_citations.py) inverts check 2 for a path marked "not
   in this tree": it fails CI if that path ever *does* exist. This paragraph
   therefore cannot outlive the state it describes — the same structural
   shape check 27 applied to the label copies above, applied to the absences.

   **Update this pass (2026-09-25, later still): a fourth requirement now
   lands on the composed top level, and it is the first tracked one whose
   arrival moves this document's *numbers* rather than only the reasons
   behind its verdicts.** #440 was filed at 2026-09-25T18:06:01Z (open,
   `loom:blocked` + `loom:triage` as read live that pass — its tracking state
   has since moved, see the 2026-09-26 update below) to place two
   per-domain decoupling capacitors in `layout/sar-adc-top/`'s composition —
   one across the analog `VDD`/`GND` pair, one across the digital
   `VPWR`/`VGND` pair — and to re-run `klt drc`, `klt lvs` and `klt erc`
   against the result. It is not a defect report against the assembly: the
   capacitors are a schematic-level sizing decision (#431, then open and
   `loom:building`) that deliberately left placement to a separate pass, and
   #440 is that pass. **Nothing in this document moved then, and the reason was
   checkable offline rather than taken from either issue's text** — the design
   those capacitors belong to had not landed. At this document's HEAD as of
   that pass (the next paragraph records the landing that ended this),
   `git grep -i cdecap origin/main -- design/ spec/` returned nothing,
   `git ls-tree -r origin/main --name-only -- spec/decision-records/` carried
   no on-die-decoupling record, and #431 had no open PR. So
   `design/sar_adc_top.spice` then declared exactly the devices the composed
   GDS draws, `layout/sar-adc-top/reports/LATEST` is still
   `20260924-234053-66dca3c`, §4's machine-checked sign-off-bar readout is
   still that record's own numbers, both §4 sign-off-bar rows keep the
   verdicts they already carry, and criterion 3 waits on exactly what it
   waited on before.

   What *is* new is that this item's numbers **are now stale by two devices,
   and the invalidating event has happened** rather than being merely tracked.
   #431 landed
   [DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)'s
   two MiM decoupling capacitors in `design/sar_adc_top.sch` /
   `design/sar_adc_top.spice`, taking that netlist from **869** to **871**
   device instances — so every record under `layout/sar-adc-top/reports/`,
   `reports/LATEST` = `20260924-234053-66dca3c` included, now describes a die
   that does not contain them, and so does §4's sign-off-bar readout of that
   record. **Nothing in §4 has been restated for it, on purpose**: those rows
   report what the cited records measured, and the records have not been
   re-run. #440 is where the re-run lives, and DR-017's own Consequences name
   the 869 → 871 delta so a future LVS device-count difference is traceable
   rather than rediscovered. **Check 9** of the [citation
   gate](check_proposal_citations.py) grades every device, net and pin count
   and every mismatch category in §4's readout against `reports/LATEST`'s own
   `lvs.json`, so the first re-run that mints a record with different counts
   fails CI here until this document is restated from it — the same
   structural shape as checks 27 and 29 above, applied to the counts.

   **The DR-number collision this item recorded is resolved** (2026-09-26,
   issue #431). Until this pass, #431's and #440's text both named an
   on-die-decoupling record at a `DR-016-…` filename that did not exist in
   `spec/decision-records/`, while `DR-016` was already taken by
   [DR-016](../../spec/decision-records/DR-016-kickback-headroom-neutral-mitigation-measurement.md),
   the unrelated kickback-mitigation record #434 closed on (§4's Kickback
   row) — so Item 4's "**DR-016** … is **proposed**" line said nothing about
   decoupling. #431 chose **DR-017** instead of adding a third duplicate number
   to a tree that already carries two `DR-004`s and two `DR-007`s (the hazard
   the paragraph after Item 4's readout describes). Item 4's readout now
   carries both records separately. `#440`'s *body* has since been restated
   against DR-017 (its remaining `DR-016` mentions are in dated curation notes
   recording the rename), but its *title* still reads "place DR-016's two
   per-domain decoupling caps" — read it as DR-017.

   **Update this pass (2026-09-26): #440 and #431 have swapped states, and
   the paragraphs above were corrected in place for it.** Re-read live this
   pass (`gh api repos/2AMLogic/sky130-sar-adc/issues/440/events` and
   `…/issues/431/events`): #440 lost `loom:blocked` and `loom:triage` at
   2026-09-26T05:49:50Z when its curator re-check found PR #449 merged (DR-017
   plus both `Cdecap_a`/`Cdecap_d` cards on
   [`design/sar_adc_top.spice`](../../design/sar_adc_top.spice)), was promoted
   to `loom:issue` at 06:11:36Z, and has carried `loom:building` since
   07:28:07Z (a second claim, after a first from 06:42:18Z was released at
   07:27:52Z) — open, with no PR yet, as of that pass (it has since closed;
   see the 2026-09-26 update at the end of this item). #431 went the other way: it moved from
   `loom:building` to `loom:blocked` at 07:24:23Z, with its own comment naming
   the reason — AC1 closed by PR #449, AC3 by PR #458 (DR-017's Amendment A,
   which Item 9 below carries), and AC2, the layout placement and
   DRC/LVS/ERC re-run, is the only work left and is #440's. So the dependency
   this item recorded has inverted: the *design* is landed and the *layout* is
   now the live work, rather than the reverse. **No §4 verdict or number
   moves**: `git ls-tree -r origin/main --name-only -- layout/sar-adc-top/reports/`
   mints no record after `20260924-234053-66dca3c`, which is still
   `reports/LATEST`, so §4's sign-off-bar readout still describes the
   869-device assembly without the two capacitors, exactly as the paragraph
   above says, and check 9 remains the tripwire for the re-run #440 owes.

   **Update this pass (2026-09-26): #103 was touched again since the last
   re-verification, by a comment, not a label change.** `gh api
   repos/2AMLogic/sky130-sar-adc/issues/103` now reports `updated_at:
   2026-09-26T00:13:21Z`, later than the `2026-09-24T06:38:37Z` the
   immediately preceding update (above) cited as the issue's most recent
   activity — so that update's own claim "no automated re-check has flipped
   it since" is what has gone stale, not the labels it described: re-read
   live this pass, #103 still carries exactly `loom:operator-only`,
   `loom:operator-decision`, `loom:curated` and `tier:goal-advancing`, and
   is still `state: open`. The new activity is a comment
   ("Operator-parked, premise possibly stale", posted 2026-09-26T00:13:19Z),
   not a label edit: it restates that `klayout-tools#2396` and `#2398`
   (this item's own 2026-09-24 update, above) are closed upstream, and
   flags — correctly — that closing the upstream issues is not the same as
   confirming the LVS device-match gap has actually cleared (67 mismatches on
   the current record, 66 of them errors; 88 when that comment was posted, before #440's
   2026-09-26 decoupling placement took both sides of the compare to 871
   devices), since no
   toolchain re-run against either fix has been performed; it asks for a
   Builder or operator to re-run `klt lvs` once a `klayout-tools` release
   ships them. That request is not yet actionable, for the same release-gate
   reason this item has tracked since 2026-09-16: re-verified live this pass,
   `klayout-tools`'s latest published tag/PyPI release is still `v0.6.0`
   (`gh api repos/2AMLogic/klayout-tools/tags` and the PyPI JSON API, both
   checked this pass), and none of the three fixes behind it are ancestors of
   that tag — `gh api repos/2AMLogic/klayout-tools/compare/v0.6.0...a34fd79`
   (`#2396`'s fix) reports `ahead_by: 51`, the same compare against `c01c50c`
   (`#2398`'s fix) reports `ahead_by: 54`, and against `2808823` (`#2397`'s
   fix) reports `ahead_by: 43` — unchanged from this item's 2026-09-24 and
   2026-09-25 updates above. **No §4 verdict moves, and #103's own state is
   unchanged**: still open, still `loom:operator-only`/`loom:operator-decision`
   — a human ruling this document records rather than acts on, per this
   issue's own established convention.

   **Update this pass (2026-09-26, issue #440): the two-device staleness this
   item recorded above is DISCHARGED — the composed layout now contains
   DR-017's decoupling pair, and §4 IS restated from the re-run.** The
   paragraph above ("this item's numbers are now stale by two devices … Nothing
   in §4 has been restated for it, on purpose … #440 is where the re-run
   lives") was correct when written and is superseded rather than wrong: #440
   ran it. Record `20260926-081248-203cca3` places `MF = 2` per domain as four
   `klt gen cap_array` unit cells, and the numbers move exactly as the two new
   devices require — both sides 869 → **871**, **804** matched, mismatches
   88 → **89** in the *same four categories* (the added entry is the DR-012
   substrate merge reaching a device, not a new class), DRC still clean at
   0 violations / 52 rules, and `klt erc` re-run `clean` at 0 findings on the
   new geometry (`erc-reports/20260926-081822-203cca3/`). §4's machine-checked sign-off-bar
   readout, its Area row and both sign-off-bar rows are restated from that
   record this pass, so check 9 passes on the new counts rather than blocking
   on them. **No §4 *verdict* moves**: "DRC/LVS-clean GDS, full ADC" is still
   **PARTIAL — DRC MET, PIN DECLARATION MET, LVS DEVICE MATCH UNMET/BLOCKED**,
   because the residual is the same klayout-tools#1878
   `combine_devices`-scoping gap, and #103's own operator-parked state is
   untouched by this. Two findings of the pass are worth recording here because
   they are about DR-017 rather than about #103: its Decision §3 area budget
   (8798.44 µm² of `capm`, 8.14 % of the die) is **confirmed placeable and cost
   no die area at all** — the composed `bbox_um` is field-identical, because
   both sites turned out to be already-free back-end field inside the existing
   extent — and the ties the placement needs add **13.837 Ω / 13.448 Ω of ESR
   per domain**, ~80 % of it single-cut vias, which is the first measured number
   against DR-017's own standing "routing parasitics are not modelled" open
   item. Both are recorded in `layout/sar-adc-top/README.md`'s "On-die
   decoupling (DR-017)" and in DR-017's own Open items.

   **Update this pass (2026-09-26, later) — erratum, no verdict moves: six
   passages of this item and §3 still stated the *previous* mismatch count as
   the current one.** The pass above restated §4's machine-checked readout and
   both sign-off-bar rows onto `20260926-081248-203cca3`, moving the count
   88 → 89 — but the same count is also restated in ordinary prose six times
   (five in this item, one in §3's own layout-record trail), where check 9
   cannot see it, and every one of the six still read 88 after that merge. All six are
   corrected here against the record's own
   [`lvs.json`](../../layout/sar-adc-top/reports/20260926-081248-203cca3/lvs.json):
   89 mismatches, 88 errors, devices 871/871/804, nets 443/444/411, pins
   21/22/22. Two *dated* figures are corrected with them, in the same
   direction: the "2026-09-24 hop" was three records rather than one, and the
   pin triple the last of them carries is 21/22/22 (issue #362's analog ground
   pad) rather than the 21/21/21 issue #355's first record of that day
   reported. **No §4 verdict moves** — neither sign-off-bar row turns on
   whether the device-match gap is 88 or 89; it is not zero either way, and the
   residual is the same klayout-tools#1878 category mix. **The recurrence is
   gated rather than re-read**: check 36 of
   [`docs/chipalooza/check_proposal_citations.py`](check_proposal_citations.py)
   now re-derives the three explicitly present-tense prose forms of this count
   from the composing flow's current `lvs.json` — the composing flow identified
   from the tree, not pinned — and leaves every dated form alone, for the
   reason §4's paragraph under the readout gives and
   [`docs/citation-gate.md`](../citation-gate.md) argues at length.

   **Update this pass (2026-09-26, re-verification) — three tracking-state
   moves, no verdict or number moves.** Re-read live this pass (`gh api
   repos/2AMLogic/sky130-sar-adc/issues/<N>` and `…/events`, for #103, #387,
   #401, #402, #431 and #440):
   (a) **#440 is closed** (`state: closed`, `state_reason: completed`,
   2026-09-26T10:21:48Z), by PR #466 merging at 10:21:47Z as `6fc02f0` —
   the pass the update above narrates, so the "open, with no PR yet" of
   this item's earlier 2026-09-26 update is corrected in place to a
   dated reading. One label oddity is recorded rather than acted on: one
   minute after closure (10:22:49Z) `loom:issue` was re-added to the
   closed issue, so a label-only query would still list #440 as ready work;
   its `state` is authoritative.
   (b) **#431 is closed too** (`state: closed`, `state_reason: completed`,
   2026-09-26T12:57:04Z). #431 had been `loom:blocked` since 07:24:23Z,
   and its 07:24:25Z comment named #440 as the only blocker. Once #440
   closed, a curator re-check at 12:57:03Z confirmed all three acceptance
   criteria had landed and closed the issue: AC1 by PR #449 (DR-017), AC2
   by PR #466 (placement plus the DRC/LVS/ERC re-run, via #440) and AC3 by
   PR #458 (DR-017's Amendment A, graded against the decoupled campaign
   record). Nothing in this document changes as a result, because §4
   already cites the re-run record directly.
   (c) **PR #402 has drifted from "possible structural overlap" into an
   actual conflict**: Champion's held-PR notice at 2026-09-25T19:35:05Z
   reports `mergeable` now `CONFLICTING`, and `gh api
   repos/2AMLogic/sky130-sar-adc/pulls/402` this pass returns `mergeable:
   false`, `mergeable_state: dirty`, `merged_at: null`, still carrying
   `loom:pr` + `loom:operator`. So it now needs a rebase *and* a human
   merge, not only the latter; #401 (open, `loom:blocked` — and, not
   noted by earlier passes, also `loom:triage` since 2026-09-25T05:01:25Z)
   still waits on it, per its curator's 06:47:43Z re-check
   (`DEPS=402:OPEN`, unchanged fingerprint). #387 is unchanged (open,
   `loom:blocked`, last touched 2026-09-25T11:29:20Z).
   **Unchanged, re-verified this pass**: #103 is still open with exactly
   `loom:operator-only`, `loom:operator-decision`, `loom:curated` and
   `tier:goal-advancing` and `updated_at: 2026-09-26T00:13:21Z` (no activity
   since the comment the update above records); `klayout-tools`'s latest
   tag and PyPI release are still `v0.6.0`, and the compares from `v0.6.0`
   to `a34fd79` / `c01c50c` / `2808823` still report `ahead_by` 51 / 54 / 43
   with `behind_by: 0` — none of the three fixes has shipped;
   `layout/sar-adc-top/reports/LATEST` is still `20260926-081248-203cca3`,
   the record §4 is restated from; and `rules-4.html` still returns HTTP
   404, so acceptance criterion 4's slot-budget re-check is still not
   triggered. **No §4 verdict moves**: both sign-off-bar rows keep the
   grades they carry, and criterion 3 still waits on #103's release-gated
   `klt lvs` re-run and on #401's composition.

   **Update this pass (2026-10-03): #103 is unparked, and the
   `--abstract-cells` compare reaches `match`, but only on an unreleased
   `klt`. No §4 verdict moves.** Three tracking-state moves, each re-read
   live this pass:

   - **#103 is out of the operator queue.** On 2026-10-02T23:59:17Z the
     operator removed `loom:operator-only` and `loom:operator-decision` and
     added `loom:issue` (`gh api repos/2AMLogic/sky130-sar-adc/issues/103/events`).
     The accompanying comment rules that no new judgment is needed. Both
     upstream blockers are closed. What remains is a Builder re-measurement
     on a `klt` build with those fixes, which may run through the
     `SAR_ADC_TOP_KLT` override that the operator approved on 2026-09-09.
     The "human ruling" wording in this item's 2026-09-24 to 2026-09-26
     updates was correct when written and is superseded here, not edited.
     The same correction was made in place in §3 and in §4's two sign-off-bar
     rows, which carried a copy of it. #103 is still `state: open` and was
     `loom:building` when re-read, its own work resumed under a new claim.
   - **#401 and #387 are closed**: #401 at 2026-10-01T03:05:35Z and #387 at
     2026-10-01T22:59:57Z. The "#401 … still waits on it" and "#387 is
     unchanged (open, `loom:blocked`)" readings in the 2026-09-26 update
     above are history. The 2026-10-01 update above already treats the
     re-composition as landed.
   - **PR #529 (`Part of #103`, merged 2026-10-03) re-ran the top level on
     `klt 0.6.0+g3c0a6c3991f0`.** That build is klayout-tools `main` at
     `3c0a6c3`, which contains #2396's fix (PR #2433) and #2398's fix
     (PR #2434). It ran through the restored `SAR_ADC_TOP_KLT` override;
     `layout/requirements.txt` still pins `klayout-tools==0.6.0`. Record
     [`layout/sar-adc-top/reports/20261003-000826-5b86886/record.md`](../../layout/sar-adc-top/reports/20261003-000826-5b86886/record.md),
     read directly this pass:
     - `drc.json` reports `clean`, 0 violations.
     - `abstract-cells.lvs-hollow.json` reports `status: match`,
       `error_count: 0`, with a single `device.geometry_not_compared`
       warning (devices 35/35/35, nets 61/61, pins 19/19 per
       [`layout/sar-adc-top/README.md`](../../layout/sar-adc-top/README.md)'s
       2026-10-03 update). This is the first time the black-boxed compare
       has reached `match` on an unmodified GDS. The watched-pin collapse
       that #2396 diagnosed is gone, and `cdac_array.VDD` now binds to the
       routed net, which #2398 diagnosed.
     - The whole-request flat compare (`lvs.json`) is still `mismatch`, at
       `error_count: 97` (75 `device.unmatched`, 12 `net.merged`, 10
       `net.split`). Those are the same 97 errors the 0.6.0 records of the
       same composition carry. The record's `mismatch_count: 99` exceeds the
       0.6.0-era 98 only by the new warning above. So klayout-tools#1878's
       flat-extraction limit still applies to the flat shape, and per #103's
       own README the black-boxed shape is now the intended sign-off shape,
       wired in as `run-flow.sh` step 7c, which does not gate the exit code.
       That retires this item's 2026-09-24 reading of `--abstract-cells` as
       "never adopted".

   **Why no §4 verdict moves.** "DRC/LVS-clean GDS, full ADC" stays
   **PARTIAL — DRC MET, PIN DECLARATION MET, LVS DEVICE MATCH UNMET/BLOCKED**
   for three separate reasons, any one of which would be enough:

   1. **The tool is unreleased.** This item has graded against what is
      *released* since #103's PR #275. Re-checked this pass: PyPI's
      `klayout-tools` releases top out at `0.6.0`, `gh api
      repos/2AMLogic/klayout-tools/tags` tops out at `v0.6.0`, and `gh api
      repos/2AMLogic/klayout-tools/compare/v0.6.0...3c0a6c3` reports
      `ahead_by: 372, behind_by: 0`. #103's own PR states that a plain
      `run-flow.sh` on the pin does not reproduce the `match`. PR #529 kept
      #103 open for the same reason. Closing waits on a release carrying
      #2396/#2398 and a pin bump, or on an operator call that override-built
      evidence is enough. This document does not make that call.
   2. **The record is of a retired composition.** All three 2026-10-03
      records were minted on #103's branch, which forked before #401. They
      record `seln_inverters` and no `top_glue`, `halflsb_offset` or
      decoupling cells. That is why `reports/LATEST` deliberately stays at
      `20261001-211249-1ca34e6`, the record §4's machine-checked readout and
      both sign-off-bar rows are graded from. On the post-#401 composition,
      the abstract-cells compare was run only as an uncommitted scratch run
      (`match`, devices 45/45/45, 0 errors, per the README). A scratch run is
      not citable evidence under this repo's append-only rule. The
      post-#401 re-measurement still has to be minted as a record.
   3. **"DRC MET" is not yet known to survive the bump that would grade the
      match.** The unreleased build's deck adds `*.ongrid.1` rules (the 0.005
      µm manufacturing grid). In the README's scratch run of the merged
      tree, those rules flag 988 vertices: 828 in `halflsb_offset` and 160
      in the route cell. They trace to `HALFLSB_OFFSET`'s x origin, which is
      1 nm off-grid. The pinned 0.6.0 deck cannot see them, so §4's "DRC MET"
      is correct as graded today. But the pin bump that would let the LVS
      half move would, as things stand, also turn the DRC half into a finding.
      The README leaves that fix to whichever record next re-measures the
      merged tree. This item records it so a future pass does not read a
      clean LVS on the bumped pin as a clean sign-off.

   "Post-layout PVT simulation, full ADC" stays **UNMET** as well: PR #529
   is a layout measurement, and no extraction-based re-sim of the assembled
   top level has run at any corner. `rules-4.html` still returns HTTP 404
   (re-checked this pass), so acceptance criterion 4's slot-budget re-check
   is still not triggered.

   **Update (2026-10-03, later): the post-#401 re-measurement is minted, and
   reasons 2 and 3 above are retired. Reason 1 still holds, so no §4 verdict
   moves.** #103's PR #534 (`Part of #103`) re-ran `run-flow.sh` on the
   post-#401 composition with `SAR_ADC_TOP_KLT` pointing at a throwaway venv
   built from klayout-tools `main` at `65b1b4d` (`klt 0.6.0+g65b1b4d9b6e6`,
   which carries the #2396/#2398 fixes). `layout/requirements.txt` still pins
   `klayout-tools==0.6.0`. Record
   [`layout/sar-adc-top/reports/20261003-041400-571f036/record.md`](../../layout/sar-adc-top/reports/20261003-041400-571f036/record.md)
   is now `reports/LATEST`, superseding `20261001-211249-1ca34e6`. Read
   directly from its artefacts:

   - **DRC**: `drc.json` is `clean`, 0 violations, with the `*.ongrid.1`
     rules in the deck's coverage. The 988 vertices of reason 3 were one
     defect: `HALFLSB_OFFSET`'s x origin sat 1 nm off the 0.005 µm grid
     (119.451 µm). `bin/build_layout.py` now places it at 119.45 µm and reads
     the `TOP_N`/`TOP_P` pin x at the met2 shapes' own centres (1.45/17.45 µm
     rather than the transcribed 1.449/17.449). DR-009's two top-plate legs
     stay equal at 165.430/165.430 µm, as `record.md` reports. "DRC MET" is
     therefore no longer a finding waiting on the pin bump. On this build it
     already holds against the newer deck.
   - **`--abstract-cells` hollow compare (step 7c)**:
     `abstract-cells.lvs-hollow.json` reports `status: match`,
     `error_count: 0`, devices 45/45/45 and nets 84/84, with one
     `device.geometry_not_compared` warning. That is the scratch result
     reason 2 could not cite, now a committed record of the composition §4
     grades.
   - **Flat compare (step 7)**: `lvs.json` is still `mismatch`. Its 66
     errors (49 `device.unmatched`, 9 `net.merged`, 8 `net.split`) are those
     of `20261001-211249-1ca34e6` entry for entry, as are the
     device/net/pin counts (1095/1095/1046, 554/555/519, 21/22/22). Its
     `mismatch_count` is 68 rather than 67 only because this build adds one
     `device.geometry_not_compared` warning for the MiM capacitor class (its
     area and perimeter are secondary parameters KLayout's comparer does not
     compare). That is the figure §4's sign-off-bar readout now carries.
     klayout-tools#1878 still applies to this shape.

   **What is still open.** Reason 1 is unchanged. The build is unreleased,
   and no released `klt` reproduces the black-boxed `match`. Closing waits on a `klt` release carrying
   #2396/#2398, a pin bump and a re-run on it. After that, the operator
   decides whether the black-boxed compare plus per-block LVS satisfies the
   sign-off bar or whether #1878's flat compare must also close. This
   document does not make that call. Two artefacts now trail the new record
   and say so in their own readouts: `erc-reports/LATEST` still grades
   `20261001-211249-1ca34e6` (item 9's readout reads **stale**), and
   `signoff/block-manifest.json` still cites that record (item 10's readout
   reads **stale**). "Post-layout PVT simulation, full ADC" stays **UNMET**.
   This is again a layout record, not a simulation.

   **Update (2026-10-03, still later): the upstream tracker for the flat
   compare's blocker moved from klayout-tools#1878 to #2722; the verdicts do
   not move.** `layout/sar-adc-top/README.md`'s "LVS device/topology blocker"
   section now carries a 2026-10-03 tracking update (commit `26f1ae5`,
   `Part of #103`). klayout-tools#1878 is closed, but as a documentation-accuracy
   fix only (klayout-tools#1924, see the 2026-09-16 entries above), so the
   capability gap it described (`klt extract` has no hierarchical, per-cell
   subcircuit output, so `combine_devices_per_circuit` cannot scope the layout
   side) was left with no open upstream issue. It is now tracked, filed
   generically, as
   [klayout-tools#2722](https://github.com/2AMLogic/klayout-tools/issues/2722)
   (created 2026-10-03T11:50:58Z, open at the time of writing). Wherever this
   document says the flat compare is blocked on "klayout-tools#1878", read
   "the capability gap #1878 documented, now tracked at #2722, plus #1876's
   locally neutralised workaround". The same README entry states that the
   latest record, `reports/20261003-041400-571f036`, is unchanged: flat
   `lvs.json` `mismatch`, `--abstract-cells` hollow compare `match`. Nothing
   in §4 is re-graded: "DRC/LVS-clean GDS, full ADC" stays **PARTIAL (LVS
   device match UNMET / BLOCKED)** and "Post-layout PVT simulation, full ADC"
   stays **UNMET**. Issue #103 is still open, so acceptance criterion 3 of
   issue #121 is still not met.

   **Update (2026-10-03, last): #103 is `loom:blocked` again, on the
   upstream tracker.** Re-read live this pass: at 2026-10-03T16:54Z, after
   the `loom:building` reading in the 2026-10-03 update above, a sweep
   found nothing buildable and parked #103 `loom:blocked` (upstream
   blocker). Its only unchecked acceptance criterion, top-level LVS clean,
   waits on a `klt` release that carries the fix for
   [klayout-tools#2722](https://github.com/2AMLogic/klayout-tools/issues/2722),
   which is still open; the latest `klayout-tools` release is v0.5.0
   (2026-09-15), which predates that issue. A daemon quarantine was applied
   to #103 minutes later; it is a dispatch pause, not a design finding. No
   §4 verdict moves: acceptance criterion 3 of issue #121 stays unmet.

   **Update (2026-10-07): no upstream fix is in flight yet; the verdicts do
   not move.** Re-read live this pass. #103 is still open and
   `loom:blocked`: two sweep passes on 2026-10-07 (02:34Z and 04:33Z) found
   nothing buildable and released their claims, and a Curator dependency
   re-check at 04:51Z left the label in place. On the upstream side,
   [klayout-tools#2722](https://github.com/2AMLogic/klayout-tools/issues/2722)
   is still open and has not been approved for implementation. It was
   curated on 2026-10-05. On 2026-10-06 the Champion review returned it
   **NEEDS REVISION**, asking for it to be split into smaller increments or
   designed first, so it is not `loom:issue` and no fix PR exists. One
   clarification to the 2026-10-03 entry above: v0.5.0 is the latest GitHub
   *Release*, but the latest *tag* is `v0.6.0` (tagged 2026-09-22). That is
   the version `layout/requirements.txt` pins (`klayout-tools==0.6.0`). Both
   predate #2722, so neither one contains its fix. `layout/sar-adc-top/reports/LATEST`
   still names `20261003-041400-571f036`. "DRC/LVS-clean GDS, full ADC"
   stays **PARTIAL (LVS device match UNMET / BLOCKED)**, "Post-layout PVT
   simulation, full ADC" stays **UNMET**, and acceptance criterion 3 of
   issue #121 is still not met.

   **Update (2026-10-15): the upstream blocker closed, but the remaining
   blocker is now an operator decision, not a tool gap; the verdicts do not
   move.** Re-read live this pass. Two of the 2026-10-03 and 2026-10-07
   entries above are superseded:
   [klayout-tools#2722](https://github.com/2AMLogic/klayout-tools/issues/2722)
   is **closed** (completed, 2026-10-11T07:32:29Z), and the premise those
   entries gave for the flat compare's mismatch (that it comes from
   `combine_devices_per_circuit` having no per-cell layout side to scope) is
   not what `layout/sar-adc-top/README.md`'s two 2026-10-14 updates measured.
   The fix is merged upstream but, per that README, is in no release: the
   PyPI pin `layout/requirements.txt` stays `klayout-tools==0.6.0` and no
   flow record was minted, so `layout/sar-adc-top/reports/LATEST` still names
   `20261003-041400-571f036`. The measurement used throwaway `klt` builds
   from upstream `main` (`probe-reports/20261014-054828-aa2a164/`, then
   re-run on a newer host build as
   `probe-reports/20261014-212619-4e58071/`, field-identical). Four LVS
   compares on that record's GDS: against the real reference `design/sar_adc_top.spice`,
   hierarchical and flat both report `mismatch` (2051/2101 and 1046/1095
   devices matched; 9 `net.merged` and 8 `net.split` in each). Against a
   *diagnostic* reference, which differs from the real one only in the
   top-level `GND` net renamed `VGND` (the substrate merge
   [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) records),
   both report `match`. That diagnostic reference is not a signoff reference,
   so this is not an LVS-clean result. What remains is a spec-level decision
   for the operator, whether an LVS compare modulo that declared merge
   satisfies "LVS clean against `design/sar_adc_top.spice`". This document
   does not make that call and does not relax the criterion. No acceptance
   box on #103 is ticked. "DRC/LVS-clean GDS, full ADC" stays **PARTIAL (LVS
   device match UNMET)**, "Post-layout PVT simulation, full ADC" stays
   **UNMET**, and acceptance criterion 3 of issue #121 is still not met.

   **October 17 operator ruling.** Issue #103 requires a supported match
   against the real schematic with separate `GND` and `VGND` ports. The
   October 14 diagnostic matches on the October 3 GDS leave that requirement
   open. [Four-way LVS comparison](../../layout/sar-adc-top/probe-reports/20261014-212619-4e58071/summary.txt)
   and [operator ruling on #103](https://github.com/2AMLogic/sky130-sar-adc/issues/103).

   **Update (2026-12-03): #103 is held for an operator decision again, and
   the verdicts do not move.**

   - Issue #103 records eight Builder checks on 2026-10-20 that re-parked
     the issue as `loom:blocked` under the October 17 ruling. At 11:38Z
     and 13:40Z, for example, the latest top-level LVS record was still
     `20261003-041400-571f036` and its result was `mismatch`.
     [Builder’s correction on #103](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-6280817420).
     The ruling explains why a release alone would leave the hold in place.
     klayout-tools#1878 was a documentation fix, #1085 a flattening option,
     and the delivered #2722 hierarchy mechanism did not clear the measured
     residual.
   - 2026-11-04T19:25:58Z, a bulk hold-clear (one ruling covering 57 Builder
     parks) removed `loom:blocked` and restored `loom:curated`, because every
     blocker the Builder park cited had since closed or merged.
   - 2026-11-04T19:28:15Z, Champion escalated rather than promoting: the
     clear cites only closed issue references, the October 17 hold was
     reason-only and already said closed issues do not satisfy it, and no
     newer top-level record existed (`20261027-193335-4433671f` was newest).
     The escalation left #103 `loom:operator` with three ranked options:
     (a) re-park it naming the real prerequisite, a supported `GND`/`VGND`
     real-reference LVS method, keeping the strict criterion (recommended);
     (b) promote it and explicitly authorize a Builder rerun or
     investigation with the criterion unchanged; (c) ratify a decision
     record that grades top-level LVS modulo the declared DR-012 merge.
     This document does not make that call.
   - As of this pass #103 is OPEN with `loom:curated`, `loom:operator` and
     `loom:important`, and no comment since the escalation (last updated
     2026-11-04T19:28:46Z).

   One top-level record postdates the escalation:
   [`layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md`](../../layout/sar-adc-top/reports/20261203-015327-2ebfc40f/record.md),
   issue #1162's re-run on the pinned `klt 0.6.0`, which `reports/LATEST`
   names as of this pass. Its GDS is byte-identical to the October 27 record
   the escalation named (the same `sha256:7f768bb1…`), and its flat `klt lvs`
   is `mismatch` at 67 mismatches and 66 errors with the same 1095/1095/1046
   devices, 554/555/519 nets, 21/22/22 pins and 49/9/8/1 categories; the two
   records' `lvs.json` mismatch lists are equal. So it adds no supported
   real-reference match, and the escalation's premise stands. "DRC/LVS-clean
   GDS, full ADC" stays **PARTIAL (LVS device match UNMET)**, "Post-layout
   PVT simulation, full ADC" stays **UNMET**, and acceptance criterion 3 of
   issue #121 is still not met. No spec row is relaxed.

   **Update (2026-12-04): the 0.8.0 DRC residue at the head of this item
   has a tracker of its own, and it is not #103.** The head of this item has
   said since 2026-12-02 that the 0.8.0 check of the October 27 stream found
   poly endcap and via3 width violations, and that §4 cites both checks. It
   names #103 for the top-level layout. Until this update no passage of this
   document named the issue that tracks those two families: #729, #734 and
   #743 appeared nowhere in it. #103's hold is the strict LVS match (the
   2026-12-03 entry above). The residue belongs to the layout pin. Read live
   on 2026-12-04:

   - **Where the two families were classified.** Issue #733 ("klt 0.8.0
     triage: fix or record drawn-geometry DRC families"), a child of #729,
     closed 2026-10-27T19:20:17Z through PR #736 (merged
     2026-10-27T19:20:16Z). Its note,
     [`fix-20261027.md`](../klt-0.8.0-evaluation/fix-20261027.md), fixes
     `via.5a` and `m2.5` repo-side, 157 and 66 markers to 0, and records
     `poly.8` and `via3.width.1`, 91 and 10, as "artefacts of the 0.6.0
     generators, no repo-side fix": a `klt gen mos_array` unit and a `klt
     gen cap_array` unit generated by 0.6.0 and checked with 0.8.0 show one
     marker each; generated by 0.8.0, each is clean. The note places the fix
     in the pin bump, #734, and names what it did not measure: the composed
     layouts built from 0.8.0-generated cells.
   - **The pin bump is #734**, "Bump layout/requirements.txt to klt 0.8.0
     and re-run layout flows": open, `loom:blocked`. Its first acceptance
     criterion is the gate: "current top-level stream is 0.8.0-clean, or
     every remaining family has a recorded disposition. Otherwise stop and
     report." The operator ruling of 2026-10-29 (q93) kept that gate after
     the bump was tried: "Each of those failures needs a fix or a recorded
     disposition before the pin can move." On 2026-11-05 the park was
     re-pointed onto three issues filed for those failures, and the pin
     target became v0.9.0. #783 has since closed (2026-11-05T19:37:29Z).
     #784, the two place-and-route requests that set `io.layer_v` to `li1`,
     is open, `loom:issue`, and its PR #788 is open with
     `loom:changes-requested`, `loom:ci-failure` and `loom:blocked`. #785,
     the re-run of `sar-adc-top` on regenerated children, is open,
     `loom:blocked`, parked on #784.
   - **The triage tracker is #729**, "Triage klt 0.8.0 DRC violations on
     top-level streams (blocks layout pin bump)": open, `loom:blocked`. Of
     its three children, #732 and #733 are closed and #734 is not.
   - **Downstream, #743** ("T1 item 3 (DRC): repoint manifest items 3/4/11
     from the superseded 2026-10-01 stream to reports/LATEST and regrade"):
     open, `loom:blocked`, parked on #734. It tracks the stale manifest
     citations item 9 below records, the item-11 ERC beside the 2026-10-01
     LVS.

   **What this does not change.** The two families do not wait on an
   upstream release: 0.8.0, whose generators drew the probed cells clean in
   that note, has been on PyPI since 2026-10-24T15:40:48Z, and PyPI's latest
   is 0.9.2 (2026-11-14T07:48:37Z). They wait on #734's gate. This document
   does not move the pin, choose its target, or disposition a family.
   "DRC/LVS-clean GDS, full ADC" stays **PARTIAL**, "Post-layout PVT
   simulation, full ADC" stays **UNMET**, and acceptance criterion 3 of
   issue #121 is still not met. No spec row is relaxed.

    **Update (2026-12-15): the release read above is stale, and the gate
    it describes has not moved.** The paragraph above records PyPI's latest
    as 0.9.2, the 2026-11-14 release. PyPI published 0.10.0 on 2026-12-05,
    before the December 10 diagnostic at the head of this item ran on
    0.10.0, and no later pass refreshed the read. Read live on 2026-12-15
    at 06:42Z, on the three surfaces separately, as the September reads
    were:

    - **PyPI.** PyPI's `klayout-tools` latest is `0.10.0`
      (`pypi.org/pypi/klayout-tools/json`, `info.version`); its wheel was
      uploaded 2026-12-05T04:29:50Z. It is the newest release a pin can
      name.
    - **GitHub release.** `releases/latest` is `v0.10.0`, published
      2026-12-05T04:30:12Z. No later release is published.
    - **GitHub tags.** The newest tag is `v0.10.4` (`0d935c6c53e4`, "chore:
      bump version to 0.10.4", committed 2026-12-14T06:49:36Z), above
      `v0.10.3`, `v0.10.2` and `v0.10.1`, committed 2026-12-10 to
      2026-12-13. None of the four has a published release or a PyPI
      distribution. This document does not say what they contain.

    **What this does not change.** `layout/requirements.txt` still pins
    `klayout-tools==0.6.0`. DR-031 records the same hinted request on two
    builds. `klt` 0.6.0 dropped the hint and reported 66 errors. Only
    `klt` 0.10.0 applied the hint and matched with zero errors. The two DRC
    families still wait on #734's gate. After #729 and the pin bump, #103's
    signoff run must confirm the `hints.short_nets_applied` entry on its
    own build (DR-031, Decision 4). Its LVS criterion stays unchecked.
    This document does not move the pin, choose its target,
    or disposition a family. "DRC/LVS-clean GDS, full ADC" stays
    **PARTIAL**, "Post-layout PVT simulation, full ADC" stays **UNMET**, no
    §4 verdict moves, and no spec row is relaxed.

    **Update (2026-12-16): the tag read above is one bump behind, and
    nothing else in it moved.** The 2026-12-15 update names `v0.10.4` as the
    newest tag. Tag `v0.10.5` (`627d00007aab`, "chore: bump version to
    0.10.5") was committed at 2026-12-15T06:55:11Z, thirteen minutes after
    that read. Read live on 2026-12-16, at 20:01Z and again at 20:45Z, with
    the same result each time:

    - **PyPI.** PyPI's `klayout-tools` latest is still `0.10.0`. It is
      still the newest release a pin can name.
    - **GitHub release.** `releases/latest` is still `v0.10.0`, published
      2026-12-05T04:30:12Z. No later release is published.
    - **GitHub tags.** The newest tag is now `v0.10.5`, above `v0.10.4`. It
      has no published release and no PyPI distribution. This document
      does not say what it contains.

    **What this does not change.** `layout/requirements.txt` still pins
    `klayout-tools==0.6.0`. The two DRC families still wait on #734's gate.
    After #729 and the pin bump, #103's signoff run must confirm the
    `hints.short_nets_applied` entry on its own build. Its LVS criterion
    stays unchecked. This document does not move the pin, choose its
    target, or disposition a family. "DRC/LVS-clean GDS, full ADC" stays
    **PARTIAL**, "Post-layout PVT simulation, full ADC" stays **UNMET**, no
    §4 verdict moves, and no spec row is relaxed.

    **Update (2026-12-20): the tag read above is two tags behind, and
    nothing else in it moved.** The 2026-12-16 update names `v0.10.5` as the
    newest tag. Tag `v0.10.9` (`af4268097dde`) was committed at
    2026-12-20T15:28:52Z, above `v0.10.8` (`205088af99a3`, committed
    2026-12-20T12:05:30Z) and then `v0.10.5`; the repository's tag list at
    that read carried no `v0.10.6` or `v0.10.7`. Read live on 2026-12-20,
    at 21:03Z and again at 21:11Z, with the same result each time:

    - **PyPI.** PyPI's `klayout-tools` latest is still `0.10.0`. It is
      still the newest release a pin can name.
    - **GitHub release.** `releases/latest` is still `v0.10.0`, published
      2026-12-05T04:30:12Z. No later release is published.
    - **GitHub tags.** The newest tag is now `v0.10.9`, above `v0.10.8`. It
      has no published release and no PyPI distribution. This document
      does not say what it contains.

    **What this does not change.** `layout/requirements.txt` still pins
    `klayout-tools==0.6.0`. The two DRC families still wait on #734's gate.
    After #729 and the pin bump, #103's signoff run must confirm the
    `hints.short_nets_applied` entry on its own build. Its LVS criterion
    stays unchecked. This document does not move the pin, choose its
    target, or disposition a family. "DRC/LVS-clean GDS, full ADC" stays
    **PARTIAL**, "Post-layout PVT simulation, full ADC" stays **UNMET**, no
    §4 verdict moves, and no spec row is relaxed.

    **Update (2026-12-20, late): the release read above went stale on all
    three surfaces, within the hour.** The update above, read at 21:03Z and
    21:11Z, records `v0.10.9` as having no published release and no PyPI
    distribution, and 0.10.0 as the newest release a pin can name. PyPI has
    since uploaded 0.10.1, 0.10.2, 0.10.3, 0.10.4, 0.10.5, 0.10.8 and
    0.10.9, each as a wheel and an sdist, between 2026-12-20T21:42:43Z and
    2026-12-20T21:43:04Z, and the seven GitHub releases were published
    between 21:43:14Z and 21:43:39Z. That is after the 21:11Z read and
    before PR #1301 merged at 22:31Z. Read live on 2026-12-20 at 22:38Z and
    again at 22:44Z, with the same result each time:

    - **PyPI.** PyPI's `klayout-tools` latest is `0.10.9`
      (`pypi.org/pypi/klayout-tools/json`, `info.version`); its wheel was
      uploaded 2026-12-20T21:42:53Z. The same file lists no 0.10.6 or
      0.10.7, as the tag list did not. 0.10.9 is now the newest release a
      pin can name.
    - **GitHub release.** `releases/latest` is `v0.10.9`, published
      2026-12-20T21:43:31Z. `v0.10.1`, `v0.10.2`, `v0.10.3`, `v0.10.4`,
      `v0.10.5` and `v0.10.8` have published releases as well.
    - **GitHub tags.** The newest tag is still `v0.10.9`
      (`af4268097dde`). It now has a published release and a PyPI
      distribution. This document does not say what it contains.

    **What this does not change.** `layout/requirements.txt` still pins
    `klayout-tools==0.6.0`. No record in this tree names a published copy
    of any of the seven as its `klt` version. The one version string in a
    record that sits above 0.10.0 is `0.10.8.dev187+g3d22e359a0fa`, a
    development build. The shared-bus reference-drive report names it as
    the client for each of its 35 units, and all 35 runners read `0.10.0`.
    So the December 10 diagnostic stays a run on 0.10.0, and nothing here
    says how a later build behaves. The two DRC families still wait on
    #734's gate. After #729 and the pin bump, #103's signoff run must
    confirm the `hints.short_nets_applied` entry on its own build. Its LVS
    criterion stays unchecked. This document does not move the pin, choose
    its target, or disposition a family. "DRC/LVS-clean GDS, full ADC"
    stays **PARTIAL**, "Post-layout PVT simulation, full ADC" stays
    **UNMET**, no §4 verdict moves, and no spec row is relaxed.

2. **Sample rate is not re-derived (narrowed this pass, not closed).**
   `spec/target-spec.md`'s 100 kS/s–1 MS/s row remains DRAFT. A first-pass,
   single-corner (`tt`/27 °C/1.8 V) settling-time budget for ONE mechanism —
   the CDAC array's own bottom-plate-switch/top-plate-node RC network
   (`design/cdac/cdac_array.sch`) — now exists
   ([`sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md`](../../sim/cdac-bit-trial-settling/records/20260905-220919-bbf06dd.md)),
   made possible by DR-006's own gating condition finally clearing (that
   record predates `design/cdac/cdac_array.sch` and `design/comparator.sch`
   existing; both now do). It isolates and quantifies a genuine, testable
   property of this array's own component values: every one of its 9
   per-side bit switches is the SAME fixed transistor size regardless of
   bit weight, while the capacitor each one drives scales binarily
   (1..256 unit caps) — so the top-plate settling time constant is **not**
   monotonic in bit position, and for this design's own weights it peaks
   at bit 8 (the MSB of the 9-bit sub-array, closest to half the array's
   total capacitance), not at the array's largest bit by a naive
   "biggest cap is always slowest" intuition. Measured worst case: 11.39 ns
   to settle to 99% at bit 8, a 7.3x margin inside the DR-006-derived
   worst-case (12 MHz) 83.33 ns bit-trial phase budget — ruling out the
   CDAC array's own switch-settling as the sample-rate bottleneck at this
   corner. This does **not** close the open item: the comparator's own
   decision (propagation) delay (`design/comparator.sch` exists, but no
   timing campaign has been run against it), sequencer logic delay, and
   full PVT coverage of even this one mechanism (switch `R_on` varies
   materially with process/temperature) were, at the time this record was
   written, all still unmeasured, and any of those could dominate where the
   CDAC array itself does not. This
   still gates the timing-budget row (DR-006) from becoming anything more
   than a mechanical consequence of an unratified number, but the sample-
   rate row is no longer entirely unmeasured — one candidate bottleneck
   has been checked and cleared.

   **The comparator's own decision delay was taken to the full ratified PVT
   grid this pass, and the pass is now a PVT-complete result** after issue
   #175 (DR-004 Amendment A) closed the reset-integrity defect Item 3 below
   originally described
   ([`sim/comparator-decision/records/20260906-074451-7724af3.md`](../../sim/comparator-decision/records/20260906-074451-7724af3.md),
   written by `sim/comparator-decision/run.py regen-corners`, superseding
   [`20260906-052758-662a84d.md`](../../sim/comparator-decision/records/20260906-052758-662a84d.md)).
   The campaign carries a Vindiff = 0 mV **reset-integrity negative
   control** at every corner point: with the inputs shorted to the common
   mode there is no correct decision to make, so the latch must stay
   balanced until the evaluate edge. That control now **HOLDS at all 9
   ratified corner points** (pre-edge `v(OUTP) - v(OUTN) = +0.0000 V` and
   reset-phase static supply current `= 0.00 µA` at every corner), and all
   27/27 input-driven decision points resolved within the 15.0 ns evaluate
   window. Binding corner `tt_27c_1.62v` at Vindiff = +0.5 mV: decision delay
   `4.3575 ns`, `19.1×` inside the DR-006-derived 83.333 ns worst-case
   bit-trial phase budget — headroom against a DRAFT, not-yet-ratified
   figure, not a pass against a ratified spec line. Item 3 below is now
   resolved rather than open; the comparator half of the bit-trial timing
   budget is no longer blocked by a design finding, though at the time this
   record was written the sequencer's logic delay and the sampling front
   end's acquisition remained wholly unmeasured, so this was still not an
   end-to-end sample-rate number.

   **The sequencer's own CLK-to-phase-output logic delay was measured this
   pass, single-corner (`tt`/27 °C/1.8 V) first-pass** — a third mechanism
   now checked, same "first-pass, single-corner budget" precedent
   `sim/vcm-drive-budget/` and `sim/cdac-bit-trial-settling/` already
   established
   ([`sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md`](../../sim/sequencer-logic-delay/records/20260906-192230-1b5c996.md),
   written by the new `sim/sequencer-logic-delay/run_sequencer_logic_delay.py`).
   It isolates a genuinely different mechanism than either of the two above:
   `design/sar_sequencer.sch`'s own (N+2)-stage, N=10, one-hot walking-ring
   sequencer (built entirely from `sky130_fd_sc_hd` standard cells, per that
   schematic's own header comment) advances one phase per CLK rising edge;
   this record measures, for all 11 of its CLK-edge-driven phase transitions
   (`ph_b9`..`ph_b0`, `ph_eoc`), the propagation delay from the 50% crossing
   of the triggering CLK edge to the 50% crossing of that phase's own output
   node — the sequencer's own real gate delay, not an idealized digital
   abstraction, since the DUT is netlisted from real `nfet_01v8`/`pfet_01v8`
   transistor-level standard-cell models (the same DUT
   `sim/sar-sequencer-behavioral/` already proves functionally correct;
   `COMP_OUT` is tied fixed here because the ring's own phase outputs do not
   depend on it — only the separate `DOUT*` capture registers do). Measured
   worst case: 0.3123 ns at phase `b1`, a 266.9× margin inside the
   DR-006-derived worst-case (12 MHz) 83.333 ns bit-trial phase budget — by
   a wide margin the smallest of the three mechanisms checked so far
   (CDAC settling 11.39 ns, comparator decision 4.3575 ns, sequencer logic
   delay 0.3123 ns), consistent with a handful of standard-cell gate delays
   being intrinsically much faster than either an RC-settling or a
   regenerative-latch mechanism. At the time this record was written, this
   did **not** close the open item: the sampling front end's own
   acquisition-window timing remained wholly unmeasured (the fourth and
   last named mechanism), and none of the three mechanisms checked so far
   had been taken to the full ratified PVT grid except the comparator's —
   real standard-cell gate delay varies materially with process/
   temperature/supply, so this record's single-point margin, while large,
   is not yet a PVT-complete result the way the comparator's own
   decision-delay campaign now is.

   **The sampling front end's own acquisition-window timing was measured
   this pass, single-corner (`tt`/27 °C/1.8 V) first-pass — the fourth and
   last named mechanism, and the first one found NOT to clear the DR-006
   phase budget**
   ([`sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md`](../../sim/sampling-acquisition-settling/records/20260906-202424-cb7e7aa.md),
   written by the new
   `sim/sampling-acquisition-settling/run_acquisition_settling.py`). The
   experiment drives `design/sampling_frontend.sch`'s own bootstrapped
   sampling switch through two consecutive SAMPLE assertions: the first
   settles `TOP_P`/`TOP_N` to one rail-adjacent extreme, the input then
   steps to the opposite rail-adjacent extreme while `Msw` is off (the
   worst case for a near-Nyquist input changing by the full differential
   span between samples), and the second SAMPLE assertion is the one
   measured — the maximum simultaneous full-scale step this design's input
   range can present. Fast early settling (50%/90% of the way to the new
   value) is sub-ns on both nodes, consistent with the CDAC array's own
   fast switch time constant for a comparable total capacitance. But a
   slow secondary settling tail — traced during debugging (not asserted
   without evidence) to the bootstrap precharge PFET `Sa` sitting in a
   reverse-`Vds` orientation once `BOOST_x` is driven above `VDD` by the
   boost itself, letting its own imperfect off-state in that orientation
   allow `BOOST_x` to droop measurably over tens of ns, gradually reducing
   `Msw`'s gate overdrive — leaves a residual 23.4300 mV (single-ended,
   worst node, `TOP_P`) still uncorrected exactly 83.333 ns (the DR-006
   worst-case 12 MHz phase period) after the acquiring edge, ~13.3× the
   provisional differential LSB's half-step. **This is the opposite outcome
   from all three other mechanisms**, each of which cleared the same
   budget with a double-digit-or-larger margin: the sampling front end's
   own acquisition, not the CDAC array, comparator, or sequencer, is the
   likely bottleneck for an end-to-end sample-rate figure at the fast
   (12 MHz / ~1 MS/s) end of the DRAFT range, at this corner. This does
   **not** mean the design is broken or that any spec row is violated —
   `spec/target-spec.md`'s sample-rate row is entirely DRAFT, and DR-006's
   own uniform-one-phase-per-CLK-period allocation was always stated as a
   placeholder pending exactly this kind of settling-time evidence (see
   DR-006's "Alternatives considered": a non-uniform phase allocation, e.g.
   a longer SAMPLE phase, was explicitly deferred for lack of this data).
   What this record establishes is a concrete, first, real data point
   suggesting that eventual non-uniform allocation may be needed at the
   fast end of the DRAFT sample-rate range — narrowing, not closing, the
   open item, and surfacing a genuine design risk rather than a reassuring
   margin, honestly reported either way. This record's own methodology
   note is worth flagging generically for anyone reusing the same ngspice
   idiom: an earlier draft's `TRIG(AT=)/TARG(...CROSS=1)` measure for a
   tight (99%) settling fraction returned an implausible result traced to
   two distinct SPICE semantics traps — `CROSS=n` counts crossings from
   the start of the whole simulated waveform, not from the TRIG point
   (fixed with `TARG`'s own `TD=` qualifier), and a threshold close to the
   final value can pick up a *later* transient's own artifact (SAMPLE's
   own turn-off kick, the same mechanism issue #61 already documented)
   instead of genuine convergence — both documented in the script's own
   module docstring for the next experiment that reaches for this idiom.

   **Update this pass (2026-09-06): the front-end acquisition finding was
   taken to the full ratified PVT grid, and it is now the second mechanism
   (after the comparator's own decision delay) to reach PVT-complete
   coverage** — and the first one found NOT to clear the DR-006 budget
   anywhere on that grid
   ([`sim/sampling-acquisition-settling/records/20260906-211700-00d26af.md`](../../sim/sampling-acquisition-settling/records/20260906-211700-00d26af.md),
   the same OAT grid (9 one-at-a-time points: process
   `{ff, fs, sf, ss, tt}` × temperature `{-40, 27, 125} °C` × supply
   `{1.62, 1.8, 1.98} V`) `sim/comparator-decision/`'s own regen-corners
   campaign sweeps, added to `sim/sampling-acquisition-settling/
   run_acquisition_settling.py` as a new `--corners` mode alongside the
   existing single-corner default). **Every one of the 9 ratified corners
   exceeds the provisional differential LSB's half-step** at the DR-006
   worst-case (12 MHz) phase budget: binding corner `tt_27c_1.62v`
   (`TOP_P` residual 67.19 mV, ~38.2× the half-LSB — 2.9× worse than the
   tt/27 °C/1.8 V baseline point's own 23.43 mV/~13.3×), best corner
   `tt_27c_1.98v` (9.00 mV, ~5.1×). This confirms the single-corner finding
   was not a corner-specific artifact of the `tt`/27 °C/1.8 V point — the
   mechanism (the bootstrap precharge PFET `Sa`'s imperfect off-state once
   `BOOST_x` is boosted above `VDD`) does not clear the phase budget
   anywhere on this design's own ratified PVT grid at its current sizing.
   This still does not violate any ratified spec row — the sample-rate row
   remains entirely DRAFT — but it raises the weight of this finding from
   "one corner, narrows the open item" to "every ratified corner, same
   conclusion," strengthening (not merely narrowing) the case for DR-006's
   own deferred non-uniform-phase-allocation alternative. This campaign
   still measures ONLY this one mechanism in isolation — it does not
   combine with the other three named mechanisms into an end-to-end
   sample-rate figure, and at the time that record was written the
   CDAC-settling and sequencer-logic-delay mechanisms both remained
   single-corner only.

   **Update this pass (2026-09-08): the design-fix follow-up this finding
   implies is now tracked as its own issue, #236**, since this document
   compiles evidence rather than designing circuit fixes — #236 scopes
   either a topology/sizing fix for the bootstrap precharge PFET `Sa`'s
   reverse-`Vds` off-state droop, or adopting DR-006's own deferred
   non-uniform-phase-allocation alternative, gated on re-running this
   campaign's own `--corners` mode (and, if the phase allocation changes,
   the other three mechanisms' `--corners` campaigns too) to confirm any
   fix actually clears the budget at all 9 ratified corners. Not closing
   this open item — #236 is a design task, this document's own job is
   evidence compilation, not circuit design.

   **Update this pass (2026-09-08): issue #236 closed, choosing the
   circuit-fix direction over DR-006's non-uniform-phase-allocation
   alternative** — `design/sampling_frontend.sch`'s uniform one-`CLK`-
   period-per-phase budget is unchanged, so this update is scoped to this
   one mechanism alone; the other three mechanisms' own `--corners`
   campaigns did not need re-running. Instrumenting `BOOST_x` directly
   (rather than inferring from `TOP_x` alone) found TWO independent
   limiters, not one: (1) `Sa`'s gate was tied to `SAMPLE`, a VDD-level
   signal, while `Sa`'s own source is `BOOST_x` (driven to `~VIN + VDD`
   during sampling) — that left `V_sg = BOOST_x - VDD ~= VIN`, an ON device
   discharging the boosted node throughout the sample phase, not the
   leaky-off device the original root-cause trace assumed. Re-gating `Sa`
   from `G_{p,n}` instead (already GND during hold via `Sd`, shorted to
   `BOOST_x` by `Se` during sampling — so `V_sg ~= 0` and `Sa` is genuinely
   off) holds `BOOST_P` flat and moves the tt/27 °C/1.8 V residual from
   23.4 mV to 7.9 mV. (2) With (1) applied, the common-mode reference
   transmission gate `Cmswn/Cmswp` — in series with `Csamp` on the
   acquisition path via the floating `BPREF_x` node — was the limiter that
   remained; widening it from W=1 µm to W=16 µm moved the binding corner's
   (`tt_27c_1.62v`) residual from 30.2 mV (`Sa` fix only) to 0.8 mV, while
   widening `Msw` 4× instead barely helped (7.9 → 3.2 mV at tt/27 °C/
   1.8 V) — confirming the gate, not the sampling switch, as the limiter.
   Re-running the full ratified PVT grid with both fixes applied
   ([`sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md`](../../sim/sampling-acquisition-settling/records/20260908-051436-6ccd72d.md),
   supersedes `records/20260906-211700-00d26af.md`): **all 9/9 ratified
   corners now clear the DR-006 worst-case (12 MHz) phase budget**, worst
   case `tt_27c_1.62v` at 0.380 mV (~0.2× the half-LSB) vs. that same
   corner's pre-fix 67.190 mV (~38.2×); every other corner lands at or
   below 0.001 mV. This removes the sampling front end's own acquisition
   from the list of reasons a uniform-phase DR-006 allocation could not
   hold at the fast (12 MHz) end of the DRAFT range — it is no longer the
   standout bottleneck the pre-#236 schematic made it, alongside
   mechanisms (a)–(c) above. Three things this fix touches are explicitly
   NOT re-derived by it, and remain open follow-up work: `sim/vcm-drive-
   budget/`'s R_source/C_decouple budget (a wider `Cmsw` draws more peak
   current from the shared `VCM` rail every SAMPLE assertion), and
   `layout/sampling-frontend/`'s previously LVS-clean match and
   `layout/sar-adc-top/`'s composition of it (both now stale against the
   schematic's new `Sa` gate net and `Cmsw` width).

   **Update this pass (2026-09-26): that grid reads the front-end fragment
   ALONE, and mechanism (d) has now been re-measured at the load the top
   level actually presents.** `design/sar_adc_top.sch` ties the same
   `TOP_P`/`TOP_N` to the CDAC array too, so the assembled top-plate load is
   the front end's own `Csamp_p`/`Csamp_n` (~4.43 pF/side, DR-004) **plus**
   the array's own ~4.43 pF/side of bit capacitance — roughly double what
   the record above was run against. `sim/sampling-cdac-handoff/` gained a
   `--corners` mode for this (issue #469): same stimulus, same two
   fixed-time probe instants, same 9 ratified OAT points as the front-end-
   only campaign above, only the load differs
   ([`sim/sampling-cdac-handoff/records/20260926-231457-ebf79e8.md`](../../sim/sampling-cdac-handoff/records/20260926-231457-ebf79e8.md)).
   **All 9/9 corners still clear the DR-006 worst-case (12 MHz) phase budget
   at the assembled load**: binding corner `tt_27c_1.62v` at 0.926 mV (0.53×
   the provisional differential half-LSB reference scale) against the
   front-end-only grid's 0.380 mV at that same corner — a factor ~2.4 for
   the doubled load — and every other corner at or below 0.053 mV. The one
   pre-existing combined-load figure in the tree — 5.33 mV single-ended at
   one directional `ss` point in
   [`sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md`](../../sim/sampling-cdac-handoff/records/20260824-231304-144edeb.md),
   which that record itself deferred to "a future timing pass" — is retired
   by this grid rather than by argument: it predates #236 and measured a
   different quantity (the error at the end of a 400 ns SAMPLE window, not
   the residual at the DR-006 budget). The new record extends rather than
   supersedes it, reproducing its previous-code-state independence control
   at the baseline corner (worst-node residual varies by 0.010 mV across
   all three previous-code states). Mechanism (d)'s PVT-complete status is
   now a statement about the assembled load, not only about the front end
   in isolation.

   **Update (2026-12-28, issue #811): the August end-of-SAMPLE record the
   5.33 mV figure comes from was itself replayed on the batch fleet under
   the current `open_pdks` pin, and every reading equals its printed
   table** —
   [`sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md`](../../sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md),
   now that flow's `records/LATEST`, supersedes the August record above. It
   is a replay, not a re-measure, and the predecessor committed no deck and
   no log: its DUT snapshot (the pre-#236 front-end fragment and the
   pre-DR-019 CDAC fragment, sha256 `20e99428…`) hashes to what its record
   states, and the writer that produced the record -- committed beside it
   at `a237c79b` -- rebuilds its ten decks (three input points at three
   previous-code states at tt/27C/1.8V, plus the `--full` `ss` point) on
   that snapshot, each run as its own single-unit `klt sim` batch job under
   the predecessor's own `sim/spiceinit` settings. The workers report the
   five requested setting lines and every log names KLU, but all ten reports
   carry `batch_ngspice_init_unverified`: that ngspice applied each setting,
   `set ng_nomodcheck` included, is not verified. All twenty settled voltages
   and all twenty errors equal the August table at its printed digits
   (`0.7300 mV` largest tt error, PASS under the predecessor's own
   half-LSB rule; `5.3300 mV` at the directional `ss` point). With BPREF
   wired as in the archived DUT, the largest observed change across previous
   codes at a fixed tt input was `0.0100 mV`. Executing workers:
   `open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47
   (binary sha256 `b53a1e33…784c9e`, one digest across the ten jobs),
   against the August run's `c6d73a3` on ngspice-46. The figure is still
   retired by the assembled-load grid, for the reason above: the replay
   reproduces it, it does not re-measure the current schematic.

   **Update this pass (2026-09-06): the sequencer's own logic delay was
   taken to the same full ratified PVT grid, and it is now the third
   mechanism to reach PVT-complete coverage** — the second one (after the
   comparator's own decision delay) to clear the DR-006 budget at every
   ratified corner
   ([`sim/sequencer-logic-delay/records/20260906-230516-0904419.md`](../../sim/sequencer-logic-delay/records/20260906-230516-0904419.md),
   the same 9-point OAT grid (process `{ff, fs, sf, ss, tt}` × temperature
   `{-40, 27, 125} °C` × supply `{1.62, 1.8, 1.98} V`) the two campaigns
   above sweep, added to
   `sim/sequencer-logic-delay/run_sequencer_logic_delay.py` as a new
   `--corners` mode alongside the existing single-corner default). All 11
   ring phases were measured at all 9 points (99 phase measurements, all
   producing a valid crossing). **All 9/9 corners clear the
   DR-006-derived worst-case (12 MHz) 83.333 ns phase budget by more than
   two orders of magnitude**: binding (slowest) corner `ss_27c_1.80v`,
   phase `b1` at 0.4237 ns (196.7× inside the budget); fastest corner
   `ff_27c_1.80v` at 0.2480 ns (336.1×); worst-to-best spread across the
   whole grid only 1.71×. The `tt`/27 °C/1.8 V point reproduces the
   single-corner record's own 0.3123 ns exactly, so the two records are
   consistent, not competing. Both axes behave as standard-cell gate delay
   should — slow process and low supply are the two slow directions
   (`ss` 0.4237 ns, `tt_27c_1.62v` 0.4147 ns), fast process and high
   supply the two fast ones — and temperature is nearly inert here
   (0.3211 ns at −40 °C vs. 0.3038 ns at 125 °C, i.e. mildly *inverted*
   temperature dependence, consistent with these cells operating in the
   low-supply-sensitivity regime rather than a mobility-dominated one).
   This confirms the single-corner margin was not a corner-specific
   artifact: the sequencer's own logic delay is not the sample-rate
   bottleneck anywhere on this design's ratified PVT grid. Headroom
   against a DRAFT, not-yet-ratified figure, not a pass against a ratified
   spec line. This campaign still measures ONLY this one mechanism in
   isolation — it does not combine with the other three into an end-to-end
   sample-rate figure, and **the CDAC-settling mechanism now remains the
   only one of the four still single-corner only**.

   **Update (2026-12-27, issue #811): the September grid above was replayed
   on the batch fleet under the current `open_pdks` pin, and every corner
   still clears the budget** —
   [`sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md`](../../sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md),
   now that flow's most recent record, supersedes the September record
   above. It is a replay, not a re-measure: the predecessor's nine committed
   per-corner decks supply their circuit body byte for byte (the archived DUT
   snapshot, sha256 `699c60e1…`, and the ideal CLK/RST_B/COMP_OUT stimulus),
   and the same 11 TRIG/TARG `.meas` cards run at the same nine points as
   ONE `klt sim` request (job `klt-sim-939ce000b580`, nine units, 9/9
   complete, 99 phase measurements). The only change to the measurement
   cards is that the literal `vdd/2` threshold on each is spelled
   `{0.5*vdd_val}` so one shared set follows the supply axis — the same
   0.81/0.9/0.99 V. The deck around them also differs: a
   `$PDK_ROOT`-relative standard-cell include path, one solver thread per
   unit, and the analysis wrapper owned by `klt sim`. Executing
   worker: `open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47
   (binary sha256 `b53a1e33…784c9e`), against the September run's
   `c6d73a3` on ngspice-46. Seven of the nine corners read the September
   delay at all five printed decimals; `ff_27c_1.80v` moved 0.24795 →
   0.24940 ns (+0.00145 ns, +0.6%) and `ss_27c_1.80v` 0.42369 → 0.42347 ns
   (−0.00022 ns, −0.05%). The binding corner is still `ss_27c_1.80v`, phase
   `b1`, now 0.4235 ns (196.8×); the fastest corner is now `tt_27c_1.98v` at
   0.2486 ns (335.2×) rather than `ff_27c_1.80v`, which had been 0.2480 ns;
   the spread is 1.70×. This campaign has no ratified numeric tolerance —
   its verdict is whether every phase at every corner produced a crossing,
   and the delays are informational readings — so the two small deltas are
   recorded, not graded, and no past-tolerance issue follows from them.

   **Update this pass (2026-09-07): the CDAC array's own switch-settling
   was taken to the same full ratified PVT grid, and it is now the FOURTH
   and last mechanism to reach PVT-complete coverage** — closing this open
   item's own "still single-corner only" gap entirely
   ([`sim/cdac-bit-trial-settling/records/20260907-013225-5f176a6.md`](../../sim/cdac-bit-trial-settling/records/20260907-013225-5f176a6.md),
   the same 9-point OAT grid the three campaigns above sweep, added to
   `sim/cdac-bit-trial-settling/run_bit_trial_settling.py` as a new
   `--corners` mode alongside the existing single-corner default). A
   pre-flight probe found the single-corner script's own 20 ns transient
   window too tight to reuse unchanged across the full grid (a slow-corner
   candidate reached 16.09 ns, leaving only ~20% headroom to the window's
   own 20 ns ceiling), so `--corners` widens the window to 40 ns without
   touching the single-corner default's own already-cited window. **All
   9/9 corners clear the DR-006-derived
   worst-case (12 MHz) 83.333 ns phase budget**: binding (slowest) corner
   `tt_27c_1.62v`, bit 8 (rise) at 13.2312 ns (6.3× inside the budget);
   fastest corner `tt_27c_1.98v` at 10.3019 ns (8.1×); worst-to-best spread
   across the whole grid only 1.28×, and the `tt`/27 °C/1.8 V point
   reproduces the single-corner record's own 11.3861 ns exactly. This
   confirms the single-corner margin was not a corner-specific artifact:
   the CDAC array's own switch-settling is not the sample-rate bottleneck
   anywhere on this design's ratified PVT grid. **A secondary, honestly
   reported finding, not asserted without evidence**: the smallest-swing
   diagnostic row (bit 0, whose ideal top-plate excursion is only ~0.2% of
   VDD) failed to produce a 99%-settling crossing at 5 of the 9 corners.
   A follow-up check — re-running one such case (`tt_27c_1.98v`, bit
   0/fall) with the transient window widened to 100 ns and 300 ns —
   reproduced the IDENTICAL simulated top-plate voltage at every window
   length, confirming a genuine, already-converged final value rather than
   slow settling a longer window would resolve. That converged value
   differs from the analytic closed-form ideal by a small, roughly
   corner-independent absolute offset (order 0.1–0.3 mV, plausibly
   real-device charge-injection/subthreshold-leakage second-order effects
   the ideal closed-form does not model) which is negligible against bit
   8's own ~1.8 V swing but exceeds 1% of bit 0's own ~4 mV swing at some
   corners. This does **not** affect the headline finding: the array's own
   tau_i(i) = R_on × C_i × (1 − C_i/C_total) shape (this script's own
   module docstring) predicts bit 8 (the MSB) is always the true worst
   case, and bit 8 crossed cleanly at all 9/9 corners — a bit-0 crossing
   miss is a diagnostic-row curiosity at the opposite (fastest,
   smallest-signal) end of the bit range, not a gap in the worst-case
   number this finding rests on. This campaign still measures ONLY this
   one mechanism in isolation — it does not combine with the other three
   into an end-to-end sample-rate figure.

   With all four mechanisms now individually quantified AND all four now
   PVT-complete, `docs/characterization-report.md`'s
   sample-rate row and `sim/report/manifest.py`'s citations for it have
   been updated to cite all seven records (four mechanisms, three of them
   with both a single-corner and a full-grid record) and to state the
   front-end finding honestly, alongside the other three mechanisms'
   comfortable margins.
3. **The comparator's reset phase was not PVT-robust — FIXED this pass by
   issue #175 (DR-004 Amendment A), kept here as history rather than
   silently deleted.** The reset-integrity control described in Item 2
   isolated a real property of the pre-amendment `design/comparator.sch`:
   the cross-coupled NMOS latch pair (`XM_LATN_P`/`XM_LATN_N`) had both
   sources tied directly to `GND`, so it conducted throughout the CLK = 0
   reset phase, in opposition to the reset PMOS pair
   (`XM_RST_P`/`XM_RST_N`). Two independent measurements in the
   pre-amendment record confirmed the mechanism rather than assuming it:
   the reset-phase output level was **not** the rail (a winning precharge
   would sit at `v(OUTP) = v(OUTN) = V_DD`), and the reset phase drew
   **static supply current**, because a DC path `VDD → reset PMOS → output
   node → latch NMOS → GND` was open the whole time. That balanced level
   was an *unstable* equilibrium — both latch NMOS devices sat well above
   threshold, so the cross-coupled loop gain exceeded unity and any
   asymmetry (corner skew, temperature, or the input pair's own
   subthreshold conduction) was amplified to the rails inside the reset
   window. **Consequence** (as it stood before the fix): at those corners
   the comparator entered each bit trial already committed to an output, so
   the bit it produced was not determined by the charge on the CDAC top
   plate. This had not surfaced before because no ADC-level transient in
   this repository has ever exercised the real comparator inside the full
   hierarchy — the sequencer campaign is behavioural, and the ENOB estimate
   composes a comparator *noise* term rather than simulating the latch (both
   still true post-fix — this class of defect could recur undetected by
   those two campaigns alone). **Fix, landed this pass**: `design/
   comparator.sch` now returns the latch NMOS pair's sources to the input
   pair's own precharged drain nodes (`DIP`/`DIN`, new CLK-gated PMOS
   precharge devices, 9 devices → 11) instead of hard-wiring them to `GND`,
   per
   [DR-004 Amendment A](../../spec/decision-records/DR-004-comparator-topology-and-noise-budget.md#amendment-a-issue-175-2026-09-06-reset-integrity-topology-fix).
   The testbench fragment was re-netlisted, and every committed
   comparator-decision record (`regen`, `regen-corners`, `offset`, `noise`,
   `noise-corners`) was re-run against the amended device set, each minting
   a new record that supersedes its pre-amendment predecessor (Item 2's
   citation above is the `regen-corners` result: 9/9 reset-integrity
   controls now HELD). `layout/comparator/`'s LVS match, invalidated by that
   device-level change, is **fixed as of this pass** — issue #180 closed via
   PR #188 (merged 2026-09-06T12:27:03Z): the sub-block was re-drawn against
   the amended 11-device topology (a sixth `klt gen` block, `rstd`, for the
   new `M_RST_DIP`/`M_RST_DIN` CLK-gated PMOS precharge devices, plus
   `DIP`/`DIN` added to the floorplan/routing), and its own LVS **match** is
   re-established: 11/11 devices, 10/10 nets, 7/7 pins matched, both
   negative controls (device-parameter and topology corruption) still report
   mismatch as intended
   ([`layout/comparator/reports/20260906-113406-2d66a6a/record.md`](../../layout/comparator/reports/20260906-113406-2d66a6a/record.md)).
   `layout/sar-adc-top/` (which composes this sub-block) was re-verified
   against the updated geometry in the same PR — see the updated Item 1
   above for that record's citation and figures. A PEX re-run over the new
   geometry initially found the extracted-side gain sign-flipped vs. the
   schematic side for this topology, most likely a pick-off-timing
   calibration artifact from the pre-#175 topology; flagged as a distinct,
   non-gating finding and tracked as issue #187 — **since closed, this
   pass**, via PR #190 (merged 2026-09-06T15:29:27Z).

   **Update this pass (2026-09-06, issue #187 closed via PR #190)**: the
   root cause was confirmed exactly as hypothesized — the fixed pick-off
   instant (`PICKOFF_AT_NS=5.4ns`) was calibrated against the pre-#175
   topology's regeneration timing and was genuinely too early for the
   amended topology's *extracted* (parasitic-loaded) leg, whose real R/C on
   `DIP`/`DIN` and `OUTP`/`OUTN` measurably delays its regeneration onset
   relative to the ideal schematic leg
   ([`layout/comparator/reports/20260906-144802-eace0b6/record.md`](../../layout/comparator/reports/20260906-144802-eace0b6/record.md)).
   A corrected pick-off instant (`PICKOFF_NS=1.2ns` / `PICKOFF_AT_NS=6.3ns`,
   spot-checked at `ss/-40C` and `ff/125C`) was re-derived and applied to
   `testbench.spice`/`pex_request.json`/`run_pex.py`, and a fresh
   `run_pex.py --record` run reproduces AC3/AC4 with both legs now
   correctly signed and positive (schematic +22.7683 V/V, extracted
   +11.9740 V/V); the re-derived input-referred parasitic-driven offset
   estimate (−0.94872 mV) remains over an order of magnitude smaller than
   the device-mismatch-only offset distribution's mean/stdev, so the
   original "routing-driven offset is noise against device mismatch, not
   material" conclusion now rests on a validated, non-sign-flipped
   measurement instead of a timing artifact
   ([`layout/comparator/reports/20260906-152000-eace0b6/record.md`](../../layout/comparator/reports/20260906-152000-eace0b6/record.md),
   which supersedes the sign-flipped `20260906-101231-1250ff4` record —
   kept, untouched and append-only, as honest evidence of what that earlier
   run measured). A distinct, generic `klt pex` tool gap surfaced re-running
   the corrected timing (a relative `-o`/`--outdir` makes the extracted-side
   DUT-swap testbench's `.include` line unresolvable once `klt pex`'s
   internal `klt sim` call runs ngspice from its own per-corner working
   directory), filed at
   [klayout-tools#1525](https://github.com/2AMLogic/klayout-tools/issues/1525)
   per this repo's friction protocol and worked around locally with
   absolute paths. This finding remains non-gating — it does not bear on
   LVS/DRC cleanliness or on any spec row graded in §4.
4. **ENOB / INL-DNL target values are proposed, not ratified.**
   [DR-007](../../spec/decision-records/DR-007-revised-enob-inl-dnl-targets.md)
   proposes revised, evidence-derived candidates (ENOB > 7.5/8.0 bit,
   INL/DNL ≤ ±2.0 LSB) reading #29's own completed Monte Carlo campaign, but
   is `proposed`, awaiting operator ratification. Until it (or a superseding
   record) ratifies, §4's ENOB/INL-DNL rows stay informational, per
   `CLAUDE.md`'s "do not relax a spec line to make a result pass" rule —
   this document does not treat DR-007's candidate numbers as settled.

   **Update this pass (2026-09-06)**: DR-007's status was re-checked live —
   still `proposed`, still not ratified, so this item does not close. Two
   traceability defects in §4's rows were found and fixed, however:
   - The **ENOB row was one amendment stale**. It cited
     `sim/enob-estimate/records/20260828-005033-0c70212.md` (8.491/7.749
     bit), composed from the *pre*-DR-004-Amendment-A comparator-noise
     figure of 0.9591 mV rms — even though the comparator-noise row directly
     above it had already been updated to the amended 0.8643 mV rms figure.
     The machine-checked `docs/characterization-report.md` had already
     carried the re-composed 8.506/7.755 figures since issue #175's pass;
     §4 had not. No post-amendment record scored those figures against
     DR-007's *candidate* pair (the only candidate-scored record,
     `20260828-024246-f36913e.md`, is also pre-amendment), so this pass
     minted one —
     [`sim/enob-estimate/records/20260906-173830-6f04f59.md`](../../sim/enob-estimate/records/20260906-173830-6f04f59.md),
     a derived/composite re-scoring with no new ngspice run, per
     `sim/enob-estimate/run_enob.py`'s own `--target-baseline-bit`/
     `--target-stretch-bit` path — so §4's DR-007-candidate verdict now
     traces to current evidence instead of pre-amendment evidence.
   - The **ENOB row's verdict was mis-stated**. It headlined "DOES NOT MEET
     even the un-ratified DR-007 candidate", but DR-007's candidate pair is
     `> 7.5 bit` baseline / `> 8.0 bit` stretch, and both the old and the
     re-composed worst-case figures (7.749, now 7.755 bit) clear the > 7.5
     baseline — the shortfall is against the > 8.0 *stretch* only, exactly
     as the source records' own scoring tables report. Overstating a
     shortfall is as much a departure from the evidence as understating
     one; the row now states the baseline/stretch split explicitly rather
     than collapsing it.
   - The **INL/DNL row claimed no DR-007-candidate re-evaluation existed**
     ("not re-evaluated against DR-007's wider ±2.0 LSB candidate in this
     document"). One does:
     [`sim/cdac-array-transfer/records/20260828-022618-f36913e.md`](../../sim/cdac-array-transfer/records/20260828-022618-f36913e.md)
     re-parses the same 40 committed mismatch draws against the ±2.0 LSB
     candidate. It is now cited — with its own limitation stated rather
     than smoothed over: `klt yield` produced no report in that record's
     environment, so it establishes only that every sampled draw's worst
     case (max\|DNL\| = 1.9716 LSB, max\|INL\| = 1.3147 LSB) falls inside
     the candidate bound, **not** a machine-checked yield-fraction verdict
     against it. Unlike the ENOB estimate, this record is unaffected by
     DR-004 Amendment A (it composes no comparator term), so its numbers
     did not drift and no re-run was needed.

   Neither correction changes any met/unmet outcome in kind, and neither
   ratifies anything: DR-007's candidates remain candidates.

   **Update this pass (2026-09-18): this item's status claim is now
   machine-checked — for every decision record, not only DR-007.** "DR-007 is
   still `proposed`" is a volatile, present-tense fact about a file in this
   repository, and every pass that touched this item re-verified it by hand
   (the update above says so in as many words: "re-checked live"). That is the
   same hand re-read checks 9, 12, 13 and 14 each replaced elsewhere in this
   document. It is also the *earliest* signal of a ratification, which is why
   leaving it ungated mattered: this repo ratifies a decision record by the
   operator's approval of the PR that carries it (the standing policy
   `spec/target-spec.md`'s own "Numeric rows — RATIFIED 2026-08-19" section
   records), so the record's Status field moves **first** and
   `spec/target-spec.md` follows only when the spec table is updated too.
   Check 7 gates §4's Status column against `spec/target-spec.md`; between the
   record moving and the spec table following it, nothing gated anything.
   Check 15 of the [citation gate](check_proposal_citations.py) now recomputes
   each record's status from that record's own `- **Status**:` field, and
   grades the readout in both directions — a record with no line below fails
   as loudly as a line carrying the wrong word, so dropping the line for the
   record that just moved is not an escape (**decision-record status readout,
   machine-checked**):

   > **DR-001** (`spec/decision-records/DR-001-supply-flavor-scope.md`) is
   > **accepted**.
   > **DR-003** (`spec/decision-records/DR-003-numeric-spec-derivation.md`) is
   > **accepted**.
   > **DR-004**
   > (`spec/decision-records/DR-004-comparator-topology-and-noise-budget.md`)
   > is **proposed**.
   > **DR-004** (`spec/decision-records/DR-004-sampling-frontend-sizing.md`)
   > is **proposed**.
   > **DR-005** (`spec/decision-records/DR-005-cdac-array-design.md`) is
   > **proposed**.
   > **DR-006**
   > (`spec/decision-records/DR-006-sar-sequencer-bit-count-and-timing-budget.md`)
   > is **proposed**.
   > **DR-007**
   > (`spec/decision-records/DR-007-revised-enob-inl-dnl-targets.md`) is
   > **proposed**.
   > **DR-007**
   > (`spec/decision-records/DR-007-sampling-frontend-nwell-domains.md`) is
   > **proposed**.
   > **DR-008**
   > (`spec/decision-records/DR-008-cdac-top-level-switching-polarity.md`) is
   > **proposed**.
   > **DR-009**
   > (`spec/decision-records/DR-009-comparator-output-load-balance-and-half-lsb-offset.md`)
   > is **proposed**.
   > **DR-010**
   > (`spec/decision-records/DR-010-digital-supply-domain-partition.md`) is
   > **proposed**.
   > **DR-011**
   > (`spec/decision-records/DR-011-comparator-kickback-target-row.md`) is
   > **proposed**.
   > **DR-012** (`spec/decision-records/DR-012-analog-ground-pad.md`) is
   > **proposed**.
   > **DR-013** (`spec/decision-records/DR-013-analog-ground-mesh.md`) is
   > **proposed**.
   > **DR-014**
   > (`spec/decision-records/DR-014-comparator-kickback-mitigation-no-static-preamp.md`)
   > is **proposed**.
   > **DR-015**
   > (`spec/decision-records/DR-015-package-parasitic-assumption.md`) is
   > **proposed**.
   > **DR-016**
   > (`spec/decision-records/DR-016-kickback-headroom-neutral-mitigation-measurement.md`)
   > is **proposed**.
   > **DR-017**
   > (`spec/decision-records/DR-017-on-die-decoupling-budget.md`) is
   > **proposed**.
   > **DR-018**
   > (`spec/decision-records/DR-018-midscale-code-metastable-msb.md`) is
   > **proposed**.
   > **DR-019**
   > (`spec/decision-records/DR-019-cdac-unit-cap-grid-legal-plate-resize.md`)
   > is **proposed**.
   > **DR-020**
   > (`spec/decision-records/DR-020-comparator-offset-and-dead-band-spec-rows.md`)
   > is **proposed**.
   > **DR-021**
   > (`spec/decision-records/DR-021-near-full-scale-common-mode-droop-resolution.md`)
   > is **proposed**.
   > **DR-022**
   > (`spec/decision-records/DR-022-cdac-gain-error-specified-not-sized.md`)
   > is **accepted**.
   > **DR-023**
   > (`spec/decision-records/DR-023-full-conversion-transient-solver-policy.md`)
   > is **proposed**.
   > **DR-024**
   > (`spec/decision-records/DR-024-boost-well-tie-declaration.md`) is
   > **proposed**.
   > **DR-025**
   > (`spec/decision-records/DR-025-cdac-gain-error-closure-path.md`) is
   > **proposed**.
   > **DR-026**
   > (`spec/decision-records/DR-026-absolute-maximum-ratings.md`) is
   > **proposed**.
   > **DR-029**
   > (`spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md`)
   > is **proposed**.
   > **DR-030**
   > (`spec/decision-records/DR-030-cdac-mim-model-and-corners.md`) is
   > **proposed**.
   > **DR-031**
   > (`spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md`) is
   > **accepted**.
   > **DR-032**
   > (`spec/decision-records/DR-032-cdac-matching-floor-basis.md`) is
   > **proposed**.
   > **DR-033**
   > (`spec/decision-records/DR-033-corners-condition-on-every-graded-row.md`)
   > is **accepted**.
   > **DR-034**
   > (`spec/decision-records/DR-034-cdac-row-tolerance-decisions.md`) is
   > **proposed** (issue #1021: grading options for the ideal ADC LSB and
   > sampling capacitance).
   > **DR-035**
   > (`spec/decision-records/DR-035-historical-host-paths.md`) is **accepted**.
   > **DR-036**
   > (`spec/decision-records/DR-036-vref-delivery-budget.md`) is
   > **proposed** (issue #1021: draft `V_REF` delivery budget; no pass
   > condition applies until it is ratified).

   **Two facts that readout surfaces, which this item had not stated.** First,
   `spec/decision-records/` carries **two DR-004s** and **two DR-007s** — the
   comparator-topology record and a sampling-front-end sizing record share
   `DR-004`, and the revised-ENOB/INL-DNL record shares `DR-007` with an
   n-well-domains record. This document names decision records by bare number
   throughout ("DR-004 Amendment A", "DR-007's candidate pair", "per DR-006"),
   and a bare number is only unambiguous about *status* while every record
   sharing it agrees. Today they do — all four are `proposed` — so every bare
   reference in this document is correct as written, and nothing is re-worded
   on that account. The moment one of a colliding pair moves and the other does
   not, check 15 fails naming both files, rather than leaving this document
   asserting a status of "DR-007" that is true of only one of the two records
   that answer to the name. Second, the readout is the whole directory, so a
   decision record added by a future pass is discovered by the gate rather than
   remembered: `DR-008` and `DR-009` both post-date this item's original text
   and neither was mentioned here until now.

   **What check 15 deliberately does not cover**, stated rather than glossed:
   a bare `DR-<n>` naming no file in `spec/decision-records/` is not reported.
   Two such references are correct as written and would be broken by a
   stricter rule — §2.1's `DR-002` is a *tripwire clause* inside
   `spec/target-spec.md` rather than a record of its own, and §2.2's `DR-0005`
   is the port-parity sibling `gf180-sar-adc`'s record, explicitly named there
   as one this repo does **not** have. **No §4 row is re-graded by this
   check**: DR-007 is still `proposed`, the ENOB and INL/DNL rows are still
   *Informational only*, and this item does not close.

   **Update this pass (2026-09-26): the INL/DNL row's `klt yield` gap
   citation was one dependency-state behind, and its would-be successor
   turned out to be untracked.** This item's INL/DNL correction (above,
   2026-09-06) cited klayout-tools#1061 as "a known, already-filed packaging
   gap" without a closure check — that citation had not been re-verified
   live since it was written, unlike almost every other dependency this
   document tracks. Re-checked live this pass: `gh api
   repos/2AMLogic/klayout-tools/issues/1061` reports `state: CLOSED`,
   `state_reason: COMPLETED` (closed 2026-08-17, via #1078) — but #1078's own
   body marks its fix as *discoverability only* (`--help` text, docs
   callouts) and explicitly leaves "publish a prebuilt wheel" as the harder,
   deferred remediation. A `gh api search/issues` sweep for the wheel/native-
   extension ask surfaced a second, independent friction report on the exact
   same substantive point — klayout-tools#2466 (filed over a month later,
   explicitly distinguishing itself from #1061: "this report is not a re-file
   of that... the consequence #1061's second bullet... left open") — also
   `CLOSED`/`COMPLETED`, again via a documentation-only PR (#2474, a caveat
   sentence added to klayout-tools' own `design-evidence-tiers.md`), with the
   closing Curator's
   own scoping note again marking "publish a prebuilt wheel" deliberately out
   of scope. So the substantive ask — the actual reason `klt yield` cannot
   run from a published or git-pinned install, which is what this row's gap
   is about — has been raised and closed twice without ever being attempted,
   and as of this pass was untracked by any *open* issue at all. Filed fresh,
   kept generic per this repo's own friction protocol (`CLAUDE.md`):
   [`klayout-tools#2531`](https://github.com/2AMLogic/klayout-tools/issues/2531).
   **No §4 verdict moves**: the underlying capability gap is unchanged —
   `klt yield` still cannot produce a report for the cited record's
   environment either way — only the citation chain is corrected, in both
   §4's INL/DNL row and this item's own text above.

   **Update (2026-12-03, issue #121): post-September reconciliation of DR-019
   re-runs, `klt-yield-native` wheel publication, committed n=40 yield
   envelopes, and open linearity tracks.** Every citation above stopped in
   September 2026, before DR-019, the `klt-yield-native` PyPI release, and
   issues #587, #625, #803, #912, and #1015 landed:
   - **ENOB evidence progression**: DR-019 (#498, 2026-10-01) re-composed the
     behavioral-accelerated estimate on the grid-legal `1.9000 µm` plate
     (`C_u = 8.664 fF`, `20261001-124049-5207381.md`), moving mean-case ENOB
     `8.506 → 8.507 bit` with worst-case unchanged at `7.755 bit`
     ([`sim/enob-estimate/records/20261001-141249-7487784.md`](../../sim/enob-estimate/records/20261001-141249-7487784.md),
     replacing `20260925-090023-c3a6872.md`, which had itself re-run
     `20260906-173830-6f04f59.md` when #405 minted `records/LATEST`). Issue
     #587 (PR #589, 2026-10-08) then superseded that two-point aggregate set
     with
     [`sim/enob-estimate/records/20261008-233032-8bc3d1f.md`](../../sim/enob-estimate/records/20261008-233032-8bc3d1f.md)
     (current `sim/enob-estimate/records/LATEST`): 40 per-draw conditional
     analytical ENOB estimates derived from `20261001-124049-5207381`'s
     committed logs (per-draw min `7.755`, mean `8.531`, max `9.101` bit;
     mean-case / worst-case headline values `8.507 / 7.755` bit — correcting
     §4's Source cell, which previously wrote `8.506 / 7.755`). Separately,
     `docs/characterization-report.md` deliberately still pins the pre-DR-019
     `20260906-082749-7724af3.md` (`8.506 / 7.755` bit against the original
     `> 9.0 / > 9.5` DRAFT row, per issue #505) so both statistical rows of
     that report stay graded against the pre-DR-007 baseline until DR-007
     ratifies or is superseded. On the dynamic side, issue #638's DR-023
     reference coherent-sine capture
     ([`sim/full-conversion-transient/records/20261011-110009-320dbc6.md`](../../sim/full-conversion-transient/records/20261011-110009-320dbc6.md),
     `tt`/27 °C/1.8 V, `N=32`, bin 7, `0.25·V_REF` / `−12 dBFS`, no noise
     sources, `reltol-gear` on `ngspice-47`) measures SNDR `52.00 dB` / ENOB
     `8.345 bit` / SFDR `54.98 dB` vs. `50.89 dB` / `8.161 bit` for the ideal
     quantizer on that plan — single-corner, no-noise, informational only.
   - **Resolution of `klayout-tools#2531` and `klt_yield_native` wheel
     availability**: [`klayout-tools#2531`](https://github.com/2AMLogic/klayout-tools/issues/2531)
     closed `completed` on 2026-10-03 after the 2026-10-02 operator ruling to
     publish prebuilt `klt-yield-native` wheels and expose a `yield` extra on
     `klayout-tools`; follow-up
     [`klayout-tools#2900`](https://github.com/2AMLogic/klayout-tools/issues/2900)
     closed `completed` on 2026-10-29, and `klt-yield-native 0.1.0` published
     to PyPI on 2026-11-05. `sim/yield-requirements.txt`
     (`klayout-tools[yield]==0.8.0`, added in #625 / PR #626 on 2026-10-10 and
     bumped to `0.8.0` in PR #728 on 2026-10-27) now resolves cleanly.
   - **Both freshness-pinnable n=40 `klt yield` envelopes are now minted and
     cited in `signoff/block-manifest.json` (`6.analog`)**:
     - *ENOB* (#803 / PR #808, 2026-11-06):
       [`sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json`](../../sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json)
       (minted from the committed `.samples.json` against DR-007's unratified
       `min 7.5 bit`, `target_yield 0.99` candidate; `klt 0.8.0` /
       `klt-yield-native 0.1.0`) reports n=40, empirical yield `1.0000`
       `[0.9119, 1.0000]` (95% Clopper–Pearson CI), sample stddev `0.316` bit,
       Anderson–Darling `A2* = 0.1758 ≤ 0.787` (consistent with normal),
       `Cpk = 1.086`, `sigma_to_spec = 3.258`, and `status: "fail"` with
       `sample_size.verdict = "insufficient"` (`required_n_for_target = 368` to
       claim `0.99` at 95% confidence, `required_n = 183` for `±0.01`
       half-width; no negative control declared).
     - *INL / DNL* (#498 → #912 / PR #938, 2026-11-15):
       [`sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md`](../../sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md)
       (`Supersedes: 20261001-124049-5207381`, re-parsing the identical
       committed DR-019 `1.9000 µm` N=40 logs with no new ngspice run; now
       pinned by `docs/characterization-report.md` and cited in §4's `INL / DNL`
       row until #811's 2026-12-28 replay `20261228-204819-976fcee7` superseded it) and
       [`sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json`](../../sim/cdac-array-transfer/yield-reports/20261115-014818-7adcfe77.json)
       (against the original `≤ ±1.0 LSB`, `target_yield 0.99` DRAFT bound;
       `klt 0.8.0` / `klt-yield-native 0.1.0`) report `dnl_max_lsb` mean
       `0.7828` / max `1.9716` LSB, empirical yield `0.8250 [0.6722, 0.9266]`,
       `Cpk = 0.2321` (Anderson–Darling `A2* = 0.9110 > 0.787`, rejected), and
       `inl_max_lsb` mean `0.7184` / max `1.3147` LSB, empirical yield
       `0.9250 [0.7961, 0.9843]`, `Cpk = 0.4501` (`A2* = 0.3007`, consistent),
       both `status: "fail"` / `insufficient` (`required_n_for_target = null`
       because observed pass rates fall below `0.99`; no negative control
       declared). Note on stdev convention: the yield envelope reports sample
       stdev `n−1` (`0.3120` DNL / `0.2085` INL LSB) while the record's own
       Positive-control / distribution tables report population stdev `n`
       (`0.3080` / `0.2059` LSB) over the same 40 draws.
     - *Sign-off manifest* (#1015 / PR #1019, 2026-11-20):
       `signoff/block-manifest.json` declares `enob` and `inl_dnl`
       (`ratified: false`) plus `comparator_offset` (declared gap per DR-020)
       under `spec_rows."6.analog"` and cites both envelopes (`t1-report.json`
       grades `6 analog` `unmet` / `check_failed`; see §7 Item 10).
   - **What remains open**: DR-007 is still `proposed` (check 15 above), so
     both §4 rows remain *Informational only* and no verdict moves. No
     `±2.0 LSB` DR-007-candidate `klt yield` envelope has been minted on the
     DR-019 draws (`20260828-022618-f36913e.md` remains a pre-DR-019 re-parse
     without a JSON envelope) — now an unrun re-mint rather than an unavailable
     wheel, and `N=40` cannot claim `0.99` yield at 95% confidence regardless.
     On DR-007's deferred redesign alternative (achieving `≤ ±1 LSB` at `0.99`
     yield rather than relaxing the target), issues #1016 (CDAC linearity
     redesign), #1031/#1032 (carry-through and `N ≥ 368` fleet MC campaign,
     blocked), and #1118 (CDAC MC deck `mult=` bit-weighting audit) remain
     open.

    **Update (2026-12-04, issue #121): the operator decision this item
    waits on now has a tracker, #1201.** This item has said since it was
    written that DR-007 awaits operator ratification, and until this update
    named no issue where that decision is queued.
    [#1201](https://github.com/2AMLogic/sky130-sar-adc/issues/1201), "Decide
    the DR-007 converter ENOB and linearity targets", was filed
    2026-12-03T20:49:46Z, ten hours after the last change to this item
    (`1b350347d`, 2026-12-03T10:42:02Z). Read live on 2026-12-04: open, its
    only label `loom:operator`, and no comment since filing. It is an
    operator-decision record asking "What performance targets should DR-007
    carry forward for converter ENOB and INL/DNL?", with three ranked
    options: "Keep the candidates in draft pending converter measurements"
    (recommended), "Retain the earlier >9-bit and ±1 LSB design goals", or
    "Accept the relaxed candidates as product targets". **This document
    makes none of those calls.** Until the operator does, §4's ENOB and
    INL/DNL rows stay *Informational only*, DR-007 stays `proposed` (check
    15 above), no verdict moves, and this item does not close.

    **Where #1201 points, and what is not on this tree.** Its first
    `context_link` is the market-key review comment posted on PR #1121
    at 2026-12-03T20:37:32Z
    ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7391532376)),
    whose first finding asks to "Route DR-007 to `loom:operator` and keep
    its performance disposition separate from acceptance of the deck
    correction". PR #1121 ("fix(cdac): correct Monte Carlo bit weighting and
    verify the single-array campaign inputs (DR-028)", on branch
    `feature/issue-1118`) is open and not merged: on 2026-12-04 it carries
    `loom:pr` and `loom:blocked`, and its head is `7fdeaaf2`. `DR-028` is on
    that branch and not on `main`. This tree's `spec/decision-records/`
    holds no `DR-028` file, so the decision-record status readout above is
    complete as it stands. At that head the PR's diff to this document adds
    `DR-028` to that readout and changes §4's ENOB and INL / DNL rows and
    this item, among other passages. **This document does not anticipate
    it**: those rows and the trail above state `main` as of this pass.
    #1201's own context describes the evidence in its own words, "The
    composite ENOB and linearity evidence uses a legacy per-code CDAC
    simulation", and says of the planned campaign it attributes to DR-028
    that it "cannot establish converter SINAD, full-transfer linearity or no
    missing codes". Those are the issue's statements, recorded here with
    their source and not adopted as findings of this document.
5. **Differential-reference vs. single "bandgap reference" slot mismatch**
   (§2.2). This design's `VREFP`/`VREFN` pair does not map cleanly onto a
   single bias/bandgap-reference budget line the way the port-parity
   sibling `gf180-sar-adc`'s single-ended `V_REF` does. Genuinely new,
   surfaced by writing this document — not previously tracked. Whether this
   is resolvable (harness-supplied differential pair) or needs a small
   on-chip single-to-differential conversion is unresolved and is not
   guessed at here; it should be revisited once `rules-4.html` states the
   real slot categories.

   **Update (2026-12-03, §2.2.5).** `rules-4.html` has published and lists
   one "bandgap-referenced bias voltage". The only reference specification
   on the six pages the fourth pass fetched is the FAQ's, a single
   programmable voltage described for the IHP run, with optional
   self-biasing suggested for blocks that depend on references. §5 specifies
   0 V for the negative reference on the bench. The eight simulation campaigns
   use nominal reference-source settings of the corner supply and 0 V. The
   [#841 deck](../../sim/reference-drive-budget/corners/20261113-113808-6b72b9f3/tb.spice)
   applies those voltages at `VREFP_DRV` and `VREFN_DRV` and connects each
   source to its ADC pad through `r_ref`. At TT, 27 °C and 1.80 V, with
   3,200 Ω on each pad, the [simulation record](../../sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md)
   reports +6.494 µA average current through the negative-reference source.
   The first input produces code 218, up from 214 in the same corner’s
   0 Ω control. Whether a single harness bias can supply `VREFP` with
   `VREFN` on the ground return remains open in item 11(a) (#836).
6. **`VCM` drive-impedance/decoupling budget: as of this pass, quantified at
   every ratified corner on all four legs (bare `R_source` and `C_decouple`,
   each at both the worst-case and legacy windows) — the "still
   single-corner-only" gap this item tracked is now closed; the item stays
   open only because no on-chip `VCM` buffer/reference network exists yet
   for this budget to size.**
   A single-corner (`tt`/27 °C/1.8 V) sweep against the unmodified sampling
   front-end DUT
   ([`sim/vcm-drive-budget/records/20260905-201703-f012255.md`](../../sim/vcm-drive-budget/records/20260905-201703-f012255.md))
   replaces `VCM`'s ideal source with a series `R_source` (plus optional
   on-die `C_decouple`) and measures the resulting differential sampled-value
   error at the end of the SAMPLE window, at the DR-006-derived worst-case
   acquisition window (83.333 ns, `f_clk` = 12 MHz) and this repo's
   pre-existing 400 ns testbench convention:
   - Worst-case (83.3 ns) window: bare (undecoupled) `R_source` budget is
     ≤ 10 kΩ for ≤ 1 provisional LSB of differential error, ≤ 100 Ω for
     ≤ 0.1 LSB, **at the `tt`/27 °C/1.8 V point only** (see the full-grid
     update below for how this holds across the ratified PVT grid).
   - **Counterintuitive finding, stated plainly rather than smoothed over**:
     the *longer* 400 ns legacy window is the more demanding case for this
     mechanism, not the shorter DR-006 window — the smallest nonzero
     `R_source` tested (10 kΩ) already exceeds 1 LSB of error at 400 ns
     (−4.229 mV) versus 83.3 ns (−2.331 mV) at the same resistance. A longer
     acquisition window lets more net charge flow from `VCM` through
     `R_source` into the sampled network, so — for this particular error
     mechanism — a shorter window is *not* automatically the worst case, the
     opposite of the usual incomplete-settling assumption. This means any
     future full-PVT campaign for this budget must sweep both ends of the
     provisional sample-rate range, not just the fastest clock.
   - At a marginal `R_source` = 30 kΩ (worst-case window), a decoupling
     capacitor ≥ 100 pF at the on-die `VCM` node recovers the differential
     error to ≤ 1 provisional LSB. (The `≥` is too generous — see the
     full-grid `C_decouple` update below, which reproduces this same sweep
     and finds the next swept point up, 1000 pF, already back outside
     1 LSB at this corner.)
   - This is a first-pass, single-corner budget, not a fabrication-ready
     spec: switch `R_on` (which sets the effective time constant this
     mechanism depends on) varies materially with process/temperature, so a
     full PVT sweep of this same budget is still open (same class of gap as
     #28's corner campaigns for the rest of this sub-block). It also does not
     establish what `R_source`/`C_decouple` an actual on-chip `VCM`
     buffer or off-chip reference network would present — no such buffer
     exists in this design yet. What it newly establishes is the *target*
     such a (not-yet-designed) block would need to meet.

   **Update this pass (2026-09-07): the bare (undecoupled) `R_source` budget
   at the worst-case (83.333 ns) window was taken to the full ratified PVT
   grid** — the same 9-point one-at-a-time (OAT) sweep (process
   `{ff, fs, sf, ss, tt}` × temperature `{−40, 27, 125} °C` × supply
   `{1.62, 1.8, 1.98} V`) every other mechanism in this section now uses —
   added to `sim/vcm-drive-budget/run_vcm_drive_budget.py` as a new
   `--corners` mode alongside the existing single-corner default
   ([`sim/vcm-drive-budget/records/20260907-052526-f589273.md`](../../sim/vcm-drive-budget/records/20260907-052526-f589273.md)).
   Scope is deliberately narrower than the single-corner pass above: only
   the bare (undecoupled) `R_source` sweep at the worst-case window is
   repeated per corner; the legacy (400 ns) window and the `C_decouple`
   sweep remain single-corner (`tt`/27 °C/1.8 V) only, deferred to a future
   pass. **This is the opposite outcome from the CDAC-settling, comparator,
   and sequencer mechanisms above (§7 Item 2), whose single-corner margins
   all held up as PVT-complete comfortably — here the single-corner figure
   under-states the real worst case**: the `tt`/27 °C/1.8 V point in the
   grid reproduces the single-corner record's own ≤ 10 kΩ figure exactly,
   but the binding corners across the full grid — `fs_27c_1.80v` and
   `tt_27c_1.62v`, tied — are ≤ 1 kΩ, **10× tighter**. The loosest corners
   — `ss_27c_1.80v` and `tt_-40c_1.80v`, tied — are ≤ 30 kΩ, so the bare
   1-LSB budget spans a full **30× across the ratified grid**, confirming
   the single-corner caveat ("switch `R_on` varies materially with
   process/temperature") was not overstated: this budget is genuinely far
   from corner-invariant. A future on-chip `VCM` buffer or off-chip
   reference network sized only against the `tt`/27 °C/1.8 V figure would
   under-budget the real worst-case corner by an order of magnitude. This
   does not violate any ratified spec row — `spec/target-spec.md` is
   entirely DRAFT, and no on-chip `VCM` buffer exists yet to size against
   this budget in the first place — but it sharpens, not merely narrows,
   the open item: any future full-PVT pass over the legacy (400 ns) window
   (already shown, single-corner, to be the *more* demanding case for this
   mechanism than the worst-case window) is a natural, and now higher-
   priority, next step.

   **Update this pass (2026-09-07, second full-grid campaign): the legacy
   (400 ns) window's own bare `R_source` budget was also taken to the full
   ratified PVT grid** — closing the "higher-priority next step" flagged
   immediately above, via a new `--window legacy` option added to the same
   `--corners` mode
   ([`sim/vcm-drive-budget/records/20260907-090200-7768162.md`](../../sim/vcm-drive-budget/records/20260907-090200-7768162.md)).
   Scope matches the worst-case-window full-grid pass above: only the bare
   (undecoupled) `R_source` sweep is repeated per corner, over the legacy
   window's own reduced 3-point sweep list (`{0, 10, 100} kΩ`, the same
   reduced-runtime subset the single-corner record already used for this
   window, since the legacy window's tran runs cover ~5× more simulated
   time per point than the worst-case window's); the `C_decouple` sweep
   remains single-corner (`tt`/27 °C/1.8 V) only.

   **Result, stated plainly rather than smoothed over — the legacy window's
   own single-corner finding of "no positive budget found" (both records
   print that cell as a budget of `<= 0`) is itself corner-dependent, not a
   uniform floor**: 4 of the 9 ratified corners
   (`tt_27c_1.80v`, `fs_27c_1.80v`, `tt_125c_1.80v`, `tt_27c_1.62v`)
   reproduce that same outcome — neither of the two nonzero resistances
   this window sweeps (10 kΩ and 100 kΩ) stayed inside 1 LSB there, so what
   the cell records is that no swept nonzero value passed, not a measured
   budget of 0 Ω; the smallest nonzero value swept at this window is 10 kΩ,
   so where the real limit sits below that is not resolved by this sweep —
   but the remaining 5 corners recover a positive budget:
   `ss_27c_1.80v` and `ff_27c_1.80v` at ≤ 10 kΩ, and
   `sf_27c_1.80v`, `tt_-40c_1.80v`, and `tt_27c_1.98v` at ≤ 100 kΩ
   (right-censored — every value up to the largest swept stayed under
   threshold, so the true budget for those three corners is ≥ 100 kΩ, not
   necessarily equal to it). **This is the opposite shape from the
   worst-case-window full-grid finding above**: there, the single-corner
   `tt`/27 °C/1.8 V point was the LOOSEST corner and the full grid tightened
   it by 10×; here, the single-corner `tt`/27 °C/1.8 V point is one of the
   TIGHTEST (worst) corners, tied with three others at that
   no-budget-found floor, while a different subset of the grid (the `sf`
   process corner, cold temperature, and high supply) recovers substantial
   margin instead.
   Because `tt`/27 °C/1.8 V happens to already sit at the binding floor for
   this window, a future on-chip `VCM` buffer or off-chip reference network
   sized only against that single point would, for the legacy window
   specifically, not under-budget the true worst case — but this is
   coincidental to this window's own corner shape, not a general property:
   a design sized against a *different* single corner (e.g. `sf`'s own
   generous 100 kΩ headroom) would badly under-budget the four corners
   where no swept nonzero resistance passed. This sharpens, rather than
   merely confirms, the open item: this budget is genuinely non-monotonic
   across the grid at the legacy window,
   not simply "the same everywhere" or "worse everywhere" as either
   window's own single-corner record alone could have shown — any eventual
   buffer/reference-network sizing must be checked against the full grid,
   not any single assumed-representative corner. With both full-PVT-grid
   `R_source` sweeps now complete, the only remaining single-corner-only
   leg of this budget is the `C_decouple` sweep (both windows).

   **Update (2026-11-13, issue #880).** The result paragraph above
   previously narrated those four corners as a measured budget of "≤ 0 Ω
   (zero margin)". That phrasing came from the pre-#874 `find_budget()`,
   which included the sweep's own `R_source = 0` control row among the
   candidates; because every other row's error is referenced to that row,
   its own error is identically zero by construction and it passed every
   tier, so "no swept nonzero value worked" was reported as a budget of
   `<= 0`. PR #876 (issue #874) excludes the control row, and the same data
   now reports "none found". The restatement above changes the wording, not
   the measurement:
   [`sim/vcm-drive-budget/records/20260907-090200-7768162.md`](../../sim/vcm-drive-budget/records/20260907-090200-7768162.md)
   is unedited — `sim/` records are append-only — and its table still reads
   `<= 0` at those four corners (and at eight of nine for the 0.1-LSB
   tier). The single-corner bullet near the top of this item needed no
   restatement: it already says "the smallest nonzero `R_source` tested
   (10 kΩ) already exceeds 1 LSB of error at 400 ns", which is the same
   reading of the same cell.

   **Update this pass (2026-09-07, third full-grid campaign): the
   `C_decouple` sweep at the worst-case (83.333 ns) window was also taken
   to the full ratified PVT grid** — closing that leg at this window, via a
   new `--sweep decouple` option on the same `--corners` mode
   ([`sim/vcm-drive-budget/records/20260907-104958-a546200.md`](../../sim/vcm-drive-budget/records/20260907-104958-a546200.md)).
   Scope note that matters for reading the numbers: unlike the two bare
   `R_source` full-grid passes, **each corner here is decoupled against its
   OWN marginal `R_source`**, re-derived from that same corner's own bare
   sweep in the same invocation rather than borrowed from the
   `tt`/27 °C/1.8 V point — the bare budget was already shown above to span
   30× across this grid, so a single borrowed resistance would not be the
   marginal case at most corners. Those re-derived marginal resistances
   reproduce the bare full-grid campaign's own per-corner shape
   (3 kΩ at the two tightest corners `fs_27c_1.80v`/`tt_27c_1.62v`, 100 kΩ
   at the loosest `tt_-40c_1.80v`), so the two campaigns are consistent, not
   competing.

   **Result: at every one of the 9 ratified corners, decoupling alone does
   bring the differential error back inside 1 provisional LSB — but the
   capacitance required is not corner-invariant, and the error is not
   monotonic in `C_decouple`.** The working values found span three orders
   of magnitude: 1 pF at `ss_27c_1.80v` and `tt_-40c_1.80v`, 10 pF at
   `fs_27c_1.80v`/`tt_125c_1.80v`/`tt_27c_1.62v`, 100 pF at
   `tt_27c_1.80v`/`ff_27c_1.80v`/`tt_27c_1.98v`, and 1000 pF
   (right-censored — every swept value stayed under threshold) at
   `sf_27c_1.80v`. The `tt`/27 °C/1.8 V point reports ≤ 100 pF, and its
   whole swept row set is numerically identical to the single-corner
   record's own `C_decouple` table (same `R_source` = 30 kΩ, same five
   points, same values to the digit) — the two records reproduce each other
   rather than merely agreeing in verdict. **One correction that falls out
   of that comparison**: the third bullet above restates the single-corner
   record's own "a decoupling capacitor ≥ 100 pF … recovers the
   differential error to ≤ 1 provisional LSB" phrasing, and the `≥` is
   slightly too generous — at that very corner the next swept point up,
   1000 pF, is already back *outside* 1 LSB (−1.0271 LSB). Read that bullet
   as "100 pF, the largest swept value that works", not as an open-ended
   floor. **Stated plainly rather than smoothed over**:
   because the single-corner record already established that this error is
   *not* monotonic in `C_decouple` (a larger cap lengthens the same node's
   settling time constant as much as it stiffens its DC impedance), each
   per-corner figure names a value already confirmed to work at that
   corner's own marginal `R_source`, **not** a floor above which every
   larger value also works — the full-grid data shows this directly, e.g.
   at `ss_27c_1.80v` the 1 pF point is inside 1 LSB while 10 / 100 / 1000 pF
   are all outside it. A future on-chip `VCM` buffer or off-chip reference
   network therefore cannot be sized by picking the largest number in this
   table and assuming it covers every corner; the sizing has to be checked
   per corner, against both axes. This does not violate any ratified spec
   row (`spec/target-spec.md` is entirely DRAFT, and no such buffer exists
   yet to size), and it does not close this open item: **the legacy (400 ns)
   window's own `C_decouple` sweep is now the sole remaining
   single-corner-only leg of this budget**, and the legacy window was
   already shown, single-corner, to be the *more* demanding case for this
   mechanism — so that pass is the natural next step, on the same
   one-window-per-pass precedent the two bare `R_source` full-grid passes
   established.

   **Update (2026-11-13, issue #880): the "every one of the 9 ratified
   corners" count above survives the post-#874 rescue convention, and is
   restated here with its derivation.** PR #876 (issue #874) stopped
   counting a corner whose marginal `R_source` is `marginal_r_source()`'s
   fallback — the top of the bare sweep, returned when no swept resistance
   at that corner exceeds 1 provisional LSB — as rescued: that corner's
   `C_decouple` sweep ran against a resistance that was already passing
   bare, so it had nothing to rescue and belongs on neither side of the
   verdict. Derivation, read off the committed tables rather than re-run:
   in
   [`sim/vcm-drive-budget/records/20260907-104958-a546200.md`](../../sim/vcm-drive-budget/records/20260907-104958-a546200.md)
   eight of the nine corners carry a marginal `R_source` of 3 kΩ–30 kΩ,
   below the 100 kΩ top of this window's bare sweep, and a value below the
   top can only come from a swept point that actually failed. The ninth,
   `tt_-40c_1.80v`, sits at 100 kΩ, which is also the fallback's value; the
   companion bare record for the same window, DUT netlist sha256 and sweep
   list,
   [`sim/vcm-drive-budget/records/20260907-052526-f589273.md`](../../sim/vcm-drive-budget/records/20260907-052526-f589273.md),
   reports it at ≤ 30 kΩ rather than right-censored, so 100 kΩ did exceed
   1 LSB there and that marginal is genuine too. All 9 corners therefore
   needed rescuing, and all 9 have a 1-LSB `C_decouple` budget at a nonzero
   swept value — so the count over the corners the new convention counts is
   9 of 9, with no corner left out as having nothing to rescue. The record
   itself is unedited (`sim/` records are append-only).

   **Update this pass (2026-09-08): the legacy (400 ns) window's own
   `C_decouple` sweep was also taken to the full ratified PVT grid** —
   closing the "sole remaining single-corner-only leg" flagged immediately
   above, via `--corners --window legacy --sweep decouple`, the same option
   combination the worst-case-window `C_decouple` campaign already
   established
   ([`sim/vcm-drive-budget/records/20260908-021006-f48a228.md`](../../sim/vcm-drive-budget/records/20260908-021006-f48a228.md)).
   Scope matches that precedent exactly: each of the 9 ratified corners is
   decoupled against its OWN marginal `R_source`, re-derived from that
   corner's own bare legacy-window sweep in the same invocation (reproducing
   the legacy-window bare-`R_source` full-grid campaign's own per-corner
   shape: 10 kΩ at four corners, 100 kΩ at the other five) — never a value
   borrowed from the `tt`/27 °C/1.8 V point. **Result: 6 of the 9 ratified
   corners had a bare legacy-window sweep that actually exceeded
   1 provisional LSB, and decoupling alone brings all 6 of those back
   inside it.** The other 3 — `sf_27c_1.80v`, `tt_-40c_1.80v` and
   `tt_27c_1.98v` — had nothing to rescue: their marginal `R_source` is
   the 100 kΩ sweep ceiling `marginal_r_source()` falls back to when no
   swept resistance fails, and the legacy-window bare record reports those
   same three right-censored at ≤ 100 kΩ, so their `C_decouple` sweep ran
   against a resistance that was already passing bare (derivation in the
   dated update below). The 6 that did need rescuing include all four
   corners this item's own legacy-window bare-`R_source` pass left with no
   positive budget — a decoupling capacitor does rescue every one of those
   four when sized per-corner.
   The working values span three orders of magnitude across the grid
   (1 pF at `ss_27c_1.80v`, 10 pF at `ff_27c_1.80v`/`fs_27c_1.80v`/
   `tt_125c_1.80v`/`tt_27c_1.62v`, 100 pF at `tt_27c_1.80v`, 1000 pF,
   right-censored, at the remaining three: `sf_27c_1.80v`/`tt_-40c_1.80v`/
   `tt_27c_1.98v` — the same three that had nothing to rescue, so their
   entries bound the error with decoupling added rather than record a
   rescue), the same
   non-corner-invariant, non-monotonic-in-`C_decouple` shape the
   worst-case-window campaign already established — so, as with that
   campaign, no single capacitor value read off this table covers every
   corner; sizing still has to be checked per corner, against both axes.
   **With all four legs of this budget (bare `R_source` and `C_decouple`,
   each at both windows) now PVT-complete, this open item is no longer
   gated on corner coverage** — it stays open only because no on-chip `VCM`
   buffer or off-chip reference network exists yet in this design to size
   against the target these four campaigns jointly establish (§2.2).

   **Update (2026-11-13, issue #880): the result sentence above is restated
   from "all 9/9 ratified corners" to 6 of 6.** It previously read
   "decoupling alone brings the differential error inside 1 provisional LSB
   at all 9/9 ratified corners at this window too … a decoupling capacitor
   rescues every one of those corners". PR #876 (issue #874) stopped
   counting a corner whose marginal `R_source` is `marginal_r_source()`'s
   fallback — the top of the bare sweep, returned when no swept resistance
   at that corner exceeds 1 provisional LSB — as rescued, because that
   corner's `C_decouple` sweep ran against a resistance that was not
   failing on its own. Derivation, read off the committed tables rather
   than re-run: in
   [`sim/vcm-drive-budget/records/20260908-021006-f48a228.md`](../../sim/vcm-drive-budget/records/20260908-021006-f48a228.md)
   the marginal `R_source` is 10 kΩ at `tt_27c_1.80v`, `fs_27c_1.80v`,
   `tt_125c_1.80v` and `tt_27c_1.62v`, and 100 kΩ at the other five. This
   window sweeps only `{0, 10, 100} kΩ`, so a marginal of 10 kΩ can only
   come from a swept point that failed: those four needed rescuing. For the
   five at 100 kΩ — the fallback's own value — the companion bare record
   for the same window, DUT netlist sha256 and sweep list,
   [`sim/vcm-drive-budget/records/20260907-090200-7768162.md`](../../sim/vcm-drive-budget/records/20260907-090200-7768162.md),
   separates them: it reports `ss_27c_1.80v` and `ff_27c_1.80v` at a 1-LSB
   budget of ≤ 10 kΩ, i.e. 100 kΩ did exceed 1 LSB there, so those two are
   genuine marginals; it reports `sf_27c_1.80v`, `tt_-40c_1.80v` and
   `tt_27c_1.98v` right-censored at ≤ 100 kΩ, i.e. no swept resistance
   failed, so those three are the fallback and had nothing to rescue. That
   leaves 6 corners the rescue claim can be about, and each of the 6 has a
   1-LSB `C_decouple` budget at a nonzero swept value (100 pF at
   `tt_27c_1.80v`, 1 pF at `ss_27c_1.80v`, 10 pF at `ff_27c_1.80v`,
   `fs_27c_1.80v`, `tt_125c_1.80v` and `tt_27c_1.62v`) — 6 of 6 rescued.
   The record itself is unedited (`sim/` records are append-only) and its
   own result section still carries the "9 of 9 ratified corners"
   sentence.

   No claim here is graded against a ratified spec row (`spec/target-spec.md`
   is entirely DRAFT, #1/#27; the DR-006 acquisition window is itself
   downstream of the DRAFT sample-rate row, Item 2 above).

   **Update this pass (2026-09-15): every figure above was measured against
   the pre-issue-#236 sampling front end and is now superseded.** Issue #236
   (§4/§7 Item 2, PR #246) moved the bootstrap precharge PFET `Sa`'s gate
   from `SAMPLE` to `G_{p,n}` and widened `Cmswn`/`Cmswp` from `W=1 µm` to
   `W=16 µm` — both devices this budget's own harness drives current
   through, so every number above (the 30× corner spread, the 4/9
   legacy-window corners with no positive bare budget, the per-corner
   marginal-`R_source` values feeding the `C_decouple` tables) was
   measured against a netlist this design no longer uses. Follow-up issues #245 and #248 (PRs #249 and
   #250, both merged 2026-09-08) re-ran all four legs — bare `R_source` and
   `C_decouple`, at both the worst-case and legacy windows — against the
   post-#236 DUT fragment, plus the single-corner seed:
   - Single-corner (`tt`/27 °C/1.8 V) re-derivation:
     [`sim/vcm-drive-budget/records/20260908-074408-80df05e.md`](../../sim/vcm-drive-budget/records/20260908-074408-80df05e.md)
     (supersedes `20260905-201703-f012255.md`).
   - Full-grid bare `R_source`, worst-case window:
     [`sim/vcm-drive-budget/records/20260908-100413-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-100413-f3e2914.md)
     (supersedes `20260907-052526-f589273.md`).
   - Full-grid bare `R_source`, legacy window:
     [`sim/vcm-drive-budget/records/20260908-101358-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-101358-f3e2914.md)
     (supersedes `20260907-090200-7768162.md`).
   - Full-grid `C_decouple`, worst-case window:
     [`sim/vcm-drive-budget/records/20260908-113002-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-113002-f3e2914.md)
     (supersedes `20260907-104958-a546200.md`).
   - Full-grid `C_decouple`, legacy window:
     [`sim/vcm-drive-budget/records/20260908-115336-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-115336-f3e2914.md)
     (supersedes `20260908-021006-f48a228.md`).

   **The post-#236 result is a materially different, and looser, budget —
   stated plainly rather than smoothed over**: at every one of the 9
   ratified corners, both windows, the bare `R_source` budget now comes back
   right-censored at ≤ 100 kΩ for both the 1-LSB and 0.1-LSB thresholds (a
   flat 1.0× worst-to-best spread — the pre-#236 30× corner spread and the
   legacy window's 4-of-9 corners with no positive bare budget are both
   gone), and the
   `C_decouple` budget comes back right-censored at ≤ 1000 pF at all 9
   corners, both windows (up from the pre-#236 three-orders-of-magnitude
   spread, 1 pF–1000 pF). Every swept value in the current sweep lists stays
   inside the 1-LSB bound at every corner, so these are right-censored
   floors, not exact budgets — the true headroom is `>= these values`,
   consistent with (not contradicting) the earlier finding that a wider
   `Cmsw` was the fix for the sampling acquisition-window bottleneck this
   same issue (#236) closed. This does not change the open item itself (no
   on-chip `VCM` buffer or off-chip reference network exists yet to size
   against this target) but it does mean a future buffer sized against the
   pre-#236 numbers above would have been needlessly over-specified — any
   such sizing work should read the post-#236 records (superseded on the
   four full-grid legs by issue #881's 2026-11-13 `klt sim` records below),
   not the pre-#236 ones this item's own body still narrates in detail (kept,
   per `CLAUDE.md`'s append-only evidence convention, as the historical
   record of the pre-#236 finding — not as the current budget).

   **Update (2026-11-13, issue #880): the two September 8 `C_decouple` legs
   (superseded later the same day by issue #881 below) bound the error under
   added decoupling; they are not evidence that decoupling rescues a failing
   corner.** In
   [`sim/vcm-drive-budget/records/20260908-113002-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-113002-f3e2914.md)
   (worst-case window) and
   [`sim/vcm-drive-budget/records/20260908-115336-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-115336-f3e2914.md)
   (legacy window), every one of the 9 ratified corners carries a marginal
   `R_source` of 100 kΩ — exactly the sweep-ceiling value
   `marginal_r_source()` falls back to when no swept bare resistance at
   that corner exceeds 1 provisional LSB, and consistent with their own
   companion bare records
   ([`20260908-100413-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-100413-f3e2914.md),
   [`20260908-101358-f3e2914.md`](../../sim/vcm-drive-budget/records/20260908-101358-f3e2914.md)),
   which are right-censored at ≤ 100 kΩ at all 9 corners in both the 1-LSB
   and 0.1-LSB tiers. Each corner's `C_decouple` sweep therefore ran
   against a resistance that was already inside 1 LSB bare, so what these
   two legs show is what adding decoupling does to an already-passing case.
   Under the post-#874 convention (PR #876) they count no corners as
   needing rescue at all, so neither record's ≤ 1000 pF right-censored
   result is rescue evidence. Both September 8 records are unedited (`sim/`
   records are append-only) and both still carry their own "9 of 9 ratified
   corners" sentences, written under the pre-#874 convention.

   **Update (2026-12-03, issue #121 — reconciling issue #881's 2026-11-13
   `klt sim` batch records):** porting `sim/vcm-drive-budget/`'s `--corners`
   paths from a local `ngspice` loop to `klt sim` (issue #881, §8) minted
   four superseding full-PVT-grid records on the identical post-#236 DUT
   fragment (`sim/sampling-frontend/testbench/sampling_frontend_dut.spice`,
   sha256 `df68166b3d90104db7ce741f13caf689e23bd8b5c04303876c2adff243372a10`,
   unchanged on `main` as of this update) under `sky130A @ f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
   and `ngspice-47` (batch runner `klt 0.9.0`):
   - Full-grid bare `R_source`, worst-case window:
     [`sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-180119-8a49c8e1.md)
     (`records/LATEST`; supersedes `20260908-100413-f3e2914.md`).
   - Full-grid bare `R_source`, legacy window:
     [`sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-174234-8a49c8e1.md)
     (supersedes `20260908-101358-f3e2914.md`).
   - Full-grid `C_decouple`, worst-case window:
     [`sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175231-8a49c8e1.md)
     (supersedes `20260908-113002-f3e2914.md`).
   - Full-grid `C_decouple`, legacy window:
     [`sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md`](../../sim/vcm-drive-budget/records/20261113-175840-8a49c8e1.md)
     (supersedes `20260908-115336-f3e2914.md`).

   Every per-corner budget cell across all four full-grid legs is unchanged
   from the superseded September 8 records (`≤ 100 kΩ` right-censored at the
   1-LSB and 0.1-LSB tiers for bare `R_source`; `≤ 1000 pF` right-censored
   at the 1-LSB tier for `C_decouple`). Unlike the superseded September 8
   `C_decouple` records, both November 13 `C_decouple` records were minted
   after issue #874 (`partition_decouple_rescue()`): each explicitly marks
   all nine corners `100000 (fallback)` in its budget table and states in
   its Result section that 9 of 9 ratified corners had nothing for
   decoupling to rescue and that no ratified corner's bare `R_source` sweep
   failed. Each November 13 record lists its uncontrolled differences against
   the September 8 record it supersedes (PDK commit `c6d73a35` → `f6eeac7`,
   `ngspice-46` → `ngspice-47`, local loop → `klt sim` batch, and the
   shared-deck port changes including representing `C_decouple = 0` by a
   1 aF `C_IDEAL_F` card). The single-corner default-path record
   (`20260908-074408-80df05e.md`, `sky130A @ c6d73a35` / `ngspice-46`) was
   not re-run by #881. No verdict changes, and the open item itself stays
   open for the same reason (no on-chip `VCM` buffer or off-chip reference
   network exists yet in this design).

   A related, narrower gap surfaced during this re-derivation and was
   folded in by the same follow-up (#248 via PR #250, not itself a VCM
   drive-budget change): `layout/sampling-frontend-wells/` (issue #122's
   well-isolation composition study) still encoded the pre-#236
   `Sa`/`Cmsw` connectivity/sizing in its own reference netlist; that
   sub-block's own claim (PMOS body-tie domain isolation) depends on
   neither changed field, so it was brought forward to track the current
   schematic rather than left pinned, and re-verified LVS-clean against it.
   `layout/sampling-frontend/`'s own composed GDS was independently
   confirmed byte-identical before and after that fold-in, so
   `layout/sar-adc-top/`'s composition (§7 Item 1) needed no further re-run
   beyond the one already described in §4's sample-rate row above.
7. **`rules-4.html` had not published — the reconciliation this item owed is
   now done, in §2.2.1 (2026-11-10), §2.2.2 and §2.2.4 (2026-11-13), and
   §2.2.5 (2026-12-03).** The item is
   kept, with its re-check chain intact below, because that chain is the
   record of *when* each §2 figure was still an assumption; it is no longer an
   open gap. As originally filed: every slot-budget assumption in §2 was
   carried from Challenges #2/#3's common structure, not from Challenge #4's
   own (then-unpublished) text, and this issue's acceptance criterion 4 owed a
   follow-up pass once it published, to verify or correct §2's numbers. The
   page published on 2026-11-09; what the reconciliation found — the
   dedicated-pad budget narrowing from the assumed 0–4 to a published 1–3,
   and the two conflicts carried as item 11 — is in those two subsections, not
   here.
   **Re-checked 2026-09-06**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404, consistent with the epic's tracked 2026-11-09
   publish date. §2's numbers therefore stay assumptions, and no slot-budget
   figure in this document has been reconciled against Challenge #4's own
   rules — that reconciliation remains owed, not silently assumed done.

   **Re-checked 2026-09-08**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (the parent `chipalooza/` index itself returns 200
   and still names "Challenge #4" only in the launch-date table, not as a
   published brief). Cross-checked live against 2AMLogic/2am#542's own
   tracking table, which still lists Challenge #4 as "launches 2026-11-09" —
   unchanged from the prior re-check, no date slip either direction. Nothing
   in §2 changes as a result; recorded here only to keep this item's own
   "not silently assumed done" discipline current rather than let the last
   live check go stale.

   **Re-checked 2026-09-15**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (`curl -sI`, this pass); the parent `chipalooza/`
   index still returns HTTP 200. 2AMLogic/2am#542's own tracking table still
   lists row 4 (Sky130, ChipFoundry) as "launches 2026-11-09" — unchanged
   across all three re-checks (2026-09-06, -08, -15). §2's slot-budget
   assumptions therefore still carry no rules-4.html-derived correction; this
   issue's acceptance criterion 4 remains not-yet-triggerable.

   **Re-checked 2026-09-16**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (`curl -sI`, this pass); the parent `chipalooza/`
   index still returns HTTP 200 (`Last-Modified: Sun, 06 Sep 2026 15:06:32
   GMT` — unchanged since well before the prior re-check, so the index
   itself has not been touched either). 2AMLogic/2am#542's own tracking
   table still lists row 4 (Sky130, ChipFoundry) as "launches 2026-11-09" —
   unchanged across all four re-checks (2026-09-06, -08, -15, -16). §2's
   slot-budget assumptions therefore still carry no rules-4.html-derived
   correction; this issue's acceptance criterion 4 remains
   not-yet-triggerable.

   **Re-checked 2026-09-24**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (`curl -sI`, this pass); the parent `chipalooza/`
   index still returns HTTP 200 with `Last-Modified: Sun, 06 Sep 2026
   15:06:32 GMT` — byte-for-byte the same `Last-Modified`, `ETag`
   (`"1c94-65ad1d8cdb1fa"`) and `Content-Length` (7316) as the 2026-09-16
   re-check, so the index page itself has not been republished either.
   2AMLogic/2am#542's own tracking table still lists row 4 (Sky130,
   ChipFoundry) as "launches 2026-11-09" (submission 2026-11-23) — unchanged
   across all five re-checks (2026-09-06, -08, -15, -16, -24). §2's
   slot-budget assumptions therefore still carry no rules-4.html-derived
   correction; this issue's acceptance criterion 4 remains
   not-yet-triggerable.

   **Re-checked 2026-09-26**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (`curl -sI`, this pass); the parent `chipalooza/`
   index still returns HTTP 200 with `Last-Modified: Sun, 06 Sep 2026
   15:06:32 GMT` — byte-for-byte the same `Last-Modified`, `ETag`
   (`"1c94-65ad1d8cdb1fa"`) and `Content-Length` (7316) as the 2026-09-16 and
   2026-09-24 re-checks, so the index page itself has still not been
   republished. 2AMLogic/2am#542's own tracking table still lists row 4
   (Sky130, ChipFoundry) as "launches 2026-11-09" (submission 2026-11-23) —
   unchanged across all six re-checks (2026-09-06, -08, -15, -16, -24, -26).
   §2's slot-budget assumptions therefore still carry no rules-4.html-derived
   correction; this issue's acceptance criterion 4 remains
   not-yet-triggerable.

   **Re-checked 2026-10-03**: `https://opencircuitdesign.com/chipalooza/rules-4.html`
   still returns HTTP 404 (`curl -s -o /dev/null -w '%{http_code}'`, this
   pass), so no rules-4.html-derived correction exists and criterion 4 is
   still not-yet-triggerable. Two things differ from the 2026-09-26
   re-check. First, the parent `chipalooza/` index **was republished**:
   `Last-Modified: Tue, 29 Sep 2026 19:32:33 GMT`, `ETag`
   (`"1cac-65ca43e7fe776"`), `Content-Length` 7340 (was 7316 at the
   2026-09-26 re-check). Its Challenge #4 row reads "Run through Chip Foundry. Expected
   launch November 2026", schedule table "Nov 9, 2026 / Nov 23, 2026 /
   Upcoming" — the same dates the epic's tracking table carries. It
   states no rail, slot or pad budget. Second, a
   stub page `challenge-4.html` exists (`Last-Modified: Sun, 23 Aug 2026`;
   HTTP 200, 1464 bytes). It says only that rules, the milestone schedule
   and the leaderboard "will be published here closer to launch", and
   gives the expected launch as "November 9, **2027** (estimate)" —
   inconsistent with the index's 2026 date, almost certainly a typo on the
   stub, but not resolved here: this document keeps the index/epic date
   (2026-11-09) and does not act on the stub's year. Neither page changes
   any §2 slot-budget assumption. The epic's tracking table still lists
   row 4 as "launches 2026-11-09" (submission 2026-11-23).

   **2026-11-13 re-check.** The republished `challenge-4.html` explicitly gives
   November 9, 2026 as the launch date (§2.2.4). This settles the discrepancy
   in the October stub and confirms the date used in §2.

    **2026-12-06 re-check.** `rules-4.html` is byte-unchanged (§2.2.7). Five
    other pages of the set were republished on 2026-12-05, after the proposal
    period closed. What they say is in §2.2.7, and no §2 figure moves.

    **2026-12-16 re-check.** This is the first re-check to record a change to
    `rules-4.html`. It returned 13 701 bytes, a new digest and a server
    `Last-Modified` of 2026-12-16 (§2.2.8). Every passage the earlier
    passes quoted from it is still on the page. Its review list has new dates,
    recorded in §2.2.8's tables. This item's findings, the 1–3 dedicated-pin
    budget and the two conflicts in item 11 still stand.

8. **Whole-ADC (end-to-end) code correctness is not yet demonstrated — a
   campaign exists, found real defects, several are already fixed, and the two
   remaining circuit defects (#267, #269, both issues now closed) await
   ratification and implementation of their proposed circuit-change paths
   (DR-021 for #267; DR-025 following the accepted-as-DRAFT-row DR-022 for
   #269); see the 2026-10-03 and 2026-12-03 updates below.** Added this pass: this
   document previously stated (Sample rate row, §4) that "no full-hierarchy
   campaign exists" for an end-to-end conversion check. That is now stale —
   `sim/full-conversion-transient/` (issue #254, opened 2026-09-10) drives
   the transistor-level `sar_adc_top` through complete conversions at the
   DR-006 worst-case 12 MHz clock across the ratified 9-corner grid, and its
   first record (`20260910-190240-2d1d196.md`) found **0/9 corners
   code-correct** — every corner decoded the near-full-scale inputs
   (`±0.78·V_REF`) to a saturated 1023/0, with the mid-scale inputs already
   off by 1 LSB.

   Root-causing that FAIL drove five design-fix issues, in order: #257
   (comparator reset and bit-capture register shared one `CLK` edge, so the
   loop never converged — fixed, `CLKN`-strobed capture, PR #264), #258
   (`sar_sequencer`'s own `.subckt` port list omitted `VGND`/`VPWR`, so it
   floated once nested — fixed, PR #261), #259 (a node-level trace pinned
   the residual saturation on comparator reset/capture-edge ordering — the
   mechanism #257 then fixed, PR #262), #263 in two passes (no trial
   perturbation and no per-conversion CDAC clear, DR-008, PR #266; then a
   comparator differential-output load imbalance plus a half-LSB
   quantizer-alignment gap, DR-009, PR #270) and #265 (confirmed, by a
   targeted common-mode trace, that the near-full-scale inputs still fail
   under a distinct mechanism — see below). Every fix is evidenced by its
   own `sim/full-conversion-transient/records/` entry, cross-referenced from
   DR-008 and DR-009.

   **Two root causes are now root-caused, evidenced, and confirmed still
   open — but are architecture/sizing decisions, not compilable design
   fixes, so this document reports them rather than resolving them**,
   matching this issue's own established scope (compile evidence, file
   design gaps as issues, do not design circuit fixes here — the same
   pattern used for issue #236 in Item 6 above):
   - **#267** — decision-directed single-side CDAC switching (DR-008)
     freezes the inactive array side's top plate at its sampled value for
     the whole conversion; at a near-full-scale differential input the
     resulting common-mode droop (measured 600–755 mV, ~30× DR-004's ~23 mV
     comparator common-mode-headroom margin) saturates the comparator. Not
     a PVT-corner effect (present even at `tt`/27 °C/nominal) and not a
     `cdac_array` defect (the array itself is monotonic and correctly
     polarized in isolation, per `sim/cdac-array-transfer/`) — an
     integration-level architecture choice.
   - **#269** — the array's absolute gain is ~0.99 LSB/unit (a ~0.8–1.0 %
     gain error), originally attributed in #269 to top-plate parasitic
     capacitance (assumed dominated by the comparator's ~17 fF input-pair gate
     area) being comparable to the array's `C_u` (quoted there as ~7 fF) —
     "this array's unit capacitor is smaller than the parasitic it drives," a
     sizing relationship no offset/timing/logic change can correct. (**Later
     corrected by DR-022 and #754 — see the 2026-12-03 update below**: nominal `C_u` is
     8.66 fF post-DR-019 / 8.65 fF pre-DR-019, and the 13-corner leave-one-out
     measurement shows the `Csamp_x`/`BPREF_x` branch and `Choff_x`, not the
     comparator input pair, dominate `C_par`.)

   **Update this pass (2026-10-03): neither issue is an operator-decision
   item any more, and this paragraph's corner-grid citation was one record
   behind.** This paragraph previously said both issues "carry
   `loom:operator-only` + `loom:operator-decision` (verified live, this
   pass)", so autonomous dispatch would not attempt either. That was true
   when written. It stopped being true when the operator removed both
   labels from #267 at 2026-10-02T23:59:26Z and from #269 at
   2026-10-03T00:00:49Z, ruling in #269's own thread that the work had
   already been scoped on 2026-09-14 to *drafting a decision record as a
   PR that recommends one option*, with the chosen option not implemented
   in the same PR. Both issues went back into the autonomous queue the same
   minute. Their state, re-verified live against the forge on 2026-10-03:
   - **#267** — **closed** (2026-10-03T11:30:25Z, `COMPLETED`, by PR
     #540 — see the correction at the end of this bullet). Its decision
     record,
     [DR-021](../../spec/decision-records/DR-021-near-full-scale-common-mode-droop-resolution.md)
     (PR #526, merged 2026-10-03T00:14:05Z), is **`proposed`**. It
     recommends a common-mode-neutral (MCS/V_CM) CDAC switching scheme
     over a wider-range comparator or a reduced input range. By its own
     Status line it "ratifies no spec row and changes no number in
     `spec/target-spec.md`". It is also conditional on a follow-up
     simulation that shows the chosen scheme holds the common mode near
     `VCM`. No such implementation or simulation is on `main`.
     Update (2026-10-03, commit `b456acb`, PR #540): DR-021's Status
     was amended to name the later PR that closes #267 as the
     ratification vehicle, since PR #526 carried the record as
     `Part of #267`. The Status stays `proposed`, the recommendation is
     unchanged, no spec row or number moves, and the implementation and
     verification gate are tracked in the record's Open items until a
     follow-up issue exists.
     **Correction (2026-10-03, later pass): this bullet said #267 was
     "still open" after PR #540 had already closed it.** PR #540's body
     is `Closes #267`, and it merged at 2026-10-03T11:30:24Z, one second
     before #267 closed. PR #540 is therefore itself the "later PR that
     closes #267" that its own amendment names. Closing the issue did
     not ratify the record: DR-021's Status line on `main` still reads
     `proposed`, the record says flipping it is the ratification act's
     job, and no follow-up implementation issue had been filed when this
     pass re-checked the forge. So the decision #267 tracked is still
     unresolved, and the near-full-scale failure it describes is still
     unfixed on `main`. Only the issue's state changed. This bullet's
     verdict does not move.
   - **#269** — as of that 2026-10-03 pass, still **open**: its decision-record
     PR, #530 ("DR-022 proposes a systematic gain-error spec row instead of
     resizing the CDAC or comparator"), was then unmerged (`loom:changes-requested`
     + `loom:blocked`) — **since merged and closed; see the 2026-12-03 update
     below**.

   **No verdict moved at that 2026-10-03 pass.** A `proposed` record and a
   then-unmerged PR graded nothing. Per this repo's spec gate, a proposal to add
   a gain-error spec row is not a relaxation this document may act on
   before it is ratified.

   **Update (2026-12-03): #269 has closed, DR-022 is `accepted` as a `DRAFT`
   spec row, DR-025 proposes the gain-error closure path, and #913 swept
   DR-021's converging-range boundary — `design/sar_adc_top.spice` itself is
   unchanged, so Item 8 stays open.** Reconciled against `spec/`, `sim/`, and
   the forge:
   - **#269 / DR-022 / DR-025 (systematic gain error):** PR #530 merged
     2026-10-21T08:30:50Z (`09c83155`), landing
     [DR-022](../../spec/decision-records/DR-022-cdac-gain-error-specified-not-sized.md)
     as `proposed` (`g = 0.99200` / `0.99190`, i.e. `0.80 %` / `0.81 %` or
     `8.2` / `8.3 LSB` span-referred at `tt_27c_1.80v` / `tt_27c_1.62v`, read
     from `20260912-011519-9aaf1ca.md`; rejecting `C_u` or comparator resizing).
     PR #722 merged 2026-11-01T17:57:18Z (`60421e38`), closing #269
     (2026-11-01T18:00:06Z) as DR-022's ratification vehicle and adding the
     `Gain error, systematic` row (`<= 1.42 LSB` span-referred / `<= 0.139 %`
     of full scale) to `spec/target-spec.md` as `DRAFT`; issue #753 (PR #758,
     merged 2026-11-01T20:14:06Z) recorded `Status: accepted (ratified as a
     DRAFT row)` in DR-022 (matching §7 Item 4's Check 15 readout) and filed
     its four Open items as #754–#757. Three have closed without editing
     `design/`: #754 (PR #761,
     [`sim/top-plate-cpar/records/20261101-183325-60421e38.md`](../../sim/top-plate-cpar/records/20261101-183325-60421e38.md),
     13/13 corners — 9 ratified PVT plus 4 MiM r+c corners, 11 distinct points;
     uncontrolled worker `sky130A @ c6d73a35` / `ngspice-46` vs submitting-host
     `f6eeac7d` / `ngspice-42` difference, dirty branch tree) measured total
     hold-state `C_par` (mean over the five bias points, in each corner’s measured
     `C_u`) at `3.427 C_u` (`hh`/`lh`) to `4.658 C_u` (`ll`/`hl`),
     `3.962 C_u` at `tt_27c_1.80v`, decomposed into the `Csamp_x`/`BPREF_x`
     branch (`1.816–2.737 C_u`, `tt` `2.216`), `Choff_x` (`1.000 C_u` exact),
     the comparator input pair in reset (`0.467–0.705 C_u`, `tt` `0.570`), and
     `Msw_x` (`0.143–0.216 C_u`, `tt` `0.175`) with `<= 0.001 fF`
     non-additivity residual — overturning #269's comparator-dominance
     assumption; #756 (PR #759,
     [`sim/cdac-array-transfer/records/20261101-181403-60421e3.md`](../../sim/cdac-array-transfer/records/20261101-181403-60421e3.md),
     re-parse on an `f6eeac7d` / `ngspice-42` host of `20261001-124049-5207381`'s
     40 `c6d73a35` / `ngspice-46` `tt_mm`/plain-`tt` 9-bit sub-array endpoint
     draws at `tt`/27 °C/1.80 V, no new simulation; open #1118 tracks that MC
     deck's omitted `mult=` bit-weight parameter) measured a
     mismatch gain-error stdev of `0.00931 LSB` (`3σ = 0.0279 LSB`, quantized
     at `10 µV = 0.0028 LSB`, vs DR-003 Item 3's analytic `1.4191 LSB`); and
     #755 (PR #763, merged 2026-11-04T17:48:32Z) landed
     [DR-025](../../spec/decision-records/DR-025-cdac-gain-error-closure-path.md)
     (`Status: proposed`, neither ratified nor implemented), proposing removal
     of the inert `Csamp_x`/`BPREF_x`/`Cmsw*` branch first with `Choff_x`
     folding gated on a post-change `C_par` measurement and bottom-plate
     sampling as the fallback, while noting that subtracting both `(a)` and
     `(b)` from #754's table leaves `0.610–0.921 C_u` (`1.22–1.84 LSB`
     span-referred; `0.745 C_u` / `1.49 LSB` at `tt_27c_1.80v`, `0.921 C_u` /
     `1.84 LSB` at `ll`/`hl`), exceeding the `0.711 C_u` (`1.42 LSB`) candidate
     limit at 10 of the 11 distinct corner points and passing only at `hh`/`lh`
     (`0.610 C_u`, `1.22 LSB`). Issue #757 (per-corner gain extraction and
     corrected-code reporting across all 9 corners) remains open (`loom:curated`
     + `loom:operator`).
   - **#267 / DR-021 / #913 (near-full-scale common-mode droop):** DR-021
     remains `proposed` and unimplemented on `main`. Issue #913 (PR #949,
     merged 2026-11-15T18:17:12Z) closed DR-021's "Converging-range boundary
     sweep" Open item at the baseline corner `tt_27c_1.80v` via
     [`sim/full-conversion-transient/records/20261115-084232-ad7393c6.md`](../../sim/full-conversion-transient/records/20261115-084232-ad7393c6.md)
     (`run_conversion.py --input-sweep --record`, one 24-unit `klt sim` batch
     request on `sky130A @ f6eeac7` / `ngspice-47` under DR-023's `reltol-gear`
     policy at `f_clk = 12 MHz`; informational, `Supersedes: (none)`, does not
     move `records/LATEST`), sweeping 24 signed DC levels with magnitudes in `[0.25, 0.78]·V_REF`
     (`0.05·V_REF` rungs plus the `±0.78·V_REF` endpoints). All 24/24 levels
     complete with valid phase structure and reproduce
     `20261011-112119-188e94c`'s `tt_27c_1.80v` captured codes at every
     overlapping input (`−0.78 → 214`, `−0.25 → 383`, `+0.25 → 641`,
     `+0.78 → 1023`, across the `c6d73a35` → `f6eeac7d` PDK, local-runner →
     `klt sim` batch, and 5-input sequence vs single-level fragment differences
     between the two records). Positive inputs stay within `±1 LSB` through
     `+0.30·V_REF` (`667` vs ideal `666`, `+1 LSB`). Every tested level from
     `+0.35·V_REF` to `+0.78·V_REF` clips to `1023`, with errors of `+332 LSB`
     and `+112 LSB` at those endpoints. Negative inputs stay within
     `±1 LSB` through `−0.35·V_REF` (`334` vs ideal `333`, `+1 LSB`) and
     depart gradually from `−0.40·V_REF` (`322` vs ideal `307`, `+15 LSB`) to
     `−0.78·V_REF` (`214` vs ideal `113`, `+101 LSB`). The other eight ratified
     corners of that boundary sweep remain unmeasured (out of scope of #913).
     **No §4 verdict moves**: the full-conversion campaign below still fails at
     `±0.78·V_REF` across all 9 corners, `Gain error, systematic` remains
     `DRAFT` / `Informational only`, and Item 8 stays open.

   **Corner-grid citation, corrected.** This paragraph also said no full
   9-corner re-run of `sim/full-conversion-transient/` existed against the
   post-DR-009 schematic, and that `records/LATEST` still named the
   pre-PR #270 `20260912-002315-9aaf1ca`. Both claims are stale, and §4's
   Sample rate row already cites the successor. Issue #498 re-ran the grid
   against DR-019's resized `C_u`, and its commit (`5982b38`, 2026-10-01)
   moved `LATEST` to `20261001-105439-c324f80`. **Re-minted under DR-023
   (issue #638, 2026-10-11).** The record became
   [`sim/full-conversion-transient/records/20261011-112119-188e94c.md`](../../sim/full-conversion-transient/records/20261011-112119-188e94c.md),
   and `sim/full-conversion-transient/records/LATEST` named it from then
   until the 2026-12-26 re-mint described just below. Its own **Supersedes**
   line names `20261001-105439-c324f80`. It is the same nine-corner grid
   on the same DUT under the reference solver policy `reltol-gear`, and no
   per-input or per-corner verdict moved. Five captured codes moved by 1 LSB.
   §4's Sample rate row lists them, and they are solver-sensitive
   observations of the old policy. The rest of this paragraph is about
   `20261001-105439-c324f80`, which ran on ngspice defaults. Its own
   **Supersedes** line names `20260912-002315-9aaf1ca`. It was run at a commit that
   contains PR #270's merge (`9a256a1` is an ancestor of `c324f80`), so it
   **is** a post-DR-009 full corner-grid run. The only `design/` differences
   between #498's merge (`5982b38`, which landed `c324f80`'s resize) and current
   `main` are one schematic text annotation
   (`design/cdac/cdac_unit_cell.sch`'s `C_u` label) and a comment-only update in
   `design/regen_netlist.sh` (issue #860) — `design/sar_adc_top.spice` still
   hashes to `3a519b41…`, matching `20261001-105439-c324f80`,
   `20261011-112119-188e94c` and `20261226-163824-9b7df16` — not a netlisted device
   or connection, so the record still describes the netlist on `main`. It
   reports **0/9 corners code-correct**. The mid-scale inputs
   (`±0.25·V_REF`, `0`) land within ±1 LSB at every corner. The
   near-full-scale inputs do not: `+0.78·V_REF` saturates to 1023
   (+112 LSB) at all nine corners, and `-0.78·V_REF` is off by +71 to
   +124 LSB. Its captured-code table is identical, code for code, to the
   superseded record's (recomputed from both files this pass). So the
   DR-019 resize neither fixed nor worsened the near-full-scale failure
   that #267 tracks, which matches §4's Sample rate row. The conclusion
   above is unchanged in substance. What changed is that the failure is
   now evidenced on the current schematic instead of inferred from a
   pre-fix run.

   Kept for the record from the earlier passes: the pointer file is
   `records/LATEST`, not `reports/LATEST` (`sim/` campaigns record under
   `records/`, and `reports/` is the `layout/` flows' convention). The
   diagnostic mechanism-trace record
   [`20260912-011519-9aaf1ca.md`](../../sim/full-conversion-transient/records/20260912-011519-9aaf1ca.md)
   ("issue #263 (second pass) / DR-009 — diagnostic/mechanism evidence,
   NOT a spec row and NOT a corner campaign," per its own `Claim` line) is
   the evidence that informed the DR-009 fix, not a corner re-run. `LATEST`
   has never pointed at it.

   **Replayed on the batch fleet (issue #811, 2026-12-29).**
   [`sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`](../../sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md)
   supersedes `20261011-112119-188e94c`, and `records/LATEST` resolves to it.
   The statements below about which record `LATEST` names describe 2026-12-26.
   All 175 measurements at each of the nine corners are identical to the logs
   of both `20261011-112119-188e94c` and `20261226-163824-9b7df16`. The verdict
   stays FAIL at 0/9 corners. The diagnostic trace `20260912-011519-9aaf1ca`
   is likewise superseded by
   [`20261229-134758-65a22c49.md`](../../sim/full-conversion-transient/records/20261229-134758-65a22c49.md),
   whose comparator-input tables match it row for row, so DR-022's gain
   extraction reads the same values from either.

   **Re-minted on the current PDK pin (issue #757, 2026-12-26).** The
   current record is now
   [`sim/full-conversion-transient/records/20261226-163824-9b7df16.md`](../../sim/full-conversion-transient/records/20261226-163824-9b7df16.md),
   and `sim/full-conversion-transient/records/LATEST` resolves to it
   (checked against the pointer file this pass). Its **Supersedes** line
   reads `(none)`: the operator-approved CI dispatch (run 51974098597, the
   one run approved for this issue) named no superseding record, and a
   record is never edited once minted, so `20261011-112119-188e94c` remains
   the terminal record of the written chain. It is the same nine-corner
   grid on the same DUT netlist (`3a519b41…`) and the same testbench
   fragment, under the same reference solver policy `reltol-gear` on
   ngspice-47, at `open_pdks` `f6eeac7` instead of `c6d73a35`. Every
   captured code, per-rail current and power figure is identical to
   `20261011-112119-188e94c` at the printed precision (recomputed from the
   nine committed corner logs this pass), and no per-input or per-corner
   verdict moved. What the record adds is the issue #757 gain and offset
   section. The identical mid-scale codes give an ADC code slope of
   `1.0078125` at all nine corners. The reciprocals of DR-022's CDAC step
   ratios predict ADC slopes of `1.00806` at `tt_27c_1.80v` and `1.00817`
   at `tt_27c_1.62v`. The measured-minus-predicted differences are
   `−0.26` and `−0.36 LSB` span-referred, within the mid-scale fit's
   `±8.0 LSB` resolution. The four-point fit gives slopes from `0.75717`
   to `0.86140` that track the `-0.78·V_REF` code error. Its slope
   resolution is `±4.41 LSB` when each fitted code can move by one count
   (`±3.9 LSB` in the record is the endpoint-based estimate). Both fits
   are too coarse to grade the DRAFT `≤ 1.42 LSB` row. Measuring
   per-corner gain requires DR-022's decision-margin method.

9. **Power delivery is now structurally graded — the two digital rails failed
   it on 2026-09-23 and pass the continuity check as of 2026-09-24, while the
   checklist item itself stays unmet.** Nothing in this document mentioned ERC
   at all before the 2026-09-23 pass. The T1 evidence checklist this repo
   grades itself against grew an eleventh item on 2026-09-17 (*Power delivery,
   structural*, upstream klayout-tools#2025), and issue **#344** — closed, PR
   #356 merged 2026-09-23T22:21:03Z — answered it with a committed,
   hash-pinned `klt erc` supply run rather than a reading:
   [`layout/sar-adc-top/erc-reports/20260923-143401-1ee4ba8/record.md`](../../layout/sar-adc-top/erc-reports/20260923-143401-1ee4ba8/record.md)
   (`erc.json` beside it; driven by
   [`layout/sar-adc-top/erc-supply-spec.json`](../../layout/sar-adc-top/erc-supply-spec.json),
   run by [`layout/sar-adc-top/bin/run-erc.sh`](../../layout/sar-adc-top/bin/run-erc.sh),
   `klt` 0.6.0 / KLayout 0.30.12). That run reported `VPWR` and `VGND` each
   resolving to **two** disconnected islands, neither reaching a top-level
   supply.

   **Issue #355 (2026-09-24) fixed it, in the layout and not in the gate.**
   The supply spec's graded fields — `stackup`, `vias`, `nets[]` and
   `ties_disclosure.kind`, the only content `klt erc` read on the
   continuity-only runs — canonicalised to the same digest `7f48fd89…` on every
   run from #344 through #501 (`20261001-211722-1ca34e6`), printed by
   `run-erc.sh` itself (issue #364, which refreshed the spec's prose comments
   three times — once before and once after issue #377's ground mesh, and a
   third time to correct two GDS-specific shape counts a later Judge round
   found still described the superseded pre-mesh run — and so moved its
   whole-file hash each time while leaving that digest fixed). Issue #677 then
   moved the graded spec on purpose (`36ade38f…`) by retiring `ties_disclosure`
   and adding n-well `ties[]`, #685 moved `erc-supply-spec.graded.json` to
   `sha256:7053bf86…` with `81/4` well selectors, and #684 (DR-024) moved it to
   `sha256:47f37718…` (shared by #708) with the two boosted-well ties. What
   changed in #355 is `layout/sar-adc-top/bin/build_layout.py`, which now ties both
   standard-cell macros' own met5 PDN straps together and out to two new
   top-level supply pins, per
   [DR-010](../../spec/decision-records/DR-010-digital-supply-domain-partition.md)
   (the digital domain stays independent of the analog `VDD`/`GND` domain —
   the sequencer switches coincidentally with the comparator decision by
   construction, so a shared metal rail would land the standard-cell bank's
   switching current on the comparator's own supply). The current run,
   [`layout/sar-adc-top/erc-reports/20261225-094321-217c6f19/record.md`](../../layout/sar-adc-top/erc-reports/20261225-094321-217c6f19/record.md)
   (#1323), grades `reports/20261203-015327-2ebfc40f/sar_adc_top.gds`
   (`sha256:7f768bb1…`) with the two substrate ties added. An earlier run,
   [`layout/sar-adc-top/erc-reports/20261021-104830-ddc1d72/record.md`](../../layout/sar-adc-top/erc-reports/20261021-104830-ddc1d72/record.md)
   (#708), graded `reports/20261021-104809-ddc1d72/sar_adc_top.gds`
   (`sha256:a2b58035…`). The preceding run,
   [`layout/sar-adc-top/erc-reports/20261018-005757-5d07fe65/record.md`](../../layout/sar-adc-top/erc-reports/20261018-005757-5d07fe65/record.md)
   (#684), graded the `20261001-211249-1ca34e6` GDS (`sha256:9d7c1a4c…`).
   Both used the same graded spec and built-in ERC deck (`sha256:f8f2c3f4…`).
   The layout-generation records pin `open_pdks` to `c6d73a3` for the
   [older GDS](../../layout/sar-adc-top/reports/20261001-211249-1ca34e6/record.md)
   and `f6eeac7` for the [newer GDS](../../layout/sar-adc-top/reports/20261021-104809-ddc1d72/record.md).
   The ERC records disagree about #684's
   environment. Its own provenance names `f6eeac7`, while #708's comparison
   table lists `c6d73a3` for #684.

   In #684, DR-024 added the two boosted-side n-well ties to `BOOST_P` and
   `BOOST_N` on the same GDS previously graded by
   [`layout/sar-adc-top/erc-reports/20261017-225729-4bb47e17/record.md`](../../layout/sar-adc-top/erc-reports/20261017-225729-4bb47e17/record.md)
   (issue #685: the same GDS as the record below, re-graded on klt 0.7.0 with
   each n-well `ties[]` entry restricted to its own rail's wells —
   `erc_status` **violations**, 2 `erc.missing_tie`, supply continuity
   unchanged; the tool version moved with the spec, so the drop from issue
   #677's 28 is not attributed to the selectors alone), which supersedes
   [`layout/sar-adc-top/erc-reports/20261017-193237-9522693e/record.md`](../../layout/sar-adc-top/erc-reports/20261017-193237-9522693e/record.md)
   (issue #677, same GDS, n-well `ties[]` declared without a well selector,
   28 `erc.missing_tie`), which in turn supersedes
   [`layout/sar-adc-top/erc-reports/20261001-211722-1ca34e6/record.md`](../../layout/sar-adc-top/erc-reports/20261001-211722-1ca34e6/record.md)
   — the fourth in this chain graded on *moved geometry*, and the narrowest
   such move: issue #501 re-composed the top level against DR-019's resized
   `cdac_array`/`halflsb_offset`, which grows the graded GDS's `capm` by
   **7.793 µm²** across 1026 unit plates while touching no supply conductor,
   via, tie or label at all, so the only numbers it reaches in 257 gate entries
   are two met4 antenna areas (the comparator's own differential inputs,
   +2 × 10⁻⁵ µm² each, both still `pass_partial`) — and it supersedes
   `20261001-022622-455b772`, issue #401's re-composition against the current
   schematic, by far the largest such move: the graded GDS there began placing
   `top_glue` and `halflsb_offset`
   instead of the DR-008-superseded `seln_inverters` bank, and **all four**
   declared supplies gained a consumer in DR-009's offset network — two of them
   (`VPWR`, `VGND`) through a single via4 cut off a 1.6 µm met5 rail, with the
   two taps 1.6 µm apart in x on the two nets it would be worst to short (which
   supersedes `20260926-184830-e1176e3`, issue #465's 2×2 via arrays at the four
   decoupling ties, which replace a single cut with four in eight via stacks that
   are each a series element in a declared supply's own drawn path, which in turn
   supersedes `20260926-081822-203cca3`, the first such record: issue #440's
   placement of DR-017's two per-domain decoupling capacitors, each of which is
   new drawn conductor on an already-declared supply).
   Both #684 and #708 report `erc_status: clean` with **0** findings across
   supply continuity and the four declared n-well ties.

   | Supply | Islands, 2026-09-23 | Islands, now | Continuity verdict |
   |---|---:|---:|---|
   | `VDD` | 1 | 1 | pass |
   | `GND` | 1 | 1 | pass — and since #362 on conductor that reaches a drawn top-level pin, since #377 on a mesh joining all three analog blocks' own ground terminals; still **read narrowly**, see below |
   | `VPWR` | 2 | **1** | pass |
   | `VGND` | 2 | **1** | pass |

   The citation above is not #355's own ERC record: `erc-reports/` is
   append-only like every other evidence tree here, so #362
   (`20260924-214731-b323061`), #377 (`20260924-234116-66dca3c`), #401
   (`20261001-022622-455b772`) and #501 (the record cited above) each minted a
   fresh verdict beside #355's `20260924-190825-f3622fc`. Not one of them moved
   a number in the table above — which is exactly why this
   paragraph cited a superseded record for a day without any number looking
   wrong, and why the citation itself is now gated (check 23, below).

   No `erc.supply_short` and no `erc.floating_gate` is reported anywhere. That
   the new met5 geometry is what joins the islands is not asserted: ablating
   met5 from the spec puts both digital rails back at two islands, and
   ablating `via4` alone splits each into three against the pre-#355 stream's
   four — the #355 record's own "Cross-checks" table. Each successor record
   adds the same style of check for its own change, and the current one's is
   the strongest of the three, because it had the most to prove: `GND` read
   "1 island" before #362 drew a pad on it, "1 island" after, and "1 island"
   again after #377 meshed three sub-block ground terminals into it, so the
   integer is evidence about none of them. What is evidence is the ablation.
   `layout/sar-adc-top/bin/probe-ground-mesh.py` rebuilds this assembly twice
   from the record's own committed sub-block GDS — once as shipped, once with
   `build_layout.py --ablate-ground-mesh`, which draws DR-012's pad exactly as
   #362 shipped it and omits *only* #377's mesh — and grades both against the
   byte-identical spec: as shipped, `clean` / 0 findings / `GND` one island;
   mesh ablated, `violations` / 1 finding / `erc.unconnected_net` naming
   **three** islands on the current record (`sampling_frontend`'s own met1
   ground; the comparator's plus its pad, on met4; and, since #401 composed it,
   `halflsb_offset`'s own ground terminal — two islands on the pre-#401
   streams), with `VDD`/`VPWR`/`VGND` unmoved as controls and the
   full variant's recomposed GDS byte-identical (sha256) to the one the record
   grades. The stackup ablations #362 introduced are re-run on both streams
   and now say more than they did: removing `via3` splits `GND` into **3**
   islands on this GDS against **2** on the pre-#377 one, removing `via2` the
   same 3-against-2, and removing met4 from the stackup — which deletes the
   droppers but leaves the met3 trunk — splits it into **2** where the
   pre-#377 layout had nothing to disconnect. The third mesh leg is reached by
   a separate probe rather than counted in with the other two: `cdac_array`'s
   terminal is labelled `VSS` (its own schematic port name) and the graded
   spec deliberately does not declare `VSS`, so the probe re-grades both
   streams against a scratch `+VSS` spec written to its work directory and
   never committed — as shipped, `erc.supply_short` between `GND` and `VSS`
   (here the *measurement*: this model sees drawn conductor and nothing else,
   so "one electrical net" is a statement about metal); mesh ablated, no short
   at all. The probe exits 3 rather than 0 if either prediction ever fails.

   **The "Islands, now" column above is hand-transcribed, and as of this pass
   the gate recomputes it** (check 16 of the
   [citation gate](check_proposal_citations.py) — **ERC supply readout,
   machine-checked**):

   > on the record `layout/sar-adc-top/erc-reports/LATEST` resolves to, `klt
   > erc` reports `erc_status` **clean** with **0** findings; the declared
   > supplies resolve to `GND` **1**, `VDD` **1**, `VGND` **1**, `VPWR` **1**
   > electrical islands; and it grades `20261203-015327-2ebfc40f`, while
   > `reports/LATEST` there names `20261203-015327-2ebfc40f`: **current**.

   **Update (2026-12-25, issue #1323): the word is now `current`.**
   [`20261225-094321-217c6f19`](../../layout/sar-adc-top/erc-reports/20261225-094321-217c6f19/record.md)
   ran `run-erc.sh` on the `reports/LATEST` stream with `klt 0.8.0`, which
   settles the question the dated updates below leave open. It also adds the
   p-substrate ties.

   **Update (2026-10-27, issue #733): still `stale`, now against `reports/LATEST` = `20261027-183429-b96026c2`.** `run-erc.sh` was not re-run, so `erc-reports/LATEST` still grades `20261021-104809-ddc1d72`; the readout above is restated from `--stats`, and no ERC claim is made about the 2026-10-27 `sar_adc_top.gds`, which was not compared to the graded one.

   **Update (2026-10-27, issue #738): still `stale`, now against `reports/LATEST` = `20261027-193335-4433671f`.** `run-erc.sh` was again not re-run, so `erc-reports/LATEST` still grades `20261021-104809-ddc1d72`; the readout above is restated from `--stats`, and no ERC claim is made about the issue #738 `sar_adc_top.gds`, which was not compared to the graded one.

   **Update (2026-12-03, issue #1162): still `stale`, now against `reports/LATEST` = `20261203-015327-2ebfc40f`.** `run-erc.sh` was again not re-run, so `erc-reports/LATEST` still grades `20261021-104809-ddc1d72`; the readout above is restated from `--stats`, and no ERC claim is made about the issue #1162 `sar_adc_top.gds`, which is byte-identical to the issue #738 one (`cmp`) but was not compared to the graded one.

   **Update (2026-12-13, issue #121): the later streams are now compared
   with the graded one.** The three updates above
   each left a later `sar_adc_top.gds` "not compared to the graded one".
   [`compare_gds_streams.py`](compare_gds_streams.py), on KLayout 0.30.12,
   the engine `layout/requirements.txt` pins, compares two GDS files layer
   by layer, with shapes merged and their user properties dropped, the
   discipline issue #363 fixed in
   [`measure_metal_min_area.py`](measure_metal_min_area.py):

   ```
   layout/.venv/bin/python docs/chipalooza/compare_gds_streams.py \
     layout/sar-adc-top/reports/20261021-104809-ddc1d72/sar_adc_top.gds \
     layout/sar-adc-top/reports/20261203-015327-2ebfc40f/sar_adc_top.gds
   ```

   ERC record `20261021-104830-ddc1d72` grades the first stream
   (`sha256:a2b58035…`). Layout record `20261203-015327-2ebfc40f` holds the
   second stream (`sha256:7f768bb1…`). `sim/tests/test_compare_gds_streams.py`
   checks the figures below against these records. The live readout above
   follows the `LATEST` pointers through check 16.

   - **2 of the 39 layer/datatype pairs differ, and only by added
     conductor.** 9 hold no shape in either file and 28 hold the same
     shapes. `met1` (68/20) goes from 6818 to 6875 drawn shapes and from
     4822.7146 to 4824.1950 µm² (+1.4804 µm²); `met2` (69/20) from 4795 to
     4950 shapes and from 3944.3055 to 3985.3847 µm² (+41.0792 µm²). After
     merging, both files still count 1621 polygons on `met1` and 1581 on
     `met2`. No area of the graded file is missing from the current one, and
     every added piece overlaps or touches conductor the graded file draws on
     the same layer. The added metal widened conductor that was already
     drawn: it formed no new polygon on either layer and joined none that
     were separate there.
   - **Nothing else moved.** The graded ERC spec's cut layers (`licon1`, `mcon`, `via`,
     `via2`, `via3` and `via4`) hold the same shapes in both files,
     and all 4465 text labels agree in layer, string and position.
   - **The additions come in two steps.** From the graded file to
     `20261027-183429-b96026c2` (commit `8c00f826`, issue #733's via1
     landing-pad widening) the streams gain 1.4804 µm² on `met1` and
     1.0172 µm² on `met2`. From there to `20261027-193335-4433671f` (commit
     `b1019837`, issue #738's met2 pad widening at via2 cuts) they gain the
     other 40.0620 µm² on `met2`, with the shape count unchanged. The
     December 3 record holds the same shapes as that one on every layer.
   - **The two records report matching extraction fields.** In
     `20261021-104809-ddc1d72/extract.json` and
     `20261203-015327-2ebfc40f/extract.json` the 2121 devices (544 `nfet`,
     543 `pfet`, 1034 `cap_mim`) agree in class, parameters, instance path
     and the names reported for their terminals. The 554 net rows agree in
     name, device count, pin fields and label positions. Both comparisons
     ignore auto-numbered names of unnamed nets, and the row comparison also
     ignores `net_id` counters. Neither extraction lists a single-terminal
     net or dead metal. Some display names, including `A|X` and `D|X`, appear
     on multiple rows. Terminals report only those names, so the tables
     cannot identify the individual net for each terminal with a repeated name.
     Both extracts report one substrate row named `GND|VGND|VSS` with 884
     devices. The ERC spec checks `GND` and `VGND` as separate supplies.

   **Scope of the comparison.** The December stream retains all conductor
   from the graded file, so the additions cannot split an existing supply
   island. The extraction tables leave cross-net bridges unresolved, and
   added metal can increase antenna area on a net that reaches a gate.
   Establishing the December stream's ERC verdict requires an ERC run on
   that stream.

**Update (2026-10-21, issue #708): the word is still `stale`, for a different reason.** `erc-reports/LATEST` now names `20261021-104830-ddc1d72`, which grades `reports/20261021-104809-ddc1d72/sar_adc_top.gds`, while `reports/LATEST` names `20261021-104926-ddc1d72`. The two `sar_adc_top.gds` files are byte-identical (`cmp`), so this is a record-stamp mismatch rather than a different layout; the gate compares the stamp first, so the readout stays `stale` until `run-erc.sh` is re-run against the newest record.

   **Update (2026-10-03, later): that word is now `stale`, and the staleness
   rule described below fired exactly as designed.** Issue #103's PR #534 re-ran
   `run-flow.sh` and moved `reports/LATEST` to `20261003-041400-571f036`, but
   did not re-run `run-erc.sh`, so `erc-reports/LATEST` still names
   `20261001-211722-1ca34e6`, which grades the GDS of `20261001-211249-1ca34e6`.
   The island counts and the `clean` / 0 findings above are that older run's.
   They are not a statement about the current GDS. The new GDS differs from the
   one graded only by the 0.005 µm grid snaps of two block origins
   (`halflsb_offset` 119.451 → 119.45 µm, `sar_sequencer` 21.1175 → 21.12 µm)
   and the 1 nm shift of the `TOP_N`/`TOP_P` route landings that follows the
   first of them, at unchanged LVS device and net counts. That is a reason to expect the same supply
   verdict, but it is not a measurement of one. Until `run-erc.sh` grades
   `20261003-041400-571f036`, this item claims no ERC result for the current
   top-level GDS.

   **Update (2026-10-17, issue #677):** `erc-reports/LATEST` now names
   `20261017-193237-9522693e`, which re-grades the *same* GDS
   (`20261001-211249-1ca34e6`, the one the sign-off manifest cites), so the
   sentences above about what `LATEST` names are the 2026-10-03 state. It adds
   n-well `ties[]` to the spec and reports `erc_status` **violations**, 28
   `erc.missing_tie`; the island counts are unchanged. It still does not grade
   `20261003-041400-571f036`, so the staleness verdict stands.

   **Update (2026-10-17, issue #685):** `erc-reports/LATEST` now names
   `20261017-225729-4bb47e17`, same GDS again, graded on klt 0.7.0 with each
   n-well `ties[]` entry selecting only its own rail's wells. `erc_status` is
   still **violations**, now with 2 `erc.missing_tie` (the two wells issue #684
   tracks); the island counts are unchanged and it still does not grade
   `20261003-041400-571f036`.

   Three things that readout closes, none of which any earlier check could
   see. First, **an ERC record was invisible to the gate entirely**: this
   flow keeps its supply verdicts in a separate `erc-reports/` tree with a
   pointer file of its own, and checks 3 and 4 match `records/`/`reports/`
   only — so the one sentence in §3 and the table above could both have gone
   on describing a superseded run indefinitely, which is precisely the drift
   class the gate exists for (PR #239/#242/#276/#282, one directory over).
   Second, **the island counts themselves are now recomputed**, per supply
   and in both directions: a supply dropped from the spec's `nets[]` — the
   cheapest way to make a failing continuity table read clean — fails CI here
   rather than quietly shrinking the table. `klt erc` states an island count
   only on the *failing* side (inside the `erc.unconnected_net` finding that
   carries the islands), so the passing "1" against each supply is
   reconstructed from that record's own `erc_coverage.checked` list: a net
   that was graded and drew no finding resolved to exactly one island.
   Third, the closing verdict word is **this record's own "Staleness rule"
   made mechanical** — `current` requires both that the ERC run graded the
   record `reports/LATEST` names *and* that the stream's sha256 still matches
   the `provenance.input.content_hash` `run-erc.sh` pinned at run time.
   A future `run-flow.sh` re-run that is not followed by `run-erc.sh` turns
   that word to `stale` and fails CI, instead of leaving this item asserting
   a supply verdict about bytes this repo no longer carries — exactly the
   qualification the 2026-09-23 pass had to carry by hand and the 2026-09-24
   pass had to discharge by hand (the "no longer a revision behind" bullet
   below).

   **No verdict moves because of check 16**: the readout states the same four
   one-island supplies and the same `erc_status: clean` / 0 findings this item
   already carried, item 11 stays UNMET for the two reasons below, and both
   §4 sign-off-bar rows are untouched.

   **What check 16 could not see, and check 23 now does (added this pass).**
   That readout is generated from the pointer, so it was correct the day #377
   minted a new ERC record — while the *prose* three paragraphs above it went
   on introducing #355's fix with "the current run" and a citation of
   `20260924-214731-b323061`, the run that graded the GDS before the current
   one. The two passages contradicted each other for a day and no check could
   say so: check 16 never reads what path the surrounding prose cites, and
   checks 3/4 match the `records/`/`reports/` trees only, so an
   `erc-reports/` citation is invisible to them however it is written. Nor
   would a reader have caught it by arithmetic — #362 and #377 each minted a
   successor record **without moving a single number in the island table
   above**, which is precisely why a stale stamp could sit behind a page of
   correct-looking figures. Check 23 of the
   [citation gate](check_proposal_citations.py) closes that shape: a
   present-tense currency claim (*"the current run"*, *"the current record"*)
   stated immediately before a stamped citation must name the record that
   tree's own `LATEST` resolves to, in whichever of the three evidence trees
   the cited path itself names. Its scope and its deliberate limits — in
   particular why no word may sit between the claim and the path, and why it
   gates currency rather than content — are in
   [`docs/citation-gate.md`](../citation-gate.md).

   **Item 11 is nevertheless still UNMET**, and this document does not round
   that up. `klt signoff` renders both item-11 rows `unmet` / **`check_failed`**
   — because its grading path checks the cited LVS part before the supply spec,
   and item 4's own `mismatch` verdict (klayout-tools#1878) stops it there.
   `signoff/block-manifest.json` item 11 still pins #677's
   `20261017-193237-9522693e/erc.json` (28 `erc.missing_tie`, replacing the
   pre-#677 `supply_spec_disclosed_tool_limitation` state that had no `ties[]`
   declared) paired with `reports/20261001-211249-1ca34e6/lvs.json` (`mismatch`).
   Meanwhile `erc-reports/LATEST` (`20261225-094321-217c6f19`, #1323) grades
   `reports/LATEST` and checks all four n-well and both substrate `ties[]`
   entries with `erc_status: clean`, 0 findings, but is not pinned in the
   manifest. What
   changed when item 11 was first wired is the *reason*:
   [`signoff/t1-report.json`](../../signoff/t1-report.json)'s two item-11 rows
   moved from `no_evidence` to `check_failed`, with the run cited as a
   compound entry — "the ERC ran and the supplies are continuous, and the item
   still is not met" is a materially more useful statement than silence. See
   [`docs/t1-gap.md`](../t1-gap.md) and `signoff/README.md`'s "Item 11" — and
   item 10 below, which states the same report's whole scorecard (and is
   machine-checked against it) rather than only the two rows this item quotes.

   Five honest qualifications this document owes a reader — the first four
   taken from the record rather than inferred, the fifth from the decision
   record whose geometry this item grades:
   - **`GND`'s pass is geometric only.** `klt erc` models drawn wire/via
     connectivity with no device recognition, and this block's analog ground
     return is partly the p-substrate. `GND: 1 island` therefore means *the
     drawn `GND` conductor is one island*, not *every NMOS body reaches it*.
   - **`erc.missing_tie` is now computed for n-wells and the p-substrate
     (0 findings on `erc-reports/LATEST`), with stated limits.** Through #501
     (`20261001-211722-1ca34e6`), no `ties[]` was declared and the spec
     carried `ties_disclosure.kind = "tool_limitation"` because
     klayout-tools#2169 turned a correct `ties[]` on a routed standard-cell
     design into a *false* `erc.supply_short`. Issue #677 retired that
     disclosure on `klt 0.6.0` (where #2169 is fixed) and declared n-well
     `ties[]` (28 `erc.missing_tie`), #685 (on `klt 0.7.0` with marker `81/4`
     well selectors) reported 2 `erc.missing_tie`, and #684 (DR-024) and #708
     (`20261021-104830-ddc1d72`) check all four n-well entries with `erc_status:
     clean`, 0 findings and empty `skipped`/`inapplicable` lists.
     `nwell_tap_vpwr` requires the drawn marker `81/4` as its sole well
     selector. Each BOOST entry selects its well by its DR-024 tap box.
     `nwell_tap_vdd` excludes both boxes and wells marked `81/4`. Those box
     selectors put `nwell_tap_boost_p`, `nwell_tap_boost_n` and `nwell_tap_vdd`
     in `erc_coverage.checked_by_well_assertion`. Issue #1323
     (`20261225-094321-217c6f19`) declares the p-substrate ties for `GND` and `VGND`
     with `well_complement_of`; both are clean and both sit in
     `checked_by_well_assertion`. A substrate pass means at least one
     qualifying tap reaches the net, not that all taps or NMOS bodies do.
     Item 11 in `signoff/block-manifest.json` still cites #677's 28-finding
     `20261017-193237-9522693e/erc.json` beside the mismatched LVS (item 4).
   - **The ERC record is current against `reports/LATEST` (check 16
     above).** `erc-reports/LATEST` (`20261225-094321-217c6f19`, #1323) grades
     `layout/sar-adc-top/reports/20261203-015327-2ebfc40f/sar_adc_top.gds`
     (`sha256:7f768bb1…`). A newer `reports/<id>/` would make it stale again
     until `run-erc.sh` mints a fresh verdict; check 16's readout recomputes
     that word on every CI run.
   - **"One island" is not "reaches a pad" — and that gap is now closed, by
     the layout rather than by the report.** `klt erc` grades continuity, not
     whether a continuous net terminates anywhere a package could bond to. On
     2026-09-23 `GND` passed this row while having no top-level pin at all
     (`.GLOBAL GND`, absent from the netlist's own port list). Issue **#362** /
     [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) gave it
     one: a via riser on `comparator`'s own drawn `GND` pin and a met4 stub out
     to a top-level pin label, plus the matching schematic port. `GND` reads
     "1 island" before and after — the number could not move, which is exactly
     why the caveat had to be retired by changing the geometry. What DR-012
     does **not** claim: that `GND` and `VGND` are two electrical nodes. Bulk
     sky130 has no isolation between them and the composed extraction reports
     them as one net (`GND|VGND|VSS` on the current record (`20261203-015327-2ebfc40f`),
     884 devices — up from 692 before #440 and #401); the two pads are two bond
     points on one node, which is what keeps the digital return off-die.
   - **The ground plan's benefit was reasoned, not measured — and as of this
     pass it is measured, at a stated scope (added 2026-09-25, closed
     2026-09-25).** Every verdict this item reports is *connectivity*: drawn
     metal graded by a tool with no notion of impedance. Why this block draws
     that metal at all is a separate claim, and
     [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md) — the
     record that put the pad there, and which
     [DR-013](../../spec/decision-records/DR-013-analog-ground-mesh.md)'s mesh
     extends — declined to present it as evidence, in its own words: "no
     simulation in this repo measures ground-return impedance, substrate
     coupling, or bond-wire inductance… CLAUDE.md's *no claim without a
     testbench* rule applies to it." It carried that as a standing open item
     ("The impedance argument is unmeasured"), tracked as issue **#378**,
     naming the testbench that would settle it: drive the assembled
     `sar_adc_top` through package-like R+L on each of the four supply
     terminals, run `sim/full-conversion-transient/`'s own stimulus, and
     compare code errors against the ideal-ground case.
     [`sim/supply-impedance-sensitivity/`](../../sim/supply-impedance-sensitivity/README.md)
     is that testbench, landed this pass, and its first record
     (`records/20260925-073912-0e385e5.md`) is what DR-012's own "Open items"
     now cites to retire this one: at the ratified baseline corner
     (`tt_27c_1.80v`), [DR-015](../../spec/decision-records/DR-015-package-parasitic-assumption.md)'s
     package-style R+L (a *stated assumption* derived from wire geometry, not
     a package selection) moves no mid-scale captured code (**0 LSB** against
     the ideal-ground control, in every bonded/lumped-substrate arm), while
     the die-side `GND_DIE` excursion is **37.333 mV** peak-to-peak for the
     as-built R+L shape — of which a strict one-element ablation
     (`package` vs `package-r-only`, R unchanged, only `L` zeroed) attributes
     **37.274 mV** of it to the bond inductance alone (`0.059 mV` remains with
     `L = 0`), and **10.779 mV** to a lumped, on-die-only substrate return of
     this same record's stated order. So DR-012's reasoning is now a
     measurement at this one corner, not only prose — real impedance,
     inductance-dominated, not (yet) fatal to a captured code at this
     magnitude.
     **This closes the item at a stated scope, not without residue — and the
     residue has a tracker of its own (pointer added 2026-09-25).** This
     section's rule is that each item points at the issue that already owns
     the work rather than inventing new tracking for it; this retirement's
     leftovers were the one place that rule was not being kept. Issue **#409**
     was where they lived — **it has since closed (2026-09-26); the dated
     update below states what that does and does not change.** It names four
     items, of which this paragraph previously stated two: the nine-point
     ratified corner grid **has since been run in full** (this clause read
     "deferred" against the campaign's
     own "Subset-corner justification" — a shared-host policy against a local
     multi-corner ngspice grid, `klt sim`'s request/response contract not
     being able to mint a record in this repo's own format, and the batch
     fleet's ngspice build sitting below `sim/toolchain.json`'s
     `ngspice_min_major = 46` pin — until `sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md`
     ran all five arms at all nine points in one session; see the "now CLOSED
     for the arm comparison" paragraph below for what it found);
     DR-012's *rejected* `no-gnd-pad` null option **has since been run** (see
     the arm census below — it cost 487 s, not the several hours the ~17×
     slice projection claimed, and priced the rejected option at +27.6 mV of
     die-side ground excursion and 0 LSB of captured code); the `R`/`L` ×
     substrate-resistance sweep **has since been walked** too, over a bounded
     box at this same corner — this clause read "absent" until 2026-09-25 and
     then "implemented but not run", and both are now behind it (the paragraph
     after next states what landed, what it cost, and the census that grades
     it); and `R_SUB`/`R_SUBX`
     remain lumped stand-ins with no extracted substrate network behind them —
     the one of the four items that has not moved at all, and — see the
     update below — the one item #409's own final text still called open the
     day the issue itself closed.
     Neither a worst-corner claim nor a priced-rejected-option claim may be
     read from **this** record, and it says so in its own words; the price of
     the rejected option is a *different* record's number, which is why the
     census below is scoped to one record at a time. It is also, on
     the same honesty rule DR-015 states of itself, evidence about *a* supply
     return and *a* lumped substrate stand-in of this record's own assumed
     magnitude, not a measurement of any real package or of this die's actual
     substrate.

     **Update this pass (2026-09-26): #409 itself has closed, and item 4 is
     now untracked by any open issue.** Re-checked live: #409 reports
     `state: CLOSED`, `stateReason: COMPLETED`, `closedAt:
     2026-09-26T07:03:47Z` — two seconds after PR #457 (the PR that made the
     "has since been run in full" correction above) merged at
     `2026-09-26T07:03:45Z`. This document does not credit that PR with the
     closure: PR #457's own body only says `Part of #121` and never names
     #409, and the two PRs that actually finished #409's other three items —
     `#451` and `#456` — each say in as many words that they are "Part of
     #409, not a closing PR," precisely because item 4 was still open when
     they merged. So the mechanism behind the close is not stated here,
     because no committed text in this repo names one; only the forge-side
     fact (closed, `COMPLETED`) is. #409's own body is unmoved by its
     closure — items 1-3 read `[x]` with the PR citations already quoted
     above, item 4 still reads `[ ]`, and the issue's own closing line still
     reads "Still open: item 4 only," restating the same two blocking
     grounds this document already carries (no `klt` capability computes a
     substrate network — `klt extract`/`lvs`/`components`/`precheck --help`
     name "substrate" zero times, filed generically at
     [`2AMLogic/klayout-tools#2515`](https://github.com/2AMLogic/klayout-tools/issues/2515),
     open with no upstream movement; and no pad-ring/bond-diagram layout
     exists in `layout/` for a substrate extraction to run against even if
     the tool could). A repo-wide issue search for a successor
     (`extracted substrate`, `substrate extraction`, `pad ring`) returns none
     — item 4's residue has no open tracker at all right now. Item 4's
     labels did not move with the state: #409 still carries `loom:blocked`
     even while `CLOSED`, alongside `tier:goal-supporting` and
     `loom:curated`. **Nothing in §4 moves for this**: item 4 was never
     counted as closing anything graded there, R_SUB/R_SUBX still stand in
     rather than extract, and this item's own verdict is unchanged.

     **The unrun arm is now counted, not only described (added 2026-09-25).**
     "Implemented but not run" is a claim about this campaign's *arm* axis —
     the supply-return networks its runner drives one DUT through — and that
     axis is not the PVT grid check 28 censuses. A record covering a subset
     of it is bounded by the arms it left out, exactly as `sim/README.md`
     requires a corner subset to be justified, and the campaign's own
     renderer states that per record (its "Arms this record does not contain"
     section, plus a standing omission note per arm). Nothing graded *this*
     document's version of it, so on the day #409's item 2 mints a record
     pricing the null option, the paragraph above would still read "not run"
     with every number beside it still true — the shape check 30 was added
     for, one axis over. Check 31 of the [citation
     gate](check_proposal_citations.py) now re-derives it from the runner's
     own arm table and the record's own header, in both directions:

     > of the **5** supply-return arms
     > `sim/supply-impedance-sensitivity/run_supply_impedance.py` implements,
     > the record `sim/supply-impedance-sensitivity/records/LATEST` names runs
     > **2** and leaves **3** unrun: `package-r-only`, `substrate`, `no-gnd-pad`

     The December 4 record compares `ideal` and `package` at TT/27 °C/1.80 V.
     It measures the switching clock against both die rails. The November 6
     three-arm record includes `no-gnd-pad`, so it measures what removing
     the analog ground bond changes. The four-arm run on November 6 includes
     `package-r-only` and `substrate`. The September 26 grid covers all five
     networks on the earlier schematic.
     [December clock margins](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md) ·
     [November ground-pad comparison](../../sim/supply-impedance-sensitivity/records/20261106-205217-9c9a7c9.md) ·
     [November four-arm comparison](../../sim/supply-impedance-sensitivity/records/20261106-200009-13a2d50.md) ·
     [September grid](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md)

     **The first ground-pad comparison (September 25).** The figures below
     come from the [original three-arm record](../../sim/supply-impedance-sensitivity/records/20260925-204633-7339971.md).
     PR #429 (issue #409) had landed the machinery that turns the arm into a
     price — the runner computes the `package` vs `no-gnd-pad` one-element
     ablation and refuses to present an unpaired `no-gnd-pad` row as one — and
     minted no record, because the run was believed to be the several-hour one
     #409 describes. It was not: **487 s, 1.67× the `ideal` control and less
     than the `package` arm's 678 s** in the same record. The ~17×-per-ns
     figure behind "several hours" came from a truncated calibration slice,
     which prices this deck's start-up transient rather than the steady-state
     conversions the stimulus spends its span on; the cost-probe route is a
     convergence and runnability check, and this document should not have
     carried its projection as a reason an arm could not be run. The
     measurement itself: deleting DR-012's analog ground pad costs
     **+27.6 mV** of die-side `GND_DIE` excursion (**65.237 mV** against the
     `package` arm's **37.590 mV**, 1.74×) and **0 LSB** of captured code, at
     one corner and at DR-015's lumped `R_SUB`/`R_SUBX` = 30 Ω stand-in — a
     number about *a* substrate-only return of that order, undecoupled, not
     about this die's substrate. **No §4 row, verdict, Target or Status moves
     on it**: the Power row's citation list gains the record (check 3's
     freshness rule) and nothing it grades changes, because this campaign
     measures a difference against an ideal-source control rather than a
     spec-row quantity.

     **The sweep box is counted too — first as committed-but-unrun, then as
     walked, both on 2026-09-25 (corrected twice in one day).** The
     residue paragraph above said, until this pass, that *no* `R`/`L` ×
     substrate-resistance sweep existed. That stopped being true at
     2026-09-25T15:29Z, when PR #432 (issue #409, its third item) landed
     [`--sweep`](../../sim/supply-impedance-sensitivity/README.md) — a
     bounded 2-D box around DR-015's single assumption point, on the as-built
     `package` topology: **3** bond-inductance multipliers (`0×`, `1×`, `10×`
     of DR-015's per-terminal value) × **3** lumped substrate-link `R_SUBX`
     values (`3`, `30`, `300` Ω, a decade either side of DR-015's assumed 30)
     = **9** grid points, plus the same `ideal` control, and *anchored*: the
     `1× / 30 Ω` point is card-for-card the committed `package` arm and the
     `0× / 30 Ω` corner is `package-r-only`, asserted before the run starts,
     again at record-write time, and pinned by
     [`sim/tests/test_supply_impedance.py`](../../sim/tests/test_supply_impedance.py).
     A row of the grid moves only `L` and a column only `R_SUBX`, so either
     may be attributed to its own mechanism — DR-015 item 5's requirement,
     satisfied by construction rather than argued after the fact.

     **The box has since been walked (2026-09-25, later still).** What was
     owed after PR #432 was the measurement itself, and
     `sim/supply-impedance-sensitivity/records/20260925-164447-722fcb0.md`
     is it: the ten decks of the default box, sequential, at `tt_27c_1.80v`,
     **3049 s** of wall clock, every point converged. What it found is a
     **bounded null on codes** — worst `|Δ code|` = **0 LSB** at all **9**
     grid points, out to `L = 10×` DR-015's bond inductance and `R_SUBX`
     across two decades — while the die-side analog-ground excursion keeps
     climbing behind it: `0.059 mV` → `37.590 mV` → `99.749 mV` along the
     `R_SUBX = 30 Ω` column, worst **111.622 mV** (≈31.8 LSB, undecoupled by
     construction) at `10× / 300 Ω`. Read that as *the threshold is outside
     this box*, not as *there is none*: the record says so in its own words,
     and the `R_SUBX` axis is non-monotonic between the `1×` and `10×` rows,
     so neither axis may be quoted as a trend on its own. The sweep's writer
     deliberately never moves
     `sim/supply-impedance-sensitivity/records/LATEST` (it supersedes
     nothing, so the arm-comparison record stays the one DR-012 and §4's
     Power row cite). **No §4 row, verdict, Target or Status moves here
     either**: the box is a sensitivity map around DR-015's assumption
     point, and no `spec/target-spec.md` row is graded by it.

     **The cost probe PR #432 bought can now be graded against the run it
     priced.** `--cost-probe` re-ran each grid point's own deck over a
     truncated transient and concluded that **no point exceeds its own
     anchor** — the `10×` inductance row *cheaper* than DR-015's assumption
     point, not dearer, because more `L` lowers the bond-wire resonance and
     so relaxes the solver's timestep. The full run says the **decision** was
     right (the `10×` row is not the unaffordable row) and the **per-point
     numbers** were not a forecast: that row came in at up to `1.16×` the
     anchor against a predicted `0.47–0.96×`, so three points do exceed the
     anchor rather than none, a truncated slice being exactly the part of the
     transient that does not pay for the ring-down `L` scales. The box total
     was the transferable part: `≈ 7.0` anchors predicted, **7.8** measured
     (≈ 2.7 h scaled by the `package` arm's committed **1261 s** run, against
     the **≈ 2.5 h** projected). Read all of those as **wall clock, not
     evidence**: they live in the campaign's README rather than in a
     `records/` entry because a probe measures nothing about this block by
     construction (the committed fragment's `.meas` cards sit outside the
     sliced span, which is why `--cost-probe --record` is refused outright).

     **Why nothing already in the gate could have caught that clause.** A
     sweep record is, by the design above, never
     `sim/supply-impedance-sensitivity/records/LATEST` — so checks 3, 4, 6
     and 23, which grade pointers and stamps, cannot see one arrive. It runs
     at one corner, so check 28's PVT-grid census would not move. It carries
     no `- **Arms**:` line at all, so check 31's census immediately above
     would not move either. Check 32 of the [citation
     gate](check_proposal_citations.py) grades the axis those three leave
     uncovered, re-derived from the runner's own box definition and from any
     sweep record's own `- **Grid**:` header, in both directions:

     > of the **9** grid points the default `--sweep` box in
     > `sim/supply-impedance-sensitivity/run_supply_impedance.py` defines
     > (**3** bond-inductance multipliers × **3** substrate-link
     > resistances), the records under
     > `sim/supply-impedance-sensitivity/records/` carry **9**, in **2**
     > sweep records: `20260925-164447-722fcb0`, `20261106-204230-c94d302`

     That census has now moved, which is what check 32 was added to notice:
     it read `0` of `9` when the mode was committed and unrun, and reads
     `9` of `9` since #409's third item was paid for. DR-015's own "Open
     items" moved with it — its "No `R`/`L` sweep" entry is struck through
     and marked **CLOSED at a stated scope**, naming the box that closed it
     and, just as explicitly, what a *bounded* null does not license outside
     that box. The other three items #409 tracks are untouched **by this
     record**, which is not the same as still open, and this clause said the
     second of those things until 2026-09-26: the `no-gnd-pad` record (#409
     item 2) was paid for separately and is ticked on the issue — the
     paragraph three above states its numbers — so listing it here as open
     contradicted this document's own text. **Item 1 has since closed too, for
     the arm comparison (2026-09-26), which leaves item 4 as the only one of
     the four still open.**
     [`sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md`](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md)
     runs all five arms at all nine ratified points in one session — the
     nine-point grid this item and DR-015's own "Open items" both used to
     name as deferred. It supersedes nothing (it runs DR-017's decoupled
     netlist, a different DUT from every earlier record of this campaign, so
     `records/LATEST` does not move to it), and within itself: the as-built
     `package` arm's worst die-side `GND_DIE` excursion is **13.964 mV**
     peak-to-peak at `ff_27c_1.80v` (9.709 mV at the `tt_27c_1.80v` baseline,
     7.710 mV at its lowest, `tt_27c_1.62v`); the rejected `no-gnd-pad` arm is
     worse at every point, worst **17.055 mV** also at `ff_27c_1.80v`; the
     on-die-only `substrate` return worst is **9.643 mV** at `tt_27c_1.98v`;
     `package-r-only` never exceeds **0.070 mV**, also at `tt_27c_1.98v` — so
     bond inductance, not resistance, is the dominant term at every corner,
     not only the baseline. The `±0.25·V_REF` codes do not move in any arm at
     any of the 45 runs; the mid-scale `+0.00·V_REF` input, which sits on the
     511/512 code boundary, moves by at most 1 LSB in the bonded arms, at
     three corners (`sf_27c_1.80v`, `tt_-40c_1.80v`, `tt_125c_1.80v`). One
     exception is deliberately not folded into that null: `package-r-only` at
     `fs_27c_1.80v` reads captured code `505` against the control's `511` — a
     6-LSB move on the one arm with 0.057 mV of ground excursion, ~200×
     *less* than arms that still read `511` there, so the supply-return
     mechanism this campaign measures cannot be the cause. It reproduced bit
     for bit on an uncached re-run and is tracked on its own, per this
     section's rule that an open item points at the issue that already owns
     the work, as **#455** — filed by the same PR that minted this record, so
     no second tracker is opened here for it. **#455 has since closed
     (2026-09-26), and its answer retires the whole `+0.00·V_REF` column as a
     sensitivity metric rather than explaining the 6 LSB.**
     [`sim/supply-impedance-sensitivity/records/20260926-162049-476a8ab.md`](../../sim/supply-impedance-sensitivity/records/20260926-162049-476a8ab.md)
     re-ran that point's own committed deck and its control on a second host at
     the pinned PDK commit: the `ideal` control reproduced to every printed
     digit, and the `package-r-only` point did **not** — it read the control's
     511, with its per-rail currents on the control's values. With per-bit-trial
     comparator-margin probes on every variant, the mid-scale conversion has
     exactly one decision anywhere near its threshold — the **sign bit**, at
     about **1 µV** (`0.0003 LSB`), three orders of magnitude inside DR-004's
     stated `1.0148 mV` input-referred noise budget — while all nine magnitude trials are
     presented with ≥ **1.49 LSB**. Since `DOUT9` gates all nine `SELn`/`SELp`
     pairs and the offset-binary recode, a disturbance there re-runs the whole
     magnitude search rather than nudging one bit, which is why a *multi*-LSB
     mid-scale code is its expected signature.
     [DR-018](../../spec/decision-records/DR-018-midscale-code-metastable-msb.md)
     states the consequence: this campaign's supply-return claims rest on the
     die-side excursions and on the `±0.25·V_REF` codes, and no mid-scale code
     delta — the 6 LSB or the 1 LSB — may be quoted as a sensitivity of a
     supply-return, package-parasitic or decoupling mechanism. Every excursion
     figure in this paragraph is unaffected. What stays open is item 4 alone
     (an extracted substrate network), for the reason it states; DR-015's own
     "Open items" carries this same item 1 retirement in its own words, struck
     through and marked **CLOSED for the arm comparison**.

     **A third axis of the same campaign has since been walked, and it is a
     different experiment from the box above rather than a re-run of it
     (2026-09-26).** The 2-D box moved the lumped substrate resistor on the
     as-built `package` topology, where `GND` has a bond of its own and that
     resistor is a secondary shunt next to it — which is why the box's own
     record said an `R_SUB` *return* sweep was still owed, and why DR-015's
     claim that its `no-gnd-pad` arm is "*entirely* a function of `R_SUB`"
     was still prose. PR #445 (the residual of #409's third item) is the
     ladder that settles it:
     [`20260926-000929-ce12f9b`](../../sim/supply-impedance-sensitivity/records/20260926-000929-ce12f9b.md)
     re-runs DR-012's **rejected** `no-gnd-pad` topology at `3`/`30`/`300 Ω`
     of lumped substrate return — the same constant over the same decade, but
     where, with no analog-ground bond at all, that one resistor carries the
     *entire* return current — with all three bonded terminals held at
     DR-015's R+L, plus the `ideal` control, at `tt_27c_1.80v`. Its `30 Ω`
     rung is card-for-card the committed `no-gnd-pad` arm, asserted in code
     before the run and again at record-write time. What it found: **0 LSB**
     of mid-scale captured-code movement at every rung, while the die-side
     analog-ground excursion goes `72.130` → `67.307` → `137.093 mV`
     peak-to-peak — **non-monotone**, so `3 Ω` is *worse* than the assumed
     `30 Ω`, not better, and a 100× change in the stand-in moves the
     excursion by only `1.90×`. That measurement **falsifies half** of the
     DR-015 prose it was run to test: the dependence is real, but "with a
     small `R_SUB` it looks harmless" is not what the ladder measures.
     DR-015's "Open items" carries the retirement in its own words, struck
     through and marked **CLOSED at a stated scope**. **No §4 row, verdict,
     Target or Status moves on it**, for the same reason as the box above: a
     sensitivity ladder around a stated assumption grades no
     `spec/target-spec.md` row, and the null it reports is *bounded* to
     `3–300 Ω` at one corner on an undecoupled die.

     **That ladder also carries a reading rule this whole item is now bound
     by, and it is not about the ladder.** DR-015's Consequences gained a
     second item from the same record: the four committed records of this
     campaign happen to span two hosts, and comparing the decks they share
     shows that while a given deck is **bit-identical within** a host, *across*
     hosts the averaged supply currents agree to `~0.1 %` and a peak-to-peak
     does **not** — `0.69 %` on the bonded `package` ground, `3.2 %` on the
     unbonded one — because a `pp` is read off whichever timesteps an adaptive
     solver happened to place (`sim/supply-impedance-sensitivity/README.md`,
     "Reproducing a deck across hosts"). So **a `pp` may only be subtracted
     inside one record**, and a cross-record `pp` gap of a few percent states
     nothing at all. Every excursion subtraction this item makes already obeys
     that, which is worth showing rather than asserting: the `+27.6 mV`
     ground-pad ablation is two arms of one record, the
     `0.059`/`37.590`/`99.749`/`111.622 mV` column is the sweep record's own,
     and the `37.274`/`10.779 mV` attributions are the four-arm record's own.
     It is stated here so that a future pass reaching for the *obvious*
     comparison — the ladder's `67.307 mV` anchor rung against the four-arm
     record's `65.237 mV` `no-gnd-pad` arm, two records that are card-for-card
     the same network — does not read that `2.070 mV` as a measurement. It is
     within the cross-host `3.2 %` this rule exists for.

     **Why nothing already in the gate could have caught that either — the
     same blind spot, a third axis over.** A ladder record is the *union* of
     what checks 31 and 32 each miss: it never becomes
     `sim/supply-impedance-sensitivity/records/LATEST` (it supersedes
     nothing, so checks 3, 4, 6 and 23 see no pointer move), it runs at one
     corner (check 28 does not move), it carries no `- **Arms**:` line (check
     31 does not see it) and no `- **Grid**:` line (check 32 does not see it
     either). Check 34 of the [citation gate](check_proposal_citations.py)
     grades it, re-derived from the runner's own ladder constant and from any
     ladder record's own `- **Ladder**:` header, in both directions:

     > of the **3** substrate-return magnitudes the default `--null-sweep`
     > ladder in
     > `sim/supply-impedance-sensitivity/run_supply_impedance.py` defines on
     > DR-012's rejected `no-gnd-pad` topology, the records under
     > `sim/supply-impedance-sensitivity/records/` carry **3**, in **2**
     > ladder records: `20260926-000929-ce12f9b`, `20261106-210301-71ce36d`

     Read that census the way checks 31 and 32 already read themselves: it
     is a statement about *this runner's default ladder*, not about the
     magnitudes a real substrate takes. Widening the runner's ladder without
     walking it drives the census back below full, which is the point — and
     the rung count going to full does **not** retire #409's item 4, because
     every rung of it is still the same single lumped stand-in with no
     `klt extract` behind it.

     This retirement is **not** what turns check 25's own ground-return
     census (below) non-zero, and that is itself worth stating rather than
     leaving a reader to expect it: that check's `SIM_DECK_GLOB` scans
     committed `**/*.spice` files under `sim/` — the fixed testbench
     fragments and DUT netlist snapshots this repo authors once and reuses —
     while the campaign's per-arm `R + L` networks are assembled at run time
     into `.cir` decks (committed as evidence in
     `sim/supply-impedance-sensitivity/corners/`, alongside the `.spice`
     snapshot of the renamed DUT netlist that check 25 *does* see, which is
     why the deck count below still moves by one):

     > across the **338** SPICE decks under `sim/`, **0** carry an inductor
     > card

     (336 → **338** on 2026-12-30: issue #811's two
     `supply-impedance-sensitivity` replay records each committed a copy of
     their predecessor's DUT netlist snapshot. As above, the `R + L` networks
     are in the `.cir` decks, which this count does not scan.)

     (164 → **165** on 2026-10-03: issue #525's PR #533 added
     `sim/comparator-decision/testbench/comparator_core_extracted.spice`, a
     post-layout comparator DUT fragment for the offset-bisect testbench. It
     carries no inductor card and models no ground-return path, so the count
     moves and the qualification does not. 165 → **166** the same day: issue
     #525's follow-up run of that testbench committed its DUT netlist snapshot
     `sim/comparator-decision/netlist-snapshots/20261003-084648-c42c815.spice`
     -- the same extracted fragment plus its instantiation, again with no
     inductor card. 167 → **168** on 2026-10-09: issue #603's PR #606
     added `sim/full-conversion-transient/testbench/coherent_sine_tb_fragment.spice`,
     a coherent-sine stimulus fragment whose supplies are the same ideal DC
     sources as the DC-input fragment -- no inductor card, no ground-return
     model. 168 → **170** on 2026-10-10: issue #605's first coherent-sine
     record committed the exact fragment that ran beside its log and the
     frozen netlist snapshot, two more copies of decks already counted in
     kind, again with no inductor card. 188 → **190** on 2026-10-10: issue
     #621's conversion-trace coherent-sine record committed its fragment
     and netlist snapshot the same way -- two more copies of decks already counted in kind, with
     no inductor card and no ground-return model. 201 → **204** on
     2026-10-11: issue #638's DR-023 reference re-mint committed the DC
     campaign's netlist snapshot and the coherent-sine record's fragment and
     snapshot. These are three more copies of decks already counted in kind,
     again with no inductor card. 204 → **205** on 2026-11-01: issue #756's
     CDAC gain-error reanalysis record committed one more netlist snapshot, a
     copy of a deck already counted in kind, again with no inductor card and
     no ground-return model. 205 → **212** the same day: issue #754's
     `sim/top-plate-cpar/` campaign committed six per-variant testbench decks
     (`requests/*.tb.spice`) and the frozen DUT netlist snapshot for its
     record. These are seven more copies of decks already counted in kind: AC
     capacitance probes of the as-committed netlist and its load-deleted
     variants, with no inductor card and no ground-return model. 212 → **213**
     on 2026-11-06: issue #564's `klt sim` request for the CDAC transfer bench
     committed one more deck, `sim/cdac-array-transfer/testbench/klt/tb_body.spice`,
     a two-line wrapper that sets `vdd_val` and `.include`s the existing
     `tb_cdac_array_transfer.spice`; it carries no inductor card and models no
     ground-return path, so the count moves and the qualification does not. 213 → **223** on 2026-11-06: issue #810's re-runs of the local-slice records committed ten more `.spice` files (nine per-record netlist snapshots and one coherent-sine fragment copy), all copies of decks already counted in kind; the census still reads **0** inductor cards. 223 → **225** on 2026-11-06: issue #814's two replay-control records committed one netlist snapshot each (`sim/sampling-frontend/netlist-snapshots/20261106-223403-31f2f3f.spice` and `sim/supply-impedance-sensitivity/netlist-snapshots/20261106-224934-31f2f3f.spice`), two more copies of decks already counted in kind, again with no inductor card and no ground-return model. 225 → **229** on 2026-11-13: issue #841's `sim/reference-drive-budget/` campaign committed two records, each with its submitted circuit body and the frozen netlist snapshot of the same body — four decks, of a new kind — the whole ADC with a series *resistor* on each reference pad — which is exactly why they move the count and not the qualification: the impedance they add is resistive only, so none carries an inductor card, and all leave `VGND`/`GND` on ideal sources at the die, so none models a ground-return path either. The second record supersedes the first on the same cached `klt sim` report — a correction to the record's wording, not a re-simulation — and `sim/` being append-only, its decks are committed beside it rather than replacing the first record's. 229 → **231** on 2026-11-13: issue #847's `sim/input-drive-budget/` campaign committed its record's submitted circuit body and the frozen netlist snapshot of the same body — two decks, the sampling front end with a series *resistor* on each of `VINP`/`VINN`, so for the same reason they move the count and not the qualification: the added impedance is resistive only, so neither carries an inductor card, and both leave `VGND`/`GND` at the die on the ideal `0` node, so neither models a ground-return path. 231 → **239** on 2026-11-13: issue #881 ported `sim/vcm-drive-budget/`'s `--corners` paths from a local `ngspice` loop to `klt sim` and re-minted its four full-PVT-grid records, each committing its submitted circuit body and the frozen netlist snapshot of the DUT fragment — eight decks, all of a kind already counted: the sampling front end with a series *resistor* (and, on the `C_decouple` legs, a shunt *capacitor*) on `VCM`. The added impedance is resistive and capacitive only, so none carries an inductor card, and all leave `GND` at the die on the ideal `0` node, so none models a ground-return path either; the count moves and the qualification does not. 239 → **240** on 2026-11-15: issue #913's converging-range input sweep added `sim/full-conversion-transient/testbench/input_sweep_tb_fragment.spice`, a parameterized variant of the same experiment's DC-input fragment — the same ideal sources with the differential input lifted into a top-level `.param` the `klt sim` request sweeps; no inductor card and no ground-return model. 240 → **242** the same day: that sweep's record committed its submitted circuit body and the frozen netlist snapshot of the same body, two more copies of decks already counted in kind — the whole ADC with its differential input on the `.param` instead of per-conversion literals, every source ideal at the die — again with no inductor card and no ground-return model, so the count moves and the qualification does not. 242 → **243** on 2026-11-15: merging origin/main into this branch brought in issue #912's PR #938, which committed one more netlist snapshot (`sim/cdac-array-transfer/netlist-snapshots/20261115-014818-7adcfe77.spice`), a copy of a deck already counted in kind — again with no inductor card and no ground-return model, so the count moves and the qualification does not. 243 → **245** on 2026-11-21: issue #1023's row-evidence run of the behavioral sequencer campaign committed its submitted `klt sim` circuit body (`sim/sar-sequencer-behavioral/corners/20261121-073156-75b91e85/request/tb.spice`) and the frozen netlist snapshot of the same DUT (`sim/sar-sequencer-behavioral/netlist-snapshots/20261121-073156-75b91e85.spice`) — two copies of a deck already counted in kind, the standard-cell sequencer bench on ideal rail and stimulus sources plus testbench-only margin helpers, with no inductor card and no ground-return model, so the count moves and the qualification does not.)

     255 → **257** on 2026-11-23 (merge with `main`): issue #1023's 2026-11-21
     row-evidence record committed its request deck
     (`sim/sar-sequencer-behavioral/corners/20261121-073156-75b91e85/request/tb.spice`)
     and DUT netlist snapshot, two more copies of decks already counted in
     kind, with no inductor card and no ground-return model.

     259 → **260** on 2026-11-23 (merge with `main`): issue #1014's item-5
     `klt sim` noise request committed one more deck,
     `sim/comparator-decision/testbench/klt/tb_body.spice`, the comparator noise
     campaign's reduced sub-model transcribed device-for-device with ideal
     supplies and an AC stimulus source; it carries no inductor card and models
     no ground-return path, so the count moves and the qualification does not.
     260 → **262** on 2026-12-04: issue #1213 added
     `sim/comparator-decision/testbench/klt/tb_body_balanced.spice` and its
     netlist snapshot
     `sim/comparator-decision/netlist-snapshots/20261204-100428-0cb59e70.spice`
     (the same reduced sub-model with ideal supplies and coupled `±0.5 V` VCVS
     AC drive; no inductor card and no ground-return path).
     263 → **265** on 2026-12-19: issue #836's `sim/shared-bus-reference-drive/`
     record committed its request deck
     (`sim/shared-bus-reference-drive/corners/20261219-213927-64744b17/tb.spice`)
     and its frozen DUT netlist snapshot — two more copies of decks already
     counted in kind, the full-conversion deck with the reference pads behind
     a switch, a bus capacitance and a source impedance; no inductor card and
     no ground-return path.
     267 → **268** on 2026-12-26: issue #757's import of the full-conversion
     DC reference campaign record `20261226-163824-9b7df16` committed its
     per-record DUT netlist snapshot,
     `sim/full-conversion-transient/netlist-snapshots/20261226-163824-9b7df16.spice`
     -- byte-identical to the snapshot of `20261011-112119-188e94c` and to
     `design/sar_adc_top.spice` on `main` (sha256 `3a519b41…`), a deck already
     counted in kind; it carries no inductor card and models no ground-return
     path, so the count moves and the qualification does not.
     268 → **270** on 2026-12-27: issue #811's `sequencer-logic-delay` batch
     replay record `20261227-160801-b37a77b5` committed its one shared
     `klt sim` deck body
     (`sim/sequencer-logic-delay/corners/20261227-160801-b37a77b5/request/tb.spice`)
     and its frozen DUT netlist snapshot -- byte-identical to the predecessor's
     snapshot of `20260906-230516-0904419` (sha256 `699c60e1…`), the sequencer
     with ideal CLK/RST_B/COMP_OUT sources, a deck already counted in kind; it
     carries no inductor card and models no ground-return path, so the count
     moves and the qualification does not.
     270 → **277** on 2026-12-27: issue #811's `top-plate-cpar` batch replay
     record `20261227-190923-ace0b254` committed the predecessor's six
     per-variant testbench decks, byte for byte
     (`sim/top-plate-cpar/corners/20261227-190923-ace0b254/requests/*.tb.spice`),
     and its frozen DUT netlist snapshot -- byte-identical to the predecessor's
     snapshot of `20261101-183325-60421e38` (sha256 `301cf928…`), the as-committed
     top with its hold-state testbench sources, decks already counted in kind;
     they carry no inductor card and model no ground-return path, so the count
     moves and the qualification does not.

     277 → **284** on 2026-12-28: issue #811's `cdac-bit-trial-settling` batch
     replay record `20261228-034633-3bb89eb7` committed its six `klt sim` deck bodies
     (`sim/cdac-bit-trial-settling/corners/20261228-034633-3bb89eb7/requests/*.tb.spice`)
     and its frozen DUT netlist snapshot -- byte-identical to the predecessor's
     snapshot of `20261001-140017-7487784`, the CDAC-array reduction with ideal
     sources and switches, a deck already counted in kind; it carries no inductor
     card and models no ground-return path.
     284 → **304** the same day: issue #1361's diagnostic record
     `20261228-042707-988d7651` committed twenty more `.spice` files under
     `sim/cdac-bit-trial-settling/diagnostics/20261228-042707-988d7651/` --
     seventeen single-corner probes of the predecessor's `ff_27c_1.80v` bit 8/rise
     settling deck and three `.tb.spice` copies of the replay's bit 8/rise body.
     These decks carry no inductor card and model no ground-return path.
     304 → **306** on 2026-12-28: issue #811's `comparator-decision` batch
     replay record `20261228-055105-91919ee9` committed its one `klt sim` deck
     body (`sim/comparator-decision/corners/20261228-055105-91919ee9/requests/tb_body.spice`,
     byte-identical to the sign-off request's `testbench/klt/tb_body.spice`)
     and its frozen DUT netlist snapshot -- byte-identical to the predecessor's
     snapshot of `20260906-065109-eedd532` (sha256 `2b9c940d…`), the
     integration-phase reduced comparator sub-model with ideal sources, decks
     already counted in kind; they carry no inductor card and model no
     ground-return path, so the count moves and the qualification does not.
     (The nine `corner.cir` decks the worker generated are committed beside the
     report as raw evidence; check 25's glob reads `*.spice`, so they are not
     counted.)
     306 → **308** on 2026-12-28: issue #811's `sampling-acquisition-settling`
     batch replay record `20261228-075355-1e55e9e9` committed its one `klt sim`
     deck body (`sim/sampling-acquisition-settling/corners/20261228-075355-1e55e9e9/requests/tb_body.spice`,
     the predecessor's committed deck circuit with its supply-derived literals
     spelled on a parameter) and its frozen DUT netlist snapshot --
     byte-identical to the predecessor's snapshot of `20260908-051436-6ccd72d`
     (sha256 `36754e3c…`), the post-#236 sampling front end with ideal sources;
     decks already counted in kind, no inductor card and no ground-return
     model, so the count moves and the qualification does not. (The nine
     `corner.cir` decks the worker generated are committed beside the report as
     raw evidence; check 25's glob reads `*.spice`, so they are not counted.)
     308 → **312** on 2026-12-28: issue #811's `sampling-cdac-handoff` batch
     replay record `20261228-090332-48830138` committed its three `klt sim` deck bodies
     (`sim/sampling-cdac-handoff/corners/20261228-090332-48830138/requests/{grid,prev_code_zero,prev_code_alt}/tb_body.spice`,
     the predecessor's committed deck circuit -- and the unchanged generator's
     two code-state control decks -- with their supply-derived literals spelled
     on a parameter) and its frozen DUT netlist snapshot -- byte-identical to
     the predecessor's snapshot of `20261001-135431-7487784` (sha256
     `897aff98…`), the post-#236 sampling front end and the DR-019 CDAC array
     with ideal sources; decks already counted in kind, no inductor card and no
     ground-return model, so the count moves and the qualification does not.
     (The eleven `corner.cir` decks the workers generated are committed beside
     the reports as raw evidence; check 25's glob reads `*.spice`, so they are
     not counted.)
     312 → **323** the same day: issue #811's `sampling-cdac-handoff` end-of-SAMPLE
     replay record `20261228-103906-0aa9bf69` committed its ten `klt sim` deck
     bodies (`sim/sampling-cdac-handoff/corners/20261228-103906-0aa9bf69/requests/*/tb_body.spice`)
     and its frozen DUT netlist snapshot — decks already counted in kind, with no
     inductor card and no ground-return path.
     323 → **327** on 2026-12-28: issue #811's two `cdac-array-transfer` batch
     replay records `20261228-161817-c98d27e1` and `20261228-162006-c98d27e1`
     each committed their one `klt sim` deck body
     (`sim/cdac-array-transfer/corners/<record>/tb_body.spice`, the
     predecessor's frozen DUT fragment behind a `vdd_val` parameter) and their
     frozen DUT netlist snapshots -- byte-identical to the predecessors'
     snapshots of `20260821-062504-433a294` (sha256 `37bf4af0…`) and
     `20261001-120402-d24f700` (sha256 `6a256126…`), the CDAC array with ideal
     sources, decks already counted in kind; they carry no inductor card and
     model no ground-return path, so the count moves and the qualification does
     not. (The eighteen `corner.cir` decks the workers generated are committed
     under each record's `decks/` as raw evidence; check 25's glob reads
     `*.spice`, so they are not counted.)
     327 → **329** on 2026-12-28: issue #811's two `cdac-array-transfer` Monte
     Carlo replay records `20261228-204505-5db9aaa5` and `20261228-204819-976fcee7` each
     committed their frozen seed-1 deck snapshot, decks already counted in kind
     with no inductor card and no ground-return path. (Their 160 submitted
     decks are not committed.)
     329 → **331** on 2026-12-29: issue #811's two `full-conversion-transient`
     replay records `20261229-134758-65a22c49` and `20261229-144715-9dadbdb0`
     each committed their frozen DUT netlist snapshot, with no inductor card.
     (Their submitted `*.cir` decks are not `*.spice` and are not counted.)
     Issue #1021 (PR #1049) adds five frozen CDAC netlist snapshots under
     `sim/cdac-array-transfer/netlist-snapshots/` (`20261122-103440-000e61e7`
     and four corrections of the same fragment), with no inductor card and no
     ground-return impedance: 331 → **336**.

     Read this census the way it already reads itself: **a floor on the gap,
     not a proof of it, and it never claimed to be the thing that retires
     DR-012's item** — the record above does that, by citation, and this
     paragraph is what keeps the two from being mistaken for each other. What
     the census still correctly says is that no *committed, reusable* deck
     hard-codes ground-return impedance into the block's own fixed testbench
     material; the impedance this pass measured lives in a per-run,
     per-corner assembly instead, which is exactly what a *sensitivity*
     campaign (as opposed to a permanent testbench change) is supposed to
     produce. **No §4 verdict moves**: no `spec/target-spec.md` row grades
     ground-return impedance, and adding one here to hold this gap would be a
     spec change, which this document does not make.

     **The word every excursion figure above is qualified by now has an owner
     (added 2026-09-26; its enumeration corrected the same day).** `0.059`,
     `10.779`, `37.274`, `37.333`, `37.590`, `65.237`, `67.307`, `72.130`,
     `99.749`, `111.622` and `137.093 mV` are each an **undecoupled** upper
     bound, and that is not this document's gloss on them —
     [DR-012](../../spec/decision-records/DR-012-analog-ground-pad.md)'s own
     Consequences attach the qualifier to its `65.237 mV` figure and defer for
     it to "the last open item", and
     [DR-015](../../spec/decision-records/DR-015-package-parasitic-assumption.md)
     carries the same item forward in the same words. §7's rule is that an
     open item points at the issue that already owns the work; for this one
     there was no issue to point at, which is why the qualifier has travelled
     with every number above while naming nobody. **#431** (filed
     2026-09-25T13:47:43Z) is now that tracker — it asks for a decision record
     that sizes on-die decoupling per supply domain *or* records why none is
     needed, and for this campaign to be re-run with the result in the
     netlist. Placement of whatever it decides is split out as #440, whose own
     tracking state §7 Item 1 above carries; this paragraph does not keep a
     second copy of either issue's labels. **That list was the one thing in this
     item maintained by hand, and it is not any more (2026-09-26).** It stood at
     eight figures across two merges: written (PR #446) against a tree that did
     not yet carry the substrate-return ladder, four minutes before that ladder
     merged with three more undecoupled excursions in it (`67.307`, `72.130`,
     `137.093 mV`), then left untouched by the pass that narrated all three in
     the paragraphs above (PR #447) and added check 34 for the *axis* — so for
     one more merge it under-counted figures printed three paragraphs above it,
     and PR #452 corrected it by hand a second time. Check 34 catches the event
     that stales the list — a ladder arriving — and never the staleness, because
     it does not read the list. **Check 35** of the [citation
     gate](check_proposal_citations.py) does, re-deriving what the list owes
     from the tree rather than trusting the transcription: every figure this
     item's own narrative states above the sentence *and* a committed record of
     `sim/supply-impedance-sensitivity/records/` carries in its own
     `gnd_die pp (mV)` column *and* that record runs an **undecoupled** DUT
     netlist must appear in it. The derived list is printed by
     `python3 docs/chipalooza/check_proposal_citations.py --stats` rather than
     restated here, so this paragraph keeps no second copy of it. It is a
     **superset** test in one direction only, deliberately: the enumeration
     legitimately carries a figure no record row does (`37.274 mV` is a
     one-element ablation *attribution*), and the records legitimately carry
     interior sweep-box points this document never quotes. The two parse hazards
     #450 recorded are what the check is built around rather than around a `mV`
     scan — this document writes chains in which only the last figure carries
     its unit, and §7 states unrelated `mV` figures at the same precision
     (including the `2.070 mV` above, which is stated *in order to* say it is
     not a measurement) — because a gate that fired on legitimate prose would
     have been worse than the hand-maintained note.
     **That third condition is why none of the nine-point grid's figures belong
     in the list above, and the check is what draws the line rather than a
     reader's memory.** The `13.964`/`17.055`/`9.643`/`0.070 mV` figures the
     "item 1 has since closed too" paragraph states are from a record that runs
     DR-017's *decoupled* netlist — a different DUT `sha256` from every earlier
     record of this campaign — so they are measurements of the decoupled design
     and not undecoupled upper bounds of anything. The check reads that off each
     record's own assumption bullet and DUT hash, so the two generations cannot
     be conflated by a later pass adding either kind of figure to this item.
     [`docs/citation-gate.md`](../citation-gate.md) carries the rest of that
     reasoning, including the two guards that keep the check from passing
     vacuously in either direction.

     **What #431 does not give this item is a number, and the distinction
     matters because its own title carries one.** #431 is headlined
     `129–259 mV` of die-side analog-ground bounce over the ratified grid.
     That figure is **not from this tree and may not be read against any
     figure above**: it comes from a parallel #378 build —
     `sim/ground-return-impedance/` (not in this tree), record
     `20260925-134451-5b3f175` — that lost the race to the campaign this item
     narrates and was never merged, under a *different* package model —
     `spec/decision-records/DR-015-testbench-package-model.md`
     (not in this tree), an isolated bond-wire `2.01 nH`/`0.099 Ω` per supply
     terminal — than the `1.914 nH` package total DR-015 ratifies here. #431
     says so itself and tells a Builder to re-verify against `main` rather
     than quote it. The comparable committed numbers under this repo's own
     ratified model are the `37.590 mV` the `package` arm measures at
     `tt_27c_1.80v`, `111.622 mV` as the worst point of the bounded box, and —
     since 2026-09-26 — `137.093 mV` as the worst rung of the substrate-return
     ladder; all three above, all three cited by record. **That third figure
     changes the shape of this comparison rather than settling it, and this
     paragraph carried only the first two for one merge after the ladder
     landed.** `137.093 mV` is the same order as #431's headline band and sits
     just below its low end, which is worth saying plainly instead of leaving
     the older pair to imply this tree has nothing near it. It is still **not**
     a confirmation of #431's number, for three reasons kept distinct here: it
     belongs to DR-012's *rejected* topology (no analog-ground bond at all)
     rather than the as-built one; it sits at the `300 Ω` end of a lumped
     stand-in's two-decade ladder rather than at any assumed value; and it is
     one corner, not the ratified grid #431 quotes over. A reader wanting the
     as-built figure at DR-015's assumption point still reads `37.590 mV`.

     **The census caught its own first move, one pass later (2026-09-26).**
     When this item was written, three records carried the gap and none named a
     tracker; #431 has since landed
     [DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)
     and its two capacitors, and **DR-010 and DR-012 both struck their item and
     pointed at it** — so the census is down to two carriers, and the clause
     below is restated from the tree rather than from memory. This is exactly
     the drift no other check here could see: checks 3, 4, 22 and 23 grade
     evidence citations, check 15 grades a decision record's *Status* line and
     nothing else, and checks 31, 32 and 34 grade one campaign's own axes.
     **Check 33** of the [citation gate](check_proposal_citations.py) re-derives
     it from the records themselves, counting only *unstruck* bullets whose own
     bold lead names the gap (so DR-012's rejected-null-option item, which
     merely quotes the word "undecoupled", is not miscounted as a carrier):

     > of the **2** decision records under `spec/decision-records/` whose own
     > *Open items* still carry the on-die-decoupling gap, **0** name the
     > issue that tracks it and **2** do not:
     > `spec/decision-records/DR-015-package-parasitic-assumption.md`,
     > `spec/decision-records/DR-017-on-die-decoupling-budget.md`

     Read the remaining `0` for what it is, and note that it does **not** mean
     the gap is untracked now. Both remaining carriers are carrying something
     narrower than the original item: DR-015 carries "no decoupling is
     designed, budgeted, or modelled" as a statement about its own *testbench
     assumption*, which DR-017 changed the premise of but did not edit
     (append-only), and DR-017 carries the parts of the gap it deliberately did
     not close — layout placement (#440), and, until 2026-09-26, the unmeasured
     `package`-arm number for its own shipped value (#448) — in prose that names
     those issues without matching the census's tracker pattern. The day either
     record is restated, this clause fails CI until it is re-derived from what
     the tree then holds.

     Update (2026-10-03): DR-017 *was* restated that day, by an appended
     erratum for issue #448 (PR #548,
     [`DR-017`](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)
     "Erratum (issue #448 ...)"). It retires the remaining "#448's" pending
     pointers in that record — the `package`-arm measurement and grading are
     done (#409's `20260926-050045-8e62675` record; Amendment A), and
     `records/LATEST` intentionally stays on the undecoupled record — and
     changes no record, `records/LATEST`, coverage file or spec line. So the
     `(#448)` reference above is historical, not open work; the layout-placement
     carrier (#440) is unaffected.

     **That second part is now closed, and it cost DR-017 its central model.**
     #409's nine-point grid
     ([`20260926-050045-8e62675`](../../sim/supply-impedance-sensitivity/records/20260926-050045-8e62675.md))
     ran on the as-shipped *decoupled* netlist — it identifies it by hash,
     `6a0be472…` — so the value this design ships reads `GND_DIE` **9.709 mV**
     peak-to-peak at `tt_27c_1.80v`, **2.74× below** the `26.64 mV` that
     DR-017's own two-point `1/√C` fit predicted for it. **Amendment A** of
     [DR-017](../../spec/decision-records/DR-017-on-die-decoupling-budget.md)
     grades that refutation: the response **saturates** rather than following a
     power law, `MF = 2` already captures 98.2 % of the reduction that 16× more
     capacitance achieves, and the `≤ 1 LSB` bounce target is therefore
     unreachable at *any* on-die supply-pair capacitance rather than at a merely
     unaffordable one. The decision itself — two `cap_mim_m3_1`, `MF = 2` — is
     unchanged and better supported than before; DR-017's `1.03 nF` /
     4.7-die-area arithmetic is retracted there. The same record also supplies
     the worst corner this item never had for the decoupled design:
     **13.964 mV** (3.972 LSB) at `ff_27c_1.80v`, with at most **1 LSB** of
     captured-code movement anywhere on the grid. It is **not** a worst-case
     decoupled/undecoupled comparison — the undecoupled baseline was only ever
     run at `tt_27c_1.80v`, so that single corner remains the only like-for-like
     pair.

   **Does this move any §4 row? Not in verdict, but two rows' numbers move.**
   Item 11 is not a `spec/target-spec.md` row and no row is added for it here;
   the two sign-off-bar rows (post-layout PVT, DRC/LVS-clean GDS) stay
   UNMET/PARTIAL exactly as written. What *does* move is the DRC/LVS-clean
   row's readout — 88 mismatches, from 98, and pins 19/19/19 → 21/21/21 (#355)
   → **21/22/22** (#362) — because each new top-level supply pin is a new
   top-level pin, and §2.2's pad table carries them too. The last hop is the
   only asymmetric one: `GND` becomes a 22nd *reference* port while the layout
   still promotes 21 pins, because `GND` and `VGND` are one extracted net, and
   `matched=22` records that one layout pin answering both. And what the
   2026-09-23 pass wrote here still
   holds as the reason this item belongs in §7 at all: the brief's sign-off bar
   is about a *fabricable* assembly, and a composed top level whose digital
   section has no structural path from any top-level supply to its own cells
   was a gap this section should have been carrying and was not.

    **Open question added 2026-12-04 (§2.2.6). How will the Sky130 slot
    feed the two 1.8 V domains?** Both predecessor wrappers expose one gated
    supply and one named return port per rail. Their port lists leave the
    physical return routing open. The Challenge #4 rules list 1.8 V once.
    The ADC uses that voltage for both domains, with separate analog
    (`VDD`, `GND`) and digital (`VPWR`, `VGND`) feeds to the off-die star
    (§2.1, DR-010 and DR-012).

    In the campaign's `package` arm, each of the four terminals has its own
    bond impedance between the board and die. If Sky130 supplies both domains
    through one switch, the path would run from the board supply through the
    package bond and the on-die frame switch, then split to `VDD` and
    `VPWR`. The switch would carry the sum of the analog and digital currents.
    A change in either current would therefore change the voltage seen by both
    domains. No campaign arm models that shared switch impedance. The Sky130
    feed count, return routing and switch resistance remain open pending the
    harness wiring. [Committed package deck](../../sim/supply-impedance-sensitivity/corners/20261106-224934-31f2f3f/package__tt_27c_1.80v.cir#L344-L353)

10. **The repository's own T1 evidence-tier scorecard is machine-graded, and
    it reads 13 of 22 — stated here because this document had been quoting one
    row of it and not the total (originally 3 of 22 when this item was added
    on 2026-09-24).** Items 1–9 above each name a specific gap.
    This item names the *scorecard that counts them*, which until this pass
    appeared in this document only obliquely: item 9 quotes
    [`signoff/t1-report.json`](../../signoff/t1-report.json)'s two item-11
    rows and nothing else, so a reader could come away with the grade of the
    one item this document happened to be discussing and no idea what the
    same report makes of the other ten.

    Since 2026-09-24 (issue #345, PR #357) this block carries a committed
    `klt signoff` block manifest (`signoff/block-manifest.json`) and the
    machine-graded report it renders to (`signoff/t1-report.json`). That
    report — not prose in this document, and no longer
    [`docs/t1-gap.md`](../t1-gap.md)'s former hand-maintained item table — is
    this repository's T1 verdict of record. It is a *different* scorecard from
    §4's: §4 grades this design against the brief's own sign-off bar and
    against `spec/target-spec.md`'s rows, while this one grades it against
    `klt signoff`'s generic evidence-tier checklist. Both are reported; neither
    is used to soften the other.

    **The readout is machine-checked** (check 17 of the [citation
    gate](check_proposal_citations.py), added this pass — the third evidence
    tree, after `reports/` at check 9 and `erc-reports/` at check 16):

    > on the report `signoff/t1-report.json`, `klt signoff` **0.8.0** grades
    > **13** of **22** T1 items met, block tier **none**; the items whose cited
    > evidence was read and still failed are `1 digital`, `4 analog`,
    > `4 digital`, `6 analog`, `11 analog`, `11 digital`; and its manifest cites
    > `layout/sar-adc-top/erc-reports/LATEST` at **20261017-193237-9522693e**
    > against a pointer naming **20261225-094321-217c6f19**,
    > `layout/sar-adc-top/reports/LATEST` at **20261001-211249-1ca34e6**
    > against a pointer naming **20261203-015327-2ebfc40f**: **stale**.

    **Update (2026-12-03, issue #1162): the closing word is still `stale`.** That
    issue re-ran `layout/sar-adc-top/bin/run-flow.sh` after the #1161
    stage-helper refactor and moved `layout/sar-adc-top/reports/LATEST` to
    `20261203-015327-2ebfc40f`, while `signoff/block-manifest.json` still cites
    `20261001-211249-1ca34e6`. The manifest is not re-pointed in that PR and
    `t1-report.json` is not re-rendered, so the grade above is unchanged: it is
    the committed report's grade, whose manifest still names the superseded
    record. Re-pointing would not obviously move a row. The new record's
    `sar_adc_top.gds` is byte-identical to the one `20261027-193335-4433671f`
    holds, and its flat `lvs.json` is `mismatch` with the same 67 entries and
    66 errors, as its predecessor's was. That expectation is not a re-grade,
    and this item states the report as it stands.

    **Update (2026-10-03, later): the closing word is now `stale`.** Issue
    #103's PR #534 moved `layout/sar-adc-top/reports/LATEST` to
    `20261003-041400-571f036`, while `signoff/block-manifest.json` still cites
    `20261001-211249-1ca34e6`. The manifest is not re-pointed in that PR, and
    `t1-report.json` is not re-rendered. So the then-current 3-of-22 grade was
    the grade of the superseded record, read on that tree. Re-pointing would not
    obviously move a row. The new record's flat `lvs.json`, the shape item 4
    grades, is still `mismatch` (68 entries, the same 66 errors), and its
    `drc.json` is clean, as was its predecessor's. Item 11's ERC citation is
    itself stale (item 9's 2026-10-03 note). That expectation is not a
    re-grade, and this item states the report as it stands.

    **Update (2026-10-17, issue #678): the met count is 5, and the fifth row is
    `5 digital`.** The digital partition's two non-SPICE campaigns are new
    evidence: `sim/digital-sta/records/20261017-194050-9522693.md` (multi-corner
    static timing of the routed macros at the provisional 12 MHz period, with a
    6 GHz negative control) and
    `sim/digital-functional/records/20261017-193811-9522693.md` (zero-delay
    gate-level functional verification with a mutation campaign). The manifest's
    `5.digital` cites one `klt sta` report from the first, and `klt signoff`
    grades that one report `met`. Nothing else moved: the four failed rows are
    the same four. What that `met` does not assert is stated in
    [`signoff/README.md`](../../signoff/README.md) "Item 5, digital": the spec
    table is still DRAFT, only the nearest stock Liberty corner is graded and the
    other eight of the nine PVT points are declared gaps, the analysis is of the
    partition boundary only, and the functional run covers the routed
    `sar_sequencer` netlist rather than the later schematic (issue #680). No §4
    verdict moves because of it. The earlier 3-of-22 breakdown below has since
    been reconciled to the committed report (2026-12-13); this update preserves
    the 2026-10-17 milestone.

    **Update (2026-11-20, issue #1015): the failed list gains a sixth cited
    row, `6 analog`.** The manifest now declares the block's statistical rows
    under `spec_rows."6.analog"` and cites the two freshness-pinnable
    `klt yield` envelopes (ENOB `20261008-233032-8bc3d1f`, CDAC DNL/INL
    `20261115-014818-7adcfe77`), each pinned to its committed `.samples.json`.
    Both report `status: "fail"`, so `klt signoff` renders item 6 analog
    `unmet` / `check_failed` with both citations under `failed_citations`,
    both rows under `unratified_rows` (their target values are DRAFT), and
    the DR-020 comparator-offset term under `declared_gaps`. The met count
    does not move (13 of 22): `check_failed` is a more informative reason
    than the `no_evidence` it replaces, not a different verdict. What the
    citations assert and what would turn each row `met` are stated in
    [`signoff/README.md`](../../signoff/README.md) "Item 6". On 2026-11-20
    (before issue #1014 moved `5 analog` from `no_evidence` to
    `partial_coverage`), six rows cited evidence that was read and failed and
    three cited nothing; the reconciled breakdown below reflects the current
    committed report.

    **Update (2026-12-13, issue #121): reconciled this item's heading, closing
    grade, and bullets against `signoff/t1-report.json`.** Between 2026-09-24
    and 2026-11-23 the committed report moved from 3 of 22 to **13 of 22**
    (`8 digital` via issue #619's [`docs/characterization-report-digital.md`](../../docs/characterization-report-digital.md);
    `1 analog`, `2 analog`, `2 digital`, `9 analog`, `9 digital`, `10 analog`,
    `10 digital` via issue #676's artifact-anchored generic envelopes, while
    `1 digital` entered `check_failed` because `layout/sar-sequencer/netlist/sar_sequencer.v`
    trails `design/sar_sequencer.sch`, issue #680; `7 digital` via issue #679's
    SDF-annotated `sar_sequencer` functional run; and `5 digital` expanded to
    five citations including issue #1023's behavioral `klt sim` envelope
    `sim/sar-sequencer-behavioral/corners/20261121-073156-75b91e85/report.json`
    deriving `resolution_n`), and issue #1014 moved `5 analog` from
    `no_evidence` to `partial_coverage` by citing
    `sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json`
    (`comparator_noise` derived). Check 17 updated the quoted readout above,
    while this item's heading, closing paragraph, and bullets stayed at the
    2026-09-24 / 2026-11-20 prose. They are reconciled below and guarded by
    `sim/tests/test_proposal_t1_and_plots.py`.

    Four things that readout states, each read out of the committed report
    rather than asserted here:

    - **13 of 22 met.** The checklist is eleven T1 items graded once per
      partition (analog, digital), so 22 rows. On the committed report, the 13
      `met` rows are `1 analog`, `2 analog`, `2 digital`, `3 analog`,
      `3 digital`, `5 digital`, `7 digital`, `8 analog`, `8 digital`,
      `9 analog`, `9 digital`, `10 analog`, `10 digital` (Design sources on
      analog; Layout, DRC clean, Characterization report via
      [`docs/characterization-report.md`](../../docs/characterization-report.md)
      and [`docs/characterization-report-digital.md`](../../docs/characterization-report-digital.md),
      Testbenches shipped, and Repo hygiene on both partitions; plus
      provisional Full corner verification on digital across five citations
      including `resolution_n` derived, and partial-annotation SDF Post-layout
      verification on digital — see
      [`signoff/README.md`](../../signoff/README.md) for the scope caveats on
      each). The remaining 9 rows stay `unmet` deliberately rather than
      borrowing an unrelated passing envelope to turn one green.
    - **Unmet rows split across `check_failed`, `partial_coverage`, and
      `no_evidence`.** On the committed report, **6** `check_failed` rows —
      `1 digital`, `4 analog`, `4 digital`, `6 analog`, `11 analog`,
      `11 digital` — cite real evidence that was read and graded and did not
      pass; **1** `partial_coverage` row — `5 analog` — cites
      `sim/comparator-decision/klt-sim/20261121-010219-75b91e8/report.json`
      (`comparator_noise` derived) while carrying 3 declared gaps (`v_ref`,
      `lsb`, `sampling_cap`) and 7 unratified DRAFT rows; and **2**
      `no_evidence` rows — `6 digital`, `7 analog` — cite nothing (`6 digital`
      waits on spec ratification for `not_applicable`, and `7 analog` waits on a
      composed-block `klt pex` report under #103). "The ERC ran, the supplies
      are continuous, and the item still is not met" (item 9 above) is a
      materially different statement from silence, and check 17 plus
      `sim/tests/test_proposal_t1_and_plots.py` hold this item to the
      committed report's exact met and unmet partition: a row moving between
      `met`, `check_failed`, `partial_coverage`, and `no_evidence` is a CI
      failure until this breakdown moves with it.
    - **Block tier `none`.** `klt signoff` awards no tier, which follows from
      T1 not being complete — the T2/T3/T4 rows render `tier_not_supported`.
      Stating the word is what makes a tier appearing later a visible change
      rather than a silent one.
    - **The closing verdict word is a freshness rule nothing else in this
      repository evaluates.** `signoff/check_evidence_hashes.py` already
      re-hashes every artefact the manifest cites against the file on disk, so
      no cited evidence can be rewritten underneath the sign-off. What it
      structurally cannot ask is whether the cited record is still the one that
      tree's own `LATEST` names: a manifest pinned to a **superseded but still
      committed** record passes the hash check with every hash intact, while
      the sign-off grades a layout this repo has moved on from. Check 17 asks
      exactly that, for both trees the manifest cites, and turns the word to
      `stale` if either has moved.

    **No §4 verdict moves because of this item**, and none is claimed to. A
    13-of-22 T1 grade is not a brief verdict; it is this repository's own
    checklist reporting the same gaps §7 items 1–9 already name, counted. The
    two sign-off-bar rows stay UNMET and PARTIAL exactly as written, for the
    same reasons stated there.

11. **Two conflicts with the published `rules-4.html` text (added 2026-11-10,
    issue #121 criterion 4; detail in §2.2.1). Both are now tracked as #836,
    routed to an operator** — filed 2026-11-13 with the five routes below, the
    evidence each would need, and the published text each quote comes from. (a) The block needs 3
    dedicated pads for `VINP`/`VINN`/`VCM` and 2 more for `VREFP`/`VREFN`
    unless the harness supplies a differential reference; the published
    ceiling is 3, and the page lists a single bias voltage plus current
    sources. Resolving it needs an approved resource-list exception or a design
    change — an operator decision. (b) The page requires overvoltage protection
    on the inputs/outputs of a design that is 1.8 V on-chip but faces the
    3.3 V-periphery padframe; this design draws no such network and none has
    been assessed. **No §4 verdict moves because of this item.**

    **Routes the page itself offers for (a), enumerated 2026-11-13 (none
    adopted).** The overrun was stated above as needing "an approved
    resource-list exception or a design change"; re-reading the published text
    for the second reconciliation pass (§2.2.2), it offers four distinct
    routes plus that exception, and they do not cost the same thing:
    (i) **an approved exception** — the page's own escape hatch ("Any
    exceptions to the resource list need to be approved"), which costs nothing
    technically and is entirely an organiser/operator matter;
    (ii) **derive `VREFN` on-chip** from the single bandgap-referenced bias
    voltage (and, if useful, the up-to-2 bandgap-referenced current sources),
    which is a design change — a single-to-differential reference network that
    does not exist in this design and has not been sized or simulated;
    (iii) **put the reference behind the shared analog bus**, which this
    design leaves entirely unspent (0 of the 4 shared lines). The CDAC draws
    transient charge from `VREFP`/`VREFN` at every bit trial, and the page
    warns the shared lines are switched through "less than 5 ohms" but bussed
    to all eighteen projects and "should not be relied on for high-frequency
    analog signaling". **The series-resistance half of that warning is now
    measured** (issue #841,
    [`sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`](../../sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md)):
    the whole `design/sar_adc_top.spice` driven through a series `R_ref` on
    each reference pad, 54 units over the 9 ratified corners, each error
    referenced to that corner's own `R_ref = 0` control. `5 Ω` is a
    *simulated* point of that sweep, and at 9/9 corners it moves **no captured
    code of the four inputs that can register movement** — the fifth,
    `+0.78·V_REF`, is already clipped at full scale by the pre-existing DR-021
    droop in every control row, so it reports a zero delta whatever the
    reference does and the record excludes it (36 of the 45 corner-input pairs
    are counted; the other 9 are named and explicitly not bounded). The
    tolerance at the 1 LSB tier is 200–800 Ω per corner, one to two orders of
    magnitude above 5 Ω. **This does not by itself make the route
    claimable.** That testbench models two resistors: no bus or pad
    capacitance, no inductance, no decoupling, and none of the other seventeen
    projects' loading or switching activity — i.e. it says nothing about the
    "not for high-frequency analog signaling" half of the page's warning,
    which is the half that bears on a bussed reference. What changed is that
    the route's series-resistance objection is now answered with evidence
    rather than left open; the remaining objection is still open, and this is
    still an operator decision (#836). The neighbouring campaigns remain what
    they were — [`sim/vcm-drive-budget/`](../../sim/vcm-drive-budget/) budgets
    `VCM` and [`sim/supply-impedance-sensitivity/`](../../sim/supply-impedance-sensitivity/)
    budgets the four supply terminals, its own runner stating that
    `VREFP`/`VREFN`/`VCM` "stay ideal at the die";
    (iv) **slot sharing**, which the page invites "especially where
    padframe-facing pins are being underutilized" — this design underutilizes
    the *digital* budget heavily (2 of ≤24 inputs, 11 of ≤12 outputs) but needs
    *more* padframe-facing analog pins, not fewer, so it is on the wrong side
    of that trade, and the page notes sharing "makes it more difficult to
    independently measure the power draw of each circuit", which bears on §4's
    unmeasured Power row;
    (v) **a custom pad**, allowed "with approval" but required to match the
    foundry pads' size and configuration, abut them cleanly, ship its layout
    in this repository, and be "completely verified (DRC, LVS, and simulation)
    independently of the rest of the project" — additional layout and sign-off
    scope stacked on top of item 1, which is itself unfinished. Choosing among
    these is an operator decision (#836); route (iii) additionally needs
    evidence this repository does not have. **Still no §4 verdict moves.**

    **Harness publication at the November 13 check (§2.2.4).** The rules
    published the 1–3 dedicated-pad ceiling and said each dedicated pad's
    type would be recorded in the configuration file used to build the
    padframe. The landing page still listed the harness repository, slot
    sizes and I/O configuration as forthcoming. The published ceiling was
    therefore the basis for the proposal due November 23. The pad allocation
    and overvoltage protection remain operator decisions in #836.

    **Schedule and FAQ notes for #836 (2026-12-03, §2.2.5).** `rules-4.html`
    makes slot assignments "directly after the layout design review at the
    latest", and the schedule page places that review in the week of
    February 1, 2027. It reviews the standalone block there and the block's
    integration into the slot at the final review the week of February 22,
    2027. The FAQ asks for the pad count and which pads need a low-resistance,
    exclusive connection. Its clock-input answer asks designers to list
    which pins can be multiplexed. §2.2 counts three dedicated pads, or
    five if both references need dedicated pads. Which pins the proposal
    can offer to share remains an operator decision in #836. The FAQ warns
    that requests for exclusive pads may require arbitration. Item 14 tracks
    the proposal’s own work to set numeric resistance limits for the input
    and reference pairs in §2.2.3.

    **Schedule notes for #836 (2026-12-16, §2.2.8).** The rules and schedule
    place the layout design review in the week of February 8, 2027 and the
    final design review in the week of March 8, 2027. The schedule lists slot
    assignments with the layout review. These dates supersede the review
    weeks in the 2026-12-03 note above. The decision is unchanged:
    the rules page still says project slots "may have from one to three
    dedicated pins" and still makes slot assignments "directly after the
    layout design review at the latest", and the Sky130 harness repository
    still publishes no slot wrapper, pad map or I/O configuration.

    **Harness notes for #836 (2026-12-04, §2.2.6).** The landing page sends
    the reader to the Challenge #2 chip for the harness organisation, and
    §2.2.6 reads the slot interface in both harnesses Challenge #4's is
    developed from. In both predecessors the padframe fixes each slot at one,
    two or three dedicated pins. `VINP`, `VINN` and `VCM` fill a **three-pin
    slot** if both references are supplied another way. Dedicated `VREFP` and
    `VREFN` bring the total to five, exceeding every published slot. Route
    (i) would therefore need more than a pad-type configuration change in the
    predecessors. The Challenge #4 rules also describe configuring pad types.
    Both predecessor wrappers expose a gated supply and a named return port
    per rail. How Sky130 will feed the ADC's two 1.8 V domains remains open
    under §7 item 9. The five routes await the operator's decision in #836.

    **Operator ruling and its first campaign (2026-12-19, #836).** The
    operator ruled (`d19-w7-f7`): run the missing shared-analog-bus
    reference-drive campaign first — route (iii)'s precondition — so that
    `VINP`/`VINN`/`VCM` fit a three-dedicated-pad slot **if** shared-bus
    reference decoupling passes; and scope the 3.3 V padframe overvoltage
    clamping to the slot wrapper cell once the harness `config.txt` publishes.
    The campaign has run:
    [`sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md`](../../sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md)
    drives the whole `design/sar_adc_top.spice` with each reference pad
    behind a fixed 5 Ω switch (the published ceiling of "less than 5 ohms"),
    a swept bus capacitance `c_bus` (0 to 10 nF) and a swept bus-side source
    impedance `r_src` (0 to 3195 Ω): 171 units, one `klt sim` batch request
    over the nine ratified corners, 9/9 complete, every captured code
    referenced to that corner's own ideal-drive control row. No bus
    capacitance or source impedance is published, so both are swept axes and
    no swept value is a claim about the bus. The grid selects pairs with
    `r_src`·`c_bus` ≤ 200 ns, one fifth of the deck's discarded start-up
    conversion. The codes describe one capture at each of five input levels.
    The request includes no cycle-to-cycle convergence measurement.
    The `c_bus = 0` column re-measures the
    #841 series sweep inside the same request and agrees with that record on
    44 of 45 rows; the one exception is `sf_27c_1.80v` at 5 Ω, by 1 LSB.
    **Result.** Bus capacitance does not establish a passing regime on this
    grid. At the 0 LSB tier the largest source impedance that passes at every
    corner is 0 Ω — the switch alone — at every swept capacitance:
    `sf_27c_1.80v` and `tt_27c_1.98v` pass no `r_src` above zero at any swept
    pair. At the 1 LSB tier it is 195 Ω with no bus capacitance, 795 Ω at
    10 pF, and 195 Ω again at 100 pF (the 1 nF column is swept only up to
    195 Ω). Measured against the bare
    series drive, capacitance rescues 4 of the 24 (corner, `r_src`) pairs it
    fails at the 0 LSB tier and breaks 1 of the 21 it passes; at 1 LSB it
    rescues 3 of 12 and breaks 3 of 33. At 795 Ω and TT/27 °C/1.80 V,
    the 0 LSB grade goes fail, pass, fail at 0, 10 and 100 pF. The record therefore does not show shared-bus reference
    decoupling passing: route (iii) is not marked chosen, and the route choice
    stays with the operator (#836). The record models nothing of the other
    projects' switching or of the bus's high-frequency behaviour, so it
    answers only the RC terms of route (iii)'s objection, and it chooses no
    route and files no exception. **(b) is deferred by the same ruling:** the
    3.3 V clamp (`pfet_g5v0d10v5`/`nfet_g5v0d10v5`) is scoped to the slot
    wrapper cell, and its design issue opens when the Sky130 harness
    `config.txt` publishes — as of the 2026-12-16 note above, it has not.
    **Still no §4 verdict moves.**

    **#836 closed; the route choice and (b) have no open tracker
    (2026-12-20).** #836 closed as completed at 2026-12-19T23:20:18Z, one
    second after PR #1297 merged (2026-12-19T23:20:17Z, merge commit
    `efd4b8e0`, head `19b3872f`) with `Closes #836` in its body. Its
    curated scope, written after the ruling, was the campaign alone, and the
    campaign is what that pull request landed. The paragraph above
    therefore ends the way that scope required: the record does not show
    shared-bus reference decoupling passing, so it chooses no route and
    leaves the choice with the operator. But every place this item names
    #836 as where the choice waits — its heading, the routes paragraph and
    the November 13 note, the notes of 2026-12-03, 2026-12-04 and
    2026-12-16, and that paragraph's own last words — now names a closed
    issue.

    Read live on 2026-12-20 at 21:12Z, no open issue holds the decision. A
    GitHub text search of this repository's open issues for `836` in bodies
    and in comments, and for "dedicated pad", "shared analog bus",
    "overvoltage" and "padframe" in bodies, returned two issues: #121, this
    one, whose filing text lists "0-4 dedicated pads" and whose comments
    name #836, and #103, whose body names #836 once, under related work, as
    covering the pad budget and padframe protection. A title search for pad,
    route, shared bus, overvoltage, clamp, wrapper, exception, VREF and
    dedicated returned #790 and #784, neither of which is it, and the only
    issue filed since 2026-12-17 is #1298, closed by PR #1300. Those
    searches are lexical: a tracker worded without any of those terms would
    not have been found. (b) is in the same position. The ruling deferred it
    to the Sky130 harness `config.txt`, and `sky130_ocd_chipalooza` `main`
    is still `408929052ca2`, so the trigger has not published and no open
    issue waits on it.

    This document records the gap and does not fill it. Route (iii) still
    lacks passing evidence for shared-bus reference decoupling. The campaign
    covered the RC model and left other projects' loading and switching
    unmeasured. The operator decides whether to investigate route (iii)
    further, ask the organisers for an exception under route (i), or pursue
    route (ii), (iv) or (v). The dedicated-pad overrun in §2.2.1 remains
    unresolved. **Still no §4 verdict moves.**

    **The `config.txt` trigger has published (2027-01-01).** The ruling
    deferred (b) to the Sky130 harness `config.txt`, and the 2026-12-20 note
    above recorded `main` at `408929052ca2` with the trigger unpublished.
    Read on 2027-01-01: `main` is `a6eeddf5f875`, and `config.txt` has been
    in it since `bb0b53195879` (2026-12-21T21:42:05Z). §2.2.9 records what
    the repository publishes, with the read files' digests. What bears on
    (b): a dedicated pad's type is an entry in `config.txt`, chosen from the
    foundry I/O library; the file's own list of types includes the
    overvoltage-tolerant `sky130_fd_io__top_gpio_ovtv2` and three
    `sky130_ef_io__` analog pads with and without ESD; every entry in its
    table currently carries `sky130_fd_io__top_analog_pad`; and a pad-type
    change, in the file's words, "may *only* be made in coordination with
    the slot's project designer" because it modifies the project wrapper's
    pinout. By the ruling, the clamp's design issue in the slot wrapper cell
    opens now. Read live on 2027-01-01 between 06:03Z and 06:04Z, no open
    issue holds it. A GitHub text search of this repository's open issues
    for `836`, "overvoltage", "clamp", "padframe", "config.txt" and
    "wrapper" in bodies returned two issues, #121 and #103, neither of which
    is it, and the five issues opened since 2026-12-21 that are still open
    (#1398, #1401, #1403, #1404 and #1405) carry titles on other subjects;
    none was opened. Those searches are lexical: a tracker worded without
    any of those terms would not have been found.

    This document records the gap and does not fill it. Whether this block's
    1.8 V core faces the 3.3 V-periphery padframe through a pad type chosen
    in `config.txt`, through a clamp network in the slot wrapper cell, or
    both, is the decision the ruling scoped to the wrapper cell, and it is
    the operator's. The repository calls its own work "ongoing work in
    progress", and its wrapper and `config.txt` do not yet agree on ten
    slots' dedicated-pad counts (§2.2.9), so the wrapper cell this block
    would sit in is not yet fixed. **Still no §4 verdict moves.**

12. **Three brief requirements that no spec row covers (added 2026-11-13,
    issue #121 criterion 4, second pass; detail in §2.2.2).** Each is tracked:
    (a) #834 — **closed 2026-12-11 via PR #842 (`e798a131`), landing DR-026's
    device model-validity bounds while ADC pin stress ratings and the
    remaining open rows below stay open** (see also item 24; follow-up #844
    closed 2026-12-13 via PR #1275, `c4f925da`), (b) #835 — closed by this pass, item 13 — (c) no
    separate issue — it is a standing note on this document's own two DRAFT
    rows rather than a unit of work.

    (a) **Absolute limits: DR-026 proposes device-level model-validity
    bounds and drive conditions for the supply and input windows (from individual transistor
    biases) and a 5.0 V plate-to-plate model bound for all 28 MiM instance lines.
    ADC pin absolute-maximum stress ratings remain open. Output back-drive,
    die-return tolerance and the other gaps remain open. One conflict with the
    ratified corner grid surfaced (#834).** When this item was first written
    the page's proposal-content list asked for "absolute limits" alongside
    average/minimum/maximum values, §4 gave only min/typ/max per row, and
    [`spec/target-spec.md`](../../spec/target-spec.md) carried no
    absolute-maximum row. That first sentence no longer holds and is corrected
    here rather than left to mislead a reader skimming §7's headings:
    [DR-026](../../spec/decision-records/DR-026-absolute-maximum-ratings.md)
    (**proposed**) applies device model bounds to the supplies and to every
    CDAC, bootstrap, sampling, offset and decoupling MiM capacitor. The two
    supplies also interact at the domain crossings. The comparator clock and sample control must fit the analog gate–source
    interval. With archived ngspice defaults at ideal-rail TT/27 °C/1.80 V,
    five of 60 `SAMPLE_INT` samples fell below ground and five exceeded
    supply (§4). Whether those samples indicate physical crossings remains open.
    During reset and evaluation, `COMP_OUT` and
    `OUTN_NC` must each fit the digital interval at XNOR X3/X7 using
    instantaneous die rails. Switching checks for XNOR X0/X8 and mux X4/X5,
    joint PVT coverage and the model span of the 84 special NFETs remain open.
    DR-026 gives body–source windows for the analog pins. Qualifying
    the signal, common-mode and reference switches requires their internal
    diffusion voltages through switching. Allowable output back-drive is open.
    The informational historical
    allocation of ±15 mV for die-return motion comes from the earlier nine-corner
    run with separate bonds and on-die decoupling during the 12 MHz midscale
    conversion (3.2–4.2 µs). The current-design repeat covers TT/27 °C/1.80 V
    only. Its archived rail extrema show the fixed reference and reset
    drives crossing their windows. For the switching clock, the informational
    TT Power record (`20261204-090452-2b960af0`, dirty tree, ngspice defaults)
    reports simultaneous
    `min(CLK − VGND)` = −3.771 mV and `min(VPWR − CLK)` = −4.566 mV.
    Neither margin has a solver convergence check. Joint PVT qualification remains open. §4's
    "Absolute limits" subsection reports them, and `spec/target-spec.md`
    carries them in a section of its own outside its `## Target table`. **What
    has not changed**: the ±10 % supply span §4 reports at is still a
    verification grid (DR-003), still not a rating, and DR-026 does not make
    it one. **Rows remain open with no number stated** — pin undershoot below the
    domain return, operating temperature, storage temperature, and ESD
    (HBM/CDM) plus latch-up current (the PDK publishes no rating for these),
    and three further rows remain open: the internal bootstrap nodes
    (the largest [PEX report](../../layout/sampling-frontend/reports/20261121-104527-a71fe14a/pex.json) sample of `BOOST_P` occurs at
    TT/27 °C/1.98 V, 3.45918 V schematic and 2.98896 V extracted, DR-026 item 6),
    the 84 `special_nfet_01v8` devices in `dfrtp_1` on `VPWR` (Open
    item 8), and the `TOP_P` / `TOP_N` summing nodes, which stay unbounded
    (Open item 9); the ESD row is additionally a padframe property, not a
    property of this block, which draws four supply pads but has no pad ring,
    no I/O protection network and no packaged-part characterization (DR-012,
    DR-026 item 3), so it meets
    item 11(b) there rather than here. **The 1.95 V core-FET and 5.0 V MiM limits describe model
    validity.** The PDK's separate diode breakdown data give no absolute-maximum
    rating for these ADC pins. **And a conflict with the ratified corner grid is now on the
    record and is not resolved here**: the published `1.95 V` ceiling for both
    1.8 V core FETs is `1.5 %` below the grid's top supply point of `1.98 V`,
    so committed evidence at `tt_27c_1.98v` lies outside the span SkyWater
    warrants its models over. Dispositioning that is an operator decision
    (DR-026 Open item 5), as is ratifying DR-026 itself; the page's separate
    requirement to conform to the Sky130 process's own voltage limits is what
    makes it a live question rather than a footnote. The Corners row is
    neither relaxed nor re-graded, and **no §4 verdict moves**. (b) **No simulation
    result was summarized in a plot — the gap this pass closes; see item
    13.** The page asks for plots rather than raw data, with the raw data
    reproducible on demand; when this sub-item was first recorded the
    repository was the inverse by construction — 0 tracked image artifacts,
    every result a Markdown table inside an append-only record, raw per-corner
    artifacts committed beside it. The reproducibility half was met and the
    summary half was not; closing it meant a rendering step in the evidence
    flows (`sim/report/generate.py`, which renders this repository's
    characterization tables today, was named as the natural place — scoped
    that way in #835). That step is now in the tree: five figures under
    [`docs/plots/`](../plots/), rendered from already-committed evidence and
    gated through `sim/report/generate.py --check`. Item 13 states what they
    cover and the one summary it deliberately leaves undrawn, so this
    sub-item is recorded as closed rather than open. (c)
    **Ratifying a DRAFT row after
    submission would be a mid-design specification change**, which the page
    requires approval for. The two exposed rows are Sample rate and
    ENOB/INL-DNL (DR-007, still `proposed`). Recorded so that a later
    ratification is not mistaken for a purely internal `spec/` event. **No §4
    verdict moves because of this item**, and none is claimed to.

13. **Simulation results are now summarized in plots, not only raw data
    (added 2026-11-13, issue #835; this closes the "summarized in plots" gap
    item 12(b) records).** The published brief asks that "simulation results
    should be summarized in plots, not raw data", while requiring that the raw
    data stay reproducible from the sources in the repository. The
    reproducibility half was already over-met — every result is an append-only
    record with its per-corner raw artifacts committed beside it, and
    `sim/check_spec_coverage.py` gates that each record's documented cold-start
    invocation is the one it was minted with — but until this pass the tree
    held no image file at all, so the *summary* half was unmet. Five figures
    now land under [`docs/plots/`](../plots/), rendered by
    [`sim/report/plots.py`](../../sim/report/plots.py) from evidence that is
    **already committed** (no simulation is run to draw them):
    [`enob-distribution.svg`](../plots/enob-distribution.svg) (per-draw ENOB
    against the DRAFT lower limit),
    [`cdac-inl-distribution.svg`](../plots/cdac-inl-distribution.svg) (per-draw
    worst-case |INL| and |DNL|, one panel each, against the historical ±1 LSB
    replay limit),
    [`cdac-transfer-spot-check.svg`](../plots/cdac-transfer-spot-check.svg)
    (measured differential level at 5 codes across all 9 ratified corners, plus
    the per-corner monotonicity margin),
    [`bit-trial-settling-corners.svg`](../plots/bit-trial-settling-corners.svg)
    (worst-case `t_settle_99%` per corner against the DR-006 phase budget), and
    [`coherent-sine-spectrum.svg`](../plots/coherent-sine-spectrum.svg) (the
    captured 32-code dynamic-test record's spectrum, measured vs an ideal
    quantizer on the identical plan). Each figure stamps its own source Record
    ID and that record's corner set onto its face, and
    `python3 sim/report/plots.py --check` — stdlib-only, wired into `npm run
    check:ci` through `sim/report/generate.py --check` — fails if a cited
    evidence file, the renderer, or a committed SVG changes without a
    re-render, if a figure's source record is superseded, or if a record's own
    stated figures stop reproducing from the raw artifact. **No §4 verdict
    moves because of this item**, and no evidence under `sim/` was edited: the
    plots are a regenerable derived view, written outside every path
    `sim/check_append_only.py` and `signoff/check_evidence_hashes.py` protect.
    One deliberate gap is recorded rather than filled: no linearity figure is
    derived from the 5-code transfer bench, whose own record states that DR-003
    defers the DNL/INL budget to the Monte Carlo campaign. (Both Monte Carlo
    series — max|INL| and max|DNL| — are re-derived from that campaign's own 40
    committed raw draw logs by its own parser rather than from the yield
    report's persisted samples path; that path was a scratch file on the
    pre-#912 `20261001-124049-5207381` envelope and is now the committed file
    `sim/cdac-array-transfer/yield-reports/20261228-204819-976fcee7.samples.json`,
    guarded alongside the five-plot inventory by
    `sim/tests/test_proposal_t1_and_plots.py`.) The *first* half of the
    same brief sentence — "avoid
    unnecessary data dumps" — is untouched: the committed raw artifacts under
    `sim/` stay as they are, since changing that would change the append-only
    rule, which is a separate decision. See
    [`sim/README.md`](../../sim/README.md) "Summary plots" for the location,
    format and gate decisions and the cold-start regeneration command.

14. **Per-pad declarations are in §2.2.3. The input and reference pairs have
    measured tolerances and still need numeric resistance requirements
    (added 2026-11-13, issue #839).** `get-involved.html` — the page
    the challenge's landing page names for what a proposal must contain — words
    the proposal-content I/O item as "List of I/O, including test ports. Note
    any special requirements such as low resistance to the pad."
    `rules-4.html` carries only the first sentence, and §2.2.1 and §2.2.2 both
    reconciled against `rules-4.html` alone, so the second sentence had never
    been graded. §2.2.3 now declares one row per port of §2.3's
    `.subckt sar_adc_top` list, 22 of 22, each stating a requirement or an
    explicit "none declared" with what that "none" does not cover. The
    measured impedance budget for `VCM` is right-censored at 100 kΩ across
    the ratified 9-point PVT grid **for sampled differential error only**. At
    that resistance the same records show the `VCM` node itself far from its
    `V_REF/2 = 0.9 V` nominal at eight of the nine corners, and what that
    departure does to the composed ADC is unmeasured (§2.2.3's `VCM` row);
    the four supply terminals carry a structural requirement — each its
    own bond, the analog and digital rails untied in metal on-die (DR-010,
    DR-012) — rather than a resistance figure; the digital pads (`CLK`,
    `RST_B`, `DOUT9..DOUT0`, `BUSY`) declare none on resistance to the pad and
    no off-chip load, unmeasured at pad scale, and say so — the only load any
    committed deck places on `DOUT9..DOUT0`/`BUSY` is `sim/digital-partition`'s
    declared 5 fF on-die interface-load assumption, which is neither a
    pad-scale nor a harness-side figure. Borrowing
    `rules-4.html`'s "less than 5 ohms" shared-multiplexer rating as this
    block's own requirement was considered and rejected in §2.2.3: it is the
    harness's figure for its own switches, bussed to all eighteen projects, and
    not a statement about what this CDAC needs. **No §4 verdict moves because of
    this item**, and none is claimed to.

    **Update (2026-12-02, issues #121 and #1137).** The 2026-11-13 entry identified
    `VCM` as the only signal pad with a measured impedance budget. It said
    `VREFP`/`VREFN` and `VINP`/`VINN` had no resistance figures because no
    campaign had swept either pair at the top-level pads, and listed the two
    measurements as pending under #841 and #847. Both campaigns have since
    closed. #841 measured how the captured output codes changed with series
    resistance at the composed ADC's reference pads. §7 item 11(a)(iii) reports
    that result and tracks the outstanding route decision under #836.
    #847 measured control-relative differential acquisition error on the
    sampling front-end fragment at both acquisition windows (§4, Sample rate).
    The two pad-pair rows in §2.2.3 link the records. The verdict remains
    **PARTIAL** because the design has yet to declare a numeric resistance
    requirement for either pair.

15. **§4's comparator noise figures carry a `√2` conversion that a proposed
    record would replace (added 2026-12-04, issue #121).** §4's *Comparator
    input-referred noise* row reports two runs, and this tree's own records
    show both reaching a differential figure by multiplying a single-ended
    input-referred noise integral by `√2`. The
    [September campaign](../../sim/comparator-decision/records/20260906-065109-eedd532.md)
    tabulates `0.6111` and `0.8643 mV rms` for `tt_125c_1.80v` under the
    headings single-ended and differential. The
    [November batch record](../../sim/comparator-decision/records/20261121-010219-75b91e8.md)
    states "`diff` = `sqrt(2) x se` (the graded quantity)" and tabulates
    `0.6400` and `0.9051 mV rms`. The step lives in
    `sim/comparator-decision/comparator_campaigns/noise.py`
    (`differential = single_ended * (2 ** 0.5)`), in the *Reproducing this
    table* note under §4 (`1000 × √2`, for the September run), and in
    `signoff/block-manifest.json`, which grades a
    "differential figure sqrt(2) x inoise_total". None of those three places
    disputes the step. What no file on this tree shows is a record proposing
    to drop it, and until this update no passage of this document named that
    record, its issue or its pull request.

    - **The issue and its pull request, read live on 2026-12-04.**
      [#1213](https://github.com/2AMLogic/sky130-sar-adc/issues/1213), "Verify
      the differential input reference in the embedded comparator AC noise
      bench", was filed 2026-12-04T07:33:09Z. It is open, `loom:building` and
      `loom:curated`. Its pull request is
      [#1219](https://github.com/2AMLogic/sky130-sar-adc/pull/1219), "feat(sim):
      verify balanced AC noise referral and propose DR-029", on branch
      `feature/issue-1213`. It is open, `loom:pr` and `loom:blocked`, and its
      head is `d25e4b6a`, committed 2026-12-04T10:19:01Z.
    - **What that branch holds, and this tree now holds with it.** The record
      `spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md`,
      whose Status field reads `proposed`. Its evidence,
      `sim/comparator-decision/records/20261204-100428-0cb59e70.md`,
      which the record describes as a side-by-side single-ended and balanced
      `klt sim` campaign. And edits to this document, among them a restated
      §4 noise row and a `DR-029` line in item 4's decision-record status
      readout. Both paths are ordinary citations here; on `main` they do not
      exist until the pull request merges.
    - **What the record claims.** These are its statements, recorded with
      their source and not adopted as findings of this document. Raw
      `inoise_total` is the same under both drives at all nine corners, so,
      in its words, "`sqrt(2) x inoise_total` double-counted by `sqrt(2)`",
      and the balanced drive with no post-multiplier is to replace the
      present convention. For the binding corner `tt_125c_1.80v` it restates
      both figures the row reports: `0.8643 mV rms` becomes `0.6111 mV rms` on
      the September run's raw `inoise_total`, and `0.9051 mV rms` becomes
      `0.6400 mV rms` on the November `klt sim` trapezoidal integral. Eight of
      nine corners would then meet the `0.5859 mV rms` stretch in each run,
      where §4 counts one for September and none for November. Its Decision 4
      keeps the stretch **UNMET** at `tt_125c_1.80v` under either integral.
      Its Decision 3 puts the effect on the ENOB composite behind §4's ENOB
      row at `+0.034 / +0.012 bit`, mean and worst case, from the
      `COMPARATOR_NOISE_DIFF_V = 0.8643e-3` that
      `sim/enob-estimate/run_enob.py` sets on this tree.
    - **Why no figure in this document moves.** The record is `proposed` and
      its pull request is held. The Judge approved that head on
      2026-12-04T10:31:32Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7408836485)).
      At 10:36:16Z the Champion held #1219 because the pull request
      "declares it is ratified by merging". Champion requires both the EE
      and market keys to approve `d25e4b6a` before it merges automatically.
      An operator can release the hold manually by posting a comment on #1219
      beginning with `clear the hold —` and a reason for ratification, then
      running the merge command in the
      [hold notice](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7408946596).
      The EE key's verdict is `request-changes`
      ([review](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7409055466)):
      "the √2 removal is physically correct and every number reproduces
      exactly from the archived reports, but the record quotes measured values
      from an unarchived control and derives its verdict from a null
      statistic". The market key's verdict is `escalate`
      ([review](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7409056270)),
      because `tt_125c_1.80v` exceeds the stretch under either integral. The
      record's own Decision 3 keeps the graded citations as they are until
      ratification, and this document keeps them with it. §4's row is as
      `main` holds it, **MET** baseline and **UNMET** stretch stand, and no
      spec row is relaxed.
    - **Where the hold is tracked.** The
      [Champion’s hold digest (#94)](https://github.com/2AMLogic/sky130-sar-adc/issues/94)
      tracks #1219. Its DR-029 entry records the EE change request and the
      market escalation over the missed noise stretch target. The market key
      asked to route that miss to `loom:operator`. As of 2026-12-04, none of
      the eleven open issues with that label was dedicated to the DR-029
      decision. Issue #1014, one of the eleven, records how the conversion
      entered the graded citation. Its body asks for
      comparator noise to "Preserve the existing reduced-model method" and
      "the conversion `sqrt(2) × inoise_total` in volts RMS". This document
      files nothing and decides nothing. It records where the question sits.

    The two paths are cited without an absence marker because PR #1219 merged
    them onto `main` (`4acf219f`, 2026-12-05; see item 22). The passages above
    that describe a state "as `main` holds it" are dated 2026-12-04 and
    describe the pre-merge position.

16. **The absolute-limits gap in item 12(a) has a proposed record on a held
    pull request (added 2026-12-04, issue #121).** §2.2.2's content-list row
    grades the brief's "and absolute limits" requirement **PARTIAL**, and
    item 12(a) records the gap as open under #834. That is this tree's state:
    [`spec/target-spec.md`](../../spec/target-spec.md) has no absolute-limits
    section, and a search of this tree's `spec/` for "absolute max", "absolute
    limit" and "maximum rating" returns no file. What no file on this tree
    shows is a record proposing them, and until this update no passage of this
    document named that record, its pull request or the hold on it.

    - **The issue and its pull request, read live on 2026-12-04.**
      [#834](https://github.com/2AMLogic/sky130-sar-adc/issues/834), filed as
      "spec: no absolute maximum ratings exist", was opened
      2026-11-13T09:26:50Z. It is open, `loom:building` and `loom:curated`.
      Its pull request is
      [#842](https://github.com/2AMLogic/sky130-sar-adc/pull/842), "docs(spec):
      state PDK-sourced absolute limits in DR-026 and report them in the
      proposal", on branch `feature/issue-834`. It was opened
      2026-11-13T09:59:36Z. It is open, `loom:pr` and `loom:blocked`, and its
      head is `b52ec136`, committed 2026-12-04T10:34:53Z.
    - **What that branch holds and `main` did not.** The record
      `spec/decision-records/DR-026-absolute-maximum-ratings.md`,
      whose Status field reads `proposed`. One new record
      of the supply-impedance campaign,
      `sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md`,
      at TT/27 °C/1.80 V. A new section of
      `spec/target-spec.md` headed "Absolute limits — PROPOSED 2026-11-13
      (DR-026 via #834)", placed after its target table. And edits to this
      document: the §2.2.2 row, a §4 subsection carrying the same bounds,
      item 12(a) rewritten to say what landed, and a `DR-026` line in item 4's
      decision-record status readout.
    - **What the record claims.** These are its statements, recorded with
      their source and not adopted as findings of this document. Its bounds
      are SkyWater's own, read from the PDK's *Device Details* page under the
      heading "Operating Voltages where SPICE models are valid": 1.95 V
      in magnitude at the allowed-polarity endpoints of the drain–source and
      gate–source bias of the ordinary 1.8 V NFET, PFET and high-threshold
      PFET (body–source bias carries its own signed range, for example +0.3
      to −1.95 V on the NFET, and the page publishes no range for the 84
      special NFETs on `VPWR`), and 5.0 V plate to plate on
      the MiM capacitors. It calls both a model-validity span, not an
      absolute-maximum rating, and records that the pinned install publishes
      no rating: two searches over `sky130A` each return no file. It bounds
      `VDD` and `VPWR` at 0 to 1.95 V above their own returns, gives the
      analog, reference and digital input pins what it calls chosen drive
      windows, and leaves output back-drive open. Pin undershoot, operating
      and storage temperature, ESD and latch-up stay open because the PDK
      publishes no rating for any of them. Two of its statements concern
      evidence this document already carries: results at the 1.98 V point,
      and the supply-impedance campaign of §7 item 9. Its Open item 5 puts
      the ratified grid's top supply point, 1.98 V, above the 1.95 V ceiling
      and says: "This
      record states the conflict and resolves nothing." Its Open item 7 reads
      the informational TT Power record’s package arm (dirty tree, ngspice
      defaults) as `min(CLK − VGND)` = −3.771 mV and
      `min(VPWR − CLK)` = −4.566 mV. These margins lack a solver convergence
      check, so physical crossings remain unverified. Its Consequence 4 gives
      both minima as 0 V on ideal rails.
    - **Why no verdict in this document moves.** The record is `proposed` and
      its pull request is held. The Judge approved that head on
      2026-12-04T10:47:32Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7409198990))
      and wrote that ratification remains with the operator. At 10:51:05Z the
      Champion held #842 for ratification because the ratification check
      flagged `spec/target-spec.md`, and stated the condition for automatic
      ratification: "Automatic ratification requires approving EE and market
      reviews on this commit." The market key's verdict on that head is
      `escalate`, three times between 10:42:27Z and 10:55:38Z; the latest
      ends: "Escalate to `loom:operator`. Demonstrate compliant drives across
      corners or qualify excursions for the chosen pads and package." The EE
      key's latest verdict at this pass is `request-changes` on the previous
      head, `7a3752ad`, at 10:27:24Z, and none yet names `b52ec136`. An
      operator can release the head, in the hold notice's words, "with a PR
      comment beginning `clear the hold —` and giving the reason for accepting
      the outstanding limits". The operator's own comment of
      2026-12-04T04:05:26Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7400810857))
      routes an earlier change request to the Doctor and says of the hold,
      "this comment does **not** release it". So §2.2.2's row stays
      **PARTIAL**, item 12(a) stays open, the Corners row is neither relaxed
      nor re-graded, and no spec row moves.
    - **Where the hold is tracked.** The
      [Champion’s hold digest (#94)](https://github.com/2AMLogic/sky130-sar-adc/issues/94)
      tracks #842: "Ratification of `spec/target-spec.md` awaits a decision
      on CLK rail excursions and the 1.98 V verification point." As of
      2026-12-04, none of the eleven open issues with `loom:operator` names
      DR-026, #842, 1.95 V or 1.98 V in its title, body or comments. #836, one
      of the eleven, is the padframe decision the record names as a consumer
      of its drive windows. This document files nothing and decides nothing.
      It records where the question sits.

    The two paths are cited without an absence marker because PR #842 merged
    them onto `main` (`e798a131`, 2026-12-11; see item 24). The passages above
    that describe the tree as having no absolute-limits section, and the
    record and the new supply-impedance record as absent, are dated 2026-12-04
    and describe the pre-merge position of `main`.

17. **The "DR-027 candidate" of §4's Sample rate row is a proposed record on
    a pull request now with the operator (added 2026-12-04, issue #121).**
    Until this update §4's *Sample rate* row held the only three places this
    document named `DR-027`. It calls the 3.3000 µm side "the DR-027
    candidate unit plate" and "the resize the #1016 linearity study
    proposes", and it ends: "any row change goes through a decision record
    (DR-027's ratification path), never an edit of this DRAFT row". The row
    does not say where that record is. It is not here: this tree's
    `spec/decision-records/` holds no `DR-027` file, so item 4's
    decision-record status readout is complete as it stands. Until this
    update no passage of this document named the record's file, its pull
    request, or the state of its review.

    - **The issue and its pull request, read live on 2026-12-04.**
      [#1016](https://github.com/2AMLogic/sky130-sar-adc/issues/1016), "CDAC
      linearity: design iteration toward INL/DNL <= +-1 LSB at 0.99 yield (the
      redesign path DR-007 left as future work)", was filed
      2026-11-20T19:00:12Z. It is open, `loom:building` and `loom:curated`.
      Its pull request is
      [#1036](https://github.com/2AMLogic/sky130-sar-adc/pull/1036),
      "sim(cdac): attribute DNL/INL spread and propose the 3.3000 um
      unit-cap closure (DR-027)", on branch `feature/issue-1016`. It was
      opened 2026-11-21T08:17:42Z. It is open, its only label is
      `loom:operator`, and its head is `51de0d87`, committed
      2026-11-26T05:14:43Z.
    - **What that branch holds and this tree does not.** The record
      `spec/decision-records/DR-027-cdac-unit-cap-resize-inl-dnl-closure.md`
      (not in this tree), whose Status field reads `proposed`. The study its
      Related line calls "the attribution + closure study every number below
      comes from",
      `sim/cdac-array-transfer/analysis/20261126-051351-2daeef14.md`
      (not in this tree), in a directory this tree does not have. The two
      pilot records that line names,
      `sim/cdac-array-transfer/records/20261121-075027-75b91e85.md`
      (not in this tree) and
      `sim/cdac-array-transfer/records/20261126-051316-7e91374a.md`
      (not in this tree). And edits to this document: a `DR-027` line in
      item 4's decision-record status readout and three figures elsewhere
      in it.
    - **What the record claims.** These are its statements, recorded with
      their source and not adopted as findings of this document. Its Status
      line reads "proposed — this record does not self-ratify and implements
      nothing". Its Decision is to "Adopt closure option A: resize the CDAC
      unit capacitor's MiM plate from `W = L = 1.9000 µm` (DR-019) to
      `W = L = 3.3000 µm`". The one spec row it proposes to change is
      *Sampling cap (CDAC unit × array)*, under the heading "Spec lines
      affected (proposed, NOT edited by this record)", where its table gives
      the plate side `1.9000 µm` → `3.3000 µm` and `C_u` from `8.6640 fF`
      to `≈ 24.29 fF`. At 3.300 µm it gives fitted bounds of `0.976534 LSB`
      DNL and `0.763397 LSB` INL against the original `±1 LSB` limit,
      "leaving 2.35% headroom on DNL". Its simulated confirmation is a fresh
      Monte Carlo of the candidate array at `N=16, seed 101`: measured
      max|DNL| `0.493±0.182` / max|INL| `0.399±0.112 LSB`, and "all 16 draws
      clear ±1 LSB on both at `tt_mm`, 27 °C, 1.8 V". The same passage
      bounds it: "It requires 368 draws to claim 0.99 yield at this pass
      rate", and "At N=16 the estimated standard deviation has 18.3%
      relative standard error, above the 10% precision target." Its
      Consequence 1 is "Nothing is implemented by this record." Its
      Consequence 3 puts the plate side that would make all 40
      source-campaign draws pass at `4.510 µm`. Two of its statements
      restate evidence this document already carries on this tree, in §4's
      *Sample rate* row: that #1033 "found the CDAC bit trial settled within
      37.4541 ns across nine corners", and that "The assembled front end met
      the half-LSB acquisition criterion at 100 kS/s and missed it at all
      nine corners at 1 MS/s".
    - **Why no verdict in this document moves.** The record is `proposed`,
      its pull request is unmerged, and at its head the EE key requests
      changes. The Champion held the pull request for ratification on
      2026-11-23T21:33:50Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1036#issuecomment-7114625998)),
      at that day's head `8a40d2e4`, because it "adds or changes a spec or
      decision record that declares it is ratified by merging", and wrote
      that "nothing but you can release it": a comment opening with
      "`clear the hold — <why you approve ratifying this>`", then the merge
      command that notice names. The Judge later approved `51de0d87`, on
      2026-11-26T05:25:52Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1036#issuecomment-7183478746)),
      and wrote: "DR-027 remains proposed for operator ratification." The
      hold reached that head too: the pull request's label timeline shows
      `loom:blocked` applied at 2026-11-26T05:28:21Z. At `51de0d87`, all on
      2026-11-26, the EE
      key's verdict is `request-changes` twice, at 07:09:49Z and 07:20:18Z,
      the second because "the measured INL/DNL shortfall this resize is
      sized to close is reproducibly an artifact of the campaign deck
      passing `MF=` to a MiM card whose averaging parameter is `mult`". The
      market key's verdict is `escalate` twice, at 06:52:19Z and 07:09:51Z,
      the first because "the proposed CDAC resize meets the acquisition
      criterion at 100 kS/s but misses it at 1 MS/s in all nine simulated
      corners", and `adequate-for-catalog` twice, at 07:10:52Z and
      07:20:19Z. On 2026-11-30T20:05:44Z the operator sent the pull request
      back to the Doctor, "applying the operator's standing ruling that when
      the electrical (EE) review key requests changes at the current head,
      the PR goes to Doctor before it comes to the operator", and wrote:
      "This is not a release of the ratification hold and not a
      ratification"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1036#issuecomment-7290399133)).
      The pull request lost `loom:pr` and `loom:blocked` in that minute. The
      Doctor's reply, 2026-11-30T20:14:44Z, is headed "Doctor: routing to
      the operator. I pushed no code." It pushed no code, applied
      `loom:operator`, and wrote: "The operator can decide whether to recast
      or withdraw DR-027, or to keep the cross-copy single-unit model."
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1036#issuecomment-7290621025)).
      So §4's *Sampling cap (CDAC unit × array)* row stays as `main` holds
      it, **RATIFIED** and **MET** at the `1.9000 µm` plate, the *Sample
      rate* row keeps the two candidate records as evidence at a
      non-production size, and no spec row moves.
    - **Where the decision sits.** On the pull request. The Champion’s hold
      digest (#94), read at 2026-12-04T21:28:38Z, lists #842, #1121 and
      #1219 under merge-risk holds and not #1036, which carries no
      `loom:blocked`. As of 2026-12-04, none of the eleven open issues with
      `loom:operator` names DR-027, #1036, #1016 or 3.3000 in its title,
      body or comments. #1031 and #1032, the implementation and the sized
      campaign that DR-027 names as follow-ups, are both open and
      `loom:blocked`; #1033 and #1034 are closed. The record
      `spec/decision-records/DR-028-cdac-mc-deck-mult-weighting.md`
      (not in this tree), which item 4's trail places on #1121's branch,
      says of this one: "DR-027's premise is withdrawn; its disposition is
      the operator's." and "This record does not merge, edit or close PR
      #1036." Those are that record's statements at `7fdeaaf2`, recorded
      with their source; this document adopts neither them nor DR-027. It
      files nothing and decides nothing. It records where the question sits.

    The five "(not in this tree)" markers are deliberate. On the day either
    pull request merges, the citation gate fails on the markers naming its
    files until this item is rewritten to what the tree then holds.

18. **§4's three CDAC rows (`V_REF`, `LSB (differential)` and `Sampling cap`)
    carry the #1021 gap grades on this tree, and `DR-034` is `proposed`
    (added 2026-12-05, issue #121; revised in #1049).** In §4's
    table, `V_REF` and `LSB (differential)` are graded **RATIFIED** and
    **UNMEASURED**, and *Sampling cap (CDAC unit × array)* **RATIFIED** and
    **PARTIAL**, each citing
    `sim/cdac-array-transfer/records/20261204-045217-87d8e418.md`.
    `sim/spec-coverage.json` indexes the three under the `ratified-gap` claim
    class and `docs/characterization-report.md` renders the first two as `GAP`
    and the third as structural `PASS` plus electrical `GAP`.
    `signoff/t1-report.json` lists `v_ref`, `lsb` and `sampling_cap` under
    `declared_gaps` for item `5.analog`, naming #1021. The grades record what
    the bench measures; they do not relax a ratified spec line, and
    #1021 stays open for the delivered-reference `V_REF` evidence.

    - **The issue and the merged pull request.**
      [#1021](https://github.com/2AMLogic/sky130-sar-adc/issues/1021), "T1
      item 5 (analog): grade V_REF, LSB and sampling cap as full ratified
      claims, not just top-plate voltages", was filed 2026-11-20T22:17:40Z.
      Its pull request is
      [#1049](https://github.com/2AMLogic/sky130-sar-adc/pull/1049), "Record
      CDAC stimulus and transfer checks and declare three spec coverage gaps",
      on branch `feature/issue-1021`, with body reference
      "Part of #1021 (the V_REF evidence gap stays open there)".
    - **What this tree now holds.** The decision record
      `spec/decision-records/DR-034-cdac-row-tolerance-decisions.md`, dated
      2026-11-22, whose Status field reads `proposed`. The graded batch runner
      `sim/cdac-array-transfer/run_klt_graded.py`, its offline interpretation request
      `sim/cdac-array-transfer/testbench/klt/request-graded.json`, and its
      archived batch report
      `sim/cdac-array-transfer/klt-sim/20261122-103440-000e61e7/report.json`.
      Five append-only records under `sim/cdac-array-transfer/records/`: the
      initial batch record
      `sim/cdac-array-transfer/records/20261122-103440-000e61e7.md` and four
      superseding corrections ending at the indexed offline replay
      `sim/cdac-array-transfer/records/20261204-045217-87d8e418.md`. Edits to
      `sim/check_spec_coverage.py` and `sim/spec-coverage.json` (adding the
      `ratified-gap` claim class), `docs/characterization-report.md`,
      `signoff/block-manifest.json` / `signoff/t1-report.json`, and this
      document's §4 verdicts, item 4's decision-record status readout and the
      check-18, check-25, check-26 and check-28 censuses.
    - **What the record and indexed replay claim.** These statements summarize
      the proposed decision record and the indexed replay of the archived
      batch. The record's Decided-by line states "merging the PR that
      proposes this record does not ratify it; DR-003 standing policy", and
      its Decision opens: "Nothing is decided by this record yet — it is the
      proposal the two gap declarations name." On **`V_REF`**, it states:
      "Ideal sources enforce the ratified `V_REF = V_DD` relation in this
      bench. At all nine corners their voltage readbacks check the stimulus
      setup. Issue #1021 tracks the missing DUT-sensitive reference evidence."
      The indexed replay reports `vref_ratio = 1` and `v_vrefn = 0` at all
      nine corners as untagged stimulus checks only. On **`LSB (differential)`**,
      the isolated bench switches the two 9-bit arrays complementarily (`k`
      and `511 − k`), giving `VDD × (2k − 511)/512` (two ideal 10-bit ADC LSBs
      per subarray increment), so its five subarray codes `(0, 128, 256, 384,
      511)` span intervals of `256, 256, 256 and 254` ideal ADC LSBs and "The
      isolated bench never observes an ADC transition." Across the nine
      deterministic OAT points (zero mismatch draws), max sampled level error
      is `1.1556 mV` (`0.329 LSB` at TT, −40 °C, 1.8 V, vs `1.1656 mV` in the
      baseline) and per-corner max relative interval error ranges from
      `0.012%` to `0.191%`. The record proposes two ranked options: (1) "Grade
      the ideal scale by derivation" (`2 × V_REF/1024`), or (2) "Require a
      physical code-width measurement" under the implemented SAR drive against
      an independently derived limit; the previously proposed ±0.5 LSB band is
      withdrawn. On **`Sampling cap (CDAC unit × array)`**,
      `run_transfer.check_structural_sizing()` verifies `W=L=1.9000 um` and
      `512/side` across the 100 capacitor instances in the five differential
      copies. Separately, the replay's `|q_vrefp| / (vdd × 641.990234375)`
      (the reference charge magnitude divided by the corner supply voltage
      times `641.990234375` equivalent switched positions) gives an
      informational 500 ns charge-transfer figure, `cu_elec`, of
      `8.5926–8.7467 fF`
      at eight corners (`8.59–8.75 fF` in the record's rounded text) and
      `9.5367 fF` (`9.54 fF`) at `tt_125c_1.80v`. The pinned MiM model
      gives a device capacitance of `8.4050 fF` (`4.3034 pF` per side)
      across the grid. Switch charge injection, overlap current and leakage
      are possible contributors. The total reference-current integral alone
      cannot attribute the spread. The ratified `C_u ≈ 8.66 fF` quotes the
      legacy drawn-area estimate, `3.08%` above the deck's device. On the
      legacy model's own nominal effective dimensions that estimate is
      `8.45625 fF`, `0.61%` above the deck's value. The PDK's
      separate MiM corner axis, not swept, spans `6.8032 fF` (`−19.1%`) to
      `10.2603 fF` (`+22.1%`) on the unit capacitance. Its two ranked options are (1,
      recommended) "structural-only grade" (leaving `cu_elec` informational)
      or (2) "Characterize the unit device electrically" via a 1 MHz
      small-signal AC probe across MiM corners against an independent design
      budget; earlier ±15% and ±2% proposals are withdrawn. Separately, the
      replay's informational baseline-agreement probe against
      `sim/cdac-array-transfer/records/20261001-120402-d24f700.md` fails the
      #811 `|delta| <= 2e-5 V` rule (`0.00012 V` max over 90 pairs, vs `30 µV`
      in `sim/cdac-array-transfer/records/20261106-190301-7bdf8c4.md`), with
      timestep (0.05 ns vs 0.5 ns), PDK (`f6eeac7d` vs `c6d73a35`), host and
      simulator differences unisolated and cause unresolved.
    - **Why no spec line moves.** The record is `proposed`: its Decided-by
      line states that merging the pull request that proposes it does not
      ratify it, and it chooses no option. §4's rows keep their ratified
      targets (`1.8 V`, `2·V_REF/2^N = 3.5156 mV`, `C_u ≈ 8.66 fF`); what
      changed is the grade, from **MET** to **UNMEASURED** / **PARTIAL**,
      because the bench observes neither the delivered reference nor an
      adjacent converter code width. The Champion held #1049 for operator
      ratification at four earlier heads (`0412cb1b` on 2026-11-22T23:15:56Z,
      `60545844` on 2026-11-26T08:34:55Z, `2d4061d2` on
      2026-12-01T11:01:13Z and `305d6208` on 2026-12-03T18:51:17Z), flagging
      the CDAC tolerance proposal (now `DR-034`) and a 2026-11-22 disclosure
      flag on the archived batch run's client log, batch receipt and report;
      the market key's 2026-12-04 review at `c0643d5d` notes that flag "still
      awaits its non-automated look". This document does not release either
      hold.
    - **Where the decisions sit.** DR-034 proposes the LSB and sampling-cap
      grading options. Issue #1021 tracks the delivered-reference evidence.

19. **The CDAC Monte Carlo deck weighting (`MF=` vs. `mult=`) and signoff
    withdrawal of the legacy `6.analog` yield envelopes sit in a proposed
    record (`DR-028`) on a held pull request (added 2026-12-05, issue #121).**
    On this tree, `sim/cdac-array-transfer/gen_fragment.py` still emits
    `MF={wt} m={wt}` on every `sky130_fd_pr__cap_mim_m3_1` instance (`MF=1 m=1`
    on the termination capacitor), and `signoff/block-manifest.json` still
    cites the two legacy `N=40` yield envelopes under `6.analog` —
    `sim/enob-estimate/yield-reports/20261008-233032-8bc3d1f.json` (`enob`)
    and `sim/cdac-array-transfer/yield-reports/20261228-204819-976fcee7.json`
    (`inl_dnl`) — which `signoff/t1-report.json` grades `unmet` /
    `check_failed`. Item 4 and item 17 already mention #1118, #1121 and
    `DR-028` where #1201 points and where `DR-028` addresses DR-027's premise,
    and this tree's `spec/decision-records/` holds no `DR-028` file, so item
    4's decision-record status readout is complete as it stands. Until this
    update no dedicated item listed #1121's off-tree artifacts, summarized
    what `DR-028` and its Step 0 / disabled-control diagnostics claim, recorded
    its review and hold history through `7fdeaaf2`, or named the companion
    repo-wide `MF=` follow-up issue (#1122).

    - **The issue and its pull request, read live on 2026-12-05.**
      [#1118](https://github.com/2AMLogic/sky130-sar-adc/issues/1118), "CDAC MC
      deck: bit weights omit the card's mult parameter; re-derive DR-027 sizing
      (from PR #1036 EE review)", was filed 2026-11-30T20:14:34Z. It is open,
      labeled `loom:building`, `loom:curated` and `points:3`. Its pull request
      is [#1121](https://github.com/2AMLogic/sky130-sar-adc/pull/1121),
      "fix(cdac): correct Monte Carlo bit weighting and verify the single-array
      campaign inputs (DR-028)", on branch `feature/issue-1118`, with body
      reference `Part of #1118` (leaving the unexecuted confirming `N = 368`
      fleet campaign open on #1118). It was opened 2026-11-30T23:20:08Z. It is
      open, labeled `loom:pr` and `loom:blocked`, GitHub reports it `MERGEABLE`
      / `CLEAN`, and its head is `7fdeaaf2`, committed 2026-12-04T12:07:46Z.
    - **What that branch holds and this tree does not.** The decision record
      `spec/decision-records/DR-028-cdac-mc-deck-mult-weighting.md`
      (not in this tree), dated 2026-11-30, whose Status field reads
      `proposed`. The Step 0 scaling probe
      `sim/cdac-array-transfer/probe_bit_weight_scaling.py` (not in this tree),
      the single-array `klt sim` fleet driver and recorder
      `sim/cdac-array-transfer/run_mc_klt.py` (not in this tree), and the
      atomic evidence-ID helper
      `sim/cdac-array-transfer/record_ids.py` (not in this tree). The two
      sequential single-array decks
      `sim/cdac-array-transfer/testbench/klt/mc_body.spice` (not in this tree)
      (`mult=`) and
      `sim/cdac-array-transfer/testbench/klt/mc_body_mf.spice`
      (not in this tree) (`MF=` negative control), and the three fleet request
      files `sim/cdac-array-transfer/testbench/klt/mc_fixed.request.json`
      (not in this tree) (`tt_mm`, −40/27/125 °C, 1.8 V, `n = 368`, 1,104
      units), `sim/cdac-array-transfer/testbench/klt/mc_mf.request.json`
      (not in this tree) (`tt_mm`, 27 °C, 1.8 V, `n = 368`, 368 units) and
      `sim/cdac-array-transfer/testbench/klt/mc_zero.request.json`
      (not in this tree) (`mismatch_scale = 0`, −40/27/125 °C, `n = 2`, 6
      units). Four append-only Step 0 records:
      `sim/cdac-array-transfer/records/20261130-221608-fe40fcad.md`
      (not in this tree) (as-built `MF=` deck) and
      `sim/cdac-array-transfer/records/20261130-222103-8c4420e3.md`
      (not in this tree) (fixed `mult=` generator), superseded by the
      two-point-exponent corrections
      `sim/cdac-array-transfer/records/20261203-213020-9b29f439.md`
      (not in this tree) and
      `sim/cdac-array-transfer/records/20261203-213021-9b29f439.md`
      (not in this tree). The six-draw disabled-mismatch baseline CSV
      `sim/cdac-array-transfer/diagnostics/20261204-115447-f0dfb80e/disabled-control.csv`
      (not in this tree) (plus the raw Step 0 diagnostics and netlist
      snapshots). And edits to existing files: `sim/cdac-array-transfer/`
      (`gen_fragment.py`, `testbench/tb_cdac_array_transfer.spice`,
      `run_transfer.py`, `run_mc.py`), `spec/target-spec.md` (updating the
      ENOB, INL/DNL and Sampling-cap evidence notes while leaving every target
      value and status unchanged), `signoff/block-manifest.json` and
      `signoff/t1-report.json` (withdrawing both legacy `6.analog` yield
      envelopes so `6 analog` moves from `unmet` / `check_failed` to `unmet` /
      `no_evidence`, declaring gaps for `enob` and `inl_dnl`, and re-hashing
      items `8.analog`, `9` and `10`), `docs/characterization-report.md` and
      `docs/plots/` (re-labelling the historical composites and adding the
      single-point coherent-sine record under ENOB), and this document (§4's
      ENOB and INL/DNL rows, item 4's DR status readout, item 10 and item 13
      notes, and the check-18, check-25, check-26 and check-28 censuses).
    - **What the record and its Step 0 / disabled-control diagnostics claim.**
      These are their statements at `7fdeaaf2`, recorded with their source and
      not adopted as findings of this document. On **card closure and Step 0
      scaling**, `.lib tt_mm` in `libs.tech/combined/sky130.lib.spice` defines
      `sky130_fd_pr__cap_mim_m3_1` once, at
      `libs.tech/combined/continuous/models_capacitors.spice:101`, declaring
      `mult=1` (mismatch term `... /sqrt(wc*lc*mult)`) and not `mf`, whereas
      the `libs.ref` `mf=1` card is outside the closure. At `tt_mm`, 27 °C,
      `open_pdks f6eeac7`, ngspice-47 (`N = 256` per weight, seeds 1–4), the
      generator's `MF={wt} m={wt}` form gives nine-weight fitted `α = 0.9998`
      (two-point `1.0083`), while the fixed `mult={wt} m={wt}` generator gives
      `α = 0.4998` (two-point `0.5083`); literal `mult=` / `MF=` controls give
      `0.5062` / `1.0006` (two-point `0.5014` / `0.9927`), the unit bank reads
      `C_u = 8.4047 fF` and `σ_u/C = 0.2366 %` (card prediction `8.4050 fF`,
      `0.2293 %`), plain-`tt` negative controls read exact nominal with zero
      spread, and seed-1 repeats are bit-identical across 1,984 instances. On
      **decisions**, DR-028 proposes: (1) weighted `cap_mim_m3_1` instances in
      mismatch-runnable decks are written `mult=W m=W` and `MF=` is not used
      on this card (with #1122 tracking other decks); (2) "The existing results
      cannot justify a resize." — the #29 and #498 snapshots instantiated a
      separate array per code under `open_pdks c6d73a3` and ngspice 46
      (unverified weighting on that revision), so their logs cannot establish
      single-plate yield; and (3) "DR-027's premise is withdrawn; its
      disposition is the operator's." (also quoted in item 17). On **signoff
      and model reconciliation**, it withdraws both historical `6.analog` yield
      envelopes, notes that DR-019's `1.4737 %` unit-sigma basis differs by
      `6.2×` from Step 0's `0.2366 %` (`0.2293 %` predicted on the combined
      card), computes that under the nominal `libs.ref` edge correction
      (`m3_dw = −0.025 µm`) the `1.9000 µm` drawn plate gives `1.4933 %`
      mismatch (above DR-019's `1.4746 %` ceiling; smallest 5 nm-grid drawn
      side meeting it under that model is `1.925 µm`), and gives `3σ = 1.41 ADC
      LSB` at the MSB carry for independent complementary arrays. On the
      **confirming campaign and disabled control**, the `N = 368` per-temperature
      (`tt_mm`, −40/27/125 °C, 1.8 V, 22 of 512 sub-array codes on one P/N
      array per draw) fleet campaign is built and dry-run verified (`1,104 +
      368 + 6` units) but unexecuted; at `N = 368`, only `368/368` passes place
      the two-sided 95% Clopper–Pearson lower bound above `0.99` (`0.990026`).
      In the local `mismatch_scale = 0` baseline (`disabled-control.csv`),
      separated reset/selection edges give `0.0089 / 0.0081 ADC LSB` peak
      DNL/INL at −40 °C, `0.0366 / 0.0618` at 27 °C, and `0.2272 / 0.4395` at
      125 °C (both seeds 1 and 2) — the 125 °C INL (`0.4395 ADC LSB`) exceeds
      the campaign's `0.25`-LSB disabled-control limit, which would mark hot
      INL, hot joint yield and the overall mismatch grade inconclusive if
      reproduced on fleet workers.
    - **Why no verdict in this document moves.** The record is `proposed`, its
      pull request is held, and at `7fdeaaf2` both review keys withhold
      approval. The Champion placed ratification holds at three earlier heads:
      `52a8d81d` on 2026-12-01T00:29:30Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7296395027)),
      `198be9d5` on 2026-12-03T21:51:27Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7393396059)),
      and `28526fa0` on 2026-12-04T06:26:57Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7403460124)),
      flagging `DR-028-cdac-mc-deck-mult-weighting.md` and
      `spec/target-spec.md`. The operator routed earlier heads to the Doctor
      twice — on 2026-12-03T17:04:41Z for a conflict-only rebase
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7385923924))
      and on 2026-12-04T04:05:45Z for EE findings on `198be9d5`, writing "The
      ratification hold then returns to the operator; this comment does **not**
      release it"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7400816620)).
      At the current head `7fdeaaf2`, all on 2026-12-04: the EE key's verdict
      is `request-changes` three times (12:13:03Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7411128888);
      12:15:50Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7411191403);
      and 12:17:28Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7411229682),
      the latest stating "DR-028 verifies the capacitor weighting but uses a
      two-array testbench result to challenge the converter’s plate sizing" and
      the earlier two flagging `check_structural_sizing` checking `mult`
      without `m`, unattached overlapping-edge voltages and the `0.4395 LSB`
      hot disabled INL); the market key's verdict is `escalate` four times
      between 12:11:46Z and 12:17:29Z (latest
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7411230052):
      "the carried-forward ENOB and linearity candidates fall short of TI’s
      10-bit, 1-MS/s ADS7041, and the PR supplies no buyer-level justification
      for either gap"); and the Judge approved `7fdeaaf2` at 12:35:51Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7411663877)),
      leaving Champion's `loom:blocked` ratification hold intact. Per the
      latest hold notice (`28526fa0`), Champion will not merge until both keys
      approve or the operator posts a comment opening with
      "`clear the hold — <why you approve ratifying this>`" and runs
      `./.loom/scripts/merge-pr.sh 1121`. So `signoff/block-manifest.json`
      keeps both `6.analog` citations, §4's ENOB, INL/DNL and Sampling-cap rows
      stay as `main` holds them, and no spec row moves.
    - **Where the hold and companion follow-up sit.** The
      [Champion’s hold digest (#94)](https://github.com/2AMLogic/sky130-sar-adc/issues/94),
      last updated 2026-12-04T22:58:35Z, tracks #1121 alongside #842 and #1219:
      "Ratification of DR-028 and the target specification is pending. The EE
      reviewer requested changes and the market reviewer escalated." Among the
      eleven open issues with `loom:operator` as of 2026-12-05,
      [#1201](https://github.com/2AMLogic/sky130-sar-adc/issues/1201) (already
      recorded in item 4) tracks the DR-007 performance-target decision and
      links PR #1121's market review (`issuecomment-7391532376`) and `DR-028`;
      none of the eleven is dedicated to releasing #1121's ratification hold or
      reconciling the `6.2×` `σ_u` card discrepancy. Separately, the repo-wide
      `MF=` cleanup that DR-028 leaves outside #1118 is tracked in
      [#1122](https://github.com/2AMLogic/sky130-sar-adc/issues/1122)
      ("cap_mim_m3_1 decks still write MF= (undeclared on the loaded card):
      rename to mult= or record the exemption (xschem symbol, DR-005 text,
      bit-trial-settling, top-plate-cpar, sampling-frontend)"), filed
      2026-11-30T23:20:58Z, open and `loom:blocked` (parked on #1121 since
      2026-12-02T06:44:47Z). Its body carries an operator ruling of 2026-12-01
      (`r23-ssar1122`, option `a`): "Repo-local symbol override emitting
      mult=@MF, rename MF= to mult= in repo-owned decks, and amend DR-005",
      waiting on #1121 to land first. This document files nothing and decides
      nothing. It records where the question sits.

    The fourteen "(not in this tree)" markers are deliberate. On the day pull
    request #1121 merges, the citation gate fails on them until this item is
    rewritten to what the tree then holds.

20. **Four follow-up issues were parked on #842 and #1049 on 2026-12-05
    (items 16 and 18, issue #121).** At the heads those items record, each
    branch had already moved on what its follow-ups reported. Items 15 to 19
    record the five pull requests that carried a proposed decision record on
    2026-12-05. The park records named three follow-ups on #842 (#844, #1050,
    and #1197) and one on #1049 (#1051). Each was linked from its pull request
    thread and carried only `loom:blocked`. Item 19 also records #1122 on
    #1121, and §4's INL / DNL row names #1031 and #1032 on #1016, the issue
    behind #1036. No issue was parked on #1219 at that snapshot.

    On 2026-12-05 `spec/decision-records/` held no `DR-026` file,
    `spec/target-spec.md` had no absolute-limits section, and the `_comment`
    block of `sim/spec-coverage.json` had 38 lines and no `ratified-gap` entry.
    PR #842 (`e798a131`, 2026-12-11) has since landed `DR-026` and
    `spec/target-spec.md`'s absolute-limits section on `main`,
    and two of its follow-ups (#1197 and #1050) had closed by 2026-12-12.
    On that date #844 remained open with `loom:building` (since closed
    2026-12-13 via PR #1275, `c4f925da`; see item 24), and
    #1051 remained open and blocked on #1049. The entries below record each
    issue's report and the contents of the branch head read on 2026-12-05.

    - **The three issues parked on #842, read live on 2026-12-05.**
      [#844](https://github.com/2AMLogic/sky130-sar-adc/issues/844), "DR-026:
      installed-PDK file count (8380) does not reproduce on a second worker
      (8374); §7 wording nit", was filed 2026-11-13T10:04:58Z, six minutes
      after #842's first commit, and says of itself: "Suggestion filed during
      Judge review of PR #842 (non-blocking there)." It reports two statements
      in text that pull request introduces. The record, and this document's §4
      "Absolute limits" subsection on that branch, give the pinned `sky130A`
      install as holding 8380 files, where the reviewing worker counted 8374
      at the same pin and the curating worker 8381, of which 8374 remain once
      six KLayout bytecode caches and one stray file are set aside. And the
      record's "Spec lines affected" says §7 "gains item 12", when item 12
      was already on `main`. It measured that the record's other outputs
      reproduce on both workers: the two keyword sweeps return no file and the
      documentation count is 17.
      [#1050](https://github.com/2AMLogic/sky130-sar-adc/issues/1050), "spec:
      DR-026's derived pin rows claim a device-terminal guarantee the
      bootstrapped sampler may not honour", was filed 2026-11-22T20:46:52Z
      during #842's review. It reports three EE-key `request-changes` reviews
      of head `1ec8f2ba` against the record's derived rows, transcribes two of
      them by comment, and says: "I did not re-derive any of these
      numbers." The earlier
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7033363013),
      2026-11-20T07:31:36Z) reports that "the committed sampling bench puts
      2.603 V across a core NMOS whose published drain–source model range
      ends at 1.95 V". The later
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7046894188),
      2026-11-20T18:02:16Z) reports re-running the committed sampler
      acquisition deck at TT, 27 °C and 1.8 V and reading, with `VINP` at
      1.6 V and at 243.433 ns, `BOOST_P` at 3.28856 V and `SAMPLEB` at
      0.23 µV. #1050 carries the review's consequence for the switch: `XSe_p`
      `V_GS` ≈ −3.289 V and `XSd_p` `V_DS` ≈ +3.289 V, "against published
      model ranges that end at ∓1.95 V". Against those it quotes the
      analog-input row of the record at that head, "derived from the PDK bound
      via this block's topology", and reads that phrase as a guarantee the
      source does not give. It calls this "a hypothesis about the *wording
      and scope* of DR-026's derived rows", "not a claim that the design is
      broken", and states that the finding "is **not** one of DR-026's five
      Open items".
      [#1197](https://github.com/2AMLogic/sky130-sar-adc/issues/1197), "Narrow
      the PDK breakdown-voltage claim in DR-026 and the Challenge 4
      proposal", was filed 2026-12-03T17:50:09Z. It reports that the record
      and this document on that branch say the cited SkyWater *Device
      Details* page publishes no breakdown voltage for any device, while the
      page's Diodes section lists BVN, the N+ breakdown, at 11.7 V nominal,
      10.7 V LSL and 14.0 V USL. It asks that the source description be scoped
      to the devices and terminal pairs used to derive the ADC limits, and
      says of its own reach: "The correction concerns the description of the
      rest of the page."
    - **What #842's branch holds at `b52ec136`, the head item 16 records.**
      These are that branch's statements at the head committed
      2026-12-04T10:34:53Z. The pull request was last updated
      2026-12-04T10:55:38Z, and its state is as item 16 records it.
    - **#844's file count.** Neither file now states the count as a property
      of the pin. Commit `e09d801d` of 2026-12-01T01:42:52Z, "docs(spec):
      drop the non-reproducing 8380 file count from DR-026 provenance
      sweep", removed it, eighteen days after #844 was filed. The command
      block of the record
      `spec/decision-records/DR-026-absolute-maximum-ratings.md`
      now holds the two sweeps and the 17-file count, and a
      parenthetical says of the dropped line: "a re-run at the same pin
      printed 8374 against the 8380 first recorded, and the cause of the
      difference was not established." #844's Curator measured a cause on the
      curating worker and asked for an appended, dated correction note; the
      branch instead dropped the line and left the cause unstated. This
      document's §4 subsection on that branch now reads: "DR-026 records the
      search of the pinned install (open_pdks `f6eeac7d`) for such ratings."
    - **#844's wording nit.** Unchanged. Under "Spec lines affected" the
      record still reads "`docs/chipalooza/challenge-4-proposal.md` §7 gains
      item 12, recording what landed and what stayed open", as it has since
      `1ec8f2ba`. Item 12 reached `main` with PR #837, merged
      2026-11-13T09:43:31Z, fifteen minutes before that commit.
    - **#1050's rows.** The phrase #1050 quotes appears in none of the three
      files on that branch, the record, the spec and this document, at
      `b52ec136`. At that head the analog-input rows of the spec table on that
      branch read "Chosen body–source window", the record's Open items run to
      nine, and Open item 6 is "Bootstrap excursion in the isolated sampling
      front end". Those three facts arrived in different commits: the nine
      Open items in `08b9187f` of 2026-11-30T21:20:51Z, "DR-026: carry
      special_nfet_01v8 and TOP_P/TOP_N as named open gaps; show temperature
      evidence"; Open item 6's heading and rewrite in `ce93e6df` of
      2026-12-03T17:59:51Z, "Derive ADC pin limits from the connected
      terminals"; and "Chosen body–source window" in `ac128f7f` of
      2026-12-04T06:53:46Z, "docs(spec): qualify ADC domain crossings and
      pin-drive evidence". That item recovers its figures by addition from the
      archived record
      [`sim/sampling-frontend/records/20261106-193500-8d6bce2.md`](../../sim/sampling-frontend/records/20261106-193500-8d6bce2.md),
      which this tree also holds: "1.6000 + 1.6878 = 3.2878 V" at
      `VINP/VINN = 1.6/0.2 V`, and "0.9000 + 1.7030 = 2.6030 V" with both
      inputs at 0.9 V. The record's own table carries the addends, `TOP_P`
      beside `Vgs(Msw_p)`. It states that
      the archived bench "omits simultaneous `SAMPLEB` and `BOOST_P` samples
      at 409 ns, leaving this stress open", and names who settles it: "Settled
      by: the operator — accept the extrapolation with it declared, or a
      superseding record that bounds the nodes on evidence this repo does not
      yet have". The spec table on that branch carries "Internal bootstrap
      nodes (`G_P`/`G_N` and the devices on them)" as an open row, with
      3.2878 V across drain and source of `XSd_p` at TT/27 °C/1.80 V. The
      pull request's hand-back at that commit lists "Judge 3 and electrical
      review on bootstrap stress" as **Fixed**
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7387503351),
      2026-12-03T18:02:34Z). Against that, the plan #1050's Curator wrote for
      the issue opens "Re-run first.", and the branch adds one record under
      `sim/`, the supply-impedance record item 16 names, and touches no
      sampling bench or sampling record.
    - **#1197's passages.** The wording #1197 reports no longer appears. At
      `c922a458`, the commit its links are pinned to, the record read "The
      page publishes no breakdown voltage, no stress rating and no reliability
      (TDDB/HCI) lifetime for any device", and this document's §4 on that
      branch read "the page publishes no breakdown voltage, no stress rating
      and no reliability lifetime for any device". At `b52ec136` a search of
      the record, the spec and this document on that branch for "no
      breakdown" returns no line. Commit `ce93e6df`, committed nine minutes
      after #1197 was filed, introduced the wording that replaced it. The
      record's "Scope of the device limits" paragraph now reads: "The 1.95 V
      and 5.0 V ceilings describe model validity. The same page also lists
      junction parameters such as BVN (N+ diode breakdown). Neither the model
      spans nor the diode parameters establish an absolute-maximum rating for
      this ADC or its pins." This document's §4 on that branch now says
      "SkyWater also publishes diode breakdown parameters. These entries
      establish no absolute-maximum stress rating for the ADC pins", and its
      item 12(a) says "The PDK's separate diode breakdown data give no
      absolute-maximum rating for these ADC pins." The same hand-back comment
      lists "Second electrical review F5 and #1197 on breakdown data" as
      **Fixed**.
    - **The issue parked on #1049, read live on 2026-12-05.**
      [#1051](https://github.com/2AMLogic/sky130-sar-adc/issues/1051),
      "sim/spec-coverage.json: claim_class vocabulary comment has a line in
      the wrong entry", was filed 2026-11-22T21:44:05Z and parked on #1049 at
      21:45:52Z. It reports a comment-only defect, measured at `0412cb1b` and
      introduced by that pull request's first commit, `e4ab55c6`: the
      `_comment` block of `sim/spec-coverage.json` documents the `claim_class`
      vocabulary, and inserting the `ratified-gap` entry left the `unbenched`
      entry ending mid-clause at "so" while its closing line, "ratifying a row
      mechanically forces a bench.", sat at the tail of the new entry. It
      measured that nothing reads the block: no code consumes `_comment`, the
      rendered `sim/spec-coverage.md` does not include the prose, and
      `python3 sim/check_spec_coverage.py` passes either way. It asks that
      the line be moved back.
    - **What #1049's branch holds at `c0643d5d`, the head item 18 records.**
      The block has 42 lines, and the line directly follows the `unbenched`
      entry's "so", which is the change #1051 asks for. It moved in commit
      `60545844` of 2026-11-26T07:13:20Z, "Treat ideal CDAC reference
      readbacks as harness checks"; at `e4ab55c6` and `77a8f0ce` it still
      followed "owns closing the gap". On this tree the block has 38 lines,
      its `unbenched` entry is complete, and there is no `ratified-gap` entry
      to misplace.
    - **Why no verdict in this document moves.** On 2026-12-05 the changes
      requested by the four follow-ups were still off `main`. Both #842 and
      #1049 were unmerged, and #842 was held for ratification (item 16).
      After #842's merge and the two follow-up closures, §2.2.2's row stays
      **PARTIAL**, item 12(a) stays open, §4's `V_REF`, `LSB (differential)`
      and *Sampling cap (CDAC unit × array)* rows stay as item 18 records
      them, and no spec row is relaxed. Whether a branch's change answers the
      issue filed against it is for that issue's own tracker once its pull
      request lands. #1197's body carries its own test: "Recheck the merged
      text before opening a follow-up. If #842 incorporates the correction,
      verify the three passages there and close this issue." This document
      files nothing and closes nothing. It records where each question sits.

    This item's sole "(not in this tree)" marker
    (`spec/decision-records/DR-026-absolute-maximum-ratings.md`) was removed
    when PR #842 merged onto `main` (`e798a131`, 2026-12-11; see item 24).

21. **Items 15 and 19 describe heads both pull requests have left, and the
    125 °C disabled-control residual of item 19 now has its own issue
    (added 2026-12-05, issue #121).** Item 15 records #1219 at `d25e4b6a`
    and item 19 records #1121 at `7fdeaaf2`, each read on the day it was
    written. On 2026-12-05 the EE key's change request on each of those heads
    was routed to the Doctor, each branch then merged `main` and moved on,
    and a review of #1121 filed #1230 for the residual item 19 already
    describes. Until this update no passage of this document named #1230,
    `eeb85115` or `f4466291`. All times below are UTC on 2026-12-05 unless a
    date is given. What each branch holds is recorded with its source and
    not adopted as a finding of this document.

    - **#1219, the pull request of item 15, read live on 2026-12-05.** It is
      open, labeled `loom:pr` and `loom:blocked`, GitHub reports it
      `MERGEABLE` / `CLEAN`, and its head is `eeb85115`, committed
      06:30:43Z. How it left `d25e4b6a`: at 06:19:43Z the EE key's
      `request-changes` on `d25e4b6a` was routed to the Doctor, which applied
      `loom:changes-requested` and removed `loom:pr` and, if present,
      `loom:blocked`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433268744)).
      The Doctor pushed `fcb7064d` at 06:22:58Z, its fix `85cb4d37` and a
      merge of `main`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433309089)).
      The Judge then requested changes on a red run
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433370750),
      06:28:05Z): "`AssertionError`: 2 absent-path violations, starting with
      `challenge-4-proposal.md:7416: spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md
      is asserted absent ("(not in this tree)") but now exists in this
      repository`". The Doctor's `eeb85115` removed item 15's two markers on
      that branch
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433415015),
      06:31:27Z). The Judge approved `eeb85115` at 06:40:08Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433533657))
      and again at 06:52:25Z in an independent second review
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433695652)).
      Champion restated its ratification hold at `eeb85115`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433575465),
      06:42:42Z). At this head the market key's verdict is
      `adequate-for-catalog` (marker dated 06:43:24Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433584573)),
      as it was at `fcb7064d`; at `d25e4b6a` it was `escalate`. The EE key's
      verdict is `request-changes` (marker dated 06:54:16Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433719197)),
      as it was at both earlier heads. Item 15 says Champion requires both
      keys to approve the head before it merges automatically. The EE key's
      approval is the one still outstanding.
    - **What `DR-029` changed at `eeb85115`.** `85cb4d37` edits the record
      only, 39 lines added and 8 removed, and the figures item 15 reports are
      unchanged. Three things moved. The record no longer quotes the gains of
      an asymmetric-load control, and now says the referral "rests on
      ngspice's documented single-source `.noise` semantics, not on a
      measurement archived here". A new bullet, "Basis of the `sqrt(2)`
      replacement (structural, not the ratio)", states that the `1.000000`
      ratio "is a *null* statistic and does not by itself falsify a `sqrt(2)`
      factor". And the re-mint that ratification was to trigger is now
      gated: "**but only after** the regeneration-inclusive transient noise
      measurement of #350 exists (or a stated bound on the omitted
      regenerative-phase noise is recorded in its own decision record)";
      "Ratifying this record changes the measurement convention; it does not
      by itself authorize the re-mint." The Doctor's hand-back lists these as
      the EE key's three findings at `d25e4b6a`. The EE key's overall verdict
      at `eeb85115` names a further point: "the estimator DR-029 adopts
      integrates only to 1 GHz while the sub-model's own pole sits at
      2.9–5.0 GHz".
    - **#1121, the pull request of item 19, read live on 2026-12-05.** It is
      open, labeled `loom:pr` and `loom:blocked`, GitHub reports it
      `MERGEABLE` / `CLEAN`, and its head is `f4466291`, committed
      08:49:00Z. Its issue #1118 is open and labeled as item 19 records. How
      it left `7fdeaaf2`: at 06:17:55Z the EE key's `request-changes` on
      `7fdeaaf2` was routed to the Doctor
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7433246913)).
      The Doctor's first hand-back is at `c546e23c`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7433309829),
      06:23:01Z). The Judge then requested changes on a red run. The failing
      gate was the sign-off attestation, not this document
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7433385094),
      06:29:13Z). The Judge approved the Doctor's `853503a7` at 06:45:58Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7433615922)),
      and Champion restated its ratification hold at that head
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7433647570),
      06:48:30Z). A second Judge review then requested changes at the same
      head
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7434172980),
      07:29:33Z), and Champion kept the pull request parked
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7434730171),
      08:14:36Z). The Doctor's `f4466291` answers that review
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7435184270),
      08:50:08Z). The Judge approved `f4466291` at 09:01:05Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7435326765))
      and again at 09:15:03Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7435505046)).
      At this head the EE key's verdict is `request-changes` three times, the
      latest marker dated 09:11:33Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7435462136)),
      and the market key's is `escalate` (marker dated 09:06:25Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7435398602)).
      Both keys withhold approval, as they did at `7fdeaaf2`. The last hold
      notice on the thread is the one at `853503a7`; none had been posted at
      `f4466291` when this was read. The
      [Champion’s hold digest (#94)](https://github.com/2AMLogic/sky130-sar-adc/issues/94)
      item 19 cites was rewritten at 2026-12-05T05:27:25Z and carries the
      same sentence for #1121. So item 19's "the current head `7fdeaaf2`"
      names the head before last, and what it says of the keys holds at
      `f4466291` too.
    - **Both closing sentences of items 15 and 19 came true, on the
      branches.** Each says the citation gate fails on the day the pull
      request merges. Each branch merged `main` first, and so carried the
      markers into a tree that holds the paths. #1219's merge `fcb7064d`
      carried all 34 markers `main` held, and the Judge reported the two
      check-29 failures above from that branch's own CI. #1121's merge
      `237f3e50` carried the same 34, and its Doctor found the gate red
      before pushing: "`main` added
      `docs/chipalooza/challenge-4-proposal.md` passages saying the DR-028
      paths are "(not in this tree)". This PR lands those paths, so
      `check:proposal-citations` failed after the update (15 citations)."
      `cb514fad` then dropped fifteen markers, item 19's fourteen and item
      17's one for the same record, leaving 19; `eeb85115` dropped item 15's
      two, leaving 32. All 34 still describe this tree, and the gate passes
      on it.
    - **What #1121's branch holds at `f4466291` that item 19 does not
      list.** Two append-only records and their raw data, both added by
      `f4466291` and both stating "No spec row is graded". The first,
      `sim/cdac-array-transfer/records/20261204-115447-f0dfb80e.md`
      (not in this tree), is the record of the disabled-mismatch control
      whose CSV item 19 cites. It tabulates the peaks item 19 reports and
      marks the 125 °C INL as outside the campaign's `0.25`-LSB control. It
      also states its own limits: "this record was written after the CSV
      was committed (it was cited without a record at `853503a7`). Only the
      CSV exists as raw output". The second,
      `sim/cdac-array-transfer/records/20261205-084000-125941c5.md`
      (not in this tree), is the probe #1230 rests on: two single-unit local
      runs at `tt_mm`, 125 °C, 1.8 V, `mismatch_scale = 0`, seed 1. The shipped
      deck reads `0.2272` / `0.4395 ADC LSB` peak DNL / INL. The same deck
      with every bottom-plate switch widened 10x reads `0.0032` / `0.0025`.
      The record concludes "the residual belongs to the bottom-plate switch
      devices at 125 °C and not to the capacitors, the reset timing or the
      sampling instant", and lists as not established the physical
      mechanism, the other two temperatures with wide switches, and whether
      the bench should keep the design's widths. `DR-028` changed in the
      same commit. It now says of the coherent-sine record that it
      "(`20261106-193045-7bdf8c4`) does not grade the ENOB row", set beside
      an ideal 10-bit quantizer at `50.89 dB` and `8.161 bits`; and of the
      residual that "A 125 °C probe with 10x wider switches gave
      0.0032 / 0.0025 ADC LSB peak DNL / INL". Earlier the same day `4dfa476e` had scoped the
      `1.41 ADC LSB` figure item 19 reports: it "applies to this two-array
      bench only", beside a sign-gated converter figure of
      "`3 × √511 × 0.014737 ≈ 0.999 ADC LSB`", and "The 1.41 ADC LSB figure
      is not evidence about converter plate sizing." On that branch
      `spec/target-spec.md` qualifies the `1.925 µm` side item 19 reports
      "at zero tolerance offset (`tol_m3 = 0`)".
    - **#1230, read live on 2026-12-05.**
      [#1230](https://github.com/2AMLogic/sky130-sar-adc/issues/1230), "CDAC
      bench: disabled-mismatch control leaves 0.44 LSB deterministic INL at
      125 C, attributable to the design-width bottom-plate switches", was
      filed 08:59:16Z and says of itself "Surfaced during review of PR #1121
      (`Part of #1118`)." It is
      open, labeled `loom:blocked` and nothing else, and its body carries a
      park record on #1121 by its Curator at 09:00:23Z. It recomputes the
      peaks of the committed control CSV with the repo's own metric and
      reads the two 125 °C runs from their `klt` reports, "from that PR's
      own committed raw evidence (no new simulation)". It separates two
      consequences. For the bench, the confirming campaign's hot grades are
      "void in advance". For the design, "If this is a property of the
      design's switches and not of the bench, then at 125 °C the converter
      carries ≈ 0.44 LSB of deterministic INL — about 44 % of the ±1 LSB
      criterion in `spec/target-spec.md`'s INL/DNL row — **before** any
      mismatch contribution." That clause names the row's former candidate.
      On this tree the row reads `≤ ±2.0 LSB (target)`, DRAFT (DR-007
      candidate), "was `≤ ±1 LSB`"; `0.4395` is 44 % of the one and 22 % of
      the other. The issue lists as not established the mechanism, whether
      the colder temperatures also improve with wide switches, and "Whether
      the right disposition is wider switches in the **design**, wider
      drivers in the **bench** only, or a documented bench limit", and makes
      no design decision. Its evidence exists only on #1121's branch: "A
      Builder cannot reproduce or probe the mechanism until it merges."
    - **Why no verdict in this document moves.** Both records are `proposed`
      and both sit on unmerged branches. `spec/decision-records/` on this
      tree holds neither `DR-029` nor `DR-028`, so item 4's decision-record
      status readout is complete as it stands. Section 4's rows stay as
      `main` holds them, #1230's evidence is not on this tree, and no spec
      row is relaxed. The citations and markers of items 15 and 19 still
      describe this tree and are left as written; their head references are
      superseded by this item, dated the same day.

    The two "(not in this tree)" markers in this item are deliberate. On
    the day pull request #1121 merges, the citation gate fails on them and
    on item 19's fourteen until both items are rewritten to what the tree
    then holds.

22. **Pull request #1219 merged, so `DR-029` and its record are now on
    `main` (added 2026-12-06, issue #121).** Item 15 records
    [#1219](https://github.com/2AMLogic/sky130-sar-adc/pull/1219) as an open,
    held pull request whose files are absent from this tree. Item 21 records
    it at `eeb85115`, with the market key at `adequate-for-catalog` (06:43Z,
    [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433584573))
    and the EE key at `request-changes` (06:54Z,
    [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7433719197))
    — so only EE approval was still outstanding — and says this
    tree's `spec/decision-records/` holds no `DR-029` file. Each was true
    when written. The pull request merged at 11:17:13Z on 2026-12-05. All
    times below are UTC on 2026-12-05 unless a date is given.

    - **From `eeb85115` to the merge, read from the pull request's thread.**
      At 09:56:18Z the Judge requested changes on `eeb85115`, finding that
      "`NOISE_FSTOP_HZ = 1 GHz` therefore truncates the noise integral
      mid-passband, well below the sub-model's own 3-dB pole"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436063383)).
      The Doctor pushed `8224bd55` at 09:58:56Z and a merge of `main`, head
      `5e286b03`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436117041)),
      and the Judge approved that head at 10:09:57Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436246819)).
      At `5e286b03` the EE key returned `request-changes` three times
      ([first](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436294809))
      and the market key `adequate-for-catalog`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436295081)),
      and a second Judge review requested changes at 10:47:52Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436710205)).
      The Doctor pushed `baeeee20` at 10:51:42Z and a merge of `main`, head
      `145d26f5`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436768992)).
      At `145d26f5` the Judge approved twice, on two runtimes
      ([second](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7437032813)),
      the EE key changed to `approve`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436977436))
      and the market key stayed `adequate-for-catalog`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7436977641)).
      At 11:16:46Z Champion wrote "Both reviewer keys approve
      `145d26f5e8f9002bfce2ea4915990830151cf162`, so this ratification needs
      no operator sign-off (#16708)"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7437063075)),
      `loom:blocked` left the pull request at 11:16:48Z, and the merge
      followed: merge commit `4acf219f`, 74 files, 7,610 additions and 55
      deletions.
    - **What the merge put on `main`.** The record
      `spec/decision-records/DR-029-comparator-ac-noise-balanced-drive-and-referral.md`
      and its evidence,
      `sim/comparator-decision/records/20261204-100428-0cb59e70.md`, the two
      paths item 15 named as absent. Both are ordinary citations now, and
      item 15's two absence markers went with the merge: 34 remain, in items
      9 and 16 to 21. The pull request carried its own edits to this
      document, so Section 4 moved on `main` with it. The *Comparator
      input-referred noise* row gained a balanced-drive passage that ends
      "**MET** baseline / **UNMET** stretch is unchanged" and a fourth
      citation, the December record. The "Reproducing this table" note under
      the table now reads the unscaled figures beside the legacy ones. Item
      4's readout gained a `DR-029` line reading **proposed**. Four counts
      moved with the new record: 57 citation pairs, 20
      `sim/comparator-decision` records, 262 SPICE decks, and 126 of 131
      records naming both an `ngspice` version and the `open_pdks` commit.
    - **The `sqrt(2)` step itself did not move.** It is where item 15 lists
      it: `differential = single_ended * (2 ** 0.5)` in
      `sim/comparator-decision/comparator_campaigns/noise.py`, the "1000 × √2"
      instruction for the September run in the note under §4's table, and the
      "differential figure sqrt(2) x inoise_total" that
      `signoff/block-manifest.json` grades. `sim/enob-estimate/run_enob.py`
      still sets `COMPARATOR_NOISE_DIFF_V = 0.8643e-3`. `DR-029` Decision 3
      held those citations conservative until ratification, and its
      Consequences and Open items still gate any follow-up re-mint of the
      published noise figures on the #350 regeneration-inclusive transient
      noise measurement (or a recorded bound on regenerative-phase noise),
      bounding `f_stop` (`10`/`100 GHz`) and choosing the estimator:
      "Ratifying this record changes the measurement convention; it does not
      by itself authorize the re-mint."
    - **The caveat item 15 does not carry.** Item 15 reports `0.8643` becoming
      `0.6111 mV rms` and `0.9051` becoming `0.6400 mV rms` at
      `tt_125c_1.80v`, and "Eight of nine corners would then meet" the
      stretch. The second Judge review at `145d26f5` noted that a reader of
      item 15 alone "gets the margin-widening half of the story without the
      countervailing truncation caveat", and the Doctor did not refresh the
      item. The merged record does carry it, in a bullet headed
      "**Band-limit caveat (1e+09 Hz upper edge)**": the archived band-edge
      gains "fit a single pole at 2.87..4.98 GHz, so 1e+09 Hz truncates the
      output-noise integral mid-passband", and "A single-pole extrapolation
      of `onoise/gain_1kHz` to convergence gives 1.0192..1.4435 mV rms,
      above the ratified `<= 1.0148 mV rms` baseline at 9/9 corners". The
      same bullet calls that "an ESTIMATE from archived band-edge gains, not
      a measurement". `DR-029` says the truncation error is one-signed, its
      Decision 1 states "**This decision does not ratify the estimator or
      the band.**", and its Open items carry the `10`/`100 GHz` re-run and
      the estimator choice. So item 15's figures are properties of the `1 GHz`
      integral, and its `8/9` stretch count is not a converged result.
    - **Where ratification stands.** Under the 2026-12-03 operator ruling
      ([`2AMLogic/loom#16708`](https://github.com/2AMLogic/loom/issues/16708),
      item 2), "the existing reviewer keys (EE + market) are enough to ratify
      by merge, without operator sign-off. The operator keeps a veto window
      after the merge (revert or reopen), not a gate before it." Champion
      recorded both reviewer key approvals at `145d26f5` at 11:16:46Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1219#issuecomment-7437063075)),
      and #1219 merged at `4acf219f` at 11:17:13Z on 2026-12-05. Ratification
      of `DR-029` therefore took effect at that merge, subject to the
      post-merge operator veto Champion's notice names: "within 24 hours of
      the merge, revert it or reopen the decision". Alongside that outcome,
      the committed `DR-029` file on `main` at `76fb5d34` still literally
      reads `proposed` in its Status field ("Ratification is via the
      operator's approval of the PR resolving #1213"). At this item's 10:32Z snapshot on
      2026-12-06 (~23 hours after the merge), ratification had taken effect
      and the 24-hour veto window was still open; no commit on `main` after
      `4acf219f` touched `DR-029`, its evidence or
      `signoff/block-manifest.json`, and none reverted the merge. Even with
      ratification in effect, changing the published noise figures in
      `signoff/block-manifest.json`, `sim/enob-estimate/run_enob.py` or §4
      remains gated on the measurement work in `DR-029`'s Consequences and
      Open items (#350 regeneration-inclusive transient noise measurement or
      a recorded regenerative-phase bound, `10`/`100 GHz` `f_stop` sweep and
      estimator choice), so this document keeps the §4 row as the merge left
      it. Issue #1213 closed with the merge at 11:17:16Z and was reopened at
      18:05:50Z by post-merge bookkeeping, which read the criterion
      "Out-of-band: none; all criteria are CI-checkable." as an out-of-band
      step and labeled the issue `loom:operator`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/1213#issuecomment-7442819989)).
    - **The four pull requests of items 16 to 19 that are still open, heads
      only, read live at 10:32Z on 2026-12-06.** #842 is at `8fdb2e3a`,
      committed 2026-12-06T07:01:28Z and labeled `loom:review-requested`;
      items 16 and 20 name `b52ec136`. #1049 is at `8cece854`, committed
      2026-12-05T11:37:32Z and labeled `loom:pr` and `loom:blocked`; items
      18 and 20 name `c0643d5d`. #1121 is at `7ab92e29`, committed
      2026-12-06T10:01:21Z and labeled `loom:review-requested`; item 21
      names `f4466291`. GitHub reports all three `MERGEABLE` / `CLEAN`.
      #1036 is unchanged at `51de0d87`, labeled `loom:operator`, and GitHub
      reports it `CONFLICTING`. Their review trails are not chronicled here;
      each gets an item when it merges. None of `DR-026`, `DR-027` or
      `DR-028` is on `main`.
    - **Re-checked between 13:48Z and 14:04Z on 2026-12-06: the veto window
      on #1219 has closed with no veto on `main` or on the pull request, and
      two of the four heads have moved.** Times in this bullet are UTC on
      2026-12-06. The ratification-lane guide Champion's notice cites (its
      section "The post-merge veto", read on this worker's installed Loom
      copy, which is not a file of this repository) sets the window at "24
      hours from the forge's merge timestamp (`mergedAt`)" and says "After 24
      hours the ratification stands; changing it is an ordinary new decision,
      not a veto." #1219 merged at 11:17:13Z on 2026-12-05, so its window
      closed at 11:17:13Z on 2026-12-06. The five commits on `main` after
      `4acf219f`, as of `bab7321b`, are #1234's (`59af9c55`, `76fb5d34`) and
      this document's own #1236 (`554333a9`, `3e9e4c02`, `bab7321b`). None
      touches `DR-029`, its evidence, `signoff/block-manifest.json` or
      `sim/enob-estimate/run_enob.py`, whose blobs at `bab7321b` are the ones
      at `4acf219f` (`633704ef`, `d388858f`, `7f89eba2`, `16fc28f9`). The
      three pull requests opened since the merge are #1234, #1235 and #1236,
      none a revert, and #1219 has no comment, review or review comment after
      the merge. The record's own text did not move with the window. Its
      Status field still reads `proposed`, Decision 3 is worded "While
      `DR-029` is `proposed`", and its Open items still list "Operator
      ratification of `DR-029`." The Status line names the act as
      "Ratification is via the operator's approval of the PR resolving
      #1213". Item 4's readout restates that field and so keeps `proposed`.
      This document settles nothing between the lane's outcome and the
      record's wording, and edits neither; #1213, the record's own issue, is
      open, labeled `loom:operator` and was last updated
      2026-12-05T18:05:57Z. Closing the window authorizes nothing by itself:
      in the record's Consequences, the follow-up pull request begins "Once
      ratified", and that passage still ends "Ratifying this record changes
      the measurement convention; it does not by itself authorize the
      re-mint."

      The four heads, read at 14:04Z and moving: #842 has three commits after
      `8fdb2e3a` and is at `fd591f8d` (committed 13:13:22Z), labeled
      `loom:pr`, `MERGEABLE` / `CLEAN`. #1121 has six commits after
      `7ab92e29` and is at `a0368648` (committed 13:50:56Z), labeled
      `loom:treating`, `loom:changes-requested` and `loom:ci-failure`,
      `MERGEABLE` / `BLOCKED`. Each label set differs from the one the 10:32Z
      reading recorded. #1049 is unchanged at `8cece854` (`loom:pr`,
      `loom:blocked`), `MERGEABLE` / `CLEAN`, and #1036 at `51de0d87`
      (`loom:operator`), `CONFLICTING`. None of `DR-026`, `DR-027` or
      `DR-028` is on `main`.

      Read in the same pass and found unchanged: all thirteen pages of
      §2.2.7's table, fetched at 13:48Z, match it in bytes, SHA-256 prefix
      and `Last-Modified`, so what §2.2.7 records is still what they say; the
      three harness commits §2.2.7 records, `408929052ca2`, `2ef5a86964b4`
      and `64299a0d8c8c` (`git ls-remote` at 13:58Z); and #103, open,
      labeled `loom:operator` and last updated 2026-11-04. This bullet adds
      itself and edits nothing else, so no verdict moves, for the reasons the
      next bullet gives.
    - **Why no verdict in this document moves.** The merge restated §4's
      noise row and kept its verdicts, and this item edits nothing outside
      Section 7. §4 keeps **MET** baseline and **UNMET** stretch on the
      November and September runs it cites, `signoff/block-manifest.json`
      keeps its conservative citation, and no spec row is relaxed. The
      record's single-pole estimate is the record's; it is not a measurement
      and this document does not grade against it. Acceptance criterion 3
      remains unmet, held on #103, which is open, labeled `loom:operator`
      and was last updated 2026-11-04.

23. **The operator has ruled on #842's market escalation, and the record
    on that branch now carries a second, open decision, on the reference
    span (added 2026-12-06, issue #121).** Item 16 records
    [#842](https://github.com/2AMLogic/sky130-sar-adc/pull/842) at
    `b52ec136`, held for ratification with the market key's escalation
    open, and quotes Champion's digest: "Ratification of
    `spec/target-spec.md` awaits a decision on CLK rail excursions and
    the 1.98 V verification point." It also says no EE verdict yet named
    `b52ec136`. Each was true when written. Since then the EE key
    approved that head, the operator ruled, the branch moved through
    four heads that carry reviewer verdicts, and the digest dropped its
    entry. Until this update no passage of this document named the
    ruling. Times below are UTC on 2026-12-06 unless a date is given.
    What the branch holds is recorded with its source and not adopted as
    a finding of this document.

    - **The EE key at `b52ec136`, on 2026-12-05.** `approve` at
      11:20:32Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7437107981))
      and again at 11:41:46Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7437371576)).
      The market key's last verdict on that head is the `escalate` of
      2026-12-04T10:55:38Z that item 16 records; none later names it.
      The pull request's commit list shows nothing pushed between
      `b52ec136` and the ruling.
    - **The ruling, 04:53:23Z.** The operator posted on #842
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7451841522)):
      "Ruling on the market escalation: the clock, reference and reset
      excursions (CLK 3.8 mV below VGND and 4.6 mV above VPWR;
      VREFP/VREFN/RST_B about 5 mV out) are a **drive-scheme
      requirement, not a relaxation of the limits**. Doctor: (1) rebase
      (dirty, 49 behind); (2) add an integration drive rule per EE F1, a
      series-R or on-die clamp margin, since the ideal arm has 0.000 mV
      clock margin by construction; (3) split the published operating
      range from the stress ratings (market F2), which also accounts for
      the 30 mV between the 1.95 V model ceiling and the ratified 1.98 V
      corner. Then Judge, and both keys again at the new head." The
      comment closes by recording how it was made: "Operator ruling
      (@rjwalters, 2026-12-06, attended `/fleet:decide` round
      20261206-r27, q9 (r27-sar-adc-842): "approve all" on the presented
      list, which chose the recommended option)." It is not the release
      item 16 describes. It does not begin `clear the hold —`, and it
      sends the pull request back to the Doctor instead of accepting the
      outstanding limits. The same edit removed `loom:pr` and
      `loom:blocked` and applied `loom:changes-requested` and
      `loom:merge-conflict`. Champion's last entry on the thread is its
      merge step's lease release at 04:40:23Z, `outcome=held`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7451685692));
      its last hold notice is the one item 16 describes
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7409276828)),
      and no Champion comment follows the ruling.
    - **Every figure the ruling cites is in the record as `b52ec136`
      held it.** Item 16 reports the two clock minima, −3.771 mV and
      −4.566 mV. The ruling rounds them to 3.8 mV and 4.6 mV. Both
      come from the default-solver run and lack a convergence check.
      The "about 5 mV" are the three pin deficits that
      head's Open item 7 tabulates, 5.19, 4.51 and 5.34 mV on `VREFP`,
      `VREFN` and `RST_B`. The 30 mV is Open item 5's conflict, which
      that head left with "This record states the conflict and resolves
      nothing."
    - **What the Doctor reported doing with it.** A first Doctor stood
      down at 04:56:23Z without pushing
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7451874631)).
      The next merged `main`, pushed `e35985f6` and reported each of the
      ruling's three items "fixed": the rebase, with "One conflicted
      file, `docs/chipalooza/challenge-4-proposal.md`, three hunks"; the
      integration drive rule, "mirrored in `spec/target-spec.md` and
      proposal §4"; and the split of operating range from stress ratings
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7452601828)).
      The same hand-back bounds what that is. "Windows are not relaxed."
      "No new simulation was run, so no claim is made that any scheme
      meets the windows." The margin value is "left **open** (#836)" and
      the operating range "stays **open**". Its EE F4 and F5, and its
      market F1 and F3 to F6, are "**still open**"; the market ones
      "need drive-scheme evidence or operator decisions". It ends: "Both
      ratification keys need re-issuing at the new head."
    - **What the record holds at `fd591f8d` that `b52ec136` did not.**
      The record is the one item 16 names, absent from this tree and
      read on the branch at both heads this pass. Two passages are each
      headed "(operator ruling on PR #842, 2026-12-06)". The drive rule
      asks that "For each pin, the minimum of `Vpin − lower` and the
      minimum of `upper − Vpin` over the conversion must both be
      positive." The other keeps three quantities apart: the PDK's
      model-validity span; an operating range of which "This record
      publishes none"; and stress ratings, for which "every
      stress-rating row (undershoot, storage temperature, ESD and
      latch-up current, output back-drive) is **open**". The Status
      field reads `proposed` at both heads, while its sentence changed.
      At `b52ec136`: "Ratification is the operator's approval of the PR
      that carries it, on the same ratification-via-PR route DR-003 took
      through #27." At `fd591f8d`: "Ratification is the operator's
      approval of the PR that carries this record. That approval must
      explicitly adopt the proposed limits after EE and market review."
      The Doctor's hand-back at `8fdb2e3a`, at `9dc9a5c4` and at
      `fd591f8d` each says the record is still proposed.
    - **A tenth open item, absent at `b52ec136`, `e35985f6` and
      `8fdb2e3a`.** At `8fdb2e3a` the Judge asked to "Make the
      reference-drive conflict explicit", because "The ratified rows
      specify `V_REF = V_DD = 1.80 V` and a differential LSB of
      3.515625 mV. DR-026 requires positive margin at both reference
      pins. At nominal rails those two margins sum to
      `1.80 V − (VREFP − VREFN)`, exactly zero at the ratified span."
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7456976832)).
      The Doctor answered at `9dc9a5c4`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7457143887)),
      and at `fd591f8d` the record's tenth open item, "Reference span
      and integration margin", states: "The operator’s positive-margin
      drive rule creates the conflict with the ratified full span." Its
      example moves each reference 5 mV inward on ideal rails, to "a
      1.790 V span and a 10-bit differential LSB of
      `2 × 1.790 V / 1024 ≈ 3.496094 mV`, versus the ratified
      3.515625 mV". It closes: "**Settled by the operator before drive
      qualification.** Preserving the 1.80 V reference span and
      3.515625 mV LSB requires wider die rails. That choice revisits
      DR-003's nominal rail and rail-equality requirement and needs
      evidence against the supply and device limits (Open items 5 and
      6). Keeping 1.80 V die rails requires a superseding decision on a
      smaller `V_REF` and its derived LSB." The record's "Spec lines
      affected" names §4's `V_REF` and *LSB (differential)* rows for
      that decision and the Corners row for Open item 5.
    - **The trail since, heads and verdicts only.** Six commits follow
      `b52ec136`, four of content and two merges of `main`.
    - **`e35985f6`, committed 05:52:14Z.** The Judge requested changes
      on a red run at 05:58:42Z; the failing gate was the sign-off
      attestation
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7452658288)).
      The EE key returned `approve` at 06:48:10Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7453226942))
      and `request-changes` at 06:48:35Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7453231816))
      and 06:54:28Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7453299943)).
      The market key returned `uncompetitive` at 05:58:24Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7452655174)).
    - **`8fdb2e3a`, committed 07:01:28Z.** The Judge requested changes
      at 11:56:27Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7456976832)).
      The EE key returned `request-changes` three times, the market key
      `escalate` twice
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7454047623))
      and `uncompetitive` once
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7454069465)).
    - **`9dc9a5c4`, committed 12:07:27Z.** The Judge requested changes
      at 13:03:56Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7457857622)).
      The EE key returned `request-changes` once
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7457772419))
      and the market key `escalate` twice
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7457178184),
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7457222572)).
    - **`fd591f8d`, committed 13:13:22Z.** The market key returned
      `escalate` at 13:49:37Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7458478984))
      and the EE key `request-changes` at 13:53:14Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7458528717)).
      The Judge approved at 13:58:45Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7458602826)):
      "A proposed decision record that states PDK-sourced device bounds,
      names the rows it cannot source, and resolves nothing it is not
      entitled to resolve."
    - **Where #842 stood at 16:42Z.** Open at `fd591f8d`, labeled
      `loom:pr` and nothing else, `MERGEABLE` / `CLEAN`, and unchanged
      since 13:59:02Z; no comment follows the Judge's approval. Both
      keys withhold approval at this head. The market key's first
      finding asks: "Route to `loom:operator` to settle supply,
      reference span and LSB, then demonstrate compliant drives across
      corners. The 1.98 V corner also exceeds the 1.95 V model ceiling."
      The EE key's three findings are each about evidence tier: figures
      "cited only to a PR comment", a solver table with "no committed
      record, deck, log or `reltol` override" at that head, and clock
      margins that "come from one corner, a dirty tree". The hold
      notice's condition, "Automatic ratification requires approving EE
      and market reviews on this commit", was written for `b52ec136`;
      read as a standing condition, it is not met at `fd591f8d` either.
    - **Champion's digest no longer lists #842, nor #1121.** Four
      versions of the digest were read this pass, stamped 16:02:28Z,
      16:31:22Z, 16:42:12Z and 16:43:34Z in its own "Last updated"
      field (GitHub records the matching edits at 16:02:34Z,
      16:31:23Z, 16:42:13Z and 16:43:35Z: six seconds after the
      first stamp, one second after each of the other three). The
      [Champion’s hold digest (#94)](https://github.com/2AMLogic/sky130-sar-adc/issues/94)
      has two rows each time, #1049 and #1235, and its aggregate line
      reads "Merge-risk holds: 2 open PR(s)". Its wording is not stable:
      the first and fourth readings read alike, and so do the second and
      third, but the two pairs differ. In the second and third the #1049
      row reads "Ratification by merge for DR-026. The EE and market
      approvals are required for this head." The sentence item 16 quotes
      for #842, the one item 19 quotes for #1121, and the one item 21
      found still there at 2026-12-05T05:27:25Z are in neither. The
      digest says of itself that it is "**overwritten in place every
      pass**", so none of the December 6 versions listed above carries
      those rows. The earlier wording survives in issue #94's edit
      history: the 2026-12-04T20:18:38Z revision has the #842 row (CLK
      rail excursions and the 1.98 V verification point) and a #1121
      row, and the 2026-12-05T05:27:27Z revision has both rows in the
      wording item 21 quoted.
      Neither version gives a reason for a row's leaving. Of released
      holds, both say "**Released, not yet merged**: none", and one
      adds: "The core REST quota was exhausted. GitHub search returned
      two candidates for released holds. A paginated check of their
      trusted comments confirmed neither has a released hold." It names
      neither candidate, and this pass found no release and no restated
      hold stated on either thread. What the threads do show is above
      for #842, and, for #1121, the EE key's change request on
      `f4466291` routed to the Doctor at 04:46:58Z by an edit whose
      notice says it "removed `loom:blocked` if present"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7451761857)).
      So items 16, 19 and 21 each cite a digest entry that is no longer
      there, and whether Champion's hold on #842 still stands is written
      nowhere this pass read.
    - **The other three heads of item 22.** #1121 moved twice while this
      pass ran. Read at 16:14Z: `3a512f0b`, two commits after
      `a0368648`, labeled `loom:changes-requested`, `MERGEABLE` /
      `CLEAN`. Read at 16:26Z: `2af4072a`, committed 16:19:38Z, labeled
      `loom:changes-requested` and `loom:treating`, `MERGEABLE` /
      `BLOCKED`, five commits after `a0368648`. Read at 16:42Z: the same
      head, labeled `loom:review-requested` and `loom:treating`; at
      16:50Z, `loom:review-requested` and `loom:reviewing`. Verdicts
      exist at two of the heads between, `59c4bfb2` and `3a512f0b`: at
      both the EE key returned `request-changes` and the market key
      `escalate`, so both still withhold approval, as at every head item
      21 records. #1049 is unchanged at `8cece854` (`loom:pr`,
      `loom:blocked`), `MERGEABLE` / `CLEAN`, and #1036 at `51de0d87`
      (`loom:operator`), `CONFLICTING`. None of `DR-026`, `DR-027` or
      `DR-028` is on `main`.
    - **Where the second decision sits.** On the pull request, as item
      16 says of the first. Of the twelve open issues with
      `loom:operator` read this pass, none matches #842, `DR-026`,
      1.98 V, "reference span" or "absolute limits" in a search of
      titles, bodies and comments; no open issue matches "3.496094" or
      "reference span" under any label. The market key's finding at
      `fd591f8d` asks for that route. This document files nothing and
      decides nothing; it records where the question sits.
    - **Read in the same pass and found unchanged.** All thirteen pages
      of §2.2.7's table, fetched from 16:14Z to 16:15Z, match it in HTTP
      status, bytes, SHA-256 and `Last-Modified`; the three harness
      commits §2.2.7 records, `408929052ca2`, `2ef5a86964b4` and
      `64299a0d8c8c` (`git ls-remote` at 16:14Z); `DR-007`, still
      `proposed`; and #103, open, labeled `loom:operator` and last
      updated 2026-11-04. #1213 and `DR-029`'s Status field are as item
      22 records them.
    - **Re-checked between 19:11Z and 19:28Z on 2026-12-06: #1121 has
      moved through four heads since `2af4072a`, the EE key approved two
      of them, and the digest lists the same two pull requests.** Times in
      this bullet are UTC on 2026-12-06. Each earlier reading was true
      when written.

      #1121's trail since the 16:42Z reading, heads and verdicts only. At
      `2af4072a` itself, after that reading, the EE key returned
      `request-changes` three times
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461078474))
      and the market key `escalate` four times
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461118921)),
      and the Judge requested changes on a red run at 16:51:39Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461093733));
      the failing gate was the sign-off attestation. Four commits follow,
      none a merge of `main`. At `18d0b508`, committed 16:55:55Z, the
      market key returned `escalate` twice
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461324887))
      and the EE key `approve` at 17:09:33Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461357404)),
      and the Judge requested changes at 17:09:39Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461358813)).
      No verdict of either key or of the Judge stands at `e4744edf`,
      committed 17:17:34Z. At `7b58d44e`, committed 17:21:48Z, the
      market key returned `escalate`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7461892353)),
      the EE key `request-changes` three times
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7462010522))
      and then `approve` at 18:00:10Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7462094890)),
      and the Judge requested changes at 17:56:47Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7462045576)).
      At `4ac76dfc`, committed 18:06:15Z, the EE key returned
      `request-changes` three times
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7462313508))
      and the market key `escalate` four times
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7462313708)).

      So the reading under **The other three heads of item 22** above,
      "both still withhold approval", held at `2af4072a` and does not
      describe `18d0b508` or `7b58d44e`: the EE key's latest verdict at
      each of those is `approve`. Neither is a first on this pull request.
      An `approve` marker of the EE key also stands at eight heads before
      `2af4072a`, the earliest `11386ad9`, on 2026-11-30. The market key
      withheld at all four heads, so no head carried both keys' approval,
      and nothing merged. Its last verdict at `4ac76dfc` asks to "route
      target selection to `loom:operator` under #1201", and that route has
      an issue: #1201 is open, labeled `loom:operator` and last updated
      2026-12-03T20:49:48Z. The reference-span decision recorded above
      under **Where the second decision sits** has none. Read at 19:11Z:
      #1121 is open at `4ac76dfc`, labeled `loom:review-requested`,
      `MERGEABLE` / `CLEAN` and last updated 18:41:28Z, and no verdict of
      the Judge stands at that head. Read again at 19:28Z, before this
      push: the same head and the same verdicts, labeled
      `loom:review-requested` and `loom:reviewing`, last updated
      19:17:53Z.

      The digest was edited eight more times between 17:20:51Z and
      18:59:51Z, by GitHub's edit times (read at 19:16:06Z, from a list of
      100 revisions with no further page). Read at 19:12:08Z, its "Last
      updated" field reads 18:59:47Z, four seconds before the matching
      edit. It carries the same two rows, #1049 and #1235, and neither #842
      nor #1121, and "Released, not yet merged" still reads "none". The
      #1049 row's reason is not the sentence the second and third readings
      under **Champion's digest no longer lists #842, nor #1121** quote. It
      names "Ratification by merge" as the hold, declared in a `DR-026`
      record, and closes "keys at this head: hold".

      Read in the same pass and found unchanged: all thirteen pages of
      §2.2.7's table, fetched at 19:11Z and again from 19:28:18Z to
      19:28:20Z, match it in HTTP status, bytes, SHA-256 and
      `Last-Modified`, so what §2.2.7 records is still what they say; the
      three harness commits §2.2.7 records, `408929052ca2`, `2ef5a86964b4`
      and `64299a0d8c8c` (`git ls-remote` at 19:11Z and at 19:28:20Z);
      #842, open at `fd591f8d`, labeled `loom:pr`, `MERGEABLE` / `CLEAN`
      and last updated 13:59:02Z, so no comment follows the Judge's
      approval; #1049 at `8cece854` (`loom:pr`, `loom:blocked`),
      `MERGEABLE` / `CLEAN`, and #1036 at `51de0d87` (`loom:operator`),
      `CONFLICTING`; none of `DR-026`, `DR-027` or `DR-028` on `main`;
      `DR-007`, still `proposed`; #103, open, labeled `loom:operator` and
      last updated 2026-11-04; #1213 and `DR-029`'s Status field, as item
      22 records them; and the twelve open issues with `loom:operator`,
      none of which names #842, `DR-026`, 1.98 V, "reference span",
      "absolute limits" or "3.496094" in title, body or comment. The only
      commits on `main` after this document's #1238 (`888a02e3`) are
      #1240's two, which touch `WORK_LOG.md` and `WORK_PLAN.md` and not
      this document. This bullet adds itself and edits nothing else, so no
      verdict moves, for the reasons the next bullet gives.
    - **Re-checked between 01:00Z and 01:07Z on 2026-12-07: the operator
      has ruled on #1201 and on #103, and #1121 is two heads further on
      with both keys withholding.** Times in this bullet are UTC. A time
      with a date is as written. A time without one is on 2026-12-06 if it
      is an evening time (19:00Z to 23:59Z) and on 2026-12-07 if it is
      after midnight (00:00Z to 01:07Z); no undated time falls between.
      Each earlier reading was true when written. `main` was `74cb2d72`.

      #1121's trail since the 19:28Z reading of the bullet above, heads and
      verdicts only. The Judge requested changes at `4ac76dfc` at 21:54:57Z
      on 2026-12-06, for three changes to the evidence the pull request
      records and interprets
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465667744)).
      Two commits follow. `4094c7d` was committed at 22:03:08Z on 2026-12-06
      and `923a618` at 22:03:24Z; unlike the four commits of the bullet
      above, `923a618` is a merge of `origin/main`. The Doctor verified the
      review fixes at `923a6184` at 22:05:03Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465815553)).
      At `923a6184` the market key returned `escalate` three times, dated
      22:10:13Z, 22:11:37Z and 22:14:39Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465897241),
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465917625),
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465963905)),
      and the EE key `request-changes` once, at 22:14:39Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7465963458)),
      finding that "the recorder can suppress valid measurements when a
      control fails or a peak falls near the grading limit". That request
      came nine minutes after the Doctor's verification; whether it is one
      of the three changes the Doctor verified is not decided here. Each
      market verdict asks that target selection be routed to `loom:operator`
      under #1201, as at `4ac76dfc`. Since then `loom:reviewing` was applied
      at 23:10:10Z on 2026-12-06 and removed at 00:10:33Z, applied again at
      00:14:58Z and removed at 00:44:52Z, and the only comments after
      22:14:41Z on 2026-12-06 are the two lease records. No verdict of the
      Judge stands at `923a6184`. Read at 01:04:31Z: #1121 is open at
      `923a6184`, labeled `loom:review-requested`, `MERGEABLE` / `CLEAN` and
      last updated 00:44:52Z. No head item 23 records carried both keys'
      approval, and nothing merged.

      #1201 has its ruling. At 20:38:39Z on 2026-12-06 the operator ruled
      "Keep the candidates in draft pending converter measurements" and
      moved the issue from the operator queue to `loom:blocked`: "candidates
      stay draft until converter ENOB and INL/DNL are measured"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/1201#issuecomment-7464532662)),
      with a `by=human` park record at 20:38:41Z. The resolution was
      recorded on the issue at 21:46:08Z as option `defer`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/1201#issuecomment-7465541190)).
      Read at 01:03:15Z: #1201 is open, labeled `loom:blocked` and last
      updated 21:46:08Z on 2026-12-06. It no longer carries `loom:operator`.
      The route the market key asks for has an answer, and the answer
      defers the decision. `DR-007` stays `proposed` on `main`, §4's ENOB
      and INL/DNL rows stay as `main` holds them, and this pass measured
      nothing.

      #103 has its ruling, and it is to wait. A resolution recorded on the
      issue at 21:45:57Z on 2026-12-06 takes option `a`: "Wait still binds:
      re-park #103 as loom:blocked naming the real prerequisite (supported
      GND/VGND real-reference LVS method), keep the strict criterion"
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-7465538186)).
      The body's `by=human` park record at 20:38:30Z on 2026-12-06 names
      that prerequisite. The Guide re-applied `loom:blocked` at 00:17:05Z
      with a `by=guide` record at 00:16:38Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-7467772734)).
      Read at 01:01:11Z: #103 was open, labeled `loom:issue`, `loom:curated`
      and `loom:important`, with no `loom:blocked`, and last updated
      00:52:33Z, with no comment after the Guide's. The label events the
      API returns for #103 end on 2026-10-05, as the Guide found, so the
      step that dropped the label is not readable from the forge record.
      Read again at 01:06:35Z: open, labeled `loom:building`, `loom:curated`
      and `loom:important`, last updated 01:04:33Z, when a Builder step
      claimed it
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/issues/103#issuecomment-7468525544)).
      So #103 is in flight on a Builder step, under a ruling that says to
      wait. This document labels nothing on #103 and does not say what that
      step will land. Acceptance criterion 3 remains unmet and held on
      #103, which is open.

      `main` moved from `496bb558` to `74cb2d72` through #1243, merged
      21:51:30Z on 2026-12-06 (`WORK_LOG.md` and `WORK_PLAN.md`), and #1244,
      merged 22:55:52Z (`layout/comparator/pex/run_pex.py` and a new
      `sim/tests/test_comparator_pex_record.py`). Neither touches this
      document. #1244 removes the standing verdict from the comparator PEX
      record writer and changes nothing under `layout/comparator/reports/`,
      so the record item 3 of this section cites,
      `layout/comparator/reports/20260906-152000-eace0b6/record.md`, and the
      conclusion it quotes from that record are as they were.

      The digest was edited seven more times between 19:32:08Z and 22:21:06Z
      on 2026-12-06, by GitHub's edit times (read at 01:02:43Z, from a list
      of 100 revisions that reaches back to 2026-08-24). Its "Last updated"
      field reads 22:21:05Z, one second before the matching edit. It carries
      the same two rows, #1049 and #1235, and "Released, not yet merged"
      still reads "none". The #1049 row's reason now reads that merging
      "ratifies the CDAC row-tolerance decisions in"
      [the CDAC tolerance proposal then numbered DR-026](https://github.com/2AMLogic/sky130-sar-adc/blob/8cece85419a92c418ddb04c98c54a7d91d5518d3/spec/decision-records/DR-026-cdac-row-tolerance-decisions.md),
      and that "The ratification hold is active at head `8cece854`.", a
      wording again different from the readings above. DR-026 is present on
      the proposal branch with status `proposed` and calls for a separate
      operator decision to ratify the grading options.

      Read in the same pass and found unchanged: all thirteen pages of
      §2.2.7's table, fetched from 01:00:25Z to 01:00:27Z, match it in HTTP
      status, bytes, SHA-256 and `Last-Modified`, so what §2.2.7 records is
      still what they say; the three harness commits §2.2.7 records,
      `408929052ca2`, `2ef5a86964b4` and `64299a0d8c8c` (`git ls-remote` at
      01:00:41Z); #842, open at `fd591f8d`, labeled `loom:pr`, `MERGEABLE` /
      `CLEAN` and last updated 13:59:02Z on 2026-12-06, so still no comment
      follows the Judge's approval; #1049 at `8cece854` (`loom:pr`,
      `loom:blocked`), `MERGEABLE` / `CLEAN`, and #1036 at `51de0d87`
      (`loom:operator`), `CONFLICTING`, both read at 01:06:14Z; none of
      `DR-026`, `DR-027` or `DR-028` on `main`; `DR-007` and `DR-029`, both
      still `proposed`.

      Eight open issues carry `loom:operator` at 01:00:45Z, where the
      reading of the bullet above found twelve: #757, #836, #1014, #1099,
      #1142, #1213, #1215 and #1239. #1201 is no longer among them. A search
      of open issues at 01:04:31Z finds "reference span" only in this issue
      and "3.496094" only in this issue, where the 20:41Z search on
      2026-12-06 found it in none; the comment that reports that search
      quotes the string. No other open issue matches either, so **Where the
      second decision sits** reads the same for #842: the reference-span
      decision has no issue of its own. This bullet adds itself and edits
      nothing else, so no verdict moves, for the reasons the next bullet
      gives.
    - **Why no verdict moved in the 2026-12-06/07 passes (superseded as to
      #842's merge status by item 24).** At those snapshots the record read
      `proposed` and #842 was unmerged, so §2.2.2's row stayed **PARTIAL**
      and item 12(a) stayed open on `main`. The ruling was itself "not
      a relaxation of the limits", and no limit, window or spec row was
      relaxed. §4's `V_REF`, *LSB (differential)* and Corners rows
      stayed as `main` held them, **RATIFIED** and **MET**. The tenth
      open item described a conflict with two of them in the branch's
      own terms; this document graded nothing against it. The 2026-12-07
      bullet above added one "(not in this tree)" marker (naming #1049's
      `DR-026` file from the digest), taking the document total from 34 to
      35 before PR #842's merge removed four markers (see item 24).
      Acceptance criterion 3 remained unmet, held on #103.

24. **Pull request #842 merged (`DR-026` is now on `main`), its follow-ups
    moved, and Section 7's absence-marker counts are reconciled (added
    2026-12-12, issue #121).** Items 16, 18, 20 and 23 described
    [#842](https://github.com/2AMLogic/sky130-sar-adc/pull/842) as an open,
    held pull request with `DR-026` absent from `main`. That pull request
    merged at 2026-12-11T23:33:07Z (merge commit `e798a131`, head `ed68cd84`),
    closing [#834](https://github.com/2AMLogic/sky130-sar-adc/issues/834).

    - **What #842 put on `main` and where ratification stands.** On
      2026-12-09T23:21:46Z the operator posted a `clear the hold —` ruling at
      head `609c3ab02253` (`EE=approve`), approving and ratifying `DR-026`'s
      PDK-sourced bounds with disclosure
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7569175579)).
      The merge landed
      [`spec/decision-records/DR-026-absolute-maximum-ratings.md`](../../spec/decision-records/DR-026-absolute-maximum-ratings.md),
      [`sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md`](../../sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md),
      [`spec/target-spec.md`](../../spec/target-spec.md)'s `## Absolute limits`
      section, and the proposal updates in §2.2.2, §4 (`### Absolute limits`,
      Power, and the PVT corner-grid census), item 4's status readout, item
      12(a), and §8's provenance census (**127** of **132**). The committed `DR-026` file's `- **Status**:`
      line still literally reads `proposed` (reflected in item 4's check-15
      readout), while Champion's pre-merge evaluation at `ed68cd84` cites the
      2026-12-09 operator ruling as ratifying the record with disclosure and
      records the 24-hour post-merge veto window (2026-12-11T23:33:07Z to
      2026-12-12T23:33:07Z — now closed with no revert on `main` as of
      `0b1e46b0`). At
      2026-12-11T23:34Z, right after merge, automated EE (`request-changes`)
      and market (`escalate`) key reviews also posted at `ed68cd84` raising
      open items already disclosed in `DR-026`, plus EE F2 (`RST_B` reset
      PFETs X15/X26 `VGS = RST_B - VPWR`) and EE F3 (sampling-frontend PEX
      bench driving `SAMPLE` high to 1.80 V at `VDD = 1.62 V`).
    - **Disposition of item 20's three #842 follow-ups (reconciled live
      2026-12-13; all three closed).**
      [#1197](https://github.com/2AMLogic/sky130-sar-adc/issues/1197) closed
      2026-12-11T23:44:59Z after verifying the breakdown-voltage wording on
      `main` at `e798a131`.
      [#1050](https://github.com/2AMLogic/sky130-sar-adc/issues/1050) closed
      2026-12-12T00:15:42Z as not planned (already covered by #842 prior to
      merge; bootstrap and summing-node qualification remain open under
      `DR-026` Open items 6 and 9).
      [#844](https://github.com/2AMLogic/sky130-sar-adc/issues/844) closed
      2026-12-13T09:58:06Z (`COMPLETED`) via PR
      [#1275](https://github.com/2AMLogic/sky130-sar-adc/pull/1275) (merged
      2026-12-13T09:58:05Z, merge commit `c4f925da`, head `0d59fa4d`), after
      operator ruling `r41-f03` (`clear the hold —`, 2026-12-13T07:19:02Z,
      [comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1275#issuecomment-7668083720),
      EE key `approve`, ratifying without the market key because no ADC rating
      changes). The merge appended
      [DR-026's Correction note (2026-12-11, issue #844)](../../spec/decision-records/DR-026-absolute-maximum-ratings.md#correction-note-2026-12-11-issue-844)
      without altering earlier text: it identifies `8380` as the original
      worker's unverified observation and `8374` as the Curator worker's
      unpacked-tree count matching the reviewer (from `8381` total after
      excluding six KLayout `.cpython-313.pyc` bytecode caches and one empty
      stray file `libs.tech/ngspice/0.9)`), confirms both keyword sweeps still
      returned `0` files and the documentation-file count still returned `17`
      on that worker, and corrects `"§7 gains item 12"` to `"§7 item 12(a) is
      updated"` (noting PR #837 `56f0a0c8` introduced item 12 before PR #842
      `e798a131`). This correction note, along with parity across `DR-026`,
      `spec/target-spec.md` `## Absolute limits`, §4 `### Absolute limits`, and
      `design/sar_adc_top.spice`'s live `28` `cap_mim_m3_1` / `21` `dfrtp_1`
      (`84` `special_nfet_01v8`) device counts, is now guarded offline by
      `sim/tests/test_proposal_absolute_limits.py`.
    - **Other post-2026-12-07 milestones and unmerged-PR state (read live
      2026-12-13).**
      [`spec/decision-records/DR-030-cdac-mim-model-and-corners.md`](../../spec/decision-records/DR-030-cdac-mim-model-and-corners.md)
      (`proposed`) merged via PR #1264 (`45d6d41a`, 2026-12-08, closing #1262;
      electrical capacitance results placed beside §4's table in PR #1269).
      [`spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md`](../../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md)
      (`proposed`) merged via PR #1266 (`f887e2cb`, 2026-12-10, `Part of #103`;
      December 10 LVS diagnostic recorded in §4 and §7 item 1 in PR #1268),
      and, open at that read, PR
      [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272)
      (`MERGEABLE`, `loom:pr`, `loom:blocked`, head `02d3e251`, Judge approved
      on two runtimes and EE key `approve`) resubmits `DR-031` for two-key
      ratification after PR #1266 auto-merged without triggering the hold; on
      2026-12-13T07:19:15Z the operator posted `clear the hold —` ruling
      `r41-f05`
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7668086341)),
      ratifying `02d3e251` without the market key because `DR-031` sets no
      specification value, which at that read left #1272 short of Champion's
      hold release and the merge (it merged on 2026-12-14; see the next
      bullet). PR #1273 (`chore(loom): resync installed Loom to v0.20.125`)
      merged 2026-12-13T07:47:42Z (`bb0189fa`). #1213 (`DR-029`) closed
      2026-12-10T21:26:24Z via operator ruling `r36-q07`, and #1239 closed
      2026-12-07T06:11:07Z after PR #1242 (`a75855b8`). The three open pull
      requests carrying absent paths remain unmerged: #1036 (`51de0d87`,
      `CONFLICTING`, `loom:operator`, `DR-027`), #1049 (`b49e0d5c`,
      `CONFLICTING`, `loom:changes-requested`/`loom:blocked`/`loom:operator`,
      then carrying the CDAC tolerance proposal as `DR-026` while
      `DR-026-absolute-maximum-ratings.md` is now on `main`), and #1121
      (`e4df91eb`, `CONFLICTING`, `loom:changes-requested`/`loom:blocked`/
      `loom:operator`, `DR-028`). Champion's hold digest (#94, updated
      2026-12-13T03:54:44Z) listed four open held pull requests (#1049, #1121,
      #1272, #1275) and #1273 as released awaiting merge; #1273 and #1275
      merged on 2026-12-13 and #1272 on 2026-12-14.
    - **PR #1272 merged, so `DR-031` stands ratified at `02d3e251` and #103's
      remaining gate is #729 (read live 2026-12-14).**
      [#1272](https://github.com/2AMLogic/sky130-sar-adc/pull/1272) merged at
      2026-12-14T16:47:13Z (merge commit `15ed627f`) at head `02d3e251`, which
      ruling `r41-f05` ratified. The pull request's own comments give the
      trail. Champion recorded the operator's hold release at 16:36:56Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7706346131))
      and, the ruling being then outside the 24-hour auto-merge window,
      returned the pull request to Doctor and Judge
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7706362131)).
      Doctor verified `02d3e251` at 16:40:01Z (EE key `approve`, required
      checks passed, DCO gate `proceed`)
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7706440844)).
      Judge approved at 16:44:32Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7706575299)),
      reporting that klt 0.10.0 reproduced the 66-error control and the
      zero-error hinted match on both KLayout 0.30.12 and 0.30.13, and that
      the documented bridge produced exactly one `erc.supply_short` between
      `GND` and `VGND`. Champion auto-merged at 16:46:54Z
      ([comment](https://github.com/2AMLogic/sky130-sar-adc/pull/1272#issuecomment-7706646893)),
      recording that the market key had not posted and that the operator ruled
      without it. **What the merge changed:** one file,
      [`spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md`](../../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md).
      At that merge its `- **Status**:` line read `proposed`, so the check-15
      decision-record readout (Section 7 item 4) stayed the same at that
      read; on 2026-12-15 the Status line moved to `accepted` and that
      readout moved with it. As with `DR-026` above, the operator's
      ruling ratified the head. The record's definition of a zero-error
      match for #103's top-level LVS criterion grew from five conditions to
      seven: condition 6 requires an ERC check on the same composed GDS in
      which both ground pads resolve to distinct islands, failing on an
      `erc.supply_short` between them, and condition 7 requires the same
      `lvs.json` to report a `power_connectivity.status` that is neither
      missing nor `mismatch`. No spec row, no `sim/` record and no `layout/`
      record changed with it, so no §4 verdict moves. Guarded offline by
      `sim/tests/test_proposal_dr031_ratification.py`.
    - **What #103 waits on now, and the rest of the forge (read live
      2026-12-14).** `merge-pr.sh` returned #103 to `loom:issue` at
      17:36:47Z, and a Builder pass re-parked it `loom:blocked` on #729 at
      17:38:37Z, recording that `DR-031` was ratified at `02d3e251` in PR
      #1272, that final LVS awaits the newer-deck DRC triage and a pin that
      applies the `GND`/`VGND` hint, and that the current `0.6.0` pin drops
      it. That pin is unchanged in this tree: `layout/requirements.txt` still
      pins `klayout-tools==0.6.0`. #103's top-level LVS criterion is
      unchecked, #729 is open and `loom:blocked`, and #836 is open with
      `loom:operator`. Acceptance criterion 3 of this issue therefore remains
      unmet on three things, the ratification merge no longer among them:
      #729's DRC triage and layout pin work, a fresh pinned-build extraction
      and LVS record with the disclosed join and a zero-error match, and
      full-ADC post-layout PVT. Champion's hold digest (#94, updated
      2026-12-14T20:19:34Z) now lists three open held pull requests, #1284
      (the installed-Loom resync, mergeable) and #1049 and #1121 (both
      conflicting, out at Doctor), and no released hold awaiting merge. The
      three open pull requests carrying absent paths are unchanged: #1036
      (`51de0d87`), #1049 (`b49e0d5c`) and #1121 (`e4df91eb`), each
      `CONFLICTING` and labeled `loom:operator`.
    - **Absence-marker reconciliation (guarded by
      `sim/tests/test_proposal_absent_markers.py`).** PR #842 removed four
      markers (two in item 16, one in item 18, one in item 20) from the 35
      present after item 23's 2026-12-07 bullet. The 2026-12-25 merge of
      `main` into #1049 removed eight more (seven in item 18, one in item 23),
      whose files are now in the tree: **23** "(not in this tree)"
      assertions remain across this document (2 in item 9, 5 in item 17,
      14 in item 19, 2 in item 21; 0 in items 15, 16, 18, 20, and 23). Items 15 and 16 no longer carry stale "because this branch
      carries them" phrasing, and items 18 and 20 no longer assert in present
      tense that `spec/decision-records/` holds no `DR-026` file.
    - **Criterion-4 live re-check and why no §4 verdict moves.** Re-fetched on
      2026-12-13: all thirteen Chipalooza pages in §2.2.7 match their recorded
      byte lengths, SHA-256 prefixes and `Last-Modified` headers (`rules-4.html`
      13 704 bytes, `120db18a`). `sky130_ocd_chipalooza` `main` stays at
      `408929052ca2`, `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` stays at
      `2ef5a86964b4`, and `gf180mcu_ocd_chipalooza` `main` stays at
      `cce087421f37` (not re-read). §2.2.2 stays **PARTIAL**, no §4 verdict
      moves, no spec row is relaxed, and acceptance criterion 3 remains
      unmet, held on #103 (`DR-031`'s ratification, merged as PR #1272 on
      2026-12-14; #729 DRC triage / layout pin work, fresh pinned-build LVS,
      and full-ADC post-layout PVT).
    - **Criterion-4 live re-check (2026-12-14) and why no §4 verdict moves.**
      Re-fetched on 2026-12-14 at 21:41Z: all thirteen Chipalooza pages in
      §2.2.7 again match their recorded byte lengths, SHA-256 prefixes and
      `Last-Modified` headers, `rules-4.html` still 13 704 bytes, `120db18a`,
      Mon, 09 Nov 2026 18:49:58 GMT. `sky130_ocd_chipalooza` `main` stays at
      `408929052ca2` and `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` stays
      at `2ef5a86964b4`. `gf180mcu_ocd_chipalooza` `main` reads
      `521f53d8e8cb`, so it has moved since the read above recorded
      `cce087421f37`; none of its files was re-read, as before. §2.2.2 stays
      **PARTIAL**, no §4 verdict moves, no spec row is relaxed, and
      acceptance criterion 3 remains unmet on #103's three remaining items
      ("What #103 waits on now", above).
    - **Criterion-4 live re-check (2026-12-16) and why no §4 verdict moves.**
      Re-fetched on 2026-12-16 (§2.2.8), and a third time at 20:38Z with the
      same result: eight of the thirteen Chipalooza pages in §2.2.7 were
      republished on 2026-12-16, `rules-4.html` among them, now 13 701
      bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14 GMT. The other five match
      their recorded bytes, digests and `Last-Modified`. What moved on the
      rules page is its review list; §2.2.8 records the fetch and the moved
      dates. The three harness repository heads are those of the 2026-12-14
      read, and `gf180mcu_ocd_chipalooza` has a `tapeout_dec_2026` branch
      that none of its readers has read. Nothing in the grades of §2.2.1 to
      §2.2.7 changed but the review dates, so §2.2.2's rows are as the
      2026-12-14 bullet leaves them, no §4 verdict moves, no spec row is
      relaxed, and acceptance criterion 3 remains unmet on #103's three
      remaining items.
    - **Forge re-read (2026-12-16, 20:49Z).** Everything the 2026-12-14
      bullets above record reads the same, with one change: #1284 merged on
      2026-12-16, and hold digest #94 (updated 2026-12-16T16:25:59Z) lists
      two open held pull requests, #1049 and #1121, both conflicting and out
      at Doctor.
    - **Forge re-read (2026-12-20).** Read live between 20:57Z and 21:12Z.
      Two merges since the bullet above touch what this item records.
      [#1297](https://github.com/2AMLogic/sky130-sar-adc/pull/1297) merged
      at 2026-12-19T23:20:17Z (merge commit `efd4b8e0`) at head
      `19b3872f`, and #836 closed as completed at 23:20:18Z; item 11's
      2026-12-20 note records what that close leaves without an open
      tracker. PR #1300 merged at 2026-12-20T01:04:51Z (merge commit
      `913370a7`) at head `b79a884f`, and #1298 closed with it; it moves
      one superseding-record lookup that the characterization report and
      the plots now share, changes no record, and changes
      `docs/plots/manifest.json` only in its generator hash. PRs #1296 and
      #1299 touch `WORK_LOG.md`, `WORK_PLAN.md` and `work_log/` only. No
      decision record and no spec row changed, and `DR-007`'s Status line
      is still `proposed`.
    - **Forge state (2026-12-20, 20:58Z to 21:09Z).** Everything else reads
      as the 2026-12-16 bullet leaves it. #103 is open and `loom:blocked`,
      its park record on #729 still dated 2026-12-14T17:38:37Z; a parallel
      Builder step held it `loom:building` at 20:58Z, and at about 21:08Z
      it carried `loom:blocked` again with that record unchanged and a
      lease release timestamped 21:04:18Z as its latest comment. #729, #734
      and #785 are open and `loom:blocked`; #784 is open with `loom:issue`,
      and its PR #788 is open at `b179ecb5` with `loom:changes-requested`,
      `loom:ci-failure` and `loom:blocked`; #743 is open and
      `loom:blocked`. `layout/requirements.txt` still pins
      `klayout-tools==0.6.0`. Hold digest #94 (updated
      2026-12-20T20:54:01Z) reads "Merge-risk holds: 2 open PR(s) — 0
      conflicting (0 rotting >=3d, 0 clean), 2 out at Doctor, oldest 0d",
      and both of its tables list none. #1036, #1049 and #1121 are open at
      unchanged heads (`51de0d87`, `b49e0d5c`, `e4df91eb`), each
      `CONFLICTING`; #1049 and #1121 carry `loom:changes-requested` beside
      `loom:blocked` and `loom:operator`.
    - **Criterion-4 live re-check (2026-12-20) and why no §4 verdict
      moves.** All thirteen Chipalooza pages were fetched at 21:02Z from
      `https://opencircuitdesign.com/chipalooza/` and match §2.2.8's fetch
      table in status, byte count, SHA-256 prefix and `Last-Modified`
      (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec 2026 02:26:14
      GMT); the eight full digests match too. `sitemap.xml` returns 404,
      and `index.html` and `challenge-4.html` link no `.html` page outside
      the thirteen. `git ls-remote` at 21:02Z: `sky130_ocd_chipalooza`
      `main` `408929052ca2`, that repository's only branch and still the
      head §2.2.6 read as containing only `LICENSE`;
      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`;
      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and
      `tapeout_dec_2026` `ff49afe5477c`. Each is a head that §2.2.6 or
      §2.2.8 records, so the Sky130 harness still publishes no slot
      wrapper, pad map or `config.txt`. §2.2.8 stands, no §4 verdict moves,
      no spec row is relaxed, and acceptance criterion 3 remains unmet on
      #103's three remaining items.
    - **Forge re-read (2026-12-20, 22:39Z to 22:47Z).** One merge since the
      bullets above: PR #1301 merged at 2026-12-20T22:31:05Z (merge commit
      `9567be0e`) at head `0c146ec9`. It changes this document and two
      guard modules under `sim/tests/`, and nothing else: item 11's note on
      the close of #836, item 1's tag read, the two forge bullets and the
      criterion-4 bullet above, and the guards that pin them. No record,
      decision record or spec row changed, and `DR-007`'s Status line is
      still `proposed`. CI run 50688928023 (`CI`, push) on `9567be0e` reads
      `success`. Everything else reads as the 20:58Z to 21:09Z bullet
      leaves it. #103 is open and `loom:blocked`, its park record on #729
      still dated 2026-12-14T17:38:37Z and its latest comment the 21:04:18Z
      lease release; #729, #734 and #785 are open and `loom:blocked`; #784
      is open with `loom:issue`, its PR #788 at `b179ecb5`; #743 is open
      and `loom:blocked`. Hold digest #94 (updated 2026-12-20T22:33:37Z)
      reads the same aggregate that bullet quotes, and both of its tables
      list none. #1036, #1049 and #1121 are open at unchanged heads.
    - **Criterion-4 live re-check (2026-12-20, 22:37Z) and why no §4
      verdict moves.** All thirteen Chipalooza pages match §2.2.8's fetch
      table in status, byte count, SHA-256 prefix and `Last-Modified`, as
      the 21:02Z bullet records, and the eight full digests match too.
      `sitemap.xml` returns 404. `git ls-remote` at 22:40Z gives the four
      heads that bullet names, so the Sky130 harness still publishes no
      slot wrapper, pad map or `config.txt`. §2.2.8 stands, no §4 verdict
      moves, no spec row is relaxed, and acceptance criterion 3 remains
      unmet on #103's three remaining items.
    - **Forge re-read (2026-12-21, 10:27Z to 10:36Z).** PR #1303 merged at
      2026-12-20T23:24:45Z (merge commit `dd0541f5`) and landed the December
      20 observations above. The next two merges touched only tests.
      PR #1304 merged at 2026-12-21T02:39:38Z (merge commit `ba35eed6`) at
      head `360fed0c`, and #1302 closed with it at 02:39:39Z; PR #1306 merged at
      2026-12-21T07:27:31Z (merge commit `5145d7cf`) at head `80eb3afe`, and
      #1305 closed with it at 07:27:32Z. From `dd0541f5` to `5145d7cf` the
      tree changes twelve files, all under `sim/tests/`: ten proposal guard
      modules, `test_proposal_text.py` and `proposal_text.py`, the helper
      they now share. No record, decision record, spec row, `layout/` path
      or `signoff/` path changed. This document cites those guards by path
      and says nothing about their internals, so no text above moves. Each
      guard module present at `dd0541f5` still defines the number of tests
      it defined then, 763 between them, and `test_proposal_text.py` adds 25
      for the helper: run from `sim/tests` at `5145d7cf`,
      `python3 -m unittest discover -p 'test_proposal_*.py'` reads 788 tests
      OK. CI runs 50715798343 (on `ba35eed6`) and 50751378005 (on
      `5145d7cf`) each read `success`: "T1 tier-report staleness gate (klt
      signoff --manifest)" and "Repo checks (headless, no PDK)" `success`,
      and four jobs `skipped`. `DR-007`'s Status line is still `proposed`,
      and `layout/requirements.txt` still pins `klayout-tools==0.6.0`. #103
      is open and `loom:blocked`, its park record on #729 still dated
      2026-12-14T17:38:37Z; a Builder pass at 06:16:26Z re-applied that
      park, and the 06:17:32Z lease release is its latest comment. #729,
      #734, #785 and #743 are open and `loom:blocked`; #784 is open with
      `loom:issue`; PR #788 is open, `CONFLICTING`, at `b179ecb5`; PR #798
      is open, `MERGEABLE`, at `1b67eade` with `loom:pr`, on base
      `feature/issue-784`. #1036, #1049 and #1121 are open at unchanged
      heads (`51de0d87`, `b49e0d5c`, `e4df91eb`), each `CONFLICTING`;
      #1036 returned `UNKNOWN` on a first read and `CONFLICTING` on a
      second. GitHub's edit history for hold digest #94 confirms the
      December 20 forge readings. The revisions at 2026-12-20T20:54:02Z and
      2026-12-20T22:33:37Z each show an empty row in both tables. Their
      body timestamps are 20:54:01Z and 22:33:36Z, respectively. The next
      morning's digest, last updated 2026-12-21T08:54:14Z, carries the
      same aggregate the 20:58Z to 21:09Z bullet quotes and "Released, not
      yet merged: none". Its held-PR table now lists #1049 ("Ratification by
      merge for DR-026") and #1121 ("Ratification by merge for DR-007 and
      DR-028"), each "UNKNOWN, out at Doctor". Only its "Aged bare sequencing
      holds" table lists none.
    - **Criterion-4 live re-check (2026-12-21, 10:26Z to 10:36Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched at
      10:26:58Z from `https://opencircuitdesign.com/chipalooza/` and match
      §2.2.8's fetch table in status, byte count, SHA-256 prefix and
      `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec
      2026 02:26:14 GMT); the eight full digests match too. A second pass
      at 10:35Z, for status, byte count and `Last-Modified`, reads the
      same. `sitemap.xml` returns 404, and `index.html` and
      `challenge-4.html` link no `.html` page outside the thirteen. `git
      ls-remote` at 10:36:08Z gives the four heads the 21:02Z bullet names:
      `sky130_ocd_chipalooza` `main` `408929052ca2`, that repository's only
      branch, with no tags; `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026`
      `2ef5a86964b4`; and `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb`
      and `tapeout_dec_2026` `ff49afe5477c`. So the Sky130 harness still
      publishes no slot wrapper, pad map or `config.txt`. §2.2.8 stands, no
      §4 verdict moves, no spec row is relaxed, and acceptance criterion 3
      remains unmet on #103's three remaining items.
    - **Forge re-read (2026-12-21, 11:38Z to 11:42Z).** Read live between
      11:38Z and 11:42Z. One merge since the bullet above: PR #1307 merged at
      2026-12-21T11:31:20Z (merge commit `ce1ade3f`) at head `dcf10a20`. It
      changes this document and one new guard module under `sim/tests/`, and
      nothing else: the two bullets above and the guard that pins them,
      added by PR #1307. No record, decision
      record or spec row changed, and `DR-007`'s Status line is still
      `proposed`. CI run 50791129662 (`CI`, push) on `ce1ade3f` reads
      `success`; its job list was not read. Hold digest #94 was rewritten
      after the read the bullet above records. Its edit history shows the
      body last updated 2026-12-21T08:54:14Z as that bullet describes it, and
      a later revision edited at 2026-12-21T10:34:00Z whose body reads
      "Last updated: 2026-12-21T10:33:59Z". That body's aggregate reads
      "Merge-risk holds: 2 open PR(s) — 2 conflicting (0 rotting >=3d, 2
      clean), 2 out at Doctor, oldest 28d", where the 2026-12-21T08:54:14Z
      body read "0 conflicting (0 rotting >=3d, 0 clean), 2 out at Doctor,
      oldest 0d". Its table of held pull requests lists #1049 and #1121,
      each "CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor", on
      base "DIRTY (conflicts with base)", where the 2026-12-21T08:54:14Z
      body listed each "UNKNOWN, out at Doctor". The body adds "The conflict
      clocks begin with this pass's live observations of the two PRs out at
      Doctor" and two markers, `champion:conflict-since:PR=1049` and
      `champion:conflict-since:PR=1121`, each at
      `TS=2026-12-21T10:33:59Z`. Only its "Aged bare sequencing holds" table
      lists none. The aggregate's "oldest 28d" and each row's "0d" are
      different figures. Everything else reads as the 10:27Z to 10:36Z
      bullet leaves it. #103 is open and `loom:blocked`, its park record on
      #729 still dated 2026-12-14T17:38:37Z and the 06:17:32Z lease release
      still its latest comment; #729, #734, #785 and #743 are open and
      `loom:blocked`; #784 is open with `loom:issue`; PR #788 is
      `CONFLICTING` at `b179ecb5`; PR #798 is `MERGEABLE` at `1b67eade` with
      `loom:pr`, on base `feature/issue-784`. #1036, #1049 and #1121 are
      open at unchanged heads (`51de0d87`, `b49e0d5c`, `e4df91eb`), each
      `CONFLICTING`; those three and PR #788 each returned `UNKNOWN` on a
      first read and `CONFLICTING` on a second. `layout/requirements.txt`
      still pins `klayout-tools==0.6.0`. No issue or pull request was opened
      after 10:36Z other than PR #1307.
    - **Criterion-4 live re-check (2026-12-21, 11:39Z to 11:40Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched at
      11:39:41Z from `https://opencircuitdesign.com/chipalooza/` and match
      §2.2.8's fetch table in status, byte count, SHA-256 prefix and
      `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`, Wed, 16 Dec
      2026 02:26:14 GMT); the eight full digests match too. `sitemap.xml`
      returns 404, and `index.html` and `challenge-4.html` link no `.html`
      page outside the thirteen. `git ls-remote` at 11:40:21Z gives
      `sky130_ocd_chipalooza` `main` `408929052ca2`, that repository's only
      branch, with no tags; `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026`
      `2ef5a86964b4`; and `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb`
      and `tapeout_dec_2026` `ff49afe5477c`. So the Sky130 harness still
      publishes no slot wrapper, pad map or `config.txt`. §2.2.8 stands, no
      §4 verdict moves, no spec row is relaxed, and acceptance criterion 3
      remains unmet on #103's three remaining items.
    - **Forge re-read (2026-12-21, 12:28Z to 12:32Z).** Read live between
      12:28Z and 12:32Z. One merge since the 11:38Z to 11:42Z forge bullet:
      PR #1308 merged at 2026-12-21T12:25:37Z (merge commit `6478d2a2`) at
      head `00e0b023`. It changes this document and one new guard module
      under `sim/tests/`, and nothing else: the two bullets above and the
      guard that pins them, added by PR #1308.
      No record, decision record or spec row changed, and `DR-007`'s Status
      line is still `proposed`. CI run 50800210552 (`CI`, push) on `6478d2a2`
      reads `success`; its job list was not read, because the jobs endpoint
      returned HTTP 401 twice while `gh run list` at 12:31:08Z and the
      `klayout-tools` release and tag reads at 12:31Z succeeded. Hold digest
      #94 was rewritten at 2026-12-21T12:13:29Z, before that merge and after
      the read the 11:38Z to 11:42Z forge bullet records. Its edit history
      shows the body last updated 2026-12-21T10:33:59Z as the 11:38Z to
      11:42Z forge bullet describes it, and the later body reads "Last
      updated: 2026-12-21T12:13:29Z". Comparing the two revisions line by
      line, three lines differ and the later body adds a final newline.
      The aggregate moves from "oldest 28d" to "oldest 29d" and otherwise
      reads the same: the later body reads "Merge-risk holds: 2 open PR(s) —
      2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor, oldest 29d",
      where the 2026-12-21T10:33:59Z body read "Merge-risk holds: 2 open
      PR(s) — 2 conflicting (0 rotting >=3d, 2 clean), 2 out at Doctor,
      oldest 28d". The sentence "The conflict clocks begin with this pass's
      live observations of the two PRs out at Doctor. Both carry operator
      holds." is replaced by "Both PRs remain conflicting and carry operator
      ratification holds. The conflict clocks retain the first observed
      timestamps." The third differing line is the "Last updated" stamp. Its
      table of held pull requests still lists #1049 and #1121, each
      "CONFLICTING since 2026-12-21T10:33:59Z, 0d, out at Doctor", on base
      "DIRTY (conflicts with base)", and both `champion:conflict-since`
      markers still read `TS=2026-12-21T10:33:59Z`. Only its "Aged bare
      sequencing holds" table lists none. The aggregate's "oldest 29d" and
      each row's "0d" are different figures. The edit history's
      2026-12-21T08:54:14Z revision reads the aggregate and the two rows the
      10:27Z and 11:38Z forge bullets attribute to it. Everything else reads
      as the 11:38Z to 11:42Z forge bullet leaves it. #103 is open and
      `loom:blocked`, its park record on #729 still dated
      2026-12-14T17:38:37Z and the 06:17:32Z lease release still its latest
      comment; #729, #734, #785 and #743 are open and `loom:blocked`; #784 is
      open with `loom:issue`; PR #788 is `CONFLICTING` at `b179ecb5`; PR #798
      is `MERGEABLE` at `1b67eade` with `loom:pr`, on base
      `feature/issue-784`. #1036, #1049 and #1121 are open at unchanged heads
      (`51de0d87`, `b49e0d5c`, `e4df91eb`), each `CONFLICTING`; those three
      and PR #788 each returned `UNKNOWN` on a first read and `CONFLICTING`
      on a second. `layout/requirements.txt` still pins
      `klayout-tools==0.6.0`. No issue or pull request was opened after
      11:42Z other than PR #1308.
    - **Criterion-4 live re-check (2026-12-21, 12:31Z to 12:32Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched from
      `https://opencircuitdesign.com/chipalooza/` between 12:31:19Z and
      12:31:26Z and match §2.2.8's fetch table in status, byte count, SHA-256
      prefix and `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`,
      Wed, 16 Dec 2026 02:26:14 GMT); the eight full digests match too.
      `sitemap.xml` returns 404, and `index.html` and `challenge-4.html` link
      no `.html` page outside the thirteen. `git ls-remote` at 12:32:13Z
      gives `sky130_ocd_chipalooza` `main` `408929052ca2`, that repository's
      only branch, with no tags; `sg13cmos5l_ocd_chipalooza`
      `tapeout_nov_2026` `2ef5a86964b4`; and `gf180mcu_ocd_chipalooza` `main`
      `521f53d8e8cb` and `tapeout_dec_2026` `ff49afe5477c`. So the Sky130
      harness still publishes no slot wrapper, pad map or `config.txt`.
      §2.2.8 stands, no §4 verdict moves, no spec row is relaxed, and
      acceptance criterion 3 remains unmet on #103's three remaining items.
    - **Forge re-read (2026-12-21, 13:25Z to 13:29Z).** Read live between
      13:25:59Z and 13:29:47Z. One merge since the 12:28Z to 12:32Z forge
      bullet: PR #1309 merged at 2026-12-21T13:22:38Z (merge commit
      `225d75d7`) at head `f7eeebbc`. It changes this document and one new
      guard module under `sim/tests/`, and nothing else: the two bullets
      above and the guard that pins them,
      added by PR #1309. No record, decision
      record or spec row changed, and `DR-007`'s Status line is still
      `proposed`. CI run 50810179546 (`CI`, push) on `225d75d7` reads
      `success`; its job list was not read, because the jobs endpoint
      returned HTTP 401 twice while `gh run list` at 13:26:00Z succeeded.
      Hold digest #94 was not rewritten between the read the 12:28Z to 12:32Z
      forge bullet records and this one. Its edit history ends at the body
      last updated 2026-12-21T12:13:29Z, the revision that bullet describes,
      and no later revision; the revision before it is the
      2026-12-21T10:34:00Z edit the 11:38Z to 11:42Z forge bullet names. The
      body reads "Last updated: 2026-12-21T12:13:29Z"; its aggregate reads
      "Merge-risk holds: 2 open PR(s) — 2 conflicting (0 rotting >=3d, 2
      clean), 2 out at Doctor, oldest 29d"; and its table of held pull
      requests still lists #1049 and #1121, each "CONFLICTING since
      2026-12-21T10:33:59Z, 0d, out at Doctor", on base "DIRTY (conflicts
      with base)", and both `champion:conflict-since` markers still read
      `TS=2026-12-21T10:33:59Z`. Only its "Aged bare sequencing holds" table
      lists none. So that bullet is confirmed rather than corrected.
      Everything else reads as it leaves it. #103 is open and `loom:blocked`,
      its park record on #729 still dated 2026-12-14T17:38:37Z and the
      06:17:32Z lease release still its latest comment; #729, #734, #785 and
      #743 are open and `loom:blocked`; #784 is open with `loom:issue`; PR
      #788 is `CONFLICTING` at `b179ecb5`; PR #798 is `MERGEABLE` at
      `1b67eade` with `loom:pr`, on base `feature/issue-784`. #1036, #1049
      and #1121 are open at unchanged heads (`51de0d87`, `b49e0d5c`,
      `e4df91eb`), each `CONFLICTING`; those three and PR #788 each returned
      `UNKNOWN` on a first read and `CONFLICTING` on a second.
      `layout/requirements.txt` still pins `klayout-tools==0.6.0`. No issue
      or pull request was opened after 12:32Z other than PR #1309.
    - **Criterion-4 live re-check (2026-12-21, 13:27Z to 13:29Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched from
      `https://opencircuitdesign.com/chipalooza/` between 13:27:25Z and
      13:27:26Z and match §2.2.8's fetch table in status, byte count, SHA-256
      prefix and `Last-Modified` (`rules-4.html` 13 701 bytes, `92e04951`,
      Wed, 16 Dec 2026 02:26:14 GMT); the eight full digests match too. A
      second pass between 13:29:40Z and 13:29:41Z, for status, byte count,
      SHA-256 prefix and `Last-Modified`, reads the same. `sitemap.xml`
      returns 404, and `index.html` and `challenge-4.html` link no `.html`
      page outside the thirteen. `git ls-remote` at 13:27:41Z gives
      `sky130_ocd_chipalooza` `main` `408929052ca2`, that repository's only
      branch, with no tags; `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026`
      `2ef5a86964b4`; and `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and
      `tapeout_dec_2026` `ff49afe5477c`. So the Sky130 harness still
      publishes no slot wrapper, pad map or `config.txt`. §2.2.8 stands, no
      §4 verdict moves, no spec row is relaxed, and acceptance criterion 3
      remains unmet on #103's three remaining items.
    - **Forge re-read (2027-01-01, 05:54Z to 06:08Z): PR #1049 merged, #1051
      closed, and the Sky130 harness published.** Read live between 05:54Z
      and 06:08Z. `origin/main` is `6b933a7b`. Seventy-three pull requests
      merged after the 13:25Z to 13:29Z reading above, PR #1310
      (`8648de3d`, 2026-12-21T14:12:24Z) first and PR #1402 last;
      twenty-three of them change this document. CI run 53033267914 (`CI`,
      push) on `6b933a7b` reads `success`; its job list was not read. Hold
      digest #94 was not read this pass.
      - **PR #1049 merged at 2026-12-29T23:27:42Z** (merge commit `94dc6cc8`,
        head `ebe56e93`, by `app/loom-fleet-dispatch`), "Record CDAC stimulus
        and transfer checks and declare three spec coverage gaps", on base
        `main`. Its body references #1021 and it closes no issue: #1021 is
        open, `loom:curated` and `loom:operator`. Items 20, 21 and 23 and
        this item's earlier readings describe this pull request as unmerged,
        each as of the date it names; item 18, revised in that pull request,
        already describes its content on `main`. Of the three open pull
        requests carrying absent paths the 2026-12-13 reading named, two
        remain: #1036 and #1121.
      - **#1051 closed at 2026-12-30T02:31:49Z** as not planned, the
        Champion's comment of 02:31:47Z finding the reported defect absent
        from `main`. Checked on this tree: `sim/spec-coverage.json`'s
        `_comment` block completes its `unbenched` entry with "ratifying a
        row mechanically forces a bench." and its `ratified-gap` entry ends
        "or tracking issue (#N) that owns closing the gap."; the line #1051
        reported at the tail of the second entry is not there. Item 20's
        one follow-up parked on #1049 is therefore closed.
      - **PR #1121 moved.** Head `e4df91eb` to `fd3ccf8b`, committed
        2026-12-29T22:39:58Z, "fix(cdac): check each ngspice log's analysis
        TEMP before grading a draw"; `CONFLICTING` on base `main`, labeled
        `loom:changes-requested`, `loom:merge-conflict`, `loom:blocked` and
        `loom:operator`, updated 2026-12-30T14:43:39Z. Items 19 and 21
        record it at earlier heads.
      - **Everything else reads as the 13:25Z to 13:29Z reading leaves it.**
        #103 is open and `loom:blocked`, its park record on #729 still dated
        2026-12-14T17:38:37Z and a builder note of 2027-01-01T05:51:00Z its
        latest comment; #729, #734, #785 and #743 are open and
        `loom:blocked`; #784 is open with `loom:issue`; PR #788 is
        `CONFLICTING` at `b179ecb5`; PR #798 is `MERGEABLE` at `1b67eade`
        with `loom:pr`, on base `feature/issue-784`; PR #1036 is
        `CONFLICTING` at `51de0d87` with `loom:blocked`.
        `layout/requirements.txt` still pins `klayout-tools==0.6.0`. PR
        #1049's merge and PR #1121's head are the only moves in that chain.
    - **Criterion-4 live re-check (2027-01-01, 05:59Z to 06:00Z) and why no
      §4 verdict moves.** All thirteen Chipalooza pages were fetched from
      `https://opencircuitdesign.com/chipalooza/` between 05:59:33Z and
      05:59:34Z and match §2.2.8's fetch table in status, byte count,
      SHA-256 prefix and `Last-Modified` (`rules-4.html` 13 701 bytes,
      `92e04951`, Wed, 16 Dec 2026 02:26:14 GMT); the eight full digests
      match too. `sitemap.xml` returns 404, and `index.html` and
      `challenge-4.html` link no `.html` page outside the thirteen.
      `git ls-remote` at 05:59:49Z gives `sky130_ocd_chipalooza` `main`
      `a6eeddf5f875`, still its only branch, with no tags, where every
      reading since §2.2.6 gave `408929052ca2`;
      `sg13cmos5l_ocd_chipalooza` `tapeout_nov_2026` `2ef5a86964b4`, with
      three further branches, `main` among them at `3c5a52620646`; and
      `gf180mcu_ocd_chipalooza` `main` `521f53d8e8cb` and `tapeout_dec_2026`
      `ff49afe5477c`, with one further branch. Those two harnesses' named
      branches are unchanged and none of their files was re-read. The
      Sky130 harness now publishes its slot wrapper, `config.txt` and
      padframe views, so every reading above that ends "still publishes no
      slot wrapper, pad map or `config.txt`" is superseded: §2.2.9 reads
      it. The page figures §2.2.8 records stand, no §4 verdict moves, no
      spec row is relaxed, and acceptance criterion 3 remains unmet on
      #103's remaining item.


None of the above is treated as blocking the *existence* of this document —
per this issue's acceptance criteria, the document itself, honestly stating
current status against every spec row, is the deliverable this pass
produces. The brief's full sign-off bar (item 1 above, chiefly) is not met
and is not claimed to be met.

---

## 8. Licensing and EDA flow

- **License**: this repository — schematics, layout, testbenches, decision
  records, and every evidence record cited above — is licensed
  [Apache-2.0](../../LICENSE), Copyright 2026 2AM Logic. It satisfies the
  common structure's requirement for a standard open license with
  modifiable sources public.
- **Flow**: fully open-source. Schematic capture and netlisting via
  [xschem](https://xschem.sourceforge.io/); simulation via
  [ngspice](https://ngspice.sourceforge.io/); layout, DRC, LVS, and
  extraction via [KLayout](https://www.klayout.de/) driven by
  [klayout-tools](https://github.com/2AMLogic/klayout-tools/) (`klt`); the
  sky130A PDK fetched and pinned via
  [ciel](https://github.com/fossi-foundation/ciel)
  (`docs/environment-setup.md`, `sim/pdk.json`).

  **Installer correction (2026-12-03, issue #121).** When this proposal was
  written (PR #140, 2026-09-05), `sim/pdk.json` used `volare enable` to
  install the `c6d73a3…` revision of `open_pdks`. On 2026-10-15, commit
  `7e426b55` switched the command to `ciel enable` for revision `f6eeac7…`
  and updated `docs/environment-setup.md` to describe installation with ciel.
  Both references then named ciel while this bullet still directed readers
  to volare. `sim/tests/test_proposal_pdk_installer.py` now checks this
  instruction against the installer in `sim/pdk.json`.
- **How far that pin actually reaches, counted rather than claimed**: a
  brief's deliverable is evidence a third party can re-run, so this section
  used to assert that "every simulation record cites its exact pinned
  toolchain versions (`sim/toolchain.json`), and every layout record cites
  the `klt` version and PDK commit it ran against." The second half of that
  sentence was **not true when it was written**, and the census below — added
  2026-09-25 and graded in both directions by check 26 of the
  [citation gate](check_proposal_citations.py), whose rationale is in
  [`docs/citation-gate.md`](../citation-gate.md) — is what replaces it:

  > **152** of the **158** records under `sim/*/records/` name both an `ngspice`
  > version and a 40-hex `open_pdks` commit, while of the **123** records under
  > `layout/*/reports/` and `layout/*/erc-reports/` **122** name a `klt`
  > version and **85** name the `open_pdks` commit

  **Update (2026-12-30, issue #811, `supply-impedance-sensitivity`):**
  `sim/supply-impedance-sensitivity/records/20261230-005543-01f4ef36.md` and
  `sim/supply-impedance-sensitivity/records/20261230-010710-01f4ef36.md` each
  name the executing worker's `ngspice-47` and 40-hex `open_pdks` `f6eeac7`
  commit, bringing the pinned count from 150 to **152** and the total from
  156 to **158**. No flow newly pins the commit and no earlier record was
  rewritten.

  **Update (2026-12-29, issue #811, `full-conversion-transient`):**
  `sim/full-conversion-transient/records/20261229-134758-65a22c49.md` and
  `sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md` each name
  the executing worker's `ngspice-47` and 40-hex `open_pdks` `f6eeac7` commit,
  so both count as pinned: 143 → **145** and 148 → **150**. No flow newly pins
  the commit and no earlier record was rewritten.

  **Update (2026-12-29, PR #1049):** All five CDAC transfer records added
  by this PR count toward the pinned total. Each names an `ngspice` version
  and a 40-hex `open_pdks` commit.

  **Update (2026-12-28, issue #811, `enob-estimate`):**
  `sim/enob-estimate/records/20261228-222245-36de747f.md` runs no simulation. Its
  Environment block names the `ngspice-47` and 40-hex `open_pdks` `f6eeac7` pair
  that the executing workers of both its inputs reported, labelled as theirs, so
  the gate counts it as pinned: 142 → **143** and 147 → **148**. No flow newly
  pins the commit and no earlier record was rewritten.

  **Update (2026-12-28, issue #811, `cdac-array-transfer` Monte Carlo):**
  `sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md` and
  `sim/cdac-array-transfer/records/20261228-204819-976fcee7.md` (the two mismatch
  campaigns replayed as `klt sim` batch jobs) each name the executing worker's
  `ngspice-47` and 40-hex `open_pdks` `f6eeac7` commit, so both count as pinned:
  140 → **142** and 145 → **147**. No flow newly pins the commit and no earlier
  record was rewritten.

  **Update (2026-12-28, issue #811, `cdac-array-transfer`):**
  `sim/cdac-array-transfer/records/20261228-161817-c98d27e1.md` (the
  pre-ratification five-code transfer spot-check, replayed from its August
  record's own frozen DUT fragment as one `klt sim` batch job) and
  `sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md` (the DR-019
  structural-and-functional transfer grid, replayed the same way as one `klt sim`
  batch job) each name
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair their executing workers
  reported, with the workers' ngspice binary sha256 recorded (one digest across
  both jobs); the totals move from 138 of 143 to **140** of **145**, restated
  from `--stats`. The flow's own earlier records already pinned both, so no flow
  newly pins the commit and no earlier record was rewritten.

  **Update (2026-12-28, issue #811):**
  `sim/comparator-decision/records/20261228-055105-91919ee9.md` (the comparator
  input-referred noise corner campaign replayed from its September record's
  own decks as one `klt sim` batch job) names `ngspice-47` and the 40-hex
  `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair its
  executing worker reported, with the worker's ngspice binary sha256 recorded;
  the totals move from 134 of 139 to **135** of **140**, restated from
  `--stats`. The flow's own earlier records already pinned both, so no flow
  newly pins the commit and no earlier record was rewritten.

  **Update (2026-12-28, issue #811, `sampling-acquisition-settling`):**
  `sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md` (the
  sampling front end's acquisition-window settling grid replayed from its
  September record's own nine decks as one `klt sim` batch job) names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair its executing worker
  reported, with the worker's ngspice binary sha256 recorded; the totals move
  from 135 of 140 to **136** of **141**, restated from `--stats`. The flow's
  own earlier record already pinned both, so no flow newly pins the commit and
  no earlier record was rewritten.

  **Update (2026-12-28, issue #811, `sampling-cdac-handoff`):**
  `sim/sampling-cdac-handoff/records/20261228-090332-48830138.md` (mechanism (d) at the
  assembled front-end + CDAC top-plate load, replayed from its October record's
  own eleven decks as three `klt sim` batch jobs) names `ngspice-47` and the
  40-hex `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair
  its three executing workers reported, with the workers' ngspice binary sha256
  recorded (one digest); the totals move from 136 of 141 to **137** of **142**,
  restated from `--stats`. The flow's own earlier records already pinned both,
  so no flow newly pins the commit and no earlier record was rewritten.

  **Update (2026-12-28, issue #811, `sampling-cdac-handoff` end-of-SAMPLE
  check):**
  `sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md` (issue #95's own pre-#236
  end-of-SAMPLE check, replayed from the ten decks its archived writer
  rebuilds on its archived DUT snapshot as ten single-unit `klt sim` batch
  jobs) names `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair its ten executing
  workers reported, with the workers' ngspice binary sha256 recorded (one
  digest); the totals move from 137 of 142 to **138** of **143**, restated
  from `--stats`. The flow's own earlier records already pinned both, so no
  flow newly pins the commit and no earlier record was rewritten.

  **Update (2026-12-28, issue #1361):**
  `sim/cdac-bit-trial-settling/records/20261228-042707-988d7651.md` (a
  single-corner diagnostic that names the factor behind a batch replay's
  `ff`-corner settling-time delta) names `ngspice-47`, `ngspice-46` and
  `ngspice-42` and the 40-hex `open_pdks` commits
  `c6d73a35f524070e85faff4a6a9eef49553ebc2b` and
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` for its probe legs, as its
  committed logs and `klt sim` worker reports state them; the totals move from
  133 of 138 to **134** of **139**, restated from `--stats`.

  **Update (2026-12-28, issue #811):**
  `sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md` names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` reported by all six batch workers
  for the settling replay. That record moved the totals from 132 of 137 to
  **133** of **138** before the single-corner diagnostic.

  **Update (2026-12-27, issue #811):**
  `sim/top-plate-cpar/records/20261227-190923-ace0b254.md` (the top-plate
  `C_par` campaign replayed from its November record's own archived decks and
  requests, byte for byte, on the batch fleet) names `ngspice-47` and the
  40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the pair all six executing
  workers reported, with one worker ngspice binary sha256 across the six jobs;
  the totals move from 131 of 136 to **132** of **137**, restated from
  `--stats`. The flow's own earlier record already pinned both, so no flow
  newly pins the commit and no earlier record was rewritten.

  **Update (2026-12-26, issue #757):**
  `sim/full-conversion-transient/records/20261226-163824-9b7df16.md` (the
  nine-corner DC reference campaign re-minted on the current pin, and the
  first record to carry the issue #757 gain and offset section) names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, moving the totals from 129 of
  134 to **130** of **135**, restated from `--stats`. No flow newly pins the
  commit and no earlier record was rewritten.

  **Update (2026-12-25, issue #1323):** the ERC record
  `layout/sar-adc-top/erc-reports/20261225-094321-217c6f19/record.md` names `klt`
  0.8.0 and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, moving the totals from 122 to
  **123** records, 121 to **122** naming a `klt` version and 84 to **85** naming
  the commit, restated from `--stats`. No flow newly pins the commit and no
  earlier record was rewritten.

  **Update (2026-12-04, issue #1213):** `sim/comparator-decision/records/20261204-100428-0cb59e70.md`
  (the side-by-side single-ended vs balanced `±0.5 V` AC noise-drive comparison)
  names both `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (as reported by both executing
  batch workers, matching the submitting host), moving the totals from 125 of
  130 to **126** of **131**. No flow newly pins the commit and no earlier record
  was rewritten.

  **Update (2026-12-06, issue #834):** `sim/supply-impedance-sensitivity/records/20261204-090452-2b960af0.md`
  (the nominal simultaneous clock-to-rail margin run on the package bench)
  names `ngspice-47` and a 40-hex `open_pdks` commit, moving the totals from
  126 of 131 to **127** of **132**, restated from `--stats`. No earlier record
  was rewritten.

  **Update (2026-12-19, issue #836):**
  `sim/shared-bus-reference-drive/records/20261219-213927-64744b17.md` (the
  shared-analog-bus `VREFP`/`VREFN` reference-drive campaign) names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, as reported by its 35 executing
  batch workers, moving the totals from 127 of 132 to **128** of **133**,
  restated from `--stats`. No flow newly pins the commit and no earlier record
  was rewritten.

  **Update (2026-12-03, issue #1162):** five `layout/` flows were re-run
  (comparator, sampling-frontend-wells, sampling-frontend, halflsb-offset and
  sar-adc-top), each minting one record that names both a `klt` version
  (`0.6.0`) and the 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`): the totals move 117 → **122**
  records, 116 → **121** naming a `klt` version and 79 → **84** naming the
  commit, restated from `--stats`. No flow newly pins the commit and no earlier
  record was rewritten.

  **Update (2026-11-21, issue #1023):** the behavioral sequencer campaign's
  row-evidence record —
  `sim/sar-sequencer-behavioral/records/20261121-073156-75b91e85.md`, that
  flow's first `klt sim`-executed record — names both an `ngspice` version
  (`ngspice-47`) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), the pair the *executing* batch
  worker reported, stated beside the submitting host's own. It counts as
  pinned: the totals move 122 → **123** records and 117 → **118** pinned,
  which was the figure the census above stated at that date — a branch-local
  figure; the census above has since moved past it. The flow's own earlier
  records already pinned both, so no flow newly pins the commit. No earlier
  record was rewritten.

  **Update (2026-11-23, issue #1023):** the append-only correction
  `sim/sar-sequencer-behavioral/records/20261123-004316-7795dae0.md` names the
  same `ngspice-47` and the same 40-hex `open_pdks` commit, so it also counts
  as pinned. Merged with `main`'s own 121 of 126, the totals are restated from
  `--stats` as **123** of **128**: this issue contributes the two records of
  its flow (the 2026-11-21 run and this correction). No flow newly pins the
  commit and no earlier record was rewritten.

  **Update (2026-11-23, issue #1014, merge with `main`):** this branch's
  `sim/comparator-decision/records/20261121-010219-75b91e8.md` names an
  `ngspice` version and a 40-hex `open_pdks` commit, so it also counts as
  pinned. Added to `main`'s own **124** of **129**, the totals are restated
  from `--stats` as **125** of **130**. No flow newly pins the commit and no
  earlier record was rewritten.

  **Update (2026-11-26, issue #1021 merged with `main`)** — The CDAC record
  `sim/cdac-array-transfer/records/20261122-103440-000e61e7.md` reports
  the applied reference at each corner. It records the batch worker's `ngspice-47`
  and its `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`,
  bringing the pinned count from 125 of 130 to **126** of **131**. The three
  corrections cite the same batch environment, bringing the total to **129**
  of **134**.

  **Update (2026-11-15, merge of issue #912's PR #938):** merging origin/main
  into this branch brings in
  `sim/cdac-array-transfer/records/20261115-014818-7adcfe77.md` — the
  freshness-pinnable DNL/INL yield envelope re-mint — which names both an
  `ngspice` version (`ngspice-47`) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), so it counts as pinned: the
  totals move 121 → **122** records and 116 → **117** pinned, which was the
  figure the census above stated at that date. That flow's own count of records naming
  no commit is unchanged — six of its ten, all minted before 2026-10-02 — so
  no flow newly pins the commit. No earlier record was rewritten.

  **Update (2026-11-21, issue #1014):** the item-5 analog manifest work mints
  one record of the existing `sim/comparator-decision/` campaign —
  `sim/comparator-decision/records/20261121-010219-75b91e8.md`, the
  machine-graded `klt sim` noise envelope beside the 2026-08-27 campaign
  record — naming both an `ngspice` version (`ngspice-47`, the executing
  batch worker's) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the current `sim/pdk.json`
  pin), so it counts as pinned: the totals moved 122 → **123** records and
  117 → **118** pinned on this branch as it then stood; the 2026-11-23 merge
  note above restates the census at its current **125** of **130** from
  `--stats`. No flow's count of records naming no commit changed, so no flow
  newly pins the commit. No earlier record was rewritten.

  **Update (2026-11-15, issue #913):** the converging-range input sweep
  mints one record of the existing `sim/full-conversion-transient/` campaign —
  `sim/full-conversion-transient/records/20261115-084232-ad7393c6.md`, its
  first new record since the DR-023 re-mint — naming both an `ngspice` version
  (`ngspice-47`) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), the pair the *executing* batch
  workers reported, stated beside the submitting host's own. It counts as
  pinned: the totals move 120 → **121** records and, because this flow's
  newest records already pinned the commit, 115 → **116** pinned — the figure
  the census block stated at that commit, since the `#912` entry above has
  since moved it to **117** of the **122**. No flow's count of records naming no
  commit changed, so no flow newly pins the commit. No earlier record was
  rewritten.

  **Update (2026-11-13, issue #881):** porting `sim/vcm-drive-budget/`'s
  `--corners` paths from a local `ngspice` loop to a `klt sim` request mints
  **four** superseding full-PVT-grid records — `20261113-180119-8a49c8e1`,
  `20261113-174234-8a49c8e1`, `20261113-175231-8a49c8e1` and
  `20261113-175840-8a49c8e1`, one per (`--sweep`, `--window`). Each names both
  an `ngspice` version (`ngspice-47`) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), so all four count as pinned:
  the totals move 116 → **120** records and 111 → **115** pinned, which was the
  figure the census above stated at that date. No flow's count of records naming no
  commit changed, so no flow newly pins the commit. The version and the commit
  are the ones the *executing* batch worker reported, which each record states
  beside the submitting host's own. The four records they supersede stay on
  disk unedited — `sim/` is append-only, so the re-run is a new record-id
  pointing back through **Supersedes**, not a rewrite. No earlier record was
  rewritten.

  **Update (2026-11-13, issue #841):** this pass mints **two** records of a
  new campaign — `sim/reference-drive-budget/records/20261113-105927-56f0a0c.md`
  and the superseding `sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`,
  the one the table above cites. Each names both an `ngspice` version
  (`ngspice-47`) and a 40-hex `open_pdks` commit
  (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), so both count as pinned: the
  totals move 113 → **115** records and 108 → **110** pinned, and issue #847's
  single `sim/input-drive-budget/records/20261113-110421-e03343e.md` — minted
  the same day, naming the same `ngspice-47` and the same 40-hex
  `open_pdks` commit, and likewise pinned — carries them to **116** records
  and **111** pinned, which was the figure the census stated at that date. Both the
  version and the commit they name are the ones the *executing* batch workers
  reported, which each record says in the line above them and which all eleven
  of its shards agreed on; the submitting host happened to resolve the same
  pair this time, which the records also state rather than leaving implied.
  The superseded record stays on disk unedited — `sim/` is append-only, so
  the correction is a new record-id pointing back through **Supersedes**, not
  a rewrite. No earlier record was rewritten.

  **Update (2026-11-01, issue #754):** the new `sim/top-plate-cpar/records/20261101-183325-60421e38.md` is the first record of a new campaign and names both an `ngspice` version (`ngspice-46`) and a 40-hex `open_pdks` commit (`c6d73a35f524070e85faff4a6a9eef49553ebc2b`), so it counts as pinned; so does `sim/cdac-array-transfer/records/20261101-181403-60421e3.md` (issue #756, merged to `main` the same day, whose census text had not yet been restated). Together they move the totals 98 → **100** records and 94 → **96** pinned: both flows pin the commit. Its Environment block also records that the submitting host resolved a different `open_pdks` commit and `ngspice-42`, which the record flags as an uncontrolled difference. No earlier record was rewritten.

  **Update (2026-10-21, issue #708):** the sign-off flows were re-run under `open_pdks` `f6eeac7`, minting 12 new `layout/*/reports/` and `layout/*/erc-reports/` records (94 → **106**); all 12 name a `klt` version (93 → **105**) and the `open_pdks` commit (56 → **68**). The per-flow counts of records naming no commit are the ones `--stats` prints (issue #407). No earlier record was rewritten.

  **Update (2026-10-27, issue #733):** the via1-pad-widening re-run minted 4 more `layout/*/reports/` records (`layout/comparator/`, `layout/halflsb-offset/`, `layout/sampling-frontend/`, `layout/sar-adc-top/`; 106 → **110**); all 4 name a `klt` version (105 → **109**) and the `open_pdks` commit (68 → **72**). No earlier record was rewritten.

  **Update (2026-10-27, issue #738):** the met2-pad-widening re-run minted 2 more `layout/*/reports/` records (`layout/cdac-array/` and `layout/sar-adc-top/`; 110 → **112**); both name a `klt` version (109 → **111**) and the `open_pdks` commit (72 → **74**). No flow's count of records naming no commit changed, so no flow newly pins the commit. No earlier record was rewritten.

  **Update (2026-11-05, issue #783):** the via1-pad-widening re-run of `layout/sampling-frontend-wells/` minted 2 more `layout/*/reports/` records (`20261105-191430-bf27ff9d` and `20261105-191510-bf27ff9d`; 112 → **114**); both name a `klt` version (111 → **113**) and the `open_pdks` commit (74 → **76**). No flow's count of records naming no commit changed, so no flow newly pins the commit. No earlier record was rewritten.

  **Update (2026-11-06, issue #564):** the new `sim/cdac-array-transfer/records/20261106-180843-15ea2ea.md` records the `klt sim` pilot (status `error`, NOT RUN: runner/client version mismatch) and names both an `ngspice` version (`ngspice-46`) and a 40-hex `open_pdks` commit (`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, as reported by the batch receipt), so it counts as pinned. It moves the totals 100 → **101** records and 96 → **97** pinned; because the record is a NOT RUN record, the pin describes the worker environment, not a completed measurement. No earlier record was rewritten.

  **Update (2026-11-06, issue #811):** the new `sim/cdac-array-transfer/records/20261106-190301-7bdf8c4.md` records the `klt sim` batch-route probe under a 0.9.0 client. It names `ngspice-46`. The run report carried no PDK stamp, so the record falls short of the 40-hex `open_pdks` pinning criterion. It moves the totals 101 → **102** records and leaves the pinned count at **97**; no flow newly pins the commit. No earlier record was rewritten.

  **Update (2026-11-06, issue #810):** nine new records re-run the single-corner local slice under `open_pdks` `f6eeac7` as superseding records (comparator-decision `kickback`, coherent-sine, sar-sequencer-behavioral, sampling-frontend, four supply-impedance runs, and the solver audit); each names an `ngspice` version and a 40-hex `open_pdks` commit, so each counts as pinned. They move the totals 102 → **111** records and 97 → **106** pinned. No earlier record was rewritten.

  **Update (2026-11-06, issue #814):** two new replay-control records (`sim/sampling-frontend/records/20261106-223403-31f2f3f.md` and `sim/supply-impedance-sensitivity/records/20261106-224934-31f2f3f.md`) each name `ngspice-46` and the 40-hex `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, so each counts as pinned. They move the totals 111 → **113** records and 106 → **108** pinned. Both flows already pinned the commit in their newest records, so no flow newly pins it and no flow's count of records naming no commit changed. No earlier record was rewritten.

  **The two `sim/` records short of the first column are not ngspice runs
  (2026-10-17, issue #678).** `sim/digital-functional/records/20261017-193811-9522693.md`
  (icarus/cocotb functional simulation) and
  `sim/digital-sta/records/20261017-194050-9522693.md` (OpenSTA via `klt sta`)
  name no `ngspice` version, so the census counts neither as pinned. The STA
  record does name an `open_pdks` commit, and says it differs from
  `sim/pdk.json`'s pin; the functional record names no PDK revision beyond the
  Verilog models it extracts. On that date all 94 records naming an `ngspice`
  version also named the commit.

  **Current shortfall breakdown (reconciled 2026-12-13, guarded by
  `sim/tests/test_proposal_census_prose.py`).** Currently **6** of the **158**
  `sim/` records fall short of the first column: **5** non-ngspice
  records (`sim/digital-functional/records/20261017-193811-9522693.md`,
  `sim/digital-functional/records/20261029-185640-5bb0e1e-sdf.md`,
  `sim/digital-sta/records/20261017-194050-9522693.md`,
  `sim/digital-sta/records/20261029-185629-5bb0e1e-sdf.md`, and
  `sim/cdac-array-transfer/records/20261230-015624-d36e885a.md`) plus **1** ngspice
  record without a 40-hex commit (`sim/cdac-array-transfer/records/20261106-190301-7bdf8c4.md`).
  **152** of **153** ngspice records are pinned. On the `layout/` side,
  **1** of **123** records names no `klt` version
  (`layout/comparator/reports/20260906-144802-eace0b6/record.md`,
  a comparator PEX timing-probe record) and **38** of 123 name no 40-hex
  `open_pdks` commit across **7** flows. Restated 2026-12-19 (issue #836): one
  more `sim/` record, pinned, so 132 → **133** records and 127 → **128**
  pinned; the shortfall is unchanged at 5. Restated 2026-12-26 (issue #811):
  one more `sim/` record, pinned (`sim/sar-sequencer-behavioral/records/
  20261226-100508-a6cd11f5.md`), so 133 → **134** records and 128 → **129**
  pinned; the shortfall is unchanged at 5. Restated again 2026-12-26 (issue
  #757): one more `sim/` record, pinned
  (`sim/full-conversion-transient/records/20261226-163824-9b7df16.md`), so
  134 → **135** records and 129 → **130** pinned; the shortfall is unchanged
  at 5. Restated again 2026-12-27 (issue #811): one more `sim/` record,
  pinned (`sim/sequencer-logic-delay/records/20261227-160801-b37a77b5.md`,
  which names `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as its executing batch worker
  reported them), so 135 → **136** records and 130 → **131** pinned; the
  shortfall is unchanged at 5. Restated once more 2026-12-27 (issue #811):
  one more `sim/` record, pinned
  (`sim/top-plate-cpar/records/20261227-190923-ace0b254.md`, which names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as its six executing batch
  workers reported them), so 136 → **137** records and 131 → **132** pinned;
  the shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): one more `sim/` record, pinned
  (`sim/cdac-bit-trial-settling/records/20261228-034633-3bb89eb7.md`, which names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as its six executing batch
  workers reported them), so 137 → **138** records and 132 → **133** pinned;
  the shortfall is unchanged at 5.
  Restated the same day (issue #1361): the pinned single-corner diagnostic
  `sim/cdac-bit-trial-settling/records/20261228-042707-988d7651.md` brings
  138 → **139** records and 133 → **134** pinned. The shortfall stays at 5.
  Restated again 2026-12-28 (issue #811): one
  more `sim/` record, pinned
  (`sim/comparator-decision/records/20261228-055105-91919ee9.md`, which names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as its executing batch worker
  reported them), so 139 → **140** records and 134 → **135** pinned; the
  shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): one
  more `sim/` record, pinned
  (`sim/sampling-acquisition-settling/records/20261228-075355-1e55e9e9.md`, which names
  `ngspice-47` and the 40-hex `open_pdks` commit
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as its executing batch worker
  reported them), so 140 → **141** records and 135 → **136** pinned; the
  shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): one more `sim/` record, pinned
  (`sim/sampling-cdac-handoff/records/20261228-090332-48830138.md`, which names `ngspice-47` and
  the 40-hex `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as
  its three executing batch workers reported them), so 141 → **142** records
  and 136 → **137** pinned; the shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): one more `sim/` record, pinned
  (`sim/sampling-cdac-handoff/records/20261228-103906-0aa9bf69.md`, which names `ngspice-47` and
  the 40-hex `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as
  its ten executing batch workers reported them), so 142 → **143** records
  and 137 → **138** pinned; the shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): two more `sim/` records, both pinned
  (`sim/cdac-array-transfer/records/20261228-161817-c98d27e1.md` and
  `sim/cdac-array-transfer/records/20261228-162006-c98d27e1.md`, which name `ngspice-47` and the
  40-hex `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` as their
  executing batch workers reported them), so 143 → **145** records and
  138 → **140** pinned; the shortfall is unchanged at 5.
  Restated again 2026-12-28 (issue #811): the two Monte Carlo batch replays
  (`sim/cdac-array-transfer/records/20261228-204505-5db9aaa5.md` and
  `sim/cdac-array-transfer/records/20261228-204819-976fcee7.md`), both pinned,
  bring 145 → **147** records and 140 → **142** pinned; the shortfall is
  unchanged at 5.
  Restated again 2026-12-29 (issue #811): the two full-conversion batch replays
  (`sim/full-conversion-transient/records/20261229-134758-65a22c49.md` and
  `sim/full-conversion-transient/records/20261229-144715-9dadbdb0.md`), both
  pinned, bring 148 → **150** records and 143 → **145** pinned; the shortfall is
  unchanged at 5. Restated 2026-12-30 (issue #1021):
  `sim/cdac-array-transfer/records/20261230-015624-d36e885a.md` is a derivation and structural check that
  runs no simulation, so it names no `ngspice` or `open_pdks` pin: 155 →
  **156** records, shortfall 5 → **6**, pinned count unchanged. Its campaign is
  an ngspice one, so the record is declared in `non_spice_records` of
  `sim/spec-coverage.json`, which keeps it out of the ngspice population.
  Restated again 2026-12-30 (issue #811): the two supply-impedance batch replays
  (`sim/supply-impedance-sensitivity/records/20261230-005543-01f4ef36.md` and
  `sim/supply-impedance-sensitivity/records/20261230-010710-01f4ef36.md`), both
  pinned, bring 156 → **158** records and 150 → **152** pinned; the shortfall is
  unchanged at 6.

  **Both columns moved together at the 2026-10-01 re-composition (issue
  #501)**, which is what #420's fix looks like from here: that pass minted one
  `layout/sar-adc-top/reports/` record and one `layout/sar-adc-top/erc-reports/`
  record (79 → **81** records, 44 → **46** naming the commit), and **both** name
  `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b` because the flow
  renderer and `bin/run-erc.sh` each resolve it before writing — so neither
  widened the gap the way a pre-#420 record would have.

  Issue #103's three 2026-10-03 `layout/sar-adc-top/reports/` records
  (`20261003-000530-629f2e6`, `20261003-000742-5b86886`,
  `20261003-000826-5b86886`) moved the count again: 81 → **84** records and
  80 → **83** naming a `klt` version, with the `open_pdks`-commit count still
  at **46**. They were minted on that issue's branch. The branch forked before
  #420, so its renderer still printed only the PDK variant. They are kept
  append-only as written and are not re-rendered.

  The fourth 2026-10-03 record, `20261003-041400-571f036` (#103's PR #534,
  minted on a branch based on post-#420 `main` at `571f036`), moved all three columns
  together: 84 → **85** records, 83 → **84** naming a `klt` version and
  46 → **47** naming the commit. It names
  `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b`, so the
  `layout/sar-adc-top/reports/` gap holds at 17 records that name no commit,
  now 17 of 22.

  PR #651's 2026-10-12 P&R-pipeline refactor (issue #647) minted one
  pre-refactor baseline and one post-refactor verification record per flow
  for `layout/sar-sequencer/`, `layout/seln-inverters/` and
  `layout/top-glue/`: 85 → **91** records, 84 → **90** naming a `klt`
  version, 47 → **53** naming the commit. All six name
  `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b`, so no flow's
  no-commit gap widened.

  The `sim/` half is uniform because `sim/run_corners.py --check-env`
  resolves and enforces the pin before any corner runs (`sim/toolchain.json`,
  `sim/pdk.json`), and a drift is fatal there by default. The `layout/` half
  was not, for two measured reasons. The first was **renderer divergence**:
  four of the eight `layout/` flows' record renderers resolved the commit
  (`klt pdk find`) and four printed only the variant *name*, which is not a
  pin — `layout/sar-adc-top/` and `layout/cdac-array/` among them. That half
  was tracked as issue #407 and **closed by PR #420 on 2026-09-25**, which
  added `resolve_pdk_commit()` to `layout/bin/_record_common.py` and applied
  it to the four flow renderers and to the ERC driver
  (`layout/sar-adc-top/bin/run-erc.sh`). The counted statement of where that
  leaves the tree, graded in both directions by check 30 of the
  [citation gate](check_proposal_citations.py):

  > of the **10** record-minting entry points under `layout/`, **10** resolve
  > the `open_pdks` commit before writing a record and **0** do not:
  > **none** — every entry point resolves it.

  (Restated from 11 to 10 by issue #782, which removed the retired
  `layout/seln-inverters/` flow's `bin/render-record.py`; no entry point
  changed how it resolves the commit.)

  When added (PR #402), `layout/top-glue/`'s `bin/render-record.py` became the
  tenth entry point; it resolves the commit by calling the same shared
  `_record_common.render_pnr_drc_lvs_record` helper #420 fixed, so it pins
  without a change of its own. Its two committed records
  (`20260925-043546-0259924`, `20260925-045851-0259924`) were minted before
  #420 landed and name only the PDK variant. That is why the layout record
  count rose by two while the `open_pdks`-commit count stayed at 38.

  When added (issue #495), `layout/halflsb-offset/`'s `bin/render-record.py`
  became the eleventh entry point (before issue #782 removed
  `layout/seln-inverters/`'s renderer to return the total to 10); it resolves
  the commit by calling `_record_common_strict`'s `resolve_pdk_info_strict` —
  the strict-discipline counterpart #474 extracted — so it too pins without a
  change of its own. Unlike top-glue's, its first committed record was minted
  after that helper existed and *does* name the commit, which is why that
  landing moved the record census in both columns (73 → 74 records, 38 → 39
  naming the commit) rather than only the first.

  The second reason is unchanged and is not #407's to close: **`klt`'s own
  provenance stamps no PDK at all** for the invocations these flows use —
  `provenance.pdk` is `null` in the `--deck sky130`-invoked
  `drc.json`/`lvs.json`/`extract.json`, and
  `{"source": "built-in", "version": null}` in the ERC report — a property
  of how these flows invoke `klt` rather than of any one record, re-confirmed
  against this tree's own artefacts when #420 landed. So the pin a record
  minted from here on carries is one the *renderer* resolved independently,
  not one the tool stamped; the DRC and LVS verdicts Section 4's layout rows
  rest on still record *which rule deck* ran (`deck.content_hash`, itself
  gated by `layout/bin/check_drc_evidence.py`) on their own.

  **The two censuses above are deliberately not the same number, and moved at
  different times.** Records are append-only and are not re-minted
  (`CLAUDE.md`), so #420 could not and did not change any record already in
  the tree: when first written on 2026-09-25, the 34-of-67 record census sat
  beside a 9-of-9 renderer census, and each flow's share of pre-#420 records
  retires only as that flow next re-runs. Reconciled against the live tree
  (guarded by `sim/tests/test_proposal_census_prose.py`), the live **85 of
  123** figure (**38** pre-#420 / pre-rebase historical records still naming
  none) sits beside a renderer census reading **10 of 10** — which is precisely
  why both are stated. Neither moves a Section 4 verdict, and no verdict above
  is graded as though any of this were otherwise.

  **That retirement-by-re-run is visible in the numbers above, and is the
  whole of why they moved this pass.** Issue #465's via-array change re-ran
  `layout/sar-adc-top/bin/run-flow.sh` and `bin/run-erc.sh`, minting two new
  records — and both name the commit, taking the layout census from 36 of 69
  to **38 of 71** (and `klt`-version from 68 of 69 to 70 of 71) with no
  renderer change of any kind. The `sim/` half moved 67 → **68** for the same
  mechanical reason, that campaign's own new `--decap-esr` record. So neither
  half's move is a claim about tooling; each is one more re-run's worth of the
  history the paragraph above says can only retire this way.

  **Two new flows have since moved the same numbers a third way** — not by
  re-running an existing flow but by adding one. PR #402's
  `layout/top-glue/` took the record census 71 → 73 while leaving the
  commit-naming count at 38 (both its records predate #420's helper), and issue
  #495's `layout/halflsb-offset/` took it 73 → **74** and the commit-naming
  count 38 → **39** (its one record postdates that helper and names the
  commit). The renderer census moved 9 → 10 → **11 of 11** across the same two
  landings, with no renderer change in either: both new flows pin by calling a
  shared helper that already did. That is the leading indicator behaving as
  intended — a new entry point inherits the pin instead of having to be
  remembered.
