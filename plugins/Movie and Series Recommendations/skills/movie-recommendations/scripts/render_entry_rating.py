"""Build a local, non-saving rating/review demo for one verified entry."""
import argparse
import html
import json
from pathlib import Path
import re
import sys


def render(record):
    title = str(record.get("title") or "").strip()
    year = str(record.get("year") or "")
    media = record.get("type")
    found = re.search(r"\btt\d{7,}\b", str(record.get("imdb") or ""))
    if not title or not re.fullmatch(r"(?:18|19|20)\d{2}", year) or media not in ("Movie", "Series") or not found:
        raise ValueError("Use a verified title, year, Movie/Series format and IMDb identity.")
    template = (Path(__file__).resolve().parent.parent / "assets" / "entry-rating-form.html").read_text()
    replacements = {"{{ROOT_ID}}": "entry-feedback-" + found.group(), "{{TITLE}}": html.escape(title, quote=True), "{{YEAR}}": year}
    for old, new in replacements.items():
        template = template.replace(old, new)
    return template


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if not args.output.is_absolute():
            raise ValueError("Use an absolute output path for the inline demo.")
        args.output.write_text(render(json.load(sys.stdin)))
        print("visualize" + json.dumps({"path": str(args.output)}, separators=(",", ":")) + "")
    except (KeyError, TypeError, ValueError) as error:
        sys.exit(f"Cannot render entry feedback: {error}")
