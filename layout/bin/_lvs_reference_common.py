"""Shared Verilog/CDL flattening core for the layout sub-block
`generate-lvs-reference.py` scripts.

Used by `layout/sar-sequencer/bin/generate-lvs-reference.py` (and formerly the
retired seln-inverters flow, removed in issue #782), which imports this
module via a `sys.path` insert (see either script's own header) rather than a
package install, matching this directory's existing `_geometry_common.py` /
`_record_common.py` shared-module convention.

Houses the four functions that were byte-identical (modulo comments) between
those two scripts: a flat structural-Verilog parser, a CDL `.SUBCKT` ->
pin-list/M-card extractor, the nfet/pfet device-class generalizer, and the
PDK-root resolver -- which since issue #859 is a one-line wrapper over
`sim/harness/pdk.py`, the repo's single definition of the search order, rather
than its own `PDK_ROOT`/`PDK` reading. Each sub-block's own `CELL_TYPES`,
`top_ports`, and docstring stay defined on that sub-block's own script --
`parse_verilog_netlist`'s instance-matching regex is parameterized on a
``cell_types`` tuple (the caller's own module-level `CELL_TYPES`) rather than
hard-coded here, since it is genuinely per-block.

Also houses `emit_std_cell_lvs_reference()`, the `main()` body the two
scripts shared verbatim (issue #304): netlist/CDL existence checks,
`cell_defs` construction, the pin-map-defaulting + device-emission loop, and
the output write + summary print. Each caller's own `main()` stays
responsible only for its own per-block configuration (paths, `CELL_TYPES`,
`top_ports`, comment header text) and calling this function. Since issue
#1357 the netlist is parsed exactly once, before the PDK is consulted, and
an optional ``expected_census`` is asserted against those same instances
the flattening loop then consumes -- so a caller's census gates the very
reference it authorizes rather than an earlier read of the same file.

Since issue #495 it also houses `top_level_subckt_body()`, the
`design/sar_adc_top.spice` slicer both schematic-parity gates need
(`layout/top-glue/bin/check-schematic-parity.py`, whose copy it was lifted
from, and `layout/halflsb-offset/bin/check-schematic-parity.py`). It is a
pure text slice -- no PDK, no `klt` -- which is what keeps both gates
runnable in CI's headless job.

Since issue #801 it houses `resolve_pin_orders()` / `cdl_text_if_available()`,
the pin-order *cache* half the two standard-cell parity gates share
(`layout/top-glue/` and `layout/sar-sequencer/`'s `check-schematic-parity.py`),
and since issue #850 the *compare* half as well: `SUPPLY_DEFAULTS`,
`spice_instances_from_cards()`, `verilog_instances_with_supply_defaults()`,
`instance_map_problems()` and `report_instance_parity()`. Those two gates ran
the same algorithm on separately-maintained copies, so a fix to one
comparison silently missed the other -- the drift the gates exist to catch,
in the gates themselves. What stays on each gate is only what is genuinely
per-block: which lines it slices out of `design/sar_adc_top.spice`, any extra
block-specific problems (the sequencer's module-port check), its default
paths, its pin-order-cache comment text, and the scope suffix its FAIL/OK
lines name. `layout/halflsb-offset/bin/check-schematic-parity.py` shares none
of the compare half -- it diffs analog device cards against drawn geometry, a
different algorithm.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
# The repo's one PDK resolver (issue #859), appended rather than prepended so
# nothing under `sim/` can shadow a `layout/*/bin/` module of the same name.
sys.path.append(str(_REPO_ROOT / "sim"))

from harness import pdk  # noqa: E402

_MODULE_RE = re.compile(r"^module\s+(\w+)\s*\(", re.M)
_PORT_CONN_RE = re.compile(r"\.\s*(\w+)\s*\(\s*([^()]*?)\s*\)")

_TOP_SUBCKT_RE = re.compile(r"^\*\*\.subckt\s+sar_adc_top\b", re.M)
_TOP_ENDS_RE = re.compile(r"^\*\*\.ends\b", re.M)


def top_level_subckt_body(
    spice_text: str, prog: str = "check-schematic-parity.py"
) -> str:
    """The `sar_adc_top` subcircuit body only, out of a full-hierarchy dump.

    `design/regen_netlist.sh` writes xschem's own full-hierarchy dump: the
    top-level subcircuit comes first, delimited by the commented-out
    `**.subckt sar_adc_top ...` / `**.ends` pair xschem emits for the top
    cell, followed by every sub-block's own real `.subckt`. Slicing to that
    first region is what makes "the instances the top level adds, inside no
    sub-block" a mechanical question rather than a judgement.

    `prog` prefixes the `SystemExit` message so each caller keeps its own
    name in its error output (issue #495 shares this between two gates that
    happen to have the same filename).
    """
    start = _TOP_SUBCKT_RE.search(spice_text)
    if start is None:
        raise SystemExit(f"{prog}: no '**.subckt sar_adc_top' line found")
    end = _TOP_ENDS_RE.search(spice_text, start.end())
    if end is None:
        raise SystemExit(f"{prog}: no '**.ends' line after sar_adc_top")
    return spice_text[start.end() : end.start()]


def parse_verilog_netlist(
    path: str, cell_types: tuple[str, ...]
) -> tuple[str, list[tuple[str, str, dict[str, str]]]]:
    """Parse a flat structural Verilog netlist into
    ``(top_module_name, instances)``, where ``instances`` is a list of
    ``(instance_name, cell_type, {signal_pin: net_or_None})`` -- ``None`` for
    an explicitly unconnected port (e.g. ``.Y()``), never an empty string.

    Deliberately narrow: only recognizes the standard-cell types in
    ``cell_types``, in the named-port-connection form every real
    synthesis/P&R tool (OpenROAD's own `write_verilog` included) emits.
    """
    with open(path, encoding="utf-8") as handle:
        text = handle.read()

    module_match = _MODULE_RE.search(text)
    if module_match is None:
        raise SystemExit(f"generate-lvs-reference.py: no 'module' found in {path}")
    top_name = module_match.group(1)

    instance_re = re.compile(
        r"\b(" + "|".join(re.escape(c) for c in cell_types) + r")\s+(\w+)\s*\((.*?)\)\s*;",
        re.S,
    )

    instances: list[tuple[str, str, dict[str, str]]] = []
    for cell_type, inst_name, port_list_text in instance_re.findall(text):
        pin_map: dict[str, str] = {}
        for port_name, connection in _PORT_CONN_RE.findall(port_list_text):
            connection = connection.strip()
            if connection:
                pin_map[port_name] = connection
        instances.append((inst_name, cell_type, pin_map))

    return top_name, instances


def _extract_cdl_subckt(cdl_text: str, name: str) -> tuple[list[str], list[tuple]]:
    pat = re.compile(rf"^\.SUBCKT {re.escape(name)} (.*?)\n(.*?)^\.ENDS", re.S | re.M)
    match = pat.search(cdl_text)
    if match is None:
        raise SystemExit(f"generate-lvs-reference.py: '{name}' not found in CDL")
    pins = match.group(1).split()
    lines = []
    current = ""
    for line in match.group(2).split("\n"):
        if line.startswith("*"):
            continue
        if line.startswith("+"):
            current += " " + line[1:].strip()
        else:
            if current:
                lines.append(current)
            current = line.strip()
    if current:
        lines.append(current)

    devices = []
    for line in lines:
        if not line.startswith("M"):
            continue
        toks = line.split()
        inst, drain, gate, source, body, model = toks[0], *toks[1:6]
        params = dict(t.split("=", 1) for t in toks[6:] if "=" in t)
        # `m=` is the CDL's own parallel-finger multiplier (e.g.
        # sky130_fd_sc_hd__buf_4's own output-stage MMIN2/MMIP2 devices are
        # drawn as `m=4` -- 4 identical fingers -- not `w=4x` in one finger;
        # its distinct `mult=` field is an unrelated LDD/stress-modeling
        # parameter, not a device count). `klt extract`'s `combine_devices`
        # folds those same 4 physically-drawn layout fingers into one
        # schematic-equivalent device with 4x the per-finger W (verified:
        # this sub-block's raw pre-fold device_count of 778 folds to exactly
        # 760 post-combine -- 18 fewer, matching 3 buf_4 instances x 2
        # multi-finger output-stage transistors x (m=4 - 1) redundant
        # fingers folded away). A reference M-card using the CDL's bare
        # per-finger `w=` instead of `w= * m` would understate that folded
        # device's true width 4x -- exactly the residual NetlistComparer
        # `device.unmatched`/`net.merged`/`net.split` mismatch this comment
        # fixes (issue #102's own investigation; see README.md "LVS
        # reference provenance").
        # `Decimal` (not `float`) so e.g. 0.65 * 4 prints as the exact `2.6`
        # a human/`klt` would write, not a binary-float artifact like
        # `2.6000000000000005`.
        w = Decimal(params["w"]) * int(Decimal(params.get("m", "1")))
        devices.append((inst, drain, gate, source, body, model, w, params.get("l")))
    return pins, devices


def _generalize_model(model: str) -> str:
    if "nfet" in model:
        return "nfet"
    if "pfet" in model:
        return "pfet"
    raise SystemExit(f"generate-lvs-reference.py: unrecognized model '{model}'")


def _resolve_pdk_root() -> str:
    """The PDK variant directory `sim/harness/pdk.py` resolves, as a string.

    One line over the repo's one resolver (issue #859) rather than a second
    copy of the search order: `sim/pdk.json` holds `$PDK_ROOT`/`$PDK`, the
    default root and the fallback roots, so a re-pin is a one-file change and
    this module cannot drift from the tree the harness itself runs against.
    Kept as a named function -- `sim/tests/test_lvs_reference_common.py`
    patches it to point the std-cell emitter at a fixture PDK, and
    `cdl_text_if_available()` still treats an absent CDL (bare CI checkout,
    where `resolve()` reports `found=False` without raising) as "no PDK", not
    as an error.
    """
    return str(pdk.resolve().variant_dir)


def parse_reference_paths(default_netlist: str, default_out: str) -> tuple[str, str]:
    parser = argparse.ArgumentParser(
        description="Flatten a post-route Verilog netlist into a SPICE LVS reference."
    )
    parser.add_argument(
        "netlist", nargs="?", default=default_netlist,
        help="post-route Verilog netlist (default: %(default)s)",
    )
    parser.add_argument(
        "-o", "--out", default=default_out,
        help="output SPICE file (default: %(default)s)",
    )
    args = parser.parse_args()
    return args.netlist, args.out


def emit_std_cell_lvs_reference(
    netlist_path: str,
    out_path: str,
    cell_types: tuple[str, ...],
    top_ports: list[str],
    header_lines: list[str],
    run_flow_hint: str,
    expected_census: dict[str, int] | None = None,
    census_source: str = "the expected census",
) -> int:
    """Flatten a post-route structural Verilog netlist (``netlist_path``)
    against the sky130 PDK's own official per-cell CDL models into a flat,
    transistor-level LVS reference, and write it to ``out_path``.

    This is the `main()` body shared verbatim (issue #304) by
    `layout/sar-sequencer/bin/generate-lvs-reference.py` and
    `layout/top-glue/bin/generate-lvs-reference.py` (and formerly the
    removed seln-inverters flow, issue #782) -- see the sequencer script's
    own module docstring for the full "why" of this mechanism (flat
    extraction, generic nfet/pfet device classes, post-route-not-pre-route
    topology, `m=` finger-count scaling). Each caller stays responsible only
    for its own per-block configuration:

    - ``cell_types``: the standard-cell types this block's netlist may
      contain (the caller's own module-level `CELL_TYPES`).
    - ``top_ports``: this block's own fixed top-level port order.
    - ``header_lines``: the block-specific SPICE comment header to emit
      verbatim above the generated `.SUBCKT` line (including that caller's
      own "Topology source: ..." line, since only the caller knows its own
      `LAYOUT_DIR` anchor for the relative path).
    - ``run_flow_hint``: the block's own `run-flow.sh` path, quoted in the
      netlist-not-found error's hint.
    - ``expected_census``: for a block whose schematic fixes the per-cell-type
      instance count, `{cell_type: count}` the routed netlist must hold
      exactly (the caller's own module-level expected census); ``None`` (the
      default) asserts nothing. ``census_source`` names where those counts
      come from, quoted in the mismatch diagnostic's first line.

    The netlist is read and parsed exactly once, before the PDK is resolved:
    the ``instances`` an ``expected_census`` is checked against are the very
    ones flattened below, so the census cannot pass on one read of the file
    while a second read emits something else (issue #1357). Diagnostic
    order: netlist not found; no `module`; census mismatch; CDL not found;
    a ``cell_types`` entry missing from the CDL; no standard-cell instances.

    Returns a process exit code (0 on success, 1 on a recoverable input
    error), matching each caller's own `main()` contract -- callers should
    `return emit_std_cell_lvs_reference(...)` directly.
    """
    if not os.path.isfile(netlist_path):
        print(
            f"generate-lvs-reference.py: netlist not found: {netlist_path}\n"
            f"  (run {run_flow_hint} first, or pass an explicit path)",
            file=sys.stderr,
        )
        return 1

    top_name, instances = parse_verilog_netlist(netlist_path, cell_types)

    if expected_census is not None:
        census: dict[str, int] = {}
        for _, cell_type, _ in instances:
            census[cell_type] = census.get(cell_type, 0) + 1
        if census != expected_census:
            print(
                "generate-lvs-reference.py: instance census does not match "
                f"{census_source}\n"
                f"  expected: {expected_census}\n"
                f"  found:    {census}\n"
                f"  netlist:  {netlist_path}",
                file=sys.stderr,
            )
            return 1

    pdk_dir = _resolve_pdk_root()
    cdl_path = os.path.join(
        pdk_dir, "libs.ref", "sky130_fd_sc_hd", "cdl", "sky130_fd_sc_hd.cdl"
    )
    if not os.path.isfile(cdl_path):
        print(f"generate-lvs-reference.py: CDL not found: {cdl_path}", file=sys.stderr)
        return 1
    with open(cdl_path, encoding="utf-8") as handle:
        cdl_text = handle.read()

    cell_defs: dict[str, tuple[list[str], list[tuple]]] = {}
    for cell_type in cell_types:
        cell_defs[cell_type] = _extract_cdl_subckt(cdl_text, cell_type)

    if not instances:
        print(
            f"generate-lvs-reference.py: no standard-cell instances found in "
            f"{netlist_path}",
            file=sys.stderr,
        )
        return 1

    out_lines = list(header_lines) + [f".SUBCKT {top_name} {' '.join(top_ports)}"]

    for inst_name, cell_type, pin_map in instances:
        signal_pins, devices = cell_defs[cell_type]
        full_pin_map = dict(pin_map)
        full_pin_map.setdefault("VGND", "VGND")
        full_pin_map.setdefault("VNB", "VGND")
        full_pin_map.setdefault("VPB", "VPWR")
        full_pin_map.setdefault("VPWR", "VPWR")

        for dev_inst, drain, gate, source, body, model, w, l in devices:
            def resolve(node: str, _map=full_pin_map, _inst=inst_name) -> str:
                if node in _map:
                    return _map[node]
                return f"{_inst}_{node}"

            out_lines.append(
                f"M{inst_name}_{dev_inst} {resolve(drain)} {resolve(gate)} "
                f"{resolve(source)} {resolve(body)} {_generalize_model(model)} "
                f"L={l}U W={w}U"
            )

    out_lines.append(f".ENDS {top_name}")
    out_lines.append("")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out_lines))

    device_total = sum(len(cell_defs[cell_type][1]) for _, cell_type, _ in instances)
    print(
        f"generate-lvs-reference.py: wrote {out_path} "
        f"({len(instances)} instances, {device_total} devices)"
    )
    return 0


def cdl_text_if_available() -> str | None:
    """The PDK's own `sky130_fd_sc_hd.cdl`, or None when no PDK is resolvable
    (a bare CI checkout). Never an error: the pin-order cache covers that case."""
    cdl_path = Path(_resolve_pdk_root()) / (
        "libs.ref/sky130_fd_sc_hd/cdl/sky130_fd_sc_hd.cdl"
    )
    return cdl_path.read_text(encoding="utf-8") if cdl_path.is_file() else None


def resolve_pin_orders(
    cell_types: list[str],
    cdl_text: str | None,
    refresh: bool,
    *,
    cache_path: Path,
    comment: str,
    script_name: str = "check-schematic-parity.py",
) -> dict[str, list[str]]:
    """`{cell_type: [pin, ...]}` in the PDK's own `.SUBCKT` declaration order.

    With the PDK present the orders come from the CDL and the committed cache
    at `cache_path` is asserted to agree with it; with the PDK absent the cache
    is the source. Either way the orders are the PDK's, never the caller's --
    the cache is a transcription with a verification path, not a second
    opinion. `comment` is the cache's `_comment` text written on `refresh`;
    `script_name` prefixes every message so each caller keeps its own name.
    """
    cached: dict[str, list[str]] = {}
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))["pin_order"]

    if cdl_text is None:
        missing = sorted(set(cell_types) - set(cached))
        if missing:
            raise SystemExit(
                f"{script_name}: no sky130A PDK resolvable and "
                f"{cache_path.name} has no pin order for {missing} -- "
                "re-run with the PDK available and "
                "--refresh-pin-order-cache"
            )
        print(
            f"{script_name}: no PDK resolvable -- using the committed "
            f"pin-order cache ({cache_path.name})"
        )
        return {cell: cached[cell] for cell in cell_types}

    derived = {cell: _extract_cdl_subckt(cdl_text, cell)[0] for cell in cell_types}
    if refresh:
        cache_path.write_text(
            json.dumps(
                {
                    "_comment": comment,
                    "open_pdks_commit": json.loads(
                        (_REPO_ROOT / "sim" / "pdk.json").read_text(encoding="utf-8")
                    )["open_pdks_commit"],
                    "pin_order": {cell: derived[cell] for cell in sorted(derived)},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"{script_name}: refreshed {cache_path}")
        return derived

    drifted = [
        cell for cell in cell_types if cell in cached and cached[cell] != derived[cell]
    ]
    absent = sorted(set(cell_types) - set(cached))
    if drifted or absent:
        raise SystemExit(
            f"{script_name}: {cache_path.name} is stale "
            f"(drifted: {drifted}, missing: {absent}) -- re-run with "
            "--refresh-pin-order-cache"
        )
    return derived


#: The implicit supply connections a structural Verilog netlist omits, and the
#: nets `emit_std_cell_lvs_reference` resolves them to. Deliberately a second
#: copy of that generator's own four `setdefault` lines rather than a shared
#: constant with them: the schematic's instance cards name all four supply pins
#: explicitly, so a Verilog netlist that omits them is only equivalent if these
#: are the nets they resolve to -- which is what the standard-cell
#: schematic-parity gates assert by overlaying this dict onto the Verilog side
#: before the diff. Folding the generator onto this constant would make the
#: gate agree with the generator by construction, which is the self-reference
#: those gates exist to break.
SUPPLY_DEFAULTS = {"VGND": "VGND", "VNB": "VGND", "VPB": "VPWR", "VPWR": "VPWR"}

#: Message prefix for the helpers below. Hardcoded rather than a per-caller
#: parameter because every gate that uses them is itself named
#: `check-schematic-parity.py`; a differently-named caller would want its own
#: name here, and should add the parameter then rather than carry an unread one.
_PARITY_PROG = "check-schematic-parity.py"


def spice_instances_from_cards(
    cards: list[str], pin_orders: dict[str, list[str]]
) -> dict[str, tuple[str, dict[str, str]]]:
    """`{instance_name: (cell_type, {pin: net})}` from positional SPICE
    instance cards.

    Each card is `xname net... subckt`; the PDK's own `.SUBCKT` pin order in
    `pin_orders` supplies the names to zip the nets against, so the
    positional->named translation is the PDK's, never this module's. Which
    cards reach here is the caller's own question (which `.subckt` body, which
    cell-type filter) -- this is only the translation.
    """
    out: dict[str, tuple[str, dict[str, str]]] = {}
    for card in cards:
        toks = card.split()
        inst_name, cell_type, nets = toks[0], toks[-1], toks[1:-1]
        pins = pin_orders[cell_type]
        if len(pins) != len(nets):
            raise SystemExit(
                f"{_PARITY_PROG}: {inst_name}: {cell_type} has "
                f"{len(pins)} CDL pins but the instance card names {len(nets)} nets"
            )
        out[inst_name] = (cell_type, dict(zip(pins, nets)))
    return out


def verilog_instances_with_supply_defaults(
    netlist_path: Path | str, cell_types: tuple[str, ...]
) -> dict[str, tuple[str, dict[str, str]]]:
    """The same shape as `spice_instances_from_cards`, read out of structural
    Verilog, with the implicit supply connections resolved exactly as the
    LVS-reference generator resolves them (`SUPPLY_DEFAULTS`)."""
    _, instances = parse_verilog_netlist(str(netlist_path), tuple(cell_types))
    out: dict[str, tuple[str, dict[str, str]]] = {}
    for inst_name, cell_type, pin_map in instances:
        if inst_name in out:
            raise SystemExit(f"{_PARITY_PROG}: duplicate instance name {inst_name}")
        full = dict(SUPPLY_DEFAULTS)
        full.update(pin_map)
        out[inst_name] = (cell_type, full)
    return out


def instance_map_problems(
    want: dict[str, tuple[str, dict[str, str]]],
    got: dict[str, tuple[str, dict[str, str]]],
) -> list[str]:
    """Every difference between the schematic-derived and Verilog-derived
    instance maps, as printable lines in a stable order: missing instances,
    extra instances, then per-instance cell-type and per-pin net differences.

    Every difference, never just the first -- a parity gate that stopped at
    one would make a multi-instance drift look like a single typo.
    """
    problems: list[str] = []
    for name in sorted(set(want) - set(got)):
        problems.append(f"MISSING from Verilog: {name} ({want[name][0]})")
    for name in sorted(set(got) - set(want)):
        problems.append(f"EXTRA in Verilog (not in schematic): {name} ({got[name][0]})")
    for name in sorted(set(want) & set(got)):
        want_cell, want_pins = want[name]
        got_cell, got_pins = got[name]
        if want_cell != got_cell:
            problems.append(f"{name}: cell type {got_cell!r} != schematic {want_cell!r}")
            continue
        for pin in sorted(set(want_pins) | set(got_pins)):
            w = want_pins.get(pin)
            g = got_pins.get(pin)
            if w != g:
                problems.append(f"{name}.{pin}: Verilog net {g!r} != schematic net {w!r}")
    return problems


def report_instance_parity(
    want: dict[str, tuple[str, dict[str, str]]],
    problems: list[str],
    *,
    spice_path: Path,
    netlist_path: Path,
    fail_scope: str,
    ok_scope: str,
) -> int:
    """Print the FAIL list or the OK census and return the exit status.

    `fail_scope` / `ok_scope` are each caller's own suffix naming the slice of
    the spice file it compared against (e.g. `"'s .subckt sar_sequencer"`),
    appended to the repo-relative spice path -- the one genuinely per-block
    part of either message.
    """
    rel_spice = os.path.relpath(spice_path, _REPO_ROOT)
    rel_netlist = os.path.relpath(netlist_path, _REPO_ROOT)
    if problems:
        print(
            f"{_PARITY_PROG}: FAIL -- {rel_netlist} does not match "
            f"{rel_spice}{fail_scope}:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1

    census: dict[str, int] = {}
    for cell, _ in want.values():
        census[cell] = census.get(cell, 0) + 1
    print(
        f"{_PARITY_PROG}: OK -- {len(want)} instances, "
        f"{len(census)} cell types, every pin net-identical to "
        f"{rel_spice}{ok_scope}"
    )
    for cell in sorted(census):
        print(f"  {cell}: {census[cell]}")
    return 0
