import { useState } from "react";
import { Download, Upload } from "lucide-react";
import { api } from "../api";
import type { JobOut } from "../types";

export function ImportExportPage() {
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [datasetType, setDatasetType] = useState("ratings");
  const [mode, setMode] = useState("merge");
  const [confirmReplace, setConfirmReplace] = useState(false);

  const [jsonFile, setJsonFile] = useState<File | null>(null);
  const [jsonMode, setJsonMode] = useState("merge");
  const [jsonConfirm, setJsonConfirm] = useState(false);

  const [exportDataset, setExportDataset] = useState("library");
  const [activeJob, setActiveJob] = useState<JobOut | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const pollJob = (jobId: string) => {
    const timer = setInterval(async () => {
      try {
        const job = await api.getJob(jobId);
        setActiveJob(job);
        if (job.status === "completed" || job.status === "failed") {
          clearInterval(timer);
        }
      } catch {
        clearInterval(timer);
      }
    }, 1000);
  };

  const handleCsvImport = async () => {
    if (!csvFile) return;
    setError(null);
    setMessage(null);
    try {
      const res = await api.importCsv(csvFile, datasetType, mode, confirmReplace);
      setMessage(`CSV import queued (Job ${res.job_id})`);
      pollJob(res.job_id);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const handleJsonImport = async () => {
    if (!jsonFile) return;
    setError(null);
    setMessage(null);
    try {
      const res = await api.importJson(jsonFile, jsonMode, jsonConfirm);
      setMessage(`JSON import queued (Job ${res.job_id})`);
      pollJob(res.job_id);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const handleExport = async (fmt: "csv" | "json") => {
    setError(null);
    setMessage(null);
    try {
      const res = fmt === "csv" ? await api.exportCsv(exportDataset) : await api.exportJson(exportDataset);
      setMessage(`${fmt.toUpperCase()} export queued (Job ${res.job_id})`);
      pollJob(res.job_id);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Imports & Exports</h1>
        <p className="text-sm text-slate-400">Import IMDb CSV exports or restore/export MIRA backups via RQ workers</p>
      </div>

      {error && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-300">{message}</div>}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
            <Upload className="h-5 w-5 text-amber-400" /> Import IMDb / MIRA CSV
          </h2>
          <input
            type="file"
            accept=".csv"
            onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-200"
          />
          <div className="grid grid-cols-2 gap-3">
            <select
              value={datasetType}
              onChange={(e) => setDatasetType(e.target.value)}
              className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm"
            >
              <option value="ratings">Ratings CSV</option>
              <option value="watchlist">Watchlist CSV</option>
            </select>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm"
            >
              <option value="merge">Merge (Default)</option>
              <option value="replace">Replace Dataset</option>
            </select>
          </div>
          {mode === "replace" && (
            <label className="flex items-center gap-2 text-xs text-amber-300">
              <input
                type="checkbox"
                checked={confirmReplace}
                onChange={(e) => setConfirmReplace(e.target.checked)}
              />
              Confirm replacing existing {datasetType} entries
            </label>
          )}
          <button
            disabled={!csvFile}
            onClick={handleCsvImport}
            className="rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-amber-400 disabled:opacity-40"
          >
            Start CSV Import
          </button>
        </div>

        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
            <Upload className="h-5 w-5 text-sky-400" /> Import MIRA JSON Backup
          </h2>
          <input
            type="file"
            accept=".json"
            onChange={(e) => setJsonFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-200"
          />
          <select
            value={jsonMode}
            onChange={(e) => setJsonMode(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm"
          >
            <option value="merge">Merge (Default)</option>
            <option value="replace">Replace Ratings & Watchlist</option>
          </select>
          {jsonMode === "replace" && (
            <label className="flex items-center gap-2 text-xs text-amber-300">
              <input
                type="checkbox"
                checked={jsonConfirm}
                onChange={(e) => setJsonConfirm(e.target.checked)}
              />
              Confirm replacing existing ratings and watchlist
            </label>
          )}
          <button
            disabled={!jsonFile}
            onClick={handleJsonImport}
            className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
          >
            Start JSON Import
          </button>
        </div>
      </div>

      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
          <Download className="h-5 w-5 text-emerald-400" /> Export Data
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={exportDataset}
            onChange={(e) => setExportDataset(e.target.value)}
            className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm"
          >
            <option value="library">Entire Library</option>
            <option value="ratings">Ratings Only</option>
            <option value="watchlist">Watchlist Only</option>
            <option value="backup">Full Backup (JSON recommended)</option>
          </select>
          <button
            onClick={() => handleExport("csv")}
            className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm hover:bg-slate-700"
          >
            Export CSV
          </button>
          <button
            onClick={() => handleExport("json")}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-emerald-400"
          >
            Export JSON
          </button>
        </div>
      </div>

      {activeJob && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 text-sm">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-white">
              Latest Job: {activeJob.job_type} ({activeJob.status})
            </span>
            {activeJob.status === "completed" &&
              (activeJob.job_type === "csv_export" || activeJob.job_type === "json_export") && (
                <a
                  href={`/api/export/${activeJob.id}/download`}
                  className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                >
                  Download File
                </a>
              )}
          </div>
          {activeJob.error_message && <p className="mt-2 text-rose-400">{activeJob.error_message}</p>}
          {activeJob.result_summary && (
            <pre className="mt-2 overflow-x-auto rounded bg-slate-950 p-3 text-xs text-slate-300">
              {JSON.stringify(activeJob.result_summary, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
