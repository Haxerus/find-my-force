import { useState, useEffect, useCallback, useRef } from 'react';

export function usePolling(fetchFn, intervalMs, enabled = true) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const mountedRef = useRef(true);

  const execute = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    try {
      const result = await fetchFn();
      if (mountedRef.current) {
        setData(result);
        setError(null);
      }
    } catch (err) {
      if (mountedRef.current) setError(err.message);
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [fetchFn, enabled]);

  useEffect(() => {
    mountedRef.current = true;
    execute();
    const id = setInterval(execute, intervalMs);
    return () => {
      mountedRef.current = false;
      clearInterval(id);
    };
  }, [execute, intervalMs]);

  return { data, error, loading, refetch: execute };
}
