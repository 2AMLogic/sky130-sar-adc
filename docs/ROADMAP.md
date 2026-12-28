# Roadmap

A 10-bit charge-redistribution SAR ADC on the open sky130 PDK, designed forward
from `spec/target-spec.md` with xschem, ngspice and klayout-tools (`klt`), as
the sky130 port of gf180-sar-adc ([`README.md`](../README.md)). The work drives
toward every row of the eleven-item T1 (bronze) evidence checklist graded `met`
on both partitions in [`signoff/t1-report.json`](../signoff/t1-report.json),
with no spec row and no DRC/LVS criterion relaxed to get there
([`docs/t1-gap.md`](t1-gap.md), tracker #23). Two results gate most of the
remaining rows: a conversion that is correct across the full input range, and
a top-level LVS match.

Status as of 2026-12-21, `main` @ `8648de3d`. This file orders the work. It is
not evidence: the verdict of record is `signoff/t1-report.json`, explained in
[`signoff/README.md`](../signoff/README.md), and counts below are copied from it.

## Where it stands

- **T1 (bronze) evidence checklist: 13 of 22 rows met, tier `null`.** The block
  is graded as `mixed-signal`, so each of the eleven items has an analog and a
  digital row. Met: items 2, 3, 8, 9, 10 on both partitions, item 1 analog,
  items 5 and 7 digital (both narrow; see `signoff/README.md`).
- **Unmet rows and their reasons:**
  - Item 1 digital (`check_failed`): `layout/sar-sequencer/netlist/sar_sequencer.v`
    is behind `design/sar_sequencer.sch` (#680, PR #772).
  - Item 4 both (`check_failed`): top-level LVS reports `mismatch` against the
    full-block reference. The grading method is now ratified
    ([DR-031](../spec/decision-records/DR-031-top-level-lvs-ground-join-hint.md):
    `klt lvs` with a disclosed `GND`=`VGND` join hint against the unmodified
    reference); the signoff run that uses it has not been made (#103).
  - Item 5 analog (`partial_coverage`): one of the twelve declared analog rows
    is covered, comparator input-referred noise, 9 of 9 corners
    (`signoff/README.md`, "Item 5, analog").
  - Item 6 analog (`check_failed`): the two cited `klt yield` envelopes (ENOB,
    INL/DNL) both report `status: "fail"`, and both rows' targets are DRAFT.
    Item 6 digital (`no_evidence`) cites nothing.
  - Item 7 analog (`no_evidence`): no `klt pex` of the composed top level.
    Sub-block `klt pex` records exist (#1017) and are deliberately not cited.
  - Item 11 both (`check_failed`): supply continuity passes, but item 4's LVS
    is tested first, and 28 `erc.missing_tie` findings come next.
- **Spec: partly ratified.** Supply flavour (DR-001) and resolution, `V_REF`,
  LSB, unit cap, comparator noise budget and corner set (DR-003) are RATIFIED.
  Sample rate, ENOB, INL/DNL, kickback, gain error and power are DRAFT.
  DR-022 is accepted as a DRAFT row and DR-031 is accepted. On December 9
  the operator ratified DR-026's (absolute-maximum ratings) PDK-sourced bounds
  with their disclosures.
  The voltage bounds describe SPICE model validity. Foundry absolute-maximum
  ratings remain unspecified. PR #842 merged on December 11 with the
  `proposed` header still in the file. DR-022 and those DR-026 bounds are
  the exceptions among the proposed DR-004 through DR-030 records on `main`.
  The CDAC row tolerance options remain proposed. [DR-034](../spec/decision-records/DR-034-cdac-row-tolerance-decisions.md)
  [DR-026 ruling](https://github.com/2AMLogic/sky130-sar-adc/pull/842#issuecomment-7569175579)
- **Conversion: overall FAIL.** The newest full-conversion **corner-campaign**
  record (`sim/full-conversion-transient/records/LATEST`, pointing at
  `20261226-163824-9b7df16.md`) resolves 3 of 5 inputs within ±1 LSB at each
  of the nine ratified corners; the two near-full-scale inputs do not
  converge. An informational boundary sweep
  (`sim/full-conversion-transient/records/20261115-084232-ad7393c6.md`,
  issue #913 — baseline corner `tt_27c_1.80v` only, DC inputs, ideal sources,
  no noise; grades no spec row and supersedes nothing) locates where
  conversion stops being correct: inputs converge up to `+0.30·V_REF` /
  `-0.35·V_REF` and first fail at `+0.35·V_REF` / `-0.40·V_REF`, resolved to
  the sweep's `0.05·V_REF` step. DR-021 proposes the fix and DR-025
  the gain-error closure path; neither is ratified or implemented.
- **Pins and freshness.** `layout/requirements.txt` is `klayout-tools==0.6.0`;
  the grader in `signoff/requirements.txt` is `0.8.0`. `sim/pdk.json` pins
  open_pdks `f6eeac7`, superseding `c6d73a3`. The manifest cites top-level run
  `20261001-211249-1ca34e6` for items 3, 4 and 11, while
  `layout/sar-adc-top/reports/LATEST` is `20261203-015327-2ebfc40f` (#743).
- **Challenge #4 proposal.** [`docs/chipalooza/challenge-4-proposal.md`](chipalooza/challenge-4-proposal.md)
  is still headed DRAFT. It records that the published proposal deadline
  (2026-11-23) has passed and that this repository records no submission (#121).

## Now

The digital re-route is the first priority. The sequencer work must also
bring its evidence up to date before it can merge.

| What | Done when | Issue |
|---|---|---|
| Digital re-route chain: merge PR #798 into its parent branch, land PR #788 (PnR pins off li1 onto met2) | `check:report` passes on `main` with the re-minted digital-partition campaign | #790, #784 |
| Finish the regenerated sequencer on PR #772 before merge | Item 1 digital grades `met`. Fresh functional, STA and SDF evidence keeps items 5 and 7 digital `met`. The signoff hash, report and proposal citation checks pass on #772. | #680, #771, #773 (stacked PR #774) |
| Grade the three declared CDAC gaps under item 5 analog | Verify `V_REF` delivered under CDAC load. Establish ratified observables and pass conditions for LSB and sampling capacitance, then cite evidence that grades all three rows. | [#1021](https://github.com/2AMLogic/sky130-sar-adc/issues/1021#issuecomment-7399219962). PR #1049 is a partial increment covering applied stimulus and sampled transfer levels. |
| Re-run multi-corner and Monte Carlo records through `klt sim` under the current PDK pin, one family per PR | every family has a superseding record or a recorded disposition | #811 |

On #772's branch, update the reference model, bench, cell models and mutations
for the regenerated sequencer. Include #774's citation restatement and mint the
new records on a pinned Spot runner with OpenROAD/OpenSTA. The last attempt
stopped because the sim image lacked those tools.
[Operator's ordering decision](https://github.com/2AMLogic/sky130-sar-adc/pull/772#issuecomment-6691184081)
and [runner handoff](https://github.com/2AMLogic/sky130-sar-adc/pull/772#issuecomment-6691221119)

## Next

1. **Top-level re-run on current tools.** Re-run `sar-adc-top` with every
   child regenerated (#785; it names klt 0.9.0). Done when a new dated
   `layout/sar-adc-top/reports/` run exists with a fix or a recorded
   disposition per DRC/LVS finding. After #784.
2. **Layout pin bump.** `layout/requirements.txt` moves off 0.6.0 and every
   layout flow is re-run (#734, closes tracker #729). After #785.
3. **Item 4 signoff run.** Put DR-031's hint into the top-level flow on the
   pinned build and record the LVS verdict (#103). After #729 and #734.
4. **Repoint the manifest.** Items 3, 4 and 11 cite the run that matches
   `reports/LATEST`, with ERC on the same stream (#743). After #734.
5. **Qualify the CDAC campaign for item 6.** Parked PR #1121 corrects the
   bit weights and supplies diagnostic single-array inputs for the as-built
   1.9000 µm plate. At 125 °C the mismatch-disabled control exceeds the
   bench's 0.25 ADC LSB limit for INL, leaving hot INL and joint yield
   inconclusive. Once #1121 lands, resolve that control (#1230) and justify
   the sample size for the intended yield and confidence. The confirming run
   under #1118 then needs to detect its negative control.
   #1032 needs a qualified yield envelope. Its 3.3000 µm variant also depends
   on the disposition of DR-027. [Campaign criteria](https://github.com/2AMLogic/sky130-sar-adc/pull/1121)
6. **Corners as a condition on every graded row** (#1022, ruled 2026-11-23):
   a decision record, and the standalone `corners` row leaves item 5 analog.

## Later

- **Near-full-scale conversion.** Implement DR-021's common-mode-neutral CDAC
  switching and re-run the nine-corner campaign. No issue tracks it; DR-021
  is `proposed`.
- **Gain error.** Implement DR-025's closure path, then per-corner gain
  extraction and a corrected-code column (#757). DR-025 is `proposed`.
- **Items 7 analog and 11.** After item 4, run top-level `klt pex` with
  post-layout simulation. For item 11, declare the p-substrate ties in the
  local ERC input, re-run ERC on the signoff stream and resolve or file the
  missing-tie findings. The cited run already has 28 n-well findings.
- **Items 5 analog and 6 against ratified targets.** The ENOB and INL/DNL
  candidates stay DRAFT until the converter is measured (#1201), so these
  rows cannot close before conversion does.
- **Hygiene and refactors**, none moving a row: #1257, #1122, #1051, #903,
  #907, #924, #928, #929.

## Blocked and waiting

On an operator decision:

- PR #1121 remains parked for review of the spec rows and the PDK-version
  comparison. Its bit-weight correction is part of #1118.
  [Operator's hold](https://github.com/2AMLogic/sky130-sar-adc/pull/1121#issuecomment-7870067267)
- PR #1049, PR #1101 and #1014 carry `loom:operator`; #1257 is ruled and waits
  on PR #1049.
- Ratification of the `proposed` decision records, DR-021 and DR-025 first.
- Whether and how to submit to Challenge #4 (recorded as an operator decision
  in the proposal document).

On other work here: #1201 on converter measurements; #743 and #103 on #734;
#734 on #785; #785 on #784; #709, #670 and #668 on #811.

The December 21 ruling parks PR #1036 until #1118 lands. Then use the
corrected weights to recast DR-027, or withdraw it if the measured spread no
longer supports a resize. #1031's physical resize waits on that disposition.
[Sizing ruling](https://github.com/2AMLogic/sky130-sar-adc/pull/1036#issuecomment-7916017331)

## Not planned

- T2, T3 and T4 rows (`tier_not_supported` in the report) and silicon
  measurements (`measurements/` stays empty until there is silicon).
- Relaxing a spec row or an LVS/DRC criterion to turn a row `met`, or
  recording a tier grant in this repo.

## Open direction questions

1. Is DR-021's common-mode-neutral switching the chosen fix for near-full-scale
   conversion? It is `proposed`, no issue implements it, and #1201 makes the
   ENOB and INL/DNL targets wait on a converter that converts.
2. Is the Challenge #4 brief still a design target for this block now that the
   proposal deadline has passed with no submission recorded (#121)?
3. Which issue owns ratifying the Sample rate row? It is DRAFT and no open
   issue decides it.
