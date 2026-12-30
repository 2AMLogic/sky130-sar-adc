# DR-036: delivery budget for `V_REF` under CDAC load

- **Status**: proposed
- **Date**: 2026-12-30
- **Decided by**: drafted by a Builder agent for issue #1021; not ratified. Option `a` on that issue (draft this budget) was auto-selected under `--yolo`, not ruled by the operator. Merging this record does not ratify it (DR-003 standing policy).
- **Supersedes**: none
- **Superseded by**: (none while this record stands)
- **Related**: #1021; DR-003 (ratified `V_REF = V_DD`); DR-006 (clock); DR-008 (bottom-plate drive); DR-009 (half-LSB offset capacitors); DR-015 (package assumption, itself `proposed`); DR-034 (LSB and sampling capacitance, `proposed`); `sim/reference-drive-budget/records/20261113-113808-6b72b9f3.md`

## Context

`V_REF` is ratified, but no ratified criterion says how closely the reference
at the CDAC must hold that value while the CDAC loads it. The CDAC bench drives
VREFP and VREFN with ideal sources. The reference-drive sweep measures captured
codes against series resistance, not the delivered voltage.

**How reference error reaches the comparator** (read from
`design/sar_adc_top.spice`; assumes equal capacitance and reference routing on
both sides). Array bottom plates rest at VREFP and switch to VREFN, on one side
only (DR-008). The unswitched side carries the same reference movements as the
switching side, so they cancel differentially. At trial `k`, with `m_k` of 512
units switched, the differential error in converter LSB (`V_REF / 512`) is

```
e_k = m_k * s_k / V_REF,   s_k = (VREFP - VREFN)(t_k) - V_nom
```

in magnitude, with `m_k <= 511`. The reference value at the end of sampling
cancels. The DR-009 offset capacitors add a term of weight 1/512, which the
budget below neglects. Parasitic attenuation on the top plates only reduces
`e_k`. This is circuit analysis, not a simulation result.

## Decision

Nothing is decided. **No pass/fail applies until this record is ratified**, and
`v_ref` stays a declared gap. The proposal is:

**Reference source model** (per pad, VREFP and VREFN alike)

- An ideal source at `V_nom` (VREFP: the corner `V_DD`; VREFN: 0 V), in series
  with `R_s = 5 Ω`, then DR-015's per-terminal `R = 102.2 mΩ`, `L = 1.914 nH`.
- No decoupling capacitance is credited, on or off die.
- `R_s = 5 Ω` is the smallest 0-LSB code-movement budget among the nine corners
  of the resistance sweep. It is a proposed interface condition, not a
  measured property of any board. The sweep had no inductance.

**Where to sample.** `V(VREFP) - V(VREFN)` at the CDAC's reference pins, on the
die side of the source network. A post-layout run samples at both sides' switch
sources, because the cancellation above assumes they see the same node.

**When to sample.** In every converted sample, at each of the ten trials
`k = 9..0`: the worst value over `[t_k, t_k + 1 ns]`, where `t_k` is the 50%
falling edge of `CLK` within phase `PH_B<k>`. The sequencer switches on the
rising edge and the comparator evaluates on the inverted clock, so this is the
decision instant. At DR-006's 12 MHz it allows 41.7 ns of settling.

**Error allocation** (the value that needs a ruling), ranked:

1. *Recommended:* 0.25 LSB at the decision instant: `|s_k| <= V_REF / 2048`
   (0.791 / 0.879 / 0.967 mV at 1.62 / 1.80 / 1.98 V). This covers static drop
   and incomplete settling together. It is half of the half-LSB quantization
   bound. That is a design choice; no ratified error budget derives it.
2. 0.5 LSB: `|s_k| <= V_REF / 1024`. Easier to drive, and uses the whole
   half-LSB bound on one error source.
3. Grade captured-code movement (the 0- or 1-LSB tiers of the resistance
   sweep) in place of a voltage. It measures the outcome, but does not measure
   the delivered reference and is blind for inputs pinned at a code rail.

The source's own setting accuracy is excluded: it is a gain error supplied by
the integrator.

**Qualifying evidence after ratification**: the whole converter, the ratified
nine-point corner set, the five inputs of
`sim/full-conversion-transient/`, a timestep-convergence check, and a negative
control (a source impedance large enough to fail). Run on the batch backend.

## Alternatives considered

- **Treat `V_REF` as a condition on the external reference only** (option `c` on
  #1021). No new number, but the row would say nothing about the voltage the
  CDAC receives.
- **Grade the ideal-source readback.** Rejected: it cannot respond to the DUT.
- **Budget VREFP and VREFN separately.** Stricter than needed: movements common
  to both sides cancel in the expression above.

## Spec lines affected

None while proposed. Ratification would add the criterion to the note on the
`V_REF` row of `spec/target-spec.md`; the ratified value does not change.

## Consequences

The design may miss the proposed bound; no run has sampled it. A miss would call
for decoupling, a lower source impedance, a buffer, or a slower clock. The
bound also becomes an interface requirement on whoever supplies the reference.

## Open items

- Ratification of the source model, instants and allocation (operator).
- A decoupling network and its value, if the undecoupled case fails.
- Whether five inputs exercise the worst reference transient.
- Mismatch between the two sides, which limits the cancellation.
