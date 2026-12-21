#!/usr/bin/env python3
"""Build the static TBEOTS data file from football-data.org."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

API_BASE = "https://api.football-data.org/v4"
COMPETITION = "PL"
LONDON = ZoneInfo("Europe/London")
FINISHED_STATUSES = {"FINISHED", "AWARDED"}


class DataValidationError(ValueError):
    """Raised when source or generated data is unsafe to publish."""


def fetch_json(path: str, api_key: str) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        headers={"X-Auth-Token": api_key, "User-Agent": "tbeots-static-site/2"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Could not fetch {path}: {error}") from error


def total_table(standings_payload: dict[str, Any]) -> list[dict[str, Any]]:
    for standing in standings_payload.get("standings", []):
        if standing.get("type") == "TOTAL":
            table = standing.get("table", [])
            if isinstance(table, list):
                return table
    raise DataValidationError("The standings response has no TOTAL table")


def validate_source_data(
    standings_payload: dict[str, Any],
    matches_payload: dict[str, Any],
    *,
    minimum_teams: int = 20,
    minimum_matches: int = 300,
) -> None:
    table = total_table(standings_payload)
    matches = matches_payload.get("matches")
    if len(table) < minimum_teams:
        raise DataValidationError(
            f"Expected at least {minimum_teams} teams, received {len(table)}"
        )
    if not isinstance(matches, list) or len(matches) < minimum_matches:
        count = len(matches) if isinstance(matches, list) else 0
        raise DataValidationError(
            f"Expected at least {minimum_matches} matches, received {count}"
        )

    team_ids = [row.get("team", {}).get("id") for row in table]
    if None in team_ids or len(team_ids) != len(set(team_ids)):
        raise DataValidationError("Standings contain missing or duplicate team IDs")

    match_ids = [match.get("id") for match in matches]
    if None in match_ids or len(match_ids) != len(set(match_ids)):
        raise DataValidationError("Matches contain missing or duplicate match IDs")


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise DataValidationError(f"UTC date has no timezone: {value}")
    return parsed.astimezone(timezone.utc)


def normalise_club(row: dict[str, Any]) -> dict[str, Any]:
    team = row["team"]
    return {
        "id": team["id"],
        "name": team["name"],
        "shortName": team.get("shortName") or team["name"],
        "tla": team.get("tla") or "",
        "crest": team.get("crest") or "",
        "position": row["position"],
    }


def build_site_data(
    standings_payload: dict[str, Any],
    matches_payload: dict[str, Any],
    *,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    table = sorted(total_table(standings_payload), key=lambda row: row["position"])
    top_six_rows = table[:6]
    leader_points = top_six_rows[0]["points"]
    selected_ids = {row["team"]["id"] for row in top_six_rows}

    clubs = [normalise_club(row) for row in table]
    teams: list[dict[str, Any]] = []
    for row in top_six_rows:
        club = normalise_club(row)
        maximum_points = row["points"] + ((38 - row["playedGames"]) * 3)
        club.update(
            {
                "played": row["playedGames"],
                "won": row["won"],
                "drawn": row["draw"],
                "lost": row["lost"],
                "points": row["points"],
                "goalDifference": row["goalDifference"],
                "form": [item for item in (row.get("form") or "").split(",") if item],
                "maximumPoints": maximum_points,
                "titleStatus": "alive" if maximum_points >= leader_points else "eliminated",
            }
        )
        teams.append(club)

    fixtures: list[dict[str, Any]] = []
    for match in matches_payload.get("matches", []):
        home_id = match["homeTeam"]["id"]
        away_id = match["awayTeam"]["id"]
        if home_id not in selected_ids and away_id not in selected_ids:
            continue

        utc_date = parse_utc(match["utcDate"])
        local_date = utc_date.astimezone(LONDON)
        full_time = (match.get("score") or {}).get("fullTime") or {}
        score = None
        if (
            match.get("status") in FINISHED_STATUSES
            and full_time.get("home") is not None
            and full_time.get("away") is not None
        ):
            score = {"home": full_time["home"], "away": full_time["away"]}

        fixtures.append(
            {
                "id": match["id"],
                "utcDate": utc_date.isoformat().replace("+00:00", "Z"),
                "localDate": local_date.date().isoformat(),
                "kickoff": local_date.strftime("%H:%M"),
                "status": match["status"],
                "matchday": match.get("matchday"),
                "homeTeamId": home_id,
                "awayTeamId": away_id,
                "score": score,
            }
        )

    fixtures.sort(key=lambda fixture: (fixture["utcDate"], fixture["id"]))
    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)

    season = standings_payload.get("season", {})
    competition = standings_payload.get("competition", {})
    return {
        "schemaVersion": 1,
        "generatedAt": generated_at.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "source": {
            "name": "football-data.org",
            "url": "https://www.football-data.org/",
        },
        "competition": {
            "code": competition.get("code", COMPETITION),
            "name": competition.get("name", "Premier League"),
            "emblem": competition.get("emblem") or "",
        },
        "season": {
            "id": season.get("id"),
            "startDate": season.get("startDate"),
            "endDate": season.get("endDate"),
            "currentMatchday": season.get("currentMatchday"),
        },
        "clubs": clubs,
        "teams": teams,
        "fixtures": fixtures,
    }


def validate_site_data(data: dict[str, Any], *, minimum_fixtures: int = 100) -> None:
    if data.get("schemaVersion") != 1:
        raise DataValidationError("Unsupported generated data schema")

    teams = data.get("teams")
    if not isinstance(teams, list) or len(teams) != 6:
        raise DataValidationError("Generated data must contain exactly six teams")
    if [team.get("position") for team in teams] != [1, 2, 3, 4, 5, 6]:
        raise DataValidationError("Top-six positions are missing or out of order")
    if len({team.get("id") for team in teams}) != 6:
        raise DataValidationError("Top-six team IDs are not unique")

    clubs = data.get("clubs")
    club_ids = {club.get("id") for club in clubs} if isinstance(clubs, list) else set()
    if len(club_ids) < 6:
        raise DataValidationError("Generated club data is incomplete")

    fixtures = data.get("fixtures")
    if not isinstance(fixtures, list) or len(fixtures) < minimum_fixtures:
        count = len(fixtures) if isinstance(fixtures, list) else 0
        raise DataValidationError(
            f"Expected at least {minimum_fixtures} selected fixtures, received {count}"
        )
    fixture_ids = [fixture.get("id") for fixture in fixtures]
    if None in fixture_ids or len(fixture_ids) != len(set(fixture_ids)):
        raise DataValidationError("Generated fixtures have missing or duplicate IDs")

    for fixture in fixtures:
        if fixture.get("homeTeamId") not in club_ids or fixture.get("awayTeamId") not in club_ids:
            raise DataValidationError(f"Fixture {fixture.get('id')} references an unknown club")
        try:
            datetime.fromisoformat(fixture["localDate"])
            parse_utc(fixture["utcDate"])
        except (KeyError, TypeError, ValueError) as error:
            raise DataValidationError(
                f"Fixture {fixture.get('id')} has an invalid date"
            ) from error


def write_json_atomic(data: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=output_path.parent, delete=False
    ) as temporary:
        json.dump(data, temporary, indent=2, ensure_ascii=False)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(output_path)


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("site/data/site.json"), help="Output JSON path"
    )
    parser.add_argument("--standings-file", type=Path, help="Use a recorded standings response")
    parser.add_argument("--matches-file", type=Path, help="Use a recorded matches response")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if bool(args.standings_file) != bool(args.matches_file):
        raise SystemExit("Use --standings-file and --matches-file together")

    if args.standings_file:
        standings_payload = load_json(args.standings_file)
        matches_payload = load_json(args.matches_file)
        minimum_teams = 6
        minimum_matches = 1
        minimum_selected_fixtures = 1
    else:
        api_key = os.environ.get("FOOTBALL_DATA_API_KEY")
        if not api_key:
            raise SystemExit("FOOTBALL_DATA_API_KEY is required")
        standings_payload = fetch_json(f"/competitions/{COMPETITION}/standings", api_key)
        matches_payload = fetch_json(f"/competitions/{COMPETITION}/matches", api_key)
        minimum_teams = 20
        minimum_matches = 300
        minimum_selected_fixtures = 100

    validate_source_data(
        standings_payload,
        matches_payload,
        minimum_teams=minimum_teams,
        minimum_matches=minimum_matches,
    )
    data = build_site_data(standings_payload, matches_payload)
    validate_site_data(data, minimum_fixtures=minimum_selected_fixtures)
    write_json_atomic(data, args.output)
    print(
        f"Wrote {len(data['teams'])} teams and {len(data['fixtures'])} fixtures "
        f"to {args.output}"
    )


if __name__ == "__main__":
    main()
