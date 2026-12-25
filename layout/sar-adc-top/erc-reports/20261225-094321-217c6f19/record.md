# `klt erc` supply record `20261225-094321-217c6f19` — p-substrate ties declared (issue #1323)

**Verdict: `erc_status: "clean"`, `erc_finding_count: 0`** (`run-erc.sh`: "T1 item 11
verdict: MET"). This is the first record whose spec declares substrate ties:
`substrate_tap_gnd` and `substrate_tap_vgnd`. It grades the stream
`reports/LATEST` names. It does **not** change `signoff/block-manifest.json` or
`signoff/t1-report.json` (#743); it only advances `erc-reports/LATEST`.
`run-erc.sh`'s "MET" line covers the ERC rules only; item 11 as graded also
reads item 4's LVS (#103).

## What a substrate pass means

`erc.missing_tie` is graded per merged region and needs **at least one**
qualifying tap in the region to reach the net. It does not require every tap to
reach it. **This record does not show that every substrate tap, or every NMOS
body, reaches `GND` or `VGND`.**

On this stream the substrate region (top-cell bbox minus `64/20`) is **one**
polygon holding 72 merged `65/44` shapes, 67 of which interact with `81/4`
(counted with `klayout.db`, not by `klt`). So each substrate entry is satisfied
by a single good tap among all of those it counts.

- `substrate_tap_gnd` counts every tap outside the n-wells, standard-cell taps
  included: `klt` 0.8.0 has no `tap_excludes`.
- `substrate_tap_vgnd` counts only taps inside `areaid.standardc` `81/4`
  (`tap_requires`).
- A tap "reaches" the net where its `65/44` shape overlaps `li1` that does.
  `klt` does not require a licon1 there and does not check the tap implant.

## Result and coverage

| Entry | Net | Findings | `erc_coverage` bucket |
|---|---|---:|---|
| `nwell_tap_vdd` | `VDD` | 0 | `checked`, `checked_by_well_assertion` |
| `nwell_tap_boost_p` | `BOOST_P` | 0 | `checked`, `checked_by_well_assertion` |
| `nwell_tap_boost_n` | `BOOST_N` | 0 | `checked`, `checked_by_well_assertion` |
| `nwell_tap_vpwr` | `VPWR` | 0 | `checked` |
| `substrate_tap_gnd` | `GND` | 0 | `checked`, `checked_by_well_assertion` |
| `substrate_tap_vgnd` | `VGND` | 0 | `checked`, `checked_by_well_assertion` |

`erc_coverage.skipped`, `inapplicable`, `unknown` and `checked_by_assertion`
are empty, so neither substrate entry was skipped as
`degenerate_well_assertion` or `empty_well_region`. `klt` puts every
`well_complement_of` tie under `checked_by_well_assertion`. `VDD`, `GND`,
`VPWR` and `VGND` each match one island; `gate_count` is 257.

There are no findings on the committed spec, so no layout issue was filed.

`erc.stderr` carries the `met3` warning (label layer 70/5 has no text), as in
the earlier record.

## Pre-change spec on the same stream and tool

`baseline-prechange.spec.json` is the previous spec, comment-stripped; its hash
equals the graded spec of `20261021-104830-ddc1d72` (`sha256:47f37718…`).
Run here with the same `klt` 0.8.0 on the same GDS (`baseline-prechange.erc.json`):
`clean`, 0 findings, and the four n-well entries sit in the same buckets as in
the table above. `erc_findings`, `gates`, `nets` and the antenna `coverage`
block are equal between the two reports.

## Negative controls

Each is the graded spec with one `net` changed; the other five entries are
unchanged. Each run reports exactly one finding, `erc.missing_tie`, on the
changed entry, with a box equal to the top-cell extent,
(-30.250, -161.600)-(260.250, 224.600) um.

| Run | Entry changed | `net` | Result |
|---|---|---|---|
| `control-gnd-to-vdd` | `substrate_tap_gnd` | `VDD` | 1 `erc.missing_tie` |
| `control-vgnd-to-vdd` | `substrate_tap_vgnd` | `VDD` | 1 `erc.missing_tie` |
| `control-vgnd-to-gnd` | `substrate_tap_vgnd` | `GND` | 1 `erc.missing_tie` |

The third shows that no `81/4` tap reaches `GND`. There is no matching control
for the `GND` entry's taps outside `81/4`, which 0.8.0 cannot select by marker.

## Provenance

| | |
|---|---|
| Invocation | `layout/sar-adc-top/bin/run-erc.sh` (single local run) |
| Control and baseline runs | from the repo root, `layout/.venv-erc/bin/klt erc <gds> <record>/<name>.spec.json --pdk sky130 --deck sky130 --format json > <record>/<name>.erc.json` |
| Graded layout | `reports/20261203-015327-2ebfc40f/sar_adc_top.gds`, `sha256:7f768bb1…a9625` |
| `klt` / KLayout | 0.8.0 / 0.30.12 (`layout/erc-requirements.txt`) |
| Deck | built-in `sky130`, `sha256:ba0f9788…2e6` |
| pdk | `sky130A (open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7)` (printed by `run-erc.sh`; the built-in deck does not read it) |
| Committed spec file | `layout/sar-adc-top/erc-supply-spec.json`, `sha256:048c4654…0b78` |
| Spec as graded | `erc-supply-spec.graded.json`, `sha256:0ce5a604…c424` |

The previous record (`20261021-104830-ddc1d72`) used a different stream
(`a2b58035…`), `klt` 0.7.0 and a different deck hash, so it is not a controlled
comparison with this one; the baseline run above is.
