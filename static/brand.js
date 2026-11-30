/* Brand kit, profile photos and the books views: getting paid (reminders + statements), expenses, bank, GST & profit.
   Borrows helpers from app.js the same way demand.js does. */
import { addIcons } from "./ui.js";

addIcons({
  brand: '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.1 0 1.8-.8 1.8-1.7 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-.9.8-1.7 1.7-1.7h2.1a3.9 3.9 0 0 0 3.9-3.9C20.5 6.8 16.7 3.5 12 3.5z"/><circle cx="7.5" cy="11.5" r="1"/><circle cx="10" cy="7.5" r="1"/><circle cx="14.5" cy="7.5" r="1"/>',
  chasing: '<path d="M4 6.5h16v11H4z"/><path d="m4 7 8 6 8-6"/><path d="M18 3.5v3M16.5 5h3"/>',
  expenses: '<path d="M6 3.5h12v17l-3-2-3 2-3-2-3 2z"/><path d="M9.5 9.5c0-1 1-1.6 2.5-1.6s2.5.6 2.5 1.6-1 1.4-2.5 1.6-2.5.7-2.5 1.7 1 1.6 2.5 1.6 2.5-.6 2.5-1.6M12 6.8v1.1M12 14.4v1.1"/>',
  bank: '<path d="M3.5 9.5 12 4l8.5 5.5"/><path d="M5.5 10v7M9.8 10v7M14.2 10v7M18.5 10v7M3.5 20h17"/>',
  tax: '<rect x="4.5" y="3.5" width="15" height="17" rx="2.5"/><path d="M8 8h8M8 12h3M13 12h3M8 16h3M13 16h3"/>',
  statement: '<path d="M7 3.5h7l4 4v13H7z"/><path d="M14 3.5v4h4M10 12h5M10 15.5h5"/>',
  camera: '<path d="M4 8.5h3.2L9 6h6l1.8 2.5H20v10H4z"/><circle cx="12" cy="13" r="3.2"/>',
  upload: '<path d="M12 15.5V4.5M7.5 9 12 4.5 16.5 9"/><path d="M4.5 15v4.5h15V15"/>',
  trash: '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
  wand: '<path d="m4 20 11-11M14 4l1 2 2 1-2 1-1 2-1-2-2-1 2-1zM19 11l.6 1.4L21 13l-1.4.6L19 15l-.6-1.4L17 13l1.4-.6z"/>',
});

export function createBrandKit(ctx) {
  const {api, shell, esc, t, money, cash, pill, empty, icon, formatDay, state, render, app, toast, initials, label} = ctx;
  const role = () => state.session?.user?.role;
  const manager = () => ["owner", "manager"].includes(role());
  const photos = {photos: {}, people: {}, loaded: false};
  const PRESETS = ["#6d4aff", "#2563eb", "#0ea5b7", "#16a36a", "#d97a1e", "#e11d48", "#111827", "#7c3aed"];
  const toCents = (value) => Math.round((Number(String(value ?? "").replace(/,/g, "")) || 0) * 100);
  const fullName = (p) => `${p?.first_name || ""} ${p?.last_name || ""}`.trim();
  const day = (d) => d.toISOString().slice(0, 10);

  if (!document.querySelector('link[href="/static/brand.css"]')) {
    document.head.insertAdjacentHTML("beforeend", '<link rel="stylesheet" href="/static/brand.css">');
  }

  async function send(path, body, type, method = "PUT") {
    const response = await fetch(path, {method, body, credentials: "same-origin",
      headers: {"Content-Type": type || "application/octet-stream", "Accept": "application/json", ...(state.session?.csrf_token ? {"X-CSRF-Token": state.session.csrf_token} : {})}});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || t("brandkit.err.upload"));
    return data;
  }
  const post = (path, body = {}) => api(path, {method: "POST", body: JSON.stringify(body)});

  /* ---------- profile photos everywhere ---------- */
  function face(uid, size = "sm", first = "", last = "") {
    const person = photos.people[String(uid)] || {};
    const text = initials(first || person.first_name || "", last || person.last_name || "");
    return `<span class="avatar ${size}" data-uid="${Number(uid) || ""}" data-tone="${(Number(uid) || 0) % 6}">${esc(text || "•")}</span>`;
  }
  function hydrate(root = document) {
    root.querySelectorAll(".avatar[data-uid]").forEach((node) => {
      const found = photos.photos[node.dataset.uid];
      const current = node.querySelector("img");
      if (!found) { current?.remove(); return; }
      if (current && current.dataset.src === found.webp) return;
      current?.remove();
      const img = document.createElement("img");
      img.alt = ""; img.decoding = "async"; img.loading = "lazy"; img.dataset.src = found.webp;
      img.src = found.webp;
      img.addEventListener("error", () => { if (img.src.indexOf(found.jpg) < 0) img.src = found.jpg; else img.remove(); }, {once: false});
      node.appendChild(img);
    });
  }
  let observer = null;
  async function ready(force = false) {
    if (!state.session || state.session.next && state.session.next !== "ready") return;
    if (photos.loaded && !force) { addMenuItem(); hydrate(); return; }
    try {
      const data = await api("/api/avatars");
      photos.photos = data.avatars || {};
      photos.people = data.people || {};
    } catch (_) { photos.photos = {}; }
    photos.loaded = true;
    if (!observer) {
      observer = new MutationObserver(() => hydrate());
      observer.observe(document.body, {childList: true, subtree: true});
    }
    addMenuItem();
    hydrate();
  }
  function reset() { photos.loaded = false; photos.photos = {}; photos.people = {}; }
  function addMenuItem() {
    const menu = document.querySelector("#account-menu");
    const known = menu?.querySelector("[data-photo-menu]");
    if (known) { known.innerHTML = `${icon("camera")}<span>${esc(t("brandkit.photo.menu"))}</span>`; return; }
    if (!menu) return;
    const button = document.createElement("button");
    button.type = "button"; button.className = "menu-item"; button.dataset.photoMenu = "";
    button.innerHTML = `${icon("camera")}<span>${esc(t("brandkit.photo.menu"))}</span>`;
    button.addEventListener("click", () => { document.querySelector("#account-menu").hidden = true; photoDialog(null); });
    menu.insertBefore(button, menu.querySelector("#account-theme"));
  }

  /** Pick, drag, zoom and save a square photo. The browser crops to 512px (HEIC from iPhones works too); the server
      re-encodes it, strips EXIF and GPS, and stores a small WebP plus a JPEG fallback. */
  function photoDialog(target) {
    const who = target ? fullName(target) : fullName(state.session.user);
    const uid = target ? target.id : state.session.user.id;
    const has = Boolean(photos.photos[String(uid)]);
    const dialog = document.createElement("dialog");
    dialog.className = "crop-dialog";
    dialog.innerHTML = `<form method="dialog"><h2>${esc(target ? t("brandkit.photo.titleFor", {name: who}) : t("brandkit.photo.title"))}</h2>
      <div class="crop-stage"><canvas width="512" height="512" aria-label="${esc(t("brandkit.photo.stage"))}"></canvas><p class="crop-hint">${icon("camera")}<br>${esc(t("brandkit.photo.hint"))}</p></div>
      <label class="field">${esc(t("brandkit.photo.zoom"))}<input class="crop-zoom" type="range" min="1" max="4" step="0.01" value="1" disabled></label>
      <p class="micro">${esc(t("brandkit.photo.privacy"))}</p>
      <p class="error" role="alert"></p>
      <div class="row-actions"><span class="button secondary crop-pick">${icon("upload")}${esc(t("brandkit.photo.choose"))}<input type="file" accept="image/*" aria-label="${esc(t("brandkit.photo.choose"))}"></span>
      <button class="button" type="submit" value="save" disabled>${esc(t("common.save"))}</button>
      ${has ? `<button class="button ghost" type="button" data-remove>${icon("trash")}${esc(t("brandkit.photo.remove"))}</button>` : ""}
      <button class="button ghost" type="button" data-close>${esc(t("common.cancel"))}</button></div></form>`;
    document.body.appendChild(dialog);
    const canvas = dialog.querySelector("canvas");
    const pen = canvas.getContext("2d");
    const zoom = dialog.querySelector(".crop-zoom");
    const save = dialog.querySelector('[value="save"]');
    const error = dialog.querySelector(".error");
    let image = null, scale = 1, base = 1, ox = 0, oy = 0, drag = null;
    const close = () => { dialog.close(); dialog.remove(); };
    const draw = () => {
      if (!image) return;
      pen.fillStyle = "#fff"; pen.fillRect(0, 0, 512, 512);
      const w = image.width * base * scale, h = image.height * base * scale;
      ox = Math.min(0, Math.max(512 - w, ox)); oy = Math.min(0, Math.max(512 - h, oy));
      pen.drawImage(image, ox, oy, w, h);
    };
    const load = async (file) => {
      error.textContent = "";
      if (!file || !/^image\//.test(file.type || "image/")) { error.textContent = t("brandkit.err.image"); return; }
      if (file.size > 25 * 1024 * 1024) { error.textContent = t("brandkit.err.tooBig", {mb: 25}); return; }
      try { image = await createImageBitmap(file, {imageOrientation: "from-image"}); }
      catch (_) { error.textContent = t("brandkit.err.image"); return; }
      base = 512 / Math.min(image.width, image.height); scale = 1;
      ox = (512 - image.width * base) / 2; oy = (512 - image.height * base) / 2;
      zoom.disabled = false; zoom.value = "1"; save.disabled = false;
      dialog.querySelector(".crop-hint")?.remove();
      draw();
    };
    dialog.querySelector('input[type="file"]').addEventListener("change", (event) => load(event.target.files[0]));
    const stage = dialog.querySelector(".crop-stage");
    stage.addEventListener("dragover", (event) => event.preventDefault());
    stage.addEventListener("drop", (event) => { event.preventDefault(); load(event.dataTransfer.files[0]); });
    const ratio = () => 512 / canvas.getBoundingClientRect().width;
    canvas.addEventListener("pointerdown", (event) => { if (!image) return; drag = {x: event.clientX, y: event.clientY, ox, oy}; canvas.setPointerCapture(event.pointerId); });
    canvas.addEventListener("pointermove", (event) => { if (!drag) return; ox = drag.ox + (event.clientX - drag.x) * ratio(); oy = drag.oy + (event.clientY - drag.y) * ratio(); draw(); });
    canvas.addEventListener("pointerup", () => { drag = null; });
    zoom.addEventListener("input", () => {
      const next = Number(zoom.value);
      const cx = (256 - ox) / scale, cy = (256 - oy) / scale;
      scale = next; ox = 256 - cx * scale; oy = 256 - cy * scale; draw();
    });
    dialog.querySelector("[data-close]").addEventListener("click", close);
    dialog.querySelector("[data-remove]")?.addEventListener("click", async () => {
      try { await api(target ? `/api/users/${uid}/avatar` : "/api/me/avatar", {method: "DELETE"}); await ready(true); toast(t("brandkit.photo.removed"), "good"); close(); }
      catch (err) { error.textContent = err.message; }
    });
    dialog.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!image) return;
      save.disabled = true;
      try {
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
        await send(target ? `/api/users/${uid}/avatar` : "/api/me/avatar", blob, "image/jpeg");
        await ready(true);
        toast(t("brandkit.photo.saved"), "good");
        close();
        if (state.view === "brand") render();
      } catch (err) { error.textContent = err.message; save.disabled = false; }
    });
    dialog.showModal();
  }

  /* ---------- brand kit ---------- */
  function previewHtml(kit, tab) {
    const pal = kit.palette;
    const vars = `--pv:${pal.primary};--pv-on:${pal.on_primary};--pv-ink:${pal.primary_text};--pv-dark:${pal.primary_on_dark};--pv2:${pal.secondary}`;
    const name = kit.business_name || "—";
    const ini = initials(...name.split(/\s+/));
    const logo = kit.logo_preview;
    const mark = logo ? `<img src="${esc(logo)}" alt="">` : `<span class="pv-mark">${esc(ini)}</span>`;
    const taxLine = kit.tax_id ? `${kit.tax_id_label || ""} ${kit.tax_id}`.trim() : "";
    const contact = [kit.address, kit.phone, kit.email, kit.website].filter(Boolean).join(" · ");
    if (tab === "email") {
      return `<div class="pv-mail" style="${vars}"><div class="pv-brand" style="margin-bottom:12px;color:#0b0d17">${logo ? mark : `<span class="pv-mark">${esc(ini)}</span>`}<span class="pv-name">${esc(name)}</span></div>
        <div class="pv-card"><h4>${esc(t("brandkit.preview.emailHeading"))}</h4><p>${esc(t("brandkit.preview.emailBody", {business: name}))}</p><span class="pv-pay">${esc(t("brandkit.preview.payNow"))} →</span>
        ${kit.signature ? `<div class="pv-sign">${esc(kit.signature)}</div>` : ""}</div>
        <div class="pv-mfoot">${esc([kit.legal_name || name, taxLine].filter(Boolean).join(" · "))}${contact ? "\n" + esc(contact) : ""}${kit.footer ? "\n" + esc(kit.footer) : ""}</div></div>`;
    }
    if (tab === "share") {
      return `<div class="pv-og" style="${vars}"><span class="pv-tile">${logo ? `<img src="${esc(logo)}" alt="">` : esc(ini)}</span><div><b>${esc(name)}</b><span>${esc(kit.tagline || "")}</span></div></div>
        <div class="pv-icons" style="margin-top:14px"><img src="/brand/icon-180.png?v=${esc(kit.version)}" width="60" height="60" alt="${esc(t("brandkit.preview.appIcon"))}"><img src="/brand/icon-64.png?v=${esc(kit.version)}" width="32" height="32" alt="${esc(t("brandkit.preview.favicon"))}"><small class="micro">${esc(t("brandkit.preview.iconsNote"))}</small></div>`;
    }
    if (tab === "portal") {
      const dark = kit.dark_preview || logo;
      return `<div class="pv-portal" style="${vars}"><div class="pv-top">${dark ? `<img src="${esc(dark)}" alt="">` : `<span class="pv-mark">${esc(ini)}</span>`}<b>${esc(name)}</b></div>
        <div class="pv-body"><b style="font-size:18px">${esc(t("brandkit.preview.portalHeading"))}</b><span style="color:#a1a6bd">${esc(kit.tagline || "")}</span><span class="pv-btn">${esc(t("brandkit.preview.book"))}</span><span class="pv-link">${esc(t("brandkit.preview.link"))}</span></div></div>`;
    }
    return `<div class="pv-paper ${esc(kit.layout)}" style="${vars}"><div class="pv-head"><div class="pv-brand">${mark}<div><div class="pv-name">${esc(kit.legal_name || name)}</div>${taxLine ? `<small>${esc(taxLine)}</small>` : ""}${kit.address ? `<small>${esc(kit.address)}</small>` : ""}</div></div>
      <div><h3>${esc(t("brandkit.preview.invoice"))}</h3><small style="text-align:right">INV-0042</small></div></div>
      <div class="pv-due"><span>${esc(t("brandkit.preview.amountDue"))}</span><span>${esc(money(16500))}</span></div>
      <div class="pv-row"><span>${esc(t("brandkit.preview.line1"))}</span><span>${esc(money(12000))}</span></div><div class="pv-row"><span>${esc(t("brandkit.preview.line2"))}</span><span>${esc(money(4500))}</span></div>
      <span class="pv-pay">${esc(t("brandkit.preview.payNow"))}</span><div class="pv-foot">${esc(kit.footer || t("brandkit.preview.thanks"))}${contact ? "\n" + esc(contact) : ""}</div></div>`;
  }

  function palette(primary) {
    const hex = /^#[0-9a-f]{6}$/i.test(primary) ? primary : "#6d4aff";
    const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    const lum = (c) => { const v = c.map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
    const toHex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
    const white = [255, 255, 255], ink = [11, 13, 23], dark = [7, 8, 15];
    const on = contrast(rgb, white) >= contrast(rgb, ink) ? white : ink;
    const readable = (bg, toward) => { let k = 0, c = rgb; while (contrast(c, bg) < 4.5 && k < 1) { k += 0.05; c = mix(rgb, toward, k); } return c; };
    const text = readable(white, [0, 0, 0]);
    return {primary: hex, on_primary: toHex(on), primary_text: toHex(text), primary_on_dark: toHex(readable(dark, white)),
      contrast_button: Math.round(contrast(rgb, on) * 10) / 10, contrast_on_white: Math.round(contrast(text, white) * 10) / 10};
  }

  async function brandView() {
    const [kit, people] = await Promise.all([api("/api/brand"), api("/api/people/photos")]);
    let tab = "invoice";
    const slot = (name, title, hint, cls) => {
      const item = kit.slots[name];
      return `<label class="bk-drop ${cls}" data-slot="${name}">${item.url ? `<img src="${esc(item.url)}" alt="">` : icon(name === "icon" ? "sparkle" : "upload")}
        <b>${esc(title)}</b><small>${esc(hint)}</small><input type="file" accept="image/png,image/jpeg,image/webp${name === "icon" ? "" : ",image/svg+xml"}" aria-label="${esc(title)}">
        ${item.url ? `<button type="button" class="bk-x" data-drop="${name}" aria-label="${esc(t("brandkit.logo.remove"))}">${icon("trash")}</button>` : ""}</label>`;
    };
    const layouts = [
      ["modern", t("brandkit.layout.modern")],
      ["classic", t("brandkit.layout.classic")],
      ["bold", t("brandkit.layout.bold")],
      ["minimal", t("brandkit.layout.minimal")],
      ["editorial", t("brandkit.layout.editorial")],
      ["compact", t("brandkit.layout.compact")],
    ]
      .map(([id, name]) => `<label><input type="radio" name="layout" value="${id}" ${kit.layout === id ? "checked" : ""}><span class="bk-mini ${id}" style="--bk:${esc(kit.palette.primary)}"><i style="top:34px"></i><i style="top:46px;right:40%"></i></span>${esc(name)}</label>`).join("");
    const field = (name, text, value, extra = "") => `<label class="field">${esc(text)}<input class="input" name="${name}" value="${esc(value || "")}" ${extra}></label>`;
    const peopleRows = people.people.map((p) => `<div class="ph-row">${face(p.id, "md", p.first_name, p.last_name)}<span class="meta"><b>${esc(fullName(p) || p.email)}</b><small>${esc(p.role === "family" ? label("family") : t("role." + p.role))}</small></span><button class="button ghost" type="button" data-photo-for="${p.id}" aria-label="${esc(t("brandkit.photo.titleFor", {name: fullName(p)}))}">${icon("camera")}</button></div>`).join("");
    app.innerHTML = shell(t("nav.brand"), `<div class="bk-layout"><form id="brand-form" class="panel" novalidate>
      <h2>${esc(t("brandkit.section.logos"))}</h2><p class="micro">${esc(t("brandkit.logo.help"))}</p>
      <div class="bk-logos">${slot("light", t("brandkit.logo.light"), t("brandkit.logo.lightHint"), "light")}${slot("dark", t("brandkit.logo.dark"), t("brandkit.logo.darkHint"), "dark")}${slot("icon", t("brandkit.logo.icon"), t("brandkit.logo.iconHint"), "")}</div>
      <h2>${esc(t("brandkit.section.colours"))}</h2>
      <div class="bk-colours"><label class="field">${esc(t("brandkit.colour.primary"))}<span class="colour-field"><input type="color" name="primary_pick" value="${esc(kit.palette.primary)}" aria-label="${esc(t("brandkit.colour.primary"))}"><input class="input" name="primary" value="${esc(kit.palette.primary)}" pattern="#[0-9a-fA-F]{6}" maxlength="7" spellcheck="false"></span></label>
      <label class="field">${esc(t("brandkit.colour.secondary"))}<span class="colour-field"><input type="color" name="secondary_pick" value="${esc(kit.palette.secondary)}" aria-label="${esc(t("brandkit.colour.secondary"))}"><input class="input" name="secondary" value="${esc(kit.palette.secondary)}" pattern="#[0-9a-fA-F]{6}" maxlength="7" spellcheck="false"></span></label></div>
      <div class="bk-swatches" aria-label="${esc(t("brandkit.colour.presets"))}">${PRESETS.map((c) => `<button type="button" data-swatch="${c}" style="background:${c}" aria-label="${c}"></button>`).join("")}</div>
      <div class="bk-contrast" id="bk-contrast" aria-live="polite"></div>
      <h2>${esc(t("brandkit.section.layout"))}</h2><div class="bk-layouts">${layouts}</div>
      <h2>${esc(t("brandkit.section.details"))}</h2>
      <div class="d-form" style="border:0;margin:0;padding:0">${field("business_name", t("brandkit.field.name"), kit.business_name, 'required maxlength="120"')}${field("legal_name", t("brandkit.field.legal"), kit.legal_name, 'maxlength="160"')}
      ${field("tax_id", kit.tax_id_label || t("brandkit.field.taxId"), kit.tax_id, 'maxlength="40" inputmode="numeric"')}${field("tagline", t("brandkit.field.tagline"), kit.tagline, 'maxlength="160"')}
      ${field("email", t("brandkit.field.email"), kit.contact.email, 'type="email" maxlength="254"')}${field("phone", t("brandkit.field.phone"), kit.contact.phone, 'type="tel" maxlength="40"')}
      ${field("website", t("brandkit.field.website"), kit.contact.website, 'maxlength="200" inputmode="url"')}<label class="field d-span">${esc(t("brandkit.field.address"))}<input class="input" name="address" value="${esc(kit.address || "")}" maxlength="300" autocomplete="street-address"></label></div>
      <h2>${esc(t("brandkit.section.words"))}</h2>
      <label class="field">${esc(t("brandkit.field.footer"))}<textarea class="textarea" name="footer" maxlength="400" rows="2">${esc(kit.footer || "")}</textarea></label>
      <label class="field">${esc(t("brandkit.field.signature"))}<textarea class="textarea" name="signature" maxlength="600" rows="3" placeholder="${esc(t("brandkit.field.signatureHint"))}">${esc(kit.signature || "")}</textarea></label>
      <div class="d-actions"><button class="button" type="submit">${esc(t("brandkit.save"))}</button><span class="micro">${esc(t("brandkit.everywhere"))}</span></div><p class="error" id="brand-error" role="alert"></p>
      <h2>${esc(t("brandkit.section.photos"))}</h2><p class="micro">${esc(t("brandkit.photo.teamHelp"))}</p><div class="ph-list">${peopleRows}</div>
    </form>
    <aside class="bk-preview" aria-label="${esc(t("brandkit.preview.label"))}"><div class="bk-tabs" role="tablist">${[["invoice", t("brandkit.preview.tabInvoice")], ["email", t("brandkit.preview.tabEmail")], ["portal", t("brandkit.preview.tabPortal")], ["share", t("brandkit.preview.tabShare")]].map(([id, name]) => `<button type="button" role="tab" data-tab="${id}" aria-selected="${id === tab}">${esc(name)}</button>`).join("")}</div>
      <div class="bk-stage" id="bk-stage"></div><p class="micro">${esc(t("brandkit.preview.live"))}</p></aside></div>`);
    const form = app.querySelector("#brand-form");
    const current = () => {
      const data = Object.fromEntries(new FormData(form));
      const pal = palette(data.primary);
      return {...kit, ...data, palette: {...pal, secondary: /^#[0-9a-f]{6}$/i.test(data.secondary) ? data.secondary : kit.palette.secondary},
        logo_preview: kit.slots.light.url || "", dark_preview: kit.slots.dark.url || kit.slots.light.url || "", tax_id_label: kit.tax_id_label};
    };
    const paint = () => {
      const now = current();
      app.querySelector("#bk-stage").innerHTML = previewHtml(now, tab);
      const pal = now.palette;
      const okButton = pal.contrast_button >= 4.5, okText = pal.contrast_on_white >= 4.5;
      app.querySelector("#bk-contrast").innerHTML = `<span class="bk-badge ${okButton ? "" : "bad"}">${icon(okButton ? "check" : "alert")}${esc(t("brandkit.colour.buttons", {ratio: pal.contrast_button}))}</span><span class="bk-badge">${icon("check")}${esc(t("brandkit.colour.text", {ratio: pal.contrast_on_white}))}</span>${pal.primary_text.toLowerCase() !== pal.primary.toLowerCase() ? `<span class="micro">${esc(t("brandkit.colour.adjusted", {colour: pal.primary_text}))}</span>` : ""}`;
      app.querySelectorAll(".bk-mini").forEach((node) => node.style.setProperty("--bk", pal.primary));
    };
    const syncPick = (name) => {
      const text = form.querySelector(`[name="${name}"]`), pick = form.querySelector(`[name="${name}_pick"]`);
      pick.addEventListener("input", () => { text.value = pick.value; paint(); });
      text.addEventListener("input", () => { if (/^#[0-9a-f]{6}$/i.test(text.value)) pick.value = text.value; paint(); });
    };
    syncPick("primary"); syncPick("secondary");
    form.addEventListener("input", paint);
    app.querySelectorAll("[data-swatch]").forEach((b) => b.addEventListener("click", () => { form.primary.value = b.dataset.swatch; form.primary_pick.value = b.dataset.swatch; paint(); }));
    app.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => { tab = b.dataset.tab; app.querySelectorAll("[data-tab]").forEach((o) => o.setAttribute("aria-selected", String(o === b))); paint(); }));
    paint();
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      const body = {business_name: data.business_name, tagline: data.tagline, legal_name: data.legal_name, tax_id: data.tax_id, address: data.address,
        email: data.email, phone: data.phone, website: data.website, footer: data.footer, signature: data.signature,
        primary: data.primary, secondary: data.secondary || "", layout: data.layout || "modern"};
      try {
        await api("/api/brand", {method: "PUT", body: JSON.stringify(body)});
        await refreshConfig();
        toast(t("brandkit.saved"), "good");
        render();
      } catch (err) { app.querySelector("#brand-error").textContent = err.message; }
    });
    app.querySelectorAll(".bk-drop input").forEach((input) => input.addEventListener("change", () => uploadLogo(input.closest(".bk-drop").dataset.slot, input.files[0])));
    app.querySelectorAll(".bk-drop").forEach((zone) => {
      zone.addEventListener("dragover", (event) => { event.preventDefault(); zone.classList.add("over"); });
      zone.addEventListener("dragleave", () => zone.classList.remove("over"));
      zone.addEventListener("drop", (event) => { event.preventDefault(); zone.classList.remove("over"); uploadLogo(zone.dataset.slot, event.dataTransfer.files[0]); });
    });
    app.querySelectorAll("[data-drop]").forEach((b) => b.addEventListener("click", async (event) => {
      event.preventDefault(); event.stopPropagation();
      await api(`/api/brand/logo/${b.dataset.drop}`, {method: "DELETE"}); await refreshConfig(); render();
    }));
    app.querySelectorAll("[data-photo-for]").forEach((b) => b.addEventListener("click", () => photoDialog(people.people.find((p) => String(p.id) === b.dataset.photoFor))));
  }

  /** SVG logos are sanitised on the server; the browser also draws a PNG twin for email clients and the share card. */
  async function uploadLogo(slot, file) {
    if (!file) return;
    try {
      const svg = file.type === "image/svg+xml" || /\.svg$/i.test(file.name);
      await send(`/api/brand/logo/${slot}`, file, svg ? "image/svg+xml" : (file.type || "application/octet-stream"));
      if (svg) {
        const png = await rasterise(file).catch(() => null);
        if (png) await send(`/api/brand/logo/${slot}/raster`, png, "image/png");
      }
      await refreshConfig();
      toast(t("brandkit.logo.saved"), "good");
      render();
    } catch (err) { toast(err.message, "bad"); }
  }
  async function rasterise(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; img.src = url; });
      const w = img.naturalWidth || 600, h = img.naturalHeight || 300;
      const k = Math.min(1200 / w, 600 / h, 4);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(w * k)); canvas.height = Math.max(1, Math.round(h * k));
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      return await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    } finally { URL.revokeObjectURL(url); }
  }
  async function refreshConfig() {
    const fresh = await api("/api/public-config");
    Object.assign(state.config, fresh);
    ctx.applyBrand();
  }

  /* ---------- getting paid: reminders + statements ---------- */
  async function chasingView() {
    const [schedule, list] = await Promise.all([api("/api/books/reminders"), api("/api/statements")]);
    const when = (days) => days < 0 ? "before" : days === 0 ? "on" : "after";
    const stageRow = (stage, index) => `<div class="bk-stage-row" data-stage="${index}"><select class="input" name="when" aria-label="${esc(t("books.rem.when"))}"><option value="before" ${when(stage.days) === "before" ? "selected" : ""}>${esc(t("books.rem.before"))}</option><option value="on" ${when(stage.days) === "on" ? "selected" : ""}>${esc(t("books.rem.onDue"))}</option><option value="after" ${when(stage.days) === "after" ? "selected" : ""}>${esc(t("books.rem.after"))}</option></select>
      <input class="input" name="days" type="number" min="1" max="180" value="${Math.abs(stage.days) || 1}" aria-label="${esc(t("books.rem.days"))}" ${stage.days === 0 ? "disabled" : ""}>
      <input class="input note" name="note" maxlength="400" value="${esc(stage.note || "")}" placeholder="${esc(t("books.rem.notePlaceholder"))}" aria-label="${esc(t("books.rem.note"))}">
      <button class="button ghost" type="button" data-drop-stage="${index}" aria-label="${esc(t("books.rem.removeStage"))}">${icon("trash")}</button></div>`;
    let stages = schedule.stages.length ? schedule.stages : [{days: -3, note: ""}, {days: 1, note: ""}, {days: 7, note: ""}];
    const owing = list.clients.filter((c) => c.owing_cents > 0);
    const total = owing.reduce((sum, c) => sum + c.owing_cents, 0);
    const overdue = owing.reduce((sum, c) => sum + c.overdue_cents, 0);
    const rows = list.clients.map((c) => `<tr data-row-text="${esc(`${fullName(c)} ${c.email}`.toLowerCase())}"><td data-sort="${esc(fullName(c))}"><span class="who">${face(c.id, "sm", c.first_name, c.last_name)}<span><strong>${esc(fullName(c) || c.email)}</strong><span class="micro">${esc(c.email)}</span></span></span></td>
      <td class="num" data-sort="${c.owing_cents}">${cash(c.owing_cents)}</td><td class="num" data-sort="${c.overdue_cents}">${c.overdue_cents ? `<span class="warn">${esc(money(c.overdue_cents))}</span>` : "—"}</td>
      <td>${c.last_sent ? esc(formatDay(String(c.last_sent).slice(0, 10))) : "—"}</td>
      <td class="row-actions"><a class="button ghost" target="_blank" rel="noopener" href="/statements/${c.id}/print?type=outstanding">${icon("statement")}${esc(t("books.st.outstanding"))}</a><a class="button ghost" target="_blank" rel="noopener" href="/statements/${c.id}/print?type=activity">${esc(t("books.st.activity"))}</a>${c.owing_cents > 0 ? `<button class="button secondary" type="button" data-send-statement="${c.id}">${esc(t("books.st.send"))}</button>` : ""}</td></tr>`).join("");
    const log = schedule.log.map((row) => `<li><b>${esc(row.number || "")}</b> · ${esc(fullName(row))} · ${esc(String(row.sent_at).slice(0, 10))} ${pill(row.outcome)}</li>`).join("");
    const paused = schedule.paused.map((row) => `<li>${esc(row.number || "")} · ${esc(fullName(row))} <button class="button ghost" type="button" data-resume="${row.invoice_id}">${esc(t("books.rem.resume"))}</button></li>`).join("");
    app.innerHTML = shell(t("nav.chasing"), `<div class="bk-metrics"><div class="bk-metric hero"><span>${esc(t("books.st.owed"))}</span><strong>${esc(money(total))}</strong><small>${esc(t("books.st.clientsOwing", {count: owing.length}))}</small></div><div class="bk-metric"><span>${esc(t("books.st.overdue"))}</span><strong>${esc(money(overdue))}</strong></div><div class="bk-metric"><span>${esc(t("books.rem.status"))}</span><strong>${esc(schedule.enabled ? t("books.rem.on") : t("books.rem.off"))}</strong><small>${esc(t("books.rem.stagesCount", {count: schedule.stages.length}))}</small></div></div>
      <div class="d-grid"><section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("chasing")}</span>${esc(t("books.rem.title"))}</h2><label class="check"><input type="checkbox" id="rem-on" ${schedule.enabled ? "checked" : ""}> ${esc(t("books.rem.enable"))}</label></div>
        <p class="micro">${esc(t("books.rem.help"))}</p>${schedule.mailer_configured ? "" : `<p class="warn">${esc(t("books.rem.noMailer"))}</p>`}
        <div class="bk-stage-list" id="stages"></div>
        <div class="d-actions"><button class="button ghost" type="button" id="add-stage">${esc(t("books.rem.addStage"))}</button><button class="button" type="button" id="save-stages">${esc(t("books.rem.save"))}</button><button class="button secondary" type="button" id="run-stages">${esc(t("books.rem.runNow"))}</button></div><p class="error" id="rem-error" role="alert"></p>
        ${log ? `<h3 class="micro">${esc(t("books.rem.recent"))}</h3><ul class="steps-list">${log}</ul>` : ""}${paused ? `<h3 class="micro">${esc(t("books.rem.paused"))}</h3><ul class="steps-list">${paused}</ul>` : ""}</section>
      <section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("statement")}</span>${esc(t("books.st.title"))}</h2>${owing.length ? `<button class="button" type="button" id="send-all">${esc(t("books.st.sendAll", {count: owing.length}))}</button>` : ""}</div><p class="micro">${esc(t("books.st.help"))}</p>
        <table class="table"><thead><tr><th>${esc(label("family"))}</th><th class="num">${esc(t("books.st.owing"))}</th><th class="num">${esc(t("books.st.overdue"))}</th><th>${esc(t("books.st.lastSent"))}</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="5">${empty("books.st.none")}</td></tr>`}</tbody></table></section></div>`);
    const box = app.querySelector("#stages");
    const paintStages = () => { box.innerHTML = stages.map(stageRow).join(""); box.querySelectorAll("[data-drop-stage]").forEach((b) => b.addEventListener("click", () => { read(); stages.splice(Number(b.dataset.dropStage), 1); paintStages(); }));
      box.querySelectorAll('[name="when"]').forEach((s) => s.addEventListener("change", () => { s.closest(".bk-stage-row").querySelector('[name="days"]').disabled = s.value === "on"; })); };
    const read = () => { stages = [...box.querySelectorAll(".bk-stage-row")].map((row) => { const w = row.querySelector('[name="when"]').value; const n = Math.max(1, Number(row.querySelector('[name="days"]').value) || 1); return {days: w === "on" ? 0 : w === "before" ? -n : n, note: row.querySelector('[name="note"]').value}; }); };
    paintStages();
    app.querySelector("#add-stage").addEventListener("click", () => { read(); if (stages.length >= 5) { toast(t("books.rem.max"), "bad"); return; } stages.push({days: (stages.at(-1)?.days || 0) + 7, note: ""}); paintStages(); });
    app.querySelector("#save-stages").addEventListener("click", async () => {
      read();
      try { await api("/api/books/reminders", {method: "PUT", body: JSON.stringify({enabled: app.querySelector("#rem-on").checked, stages})}); toast(t("books.rem.saved"), "good"); render(); }
      catch (err) { app.querySelector("#rem-error").textContent = err.message; }
    });
    app.querySelector("#run-stages").addEventListener("click", async () => { try { const r = await post("/api/books/reminders/run"); toast(t("books.rem.ran", {count: r.queued}), "good"); render(); } catch (err) { toast(err.message, "bad"); } });
    app.querySelectorAll("[data-resume]").forEach((b) => b.addEventListener("click", async () => { await api(`/api/invoices/${b.dataset.resume}/reminders/pause`, {method: "DELETE"}); render(); }));
    app.querySelectorAll("[data-send-statement]").forEach((b) => b.addEventListener("click", async () => { try { await post(`/api/statements/${b.dataset.sendStatement}/send`, {type: "outstanding"}); toast(t("books.st.sent"), "good"); render(); } catch (err) { toast(err.message, "bad"); } }));
    app.querySelector("#send-all")?.addEventListener("click", async () => { try { const r = await post("/api/statements/send-all"); toast(t("books.st.sentAll", {count: r.queued}), "good"); render(); } catch (err) { toast(err.message, "bad"); } });
  }

  /* ---------- expenses ---------- */
  function periodForm(range, extra = "") {
    return `<form class="d-inline d-range" id="period"><label class="field">${esc(t("books.from"))}<input class="input" type="date" name="start" value="${esc(range.start)}"></label><label class="field">${esc(t("books.to"))}<input class="input" type="date" name="end" value="${esc(range.end)}"></label><button class="button secondary" type="submit">${esc(t("books.apply"))}</button>${extra}</form>`;
  }
  function bindPeriod(key) {
    app.querySelector("#period")?.addEventListener("submit", (event) => { event.preventDefault(); state[key] = Object.fromEntries(new FormData(event.target)); render(); });
  }
  async function expensesView() {
    const range = state.expenseRange || {};
    const data = await api(`/api/expenses?start=${encodeURIComponent(range.start || "")}&end=${encodeURIComponent(range.end || "")}`);
    const cats = Object.entries(data.categories).map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("");
    const rows = data.expenses.map((row) => `<tr data-row-text="${esc(`${row.supplier} ${row.description}`.toLowerCase())}"><td data-sort="${esc(row.spent_on)}">${esc(formatDay(row.spent_on))}</td><td><strong>${esc(row.supplier)}</strong><span class="micro">${esc(row.description || "")}</span></td><td><span class="tag">${esc(data.categories[row.category] || row.category)}</span></td>
      <td class="num" data-sort="${row.amount_cents}">${cash(row.amount_cents)}</td><td class="num" data-sort="${row.tax_cents}">${row.tax_cents ? esc(money(row.tax_cents)) : "—"}</td>
      <td>${row.receipt_url ? (row.receipt_mime === "application/pdf" ? `<a href="${esc(row.receipt_url)}" target="_blank" rel="noopener">PDF</a>` : `<a href="${esc(row.receipt_url)}" target="_blank" rel="noopener"><img class="receipt-thumb" src="${esc(row.receipt_url)}" alt="${esc(t("books.exp.receipt"))}"></a>`) : `<label class="button ghost crop-pick">${icon("camera")}${esc(t("books.exp.addReceipt"))}<input type="file" accept="image/*,application/pdf" capture="environment" data-receipt-for="${row.id}"></label>`}</td>
      <td class="row-actions">${row.bank_line_id ? `<span class="pill" data-status="matched">${esc(t("books.exp.reconciled"))}</span>` : ""}<button class="button ghost" type="button" data-void-expense="${row.id}" aria-label="${esc(t("books.exp.delete"))}">${icon("trash")}</button></td></tr>`).join("");
    app.innerHTML = shell(t("nav.expenses"), `<div class="bk-metrics"><div class="bk-metric hero"><span>${esc(t("books.exp.spent"))}</span><strong>${esc(money(data.total_cents))}</strong><small>${esc(formatDay(data.start))} – ${esc(formatDay(data.end))}</small></div>
      ${data.tax_registered ? `<div class="bk-metric"><span>${esc(t("books.exp.credits"))}</span><strong>${esc(money(data.tax_cents))}</strong><small>${esc(t("books.exp.creditsHint"))}</small></div>` : ""}<div class="bk-metric"><span>${esc(t("books.exp.missing"))}</span><strong>${data.missing_receipts}</strong><small>${esc(t("books.exp.missingHint"))}</small></div></div>
      <div class="d-grid"><section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("camera")}</span>${esc(t("books.exp.add"))}</h2></div>
      <form id="expense-form" class="d-form" style="border:0;padding-top:0;margin-top:0"><label class="field">${esc(t("books.exp.date"))}<input class="input" type="date" name="spent_on" value="${day(new Date())}" required></label>
        <label class="field">${esc(t("books.exp.supplier"))}<input class="input" name="supplier" maxlength="120" required autocomplete="organization"></label>
        <label class="field">${esc(t("books.exp.category"))}<select class="input" name="category">${cats}</select></label>
        <label class="field">${esc(t("books.exp.amount"))}<input class="input" name="amount" inputmode="decimal" required placeholder="0.00"></label>
        <label class="field">${esc(t("books.exp.method"))}<select class="input" name="method"><option value="card">${esc(t("status.card"))}</option><option value="bank">${esc(t("status.bank"))}</option><option value="payid">${esc(t("status.payid"))}</option><option value="stripe">${esc(t("status.stripe"))}</option><option value="apple_pay">${esc(t("status.apple_pay"))}</option><option value="google_pay">${esc(t("status.google_pay"))}</option><option value="cash">${esc(t("status.cash"))}</option><option value="other">${esc(t("status.other"))}</option></select></label>
        <label class="field">${esc(t("books.exp.receiptPhoto"))}<input class="input" type="file" name="receipt" accept="image/*,application/pdf" capture="environment"></label>
        <label class="field d-span">${esc(t("books.exp.note"))}<input class="input" name="description" maxlength="300"></label>
        ${data.tax_registered ? `<label class="check d-span"><input type="checkbox" name="includes_tax" checked> ${esc(t("books.exp.includesTax", {rate: (data.tax_rate_bp / 100).toString()}))}</label>` : ""}
        <div class="d-actions"><button class="button" type="submit">${esc(t("books.exp.save"))}</button></div><p class="error" id="expense-error" role="alert"></p></form></section>
      <section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("expenses")}</span>${esc(t("books.exp.list"))}</h2><a class="button ghost" href="/api/expenses/csv?start=${esc(data.start)}&end=${esc(data.end)}">${esc(t("books.csv.download"))}</a></div>
      ${periodForm(data)}<table class="table"><thead><tr><th>${esc(t("books.exp.date"))}</th><th>${esc(t("books.exp.supplier"))}</th><th>${esc(t("books.exp.category"))}</th><th class="num">${esc(t("books.exp.amount"))}</th><th class="num">${esc(t("books.exp.tax"))}</th><th>${esc(t("books.exp.receipt"))}</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="7">${empty("books.exp.none")}</td></tr>`}</tbody></table></section></div>`);
    bindPeriod("expenseRange");
    app.querySelector("#expense-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.target);
      const button = event.submitter; if (button) button.disabled = true;
      try {
        const made = await post("/api/expenses", {spent_on: form.get("spent_on"), supplier: form.get("supplier"), category: form.get("category"), description: form.get("description") || "",
          amount_cents: toCents(form.get("amount")), includes_tax: data.tax_registered ? form.get("includes_tax") === "on" : false, method: form.get("method")});
        const file = form.get("receipt");
        if (file && file.size) await send(`/api/expenses/${made.id}/receipt`, file, file.type || "application/octet-stream");
        toast(t("books.exp.saved"), "good"); render();
      } catch (err) { app.querySelector("#expense-error").textContent = err.message; if (button) button.disabled = false; }
    });
    app.querySelectorAll("[data-receipt-for]").forEach((input) => input.addEventListener("change", async () => {
      try { await send(`/api/expenses/${input.dataset.receiptFor}/receipt`, input.files[0], input.files[0].type || "application/octet-stream"); toast(t("books.exp.receiptSaved"), "good"); render(); }
      catch (err) { toast(err.message, "bad"); }
    }));
    app.querySelectorAll("[data-void-expense]").forEach((b) => b.addEventListener("click", async () => { if (!confirm(t("books.exp.confirmDelete"))) return; await api(`/api/expenses/${b.dataset.voidExpense}`, {method: "DELETE"}); render(); }));
  }

  /* ---------- bank reconciliation ---------- */
  async function bankView() {
    const status = state.bankTab || "open";
    const data = await api(`/api/bank/lines?status=${status}`);
    const cats = Object.entries(data.categories).map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("");
    const sug = (line, s) => {
      const text = s.kind === "expense" ? t("books.bank.matchExpense", {name: s.name}) : s.kind === "payment" ? t("books.bank.matchPayment", {number: s.number || "", name: s.name})
        : (s.partial ? t("books.bank.matchPartial", {number: s.number, name: s.name}) : t("books.bank.matchInvoice", {number: s.number, name: s.name}));
      return `<button type="button" class="bk-sug" data-match="${line.id}|${s.kind}|${s.id}">${icon("check")}${esc(text)}<em>${s.score}%</em></button>`;
    };
    const lines = data.lines.map((line) => {
      const out = line.amount_cents < 0;
      const actions = line.status === "open"
        ? `${line.suggestions.map((s) => sug(line, s)).join("")}${out ? `<span class="bk-sug alt pick"><select aria-label="${esc(t("books.exp.category"))}" data-cat="${line.id}">${cats}</select><button type="button" class="button ghost" data-to-expense="${line.id}" data-supplier="${esc(line.supplier_guess || "")}">${esc(t("books.bank.makeExpense"))}</button></span>` : ""}<button type="button" class="bk-sug alt" data-ignore="${line.id}">${esc(t("books.bank.ignore"))}</button>`
        : `${pill(line.status)} ${line.match_kind ? `<span class="micro">${esc(t("books.bank.matchedTo", {kind: line.match_kind === "expense" ? t("books.bank.kindExpense") : t("books.bank.kindPayment")}))}</span>` : ""}<button type="button" class="bk-sug alt" data-undo="${line.id}">${esc(t("books.bank.undo"))}</button>`;
      return `<article class="bk-line"><time datetime="${esc(line.posted_on)}">${esc(formatDay(line.posted_on))}</time><div class="desc"><b>${esc(line.description || "—")}</b>${line.reference ? `<small>${esc(line.reference)}</small>` : ""}</div><span class="${out ? "amt-out" : "amt-in"}">${out ? "−" : "+"}${esc(money(Math.abs(line.amount_cents)))}</span><div class="bk-sugs">${actions}</div></article>`;
    }).join("");
    const tabs = [["open", t("books.bank.toReview", {count: data.counts.open})], ["matched", t("books.bank.matched", {count: data.counts.matched})], ["ignored", t("books.bank.ignored", {count: data.counts.ignored})]]
      .map(([id, name]) => `<button type="button" data-bank-tab="${id}" aria-pressed="${status === id}">${esc(name)}</button>`).join("");
    app.innerHTML = shell(t("nav.bank"), `<div class="d-grid"><section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("upload")}</span>${esc(t("books.bank.import"))}</h2>${data.counts.open ? `<button class="button" type="button" id="auto-match">${icon("wand")}${esc(t("books.bank.auto"))}</button>` : ""}</div>
      <p class="micro">${esc(t("books.bank.help"))}</p><label class="button secondary crop-pick">${icon("upload")}${esc(t("books.bank.choose"))}<input type="file" accept=".csv,text/csv" id="bank-file"></label>
      ${data.last_import ? `<p class="micro">${esc(t("books.bank.lastImport", {added: data.last_import.added, skipped: data.last_import.skipped, date: formatDay(String(data.last_import.created_at).slice(0, 10))}))}</p>` : ""}</section>
      <section class="card d-card d-wide"><div class="card-head"><h2><span class="card-icon">${icon("bank")}</span>${esc(t("books.bank.lines"))}</h2><div class="seg" role="group">${tabs}</div></div>${lines || (status === "open" ? empty("books.bank.allDone") : empty("books.bank.none"))}</section></div>`);
    app.querySelectorAll("[data-bank-tab]").forEach((b) => b.addEventListener("click", () => { state.bankTab = b.dataset.bankTab; render(); }));
    app.querySelector("#bank-file").addEventListener("change", async (event) => {
      const file = event.target.files[0]; if (!file) return;
      try { const r = await send(`/api/bank/import?filename=${encodeURIComponent(file.name)}`, file, "text/csv", "POST"); toast(t("books.bank.imported", {added: r.added, skipped: r.skipped}), "good"); state.bankTab = "open"; render(); }
      catch (err) { toast(err.message, "bad"); }
    });
    app.querySelector("#auto-match")?.addEventListener("click", async () => { try { const r = await post("/api/bank/auto"); toast(t("books.bank.autoDone", {count: r.matched}), "good"); render(); } catch (err) { toast(err.message, "bad"); } });
    const act = (selector, fn) => app.querySelectorAll(selector).forEach((b) => b.addEventListener("click", async () => { b.disabled = true; try { await fn(b); render(); } catch (err) { toast(err.message, "bad"); b.disabled = false; } }));
    act("[data-match]", (b) => { const [line, kind, id] = b.dataset.match.split("|"); return post(`/api/bank/lines/${line}/match`, {kind, id: Number(id)}); });
    act("[data-ignore]", (b) => post(`/api/bank/lines/${b.dataset.ignore}/ignore`));
    act("[data-undo]", (b) => post(`/api/bank/lines/${b.dataset.undo}/undo`));
    act("[data-to-expense]", (b) => post(`/api/bank/lines/${b.dataset.toExpense}/expense`, {category: app.querySelector(`[data-cat="${b.dataset.toExpense}"]`).value, supplier: b.dataset.supplier, includes_tax: true}));
  }

  /* ---------- GST / BAS and profit ---------- */
  function quarters() {
    const now = new Date();
    const q = Math.floor(now.getUTCMonth() / 3);
    const start = (y, m) => day(new Date(Date.UTC(y, m, 1)));
    const end = (y, m) => day(new Date(Date.UTC(y, m + 3, 0)));
    const y = now.getUTCFullYear();
    const prev = q === 0 ? [y - 1, 9] : [y, (q - 1) * 3];
    const fy = now.getUTCMonth() >= 6 ? y : y - 1;
    return {thisQ: {start: start(y, q * 3), end: end(y, q * 3)}, lastQ: {start: start(...prev), end: end(...prev)},
      fy: {start: day(new Date(Date.UTC(fy, 6, 1))), end: day(new Date(Date.UTC(fy + 1, 5, 30)))}};
  }
  async function taxView() {
    const presets = quarters();
    const range = state.taxRange || presets.thisQ;
    const basis = state.taxBasis || "accrual";
    const data = await api(`/api/books/tax?start=${range.start}&end=${range.end}&basis=${basis}`);
    const au = data.country === "AU";
    const cell = (code, title, value, hint, cls = "") => `<div class="bas-cell ${cls}">${au ? `<code>${esc(code)}</code>` : ""}<span>${esc(title)}</span><strong>${esc(money(value))}</strong><small>${esc(hint)}</small></div>`;
    const net = data.bas.net;
    const cats = data.pnl.categories.map((c) => `<tr><td>${esc(c.label)} <span class="micro">(${c.count})</span></td><td class="num">−${esc(money(c.net_cents))}</td></tr>`).join("");
    const preset = (id, name) => `<button type="button" data-preset="${id}" aria-pressed="${range.start === presets[id].start && range.end === presets[id].end}">${esc(name)}</button>`;
    app.innerHTML = shell(t("nav.tax"), `<div class="d-actions" style="margin:0 0 var(--s4)"><div class="seg" role="group">${preset("thisQ", t("books.tax.thisQuarter"))}${preset("lastQ", t("books.tax.lastQuarter"))}${preset("fy", t("books.tax.financialYear"))}</div>
      <div class="seg" role="group"><button type="button" data-basis="accrual" aria-pressed="${basis === "accrual"}">${esc(t("books.tax.accrual"))}</button><button type="button" data-basis="cash" aria-pressed="${basis === "cash"}">${esc(t("books.tax.cash"))}</button></div></div>
      ${periodForm(range, `<a class="button ghost" href="/api/books/tax/csv?start=${esc(data.start)}&end=${esc(data.end)}&basis=${basis}">${esc(t("books.csv.download"))}</a>`)}
      <section class="card d-card"><div class="card-head"><h2><span class="card-icon">${icon("tax")}</span>${esc(au ? t("books.tax.basTitle") : t("books.tax.title", {label: data.tax_label}))}</h2><span class="micro">${esc(formatDay(data.start))} – ${esc(formatDay(data.end))}</span></div>
      ${data.registered ? `<div class="bas-grid">${cell("G1", t("books.tax.g1"), data.bas.G1, t("books.tax.g1Hint"))}${cell("1A", t("books.tax.a1", {label: data.tax_label}), data.bas["1A"], t("books.tax.a1Hint"))}${cell("1B", t("books.tax.b1", {label: data.tax_label}), data.bas["1B"], t("books.tax.b1Hint"))}
        ${cell(net >= 0 ? "1A−1B" : "1B−1A", net >= 0 ? t("books.tax.owe", {label: data.tax_label}) : t("books.tax.refund", {label: data.tax_label}), Math.abs(net), t("books.tax.netHint"), "net")}</div>`
        : `<p class="micro">${esc(t("books.tax.notRegistered"))}</p>`}
      <p class="micro">${esc(t("books.tax.disclaimer"))}</p></section>
      <section class="card d-card" style="margin-top:var(--s4)"><div class="card-head"><h2><span class="card-icon">${icon("trend")}</span>${esc(t("books.pnl.title"))}</h2></div>
      <table class="table pnl"><tbody><tr><td><strong>${esc(t("books.pnl.income"))}</strong>${data.registered ? ` <span class="micro">${esc(t("books.pnl.exTax", {label: data.tax_label}))}</span>` : ""}</td><td class="num"><strong>${esc(money(data.pnl.income_cents))}</strong></td></tr>${cats || `<tr><td colspan="2" class="micro">${esc(t("books.pnl.noExpenses"))}</td></tr>`}
      <tr class="total"><td>${esc(data.pnl.profit_cents >= 0 ? t("books.pnl.profit") : t("books.pnl.loss"))}</td><td class="num">${esc(money(data.pnl.profit_cents))}</td></tr></tbody></table></section>`);
    bindPeriod("taxRange");
    app.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => { state.taxRange = presets[b.dataset.preset]; render(); }));
    app.querySelectorAll("[data-basis]").forEach((b) => b.addEventListener("click", () => { state.taxBasis = b.dataset.basis; render(); }));
  }

  /* ---------- client: my statement ---------- */
  async function myStatementView() {
    const me = state.session.user.id;
    const data = await api(`/api/statements/${me}?type=outstanding`);
    const ages = {current: t("books.age.current"), d1_30: t("books.age.d1_30"), d31_60: t("books.age.d31_60"), d61_90: t("books.age.d61_90"), d90: t("books.age.d90")};
    const rows = data.rows.map((row) => `<tr><td><strong class="mono">${esc(row.ref)}</strong><span class="micro">${esc(row.detail || "")}</span></td><td>${esc(formatDay(row.due_date))}</td><td>${esc(ages[row.bucket])}</td><td class="num">${cash(row.balance_cents)}</td></tr>`).join("");
    app.innerHTML = shell(t("nav.statement"), `<div class="bk-metrics"><div class="bk-metric hero"><span>${esc(t("books.st.youOwe"))}</span><strong>${esc(money(data.total_cents))}</strong><small>${esc(t("books.st.asAt", {date: formatDay(data.as_at)}))}</small></div></div>
      <section class="card d-card"><div class="card-head"><h2><span class="card-icon">${icon("statement")}</span>${esc(t("books.st.title"))}</h2><div class="d-actions" style="margin:0"><a class="button" target="_blank" rel="noopener" href="/statements/${me}/print?type=outstanding">${esc(t("books.st.outstanding"))}</a><a class="button secondary" target="_blank" rel="noopener" href="/statements/${me}/print?type=activity">${esc(t("books.st.activity"))}</a></div></div>
      <table class="table"><thead><tr><th>${esc(t("books.st.invoice"))}</th><th>${esc(t("books.st.due"))}</th><th>${esc(t("books.st.age"))}</th><th class="num">${esc(t("books.st.owing"))}</th></tr></thead><tbody>${rows || `<tr><td colspan="4">${empty("books.st.nothing")}</td></tr>`}</tbody></table></section>`);
  }

  const views = {brand: brandView, chasing: chasingView, expenses: expensesView, bank: bankView, tax: taxView, statement: myStatementView};
  function nav(currentRole) {
    if (currentRole === "owner" || currentRole === "manager") return [["chasing", t("nav.chasing")], ["expenses", t("nav.expenses")], ["bank", t("nav.bank")], ["tax", t("nav.tax")], ["brand", t("nav.brand")]];
    if (currentRole === "family") return [["statement", t("nav.statement")]];
    return [];
  }
  return {views, nav, ready, reset, face, hydrate, photoDialog, sectionIds: ["chasing", "expenses", "bank", "tax"], accountIds: ["brand", "statement"]};
}
