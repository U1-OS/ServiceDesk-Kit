/* Setup guide for a new owner: seven short steps from an empty portal to a live booking page. Each step saves on its
   own, can be skipped, and the guide can be reopened from the menu until it is finished. */
import { addIcons } from "./ui.js";

addIcons({
  guide: '<path d="M12 3 4 7v5c0 4.4 3.4 8.4 8 9 4.6-.6 8-4.6 8-9V7z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><circle cx="9" cy="10" r="1.8"/><path d="m4 17 5-4.5 3.5 3 3-2.5L20 17"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  rocket: '<path d="M12 15c-1.5-1.5-2.5-3.5-2-6 1-4 5-6 9-6 0 4-2 8-6 9-.4.1-.7 0-1 0z"/><path d="M9.5 12.5 6 13l-2 3 4 .5M12 15l-.5 3.5-3 2-.5-4"/><circle cx="15" cy="8" r="1.3"/>',
});

const SWATCHES = ["#6d4aff", "#2563eb", "#0ea5e9", "#14b8a6", "#16a34a", "#f59e0b", "#ef4444", "#ec4899"];

export function createOnboarding(ctx) {
  const {api, esc, t, icon, app, shell, state, toast, confetti, go, render, weekdayName, weekOrder, toCents, centsToInput, money, applyBrand} = ctx;
  const put = (path, body) => api(path, {method: "PUT", body: JSON.stringify(body)});
  const post = (path, body = {}) => api(path, {method: "POST", body: JSON.stringify(body)});
  const STEP_ICONS = {business: "home", brand: "image", services: "schedule", hours: "clock", payments: "wallet", booking: "shield", live: "rocket"};
  let current = null;
  const stepName = (id) => ({business: t("onboard.step.business"), brand: t("onboard.step.brand"), services: t("onboard.step.services"), hours: t("onboard.step.hours"),
    payments: t("onboard.step.payments"), booking: t("onboard.step.booking"), live: t("onboard.step.live")})[id] || id;

  async function load() {
    state.onboarding = await api("/api/onboarding");
    return state.onboarding;
  }

  const field = (name, text, value = "", attrs = "") => `<label class="field">${esc(text)}<input class="input" name="${name}" value="${esc(value)}" ${attrs}></label>`;

  function stepBody(id, data) {
    const b = data.business;
    if (id === "business") return `<p class="guide-lead">${esc(t("onboard.businessLead"))}</p><div class="guide-grid">
      ${field("business_name", t("auth.businessName"), b.business_name, 'required minlength="2" maxlength="80" autocomplete="organization"')}
      ${field("tagline", t("onboard.tagline"), b.tagline, 'maxlength="140"')}
      ${field("contact_email", t("onboard.email"), b.contact_email, 'type="email" autocomplete="email"')}
      ${field("contact_phone", t("onboard.phone"), b.contact_phone, 'type="tel" autocomplete="tel"')}
      ${field("contact_address", t("onboard.address"), b.contact_address, 'autocomplete="street-address"')}
      ${field("website", t("onboard.website"), b.website, 'inputmode="url" placeholder="https://"')}</div>`;
    if (id === "brand") {
      const accent = data.brand.accent || state.config.colours?.blue || SWATCHES[0];
      return `<p class="guide-lead">${esc(t("onboard.brandLead"))}</p><div class="brand-step">
        <div class="logo-drop"><img class="logo-preview" alt="" src="${esc(data.brand.logo || state.config.logo || "/static/logo.svg")}" width="96" height="96">
          <label class="button rim file-button">${icon("image")}<span>${esc(t("onboard.uploadLogo"))}</span><input type="file" name="logo_file" accept="image/png,image/jpeg,image/webp" class="visually-hidden"></label>
          <p class="micro">${esc(t("onboard.logoHint"))}</p>${data.brand.logo ? `<button class="button ghost sm" type="button" data-remove-logo>${esc(t("onboard.removeLogo"))}</button>` : ""}<button class="button ghost sm" type="button" data-view="brand">${esc(t("onboard.moreBrand"))}${icon("arrow")}</button></div>
        <fieldset class="swatches"><legend>${esc(t("onboard.colour"))}</legend>${SWATCHES.map((hex) => `<label class="swatch" style="--sw:${hex}"><input type="radio" name="accent" value="${hex}" ${hex === accent ? "checked" : ""}><span class="visually-hidden">${hex}</span></label>`).join("")}<label class="swatch custom"><input type="color" name="accent_custom" value="${esc(accent)}" aria-label="${esc(t("onboard.customColour"))}"></label></fieldset>
        <div class="brand-preview" aria-hidden="true"><div class="bp-bar"><img alt="" src="${esc(data.brand.logo || state.config.logo || "/static/logo.svg")}" width="24" height="24"><b>${esc(b.business_name)}</b></div><p>${esc(b.tagline || "")}</p><span class="bp-button">${esc(t("booking.title"))}</span></div>
      </div><input type="hidden" name="logo" value="">`;
    }
    if (id === "services") {
      const rows = (data.classes || []).map((row) => `<li><b>${esc(row.title)}</b><span class="micro">${esc(weekdayName(row.weekday))} · ${esc(row.start_time)} · ${esc(t("onboard.minutes", {count: row.duration_minutes}))} · ${esc(t("onboard.capacity", {count: row.capacity}))} · ${esc(money(row.price_cents))}</span></li>`).join("");
      const days = weekOrder().map((d) => `<option value="${d}">${esc(weekdayName(d))}</option>`).join("");
      return `<p class="guide-lead">${esc(t("onboard.servicesLead"))}</p>${rows ? `<ul class="guide-list">${rows}</ul>` : `<p class="guide-empty">${icon("schedule")}<span>${esc(t("onboard.servicesNone"))}</span></p>`}
        <div class="guide-grid service-add"><h3>${esc(t("onboard.addService"))}</h3>
        ${field("title", t("onboard.serviceName"), "", 'maxlength="120" placeholder="' + esc(t("onboard.servicePlaceholder")) + '"')}
        <label class="field">${esc(t("onboard.day"))}<select class="input" name="weekday">${days}</select></label>
        ${field("start_time", t("onboard.startTime"), "09:00", 'type="time"')}
        ${field("duration_minutes", t("onboard.duration"), "60", 'type="number" min="10" max="240"')}
        ${field("capacity", t("onboard.places"), "1", 'type="number" min="1" max="100"')}
        ${field("price", t("onboard.price"), "", 'inputmode="decimal" placeholder="0.00"')}
        <button class="button rim" type="button" data-add-service>${icon("plus")}<span>${esc(t("onboard.addThis"))}</span></button></div>`;
    }
    if (id === "hours") {
      const hours = Object.keys(data.hours || {}).length ? data.hours : {0: [["09:00", "17:00"]], 1: [["09:00", "17:00"]], 2: [["09:00", "17:00"]], 3: [["09:00", "17:00"]], 4: [["09:00", "17:00"]]};
      return `<p class="guide-lead">${esc(t("onboard.hoursLead"))}</p><div class="hours-table" role="group" aria-label="${esc(t("onboard.hoursTitle"))}">${weekOrder().map((d) => {
        const span = (hours[d] || hours[String(d)] || [])[0];
        return `<div class="hours-row" data-day="${d}"><label class="toggle"><input type="checkbox" name="open_${d}" ${span ? "checked" : ""}><span>${esc(weekdayName(d))}</span></label><input class="input" type="time" name="from_${d}" value="${esc(span?.[0] || "09:00")}" aria-label="${esc(t("onboard.opens", {day: weekdayName(d)}))}"><span aria-hidden="true">–</span><input class="input" type="time" name="to_${d}" value="${esc(span?.[1] || "17:00")}" aria-label="${esc(t("onboard.closes", {day: weekdayName(d)}))}"></div>`;
      }).join("")}</div>`;
    }
    if (id === "payments") {
      const p = data.payments;
      const chip = (on, yes, no) => `<span class="status-chip ${on ? "on" : "off"}">${icon(on ? "check" : "alert")}${esc(on ? yes : no)}</span>`;
      return `<p class="guide-lead">${esc(t("onboard.paymentsLead"))}</p>
        <div class="chip-row">${chip(p.card, p.test_mode ? t("onboard.cardTest") : t("onboard.cardOn"), t("onboard.cardOff"))}${chip(p.mailer, t("onboard.mailOn"), t("onboard.mailOff"))}</div>
        ${!p.card || !p.mailer ? `<p class="micro">${esc(t("onboard.envHint"))}</p>` : ""}
        <div class="guide-grid"><label class="field wide">${esc(t("onboard.bank"))}<textarea class="textarea" name="bank_details" maxlength="500" placeholder="${esc(t("onboard.bankPlaceholder"))}">${esc(p.bank_details)}</textarea></label>
        ${field("payment_terms_days", t("onboard.terms"), p.payment_terms_days, 'type="number" min="0" max="365"')}</div>`;
    }
    if (id === "booking") {
      const p = data.policy;
      return `<p class="guide-lead">${esc(t("onboard.bookingLead"))}</p><div class="guide-grid">
        <label class="field toggle-field"><span>${esc(t("settings.public"))}</span><input type="checkbox" name="public_enabled" ${p.public_enabled ? "checked" : ""}></label>
        ${field("cancel_window_hours", t("settings.window"), p.cancel_window_hours, 'type="number" min="0" max="1440"')}
        ${field("reminder_hours", t("settings.reminder"), p.reminder_hours, 'type="number" min="0" max="720"')}
        ${field("deposit", t("onboard.deposit"), p.deposit_cents ? centsToInput(p.deposit_cents) : "", 'inputmode="decimal" placeholder="0.00"')}
        <label class="field toggle-field"><span>${esc(t("settings.waitAuto"))}</span><input type="checkbox" name="waitlist_auto" ${p.waitlist_auto !== false ? "checked" : ""}></label>
        ${field("waitlist_claim_minutes", t("settings.waitMinutes"), p.waitlist_claim_minutes || 120, 'type="number" min="10" max="2880"')}
        <label class="field wide">${esc(t("settings.cancelPolicy"))}<textarea class="textarea" name="cancellation_policy" minlength="8" required>${esc(p.cancellation_policy)}</textarea></label></div>`;
    }
    const url = new URL(data.booking_url, location.origin).href;
    return `<p class="guide-lead">${esc(t("onboard.liveLead"))}</p><div class="live-step"><div class="qr-box" data-qr><span class="spinner" aria-hidden="true"></span></div>
      <div class="live-copy"><label class="field">${esc(t("onboard.bookingLink"))}<span class="copy-row"><input class="input mono" readonly value="${esc(url)}" id="booking-link"><button class="button rim" type="button" data-copy>${icon("copy")}<span>${esc(t("onboard.copy"))}</span></button></span></label>
      <a class="button ghost" href="${esc(url)}" target="_blank" rel="noopener">${esc(t("onboard.openPage"))}</a>
      <ul class="live-tips"><li>${icon("check")}<span>${esc(t("onboard.tipLink"))}</span></li><li>${icon("check")}<span>${esc(t("onboard.tipQr"))}</span></li><li>${icon("check")}<span>${esc(t("onboard.tipInstall"))}</span></li></ul></div></div>`;
  }

  async function collect(id, form) {
    const data = new FormData(form);
    if (id === "business") return put("/api/onboarding/business", Object.fromEntries(["business_name", "tagline", "contact_email", "contact_phone", "contact_address", "website"].map((k) => [k, String(data.get(k) || "")])));
    if (id === "brand") {
      const custom = String(data.get("accent_custom") || "");
      const picked = String(data.get("accent") || "");
      const accent = form.dataset.customPicked ? custom : picked || custom;
      const body = {accent};
      if (form.dataset.logo !== undefined) body.logo = form.dataset.logo;
      return put("/api/onboarding/brand", body);
    }
    if (id === "services") return null;
    if (id === "hours") {
      const hours = {};
      for (let d = 0; d < 7; d += 1) if (data.get(`open_${d}`) === "on") hours[d] = [[String(data.get(`from_${d}`)), String(data.get(`to_${d}`))]];
      return put("/api/onboarding/hours", {hours});
    }
    if (id === "payments") return put("/api/onboarding/payments", {bank_details: String(data.get("bank_details") || ""), payment_terms_days: Number(data.get("payment_terms_days") || 7)});
    if (id === "booking") {
      const p = state.onboarding.policy;
      await api("/api/booking-policy", {method: "PUT", body: JSON.stringify({public_enabled: data.get("public_enabled") === "on", cancel_window_hours: Number(data.get("cancel_window_hours") || 0),
        reminder_hours: Number(data.get("reminder_hours") || 0), cancellation_policy: String(data.get("cancellation_policy") || p.cancellation_policy), noshow_policy: p.noshow_policy,
        deposit_cents: toCents(data.get("deposit")), waitlist_auto: data.get("waitlist_auto") === "on", waitlist_claim_minutes: Number(data.get("waitlist_claim_minutes") || 120)})});
      return null;
    }
    return post("/api/onboarding/finish");
  }

  function shrinkLogo(file) {
    return new Promise((resolve, reject) => {
      if (!/^image\/(png|jpeg|webp)$/.test(file.type)) return reject(new Error(t("onboard.logoType")));
      const reader = new FileReader();
      reader.onerror = () => reject(new Error(t("onboard.logoType")));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error(t("onboard.logoType")));
        img.onload = () => {
          const scale = Math.min(1, 512 / Math.max(img.width, img.height));
          const canvas = document.createElement("canvas");
          canvas.width = Math.round(img.width * scale); canvas.height = Math.round(img.height * scale);
          canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
          const url = canvas.toDataURL("image/png");
          resolve(url.length > 500000 ? canvas.toDataURL("image/webp", 0.86) : url);
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  async function view() {
    const [data, classes] = await Promise.all([load(), api("/api/classes")]);
    data.classes = classes.classes;
    const ids = data.steps.map((s) => s.id);
    if (!current || !ids.includes(current)) current = (data.steps.find((s) => !s.done) || data.steps[0]).id;
    const index = ids.indexOf(current);
    const pct = Math.round(100 * data.done / data.total);
    const steps = data.steps.map((s, i) => `<li><button type="button" class="guide-step" data-step="${s.id}" aria-current="${s.id === current ? "step" : "false"}" data-done="${s.done}"><span class="gs-dot">${s.done ? icon("check", 2.5) : `<span>${i + 1}</span>`}</span><span class="gs-text"><b>${esc(stepName(s.id))}</b><small>${esc(s.done ? t("onboard.done") : t("onboard.todo"))}</small></span></button></li>`).join("");
    app.innerHTML = shell(t("onboard.title"), `<div class="guide">
      <aside class="guide-rail"><div class="guide-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${data.total}" aria-valuenow="${data.done}" aria-label="${esc(t("onboard.progress", {done: data.done, total: data.total}))}"><span style="--p:${pct}%"></span></div><p class="micro">${esc(t("onboard.progress", {done: data.done, total: data.total}))}</p><ol class="guide-steps">${steps}</ol></aside>
      <form class="card guide-card" id="guide-form" novalidate data-step="${current}">
        <div class="card-head"><h2><span class="card-icon">${icon(STEP_ICONS[current])}</span><span><small class="micro">${esc(t("onboard.stepOf", {n: index + 1, total: data.total}))}</small> ${esc(stepName(current))}</span></h2></div>
        ${stepBody(current, data)}
        <p class="error" id="guide-error" role="alert"></p>
        <div class="guide-actions">${index > 0 ? `<button class="button rim" type="button" data-back>${icon("back")}<span>${esc(t("booking.back"))}</span></button>` : "<span></span>"}<span class="spacer"></span>${current !== "live" ? `<button class="button ghost" type="button" data-skip>${esc(t("onboard.skip"))}</button>` : ""}<button class="button magic" type="submit">${esc(current === "live" ? t("onboard.finish") : t("onboard.saveNext"))}${icon("arrow")}</button></div>
      </form></div>`);
    const form = app.querySelector("#guide-form");
    const errorBox = form.querySelector("#guide-error");
    const move = (step) => { current = step; view().then(() => app.querySelector("#guide-form h2")?.focus?.()); };
    app.querySelectorAll("[data-step]").forEach((button) => button.addEventListener("click", () => move(button.dataset.step)));
    form.querySelector("[data-back]")?.addEventListener("click", () => move(ids[index - 1]));
    form.querySelector("[data-skip]")?.addEventListener("click", () => move(ids[Math.min(index + 1, ids.length - 1)]));
    form.querySelector("h2").tabIndex = -1;
    if (current === "brand") {
      const preview = () => {
        const custom = form.querySelector('[name="accent_custom"]').value;
        const accent = form.dataset.customPicked ? custom : (form.querySelector('[name="accent"]:checked')?.value || custom);
        form.querySelector(".brand-preview").style.setProperty("--bp", accent);
      };
      form.querySelectorAll('[name="accent"]').forEach((r) => r.addEventListener("change", () => { delete form.dataset.customPicked; preview(); }));
      form.querySelector('[name="accent_custom"]').addEventListener("input", () => { form.dataset.customPicked = "1"; form.querySelectorAll('[name="accent"]').forEach((r) => { r.checked = false; }); preview(); });
      form.querySelector('[name="logo_file"]').addEventListener("change", async (event) => {
        const file = event.target.files?.[0];
        if (!file) return;
        try {
          const url = await shrinkLogo(file);
          form.dataset.logo = url;
          form.querySelectorAll(".logo-preview, .bp-bar img").forEach((img) => { img.src = url; });
          errorBox.textContent = "";
        } catch (err) { errorBox.textContent = err.message; }
      });
      form.querySelector("[data-remove-logo]")?.addEventListener("click", () => { form.dataset.logo = ""; form.querySelectorAll(".logo-preview, .bp-bar img").forEach((img) => { img.src = "/static/logo.svg"; }); });
      preview();
    }
    if (current === "services") {
      form.querySelector("[data-add-service]").addEventListener("click", async () => {
        const data = new FormData(form);
        const title = String(data.get("title") || "").trim();
        if (title.length < 2) { errorBox.textContent = t("onboard.serviceNeedName"); form.querySelector('[name="title"]').focus(); return; }
        try {
          await post("/api/classes", {title, level: "", weekday: Number(data.get("weekday")), start_time: String(data.get("start_time") || "09:00"), duration_minutes: Number(data.get("duration_minutes") || 60), capacity: Number(data.get("capacity") || 1), price_cents: toCents(data.get("price"))});
          toast(t("onboard.serviceAdded"), "good");
          view();
        } catch (err) { errorBox.textContent = err.message; }
      });
    }
    if (current === "live") {
      fetch("/api/onboarding/qr", {credentials: "same-origin"}).then((r) => r.ok ? r.text() : "").then((svg) => { const box = form.querySelector("[data-qr]"); if (box && svg.startsWith("<svg")) box.innerHTML = svg; });
      form.querySelector("[data-copy]").addEventListener("click", async () => {
        const input = form.querySelector("#booking-link");
        try { await navigator.clipboard.writeText(input.value); } catch (_) { input.select(); document.execCommand?.("copy"); }
        toast(t("onboard.copied"), "good");
      });
    }
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const bad = [...form.querySelectorAll(".input, .textarea")].find((input) => !input.checkValidity());
      if (bad) { bad.reportValidity(); return; }
      const submit = form.querySelector('[type="submit"]');
      submit.disabled = true;
      try {
        await collect(current, form);
        if (current === "business" || current === "brand") { state.config = await api("/api/public-config"); applyBrand(); }
        if (current === "live") {
          document.body.insertAdjacentHTML("beforeend", `<div class="confetti-host" aria-hidden="true">${confetti()}</div>`);
          toast(t("onboard.allSet"), "good");
          state.onboarding = await load();
          go("home");
          return;
        }
        move(ids[Math.min(index + 1, ids.length - 1)]);
      } catch (err) { submit.disabled = false; errorBox.textContent = err.message; }
    });
  }

  function homeCard() {
    const data = state.onboarding;
    if (!data || data.finished) return "";
    const next = data.steps.find((s) => !s.done);
    const pct = Math.round(100 * data.done / data.total);
    return `<section class="card guide-teaser" aria-labelledby="guide-teaser-title"><div class="gt-ring" style="--p:${pct}" aria-hidden="true"><span>${pct}%</span></div><div><h2 id="guide-teaser-title">${esc(t("onboard.teaserTitle"))}</h2><p class="micro">${esc(t("onboard.progress", {done: data.done, total: data.total}))}${next ? ` · ${esc(t("onboard.nextUp", {step: stepName(next.id)}))}` : ""}</p></div><button class="button magic" type="button" data-view="guide">${esc(t("onboard.continue"))}${icon("arrow")}</button></section>`;
  }

  return {view, load, homeCard};
}
