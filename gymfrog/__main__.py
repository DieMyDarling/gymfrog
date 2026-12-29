"""Generate a local report without starting a server."""

import argparse
import base64
import json
from pathlib import Path

from .session import EXERCISES, analyze


def html_report(report):
    folder = Path(__file__).parent
    template = (folder / "report.html").read_text("utf-8")
    icon = base64.b64encode((folder / "frog.jpg").read_bytes()).decode()
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False).replace(
        "<", "\\u003c"
    )
    return template.replace("@@ICON@@", icon).replace("@@DATA@@", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "session", nargs="?", type=Path, default=Path("examples/full-body.json")
    )
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--catalog", action="store_true")
    args = parser.parse_args()
    if args.catalog:
        for key, entry in EXERCISES.items():
            print(key, entry["mode"], entry["name"])
        return
    try:
        report = analyze(json.loads(args.session.read_text("utf-8")))
        args.out.mkdir(exist_ok=True, parents=True)
        html = args.out / "report.html"
        receipt = args.out / "report.json"
        if args.session.resolve() in (html.resolve(), receipt.resolve()):
            parser.error("Choose an output directory separate from the input file")
        html.write_text(html_report(report), encoding="utf-8")
        receipt.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(html, receipt)


if __name__ == "__main__":
    main()
