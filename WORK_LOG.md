# Work Log

This log lists recent merged pull requests and closed issues. Older entries are archived by month; see the Archives index below. Entries record completion events, not signoff verdicts.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-30

- **PR #1399**: Reject drift between digital STA claim and control requests
- **PR #1394**: Remove unused names from simulation replay runners and tests
- **PR #1395**: refactor(sim): share replay publication and parsing helpers
- **PR #1396**: Write digital LVS references directly into each run report
- **PR #1397**: Share strict measurement validation across four transient replays
- **PR #1393**: sim: share circuit-body assembly across the reference-drive campaigns
- **PR #1389**: sim(supply-impedance-sensitivity): supersede both September corner records with batch replays under f6eeac7 (#811)
- **PR #1390**: ci: scan changed netlist snapshots and signoff files for host paths
- **PR #1391**: Record the nominal LSB and sampling-cap structure, and draft the V_REF delivery budget (DR-036)
- **Issue #1360** (closed): Derive digital STA negative-control requests from the 12 MHz inputs
- **Issue #1388** (closed): Remove unused locals, imports and one dead helper from the simulation replay runners and their tests
- **Issue #1373** (closed): Share the publication lock, replay_info and table-row parser across the simulation replay runners
- **Issue #1386** (closed): Write digital layout LVS references directly into run reports
- **Issue #1380** (closed): Use one strict measurement reader for four transient replays
- **Issue #1392** (closed): Share circuit-body assembly across the two reference-drive campaigns
- **Issue #811** (closed): Re-run multi-corner/MC sim records via klt sim under open_pdks f6eeac7 as superseding records (#709 split)
- **Issue #1257** (closed): sim/ holds 161 committed files on main with home-directory-shaped absolute host paths (append-only, so cleanup is a decision)
- **Issue #1051** (closed): sim/spec-coverage.json: claim_class vocabulary comment has a line in the wrong entry

### 2026-12-29

- **PR #1387**: sim(supply-impedance-sensitivity): add the batch replay runner for the two September corner campaigns (#811)
- **PR #1049**: Record CDAC stimulus and transfer checks and declare three spec coverage gaps
- **PR #1385**: chore(loom): resync installed Loom to v0.20.203
- **PR #1384**: sim(full-conversion-transient): supersede both archived campaigns with batch replays under f6eeac7 (#811)
- **PR #1377**: sim(enob-estimate): supersede the August ENOB estimate with a recomposition from the f6eeac7 replays (#811)
- **PR #1382**: Replay the two archived full-conversion campaigns on batch
- **PR #1379**: chore(loom): resync installed Loom to v0.20.200

### 2026-12-28

- **PR #1378**: chore(loom): resync installed Loom to v0.20.199
- **PR #1376**: sim(cdac-array-transfer): supersede the two mismatch Monte Carlo records with batch replays under f6eeac7 (#811)
- **PR #1347**: spec: record DR-033, Corners as a condition on every graded row (#1022)
- **PR #1375**: sim(cdac-array-transfer): supersede the two archived PVT transfer grids with batch replays under f6eeac7 (#811)
- **PR #1374**: sim(harness): share predecessor-record parsing across the replay runners (#1370)
- **PR #1372**: chore(loom): resync installed Loom to v0.20.196
- **PR #1334**: docs: propose the legacy MiM basis for the DR-003 matching floor
- **PR #1371**: feat: replay archived CDAC transfer grids on batch
- **PR #1369**: sim(sampling-cdac-handoff): supersede the pre-#236 end-of-SAMPLE check with a batch replay under f6eeac7 (#811, target 2 of 2)
- **PR #1368**: sim(sampling-cdac-handoff): supersede the mechanism-(d) assembled-load grid record with a batch replay under f6eeac7 (#811, target 1 of 2)
- **PR #1367**: sim(sampling-acquisition-settling): supersede the corners record with a batch replay under f6eeac7 (#811, family 6/11)
- **PR #1366**: sim(digital-partition): read each parsed area input once for geometry and digest
- **PR #1365**: sim(comparator-decision): supersede the noise-corners record with a batch replay under f6eeac7 (#811, family 5/11)
- **PR #1364**: sim(cdac-bit-trial-settling): attribute the ff_27c_1.80v replay delta to set ng_nomodcheck (#1361)
- **PR #1362**: sim: supersede the cdac-bit-trial-settling grid record with a batch replay under f6eeac7 (#811, family 4/11)
- **PR #1359**: refactor(layout): parse the routed netlist once for the top-glue LVS census and reference
- **PR #1358**: sim: read each post-route SDF request once for validation, STA and provenance (#1355)
- **PR #1356**: sim: add a batch replay mode for the cdac-bit-trial-settling corners record (#811, family tooling; replay unmeasured)
- **Issue #1022** (closed): T1 item 5: Corners (methodology row) has no machine-gradable evidence path - operator ruling needed
- **Issue #1370** (closed): Share predecessor-record parsing across four simulation replay runners
- **Issue #1330** (closed): spec: decide the dimension/model basis that grades DR-003's MiM matching floor (sigma_u <= 1.4746 %)
- **Issue #1363** (closed): Read digital-partition area inputs once for geometry and hashes
- **Issue #1361** (closed): cdac-bit-trial-settling replay: `ff_27c_1.80v` worst-case settling reads +0.03240 ns (+0.31%) vs 20261001-140017-7487784; cause unattributed
- **Issue #1357** (closed): Use one netlist parse for the top-glue LVS census and reference
- **Issue #1355** (closed): Read each post-route SDF request once for validation, STA and provenance

### 2026-12-27

- **PR #1349**: sim: supersede the top-plate-cpar C_par record with a batch replay under f6eeac7 (#811, family 3/11)
- **PR #1352**: sim: pin the digital-partition campaign to the netlist it reads at startup (#1350)
- **PR #1354**: sim: read the functional SDF corners from the selected STA run's saved requests (#1348)
- **PR #1353**: refactor(sim): share the raw corner log copier between the sequencer klt campaigns
- **PR #1346**: sim: supersede the sequencer-logic-delay corners record with a batch replay under f6eeac7 (#811, family 2/11)
- **PR #1344**: chore(loom): resync installed Loom to v0.20.192
- **Issue #1350** (closed): Pin the digital-partition campaign to the netlist it reads at startup
- **Issue #1348** (closed): Read functional SDF corners from the saved STA requests
- **Issue #1345** (closed): Share the raw corner log copier between the sequencer klt campaigns

### 2026-12-26

- **PR #1342**: refactor(sim): delegate the params-axis OAT exclude expansions to the harness
- **PR #1340**: sim: import the #757 DC reference campaign re-mint and record the gain verdict (#757)
- **PR #1339**: chore(layout): remove the answered probe-hierarchical-lvs.sh one-off LVS probe (#1328)
- **PR #1338**: layout: remove the stale probe-abstract-cells.py ablation harness (#1324)
- **PR #1337**: chore(loom): resync installed Loom to v0.20.187
- **PR #1336**: sim: add a batch replay mode for the sequencer-logic-delay corners record (#811, family tooling; replay unmeasured)
- **PR #1335**: sim: supersede the August sequencer corner record with a batch replay under f6eeac7 (#811, family 1/11)
- **PR #1332**: sim: size the sequencer row request to the fleet's whole-job ceiling (#811)
- **PR #1333**: chore(loom): resync installed Loom to v0.20.186
- **Issue #1341** (closed): Delegate the three remaining private params-axis PVT exclude expansions to harness.klt_sim.oat_corners()
- **Issue #757** (closed): sim: per-corner gain extraction and corrected-code reporting across all 9 corners
- **Issue #1328** (closed): Remove the answered probe-hierarchical-lvs.sh one-off LVS probe (superseded by DR-031's grading method)
- **Issue #1324** (closed): Remove the stale probe-abstract-cells.py ablation harness (hardcodes the retired seln_inverters macro)

### 2026-12-25

- **PR #1326**: layout: declare the p-substrate ties in the top-level ERC supply spec
- **Issue #1323** (closed): Declare the p-substrate ties in the top-level ERC supply spec now that klt supports them
- **Issue #1014** (closed): T1 item 5 (analog): cite spec_row-tagged klt sim envelopes for the ratified analog rows as a 5.analog manifest entry
- **PR #1101**: sim: re-run sequencer corner sweep on batch as superseding record
- **PR #1331**: chore(loom): resync installed Loom to v0.20.184

### 2026-12-24

- **PR #1321**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #1316**: Bump Repo Skills 0.29.20 -> 0.29.29

### 2026-12-22

- **PR #1319**: test: remove the four hold-digest proposal guard modules
- **Issue #1313** (closed): Remove the four one-shot hold-digest guard test modules (3,602 lines pinning dated proposal re-reads)
- **PR #1317**: chore(loom): resync installed Loom to v0.20.165
- **PR #1315**: chore(loom): resync installed Loom to v0.20.164

### 2026-12-21

- **PR #1311**: docs: refresh the roadmap to 2026-12-21
- **PR #1310**: docs: record the 2026-12-21 13:25Z forge re-read in the proposal
- **PR #1309**: docs: record the 2026-12-21 12:28Z forge re-read in the proposal
- **PR #1308**: docs: record the 2026-12-21 11:38Z forge re-read in the proposal
- **PR #1307**: docs: record the 2026-12-21 forge re-read in the proposal
- **Issue #1305** (closed): Share numbered-item heading and boundary parsing across seven proposal guards
- **PR #1306**: test: share numbered-item heading parsing across proposal guards
- **Issue #568** (closed): Auditor Capability Request: Python 3 unavailable on auditor host
- **Issue #428** (closed): Operator hand-off: create the 'main: required status checks' ruleset that arms the base-freshness guard (from #422 / PR #425)
- **Issue #1302** (closed): Share STRIP_COMMENTS_AND_FENCES_RE and visible_text across proposal-guard tests
- **PR #1304**: test: dedupe proposal-guard comment/fence regex and visible_text

### 2026-12-20

- **PR #1303**: docs: record the published klayout-tools releases in the proposal
- **PR #1301**: docs: record the pad-route tracker's close in the proposal
- **Issue #1298** (closed): Share superseding-record lookup across characterization reports and plots
- **PR #1300**: fix(sim): share one superseding-record lookup across report and plots

### 2026-12-19

- **Issue #836** (closed): OPERATOR DECISION: Challenge #4 dedicated-pad overrun (5 needed vs 3 published) and padframe overvoltage protection
- **PR #1297**: feat(sim): add shared-bus VREFP/VREFN reference-drive campaign
- **Issue #1099** (closed): create-pr.sh exits 126 when the machine-defaults config tier exceeds the argv per-argument limit

### 2026-12-17

- **PR #1295**: Bump Repo Skills 0.27.3 -> 0.29.20

### 2026-12-16

- **PR #1294**: docs: record the Chipalooza republish and moved design reviews
- **PR #1293**: chore(loom): resync installed Loom to v0.20.144
- **PR #1284**: chore(loom): resync installed Loom to v0.20.136

### 2026-12-15

- **PR #1292**: docs: refresh the proposal's klayout-tools release read
- **PR #1291**: docs(spec): record DR-031's ratification in its Status line
- **Issue #1289** (closed): Read the signoff grader warning version from signoff/requirements.txt
- **PR #1290**: fix: read signoff grader pin from requirements.txt, not a literal

### 2026-12-14

- **PR #1288**: docs: reconcile the proposal with the DR-031 ratification merge
- **Issue #1285** (closed): Reuse the top-glue schematic parity preflight in its evidence log
- **PR #1287**: refactor: reuse the top-glue parity preflight as the record's pre-route evidence
- **PR #1272**: docs(spec): submit DR-031 for two-key ratification

### 2026-12-13

- **PR #1283**: fix: reconcile proposal after DR-026 correction note and guard limits
- **PR #1282**: docs: compare the graded and current top-level GDS streams
- **Issue #844** (closed): DR-026: installed-PDK file count (8380) does not reproduce on a second worker (8374); §7 wording nit
- **PR #1275**: docs(spec): append file-count and §7 wording correction to DR-026
- **PR #1280**: fix: reconcile proposal census prose and guard currency
- **Issue #1279** (closed): Run the top-level composition parity gate once per layout record
- **PR #1281**: refactor: capture top-level parity gate output once per layout run
- **PR #1273**: chore(loom): resync installed Loom to v0.20.125
- **PR #1278**: fix: reconcile proposal T1 scorecard and summary-plot facts
- **PR #1277**: fix: reconcile proposal top-level layout facts and guard currency

### 2026-12-12

- **PR #1276**: fix: reconcile proposal after DR-026 merge and guard marker counts
- **PR #1274**: fix: correct Section 4 reproduction commands in Challenge 4 proposal
- **Issue #1050** (closed): spec: DR-026's derived pin rows claim a device-terminal guarantee the bootstrapped sampler may not honour

### 2026-12-11

- **Issue #1197** (closed): Narrow the PDK breakdown-voltage claim in DR-026 and the Challenge 4 proposal
- **Issue #834** (closed): spec: no absolute maximum ratings exist — Challenge #4's proposal-content list requires "absolute limits"
- **PR #842**: docs(spec): state PDK-sourced absolute limits in DR-026 and report them in the proposal
- **PR #1271**: fix: check sim Supersedes chains and update stale proposal citations
- **PR #1270**: fix: count measured analog corners in the Challenge 4 proposal
- **PR #1269**: docs: distinguish drawn and simulated CDAC unit capacitance in the proposal
- **PR #1268**: docs: record the ground-join LVS diagnostic in the Challenge 4 proposal

### 2026-12-10

- **Issue #1213** (closed): Verify the differential input reference in the embedded comparator AC noise bench
- **PR #1266**: spec(layout): propose DR-031, top-level LVS graded with the GND/VGND join hint

### 2026-12-08

- **PR #1265**: chore(loom): resync installed Loom to v0.20.112
- **PR #1264**: spec(cdac): propose DR-030, MiM model of record and capacitor corners
- **Issue #1262** (closed): Reconcile sky130 MiM capacitance and mismatch models for the ratified CDAC plate
- **PR #1260**: chore(loom): resync installed Loom to v0.20.108
- **Issue #1261** (closed): Loom-installed docs link to .loom/AGENTS.md, which this repo never installed (verify-install.sh check-links exits 6)

### 2026-12-07

- **PR #1259**: refactor(sim): share layout report pointer resolution in digital partition tooling
- **Issue #1255** (closed): Share layout report pointer resolution in digital partition tooling
- **PR #1254**: chore(loom): resync installed Loom to v0.20.103
- **PR #1256**: refactor(sim): remove unused locals and imports from sim drivers
- **PR #1250**: docs: record the #1201 and #103 rulings and #1121's two later heads in the Challenge 4 proposal
- **PR #1253**: fix(sim): select the digital campaign once per report invocation
- **Issue #1249** (closed): Remove 4 ruff-flagged dead lines in sim drivers: unread ekey/baseline_id locals in run_handoff.py, unused subprocess and mock imports
- **Issue #1252** (closed): Read the digital campaign once per report invocation
- **Issue #1245** (closed): Make the regen-corners binding-corner label match the corners it is chosen from
- **Issue #1239** (closed): Correct the first digest edit interval in Challenge 4 proposal item 23
- **Issue #1142** (closed): Remove the fixed floorplan verdict from comparator PEX offset reports
- **Issue #1083** (closed): Remove the obsolete latch diagnosis from regen-corners reports
- **PR #1247**: fix(sim): count decided points in the regen-corners binding label
- **PR #1246**: fix(sim): drop built-in latch diagnosis from regen-corners reports

### 2026-12-06

- **PR #1244**: fix: publish comparator PEX offset percentages without a verdict
- **Issue #621** (closed): Coherent-sine capture: root-cause the single +438 LSB outlier (conversion 9) and add a per-code outlier check to the validity gate
- **PR #1241**: docs: record #1121's four later heads, the EE key's two approvals and the digest's later edits
- **PR #1242**: docs: correct digest edit intervals in the Challenge 4 proposal
- **PR #1238**: docs: record the operator ruling on #842 and the open reference-span decision
- **PR #1237**: docs: record the lapsed DR-029 veto window and two moved PR heads
- **PR #1236**: docs: record the merged DR-029 pull request and the republished Chipalooza pages

### 2026-12-05

- **PR #1219**: feat(sim): verify balanced AC noise referral and propose DR-029
- **PR #1233**: docs: record the moved DR-029 and DR-028 pull requests and the 125 C residual issue
- **PR #1232**: chore(loom): resync installed Loom to v0.20.92
- **PR #1229**: docs: record the follow-up issues parked on two unmerged pull requests
- **PR #1228**: docs: record the proposed DR-028 weighting record and its off-tree state
- **PR #1227**: docs: record the proposed CDAC-row DR-026 and its off-tree state
- **PR #1226**: docs: record the proposed DR-027 unit-cap resize and its off-tree state

### 2026-12-04

- **PR #1225**: docs: record the proposed DR-026 absolute limits and their off-tree state
- **PR #1224**: docs: record the proposed DR-029 noise referral and its off-tree state
- **PR #1223**: docs: point the 0.8.0 DRC residue in the layout open item at its trackers
- **PR #1222**: docs: point the ENOB/INL-DNL open item at its decision tracker
- **PR #1217**: refactor(sim): read each probe report once when minting a record
- **Issue #1211** (closed): Read each digital-partition probe report once when minting engine provenance
- **PR #1218**: chore(loom): resync installed Loom to v0.20.87
- **Issue #1215** (closed): Preserve earlier simulation reports when a stale-report fingerprint repeats
- **PR #1216**: fix(sim): never replace an archived report in write_inputs
- **PR #1210**: chore(loom): resync installed Loom to v0.20.86
- **Issue #1212** (closed): Reuse the shared input fingerprint when resuming digital-partition probes
- **PR #1214**: fix(sim): fingerprint digital-partition probe inputs before reusing a cached report
- **Issue #1207** (closed): Remove the fixed 600-second fleet wait from the digital-partition runbook
- **PR #1208**: docs(sim): describe the one capacity budget in the partition runbook
- **PR #1209**: docs: follow the Challenge #4 page's pointer to the harness organisation
- **PR #1205**: chore(loom): resync installed Loom to v0.20.84
- **PR #1206**: docs: reconcile the Challenge #4 schedule page and series FAQ in the proposal

### 2026-12-03

- **Issue #1202** (closed): Remove the grid fallback that misreports handoff controls on stdout
- **PR #1204**: fix(sim): report handoff corners from the current submission
- **Issue #1203** (closed): Pick-off offset gain: the zero-intercept fit over +1…+10 mV is not the slope at zero input — bias it would carry post-layout
- **PR #1200**: docs: record #103's operator escalation and current top-level record in §7 Item 1
- **PR #1196**: docs: reconcile ENOB and INL/DNL yield citations in Challenge 4 proposal
- **PR #1194**: docs: reconcile whole-ADC code-correctness and gain-error tracking
- **PR #1192**: docs: reconcile VCM drive-budget citations in Challenge 4 proposal
- **PR #1186**: fix: report mid-scale probe codes as observations, not sensitivity verdicts
- **PR #1190**: docs: reconcile ERC tie and staleness status in Challenge 4 proposal
- **PR #1185**: docs(chipalooza): attribute the Power bullet's four-network, single-point scope to its September 25 record
- **PR #1188**: docs: condense the shared geometry module's docstring and fix its via1 pad note
- **Issue #1184** (closed): Remove fixed sensitivity conclusions from mid-scale probe findings
- **Issue #1183** (closed): Clarify which supply-impedance record the §4 Power preamble describes
- **Issue #1175** (closed): Trim the shared geometry helper’s migration history and correct its via1 pad explanation
- **PR #1187**: fix: build hold-kick record summaries from the experiments actually run
- **PR #1182**: docs: correct supply-pad PVT coverage in the Challenge 4 proposal
- **PR #1181**: fix: validate corner lists across klt sim report readers
- **PR #1180**: docs: link layout setup to the klayout-tools release pin
- **Issue #1177** (closed): Remove unconditional conclusions from hold-kick experiment records
- **Issue #1171** (closed): Share klt sim report-corner parsing and sharded-job table helpers in sim/harness/klt_sim.py
- **Issue #1173** (closed): Link the layout install instructions to the klayout-tools pin
- **PR #1174**: docs: name ciel, not volare, as the proposal's PDK installer
- **PR #1176**: refactor: extract _record_point for the four supply-impedance record-writer tests
- **PR #1170**: fix: run the step 7b decap probe on the layout venv python
- **PR #1168**: test: re-run five layout flows on the pinned PDK as new records
- **PR #1165**: docs(chipalooza): state the two composed blocks' sign-off readouts and derive the list from the composition
- **Issue #1172** (closed): Share the synthetic point used by four supply-impedance record tests
- **Issue #1167** (closed): sar-adc-top run-flow.sh exits 1 at step 7b unless layout/.venv is active (probe-decap-sites.py cannot import klayout.db from the system python3)
- **Issue #1162** (closed): Re-run the five composed layout flows against a real sky130A PDK and diff their records after the _flow_common.sh stage refactor
- **PR #1166**: refactor: hoist four duplicated record sections into _record_common_strict
- **PR #1163**: refactor: hoist draw/compose, DRC-fixture, LVS blocks to _flow_common
- **Issue #1159** (closed): Share remaining duplicated record tables in _record_common_strict
- **Issue #1161** (closed): Share draw-compose, DRC fixture, and LVS invocation helpers in layout/bin/_flow_common.sh
- **PR #1160**: docs: report sub-block post-layout PVT and SDF evidence in the proposal
- **PR #1149**: refactor: render both comparator kickback records with shared tables
- **PR #1158**: refactor(sim): share arm network checks and corners record metadata
- **PR #1140**: refactor: share the VCM corner record footer
- **Issue #1141** (closed): Share the comparator kickback peak and recovery table renderers
- **Issue #1154** (closed): Share anchor-network matching and corners environment block in supply_impedance_campaigns
- **Issue #1135** (closed): Share the record-writing footer for the two VCM corner sweeps

### 2026-12-02

- **PR #1153**: refactor(sim): share serial-budget shard sizing across sweeps
- **PR #1155**: refactor: share acquisition waveform points across handoff decks
- **PR #1156**: docs: report comparator noise across both nine-corner runs
- **PR #1147**: docs: consolidate append-only evidence rules in the simulation guide
- **Issue #1150** (closed): Share the fleet job count calculation for reference-drive and input sweeps
- **Issue #1143** (closed): Reuse the acquisition waveform builder for the DR-027 handoff deck
- **Issue #1144** (closed): Consolidate the append-only policy in the simulation guide and document manifest protection
- **PR #1151**: refactor(layout): use shared pfet_params in wells gen_blocks
- **PR #1152**: docs: qualify top-level ADC sign-off by DRC deck and LVS reference
- **PR #1148**: docs: correct reference polarity and code capture in the ADC bench plan
- **PR #1139**: docs(chipalooza): link the completed #841/#847 drive-impedance records in §2.2.3's pad rows
- **Issue #1145** (closed): Reuse the shared PFET parameters in the sampling-front-end wells generator
- **Issue #1137** (closed): docs(chipalooza): §2.2.3's VREFP/VREFN and VINP/VINN rows still read "no campaign has measured" after #841 and #847 closed
- **PR #1138**: docs(chipalooza): record the #841/#847 drive-impedance budgets in §2.2.3 and §7 item 14
- **PR #843**: docs(chipalooza): grade the two Challenge #4 pages the rules-only passes missed
- **PR #1134**: Bump Repo Skills 0.26.1 -> 0.27.3
- **PR #1129**: test: skip canonical guard suite when standalone guard is absent
- **Issue #1127** (closed): Checkpoint guard regression suite reports 28 failures when the optional fixture is absent

### 2026-11-30

- **PR #973**: docs: qualify the newest full-conversion pointer and record the #913 boundary sweep
- **Issue #965** (closed): Hand-kept status texts drifted past the boundary-sweep landing: ROADMAP newest-record bullet, DR-021 Open items, full-conversion records/LATEST
- **PR #1112**: chore: resync installed Loom surfaces
- **PR #1114**: docs: describe WORK_LOG.md retention without a fixed day count
- **Issue #1113** (closed): Correct the retention description in the WORK_LOG.md header

### 2026-11-29

- **PR #1111**: refactor(layout): share klt request/report plumbing across sub-blocks
- **Issue #1109** (closed): Consolidate remaining load_block, draw/compose request, domain-summary, and artifact-write boilerplate into layout/bin/_geometry_common.py

### 2026-11-28

- **PR #1110**: refactor: fold PEX flow steps and record blocks into pex_flow
- **Issue #1107** (closed): Consolidate remaining PEX run/provenance/net-table boilerplate into pex_flow.py and drop dead OFFSET_RECORD

### 2026-11-27

- **PR #1106**: refactor(sim): add _usage_error() to the supply-impedance runner
- **Issue #1105** (closed): Consolidate 39 repeated CLI error returns in the supply-impedance runner

### 2026-11-26

- **PR #1097**: fix(sim): share executing-worker environment in klt_sim
- **Issue #1094** (closed): Consolidate executing-worker environment resolution across the 7 klt sim drivers onto klt_sim.py
- **PR #1098**: fix(sim): label fallback PDK/ngspice lines as the submitting host's
- **Issue #1096** (closed): run_testbench.py stamps "(executing worker)" on the submitting host's fallback PDK/ngspice lines

### 2026-11-25

- **PR #1090**: fix(sim): use the shared klt version probe for digital partition
- **Issue #1088** (closed): digital-partition record writer keeps its own klt client-version placeholder
- **PR #1087**: fix(sim): share klt --version probe in harness.klt_sim
- **Issue #1086** (closed): Share the klt client version probe so a missing executable cannot abort record rendering

### 2026-11-24

- **PR #1085**: refactor: remove dead --dr027-candidate helpers from settling runners
- **Issue #1084** (closed): Remove unused --dr027-candidate helpers and write-only _CODE_OF global in the settling runners
- **Issue #1075** (closed): Remove duplicated streamed SHA-256 file helpers in favor of harness.evidence.sha256_bytes_file
- **PR #1077**: refactor: dedupe streamed SHA-256 file helpers onto harness.evidence
- **Issue #1078** (closed): chore: gitignore the daemon runtime artifact .loom/account-ranking.codex
- **PR #1081**: chore: ignore .loom/account-ranking.* outside loom-managed block
- **PR #1074**: docs: reword the 2026-11-21 census note's clause as historical
- **Issue #1073** (closed): challenge-4-proposal: a "census above now states" clause re-drifted onto main after #1055 fixed the class
- **PR #1072**: refactor: fold the three PEX run_pex.py main()/klt-pex argv copies into pex_flow
- **Issue #1071** (closed): sim/ records cite per-corner ngspice.log files that are not committed (klt sim flow)
- **Issue #1069** (closed): Fold the three run_pex.py main()/klt-pex argv copies into pex_flow.py (copies have already drifted)
- **PR #1028**: signoff: declare item-5 analog spec rows and cite the comparator-noise klt sim envelope
- **PR #1068**: refactor: drop local pass-through wrappers in schematic-parity gates
- **Issue #930** (closed): Remove the three leftover pass-through wrappers in the two schematic-parity gates

### 2026-11-23

- **PR #1064**: fix: draw each GND mesh leg from the member pair it records
- **Issue #1063** (closed): GND mesh member check records hand-copied literals, so a call-site change can still drift
- **Issue #1034** (closed): Question for the operator: should the CDAC transfer campaign ever measure within-die DNL (shared-array testbench), given the cross-copy finding?
- **PR #1024**: Add cdac-array-transfer ff-corner PDK A/B diagnostic record ruling out the pin bump
- **Issue #1013** (closed): Isolate the ff_27c_1.80v 3e-5 V delta that parks #811 (klt sim batch vs baseline 20261001-120402-d24f700)
- **Issue #921** (closed): Remove GND_MESH_MEMBERS: a declared-but-never-read member list the mesh builder does not consult
- **PR #1062**: feat: assert GND_MESH_MEMBERS against the analog ground mesh's drawn legs
- **PR #1061**: pex: finish comparator pex_flow delegation, drop #1017 leftovers
- **PR #1060**: consolidate the last two private OAT request builders onto build_oat_request()
- **PR #1037**: signoff: bind the digital item-5 Resolution row to a klt sim envelope
- **PR #1057**: docs: reword stale census "now states" clauses as historical in challenge-4 proposal
- **PR #1056**: sim: consolidate the four private OAT klt sim request builders into harness klt_sim
- **Issue #917** (closed): Wire up or remove GND_MESH_MEMBERS: an inert declaration nothing reads
- **Issue #1059** (closed): Remove #1017 PEX extraction leftovers and finish comparator pex_flow delegation
- **Issue #1054** (closed): Consolidate the two remaining private OAT klt sim request builders (cdac-bit-trial-settling, sampling-cdac-handoff) onto klt_sim.build_oat_request()
- **Issue #1023** (closed): T1 item 5: bind the Resolution N row (sar-sequencer behavioral bench) to the digital partition's item 5 row set
- **Issue #1055** (closed): challenge-4 proposal: deck-census ledger double-counts issue #1023's two decks; "census above now states" clauses are stale
- **Issue #1052** (closed): Consolidate four copy-pasted OAT klt sim request builders into sim/harness/klt_sim.py
- **PR #1041**: sim: DR-027 candidate-plate settling/rate study and DRAFT sample-rate row verdict (3.3000 um)
- **Issue #1033** (closed): Re-derive the settling / sample-rate budget at the DR-027 array size (C_tot ~12.4 pF/side) against DR-006

### 2026-11-22

- **PR #1039**: fix(report): read plot data from the record each figure cites
- **PR #1042**: feat(layout): klt pex flows and OAT records for the analog sub-blocks (cdac_array, sampling_frontend, comparator)
- **PR #1026**: refactor: share acquisition waveforms and probe timing across deck builders
- **Issue #1035** (closed): Read plot data from the record each figure cites
- **Issue #1020** (closed): Share the two-pulse acquisition stimulus between the front-end and CDAC handoff runners
- **Issue #1017** (closed): T1 item 7 (analog): klt pex records for the LVS-matching analog sub-blocks (cdac_array, sampling_frontend, refreshed comparator)

### 2026-11-21

- **PR #1045**: ci: stop re-running required checks on PR label writes; move run-pdk-smoke opt-in to its own workflow
- **Issue #1043** (closed): ci.yml: every PR label write re-runs the full checks job, and the Judge claim label can starve a PR of review
- **Issue #1029** (closed): Remove the stale “entirely DRAFT” spec claim from VCM drive-budget records
- **PR #1038**: docs(sim): state VCM drive-budget campaign limits instead of blanket spec status
- **Issue #1030** (closed): Share SPICE fragment parsing between the reference-drive budget and input sweep
- **PR #1040**: refactor(sim): share the SPICE fragment split and save-set scan in harness.klt_sim

### 2026-11-20

- **Issue #1025** (closed as not planned): test
- **Issue #1015** (closed): T1 item 6: declare the statistical rows in spec_rows and cite the two freshness-pinnable klt yield envelopes
- **PR #1019**: feat: declare item-6 statistical rows and cite the two pinnable yield envelopes
- **PR #1011**: docs: point the summary-plot guide at the manifest instead of pinned record IDs
- **Issue #1010** (closed): Remove duplicate source-record pins from the summary plot guide

### 2026-11-19

- **Issue #869** (closed): Merge-sequencing deadlock: PR #788 and stacked child PR #798 block each other

### 2026-11-18

- **PR #1004**: ci: add the merge_group trigger and resolve the queue base/head for the append-only gate
- **Issue #1002** (closed): Merge queue: add the merge_group trigger and adapt the PR-metadata gates

### 2026-11-17

- **PR #999**: fix: reject unknown checks block keys at tb.json load
- **Issue #997** (closed): A typo in a tb.json spread *block key* name (min_spread_pct_by_axi) is still silently ungraded
- **PR #996**: fix: reject unknown spread-axis keys at tb.json load instead of silently ungrading
- **Issue #984** (closed): Spread-axis typo in a harness tb.json is silently ungraded (ported hole; fixed upstream in sky130-comparator)
- **PR #992**: Retire the #475 worktree.sh resync pin; accept upstream stale_ref fast-forward in the pushed-tip guard
- **Issue #990** (closed): Re-evaluate the .loom/resync-ignore pin on worktree.sh: upstream now resets against origin/<branch>, not BASE_REF
- **PR #994**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #987**: remove write-only Row.spec_anchor field from report manifest
- **Issue #985** (closed): Remove or render write-only Row.spec_anchor in sim/report/manifest.py
- **PR #981**: refactor: drop seven never-read fields from comparator-campaign result dataclasses
- **Issue #977** (closed): Remove seven write-only dataclass fields in the comparator-decision campaigns
- **PR #980**: test: gate README/ROADMAP record citations against sim/*/records/LATEST
- **Issue #974** (closed): Guard the hand-kept 'newest record' pointers in README.md / docs/ROADMAP.md against sim/*/records/LATEST drift
- **PR #979**: fix(sim): attribute full-conversion runtime figures to committed corner logs
- **Issue #972** (closed): sim: two remaining "reference toolchain" runtime figures carry no hardware or date attribution
- **PR #978**: fix(sim): shape note withholds "reproduces" when the reference is censored
- **Issue #960** (closed): vcm-drive-budget: marginal_r_source_shape_note()'s exact-match branch claims figure-for-figure agreement with a right-censored reference value
- **PR #975**: refactor: drop write-only Draw.dnl_lsb/inl_lsb fields from cdac MC parser
- **Issue #971** (closed): Remove write-only Draw.dnl_lsb / Draw.inl_lsb fields from cdac-array-transfer run_mc.py
- **PR #970**: fix(sim): key fresh-run Claim bullet on the actual target limit
- **Issue #948** (closed): run_mc.py: fresh-run Claim bullet is not limit-keyed, so a non-default --target-limit-lsb mints a self-contradicting record

### 2026-11-15

- **PR #969**: docs: fix the #913 provenance-census entry's record total and stale census clause
- **Issue #964** (closed): Follow-on: Work identified in PR #949 — two stale figures in the proposal's provenance-census narrative
- **PR #967**: docs: attribute harness ngspice timing figures to their measured runner
- **Issue #958** (closed): sim/selftest.sh header's "~5 minutes / 15-20s per ngspice invocation" is ~4x slower than a measured pdk-smoke run
- **PR #966**: docs: retire finished rows from ROADMAP's Now table, bump the status stamp
- **Issue #961** (closed): docs/ROADMAP.md lists the already-finished README status refresh under "## Now"
- **PR #962**: test: catch a dropped `|| true` on `klt drc` in the flow-common self-test
- **Issue #940** (closed): test_flow_common.sh does not cover drc_blocks_fanout's `|| true` violation-tolerance guard
- **PR #955**: fix(sim): shape note no longer denies its exact-match identity claim or quotes a ratio over the legacy reference's censored span
- **Issue #905** (closed): vcm-drive-budget: marginal_r_source_shape_note()'s match branch denies the identity it just asserted, and its legacy reference quotes a ratio that record withheld
- **PR #949**: sim: converging-range input sweep as one klt sim request (--input-sweep)
- **Issue #913** (closed): sim: converging-range boundary sweep of the current architecture (DR-021 Open items)
- **PR #957**: docs: drop stale private-visibility note from proposal licensing bullet
- **Issue #953** (closed): challenge-4-proposal.md's 'README is stale' parenthetical is now itself stale (README was fixed by #936)
- **PR #956**: fix(check:ci): run the cheap check:* gates before the full sim selftest
- **Issue #925** (closed): check:ci: the full sim/selftest.sh now runs before 11 cheap gates, losing fast-fail on PDK hosts
- **PR #954**: harness: remove write-only CornerPointResult.log_path and PdkInfo.xschem_rc
- **Issue #945** (closed): Remove write-only CornerPointResult.log_path and PdkInfo.xschem_rc from the sim harness
- **PR #952**: docs: correct stale private-visibility claims in CLAUDE.md to public
- **Issue #937** (closed): CLAUDE.md still says the repo is private, after README was corrected
- **PR #951**: test(harness): key the sharded-envelope guard on AST structure, not accessor spellings
- **Issue #944** (closed): test(harness): sharded-envelope regex enumerates accessors — .pop("fleet") and .setdefault("fleet", []) still evade the guard
- **PR #947**: refactor: fold the drive-budget rule and ratified OAT corner-id list into shared harness helpers
- **Issue #939** (closed): Consolidate mirrored find_budget()/corner_ids() copies in the drive-budget drivers
- **PR #946**: refactor: drop write-only Citation.rel_path/kind fields
- **Issue #942** (closed): Remove write-only Citation.kind/rel_path fields in sim/report/generate.py
- **PR #941**: refactor: remove never-read BisectMcResult.draw_seeds property
- **Issue #926** (closed): Remove dead BisectMcResult.draw_seeds: a property no commit has ever read
- **PR #938**: sim: mint freshness-pinnable CDAC DNL/INL yield envelope; key target prose on the limit
- **Issue #912** (closed): Mint a CDAC DNL/INL klt yield envelope that names a committed samples file
- **PR #920**: refactor(layout): share the Row-1 PFET well-island floorplan
- **Issue #909** (closed): Fold the duplicated Row-1 PFET well-island floorplan into layout/bin/_geometry_common.py
- **PR #943**: test(sim): match the sharded-fleet-envelope read spelling-insensitively
- **Issue #918** (closed): test(harness): sharded-envelope guard matches three literal spellings, misses .get("fleet", default) and ['fleet']
- **PR #936**: docs: correct stale README status claims, guard the T1 count with a test
- **Issue #911** (closed): README status section is stale: "6 of 22 rows met", "Private for now", and a closed issue cited as open
- **PR #922**: refactor(layout): hoist run-flow preamble, DRC fan-out and record tail into _flow_common.sh
- **Issue #915** (closed): Finish the _flow_common.sh factoring: hoist the duplicated run-flow preamble, per-block DRC fan-out and record tail
- **PR #935**: ci: extract pinned ngspice+sky130-PDK provisioning into one composite action
- **Issue #875** (closed): Extract the ngspice + sky130 PDK provisioning copied into four ci.yml jobs into one composite action
- **PR #932**: fix(noise): print v(DIN) instead of asserting v(DIP)=v(DIN) unbacked
- **Issue #927** (closed): Remove NoiseResult.op_din_v, or print it: a measured op-point the record's v(DIP)=v(DIN) row never reads
- **PR #934**: refactor(sim): one harness reader for the three byte-identical klt sim corner-measurement readers
- **Issue #904** (closed): Consolidate the three byte-identical klt sim read_report bodies onto one harness helper
- **PR #933**: fix(harness): accept only error envelopes from the klt stderr scan
- **Issue #898** (closed): harness/klt_sim: envelope_from_stderr accepts any JSON dict, so a non-envelope object on stderr could be cached as a report

### 2026-11-14

- **PR #923**: test: consolidate the 13 inline resolve_provenance stubs onto one fixture
- **Issue #914** (closed): Consolidate the 13 copied evidence.resolve_provenance stubs in sim/tests onto one shared fixture
- **PR #910**: docs: roadmap as of 2026-11-13
- **Issue #889** (closed): check:ci runs the full sim/tests unit suite twice: once via npm run test, again as sim/selftest.sh stage 1
- **PR #919**: refactor(check:ci): reach the sim/tests unit suite once, via selftest stage 1
- **Issue #908** (closed): Guide docs-PR template claims work_log/ archive rotations qualify for the docs-only fast path; the allowlist is three exact root filenames
- **Issue #888** (closed): Put digital-partition's run-info read on harness.klt_sim.run_info(): its private copy makes runner_skew() blind to sharded reports
- **PR #916**: refactor(digital-partition): read run info through harness.run_info() so version skew is seen on every shard
- **Issue #894** (closed): vcm-drive-budget: full-grid records carry fixed-text sentences their own data and sibling records contradict
- **PR #902**: fix(vcm-drive-budget): derive record interpretation sentences from the data
- **Issue #884** (closed): Remove dead npm script worktree:return: its target .loom/scripts/worktree-return.sh does not exist
- **PR #901**: chore: drop dangling worktree:return npm script
- **Issue #877** (closed): Remove dead parse_ac_print() and two other unread leftovers in sim drivers
- **PR #899**: refactor: drop three unread leftovers from the sim drivers
- **Issue #895** (closed): Remove 13 unused imports flagged by ruff F401 in supply_impedance common.py and three sim tests
- **PR #900**: chore: drop 13 unused imports from sim campaign common and three tests
- **Issue #892** (closed): harness/klt_sim: a klt error envelope behind a warning line on stderr is misreported, and defeats capacity-retry
- **PR #897**: fix(harness): scan klt stderr for the error envelope instead of parsing it whole

### 2026-11-13

- **Issue #891** (closed): vcm-drive-budget: the full-grid record states "not corner-invariant" even when the spread it just printed is 1.0x
- **PR #893**: sim: run the vcm-drive-budget PVT grid as one klt sim request
- **Issue #881** (closed): vcm-drive-budget: port --corners to klt sim and re-mint the four full-grid records after #874
- **Issue #879** (closed): test: the decision-margin and sequencer-port netlist-shape guards have no test in either direction
- **PR #883**: test: cover both netlist-shape guards on synthetic netlists
- **Issue #880** (closed): vcm-drive-budget: mint superseding records after #874 and restate text citing the old '<= 0 ohm' / '9 of 9 rescued' wording
- **PR #885**: docs(challenge-4): restate vcm rescue counts under the post-#874 convention
- **Issue #882** (closed): vcm-drive-budget: two record notes overclaim — ">= X pF" on the single-corner path and an unchecked "reproduces the single-corner record"
- **PR #886**: fix(vcm-drive-budget): drop the ">= X pF" claim and check tt/seed agreement before saying "reproduces"
- **Issue #873** (closed): bug: --mechanism-probe's delayed-strobe variant refuses against the committed netlist, and no test covers the guard
- **PR #878**: refactor: retire --mechanism-probe from the full-conversion runner
- **Issue #874** (closed): vcm-drive-budget: find_budget() can never return None — the 'none found'/'unrescued' branches are dead and the rescue verdict cannot fail
- **PR #876**: fix(vcm-drive-budget): exclude the control row so find_budget() can report "none found"
- **Issue #854** (closed): Fold the 10 copy-pasted toolchain SKIP/FAIL gates in sim drivers into one harness helper (two copies drop warnings)
- **PR #868**: refactor(sim): fold ten inline toolchain gates into toolchain.preflight()
- **Issue #861** (closed): Split the 4.7k-line run_conversion.py into per-campaign modules behind the existing CLI
- **PR #872**: refactor(sim): split run_conversion.py into per-campaign modules behind the same CLI
- **Issue #865** (closed): Consolidate four copy-pasted klt sim submit blocks (three different fleet-capacity policies) into one sim/harness helper
- **PR #870**: refactor(sim): one klt_sim submit helper for the four batch campaign drivers
- **Issue #860** (closed): Consolidate three xschem netlisting helpers with conflicting exit-code policies onto toolchain.netlist_with_xschem()
- **PR #867**: refactor(sim): one xschem exit-code policy on netlist_with_xschem()
- **Issue #859** (closed): Consolidate four hand-rolled PDK-root lookups onto sim/harness/pdk.resolve()
- **PR #866**: refactor: route four PDK-root lookups through sim/harness/pdk.resolve()
- **Issue #862** (closed): sim/README.md does not list the sim/input-drive-budget campaign
- **PR #864**: docs(sim): list the input-drive-budget campaign in sim/README.md
- **Issue #847** (closed): sim: no campaign puts a source impedance on VINP/VINN — input-drive-impedance budget
- **PR #857**: sim: add a VINP/VINN source-impedance budget campaign and record it at 9 corners
- **Issue #841** (closed): sim: no campaign puts a drive impedance on VREFP/VREFN — reference-drive-impedance budget
- **PR #856**: sim: measure the VREFP/VREFN series drive-resistance budget per PVT corner
- **Issue #848** (closed): Split the 5.8k-line run_supply_impedance.py into per-campaign modules behind the existing CLI
- **PR #858**: refactor(sim): split run_supply_impedance.py into per-campaign modules
- **Issue #839** (closed): spec: no pad carries a declared special requirement — Challenge #4's I/O list asks for them (e.g. low resistance to the pad)
- **PR #849**: docs(chipalooza): declare per-pad special requirements against get-involved.html
- **Issue #851** (closed): Dedupe the verdict-checklist, block-table, DRC-coverage and LVS-count sections copied across the strict layout render-record.py scripts
- **PR #855**: refactor: hoist five duplicated record sections into _record_common_strict
- **Issue #835** (closed): sim: no result is summarized in a plot — Challenge #4 asks for plots, not raw data
- **PR #840**: feat(sim): render summary plots of committed evidence into docs/plots/
- **Issue #850** (closed): Dedupe the instance-compare/report core duplicated across the top-glue and sar-sequencer check-schematic-parity scripts
- **PR #853**: refactor(layout): share one instance-compare core between the two std-cell parity gates
- **Issue #845** (closed): Fold sampling-frontend's local _step_down_to_met1 / pfet_params copies into the shared layout/bin helpers
- **PR #852**: refactor(layout): drop sampling-frontend's duplicate step-down and FET param helpers
- **Issue #838** (closed): Remove 9 defined-but-never-read module constants across layout/ and sim/ drivers
- **PR #846**: refactor: delete 9 unread module constants from layout and sim drivers
- **Issue #833** (closed): Consolidate duplicated SHA-256 file-hash helpers onto evidence.sha256_bytes_file
- **PR #837**: docs(chipalooza): reconcile rules-4.html's proposal, repository and AI clauses

### 2026-11-12

- **PR #831**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-10

- **PR #828**: docs: record freeze on new citation-checker check_* functions
- **Issue #820** (closed): Simplify: citation gate for challenge-4-proposal is ~16k lines guarding one doc
- **PR #826**: docs: reconcile proposal slot budget with published rules-4.html

### 2026-11-07

- **PR #822**: Bump Repo Skills 0.25.1 -> 0.25.10
- **PR #821**: chore: drop unused subprocess import from test_evidence_store
- **Issue #817** (closed): Remove redundant imports in two SDF testbenches and test_evidence_store.py

### 2026-11-06

- **PR #819**: sim: replay old netlist snapshots at the f6eeac7 pin to isolate PDK effect
- **Issue #814** (closed): sim: #810 re-runs show deltas that are not like-for-like (design changed since old records)
- **PR #815**: sim: re-run local-slice records under open_pdks f6eeac7 as superseding records
- **Issue #810** (closed): Re-run local single-corner/analytic sim records under open_pdks f6eeac7 as superseding records (#709 split)
- **PR #812**: sim: record klt sim batch route probe for cdac-array-transfer under a 0.9.0 client
- **PR #809**: refactor: reuse sha256_bytes_file in digital_area, rename wrapper sha256_prefixed
- **Issue #805** (closed): Consolidate duplicated streaming-SHA-256 helpers; stop reusing the name sha256_file for three contracts
- **PR #808**: feat: mint n=40 ENOB yield envelope and derive yield pin hint from requirements
- **Issue #803** (closed): Mint the missing ENOB klt yield envelope now that klt-yield-native 0.1.0 is on PyPI
- **PR #807**: feat: klt sim request and envelope comparator for CDAC transfer bench (pilot NOT RUN: runner mismatch)
- **Issue #564** (closed): Pilot: express one PVT corner campaign as a klt sim request (first klt sim envelope)
- **PR #806**: chore: remove retired seln-inverters flow and fix stale consumer claims
- **Issue #782** (closed): Remove retired seln-inverters run flow and fix its false 'still consumed' header
- **PR #804**: docs: add citation-gate per-check drift evidence and replacement coverage
- **Issue #588** (closed): Simplify the Chipalooza proposal citation gate: ~16k lines of checker, tests and rationale guard one prose document
- **PR #802**: refactor: share pin-order cache resolver between schematic-parity checks
- **Issue #801** (closed): Dedupe resolve_pin_orders/_cdl_text_if_available duplicated across two check-schematic-parity scripts
- **Issue #658** (closed): Refresh stale tracker #23 body to point at signoff/t1-report.json instead of the 2026-08-15 analog/10-item table

### 2026-11-05

- **PR #797**: refactor(sim): remove unused record_path locals in sim drivers
- **Issue #795** (closed): chore(sim): drop dead record_path locals left by close_record() adoption
- **PR #794**: refactor(sim): route record-closing tails through evidence.close_record()
- **Issue #791** (closed): Adopt evidence.close_record() in sim drivers: ~19 hand-rolled record closers
- **PR #793**: refactor(sim): share one binary-safe file-hash helper across digital run drivers
- **Issue #789** (closed): Dedup byte-identical sha() file-hash helpers in digital sim run drivers
- **PR #786**: fix(layout): widen sampling-frontend-wells via1 pads for adjacent enclosure
- **Issue #783** (closed): layout: sampling-frontend-wells via-enclosure DRC (51 met1/met2 enclosing_adjacent.via.1) under the new klt deck
- **Issue #780** (closed): Bump klayout-tools pin 0.6.0 → 0.8.0

### 2026-11-04

- **PR #776**: feat: report per-corner gain and corrected-code error in full-conversion record
- **PR #763**: docs: propose CDAC gain-error closure path (DR-025)
- **Issue #755** (closed): design: close or supersede the CDAC gain-error miss (DR-022 options a-d or looser-value DR)

### 2026-11-03

- **PR #681**: feat(signoff): bind T1 items 1, 2, 9, 10 to audited artifacts; add sequencer parity check
- **Issue #676** (closed): Bind T1 items 1, 2, 9 and 10 to audited artifacts (both partitions) with artifact-anchored envelopes

### 2026-11-01

- **PR #766**: refactor: share parse_corner_id and pwl helpers via sim/harness
- **Issue #764** (closed): Dedupe corner-id and pwl helpers in sim drivers (use sim/harness/corner helpers)
- **PR #758**: docs(DR-022): record post-#722 status and file open items
- **Issue #753** (closed): spec: record DR-022 post-#722 status and file its open items
- **PR #761**: sim: measure CDAC top-plate C_par composition per PVT and MiM r+c corner
- **Issue #754** (closed): sim: measure CDAC top-plate C_par composition per corner (C(V) extraction, incl. r+c corners)
- **Issue #756** (closed): sim: CDAC gain error, mismatch half (Monte Carlo check of analytic 1.42 LSB 3-sigma)
- **PR #759**: sim: add CDAC mismatch gain-error reanalysis and record
- **PR #722**: spec(DR-022): add DRAFT systematic gain-error row as the ratification vehicle
- **Issue #269** (closed): design: CDAC absolute gain error (~1%) from top-plate parasitic loading -- the array's unit cap is smaller than the parasitic it drives
- **PR #747**: sim: SDF-annotated post-route functional verification for digital partition (T1 item 7)
- **Issue #679** (closed): Digital partition, item 7: re-run the functional suite on the post-route netlists with back-annotated SDF

