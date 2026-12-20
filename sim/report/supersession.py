#!/usr/bin/env python3
"""One lookup for "has a later record superseded this one?" (issue #1298).

`sim/README.md`'s append-only convention encodes a replacement in exactly one
place: the newer record's own `Supersedes` field names the record it replaces.
Every gate that cites a record therefore has to ask its `records/` directory
the same question -- has any sibling named it? -- and they ask it here rather
than each carrying a copy. They did carry copies, and the copies disagreed on
field syntax: a `Supersedes` line with a space before its colon failed the
summary-plot gate while the characterization report, which required the colon
straight after the bold name, went on citing the old record.

Consumers:

* `sim/report/generate.py` -- `check_freshness()` for every record the
  manifest cites, and `check_digital_freshness()` for the campaign that
  `records/LATEST` selects;
* `sim/report/plots.py` -- `provenance_problems()` for each figure's source
  record.

Standard library only, and importing nothing else from this repository, so
either consumer can import it without a cycle and a unit test can drive it
against a synthetic directory (`sim/tests/test_report.py`).
"""

from __future__ import annotations

import re
from pathlib import Path


def _field(path: Path, name: str) -> str | None:
    """A record's `- **<name>**: <value>` line, or None when it is absent.

    The syntax is the one `sim/report/plots.py` reads record fields with,
    the wider of the two the consumers used: whitespace may precede the colon
    (`- **Supersedes** : <id>`) and a qualifier may sit between the bold name
    and the colon, as in `- **Measured value(s)** (`tt_27c_1.80v`): ...`. It
    is restated here rather than imported so that this module stays a leaf.
    """
    pattern = r"^-\s*\*\*" + re.escape(name) + r"\*\*\s*(?:\([^)\n]*\)\s*)?:\s*(.+)$"
    match = re.search(pattern, path.read_text(), re.MULTILINE)
    return match.group(1).strip() if match else None


def find_superseding_sibling(record_path: Path) -> Path | None:
    """If some OTHER `*.md` file in `record_path`'s own directory names it
    via that sibling's own `Supersedes` field, return that sibling's path.
    Otherwise None.

    The cited record is known by its `Record ID` field, or by its filename
    stem when it states none. A sibling supersedes it when that ID appears
    anywhere in the sibling's `Supersedes` value. Siblings are visited in
    sorted order and the first match wins, and the search covers the
    record's own directory only -- the "sibling record" `sim/README.md`
    "Correcting a result" describes the report check as looking for.
    """
    record_id = _field(record_path, "Record ID") or record_path.stem
    for sibling in sorted(record_path.parent.glob("*.md")):
        if sibling == record_path:
            continue
        sibling_supersedes = _field(sibling, "Supersedes")
        if sibling_supersedes and record_id in sibling_supersedes:
            return sibling
    return None
