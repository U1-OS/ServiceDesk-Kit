/** Browser catalogs. Same JSON files as the Python loader. */

const ALIASES = {
  en: "en", "en-us": "en", "en-gb": "en", "en-au": "en",
  es: "es", "es-es": "es", "es-mx": "es", "es-419": "es",
  fr: "fr", "fr-fr": "fr", "fr-ca": "fr",
  de: "de", "de-de": "de", "de-at": "de", "de-ch": "de",
  pt: "pt", "pt-br": "pt", "pt-pt": "pt",
  zh: "zh-Hans", "zh-cn": "zh-Hans", "zh-sg": "zh-Hans", "zh-hans": "zh-Hans",
};

export function canonical(value) {
  if (!value) return null;
  const key = String(value).trim().replaceAll("_", "-").toLowerCase();
  if (ALIASES[key]) return ALIASES[key];
  return ALIASES[key.split("-")[0]] || null;
}

function interpolate(template, values) {
  return Object.entries(values || {}).reduce(
    (text, [name, value]) => text.replaceAll(`{${name}}`, value == null ? "" : String(value)),
    String(template),
  );
}

export function createI18n() {
  let locale = "en";
  let primary = {};
  let fallback = {};

  function pick(key) {
    if (Object.prototype.hasOwnProperty.call(primary, key)) return primary[key];
    if (Object.prototype.hasOwnProperty.call(fallback, key)) return fallback[key];
    return null;
  }

  return {
    locale: () => locale,
    has(key) {
      return pick(key) != null;
    },
    async load(next) {
      const requested = canonical(next) || "en";
      if (!Object.keys(fallback).length) {
        const english = await fetch("/static/i18n/en.json").then((response) => response.json());
        fallback = english.messages || {};
      }
      if (requested === "en") {
        primary = fallback;
        locale = "en";
      } else {
        const catalog = await fetch(`/static/i18n/${requested}.json`).then((response) => response.json());
        primary = catalog.messages || {};
        locale = catalog.locale || requested;
      }
      document.documentElement.lang = locale;
      document.documentElement.dir = "ltr";
      return locale;
    },
    t(key, vars = {}) {
      const found = pick(key);
      if (found == null) return key;
      if (typeof found === "object") {
        const count = Number(vars.count ?? 0);
        const category = new Intl.PluralRules(locale).select(Number.isFinite(count) ? count : 0);
        const template = found[category] || found.other || found.one || key;
        return interpolate(template, vars);
      }
      return interpolate(found, vars);
    },
  };
}
