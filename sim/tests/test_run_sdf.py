"""PDK-free replay tests for sim/digital-sta/bin/run-sdf.py (issue #1355).

The driver reads each item 5 STA request and `corner-set.json` once, before
its first `klt` call, and the bytes it parsed are the bytes it hashes into
`inputs.sha256`: the DEF guard, the SDF STA request and the inventory cannot
disagree. These tests run the real driver script (`python3 -I`, as documented)
inside a temporary copy of the committed archive -- every input the committed
run hashed, plus the item 5 DEFs its requests name -- with `klt` replaced by a
mock that logs every call, writes a stand-in SPEF and replays the committed STA
reports and SDFs. No PDK, no OpenROAD, no `klt`, no network.

Every run, minted or refused, must remove the `klt-sdf-*` scratch directory it
created under the fixture's TMPDIR and leave an unrelated directory with that
prefix alone (issue #1405); `run_driver` checks that right after each
subprocess.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
REPO = SIM_DIR.parent
STA = SIM_DIR / "digital-sta"
DRIVER = STA / "bin" / "run-sdf.py"
STA_ID = "20261029-185629-5bb0e1e"
STA_RUN = STA / "runs" / STA_ID
COMMITTED_RECORD = STA / "records" / f"{STA_ID}-sdf.md"
MACROS = {"sar-sequencer": "sar_sequencer", "top-glue": "top_glue"}
PERIOD_NS, EDITED_PERIOD_NS = 83.33, 100
EDITED_COMMENT = "edited by the fixture klt while the driver was extracting"
TEXT_INPUTS = [f"sim/digital-sta/requests/{m}.12mhz.json" for m in MACROS] + ["sim/digital-sta/corner-set.json"]
UNRELATED = "klt-sdf-unrelated"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

MOCK_KLT = '''#!/usr/bin/env python3
"""Stand-in for `klt` (issue #1355 tests). `--version` prints the committed
record's banner. `extract` writes a stand-in SPEF and deck and, while
MOCK_KLT_EDIT is set, rewrites the fixture's item 5 requests and
corner-set.json -- the driver is at that moment between its geometry check
and its inventory. `sta <request> --format json` logs the request it was
handed and answers with the committed report, placing the committed SDFs
where the driver looks for them. MOCK_KLT_FAILS=extract makes `extract`
exit non-zero after writing its files; =garbage makes `sta` answer with
text that is not JSON."""
import json, os, shutil, sys
from pathlib import Path

if sys.argv[1] == "--version":
    print("klt 0.8.0")
    sys.exit(0)
log = open(os.environ["MOCK_KLT_LOG"], "a")
fails = os.environ.get("MOCK_KLT_FAILS")
if sys.argv[1] == "extract":
    gds = Path(sys.argv[2])
    opt = lambda flag: sys.argv[sys.argv.index(flag) + 1]
    Path(opt("--spef")).write_text("* stand-in SPEF for " + opt("--top") + "\\n")
    Path(opt("-o")).write_text("* stand-in deck\\n")
    edited = os.environ.get("MOCK_KLT_EDIT")
    if edited:
        repo = gds.parents[4]
        for m in ("sar-sequencer", "top-glue"):
            p = repo / "sim/digital-sta/requests" / (m + ".12mhz.json")
            doc = json.loads(p.read_text())
            doc["constraints"]["clock_period_ns"] = 100
            p.write_text(json.dumps(doc, indent=2) + "\\n")
        p = repo / "sim/digital-sta/corner-set.json"
        doc = json.loads(p.read_text())
        doc["_comment"][0] = "edited by the fixture klt while the driver was extracting"
        p.write_text(json.dumps(doc, indent=2) + "\\n")
    log.write(json.dumps({"cmd": "extract", "top": opt("--top"), "gds": str(gds),
                          "def": opt("--def-net-connections"), "spef": opt("--spef")}) + "\\n")
    if fails == "extract":
        sys.exit("klt extract: mock failure")
    print(json.dumps({"status": "ok", "edited": bool(edited)}))
    sys.exit(0)
req_path = Path(sys.argv[2])
req = json.loads(req_path.read_text())
reports = Path(os.environ["MOCK_KLT_REPORTS"])
m = req_path.name.split(".", 1)[0]
doc = json.loads((reports / (m + ".sdf-sta.json")).read_text())
out = req_path.parent / ".klt" / "sta"
out.mkdir(parents=True, exist_ok=True)
for k in doc["corners"]:
    shutil.copyfile(reports / "sdf" / (m + "." + k["corner"] + ".sdf"),
                    out / (req["hdl_toplevel"] + "." + k["corner"] + ".sdf"))
log.write(json.dumps({"cmd": "sta", "request": req}) + "\\n")
if fails == "garbage":
    print("this is not JSON")
    sys.exit(0)
print(json.dumps(doc))
'''


def committed_inputs() -> list[Path]:
    return [Path(line.split("  ", 1)[1]) for line in (STA_RUN / "inputs.sha256").read_text().splitlines()]


def committed(name: str) -> Path:
    """The committed inventory entry (repo-relative) whose file name is `name`."""
    return next(rel for rel in committed_inputs() if rel.name == name)


def fixture_inputs() -> list[Path]:
    """The committed run's inventory plus the item 5 DEFs its requests name."""
    rels = committed_inputs()
    for m in MACROS:
        req = STA / "requests" / f"{m}.12mhz.json"
        rels.append((req.parent / json.loads(req.read_text())["def"]).resolve().relative_to(REPO))
    return rels


def normalized(text: str, rid: str) -> str:
    """Drop what no replay can reproduce: the run id, HEAD, and the SPEF digest
    line (a scratch artefact the fixture regenerates; never committed)."""
    text = text.replace(rid, "<rid>")
    text = re.sub(r"\(HEAD when run\): `[^`]*`", "(HEAD when run): `<head>`", text)
    return re.sub(r"^SPEF sha256 \(scratch artefact[^\n]*$", "SPEF sha256 <scratch>", text, flags=re.MULTILINE)


class RunSdfReplay(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        top = Path(self._tmp.name).resolve()
        self.root = top / "repo"
        self.root.mkdir()
        self.tmp = top / "tmp"
        self.tmp.mkdir()
        for rel in fixture_inputs():
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, dst)
        for gds in (rel for rel in committed_inputs() if rel.suffix == ".gds"):
            (self.root / gds.parent.parent / "LATEST").write_text(gds.parent.name + "\n")
        shutil.copytree(SIM_DIR / "harness", self.root / "sim" / "harness",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.sta = self.root / "sim/digital-sta"
        self.driver = self.sta / "bin/run-sdf.py"
        self.driver.parent.mkdir(parents=True)
        shutil.copy2(DRIVER, self.driver)
        for d in ("runs", "records"):
            (self.sta / d).mkdir()
        self.mock = top / "mock-klt"
        self.mock.write_text(MOCK_KLT)
        self.mock.chmod(0o755)
        self.log = top / "calls.jsonl"
        self.pdk_root = top / "pdk-root"
        self.unrelated = self.tmp / UNRELATED
        self.unrelated.mkdir()
        (self.unrelated / "keep").write_text("another run's scratch\n")

    def run_driver(self, edit: bool = False, fails: str = "") -> subprocess.CompletedProcess:
        env = dict(os.environ, KLT=str(self.mock), PDK_ROOT=str(self.pdk_root), MOCK_KLT_LOG=str(self.log),
                   MOCK_KLT_REPORTS=str(STA_RUN), TMPDIR=str(self.tmp), MOCK_KLT_FAILS=fails)
        env.pop("MOCK_KLT_EDIT", None)
        if edit:
            env["MOCK_KLT_EDIT"] = "1"
        r = subprocess.run([sys.executable, "-I", str(self.driver)],
                           cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(sorted(p.name for p in self.tmp.glob("klt-sdf-*")), [UNRELATED], r.stderr)
        self.calls = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []
        return r

    def minted(self, rid: str) -> tuple[Path, Path]:
        return self.sta / "runs" / rid, self.sta / "records" / f"{rid}-sdf.md"

    def files(self, d: Path) -> dict[str, bytes]:
        return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}

    def inventory(self, run: Path) -> dict[str, str]:
        lines = (run / "inputs.sha256").read_text().splitlines()
        return {rel: digest for digest, rel in (line.split("  ", 1) for line in lines)}

    def sta_requests(self) -> list[dict]:
        return [c["request"] for c in self.calls if c["cmd"] == "sta"]

    def test_replay_of_the_committed_archive_is_unchanged(self) -> None:
        r = self.run_driver()
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = r.stdout.strip()
        self.assertEqual([c["cmd"] for c in self.calls], ["extract", "sta", "extract", "sta"])
        self.assertEqual([q["hdl_toplevel"] for q in self.sta_requests()], list(MACROS.values()))
        for q in self.sta_requests():
            self.assertEqual(q["constraints"]["clock_period_ns"], PERIOD_NS)
            self.assertEqual(q["pdk"]["corners"], json.loads((STA / "corner-set.json").read_text())["klt_sta_pdk_corners"])
            self.assertEqual(q["def"], str(self.root / committed(q["hdl_toplevel"] + ".def")))
            self.assertEqual(q["sdf"], True)
        run, rec = self.minted(rid)
        committed_files = self.files(STA_RUN)
        self.assertEqual(len(committed_files), 13)
        self.assertEqual(self.files(run), committed_files)
        self.assertEqual(normalized(rec.read_text(), rid), normalized(COMMITTED_RECORD.read_text(), STA_ID))
        inv = self.inventory(run)
        for rel in TEXT_INPUTS:
            self.assertEqual(inv[rel], sha256(REPO / rel))

    def test_edits_during_extraction_do_not_reach_the_request_timed_or_the_inventory(self) -> None:
        r = self.run_driver(edit=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = r.stdout.strip()
        # the fixture did rewrite what the driver had parsed, before the driver's inventory
        for m in MACROS:
            edited = json.loads((self.sta / "requests" / f"{m}.12mhz.json").read_text())
            self.assertEqual(edited["constraints"]["clock_period_ns"], EDITED_PERIOD_NS)
        self.assertIn(EDITED_COMMENT, json.loads((self.sta / "corner-set.json").read_text())["_comment"])
        # what was timed: the requests handed to klt carry the original settings
        for q in self.sta_requests():
            self.assertEqual(q["constraints"]["clock_period_ns"], PERIOD_NS)
        # what was recorded: byte-identical to the committed run, whose digests are of the original bytes
        run, rec = self.minted(rid)
        self.assertEqual(self.files(run), self.files(STA_RUN))
        inv = self.inventory(run)
        for rel in TEXT_INPUTS:
            self.assertEqual(inv[rel], sha256(REPO / rel))
            self.assertNotEqual(inv[rel], sha256(self.root / rel))
        self.assertEqual(normalized(rec.read_text(), rid), normalized(COMMITTED_RECORD.read_text(), STA_ID))

    def test_a_latest_DEF_that_differs_from_the_item_5_DEF_is_refused_before_any_klt_call(self) -> None:
        deff = self.root / committed("sar_sequencer.def")
        deff.write_bytes(deff.read_bytes() + b"# edited after item 5 timed it\n")
        self.assert_refused("sar-sequencer: LATEST routed DEF differs from the DEF the item 5 STA request names", [])

    def test_a_request_whose_corner_order_differs_from_the_corner_set_is_refused(self) -> None:
        req = self.sta / "requests/sar-sequencer.12mhz.json"
        doc = json.loads(req.read_text())
        doc["pdk"]["corners"].reverse()
        req.write_text(json.dumps(doc, indent=2) + "\n")
        self.assert_refused("sar-sequencer: pdk.corners differs from corner-set.json", [("extract", "sar_sequencer")])

    def test_a_corner_set_whose_order_differs_from_the_request_is_refused(self) -> None:
        cs = self.sta / "corner-set.json"
        doc = json.loads(cs.read_text())
        doc["klt_sta_pdk_corners"].reverse()
        cs.write_text(json.dumps(doc, indent=2) + "\n")
        self.assert_refused("sar-sequencer: pdk.corners differs from corner-set.json", [("extract", "sar_sequencer")])

    def test_a_failing_extraction_leaves_no_scratch_behind(self) -> None:
        self.assert_refused("klt extract: mock failure", [("extract", "sar_sequencer")], fails="extract")

    def test_a_sta_that_answers_garbage_leaves_no_scratch_behind(self) -> None:
        self.assert_refused("json.decoder.JSONDecodeError", [("extract", "sar_sequencer"), ("sta", None)], fails="garbage")

    def assert_refused(self, message: str, calls: list[tuple], fails: str = "") -> None:
        r = self.run_driver(fails=fails)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn(message, r.stderr)
        self.assertEqual([(c["cmd"], c.get("top")) for c in self.calls], calls)
        self.assertEqual(list((self.sta / "records").iterdir()), [])
        self.assertEqual([p for p in (self.sta / "runs").rglob("*") if p.is_file()], [])


if __name__ == "__main__":
    unittest.main()
