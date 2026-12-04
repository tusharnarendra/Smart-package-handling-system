import unittest

from analysis import classify
from analysis.loader import load_dataset
from analysis.events import extract_events
from analysis.features import run_features
from analysis.fusion import assess


def fake_rows(**flags):
    """Ten seconds of quiet log; flags give column values for a window, e.g. reed16_open=(2000, 4000)."""
    rows = []
    for t in range(0, 10001, 1000):
        row = {"elapsed": t, "event": "SNAPSHOT", "lid_open": 0, "tilt_abnormal": 0,
               "wall1_pressed": 0, "wall2_pressed": 0, "reed16_open": 0, "reed09_open": 0,
               "light_adc": 900, "light_delta": 0}
        for col, (a, b) in flags.items():
            if a <= t < b:
                row[col] = 1
        rows.append(row)
    return rows


class PipelineTests(unittest.TestCase):
    def test_quiet_run_scores_zero(self):
        rows = fake_rows()
        self.assertEqual(assess(rows, extract_events(rows)).score, 0)

    def test_lid_opening_scores(self):
        rows = fake_rows(lid_open=(2000, 4000))
        self.assertGreaterEqual(assess(rows, extract_events(rows)).score, 4)

    def test_features_count_events(self):
        rows = fake_rows(tilt_abnormal=(1000, 3000))
        self.assertEqual(run_features(rows)["tilt_n"], 1)

    def test_cut_points(self):
        self.assertEqual(classify.classify_score(0, (3, 9)), "gentle")
        self.assertEqual(classify.classify_score(5, (3, 9)), "medium")
        self.assertEqual(classify.classify_score(9, (3, 9)), "rough")

    def test_open_at_start_does_not_hide_a_later_opening(self):
        # Lid open at START, closed briefly, then opened again for 5 s.
        rows = fake_rows()
        for row in rows:
            row["lid_open"] = 1 if row["elapsed"] < 2000 or row["elapsed"] >= 3000 else 0
        result = assess(rows, extract_events(rows))
        self.assertTrue(classify.lid_opened(result))

    def test_short_reed_flicker_is_not_a_lid_opening(self):
        rows = fake_rows(lid_open=(2000, 3000))
        self.assertFalse(classify.lid_opened(assess(rows, extract_events(rows))))

    def test_one_minute_run_is_one_block(self):
        self.assertEqual(len(classify.split_blocks(fake_rows())), 1)

    def test_long_run_is_split_into_minute_blocks(self):
        rows = [{"elapsed": t * 1000} for t in range(0, 601)]   # 10 minutes
        blocks = classify.split_blocks(rows)
        self.assertEqual(len(blocks), 10)
        self.assertEqual(blocks[3][0]["elapsed"], 0)

    def test_trip_class(self):
        self.assertEqual(classify.trip_class(["gentle"] * 20), "gentle")
        self.assertEqual(classify.trip_class(["gentle"] * 19 + ["medium"]), "gentle")   # one jostle
        self.assertEqual(classify.trip_class(["gentle"] * 3 + ["medium"]), "medium")    # a quarter
        self.assertEqual(classify.trip_class(["gentle"] * 50 + ["rough"]), "rough")     # one incident
        self.assertEqual(classify.trip_class(["medium"]), "medium")

    def test_dataset_loads_and_uses_d2_for_lid(self):
        runs = load_dataset()
        self.assertGreater(len(runs), 30)
        for run in runs:
            for row in run["rows"]:
                self.assertEqual(row["lid_open"], row["reed16_open"])


if __name__ == "__main__":
    unittest.main()
