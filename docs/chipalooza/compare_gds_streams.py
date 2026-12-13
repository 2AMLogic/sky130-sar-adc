#!/usr/bin/env python3
"""Compare two GDS streams layer by layer with the pinned KLayout engine.

    layout/.venv/bin/python docs/chipalooza/compare_gds_streams.py A.gds B.gds
    layout/.venv/bin/python docs/chipalooza/compare_gds_streams.py --self-test
    klayout -b -r docs/chipalooza/compare_gds_streams.py \\
        -rd a_path=A.gds -rd b_path=B.gds

Each file must hold exactly one top cell, and the two must share a database
unit. For every layer present in either file the report gives, per stream,
the number of drawn shapes, the number of polygons after merging and the
merged area in um^2, then the area of the symmetric difference, the area
present only in A and only in B, and the part of the added area that neither
overlaps nor touches A's conductor on the same layer.

Shapes are compared with their user properties dropped, the discipline
issue #363 fixed in `measure_metal_min_area.py`: KLayout's merge is
property-aware, so a region that keeps them never merges a property-bearing
strap with the property-free pad inside it and counts the overlap twice.
Text labels are compared by layer, string and absolute position.

The comparison reads committed files and writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

try:
    import klayout.db as kdb
except ImportError:  # the comparison needs it; importing this module does not
    kdb = None


class ComparisonError(Exception):
    """A file cannot be compared as asked."""


def read_stream(path):
    """Return (metadata, {layer: (drawn shapes, merged region)}, sorted labels)."""
    layout = kdb.Layout()
    layout.read(str(path))
    tops = layout.top_cells()
    if len(tops) != 1:
        names = ", ".join(cell.name for cell in tops)
        raise ComparisonError(f"{path}: expected exactly one top cell, found {names}")
    top = tops[0]
    regions = {}
    labels = []
    for index in range(layout.layers()):
        info = layout.get_info(index)
        key = f"{info.layer}/{info.datatype}"
        region = kdb.Region(top.begin_shapes_rec(index))
        region.remove_properties()
        regions[key] = (region.count(), region.merged())
        for item in top.begin_shapes_rec(index).each():
            shape = item.shape()
            if shape.is_text():
                text = shape.text.transformed(item.trans())
                labels.append((key, text.string, text.x, text.y))
    metadata = {"dbu_um": layout.dbu, "cells": layout.cells(), "top": top.name}
    return metadata, regions, sorted(labels)


def _layer_key(key):
    return tuple(int(part) for part in key.split("/"))


def _area_um2(region, scale):
    # Region.area() rounds to whole database-unit squares.
    return sum(polygon.area2() for polygon in region.each_merged()) * (scale / 2)


def _side(shapes, merged, scale):
    return {
        "shapes": shapes,
        "merged": merged.count(),
        "area_um2": _area_um2(merged, scale),
    }


def compare(a_path, b_path):
    """Compare two single-top-cell GDS files; return a JSON-serialisable report."""
    if kdb is None:
        raise ComparisonError(
            "the `klayout` python module is not importable -- run this from this "
            "repo's own layout venv (layout/bin/setup-venv.sh) or with `klayout -b -r`"
        )
    meta_a, stream_a, text_a = read_stream(a_path)
    meta_b, stream_b, text_b = read_stream(b_path)
    if meta_a["dbu_um"] != meta_b["dbu_um"]:
        raise ComparisonError(
            f"different database units: {meta_a['dbu_um']} vs {meta_b['dbu_um']}"
        )
    scale = meta_a["dbu_um"] ** 2
    empty = (0, kdb.Region())
    layers = []
    differing_layers = []
    for key in sorted(set(stream_a) | set(stream_b), key=_layer_key):
        shapes_a, merged_a = stream_a.get(key, empty)
        shapes_b, merged_b = stream_b.get(key, empty)
        xor = merged_a ^ merged_b
        if not xor.is_empty():
            differing_layers.append(key)
        added = merged_b - merged_a
        layers.append(
            {
                "layer": key,
                "a": _side(shapes_a, merged_a, scale),
                "b": _side(shapes_b, merged_b, scale),
                "xor_area_um2": _area_um2(xor, scale),
                "only_a_area_um2": _area_um2(merged_a - merged_b, scale),
                "only_b_area_um2": _area_um2(added, scale),
                "added_detached_area_um2": _area_um2(added.not_interacting(merged_a), scale),
            }
        )
    return {
        "klayout": getattr(kdb, "__version__", ""),
        "a": meta_a,
        "b": meta_b,
        "layer_count": len(layers),
        "empty_layers": sum(
            1 for row in layers if row["a"]["shapes"] == 0 and row["b"]["shapes"] == 0
        ),
        "differing_layers": differing_layers,
        "only_a_area_um2": sum(row["only_a_area_um2"] for row in layers),
        "only_b_area_um2": sum(row["only_b_area_um2"] for row in layers),
        "added_detached_area_um2": sum(row["added_detached_area_um2"] for row in layers),
        "text_count_a": len(text_a),
        "text_count_b": len(text_b),
        "texts_identical": text_a == text_b,
        "layers": layers,
    }


def write_fixture(path, *, remove_box, add_touching, add_detached, label_dx):
    """Write a two-cell GDS: a property-bearing strap with a pad inside it."""
    layout = kdb.Layout()
    layout.dbu = 0.001
    met1 = layout.layer(68, 20)
    met2 = layout.layer(69, 20)
    met1_label = layout.layer(68, 5)

    label_cell = layout.create_cell("label_cell")
    label_cell.shapes(met1_label).insert(kdb.Text("NET_A", kdb.Trans(kdb.Vector(500, 500))))

    top = layout.create_cell("fixture_top")
    prop_id = layout.properties_id([[1, "VPWR"]])
    top.shapes(met1).insert(kdb.Box(0, 0, 10000, 1600), prop_id)
    top.shapes(met1).insert(kdb.Box(2000, 200, 3400, 1400))
    if not remove_box:
        top.shapes(met1).insert(kdb.Box(20000, 0, 22000, 2000))
    if add_touching:
        top.shapes(met1).insert(kdb.Box(10000, 0, 11000, 1600))
    top.shapes(met2).insert(kdb.Box(30000, 0, 40000, 1000))
    if add_detached:
        top.shapes(met2).insert(kdb.Box(50000, 0, 60000, 1000))
    top.insert(kdb.CellInstArray(label_cell, kdb.Trans(kdb.Vector(1000 + label_dx, 0))))
    layout.write(str(path))


def self_test():
    """Check the arithmetic on two small layouts; return a list of failures."""
    with tempfile.TemporaryDirectory() as tmp:
        a_path, b_path, c_path = (Path(tmp) / name for name in ("a.gds", "b.gds", "c.gds"))
        write_fixture(
            a_path, remove_box=False, add_touching=False, add_detached=False, label_dx=0
        )
        write_fixture(
            b_path, remove_box=True, add_touching=True, add_detached=True, label_dx=1
        )
        write_fixture(
            c_path, remove_box=False, add_touching=False, add_detached=False, label_dx=0
        )
        report = compare(a_path, b_path)
        same = compare(a_path, c_path)

    met1 = next(row for row in report["layers"] if row["layer"] == "68/20")
    met2 = next(row for row in report["layers"] if row["layer"] == "69/20")
    expected = {
        "met1 a": (met1["a"], {"shapes": 3, "merged": 2, "area_um2": 20.0}),
        "met1 b": (met1["b"], {"shapes": 3, "merged": 1, "area_um2": 17.6}),
        "met1 xor": (met1["xor_area_um2"], 5.6),
        "met1 only a": (met1["only_a_area_um2"], 4.0),
        "met1 only b": (met1["only_b_area_um2"], 1.6),
        "met1 added detached": (met1["added_detached_area_um2"], 0.0),
        "met2 a": (met2["a"], {"shapes": 1, "merged": 1, "area_um2": 10.0}),
        "met2 b": (met2["b"], {"shapes": 2, "merged": 2, "area_um2": 20.0}),
        "met2 added detached": (met2["added_detached_area_um2"], 10.0),
        "differing layers": (report["differing_layers"], ["68/20", "69/20"]),
        "labels": ((report["text_count_a"], report["text_count_b"], report["texts_identical"]), (1, 1, False)),
        "same files": (
            (same["differing_layers"], same["only_a_area_um2"], same["only_b_area_um2"], same["texts_identical"]),
            ([], 0.0, 0.0, True),
        ),
    }
    failures = []
    for name, (got, want) in expected.items():
        if isinstance(want, float):
            ok = abs(got - want) < 1e-9
        elif isinstance(want, dict):
            ok = got.keys() == want.keys() and all(
                abs(got[k] - want[k]) < 1e-9 for k in want
            )
        else:
            ok = got == want
        if not ok:
            failures.append(f"{name}: got {got!r}, want {want!r}")
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gds", nargs="*", type=Path, help="two GDS files, A then B")
    parser.add_argument(
        "--self-test", action="store_true", help="check the arithmetic on a fixture"
    )
    if argv is None and globals().get("a_path") and globals().get("b_path"):
        return _report(globals()["a_path"], globals()["b_path"])
    args = parser.parse_args(argv)

    if kdb is None:
        print(
            "compare_gds_streams.py: the `klayout` python module is not importable -- "
            "run this from this repo's own layout venv (layout/bin/setup-venv.sh)",
            file=sys.stderr,
        )
        return 2

    if args.self_test:
        failures = self_test()
        for failure in failures:
            print(f"SELF-TEST FAILED: {failure}", file=sys.stderr)
        if not failures:
            print("self-test OK: fixture arithmetic and label comparison behave as specified")
        return 1 if failures else 0

    if len(args.gds) == 2:
        return _report(*args.gds)
    parser.error("exactly two GDS files, A then B")


def _report(a_path, b_path):
    try:
        report = compare(a_path, b_path)
    except ComparisonError as exc:
        print(f"compare_gds_streams.py: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
