"""Check proposed titles against complete Google Sheets value matrices. Read JSON on stdin."""
import json
import re
import sys
import unicodedata
from dataclasses import dataclass

YEAR = r"(?:18|19|20)\d{2}"
TITLE_ID = re.compile(r"\btt\d{7,}\b", re.I)
LABEL = r"(?:tv\s*)?(?:mini[\s-]*)?series|tv\s*(?:movie|show)|movie|film"
SUFFIX = re.compile(
    rf"\s*[\[(]\s*(?:(?:{LABEL})\s*)?(?P<year>{YEAR})(?:\s*[-–—]\s*(?:{YEAR})?)?\s*[\])]\s*$",
    re.I,
)


def key(value):
    folded = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(char for char in folded if char.isalnum())


def kind(value):
    label = key(value)
    if label in {"movie", "movies", "film", "films", "featurefilm", "tvmovie", "documentaryfilm"}:
        return "movie"
    if label in {"series", "show", "tvshow", "tvseries", "televisionseries",
                 "limitedseries", "miniseries", "tvminiseries", "tvlimitedseries"}:
        return "series"
    return ""


def title_key(value):
    value = SUFFIX.sub("", value).strip()
    value = re.sub(r"^(.+),\s*(the|an|a)$", r"\2 \1", value, flags=re.I)
    return key(value.replace("&", " and "))


@dataclass
class Work:
    names: set
    year: str
    media: str
    imdb: str
    source: str


def work(record, source):
    title = str(record.get("title") or "").strip()
    aliases = record.get("aliases") or []
    if not isinstance(aliases, list):
        raise ValueError("Supply verified aliases as a list of titles.")
    names = {title_key(str(value)) for value in [title, *aliases] if value}
    names.discard("")
    date = re.search(YEAR, str(record.get("year") or ""))
    suffix = SUFFIX.search(title)
    year = date.group() if date else (suffix.group("year") if suffix else "")
    found = TITLE_ID.search(str(record.get("imdb") or ""))
    return Work(names, year, kind(record.get("type")), found.group().lower() if found else "", source)


def compare(a, b):
    if a.imdb and a.imdb == b.imdb:
        return "matched"
    if not a.names.intersection(b.names) or (a.media and b.media and a.media != b.media):
        return ""
    if a.year and b.year and a.year != b.year:
        # Festival release and theatrical release can fall in adjacent years.
        if abs(int(a.year) - int(b.year)) == 1 and not (a.imdb and b.imdb):
            return "review"
        return ""
    if a.imdb and b.imdb:
        # A colliding title with conflicting IDs needs a verified distinguishing detail.
        return "review"
    return "matched" if a.year and a.year == b.year else "review"


def history(sheets):
    known, rules = [], []
    for tab in ("Movies", "Series", "Exclusions", "Future Watch"):
        matrix = sheets.get(tab)
        if not matrix or not isinstance(matrix[0], list):
            raise ValueError(f"Supply the {tab} header and all populated rows.")
        headers = [key(name) for name in matrix[0]]
        is_exclusions = tab == "Exclusions"
        title_column = "nametitle" if is_exclusions else "title"
        required = {title_column, "type", "exclusionreason"} if is_exclusions else {title_column}
        if not required.issubset(headers):
            raise ValueError(f"Map the current {tab} headers before screening.")
        for number, values in enumerate(matrix[1:], 2):
            row = dict(zip(headers, values))
            if not any(str(value or "").strip() for value in values):
                continue
            source = f"{tab} row {number}"
            title = row.get(title_column)
            media = row.get("type") or (tab if tab in {"Movies", "Series"} else "")
            imdb = row.get("imdburl") or row.get("imdbid") or ""
            explicit_title = kind(media) or key(media) in {"title", "movietitle", "seriestitle"}
            untyped_title_id = not media and TITLE_ID.search(str(imdb))
            if is_exclusions and not (explicit_title or untyped_title_id):
                rules.append({"source": source, "type": media, "name": title,
                              "rule": row.get("exclusionreason"), "imdb": imdb})
                continue
            if not title and not TITLE_ID.search(str(imdb)):
                raise ValueError(f"Resolve the missing title or IMDb ID in {source}.")
            known.append(work({"title": title, "type": media, "year": row.get("year"), "imdb": imdb}, source))
    return known, rules


def screen(payload):
    known, rules = history(payload["sheets"])
    known.extend(work(record, "Earlier recommendation") for record in payload.get("prior", []))
    new, matched, review = [], [], []
    for index, candidate in enumerate(payload["candidates"], 1):
        entry = work(candidate, f"Candidate {index}")
        result = {"index": index, "title": candidate.get("title")}
        if not (entry.names and entry.year and entry.media and entry.imdb):
            review.append({**result, "reason": "Verify title, release year, format and IMDb title ID."})
            continue
        comparisons = [(compare(entry, other), other.source) for other in known]
        duplicates = [source for status, source in comparisons if status == "matched"]
        uncertain = [source for status, source in comparisons if status == "review"]
        if duplicates:
            matched.append({**result, "sources": duplicates})
        elif uncertain:
            review.append({**result, "sources": uncertain})
        else:
            new.append(result)
            known.append(entry)
    return {"new_titles": new, "matched": matched, "review": review, "rules_to_check": rules}


if __name__ == "__main__":
    try:
        json.dump(screen(json.load(sys.stdin)), sys.stdout, ensure_ascii=False, indent=2)
        print()
    except (KeyError, TypeError, ValueError) as error:
        sys.exit(f"Cannot screen titles: {error}")
