"use strict";
const cfg = window.CONFIG;
const idx = window.INDEX;
const app = document.querySelector("#app");
const areas = Object.keys(idx.areas).sort((a, b) =>
  a === cfg.area ? -1 : b === cfg.area ? 1 : a.localeCompare(b),
);
window.OBS = {};
const pending = new Map();
const el = (tag, text, parent) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.appendChild(node);
  return node;
};
function link(parent, text, url) {
  const a = el("a", text, parent);
  a.href = url;
  return a;
}
function load(path) {
  if (!pending.has(path)) {
    pending.set(
      path,
      new Promise((resolve, reject) => {
        const script = el("script");
        script.onload = resolve;
        script.onerror = () => {
          pending.delete(path);
          reject(new Error("Could not load " + path));
        };
        script.src = cfg.assets + path;
        document.head.appendChild(script);
      }),
    );
  }
  return pending.get(path);
}
function selector(parent, label, options, value) {
  const field = el("label", label, parent);
  const select = el("select", undefined, field);
  select.setAttribute("aria-label", label);
  for (const [key, title] of options) {
    select.add(new Option(title, key, false, key === value));
  }
  return select;
}
function table(parent, headers) {
  const wrap = el("div", undefined, parent);
  wrap.className = "table-wrap";
  const t = el("table", undefined, wrap);
  const tr = t.createTHead().insertRow();
  headers.forEach((v) => el("th", v, tr));
  return t.createTBody();
}
function row(body, values) {
  const tr = body.insertRow();
  values.forEach((v) => el("td", v, tr));
  return tr;
}
const dateNumber = (d) => Date.parse(d + "T00:00:00Z") / 86400000;
const isoDate = (n) => new Date(n * 86400000).toISOString().slice(0, 10);
const format = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 3 });
function compact(n) {
  if (n === null || n === undefined) return "";
  const a = Math.abs(n);
  return n.toLocaleString("en-US", {
    maximumFractionDigits: a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3,
  });
}
function longDate(d) {
  return new Date(d + "T00:00:00Z").toLocaleDateString("en-US", {
    timeZone: "UTC",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}
function monthYear(d) {
  return new Date(d + "T00:00:00Z").toLocaleDateString("en-US", {
    timeZone: "UTC",
    year: "numeric",
    month: "short",
  });
}
function checked(parent, label, value) {
  const field = el("label", undefined, parent);
  const box = el("input", undefined, field);
  box.type = "checkbox";
  box.checked = value;
  field.append(document.createTextNode(label));
  return box;
}
function error(err) {
  app.removeAttribute("aria-busy");
  const msg = el("p", err.message, app);
  msg.className = "error";
}
async function rankings() {
  await load("rank-index.js");
  app.replaceChildren();
  const note =
    "Ranked by cumulative reported cases among places with a WHO case observation for the selected period. Coverage varies by date. Daily dates run through August 6, 2023, followed by week-ending dates.";
  el("p", note, app).className = "notice";
  const controls = el("div", undefined, app);
  controls.className = "controls";
  const dates = window.RANK_DATES;
  const pick = selector(
    controls,
    "Reporting date",
    dates
      .slice()
      .reverse()
      .map((d) => [d, d]),
    dates[dates.length - 1],
  );
  const status = el("p", undefined, app);
  const body = table(app, [
    "Rank",
    "Country or area",
    "Cumulative reported cases",
  ]);
  let request = 0;
  async function refresh() {
    const id = ++request;
    const day = pick.value;
    // Year files can arrive out of order. Each script registers its own year.
    await load("rank-" + day.slice(0, 4) + ".js");
    if (id !== request) return;
    const list = window.RANK_YEARS[day.slice(0, 4)][day];
    body.replaceChildren();
    let rank = 0;
    list.forEach(([area, n], i) => {
      if (!i || list[i - 1][1] !== n) rank = i + 1;
      const tr = row(body, [rank, "", format(n)]);
      link(
        tr.cells[1],
        area,
        "html-plots/" + idx.areas[area].links + "-plot-NORMAL.html",
      );
    });
    status.textContent =
      list.length + " reporting countries and areas · " + day;
  }
  pick.onchange = () => refresh().catch(error);
  await refresh();
}

// Seaborn "deep" palette, matching the original infotinks plots.
const PALETTE = [
  "#4C72B0",
  "#DD8452",
  "#55A868",
  "#C44E52",
  "#8172B3",
  "#937860",
  "#DA8BC3",
  "#8C8C8C",
  "#CCB974",
  "#64B5CD",
];
const DASHES = ["solid", "dash", "dashdot", "longdash", "longdashdot"];
const MAX_PLACES = 8;
// Charts are laid out two per row: cases beside deaths, as in the original grid.
const CHARTS = [
  {
    id: "cases",
    title: "Total reported cases",
    metrics: ["cases"],
    kind: "total",
  },
  {
    id: "deaths",
    title: "Total reported deaths",
    metrics: ["deaths", "cert_total"],
    kind: "total",
  },
  {
    id: "new_cases",
    title: "New cases · average per day",
    metrics: ["new_cases", "notifications"],
    kind: "rate",
  },
  {
    id: "new_deaths",
    title: "New deaths · average per day",
    metrics: ["new_deaths", "cert_deaths"],
    kind: "rate",
  },
  {
    id: "admissions",
    title: "Hospital admissions · average per day",
    metrics: ["admissions"],
    kind: "rate",
  },
  {
    id: "tests",
    title: "Positive tests and lab detections · average per day",
    metrics: ["positive_tests", "detections"],
    kind: "rate",
  },
  {
    id: "recovery",
    title: "Recoveries and active cases",
    metrics: ["recovered", "active", "active_reporting"],
    kind: "total",
  },
  {
    id: "pct",
    title: "Deaths and recoveries as a share of cases",
    metrics: ["death_pct", "recovery_pct"],
    kind: "pct",
  },
];
const CHART_OF = {};
CHARTS.forEach((c) => c.metrics.forEach((m) => (CHART_OF[m] = c)));
const SHORT = {
  cases: "Cases",
  deaths: "Deaths",
  cert_total: "Death certificates",
  new_cases: "Cases",
  notifications: "Case records",
  new_deaths: "Deaths",
  cert_deaths: "Death certificates",
  admissions: "Admissions",
  positive_tests: "Positive tests",
  detections: "Lab detections",
  recovered: "Recovered",
  active: "Active",
  active_reporting: "Active, reporting areas",
  death_pct: "Death %",
  recovery_pct: "Recovery %",
};
const PERIOD = {
  day: "daily",
  week: "weekly",
  month: "monthly",
  "month end": "monthly",
  "as of": "latest total",
  "week reported": "weekly by report date",
  season: "by season",
};
// A longer interval between observations than this is drawn as a gap.
const GAP = {
  day: 15,
  week: 10,
  "week reported": 10,
  month: 32,
  "month end": 32,
  season: 400,
};
const STEP = { month: true, season: true };

// Days covered by an incident count dated at the end of its period.
function spanDays(period, day, previous) {
  if (period === "week" || period === "week reported") return 7;
  if (period === "month") return Number(day.slice(8, 10));
  if (period === "season")
    return previous ? dateNumber(day) - dateNumber(previous) : 364;
  return 1;
}
// Trailing seven-calendar-day mean. A weekly report filed on one day becomes
// that week's daily average instead of a one-day spike.
function rolling(s) {
  const t = s.x.map(dateNumber);
  const out = [];
  let j = 0;
  let sum = 0;
  for (let i = 0; i < t.length; i++) {
    sum += s.y[i];
    while (t[j] <= t[i] - 7) sum -= s.y[j++];
    out.push(sum / 7);
  }
  return out;
}
function series(s, kind, scale, raw) {
  const x = [];
  const y = [];
  const text = [];
  const gap = raw ? 1.5 : GAP[s.period] || 32;
  const smooth = kind === "rate" && s.period === "day" && !raw;
  const values = smooth ? rolling(s) : s.y;
  let last;
  s.x.forEach((d, i) => {
    const n = values[i];
    const reported = s.y[i];
    let v = n;
    let note = "";
    if (kind === "rate" && !smooth && !raw) {
      const days = spanDays(s.period, d, s.x[i - 1]);
      v = n / days;
      note =
        days > 1
          ? "(" +
            compact(reported * scale) +
            " in " +
            (s.period.startsWith("week") ? "week" : s.period) +
            ")"
          : "";
    } else if (smooth) {
      note = "(7-day average)";
    } else if (raw) {
      note = "(reported that day)";
    }
    const value = v === null ? null : v * scale;
    const label =
      compact(value) + (kind === "rate" ? " per day" : kind === "pct" ? "%" : "");
    const fresh = !last || dateNumber(d) - dateNumber(last) > gap;
    if (last && fresh) {
      x.push(d);
      y.push(null);
      text.push(["", ""]);
    }
    // Monthly and seasonal averages are drawn across the period they cover.
    if (fresh && STEP[s.period] && kind === "rate") {
      x.push(isoDate(dateNumber(d) - spanDays(s.period, d, s.x[i - 1])));
      y.push(value);
      text.push([label, note]);
    }
    x.push(d);
    y.push(value);
    text.push([label, note]);
    last = d;
  });
  return { x, y, customdata: text };
}
function overviewNote(section) {
  return {
    world:
      "WHO supplies reported cases and deaths. Weekly reporting continues for participating countries; a line stops where a country stopped reporting that measure to WHO. World totals include historical counts from places that stopped reporting. Johns Hopkins recovery figures end with historical reporting in 2021.",
    us: "Case counts end in 2023–24 because NYT, CDC aggregate reporting and CDC case surveillance stopped. Death certificates (NCHS) and hospital admissions (NHSN) continue to the latest week. NHSN reporting was voluntary from May to October 2024, so those weeks cover fewer hospitals. New York includes New York City.",
    ca: "California’s county case series ends in December 2023 and CDC case records end in mid-2024. Newer CDPH surveillance covers the state and its public-health regions as positive tests and death certificates, plus selected counties. Positive tests, reported cases and death certificates are separate measures.",
    canada:
      "Federal case and death reporting ended in 2024. FluWatch+ laboratory detections continue for every province and territory. Alberta also publishes weekly confirmed cases and Québec’s daily feed runs to August 2026. Each line identifies its source.",
  }[section];
}
const RATE_NOTE =
  "New-count charts show an average per day so daily, weekly and monthly reports line up: daily reports as a 7-day average, weekly and monthly totals divided by the days they cover. Hover a point for the reported count.";

async function charts() {
  app.replaceChildren();
  const layout = el("div", undefined, app);
  layout.className = "layout";
  const side = el("aside", undefined, layout);
  side.className = "sidebar";
  const main = el("div", undefined, layout);
  main.className = "content";

  // Place picker: a tall list that can be filtered. A plain click shows one
  // place; Ctrl/Cmd-click adds places for comparison.
  const noun = { world: "countries", us: "states", ca: "counties", canada: "provinces" }[
    cfg.section
  ];
  const findLabel = el("label", "Places", side);
  findLabel.className = "places-label";
  const find = el("input", undefined, findLabel);
  find.type = "search";
  find.placeholder = "Search " + areas.length + " " + noun + "…";
  find.setAttribute("aria-label", "Search places");
  const list = el("select", undefined, side);
  list.multiple = true;
  list.className = "places";
  list.setAttribute("aria-label", "Places to chart");
  const hint = el(
    "p",
    "Click to show a place. Ctrl/⌘-click to compare up to " + MAX_PLACES + ".",
    side,
  );
  hint.className = "hint";
  const chartPick = selector(
    side,
    "Charts",
    [["", "All charts"], ...CHARTS.map((c) => [c.id, c.title])],
    "",
  );
  const opts = el("div", undefined, side);
  opts.className = "options";
  const per = checked(opts, "Per 100,000 people", cfg.per);
  const log = checked(opts, "Log scale", cfg.log);
  const raw = checked(opts, "Show daily reports", false);
  const reset = el("button", "Reset view", side);
  reset.type = "button";

  el("p", overviewNote(cfg.section) + " " + RATE_NOTE, main).className = "notice";
  const chips = el("div", undefined, main);
  chips.className = "chips";
  const stats = el("div", undefined, main);
  stats.className = "stats";
  const grid = el("div", undefined, main);
  grid.className = "charts";
  const details = el("details", undefined, main);
  el("summary", "Sources and coverage for the selected places", details);
  const coverage = el("div", undefined, details);
  const csv = link(
    main,
    "Download all observations for this dashboard (CSV)",
    cfg.assets + cfg.section + ".csv",
  );
  csv.download = cfg.section + ".csv";

  function fromHash() {
    const names = decodeURIComponent(location.hash.slice(1))
      .split(",")
      .map((h) => idx.aliases[h] || (idx.areas[h] ? h : null))
      .filter(Boolean);
    return [...new Set(names)].slice(0, MAX_PLACES);
  }
  let chosen = fromHash();
  if (!chosen.length) chosen = [cfg.area];

  let query = null;
  function fillList() {
    const q = find.value.trim().toLowerCase();
    const keep = new Set(chosen);
    const top = q === query ? list.scrollTop : 0;
    list.replaceChildren();
    for (const a of areas) {
      if (q && !keep.has(a) && !a.toLowerCase().includes(q)) continue;
      list.add(new Option(a, a, false, keep.has(a)));
    }
    if (query === null) {
      // First render: bring the selected place into view.
      const opt = list.selectedOptions[0];
      if (opt && opt.index > 4) list.scrollTop = opt.offsetTop - 60;
    } else list.scrollTop = top;
    query = q;
  }
  function setChosen(next) {
    chosen = next.slice(0, MAX_PLACES);
    fillList();
    const hash = "#" + chosen.map((a) => idx.areas[a].links).join(",");
    if (location.hash !== hash) history.replaceState(null, "", hash);
    draw().catch(error);
  }
  find.oninput = fillList;
  find.onkeydown = (e) => {
    if (e.key === "Enter" && list.options.length) {
      e.preventDefault();
      const first = [...list.options].find(
        (o) => !chosen.includes(o.value) || list.options.length === 1,
      );
      if (first) setChosen([first.value]);
    }
  };
  list.onchange = () => {
    const picked = Array.from(list.selectedOptions, (o) => o.value);
    if (!picked.length) return fillList();
    const kept = chosen.filter((a) => picked.includes(a));
    setChosen([...kept, ...picked.filter((a) => !kept.includes(a))]);
  };
  reset.onclick = () => {
    find.value = "";
    chartPick.value = "";
    per.checked = cfg.per;
    log.checked = cfg.log;
    raw.checked = false;
    setChosen([cfg.area]);
  };
  for (const input of [chartPick, per, log, raw])
    input.onchange = () => draw().catch(error);
  window.addEventListener("hashchange", () => {
    const names = fromHash();
    if (names.length && names.join() !== chosen.join()) setChosen(names);
  });

  function renderChips() {
    chips.replaceChildren();
    el("span", chosen.length > 1 ? "Comparing" : "Showing", chips).className =
      "chips-label";
    chosen.forEach((a, i) => {
      const chip = el("span", undefined, chips);
      chip.className = "chip";
      if (chosen.length > 1) {
        chip.style.borderColor = PALETTE[i % PALETTE.length];
        const swatch = el("i", undefined, chip);
        swatch.style.background = PALETTE[i % PALETTE.length];
      }
      el("b", a, chip);
      const m = idx.areas[a];
      el("small", " " + longDate(m.first) + " – " + longDate(m.last), chip);
      if (per.checked)
        el(
          "small",
          m.pop ? " · pop. " + format(m.pop) : " · population unavailable",
          chip,
        );
      if (chosen.length > 1) {
        const x = el("button", "×", chip);
        x.type = "button";
        x.title = "Remove " + a;
        x.setAttribute("aria-label", "Remove " + a);
        x.onclick = () => setChosen(chosen.filter((b) => b !== a));
      }
    });
  }

  function renderStats(a) {
    stats.replaceChildren();
    if (chosen.length > 1) return;
    const pop = idx.areas[a].pop;
    const scale = per.checked && pop ? 100000 / pop : 1;
    const suffix = per.checked && pop ? " per 100,000" : "";
    const pick = (metrics) =>
      window.OBS[a]
        .filter((s) => metrics.includes(s.metric) && s.period !== "as of")
        .sort(
          (p, q) =>
            q.x[q.x.length - 1].localeCompare(p.x[p.x.length - 1]) ||
            metrics.indexOf(p.metric) - metrics.indexOf(q.metric),
        )[0];
    for (const [label, metrics, kind] of [
      ["Total cases", ["cases"], "total"],
      ["Total deaths", ["deaths", "cert_total"], "total"],
      ["New cases per day", ["new_cases", "notifications"], "rate"],
      ["New deaths per day", ["new_deaths", "cert_deaths"], "rate"],
      ["Hospital admissions per day", ["admissions"], "rate"],
      ["Positive tests per day", ["positive_tests", "detections"], "rate"],
    ]) {
      const s = pick(metrics);
      if (!s) continue;
      const i = s.x.length - 1;
      const v =
        kind === "rate"
          ? s.period === "day"
            ? rolling(s)[i]
            : s.y[i] / spanDays(s.period, s.x[i], s.x[i - 1])
          : s.y[i];
      const tile = el("div", undefined, stats);
      tile.className = "stat";
      el("span", label + suffix, tile);
      el("strong", compact(v * scale), tile);
      el(
        "small",
        s.source + " · " + PERIOD[s.period] + " · " + longDate(s.x[i]),
        tile,
      );
    }
  }

  let version = 0;
  let plots = [];
  async function draw() {
    const id = ++version;
    const places = chosen.slice();
    await Promise.all(
      places.map((a) => load(cfg.section + "/" + idx.areas[a].file)),
    );
    if (version !== id) return;
    for (const p of plots) Plotly.purge(p);
    plots = [];
    grid.replaceChildren();
    coverage.replaceChildren();
    renderChips();
    renderStats(places[0]);
    const body = table(coverage, [
      "Place",
      "Measure",
      "Source",
      "Period",
      "First report",
      "Last report",
      "Observations",
    ]);
    const compare = places.length > 1;
    // One color per source for a single place; one color per place when comparing.
    const sourceColor = new Map();
    const groups = new Map();
    let lo = Infinity;
    let hi = -Infinity;
    places.forEach((a, pi) => {
      const pop = idx.areas[a].pop;
      const obs = window.OBS[a];
      // When a source publishes both daily and weekly files, show the one that
      // runs later. The other remains one legend click away.
      const ends = new Map();
      for (const s of obs) {
        if (s.period !== "day" && s.period !== "week") continue;
        const key = s.metric + "|" + s.source;
        const end = s.x[s.x.length - 1];
        const best = ends.get(key) || { end: "", period: "", seen: {} };
        best.seen[s.period] = true;
        if (end > best.end || (end === best.end && s.period === "day")) {
          best.end = end;
          best.period = s.period;
        }
        ends.set(key, best);
      }
      for (const s of obs) {
        const tr = row(body, [
          a,
          idx.metrics[s.metric],
          "",
          s.period,
          s.x[0],
          s.x[s.x.length - 1],
          s.x.length,
        ]);
        link(tr.cells[2], s.source, idx.sources[s.source]);
        const chart = CHART_OF[s.metric];
        if (!chart) continue;
        if (chartPick.value && chartPick.value !== chart.id) continue;
        const pct = chart.kind === "pct";
        if (per.checked && !pop && !pct) continue;
        const scale = per.checked && !pct ? 100000 / pop : 1;
        if (!groups.has(chart.id)) groups.set(chart.id, { chart, traces: [], metrics: {}, lines: {} });
        const g = groups.get(chart.id);
        (g.metrics[s.source] = g.metrics[s.source] || new Set()).add(s.metric);
        if (!sourceColor.has(s.source))
          sourceColor.set(s.source, PALETTE[sourceColor.size % PALETTE.length]);
        const color = compare ? PALETTE[pi % PALETTE.length] : sourceColor.get(s.source);
        const best = ends.get(s.metric + "|" + s.source);
        const preferred = !best || !(s.period in best.seen) || best.period === s.period;
        // Each place's first visible line in a chart is solid; further
        // sources for the same place get dashes when comparing.
        g.lines[a] = g.lines[a] || 0;
        const dash = !preferred
          ? "dot"
          : compare
            ? DASHES[g.lines[a]++ % DASHES.length]
            : "solid";
        const end = s.x[s.x.length - 1];
        lo = Math.min(lo, dateNumber(s.x[0]));
        hi = Math.max(hi, dateNumber(end));
        const few = s.x.length < 40 || s.period === "as of";
        const trace = {
          ...series(s, chart.kind, scale, false),
          type: "scatter",
          mode: s.period === "as of" ? "markers" : few ? "lines+markers" : "lines",
          line: { color, width: 2, dash, shape: STEP[s.period] && chart.kind === "rate" ? "vh" : "linear" },
          marker: { color, size: s.period === "as of" ? 9 : 5, symbol: s.period === "as of" ? "diamond" : "circle" },
          connectgaps: false,
          visible: preferred ? true : "legendonly",
          meta: { metric: s.metric, source: s.source, period: s.period, place: a, end },
        };
        g.traces.push(trace);
        if (raw.checked && chart.kind === "rate" && s.period === "day") {
          g.traces.push({
            ...series(s, chart.kind, scale, true),
            type: "scatter",
            mode: "lines+markers",
            line: { color, width: 0.8 },
            marker: { color, size: 2 },
            opacity: 0.35,
            connectgaps: false,
            visible: preferred ? true : "legendonly",
            meta: { metric: s.metric, source: s.source, period: s.period, place: a, end, raw: true },
          });
        }
      }
    });
    // Start on January 1 so every year gets a tick label.
    const range = [isoDate(dateNumber(isoDate(lo).slice(0, 4) + "-01-01") - 12), isoDate(hi + 25)];
    const order = CHARTS.map((c) => c.id);
    const shown = [...groups.values()].sort(
      (p, q) => order.indexOf(p.chart.id) - order.indexOf(q.chart.id),
    );
    grid.classList.toggle("single", shown.length === 1);
    for (const g of shown) {
      for (const t of g.traces) {
        const m = t.meta;
        let name = m.source + " · " + PERIOD[m.period];
        if (m.raw) name += " reports";
        // Name the measure only where one source supplies several in a chart.
        if (g.metrics[m.source].size > 1) name = SHORT[m.metric] + ": " + name;
        if (compare) name = m.place + " · " + name;
        if (dateNumber(m.end) < hi - 60 && m.period !== "as of")
          name += " (to " + monthYear(m.end) + ")";
        t.name = name;
        t.hovertemplate =
          "%{x|%b %d, %Y}<br><b>%{customdata[0]}</b> %{customdata[1]}<extra>" +
          name +
          "</extra>";
        delete t.meta;
      }
      const panel = el("section", undefined, grid);
      panel.className = "panel";
      el("h2", g.chart.title, panel);
      const plot = el("div", undefined, panel);
      plot.className = "plot";
      plot.setAttribute("aria-label", g.chart.title);
      // Leave room below the chart for long comparison legends.
      if (g.traces.length > 3 && !grid.classList.contains("single"))
        plot.style.height = Math.min(400 + 18 * (g.traces.length - 3), 680) + "px";
      const units =
        g.chart.kind === "pct"
          ? "percent"
          : (per.checked ? "per 100,000" : "count") +
            (g.chart.kind === "rate" ? " per day" : "");
      plots.push(plot);
      await Plotly.newPlot(
        plot,
        g.traces,
        {
          margin: { l: 56, r: 12, b: 8, t: 8 },
          paper_bgcolor: "#fff",
          plot_bgcolor: "#eaeaf2",
          hovermode: "closest",
          hoverlabel: { namelength: -1 },
          legend: {
            orientation: "h",
            x: 0,
            y: -0.1,
            yanchor: "top",
            font: { size: 11 },
            itemclick: "toggle",
            itemdoubleclick: "toggleothers",
          },
          xaxis: {
            type: "date",
            range,
            dtick: "M12",
            tickformat: "%Y",
            gridcolor: "#fff",
            linecolor: "#fff",
            zeroline: false,
            automargin: true,
          },
          yaxis: {
            title: { text: units, font: { size: 11 } },
            type: log.checked && g.chart.kind !== "pct" ? "log" : "linear",
            rangemode: "tozero",
            gridcolor: "#fff",
            zeroline: false,
            automargin: true,
          },
          font: { family: "Inter, system-ui, sans-serif", size: 12, color: "#223e4b" },
          showlegend: true,
        },
        {
          responsive: true,
          displaylogo: false,
          scrollZoom: false,
          modeBarButtonsToRemove: ["lasso2d", "select2d", "toggleSpikelines"],
        },
      );
      if (version !== id) return;
    }
    // Zooming the dates of one chart zooms them all, like the original subplots.
    let syncing = false;
    for (const p of plots) {
      p.on("plotly_relayout", (ev) => {
        if (syncing) return;
        let next;
        if (ev["xaxis.range[0]"] !== undefined)
          next = [ev["xaxis.range[0]"], ev["xaxis.range[1]"]];
        else if (ev["xaxis.range"]) next = ev["xaxis.range"];
        else if (ev["xaxis.autorange"]) next = range;
        else return;
        syncing = true;
        Promise.all(
          plots
            .filter((q) => q !== p || ev["xaxis.autorange"])
            .map((q) => Plotly.relayout(q, { "xaxis.range": next })),
        ).finally(() => (syncing = false));
      });
    }
    if (!groups.size) el("p", "No observations for this selection.", grid);
  }

  fillList();
  if (cfg.section === "world") {
    const dir = el("details", undefined, main);
    el("summary", "Individual country charts", dir);
    const body = table(dir, ["Country or area", "Raw", "Per 100,000"]);
    for (const a of areas) {
      const tr = row(body, [a, "", ""]);
      const file = cfg.root + "html-plots/" + idx.areas[a].links + "-plot-";
      for (const [i, suffix] of [
        [1, ""],
        [2, "-perpop"],
      ]) {
        link(tr.cells[i], "Normal", file + "NORMAL" + suffix + ".html");
        tr.cells[i].append(" / ");
        link(tr.cells[i], "Log", file + "LOG" + suffix + ".html");
      }
    }
  }
  await draw();
}
(location.pathname.endsWith("places.html") ? rankings() : charts())
  .then(() => app.setAttribute("aria-busy", "false"))
  .catch(error);
