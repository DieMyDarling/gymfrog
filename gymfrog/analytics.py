"""Transparent estimates, not measured physiology. Persist finished results.

External volume is not energy; muscle role weights and effort bins are product
heuristics. Missing effort/mass/time remain unknown. Never infer personal max
from a best result, or extrapolate RIR to an unfamiliar weight.
"""

from collections import Counter
from decimal import Decimal

from .muscles import MODEL_VERSION as MAP_VERSION
from .muscles import muscle_profile
from .reporting import with_report

MODEL_VERSION = "fitness-load-energy-v1"
EFFORT = {"easy": 0.5, "moderate": 0.75, "hard": 1.0}
ACTIVITIES = {
    "strength": {
        "code": "02054",
        "met": 3.5,
        "name": "Силовая, несколько упражнений по 8–15 повторений",
    },
    "strength_vigorous": {"code": "02050", "met": 6.0, "name": "Интенсивная силовая"},
    "circuit": {"code": "02035", "met": 5.0, "name": "Умеренная круговая"},
    "light": {
        "code": "02024",
        "met": 2.8,
        "name": "Лёгкая гимнастика: скручивания, планка",
    },
    "bodyweight": {
        "code": "02056",
        "met": 3.0,
        "name": "Обычные упражнения с собственным весом",
    },
}
ENERGY_SOURCE = "https://pacompendium.com/conditioning-exercise/"


def calories(context, seconds, activity=None, duration_source="timer", performed=True):
    key = activity if activity is not None else context.get("activity", "unknown")
    category = ACTIVITIES.get(key)
    mass = context.get("body_mass")
    reason = (
        "no_work"
        if not performed
        else "body_mass"
        if not mass
        else "age_band"
        if context.get("age_band") != "adult_19_59"
        else "activity"
        if category is None
        else "duration"
        if not seconds or seconds > 21600
        else None
    )
    result = {
        "model_version": MODEL_VERSION,
        "reference": "2024 Adult Compendium, ages 19–59",
        "source": ENERGY_SOURCE,
        "activity": key,
        "category": category,
        "body_mass": mass,
        "duration_seconds": seconds,
        "duration_source": duration_source,
        "reason": reason,
        "active_kcal": None,
        "gross_kcal": None,
    }
    if reason is None:
        factor = (
            Decimal("3.5") * Decimal(str(mass["kg"])) / 200 * Decimal(str(seconds)) / 60
        )
        met = Decimal(str(category["met"]))
        rest = factor
        result["rest_method"] = "standard_met"
        sex, age, height = (
            context.get(k) for k in ("calculation_sex", "age_years", "height_cm")
        )
        if sex in ("male", "female") and age and 19 <= age <= 59 and height:
            # Mifflin et al. (1990), PMID 2305711. Subtract predicted resting energy over the recorded interval.
            daily = (
                10 * Decimal(str(mass["kg"]))
                + Decimal("6.25") * height
                - 5 * age
                + (5 if sex == "male" else -161)
            )
            if daily > 0:
                rest = daily * Decimal(str(seconds)) / 86400
                result.update(
                    rest_method="mifflin_st_jeor",
                    energy_model="met_gross_minus_predicted_rest_v1",
                    resting_kcal_day=float(daily),
                    rest_source="https://pubmed.ncbi.nlm.nih.gov/2305711/",
                )
        result.update(
            rest_kcal=float(rest.quantize(Decimal(".01"))),
            active_kcal=float(
                max(Decimal(0), met * factor - rest).quantize(Decimal(".01"))
            ),
            gross_kcal=float((met * factor).quantize(Decimal(".01"))),
        )
    return result


def external_volume(step, values):
    if step["load_mode"] == "bodyweight" or step["measurement"] == "time":
        return Decimal(0)
    multiplier = 2 if step["load_mode"] in ("pair", "per_side") else 1
    return Decimal(str(values["weight"])) * values["reps"] * multiplier


def mass_key(context):
    mass = context.get("body_mass")
    return Decimal(str(mass["kg"])) if mass else None


def observation_key(step, values):
    return (
        step["exercise_id"],
        step.get("variant"),
        step["load_mode"],
        step["measurement"],
        step["set_number"],
        step["planned"].get("rest", 0),
        values["seconds" if step["measurement"] == "time" else "reps"],
        Decimal(0)
        if step["load_mode"] == "bodyweight"
        else Decimal(str(values["weight"])),
    )


def observations(context, history):
    found = {}
    if mass_key(context) is None:
        return found
    for body in history:
        if mass_key(body.get("analytics_context", {})) != mass_key(context):
            continue
        for step in body["steps"]:
            actual = step.get("actual")
            if actual and actual.get("effort") in EFFORT:
                found.setdefault(observation_key(step, actual), actual["effort"])
    return found


def forecast(step, context, history):
    planned = step["planned"]
    effort = planned.get("effort", "unknown")
    if effort in EFFORT:
        return {"effort": effort, "factor": EFFORT[effort], "source": "planned"}
    if effort == "breathing":
        return {"effort": effort, "factor": None, "source": "breathing"}
    # Only exact, recent comparable observations: weight, count/time, mode,
    # ordinal set and known body mass. No e1RM/RIR extrapolation.
    observed = history.get(observation_key(step, planned))
    if observed:
        return {"effort": observed, "factor": EFFORT[observed], "source": "history"}
    reference = context.get("plank_reference_seconds")
    if step["exercise_id"] == "ex-41" and reference:
        ratio = planned["seconds"] / reference
        if ratio <= 1:
            effort = "easy" if ratio < 0.5 else "moderate" if ratio < 0.8 else "hard"
            return {
                "effort": effort,
                "factor": EFFORT[effort],
                "source": "plank_reference",
            }
    return {"effort": "unknown", "factor": None, "source": "unknown"}


def with_muscle_dose(summary, steps, *, allow_catalog=False):
    """Apportion dumbbell volume once per set using relative map coefficients."""
    if not summary or summary.get("dose_version"):
        return summary
    totals = {}
    for step in steps:
        values = step["planned"] if summary.get("planned") else step.get("actual")
        if not values or step.get("skipped"):
            continue
        contributions = step.get("muscle_contributions")
        if contributions is None:
            if not allow_catalog:
                return summary  # Older record without a frozen map.
            profile = muscle_profile(step["exercise_id"])
            contributions = profile["contributions"] if profile else []
        denominator = sum(Decimal(str(c["coefficient"])) for c in contributions)
        if not denominator:
            continue
        volume = external_volume(step, values)
        for c in contributions:
            dose = totals.setdefault(
                c["muscle_id"],
                {"allocated_kg": Decimal(0), "hold_seconds": 0, "bodyweight_reps": 0},
            )
            dose["allocated_kg"] += (
                volume * Decimal(str(c["coefficient"])) / denominator
            )
            if step["measurement"] == "time":
                dose["hold_seconds"] += values["seconds"]
            elif step["load_mode"] == "bodyweight":
                dose["bodyweight_reps"] += values["reps"]
    rows = []
    for row in summary["muscles"]:
        dose = totals.get(row["muscle_id"])
        if dose is None:
            return summary
        rows.append(
            {
                **row,
                **dose,
                "allocated_kg": float(dose["allocated_kg"].quantize(Decimal(".01"))),
            }
        )
    return {**summary, "muscles": rows, "dose_version": "relative-role-volume-v1"}


def load_summary(steps, context=None, history=(), planned=False):
    rows, workloads, sources = {}, {}, Counter()
    total = mapped = assessed = 0
    mapped_entries, entries, unmapped = set(), set(), []
    history_index = observations(context or {}, history) if planned else {}
    for step in steps:
        values = step["planned"] if planned else step.get("actual")
        if values is None or step.get("skipped"):
            continue
        total += 1
        identifier = step["exercise_id"]
        instance = step["exercise_instance"]
        entries.add(instance)
        assessment = (
            forecast(step, context or {}, history_index)
            if planned
            else {
                "effort": values.get("effort", "unknown"),
                "factor": EFFORT.get(values.get("effort")),
                "source": "self_report"
                if values.get("effort") in EFFORT
                else "unknown",
            }
        )
        factor = assessment["factor"]
        sources[assessment["source"]] += 1
        workload = workloads.setdefault(
            (identifier, step["load_mode"]),
            {
                "exercise_id": identifier,
                "name": step["name"],
                "load_mode": step["load_mode"],
                "sets": 0,
                "reps": 0,
                "seconds": 0,
                "volume_kg": Decimal(0),
                "assessments": [],
            },
        )
        workload["sets"] += 1
        if step["measurement"] == "time":
            workload["seconds"] += values["seconds"]
        else:
            workload["reps"] += values["reps"] * (
                2 if step["load_mode"] == "per_side" else 1
            )
        workload["volume_kg"] += external_volume(step, values)
        workload["assessments"].append(
            {
                "set_number": step["set_number"],
                "weight": values["weight"],
                "reps": values["reps"] if step["measurement"] == "reps" else 0,
                "seconds": values["seconds"] if step["measurement"] == "time" else 0,
                **assessment,
            }
        )
        contributions = step.get("muscle_contributions")
        if contributions is None:
            profile = muscle_profile(identifier)
            contributions = profile["contributions"] if profile else []
        if not contributions:
            if identifier not in unmapped:
                unmapped.append(identifier)
            continue
        mapped += 1
        mapped_entries.add(instance)
        assessed += factor is not None
        for c in contributions:
            role = c["role"]
            row = rows.setdefault(
                c["muscle_id"],
                {
                    "muscle_id": c["muscle_id"],
                    "name": c["name"],
                    "score": 0.0,
                    "effort_score": None,
                    "unknown_sets": 0,
                    **{r + "_sets": 0 for r in ("primary", "secondary", "stabilizer")},
                    **{
                        r + "_effort": 0.0
                        for r in ("primary", "secondary", "stabilizer")
                    },
                },
            )
            row[role + "_sets"] += 1
            row["score"] += c["coefficient"]
            if factor is None:
                row["unknown_sets"] += 1
            else:
                points = c["coefficient"] * factor
                row["effort_score"] = (row["effort_score"] or 0) + points
                row[role + "_effort"] += points
    for workload in workloads.values():
        workload["volume_kg"] = str(workload["volume_kg"].quantize(Decimal(".01")))
    summary = with_muscle_dose(
        {
            "model_version": MODEL_VERSION,
            "map_version": MAP_VERSION,
            "planned": planned,
            "coverage": {
                "mapped_exercises": len(mapped_entries),
                "total_exercises": len(entries),
                "mapped_sets": mapped,
                "total_sets": total,
                "assessed_sets": assessed,
            },
            "sources": dict(sources),
            "unmapped_exercise_ids": unmapped,
            "muscles": sorted(rows.values(), key=lambda r: (-r["score"], r["name"])),
            "workloads": list(workloads.values()),
        },
        steps,
        allow_catalog=True,
    )
    return with_report(summary, steps, context, allow_catalog=True)
