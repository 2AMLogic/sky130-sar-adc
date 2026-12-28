# DR-033: The Corners row is a condition on every graded spec row, not a standalone graded row

- **Status**: accepted — ratified by the operator's ruling on #1022 (2026-11-23,
  attended `/fleet:decide` session, round `20261121-r19`, r19-q317, slate
  r19-s29): option `a`, "Record Corners as a condition on every graded row".
  The ruling preceded this record, which documents it; the change landed
  through a normal reviewed PR, as the operator's note on #1022 asked. It sets
  no value and edits no spec row.
- **Date**: 2026-12-27
- **Decided by**: the operator, ruling on #1022 (2026-11-23); record written
  by the builder of #1022
- **Supersedes**: none. [DR-003](DR-003-numeric-spec-derivation.md) Item 5
  stands unedited: the corner row's value and its RATIFIED status are exactly
  what that record recorded.
- **Superseded by**: (none while this record stands)
- **Related**: #1022 (the ruling); #1014 and PR #1028, which declared
  `corners` a gap in `spec_rows."5.analog"` and asked the question;
  [DR-003](DR-003-numeric-spec-derivation.md) Item 5 (the corner row and its
  Liberty scope note); the Corners row of [`spec/target-spec.md`](../target-spec.md);
  `sim/spec-coverage.md#corners`; `signoff/block-manifest.json`,
  `signoff/t1-report.json` and `signoff/README.md` "Item 5, analog";
  [DR-022](DR-022-cdac-gain-error-specified-not-sized.md) (a row whose
  binding condition adds corners); klayout-tools#6969 (the tool capability
  the rejected option `b` needs); `2AMLogic/klayout-tools`
  `docs/cli/signoff.md` at `v0.8.0`.

## Context

The Corners row of `spec/target-spec.md` — `−40/27/125 °C`, `±10 %` supply,
sky130 process corners — is **RATIFIED** (DR-003 via #27). `sim/spec-coverage.md`
lists it with claim class `methodology`: "This row constrains how every other
campaign runs rather than naming a DUT quantity." Its evidence is the corner
matrices of the three campaign records that each ran the ratified set end to
end (`sim/sar-sequencer-behavioral`, `sim/cdac-array-transfer`,
`sim/comparator-decision`); `sim/check_spec_coverage.py` checks the *shape* of
those matrices, not the numbers.

T1 item 5, "Full corner verification vs a ratified spec", is graded by
`klt signoff` from `signoff/block-manifest.json`. A declared row is **derived**
covered by a cited envelope's limits-bearing measurement tagged with that row's
`spec_row`, graded per corner (klayout-tools#3778). For a cited envelope that
carries no such tags, the grader instead accepts the manifest's own `rows`
list, reported as **asserted** coverage. The Corners row names no DUT quantity,
so no measurement can be tagged with it, and the grader has no form that derives a row's verdict from the corner
coverage of the *other* rows (klayout-tools#6969). PR #1028 (#1014) therefore
declared `corners` a `gap` in `spec_rows."5.analog"` and asked the operator
whether a row no tool could ever evidence belongs in the graded list at all.
The operator ruled option `a` on 2026-11-23.

**Verified**, each against a named artefact: the manifest, report and README
state on `main` at `b37a77b5` (twelve declared rows, four gaps); the grader's
behaviour described under Consequences, on the pinned `klayout-tools==0.8.0`
render. **Not verified**: any `klt` release other than 0.8.0.

## Decision

1. **`Corners` stays in `spec/target-spec.md`, RATIFIED, with its value
   unchanged.** It is a methodology row: it names the PVT matrix every
   campaign must exercise, not a quantity of the DUT.
2. **`Corners` is omitted from the standalone item-5 row list**
   (`spec_rows."5.analog"`): it is neither a graded row nor a declared gap. A
   `gap` means "no producible envelope can cover this yet". For a methodology
   row no envelope is ever the right evidence, so the gap was a category
   error, not a pending one.
3. **`Corners` is a condition on every graded row.** A spec row is evidenced
   for item 5 only by measurements that span that row's **required corner
   matrix**: the ratified Corners row, plus any corners the row's own record
   adds (DR-022's gain-error binding condition, for example, adds the MiM
   `r+c` corners). An envelope that declares fewer corners than the row
   requires does not cover the row, whatever the grader credits.
4. **`sim/spec-coverage.md` / `.json` are unchanged.** They keep indexing the
   Corners row under its `methodology` claim class with its three campaign
   records — the coverage table already read the row this way.

## Alternatives considered

- **Keep Corners as a separately graded row (option `b`).** Rejected by the
  ruling. It would give Corners its own machine-readable verdict, but the
  grader cannot derive that verdict from the other rows' corner coverage;
  that needs a generic klayout-tools capability (klayout-tools#6969). The
  cost of not choosing it is stated under Consequences: no standalone item-5
  row checks corner completeness across envelopes.
- **Keep Corners a declared gap indefinitely (option `c`).** Rejected. It
  uses the existing gap mechanism, but analog item 5 would stay `unmet` even
  once every measured row passed at all its required corners, because a
  methodology row can never produce the envelope a gap waits for.
- **Drop the Corners row from `spec/target-spec.md`.** Not offered, not
  chosen. The row is RATIFIED and does real work: it constrains every
  campaign, and DR-003 Item 5's Liberty/STA scope note hangs off it.

## Spec lines affected

**No row of `spec/target-spec.md` changes**, none is added, and no value or
status moves. This record fixes how the Corners row is *read* when grading T1
item 5 — as a condition on the other rows, not as one of them. The table as a
whole is DRAFT until #1 ratifies it ([`spec/README.md`](../README.md)); the
row's own status is as DR-003 recorded it.

Port parity: no row is ported. This is a grading-method record; it departs
from no sibling record, and this record did not read how
`2AMLogic/gf180-sar-adc` grades its own corner row.

## Consequences

- **The grading change is one list entry.** On the pinned 0.8.0 grader, item 5
  analog goes from twelve declared rows / four gaps to **eleven declared rows /
  three gaps** (`v_ref`, `lsb`, `sampling_cap`, all #1021). Its verdict stays
  `unmet` / `partial_coverage` — one row derived-covered (`comparator_noise`),
  seven DRAFT rows unratified — and the block's met count stays 13 of 22. No
  other item's verdict, reason or citation moved; `signoff/t1-report.json` was
  re-rendered and `bash signoff/run-signoff.sh --check` passes.
- **Nothing becomes easier or harder to meet.** Every graded row still needs
  evidence across its required corner matrix. The one derived **analog** row
  today declares all nine ratified points (9/9 PASS), so nothing cited for
  analog item 5 is out of conformance with Decision 3. This says nothing about
  the digital partition (see below).
- **The bad consequence, stated plainly: item 5 has no row that checks corner
  completeness.** The grader grades the corner set each cited run *itself
  declared* — its `coverage.checked` lists one limit per declared corner — and
  does not compare that set with the ratified matrix. A future citation that
  declares a subset of a row's required corners would derive-cover that row on
  item 5 while being out of conformance with Decision 3. What stands between
  that and a false `met` is reviewer discipline, not the grader: the reviewer
  must compare each cited run's actual process, temperature and supply tuples
  with that row's required set. `sim/check_spec_coverage.py` checks matrix shape
  only on the three indexed methodology records, so it does not notice a signoff
  citation replaced by a subset run. Under option `b` this would have been a
  machine check.
- **The digital partition is unaffected.** `spec_rows."5.digital"` never
  declared `corners`; its eight untimed PVT points are disclosed in
  `signoff/README.md` "Item 5, digital" and stay a separate gap under DR-003
  Item 5's Liberty scope note.
- **#1021's three gaps are untouched.** Removing `corners` from the gap list
  neither widens nor re-reads them.

## Open items

- **A derived corner-completeness check (klayout-tools#6969).** Should a
  `klt signoff` release ship it, option `b` becomes available, and adopting it
  would be a new record superseding this one. Owner: klayout-tools. Not
  required while this record stands.
- **Each row's required corner matrix** beyond the ratified OAT grid is
  settled by the record that ratifies that row (DR-022 for gain error;
  [DR-030](DR-030-cdac-mim-model-and-corners.md), `proposed`, for the MiM
  model). Owner: the ratifying record.
