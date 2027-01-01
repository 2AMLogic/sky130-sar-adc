"""PDK-free replay tests for sim/digital-functional/bin/run-sdf-record.py
(issue #1348).

The driver annotates one functional-verification run per Liberty corner of the
selected `sim/digital-sta/runs/<sta-id>/` run, and since #1348 it reads that
corner list from the STA run's two saved executed requests (`pdk.corners`)
instead of declaring a tuple of its own. These tests run the real driver
script (`python3 -I`, as documented) inside a temporary copy of the committed
archive -- every input the committed functional run hashed, plus the STA run's
saved requests -- with `klt` replaced by a mock that logs every call and
replays the committed reports. No PDK, no iverilog, no `klt`, no network.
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
DRIVER = SIM_DIR / "digital-functional" / "bin" / "run-sdf-record.py"
STA_ID = "20261029-185629-5bb0e1e"
STA_RUN = SIM_DIR / "digital-sta" / "runs" / STA_ID
RUN_ID = "20261029-185640-5bb0e1e"
COMMITTED_RUN = SIM_DIR / "digital-functional" / "runs" / RUN_ID
COMMITTED_RECORD = SIM_DIR / "digital-functional" / "records" / f"{RUN_ID}-sdf.md"
MACROS = ("sar-sequencer", "top-glue")
CONTROL_CORNER = "ss_100C_1v60"
FIXTURE_CORNER = "ff_100C_1v95"
HALF_NS, SHORT_SETTLE_NS, SETTLE_NS = "42", "0.1", "40"
CONTROLS = ["control-short-settle", "control-no-sdf"]

MOCK_KLT = f'''#!/usr/bin/env python3
"""Stand-in for `klt` (issue #1348 tests): `--version` prints the committed
record's banner; `functional-verification <request> --format json` logs the
call and answers with the committed report for the request's SDF file and
SAR_TB_SETTLE_NS, or with the macro's first committed annotated report when
the SDF names a corner the committed archive does not hold."""
import json, os, sys
from pathlib import Path

if sys.argv[1] == "--version":
    print("klt 0.8.0")
    sys.exit(0)
req_path = Path(sys.argv[2])
req = json.loads(req_path.read_text())
repo = Path(req["sources"][0]).parents[3]
reports = Path(os.environ["MOCK_KLT_REPORTS"])
sdf = (req.get("options") or {{"sdf": None}}).get("sdf")
settle = os.environ.get("SAR_TB_SETTLE_NS")
macro = req_path.stem.split(".", 1)[0]
if not sdf:
    name = f"{{macro}}.control-no-sdf.json"
elif settle == "{SHORT_SETTLE_NS}":
    name = f"{{macro}}.control-short-settle.json"
else:
    name = f"{{macro}}.{{Path(sdf['file']).stem.split('.', 1)[1]}}.json"
if not (reports / name).is_file():
    name = sorted(p.name for p in reports.glob(f"{{macro}}.*.json") if ".control-" not in p.name)[0]
doc = json.loads((reports / name).read_text().replace("<repo>", str(repo)))
if sdf:
    doc["environment"]["sdf"]["file"] = sdf["file"]
with open(os.environ["MOCK_KLT_LOG"], "a") as log:
    log.write(json.dumps({{"request": req_path.stem, "sdf": sdf, "settle": settle,
                          "half": os.environ.get("SAR_TB_HALF_NS"), "sources": req["sources"],
                          "testbench": req["testbench"]}}) + "\\n")
print(json.dumps(doc))
'''


def committed_corners() -> list[str]:
    return json.loads((STA_RUN / "executed-requests" / "sar-sequencer.sdf.json").read_text())["pdk"]["corners"]


def committed_inputs() -> list[Path]:
    return [Path(line.split("  ", 1)[1]) for line in (COMMITTED_RUN / "inputs.sha256").read_text().splitlines()]


def normalized(text: str, rid: str) -> str:
    text = text.replace(rid, "<rid>")
    return re.sub(r"\(HEAD when run\): `[^`]*`", "(HEAD when run): `<head>`", text)


class RunSdfRecordReplay(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        top = Path(self._tmp.name).resolve()
        self.root = top / "repo"
        self.root.mkdir()
        (top / "tmp").mkdir()
        for rel in committed_inputs():
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, dst)
        shutil.copytree(SIM_DIR / "harness", self.root / "sim" / "harness",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.driver = self.root / "sim/digital-functional/bin/run-sdf-record.py"
        self.driver.parent.mkdir(parents=True)
        shutil.copy2(DRIVER, self.driver)
        for d in ("runs", "records"):
            (self.root / "sim/digital-functional" / d).mkdir()
        self.saved = self.root / "sim/digital-sta/runs" / STA_ID / "executed-requests"
        self.saved.mkdir(parents=True)
        for req in (STA_RUN / "executed-requests").glob("*.sdf.json"):
            shutil.copy2(req, self.saved / req.name)
        for net in self.root.glob("layout/*/reports/*/*_post_route.v"):
            (net.parents[1] / "LATEST").write_text(net.parent.name + "\n")
        self.mock = top / "mock-klt"
        self.mock.write_text(MOCK_KLT)
        self.mock.chmod(0o755)
        self.log = top / "calls.jsonl"

    def run_driver(self) -> subprocess.CompletedProcess:
        env = dict(os.environ, KLT=str(self.mock), MOCK_KLT_LOG=str(self.log),
                   MOCK_KLT_REPORTS=str(COMMITTED_RUN), TMPDIR=str(self.root.parent / "tmp"))
        for k in ("SAR_TB_HALF_NS", "SAR_TB_SETTLE_NS"):
            env.pop(k, None)
        r = subprocess.run([sys.executable, "-I", str(self.driver), STA_ID],
                           cwd=self.root, env=env, capture_output=True, text=True)
        self.calls = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []
        return r

    def set_saved_corners(self, corners_by_macro: dict[str, list[str]]) -> None:
        for m, corners in corners_by_macro.items():
            p = self.saved / f"{m}.sdf.json"
            doc = json.loads(p.read_text())
            doc["pdk"]["corners"] = corners
            p.write_text(json.dumps(doc, indent=2) + "\n")

    def minted(self, rid: str) -> tuple[Path, Path]:
        return (self.root / "sim/digital-functional/runs" / rid,
                self.root / "sim/digital-functional/records" / f"{rid}-sdf.md")

    def files(self, d: Path) -> dict[str, bytes]:
        return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}

    def test_replay_of_the_committed_archive_is_unchanged(self) -> None:
        r = self.run_driver()
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = r.stdout.strip()
        corners = committed_corners()
        self.assertEqual([c["request"] for c in self.calls],
                         [f"{m}.{c}" for m in MACROS for c in corners + CONTROLS])
        for c in self.calls:
            self.assertEqual(c["half"], HALF_NS)
            if ".control-no-sdf" in c["request"]:
                self.assertIsNone(c["sdf"])
                self.assertEqual(c["settle"], SHORT_SETTLE_NS)
                continue
            m, name = c["request"].split(".", 1)
            corner = CONTROL_CORNER if name.startswith("control-") else name
            self.assertEqual(Path(c["sdf"]["file"]), self.root / "sim/digital-sta/runs" / STA_ID / "sdf" / f"{m}.{corner}.sdf")
            self.assertEqual(c["sdf"]["corner"], "typ")
            self.assertEqual(c["settle"], SHORT_SETTLE_NS if name.startswith("control-") else SETTLE_NS)
        run, rec = self.minted(rid)
        self.assertEqual(self.files(run), self.files(COMMITTED_RUN))
        self.assertEqual(normalized(rec.read_text(), rid), normalized(COMMITTED_RECORD.read_text(), RUN_ID))

    def test_a_corner_added_to_both_saved_requests_is_annotated(self) -> None:
        corners = committed_corners()
        self.assertNotIn(FIXTURE_CORNER, corners)
        self.set_saved_corners({m: [FIXTURE_CORNER] + corners for m in MACROS})
        sdf_dir = self.root / "sim/digital-sta/runs" / STA_ID / "sdf"
        for m in MACROS:
            (sdf_dir / f"{m}.{FIXTURE_CORNER}.sdf").write_text(f"(DELAYFILE (SDFVERSION \"3.0\") (DESIGN \"{m}\"))\n")
        r = self.run_driver()
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = r.stdout.strip()
        self.assertEqual([c["request"] for c in self.calls],
                         [f"{m}.{c}" for m in MACROS for c in [FIXTURE_CORNER] + corners + CONTROLS])
        run, rec = self.minted(rid)
        committed = self.files(COMMITTED_RUN)
        minted = self.files(run)
        added = [rel.replace(f".{corners[0]}.", f".{FIXTURE_CORNER}.") for rel in committed if f".{corners[0]}." in rel]
        self.assertEqual(len(added), 4)
        self.assertEqual(sorted(minted), sorted([*committed, *added]))
        for rel, data in committed.items():
            if rel != "inputs.sha256":
                self.assertEqual(minted[rel], data, rel)
        expected = []
        for line in committed["inputs.sha256"].decode().splitlines(keepends=True):
            for m in MACROS:
                if line.endswith(f"/{m}.{corners[0]}.sdf\n"):
                    sdf = sdf_dir / f"{m}.{FIXTURE_CORNER}.sdf"
                    expected.append(f"{hashlib.sha256(sdf.read_bytes()).hexdigest()}  sim/digital-sta/runs/{STA_ID}/sdf/{m}.{FIXTURE_CORNER}.sdf\n")
            expected.append(line)
        self.assertEqual(len(expected), 17)
        self.assertEqual(minted["inputs.sha256"].decode(), "".join(expected))
        for m in MACROS:
            report = json.loads(minted[f"{m}.{FIXTURE_CORNER}.json"])
            self.assertEqual(report["environment"]["sdf"]["file"],
                             f"<repo>/sim/digital-sta/runs/{STA_ID}/sdf/{m}.{FIXTURE_CORNER}.sdf")
            self.assertEqual(report["failed_count"], 0)
        text = normalized(rec.read_text(), rid)
        results = text.split("## Results", 1)[1].split("## Controls", 1)[0]
        self.assertEqual([l.split("|")[1:3] for l in results.splitlines() if l.startswith("| `")],
                         [[f" `{m}` ", f" {c} "] for m in MACROS for c in [FIXTURE_CORNER] + corners])
        self.assertIn("- `klt` version: klt 0.8.0; engine icarus 13.0; cocotb 2.1.0", text)

    def test_refusals_stop_before_any_call_or_output_directory(self) -> None:
        corners = committed_corners()
        without_control = [c for c in corners if c != CONTROL_CORNER]
        cases = {
            "different order": ({MACROS[0]: corners, MACROS[1]: corners[::-1]}, "different pdk.corners"),
            "different set": ({MACROS[0]: corners, MACROS[1]: without_control}, "different pdk.corners"),
            "missing control": ({m: without_control for m in MACROS}, "lack the short-settle control corner"),
        }
        for label, (by_macro, message) in cases.items():
            with self.subTest(label):
                self.set_saved_corners(by_macro)
                self.assert_refused(message)
                for m in MACROS:
                    shutil.copy2(STA_RUN / "executed-requests" / f"{m}.sdf.json", self.saved / f"{m}.sdf.json")
        with self.subTest("missing saved request"):
            (self.saved / "top-glue.sdf.json").unlink()
            self.assert_refused("no saved executed request")

    def assert_refused(self, message: str) -> None:
        r = self.run_driver()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn(message, r.stderr)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.log.exists())
        digital = self.root / "sim/digital-functional"
        self.assertEqual(sorted(p.name for p in digital.iterdir()), ["bin", "models", "records", "runs", "tb"])
        for d in ("runs", "records"):
            self.assertEqual(list((digital / d).iterdir()), [], d)

    def test_the_driver_declares_no_corners_of_its_own(self) -> None:
        source = DRIVER.read_text()
        for c in committed_corners():
            if c != CONTROL_CORNER:
                self.assertNotIn(c, source)


if __name__ == "__main__":
    unittest.main()
