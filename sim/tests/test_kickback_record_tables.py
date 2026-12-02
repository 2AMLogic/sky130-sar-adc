"""Verify the peak and recovery tables in both kickback evidence records."""

import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comparator-decision"))

from comparator_campaigns import kickback, kickback_neutralized
from harness import evidence


class TestKickbackRecordTables(unittest.TestCase):
    def test_both_writers_preserve_table_bytes(self):
        positive = kickback.KickbackPoint(
            vindiff_mv=50.0,
            peak_pos_dev_v=0.01678923,
            peak_pos_time_ns=None,
            peak_pos_pin="VINN",
            peak_neg_dev_v=-0.07012345,
            peak_neg_time_ns=5.1084,
            peak_neg_pin="VINP",
            peak_cm_pos_dev_v=0.00123456,
            peak_cm_pos_time_ns=None,
            peak_cm_neg_dev_v=-0.02012345,
            peak_cm_neg_time_ns=5.1278,
            peak_diff_pos_dev_v=0.00843219,
            peak_diff_pos_time_ns=7.0768,
            peak_diff_neg_dev_v=-0.00567891,
            peak_diff_neg_time_ns=5.0829,
            recovery=[
                kickback.KickbackRecoveryPoint("late", 10.0097, -0.000321, 0.000123),
                kickback.KickbackRecoveryPoint("early", 6.0003, 0.001231, -0.002341),
            ],
            log_text="synthetic",
        )
        control = replace(
            positive,
            vindiff_mv=0.0,
            peak_pos_pin="VINP",
            peak_pos_time_ns=5.0368,
            peak_neg_pin="VINN",
            peak_neg_time_ns=None,
            recovery=[
                kickback.KickbackRecoveryPoint("early", 6.0004, 0.0, -0.00123456)
            ],
        )
        expected = [
            b"""| Vindiff (mV) | peak+ (mV) | pin / time (ns) | peak- (mV) | pin / time (ns) | CM+ (mV) @ t (ns) | CM- (mV) @ t (ns) | diff+ (mV) @ t (ns) | diff- (mV) @ t (ns) |
|---|---|---|---|---|---|---|---|---|
| +0.0000 | +16.7892 | VINP @ 5.037 | -70.1235 | VINN @ n/a | +1.2346 @ n/a | -20.1235 @ 5.128 | +8.4322 @ 7.077 | -5.6789 @ 5.083 |
| +50.0000 | +16.7892 | VINN @ n/a | -70.1235 | VINP @ 5.108 | +1.2346 @ n/a | -20.1235 @ 5.128 | +8.4322 @ 7.077 | -5.6789 @ 5.083 |""",
            b"""| Vindiff (mV) | pick-off | t (ns) | CM deviation (mV) | differential deviation (mV) |
|---|---|---|---|---|
| +0.0000 | early | 6.000 | +0.0000 | -1.2346 |
| +50.0000 | late | 10.010 | -0.3210 | +0.1230 |
| +50.0000 | early | 6.000 | +1.2310 | -2.3410 |""",
        ]

        for writer in (
            kickback.write_kickback_evidence,
            kickback_neutralized.write_kickback_neutralized_evidence,
        ):
            with self.subTest(writer=writer.__name__), TemporaryDirectory() as tmp:
                prov = evidence.ProvenanceInfo(
                    "test", Path(tmp) / "record.md", "", "", ""
                )
                with patch.object(evidence, "open_record", return_value=(prov, [])):
                    record = writer([positive, control], "tt", 27.0).read_bytes()
                tables = [
                    block for block in record.split(b"\n\n") if block.startswith(b"|")
                ]
                self.assertEqual(tables, expected)
