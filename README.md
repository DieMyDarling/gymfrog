# GymFrog

[![Workout checks](https://github.com/DieMyDarling/gymfrog/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/DieMyDarling/gymfrog/actions/workflows/check.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-345584)
![Runtime](https://img.shields.io/badge/runtime-standard_library-27644a)
![Catalog](https://img.shields.io/badge/exercises-36-704ca0)

**How much of a dumbbell workout went to your legs?** GymFrog turns a log of completed sets into an interactive, offline report. Pick an exercise, switch between dumbbell volume and modeled volume, or inspect the role of each muscle in the JSON output.

[Watch the 18-second demo](docs/demo.mp4) · [Download three interactive reports](https://github.com/DieMyDarling/gymfrog/releases/download/v1.0.0/gymfrog-reports.zip) · [Engineering decisions](docs/decisions.md) · [По-русски](docs/README.ru.md)

![The same workout with all sets selected, then squats, external load and a timed plank](docs/report.gif)

## Why I built it

A pair of 6 kg dumbbells and twelve squats add up to 144 kg·reps. That accounts for the dumbbells. What happens to the body moving with them? And where do you put a 30-second plank?

I built GymFrog for a Telegram workout tracker where someone can change weights between sets and finish a session in a different interface. The report needs to explain which sets counted and where each number came from. This repository packages the analysis engine with a standalone report viewer. It runs on a laptop with Python alone.

**My role** · I chose the exercises, shaped the workout flow and specified how the report should handle changing weights, overlapping muscle groups and timed holds. I worked with coding agents to implement the engine and turn those cases into regression tests.

## Try it

Download the [example bundle](https://github.com/DieMyDarling/gymfrog/releases/tag/v1.0.0), unpack it and open `full-body/report.html` in a browser. Or clone the repository and run the following from its root with Python 3.11+.

```sh
python -m gymfrog examples/full-body.json
```

Open **`out/report.html`**. Select **Dumbbell squat**, then click **Modeled volume** to isolate the dumbbells. Select **Forearm plank** to see participation points. The top four numbers describe the whole session. The chart follows your selection. The report embeds its data and works offline.

| Example | What to look for |
| --- | --- |
| [Full body](examples/full-body.json) | Change the second squat from 8 to 10 kg per dumbbell. External volume rises by 40 kg·reps. |
| [Three rounds](examples/circuit.json) | Alternating curls count both arms. Each exercise gets one row across rounds. |
| [Bodyweight](examples/bodyweight.json) | Holds keep their seconds. Missing energy data stays blank. |

Use `python -m gymfrog --catalog` to list exercise IDs. [Write your own session](docs/input.md) · [Run with Docker](docs/engineering.md#docker)

## Where the numbers come from

```mermaid
flowchart LR
    A[Completed sets] --> B[Reps, sides and weights]
    A --> C[Timed holds]
    B --> D[Dumbbell volume]
    E[Session mass] --> F[Squat estimate]
    F --> G[Allocate once per set]
    D --> G
    H[36 exercise profiles] --> G
    H --> I[Participation]
    C --> I
    E --> J[Energy estimate]
    K[Duration and activity] --> J
    G --> L[HTML and JSON]
    I --> L
    J --> L
```

For the [synthetic full-body session](examples/full-body.json), the report uses the weight recorded on each set.

| Quantity | Calculation | Result |
| --- | --- | ---: |
| Dumbbells | Squats 304 + rows 352 + bench press 264 | 920 kg·reps |
| Squat body-mass term | 65 kg × 0.88 × 22 reps | 1,258.4 kg·reps |
| Modeled volume | 920 + 1,258.4 | 2,178.4 kg·reps |
| Legs | Normalized shares of squats and bent-over rows | 735.77 kg·reps |
| Plank | 30 + 25 seconds | 55 s |

The 0.88 factor and muscle shares are **model assumptions**. The units describe training volume. Energy follows a separate estimate based on duration, activity and the recorded profile. [Read the formulas and limitations](docs/decisions.md) · [Inspect the JSON output](docs/verified.json)

## Inspect the engineering

- [Engine and data flow](docs/engineering.md) · Python API, output fields, reproduction and checks.
- [Exercise map](gymfrog/muscle_profiles.json) · 36 profiles, 24 muscles, source links and role assignments. [Seven reporting groups](gymfrog/report_regions.json).
- [Regression tests](tests/test_engine.py) · Volume conservation, changed weights, one-sided work, missing data and embedded JSON.
- [Release history](CHANGELOG.md) · [Asset and reuse terms](NOTICE.md)

The live [GymFrog Telegram bot](https://t.me/GymFrogBot) also handles workout timers, profiles and history. This standalone edition covers the calculation and reporting part of that workflow. The examples are synthetic.
