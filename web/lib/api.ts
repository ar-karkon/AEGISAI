// The only way the web app talks to the API. Types come from lib/api-types.ts (generated from OpenAPI,
// `npm run types:fetch` or `npm run types:code`); never hand-write a response type here.
import type { components, paths } from "./api-types";

export type Schema<K extends keyof components["schemas"]> = components["schemas"][K];
export type ApiPath = keyof paths;

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

/** Every failed call becomes this one error, whatever went wrong. */
export class ApiError extends Error {
  constructor(
    readonly status: number, // 0 = network failure, no HTTP response
    readonly path: string,
    readonly detail: string,
  ) {
    super(`${status || "network"} ${path}: ${detail}`);
    this.name = "ApiError";
  }

  /** Persian message for the UI. */
  get userMessage(): string {
    if (this.status === 0) return "ارتباط با سرور برقرار نشد.";
    if (this.status === 401) return "دسترسی رد شد (کلید API).";
    if (this.status === 404) return "پیدا نشد.";
    if (this.status === 501) return "این بخش در بک‌اند هنوز ساخته نشده است.";
    return `خطای سرور (${this.status}).`;
  }
}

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

export const get = <T>(path: string, signal?: AbortSignal) => api<T>(path, { signal });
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
