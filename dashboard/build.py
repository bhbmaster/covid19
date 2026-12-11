"""Build in isolation, verify observations, then switch the public release."""

import argparse
import fcntl
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import regions, render
from .feeds import ROOT, fetch
from .world import world_series

BUILDERS = {
    "world": world_series,
    "us": regions.states,
    "ca": regions.california,
    "canada": regions.canada,
}
# Portable checks against published history. They also catch a valid-looking
# response with entirely missing jurisdictions, the wrong time field or wrong units.
REQUIRED = {
    "world": [
        ("World", "new_cases", "WHO", "week", "2026-11-22"),
        ("United States of America", "recovered", "JHU", "day", "2020-12-13"),
    ],
    "us": [
        ("California", "cases", "CDC aggregate", "week", "2023-05-10"),
        ("California", "cert_deaths", "NCHS certificates", "week", "2026-12-05"),
        ("New York", "new_cases", "NYDOH weekly", "week", "2026-12-05"),
        ("California", "admissions", "NHSN hospitals", "week", "2026-11-28"),
    ],
    "ca": [
        ("California", "cases", "CDPH archive", "day", "2023-12-19"),
        ("California", "positive_tests", "CDPH respiratory", "week", "2026-11-28"),
        ("San Diego", "new_cases", "San Diego County", "season", "2026-07-04"),
    ],
    "canada": [
        ("Canada", "cases", "PHAC archive", "week", "2024-05-25"),
        ("Canada", "deaths", "PHAC archive", "week", "2024-09-21"),
        ("Ontario", "detections", "FluWatch+", "week", "2026-11-28"),
    ],
}


def preserve_windows(section, panel, history):
    # These publishers replace a weekly report, current season or as-of
    # snapshot. Revisions win inside the currently released reporting window.
    keep = {
        "San Diego County": ("week reported",),
        "FluWatch+": ("week",),
        "NCHS certificates": ("as of",),
        "NYDOH weekly": ("week",),
        "Alberta Health": ("week",),
    }
    saved = []
    old = history.get(section, [])
    for area, metric, source, period, pairs in old:
        series = panel.areas[area][metric, source, period]
        start = min(series, default="9999-12-31")
        for day, val in pairs:
            if day < start:
                series[day] = val
    for area, series in panel.areas.items():
        for (metric, source, period), values in series.items():
            if period in keep.get(source, ()):
                saved.append([area, metric, source, period, sorted(values.items())])
    history[section] = saved


def validate(key, panel):
    for area, m, s, p, latest in REQUIRED[key]:
        series = panel.areas.get(area, {}).get((m, s, p), {})
        if max(series, default="") < latest:
            raise ValueError(f"Incomplete {key} input for {area}, {m}, {s}")
    if len(panel.areas) < {"world": 225, "us": 55, "ca": 59, "canada": 14}[key]:
        raise ValueError(f"Missing {key} jurisdictions")
    if key == "canada":
        for area in regions.PROVINCES.values():
            if not panel.areas[area].get(("detections", "FluWatch+", "week")):
                raise ValueError(f"Missing FluWatch+ history for {area}")


def switch(link, target):
    tmp = link.with_name("." + link.name + ".new")
    if link.is_symlink() and os.readlink(link) == target:
        return
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(target)
    os.replace(tmp, link)


def build(offline=False, root=ROOT, cache=None):
    root = Path(root).resolve()
    cache = Path(cache or root / ".covid-cache")
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / ".chart-build.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("A refresh is already running.", flush=True)
        return
    releases = root / "chart-releases"
    releases.mkdir(exist_ok=True)
    published = root / "published"
    stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=releases))
    now = datetime.now(timezone.utc)
    release = now.strftime("%Y%m%dT%H%M%S%fZ")
    stamp = now.strftime("%Y-%m-%d %H:%M")
    files = {}
    downloads = None
    try:
        print("Checking source files", flush=True)
        cache.mkdir(parents=True, exist_ok=True)
        downloads = tempfile.TemporaryDirectory(prefix=".downloads-", dir=cache)
        files = fetch(cache, offline, downloads.name)
        history_file = published / "rolling-history.json"
        history = json.loads(history_file.read_bytes()) if history_file.exists() else {}
        previous = published / "coverage.json"
        old = json.loads(previous.read_bytes()) if previous.exists() else {}
        public = []
        summary = {}
        render.assets(stage)
        for key, builder in BUILDERS.items():
            print("Building " + key, flush=True)
            panel = builder(files)
            preserve_windows(key, panel, history)
            validate(key, panel)
            paths, manifest = render.render(stage, key, panel, stamp, release)
            public.extend(paths)
            summary[key] = {
                a: {"first": m["first"], "last": m["last"], "series": m["coverage"]}
                for a, m in manifest.items()
            }
            # Guard against dropping whole areas or large slices of history.
            for a, prior in old.get(key, {}).items():
                if a not in manifest:
                    raise ValueError(f"Area disappeared from {key}: {a}")
                for metric, source, period, first, last, n in prior["series"]:
                    current = panel.areas[a].get((metric, source, period), {})
                    if n > 20 and (
                        len(current) < n * 0.8
                        or not current
                        or max(current) < last[:4] + "-01-01"
                    ):
                        raise ValueError(
                            f"History unexpectedly shrank for {a}, {metric}, {source}"
                        )
            del panel
        render.write(stage / "rolling-history.json", render.dump(history))
        render.write(stage / "coverage.json", render.dump(summary))
        # Real files and their assets share a release. All public HTML entry
        # points are stable symlinks through one atomically replaced directory link.
        stage.chmod(0o755)
        final = releases / release
        os.replace(stage, final)
        for name in set(public):
            link = root / name
            link.parent.mkdir(exist_ok=True, parents=True)
            if link.exists() and link.is_dir():
                raise ValueError(f"Expected a graph file at {link}")
        switch(published, "chart-releases/" + release)
        for name in set(public):
            link = root / name
            switch(link, os.path.relpath(published / name, link.parent))
        for key, tmp in files.items():
            if tmp != cache / key:
                os.replace(tmp, cache / key)
        # Retain several generations for visitors with an open page and rollback.
        owned = sorted(
            p
            for p in releases.iterdir()
            if p.is_dir() and (p / "coverage.json").is_file()
        )
        for expired in owned[:-4]:
            shutil.rmtree(expired)
        print(f"Published {len(set(public))} graph pages from {release}", flush=True)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        for key, tmp in files.items():
            if tmp != cache / key:
                tmp.unlink(missing_ok=True)
        if downloads:
            downloads.cleanup()
        lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Rebuild from validated cached inputs"
    )
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--cache", type=Path, default=os.environ.get("COVID19_CACHE"))
    args = parser.parse_args()
    build(args.offline, args.output, args.cache)


if __name__ == "__main__":
    main()
