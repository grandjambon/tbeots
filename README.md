# The Business End of the Season

A static Premier League run-in dashboard comparing the current top six and their fixtures.

The repository still contains the legacy Spring Boot application. The replacement site lives in `site/` and is generated from football-data.org by `scripts/fetch_data.py`.

## Static site

- Responsive top-six standings cards
- Maximum-points and mathematical-elimination indicators
- Date-aligned fixture matrix on desktop
- Mobile fixture cards
- Collapsible month sections with saved preferences
- Full-time scores for completed fixtures
- GitHub Pages deployment without exposing the API key

See [`docs/SPEC.md`](docs/SPEC.md) for the data contract and deployment design.

## Local setup

Python 3.12 or later is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:FOOTBALL_DATA_API_KEY = "your-token"
.\.venv\Scripts\python scripts\fetch_data.py
python -m http.server 8000 --directory site
```

Open <http://localhost:8000>.

## Tests

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```

Tests use recorded API-shaped responses and do not require an API key.

## GitHub Pages

Add `FOOTBALL_DATA_API_KEY` as a repository Actions secret, select **GitHub Actions** as the Pages source, then run the **Update data and deploy Pages** workflow. It validates fresh data before replacing the current deployment.

## Legacy application

The original Java 8/Spring Boot implementation remains under `src/` for reference while the static replacement is evaluated. Its runtime and Elastic Beanstalk deployment are not required by the new site.
