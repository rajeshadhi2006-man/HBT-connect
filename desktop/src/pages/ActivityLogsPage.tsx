import { useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { AuditLogEntry } from "../types/status";

export function ActivityLogsPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getAuditLogs(100)
      .then((data) => {
        setLogs(data);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load audit logs"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="rounded-lg border border-soc-border bg-soc-card p-5">
      <div className="border-b border-soc-border pb-3">
        <h3 className="font-heading text-lg font-semibold text-soc-text">System Audit Logs</h3>
        <p className="text-xs text-soc-muted">
          Persisted in SQLite `audit_logs` with automated secret redaction
        </p>
      </div>

      {loading && <p className="py-6 font-mono text-xs text-soc-muted">Loading audit logs...</p>}
      {error && <p className="py-6 font-mono text-xs text-soc-danger">{error}</p>}

      {!loading && !error && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-soc-border font-mono text-soc-muted">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Timestamp (UTC)</th>
                <th className="py-2 pr-3">Actor</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Resource</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-soc-border/60 font-mono">
              {logs.map((entry) => (
                <tr key={entry.id} className="hover:bg-soc-secondary/60">
                  <td className="py-2.5 pr-3 text-soc-muted">#{entry.id}</td>
                  <td className="py-2.5 pr-3 text-soc-muted">{entry.created_at}</td>
                  <td className="py-2.5 pr-3 text-soc-text">{entry.actor}</td>
                  <td className="py-2.5 pr-3 text-soc-cyan">{entry.action}</td>
                  <td className="py-2.5 pr-3 text-soc-muted">
                    {entry.resource_type}
                    {entry.resource_id ? `:${entry.resource_id}` : ""}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[11px] uppercase ${
                        entry.status === "success"
                          ? "bg-soc-green/15 text-soc-green"
                          : "bg-soc-danger/15 text-soc-danger"
                      }`}
                    >
                      {entry.status}
                    </span>
                  </td>
                  <td className="py-2.5 font-sans text-soc-text">{entry.details ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
