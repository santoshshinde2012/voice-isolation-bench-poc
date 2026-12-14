import { useEffect, useState } from "react";

const REFRESH_DELAY_MS = 4000;

export interface CallLoadState<T> {
  value: T | null;
  error: unknown;
  loading: boolean;
  refresh: () => void;
}

export function useCallLoad<T>(reader: (signal: AbortSignal) => Promise<T>, shouldRefresh?: (value: T) => boolean): CallLoadState<T> {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let nextRead: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const nextValue = await reader(controller.signal);
        if (controller.signal.aborted) return;
        setValue(nextValue);
        setLoading(false);
        if (shouldRefresh?.(nextValue)) nextRead = setTimeout(() => void load(), REFRESH_DELAY_MS);
      } catch (failure) {
        if (controller.signal.aborted) return;
        setError(failure);
        setLoading(false);
      }
    }

    void load();
    return () => {
      clearTimeout(nextRead);
      controller.abort();
    };
  }, [reader, revision, shouldRefresh]);

  return {
    value, error, loading,
    refresh() {
      setError(null);
      setLoading(true);
      setRevision((previous) => previous + 1);
    },
  };
}
