/* Customer-demand features: bill visits, memberships, standing bookings, quotes with e-signature,
   signed waivers, gift vouchers and promo codes, online card payments and owner reports.
   Kept in its own module so the core views stay small; app.js passes in its helpers. */
import { addIcons } from "./ui.js";

addIcons({
  billing: '<path d="M7 3.5h10a1.5 1.5 0 0 1 1.5 1.5v15l-2.5-1.5-2.5 1.5-2.5-1.5-2.5 1.5-2.5-1.5V5A1.5 1.5 0 0 1 7 3.5z"/><path d="M9 8.5h6M9 12h6"/><path d="m9.5 15.5 1.5 1.5 3-3"/>',
  quotes: '<path d="M6 3.5h8l4 4v13H6z"/><path d="M14 3.5v4h4"/><path d="M8.5 17c1.2-1.8 2-1.8 2.6-.4.5 1.2 1.3 1.1 2.4-.5.6-.8 1.3-.6 2 .4"/>',
  vouchers: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M3 11h18M12 7v13"/><path d="M12 7c-1.5-3.5-5.5-3.5-5 0M12 7c1.5-3.5 5.5-3.5 5 0"/>',
  reports: '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
  wallet: '<rect x="3" y="6" width="18" height="13.5" rx="3"/><path d="M3 10.5h18M16 15h2"/><path d="M6 6l9-2.5 1 2.5"/>',
  repeat: '<path d="M4 12a7 7 0 0 1 12-5l2 2"/><path d="M18 4v5h-5"/><path d="M20 12a7 7 0 0 1-12 5l-2-2"/><path d="M6 20v-5h5"/>',
  pen: '<path d="M14.5 4.5 19.5 9.5 9 20H4v-5z"/><path d="M4 20c3-1 5 1 8 0"/>',
  cloud: '<path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 18z"/><path d="m11 13-1.5 3M14.5 13 13 16"/>',
  download: '<path d="M12 4v11M7 10.5l5 5 5-5"/><path d="M4.5 19.5h15"/>',
});

export function createDemand(ctx) {
  const {api, shell, esc, t, money, cash, pill, empty, icon, formatDay, state, go, render, app, numberFormat, areaChart, isManager, label} = ctx;
  const role = () => state.session.user.role;
  const fullName = (row) => `${row.first_name || row.client_first_name || ""} ${row.last_name || row.client_last_name || ""}`.trim();
  const today = () => new Date().toISOString().slice(0, 10);
  const plusDays = (days) => new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);
  const cents = (value) => Math.round((Number(value) || 0) * 100);
  const pct = (value) => value === null || value === undefined ? "—" : `${new Intl.NumberFormat(undefined, {maximumFractionDigits: 1}).format(value)}%`;
  const card = (title, art, body, extra = "", cls = "") => `<section class="card d-card ${cls}"><div class="card-head"><h2><span class="card-icon">${icon(art)}</span>${esc(title)}</h2>${extra}</div>${body}</section>`;
  const say = (selector, text, ok = false) => { const node = app.querySelector(selector); if (node) { node.textContent = text; node.classList.toggle("ok", ok); } };
  const post = (path, body = {}) => api(path, {method: "POST", body: JSON.stringify(body)});
  const clientOptions = (clients) => clients.map((c) => `<option value="${c.id}">${esc(fullName(c))} · ${esc(c.email)}</option>`).join("");
  const form = (node) => Object.fromEntries(new FormData(node));
  const guard = (selector, fn) => async (event) => {
    event.preventDefault();
    const button = event.submitter || event.currentTarget;
    if (button) button.disabled = true;
    try { await fn(event); } catch (err) { say(selector, err.message); } finally { if (button) button.disabled = false; }
  };

  /* ---------- signature pad: draw with a finger, mouse or pen, or type your name ---------- */
  function signaturePad(id) {
    return `<div class="sig-box" id="${id}"><div class="sig-tabs" role="tablist"><button type="button" role="tab" aria-selected="true" data-sig-mode="typed">${icon("user")}${esc(t("demand.sign.type"))}</button><button type="button" role="tab" aria-selected="false" data-sig-mode="drawn">${icon("pen")}${esc(t("demand.sign.draw"))}</button></div>
      <label class="field">${esc(t("demand.sign.fullName"))}<input class="input" name="sig_name" autocomplete="name" required maxlength="120"></label>
      <p class="sig-preview" aria-hidden="true"></p>
      <div class="sig-canvas-wrap" hidden><canvas width="640" height="200" aria-label="${esc(t("demand.sign.drawHere"))}"></canvas><button type="button" class="button ghost sig-clear">${esc(t("demand.sign.clear"))}</button><span class="sig-line">${esc(t("demand.sign.drawHere"))}</span></div>
      <label class="check"><input type="checkbox" name="sig_agree" required> <span>${esc(t("demand.sign.consent"))}</span></label></div>`;
  }
  function wirePad(id) {
    const box = app.querySelector(`#${id}`);
    if (!box) return () => null;
    let mode = "typed";
    let marks = 0;
    const canvas = box.querySelector("canvas");
    const pen = canvas.getContext("2d");
    const nameInput = box.querySelector('[name="sig_name"]');
    const preview = box.querySelector(".sig-preview");
    nameInput.addEventListener("input", () => { preview.textContent = nameInput.value; });
    box.querySelectorAll("[data-sig-mode]").forEach((tab) => tab.addEventListener("click", () => {
      mode = tab.dataset.sigMode;
      box.querySelectorAll("[data-sig-mode]").forEach((other) => other.setAttribute("aria-selected", String(other === tab)));
      box.querySelector(".sig-canvas-wrap").hidden = mode !== "drawn";
      preview.hidden = mode === "drawn";
    }));
    let last = null;
    const point = (event) => { const r = canvas.getBoundingClientRect(); return {x: (event.clientX - r.left) * canvas.width / r.width, y: (event.clientY - r.top) * canvas.height / r.height}; };
    // Dots laid along the path give a smooth ink line without needing the line-drawing API.
    const dot = (p, size) => { pen.beginPath(); pen.arc(p.x, p.y, size, 0, Math.PI * 2); pen.fill(); };
    const ink = () => getComputedStyle(box).getPropertyValue("--sig-ink").trim() || "#111";
    canvas.addEventListener("pointerdown", (event) => { canvas.setPointerCapture(event.pointerId); last = point(event); pen.fillStyle = ink(); dot(last, 2.4); marks += 1; });
    canvas.addEventListener("pointermove", (event) => {
      if (!last) return;
      const next = point(event);
      const steps = Math.max(1, Math.ceil(Math.hypot(next.x - last.x, next.y - last.y) / 1.2));
      const size = 1.6 + Math.min(1.6, (event.pressure || 0.5) * 2);
      for (let i = 1; i <= steps; i += 1) dot({x: last.x + (next.x - last.x) * i / steps, y: last.y + (next.y - last.y) * i / steps}, size);
      last = next;
      marks += 1;
    });
    const stop = () => { last = null; };
    canvas.addEventListener("pointerup", stop);
    canvas.addEventListener("pointercancel", stop);
    box.querySelector(".sig-clear").addEventListener("click", () => { pen.clearRect(0, 0, canvas.width, canvas.height); marks = 0; });
    return () => {
      const name = nameInput.value.trim();
      const agree = box.querySelector('[name="sig_agree"]').checked;
      if (mode === "drawn" && marks < 8) throw new Error(t("demand.sign.drawFirst"));
      return {name, method: mode, agree, image: mode === "drawn" ? canvas.toDataURL("image/png") : ""};
    };
  }

  /* ---------- owner: bill visits, memberships, standing bookings, close a day, card payments ---------- */
  async function billingView() {
    const through = state.billThrough || today();
    const include = state.billInclude || "attended";
    const [unbilled, plans, series, clients, people, classes, online] = await Promise.all([
      api(`/api/billing/unbilled?through=${through}&include=${include}`), api("/api/plans"), api("/api/series"), api("/api/clients"),
      api("/api/participants"), api("/api/classes"), api("/api/online-payments"),
    ]);
    const total = unbilled.clients.reduce((sum, row) => sum + row.total_cents, 0);
    const visits = unbilled.clients.reduce((sum, row) => sum + row.visits.length, 0);
    const groups = unbilled.clients.map((group, index) => `<details class="bill-group"${index < 2 ? " open" : ""}><summary><span class="avatar-chip">${esc((group.first_name || "?")[0])}</span><b>${esc(fullName(group))}</b><span class="micro">${esc(t("demand.bill.visitCount", {count: group.visits.length}))}</span>${cash(group.total_cents)}</summary>
      <ul class="bill-visits">${group.visits.map((visit) => `<li><span>${esc(visit.title)}</span><span class="micro">${esc(formatDay(visit.occurrence_date))}</span>${pill(visit.status)}${cash(visit.price_cents)}<button class="button ghost" type="button" data-invoice-visit="${visit.id}">${esc(t("demand.bill.invoiceVisit"))}</button></li>`).join("")}</ul></details>`).join("");
    const planRows = plans.plans.map((plan) => `<tr><td><b>${esc(plan.name)}</b><br><span class="micro">${esc(fullName(plan))}</span></td><td>${cash(plan.amount_cents)}</td><td>${esc(plan.cadence === "week" ? t("demand.plan.everyWeeks", {count: plan.every_n}) : t("demand.plan.everyMonths", {count: plan.every_n}))}${plan.sessions_per_cycle ? `<br><span class="micro">${esc(t("demand.plan.sessions", {count: plan.sessions_per_cycle}))}</span>` : ""}</td><td>${esc(formatDay(plan.next_bill_on))}</td><td>${pill(plan.status)} ${plan.auto_send ? pill("auto") : ""}</td><td class="row-actions">${plan.status === "active" ? `<button class="button ghost" type="button" data-plan="${plan.id}|paused">${esc(t("demand.plan.pause"))}</button>` : ""}${plan.status === "paused" ? `<button class="button ghost" type="button" data-plan="${plan.id}|active">${esc(t("demand.plan.resume"))}</button>` : ""}${plan.status !== "ended" ? `<button class="button ghost danger" type="button" data-plan="${plan.id}|ended">${esc(t("demand.plan.end"))}</button>` : ""}</td></tr>`).join("");
    const seriesRows = series.series.map((row) => `<tr><td><b>${esc(fullName(row))}</b><br><span class="micro">${esc(row.title)}</span></td><td>${esc(t("demand.series.pattern", {every: row.every_weeks, time: row.start_time}))}</td><td>${esc(formatDay(row.start_date))}${row.end_date ? ` → ${esc(formatDay(row.end_date))}` : ` → ${esc(t("demand.series.open"))}`}</td><td>${esc(numberFormat(row.upcoming))}${row.missed ? ` <span class="pill" data-status="overdue">${esc(t("demand.series.full", {count: row.missed}))}</span>` : ""}</td><td>${pill(row.status)}</td><td class="row-actions">${row.status === "active" ? `<button class="button ghost danger" type="button" data-end-series="${row.id}">${esc(t("demand.series.stop"))}</button>` : ""}</td></tr>`).join("");
    const personOptions = people.participants.map((p) => `<option value="${p.id}">${esc(fullName(p))}</option>`).join("");
    const classOptions = classes.classes.filter((c) => c.active !== 0).map((c) => `<option value="${c.id}">${esc(c.title)} · ${esc(new Intl.DateTimeFormat(undefined, {weekday: "short", timeZone: "UTC"}).format(new Date(Date.UTC(2024, 0, 1 + c.weekday))))} ${esc(c.start_time)}</option>`).join("");
    const onlineBody = online.enabled
      ? `<p class="ok-line">${icon("check")}${esc(online.test_mode ? t("demand.pay.onTest") : t("demand.pay.on"))}</p><p class="micro">${esc(t("demand.pay.webhook"))}</p><code class="copy-field">${esc(online.webhook_url)}</code>${online.public_url ? "" : `<p class="warn">${esc(t("demand.pay.needUrl"))}</p>`}${online.sell_vouchers ? `<p class="micro">${esc(t("demand.pay.giftPage"))} <a href="/gift" target="_blank" rel="noopener">/gift</a></p>` : ""}`
      : `<p>${esc(t("demand.pay.offBody"))}</p><ol class="steps-list"><li>${esc(t("demand.pay.step1"))}</li><li>${esc(t("demand.pay.step2"))}</li><li>${esc(t("demand.pay.step3"))}</li></ol>`;
    app.innerHTML = shell(t("nav.billing"), `<div class="d-hero"><div><p class="eyebrow">${esc(t("demand.bill.eyebrow"))}</p><p class="d-big">${esc(money(total))}</p><p class="micro">${esc(t("demand.bill.summary", {count: visits, clients: unbilled.clients.length}))}</p></div>
      <form id="bill-filter" class="d-inline"><label class="field">${esc(t("demand.bill.through"))}<input class="input" type="date" name="through" value="${esc(through)}"></label><label class="field">${esc(t("demand.bill.include"))}<select class="input" name="include"><option value="attended" ${include === "attended" ? "selected" : ""}>${esc(t("demand.bill.attended"))}</option><option value="scheduled" ${include === "scheduled" ? "selected" : ""}>${esc(t("demand.bill.scheduled"))}</option></select></label><button class="button ghost" type="submit">${esc(t("demand.bill.refresh"))}</button></form></div>
      <div class="d-grid">
      ${card(t("demand.bill.title"), "billing", `${groups || empty("demand.bill.none")}${visits ? `<div class="d-actions"><label class="check"><input type="checkbox" id="bill-approve"> <span>${esc(t("demand.bill.approveToo"))}</span></label><button class="button magic" type="button" id="bill-run">${icon("bolt")}${esc(t("demand.bill.runAll", {count: unbilled.clients.length}))}</button></div>` : ""}<p class="error" id="bill-msg" role="status"></p>`, "", "d-wide")}
      ${card(t("demand.plan.title"), "repeat", `<p class="micro">${esc(t("demand.plan.body"))}</p><table class="table"><thead><tr><th>${esc(t("demand.plan.name"))}</th><th>${esc(t("demand.plan.amount"))}</th><th>${esc(t("demand.plan.cycle"))}</th><th>${esc(t("demand.plan.next"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${planRows || `<tr><td colspan="6">${empty("demand.plan.none")}</td></tr>`}</tbody></table>
        <form id="plan-form" class="d-form"><label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${clientOptions(clients.clients)}</select></label><label class="field">${esc(t("demand.plan.name"))}<input class="input" name="name" required placeholder="${esc(t("demand.plan.namePh"))}"></label><label class="field">${esc(t("demand.plan.amount"))}<input class="input" name="amount" type="number" min="1" step="0.01" required></label><label class="field">${esc(t("demand.plan.cycle"))}<select class="input" name="cadence"><option value="month">${esc(t("demand.plan.monthly"))}</option><option value="week">${esc(t("demand.plan.weekly"))}</option></select></label><label class="field">${esc(t("demand.plan.every"))}<input class="input" name="every_n" type="number" min="1" max="12" value="1"></label><label class="field">${esc(t("demand.plan.first"))}<input class="input" name="first_bill_on" type="date" value="${esc(today())}" required></label><label class="field">${esc(t("demand.plan.endsOn"))}<input class="input" name="ends_on" type="date"></label><label class="field">${esc(t("demand.plan.sessionsField"))}<input class="input" name="sessions_per_cycle" type="number" min="0" max="100" value="0"></label><label class="check"><input type="checkbox" name="auto_send"> <span>${esc(t("demand.plan.autoSend"))}</span></label><div class="d-actions"><button class="button" type="submit">${icon("plus")}${esc(t("demand.plan.add"))}</button><button class="button ghost" type="button" id="plans-run">${esc(t("demand.plan.runNow"))}</button></div><p class="error" id="plan-msg" role="status"></p></form>`, "", "d-wide")}
      ${card(t("demand.series.title"), "schedule", `<p class="micro">${esc(t("demand.series.body"))}</p><table class="table"><thead><tr><th>${esc(label("participant"))}</th><th>${esc(t("demand.series.repeat"))}</th><th>${esc(t("demand.series.dates"))}</th><th>${esc(t("demand.series.booked"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${seriesRows || `<tr><td colspan="6">${empty("demand.series.none")}</td></tr>`}</tbody></table>
        <form id="series-form" class="d-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id" required>${personOptions}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id" required>${classOptions}</select></label><label class="field">${esc(t("demand.series.every"))}<select class="input" name="every_weeks"><option value="1">${esc(t("demand.series.weekly"))}</option><option value="2">${esc(t("demand.series.fortnightly"))}</option><option value="4">${esc(t("demand.series.fourWeekly"))}</option></select></label><label class="field">${esc(t("demand.series.start"))}<input class="input" type="date" name="start_date" value="${esc(today())}"></label><label class="field">${esc(t("demand.plan.endsOn"))}<input class="input" type="date" name="end_date"></label><div class="d-actions"><button class="button" type="submit">${icon("repeat")}${esc(t("demand.series.add"))}</button></div><p class="error" id="series-msg" role="status"></p></form>`, "", "d-wide")}
      ${card(t("demand.close.title"), "cloud", `<p class="micro">${esc(t("demand.close.body"))}</p><form id="close-form" class="d-form"><label class="field">${esc(t("demand.close.date"))}<input class="input" type="date" name="date" value="${esc(today())}" required></label><label class="field">${esc(t("demand.close.what"))}<select class="input" name="action"><option value="move">${esc(t("demand.close.move"))}</option><option value="cancel">${esc(t("demand.close.cancel"))}</option></select></label><label class="field d-span">${esc(t("demand.close.note"))}<textarea class="textarea" name="note" maxlength="800" placeholder="${esc(t("demand.close.notePh"))}"></textarea></label><div class="d-actions"><button class="button danger" type="submit">${esc(t("demand.close.go"))}</button></div><p class="error" id="close-msg" role="status"></p></form>`)}
      ${card(t("demand.pay.title"), "card", onlineBody)}
      </div>`);
    app.querySelector("#bill-filter").addEventListener("submit", (event) => { event.preventDefault(); const data = form(event.target); state.billThrough = data.through; state.billInclude = data.include; render(); });
    app.querySelectorAll("[data-invoice-visit]").forEach((button) => button.addEventListener("click", guard("#bill-msg", async () => { await post(`/api/bookings/${button.dataset.invoiceVisit}/invoice`); render(); })));
    app.querySelector("#bill-run")?.addEventListener("click", guard("#bill-msg", async () => {
      const made = await post("/api/billing/run", {through, include, approve: app.querySelector("#bill-approve").checked});
      state.flash = t("demand.bill.made", {count: made.invoices.length});
      go("finance");
    }));
    app.querySelectorAll("[data-plan]").forEach((button) => button.addEventListener("click", guard("#plan-msg", async () => { const [id, status] = button.dataset.plan.split("|"); await post(`/api/plans/${id}/status`, {status}); render(); })));
    app.querySelector("#plan-form").addEventListener("submit", guard("#plan-msg", async (event) => {
      const data = form(event.target);
      await post("/api/plans", {family_id: Number(data.family_id), name: data.name, amount_cents: cents(data.amount), cadence: data.cadence, every_n: Number(data.every_n || 1), first_bill_on: data.first_bill_on, ends_on: data.ends_on || "", sessions_per_cycle: Number(data.sessions_per_cycle || 0), auto_send: !!data.auto_send, taxable: true});
      render();
    }));
    app.querySelector("#plans-run").addEventListener("click", guard("#plan-msg", async () => { const made = await post("/api/plans/run"); say("#plan-msg", t("demand.bill.made", {count: made.billed.length}), true); }));
    app.querySelector("#series-form").addEventListener("submit", guard("#series-msg", async (event) => {
      const data = form(event.target);
      const made = await post("/api/series", {participant_id: Number(data.participant_id), class_id: Number(data.class_id), every_weeks: Number(data.every_weeks), start_date: data.start_date || "", end_date: data.end_date || ""});
      state.flash = t("demand.series.made", {count: made.booked.filter((row) => row.booking_id).length});
      render();
    }));
    app.querySelectorAll("[data-end-series]").forEach((button) => button.addEventListener("click", guard("#series-msg", async () => { await post(`/api/series/${button.dataset.endSeries}/end`, {}); render(); })));
    app.querySelector("#close-form").addEventListener("submit", guard("#close-msg", async (event) => {
      const data = form(event.target);
      if (!window.confirm(t("demand.close.confirm", {date: data.date}))) return;
      const result = await post("/api/close-day", data);
      say("#close-msg", t("demand.close.done", {moved: result.moved.length, cancelled: result.cancelled.length}), true);
    }));
    if (state.flash) { say("#series-msg", state.flash, true); state.flash = ""; }
  }

  /* ---------- quotes ---------- */
  function lineRow(index) {
    return `<div class="q-line" data-line="${index}"><input class="input" name="description" placeholder="${esc(t("demand.quote.item"))}" required><input class="input" name="quantity" type="number" min="0.01" step="0.01" value="1" aria-label="${esc(t("demand.quote.qty"))}"><input class="input" name="unit" type="number" min="0" step="0.01" placeholder="${esc(t("demand.quote.unit"))}" required><label class="check"><input type="checkbox" name="optional"> <span>${esc(t("demand.quote.optional"))}</span></label><button class="icon-button" type="button" data-remove-line aria-label="${esc(t("common.close"))}">${icon("close")}</button></div>`;
  }
  async function quotesView() {
    if (role() === "family") return clientQuotesView();
    const [data, clients] = await Promise.all([api("/api/quotes"), api("/api/clients")]);
    const rows = data.quotes.map((q) => `<tr><td><b>${esc(q.number)}</b><br><span class="micro">${esc(q.title)}</span></td><td>${esc(fullName(q))}</td><td>${cash(q.amount_cents)}</td><td>${pill(q.expired ? "expired" : q.status)}</td><td>${esc(formatDay(q.valid_until))}</td><td class="row-actions"><a class="button ghost" href="/quotes/${q.id}/print" target="_blank" rel="noopener">${esc(t("invoice.view"))}</a>${q.status === "draft" || (q.status === "sent" && !q.expired) ? `<button class="button" type="button" data-send-quote="${q.id}">${esc(q.status === "draft" ? t("finance.send") : t("demand.quote.resend"))}</button>` : ""}${q.status === "accepted" ? `<button class="button magic" type="button" data-convert="${q.id}">${esc(t("demand.quote.convert"))}</button>` : ""}${q.invoice_id ? `<a class="button ghost" href="/invoices/${q.invoice_id}/print" target="_blank" rel="noopener">${esc(t("nav.invoices"))}</a>` : ""}</td></tr>`).join("");
    const won = data.quotes.filter((q) => ["accepted", "converted"].includes(q.status));
    const decided = data.quotes.filter((q) => ["accepted", "converted", "declined"].includes(q.status)).length;
    app.innerHTML = shell(t("nav.quotes"), `<div class="metric-row"><article class="metric money"><span>${esc(t("demand.quote.open"))}</span><strong>${esc(money(data.quotes.filter((q) => q.status === "sent" && !q.expired).reduce((s, q) => s + q.amount_cents, 0)))}</strong></article><article class="metric money"><span>${esc(t("demand.quote.won"))}</span><strong>${esc(money(won.reduce((s, q) => s + q.amount_cents, 0)))}</strong></article><article class="metric"><span>${esc(t("demand.quote.winRate"))}</span><strong>${esc(decided ? pct(won.length * 100 / decided) : "—")}</strong></article></div>
      <div class="panel"><table class="table"><thead><tr><th>${esc(t("demand.quote.number"))}</th><th>${esc(label("family"))}</th><th>${esc(t("invoice.total"))}</th><th>${esc(t("common.status"))}</th><th>${esc(t("demand.quote.valid"))}</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="6">${empty("demand.quote.none")}</td></tr>`}</tbody></table><p class="error" id="quote-msg" role="status"></p></div>
      <form id="quote-form" class="panel"><h2>${esc(t("demand.quote.new"))}</h2><p class="micro">${esc(t("demand.quote.newBody"))}</p><div class="d-form"><label class="field">${esc(label("family"))}<select class="input" name="family_id" required>${clientOptions(clients.clients)}</select></label><label class="field">${esc(t("demand.quote.titleField"))}<input class="input" name="title" required></label><label class="field">${esc(t("demand.quote.validDays"))}<input class="input" name="valid_days" type="number" min="1" max="365" value="30"></label></div>
      <div id="q-lines" class="q-lines">${lineRow(0)}${lineRow(1)}</div><button class="button ghost" type="button" id="add-line">${icon("plus")}${esc(t("demand.quote.addLine"))}</button>
      <label class="field">${esc(t("demand.quote.notes"))}<textarea class="textarea" name="notes" maxlength="2000"></textarea></label><button class="button" type="submit">${esc(t("demand.quote.save"))}</button><p class="error" id="quote-form-msg" role="alert"></p></form>`);
    let count = 2;
    const wireRemove = () => app.querySelectorAll("[data-remove-line]").forEach((button) => { button.onclick = () => { if (app.querySelectorAll(".q-line").length > 1) button.closest(".q-line").remove(); }; });
    wireRemove();
    app.querySelector("#add-line").addEventListener("click", () => { app.querySelector("#q-lines").insertAdjacentHTML("beforeend", lineRow(count += 1)); wireRemove(); });
    app.querySelector("#quote-form").addEventListener("submit", guard("#quote-form-msg", async (event) => {
      const data = form(event.target);
      const lines = [...app.querySelectorAll(".q-line")].map((row) => ({description: row.querySelector('[name="description"]').value, quantity: Number(row.querySelector('[name="quantity"]').value || 1), unit_cents: cents(row.querySelector('[name="unit"]').value), optional: row.querySelector('[name="optional"]').checked, taxable: true})).filter((line) => line.description.trim());
      await post("/api/quotes", {family_id: Number(data.family_id), title: data.title, notes: data.notes || "", valid_days: Number(data.valid_days || 30), lines});
      render();
    }));
    app.querySelectorAll("[data-send-quote]").forEach((button) => button.addEventListener("click", guard("#quote-msg", async () => { const sent = await post(`/api/quotes/${button.dataset.sendQuote}/send`); state.flash = sent.emailed_to ? t("demand.quote.sentTo", {email: sent.emailed_to}) : ""; render(); })));
    app.querySelectorAll("[data-convert]").forEach((button) => button.addEventListener("click", guard("#quote-msg", async () => { await post(`/api/quotes/${button.dataset.convert}/convert`); go("finance"); })));
    if (state.flash) { say("#quote-msg", state.flash, true); state.flash = ""; }
  }

  async function clientQuotesView() {
    const [data, waiver] = await Promise.all([api("/api/quotes"), api("/api/waiver")]);
    // Open the quote waiting on a decision so the client lands straight on it.
    if (!state.openQuote) state.openQuote = data.quotes.find((q) => q.status === "sent" && !q.expired)?.id || null;
    const open = state.openQuote ? await api(`/api/quotes/${state.openQuote}`).catch(() => null) : null;
    const list = data.quotes.map((q) => `<button type="button" class="q-card ${open && open.id === q.id ? "on" : ""}" data-open-quote="${q.id}"><span class="q-num">${esc(q.number)}</span><b>${esc(q.title)}</b>${cash(q.amount_cents)}${pill(q.expired ? "expired" : q.status)}</button>`).join("");
    const waiverCard = waiver.waiver ? card(waiver.waiver.title, "pen", waiver.signature
      ? `<p class="ok-line">${icon("check")}${esc(t("demand.sign.signedOn", {name: waiver.signature.signer_name, date: formatDay(waiver.signature.signed_at.slice(0, 10))}))}</p><a class="button ghost" href="/signatures/${waiver.signature.id}/print" target="_blank" rel="noopener">${esc(t("demand.sign.viewCopy"))}</a>`
      : `<div class="waiver-text">${esc(waiver.waiver.text)}</div><form id="waiver-form">${signaturePad("waiver-pad")}<button class="button magic" type="submit">${icon("pen")}${esc(t("demand.sign.signNow"))}</button><p class="error" id="waiver-msg" role="alert"></p></form>`, "", "d-wide") : "";
    let detail = "";
    if (open) {
      const canAct = open.status === "sent" && !open.expired;
      const lines = open.lines.map((line) => `<li class="q-item ${line.optional ? "opt" : ""}">${line.optional ? `<label class="check"><input type="checkbox" data-pick="${line.id}" data-cents="${line.line_cents}" ${line.selected ? "checked" : ""} ${canAct ? "" : "disabled"}><span>${esc(line.description)}<small>${esc(t("demand.quote.optionalAdd"))}</small></span></label>` : `<span>${esc(line.description)}</span>`}<span class="micro">× ${esc(numberFormat(line.quantity_x100 / 100))}</span>${cash(line.line_cents)}</li>`).join("");
      detail = card(`${open.number} · ${open.title}`, "quotes", `<ul class="q-items">${lines}</ul><p class="q-total"><span>${esc(t("invoice.total"))}</span><b id="q-total">${esc(money(open.amount_cents))}</b></p>${open.notes ? `<p>${esc(open.notes)}</p>` : ""}<p class="micro">${esc(t("demand.quote.validUntil", {date: formatDay(open.valid_until)}))}</p>
        ${canAct ? `<form id="accept-form">${signaturePad("quote-pad")}<div class="d-actions"><button class="button magic" type="submit">${icon("check")}${esc(t("demand.quote.accept"))}</button><button class="button ghost danger" type="button" id="decline">${esc(t("demand.quote.decline"))}</button></div><p class="error" id="accept-msg" role="alert"></p></form>` : open.signature ? `<p class="ok-line">${icon("check")}${esc(t("demand.quote.signedBy", {name: open.signature.signer_name, when: formatDay(open.signature.signed_at.slice(0, 10))}))}</p>` : ""}
        <a class="button ghost" href="/quotes/${open.id}/print" target="_blank" rel="noopener">${esc(t("invoice.view"))}</a>`, "", "d-wide q-detail");
    }
    app.innerHTML = shell(t("nav.quotes"), `<div class="d-grid">${waiverCard}${card(t("demand.quote.yours"), "quotes", list ? `<div class="q-list">${list}</div>` : empty("demand.quote.noneClient"), "", "d-wide")}${detail}</div>`);
    app.querySelectorAll("[data-open-quote]").forEach((button) => button.addEventListener("click", () => { state.openQuote = Number(button.dataset.openQuote); render(); }));
    if (waiver.waiver && !waiver.signature) {
      const read = wirePad("waiver-pad");
      app.querySelector("#waiver-form").addEventListener("submit", guard("#waiver-msg", async () => { await post("/api/waiver/sign", read()); render(); }));
    }
    if (open && open.status === "sent" && !open.expired) {
      const read = wirePad("quote-pad");
      const core = open.lines.filter((line) => !line.optional).reduce((sum, line) => sum + line.line_cents, 0);
      const update = () => { const extra = [...app.querySelectorAll("[data-pick]:checked")].reduce((sum, box) => sum + Number(box.dataset.cents), 0); app.querySelector("#q-total").textContent = money(core + extra); };
      app.querySelectorAll("[data-pick]").forEach((box) => box.addEventListener("change", update));
      update();
      app.querySelector("#accept-form").addEventListener("submit", guard("#accept-msg", async () => {
        const picked = [...app.querySelectorAll("[data-pick]:checked")].map((box) => Number(box.dataset.pick));
        await post(`/api/quotes/${open.id}/accept`, {...read(), selected_line_ids: picked});
        ctx.celebrate?.();
        render();
      }));
      app.querySelector("#decline").addEventListener("click", guard("#accept-msg", async () => { if (window.confirm(t("demand.quote.declineConfirm"))) { await post(`/api/quotes/${open.id}/decline`); render(); } }));
    }
  }

  /* ---------- vouchers and promo codes (owner) ---------- */
  async function vouchersView() {
    const [data, clients] = await Promise.all([api("/api/vouchers"), api("/api/clients")]);
    const gifts = data.vouchers.filter((v) => v.kind === "gift");
    const promos = data.vouchers.filter((v) => v.kind === "promo");
    const giftRows = gifts.map((v) => `<tr><td><code class="code-chip">${esc(v.code)}</code><br><span class="micro">${esc(v.recipient_name || v.label || "")}</span></td><td>${cash(v.initial_cents)}</td><td>${cash(v.balance_cents)}</td><td>${esc(v.expires_on ? formatDay(v.expires_on) : "—")}</td><td>${pill(v.active ? (v.balance_cents ? "active" : "used") : "void")}</td><td class="row-actions">${v.active ? `<button class="button ghost danger" type="button" data-deactivate="${v.id}">${esc(t("demand.voucher.deactivate"))}</button>` : ""}</td></tr>`).join("");
    const promoRows = promos.map((v) => `<tr><td><code class="code-chip">${esc(v.code)}</code><br><span class="micro">${esc(v.label || "")}</span></td><td>${esc(v.percent_off ? `${v.percent_off}%` : money(v.amount_off_cents))}</td><td>${esc(numberFormat(v.uses))}${v.max_uses ? ` / ${esc(numberFormat(v.max_uses))}` : ""}</td><td>${esc(v.expires_on ? formatDay(v.expires_on) : "—")}</td><td>${pill(v.active ? "active" : "void")}</td><td class="row-actions">${v.active ? `<button class="button ghost danger" type="button" data-deactivate="${v.id}">${esc(t("demand.voucher.deactivate"))}</button>` : ""}</td></tr>`).join("");
    app.innerHTML = shell(t("nav.vouchers"), `<div class="metric-row"><article class="metric money"><span>${esc(t("demand.voucher.liability"))}</span><strong>${esc(money(data.liability_cents))}</strong></article><article class="metric"><span>${esc(t("demand.voucher.giftCount"))}</span><strong>${esc(numberFormat(gifts.filter((v) => v.active && v.balance_cents).length))}</strong></article><article class="metric"><span>${esc(t("demand.voucher.promoUses"))}</span><strong>${esc(numberFormat(promos.reduce((s, v) => s + v.uses, 0)))}</strong></article></div>
      <div class="d-grid">
      ${card(t("demand.voucher.gifts"), "vouchers", `<p class="micro">${esc(t("demand.voucher.giftBody"))}${data.sell_online ? ` <a href="/gift" target="_blank" rel="noopener">${esc(t("demand.voucher.openShop"))}</a>` : ""}</p><table class="table"><thead><tr><th>${esc(t("demand.voucher.code"))}</th><th>${esc(t("demand.voucher.value"))}</th><th>${esc(t("demand.voucher.balance"))}</th><th>${esc(t("demand.voucher.expiresOn"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${giftRows || `<tr><td colspan="6">${empty("demand.voucher.noneGift")}</td></tr>`}</tbody></table>
        <form id="gift-form" class="d-form"><label class="field">${esc(t("demand.voucher.amount"))}<input class="input" name="value" type="number" min="1" step="0.01" required></label><label class="field">${esc(t("demand.voucher.recipientName"))}<input class="input" name="recipient_name"></label><label class="field">${esc(t("demand.voucher.recipientEmail"))}<input class="input" name="recipient_email" type="email"></label><label class="field">${esc(t("demand.voucher.expiresOn"))}<input class="input" name="expires_on" type="date" value="${esc(plusDays(3 * 365))}"></label><label class="field">${esc(t("demand.voucher.buyer"))}<select class="input" name="family_id"><option value="">—</option>${clientOptions(clients.clients)}</select></label><label class="check"><input type="checkbox" name="sell"> <span>${esc(t("demand.voucher.sellInvoice"))}</span></label><label class="field d-span">${esc(t("demand.voucher.message"))}<textarea class="textarea" name="message" maxlength="500"></textarea></label><div class="d-actions"><button class="button magic" type="submit">${icon("vouchers")}${esc(t("demand.voucher.issue"))}</button></div><p class="error" id="gift-msg" role="status"></p></form>`, "", "d-wide")}
      ${card(t("demand.voucher.promos"), "sparkle", `<p class="micro">${esc(t("demand.voucher.promoBody"))}</p><table class="table"><thead><tr><th>${esc(t("demand.voucher.code"))}</th><th>${esc(t("demand.voucher.discount"))}</th><th>${esc(t("demand.voucher.uses"))}</th><th>${esc(t("demand.voucher.expiresOn"))}</th><th>${esc(t("common.status"))}</th><th></th></tr></thead><tbody>${promoRows || `<tr><td colspan="6">${empty("demand.voucher.nonePromo")}</td></tr>`}</tbody></table>
        <form id="promo-form" class="d-form"><label class="field">${esc(t("demand.voucher.code"))}<input class="input" name="code" maxlength="24" placeholder="WELCOME10" autocapitalize="characters"></label><label class="field">${esc(t("demand.voucher.label"))}<input class="input" name="label" placeholder="${esc(t("demand.voucher.labelPh"))}"></label><label class="field">${esc(t("demand.voucher.percent"))}<input class="input" name="percent_off" type="number" min="0" max="100" value="10"></label><label class="field">${esc(t("demand.voucher.amountOff"))}<input class="input" name="amount_off" type="number" min="0" step="0.01"></label><label class="field">${esc(t("demand.voucher.maxUses"))}<input class="input" name="max_uses" type="number" min="0" value="0"></label><label class="field">${esc(t("demand.voucher.expiresOn"))}<input class="input" name="expires_on" type="date"></label><div class="d-actions"><button class="button" type="submit">${icon("plus")}${esc(t("demand.voucher.createPromo"))}</button></div><p class="error" id="promo-msg" role="status"></p></form>`, "", "d-wide")}
      </div>`);
    app.querySelector("#gift-form").addEventListener("submit", guard("#gift-msg", async (event) => {
      const data = form(event.target);
      const made = await post("/api/vouchers", {kind: "gift", value_cents: cents(data.value), recipient_name: data.recipient_name || "", recipient_email: data.recipient_email || "", expires_on: data.expires_on || "", family_id: data.family_id ? Number(data.family_id) : null, sell: !!data.sell, message: data.message || ""});
      state.flash = t("demand.voucher.issued", {code: made.code});
      render();
    }));
    app.querySelector("#promo-form").addEventListener("submit", guard("#promo-msg", async (event) => {
      const data = form(event.target);
      const amountOff = cents(data.amount_off);
      await post("/api/vouchers", {kind: "promo", code: data.code || "", label: data.label || "", percent_off: amountOff ? 0 : Number(data.percent_off || 0), amount_off_cents: amountOff, max_uses: Number(data.max_uses || 0), expires_on: data.expires_on || ""});
      render();
    }));
    app.querySelectorAll("[data-deactivate]").forEach((button) => button.addEventListener("click", guard("#gift-msg", async () => { await post(`/api/vouchers/${button.dataset.deactivate}/deactivate`); render(); })));
    if (state.flash) { say("#gift-msg", state.flash, true); state.flash = ""; }
  }

  /* ---------- client wallet: pay, vouchers, codes, plans, standing times ---------- */
  async function walletView() {
    const [data, people, classes] = await Promise.all([api("/api/wallet"), api("/api/participants"), api("/api/classes")]);
    const owing = data.invoices.reduce((sum, row) => sum + row.balance_cents, 0);
    const credit = data.vouchers.reduce((sum, row) => sum + row.balance_cents, 0);
    const invoiceRows = data.invoices.map((row) => `<li class="w-row"><div><b>${esc(row.number)}</b><span class="micro">${esc(row.description)} · ${esc(row.due_date ? t("demand.wallet.due", {date: formatDay(row.due_date)}) : "")}</span></div>${pill(row.payment_status)}${cash(row.balance_cents)}<div class="row-actions">${data.card_payments ? `<button class="button magic" type="button" data-card="${row.id}">${icon("card")}${esc(t("demand.wallet.payCard"))}</button>` : ""}${credit ? `<button class="button ghost" type="button" data-use-gift="${row.id}">${esc(t("demand.wallet.useGift"))}</button>` : ""}</div></li>`).join("");
    const giftCards = data.vouchers.map((v) => `<div class="gift-mini"><span>${esc(t("demand.voucher.pageTitle"))}</span><b>${esc(money(v.balance_cents))}</b><code>${esc(v.code)}</code>${v.expires_on ? `<small>${esc(t("demand.voucher.expires", {date: formatDay(v.expires_on)}))}</small>` : ""}</div>`).join("");
    const upcoming = data.upcoming.map((b) => `<option value="${b.id}">${esc(b.title)} · ${esc(formatDay(b.occurrence_date))} ${esc(b.start_time)}${b.promo_code ? ` · ${esc(b.promo_code)}` : ""}</option>`).join("");
    const plans = data.plans.map((p) => `<li class="w-row"><div><b>${esc(p.name)}</b><span class="micro">${esc(p.cadence === "week" ? t("demand.plan.everyWeeks", {count: p.every_n}) : t("demand.plan.everyMonths", {count: p.every_n}))} · ${esc(t("demand.plan.nextOn", {date: formatDay(p.next_bill_on)}))}</span></div>${pill(p.status)}${cash(p.amount_cents)}</li>`).join("");
    const standing = data.series.map((s) => `<li class="w-row"><div><b>${esc(s.title)}</b><span class="micro">${esc(fullName(s))} · ${esc(t("demand.series.pattern", {every: s.every_weeks, time: s.start_time}))}</span></div>${pill(s.status)}${s.status === "active" ? `<button class="button ghost danger" type="button" data-stop="${s.id}">${esc(t("demand.series.stop"))}</button>` : ""}</li>`).join("");
    const personOptions = people.participants.map((p) => `<option value="${p.id}">${esc(fullName(p))}</option>`).join("");
    const classOptions = classes.classes.filter((c) => c.active !== 0).map((c) => `<option value="${c.id}">${esc(c.title)} · ${esc(new Intl.DateTimeFormat(undefined, {weekday: "long", timeZone: "UTC"}).format(new Date(Date.UTC(2024, 0, 1 + c.weekday))))} ${esc(c.start_time)}</option>`).join("");
    app.innerHTML = shell(t("nav.wallet"), `<div class="d-hero"><div><p class="eyebrow">${esc(t("demand.wallet.owing"))}</p><p class="d-big">${esc(money(owing))}</p><p class="micro">${esc(t("demand.wallet.credit", {amount: money(credit)}))}</p></div>${giftCards ? `<div class="gift-row">${giftCards}</div>` : ""}</div>
      <div class="d-grid">
      ${card(t("demand.wallet.toPay"), "finance", invoiceRows ? `<ul class="w-list">${invoiceRows}</ul>` : empty("demand.wallet.allPaid"), "", "d-wide")}
      ${card(t("demand.wallet.codes"), "sparkle", `<form id="code-form" class="d-form"><label class="field">${esc(t("demand.voucher.code"))}<input class="input" name="code" required autocapitalize="characters" maxlength="40"></label><label class="field">${esc(t("demand.wallet.forBooking"))}<select class="input" name="booking_id"><option value="">${esc(t("demand.wallet.checkOnly"))}</option>${upcoming}</select></label><div class="d-actions"><button class="button" type="submit">${esc(t("demand.wallet.apply"))}</button></div><p class="error" id="code-msg" role="status"></p></form>`)}
      ${card(t("demand.wallet.standing"), "repeat", `${standing ? `<ul class="w-list">${standing}</ul>` : `<p class="micro">${esc(t("demand.wallet.standingBody"))}</p>`}<form id="standing-form" class="d-form"><label class="field">${esc(label("participant"))}<select class="input" name="participant_id" required>${personOptions}</select></label><label class="field">${esc(label("session"))}<select class="input" name="class_id" required>${classOptions}</select></label><label class="field">${esc(t("demand.series.every"))}<select class="input" name="every_weeks"><option value="1">${esc(t("demand.series.weekly"))}</option><option value="2">${esc(t("demand.series.fortnightly"))}</option></select></label><div class="d-actions"><button class="button" type="submit">${icon("repeat")}${esc(t("demand.wallet.keepTime"))}</button></div><p class="error" id="standing-msg" role="status"></p></form>`)}
      ${plans ? card(t("demand.plan.title"), "repeat", `<ul class="w-list">${plans}</ul>`) : ""}
      </div>`);
    app.querySelectorAll("[data-card]").forEach((button) => button.addEventListener("click", guard("#code-msg", async () => { const session = await post(`/api/invoices/${button.dataset.card}/checkout`); window.location.assign(session.url); })));
    app.querySelectorAll("[data-use-gift]").forEach((button) => button.addEventListener("click", guard("#code-msg", async () => {
      const code = data.vouchers.length === 1 ? data.vouchers[0].code : window.prompt(t("demand.wallet.whichCode"), data.vouchers[0]?.code || "");
      if (!code) return;
      const result = await post("/api/vouchers/redeem", {code, invoice_id: Number(button.dataset.useGift)});
      state.flash = t("demand.wallet.giftUsed", {amount: money(result.applied_cents)});
      render();
    })));
    app.querySelector("#code-form").addEventListener("submit", guard("#code-msg", async (event) => {
      const values = form(event.target);
      if (values.booking_id) {
        const result = await post("/api/vouchers/apply", {code: values.code, booking_id: Number(values.booking_id)});
        state.flash = t("demand.wallet.codeSaved", {code: result.code});
        render();
        return;
      }
      const found = await post("/api/vouchers/check", {code: values.code});
      say("#code-msg", found.kind === "gift" ? t("demand.wallet.giftBalance", {amount: money(found.balance_cents)}) : t("demand.wallet.promoWorth", {off: found.percent_off ? `${found.percent_off}%` : money(found.amount_off_cents)}), true);
    }));
    app.querySelector("#standing-form").addEventListener("submit", guard("#standing-msg", async (event) => {
      const values = form(event.target);
      const made = await post("/api/series", {participant_id: Number(values.participant_id), class_id: Number(values.class_id), every_weeks: Number(values.every_weeks)});
      state.flash = t("demand.series.made", {count: made.booked.filter((row) => row.booking_id).length});
      render();
    }));
    app.querySelectorAll("[data-stop]").forEach((button) => button.addEventListener("click", guard("#standing-msg", async () => { if (window.confirm(t("demand.series.stopConfirm"))) { await post(`/api/series/${button.dataset.stop}/end`, {}); render(); } })));
    if (state.flash) { say("#code-msg", state.flash, true); state.flash = ""; }
  }

  /* ---------- reports ---------- */
  async function reportsView() {
    const range = state.reportRange || {start: "", end: ""};
    const query = `start=${range.start}&end=${range.end}`;
    const report = await api(`/api/reports?${query}`);
    const s = report.summary;
    const short = new Intl.DateTimeFormat(undefined, {month: "short", timeZone: "UTC"});
    const labels = report.months.map((m) => esc(short.format(new Date(Date.UTC(Number(m.month.slice(0, 4)), Number(m.month.slice(5, 7)) - 1, 1)))));
    const net = report.months.map((m) => m.received_cents - m.refunded_cents);
    const tile = (name, value, art, extra = "") => `<article class="metric ${extra}"><div class="metric-top"><i class="metric-icon">${icon(art)}</i><span>${esc(name)}</span></div><strong>${esc(value)}</strong></article>`;
    const maxService = Math.max(1, ...report.services.map((row) => row.value_cents));
    const services = report.services.map((row) => `<li class="bar-row"><span class="bar-name">${esc(row.service)}</span><span class="bar"><i style="width:${Math.max(2, Math.round(row.value_cents * 100 / maxService))}%"></i></span>${cash(row.value_cents)}<span class="micro">${esc(t("demand.report.visitsShort", {visits: row.visits, noshows: row.no_shows}))}</span></li>`).join("");
    const ageNames = {current: t("demand.report.age_current"), "1_30": t("demand.report.age_1_30"), "31_60": t("demand.report.age_31_60"), "61_90": t("demand.report.age_61_90"), "90_plus": t("demand.report.age_90_plus")};
    const agingTotal = Math.max(1, Object.values(report.aging).reduce((a, b) => a + b, 0));
    const aging = Object.entries(report.aging).map(([key, value]) => `<div class="age age-${key}" style="flex:${Math.max(value, 0) / agingTotal || 0.0001}"><b>${esc(money(value))}</b><span>${esc(ageNames[key])}</span></div>`).join("");
    const owing = report.owing.slice(0, 8).map((row) => `<tr><td>${esc(row.client)}</td><td>${cash(row.owing_cents)}</td><td>${esc(row.oldest_due ? formatDay(row.oldest_due) : "—")}</td></tr>`).join("");
    const top = report.top_clients.map((row) => `<tr><td>${esc(fullName(row))}</td><td>${cash(row.paid_cents)}</td></tr>`).join("");
    const dl = (section) => `<a class="button ghost" href="/api/reports/csv?section=${section}&${query}" download>${icon("download")}CSV</a>`;
    app.innerHTML = shell(t("nav.reports"), `<form id="range" class="d-inline d-range"><label class="field">${esc(t("demand.report.from"))}<input class="input" type="date" name="start" value="${esc(report.from)}"></label><label class="field">${esc(t("demand.report.to"))}<input class="input" type="date" name="end" value="${esc(report.to)}"></label><button class="button ghost" type="submit">${esc(t("demand.bill.refresh"))}</button>${dl("summary")}</form>
      <div class="bento d-bento">
        <section class="card b-hero trend-card"><div class="trend-head"><div><p class="eyebrow">${esc(t("demand.report.net"))}</p><p class="trend-total">${esc(money(s.net_received_cents))}</p><p class="micro">${esc(t("demand.report.invoiced", {amount: money(s.invoiced_cents)}))}</p></div>${dl("months")}</div>${areaChart(net, labels, esc(t("demand.report.net")))}</section>
        ${tile(t("demand.report.noShowRate"), pct(s.no_show_rate), "alert", s.no_show_rate > 10 ? "alert" : "")}
        ${tile(t("demand.report.retention"), pct(s.retention_rate), "repeat")}
        ${tile(t("demand.report.rebooking"), pct(s.rebooking_rate), "enrolments")}
        ${tile(t("demand.report.activeClients"), numberFormat(s.active_clients), "people")}
        ${tile(t("demand.report.avgInvoice"), money(s.average_invoice_cents), "finance", "money")}
        ${tile(t("demand.report.cancelRate"), pct(s.cancellation_rate), "schedule")}
        ${tile(t("demand.report.visits"), numberFormat(s.visits), "attendance")}
        ${tile(t("demand.voucher.liability"), money(s.voucher_liability_cents), "vouchers", "money")}
      </div>
      <div class="d-grid">
        ${card(t("demand.report.byService"), "reports", services ? `<ul class="bars">${services}</ul>` : empty("demand.report.noData"), dl("services"), "d-wide")}
        ${card(t("demand.report.aging"), "wallet", `<div class="aging">${aging}</div><table class="table"><thead><tr><th>${esc(label("family"))}</th><th>${esc(t("invoice.balance"))}</th><th>${esc(t("demand.report.oldestDue"))}</th></tr></thead><tbody>${owing || `<tr><td colspan="3">${empty("demand.wallet.allPaid")}</td></tr>`}</tbody></table>`, dl("owing"), "d-wide")}
        ${card(t("demand.report.top"), "trend", `<table class="table"><thead><tr><th>${esc(label("family"))}</th><th>${esc(t("demand.report.paid"))}</th></tr></thead><tbody>${top || `<tr><td colspan="2">${empty("demand.report.noData")}</td></tr>`}</tbody></table>`, dl("top_clients"))}
      </div>`);
    app.querySelector("#range").addEventListener("submit", (event) => { event.preventDefault(); state.reportRange = form(event.target); render(); });
  }

  const views = {billing: billingView, quotes: quotesView, vouchers: vouchersView, reports: reportsView, wallet: walletView};
  function nav(currentRole) {
    if (currentRole === "owner" || currentRole === "manager") return [["billing", t("nav.billing")], ["quotes", t("nav.quotes")], ["vouchers", t("nav.vouchers")], ["reports", t("nav.reports")]];
    if (currentRole === "family") return [["quotes", t("nav.quotesClient")], ["wallet", t("nav.wallet")]];
    return [];
  }
  return {views, nav, sectionIds: ["billing", "quotes", "vouchers", "reports", "wallet"]};
}
