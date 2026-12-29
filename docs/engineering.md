# Running and checking GymFrog

## Data flow

[session.py](../gymfrog/session.py) validates completed sets and attaches the catalog mode to each one. [analytics.py](../gymfrog/analytics.py) computes per-muscle volume, coverage and energy. [reporting.py](../gymfrog/reporting.py) combines muscle roles into regions and groups repeated exercises. The viewer switches between precomputed whole-session and per-exercise results. It performs no additional allocation in JavaScript.

The JSON receipt contains the engine and map versions, per-exercise set values, regional breakdowns, effort coverage, and energy method. English and Russian labels are provided for the viewer. Internal map labels and source notes retain the original Russian vocabulary. A fresh run uses the catalog in the current checkout. Keep the input and version alongside the receipt to reproduce it.

## Python API

```python
import json
from pathlib import Path
from gymfrog import analyze

session = json.loads(Path("examples/full-body.json").read_text(encoding="utf-8"))
report = analyze(session)
print(report["summary"]["movement_totals"]["combined"])  # 2178.4
```

Run from the repository root with Python 3.11+ or install the package with `python -m pip install .` and supply a path to a session. The runtime uses only the Python standard library.

## Docker

```sh
mkdir -p out
docker compose run --build --rm --user "$(id -u):$(id -g)" gymfrog examples/circuit.json
```

On Docker Desktop for Windows run `docker compose run --build --rm gymfrog examples/circuit.json`. The build requires the Python image. The running process uses a read-only container filesystem with an output mount, a read-only example mount and networking disabled.

## Verification

```sh
python -m unittest discover -s tests -p test_engine.py -v
python -m gymfrog examples/full-body.json
```

The suite exercises every catalog ID, compares summed allocations with the original volume, and checks how changed weights, alternating sides, holds and absent inputs behave. A title containing a script terminator is also tested. The [workflow](../.github/workflows/check.yml) generates all three HTML/JSON pairs on each Python version and uploads them as artifacts.

For the initial release the three demonstration sessions and all 36 single-exercise summaries were compared against the source GymFrog calculation module. The offline viewer was checked in Chrome at 360, 390, 820 and 1,200 pixels in both languages. These checks establish consistency with the software model. They do not measure physiological accuracy.
