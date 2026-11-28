// Thin client for the FinTrust API.
// - Same-origin only; the session cookie is HttpOnly and never touched here.
// - Unsafe methods send the CSRF token from the __Host-csrf cookie.
// - 401 sends the user to /login (a fixed path; no user-controlled redirect).

export type User = { id: string; email: string; display_name: string; is_platform_admin: boolean };
export type Session = { user: User; csrf_token: string };

export type Account = {
  id: string; kind: string; name: string; sort_code: string; account_number: string;
  balance_cents: number; available_cents: number; overdraft_limit_cents: number;
  interest_rate_bp: number; status: string; opened_at: string;
};
export type Transaction = {
  id: number; posted_at: string; amount_cents: number; balance_after_cents: number;
  kind: string; description: string; counterparty: string | null; category: string;
};
export type StatementMonth = { month: string; transactions: number; shared: boolean };
export type Statement = {
  holder: string; account_name: string; sort_code: string; account_number: string; month: string;
  opening_balance_cents: number; closing_balance_cents: number; money_in_cents: number;
  money_out_cents: number; transactions: Transaction[];
};
export type Share = {
  id: string; month: string; recipient: string; url: string; created_at: string;
  expires_at: string; revoked: boolean; view_count: number; last_viewed_at: string | null;
};
export type CategoryTotal = { category: string; spent_cents: number; transactions: number };
export type Insights = {
  month: string; money_in_cents: number; money_out_cents: number;
  by_category: CategoryTotal[]; largest: Transaction[];
};
export type Alert = { id: number; at: string; rule: string; severity: string; summary: string; status: string };

export const CATEGORY_LABEL: Record<string, string> = {
  groceries: "Groceries", eating_out: "Eating out", transport: "Transport", bills: "Bills",
  housing: "Housing", shopping: "Shopping", entertainment: "Entertainment", health: "Health",
  travel: "Travel", income: "Income", transfers: "Transfers", savings: "Savings", other: "Other",
};

export class ApiError extends Error {
  constructor(public status: number, public code: string, public requestId?: string) {
    super(code);
  }
}

const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)__Host-csrf=([^;]+)/);
  return m?.[1] ? decodeURIComponent(m[1]) : "";
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  if (!path.startsWith("/api/")) throw new Error("api() only calls this site's /api/ routes");
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  if (!SAFE.has(method)) headers.set("X-CSRF-Token", csrfToken());

  const res = await fetch(path, { ...init, method, headers, body, credentials: "same-origin", cache: "no-store" });
  if (res.status === 401 && !path.endsWith("/auth/login") && !path.includes("/shared/")) {
    window.location.assign("/login");
    throw new ApiError(401, "authentication_required");
  }
  if (!res.ok) {
    let code = "error";
    let rid: string | undefined;
    try {
      const j = await res.json();
      code = j.error ?? code;
      rid = j.request_id;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, code, rid);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    const known: Record<string, string> = {
      invalid_credentials: "Incorrect email or password.",
      too_many_requests: "Too many attempts. Please wait a few minutes and try again.",
      forbidden: "You don't have permission to do that.",
      not_found: "Not found, or this link has expired.",
      validation_error: "Please check the form and try again.",
      weak_password: "Choose a stronger password: at least 12 characters, not a common one.",
      internal_error: "Something went wrong on our side.",
    };
    return (known[e.code] ?? "Request failed.") + (e.requestId ? ` (ref ${e.requestId.slice(0, 8)})` : "");
  }
  return "Network error. Please try again.";
}

export function fmtMoney(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  return `${sign}£${(Math.abs(cents) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function fmtDate(d: string | null): string {
  if (!d) return "—";
  return new Date(d.length === 10 ? d + "T00:00:00" : d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function fmtMonth(m: string): string {
  return new Date(m + "-01T00:00:00").toLocaleDateString(undefined, { month: "long", year: "numeric" });
}
