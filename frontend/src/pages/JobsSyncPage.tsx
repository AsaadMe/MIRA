import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api";
import type { JobOut, SyncHistoryOut } from "../types";

export function JobsSyncPage() {
  const [jobs, setJobs] = useState<JobOut[]>([]);
  const [syncs, setSyncs] = useState<SyncHistoryOut[]>([]);
  const [syncType, setSyncType] = useState<"full" | "ratings" | "watchlist">("full");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    Promise.all([api.getJobs(), api.getSyncHistory()])
      .then(([j, s]) => {
        setJobs(j);
        setSyncs(s);
      })
      .catch(() => {});
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, []);

  const triggerSync = async () => {
    setError(null);
    try {
      await api.triggerSync(syncType);
      load();
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const triggerPosters = async () => {
    setError(null);
    try {
      await api.enrichPosters();
      load();
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const badge = (status: string) => {
    if (status === "completed") return "bg-emerald-500/20 text-emerald-300";
    if (status === "failed") return "bg-rose-500/20 text-rose-300";
    if (status === "started" || status === "running") return "bg-amber-500/20 text-amber-300";
    return "bg-slate-700 text-slate-300";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Background Jobs & Sync History</h1>
          <p className="text-sm text-slate-400">Live status of RQ worker tasks and IMDb synchronizations</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={triggerPosters}
            className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-slate-700"
          >
            Fetch Posters &amp; Directors
          </button>
          <select
            aria-label="Sync scope"
            value={syncType}
            onChange={(e) => setSyncType(e.target.value as "full" | "ratings" | "watchlist")}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
          >
            <option value="full">All (Ratings &amp; Watchlist)</option>
            <option value="ratings">Ratings Only</option>
            <option value="watchlist">Watchlist Only</option>
          </select>
          <button
            onClick={triggerSync}
            className="flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-amber-400"
          >
            <RefreshCw className="h-4 w-4" /> Trigger IMDb Sync
          </button>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">{error}</div>}

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
        <div className="border-b border-slate-800 px-4 py-3 font-semibold text-white">RQ Background Jobs</div>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Created</th>
              <th className="px-4 py-3">Details / Error</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {jobs.map((j) => (
              <tr key={j.id}>
                <td className="px-4 py-3 font-medium text-slate-200">{j.job_type}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs ${badge(j.status)}`}>{j.status}</span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-400">{new Date(j.created_at).toLocaleString()}</td>
                <td className="px-4 py-3 text-xs text-slate-300">
                  {j.error_message ? (
                    <span className="text-rose-400">{j.error_message}</span>
                  ) : j.result_summary ? (
                    JSON.stringify(j.result_summary)
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
            {jobs.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                  No jobs recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
        <div className="border-b border-slate-800 px-4 py-3 font-semibold text-white">IMDb Sync History</div>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Found / + / ~ / -</th>
              <th className="px-4 py-3">Started</th>
              <th className="px-4 py-3">Error</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {syncs.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3 text-slate-200">{s.sync_type}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs ${badge(s.status)}`}>{s.status}</span>
                </td>
                <td className="px-4 py-3 text-slate-300">
                  {s.items_found} / {s.items_added} / {s.items_updated} / {s.items_removed}
                </td>
                <td className="px-4 py-3 text-xs text-slate-400">{new Date(s.started_at).toLocaleString()}</td>
                <td className="px-4 py-3 text-xs text-rose-400">{s.error_message ?? "—"}</td>
              </tr>
            ))}
            {syncs.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No synchronization runs yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
