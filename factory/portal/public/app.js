const $ = (q) => document.querySelector(q);
const paths = {
  play: "M6 4L20 12 6 20Z",
  check: "M5 12l5 5L20 6",
  right: "M9 5l7 7-7 7",
  arrow: "M3 12h17m-6-6 6 6-6 6",
  up: "M5 19 19 5M6 5h13v13",
  cross: "M5 5l14 14m0-14L5 19",
  clock: "M12 7v5l4 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  branch: "M6 3v12m12-6c0 6-8 3-11 7 M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  pipeline:
    "M8 6h6a4 4 0 0 1 0 8h-4a2 2 0 0 0 0 4h6M8 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0M22 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  speed: "M3 18a10 10 0 1 1 18 0H3m9-4 5-6",
  folder: "M3 5h7l3 3h8v12H3Z",
  shield: "M12 2l9 4v6q0 6-9 10-9-4-9-10V6ZM8 12l3 3 5-6",
  layers: "M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
  crown: "M3 7l5 4 4-7 4 7 5-4-2 10H5ZM6 20h12",
  refresh: "M20 5v6h-6M4 19v-6h6M4 9a9 9 0 0 1 16 1M20 15a9 9 0 0 1-16-1",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  test: "M9 3h6m-5 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
  code: "M7 6l-6 6 6 6m10-12 6 6-6 6M14 4l-4 16",
  list: "M9 6h12M9 12h12M9 18h12M3 6h1m-1 6h1m-1 6h1",
};
function icon(k, size = 16) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${k === "play" ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
}
const esc = (x) =>
  String(x ?? "—").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const repo = "https://github.com/babilonio/CodingGame";
const product = new URLSearchParams(location.search).get("product") || "";
const query = product ? "?product=" + encodeURIComponent(product) : "";
let stages = [],
  parts = [],
  game;
function configure() {
  game = data.products[data.product];
  const root = "products/" + data.product + "/";
  const commands = data.commands;
  document.title = game.name + " · Bot Factory";
  stages = [
    [
      "Build",
      commands[0],
      "Makefile",
      "GNU Make builds the standalone C++17 bot from a clean Git archive. Warnings are enabled. Each run starts in its own temporary directory.",
      "C++ source → executable",
    ],
    [
      "Port parity",
      commands[1],
      "factory/checks.py",
      game.port,
      "First response ≤ 1,000 ms · later replies ≤ 50 ms",
    ],
    ["Strategy", commands[2], root + "contracts.py", game.strategy, "1,000 turns · two runs"],
    [
      "Test suite",
      commands[3],
      root + "tests",
      "Run the shared process tests and this product’s protocol, scenario and replay tests. Both suites must pass.",
      "Offline tests · no arena quota",
    ],
    [
      "Mutations",
      commands[4],
      root + "adapter.py",
      game.mutations + " Each must fail for the expected reason after a clean control passes.",
      "4 known defects · temporary copies",
    ],
  ];
  parts = [
    [
      "code",
      "blue",
      "Bot and reference",
      game.protocol,
      root + "bot.cpp",
      "C++ bot",
      "legacy/" + data.product + ".py",
      "Python reference",
    ],
    [
      "layers",
      "purple",
      "Scenario generator",
      game.scenarios + " A seed reproduces the same inputs for both programs.",
      root + "scenarios.py",
      "Scenarios",
    ],
    [
      "clock",
      "amber",
      "Interactive runner",
      "The runner sends one turn, waits for flushed output and measures the reply time. The adapter checks orders against the current state.",
      "factory/interactive.py",
      "Runner",
      root + "contracts.py",
      "Rules",
    ],
    [
      "shield",
      "",
      "Private scenarios",
      "Reviewers can add their own cases against a frozen candidate. Reports keep hashes and results without exposing the private cases.",
      "factory/holdout.py",
      "Holdout checks",
    ],
    [
      "test",
      "rose",
      "Paired evaluation",
      "Compare fresh replays with the same rules, opponent, seat and game options. Missing evidence yields an inconclusive verdict.",
      "factory/paired.py",
      "Evaluator",
    ],
    [
      "crown",
      "amber",
      "Release and feedback",
      "The job runner checks the submitted source against the approved candidate. Arena compares ranked releases that played under the same rules.",
      "factory/job.py",
      "Job runner",
      "factory/observe.py",
      "Battle analysis",
    ],
  ];
}
function switcher() {
  const tabs = Object.entries(data.products)
    .map(
      ([id, info]) =>
        `<a href="?product=${encodeURIComponent(id)}#${page()}" class="flex" ${id === data.product ? 'aria-current="true"' : ""}>${icon(info.icon, 17)}${esc(info.name)}</a>`,
    )
    .join("");
  return `<div class="row switcher"><div class="pick" role="group" aria-label="Product">${tabs}</div>
 <div class="flex muted overview-info">${icon("branch", 14)} ${href(repo + "/tree/master", "master")} <span class="sha">${data.sha.slice(0, 7)}</span><span class="divider"></span>${source("products/" + data.product + "/README.md", "Product guide")}</div></div>`;
}
function evidence() {
  const e = game.evidence;
  return `<section class="section card evidence"><div><div class="flex"><span class="tile">${icon("shield", 19)}</span><h2>${esc(e.title)}</h2></div>
 <p>${esc(e.note)}</p><div class="flex">${e.links.map(([label, path]) => source("products/" + data.product + "/" + path, label)).join("")}</div></div>
 <div class="stats">${e.metrics.map(([label, value]) => `<div><span class="sub">${esc(label)}</span><b>${esc(value)}</b></div>`).join("")}</div></section>`;
}
const source = (path, title) =>
  href(repo + (path.endsWith("/tests") ? "/tree/" : "/blob/") + data.sha + "/" + path, title);
function guide() {
  return `<section class="section card"><div class="row head"><h2>Inside the factory</h2>${link("story", "Project story")}</div><div class="parts">${parts.map(([k, c, h, desc, file, label, file2, label2]) => `<article><div class="flex"><span class="tile ${c}">${icon(k, 19)}</span><h3>${h}</h3></div><p>${desc}</p><div class="flex">${source(file, label)}${file2 ? source(file2, label2) : ""}</div></article>`).join("")}</div></section>`;
}
const names = {
  PASS: "Passed",
  FAIL: "Failed",
  INCONCLUSIVE: "Inconclusive",
  DETECTED: "Detected",
  COMPLETE: "Complete",
  RUNNING: "Running",
  WAITING: "Waiting",
  win: "Win",
  loss: "Loss",
  draw: "Draw",
  pending: "Pending",
};
const pill = (s) =>
  `<span class="pill ${esc(s)}">${icon(s === "FAIL" || s === "loss" ? "cross" : ["RUNNING", "WAITING", "INCONCLUSIVE", "pending"].includes(s) ? "clock" : "check", 13)}${names[s] || esc(s)}</span>`;
const date = (t) =>
  new Date(t * 1000).toLocaleString("en-GB", {
    timeZone: "Europe/Madrid",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
const clock = (t) => date(t).split(", ").at(-1);
const fmt = (x) => (typeof x === "number" ? x.toLocaleString("en-US") : "—");
const duration = (s) => (s == null ? "—" : s < 1 ? Math.round(s * 1000) + " ms" : s.toFixed(1) + " s");
const elapsed = (o) => (o.end && o.start != null ? duration(o.end - o.start) : "");
const href = (url, txt) =>
  `<a class="link" href="${url}" rel="noopener" target="_blank">${txt}${icon("up", 14)}</a>`;
const link = (url, txt) => `<a class="link" href="#${url}">${txt}${icon("arrow", 15)}</a>`;
const kv = (k, v) => `<div class="row"><span class="muted">${esc(k)}</span><span>${esc(v)}</span></div>`;
let data,
  historyRows = [],
  filter = "all",
  battleFilter = "all",
  busy = false,
  offline = false,
  detail = "",
  storyText = "",
  timer,
  toastTimer,
  viewSig = "";
function page() {
  return ["arena", "history", "story", "tickets"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "overview";
}
function ago(t) {
  const age = Math.max(0, Math.round(data.now - t));
  return age < 60
    ? "Just now"
    : age < 3600
      ? Math.floor(age / 60) + " min ago"
      : age < 86400
        ? Math.floor(age / 3600) + " hr ago"
        : date(t).split(",")[0];
}
function notify(msg) {
  $("#notice").textContent = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#notice").textContent = ""), 4500);
}
function head(title, sub, buttons = "") {
  return `<div class="title"><div><h1>${title}</h1><p>${sub}</p></div><div class="actions">${buttons}</div></div>`;
}
function runButton(key = "") {
  const running = data.running === data.product;
  return `<button id="run" data-ticket="${esc(key)}" class="btn" ${data.running || busy || offline || data.cooldown ? "disabled" : ""} title="Run five offline stages on the verified revision">${icon(running ? "refresh" : "play", 16)}${running ? "Running…" : data.running ? "Other game running" : busy ? "Starting…" : data.cooldown ? "Run again shortly" : "Run checks"}</button>`;
}
function pipeline() {
  const run = data.runs.find((r) => r.sha === data.sha),
    steps = run?.steps || stages.map(() => ({ state: "WAITING" })),
    active = steps.findIndex((s) => s.state === "RUNNING");
  return `<section class="card"><div class="row head"><div class="flex"><h2>Validation pipeline</h2>${run ? pill(run.state) : ""}</div><span class="flex muted">${icon("clock", 15)}${active >= 0 ? "Running " + stages[active][0] : run ? "Last run " + ago(run.time) + " &nbsp;·&nbsp; " + duration(run.end ? run.end - run.time : null) : "Ready to check master"}</span></div>
 <div class="flow">${stages.map(([label], i) => `<button type="button" class="stage ${i === active ? "running" : ""}" data-detail="step-${i}" title="Inspect ${label}" aria-haspopup="dialog">${i < 4 ? '<span class="wire"></span>' : ""}${stageArt(i)}<strong>${label}</strong><span class="flex">${pill(steps[i].state)}<span class="time">${elapsed(steps[i])}</span></span></button>`).join("")}</div>
 <div class="foot row"><a class="flex" href="${repo}/commit/${data.sha}" target="_blank" rel="noopener">${icon("branch", 14)}${esc(data.branch)} <span class="sha">${data.sha.slice(0, 7)}</span></a><button class="link" data-detail="run-latest" ${run ? "" : "disabled"}>Run details ${icon("right", 14)}</button></div></section>`;
}
function history() {
  const runs = data.runs.map((r) => ({
    ...r,
    label: "Validation pipeline",
    note: `${r.ticket ? r.ticket + " · " : ""}${r.steps.filter((s) => s.state === "PASS").length} of 5 stages passed · ${r.sha.slice(0, 7)}${r.end ? " · " + duration(r.end - r.time) : ""}`,
  }));
  const events = runs.flatMap((r) =>
    r.steps.flatMap((s, i) =>
      s.start
        ? [
            {
              id: r.id + "-" + i,
              step: i,
              run: r,
              label: stages[i][0],
              note: s.note || names[s.state],
              state: s.state,
              time: s.end || s.start,
            },
          ]
        : [],
    ),
  );
  return [...runs, ...events, ...data.history].sort((a, b) => b.time - a.time);
}
function item(r, full = false) {
  let [key, cls] = {
    Build: ["folder", "amber"],
    "Port parity": ["code", "blue"],
    "Batch comparison": ["code", "blue"],
    Strategy: ["layers", "purple"],
    "Strategy check": ["layers", "purple"],
    "Test suite": ["list", ""],
    "Private scenarios": ["shield", "purple"],
    Benchmark: ["speed", "amber"],
    "Validation pipeline": ["pipeline", ""],
  }[r.label] || ["test", "rose"];
  return `<button class="item" data-detail="${r.id}"><span class="tile ${cls}">${icon(key, 19)}</span><span><strong>${esc(r.label)}</strong><span class="sub">${esc(r.note)}</span></span>${pill(r.state)}<span class="time" title="${date(r.time)}">${full ? date(r.time) : ago(r.time)}</span><span class="chev">${icon("right", 15)}</span></button>`;
}
function activity(full = false) {
  const all = historyRows.filter(
    (r) =>
      filter === "all" ||
      (filter === "runs"
        ? r.steps
        : filter === "fail"
          ? r.state === "FAIL" || r.state === "INCONCLUSIVE"
          : filter === "reviews"
            ? r.label === "Private scenarios"
            : filter === "replays"
              ? r.label === "Online replay"
              : r.state === "DETECTED"),
  );
  const rows = full ? all : historyRows.filter((r) => !r.steps).slice(0, 5);
  return `<section class="card"><div class="row head"><h2>${full ? "Activity log" : "Recent activity"}</h2>${
    full
      ? `<select id="filter" aria-label="Filter run history">${Object.entries({
          all: "All activity",
          runs: "Pipeline runs",
          fail: "Needs review",
          reviews: "Private scenarios",
          replays: "Test replays",
          defects: "Detected defects",
        })
          .map(([v, n]) => `<option value="${v}" ${v === filter ? "selected" : ""}>${n}</option>`)
          .join("")}</select>`
      : link("history", "View all")
  }</div>${rows.map((r) => item(r, full)).join("") || '<p class="loading">No matching activity yet.</p>'}</section>`;
}
function arena(full = false) {
  const a = data.arena.snapshot;
  if (!a)
    return (
      '<section class="card loading">' +
      (data.arena.stale ? "Arena data unavailable. The factory checks still work." : "Reading CodinGame…") +
      "</section>"
    );
  const games = a.games,
    count = (k) => games.filter((g) => g.result === k).length,
    w = count("win"),
    l = count("loss"),
    d = count("draw"),
    p = count("pending"),
    done = w + l + d;
  const list = games.filter((g) => battleFilter === "all" || g.result === battleFilter);
  const seg = games.slice(0, 60).reverse();
  return `<section class="card"><div class="row head"><h2>${esc(game.name)} · Arena</h2>${full ? href("https://www.codingame.com/ide/puzzle/" + game.id, "Open IDE") : link("arena", "View arena")}</div>
 <div class="arenabody">
 <div class="rank ${a.league === "Silver" ? "silver" : ""}">${medal}<div><b>${esc(a.league)} league</b><div class="sub">${esc(a.language)} · #${a.submission_id}</div></div>
 <div class="right"><b>#${fmt(a.league_rank)}</b><div class="sub">of ${fmt(a.league_total)} in league</div></div></div>
 <div class="stats"><div><span class="sub">Win rate</span><b>${done ? ((w * 100) / done).toFixed(1).replace(".0", "") + "%" : "—"}</b></div><div><span class="sub">Battles played</span><b>${done}</b></div><div><span class="sub">Global rank</span><b>#${fmt(a.rank)}</b></div></div>
 <div class="row"><strong>${games.length > 60 ? "Latest 60 battles" : "Battle outcomes"}</strong><span class="sub">Newest →</span></div>
 <div class="strips">${seg.map((g) => `<button data-detail="game-${g.id}" class="segment ${g.result}" aria-label="Battle ${g.id} · ${names[g.result]}" title="${esc(g.opponent)} · ${names[g.result]}"></button>`).join("")}</div>
 <div class="legend">${["win", "loss", "draw", "pending"].map((k, i) => `<span><i class="swatch ${k}"></i>${[w, l, d, p][i]} ${["won", "lost", "drawn", "pending"][i]}</span>`).join("")}</div>
 <div class="caption row"><span>${offline || data.arena.stale ? "Cached results" : a.in_progress ? "Ranking in progress · " + a.percentage + "%" : "Ranking complete"} </span><span>As of ${data.arena.stale ? date(a.time) : clock(a.time)}</span></div>
 ${full ? `<div class="section">${kv("Rating", a.score)}${kv("League boss rating", a.boss)}${kv("Overall rank", fmt(a.rank) + " of " + fmt(a.total))}${kv("Last arena update", date(a.time))}</div><p class="caption">The strip shows up to 60 recent games in game ID order. Select a battle for its replay. Totals cover all battles marked as yours for this submission. ${a.excluded ? fmt(a.excluded) + " older entries without a player marker are excluded. " : ""} Win rate includes draws in completed battles. Rankings can change while games are pending.</p>` : ""}</div></section>
 ${full ? attributionSection() : ""}
 ${full ? `<section class="card section"><div class="row head"><h2>Ranked battles</h2><select id="battlefilter" aria-label="Filter battles">${["all", "win", "loss", "draw", "pending"].map((k) => `<option value="${k}" ${k === battleFilter ? "selected" : ""}>${names[k] || "All outcomes"}</option>`).join("")}</select></div>${list.map((g) => `<button data-detail="game-${g.id}" class="battle" style="width:100%">${pill(g.result)}<strong>${esc(g.opponent)}</strong><span class="time">${g.time ? date(Date.parse(g.time) / 1000) : "In queue"}</span><span class="flex sha">#${g.id} ${icon("right", 14)}</span></button>`).join("") || '<p class="loading">No matches for this filter.</p>'}</section>` : ""}`;
}
function attributionSection() {
  const attr = data.attribution;
  if (!attr || !Array.isArray(attr.releases) || !attr.releases.length) return "";
  const fmtDelta = (n, suffix = "", digits = 1) => {
    if (n == null || Number.isNaN(Number(n))) return "—";
    const num = Number(n);
    if (Math.abs(num) < 1e-9) return `0${suffix}`;
    const body = num.toFixed(digits).replace(/\.0+$/, "");
    return `${num > 0 ? "+" : ""}${esc(body)}${suffix}`;
  };
  const fmtPct = (v) => (v == null ? "—" : `${(v * 100).toFixed(1).replace(/\.0+$/, "")}%`);
  const rows = attr.releases
    .map((r) => {
      const d = r.delta_vs_previous;
      const dParts = [];
      if (d) {
        if (d.win_rate != null) dParts.push(`WR ${fmtDelta(d.win_rate * 100, " pp", 1)}`);
        if (d.score != null) dParts.push(`rating ${fmtDelta(d.score, "", 2)}`);
        if (d.metrics && d.metrics.early_death != null)
          dParts.push(`early death ${fmtDelta(d.metrics.early_death * 100, " pp", 1)}`);
      }
      const ed = r.metrics && r.metrics.early_death != null ? fmtPct(r.metrics.early_death) : "—";
      return `<div class="kv"><span class="sub">#${esc(r.submission_id)}${r.ticket_id ? " · " + esc(r.ticket_id) : ""}${r.league ? " · " + esc(r.league) : ""}</span><span><b>${esc(r.wins)}W–${esc(r.losses)}L${r.draws ? "–" + esc(r.draws) + "D" : ""}</b> · WR ${fmtPct(r.win_rate)} · early death ${ed}${r.score != null ? " · " + esc(r.score) : ""}${r.league_rank != null ? " (#" + fmt(r.league_rank) + ")" : ""}${dParts.length ? " · Δ " + dParts.join(", ") : ""}</span></div>`;
    })
    .join("");
  return `<section class="card section"><div class="row head"><h2>Release attribution</h2><span class="sub">${esc(attr.releases.length)} releases</span></div>${rows}<p class="caption">Per-release metrics aggregated from anonymized telemetry. Deltas compare against the latest prior release sharing the same rules fingerprint.</p></section>`;
}
let selected = "";
const statusLabel = {
  queued: "Queued",
  active: "In progress",
  review: "In review",
  blocked: "Blocked",
  done: "Done",
};
const actionLabel = {
  create: "New ticket",
  start: "Start work",
  review: "Request review",
  complete: "Mark done",
  block: "Block",
  revise: "Request changes",
  reopen: "Reopen",
  requeue: "Return to queue",
  note: "Add note",
};
const eventLabel = {
  create: "Ticket created",
  start: "Work started",
  review: "Review requested",
  complete: "Marked done",
  block: "Blocked",
  revise: "Changes requested",
  reopen: "Reopened",
  requeue: "Returned to queue",
  note: "Note added",
  check: "Offline checks",
};
const statusBadge = (t) =>
  `<span class="pill ${{ queued: "WAITING", active: "RUNNING", review: "RUNNING", blocked: "FAIL", done: "PASS" }[t.state]}">${statusLabel[t.state]}</span>`;
function ticketSummary() {
  const open = data.tickets.filter((t) => t.state !== "done");
  const first = open[0];
  const screen = game.evaluations?.[first?.id];
  const result = screen
    ? `<div class="flex screen-result"><strong>Paired tests</strong>${pill(screen.verdict)}<span>${gainSummary(screen)}</span></div>`
    : "";
  return `<section class="section card head row work-summary"><div class="flex"><span class="tile">${icon("list", 19)}</span><div><h2>${first ? esc(first.id) + " · " + esc(first.title) : "No open tickets"}</h2><span class="sub">${first ? statusLabel[first.state] + " · P" + first.priority + " · " : ""}${open.length} open</span>${result}</div></div>${link("tickets", "View tickets")}</section>`;
}
function ticketEvent(e) {
  const r = e.run && data.runs.find((r) => r.id === e.run && r.ticket === e.ticket && r.sha === e.sha);
  const output = !e.run
    ? ""
    : r
      ? `<button class="link result" data-detail="${esc(r.id)}">${pill(r.state)} ${esc(r.sha.slice(0, 7))} ${icon("right")}</button>`
      : `<span class="muted">Report unavailable · ${esc(e.sha.slice(0, 7))}</span>`;
  return `<li><div class="row"><strong>${eventLabel[e.action]}</strong><span class="sub">${date(e.time)} · ${esc(e.actor)}</span></div>${e.note ? `<p>${esc(e.note)}</p>` : ""}${output}</li>`;
}
function gainSummary(screen) {
  const format = (n) => (Number.isFinite(n) ? (n > 0 ? "+" : "") + n.toFixed(3) : "—");
  return `${esc(screen.complete ?? 0)} pairs · Mean gain ${format(screen.mean_gain)} · Required ${format(screen.policy?.min_gain)}`;
}
function comparison(id) {
  const evaluation = game.evaluations?.[id];
  if (!evaluation) return "";
  const { verdict, pairs = [], improved, unchanged, worsened, policy } = evaluation;
  const path = "products/" + data.product + "/experiments/" + id;
  const report = evaluation.has_review
    ? source(path + ".md", "Read review")
    : source(path + ".paired.json", "Test results");
  const candidate = policy?.candidate_sha256?.slice(0, 8);
  const record = (role) => {
    const count = (result) => pairs.filter((pair) => pair[role]?.result === result).length;
    const draws = count("draw");
    return `${count("won")}W–${count("lost")}L${draws ? "–" + draws + "D" : ""}`;
  };
  const release = game.release;
  const ranked =
    release?.ticket === id && release.sha256 && release.sha256 === policy?.candidate_sha256
      ? `Submitted as #${esc(release.submission)}. ${link("arena", "Current arena")}`
      : release?.sha256 && release.sha256 === policy?.baseline_sha256
        ? `Ranked baseline · ${esc(release.ticket)} #${esc(release.submission)}`
        : "";
  const score = (run, seat) => {
    if (!run?.scores) return "—";
    return href(
      "https://www.codingame.com/replay/" + Number(run.game_id),
      esc(run.scores[seat]) + "–" + esc(run.scores[1 - seat]),
    ) + (run.turns != null ? `<span class="sub">T${esc(run.turns)}</span>` : "");
  };
  return `<section class="section card comparison"><div class="row head"><div class="flex"><h2>Paired test games</h2>${pill(verdict)}</div>${report}</div>
  <div class="compare-summary"><strong>${gainSummary(evaluation)}</strong>
  ${evaluation.reasons?.length ? `<div>${esc(evaluation.reasons.join(" · "))}</div>` : ""}
  ${pairs.length ? `<div class="sub">${esc(improved)} improved · ${esc(unchanged)} unchanged · ${esc(worsened)} worse by match outcome</div>` : ""}</div>
  <table><thead><tr><th>Game or seed</th><th>Baseline <span>${record("baseline")}</span></th><th>Candidate <span>${record("candidate")}</span></th></tr></thead>
  <tbody>${pairs.map((p) => `<tr><td>${esc(p.mode === "match" ? p.options : p.game_id)}</td><td>${score(p.baseline, p.seat)}</td><td>${score(p.candidate, p.seat)}</td></tr>`).join("")}</tbody></table>
  <p class="sub">Our score comes first. T marks the final turn. Select a score to watch the replay.<br>
  ${candidate ? `Candidate <span class="sha">${esc(candidate)}</span> · ` : ""}${ranked || "Test results"}</p></section>`;
}
function ticketsView() {
  const t = data.tickets.find((t) => t.id === selected) || data.tickets[0];
  if (!t)
    return '<section class="card loading">No tickets for this product. Create one to start tracking work.</section>';
  selected = t.id;
  const list = data.tickets
    .map(
      (item) =>
        `<button class="work-item" data-pick="${esc(item.id)}" aria-pressed="${item.id === selected}"><span class="row"><b class="sha">${esc(item.id)} · P${item.priority}</b>${statusBadge(item)}</span><strong>${esc(item.title)}</strong></button>`,
    )
    .join("");
  return `<div class="work-grid"><aside class="card"><div class="row head"><h2>${esc(game.name)}</h2><span class="muted">${data.tickets.length} total</span></div>${list}</aside>
 <div class="work-body"><section class="card"><div class="row head"><div class="flex"><span class="sha">${esc(t.id)}</span>${statusBadge(t)}<span class="sub">P${t.priority} · ${esc(t.owner || "Unassigned")}</span></div>${runButton(t.id)}</div>
 <div class="brief"><h2>${esc(t.title)}</h2><h3>Evidence</h3><p>${esc(t.evidence)}</p>
 <div class="flex">${t.replays.map((id) => href("https://www.codingame.com/replay/" + id, "Replay " + id)).join("")}</div>
 <h3>Acceptance criteria</h3><p>${esc(t.criteria)}</p></div>
 <div class="flex work-actions">${[...t.actions, "note"].map((a, i) => `<button data-action="${a}" class="btn ${i ? "light" : ""}" ${offline ? "disabled" : ""}>${actionLabel[a]}</button>`).join("")}</div></section>
 ${comparison(t.id)}
 <section class="card section"><div class="row head"><h2>Execution history</h2><span class="sub">Newest first</span></div><ol class="timeline">${t.events.map(ticketEvent).join("")}</ol></section></div></div>`;
}
async function postTicket(payload) {
  const response = await fetch("/api/tickets" + query, {
    method: "POST",
    headers: { "X-Factory-Action": "ticket", "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw Error((await response.json()).error || "Unable to save. Refresh and retry.");
}
function editTicket(action) {
  const t = data.tickets.find((t) => t.id === selected);
  const create = action === "create";
  const dialog = $("#editor");
  dialog.innerHTML = `<form><span class="sub">${esc(game.name)}${create ? "" : " · " + esc(t.id)}</span><h2>${actionLabel[action]}</h2>${
    create
      ? `
 <label>Ticket ID<input required name="id" maxlength="24" placeholder="ABC-001" pattern="[A-Z][A-Z0-9]*-[0-9]+"></label>
 <label>Priority<select name="priority"><option value="1">P1 · High</option><option value="2" selected>P2 · Normal</option><option value="3">P3 · Low</option></select></label>
 <label>Title<input required name="title" maxlength="120"></label>
 <label>Evidence<textarea required name="evidence" maxlength="2000"></textarea></label>
 <label>Acceptance criteria<textarea required name="criteria" maxlength="2000"></textarea></label>`
      : `<p>${esc(t.title)}</p><label>${action === "start" ? "Note (optional)" : "Note"}<textarea name="note" rows="4" maxlength="2000" ${action === "start" ? "" : "required"}></textarea></label>`
  }
 <p class="sub">Saved in this workspace. Ticket updates never launch agents or submit code.</p>
 <div role="alert"></div><div class="flex"><button type="submit" class="btn">${create ? "Create ticket" : actionLabel[action]}</button><button type="button" class="btn light">Cancel</button></div></form>`;
  const form = dialog.querySelector("form");
  form.querySelector("[type=button]").onclick = () => dialog.close();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(form));
    const payload = create
      ? { action, item: { ...values, priority: Number(values.priority) } }
      : { action, id: t.id, version: t.version, note: values.note };
    const submit = form.querySelector("[type=submit]");
    submit.disabled = true;
    try {
      await postTicket(payload);
      selected = create ? values.id.trim() : t.id;
      dialog.close();
      notify("Ticket saved");
      await refresh();
    } catch (error) {
      form.querySelector("[role=alert]").textContent = error.message;
      submit.disabled = false;
    }
  };
  dialog.showModal();
}

function story() {
  const blocks = storyText.trim().split("\n## ").slice(1);
  return `<article class="card story">${blocks
    .map((b) => {
      const [h, ...body] = b.split("\n");
      return `<section><h2>${esc(h)}</h2>${body
        .join("\n")
        .trim()
        .split("\n\n")
        .map((p) => "<p>" + esc(p).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>") + "</p>")
        .join("")}</section>`;
    })
    .join("")}${href(repo + "/tree/" + data.branch, "Explore the factory on GitHub")}</article>`;
}
function render(force = false) {
  if (!data) return;
  configure();
  const tab = page(),
    a = data.arena;
  $("#sync").innerHTML =
    `<span class="flex"><i class="dot ${offline || a.stale ? "off" : ""}"></i>${offline ? "Connection lost · retrying" : a.stale ? "Arena offline · cached results" : "Live updates"} &nbsp;·&nbsp; ${clock(data.now)}</span>`;
  const sig = [
    tab,
    data.sha,
    data.running,
    data.tickets.map((t) => t.version),
    data.runs.length,
    data.runs[0]?.state,
    data.runs[0]?.steps.map((s) => s.state),
    data.history[0]?.id,
    data.history.length,
    a.snapshot?.time,
    a.stale,
    Math.floor(data.now / 60),
    !!data.cooldown,
    offline,
    busy,
  ].join("|");
  if (!force && sig === viewSig) return;
  viewSig = sig;
  historyRows = history();
  const focus = document.activeElement?.dataset.detail;
  document.querySelectorAll("nav a").forEach((x) => {
    x.classList.toggle("active", x.hash === "#" + tab);
    if (x.hash === "#" + tab) x.setAttribute("aria-current", "page");
    else x.removeAttribute("aria-current");
  });
  const cached = (tab === "arena" || tab === "overview") && a.stale;
  const live = `<span class="live"><i class="dot ${offline || cached ? "off" : ""}"></i>${offline ? "Offline" : cached ? "Cached" : "Live"}</span>`;
  let html = "";
  if (tab === "overview")
    html =
      head(
        "Factory overview",
        'Phase 4.1 <span class="mobilecut"> &nbsp; / &nbsp; C++17 bot &nbsp;·&nbsp; Python validation</span>',
        live + runButton(),
      ) +
      pipeline() +
      ticketSummary() +
      '<div class="split">' +
      activity() +
      arena() +
      "</div>" +
      evidence() +
      guide();
  if (tab === "tickets")
    html =
      head(
        "Ticket queue",
        "Work is started manually. Checks run offline on master.",
        live + `<button class="btn" data-action="create" ${offline ? "disabled" : ""}>+ New ticket</button>`,
      ) + ticketsView();
  if (tab === "history")
    html =
      head("Run history", esc(game.name) + " · Local runs and saved reports", runButton()) + activity(true);
  if (tab === "arena")
    html = head("Ranked arena", esc(game.name) + " · Read-only CodinGame results", live) + arena(true);
  if (tab === "story")
    html =
      head(
        "Project story",
        "From one bot to a shared factory for two games.",
        `<a class="btn light" href="/story.md" download="Bot-factory-story.md">${icon("download")}Download</a>`,
      ) + story();
  $("#main").innerHTML = (tab === "story" ? "" : switcher()) + html;
  if (focus && !$("#detail").open)
    document.querySelector('[data-detail="' + CSS.escape(focus) + '"]')?.focus({ preventScroll: true });
  if ($("#detail").open) show(detail);
}
function show(id) {
  detail = id;
  let html = "",
    row = historyRows.find((r) => r.id === id);
  if (id.startsWith("game-")) {
    const g = data.arena.snapshot?.games.find((g) => g.id === Number(id.slice(5)));
    if (!g) return $("#detail").close();
    html =
      pill(g.result) +
      `<h2>vs ${esc(g.opponent)}</h2>${kv("Game ID", g.id)}${kv("Submission", data.arena.snapshot.submission_id)}${kv("Finished", g.time ? date(Date.parse(g.time) / 1000) : "Awaiting result")}` +
      (g.time ? href("https://www.codingame.com/replay/" + g.id, "Watch replay") : "");
  } else if (id.startsWith("step-") || row?.step != null) {
    const n = row?.step ?? Number(id.slice(5)),
      [label, cmd, path, desc, rule] = stages[n],
      s = (row?.run || data.runs.find((r) => r.sha === data.sha))?.steps[n];
    html =
      stageArt(n) +
      `<h2>${label}</h2><p>${desc}</p><code>${cmd}</code>` +
      kv("Contract", rule) +
      kv("Result", s?.note || names[s?.state] || "No run") +
      kv("Duration", s ? elapsed(s) || "—" : "—") +
      (row?.run && row.run.sha !== data.sha
        ? href(repo + "/commit/" + row.run.sha, "Tested revision " + row.run.sha.slice(0, 7))
        : source(path, "View implementation"));
  } else if (id === "run-latest" || row?.steps) {
    const r = row || data.runs.find((r) => r.sha === data.sha);
    if (!r) {
      notify("Run checks to create the first report.");
      return;
    }
    html =
      pill(r.state) +
      "<h2>Validation pipeline</h2><p>Offline run · " +
      date(r.time) +
      " Madrid</p>" +
      (r.ticket ? kv("Ticket", r.ticket) : "") +
      r.steps.map((s, i) => kv(stages[i][0], s.note || names[s.state])).join("") +
      kv(
        "Elapsed",
        r.end ? duration(r.end - r.time) : r.state === "RUNNING" ? "In progress" : "Interrupted",
      ) +
      href(repo + "/commit/" + r.sha, "Revision " + r.sha.slice(0, 7));
  } else if (row) {
    html =
      pill(row.state) +
      "<h2>" +
      esc(row.label) +
      "</h2><p>" +
      esc(row.note) +
      "</p>" +
      kv("Recorded", date(row.time)) +
      Object.entries(row.details)
        .map(([k, v]) => kv(k, v))
        .join("") +
      kv("Report", row.id + ".json");
  }
  if (!html) return;
  $("#body").innerHTML = html;
  if (!$("#detail").open) $("#detail").showModal();
}
async function refresh() {
  clearTimeout(timer);
  if (document.hidden && data) return;
  try {
    const r = await fetch("/api/state" + query, { cache: "no-store" });
    if (r.status === 404 && query) {
      location.replace("/" + location.hash);
      return;
    }
    if (!r.ok) throw Error();
    const d = await r.json();
    if (data?.runs[0]?.state === "RUNNING" && d.runs[0]?.state !== "RUNNING")
      notify("Checks " + names[d.runs[0]?.state].toLowerCase());
    data = d;
    offline = false;
  } catch {
    offline = true;
    if (!data) $("#main").innerHTML = '<p class="loading">Factory unavailable. Retrying…</p>';
  }
  render();
  timer = setTimeout(
    refresh,
    document.hidden
      ? 30000
      : data?.runs[0]?.state === "RUNNING"
        ? 300
        : data?.arena.refreshing || data?.cooldown
          ? 1300
          : 6000,
  );
}
document.addEventListener("click", async (e) => {
  const target = e.target.closest("[data-detail]");
  if (target) show(target.dataset.detail);
  if (e.target.closest("#close") || e.target === $("#detail")) $("#detail").close();
  if (e.target.closest(".work-summary a")) selected = data.tickets.find((t) => t.state !== "done")?.id || "";
  const pick = e.target.closest("[data-pick]");
  if (pick) {
    selected = pick.dataset.pick;
    render(true);
  }
  const action = e.target.closest("[data-action]");
  if (action) editTicket(action.dataset.action);
  const run = e.target.closest("#run");
  if (run && !busy) {
    const t = data.tickets.find((t) => t.id === run.dataset.ticket);
    busy = true;
    render(true);
    try {
      if (t) await postTicket({ action: "check", id: t.id, version: t.version });
      else {
        const r = await fetch("/api/check" + query, {
          method: "POST",
          headers: { "X-Factory-Action": "offline-check" },
        });
        if (!r.ok) throw Error();
      }
      notify("Running offline checks · no arena submission");
    } catch {
      notify("Unable to start checks. Refresh the page and try again.");
    }
    busy = false;
    await refresh();
  }
});
document.addEventListener("change", (e) => {
  if (e.target.closest("#editor")) return;
  if (e.target.id === "filter") filter = e.target.value;
  if (e.target.id === "battlefilter") battleFilter = e.target.value;
  render(true);
});
window.addEventListener("hashchange", () => {
  $("#detail").close();
  $("#editor").close();
  render(true);
  window.scrollTo(0, 0);
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
  else clearTimeout(timer);
});
fetch("/story.md")
  .then((r) => r.text())
  .then((s) => {
    storyText = s;
    if (page() === "story") render(true);
  });
refresh();
