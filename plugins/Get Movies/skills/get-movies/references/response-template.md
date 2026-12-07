<!--
Get Movies response template v2.3 | Standard Markdown for ChatGPT
Presentation only. Research, selection, scoring, audit and storage remain in Python.
The live template is consumed by the Python renderer. All placeholders must be filled
before display; omit these comments from the visible response.

ChatGPT presentation contract:
- Render the generated Markdown text verbatim, not a reconstructed card, not a code block.
- Title, rating, Genre, forecast and personal fit (movies only), synopsis, fit reason, Director, Cast,
  IMDb details and Warflix search must be visible ordinary Markdown. Never place credit
  names or links inside a dynamic widget, loop, hidden panel, image, or button.
- REQUIRED poster-left layout: for every title, replace the POSTER_LEFT and
  END_POSTER_ROW anchors with one two-column row. LEFT: actual title-specific
  portrait movie/series poster, 2:3 aspect ratio, about 120 px wide. RIGHT:
  the literal metadata, Genre, Predicted personal rating, Personal fit and synopsis
  between the anchors, preserving each line. Use the matching poster manifest
  (exact title/year/IMDb ID), not a generic image or a text placeholder. Keep the
  title heading above the row. Keep Why you'll like it, Director, Cast and links
  full-width below the row, as literal Markdown. If poster retrieval or left-row
  rendering fails, preserve the text and explicitly report a presentation failure;
  never silently omit the poster or claim a complete layout.
- For movies, immediately after Genre, show two separate bold-labeled lines:
  **Predicted personal rating:** Great / Good (example; use the computed label)
  **Personal fit:** 84.0% (example; use the calculated fit to one decimal place).
  Do not show these forecast/fit lines for series under the current series contract.
- Why you'll like it: at least FIVE complete, distinct, substantive sentences for
  every recommendation. Tie the specific film's plot, writing, characters, pacing,
  chemistry, themes or content to the viewer's verified preferences/rated titles.
  Discuss material drawbacks where relevant. No repeated filler or invented facts.
  Keep the explanation full-width, as prose, not a tooltip or expandable detail.
- At each rating anchor, render one independent nine-choice radio group in this order:
  Not rated, Great, Good, OK, Poor, Bad, Bomb, No, Future. Default Not rated.
  Include a multiline Your review field and a separate Submit button bound to the
  exact movie/series ID, title and year. Selecting/typing never saves. Submit sends
  an explicit user turn; show Saved only after the dataset write and readback.
  If native interactive controls are unavailable, show explicit save instructions;
  do not display fake controls or claim a verified UI. Remove the anchor comment.
- The Python audit validates emitted Markdown and the per-title poster and control manifest.
  Client rendering and interactive behavior are not independently verified by Python.
- Show actual execution counts, diagnostic details and sources/trace if available;
  distinguish structured/text audit from client verification. Do not invent counts.
- No ratings or watchlist changes on a recommendation. Report actual log write/readback.
-->

<!-- BEGIN RESPONSE HEADER -->
# {N} New {RECOMMENDATION_KIND} Recommendations

## Search execution report

{EXECUTION_REPORT}

<!-- END RESPONSE HEADER -->

<!-- BEGIN REPEATABLE RECOMMENDATION CARD -->
## {NUMBER}. [{TITLE}]({IMDB_TITLE_URL}) ({YEAR})

<!-- POSTER_LEFT:{IMDB_ID} -->

**{IMDB_RATING}/10 IMDb** · {YEAR} · {MPA_OR_TV_RATING} · {RUNTIME}

**Genre:** {GENRES}{SERIES_ONLY_METADATA}

{MOVIE_ONLY_FORECAST}{MOVIE_ONLY_PERSONAL_FIT}{TWO_TO_THREE_SENTENCE_SPOILER_FREE_SYNOPSIS}

<!-- END_POSTER_ROW:{IMDB_ID} -->

**Why you'll like it:** {AT_LEAST_FIVE_SENTENCES_SPECIFIC_TO_VIEWER_PREFERENCES}

**Director:** {DIRECTOR_LINKS}

**Cast:** {CAST_LINKS}

[IMDb details]({IMDB_TITLE_URL}) · [Warflix search]({WARFLIX_SEARCH_URL})

<!-- RATING_FORM:{IMDB_ID} -->
<!-- END REPEATABLE RECOMMENDATION CARD -->

<!-- BEGIN RESPONSE FOOTER -->
## Execution audit

{SHORT_STATUS_LINE}
<!-- END RESPONSE FOOTER -->
