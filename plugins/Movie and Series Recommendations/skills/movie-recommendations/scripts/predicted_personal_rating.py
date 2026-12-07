"""Forecast a personal movie rating from the recommendation workflow's evidence."""

import argparse
import json
import math
import sys
from pathlib import Path

if __package__:
    from .score_candidates import score as score_candidates
    from .screen_titles import TITLE_ID, work
else:
    from score_candidates import score as score_candidates
    from screen_titles import TITLE_ID, work


# Boundaries are personal-fit points. Nearby scores get both adjacent labels.
BANDS = (
    (85, "Great", "Good"),
    (70, "Good", "OK"),
    (45, "OK", "Poor"),
    (30, "Poor", "Bad"),
    (15, "Bad", "Bomb"),
)
MARGIN = 3


def _percent(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError(f"{name} must be a finite number between 0 and 100")
    return value


def _label(fit):
    for boundary, higher, lower in BANDS:
        if fit > boundary + MARGIN:
            return higher
        if fit >= boundary - MARGIN:
            return f"{higher} / {lower}"
    return "Bomb"


def _identity(movie):
    external_id = movie.get("imdb") or movie.get("id")
    return work({**movie, "imdb": external_id}, "current movie")


def predictedPersonalRating(currentMovie):
    """Return a forecast for one verified report candidate or assessed movie record.

    The caller resolves a title in its current movie context. The function has
    no I/O and never reads the movie's IMDb community rating or saved rating.
    """
    if not isinstance(currentMovie, dict):
        raise ValueError("Pass a current movie record, or use --report to resolve a title or IMDb ID.")
    identity = _identity(currentMovie)
    decision = currentMovie.get("decision", currentMovie)
    if not isinstance(decision, dict):
        raise ValueError("The movie decision must be an object")
    result = {
        "title": currentMovie.get("title"),
        "year": identity.year,
        "imdb": identity.imdb,
        "status": "insufficient_evidence",
        "predictedRating": None,
        "personalFit": None,
        "evidenceCoverage": None,
    }
    if not (result["title"] and identity.media == "movie" and identity.names and identity.year and identity.imdb):
        return {**result, "reason": "A verified movie title, year, format and IMDb identity are required."}
    record_id = TITLE_ID.search(str(currentMovie.get("id") or ""))
    if currentMovie.get("identity_conflicts") or (record_id and record_id.group().lower() != identity.imdb):
        return {**result, "reason": "The movie identity needs reconciliation."}
    if decision.get("stage") == "exclusion":
        return {**result, "status": "ineligible", "reason": "Applicable exclusion checks did not clear."}
    if decision.get("hard_rules_cleared") is not True or decision.get("metadata_verified") is not True:
        return {**result, "reason": "Movie metadata or applicable exclusions have not been verified."}

    minimum = _percent(currentMovie.get("minimum_coverage", 70), "minimum_coverage")
    evidence = decision.get("score")
    if evidence is None and currentMovie.get("assessments") is not None:
        if not isinstance(currentMovie["assessments"], dict):
            raise ValueError("assessments must be an object")
        candidate = {
            "id": identity.imdb,
            "hard_rules_cleared": True,
            "assessments": currentMovie["assessments"],
        }
        scored = score_candidates({"weights": currentMovie.get("weights"), "candidates": [candidate]})
        evidence = scored["scores"][0]
    if not isinstance(evidence, dict) or evidence.get("coverage") is None:
        return {**result, "reason": "An evidence-based personal-fit assessment is required."}
    if evidence.get("id") is not None and evidence["id"] != identity.imdb:
        return {**result, "reason": "The personal-fit assessment belongs to a different movie."}
    coverage = _percent(evidence["coverage"], "coverage")
    result["evidenceCoverage"] = coverage
    if coverage == 0:
        return {**result, "reason": "No scoring component has supporting evidence."}
    if coverage < minimum:
        return {**result, "reason": f"Evidence coverage is {coverage:g}%. This profile requires {minimum:g}%."}
    fit = evidence.get("score")
    if fit is not None:
        fit = _percent(fit, "personal fit")
    if evidence.get("earned_points") is not None:
        earned = _percent(evidence["earned_points"], "earned_points")
        if earned > coverage:
            raise ValueError("Earned points exceed evidence coverage")
        normalized = 100 * earned / coverage
        if fit is None:
            fit = normalized
        elif not math.isclose(fit, normalized, abs_tol=0.01):
            raise ValueError("Personal-fit score is inconsistent with its earned points and coverage")
    if fit is None:
        return {**result, "reason": "The assessment has no personal-fit score."}
    return {**result, "status": "predicted", "predictedRating": _label(fit), "personalFit": fit}


def _select_movie(report, selector):
    """Resolve an explicit name/year, alias or IMDb ID in a completed search report."""
    requested = work({"title": selector, "imdb": selector}, "request")
    matches = []
    for candidate in report["candidates"]:
        item = _identity(candidate)
        if item.media != "movie":
            continue
        if requested.imdb:
            matched = item.imdb == requested.imdb
        else:
            matched = bool(requested.names & item.names) and (not requested.year or requested.year == item.year)
        if matched:
            matches.append(candidate)
    if not matches:
        raise ValueError("Movie not in this report. Resolve its identity and assess it using live preferences.")
    if len(matches) != 1:
        raise ValueError("Multiple movies match. Specify the release year or IMDb ID.")
    minimum = report.get("settings", {}).get("minimum_coverage", 70)
    return {**matches[0], "minimum_coverage": minimum}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Completed JSON output from build_search_report.py")
    parser.add_argument("movie", nargs="?", help="Title, Title (year), or IMDb ID/URL from that report")
    args = parser.parse_args()
    if bool(args.report) != bool(args.movie):
        parser.error("Use --report with a movie selector, or supply one movie record on stdin.")
    try:
        if args.report:
            with args.report.open(encoding="utf-8") as source:
                movie = _select_movie(json.load(source), args.movie)
        else:
            movie = json.load(sys.stdin)
        print(json.dumps(predictedPersonalRating(movie), ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Cannot predict personal rating: {exc}\n")


if __name__ == "__main__":
    main()
