# Rating and review controls

Attach one form directly below every movie or series card, before the next card.
Show nine native radio inputs in this exact order: **Not rated, Great, Good, OK,
Poor, Bad, Bomb, No, Future**. Initially check **Not rated**. Add a labeled,
multiline **Your review** text area and a separate **Submit** button for that
entry. Keep radio changes and review typing local and unsaved.

This is a blocking layout gate for every recommendation list, regardless of
length. Never substitute a shared form, title selector or end-of-list rating
section. For N cards inspect the actual authored response and count N independent
radio groups, N review text areas and N separate Submit buttons, each attached
to its exact title. If any is missing, repair or report incomplete delivery.

## Preview controls

Read the inline visualization instructions before rendering. Run
`scripts/render_entry_rating.py --output /workspace/entry-feedback-ID.html` with
one verified record on stdin (`title`, `year`, `type`, `imdb`). The helper emits
the inline reference for a local **demo** form. Render it directly under that
record's card. It intentionally has no external calls and cannot save ratings
or reviews; keep **Demo only** and **nothing saved** visible.

Do not use auto-sending single-choice questions as a substitute for a distinct
Submit button. A selected radio, typed review, quoted question or automatically
generated option reply is not proof that the user clicked Submit. Never save
from those events alone. Do not invent a host callback or claim a local demo
submission updated Sheets.

For a live form, require an observed, verified Submit integration that carries
the exact title/year/format/IMDb identity, selected label, review text and which
fields changed. If that integration is unavailable, show the demo honestly and
accept a separate explicit user request to **save** named ratings/reviews.

## Save an explicit request

1. Require explicit save/submit intent for the identified entry. A bare option
   response is insufficient. Respect a stop/cancel immediately.
2. Read live workbook metadata and headers; deduplicate by IMDb ID and title/year.
   Use connected Sheets tools and preserve all unrelated values and formatting.
3. Map **Review** by its live header. Movies and Series currently use column N;
   Exclusions uses column I. **No goes to Exclusions**; do not create a No tab.
   Save the user's review verbatim in Review, separate from factual DESCRIPTION
   and EXCLUSION REASON. Never invent, summarize or backfill personal reviews.
4. Treat **Not rated** as the initial UI state. Do not overwrite an existing
   rating because the untouched default accompanied a review. A review-only
   request changes only Review and updated_at on an existing record. A new
   explicitly saved unrated record can use Not rated. Never infer watched dates.
   Preserve an existing review when it was not edited; clear it only on an
   explicit request. If a requested destination lacks a Review field (such as
   Future Watch), do not discard the text or repurpose another column; report
   that missing field before a review write.
5. Append the Central-time Reference Log entry. Read back the exact identity,
   personal rating/status and Review before confirming Saved. Preserve Bad,
   Bomb and No as different choices.

## Verify

Check all nine radio labels, only Not rated checked initially, one exclusive
group per entry, a review text area and a distinct Submit. Selecting or typing
must not transmit or save anything. A local demo Submit must remain local and
say nothing saved. Test live delivery and provider readback separately before
claiming a working live save.
