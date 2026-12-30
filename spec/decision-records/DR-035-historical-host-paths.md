# DR-035: Accept historical home-directory paths in simulation evidence

- **Status**: accepted
- **Date**: 2026-12-10
- **Decided by**: operator, [ruling on #1257](https://github.com/2AMLogic/sky130-sar-adc/issues/1257#issuecomment-7570714692)
- **Supersedes**: none
- **Superseded by**: (none while this record stands)
- **Related**: [#1257](https://github.com/2AMLogic/sky130-sar-adc/issues/1257),
  [PR #1049](https://github.com/2AMLogic/sky130-sar-adc/pull/1049),
  [#1021](https://github.com/2AMLogic/sky130-sar-adc/issues/1021)

## Context

At commit `d60d60a0`, 161 files under `sim/` contained a `/home/` path.
The paths exposed a local account name and worktree layout. The review in
#1257 classified this as a hygiene issue and found no credential, bucket or
hostname in those paths. PR #1049 added a path scan for changed record
Markdown and `klt-sim/` artifacts when publishing CDAC evidence for #1021.

## Decision

Accept the paths identified in #1257 as historical and preserve the original
evidence. Extend the pull-request scan to `sim/*/netlist-snapshots/**` and
`signoff/**`. Every added or modified file in the covered paths must pass
the scan, including any historical file a pull request touches.

## Alternatives considered

- Redacting paths in place and publishing both digests would remove the
  strings from the current tree at the cost of rewriting append-only evidence.
- Minting superseding records would give readers portable paths in the new
  records. It would require rerunning campaigns, some under different PDK
  pins, and would leave the original strings accessible.

## Spec lines affected

This ruling governs the [simulation evidence policy](../../sim/README.md).
It applies to provenance only and sets no electrical specification.

## Consequences

Preserving the original files keeps existing references to their digests valid.
The original paths remain visible in the public tree and in Git history.
Limiting the scan to changed files lets a clean submission pass alongside
historical evidence.

## Open items

None.
