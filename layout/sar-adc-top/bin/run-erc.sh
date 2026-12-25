#!/usr/bin/env bash
# layout/sar-adc-top/bin/run-erc.sh -- the T1 item 11 (Power delivery,
# structural) run for this block: `klt erc` against the top-level assembly
# GDS, driven by layout/sar-adc-top/erc-supply-spec.json, recorded as a
# timestamped, append-only report under
# layout/sar-adc-top/erc-reports/<record-id>/ (issue #344).
#
# Usage:
#   layout/bin/setup-erc-venv.sh              # once, or after an erc-requirements.txt bump
#   layout/sar-adc-top/bin/run-erc.sh         # ~1 s; grades reports/LATEST's GDS
#   layout/sar-adc-top/bin/run-erc.sh <gds>   # grade a specific GDS instead
#
# Deliberately a SEPARATE report tree from layout/sar-adc-top/reports/. That
# tree's records are minted by run-flow.sh and each holds one full
# place/route/DRC/extract/LVS pass; an ERC record holds a verdict ABOUT one of
# those records' GDS files and regenerates none of it. Writing into an
# existing record would mutate committed evidence (CLAUDE.md: `sim/`- and
# `layout/`-style results are append-only -- a later run mints a new record
# rather than overwriting an earlier one), and minting a reports/<id>/ record
# with no layout in it would misrepresent what that tree means.
#
# Runs on layout/.venv-erc, pinned by layout/erc-requirements.txt
# (klayout-tools==0.8.0), NOT on the DRC/LVS layout/.venv (0.6.0). Issue #648
# had collapsed the two pins while they named the same build; issue #685 split
# the ERC run off again for the well-side tie selector
# (`ties[].well_requires`/`well_excludes`), and issue #727 moved it to 0.8.0,
# which also carries the substrate form `ties[].well_complement_of` (issue
# #1323). The DRC/LVS pin moves separately (see erc-requirements.txt). Earlier
# erc-reports/ records were run on 0.6.0 or 0.7.0 and are append-only; they
# were not edited.
#
# klt 0.7.0 rejects any spec key outside its schema, including the `_comment`
# annotations this spec carries at every level (klayout-tools#2822, fixed on
# main after the v0.7.0 tag). So the committed, annotated spec is NOT what klt
# is handed: the run first writes a comment-stripped copy into the record
# (erc-supply-spec.graded.json) and grades that. The strip drops exactly the
# underscore-prefixed keys the graded-spec digest below already ignores.
set -euo pipefail

PROG="$(basename "${BASH_SOURCE[0]}")"
BLOCK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_DIR="$(cd "$BLOCK_DIR/.." && pwd)"
REPO_ROOT="$(cd "$LAYOUT_DIR/.." && pwd)"
KLT="$LAYOUT_DIR/.venv-erc/bin/klt"
SPEC="$BLOCK_DIR/erc-supply-spec.json"
ERC_REPORTS="$BLOCK_DIR/erc-reports"
# The PDK *install* to pin in the record's provenance, resolved via `klt pdk
# find` (issue #407) -- independent of `klt erc`'s own `--pdk sky130` flag
# below, which selects a built-in antenna-ratio limit table, NOT a PDK
# install, and so never carries an `open_pdks` commit (its `provenance.pdk`
# is `{"name": "sky130", "source": "built-in", "version": null}`). Matches
# the `sky130A` pin every other `layout/*/bin/run-flow.sh` resolves.
PDK_VARIANT=sky130A
# klt resolves the PDK from $PDK; unset, it can pick a sibling (gf180mcu) install.
export PDK=sky130A

# shellcheck source=../../bin/_flow_common.sh
source "$LAYOUT_DIR/bin/_flow_common.sh"

if [[ ! -x "$KLT" ]]; then
  echo "$PROG: $KLT not found -- run layout/bin/setup-erc-venv.sh first" >&2
  exit 1
fi

# Input: an explicit GDS, or the one layout/sar-adc-top/reports/LATEST names.
if [[ -n "${1:-}" ]]; then
  GDS="$1"
else
  LATEST_ID="$(cat "$BLOCK_DIR/reports/LATEST")"
  GDS="$BLOCK_DIR/reports/$LATEST_ID/sar_adc_top.gds"
fi
if [[ ! -f "$GDS" ]]; then
  echo "$PROG: no such layout: $GDS" >&2
  exit 1
fi

RECORD_ID="$(new_record_id "$REPO_ROOT")"
OUT_DIR="$ERC_REPORTS/$RECORD_ID"
mkdir -p "$OUT_DIR"

# Reuses layout/bin/_record_common.py's own `resolve_pdk_commit` (issue
# #407) rather than re-parsing `klt pdk find --format json` here, so this
# script's PDK pin can never drift from the one every other flow's
# render-record.py prints.
PDK_COMMIT="$(
  cd "$REPO_ROOT" && python3 -c "
import sys
sys.path.insert(0, 'layout/bin')
from _record_common import resolve_pdk_commit
print(resolve_pdk_commit('$KLT', '$PDK_VARIANT'))
"
)"

echo "$PROG: klt $("$KLT" --version | awk '{print $2}')"
echo "$PROG: pdk    $PDK_VARIANT ($PDK_COMMIT)"
echo "$PROG: layout $GDS"
echo "$PROG: spec   $SPEC"

# `klt erc` records the input/spec paths it was INVOKED with, verbatim, in its
# envelope's own `file`/`spec` fields and (via `provenance`) is what a grader
# re-hashes them from. Invoking with absolute paths bakes this machine's
# `.loom/worktrees/issue-N/...` into committed evidence, which resolves from no
# other checkout -- and resolves on exactly one, so a `klt signoff` report
# rendered there drifts against CI's re-render of the same manifest (measured on
# issue #355). Pass REPO-RELATIVE paths from the repo root whenever the input is
# inside this repo; fall back to the absolute path for an out-of-tree argument.
REL_GDS="$GDS"
case "$GDS" in "$REPO_ROOT"/*) REL_GDS="${GDS#"$REPO_ROOT"/}" ;; esac
# The graded copy lives in the record (see the header): klt reads it, and its
# provenance hashes it, so the record carries the exact bytes that were graded.
GRADED_SPEC="$OUT_DIR/erc-supply-spec.graded.json"
python3 - "$SPEC" "$GRADED_SPEC" <<'PY'
import json, sys


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if not k.startswith("_")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


with open(sys.argv[1]) as src, open(sys.argv[2], "w") as dst:
    json.dump(strip(json.load(src)), dst, indent=2)
    dst.write("\n")
PY
REL_SPEC="${GRADED_SPEC#"$REPO_ROOT"/}"

# `klt erc` exits 3 when it completed successfully AND found ERC findings --
# a real verdict, not a failure to run, so it must not trip `set -e`. Exit 1
# (could not run: bad spec, unreadable layout) still must.
set +e
( cd "$REPO_ROOT" && "$KLT" erc "$REL_GDS" "$REL_SPEC" --pdk sky130 --deck sky130 \
  --format json ) >"$OUT_DIR/erc.json" 2>"$OUT_DIR/erc.stderr"
RC=$?
set -e
if [[ "$RC" != 0 && "$RC" != 3 ]]; then
  echo "$PROG: klt erc failed (exit $RC):" >&2
  cat "$OUT_DIR/erc.stderr" >&2
  exit "$RC"
fi
[[ -s "$OUT_DIR/erc.stderr" ]] || rm -f "$OUT_DIR/erc.stderr"

# Self-check: the report is only evidence if it is pinned to the artefacts it
# was actually run against. Assert both hashes here rather than leaving a
# reader to re-derive them -- a report whose input hash has drifted from the
# committed GDS is stale, and staleness is failure (docs/t1-gap.md).
python3 - "$OUT_DIR/erc.json" "$GDS" "$SPEC" "$GRADED_SPEC" <<'PY'
import hashlib, json, sys

report_path, gds_path, spec_path, graded_spec_path = sys.argv[1:5]
report = json.load(open(report_path))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


prov = report.get("provenance")
if not prov:
    sys.exit(
        "run-erc.sh: this klt build's `klt erc` writes no provenance block -- "
        "layout/requirements.txt must pin a klt build whose `klt erc` carries one"
    )
for label, got, want in (
    ("input (layout)", prov["input"]["content_hash"], sha256(gds_path)),
    ("spec (comment-stripped copy)", prov["spec"]["content_hash"], sha256(graded_spec_path)),
):
    if got != want:
        sys.exit(f"run-erc.sh: {label} content-hash mismatch: {got} != {want}")

spec = json.load(open(spec_path))

# The non-tuning invariant (issue #364). The WHOLE-FILE spec hash asserted
# above pins the bytes this run read -- but it also moves when a `_comment` is
# rewritten, so it cannot carry "the layout moved, the gate did not" across a
# prose refresh. This digest can: it canonicalises only what `klt erc` actually
# grades -- `stackup`, `vias`, `nets[]` and `ties_disclosure.kind`, with every
# underscore-prefixed (comment) key dropped at both levels -- so two specs that
# ask the same question hash the same however their prose differs. Quote it in
# the record's record.md; it is the thing a later reader compares across runs.
_graded = lambda o: {k: v for k, v in o.items() if not k.startswith("_")}
graded_spec_obj = {
    "stackup": [_graded(e) for e in spec["stackup"]],
    "vias": [_graded(e) for e in spec["vias"]],
    "nets": [_graded(e) for e in spec["nets"]],
    "ties_disclosure.kind": (spec.get("ties_disclosure") or {}).get("kind"),
}
# `ties[]` is graded work too (issue #677) -- but only enters the digest when
# declared, so a spec without it keeps the digest earlier records quoted.
if spec.get("ties"):
    graded_spec_obj["ties"] = [_graded(e) for e in spec["ties"]]
graded_spec = json.dumps(
    graded_spec_obj,
    sort_keys=True,
    separators=(",", ":"),
).encode()

findings = report.get("erc_findings", [])
supplies = {n["name"] for n in spec.get("nets", [])}
blocking = [
    f
    for f in findings
    if f["rule"] in ("erc.unconnected_net", "erc.supply_short", "erc.missing_tie")
    and (f.get("net") in supplies or f.get("other_net") in supplies)
]
# Continuity (island/short) and tie findings are different halves of item 11;
# once `ties[]` is declared (issue #677) they must not be summed into one line.
continuity = [f for f in blocking if f["rule"] != "erc.missing_tie"]
tie_findings = [f for f in blocking if f["rule"] == "erc.missing_tie"]
ties = report.get("ties_disclosure") or {}
print(f"run-erc.sh: content-hashes verified (layout + spec)")
print(
    "run-erc.sh: graded-spec subset sha256="
    + hashlib.sha256(graded_spec).hexdigest()
)
print(f"run-erc.sh: erc_status={report.get('erc_status')} findings={len(findings)}")
# This line grades ONE half of T1 item 11 -- the supply-continuity rules. The
# item also requires zero `erc.missing_tie` FROM A TIE THE RUN ACTUALLY
# CHECKED, so a spec that declares no `ties[]` cannot satisfy it however clean
# the continuity half is: `klt signoff` renders exactly that state as
# unmet/supply_spec_disclosed_{unexpressible,tool_limitation}. Printing a bare
# "MET" here would contradict the grader (issue #355).
print(
    "run-erc.sh: supply continuity (declared supplies, one island each, no short): "
    + ("PASS" if not continuity else f"FAIL ({len(continuity)} blocking finding(s))")
)
if ties:
    print(
        "run-erc.sh: erc.missing_tie NOT computed (ties_disclosure.kind="
        f"{ties.get('kind')}) -- T1 item 11 as graded by `klt signoff` is NOT met "
        "on the continuity half alone"
    )
else:
    if spec.get("ties"):
        print(
            "run-erc.sh: erc.missing_tie (declared ties[], computed): "
            + ("PASS" if not tie_findings else f"{len(tie_findings)} finding(s)")
        )
    print("run-erc.sh: T1 item 11 verdict: " + ("MET" if not blocking else "UNMET"))
for f in blocking:
    print(f"run-erc.sh:   {f['rule']}: {f['description']}")
PY

echo "$RECORD_ID" >"$ERC_REPORTS/LATEST"
echo "$PROG: wrote $OUT_DIR/erc.json (erc-reports/LATEST -> $RECORD_ID)"
echo "$PROG: write $OUT_DIR/record.md by hand -- the verdict narrative is not generated"
echo "$PROG: include the \"pdk\" line above (\"$PDK_VARIANT ($PDK_COMMIT)\") in its Provenance table (issue #407)"
