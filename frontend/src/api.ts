import type {
  AppSettings,
  DashboardPayload,
  IMDbSearchResult,
  JobOut,
  LibraryCounts,
  MediaItemDetail,
  PaginatedMediaItems,
  SyncHistoryOut,
} from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getMovies: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<PaginatedMediaItems>(`/api/media-items?${qs.toString()}`);
  },
  getMovie: (id: number) => request<MediaItemDetail>(`/api/media-items/${id}`),
  getLibraryCounts: () => request<LibraryCounts>("/api/media-items/counts"),
  getGenres: () => request<string[]>("/api/genres"),
  searchImdb: (q: string) => request<IMDbSearchResult[]>(`/api/imdb/search?q=${encodeURIComponent(q)}`),

  getDashboard: (year?: number | null) =>
    request<DashboardPayload>(year ? `/api/analytics/dashboard?year=${year}` : "/api/analytics/dashboard"),
  refreshAnalytics: () =>
    request<{ job_id: string }>("/api/analytics/refresh", { method: "POST" }),

  triggerSync: (syncType: "full" | "ratings" | "watchlist" = "full") =>
    request<{ job_id: string }>(`/api/sync/imdb?sync_type=${syncType}`, { method: "POST" }),
  enrichPosters: () =>
    request<{ job_id: string }>("/api/media-items/enrich-posters", { method: "POST" }),
  getSyncHistory: () => request<SyncHistoryOut[]>("/api/sync/history"),
  getJobs: () => request<JobOut[]>("/api/jobs"),
  getJob: (id: string) => request<JobOut>(`/api/jobs/${id}`),

  importCsv: (file: File, datasetType: string, mode: string, confirmReplace: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("dataset_type", datasetType);
    fd.append("mode", mode);
    fd.append("confirm_replace", String(confirmReplace));
    return request<{ job_id: string }>("/api/import/csv", { method: "POST", body: fd });
  },
  importJson: (file: File, mode: string, confirmReplace: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("mode", mode);
    fd.append("confirm_replace", String(confirmReplace));
    return request<{ job_id: string }>("/api/import/json", { method: "POST", body: fd });
  },
  exportCsv: (dataset: string) =>
    request<{ job_id: string }>("/api/export/csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset }),
    }),
  exportJson: (dataset: string) =>
    request<{ job_id: string }>("/api/export/json", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset }),
    }),

  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (payload: Omit<AppSettings, "last_successful_sync_at">) =>
    request<AppSettings>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
