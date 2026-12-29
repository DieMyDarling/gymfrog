"""User-facing body regions and a squat-only moving-mass proxy."""

import json
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path

from .muscles import muscle_profile

REGIONS = json.loads(
    Path(__file__).with_name("report_regions.json").read_text(encoding="utf8")
)
REGION = {muscle: region for region, muscles in REGIONS.items() for muscle in muscles}
# Concentric squat moving-mass approximation, not a knee force model.
SQUAT_MASS_FRACTION = Decimal("0.88")
SQUAT_SOURCE = "https://doi.org/10.3389/fspor.2026.1974999"


def completed_exercises(steps):
    """Actual set amounts grouped in order of first completion, including circuits."""
    exercises = {}
    for step in steps:
        actual = step.get("actual")
        if not actual or step.get("skipped"):
            continue
        measurement = step["measurement"]
        key = (step["exercise_id"], measurement)
        row = exercises.setdefault(
            key,
            {
                "exercise_id": step["exercise_id"],
                "name": step["name"],
                "measurement": measurement,
                "sets": [],
            },
        )
        if measurement == "time":
            amount = actual["seconds"]
        else:
            amount = actual["reps"] * (2 if step["load_mode"] == "per_side" else 1)
        row["sets"].append(amount)
    return list(exercises.values())


def with_report(summary, steps, context=None, *, allow_catalog=False):
    if not summary or summary.get("region_version") == "regions-v2":
        return summary
    from .analytics import external_volume

    assessments = {
        (w["exercise_id"], w["load_mode"]): deque(w["assessments"])
        for w in summary.get("workloads", [])
    }
    mass = (context or {}).get("body_mass")
    groups, squats = {}, []
    totals = {
        "rep_sets": [],
        "hold_sets": [],
        "external": Decimal(0),
        "body": Decimal(0),
    }
    for step in steps:
        values = step.get("planned") if summary.get("planned") else step.get("actual")
        if not values or step.get("skipped"):
            continue
        timed = step["measurement"] == "time"
        series = "hold_sets" if timed else "rep_sets"
        amount = (
            values["seconds"]
            if timed
            else values["reps"] * (2 if step["load_mode"] == "per_side" else 1)
        )
        totals[series].append(amount)
        volume = external_volume(step, values)
        totals["external"] += volume
        muscles = step.get("muscle_contributions")
        if muscles is None:
            if not allow_catalog:
                return summary
            profile = muscle_profile(step["exercise_id"])
            muscles = profile["contributions"] if profile else []
        weights = defaultdict(Decimal)
        roles = {}
        for m in muscles:
            group = REGION.get(m["muscle_id"])
            if group is None:
                return summary
            weight = Decimal(str(m["coefficient"]))
            weights[group] += weight
            if group not in roles or weight > roles[group][0]:
                roles[group] = (weight, m["role"])
        total = sum(weights.values())
        queue = assessments.get((step["exercise_id"], step["load_mode"]))
        factor = queue.popleft()["factor"] if queue else None
        if not total:
            continue
        body_volume = Decimal(0)
        if (
            step["exercise_id"] == "ex-31"
            and not timed
            and mass
            and (
                step["load_mode"] == "bodyweight"
                or step["load_mode"] == "pair"
                and volume > 0
            )
        ):
            body_volume = (
                Decimal(str(mass["kg"])) * SQUAT_MASS_FRACTION * values["reps"]
            )
        totals["body"] += body_volume
        combined = volume + body_volume
        for group, (coef, role) in roles.items():
            row = groups.setdefault(
                group,
                {
                    "muscle_id": "region:" + group,
                    "name": group,
                    "score": 0.0,
                    "allocated_kg": Decimal(0),
                    "modeled_kg_reps": Decimal(0),
                    "rep_sets": [],
                    "hold_sets": [],
                    "effort_score": None,
                    "unknown_sets": 0,
                    "hold_seconds": 0,
                    "bodyweight_reps": 0,
                    **{r + "_sets": 0 for r in ("primary", "secondary", "stabilizer")},
                    **{
                        r + "_effort": 0.0
                        for r in ("primary", "secondary", "stabilizer")
                    },
                },
            )
            row["score"] += float(coef)
            row[role + "_sets"] += 1
            row["allocated_kg"] += volume * weights[group] / total
            row["modeled_kg_reps"] += combined * weights[group] / total
            row[series].append(amount)
            if factor is None:
                row["unknown_sets"] += 1
            else:
                points = float(coef) * factor
                row["effort_score"] = (row["effort_score"] or 0) + points
                row[role + "_effort"] += points
            if step["measurement"] == "time":
                row["hold_seconds"] += values["seconds"]
            elif step["load_mode"] == "bodyweight":
                row["bodyweight_reps"] += values["reps"]
        if body_volume:
            quad = next((m for m in muscles if m["muscle_id"] == "quads"), None)
            if quad:
                squats.append(
                    {
                        "set_number": step["set_number"],
                        "reps": values["reps"],
                        "weight": values["weight"],
                        "volume": float(round(combined, 2)),
                        "quads": float(
                            round(
                                combined * Decimal(str(quad["coefficient"])) / total, 2
                            )
                        ),
                    }
                )
    for row in groups.values():
        for field in ("allocated_kg", "modeled_kg_reps"):
            row[field] = float(round(row[field], 2))
    totals["combined"] = totals["external"] + totals["body"]
    for field in ("external", "body", "combined"):
        totals[field] = float(round(totals[field], 2))
    return {
        **summary,
        "regions": sorted(
            groups.values(),
            key=lambda r: (-r["modeled_kg_reps"], -r["score"], r["name"]),
        ),
        "region_version": "regions-v2",
        "movement_totals": totals,
        "squat_sets": squats,
        "squat_source": SQUAT_SOURCE,
    }
