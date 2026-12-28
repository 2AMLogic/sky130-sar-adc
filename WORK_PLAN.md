# Work Plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-27T22:08:21Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1334**: docs: propose the legacy MiM basis for the DR-003 matching floor *(held: champion ratification hold)*
- **#1347**: spec: record DR-033, Corners as a condition on every graded row (#1022) *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report)

## Important

`loom:important`; taken before unlabelled work.

- **#103**: T1 item 2 (layout): top-level SAR ADC layout assembly *(held)*
- **#729**: Triage klt 0.8.0 DRC violations on top-level streams (blocks layout pin bump) *(held)*
- **#734**: Bump layout/requirements.txt to klt 0.8.0 and re-run layout flows *(held)*
- **#743**: T1 item 3 (DRC): repoint manifest items 3/4/11 from the superseded 2026-10-01 stream to reports/LATEST and regrade *(held)*
- **#771**: Re-mint digital item 5/7 evidence on the regenerated sar_sequencer netlist *(held)*
- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route)
- **#785**: layout: re-run sar-adc-top on fully regenerated children and triage DRC met1.space.1 + LVS mismatch *(held)*
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split)
- **#1021**: T1 item 5 (analog): grade V_REF, LSB and sampling cap as full ratified claims, not just top-plate voltages

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route) — open PR #788 (held)
- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report) — open PR #798 (approved)
- **#1021**: T1 item 5 (analog): grade V_REF, LSB and sampling cap as full ratified claims, not just top-plate voltages — open PR #1049 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#680**: layout/sar-sequencer: sar_sequencer.v is stale against design/sar_sequencer.sch (since #263); regenerate and re-run flows
- **#773**: Restate 53 stale proposal citations after the sar_sequencer regeneration (PR #772)
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split)
- **#1016**: CDAC linearity: design iteration toward INL/DNL <= +-1 LSB at 0.99 yield (the redesign path DR-007 left as future work)
- **#1022**: T1 item 5: Corners (methodology row) has no machine-gradable evidence path - operator ruling needed
- **#1118**: CDAC MC deck: bit weights omit the card's mult parameter; re-derive DR-027 sizing (from PR #1036 EE review)
- **#1330**: spec: decide the dimension/model basis that grades DR-003's MiM matching floor (sigma_u <= 1.4746 %)
- **#1345**: Share the raw corner log copier between the sequencer klt campaigns
- **#1348**: Read functional SDF corners from the saved STA requests
- **#1350**: Pin the digital-partition campaign to the netlist it reads at startup

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#798**: sim: re-mint digital-partition campaign for met2 re-routed sar_sequencer
- **#1334**: docs: propose the legacy MiM basis for the DR-003 matching floor — closes #1330 *(held: champion ratification hold)*
- **#1347**: spec: record DR-033, Corners as a condition on every graded row (#1022) — closes #1022 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#103**: T1 item 2 (layout): top-level SAR ADC layout assembly *(curated)* *(held)*
- **#121**: [Epic #542] 4B — Chipalooza Challenge #4 (Sky130) brief document + sign-off *(curated)* *(held)*
- **#680**: layout/sar-sequencer: sar_sequencer.v is stale against design/sar_sequencer.sch (since #263); regenerate and re-run flows *(curated)*
- **#734**: Bump layout/requirements.txt to klt 0.8.0 and re-run layout flows *(curated)* *(held)*
- **#773**: Restate 53 stale proposal citations after the sar_sequencer regeneration (PR #772) *(curated)*
- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route) *(curated)*
- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report) *(curated)*
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split) *(curated)*
- **#1016**: CDAC linearity: design iteration toward INL/DNL <= +-1 LSB at 0.99 yield (the redesign path DR-007 left as future work) *(curated)*
- **#1021**: T1 item 5 (analog): grade V_REF, LSB and sampling cap as full ratified claims, not just top-plate voltages *(curated)*
- **#1022**: T1 item 5: Corners (methodology row) has no machine-gradable evidence path - operator ruling needed *(curated)*
- **#1118**: CDAC MC deck: bit weights omit the card's mult parameter; re-derive DR-027 sizing (from PR #1036 EE review) *(curated)*
- **#1330**: spec: decide the dimension/model basis that grades DR-003's MiM matching floor (sigma_u <= 1.4746 %) *(curated)*

## Proposed (Architect / Hermit)

- **#903**: refactor(chipalooza): check_proposal_citations.py is now 6617 lines / 37 checks — take #321's deferred split and registry *(hermit)* *(held)*
- **#924**: Remove dead duplicate import os / SETTLE assignment in the two SDF testbenches (needs an evidence re-mint) *(hermit)* *(held)*
- **#928**: Collapse the four digital-functional cocotb benches to two: the SDF variants are 296 duplicated lines of the zero-delay originals *(hermit)* *(held)*
- **#929**: Execute the #820 follow-up: klt 0.9.2 ships `klt evidence claims`, but the swap is vacuous on this repo's records *(hermit)* *(held)*

## Epics

- **#23**: Gap to T1 (bronze): tracker for the six failing items of the 2026-08-15 checklist re-read

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 1 |
| Important | 9 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 10 |
| Held, no other bucket | 12 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 3 |
| Curated | 13 |
| Architect / Hermit proposals | 4 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
