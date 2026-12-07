import { useEffect, useState } from "react";
import { listReports, type Report } from "./api";

export interface ReportsState {
  reports: Report[];
  error: Error | null;
  loaded: boolean;
  updatedAt: Date | null;
}

/** Polls the report list while a token is available. */
export function useReports(token: string | undefined, intervalMs = 3000): ReportsState {
  const [state, setState] = useState<ReportsState>({ reports: [], error: null, loaded: false, updatedAt: null });

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();

    const load = async () => {
      try {
        const reports = await listReports(token, controller.signal);
        setState({ reports, error: null, loaded: true, updatedAt: new Date() });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState((previous) => ({ ...previous, error: error as Error, loaded: true }));
      }
    };

    void load();
    const timer = window.setInterval(() => void load(), intervalMs);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [token, intervalMs]);

  return state;
}
