#!/usr/bin/env bash
# layout/top-glue/bin/run-flow.sh -- place-and-route the SAR ADC's top-level
# standard-cell glue bank (the 33 `sky130_fd_sc_hd` instances
# design/sar_adc_top.spice adds at the integration level, inside no sub-block
# -- see netlist/top_glue.v's header) and run it through DRC/LVS, recording a
# timestamped, append-only report under
# layout/top-glue/reports/<record-id>/, mirroring
# layout/sar-sequencer/reports/'s own convention (see layout/README.md).
#
# Usage:
#   layout/bin/setup-venv.sh              # once, or after bumping requirements.txt
#   source sim/env.sh                     # exports PDK_ROOT/PDK
#   layout/top-glue/bin/run-flow.sh       # ~2 minutes
#
# Requires: layout/.venv (see setup-venv.sh), a resolvable sky130A PDK
# install (same pin as sim/pdk.json), and an `openroad` binary on $PATH
# (`klt place-and-route` invokes it as a subprocess -- see
# docs/environment-setup.md).
#
# Flow (identical shape to the removed (issue #782) superseded
# layout/seln-inverters flow, with ONE step added at the front):
#   0. check-schematic-parity.py -- HARD GATE, and the whole reason this
#      block exists. Asserts netlist/top_glue.v is instance-for-instance,
#      net-for-net identical to design/sar_adc_top.spice's own top-level
#      sky130_fd_sc_hd instance lines. `klt lvs` below CANNOT establish this:
#      its reference is generated from the same netlist the layout is built
#      from, so the compare is self-consistent rather than checked against
#      the schematic -- which is exactly how issue #56's DR-008-superseded
#      glue survived two weeks of clean DRC/LVS runs (issue #387).
#   1. `klt place-and-route` (OpenROAD)
#   2. `klt drc --deck sky130`
#   3. post-route netlist dump (OpenROAD `write_verilog`)
#   4. generate-lvs-reference.py (flatten against the PDK's own CDL)
#   5. `klt extract --def-pins`
#   6. `klt lvs`
#   7. record.md
# Steps 1-7 are _flow_common.sh's run_pnr_drc_lvs_flow, shared with the
# sar-sequencer and seln-inverters flow scripts (#647). Step 0 is this
# block's own and runs the checker twice, in this order:
#   0a. the gate itself, BEFORE the record directory is created -- a
#       drifted netlist must not mint a record at all. Its output is
#       captured and printed here, and IS the record's pre-route evidence;
#   0b. that captured 0a output opening the record's schematic-parity.txt,
#       via the shared flow's FLOW_PRE_ROUTE_HOOK -- a copy, not a second
#       run, so the gate that licensed the record and the record's own
#       evidence are one execution (#1285);
#   0c. a post-route run against the routed netlist, appending to the same
#       file via FLOW_POST_ROUTE_HOOK -- proving the router did not add,
#       drop or rename an instance on the way to the GDS the LVS reference
#       is generated from.
#
# Exit codes: 0 on success; 1 if the schematic-parity gate fails or
# place-and-route fails. DRC/LVS verdicts are recorded from their own JSON
# envelopes by render-record.py, never asserted from an exit code (matching
# every other flow in this directory).
set -euo pipefail

BLOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_DIR="$(cd "$BLOCK_DIR/.." && pwd)"
TOP=top_glue

source "$LAYOUT_DIR/bin/_flow_common.sh"

# Sets REPO_ROOT/KLT/PDK_VARIANT, exports PDK, gates on the venv and the PDK.
flow_init "$BLOCK_DIR"

if ! command -v openroad >/dev/null 2>&1; then
  echo "run-flow.sh: no 'openroad' binary on \$PATH -- see docs/environment-setup.md" >&2
  exit 1
fi

# --- 0a. Schematic parity: the independent anchor (issue #387) ---------------
# Deliberately BEFORE the record directory is created: a netlist that has
# drifted from the schematic must not mint a record at all, so no future
# reader can cite a DRC/LVS verdict over geometry built from the wrong
# topology. Captured once (#1285): printed here, and copied into the record
# by the pre-route hook below, so the gate that licensed the record and the
# record's pre-route evidence are one execution rather than two.
PARITY_LOG="$(mktemp)"
trap 'rm -f "$PARITY_LOG"' EXIT
set +e
python3 "$BLOCK_DIR/bin/check-schematic-parity.py" > "$PARITY_LOG" 2>&1
parity_status=$?
set -e
cat "$PARITY_LOG"
if [[ "$parity_status" -ne 0 ]]; then
  echo "run-flow.sh: schematic parity FAILED -- refusing to mint a record" >&2
  exit 1
fi

# --- 0b/0c. The gate's in-record evidence, as flow hooks --------------------
# (the hooks see the shared flow's OUT_DIR once the record exists). Only the
# routed netlist is checked again; the committed netlist is not.
flow_parity_pre_route() {
  cp "$PARITY_LOG" "$OUT_DIR/schematic-parity.txt"
}
flow_parity_post_route() {
  python3 "$BLOCK_DIR/bin/check-schematic-parity.py" \
    --netlist "$OUT_DIR/${TOP}_post_route.v" \
    >> "$OUT_DIR/schematic-parity.txt" 2>&1
}
FLOW_PRE_ROUTE_HOOK=flow_parity_pre_route
FLOW_POST_ROUTE_HOOK=flow_parity_post_route

run_pnr_drc_lvs_flow "$BLOCK_DIR" "$REPO_ROOT" "$KLT" "$PDK_VARIANT" "$TOP"
