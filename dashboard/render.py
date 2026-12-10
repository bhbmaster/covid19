import csv
import hashlib
import json
import re
import shutil
from collections import defaultdict
from html import escape

from .feeds import ROOT
from .model import METRICS, SOURCES

SECTIONS = {
    "world": ("World and countries", "World", "covid19-normal.html"),
    "us": (
        "U.S. states and territories",
        "California",
        "usa-states/states-output-raw.html",
    ),
    "ca": ("California counties", "California", "usa-ca/county-output-raw.html"),
    "canada": (
        "Canadian provinces and territories",
        "Canada",
        "canada/canada-output-raw.html",
    ),
}


def slug(name):
    return re.sub(r"[^A-Za-z0-9_.-]", "", name)


def dump(obj):
    return json.dumps(
        obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def js(path, var, obj):
    write(path, f"window.{var}={dump(obj)};\n")


def chart_pages(section, names, aliases):
    if section == "world":
        for log in (False, True):
            for per in (False, True):
                scale = "log" if log else "normal"
                suffix = "-perpop" if per else ""
                yield f"covid19-{scale}{suffix}.html", "World", log, per
                for alias, name in aliases.items():
                    yield (
                        f"html-plots/{alias}-plot-{scale.upper()}{suffix}.html",
                        name,
                        log,
                        per,
                    )
    else:
        raw = SECTIONS[section][2]
        yield raw, SECTIONS[section][1], False, False
        yield raw.replace("-raw.html", ".html"), SECTIONS[section][1], False, True


def shell(path, section, area, lo, hi, log, per, built, release):
    title = SECTIONS[section][0]
    prefix = "../" if "/" in path else ""
    assets = f"{prefix}chart-releases/{release}/"
    nav = " ".join(
        f'<a href="{prefix}{u}">{escape(t)}</a>' for t, _, u in SECTIONS.values()
    )
    nav += f' <a href="{prefix}places.html">Country rankings</a>'
    what = (
        "Country rankings"
        if path == "places.html"
        else (area if path.startswith("html-plots/") else title)
    )
    config = {
        "section": section,
        "area": area,
        "per": per,
        "log": log,
        "assets": assets,
        "root": prefix,
    }
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(what)} · COVID-19 dashboard</title><link rel="stylesheet" href="{assets}dashboard.css"></head>
<body><header><a class="brand" href="{prefix}covid19-normal.html">infotinks / COVID-19</a><nav aria-label="Dashboards">{nav}</nav></header>
<main><h1>{escape(what)}</h1><p class="coverage">Data coverage <strong>{lo}</strong> through <strong>{hi}</strong> · Built {built} UTC</p>
<div id="app" aria-busy="true">Loading observations…</div><noscript>Enable JavaScript to explore the charts.</noscript></main>
<script>window.CONFIG={dump(config)}</script><script src="{assets}{section}-index.js"></script>
<script src="{assets}plotly.min.js"></script><script src="{assets}dashboard.js"></script></body></html>'''


def render(out, key, panel, built, release):
    directory = out / key
    directory.mkdir()
    manifest = {}
    aliases = {
        slug(a): name
        for a, name in panel.aliases.items()
        if name in panel.areas and slug(a)
    }
    for area in panel.areas:
        token = slug(area)
        if token and token not in aliases:
            aliases[token] = area
    with (out / (key + ".csv")).open("w", newline="") as f:
        export = csv.writer(f)
        export.writerow(["area", "measure", "source", "period", "date", "value"])
        for area, series in sorted(panel.areas.items()):
            packet = []
            for (metric, source, period), values in sorted(series.items()):
                if not values:
                    continue
                dates = sorted(values)
                vals = [values[d] for d in dates]
                export.writerows(
                    (area, metric, source, period, d, v) for d, v in zip(dates, vals)
                )
                packet.append(
                    {
                        "metric": metric,
                        "source": source,
                        "period": period,
                        "x": dates,
                        "y": vals,
                    }
                )
            if not packet:
                continue
            file = hashlib.sha256(area.encode()).hexdigest()[:16] + ".js"
            write(directory / file, f"window.OBS[{dump(area)}]={dump(packet)};\n")
            manifest[area] = {
                "file": file,
                "pop": panel.population.get(area),
                "links": slug(area),
                "first": min(t["x"][0] for t in packet),
                "last": max(t["x"][-1] for t in packet),
                "coverage": [
                    [
                        t["metric"],
                        t["source"],
                        t["period"],
                        t["x"][0],
                        t["x"][-1],
                        len(t["x"]),
                    ]
                    for t in packet
                ],
            }
    aliases = {a: n for a, n in aliases.items() if n in manifest}
    index = {
        "areas": manifest,
        "aliases": aliases,
        "metrics": METRICS,
        "sources": SOURCES,
        "section": key,
    }
    js(out / (key + "-index.js"), "INDEX", index)
    lo = min(a["first"] for a in manifest.values())
    hi = max(a["last"] for a in manifest.values())
    paths = []
    for path, area, log, per in chart_pages(key, manifest, aliases):
        detail = path.startswith("html-plots/")
        write(
            out / path,
            shell(
                path,
                key,
                area,
                manifest[area]["first"] if detail else lo,
                manifest[area]["last"] if detail else hi,
                log,
                per,
                built,
                release,
            ),
        )
        paths.append(path)
    if key == "world":
        by_year = defaultdict(lambda: defaultdict(list))
        for area, series in panel.areas.items():
            if area == "World" or area.startswith("International "):
                continue
            for period in ("day", "week"):
                for d, v in series.get(("cases", "WHO", period), {}).items():
                    if (d <= "2023-08-06") == (period == "day"):
                        by_year[d[:4]][d].append([area, v])
        for year, days in by_year.items():
            for row in days.values():
                row.sort(key=lambda pair: (-pair[1], pair[0]))
            write(
                out / ("rank-" + year + ".js"),
                f"window.RANK_YEARS=window.RANK_YEARS||{{}};window.RANK_YEARS[{dump(year)}]={dump(days)};",
            )
        days = sorted(d for year in by_year.values() for d in year)
        js(out / "rank-index.js", "RANK_DATES", days)
        write(
            out / "places.html",
            shell(
                "places.html",
                key,
                "World",
                days[0],
                days[-1],
                False,
                False,
                built,
                release,
            ),
        )
        paths.append("places.html")
    return paths, manifest


def assets(out):
    for name in ["dashboard.css", "dashboard.js"]:
        shutil.copyfile(ROOT / "dashboard" / name, out / name)
    shutil.copyfile(ROOT / "code/plotly-latest.min.js", out / "plotly.min.js")
