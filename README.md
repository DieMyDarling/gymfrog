# GymFrog

[![Bot and Mini App](https://github.com/DieMyDarling/gymfrog/actions/workflows/app.yml/badge.svg?branch=main)](https://github.com/DieMyDarling/gymfrog/actions/workflows/app.yml)
[![Workout checks](https://github.com/DieMyDarling/gymfrog/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/DieMyDarling/gymfrog/actions/workflows/check.yml)
![Python](https://img.shields.io/badge/Python-3.11-345584)
![React](https://img.shields.io/badge/React-19-27644a)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-704ca0)

**A Telegram bot and Mini App for strength training.** Start a workout in chat, change your dumbbell weight in the Mini App and finish the next set from either screen. Both interfaces use the same workout, timers and history in PostgreSQL.

[Open GymFrog](https://t.me/GymFrogBot) · [Run your own bot](docs/self-hosting.md) · [По-русски](docs/README.ru.md) · [Download the project](https://github.com/DieMyDarling/gymfrog/releases/tag/v2.0.0)

## Try the Mini App

With Docker Compose v2, run these commands from the repository root.

```sh
docker compose -f compose.app.yaml build api
docker compose -f compose.app.yaml up -d --wait
```

Open [the Mini App on localhost](http://127.0.0.1:8128/fitness/app/). Use a fictional profile for this single-user preview. Choose a starter workout or build your own circuit, then start a set. [Connect Telegram with your own bot token and HTTPS domain](docs/self-hosting.md#run-your-own-telegram-bot).

## Inside the project

| Component | What it does |
| --- | --- |
| [Telegram bot](app/worker.py) · [Chat screens](app/chat_cards.py) | Handles private messages and inline buttons, serves exercise videos and updates the current workout card. |
| [React Mini App](frontend/src/main.tsx) | Profile, workouts, circuit editor, set and rest timers, history and progress charts in English and Russian. |
| [FastAPI](app/main.py) · [Domain logic](app/domain.py) | Validates Telegram login, records set results and coordinates updates between chat and the Mini App. |
| [PostgreSQL](app/db.py) · [Migrations](migrations/versions) | Stores profiles, programs, session snapshots and the Telegram inbox and outbox. |
| [Exercise catalog](app/catalog.py) · [Media](frontend/public/exercises) | 36 exercise videos with posters, technique notes and muscle roles. |
| [Analysis](app/analytics.py) · [Offline tool](gymfrog) | Estimates training volume and energy, groups muscles and generates portable reports. |

```mermaid
flowchart LR
    T[Telegram chat] -->|Webhook| A[FastAPI]
    M[React Mini App] -->|Signed login and actions| A
    A <--> D[(PostgreSQL)]
    D <--> W[Telegram worker]
    W -->|Cards and video| T
    W --> G[Workout logic]
    A --> G
    G --> R[Volume and energy estimates]
```

## Why I built it

Changing dumbbells halfway through a workout should take a few taps. The first set should still show the weight I actually used. GymFrog stores the weight with each set and the body measurements with each session. A report groups rounds by exercise, keeps plank time in seconds and shows the distribution across seven muscle groups.

**My role** · I chose the exercises, designed the workout flow and specified how to handle changing weights, overlapping muscle groups and timed holds. I worked with coding agents to implement the bot, Mini App and analysis engine and turn those cases into regression tests.

[Chat and app integration tests](tests/test_chat_workout.py) · [Mobile browser test](frontend/e2e/workout.spec.ts) · [Engineering decisions](docs/decisions.md)

![Offline report showing all sets, then squats, external volume and a timed plank](docs/report.gif)

## Run the offline report tool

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
