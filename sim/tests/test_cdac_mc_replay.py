"""The #811 batch replays of the two archived CDAC mismatch Monte Carlo campaigns. No simulation."""
import contextlib
import copy
import difflib
import json
import shutil
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
FAMILY = SIM / "cdac-array-transfer"
sys.path.insert(0, str(FAMILY))
import replay_mc as replay

LANDED = {replay.AUGUST: "20261228-204505-5db9aaa5", replay.REGRADE: "20261228-204819-976fcee7"}


def changed_lines(a, b):
    return [line for line in difflib.ndiff(a.splitlines(), b.splitlines()) if line.startswith("+ ")]


def archive(target):
    record_id = LANDED[target]
    corners = FAMILY / "corners" / record_id
    report = json.loads((corners / "report.json").read_text())
    with patch.object(replay, "require_head"):
        files = replay.build_inputs(target)
    logs = {uid: (FAMILY / "mc-draws" / record_id / f"{uid}.log").read_text()
            for uid, *_ in replay.unit_ids()}
    return record_id, corners, report, files, logs


def restore_streams(out, report, logs):
    # Only concatenated logs survive in git. Present the same bytes through the unit-local streams.
    for unit in report["units"]:
        stdout = out / unit["stdout"]
        stdout.parent.mkdir(parents=True)
        stdout.write_text(logs[unit["id"]])
        (out / unit["stderr"]).write_text("")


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

    def test_decks_environment_and_readings(self):
        for target in LANDED:
            with self.subTest(target=target), tempfile.TemporaryDirectory() as out:
                record_id, corners, report, files, logs = archive(target)
                replay.worker_info(report)
                restore_streams(Path(out), report, logs)
                result, checked_logs = replay.read_draws(report, Path(out), files)
                self.assertEqual(logs, checked_logs)
                comparison = replay.compare(replay.SOURCES[target], logs)
                self.assertEqual((comparison["pairs_compared"], comparison["pairs_differing"]), (3520, 0))
                self.assertEqual(comparison, json.loads((corners / "compare.json").read_text()))
                record = (FAMILY / "records" / f"{record_id}.md").read_text()
                self.assertIn(f"- **Supersedes**: {target}\n", record)
                self.assertIn(report["environment"]["engine_build"]["binary_sha256"], record)
                snapshot = files["draw_0_seed1.spice"]
                old_stats = replay.statistics_of(replay.mc.reanalyze_from_logs(replay.SOURCES[target]).draws)
                envelope = json.loads((FAMILY / "yield-reports" / f"{record_id}.json").read_text())
                lines, ok = replay.record_lines(target, record_id, result, comparison, old_stats,
                                                replay.old_yield_values(target), envelope, snapshot)
                self.assertTrue(ok)
                self.assertEqual(record.partition("## Environment")[0], "\n".join(lines) + "\n")
                self.assertIn("11.32%, above the 10% relative precision goal", record)
                self.assertIn("historical limit (±1.0 LSB), 33/40 draws are within the DNL limit and 37/40", record)
                self.assertIn("DR-007 candidate limit (±2.0 LSB), 40/40 draws are within the DNL limit and 40/40", record)
                pvt_id = "20260827-213107-e13bc1e" if target == replay.AUGUST else "20261228-162006-c98d27e1"
                self.assertIn(f"(../records/{pvt_id}.md)", record)

    def test_pvt_citation_rejects_mixed_plates(self):
        deck = replay.archived_deck(replay.AUGUST).replace("W=1.8988", "W=1.9000", 1)
        with self.assertRaisesRegex(ValueError, "no matching PVT"):
            replay.pvt_citation(deck)

    def test_incomplete_or_foreign_reports_are_refused(self):
        _, _, report, _, _ = archive(replay.AUGUST)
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

    def test_streams_must_resolve_inside_the_expected_unit(self):
        _, _, report, files, logs = archive(replay.REGRADE)
        unit, other = report["units"][:2]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            restore_streams(out, report, logs)
            outside = Path(tmp) / "unrelated.log"
            outside.write_text("unrelated")
            for stream in ("stdout", "stderr"):
                link = out / unit["id"] / f"{stream}.link"
                link.symlink_to(outside)
                for wrong in (other[stream], str(outside), str(link)):
                    with self.subTest(stream=stream, path=wrong), self.assertRaisesRegex(ValueError, stream):
                        replay.unit_log({**unit, stream: wrong}, out, files[unit["deck"]])
            # A symlink for the entire unit must not redirect both streams.
            shutil.rmtree(out / unit["id"])
            (out / unit["id"]).symlink_to(out / other["id"], target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "stdout"):
                replay.unit_log(unit, out, files[unit["deck"]])

    def test_circuit_header_must_identify_one_matching_seed_and_corner(self):
        _, _, report, files, logs = archive(replay.REGRADE)
        unit = report["units"][0]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stdout, stderr = out / unit["stdout"], out / unit["stderr"]
            stdout.parent.mkdir()
            stderr.write_text("worker diagnostics\n")
            for wrong in ("draw_1_seed2", "negctrl_0_seed1"):
                with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "circuit header"):
                    stdout.write_text(logs[wrong])
                    replay.unit_log(unit, out, files[unit["deck"]])
            stdout.write_text(logs[unit["id"]])
            self.assertEqual(replay.unit_log(unit, out, files[unit["deck"]]),
                             logs[unit["id"]] + stderr.read_text())
            stderr.write_text(logs["draw_1_seed2"])
            with self.assertRaisesRegex(ValueError, "circuit header"):
                replay.unit_log(unit, out, files[unit["deck"]])


class PublicationTest(unittest.TestCase):
    """Publish the August job into a private family with its predecessor still at the head."""

    def setUp(self):
        record_id, corners, self.report, self.files, logs = archive(replay.AUGUST)
        contexts = contextlib.ExitStack()
        self.addCleanup(contexts.close)
        root = Path(contexts.enter_context(tempfile.TemporaryDirectory()))
        self.work = root / "job"
        self.family = root / "family"
        restore_streams(self.work / "out", self.report, logs)
        for name in ("report.json", "request.json"):
            shutil.copyfile(corners / name, self.work / name)
        for directory in ("records", "corners", "mc-draws", "yield-reports", "netlist-snapshots"):
            (self.family / directory).mkdir(parents=True)
        for directory, ext in (("records", "md"), ("yield-reports", "json")):
            shutil.copy(FAMILY / directory / f"{replay.AUGUST}.{ext}", self.family / directory)
        shutil.copytree(FAMILY / "mc-draws" / replay.AUGUST, self.family / "mc-draws" / replay.AUGUST)

        def archived_yield(measurements, output):
            # Stand in only for the external klt executable and its samples document.
            samples = {"measurements": measurements}
            self.assertEqual(samples, json.loads((FAMILY / "yield-reports" / f"{record_id}.samples.json").read_text()))
            output.with_suffix(".samples.json").write_text(json.dumps(samples))
            shutil.copyfile(FAMILY / "yield-reports" / f"{record_id}.json", output)
            return json.loads(output.read_text())

        contexts.enter_context(patch.object(replay, "FAMILY", self.family))
        contexts.enter_context(patch.object(replay.evidence, "run_klt_yield", side_effect=archived_yield))
        contexts.enter_context(patch.object(replay.mc, "klt_env_prose", return_value="fixture"))

    def publish(self):
        return replay.publish(replay.AUGUST, self.work, self.files, self.report)

    def test_partial_publication_preserves_preexisting_paths(self):
        for existing in ("mc-draws/collision", "corners/collision", "yield-reports/collision.json",
                         "yield-reports/collision.samples.json", "netlist-snapshots/collision.spice",
                         "records/collision.md"):
            with self.subTest(existing=existing):
                path = self.family / existing
                if path.suffix:
                    sentinel = path
                else:
                    path.mkdir()
                    sentinel = path / "prior.log"
                sentinel.write_text("prior evidence")
                with patch.object(replay.evidence, "new_record_id", return_value="collision"):
                    with self.assertRaises(FileExistsError):
                        self.publish()
                self.assertEqual(list(self.family.glob("*/collision*")), [path])
                self.assertEqual(sentinel.read_text(), "prior evidence")
                sentinel.unlink()
                if path.is_dir():
                    path.rmdir()

    def test_concurrent_publishers_produce_one_complete_successor(self):
        ready = threading.Barrier(2, timeout=20)

        def simultaneous_id():
            return f"successor-{ready.wait()}"

        with patch.object(replay.evidence, "new_record_id", side_effect=simultaneous_id):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(self.publish) for _ in range(2)]
        successes = [f for f in futures if f.exception() is None]
        failures = [f.exception() for f in futures if f.exception() is not None]
        self.assertEqual(len(successes), 1)
        self.assertTrue(successes[0].result())
        self.assertEqual(len(failures), 1)
        self.assertRegex(str(failures[0]), "already supersedes")
        record, = (self.family / "records").glob("successor-*.md")
        self.assertEqual({p.name.split(".")[0] for p in self.family.glob("*/successor-*")}, {record.stem})
        self.assertIn(f"- **Supersedes**: {replay.AUGUST}", record.read_text())
        self.assertEqual(len(list((self.family / "mc-draws" / record.stem).glob("*.log"))), 80)
        self.assertEqual({p.name for p in (self.family / "corners" / record.stem).iterdir()},
                         {"report.json", "request.json", "compare.json"})
        for directory, suffix in (("yield-reports", "json"), ("yield-reports", "samples.json"),
                                  ("netlist-snapshots", "spice")):
            self.assertGreater((self.family / directory / f"{record.stem}.{suffix}").stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
