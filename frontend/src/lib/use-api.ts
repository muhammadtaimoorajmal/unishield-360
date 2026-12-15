"use client";

import { useCallback, useEffect, useState } from "react";

import { apiJson, errorMessage } from "@/lib/api";

type QueryState<T> = {
  /** The path these values belong to; a different path means "not loaded yet". */
  key: string | null;
  data: T | undefined;
  error: string | null;
};

export type ApiQuery<T> = {
  data: T | undefined;
  error: string | null;
  /** True until the first response (or error) for the current path arrives. */
  loading: boolean;
  /** Fetch again, keeping the current data on screen meanwhile. */
  reload: () => void;
  /** Update the cached data locally, e.g. after a successful change. */
  mutate: (update: (current: T | undefined) => T | undefined) => void;
};

/**
 * Loads JSON from an API path and keeps it fresh.
 *
 * - `path = null` skips the request (e.g. while a parameter is unknown).
 * - `refreshMs` polls in the background; data stays visible while refreshing, and
 *   polling pauses while the browser tab is hidden.
 */
export function useApiQuery<T>(path: string | null, options: { refreshMs?: number } = {}): ApiQuery<T> {
  const { refreshMs } = options;
  const [state, setState] = useState<QueryState<T>>({ key: null, data: undefined, error: null });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (path === null) return;
    let active = true;
    const load = () => {
      apiJson<T>(path).then(
        (data) => {
          if (active) setState({ key: path, data, error: null });
        },
        (error: unknown) => {
          if (!active) return;
          setState((current) => ({
            key: path,
            data: current.key === path ? current.data : undefined,
            error: errorMessage(error),
          }));
        },
      );
    };
    load();
    if (!refreshMs) {
      return () => {
        active = false;
      };
    }
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, refreshMs);
    const onVisible = () => {
      if (document.visibilityState === "visible") load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [path, refreshMs, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const mutate = useCallback(
    (update: (current: T | undefined) => T | undefined) =>
      setState((current) => ({ ...current, data: update(current.data) })),
    [],
  );

  const current = state.key === path;
  return {
    data: current ? state.data : undefined,
    error: current ? state.error : null,
    loading: path !== null && !current,
    reload,
    mutate,
  };
}
