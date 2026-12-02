# Work Plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T22:26:46Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#842**: docs(spec): state PDK-sourced absolute limits in DR-026 and report them in the proposal *(held: champion ratification hold)*
- **#1049**: Record CDAC stimulus and transfer checks and declare three spec coverage gaps *(held: EE ratification review request-changes on head 2d4061d; DR-026 (proposed, spec gate) needs operator ruling; earlier disclosure flag unresolved)*
- **#1121**: fix(cdac): weight MC deck bits with mult= (Step 0 shows the INL/DNL shortfall is a deck artifact); propose DR-028 *(held: champion ratification hold)*
- **#1126**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report)

## Important

`loom:important`; taken before unlabelled work.

- **#103**: T1 item 2 (layout): top-level SAR ADC layout assembly *(held)*
- **#121**: [Epic #542] 4B — Chipalooza Challenge #4 (Sky130) brief document + sign-off
- **#729**: Triage klt 0.8.0 DRC violations on top-level streams (blocks layout pin bump) *(held)*
- **#734**: Bump layout/requirements.txt to klt 0.8.0 and re-run layout flows *(held)*
- **#743**: T1 item 3 (DRC): repoint manifest items 3/4/11 from the superseded 2026-10-01 stream to reports/LATEST and regrade *(held)*
- **#771**: Re-mint digital item 5/7 evidence on the regenerated sar_sequencer netlist *(held)*
- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route)
- **#785**: layout: re-run sar-adc-top on fully regenerated children and triage DRC met1.space.1 + LVS mismatch *(held)*
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split)
- **#1014**: T1 item 5 (analog): cite spec_row-tagged klt sim envelopes for the ratified analog rows as a 5.analog manifest entry *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1154**: Share anchor-network matching and corners environment block in supply_impedance_campaigns

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#121**: [Epic #542] 4B — Chipalooza Challenge #4 (Sky130) brief document + sign-off — open PR #1156 (in review)
- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route) — open PR #788 (held)
- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report) — open PR #798 (approved)
- **#1021**: T1 item 5 (analog): grade V_REF, LSB and sampling cap as full ratified claims, not just top-plate voltages — open PR #1049 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#680**: layout/sar-sequencer: sar_sequencer.v is stale against design/sar_sequencer.sch (since #263); regenerate and re-run flows
- **#773**: Restate 53 stale proposal citations after the sar_sequencer regeneration (PR #772)
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split)
- **#834**: spec: no absolute maximum ratings exist — Challenge #4's proposal-content list requires "absolute limits"
- **#1016**: CDAC linearity: design iteration toward INL/DNL <= +-1 LSB at 0.99 yield (the redesign path DR-007 left as future work)
- **#1118**: CDAC MC deck: bit weights omit the card's mult parameter; re-derive DR-027 sizing (from PR #1036 EE review)
- **#1135**: Share the record-writing footer for the two VCM corner sweeps
- **#1141**: Share the comparator kickback peak and recovery table renderers
- **#1143**: Reuse the acquisition waveform builder for the DR-027 handoff deck
- **#1144**: Consolidate the append-only policy in the simulation guide and document manifest protection
- **#1150**: Share the fleet job count calculation for reference-drive and input sweeps

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1140**: refactor: share the VCM corner record footer
- **#1155**: refactor: share acquisition waveform points across handoff decks
- **#1156**: docs: report comparator noise across both nine-corner runs

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#798**: sim: re-mint digital-partition campaign for met2 re-routed sar_sequencer
- **#842**: docs(spec): state PDK-sourced absolute limits in DR-026 and report them in the proposal — closes #834 *(held: champion ratification hold)*
- **#1049**: Record CDAC stimulus and transfer checks and declare three spec coverage gaps *(held: EE ratification review request-changes on head 2d4061d; DR-026 (proposed, spec gate) needs operator ruling; earlier disclosure flag unresolved)*
- **#1121**: fix(cdac): weight MC deck bits with mult= (Step 0 shows the INL/DNL shortfall is a deck artifact); propose DR-028 *(held: champion ratification hold)*
- **#1126**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*
- **#1147**: docs: consolidate append-only evidence rules in the simulation guide — closes #1144
- **#1149**: refactor: render both comparator kickback records with shared tables — closes #1141
- **#1153**: refactor(sim): share serial-budget shard sizing across sweeps — closes #1150

## Proposed

Issues carrying `loom:curated`.

- **#103**: T1 item 2 (layout): top-level SAR ADC layout assembly *(curated)* *(held)*
- **#121**: [Epic #542] 4B — Chipalooza Challenge #4 (Sky130) brief document + sign-off *(curated)*
- **#428**: Operator hand-off: create the 'main: required status checks' ruleset that arms the base-freshness guard (from #422 / PR #425) *(curated)* *(held)*
- **#680**: layout/sar-sequencer: sar_sequencer.v is stale against design/sar_sequencer.sch (since #263); regenerate and re-run flows *(curated)*
- **#734**: Bump layout/requirements.txt to klt 0.8.0 and re-run layout flows *(curated)* *(held)*
- **#757**: sim: per-corner gain extraction and corrected-code reporting across all 9 corners *(curated)* *(held)*
- **#773**: Restate 53 stale proposal citations after the sar_sequencer regeneration (PR #772) *(curated)*
- **#784**: layout: move sar-sequencer and seln-inverters PnR io.layer_v off li1 (rejected by klt place-and-route) *(curated)*
- **#790**: Re-mint sim/digital-partition campaign after sar-sequencer re-route (PR #788 check:report) *(curated)*
- **#811**: Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split) *(curated)*
- **#834**: spec: no absolute maximum ratings exist — Challenge #4's proposal-content list requires "absolute limits" *(curated)*
- **#1014**: T1 item 5 (analog): cite spec_row-tagged klt sim envelopes for the ratified analog rows as a 5.analog manifest entry *(curated)* *(held)*
- **#1016**: CDAC linearity: design iteration toward INL/DNL <= +-1 LSB at 0.99 yield (the redesign path DR-007 left as future work) *(curated)*
- **#1021**: T1 item 5 (analog): grade V_REF, LSB and sampling cap as full ratified claims, not just top-plate voltages *(curated)*
- **#1118**: CDAC MC deck: bit weights omit the card's mult parameter; re-derive DR-027 sizing (from PR #1036 EE review) *(curated)*

## Proposed (Architect / Hermit)

- **#121**: [Epic #542] 4B — Chipalooza Challenge #4 (Sky130) brief document + sign-off *(architect)*
- **#903**: refactor(chipalooza): check_proposal_citations.py is now 6617 lines / 37 checks — take #321's deferred split and registry *(hermit)* *(held)*
- **#924**: Remove dead duplicate import os / SETTLE assignment in the two SDF testbenches (needs an evidence re-mint) *(hermit)* *(held)*
- **#928**: Collapse the four digital-functional cocotb benches to two: the SDF variants are 296 duplicated lines of the zero-delay originals *(hermit)* *(held)*
- **#929**: Execute the #820 follow-up: klt 0.9.2 ships `klt evidence claims`, but the swap is vacuous on this repo's records *(hermit)* *(held)*
- **#1083**: Remove the obsolete latch diagnosis from regen-corners reports *(hermit)* *(held)*
- **#1142**: Remove the fixed floorplan verdict from comparator PEX offset reports *(hermit)* *(held)*

## Epics

- **#23**: Gap to T1 (bronze): tracker for the six failing items of the 2026-08-15 checklist re-read *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 4 |
| Very important | 1 |
| Important | 10 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 11 |
| Held, no other bucket | 16 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 8 |
| Curated | 15 |
| Architect / Hermit proposals | 7 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
