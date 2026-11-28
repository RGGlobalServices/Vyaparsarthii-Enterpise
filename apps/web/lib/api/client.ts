// Core fetch client. The FastAPI backend (apps/api) is the source of truth for every type in this folder.

// Referenced literally so Next.js can inline it into the browser bundle.
const BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const AUTH_KEY = "ks_auth";
const SHOP_KEY = "ks_active_shop_id";
// A 401 from these is the answer itself; refreshing would be wrong (or recursive).
const NO_REFRESH = new Set(["/v1/auth/send-otp", "/v1/auth/verify-otp", "/v1/auth/refresh"]);

/** A Decimal (money, quantity, rate) as a JSON string. Never convert to number for arithmetic. */
export type Money = string;

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export type PaginatedResponse<T> = Page<T>;

export interface PageParams {
  page?: number;
  /** 1 to 100, default 20 */
  page_size?: number;
}

/** Inclusive business dates, YYYY-MM-DD. */
export interface DateRangeParams {
  from?: string;
  to?: string;
}

export interface Tokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ValidationIssue {
  type: string;
  loc: (string | number)[];
  msg: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export type ApiErrorDetail = string | ValidationIssue[];

export class ApiError extends Error {
  /** HTTP status; 0 when no response arrived (a write may or may not have been applied). */
  readonly status: number;
  readonly detail: ApiErrorDetail;

  constructor(status: number, detail: ApiErrorDetail) {
    super(
      typeof detail === "string"
        ? detail
        : detail.map((d) => `${d.loc.filter((p) => p !== "body").join(".")}: ${d.msg}`).join("; "),
    );
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

// Storage. Every access is safe on the server and when the browser blocks storage.

function read(key: string): string | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string | null): void {
  try {
    if (typeof window === "undefined") return;
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // shortcut: blocked or full storage means the session is not persisted; add an in-memory fallback if needed.
  }
}

export function getTokens(): Tokens | null {
  try {
    const value = JSON.parse(read(AUTH_KEY) ?? "null");
    return typeof value?.access_token === "string" && typeof value?.refresh_token === "string" ? value : null;
  } catch {
    return null;
  }
}

export function setTokens({ access_token, refresh_token, token_type }: Tokens): void {
  write(AUTH_KEY, JSON.stringify({ access_token, refresh_token, token_type }));
}

export const getActiveShopId = (): string | null => read(SHOP_KEY);
export const setActiveShopId = (shopId: string | null): void => write(SHOP_KEY, shopId);

export function clearSession(): void {
  write(AUTH_KEY, null);
  write(SHOP_KEY, null);
}

/** The JWT subject. Not a verification: only used to notice that another account has logged in. */
function userOf(tokens: Tokens): string | undefined {
  try {
    return JSON.parse(atob(tokens.access_token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub;
  } catch {
    return undefined;
  }
}

function sameUser(a: Tokens, b: Tokens): boolean {
  const user = userOf(a);
  return a.refresh_token === b.refresh_token || (user !== undefined && user === userOf(b));
}

// Transport

async function send(
  method: string,
  url: string,
  body: unknown,
  accessToken: string | undefined,
  shopId: string | null,
): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (shopId) headers["X-Shop-ID"] = shopId;
  try {
    return await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    // Never replayed: the server may already have applied a write.
    throw new ApiError(0, "Network error: could not reach the server");
  }
}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    const detail = payload?.detail;
    throw new ApiError(
      res.status,
      typeof detail === "string" || Array.isArray(detail) ? detail : res.statusText || `HTTP ${res.status}`,
    );
  }
  if (res.status === 204) return undefined as T;
  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError(res.status, "Invalid response from the server");
  }
}

// Refresh: one request per refresh token, shared by everyone waiting for it.

let inflight: { token: string; done: Promise<Tokens> } | null = null;

async function requestRefresh(sent: string): Promise<Tokens> {
  try {
    const res = await send("POST", `${BASE_URL}/v1/auth/refresh`, { refresh_token: sent }, undefined, null);
    const tokens = await parse<Tokens>(res);
    // Do not write if the user logged out or switched, or another tab rotated, while we waited.
    if (getTokens()?.refresh_token === sent) setTokens(tokens);
    return tokens;
  } catch (error) {
    const rejected = error instanceof ApiError && (error.status === 401 || error.status === 403);
    if (rejected && getTokens()?.refresh_token === sent) clearSession();
    throw error;
  }
}

export function refreshTokens(refreshToken: string): Promise<Tokens> {
  if (inflight?.token === refreshToken) return inflight.done;
  const done: Promise<Tokens> = requestRefresh(refreshToken).finally(() => {
    if (inflight?.done === done) inflight = null;
  });
  inflight = { token: refreshToken, done };
  return done;
}

/** After a 401: the tokens to retry with, or null when the request must not be retried. */
async function tokensForRetry(used: Tokens): Promise<Tokens | null> {
  const current = getTokens();
  if (!current || !sameUser(used, current)) return null;
  // Already rotated by another request or tab.
  if (current.access_token !== used.access_token) return current;
  let failure: unknown;
  try {
    await refreshTokens(current.refresh_token);
  } catch (error) {
    failure = error;
  }
  // Read storage again: another tab may have rotated (use it), or the user logged out (do not retry).
  const latest = getTokens();
  if (latest && latest.access_token !== used.access_token && sameUser(used, latest)) return latest;
  if (failure) throw failure;
  return null;
}

// Requests

/** Template tag for URL paths: every interpolated value is encoded as one segment. */
export function path(parts: TemplateStringsArray, ...values: string[]): string {
  return values.reduce((out, value, i) => {
    // "", "." and ".." would silently address a different route, even when percent-encoded.
    if (value === "" || value === "." || value === "..") throw new Error(`Invalid path parameter: "${value}"`);
    return out + encodeURIComponent(value) + parts[i + 1];
  }, parts[0]);
}

export function queryString(query: object = {}): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) params.append(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function request<T>(method: string, route: string, query?: object, body?: unknown): Promise<T> {
  const url = BASE_URL + route + queryString(query);
  const used = getTokens();
  // Captured once so a retry can never land in a different shop.
  const shopId = getActiveShopId();
  let res = await send(method, url, body, used?.access_token, shopId);
  if (res.status === 401 && used && !NO_REFRESH.has(route)) {
    const next = await tokensForRetry(used);
    if (next) res = await send(method, url, body, next.access_token, shopId);
  }
  return parse<T>(res);
}

export const http = {
  get: <T>(route: string, query?: object) => request<T>("GET", route, query),
  post: <T>(route: string, body?: unknown) => request<T>("POST", route, undefined, body),
  put: <T>(route: string, body: unknown) => request<T>("PUT", route, undefined, body),
  patch: <T>(route: string, body: unknown) => request<T>("PATCH", route, undefined, body),
  delete: (route: string) => request<void>("DELETE", route),
};
