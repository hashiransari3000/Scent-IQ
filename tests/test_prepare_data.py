import unittest

import pandas as pd

from scentiq.prepare_data import clean_scent_list, clean_vote_counts, label_wear_time


class PreparationTests(unittest.TestCase):
    def test_weighted_notes_are_normalized_without_dropping_zero_weight_notes(self):
        self.assertEqual(
            clean_scent_list("Orange:100 | Bergamot:28 | orange:17 | Musk:0 |"),
            "bergamot|musk|orange",
        )

    def test_invalid_vote_counts_are_missing_and_zero_is_retained(self):
        source = pd.Series(["-1", "oops", "", "0", "1.5", "12"], dtype="string")
        expected = pd.Series([pd.NA, pd.NA, pd.NA, 0, pd.NA, 12], dtype="Int64")
        pd.testing.assert_series_equal(clean_vote_counts(source), expected)

    def test_label_boundaries_and_missing_votes(self):
        day = pd.Series([14, 6, 13, 13, 20, pd.NA], dtype="Int64")
        night = pd.Series([6, 14, 7, 6, 0, 50], dtype="Int64")
        total, labels = label_wear_time(day, night)
        pd.testing.assert_series_equal(
            total, pd.Series([20, 20, 20, 19, 20, pd.NA], dtype="Int64")
        )
        pd.testing.assert_series_equal(
            labels, pd.Series(["Day", "Night", "Either", pd.NA, "Day", pd.NA], dtype="string")
        )


if __name__ == "__main__":
    unittest.main()
