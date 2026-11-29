import { createI18n } from "./i18n.js";
import { icon, emptyArt, sparkline, areaChart, skeleton, createPalette } from "./ui.js";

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
  const response = await fetch(path, {...options, headers, credentials: "same-origin"});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Request failed");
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
  document.querySelector("#brand-logo").src = config.logo || "/static/logo.svg";
  const contact = config.contact || {};
  document.querySelector("#footer-contact").textContent = [config.business_name, contact.address, contact.phone, contact.email].filter(Boolean).join(" · ");
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#06070c" : "#f5f6fb");
  paintChrome();
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
  try { localStorage.setItem("kit-theme", document.documentElement.dataset.theme); } catch (_) { /* private mode */ }
  if (state.config) applyBrand();
}
const isLight = () => document.documentElement.dataset.theme === "light";

/** Top bar buttons: theme toggle, search trigger and sign out, in the current language. */
function paintChrome() {
  const toggle = document.querySelector("#theme-toggle");
  const toggleLabel = isLight() ? t("theme.toDark") : t("theme.toLight");
  toggle.innerHTML = icon(isLight() ? "moon" : "sun");
  toggle.setAttribute("aria-label", toggleLabel);
  toggle.title = toggleLabel;
  const mac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  const trigger = document.querySelector("#open-palette");
  trigger.hidden = !state.session;
  trigger.innerHTML = `${icon("search")}<span class="label-text">${esc(t("palette.open"))}</span><kbd>${mac ? "⌘K" : "Ctrl K"}</kbd>`;
  trigger.setAttribute("aria-label", t("palette.open"));
  const signOut = document.querySelector("#sign-out");
  signOut.innerHTML = `${icon("logout")}<span class="label-text">${esc(t("auth.signOut"))}</span>`;
  signOut.setAttribute("aria-label", t("auth.signOut"));
}

function navItems() {
  if (!state.session) return [];
  const role = state.session.user.role;
  const items = [["home", t("nav.home")], ["people", label("participant_plural")], ["schedule", t("nav.schedule")], ["enrolments", t("nav.bookings")]];
  if (role !== "staff") items.push(["credits", t("nav.credits")]);
  items.push(["intake", t("nav.intake")], ["messages", t("nav.messages")]);
  if (role !== "family") items.push(["roster", t("nav.roster")], ["attendance", t("nav.attendance")], ["notes", t("nav.notes")], ["log", t("nav.log", {session: label("session")})], ["enquiries", t("nav.enquiries")]);
  if (role === "family") items.push(["finance", t("nav.invoices")], ["settings", t("nav.settings")]);
  if (role === "owner" || role === "manager") items.push(["notices", t("nav.notices")], ["finance", t("nav.invoices")], ["settings", t("nav.settings")], ["audit", t("nav.audit")]);
  if (state.session.mfa_setup_required) items.splice(0, items.length, ["mfa", t("nav.mfa")]);
  return items;
}
// The four destinations that sit on the phone tab bar; everything else is one tap away under More.
const TAB_BAR = {owner: ["home", "schedule", "enrolments", "finance"], manager: ["home", "schedule", "enrolments", "finance"], staff: ["home", "schedule", "roster", "attendance"], family: ["home", "enrolments", "finance", "messages"]};

function go(view) {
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
  return `${esc(value.slice(0, cut + 1))} <span class="gradient-text">${esc(value.slice(cut + 1).trim())}</span>`;
}

function loginView(error = "") {
  const demo = state.demo;
  const demoCard = demo ? `<section class="panel demo-card" aria-label="${esc(t("auth.tryDemo"))}"><h2><span class="live-dot" aria-hidden="true"></span>${esc(t("auth.tryDemo"))}</h2><p>${esc(t("auth.demoBody"))}</p><div class="row-actions"><button class="button" type="button" data-demo-role="owner">${esc(t("auth.openOwner"))}</button><button class="button secondary" type="button" data-demo-role="staff">${esc(t("auth.openStaff"))}</button><button class="button secondary" type="button" data-demo-role="family">${esc(t("auth.openClient"))}</button></div><p class="micro">${esc(t("auth.sharedPassword"))} <strong>${esc(demo.password)}</strong></p><ul>${demo.accounts.map((account) => `<li>${esc(account.name)} · ${esc(account.role === "family" ? label("family") : t("role." + account.role))}</li>`).join("")}</ul></section>` : "";
  app.innerHTML = `<section class="hero"><div class="hero-copy"><p class="eyebrow">${esc(label("family"))} · ${esc(label("staff"))} · ${esc(label("owner"))}</p><h1>${heroTitle(state.config.tagline || state.config.business_name)}</h1><p class="section-intro">${esc(t("home.clientBookBody"))}</p><div class="hero-cta"><a class="button" href="#public-booking">${esc(t("booking.title"))}${icon("arrow")}</a><a class="button secondary" href="#enquiry-form">${esc(t("enquiry.title"))}</a></div>${demoCard}</div>
    <form id="login-form" class="panel login-card"><h2>${esc(t("auth.signIn"))}</h2>
      <label class="field">${esc(t("auth.email"))}<input class="input" name="email" type="email" autocomplete="username" required></label>
      <label class="field">${esc(t("auth.password"))}<input class="input" name="password" type="password" autocomplete="current-password" required></label>
      <label class="field">${esc(t("auth.code"))}<input class="input" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" aria-describedby="code-hint"></label>
      <p id="code-hint" class="micro">${esc(t("auth.codeHint"))}</p>
      <p class="error" id="login-error" role="alert">${esc(error)}</p>
      <div class="row-actions"><button class="button" type="submit">${esc(t("auth.signIn"))}</button>${state.config.needs_setup ? `<button class="button secondary" type="button" id="show-setup">${esc(t("auth.firstRun"))}</button>` : ""}</div>
    </form></section>
    <div class="public-grid"><section id="public-booking" class="panel booking-panel" aria-label="${esc(t("booking.title"))}"><h2>${esc(t("booking.title"))}</h2><p id="public-booking-copy">${esc(t("booking.loading"))}</p></section>
    <form id="enquiry-form" class="panel"><h2>${esc(t("enquiry.title"))}</h2><p>${esc(t("enquiry.body"))}</p><label class="field">${esc(t("enquiry.name"))}<input class="input" name="name" required></label><label class="field">${esc(t("auth.email"))}<input class="input" name="email" type="email" required></label><label class="field">${esc(t("enquiry.phone"))}<input class="input" name="phone" type="tel"></label><label class="field">${esc(t("enquiry.message"))}<textarea class="textarea" name="message" required></textarea></label><p class="error" id="enquiry-error" role="alert"></p><div class="row-actions"><button class="button secondary" type="submit">${esc(t("enquiry.send"))}</button></div></form></div>`;
  document.querySelector("#sign-out").hidden = true;
  document.body.dataset.role = "public";
  document.querySelector("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    if (!data.code) delete data.code;
    try {
      state.session = await api("/api/login", {method:"POST", body: JSON.stringify(data)});
      if (state.session.user?.locale) await i18n.load(state.session.user.locale);
      state.view = state.session.mfa_setup_required ? "mfa" : "home";
      render();
    } catch (err) {
      loginView(err.message);
    }
  });
  document.querySelectorAll("[data-demo-role]").forEach((button) => button.addEventListener("click", async () => {
    try {
      state.session = await api("/api/demo/enter", {method:"POST", body: JSON.stringify({role: button.dataset.demoRole})});
      if (state.session.user?.locale) await i18n.load(state.session.user.locale);
      state.view = "home";
      render();
    } catch (err) {
      loginView(err.message);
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
  loadPublicBooking();
}

async function loadPublicBooking() {
  const box = document.querySelector("#public-booking");
  if (!box) return;
  try {
    const data = await api("/api/public/open-times");
    const policy = data.policy || {};
    const deposit = policy.payments_enabled && policy.deposit_cents ? ` ${t("booking.deposit", {amount: money(policy.deposit_cents)})}` : "";
    if (!policy.public_enabled) {
      box.innerHTML = `<h2>${esc(t("booking.title"))}</h2><p>${esc(t("booking.closed"))}</p>`;
      return;
    }
    const zone = activeZone();
    const part = (slot, opts) => {
      const when = slot.starts_at ? new Date(slot.starts_at) : null;
      return when && !Number.isNaN(when.getTime()) ? new Intl.DateTimeFormat(i18n.locale(), {...opts, timeZone: zone}).format(when) : "";
    };
    const options = data.times.map((slot, index) => `<label class="slot-option"><input type="radio" name="slot" value="${slot.class_id}|${esc(slot.occurrence_date)}" ${index === 0 ? "checked" : ""} required aria-label="${esc(formatWhen(slot))} · ${esc(slot.title)} · ${esc(t("booking.openCount", {count: slot.remaining}))}"><span class="slot-face"><span class="date-chip" aria-hidden="true"><small>${esc(part(slot, {weekday: "short"}) || formatDay(slot.occurrence_date))}</small><b>${esc(part(slot, {day: "numeric"}))}</b></span><span class="slot-time">${esc(part(slot, {hour: "numeric", minute: "2-digit"}) || slot.start_time || "")}</span><span class="slot-title">${esc(slot.title)}</span><span class="slot-left">${esc(t("booking.openCount", {count: slot.remaining}))}</span></span></label>`).join("");
    const policies = [
      policy.cancellation_policy ? `<p>${icon("shield")}<span>${esc(policy.cancellation_policy)}</span></p>` : "",
      `<p>${icon("clock")}<span>${esc(policy.noshow_policy || "")} ${esc(t("booking.cancelWindow", {hours: policy.cancel_window_hours}))}</span></p>`,
      deposit ? `<p>${icon("card")}<span>${esc(deposit.trim())}</span></p>` : "",
    ].join("");
    box.innerHTML = `<h2>${esc(t("booking.title"))}</h2><div class="policy">${policies}</div>
      ${options ? `<form id="public-book-form"><fieldset class="slot-picker"><legend>${esc(t("booking.openTime"))}</legend><div class="slot-grid">${options}</div></fieldset><div class="form-grid"><label class="field">${esc(t("enquiry.name"))}<input class="input" name="name" autocomplete="name" required></label><label class="field">${esc(t("auth.email"))}<input class="input" name="email" type="email" autocomplete="email" required></label><label class="field">${esc(t("enquiry.phone"))}<input class="input" name="phone" type="tel" autocomplete="tel"></label></div><div class="booking-submit"><button class="button" type="submit">${esc(t("booking.book"))}${icon("arrow")}</button><p id="booking-result" role="status"></p><p class="error" id="booking-error" role="alert"></p></div></form>` : empty("booking.none")}`;
    box.querySelector("#public-book-form")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.target);
      const [classId, occurrence] = String(form.get("slot") || "").split("|");
      try {
        const result = await api("/api/public/bookings", {method:"POST", body: JSON.stringify({class_id: Number(classId), occurrence_date: occurrence, name: form.get("name"), email: form.get("email"), phone: form.get("phone") || ""})});
        document.querySelector("#booking-error").textContent = "";
        document.querySelector("#booking-result").textContent = t("booking.booked", {code: result.cancel_token, delivery: result.delivery || ""});
        event.target.reset();
      } catch (err) {
        document.querySelector("#booking-error").textContent = err.message;
      }
    });
  } catch (err) {
    box.innerHTML = `<h2>${esc(t("booking.title"))}</h2><p class="error">${esc(err.message)}</p>`;
  }
}

function setupView() {
  const options = Object.keys(state.config.presets || {}).map((key) => `<option value="${esc(key)}">${esc(key)}</option>`).join("");
  const locales = (state.config.locales || []).map((item) => `<option value="${esc(item.id)}">${esc(item.name)}</option>`).join("");
  const zones = (state.config.time_zones || [state.config.time_zone || "UTC"]).map((zone) => `<option value="${esc(zone)}">${esc(zone)}</option>`).join("");
  app.innerHTML = `<section class="portal-head"><div><p class="eyebrow">${esc(t("auth.firstRunEyebrow"))}</p><h1>${esc(t("auth.setupTitle"))}</h1><p class="section-intro">${esc(t("auth.setupBody"))}</p></div></section>
    <form id="setup-form" class="panel" style="max-width:560px"><label class="field">${esc(t("auth.businessType"))}<select class="input" name="business_type">${options}</select></label><label class="field">${esc(t("auth.businessName"))}<input class="input" name="business_name" required></label><label class="field">${esc(t("auth.yourName"))}<input class="input" name="owner_name" required></label><label class="field">${esc(t("auth.email"))}<input class="input" name="owner_email" type="email" required></label><label class="field">${esc(t("auth.password"))}<input class="input" name="owner_password" type="password" minlength="12" required></label><label class="field">${esc(t("settings.locale"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.country"))}<input class="input" name="country" maxlength="2" value="${esc(state.config.country || "AU")}" required></label><label class="field">${esc(t("settings.currency"))}<input class="input" name="currency" maxlength="3" value="${esc(state.config.currency || "AUD")}" required></label><label class="field">${esc(t("settings.timeZone"))}<select class="input" name="time_zone">${zones}</select></label><label class="field">${esc(t("settings.weekStart"))}<select class="input" name="week_start"><option value="1">${esc(t("settings.monday"))}</option><option value="0">${esc(t("settings.sunday"))}</option></select></label><label class="field">${esc(t("settings.dateStyle"))}<select class="input" name="date_style"><option value="short">${esc(t("settings.styleShort"))}</option><option value="medium" selected>${esc(t("settings.styleMedium"))}</option><option value="long">${esc(t("settings.styleLong"))}</option></select></label><label class="field">${esc(t("settings.taxLabel"))}<input class="input" name="tax_label" value="${esc(state.config.tax_label || "Tax")}" required></label><p class="micro">${esc(t("auth.passwordHint"))}</p><p class="error" id="setup-error" role="alert"></p><button class="button" type="submit">${esc(t("auth.createOwner"))}</button></form>`;
  document.querySelector("#setup-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/api/setup", {method:"POST", body: JSON.stringify(Object.fromEntries(new FormData(event.target)))});
      state.config = await api("/api/public-config");
      applyBrand();
      state.view = "home";
      loginView(t("auth.created"));
    } catch (err) {
      document.querySelector("#setup-error").textContent = err.message;
    }
  });
}

function shell(title, inner) {
  const role = state.session.user.role;
  document.body.dataset.role = role;
  const items = navItems();
  const tabs = TAB_BAR[role] || TAB_BAR.family;
  const today = new Intl.DateTimeFormat(i18n.locale(), {dateStyle: "full", timeZone: activeZone()}).format(new Date());
  const buttons = items.map(([id, name]) => `<button type="button" data-view="${id}" ${tabs.includes(id) || items.length === 1 ? "data-primary" : ""} aria-current="${state.view===id ? "page" : "false"}">${icon(id)}<span class="menu-label">${esc(name)}</span></button>`).join("");
  const more = items.length > 1 ? `<button type="button" data-more aria-haspopup="dialog">${icon("more")}<span class="menu-label">${esc(t("nav.more"))}</span></button>` : "";
  return `<div class="workspace"><nav class="menu" aria-label="${esc(t("nav.label"))}">${buttons}${more}</nav><section aria-labelledby="view-title"><div class="portal-head"><div><p class="eyebrow">${esc(label(role === "family" ? "family" : role))}</p><h1 id="view-title">${esc(title)}</h1></div><p class="today">${esc(today)}</p></div><div class="view-body">${inner}</div></section></div>`;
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
  if (state.session.mfa_setup_required || state.view === "mfa") return mfaView();
  const section = app.querySelector('section[aria-labelledby="view-title"] .view-body');
  const changed = state.lastView !== state.view;
  let wait = null;
  if (section && changed) {
    app.querySelectorAll(".menu [data-view]").forEach((button) => button.setAttribute("aria-current", button.dataset.view === state.view ? "page" : "false"));
    wait = setTimeout(() => { section.innerHTML = skeleton(); }, 140);
  }
  const views = {home: homeView, people: peopleView, schedule: scheduleView, enrolments: enrolmentView, credits: creditsView, intake: intakeView, messages: messageView, roster: rosterView, attendance: attendanceView, notes: notesView, log: logView, notices: noticeView, finance: financeView, settings: settingsView, audit: auditView, enquiries: enquiryInbox};
  try {
    await (views[state.view] || homeView)();
  } finally {
    clearTimeout(wait);
  }
  stackTables();
  if (changed) app.querySelector(".view-body")?.classList.add("view-enter");
  state.lastView = state.view;
  app.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => go(button.dataset.view)));
  app.querySelector("[data-more]")?.addEventListener("click", () => palette.open());
}

const METRIC_ICONS = ["wallet", "alert", "trend", "people", "schedule", "finance", "notices", "enquiries"];
function metricCard(item, index) {
  const value = item.kind === "money" ? money(item.value) : numberFormat(item.value);
  const art = item.alert ? "alert" : (item.icon || METRIC_ICONS[index] || "sparkle");
  return `<article class="metric ${item.kind === "money" ? "money" : ""} ${item.alert ? "alert" : ""}"><div class="metric-top"><span>${esc(item.label)}</span><i class="metric-icon">${icon(art)}</i></div><strong>${esc(value)}</strong>${item.trend ? sparkline(item.trend, esc(t("home.revenueTrend"))) : ""}</article>`;
}

function revenuePanel(weeks) {
  if (!weeks?.length) return "";
  const values = weeks.map((week) => week.cents);
  const total = values.reduce((sum, value) => sum + value, 0);
  const half = Math.floor(values.length / 3);
  const recent = values.slice(-half).reduce((sum, value) => sum + value, 0);
  const before = values.slice(-half * 2, -half).reduce((sum, value) => sum + value, 0);
  const change = before ? Math.round(((recent - before) / before) * 100) : null;
  const short = new Intl.DateTimeFormat(i18n.locale(), {day: "numeric", month: "short", timeZone: "UTC"});
  const labels = weeks.map((week) => { const [y, m, d] = week.start.split("-").map(Number); return esc(short.format(new Date(Date.UTC(y, m - 1, d)))); });
  const delta = change === null ? "" : `<span class="delta ${change < 0 ? "down" : ""}">${change < 0 ? "↓" : "↑"} ${esc(new Intl.NumberFormat(i18n.locale(), {maximumFractionDigits: 0}).format(Math.abs(change)))}%</span> <span class="micro">${esc(t("home.trendVs", {weeks: half}))}</span>`;
  return `<section class="panel trend-card" aria-labelledby="trend-title"><div class="trend-head"><div><p class="eyebrow">${esc(t("home.revenueTrend"))}</p><h2 id="trend-title" class="visually-hidden">${esc(t("home.revenueTrend"))}</h2><p class="trend-total">${esc(money(total))}</p></div><div>${delta}</div></div>${areaChart(values, labels, esc(t("home.revenueTrend")))}</section>`;
}

async function homeView() {
  const me = state.session.user;
  const data = await api("/api/dashboard");
  let alerts = "";
  if (me.role === "family") {
    try {
      const [packs, intake] = await Promise.all([api("/api/credit-packs"), api("/api/intake")]);
      const low = packs.packs.filter((pack) => pack.low && pack.status !== "void");
      if (low.length) alerts += `<p class="warn">${low.map((pack) => esc(t("credits.remaining", {count: pack.sessions_remaining, session: new Intl.PluralRules(i18n.locale()).select(pack.sessions_remaining) === "one" ? label("session") : label("session_plural"), name: pack.name}))).join(". ")}</p>`;
      if (intake.required && !intake.submitted) alerts += `<p class="warn">${esc(t("home.intakeRequired"))}</p>`;
    } catch (_) { /* home still renders when a side panel is unavailable */ }
  }
  const icons = me.role === "family" ? ["people", "enrolments", "clock", "wallet"] : me.role === "staff" ? ["schedule", "roster", "clock"] : METRIC_ICONS;
  const metrics = data.metrics.map((item, index) => metricCard({...item, icon: icons[index]}, index)).join("");
  const card = (art, title, body, action = "") => `<article class="card"><h3><span class="card-icon">${icon(art)}</span>${esc(title)}</h3><p>${esc(body)}</p>${action}</article>`;
  const cards = me.role === "family"
    ? `<div class="grid grid-2">${card("enrolments", t("home.clientBookTitle"), t("home.clientBookBody"), `<button class="button" type="button" data-view="enrolments">${esc(t("booking.book"))}${icon("arrow")}</button>`)}${card("finance", t("home.clientPayTitle"), t("home.clientPayBody"), `<button class="button secondary" type="button" data-view="finance">${esc(t("nav.invoices"))}</button>`)}</div>`
    : `<div class="grid">${card("enrolments", t("home.bookingsTitle"), t("home.bookingsBody"))}${card("credits", t("home.creditsTitle"), t("home.creditsBody"))}${card("finance", t("home.invoicesTitle"), t("home.invoicesBody"))}</div>`;
  app.innerHTML = shell(t("home.hello", {name: me.first_name}), `${alerts}<div class="metric-row">${metrics}</div>${revenuePanel(data.revenue_weeks)}${cards}`);
}

function mfaView() {
  app.innerHTML = shell(t("mfa.title"), `<form id="mfa-form" class="panel"><p>${esc(t("mfa.body"))}</p><p id="mfa-secret"></p><label class="field">${esc(t("mfa.code"))}<input class="input" name="code" inputmode="numeric" required></label><p class="error" id="mfa-error"></p><button class="button" type="submit">${esc(t("mfa.confirm"))}</button></form>`);
  api("/api/mfa/setup", {method:"POST", body:"{}"}).then((data) => { document.querySelector("#mfa-secret").textContent = t("mfa.secret", {secret: data.secret}); }).catch((err) => { document.querySelector("#mfa-error").textContent = err.message; });
  document.querySelector("#mfa-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/api/mfa/confirm", {method:"POST", body: JSON.stringify({code: new FormData(event.target).get("code")})});
      state.session.mfa_setup_required = false;
      state.session.user.mfa_enabled = true;
      state.view = "home";
      render();
    } catch (err) { document.querySelector("#mfa-error").textContent = err.message; }
  });
}

async function peopleView() {
  const data = await api("/api/participants");
  app.innerHTML = shell(label("participant_plural"), `<div class="panel"><table class="table"><caption>${esc(label("participant_plural"))}</caption><thead><tr><th>${esc(t("people.name"))}</th><th>${esc(label("level"))}</th></tr></thead><tbody>${data.participants.map((person) => `<tr><td>${esc(person.first_name)} ${esc(person.last_name)}</td><td>${esc(person.level)}</td></tr>`).join("") || `<tr><td colspan="2">${empty("people.none")}</td></tr>`}</tbody></table></div>`);
}

async function scheduleView() {
  const data = await api("/api/classes");
  const groups = weekOrder().map((index) => {
    const rows = data.classes.filter((lesson) => lesson.weekday === index);
    return `<section class="panel"><h2>${esc(weekdayName(index))}</h2>${rows.map((lesson) => `<p><strong>${esc(lesson.title)}</strong> · ${esc(lesson.start_time)} · ${esc(t("schedule.minutes", {count: lesson.duration_minutes}))} · ${cash(lesson.price_cents)}</p>`).join("") || empty("schedule.none")}</section>`;
  }).join("");
  app.innerHTML = shell(t("nav.schedule"), `<div class="schedule-list">${groups}</div>`);
}

async function enrolmentView() {
  const family = state.session.user.role === "family";
  const [people, classes, enrolments, waiting, dated, openTimes] = await Promise.all([api("/api/participants"), api("/api/classes"), api("/api/enrolments"), api("/api/waitlist"), api("/api/bookings"), api("/api/open-times")]);
  const visitRows = dated.bookings.map((row) => `<article class="slot"><div><strong>${esc(row.first_name || row.guest_name)} ${esc(row.last_name || "")}</strong><p>${esc(row.title)} · ${esc(formatWhen(row))}</p>${pill(row.status)}</div><div class="row-actions">${row.status==="booked" ? `<button class="button secondary" type="button" data-cancel-booking="${row.id}">${esc(t("booking.cancel"))}</button>` : ""}${!family && (row.status==="booked" || row.status==="no_show") ? `<button class="button" type="button" data-attend="${row.id}">${esc(t("booking.attended"))}</button>` : ""}${!family && (row.status==="booked" || row.status==="attended") ? `<button class="button danger" type="button" data-noshow="${row.id}">${esc(t("booking.noShow"))}</button>` : ""}${row.payment_url ? `<a class="button ghost" href="${esc(row.payment_url)}">${esc(t("booking.pay"))}</a>` : ""}${row.status==="booked" && state.session.user.role !== "staff" ? `<button class="button ghost" type="button" data-reschedule="${row.id}">${esc(t("booking.reschedule"))}</button>` : ""}${row.status==="booked" ? `<a class="button ghost" href="/api/bookings/${row.id}/ics">${esc(t("calendar.add"))}</a>` : ""}${isManager() && row.status==="booked" ? `<button class="button ghost" type="button" data-deposit="${row.id}">${esc(t("payments.deposit"))}</button>` : ""}${isManager() && row.family_id && (row.status==="no_show" || row.status==="cancelled") ? `<button class="button ghost danger" type="button" data-fee="${row.status==="no_show" ? "no_show" : "late_cancel"}|${row.id}">${esc(row.status==="no_show" ? t("fees.noShow") : t("fees.lateCancel"))}</button>` : ""}</div></article>`).join("");
  const slots = openTimes.times.map((slot) => `<option value="${slot.class_id}|${esc(slot.occurrence_date)}">${esc(formatWhen(slot))} · ${esc(slot.title)} · ${esc(t("booking.openCount", {count: slot.remaining}))}</option>`).join("");
  app.innerHTML = shell(t("nav.bookings"), `<div class="panel"><h2>${esc(t("booking.openTimes"))}</h2><p>${esc(openTimes.policy.cancellation_policy || "")} ${esc(t("booking.cancelWindow", {hours: openTimes.policy.cancel_window_hours}))}</p>
    <h2>${esc(t("booking.dated"))}</h2><div class="slot-list">${visitRows || empty("booking.datedNone")}</div>
    ${family && slots ? `<form id="visit-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(t("booking.openTime"))}<select class="input" name="slot">${slots}</select></label><button class="button" type="submit">${esc(t("booking.book"))}</button><p class="error" id="visit-error" role="alert"></p></form>` : ""}
    <h2>${esc(t("booking.term"))}</h2><table class="table"><caption>${esc(t("nav.bookings"))}</caption><thead><tr><th>${esc(label("participant"))}</th><th>${esc(label("session"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${enrolments.enrolments.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="requested" && !family ? `<button class="button" type="button" data-confirm="${row.id}">${esc(t("booking.confirm"))}</button>` : ""}${family ? `<button class="button ghost" type="button" data-rebook="${row.id}">${esc(t("booking.rebook"))}</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <h2>${esc(t("booking.waitlist"))}</h2><table class="table"><tbody>${waiting.waitlist.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="waiting" && !family ? `<button class="button" type="button" data-book="${row.id}">${esc(t("booking.book"))}</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="4">${empty("booking.waitNone")}</td></tr>`}</tbody></table>
    ${family ? `<form id="enrol-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id">${classes.classes.map((lesson) => `<option value="${lesson.id}">${esc(lesson.title)}</option>`).join("")}</select></label><button class="button" type="submit">${esc(t("booking.request"))}</button><p class="error" id="enrol-error" role="alert"></p></form>` : ""}</div>`);
  app.querySelector("#visit-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    const [classId, occurrence] = String(data.get("slot") || "").split("|");
    try { await api("/api/bookings", {method:"POST", body: JSON.stringify({participant_id: Number(data.get("participant_id")), class_id: Number(classId), occurrence_date: occurrence})}); render(); }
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
  app.querySelectorAll("[data-deposit]").forEach((button) => button.addEventListener("click", () => {
    const methods = ["bank", "cash", "card", "link", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
    openDialog(`<h2>${esc(t("payments.deposit"))}</h2><label class="field">${esc(t("payments.amount"))}<input class="input" name="amount" inputmode="decimal" required></label><label class="field">${esc(t("invoice.method"))}<select class="input" name="method">${methods}</select></label><label class="field">${esc(t("invoice.referenceLabel"))}<input class="input" name="reference"></label>`,
      async (data) => { await api(`/api/bookings/${button.dataset.deposit}/deposit`, {method: "POST", body: JSON.stringify({amount_cents: toCents(data.get("amount")), method: data.get("method"), reference: data.get("reference") || ""})}); });
  }));
  app.querySelectorAll("[data-fee]").forEach((button) => button.addEventListener("click", async () => {
    const [fee, id] = button.dataset.fee.split("|");
    try { await api(`/api/bookings/${id}/fee`, {method: "POST", body: JSON.stringify({fee})}); window.alert(t("fees.drafted")); state.view = "finance"; render(); }
    catch (err) { window.alert(err.message); }
  }));
}

async function creditsView() {
  const data = await api("/api/credit-packs");
  const manage = state.session.user.role === "owner" || state.session.user.role === "manager";
  app.innerHTML = shell(t("nav.credits"), `<div class="panel"><table class="table"><caption>${esc(t("credits.packs"))}</caption><thead><tr><th>${esc(t("credits.name"))}</th><th>${esc(t("credits.kind"))}</th><th>${esc(t("credits.left"))}</th><th>${esc(t("common.status"))}</th></tr></thead><tbody>${data.packs.map((pack) => `<tr><td>${esc(pack.name)}</td><td>${pill(pack.kind)}</td><td class="money">${esc(numberFormat(pack.sessions_remaining))} / ${esc(numberFormat(pack.sessions_total))} ${pack.low ? pill("low") : ""}</td><td>${pill(pack.status)}</td></tr>`).join("") || `<tr><td colspan="4">${empty("credits.none")}</td></tr>`}</tbody></table>
    ${manage ? `<form id="pack-form"><label class="field">${esc(t("credits.familyId"))}<input class="input" name="family_id" type="number" required></label><label class="field">${esc(t("credits.name"))}<input class="input" name="name" required></label><label class="field">${esc(t("credits.kind"))}<select class="input" name="kind"><option value="pack">${esc(t("status.pack"))}</option><option value="membership">${esc(t("status.membership"))}</option></select></label><label class="field">${esc(t("credits.sessions"))}<input class="input" name="sessions" type="number" min="1" value="8" required></label><label class="field">${esc(t("credits.warnAt"))}<input class="input" name="low_balance_at" type="number" min="0" value="2" required></label><label class="field">${esc(t("credits.amount"))}<input class="input" name="amount_cents" type="number" min="0"></label><button class="button" type="submit">${esc(t("credits.record"))}</button><p class="error" id="pack-error" role="alert"></p></form>` : ""}</div>`);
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
  app.innerHTML = shell(t("nav.messages"), `<div class="panel">${data.messages.map((row) => `<article class="slot"><p><strong>${esc(formatDay(String(row.created_at).slice(0, 10)))}</strong></p><p>${esc(row.body)}</p></article>`).join("") || empty("messages.none")}<form id="message-form"><label class="field">${esc(t("messages.label"))}<textarea class="textarea" name="body" required></textarea></label><button class="button" type="submit">${esc(t("messages.send"))}</button></form></div>`);
  app.querySelector("#message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/messages", {method:"POST", body: JSON.stringify({body: new FormData(event.target).get("body")})});
    render();
  });
}

async function rosterView() {
  const data = await api("/api/roster");
  const manage = state.session.user.role !== "staff";
  app.innerHTML = shell(t("nav.roster"), `<div class="panel"><table class="table"><thead><tr><th>${esc(t("roster.date"))}</th><th>${esc(t("roster.time"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${data.shifts.map((shift) => `<tr><td>${esc(formatDay(shift.shift_date))}</td><td>${esc(shift.start_time)}–${esc(shift.end_time)}</td><td>${pill(shift.status)}</td><td>${shift.status==="draft" && manage ? `<button class="button" type="button" data-publish="${shift.id}">${esc(t("roster.publish"))}</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <form id="clock-form" class="row-actions"><button class="button" name="action" value="in" type="submit">${esc(t("roster.clockIn"))}</button><button class="button ghost" name="action" value="out" type="submit">${esc(t("roster.clockOut"))}</button><span id="clock-result"></span></form></div>`);
  app.querySelector("#clock-form").addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    event.preventDefault();
    try { const result = await api("/api/clock", {method:"POST", body: JSON.stringify({action: button.value})}); document.querySelector("#clock-result").textContent = result.status; }
    catch (err) { document.querySelector("#clock-result").textContent = err.message; }
  });
  app.querySelectorAll("[data-publish]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/roster/${button.dataset.publish}/publish`, {method:"POST", body:"{}"}); render(); }));
}

async function attendanceView() {
  const enrolments = await api("/api/enrolments");
  app.innerHTML = shell(t("nav.attendance"), `<form id="roll-form" class="panel"><label class="field">${esc(t("attendance.enrolment"))}<select class="input" name="enrolment_id">${enrolments.enrolments.filter((row) => row.status==="confirmed").map((row) => `<option value="${row.id}">${esc(row.first_name)} · ${esc(row.title)}</option>`).join("")}</select></label><label class="field">${esc(t("attendance.date"))}<input class="input" name="occurrence_date" type="date" required></label><label class="field">${esc(t("common.status"))}<select class="input" name="status"><option value="present">${esc(t("status.present"))}</option><option value="late">${esc(t("status.late"))}</option><option value="absent">${esc(t("status.absent"))}</option><option value="excused">${esc(t("status.excused"))}</option></select></label><button class="button" type="submit">${esc(t("attendance.save"))}</button><p id="roll-result"></p></form>`);
  app.querySelector("#roll-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    const result = await api("/api/attendance", {method:"POST", body: JSON.stringify({enrolment_id: Number(data.enrolment_id), occurrence_date: data.occurrence_date, status: data.status})});
    const credit = result.credits ? ` ${t("credits.leftShort", {count: result.credits.sessions_remaining, session: new Intl.PluralRules(i18n.locale()).select(result.credits.sessions_remaining) === "one" ? label("session") : label("session_plural")})}` : "";
    document.querySelector("#roll-result").textContent = `${t("attendance.saved", {count: result.counts.present})}${credit}`;
  });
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
  document.body.appendChild(dialog);
  const close = () => { dialog.close(); dialog.remove(); };
  dialog.querySelector("[data-dialog-cancel]").addEventListener("click", close);
  dialog.querySelector("form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try { await onSubmit(new FormData(event.target)); close(); render(); }
    catch (err) { dialog.querySelector("[data-dialog-error]").textContent = err.message; }
  });
  dialog.showModal();
}

function paymentDialog(invoice) {
  const today = new Date().toISOString().slice(0, 10);
  const methods = ["bank", "cash", "card", "link", "other"].map((m) => `<option value="${m}">${esc(t(`status.${m}`))}</option>`).join("");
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
  const [data, clients, taxCfg, payments] = await Promise.all([api("/api/invoices"), api("/api/clients"), api("/api/tax-settings"), api("/api/payments")]);
  const summary = data.summary || {};
  const taxOn = taxCfg.tax_registered && taxCfg.tax_rate_bp > 0;
  const clientName = (row) => `${row.client_first_name || ""} ${row.client_last_name || ""}`.trim();
  const rows = data.invoices.map((invoice) => {
    const status = invoice.payment_status;
    const actions = [
      `<a class="button ghost" href="/invoices/${invoice.id}/print" target="_blank" rel="noopener">${esc(t("invoice.view"))}</a>`,
      status === "draft" ? `<button class="button" type="button" data-approve-invoice="${invoice.id}">${esc(t("finance.approve"))}</button>` : "",
      invoice.status === "approved" && status !== "void" ? `<button class="button" type="button" data-send-invoice="${invoice.id}">${esc(t("finance.send"))}</button>` : "",
      ["unpaid", "partial", "overdue"].includes(status) ? `<button class="button secondary" type="button" data-pay="${invoice.id}">${esc(t("payments.record"))}</button>` : "",
      data.payments_enabled && status !== "void" ? `<button class="button ghost" type="button" data-pay-link="${invoice.id}">${esc(t("finance.attach"))}</button>` : "",
      status !== "void" && !invoice.paid_cents ? `<button class="button ghost danger" type="button" data-void="${invoice.id}">${esc(t("invoice.void"))}</button>` : "",
    ].join("");
    return `<tr><td><strong>${esc(invoice.number || t("invoice.noNumber"))}</strong><br><span class="micro">${esc(invoice.description)}</span></td><td>${esc(clientName(invoice))}</td><td>${cash(invoice.amount_cents)}</td><td>${cash(invoice.balance_cents)}</td><td>${pill(status)}</td><td>${esc(invoice.due_date ? formatDay(invoice.due_date) : "—")}</td><td class="row-actions">${actions}</td></tr>`;
  }).join("");
  const options = clients.clients.map((c) => `<option value="${c.id}">${esc(`${c.first_name} ${c.last_name}`.trim())} · ${esc(c.email)}</option>`).join("");
  const paymentRows = payments.payments.slice(0, 20).map((p) => `<tr><td>${esc(formatDay(p.received_on))}</td><td>${esc(`${p.first_name || ""} ${p.last_name || ""}`.trim())}</td><td>${pill(p.kind)} ${esc(t(`status.${p.method}`))}</td><td>${cash(p.kind === "refund" ? -p.amount_cents : p.amount_cents)}</td><td>${esc(p.invoice_number || "")}</td><td class="row-actions"><a class="button ghost" href="/receipts/${p.id}/print" target="_blank" rel="noopener">${esc(t("invoice.receipt"))}</a>${p.voided_at ? pill("void") : `<button class="button ghost danger" type="button" data-void-payment="${p.id}">${esc(t("invoice.void"))}</button>`}</td></tr>`).join("");
  app.innerHTML = shell(t("nav.invoices"), `<div class="metric-row"><article class="metric money"><span>${esc(t("home.outstanding"))}</span><strong>${esc(money(summary.outstanding_cents))}</strong></article><article class="metric money ${summary.overdue_cents ? "alert" : ""}"><span>${esc(t("home.overdue"))}</span><strong>${esc(money(summary.overdue_cents))}</strong></article><article class="metric money"><span>${esc(t("home.receivedMonth"))}</span><strong>${esc(money(summary.received_month_cents))}</strong></article></div>
    <div class="panel"><p>${esc(taxOn ? t("finance.taxOn", {tax: taxCfg.tax_label, number: taxCfg.business_number ? `${taxCfg.business_number_label || ""} ${taxCfg.business_number}`.trim() : "—"}) : t("finance.taxOff"))} ${esc(state.config.xero_enabled ? t("finance.on") : t("finance.off"))}</p>
    <table class="table"><thead><tr><th>${esc(t("invoice.number"))}</th><th>${esc(label("family"))}</th><th>${esc(t("invoice.total"))}</th><th>${esc(t("invoice.balance"))}</th><th>${esc(t("common.status"))}</th><th>${esc(t("invoice.due"))}</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="7">${empty("finance.none")}</td></tr>`}</tbody></table></div>
    <form id="invoice-form" class="panel"><h2>${esc(t("finance.newInvoice"))}</h2>
      <label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${options}</select></label>
      <div class="line-grid" id="lines">${lineRow(0, taxOn, taxCfg.tax_label)}</div>
      <div class="row-actions"><button class="button ghost" type="button" id="add-line">${esc(t("invoice.addLine"))}</button></div>
      <label class="field">${esc(t("invoice.notes"))}<textarea class="textarea" name="notes" maxlength="1000"></textarea></label>
      <p class="preview-total" id="invoice-preview" aria-live="polite"></p>
      <p class="error" id="invoice-error" role="alert"></p><button class="button" type="submit">${esc(t("finance.draft"))}</button></form>
    <div class="panel"><h2>${esc(t("payments.recent"))}</h2><table class="table"><tbody>${paymentRows || `<tr><td>${empty("payments.none")}</td></tr>`}</tbody></table></div>`);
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
  lines.addEventListener("click", (event) => { if (event.target.matches("[data-remove-line]") && lines.children.length > 1) { event.target.closest(".line-row").remove(); preview(); } });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const body = {family_id: Number(form.family_id.value), notes: form.notes.value, lines: [...lines.querySelectorAll(".line-row")].map((row) => ({
      description: row.querySelector("[name=desc]").value, quantity: Number(row.querySelector("[name=qty]").value) || 1,
      unit_cents: toCents(row.querySelector("[name=unit]").value), taxable: row.querySelector("[name=taxable]") ? row.querySelector("[name=taxable]").checked : true}))};
    try { await api("/api/invoices", {method: "POST", body: JSON.stringify(body)}); render(); }
    catch (err) { form.querySelector("#invoice-error").textContent = err.message; }
  });
  const byId = Object.fromEntries(data.invoices.map((row) => [String(row.id), row]));
  const act = (selector, handler) => app.querySelectorAll(selector).forEach((button) => button.addEventListener("click", async () => {
    try { await handler(button); } catch (err) { window.alert(err.message); }
  }));
  act("[data-approve-invoice]", async (b) => { await api(`/api/invoices/${b.dataset.approveInvoice}/approve`, {method: "POST", body: "{}"}); render(); });
  act("[data-send-invoice]", async (b) => { const r = await api(`/api/invoices/${b.dataset.sendInvoice}/send`, {method: "POST", body: "{}"}); if (r.delivery) window.alert(r.delivery); render(); });
  act("[data-void]", async (b) => { if (!window.confirm(t("invoice.voidConfirm"))) return; await api(`/api/invoices/${b.dataset.void}/void`, {method: "POST", body: "{}"}); render(); });
  act("[data-void-payment]", async (b) => { if (!window.confirm(t("payments.voidConfirm"))) return; await api(`/api/payments/${b.dataset.voidPayment}/void`, {method: "POST", body: "{}"}); render(); });
  act("[data-pay]", async (b) => paymentDialog(byId[b.dataset.pay]));
  act("[data-pay-link]", async (b) => {
    const note = window.prompt(t("finance.prompt"));
    if (note === null) return;
    await api(`/api/invoices/${b.dataset.payLink}/payment-link`, {method: "POST", body: JSON.stringify({note})}); render();
  });
}

async function clientInvoicesView() {
  const data = await api("/api/invoices");
  const owing = data.invoices.filter((row) => ["unpaid", "partial", "overdue"].includes(row.payment_status)).reduce((sum, row) => sum + row.balance_cents, 0);
  const cards = data.invoices.map((invoice) => `<article class="slot"><div><strong>${esc(invoice.number || "")}</strong> ${pill(invoice.payment_status)}<p>${esc(invoice.description)}</p><p>${esc(t("invoice.total"))} ${cash(invoice.amount_cents)} · ${esc(t("invoice.balance"))} ${cash(invoice.balance_cents)}${invoice.due_date ? ` · ${esc(t("invoice.due"))} ${esc(formatDay(invoice.due_date))}` : ""}</p>${invoice.payment_note ? `<p class="micro">${esc(invoice.payment_note)}</p>` : ""}</div><div class="row-actions"><a class="button secondary" href="/invoices/${invoice.id}/print" target="_blank" rel="noopener">${esc(t("invoice.view"))}</a>${invoice.payment_url && invoice.balance_cents ? `<a class="button" href="${esc(invoice.payment_url)}" rel="noopener">${esc(t("booking.pay"))}</a>` : ""}</div></article>`).join("");
  app.innerHTML = shell(t("nav.invoices"), `<div class="metric-row"><article class="metric money ${owing ? "alert" : ""}"><span>${esc(t("home.owing"))}</span><strong>${esc(money(owing))}</strong></article></div><div class="panel"><div class="slot-list">${cards || empty("finance.none")}</div></div>`);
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
  const [cfg, messages, xero] = await Promise.all([api("/api/tax-settings"), api("/api/messaging"), api("/api/xero/status")]);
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
  <section class="panel" id="xero-panel"><h2>Xero</h2><p>${esc(xero.enabled ? (xero.connected ? t("xero.connected", {org: xero.tenant_name}) : (xero.credentials ? t("xero.ready") : t("xero.needsKeys"))) : t("xero.off"))}</p>
    ${xero.enabled ? `<p class="micro">${esc(t("xero.pending", {count: xero.pending}))} ${esc(t("xero.drafts"))}</p>` : `<p class="micro">${esc(t("xero.howTo"))}</p>`}
    <div class="row-actions">${xero.enabled && xero.credentials && !xero.connected && isOwner() ? `<button class="button" type="button" id="xero-connect">${esc(t("xero.connect"))}</button>` : ""}${xero.connected ? `<button class="button" type="button" id="xero-sync">${esc(t("xero.sync"))}</button><button class="button ghost" type="button" id="xero-disconnect">${esc(t("xero.disconnect"))}</button>` : ""}</div><p id="xero-result" role="status"></p></section>
  ${isOwner() ? `<section class="panel" id="export-panel"><h2>${esc(t("export.title"))}</h2><p>${esc(t("export.body"))}</p><div class="row-actions"><a class="button" href="/api/export/csv" download>${esc(t("export.csv"))}</a><a class="button secondary" href="/api/export/database" download>${esc(t("export.database"))}</a></div><p class="micro">${esc(t("export.note"))}</p></section>` : ""}
  ${calendarPanel()}`;
  section.insertAdjacentHTML("beforeend", html);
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
    app.querySelector("#locale-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(event.target);
      await chooseLocale(String(data.get("locale") || "en"), String(data.get("time_zone") || ""));
      document.querySelector("#locale-result").textContent = t("settings.saved");
    });
    return;
  }
  const [policy, health] = await Promise.all([api("/api/booking-policy"), api("/api/health")]);
  const locales = (state.config.locales || []).map((item) => `<option value="${esc(item.id)}" ${item.id===state.config.locale ? "selected" : ""}>${esc(item.name)}</option>`).join("");
  const zones = (state.config.time_zones || []).map((zone) => `<option value="${esc(zone)}" ${zone===(state.session.user.time_zone || state.config.time_zone) ? "selected" : ""}>${esc(zone)}</option>`).join("");
  app.innerHTML = shell(t("nav.settings"), `<form id="locale-form" class="panel"><h2>${esc(t("settings.locale"))}</h2><label class="field">${esc(t("settings.myLanguage"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.myZone"))}<select class="input" name="time_zone"><option value="">${esc(t("settings.zoneHint"))}</option>${zones}</select></label><p class="micro">${esc(t("settings.zoneHint"))}</p><button class="button" type="submit">${esc(t("settings.save"))}</button><p id="locale-result" role="status"></p></form>
    <form id="region-form" class="panel"><h2>${esc(t("settings.region"))}</h2><label class="field">${esc(t("settings.locale"))}<select class="input" name="locale">${locales}</select></label><label class="field">${esc(t("settings.country"))}<input class="input" name="country" maxlength="2" value="${esc(state.config.country || "")}" required></label><label class="field">${esc(t("settings.currency"))}<input class="input" name="currency" maxlength="3" value="${esc(state.config.currency || "")}" required></label><label class="field">${esc(t("settings.timeZone"))}<select class="input" name="time_zone">${zones}</select></label><label class="field">${esc(t("settings.weekStart"))}<select class="input" name="week_start"><option value="1" ${Number(state.config.week_start)===1 ? "selected" : ""}>${esc(t("settings.monday"))}</option><option value="0" ${Number(state.config.week_start)===0 ? "selected" : ""}>${esc(t("settings.sunday"))}</option></select></label><label class="field">${esc(t("settings.dateStyle"))}<select class="input" name="date_style"><option value="short" ${state.config.date_style==="short" ? "selected" : ""}>${esc(t("settings.styleShort"))}</option><option value="medium" ${state.config.date_style!=="short" && state.config.date_style!=="long" ? "selected" : ""}>${esc(t("settings.styleMedium"))}</option><option value="long" ${state.config.date_style==="long" ? "selected" : ""}>${esc(t("settings.styleLong"))}</option></select></label><label class="field">${esc(t("settings.taxLabel"))}<input class="input" name="tax_label" value="${esc(state.config.tax_label || "")}" required></label><button class="button" type="submit">${esc(t("settings.regionSave"))}</button><p id="region-result" role="status"></p><p class="error" id="region-error" role="alert"></p></form>
    <form id="policy-form" class="panel"><p>${esc(health.mailer_configured ? t("settings.mailOn") : t("settings.mailOff"))} ${esc(health.payments_enabled ? t("settings.payOn") : t("settings.payOff"))} ${esc(t("settings.cardNote"))}</p>
    <label class="field"><span>${esc(t("settings.public"))}</span><input type="checkbox" name="public_enabled" ${policy.public_enabled ? "checked" : ""}></label>
    <label class="field">${esc(t("settings.window"))}<input class="input" name="cancel_window_hours" type="number" min="0" max="1440" value="${esc(policy.cancel_window_hours)}" required></label>
    <label class="field">${esc(t("settings.reminder"))}<input class="input" name="reminder_hours" type="number" min="0" max="720" value="${esc(policy.reminder_hours)}" required></label>
    <label class="field">${esc(t("settings.cancelPolicy"))}<textarea class="textarea" name="cancellation_policy" required>${esc(policy.cancellation_policy)}</textarea></label>
    <label class="field">${esc(t("settings.noShowPolicy"))}<textarea class="textarea" name="noshow_policy" required>${esc(policy.noshow_policy)}</textarea></label>
    <label class="field">${esc(t("settings.deposit"))}<input class="input" name="deposit_cents" type="number" min="0" value="${esc(policy.deposit_cents)}" required></label>
    <button class="button" type="submit">${esc(t("settings.save"))}</button><p id="policy-result" role="status"></p><p class="error" id="policy-error" role="alert"></p></form>`);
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
  state.view = "home";
  render();
}
document.querySelector("#sign-out").addEventListener("click", signOut);
document.querySelector("#theme-toggle").addEventListener("click", () => setTheme(isLight() ? "dark" : "light"));
document.querySelector("#open-palette").addEventListener("click", () => palette.open());
document.querySelector("#locale-select").addEventListener("change", (event) => {
  chooseLocale(event.target.value, state.session?.user?.time_zone || "");
});


const config = await api("/api/public-config");
state.config = config;
await i18n.load(config.locale || "en");
applyBrand();
fillLocales();
if (config.demo) state.demo = await api("/api/demo");
if (config.needs_setup) state.view = "setup";
render();
