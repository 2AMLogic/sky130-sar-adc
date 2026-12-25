# DR-030: CDAC MiM model of record — simulate the pinned combined card at its capacitor corners, size against the legacy card

- **Status**: proposed — ratification is the operator's approval of the PR that
  carries this record, per the canary spec/DR ratification-via-PR standing
  policy. It changes no target value. It fixes the model and corners against
  which the Sampling-cap row is verified, and the card the DNL sizing budget
  is evaluated on.
- **Date**: 2026-12-08
- **Decided by**: Builder agent, issue #1262
- **Supersedes**: none. DR-019's plate decision (`1.9000 µm`) stands; this
  record identifies the model DR-019's figures were computed from and what
  the pinned simulator uses instead.
- **Superseded by**: (none while this record stands)
- **Related**: #1262 (this decision);
  [the supporting memo](../cdac-mim-model-memo.md) and
  `spec/dr-030-support/calc.py` (every figure below, reproduced from the
  pinned PDK files and checked in ngspice-47);
  [DR-019](DR-019-cdac-unit-cap-grid-legal-plate-resize.md);
  [DR-003](DR-003-numeric-spec-derivation.md) Item 3 (the DNL budget and the
  `A_C = 2.8 %·µm` this record keeps as the sizing bound);
  [DR-022](DR-022-cdac-gain-error-specified-not-sized.md);
  DR-028 (PR #1121, not on `main` when this was written — it measured the
  combined card's weighting convention and named this reconciliation as the
  prerequisite for any plate-sizing decision); #1021 (grades the Sampling-cap
  row); PR #1036 / DR-027 (plate resize — the operator's); #1201 (converter
  targets — the operator's); `sim/pdk.json` (the pin and the library path);
  `sim/cdac-bit-trial-settling/records/20261121-092027-7bf45b81.md` and
  `sim/top-plate-cpar/records/20261101-183325-60421e38.md` (committed
  measurements of the combined card at `8.405 fF` and at the capacitor
  corners).

## Context

Three figures describe the ratified `1.9000 µm` square
`sky130_fd_pr__cap_mim_m3_1` plate, and no document on `main` said how they
relate (DR-028, on PR #1121, records part of this).
DR-019 computed `8.6640 fF` and `1.4737 %` unit mismatch by hand from the
legacy `libs.ref` card's coefficients at the drawn side. The same card with
its own `m3_dw = −0.025 µm` term gives `8.45625 fF` and `1.4933 %`. The card
the pinned library actually loads — `continuous/models_capacitors.spice` —
gives `8.4050 fF` and `0.2293 %` at `tt_mm`. The memo reproduces all six
figures from the files at open_pdks `f6eeac7` and confirms each in ngspice.

**Verified** (memo §2–§5): the two cards are different models. They agree on
capacitance to `0.61 %` at this size; the hand model is `2.4–3.0 %` above both
because it omits the card's edge term. They disagree on mismatch by `5.96×`
(`2.8 %·µm` against `0.47 %·µm`), and no geometry term explains that. Their
capacitor corners differ too: the combined card moves only with its capacitor
section (`−19.1 %` / `+22.1 %` around nominal); the legacy card's corners move
its two density coefficients and its plate tolerance together (`−28.5 %` /
`+31.4 %`). Every committed deck that instantiates the MiM capacitor loaded
the combined card, because `sim/pdk.json` and `sim/harness/klt_sim.py` pin
that library and no tracked deck or request names another. The committed
records cited above measured `8.405 fF` at `f6eeac7`, and `6.803 / 10.260 fF`
at the cap-low and cap-high sections (that record executed on the superseded
pin `c6d73a3`). The legacy card is loadable only from the legacy entry point
`libs.tech/ngspice/sky130.lib.spice`, which this repo does not pin, and has
never been simulated here.

**Not verified:** which mismatch constant reflects the physical plate. The
pinned tree carries both and nothing in it or in this repo's evidence chooses
between them.

## Decision

1. **Model of record for simulation.** Every simulation that verifies the
   Sampling-cap row, or anything else that depends on the MiM unit capacitor,
   uses `sky130_fd_pr__cap_mim_m3_1` as the pinned library defines it:
   `.lib $PDK_ROOT/sky130A/libs.tech/combined/sky130.lib.spice <section>`,
   with no deck-side override of the card and no use of the legacy entry
   point. A record that needs the legacy card says so in its own text.
2. **Capacitor corners.** `C_u` is stated at the three capacitor sections of
   that library — `tt` (nominal, `8.4050 fF`), `hl` or `ll` (cap low,
   `6.8032 fF`), `lh` or `hh` (cap high, `10.2603 fF`) — and mismatch at their
   `_mm` twins (`0.2293 %`, `0.2404 %`, `0.2191 %`). The MOS corner set
   `tt/ss/ff/sf/fs` does not move the card, and the default
   `sim/pdk.json` `process_corners` grid sits entirely on the nominal
   capacitor section, so a campaign that verifies the row requests `hl` and
   `lh` explicitly. `sim/top-plate-cpar` already did this with `klt sim`
   process tokens.
3. **Sizing bound.** The differential DNL sizing budget (DR-003 Item 3:
   `σ(DNL) = √511·σ_u`, 3σ convention) is evaluated on the legacy card —
   `2.8 %·µm` with its own `m3_dw` and r+c corners — until independent
   evidence resolves the `5.96×` gap. The combined card's `0.47 %·µm` is what
   simulations measure; it is not evidence for a smaller plate. Under the
   bound, the ratified plate's effective side is `0.99×` the `1 LSB` floor at
   the typical corner (`3σ` DNL `1.0127 LSB`) and `0.95×` at
   `res_high__cap_low` (`1.0491 LSB`); under the model of record it is
   `6.43×` above that floor (`0.1555 LSB` at `tt_mm`). The two numbers answer
   different questions and neither may be read as the other.

This record does not resize the plate, choose the converter targets, dispose
of DR-027, or edit `spec/target-spec.md`.

## Alternatives considered

- **Load the legacy `libs.ref` card so simulation matches DR-019's sizing
  basis.** Rejected: the pinned library never loads it; every committed record
  that touches the MiM capacitor would become incomparable with every new one;
  and the PDK's own `libs.tech/combined/README` states the combined models
  replace the originals. The cost of not choosing it is that sizing and
  simulation use different cards, which this record makes explicit instead of
  implicit.
- **Keep DR-019's drawn-side hand model as the model of record.** Rejected: no
  card implements it, and it is `2.4–3.0 %` above both PDK cards because it
  omits the edge term. Its arithmetic remains conservative, so nothing it
  sized is unsafe — but it cannot be verified against a simulator.
- **Size on the combined card's `0.47 %·µm`.** Rejected for sizing: it would
  make the ratified plate `6.43×` oversized in side and invite shrinking it on
  a constant the same PDK contradicts. The cost of not choosing it is area
  and settling time the plate may not need.
- **Verify at `tt_mm` only, as every earlier record did.** Rejected: the card
  moves `−19.1 %` / `+22.1 %` across its capacitor sections and its largest
  mismatch is at cap low, not at nominal.
- **Blend the two constants.** Rejected: no physical basis for any
  intermediate value.

## Spec lines affected

No target value changes.

- **Sampling cap (CDAC unit × array)** — RATIFIED. Verification basis is
  Decision 1–2. The headline `C_u ≈ 8.66 fF` is DR-019's hand figure; the
  model of record predicts `8.4050 fF` for the same plate at the nominal
  capacitor section (`2.99 %` lower) and `6.8032–10.2603 fF` across its
  sections. The plate (`1.9000 µm`) and the array (`512`/side) are unchanged.
  On ratification the row's note reads: *verified on the pinned combined card
  at its three capacitor sections per DR-030; the `8.66 fF` figure is the
  drawn-side hand value.* Restating the figure itself is Open item 2.
- **Corners** — RATIFIED. Unchanged. The row names "sky130 process corners";
  the MiM capacitor sections are outside it (Open item 3).
- **INL / DNL** — DRAFT. Unchanged. The row's disposition is #1201's.
- **Gain error, systematic** (DR-022) — unchanged (Open item 4).

## Consequences

- Every existing Monte Carlo record ran on the combined card (`σ_u = 0.2293 %`
  for a unit plate at `tt_mm`), not on the `1.4737 %` DR-019 sized against. Any
  comparison of those records with the DR-003/DR-019 analytic budget must say
  so. By the card's own `σ_u`, the mismatch-driven `3σ` DNL of this plate is
  `0.1486–0.1630 LSB` across the capacitor sections.
- Every mismatch figure now has two values — what the shipped card does and
  what the sizing bound requires — until foundry evidence exists. Each record
  names which it reports.
- Once the legacy card's own edge term is applied, the plate's unit mismatch
  is `1.3–4.9 %` above the former `≤ ±1 LSB` row's ceiling (`1.4746 %`);
  DR-019's "at the floor" was true at the drawn side only. This is recorded,
  not relaxed: the row now carries DR-007's candidate `≤ ±2.0 LSB`, which the
  plate meets with at least `1.9×` margin under the bound.
- Verifying the row at the capacitor sections needs a manifest that requests
  `hl` and `lh`; `sim/pdk.json` keeps them out of `process_corners` until a
  manifest does.
- The combined card is a single capacitor with no series resistance; settling,
  drive and kickback records carry no plate resistance from the card. Any
  such resistance must come from the switches or from extraction.
- Sizing on the more pessimistic card forgoes any area saving the combined
  card would allow, for as long as the gap is unresolved.

## Open items

- **Which constant reflects silicon.** Needs foundry or measured-data
  evidence this repo cannot produce. Until then Decision 3 stands. Owner: the
  operator.
- **Restating the Sampling-cap row's headline figure** to the model of
  record's `8.4050 fF` with its section range. DR-028 (PR #1121) carries a
  row-note update that records the same `3.0 %` figure. Owner: the operator,
  with #1021.
- **Adding the MiM capacitor sections to the Corners row.** A spec change
  this record does not make. Owner: the operator.
- **DR-022's `1.42 LSB` allocation** under the legacy card's own edge term:
  `1.4336 LSB` at the typical corner, `1.4851 LSB` at `res_high__cap_low`.
  Owner: the operator.
- **Mismatch on the full deck at `hl_mm` and `lh_mm`.** The memo's check is
  512 isolated unit plates per section, one seed. Owner: #1021's campaign.
- **Plate size** (PR #1036 / DR-027) **and the converter targets** (#1201):
  the operator's, untouched here.
