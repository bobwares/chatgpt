import copy
import unittest

from predicted_personal_rating import _select_movie, predictedPersonalRating


def movie(fit=95.5, coverage=100):
    return {
        "id": "tt1234567", "title": "The Test Movie", "year": 2001, "type": "Movie",
        "aliases": ["A Verified Alias"],
        "decision": {
            "hard_rules_cleared": True, "metadata_verified": True,
            "score": {"id": "tt1234567", "score": fit, "coverage": coverage},
        },
    }


class PredictionTests(unittest.TestCase):
    def test_personal_scale_and_historical_boundary_examples(self):
        for fit, expected in (
            (100, "Great"), (95.5, "Great"), (88, "Great / Good"),
            (82, "Great / Good"), (81.9, "Good"), (70, "Good / OK"), (60, "OK"),
            (45, "OK / Poor"), (37, "Poor"), (30, "Poor / Bad"), (23, "Bad"),
            (15, "Bad / Bomb"), (0, "Bomb"),
        ):
            with self.subTest(fit=fit):
                self.assertEqual(predictedPersonalRating(movie(fit))["predictedRating"], expected)

    def test_live_minimum_and_missing_evidence(self):
        candidate = movie(100, 75)
        self.assertEqual(predictedPersonalRating(candidate)["predictedRating"], "Great")
        candidate["minimum_coverage"] = 80
        self.assertIsNone(predictedPersonalRating(candidate)["predictedRating"])
        self.assertIsNone(predictedPersonalRating(movie(None, 0))["predictedRating"])

    def test_assessments_reuse_existing_weighted_scorer(self):
        m = movie()
        m.update(m.pop("decision"))
        del m["score"]
        m["minimum_coverage"] = 25
        m["assessments"] = {"character_development": {
            "value": 4, "note": "Character change supported by the source.", "sources": ["film record"]}}
        result = predictedPersonalRating(m)
        self.assertEqual((result["personalFit"], result["evidenceCoverage"], result["predictedRating"]),
                         (80, 25, "Good"))

    def test_legacy_earned_points_normalize_for_coverage(self):
        m = movie(None, 80)
        m["decision"]["score"]["earned_points"] = 56
        self.assertEqual(predictedPersonalRating(m)["predictedRating"], "Good / OK")

    def test_provenance_exclusions_and_read_only(self):
        m = movie()
        m.update({"imdbRating": 9.9, "Rating": "Bomb"})
        before = copy.deepcopy(m)
        self.assertEqual(predictedPersonalRating(m)["predictedRating"], "Great")
        self.assertEqual(m, before)
        m["decision"]["score"] = None
        self.assertIsNone(predictedPersonalRating(m)["predictedRating"])
        m = movie()
        m["decision"]["stage"] = "exclusion"
        self.assertEqual(predictedPersonalRating(m)["status"], "ineligible")
        m = movie()
        m["decision"]["hard_rules_cleared"] = False
        self.assertIsNone(predictedPersonalRating(m)["predictedRating"])
        m = movie()
        m["decision"]["score"]["id"] = "tt7654321"
        self.assertIsNone(predictedPersonalRating(m)["predictedRating"])

    def test_report_selector_handles_remakes_aliases_and_profile_coverage(self):
        original = movie(70, 75)
        remake = {**movie(), "id": "tt7654321", "year": 2024}
        report = {"settings": {"minimum_coverage": 80}, "candidates": [original, remake]}
        self.assertRaisesRegex(ValueError, "Multiple movies", _select_movie, report, "The Test Movie")
        self.assertRaisesRegex(ValueError, "not in this report", _select_movie, report, "Unlisted film")
        for selector in ["The Test Movie (2001)", "A Verified Alias (2001)",
                         "https://www.imdb.com/title/tt1234567/"]:
            selected = _select_movie(report, selector)
            self.assertEqual(selected["id"], original["id"])
            self.assertIsNone(predictedPersonalRating(selected)["predictedRating"])

    def test_invalid_evidence_is_never_a_label(self):
        for value in [True, 101, float("nan")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    predictedPersonalRating(movie(value))
        m = movie(100)
        m["decision"]["score"]["earned_points"] = 10
        with self.assertRaises(ValueError):
            predictedPersonalRating(m)


if __name__ == "__main__":
    unittest.main()
