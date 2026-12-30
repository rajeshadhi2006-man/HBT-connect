import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { apiClient } from "../services/api";
import type { SettingItem } from "../types/status";

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getSettings()
      .then((items) => {
        setSettings(items);
        const initial: Record<string, string> = {};
        for (const item of items) {
          initial[item.key] = item.value;
        }
        setDrafts(initial);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load settings"));
  }, []);

  const handleSave = async (item: SettingItem) => {
    setSavingKey(item.key);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiClient.updateSetting({
        key: item.key,
        value: drafts[item.key] ?? item.value,
        value_type: item.value_type,
        description: item.description ?? undefined,
      });
      setSettings((prev) => prev.map((s) => (s.key === updated.key ? updated : s)));
      setMessage(`Saved setting "${updated.key}" to SQLite.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update setting");
    } finally {
      setSavingKey(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-soc-border bg-soc-card p-5">
        <h3 className="font-heading text-lg font-semibold text-soc-text">
          Application Settings
        </h3>
        <p className="mt-1 text-xs text-soc-muted">
          Persisted in SQLite `application_settings` and audited on every update.
        </p>

        {message && (
          <div className="mt-3 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-2 font-mono text-xs text-soc-green">
            {message}
          </div>
        )}
        {error && (
          <div className="mt-3 rounded border border-soc-danger/40 bg-soc-danger/10 px-3 py-2 font-mono text-xs text-soc-danger">
            {error}
          </div>
        )}

        <div className="mt-4 space-y-3">
          {settings.map((item) => (
            <div
              key={item.key}
              className="flex flex-col gap-2 rounded-md border border-soc-border bg-soc-secondary p-3.5 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 flex-1">
                <div className="font-mono text-xs font-semibold text-soc-cyan">{item.key}</div>
                <div className="text-xs text-soc-muted">{item.description ?? item.value_type}</div>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={drafts[item.key] ?? ""}
                  onChange={(e) =>
                    setDrafts((prev) => ({ ...prev, [item.key]: e.target.value }))
                  }
                  className="w-48 rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => handleSave(item)}
                  disabled={savingKey === item.key}
                  className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green transition hover:bg-soc-green/20 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  Save
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
