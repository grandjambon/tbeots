"use strict";

const DATA_URL = "data/site.json";
const selectedTeamIds = new Set();
let monthSections = [];
let monthStorageKey = "";

function makeElement(tag, options = {}, children = []) {
  const node = document.createElement(tag);
  if (options.className) node.className = options.className;
  if (options.text !== undefined) node.textContent = String(options.text);
  if (options.attributes) {
    Object.entries(options.attributes).forEach(([name, value]) => {
      if (value !== null && value !== undefined && value !== "") {
        node.setAttribute(name, String(value));
      }
    });
  }
  children.filter(Boolean).forEach((child) => node.append(child));
  return node;
}

function dateFromIsoDay(isoDay) {
  const [year, month, day] = isoDay.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day, 12));
}

function formatDate(isoDay) {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC"
  }).format(dateFromIsoDay(isoDay));
}

function formatMonth(monthKey) {
  return new Intl.DateTimeFormat("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC"
  }).format(dateFromIsoDay(`${monthKey}-01`));
}

function formatUpdated(value) {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short"
  }).format(new Date(value));
}

function seasonLabel(season) {
  if (!season.startDate || !season.endDate) return "Current season";
  const start = season.startDate.slice(0, 4);
  const end = season.endDate.slice(2, 4);
  return `${start}/${end}`;
}

function assertData(data) {
  if (data.schemaVersion !== 1) throw new Error("Unsupported data version.");
  if (!Array.isArray(data.teams) || data.teams.length !== 6) {
    throw new Error("The current top-six data is incomplete.");
  }
  if (!Array.isArray(data.clubs) || !Array.isArray(data.fixtures)) {
    throw new Error("The fixture data is incomplete.");
  }
}

function renderStatus(data) {
  const status = document.getElementById("update-status");
  const generated = new Date(data.generatedAt);
  const ageHours = (Date.now() - generated.getTime()) / 3600000;
  status.textContent = `Updated ${formatUpdated(data.generatedAt)}`;
  status.classList.toggle("stale", ageHours > 6);
  if (ageHours > 6) status.append(" · update delayed");
  document.getElementById("season-mark").textContent = seasonLabel(data.season);
}

function teamCrest(team) {
  if (!team.crest) {
    return makeElement("span", { className: "team-card__crest", text: team.tla });
  }
  const image = makeElement("img", {
    className: "team-card__crest",
    attributes: {
      src: team.crest,
      alt: "",
      width: "40",
      height: "40",
      loading: "lazy",
      referrerpolicy: "no-referrer"
    }
  });
  image.addEventListener("error", () => {
    image.replaceWith(makeElement("span", { className: "team-card__crest", text: team.tla }));
  });
  return image;
}

function teamStat(label, value) {
  return makeElement("div", { className: "team-card__stat" }, [
    makeElement("dt", { text: label }),
    makeElement("dd", { text: value })
  ]);
}

function renderStandings(data) {
  const container = document.getElementById("standings");
  const fragment = document.createDocumentFragment();

  data.teams.forEach((team) => {
    selectedTeamIds.add(team.id);
    const statusText = team.titleStatus === "alive" ? "Still alive" : "Eliminated on points";
    const statusClass = team.titleStatus === "alive" ? "title-status" : "title-status title-status--eliminated";
    const card = makeElement("article", {
      className: "team-card",
      attributes: { "aria-label": `${team.position}. ${team.name}, ${team.points} points` }
    }, [
      makeElement("div", { className: "team-card__top" }, [
        makeElement("span", { className: "team-card__position", text: `#${team.position}` }),
        teamCrest(team)
      ]),
      makeElement("h3", { className: "team-card__name", text: team.shortName }),
      makeElement("div", { className: "team-card__points" }, [
        makeElement("strong", { text: team.points }),
        makeElement("span", { text: "PTS" })
      ]),
      makeElement("dl", { className: "team-card__stats" }, [
        teamStat("Played", team.played),
        teamStat("Goal diff", team.goalDifference > 0 ? `+${team.goalDifference}` : team.goalDifference),
        teamStat("Max pts", team.maximumPoints),
        teamStat("Record", `${team.won}-${team.drawn}-${team.lost}`)
      ]),
      makeElement("span", { className: statusClass, text: statusText })
    ]);
    fragment.append(card);
  });

  container.replaceChildren(fragment);
}

function resultForTeam(fixture, teamId) {
  if (!fixture.score) return null;
  const home = fixture.homeTeamId === teamId;
  const scored = home ? fixture.score.home : fixture.score.away;
  const conceded = home ? fixture.score.away : fixture.score.home;
  const result = scored > conceded ? "win" : scored < conceded ? "loss" : "draw";
  return { scored, conceded, result };
}

function detailForFixture(fixture, teamId) {
  if (fixture.status === "POSTPONED") {
    return { text: "Postponed", className: "fixture-cell__detail fixture-cell__detail--postponed" };
  }
  const result = resultForTeam(fixture, teamId);
  if (result) {
    return {
      text: `${result.scored}–${result.conceded}`,
      className: `fixture-cell__detail fixture-cell__detail--${result.result}`
    };
  }
  return { text: fixture.kickoff, className: "fixture-cell__detail" };
}

function fixtureCell(fixture, teamId, clubsById) {
  if (!fixture) return makeElement("td");
  const home = fixture.homeTeamId === teamId;
  const opponentId = home ? fixture.awayTeamId : fixture.homeTeamId;
  const opponent = clubsById.get(opponentId);
  const detail = detailForFixture(fixture, teamId);
  const venue = home ? "H" : "A";
  const venueClass = home ? "venue--home" : "venue--away";

  return makeElement("td", {}, [
    makeElement("div", { className: "fixture-cell" }, [
      makeElement("span", { className: `fixture-cell__venue ${venueClass}`, text: venue }),
      makeElement("span", { className: "fixture-cell__opponent", text: opponent ? opponent.shortName : "Unknown" }),
      makeElement("span", { className: detail.className, text: detail.text })
    ])
  ]);
}

function groupFixtures(fixtures) {
  const byDate = new Map();
  fixtures.forEach((fixture) => {
    if (!byDate.has(fixture.localDate)) byDate.set(fixture.localDate, []);
    byDate.get(fixture.localDate).push(fixture);
  });

  const months = new Map();
  [...byDate.keys()].sort().forEach((date) => {
    const month = date.slice(0, 7);
    if (!months.has(month)) months.set(month, []);
    months.get(month).push({ date, fixtures: byDate.get(date) });
  });
  return months;
}

function renderDesktopTable(dates, teams, clubsById) {
  const headRow = makeElement("tr", {}, [makeElement("th", { text: "Date", attributes: { scope: "col" } })]);
  teams.forEach((team) => headRow.append(makeElement("th", { text: team.shortName, attributes: { scope: "col" } })));

  const body = makeElement("tbody");
  dates.forEach(({ date, fixtures }) => {
    const row = makeElement("tr", {}, [makeElement("th", { text: formatDate(date), attributes: { scope: "row" } })]);
    teams.forEach((team) => {
      const fixture = fixtures.find((item) => item.homeTeamId === team.id || item.awayTeamId === team.id);
      row.append(fixtureCell(fixture, team.id, clubsById));
    });
    body.append(row);
  });

  return makeElement("div", { className: "fixture-table-wrap" }, [
    makeElement("table", { className: "fixture-table" }, [
      makeElement("thead", {}, [headRow]),
      body
    ])
  ]);
}

function middleForMobile(fixture) {
  if (fixture.status === "POSTPONED") return { text: "PPD", score: false };
  if (fixture.score) return { text: `${fixture.score.home}–${fixture.score.away}`, score: true };
  return { text: fixture.kickoff, score: false };
}

function renderMobileCards(dates, clubsById) {
  const container = makeElement("div", { className: "fixture-cards" });
  dates.forEach(({ date, fixtures }) => {
    const card = makeElement("article", { className: "fixture-date-card" }, [
      makeElement("h3", { className: "fixture-date-card__date", text: formatDate(date) })
    ]);
    fixtures.forEach((fixture) => {
      const home = clubsById.get(fixture.homeTeamId);
      const away = clubsById.get(fixture.awayTeamId);
      const middle = middleForMobile(fixture);
      card.append(makeElement("div", { className: "mobile-match" }, [
        makeElement("span", {
          className: `mobile-match__team${selectedTeamIds.has(fixture.homeTeamId) ? " selected-team" : ""}`,
          text: home ? home.shortName : "Unknown"
        }),
        makeElement("span", {
          className: `mobile-match__middle${middle.score ? " mobile-match__middle--score" : ""}`,
          text: middle.text
        }),
        makeElement("span", {
          className: `mobile-match__team mobile-match__team--away${selectedTeamIds.has(fixture.awayTeamId) ? " selected-team" : ""}`,
          text: away ? away.shortName : "Unknown"
        })
      ]));
    });
    container.append(card);
  });
  return container;
}

function readMonthState() {
  try {
    return JSON.parse(localStorage.getItem(monthStorageKey) || "{}");
  } catch (_error) {
    return {};
  }
}

function saveMonthState() {
  const state = {};
  monthSections.forEach((section) => { state[section.dataset.month] = section.open; });
  try { localStorage.setItem(monthStorageKey, JSON.stringify(state)); } catch (_error) { /* optional */ }
}

function defaultOpenMonths(keys) {
  const now = new Date();
  const current = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  let index = keys.findIndex((key) => key >= current);
  if (index < 0) index = keys.length - 1;
  return new Set(keys.slice(index, index + 2));
}

function renderFixtures(data) {
  const clubsById = new Map(data.clubs.map((club) => [club.id, club]));
  const grouped = groupFixtures(data.fixtures);
  const monthKeys = [...grouped.keys()];
  const defaultOpen = defaultOpenMonths(monthKeys);
  monthStorageKey = `tbeots-months-${data.season.startDate || "current"}`;
  const savedState = readMonthState();
  const container = document.getElementById("fixtures");
  const fragment = document.createDocumentFragment();
  monthSections = [];

  monthKeys.forEach((monthKey) => {
    const dates = grouped.get(monthKey);
    const fixtureCount = dates.reduce((total, day) => total + day.fixtures.length, 0);
    const section = makeElement("details", { className: "month", attributes: { "data-month": monthKey } });
    section.open = Object.prototype.hasOwnProperty.call(savedState, monthKey) ? savedState[monthKey] : defaultOpen.has(monthKey);
    section.append(
      makeElement("summary", { className: "month__summary" }, [
        makeElement("span", {}, [
          makeElement("span", { className: "month__title", text: formatMonth(monthKey) }),
          makeElement("span", { className: "month__count", text: `${fixtureCount} matches` })
        ])
      ]),
      makeElement("div", { className: "month__content" }, [
        renderDesktopTable(dates, data.teams, clubsById),
        renderMobileCards(dates, clubsById)
      ])
    );
    section.addEventListener("toggle", saveMonthState);
    monthSections.push(section);
    fragment.append(section);
  });

  container.replaceChildren(fragment);
}

function bindControls() {
  document.getElementById("expand-all").addEventListener("click", () => {
    monthSections.forEach((section) => { section.open = true; });
    saveMonthState();
  });
  document.getElementById("collapse-all").addEventListener("click", () => {
    monthSections.forEach((section) => { section.open = false; });
    saveMonthState();
  });
}

function showError(error) {
  const status = document.getElementById("update-status");
  status.textContent = "Latest update unavailable";
  status.className = "update-status error";
  const message = makeElement("div", {
    className: "error-message",
    text: "The latest table could not be loaded. Please try again shortly."
  });
  document.getElementById("standings").replaceChildren(message.cloneNode(true));
  document.getElementById("fixtures").replaceChildren(message);
  console.error(error);
}

async function start() {
  bindControls();
  try {
    const response = await fetch(DATA_URL, { cache: "no-store" });
    if (!response.ok) throw new Error(`Data request failed with ${response.status}`);
    const data = await response.json();
    assertData(data);
    renderStatus(data);
    renderStandings(data);
    renderFixtures(data);
  } catch (error) {
    showError(error);
  }
}

start();
