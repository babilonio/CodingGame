const art = [
  `<path fill="url(#side)" d="M24 43L63 65v44L24 87Z"/><path fill="url(#main)" d="M63 65l41-22v44l-41 22Z"/>
<path fill="url(#top)" d="M24 43l40-22 40 22-41 22Z"/>
<path fill="white" opacity=".8" d="M38 35l40 22v16l10-6V52L49 29Z"/>
<path fill="white" d="M30 65l24 13v17L30 82Z"/>
<path stroke-width="2.5" d="M38 73l-3 3 3 5m8-3 3 6-3 2m-5-3 2-7"/>
<path d="M89 87l9-5m-9 1 9-5m-9 1 9-5"/>`,
  `<g transform="translate(24 -13)"><path fill="url(#side)" d="M19 54l5-3 49 17 2 44-6 4-50-19Z"/><path fill="url(#main)" d="M19 54l50 18v44L19 98Z"/><path fill="url(#top)" d="M20 53l28-16 51 18-30 17Z"/><path fill="url(#side)" d="M69 72l30-17v43l-30 18Z"/></g>
<g fill="url(#main)"><path d="M14 44l9-5 49 21v49l-9 5-49-22Z"/><path fill="url(#top)" d="M14 44l49 21v49L14 93Z"/><path fill="url(#side)" d="M63 65l9-5v49l-9 5Z"/></g>
<path d="M14 56l49 21M20 52l1 .5m5 2 1 .5" stroke-width="2.6"/>
<path stroke-width="3.8" d="M26 70l24 10-6-9M51 94L27 84l6 9"/><path d="M102 42L77 32m7-4-7 4 7 9" fill="none" stroke-width="3"/>`,
  `<path fill="url(#side)" d="M15 67v13l48 27 50-27V67Z"/><path fill="url(#main)" d="M15 67l48-27 50 27-50 27Z"/>
<path fill="url(#side)" d="M15 51v11l48 27 50-27V51Z"/><path fill="url(#top)" d="M15 51l48-27 50 27-50 27Z"/>
<path d="M38 51l14 7 11-6-7-4 14-8 15 8" stroke-width="3.5"/>
<g fill="white"><ellipse cx="38" cy="51" rx="6" ry="3.8"/><ellipse cx="63" cy="52" rx="5" ry="3"/><ellipse cx="85" cy="48" rx="6" ry="3.8"/></g>
<path d="M85 48V18l16 7-16 6" fill="url(#main)"/><path d="M25 67v3m6 0v3m-6 10v3m6 0v3" stroke-width="3" stroke="white"/>`,
  `<path fill="url(#side)" d="M32 37l52-19 10 5 1 72-54 18-9-5Z"/>
<path fill="url(#main)" d="M41 42l53-19 1 72-54 18Z"/>
<path fill="white" d="M47 46l41-14v57l-41 15Z"/>
<path fill="url(#top)" d="M54 33v10l26-9V23l-8 3q0-9-6-7-5 2-5 11Z"/>
<g stroke-width="3.5" fill="none"><path d="M53 59l3 2 6-10m4 3 14-5M53 74l3 2 6-10m4 3 14-5M53 89l3 2 6-10m4 3 14-5"/></g>
<circle fill="url(#main)" cx="92" cy="85" r="19"/><path stroke="white" d="M83 85l6 6 12-13" stroke-width="5"/>`,
  `<path fill="url(#side)" d="M22 30l9-5 21 3 19-9 10 6 19 14-4 41-24 32-10 3Q22 90 22 30Z"/>
<path fill="url(#main)" d="M31 25Q56 38 81 25q9 12 27 14-1 48-36 73Q32 92 31 25Z"/>
<path fill="url(#top)" d="M40 38q22 8 39-2 8 8 20 9-3 35-27 56Q44 82 40 38Z"/>
<g transform="translate(70 65) rotate(-12)" stroke-width="3"><path d="M-10-6l-7-5m7 13h-9m9 7-7 5m27-20 7-5m-7 13h9M10 9l7 5M-4-11l-4-7m12 7 4-7"/><rect x="-10" y="-11" width="20" height="27" rx="10" fill="white"/><path d="M-10-2h20M0-2v18"/></g>`,
];
const hues = [
  ["#ffe9b9", "#ffb54a", "#f7a43c", "#c97518", "#935116"],
  ["#d7edff", "#76b9ff", "#689eec", "#3776d7", "#25549e"],
  ["#eee5ff", "#b599ff", "#aa83fa", "#7556da", "#5937ad"],
  ["#c5f8ee", "#46d7bb", "#23b998", "#0b947e", "#096c60"],
  ["#ffdcd2", "#ff9782", "#ff8566", "#e35d48", "#b54134"],
];
function stageArt(n) {
  const [t, m, s, d, line] = hues[n],
    uid = "n" + n;
  const grad = (name, x, y) =>
    `<linearGradient id="${uid + name}" x1="0" x2=".8" y1="0" y2="1"><stop stop-color="${x}"/><stop offset="1" stop-color="${y}"/></linearGradient>`;
  return `<svg viewBox="0 0 128 128" class="object" aria-hidden="true"><defs>${grad("top", "#fff", t) + grad("main", t, m) + grad("side", s, d)}</defs>
 <path d="M12 93L65 67 117 94 65 121Z" fill="${t}" opacity=".72"/>
 <g stroke="${line}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" fill="none">${art[n].replaceAll("url(#", "url(#" + uid)}</g></svg>`;
}
const medal = `<svg viewBox="0 0 76 76" width="62" height="62" aria-hidden="true"><defs><linearGradient id="metal" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#ffe4a8"/><stop offset=".5" stop-color="#edab6f"/><stop offset="1" stop-color="#994522"/></linearGradient></defs>
<path fill="#d08c53" d="M35 69Q6 63 8 28 3 32 6 40l-5-3q1 10 8 12l-7-1q4 8 12 9l-6 1q6 7 14 6l-1 2zM41 69q29-6 27-41 5 4 2 12l5-3q-1 10-8 12l7-1q-4 8-12 9l6 1q-6 7-14 6l1 2z"/>
<path d="M38 5Q52 14 65 13L62 40Q58 55 38 65 18 55 14 40L11 13Q24 14 38 5Z" fill="url(#metal)" stroke="#914c2a" stroke-width="2"/>
<path d="M38 13Q50 20 58 19L55 39Q51 50 38 56 25 50 21 39L18 19Q28 20 38 13Z" stroke="#ffdfa1" fill="#9b4e29" stroke-width="2"/>
<path fill="#ffdb93" d="M25 27l8 5 5-10 5 10 8-5-3 13H28Zm3 15h20v3H28Z"/></svg>`;
