# DR-032: Grading the DR-003 CDAC matching floor

- **Status**: proposed. The sizing basis is ratified on merge with EE and
  market approval at the PR head.
- **Date**: 2026-12-26
- **Proposed by**: Builder, issue #1330
- **Supersedes**: none
- **Superseded by**: none

## Context

DR-003 Item 3 derived a ceiling on fractional unit-capacitor mismatch
(`σ_u ≤ 1.4746 %`) from the former 1 LSB DNL budget at 3σ. DR-019 evaluated
mismatch at the drawn side of the ratified `1.9000 µm` square plate and
obtained `1.4737 %`. That calculation omits the legacy model's edge
correction. [DR-003](DR-003-numeric-spec-derivation.md) ·
[DR-019](DR-019-cdac-unit-cap-grid-legal-plate-resize.md)

## Decision

Adopt **DR-030 Decision 3** as the sizing basis for that floor. Use the
legacy `sky130_fd_pr__cap_mim_m3_1` card's `A_C = 2.8 %·µm` with its
effective plate side, including `m3_dw = −0.025 µm` and the plate tolerance
at each r+c corner. At the typical corner the effective side is `1.8750 µm`
and **`σ_u = 1.4933 %` misses the `1.4746 %` ceiling**. Across the legacy
corners, `σ_u` ranges from `1.4433 %` at `lh` to `1.5470 %` at `hl`.
[DR-030, Decision 3](DR-030-cdac-mim-model-and-corners.md#decision) ·
[Model sources and corner results, §§2–6](../cdac-mim-model-memo.md)

## Consequences for the Sampling cap row

**No measured or simulated evidence currently grades the matching claim.**
The transfer bench checks plate geometry and array population, then checks
monotonicity and polarity at nine deterministic corners with mismatch disabled.
Monte Carlo simulations on the pinned combined card draw mismatch using its
`0.47 %·µm` coefficient (`σ_u = 0.2293 %` predicted at `tt_mm`).
Simulating either card checks its implementation. Establishing which
coefficient describes this plate requires independent foundry characterization
or measured unit-capacitor mismatch on silicon. Until then matching remains
an open gap for #1021. [Transfer record](../../sim/cdac-array-transfer/records/20261001-120402-d24f700.md) ·
[Model cross-checks and evidence limits, §§5–7](../cdac-mim-model-memo.md)
