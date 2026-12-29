"""Tests for the supply-impedance batch replay runner (#811)."""

from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "supply-impedance-sensitivity"))
sys.path.insert(0, str(SIM / "full-conversion-transient"))

import replay_supply_impedance as replay  # noqa: E402
from harness import evidence  # noqa: E402

#: A committed batch deck-list report on the target PDK, used as the envelope.
TEMPLATE = SIM / "full-conversion-transient/corners/20261229-144715-9dadbdb0/report.json"


class SupplyReplayTest(unittest.TestCase):
    def setUp(self):
        # A private copy of the pair campaign, with no successor yet.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        family = self.root / "family"
        target = replay.PAIR
        for name in (f"records/{target}.md", f"netlist-snapshots/{target}.spice"):
            (family / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(replay.FAMILY / name, family / name)
        shutil.copytree(replay.FAMILY / "corners" / target, family / "corners" / target)
        (family / "records/LATEST").write_text("unchanged\n")
        patcher = mock.patch.object(replay, "FAMILY", family)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.family, self.target = family, target

    def fake_batch(self):
        inputs = replay.make_inputs(self.target)
        reports = {}
        for job, files in inputs.items():
            report = json.loads(TEMPLATE.read_text())
            units = []
            for arm, cid in replay.campaign_jobs(self.target)[job]:
                uid = replay.unit_id(arm, cid)
                deck = files[f"{uid}.cir"]
                unit = copy.deepcopy(report["units"][0])
                unit.update(id=uid, deck=f"{uid}.cir", deck_sha256=evidence.sha256_text(deck),
                            stdout=f"{uid}/stdout.bin", stderr=f"{uid}/stderr.bin")
                unit_dir = self.root / "work" / job / "out" / uid
                unit_dir.mkdir(parents=True)
                old = (self.family / "corners" / self.target / f"{uid}.log").read_text()
                body = "".join(line for line in old.splitlines(True)
                               if not line.startswith("Circuit:"))
                (unit_dir / "stdout.bin").write_text(f"Circuit: {deck.splitlines()[0]}\n{body}")
                (unit_dir / "stderr.bin").write_text("")
                units.append(unit)
            report.update(units=units, unit_count=len(units))
            reports[job] = report
        return inputs, reports

    def test_decks_differ_from_the_archive_only_by_library_root_and_title(self):
        for job, files in replay.make_inputs(self.target).items():
            for arm, cid in replay.campaign_jobs(self.target)[job]:
                uid = replay.unit_id(arm, cid)
                new = files[f"{uid}.cir"].splitlines()[1:]
                old = (self.family / "corners" / self.target / f"{uid}.cir").read_text().splitlines()
                changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
                self.assertEqual(len(changed), 2)
                self.assertTrue(all("$PDK_ROOT/sky130A/" in b for _a, b in changed))

    def test_grid_jobs_hold_every_unit_once(self):
        jobs = replay.campaign_jobs(replay.GRID)
        units = [u for members in jobs.values() for u in members]
        self.assertEqual((len(jobs), len(units), len(set(units))), (3, 45, 45))

    def test_publish_mints_a_successor_and_leaves_latest(self):
        inputs, reports = self.fake_batch()
        record = replay.publish(self.target, self.root / "work", inputs, reports)
        text = record.read_text()
        self.assertEqual(evidence.record_field(text, "Supersedes"), self.target)
        self.assertIn("0 of 20 captured codes differ", text)
        self.assertEqual((self.family / "records/LATEST").read_text(), "unchanged\n")
        self.assertEqual(len(list((self.family / "corners" / record.stem).glob("*.log"))), 4)
        with self.assertRaisesRegex(ValueError, "already supersedes"):
            replay.make_inputs(self.target)

    def test_publish_refuses_a_wrong_worker_deck_and_writes_nothing(self):
        inputs, reports = self.fake_batch()
        reports["job1"]["units"][0]["deck_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "worker deck differs"):
            replay.publish(self.target, self.root / "work", inputs, reports)
        self.assertEqual(len(list((self.family / "records").glob("*.md"))), 1)


if __name__ == "__main__":
    unittest.main()
