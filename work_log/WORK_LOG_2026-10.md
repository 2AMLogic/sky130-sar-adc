# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-31

- **PR #748**: Bump Repo Skills 0.24.7 -> 0.25.1

### 2026-10-29

- **PR #683**: feat: digital partition STA and functional-verification evidence for T1 item 5
- **Issue #678** (closed): Digital partition, item 5: multi-corner klt sta plus a bit-exact klt functional-verification suite
- **Issue #351** (closed): README: embed the fleet burndown chart (one line)

### 2026-10-27

- **PR #728**: chore(deps): bump klayout-tools signoff/ERC/yield pins to 0.8.0
- **Issue #727** (closed): Bump klayout-tools pin 0.6.0, 0.7.0 → 0.8.0
- **PR #739**: fix: widen met2 pads at via2 cuts to clear via2.5 enclosure
- **Issue #738** (closed): Fix or disposition met2.enclosing_adjacent.via2.1 drawn geometry (klt 0.8.0 via2.5)
- **PR #736**: fix(layout): widen via1 landing pads to clear klt 0.8.0 via.5a/m2.5
- **Issue #733** (closed): klt 0.8.0 triage: fix or record drawn-geometry DRC families (via.5a, m2.5, poly.8, via3.width)
- **PR #735**: docs: record via2.5 as a met2 rule and the drawn-geometry disposition
- **Issue #732** (closed): klt 0.8.0 triage: resolve met2.enclosing_adjacent.via2.1 rule target (DRM vs deck)
- **PR #730**: docs: triage klt 0.8.0 DRC families on top-level streams; hold pin at 0.6.0

### 2026-10-23

- **PR #718**: feat: store new corner-run evidence via klt artifact, commit only manifests
- **Issue #717** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)

### 2026-10-21

- **PR #710**: layout: re-run sign-off flows under open_pdks f6eeac7 as new reports
- **Issue #708** (closed): Re-qualify layout sign-off reports under open_pdks f6eeac7 (#670 split)
- **PR #530**: docs(spec): DR-022 proposes a systematic gain-error spec row instead of resizing the CDAC or comparator
- **PR #703**: Bump Repo Skills 0.24.3 -> 0.24.7
- **PR #707**: refactor: share Stimulus and Netlist-provenance record bullets via helpers
- **Issue #705** (closed): Dedup Stimulus/Netlist-provenance prose copied across run_supply_impedance.py record writers

### 2026-10-20

- **PR #671**: build: re-pin open_pdks to f6eeac7 (ciel) and verify PDK SOURCES revision
- **Issue #669** (closed): Re-pin open_pdks to f6eeac7 + ciel 2.6.1 + revision-checked PDK search (#668 phase 1)
- **Issue #629** (closed): Dedupe repeated testbench entries in the generated spec-coverage index

### 2026-10-18

- **PR #694**: refactor: drive checks 30-34 from one table-driven census checker
- **Issue #688** (closed): Dedupe repeated census checks in check_proposal_citations.py
- **PR #692**: layout: declare the BOOST_P/BOOST_N n-wells as ERC ties, re-mint ERC record (2 -> 0 findings)
- **Issue #684** (closed): ERC: 2 n-wells flagged erc.missing_tie by both ties[] entries (no tap on VDD or VPWR)

### 2026-10-17

- **PR #690**: layout: grade n-well ties per rail with the std-cell marker on klt 0.7.0, re-mint sar-adc-top ERC record (28 -> 2 findings)
- **Issue #685** (closed): ERC: per-rail well selector for the n-well ties[] (24 cross-domain erc.missing_tie flags)
- **PR #686**: docs(layout): classify the two both-flagged n-wells as BOOST_P/BOOST_N-tied
- **PR #682**: layout(sar-adc-top): declare n-well ties[] in the ERC supply spec and compute erc.missing_tie
- **Issue #677** (closed): Item 11: declare ties[] in the top-level ERC supply spec now that klayout-tools#2169 is fixed

### 2026-10-16

- **PR #673**: Bump Repo Skills 0.24.1 -> 0.24.3

### 2026-10-15

- **PR #664**: docs(proposal): record #2722 closure and 2026-10-14 hierarchical-LVS probes
- **PR #663**: Bump Repo Skills 0.19.5 -> 0.24.1

### 2026-10-14

- **PR #662**: layout(sar-adc-top): re-run hierarchical-LVS probe on newer klt -- GND/VGND merge still the only blocker (#103)
- **PR #660**: layout(sar-adc-top): hierarchical extract measured -- LVS mismatch is DR-012's merge (Part of #103)

### 2026-10-13

- **PR #659**: fix(signoff): verify lvs environment digests even when an input hash is present
- **Issue #657** (closed): signoff README: item 4 'missing pin' premise (klt 0.5.0 null provenance) contradicts the cited 0.6.0 lvs.json

### 2026-10-12

- **PR #655**: layout: export PDK=sky130A in flow scripts
- **PR #653**: docs: evaluate klayout-tools 0.7.0 against pinned 0.6.0 (no bump)
- **PR #651**: refactor(layout): fold shared P&R/DRC/LVS pipeline into run_pnr_drc_lvs_flow
- **PR #650**: layout: retire erc-requirements.txt, run ERC on the DRC/LVS venv (#648)
- **Issue #652** (closed): Flow scripts rely on ambient $PDK=sky130A; a shell without it makes klt resolve a gf180mcu PDK
- **Issue #649** (closed): Evaluate klayout-tools 0.7.0 against the pinned 0.6.0 grader before the next pin bump
- **Issue #648** (closed): Retire layout/erc-requirements.txt: the second klt pin's 0.5.0 premise no longer holds
- **Issue #647** (closed): Dedupe P&R flow scaffolding shared by sar-sequencer, seln-inverters, top-glue run-flow.sh

### 2026-10-11

- **PR #644**: docs(claude): check interpretations against raw results before review
- **PR #643**: Consolidate klt-precheck helpers in render-record scripts
- **PR #641**: Re-mint full-conversion reference campaign and coherent-sine capture under the DR-023 solver policy
- **PR #639**: sim: named full-conversion solver policy, DC solver audit, and DR-023
- **PR #636**: sim: root-cause coherent-sine conversion 9 (solver artefact) + switching diagnostics
- **Issue #640** (closed): Auditor process pattern: verify evidence interpretations against raw results before review
- **Issue #642** (closed): Consolidate klt-precheck helpers in render-record scripts; two copies read the wrong key
- **Issue #638** (closed): Re-mint the full-conversion reference campaign and coherent-sine capture under the DR-023 solver policy
- **Issue #637** (closed): Harness: default ngspice solver settings produced a spurious register flip; audit transient evidence
- **Issue #632** (closed): Auditor guard decision: keep stash-scope:create-redirect; use worktree stash wrappers

### 2026-10-10

- **PR #634**: docs(signoff): scope item 7 no-pex claim (#633)
- **Issue #633** (closed): signoff/README: item 7 says no klt pex report exists, but three comparator pex envelopes do
- **PR #631**: sim: conversion-9 trace in the coherent-sine run + new record (Part of #621)
- **PR #630**: chore: remove unused imports (ruff F401)
- **Issue #624** (closed): Remove 10 unused imports flagged by ruff F401 (L_MET3/L_MET4 regression, test files)
- **PR #627**: Characterize the digital partition: Fmax bracket, rail power, routed area (#619)
- **Issue #619** (closed): Characterize the digital partition: measured frequency limit, rail power and routed area
- **PR #626**: Pin klt yield toolchain; refresh Item 6 narrative (#625)
- **Issue #625** (closed): Mint klt yield envelopes from the persisted item-6 samples and pin the yield toolchain
- **PR #623**: Coherent-sine per-code outlier diagnostic (#621, partial)
- **PR #620**: Mint first pinned-toolchain coherent-sine ENOB record via manual CI dispatch (#605)
- **Issue #605** (closed): Mint the first --coherent-sine ENOB record on a pinned (ngspice >= 46) toolchain
- **PR #618**: test: pin sweep-checkpoint write confinement as intended behavior (#615)
- **Issue #615** (closed): Guard telemetry: routine sweep checkpoint writes blocked by worktree-write-confinement
- **PR #617**: test: unit tests for _record_common_strict and _gen_common (#612)
- **Issue #612** (closed): Add PDK-free unit tests for strict layout record and generator helpers
- **PR #614**: refactor: split comparator-decision run.py into per-campaign modules (#613)
- **Issue #613** (closed): Split the 4.5k-line sim/comparator-decision/run.py into per-campaign modules behind a thin CLI
- **PR #611**: test: PDK-free exit-code tests for harness cli and mc_cli
- **Issue #604** (closed): test: PDK-free exit-code tests for sim/harness/cli.py and mc_cli.py (entry points with zero tests)
- **Issue #600** (closed): Guard telemetry: investigate scoped path resolution for worktree-write-confinement-unresolved-var

### 2026-10-09

- **PR #608**: CI gate: mechanically enforce the append-only rule for sim/ evidence (#599)
- **Issue #599** (closed): CI gate: mechanically enforce the append-only rule for sim/ evidence records
- **PR #606**: Coherent-sine FFT SNDR/ENOB mode for the full-conversion transient (#603)
- **Issue #603** (closed): Dynamic coherent-tone ENOB from the full-conversion transient (replace the behavioral-only estimate)
- **PR #601**: test: PDK-free unit tests for _lvs_reference_common.py
- **Issue #598** (closed): test: PDK-free unit tests for layout/bin/_lvs_reference_common.py (shared by five LVS-reference and parity callers, zero tests)
- **PR #597**: CI: pin volare in the pdk-smoke job
- **Issue #596** (closed): CI: pin volare in the pdk-smoke job (the one unpinned link in the toolchain chain)
- **PR #594**: test: PDK-free deck-builder tests for three more sim runners (#593)
- **Issue #593** (closed): test: PDK-free deck-builder tests for cdac-array-transfer, sampling-acquisition-settling and comparator-decision kickback/pickoff/noise decks (follow-on to #591)
- **PR #592**: test: PDK-free deck-builder tests for four sim runners
- **Issue #591** (closed): test: PDK-free deck-builder tests for four untested sim runners (bit-trial, sequencer-delay, vcm-drive, sampling-frontend transient)

### 2026-10-08

- **PR #589**: ENOB yield: per-draw conditional estimates from real CDAC draws (#587)
- **Issue #587** (closed): ENOB yield: derive conditional estimates per real CDAC draw instead of grading two summaries
- **PR #586**: docs(t1-gap): reduce item-11 row to a pointer
- **Issue #583** (closed): docs/t1-gap.md: item-11 row is a 3 KB hand-kept status cell the file's own preamble disclaims
- **PR #585**: lint: discover shell scripts for bash -n (4 unchecked)
- **Issue #582** (closed): lint: discover shell scripts for bash -n instead of a hand-maintained list (4 scripts unchecked)
- **PR #581**: docs(signoff): align layout/LVS/ERC narrative with manifest-selected October evidence
- **Issue #579** (closed): Align signoff layout, LVS and ERC narrative with manifest-selected October evidence
- **PR #578**: refactor(sim): shared corner-sweep iterator in harness.corners (#576)
- **Issue #576** (closed): Extract the shared corner-sweep loop from five sim drivers into harness.corners
- **PR #574**: fix(sim): reject non-finite SPICE measurements before conversion verdicts
- **PR #575**: docs(report): refresh superseded layout and whole-ADC limitations (#572)
- **PR #571**: refactor(sim): centralize ratified corner-set constants (#546)
- **PR #570**: docs: freeze citation gate at 38 checks
- **PR #567**: Persist klt yield samples document beside report
- **Issue #573** (closed): Render unavailable power (power_w=None) as n/a in supply-impedance records
- **Issue #569** (closed): Reject non-finite SPICE measurements before conversion verdicts
- **Issue #572** (closed): Refresh superseded layout and whole-ADC limitations in characterization narrative
- **Issue #546** (closed): Dedup SUPPLY_TOLERANCE/TEMPS_C/PROCESS_CORNERS constants copied across 9 sim drivers
- **Issue #543** (closed): Freeze or trim the proposal-citation gate: ~16k lines guarding one document
- **Issue #561** (closed): Refine S3 download-to-stdout classification
- **Issue #563** (closed): Persist klt yield samples document so item-6 yield envelopes are freshness-pinnable
- **PR #565**: docs: refresh README status against current evidence
- **Issue #560** (closed): docs: refresh README status against existing layout, conversion and ratified spec evidence

### 2026-10-07

- **PR #559**: test: PDK-free unit tests for sar-sequencer-behavioral runner
- **Issue #557** (closed): test: add PDK-free unit tests for sar-sequencer-behavioral runner

### 2026-10-07

- **PR #553**: ci: run on GitHub-hosted runners; the shared self-hosted runner is retired
- **PR #554**: docs(chipalooza): record #103/klayout-tools#2722 state as of 2026-10-07 in §7 Item 1 (Part of #121)

### 2026-10-05

- **Issue #483** (closed): Dedup guard/compare/miss-message shape across 6 check_*_census functions in check_proposal_citations.py
- **PR #552**: refactor: share census numeric-field comparison helper (#483)

### 2026-10-04

- **PR #551**: docs(chipalooza): record epic #25 and #31 as closed in proposal roll-up pointers

### 2026-10-03

- **Issue #267** (closed): Architecture-level fix for large-differential-input (±0.78·V_REF) common-mode saturation (confirmed, issue #265)
- **Issue #342** (closed): loom-fleet-dispatch: blocked<->issue re-check flip-flops on #103 despite unchanged live blocker state
- **Issue #448** (closed): sim: mint the supply-impedance record for DR-016's shipped decoupling value -- the MF=2 package arm outruns this host's per-process budget
- **Issue #518** (closed): Remove unused imports: L_MET3, L_MET4 in layout/halflsb-offset/bin/build_layout.py
- **Issue #524** (closed): Comparator offset: bisect the decision boundary per Monte Carlo draw, for a precise random-offset sigma
- **Issue #525** (closed): Comparator offset/dead band: replicate the offset-bisect measurement post-layout, once comparator PEX exists
- **Issue #528** (closed): docs(chipalooza): §4 pointerless-flow prose states stale record counts for comparator-decision and cdac-array-transfer
- **PR #526**: spec: DR-021 recommends common-mode-neutral CDAC switching for near-full-scale droop (#267)
- **PR #527**: docs(chipalooza): re-file check 37, the sim/ campaign-citation census (issue #121)
- **PR #529**: layout: sar-adc-top abstract-cells LVS match on klt with #2396/#2398 fixes (Part of #103)
- **PR #531**: docs(chipalooza): record #103's unparking and PR #529's unreleased-klt abstract-cells match
- **PR #532**: docs(chipalooza): re-derive pointerless-flow prose counts and per-record claims (issue #121)
- **PR #533**: feat(sim): post-layout extracted DUT for offset-bisect (#525, part 1)
- **PR #534**: layout: re-measure sar-adc-top on post-#2396/#2398 klt; halflsb grid snap (#103)
- **PR #535**: docs(chipalooza): extracted-DUT offset-bisect harness is capability, not evidence (check 38)
- **PR #536**: Comparator offset: per-draw boundary bisection (offset-bisect-mc) + N=3 smoke record (#524)
- **PR #537**: docs(chipalooza): de-stale §7 Item 8 -- #267/#269 no longer operator-decision; cite the current full-conversion record
- **PR #538**: docs(chipalooza): re-check rules-4.html 2026-10-03, record index republish and challenge-4.html stub (issue #121)
- **PR #539**: Comparator offset-bisect post-layout replication on PEX netlist (#525)
- **PR #540**: spec(DR-021): name the #267-closing PR as DR-021's ratification vehicle
- **PR #541**: docs(layout): re-point sar-adc-top LVS blocker at klayout-tools#2722 (issue #103)
- **PR #542**: docs(chipalooza): note DR-021 ratification-vehicle amendment (Part of #121)
- **PR #544**: docs(chipalooza): re-point flat-compare tracker note at klayout-tools#2722 (Part of #121)
- **PR #545**: docs(chipalooza): de-stale comparator-decision record census and offset axis (Part of #121)
- **PR #547**: docs(chipalooza): restate #267 as closed via PR #540, DR-021 still proposed (Part of #121)
- **PR #548**: docs(DR-017): erratum retiring stale #448 pending pointers
- **PR #549**: docs(chipalooza): note DR-017 #448 erratum in pointerless-carrier clause (Part of #121)
- **PR #550**: docs(chipalooza): record #103's return to loom:blocked on klayout-tools#2722 (Part of #121)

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
