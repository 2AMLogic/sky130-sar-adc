"""The #811 batch replays of the two archived CDAC mismatch Monte Carlo campaigns. No simulation."""
import copy
import difflib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
FAMILY = SIM / "cdac-array-transfer"
sys.path.insert(0, str(FAMILY))
import replay_mc as replay

LANDED = {replay.AUGUST: "20261228-204505-5db9aaa5", replay.REGRADE: "20261228-204819-976fcee7"}


def changed_lines(a, b):
    return [line for line in difflib.ndiff(a.splitlines(), b.splitlines()) if line.startswith("+ ")]


class DeckTest(unittest.TestCase):
    def test_only_section_seed_header_and_pdk_root_change(self):
        for source in replay.SOURCES.values():
            base = replay.archived_deck(source)
            self.assertEqual(len(changed_lines(base, replay.draw_deck(base, "tt_mm", 1))), 1)  # .lib path
            other = changed_lines(base, replay.draw_deck(base, "tt", 7))
            self.assertEqual(len(other), 3)
            self.assertIn(f"+ .lib {replay.LIB} tt", other)
            self.assertIn("+ .option rndseed=7", other)

    def test_an_unrecognised_archive_is_refused(self):
        base = replay.archived_deck(replay.AUGUST).replace(".option rndseed=1\n", "")
        with self.assertRaises(ValueError):
            replay.draw_deck(base, "tt", 2)

    def test_a_superseded_target_is_not_replayed_again(self):
        for target, successor in LANDED.items():
            with self.assertRaisesRegex(ValueError, successor):
                replay.build_inputs(target)

    def test_request_is_the_full_population_with_the_thread_pin(self):
        with patch.object(replay, "require_head"):
            files = replay.build_inputs(replay.REGRADE)
        request = json.loads(files["request.json"])
        self.assertEqual(len(request["decks"]), 80)
        self.assertTrue(files["spiceinit"].startswith(f"{replay.THREAD_PIN}\n"))
        self.assertTrue(files["spiceinit"].endswith((SIM / "spiceinit").read_text()))


class LandedReplayTest(unittest.TestCase):
    """Each committed successor still qualifies against its own archive."""

    def archive(self, target):
        record_id = LANDED[target]
        corners = FAMILY / "corners" / record_id
        report = json.loads((corners / "report.json").read_text())
        with patch.object(replay, "require_head"):
            files = replay.build_inputs(target)
        logs = {uid: (FAMILY / "mc-draws" / record_id / f"{uid}.log").read_text()
                for uid, *_ in replay.unit_ids()}
        return record_id, corners, report, files, logs

    def test_decks_environment_and_readings(self):
        for target in LANDED:
            with self.subTest(target=target):
                record_id, corners, report, files, logs = self.archive(target)
                replay.worker_info(report)
                self.assertEqual({u["id"]: u["deck_sha256"] for u in report["units"]},
                                 {uid: replay.evidence.sha256_text(files[f"{uid}.spice"])
                                  for uid, *_ in replay.unit_ids()})
                comparison = replay.compare(replay.SOURCES[target], logs)
                self.assertEqual((comparison["pairs_compared"], comparison["pairs_differing"]), (3520, 0))
                self.assertEqual(comparison, json.loads((corners / "compare.json").read_text()))
                record = (FAMILY / "records" / f"{record_id}.md").read_text()
                self.assertIn(f"- **Supersedes**: {target}\n", record)
                self.assertIn(report["environment"]["engine_build"]["binary_sha256"], record)

    def test_incomplete_or_foreign_reports_are_refused(self):
        _, _, report, _, _ = self.archive(replay.AUGUST)
        breakers = (
            lambda r: r["environment"]["remote"].update(state="failed"),
            lambda r: r["environment"]["engine_build"].update(binary_sha256=None),
            lambda r: r["environment"]["remote"]["capacity_wait"].update(requested_s=0),
            lambda r: r["environment"]["remote"]["worker_environment"]["pdk"].update(stamp_text="open_pdks 0"),
        )
        for breaker in breakers:
            broken = copy.deepcopy(report)
            breaker(broken)
            with self.assertRaises(ValueError):
                replay.worker_info(broken)
        for change in ({"status": "timeout", "exit_code": None, "timed_out": True}, {"deck_sha256": "0" * 64}):
            broken = copy.deepcopy(report)
            broken["units"][0].update(change)
            with patch.object(replay, "require_head"):
                files = replay.build_inputs(replay.AUGUST)
            with self.assertRaises(ValueError):
                replay.read_draws(broken, Path("/nonexistent"), files)


if __name__ == "__main__":
    unittest.main()
