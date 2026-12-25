"use strict";

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const main = $("#main");
const icons = {
  moon: "M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5",
  next: "M4 12h16m-7-7 7 7-7 7",
  prev: "M20 12H4m7-7-7 7 7 7",
  warning: "M12 3 2 20h20L12 3zm0 6v4m0 3v.2",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  apply: "M4 12 12 4l8 8-8 8zM4 17l8 6 8-6",
  pointer: "m5 4 15 6-7 3-3 7z",
  map: "M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16",
  check: "m5 12 5 5 9-10",
  play: "M6 4v16l13-8Z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0zm-2 5 6 6",
  reset: "M4 10a8 8 0 1 1 1 7M4 4v6h6"
};
const icon = name => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[name]}"/></svg>`;
const pad = n => String(n).padStart(2, "0");
const refs = value => value.split("\n").map(line => `<code>${line}</code>`).join("");
const group = (id, labels, label) => `<div class="choices" id="${id}" role="group" aria-label="${label}">${labels.map((text, i) =>
  `<button aria-pressed="${i === 0}">${text}</button>`).join("")}</div>`;

function select(id, update) {
  const buttons = $$("#" + id + " button");
  buttons.forEach((button, i) => button.onclick = () => {
    buttons.forEach(b => b.setAttribute("aria-pressed", b === button));
    update(i);
  });
  update(0);
}

const chapters = [
  ["architecture", "Architecture", "Architecture blueprint", "Follow a bot change from a ticket to a verified release and the battles that inform the next ticket.", architecture],
  ["pipeline", "Pipeline", "Pipeline simulator", "Step through one supervised job, then publish and observe the release. Inject a fault to test the guards.", pipeline],
  ["cases", "Case studies", "Case studies", "Follow a real decision from the first clue to the evidence that changed it.", cases],
  ["roles", "Roles & maturity", "Roles & maturity", "Separate authorship, verification and authority. See which parts of the workflow operate today.", maturity],
  ["translate", "Build your own", "Build your own factory", "Choose a project to translate the same ten practices into a concrete adoption plan.", translate],
  ["glossary", "Glossary", "Concept deck", "Look up a term, a failure mode or the code that implements it.", glossary]
];

$("nav").innerHTML = chapters.map(([key, name]) => `<a href="#${key}">${name}</a>`).join("");

$(".skip").onclick = event => {
  event.preventDefault();
  main.focus();
};

function showChapter(event) {
  const chapter = chapters.find(([key]) => location.hash === "#" + key) || chapters[0];
  const [key, , title, intro, render] = chapter;
  document.title = title + " · Factory Atlas";
  $$("nav a").forEach(a => a.hash === "#" + key ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  main.innerHTML = `<div class="intro"><div><div class="eyebrow">Chapter ${pad(chapters.indexOf(chapter)+1)} / 06</div>
    <h1>${title}</h1><p>${intro}</p></div>
    ${key === "architecture" ? `<a class="primary" href="#pipeline">Run simulator ${icon("next")}</a>` : ""}
    </div><div id="view"></div>`;
  render($("#view"));
  if (event) main.focus({preventScroll:true});
  window.scrollTo(0, 0);
}

compactMap.addEventListener("change", () => {
  if ($(".map")) architecture($("#view"), Number($('[data-node][aria-pressed="true"]').dataset.node));
});

function architecture(view, initial = 0) {
  view.innerHTML = `<div class="layout">
    <section class="panel map"><div class="panelTop"><h2>${icon("map")} System map</h2><span class="hint">${icon("pointer")} Select a node</span></div>
    <div class="grid">${planes.map(planeMap).join("")}</div></section>
    <aside tabindex="-1" class="panel inspector" aria-label="Node inspector">
      <div class="panelTop"><h2>Node inspector</h2><span class="counter"></span></div>
      <div id="detail" aria-live="polite"></div>
      <div class="pager"><button id="prev">${icon("prev")} Previous</button><button id="next">Next ${icon("next")}</button></div>
    </aside></div>`;
  const nodes = $$("[data-node]");
  let current = 0;
  function inspect(i, scroll = false) {
    current = (i + nodes.length) % nodes.length;
    const plane = Math.floor(current / 3);
    const [, label, items] = planes[plane];
    const [name, , purpose, risk, source, port] = items[current % 3];
    nodes.forEach((node, n) => node.setAttribute("aria-pressed", n === current));
    $(".counter").textContent = pad(current + 1) + " / " + nodes.length;
    $("#detail").innerHTML = `<div class="plane${plane+1}"><span class="tag">Plane 0${plane+1} · ${label}</span></div>
      <h2>${name}</h2><p>${purpose}</p>
      <h3>${icon("warning")} What can go wrong</h3><p>${risk}</p>
      <h3>${icon("code")} In the repository</h3>${refs(source)}
      <h3>${icon("apply")} In your project</h3><p>${port}</p>`;
    if (scroll && matchMedia("(max-width: 860px)").matches) {
      $(".inspector").focus({preventScroll:true});
      $(".inspector").scrollIntoView({block: "start"});
    }
  }
  nodes.forEach((node, i) => {
    node.onclick = () => inspect(i, true);
    node.onkeydown = e => {
      if (["Enter", " "].includes(e.key)) { e.preventDefault(); inspect(i, true); }
      const offset = {ArrowLeft:-1, ArrowRight:1, ArrowUp:-3, ArrowDown:3}[e.key];
      if (offset) {
        e.preventDefault();
        const n = (i + nodes.length + offset) % nodes.length;
        nodes[n].focus();
        inspect(n);
      }
    };
  });
  $("#prev").onclick = () => inspect(current-1);
  $("#next").onclick = () => inspect(current+1);
  inspect(initial);
}

function centerStage() {
  const route = $(".route ol");
  if (!route) return;
  const current = $(".route .current");
  route.scrollLeft = current.offsetLeft - (route.clientWidth - current.offsetWidth) / 2;
}

window.addEventListener("resize", centerStage);

function pipeline(view) {
  view.innerHTML = `<div class="lab">
    <section class="panel route"><h2>Job lifecycle</h2><ol>${stages.map(([label], i) =>
      `<li><span>${pad(i+1)}</span>${label}</li>`).join("")}</ol></section>
    <div><section class="panel padded"><div id="trace" aria-live="polite"></div>
      <div class="controls"><button id="step" class="primary">Step forward ${icon("next")}</button>
      <button id="run">${icon("play")} Run to end</button><button id="reset">${icon("reset")} Reset</button></div></section>
    <section class="panel padded inject"><h2>Failure injections</h2><p>Choose up to one fault per stage. Changing the selection restarts the simulation.</p>
    <div class="faults">${failures.map(([,name]) => `<label><input type="checkbox">${name}</label>`).join("")}</div>
    <p class="hint">Offline simulation only. No jobs, requests or submissions.</p></section></div></div>`;
  let step = 0;
  const inputs = $$(".faults input");
  const selected = () => failures.filter((_, i) => inputs[i].checked);
  function paint() {
    const active = selected();
    const fault = active.find(([index]) => index === step);
    const done = step === stages.length-1;
    const blocked = fault && !fault[6];
    const [label, text, source] = stages[step];
    const status = done ? "Complete" : blocked ? "Stopped" : fault ? "Recovered" : "In progress";
    $$(".route li").forEach((li, i) => {
      const trap = active.find(([index]) => index === i);
      li.className = i === step ? "current" : i < step ? "passed" : "";
      if (trap) li.classList.add(i < step || (i === step && trap[6]) ? "recovered" : "armed");
      if (i === step) li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
      li.firstElementChild.innerHTML = trap ? icon("warning") : i < step || done ? icon("check") : pad(i+1);
    });
    centerStage();
    $("#run").innerHTML = icon("play") + (active.some(([i]) => i > step) ? " Run to failure" : " Run to end");
    $("#trace").innerHTML = `<span class="status ${blocked ? "bad" : done || fault ? "good" : ""}">${status} · ${pad(step+1)} / ${stages.length}</span>
      <h2>${label}</h2>${fault ? `<h3>${fault[2]}</h3><p>${fault[3]}</p><p><strong>Recovery</strong> · ${fault[4]}</p>` : `<p>${text}</p>`}
      ${refs(fault ? fault[5] : source)}`;
    $("#step").disabled = $("#run").disabled = Boolean(blocked || done);
    $("#reset").disabled = !step && !active.length;
  }
  inputs.forEach((input, i) => input.onchange = () => {
    // At most one scenario can explain a stop at a particular stage.
    inputs.forEach((other, j) => {
      if (i !== j && failures[i][0] === failures[j][0]) other.checked = false;
    });
    step = 0;
    paint();
  });
  $("#step").onclick = () => { step++; paint(); };
  $("#run").onclick = () => {
    const hit = selected().find(([index]) => index > step);
    step = hit ? hit[0] : stages.length-1;
    paint();
  };
  $("#reset").onclick = () => { inputs.forEach(input => input.checked = false); step = 0; paint(); };
  paint();
}

function cases(view) {
  view.innerHTML = group("study", studies.map(s=>s[0]), "Case study") + '<section class="panel padded" id="case"></section>';
  select("study", index => {
    const [, title, source, steps] = studies[index];
    $("#case").innerHTML = `<h2 class="caseTitle">${title}</h2>
      ${group("timeline", steps.map(([name], i) => `<span>${pad(i+1)}</span>${name}`), "Timeline")}
      <div id="story" aria-live="polite"></div><div class="controls">
      <button id="prev">${icon("prev")} Back</button><button class="primary" id="next">Next event ${icon("next")}</button></div>
      <details><summary>Repository evidence</summary>${refs(source)}</details>`;
    const events = $$("#timeline button");
    select("timeline", i => {
      const [, headline, text, metric, caption] = steps[i];
      $("#story").innerHTML = `<div><h2>${headline}</h2><p>${text}</p></div>
        <div class="metric"><strong>${metric}</strong>${caption}</div>`;
      $("#prev").disabled = !i;
      $("#next").disabled = i === steps.length-1;
      $("#prev").onclick = () => events[i-1].click();
      $("#next").onclick = () => events[i+1].click();
    });
  });
}

function maturity(view) {
  const states = ["Complete", "Partial", "Planned"];
  view.innerHTML = `<section class="panel padded"><h2>Who can do what?</h2>
    <p>These are recommended access boundaries. Only the release operator needs submission credentials. The runner checks self-reported actor labels. It cannot authenticate people or isolate a shared checkout. Agent assignment is manual.</p>
    ${group("roles", roles.map(r=>r[0]), "Role")}<div id="access" aria-live="polite"></div>
    ${refs("factory/IMPLEMENTATION_PLAN.md · Assign roles and bind evidence to artifacts\nfactory/job.py · JobStore._implementers")}</section>
    <section class="panel padded matrix"><h2>Coverage by phase</h2><p>The first digit gives the phase, from 0 to 6. Complete means demonstrated within scope. Partial covers work with gaps. Planned items have no working implementation.</p>
    ${group("filter", ["All " + outcomes.length, ...states.map(s => s+" "+outcomes.filter(row=>row[2]===s).length)], "Filter by maturity")}
    <div id="outcomes"></div>${refs("factory/IMPLEMENTATION_PLAN.md · Coverage matrix")}</section>`;
  select("roles", i => {
    $("#access").innerHTML = roles[i].slice(1).map((text,j) => `<div><h3>${["Receives", "Responsible for", "Boundary"][j]}</h3><p>${text}</p></div>`).join("");
  });
  select("filter", i => {
    $("#outcomes").innerHTML = outcomes.filter(row=>!i || row[2]===states[i-1]).map(([id,title,status]) =>
      `<div class="row"><b>${id}</b><span>${title}</span><span class="status ${status}">${status}</span></div>`).join("");
  });
}

function translate(view) {
  view.innerHTML = group("domain", domains, "Project type") + `
    <section class="panel padded"><h2 id="domainTitle"></h2><p id="context"></p><div id="translations"></div></section>
    <h2 class="subhead">Adoption roadmap</h2><div class="cards">${ladder.map(([when, title, action]) =>
      `<article class="panel padded"><span class="eyebrow">${when}</span><h3>${title}</h3><p>${action}</p></article>`).join("")}</div>`;
  select("domain", i => {
    $("#domainTitle").textContent = domains[i];
    $("#context").textContent = i ? "Suggested equivalents for this domain. These integrations are design examples." : "Practices in the two bot products. See the architecture map for implementation details.";
    $("#translations").innerHTML = translations.map(row => `<div class="row"><strong>${row[0]}</strong><span>${row[i+1]}</span></div>`).join("");
  });
}

function glossary(view) {
  view.innerHTML = `<label class="search">${icon("search")}<input type="search" aria-label="Search concepts" placeholder="Search concepts or files…"></label>
    <p id="total" role="status"></p><div class="cards"></div>`;
  const search = $(".search input");
  search.oninput = () => {
    const query = search.value.toLowerCase().replace(/\s/g,"");
    const results = terms.filter(row => row.join(" ").toLowerCase().replace(/\s/g,"").includes(query));
    $("#total").textContent = results.length ? results.length + " of " + terms.length + " concepts" : "No matches. Try “review” or “rules”.";
    $(".cards").innerHTML = results.map(([name,text,source]) =>
      `<article class="panel padded"><h2>${name}</h2><p>${text}</p>${refs(source)}</article>`).join("");
  };
  search.oninput();
}

function setTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("#theme").innerHTML = icon(dark ? "sun" : "moon");
  $("#theme").setAttribute("aria-pressed", dark);
}
setTheme(matchMedia("(prefers-color-scheme: dark)").matches);
$("#theme").onclick = () => setTheme(document.documentElement.dataset.theme !== "dark");
window.addEventListener("hashchange", showChapter);
showChapter();
