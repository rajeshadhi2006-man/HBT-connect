import { useCallback, useEffect, useState } from "react";
import { Play, Radar, ShieldCheck } from "lucide-react";
import { apiClient } from "../services/api";
import type {
  HtbTargetItem,
  ReconPreviewResult,
  ReconProfileItem,
  ScanHistoryItem,
} from "../types/status";

export function ReconnaissancePage() {
  const [targets, setTargets] = useState<HtbTargetItem[]>([]);
  const [profiles, setProfiles] = useState<ReconProfileItem[]>([]);
  const [history, setHistory] = useState<ScanHistoryItem[]>([]);

  const [selectedTargetId, setSelectedTargetId] = useState<number | "">("");
  const [selectedProfile, setSelectedProfile] = useState("nmap_service");
  const [customPorts, setCustomPorts] = useState("21,22,80,443,445");
  const [timeoutSec, setTimeoutSec] = useState(120);
  const [preview, setPreview] = useState<ReconPreviewResult | null>(null);
  const [confirmModalOpen, setConfirmModalOpen] = useState(false);
  const [running, setRunning] = useState(false);
  const [selectedScan, setSelectedScan] = useState<ScanHistoryItem | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [tList, pList, hList] = await Promise.all([
        apiClient.getTargets(),
        apiClient.getReconProfiles(),
        apiClient.getReconHistory(),
      ]);
      setTargets(tList);
      setProfiles(pList);
      setHistory(hList);
      if (tList.length > 0 && selectedTargetId === "") {
        const withIp = tList.find((t) => t.target_ip) ?? tList[0];
        setSelectedTargetId(withIp.id);
      }
      if (hList.length > 0 && !selectedScan) {
        setSelectedScan(hList[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reconnaissance data");
    }
  }, [selectedScan, selectedTargetId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handlePreview = async () => {
    if (selectedTargetId === "") return;
    setError(null);
    try {
      const res = await apiClient.previewRecon({
        target_id: Number(selectedTargetId),
        profile: selectedProfile,
        ports: selectedProfile === "nmap_custom_ports" ? customPorts : undefined,
      });
      setPreview(res);
    } catch (err) {
      setPreview(null);
      setError(err instanceof Error ? err.message : "Target validation failed");
    }
  };

  const handleExecuteConfirmed = async () => {
    if (selectedTargetId === "") return;
    setConfirmModalOpen(false);
    setRunning(true);
    setError(null);
    try {
      const scan = await apiClient.executeRecon({
        target_id: Number(selectedTargetId),
        profile: selectedProfile,
        ports: selectedProfile === "nmap_custom_ports" ? customPorts : undefined,
        timeout_seconds: timeoutSec,
        confirm: true,
      });
      setSelectedScan(scan);
      const updatedHistory = await apiClient.getReconHistory();
      setHistory(updatedHistory);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconnaissance execution failed");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex items-center gap-2 border-b border-soc-border pb-3">
          <Radar className="h-5 w-5 text-soc-cyan" />
          <div>
            <h3 className="font-heading text-base font-semibold text-soc-text">
              Authorized Kali Reconnaissance Workspace
            </h3>
            <p className="text-xs text-soc-muted">
              Only registered HTB lab targets in private VPN ranges are permitted. Preview and confirm every scan before execution inside Kali.
            </p>
          </div>
        </div>

        {error && (
          <div className="mt-3 rounded border border-soc-danger/40 bg-soc-danger/10 px-3 py-2 font-mono text-xs text-soc-danger">
            {error}
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">HTB Target</label>
            <select
              value={selectedTargetId}
              onChange={(e) => {
                setSelectedTargetId(e.target.value ? Number(e.target.value) : "");
                setPreview(null);
              }}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            >
              <option value="">Select target...</option>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.target_ip ?? "no IP set"})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Recon Profile</label>
            <select
              value={selectedProfile}
              onChange={(e) => {
                setSelectedProfile(e.target.value);
                setPreview(null);
              }}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            >
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>

          {selectedProfile === "nmap_custom_ports" ? (
            <div>
              <label className="block font-mono text-[11px] text-soc-muted">Ports</label>
              <input
                type="text"
                value={customPorts}
                onChange={(e) => setCustomPorts(e.target.value)}
                className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
          ) : (
            <div>
              <label className="block font-mono text-[11px] text-soc-muted">
                Timeout (seconds)
              </label>
              <input
                type="number"
                min={10}
                max={300}
                value={timeoutSec}
                onChange={(e) => setTimeoutSec(Number(e.target.value) || 120)}
                className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
          )}

          <div className="flex items-end gap-2">
            <button
              type="button"
              disabled={selectedTargetId === "" || running}
              onClick={() => void handlePreview()}
              className="flex-1 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
            >
              Preview Command
            </button>
          </div>
        </div>

        {preview && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded border border-soc-green/40 bg-soc-secondary p-3.5">
            <div>
              <div className="font-mono text-[11px] text-soc-muted">
                KALI COMMAND PREVIEW ({preview.target_name} • {preview.target_ip})
              </div>
              <code className="mt-1 block font-mono text-xs text-soc-green">
                {preview.command_preview}
              </code>
            </div>
            <button
              type="button"
              disabled={running}
              onClick={() => setConfirmModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Running in Kali..." : "Run Authorized Scan"}
            </button>
          </div>
        )}
      </section>

      {/* Output + Scan History Split */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <h4 className="border-b border-soc-border pb-2.5 font-heading text-sm font-semibold text-soc-text">
            Scan History ({history.length})
          </h4>
          <div className="mt-3 max-h-96 space-y-2 overflow-y-auto">
            {history.length === 0 ? (
              <p className="py-6 text-center font-mono text-xs text-soc-muted">No scans executed yet.</p>
            ) : (
              history.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSelectedScan(item)}
                  className={`w-full rounded border p-3 text-left font-mono text-xs transition ${
                    selectedScan?.id === item.id
                      ? "border-soc-cyan/50 bg-soc-cyan/10"
                      : "border-soc-border bg-soc-secondary hover:border-gray-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-soc-cyan">{item.tool_name}</span>
                    <span
                      className={
                        item.status === "completed" ? "text-soc-green" : "text-soc-warning"
                      }
                    >
                      {item.status}
                    </span>
                  </div>
                  <div className="mt-1 truncate text-[11px] text-soc-text">
                    {item.command_executed}
                  </div>
                  <div className="mt-1 text-[10px] text-soc-muted">
                    {item.duration_ms ? `${item.duration_ms} ms • ` : ""}
                    {new Date(item.created_at).toLocaleString()}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-2 rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-2.5">
            <h4 className="font-heading text-sm font-semibold text-soc-text">
              Captured Output
            </h4>
            {selectedScan && (
              <span className="font-mono text-xs text-soc-cyan">
                {selectedScan.command_executed}
              </span>
            )}
          </div>
          <pre className="mt-3 h-96 overflow-auto rounded border border-soc-border bg-soc-bg p-4 font-mono text-xs leading-relaxed text-soc-text">
            {selectedScan?.output_text ?? "Select or run a scan to inspect output captured from Kali."}
          </pre>
        </div>
      </section>

      {confirmModalOpen && preview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-lg border border-soc-green/40 bg-soc-card p-6 shadow-xl">
            <div className="flex items-center gap-2 text-soc-green">
              <ShieldCheck className="h-5 w-5" />
              <h4 className="font-heading text-lg font-semibold">
                Confirm Authorized Kali Scan
              </h4>
            </div>
            <p className="mt-2 text-xs text-soc-muted">
              Confirm execution inside your selected Kali Linux VM against registered HTB target{" "}
              <span className="text-soc-text">{preview.target_name}</span>:
            </p>
            <code className="mt-3 block rounded border border-soc-border bg-soc-bg p-3 font-mono text-xs text-soc-cyan">
              {preview.command_preview}
            </code>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmModalOpen(false)}
                className="rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleExecuteConfirmed()}
                className="rounded border border-soc-green/40 bg-soc-green/20 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/30"
              >
                Confirm & Execute
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
