# CDAC MiM unit-capacitor models: closure, edge corrections, capacitor corners, and the DNL sizing budget

Supporting memo for [DR-030](decision-records/DR-030-cdac-mim-model-and-corners.md).
Every number below is reproduced by `python3 spec/dr-030-support/calc.py`, which
parses the coefficients out of the installed PDK at `sim/pdk.json`'s pin and
refuses any other revision; `--ngspice` additionally evaluates both cards in
the simulator. Read against `sky130A` at open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` with ngspice-47, 2026-12-08. Paths
are relative to the variant root.

## 1. The question

The Sampling-cap row ratifies a `1.9000 µm` square `sky130_fd_pr__cap_mim_m3_1`
plate. Three figures describe that plate, and no document on `main` has said
how they relate (DR-028, on PR #1121, records part of this):

| | Model | `C_u` | `σ_u` (`1σ`, fractional) | Where it comes from |
|---|---|---|---|---|
| A | DR-019's drawn-side hand model | `8.6640 fF` | `1.4737 %` | the legacy card's coefficients at the drawn side, by hand |
| B | Legacy card, edge-corrected, nominal corner | `8.45625 fF` | `1.4933 %` | the same coefficients with the card's own `m3_dw` term |
| C | Combined card, `tt_mm` | `8.4050 fF` | `0.2293 %` | the card the pinned library loads |

A and B are the same card evaluated with and without its geometry term. C is
a different card with a different mismatch constant. The PDK ships both cards
at the pinned revision; the rest of this memo says which decks load which,
reproduces each figure, and traces what each does to DR-003 Item 3's DNL
budget.

## 2. The two cards, as pinned

### 2.1 Combined card — what every deck in this repo loads

`libs.tech/combined/continuous/models_capacitors.spice:101-111`:

```spice
.subckt  sky130_fd_pr__cap_mim_m3_1 c0 c1  mult=1
+ w=1 l=1
.param  wc = {w+sw_cap_mim_dw*1e6}
+ lc = {l+sw_cap_mim_dw*1e6}
+ carea = {sw_cap_mim_ca*wc*lc*(1+mismatch_factor*MC_MM_SWITCH*AGAUSS(0,1.0,1)*sw_mm_cmim/sqrt(wc*lc*mult))}
c1 c0  c1 c = {carea}
```

With `w = l = s` (µm), `mult = 1`, `mismatch_factor = 1` this is

```
C   = sw_cap_mim_ca * (s + sw_cap_mim_dw)^2 * (1 + e)
e   ~ N(0, 1) * sw_mm_cmim / (s + sw_cap_mim_dw)          when MC_MM_SWITCH = 1
```

- `sw_mm_cmim = 4.700e-03` (`continuous/models_global.spice:73`, annotated
  "MIM capacitor Ca CBCM data"); with dimensions in µm that is
  `0.47 %·µm / sqrt(W*L)`.
- `sw_cap_mim_ca`, `sw_cap_mim_dw` come from one of three files per library
  section, each `{nominal + corner_factor*delta}` at `corner_factor = 1`
  (`continuous/parameters_cap_{nom,low,high}.spice:20-21`):

| capacitor section | file | `sw_cap_mim_ca` | `sw_cap_mim_dw` |
|---|---|---|---|
| nominal | `parameters_cap_nom.spice` | `2.0 fF/µm²` | `+0.150 µm` |
| low | `parameters_cap_low.spice` | `1.78 fF/µm²` | `+0.055 µm` |
| high | `parameters_cap_high.spice` | `2.23 fF/µm²` | `+0.245 µm` |

Closure: every `.lib <section>` of `libs.tech/combined/sky130.lib.spice`
(`tt` at line 82, `tt_mm` at 730, `hl` at 271, `hl_mm` at 919, `lh` at 298,
`lh_mm` at 946, `ll` at 217, `hh` at 244) includes one of those parameter
files, `continuous/models_global.spice` and `continuous/models_capacitors.spice`.
That is the only `.subckt sky130_fd_pr__cap_mim_m3_1` under
`libs.tech/combined/`, and no file in that tree includes anything under
`libs.tech/ngspice/` (grep over the pinned tree). The card is one capacitor:
it has no series resistance and no voltage or temperature dependence.
`libs.tech/combined/README:29` states that this directory's contents replace
the original models.

### 2.2 Legacy card — `libs.ref`

`libs.ref/sky130_fd_pr/spice/sky130_fd_pr__cap_mim_m3_1.model.spice:16-29`:

```spice
.subckt  sky130_fd_pr__cap_mim_m3_1 c0 c1 w=1 l=1 mf=1
.param wc = 'w+m3_dw*1e6+tol_m3*1e6'
.param lc = 'l+m3_dw*1e6+tol_m3*1e6'
.param carea = 'camimc*(wc)*(lc)'
.param cperim = 'cpmimc*((wc)+(lc))*2'
.param czero = 'carea + cperim+MC_MM_SWITCH*AGAUSS(0,1.0,1)*0.01*2.8*(carea + cperim)/sqrt(wc*lc*mf)'
c1 c0       a 'czero' tc1 = 0 tc2 = 0.0
rs1 a        b1 'r1' tc1 = {tc1rm3} tc2 = {tc2rm3}
rs2 b1        c1 'r2' tc1 = {tc1rvia3} tc2 = {tc2rvia3}
```

For a square plate, with `s_eff = s + m3_dw + tol_m3`:

```
C     = camimc * s_eff^2 + cpmimc * 4 * s_eff       plus two series resistors
dC/C  ~ N(0, 1) * 0.01 * 2.8 / s_eff                when MC_MM_SWITCH = 1
      = 2.8 %·µm / s_eff
```

- `camimc = 2.81250e-19*mim*mim + 5.66250e-17*mim + 2.00000e-15` and
  `cpmimc = 4.00000e-17*mim + 1.90000e-16`
  (`ngspice/parameters/montecarlo.spice:14,247`): at `mim = 0`,
  `2.0 fF/µm²` and `0.19 fF/µm`, the two numbers DR-003 Item 3 cites. The
  typical legacy corner file carries the same two values
  (`ngspice/r+c/res_typical__cap_typical__lin.spice:7-8`).
- `m3_dw = -0.025u` (`ngspice/sky130_fd_pr__model__r+c.model.spice:82`).
- `tol_m3` is set per corner file (`ngspice/r+c/res_*__cap_*.spice:10`), and
  the corner's `__lin.spice` twin sets `camimc`/`cpmimc` (§4).

Closure: the legacy card is reachable only from the legacy entry point
`libs.tech/ngspice/sky130.lib.spice`, which this repo does not pin — each
corner file under `ngspice/corners/` includes `../all.spice`, which includes
`capacitors/sky130_fd_pr__model__cap_mim.model.spice` and so this card, and
that entry point's `mc` section reaches it through `parameters/montecarlo.spice`.
No section of the combined entry point carries it (its own `mc` section
instantiates the plate at `8.405 fF`).

### 2.3 Which decks load which

`sim/pdk.json` pins `ngspice_lib = libs.tech/combined/sky130.lib.spice`, and
`sim/harness/klt_sim.py` defaults `models_lib` to the same path. The 262
tracked `.spice` files under `sim/` contain 104 `.lib` lines, all naming that
library, and so do all 44 tracked `klt sim` request files (`request.json`
and `*.request.json`). Every committed
deck that instantiates the MiM capacitor therefore measured card C, and no
tracked deck or request names a mismatch section other than `tt_mm`. Card B
has never been simulated here; DR-003 and DR-019 read its coefficients off
the file and evaluated them by hand, without the card's `m3_dw` term — that
is model A.

## 3. Reproducing the three results

`python3 spec/dr-030-support/calc.py` prints each coefficient with its
`file:line` and then:

```
A  DR-019 drawn-side hand model, C_u fF         8.6640
A  DR-019 drawn-side hand model, sigma_u %      1.4737
B  legacy card, tol_m3 = 0, C_u fF              8.45625
B  legacy card, tol_m3 = 0, sigma_u %           1.4933
C  combined card, cap_nom, C_u fF               8.4050
C  combined card, cap_nom, sigma_u %            0.2293
```

| | Arithmetic | `C_u` | `σ_u` |
|---|---|---|---|
| A | `2.0·1.9² + 0.19·4·1.9`; `2.8/1.9` | `7.2200 + 1.4440 = 8.6640 fF` | `1.4737 %` |
| B | `s_eff = 1.9 − 0.025 = 1.875`; `2.0·1.875² + 0.19·4·1.875`; `2.8/1.875` | `7.03125 + 1.42500 = 8.45625 fF` | `1.4933 %` |
| C | `s_eff = 1.9 + 0.15 = 2.05`; `2.0·2.05²`; `0.47/2.05` | `8.4050 fF` | `0.2293 %` |

So the capacitance gap and the mismatch gap have different causes.

- **Capacitance.** B is `2.40 %` below A and C is `2.99 %` below A, because A
  omits the edge term. B and C differ by `0.61 %`: the two cards agree with
  each other at this size, and only the hand model stands apart.
- **Mismatch.** A and B differ by `1.3 %` (the edge term again). C's mismatch
  constant is `5.96×` smaller (`0.47` against `2.8 %·µm`), so its `σ_u` at
  this plate is `6.5×` smaller. The two are different constants in two model
  generations; no geometry term explains that ratio.

## 4. Side corrections and capacitor corners

Each card carries its own corners, and they are not the same corners.

**Combined card.** Only the capacitor section enters the card: `tt`, `ss`,
`ff`, `sf`, `fs` and their `_mm` twins all include `parameters_cap_nom.spice`;
`hl` and `ll` include `parameters_cap_low.spice`; `lh` and `hh` include
`parameters_cap_high.spice`. `sim/pdk.json`'s `process_corners` list names only
`tt/ss/ff/sf/fs`, so every "corner" of the default harness grid sits on the
nominal capacitor section.

| section(s) | `s_eff` | `C_u` | vs nominal | `σ_u` |
|---|---|---|---|---|
| `tt` (and every MOS corner) | `2.050 µm` | `8.4050 fF` | — | `0.2293 %` |
| `hl`, `ll` (cap low) | `1.955 µm` | `6.8032 fF` | `−19.1 %` | `0.2404 %` |
| `lh`, `hh` (cap high) | `2.145 µm` | `10.2603 fF` | `+22.1 %` | `0.2191 %` |

**Legacy card.** Its corners are the five resistor/capacitor files, and a
capacitor corner moves three things at once: `camimc`, `cpmimc` and `tol_m3`
(the last follows the resistor corner as well as the capacitor corner).

| section | corner file | `camimc` | `cpmimc` | `tol_m3` | `s_eff` | `C_u` | vs typical | `σ_u` |
|---|---|---|---|---|---|---|---|---|
| `lh` | `res_low__cap_high` | `2.231 fF/µm²` | `0.35 fF/µm` | `+0.065 µm` | `1.9400 µm` | `11.1126 fF` | `+31.4 %` | `1.4433 %` |
| `ll` | `res_low__cap_low` | `1.778 fF/µm²` | `0.03 fF/µm` | `+0.0455 µm` | `1.9205 µm` | `6.7883 fF` | `−19.7 %` | `1.4580 %` |
| `tt` | `res_typical__cap_typical` | `2.00 fF/µm²` | `0.19 fF/µm` | `0` | `1.8750 µm` | `8.4563 fF` | — | `1.4933 %` |
| `hh` | `res_high__cap_high` | `2.231 fF/µm²` | `0.35 fF/µm` | `−0.0455 µm` | `1.8295 µm` | `10.0286 fF` | `+18.6 %` | `1.5305 %` |
| `hl` | `res_high__cap_low` | `1.778 fF/µm²` | `0.03 fF/µm` | `−0.065 µm` | `1.8100 µm` | `6.0421 fF` | `−28.5 %` | `1.5470 %` |

The combined card's `sw_cap_mim_ca` corner values are the legacy `camimc`
corner values rounded (`1.78` vs `1.778`, `2.23` vs `2.231 fF/µm²`); what
differs is where the edge goes — an explicit perimeter coefficient plus a
plate tolerance in the legacy card, one effective-side offset in the combined
card — which is why the corner spreads differ (`−19.1/+22.1 %` vs
`−28.5/+31.4 %`).

## 5. Simulator cross-check

`python3 spec/dr-030-support/calc.py --ngspice` loads each library section as
the harness does, instantiates the 1.9000 µm plate, and reads the capacitance
off a 1 kHz AC analysis (deterministic at the plain sections). At the `_mm`
sections it instantiates 512 unit plates in one run with `.option seed=1`
(bit-identical on re-run) and reports the sample standard deviation. Those
rows are a check that the simulator evaluates each card as §2 says; they are
not a yield record and mint nothing under `sim/`.

| library | section | `C_u`, card | `C_u`, ngspice | `σ_u`, card | `σ_u`, ngspice ± 1 s.e. |
|---|---|---|---|---|---|
| combined | `tt` / `tt_mm` | `8.4050 fF` | `8.4050 fF` | `0.2293 %` | `0.2346 ± 0.0073 %` |
| combined | `hl` / `hl_mm` | `6.8032 fF` | `6.8032 fF` | `0.2404 %` | `0.2460 ± 0.0077 %` |
| combined | `lh` / `lh_mm` | `10.2603 fF` | `10.2603 fF` | `0.2191 %` | `0.2242 ± 0.0070 %` |
| legacy | `tt` / `tt_mm` | `8.4563 fF` | `8.4562 fF` | `1.4933 %` | `1.4948 ± 0.0468 %` |
| legacy | `ll` / `ll_mm` | `6.7883 fF` | `6.7883 fF` | `1.4580 %` | `1.4594 ± 0.0457 %` |
| legacy | `hh` / `hh_mm` | `10.0286 fF` | `10.0286 fF` | `1.5305 %` | `1.5320 ± 0.0479 %` |
| legacy | `lh` / `lh_mm` | `11.1126 fF` | `11.1126 fF` | `1.4433 %` | `1.4447 ± 0.0452 %` |
| legacy | `hl` / `hl_mm` | `6.0421 fF` | `6.0421 fF` | `1.5470 %` | `1.5485 ± 0.0484 %` |

Committed records agree with card C where they measured it:

- `sim/cdac-bit-trial-settling/records/20261121-092027-7bf45b81.md` (and
  `20261123-000415-d1ce38af.md`), at `f6eeac7` / ngspice-47: unit-cap ramp
  probe `1.9000 µm → 8.405 fF`, `3.3000 µm → 23.805 fF`. The second figure is
  `2.0·(3.3 + 0.15)²`, so the `+0.15 µm` edge term is what the simulator
  applied, at a second plate size.
- `sim/top-plate-cpar/records/20261101-183325-60421e38.md`: `C_u` `8.405 fF`
  at all nine PVT points, `6.803 fF` at `ll`/`hl`, `10.260 fF` at `hh`/`lh`,
  requested as `klt sim` process tokens against
  `models/lib = libs.tech/combined/sky130.lib.spice`. That record executed on
  `c6d73a3` with ngspice-46, so its agreement with the table above is across
  two open_pdks revisions and two simulator majors, not within one. At
  `f6eeac7` the combined card file hashes to
  `c31dc25abbb8948f2cbc0173e2dcd6eeaabb621d8d3aa7f017c15a89486293df`, the
  value DR-028 (PR #1121) reports for the `c6d73a3` copy.

No committed record measured card B.

## 6. Feeding DR-003 Item 3's DNL sizing budget

DR-003 Item 3 (`spec/dr-003-support/calc.py`) sizes the unit capacitor in
differential LSB from one quantity, the fractional unit mismatch `σ_u`:

```
M = 2^(N-1) = 512 units per side
sigma(DNL) = sqrt(M - 1) * sigma_u = 22.605 * sigma_u      LSB, 1 sigma
sigma(gain error) = sqrt(2*M) * sigma_u = 32 * sigma_u     LSB, 1 sigma
criterion (former DRAFT row): 3 sigma(DNL) <= 1 LSB  =>  sigma_u <= 1.4746 %
criterion (DR-007 candidate):  3 sigma(DNL) <= 2 LSB  =>  sigma_u <= 2.9492 %
matching floor:  s_eff >= A_C / sigma_u,max
```

The card choice enters through `σ_u` and through nothing else. Under each
model, at the ratified plate:

| model / corner | `σ_u` | `3σ` DNL | `3σ` gain |
|---|---|---|---|
| A — DR-019 hand model | `1.4737 %` | `0.9994 LSB` | `1.4147 LSB` |
| B — legacy, typical | `1.4933 %` | `1.0127 LSB` | `1.4336 LSB` |
| B — legacy, `lh` (smallest `σ_u`) | `1.4433 %` | `0.9788 LSB` | `1.3856 LSB` |
| B — legacy, `hl` (largest `σ_u`) | `1.5470 %` | `1.0491 LSB` | `1.4851 LSB` |
| C — combined, `tt_mm` | `0.2293 %` | `0.1555 LSB` | `0.2201 LSB` |
| C — combined, `hl_mm` | `0.2404 %` | `0.1630 LSB` | `0.2308 LSB` |
| C — combined, `lh_mm` | `0.2191 %` | `0.1486 LSB` | `0.2103 LSB` |

Inverting the floor, per coefficient:

| criterion | `σ_u,max` | `s_eff,min` at `2.8 %·µm` | drawn side (nominal / worst r+c corner) | at `0.47 %·µm` | drawn side (nominal / worst section) |
|---|---|---|---|---|---|
| `3σ ≤ 1 LSB` | `1.4746 %` | `1.8988 µm` | `1.925 / 1.990 µm` | `0.3187 µm` | `0.170 / 0.265 µm` |
| `3σ ≤ 2 LSB` | `2.9492 %` | `0.9494 µm` | `0.975 / 1.040 µm` | `0.1594 µm` | `0.010 / 0.105 µm` |

The combined card's two-LSB entry is formal: it is far below the plate sizes
this design uses, and the card declares no minimum, so that row says only
that mismatch would not be the binding constraint.

Three things follow.

1. **"Matching-limited" is a statement about the coefficient, not the plate.**
   The same 1.9000 µm plate is at the `1 LSB` floor under `2.8 %·µm` at the
   drawn side, and `6.43×` above it in effective side under `0.47 %·µm`.
2. **DR-019's "at the floor" holds at the drawn side only.** With the legacy
   card's own `m3_dw`, the plate's effective side is `0.99×` the floor at the
   typical corner (`1.0127 LSB` at `3σ`) and `0.95×` at `res_high__cap_low`
   (`1.0491 LSB`). Against the former `≤ ±1 LSB` row that is a `1.3–4.9 %`
   shortfall; against DR-007's `≤ ±2.0 LSB` candidate it is at least `1.9×`
   inside.
3. **A simulation cannot check the sizing margin.** Every deck measures card
   C. With bit weights written so that the card's `mult` averages them
   (DR-028's `mult=W m=W` convention), the card's own `σ_u` puts the
   mismatch-driven `3σ` DNL of this plate at `0.15–0.16 LSB`, whatever a
   `2.8 %·µm` budget says. The two numbers answer different questions — what
   the shipped card does, and what the more pessimistic card would require —
   and neither may be read as the other.

The kT/C floor does not bind under any of them: DR-003's formula gives
`C_u,min = 0.02085 fF` (`ENOB > 9.0`, `125 °C`), so the margin is `416×` at
A, `406×` at B, `403×` at C nominal and `326×` at C's cap-low corner.

Two reproduction notes on DR-019's own figures. It prints
`sigma(DNL)_3sigma = 22.605 * sigma_u = 0.3333 LSB`; `22.605·σ_u` is the
`1σ` value under DR-003's convention (`σ(DNL) ≤ ⅓ LSB` at `1σ`, `1 LSB` at
`3σ`), which is the `0.9994 LSB` row above. It prints `1.4191 LSB` for the
`3σ` gain figure; `3·32·1.4737 % = 1.4147 LSB`. DR-022's `1.42 LSB` row quotes
the DR-003 figure at its own three-figure precision and is unaffected by the
second note.

## 7. What is verified, and what is not

**Verified, against the pinned tree and the simulator:**

- Both cards' equations, constants and closures as quoted in §2, by reading
  the files at `f6eeac7` and by loading each library section in ngspice-47.
- All three headline figures of §1, by arithmetic from parsed coefficients
  and by simulator evaluation (§3, §5).
- The capacitor-corner tables of §4, by simulator evaluation at every listed
  section (§5).
- That every committed deck that instantiates the MiM capacitor loaded card
  C, and that none names a mismatch section other than `tt_mm` (§2.3).

**Not verified:**

- **Which mismatch constant reflects the physical plate.** The two cards
  disagree by `5.96×` and nothing in the pinned tree or in this repo's
  evidence says which one silicon behaves like. The combined constant carries
  a comment naming a measurement method ("CBCM data"); the legacy constant
  carries none. A comment is not a datasheet.
- **The legacy card at the superseded pin.** `c6d73a3` is not installed here;
  only the combined card's byte-identity across the two pins is supported (§5),
  and half of that support is DR-028's statement.
- **Mismatch on the full deck at the capacitor sections.** The `_mm` rows of
  §5 are 512 isolated unit plates per section, one seed. No tracked deck or
  request samples `hl_mm`, `lh_mm`, `ll_mm` or `hh_mm`.
- **Card B's series resistance.** `r1 = rm3·lc/wc` and `r2 = rcvia3/num_contacts`
  were loaded but not measured; nothing here says what plate resistance
  either card implies for settling.
- **The drawn-side hand model outside `spec/`.** `layout/cdac-array/bin/cdac_layout.py`
  (`CAP_UNIT_F`), `layout/sar-adc-top/bin/build_layout.py` (`DECAP_UNIT_C_F`)
  and `layout/sar-adc-top/bin/generate-lvs-reference.py`
  (`MIM_AREA_F_PER_UM2`) carry the same two legacy coefficients at the drawn
  side, and the first two say in their own comments that the `klt extract`
  sky130 deck applies the same area-plus-perimeter formula. Those consumers
  were read, not re-run.
