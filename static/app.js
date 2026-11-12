const state = {config: null, session: null, view: "home"};
const app = document.querySelector("#app");
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
const label = (key) => state.config?.labels?.[key] || key;
const money = (cents) => new Intl.NumberFormat(undefined, {style:"currency", currency: state.config?.currency || "AUD"}).format((Number(cents) || 0) / 100);

async function api(path, options = {}) {
  const headers = {"Accept": "application/json", ...(options.body ? {"Content-Type": "application/json"} : {}), ...(state.session?.csrf_token ? {"X-CSRF-Token": state.session.csrf_token} : {})};
  const response = await fetch(path, {...options, headers, credentials: "same-origin"});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Request failed");
  return body;
}

function applyBrand() {
  const config = state.config;
  document.title = config.business_name;
  document.documentElement.style.setProperty("--navy", config.colours.navy || "#142033");
  document.documentElement.style.setProperty("--blue", config.colours.blue || "#1f6f8b");
  document.documentElement.style.setProperty("--gold", config.colours.gold || "#e0b15a");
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
    <form id="enquiry-form" class="panel"><h2>Ask about a time</h2><p>Tell the team what you need. This does not book or charge anything.</p><label class="field">Your name<input class="input" name="name" required></label><label class="field">Email<input class="input" name="email" type="email" required></label><label class="field">Phone<input class="input" name="phone" type="tel"></label><label class="field">Message<textarea class="textarea" name="message" required></textarea></label><p class="error" id="enquiry-error" role="alert"></p><button class="button" type="submit">Send enquiry</button></form>`;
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
  const items = [["home", "Home"], ["people", label("participant_plural")], ["schedule", "Schedule"], ["enrolments", "Bookings"], ["messages", "Messages"]];
  if (role !== "family") items.push(["roster", "Roster"], ["attendance", "Attendance"], ["notes", "Notes"], ["log", "Session log"], ["enquiries", "Enquiries"]);
  if (role === "owner" || role === "manager") items.push(["notices", "Notices"], ["finance", "Invoices"], ["audit", "Audit"]);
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
  const views = {home: homeView, people: peopleView, schedule: scheduleView, enrolments: enrolmentView, messages: messageView, roster: rosterView, attendance: attendanceView, notes: notesView, log: logView, notices: noticeView, finance: financeView, audit: auditView, enquiries: enquiryInbox};
  await (views[state.view] || homeView)();
  app.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => { state.view = button.dataset.view; render(); }));
}

async function homeView() {
  const me = state.session.user;
  const data = await api("/api/dashboard");
  app.innerHTML = shell(`Hello, ${me.first_name}`, `<div class="metric-row">${data.metrics.map((item) => `<article class="metric"><span>${esc(item.label)}</span><strong>${esc(item.value)}</strong></article>`).join("")}</div><div class="grid"><article class="card"><h3>Bookings</h3><p>A request stays pending until staff confirm it. A full time goes on the waitlist.</p></article><article class="card"><h3>Notes</h3><p>Private notes stay with staff and management. Client accounts do not receive them.</p></article><article class="card"><h3>Invoices</h3><p>Draft, approve, then send. Accounting stays off until you enable it.</p></article></div>`);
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
  app.innerHTML = shell(label("participant_plural"), `<div class="panel"><table class="table"><caption>${esc(label("participant_plural"))}</caption><thead><tr><th>Name</th><th>${esc(label("level"))}</th></tr></thead><tbody>${data.participants.map((person) => `<tr><td>${esc(person.first_name)} ${esc(person.last_name)}</td><td>${esc(person.level)}</td></tr>`).join("") || `<tr><td colspan="2">None yet.</td></tr>`}</tbody></table></div>`);
}

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

async function scheduleView() {
  const data = await api("/api/classes");
  const groups = WEEKDAYS.map((name, index) => {
    const rows = data.classes.filter((lesson) => lesson.weekday === index);
    return `<section class="panel"><h2>${name}</h2>${rows.map((lesson) => `<p><strong>${esc(lesson.title)}</strong> · ${esc(lesson.start_time)} · ${esc(lesson.duration_minutes)} min · ${esc(money(lesson.price_cents))}</p>`).join("") || "<p>Nothing scheduled.</p>"}</section>`;
  }).join("");
  app.innerHTML = shell("Schedule", `<div class="schedule-list">${groups}</div>`);
}

async function enrolmentView() {
  const [people, classes, enrolments, waiting] = await Promise.all([api("/api/participants"), api("/api/classes"), api("/api/enrolments"), api("/api/waitlist")]);
  const family = state.session.user.role === "family";
  app.innerHTML = shell("Bookings", `<div class="panel"><table class="table"><caption>Bookings</caption><thead><tr><th>${esc(label("participant"))}</th><th>${esc(label("session"))}</th><th>Status</th><th></th></tr></thead><tbody>${enrolments.enrolments.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${esc(row.status)}</td><td>${row.status==="requested" && !family ? `<button class="button" type="button" data-confirm="${row.id}">Confirm</button>` : ""}${family ? `<button class="button secondary" type="button" data-rebook="${row.id}">Rebook</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <h2>Waitlist</h2><table class="table"><tbody>${waiting.waitlist.map((row) => `<tr><td>${esc(row.first_name)} ${esc(row.last_name)}</td><td>${esc(row.title)}</td><td>${esc(row.status)}</td><td>${row.status==="waiting" && !family ? `<button class="button" type="button" data-book="${row.id}">Book</button>` : ""}</td></tr>`).join("") || "<tr><td>No one is waiting.</td></tr>"}</tbody></table>
    ${family ? `<form id="enrol-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id">${people.participants.map((person) => `<option value="${person.id}">${esc(person.first_name)}</option>`).join("")}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id">${classes.classes.map((lesson) => `<option value="${lesson.id}">${esc(lesson.title)}</option>`).join("")}</select></label><button class="button" type="submit">Request a place</button><p class="error" id="enrol-error" role="alert"></p></form>` : ""}</div>`);
  app.querySelector("#enrol-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try { await api("/api/enrolments", {method:"POST", body: JSON.stringify({participant_id: Number(data.participant_id), class_id: Number(data.class_id)})}); render(); }
    catch (err) { document.querySelector("#enrol-error").textContent = err.message; }
  });
  app.querySelectorAll("[data-confirm]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/enrolments/${button.dataset.confirm}/confirm`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-rebook]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/enrolments/${button.dataset.rebook}/rebook`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-book]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/waitlist/${button.dataset.book}/book`, {method:"POST", body:"{}"}); render(); }));
}

async function enquiryInbox() {
  const data = await api("/api/enquiries");
  app.innerHTML = shell("Enquiries", `<div class="panel">${data.enquiries.map((item) => `<article><h2>${esc(item.name)} <span class="status">${esc(item.status)}</span></h2><p>${esc(item.email)} ${esc(item.phone || "")}</p><p>${esc(item.message)}</p></article>`).join("") || "<p>No enquiries yet.</p>"}</div>`);
}

async function messageView() {
  const data = await api("/api/messages");
  app.innerHTML = shell("Messages", `<div class="panel">${data.messages.map((row) => `<p><strong>${esc(row.created_at)}</strong> ${esc(row.body)}</p>`).join("") || "<p>No messages yet.</p>"}<form id="message-form"><label class="field">Message<textarea class="textarea" name="body" required></textarea></label><button class="button" type="submit">Send</button></form></div>`);
  app.querySelector("#message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/api/messages", {method:"POST", body: JSON.stringify({body: new FormData(event.target).get("body")})});
    render();
  });
}

async function rosterView() {
  const data = await api("/api/roster");
  const manage = state.session.user.role !== "staff";
  app.innerHTML = shell("Roster", `<div class="panel"><table class="table"><thead><tr><th>Date</th><th>Time</th><th>Status</th><th></th></tr></thead><tbody>${data.shifts.map((shift) => `<tr><td>${esc(shift.shift_date)}</td><td>${esc(shift.start_time)}–${esc(shift.end_time)}</td><td>${esc(shift.status)}</td><td>${shift.status==="draft" && manage ? `<button class="button" type="button" data-publish="${shift.id}">Publish</button>` : ""}</td></tr>`).join("")}</tbody></table>
    <form id="clock-form" class="row-actions"><button class="button" name="action" value="in" type="submit">Clock in</button><button class="button secondary" name="action" value="out" type="submit">Clock out</button><span id="clock-result"></span></form></div>`);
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
    document.querySelector("#roll-result").textContent = `Saved. Present ${result.counts.present}.`;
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
  app.innerHTML = shell("Lesson log", `<div class="panel"><table class="table"><thead><tr><th>Date</th><th>${esc(label("session"))}</th><th>Present</th><th>Late</th><th>Absent</th></tr></thead><tbody>${data.entries.map((row) => `<tr><td>${esc(row.occurrence_date)}</td><td>${esc(row.title)}</td><td>${esc(row.present)}</td><td>${esc(row.late)}</td><td>${esc(row.absent)}</td></tr>`).join("") || `<tr><td colspan="5">No lesson log yet.</td></tr>`}</tbody></table></div>`);
}

async function noticeView() {
  const data = await api("/api/notices");
  app.innerHTML = shell("Notices", `<div class="panel">${data.notices.map((notice) => `<article><h3>${esc(notice.title)} <span class="status">${esc(notice.status)}</span></h3><p>${esc(notice.body)}</p>${notice.status==="held" ? `<button class="button" type="button" data-approve-notice="${notice.id}">Approve email</button>` : ""}</article>`).join("")}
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
    <table class="table"><thead><tr><th>Description</th><th>Amount</th><th>Status</th><th></th></tr></thead><tbody>${data.invoices.map((invoice) => `<tr><td>${esc(invoice.description)}</td><td>${esc(money(invoice.amount_cents))}</td><td>${esc(invoice.status)}</td><td>${invoice.status==="draft" ? `<button class="button" type="button" data-approve-invoice="${invoice.id}">Approve</button>` : ""}${invoice.status==="approved" ? `<button class="button" type="button" data-send-invoice="${invoice.id}">Send</button>` : ""}</td></tr>`).join("")}</tbody></table>
    ${state.session.user.role==="family" ? "" : `<form id="invoice-form"><label class="field">Family id<input class="input" name="family_id" type="number" required></label><label class="field">Description<input class="input" name="description" required></label><label class="field">Amount in cents<input class="input" name="amount_cents" type="number" required></label><button class="button" type="submit">Draft invoice</button></form>`}</div>`);
  app.querySelector("#invoice-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    await api("/api/invoices", {method:"POST", body: JSON.stringify({family_id: Number(data.family_id), description: data.description, amount_cents: Number(data.amount_cents)})});
    render();
  });
  app.querySelectorAll("[data-approve-invoice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/invoices/${button.dataset.approveInvoice}/approve`, {method:"POST", body:"{}"}); render(); }));
  app.querySelectorAll("[data-send-invoice]").forEach((button) => button.addEventListener("click", async () => { await api(`/api/invoices/${button.dataset.sendInvoice}/send`, {method:"POST", body:"{}"}); render(); }));
}

async function auditView() {
  const [health, audit] = await Promise.all([api("/api/health"), api("/api/audit")]);
  app.innerHTML = shell("Audit and health", `<div class="panel"><p>Database ${esc(health.database)}. Accounting ${health.xero_enabled ? "on" : "off"}.</p><table class="table"><thead><tr><th>When</th><th>Action</th><th>Record</th></tr></thead><tbody>${audit.events.map((event) => `<tr><td>${esc(event.created_at)}</td><td>${esc(event.action)}</td><td>${esc(event.entity_type)} ${esc(event.entity_id || "")}</td></tr>`).join("")}</tbody></table></div>`);
}

document.querySelector("#sign-out").addEventListener("click", async () => {
  try { await api("/api/logout", {method:"POST", body:"{}"}); } catch (_) {}
  state.session = null;
  state.view = "home";
  render();
});

const config = await api("/api/public-config");
state.config = config;
applyBrand();
if (config.demo) state.demo = await api("/api/demo");
if (config.needs_setup) state.view = "setup";
render();
