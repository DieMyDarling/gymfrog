"""Convert a portable exercise log into the GymFrog engine's set snapshots."""

import json
from math import isfinite
from pathlib import Path

from .analytics import ACTIVITIES, EFFORT, calories, load_summary
from .reporting import completed_exercises

EXERCISES = json.loads(Path(__file__).with_name("exercises.json").read_text("utf-8"))
REGION_NAMES = {
    "Спина": "Back",
    "Корпус": "Core",
    "Руки": "Arms",
    "Ягодицы": "Glutes",
    "Грудь": "Chest",
    "Ноги": "Legs",
    "Плечи": "Shoulders",
}


def fields(obj, allowed, location):
    if not isinstance(obj, dict):
        raise ValueError(f"{location} must be an object")
    extra = obj.keys() - allowed
    if extra:
        raise ValueError(f"{location}: unknown fields {sorted(extra)}")


def number(value, key, upper, *, integer=False):
    if type(value) not in (int, float) or not 0 < value <= upper or not isfinite(value):
        raise ValueError(f"{key} must be positive and at most {upper}")
    if integer and type(value) is not int:
        raise ValueError(f"{key} must be an integer")
    if not integer and round(value, 2) != value:
        raise ValueError(f"{key} supports up to two decimals")
    return value


def context_for(data):
    activity = data.get("activity", "unknown")
    if not isinstance(activity, str) or activity not in {*ACTIVITIES, "unknown"}:
        raise ValueError("Invalid activity")
    context = {"activity": activity}
    if "mass_kg" in data:
        context["body_mass"] = {"kg": number(data["mass_kg"], "mass_kg", 500)}
    if "age" in data:
        age = number(data["age"], "age", 120, integer=True)
        context.update(
            age_years=age, age_band="adult_19_59" if 19 <= age <= 59 else "other"
        )
    if "sex" in data:
        if data["sex"] not in ("male", "female"):
            raise ValueError("Use male or female for the resting equation, or omit sex")
        context["calculation_sex"] = data["sex"]
    if "height_cm" in data:
        context["height_cm"] = number(data["height_cm"], "height_cm", 300, integer=True)
    return context


def parse_sets(records):
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        raise ValueError("Supply 1 to 1000 sets")
    steps = []
    counts = {}
    for index, record in enumerate(records, 1):
        where = f"Set {index}"
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("id"), str)
            or record["id"] not in EXERCISES
        ):
            raise ValueError(f"{where}: unknown exercise ID")
        key = record["id"]
        item = EXERCISES[key]
        mode = item["mode"]
        timed = item["measurement"] == "time"
        unit = "seconds" if timed else "reps"
        allowed = {"id", unit, "effort"}
        if mode != "bodyweight":
            allowed.add("kg")
        fields(record, allowed, where)
        amount = number(
            record.get(unit), f"{where} {unit}", 21600 if timed else 1000, integer=True
        )
        kg = (
            0 if mode == "bodyweight" else number(record.get("kg"), f"{where} kg", 1000)
        )
        effort = record.get("effort", "unknown")
        if not isinstance(effort, str) or effort not in {
            *EFFORT,
            "unknown",
            "breathing",
        }:
            raise ValueError(f"{where}: invalid effort")
        counts[key] = counts.get(key, 0) + 1
        steps.append(
            {
                "exercise_id": key,
                "exercise_instance": key,
                "name": item["name"],
                "measurement": item["measurement"],
                "load_mode": mode,
                "set_number": counts[key],
                "actual": {unit: amount, "weight": str(kg), "effort": effort},
            }
        )
    return steps


def analyze(data):
    """Analyze completed sets. No user identity, network or current profile required."""
    fields(
        data,
        {
            "name",
            "mass_kg",
            "age",
            "height_cm",
            "sex",
            "activity",
            "duration_s",
            "sets",
        },
        "Session",
    )
    name = data.get("name", "Workout")
    if not isinstance(name, str) or not name.strip() or len(name) > 100:
        raise ValueError("Use a session name of 1–100 characters")
    context = context_for(data)
    steps = parse_sets(data.get("sets"))
    duration = (
        number(data["duration_s"], "duration_s", 86400, integer=True)
        if "duration_s" in data
        else None
    )
    if duration and sum(s["actual"].get("seconds", 0) for s in steps) > duration:
        raise ValueError("Timed holds exceed the session duration")
    summary = load_summary(steps, context)
    exercises = completed_exercises(steps)
    for row in exercises:
        key = row["exercise_id"]
        row["ru"] = EXERCISES[key]["ru"]
        row["mode"] = EXERCISES[key]["mode"]
        row["weights"] = [
            s["actual"]["weight"] for s in steps if s["exercise_id"] == key
        ]
        row["regions"] = load_summary(
            [s for s in steps if s["exercise_id"] == key], context
        )["regions"]
    return {
        "name": name,
        "exercises": exercises,
        "energy": calories(context, duration),
        "summary": summary,
        "region_names": REGION_NAMES,
    }
