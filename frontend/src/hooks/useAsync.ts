import { useCallback, useState } from "react";
import { errMsg } from "../services/api";

/** Small helper: run an async call, track loading / error / data. */
export function useAsync<T, A extends unknown[]>(fn: (...args: A) => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async (...args: A) => {
    setLoading(true); setError(null);
    try { const r = await fn(...args); setData(r); return r; }
    catch (e) { setError(errMsg(e)); return null; }
    finally { setLoading(false); }
  }, [fn]);
  return { data, setData, loading, error, setError, run };
}
