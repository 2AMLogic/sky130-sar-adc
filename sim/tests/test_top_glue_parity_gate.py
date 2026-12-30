"""Regression tests for layout/top-glue/bin/run-flow.sh's schematic-parity
gate (issue #1285).

Exercises the real `run-flow.sh` entry point with the routing, DRC, LVS and
record stages stubbed, while a recording wrapper at the checker's own path
delegates every invocation to the real `check-schematic-parity.py`, so each
assertion runs against live checker behavior over the block's own netlist:

1. Success: the preflight runs once before the record directory exists,
   prints its diagnostic to the console, and its captured output -- not a
   second run -- opens the record's `schematic-parity.txt`. The routed
   netlist gets the only other check (two checker processes total, never
   three), and the pre-route section is exactly a check of the Verilog the
   flow copied into the record.
2. Pre-route drift: a polarity-swapped block netlist fails the preflight,
   exits 1 before any report directory exists (one invocation total), and
   surfaces the diagnostic.
3. Routed-netlist drift: a clean block netlist whose post-route netlist
   carries the swap passes the preflight, mints the record directory, fails
   the post-route check (two invocations total), exits 1 with both verdicts
   in `schematic-parity.txt`, and leaves `reports/LATEST` unmoved.

The real checker runs headless (no PDK resolvable), through the committed
pin-order cache, so this file runs in CI's always-on `checks` job.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_FLOW = REPO_ROOT / "layout" / "top-glue" / "bin" / "run-flow.sh"
FLOW_COMMON = REPO_ROOT / "layout" / "bin" / "_flow_common.sh"
REAL_CHECKER = REPO_ROOT / "layout" / "top-glue" / "bin" / "check-schematic-parity.py"
NETLIST = REPO_ROOT / "layout" / "top-glue" / "netlist" / "top_glue.v"
PNR_REQUEST = REPO_ROOT / "layout" / "top-glue" / "requests" / "place-and-route.json"

TOP = "top_glue"
NO_PDK_ROOT = "/nonexistent-pdk-root-for-tests"
STALE_RECORD = "stale-record"
OK_VERDICT = "check-schematic-parity.py: OK -- 33 instances, 6 cell types"
FAIL_VERDICT = "check-schematic-parity.py: FAIL"

POLARITY_SWAP = (
    "xand_seln0 (.A(DOUT0), .B(DOUT9N)",
    "xand_seln0 (.A(DOUT0), .B(DOUT9)",
)


def _make_executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _drifted_netlist() -> str:
    """The committed netlist with the DR-008 polarity swap re-introduced."""
    text = NETLIST.read_text(encoding="utf-8")
    swapped = text.replace(*POLARITY_SWAP)
    assert swapped != text, "the seln0 instance line moved; fix the test"
    return swapped


def _run_real_checker(netlist: Path) -> str:
    """The real checker's complete console output on `netlist`, headless,
    with stderr merged into stdout exactly as the flow's `2>&1` capture
    writes it (on a FAIL the unbuffered stderr verdict lands before the
    buffered stdout lines, so a separate-stream concatenation would not be
    the text the record holds)."""
    env = dict(os.environ, PDK_ROOT=NO_PDK_ROOT)
    proc = subprocess.run(
        [sys.executable, str(REAL_CHECKER), "--netlist", str(netlist)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        text=True,
        env=env,
        cwd=REPO_ROOT,
    )
    return proc.stdout


def _run_stubbed_flow(
    tmp: Path,
    *,
    block_netlist: str,
    post_route_netlist: str,
    seed_latest: bool = False,
) -> tuple[subprocess.CompletedProcess[str], list[list[str]], Path, Path]:
    """Run the real `run-flow.sh` in a throwaway repo tree.

    `block_netlist` is what the block's `netlist/top_glue.v` holds (what the
    preflight reads and the flow copies into the record); the stub OpenROAD
    writes `post_route_netlist` as the routed netlist. Returns the process
    result, the checker invocations exactly as the flow issued them, the
    block's `reports/` directory and the directory `mktemp` was confined to.
    """
    for git_args in (
        ["git", "init", "-q"],
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "init",
        ],
    ):
        subprocess.run(git_args, cwd=tmp, check=True)

    layout_dir = tmp / "layout"
    block_dir = layout_dir / "top-glue"
    bin_dir = block_dir / "bin"
    bin_dir.mkdir(parents=True)
    (layout_dir / "bin").mkdir(parents=True)

    shutil.copy2(FLOW_COMMON, layout_dir / "bin" / "_flow_common.sh")
    shutil.copy2(RUN_FLOW, bin_dir / "run-flow.sh")
    (block_dir / "requests").mkdir()
    shutil.copy2(PNR_REQUEST, block_dir / "requests" / "place-and-route.json")
    (block_dir / "reference").mkdir()
    (block_dir / "reference" / f"{TOP}.lvs-reference.spice").write_text(
        "stale reference\n", encoding="utf-8"
    )
    block_netlist_path = block_dir / "netlist" / f"{TOP}.v"
    block_netlist_path.parent.mkdir()
    block_netlist_path.write_text(block_netlist, encoding="utf-8")

    reports_dir = block_dir / "reports"
    if seed_latest:
        reports_dir.mkdir()
        (reports_dir / "LATEST").write_text(f"{STALE_RECORD}\n", encoding="utf-8")

    post_route_fixture = tmp / "post-route-fixture.v"
    post_route_fixture.write_text(post_route_netlist, encoding="utf-8")

    # `mktemp` honors $TMPDIR, so the preflight's capture file lands here and
    # an empty directory afterwards proves the flow removed it.
    capture_dir = tmp / "capture"
    capture_dir.mkdir()

    _make_executable(
        layout_dir / ".venv" / "bin" / "klt",
        """#!/usr/bin/env bash
set -euo pipefail
cmd="${1:-}"
shift || true
case "$cmd" in
  pdk)
    echo "/stub/pdk/sky130A"
    ;;
  place-and-route)
    # The real verb writes its scratch beside the request it is given.
    scratch="$(cd "$(dirname "$1")" && pwd)/.klt/place-and-route"
    mkdir -p "$scratch"
    for ext in gds def; do : > "$scratch/top_glue.$ext"; done
    : > "$scratch/top_glue_route.odb"
    echo '{}'
    ;;
  extract)
    out=""
    while [[ $# -gt 0 ]]; do
      if [[ "$1" == "-o" ]]; then
        out="$2"
        shift 2
      else
        shift
      fi
    done
    if [[ -n "$out" ]]; then : > "$out"; fi
    echo '{}'
    ;;
  *)
    echo '{}'
    ;;
esac
""",
    )

    # The flow hands OpenROAD a two-line Tcl script and expects
    # `write_verilog <file>` to produce the routed netlist in the cwd.
    stub_bin = tmp / "stub-bin"
    _make_executable(
        stub_bin / "openroad",
        f"""#!/usr/bin/env bash
tcl="${{@: -1}}"
while read -r verb arg; do
  if [[ "$verb" == "write_verilog" ]]; then
    cp "{post_route_fixture}" "$arg"
  fi
done < "$tcl"
""",
    )

    invocations_log = tmp / "parity-invocations.jsonl"
    _make_executable(
        bin_dir / "check-schematic-parity.py",
        f"""#!/usr/bin/env python3
import json, subprocess, sys
with open({str(invocations_log)!r}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")
argv = sys.argv[1:]
if "--netlist" not in argv:
    # The real gate's default: the block's own committed netlist.
    argv = ["--netlist", {str(block_netlist_path)!r}, *argv]
proc = subprocess.run([sys.executable, {str(REAL_CHECKER)!r}, *argv], cwd={str(REPO_ROOT)!r})
sys.exit(proc.returncode)
""",
    )

    for stub_name, body in {
        "generate-lvs-reference.py": """#!/usr/bin/env python3
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("netlist")
parser.add_argument("-o", "--out", type=Path, required=True)
args = parser.parse_args()
args.out.write_text(f"* generated from {args.netlist}\\n", encoding="utf-8")
""",
        "render-record.py": "#!/usr/bin/env python3\nprint('# stub record')\n",
    }.items():
        _make_executable(bin_dir / stub_name, body)

    env = dict(os.environ)
    env["PATH"] = f"{stub_bin}{os.pathsep}{env.get('PATH', '')}"
    env["TMPDIR"] = str(capture_dir)
    env["PDK_ROOT"] = NO_PDK_ROOT

    result = subprocess.run(
        ["bash", str(bin_dir / "run-flow.sh")],
        capture_output=True,
        check=False,
        text=True,
        cwd=tmp,
        env=env,
        umask=0o027,
    )

    invocations: list[list[str]] = []
    if invocations_log.exists():
        invocations = [
            json.loads(line)
            for line in invocations_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    return result, invocations, reports_dir, capture_dir


class TopGlueParityGateTest(unittest.TestCase):
    def test_success_checks_twice_and_archives_the_preflight_that_ran(self) -> None:
        committed = NETLIST.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            result, invocations, reports_dir, capture_dir = _run_stubbed_flow(
                tmp, block_netlist=committed, post_route_netlist=committed
            )

            self.assertEqual(
                result.returncode,
                0,
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
            )
            record_dirs = [p for p in reports_dir.iterdir() if p.is_dir()]
            self.assertEqual(len(record_dirs), 1)
            record_dir = record_dirs[0]
            routed = record_dir / f"{TOP}_post_route.v"
            self.assertEqual(invocations, [[], ["--netlist", str(routed)]])

            request = json.loads((record_dir / "lvs.request.json").read_text())
            reference = record_dir / request["reference"]["netlist"]
            self.assertEqual(reference, record_dir / f"{TOP}.lvs-reference.spice")
            self.assertEqual(reference.read_text(), f"* generated from {routed}\n")
            standalone = reports_dir.parent / "reference" / reference.name
            self.assertEqual(standalone.read_text(), "stale reference\n")

            preflight = _run_real_checker(NETLIST)
            self.assertIn(preflight, result.stdout)
            parity_report = record_dir / "schematic-parity.txt"
            self.assertEqual(stat.S_IMODE(parity_report.stat().st_mode), 0o640)
            transcript = parity_report.read_text(encoding="utf-8")
            self.assertEqual(transcript, preflight + _run_real_checker(routed))
            self.assertEqual(transcript.count(OK_VERDICT), 2)
            self.assertNotIn("FAIL", transcript)

            self.assertEqual(
                (record_dir / f"{TOP}.v").read_bytes(), NETLIST.read_bytes()
            )
            self.assertEqual(
                (reports_dir / "LATEST").read_text().strip(), record_dir.name
            )
            self.assertEqual(os.listdir(capture_dir), [])

    def test_pre_route_drift_fails_before_any_report_directory_exists(self) -> None:
        committed = NETLIST.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            result, invocations, reports_dir, capture_dir = _run_stubbed_flow(
                tmp, block_netlist=_drifted_netlist(), post_route_netlist=committed
            )

            self.assertEqual(result.returncode, 1)
            self.assertEqual(invocations, [[]])
            self.assertIn(FAIL_VERDICT, result.stderr)
            self.assertIn("xand_seln0.B", result.stderr)
            self.assertIn("DOUT9N", result.stderr)
            self.assertIn("refusing to mint a record", result.stderr)
            self.assertFalse(reports_dir.exists())
            self.assertEqual(os.listdir(capture_dir), [])

    def test_routed_drift_keeps_both_verdicts_and_leaves_latest_alone(self) -> None:
        committed = NETLIST.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            result, invocations, reports_dir, capture_dir = _run_stubbed_flow(
                tmp,
                block_netlist=committed,
                post_route_netlist=_drifted_netlist(),
                seed_latest=True,
            )

            self.assertEqual(result.returncode, 1)
            record_dirs = [p for p in reports_dir.iterdir() if p.is_dir()]
            self.assertEqual(len(record_dirs), 1)
            record_dir = record_dirs[0]
            routed = record_dir / f"{TOP}_post_route.v"
            self.assertEqual(invocations, [[], ["--netlist", str(routed)]])

            preflight = _run_real_checker(NETLIST)
            self.assertIn(preflight, result.stdout)
            transcript = (record_dir / "schematic-parity.txt").read_text(
                encoding="utf-8"
            )
            self.assertEqual(transcript, preflight + _run_real_checker(routed))
            self.assertIn(OK_VERDICT, transcript)
            self.assertIn(FAIL_VERDICT, transcript)
            self.assertIn("xand_seln0.B", transcript)
            self.assertEqual(
                (reports_dir / "LATEST").read_text(encoding="utf-8"),
                f"{STALE_RECORD}\n",
            )
            self.assertFalse((record_dir / "record.md").exists())
            self.assertEqual(os.listdir(capture_dir), [])


if __name__ == "__main__":
    unittest.main()
