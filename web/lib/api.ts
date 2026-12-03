// The only way the web app talks to the API. Types come from lib/api-types.ts (generated from OpenAPI,
// `npm run types:fetch` or `npm run types:code`); never hand-write a response type here.
import type { components, paths } from "./api-types";

export type Schema<K extends keyof components["schemas"]> = components["schemas"][K];
export type ApiPath = keyof paths;

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

/** A GET that takes longer than this is abandoned with a timeout error (long work goes through jobs, not GET). */
export const TIMEOUT_MS = 30_000;
/** After this a pending GET is reported as slow, so the page never looks frozen. */
export const SLOW_MS = 6_000;
const TIMEOUT = "timeout";
const faSeconds = (ms: number) => new Intl.NumberFormat("fa-IR").format(Math.round(ms / 1000));

/** Every failed call becomes this one error, whatever went wrong. */
export class ApiError extends Error {
  constructor(
    readonly status: number, // 0 = network failure or timeout, no HTTP response
    readonly path: string,
    readonly detail: string,
  ) {
    super(`${status || "network"} ${path}: ${detail}`);
    this.name = "ApiError";
  }

  /** Persian message for the UI. */
  get userMessage(): string {
    if (this.status === 0 && this.detail === TIMEOUT) return `سرور در ${faSeconds(TIMEOUT_MS)} ثانیه پاسخ نداد. دوباره تلاش کنید.`;
    if (this.status === 0) return "ارتباط با سرور برقرار نشد.";
    // the API writes a Persian `detail` for errors a user can act on (wrong state, missing item, invalid input): show it
    if (this.status >= 400 && this.status < 500 && this.status !== 401 && PERSIAN.test(this.detail)) return this.detail;
    if (this.status === 401 || this.status === 403) return "دسترسی رد شد (کلید API).";
    if (this.status === 404) return "پیدا نشد.";
    if (this.status === 501) return "این بخش در بک‌اند هنوز ساخته نشده است.";
    // 502/503/504 come from the proxy (Caddy, or the dev rewrite) when the api service is down or restarting
    if (this.status === 502 || this.status === 503 || this.status === 504) return "سرور API در دسترس نیست؛ چند لحظه بعد دوباره تلاش کنید.";
    if (this.status === 422) return "درخواست نامعتبر بود.";
    return `خطای سرور (${new Intl.NumberFormat("fa-IR", { useGrouping: false }).format(this.status)}).`;
  }
}

const PERSIAN = /[\u0600-\u06FF]/;

function detailOf(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  }
  return fallback;
}

/** `path` is relative to API_BASE, e.g. "/alerts". */
export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, headers, ...rest } = init ?? {};
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      ...rest,
      headers: { Accept: "application/json", ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: json !== undefined ? JSON.stringify(json) : rest.body,
      cache: "no-store",
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, path, e instanceof Error ? e.message : String(e));
  }
  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }
  if (!res.ok) throw new ApiError(res.status, path, detailOf(body, res.statusText));
  return body as T;
}

/** GET with a TIMEOUT_MS limit; an abort from the caller's `signal` still rejects with AbortError. */
export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const ctrl = new AbortController();
  let timedOut = false;
  const t = setTimeout(() => {
    timedOut = true;
    ctrl.abort();
  }, TIMEOUT_MS);
  const onAbort = () => ctrl.abort();
  signal?.addEventListener("abort", onAbort, { once: true });
  try {
    return await api<T>(path, { signal: ctrl.signal });
  } catch (e) {
    if (timedOut) throw new ApiError(0, path, TIMEOUT);
    throw e;
  } finally {
    clearTimeout(t);
    signal?.removeEventListener("abort", onAbort);
  }
}
export const post = <T>(path: string, json?: unknown, signal?: AbortSignal) =>
  api<T>(path, { method: "POST", json: json ?? {}, signal });
export const patch = <T>(path: string, json: unknown, signal?: AbortSignal) => api<T>(path, { method: "PATCH", json, signal });

export type Job = Schema<"Job">;
const FINISHED: Job["state"][] = ["done", "failed"];

/**
 * Poll GET /jobs/{id} until the job is done or failed. Long calls return a Job; some already come back
 * finished (synchronous handlers), in which case no request is made.
 */
export async function pollJob(
  job: Job,
  opts: { onUpdate?: (j: Job) => void; intervalMs?: number; signal?: AbortSignal } = {},
): Promise<Job> {
  const { onUpdate, intervalMs = 800, signal } = opts;
  let cur = job;
  onUpdate?.(cur);
  while (!FINISHED.includes(cur.state)) {
    await new Promise<void>((resolve, reject) => {
      const t = setTimeout(resolve, intervalMs);
      signal?.addEventListener("abort", () => {
        clearTimeout(t);
        reject(new DOMException("aborted", "AbortError"));
      }, { once: true });
    });
    cur = await get<Job>(`/jobs/${encodeURIComponent(cur.job_id)}`, signal);
    onUpdate?.(cur);
  }
  return cur;
}
