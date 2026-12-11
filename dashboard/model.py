"""Counts are keyed by geography, measure, source, period and observation date."""

from collections import defaultdict
from datetime import date

TODAY = date.today().isoformat()
METRICS = {
    "cases": "Total reported cases",
    "deaths": "Total reported deaths",
    "new_cases": "New reported cases",
    "new_deaths": "New reported deaths",
    "cert_deaths": "Deaths involving COVID-19",
    "cert_total": "Total death-certificate deaths",
    "admissions": "New COVID-19 hospital admissions",
    "notifications": "Published case notifications",
    "detections": "Laboratory detections",
    "positive_tests": "Positive tests",
    "active_reporting": "Active cases in areas reporting recoveries",
    "recovered": "Reported recoveries",
    "active": "Active cases with reported recovery data",
    "recovery_pct": "Recovered share of reported cases",
    "death_pct": "Deaths as a share of reported cases",
}
SOURCES = {
    "WHO": "https://data.who.int/dashboards/covid19/data",
    "JHU legacy": "https://github.com/CSSEGISandData/COVID-19",
    "JHU": "https://github.com/CSSEGISandData/COVID-19",
    "NYT": "https://github.com/nytimes/covid-19-data",
    "CDC case surveillance": "https://data.cdc.gov/d/n8mc-b4w4",
    "CDC aggregate": "https://data.cdc.gov/d/pwn4-m3yp",
    "NCHS certificates": "https://data.cdc.gov/d/r8kw-7aab",
    "NHSN hospitals": "https://data.cdc.gov/d/ua7e-t2fy",
    "NYDOH daily": "https://health.data.ny.gov/d/jvfi-ffup",
    "NYDOH weekly": "https://health.data.ny.gov/d/9zcc-38cf",
    "CDPH archive": "https://data.chhs.ca.gov/dataset/covid-19-time-series-metrics-by-county-and-state",
    "CDPH respiratory": "https://data.chhs.ca.gov/dataset/respiratory-virus-dashboard",
    "San Francisco certificates": "https://data.sf.gov/d/g2di-xufg",
    "San Francisco tests": "https://data.sf.gov/d/xtu7-vn3r",
    "San Diego County": "https://www.sandiegocounty.gov/content/sdc/hhsa/programs/phs/community_epidemiology/dc/respiratoryviruses/surveillance.html",
    "OpenCOVID Canada": "https://github.com/ccodwg/CovidTimelineCanada",
    "PHAC archive": "https://health-infobase.canada.ca/covid-19/",
    "FluWatch+": "https://health-infobase.canada.ca/respiratory-virus-surveillance/explore.html",
    "Québec MSSS": "https://www.donneesquebec.ca/recherche/dataset/covid-19-portrait-quotidien-des-cas-confirmes",
    "Ontario Ministry of Health": "https://data.ontario.ca/dataset/status-of-covid-19-cases-in-ontario",
    "Alberta Health": "https://www.alberta.ca/stats/dashboard/respiratory-virus-dashboard.htm?data=summary",
}


def number(value):
    if value is None or str(value).strip() in (
        "",
        "-",
        "NA",
        "N/A",
        "null",
        "NaN",
        "N/D",
    ):
        return None
    n = float(value)
    return int(n) if n.is_integer() else n


class Section:
    def __init__(self):
        self.areas = defaultdict(lambda: defaultdict(dict))
        self.population = {}
        self.aliases = {}

    def add(self, area, metric, source, period, day, value):
        value = number(value)
        if value is None:
            return
        if not day or day > TODAY or day < "2019-12-01":
            raise ValueError(f"Invalid observation date {day!r} in {source}")
        points = self.areas[area][(metric, source, period)]
        if day in points and points[day] != value:
            raise ValueError(
                f"Conflicting {source} observations for {area}, {metric}, {day}"
            )
        points[day] = value
