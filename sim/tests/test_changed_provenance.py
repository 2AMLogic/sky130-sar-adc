"""Exercise the pull-request scan with the signoff job's pinned grader."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "signoff/check-changed-provenance.sh"
KLT = os.environ.get("KLT") or shutil.which("klt")


@unittest.skipUnless(KLT and shutil.which("jq"), "requires klt and jq")
class ChangedProvenanceTest(unittest.TestCase):
    def test_scan_reads_link_text_and_ignores_unchanged_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True)

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.org")
            historical = root / "signoff/evidence/old.txt"
            historical.parent.mkdir(parents=True)
            historical.write_text("/home/example/private")
            git("add", ".")
            git("commit", "-qm", "Historical evidence")

            def scan():
                git("add", ".")
                git("commit", "-qm", "Add evidence link")
                return subprocess.run(
                    ["bash", SCRIPT], cwd=root, capture_output=True, text=True,
                    env={**os.environ, "KLT": str(Path(KLT).resolve())},
                )

            historical.with_name("relative").symlink_to(historical.name)
            clean = scan()
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            self.assertEqual(json.loads(clean.stdout)["leak_count"], 0)

            snapshot = root / "sim/adc/netlist-snapshots/corners/top plate.spice"
            snapshot.parent.mkdir(parents=True)
            snapshot.symlink_to("/home/example/clean.spice")
            result = scan()
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertEqual(json.loads(result.stdout)["files"], [str(snapshot.relative_to(root))])
