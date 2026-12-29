# A portable session

Use UTF-8 JSON. Each record is a completed set in performance order. Omit skipped sets. Repeat the same ID across rounds. The report groups by ID and preserves the order of sets inside each exercise.

```json
{
  "name": "Two sets and a hold",
  "sets": [
    {"id": "ex-31", "reps": 12, "kg": 6},
    {"id": "ex-31", "reps": 10, "kg": 8, "effort": "hard"},
    {"id": "ex-41", "seconds": 25}
  ]
}
```

Use `python -m gymfrog --catalog` or open [the catalog](../gymfrog/exercises.json). IDs are stable and have gaps for archived movements.

| Mode | What to enter |
| --- | --- |
| pair | Reps and kg per dumbbell |
| single | Reps and kg for one dumbbell |
| per_side | Reps on one side and kg per dumbbell. Both sides must have completed the same count. |
| bodyweight | Reps, or seconds for the plank. Omit kg. |

Reps are integers from 1 to 1,000, seconds from 1 to 21,600 and kg from 0.01 to 1,000. Up to 1,000 sets are accepted. Effort is optional and accepts `easy`, `moderate`, `hard`, `breathing` or `unknown`.

## Optional session fields

- `name` is the title shown in the report. It stays as supplied when switching languages.
- `mass_kg` supplies the mass for squat volume and energy. With no mass the report only allocates external volume.
- `age` in whole years, `duration_s` in whole seconds, mass and `activity` enable energy estimates for the supported age band and sessions up to six hours. Activity accepts `strength`, `strength_vigorous`, `light`, `circuit`, `bodyweight` or `unknown`.
- `height_cm` in whole centimeters and `sex` (`male` or `female`) select the resting-energy equation when the other inputs are present.

Save a personal file in `private/session.json` and run `python -m gymfrog private/session.json --out out/my-session`. The HTML contains embedded workout data, including body mass when supplied. Each run replaces the two files in its output directory.
