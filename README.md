# COVID-19 graphs for infotinks

This project publishes reported COVID-19 counts from the beginning of the pandemic through each source’s latest observation. Pick a place from the list on the left, or Ctrl/⌘-click to compare up to eight. Charts sit two to a row, cases beside deaths, as in the original infotinks grid. Every chart shares one date axis running to the newest report, so a line that stops early shows where its source stopped. Zooming the dates on one chart zooms them all. Each legend entry names the source and period. The coverage table gives the first and last observation for each line, and the CSV download includes the values before population adjustment.

The original project introduction is on the [infotinks WordPress article](https://www.infotinks.com/coronavirus-dashboard-covid19-py/).

## Graphs

| Dashboard | Views | Coverage |
| --- | --- | --- |
| World and countries | [Normal](https://www.infotinks.com/covid19/covid19-normal.html) · [Log](https://www.infotinks.com/covid19/covid19-log.html) · [Normal per 100,000](https://www.infotinks.com/covid19/covid19-normal-perpop.html) · [Log per 100,000](https://www.infotinks.com/covid19/covid19-log-perpop.html) | WHO reported cases and deaths, plus historical Johns Hopkins recovery data. Each place also has four individual URLs under `html-plots/`. |
| U.S. states and territories | [Counts](https://www.infotinks.com/covid19/usa-states/states-output-raw.html) · [Per 100,000](https://www.infotinks.com/covid19/usa-states/states-output.html) | NYT daily reports, CDC weekly aggregate counts, monthly published case notifications, NCHS mortality, NHSN weekly hospital admissions and New York State case reports. Territorial coverage varies by source. |
| California counties | [Counts](https://www.infotinks.com/covid19/usa-ca/county-output-raw.html) · [Per 100,000](https://www.infotinks.com/covid19/usa-ca/county-output.html) | CDPH county history, CDC notifications with an identified county, San Diego and San Francisco records, and CDPH statewide and regional surveillance. Region names are marked in the place selector. |
| Canadian provinces and territories | [Counts](https://www.infotinks.com/covid19/canada/canada-output-raw.html) · [Per 100,000](https://www.infotinks.com/covid19/canada/canada-output.html) | OpenCOVID daily history, federal cases and deaths, FluWatch+ provincial laboratory detections, and provincial counts from Alberta, Ontario and Québec. |
| Country rankings | [Choose a date](https://www.infotinks.com/covid19/places.html) | Countries and areas with a reported WHO case observation on the selected date or week, ranked by cumulative count. The page gives the number of participants. |

## Reading a chart

- **Last observation and build time.** A nightly run can produce a new page while the newest report is several weeks old. The headline gives the range across measures. Select a place and expand its coverage table for the exact dates.
- **Source changes.** Separate traces identify changes in counting rules. For example, California’s March 22, 2023 cumulative totals were 12,155,467 cases in NYT and 12,163,930 in CDC. For Ontario on December 30, 2023, OpenCOVID and PHAC reported 1,692,144 and 1,692,087 cases respectively. Preserving those overlaps lets readers inspect the differences.
- **Reporting periods.** Charts of new cases, deaths, admissions and tests show an average per day, so daily, weekly, monthly and seasonal reports share one chart. Daily reports are a trailing seven-calendar-day mean. Weekly, monthly and seasonal totals are divided by the days they cover, and monthly and seasonal values are drawn across their whole period. Hovering a point gives the count as reported. *Show daily reports* adds the unsmoothed daily values. A point can contain several days of delayed reports. When one publisher supplies the same measure in daily and weekly files, the series that runs later is shown and the other is one legend click away. Blank and suppressed counts produce gaps. Linear axes display zeroes and negative revisions. Log axes show positive values.
- **World totals.** For each WHO release date, the dashboard sums published cumulative counts once per reporting geography, including previously reported totals. It sums incidence from geographies reporting that period. An individual cumulative curve ends at the last observation of its corresponding incident measure. Early global daily reporting ends on August 6, 2023. The weekly global series continues. Individual country pages also include subsequent daily-file reports where WHO supplies them.
- **Recoveries and active cases.** Historical active cases use matched Johns Hopkins cases, deaths and reported recoveries on the same date and geography. The historical world active curve sums only places with those inputs. Coverage of that subset changes. Recovery-derived curves end when the underlying recovery reporting ends.
- **Death certificates and surveillance cases.** A U.S. death certificate can record COVID-19 as a contributing cause. Its counting rules and dates differ from case surveillance. Certificate deaths share the deaths charts as their own labelled lines, which is why those charts continue after reported deaths end in 2023. NCHS can revise provisional weeks and suppress small counts. Monthly cumulative mortality uses known monthly counts and published annual totals to resume after a gap. The independently published all-time total appears as a single marker.
- **Hospital admissions.** NHSN weekly counts of new patients admitted with laboratory-confirmed COVID-19 run from August 2020 for every state and territory. Hospital reporting was voluntary from May to October 2024, so those weeks cover fewer hospitals.
- **Population adjustment.** Rates use the fixed population listed alongside the selected place. Existing state, county and province denominator files support comparisons with the older project. World denominators use Johns Hopkins geography data and the project’s population table. CDPH regional rates use the published regional population. Missing denominators leave the rate unavailable. Percent-of-case measures keep their original units.
- **Additional measures.** A CDC monthly notification is one record in the public case-surveillance dataset with an identified geography. Laboratory detections and positive tests are also distinct measures. Each has its own chart. Recent county or provincial reporting can therefore continue for one measure after another ends.

## Build locally

Python 3.9 or newer, `curl`, and a POSIX filesystem with symbolic links are required. The build uses the repository’s copy of Plotly in the browser and pypdf to read San Diego County’s published report.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Open the [local dashboard](http://127.0.0.1:8000/covid19-normal.html). `./run.sh --offline` rebuilds using previously downloaded inputs. Set `COVID19_PYTHON` to choose an interpreter or `COVID19_CACHE` to keep downloads outside the checkout. The four original Python plotter commands and `places.sh` invoke the same build so that links and data use the same release.

Run the regression checks with `.venv/bin/python -m unittest discover -s tests`.

## Publication and recovery

Run `./run.sh` from cron. RamNode runs it at 00:05 server time in the America/Los_Angeles zone. The update fetches active feeds, reuses frozen archives, verifies history and geography, and builds a release under `chart-releases/`. A lock prevents overlapping publication. Stable graph URLs resolve through the `published` symlink. A failed download or data check exits with an error before switching the live release.

The project retains four successful builds. Each release includes the HTML, JavaScript, CSV downloads, source coverage and rolling snapshots. Pages reference assets in their own release. To roll back on Linux, select a retained release, create a temporary symlink to its directory, then rename that link over `published` with `mv -Tf`. The old release remains available until retention removes it. Keep deployment backups outside the web root.

`dashboard/feeds.py` lists the exact downloads and archive policy. `world.py` and `regions.py` implement the counting rules. `build.py` handles validation and publication. The source register describes the dated archives and their attribution. [Source register](data/SOURCES.txt)
