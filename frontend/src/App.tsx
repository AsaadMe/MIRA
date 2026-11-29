import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bookmark,
  Clapperboard,
  Film,
  FolderSync,
  Gamepad2,
  Menu,
  Settings,
  Sparkles,
  Star,
  Tv,
  X,
} from "lucide-react";
import { api } from "./api";
import type { LibraryCounts } from "./types";
import { DashboardPage } from "./pages/DashboardPage";
import { ImportExportPage } from "./pages/ImportExportPage";
import { JobsSyncPage } from "./pages/JobsSyncPage";
import { LibraryPage } from "./pages/LibraryPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TasteMatchPage } from "./pages/TasteMatchPage";

type Route =
  | "dashboard"
  | "taste_match"
  | "all"
  | "movies"
  | "tv_series"
  | "video_game"
  | "rated"
  | "watchlist"
  | "import_export"
  | "jobs"
  | "settings";

const NAV: { id: Route; path: string; label: string; icon: React.ComponentType<{ className?: string }>; accent?: boolean }[] = [
  { id: "dashboard", path: "/", label: "Dashboard", icon: BarChart3 },
  { id: "taste_match", path: "/what-to-watch", label: "What to Watch", icon: Sparkles, accent: true },
  { id: "all", path: "/titles", label: "All Titles", icon: Clapperboard },
  { id: "movies", path: "/movies", label: "Movies", icon: Film },
  { id: "tv_series", path: "/series", label: "TV Series", icon: Tv },
  { id: "video_game", path: "/games", label: "Games", icon: Gamepad2 },
  { id: "rated", path: "/ratings", label: "Ratings", icon: Star },
  { id: "watchlist", path: "/watchlist", label: "Watchlist", icon: Bookmark },
  { id: "import_export", path: "/import-export", label: "Imports & Exports", icon: FolderSync },
  { id: "jobs", path: "/jobs", label: "Jobs & Sync", icon: Activity },
  { id: "settings", path: "/settings", label: "Settings", icon: Settings },
];

function routeFromPath(pathname: string): Route {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return NAV.find((n) => n.path === normalized)?.id ?? "dashboard";
}

export default function App() {
  const [route, setRoute] = useState<Route>(() => routeFromPath(window.location.pathname));
  const [counts, setCounts] = useState<LibraryCounts | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onPopState = () => setRoute(routeFromPath(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigate = (next: Route) => {
    const targetPath = NAV.find((n) => n.id === next)?.path ?? "/";
    if (window.location.pathname !== targetPath) {
      window.history.pushState(null, "", targetPath);
    }
    setRoute(next);
    setMobileOpen(false);
  };

  useEffect(() => {
    let active = true;
    const loadCounts = () => {
      api
        .getLibraryCounts()
        .then((c) => {
          if (active) setCounts(c);
        })
        .catch(() => {});
    };
    loadCounts();
    const timer = setInterval(loadCounts, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [route]);

  const countForRoute = (id: Route): number | undefined => {
    if (!counts) return undefined;
    if (id === "all" || id === "movies" || id === "tv_series" || id === "video_game" || id === "rated" || id === "watchlist") {
      return counts[id];
    }
    return undefined;
  };

  const activeLabel = NAV.find((n) => n.id === route)?.label ?? "Dashboard";

  const renderNavButtons = (showLabels: boolean) =>
    NAV.map((item) => {
      const Icon = item.icon;
      const active = route === item.id;
      const count = countForRoute(item.id);
      return (
        <button
          key={item.id}
          title={item.label}
          onClick={() => navigate(item.id)}
          className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
            showLabels ? "" : "md:justify-center lg:justify-start"
          } ${
            item.accent
              ? active
                ? "bg-emerald-400 font-semibold text-slate-950 shadow-sm"
                : "border border-emerald-400/40 bg-[rgb(22_198_127_/_0.19)] font-medium text-emerald-200 hover:bg-[rgb(22_198_127_/_0.30)] hover:text-white"
              : active
                ? "bg-amber-500/15 font-medium text-amber-400"
                : "text-stone-300 hover:bg-slate-800/70 hover:text-white"
          }`}
        >
          <Icon className="h-4 w-4 shrink-0" />
          <span className={`truncate ${showLabels ? "" : "hidden lg:inline"}`}>{item.label}</span>
          {count !== undefined && (
            <span
              className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums ${
                showLabels ? "" : "hidden lg:inline-block"
              } ${active ? "bg-amber-500/20 text-amber-200" : "bg-slate-800/90 text-stone-200"}`}
            >
              {count.toLocaleString()}
            </span>
          )}
        </button>
      );
    });

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-stone-100 md:flex-row">
      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-900/95 backdrop-blur md:hidden">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2.5">
            <Clapperboard className="h-5 w-5 text-amber-400" />
            <span className="text-base font-bold tracking-tight text-white">MIRA</span>
            <span className="text-xs text-slate-400">/ {activeLabel}</span>
          </div>
          <button
            type="button"
            aria-label="Toggle navigation"
            onClick={() => setMobileOpen((o) => !o)}
            className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-200 hover:bg-slate-700"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
        {mobileOpen && (
          <nav className="space-y-1 border-t border-slate-800 px-3 py-3">{renderNavButtons(true)}</nav>
        )}
      </header>

      {/* Tablet (icons) & Desktop (full) sidebar */}
      <aside className="hidden shrink-0 flex-col border-r border-slate-700/80 bg-slate-900/70 p-2 md:sticky md:top-0 md:flex md:h-screen md:w-16 md:overflow-y-auto lg:w-60 lg:p-4">
        <div className="mb-6 flex items-center justify-center gap-2.5 px-1 lg:justify-start lg:px-2">
          <Clapperboard className="h-6 w-6 shrink-0 text-amber-400" />
          <div className="hidden lg:block">
            <div className="text-lg font-bold tracking-tight text-white">MIRA</div>
            <div className="text-[10px] uppercase tracking-wider text-stone-400">
              Media Insights &amp; Analytics
            </div>
          </div>
        </div>
        <nav className="space-y-1">{renderNavButtons(false)}</nav>
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
        {route === "dashboard" && <DashboardPage />}
        {route === "taste_match" && <TasteMatchPage />}
        {(route === "all" ||
          route === "movies" ||
          route === "tv_series" ||
          route === "video_game" ||
          route === "rated" ||
          route === "watchlist") && <LibraryPage preset={route} />}
        {route === "import_export" && <ImportExportPage />}
        {route === "jobs" && <JobsSyncPage />}
        {route === "settings" && <SettingsPage />}
      </main>
    </div>
  );
}
