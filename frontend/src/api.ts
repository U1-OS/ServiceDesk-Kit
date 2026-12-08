let _csrfToken = "";
export function setCsrfToken(token: string) {
  _csrfToken = token || "";
}

export async function api<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(_csrfToken ? { "X-CSRF-Token": _csrfToken } : {}),
    ...(opts.headers as Record<string, string> | undefined),
  };
  if (opts.body && !(opts.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, {
    credentials: "include",
    ...opts,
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
    throw new Error(msg);
  }
  return data as T;
}

export function fmtMoney(cents: number | null | undefined, symbol = "$"): string {
  if (cents == null || !Number.isFinite(Number(cents))) return "—";
  const n = Number(cents);
  const sign = n < 0 ? "-" : "";
  return `${sign}${symbol}${(Math.abs(n) / 100).toLocaleString("en-AU", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function toCents(val: string | number): number {
  const num = Number(String(val || "0").replace(/[^0-9.-]/g, ""));
  return Number.isFinite(num) ? Math.round(num * 100) : 0;
}
