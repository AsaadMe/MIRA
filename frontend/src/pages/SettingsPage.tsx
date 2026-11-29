import { useEffect, useState } from "react";
import { Clapperboard, ExternalLink, Scale } from "lucide-react";
import { api } from "../api";
import { applyTheme, getSavedTheme, THEMES, type ThemeId } from "../theme";

export function SettingsPage() {
  const [profileUrl, setProfileUrl] = useState("");
  const [autoSync, setAutoSync] = useState(false);
  const [intervalHours, setIntervalHours] = useState(24);
  const [lastSync, setLastSync] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [theme, setTheme] = useState<ThemeId>(() => getSavedTheme());

  const selectTheme = (id: ThemeId) => {
    setTheme(id);
    applyTheme(id);
  };

  useEffect(() => {
    api.getSettings().then((s) => {
      setProfileUrl(s.imdb_profile_url ?? "");
      setAutoSync(s.auto_sync_enabled);
      setIntervalHours(s.sync_interval_hours);
      setLastSync(s.last_successful_sync_at);
    });
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    const updated = await api.updateSettings({
      imdb_user_id: null,
      imdb_profile_url: profileUrl.trim() || null,
      auto_sync_enabled: autoSync,
      sync_interval_hours: Number(intervalHours),
    });
    setLastSync(updated.last_successful_sync_at);
    setSaved(true);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-slate-400">Configure IMDb synchronization, schedule, and UI theme</p>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <form onSubmit={save} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-6">
            <div>
              <label className="mb-1 block text-sm text-slate-300">IMDb Profile URL</label>
              <input
                value={profileUrl}
                onChange={(e) => setProfileUrl(e.target.value)}
                placeholder="https://www.imdb.com/user/p...."
                className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-white"
              />
              <p className="mt-1.5 text-xs text-slate-400">
                Automatic sync fetches your public IMDb ratings and watchlist via IMDb&apos;s GraphQL API from your
                profile URL (e.g. <code className="text-slate-300">https://www.imdb.com/user/p....</code> or{" "}
                <code className="text-slate-300">.../ur...</code>) and merges changes into your library. Use{" "}
                <strong>Imports &amp; Exports</strong> for CSVs or full JSON backups.
              </p>
            </div>

            <label className="flex items-center gap-2 text-sm text-slate-200">
              <input type="checkbox" checked={autoSync} onChange={(e) => setAutoSync(e.target.checked)} />
              Enable automatic background synchronization
            </label>

            <div>
              <label className="mb-1 block text-sm text-slate-300">Sync Interval (hours)</label>
              <input
                type="number"
                min={1}
                max={168}
                value={intervalHours}
                onChange={(e) => setIntervalHours(Number(e.target.value))}
                className="w-32 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>

            <div className="text-xs text-slate-400">
              Last successful sync: {lastSync ? new Date(lastSync).toLocaleString() : "Never"}
            </div>

            <div className="flex items-center gap-3 pt-2">
              <button
                type="submit"
                className="rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-amber-400"
              >
                Save Settings
              </button>
              {saved && <span className="text-sm text-emerald-400">Settings saved.</span>}
            </div>
          </form>

          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-6">
            <div>
              <h2 className="text-base font-semibold text-white">Theme &amp; Design Style</h2>
              <p className="text-xs text-slate-400">
                Choose a color palette and graphic design style (typography, shapes, borders &amp; surfaces)
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {THEMES.map((t) => {
                const active = theme === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => selectTheme(t.id)}
                    className={`rounded-xl border p-3 text-left transition ${
                      active
                        ? "border-amber-400 bg-amber-500/10"
                        : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="mb-2 flex gap-1.5">
                      {t.swatches.map((hex) => (
                        <span
                          key={hex}
                          className="h-4 w-4 rounded-full border border-white/15"
                          style={{ backgroundColor: hex }}
                        />
                      ))}
                    </div>
                    <div className="text-sm font-medium text-white">{t.name}</div>
                    <div className="mt-0.5 text-[11px] text-slate-400">{t.description}</div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* About & Project Info */}
        <aside className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-500/15 text-amber-400">
              <Clapperboard className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-white">About MIRA</h2>
              <p className="text-xs text-slate-400">Media Insights, Ratings &amp; Analytics</p>
            </div>
          </div>

          <p className="text-sm leading-relaxed text-slate-300">
            MIRA is a self-hosted personal movie, TV series, and game library with automated IMDb sync and
            deep statistical
            analytics.
          </p>

          <div className="space-y-2 border-t border-slate-800 pt-4 text-xs text-slate-400">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <Scale className="h-3.5 w-3.5" /> License
              </span>
              <span className="font-medium text-slate-200">MIT License</span>
            </div>
          </div>

          <a
            href="https://github.com/AsaadMe/MIRA"
            target="_blank"
            rel="noreferrer"
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 transition hover:bg-slate-700"
          >
            GitHub Repository <ExternalLink className="h-4 w-4" />
          </a>
        </aside>
      </div>
    </div>
  );
}
