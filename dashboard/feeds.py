"""Public source downloads. Replacing the cache and publishing are separate operations."""

import csv
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
WHO = "https://srhdpeuwpubsa.blob.core.windows.net/whdh/COVID/WHO-COVID-19-global"
PHAC = "https://health-infobase.canada.ca/src/data/"
RVD = PHAC + "respiratory-virus-detections/"
CDC = "https://data.cdc.gov"
NY = "https://health.data.ny.gov"
SF = "https://data.sf.gov"
SD = "https://www.sandiegocounty.gov/content/dam/sdc/hhsa/programs/phs/Epidemiology/"
CHHS = "https://data.chhs.ca.gov/api/3/action/datastore_search_sql?"
CDPH_ID = "00a147ba-0410-4699-9e34-fd18bbb7017d"


def socrata(host, dataset, select, where=None, group=None):
    query = {"$select": select, "$limit": 50000}
    if where:
        query["$where"] = where
    if group:
        query["$group"] = group
    return f"{host}/resource/{dataset}.csv?" + urlencode(query)


urls = {
    "who-day": WHO + "-daily-data.csv",
    "who-week": WHO + "-data.csv",
    "cdc-cases": socrata(
        CDC, "pwn4-m3yp", "state,end_date,tot_cases,new_cases,tot_deaths,new_deaths"
    ),
    "nchs-week": socrata(
        CDC, "r8kw-7aab", "state,week_ending_date,covid_19_deaths", "`group`='By Week'"
    ),
    "nchs-total": socrata(
        CDC,
        "r8kw-7aab",
        "state,start_date,end_date,covid_19_deaths",
        "`group`='By Total'",
    ),
    "nhsn": socrata(
        CDC, "ua7e-t2fy", "jurisdiction,weekendingdate,totalconfc19newadm"
    ),
    "ny-daily": socrata(
        NY, "jvfi-ffup", "test_date,total_new_positives", "geography_level='STATEWIDE'"
    ),
    "ny-week": socrata(
        NY,
        "9zcc-38cf",
        "weekendingdate,count(count) as counties,sum(count) as cases",
        "disease='Covid'",
        "weekendingdate",
    ),
    "phac": PHAC + "covidLive/covid19-download.csv",
    "lab-2024": RVD + "archive/2025-09-12/RVD_WeeklyData.csv",
    "lab-2025": RVD + "archive/2026-10-02/RVD_WeeklyData.csv",
    "lab-current": RVD + "RVD_WeeklyData.csv",
    "alberta": "https://www.alberta.ca/stats/dashboard/respiratory-virus-dashboard.htm?data=summary",
    "sf-deaths": socrata(SF, "g2di-xufg", "date_of_death,new_deaths,cumulative_deaths"),
    "sf-tests": socrata(
        SF, "xtu7-vn3r", "week_end_date,positive_tests", "respiratory_virus='COVID-19'"
    ),
    "cdph": CHHS
    + urlencode(
        {
            "sql": 'SELECT "WEEKENDING","MMWR_WEEK","MMWR_YEAR","RPHO_REGION","POP","COV_DEATHS","COV_POSITIVES" '
            f'FROM "{CDPH_ID}" WHERE "AGE_GRP"=\'All Ages\' AND "MMWR_WEEK" IS NOT NULL ORDER BY "WEEKENDING","RPHO_REGION" LIMIT 25000'
        }
    ),
    "sd-report": SD + "SDC_Respiratory_Virus_Surveillance_Report.pdf",
}

# Immutable releases and discontinued feeds are reused on later runs.
# San Francisco's death-certificate feed is still revised and extended.
ARCHIVES = {"cdc-cases", "phac", "lab-2024", "lab-2025"}


JHU_BASE = "https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/"
urls["jhu-lookup"] = JHU_BASE + "UID_ISO_FIPS_LookUp_Table.csv"
for field in ("confirmed", "deaths", "recovered"):
    urls["jhu-" + field] = (
        JHU_BASE + f"csse_covid_19_time_series/time_series_covid19_{field}_global.csv"
    )
urls["on-deaths"] = (
    "https://data.ontario.ca/dataset/f4f86e54-872d-43f8-8a86-3892fd3cb5e6/"
    "resource/58e648f1-ae1e-4ed7-9003-7da5983b0a77/download/cumulative_deaths.csv"
)
ARCHIVES.update(
    {"jhu-lookup", "jhu-confirmed", "jhu-deaths", "jhu-recovered", "on-deaths"}
)

for key, geography, where in [
    ("case-notices-us", "res_state", None),
    ("case-notices-ca", "res_county", "res_state='CA'"),
]:
    group = "case_month," + geography
    urls[key] = socrata(
        CDC, "n8mc-b4w4", group + ",count(*) as notifications", where, group
    )
    ARCHIVES.add(key)
urls["nyt-us"] = "https://raw.githubusercontent.com/nytimes/covid-19-data/master/us.csv"
ARCHIVES.add("nyt-us")
for period in ["Year", "Month"]:
    urls["nchs-" + period.lower()] = socrata(
        CDC,
        "r8kw-7aab",
        "state,year,month,start_date,end_date,covid_19_deaths",
        f"`group`='By {period}'",
    )
urls["qc-archive"] = (
    "https://www.donneesquebec.ca/recherche/dataset/a2073e4a-9426-4946-95b5-c560d43c216e/"
    "resource/d2cf4211-5400-46a3-9186-a81e6cd41de9/download/covid19_qc_rapportinspq_histovigie_20260903.csv"
)
ARCHIVES.add("qc-archive")


urls["phac-archive-index"] = PHAC + "covidLive/ArchiveDataNew.json"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def fetch(cache, offline=False, staging=None):
    cache.mkdir(parents=True, exist_ok=True)

    def download(item):
        key, url = item
        dest = cache / key
        if offline or (
            (key in ARCHIVES or key.startswith("lab-season-")) and dest.is_file()
        ):
            if not dest.is_file():
                raise RuntimeError(f"Missing cached source {key}")
            return key, dest
        with tempfile.NamedTemporaryFile(dir=staging or cache, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--location",
                    "--retry",
                    "2",
                    "--connect-timeout",
                    "15",
                    "--max-time",
                    "170",
                    "--user-agent",
                    "Mozilla/5.0 (COVID-19 dashboard)",
                    "--output",
                    str(path),
                    url,
                ],
                check=True,
            )
            with path.open("rb") as f:
                prefix = f.read(1024).lstrip().lower()
            if not prefix or (key != "alberta" and prefix.startswith((b"<", b"error"))):
                raise ValueError(f"Unexpected response from {key}")
            # The entire refresh is validated before staged downloads become the selected cache.
            return key, path
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(download, urls.items()))
    files = dict(results)
    later = {}
    for report in json.loads(files["phac-archive-index"].read_bytes()):
        stamp = report.get("date", "")
        if (
            report.get("lang") == "en"
            and report.get("prod") == "CRVSR"
            and re.fullmatch(r"20\d{2}-\d{2}-\d{2}", stamp)
            and stamp > "2026-10-02"
            and "-34 " in report.get("Surveillance_Week", "")
        ):
            later["lab-season-" + stamp] = RVD + f"archive/{stamp}/RVD_WeeklyData.csv"
    for item in later.items():
        key, path = download(item)
        files[key] = path
    return files
