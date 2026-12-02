# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-02

- **Issue #509** (closed): signoff envelope and manifest Row.status mis-attribute the statistical rows' grading target to DR-007's candidates
- **Issue #511** (closed): layout/sar-adc-top/README.md: 'Why the mesh needs an ablation' still reports the pre-#401 2-island ablated readout
- **Issue #513** (closed): sim/: two runners' Supersedes pointer is hardcoded in source, so a re-run must edit code to re-aim it
- **Issue #515** (closed): Comparator: post-layout decision-polarity findings from sky130-comparator (methodology + two measurements)
- **Issue #517** (closed): layout/sar-adc-top/README.md: 'The analog ground pad (#362) and mesh (#377)' section still describes a three-legged mesh
- **Issue #520** (closed): layout/sar-adc-top/bin/build_layout.py: analog_ground_mesh()'s own docstring still describes a three-legged mesh
- **PR #514**: fix(signoff): correct envelope _comment's claim about which targets ENOB/INL-DNL grade
- **PR #516**: docs(sar-adc-top): restate the ground-mesh ablation from the current 3-island record
- **PR #519**: docs(sar-adc-top): restate the analog ground mesh as four-legged, from the script and record
- **PR #521**: feat(sim): make both hardcoded Supersedes pointers a --supersedes default
- **PR #522**: docs(sar-adc-top): restate analog_ground_mesh docstring as four-legged
- **PR #523**: Comparator offset-bisect: separate the systematic decision offset from a dead band, and DR-020 declining both spec rows

### 2026-10-01

- **Issue #354** (closed): CI stuck queued on the self-hosted 'heavy' runner — 50+ min with no job start
- **Issue #387** (closed): layout/sar-adc-top: the composed GDS and its LVS reference still implement issue #56's DR-008-superseded top-level glue
- **Issue #401** (closed): layout/sar-adc-top: re-compose the top level against the current schematic and re-derive its LVS reference
- **Issue #426** (closed): Loom's setup-branch-protection.sh splits comma-bearing required-check names, which would block every merge
- **Issue #439** (closed): merge-pr.sh's partial-increment reset silently no-ops on a backtick-wrapped 'Part of #N' trailer
- **Issue #496** (closed): spec: is a 1898 nm MiM plate acceptable? the unit cap cannot satisfy sky130's 5 nm manufacturing grid
- **Issue #498** (closed): Carry DR-019's grid-legal C_u resize (1.8988 -> 1.9000 um) through design/cdac, layout/cdac-array, layout/halflsb-offset
- **Issue #501** (closed): layout/sar-adc-top: re-compose the top level against DR-019's resized cdac_array / halflsb_offset
- **Issue #502** (closed): sim/: four campaign runners cannot express Supersedes, so a stale citation of them is undetectable
- **Issue #504** (closed): sim/spec-coverage.json's Sampling-cap note still states the superseded pre-DR-019 C_u (8.65 fF) as ratified
- **Issue #505** (closed): sim/report/manifest.py's ENOB row cites a pre-DR-019 record and grades against the DRAFT >9.0 row, not DR-007's candidate
- **Issue #506** (closed): sim/spec-coverage.json's ENOB and INL/DNL notes state the pre-DR-007 draft targets (>9.0/>9.5 bit, +-1 LSB) as the current DRAFT targets
- **PR #499**: spec: DR-019 resizes CDAC unit cap to a 5 nm-grid-legal plate (1.9000 um)
- **PR #500**: layout/sar-adc-top: re-compose the top level against the current schematic and re-derive its LVS reference
- **PR #503**: Carry DR-019's grid-legal C_u resize (1.8988 -> 1.9000 um) through design, layout and sim
- **PR #507**: docs(sim): correct spec-coverage Sampling-cap note to post-DR-019 C_u
- **PR #508**: docs(report): record the ENOB row's pre-DR-019 citation drift instead of re-pointing it
- **PR #510**: layout(sar-adc-top): re-compose the top level against DR-019's resized sub-blocks
- **PR #512**: feat(sim): let every evidence-writing runner declare Supersedes, and gate it
