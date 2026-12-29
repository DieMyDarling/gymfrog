"""Versioned heuristic participation scores; never EMG or physiological load.

All 36 active variants are mapped. Retired entries remain unknown, never zero.
One logical planned set counts once, irrespective of dumbbell count/side mode.
"""

import json
from pathlib import Path

_DATA = json.loads(
    Path(__file__).with_name("muscle_profiles.json").read_text(encoding="utf-8")
)
MODEL_VERSION = _DATA["model_version"]
ROLE_WEIGHTS = {"primary": 1.0, "secondary": 0.5, "stabilizer": 0.25}
MUSCLES = _DATA["muscles"]
PROFILES = _DATA["profiles"]


def muscle_profile(exercise_id):
    profile = PROFILES.get(exercise_id)
    if profile is None:
        return None
    return {
        "model_version": MODEL_VERSION,
        "status": "pilot",
        "variant": profile["variant"],
        "sources": profile["sources"],
        "notes": profile["notes"],
        "reviewed_on": _DATA["reviewed_on"],
        "contributions": [
            {
                "muscle_id": muscle,
                "name": MUSCLES[muscle],
                "role": role,
                "coefficient": weight,
            }
            for role, weight in ROLE_WEIGHTS.items()
            for muscle in profile[role]
        ],
    }
