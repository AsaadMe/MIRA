import { useEffect, useState } from "react";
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
    <div className="max-w-xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-slate-400">Configure IMDb synchronization and automatic schedule</p>
      </div>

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
            Automatic sync fetches your public IMDb ratings via IMDb&apos;s GraphQL API from your profile URL (e.g.{" "}
            <code className="text-slate-300">https://www.imdb.com/user/p....</code> or{" "}
            <code className="text-slate-300">.../ur...</code>) and merges new or updated ratings into your library. Use{" "}
            <strong>Imports &amp; Exports</strong> for Watchlist CSVs or full backups.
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
          <h2 className="text-base font-semibold text-white">Theme</h2>
          <p className="text-xs text-slate-400">Choose a dark color palette</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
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
  );
}
