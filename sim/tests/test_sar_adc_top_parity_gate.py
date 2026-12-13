"""Regression tests for layout/sar-adc-top/bin/run-flow.sh's composition
parity gate (issue #1279).

Exercises the real `run-flow.sh` entry point with downstream layout stages
stubbed while delegating `check-composition-parity.py` to the real checker so
every assertion runs against live checker behavior:

1. Success: negative control (`--self-test`) runs once, then live check runs
   once (two checker processes total, never four); the archived
   `composition-parity.txt` matches the console transcript verbatim (including
   the negative control's temp fixture path) and satisfies `render-record.py`'s
   verdict markers.
2. Negative-control failure: removing the expected `SELF_TEST_FROM` card exits
   1 before record creation, skips the live check (one invocation total), and
   surfaces the diagnostic.
3. Live-check failure: adding an extra top-level port passes `--self-test`,
   fails the live check (two invocations total), exits 1 before record
   creation, and surfaces the diagnostic.
"""

from __future__ import annotations

import importlib.util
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
RUN_FLOW = REPO_ROOT / "layout" / "sar-adc-top" / "bin" / "run-flow.sh"
FLOW_COMMON = REPO_ROOT / "layout" / "bin" / "_flow_common.sh"
REAL_CHECKER = (
    REPO_ROOT / "layout" / "sar-adc-top" / "bin" / "check-composition-parity.py"
)
RENDER_RECORD = REPO_ROOT / "layout" / "sar-adc-top" / "bin" / "render-record.py"
SPICE = REPO_ROOT / "design" / "sar_adc_top.spice"

SELF_TEST_CARD = (
    "xand_selp0 DOUT9 DOUT0 VGND VGND VPWR VPWR SELp0 sky130_fd_sc_hd__and2_1"
)
SUBCKT_HEADER = "**.subckt sar_adc_top "

SUB_BLOCK_GDS = {
    "cdac-array": "cdac_array.gds",
    "sampling-frontend": "sampling_frontend.gds",
    "comparator": "comparator.gds",
    "sar-sequencer": "sar_sequencer.gds",
    "top-glue": "top_glue.gds",
    "halflsb-offset": "halflsb_offset.gds",
}


def _make_executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _load_render_record():
    spec = importlib.util.spec_from_file_location("render_record_test", RENDER_RECORD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(REPO_ROOT / "layout" / "bin"))
    try:
        spec.loader.exec_module(module)
    finally:
        if sys.path and sys.path[0] == str(REPO_ROOT / "layout" / "bin"):
            sys.path.pop(0)
    return module


def _run_stubbed_flow(
    tmp: Path, spice_path: Path
) -> tuple[subprocess.CompletedProcess[str], list[list[str]], Path]:
    """Run the real `run-flow.sh` in a throwaway repo tree with downstream
    stages stubbed and a recording wrapper around the real parity checker."""
    subprocess.run(
        ["git", "init", "-q"],
        cwd=tmp,
        check=True,
    )
    subprocess.run(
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
        cwd=tmp,
        check=True,
    )

    layout_dir = tmp / "layout"
    top_dir = layout_dir / "sar-adc-top"
    bin_dir = top_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    (layout_dir / "bin").mkdir(parents=True, exist_ok=True)

    shutil.copy2(FLOW_COMMON, layout_dir / "bin" / "_flow_common.sh")
    shutil.copy2(RUN_FLOW, bin_dir / "run-flow.sh")

    for subdir, gds_name in SUB_BLOCK_GDS.items():
        rec_dir = layout_dir / subdir / "reports" / "stub-rec"
        rec_dir.mkdir(parents=True, exist_ok=True)
        (rec_dir / gds_name).write_bytes(b"")
        (layout_dir / subdir / "reports" / "LATEST").write_text(
            "stub-rec\n", encoding="utf-8"
        )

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
  gen)
    : > decap_unit.gds
    echo '{}'
    ;;
  draw)
    : > route.gds
    echo '{}'
    ;;
  gen-compose)
    : > gen_compose_0.gds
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
    if [[ -n "$out" ]]; then
      : > "$out"
    fi
    echo '{}'
    ;;
  drc|lvs)
    echo '{}'
    ;;
  *)
    echo '{}'
    ;;
esac
""",
    )

    _make_executable(
        layout_dir / ".venv" / "bin" / "python3",
        f'#!/usr/bin/env bash\nexec "{sys.executable}" "$@"\n',
    )

    invocations_log = tmp / "parity-invocations.jsonl"
    _make_executable(
        bin_dir / "check-composition-parity.py",
        f"""#!/usr/bin/env python3
import json, subprocess, sys
with open({str(invocations_log)!r}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")
proc = subprocess.run(
    [sys.executable, {str(REAL_CHECKER)!r}, "--spice", {str(spice_path)!r}, *sys.argv[1:]],
    cwd={str(REPO_ROOT)!r},
)
sys.exit(proc.returncode)
""",
    )

    for stub_name, body in {
        "build_layout.py": "#!/usr/bin/env python3\n",
        "restore-cap-device-class.py": "#!/usr/bin/env python3\nprint('{}')\n",
        "generate-lvs-reference.py": "#!/usr/bin/env python3\n",
        "probe-decap-sites.py": "#!/usr/bin/env python3\nprint('{}')\n",
        "generate-hollow-reference.py": "#!/usr/bin/env python3\n",
        "render-record.py": "#!/usr/bin/env python3\nprint('# stub record')\n",
    }.items():
        _make_executable(bin_dir / stub_name, body)

    env = dict(os.environ)
    env.pop("SAR_ADC_TOP_KLT", None)
    env.pop("DECAP_BASELINE_RECORD", None)

    result = subprocess.run(
        ["bash", str(bin_dir / "run-flow.sh")],
        capture_output=True,
        check=False,
        text=True,
        cwd=tmp,
        env=env,
    )

    invocations: list[list[str]] = []
    if invocations_log.exists():
        invocations = [
            json.loads(line)
            for line in invocations_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    return result, invocations, top_dir / "reports"


class SarAdcTopParityGateTest(unittest.TestCase):
    def test_success_runs_each_check_once_and_archives_console_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            result, invocations, reports_dir = _run_stubbed_flow(tmp, SPICE)

            self.assertEqual(
                result.returncode,
                0,
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
            )
            self.assertEqual(invocations, [["--self-test"], []])

            record_dirs = [p for p in reports_dir.iterdir() if p.is_dir()]
            self.assertEqual(len(record_dirs), 1)
            transcript = (record_dirs[0] / "composition-parity.txt").read_text(
                encoding="utf-8"
            )

            self.assertIn("--self-test: OK", transcript)
            self.assertIn("check-composition-parity.py: OK", transcript)
            self.assertNotIn("FAIL", transcript)
            self.assertIn("blocks:", transcript)
            self.assertIn("generated LVS", transcript)

            self.assertIn(transcript, result.stdout)

            render_record = _load_render_record()
            section = "\n".join(render_record._composition_section(transcript, {}))
            self.assertIn("`bin/check-composition-parity.py`: **OK**", section)
            self.assertIn("**caught**", section)

    def test_self_test_failure_skips_live_check_and_mints_no_record(self) -> None:
        text = SPICE.read_text(encoding="utf-8")
        self.assertIn(SELF_TEST_CARD, text)
        mutated = (
            "\n".join(line for line in text.splitlines() if SELF_TEST_CARD not in line)
            + "\n"
        )

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bad_spice = tmp / "sar_adc_top.spice"
            bad_spice.write_text(mutated, encoding="utf-8")

            result, invocations, reports_dir = _run_stubbed_flow(tmp, bad_spice)

            self.assertEqual(result.returncode, 1)
            self.assertEqual(invocations, [["--self-test"]])
            combined = result.stdout + result.stderr
            self.assertIn("--self-test:", combined)
            self.assertIn("no longer in", combined)
            self.assertFalse(reports_dir.exists())

    def test_live_check_failure_runs_control_first_and_mints_no_record(self) -> None:
        text = SPICE.read_text(encoding="utf-8")
        lines = text.splitlines()
        replaced = False
        for i, line in enumerate(lines):
            if line.startswith(SUBCKT_HEADER):
                lines[i] = line + " EXTRA_BOGUS_PORT"
                replaced = True
                break
        self.assertTrue(replaced, "top-level .subckt sar_adc_top header not found")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bad_spice = tmp / "sar_adc_top.spice"
            bad_spice.write_text("\n".join(lines) + "\n", encoding="utf-8")

            result, invocations, reports_dir = _run_stubbed_flow(tmp, bad_spice)

            self.assertEqual(result.returncode, 1)
            self.assertEqual(invocations, [["--self-test"], []])
            combined = result.stdout + result.stderr
            self.assertIn("--self-test: OK", combined)
            self.assertIn("FAIL", combined)
            self.assertIn("EXTRA_BOGUS_PORT", combined)
            self.assertFalse(reports_dir.exists())


if __name__ == "__main__":
    unittest.main()
