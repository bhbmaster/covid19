"use strict";
const cfg = window.CONFIG;
const idx = window.INDEX;
const app = document.querySelector("#app");
const areas = Object.keys(idx.areas);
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
const format = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 3 });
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
const colors = [
  "#08647c",
  "#ae4135",
  "#496b2b",
  "#724491",
  "#ad7019",
  "#3368ad",
  "#75443c",
  "#347768",
];
function points(s, pop, per) {
  const x = [],
    y = [];
  const interval = {
    day: 1,
    week: 7,
    month: 31,
    "month end": 31,
    "week reported": 7,
    season: 374,
  }[s.period];
  let last;
  s.x.forEach((d, i) => {
    if (last && interval && dateNumber(d) - dateNumber(last) > interval) {
      x.push(d);
      y.push(null);
    }
    const value = s.y[i];
    x.push(d);
    y.push(per && !s.metric.endsWith("_pct") ? (value * 100000) / pop : value);
    last = d;
  });
  return { x, y };
}
function dailyMean(s, pop, per) {
  const trace = { metric: s.metric, period: "day", x: [], y: [] };
  for (let i = 6; i < s.x.length; i++) {
    if (dateNumber(s.x[i]) - dateNumber(s.x[i - 6]) === 6) {
      trace.x.push(s.x[i]);
      trace.y.push(s.y.slice(i - 6, i + 1).reduce((sum, n) => sum + n, 0) / 7);
    }
  }
  return points(trace, pop, per);
}
function overviewNote(section) {
  return {
    world:
      "WHO supplies reported cases and deaths. Weekly reporting continues for participating countries. Dates on the daily chart are reporting dates and can include several days of cases. Weekly counts have their own chart. World totals include historical counts from places that stopped reporting. Johns Hopkins recovery figures end with historical reporting.",
    us: "NYT daily and CDC weekly totals can differ. Monthly CDC notifications count published records with a known geography. Death certificates have their own series. Small weekly counts may be suppressed. New York includes New York City.",
    ca: "California’s original county series ends in 2023. Monthly CDC notifications give additional coverage for counties identified in the public records. Newer surveillance covers the state, named regions, and selected counties. Positive tests, reported cases and death certificates are separate measures.",
    canada:
      "Federal surveillance and provincial archives cover different reporting periods. FluWatch+ counts laboratory detections. Alberta also publishes weekly confirmed cases. Each line identifies its source.",
  }[section];
}
async function charts() {
  const hash = decodeURIComponent(location.hash.slice(1));
  const initial = idx.aliases[hash] || cfg.area;
  app.replaceChildren();
  el("p", overviewNote(cfg.section), app).className = "notice";
  const controls = el("div", undefined, app);
  controls.className = "controls";
  const select = selector(
    controls,
    "Place",
    areas.map((a) => [a, a]),
    initial,
  );
  const compare = selector(
    controls,
    "Compare with",
    [["", "Choose another place"], ...areas.map((a) => [a, a])],
    "",
  );
  compare.multiple = true;
  compare.size = 3;
  compare.options[0].textContent = "No comparison";
  compare.setAttribute("aria-label", "Compare with");
  const filter = selector(
    controls,
    "Measure",
    [["", "All measures"], ...Object.entries(idx.metrics)],
    "",
  );
  const opts = el("div", undefined, app);
  opts.className = "options";
  const per = checked(opts, "Per 100,000 people", cfg.per);
  const log = checked(opts, "Log scale", cfg.log);
  const avg = checked(opts, "7-day mean on daily incidence", false);
  const caption = el("p", undefined, app);
  const charts = el("div", undefined, app);
  const details = el("details", undefined, app);
  el("summary", "Sources and coverage for the selected places", details);
  const coverage = el("div", undefined, details);
  const csv = link(
    app,
    "Download all observations for this dashboard (CSV)",
    cfg.assets + cfg.section + ".csv",
  );
  csv.download = cfg.section + ".csv";
  let version = 0;
  async function draw() {
    const id = ++version;
    const chosen = [
      ...new Set(
        [
          select.value,
          ...Array.from(compare.selectedOptions, (o) => o.value),
        ].filter(Boolean),
      ),
    ];
    await Promise.all(
      chosen.map((a) => load(cfg.section + "/" + idx.areas[a].file)),
    );
    if (version !== id) return;
    for (const graph of charts.querySelectorAll(".plot")) Plotly.purge(graph);
    charts.replaceChildren();
    coverage.replaceChildren();
    const body = table(coverage, [
      "Place",
      "Measure",
      "Source",
      "Period",
      "First report",
      "Last report",
      "Observations",
    ]);
    const groups = new Map();
    for (const a of chosen) {
      const pop = idx.areas[a].pop;
      for (const s of window.OBS[a]) {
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
        if (filter.value && filter.value !== s.metric) continue;
        if (per.checked && !pop && !s.metric.endsWith("_pct")) continue;
        const dated = [
          "notifications",
          "new_cases",
          "new_deaths",
          "cert_deaths",
          "positive_tests",
          "detections",
        ].includes(s.metric);
        const group = s.metric + (dated ? " / " + s.period : "");
        if (!groups.has(group))
          groups.set(group, {
            metric: s.metric,
            period: dated ? s.period : "",
            traces: [],
          });
        const traces = groups.get(group).traces;
        const c = colors[traces.length % colors.length];
        const name =
          (chosen.length > 1 ? a + " · " : "") + s.source + " · " + s.period;
        traces.push({
          ...points(s, pop, per.checked),
          type: "scatter",
          mode: "lines+markers",
          marker: { size: 3, color: c },
          line: { color: c, width: 1.5 },
          name,
          connectgaps: false,
          hovertemplate:
            "%{x|%b %d, %Y}<br>%{y:,.3~f}<extra>" + name + "</extra>",
        });
        if (avg.checked && s.period === "day" && s.metric.startsWith("new_")) {
          traces.push({
            ...dailyMean(s, pop, per.checked),
            type: "scatter",
            mode: "lines",
            line: { color: c, width: 2, dash: "dot" },
            name: name + " · 7-day mean",
            connectgaps: false,
          });
        }
      }
    }
    caption.textContent = chosen
      .map((a) => {
        const m = idx.areas[a];
        return (
          a +
          " · " +
          m.first +
          " through " +
          m.last +
          (per.checked
            ? m.pop
              ? " · population " + format(m.pop)
              : " · population unavailable"
            : "")
        );
      })
      .join(" | ");
    const order = Object.keys(idx.metrics);
    const renders = [];
    for (const g of [...groups.values()].sort(
      (a, b) => order.indexOf(a.metric) - order.indexOf(b.metric),
    )) {
      const panel = el("section", undefined, charts);
      panel.className = "panel";
      const units = g.metric.endsWith("_pct")
        ? "percent"
        : per.checked
          ? "per 100,000"
          : "count";
      const title =
        idx.metrics[g.metric] + (g.period ? " per " + g.period : "");
      el("h2", title, panel);
      const plot = el("div", undefined, panel);
      plot.className = "plot";
      plot.setAttribute("aria-label", title);
      renders.push(
        Plotly.newPlot(
          plot,
          g.traces,
          {
            margin: { l: 70, r: 18, b: 65, t: 15 },
            legend: { orientation: "h", y: -0.24 },
            hovermode: "closest",
            xaxis: { type: "date", gridcolor: "#edf1f2" },
            yaxis: {
              title: units,
              type: log.checked ? "log" : "linear",
              gridcolor: "#e2e9e9",
            },
            font: { family: "Inter, system-ui, sans-serif", color: "#223e4b" },
            showlegend: true,
          },
          { responsive: true, displaylogo: false, scrollZoom: false },
        ),
      );
    }
    if (!groups.size) el("p", "No observations for this selection.", charts);
    await Promise.all(renders);
  }
  for (const input of [select, compare, filter, per, log, avg])
    input.onchange = () => draw().catch(error);
  if (cfg.section === "world") {
    const dir = el("details", undefined, app);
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
  window.addEventListener("hashchange", () => {
    const n = idx.aliases[decodeURIComponent(location.hash.slice(1))];
    if (n) {
      select.value = n;
      draw().catch(error);
    }
  });
  await draw();
}
(location.pathname.endsWith("places.html") ? rankings() : charts())
  .then(() => app.setAttribute("aria-busy", "false"))
  .catch(error);
