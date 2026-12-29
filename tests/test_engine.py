import json
import unittest
from pathlib import Path

from gymfrog import analyze
from gymfrog.__main__ import html_report
from gymfrog.muscles import MUSCLES, PROFILES
from gymfrog.reporting import REGIONS
from gymfrog.session import EXERCISES


def example(name):
    return json.loads(Path("examples", name + ".json").read_text("utf-8"))


class EngineTests(unittest.TestCase):
    def test_map_partitions(self):
        members = [muscle for group in REGIONS.values() for muscle in group]
        self.assertCountEqual(members, MUSCLES.keys())
        self.assertEqual(len(EXERCISES), 36)
        self.assertEqual(EXERCISES.keys(), PROFILES.keys())

    def test_every_exercise_conserves_volume(self):
        for key, entry in EXERCISES.items():
            with self.subTest(key=key):
                record = {"id": key}
                if entry["measurement"] == "time":
                    record["seconds"] = 15
                else:
                    record["reps"] = 9
                if entry["mode"] != "bodyweight":
                    record["kg"] = 4.25
                result = analyze({"mass_kg": 70, "sets": [record]})["summary"]
                self.assertTrue(result["regions"])
                for column, total in [
                    ("modeled_kg_reps", "combined"),
                    ("allocated_kg", "external"),
                ]:
                    rounded = sum(row[column] for row in result["regions"])
                    self.assertAlmostEqual(
                        rounded, result["movement_totals"][total], delta=0.036
                    )

    def test_changing_weight_and_body_mass(self):
        data = example("full-body")
        result = analyze(data)["summary"]
        totals = result["movement_totals"]
        self.assertEqual([row["volume"] for row in result["squat_sets"]], [830.4, 732])
        self.assertEqual(
            (totals["external"], totals["body"], totals["combined"]),
            (920, 1258.4, 2178.4),
        )
        self.assertEqual(result["regions"][0]["modeled_kg_reps"], 735.77)
        data["mass_kg"] = 75
        updated = analyze(data)["summary"]["movement_totals"]
        self.assertEqual(updated["external"], 920)
        self.assertAlmostEqual(updated["combined"] - totals["combined"], 10 * 0.88 * 22)

    def test_rounds_and_sides(self):
        result = analyze(example("circuit"))
        self.assertEqual(
            [e["sets"] for e in result["exercises"]],
            [[16, 14, 14], [10, 9, 8], [30, 25, 20]],
        )
        self.assertEqual(result["summary"]["movement_totals"]["external"], 206)
        self.assertEqual(result["energy"]["rest_method"], "standard_met")

    def test_time_and_unknown_energy(self):
        result = analyze(example("bodyweight"))
        self.assertEqual(result["summary"]["movement_totals"]["combined"], 0)
        self.assertTrue(result["summary"]["regions"][0]["score"])
        self.assertIsNone(result["energy"]["active_kcal"])

    def test_duration_and_weights_are_independent(self):
        data = example("full-body")
        data["sets"][0]["kg"] = 10
        result = analyze(data)
        self.assertEqual(result["energy"]["active_kcal"], 45.2)
        self.assertEqual(result["energy"]["gross_kcal"], 59.72)
        self.assertEqual(result["summary"]["movement_totals"]["external"], 1016)
        data["age"] = 60
        self.assertIsNone(analyze(data)["energy"]["gross_kcal"])

    def test_reject_ambiguous_sets(self):
        for record in [
            {"id": "ex-31", "reps": 1, "kg": 0},
            {"id": "ex-41", "reps": 4},
            {"id": "ex-11", "kg": 7, "reps": 4},
            {"id": "ex-11", "reps": True},
            {"id": "ex-31", "kg": float("nan"), "reps": 1},
            {"id": "unknown"},
        ]:
            with self.subTest(record=record), self.assertRaises(ValueError):
                analyze({"sets": [record]})

    def test_title_cannot_escape_embedded_json(self):
        data = example("full-body")
        data["name"] = "</script><script>window.injected=true</script>"
        self.assertNotIn(data["name"], html_report(analyze(data)))
