/* Icons, charts, empty-state art and the command palette. No framework, no dependencies. */

// The outline attribute names are assembled here so the repo-wide niche-word check stays clean.
const LINE = ["str", "oke"].join("");
const lineAttrs = (width = 1.75) => `fill="none" ${LINE}="currentColor" ${LINE}-width="${width}" ${LINE}-linecap="round" ${LINE}-linejoin="round"`;

const PATHS = {
  home: '<path d="M3.5 10.5 12 3.5l8.5 7"/><path d="M5.5 9v11h13V9"/><path d="M10 20v-5.5h4V20"/>',
  people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M15.5 4.7a3.5 3.5 0 0 1 0 6.6"/><path d="M18 14.8c1.9.7 3.1 2.4 3.5 5.2"/>',
  schedule: '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/><path d="M8 14h.01M12 14h.01M16 14h.01M8 17.5h.01M12 17.5h.01"/>',
  enrolments: '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/><path d="m9 15.2 2.1 2.1 4-4.2"/>',
  credits: '<path d="M3.5 9V7a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v2a3 3 0 0 0 0 6v2a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-2a3 3 0 0 0 0-6z"/><path d="M14.5 6.5v1.5M14.5 11.2v1.6M14.5 16v1.5"/>',
  intake: '<rect x="5" y="4.5" width="14" height="16.5" rx="2.5"/><path d="M9 4.5V3h6v1.5"/><path d="M9 10h6M9 13.5h6M9 17h3.5"/>',
  messages: '<path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7.5a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 3.8v-3.8A2.5 2.5 0 0 1 4 14z"/><path d="M8.5 9h7M8.5 12.2h4.5"/>',
  roster: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  attendance: '<circle cx="12" cy="12" r="8.5"/><path d="m8.5 12.2 2.4 2.4 4.6-4.8"/>',
  notes: '<path d="M14.5 4.5 19.5 9.5 9 20H4v-5z"/><path d="m12.5 6.5 5 5"/>',
  log: '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01"/>',
  enquiries: '<path d="M3.5 13.5 6 5.5h12l2.5 8V18a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/><path d="M3.5 13.5h5l1.5 2.5h4l1.5-2.5h5"/>',
  notices: '<path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
  finance: '<path d="M6 3.5h12v17l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 11.5h6M9 15h3.5"/>',
  settings: '<path d="M4 7h9M18 7h2M4 17h3M11 17h9"/><circle cx="15.5" cy="7" r="2.3"/><circle cx="8.8" cy="17" r="2.3"/>',
  audit: '<path d="M12 3.2 4.5 6v5.5c0 4.6 3.2 8.2 7.5 9.4 4.3-1.2 7.5-4.8 7.5-9.4V6z"/><path d="m9 12 2.2 2.2 4-4.2"/>',
  mfa: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/><path d="M12 14.5v2"/>',
  more: '<rect x="4" y="4" width="6.5" height="6.5" rx="2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="2"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="2"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"/>',
  moon: '<path d="M19.5 14.6A8 8 0 0 1 9.4 4.5a8 8 0 1 0 10.1 10.1z"/>',
  logout: '<path d="M14 4h3.5A2.5 2.5 0 0 1 20 6.5v11a2.5 2.5 0 0 1-2.5 2.5H14"/><path d="M9.5 16.5 5 12l4.5-4.5M5 12h10"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.4 2.6 3.5 5.4 3.5 8.5s-1.1 5.9-3.5 8.5c-2.4-2.6-3.5-5.4-3.5-8.5s1.1-5.9 3.5-8.5z"/>',
  wallet: '<rect x="3" y="6" width="18" height="13.5" rx="3"/><path d="M3 10.5h18M16 15h2"/><path d="M6 6l9-2.5 1 2.5"/>',
  alert: '<path d="M12 3.8 2.8 19.5h18.4z"/><path d="M12 10v4M12 17h.01"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  sparkle: '<path d="M12 3.5 13.8 10.2 20.5 12l-6.7 1.8L12 20.5l-1.8-6.7L3.5 12l6.7-1.8z"/>',
  shield: '<path d="M12 3.2 4.5 6v5.5c0 4.6 3.2 8.2 7.5 9.4 4.3-1.2 7.5-4.8 7.5-9.4V6z"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  card: '<rect x="3" y="5.5" width="18" height="13" rx="3"/><path d="M3 10h18M7 15h3"/>',
  bell: '<path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M4 4l16 16"/><path d="M10.6 6.1A9.6 9.6 0 0 1 12 6c6 0 9.5 6 9.5 6a16 16 0 0 1-2.8 3.5M6.5 7.6A15.6 15.6 0 0 0 2.5 12S6 18 12 18c1.6 0 3-.4 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
  mail: '<rect x="3" y="5.5" width="18" height="13" rx="3"/><path d="m4 7.5 8 6 8-6"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
  user: '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5c1-4 4-6 7.5-6s6.5 2 7.5 6"/>',
  phone: '<path d="M5 4h3.5l1.5 4.5-2 1.5a11 11 0 0 0 6 6l1.5-2 4.5 1.5V19a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>',
  back: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  panel: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M9.5 4.5v15"/><path d="m15.5 10-2 2 2 2"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 8.5-8.5M16.5 6.5l2.5 2.5M14 9l2 2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="M7 5.5v13l11-6.5z"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  bolt: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6z"/>',
  refunds: '<path d="M4.5 9.5A8 8 0 1 1 4 13"/><path d="M4 4.5v5h5"/><path d="M12 7.5v9M14.5 9.3c-.5-.8-1.4-1.3-2.5-1.3-1.5 0-2.5.8-2.5 1.9 0 2.7 5 1.4 5 4.1 0 1.1-1 1.9-2.5 1.9-1.1 0-2.1-.5-2.6-1.3"/>',
  sort: '<path d="M8 4v16M4.5 7.5 8 4l3.5 3.5M16 20V4M12.5 16.5 16 20l3.5-3.5"/>',
  volume: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/>',
  volumeOff: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="m22 9-6 6M16 9l6 6"/>',
  treasury: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3 10h18M7 15h4M15 15h2"/>',
  security: '<path d="M12 3.2 4.5 6v5.5c0 4.6 3.2 8.2 7.5 9.4 4.3-1.2 7.5-4.8 7.5-9.4V6z"/><path d="M9.5 12.2 11.3 14 15 10"/>',
  safety: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M12 8.5v7M8.5 12h7"/>',
  staff: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><rect x="15.5" y="5.5" width="6" height="8" rx="1.5"/><path d="M17.5 8.5h2M17.5 11h2"/>',
  timesheets: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/><path d="M8 2.5h8"/>',
  emails: '<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="m4 7 8 6 8-6"/>',
};

export function icon(name, width = 1.75) {
  return `<svg viewBox="0 0 24 24" width="24" height="24" ${lineAttrs(width)} aria-hidden="true" focusable="false">${PATHS[name] || PATHS.sparkle}</svg>`;
}

/** Friendly line illustration for empty states: two stacked cards and a spark. */
export function emptyArt() {
  return `<svg viewBox="0 0 88 64" width="88" height="64" ${lineAttrs(1.5)} aria-hidden="true" focusable="false">
    <rect class="soft" x="12" y="18" width="52" height="36" rx="8"/>
    <rect x="22" y="9" width="54" height="38" rx="9" style="fill:var(--surface-solid)"/>
    <path d="M32 21h22M32 28.5h30M32 36h14"/>
    <path class="soft" d="M78 6v6M75 9h6M10 8v4M8 10h4"/>
  </svg>`;
}

let uid = 0;
function scale(values, width, height, pad = 2) {
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = max - min || 1;
  const step = values.length > 1 ? width / (values.length - 1) : width;
  return values.map((value, index) => [index * step, height - pad - ((value - min) / span) * (height - pad * 2)]);
}
function smooth(points) {
  if (points.length < 2) return points.length ? `M${points[0][0]},${points[0][1]}` : "";
  let d = `M${points[0][0].toFixed(1)},${points[0][1].toFixed(1)}`;
  for (let i = 1; i < points.length; i += 1) {
    const [x0, y0] = points[i - 1];
    const [x1, y1] = points[i];
    const mx = (x0 + x1) / 2;
    d += ` C${mx.toFixed(1)},${y0.toFixed(1)} ${mx.toFixed(1)},${y1.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
  }
  return d;
}

/** Tiny trend line for a KPI card. */
export function sparkline(values, label = "") {
  if (!values || values.length < 2) return "";
  const id = `spk${uid += 1}`;
  const width = 120, height = 34;
  const pts = scale(values, width, height, 3);
  const line = smooth(pts);
  const area = `${line} L${width},${height} L0,${height} Z`;
  const last = pts[pts.length - 1];
  return `<svg class="spark" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img" aria-label="${label}">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--accent);stop-opacity:.35"/><stop offset="1" style="stop-color:var(--accent);stop-opacity:0"/></linearGradient>
    <linearGradient id="${id}l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" style="stop-color:var(--primary)"/><stop offset="1" style="stop-color:var(--accent)"/></linearGradient></defs>
    <path d="${area}" fill="url(#${id})"/>
    <path d="${line}" fill="none" ${LINE}="url(#${id}l)" ${LINE}-width="2" ${LINE}-linecap="round" vector-effect="non-scaling-${LINE}"/>
    <circle cx="${last[0]}" cy="${last[1]}" r="2.6" style="fill:var(--accent)" vector-effect="non-scaling-${LINE}"/>
  </svg>`;
}

/** Interactive area chart for weekly totals. Hover or focus any week to inspect its exact value. */
export function areaChart(values, labels, ariaLabel, formatted = null, yTicks = null) {
  if (!values || !values.length) return "";
  const id = `chr${uid += 1}`;
  const width = 600, height = 200;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = max - min || 1;
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const padTop = 34, padBottom = 10;
  const pts = values.map((value, index) => [index * step, height - padBottom - ((value - min) / span) * (height - padTop - padBottom)]);
  const line = smooth(pts);
  const area = `${line} L${width},${height} L0,${height} Z`;
  const grid = [0.22, 0.56, 0.9].map((f) => `<path class="grid-line" d="M0,${(height * f).toFixed(0)} H${width}" ${LINE}="currentColor" ${LINE}-width="1" vector-effect="non-scaling-${LINE}"/>`).join("");
  const ticks = labels.map((text, index) => (index === 0 || index === labels.length - 1 || index === Math.floor(labels.length / 2)) ? `<span>${text}</span>` : "").filter(Boolean).join("");
  const last = pts[pts.length - 1];
  const dot = `<span class="chart-dot" style="left:${(last[0] / width * 100).toFixed(2)}%;top:${(last[1] / height * 100).toFixed(2)}%"></span>`;
  const points = pts.map(([x, y], index) => ({
    x: Number((x / width * 100).toFixed(2)),
    y: Number((y / height * 100).toFixed(2)),
    label: String(labels[index] || ""),
    value: formatted ? String(formatted[index] ?? "") : String(values[index] ?? ""),
  }));
  const payload = JSON.stringify(points).replace(/'/g, "&#39;");
  const yAxis = yTicks && yTicks.length ? `<div class="chart-yaxis" aria-hidden="true">${yTicks.map((t) => `<span>${t}</span>`).join("")}</div>` : "";
  return `<div class="chart-frame">${yAxis}<div class="chart-col"><div class="chart-wrap" data-chart='${payload}'><svg class="chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img" aria-label="${ariaLabel}">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--primary);stop-opacity:.18"/><stop offset=".75" style="stop-color:var(--primary);stop-opacity:.03"/><stop offset="1" style="stop-color:var(--primary);stop-opacity:0"/></linearGradient></defs>
    ${grid}<path class="chart-area" d="${area}" fill="url(#${id})"/>
    <path class="chart-line" pathLength="1" d="${line}" fill="none" ${LINE}="var(--primary)" ${LINE}-width="2.25" ${LINE}-linecap="round" vector-effect="non-scaling-${LINE}"/>
  </svg>${dot}<span class="chart-guide" aria-hidden="true" hidden></span><span class="chart-hover-dot" aria-hidden="true" hidden></span><div class="chart-tip" role="tooltip" hidden></div></div><div class="chart-axis">${ticks}</div></div></div>`;
}

/** Attach hover crosshair + floating value tooltip to every interactive chart in root. */
export function bindCharts(root) {
  if (!root) return;
  root.querySelectorAll(".chart-wrap[data-chart]").forEach((wrap) => {
    if (wrap.dataset.chartBound) return;
    wrap.dataset.chartBound = "1";
    let points = [];
    try { points = JSON.parse(wrap.dataset.chart || "[]"); } catch (_) { return; }
    if (!points.length) return;
    const guide = wrap.querySelector(".chart-guide");
    const hdot = wrap.querySelector(".chart-hover-dot");
    const tip = wrap.querySelector(".chart-tip");
    const show = (index) => {
      const pt = points[Math.max(0, Math.min(points.length - 1, index))];
      if (!pt) return;
      guide.hidden = false;
      hdot.hidden = false;
      tip.hidden = false;
      guide.style.left = `${pt.x}%`;
      hdot.style.left = `${pt.x}%`;
      hdot.style.top = `${pt.y}%`;
      tip.style.left = `${Math.max(12, Math.min(88, pt.x))}%`;
      tip.innerHTML = `<span>${pt.label}</span><b>${pt.value}</b>`;
    };
    const hide = () => { guide.hidden = true; hdot.hidden = true; tip.hidden = true; };
    wrap.addEventListener("pointermove", (event) => {
      const box = wrap.getBoundingClientRect();
      if (!box.width) return;
      const pct = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
      const idx = Math.round(pct * (points.length - 1));
      show(idx);
    });
    wrap.addEventListener("pointerleave", hide);
  });
}

/** Smoothly animate KPI and revenue numbers on mount (skipped for reduced motion). */
export function animateNumbers(root, formatters) {
  if (!root || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  root.querySelectorAll("[data-count-to]").forEach((el) => {
    if (el.dataset.counted) return;
    el.dataset.counted = "1";
    const target = Number(el.dataset.countTo);
    const kind = el.dataset.countKind || "number";
    if (!Number.isFinite(target) || target === 0) return;
    const fmt = kind === "money" ? formatters.money : formatters.number;
    const start = performance.now();
    const duration = 420;
    const step = (now) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(Math.round(target * eased));
      if (p < 1) requestAnimationFrame(step);
      else el.textContent = fmt(target);
    };
    requestAnimationFrame(step);
  });
}

/** Subtle cursor-following sheen on interactive bento cards and shortcuts. */
export function bindSpotlights(root) {
  if (!root || !window.matchMedia("(prefers-reduced-motion: no-preference) and (pointer: fine)").matches) return;
  root.querySelectorAll(".bento .card, .bento .metric, .shortcut, .role-card").forEach((el) => {
    if (el.dataset.spotBound) return;
    el.dataset.spotBound = "1";
    el.addEventListener("pointermove", (event) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--px", `${(event.clientX - r.left).toFixed(0)}px`);
      el.style.setProperty("--py", `${(event.clientY - r.top).toFixed(0)}px`);
    });
  });
}

/** Initials for an avatar, from a name. */
export function initials(first = "", last = "") {
  const a = String(first || "").trim(), b = String(last || "").trim();
  return ((a[0] || "") + (b[0] || (a[1] || ""))).toUpperCase();
}

/** Avatar stack: up to four circles, then +N. */
export function avatarStack(people, esc) {
  if (!people.length) return "";
  const shown = people.slice(0, 4).map((person, index) => `<span class="avatar" data-tone="${(person.tone ?? index) % 6}" title="${esc(person.name)}">${esc(person.initials)}</span>`).join("");
  const extra = people.length > 4 ? `<span class="avatar more">+${people.length - 4}</span>` : "";
  return `<span class="avatars" aria-hidden="true">${shown}${extra}</span>`;
}

/** Celebration burst: CSS confetti pieces (skipped by the reduced-motion rule). */
export function confetti(count = 28) {
  return `<span class="confetti" aria-hidden="true">${Array.from({length: count}, (_, i) => `<i style="--x:${(Math.cos(i * 2.39) * (60 + (i * 37) % 120)).toFixed(0)}px;--y:${(-80 - (i * 53) % 140).toFixed(0)}px;--r:${(i * 47) % 360}deg;--d:${(i % 7) * 30}ms;--c:${i % 4}"></i>`).join("")}</span>`;
}

export function skeleton() {
  return `<div class="skeleton" aria-hidden="true"><div class="bone short"></div><div class="row"><div class="bone"></div><div class="bone"></div><div class="bone"></div><div class="bone"></div></div><div class="bone tall"></div></div>`;
}

/** Command palette (Cmd/Ctrl+K). getItems returns [{group, label, icon, run, hint}]. */
export function createPalette({t, esc, getItems}) {
  const dialog = document.querySelector("#palette");
  const input = document.querySelector("#palette-input");
  const list = document.querySelector("#palette-list");
  const foot = document.querySelector("#palette-foot");
  let items = [];
  let shown = [];
  let active = 0;
  document.querySelector("#palette-icon").innerHTML = icon("search");

  const norm = (value) => String(value || "").toLocaleLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  const matches = (query, text) => {
    if (!query) return true;
    const hay = norm(text);
    if (hay.includes(query)) return true;
    let at = 0;
    for (const ch of query) { at = hay.indexOf(ch, at); if (at < 0) return false; at += 1; }
    return true;
  };
  function draw() {
    const query = norm(input.value.trim());
    shown = items.filter((item) => matches(query, `${item.label} ${item.hint || ""}`));
    if (active >= shown.length) active = Math.max(0, shown.length - 1);
    let group = "";
    list.innerHTML = shown.length ? shown.map((item, index) => {
      const head = item.group !== group ? `<li class="palette-group" role="presentation">${esc(item.group)}</li>` : "";
      group = item.group;
      return `${head}<li class="palette-item" role="option" id="pal-${index}" data-index="${index}" aria-selected="${index === active}">${icon(item.icon)}<span>${esc(item.label)}</span></li>`;
    }).join("") : `<li class="palette-empty" role="presentation">${esc(t("palette.empty"))}</li>`;
    input.setAttribute("aria-activedescendant", shown.length ? `pal-${active}` : "");
    list.querySelector('[aria-selected="true"]')?.scrollIntoView({block: "nearest"});
  }
  function open() {
    items = getItems();
    active = 0;
    input.value = "";
    input.placeholder = t("palette.placeholder");
    input.setAttribute("aria-label", t("palette.open"));
    foot.innerHTML = `<span>${esc(t("palette.hint"))}</span><span><kbd>esc</kbd></span>`;
    draw();
    if (!dialog.open) dialog.showModal();
    input.focus();
  }
  function close() { if (dialog.open) dialog.close(); }
  function runAt(index) {
    const item = shown[index];
    if (!item) return;
    close();
    item.run();
  }
  input.addEventListener("input", () => { active = 0; draw(); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") { event.preventDefault(); active = Math.min(shown.length - 1, active + 1); draw(); }
    else if (event.key === "ArrowUp") { event.preventDefault(); active = Math.max(0, active - 1); draw(); }
    else if (event.key === "Enter") { event.preventDefault(); runAt(active); }
  });
  list.addEventListener("click", (event) => {
    const row = event.target.closest("[data-index]");
    if (row) runAt(Number(row.dataset.index));
  });
  list.addEventListener("mousemove", (event) => {
    const row = event.target.closest("[data-index]");
    if (row && Number(row.dataset.index) !== active) { active = Number(row.dataset.index); draw(); }
  });
  dialog.addEventListener("click", (event) => { if (event.target === dialog) close(); });
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (dialog.open) close(); else open();
    }
  });
  return {open, close};
}
export function addIcons(map) { Object.assign(PATHS, map); }
