const state = {config: null, session: null, view: "home"};
const app = document.querySelector("#app");
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
const label = (key) => state.config?.labels?.[key] || key;
const money = (cents) => new Intl.NumberFormat(undefined, {style:"currency", currency: state.config?.currency || "AUD"}).format((Number(cents) || 0) / 100);
const cash = (cents) => `<span class="money">${esc(money(cents))}</span>`;
const pill = (value) => `<span class="pill" data-status="${esc(String(value ?? "").toLowerCase())}">${esc(value)}</span>`;
const empty = (text) => `<p class="empty">${esc(text)}</p>`;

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
  const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.title = config.business_name;
  const header = colours.navy || "#102033";
  const primary = colours.blue || "#0f5f78";
  const accent = colours.gold || "#b8882d";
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
}

function loginView(error = "") {
  const demo = state.demo;
  const demoCard = demo ? `<section class="panel demo-card" aria-label="Fictional demo accounts"><h2>Try the demo</h2><p>One click opens a fictional account. Nothing here is a real customer.</p><div class="row-actions"><button class="button" type="button" data-demo-role="owner">Open as owner</button><button class="button secondary" type="button" data-demo-role="staff">Open as staff</button><button class="button secondary" type="button" data-demo-role="family">Open as client</button></div><p>Shared password <strong>${esc(demo.password)}</strong></p><ul>${demo.accounts.map((account) => `<li>${esc(account.name)} · ${esc(account.role === "family" ? label("family") : account.role)} · ${esc(account.email)}</li>`).join("")}</ul></section>` : "";
  app.innerHTML = `<section class="portal-head"><div><p class="eyebrow">${esc(label("family"))} · ${esc(label("staff"))} · ${esc(label("owner"))}</p><h1>Sign in</h1><p class="section-intro">${esc(state.config.tagline || "")}</p></div></section>
    <div class="login-layout">${demoCard}
    <form id="login-form" class="panel">
      <label class="field">Email<input class="input" name="email" type="email" autocomplete="username" required></label>
      <label class="field">Password<input class="input" name="password" type="password" autocomplete="current-password" required></label>
      <label class="field">Authenticator code<input class="input" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" aria-describedby="code-hint"></label>
      <p id="code-hint" class="micro">Leave this blank unless the account uses an authenticator.</p>
      <p class="error" id="login-error" role="alert">${esc(error)}</p>
      <div class="row-actions"><button class="button" type="submit">Sign in</button>${state.config.needs_setup ? `<button class="button secondary" type="button" id="show-setup">First-run setup</button>` : ""}</div>
    </form></div>
    <form id="enquiry-form" class="panel"><h2>Ask about a time</h2><p>Tell the team what you need. This does not book or charge anything.</p><label class="field">Your name<input class="input" name="name" required></label><label class="field">Email<input class="input" name="email" type="email" required></label><label class="field">Phone<input class="input" name="phone" type="tel"></label><label class="field">Message<textarea class="textarea" name="message" required></textarea></label><p class="error" id="enquiry-error" role="alert"></p><button class="button" type="submit">Send enquiry</button></form>
    <section id="public-booking" class="panel" aria-label="Book an open time"><h2>Book an open time</h2><p id="public-booking-copy">Loading open times.</p></section>`;
  document.querySelector("#sign-out").hidden = true;
  document.body.dataset.role = "public";
  document.querySelector("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    if (!data.code) delete data.code;
    try {
      state.session = await api("/api/login", {method:"POST", body: JSON.stringify(data)});
      state.view = state.session.mfa_setup_required ? "mfa" : "home";
      render();
    } catch (err) {
      loginView(err.message);
    }
  });
  document.querySelectorAll("[data-demo-role]").forEach((button) => button.addEventListener("click", async () => {
    try {
      state.session = await api("/api/demo/enter", {method:"POST", body: JSON.stringify({role: button.dataset.demoRole})});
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
      document.querySelector("#enquiry-error").textContent = "Enquiry received. The team will reply from the portal.";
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
    const deposit = policy.payments_enabled && policy.deposit_cents ? ` A deposit of ${money(policy.deposit_cents)} may be requested. No card numbers are collected here.` : "";
    if (!policy.public_enabled) {
      box.innerHTML = `<h2>Book an open time</h2><p>Public booking is turned off. Send an enquiry and the team will reply.</p>`;
      return;
    }
    const options = data.times.map((slot) => `<option value="${slot.class_id}|${esc(slot.occurrence_date)}">${esc(slot.occurrence_date)} ${esc(slot.start_time)} · ${esc(slot.title)} · ${esc(slot.remaining)} open</option>`).join("");
    box.innerHTML = `<h2>Book an open time</h2><p>${esc(policy.cancellation_policy || "")}</p><p>${esc(policy.noshow_policy || "")} Cancel window: ${esc(policy.cancel_window_hours)} hours.${deposit}</p>
      ${options ? `<form id="public-book-form" class="stack"><label class="field">Open time<select class="input" name="slot" required>${options}</select></label><label class="field">Your name<input class="input" name="name" required></label><label class="field">Email<input class="input" name="email" type="email" required></label><label class="field">Phone<input class="input" name="phone" type="tel"></label><button class="button" type="submit">Book this time</button><p id="booking-result" role="status"></p><p class="error" id="booking-error" role="alert"></p></form>` : empty("No open times in the next few weeks.")}`;
    box.querySelector("#public-book-form")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.target);
      const [classId, occurrence] = String(form.get("slot") || "").split("|");
      try {
        const result = await api("/api/public/bookings", {method:"POST", body: JSON.stringify({class_id: Number(classId), occurrence_date: occurrence, name: form.get("name"), email: form.get("email"), phone: form.get("phone") || ""})});
        document.querySelector("#booking-error").textContent = "";
        document.querySelector("#booking-result").textContent = `Booked. Save this cancellation code: ${result.cancel_token}. ${result.delivery || ""}`;
        event.target.reset();
      } catch (err) {
        document.querySelector("#booking-error").textContent = err.message;
      }
    });
  } catch (err) {
    box.innerHTML = `<h2>Book an open time</h2><p class="error">${esc(err.message)}</p>`;
  }
}

function setupView() {
  const options = Object.keys(state.config.presets || {}).map((key) => `<option value="${esc(key)}">${esc(key)}</option>`).join("");
  app.innerHTML = `<section class="portal-head"><div><p class="eyebrow">First run</p><h1>Set up this portal</h1><p class="section-intro">Pick the kind of business. The words on the screens follow that choice, and you can change them later in config.</p></div></section>
    <form id="setup-form" class="panel" style="max-width:560px"><label class="field">Business type<select class="input" name="business_type">${options}</select></label><label class="field">Business name<input class="input" name="business_name" required></label><label class="field">Your name<input class="input" name="owner_name" required></label><label class="field">Email<input class="input" name="owner_email" type="email" required></label><label class="field">Password<input class="input" name="owner_password" type="password" minlength="12" required></label><p class="micro">Use at least 12 characters. Owner accounts then turn on an authenticator.</p><p class="error" id="setup-error" role="alert"></p><button class="button" type="submit">Create owner account</button></form>`;
  document.querySelector("#setup-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/api/setup", {method:"POST", body: JSON.stringify(Object.fromEntries(new FormData(event.target)))});
      state.config = await api("/api/public-config");
      applyBrand();
      state.view = "home";
      loginView("Account created. Sign in, then turn on the authenticator.");
    } catch (err) {
      document.querySelector("#setup-error").textContent = err.message;
    }
  });
}

function shell(title, inner) {
  const role = state.session.user.role;
  document.body.dataset.role = role;
  const items = [["home", "Home"], ["people", label("participant_plural")], ["schedule", "Schedule"], ["enrolments", "Bookings"]];
  if (role !== "staff") items.push(["credits", "Credits"]);
  items.push(["intake", "Intake"], ["messages", "Messages"]);
  if (role !== "family") items.push(["roster", "Roster"], ["attendance", "Attendance"], ["notes", "Notes"], ["log", "Session log"], ["enquiries", "Enquiries"]);
  if (role === "owner" || role === "manager") items.push(["notices", "Notices"], ["finance", "Invoices"], ["settings", "Settings"], ["audit", "Audit"]);
  if (state.session.mfa_setup_required) items.splice(0, items.length, ["mfa", "Two-factor"]);
  return `<div class="workspace"><nav class="menu" aria-label="Portal">${items.map(([id, name]) => `<button type="button" data-view="${id}" aria-current="${state.view===id ? "page" : "false"}">${esc(name)}</button>`).join("")}</nav><section aria-labelledby="view-title"><div class="portal-head"><div><p class="eyebrow">${esc(label(role === "family" ? "family" : role))}</p><h1 id="view-title">${esc(title)}</h1></div></div>${inner}</section></div>`;
}

async function render() {
  document.querySelector("#sign-out").hidden = !state.session;
  if (!state.session) {
    if (state.config.needs_setup && state.view === "setup") return setupView();
    return loginView();
  }
  if (state.session.mfa_setup_required || state.view === "mfa") return mfaView();
  const views = {home: homeView, people: peopleView, schedule: scheduleView, enrolments: enrolmentView, credits: creditsView, intake: intakeView, messages: messageView, roster: rosterView, attendance: attendanceView, notes: notesView, log: logView, notices: noticeView, finance: financeView, settings: settingsView, audit: auditView, enquiries: enquiryInbox};
  await (views[state.view] || homeView)();
  app.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => { state.view = button.dataset.view; render(); }));
}

async function homeView() {
  const me = state.session.user;
  const data = await api("/api/dashboard");
  let alerts = "";
  if (me.role === "family") {
    try {
      const [packs, intake] = await Promise.all([api("/api/credit-packs"), api("/api/intake")]);
      const low = packs.packs.filter((pack) => pack.low && pack.status !== "void");
      if (low.length) alerts += `<p class="warn">${low.map((pack) => `${esc(pack.sessions_remaining)} ${esc(label("session_plural"))} left on ${esc(pack.name)}`).join(". ")}.</p>`;
      if (intake.required && !intake.submitted) alerts += `<p class="warn">Complete the intake form before your first booking.</p>`;
    } catch (_) { /* home still renders when a side panel is unavailable */ }
  }
  app.innerHTML = shell(`Hello, ${me.first_name}`, `${alerts}<div class="metric-row">${data.metrics.map((item) => `<article class="metric"><span>${esc(item.label)}</span><strong>${esc(item.value)}</strong></article>`).join("")}</div><div class="grid"><article class="card"><h3>Bookings</h3><p>Open times can be booked from the public page. A term request stays pending until staff confirm it.</p></article><article class="card"><h3>Credits</h3><p>Packs and memberships are recorded here. Attendance spends one credit, and a low balance shows in this portal.</p></article><article class="card"><h3>Invoices</h3><p>Draft, approve, then send. Payment links stay off until you enable them.</p></article></div>`);
}

function mfaView() {
  app.innerHTML = shell("Turn on two-factor", `<form id="mfa-form" class="panel"><p>Owner and manager accounts cannot continue until an authenticator is confirmed.</p><p id="mfa-secret"></p><label class="field">Six-digit code<input class="input" name="code" inputmode="numeric" required></label><p class="error" id="mfa-error"></p><button class="button" type="submit">Confirm</button></form>`);
  api("/api/mfa/setup", {method:"POST", body:"{}"}).then((data) => { document.querySelector("#mfa-secret").textContent = `Secret: ${data.secret}`; }).catch((err) => { document.querySelector("#mfa-error").textContent = err.message; });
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
  app.innerHTML = shell(label("participant_plural"), `<div class="panel"><table class="table"><caption>${esc(label("participant_plural"))}</caption><thead><tr><th>Name</th><th>${esc(label("level"))}</th></tr></thead><tbody>${data.participants.map((person) => `<tr><td>${esc(person.first_name)} ${esc(person.last_name)}</td><td>${esc(person.level)}</td></tr>`).join("") || `<tr><td colspan="2">${empty("None yet.")}</td></tr>`}</tbody></table></div>`);
}

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

async function scheduleView() {
  const data = await api("/api/classes");
  const groups = WEEKDAYS.map((name, index) => {
    const rows = data.classes.filter((lesson) => lesson.weekday === index);
    return `<section class="panel"><h2>${name}</h2>${rows.map((lesson) => `<p><strong>${esc(lesson.title)}</strong> · ${esc(lesson.start_time)} · ${esc(lesson.duration_minutes)} min · ${cash(lesson.price_cents)}</p>`).join("") || empty("Nothing scheduled.")}</section>`;
  }).join("");
  app.innerHTML = shell("Schedule", `<div class="schedule-list">${groups}</div>`);
}

async function enrolmentView() {
  const family = state.session.user.role === "family";
  const [people, classes, enrolments, waiting, dated, openTimes] = await Promise.all([api("/api/participants"), api("/api/classes"), api("/api/enrolments"), api("/api/waitlist"), api("/api/bookings"), api("/api/open-times")]);
  const visitRows = dated.bookings.map((row) => `<article class="slot"><div><strong>${esc(row.first_name || row.guest_name)} ${esc(row.last_name || "")}</strong><p>${esc(row.title)} · ${esc(row.occurrence_date)} ${esc(row.start_time)}</p>${pill(row.status)}</div><div class="row-actions">${row.status==="booked" ? `<button class="button secondary" type="button" data-cancel-booking="${row.id}">Cancel</button>` : ""}${!family && (row.status==="booked" || row.status==="no_show") ? `<button class="button" type="button" data-attend="${row.id}">Attended</button>` : ""}${!family && (row.status==="booked" || row.status==="attended") ? `<button class="button danger" type="button" data-noshow="${row.id}">No-show</button>` : ""}${row.payment_url ? `<a class="button ghost" href="${esc(row.payment_url)}">Pay</a>` : ""}</div></article>`).join("");
  const slots = openTimes.times.map((slot) => `<option value="${slot.class_id}|${esc(slot.occurrence_date)}">${esc(slot.occurrence_date)} ${esc(slot.start_time)} · ${esc(slot.title)} · ${esc(slot.remaining)} open</option>`).join("");
  app.innerHTML = shell("Bookings", `<div class="panel"><h2>Open times</h2><p>${esc(openTimes.policy.cancellation_policy || "")} Cancel window: ${esc(openTimes.policy.cancel_window_hours)} hours.</p>
    <h2>Dated bookings</h2><div class="slot-list">${visitRows || empty("No dated bookings yet.")}</div>
    ${family && slots ? `<form id="visit-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">Open time<select class="input" name="slot">${slots}</select></label><button class="button" type="submit">Book this time</button><p class="error" id="visit-error" role="alert"></p></form>` : ""}
    <h2>Term places</h2><table class="table"><caption>Bookings</caption><thead><tr><th>${esc(label("participant"))}</th><th>${esc(label("session"))}</th><th>Status</th><th></th></tr></thead><tbody>${enrolments.enrolments.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="requested" && !family ? `<button class="button" type="button" data-confirm="${row.id}">Confirm</button>` : ""}${family ? `<button class="button ghost" type="button" data-rebook="${row.id}">Rebook</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <h2>Waitlist</h2><table class="table"><tbody>${waiting.waitlist.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${pill(row.status)}</td><td>${row.status==="waiting" && !family ? `<button class="button" type="button" data-book="${row.id}">Book</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="4">${empty("No one is waiting.")}</td></tr>`}</tbody></table>
    ${family ? `<form id="enrol-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id">${classes.classes.map((lesson) => `<option value="${lesson.id}">${esc(lesson.title)}</option>`).join("")}</select></label><button class="button" type="submit">Request a place</button><p class="error" id="enrol-error" role="alert"></p></form>` : ""}</div>`);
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
}

async function creditsView() {
  const data = await api("/api/credit-packs");
  const manage = state.session.user.role === "owner" || state.session.user.role === "manager";
  app.innerHTML = shell("Credits", `<div class="panel"><table class="table"><caption>Packs and memberships</caption><thead><tr><th>Name</th><th>Kind</th><th>Left</th><th>Status</th></tr></thead><tbody>${data.packs.map((pack) => `<tr><td>${esc(pack.name)}</td><td>${esc(pack.kind)}</td><td class="money">${esc(pack.sessions_remaining)} / ${esc(pack.sessions_total)} ${pack.low ? pill("low") : ""}</td><td>${pill(pack.status)}</td></tr>`).join("") || `<tr><td colspan="4">${empty("No packs yet.")}</td></tr>`}</tbody></table>
    ${manage ? `<form id="pack-form"><label class="field">Family id<input class="input" name="family_id" type="number" required></label><label class="field">Name<input class="input" name="name" required></label><label class="field">Kind<select class="input" name="kind"><option value="pack">Pack</option><option value="membership">Membership</option></select></label><label class="field">Sessions<input class="input" name="sessions" type="number" min="1" value="8" required></label><label class="field">Warn at<input class="input" name="low_balance_at" type="number" min="0" value="2" required></label><label class="field">Invoice amount in cents, optional<input class="input" name="amount_cents" type="number" min="0"></label><button class="button" type="submit">Record pack</button><p class="error" id="pack-error" role="alert"></p></form>` : ""}</div>`);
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
      app.innerHTML = shell("Intake", `<div class="panel"><p>No intake form is active yet.</p></div>`);
      return;
    }
    const answers = data.submission?.answers || {};
    app.innerHTML = shell(template.title, `<form id="intake-form" class="panel"><p>${data.required && !data.submitted ? "This form is required before your first booking." : "You can update these details any time."}</p>${intakeFields(template, answers)}${template.waiver_text ? `<p>${esc(template.waiver_text)}</p><label class="field"><span>I agree</span><input type="checkbox" name="waiver_accepted" ${data.submission?.waiver_accepted ? "checked" : ""} required></label>` : ""}<button class="button" type="submit">Save intake</button><p class="error" id="intake-error" role="alert"></p></form>`);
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
  app.innerHTML = shell("Intake", `<div class="panel">${submissions.submissions.map((item) => `<article class="slot"><div><h2>${esc(item.name)}</h2><p class="micro">${esc(item.submitted_at)}</p><p>${Object.entries(item.answers).map(([key, value]) => `${esc(key)}: ${esc(value)}`).join(" · ")}</p></div></article>`).join("") || empty("No intake forms yet.")}
    ${manage ? `<form id="template-form"><label class="field">Title<input class="input" name="title" value="${esc(template?.title || "Before your first visit")}" required></label><label class="field">Waiver<textarea class="textarea" name="waiver_text">${esc(template?.waiver_text || "")}</textarea></label><label class="field"><span>Required before the first booking</span><input type="checkbox" name="required_before_booking" ${template?.required_before_booking ? "checked" : ""}></label><label class="field">Add a field label<input class="input" name="new_label"></label><label class="field">Field type<select class="input" name="new_type"><option value="text">Text</option><option value="textarea">Long text</option><option value="checkbox">Checkbox</option><option value="date">Date</option></select></label><button class="button" type="submit">Save form</button><p class="micro">Saving keeps the current fields and adds the new one when the label is filled in.</p><p class="error" id="template-error" role="alert"></p></form>` : ""}</div>`);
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
  app.innerHTML = shell("Enquiries", `<div class="panel">${data.enquiries.map((item) => `<article class="slot"><div><h2>${esc(item.name)} ${pill(item.status)}</h2><p>${esc(item.email)} ${esc(item.phone || "")}</p><p>${esc(item.message)}</p></div></article>`).join("") || empty("No enquiries yet.")}</div>`);
}

async function messageView() {
  const data = await api("/api/messages");
  app.innerHTML = shell("Messages", `<div class="panel">${data.messages.map((row) => `<article class="slot"><p><strong>${esc(row.created_at)}</strong></p><p>${esc(row.body)}</p></article>`).join("") || empty("No messages yet.")}<form id="message-form"><label class="field">Message<textarea class="textarea" name="body" required></textarea></label><button class="button" type="submit">Send</button></form></div>`);
  app.querySelector("#message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/messages", {method:"POST", body: JSON.stringify({body: new FormData(event.target).get("body")})});
    render();
  });
}

async function rosterView() {
  const data = await api("/api/roster");
  const manage = state.session.user.role !== "staff";
  app.innerHTML = shell("Roster", `<div class="panel"><table class="table"><thead><tr><th>Date</th><th>Time</th><th>Status</th><th></th></tr></thead><tbody>${data.shifts.map((shift) => `<tr><td>${esc(shift.shift_date)}</td><td>${esc(shift.start_time)}–${esc(shift.end_time)}</td><td>${pill(shift.status)}</td><td>${shift.status==="draft" && manage ? `<button class="button" type="button" data-publish="${shift.id}">Publish</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <form id="clock-form" class="row-actions"><button class="button" name="action" value="in" type="submit">Clock in</button><button class="button ghost" name="action" value="out" type="submit">Clock out</button><span id="clock-result"></span></form></div>`);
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
  app.innerHTML = shell("Attendance", `<form id="roll-form" class="panel"><label class="field">Enrolment<select class="input" name="enrolment_id">${enrolments.enrolments.filter((row) => row.status==="confirmed").map((row) => `<option value="${row.id}">${esc(row.first_name)} · ${esc(row.title)}</option>`).join("")}</select></label><label class="field">Date<input class="input" name="occurrence_date" type="date" required></label><label class="field">Status<select class="input" name="status"><option>present</option><option>late</option><option>absent</option><option>excused</option></select></label><button class="button" type="submit">Save roll</button><p id="roll-result"></p></form>`);
  app.querySelector("#roll-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    const result = await api("/api/attendance", {method:"POST", body: JSON.stringify({enrolment_id: Number(data.enrolment_id), occurrence_date: data.occurrence_date, status: data.status})});
    const credit = result.credits ? ` ${result.credits.sessions_remaining} ${label("session_plural")} left${result.credits.low ? " (low)" : ""}.` : "";
    document.querySelector("#roll-result").textContent = `Saved. Present ${result.counts.present}.${credit}`;
  });
}

async function notesView() {
  const people = await api("/api/participants");
  app.innerHTML = shell("Private notes", `<form id="note-form" class="panel"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)} ${esc(person.last_name)}</option>`).join("")}</select></label><label class="field">Note<textarea class="textarea" name="note" required></textarea></label><label><input type="checkbox" name="flagged"> Flag for the roll</label><button class="button" type="submit">Save note</button><div id="note-list"></div></form>`);
  async function load(id) {
    const data = await api(`/api/participants/${id}/notes`);
    document.querySelector("#note-list").innerHTML = data.notes.map((note) => `<p>${note.flagged ? "Flagged. " : ""}${esc(note.note)}</p>`).join("") || "<p>No notes.</p>";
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
  app.innerHTML = shell(`${label("session")} log`, `<div class="panel"><table class="table"><thead><tr><th>Date</th><th>${esc(label("session"))}</th><th>Present</th><th>Late</th><th>Absent</th></tr></thead><tbody>${data.entries.map((row) => `<tr><td>${esc(row.occurrence_date)}</td><td>${esc(row.title)}</td><td>${esc(row.present)}</td><td>${esc(row.late)}</td><td>${esc(row.absent)}</td></tr>`).join("") || `<tr><td colspan="5">${empty("No log yet.")}</td></tr>`}</tbody></table></div>`);
}

async function noticeView() {
  const data = await api("/api/notices");
  app.innerHTML = shell("Notices", `<div class="panel">${data.notices.map((notice) => `<article class="slot"><div><h3>${esc(notice.title)} ${pill(notice.status)}</h3><p>${esc(notice.body)}</p>${notice.status==="held" ? `<button class="button" type="button" data-approve-notice="${notice.id}">Approve email</button>` : ""}</div></article>`).join("") || empty("No notices yet.")}
    <form id="notice-form"><label class="field">Title<input class="input" name="title" required></label><label class="field">Message<textarea class="textarea" name="body" required></textarea></label><label class="field">Audience<select class="input" name="audience"><option value="families">Families</option><option value="staff">Staff</option><option value="all">Everyone</option></select></label><label class="field">Channel<select class="input" name="channel"><option value="in_app">In app</option><option value="email">Email (held until approved)</option></select></label><button class="button" type="submit">Create notice</button></form></div>`);
  app.querySelector("#notice-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/notices", {method:"POST", body: JSON.stringify(Object.fromEntries(new FormData(event.target)))});
    render();
  });
  app.querySelectorAll("[data-approve-notice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/notices/${button.dataset.approveNotice}/approve`, {method:"POST", body:"{}"}); render(); }));
}

async function financeView() {
  const data = await api("/api/invoices");
  app.innerHTML = shell("Finance", `<div class="panel"><p>${state.config.xero_enabled ? "Accounting integration is on. Sending still waits for approval." : "Accounting integration is off. Invoices still draft, approve and issue inside this portal."}</p>
    <table class="table"><thead><tr><th>Description</th><th>Amount</th><th>Status</th><th></th></tr></thead><tbody>${data.invoices.map((invoice) => `<tr><td>${esc(invoice.description)}</td><td>${cash(invoice.amount_cents)}</td><td>${pill(invoice.status)}</td><td class="row-actions">${invoice.status==="draft" ? `<button class="button" type="button" data-approve-invoice="${invoice.id}">Approve</button>` : ""}${invoice.status==="approved" ? `<button class="button" type="button" data-send-invoice="${invoice.id}">Send</button>` : ""}${invoice.payment_url ? `<a class="button ghost" href="${esc(invoice.payment_url)}">Pay</a>` : ""}${data.payments_enabled && state.session.user.role!=="family" ? `<button class="button ghost" type="button" data-pay-link="${invoice.id}">Attach pay link</button>` : ""}</td></tr>`).join("")}</tbody></table>
    ${state.session.user.role==="family" ? "" : `<form id="invoice-form"><label class="field">Family id<input class="input" name="family_id" type="number" required></label><label class="field">Description<input class="input" name="description" required></label><label class="field">Amount in cents<input class="input" name="amount_cents" type="number" required></label><button class="button" type="submit">Draft invoice</button></form>`}</div>`);
  app.querySelector("#invoice-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    await api("/api/invoices", {method:"POST", body: JSON.stringify({family_id: Number(data.family_id), description: data.description, amount_cents: Number(data.amount_cents)})});
    render();
  });
  app.querySelectorAll("[data-approve-invoice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/invoices/${button.dataset.approveInvoice}/approve`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-send-invoice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/invoices/${button.dataset.sendInvoice}/send`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-pay-link]").forEach((button) => button.addEventListener("click", async () => {
    const note = window.prompt("Pay-by-bank note, optional. Do not enter a card number.");
    if (note === null) return;
    try { await api(`/api/invoices/${button.dataset.payLink}/payment-link`, {method:"POST", body: JSON.stringify({note})}); render(); }
    catch (err) { window.alert(err.message); }
  }));
}

async function settingsView() {
  const [policy, health] = await Promise.all([api("/api/booking-policy"), api("/api/health")]);
  app.innerHTML = shell("Booking settings", `<form id="policy-form" class="panel"><p>Mailer ${health.mailer_configured ? "is configured" : "is not configured, so messages stay queued"}. Payments are ${health.payments_enabled ? "on" : "off"}. Card numbers are never stored. SMS waits until a provider is attached.</p>
    <label class="field"><span>Public booking</span><input type="checkbox" name="public_enabled" ${policy.public_enabled ? "checked" : ""}></label>
    <label class="field">Cancel window in hours<input class="input" name="cancel_window_hours" type="number" min="0" max="1440" value="${esc(policy.cancel_window_hours)}" required></label>
    <label class="field">Reminder hours before the start<input class="input" name="reminder_hours" type="number" min="0" max="720" value="${esc(policy.reminder_hours)}" required></label>
    <label class="field">Cancellation policy<textarea class="textarea" name="cancellation_policy" required>${esc(policy.cancellation_policy)}</textarea></label>
    <label class="field">No-show policy<textarea class="textarea" name="noshow_policy" required>${esc(policy.noshow_policy)}</textarea></label>
    <label class="field">Deposit in cents, used only when payments are on<input class="input" name="deposit_cents" type="number" min="0" value="${esc(policy.deposit_cents)}" required></label>
    <button class="button" type="submit">Save booking settings</button><p id="policy-result" role="status"></p><p class="error" id="policy-error" role="alert"></p></form>`);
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
      document.querySelector("#policy-result").textContent = "Saved.";
      document.querySelector("#policy-error").textContent = "";
    } catch (err) { document.querySelector("#policy-error").textContent = err.message; }
  });
}

async function auditView() {
  const [health, audit] = await Promise.all([api("/api/health"), api("/api/audit")]);
  app.innerHTML = shell("Audit and health", `<div class="panel"><p>Database ${esc(health.database)}. Accounting ${health.xero_enabled ? "on" : "off"}. Mailer ${health.mailer_configured ? "configured" : "not configured"}. Payments ${health.payments_enabled ? "on" : "off"}.</p><table class="table"><thead><tr><th>When</th><th>Action</th><th>Record</th></tr></thead><tbody>${audit.events.map((event) => `<tr><td>${esc(event.created_at)}</td><td>${esc(event.action)}</td><td>${esc(event.entity_type)} ${esc(event.entity_id || "")}</td></tr>`).join("")}</tbody></table></div>`);
}

document.querySelector("#sign-out").addEventListener("click", async () => {
  try { await api("/api/logout", {method:"POST", body:"{}"}); } catch (_) {}
  state.session = null;
  state.view = "home";
  render();
});

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (state.config) applyBrand(); });

const config = await api("/api/public-config");
state.config = config;
applyBrand();
if (config.demo) state.demo = await api("/api/demo");
if (config.needs_setup) state.view = "setup";
render();
