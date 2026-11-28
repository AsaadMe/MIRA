import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bookmark,
  Clapperboard,
  Film,
  FolderSync,
  Gamepad2,
  Settings,
  Star,
  Tv,
} from "lucide-react";
import { api } from "./api";
import type { LibraryCounts } from "./types";
import { DashboardPage } from "./pages/DashboardPage";
import { ImportExportPage } from "./pages/ImportExportPage";
import { JobsSyncPage } from "./pages/JobsSyncPage";
import { LibraryPage } from "./pages/LibraryPage";
import { SettingsPage } from "./pages/SettingsPage";

type Route =
  | "dashboard"
  | "all"
  | "movies"
  | "tv_series"
  | "video_game"
  | "rated"
  | "watchlist"
  | "import_export"
  | "jobs"
  | "settings";

const NAV: { id: Route; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "all", label: "All Titles", icon: Clapperboard },
  { id: "movies", label: "Movies", icon: Film },
  { id: "tv_series", label: "TV Series", icon: Tv },
  { id: "video_game", label: "Games", icon: Gamepad2 },
  { id: "rated", label: "Ratings", icon: Star },
  { id: "watchlist", label: "Watchlist", icon: Bookmark },
  { id: "import_export", label: "Imports & Exports", icon: FolderSync },
  { id: "jobs", label: "Jobs & Sync", icon: Activity },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function App() {
  const [route, setRoute] = useState<Route>("dashboard");
  const [counts, setCounts] = useState<LibraryCounts | null>(null);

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

  return (
    <div className="flex min-h-screen bg-slate-950 text-stone-100">
      <aside className="w-60 shrink-0 border-r border-slate-700/80 bg-slate-900/70 p-4">
        <div className="mb-6 flex items-center gap-2.5 px-2">
          <Clapperboard className="h-6 w-6 text-amber-400" />
          <div>
            <div className="text-lg font-bold tracking-tight text-white">MIRA</div>
            <div className="text-[10px] uppercase tracking-wider text-stone-400">
              Media Insights &amp; Analytics
            </div>
          </div>
        </div>
        <nav className="space-y-1">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = route === item.id;
            const count = countForRoute(item.id);
            return (
              <button
                key={item.id}
                onClick={() => setRoute(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-amber-500/15 font-medium text-amber-400"
                    : "text-stone-300 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
                {count !== undefined && (
                  <span
                    className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums ${
                      active ? "bg-amber-500/20 text-amber-200" : "bg-slate-800/90 text-stone-200"
                    }`}
                  >
                    {count.toLocaleString()}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </aside>

      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        {route === "dashboard" && <DashboardPage />}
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
