import calendar
import itertools
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from .feeds import ROOT, rows
from .model import Section, number

# In state-code order, including the territorial jurisdictions in the CDC archive.
STATE_NAMES = {
    "AK": "Alaska",
    "AL": "Alabama",
    "AR": "Arkansas",
    "AS": "American Samoa",
    "AZ": "Arizona",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DC": "District of Columbia",
    "DE": "Delaware",
    "FL": "Florida",
    "FSM": "Federated States of Micronesia",
    "GA": "Georgia",
    "GU": "Guam",
    "HI": "Hawaii",
    "IA": "Iowa",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "MA": "Massachusetts",
    "MD": "Maryland",
    "ME": "Maine",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MO": "Missouri",
    "MP": "Northern Mariana Islands",
    "MS": "Mississippi",
    "MT": "Montana",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "NE": "Nebraska",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NV": "Nevada",
    "NY": "New York",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "PR": "Puerto Rico",
    "PW": "Palau",
    "RI": "Rhode Island",
    "RMI": "Marshall Islands",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VA": "Virginia",
    "VI": "Virgin Islands",
    "VT": "Vermont",
    "WA": "Washington",
    "WI": "Wisconsin",
    "WV": "West Virginia",
    "WY": "Wyoming",
}

PROVINCES = {
    "AB": "Alberta",
    "BC": "British Columbia",
    "MB": "Manitoba",
    "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador",
    "NS": "Nova Scotia",
    "NT": "Northwest Territories",
    "NU": "Nunavut",
    "ON": "Ontario",
    "PE": "Prince Edward Island",
    "QC": "Quebec",
    "SK": "Saskatchewan",
    "YT": "Yukon",
}


def notifications(panel, records, column, names):
    for r in records:
        area = names.get(r[column])
        month = r["case_month"]
        if area and re.fullmatch(r"20\d{2}-\d{2}", month):
            year, m = map(int, month.split("-"))
            end = date(year, m, calendar.monthrange(year, m)[1])
            panel.add(
                area,
                "notifications",
                "CDC case surveillance",
                "month",
                end.isoformat(),
                r["notifications"],
            )


def certificate_history(panel, files):
    # Re-anchor the cumulative curve at each published year end. A suppressed
    # month breaks that year's running total until the next annual anchor.
    buckets = {}
    for period in ("month", "year"):
        values = defaultdict(dict)
        for r in rows(files["nchs-" + period]):
            values[r["end_date"][:10]][r["state"]] = number(r["covid_19_deaths"])
        for day, parts in values.items():
            city = parts.pop("New York City", None)
            ny = parts.get("New York")
            parts["New York"] = (
                ny + city if ny is not None and city is not None else None
            )
            for area, n in parts.items():
                buckets.setdefault(area, defaultdict(dict))[period][day] = n
    for area, periods in buckets.items():
        base = 0
        annual = periods["year"]
        monthly = periods["month"]
        for end, year_n in sorted(annual.items()):
            subtotal = base
            for day, month_n in sorted(
                (d, v) for d, v in monthly.items() if d[:4] == end[:4] and d <= end
            ):
                subtotal = (
                    subtotal + month_n
                    if subtotal is not None and month_n is not None
                    else None
                )
                if day != end:
                    panel.add(
                        area,
                        "cert_total",
                        "NCHS certificates",
                        "month end",
                        day,
                        subtotal,
                    )
            base = base + year_n if base is not None and year_n is not None else None
            panel.add(area, "cert_total", "NCHS certificates", "month end", end, base)


def states(files):
    panel = Section()
    for r in rows(ROOT / "usa-states/states-pop.csv"):
        panel.population[r["State"].replace("USA", "United States")] = int(
            r["Population"]
        )
    # American Samoa was omitted from the old state population file.
    panel.population["American Samoa"] = 49710  # 2020 US Census
    associated = {
        "FM": "Federated States of Micronesia",
        "MH": "Marshall Islands",
        "PW": "Palau",
    }
    for r in rows(files["jhu-lookup"]):
        if r["iso2"] in associated and not r["Province_State"] and not r["Admin2"]:
            panel.population[associated[r["iso2"]]] = int(r["Population"])
    previous = {}
    for r in itertools.chain(
        rows(ROOT / "data/nytimes-us-states.csv"), rows(files["nyt-us"])
    ):
        area, day = r.get("state", "United States"), r["date"]
        for metric in ("cases", "deaths"):
            n = int(r[metric])
            panel.add(area, metric, "NYT", "day", day, n)
            last = previous.get((area, metric))
            if last and date.fromisoformat(day) - date.fromisoformat(
                last[0]
            ) == timedelta(days=1):
                panel.add(area, "new_" + metric, "NYT", "day", day, n - last[1])
            previous[area, metric] = day, n
    # New York State and NYC are disjoint reporting jurisdictions in both CDC files.
    # Combine only when both counts are available, preserving suppression.
    for key, source, period, day_field, measure_fields, ny_labels in [
        (
            "cdc-cases",
            "CDC aggregate",
            "week",
            "end_date",
            {
                "cases": "tot_cases",
                "new_cases": "new_cases",
                "deaths": "tot_deaths",
                "new_deaths": "new_deaths",
            },
            ("NY", "NYC"),
        ),
        (
            "nchs-week",
            "NCHS certificates",
            "week",
            "week_ending_date",
            {"cert_deaths": "covid_19_deaths"},
            ("New York", "New York City"),
        ),
        (
            "nchs-total",
            "NCHS certificates",
            "as of",
            "end_date",
            {"cert_total": "covid_19_deaths"},
            ("New York", "New York City"),
        ),
    ]:
        ny = defaultdict(dict)
        for r in rows(files[key]):
            day = r[day_field][:10]
            for metric, col in measure_fields.items():
                if r["state"] in ny_labels:
                    ny[day, metric][r["state"]] = number(r[col])
                else:
                    area = STATE_NAMES[r["state"]] if key == "cdc-cases" else r["state"]
                    # Iowa discontinued aggregate reporting on April 1, 2023.
                    if key == "cdc-cases" and r["state"] == "IA" and day > "2023-04-01":
                        continue
                    panel.add(area, metric, source, period, day, r[col])
        for (day, metric), parts in ny.items():
            if len(parts) == 2 and all(n is not None for n in parts.values()):
                panel.add("New York", metric, source, period, day, sum(parts.values()))
    certificate_history(panel, files)
    notifications(panel, rows(files["case-notices-us"]), "res_state", STATE_NAMES)
    for r in rows(files["ny-daily"]):
        panel.add(
            "New York",
            "new_cases",
            "NYDOH daily",
            "day",
            r["test_date"][:10],
            r["total_new_positives"],
        )
    # NHSN hospital reporting was voluntary from May to October 2024, so counts
    # in that window cover fewer hospitals. Regional rows are excluded.
    names = {**STATE_NAMES, "USA": "United States"}
    for r in rows(files["nhsn"]):
        area = names.get(r["jurisdiction"])
        if area:
            panel.add(
                area,
                "admissions",
                "NHSN hospitals",
                "week",
                r["weekendingdate"][:10],
                r["totalconfc19newadm"],
            )
    for r in rows(files["ny-week"]):
        if int(r["counties"]) == 62:
            panel.add(
                "New York",
                "new_cases",
                "NYDOH weekly",
                "week",
                r["weekendingdate"][:10],
                r["cases"],
            )
    return panel


def canada(files):
    panel = Section()
    short = {
        "BC": "British Columbia",
        "NL": "Newfoundland and Labrador",
        "PEI": "Prince Edward Island",
        "NWT": "Northwest Territories",
    }
    for r in rows(ROOT / "canada/canada-pop.csv"):
        name = r["Province or Territory"]
        panel.population[short.get(name, name)] = int(r["Population Est 2021"])
    for metric in ("cases", "deaths"):
        for r in rows(ROOT / f"data/covidtimelinecanada-{metric}-pt.csv"):
            area = PROVINCES[r["region"]]
            for name, col in [(metric, "value"), ("new_" + metric, "value_daily")]:
                panel.add(area, name, "OpenCOVID Canada", "day", r["date"], r[col])
    for r in rows(files["phac"]):
        area = r["prname"]
        if area not in panel.population or r["update"] in ("0", "0.0"):
            continue
        for metric, total, new in [
            ("cases", "totalcases", "numtotal_last7"),
            ("deaths", "numdeaths", "numdeaths_last7"),
        ]:
            if number(r[new]) is not None:
                panel.add(area, metric, "PHAC archive", "week", r["date"], r[total])
                panel.add(
                    area, "new_" + metric, "PHAC archive", "week", r["date"], r[new]
                )
    for key in sorted(k for k in files if k.startswith("lab-")):
        for r in rows(files[key]):
            if r["virus"] == "SARS-CoV-2" and r["province"] in panel.population:
                panel.add(
                    r["province"],
                    "detections",
                    "FluWatch+",
                    "week",
                    r["date"],
                    r["detections"],
                )
    # Alberta publishes its exact dates and counts as Plotly JSON in the public report.
    page = files["alberta"].read_text()
    marker = "Total weekly laboratory-confirmed COVID-19 cases in Alberta"
    if marker not in page:
        raise ValueError("Missing Alberta COVID-19 chart")
    widget = re.search(
        r'<script type="application/json" data-for="[^"]+">(.*?)</script>',
        page.split(marker, 1)[1],
        re.DOTALL,
    )
    trace = next(t for t in json.loads(widget[1])["x"]["data"] if t["type"] == "bar")
    for day, n in zip(trace["x"], trace["y"]):
        end = (date.fromisoformat(day) + timedelta(days=6)).isoformat()
        if end <= date.today().isoformat():
            panel.add("Alberta", "new_cases", "Alberta Health", "week", end, n)
    for r in rows(files["qc-archive"]):
        if r["Date"] == "Date inconnue":
            continue
        for metric, col in [
            ("cases", "Nb_Cas_Cumulatif"),
            ("new_cases", "Nb_Nvx_Cas"),
            ("deaths", "Nb_Deces_Cumulatif_Total"),
            ("new_deaths", "Nb_Nvx_Deces_Total"),
        ]:
            panel.add("Quebec", metric, "Québec MSSS", "day", r["Date"], r[col])
    for r in rows(files["on-deaths"]):
        panel.add(
            "Ontario",
            "deaths",
            "Ontario Ministry of Health",
            "day",
            r["date"],
            r["cum_deaths_new_methodology"],
        )
    return panel


def california(files):
    panel = Section()
    for r in rows(ROOT / "data/chhs-covid19cases-test.csv"):
        if not r["date"] or r["area_type"] not in ("County", "State"):
            continue
        area, day = r["area"], r["date"]
        if number(r["population"]):
            panel.population[area] = number(r["population"])
        for metric, total, new in [
            ("cases", "cumulative_cases", "cases"),
            ("deaths", "cumulative_deaths", "deaths"),
        ]:
            # CHHS pads the end of its file with empty daily observations.
            if number(r[new]) is not None:
                panel.add(area, metric, "CDPH archive", "day", day, r[total])
                panel.add(area, "new_" + metric, "CDPH archive", "day", day, r[new])
    data = json.loads(files["cdph"].read_bytes())["result"]["records"]
    for r in sorted(
        data, key=lambda r: datetime.strptime(r["WEEKENDING"], "%m/%d/%Y"), reverse=True
    ):
        region = r["RPHO_REGION"]
        area = region if region == "California" else region + " (region)"
        day = datetime.strptime(r["WEEKENDING"], "%m/%d/%Y").date().isoformat()
        jan4 = date(int(r["MMWR_YEAR"]), 1, 4)
        first_sunday = jan4 - timedelta(days=(jan4.weekday() + 1) % 7)
        expected_end = first_sunday + timedelta(weeks=int(r["MMWR_WEEK"]) - 1, days=6)
        if day != expected_end.isoformat():
            continue
        if number(r["POP"]):
            panel.population.setdefault(area, number(r["POP"]))
        panel.add(area, "cert_deaths", "CDPH respiratory", "week", day, r["COV_DEATHS"])
        panel.add(
            area, "positive_tests", "CDPH respiratory", "week", day, r["COV_POSITIVES"]
        )
    for r in rows(files["sf-deaths"]):
        day = r["date_of_death"][:10]
        panel.add(
            "San Francisco",
            "new_deaths",
            "San Francisco certificates",
            "day",
            day,
            r["new_deaths"],
        )
        panel.add(
            "San Francisco",
            "deaths",
            "San Francisco certificates",
            "day",
            day,
            r["cumulative_deaths"],
        )
    for r in rows(files["sf-tests"]):
        panel.add(
            "San Francisco",
            "positive_tests",
            "San Francisco tests",
            "week",
            r["week_end_date"][:10],
            r["positive_tests"],
        )
    notifications(
        panel,
        rows(files["case-notices-ca"]),
        "res_county",
        {area.upper(): area for area in panel.areas},
    )
    from pypdf import PdfReader

    s = PdfReader(files["sd-report"]).pages[1].extract_text()
    end = datetime.strptime(
        re.search(r"Data through\s+(\d+/\d+/\d+)", s, re.IGNORECASE)[1], "%m/%d/%Y"
    ).date()
    match = re.search(r"DEATHS[^\n]*\nCOVID-19\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)", s)
    for day, v in [(end, match[1]), (end - timedelta(days=7), match[3])]:
        panel.add(
            "San Diego",
            "new_deaths",
            "San Diego County",
            "week reported",
            day.isoformat(),
            v.replace(",", ""),
        )
    for r in rows(ROOT / "data/san-diego-seasons.csv"):
        panel.add(
            "San Diego", "new_cases", "San Diego County", "season", r["end"], r["cases"]
        )
        panel.add(
            "San Diego",
            "new_deaths",
            "San Diego County",
            "season",
            r["end"],
            r["deaths"],
        )
    return panel
