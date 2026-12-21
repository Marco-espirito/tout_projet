import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";

export function useQuery<T>(path: string, interval = 0) {
  const [result, setResult] = useState<{ path: string; data: T } | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  const controller = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    try {
      const data = await api<T>(path, { signal: request.signal });
      if (request.signal.aborted) return;
      setResult({ path, data });
      setError("");
    } catch (e) {
      if (request.signal.aborted) return;
      setError(e instanceof Error ? e.message : "Erreur");
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    setResult(null);
    setLoading(true);
    void refresh();
    const timer = interval
      ? window.setInterval(() => void refresh(), interval)
      : undefined;
    return () => {
      window.clearInterval(timer);
      controller.current?.abort();
    };
  }, [refresh, interval]);
  return {
    data: result?.path === path ? result.data : null,
    error,
    loading,
    refresh,
  };
}
