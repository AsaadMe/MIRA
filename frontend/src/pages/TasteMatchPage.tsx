import { useEffect, useState } from "react";
import { ExternalLink, Film, Sparkles } from "lucide-react";
import { api } from "../api";
import type { WatchlistPick } from "../types";

export function TasteMatchPage() {
  const [picks, setPicks] = useState<WatchlistPick[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [brokenPosters, setBrokenPosters] = useState<Set<string>>(new Set());

  useEffect(() => {
    api
      .getDashboard(null)
      .then((d) => setPicks(d.watchlist_picks ?? []))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const markBroken = (imdbId: string) => {
    setBrokenPosters((prev) => {
      if (prev.has(imdbId)) return prev;
      const next = new Set(prev);
      next.add(imdbId);
      return next;
    });
  };

  if (loading) return <div className="p-6 text-slate-400">Scoring your watchlist...</div>;
  if (error) return <div className="p-6 text-rose-400">Failed to load recommendations: {error}</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-white">
          <Sparkles className="h-6 w-6 text-emerald-400" /> What to Watch Next
        </h1>
        <p className="text-sm text-slate-400">
          Top watchlist picks ranked by your personal genre, director, and IMDb rating affinity
        </p>
      </div>

      {picks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 py-12 text-center text-slate-400">
          No unrated watchlist items available to score yet. Sync your Watchlist and Ratings first.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {picks.map((p, idx) => (
            <a
              key={p.imdb_id}
              href={`https://www.imdb.com/title/${p.imdb_id}/`}
              target="_blank"
              rel="noreferrer"
              className="group overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70 transition hover:border-emerald-400/50"
            >
              <div className="relative aspect-[2/3] w-full bg-slate-800">
                {!brokenPosters.has(p.imdb_id) ? (
                  <img
                    src={`/api/posters/${p.imdb_id}.jpg`}
                    alt={p.title}
                    loading="lazy"
                    onError={() => markBroken(p.imdb_id)}
                    className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                  />
                ) : (
                  <div className="flex h-full w-full items-center justify-center text-slate-600">
                    <Film className="h-10 w-10" />
                  </div>
                )}
                <div className="absolute left-2.5 top-2.5 rounded-md bg-slate-950/85 px-2 py-0.5 text-xs font-bold text-slate-200">
                  #{idx + 1}
                </div>
                <div className="absolute right-2.5 top-2.5 rounded-full bg-emerald-400 px-2.5 py-0.5 text-xs font-bold text-slate-950 shadow">
                  {p.match_pct}% Match
                </div>
              </div>

              <div className="p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="line-clamp-1 font-semibold text-white group-hover:text-emerald-300">
                    {p.title}
                  </div>
                  <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500 group-hover:text-emerald-300" />
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  {p.release_year ?? "—"}
                  {p.runtime_minutes ? ` • ${p.runtime_minutes}m` : ""}
                  {` • Est. ${p.predicted_rating}/10`}
                </div>
                {p.reasons.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1">
                    {p.reasons.map((r) => (
                      <span key={r} className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                        {r}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
