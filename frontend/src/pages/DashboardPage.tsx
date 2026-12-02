import { useCallback, useEffect, useMemo, useState } from "react";
import { Calendar, Film, RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { getSavedTheme, getThemeOption } from "../theme";
import type {
  ActivityCalendar,
  ActivityHeatmapDay,
  AnalyticsInsights,
  AnalyticsOverview,
  GenreStat,
  RatingBucket,
  TimelinePoint,
  YearSummary,
} from "../types";

function buildHeatmapWeeks(days: ActivityHeatmapDay[]): (ActivityHeatmapDay | null)[][] {
  if (days.length === 0) return [];
  const firstDate = new Date(`${days[0].date}T00:00:00Z`);
  // Saturday=0 .. Friday=6
  const startOffset = (firstDate.getUTCDay() + 1) % 7;
  const cells: (ActivityHeatmapDay | null)[] = Array.from({ length: startOffset }, () => null);
  cells.push(...days);
  while (cells.length % 7 !== 0) cells.push(null);

  const weeks: (ActivityHeatmapDay | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) {
    weeks.push(cells.slice(i, i + 7));
  }
  return weeks;
}

function heatmapCellClass(count: number): string {
  if (count === 0) return "bg-slate-800/80";
  if (count === 1) return "bg-amber-500/35";
  if (count <= 3) return "bg-amber-500/65";
  return "bg-amber-400";
}

export function DashboardPage() {
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const [years, setYears] = useState<number[]>([]);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [ratings, setRatings] = useState<RatingBucket[]>([]);
  const [genres, setGenres] = useState<GenreStat[]>([]);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [insights, setInsights] = useState<AnalyticsInsights | null>(null);
  const [activityCal, setActivityCal] = useState<ActivityCalendar | null>(null);
  const [yearSummary, setYearSummary] = useState<YearSummary | null>(null);
  const [brokenPosters, setBrokenPosters] = useState<Set<string>>(new Set());
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const markBrokenPoster = (imdbId: string) => {
    setBrokenPosters((prev) => {
      if (prev.has(imdbId)) return prev;
      const next = new Set(prev);
      next.add(imdbId);
      return next;
    });
  };

  const loadDashboard = useCallback((year: number | null) => {
    return api
      .getDashboard(year)
      .then((d) => {
        setOverview(d.overview);
        setRatings(d.ratings);
        setGenres(d.genres);
        setTimeline(d.timeline);
        setInsights(d.insights);
        setActivityCal(d.activity_calendar ?? null);
        setYears(d.years ?? []);
        setYearSummary(d.year_summary ?? null);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    loadDashboard(selectedYear);
  }, [loadDashboard, selectedYear]);

  const heatmapWeeks = useMemo(
    () => buildHeatmapWeeks(activityCal?.heatmap ?? []),
    [activityCal?.heatmap]
  );

  const handleRefresh = async () => {
    setRefreshing(true);
    setError(null);
    try {
      const res = await api.refreshAnalytics();
      const timer = setInterval(async () => {
        try {
          const job = await api.getJob(res.job_id);
          if (job.status === "completed") {
            clearInterval(timer);
            await loadDashboard(selectedYear);
            setRefreshing(false);
          } else if (job.status === "failed") {
            clearInterval(timer);
            setError(job.error_message || "Analytics refresh failed");
            setRefreshing(false);
          }
        } catch {
          clearInterval(timer);
          setRefreshing(false);
        }
      }, 600);
    } catch (e: unknown) {
      setError((e as Error).message);
      setRefreshing(false);
    }
  };

  if (error) return <div className="p-6 text-rose-400">Failed to load dashboard: {error}</div>;
  if (!overview) return <div className="p-6 text-slate-400">Loading dashboard...</div>;

  const theme = getThemeOption(getSavedTheme());
  const hours = Math.round(overview.total_runtime_minutes / 60);
  const cards = [
    { label: "Rated Titles", value: overview.total_rated },
    { label: "Watchlist", value: overview.total_watchlist },
    {
      label: "Movies / Series / Games",
      value: `${overview.total_movies}/${overview.total_series}/${overview.total_games ?? 0}`,
      compact: true,
    },
    { label: "Avg Personal Rating", value: overview.avg_user_rating ?? "—" },
    { label: "Avg IMDb Rating", value: overview.avg_imdb_rating ?? "—" },
    { label: "Watched Runtime", value: `${hours} hrs` },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Analytics Dashboard</h1>
          <p className="text-sm text-slate-400">
            Overview, statistics, and trivia from your personal collection
            {insights?.computed_at && (
              <span> • Cached {new Date(insights.computed_at).toLocaleString()}</span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex h-9 items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5">
            <Calendar className="h-4 w-4 shrink-0 text-amber-400" />
            <select
              aria-label="Year in Review"
              value={selectedYear ?? "all"}
              onChange={(e) => setSelectedYear(e.target.value === "all" ? null : Number(e.target.value))}
              className="bg-transparent text-sm font-medium text-slate-100 focus:outline-none"
            >
              <option value="all" className="bg-slate-900">
                All-Time
              </option>
              {years.map((y) => (
                <option key={y} value={y} className="bg-slate-900">
                  {y} Wrapped
                </option>
              ))}
            </select>
          </div>
          <button
            disabled={refreshing}
            onClick={handleRefresh}
            className="flex h-9 items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3.5 text-sm font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Refreshing..." : "Refresh Analytics"}
          </button>
        </div>
      </div>

      {/* Year in Review Banner */}
      {yearSummary && !yearSummary.empty && (
        <div className="rounded-xl border border-amber-500/40 bg-gradient-to-br from-amber-500/10 via-slate-900/90 to-slate-900 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold uppercase tracking-wider text-amber-300">
              {yearSummary.year} Year in Review
            </h2>
            <span className="text-sm text-slate-300">
              {yearSummary.total_rated} titles rated • {yearSummary.total_hours ?? 0} hrs watched • avg{" "}
              {yearSummary.avg_user_rating ?? "—"}
            </span>
          </div>
          <div className="grid gap-3 lg:grid-cols-2">
            {yearSummary.top_rated && yearSummary.top_rated.length > 0 && (
              <div className="rounded-lg border border-emerald-500/30 bg-slate-950/60 p-3.5">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                  3 Best Rated in {yearSummary.year}
                </div>
                <div className="space-y-2">
                  {yearSummary.top_rated.map((item) => (
                    <div key={`best-${item.imdb_id}`} className="flex items-center gap-2.5">
                      <div className="h-11 w-8 shrink-0 overflow-hidden rounded bg-slate-800">
                        {!brokenPosters.has(item.imdb_id) ? (
                          <img
                            src={`/api/posters/${item.imdb_id}.jpg`}
                            alt={item.title}
                            loading="lazy"
                            onError={() => markBrokenPoster(item.imdb_id)}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center text-slate-600">
                            <Film className="h-3.5 w-3.5" />
                          </div>
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium text-white">
                          {item.title} {item.release_year ? `(${item.release_year})` : ""}
                        </div>
                        <div className="text-sm text-slate-400">{item.rated_at ?? ""}</div>
                      </div>
                      <span className="shrink-0 rounded bg-emerald-500/15 px-2 py-0.5 text-sm font-semibold text-emerald-300">
                        ★ {item.rating}/10
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {yearSummary.worst_rated && yearSummary.worst_rated.length > 0 && (
              <div className="rounded-lg border border-rose-500/30 bg-slate-950/60 p-3.5">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-rose-300">
                  3 Worst Rated in {yearSummary.year}
                </div>
                <div className="space-y-2">
                  {yearSummary.worst_rated.map((item) => (
                    <div key={`worst-${item.imdb_id}`} className="flex items-center gap-2.5">
                      <div className="h-11 w-8 shrink-0 overflow-hidden rounded bg-slate-800">
                        {!brokenPosters.has(item.imdb_id) ? (
                          <img
                            src={`/api/posters/${item.imdb_id}.jpg`}
                            alt={item.title}
                            loading="lazy"
                            onError={() => markBrokenPoster(item.imdb_id)}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center text-slate-600">
                            <Film className="h-3.5 w-3.5" />
                          </div>
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium text-white">
                          {item.title} {item.release_year ? `(${item.release_year})` : ""}
                        </div>
                        <div className="text-sm text-slate-400">{item.rated_at ?? ""}</div>
                      </div>
                      <span className="shrink-0 rounded bg-rose-500/15 px-2 py-0.5 text-sm font-semibold text-rose-300">
                        ★ {item.rating}/10
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {yearSummary.top_genres && yearSummary.top_genres.length > 0 && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-xs uppercase tracking-wider text-slate-400">Top Genres</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {yearSummary.top_genres.slice(0, 5).map((g) => (
                    <span key={g.name} className="rounded bg-slate-800 px-2 py-0.5 text-sm text-slate-200">
                      {g.name} ({g.count})
                    </span>
                  ))}
                </div>
              </div>
            )}
            {yearSummary.top_directors && yearSummary.top_directors.length > 0 && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-xs uppercase tracking-wider text-slate-400">Top Directors</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {yearSummary.top_directors.slice(0, 4).map((d) => (
                    <span key={d.name} className="rounded bg-slate-800 px-2 py-0.5 text-sm text-slate-200">
                      {d.name} ({d.count})
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {cards.map((c) => (
          <div key={c.label} className="rounded-lg border border-slate-700/70 border-l-2 border-l-amber-400 bg-slate-900 p-4">
            <div className="text-xs uppercase tracking-wider text-stone-400">{c.label}</div>
            <div
              className={`mt-1.5 whitespace-nowrap font-mono font-semibold tabular-nums text-amber-400 ${
                c.compact ? "text-lg xl:text-xl" : "text-2xl"
              }`}
            >
              {c.value}
            </div>
          </div>
        ))}
      </div>

      {/* Existing 3 Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
            Personal Rating Distribution (1–10)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={ratings}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="rating" stroke="#94a3b8" />
                <YAxis stroke="#94a3b8" allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }} />
                <Bar dataKey="count" fill={theme.chartPrimary} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
            Top Genres
          </h2>
          <div style={{ height: Math.max(260, genres.length * 28) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={genres} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="genre"
                  stroke="#94a3b8"
                  width={115}
                  interval={0}
                  tick={{ fontSize: 13 }}
                />
                <Tooltip contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }} />
                <Bar dataKey="count" fill={theme.chartSecondary} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
          Ratings Over Time
        </h2>
        {timeline.length === 0 ? (
          <div className="py-10 text-center text-sm text-slate-500">
            No dated ratings yet. Import an IMDb CSV to see timeline trends.
          </div>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timeline}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="period" stroke="#94a3b8" />
                <YAxis stroke="#94a3b8" allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }} />
                <Area type="monotone" dataKey="count" stroke={theme.chartTertiary} fill={theme.chartTertiary} fillOpacity={0.25} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Rating Activity Heatmap & Day-of-Week */}
      {activityCal && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold uppercase tracking-wider text-slate-300">
                Rating Activity Calendar ({activityCal.start_date} → {activityCal.end_date})
              </h2>
              <div className="flex items-center gap-1.5 text-xs text-slate-400">
                <span>Less</span>
                <span className="h-2.5 w-2.5 rounded-sm bg-slate-800/80" />
                <span className="h-2.5 w-2.5 rounded-sm bg-amber-500/35" />
                <span className="h-2.5 w-2.5 rounded-sm bg-amber-500/65" />
                <span className="h-2.5 w-2.5 rounded-sm bg-amber-400" />
                <span>More</span>
              </div>
            </div>
            <div className="flex items-stretch gap-2">
              <div className="grid shrink-0 grid-rows-7 gap-[2px] text-[11px] leading-none text-slate-400">
                {["Sat", "", "Mon", "", "Wed", "", "Fri"].map((label, idx) => (
                  <div key={idx} className="flex items-center justify-end pr-1">
                    {label}
                  </div>
                ))}
              </div>
              <div
                className="grid flex-1 gap-[2px]"
                style={{ gridTemplateColumns: `repeat(${Math.max(1, heatmapWeeks.length)}, minmax(0, 1fr))` }}
              >
                {heatmapWeeks.map((week, wi) => (
                  <div key={wi} className="flex flex-col gap-[2px]">
                    {week.map((day, di) =>
                      day ? (
                        <div
                          key={day.date}
                          title={`${day.date}: ${day.count} rated${day.titles.length ? ` (${day.titles.join(", ")})` : ""}`}
                          className={`aspect-square w-full rounded-[2px] ${heatmapCellClass(day.count)}`}
                        />
                      ) : (
                        <div key={`pad-${wi}-${di}`} className="aspect-square w-full" />
                      )
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-slate-300">
              By Day of Week
            </h2>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activityCal.day_of_week}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="day" stroke="#94a3b8" tick={{ fontSize: 12 }} />
                  <YAxis stroke="#94a3b8" allowDecimals={false} width={32} />
                  <Tooltip contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }} />
                  <Bar dataKey="count" fill={theme.chartPrimary} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Deep Trivia & Statistical Analytics */}
      {insights && !insights.empty && insights.stats && (
        <>
          {/* 17. Personal Taste Profile */}
          {insights.taste_profile && insights.taste_profile.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-5">
              <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-amber-300">
                Personal Taste Profile &amp; Trivia
              </h2>
              <ul className="grid gap-2 text-sm text-slate-200 sm:grid-cols-2">
                {insights.taste_profile.map((line, i) => (
                  <li key={i} className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2">
                    {line}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* 1 & 2. Rating Statistics & Distribution Share */}
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
                Descriptive Rating Statistics
              </h2>
              <div className="grid grid-cols-3 gap-3 text-sm">
                {[
                  ["Mean", insights.stats.mean],
                  ["Median", insights.stats.median],
                  ["Mode", insights.stats.modes.join(", ")],
                  ["Min / Max", `${insights.stats.min} / ${insights.stats.max}`],
                  ["Q1 / Q3", `${insights.stats.q1} / ${insights.stats.q3}`],
                  ["IQR", insights.stats.iqr],
                  ["Std Dev", insights.stats.std_dev],
                  ["Variance", insights.stats.variance],
                  ["Skewness", insights.stats.skewness ?? "—"],
                ].map(([k, v]) => (
                  <div key={String(k)} className="rounded-lg bg-slate-950/70 p-3">
                    <div className="text-sm text-slate-400">{k}</div>
                    <div className="mt-1 font-semibold text-white">{v}</div>
                  </div>
                ))}
              </div>
              {insights.distribution_summary && (
                <div className="mt-4 flex flex-wrap gap-3 text-sm text-slate-300">
                  <span>
                    Most frequent: <strong className="text-amber-400">{insights.distribution_summary.most_frequent.rating}/10</strong> ({insights.distribution_summary.most_frequent.pct}%)
                  </span>
                  <span>•</span>
                  <span>
                    Least frequent: <strong>{insights.distribution_summary.least_frequent.rating}/10</strong> ({insights.distribution_summary.least_frequent.pct}%)
                  </span>
                  <span>•</span>
                  <span>
                    Extremes (1–2 &amp; 9–10): <strong>{(insights.distribution_summary.high_extreme_pct + insights.distribution_summary.low_extreme_pct).toFixed(1)}%</strong>
                  </span>
                </div>
              )}
            </div>

            {/* 3 & 15. You vs IMDb */}
            {insights.imdb_comparison && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
                  You vs. IMDb &amp; Polarization
                </h2>
                <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                  {[
                    ["Avg Difference", insights.imdb_comparison.avg_diff !== null ? `${insights.imdb_comparison.avg_diff > 0 ? "+" : ""}${insights.imdb_comparison.avg_diff}` : "—"],
                    ["Mean Abs Diff", insights.imdb_comparison.mae ?? "—"],
                    ["Pearson Correlation", insights.imdb_comparison.pearson_r ?? "—"],
                    ["Disagreements (≥2 pts)", insights.imdb_comparison.disagreement_pct !== null ? `${insights.imdb_comparison.disagreement_pct}%` : "—"],
                    ["Within ±1 pt", insights.imdb_comparison.within_one_pct !== null ? `${insights.imdb_comparison.within_one_pct}%` : "—"],
                    ["Middle Ratings (5–7)", `${insights.distribution_summary?.mid_pct ?? 0}%`],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="rounded-lg bg-slate-950/70 p-3">
                      <div className="text-sm text-slate-400">{k}</div>
                      <div className="mt-1 font-semibold text-sky-400">{v}</div>
                    </div>
                  ))}
                </div>
                {insights.distribution && (
                  <div className="mt-4 flex flex-wrap gap-1.5 text-sm">
                    {insights.distribution.map((d) => (
                      <span key={d.rating} className="rounded bg-slate-950 px-2 py-1 text-slate-300">
                        {d.rating}★: <strong>{d.count}</strong> ({d.pct}%)
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 13. Biggest Disagreements */}
          {insights.imdb_comparison && (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-emerald-300">
                  You Loved, IMDb Rated Lower
                </h2>
                <div className="space-y-2 text-sm">
                  {insights.imdb_comparison.biggest_loves.map((m) => (
                    <div key={m.imdb_id} className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-2">
                      <span className="truncate pr-2 text-slate-200">{m.title} ({m.release_year ?? "—"})</span>
                      <span className="shrink-0 text-sm text-emerald-400">
                        You {m.user_rating} vs IMDb {m.imdb_rating} (+{m.diff})
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-rose-300">
                  You Disliked, IMDb Rated Higher
                </h2>
                <div className="space-y-2 text-sm">
                  {insights.imdb_comparison.biggest_hates.map((m) => (
                    <div key={m.imdb_id} className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-2">
                      <span className="truncate pr-2 text-slate-200">{m.title} ({m.release_year ?? "—"})</span>
                      <span className="shrink-0 text-sm text-rose-400">
                        You {m.user_rating} vs IMDb {m.imdb_rating} ({m.diff})
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 4, 5, 6, 16. Activity Patterns & Evolution Over Time */}
          {insights.activity && (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Rating Activity &amp; Evolution
                </h2>
                <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                  {[
                    ["Active Rating Days", insights.activity.active_days],
                    ["Avg / Active Day", insights.activity.avg_per_active_day],
                    ["Longest Streak", `${insights.activity.longest_streak_days} days`],
                    ["Longest Gap", `${insights.activity.longest_gap_days} days`],
                    ["First 25% Avg", insights.activity.first_25_avg ?? "—"],
                    ["Last 25% Avg", insights.activity.last_25_avg ?? "—"],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="rounded-lg bg-slate-950/70 p-3">
                      <div className="text-sm text-slate-400">{k}</div>
                      <div className="mt-1 font-semibold text-purple-300">{v}</div>
                    </div>
                  ))}
                </div>
                {insights.activity.busiest_days.length > 0 && (
                  <div className="mt-4">
                    <div className="mb-2 text-sm uppercase text-slate-400">Busiest Rating Days</div>
                    <div className="flex flex-wrap gap-2 text-sm">
                      {insights.activity.busiest_days.map((d) => (
                        <span key={d.date} className="rounded bg-slate-950 px-2.5 py-1 text-slate-200">
                          {d.date}: <strong>{d.count}</strong> ratings
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-4 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Average Rating &amp; Volume by Year
                </h2>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={insights.activity.by_year}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="year" stroke="#94a3b8" />
                      <YAxis domain={[1, 10]} stroke="#94a3b8" />
                      <Tooltip contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }} />
                      <Line type="monotone" dataKey="avg_rating" name="Avg Rating" stroke={theme.chartPrimary} strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* 7 & 8. Release Decade & Movie Age */}
          {insights.decades_and_age && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold uppercase tracking-wider text-slate-300">
                  Release Decade &amp; Media Age Analysis
                </h2>
                <div className="flex flex-wrap gap-3 text-sm text-slate-300">
                  <span>Pre-2000 avg: <strong>{insights.decades_and_age.pre_2000_avg ?? "—"}</strong></span>
                  <span>2000+ avg: <strong>{insights.decades_and_age.post_2000_avg ?? "—"}</strong></span>
                  <span>Age–Rating r: <strong>{insights.decades_and_age.age_rating_corr ?? "—"}</strong></span>
                  <span>Partial r (ctrl IMDb): <strong>{insights.decades_and_age.age_rating_partial_corr_imdb ?? "—"}</strong></span>
                </div>
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={insights.decades_and_age.by_decade}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="decade" stroke="#94a3b8" />
                    <YAxis domain={[0, 10]} stroke="#94a3b8" />
                    <Tooltip
                      contentStyle={{ backgroundColor: theme.tooltipBg, borderColor: "#334155" }}
                      labelFormatter={(label, payload) => {
                        const count = payload?.[0]?.payload?.count;
                        return count !== undefined ? `${label} (${count} titles)` : String(label);
                      }}
                    />
                    <Bar dataKey="avg_rating" name="Your Avg" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="avg_imdb" name="IMDb Avg" fill="#64748b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* 9 & 10. Genre Preferences & Extremes */}
          {insights.genres && (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Favorite vs. Least Favorite Genres (min {insights.genres.min_sample_size} titles)
                </h2>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <div className="mb-2 text-sm text-emerald-400">Highest Rated</div>
                    <div className="space-y-1.5 text-sm">
                      {insights.genres.favorites.map((g) => (
                        <div key={g.genre} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span>{g.genre} ({g.count})</span>
                          <strong className="text-emerald-400">{g.avg_rating}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div>
                    <div className="mb-2 text-sm text-rose-400">Lowest Rated</div>
                    <div className="space-y-1.5 text-sm">
                      {insights.genres.least_favorites.map((g) => (
                        <div key={g.genre} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span>{g.genre} ({g.count})</span>
                          <strong className="text-rose-400">{g.avg_rating}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Genre-Specific Extreme Rating Tendencies
                </h2>
                <div className="grid gap-4 sm:grid-cols-2 text-sm">
                  <div>
                    <div className="mb-2 text-amber-400">Most 9–10 Ratings</div>
                    <div className="space-y-1.5">
                      {insights.genres.high_extreme_genres.map((g) => (
                        <div key={g.genre} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span>{g.genre}</span>
                          <span>{g.high_extreme_pct}% ({g.high_lift >= 0 ? "+" : ""}{g.high_lift}%)</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div>
                    <div className="mb-2 text-rose-400">Most 1–2 Ratings</div>
                    <div className="space-y-1.5">
                      {insights.genres.low_extreme_genres.map((g) => (
                        <div key={g.genre} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span>{g.genre}</span>
                          <span>{g.low_extreme_pct}% ({g.low_lift >= 0 ? "+" : ""}{g.low_lift}%)</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 11, 12, 14. Media Types, Extreme Clubs & Directors Note */}
          <div className="grid gap-6 lg:grid-cols-2">
            {insights.media_types && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Media-Type Comparison
                </h2>
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2">Type</th>
                      <th className="py-2">Count</th>
                      <th className="py-2">Your Avg</th>
                      <th className="py-2">IMDb Avg</th>
                      <th className="py-2">10s / 1s</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {insights.media_types.map((mt) => (
                      <tr key={mt.media_type}>
                        <td className="py-2 uppercase text-slate-200">{mt.media_type.replace("_", " ")}</td>
                        <td className="py-2 text-slate-300">{mt.count}</td>
                        <td className="py-2 font-semibold text-amber-400">{mt.avg_user_rating}</td>
                        <td className="py-2 text-slate-400">{mt.avg_imdb_rating ?? "—"}</td>
                        <td className="py-2 text-slate-300">{mt.ten_count} / {mt.one_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {insights.extreme_clubs && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <h2 className="mb-3 text-base font-semibold uppercase tracking-wider text-slate-300">
                  Extreme Rating Clubs (10/10 &amp; 1/10)
                </h2>
                <div className="grid gap-4 sm:grid-cols-2 text-sm">
                  <div>
                    <div className="mb-2 font-semibold text-amber-400">
                      10/10 Club — {insights.extreme_clubs.ten_club.count} ({insights.extreme_clubs.ten_club.pct}%)
                    </div>
                    <ul className="space-y-1 text-slate-300">
                      {insights.extreme_clubs.ten_club.notable.map((m) => (
                        <li key={m.imdb_id} className="truncate">
                          • {m.title} ({m.release_year ?? "—"})
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-2 font-semibold text-rose-400">
                      1/10 Club — {insights.extreme_clubs.one_club.count} ({insights.extreme_clubs.one_club.pct}%)
                    </div>
                    <ul className="space-y-1 text-slate-300">
                      {insights.extreme_clubs.one_club.notable.map((m) => (
                        <li key={m.imdb_id} className="truncate">
                          • {m.title} ({m.release_year ?? "—"})
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* 12. Favorite & Disliked Directors */}
          {insights.directors && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold uppercase tracking-wider text-slate-300">
                  Director Preferences &amp; Trivia
                </h2>
                <span className="text-sm text-slate-400">
                  {insights.directors.available
                    ? `${insights.directors.coverage_count} rated titles matched • min ${insights.directors.min_sample_size} films`
                    : "No director metadata loaded yet"}
                </span>
              </div>
              {!insights.directors.available ? (
                <p className="text-sm text-slate-400">
                  Go to <strong>Jobs &amp; Sync</strong> and click <strong>Fetch Posters &amp; Directors</strong>, then click <strong>Refresh Analytics</strong> to see your favorite and disliked directors.
                </p>
              ) : (
                <div className="grid gap-4 md:grid-cols-3 text-sm">
                  <div>
                    <div className="mb-2 font-semibold text-emerald-400">Favorite Directors</div>
                    <div className="space-y-1.5">
                      {(insights.directors.favorites ?? []).map((d) => (
                        <div key={d.director} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span className="truncate pr-2">{d.director} ({d.count})</span>
                          <strong className="shrink-0 text-emerald-400">{d.avg_rating}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div>
                    <div className="mb-2 font-semibold text-rose-400">Least Favorite Directors</div>
                    <div className="space-y-1.5">
                      {(insights.directors.disliked ?? []).map((d) => (
                        <div key={d.director} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span className="truncate pr-2">{d.director} ({d.count})</span>
                          <strong className="shrink-0 text-rose-400">{d.avg_rating}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div>
                    <div className="mb-2 font-semibold text-amber-400">Most Watched Directors</div>
                    <div className="space-y-1.5">
                      {(insights.directors.most_watched ?? []).map((d) => (
                        <div key={d.director} className="flex justify-between rounded bg-slate-950/70 px-2.5 py-1.5">
                          <span className="truncate pr-2">{d.director}</span>
                          <span className="shrink-0 text-amber-300">{d.count} films ({d.avg_rating}★)</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
