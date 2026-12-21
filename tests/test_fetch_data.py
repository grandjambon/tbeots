import copy
import importlib.util
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "fetch_data.py"
SPEC = importlib.util.spec_from_file_location("fetch_data", MODULE_PATH)
fetch_data = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch_data)
FIXTURES = Path(__file__).parent / "fixtures"


class FetchDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.standings = cls.load("standings.json")
        cls.matches = cls.load("matches.json")
        cls.generated_at = datetime(2027, 3, 28, 18, 0, tzinfo=timezone.utc)

    @staticmethod
    def load(name):
        with (FIXTURES / name).open(encoding="utf-8") as source:
            return json.load(source)

    def build(self):
        return fetch_data.build_site_data(
            self.standings, self.matches, generated_at=self.generated_at
        )

    def test_selects_current_top_six_in_position_order(self):
        data = self.build()
        self.assertEqual([1, 2, 3, 4, 5, 6], [team["id"] for team in data["teams"]])
        self.assertEqual([1, 2, 3, 4, 5, 6], [team["position"] for team in data["teams"]])

    def test_calculates_maximum_points_and_title_status(self):
        data = self.build()
        self.assertEqual(95, data["teams"][0]["maximumPoints"])
        self.assertEqual(76, data["teams"][5]["maximumPoints"])
        self.assertEqual("alive", data["teams"][5]["titleStatus"])

        changed = copy.deepcopy(self.standings)
        changed["standings"][0]["table"][5]["points"] = 45
        data = fetch_data.build_site_data(changed, self.matches, generated_at=self.generated_at)
        self.assertEqual("eliminated", data["teams"][5]["titleStatus"])

    def test_filters_matches_not_involving_the_top_six(self):
        data = self.build()
        self.assertEqual([101, 102, 103, 104, 105], [item["id"] for item in data["fixtures"]])

    def test_converts_utc_to_london_across_dst_boundary(self):
        data = self.build()
        by_id = {fixture["id"]: fixture for fixture in data["fixtures"]}
        self.assertEqual("15:00", by_id[101]["kickoff"])
        self.assertEqual("16:00", by_id[102]["kickoff"])

    def test_only_publishes_scores_for_finished_or_awarded_matches(self):
        data = self.build()
        by_id = {fixture["id"]: fixture for fixture in data["fixtures"]}
        self.assertEqual({"home": 3, "away": 1}, by_id[101]["score"])
        self.assertIsNone(by_id[102]["score"])
        self.assertEqual({"home": 0, "away": 3}, by_id[105]["score"])

    def test_validates_and_writes_generated_data_atomically(self):
        data = self.build()
        fetch_data.validate_site_data(data, minimum_fixtures=1)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "site.json"
            fetch_data.write_json_atomic(data, output)
            self.assertEqual(1, json.loads(output.read_text(encoding="utf-8"))["schemaVersion"])

    def test_rejects_duplicate_match_ids(self):
        matches = copy.deepcopy(self.matches)
        matches["matches"][1]["id"] = matches["matches"][0]["id"]
        with self.assertRaises(fetch_data.DataValidationError):
            fetch_data.validate_source_data(
                self.standings, matches, minimum_teams=6, minimum_matches=1
            )

    def test_rejects_an_incomplete_source_response(self):
        with self.assertRaises(fetch_data.DataValidationError):
            fetch_data.validate_source_data(
                self.standings, {"matches": []}, minimum_teams=6, minimum_matches=1
            )


if __name__ == "__main__":
    unittest.main()
