let _csrfToken = "";

export function setCsrfToken(token: string) {
  _csrfToken = token || "";
}

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idk-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export type ApiOptions = RequestInit & {
  idempotencyKey?: string;
  skipIdempotency?: boolean;
};

export async function api<T = any>(path: string, opts: ApiOptions = {}): Promise<T> {
  const { idempotencyKey, skipIdempotency, ...fetchOpts } = opts;
  const method = (fetchOpts.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(_csrfToken ? { "X-CSRF-Token": _csrfToken } : {}),
    ...(fetchOpts.headers as Record<string, string> | undefined),
  };

  if (
    !skipIdempotency &&
    (method === "POST" || method === "PUT" || method === "PATCH") &&
    !headers["Idempotency-Key"]
  ) {
    headers["Idempotency-Key"] = idempotencyKey || newIdempotencyKey();
  }

  if (fetchOpts.body && !(fetchOpts.body instanceof FormData) && typeof fetchOpts.body === "string" && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(path, {
    credentials: "include",
    ...fetchOpts,
    headers,
  });

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  if (!res.ok) {
    const msg =
      (typeof data?.detail === "string" ? data.detail : data?.detail?.[0]?.msg) ||
      data?.error ||
      `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, data?.detail ?? data);
  }

  return data as T;
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  AUD: "$",
  USD: "US$",
  NZD: "NZ$",
  CAD: "CA$",
  SGD: "S$",
  GBP: "£",
  EUR: "€",
  JPY: "¥",
  CNY: "¥",
  INR: "₹",
  BRL: "R$",
  AED: "AED ",
};

export function currencySymbol(codeOrSymbol?: string): string {
  if (!codeOrSymbol) return "$";
  const upper = codeOrSymbol.toUpperCase();
  return CURRENCY_SYMBOLS[upper] || codeOrSymbol;
}

export function fmtMoney(cents: number | null | undefined, currencyOrSymbol = "$"): string {
  if (cents === null || cents === undefined || Number.isNaN(Number(cents))) {
    return "—";
  }
  const n = Number(cents);
  const sign = n < 0 ? "-" : "";
  const isJpy = currencyOrSymbol.toUpperCase() === "JPY";
  const sym = currencySymbol(currencyOrSymbol);
  const val = isJpy ? Math.abs(n) : Math.abs(n) / 100;
  return `${sign}${sym}${val.toLocaleString("en-AU", {
    minimumFractionDigits: isJpy ? 0 : 2,
    maximumFractionDigits: isJpy ? 0 : 2,
  })}`;
}

export function toCents(val: string | number): number {
  const num = Number(String(val || "0").replace(/[^0-9.-]/g, ""));
  return Number.isFinite(num) ? Math.round(num * 100) : 0;
}

export function fmtDate(val?: string | null): string {
  if (!val) return "—";
  return String(val).slice(0, 10);
}

export function fmtDateTime(val?: string | null): string {
  if (!val) return "—";
  const s = String(val);
  if (s.length >= 16) return `${s.slice(0, 10)} ${s.slice(11, 16)}`;
  return s.slice(0, 10);
}
