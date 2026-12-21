# TBEOTS static site specification

## Purpose

The Business End of the Season compares the current Premier League top six and their league fixtures in one view. It is a generated static site hosted on GitHub Pages.

## Architecture

- `scripts/fetch_data.py` fetches and validates football-data.org responses.
- `site/data/site.json` contains the generated site data.
- `site/index.html`, `site/styles.css`, and `site/app.js` render the site without a framework or build step.
- GitHub Actions refreshes the data and deploys the `site` directory to Pages.
- The API key is available only to the deployment workflow as `FOOTBALL_DATA_API_KEY`.

The browser never calls the football-data.org API directly.

## Data sources

Two football-data.org v4 endpoints are used per refresh:

- `GET /v4/competitions/PL/standings`
- `GET /v4/competitions/PL/matches`

Only Premier League fixtures are included in version 1. This avoids presenting incomplete domestic or European cup schedules.

## Generated data

`site/data/site.json` uses schema version 1 and contains:

- generation timestamp and source attribution;
- competition and season metadata;
- all Premier League clubs, for opponent lookup;
- the current top six and their table statistics;
- every season match involving at least one current top-six team.

Teams and fixtures are keyed by football-data.org numeric IDs. Names and dates are display data, not identifiers.

Kickoffs are converted from UTC to `Europe/London` by the generator. Finished and awarded matches include their full-time score. Scheduled, timed, postponed and in-progress matches remain fixtures without a fabricated score.

## Calculated fields

Maximum points are calculated as:

```
points + ((38 - played) * 3)
```

A club has `titleStatus: "alive"` while its maximum points are greater than or equal to the current leader's points. This is a simple mathematical-elimination indicator. It does not predict future results or apply goal-difference tie-breakers.

## Validation and failure behaviour

A live deployment is rejected unless:

- the source has at least 20 unique clubs and 300 unique matches;
- the generated table has exactly six unique teams in positions 1–6;
- at least 100 season fixtures involve the selected teams;
- every fixture has a unique ID, valid dates and known club references.

The output file is replaced atomically only after validation. A failed workflow does not replace the previous successful GitHub Pages deployment.

## Display behaviour

### Desktop

- Six standings cards appear in league order.
- Fixtures use the original date-by-team comparison matrix.
- Month sections can be expanded and collapsed.

### Mobile

- Standings cards are horizontally scrollable.
- Fixtures become date cards with one row per match.
- Selected top-six teams are highlighted.

The current month and following month open by default. User choices are stored in `localStorage`, keyed by season. Expand-all and collapse-all controls are provided.

Remote strings are added to the page with DOM text nodes rather than HTML interpolation.

## Deployment setup

Before the first deployment:

1. Add `FOOTBALL_DATA_API_KEY` as a repository Actions secret.
2. In repository settings, select GitHub Actions as the Pages source.
3. Run **Update data and deploy Pages** manually.

The scheduled workflow runs every two hours from 11:00 to 23:00 in the `Europe/London` timezone. The source provider is credited visibly in the footer.
