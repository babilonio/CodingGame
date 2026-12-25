// Orthographic drawings in a common 100 × 80 coordinate system.
// The diagram uses one SVG per plane so labels can reflow on small screens.
const drawings = {
  cube: `
    <path class="light" d="M22 24 50 10l28 14-28 15z"/>
    <path class="mid" d="M22 24v30l28 15V39z"/>
    <path class="solid" d="M78 24v30L50 69V39z"/>
    <path class="paper" d="m31 35 10 5v12l-10-5zM29 56v5l-11 6M71 58v5l10 5"/>
    <path d="m55 44 17-9m-17 14 17-9m-17 14 10-5M33 24l17-8 16 8-16 8z"/>
    <path class="solid" d="m41 24 9-4 9 4-9 4z"/>
    <path d="M17 33 8 38v10m75-15 9 5v10"/><circle cx="8" cy="50" r="2"/><circle cx="92" cy="50" r="2"/>`,
  file: `
    <path class="mid" d="m19 56 41-21 22 12v5L41 73 19 61z"/>
    <path class="paper" d="m19 56 41-21 22 12-41 21z"/>
    <path class="solid" d="M32 18 55 6l14 7v38L38 67l-6-3z"/>
    <path class="paper" d="M38 21 55 12l14 7v32L38 67z"/>
    <path class="light" d="M55 12v14l14-7z"/>
    <path d="m44 32 6-3m-6 10 18-9M44 46l18-9M44 53l10-5"/>
    <path class="solid" d="M58 50a10 10 0 1 0 20 0 10 10 0 1 0-20 0"/>
    <path class="white" d="m63 50 3 3 6-7"/>`,
  dice: `
    <path class="light" d="M19 24q0-3 4-5L46 8q4-2 8 0l23 11q4 2 4 5L50 40z"/>
    <path class="mid" d="M19 24v29q0 3 4 5l23 11 4 1V40z"/>
    <path class="solid" d="M81 24v29q0 3-4 5L54 69l-4 1V40z"/>
    <g class="ink"><ellipse cx="39" cy="23" rx="4" ry="2"/><ellipse cx="61" cy="23" rx="4" ry="2"/>
    <ellipse cx="29" cy="38" rx="2.3" ry="3.3"/><ellipse cx="40" cy="55" rx="2.3" ry="3.3"/>
    <ellipse cx="35" cy="46.5" rx="2.3" ry="3.3"/></g>
    <g class="dots"><circle cx="59" cy="45" r="3"/><circle cx="72" cy="38" r="3"/><circle cx="59" cy="57" r="3"/><circle cx="72" cy="50" r="3"/></g>`,
  terminal: `
    <path class="mid" d="m15 50 48-24 23 12v12L38 74 15 62z"/>
    <path class="light" d="m15 50 48-24 23 12-48 24z"/>
    <path d="M38 62v12m7-9 13-6m6-3 3-1"/>
    <path class="solid" d="M24 19 34 14l43 21v24l-10 5-43-21z"/>
    <path class="paper" d="M24 19 67 40v24L24 43z"/>
    <path class="ink" d="m28 25 35 17v16L28 41z"/>
    <path class="white" d="m34 32 5 6-5 2m10 3 9 4"/>
    <path class="light" d="m24 19 10-5 43 21-10 5z"/>`,
  shield: `
    <path class="light" d="m18 58 31-15 34 16-32 16z"/>
    <path class="solid" d="m29 15 11-5 15 1 21-6 2 29Q76 52 50 68L29 37z"/>
    <path class="mid" d="M21 19q18 2 23-5 6 3 22-4l1 28q-2 16-18 30Q22 60 21 19Z"/>
    <path class="paper" d="M28 25q12 0 17-5 5 2 15-2v20q-1 10-13 22Q30 53 28 25Z"/>
    <path class="solid" d="m34 39 5-4 6 5 9-15 4 4-12 21z"/>`,
  pair: `
    <path class="paper" d="M7 49 49 28l44 22v6L51 77 7 55z"/>
    <path class="light" d="M7 49 49 28l44 22-42 21z"/>
    <path class="mid" d="M14 30 29 22l16 8v17l-15 8-16-8z"/>
    <path class="paper" d="m14 30 15-8 16 8-15 8z"/>
    <path d="M30 38v17m-11-14 5 3"/>
    <path class="solid" d="m48 22 16-8 16 8v29l-16 8-16-8z"/>
    <path class="mid" d="m48 22 16-8 16 8-16 8z"/>
    <path d="M64 30v29M31 17V8h13l-4-4m4 4-4 4"/>
    <path class="white" d="m53 36 6 3m-6 2 6 3"/>`,
  stack: `
    ${[20,10,0].map(y => `<g transform="translate(0 ${y})">
    <path class="mid" d="M15 27 50 10l35 17v8L50 52 15 35z"/>
    <path class="solid" d="M50 44 85 27v8L50 52z"/>
    <path class="paper" d="M15 27 50 10l35 17-35 17z"/>
    <path d="m22 34 8 4"/></g>`).join("")}
    <path class="light" d="m30 27 20-10 20 10-20 10z"/><path d="m42 26 6 4 10-8"/>`,
  package: `
    <path class="mid" d="M20 24 51 9l30 15v31L50 71 20 55z"/>
    <path class="solid" d="M50 40 81 24v31L50 71z"/>
    <path class="light" d="M20 24 51 9l30 15-31 16z"/>
    <path class="paper" d="M31 30 62 14l9 5-31 16v13l-9-5z"/>
    <path d="m56 56 10-5m-10 10 7-4"/>
    <circle class="paper" cx="73" cy="26" r="13"/>
    <path d="m67 26 4 4 8-9"/>`,
  upload: `
    <path class="solid" d="M14 44 48 27l37 18v12L51 74 14 56z"/>
    <path class="paper" d="M14 44 48 27l37 18-34 17z"/>
    <path class="light" d="m25 44 22-11 27 12-23 11z"/>
    <path class="mid" d="M14 44 51 62v12L14 56z"/>
    <path d="m21 53 6 3m5 2 3 2"/>
    <path class="solid" d="M31 27 46 7l7-3 16 20-7 4-6-1v16l-8 4-8-4V28z"/>
    <path class="light" d="M31 27 46 7l16 21-14-2v21l-8-4V28z"/>`,
  database: `
    ${[32,16,0].map(y=>`<g transform="translate(0 ${y})">
    <path class="mid" d="M23 18v13a27 10 0 0 0 54 0V18Z"/>
    <ellipse class="light" cx="50" cy="18" rx="27" ry="10"/>
    <path class="solid" d="M60 28q14-2 17-10v13q-2 6-17 9z"/>
    <path d="m30 31 6 2m5 1h2"/></g>`).join("")}
    <ellipse class="paper" cx="50" cy="18" rx="16" ry="5"/>`,
  pulse: `
    <path class="mid" d="m24 62 26-13 24 12v4L48 78 24 66z"/>
    <path class="paper" d="m24 62 26-13 24 12-26 13z"/>
    <path class="solid" d="M42 44v20l8 4 9-5V44z"/>
    <path class="mid" d="M18 28 72 3l9 5v38L27 72l-9-5z"/>
    <path class="paper" d="M27 33 81 8v38L27 72z"/>
    <path class="ink" d="M31 36 77 15v25L31 62z"/>
    <path class="trace" d="m34 50 9-4 6-10 6 12 6-21 5 9 7-3"/>`,
  bars: `
    <path class="light" d="M13 57 64 32l24 12-51 26z"/>
    ${[0,1,2].map(i=>`<g transform="translate(${i*18} ${-i*9})">
    <path class="solid" d="M20 ${42-i*8}V57l12 6 13-6V${42-i*8}Z"/>
    <path class="mid" d="M20 ${42-i*8}V57l12 6V${48-i*8}Z"/>
    <path class="paper" d="M20 ${42-i*8}l12-6 13 6-13 6z"/></g>`).join("")}
    <path d="m14 39 16-18 9 1L56 5m-10 1 10-1v10"/>`
};

const compactMap = matchMedia("(max-width:540px)");

function nodeLabel(name) {
  const split = compactMap.matches && name.length > 12;
  const lines = split ? [name.slice(0, name.lastIndexOf(" ")), name.slice(name.lastIndexOf(" ")+1)] : [name];
  const y = compactMap.matches ? (split ? 114 : 126) : 92;
  return lines.map((line, i) => `<text x="0" y="${y + 24*i}" text-anchor="middle">${line}</text>`).join("");
}

function planeMap([title, , nodes], row) {
  const number = row + 1;
  const height = compactMap.matches ? 150 : 106;
  return `<div class="plane plane${number}">
    <h3><span>0${number}</span>${title}</h3>
    <svg viewBox="0 0 600 ${height}" role="group" aria-label="${title}">
      <path class="wire" d="M148 46H252M348 46H452"/>
      <path class="arrow" d="m246 42 6 4-6 4m200-8 6 4-6 4"/>
      ${nodes.map(([name, key], col) => `<g role="button" aria-label="${name}" tabindex="0"
          data-node="${3*row+col}" transform="translate(${col*200+100} 0)">
        <rect class="hit" x="-83" y="2" width="166" height="${height-5}" rx="11"/>
        <ellipse class="shadow" cx="0" cy="${compactMap.matches ? 80 : 66}" rx="39" ry="7"/>
        <g class="art" transform="${compactMap.matches ? "translate(-60 1) scale(1.2)" : "translate(-48 2) scale(.96)"}">${drawings[key]}</g>
        ${nodeLabel(name)}
      </g>`).join("")}
    </svg>
  </div>`;
}
