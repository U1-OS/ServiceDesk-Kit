/* No-login guest pages: manage a booking from the email link (move or cancel inside the owner's window) and claim a
   waitlist seat before its timer runs out. Also the owner's view of who is waiting for a dated visit. */
export function createGuest(ctx) {
  const {api, esc, t, icon, confetti, app, locale, zone, pill, empty, toast, isManager, money} = ctx;
  const post = (path, body) => api(path, {method: "POST", body: JSON.stringify(body)});
  const fmt = (iso, opts) => {
    const when = iso ? new Date(iso) : null;
    return when && !Number.isNaN(when.getTime()) ? new Intl.DateTimeFormat(locale(), {...opts, timeZone: zone()}).format(when) : "";
  };
  const longWhen = (iso) => fmt(iso, {weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit"});
  const token = () => decodeURIComponent((location.hash || "").replace(/^#/, "")).trim();
  const tile = (iso) => `<div class="date-tile" aria-hidden="true"><small>${esc(fmt(iso, {weekday: "short"}))}</small><b>${esc(fmt(iso, {day: "numeric"}))}</b><span>${esc(fmt(iso, {month: "short"}))}</span></div>`;
  const frame = (inner) => `<section class="guest-page" aria-labelledby="guest-title"><div class="guest-card">${inner}</div></section>`;
  const fail = (message) => {
    app.innerHTML = frame(`<div class="guest-empty">${icon("alert")}<h1 id="guest-title">${esc(t("guest.linkTitle"))}</h1><p>${esc(message || t("guest.linkBody"))}</p><a class="button rim" href="/#public-booking">${esc(t("booking.title"))}</a></div>`);
    document.title = t("guest.linkTitle");
  };
  const loading = () => { app.innerHTML = frame(`<div class="guest-loading" role="status"><span class="spinner" aria-hidden="true"></span><span>${esc(t("state.loading"))}</span></div>`); };

  async function manageView(notice = "") {
    const secret = token();
    if (!secret) return fail();
    loading();
    let data;
    try { data = await post("/api/public/manage", {token: secret}); }
    catch (err) { return fail(err.status === 404 ? "" : err.message); }
    const b = data.booking;
    const policy = data.policy || {};
    const end = new Date(new Date(b.starts_at).getTime() + (Number(b.duration_minutes) || 0) * 60000).toISOString();
    const time = `${fmt(b.starts_at, {hour: "numeric", minute: "2-digit"})} – ${fmt(end, {hour: "numeric", minute: "2-digit"})}`;
    let status = "";
    if (b.status === "cancelled" && b.moved_to) status = t("guest.movedAway");
    else if (b.status === "cancelled") status = t("guest.cancelledNote");
    else if (b.started) status = t("guest.past");
    else if (!b.can_change) status = t("guest.windowClosed", {hours: policy.cancel_window_hours});
    const depDue = Number(b.deposit_due_cents || 0);
    const depPaid = Number(b.deposit_paid_cents || 0);
    const depBadge = depDue > 0
      ? ` <span class="pill" data-status="unpaid">${esc(t("booking.depositDue", {amount: money(depDue)}))}</span>`
      : (depPaid > 0 ? ` <span class="pill" data-status="paid">${esc(t("booking.depositPaid", {amount: money(depPaid)}))}</span>` : "");
    const depPayAction = b.status === "booked" && depDue > 0
      ? (b.stripe_enabled
        ? `<button class="button magic" type="button" data-guest-deposit>${icon("card")}<span>${esc(t("booking.payDeposit", {amount: money(depDue)}))}</span></button>`
        : (b.payment_url ? `<a class="button magic" href="${esc(b.payment_url)}">${icon("card")}<span>${esc(t("booking.payDeposit", {amount: money(depDue)}))}</span></a>` : ""))
      : "";
    document.title = `${t("guest.manageTitle")} · ${b.title}`;
    app.innerHTML = frame(`
      <p class="eyebrow">${icon("schedule")}${esc(t("guest.manageEyebrow"))}</p>
      ${notice ? `<div class="guest-notice" role="status">${icon("check", 2.5)}<span>${esc(notice)}</span></div>` : ""}
      <div class="guest-when">${tile(b.starts_at)}<div><h1 id="guest-title">${esc(b.title)}</h1><p class="guest-time">${esc(time)}</p><p>${pill(b.status)}${depBadge}</p></div></div>
      <dl class="review guest-facts"><div><dt>${esc(t("guest.who"))}</dt><dd>${esc(b.guest_name || "")}</dd></div><div><dt>${esc(t("guest.when"))}</dt><dd>${esc(longWhen(b.starts_at))}</dd></div>${b.can_change ? `<div><dt>${esc(t("guest.changeBy"))}</dt><dd>${esc(longWhen(b.deadline))}</dd></div>` : ""}</dl>
      ${status ? `<p class="guest-status">${icon("clock")}<span>${esc(status)}</span></p>` : ""}
      ${(depPayAction || b.can_change) ? `<div class="guest-actions">${depPayAction}${b.can_change ? `<button class="button ${depPayAction ? "rim" : "magic"}" type="button" data-guest-move aria-expanded="false" aria-controls="guest-move">${icon("schedule")}<span>${esc(t("guest.move"))}</span></button><button class="button rim" type="button" data-guest-cancel aria-expanded="false" aria-controls="guest-cancel">${icon("close")}<span>${esc(t("guest.cancel"))}</span></button>` : ""}</div>` : ""}
      ${b.can_change ? `<div class="guest-panel" id="guest-move" hidden><h2>${esc(t("guest.pickNew"))}</h2>${movePicker(data.times || [], b)}</div>
      <div class="guest-panel guest-confirm" id="guest-cancel" hidden><h2>${esc(t("guest.cancelSure"))}</h2><p>${esc(t("guest.cancelBody"))}</p><div class="guest-actions"><button class="button danger" type="button" data-guest-cancel-yes>${esc(t("guest.cancelYes"))}</button><button class="button rim" type="button" data-guest-keep>${esc(t("guest.keep"))}</button></div></div>` : ""}
      <div class="policy guest-policy">${policy.cancellation_policy ? `<p>${icon("shield")}<span>${esc(policy.cancellation_policy)}</span></p>` : ""}${policy.noshow_policy ? `<p>${icon("alert")}<span>${esc(policy.noshow_policy)}</span></p>` : ""}</div>
      <p class="error" id="guest-error" role="alert"></p>`);
    const errorBox = app.querySelector("#guest-error");
    app.querySelector("[data-guest-deposit]")?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      btn.disabled = true;
      try {
        const session = await post("/api/public/bookings/deposit-checkout", {token: secret});
        window.location.assign(session.url);
      } catch (err) {
        btn.disabled = false;
        errorBox.textContent = err.message;
      }
    });
    const toggle = (button, panel, other) => {
      const open = panel.hidden;
      panel.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
      if (other) { other.panel.hidden = true; other.button.setAttribute("aria-expanded", "false"); }
      if (open) panel.querySelector("button, [tabindex]")?.focus({preventScroll: false});
    };
    const moveBtn = app.querySelector("[data-guest-move]");
    const cancelBtn = app.querySelector("[data-guest-cancel]");
    const movePanel = app.querySelector("#guest-move");
    const cancelPanel = app.querySelector("#guest-cancel");
    moveBtn?.addEventListener("click", () => toggle(moveBtn, movePanel, {button: cancelBtn, panel: cancelPanel}));
    cancelBtn?.addEventListener("click", () => toggle(cancelBtn, cancelPanel, {button: moveBtn, panel: movePanel}));
    app.querySelector("[data-guest-keep]")?.addEventListener("click", () => { cancelPanel.hidden = true; cancelBtn.setAttribute("aria-expanded", "false"); cancelBtn.focus(); });
    app.querySelector("[data-guest-cancel-yes]")?.addEventListener("click", async (event) => {
      event.currentTarget.disabled = true;
      try { await post("/api/public/bookings/cancel", {cancel_token: secret}); manageView(t("guest.cancelledDone")); }
      catch (err) { event.currentTarget.disabled = false; errorBox.textContent = err.message; }
    });
    bindPicker(movePanel, async (slot) => {
      try {
        const moved = await post("/api/public/bookings/reschedule", {class_id: slot.class_id, occurrence_date: slot.occurrence_date, cancel_token: secret});
        history.replaceState(null, "", `/manage#${encodeURIComponent(moved.cancel_token)}`);
        manageView(t("guest.movedDone"));
      } catch (err) { errorBox.textContent = err.message; }
    });
    app.querySelector(".guest-notice")?.focus?.();
  }

  function movePicker(times, current) {
    const options = times.filter((slot) => !(slot.class_id === current.class_id && slot.occurrence_date === current.occurrence_date));
    if (!options.length) return empty("booking.none");
    const days = [];
    options.forEach((slot) => { let day = days.find((d) => d.date === slot.occurrence_date); if (!day) days.push(day = {date: slot.occurrence_date, slots: []}); day.slots.push(slot); });
    days.sort((a, b) => a.date.localeCompare(b.date));
    const strip = days.map((day, index) => `<button type="button" class="day" data-day="${esc(day.date)}" aria-pressed="${index === 0}"><small>${esc(fmt(day.slots[0].starts_at, {weekday: "short"}))}</small><b>${esc(fmt(day.slots[0].starts_at, {day: "numeric"}))}</b><span>${esc(fmt(day.slots[0].starts_at, {month: "short"}))}</span></button>`).join("");
    return `<div class="strip-wrap guest-strip"><div class="day-strip" role="group" aria-label="${esc(t("booking.pickDay"))}">${strip}</div></div><div class="time-grid" role="group" aria-label="${esc(t("booking.pickTime"))}" data-times='${esc(JSON.stringify(days))}'></div><div class="guest-actions"><button class="button magic" type="button" data-guest-confirm disabled>${esc(t("guest.moveHere"))}</button></div>`;
  }

  function bindPicker(panel, onPick) {
    const grid = panel?.querySelector(".time-grid");
    if (!grid) return;
    const days = JSON.parse(grid.dataset.times || "[]");
    let picked = null;
    const confirm = panel.querySelector("[data-guest-confirm]");
    const paint = (date) => {
      const day = days.find((d) => d.date === date) || days[0];
      grid.innerHTML = day.slots.map((slot, i) => `<button type="button" class="time-chip" data-i="${i}" aria-pressed="false"><b>${esc(fmt(slot.starts_at, {hour: "numeric", minute: "2-digit"}))}</b><span class="chip-title">${esc(slot.title)}</span><span class="seats">${esc(t("booking.openCount", {count: slot.remaining}))}</span></button>`).join("");
      grid.querySelectorAll(".time-chip").forEach((chip) => chip.addEventListener("click", () => {
        picked = day.slots[Number(chip.dataset.i)];
        grid.querySelectorAll(".time-chip").forEach((other) => other.setAttribute("aria-pressed", String(other === chip)));
        confirm.disabled = false;
        confirm.textContent = t("guest.moveTo", {when: longWhen(picked.starts_at)});
      }));
    };
    panel.querySelectorAll(".day").forEach((button) => button.addEventListener("click", () => {
      panel.querySelectorAll(".day").forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
      picked = null; confirm.disabled = true; confirm.textContent = t("guest.moveHere");
      paint(button.dataset.day);
    }));
    confirm.addEventListener("click", async () => { if (!picked) return; confirm.disabled = true; await onPick(picked); confirm.disabled = false; });
    if (days.length) paint(days[0].date);
  }

  let timer = null;
  async function claimView() {
    const secret = token();
    if (!secret) return fail();
    loading();
    let offer;
    try { offer = await post("/api/public/waitlist/offer", {token: secret}); }
    catch (err) { return fail(err.status === 404 ? t("waitlist.missing") : err.message); }
    document.title = `${t("guest.claimTitle")} · ${offer.title}`;
    const live = offer.status === "offered";
    app.innerHTML = frame(`
      <p class="eyebrow">${icon("sparkle")}${esc(t("guest.claimEyebrow"))}</p>
      <div class="guest-when">${tile(offer.starts_at)}<div><h1 id="guest-title">${esc(live ? t("guest.claimTitle") : t("guest.claimGone"))}</h1><p class="guest-time">${esc(offer.title)} · ${esc(longWhen(offer.starts_at))}</p></div></div>
      ${live ? `<div class="claim-timer"><span class="claim-clock" aria-hidden="true" data-clock>--:--</span><span class="micro" data-clock-text role="timer" aria-live="off"></span></div>
      <div class="guest-actions"><button class="button magic lg" type="button" data-claim>${icon("check", 2.5)}<span>${esc(t("guest.claim"))}</span></button></div>` : `<p class="guest-status">${icon("clock")}<span>${esc(offer.status === "booked" ? t("waitlist.claimed") : t("waitlist.expired"))}</span></p><a class="button rim" href="/#public-booking">${esc(t("booking.title"))}</a>`}
      <div class="booking-success" id="claim-success" hidden></div>
      <p class="error" id="guest-error" role="alert"></p>`);
    if (!live) return;
    const clock = app.querySelector("[data-clock]");
    const clockText = app.querySelector("[data-clock-text]");
    const until = new Date(offer.expires_at).getTime();
    clearInterval(timer);
    const tick = () => {
      const left = Math.max(0, until - Date.now());
      const hours = Math.floor(left / 3600000), mins = Math.floor((left % 3600000) / 60000), secs = Math.floor((left % 60000) / 1000);
      const pad = (n) => String(n).padStart(2, "0");
      clock.textContent = hours ? `${hours}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
      clockText.textContent = t("guest.heldFor", {minutes: Math.max(1, Math.ceil(left / 60000))});
      if (!left) { clearInterval(timer); claimView(); }
    };
    tick();
    timer = setInterval(tick, 1000);
    app.querySelector("[data-claim]").addEventListener("click", async (event) => {
      event.currentTarget.disabled = true;
      try {
        const made = await post("/api/public/waitlist/claim", {token: secret});
        clearInterval(timer);
        app.querySelector(".claim-timer")?.remove();
        event.currentTarget.closest(".guest-actions").remove();
        const box = app.querySelector("#claim-success");
        box.hidden = false;
        const manage = made.manage_url || `/manage#${encodeURIComponent(made.cancel_token)}`;
        const payLink = Number(made.deposit_due_cents || 0) > 0 && made.payment_url
          ? `<a class="button magic" href="${esc(made.payment_url)}">${icon("card")}<span>${esc(t("booking.payDeposit", {amount: money(made.deposit_due_cents)}))}</span></a>`
          : "";
        box.innerHTML = `<div class="success-mark">${icon("check", 3)}${confetti()}</div><h2>${esc(t("booking.successTitle"))}</h2><p>${esc(t("guest.claimDone"))}</p><div class="guest-actions">${payLink}<a class="button rim" href="${esc(manage)}">${esc(t("guest.manageLink"))}</a></div>`;
        box.querySelector("a").focus();
      } catch (err) {
        event.currentTarget.disabled = false;
        app.querySelector("#guest-error").textContent = err.message;
      }
    });
  }

  function route() {
    if (location.pathname === "/manage") { manageView(); return true; }
    if (location.pathname === "/claim") { claimView(); return true; }
    return false;
  }

  async function waitlistPanel(host) {
    if (!host || !isManager()) return;
    let data;
    try { data = await api("/api/visit-waitlist"); } catch (_) { return; }
    const rows = data.waitlist.filter((row) => ["waiting", "offered"].includes(row.status) || row.offered_at);
    const body = rows.length ? `<ul class="wait-list">${rows.map((row) => `<li><div><b>${esc(row.guest_name)}</b><span class="micro">${esc(row.title)} · ${esc(row.occurrence_date)} ${esc(row.start_time)}</span>${row.status === "offered" ? `<span class="micro">${esc(t("guest.offeredUntil", {when: fmt(row.offer_expires_at, {hour: "numeric", minute: "2-digit"})}))}</span>` : ""}</div>${pill(row.status)}<div class="row-actions">${row.status === "waiting" ? `<button class="button sm" type="button" data-wl-offer="${row.id}">${esc(t("guest.offerNow"))}</button>` : ""}${["waiting", "offered"].includes(row.status) ? `<button class="button sm ghost" type="button" data-wl-remove="${row.id}" aria-label="${esc(t("guest.removeFor", {name: row.guest_name}))}">${esc(t("guest.remove"))}</button>` : ""}</div></li>`).join("")}</ul>` : empty("guest.waitEmpty");
    host.insertAdjacentHTML("beforeend", `<section class="card wait-card" aria-labelledby="wait-title"><div class="card-head"><h2 id="wait-title"><span class="card-icon">${icon("clock")}</span>${esc(t("guest.waitTitle"))}</h2><span class="micro">${esc(data.auto ? t("guest.autoOn", {minutes: data.claim_minutes}) : t("guest.autoOff"))}</span></div>${body}</section>`);
    host.querySelectorAll("[data-wl-offer]").forEach((button) => button.addEventListener("click", async () => {
      try { await post(`/api/visit-waitlist/${button.dataset.wlOffer}/offer`, {}); toast(t("guest.offerSent"), "good"); ctx.render(); }
      catch (err) { toast(err.message, "bad"); }
    }));
    host.querySelectorAll("[data-wl-remove]").forEach((button) => button.addEventListener("click", async () => {
      try { await post(`/api/visit-waitlist/${button.dataset.wlRemove}/remove`, {}); ctx.render(); }
      catch (err) { toast(err.message, "bad"); }
    }));
  }

  return {route, manageView, claimView, waitlistPanel};
}
