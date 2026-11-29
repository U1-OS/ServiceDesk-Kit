/** Sign-in methods, the confirm-your-details step, mandatory two-factor and the linked-accounts panel. */

const GOOGLE_G = `<svg class="brand-g" viewBox="0 0 48 48" width="20" height="20" aria-hidden="true" focusable="false"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>`;
const APPLE_LOGO = `<svg class="brand-apple" viewBox="0 0 814 1000" width="18" height="20" aria-hidden="true" focusable="false"><path fill="currentColor" d="M788.1 340.9c-5.8 4.5-108.2 62.2-108.2 190.5 0 148.4 130.3 200.9 134.2 202.2-.6 3.2-20.7 71.9-68.7 141.9-42.8 61.6-87.5 123.1-155.5 123.1s-85.5-39.5-164-39.5c-76.5 0-103.7 40.8-165.9 40.8s-105.6-57-155.5-127C46.7 790.7 0 663 0 541.8c0-194.4 126.4-297.5 250.8-297.5 66.1 0 121.2 43.4 162.7 43.4 39.5 0 101.1-46 176.3-46 28.5 0 130.9 2.6 198.3 99.2zm-234-181.5c31.1-36.9 53.1-88.1 53.1-139.3 0-7.1-.6-14.3-1.9-20.1-50.6 1.9-110.8 33.7-147.1 75.8-28.5 32.4-55.1 83.6-55.1 135.5 0 7.8 1.3 15.6 1.9 18.1 3.2.6 8.4 1.3 13.6 1.3 45.4 0 102.5-30.4 135.5-71.3z"/></svg>`;

const b64ToBuf = (text) => {
  const clean = String(text).replace(/-/g, "+").replace(/_/g, "/");
  const padded = clean + "===".slice((clean.length + 3) % 4);
  return Uint8Array.from(atob(padded), (ch) => ch.charCodeAt(0)).buffer;
};
const bufToB64 = (buffer) => btoa(String.fromCharCode(...new Uint8Array(buffer))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

function credentialJSON(cred) {
  if (typeof cred.toJSON === "function") {
    try { return cred.toJSON(); } catch (_) { /* fall through to the manual shape */ }
  }
  const r = cred.response;
  const response = {clientDataJSON: bufToB64(r.clientDataJSON)};
  if (r.attestationObject) {
    response.attestationObject = bufToB64(r.attestationObject);
    response.transports = typeof r.getTransports === "function" ? r.getTransports() : [];
  }
  if (r.authenticatorData) response.authenticatorData = bufToB64(r.authenticatorData);
  if (r.signature) response.signature = bufToB64(r.signature);
  if (r.userHandle) response.userHandle = bufToB64(r.userHandle);
  return {id: cred.id, rawId: bufToB64(cred.rawId), type: cred.type, response, clientExtensionResults: cred.getClientExtensionResults?.() || {}, authenticatorAttachment: cred.authenticatorAttachment || undefined};
}

export const passkeysSupported = () => typeof window.PublicKeyCredential === "function" && !!navigator.credentials;

export function createAuth(ctx) {
  const {t, esc, icon, api, state, render, floatField, app} = ctx;
  const providers = () => state.config?.sign_in || {};

  function providerButton(name) {
    const text = name === "google" ? t("signin.continueGoogle") : t("signin.continueApple");
    return `<a class="sso-button sso-${name}" href="/auth/${name}/start" data-sso="${name}">${name === "google" ? GOOGLE_G : APPLE_LOGO}<span>${esc(text)}</span></a>`;
  }

  /** Google / Apple buttons above the email form, in the order each brand's guidelines expect. */
  function signInOptions() {
    const list = ["apple", "google"].filter((name) => providers()[name]);
    if (!list.length) return "";
    return `<div class="sso-stack">${list.map(providerButton).join("")}</div><div class="or-rule" role="separator"><span>${esc(t("signin.orEmail"))}</span></div>`;
  }

  function signupCard() {
    if (!providers().email_signup && !providers().google && !providers().apple) return "";
    const form = providers().email_signup ? `<form id="signup-form" class="signup-fields">
        <div class="float-pair">${floatField({name: "first_name", text: t("signin.firstName"), art: "user", auto: "given-name", required: true})}${floatField({name: "last_name", text: t("signin.lastName"), auto: "family-name"})}</div>
        ${floatField({name: "email", text: t("auth.email"), type: "email", art: "mail", auto: "email", required: true})}
        ${floatField({name: "password", text: t("auth.password"), type: "password", art: "lock", auto: "new-password", required: true, extra: 'minlength="12"'})}
        <p class="micro">${esc(t("signin.passwordRule"))}</p>
        <p class="error" id="signup-error" role="alert"></p>
        <button class="button magic lg block" type="submit">${esc(t("signin.createAccount"))}${icon("arrow")}</button>
      </form>` : "";
    return `<div id="signup-card" class="signin-card signup-card" hidden>
      <div class="signin-head"><span class="signin-mark">${icon("sparkle")}</span><div><h2>${esc(t("signin.joinTitle"))}</h2><p class="micro">${esc(t("signin.joinBody", {business: state.config.business_name}))}</p></div></div>
      ${signInOptions()}${form}
      <p class="secure-note">${icon("shield")}<span>${esc(t("signin.twoFactorNote"))}</span></p>
      <button class="link-button" type="button" data-show-signin>${icon("back")}${esc(t("signin.haveAccount"))}</button>
    </div>`;
  }

  function signupLink() {
    if (!providers().client_signup || (!providers().email_signup && !providers().google && !providers().apple)) return "";
    return `<p class="swap-line">${esc(t("signin.newHere"))} <button class="link-button inline" type="button" data-show-signup>${esc(t("signin.createAccount"))}</button></p>`;
  }

  function notice(kind, text) {
    return `<div class="auth-notice" data-kind="${esc(kind)}" role="status">${icon(kind === "error" ? "alert" : kind === "mail" ? "mail" : "check")}<span>${esc(text)}</span></div>`;
  }

  function noticeFor(params) {
    const auth = params.get("auth");
    if (!auth) return "";
    const provider = params.get("provider") ? (params.get("provider") === "google" ? "Google" : "Apple") : "";
    if (auth === "check_email") {
      const dev = params.get("dev");
      return notice("mail", t("signin.checkEmailLink")) + (dev ? `<p class="dev-link">${esc(t("signin.demoLink"))} <a href="${esc(dev)}">${esc(t("signin.openLink"))}</a></p>` : "");
    }
    if (auth === "linked") return notice("ok", t("signin.linkedOk", {provider}));
    if (auth === "linked_auto") return notice("ok", t("signin.linkedAuto", {provider}));
    if (auth === "error") {
      const reason = params.get("reason") || "provider";
      const text = {
        cancelled: () => t("signin.errCancelled"), state: () => t("signin.errState"), signup_closed: () => t("signin.errClosed"),
        no_email: () => t("signin.errNoEmail"), elsewhere: () => t("signin.elsewhere"), inactive: () => t("signin.errInactive"),
        session: () => t("signin.errSession"),
      }[reason] || (() => t("signin.errProvider"));
      return notice("error", text());
    }
    return "";
  }

  function bindSignIn(loginNotice = "") {
    const login = document.querySelector("#login-form");
    const signup = document.querySelector("#signup-card");
    if (loginNotice) login?.querySelector(".signin-head")?.insertAdjacentHTML("afterend", loginNotice);
    const swap = (toSignup) => {
      if (!signup || !login) return;
      login.hidden = toSignup;
      signup.hidden = !toSignup;
      (toSignup ? signup : login).querySelector("a, input, button")?.focus();
    };
    document.querySelectorAll("[data-show-signup]").forEach((button) => button.addEventListener("click", () => swap(true)));
    document.querySelectorAll("[data-show-signin]").forEach((button) => button.addEventListener("click", () => swap(false)));
    document.querySelector("#signup-form")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.target));
      const submit = event.target.querySelector('button[type="submit"]');
      submit.disabled = true;
      try {
        const sent = await api("/api/signup", {method: "POST", body: JSON.stringify(data)});
        event.target.outerHTML = notice("mail", t("signin.checkEmail", {email: data.email})) + (sent.dev_link ? `<p class="dev-link">${esc(t("signin.demoLink"))} <a href="${esc(sent.dev_link)}">${esc(t("signin.openLink"))}</a></p>` : "");
      } catch (err) {
        submit.disabled = false;
        document.querySelector("#signup-error").textContent = err.message;
      }
    });
  }

  // --- The steps between "signed in" and "portal open" ---------------------------------------

  const STEPS = ["details", "mfa_setup", "mfa_challenge"];
  function stepper(current) {
    const showDetails = current === "details" || state.flowHadDetails;
    if (current === "details") state.flowHadDetails = true;
    const items = [
      ...(showDetails ? [["details", t("signin.stepDetails")]] : []),
      [current === "mfa_challenge" ? "mfa_challenge" : "mfa_setup", current === "mfa_challenge" ? t("signin.stepVerify") : t("signin.stepSecure")],
      ["ready", t("signin.stepDone")],
    ];
    const at = items.findIndex(([id]) => id === current || (current === "recovery" && id === "mfa_setup"));
    return `<ol class="auth-steps">${items.map(([id, name], index) => `<li class="${index < at ? "done" : index === at ? "now" : ""}"><span class="auth-dot">${index < at ? icon("check") : index + 1}</span><span>${esc(name)}</span></li>`).join("")}</ol>`;
  }

  function flowShell(step, inner) {
    document.body.dataset.role = "public";
    app.innerHTML = `<section class="auth-flow"><div class="stage" aria-hidden="true"><div class="orb"><i class="ring"></i><i class="core"></i></div></div>
      <div class="signin-card auth-card">${stepper(step)}${inner}</div></section>`;
    app.querySelector("[data-flow-out]")?.addEventListener("click", ctx.signOut);
  }

  const signOutLink = () => `<button class="link-button" type="button" data-flow-out>${icon("logout")}${esc(t("auth.signOut"))}</button>`;
  const codeField = (name = "code", extra = "") => `<label class="otp"><span class="visually-hidden">${esc(t("mfa.code"))}</span><input class="otp-input" name="${name}" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required placeholder="••••••" ${extra}></label>`;

  function adopt(body) {
    const user = body.user || state.session.user;
    state.session = {...state.session, ...body, user: {...state.session.user, ...user}};
  }

  function detailsStep() {
    const user = state.session.user;
    const filled = state.session.prefilled || [];
    const source = state.session.auth_method?.startsWith("apple") ? "Apple" : state.session.auth_method?.startsWith("google") ? "Google" : "";
    const avatar = user.avatar_url ? `<img class="auth-avatar" src="${esc(user.avatar_url)}" alt="" referrerpolicy="no-referrer" width="64" height="64">` : `<span class="auth-avatar blank">${esc((user.first_name || user.email || "?").slice(0, 1).toUpperCase())}</span>`;
    flowShell("details", `<div class="auth-head">${avatar}<div><p class="eyebrow">${esc(t("signin.stepDetails"))}</p><h2>${esc(t("signin.detailsTitle"))}</h2>
        <p class="micro">${esc(filled.length && source ? t("signin.detailsFrom", {provider: source}) : t("signin.detailsBody"))}</p></div></div>
      <form id="details-form" class="float-stack">
        <div class="float-pair">${floatField({name: "first_name", text: t("signin.firstName"), art: "user", auto: "given-name", required: true})}${floatField({name: "last_name", text: t("signin.lastName"), auto: "family-name"})}</div>
        <div class="readonly-field">${icon("mail")}<div><small>${esc(t("auth.email"))}</small><b>${esc(user.email)}</b></div>${user.email_verified ? `<span class="verified-tag">${icon("check")}${esc(t("signin.verified"))}</span>` : ""}</div>
        ${state.session.relay ? `<div class="relay-note">${icon("shield")}<div><b>${esc(t("signin.relayTitle"))}</b><p class="micro">${esc(t("signin.relayBody"))}</p><button class="link-button" type="button" id="claim-open">${esc(t("signin.relayClaim"))}</button></div></div>` : ""}
        ${floatField({name: "phone", text: t("signin.phoneOptional"), type: "tel", art: "phone", auto: "tel"})}
        <p class="error" id="details-error" role="alert"></p>
        <button class="button magic lg block" type="submit">${esc(t("signin.looksRight"))}${icon("arrow")}</button>
      </form>${signOutLink()}`);
    const form = app.querySelector("#details-form");
    form.first_name.value = user.first_name || "";
    form.last_name.value = user.last_name || "";
    form.phone.value = user.phone || "";
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        adopt(await api("/api/me/details", {method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form)))}));
        render();
      } catch (err) { app.querySelector("#details-error").textContent = err.message; }
    });
    app.querySelector("#claim-open")?.addEventListener("click", (event) => {
      event.currentTarget.outerHTML = `<form id="claim-form" class="claim-form">${floatField({name: "email", text: t("signin.usualEmail"), type: "email", art: "mail", auto: "email", required: true})}<button class="button rim" type="submit">${esc(t("signin.sendLink"))}</button><p class="micro" id="claim-result" role="status"></p></form>`;
      app.querySelector("#claim-form").addEventListener("submit", async (submitEvent) => {
        submitEvent.preventDefault();
        try {
          const sent = await api("/api/auth/claim", {method: "POST", body: JSON.stringify({email: submitEvent.target.email.value})});
          app.querySelector("#claim-result").innerHTML = esc(t("signin.claimSent")) + (sent.dev_link ? ` <a href="${esc(sent.dev_link)}">${esc(t("signin.openLink"))}</a>` : "");
        } catch (err) { app.querySelector("#claim-result").textContent = err.message; }
      });
    });
  }

  function recoveryStep(codes) {
    flowShell("recovery", `<div class="auth-head"><span class="auth-badge">${icon("key")}</span><div><p class="eyebrow">${esc(t("signin.stepSecure"))}</p><h2>${esc(t("signin.recoveryTitle"))}</h2><p class="micro">${esc(t("signin.recoveryBody"))}</p></div></div>
      <ol class="recovery-grid">${codes.map((code) => `<li><code>${esc(code)}</code></li>`).join("")}</ol>
      <div class="row-actions"><button class="button rim" type="button" id="copy-codes">${icon("check")}${esc(t("signin.copyCodes"))}</button><button class="button rim" type="button" id="save-codes">${icon("arrow")}${esc(t("signin.downloadCodes"))}</button></div>
      <label class="check-line"><input type="checkbox" id="codes-saved"><span>${esc(t("signin.savedCodes"))}</span></label>
      <button class="button magic lg block" type="button" id="codes-done" disabled>${esc(t("signin.openPortal"))}${icon("arrow")}</button>`);
    const text = codes.join("\n");
    app.querySelector("#copy-codes").addEventListener("click", async (event) => {
      try { await navigator.clipboard.writeText(text); event.currentTarget.lastChild.textContent = t("signin.copied"); } catch (_) { /* clipboard blocked */ }
    });
    app.querySelector("#save-codes").addEventListener("click", () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([`${state.config.business_name}\n${t("signin.recoveryTitle")}\n\n${text}\n`], {type: "text/plain"}));
      link.download = "recovery-codes.txt";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
    });
    app.querySelector("#codes-saved").addEventListener("change", (event) => { app.querySelector("#codes-done").disabled = !event.target.checked; });
    app.querySelector("#codes-done").addEventListener("click", () => { state.recoveryCodes = null; state.view = "home"; render(); });
  }

  async function createPasskey(nameHint = "") {
    const options = await api("/api/mfa/passkey/register-options", {method: "POST", body: "{}"});
    const publicKey = {...options, challenge: b64ToBuf(options.challenge), user: {...options.user, id: b64ToBuf(options.user.id)},
      excludeCredentials: (options.excludeCredentials || []).map((item) => ({...item, id: b64ToBuf(item.id)}))};
    const cred = await navigator.credentials.create({publicKey});
    return api("/api/mfa/passkey/register", {method: "POST", body: JSON.stringify({credential: credentialJSON(cred), name: nameHint || t("signin.passkeyDefault")})});
  }

  async function usePasskey(remember) {
    const options = await api("/api/mfa/passkey/options", {method: "POST", body: "{}"});
    const publicKey = {...options, challenge: b64ToBuf(options.challenge), allowCredentials: (options.allowCredentials || []).map((item) => ({...item, id: b64ToBuf(item.id)}))};
    const cred = await navigator.credentials.get({publicKey});
    return api("/api/mfa/passkey/verify", {method: "POST", body: JSON.stringify({credential: credentialJSON(cred), remember_device: remember})});
  }

  async function setupStep() {
    flowShell("mfa_setup", `<div class="auth-head"><span class="auth-badge">${icon("shield")}</span><div><p class="eyebrow">${esc(t("signin.stepSecure"))}</p><h2>${esc(t("signin.setupTitle"))}</h2><p class="micro">${esc(t("signin.setupBody"))}</p></div></div>
      <div class="method-tabs" role="tablist"><button type="button" role="tab" aria-selected="true" data-tab="app">${icon("phone")}${esc(t("signin.tabApp"))}</button>${passkeysSupported() ? `<button type="button" role="tab" aria-selected="false" data-tab="passkey">${icon("key")}${esc(t("signin.tabPasskey"))}</button>` : ""}</div>
      <div data-pane="app"><div class="qr-row"><div class="qr-frame" id="qr"><span class="qr-wait"></span></div>
        <ol class="qr-steps"><li>${esc(t("signin.qrStep1"))}</li><li>${esc(t("signin.qrStep2"))}</li><li>${esc(t("signin.qrStep3"))}</li></ol></div>
        <details class="manual-key"><summary>${esc(t("signin.cantScan"))}</summary><p class="micro">${esc(t("signin.manualKey"))}</p><code id="manual-secret" class="secret-code"></code></details>
        <form id="totp-form" class="otp-form">${codeField()}<button class="button magic lg" type="submit">${esc(t("mfa.confirm"))}${icon("arrow")}</button></form></div>
      <div data-pane="passkey" hidden><div class="passkey-hero">${icon("key")}<p>${esc(t("signin.passkeyBody"))}</p><button class="button magic lg" type="button" id="make-passkey">${esc(t("signin.createPasskey"))}${icon("arrow")}</button></div></div>
      <p class="error" id="mfa-error" role="alert"></p>${signOutLink()}`);
    app.querySelectorAll("[data-tab]").forEach((tab) => tab.addEventListener("click", () => {
      app.querySelectorAll("[data-tab]").forEach((item) => item.setAttribute("aria-selected", String(item === tab)));
      app.querySelectorAll("[data-pane]").forEach((pane) => { pane.hidden = pane.dataset.pane !== tab.dataset.tab; });
    }));
    const error = (err) => { app.querySelector("#mfa-error").textContent = err.message || String(err); };
    try {
      const setup = await api("/api/mfa/setup", {method: "POST", body: "{}"});
      app.querySelector("#qr").innerHTML = `<a href="${esc(setup.otpauth_uri)}" aria-label="${esc(t("signin.openInApp"))}">${setup.qr_svg}</a>`;
      app.querySelector("#manual-secret").textContent = setup.secret.replace(/(.{4})/g, "$1 ").trim();
    } catch (err) { error(err); }
    app.querySelector("#totp-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        const done = await api("/api/mfa/confirm", {method: "POST", body: JSON.stringify({code: event.target.code.value.trim()})});
        adopt(done);
        state.recoveryCodes = done.recovery_codes || [];
        recoveryStep(state.recoveryCodes);
      } catch (err) { error(err); }
    });
    app.querySelector("#make-passkey")?.addEventListener("click", async () => {
      try {
        const done = await createPasskey();
        adopt(done);
        if (done.recovery_codes?.length) { state.recoveryCodes = done.recovery_codes; recoveryStep(state.recoveryCodes); } else render();
      } catch (err) { error(err); }
    });
  }

  function challengeStep(mode = "totp") {
    const m = state.session.mfa || {};
    const alt = [];
    if (mode !== "totp" && m.totp) alt.push(`<button class="alt-method" type="button" data-mode="totp">${icon("phone")}<span>${esc(t("signin.useApp"))}</span></button>`);
    if (m.passkeys && passkeysSupported()) alt.push(`<button class="alt-method" type="button" id="use-passkey">${icon("key")}<span>${esc(t("signin.usePasskey"))}</span></button>`);
    if (mode !== "recovery") alt.push(`<button class="alt-method" type="button" data-mode="recovery">${icon("lock")}<span>${esc(t("signin.useRecovery"))}</span></button>`);
    if (m.email && mode !== "email") alt.push(`<button class="alt-method" type="button" data-mode="email">${icon("mail")}<span>${esc(t("signin.useEmail"))}</span></button>`);
    const field = mode === "recovery"
      ? `<label class="field">${esc(t("signin.recoveryCode"))}<input class="input mono" name="code" autocomplete="off" spellcheck="false" placeholder="xxxxx-xxxxx" required maxlength="24"></label>`
      : codeField();
    const lead = mode === "recovery" ? t("signin.recoveryLead") : mode === "email" ? t("signin.emailLead", {email: state.session.user.email}) : t("signin.challengeBody");
    flowShell("mfa_challenge", `<div class="auth-head"><span class="auth-badge">${icon(mode === "email" ? "mail" : "shield")}</span><div><p class="eyebrow">${esc(t("signin.stepVerify"))}</p><h2>${esc(t("signin.challengeTitle"))}</h2><p class="micro">${esc(lead)}</p></div></div>
      <form id="challenge-form" class="otp-form stack">${field}
        <label class="check-line"><input type="checkbox" name="remember"><span>${esc(t("signin.remember"))}</span></label>
        <button class="button magic lg block" type="submit">${esc(t("signin.verify"))}${icon("arrow")}</button></form>
      <p class="error" id="mfa-error" role="alert"></p>
      ${alt.length ? `<div class="or-rule"><span>${esc(t("signin.otherWays"))}</span></div><div class="alt-methods">${alt.join("")}</div>` : ""}${signOutLink()}`);
    const error = (err) => { app.querySelector("#mfa-error").textContent = err.message || String(err); };
    const form = app.querySelector("#challenge-form");
    form.querySelector("input[name=code]").focus();
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        const done = await api("/api/mfa/verify", {method: "POST", body: JSON.stringify({method: mode, code: form.code.value.trim(), remember_device: form.remember.checked})});
        adopt(done);
        state.view = "home";
        render();
      } catch (err) { error(err); }
    });
    app.querySelectorAll("[data-mode]").forEach((button) => button.addEventListener("click", async () => {
      if (button.dataset.mode === "email") {
        try {
          const sent = await api("/api/mfa/email-code", {method: "POST", body: "{}"});
          challengeStep("email");
          if (sent.dev_code) app.querySelector("#mfa-error").textContent = t("signin.demoCode", {code: sent.dev_code});
        } catch (err) { error(err); }
        return;
      }
      challengeStep(button.dataset.mode);
    }));
    app.querySelector("#use-passkey")?.addEventListener("click", async () => {
      try { adopt(await usePasskey(form.remember.checked)); state.view = "home"; render(); } catch (err) { error(err); }
    });
  }

  function flowView() {
    const next = state.session.next;
    if (state.recoveryCodes) return recoveryStep(state.recoveryCodes);
    if (next === "details") return detailsStep();
    if (next === "mfa_setup") return setupStep();
    return challengeStep();
  }

  function verifyView(token) {
    document.body.dataset.role = "public";
    app.innerHTML = `<section class="auth-flow"><div class="signin-card auth-card"><div class="auth-head"><span class="auth-badge">${icon("mail")}</span><div><p class="eyebrow">${esc(t("signin.verified"))}</p><h2>${esc(t("signin.confirmTitle"))}</h2><p class="micro">${esc(t("signin.confirmBody"))}</p></div></div>
      <p class="error" id="verify-error" role="alert"></p><button class="button magic lg block" type="button" id="verify-go">${esc(t("signin.confirmGo"))}${icon("arrow")}</button></div></section>`;
    app.querySelector("#verify-go").addEventListener("click", async (event) => {
      event.currentTarget.disabled = true;
      try {
        state.session = await api("/api/auth/verify-email", {method: "POST", body: JSON.stringify({token})});
        state.view = "home";
        render();
      } catch (err) {
        event.currentTarget.disabled = false;
        app.querySelector("#verify-error").textContent = err.message;
      }
    });
  }

  // --- Settings: linked sign-in methods and two-factor -------------------------------------------

  const providerName = (id) => ({google: "Google", apple: "Apple", email: t("signin.emailPassword")}[id] || id);
  const providerIcon = (id) => id === "google" ? GOOGLE_G : id === "apple" ? APPLE_LOGO : icon("mail");
  const when = (iso) => iso ? new Intl.DateTimeFormat(ctx.locale(), {dateStyle: "medium"}).format(new Date(iso)) : "";

  async function securityPanels(host) {
    const info = await api("/api/me/security");
    const owner = state.session.user.role === "owner" || state.session.user.role === "manager";
    const methods = info.methods.map((item) => `<li class="method-row">
        <span class="method-icon" data-provider="${esc(item.provider)}">${providerIcon(item.provider)}</span>
        <span class="method-text"><b>${esc(providerName(item.provider))}</b><small>${esc(item.email || "")}${item.private_relay ? ` · ${esc(t("signin.hiddenEmail"))}` : ""}${item.last_used_at ? ` · ${esc(t("signin.lastUsed", {date: when(item.last_used_at)}))}` : ""}</small></span>
        <button class="button ghost danger" type="button" data-unlink="${esc(item.id)}" ${info.methods.length <= 1 ? `disabled title="${esc(t("signin.lastMethod"))}"` : ""}>${esc(t("signin.remove"))}</button></li>`).join("");
    const linked = new Set(info.methods.map((item) => item.provider));
    const addable = ["google", "apple"].filter((id) => info.available[id] && !linked.has(id))
      .map((id) => `<a class="sso-button sso-${id} compact" href="/auth/${id}/start?intent=link">${providerIcon(id)}<span>${esc(id === "google" ? t("signin.linkGoogle") : t("signin.linkApple"))}</span></a>`).join("");
    const passwordForm = linked.has("email") ? "" : `<form id="add-password" class="inline-form">${floatField({name: "password", text: t("signin.addPassword"), type: "password", art: "lock", auto: "new-password", required: true, extra: 'minlength="12"'})}<button class="button rim" type="submit">${esc(t("common.save"))}</button></form>`;
    const passkeys = info.passkeys.map((item) => `<li class="method-row"><span class="method-icon">${icon("key")}</span><span class="method-text"><b>${esc(item.name)}</b><small>${esc(t("signin.added", {date: when(item.created_at)}))}</small></span><button class="button ghost danger" type="button" data-passkey="${item.id}">${esc(t("signin.remove"))}</button></li>`).join("");
    host.insertAdjacentHTML("beforeend", `<section class="panel security-panel" id="security" aria-labelledby="security-title">
      <div class="card-head"><h2 id="security-title">${icon("shield")}${esc(t("signin.securityTitle"))}</h2><span class="pill" data-status="active">${esc(t("signin.mfaOn"))}</span></div>
      <h3 class="sub-head">${esc(t("signin.methodsTitle"))}</h3><p class="micro">${esc(t("signin.methodsBody"))}</p>
      <ul class="method-list">${methods}</ul>
      ${addable ? `<div class="sso-stack row">${addable}</div>` : ""}${passwordForm}
      <h3 class="sub-head">${esc(t("signin.factorsTitle"))}</h3>
      <ul class="method-list">
        <li class="method-row"><span class="method-icon">${icon("phone")}</span><span class="method-text"><b>${esc(t("signin.tabApp"))}</b><small>${esc(info.totp ? t("signin.on") : t("signin.off"))}</small></span></li>
        ${passkeys}
        <li class="method-row"><span class="method-icon">${icon("lock")}</span><span class="method-text"><b>${esc(t("signin.recoveryTitle"))}</b><small>${esc(t("signin.codesLeft", {count: info.recovery_left}))}</small></span><button class="button ghost" type="button" id="new-codes">${esc(t("signin.newCodes"))}</button></li>
        <li class="method-row"><span class="method-icon">${icon("check")}</span><span class="method-text"><b>${esc(t("signin.devicesTitle"))}</b><small>${esc(t("signin.devicesCount", {count: info.trusted_devices}))}</small></span><button class="button ghost" type="button" id="forget-devices" ${info.trusted_devices ? "" : "disabled"}>${esc(t("signin.forget"))}</button></li>
      </ul>
      ${passkeysSupported() ? `<button class="button rim" type="button" id="add-passkey">${icon("plus")}${esc(t("signin.addPasskey"))}</button>` : ""}
      <p class="error" id="security-error" role="alert"></p><div id="codes-out"></div></section>`);
    const panel = host.querySelector("#security");
    const fail = (err) => { panel.querySelector("#security-error").textContent = err.message; };
    const again = () => { panel.remove(); securityPanels(host); };
    panel.querySelectorAll("[data-unlink]").forEach((button) => button.addEventListener("click", async () => {
      try { await api(`/api/me/methods/${encodeURIComponent(button.dataset.unlink)}`, {method: "DELETE"}); again(); } catch (err) { fail(err); }
    }));
    panel.querySelectorAll("[data-passkey]").forEach((button) => button.addEventListener("click", async () => {
      try { await api(`/api/mfa/passkeys/${button.dataset.passkey}`, {method: "DELETE"}); again(); } catch (err) { fail(err); }
    }));
    panel.querySelector("#add-password")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      try { await api("/api/me/password", {method: "POST", body: JSON.stringify({password: event.target.password.value})}); again(); } catch (err) { fail(err); }
    });
    panel.querySelector("#add-passkey")?.addEventListener("click", async () => { try { await createPasskey(); again(); } catch (err) { fail(err); } });
    panel.querySelector("#forget-devices").addEventListener("click", async () => { try { await api("/api/me/devices/forget", {method: "POST", body: "{}"}); again(); } catch (err) { fail(err); } });
    panel.querySelector("#new-codes").addEventListener("click", async () => {
      try {
        const out = await api("/api/mfa/recovery-codes", {method: "POST", body: "{}"});
        panel.querySelector("#codes-out").innerHTML = `<p class="micro">${esc(t("signin.recoveryBody"))}</p><ol class="recovery-grid">${out.recovery_codes.map((code) => `<li><code>${esc(code)}</code></li>`).join("")}</ol>`;
      } catch (err) { fail(err); }
    });
    if (owner) await ownerPanel(host);
    if (location.hash === "#security") panel.scrollIntoView({block: "start"});
  }

  async function ownerPanel(host) {
    const [config, people] = await Promise.all([api("/api/auth-settings"), api("/api/users")]);
    const isOwner = state.session.user.role === "owner";
    const status = (on) => `<span class="pill" data-status="${on ? "active" : "draft"}">${esc(on ? t("signin.on") : t("signin.off"))}</span>`;
    const rows = people.users.map((person) => `<tr><td>${esc(`${person.first_name} ${person.last_name}`.trim())}<br><small class="micro">${esc(person.email)}</small></td><td>${esc(t("role." + person.role))}</td><td>${person.mfa_enrolled ? `<span class="pill" data-status="active">${esc(t("signin.enrolled"))}</span>` : `<span class="pill" data-status="void">${esc(t("signin.notEnrolled"))}</span>`}</td><td>${isOwner && person.id !== state.session.user.id && person.mfa_enrolled ? `<button class="button ghost danger" type="button" data-reset="${person.id}">${esc(t("signin.reset2fa"))}</button>` : ""}</td></tr>`).join("");
    host.insertAdjacentHTML("beforeend", `<section class="panel security-panel" id="sign-in-admin">
      <div class="card-head"><h2>${icon("key")}${esc(t("signin.adminTitle"))}</h2></div>
      <ul class="method-list compact">
        <li class="method-row"><span class="method-icon">${GOOGLE_G}</span><span class="method-text"><b>Google</b><small>${esc(t("signin.providerHint"))}</small></span>${status(config.google)}</li>
        <li class="method-row"><span class="method-icon">${APPLE_LOGO}</span><span class="method-text"><b>Apple</b><small>${esc(t("signin.providerHint"))}</small></span>${status(config.apple)}</li>
        <li class="method-row"><span class="method-icon">${icon("mail")}</span><span class="method-text"><b>${esc(t("signin.emailPassword"))}</b><small>${esc(config.email_signup ? t("signin.emailSignupOn") : t("signin.emailSignupNeedsMail"))}</small></span>${status(config.email_signup)}</li>
      </ul>
      <label class="check-line"><input type="checkbox" id="client-email-2fa" ${config.client_email_2fa ? "checked" : ""} ${isOwner ? "" : "disabled"}><span>${esc(t("signin.clientEmailCodes"))}</span></label>
      <h3 class="sub-head">${esc(t("signin.peopleTitle"))}</h3>
      <table class="table"><thead><tr><th>${esc(t("signin.person"))}</th><th>${esc(t("signin.role"))}</th><th>${esc(t("signin.twoFactor"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>
      <p class="error" id="admin-error" role="alert"></p></section>`);
    const panel = host.querySelector("#sign-in-admin");
    panel.querySelector("#client-email-2fa").addEventListener("change", async (event) => {
      try { await api("/api/auth-settings", {method: "PUT", body: JSON.stringify({client_email_2fa: event.target.checked})}); } catch (err) { panel.querySelector("#admin-error").textContent = err.message; }
    });
    panel.querySelectorAll("[data-reset]").forEach((button) => button.addEventListener("click", async () => {
      if (!window.confirm(t("signin.resetConfirm"))) return;
      try { await api(`/api/users/${button.dataset.reset}/mfa-reset`, {method: "POST", body: "{}"}); button.closest("tr").querySelector("td:nth-child(3)").innerHTML = `<span class="pill" data-status="void">${esc(t("signin.notEnrolled"))}</span>`; button.remove(); } catch (err) { panel.querySelector("#admin-error").textContent = err.message; }
    }));
  }

  /** Reads ?auth=… (back from Google/Apple) and ?verify=… (email link), then cleans the address bar. */
  function takeParams() {
    const params = new URLSearchParams(location.search);
    const verify = params.get("verify");
    const message = noticeFor(params);
    if (params.has("auth") || verify) history.replaceState(null, "", "/" + location.hash);
    return {verify, message, auth: params.get("auth")};
  }

  return {signInOptions, signupCard, signupLink, bindSignIn, flowView, verifyView, securityPanels, takeParams};
}
