import { useCallback, useEffect, useRef, useState } from "react";
import { Bookmark, Film, Globe, LayoutGrid, List, RefreshCw, Search, Star, X } from "lucide-react";
import { api } from "../api";
import type { IMDbSearchResult, MediaItemDetail, MediaItemSummary } from "../types";

interface Props {
  preset: "all" | "movies" | "tv_series" | "video_game" | "watchlist" | "rated";
}

function defaultSortForPreset(preset: Props["preset"]): string {
  if (preset === "rated") return "rated_at";
  if (preset === "watchlist") return "watchlist_added_at";
  return "activity_date";
}

function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function LibraryPage({ preset }: Props) {
  const [items, setItems] = useState<MediaItemSummary[]>([]);
  const [genres, setGenres] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [genre, setGenre] = useState("");
  const [mediaTypeFilter, setMediaTypeFilter] = useState("");
  const [sortBy, setSortBy] = useState(() => defaultSortForPreset(preset));
  const [sortDir, setSortDir] = useState("desc");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [selected, setSelected] = useState<MediaItemDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);

  const [imdbResults, setImdbResults] = useState<IMDbSearchResult[]>([]);
  const [imdbSearching, setImdbSearching] = useState(false);
  const [brokenPosters, setBrokenPosters] = useState<Set<string>>(new Set());
  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  const markBrokenPoster = (imdbId: string) => {
    setBrokenPosters((prev) => {
      if (prev.has(imdbId)) return prev;
      const next = new Set(prev);
      next.add(imdbId);
      return next;
    });
  };

  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setMediaTypeFilter("");
    setSortBy(defaultSortForPreset(preset));
    setSortDir("desc");
    setItems([]);
    setPage(1);
    setSyncNotice(null);
  }, [preset]);

  useEffect(() => {
    setItems([]);
    setPage(1);
  }, [q, genre, mediaTypeFilter, sortBy, sortDir]);

  useEffect(() => {
    api.getGenres().then(setGenres).catch(() => {});
  }, []);

  const fetchLocal = useCallback(
    (targetPage: number) => {
      if (targetPage === 1) {
        setLoading(true);
      } else {
        setLoadingMore(true);
      }
      api
        .getMovies({
          q: q || undefined,
          genre: genre || undefined,
          media_type:
            preset === "movies"
              ? "movie"
              : preset === "tv_series"
                ? "tv_series"
                : preset === "video_game"
                  ? "video_game"
                  : mediaTypeFilter || undefined,
          in_watchlist: preset === "watchlist" ? true : undefined,
          rated_only: preset === "rated" ? true : undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
          page: targetPage,
          page_size: 24,
        })
        .then((res) => {
          setTotal(res.total);
          setTotalPages(res.total_pages);
          setItems((prev) => {
            if (targetPage === 1) return res.items;
            const seen = new Set(prev.map((p) => p.id));
            return [...prev, ...res.items.filter((m) => !seen.has(m.id))];
          });
        })
        .finally(() => {
          setLoading(false);
          setLoadingMore(false);
        });
    },
    [preset, q, genre, mediaTypeFilter, sortBy, sortDir]
  );

  useEffect(() => {
    fetchLocal(page);
  }, [fetchLocal, page]);

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && !loading && !loadingMore && page < totalPages) {
          setPage((p) => p + 1);
        }
      },
      { rootMargin: "300px" }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [loading, loadingMore, page, totalPages]);

  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) {
      setImdbResults([]);
      setImdbSearching(false);
      return;
    }
    setImdbSearching(true);
    const timer = setTimeout(() => {
      api
        .searchImdb(term)
        .then(setImdbResults)
        .catch(() => setImdbResults([]))
        .finally(() => setImdbSearching(false));
    }, 350);
    return () => clearTimeout(timer);
  }, [q]);

  const openDetail = (id: number) => {
    api.getMovie(id).then(setSelected).catch(() => {});
  };

  const triggerPresetSync = async (syncType: "ratings" | "watchlist") => {
    setSyncing(true);
    setSyncNotice({
      kind: "info",
      text: `Syncing ${syncType === "watchlist" ? "Watchlist" : "Ratings"} from IMDb...`,
    });
    try {
      const { job_id } = await api.triggerSync(syncType);
      const deadline = Date.now() + 90_000;
      while (Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 1500));
        const job = await api.getJob(job_id);
        if (job.status === "completed") {
          setSyncNotice({
            kind: "info",
            text: `${syncType === "watchlist" ? "Watchlist" : "Ratings"} sync completed.`,
          });
          setPage(1);
          fetchLocal(1);
          return;
        }
        if (job.status === "failed") {
          setSyncNotice({
            kind: "error",
            text: job.error_message || "IMDb sync failed.",
          });
          return;
        }
      }
      setSyncNotice({
        kind: "info",
        text: "Sync is still running in the background. Check Jobs & Sync for status.",
      });
    } catch (e: unknown) {
      setSyncNotice({ kind: "error", text: (e as Error).message });
    } finally {
      setSyncing(false);
    }
  };

  const titles: Record<Props["preset"], string> = {
    all: "All Titles",
    movies: "Movies",
    tv_series: "TV Series",
    video_game: "Games",
    watchlist: "Watchlist",
    rated: "Rated Titles",
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">{titles[preset]}</h1>
          <p className="text-sm text-slate-400">
            Showing {items.length} of {total} titles
          </p>
        </div>

        <div className="flex items-center gap-2">
          {(preset === "rated" || preset === "watchlist") && (
            <button
              onClick={() => triggerPresetSync(preset === "watchlist" ? "watchlist" : "ratings")}
              disabled={syncing}
              className="flex h-9 items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 text-sm font-medium text-slate-950 hover:bg-amber-400 disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
              {syncing
                ? "Syncing..."
                : preset === "watchlist"
                  ? "Sync Watchlist"
                  : "Sync Ratings"}
            </button>
          )}
          <button
            onClick={() => setViewMode("grid")}
            className={`flex h-9 w-9 items-center justify-center rounded-lg ${viewMode === "grid" ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-300"}`}
            title="Grid view"
          >
            <LayoutGrid className="h-4 w-4" />
          </button>
          <button
            onClick={() => setViewMode("list")}
            className={`flex h-9 w-9 items-center justify-center rounded-lg ${viewMode === "list" ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-300"}`}
            title="List view"
          >
            <List className="h-4 w-4" />
          </button>
        </div>
      </div>

      {syncNotice && (
        <div
          className={`rounded-lg border px-3 py-2 text-sm ${
            syncNotice.kind === "error"
              ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
              : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
          }`}
        >
          {syncNotice.text}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search library & IMDb (title, year, or tt ID)..."
            className="w-full rounded-lg border border-slate-800 bg-slate-900 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-amber-500 focus:outline-none"
          />
        </div>

        {(preset === "all" || preset === "watchlist" || preset === "rated") && (
          <select
            value={mediaTypeFilter}
            onChange={(e) => setMediaTypeFilter(e.target.value)}
            className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100"
          >
            <option value="">All Types</option>
            <option value="movie">Movies</option>
            <option value="tv_series">TV Series</option>
            <option value="tv_episode">TV Episodes</option>
            <option value="video_game">Video Games</option>
            <option value="tv_movie">TV Movies</option>
            <option value="short">Shorts</option>
            <option value="video">Videos</option>
          </select>
        )}

        <select
          value={genre}
          onChange={(e) => setGenre(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        >
          <option value="">All Genres</option>
          {genres.map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>

        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        >
          <option value="activity_date">Date Rated / Added</option>
          <option value="rated_at">Date Rated</option>
          <option value="watchlist_added_at">Watchlist Added</option>
          <option value="title">Title</option>
          <option value="release_year">Release Year</option>
          <option value="user_rating">Your Rating</option>
          <option value="imdb_rating">IMDb Rating</option>
          <option value="updated_at">Recently Updated</option>
        </select>

        <button
          onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
          className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-200 hover:bg-slate-800"
        >
          {sortDir === "asc" ? "Asc ↑" : "Desc ↓"}
        </button>
      </div>

      {loading && items.length === 0 ? (
        <div className="py-12 text-center text-slate-400">Loading titles...</div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 py-12 text-center text-slate-400">
          No matching titles in your local library.
        </div>
      ) : viewMode === "grid" ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
          {items.map((m) => (
            <button
              key={m.id}
              onClick={() => openDetail(m.id)}
              className="group overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70 text-left transition hover:border-amber-500/60"
            >
              <div className="relative aspect-[2/3] w-full bg-slate-800">
                {m.poster_url && !brokenPosters.has(m.imdb_id) ? (
                  <img
                    src={m.poster_url}
                    alt={m.title}
                    loading="lazy"
                    onError={() => markBrokenPoster(m.imdb_id)}
                    className="h-full w-full object-cover transition group-hover:scale-105"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center text-slate-600">
                    <Film className="h-10 w-10" />
                  </div>
                )}
                {m.in_watchlist && (
                  <span className="absolute right-2 top-2 rounded-full bg-sky-500/90 p-1 text-slate-950">
                    <Bookmark className="h-3.5 w-3.5" />
                  </span>
                )}
                <span className="absolute bottom-2 left-2 rounded bg-slate-950/85 px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-slate-200">
                  {m.media_type.replace("_", " ")}
                </span>
              </div>
              <div className="p-3">
                <div className="line-clamp-1 font-medium text-slate-100">{m.title}</div>
                <div className="mt-1 flex items-center justify-between text-xs text-slate-400">
                  <span>{m.release_year ?? "—"}</span>
                  <span className="flex items-center gap-1 text-amber-400">
                    <Star className="h-3 w-3 fill-amber-400" />
                    {m.user_rating ?? m.imdb_rating ?? "—"}
                  </span>
                </div>
              </div>
            </button>
          ))}
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Year</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Your Rating</th>
                <th className="px-4 py-3">IMDb</th>
                <th className="px-4 py-3">Rated Date</th>
                {preset === "watchlist" && <th className="px-4 py-3">Added</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {items.map((m) => (
                <tr
                  key={m.id}
                  onClick={() => openDetail(m.id)}
                  className="cursor-pointer hover:bg-slate-800/50"
                >
                  <td className="px-4 py-3 font-medium text-slate-100">{m.title}</td>
                  <td className="px-4 py-3 text-slate-400">{m.release_year ?? "—"}</td>
                  <td className="px-4 py-3 text-slate-400">{m.media_type.replace("_", " ")}</td>
                  <td className="px-4 py-3 text-amber-400">{m.user_rating ?? "—"}</td>
                  <td className="px-4 py-3 text-slate-300">{m.imdb_rating ?? "—"}</td>
                  <td className="px-4 py-3 text-slate-400">{formatDate(m.rated_at)}</td>
                  {preset === "watchlist" && (
                    <td className="px-4 py-3 text-slate-400">{formatDate(m.watchlist_added_at)}</td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div ref={sentinelRef} className="py-3 text-center text-xs text-slate-500">
        {loadingMore
          ? "Loading more titles..."
          : page < totalPages
            ? "Scroll down for more"
            : items.length > 0
              ? `All ${total} titles loaded`
              : null}
      </div>

      {q.trim().length >= 2 && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-300">
            <Globe className="h-4 w-4" />
            IMDb Catalog Search Results
            {imdbSearching && <span className="text-xs font-normal text-slate-400">(searching...)</span>}
          </div>
          {!imdbSearching && imdbResults.length === 0 ? (
            <div className="text-xs text-slate-500">No IMDb catalog results found for "{q.trim()}".</div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {imdbResults.map((r) => (
                <a
                  key={r.imdb_id}
                  href={`https://www.imdb.com/title/${r.imdb_id}/`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 transition hover:border-amber-500/50"
                >
                  <div className="h-16 w-11 shrink-0 overflow-hidden rounded bg-slate-800">
                    {r.poster_url ? (
                      <img src={r.poster_url} alt={r.title} className="h-full w-full object-cover" />
                    ) : (
                      <div className="flex h-full items-center justify-center text-slate-600">
                        <Film className="h-5 w-5" />
                      </div>
                    )}
                  </div>
                  <div className="min-w-0 flex-1 text-xs">
                    <div className="line-clamp-1 font-medium text-slate-100">{r.title}</div>
                    <div className="text-slate-400">
                      {r.release_year ?? "—"} • {r.media_type.replace("_", " ")}
                    </div>
                    {r.cast && <div className="line-clamp-1 text-slate-500">{r.cast}</div>}
                  </div>
                </a>
              ))}
            </div>
          )}
        </div>
      )}

      {selected && (
        <div
          onClick={() => setSelected(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 p-6"
          >
            <button
              onClick={() => setSelected(null)}
              className="absolute right-4 top-4 rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
            <div className="flex flex-col gap-5 sm:flex-row">
              <div className="w-40 shrink-0 overflow-hidden rounded-lg bg-slate-800">
                {selected.poster_url && !brokenPosters.has(selected.imdb_id) ? (
                  <img
                    src={selected.poster_url}
                    alt={selected.title}
                    onError={() => markBrokenPoster(selected.imdb_id)}
                    className="w-full object-cover"
                  />
                ) : (
                  <div className="flex aspect-[2/3] items-center justify-center text-slate-600">
                    <Film className="h-12 w-12" />
                  </div>
                )}
              </div>
              <div className="space-y-2 text-sm">
                <h2 className="text-xl font-bold text-white">
                  {selected.title} {selected.release_year ? `(${selected.release_year})` : ""}
                </h2>
                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">{selected.imdb_id}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                    {selected.media_type.replace("_", " ")}
                  </span>
                  {selected.runtime_minutes && (
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                      {selected.runtime_minutes} min
                    </span>
                  )}
                  {selected.in_watchlist && (
                    <span className="rounded bg-sky-500/20 px-2 py-0.5 text-sky-300">In Watchlist</span>
                  )}
                </div>
                {selected.directors && selected.directors.length > 0 && (
                  <div className="text-xs text-slate-300">
                    <span className="text-slate-400">Director(s): </span>
                    {selected.directors.join(", ")}
                  </div>
                )}
                <div className="flex flex-wrap gap-4 pt-1">
                  <div>
                    <span className="text-slate-400">Your Rating: </span>
                    <span className="font-semibold text-amber-400">{selected.user_rating ?? "—"}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">IMDb: </span>
                    <span className="font-semibold text-slate-200">{selected.imdb_rating ?? "—"}</span>
                  </div>
                  {selected.rated_at && (
                    <div>
                      <span className="text-slate-400">Rated: </span>
                      <span className="font-medium text-slate-200">{formatDate(selected.rated_at)}</span>
                    </div>
                  )}
                  {selected.watchlist_added_at && (
                    <div>
                      <span className="text-slate-400">Added to Watchlist: </span>
                      <span className="font-medium text-slate-200">{formatDate(selected.watchlist_added_at)}</span>
                    </div>
                  )}
                </div>
                {selected.genres.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {selected.genres.map((g) => (
                      <span key={g} className="rounded-full border border-slate-700 px-2.5 py-0.5 text-xs text-slate-300">
                        {g}
                      </span>
                    ))}
                  </div>
                )}
                {selected.plot && <p className="pt-2 text-slate-300">{selected.plot}</p>}
                <div className="pt-2">
                  <a
                    href={`https://www.imdb.com/title/${selected.imdb_id}/`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-block text-amber-400 hover:underline"
                  >
                    Open on IMDb ↗
                  </a>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
