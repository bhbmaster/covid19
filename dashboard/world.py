from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from itertools import islice

from .feeds import ROOT, rows
from .model import Section, number

# WHO moved to weekly reporting in August 2023. Daily and weekly incidence
# are separate measures and the transition falls on a complete reporting week.
LAST_DAILY = "2023-08-06"
SHIP_CODES = {"X" + c: "XX" + c for c in "FGHIJL"}


def world_series(files):
    panel = Section()
    names = {}
    for kind, period in [("who-week", "week"), ("who-day", "day")]:
        totals = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
        for r in rows(files[kind]):
            day = r["Date_reported"]
            code = SHIP_CODES.get(r["Country_code"], r["Country_code"])
            area = names.setdefault(code, r["Country"])
            totals_day = totals[day]
            for i, (metric, inc, cum) in enumerate(
                [
                    ("cases", "New_cases", "Cumulative_cases"),
                    ("deaths", "New_deaths", "Cumulative_deaths"),
                ]
            ):
                n, total = number(r[inc]), number(r[cum])
                if total is not None:
                    totals_day[2 + i] += total
                if n is None:
                    continue
                totals_day[i] += n
                totals_day[4 + i] += 1
                panel.add(area, "new_" + metric, "WHO", period, day, n)
                panel.add(area, metric, "WHO", period, day, total)
        for day, (nc, nd, tc, td, rc, rd) in totals.items():
            if period == "day" and day > LAST_DAILY:
                continue
            for metric, new, total, reporters in [
                ("cases", nc, tc, rc),
                ("deaths", nd, td, rd),
            ]:
                if reporters:
                    panel.add("World", metric, "WHO", period, day, total)
                    panel.add("World", "new_" + metric, "WHO", period, day, new)
    panel.aliases["TOTAL"] = "World"
    add_jhu(panel, files, names)
    for r in rows(ROOT / "data/western-sahara.csv"):
        for metric in ("cases", "deaths", "recovered"):
            panel.add(
                "Western Sahara", metric, "JHU legacy", "day", r["date"], r[metric]
            )
        active = int(r["cases"]) - int(r["deaths"]) - int(r["recovered"])
        panel.add("Western Sahara", "active", "JHU legacy", "day", r["date"], active)
    # Use the installed project's population table when a jurisdiction matches.
    for r in rows(ROOT / "world-pop.csv"):
        area = panel.aliases.get(r["Country"], r["Country"])
        if area in panel.areas and r["Population"].isdigit():
            panel.population.setdefault(area, int(r["Population"]))
        if r["Country"] == "Earth":
            panel.population["World"] = int(r["Population"])
    for area, series in panel.areas.items():
        for period in ("day", "week"):
            cases = series.get(("cases", "WHO", period), {})
            deaths = series.get(("deaths", "WHO", period), {})
            for day in cases.keys() & deaths.keys():
                if cases[day] > 0:
                    panel.add(
                        area,
                        "death_pct",
                        "WHO",
                        period,
                        day,
                        round(100 * deaths[day] / cases[day], 4),
                    )
    return panel


@lru_cache(None)
def iso_date(us_date):
    return datetime.strptime(us_date, "%m/%d/%y").date().isoformat()


def add_jhu(panel, files, names):
    lookup = {}
    for row in rows(files["jhu-lookup"]):
        if row["Admin2"]:
            continue
        country, province, code = (
            row["Country_Region"],
            row["Province_State"],
            row["iso2"],
        )
        if code:
            lookup[country, province] = code
        if not province and code:
            area = names.get(code, country)
            panel.aliases[country] = area
            if number(row["Population"]):
                panel.population[area] = number(row["Population"])
        elif (
            code in names
            and code != lookup.get((country, ""))
            and number(row["Population"])
        ):
            panel.population.setdefault(names[code], number(row["Population"]))
    # Keep legacy ship and event histories in their own geographies.
    special = {"Diamond Princess": names.get("XXJ", "Diamond Princess")}
    observations = defaultdict(lambda: defaultdict(dict))
    for field in ("confirmed", "deaths", "recovered"):
        for r in rows(files["jhu-" + field]):
            country, province = r["Country/Region"], r["Province/State"]
            code = lookup.get((country, province), lookup.get((country, "")))
            area = names.get(code, special.get(country, country))
            if not province or country not in panel.aliases:
                panel.aliases[country] = names.get(
                    lookup.get((country, "")), special.get(country, country)
                )
            dest = observations[area][field]
            for key, raw in islice(r.items(), 4, None):
                if raw != "":
                    day = iso_date(key)
                    dest[day] = dest.get(day, 0) + int(raw)
    for area, data in observations.items():
        cases, deaths, recoveries = (
            data[k] for k in ("confirmed", "deaths", "recovered")
        )
        if not panel.areas.get(area):
            # For example, Taiwan and the Olympics have distinct JHU histories.
            for key, series in [("cases", cases), ("deaths", deaths)]:
                previous = None
                for day, n in sorted(series.items()):
                    panel.add(area, key, "JHU", "day", day, n)
                    if previous is not None:
                        panel.add(area, "new_" + key, "JHU", "day", day, n - previous)
                    previous = n
        for day, rec in recoveries.items():
            # JHU retired recoveries globally in August 2021, earlier for the US.
            # A forced zero after reporting ended never enters the series.
            if (
                rec <= 0
                or day >= "2021-08-05"
                or (area == names.get("US") and day >= "2020-12-15")
            ):
                continue
            panel.add(area, "recovered", "JHU", "day", day, rec)
            if (
                day in cases
                and day in deaths
                and cases[day] >= rec + deaths[day]
                and cases[day] > 0
            ):
                panel.add(
                    area, "active", "JHU", "day", day, cases[day] - deaths[day] - rec
                )
                panel.add(
                    area,
                    "recovery_pct",
                    "JHU",
                    "day",
                    day,
                    round(100 * rec / cases[day], 4),
                )
    # The global recovery count covered only reporting jurisdictions. A matching
    # active-case numerator for the entire world is unavailable.
    active_reported = defaultdict(int)
    reported = defaultdict(int)
    for s in panel.areas.values():
        for day, n in s.get(("active", "JHU", "day"), {}).items():
            active_reported[day] += n
        for day, n in s.get(("recovered", "JHU", "day"), {}).items():
            reported[day] += n
    for day, n in reported.items():
        panel.add("World", "recovered", "JHU", "day", day, n)
    for day, n in active_reported.items():
        panel.add("World", "active_reporting", "JHU", "day", day, n)
