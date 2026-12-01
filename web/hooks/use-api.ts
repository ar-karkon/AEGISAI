"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, get } from "@/lib/api";

export type ApiState<T> =
  | { status: "loading"; data: null; error: null }
  | { status: "ok"; data: T; error: null }
  | { status: "error"; data: null; error: ApiError };

/** GET a path (relative to API_BASE) on mount; `null` path = don't fetch yet. */
export function useApi<T>(path: string | null): ApiState<T> & { reload: () => void } {
  const [state, setState] = useState<ApiState<T>>({ status: "loading", data: null, error: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (path === null) return;
    const ctrl = new AbortController();
    setState({ status: "loading", data: null, error: null });
    get<T>(path, ctrl.signal).then(
      (data) => setState({ status: "ok", data, error: null }),
      (e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        const err = e instanceof ApiError ? e : new ApiError(0, path, String(e));
        setState({ status: "error", data: null, error: err });
      },
    );
    return () => ctrl.abort();
  }, [path, tick]);

  return { ...state, reload };
}
