import { createI18n } from "./i18n.js";
import { icon, emptyArt, sparkline, areaChart, bindCharts, animateNumbers, bindSpotlights, skeleton, createPalette, initials, avatarStack, confetti } from "./ui.js";
import { playSound, soundEnabled, setSoundEnabled } from "./sound.js";
import { createDemand } from "./demand.js";
import { createAuth } from "./auth.js";
import { createGuest } from "./guest.js";
import { createOnboarding } from "./onboard.js";
import { createBrandKit } from "./brand.js";

const state = {config: null, session: null, view: "home"};
const i18n = createI18n();
const t = (key, vars) => i18n.t(key, vars);
const app = document.querySelector("#app");
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
const label = (key) => {
  const type = state.config?.business_type || "general";
  const specific = `labels.${type}.${key}`;
  if (i18n.has(specific)) return t(specific);
  return state.config?.labels?.[key] || (i18n.has(`labels.general.${key}`) ? t(`labels.general.${key}`) : key);
};
const money = (cents) => new Intl.NumberFormat(i18n.locale(), {style:"currency", currency: state.config?.currency || "AUD"}).format((Number(cents) || 0) / 100);
const numberFormat = (value) => new Intl.NumberFormat(i18n.locale()).format(Number(value) || 0);
const cash = (cents) => `<span class="money">${esc(money(cents))}</span>`;
const pill = (value) => {
  const code = String(value ?? "").toLowerCase();
  const name = i18n.has(`status.${code}`) ? t(`status.${code}`) : value;
  return `<span class="pill" data-status="${esc(code)}">${esc(name)}</span>`;
};
const empty = (key) => `<div class="empty">${emptyArt()}<p>${esc(t(key))}</p></div>`;
const activeZone = () => state.session?.user?.time_zone || state.config?.time_zone || "UTC";
function formatWhen(row) {
  if (row?.starts_at) {
    const parsed = new Date(row.starts_at);
    if (!Number.isNaN(parsed.getTime())) {
      return new Intl.DateTimeFormat(i18n.locale(), {dateStyle: state.config?.date_style || "medium", timeStyle: "short", timeZone: activeZone()}).format(parsed);
    }
  }
  return `${row?.occurrence_date || ""} ${row?.start_time || ""}`.trim();
}
function formatDay(iso) {
  const parts = String(iso || "").split("-").map(Number);
  if (parts.length < 3 || parts.some((part) => Number.isNaN(part))) return iso || "";
  return new Intl.DateTimeFormat(i18n.locale(), {dateStyle: state.config?.date_style || "medium", timeZone: "UTC"}).format(new Date(Date.UTC(parts[0], parts[1] - 1, parts[2])));
}
function weekdayName(index) {
  return new Intl.DateTimeFormat(i18n.locale(), {weekday: "long", timeZone: "UTC"}).format(new Date(Date.UTC(2024, 0, 1 + index)));
}
function weekOrder() {
  const start = Number(state.config?.week_start ?? 1);
  const first = start === 0 ? 6 : (start - 1 + 7) % 7;
  return Array.from({length: 7}, (_, step) => (first + step) % 7);
}

async function api(path, options = {}) {
  const headers = {"Accept": "application/json", ...(options.body ? {"Content-Type": "application/json"} : {}), ...(state.session?.csrf_token ? {"X-CSRF-Token": state.session.csrf_token} : {})};
  let response;
  try {
    response = await fetch(path, {...options, headers, credentials: "same-origin"});
  } catch (_) {
    const offline = new Error(navigator.onLine === false ? t("state.offline") : t("state.network"));
    offline.status = 0;
    throw offline;
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    // FastAPI sends a list for form mistakes; show the first one in plain words instead of [object Object].
    const detail = Array.isArray(body.detail) ? (body.detail[0]?.msg || "").replace(/^Value error, /, "") : body.detail;
    const error = new Error(detail || (response.status === 429 ? t("state.slowDown") : t("state.errorBody")));
    error.status = response.status;
    throw error;
  }
  return body;
}

function applyBrand() {
  const config = state.config;
  const colours = config.colours || {};
  const root = document.documentElement;
  const dark = document.documentElement.dataset.theme !== "light";
  document.title = config.business_name;
  const header = colours.navy || "#07080f";
  const primary = colours.blue || "#6d4aff";
  const accent = colours.gold || "#22d3ee";
  root.style.setProperty("--navy", header);
  root.style.setProperty("--blue", primary);
  root.style.setProperty("--gold", accent);
  root.style.setProperty("--header", header);
  root.style.setProperty("--primary", primary);
  root.style.setProperty("--accent", accent);
  if (!dark && colours.ink) root.style.setProperty("--ink", colours.ink);
  else root.style.removeProperty("--ink");
  if (!dark && colours.paper) root.style.setProperty("--bg", colours.paper);
  else root.style.removeProperty("--bg");
  document.querySelector("#brand-name").textContent = config.business_name;
  document.querySelector("#brand-tagline").textContent = config.tagline || "";
  const logo = document.querySelector("#brand-logo");
  logo.onload = () => {
    // A wide uploaded logo usually already spells the name, so show it at its own shape and keep the name for screen readers.
    const wide = String(logo.src).includes("/media/b/") && logo.naturalWidth > logo.naturalHeight * 1.6;
    logo.classList.toggle("wide-logo", wide);
    logo.closest(".brand")?.classList.toggle("logo-only", wide);
  };
  logo.src = (dark && config.logo_dark) || config.logo || "/static/logo.svg";
  if (config.palette?.on_primary) root.style.setProperty("--primary-ink", config.palette.on_primary);
  else root.style.removeProperty("--primary-ink");
  const contact = config.contact || {};
  const hours = config.hours || {};
  const todayIndex = (new Date().getDay() + 6) % 7;
  const span = (hours[todayIndex] || hours[String(todayIndex)] || [])[0];
  const todayText = Object.keys(hours).length ? (span ? t("footer.openToday", {from: span[0], to: span[1]}) : t("footer.closedToday")) : "";
  const contactLine = [config.business_name, todayText, contact.address, contact.phone, contact.email].filter(Boolean).join(" · ");
  document.querySelector("#footer-contact").innerHTML = `${esc(contactLine)} · <a href="/legal/terms" target="_blank" rel="noopener">Terms</a> · <a href="/legal/privacy" target="_blank" rel="noopener">Privacy</a> · <a href="/legal/security" target="_blank" rel="noopener">Security</a>`;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#06070c" : "#f5f6fb");
  paintChrome();
}

function resolveThemeMode(mode) {
  if (mode === "system") {
    try {
      return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    } catch (_) { return "light"; }
  }
  return (mode === "dark" || mode === "midnight") ? mode : "light";
}
function setTheme(mode) {
  const cleanMode = ["light", "dark", "midnight", "system"].includes(mode) ? mode : "light";
  const resolved = resolveThemeMode(cleanMode);
  document.documentElement.dataset.themeMode = cleanMode;
  document.documentElement.dataset.theme = resolved;
  try {
    localStorage.setItem("kit-theme-mode", cleanMode);
    localStorage.setItem("kit-theme", resolved);
  } catch (_) { /* private mode */ }
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "midnight" ? "#050816" : resolved === "dark" ? "#09090b" : "#f5f4ef");
  if (state.config) applyBrand();
  else paintChrome();
}
try {
  window.matchMedia?.("(prefers-color-scheme: dark)")?.addEventListener?.("change", () => {
    if ((document.documentElement.dataset.themeMode || "light") === "system") setTheme("system");
  });
} catch (_) {}
const isLight = () => document.documentElement.dataset.theme === "light";
const THEME_MODES = [
  ["light", "Light"],
  ["dark", "Graphite"],
  ["midnight", "Midnight"],
  ["system", "System"],
];
function nextThemeMode() {
  const cur = document.documentElement.dataset.themeMode || "light";
  const idx = THEME_MODES.findIndex(([id]) => id === cur);
  return THEME_MODES[(idx + 1) % THEME_MODES.length][0];
}

/** Top bar: theme toggle, search trigger, notifications and the account menu, in the current language. */
function paintChrome() {
  const light = isLight();
  const toggleLabel = light ? t("theme.toDark") : t("theme.toLight");
  const toggle = document.querySelector("#theme-toggle");
  toggle.innerHTML = icon(light ? "moon" : "sun");
  toggle.setAttribute("aria-label", toggleLabel);
  toggle.title = toggleLabel;
  const snd = document.querySelector("#sound-toggle");
  if (snd) {
    const on = soundEnabled();
    const sndLabel = on ? t("sound.mute") : t("sound.unmute");
    snd.innerHTML = icon(on ? "volume" : "volumeOff");
    snd.setAttribute("aria-label", sndLabel);
    snd.setAttribute("aria-pressed", String(on));
    snd.title = sndLabel;
  }
  const mac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  const trigger = document.querySelector("#open-palette");
  const signed = Boolean(state.session);
  trigger.hidden = !signed;
  trigger.innerHTML = `${icon("search")}<span class="label-text">${esc(t("palette.open"))}</span><kbd aria-hidden="true">${mac ? "⌘K" : "Ctrl K"}</kbd>`;
  trigger.removeAttribute("aria-label");
  const signOut = document.querySelector("#sign-out");
  signOut.innerHTML = `${icon("logout")}<span>${esc(t("auth.signOut"))}</span>`;
  const curMode = document.documentElement.dataset.themeMode || (light ? "light" : "dark");
  const modeLabel = (THEME_MODES.find(([id]) => id === curMode) || ["light", "Light"])[1];
  document.querySelector("#account-theme").innerHTML = `${icon(light ? "moon" : "sun")}<span>Appearance: ${esc(modeLabel)}</span>`;
  const palHost = document.querySelector("#palette-picker");
  if (palHost) {
    const curPal = document.documentElement.dataset.palette || "emerald";
    const swatches = [
      ["emerald", "#10b981", "Emerald"],
      ["sapphire", "#2563eb", "Electric Blue"],
      ["violet", "#7c3aed", "Violet AI"],
      ["cyan", "#06b6d4", "Cyan Banking"],
      ["indigo", "#4f46e5", "Indigo"],
      ["amber", "#d97706", "Amber"],
    ];
    palHost.innerHTML = `<div class="theme-mode-grid" role="group" aria-label="Appearance mode">${THEME_MODES.map(([id, name]) => `<button type="button" class="theme-mode-btn" data-set-theme-mode="${id}" aria-pressed="${curMode === id}">${esc(name)}</button>`).join("")}</div><span>${esc(t("theme.accent"))}</span><div class="palette-dots">${swatches.map(([id, hex, name]) => `<button type="button" class="palette-dot" data-set-palette="${id}" style="--dot:${hex}" title="${name}" aria-label="${name}" aria-pressed="${curPal === id}"></button>`).join("")}</div>`;
    palHost.querySelectorAll("[data-set-theme-mode]").forEach((btn) => btn.addEventListener("click", () => {
      playSound("tap");
      setTheme(btn.dataset.setThemeMode);
    }));
    palHost.querySelectorAll("[data-set-palette]").forEach((btn) => btn.addEventListener("click", () => {
      const id = btn.dataset.setPalette;
      document.documentElement.dataset.palette = id;
      try { localStorage.setItem("kit-palette", id); } catch (_) { /* private mode */ }
      playSound("tap");
      paintChrome();
    }));
  }
  document.querySelector("#account").hidden = !signed;
  document.querySelector("#notify").hidden = !signed || Boolean(state.session?.mfa_setup_required);
  const copilotFab = document.querySelector("#copilot-fab");
  if (copilotFab) copilotFab.hidden = !(signed && isManager() && !state.session?.mfa_setup_required);
  if (!signed) { closeAccount(); return; }
  const me = state.session.user;
  const name = [me.first_name, me.last_name].filter(Boolean).join(" ") || me.email || "";
  const avatar = (size = "") => `<span class="avatar ${size}" data-uid="${Number(me.id) || ""}" data-tone="${(Number(me.id) || 0) % 6}">${esc(initials(me.first_name || me.email, me.last_name))}</span>`;
  const button = document.querySelector("#account-button");
  button.innerHTML = `<span aria-hidden="true">${avatar()}</span><span class="visually-hidden">${esc(`${t("nav.profile")}: ${name}`)}</span>`;
  button.removeAttribute("aria-label");
  document.querySelector("#account-head").innerHTML = `${avatar("lg")}<span><b>${esc(name)}</b><small>${esc(me.email || "")}</small><em>${esc(me.role === "family" ? label("family") : t("role." + me.role))}</em></span>`;
  paintNotify();
}

function paintNotify() {
  const bell = document.querySelector("#notify");
  const count = state.notify?.count || 0;
  const text = count ? `${t("nav.notifications")}: ${t("nav.attention", {count})}` : t("nav.notifications");
  bell.innerHTML = `${icon("bell")}${count ? `<span class="badge-dot">${count > 9 ? "9+" : esc(numberFormat(count))}</span>` : ""}`;
  bell.setAttribute("aria-label", text);
  bell.title = text;
}

/** Turn dashboard metrics into a bell count and the page that clears it. */
function noteMetrics(metrics = []) {
  const role = state.session?.user?.role;
  const value = (index) => Number(metrics[index]?.value) || 0;
  if (role === "owner" || role === "manager") {
    const enquiries = value(7), held = value(6), overdue = value(1) > 0 ? 1 : 0, refunds = value(8);
    state.notify = {count: enquiries + held + overdue + refunds, view: enquiries ? "enquiries" : held ? "notices" : refunds ? "refunds" : "finance", at: Date.now()};
  } else if (role === "family") {
    state.notify = {count: value(3) > 0 ? 1 : 0, view: "finance", at: Date.now()};
  } else {
    state.notify = {count: value(2), view: "attendance", at: Date.now()};
  }
  paintNotify();
}
async function refreshNotify() {
  if (!state.session || state.session.mfa_setup_required) return;
  if (state.notify && Date.now() - state.notify.at < 60000) return paintNotify();
  try { noteMetrics((await api("/api/dashboard")).metrics); } catch (_) { /* the bell just stays quiet */ }
}

function closeAccount() {
  const menu = document.querySelector("#account-menu");
  if (!menu || menu.hidden) return;
  menu.hidden = true;
  document.querySelector("#account-button").setAttribute("aria-expanded", "false");
}

function navItems() {
  if (!state.session) return [];
  const role = state.session.user.role;
  if (state.session.mfa_setup_required) return [["mfa", t("nav.mfa")]];
  if (role === "family") {
    return [
      ["home", t("nav.home")],
      ["people", label("participant_plural")],
      ["schedule", t("nav.schedule")],
      ["enrolments", t("nav.bookings")],
      ["finance", t("nav.invoices")],
      ["messages", t("nav.messages")],
      ["security", t("nav.security")],
      ["settings", t("nav.settings")],
    ];
  }
  if (role === "staff") {
    return [
      ["home", t("nav.home")],
      ["people", label("participant_plural")],
      ["enrolments", t("nav.bookings")],
      ["staff", t("nav.staff")],
      ["roster", t("nav.roster")],
      ["timesheets", t("nav.timesheets")],
      ["safety", t("nav.safety")],
      ["security", t("nav.security")],
    ];
  }
  const items = [
    ["home", t("nav.home")],
    ["people", label("participant_plural")],
    ["enrolments", t("nav.bookings")],
    ["emails", t("nav.emails")],
    ["staff", t("nav.staff")],
    ["roster", t("nav.roster")],
    ["timesheets", t("nav.timesheets")],
    ["safety", t("nav.safety")],
    ["finance", t("nav.invoices")],
    ["refunds", t("nav.refunds")],
    ["treasury", t("nav.treasury")],
    ["expenses", t("nav.expenses")],
    ["bank", t("nav.bank")],
    ["tax", t("nav.tax")],
    ["accounting", t("nav.accounting")],
    ["brand", t("nav.brand")],
    ["security", t("nav.security")],
    ["settings", t("nav.settings")],
  ];
  if (state.onboarding && !state.onboarding.finished) items.unshift(["guide", t("nav.guide")]);
  return items;
}
// Customer-demand views (billing, quotes, vouchers, reports, wallet) live in demand.js and borrow these helpers.
let demandModule = null;
const demand = () => demandModule ||= createDemand({api, shell, esc, t, money, cash, pill, empty, icon, formatDay, state, go, render: () => render(), app, numberFormat, areaChart, isManager, label, celebrate: () => document.body.insertAdjacentHTML("beforeend", `<div class="confetti-host" aria-hidden="true">${confetti()}</div>`)});
// Brand kit, profile photos and the books (reminders, statements, expenses, bank, GST) live in brand.js.
let brandModule = null;
const brandKit = () => brandModule ||= createBrandKit({api, shell, esc, t, money, cash, pill, empty, icon, formatDay, state, render: () => render(), app, toast, initials, label, applyBrand: () => applyBrand()});
// The four destinations that sit on the phone tab bar; everything else is one tap away under More.
const TAB_BAR = {owner: ["home", "enrolments", "roster", "finance"], manager: ["home", "enrolments", "roster", "finance"], staff: ["home", "roster", "timesheets", "people"], family: ["home", "enrolments", "finance", "messages"]};

function go(view) {
  playSound("tap");
  state.view = view;
  render();
  window.scrollTo({top: 0});
}

const palette = createPalette({t, esc, getItems: () => {
  const pages = navItems().map(([id, name]) => ({group: t("palette.pages"), label: name, icon: id, run: () => go(id)}));
  const actions = [{group: t("palette.actions"), label: isLight() ? t("theme.toDark") : t("theme.toLight"), icon: isLight() ? "moon" : "sun", run: () => setTheme(isLight() ? "dark" : "light")}];
  (state.config?.locales || []).forEach((item) => actions.push({group: t("common.language"), label: item.name, hint: item.id, icon: "globe", run: () => chooseLocale(item.id, state.session?.user?.time_zone || "")}));
  if (state.session) actions.push({group: t("palette.actions"), label: t("auth.signOut"), icon: "logout", run: signOut});
  return [...pages, ...actions.filter((item) => item.group === t("palette.actions")), ...actions.filter((item) => item.group !== t("palette.actions"))];
}});

function heroTitle(text) {
  const value = String(text || "").trim();
  const cut = value.search(/[.!?。！？]\s*\S/);
  if (cut < 0) return `<span class="gradient-text">${esc(value)}</span>`;
  return `<span class="h-line">${esc(value.slice(0, cut + 1))}</span> <span class="gradient-text">${esc(value.slice(cut + 1).trim())}</span>`;
}

let fieldId = 0;
/** Floating-label field with an optional leading icon and trailing button. */
function floatField({name, text, type = "text", art = "", auto = "", required = false, extra = "", area = false, trail = ""}) {
  const id = `f-${name}-${fieldId += 1}`;
  const control = area
    ? `<textarea class="textarea" id="${id}" name="${name}" placeholder=" " ${required ? "required" : ""} ${extra}></textarea>`
    : `<input class="input" id="${id}" name="${name}" type="${type}" placeholder=" " ${auto ? `autocomplete="${auto}"` : ""} ${required ? "required" : ""} ${extra}>`;
  return `<div class="float ${art ? "" : "no-icon"} ${trail ? "has-trail" : ""}">${art ? `<span class="lead">${icon(art)}</span>` : ""}${control}<label for="${id}">${esc(text)}</label>${trail}</div>`;
}

/** Decorative, aria-hidden live mock of the owner dashboard for the landing page. */
function productPreview() {
  const weeks = [32, 41, 38, 52, 47, 58, 55, 69, 64, 78, 74, 91].map((value) => value * 1000);
  const short = new Intl.DateTimeFormat(i18n.locale(), {day: "numeric", month: "short", timeZone: "UTC"});
  const labels = weeks.map((_, index) => esc(short.format(new Date(Date.UTC(2026, 8, 7 + index * 7)))));
  const side = [["home", t("nav.home")], ["people", label("participant_plural")], ["schedule", t("nav.schedule")], ["enrolments", t("nav.bookings")], ["finance", t("nav.invoices")], ["settings", t("nav.settings")]]
    .map(([id, name], index) => `<span class="pv-nav ${index === 0 ? "on" : ""}">${icon(id)}<span>${esc(name)}</span></span>`).join("");
  const kpi = (art, name, value, extra = "") => `<div class="pv-kpi"><span class="pv-kpi-top"><i>${icon(art)}</i>${esc(name)}</span><b>${esc(value)}</b>${extra}</div>`;
  const people = [["AM", 0], ["JT", 1], ["RK", 2], ["LS", 3], ["NB", 4], ["CP", 5]];
  const row = (time, width, count, hot) => `<div class="pv-row ${hot ? "hot" : ""}"><span class="pv-time">${time}</span><i class="pv-dot"></i><span class="pv-bars"><i style="width:${width}%"></i><i style="width:${Math.round(width * 0.55)}%"></i></span>${avatarStack(people.slice(0, count).map(([ini, tone]) => ({initials: ini, tone, name: ini})), esc)}</div>`;
  return `<div class="preview-wrap" aria-hidden="true"><div class="preview">
    <div class="pv-bar"><i></i><i></i><i></i><span class="pv-url">${icon("lock")}${esc(state.config.business_name)}</span><span class="pv-search">${icon("search")}<span>${esc(t("palette.open"))}</span><kbd>⌘K</kbd></span></div>
    <div class="pv-body"><div class="pv-side">${side}</div>
      <div class="pv-main">
        <div class="pv-kpis">${kpi("wallet", t("home.outstanding"), money(184200))}${kpi("trend", t("home.receivedMonth"), money(612450), sparkline([3, 5, 4, 7, 6, 8, 7, 10], ""))}${kpi("enquiries", t("home.newEnquiries"), numberFormat(6))}</div>
        <div class="pv-grid"><div class="pv-chart"><span class="pv-label">${esc(t("home.revenueTrend"))}</span><b class="pv-total">${esc(money(749000))}</b>${areaChart(weeks, labels, "", weeks.map((v) => money(v)))}</div>
        <div class="pv-next"><span class="pv-label">${esc(t("home.upNext"))}</span>${row("9:00", 78, 4, true)}${row("11:30", 62, 3)}${row("14:00", 70, 5)}${row("16:15", 48, 2)}</div></div>
      </div></div></div></div>`;
}

function demoDialog() {
  const demo = state.demo;
  if (!demo) return "";
  const roles = [["owner", t("auth.openOwner"), "sparkle"], ["staff", t("auth.openStaff"), "roster"], ["family", t("auth.openClient"), "user"]];
  const cards = roles.map(([role, title, art]) => {
    const names = demo.accounts.filter((account) => account.role === role).map((account) => account.name).join(", ");
    return `<button class="role-card" type="button" data-demo-role="${role}"><span class="role-icon">${icon(art)}</span><span class="role-text"><b>${esc(title)}</b><small>${esc(names || (role === "family" ? label("family") : t("role." + role)))}</small></span>${icon("arrow")}</button>`;
  }).join("");
  return `<dialog id="demo-dialog" class="demo-dialog" aria-labelledby="demo-title"><div class="demo-inner">
    <button class="icon-button dialog-close" type="button" data-close aria-label="${esc(t("common.close"))}">${icon("close")}</button>
    <p class="eyebrow">${esc(t("auth.demoPick"))}</p><h2 id="demo-title">${esc(t("auth.tryDemo"))}</h2><p class="micro">${esc(t("auth.demoBody"))}</p>
    <div class="role-grid" role="group" aria-labelledby="demo-title">${cards}</div>
    <p class="demo-pass">${icon("key")}<span>${esc(t("auth.sharedPassword"))}</span> <code>${esc(demo.password)}</code></p></div></dialog>`;
}

const guest = createGuest({api, esc, t, icon, confetti, app, pill, empty, toast: (...args) => toast(...args), isManager: () => isManager(),
  render: () => render(), locale: () => i18n.locale(), zone: () => activeZone(), money: (c) => money(c)});
const onboard = createOnboarding({api, esc, t, icon, app, shell: (...args) => shell(...args), state, toast: (...args) => toast(...args), confetti, go: (view) => go(view),
  render: () => render(), weekdayName: (i) => weekdayName(i), weekOrder: () => weekOrder(), toCents: (v) => toCents(v), centsToInput: (v) => centsToInput(v),
  money: (c) => money(c), applyBrand: () => applyBrand()});
const auth = createAuth({t, esc, icon, api, state, app, floatField, render: () => render(), signOut: () => signOut(), locale: () => i18n.locale()});

function loginView(error = "") {
  const demo = state.demo;
  const audience = `${esc(label("family"))} · ${esc(label("staff"))} · ${esc(label("owner"))}`;
  const eye = `<button class="trail" type="button" id="toggle-password" aria-pressed="false" aria-label="${esc(t("auth.showPassword"))}" title="${esc(t("auth.showPassword"))}">${icon("eye")}</button>`;
  const demoBar = demo
    ? `<div class="demo-bar" role="group" aria-label="${esc(t("auth.tryDemo"))}"><span class="demo-bar-lead"><span class="live-dot"></span><strong>${esc(t("auth.tryDemo"))}</strong></span><div class="demo-bar-pills"><button type="button" class="demo-chip" data-demo-role="owner">${icon("sparkle")}<span>${esc(label("owner"))}</span></button><button type="button" class="demo-chip" data-demo-role="staff">${icon("roster")}<span>${esc(label("staff"))}</span></button><button type="button" class="demo-chip" data-demo-role="family">${icon("user")}<span>${esc(label("family"))}</span></button></div></div>`
    : `<p class="news-pill static"><span class="live-dot"></span><span class="news-text">${audience}</span></p>`;
  app.innerHTML = `<section class="landing" id="landing">
    <div class="stage" aria-hidden="true"><div class="beam"></div><div class="orb"><i class="ring"></i><i class="core"></i></div><div class="floor"></div></div>
    <div class="landing-grid">
      <div class="hero-copy">
        ${demoBar}
        <h1 class="display">${heroTitle(state.config.tagline || state.config.business_name)}</h1>
        <p class="lede">${esc(t("home.clientBookBody"))}</p>
        <div class="hero-trust" aria-label="${esc(t("booking.title"))}">
          <span>${icon("check", 2.2)}${esc(t("hero.trustNoAccount"))}</span>
          <span>${icon("check", 2.2)}${esc(t("hero.trustInstant"))}</span>
          <span>${icon("check", 2.2)}${esc(t("hero.trustReschedule"))}</span>
        </div>
        <div class="hero-cta">
          <a class="button magic lg" href="#public-booking">${esc(t("booking.title"))}${icon("arrow")}</a>
          <a class="button rim lg" href="#enquiry-form">${esc(t("enquiry.title"))}</a>
        </div>
        <button class="next-open-pill" id="hero-next-slot" type="button" hidden></button>
      </div>
      <form id="login-form" class="signin-card">
        <div class="signin-head"><span class="signin-mark"><img src="${esc(state.config.logo || "/static/logo.svg")}" alt="" width="40" height="40"></span><div><h2>${esc(t("auth.welcomeBack"))}</h2><p class="micro">${esc(state.config.business_name)}</p></div></div>
        ${auth.signInOptions()}
        ${floatField({name: "email", text: t("auth.email"), type: "email", art: "mail", auto: "username", required: true})}
        ${floatField({name: "password", text: t("auth.password"), type: "password", art: "lock", auto: "current-password", required: true, trail: eye})}
        <div class="code-row" id="code-row" ${error ? "" : "hidden"}>${floatField({name: "code", text: t("auth.code"), art: "key", auto: "one-time-code", extra: 'inputmode="numeric" maxlength="6" aria-describedby="code-hint"'})}<p id="code-hint" class="micro">${esc(t("auth.codeHint"))}</p></div>
        <button class="link-button" type="button" id="show-code" aria-controls="code-row" aria-expanded="${error ? "true" : "false"}" ${error ? "hidden" : ""}>${icon("key")}${esc(t("auth.useCode"))}</button>
        <p class="error" id="login-error" role="alert">${esc(error)}</p>
        <button class="button magic lg block" type="submit">${esc(t("auth.signIn"))}${icon("arrow")}</button>
        ${auth.signupLink()}
        ${state.config.needs_setup ? `<button class="button rim block" type="button" id="show-setup">${esc(t("auth.firstRun"))}</button>` : ""}
        <p class="signin-guest-note">${icon("schedule")}<span>${esc(t("hero.guestNote"))}</span></p>
      </form>
      ${auth.signupCard()}
    </div>
    ${productPreview()}
  </section>
  <section id="public-booking" class="book-section" aria-labelledby="book-title">
    <div class="section-head"><p class="eyebrow">${esc(t("booking.openTimes"))}</p><h2 id="book-title" class="section-title">${esc(t("booking.title"))}</h2><p class="section-intro" id="public-booking-copy">${esc(t("booking.loading"))}</p></div>
    <div id="booking-body"></div>
  </section>
  <section class="enquiry-section" aria-labelledby="enquiry-title">
    <div class="section-head"><p class="eyebrow">${icon("messages")}${esc(t("nav.enquiries"))}</p><h2 id="enquiry-title" class="section-title">${esc(t("enquiry.title"))}</h2><p class="section-intro">${esc(t("enquiry.body"))}</p></div>
    <form id="enquiry-form" class="enquiry-card">
      <div class="float-grid">${floatField({name: "name", text: t("enquiry.name"), art: "user", auto: "name", required: true})}${floatField({name: "email", text: t("auth.email"), type: "email", art: "mail", auto: "email", required: true})}${floatField({name: "phone", text: t("enquiry.phone"), type: "tel", art: "phone", auto: "tel"})}</div>
      ${floatField({name: "message", text: t("enquiry.message"), art: "messages", area: true, required: true})}
      <p class="error" id="enquiry-error" role="alert"></p>
      <div class="row-actions"><button class="button rim lg" type="submit">${esc(t("enquiry.send"))}${icon("arrow")}</button></div>
    </form>
  </section>
  ${demoDialog()}`;
  document.querySelector("#sign-out").hidden = true;
  document.body.dataset.role = "public";
  paintChrome();
  const landing = document.querySelector("#landing");
  if (window.matchMedia("(prefers-reduced-motion: no-preference) and (pointer: fine)").matches) {
    let frame = 0;
    landing.addEventListener("pointermove", (event) => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const box = landing.getBoundingClientRect();
        landing.style.setProperty("--mx", ((event.clientX - box.left) / box.width - 0.5).toFixed(3));
        landing.style.setProperty("--my", ((event.clientY - box.top) / box.height - 0.5).toFixed(3));
      });
    });
  }
  const password = document.querySelector('#login-form input[name="password"]');
  document.querySelector("#toggle-password").addEventListener("click", (event) => {
    const button = event.currentTarget;
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", String(show));
    const text = show ? t("auth.hidePassword") : t("auth.showPassword");
    button.setAttribute("aria-label", text);
    button.title = text;
    button.innerHTML = icon(show ? "eyeOff" : "eye");
  });
  const revealCode = () => {
    document.querySelector("#code-row").hidden = false;
    const link = document.querySelector("#show-code");
    link.setAttribute("aria-expanded", "true");
    link.hidden = true;
  };
  document.querySelector("#show-code").addEventListener("click", () => { revealCode(); document.querySelector('#login-form input[name="code"]').focus(); });
  document.querySelector("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    if (!data.code) delete data.code;
    const submit = event.target.querySelector('button[type="submit"]');
    submit.disabled = true;
    try {
      state.session = await api("/api/login", {method:"POST", body: JSON.stringify(data)});
      if (state.session.user?.locale) await i18n.load(state.session.user.locale);
      state.view = "home";
      await render();
      window.scrollTo({top: 0});
    } catch (err) {
      submit.disabled = false;
      document.querySelector("#login-error").textContent = err.message;
      revealCode();
    }
  });
  const dialog = document.querySelector("#demo-dialog");
  document.querySelectorAll("[data-open-demo]").forEach((button) => button.addEventListener("click", () => dialog?.showModal()));
  dialog?.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog?.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  document.querySelectorAll("[data-demo-role]").forEach((button) => button.addEventListener("click", async () => {
    try {
      state.session = await api("/api/demo/enter", {method:"POST", body: JSON.stringify({role: button.dataset.demoRole})});
      if (state.session.user?.locale) await i18n.load(state.session.user.locale);
      dialog?.close();
      state.view = "home";
      await render();
      window.scrollTo({top: 0});
    } catch (err) {
      dialog?.close();
      document.querySelector("#login-error").textContent = err.message;
    }
  }));
  document.querySelector("#show-setup")?.addEventListener("click", () => { state.view = "setup"; setupView(); });
  document.querySelector("#enquiry-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try {
      await api("/api/enquiries", {method:"POST", body: JSON.stringify(data)});
      event.target.reset();
      document.querySelector("#enquiry-error").textContent = t("enquiry.received");
    } catch (err) {
      document.querySelector("#enquiry-error").textContent = err.message;
    }
  });
  auth.bindSignIn(state.authNotice || "");
  state.authNotice = "";
  bindCharts(app);
  bindSpotlights(app);
  loadPublicBooking();
}

/** Public booking: a three-step flow (time, details, confirm) over /api/public/open-times. */
async function loadPublicBooking() {
  const box = document.querySelector("#public-booking");
  if (!box) return;
  const copy = box.querySelector("#public-booking-copy");
  const body = box.querySelector("#booking-body");
  try {
    const data = await api("/api/public/open-times?include_full=true");
    const policy = data.policy || {};
    const deposit = (policy.payments_enabled || policy.stripe_enabled) && policy.deposit_cents ? t("booking.deposit", {amount: money(policy.deposit_cents)}) : "";
    if (!policy.public_enabled) {
      copy.textContent = t("booking.closed");
      body.innerHTML = "";
      return;
    }
    copy.textContent = t("home.clientBookBody");
    if (!data.times.length) { body.innerHTML = `<div class="booker">${empty("booking.none")}</div>`; return; }
    const zone = activeZone();
    const fmt = (slot, opts) => {
      const when = slot.starts_at ? new Date(slot.starts_at) : null;
      return when && !Number.isNaN(when.getTime()) ? new Intl.DateTimeFormat(i18n.locale(), {...opts, timeZone: zone}).format(when) : "";
    };
    const times = [...data.times].sort((a, b) => String(a.starts_at).localeCompare(String(b.starts_at)));
    const days = [];
    times.forEach((slot) => {
      let day = days.find((item) => item.date === slot.occurrence_date);
      if (!day) days.push(day = {date: slot.occurrence_date, slots: []});
      day.slots.push(slot);
    });
    const policies = [
      policy.cancellation_policy ? `<p>${icon("shield")}<span>${esc(policy.cancellation_policy)}</span></p>` : "",
      `<p>${icon("clock")}<span>${esc(policy.noshow_policy || "")} ${esc(t("booking.cancelWindow", {hours: policy.cancel_window_hours}))}</span></p>`,
      deposit ? `<p>${icon("card")}<span>${esc(deposit)}</span></p>` : "",
    ].join("");
    const strip = days.map((day, index) => {
      const slot = day.slots[0];
      return `<button type="button" class="day" data-day="${esc(day.date)}" aria-pressed="${index === 0}"><small>${esc(fmt(slot, {weekday: "short"}))}</small><b>${esc(fmt(slot, {day: "numeric"}))}</b><span>${esc(fmt(slot, {month: "short"}))}</span><i class="day-dots" aria-hidden="true">${"<em></em>".repeat(Math.min(day.slots.length, 3))}</i></button>`;
    }).join("");
    const steps = [["1", t("booking.stepTime")], ["2", t("booking.stepDetails")], ["3", t("booking.confirm")]]
      .map(([n, name]) => `<li data-n="${n}"><span class="step-dot"><span class="step-num">${n}</span>${icon("check", 2.5)}</span><span class="step-name">${esc(name)}</span></li>`).join("");
    body.innerHTML = `<form id="public-book-form" class="booker" data-step="1" novalidate>
      <input type="hidden" name="slot" id="slot-input" value="">
      <ol class="stepper" aria-label="${esc(t("booking.steps"))}">${steps}</ol>
      <div class="booker-grid">
        <div class="booker-main">
          <fieldset class="step" data-step="1"><legend class="visually-hidden">${esc(t("booking.openTime"))}</legend>
            <p class="step-label">${esc(t("booking.pickDay"))}</p>
            <div class="strip-wrap"><div class="day-strip" id="day-strip">${strip}</div></div>
            <p class="step-label">${esc(t("booking.pickTime"))}</p>
            <div class="time-grid" id="time-grid"></div>
          </fieldset>
          <fieldset class="step" data-step="2" hidden><legend class="visually-hidden">${esc(t("booking.stepDetails"))}</legend>
            <div class="float-stack">${floatField({name: "name", text: t("enquiry.name"), art: "user", auto: "name", required: true})}${floatField({name: "email", text: t("auth.email"), type: "email", art: "mail", auto: "email", required: true})}${floatField({name: "phone", text: t("enquiry.phone"), type: "tel", art: "phone", auto: "tel"})}</div>
          </fieldset>
          <div class="step" data-step="3" hidden><p class="review-lead">${esc(t("booking.review"))}</p><dl class="review" id="review"></dl><div class="policy">${policies}</div></div>
          <div class="booking-success" id="booking-success" hidden></div>
          <p class="error" id="booking-error" role="alert"></p>
          <p id="booking-result" class="visually-hidden" role="status"></p>
        </div>
        <aside class="booker-summary">
          <p class="eyebrow">${esc(t("booking.summary"))}</p>
          <div class="summary-body" id="summary-body" aria-live="polite"></div>
          <div class="policy summary-policy">${policies}</div>
          <div class="booker-actions"><button class="button rim" type="button" id="booker-back" hidden>${icon("back")}<span>${esc(t("booking.back"))}</span></button><button class="button magic" type="button" id="booker-next"><span>${esc(t("booking.next"))}</span>${icon("arrow")}</button></div>
        </aside>
      </div>
    </form>`;
    const form = body.querySelector("#public-book-form");
    const grid = form.querySelector("#time-grid");
    const errorBox = form.querySelector("#booking-error");
    let step = 1;
    let picked = null;
    const pickedSlot = () => times.find((slot) => `${slot.class_id}|${slot.occurrence_date}` === picked);
    const whenText = (slot) => `${fmt(slot, {weekday: "long", day: "numeric", month: "long"})} · ${fmt(slot, {hour: "numeric", minute: "2-digit"}) || slot.start_time || ""}`;
    const paintSummary = () => {
      const slot = pickedSlot();
      form.querySelector("#summary-body").innerHTML = slot
        ? `<p class="summary-when">${esc(fmt(slot, {weekday: "short", day: "numeric", month: "short"}))}<b>${esc(fmt(slot, {hour: "numeric", minute: "2-digit"}) || slot.start_time || "")}</b></p><p class="summary-what">${esc(slot.title)}</p><p class="summary-left">${esc(slot.full ? t("booking.fullNote", {minutes: policy.waitlist_claim_minutes || 120}) : t("booking.openCount", {count: slot.remaining}))}</p>`
        : `<p class="summary-empty">${esc(t("booking.nothingPicked"))}</p>`;
    };
    const paintTimes = (date) => {
      const day = days.find((item) => item.date === date) || days[0];
      grid.innerHTML = day.slots.map((slot) => {
        const key = `${slot.class_id}|${slot.occurrence_date}`;
        const used = slot.capacity ? Math.max(0, Math.min(1, (slot.capacity - slot.remaining) / slot.capacity)) : 0;
        const seats = slot.full ? t("booking.fullJoin") : t("booking.openCount", {count: slot.remaining});
        return `<button type="button" class="time-chip${slot.full ? " is-full" : ""}" data-slot="${esc(key)}" aria-pressed="${key === picked}"><b>${esc(fmt(slot, {hour: "numeric", minute: "2-digit"}) || slot.start_time || "")}</b><span class="chip-title">${esc(slot.title)}</span><span class="seats"><i style="--fill:${used.toFixed(2)}"></i>${esc(seats)}</span></button>`;
      }).join("");
      grid.querySelectorAll(".time-chip").forEach((chip) => chip.addEventListener("click", () => {
        picked = chip.dataset.slot;
        form.querySelector("#slot-input").value = picked;
        grid.querySelectorAll(".time-chip").forEach((other) => other.setAttribute("aria-pressed", String(other === chip)));
        errorBox.textContent = "";
        paintSummary();
      }));
    };
    form.querySelectorAll(".day").forEach((button) => button.addEventListener("click", () => {
      form.querySelectorAll(".day").forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
      paintTimes(button.dataset.day);
      button.scrollIntoView({block: "nearest", inline: "nearest", behavior: "smooth"});
    }));
    const showStep = (next) => {
      step = next;
      form.dataset.step = String(step);
      form.querySelectorAll(".step").forEach((panel) => { panel.hidden = Number(panel.dataset.step) !== step; });
      form.querySelectorAll(".stepper li").forEach((item) => {
        const n = Number(item.dataset.n);
        item.dataset.state = n < step ? "done" : n === step ? "current" : "todo";
        if (n === step) item.setAttribute("aria-current", "step"); else item.removeAttribute("aria-current");
      });
      form.querySelector("#booker-back").hidden = step === 1;
      form.querySelector("#booker-next span").textContent = step === 3 ? (pickedSlot()?.full ? t("booking.joinWaitlist") : t("booking.book")) : t("booking.next");
      if (step === 3) {
        const slot = pickedSlot();
        const fields = new FormData(form);
        form.querySelector("#review").innerHTML = [[t("booking.openTime"), whenText(slot)], [label("session"), slot.title], [t("enquiry.name"), fields.get("name")], [t("auth.email"), fields.get("email")], [t("enquiry.phone"), fields.get("phone")]]
          .filter(([, value]) => value).map(([name, value]) => `<div><dt>${esc(name)}</dt><dd>${esc(value)}</dd></div>`).join("");
      }
      if (step === 2) form.querySelector('input[name="name"]').focus({preventScroll: true});
    };
    form.querySelector("#booker-back").addEventListener("click", () => showStep(step - 1));
    form.querySelector("#booker-next").addEventListener("click", () => {
      errorBox.textContent = "";
      if (step === 1) {
        if (!pickedSlot()) { errorBox.textContent = t("booking.nothingPicked"); return; }
        return showStep(2);
      }
      if (step === 2) {
        const inputs = [...form.querySelectorAll('[data-step="2"] .input')];
        const bad = inputs.find((input) => !input.checkValidity());
        if (bad) { bad.reportValidity(); return; }
        return showStep(3);
      }
      form.requestSubmit();
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const fields = new FormData(form);
      const [classId, occurrence] = String(fields.get("slot") || "").split("|");
      const next = form.querySelector("#booker-next");
      next.disabled = true;
      const joining = Boolean(pickedSlot()?.full);
      try {
        const result = await api(joining ? "/api/public/waitlist" : "/api/public/bookings", {method:"POST", body: JSON.stringify({class_id: Number(classId), occurrence_date: occurrence, name: fields.get("name"), email: fields.get("email"), phone: fields.get("phone") || ""})});
        const message = joining ? t("booking.waitJoined", {position: result.position, minutes: result.claim_minutes}) : t("booking.bookedLink", {delivery: result.delivery || ""});
        const manage = joining ? "" : (result.manage_url || `/manage#${encodeURIComponent(result.cancel_token)}`);
        form.querySelector("#booking-result").textContent = message;
        form.dataset.step = "done";
        form.querySelectorAll(".stepper li").forEach((item) => { item.dataset.state = "done"; item.removeAttribute("aria-current"); });
        form.querySelectorAll(".step").forEach((panel) => { panel.hidden = true; });
        const success = form.querySelector("#booking-success");
        success.hidden = false;
        const payDue = !joining && Number(result.deposit_due_cents || 0) > 0;
        const payAction = payDue && policy.stripe_enabled && result.cancel_token
          ? `<button class="button magic" type="button" id="pay-deposit-now">${icon("card")}<span>${esc(t("booking.payDeposit", {amount: money(result.deposit_due_cents)}))}</span></button>`
          : (payDue && result.payment_url ? `<a class="button magic" href="${esc(result.payment_url)}">${icon("card")}<span>${esc(t("booking.payDeposit", {amount: money(result.deposit_due_cents)}))}</span></a>` : "");
        success.innerHTML = `<div class="success-mark">${icon(joining ? "clock" : "check", 3)}${joining ? "" : confetti()}</div><h3>${esc(joining ? t("booking.waitTitle") : t("booking.successTitle"))}</h3><p>${esc(message)}</p><div class="row-actions">${payAction}${manage ? `<a class="button ${payAction ? "rim" : "magic"}" href="${esc(manage)}">${esc(t("guest.manageLink"))}</a>` : ""}<button class="button rim" type="button" id="book-another">${esc(t("booking.another"))}</button></div>`;
        success.querySelector("#pay-deposit-now")?.addEventListener("click", async (ev) => {
          const btn = ev.currentTarget;
          btn.disabled = true;
          try {
            const session = await api("/api/public/bookings/deposit-checkout", {method: "POST", body: JSON.stringify({token: result.cancel_token})});
            window.location.assign(session.url);
          } catch (err) {
            btn.disabled = false;
            errorBox.textContent = err.message;
          }
        });
        success.querySelector("#book-another").addEventListener("click", () => loadPublicBooking());
        success.scrollIntoView({block: "center", behavior: "smooth"});
      } catch (err) {
        next.disabled = false;
        errorBox.textContent = err.message;
      }
    });
    const firstOpen = times.find((slot) => !slot.full) || times[0];
    picked = `${firstOpen.class_id}|${firstOpen.occurrence_date}`;
    form.querySelector("#slot-input").value = picked;
    form.querySelectorAll(".day").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.day === firstOpen.occurrence_date)));
    paintTimes(firstOpen.occurrence_date);
    paintSummary();
    showStep(1);
    const heroNext = document.querySelector("#hero-next-slot");
    if (heroNext && firstOpen && !firstOpen.full) {
      const whenShort = `${fmt(firstOpen, {weekday: "short", day: "numeric", month: "short"})} · ${fmt(firstOpen, {hour: "numeric", minute: "2-digit"}) || firstOpen.start_time || ""}`;
      heroNext.innerHTML = `<span class="live-dot"></span><span class="next-open-text"><small>${esc(t("hero.nextOpen"))}</small><b>${esc(whenShort)} · ${esc(firstOpen.title)}</b></span>${icon("arrow")}`;
      heroNext.hidden = false;
      heroNext.onclick = () => {
        picked = `${firstOpen.class_id}|${firstOpen.occurrence_date}`;
        form.querySelector("#slot-input").value = picked;
        paintTimes(firstOpen.occurrence_date);
        paintSummary();
        showStep(2);
        box.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"});
      };
    }
  } catch (err) {
    copy.textContent = "";
    body.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

function setupView() {
  // Guess region from the browser so most owners only type their name, email and password.
  const guessZone = (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (_) { return ""; } })();
  const langTag = (navigator.language || "en-AU");
  const guessCountry = (langTag.split("-")[1] || state.config.country || "AU").toUpperCase().slice(0, 2);
  const CURRENCY = {AU: "AUD", NZ: "NZD", US: "USD", CA: "CAD", GB: "GBP", IE: "EUR", DE: "EUR", FR: "EUR", ES: "EUR", IT: "EUR", NL: "EUR", PT: "EUR", AT: "EUR", BE: "EUR", BR: "BRL", MX: "MXN", SG: "SGD", CN: "CNY", HK: "HKD", JP: "JPY", IN: "INR", ZA: "ZAR", CH: "CHF"};
  const country = /^[A-Z]{2}$/.test(guessCountry) ? guessCountry : (state.config.country || "AU");
  const currency = CURRENCY[country] || state.config.currency || "AUD";
  const zoneList = [...new Set([guessZone, ...(state.config.time_zones || [state.config.time_zone || "UTC"])].filter(Boolean))];
  const types = Object.keys(state.config.presets || {});
  const typeNames = {general: t("setup.type.general"), tutoring: t("setup.type.tutoring"), music: t("setup.type.music"), fitness: t("setup.type.fitness"), clinic: t("setup.type.clinic"), dance: t("setup.type.dance")};
  const typeCards = types.map((key, index) => `<label class="type-card"><input type="radio" name="business_type" value="${esc(key)}" ${index === 0 ? "checked" : ""}><span>${esc(typeNames[key] || key)}</span></label>`).join("");
  const locales = (state.config.locales || []).map((item) => `<option value="${esc(item.id)}" ${item.id === i18n.locale() ? "selected" : ""}>${esc(item.name)}</option>`).join("");
  const zones = zoneList.map((zone) => `<option value="${esc(zone)}" ${zone === guessZone ? "selected" : ""}>${esc(zone)}</option>`).join("");
  app.innerHTML = `<div class="first-run"><section class="portal-head"><div><p class="eyebrow">${esc(t("auth.firstRunEyebrow"))}</p><h1>${esc(t("auth.setupTitle"))}</h1><p class="section-intro">${esc(t("setup.lead"))}</p></div></section>
    <form id="setup-form" class="card setup-card" novalidate>
      <fieldset class="setup-set"><legend>${esc(t("auth.businessType"))}</legend><div class="type-grid">${typeCards}</div></fieldset>
      <fieldset class="setup-set two"><legend>${esc(t("setup.aboutYou"))}</legend>
        <label class="field">${esc(t("auth.businessName"))}<input class="input" name="business_name" required minlength="2" maxlength="80" autocomplete="organization"></label>
        <label class="field">${esc(t("auth.yourName"))}<input class="input" name="owner_name" required minlength="2" maxlength="80" autocomplete="name"></label>
        <label class="field">${esc(t("auth.email"))}<input class="input" name="owner_email" type="email" required autocomplete="email"></label>
        <label class="field">${esc(t("auth.password"))}<input class="input" name="owner_password" type="password" minlength="12" required autocomplete="new-password" aria-describedby="pw-hint"></label>
        <p class="micro wide" id="pw-hint">${esc(t("auth.passwordHint"))}</p></fieldset>
      <details class="setup-more"><summary>${icon("globe")}<span>${esc(t("setup.region", {zone: guessZone || "UTC", currency}))}</span></summary><div class="setup-set two">
        <label class="field">${esc(t("settings.locale"))}<select class="input" name="locale">${locales}</select></label>
        <label class="field">${esc(t("settings.timeZone"))}<select class="input" name="time_zone">${zones}</select></label>
        <label class="field">${esc(t("settings.country"))}<input class="input" name="country" maxlength="2" value="${esc(country)}" required autocomplete="country"></label>
        <label class="field">${esc(t("settings.currency"))}<input class="input" name="currency" maxlength="3" value="${esc(currency)}" required></label>
        <label class="field">${esc(t("settings.weekStart"))}<select class="input" name="week_start"><option value="1">${esc(t("settings.monday"))}</option><option value="0" ${country === "US" ? "selected" : ""}>${esc(t("settings.sunday"))}</option></select></label>
        <label class="field">${esc(t("settings.dateStyle"))}<select class="input" name="date_style"><option value="short">${esc(t("settings.styleShort"))}</option><option value="medium" selected>${esc(t("settings.styleMedium"))}</option><option value="long">${esc(t("settings.styleLong"))}</option></select></label>
        <label class="field">${esc(t("settings.taxLabel"))}<input class="input" name="tax_label" value="${esc(({AU: "GST", NZ: "GST", SG: "GST", GB: "VAT", IE: "VAT", DE: "MwSt.", FR: "TVA", ES: "IVA", PT: "IVA", BR: "ICMS", CA: "GST/HST", US: "Sales tax"})[country] || state.config.tax_label || "Tax")}" required></label>
      </div></details>
      <p class="error" id="setup-error" role="alert"></p>
      <div class="setup-actions"><button class="button magic lg" type="submit">${esc(t("auth.createOwner"))}${icon("arrow")}</button><p class="micro">${icon("shield")}<span>${esc(t("setup.next2fa"))}</span></p></div></form></div>`;
  document.querySelector("#setup-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    const bad = [...form.querySelectorAll(".input")].find((input) => !input.checkValidity());
    if (bad) { if (bad.closest("details")) bad.closest("details").open = true; bad.reportValidity(); return; }
    const button = form.querySelector('[type="submit"]');
    button.disabled = true;
    try {
      const body = Object.fromEntries(new FormData(form));
      body.week_start = Number(body.week_start);
      body.country = String(body.country).toUpperCase();
      body.currency = String(body.currency).toUpperCase();
      await api("/api/setup", {method:"POST", body: JSON.stringify(body)});
      state.config = await api("/api/public-config");
      applyBrand();
      state.view = "home";
      loginView(t("auth.created"));
    } catch (err) {
      button.disabled = false;
      document.querySelector("#setup-error").textContent = err.message;
    }
  });
}

const HUB_MAP = {
  people: ["people", "emails"],
  emails: ["people", "emails"],
  finance: ["finance", "refunds"],
  refunds: ["finance", "refunds"],
  treasury: ["treasury", "bank"],
  bank: ["treasury", "bank"],
  accounting: ["accounting", "expenses", "tax"],
  expenses: ["accounting", "expenses", "tax"],
  tax: ["accounting", "expenses", "tax"],
  roster: ["roster", "safety"],
  safety: ["roster", "safety"],
  settings: ["settings", "security"],
  security: ["settings", "security"],
};

const NAV_SECTIONS = () => [
  [t("nav.sectionDaily"), ["mfa", "guide", "home", "people", "enrolments", "schedule", "messages"]],
  [t("nav.treasury"), ["finance", "treasury", "accounting"]],
  [t("nav.sectionTeam"), ["roster", "timesheets", "staff", "safety"]],
  [t("nav.sectionBusiness"), ["brand", "settings", "security"]],
];
const OWNER_SIDEBAR_IDS = new Set([
  "mfa", "guide", "home", "people", "enrolments",
  "finance", "treasury", "accounting",
  "roster", "timesheets", "staff",
  "brand", "settings",
]);
const navCollapsed = () => document.body.classList.contains("nav-collapsed");
function setNavCollapsed(value) {
  document.body.classList.toggle("nav-collapsed", value);
  try { localStorage.setItem("kit-nav", value ? "collapsed" : "open"); } catch (_) { /* private mode */ }
  const button = app.querySelector("[data-collapse]");
  if (button) {
    const text = value ? t("nav.expand") : t("nav.collapse");
    button.setAttribute("aria-label", text);
    button.setAttribute("aria-expanded", String(!value));
    button.dataset.tip = text;
    button.querySelector(".menu-label").textContent = text;
  }
}
try { if (localStorage.getItem("kit-nav") === "collapsed") document.body.classList.add("nav-collapsed"); } catch (_) { /* private mode */ }

function shell(title, inner, actions = "") {
  const role = state.session.user.role;
  document.body.dataset.role = role;
  const items = navItems();
  const isOwnerMgr = role === "owner" || role === "manager";
  const sidebarItems = isOwnerMgr ? items.filter(([id]) => OWNER_SIDEBAR_IDS.has(id)) : items;
  const activeHub = isOwnerMgr && HUB_MAP[state.view] ? HUB_MAP[state.view][0] : state.view;
  const tabs = TAB_BAR[role] || TAB_BAR.family;
  const today = new Intl.DateTimeFormat(i18n.locale(), {dateStyle: "full", timeZone: activeZone()}).format(new Date());
  const DEPT_MAP = {
    home: "accounting",
    schedule: "bookings",
    bookings: "bookings",
    clients: "crm",
    messages: "crm",
    finance: "revenue",
    treasury: "banking",
    accounting: "accounting",
    roster: "payroll",
    timesheets: "payroll",
    staff: "payroll",
    brand: "ai",
    settings: "expenses",
    security: "risk",
  };
  const button = ([id, name]) => `<button type="button" data-view="${id}" data-dept="${DEPT_MAP[id] || "accounting"}" data-tip="${esc(name)}" ${tabs.includes(id) || sidebarItems.length === 1 ? "data-primary" : ""} aria-current="${activeHub === id ? "page" : "false"}">${icon(id)}<span class="menu-label">${esc(name)}</span></button>`;
  const groups = NAV_SECTIONS().map(([heading, ids], index) => {
    const found = sidebarItems.filter(([id]) => ids.includes(id));
    if (!found.length) return "";
    const name = role === "family" && index === 2 ? t("nav.sectionAccount") : heading;
    return `<div class="menu-group"><p class="menu-section">${esc(name)}</p>${found.map(button).join("")}</div>`;
  }).join("");
  const itemLabelMap = new Map(items);
  const hubIds = isOwnerMgr ? HUB_MAP[state.view] : null;
  const hubBar = hubIds && hubIds.length > 1
    ? `<nav class="hub-tabs" aria-label="${esc(title)}">${hubIds.filter((id) => itemLabelMap.has(id)).map((id) => `<button type="button" class="hub-tab" data-view="${id}" aria-current="${state.view === id ? "page" : "false"}">${icon(id)}<span>${esc(itemLabelMap.get(id))}</span></button>`).join("")}</nav>`
    : "";
  const more = items.length > 1 ? `<button type="button" data-more aria-haspopup="dialog">${icon("more")}<span class="menu-label">${esc(t("nav.more"))}</span></button>` : "";
  const collapseText = navCollapsed() ? t("nav.expand") : t("nav.collapse");
  const rightHead = actions ? `<div class="head-actions">${actions}</div>` : `<p class="today">${icon("schedule")}<span>${esc(today)}</span></p>`;
  const dateSub = actions ? `<p class="portal-date">${icon("schedule")}<span>${esc(today)}</span></p>` : "";
  const crumb = state.view !== "home" ? `<nav class="v11-crumb" aria-label="Breadcrumb"><button type="button" data-view="home">← ${esc(t("nav.home"))}</button><span aria-hidden="true">/</span><span>${esc(title)}</span></nav>` : "";
  try {
    const rec = JSON.parse(localStorage.getItem("kit-recent-views") || "[]").filter((v) => v && v !== state.view);
    rec.unshift(state.view);
    localStorage.setItem("kit-recent-views", JSON.stringify(rec.slice(0, 6)));
  } catch (_) {}
  return `<div class="workspace"><nav class="menu" aria-label="${esc(t("nav.label"))}"><div class="menu-scroll">${groups}</div>${more}<button type="button" class="menu-collapse" data-collapse data-tip="${esc(collapseText)}" aria-label="${esc(collapseText)}" aria-expanded="${!navCollapsed()}">${icon("panel")}<span class="menu-label">${esc(collapseText)}</span></button></nav><section aria-labelledby="view-title">${crumb}<div class="portal-head"><div><p class="eyebrow">${esc(label(role === "family" ? "family" : role))}</p><h1 id="view-title">${esc(title)}</h1>${dateSub}</div>${rightHead}</div>${hubBar}<div class="view-body">${inner}</div></section></div>`;
}


/** Small status message that floats over the page; replaces window.alert. */
function toast(text, tone = "") {
  let host = document.querySelector("#toasts");
  if (!host) { host = document.createElement("div"); host.id = "toasts"; host.setAttribute("role", "status"); host.setAttribute("aria-live", "polite"); document.body.appendChild(host); }
  const item = document.createElement("div");
  item.className = `toast ${tone}`;
  item.innerHTML = `<i aria-hidden="true">${icon(tone === "bad" ? "alert" : tone === "good" ? "check" : "bell")}</i><span>${esc(text)}</span>`;
  host.appendChild(item);
  requestAnimationFrame(() => item.classList.add("show"));
  setTimeout(() => { item.classList.remove("show"); setTimeout(() => item.remove(), 300); }, tone === "bad" ? 5200 : 3200);
}

/** Click a column header to sort. Uses data-sort when present, else the cell text; numbers sort as numbers. */
function sortableTables() {
  app.querySelectorAll("table.table").forEach((table) => {
    const body = table.tBodies[0];
    if (!body || body.rows.length < 2 || body.querySelector("td[colspan]")) return;
    [...table.querySelectorAll("thead th")].forEach((th, index) => {
      const text = th.textContent.trim();
      if (!text || th.querySelector(".visually-hidden") || th.dataset.sortReady) return;
      th.dataset.sortReady = "1";
      th.setAttribute("aria-sort", "none");
      th.innerHTML = `<button type="button" class="th-sort">${th.innerHTML}<span class="sort-mark" aria-hidden="true"></span></button>`;
      th.querySelector("button").addEventListener("click", () => {
        const dir = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
        table.querySelectorAll("thead th").forEach((other) => other.setAttribute("aria-sort", "none"));
        th.setAttribute("aria-sort", dir);
        const key = (row) => { const cell = row.cells[index]; const raw = cell?.dataset.sort ?? cell?.textContent.trim() ?? ""; const num = Number(raw); return raw !== "" && !Number.isNaN(num) ? num : raw.toLowerCase(); };
        const rows = [...body.rows].sort((a, b) => { const x = key(a), y = key(b); const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), i18n.locale(), {numeric: true}); return dir === "ascending" ? order : -order; });
        rows.forEach((row) => body.appendChild(row));
      });
    });
  });
}

/** Show the browser's own (translated) validation message under a field once someone has tried to submit. */
function enhanceForms() {
  app.querySelectorAll("form").forEach((form) => {
    if (form.dataset.enhanced) return;
    form.dataset.enhanced = "1";
    form.setAttribute("novalidate", "");
    form.addEventListener("submit", (event) => {
      form.classList.add("was-validated");
      form.querySelectorAll(".field-error").forEach((node) => node.remove());
      const bad = [...form.querySelectorAll("input, select, textarea")].filter((field) => !field.checkValidity());
      if (!bad.length) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      bad.forEach((field) => { field.setAttribute("aria-invalid", "true"); const note = document.createElement("span"); note.className = "field-error"; note.textContent = field.validationMessage; (field.closest(".field, .float") || field).insertAdjacentElement("beforeend", note); });
      bad[0].focus();
    }, true);
    form.addEventListener("input", (event) => { if (event.target.checkValidity?.()) { event.target.removeAttribute("aria-invalid"); event.target.closest(".field, .float")?.querySelector(".field-error")?.remove(); } });
  });
}

/** Settings is long: give it a sticky section list (tabs on phones) that jumps to each panel. */
function settingsTabs() {
  const body = app.querySelector(".view-body");
  if (!body || body.querySelector(".settings-tabs")) return;
  const panels = [...body.querySelectorAll(":scope > .panel, :scope > section.panel, :scope > form.panel, :scope > .card")].filter((panel) => panel.querySelector("h2"));
  if (panels.length < 3) return;
  const links = panels.map((panel, index) => {
    panel.id ||= `set-${index}`;
    return `<button type="button" data-jump="${panel.id}" aria-current="${index === 0}">${esc(panel.querySelector("h2").textContent.trim())}</button>`;
  }).join("");
  const wrap = document.createElement("div");
  wrap.className = "settings-panels";
  panels[0].before(wrap);
  [...body.children].filter((node) => node !== wrap && !node.matches(".settings-tabs")).forEach((node) => wrap.appendChild(node));
  wrap.insertAdjacentHTML("beforebegin", `<nav class="settings-tabs" aria-label="${esc(t("settings.sections"))}">${links}</nav>`);
  body.classList.add("settings-layout");
  const tabs = body.querySelectorAll("[data-jump]");
  tabs.forEach((tab) => tab.addEventListener("click", () => {
    const target = document.getElementById(tab.dataset.jump);
    window.scrollTo({top: target.getBoundingClientRect().top + window.scrollY - 88, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
    tabs.forEach((other) => other.setAttribute("aria-current", String(other === tab)));
  }));
  if ("IntersectionObserver" in window) {
    const spy = new IntersectionObserver((entries) => entries.forEach((entry) => { if (entry.isIntersecting) tabs.forEach((tab) => tab.setAttribute("aria-current", String(tab.dataset.jump === entry.target.id))); }), {rootMargin: "-30% 0px -60% 0px"});
    panels.forEach((panel) => spy.observe(panel));
  }
}

/** Friendly failure card with a retry, used when a page cannot load. */
function errorState(err) {
  return `<section class="card state-card"><div class="state-art bad">${icon("alert")}</div><h2>${esc(t("state.errorTitle"))}</h2><p>${esc(err?.message || t("state.errorBody"))}</p><button class="button magic" type="button" data-retry>${esc(t("state.retry"))}</button></section>`;
}

/** Give every table cell its column name so phones can show rows as cards. */
function stackTables() {
  app.querySelectorAll("table.table").forEach((table) => {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    table.classList.add("stacked");
    if (!heads.length) { table.classList.add("plain"); return; }
    table.querySelectorAll("tbody tr").forEach((row) => [...row.children].forEach((cell, index) => { if (heads[index] && !cell.hasAttribute("colspan")) cell.dataset.label = heads[index]; }));
  });
}

async function render() {
  fillLocales();
  document.querySelector("#sign-out").hidden = !state.session;
  if (!state.session) state.lastView = null;
  if (!state.session) {
    if (state.config.needs_setup && state.view === "setup") return setupView();
    return loginView();
  }
  if (state.session.next && state.session.next !== "ready") return auth.flowView();
  if (state.recoveryCodes) return auth.flowView();
  const role = state.session.user?.role;
  if ((role === "owner" || role === "manager") && state.onboarding === undefined && !state.config.demo) {
    state.onboarding = null;
    try {
      const status = await onboard.load();
      // A brand-new portal opens on the setup guide once; after that it lives in the menu until finished.
      if (!status.finished && status.done <= 2 && state.view === "home") state.view = "guide";
    } catch (_) { state.onboarding = null; }
  }
  const section = app.querySelector('section[aria-labelledby="view-title"] .view-body');
  const changed = state.lastView !== state.view;
  await brandKit().ready();
  let wait = null;
  if (section && changed) {
    app.querySelectorAll(".menu [data-view]").forEach((button) => button.setAttribute("aria-current", button.dataset.view === state.view ? "page" : "false"));
    wait = setTimeout(() => { section.innerHTML = skeleton(); }, 140);
  }
  const views = {home: homeView, people: peopleView, schedule: scheduleView, enrolments: enrolmentView, credits: creditsView, intake: intakeView, messages: messageView, staff: staffView, roster: rosterView, timesheets: timesheetsView, attendance: timesheetsView, emails: emailsView, notes: notesView, safety: safetyView, log: logView, notices: noticeView, finance: financeView, refunds: refundsView, treasury: treasuryView, accounting: accountingView, security: securityView, settings: settingsView, audit: auditView, enquiries: enquiryInbox, guide: () => onboard.view(), ...demand().views, ...brandKit().views};
  try {
    await (views[state.view] || homeView)();
  } catch (err) {
    if (!state.session) return render();
    app.innerHTML = shell(t("state.errorTitle"), errorState(err));
    app.querySelector("[data-retry]")?.addEventListener("click", () => render());
  } finally {
    clearTimeout(wait);
  }
  stackTables();
  sortableTables();
  enhanceForms();
  if (state.view === "settings") settingsTabs();
  if (changed) app.querySelector(".view-body")?.classList.add("view-enter");
  app.querySelectorAll(".bento > *").forEach((node, index) => node.style.setProperty("--stagger", String(index)));
  bindCharts(app);
  animateNumbers(app, {money, number: numberFormat});
  bindSpotlights(app);
  state.lastView = state.view;
  app.querySelectorAll("[data-view]").forEach((button) => {
    button.addEventListener("click", () => go(button.dataset.view));
    if (button.getAttribute("role") === "button") {
      button.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); go(button.dataset.view); }
      });
    }
  });
  app.querySelector("[data-more]")?.addEventListener("click", () => palette.open());
  app.querySelector("[data-collapse]")?.addEventListener("click", () => setNavCollapsed(!navCollapsed()));
  if (state.view !== "home") refreshNotify();
}

const METRIC_ICONS = ["wallet", "alert", "trend", "people", "schedule", "finance", "notices", "enquiries"];
function metricCard(item, index, extra = "", targetView = "", sub = "") {
  if (!item) return "";
  const isMoney = item.kind === "money";
  const value = isMoney ? money(item.value) : numberFormat(item.value);
  const art = item.alert ? "alert" : (item.icon || METRIC_ICONS[index] || "sparkle");
  const attrs = targetView ? ` data-view="${esc(targetView)}" tabindex="0" role="button"` : "";
  const linkArrow = targetView ? `<span class="metric-arrow" aria-hidden="true">${icon("arrow")}</span>` : "";
  const subHtml = sub ? `<p class="metric-sub ${item.alert ? "is-alert" : ""}">${esc(sub)}</p>` : "";
  const miniBars = [
    [35, 52, 44, 68, 58, 82, 74, 94],
    [48, 40, 62, 54, 76, 68, 86, 78],
    [28, 46, 58, 50, 72, 84, 78, 96],
    [42, 56, 48, 64, 70, 62, 88, 92],
  ];
  const bars = miniBars[index % miniBars.length];
  const barTone = item.alert ? "var(--danger)" : (index % 2 === 0 ? "var(--primary)" : "var(--accent)");
  const miniSvg = !item.trend && Number(item.value) > 0 ? `<svg class="kpi-spark" viewBox="0 0 120 28" preserveAspectRatio="none" aria-hidden="true">${bars.map((h, i) => `<rect x="${i * 15 + 2}" y="${28 - Math.round(h * 0.26)}" width="10" height="${Math.round(h * 0.26)}" rx="3" fill="${barTone}" opacity="${(0.28 + i * 0.09).toFixed(2)}"/>`).join("")}</svg>` : "";
  return `<article class="metric ${isMoney ? "money" : ""} ${item.alert ? "alert" : ""} ${targetView ? "is-link" : ""} ${extra}"${attrs}><div class="metric-top"><i class="metric-icon">${icon(art)}</i><span>${esc(item.label)}</span>${linkArrow}</div><strong class="metric-value" data-count-to="${Number(item.value) || 0}" data-count-kind="${isMoney ? "money" : "number"}">${esc(value)}</strong>${subHtml}${item.trend ? sparkline(item.trend, esc(t("home.revenueTrend"))) : miniSvg}</article>`;
}

function greetingFor(name) {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return t("home.morning", {name});
  if (hour >= 12 && hour < 18) return t("home.afternoon", {name});
  if (hour >= 18) return t("home.evening", {name});
  return t("home.hello", {name});
}

function revenuePanel(weeks, month, range = 12) {
  if (!weeks?.length) return "";
  const shown = range === 4 && weeks.length > 4 ? weeks.slice(-4) : weeks;
  const values = shown.map((week) => week.cents);
  const total = values.reduce((sum, value) => sum + value, 0);
  const allValues = weeks.map((week) => week.cents);
  const half = Math.max(1, Math.floor(allValues.length / 3));
  const recent = allValues.slice(-half).reduce((sum, value) => sum + value, 0);
  const before = allValues.slice(-half * 2, -half).reduce((sum, value) => sum + value, 0);
  const change = before ? Math.round(((recent - before) / before) * 100) : null;
  const short = new Intl.DateTimeFormat(i18n.locale(), {day: "numeric", month: "short", timeZone: "UTC"});
  const labels = shown.map((week) => { const [y, m, d] = week.start.split("-").map(Number); return esc(short.format(new Date(Date.UTC(y, m - 1, d)))); });
  const delta = change === null ? "" : `<span class="delta ${change < 0 ? "down" : ""}">${icon("trend", 2)}${change < 0 ? "−" : "+"}${esc(new Intl.NumberFormat(i18n.locale(), {maximumFractionDigits: 0}).format(Math.abs(change)))}%</span><span class="micro">${esc(t("home.trendVs", {weeks: half}))}</span>`;
  const side = month ? `<div class="hero-side"><span>${esc(month.label)}</span><b data-count-to="${Number(month.value) || 0}" data-count-kind="money">${esc(money(month.value))}</b></div>` : "";
  const maxVal = Math.max(...values, 0);
  const compactMoney = (cents) => new Intl.NumberFormat(i18n.locale(), {style: "currency", currency: state.config?.currency || "AUD", maximumFractionDigits: 0}).format(cents / 100);
  const yTicks = [compactMoney(maxVal), compactMoney(Math.round(maxVal / 2)), compactMoney(0)];
  const switcher = weeks.length > 4
    ? `<div class="range-toggle" role="group" aria-label="${esc(t("home.revenueTrend"))}"><button type="button" data-chart-range="4" aria-pressed="${range === 4}">${esc(t("home.range4w"))}</button><button type="button" data-chart-range="12" aria-pressed="${range !== 4}">${esc(t("home.range12w"))}</button></div>`
    : "";
  return `<section class="card b-hero trend-card" id="revenue-card" aria-labelledby="trend-title"><div class="trend-head"><div><p class="eyebrow">${esc(t("home.revenueTrend"))}</p><h2 id="trend-title" class="visually-hidden">${esc(t("home.revenueTrend"))}</h2><p class="trend-total" data-count-to="${total}" data-count-kind="money">${esc(money(total))}</p><p class="trend-delta">${delta}</p></div><div class="trend-controls">${switcher}${side}</div></div>${areaChart(values, labels, esc(t("home.revenueTrend")), values.map((v) => money(v)), yTicks)}</section>`;
}

/** Up next: the coming open times with who is enrolled, as a timeline. */
function upNextPanel(times, enrolments, cls = "") {
  const zone = activeZone();
  const fmt = (slot, opts) => new Intl.DateTimeFormat(i18n.locale(), {...opts, timeZone: zone}).format(new Date(slot.starts_at));
  const byClass = {};
  enrolments.filter((row) => row.status === "confirmed").forEach((row) => {
    (byClass[row.class_id] ||= []).push({initials: initials(row.first_name, row.last_name), name: `${row.first_name || ""} ${row.last_name || ""}`.trim(), tone: (Number(row.participant_id) || 0) % 6});
  });
  const rows = [...times].filter((slot) => slot.starts_at).sort((a, b) => String(a.starts_at).localeCompare(String(b.starts_at))).slice(0, 5).map((slot, index) => {
    const cap = Number(slot.capacity) || 0;
    const booked = Math.max(0, cap - (Number(slot.remaining) || 0));
    const fillPct = cap ? Math.min(100, Math.round((booked / cap) * 100)) : 0;
    return `<li class="tl-item ${index === 0 ? "next" : ""}"><time datetime="${esc(slot.starts_at)}"><b>${esc(fmt(slot, {hour: "numeric", minute: "2-digit"}))}</b><small>${esc(fmt(slot, {weekday: "short", day: "numeric"}))}</small></time><span class="tl-dot" aria-hidden="true"></span><div class="tl-body"><b>${esc(slot.title)}</b><span class="micro">${esc(t("home.booked", {count: booked}))} · ${slot.full ? `<span class="full-tag">${esc(t("home.fullSession"))}</span>` : esc(t("booking.openCount", {count: slot.remaining}))}</span>${cap ? `<span class="tl-bar" aria-hidden="true"><i style="width:${fillPct}%"></i></span>` : ""}</div>${avatarStack(byClass[slot.class_id] || [], esc)}</li>`;
  }).join("");
  return `<section class="card b-next ${cls}" aria-labelledby="next-title"><div class="card-head"><h2 id="next-title"><span class="card-icon">${icon("clock")}</span>${esc(t("home.upNext"))}</h2><button class="button ghost" type="button" data-view="schedule">${esc(t("nav.schedule"))}${icon("arrow")}</button></div>${rows ? `<ol class="timeline">${rows}</ol>` : empty("booking.none")}</section>`;
}

function shortcutsPanel(items, cls = "") {
  return `<section class="card b-actions ${cls}" aria-labelledby="shortcut-title"><div class="card-head"><h2 id="shortcut-title"><span class="card-icon">${icon("bolt")}</span>${esc(t("home.shortcuts"))}</h2></div><div class="shortcut-grid">${items.map(([view, name]) => `<button class="shortcut" type="button" data-view="${view}"><span class="shortcut-icon">${icon(view)}</span><span>${esc(name)}</span></button>`).join("")}</div></section>`;
}

async function homeView() {
  const me = state.session.user;
  const isMgr = me.role === "owner" || me.role === "manager";
  const basis = state.acctBasis === "accrual" ? "accrual" : "cash";
  const [data, open, enrolled, analytics] = await Promise.all([
    api("/api/dashboard"),
    api("/api/open-times?include_full=true").catch(() => ({times: []})),
    api("/api/enrolments").catch(() => ({enrolments: []})),
    isMgr ? api(`/api/analytics/overview?basis=${basis}`).catch(() => null) : Promise.resolve(null),
  ]);
  noteMetrics(data.metrics);
  let alerts = "";
  if (me.role === "family") {
    try {
      const [packs, intake] = await Promise.all([api("/api/credit-packs"), api("/api/intake")]);
      const low = packs.packs.filter((pack) => pack.low && pack.status !== "void");
      if (low.length) alerts += `<p class="warn">${low.map((pack) => esc(t("credits.remaining", {count: pack.sessions_remaining, session: new Intl.PluralRules(i18n.locale()).select(pack.sessions_remaining) === "one" ? label("session") : label("session_plural"), name: pack.name}))).join(". ")}</p>`;
      if (intake.required && !intake.submitted) alerts += `<p class="warn">${esc(t("home.intakeRequired"))}</p>`;
    } catch (_) { /* home still renders when a side panel is unavailable */ }
  }
  const m = data.metrics;
  const card = (art, title, body, action = "", cls = "") => `<article class="card ${cls}"><h3><span class="card-icon">${icon(art)}</span>${esc(title)}</h3><p>${esc(body)}</p>${action}</article>`;
  let bento;
  let headActions = "";
  if (isMgr) {
    const range = state.chartRange || 12;
    const bizName = state.config?.business_name || t("nav.home");
    const ak = analytics?.kpis || {};
    const taxName = analytics?.tax_name || "GST";
    const fy = state.selectedFY || "FY 2026-27";
    const deptFocus = state.deptFocus || "all";
    const scenKey = state.scenarioKey || "base";
    const asOfLabel = analytics?.as_of ? new Date(analytics.as_of).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}) : "Live";
    const execHero = `<section class="exec-hero">
      <div class="exec-hero-copy">
        <span class="exec-hero-pill"><span class="exec-hero-dot" aria-hidden="true"></span>${esc(t("nav.home"))} · Command Centre · As of ${esc(asOfLabel)}</span>
        <h2>${esc(bizName)}</h2>
        <p>${esc(t("home.bookingsTitle"))} · ${esc(numberFormat(ak.active_clients ?? m[3]?.value ?? 0))} ${esc(label("participant_plural"))} · ${esc(numberFormat(ak.upcoming_bookings ?? 0))} upcoming</p>
        <div class="cmd-bar">
          <select class="cmd-fy-select" id="cmd-fy-select" aria-label="Financial Year">
            <option value="FY 2026-27"${fy === "FY 2026-27" ? " selected" : ""}>FY 2026–27</option>
            <option value="FY 2025-26"${fy === "FY 2025-26" ? " selected" : ""}>FY 2025–26</option>
            <option value="All Time"${fy === "All Time" ? " selected" : ""}>All Time</option>
          </select>
          <div class="basis-toggle" role="group" aria-label="Accounting basis">
            <button type="button" data-acct-basis="cash" aria-pressed="${basis === "cash"}">Cash</button>
            <button type="button" data-acct-basis="accrual" aria-pressed="${basis === "accrual"}">Accrual</button>
          </div>
          <button type="button" class="button secondary small" id="cmd-open-copilot" style="border-color:rgba(124,58,237,.45);color:var(--dept-ai)">Ask AI Copilot</button>
          <button type="button" class="button ghost small" id="cmd-reset-dnd" title="Reset widget order">Reset Layout</button>
        </div>
        <div class="dept-filter-bar" role="group" aria-label="Department dashboard focus">
          <button type="button" class="chip" data-dept-focus="all" aria-pressed="${deptFocus === "all"}">All Departments</button>
          <button type="button" class="chip" data-dept-focus="finance" aria-pressed="${deptFocus === "finance"}">Finance &amp; Accounting</button>
          <button type="button" class="chip" data-dept-focus="sales" aria-pressed="${deptFocus === "sales"}">Sales &amp; CRM</button>
          <button type="button" class="chip" data-dept-focus="ops" aria-pressed="${deptFocus === "ops"}">Operations &amp; Team</button>
        </div>
      </div>
      <div class="exec-hero-stats">
        <div class="exec-hero-stat"><span>Paid Revenue</span><strong>${esc(money(ak.revenue_cents ?? m[2]?.value ?? 0))}</strong></div>
        <div class="exec-hero-stat"><span>Net Profit</span><strong>${esc(money(ak.net_profit_cents ?? 0))}</strong></div>
        <div class="exec-hero-stat"><span>Health Score</span><strong>${esc(String(analytics?.health?.score ?? 100))}/100</strong></div>
      </div>
    </section>`;
    const deptKpi = (dept, view, ico, lbl, val, sub) => `<button type="button" class="metric" data-dept="${dept}" data-view="${view}">
      <div class="kpi-top"><span class="kpi-label">${esc(lbl)}</span><span class="kpi-icon">${icon(ico)}</span></div>
      <strong class="kpi-val">${esc(val)}</strong>
      <span class="kpi-sub">${esc(sub)}</span>
    </button>`;
    const kpiStrip = `<div class="kpi-strip">
      ${deptKpi("revenue", "finance", "finance", "Total Revenue", money(ak.revenue_cents ?? m[2]?.value ?? 0), m[0]?.value ? t("home.kpiOpenInvoices") : t("home.kpiAllClear"))}
      ${deptKpi("accounting", "accounting", "sparkle", "Net Profit", money(ak.net_profit_cents ?? 0), `Expenses: ${money(ak.expenses_cents ?? 0)}`)}
      ${deptKpi("banking", "treasury", "wallet", "Bank Balance", money(ak.bank_balance_cents ?? 0), `30d est: ${money(ak.forecast_30d_net_cents ?? 0)}`)}
      ${deptKpi(ak.overdue_count ? "risk" : "expenses", "finance", "alert", "Receivables / Overdue", money(ak.open_ar_cents ?? m[0]?.value ?? 0), ak.overdue_count ? `${ak.overdue_count} · ${t("home.kpiNeedsAction")}` : t("home.kpiAllClear"))}
      ${deptKpi("expenses", "accounting", "receipt", `Est. ${taxName} & Bills`, money(ak.est_tax_cents ?? 0), m[7]?.value ? `${m[7].value} · ${t("home.kpiNeedsReply")}` : `Unpaid bills: ${money(ak.open_ap_cents ?? 0)}`)}
      ${deptKpi("crm", "people", "people", "Active Clients", numberFormat(ak.active_clients ?? m[3]?.value ?? 0), t("home.kpiActiveRoster"))}
    </div>`;

    // Real 6-Month Revenue vs Expenses SVG chart (zero fabricated data, fill-only rects)
    const months = analytics?.months || [];
    const maxVal = Math.max(100, ...months.flatMap((x) => [x.revenue_cents, x.expense_cents]));
    const barSvg = months.length ? `<svg class="viz-bars-svg" viewBox="0 0 420 175" role="img" aria-label="Monthly Revenue vs Expenses">${months.map((mo, i) => {
      const gx = 16 + i * 66;
      const rh = Math.max(4, Math.round((mo.revenue_cents / maxVal) * 124));
      const eh = Math.max(4, Math.round((mo.expense_cents / maxVal) * 124));
      return `<g>
        <rect class="viz-bar-rect" x="${gx}" y="${142 - rh}" width="22" height="${rh}" rx="4" fill="#10b981"><title>${esc(mo.label)} Revenue: ${esc(money(mo.revenue_cents))}</title></rect>
        <rect class="viz-bar-rect" x="${gx + 26}" y="${142 - eh}" width="22" height="${eh}" rx="4" fill="#f59e0b"><title>${esc(mo.label)} Expenses: ${esc(money(mo.expense_cents))}</title></rect>
        <text x="${gx + 24}" y="162" text-anchor="middle" fill="currentColor" opacity="0.68" font-size="11" font-weight="600">${esc(mo.label)}</text>
      </g>`;
    }).join("")}</svg>` : `<p class="muted">No historical transactions recorded yet.</p>`;

    // Real Expense Category Breakdown Donut (conic-gradient ring)
    const cats = analytics?.categories || [];
    const catColors = ["#2563eb", "#10b981", "#f59e0b", "#7c3aed", "#06b6d4", "#e11d48"];
    const catTotal = cats.reduce((s, c) => s + (c.total_cents || 0), 0);
    let accPct = 0;
    const stops = cats.map((c, idx) => {
      const p = catTotal > 0 ? (c.total_cents / catTotal) * 100 : 0;
      const s = `${catColors[idx % catColors.length]} ${accPct.toFixed(1)}% ${(accPct + p).toFixed(1)}%`;
      accPct += p;
      return s;
    }).join(", ");
    const donutBg = catTotal > 0 ? `conic-gradient(${stops})` : "conic-gradient(var(--v8-line-strong) 0% 100%)";
    const donutHtml = `<div class="viz-donut-wrap">
      <div class="viz-donut-ring" style="background:${donutBg}">
        <div class="viz-donut-hole">
          <span class="muted" style="font-size:10px">Expenses</span>
          <strong style="font-size:13px">${esc(money(catTotal))}</strong>
        </div>
      </div>
      <div class="viz-donut-list">${cats.length ? cats.map((c, idx) => `<div class="viz-donut-row"><span><i class="viz-dot" style="background:${catColors[idx % catColors.length]}"></i>${esc(c.category)}</span><strong>${esc(money(c.total_cents))}</strong></div>`).join("") : `<p class="muted" style="font-size:12.5px">Record expenses to see real category distribution.</p>`}</div>
    </div>`;

    const vizSection = `<div class="viz-grid">
      <article class="viz-card">
        <div class="viz-head">
          <div><h3 style="margin:0;font-size:15px">Revenue vs Expenses (${basis === "accrual" ? "Accrual" : "Cash"} · 6 Months)</h3><span class="muted" style="font-size:12px">Historical ledger data · hover bars for totals</span></div>
          <div class="row" style="gap:8px;align-items:center">
            <div class="viz-legend"><span><i class="viz-dot" style="background:#10b981"></i>Revenue</span><span><i class="viz-dot" style="background:#f59e0b"></i>Expenses</span></div>
            <a class="button ghost small" href="/api/analytics/export.csv?basis=${basis}" download>Export CSV</a>
          </div>
        </div>
        ${barSvg}
      </article>
      <article class="viz-card">
        <div class="viz-head">
          <div><h3 style="margin:0;font-size:15px">Expense Breakdown</h3><span class="muted" style="font-size:12px">Real recorded categories</span></div>
          <button type="button" class="button ghost small" data-view="accounting">Details →</button>
        </div>
        ${donutHtml}
      </article>
    </div>`;

    const health = analytics?.health || {score: 85, grade: "Strong", breakdown: []};
    const hColor = health.score >= 85 ? "#10b981" : (health.score >= 65 ? "#2563eb" : "#f59e0b");
    const hRingBg = `conic-gradient(${hColor} 0% ${health.score}%, var(--v8-surface-3) ${health.score}% 100%)`;
    const scenarios = analytics?.scenarios || {};
    const activeScen = scenarios[scenKey] || scenarios.base || {label: "Base Case", net_30d_cents: 0, net_90d_cents: 0};
    const aQueue = analytics?.action_queue || [];
    const intelSection = `<div class="v11-intel-grid">
      <article class="viz-card">
        <div class="viz-head"><div><h3 style="margin:0;font-size:15px">Financial Health</h3><span class="muted" style="font-size:12px">Deterministic ledger score</span></div><span class="tag">${esc(health.grade)}</span></div>
        <div class="health-ring-wrap">
          <div class="health-ring" style="background:${hRingBg}"><div class="health-ring-inner"><strong style="font-size:18px">${esc(String(health.score))}</strong><span class="muted" style="font-size:10px">/ 100</span></div></div>
          <div class="health-bars">${(health.breakdown || []).map((b) => `<div class="health-bar-row"><div style="display:flex;justify-content:space-between"><span>${esc(b.label)}</span><strong>${b.score}/${b.max}</strong></div><div class="health-bar-track"><div class="health-bar-fill" style="width:${Math.round((b.score / Math.max(1, b.max)) * 100)}%"></div></div></div>`).join("")}</div>
        </div>
      </article>
      <article class="viz-card">
        <div class="viz-head"><div><h3 style="margin:0;font-size:15px">Cash-Flow Scenario Planner</h3><span class="muted" style="font-size:12px">Projection estimate · not guaranteed</span></div></div>
        <div class="scenario-tabs" role="group" aria-label="Cash flow scenario">
          <button type="button" data-scen="conservative" aria-pressed="${scenKey === "conservative"}">Conservative</button>
          <button type="button" data-scen="base" aria-pressed="${scenKey === "base"}">Base Case</button>
          <button type="button" data-scen="growth" aria-pressed="${scenKey === "growth"}">Growth</button>
        </div>
        <div class="scenario-nums">
          <div class="scenario-box"><span class="micro">30-Day Est.</span><strong style="display:block;font-size:16px;margin-top:4px">${esc(money(activeScen.net_30d_cents || 0))}</strong></div>
          <div class="scenario-box"><span class="micro">90-Day Est.</span><strong style="display:block;font-size:16px;margin-top:4px">${esc(money(activeScen.net_90d_cents || 0))}</strong></div>
        </div>
        <p class="micro" style="margin:8px 0 0">${esc(activeScen.label)}</p>
      </article>
      <article class="viz-card">
        <div class="viz-head"><div><h3 style="margin:0;font-size:15px">Prioritised Action Queue</h3><span class="muted" style="font-size:12px">Live tasks &amp; approvals</span></div><span class="count">${aQueue.length}</span></div>
        <div class="action-q-list">${aQueue.length ? aQueue.slice(0, 4).map((q) => `<button type="button" class="action-q-item" data-sev="${esc(q.severity)}" data-view="${esc(q.view)}"><div><strong style="display:block;font-size:12.5px">${esc(q.title)}</strong><span class="micro">${esc(q.detail)}</span></div><span class="micro">→</span></button>`).join("") : `<p class="micro">All clear — zero overdue items or alerts.</p>`}</div>
      </article>
    </div>`;

    const stats = [[m[4], "schedule"], [m[5], "finance"], [m[6], "notices"], [m[8], "refunds"]].map(([item, art]) => item ? `<div class="mini-stat"><i>${icon(art)}</i><span>${esc(item.label)}</span><b>${esc(numberFormat(item.value))}</b></div>` : "").join("");
    const mainStage = `<div class="dash-main">${revenuePanel(data.revenue_weeks, m[2], range)}${upNextPanel(open.times, enrolled.enrolments)}</div>`;
    const bottomStage = `<div class="dash-bottom"><section class="card b-stats" aria-label="${esc(t("home.bookingsTitle"))}"><div class="card-head"><h2><span class="card-icon">${icon("sparkle")}</span>${esc(t("home.bookingsTitle"))}</h2></div><div class="stats-grid">${stats}</div></section>${shortcutsPanel([["treasury", t("nav.treasury")], ["finance", t("nav.invoices")], ["accounting", t("nav.accounting")], ["enrolments", t("nav.bookings")], ["timesheets", t("nav.timesheets")], ["settings", t("nav.settings")]])}</div>`;
    const widgetMap = {
      kpi: ["Key Financial Metrics", kpiStrip],
      intel: ["Financial Health, Scenarios & Action Queue", intelSection],
      viz: ["Financial Visualisations", vizSection],
      main: ["Weekly Revenue & Upcoming", mainStage],
      bottom: ["Operations & Quick Shortcuts", bottomStage],
    };
    const deptPresets = {
      all: ["kpi", "intel", "viz", "main", "bottom"],
      finance: ["kpi", "intel", "viz"],
      sales: ["kpi", "main", "bottom"],
      ops: ["intel", "main", "bottom"],
    };
    let widgetOrder = deptPresets[deptFocus] || deptPresets.all;
    if (deptFocus === "all") {
      try {
        const saved = JSON.parse(localStorage.getItem("kit-cmd-order") || "null");
        if (Array.isArray(saved) && saved.length === 5 && saved.every((k) => widgetMap[k])) widgetOrder = saved;
      } catch (_) {}
    }
    const orderedWidgets = widgetOrder.map((id) => `<div class="dnd-widget" draggable="true" data-widget-id="${id}"><div class="dnd-handle" title="Drag to reorder widget">⋮⋮ ${esc(widgetMap[id][0])}</div>${widgetMap[id][1]}</div>`).join("");
    bento = `<div class="dash-exec" id="cmd-dnd-host">${execHero}${orderedWidgets}</div>`;
    headActions = `<button class="button secondary" type="button" data-view="treasury">${icon("wallet")}<span>${esc(t("nav.treasury"))}</span></button><div class="quick-create-wrap"><button class="button magic" type="button" id="quick-create-btn" aria-haspopup="true" aria-expanded="false">${icon("plus")}<span>Quick Create ▾</span></button><div class="quick-create-menu" id="quick-create-menu" hidden><button type="button" data-qc="finance">${icon("finance")}<span>${esc(t("finance.new"))} / Quick Charge</span></button><button type="button" data-qc="accounting">${icon("receipt")}<span>Add Bill / Purchase Order</span></button><button type="button" data-qc="treasury">${icon("wallet")}<span>Record Payout / Transfer</span></button><button type="button" data-qc="people">${icon("people")}<span>Add Client</span></button><button type="button" data-qc="copilot">${icon("sparkle")}<span>Ask AI Copilot</span></button></div></div>`;
  } else if (me.role === "staff") {
    const icons = ["schedule", "roster", "clock"];
    const targets = ["schedule", "roster", "attendance"];
    bento = `<div class="bento staff">${m.map((item, index) => metricCard({...item, icon: icons[index]}, index, `b-k${index + 1}`, targets[index] || "")).join("")}${upNextPanel(open.times, enrolled.enrolments, "wide")}${shortcutsPanel([["schedule", t("nav.schedule")], ["roster", t("nav.roster")], ["attendance", t("nav.attendance")], ["notes", t("nav.notes")]], "wide")}</div>`;
  } else {
    const icons = ["people", "enrolments", "clock", "wallet"];
    const targets = ["people", "enrolments", "enrolments", "finance"];
    bento = `<div class="bento family">${card("enrolments", t("home.clientBookTitle"), t("home.clientBookBody"), `<button class="button magic" type="button" data-view="enrolments">${esc(t("booking.title"))}${icon("arrow")}</button>`, "b-feature")}${m.map((item, index) => metricCard({...item, icon: icons[index]}, index, `b-k${index + 1}`, targets[index] || "")).join("")}${card("finance", t("home.clientPayTitle"), t("home.clientPayBody"), `<button class="button rim" type="button" data-view="finance">${esc(t("nav.invoices"))}${icon("arrow")}</button>`, "b-pay")}${upNextPanel(open.times, enrolled.enrolments, "wide")}</div>`;
    headActions = `<button class="button magic" type="button" data-view="enrolments">${icon("schedule")}<span>${esc(t("booking.title"))}</span></button>`;
  }
  const guide = isMgr ? onboard.homeCard() : "";
  app.innerHTML = shell(greetingFor(me.first_name), `${guide}${alerts}${bento}`, headActions);
  const qcBtn = app.querySelector("#quick-create-btn");
  const qcMenu = app.querySelector("#quick-create-menu");
  qcBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    const openNow = qcMenu.hidden;
    qcMenu.hidden = !openNow;
    qcBtn.setAttribute("aria-expanded", String(openNow));
  });
  qcMenu?.querySelectorAll("[data-qc]").forEach((b) => b.addEventListener("click", () => {
    qcMenu.hidden = true;
    const target = b.dataset.qc;
    if (target === "copilot") openCopilot();
    else go(target);
  }));
  app.querySelector("#cmd-open-copilot")?.addEventListener("click", () => openCopilot());
  app.querySelectorAll("[data-acct-basis]").forEach((btn) => btn.addEventListener("click", () => {
    state.acctBasis = btn.dataset.acctBasis;
    playSound("tap");
    render();
  }));
  app.querySelectorAll("[data-dept-focus]").forEach((btn) => btn.addEventListener("click", () => {
    state.deptFocus = btn.dataset.deptFocus;
    playSound("tap");
    render();
  }));
  app.querySelectorAll("[data-scen]").forEach((btn) => btn.addEventListener("click", () => {
    state.scenarioKey = btn.dataset.scen;
    playSound("tap");
    render();
  }));
  app.querySelector("#cmd-reset-dnd")?.addEventListener("click", () => {
    try { localStorage.removeItem("kit-cmd-order"); } catch (_) {}
    toast("Dashboard widget layout reset.", "good");
    render();
  });
  // Drag-and-drop dashboard widget reordering
  const dndHost = app.querySelector("#cmd-dnd-host");
  if (dndHost) {
    let dragged = null;
    dndHost.querySelectorAll(".dnd-widget").forEach((el) => {
      el.addEventListener("dragstart", () => { dragged = el; el.classList.add("is-dragging"); });
      el.addEventListener("dragend", () => {
        el.classList.remove("is-dragging");
        dndHost.querySelectorAll(".dnd-widget").forEach((x) => x.classList.remove("is-over"));
        const order = [...dndHost.querySelectorAll(".dnd-widget")].map((x) => x.dataset.widgetId);
        try { localStorage.setItem("kit-cmd-order", JSON.stringify(order)); } catch (_) {}
      });
      el.addEventListener("dragover", (e) => {
        e.preventDefault();
        if (dragged && dragged !== el) el.classList.add("is-over");
      });
      el.addEventListener("dragleave", () => el.classList.remove("is-over"));
      el.addEventListener("drop", (e) => {
        e.preventDefault();
        el.classList.remove("is-over");
        if (!dragged || dragged === el) return;
        const all = [...dndHost.querySelectorAll(".dnd-widget")];
        if (all.indexOf(dragged) < all.indexOf(el)) el.after(dragged);
        else el.before(dragged);
        playSound("tap");
      });
    });
  }
  app.querySelector("#cmd-fy-select")?.addEventListener("change", (e) => {
    state.selectedFY = e.target.value;
    toast(`Switched reporting period to ${state.selectedFY}.`, "good");
  });
  const bindRange = () => {
    app.querySelectorAll("[data-chart-range]").forEach((btn) => btn.addEventListener("click", () => {
      state.chartRange = Number(btn.dataset.chartRange) || 12;
      const cardEl = app.querySelector("#revenue-card");
      if (!cardEl) return;
      cardEl.outerHTML = revenuePanel(data.revenue_weeks, m[2], state.chartRange);
      bindCharts(app);
      bindRange();
    }));
  };
  bindRange();
}

async function peopleView() {
  const data = await api("/api/participants");
  const canEdit = state.session.user.role !== "family";
  const rows = data.participants.map((person) => `<tr class="${canEdit ? "client-row" : ""}" data-open-client="${person.id}" data-row-text="${esc(`${person.first_name} ${person.last_name} ${person.level || ""} ${person.care_alert || ""}`.toLowerCase())}">
    <td data-sort="${esc(`${person.first_name} ${person.last_name}`)}"><span class="who"><span class="avatar sm" data-tone="${(Number(person.id) || 0) % 6}">${esc(initials(person.first_name, person.last_name))}</span><strong>${esc(person.first_name)} ${esc(person.last_name)}</strong></span></td>
    <td>${person.level ? `<span class="tag">${esc(person.level)}</span>` : "—"}</td>
    <td>${person.care_alert ? `<span class="pill" data-status="held">${esc(person.care_alert)}</span>` : "—"}</td>
    <td class="row-actions">${canEdit ? `<button class="button sm secondary" type="button" data-open-client="${person.id}">${esc(t("people.viewEdit"))}</button>` : ""}</td>
  </tr>`).join("");
  app.innerHTML = shell(label("participant_plural"), `<section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("people")}</span>${esc(label("participant_plural"))} <span class="count">${esc(numberFormat(data.participants.length))}</span></h2><div class="head-tools"><label class="search-box">${icon("search")}<input type="search" data-filter-rows placeholder="${esc(t("people.search"))}" aria-label="${esc(t("people.search"))}"></label></div></div><div class="table-wrap"><table class="table sortable"><thead><tr><th>${esc(t("people.name"))}</th><th>${esc(label("level"))}</th><th>${esc(t("people.alert"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${rows || `<tr><td colspan="4">${empty("people.none")}</td></tr>`}</tbody></table></div></section>`);
  bindRowFilter();
  if (!canEdit) return;
  const openClientProfile = async (pid) => {
    playSound("tap");
    try {
      const detail = await api(`/api/participants/${pid}`);
      const p = detail.participant;
      const bRows = (detail.bookings || []).slice(0, 5).map((b) => `<div class="client-mini-item"><span>${esc(b.title)} · ${esc(formatDay(b.occurrence_date))}</span>${pill(b.status)}</div>`).join("") || `<p class="micro">${esc(t("booking.datedNone"))}</p>`;
      const iRows = (detail.invoices || []).slice(0, 5).map((inv) => `<div class="client-mini-item"><span>${esc(inv.number || inv.description)}</span><strong>${cash(inv.amount_cents)}</strong></div>`).join("");
      openDialog(`<h2>${esc(`${p.first_name} ${p.last_name}`.trim())}</h2>
        <div class="grid-2">
          <label class="field">${esc(t("staff.firstName"))}<input class="input" name="first_name" value="${esc(p.first_name || "")}" required></label>
          <label class="field">${esc(t("staff.lastName"))}<input class="input" name="last_name" value="${esc(p.last_name || "")}"></label>
        </div>
        <div class="grid-2">
          <label class="field">${esc(label("level"))}<input class="input" name="level" value="${esc(p.level || "")}"></label>
          <label class="field">${esc(t("people.alert"))}<input class="input" name="care_alert" value="${esc(p.care_alert || "")}"></label>
        </div>
        ${isManager() ? `<div class="grid-2">
          <label class="field">${esc(t("auth.email"))}<input class="input" name="email" type="email" value="${esc(p.account_email || "")}"></label>
          <label class="field">${esc(t("enquiry.phone"))}<input class="input" name="phone" type="tel" value="${esc(p.account_phone || "")}"></label>
        </div>` : `<p class="micro">${esc([p.account_email, p.account_phone].filter(Boolean).join(" · "))}</p>`}
        <div class="client-profile-sections">
          <div><strong class="micro">${esc(t("nav.bookings"))}</strong><div class="client-mini-list">${bRows}</div></div>
          ${iRows ? `<div><strong class="micro">${esc(t("nav.invoices"))}</strong><div class="client-mini-list">${iRows}</div></div>` : ""}
        </div>`,
      async (f) => {
        await api(`/api/participants/${pid}`, {method: "PUT", body: JSON.stringify({
          first_name: f.get("first_name"),
          last_name: f.get("last_name") || "",
          level: f.get("level") || "",
          care_alert: f.get("care_alert") || "",
          email: f.get("email") || "",
          phone: f.get("phone") || "",
        })});
        playSound("success");
        toast(t("people.updated"), "good");
      });
    } catch (err) { playSound("error"); toast(err.message, "bad"); }
  };
  app.querySelectorAll("[data-open-client]").forEach((el) => el.addEventListener("click", (e) => {
    e.stopPropagation();
    openClientProfile(el.dataset.openClient);
  }));
}

/** Live filter for any table rows that carry data-row-text. */
function bindRowFilter() {
  const box = app.querySelector("[data-filter-rows]");
  box?.addEventListener("input", () => { const q = box.value.trim().toLowerCase(); app.querySelectorAll("tr[data-row-text]").forEach((row) => { row.hidden = Boolean(q) && !row.dataset.rowText.includes(q); }); });
}

async function scheduleView() {
  const data = await api("/api/classes");
  const manage = isManager();
  const openSessionModal = (presetDay = 0) => {
    playSound("tap");
    const dayOpts = weekOrder().map((idx) => `<option value="${idx}" ${idx === Number(presetDay) ? "selected" : ""}>${esc(weekdayName(idx))}</option>`).join("");
    openDialog(`<h2>${esc(t("schedule.addSession"))}</h2>
      <label class="field">${esc(t("notices.titleField"))}<input class="input" name="title" maxlength="100" required placeholder="e.g. Morning Studio Session"></label>
      <div class="grid-2">
        <label class="field">${esc(t("schedule.day"))}<select class="input" name="weekday">${dayOpts}</select></label>
        <label class="field">${esc(t("roster.startTime"))}<input class="input" name="start_time" type="time" value="09:00" required></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("schedule.duration"))}<input class="input" name="duration_minutes" type="number" min="15" max="480" value="60" required></label>
        <label class="field">${esc(t("schedule.capacity"))}<input class="input" name="capacity" type="number" min="1" max="200" value="10" required></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("invoice.unit"))}<input class="input" name="price" inputmode="decimal" value="45.00" required></label>
        <label class="field">${esc(label("level"))}<input class="input" name="level" maxlength="60" placeholder="All levels"></label>
      </div>`,
    async (f) => {
      await api("/api/classes", {method: "POST", body: JSON.stringify({
        title: f.get("title"),
        weekday: Number(f.get("weekday")),
        start_time: f.get("start_time"),
        duration_minutes: Number(f.get("duration_minutes")) || 60,
        capacity: Number(f.get("capacity")) || 10,
        price_cents: toCents(f.get("price")),
        level: f.get("level") || "",
      })});
      playSound("success");
      toast(t("schedule.created"), "good");
    });
  };
  const headActions = manage ? `<button class="button magic" type="button" id="add-session-btn">${icon("plus")}<span>${esc(t("schedule.addSession"))}</span></button>` : "";
  const groups = weekOrder().map((index) => {
    const rows = data.classes.filter((lesson) => lesson.weekday === index);
    const items = rows.map((lesson) => `<article class="sched-card">
      <div class="sched-card-top"><span class="sched-time">${esc(lesson.start_time)} · ${esc(t("schedule.minutes", {count: lesson.duration_minutes}))}</span><span class="sched-price">${cash(lesson.price_cents)}</span></div>
      <strong>${esc(lesson.title)}</strong>
      <small>${esc(lesson.level || "All levels")} · ${esc(t("schedule.spots", {count: lesson.capacity}))}</small>
    </article>`).join("");
    return `<section class="sched-day"><header class="sched-day-head"><h2>${esc(weekdayName(index))}</h2>${manage ? `<button class="button sm ghost" type="button" data-add-day="${index}">${icon("plus")}</button>` : ""}</header><div class="sched-items">${items || `<p class="micro">${esc(t("schedule.none"))}</p>`}</div></section>`;
  }).join("");
  app.innerHTML = shell(t("nav.schedule"), `<div class="sched-grid">${groups}</div>`, headActions);
  app.querySelector("#add-session-btn")?.addEventListener("click", () => openSessionModal(0));
  app.querySelectorAll("[data-add-day]").forEach((btn) => btn.addEventListener("click", () => openSessionModal(btn.dataset.addDay)));
}

async function enrolmentView() {
  const family = state.session.user.role === "family";
  const [people, classes, enrolments, waiting, dated, openTimes] = await Promise.all([api("/api/participants"), api("/api/classes"), api("/api/enrolments"), api("/api/waitlist"), api("/api/bookings"), api(`/api/open-times${family ? "?include_full=true" : ""}`)]);
  const bookings = dated.bookings || [];
  const visitRows = bookings.map((row) => {
    const depDue = Number(row.deposit_due_cents || 0);
    const depPaid = Number(row.deposit_paid_cents || 0);
    const depBadge = depDue > 0
      ? ` <span class="pill" data-status="unpaid">${esc(t("booking.depositDue", {amount: money(depDue)}))}</span>`
      : (depPaid > 0 ? ` <span class="pill" data-status="paid">${esc(t("booking.depositPaid", {amount: money(depPaid)}))}</span>` : "");
    const payBtn = row.status === "booked" && depDue > 0 && dated.stripe_enabled && state.session.user.role !== "staff"
      ? `<button class="button sm magic" type="button" data-pay-deposit="${row.id}">${icon("card")}${esc(t("booking.payDeposit", {amount: money(depDue)}))}</button>`
      : (row.payment_url ? `<a class="button sm ghost" href="${esc(row.payment_url)}">${esc(t("booking.pay"))}</a>` : "");
    const personKey = String(row.participant_id || row.guest_name || "");
    return `<article class="slot" data-bk-status="${esc(row.status)}" data-bk-client="${esc(personKey)}"><div><strong class="who">${row.family_id ? brandKit().face(row.family_id) : ""}${esc(row.first_name || row.guest_name)} ${esc(row.last_name || "")}</strong><p>${esc(row.title)} · ${esc(formatWhen(row))}</p>${pill(row.status)}${depBadge}</div><div class="row-actions">${row.status==="booked" ? `<button class="button sm secondary" type="button" data-cancel-booking="${row.id}">${esc(t("booking.cancel"))}</button>` : ""}${!family && (row.status==="booked" || row.status==="no_show") ? `<button class="button sm" type="button" data-attend="${row.id}">${esc(t("booking.attended"))}</button>` : ""}${!family && (row.status==="booked" || row.status==="attended") ? `<button class="button sm danger" type="button" data-noshow="${row.id}">${esc(t("booking.noShow"))}</button>` : ""}${payBtn}${row.status==="booked" && state.session.user.role !== "staff" ? `<button class="button sm ghost" type="button" data-reschedule="${row.id}">${esc(t("booking.reschedule"))}</button>` : ""}${row.status==="booked" ? `<a class="button sm ghost" href="/api/bookings/${row.id}/ics">${esc(t("calendar.add"))}</a>` : ""}${isManager() && row.status==="booked" ? `<button class="button sm ghost" type="button" data-deposit="${row.id}">${esc(t("payments.deposit"))}</button>` : ""}${isManager() && row.family_id && (row.status==="no_show" || row.status==="cancelled") ? `<button class="button sm ghost danger" type="button" data-fee="${row.status==="no_show" ? "no_show" : "late_cancel"}|${row.id}">${esc(row.status==="no_show" ? t("fees.noShow") : t("fees.lateCancel"))}</button>` : ""}</div></article>`;
  }).join("");
  const slots = openTimes.times.map((slot) => `<option value="${slot.class_id}|${esc(slot.occurrence_date)}${slot.full ? "|full" : ""}">${esc(formatWhen(slot))} · ${esc(slot.title)} · ${esc(slot.full ? t("booking.fullJoin") : t("booking.openCount", {count: slot.remaining}))}</option>`).join("");
  const clientFilterOpts = people.participants.map((p) => `<option value="${p.id}">${esc(`${p.first_name} ${p.last_name}`.trim())}</option>`).join("");
  const toolbar = !family ? `<div class="booking-toolbar">
    <div class="chip-row" role="group">
      <button type="button" class="chip" data-bk-filter="all" aria-pressed="true">${esc(t("common.all"))} <b>${bookings.length}</b></button>
      <button type="button" class="chip" data-bk-filter="booked" aria-pressed="false">${esc(t("status.booked"))} <b>${bookings.filter((b) => b.status === "booked").length}</b></button>
      <button type="button" class="chip" data-bk-filter="attended" aria-pressed="false">${esc(t("status.attended"))} <b>${bookings.filter((b) => b.status === "attended").length}</b></button>
      <button type="button" class="chip" data-bk-filter="cancelled" aria-pressed="false">${esc(t("status.cancelled"))} <b>${bookings.filter((b) => b.status === "cancelled").length}</b></button>
    </div>
    <select class="input" id="booking-client-filter" aria-label="${esc(t("booking.filterClient"))}"><option value="">${esc(t("booking.allClients"))}</option>${clientFilterOpts}</select>
  </div>` : "";
  app.innerHTML = shell(t("nav.bookings"), `<div class="panel"><h2>${esc(t("booking.openTimes"))}</h2><p>${esc(openTimes.policy.cancellation_policy || "")} ${esc(t("booking.cancelWindow", {hours: openTimes.policy.cancel_window_hours}))}</p>
    <h2>${esc(t("booking.dated"))}</h2>${toolbar}<div class="slot-list">${visitRows || empty("booking.datedNone")}</div>
    ${family && slots ? `<form id="visit-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(t("booking.openTime"))}<select class="input" name="slot">${slots}</select></label><button class="button" type="submit">${esc(t("booking.book"))}</button><p class="error" id="visit-error" role="alert"></p></form>` : ""}
    <h2>${esc(t("booking.term"))}</h2><div class="table-wrap"><table class="table"><caption>${esc(t("nav.bookings"))}</caption><thead><tr><th>${esc(label("participant"))}</th><th>${esc(label("session"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${enrolments.enrolments.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="requested" && !family ? `<button class="button sm" type="button" data-confirm="${row.id}">${esc(t("booking.confirm"))}</button>` : ""}${family ? `<button class="button sm ghost" type="button" data-rebook="${row.id}">${esc(t("booking.rebook"))}</button>` : ""}</td></tr>`).join("")}</tbody></table></div>
    <h2>${esc(t("booking.waitlist"))}</h2><div class="table-wrap"><table class="table"><tbody>${waiting.waitlist.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="waiting" && !family ? `<button class="button sm" type="button" data-book="${row.id}">${esc(t("booking.book"))}</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="4">${empty("booking.waitNone")}</td></tr>`}</tbody></table></div>
    ${family ? `<form id="enrol-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id">${classes.classes.map((lesson) => `<option value="${lesson.id}">${esc(lesson.title)}</option>`).join("")}</select></label><button class="button" type="submit">${esc(t("booking.request"))}</button><p class="error" id="enrol-error" role="alert"></p></form>` : ""}</div>`);
  let bkStatus = "all";
  const applyBkFilter = () => {
    const cid = app.querySelector("#booking-client-filter")?.value || "";
    app.querySelectorAll(".slot[data-bk-status]").forEach((el) => {
      const okSt = bkStatus === "all" || el.dataset.bkStatus === bkStatus;
      const okCl = !cid || el.dataset.bkClient === cid;
      el.hidden = !(okSt && okCl);
    });
  };
  app.querySelectorAll("[data-bk-filter]").forEach((chip) => chip.addEventListener("click", () => {
    playSound("tap");
    bkStatus = chip.dataset.bkFilter;
    app.querySelectorAll("[data-bk-filter]").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    applyBkFilter();
  }));
  app.querySelector("#booking-client-filter")?.addEventListener("change", () => { playSound("tap"); applyBkFilter(); });
  app.querySelector("#visit-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    const [classId, occurrence, full] = String(data.get("slot") || "").split("|");
    try {
      const joined = await api(full ? "/api/waitlist/visits" : "/api/bookings", {method:"POST", body: JSON.stringify({participant_id: Number(data.get("participant_id")), class_id: Number(classId), occurrence_date: occurrence})});
      if (full) toast(t("booking.waitJoined", {position: joined.position, minutes: joined.claim_minutes}), "good");
      render();
    }
    catch (err) { document.querySelector("#visit-error").textContent = err.message; }
  });
  app.querySelector("#enrol-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try { await api("/api/enrolments", {method:"POST", body: JSON.stringify({participant_id: Number(data.participant_id), class_id: Number(data.class_id)})}); render(); }
    catch (err) { document.querySelector("#enrol-error").textContent = err.message; }
  });
  app.querySelectorAll("[data-confirm]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/enrolments/${button.dataset.confirm}/confirm`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-rebook]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/enrolments/${button.dataset.rebook}/rebook`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-book]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/waitlist/${button.dataset.book}/book`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-cancel-booking]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/bookings/${button.dataset.cancelBooking}/cancel`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-attend]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/bookings/${button.dataset.attend}/attend`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-noshow]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/bookings/${button.dataset.noshow}/no-show`, {method:"POST", body:"{}"}); render(); }));
  if (!family) await guest.waitlistPanel(app.querySelector(".view-body"));
  app.querySelectorAll("[data-reschedule]").forEach((button) => button.addEventListener("click", () => {
    const box = button.closest(".row-actions");
    box.innerHTML = `<div class="reschedule-box"><label class="field">${esc(t("booking.newTime"))}<select class="input" name="slot">${slots}</select></label><button class="button" type="button" data-move>${esc(t("booking.move"))}</button><button class="button secondary" type="button" data-keep>${esc(t("common.cancel"))}</button><p class="error" role="alert"></p></div>`;
    box.querySelector("[data-keep]").addEventListener("click", () => render());
    box.querySelector("[data-move]").addEventListener("click", async () => {
      const [classId, occurrence] = String(box.querySelector("select").value || "").split("|");
      try { await api(`/api/bookings/${button.dataset.reschedule}/reschedule`, {method: "POST", body: JSON.stringify({class_id: Number(classId), occurrence_date: occurrence})}); render(); }
      catch (err) { box.querySelector(".error").textContent = err.message; }
    });
  }));
  app.querySelectorAll("[data-pay-deposit]").forEach((button) => button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const session = await api(`/api/bookings/${button.dataset.payDeposit}/deposit/checkout`, {method: "POST", body: "{}"});
      window.location.assign(session.url);
    } catch (err) {
      button.disabled = false;
      toast(err.message, "bad");
    }
  }));
  app.querySelectorAll("[data-deposit]").forEach((button) => button.addEventListener("click", () => {
    const methods = ["bank", "payid", "card", "stripe", "apple_pay", "google_pay", "cash", "link", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
    openDialog(`<h2>${esc(t("payments.deposit"))}</h2><label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" required></label><label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label><label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference"></label>`,
      async (data) => { await api(`/api/bookings/${button.dataset.deposit}/deposit`, {method: "POST", body: JSON.stringify({amount_cents: toCents(data.get("amount")), method: data.get("method"), reference: data.get("reference") || ""})}); });
  }));
  app.querySelectorAll("[data-fee]").forEach((button) => button.addEventListener("click", async () => {
    const [fee, id] = button.dataset.fee.split("|");
    try { await api(`/api/bookings/${id}/fee`, {method: "POST", body: JSON.stringify({fee})}); toast(t("fees.drafted"), "good"); state.view = "finance"; render(); }
    catch (err) { toast(err.message, "bad"); }
  }));
}

async function creditsView() {
  const manage = state.session.user.role === "owner" || state.session.user.role === "manager";
  const [data, clientList] = await Promise.all([api("/api/credit-packs"), manage ? api("/api/clients").catch(() => ({clients: []})) : Promise.resolve({clients: []})]);
  const clientOptions = clientList.clients.map((c) => `<option value="${c.id}">${esc(`${c.first_name} ${c.last_name}`.trim())} · ${esc(c.email)}</option>`).join("");
  app.innerHTML = shell(t("nav.credits"), `<div class="panel"><table class="table"><caption>${esc(t("credits.packs"))}</caption><thead><tr><th>${esc(t("credits.name"))}</th><th>${esc(t("credits.kind"))}</th><th>${esc(t("credits.left"))}</th><th>${esc(t("common.status"))}</th></tr></thead><tbody>${data.packs.map((pack) => `<tr><td>${esc(pack.name)}</td><td>${pill(pack.kind)}</td><td class="money" data-sort="${pack.sessions_remaining}"><span class="meter-row"><span class="meter ${pack.low ? "low" : ""}" style="--fill:${Math.round(100 * (Number(pack.sessions_remaining) || 0) / Math.max(1, Number(pack.sessions_total) || 1))}%" aria-hidden="true"></span>${esc(numberFormat(pack.sessions_remaining))} / ${esc(numberFormat(pack.sessions_total))} ${pack.low ? pill("low") : ""}</span></td><td>${pill(pack.status)}</td></tr>`).join("") || `<tr><td colspan="4">${empty("credits.none")}</td></tr>`}</tbody></table>
    ${manage ? `<form id="pack-form"><label class="field">${esc(t("credits.familyId"))}${clientOptions ? `<select class="input" name="family_id" required>${clientOptions}</select>` : `<input class="input" name="family_id" type="number" required>`}</label><label class="field">${esc(t("credits.name"))}<input class="input" name="name" required></label><label class="field">${esc(t("credits.kind"))}<select class="input" name="kind"><option value="pack">${esc(t("status.pack"))}</option><option value="membership">${esc(t("status.membership"))}</option></select></label><label class="field">${esc(t("credits.sessions"))}<input class="input" name="sessions" type="number" min="1" value="8" required></label><label class="field">${esc(t("credits.warnAt"))}<input class="input" name="low_balance_at" type="number" min="0" value="2" required></label><label class="field">${esc(t("credits.amount"))}<input class="input" name="amount_cents" type="number" min="0"></label><button class="button" type="submit">${esc(t("credits.record"))}</button><p class="error" id="pack-error" role="alert"></p></form>` : ""}</div>`);
  app.querySelector("#pack-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    const body = {family_id: Number(data.family_id), name: data.name, kind: data.kind, sessions: Number(data.sessions), low_balance_at: Number(data.low_balance_at)};
    if (data.amount_cents) body.amount_cents = Number(data.amount_cents);
    try { await api("/api/credit-packs", {method:"POST", body: JSON.stringify(body)}); render(); }
    catch (err) { document.querySelector("#pack-error").textContent = err.message; }
  });
}

function intakeFields(template, answers = {}) {
  return (template?.fields || []).map((field) => {
    if (field.field_type === "textarea") return `<label class="field">${esc(field.label)}${field.required ? " *" : ""}<textarea class="textarea" name="${esc(field.key)}" ${field.required ? "required" : ""}>${esc(answers[field.key] || "")}</textarea></label>`;
    if (field.field_type === "checkbox") return `<label class="field"><span>${esc(field.label)}</span><input type="checkbox" name="${esc(field.key)}" ${answers[field.key] ? "checked" : ""}></label>`;
    if (field.field_type === "select") return `<label class="field">${esc(field.label)}<select class="input" name="${esc(field.key)}" ${field.required ? "required" : ""}><option value=""></option>${(field.options || []).map((option) => `<option ${answers[field.key]===option ? "selected" : ""}>${esc(option)}</option>`).join("")}</select></label>`;
    return `<label class="field">${esc(field.label)}${field.required ? " *" : ""}<input class="input" name="${esc(field.key)}" type="${field.field_type === "date" ? "date" : "text"}" value="${esc(answers[field.key] || "")}" ${field.required ? "required" : ""}></label>`;
  }).join("");
}

async function intakeView() {
  const role = state.session.user.role;
  if (role === "family") {
    const data = await api("/api/intake");
    const template = data.template;
    if (!template) {
      app.innerHTML = shell(t("nav.intake"), `<div class="panel">${empty("intake.inactive")}</div>`);
      return;
    }
    const answers = data.submission?.answers || {};
    app.innerHTML = shell(template.title, `<form id="intake-form" class="panel"><p>${esc(data.required && !data.submitted ? t("intake.required") : t("intake.update"))}</p>${intakeFields(template, answers)}${template.waiver_text ? `<p>${esc(template.waiver_text)}</p><label class="field"><span>${esc(t("intake.agree"))}</span><input type="checkbox" name="waiver_accepted" ${data.submission?.waiver_accepted ? "checked" : ""} required></label>` : ""}<button class="button" type="submit">${esc(t("intake.save"))}</button><p class="error" id="intake-error" role="alert"></p></form>`);
    app.querySelector("#intake-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.target);
      const answersOut = {};
      for (const field of template.fields) {
        if (field.field_type === "checkbox") answersOut[field.key] = form.get(field.key) === "on";
        else answersOut[field.key] = form.get(field.key) || "";
      }
      try {
        await api("/api/intake", {method:"POST", body: JSON.stringify({waiver_accepted: form.get("waiver_accepted") === "on", answers: answersOut})});
        render();
      } catch (err) { document.querySelector("#intake-error").textContent = err.message; }
    });
    return;
  }
  const [form, submissions] = await Promise.all([api("/api/intake"), api("/api/intake/submissions")]);
  const manage = role === "owner" || role === "manager";
  const template = form.template;
  app.innerHTML = shell(t("nav.intake"), `<div class="panel">${submissions.submissions.map((item) => `<article class="slot"><div><h2>${esc(item.name)}</h2><p class="micro">${esc(formatDay(String(item.submitted_at).slice(0, 10)))}</p><p>${Object.entries(item.answers).map(([key, value]) => `${esc(key)}: ${esc(value)}`).join(" · ")}</p></div></article>`).join("") || empty("intake.noForms")}
    ${manage ? `<form id="template-form"><label class="field">${esc(t("notices.titleField"))}<input class="input" name="title" value="${esc(template?.title || t("intake.before"))}" required></label><label class="field">${esc(t("intake.waiver"))}<textarea class="textarea" name="waiver_text">${esc(template?.waiver_text || "")}</textarea></label><label class="field"><span>${esc(t("intake.requiredToggle"))}</span><input type="checkbox" name="required_before_booking" ${template?.required_before_booking ? "checked" : ""}></label><label class="field">${esc(t("intake.fieldLabel"))}<input class="input" name="new_label"></label><label class="field">${esc(t("intake.fieldType"))}<select class="input" name="new_type"><option value="text">${esc(t("intake.text"))}</option><option value="textarea">${esc(t("intake.long"))}</option><option value="checkbox">${esc(t("intake.checkbox"))}</option><option value="date">${esc(t("intake.date"))}</option></select></label><button class="button" type="submit">${esc(t("intake.saveForm"))}</button><p class="micro">${esc(t("intake.keepFields"))}</p><p class="error" id="template-error" role="alert"></p></form>` : ""}</div>`);
  app.querySelector("#template-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    const fields = (template?.fields || []).map((field) => ({key: field.key, label: field.label, field_type: field.field_type, required: field.required, options: field.options || []}));
    const labelText = String(data.get("new_label") || "").trim();
    if (labelText) {
      const key = labelText.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40) || "field";
      fields.push({key, label: labelText, field_type: data.get("new_type") || "text", required: false, options: []});
    }
    try {
      await api("/api/intake/template", {method:"PUT", body: JSON.stringify({business_type: template?.business_type || state.config.business_type || "general", title: data.get("title"), waiver_text: data.get("waiver_text") || "", required_before_booking: data.get("required_before_booking") === "on", fields})});
      render();
    } catch (err) { document.querySelector("#template-error").textContent = err.message; }
  });
}

async function enquiryInbox() {
  const data = await api("/api/enquiries");
  app.innerHTML = shell(t("nav.enquiries"), `<div class="panel">${data.enquiries.map((item) => `<article class="slot"><div><h2>${esc(item.name)} ${pill(item.status)}</h2><p>${esc(item.email)} ${esc(item.phone || "")}</p><p>${esc(item.message)}</p></div></article>`).join("") || empty("enquiry.none")}</div>`);
}

async function messageView() {
  const data = await api("/api/messages");
  app.innerHTML = shell(t("nav.messages"), `<div class="panel">${data.messages.map((row) => `<article class="slot"><p class="who">${brandKit().face(row.author_id)}<strong>${esc(formatDay(String(row.created_at).slice(0, 10)))}</strong></p><p>${esc(row.body)}</p></article>`).join("") || empty("messages.none")}<form id="message-form"><label class="field">${esc(t("messages.label"))}<textarea class="textarea" name="body" required></textarea></label><button class="button" type="submit">${esc(t("messages.send"))}</button></form></div>`);
  app.querySelector("#message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/messages", {method:"POST", body: JSON.stringify({body: new FormData(event.target).get("body")})});
    render();
  });
}

function shiftHours(start, end) {
  const [sh, sm] = String(start || "").split(":").map(Number);
  const [eh, em] = String(end || "").split(":").map(Number);
  if ([sh, sm, eh, em].some((n) => Number.isNaN(n))) return "";
  const mins = (eh * 60 + em) - (sh * 60 + sm);
  if (mins <= 0) return "";
  const hrs = mins / 60;
  return `${Number.isInteger(hrs) ? hrs : hrs.toFixed(1)}h`;
}

async function staffView() {
  const data = await api("/api/staff");
  const workers = data.workers || [];
  const manage = Boolean(data.can_manage);

  const openWorkerModal = (w = null) => {
    playSound("tap");
    const isEdit = Boolean(w);
    openDialog(`<h2>${esc(isEdit ? `${t("staff.editWorker")} (${w.employee_code})` : t("staff.addWorker"))}</h2>
      <div class="grid-2">
        <label class="field">${esc(t("staff.firstName"))}<input class="input" name="first_name" value="${esc(w?.first_name || "")}" maxlength="80" required></label>
        <label class="field">${esc(t("staff.lastName"))}<input class="input" name="last_name" value="${esc(w?.last_name || "")}" maxlength="80"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("auth.email"))}<input class="input" name="email" type="email" value="${esc(w?.email || "")}" required></label>
        <label class="field">${esc(t("enquiry.phone"))}<input class="input" name="phone" type="tel" value="${esc(w?.phone || "")}" maxlength="40"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("staff.dob"))}<input class="input" name="date_of_birth" type="date" value="${esc(w?.date_of_birth || "")}"></label>
        <label class="field">${esc(t("staff.jobTitle"))}<input class="input" name="job_title" value="${esc(w?.job_title || "")}" maxlength="80" placeholder="e.g. Senior Coach, Reception"></label>
      </div>
      ${manage ? `<div class="grid-2">
        <label class="field">${esc(t("staff.staffId"))}<input class="input" name="employee_code" value="${esc(w?.employee_code || "")}" maxlength="32" placeholder="Auto (e.g. EMP-0001)"></label>
        <label class="field">${esc(t("staff.startDate"))}<input class="input" name="start_date" type="date" value="${esc(w?.start_date || new Date().toISOString().slice(0, 10))}"></label>
      </div>` : ""}
      <div class="grid-2">
        <label class="field">${esc(t("safety.emergencyContact"))}<input class="input" name="emergency_contact" value="${esc(w?.emergency_contact || "")}" maxlength="160"></label>
        ${!isEdit ? `<label class="field">${esc(t("safety.personRole"))}<select class="input" name="role"><option value="staff">Staff</option><option value="manager">Manager</option></select></label>` : (data.can_view_pay ? `<label class="field">${esc(t("staff.hourlyRate"))}<input class="input" name="hourly_rate" inputmode="decimal" value="${esc(centsToInput(w?.hourly_rate_cents || 0))}"></label>` : `<div></div>`)}
      </div>`,
    async (f) => {
      const payload = {
        first_name: f.get("first_name"),
        last_name: f.get("last_name") || "",
        email: f.get("email"),
        phone: f.get("phone") || "",
        date_of_birth: f.get("date_of_birth") || "",
        job_title: f.get("job_title") || "",
        emergency_contact: f.get("emergency_contact") || "",
        employee_code: f.get("employee_code") || "",
        start_date: f.get("start_date") || "",
        hourly_rate_cents: f.get("hourly_rate") ? toCents(f.get("hourly_rate")) : (w?.hourly_rate_cents || 0),
      };
      if (isEdit) {
        await api(`/api/staff/${w.id}`, {method: "PUT", body: JSON.stringify(payload)});
        toast(t("staff.updated"), "good");
      } else {
        payload.role = f.get("role") || "staff";
        const created = await api("/api/staff", {method: "POST", body: JSON.stringify(payload)});
        toast(`${t("staff.created")} (${created.employee_code})`, "good");
      }
      playSound("success");
    });
  };

  const headActions = manage ? `<button class="button magic" type="button" id="add-worker-btn">${icon("plus")}<span>${esc(t("staff.addWorker"))}</span></button>` : "";
  const cards = workers.map((w) => {
    const fullName = `${w.first_name || ""} ${w.last_name || ""}`.trim();
    const face = brandKit().face(w.id) || `<span class="avatar lg" data-tone="${(Number(w.id) || 0) % 6}">${esc(initials(w.first_name, w.last_name))}</span>`;
    const canSeePrivate = manage || w.is_self;
    const canEdit = manage || w.id === state.session.user.id;
    return `<article class="worker-card" data-worker-text="${esc(`${fullName} ${w.employee_code} ${w.email} ${w.phone} ${w.job_title}`.toLowerCase())}">
      <div class="worker-head">
        <div class="worker-avatar-wrap">${face}${canEdit ? `<label class="worker-photo-btn" title="${esc(t("staff.uploadPhoto"))}">${icon("plus")}<input type="file" accept="image/png,image/jpeg,image/webp" data-worker-photo="${w.id}"></label>` : ""}</div>
        <div class="worker-title">
          <h3><span>${esc(fullName)}</span><span class="emp-code">${esc(w.employee_code)}</span></h3>
          <p class="worker-sub">${esc(w.job_title || (i18n.has(`role.${w.role}`) ? t(`role.${w.role}`) : w.role))}</p>
        </div>
      </div>
      ${canSeePrivate ? `<div class="worker-meta">
        <div><span>${esc(t("auth.email"))}</span><strong>${esc(w.email)}</strong></div>
        <div><span>${esc(t("enquiry.phone"))}</span><strong>${esc(w.phone || "—")}</strong></div>
        <div><span>${esc(t("staff.startDate"))}</span><strong>${esc(w.start_date ? formatDay(w.start_date) : "—")}</strong></div>
        <div><span>${esc(t("staff.employedFor"))}</span><strong>${esc(w.tenure_label || "—")}</strong></div>
        <div><span>${esc(t("staff.dob"))}</span><strong>${esc(w.date_of_birth ? formatDay(w.date_of_birth) : "—")}</strong></div>
        <div><span>${esc(t("safety.emergencyContact"))}</span><strong>${esc(w.emergency_contact || "—")}</strong></div>
        ${data.can_view_pay ? `<div><span>${esc(t("staff.hourlyRate"))}</span><strong>${cash(w.hourly_rate_cents || 0)}/h</strong></div>` : ""}
        <div><span>${esc(t("staff.resume"))}</span><strong>${w.has_resume ? `<a href="/api/staff/${w.id}/resume" target="_blank" rel="noopener">${esc(w.resume_name || t("staff.viewResume"))}</a>` : "—"}</strong></div>
      </div>` : ""}
      <div class="worker-actions">
        ${canEdit ? `<button class="button sm secondary" type="button" data-edit-worker="${w.id}">${esc(t("staff.editWorker"))}</button>` : ""}
        ${canEdit ? `<label class="button sm ghost file-button">${icon("finance")}<span>${esc(w.has_resume ? t("staff.replaceResume") : t("staff.uploadResume"))}</span><input type="file" accept=".pdf,.doc,.docx,image/png,image/jpeg" data-worker-resume="${w.id}" hidden></label>` : ""}
        ${!w.is_self ? `<button class="button sm secondary" type="button" data-view="messages">${icon("messages")}<span>${esc(t("staff.directMessage"))}</span></button>` : ""}
        ${canSeePrivate ? `<button class="button sm ghost" type="button" data-view="roster">${icon("roster")}<span>${esc(t("nav.roster"))}</span></button>` : ""}
      </div>
    </article>`;
  }).join("");

  app.innerHTML = shell(t("nav.staff"), `<div class="finance-bar">
      <p class="micro">${esc(t("staff.intro"))}</p>
      <label class="search-box">${icon("search")}<input type="search" id="worker-search" placeholder="${esc(t("staff.search"))}" aria-label="${esc(t("staff.search"))}"></label>
    </div>
    <div class="worker-grid">${cards || empty("staff.none")}</div>`, headActions);

  app.querySelector("#add-worker-btn")?.addEventListener("click", () => openWorkerModal(null));
  const byId = Object.fromEntries(workers.map((w) => [String(w.id), w]));
  app.querySelectorAll("[data-edit-worker]").forEach((b) => b.addEventListener("click", () => openWorkerModal(byId[b.dataset.editWorker])));
  app.querySelectorAll("[data-worker-photo]").forEach((inp) => inp.addEventListener("change", async () => {
    const file = inp.files?.[0];
    if (!file) return;
    try {
      const res = await fetch(`/api/users/${inp.dataset.workerPhoto}/avatar`, {
        method: "PUT",
        credentials: "same-origin",
        headers: {"Content-Type": file.type || "image/jpeg", "X-CSRF-Token": state.session?.csrf_token || ""},
        body: file,
      });
      if (!res.ok) throw new Error(t("state.errorBody"));
      playSound("success");
      toast(t("staff.photoSaved"), "good");
      await brandKit().ready(true);
      render();
    } catch (err) { playSound("error"); toast(err.message, "bad"); }
  }));
  app.querySelectorAll("[data-worker-resume]").forEach((inp) => inp.addEventListener("change", async () => {
    const file = inp.files?.[0];
    if (!file) return;
    try {
      const res = await fetch(`/api/staff/${inp.dataset.workerResume}/resume`, {
        method: "PUT",
        credentials: "same-origin",
        headers: {"Content-Type": file.type || "application/pdf", "X-Filename": file.name, "X-CSRF-Token": state.session?.csrf_token || ""},
        body: file,
      });
      if (!res.ok) { const j = await res.json().catch(() => ({})); throw new Error(j.detail || t("state.errorBody")); }
      playSound("success");
      toast(t("staff.resumeSaved"), "good");
      render();
    } catch (err) { playSound("error"); toast(err.message, "bad"); }
  }));
  app.querySelector("#worker-search")?.addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    app.querySelectorAll(".worker-card").forEach((card) => {
      card.hidden = Boolean(q) && !(card.dataset.workerText || "").includes(q);
    });
  });
}

function startOfWeekIso(offsetWeeks = 0) {
  const now = new Date();
  const day = (now.getDay() + 6) % 7; // Monday = 0
  const mon = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate() - day + offsetWeeks * 7));
  return mon;
}

async function rosterView() {
  const data = await api("/api/roster");
  const manage = state.session.user.role !== "staff";
  const shifts = data.shifts || [];
  const staff = data.staff || [];
  const leave = data.leave || [];
  const clocked = data.clocked_in || null;
  const publishedCount = shifts.filter((s) => s.status === "published").length;
  const draftCount = shifts.filter((s) => s.status === "draft").length;
  const pendingLeave = leave.filter((l) => l.status === "pending").length;
  const weekOffset = state.rosterWeekOffset || 0;
  const mon = startOfWeekIso(weekOffset);
  const weekDays = Array.from({length: 7}, (_, idx) => {
    const d = new Date(mon.getTime() + idx * 86400000);
    return {
      iso: d.toISOString().slice(0, 10),
      day: new Intl.DateTimeFormat(i18n.locale(), {weekday: "short", timeZone: "UTC"}).format(d),
      num: new Intl.DateTimeFormat(i18n.locale(), {day: "numeric", month: "short", timeZone: "UTC"}).format(d),
    };
  });
  const todayIso = new Date().toISOString().slice(0, 10);

  const openShiftModal = (presetStaffId = "", presetDate = todayIso) => {
    playSound("tap");
    const staffOpts = staff.map((u) => `<option value="${u.id}" ${String(u.id) === String(presetStaffId) ? "selected" : ""}>${esc(u.employee_code || "")} · ${esc(`${u.first_name} ${u.last_name}`.trim())}</option>`).join("");
    openDialog(`<h2>${esc(t("roster.addShift"))}</h2>
      <label class="field">${esc(t("roster.staffMember"))}<select class="input" name="staff_id" required>${staffOpts}</select></label>
      <label class="field">${esc(t("roster.date"))}<input class="input" name="shift_date" type="date" value="${esc(presetDate)}" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("roster.startTime"))}<input class="input" name="start_time" type="time" value="09:00" required></label>
        <label class="field">${esc(t("roster.endTime"))}<input class="input" name="end_time" type="time" value="17:00" required></label>
      </div>`,
    async (f) => {
      await api("/api/roster", {method: "POST", body: JSON.stringify({
        staff_id: Number(f.get("staff_id")),
        shift_date: f.get("shift_date"),
        start_time: f.get("start_time"),
        end_time: f.get("end_time"),
      })});
      playSound("success");
      toast(t("roster.shiftAdded"), "good");
    });
  };

  const openLeaveModal = () => {
    playSound("tap");
    const staffField = manage
      ? `<label class="field">${esc(t("roster.staffMember"))}<select class="input" name="staff_id">${staff.map((u) => `<option value="${u.id}">${esc(u.employee_code || "")} · ${esc(`${u.first_name} ${u.last_name}`.trim())}</option>`).join("")}</select></label>`
      : "";
    openDialog(`<h2>${esc(t("leave.requestTitle"))}</h2>
      ${staffField}
      <label class="field">${esc(t("leave.type"))}<select class="input" name="leave_type"><option value="annual">${esc(t("leave.annual"))}</option><option value="sick">${esc(t("leave.sick"))}</option><option value="personal">${esc(t("leave.personal"))}</option><option value="unpaid">${esc(t("leave.unpaid"))}</option></select></label>
      <div class="grid-2">
        <label class="field">${esc(t("leave.start"))}<input class="input" name="start_date" type="date" value="${todayIso}" required></label>
        <label class="field">${esc(t("leave.end"))}<input class="input" name="end_date" type="date" value="${todayIso}" required></label>
      </div>
      <label class="field">${esc(t("leave.reason"))}<textarea class="textarea" name="reason" maxlength="400"></textarea></label>`,
    async (f) => {
      const body = {
        leave_type: f.get("leave_type"),
        start_date: f.get("start_date"),
        end_date: f.get("end_date"),
        reason: f.get("reason") || "",
      };
      if (manage && f.get("staff_id")) body.staff_id = Number(f.get("staff_id"));
      await api("/api/leave", {method: "POST", body: JSON.stringify(body)});
      playSound("success");
      toast(t("leave.submitted"), "good");
    });
  };

  const headActions = `<button class="button secondary" type="button" id="request-leave-btn">${icon("clock")}<span>${esc(t("leave.requestBtn"))}</span></button>
    ${manage && draftCount ? `<button class="button secondary" type="button" id="publish-all-shifts">${icon("check")}<span>${esc(t("roster.publishAll"))} (${draftCount})</span></button>` : ""}
    ${manage ? `<button class="button magic" type="button" id="add-shift-btn">${icon("plus")}<span>${esc(t("roster.addShift"))}</span></button>` : ""}`;

  const clockedTime = clocked?.clock_in ? new Intl.DateTimeFormat(i18n.locale(), {timeStyle: "short", timeZone: activeZone()}).format(new Date(clocked.clock_in)) : "";
  const clockBanner = `<section class="clock-banner ${clocked ? "is-in" : ""}">
    <div class="clock-meta"><span class="clock-dot" aria-hidden="true"></span><div><h2>${esc(clocked ? t("roster.clockedIn") : t("roster.clockedOut"))}</h2><p>${esc(clocked ? t("roster.clockedSince", {time: clockedTime}) : t("roster.clockHint"))}</p></div></div>
    <form id="clock-form" class="clock-actions">
      <button class="button ${clocked ? "secondary" : "magic"}" name="action" value="in" type="submit" ${clocked ? "disabled" : ""}>${icon("play")}<span>${esc(t("roster.clockIn"))}</span></button>
      <button class="button ${clocked ? "danger" : "ghost"}" name="action" value="out" type="submit" ${!clocked ? "disabled" : ""}>${icon("clock")}<span>${esc(t("roster.clockOut"))}</span></button>
      <span id="clock-result" class="micro" role="status"></span>
    </form>
  </section>`;

  const kpis = `<div class="kpi-row">
    ${metricCard({label: t("roster.totalShifts"), value: shifts.length, icon: "schedule"}, 0)}
    ${metricCard({label: t("status.published"), value: publishedCount, icon: "check"}, 1)}
    ${metricCard({label: t("finance.drafts"), value: draftCount, icon: "notes", alert: draftCount > 0}, 2)}
    ${metricCard({label: t("leave.pendingCount"), value: pendingLeave, icon: "alert", alert: pendingLeave > 0}, 3)}
  </div>`;

  const leaveLabels = {annual: t("leave.annual"), sick: t("leave.sick"), personal: t("leave.personal"), unpaid: t("leave.unpaid")};
  const calRows = staff.map((w) => {
    const fullName = `${w.first_name || ""} ${w.last_name || ""}`.trim();
    const face = brandKit().face(w.id) || `<span class="avatar sm" data-tone="${(Number(w.id) || 0) % 6}">${esc(initials(w.first_name, w.last_name))}</span>`;
    const cells = weekDays.map((d) => {
      const dayShifts = shifts.filter((s) => Number(s.staff_id) === Number(w.id) && s.shift_date === d.iso);
      const dayLeave = leave.filter((l) => Number(l.staff_id) === Number(w.id) && l.status !== "declined" && l.start_date <= d.iso && d.iso <= l.end_date);
      const shiftHtml = dayShifts.map((s) => {
        const dur = shiftHours(s.start_time, s.end_time);
        return `<div class="cal-shift ${s.status === "draft" ? "is-draft" : ""}"><b>${esc(s.start_time)}–${esc(s.end_time)}</b><small><span>${esc(dur)}</span>${s.status === "draft" && manage ? `<button type="button" class="cal-shift-pub" data-publish="${s.id}">${esc(t("roster.publish"))}</button>` : ""}</small></div>`;
      }).join("");
      const leaveHtml = dayLeave.map((l) => `<span class="cal-leave ${l.status === "pending" ? "is-pending" : (l.leave_type === "annual" ? "is-annual" : "")}">${esc(leaveLabels[l.leave_type] || l.leave_type)}${l.status === "pending" ? " ?" : ""}</span>`).join("");
      const addBtn = manage ? `<button type="button" class="cal-add" data-quick-shift="${w.id}|${d.iso}" aria-label="${esc(t("roster.addShift"))}">+</button>` : "";
      return `<td><div class="cal-cell">${leaveHtml}${shiftHtml}${addBtn}</div></td>`;
    }).join("");
    return `<tr><td class="cal-worker"><div class="cal-worker-box">${face}<div><b>${esc(fullName)}</b><span class="emp-code">${esc(w.employee_code || "")}</span></div></div></td>${cells}</tr>`;
  }).join("");

  const leaveRows = leave.map((l) => {
    const fullName = `${l.first_name || ""} ${l.last_name || ""}`.trim();
    return `<tr>
      <td><span class="who"><span class="emp-code">${esc(l.employee_code || "")}</span><strong>${esc(fullName)}</strong></span></td>
      <td><span class="cal-leave ${l.leave_type === "annual" ? "is-annual" : ""}">${esc(leaveLabels[l.leave_type] || l.leave_type)}</span></td>
      <td>${esc(formatDay(l.start_date))}${l.end_date !== l.start_date ? ` – ${esc(formatDay(l.end_date))}` : ""}</td>
      <td>${esc(l.reason || "—")}</td>
      <td>${pill(l.status)}</td>
      <td class="row-actions">${manage && l.status === "pending" ? `<button class="button sm" type="button" data-leave-dec="${l.id}|approved">${esc(t("finance.approve"))}</button><button class="button sm ghost danger" type="button" data-leave-dec="${l.id}|declined">${esc(t("leave.decline"))}</button>` : ""}</td>
    </tr>`;
  }).join("");

  const weekRangeLabel = `${weekDays[0].num} – ${weekDays[6].num}`;
  app.innerHTML = shell(t("nav.roster"), `${kpis}${clockBanner}
    <section class="card">
      <div class="roster-cal-bar">
        <div class="roster-week-nav">
          <button class="button sm secondary" type="button" id="week-prev">←</button>
          <button class="button sm secondary" type="button" id="week-now">${esc(t("roster.thisWeek"))}</button>
          <button class="button sm secondary" type="button" id="week-next">→</button>
          <span class="roster-week-label">${esc(weekRangeLabel)}</span>
        </div>
        <button class="button sm ghost" type="button" data-view="staff">${icon("staff")}<span>${esc(t("nav.staff"))}</span></button>
      </div>
      <div class="roster-cal-wrap">
        <table class="roster-cal">
          <thead><tr><th>${esc(t("roster.staffMember"))}</th>${weekDays.map((d) => `<th class="${d.iso === todayIso ? "is-today" : ""}">${esc(d.day)}<br><small>${esc(d.num)}</small></th>`).join("")}</tr></thead>
          <tbody>${calRows || `<tr><td colspan="8">${empty("roster.none")}</td></tr>`}</tbody>
        </table>
      </div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("clock")}</span>${esc(t("leave.sectionTitle"))} <span class="count">${leave.length}</span></h2></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("roster.staffMember"))}</th><th>${esc(t("leave.type"))}</th><th>${esc(t("roster.date"))}</th><th>${esc(t("leave.reason"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${leaveRows || `<tr><td colspan="6">${empty("leave.none")}</td></tr>`}</tbody></table></div>
    </section>`, headActions);

  app.querySelector("#week-prev")?.addEventListener("click", () => { playSound("tap"); state.rosterWeekOffset = weekOffset - 1; render(); });
  app.querySelector("#week-now")?.addEventListener("click", () => { playSound("tap"); state.rosterWeekOffset = 0; render(); });
  app.querySelector("#week-next")?.addEventListener("click", () => { playSound("tap"); state.rosterWeekOffset = weekOffset + 1; render(); });
  app.querySelector("#add-shift-btn")?.addEventListener("click", () => openShiftModal("", todayIso));
  app.querySelector("#request-leave-btn")?.addEventListener("click", openLeaveModal);
  app.querySelectorAll("[data-quick-shift]").forEach((btn) => btn.addEventListener("click", () => {
    const [sid, iso] = btn.dataset.quickShift.split("|");
    openShiftModal(sid, iso);
  }));
  app.querySelector("#clock-form").addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    event.preventDefault();
    try {
      await api("/api/clock", {method:"POST", body: JSON.stringify({action: button.value})});
      playSound(button.value === "in" ? "clockIn" : "clockOut");
      toast(button.value === "in" ? t("roster.clockedIn") : t("roster.clockedOut"), "good");
      render();
    } catch (err) { playSound("error"); toast(err.message, "bad"); }
  });
  app.querySelectorAll("[data-publish]").forEach((button) => button.addEventListener("click", async () => {
    await api(`/api/roster/${button.dataset.publish}/publish`, {method:"POST", body:"{}"});
    playSound("success");
    toast(t("roster.publishedToast"), "good");
    render();
  }));
  app.querySelector("#publish-all-shifts")?.addEventListener("click", async () => {
    for (const s of shifts.filter((x) => x.status === "draft")) await api(`/api/roster/${s.id}/publish`, {method:"POST", body:"{}"});
    playSound("success");
    toast(t("roster.publishedToast"), "good");
    render();
  });
  app.querySelectorAll("[data-leave-dec]").forEach((btn) => btn.addEventListener("click", async () => {
    const [lid, decision] = btn.dataset.leaveDec.split("|");
    await api(`/api/leave/${lid}/decision`, {method: "POST", body: JSON.stringify({decision})});
    playSound("success");
    toast(t("leave.updated"), "good");
    render();
  }));
}

async function timesheetsView() {
  const [data, staffRes] = await Promise.all([api("/api/timesheets"), api("/api/staff").catch(() => ({workers: []}))]);
  const entries = data.entries || [];
  const open = data.open_entry || null;
  const s = data.summary || {};
  const pcfg = data.payroll_settings || {pay_cycle: "fortnightly", auto_generate: true, super_rate_pct: 12.0, standard_day_hours: 8.0};
  const period = data.period || {start: "", end: "", cycle: pcfg.pay_cycle};
  const payslips = data.payslips || [];
  const canViewPay = Boolean(data.can_view_pay);

  const headActions = canViewPay ? `<a class="button secondary" href="/api/timesheets/csv" download>${esc(t("timesheets.exportCsv"))}</a>` : "";
  const clockedTime = open?.clock_in ? new Intl.DateTimeFormat(i18n.locale(), {timeStyle: "short", timeZone: activeZone()}).format(new Date(open.clock_in)) : "";
  const clockCard = `<section class="clock-banner ${open ? "is-in" : ""}">
    <div class="clock-meta"><span class="clock-dot" aria-hidden="true"></span><div><h2>${esc(open ? t("roster.clockedIn") : t("roster.clockedOut"))}</h2><p>${esc(open ? t("roster.clockedSince", {time: clockedTime}) : t("timesheets.clockHint"))}</p></div></div>
    <form id="ts-clock-form" class="clock-actions">
      <button class="button ${open ? "secondary" : "magic"}" name="action" value="in" type="submit" ${open ? "disabled" : ""}>${icon("play")}<span>${esc(t("roster.clockIn"))}</span></button>
      <button class="button ${open ? "danger" : "ghost"}" name="action" value="out" type="submit" ${!open ? "disabled" : ""}>${icon("clock")}<span>${esc(t("roster.clockOut"))}</span></button>
    </form>
  </section>`;

  const kpis = `<div class="kpi-row">
    ${metricCard({label: t("timesheets.activeNow"), value: s.active_now || 0, icon: "clock"}, 0)}
    ${metricCard({label: t("timesheets.totalHours"), value: Math.round((s.total_minutes || 0) / 60), icon: "schedule"}, 1)}
    ${canViewPay ? metricCard({label: t("timesheets.grossPay"), value: s.total_pay_cents || 0, kind: "money", icon: "wallet"}, 2) : ""}
    ${canViewPay ? metricCard({label: t("timesheets.estSuper"), value: s.total_super_cents || 0, kind: "money", icon: "trend"}, 3) : ""}
  </div>`;

  const cycleBar = canViewPay ? `<form id="payroll-cycle-form" class="inline-bar" style="padding:12px 16px;border-bottom:1px solid var(--border);display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end">
    <label class="field" style="min-width:150px;margin:0">${esc(t("payroll.cycle"))}
      <select class="input" name="pay_cycle">
        <option value="weekly" ${pcfg.pay_cycle === "weekly" ? "selected" : ""}>${esc(t("payroll.weekly"))}</option>
        <option value="fortnightly" ${pcfg.pay_cycle === "fortnightly" ? "selected" : ""}>${esc(t("payroll.fortnightly"))}</option>
        <option value="monthly" ${pcfg.pay_cycle === "monthly" ? "selected" : ""}>${esc(t("payroll.monthly"))}</option>
      </select>
    </label>
    <label class="field" style="max-width:110px;margin:0">${esc(t("payroll.superPct"))}<input class="input" name="super_rate_pct" type="number" step="0.5" min="0" max="30" value="${esc(pcfg.super_rate_pct)}"></label>
    <label class="field" style="max-width:120px;margin:0">${esc(t("payroll.dayHours"))}<input class="input" name="standard_day_hours" type="number" step="0.5" min="1" max="16" value="${esc(pcfg.standard_day_hours)}"></label>
    <label class="check" style="margin:0 0 8px"><input type="checkbox" name="auto_generate" ${pcfg.auto_generate ? "checked" : ""}><span>${esc(t("payroll.autoGenerate"))}</span></label>
    <button class="button sm magic" type="submit">${esc(t("common.save"))}</button>
    <span class="micro" style="margin-left:auto">${esc(t("payroll.activePeriod", {start: period.start, end: period.end}))}</span>
  </form>` : `<div style="padding:10px 16px;border-bottom:1px solid var(--border)"><span class="micro">${esc(t("payroll.activePeriod", {start: period.start, end: period.end}))}</span></div>`;

  const payrollRows = payslips.map((w) => {
    const leaveSummary = [
      w.annual_leave_days ? `${w.annual_leave_days}d ${t("leave.annual")}` : "",
      w.sick_leave_days ? `${w.sick_leave_days}d ${t("leave.sick")}` : "",
      w.personal_leave_days ? `${w.personal_leave_days}d ${t("leave.personal")}` : "",
      w.unpaid_leave_days ? `${w.unpaid_leave_days}d ${t("leave.unpaid")}` : "",
    ].filter(Boolean).join(" · ") || "—";
    return `<tr>
      <td><span class="who"><span class="emp-code">${esc(w.employee_code)}</span><strong>${esc(w.name)}</strong></span></td>
      <td class="num">${Number(w.worked_hours || 0).toFixed(2)}h</td>
      <td><span class="micro">${esc(leaveSummary)}</span></td>
      ${canViewPay ? `<td class="num">${cash(w.hourly_rate_cents || 0)}</td><td class="num">${cash(w.super_cents || 0)}</td><td class="num"><strong>${cash(w.gross_pay_cents || 0)}</strong></td><td class="row-actions"><a class="button sm secondary" href="/api/payroll/payslip/${w.staff_id}/print?start=${encodeURIComponent(period.start)}&end=${encodeURIComponent(period.end)}" target="_blank" rel="noopener">${icon("finance")}${esc(t("timesheets.payslip"))}</a></td>` : ""}
    </tr>`;
  }).join("");

  const logRows = entries.map((e) => `<tr>
    <td><span class="who"><span class="emp-code">${esc(e.employee_code || "")}</span><strong>${esc(`${e.first_name || ""} ${e.last_name || ""}`.trim())}</strong></span></td>
    <td>${esc(formatDay(String(e.clock_in || "").slice(0, 10)))}<span class="micro">${esc(String(e.clock_in || "").slice(11, 16))}${e.clock_out ? ` – ${esc(String(e.clock_out).slice(11, 16))}` : ""}</span></td>
    <td class="num">${e.duration_minutes ? `${(Number(e.duration_minutes) / 60).toFixed(2)}h` : "—"}</td>
    ${canViewPay ? `<td class="num">${cash(e.gross_pay_cents || 0)}</td>` : ""}
    <td>${pill(e.status)}</td>
  </tr>`).join("");

  app.innerHTML = shell(t("nav.timesheets"), `${kpis}${clockCard}
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("wallet")}</span>${esc(t("timesheets.payrollTitle"))}</h2></div>${cycleBar}
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("roster.staffMember"))}</th><th class="num">${esc(t("timesheets.hours"))}</th><th>${esc(t("payroll.leaveTimeOff"))}</th>${canViewPay ? `<th class="num">${esc(t("staff.hourlyRate"))}</th><th class="num">${esc(t("timesheets.estSuper"))}</th><th class="num">${esc(t("timesheets.grossPay"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th>` : ""}</tr></thead><tbody>${payrollRows || `<tr><td colspan="${canViewPay ? 7 : 3}">${empty("timesheets.none")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("clock")}</span>${esc(t("timesheets.logTitle"))} <span class="count">${entries.length}</span></h2></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("roster.staffMember"))}</th><th>${esc(t("roster.date"))}</th><th class="num">${esc(t("timesheets.hours"))}</th>${canViewPay ? `<th class="num">${esc(t("timesheets.grossPay"))}</th>` : ""}<th>${esc(t("common.status"))}</th></tr></thead><tbody>${logRows || `<tr><td colspan="${canViewPay ? 5 : 4}">${empty("timesheets.none")}</td></tr>`}</tbody></table></div>
    </section>`, headActions);

  app.querySelector("#payroll-cycle-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    await api("/api/payroll/settings", {method: "PUT", body: JSON.stringify({
      pay_cycle: f.get("pay_cycle"),
      auto_generate: f.get("auto_generate") === "on",
      super_rate_pct: Number(f.get("super_rate_pct") || 0),
      standard_day_hours: Number(f.get("standard_day_hours") || 8),
    })});
    playSound("success");
    toast(t("payroll.saved"), "good");
    render();
  });

  app.querySelector("#ts-clock-form").addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    event.preventDefault();
    button.disabled = true;
    try {
      const res = await api("/api/clock", {method: "POST", body: JSON.stringify({action: button.value})});
      playSound(button.value === "in" ? "clockIn" : "clockOut");
      const msg = button.value === "in"
        ? t("roster.clockedIn")
        : `${t("roster.clockedOut")} · ${((res.duration_minutes || 0) / 60).toFixed(2)}h`;
      toast(msg, "good");
      render();
    } catch (err) { button.disabled = false; playSound("error"); toast(err.message, "bad"); }
  });
}

async function emailsView() {
  const data = await api("/api/business-emails");
  const inbox = data.inbox || [];
  const sent = data.sent || [];
  const tab = state.emailTab || "sent";

  const openCompose = () => {
    playSound("tap");
    openDialog(`<h2>${esc(t("emails.compose"))}</h2>
      <label class="field">${esc(t("emails.to"))}<input class="input" name="to_address" type="email" required placeholder="client@example.com"></label>
      <label class="field">${esc(t("emails.subject"))}<input class="input" name="subject" maxlength="200" required></label>
      <label class="field">${esc(t("notices.message"))}<textarea class="textarea" name="body" maxlength="4000" required></textarea></label>`,
    async (f) => {
      await api("/api/business-emails", {method: "POST", body: JSON.stringify({
        to_address: f.get("to_address"), subject: f.get("subject"), body: f.get("body"),
      })});
      playSound("success");
      toast(t("emails.sentToast"), "good");
    });
  };

  const headActions = `<button class="button magic" type="button" id="compose-email-btn">${icon("plus")}<span>${esc(t("emails.compose"))}</span></button>`;
  const rows = tab === "inbox"
    ? inbox.map((m, idx) => `<tr class="client-row" data-read-email="inbox|${idx}"><td><strong>${esc(m.name)}</strong><span class="micro">${esc(m.email)}</span></td><td>${esc(String(m.message || "").slice(0, 90))}</td><td>${pill(m.status)}</td><td>${esc(formatDay(String(m.created_at || "").slice(0, 10)))}</td></tr>`).join("")
    : sent.map((m, idx) => `<tr class="client-row" data-read-email="sent|${idx}"><td><strong>${esc(m.to_address)}</strong></td><td>${esc(m.subject)}<span class="micro">${esc(String(m.body || "").slice(0, 80))}</span></td><td>${pill(m.status)}</td><td>${esc(formatDay(String(m.created_at || "").slice(0, 10)))}</td></tr>`).join("");

  app.innerHTML = shell(t("nav.emails"), `<section class="card table-card">
    <div class="finance-bar">
      <div class="chip-row" role="group">
        <button type="button" class="chip" data-email-tab="sent" aria-pressed="${tab === "sent"}">${esc(t("emails.sentTab"))} <b>${sent.length}</b></button>
        <button type="button" class="chip" data-email-tab="inbox" aria-pressed="${tab === "inbox"}">${esc(t("emails.inboxTab"))} <b>${inbox.length}</b></button>
      </div>
    </div>
    <div class="table-wrap"><table class="table"><thead><tr><th>${esc(tab === "inbox" ? t("emails.from") : t("emails.to"))}</th><th>${esc(t("emails.subject"))}</th><th>${esc(t("common.status"))}</th><th>${esc(t("roster.date"))}</th></tr></thead><tbody>${rows || `<tr><td colspan="4">${empty("emails.none")}</td></tr>`}</tbody></table></div>
  </section>`, headActions);

  app.querySelector("#compose-email-btn")?.addEventListener("click", openCompose);
  app.querySelectorAll("[data-email-tab]").forEach((btn) => btn.addEventListener("click", () => {
    playSound("tap");
    state.emailTab = btn.dataset.emailTab;
    render();
  }));
  app.querySelectorAll("[data-read-email]").forEach((row) => row.addEventListener("click", () => {
    const [src, idx] = row.dataset.readEmail.split("|");
    const item = (src === "inbox" ? inbox : sent)[Number(idx)];
    if (!item) return;
    playSound("tap");
    const d = document.createElement("dialog");
    d.className = "sheet-dialog";
    const heading = src === "inbox" ? `${item.name} (${item.email})` : item.subject;
    const sub = src === "inbox" ? (item.phone || "") : `To: ${item.to_address}`;
    const bodyText = src === "inbox" ? item.message : item.body;
    d.innerHTML = `<div class="stack"><h2>${esc(heading)}</h2><p class="micro">${esc(sub)}</p><div class="email-preview">${esc(bodyText || "")}</div><div class="row-actions"><button class="button secondary" type="button" data-close>${esc(t("common.cancel"))}</button></div></div>`;
    document.body.appendChild(d);
    d.querySelector("[data-close]").addEventListener("click", () => { d.close(); d.remove(); });
    d.showModal();
  }));
}

async function notesView() {
  const people = await api("/api/participants");
  app.innerHTML = shell(t("nav.notes"), `<form id="note-form" class="panel"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)} ${esc(person.last_name)}</option>`).join("")}</select></label><label class="field">${esc(t("notes.note"))}<textarea class="textarea" name="note" required></textarea></label><label><input type="checkbox" name="flagged"> ${esc(t("notes.flag"))}</label><button class="button" type="submit">${esc(t("notes.save"))}</button><div id="note-list"></div></form>`);
  async function load(id) {
    const data = await api(`/api/participants/${id}/notes`);
    document.querySelector("#note-list").innerHTML = data.notes.map((note) => `<p>${note.flagged ? `${esc(t("notes.flagged"))} ` : ""}${esc(note.note)}</p>`).join("") || empty("notes.none");
  }
  const select = app.querySelector("[name=participant_id]");
  if (select?.value) load(select.value);
  select?.addEventListener("change", () => load(select.value));
  app.querySelector("#note-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    await api(`/api/participants/${data.get("participant_id")}/notes`, {method:"POST", body: JSON.stringify({note: data.get("note"), flagged: data.get("flagged") === "on"})});
    event.target.note.value = "";
    load(data.get("participant_id"));
  });
}

async function logView() {
  const data = await api("/api/lesson-log");
  app.innerHTML = shell(t("nav.log", {session: label("session")}), `<div class="panel"><table class="table"><thead><tr><th>${esc(t("roster.date"))}</th><th>${esc(label("session"))}</th><th>${esc(t("log.present"))}</th><th>${esc(t("log.late"))}</th><th>${esc(t("log.absent"))}</th></tr></thead><tbody>${data.entries.map((row) => `<tr><td>${esc(formatDay(row.occurrence_date))}</td><td>${esc(row.title)}</td><td>${esc(numberFormat(row.present))}</td><td>${esc(numberFormat(row.late))}</td><td>${esc(numberFormat(row.absent))}</td></tr>`).join("") || `<tr><td colspan="5">${empty("log.none")}</td></tr>`}</tbody></table></div>`);
}

async function noticeView() {
  const data = await api("/api/notices");
  app.innerHTML = shell(t("nav.notices"), `<div class="panel">${data.notices.map((notice) => `<article class="slot"><div><h3>${esc(notice.title)} ${pill(notice.status)}</h3><p>${esc(notice.body)}</p>${notice.status==="held" ? `<button class="button" type="button" data-approve-notice="${notice.id}">${esc(t("notices.approve"))}</button>` : ""}</div></article>`).join("") || empty("notices.none")}
    <form id="notice-form"><label class="field">${esc(t("notices.titleField"))}<input class="input" name="title" required></label><label class="field">${esc(t("notices.message"))}<textarea class="textarea" name="body" required></textarea></label><label class="field">${esc(t("notices.audience"))}<select class="input" name="audience"><option value="families">${esc(t("notices.families"))}</option><option value="staff">${esc(t("notices.staff"))}</option><option value="all">${esc(t("notices.everyone"))}</option></select></label><label class="field">${esc(t("notices.channel"))}<select class="input" name="channel"><option value="in_app">${esc(t("notices.inApp"))}</option><option value="email">${esc(t("notices.emailHeld"))}</option></select></label><button class="button" type="submit">${esc(t("notices.create"))}</button></form></div>`);
  app.querySelector("#notice-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/notices", {method:"POST", body: JSON.stringify(Object.fromEntries(new FormData(event.target)))});
    render();
  });
  app.querySelectorAll("[data-approve-notice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/notices/${button.dataset.approveNotice}/approve`, {method:"POST", body:"{}"}); render(); }));
}

const toCents = (value) => Math.round((Number(String(value ?? "").replace(/,/g, "")) || 0) * 100);
const centsToInput = (cents) => ((Number(cents) || 0) / 100).toFixed(2);
const isOwner = () => state.session?.user?.role === "owner";
const isManager = () => ["owner", "manager"].includes(state.session?.user?.role);

function openDialog(html, onSubmit) {
  const dialog = document.createElement("dialog");
  dialog.className = "sheet-dialog";
  dialog.innerHTML = `<form method="dialog" class="stack">${html}<p class="error" role="alert" data-dialog-error></p><div class="row-actions"><button class="button" type="submit" value="ok">${esc(t("common.save"))}</button><button class="button secondary" type="button" data-dialog-cancel>${esc(t("common.cancel"))}</button></div></form>`;
  const heading = dialog.querySelector("h2");
  if (heading) dialog.setAttribute("aria-label", heading.textContent);
  document.body.appendChild(dialog);
  const form = dialog.querySelector("form");
  const save = form.querySelector('[type="submit"]');
  const cancel = form.querySelector("[data-dialog-cancel]");
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  dialog.addEventListener("cancel", (event) => {
    if (save.disabled) event.preventDefault();
  });
  cancel.addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    save.disabled = cancel.disabled = true;
    form.setAttribute("aria-busy", "true");
    const error = form.querySelector("[data-dialog-error]");
    error.textContent = "";
    try {
      await onSubmit(new FormData(form));
    } catch (err) {
      error.textContent = err.message;
      save.disabled = cancel.disabled = false;
      form.removeAttribute("aria-busy");
      save.focus();
      return;
    }
    dialog.close();
    render();
  });
  dialog.showModal();
}

function paymentDialog(invoice) {
  const today = new Date().toISOString().slice(0, 10);
  const methods = ["bank", "payid", "card", "stripe", "apple_pay", "google_pay", "cash", "link", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
  openDialog(`<h2>${esc(t("payments.record"))}</h2><p>${esc(invoice.number || "")} · ${esc(t("invoice.balance"))} ${esc(money(invoice.balance_cents))}</p>
    <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" value="${esc(centsToInput(invoice.balance_cents))}" required></label>
    <label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label>
    <label class="field">${esc(t("payments.date"))}<input class="input" name="received_on" type="date" value="${today}"></label>
    <label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference" maxlength="120"></label>
    <label class="field"><span>${esc(t("payments.isRefund"))}</span><input type="checkbox" name="refund"></label>`,
  async (data) => {
    await api(`/api/invoices/${invoice.id}/payments`, {method: "POST", body: JSON.stringify({
      amount_cents: toCents(data.get("amount")), method: data.get("method"), reference: data.get("reference") || "",
      received_on: data.get("received_on") || "", kind: data.get("refund") === "on" ? "refund" : "payment"})});
  });
}

function lineRow(index, taxOn, taxLabel) {
  return `<div class="line-row" data-line="${index}"><label class="field">${esc(t("finance.description"))}<input class="input" name="desc" required></label><label class="field">${esc(t("invoice.qty"))}<input class="input" name="qty" inputmode="decimal" value="1"></label><label class="field">${esc(t("invoice.unit"))}<input class="input" name="unit" inputmode="decimal" placeholder="0.00" required></label>${taxOn ? `<label class="check"><input type="checkbox" name="taxable" checked> ${esc(taxLabel || state.config.tax_label || "Tax")}</label>` : "<span></span>"}<button class="button ghost" type="button" data-remove-line aria-label="${esc(t("invoice.removeLine"))}">×</button></div>`;
}

async function financeView() {
  const manage = isManager();
  if (!manage) return clientInvoicesView();
  const [data, clients, taxCfg, payments, catalog] = await Promise.all([
    api("/api/invoices"), api("/api/clients"), api("/api/tax-settings"), api("/api/payments"),
    api("/api/catalog").catch(() => ({items: []})),
  ]);
  const catItems = catalog.items || [];
  const summary = data.summary || {};
  const taxOn = taxCfg.tax_registered && taxCfg.tax_rate_bp > 0;
  const clientName = (row) => `${row.client_first_name || ""} ${row.client_last_name || ""}`.trim();
  const invoices = data.invoices || [];
  const countBy = (st) => invoices.filter((r) => r.payment_status === st).length;
  const openCount = invoices.filter((r) => ["unpaid", "partial", "overdue"].includes(r.payment_status)).length;
  const rows = invoices.map((invoice) => {
    const status = invoice.payment_status;
    const actions = [
      `<a class="button sm ghost" href="/invoices/${invoice.id}/print" target="_blank" rel="noopener">${icon("eye")}${esc(t("invoice.view"))}</a>`,
      status === "draft" ? `<button class="button sm magic" type="button" data-approve-invoice="${invoice.id}">${esc(t("finance.approve"))}</button>` : "",
      invoice.status === "approved" && status !== "void" ? `<button class="button sm" type="button" data-send-invoice="${invoice.id}">${esc(t("finance.send"))}</button>` : "",
      ["unpaid", "partial", "overdue"].includes(status) ? `<button class="button sm secondary" type="button" data-pay="${invoice.id}">${esc(t("payments.record"))}</button>` : "",
      ["paid", "partial", "part_refunded", "overdue", "unpaid"].includes(status) && (invoice.paid_cents || 0) > 0 ? `<button class="button sm ghost" type="button" data-refund-invoice="${invoice.id}">${esc(t("refunds.refund"))}</button>` : "",
      data.payments_enabled && status !== "void" ? `<button class="button sm ghost" type="button" data-pay-link="${invoice.id}">${esc(t("finance.attach"))}</button>` : "",
      status !== "void" && !invoice.paid_cents ? `<button class="button sm ghost danger" type="button" data-void="${invoice.id}">${esc(t("invoice.void"))}</button>` : "",
    ].join("");
    const balSub = invoice.balance_cents > 0 && invoice.balance_cents !== invoice.amount_cents
      ? `<span class="micro">${esc(t("invoice.balance"))}: ${cash(invoice.balance_cents)}</span>`
      : "";
    const dueSub = invoice.due_date ? `<span class="micro">${esc(formatDay(invoice.due_date))}</span>` : "";
    return `<tr data-inv-status="${esc(status)}" data-row-text="${esc(`${invoice.number || ""} ${clientName(invoice)} ${invoice.description} ${status}`.toLowerCase())}"><td data-sort="${esc(invoice.number || "")}"><strong class="inv-num">${esc(invoice.number || t("invoice.noNumber"))}</strong><span class="inv-desc">${esc(invoice.description)}</span></td><td><span class="who"><span class="avatar sm" data-uid="${Number(invoice.family_id) || ""}" data-tone="${(Number(invoice.family_id) || 0) % 6}">${esc(initials(invoice.client_first_name, invoice.client_last_name))}</span>${esc(clientName(invoice))}</span></td><td class="num" data-sort="${invoice.amount_cents}"><strong>${cash(invoice.amount_cents)}</strong>${balSub}</td><td data-sort="${esc(invoice.due_date || "")}">${pill(status)}${dueSub}</td><td class="row-actions">${actions}</td></tr>`;
  }).join("");
  const options = clients.clients.map((c) => `<option value="${c.id}">${esc(`${c.first_name} ${c.last_name}`.trim())} · ${esc(c.email)}</option>`).join("");
  const paymentRows = payments.payments.slice(0, 20).map((p) => `<tr><td>${esc(formatDay(p.received_on))}</td><td>${esc(`${p.first_name || ""} ${p.last_name || ""}`.trim())}</td><td>${pill(p.kind)} ${esc(t(`status.${p.method}`))}</td><td class="num" data-sort="${p.kind === "refund" ? -p.amount_cents : p.amount_cents}">${cash(p.kind === "refund" ? -p.amount_cents : p.amount_cents)}</td><td><span class="mono">${esc(p.invoice_number || "")}</span></td><td class="row-actions"><a class="button sm ghost" href="/receipts/${p.id}/print" target="_blank" rel="noopener">${esc(t("invoice.receipt"))}</a>${p.voided_at ? pill("void") : `<button class="button sm ghost danger" type="button" data-void-payment="${p.id}">${esc(t("invoice.void"))}</button>`}</td></tr>`).join("");
  const headActions = `<button class="button secondary" type="button" id="quick-charge-btn">${icon("bolt")}<span>${esc(t("finance.quickCharge"))}</span></button><a class="button magic" href="#invoice-form">${icon("plus")}<span>${esc(t("finance.newInvoice"))}</span></a>`;
  const statusChips = `<div class="finance-bar">
    <div class="chip-row" role="group" aria-label="${esc(t("common.status"))}">
      <button type="button" class="chip" data-inv-filter="all" aria-pressed="true">${esc(t("common.all"))} <b>${invoices.length}</b></button>
      <button type="button" class="chip" data-inv-filter="open" aria-pressed="false">${esc(t("status.unpaid"))} <b>${openCount}</b></button>
      <button type="button" class="chip" data-inv-filter="overdue" aria-pressed="false">${esc(t("status.overdue"))} <b>${countBy("overdue")}</b></button>
      <button type="button" class="chip" data-inv-filter="paid" aria-pressed="false">${esc(t("status.paid"))} <b>${countBy("paid")}</b></button>
      <button type="button" class="chip" data-inv-filter="draft" aria-pressed="false">${esc(t("status.draft"))} <b>${countBy("draft")}</b></button>
    </div>
    <label class="search-box">${icon("search")}<input type="search" data-filter-rows placeholder="${esc(t("finance.search"))}" aria-label="${esc(t("finance.search"))}"></label>
  </div>`;
  app.innerHTML = shell(t("nav.invoices"), `<div class="kpi-row">${metricCard({label: t("home.outstanding"), value: summary.outstanding_cents, kind: "money", icon: "wallet"}, 0)}${metricCard({label: t("home.overdue"), value: summary.overdue_cents, kind: "money", alert: summary.overdue_cents > 0}, 1)}${metricCard({label: t("home.receivedMonth"), value: summary.received_month_cents, kind: "money", icon: "trend"}, 2)}${metricCard({label: t("finance.drafts"), value: countBy("draft"), icon: "finance"}, 3)}</div>
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("finance")}</span>${esc(t("nav.invoices"))} <span class="count">${esc(numberFormat(invoices.length))}</span></h2><p class="micro">${esc(taxOn ? t("finance.taxOn", {tax: taxCfg.tax_label, number: taxCfg.business_number ? `${taxCfg.business_number_label || ""} ${taxCfg.business_number}`.trim() : "—"}) : t("finance.taxOff"))}</p></div>${statusChips}
    <div class="table-wrap"><table class="table sortable" id="invoices-table"><thead><tr><th>${esc(t("invoice.number"))}</th><th>${esc(label("family"))}</th><th class="num">${esc(t("invoice.total"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${rows || `<tr><td colspan="5">${empty("finance.none")}</td></tr>`}</tbody></table></div></section>
    <form id="invoice-form" class="card form-card"><div class="card-head"><h2><span class="card-icon">${icon("plus")}</span>${esc(t("finance.newInvoice"))}</h2></div>
      <label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${options}</select></label>
      <div class="catalog-bar">
        <select class="input" id="catalog-pick" aria-label="${esc(t("catalog.pick"))}">
          <option value="">${esc(t("catalog.pick"))}</option>
          ${catItems.map((it) => `<option value="${it.id}">${esc(it.name)} — ${esc(money(it.unit_cents))}</option>`).join("")}
        </select>
        <button class="button secondary sm" type="button" id="catalog-insert">${icon("plus")}<span>${esc(t("catalog.insert"))}</span></button>
        <button class="button ghost sm" type="button" id="catalog-save">${esc(t("catalog.saveNew"))}</button>
      </div>
      <div class="line-grid" id="lines">${lineRow(0, taxOn, taxCfg.tax_label)}</div>
      <div class="row-actions"><button class="button secondary sm" type="button" id="add-line">${icon("plus")}${esc(t("invoice.addLine"))}</button></div>
      <label class="field">${esc(t("invoice.notes"))}<textarea class="textarea" name="notes" maxlength="1000"></textarea></label>
      <p class="inv-composer-summary" id="invoice-preview" aria-live="polite"></p>
      <p class="error" id="invoice-error" role="alert"></p>
      <div class="row-actions">
        <button class="button magic" type="submit" name="mode" value="issue">${esc(t("finance.createIssue"))}</button>
        <button class="button secondary" type="submit" name="mode" value="draft">${esc(t("finance.draft"))}</button>
      </div></form>
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("wallet")}</span>${esc(t("payments.recent"))}</h2></div><div class="table-wrap"><table class="table sortable"><thead><tr><th>${esc(t("payments.date"))}</th><th>${esc(label("family"))}</th><th>${esc(t("invoice.method"))}</th><th class="num">${esc(t("finance.amount"))}</th><th>${esc(t("invoice.number"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${paymentRows || `<tr><td colspan="6">${empty("payments.none")}</td></tr>`}</tbody></table></div></section>`, headActions);
  app.querySelector("#quick-charge-btn")?.addEventListener("click", () => {
    playSound("tap");
    const todayIso = new Date().toISOString().slice(0, 10);
    const methods = ["card", "apple_pay", "google_pay", "stripe", "payid", "bank", "cash", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
    openDialog(`<h2>${esc(t("finance.quickCharge"))}</h2>
      <p class="micro">${esc(t("finance.quickChargeHint"))}</p>
      <label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${options}</select></label>
      <label class="field">${esc(t("invoice.description"))}<input class="input" name="description" maxlength="160" placeholder="e.g. Walk-in session, Product sale" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label>
      </div>
      <label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference" maxlength="120" placeholder="e.g. POS terminal, Cash"></label>`,
    async (f) => {
      const amountCents = toCents(f.get("amount"));
      const inv = await api("/api/invoices", {method: "POST", body: JSON.stringify({
        family_id: Number(f.get("family_id")),
        lines: [{description: f.get("description"), quantity: 1, unit_cents: amountCents, taxable: taxOn}],
        notes: f.get("reference") || "",
      })});
      await api(`/api/invoices/${inv.id}/approve`, {method: "POST", body: "{}"});
      await api(`/api/invoices/${inv.id}/payments`, {method: "POST", body: JSON.stringify({
        amount_cents: inv.amount_cents || amountCents,
        method: f.get("method") || "card",
        received_on: todayIso,
        reference: f.get("reference") || "Quick charge",
      })});
      playSound("success");
      toast(t("finance.quickChargeDone"), "good");
    });
  });
  app.querySelectorAll("[data-inv-filter]").forEach((chip) => chip.addEventListener("click", () => {
    playSound("tap");
    const want = chip.dataset.invFilter;
    app.querySelectorAll("[data-inv-filter]").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    app.querySelectorAll("#invoices-table tbody tr[data-inv-status]").forEach((row) => {
      const st = row.dataset.invStatus;
      const show = want === "all" || (want === "open" ? ["unpaid", "partial", "overdue"].includes(st) : st === want);
      row.hidden = !show;
    });
  }));
  const form = app.querySelector("#invoice-form");
  const lines = form.querySelector("#lines");
  const rate = taxOn ? taxCfg.tax_rate_bp / 10000 : 0;
  const preview = () => {
    let total = 0, taxable = 0;
    lines.querySelectorAll(".line-row").forEach((row) => {
      const amount = Math.round((Number(row.querySelector("[name=qty]").value) || 0) * toCents(row.querySelector("[name=unit]").value));
      total += amount;
      if (row.querySelector("[name=taxable]")?.checked) taxable += amount;
    });
    let tax = 0;
    if (rate) tax = taxCfg.prices_include_tax ? Math.round(taxable * rate / (1 + rate)) : Math.round(taxable * rate);
    const grand = rate && !taxCfg.prices_include_tax ? total + tax : total;
    form.querySelector("#invoice-preview").textContent = rate ? t("invoice.previewTax", {total: money(grand), tax: money(tax), label: taxCfg.tax_label}) : t("invoice.preview", {total: money(grand)});
  };
  form.addEventListener("input", preview);
  form.querySelector("#add-line").addEventListener("click", () => { lines.insertAdjacentHTML("beforeend", lineRow(lines.children.length, taxOn, taxCfg.tax_label)); });
  form.querySelector("#catalog-insert")?.addEventListener("click", () => {
    const id = form.querySelector("#catalog-pick")?.value;
    const item = catItems.find((c) => String(c.id) === String(id));
    if (!item) return;
    playSound("tap");
    let target = [...lines.querySelectorAll(".line-row")].find((r) => !r.querySelector("[name=desc]").value.trim());
    if (!target) {
      lines.insertAdjacentHTML("beforeend", lineRow(lines.children.length, taxOn, taxCfg.tax_label));
      target = lines.lastElementChild;
    }
    target.querySelector("[name=desc]").value = item.description ? `${item.name} — ${item.description}` : item.name;
    target.querySelector("[name=unit]").value = centsToInput(item.unit_cents);
    const taxBox = target.querySelector("[name=taxable]");
    if (taxBox) taxBox.checked = Boolean(item.taxable);
    preview();
  });
  form.querySelector("#catalog-save")?.addEventListener("click", () => {
    playSound("tap");
    openDialog(`<h2>${esc(t("catalog.saveNew"))}</h2>
      <label class="field">${esc(t("catalog.name"))}<input class="input" name="name" maxlength="120" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("invoice.unit"))}<input class="input" name="unit" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">${esc(t("catalog.sku"))}<input class="input" name="sku" maxlength="40"></label>
      </div>
      <label class="field">${esc(t("finance.description"))}<input class="input" name="description" maxlength="300"></label>
      <label class="check"><input type="checkbox" name="taxable" checked> ${esc(taxCfg.tax_label || "Tax")}</label>`,
    async (f) => {
      await api("/api/catalog", {method: "POST", body: JSON.stringify({
        name: f.get("name"), sku: f.get("sku") || "", description: f.get("description") || "",
        unit_cents: toCents(f.get("unit")), taxable: f.get("taxable") === "on",
      })});
      playSound("success");
      toast(t("catalog.saved"), "good");
    });
  });
  lines.addEventListener("click", (event) => { if (event.target.matches("[data-remove-line]") && lines.children.length > 1) { event.target.closest(".line-row").remove(); preview(); } });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const mode = event.submitter?.value || "issue";
    const body = {family_id: Number(form.family_id.value), notes: form.notes.value, lines: [...lines.querySelectorAll(".line-row")].map((row) => ({
      description: row.querySelector("[name=desc]").value, quantity: Number(row.querySelector("[name=qty]").value) || 1,
      unit_cents: toCents(row.querySelector("[name=unit]").value), taxable: row.querySelector("[name=taxable]") ? row.querySelector("[name=taxable]").checked : true}))};
    try {
      const created = await api("/api/invoices", {method: "POST", body: JSON.stringify(body)});
      if (mode === "issue") {
        await api(`/api/invoices/${created.id}/approve`, {method: "POST", body: "{}"});
        await api(`/api/invoices/${created.id}/send`, {method: "POST", body: "{}"});
        toast(t("invoice.done"), "good");
      }
      playSound("success");
      render();
    } catch (err) { playSound("error"); form.querySelector("#invoice-error").textContent = err.message; }
  });
  const byId = Object.fromEntries(data.invoices.map((row) => [String(row.id), row]));
  const act = (selector, handler) => app.querySelectorAll(selector).forEach((button) => button.addEventListener("click", async () => {
    try { await handler(button); } catch (err) { playSound("error"); toast(err.message, "bad"); }
  }));
  act("[data-approve-invoice]", async (b) => { await api(`/api/invoices/${b.dataset.approveInvoice}/approve`, {method: "POST", body: "{}"}); playSound("success"); render(); });
  act("[data-send-invoice]", async (b) => { const r = await api(`/api/invoices/${b.dataset.sendInvoice}/send`, {method: "POST", body: "{}"}); playSound("success"); toast(r.delivery || t("invoice.done"), "good"); render(); });
  act("[data-void]", async (b) => { if (!window.confirm(t("invoice.voidConfirm"))) return; await api(`/api/invoices/${b.dataset.void}/void`, {method: "POST", body: "{}"}); render(); });
  act("[data-void-payment]", async (b) => { if (!window.confirm(t("payments.voidConfirm"))) return; await api(`/api/payments/${b.dataset.voidPayment}/void`, {method: "POST", body: "{}"}); render(); });
  act("[data-pay]", async (b) => paymentDialog(byId[b.dataset.pay]));
  act("[data-refund-invoice]", async (b) => { const packs = await api("/api/credit-packs").catch(() => ({packs: []})); refundDialog({invoices: data.invoices, packs: packs.packs, invoiceId: b.dataset.refundInvoice}); });
  bindRowFilter();
  act("[data-pay-link]", async (b) => {
    const note = window.prompt(t("finance.prompt"));
    if (note === null) return;
    await api(`/api/invoices/${b.dataset.payLink}/payment-link`, {method: "POST", body: JSON.stringify({note})}); render();
  });
}

async function treasuryView() {
  const data = await api("/api/treasury");
  const s = data.summary || {};
  const bank = data.bank_account || null;
  const txs = data.transactions || [];
  const payouts = data.payouts || [];
  const staffList = data.staff_list || [];
  const invList = data.invoices_list || [];
  const kindLabels = {
    deposit: t("treasury.kindDeposit"),
    withdrawal: t("treasury.kindWithdrawal"),
    tax_reserve: t("treasury.kindTaxReserve"),
    transfer: t("treasury.kindTransfer"),
  };
  const payoutLabels = {
    staff_pay: t("treasury.payStaff"),
    invoice_pay: t("treasury.payInvoice"),
    refund: t("treasury.payRefund"),
    supplier_bill: t("treasury.payBill"),
  };
  const defaultAcct = bank ? `${bank.bank_name} — ${bank.account_label}` : "Business Operating";
  const countBy = (k) => txs.filter((r) => r.kind === k).length;

  const openBankModal = () => {
    playSound("tap");
    const openDollars = bank ? (Number(bank.opening_balance_cents || 0) / 100).toFixed(2) : "0.00";
    openDialog(`<h2>${esc(bank ? t("treasury.editBank") : t("treasury.linkBank"))}</h2>
      <p class="micro">${esc(t("treasury.bankHint"))}</p>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.bankName"))}<input class="input" name="bank_name" value="${esc(bank?.bank_name || "")}" placeholder="e.g. Commonwealth Bank, Chase, Barclays" maxlength="80" required></label>
        <label class="field">${esc(t("treasury.accountLabel"))}<input class="input" name="account_label" value="${esc(bank?.account_label || "Main Business Account")}" maxlength="80" required></label>
      </div>
      <label class="field">${esc(t("treasury.accountHolder"))}<input class="input" name="account_holder" value="${esc(bank?.account_holder || "")}" maxlength="100" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.routingCode"))}<input class="input" name="routing_code" value="${esc(bank?.routing_code || "")}" placeholder="BSB / Routing / Sort code" maxlength="40"></label>
        <label class="field">${esc(t("treasury.accountNumber"))}<input class="input" name="account_number" value="${esc(bank?.account_number || "")}" maxlength="40"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.ibanSwift"))}<input class="input" name="iban_or_swift" value="${esc(bank?.iban_or_swift || "")}" maxlength="48"></label>
        <label class="field">${esc(t("treasury.openingBalance"))}<input class="input" name="opening_balance" inputmode="decimal" value="${esc(openDollars)}"></label>
      </div>`,
    async (f) => {
      await api("/api/treasury/bank", {method: "PUT", body: JSON.stringify({
        bank_name: f.get("bank_name"),
        account_label: f.get("account_label") || "Main Business Account",
        account_holder: f.get("account_holder"),
        routing_code: f.get("routing_code") || "",
        account_number: f.get("account_number") || "",
        iban_or_swift: f.get("iban_or_swift") || "",
        opening_balance_cents: toCents(f.get("opening_balance") || "0"),
      })});
      playSound("success");
      toast(t("treasury.bankSaved"), "good");
    });
  };

  const openPayoutModal = (presetType = "staff_pay") => {
    playSound("tap");
    const todayIso = new Date().toISOString().slice(0, 10);
    const typeOpts = [
      ["staff_pay", t("treasury.payStaff")],
      ["supplier_bill", t("treasury.payBill")],
      ["invoice_pay", t("treasury.payInvoice")],
      ["refund", t("treasury.payRefund")],
    ].map(([k, lbl]) => `<option value="${k}" ${k === presetType ? "selected" : ""}>${esc(lbl)}</option>`).join("");
    const staffOpts = `<option value="">—</option>` + staffList.map((u) => `<option value="${u.id}">${esc(`${u.first_name} ${u.last_name}`.trim())}</option>`).join("");
    const invOpts = `<option value="">—</option>` + invList.map((i) => `<option value="${i.id}">${esc(`${i.invoice_number} · ${i.client_name || ""} (${money(i.total_cents)})`)}</option>`).join("");
    const methods = ["bank", "payid", "card", "stripe", "apple_pay", "google_pay", "cash", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
    openDialog(`<h2>${esc(payoutLabels[presetType] || t("treasury.sendPayout"))}</h2>
      <p class="micro">${esc(t("treasury.payoutHint"))}</p>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.type"))}<select class="input" name="payout_type" required>${typeOpts}</select></label>
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
      </div>
      ${presetType === "staff_pay" ? `<label class="field">${esc(t("roster.staff"))}<select class="input" name="recipient_user_id">${staffOpts}</select></label>` : ""}
      ${presetType === "refund" || presetType === "invoice_pay" ? `<label class="field">${esc(t("finance.invoice"))}<select class="input" name="invoice_id">${invOpts}</select></label>` : ""}
      <label class="field">${esc(t("treasury.recipient"))}<input class="input" name="recipient_name" maxlength="120" placeholder="${esc(presetType === "staff_pay" ? t("treasury.recipientStaffPh") : t("treasury.recipientPh"))}"></label>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.fromAccount"))}<input class="input" name="from_account" value="${esc(defaultAcct)}" maxlength="100" required></label>
        <label class="field">${esc(t("roster.date"))}<input class="input" name="occurred_on" type="date" value="${todayIso}" required></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label>
        <label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference" maxlength="120" placeholder="e.g. Payroll #12, Refund"></label>
      </div>
      <label class="field">${esc(t("invoice.notes"))}<textarea class="textarea" name="note" maxlength="400"></textarea></label>`,
    async (f) => {
      const uid = f.get("recipient_user_id") ? Number(f.get("recipient_user_id")) : null;
      const iid = f.get("invoice_id") ? Number(f.get("invoice_id")) : null;
      let rname = (f.get("recipient_name") || "").trim();
      if (!rname && iid) {
        const inv = invList.find((x) => x.id === iid);
        if (inv) rname = inv.client_name || inv.invoice_number;
      }
      await api("/api/treasury/payout", {method: "POST", body: JSON.stringify({
        payout_type: f.get("payout_type"),
        amount_cents: toCents(f.get("amount")),
        occurred_on: f.get("occurred_on"),
        recipient_user_id: uid,
        invoice_id: iid,
        recipient_name: rname,
        from_account: f.get("from_account") || defaultAcct,
        method: f.get("method") || "bank",
        reference: f.get("reference") || "",
        note: f.get("note") || "",
      })});
      playSound("success");
      toast(t("treasury.payoutSaved"), "good");
    });
  };

  const openTxModal = (presetKind = "deposit") => {
    playSound("tap");
    const todayIso = new Date().toISOString().slice(0, 10);
    const kindOpts = [
      ["deposit", t("treasury.kindDeposit")],
      ...(data.can_withdraw ? [["withdrawal", t("treasury.kindWithdrawal")]] : []),
      ["tax_reserve", t("treasury.kindTaxReserve")],
      ["transfer", t("treasury.kindTransfer")],
    ].map(([k, lbl]) => `<option value="${k}" ${k === presetKind ? "selected" : ""}>${esc(lbl)}</option>`).join("");
    const methods = ["bank", "payid", "card", "stripe", "apple_pay", "google_pay", "cash", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
    openDialog(`<h2>${esc(t("treasury.recordTitle"))}</h2>
      <p class="micro">${esc(t("treasury.recordHint"))}</p>
      <label class="field">${esc(t("treasury.type"))}<select class="input" name="kind" required>${kindOpts}</select></label>
      <div class="grid-2">
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">${esc(t("roster.date"))}<input class="input" name="occurred_on" type="date" value="${todayIso}" required></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("treasury.account"))}<input class="input" name="account_name" value="${esc(defaultAcct)}" maxlength="80" required></label>
        <label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label>
      </div>
      <label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference" maxlength="120" placeholder="e.g. Owner draw, BAS reserve"></label>
      <label class="field">${esc(t("invoice.notes"))}<textarea class="textarea" name="note" maxlength="400"></textarea></label>`,
    async (f) => {
      await api("/api/treasury", {method: "POST", body: JSON.stringify({
        kind: f.get("kind"),
        amount_cents: toCents(f.get("amount")),
        occurred_on: f.get("occurred_on"),
        account_name: f.get("account_name") || defaultAcct,
        method: f.get("method") || "bank",
        reference: f.get("reference") || "",
        note: f.get("note") || "",
      })});
      playSound("success");
      toast(t("treasury.saved"), "good");
    });
  };

  const headActions = `${data.can_withdraw ? `<button class="button secondary" type="button" id="treasury-bank-btn">${icon("wallet")}<span>${esc(bank ? t("treasury.editBank") : t("treasury.linkBank"))}</span></button>` : ""}
    <a class="button secondary" href="/reports/accountant-pack/print" target="_blank" rel="noopener">${icon("finance")}<span>${esc(t("treasury.accountantPack"))}</span></a>
    <a class="button secondary" href="/api/treasury/csv" download>${esc(t("export.csv"))}</a>
    <button class="button magic" type="button" id="treasury-new">${icon("plus")}<span>${esc(t("treasury.recordBtn"))}</span></button>`;

  const bankBanner = `<section class="bank-showcase">
    <div class="bank-card-visual">
      <div class="bank-card-top">
        <div>
          <div class="bank-card-brand">${esc(bank ? bank.bank_name : (state.config?.business_name || t("nav.treasury")))}</div>
          <div class="bank-card-sub">${esc(bank ? bank.account_label : t("treasury.noBankLinked"))}</div>
        </div>
        <div class="bank-chip" aria-hidden="true"></div>
      </div>
      <div class="bank-card-bal">
        <span>${esc(t("treasury.netCash"))}</span>
        <strong>${esc(money(s.net_business_cash_cents || 0))}</strong>
      </div>
      <div class="bank-card-foot">
        <div>
          <div class="bank-card-num">${esc(bank?.account_number_masked || "•••• ••••")}</div>
          <div>${esc(bank?.account_holder || t("treasury.noBankLinked"))}</div>
        </div>
        <div style="text-align:right">
          <div>${esc(bank?.routing_code || "")}</div>
        </div>
      </div>
    </div>
    <div class="card bank-info-panel">
      <div>
        <div class="card-head">
          <h2><span class="card-icon">${icon("wallet")}</span>${esc(bank ? `${bank.bank_name} — ${bank.account_label}` : t("treasury.noBankLinked"))}</h2>
          ${data.can_withdraw ? `<button class="button sm ${bank ? "secondary" : "magic"}" type="button" id="treasury-bank-inline">${esc(bank ? t("treasury.editBank") : t("treasury.linkBank"))}</button>` : ""}
        </div>
        <p class="micro">${bank
          ? esc([bank.account_holder, bank.routing_code, bank.account_number_masked, `${t("treasury.openingBalance")}: ${money(bank.opening_balance_cents || 0)}`].filter(Boolean).join(" · "))
          : esc(t("treasury.noBankSub"))}</p>
      </div>
      <div class="grid-2">
        <div class="mini-stat"><i>${icon("shield")}</i><span>${esc(t("treasury.safeHome"))}</span><b>${esc(money(s.safe_to_withdraw_cents || 0))}</b></div>
        <div class="mini-stat"><i>${icon("finance")}</i><span>${esc(t("treasury.payoutsMade"))}</span><b>${esc(money(s.payouts_cents || 0))}</b></div>
      </div>
    </div>
  </section>`;

  const kpis = `<div class="kpi-strip">
    ${metricCard({label: t("treasury.safeHome"), value: s.safe_to_withdraw_cents || 0, kind: "money", icon: "shield"}, 0, "is-safe", "", t("treasury.safeSub"))}
    ${metricCard({label: t("treasury.netCash"), value: s.net_business_cash_cents || 0, kind: "money", icon: "wallet"}, 1, "", "", t("treasury.netCashSub"))}
    ${metricCard({label: t("treasury.payoutsMade"), value: s.payouts_cents || 0, kind: "money", icon: "finance"}, 2, "", "", `${t("treasury.drawings")}: ${money(s.withdrawals_cents || 0)}`)}
    ${metricCard({label: t("treasury.taxReserve"), value: s.tax_reserved_cents || 0, kind: "money", icon: "trend"}, 3, "", "", `${t("treasury.estTax")}: ${money(s.estimated_tax_owed_cents || 0)}`)}
  </div>`;

  const payoutBar = data.can_withdraw ? `<section class="treasury-actions">
    <button type="button" class="treasury-act" data-payout-preset="staff_pay"><span class="ta-icon info">${icon("clients")}</span><span><b>${esc(t("treasury.payStaff"))}</b><small>${esc(t("treasury.payStaffSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-payout-preset="supplier_bill"><span class="ta-icon is-out">${icon("finance")}</span><span><b>${esc(t("treasury.payBill"))}</b><small>${esc(t("treasury.payBillSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-payout-preset="refund"><span class="ta-icon is-out">${icon("arrow")}</span><span><b>${esc(t("treasury.payRefund"))}</b><small>${esc(t("treasury.payRefundSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-tx-preset="deposit"><span class="ta-icon good">${icon("plus")}</span><span><b>${esc(t("treasury.actDeposit"))}</b><small>${esc(t("treasury.actDepositSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-tx-preset="withdrawal"><span class="ta-icon">${icon("wallet")}</span><span><b>${esc(t("treasury.actWithdraw"))}</b><small>${esc(t("treasury.actWithdrawSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-tx-preset="tax_reserve"><span class="ta-icon">${icon("shield")}</span><span><b>${esc(t("treasury.actTax"))}</b><small>${esc(t("treasury.actTaxSub"))}</small></span></button>
  </section>` : `<section class="treasury-actions">
    <button type="button" class="treasury-act" data-tx-preset="deposit"><span class="ta-icon good">${icon("plus")}</span><span><b>${esc(t("treasury.actDeposit"))}</b><small>${esc(t("treasury.actDepositSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-tx-preset="tax_reserve"><span class="ta-icon info">${icon("shield")}</span><span><b>${esc(t("treasury.actTax"))}</b><small>${esc(t("treasury.actTaxSub"))}</small></span></button>
    <button type="button" class="treasury-act" data-tx-preset="transfer"><span class="ta-icon">${icon("arrow")}</span><span><b>${esc(t("treasury.actTransfer"))}</b><small>${esc(t("treasury.actTransferSub"))}</small></span></button>
  </section>`;

  const payoutRows = payouts.map((p) => `<tr>
    <td data-sort="${esc(p.occurred_on)}">${esc(formatDay(p.occurred_on))}</td>
    <td><span class="pill" data-status="${p.payout_type === "refund" ? "overdue" : "confirmed"}">${esc(payoutLabels[p.payout_type] || p.payout_type)}</span></td>
    <td><strong>${esc(p.recipient_name)}</strong>${p.invoice_number || p.reference || p.note ? `<span class="micro">${esc([p.invoice_number, p.reference, p.note].filter(Boolean).join(" · "))}</span>` : ""}</td>
    <td>${esc(p.from_account)}</td>
    <td class="num tx-out" data-sort="${p.amount_cents}">−${cash(p.amount_cents)}</td>
    <td class="row-actions"><a class="button sm ghost" href="/api/treasury/payouts/${p.id}/receipt" target="_blank" rel="noopener">${icon("eye")}${esc(t("invoice.receipt"))}</a>${data.can_withdraw ? `<button class="button sm ghost danger" type="button" data-void-payout="${p.id}">${esc(t("invoice.void"))}</button>` : ""}</td>
  </tr>`).join("");

  const rows = txs.map((tx) => {
    const sign = tx.kind === "withdrawal" ? "−" : (tx.kind === "deposit" ? "+" : "");
    const amtClass = tx.kind === "withdrawal" ? "tx-out" : (tx.kind === "deposit" ? "tx-in" : "");
    return `<tr data-tx-kind="${esc(tx.kind)}" data-row-text="${esc(`${kindLabels[tx.kind] || tx.kind} ${tx.account_name} ${tx.reference} ${tx.note}`.toLowerCase())}">
      <td data-sort="${esc(tx.occurred_on)}">${esc(formatDay(tx.occurred_on))}</td>
      <td><span class="pill" data-status="${tx.kind === "deposit" ? "paid" : (tx.kind === "withdrawal" ? "overdue" : "confirmed")}">${esc(kindLabels[tx.kind] || tx.kind)}</span></td>
      <td><strong>${esc(tx.account_name)}</strong>${tx.reference || tx.note ? `<span class="micro">${esc([tx.reference, tx.note].filter(Boolean).join(" · "))}</span>` : ""}</td>
      <td>${esc(t(`status.${tx.method}`))}</td>
      <td class="num ${amtClass}" data-sort="${tx.amount_cents}">${sign}${cash(tx.amount_cents)}</td>
      <td class="row-actions"><a class="button sm ghost" href="/api/treasury/${tx.id}/receipt" target="_blank" rel="noopener">${icon("eye")}${esc(t("invoice.receipt"))}</a>${data.can_withdraw ? `<button class="button sm ghost danger" type="button" data-void-tx="${tx.id}">${esc(t("invoice.void"))}</button>` : ""}</td>
    </tr>`;
  }).join("");

  const filterBar = `<div class="finance-bar">
    <div class="chip-row" role="group" aria-label="${esc(t("treasury.type"))}">
      <button type="button" class="chip" data-tx-filter="all" aria-pressed="true">${esc(t("common.all"))} <b>${txs.length}</b></button>
      <button type="button" class="chip" data-tx-filter="deposit" aria-pressed="false">${esc(t("treasury.kindDeposit"))} <b>${countBy("deposit")}</b></button>
      <button type="button" class="chip" data-tx-filter="withdrawal" aria-pressed="false">${esc(t("treasury.kindWithdrawal"))} <b>${countBy("withdrawal")}</b></button>
      <button type="button" class="chip" data-tx-filter="tax_reserve" aria-pressed="false">${esc(t("treasury.kindTaxReserve"))} <b>${countBy("tax_reserve")}</b></button>
      <button type="button" class="chip" data-tx-filter="transfer" aria-pressed="false">${esc(t("treasury.kindTransfer"))} <b>${countBy("transfer")}</b></button>
    </div>
    <label class="search-box">${icon("search")}<input type="search" data-filter-rows placeholder="${esc(t("treasury.search"))}" aria-label="${esc(t("treasury.search"))}"></label>
  </div>`;

  app.innerHTML = shell(t("nav.treasury"), `${bankBanner}${kpis}${payoutBar}
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("finance")}</span>${esc(t("treasury.payoutsTitle"))} <span class="count">${esc(numberFormat(payouts.length))}</span></h2></div>
    <div class="table-wrap"><table class="table sortable"><thead><tr><th>${esc(t("roster.date"))}</th><th>${esc(t("treasury.type"))}</th><th>${esc(t("treasury.recipient"))}</th><th>${esc(t("treasury.fromAccount"))}</th><th class="num">${esc(t("finance.amount"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${payoutRows || `<tr><td colspan="6">${empty("treasury.noPayouts")}</td></tr>`}</tbody></table></div></section>
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("treasury")}</span>${esc(t("treasury.ledgerTitle"))} <span class="count">${esc(numberFormat(txs.length))}</span></h2></div>${filterBar}
    <div class="table-wrap"><table class="table sortable" id="treasury-table"><thead><tr><th>${esc(t("roster.date"))}</th><th>${esc(t("treasury.type"))}</th><th>${esc(t("treasury.account"))}</th><th>${esc(t("invoice.method"))}</th><th class="num">${esc(t("finance.amount"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${rows || `<tr><td colspan="6">${empty("treasury.none")}</td></tr>`}</tbody></table></div></section>`, headActions);

  app.querySelector("#treasury-bank-btn")?.addEventListener("click", openBankModal);
  app.querySelector("#treasury-bank-inline")?.addEventListener("click", openBankModal);
  app.querySelector("#treasury-new")?.addEventListener("click", () => openTxModal("deposit"));
  app.querySelectorAll("[data-tx-preset]").forEach((btn) => btn.addEventListener("click", () => openTxModal(btn.dataset.txPreset)));
  app.querySelectorAll("[data-payout-preset]").forEach((btn) => btn.addEventListener("click", () => openPayoutModal(btn.dataset.payoutPreset)));
  app.querySelectorAll("[data-tx-filter]").forEach((chip) => chip.addEventListener("click", () => {
    playSound("tap");
    const want = chip.dataset.txFilter;
    app.querySelectorAll("[data-tx-filter]").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    app.querySelectorAll("#treasury-table tbody tr[data-tx-kind]").forEach((row) => {
      row.hidden = want !== "all" && row.dataset.txKind !== want;
    });
  }));
  app.querySelectorAll("[data-void-tx]").forEach((btn) => btn.addEventListener("click", async () => {
    if (!window.confirm(t("treasury.voidConfirm"))) return;
    await api(`/api/treasury/${btn.dataset.voidTx}`, {method: "DELETE"});
    playSound("tap");
    toast(t("treasury.voided"), "good");
    render();
  }));
  app.querySelectorAll("[data-void-payout]").forEach((btn) => btn.addEventListener("click", async () => {
    if (!window.confirm(t("treasury.voidConfirm"))) return;
    await api(`/api/treasury/payouts/${btn.dataset.voidPayout}`, {method: "DELETE"});
    playSound("tap");
    toast(t("treasury.voided"), "good");
    render();
  }));
  bindRowFilter();
}

async function accountingView() {
  const [data, adv] = await Promise.all([
    api("/api/accounting/overview"),
    api("/api/accounting/advanced").catch(() => ({lock_date: "", fixed_assets: [], purchase_orders: [], automations: []})),
  ]);
  const bs = data.balance_sheet || {};
  const assets = bs.assets || {};
  const liab = bs.liabilities || {};
  const eq = bs.equity || {};
  const ar = bs.ageing?.receivables || {};
  const ap = bs.ageing?.payables || {};
  const coa = data.coa || [];
  const bills = data.bills || [];
  const recurring = data.recurring || [];
  const journals = data.journals || [];
  const inventory = data.inventory || [];
  const projects = data.projects || [];
  const bankRules = data.bank_rules || [];
  const quotes = data.quotes || [];
  const entities = data.entities || [];
  const clients = data.clients || [];
  const todayIso = new Date().toISOString().slice(0, 10);

  const headActions = `<a class="button secondary" href="/api/accounting/statements/print" target="_blank" rel="noopener">${icon("finance")}<span>${esc(t("acct.printStatements"))}</span></a>
    <a class="button secondary" href="/api/accounting/trial-balance.csv" download>${esc(t("acct.trialBalanceCsv"))}</a>
    ${data.can_pay ? `<a class="button secondary" href="/api/accounting/batch-pay.aba" download>${esc(t("acct.abaExport"))}</a>` : ""}
    <button class="button magic" type="button" id="acct-add-bill">${icon("plus")}<span>${esc(t("acct.newBill"))}</span></button>`;

  const fc = bs.forecast_30d || {};
  const forecastBanner = `<section class="exec-hero">
    <div class="exec-hero-copy">
      <span class="exec-hero-pill"><span class="exec-hero-dot" aria-hidden="true"></span>${esc(t("acct.forecastTitle"))}</span>
      <h2>${esc(money(fc.projected_cash_cents || 0))}</h2>
      <p>${esc(t("acct.forecastSub", {inAmt: money(fc.expected_in_cents || 0), outAmt: money(fc.expected_out_cents || 0)}))}</p>
    </div>
    <div class="exec-hero-stats">
      <div class="exec-hero-stat"><span>${esc(t("acct.totalAssets"))}</span><strong>${esc(money(assets.total_cents || 0))}</strong></div>
      <div class="exec-hero-stat"><span>${esc(t("acct.netEquity"))}</span><strong>${esc(money(eq.total_cents || 0))}</strong></div>
    </div>
  </section>`;

  const kpis = `${forecastBanner}<div class="kpi-strip">
    ${metricCard({label: t("acct.totalAssets"), value: assets.total_cents || 0, kind: "money", icon: "wallet"}, 0, "", "", `${t("acct.receivables")}: ${money(assets.accounts_receivable_cents || 0)}`)}
    ${metricCard({label: t("acct.totalLiab"), value: liab.total_cents || 0, kind: "money", icon: "alert"}, 1, "", "", `${t("acct.payables")}: ${money(liab.accounts_payable_cents || 0)}`)}
    ${metricCard({label: t("acct.netEquity"), value: eq.total_cents || 0, kind: "money", icon: "trend"}, 2, "is-safe", "", `${t("acct.asOf")} ${bs.as_of || todayIso}`)}
    ${metricCard({label: t("acct.unpaidBills"), value: bills.filter((b) => b.status === "unpaid").length, icon: "finance"}, 3, "", "", `${t("acct.activeRecurring")}: ${recurring.filter((r) => r.active).length}`)}
  </div>`;

  const billRows = bills.map((b) => `<tr>
    <td><strong>${esc(b.supplier_name)}</strong>${b.bill_number ? `<span class="micro">${esc(b.bill_number)}</span>` : ""}</td>
    <td><span class="mono">${esc(b.account_code)}</span> ${esc(b.account_name || "")}</td>
    <td>${esc(formatDay(b.due_date))}</td>
    <td class="num"><strong>${cash(b.amount_cents)}</strong></td>
    <td>${pill(b.is_overdue ? "overdue" : b.status)}</td>
    <td class="row-actions">${b.status === "unpaid" && data.can_pay ? `<button class="button sm magic" type="button" data-pay-bill="${b.id}">${esc(t("acct.payFromBank"))}</button>` : ""}${b.payout_id ? `<a class="button sm ghost" href="/api/treasury/payouts/${b.payout_id}/receipt" target="_blank" rel="noopener">${esc(t("invoice.receipt"))}</a>` : ""}${b.status === "unpaid" ? `<button class="button sm ghost danger" type="button" data-void-bill="${b.id}">${esc(t("invoice.void"))}</button>` : ""}</td>
  </tr>`).join("");

  const recRows = recurring.map((r) => `<tr>
    <td><strong>${esc(`${r.first_name || ""} ${r.last_name || ""}`.trim())}</strong><span class="micro">${esc(r.description)}</span></td>
    <td><span class="pill" data-status="${r.active ? "confirmed" : "held"}">${esc(r.cadence)}</span></td>
    <td>${esc(formatDay(r.next_run_date))}</td>
    <td class="num"><strong>${cash(r.amount_cents)}</strong></td>
    <td class="row-actions"><button class="button sm secondary" type="button" data-toggle-rec="${r.id}" data-rec-active="${r.active ? "0" : "1"}">${esc(r.active ? t("acct.pause") : t("acct.resume"))}</button></td>
  </tr>`).join("");

  const coaRows = coa.map((c) => `<tr>
    <td><span class="mono"><strong>${esc(c.code)}</strong></span></td>
    <td>${esc(c.name)}</td>
    <td><span class="tag">${esc(c.acct_type)}</span></td>
    <td>${esc(c.tax_default)}</td>
  </tr>`).join("");

  const invRows = inventory.map((it) => `<tr>
    <td><span class="mono"><strong>${esc(it.sku)}</strong></span></td>
    <td><strong>${esc(it.name)}</strong>${it.supplier_name ? `<span class="micro">${esc(it.supplier_name)}</span>` : ""}</td>
    <td class="num">${cash(it.cost_cents)} / <strong>${cash(it.sell_cents)}</strong><span class="micro">${it.margin_pct}% margin</span></td>
    <td class="num"><span class="pill" data-status="${it.low_stock ? "overdue" : "confirmed"}">${it.qty_on_hand}</span></td>
    <td class="row-actions"><button class="button sm ghost" type="button" data-adj-inv="${it.id}" data-delta="-1">−1</button><button class="button sm secondary" type="button" data-adj-inv="${it.id}" data-delta="5">+5</button></td>
  </tr>`).join("");

  const projRows = projects.map((p) => `<tr>
    <td><span class="mono"><strong>${esc(p.code)}</strong></span></td>
    <td><strong>${esc(p.name)}</strong>${p.client_name ? `<span class="micro">${esc(p.client_name)}</span>` : ""}</td>
    <td class="num">${cash(p.revenue_cents)}</td>
    <td class="num">${cash(p.cost_cents)}</td>
    <td class="num"><strong class="${p.profit_cents >= 0 ? "tx-in" : "tx-out"}">${cash(p.profit_cents)}</strong><span class="micro">${p.margin_pct}%</span></td>
  </tr>`).join("");

  const jRows = journals.map((j) => `<tr>
    <td>${esc(formatDay(j.entry_date))}</td>
    <td><strong>${esc(j.memo)}</strong>${j.reference ? `<span class="micro">${esc(j.reference)}</span>` : ""}</td>
    <td><span class="micro">${esc((j.lines || []).map((l) => `${l.account_code} ${l.debit_cents ? `Dr ${money(l.debit_cents)}` : `Cr ${money(l.credit_cents)}`}`).join(" · "))}</span></td>
    <td class="num"><strong>${cash(j.total_cents)}</strong></td>
  </tr>`).join("");

  const entityBar = `<div class="finance-bar" style="margin-bottom:16px">
    <div class="chip-row" role="group" aria-label="${esc(t("acct.entities"))}">
      ${entities.map((e) => `<button type="button" class="chip" data-switch-entity="${e.id}" aria-pressed="${e.is_default ? "true" : "false"}">${esc(e.name)}${e.location ? ` · ${esc(e.location)}` : ""}</button>`).join("")}
    </div>
    ${data.can_pay ? `<button class="button sm secondary" type="button" id="acct-add-entity">${icon("plus")}<span>${esc(t("acct.newEntity"))}</span></button>` : ""}
  </div>`;

  const quoteRows = quotes.map((q) => `<tr>
    <td><span class="mono"><strong>${esc(q.quote_number)}</strong></span><span class="micro">${esc(q.title)}</span></td>
    <td>${esc(`${q.first_name || ""} ${q.last_name || ""}`.trim())}</td>
    <td>${esc(q.valid_until ? formatDay(q.valid_until) : "—")}</td>
    <td class="num"><strong>${cash(q.amount_cents)}</strong></td>
    <td>${pill(q.status)}</td>
    <td class="row-actions">${q.status !== "converted" ? `<button class="button sm secondary" type="button" data-sign-quote="${q.id}" data-quote-num="${esc(q.quote_number)}">Sign</button><button class="button sm magic" type="button" data-convert-quote="${q.id}">${esc(t("acct.convertInvoice"))}</button>` : `<span class="micro">Converted</span>`}</td>
  </tr>`).join("");

  const ruleRows = bankRules.map((r) => `<tr>
    <td><strong>${esc(r.match_text)}</strong></td>
    <td><span class="mono">${esc(r.account_code)}</span> ${esc(r.account_name || "")}</td>
    <td><span class="tag">${esc(r.category)}</span></td>
    <td class="row-actions"><button class="button sm ghost danger" type="button" data-del-rule="${r.id}">${esc(t("invoice.void"))}</button></td>
  </tr>`).join("");

  const acctTab = state.acctTab || "overview";
  const acctTabsBar = `<div class="acct-subtabs" role="tablist">
    <button type="button" class="chip" data-acct-tab="overview" aria-pressed="${acctTab === "overview"}">${esc(t("acct.ageingTitle"))}</button>
    <button type="button" class="chip" data-acct-tab="bills" aria-pressed="${acctTab === "bills"}">Bills &amp; Quotes</button>
    <button type="button" class="chip" data-acct-tab="automation" aria-pressed="${acctTab === "automation"}">Bank Rules &amp; Recurring</button>
    <button type="button" class="chip" data-acct-tab="ops" aria-pressed="${acctTab === "ops"}">Inventory &amp; Projects</button>
    <button type="button" class="chip" data-acct-tab="ledger" aria-pressed="${acctTab === "ledger"}">Journals &amp; COA</button>
    <button type="button" class="chip" data-acct-tab="controls" aria-pressed="${acctTab === "controls"}">Assets, POs &amp; Automations</button>
  </div>`;

  const universalSearchBar = `<section class="card acct-search-card">
    <label class="search-box" style="width:100%">${icon("search")}<input type="search" id="acct-uni-search" placeholder="${esc(t("acct.universalSearchPh"))}" aria-label="${esc(t("acct.universalSearchPh"))}"></label>
    <div id="acct-uni-results" style="display:none"></div>
  </section>`;

  const tabOverview = `<section class="card table-card">
      <div class="card-head">
        <h2><span class="card-icon">${icon("trend")}</span>${esc(t("acct.ageingTitle"))}</h2>
        <div class="row-actions">
          ${data.can_pay ? `<button class="button sm secondary" type="button" id="acct-tax-vault">${icon("shield")}<span>${esc(t("acct.autoTaxVault"))}</span></button>` : ""}
          <button class="button sm secondary" type="button" id="acct-send-reminders">${icon("bell")}<span>${esc(t("acct.sendReminders"))}</span></button>
        </div>
      </div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("acct.category"))}</th><th class="num">${esc(t("acct.current"))}</th><th class="num">1–30d</th><th class="num">31–60d</th><th class="num">60+d</th></tr></thead><tbody>
        <tr><td><strong>${esc(t("acct.receivables"))}</strong></td><td class="num">${cash(ar.current || 0)}</td><td class="num">${cash(ar.d1_30 || 0)}</td><td class="num">${cash(ar.d31_60 || 0)}</td><td class="num">${cash(ar.d60_plus || 0)}</td></tr>
        <tr><td><strong>${esc(t("acct.payables"))}</strong></td><td class="num">${cash(ap.current || 0)}</td><td class="num">${cash(ap.d1_30 || 0)}</td><td class="num">${cash(ap.d31_60 || 0)}</td><td class="num">${cash(ap.d60_plus || 0)}</td></tr>
      </tbody></table></div>
    </section>`;

  const tabBills = `<section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("finance")}</span>${esc(t("acct.billsTitle"))} <span class="count">${bills.length}</span></h2><button class="button sm secondary" type="button" id="acct-scan-bill">${icon("upload")}<span>${esc(t("acct.scanBill"))}</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("acct.supplier"))}</th><th>${esc(t("acct.account"))}</th><th>${esc(t("invoice.due"))}</th><th class="num">${esc(t("finance.amount"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${billRows || `<tr><td colspan="6">${empty("acct.noBills")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("finance")}</span>${esc(t("acct.quotesTitle"))} <span class="count">${quotes.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-quote">${icon("plus")}<span>${esc(t("acct.newQuote"))}</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Quote</th><th>${esc(label("family"))}</th><th>Valid until</th><th class="num">${esc(t("finance.amount"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${quoteRows || `<tr><td colspan="6">${empty("acct.noQuotes")}</td></tr>`}</tbody></table></div>
    </section>`;

  const tabAuto = `<section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("bolt")}</span>${esc(t("acct.bankRulesTitle"))} <span class="count">${bankRules.length}</span></h2><div class="row-actions"><button class="button sm secondary" type="button" id="acct-fee-split">${icon("bolt")}<span>${esc(t("acct.feeSplit"))}</span></button><button class="button sm secondary" type="button" id="acct-apply-rules">${icon("play")}<span>${esc(t("acct.applyRules"))}</span></button><button class="button sm secondary" type="button" id="acct-add-rule">${icon("plus")}<span>${esc(t("acct.newRule"))}</span></button></div></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Keyword match</th><th>${esc(t("acct.account"))}</th><th>${esc(t("acct.category"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${ruleRows || `<tr><td colspan="4">${empty("acct.noRules")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("clock")}</span>${esc(t("acct.recurringTitle"))} <span class="count">${recurring.length}</span></h2><div class="row-actions"><button class="button sm secondary" type="button" id="acct-run-due">${icon("play")}<span>${esc(t("acct.runDueNow"))}</span></button><button class="button sm secondary" type="button" id="acct-add-rec">${icon("plus")}<span>${esc(t("acct.newRecurring"))}</span></button></div></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(label("family"))}</th><th>${esc(t("acct.cadence"))}</th><th>${esc(t("acct.nextRun"))}</th><th class="num">${esc(t("finance.amount"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${recRows || `<tr><td colspan="5">${empty("acct.noRecurring")}</td></tr>`}</tbody></table></div>
    </section>`;

  const tabOps = `<section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("sparkle")}</span>${esc(t("acct.inventoryTitle"))} <span class="count">${inventory.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-inv">${icon("plus")}<span>${esc(t("acct.newInventory"))}</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>SKU</th><th>${esc(t("people.name"))}</th><th class="num">Cost / Sell</th><th class="num">Qty</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${invRows || `<tr><td colspan="5">${empty("acct.noInventory")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("trend")}</span>${esc(t("acct.projectsTitle"))} <span class="count">${projects.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-proj">${icon("plus")}<span>${esc(t("acct.newProject"))}</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("acct.code"))}</th><th>${esc(t("people.name"))}</th><th class="num">Rev</th><th class="num">Cost</th><th class="num">Profit</th></tr></thead><tbody>${projRows || `<tr><td colspan="5">${empty("acct.noProjects")}</td></tr>`}</tbody></table></div>
    </section>`;

  const tabLedger = `<section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("audit")}</span>${esc(t("acct.journalsTitle"))} <span class="count">${journals.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-journal">${icon("plus")}<span>${esc(t("acct.newJournal"))}</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("roster.date"))}</th><th>Memo</th><th>Double-Entry Lines</th><th class="num">${esc(t("finance.amount"))}</th></tr></thead><tbody>${jRows || `<tr><td colspan="4">${empty("acct.noJournals")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("treasury")}</span>${esc(t("acct.coaTitle"))} <span class="count">${coa.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-coa">${icon("plus")}<span>${esc(t("acct.newAccount"))}</span></button></div>
      <div class="table-wrap" style="max-height:380px;overflow-y:auto"><table class="table"><thead><tr><th>${esc(t("acct.code"))}</th><th>${esc(t("people.name"))}</th><th>${esc(t("treasury.type"))}</th><th>Tax</th></tr></thead><tbody>${coaRows}</tbody></table></div>
    </section>`;

  const fixedAssets = adv.fixed_assets || [];
  const purchaseOrders = adv.purchase_orders || [];
  const automations = adv.automations || [];
  const autoRuns = adv.automation_runs || [];
  const acctAccess = adv.accountant_access || [];
  const loyaltyBalances = adv.loyalty?.balances || [];
  const lockDateVal = adv.lock_date || "";

  const assetRows = fixedAssets.map((a) => `<tr>
    <td><strong>${esc(a.asset_code)}</strong> · ${esc(a.name)}<div class="micro">${esc(a.category)} · Purchased ${esc(a.purchase_date)}</div></td>
    <td class="num">${cash(a.cost_cents)}</td>
    <td class="num">${cash(a.accumulated_depreciation_cents)}</td>
    <td class="num"><strong>${cash(a.net_book_value_cents)}</strong></td>
    <td class="row-actions">${a.status === "active" ? `<button class="button sm secondary" type="button" data-dep-asset="${a.id}">Post Dep (${cash(a.monthly_depreciation_cents)})</button>` : `<span class="tag">${esc(a.status)}</span>`}</td>
  </tr>`).join("");

  const poRows = purchaseOrders.map((po) => `<tr>
    <td><strong>${esc(po.po_number)}</strong> · ${esc(po.supplier)}<div class="micro">${esc(po.notes || po.issue_date)}</div></td>
    <td>${esc(po.expected_date || po.issue_date)}</td>
    <td class="num">${cash(po.amount_cents)}</td>
    <td><span class="tag">${esc(po.status)}</span></td>
    <td class="row-actions">${po.status !== "billed" ? `<button class="button sm secondary" type="button" data-convert-po="${po.id}">Convert → Bill</button>` : `<span class="micro">Bill #${po.bill_id}</span>`}</td>
  </tr>`).join("");

  const autoRows = automations.map((r) => `<tr>
    <td><strong>${esc(r.title)}</strong><div class="micro">${esc(r.description)}</div></td>
    <td><span class="tag">${esc(r.trigger_type)}</span></td>
    <td>${r.last_run_at ? `${esc(r.last_run_at.slice(0, 16).replace("T", " "))} (${r.run_count}×)` : "Never run"}</td>
    <td class="row-actions">
      <button class="button sm ${r.enabled ? "secondary" : "ghost"}" type="button" data-toggle-auto="${r.id}" data-next-enabled="${r.enabled ? "0" : "1"}">${r.enabled ? "Enabled" : "Paused"}</button>
      <button class="button sm primary" type="button" data-run-auto="${r.id}">Run Now</button>
    </td>
  </tr>`).join("");

  const accountantRows = acctAccess.map((a) => `<tr>
    <td><strong>${esc(a.accountant_name)}</strong>${a.firm_name ? `<div class="micro">${esc(a.firm_name)}</div>` : ""}</td>
    <td>${esc(a.email)}<div class="micro mono">${esc(a.token_prefix)}</div></td>
    <td>${esc(a.expires_at)}</td>
    <td><span class="tag">${esc(a.status)}</span></td>
    <td class="row-actions">${a.status === "active" ? `<button class="button sm ghost danger" type="button" data-revoke-acct="${a.id}">Revoke</button>` : `<span class="micro">Revoked</span>`}</td>
  </tr>`).join("");

  const loyaltyRows = loyaltyBalances.slice(0, 15).map((l) => `<tr>
    <td><strong>${esc(l.client_name || l.email)}</strong><div class="micro">${esc(l.email)}</div></td>
    <td class="num"><strong>${numberFormat(l.points_balance || 0)} pts</strong></td>
    <td class="num">${numberFormat(l.tx_count || 0)}</td>
    <td class="row-actions"><button class="button sm secondary" type="button" data-award-loyalty="${l.family_id}" data-client-name="${esc(l.client_name || l.email)}">Award / Redeem</button></td>
  </tr>`).join("");

  const tabControls = `<section class="card">
      <div class="card-head">
        <div><h2><span class="card-icon">${icon("shield")}</span>Accounting Period Lock &amp; Year-End Close</h2><p class="micro">Prevents posting journals, depreciation, or supplier bills dated on or before the lock date.</p></div>
        <div class="row" style="gap:8px;align-items:center;flex-wrap:wrap">
          <input class="input" id="acct-lock-date" type="date" value="${esc(lockDateVal)}" style="max-width:170px">
          <button class="button sm primary" type="button" id="acct-save-lock">Save Lock Date</button>
          ${lockDateVal ? `<button class="button sm ghost" type="button" id="acct-clear-lock">Unlock</button>` : ""}
          ${data.can_pay ? `<button class="button sm magic" type="button" id="acct-ye-close">Year-End Closing Wizard</button>` : ""}
        </div>
      </div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("sparkle")}</span>Fixed Assets &amp; Straight-Line Depreciation <span class="count">${fixedAssets.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-asset">${icon("plus")}<span>Add Fixed Asset</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Asset</th><th class="num">Cost</th><th class="num">Accum. Dep.</th><th class="num">Net Book Value</th><th><span class="visually-hidden">Actions</span></th></tr></thead><tbody>${assetRows || `<tr><td colspan="5"><p class="empty">No fixed assets registered yet.</p></td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("receipt")}</span>Purchase Orders <span class="count">${purchaseOrders.length}</span></h2><button class="button sm secondary" type="button" id="acct-add-po">${icon("plus")}<span>New Purchase Order</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>PO / Supplier</th><th>Expected</th><th class="num">Amount</th><th>Status</th><th><span class="visually-hidden">Actions</span></th></tr></thead><tbody>${poRows || `<tr><td colspan="5"><p class="empty">No purchase orders created yet.</p></td></tr>`}</tbody></table></div>
    </section>
    <section class="card table-card">
      <div class="card-head"><h2><span class="card-icon">${icon("bolt")}</span>Smart Automation Centre <span class="count">${automations.length}</span></h2></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Automation Rule</th><th>Cadence</th><th>Last Run</th><th><span class="visually-hidden">Actions</span></th></tr></thead><tbody>${autoRows}</tbody></table></div>
      ${autoRuns.length ? `<div style="padding:12px 16px;border-top:1px solid var(--v8-line)"><strong class="micro" style="display:block;margin-bottom:6px">Recent Execution History (${autoRuns.length})</strong><div style="display:flex;flex-direction:column;gap:4px">${autoRuns.slice(0, 6).map((x) => `<div class="micro" style="display:flex;justify-content:space-between;gap:8px"><span><strong>${esc(x.rule_title)}</strong> — ${esc(x.summary)}</span><span class="mono">${esc(x.status)} · ${x.duration_ms}ms · ${esc((x.executed_at || "").slice(0, 16).replace("T", " "))}</span></div>`).join("")}</div></div>` : ""}
    </section>
    ${data.can_pay ? `<section class="card table-card">
      <div class="card-head"><div><h2><span class="card-icon">${icon("people")}</span>External Accountant Read-Only Access <span class="count">${acctAccess.length}</span></h2><p class="micro">Invite your accountant with a revocable, read-only financial pack token (zero write access).</p></div><button class="button sm secondary" type="button" id="acct-invite-accountant">${icon("plus")}<span>Invite Accountant</span></button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Accountant / Firm</th><th>Email &amp; Token</th><th>Expires</th><th>Status</th><th><span class="visually-hidden">Actions</span></th></tr></thead><tbody>${accountantRows || `<tr><td colspan="5"><p class="empty">No external accountants invited yet.</p></td></tr>`}</tbody></table></div>
    </section>` : ""}
    <section class="card table-card">
      <div class="card-head"><div><h2><span class="card-icon">${icon("sparkle")}</span>Customer Loyalty &amp; Points Program <span class="count">${loyaltyBalances.length}</span></h2><p class="micro">Reward repeat clients and redeem points across bookings and invoices.</p></div></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Client</th><th class="num">Points Balance</th><th class="num">Transactions</th><th><span class="visually-hidden">Actions</span></th></tr></thead><tbody>${loyaltyRows || `<tr><td colspan="4"><p class="empty">No clients enrolled yet.</p></td></tr>`}</tbody></table></div>
    </section>`;

  const activePane = ({overview: tabOverview, bills: tabBills, automation: tabAuto, ops: tabOps, ledger: tabLedger, controls: tabControls})[acctTab] || tabOverview;
  const acctDisclaimer = `<p class="acct-disclaimer" role="note"><strong>Bookkeeping &amp; tax-helper workspace:</strong> Figures are computed from your recorded ledger. Always verify final BAS, GST/VAT, and year-end lodgements with a qualified accountant or registered tax agent.</p>`;

  app.innerHTML = shell(t("nav.accounting"), `${acctDisclaimer}${entityBar}${kpis}${universalSearchBar}${acctTabsBar}${activePane}`, headActions);

  app.querySelectorAll("[data-acct-tab]").forEach((btn) => btn.addEventListener("click", () => {
    playSound("tap");
    state.acctTab = btn.dataset.acctTab;
    render();
  }));

  app.querySelector("#acct-save-lock")?.addEventListener("click", async () => {
    const val = app.querySelector("#acct-lock-date")?.value || "";
    try {
      await api("/api/accounting/lock-date", {method: "PUT", body: JSON.stringify({lock_date: val})});
      playSound("success");
      toast(val ? `Accounting period locked through ${val}.` : "Accounting period unlocked.", "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  });
  app.querySelector("#acct-clear-lock")?.addEventListener("click", async () => {
    try {
      await api("/api/accounting/lock-date", {method: "PUT", body: JSON.stringify({lock_date: ""})});
      playSound("success");
      toast("Accounting period unlocked.", "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  });
  app.querySelector("#acct-add-asset")?.addEventListener("click", () => {
    openDialog(`<h2>Add Fixed Asset</h2>
      <div class="grid-2">
        <label class="field">Asset Name<input class="input" name="name" maxlength="140" placeholder="e.g. MacBook Pro 16" required></label>
        <label class="field">Category<input class="input" name="category" value="Equipment" maxlength="60"></label>
      </div>
      <div class="grid-2">
        <label class="field">Purchase Date<input class="input" name="purchase_date" type="date" value="${todayIso}" required></label>
        <label class="field">Useful Life (Months)<input class="input" name="useful_life_months" type="number" min="1" max="600" value="36" required></label>
      </div>
      <div class="grid-2">
        <label class="field">Purchase Cost<input class="input" name="cost" inputmode="decimal" placeholder="2500.00" required></label>
        <label class="field">Salvage Value<input class="input" name="salvage" inputmode="decimal" value="0.00"></label>
      </div>`,
    async (f) => {
      await api("/api/accounting/fixed-assets", {method: "POST", body: JSON.stringify({
        name: f.get("name"),
        category: f.get("category") || "Equipment",
        purchase_date: f.get("purchase_date"),
        useful_life_months: Number(f.get("useful_life_months") || 36),
        cost_cents: toCents(f.get("cost")),
        salvage_cents: toCents(f.get("salvage") || "0"),
      })});
      playSound("success");
      toast("Fixed asset registered.", "good");
      render();
    });
  });
  app.querySelectorAll("[data-dep-asset]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      const res = await api(`/api/accounting/fixed-assets/${btn.dataset.depAsset}/depreciate`, {method: "POST"});
      playSound("success");
      toast(`Posted depreciation journal #${res.journal_id} (${cash(res.depreciated_cents)}).`, "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }));
  app.querySelector("#acct-add-po")?.addEventListener("click", () => {
    openDialog(`<h2>New Purchase Order</h2>
      <div class="grid-2">
        <label class="field">Supplier<input class="input" name="supplier" maxlength="140" required></label>
        <label class="field">Amount<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
      </div>
      <div class="grid-2">
        <label class="field">Issue Date<input class="input" name="issue_date" type="date" value="${todayIso}" required></label>
        <label class="field">Expected Delivery<input class="input" name="expected_date" type="date" value="${todayIso}"></label>
      </div>
      <label class="field">Notes<textarea class="textarea" name="notes" maxlength="400"></textarea></label>`,
    async (f) => {
      await api("/api/accounting/purchase-orders", {method: "POST", body: JSON.stringify({
        supplier: f.get("supplier"),
        issue_date: f.get("issue_date"),
        expected_date: f.get("expected_date") || "",
        amount_cents: toCents(f.get("amount")),
        notes: f.get("notes") || "",
      })});
      playSound("success");
      toast("Purchase order created.", "good");
      render();
    });
  });
  app.querySelectorAll("[data-convert-po]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      const res = await api(`/api/accounting/purchase-orders/${btn.dataset.convertPo}/convert`, {method: "POST"});
      playSound("success");
      toast(`Converted PO to Supplier Bill #${res.bill_id}.`, "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }));
  app.querySelectorAll("[data-toggle-auto]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      await api(`/api/accounting/automations/${btn.dataset.toggleAuto}`, {method: "PUT", body: JSON.stringify({enabled: btn.dataset.nextEnabled === "1"})});
      playSound("tap");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }));
  app.querySelectorAll("[data-run-auto]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      const res = await api(`/api/accounting/automations/${btn.dataset.runAuto}/run`, {method: "POST"});
      playSound("success");
      toast(res.summary || "Automation executed.", "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }));

  // V10: Year-End Closing Wizard (with explicit financial safeguard summary)
  app.querySelector("#acct-ye-close")?.addEventListener("click", () => {
    openDialog(`<h2>Financial Year-End Closing Wizard</h2>
      <div class="fin-safeguard">
        <strong>Review before closing:</strong>
        <ul>
          <li>Calculates net profit up to the closing date and posts a balanced closing journal to <strong>Retained Earnings (3100)</strong>.</li>
          <li>Automatically locks the accounting period through the closing date so historical entries cannot be altered accidentally.</li>
          <li>Records your user ID and timestamp in the immutable audit log.</li>
        </ul>
      </div>
      <div class="grid-2">
        <label class="field">Financial Year Label<input class="input" name="fy_label" value="FY 2025-26" maxlength="40" required></label>
        <label class="field">Closing Date<input class="input" name="close_date" type="date" value="${todayIso}" required></label>
      </div>`,
    async (f) => {
      const res = await api("/api/accounting/year-end-close", {method: "POST", body: JSON.stringify({
        fy_label: f.get("fy_label"),
        close_date: f.get("close_date"),
      })});
      playSound("success");
      toast(`Closed ${res.fy_label} (Net ${money(res.net_profit_cents)}) & locked through ${res.lock_date}.`, "good");
      render();
    });
  });

  // V10: Invite & Revoke External Accountant (Read-Only)
  app.querySelector("#acct-invite-accountant")?.addEventListener("click", () => {
    openDialog(`<h2>Invite External Accountant (Read-Only)</h2>
      <div class="grid-2">
        <label class="field">Accountant Name<input class="input" name="accountant_name" maxlength="120" required></label>
        <label class="field">Accounting Firm<input class="input" name="firm_name" maxlength="120" placeholder="Optional"></label>
      </div>
      <div class="grid-2">
        <label class="field">Email<input class="input" name="email" type="email" maxlength="160" required></label>
        <label class="field">Valid for (Days)<input class="input" name="expires_days" type="number" min="1" max="365" value="30" required></label>
      </div>`,
    async (f) => {
      const res = await api("/api/accounting/accountant-access", {method: "POST", body: JSON.stringify({
        accountant_name: f.get("accountant_name"),
        firm_name: f.get("firm_name") || "",
        email: f.get("email"),
        expires_days: Number(f.get("expires_days") || 30),
      })});
      const packUrl = `${location.origin}/api/accounting/accountant-pack?token=${encodeURIComponent(res.access_token)}`;
      try { await navigator.clipboard?.writeText(packUrl); } catch (_) {}
      playSound("success");
      toast(`Read-only accountant link created & copied! Expires ${res.expires_at}.`, "good");
      render();
    });
  });
  app.querySelectorAll("[data-revoke-acct]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      await api(`/api/accounting/accountant-access/${btn.dataset.revokeAcct}`, {method: "DELETE"});
      playSound("tap");
      toast("Accountant read-only access revoked.", "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }));

  // V10: Customer Loyalty Award / Redeem
  app.querySelectorAll("[data-award-loyalty]").forEach((btn) => btn.addEventListener("click", () => {
    const fid = Number(btn.dataset.awardLoyalty);
    const cname = btn.dataset.clientName || "Client";
    openDialog(`<h2>Loyalty Points · ${esc(cname)}</h2>
      <div class="grid-2">
        <label class="field">Points (+ to award, − to redeem)<input class="input" name="points_delta" type="number" value="100" required></label>
        <label class="field">Reason<input class="input" name="reason" maxlength="200" placeholder="e.g. Repeat booking bonus" required></label>
      </div>`,
    async (f) => {
      const res = await api("/api/loyalty/award", {method: "POST", body: JSON.stringify({
        family_id: fid,
        points_delta: Number(f.get("points_delta")),
        reason: f.get("reason") || "",
      })});
      playSound("success");
      toast(`Updated ${cname}: ${res.new_balance} pts total.`, "good");
      render();
    });
  }));

  // V10: Digital Signature Pad on Quotes (smooth interpolated fill-dots, zero forbidden identifiers)
  app.querySelectorAll("[data-sign-quote]").forEach((btn) => btn.addEventListener("click", () => {
    const qid = Number(btn.dataset.signQuote);
    const qnum = btn.dataset.quoteNum || `Quote #${qid}`;
    openDialog(`<h2>Digital Signature · ${esc(qnum)}</h2>
      <label class="field">Signer Full Name<input class="input" name="signer_name" maxlength="120" placeholder="Client or approver name" required></label>
      <div class="field"><span>Draw signature below</span>
        <canvas class="sig-canvas" id="sig-pad-canvas" width="520" height="160"></canvas>
        <div class="row" style="justify-content:flex-end;margin-top:6px"><button type="button" class="button ghost small" id="sig-pad-clear">Clear</button></div>
      </div>`,
    async (f) => {
      const cvs = document.querySelector("#sig-pad-canvas");
      const png = cvs ? cvs.toDataURL("image/png") : "";
      await api(`/api/accounting/quotes/${qid}/sign`, {method: "POST", body: JSON.stringify({
        signer_name: f.get("signer_name"),
        signature_data: png,
      })});
      playSound("success");
      toast(`${qnum} signed and accepted.`, "good");
      render();
    });
    setTimeout(() => {
      const cvs = document.querySelector("#sig-pad-canvas");
      if (!cvs) return;
      const ctx = cvs.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, cvs.width, cvs.height);
      ctx.fillStyle = "#0f172a";
      let drawing = false, lastX = 0, lastY = 0;
      const pos = (ev) => {
        const r = cvs.getBoundingClientRect();
        return [(ev.clientX - r.left) * (cvs.width / r.width), (ev.clientY - r.top) * (cvs.height / r.height)];
      };
      const dot = (x, y) => { ctx.beginPath(); ctx.arc(x, y, 2.2, 0, Math.PI * 2); ctx.fill(); };
      cvs.addEventListener("pointerdown", (e) => { drawing = true; [lastX, lastY] = pos(e); dot(lastX, lastY); });
      cvs.addEventListener("pointermove", (e) => {
        if (!drawing) return;
        const [x, y] = pos(e);
        const dist = Math.hypot(x - lastX, y - lastY);
        const steps = Math.max(1, Math.ceil(dist / 2));
        for (let i = 1; i <= steps; i++) dot(lastX + (x - lastX) * (i / steps), lastY + (y - lastY) * (i / steps));
        lastX = x; lastY = y;
      });
      const stop = () => { drawing = false; };
      cvs.addEventListener("pointerup", stop);
      cvs.addEventListener("pointerleave", stop);
      document.querySelector("#sig-pad-clear")?.addEventListener("click", () => {
        ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, cvs.width, cvs.height); ctx.fillStyle = "#0f172a";
      });
    }, 40);
  }));

  app.querySelector("#acct-add-bill")?.addEventListener("click", () => {
    const coaOpts = coa.filter((c) => c.acct_type === "expense").map((c) => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.newBill"))}</h2>
      <div class="grid-2">
        <label class="field">${esc(t("acct.supplier"))}<input class="input" name="supplier_name" maxlength="120" required></label>
        <label class="field">${esc(t("invoice.number"))}<input class="input" name="bill_number" maxlength="60" placeholder="e.g. SUP-1042"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">${esc(t("acct.account"))}<select class="input" name="account_code">${coaOpts}</select></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("roster.date"))}<input class="input" name="issue_date" type="date" value="${todayIso}" required></label>
        <label class="field">${esc(t("invoice.due"))}<input class="input" name="due_date" type="date" value="${todayIso}" required></label>
      </div>
      <label class="field">${esc(t("invoice.notes"))}<textarea class="textarea" name="note" maxlength="400"></textarea></label>`,
    async (f) => {
      await api("/api/accounting/bills", {method: "POST", body: JSON.stringify({
        supplier_name: f.get("supplier_name"), bill_number: f.get("bill_number") || "",
        account_code: f.get("account_code") || "6900", issue_date: f.get("issue_date"),
        due_date: f.get("due_date"), amount_cents: toCents(f.get("amount")), note: f.get("note") || "",
      })});
      playSound("success");
      toast(t("acct.billSaved"), "good");
    });
  });

  app.querySelector("#acct-add-rec")?.addEventListener("click", () => {
    const clientOpts = clients.map((c) => `<option value="${c.id}">${esc(`${c.first_name} ${c.last_name}`.trim())} · ${esc(c.email)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.newRecurring"))}</h2>
      <label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${clientOpts}</select></label>
      <label class="field">${esc(t("invoice.description"))}<input class="input" name="description" maxlength="160" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">${esc(t("acct.cadence"))}<select class="input" name="cadence"><option value="weekly">Weekly</option><option value="fortnightly">Fortnightly</option><option value="monthly" selected>Monthly</option><option value="quarterly">Quarterly</option></select></label>
      </div>
      <label class="field">${esc(t("acct.nextRun"))}<input class="input" name="next_run_date" type="date" value="${todayIso}" required></label>`,
    async (f) => {
      await api("/api/accounting/recurring", {method: "POST", body: JSON.stringify({
        family_id: Number(f.get("family_id")), description: f.get("description"),
        amount_cents: toCents(f.get("amount")), cadence: f.get("cadence"),
        next_run_date: f.get("next_run_date"), auto_issue: true,
      })});
      playSound("success");
      toast(t("acct.recurringSaved"), "good");
    });
  });

  app.querySelector("#acct-add-coa")?.addEventListener("click", () => {
    openDialog(`<h2>${esc(t("acct.newAccount"))}</h2>
      <div class="grid-2">
        <label class="field">${esc(t("acct.code"))}<input class="input" name="code" maxlength="16" placeholder="e.g. 6450" required></label>
        <label class="field">${esc(t("treasury.type"))}<select class="input" name="acct_type"><option value="expense">Expense</option><option value="revenue">Revenue</option><option value="asset">Asset</option><option value="liability">Liability</option><option value="equity">Equity</option></select></label>
      </div>
      <label class="field">${esc(t("people.name"))}<input class="input" name="name" maxlength="100" required></label>`,
    async (f) => {
      await api("/api/accounting/coa", {method: "POST", body: JSON.stringify({
        code: f.get("code"), name: f.get("name"), acct_type: f.get("acct_type"), tax_default: "Taxable",
      })});
      playSound("success");
      toast(t("acct.accountSaved"), "good");
    });
  });

  app.querySelector("#acct-send-reminders")?.addEventListener("click", async () => {
    const res = await api("/api/accounting/send-overdue-reminders", {method: "POST", body: "{}"});
    playSound("success");
    toast(`${res.queued || 0} reminder(s) queued.`, "good");
  });

  app.querySelector("#acct-run-due")?.addEventListener("click", async () => {
    const res = await api("/api/accounting/recurring/run-due", {method: "POST", body: "{}"});
    playSound("success");
    toast(`${res.generated || 0} invoice(s) generated.`, "good");
    render();
  });

  app.querySelectorAll("[data-pay-bill]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/bills/${btn.dataset.payBill}/pay`, {method: "POST", body: JSON.stringify({method: "bank"})});
    playSound("success");
    toast(t("acct.billPaid"), "good");
    render();
  }));

  app.querySelectorAll("[data-void-bill]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/bills/${btn.dataset.voidBill}`, {method: "DELETE"});
    playSound("tap");
    render();
  }));

  app.querySelectorAll("[data-toggle-rec]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/recurring/${btn.dataset.toggleRec}/toggle`, {method: "POST", body: JSON.stringify({active: btn.dataset.recActive === "1"})});
    playSound("tap");
    render();
  }));

  app.querySelector("#acct-tax-vault")?.addEventListener("click", async () => {
    const res = await api("/api/accounting/auto-tax-vault", {method: "POST", body: "{}"});
    playSound("success");
    toast(res.transferred_cents > 0 ? `${money(res.transferred_cents)} reserved to Auto Tax Vault.` : (res.message || "Tax vault up to date."), "good");
    render();
  });

  app.querySelector("#acct-scan-bill")?.addEventListener("click", () => {
    const coaOpts = coa.filter((c) => c.acct_type === "expense").map((c) => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.scanBill"))}</h2>
      <p class="micro">${esc(t("acct.scanBillHint"))}</p>
      <label class="field">Receipt / invoice text<textarea class="textarea" name="raw_text" rows="5" placeholder="Paste supplier email or receipt text (e.g. Studio Power Co, Invoice #PWR-901, Total $245.00, GST $22.27)" required></textarea></label>`,
    async (f) => {
      const parsed = await api("/api/accounting/scan-bill", {method: "POST", body: JSON.stringify({raw_text: f.get("raw_text")})});
      await api("/api/accounting/bills", {method: "POST", body: JSON.stringify({
        supplier_name: parsed.supplier_name || "Scanned Supplier",
        bill_number: parsed.bill_number || "",
        account_code: parsed.account_code || "6900",
        issue_date: parsed.issue_date || todayIso,
        due_date: parsed.due_date || todayIso,
        amount_cents: parsed.amount_cents || 100,
        tax_cents: parsed.tax_cents || 0,
        note: "Auto-scanned from receipt/bill text",
      })});
      playSound("success");
      toast(`${parsed.supplier_name || "Bill"} scanned & saved (${money(parsed.amount_cents || 0)}).`, "good");
    });
  });

  app.querySelector("#acct-add-quote")?.addEventListener("click", () => {
    const clientOpts = clients.map((c) => `<option value="${c.id}">${esc(`${c.first_name} ${c.last_name}`.trim())} · ${esc(c.email)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.newQuote"))}</h2>
      <label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${clientOpts}</select></label>
      <label class="field">Title<input class="input" name="title" maxlength="140" required></label>
      <label class="field">${esc(t("invoice.description"))}<textarea class="textarea" name="description" maxlength="500"></textarea></label>
      <div class="grid-2">
        <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>
        <label class="field">Valid until<input class="input" name="valid_until" type="date" value="${todayIso}"></label>
      </div>`,
    async (f) => {
      await api("/api/accounting/quotes", {method: "POST", body: JSON.stringify({
        family_id: Number(f.get("family_id")), title: f.get("title"),
        description: f.get("description") || "", amount_cents: toCents(f.get("amount")),
        valid_until: f.get("valid_until") || "",
      })});
      playSound("success");
      toast(t("acct.quoteSaved"), "good");
    });
  });

  app.querySelectorAll("[data-convert-quote]").forEach((btn) => btn.addEventListener("click", async () => {
    const res = await api(`/api/accounting/quotes/${btn.dataset.convertQuote}/convert`, {method: "POST", body: "{}"});
    playSound("success");
    toast(`Converted to invoice ${res.invoice_number || ""}`, "good");
    render();
  }));

  app.querySelector("#acct-add-rule")?.addEventListener("click", () => {
    const coaOpts = coa.map((c) => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.newRule"))}</h2>
      <label class="field">If bank description contains<input class="input" name="match_text" maxlength="120" placeholder="e.g. OPENAI, TELSTRA, RENT" required></label>
      <div class="grid-2">
        <label class="field">${esc(t("acct.account"))}<select class="input" name="account_code">${coaOpts}</select></label>
        <label class="field">${esc(t("acct.category"))}<input class="input" name="category" value="software" maxlength="40"></label>
      </div>`,
    async (f) => {
      await api("/api/accounting/bank-rules", {method: "POST", body: JSON.stringify({
        match_text: f.get("match_text"), account_code: f.get("account_code") || "6900", category: f.get("category") || "general",
      })});
      playSound("success");
      toast(t("acct.ruleSaved"), "good");
    });
  });

  app.querySelector("#acct-apply-rules")?.addEventListener("click", async () => {
    const res = await api("/api/accounting/bank-rules/apply", {method: "POST", body: "{}"});
    playSound("success");
    toast(`${res.matched || 0} bank line(s) auto-reconciled.`, "good");
    render();
  });

  app.querySelectorAll("[data-del-rule]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/bank-rules/${btn.dataset.delRule}`, {method: "DELETE"});
    playSound("tap");
    render();
  }));

  app.querySelector("#acct-fee-split")?.addEventListener("click", () => {
    openDialog(`<h2>${esc(t("acct.feeSplit"))}</h2>
      <p class="micro">${esc(t("acct.feeSplitHint"))}</p>
      <div class="grid-2">
        <label class="field">Provider<select class="input" name="provider"><option value="Stripe">Stripe</option><option value="Square">Square</option><option value="Apple Pay">Apple Pay</option><option value="Google Pay">Google Pay</option><option value="PayID">PayID</option></select></label>
        <label class="field">${esc(t("roster.date"))}<input class="input" name="entry_date" type="date" value="${todayIso}" required></label>
      </div>
      <div class="grid-2">
        <label class="field">Gross sale amount<input class="input" name="gross" inputmode="decimal" placeholder="1000.00" required></label>
        <label class="field">Net bank deposit<input class="input" name="net" inputmode="decimal" placeholder="970.50" required></label>
      </div>`,
    async (f) => {
      const res = await api("/api/accounting/fee-split", {method: "POST", body: JSON.stringify({
        provider: f.get("provider"), entry_date: f.get("entry_date"),
        gross_cents: toCents(f.get("gross")), net_cents: toCents(f.get("net")),
      })});
      playSound("success");
      toast(`Posted fee split (fee ${money(res.fee_cents || 0)}).`, "good");
    });
  });

  app.querySelector("#acct-add-entity")?.addEventListener("click", () => {
    openDialog(`<h2>${esc(t("acct.newEntity"))}</h2>
      <label class="field">${esc(t("people.name"))}<input class="input" name="name" maxlength="120" placeholder="e.g. Sydney Branch" required></label>
      <div class="grid-2">
        <label class="field">Location<input class="input" name="location" maxlength="80" placeholder="City / Region"></label>
        <label class="field">ABN / Tax ID<input class="input" name="tax_number" maxlength="40"></label>
      </div>`,
    async (f) => {
      await api("/api/accounting/entities", {method: "POST", body: JSON.stringify({
        name: f.get("name"), location: f.get("location") || "", tax_number: f.get("tax_number") || "",
      })});
      playSound("success");
      toast(t("acct.entitySaved"), "good");
    });
  });

  app.querySelectorAll("[data-switch-entity]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/entities/${btn.dataset.switchEntity}/activate`, {method: "POST", body: "{}"});
    playSound("tap");
    render();
  }));

  app.querySelector("#acct-add-inv")?.addEventListener("click", () => {
    openDialog(`<h2>${esc(t("acct.newInventory"))}</h2>
      <div class="grid-2">
        <label class="field">SKU<input class="input" name="sku" maxlength="32" placeholder="e.g. SKU-101" required></label>
        <label class="field">${esc(t("people.name"))}<input class="input" name="name" maxlength="120" required></label>
      </div>
      <div class="grid-2">
        <label class="field">Cost price<input class="input" name="cost" inputmode="decimal" placeholder="0.00"></label>
        <label class="field">Sell price<input class="input" name="sell" inputmode="decimal" placeholder="0.00" required></label>
      </div>
      <div class="grid-2">
        <label class="field">Qty on hand<input class="input" name="qty" type="number" min="0" value="10" required></label>
        <label class="field">Low-stock alert at<input class="input" name="reorder" type="number" min="0" value="5"></label>
      </div>
      <label class="field">${esc(t("acct.supplier"))}<input class="input" name="supplier_name" maxlength="120"></label>`,
    async (f) => {
      await api("/api/accounting/inventory", {method: "POST", body: JSON.stringify({
        sku: f.get("sku"), name: f.get("name"), cost_cents: toCents(f.get("cost") || "0"),
        sell_cents: toCents(f.get("sell") || "0"), qty_on_hand: Number(f.get("qty") || 0),
        reorder_level: Number(f.get("reorder") || 5), supplier_name: f.get("supplier_name") || "",
      })});
      playSound("success");
      toast(t("acct.inventorySaved"), "good");
    });
  });

  app.querySelectorAll("[data-adj-inv]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/accounting/inventory/${btn.dataset.adjInv}/adjust`, {method: "POST", body: JSON.stringify({delta: Number(btn.dataset.delta)})});
    playSound("tap");
    render();
  }));

  app.querySelector("#acct-add-proj")?.addEventListener("click", () => {
    openDialog(`<h2>${esc(t("acct.newProject"))}</h2>
      <div class="grid-2">
        <label class="field">${esc(t("acct.code"))}<input class="input" name="code" maxlength="24" placeholder="e.g. PRJ-01" required></label>
        <label class="field">${esc(t("people.name"))}<input class="input" name="name" maxlength="120" required></label>
      </div>
      <label class="field">${esc(label("family"))}<input class="input" name="client_name" maxlength="120"></label>
      <div class="grid-2">
        <label class="field">Revenue<input class="input" name="revenue" inputmode="decimal" placeholder="0.00"></label>
        <label class="field">Cost<input class="input" name="cost" inputmode="decimal" placeholder="0.00"></label>
      </div>`,
    async (f) => {
      await api("/api/accounting/projects", {method: "POST", body: JSON.stringify({
        code: f.get("code"), name: f.get("name"), client_name: f.get("client_name") || "",
        revenue_cents: toCents(f.get("revenue") || "0"), cost_cents: toCents(f.get("cost") || "0"),
      })});
      playSound("success");
      toast(t("acct.projectSaved"), "good");
    });
  });

  app.querySelector("#acct-add-journal")?.addEventListener("click", () => {
    const coaOpts = coa.map((c) => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
    openDialog(`<h2>${esc(t("acct.newJournal"))}</h2>
      <div class="grid-2">
        <label class="field">${esc(t("roster.date"))}<input class="input" name="entry_date" type="date" value="${todayIso}" required></label>
        <label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference" maxlength="60" placeholder="e.g. JRN-001"></label>
      </div>
      <label class="field">Memo<input class="input" name="memo" maxlength="240" required></label>
      <div class="grid-2">
        <label class="field">Debit account<select class="input" name="dr_acct">${coaOpts}</select></label>
        <label class="field">Credit account<select class="input" name="cr_acct">${coaOpts}</select></label>
      </div>
      <label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00" required></label>`,
    async (f) => {
      const amt = toCents(f.get("amount"));
      await api("/api/accounting/journals", {method: "POST", body: JSON.stringify({
        entry_date: f.get("entry_date"), reference: f.get("reference") || "", memo: f.get("memo"),
        lines: [
          {account_code: f.get("dr_acct"), debit_cents: amt, credit_cents: 0, description: f.get("memo")},
          {account_code: f.get("cr_acct"), debit_cents: 0, credit_cents: amt, description: f.get("memo")},
        ],
      })});
      playSound("success");
      toast(t("acct.journalSaved"), "good");
    });
  });

  let searchTimer = null;
  app.querySelector("#acct-uni-search")?.addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    const val = e.target.value.trim();
    const box = app.querySelector("#acct-uni-results");
    if (!val) { box.style.display = "none"; box.innerHTML = ""; return; }
    searchTimer = setTimeout(async () => {
      const res = await api(`/api/accounting/search?q=${encodeURIComponent(val)}`);
      const items = res.results || [];
      box.style.display = "block";
      box.innerHTML = items.length
        ? `<div class="client-mini-list">${items.map((it) => `<div class="client-mini-item" style="cursor:pointer" data-view="${esc(it.view)}"><span><span class="tag">${esc(it.kind)}</span> <strong>${esc(it.title)}</strong> <span class="micro">${esc(it.sub || "")}</span></span>${it.amount_cents != null ? `<strong>${cash(it.amount_cents)}</strong>` : ""}</div>`).join("")}</div>`
        : `<p class="micro">${esc(t("acct.noSearchResults"))}</p>`;
    }, 180);
  });
}

async function securityView() {
  const data = await api("/api/security/overview");
  const score = Number(data.score) || 0;
  const gradeLabel = data.grade === "strong" ? t("security.gradeStrong") : (data.grade === "good" ? t("security.gradeGood") : t("security.gradeAttention"));
  const allMfaCheck = (data.checks || []).find((c) => c.id === "all_mfa");
  const checkMeta = {
    mfa: [t("security.checkMfa"), t("security.checkMfaSub"), t("security.fixMfa")],
    all_mfa: [t("security.checkAllMfa"), t("security.checkAllMfaSub", {count: allMfaCheck?.count || 0}), t("security.fixMfa")],
    sessions: [t("security.checkSessions"), t("security.checkSessionsSub", {count: (data.sessions || []).length}), ""],
    encryption: [t("security.checkEnc"), t("security.checkEncSub"), ""],
    audit: [t("security.checkAudit"), t("security.checkAuditSub"), ""],
    backups: [t("security.checkBackups"), t("security.checkBackupsSub"), t("security.fixBackups")],
  };
  const checkRows = (data.checks || []).map((c) => {
    const [title, sub, fix] = checkMeta[c.id] || [c.id, "", ""];
    return `<li class="sec-check ${c.ok ? "is-ok" : "is-warn"}">
      <span class="sec-mark" aria-hidden="true">${icon(c.ok ? "check" : "alert")}</span>
      <div class="sec-text"><b>${esc(title)}</b><small>${esc(sub)}</small></div>
      ${!c.ok && c.action && fix ? `<button class="button sm secondary" type="button" data-view="${esc(c.action)}">${esc(fix)}</button>` : `<span class="pill" data-status="${c.ok ? "confirmed" : "held"}">${esc(c.ok ? t("security.ok") : t("security.needsAction"))}</span>`}
    </li>`;
  }).join("");

  const sessions = data.sessions || [];
  const otherCount = sessions.filter((s) => !s.current).length;
  const sessionRows = sessions.map((s) => `<div class="sec-device">
    <div class="sec-dev-info"><b>${esc(s.device)} ${s.current ? `<span class="pill" data-status="confirmed">${esc(t("security.thisDevice"))}</span>` : ""}</b><small>${esc(s.ip_address)} · ${esc(s.auth_method)} · ${esc(formatDay(String(s.created_at).slice(0, 10)))}</small></div>
    ${!s.current ? `<button class="button sm ghost danger" type="button" data-revoke-session="${esc(s.id)}">${esc(t("security.signOutDevice"))}</button>` : ""}
  </div>`).join("");

  const actRows = (data.activity || []).map((ev) => `<tr><td>${esc(formatDay(String(ev.created_at).slice(0, 10)))}</td><td><span class="mono">${esc(ev.action)}</span></td><td>${esc(ev.detail || ev.entity_type || "—")}</td></tr>`).join("");

  const headActions = otherCount > 0 ? `<button class="button danger" type="button" id="revoke-other-sessions">${icon("logout")}<span>${esc(t("security.signOutOthers"))} (${otherCount})</span></button>` : "";

  const ringColor = data.grade === "strong" ? "#10b981" : (data.grade === "good" ? "#f59e0b" : "#ef4444");

  app.innerHTML = shell(t("nav.security"), `<div class="sec-grid">
    <section class="card sec-score-card">
      <div class="sec-score-head">
        <div><p class="eyebrow">${esc(t("security.scoreTitle"))}</p><h2 class="sec-score-num">${score}<span>/100</span></h2><span class="pill" data-status="${data.grade === "strong" ? "confirmed" : (data.grade === "good" ? "held" : "overdue")}">${esc(gradeLabel)}</span></div>
        <div class="sec-ring-wrap" style="--ring-pct:${Math.max(0, Math.min(100, score))};--ring-color:${ringColor}" aria-hidden="true">
          <div class="sec-ring-val"><strong>${score}</strong><span>/100</span></div>
        </div>
      </div>
      <div class="sec-bar" aria-hidden="true"><i style="width:${score}%"></i></div>
      <p class="micro">${esc(t("security.scoreHint"))}</p>
      <ul class="sec-checks">${checkRows}</ul>
    </section>
    <section class="card">
      <div class="card-head"><h2><span class="card-icon">${icon("lock")}</span>${esc(t("security.devicesTitle"))} <span class="count">${sessions.length}</span></h2></div>
      <p class="micro">${esc(t("security.devicesHint"))}</p>
      <div class="sec-devices">${sessionRows || empty("security.noDevices")}</div>
    </section>
  </div>
  <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("audit")}</span>${esc(t("security.activityTitle"))}</h2></div>
    <div class="table-wrap"><table class="table"><thead><tr><th>${esc(t("audit.when"))}</th><th>${esc(t("audit.action"))}</th><th>${esc(t("audit.record"))}</th></tr></thead><tbody>${actRows || `<tr><td colspan="3">${empty("security.noActivity")}</td></tr>`}</tbody></table></div>
  </section>`, headActions);

  app.querySelectorAll("[data-revoke-session]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/security/sessions/${encodeURIComponent(btn.dataset.revokeSession)}`, {method: "DELETE"});
    playSound("success");
    toast(t("security.deviceSignedOut"), "good");
    render();
  }));
  app.querySelector("#revoke-other-sessions")?.addEventListener("click", async () => {
    if (!window.confirm(t("security.signOutOthersConfirm"))) return;
    await api("/api/security/sessions/revoke-others", {method: "POST", body: "{}"});
    playSound("success");
    toast(t("security.othersSignedOut"), "good");
    render();
  });
}

async function safetyView() {
  const data = await api("/api/safety-reports");
  const reports = data.reports || [];
  const manage = isManager();
  const incCount = reports.filter((r) => r.kind === "incident").length;
  const faCount = reports.filter((r) => r.kind === "first_aid").length;
  const openCount = reports.filter((r) => r.status === "open").length;

  const openSafetyModal = (kind = "incident") => {
    playSound("tap");
    const isFa = kind === "first_aid";
    const todayIso = new Date().toISOString().slice(0, 10);
    openDialog(`<h2>${esc(isFa ? t("safety.newFirstAid") : t("safety.newIncident"))}</h2>
      <input type="hidden" name="kind" value="${kind}">
      <div class="grid-2">
        <label class="field">${esc(t("roster.date"))}<input class="input" name="occurred_on" type="date" value="${todayIso}" required></label>
        <label class="field">${esc(t("safety.time"))}<input class="input" name="occurred_time" type="time"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("safety.location"))}<input class="input" name="location" maxlength="160" required></label>
        <label class="field">${esc(t("safety.severity"))}<select class="input" name="severity"><option value="low">${esc(t("safety.sevLow"))}</option><option value="medium">${esc(t("safety.sevMed"))}</option><option value="high">${esc(t("safety.sevHigh"))}</option><option value="critical">${esc(t("safety.sevCrit"))}</option></select></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("safety.personName"))}<input class="input" name="person_name" maxlength="120" required></label>
        <label class="field">${esc(t("safety.personRole"))}<select class="input" name="person_role"><option value="client">Client</option><option value="staff">Staff</option><option value="visitor">Visitor</option></select></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(t("safety.contact"))}<input class="input" name="person_contact" maxlength="160"></label>
        <label class="field">${esc(isFa ? t("safety.emergencyContact") : t("safety.witnesses"))}<input class="input" name="${isFa ? "emergency_contact" : "witnesses"}" maxlength="160"></label>
      </div>
      <div class="grid-2">
        <label class="field">${esc(isFa ? t("safety.injuryType") : t("safety.category"))}<input class="input" name="category" maxlength="80" placeholder="${isFa ? "Cut, Sprain, Bruise, Burn..." : "Safety Hazard, Near Miss, Property..."}"></label>
        ${isFa ? `<label class="field">${esc(t("safety.bodyPart"))}<input class="input" name="body_part" maxlength="120"></label>` : `<label class="field">${esc(t("safety.notified"))}<input class="input" name="notified_party" maxlength="200"></label>`}
      </div>
      <label class="field">${esc(t("safety.description"))}<textarea class="textarea" name="description" maxlength="2000" required></textarea></label>
      <label class="field">${esc(isFa ? t("safety.treatment") : t("safety.actionTaken"))}<textarea class="textarea" name="action_taken" maxlength="2000"></textarea></label>
      ${isFa ? `<div class="grid-2"><label class="field">${esc(t("safety.supplies"))}<input class="input" name="supplies_used" maxlength="400"></label><label class="field">${esc(t("safety.firstAider"))}<input class="input" name="first_aider" maxlength="120"></label></div>` : ""}
      <label class="field">${esc(t("safety.preventive"))}<input class="input" name="preventive_action" maxlength="1000"></label>`,
    async (f) => {
      await api("/api/safety-reports", {method: "POST", body: JSON.stringify({
        kind,
        occurred_on: f.get("occurred_on"),
        occurred_time: f.get("occurred_time") || "",
        location: f.get("location") || "",
        severity: f.get("severity") || "low",
        person_name: f.get("person_name") || "",
        person_role: f.get("person_role") || "client",
        person_contact: f.get("person_contact") || "",
        emergency_contact: f.get("emergency_contact") || "",
        category: f.get("category") || "",
        body_part: f.get("body_part") || "",
        description: f.get("description") || "",
        action_taken: f.get("action_taken") || "",
        supplies_used: f.get("supplies_used") || "",
        first_aider: f.get("first_aider") || "",
        witnesses: f.get("witnesses") || "",
        notified_party: f.get("notified_party") || "",
        preventive_action: f.get("preventive_action") || "",
      })});
      playSound("success");
      toast(t("safety.saved"), "good");
    });
  };

  const headActions = `<button class="button secondary" type="button" id="new-first-aid">${icon("safety")}<span>${esc(t("safety.newFirstAid"))}</span></button>
    <button class="button magic" type="button" id="new-incident">${icon("plus")}<span>${esc(t("safety.newIncident"))}</span></button>`;

  const kpis = `<div class="kpi-row">
    ${metricCard({label: t("safety.total"), value: reports.length, icon: "safety"}, 0)}
    ${metricCard({label: t("safety.incidents"), value: incCount, icon: "alert"}, 1)}
    ${metricCard({label: t("safety.firstAid"), value: faCount, icon: "shield"}, 2)}
    ${metricCard({label: t("safety.openCount"), value: openCount, icon: "clock", alert: openCount > 0}, 3)}
  </div>`;

  const templatesBar = `<section class="safety-templates">
    <a class="treasury-act" href="/api/safety-reports/blank/incident/print" target="_blank" rel="noopener"><span class="ta-icon info">${icon("finance")}</span><span><b>${esc(t("safety.blankIncident"))}</b><small>${esc(t("safety.blankSub"))}</small></span></a>
    <a class="treasury-act" href="/api/safety-reports/blank/first_aid/print" target="_blank" rel="noopener"><span class="ta-icon good">${icon("safety")}</span><span><b>${esc(t("safety.blankFirstAid"))}</b><small>${esc(t("safety.blankSub"))}</small></span></a>
  </section>`;

  const rows = reports.map((r) => `<tr data-sf-kind="${esc(r.kind)}" data-row-text="${esc(`${r.report_number} ${r.person_name} ${r.location} ${r.category} ${r.description}`.toLowerCase())}">
    <td><strong class="inv-num">${esc(r.report_number)}</strong><span class="micro">${esc(formatDay(r.occurred_on))}</span></td>
    <td><span class="pill" data-status="${r.kind === "first_aid" ? "confirmed" : "held"}">${esc(r.kind === "first_aid" ? t("safety.firstAid") : t("safety.incident"))}</span></td>
    <td><strong>${esc(r.person_name || "—")}</strong><span class="micro">${esc(r.location || "")}</span></td>
    <td><span class="pill" data-status="${r.severity === "high" || r.severity === "critical" ? "overdue" : (r.severity === "medium" ? "held" : "paid")}">${esc(r.severity)}</span></td>
    <td>${pill(r.status)}</td>
    <td class="row-actions">
      <a class="button sm ghost" href="/api/safety-reports/${r.id}/print" target="_blank" rel="noopener">${icon("eye")}${esc(t("invoice.view"))}</a>
      ${manage && r.status !== "closed" ? `<button class="button sm secondary" type="button" data-close-report="${r.id}">${esc(t("safety.markClosed"))}</button>` : ""}
    </td>
  </tr>`).join("");

  const filterBar = `<div class="finance-bar">
    <div class="chip-row" role="group">
      <button type="button" class="chip" data-sf-filter="all" aria-pressed="true">${esc(t("common.all"))} <b>${reports.length}</b></button>
      <button type="button" class="chip" data-sf-filter="incident" aria-pressed="false">${esc(t("safety.incidents"))} <b>${incCount}</b></button>
      <button type="button" class="chip" data-sf-filter="first_aid" aria-pressed="false">${esc(t("safety.firstAid"))} <b>${faCount}</b></button>
    </div>
    <label class="search-box">${icon("search")}<input type="search" data-filter-rows placeholder="${esc(t("safety.search"))}" aria-label="${esc(t("safety.search"))}"></label>
  </div>`;

  app.innerHTML = shell(t("nav.safety"), `${kpis}${templatesBar}
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("safety")}</span>${esc(t("safety.logTitle"))} <span class="count">${reports.length}</span></h2></div>${filterBar}
    <div class="table-wrap"><table class="table sortable" id="safety-table"><thead><tr><th>#</th><th>${esc(t("treasury.type"))}</th><th>${esc(t("safety.personName"))}</th><th>${esc(t("safety.severity"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead><tbody>${rows || `<tr><td colspan="6">${empty("safety.none")}</td></tr>`}</tbody></table></div></section>`, headActions);

  app.querySelector("#new-incident")?.addEventListener("click", () => openSafetyModal("incident"));
  app.querySelector("#new-first-aid")?.addEventListener("click", () => openSafetyModal("first_aid"));
  app.querySelectorAll("[data-sf-filter]").forEach((chip) => chip.addEventListener("click", () => {
    playSound("tap");
    const want = chip.dataset.sfFilter;
    app.querySelectorAll("[data-sf-filter]").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    app.querySelectorAll("#safety-table tbody tr[data-sf-kind]").forEach((row) => {
      row.hidden = want !== "all" && row.dataset.sfKind !== want;
    });
  }));
  app.querySelectorAll("[data-close-report]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/safety-reports/${btn.dataset.closeReport}/status`, {method: "POST", body: JSON.stringify({status: "closed"})});
    playSound("success");
    toast(t("safety.closedToast"), "good");
    render();
  }));
  bindRowFilter();
}

function calendarPanel() {
  return `<section class="panel" id="calendar-panel"><h2>${esc(t("calendar.title"))}</h2><p>${esc(t("calendar.body"))}</p><div class="copy-field"><input class="input" id="calendar-url" readonly placeholder="${esc(t("calendar.none"))}"><button class="button" type="button" id="calendar-make">${esc(t("calendar.make"))}</button></div><p class="micro">${esc(t("calendar.private"))}</p></section>`;
}

function bindCalendarPanel() {
  app.querySelector("#calendar-make")?.addEventListener("click", async () => {
    const data = await api("/api/calendar-feed", {method: "POST", body: "{}"});
    const url = data.url.startsWith("/") ? `${location.origin}${data.url}` : data.url;
    const field = app.querySelector("#calendar-url");
    field.value = url;
    field.select();
    try { await navigator.clipboard.writeText(url); app.querySelector("#calendar-make").textContent = t("calendar.copied"); } catch (_) { /* clipboard may be blocked */ }
  });
}

async function businessPanels() {
  const section = app.querySelector('section[aria-labelledby="view-title"]');
  if (!section) return;
  const [cfg, messages] = await Promise.all([api("/api/tax-settings"), api("/api/messaging")]);
  const on = (value) => value ? `<span class="ok">${esc(t("settings.ready"))}</span>` : `<span class="off">${esc(t("settings.notSet"))}</span>`;
  const check = (name, value) => `<input type="checkbox" name="${name}" ${value ? "checked" : ""}>`;
  const html = `
  <form id="tax-form" class="panel"><h2>${esc(t("tax.title"))}</h2><p>${esc(t("tax.body"))}</p>
    <label class="field"><span>${esc(t("tax.registered", {tax: cfg.tax_label}))}</span>${check("tax_registered", cfg.tax_registered)}</label>
    <label class="field">${esc(t("tax.rate", {tax: cfg.tax_label}))}<input class="input" name="tax_rate" inputmode="decimal" value="${esc(cfg.tax_rate_bp / 100)}"></label>
    <label class="field"><span>${esc(t("tax.inclusive", {tax: cfg.tax_label}))}</span>${check("prices_include_tax", cfg.prices_include_tax)}</label>
    <label class="field">${esc(cfg.business_number_label)}<input class="input" name="business_number" value="${esc(cfg.business_number)}" autocomplete="off"></label>
    ${cfg.abn_valid === false ? `<p class="warn">${esc(t("error.abnInvalid"))}</p>` : ""}
    <label class="field">${esc(t("tax.legalName"))}<input class="input" name="legal_name" value="${esc(cfg.legal_name)}"></label>
    <label class="field">${esc(t("tax.address"))}<input class="input" name="business_address" value="${esc(cfg.business_address)}"></label>
    <label class="field">${esc(t("tax.prefix"))}<input class="input" name="invoice_prefix" value="${esc(cfg.invoice_prefix)}" maxlength="12"></label>
    <label class="field">${esc(t("tax.terms"))}<input class="input" name="payment_terms_days" type="number" min="0" max="365" value="${esc(cfg.payment_terms_days)}"></label>
    <label class="field">${esc(t("tax.bank"))}<textarea class="textarea" name="bank_details">${esc(cfg.bank_details)}</textarea></label>
    <label class="field">${esc(t("tax.footer"))}<input class="input" name="invoice_footer" value="${esc(cfg.invoice_footer)}"></label>
    <div class="grid-2 brand-row"><label class="field">${esc(t("tax.accent"))}<span class="colour-field"><input type="color" name="invoice_accent" value="${esc(cfg.invoice_accent || "#6d4aff")}"><code>${esc(cfg.invoice_accent || "#6d4aff")}</code></span></label><label class="field">${esc(t("tax.logo"))}<input class="input" name="invoice_logo" type="url" placeholder="https://" value="${esc(cfg.invoice_logo || "")}"></label></div><p class="micro">${esc(t("tax.brandHint"))}</p>
    <h3>${esc(t("tax.feesTitle"))}</h3>
    <label class="field">${esc(t("tax.noShowFee"))}<input class="input" name="noshow_fee" inputmode="decimal" value="${esc(centsToInput(cfg.noshow_fee_cents))}"></label>
    <label class="field">${esc(t("tax.lateFee"))}<input class="input" name="late_fee" inputmode="decimal" value="${esc(centsToInput(cfg.late_cancel_fee_cents))}"></label>
    <label class="field"><span>${esc(t("tax.chase"))}</span>${check("overdue_reminders", cfg.overdue_reminders)}</label>
    <h3>${esc(t("reviews.title"))}</h3><p class="micro">${esc(t("reviews.body"))}</p>
    <label class="field">${esc(t("reviews.link"))}<input class="input" name="review_link" type="url" placeholder="https://g.page/r/…" value="${esc(cfg.review_link)}"></label>
    <label class="field">${esc(t("reviews.delay"))}<input class="input" name="review_delay_hours" type="number" min="0" max="336" value="${esc(cfg.review_delay_hours)}"></label>
    <button class="button" type="submit">${esc(t("settings.save"))}</button><p id="tax-result" role="status"></p><p class="error" id="tax-error" role="alert"></p></form>
  <section class="panel" id="messaging-panel"><h2>${esc(t("messages.title"))}</h2><p>${esc(t("messages.body"))}</p>
    <div class="status-grid"><div>${esc(t("messages.email"))}<strong>${on(messages.email.configured)}</strong></div><div>${esc(t("messages.sms"))}<strong>${on(messages.sms.configured)}</strong>${messages.sms.configured ? `<span class="micro">${esc(messages.sms.provider)} · ${esc(messages.sms.channel)}</span>` : ""}</div><div>${esc(t("messages.auto"))}<strong>${messages.auto_send_seconds ? esc(t("messages.every", {seconds: messages.auto_send_seconds})) : `<span class="off">${esc(t("audit.off"))}</span>`}</strong></div><div>${esc(t("messages.counts"))}<strong>${esc(t("messages.countLine", {sent: messages.sent, queued: messages.queued, failed: messages.failed}))}</strong></div></div>
    ${messages.last_failed ? `<p class="warn">${esc(t("messages.lastFailed", {to: messages.last_failed.to_address, detail: messages.last_failed.detail}))}</p>` : ""}
    ${!messages.email.configured ? `<p class="micro">${esc(t("messages.setupHint"))}</p>` : ""}
    <div class="row-actions"><button class="button secondary" type="button" data-test-message="email">${esc(t("messages.testEmail"))}</button><button class="button secondary" type="button" data-test-message="sms">${esc(t("messages.testSms"))}</button><button class="button ghost" type="button" id="send-due">${esc(t("messages.sendDue"))}</button></div><p id="messaging-result" role="status"></p></section>
  ${isOwner() ? `<section class="panel" id="export-panel"><h2>${esc(t("export.title"))}</h2><p>${esc(t("export.body"))}</p><div class="row-actions"><a class="button" href="/api/export/csv" download>${esc(t("export.csv"))}</a><a class="button secondary" href="/api/export/database" download>${esc(t("export.database"))}</a></div><p class="micro">${esc(t("export.note"))}</p><p class="micro backup-status" id="backup-status" role="status"></p></section>` : ""}
  ${calendarPanel()}`;
  (section.querySelector(".view-body") || section).insertAdjacentHTML("beforeend", html);
  if (isOwner()) {
    api("/api/backups").then((info) => {
      const spot = app.querySelector("#backup-status");
      if (!spot) return;
      spot.textContent = info.latest
        ? t("backup.last", {when: new Intl.DateTimeFormat(i18n.locale(), {dateStyle: "medium", timeStyle: "short"}).format(new Date(info.latest.created_at)), count: info.count})
        : t("backup.none");
    }).catch(() => {});
  }
  bindCalendarPanel();
  app.querySelector("#tax-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = new FormData(event.target);
    try {
      await api("/api/tax-settings", {method: "PUT", body: JSON.stringify({
        tax_registered: f.get("tax_registered") === "on", tax_rate_bp: Math.round((Number(f.get("tax_rate")) || 0) * 100),
        prices_include_tax: f.get("prices_include_tax") === "on", business_number: f.get("business_number") || "",
        business_number_label: cfg.business_number_label, legal_name: f.get("legal_name") || "", business_address: f.get("business_address") || "",
        invoice_prefix: f.get("invoice_prefix") || "INV-", receipt_prefix: cfg.receipt_prefix, payment_terms_days: Number(f.get("payment_terms_days")) || 0,
        bank_details: f.get("bank_details") || "", invoice_footer: f.get("invoice_footer") || "",
        invoice_accent: f.get("invoice_accent") || "", invoice_logo: f.get("invoice_logo") || "",
        noshow_fee_cents: toCents(f.get("noshow_fee")), late_cancel_fee_cents: toCents(f.get("late_fee")),
        overdue_reminders: f.get("overdue_reminders") === "on", review_link: f.get("review_link") || "",
        review_delay_hours: Number(f.get("review_delay_hours")) || 0})});
      app.querySelector("#tax-result").textContent = t("settings.saved");
      app.querySelector("#tax-error").textContent = "";
    } catch (err) { app.querySelector("#tax-error").textContent = err.message; }
  });
  const say = (id, text) => { app.querySelector(id).textContent = text; };
  app.querySelectorAll("[data-test-message]").forEach((button) => button.addEventListener("click", async () => {
    try { const r = await api("/api/messaging/test", {method: "POST", body: JSON.stringify({channel: button.dataset.testMessage})}); say("#messaging-result", r.delivery); }
    catch (err) { say("#messaging-result", err.message); }
  }));
  app.querySelector("#send-due").addEventListener("click", async () => { const r = await api("/api/outbound/process", {method: "POST", body: "{}"}); say("#messaging-result", r.delivery); });
  app.querySelector("#xero-connect")?.addEventListener("click", async () => {
    try { const r = await api("/api/xero/connect", {method: "POST", body: "{}"}); location.href = r.url; } catch (err) { say("#xero-result", err.message); }
  });
  app.querySelector("#xero-sync")?.addEventListener("click", async () => {
    try { const r = await api("/api/xero/sync", {method: "POST", body: "{}"}); say("#xero-result", t("xero.synced", {pushed: r.pushed, failed: r.failed})); } catch (err) { say("#xero-result", err.message); }
  });
  app.querySelector("#xero-disconnect")?.addEventListener("click", async () => { await api("/api/xero/disconnect", {method: "POST", body: "{}"}); render(); });
}

async function settingsView() {
  const manage = state.session.user.role === "owner" || state.session.user.role === "manager";
  if (!manage) {
    const locales = (state.config.locales || []).map((item) => `<option value="${esc(item.id)}" ${item.id===(state.session.user.locale || state.config.locale) ? "selected" : ""}>${esc(item.name)}</option>`).join("");
    const zones = (state.config.time_zones || []).map((zone) => `<option value="${esc(zone)}" ${zone===state.session.user.time_zone ? "selected" : ""}>${esc(zone)}</option>`).join("");
    app.innerHTML = shell(t("nav.settings"), `<form id="locale-form" class="panel"><h2>${esc(t("settings.myLanguage"))}</h2><label class="field">${esc(t("settings.myLanguage"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.myZone"))}<select class="input" name="time_zone"><option value="">${esc(t("settings.zoneHint"))}</option>${zones}</select></label><button class="button" type="submit">${esc(t("settings.save"))}</button><p id="locale-result" role="status"></p></form>${calendarPanel()}`);
    bindCalendarPanel();
    await auth.securityPanels(app.querySelector(".view-body"));
    app.querySelector("#locale-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(event.target);
      await chooseLocale(String(data.get("locale") || "en"), String(data.get("time_zone") || ""));
      document.querySelector("#locale-result").textContent = t("settings.saved");
    });
    return;
  }
  const [policy, health, ucfg] = await Promise.all([
    api("/api/booking-policy"),
    api("/api/health"),
    api("/api/universal-config").catch(() => ({active: {}, countries: [], industries: []})),
  ]);
  const locales = (state.config.locales || []).map((item) => `<option value="${esc(item.id)}" ${item.id===state.config.locale ? "selected" : ""}>${esc(item.name)}</option>`).join("");
  const zones = (state.config.time_zones || []).map((zone) => `<option value="${esc(zone)}" ${zone===(state.session.user.time_zone || state.config.time_zone) ? "selected" : ""}>${esc(zone)}</option>`).join("");
  const uActive = ucfg.active || {};
  const countryOpts = (ucfg.countries || []).map((c) => `<option value="${esc(c.code)}" ${c.code === uActive.country ? "selected" : ""}>${esc(`${c.name} (${c.currency} · ${c.tax_label} ${(c.tax_rate_bp / 100).toFixed(0)}%)`)}</option>`).join("");
  const industryOpts = (ucfg.industries || []).map((ind) => `<option value="${esc(ind.code)}" ${ind.code === uActive.industry ? "selected" : ""}>${esc(ind.name)}</option>`).join("");
  const universalCard = state.session.user.role === "owner" ? `<form id="universal-config-form" class="panel">
    <div class="card-head">
      <h2><span class="card-icon">${icon("globe")}</span>${esc(t("settings.universalTitle"))}</h2>
      <a class="button sm secondary" href="/api/universal-config/export" download>${esc(t("settings.universalExport"))}</a>
    </div>
    <p class="micro">${esc(t("settings.universalHint"))}</p>
    <div class="grid-2">
      <label class="field">${esc(t("settings.universalCountry"))}<select class="input" name="country">${countryOpts}</select></label>
      <label class="field">${esc(t("settings.universalIndustry"))}<select class="input" name="industry">${industryOpts}</select></label>
    </div>
    <div class="row-actions"><button class="button magic" type="submit">${esc(t("settings.universalApply"))}</button></div>
  </form>` : "";
  app.innerHTML = shell(t("nav.settings"), `${universalCard}<form id="locale-form" class="panel"><h2>${esc(t("settings.locale"))}</h2><label class="field">${esc(t("settings.myLanguage"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.myZone"))}<select class="input" name="time_zone"><option value="">${esc(t("settings.zoneHint"))}</option>${zones}</select></label><p class="micro">${esc(t("settings.zoneHint"))}</p><button class="button" type="submit">${esc(t("settings.save"))}</button><p id="locale-result" role="status"></p></form>
    <form id="region-form" class="panel"><h2>${esc(t("settings.region"))}</h2><div class="row-actions"><button class="button sm secondary" type="button" id="auto-adapt-region">${icon("globe")}<span>${esc(t("settings.autoAdapt"))}</span></button></div><label class="field">${esc(t("settings.locale"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.country"))}<input class="input" name="country" maxlength="2" value="${esc(state.config.country || "")}" required></label><label class="field">${esc(t("settings.currency"))}<input class="input" name="currency" maxlength="3" value="${esc(state.config.currency || "")}" required></label><label class="field">${esc(t("settings.timeZone"))}<select class="input" name="time_zone">${zones}</select></label><label class="field">${esc(t("settings.weekStart"))}<select class="input" name="week_start"><option value="1" ${Number(state.config.week_start)===1 ? "selected" : ""}>${esc(t("settings.monday"))}</option><option value="0" ${Number(state.config.week_start)===0 ? "selected" : ""}>${esc(t("settings.sunday"))}</option></select></label><label class="field">${esc(t("settings.dateStyle"))}<select class="input" name="date_style"><option value="short" ${state.config.date_style==="short" ? "selected" : ""}>${esc(t("settings.styleShort"))}</option><option value="medium" ${state.config.date_style!=="short" && state.config.date_style!=="long" ? "selected" : ""}>${esc(t("settings.styleMedium"))}</option><option value="long" ${state.config.date_style==="long" ? "selected" : ""}>${esc(t("settings.styleLong"))}</option></select></label><label class="field">${esc(t("settings.taxLabel"))}<input class="input" name="tax_label" value="${esc(state.config.tax_label || "")}" required></label><button class="button" type="submit">${esc(t("settings.regionSave"))}</button><p id="region-result" role="status"></p><p class="error" id="region-error" role="alert"></p></form>
    <form id="policy-form" class="panel"><p>${esc(health.mailer_configured ? t("settings.mailOn") : t("settings.mailOff"))} ${esc(health.payments_enabled ? t("settings.payOn") : t("settings.payOff"))} ${esc(t("settings.cardNote"))}</p>
    <label class="field"><span>${esc(t("settings.public"))}</span><input type="checkbox" name="public_enabled" ${policy.public_enabled ? "checked" : ""}></label>
    <label class="field">${esc(t("settings.window"))}<input class="input" name="cancel_window_hours" type="number" min="0" max="1440" value="${esc(policy.cancel_window_hours)}" required></label>
    <label class="field">${esc(t("settings.reminder"))}<input class="input" name="reminder_hours" type="number" min="0" max="720" value="${esc(policy.reminder_hours)}" required></label>
    <label class="field">${esc(t("settings.cancelPolicy"))}<textarea class="textarea" name="cancellation_policy" required>${esc(policy.cancellation_policy)}</textarea></label>
    <label class="field">${esc(t("settings.noShowPolicy"))}<textarea class="textarea" name="noshow_policy" required>${esc(policy.noshow_policy)}</textarea></label>
    <label class="field">${esc(t("settings.deposit"))}<input class="input" name="deposit_cents" type="number" min="0" value="${esc(policy.deposit_cents)}" required></label>
    <label class="field"><span>${esc(t("settings.waitAuto"))}</span><input type="checkbox" name="waitlist_auto" ${policy.waitlist_auto !== false ? "checked" : ""}></label>
    <label class="field">${esc(t("settings.waitMinutes"))}<input class="input" name="waitlist_claim_minutes" type="number" min="10" max="2880" value="${esc(policy.waitlist_claim_minutes || 120)}" required></label>
    <button class="button" type="submit">${esc(t("settings.save"))}</button><p id="policy-result" role="status"></p><p class="error" id="policy-error" role="alert"></p></form>`);
  app.querySelector("#universal-config-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    await api("/api/universal-config", {method: "PUT", body: JSON.stringify({
      country: f.get("country"),
      industry: f.get("industry"),
    })});
    state.config = await api("/api/public-config");
    applyBrand();
    playSound("success");
    toast(t("settings.universalSaved"), "good");
    render();
  });
  app.querySelector("#policy-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    try {
      await api("/api/booking-policy", {method:"PUT", body: JSON.stringify({
        public_enabled: data.get("public_enabled") === "on",
        cancel_window_hours: Number(data.get("cancel_window_hours")),
        reminder_hours: Number(data.get("reminder_hours")),
        cancellation_policy: data.get("cancellation_policy"),
        noshow_policy: data.get("noshow_policy"),
        deposit_cents: Number(data.get("deposit_cents") || 0),
        waitlist_auto: data.get("waitlist_auto") === "on",
        waitlist_claim_minutes: Number(data.get("waitlist_claim_minutes") || 120),
      })});
      document.querySelector("#policy-result").textContent = t("settings.saved");
      document.querySelector("#policy-error").textContent = "";
    } catch (err) { document.querySelector("#policy-error").textContent = err.message; }
  });
  app.querySelector("#locale-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    await chooseLocale(String(data.get("locale") || "en"), String(data.get("time_zone") || ""));
    document.querySelector("#locale-result").textContent = t("settings.saved");
  });
  app.querySelector("#auto-adapt-region")?.addEventListener("click", () => {
    playSound("tap");
    const rf = app.querySelector("#region-form");
    if (!rf) return;
    const tz = (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (_) { return ""; } })();
    const lang = (navigator.language || "en-AU");
    const cc = (lang.split("-")[1] || "AU").toUpperCase().slice(0, 2);
    const CURRENCY = {AU: "AUD", NZ: "NZD", US: "USD", CA: "CAD", GB: "GBP", IE: "EUR", DE: "EUR", FR: "EUR", ES: "EUR", IT: "EUR", NL: "EUR", PT: "EUR", AT: "EUR", BE: "EUR", BR: "BRL", MX: "MXN", SG: "SGD", CN: "CNY", HK: "HKD", JP: "JPY", IN: "INR", ZA: "ZAR", CH: "CHF", AE: "AED"};
    const TAX = {AU: "GST", NZ: "GST", SG: "GST", GB: "VAT", IE: "VAT", DE: "MwSt.", FR: "TVA", ES: "IVA", PT: "IVA", BR: "ICMS", CA: "GST/HST", US: "Sales tax", JP: "CT", IN: "GST", ZA: "VAT", AE: "VAT"};
    rf.country.value = /^[A-Z]{2}$/.test(cc) ? cc : "AU";
    rf.currency.value = CURRENCY[rf.country.value] || "USD";
    rf.tax_label.value = TAX[rf.country.value] || "Tax";
    rf.week_start.value = rf.country.value === "US" ? "0" : "1";
    if (tz && [...rf.time_zone.options].some((o) => o.value === tz)) rf.time_zone.value = tz;
    toast(`${rf.country.value} · ${rf.currency.value} · ${rf.tax_label.value}`, "good");
  });
  app.querySelector("#region-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try {
      await api("/api/region", {method:"PUT", body: JSON.stringify({locale: data.locale, country: String(data.country || "").toUpperCase(), currency: String(data.currency || "").toUpperCase(), time_zone: data.time_zone, week_start: Number(data.week_start), date_style: data.date_style, tax_label: data.tax_label})});
      state.config = await api("/api/public-config");
      applyBrand();
      document.querySelector("#region-result").textContent = t("settings.saved");
      document.querySelector("#region-error").textContent = "";
      render();
    } catch (err) { document.querySelector("#region-error").textContent = err.message; }
  });
  await businessPanels();
  await auth.securityPanels(app.querySelector(".view-body"));
}

async function auditView() {
  const [health, audit] = await Promise.all([api("/api/health"), api("/api/audit")]);
  app.innerHTML = shell(t("nav.audit"), `<div class="panel"><p>${esc(t("audit.summary", {database: health.database, accounting: health.xero_enabled ? t("audit.on") : t("audit.off"), mailer: health.mailer_configured ? t("audit.configured") : t("audit.notConfigured"), payments: health.payments_enabled ? t("audit.on") : t("audit.off")}))}</p><table class="table"><thead><tr><th>${esc(t("audit.when"))}</th><th>${esc(t("audit.action"))}</th><th>${esc(t("audit.record"))}</th></tr></thead><tbody>${audit.events.map((event) => `<tr><td>${esc(formatDay(String(event.created_at).slice(0, 10)))}</td><td>${esc(event.action)}</td><td>${esc(event.entity_type)} ${esc(event.entity_id || "")}</td></tr>`).join("")}</tbody></table></div>`);
}

async function chooseLocale(locale, timeZone) {
  document.cookie = `portal_locale=${encodeURIComponent(locale)}; Path=/; SameSite=Lax; Max-Age=31536000`;
  if (state.session) {
    const saved = await api("/api/me/preferences", {method:"POST", body: JSON.stringify({locale, time_zone: timeZone || ""})});
    state.session.user.locale = saved.locale || "";
    state.session.user.time_zone = saved.time_zone || "";
  }
  await i18n.load(locale);
  state.config = await api("/api/public-config");
  applyBrand();
  fillLocales();
  render();
}

function fillLocales() {
  const select = document.querySelector("#locale-select");
  if (!select) return;
  const current = state.session?.user?.locale || state.config?.locale || i18n.locale();
  select.innerHTML = (state.config?.locales || []).map((item) => `<option value="${esc(item.id)}" ${item.id===current ? "selected" : ""}>${esc(item.name)}</option>`).join("");
  select.value = current;
  document.querySelector("#locale-label").textContent = t("common.language");
  paintChrome();
}

async function signOut() {
  try { await api("/api/logout", {method:"POST", body:"{}"}); } catch (_) {}
  state.session = null;
  state.onboarding = undefined;
  state.notify = null;
  brandKit().reset();
  state.view = "home";
  render();
}
document.querySelector("#sign-out").addEventListener("click", () => { closeAccount(); signOut(); });
document.querySelector("#account-theme").addEventListener("click", () => {
  const nxt = nextThemeMode();
  setTheme(nxt);
  toast(`Appearance: ${(THEME_MODES.find(([id]) => id === nxt) || ["", nxt])[1]}`, "good");
});
const navLayoutBtn = document.querySelector("#nav-layout-toggle");
const paintNavLayoutBtn = () => {
  if (!navLayoutBtn) return;
  const mode = document.documentElement.dataset.navLayout === "top" ? "top" : "left";
  navLayoutBtn.innerHTML = icon("panel");
  navLayoutBtn.title = mode === "top" ? "Switch to left sidebar" : "Switch to top menu bar";
};
paintNavLayoutBtn();
navLayoutBtn?.addEventListener("click", () => {
  const next = document.documentElement.dataset.navLayout === "top" ? "left" : "top";
  document.documentElement.dataset.navLayout = next;
  try { localStorage.setItem("kit-nav-layout", next); } catch (_) {}
  paintNavLayoutBtn();
  playSound("tap");
  toast(next === "top" ? "Switched to top menu bar." : "Switched to left sidebar.", "good");
});
document.addEventListener("pointermove", (e) => {
  const card = e.target?.closest?.(".metric, .treasury-act");
  if (!card) return;
  const r = card.getBoundingClientRect();
  card.style.setProperty("--mx", `${Math.round(e.clientX - r.left)}px`);
  card.style.setProperty("--my", `${Math.round(e.clientY - r.top)}px`);
}, {passive: true});
document.querySelector("#account-button").addEventListener("click", (event) => {
  const menu = document.querySelector("#account-menu");
  const open = menu.hidden;
  menu.hidden = !open;
  event.currentTarget.setAttribute("aria-expanded", String(open));
  if (open) menu.querySelector("button")?.focus();
});
document.addEventListener("click", (event) => { if (!event.target.closest("#account")) closeAccount(); });
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !document.querySelector("#account-menu").hidden) { closeAccount(); document.querySelector("#account-button").focus(); } });
document.querySelector("#notify").addEventListener("click", () => go(state.notify?.view || "messages"));
document.querySelector("#theme-toggle").addEventListener("click", () => {
  playSound("tap");
  const nxt = nextThemeMode();
  setTheme(nxt);
  toast(`Appearance: ${(THEME_MODES.find(([id]) => id === nxt) || ["", nxt])[1]}`, "good");
});
document.querySelector("#sound-toggle")?.addEventListener("click", () => { setSoundEnabled(!soundEnabled()); paintChrome(); });
document.querySelector(".topbar .brand")?.addEventListener("click", (event) => {
  if (!state.session) return;
  event.preventDefault();
  go(isManager() ? "brand" : "home");
});
document.querySelector("#open-palette").addEventListener("click", () => palette.open());
document.querySelector("#locale-select").addEventListener("change", (event) => {
  chooseLocale(event.target.value, state.session?.user?.time_zone || "");
});

/* ---------- AI Business Copilot Drawer Controller ---------- */
const copilotDrawer = document.querySelector("#copilot-drawer");
const copilotMsgs = document.querySelector("#copilot-messages");
const copilotInput = document.querySelector("#copilot-input");
function fmtCopilotText(raw) {
  return esc(String(raw || ""))
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/_(.+?)_/g, "<em>$1</em>")
    .replace(/\n/g, "<br>");
}
function openCopilot(initialQuestion = "") {
  if (!copilotDrawer) return;
  copilotDrawer.hidden = false;
  if (copilotMsgs && !copilotMsgs.childElementCount) {
    appendCopilotMsg("ai", "Hi — I'm your **AI Business Copilot**. Ask me about monthly profit, overdue invoices, expenses, cash flow forecasts, tax estimates, or say **\"Prepare an invoice for $250\"**. Every figure is pulled live from your ledger.");
  }
  playSound("tap");
  if (initialQuestion) {
    askCopilotQuestion(initialQuestion);
  } else {
    copilotInput?.focus();
  }
}
function closeCopilot() {
  if (copilotDrawer) copilotDrawer.hidden = true;
}
function appendCopilotMsg(role, text, citations = [], actions = []) {
  if (!copilotMsgs) return;
  const div = document.createElement("div");
  div.className = `copilot-msg ${role}`;
  let html = `<div>${fmtCopilotText(text)}</div>`;
  if (citations?.length) {
    html += `<div class="copilot-citations">${citations.map((c) => `<button type="button" class="copilot-cite" data-copilot-nav="${esc(c.view || "home")}">${esc(c.label)}</button>`).join("")}</div>`;
  }
  if (actions?.length) {
    html += `<div class="row" style="gap:6px;margin-top:10px;flex-wrap:wrap">${actions.map((a, idx) => `<button type="button" class="button ${a.type === "approve_draft_invoice" ? "primary" : "ghost"} small" data-copilot-act="${idx}">${esc(a.label)}</button>`).join("")}</div>`;
  }
  if (role === "ai") {
    html += `<div class="copilot-msg-foot"><button type="button" class="copilot-copy-btn" data-copilot-copy>Copy</button></div>`;
  }
  div.innerHTML = html;
  div.querySelector("[data-copilot-copy]")?.addEventListener("click", async (ev) => {
    const button = ev.currentTarget;
    const plain = String(text || "").replace(/\*\*/g, "").replace(/_/g, "");
    try {
      await navigator.clipboard.writeText(plain);
      button.textContent = "Copied";
      setTimeout(() => { button.textContent = "Copy"; }, 1600);
    } catch (_) { toast("Copy failed.", "bad"); }
  });
  div.querySelectorAll("[data-copilot-nav]").forEach((b) => b.addEventListener("click", () => {
    go(b.dataset.copilotNav);
  }));
  div.querySelectorAll("[data-copilot-act]").forEach((b) => b.addEventListener("click", async () => {
    const act = actions[Number(b.dataset.copilotAct)];
    if (!act) return;
    if (act.type === "navigate" && act.view) {
      go(act.view);
    } else if (act.type === "approve_draft_invoice" && act.payload) {
      b.disabled = true;
      try {
        const created = await api("/api/invoices", {
          method: "POST",
          body: JSON.stringify({
            family_id: act.payload.family_id,
            amount_cents: act.payload.amount_cents,
            due_date: act.payload.due_date,
            notes: act.payload.description,
            issue: false,
          }),
        });
        playSound("success");
        toast(`Draft invoice ${created?.number || ""} created for ${act.payload.client_name}.`, "good");
        appendCopilotMsg("ai", `Approved and saved **draft invoice ${created?.number || ""}** for **${act.payload.client_name}**.`, [{label: created?.number || "Open Invoices", view: "finance"}], [{type: "navigate", label: "View in Invoices", view: "finance"}]);
      } catch (err) {
        b.disabled = false;
        toast(err.message || "Could not create draft invoice.", "bad");
      }
    }
  }));
  copilotMsgs.appendChild(div);
  copilotMsgs.scrollTop = copilotMsgs.scrollHeight;
}
async function askCopilotQuestion(q) {
  const clean = (q || "").trim();
  if (!clean) return;
  appendCopilotMsg("user", clean);
  if (copilotInput) copilotInput.value = "";
  try {
    const res = await api("/api/copilot/ask", {method: "POST", body: JSON.stringify({question: clean})});
    appendCopilotMsg("ai", res.answer || "Done.", res.citations || [], res.actions || []);
    if (res.auto_navigate) go(res.auto_navigate);
  } catch (err) {
    appendCopilotMsg("ai", `Unable to query ledger: ${err.message || "Please sign in as an owner or manager."}`);
  }
}
document.querySelector("#copilot-fab")?.addEventListener("click", () => {
  if (copilotDrawer && !copilotDrawer.hidden) closeCopilot();
  else openCopilot();
});
document.querySelector("#copilot-close")?.addEventListener("click", closeCopilot);
document.querySelector("#copilot-form")?.addEventListener("submit", (e) => {
  e.preventDefault();
  askCopilotQuestion(copilotInput?.value || "");
});
document.querySelectorAll("[data-copilot-q]").forEach((btn) => btn.addEventListener("click", () => {
  askCopilotQuestion(btn.dataset.copilotQ);
}));
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "/" && state.session && isManager()) {
    e.preventDefault();
    if (copilotDrawer && !copilotDrawer.hidden) closeCopilot();
    else openCopilot();
  } else if (e.key === "Escape" && copilotDrawer && !copilotDrawer.hidden) {
    closeCopilot();
  }
});


let config;
try {
  config = await api("/api/public-config");
  try { localStorage.setItem("kit-config", JSON.stringify(config)); } catch (_) { /* private mode */ }
} catch (error) {
  // Offline or the server is restarting: open the last copy of the shell instead of a blank page.
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem("kit-config") || "null"); } catch (_) { saved = null; }
  if (!saved) {
    document.querySelector("#app").innerHTML = `<section class="panel offline-panel" role="alert"><h1>${esc(navigator.onLine === false ? "You're offline" : "Can't reach the portal")}</h1><p>${esc("Check your connection, then reload this page.")}</p><button class="button" type="button" id="offline-reload">${esc("Reload")}</button></section>`;
    document.querySelector("#offline-reload").addEventListener("click", () => location.reload());
    throw error;
  }
  config = saved;
}
state.config = config;
await i18n.load(config.locale || "en");
applyBrand();
fillLocales();
if (config.demo) state.demo = await api("/api/demo").catch(() => null);
if (config.needs_setup) state.view = "setup";

/* ---------- Refunds & returns ---------- */
const REFUND_REASONS = () => [["cancellation", t("status.cancellation")], ["no_show_waiver", t("status.no_show_waiver")], ["service_issue", t("status.service_issue")], ["goodwill", t("status.goodwill")], ["product_return", t("status.product_return")], ["other", t("status.other")]];
const REFUND_METHODS = () => [["bank", t("status.bank")], ["payid", t("status.payid")], ["card", t("status.card")], ["stripe", t("status.stripe")], ["apple_pay", t("status.apple_pay")], ["google_pay", t("status.google_pay")], ["cash", t("status.cash")], ["link", t("status.link")], ["store_credit", t("status.store_credit")], ["pack_credit", t("status.pack_credit")]];
const CONDITIONS = () => [["", "—"], ["unopened", t("status.unopened")], ["as_new", t("status.as_new")], ["used", t("status.used")], ["damaged", t("status.damaged")]];
const opts = (pairs, chosen = "") => pairs.map(([value, name]) => `<option value="${esc(value)}" ${value === chosen ? "selected" : ""}>${esc(name)}</option>`).join("");
const personName = (row) => `${row.first_name || row.client_first_name || ""} ${row.last_name || row.client_last_name || ""}`.trim();

function refundDialog({invoices, packs, invoiceId = ""}) {
  const refundable = invoices.filter((row) => !["draft", "void", "refunded"].includes(row.payment_status));
  const choices = refundable.map((row) => [String(row.id), `${row.number || ""} · ${personName(row)} · ${money(row.amount_cents - (row.credited_cents || 0))}`]);
  openDialog(`<div class="dialog-head"><span class="card-icon">${icon("refunds")}</span><div><h2>${esc(t("refunds.new"))}</h2><p class="micro">${esc(t("refunds.newHint"))}</p></div></div>
    <label class="field">${esc(t("refunds.invoice"))}<select class="input" name="invoice_id" required>${opts([["", "—"], ...choices], String(invoiceId))}</select></label>
    <div class="segmented" role="radiogroup" aria-label="${esc(t("refunds.type"))}"><label><input type="radio" name="kind" value="refund" checked><span>${esc(t("status.refund"))}</span></label><label><input type="radio" name="kind" value="return"><span>${esc(t("status.return"))}</span></label></div>
    <div class="segmented" role="radiogroup" aria-label="${esc(t("refunds.by"))}"><label><input type="radio" name="mode" value="amount" checked><span>${esc(t("refunds.byAmount"))}</span></label><label><input type="radio" name="mode" value="lines"><span>${esc(t("refunds.byLines"))}</span></label></div>
    <div data-mode="amount"><label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" placeholder="0.00"></label><p class="micro" data-max></p></div>
    <div data-mode="lines" hidden><div class="pick-lines" data-lines><p class="micro">${esc(t("refunds.pickInvoice"))}</p></div></div>
    <div class="grid-2"><label class="field">${esc(t("refunds.reason"))}<select class="input" name="reason" required>${opts(REFUND_REASONS(), "cancellation")}</select></label>
    <label class="field">${esc(t("refunds.method"))}<select class="input" name="method" required>${opts(REFUND_METHODS())}</select></label></div>
    <div class="grid-2" data-pack hidden><label class="field">${esc(t("refunds.pack"))}<select class="input" name="pack_id"></select></label><label class="field">${esc(t("refunds.sessions"))}<input class="input" name="pack_sessions" type="number" min="0" max="500" value="1"></label></div>
    <fieldset class="return-box" data-return hidden><legend>${esc(t("refunds.returnDetails"))}</legend><label class="field">${esc(t("credit.returned"))}<input class="input" name="items_returned" maxlength="500"></label>
    <div class="grid-2"><label class="field">${esc(t("credit.condition"))}<select class="input" name="item_condition">${opts(CONDITIONS())}</select></label><label class="check"><input type="checkbox" name="restock"><span>${esc(t("refunds.restock"))}</span></label></div></fieldset>
    <label class="field">${esc(t("refunds.notes"))}<textarea class="textarea" name="notes" maxlength="1000" rows="2"></textarea></label>
    <label class="check"><input type="checkbox" name="issue" checked><span>${esc(t("refunds.issueNow"))}</span></label>`,
  async (data) => {
    const mode = data.get("mode");
    const body = {invoice_id: Number(data.get("invoice_id")), kind: data.get("kind"), reason: data.get("reason"), method: data.get("method"), notes: data.get("notes") || "",
      items_returned: data.get("items_returned") || "", item_condition: data.get("item_condition") || "", restock: data.get("restock") === "on", issue: data.get("issue") === "on"};
    if (mode === "lines") {
      body.lines = [...document.querySelectorAll(".sheet-dialog [data-line-pick]")].filter((box) => box.checked).map((box) => ({line_id: Number(box.value), quantity: Number(box.closest(".pick-line").querySelector("input[type=number]").value) || 1}));
      if (!body.lines.length) throw new Error(t("refunds.pickLine"));
    } else {
      body.amount_cents = toCents(data.get("amount"));
      if (!(body.amount_cents > 0)) throw new Error(t("error.lineAmount"));
    }
    if (body.method === "pack_credit") { body.pack_id = Number(data.get("pack_id")) || null; body.pack_sessions = Number(data.get("pack_sessions")) || 0; }
    const result = await api("/api/refunds", {method: "POST", body: JSON.stringify(body)});
    toast(result.number ? t("refunds.issued", {number: result.number}) : t("refunds.saved"), "good");
  });
  const dialog = document.querySelector(".sheet-dialog:last-of-type");
  const form = dialog.querySelector("form");
  const sync = async () => {
    const kind = form.querySelector("[name=kind]:checked").value;
    const mode = form.querySelector("[name=mode]:checked").value;
    dialog.querySelector("[data-return]").hidden = kind !== "return";
    if (kind === "return" && form.reason.value === "cancellation") form.reason.value = "product_return";
    dialog.querySelector("[data-mode=amount]").hidden = mode !== "amount";
    dialog.querySelector("[data-mode=lines]").hidden = mode !== "lines";
    const invoice = refundable.find((row) => String(row.id) === form.invoice_id.value);
    const packBox = dialog.querySelector("[data-pack]");
    packBox.hidden = form.method.value !== "pack_credit";
    if (invoice) {
      const left = invoice.amount_cents - (invoice.credited_cents || 0);
      dialog.querySelector("[data-max]").textContent = t("refunds.maxHint", {amount: money(left), paid: money(invoice.paid_cents || 0)});
      if (!form.amount.value) form.amount.placeholder = centsToInput(Math.min(left, invoice.paid_cents || left));
      const mine = packs.filter((pack) => pack.family_id === invoice.family_id && pack.status !== "void");
      form.pack_id.innerHTML = opts(mine.map((pack) => [String(pack.pack_id), `${pack.name} · ${pack.sessions_remaining}/${pack.sessions_total}`])) || `<option value="">—</option>`;
    }
  };
  form.addEventListener("change", (event) => {
    if (event.target.name === "invoice_id") loadLines();
    sync();
  });
  async function loadLines() {
    const box = dialog.querySelector("[data-lines]");
    if (!form.invoice_id.value) return;
    box.innerHTML = skeletonLine();
    try {
      const detail = await api(`/api/invoices/${form.invoice_id.value}`);
      box.innerHTML = detail.lines.map((line) => `<label class="pick-line"><input type="checkbox" data-line-pick value="${line.id ?? 0}"><span><b>${esc(line.description)}</b><small>${esc(money(line.unit_cents))} × ${esc(String(line.quantity_x100 / 100))}</small></span><input class="input" type="number" min="0.01" step="0.01" max="${line.quantity_x100 / 100}" value="${line.quantity_x100 / 100}" aria-label="${esc(t("invoice.qty"))}"></label>`).join("");
    } catch (err) { box.textContent = err.message; }
  }
  if (invoiceId) loadLines();
  sync();
}
const skeletonLine = () => `<span class="skeleton-line" aria-hidden="true"></span>`;

function decisionDialog(item, packs) {
  const mine = packs.filter((pack) => pack.family_id === item.family_id && pack.status !== "void");
  openDialog(`<div class="dialog-head"><span class="card-icon">${icon("check")}</span><div><h2>${esc(t("refunds.approveTitle"))}</h2><p class="micro">${esc(item.invoice_number)} · ${esc(personName(item))}</p></div></div>
    ${item.client_note ? `<blockquote class="quote">${esc(item.client_note)}</blockquote>` : ""}
    <div class="grid-2"><label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" value="${esc(centsToInput(item.amount_cents))}" required></label>
    <label class="field">${esc(t("refunds.method"))}<select class="input" name="method">${opts(REFUND_METHODS())}</select></label></div>
    <div class="grid-2" data-pack hidden><label class="field">${esc(t("refunds.pack"))}<select class="input" name="pack_id">${opts(mine.map((pack) => [String(pack.pack_id), pack.name])) || `<option value="">—</option>`}</select></label><label class="field">${esc(t("refunds.sessions"))}<input class="input" name="pack_sessions" type="number" min="0" value="1"></label></div>
    ${item.kind === "return" ? `<div class="grid-2"><label class="field">${esc(t("credit.condition"))}<select class="input" name="item_condition">${opts(CONDITIONS())}</select></label><label class="check"><input type="checkbox" name="restock"><span>${esc(t("refunds.restock"))}</span></label></div>` : ""}
    <label class="field">${esc(t("refunds.notes"))}<textarea class="textarea" name="notes" rows="2" maxlength="1000"></textarea></label>
    <label class="check"><input type="checkbox" name="issue" checked><span>${esc(t("refunds.issueNow"))}</span></label>`,
  async (data) => {
    const body = {amount_cents: toCents(data.get("amount")), method: data.get("method"), notes: data.get("notes") || "", issue: data.get("issue") === "on",
      item_condition: data.get("item_condition") || "", restock: data.get("restock") === "on"};
    if (body.method === "pack_credit") { body.pack_id = Number(data.get("pack_id")) || null; body.pack_sessions = Number(data.get("pack_sessions")) || 0; }
    const result = await api(`/api/refunds/${item.id}/approve`, {method: "POST", body: JSON.stringify(body)});
    toast(result.number ? t("refunds.issued", {number: result.number}) : t("refunds.saved"), "good");
  });
  const dialog = document.querySelector(".sheet-dialog:last-of-type");
  const form = dialog.querySelector("form");
  form.method.addEventListener("change", () => { dialog.querySelector("[data-pack]").hidden = form.method.value !== "pack_credit"; });
}

async function refundsView() {
  const [data, invoices, packs] = await Promise.all([api("/api/refunds"), api("/api/invoices"), api("/api/credit-packs").catch(() => ({packs: []}))]);
  const s = data.summary || {};
  const filter = state.refundFilter || "";
  const rows = data.refunds.filter((row) => !filter || row.status === filter);
  const count = (status) => data.refunds.filter((row) => row.status === status).length;
  const chips = [["", t("refunds.all"), data.refunds.length], ["requested", t("status.requested"), count("requested")], ["approved", t("status.approved"), count("approved")], ["refunded", t("status.refunded"), count("refunded")], ["declined", t("status.declined"), count("declined")]]
    .map(([value, name, n]) => `<button type="button" class="chip" data-filter="${value}" aria-pressed="${filter === value}">${esc(name)}<b>${esc(numberFormat(n))}</b></button>`).join("");
  const reasonName = Object.fromEntries(REFUND_REASONS());
  const body = rows.map((row) => {
    const actions = [
      row.status === "requested" ? `<button class="button sm" type="button" data-approve-refund="${row.id}">${esc(t("refunds.approve"))}</button>` : "",
      row.status === "approved" ? `<button class="button sm" type="button" data-issue-refund="${row.id}">${esc(t("refunds.issue"))}</button>` : "",
      ["requested", "approved"].includes(row.status) ? `<button class="button sm ghost danger" type="button" data-decline-refund="${row.id}">${esc(t("refunds.decline"))}</button>` : "",
      row.status === "refunded" ? `<a class="button sm ghost" href="/credit-notes/${row.id}/print" target="_blank" rel="noopener">${icon("finance")}${esc(t("refunds.creditNote"))}</a>` : "",
      (row.kind === "return" || row.items_returned) ? `<a class="button sm ghost" href="/returns/${row.id}/print" target="_blank" rel="noopener">${esc(t("returnSlip.button"))}</a>` : "",
    ].join("");
    return `<tr><td data-sort="${esc(row.number || "")}"><strong class="mono">${esc(row.number || "—")}</strong><span class="micro">${esc(formatDay(String(row.created_at).slice(0, 10)))}</span></td><td><span class="mono">${esc(row.invoice_number)}</span></td><td><span class="who"><span class="avatar sm" data-uid="${Number(row.family_id) || ""}" data-tone="${(Number(row.family_id) || 0) % 6}">${esc(initials(row.first_name, row.last_name))}</span>${esc(personName(row))}</span></td><td>${pill(row.kind)} <span class="micro">${esc(reasonName[row.reason] || row.reason)}</span></td><td>${row.method ? esc(t(`status.${row.method}`)) : "—"}</td><td class="num" data-sort="${row.amount_cents}">${cash(row.amount_cents)}${row.tax_cents ? `<span class="micro">${esc(t("refunds.gstIn", {amount: money(row.tax_cents)}))}</span>` : ""}</td><td>${pill(row.status)}</td><td class="row-actions">${actions}</td></tr>`;
  }).join("");
  app.innerHTML = shell(t("nav.refunds"), `<div class="kpi-row">
      ${metricCard({label: t("refunds.refundedMonth"), value: s.refunded_month_cents || 0, kind: "money", icon: "refunds"}, 0)}
      ${metricCard({label: t("refunds.pending"), value: s.pending || 0, icon: "bell", alert: (s.pending || 0) > 0}, 1)}
      ${metricCard({label: t("refunds.notesMonth"), value: s.refunded_month_count || 0, icon: "finance"}, 2)}
      ${metricCard({label: t("refunds.returnsMonth"), value: s.returns_month || 0, icon: "credits"}, 3)}</div>
    <section class="card table-card"><div class="card-head"><h2><span class="card-icon">${icon("refunds")}</span>${esc(t("refunds.title"))}</h2><button class="button magic" type="button" data-new-refund>${icon("plus")}${esc(t("refunds.new"))}</button></div>
      <div class="chip-row" role="group" aria-label="${esc(t("refunds.filter"))}">${chips}</div>
      <table class="table sortable"><thead><tr><th>${esc(t("refunds.number"))}</th><th>${esc(t("refunds.invoice"))}</th><th>${esc(label("family"))}</th><th>${esc(t("refunds.reason"))}</th><th>${esc(t("refunds.method"))}</th><th class="num">${esc(t("finance.amount"))}</th><th>${esc(t("common.status"))}</th><th><span class="visually-hidden">${esc(t("refunds.actions"))}</span></th></tr></thead>
      <tbody>${body || `<tr><td colspan="8">${filter ? empty("refunds.noneFiltered") : empty("refunds.none")}</td></tr>`}</tbody></table>
      <p class="micro footnote">${esc(t("refunds.footnote"))}</p></section>`);
  const byId = Object.fromEntries(data.refunds.map((row) => [String(row.id), row]));
  app.querySelectorAll("[data-filter]").forEach((chip) => chip.addEventListener("click", () => { state.refundFilter = chip.dataset.filter; render(); }));
  app.querySelector("[data-new-refund]").addEventListener("click", () => refundDialog({invoices: invoices.invoices, packs: packs.packs}));
  const act = (selector, handler) => app.querySelectorAll(selector).forEach((button) => button.addEventListener("click", async () => { try { await handler(button); } catch (err) { toast(err.message, "bad"); } }));
  act("[data-approve-refund]", async (b) => decisionDialog(byId[b.dataset.approveRefund], packs.packs));
  act("[data-issue-refund]", async (b) => { const r = await api(`/api/refunds/${b.dataset.issueRefund}/issue`, {method: "POST", body: "{}"}); toast(t("refunds.issued", {number: r.number}), "good"); render(); });
  act("[data-decline-refund]", async (b) => { if (!window.confirm(t("refunds.declineConfirm"))) return; await api(`/api/refunds/${b.dataset.declineRefund}/decline`, {method: "POST", body: "{}"}); toast(t("refunds.declined"), ""); render(); });
}

function requestRefundDialog(invoice) {
  openDialog(`<div class="dialog-head"><span class="card-icon">${icon("refunds")}</span><div><h2>${esc(t("refunds.requestTitle"))}</h2><p class="micro">${esc(invoice.number || "")} · ${esc(money(invoice.amount_cents))}</p></div></div>
    <div class="segmented" role="radiogroup" aria-label="${esc(t("refunds.type"))}"><label><input type="radio" name="kind" value="refund" checked><span>${esc(t("status.refund"))}</span></label><label><input type="radio" name="kind" value="return"><span>${esc(t("status.return"))}</span></label></div>
    <label class="field">${esc(t("refunds.reason"))}<select class="input" name="reason" required>${opts(REFUND_REASONS(), "cancellation")}</select></label>
    <label class="field">${esc(t("refunds.amountOptional"))}<input class="input" name="amount" inputmode="decimal" placeholder="${esc(centsToInput(invoice.amount_cents - (invoice.credited_cents || 0)))}"></label>
    <label class="field">${esc(t("credit.returned"))}<input class="input" name="items_returned" maxlength="500"></label>
    <label class="field">${esc(t("refunds.tellUs"))}<textarea class="textarea" name="note" rows="3" maxlength="1000"></textarea></label>`,
  async (data) => {
    const body = {invoice_id: invoice.id, kind: data.get("kind"), reason: data.get("reason"), note: data.get("note") || "", items_returned: data.get("items_returned") || ""};
    const cents = toCents(data.get("amount"));
    if (cents > 0) body.amount_cents = cents;
    await api("/api/refunds/request", {method: "POST", body: JSON.stringify(body)});
    toast(t("refunds.requested"), "good");
  });
}

async function clientInvoicesView() {
  const [data, refunds] = await Promise.all([api("/api/invoices"), api("/api/refunds").catch(() => ({refunds: []}))]);
  const owing = data.invoices.filter((row) => ["unpaid", "partial", "overdue"].includes(row.payment_status)).reduce((sum, row) => sum + row.balance_cents, 0);
  const paid = data.invoices.reduce((sum, row) => sum + (row.paid_cents || 0), 0);
  const open = new Set(refunds.refunds.filter((row) => ["requested", "approved"].includes(row.status)).map((row) => row.invoice_id));
  const cards = data.invoices.map((invoice) => {
    const canAsk = !["draft", "void", "refunded"].includes(invoice.payment_status) && !open.has(invoice.id);
    return `<article class="doc-card" data-status="${esc(invoice.payment_status)}"><div class="doc-icon">${icon("finance")}</div><div class="doc-main"><div class="doc-top"><strong class="mono">${esc(invoice.number || "")}</strong>${pill(invoice.payment_status)}</div><p>${esc(invoice.description)}</p><p class="micro">${invoice.due_date ? `${esc(t("invoice.due"))} ${esc(formatDay(invoice.due_date))}` : ""}${invoice.payment_note ? ` · ${esc(invoice.payment_note)}` : ""}</p></div><div class="doc-amount"><span class="micro">${esc(invoice.balance_cents ? t("invoice.balance") : t("invoice.total"))}</span><b>${esc(money(invoice.balance_cents || invoice.amount_cents))}</b></div><div class="row-actions"><a class="button sm secondary" href="/invoices/${invoice.id}/print" target="_blank" rel="noopener">${esc(t("invoice.view"))}</a>${invoice.payment_url && invoice.balance_cents ? `<a class="button sm magic" href="${esc(invoice.payment_url)}" rel="noopener">${esc(t("booking.pay"))}</a>` : ""}${canAsk ? `<button class="button sm ghost" type="button" data-ask-refund="${invoice.id}">${esc(t("refunds.request"))}</button>` : ""}</div></article>`;
  }).join("");
  const asks = refunds.refunds.map((row) => `<li class="tl-item"><span class="tl-dot" aria-hidden="true"></span><div class="tl-body"><b>${esc(row.invoice_number)} · ${esc(money(row.amount_cents))}</b><span class="micro">${esc(formatDay(String(row.created_at).slice(0, 10)))} · ${esc(t(`status.${row.reason}`))}</span></div>${pill(row.status)}${row.status === "refunded" ? `<a class="button sm ghost" href="/credit-notes/${row.id}/print" target="_blank" rel="noopener">${esc(t("refunds.creditNote"))}</a>` : ""}</li>`).join("");
  app.innerHTML = shell(t("nav.invoices"), `<div class="kpi-row two">${metricCard({label: t("home.owing"), value: owing, kind: "money", icon: "wallet", alert: owing > 0}, 0)}${metricCard({label: t("invoice.paid"), value: paid, kind: "money", icon: "check"}, 1)}</div>
    <section class="card"><div class="card-head"><h2><span class="card-icon">${icon("finance")}</span>${esc(t("nav.invoices"))}</h2></div><div class="doc-list">${cards || empty("finance.none")}</div></section>
    ${asks ? `<section class="card"><div class="card-head"><h2><span class="card-icon">${icon("refunds")}</span>${esc(t("refunds.yours"))}</h2></div><ol class="timeline">${asks}</ol></section>` : ""}`);
  const byId = Object.fromEntries(data.invoices.map((row) => [String(row.id), row]));
  app.querySelectorAll("[data-ask-refund]").forEach((button) => button.addEventListener("click", () => requestRefundDialog(byId[button.dataset.askRefund])));
}

/* ---------- Boot ---------- */
const back = auth.takeParams();
state.authNotice = back.message;
const bootParams = new URLSearchParams(location.search);
let depositToast = null;
if (bootParams.has("deposit_paid")) {
  depositToast = [t("booking.depositThanks"), "good"];
  bootParams.delete("deposit_paid");
  const clean = bootParams.toString();
  history.replaceState(null, "", location.pathname + (clean ? `?${clean}` : "") + location.hash);
} else if (bootParams.has("deposit_cancelled")) {
  depositToast = [t("booking.depositCancelled"), ""];
  bootParams.delete("deposit_cancelled");
  const clean = bootParams.toString();
  history.replaceState(null, "", location.pathname + (clean ? `?${clean}` : "") + location.hash);
}
if (guest.route()) {
  // A guest link (manage a booking or claim a waitlist seat) needs no account.
} else if (back.verify) {
  auth.verifyView(back.verify);
} else {
  // Pick up a session that a Google/Apple redirect, an email link or a reload left behind.
  try {
    const me = await api("/api/session");
    if (!me.signed_in) throw new Error("signed out");
    delete me.signed_in;
    state.session = me;
    if (me.user?.locale && me.user.locale !== i18n.locale()) await i18n.load(me.user.locale);
    if (location.hash === "#security") state.view = "settings";
  } catch (_) { state.session = null; }
  render();
}
if (depositToast) toast(depositToast[0], depositToast[1]);

/* ---------- Installable app and offline shell ---------- */
function paintConnection() {
  let bar = document.querySelector("#offline-bar");
  if (navigator.onLine !== false) { bar?.remove(); document.body.classList.remove("is-offline"); return; }
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "offline-bar";
    bar.className = "offline-bar";
    bar.setAttribute("role", "status");
    document.body.prepend(bar);
  }
  bar.textContent = t("state.offlineBar");
  document.body.classList.add("is-offline");
}
window.addEventListener("online", paintConnection);
window.addEventListener("offline", paintConnection);
paintConnection();
if ("serviceWorker" in navigator && window.isSecureContext) {
  const registerWorker = () => navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  if (document.readyState === "complete") registerWorker(); else window.addEventListener("load", registerWorker, { once: true });
}
