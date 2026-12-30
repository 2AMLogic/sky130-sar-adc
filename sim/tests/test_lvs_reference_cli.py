"""Exercise both standard-cell reference CLIs with isolated standalone defaults."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAYOUT = Path(__file__).resolve().parents[2] / "layout"


class LvsReferenceCli(unittest.TestCase):
    def test_standalone_and_report_destinations(self):
        for block in ("sar-sequencer", "top-glue"):
            with self.subTest(block=block), tempfile.TemporaryDirectory() as td:
                self.check_destinations(block, Path(td))

    def check_destinations(self, block, tmp):
        top = block.replace("-", "_")
        filename = f"{top}.lvs-reference.spice"
        # Copy the entry point so its real defaults land in this throwaway tree.
        script = tmp / "layout" / block / "bin" / "generate-lvs-reference.py"
        script.parent.mkdir(parents=True)
        shutil.copy2(LAYOUT / block / "bin" / script.name, script)
        (tmp / "layout" / "bin").symlink_to(LAYOUT / "bin")
        reports = LAYOUT / block / "reports"
        record = (reports / "LATEST").read_text().strip()
        routed = (reports / record / f"{top}_post_route.v").read_text()
        block_dir = script.parent.parent
        route_dir = block_dir / "requests" / ".klt" / "place-and-route"
        default_netlist = route_dir / f"{top}_post_route.v"
        route_dir.mkdir(parents=True)
        default_netlist.write_text(routed)

        # One synthetic transistor per cell makes instance names visible in SPICE.
        pdk = tmp / "pdk"
        cdl_dir = pdk / "sky130A" / "libs.ref" / "sky130_fd_sc_hd" / "cdl"
        cdl_dir.mkdir(parents=True)
        cdl = "".join(
            f".SUBCKT {cell} A VGND VNB VPB VPWR Y\n"
            "M1 Y A VGND VNB sky130_fd_pr__nfet_01v8 w=1 l=0.15\n.ENDS\n"
            for cell in sorted(set(re.findall(r"sky130_fd_sc_hd__\w+", routed)))
        )
        (cdl_dir / "sky130_fd_sc_hd.cdl").write_text(cdl)

        def generate(*args):
            result = subprocess.run(
                [sys.executable, script, *args], cwd=tmp, capture_output=True,
                env=dict(os.environ, PDK_ROOT=str(pdk), PDK="sky130A"), text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

        standalone = block_dir / "reference" / filename
        generate()
        original = standalone.read_bytes()
        renamed = tmp / "renamed.v"
        renamed.write_text(
            re.sub(r"(sky130_fd_sc_hd__inv_1\s+)", r"\1renamed_", routed, count=1)
        )
        generate(renamed)
        modified = standalone.read_bytes()
        self.assertIn(b"\nMrenamed_", modified)
        self.assertNotIn(b"\nMrenamed_", original)

        standalone.write_text("stale reference\n")
        generate("-o", filename)
        report = tmp / "another report" / filename
        generate(renamed, "--out", report)
        self.assertEqual((tmp / filename).read_bytes(), original)
        self.assertEqual(report.read_bytes(), modified)
        self.assertEqual(standalone.read_text(), "stale reference\n")
