# Evidence-based preference scoring

Read the live Preferences settings for the requested format. Recommended rows: Search depth multiplier; Score character development; Score writing and dialogue; Score narrative momentum; Score character chemistry; Score similarity to rated titles; Score humor and originality; Score content compatibility. Default weights respectively 25,20,20,15,10,5,5; default multiplier 3. Each weight must be nonnegative and sum to 100; an invalid/missing weight set uses the full default set and is reported. Live scope-specific weights take precedence; never apply a movie-only setting to series. Required preferences and applicable hard exclusions are gates, not merely score deductions.

For each surviving candidate, evaluate each component on 0–5 using cited observable evidence: 0 clear contradiction, 1 weak fit, 2 limited fit, 3 reasonable fit, 4 strong fit, 5 exceptional fit. Null means insufficient evidence, not zero. A non-null assessment requires a concise evidence note and source reference(s); a source is not evidence of a personal fit unless the note connects the relevant attribute to a live criterion. Do not assign arbitrary numbers simply from the title or IMDb score. `score_candidates.py` computes earned points = sum(weight × value / 5), coverage = sum of weights assessed; score = 100 × earned / coverage if coverage > 0, null otherwise. Coverage is displayed separately. For ranking use conservative earned points (missing evidence earns no ranking points, but is not classified as a negative trait), then evidence coverage, then IMDb ID as deterministic tie-break. Require at least 70% coverage by default before selection; gather more evidence or report unresolved. `rank_candidates.py` ranks only records with hard rules cleared, metadata verified and coverage threshold met. These are structured subjective assessments, not measured audience probabilities. User may request different weights; do not persist them unless asked. Maintain the original taste profile and explicit constraints. Do not claim algorithmic discovery: the host searches; scripts process actual inputs.

## Predicted personal rating

`predictedPersonalRating(currentMovie)` uses the verified personal-fit score on its 0–100 scale. The 0–100 number describes preference compatibility. The returned label forecasts the viewer’s own rating. These cutoffs are a transparent heuristic. The stored data does not contain a calibrated probability model.

| Boundary (fit points) | Labels across the boundary, higher first |
|---:|---|
| 85 | Great / Good |
| 70 | Good / OK |
| 45 | OK / Poor |
| 30 | Poor / Bad |
| 15 | Bad / Bomb |

Return both labels within three points of a boundary, including the endpoints. Otherwise return the single label for the band. For example, a fit of 95.5 yields `Great`, 70 yields `Good / OK`, and 45 yields `OK / Poor`. The forecast vocabulary contains six viewing judgments. `No`, `Future` and `Not rated` are user actions or states.

The Python function accepts one completed report candidate (`title`, `year`, `type`, `id` or `imdb`, and `decision` with the existing verification flags and score object). A freshly assessed movie can instead supply those flags at top level with `assessments`, live `weights` and `minimum_coverage`. The helper reuses `score_candidates.py` for that input. For a single report candidate passed in-process or on stdin, copy `settings.minimum_coverage` from its report into the record. The `--report` command does that automatically. With no configured threshold, use 70% coverage.

The result includes `predictedRating`, `personalFit`, `evidenceCoverage`, `status`, and the verified identity when available. An unavailable forecast has `predictedRating: null` and a reason. Keep predictions distinct from actual ratings and from the IMDb audience score.
