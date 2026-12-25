#!/usr/bin/env bash
# layout/bin/test_flow_common.sh -- self-test for layout/bin/_flow_common.sh's
# shared flow helpers (issues #915 and #1161).
#
#   layout/bin/test_flow_common.sh
#
# Needs no PDK, no `klt` and no layout/.venv: it builds a throwaway block tree
# with stub `klt`/render-record.py executables, so it runs in the always-on
# headless `checks` CI job rather than only in a PDK-gated layout flow.
#
# What it is for. The per-block flow equivalence of the #915 factoring was
# demonstrated by re-running all eight `layout/*/bin/run-flow.sh` flows and
# diffing the records (see that issue's PR), but a PASSING flow run cannot
# exercise three things the helpers are responsible for:
#
#   1. the FAILED-verdict path of `finish_record` -- the stderr line and the
#      non-zero exit a flow takes when render-record.py rejects a verdict.
#      Before #915 two of the four callers carrying that tail printed `done.`
#      and exited non-zero, which read as a pass; the uniform branch now lives
#      in one place, so it is checked here once for all of them.
#   2. `flow_caller_name`'s whole reason to exist -- that an error raised
#      through a nested helper (`flow_init` -> `require_klt`) still names the
#      `run-flow.sh` the operator invoked, not `_flow_common.sh`.
#   3. the violation path of `drc_blocks_fanout` -- `klt drc` exits 3 when it
#      finds violations, a normal documented outcome each fanout invocation
#      must survive (`|| true`), and only a violation-bearing run reaches
#      that path (#940).
#
# The #1161 stage helpers (draw_and_compose_route, run_drc_fixture,
# run_lvs_case) hoist blocks that were copy-pasted across the five composed
# block flows precisely so that their guards could be reached here, once for
# every caller:
#
#   4. the missing-GDS guard of `draw_and_compose_route` -- a `klt
#      gen-compose` that ran but wrote no composed GDS must exit 1 naming the
#      caller, dump compose.json to stderr, and still move reports/LATEST. No
#      passing flow ever reaches it.
#   5. the `|| true` of `run_drc_fixture` and `run_lvs_case` -- a DRC fixture
#      exists to violate (exit 3) and a `broken` reference exists to mismatch
#      (exit 3), and the caller must run on past both.
#   6. the request JSON `run_lvs_case` emits -- one schema for every caller,
#      for the empty and the suffixed variants and for both
#      `combine_devices` settings, so no caller can drift a field.
#
# Each assertion that has a meaningful opposite is run against both arms (a
# failing AND a passing render-record.py; an absent AND a present `klt`; a
# violating AND a clean `klt drc`), matching this repo's negative-control
# discipline for the flows themselves.
set -euo pipefail

LAYOUT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && cd .. && pwd)"
PROG="$(basename "${BASH_SOURCE[0]}")"

FAILURES=0
CHECKS=0

ok() {
  CHECKS=$((CHECKS + 1))
  echo "$PROG: ok -- $1"
}

fail() {
  CHECKS=$((CHECKS + 1))
  FAILURES=$((FAILURES + 1))
  echo "$PROG: FAIL -- $1" >&2
  echo "    expected: $2" >&2
  echo "    actual:   $3" >&2
}

expect_eq() {
  local what="$1" want="$2" got="$3"
  if [[ "$want" == "$got" ]]; then ok "$what"; else fail "$what" "$want" "$got"; fi
}

expect_contains() {
  local what="$1" needle="$2" haystack="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    ok "$what"
  else
    fail "$what" "output containing '$needle'" "$haystack"
  fi
}

# json_get <file> <dotted-key> -- echo the value at <dotted-key> in the JSON
# document <file>, re-serialized by python's json module (so a boolean prints
# as true/false and a string keeps its quotes), or `null` when absent.
json_get() {
  python3 -c '
import json, sys
node = json.load(open(sys.argv[1]))
for part in sys.argv[2].split("."):
    node = node.get(part) if isinstance(node, dict) else None
print(json.dumps(node))
' "$1" "$2"
}

# expect_json_eq <what> <want-json> <file> <dotted-key> -- like expect_eq, but
# the value at <dotted-key> is compared to <want-json> as a PARSED object:
# key order and whitespace in the heredoc under test are not the contract, the
# fields (and the absence of extra ones) are.
expect_json_eq() {
  local what="$1" want="$2" got
  got="$(json_get "$3" "$4" 2>/dev/null)"
  if python3 -c 'import json, sys; sys.exit(0 if json.loads(sys.argv[1]) == json.loads(sys.argv[2]) else 1)' \
    "$want" "$got" 2>/dev/null; then
    ok "$what"
  else
    fail "$what" "$want" "$got"
  fi
}

# --- A throwaway block tree ---------------------------------------------------
# Mirrors the real layout/<block>/ shape closely enough for the helpers:
#   $T/layout/bin/_flow_common.sh   the file under test (copied, not sourced
#                                   in place, so $LAYOUT_DIR resolution is
#                                   exercised against the fake tree)
#   $T/layout/.venv/bin/klt         stub: records its argv, answers `pdk find`
#   $T/layout/testblock/bin/        stub render-record.py + the test callers
#   $T/layout/stageblock/           a second block whose run-flow.sh drives the
#                                   #1161 stage helpers, with its own stub
#                                   render-record.py, DRC fixture and references
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

mkdir -p "$T/layout/bin" "$T/layout/.venv/bin" \
         "$T/layout/testblock/bin" "$T/layout/testblock/reports" \
         "$T/layout/stageblock/bin" "$T/layout/stageblock/drc"
cp "$LAYOUT_DIR/bin/_flow_common.sh" "$T/layout/bin/_flow_common.sh"
# `new_record_id` shells out to `git -C <repo-root> rev-parse --short HEAD`,
# so the fake tree needs to be a repo with one commit.
git -C "$T" init -q
git -C "$T" -c user.email=t@t -c user.name=t commit -q --allow-empty -m t

BLOCK="$T/layout/testblock"

cat > "$T/layout/.venv/bin/klt" <<'EOF'
#!/usr/bin/env bash
# Stub klt. `pdk find` succeeds; `report` writes nothing of consequence. Every
# call is appended to $KLT_CALLS. `drc` emits a recognisable envelope first,
# then exits 3 when the block id contains `dirty` or names a DRC negative-
# control `fixture` (which exists to violate): violations are a normal
# documented `klt drc` outcome, and the real `klt drc --format json` writes
# its envelope to stdout even on that exit (#940).
#
# The stage verbs the #1161 helpers drive are modelled just far enough for
# their file side effects: `draw` creates its `-o` target, `gen-compose`
# writes ${COMPOSE_TOP:-gen_compose_0}.gds unless COMPOSE_OMIT_GDS is set
# (the "ran, but produced no composed GDS" arm), and `lvs` exits 3 on a
# request whose name contains `broken` -- a mismatch against a negative-
# control reference, the outcome every flow's `|| true` exists to survive.
[[ -n "${KLT_CALLS:-}" ]] && printf '%s\n' "$*" >> "$KLT_CALLS"
case "$1" in
  "pdk") exit 0 ;;
  "drc")
    echo "{\"stub_drc\": \"$2\"}"
    case "$(basename "$2" .gds)" in *dirty*|*fixture*) exit 3 ;; esac
    ;;
  "draw")
    out=""
    while [[ $# -gt 0 ]]; do
      if [[ "$1" == "-o" ]]; then shift; out="$1"; fi
      shift
    done
    [[ -n "$out" ]] && : > "$out"
    echo "{\"stub_draw\": \"$out\"}"
    ;;
  "gen-compose")
    [[ -z "${COMPOSE_OMIT_GDS:-}" ]] && : > "${COMPOSE_TOP:-gen_compose_0}.gds"
    echo "{\"stub_compose\": \"${COMPOSE_TOP:-gen_compose_0}\"}"
    ;;
  "lvs")
    echo "{\"stub_lvs\": \"$2\"}"
    case "$2" in *broken*) exit 3 ;; esac
    ;;
  *) : ;;
esac
EOF
chmod +x "$T/layout/.venv/bin/klt"

# render-record.py's exit code is what finish_record propagates. $RR_EXIT
# selects the arm.
cat > "$BLOCK/bin/render-record.py" <<'EOF'
import os, sys
print("stub record.md")
sys.exit(int(os.environ.get("RR_EXIT", "0")))
EOF

# --- The test callers ---------------------------------------------------------
# Separate scripts, not functions, because flow_caller_name's contract is
# about the bash call stack's FILE names: the whole point is that these are
# named run-flow.sh, so a correct error message says "run-flow.sh:".
cat > "$BLOCK/bin/run-flow.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
BLOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_DIR="$(cd "$BLOCK_DIR/.." && pwd)"
source "$LAYOUT_DIR/bin/_flow_common.sh"
flow_init "$BLOCK_DIR" "${KLT_OVERRIDE:-}"
echo "KLT=$KLT"
echo "PDK=$PDK"
echo "PDK_VARIANT=$PDK_VARIANT"
echo "REPO_ROOT=$REPO_ROOT"
echo "LAYOUT_DIR=$LAYOUT_DIR"
flow_begin_record "$BLOCK_DIR"
echo "RECORD_ID=$RECORD_ID"
echo "OUT_DIR=$OUT_DIR"
# The block list is environment-selectable so one caller serves both fanout
# arms: unset it is the clean arm, a list naming a `dirty` block drives the
# stub's exit-3 violation arm (see the stub above).
BLOCKS=(${FANOUT_BLOCKS:-alpha beta})
drc_blocks_fanout "$OUT_DIR" "${BLOCKS[@]}"
: > "$OUT_DIR/drc.json"
: > "$OUT_DIR/lvs.json"
finish_record "$BLOCK_DIR" "$OUT_DIR" "$RECORD_ID"
echo "UNREACHABLE: finish_record returned instead of exiting"
EOF
chmod +x "$BLOCK/bin/run-flow.sh"

# A second caller that only calls require_klt DIRECTLY, the shape the three
# flow scripts #915 left unconverted (run-trivial-cell-flow.sh, run-erc.sh,
# probe-hierarchical-lvs.sh) still use.
cat > "$BLOCK/bin/run-direct.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
BLOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_DIR="$(cd "$BLOCK_DIR/.." && pwd)"
source "$LAYOUT_DIR/bin/_flow_common.sh"
require_klt "${KLT_PATH:-$LAYOUT_DIR/.venv/bin/klt}"
echo "require_klt accepted"
EOF
chmod +x "$BLOCK/bin/run-direct.sh"

# The #1161 stage helpers, in the order a composed block flow runs them: the
# shared draw + gen-compose + composed-GDS guard, the DRC negative-control
# fixture, and one LVS case. Named run-flow.sh for the same reason as above:
# the missing-GDS guard's stderr line must name the calling script. Arms are
# environment-selected: COMPOSE_OMIT_GDS drives the missing-GDS guard,
# ROUTE_CELL_OVERRIDE the custom-cell-name arm (unset = the default ROUTE),
# and LVS_SUFFIX/LVS_COMBINE pick the LVS variant -- an empty suffix is the
# known-good reference, `.broken-device` makes the stub `klt lvs` exit 3.
SBLOCK="$T/layout/stageblock"
cp "$BLOCK/bin/render-record.py" "$SBLOCK/bin/render-record.py"
echo '{"stub_fixture": "nwell_rules_fixture"}' > "$SBLOCK/drc/nwell_rules_fixture.json"
echo "stub good reference" > "$SBLOCK/reference.spice"
echo "stub corrupted reference" > "$SBLOCK/reference.broken-device.spice"
cat > "$SBLOCK/bin/run-flow.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
BLOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_DIR="$(cd "$BLOCK_DIR/.." && pwd)"
source "$LAYOUT_DIR/bin/_flow_common.sh"
flow_init "$BLOCK_DIR"
flow_begin_record "$BLOCK_DIR"
echo "RECORD_ID=$RECORD_ID"
echo "OUT_DIR=$OUT_DIR"
TOP=gen_compose_0
# build_layout.py's job in a real flow: the two requests the helpers consume.
: > "$OUT_DIR/draw.request.json"
: > "$OUT_DIR/compose.request.json"
# NO_ERREXIT turns `set -e` off around the draw/compose helper: under the real
# callers' errexit a bare `return 1` from the helper would end the script just
# as an `exit 1` does, so only with errexit off does the script ending prove
# the guard itself is terminal.
stage_draw_compose() {
  if [[ -n "${NO_ERREXIT:-}" ]]; then set +e; fi
  # Unquoted on purpose: unset, this expands to no fourth argument at all, so
  # the helper's default cell name applies.
  draw_and_compose_route "$BLOCK_DIR" "$TOP" composed.gds ${ROUTE_CELL_OVERRIDE:-}
  set -e
}
stage_draw_compose
echo "AFTER_COMPOSE"
run_drc_fixture "$BLOCK_DIR/drc/nwell_rules_fixture.json" NWELL_RULES_FIXTURE drc.fixture.json
echo "AFTER_FIXTURE"
# Reference preparation stays in the caller, as in every real flow.
cp "$BLOCK_DIR/reference${LVS_SUFFIX:-}.spice" "$OUT_DIR/reference${LVS_SUFFIX:-}.spice"
run_lvs_case "${LVS_SUFFIX:-}" composed.gds "$TOP" composed "$LVS_COMBINE"
echo "AFTER_LVS"
# A placeholder for the composed layout's own DRC envelope, which no stage
# helper here produces but finish_record's `klt report` names. lvs.json gets
# no such placeholder: for the empty suffix it IS the envelope under test.
: > "$OUT_DIR/drc.json"
finish_record "$BLOCK_DIR" "$OUT_DIR" "$RECORD_ID"
echo "UNREACHABLE: finish_record returned instead of exiting"
EOF
chmod +x "$SBLOCK/bin/run-flow.sh"

echo "$PROG: block tree at $T"

# --- 1. flow_init: defaults, and the gates it runs ---------------------------
out="$(cd / && KLT_CALLS="$T/calls.txt" "$BLOCK/bin/run-flow.sh" 2>"$T/err.txt")" || true
expect_contains "flow_init defaults KLT to the pinned .venv/bin/klt" \
  "KLT=$T/layout/.venv/bin/klt" "$out"
expect_contains "flow_init derives LAYOUT_DIR from the block dir" \
  "LAYOUT_DIR=$T/layout" "$out"
expect_contains "flow_init derives REPO_ROOT one level above LAYOUT_DIR" \
  "REPO_ROOT=$T" "$out"
expect_contains "flow_init sets PDK_VARIANT=sky130A" "PDK_VARIANT=sky130A" "$out"
expect_contains "flow_init exports PDK=sky130A" "PDK=sky130A" "$out"

# The one thing a stray environment must NOT be able to do: retarget the flow.
out_stray="$(cd / && PDK=gf180mcuD KLT="/nonexistent/ambient/klt" \
  "$BLOCK/bin/run-flow.sh" 2>"$T/err-stray.txt")" || true
expect_contains "flow_init overrides a stray \$PDK from a sibling install" \
  "PDK=sky130A" "$out_stray"
expect_contains "flow_init ignores an ambient \$KLT (override is an argument)" \
  "KLT=$T/layout/.venv/bin/klt" "$out_stray"

# ...while an explicitly passed override IS honoured (sar-adc-top's
# $SAR_ADC_TOP_KLT path).
cp "$T/layout/.venv/bin/klt" "$T/other-klt"
out_override="$(cd / && KLT_OVERRIDE="$T/other-klt" "$BLOCK/bin/run-flow.sh" \
  2>"$T/err-override.txt")" || true
expect_contains "flow_init honours an explicit klt override argument" \
  "KLT=$T/other-klt" "$out_override"

# --- 2. flow_caller_name: error prefixes name the caller, not this file ------
# Through the nested path (flow_init -> require_klt), which is the regression
# flow_caller_name exists to prevent.
set +e
err_nested="$(cd / && KLT_OVERRIDE="/nonexistent/klt" "$BLOCK/bin/run-flow.sh" 2>&1 >/dev/null)"
rc_nested=$?
set -e
expect_eq "a missing klt reached through flow_init exits 1" "1" "$rc_nested"
expect_contains "nested require_klt failure names run-flow.sh" \
  "run-flow.sh: /nonexistent/klt not found" "$err_nested"
if [[ "$err_nested" == *"_flow_common.sh:"* ]]; then
  fail "nested require_klt failure must not name _flow_common.sh" \
    "no '_flow_common.sh:' prefix" "$err_nested"
else
  ok "nested require_klt failure does not name _flow_common.sh"
fi

# And through the direct path the unconverted callers still use.
set +e
err_direct="$(cd / && KLT_PATH="/nonexistent/klt" "$BLOCK/bin/run-direct.sh" 2>&1 >/dev/null)"
rc_direct=$?
set -e
expect_eq "a missing klt reached directly exits 1" "1" "$rc_direct"
expect_contains "direct require_klt failure names run-direct.sh" \
  "run-direct.sh: /nonexistent/klt not found" "$err_direct"

# Positive control for the same gate: a present klt is accepted.
out_direct="$(cd / && "$BLOCK/bin/run-direct.sh")"
expect_contains "a present klt is accepted by require_klt" \
  "require_klt accepted" "$out_direct"

# --- 3. flow_begin_record ----------------------------------------------------
record_id="$(printf '%s\n' "$out" | sed -n 's/^RECORD_ID=//p')"
out_dir="$(printf '%s\n' "$out" | sed -n 's/^OUT_DIR=//p')"
if [[ "$record_id" =~ ^[0-9]{8}-[0-9]{6}-[0-9a-f]+$ ]]; then
  ok "flow_begin_record mints a <UTC-timestamp>-<short-sha> record id"
else
  fail "flow_begin_record mints a <UTC-timestamp>-<short-sha> record id" \
    "YYYYmmdd-HHMMSS-<sha>" "$record_id"
fi
expect_eq "flow_begin_record puts OUT_DIR under the block's reports/" \
  "$BLOCK/reports/$record_id" "$out_dir"
if [[ -d "$out_dir" ]]; then
  ok "flow_begin_record creates OUT_DIR"
else
  fail "flow_begin_record creates OUT_DIR" "a directory at $out_dir" "absent"
fi
expect_contains "flow_begin_record announces the record, prefixed by the caller" \
  "run-flow.sh: record $record_id -> $out_dir" "$out"

# --- 4. drc_blocks_fanout ----------------------------------------------------
fanout="$(cat "$out_dir/drc.blocks.json")"
# The `,` sits on its own line because each `klt drc --format json` stdout
# ends with a newline and the separator is prepended to the NEXT entry. That
# is the shape every committed layout/*/reports/*/drc.blocks.json already has
# (e.g. the separator lines in layout/comparator/'s own records), so it is
# pinned here rather than tidied: this test exists to hold the hoisted helper
# to the inline block's byte-for-byte output, not to improve on it.
expect_eq "drc_blocks_fanout writes one envelope keyed by block id" \
  '{
  "alpha": {"stub_drc": "'"$out_dir"'/alpha.gds"}
,
  "beta": {"stub_drc": "'"$out_dir"'/beta.gds"}
}' "$fanout"
if python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$out_dir/drc.blocks.json"; then
  ok "drc_blocks_fanout's envelope is valid JSON"
else
  fail "drc_blocks_fanout's envelope is valid JSON" "parseable" "parse error"
fi
expect_contains "drc_blocks_fanout invokes the deck the flows record against" \
  "drc $out_dir/alpha.gds --deck sky130 --format json" "$(cat "$T/calls.txt")"

# --- 4b. drc_blocks_fanout: the violation arm ---------------------------------
# `klt drc` exits 3 on violations -- a normal documented outcome, which is why
# every fanout invocation is `|| true`-guarded: without the guard, `set -e`
# aborts the caller the first time a block has a violation, exactly the case
# the envelope exists to record (#940). A violation-bearing block is selected
# by block id (`dirty`), and each arm places it differently: first (so two
# entries must be written AFTER a violation), middle, last (so the closing
# brace must follow a violation with no trailing entry), and everywhere.
for arm in "dirty alpha beta" "alpha dirty beta" "alpha beta dirty" \
           "dirty1 dirty2 dirty3"; do
  set +e
  arm_out="$(cd / && FANOUT_BLOCKS="$arm" "$BLOCK/bin/run-flow.sh" \
    2>"$T/dirty-err.txt")"
  arm_rc=$?
  set -e
  arm_dir="$(printf '%s\n' "$arm_out" | sed -n 's/^OUT_DIR=//p')"
  expect_eq "a violating block does not abort the caller [$arm]" "0" "$arm_rc"
  expect_contains "the caller runs to completion past the fanout [$arm]" \
    "run-flow.sh: done. See $BLOCK/reports/" "$arm_out"
  for b in $arm; do
    expect_contains "the envelope still records $b's entry [$arm]" \
      "\"$b\": {\"stub_drc\": \"$arm_dir/$b.gds\"}" \
      "$(cat "$arm_dir/drc.blocks.json")"
  done
  if [[ "$(tail -n 1 "$arm_dir/drc.blocks.json")" == "}" ]]; then
    ok "the envelope still closes after the violation [$arm]"
  else
    fail "the envelope still closes after the violation [$arm]" \
      "a closing brace on the last line" \
      "$(tail -n 1 "$arm_dir/drc.blocks.json")"
  fi
  if python3 -c 'import json,sys; json.load(open(sys.argv[1]))' \
    "$arm_dir/drc.blocks.json"; then
    ok "the violation-bearing envelope is valid JSON [$arm]"
  else
    fail "the violation-bearing envelope is valid JSON [$arm]" \
      "parseable" "parse error"
  fi
done

# --- 5. finish_record: both arms --------------------------------------------
# PASS arm: "done.", exit 0, LATEST updated.
set +e
pass_out="$(cd / && RR_EXIT=0 "$BLOCK/bin/run-flow.sh" 2>"$T/pass-err.txt")"
pass_rc=$?
set -e
pass_record="$(printf '%s\n' "$pass_out" | sed -n 's/^RECORD_ID=//p')"
expect_eq "finish_record exits 0 when render-record.py accepts the verdicts" \
  "0" "$pass_rc"
expect_contains "finish_record reports done. on the passing arm" \
  "run-flow.sh: done. See $BLOCK/reports/$pass_record/record.md" "$pass_out"
expect_eq "finish_record points reports/LATEST at the new record" \
  "$pass_record" "$(cat "$BLOCK/reports/LATEST")"
if [[ -s "$BLOCK/reports/$pass_record/record.md" ]]; then
  ok "finish_record writes the record.md render-record.py produced"
else
  fail "finish_record writes the record.md render-record.py produced" \
    "non-empty record.md" "missing or empty"
fi
if [[ "$(cat "$T/pass-err.txt")" == *"VERDICTS FAILED"* ]]; then
  fail "finish_record is silent on stderr on the passing arm" \
    "no VERDICTS FAILED line" "$(cat "$T/pass-err.txt")"
else
  ok "finish_record is silent on stderr on the passing arm"
fi

# FAIL arm: the stderr line, a non-zero exit, and the record trail KEPT --
# the pointer must still move, because the record it just wrote is the
# evidence of why the verdict failed.
set +e
fail_out="$(cd / && RR_EXIT=3 "$BLOCK/bin/run-flow.sh" 2>"$T/fail-err.txt")"
fail_rc=$?
set -e
fail_record="$(printf '%s\n' "$fail_out" | sed -n 's/^RECORD_ID=//p')"
expect_eq "finish_record propagates render-record.py's own non-zero status" \
  "3" "$fail_rc"
expect_contains "finish_record reports VERDICTS FAILED on stderr" \
  "run-flow.sh: VERDICTS FAILED -- see $BLOCK/reports/$fail_record/record.md" \
  "$(cat "$T/fail-err.txt")"
if [[ "$fail_out" == *"done."* ]]; then
  fail "finish_record must not report done. on the failing arm" \
    "no 'done.' on stdout" "$fail_out"
else
  ok "finish_record does not report done. on the failing arm"
fi
expect_eq "finish_record still moves reports/LATEST on a failed verdict" \
  "$fail_record" "$(cat "$BLOCK/reports/LATEST")"
if [[ "$fail_out" == *"UNREACHABLE"* ]]; then
  fail "finish_record is terminal (exits, does not return)" \
    "no statement after finish_record runs" "$fail_out"
else
  ok "finish_record is terminal (exits, does not return)"
fi

# --- 6. The stage helpers' negative controls: the stub's own arms -----------
# "the caller survived exit 3" is only evidence if something really exited 3.
# Each arm the next two sections depend on is checked on the stub directly
# first: a gate nobody has watched fail is a gate nobody knows works.
mkdir "$T/stub-probe"
set +e
( cd "$T/stub-probe" && "$T/layout/.venv/bin/klt" drc nwell_rules_fixture.gds \
    --deck sky130 --format json ) >/dev/null 2>&1
stub_fixture_rc=$?
( cd "$T/stub-probe" && "$T/layout/.venv/bin/klt" drc clean.gds \
    --deck sky130 --format json ) >/dev/null 2>&1
stub_clean_rc=$?
( cd "$T/stub-probe" && "$T/layout/.venv/bin/klt" lvs lvs.broken-device.request.json \
    --format json ) >/dev/null 2>&1
stub_broken_rc=$?
( cd "$T/stub-probe" && "$T/layout/.venv/bin/klt" lvs lvs.request.json \
    --format json ) >/dev/null 2>&1
stub_good_rc=$?
( cd "$T/stub-probe" && COMPOSE_OMIT_GDS=1 "$T/layout/.venv/bin/klt" \
    gen-compose compose.request.json --format json ) >/dev/null 2>&1
stub_omit_rc=$?
set -e
expect_eq "the stub's klt drc exits 3 on a DRC fixture" "3" "$stub_fixture_rc"
expect_eq "the stub's klt drc exits 0 on a clean layout" "0" "$stub_clean_rc"
expect_eq "the stub's klt lvs exits 3 on a broken reference" "3" "$stub_broken_rc"
expect_eq "the stub's klt lvs exits 0 on the good reference" "0" "$stub_good_rc"
expect_eq "the stub's klt gen-compose exits 0 even when it omits the GDS" "0" "$stub_omit_rc"
if [[ -e "$T/stub-probe/gen_compose_0.gds" ]]; then
  fail "the stub's COMPOSE_OMIT_GDS arm writes no composed GDS" "absent" "present"
else
  ok "the stub's COMPOSE_OMIT_GDS arm writes no composed GDS"
fi
# Positive control for the same stub verb: without the variable, it writes one.
( cd "$T/stub-probe" && "$T/layout/.venv/bin/klt" \
    gen-compose compose.request.json --format json ) >/dev/null
if [[ -f "$T/stub-probe/gen_compose_0.gds" ]]; then
  ok "the stub's klt gen-compose writes the composed GDS by default"
else
  fail "the stub's klt gen-compose writes the composed GDS by default" "present" "absent"
fi

# --- 7. draw_and_compose_route and run_drc_fixture ---------------------------
# A fresh reports/ tree per run: record ids have one-second resolution, so two
# runs in the same second share an OUT_DIR, and a deliverable left behind by a
# passing run would make the failing arm's absence check below lie.
stage_run() {
  rm -rf "$SBLOCK/reports"
  : > "$T/stage-calls.txt"
  set +e
  STAGE_OUT="$(cd / && env "$@" KLT_CALLS="$T/stage-calls.txt" \
    "$SBLOCK/bin/run-flow.sh" 2>"$T/stage-err.txt")"
  STAGE_RC=$?
  set -e
}
stage_field() { printf '%s\n' "$STAGE_OUT" | sed -n "s/^$1=//p"; }

# PASS arm, default cell name. The whole call log is pinned: every `klt` verb
# the stage flow issues, in order, with its full argv -- which is the whole of
# what the three helpers do that a record can show.
stage_run LVS_SUFFIX="" LVS_COMBINE=true
a_dir="$(stage_field OUT_DIR)"
expect_eq "draw_and_compose_route lets the caller run to completion" "0" "$STAGE_RC"
expect_contains "the caller runs on past the helper" "AFTER_COMPOSE" "$STAGE_OUT"
expect_eq "every klt call the stage flow makes, in order, with its full argv" \
  "pdk find --pdk sky130A
draw --params draw.request.json --cell-name ROUTE -o route.gds --format json
gen-compose compose.request.json --format json
draw --params nwell_rules_fixture.json --cell-name NWELL_RULES_FIXTURE -o nwell_rules_fixture.gds --format json
drc nwell_rules_fixture.gds --deck sky130 --format json
lvs lvs.request.json --format json
report $a_dir/drc.json $a_dir/lvs.json --format github-summary" "$(cat "$T/stage-calls.txt")"
expect_eq "draw_and_compose_route captures the draw envelope in draw.json" \
  '{"stub_draw": "route.gds"}' "$(cat "$a_dir/draw.json")"
expect_eq "draw_and_compose_route captures the compose envelope in compose.json" \
  '{"stub_compose": "gen_compose_0"}' "$(cat "$a_dir/compose.json")"
if [[ -f "$a_dir/route.gds" ]]; then
  ok "draw_and_compose_route's draw writes its GDS into the record"
else
  fail "draw_and_compose_route's draw writes its GDS into the record" "present" "absent"
fi
if [[ -f "$a_dir/composed.gds" ]]; then
  ok "draw_and_compose_route renames the composed GDS to the deliverable"
else
  fail "draw_and_compose_route renames the composed GDS to the deliverable" \
    "a file at $a_dir/composed.gds" "absent"
fi
if [[ -e "$a_dir/gen_compose_0.gds" ]]; then
  fail "draw_and_compose_route MOVES the composed GDS (no gen_compose_0.gds is left)" \
    "absent" "present"
else
  ok "draw_and_compose_route MOVES the composed GDS (no gen_compose_0.gds is left)"
fi

if cmp -s "$SBLOCK/drc/nwell_rules_fixture.json" "$a_dir/nwell_rules_fixture.json"; then
  ok "run_drc_fixture copies the fixture into the record under its own stem, byte for byte"
else
  fail "run_drc_fixture copies the fixture into the record under its own stem, byte for byte" \
    "a copy of $SBLOCK/drc/nwell_rules_fixture.json" "absent or differs"
fi
expect_eq "run_drc_fixture captures the fixture's draw envelope in draw.fixture.json" \
  '{"stub_draw": "nwell_rules_fixture.gds"}' "$(cat "$a_dir/draw.fixture.json")"
expect_eq "run_drc_fixture writes the fixture's DRC envelope to the requested output name" \
  '{"stub_drc": "nwell_rules_fixture.gds"}' "$(cat "$a_dir/drc.fixture.json")"
expect_contains "the caller runs on past a fixture whose klt drc exited 3" \
  "AFTER_FIXTURE" "$STAGE_OUT"

# PASS arm, explicit cell name (sar-adc-top's SAR_ADC_TOP_ROUTE).
stage_run ROUTE_CELL_OVERRIDE=SAR_ADC_TOP_ROUTE LVS_SUFFIX="" LVS_COMBINE=true
expect_eq "draw_and_compose_route with an explicit cell name lets the caller complete" \
  "0" "$STAGE_RC"
expect_contains "draw_and_compose_route draws the routing cell under the explicit name" \
  "draw --params draw.request.json --cell-name SAR_ADC_TOP_ROUTE -o route.gds --format json" \
  "$(cat "$T/stage-calls.txt")"

# FAIL arm: gen-compose ran (exit 0, envelope written) but produced no composed
# GDS. reports/LATEST is seeded with a stale pointer first: record ids have
# one-second resolution, so without the seed "LATEST was updated" could be
# satisfied by an earlier run's identical id.
#
# Run in two contexts. Under errexit-on (what every real caller has) a bare
# `return 1` from the helper would end the script exactly as an `exit 1`
# does, so that run cannot tell the two apart; the errexit-off run
# (NO_ERREXIT, see the caller) is the one that establishes the guard is
# terminal by itself.
for context in errexit-on errexit-off; do
  rm -rf "$SBLOCK/reports"
  mkdir -p "$SBLOCK/reports"
  echo "stale-record" > "$SBLOCK/reports/LATEST"
  : > "$T/stage-calls.txt"
  omit_env=(COMPOSE_OMIT_GDS=1 LVS_SUFFIX="" LVS_COMBINE=true)
  if [[ "$context" == "errexit-off" ]]; then omit_env+=(NO_ERREXIT=1); fi
  set +e
  omit_out="$(cd / && env "${omit_env[@]}" KLT_CALLS="$T/stage-calls.txt" \
    "$SBLOCK/bin/run-flow.sh" 2>"$T/omit-err.txt")"
  omit_rc=$?
  set -e
  omit_dir="$(printf '%s\n' "$omit_out" | sed -n 's/^OUT_DIR=//p')"
  omit_record="$(printf '%s\n' "$omit_out" | sed -n 's/^RECORD_ID=//p')"
  tag="[$context]"
  expect_eq "a gen-compose that wrote no composed GDS exits 1 $tag" "1" "$omit_rc"
  expect_contains "the missing-GDS diagnostic names the calling script $tag" \
    "run-flow.sh: gen-compose did not write gen_compose_0.gds -- see compose.json" \
    "$(cat "$T/omit-err.txt")"
  expect_contains "the missing-GDS diagnostic dumps compose.json to stderr $tag" \
    '{"stub_compose": "gen_compose_0"}' "$(cat "$T/omit-err.txt")"
  if [[ "$(cat "$T/omit-err.txt")" == *"_flow_common.sh:"* ]]; then
    fail "the missing-GDS diagnostic must not name _flow_common.sh $tag" \
      "no '_flow_common.sh:' prefix" "$(cat "$T/omit-err.txt")"
  else
    ok "the missing-GDS diagnostic does not name _flow_common.sh $tag"
  fi
  expect_eq "the missing-GDS guard still moves reports/LATEST to the failed run's record $tag" \
    "$omit_record" "$(cat "$SBLOCK/reports/LATEST")"
  if [[ "$omit_out" == *"AFTER_COMPOSE"* ]]; then
    fail "the missing-GDS guard is terminal (exits, does not return) $tag" \
      "no statement after the helper runs" "$omit_out"
  else
    ok "the missing-GDS guard is terminal (exits, does not return) $tag"
  fi
  if [[ -e "$omit_dir/composed.gds" ]]; then
    fail "no deliverable is renamed when the composed GDS is missing $tag" "absent" "present"
  else
    ok "no deliverable is renamed when the composed GDS is missing $tag"
  fi
done

# --- 8. run_lvs_case: both suffix variants x both combine_devices -----------
# Reference preparation (the cp) stays in the caller -- deliberately not part
# of the helper's contract (#1161) -- so what is pinned here is the request it
# writes and the invocation it makes, for the empty and the suffixed variant
# and for each block's deliberate combine_devices choice.
for combine in true false; do
  for suffix in "" ".broken-device"; do
    stage_run LVS_SUFFIX="$suffix" LVS_COMBINE="$combine"
    l_dir="$(stage_field OUT_DIR)"
    l_req="$l_dir/lvs$suffix.request.json"
    tag="[suffix='${suffix}' combine_devices=$combine]"
    expect_eq "run_lvs_case lets the caller run to completion $tag" "0" "$STAGE_RC"
    expect_contains "the caller runs on past run_lvs_case $tag" "AFTER_LVS" "$STAGE_OUT"
    expect_json_eq "run_lvs_case writes the layout side of the request $tag" \
      '{"file": "composed.gds", "deck": "sky130", "top": "gen_compose_0"}' \
      "$l_req" layout
    expect_json_eq "run_lvs_case writes the reference side of the request $tag" \
      "{\"netlist\": \"reference$suffix.spice\", \"top\": \"composed\"}" \
      "$l_req" reference
    expect_json_eq "run_lvs_case carries combine_devices as a JSON boolean, and nothing else $tag" \
      "{\"combine_devices\": $combine}" "$l_req" options
    expect_eq "run_lvs_case writes the klt.lvs.request/1 schema $tag" \
      '"klt.lvs.request/1"' "$(json_get "$l_req" schema)"
    expect_eq "run_lvs_case names the klayout engine $tag" \
      '"klayout"' "$(json_get "$l_req" engine)"
    expect_eq "run_lvs_case captures the LVS envelope in lvs<suffix>.json $tag" \
      "{\"stub_lvs\": \"lvs$suffix.request.json\"}" "$(cat "$l_dir/lvs$suffix.json")"
    expect_contains "run_lvs_case invokes klt lvs on the request it just wrote $tag" \
      "lvs lvs$suffix.request.json --format json" "$(cat "$T/stage-calls.txt")"
  done
done

# --- Verdict ------------------------------------------------------------------
echo
if [[ "$FAILURES" -eq 0 ]]; then
  echo "$PROG: PASS -- $CHECKS checks"
else
  echo "$PROG: FAIL -- $FAILURES of $CHECKS checks failed" >&2
fi
exit $(( FAILURES > 0 ? 1 : 0 ))
