import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  AlertTriangle,
  FileUp,
  Plug,
  PowerOff,
  RefreshCw,
  RotateCw,
  Shield,
  Trash2,
} from "lucide-react";
import { apiClient } from "../services/api";
import type { VpnLiveStatus, VpnLogsResponse, VpnProfileMeta } from "../types/status";

interface VpnManagerPageProps {
  onRefreshDashboard: () => Promise<void>;
}

export function VpnManagerPage({ onRefreshDashboard }: VpnManagerPageProps) {
  const [profiles, setProfiles] = useState<VpnProfileMeta[]>([]);
  const [vpnStatus, setVpnStatus] = useState<VpnLiveStatus | null>(null);
  const [logs, setLogs] = useState<VpnLogsResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ tone: "ok" | "err"; text: string } | null>(null);

  const loadVpnState = useCallback(async () => {
    try {
      const profileList = await apiClient.getVpnProfiles();
      setProfiles(profileList);
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : "Failed to load VPN profiles",
      });
    }

    try {
      const [statusData, logsData] = await Promise.all([
        apiClient.getVpnStatus(),
        apiClient.getVpnLogs(80),
      ]);
      setVpnStatus(statusData);
      setLogs(logsData);
    } catch {
      // Kali VM/SSH might not be configured yet; keep profile list usable
    }
  }, []);

  useEffect(() => {
    void loadVpnState();
  }, [loadVpnState]);

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    setBusy("import");
    setFeedback(null);
    try {
      const content = await file.text();
      const meta = await apiClient.importVpnProfile(file.name, content);
      setFeedback({
        tone: "ok",
        text: `Imported and encrypted '${meta.name}' (${meta.remote_endpoint ?? "unknown endpoint"}).`,
      });
      await loadVpnState();
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : "Failed to import .ovpn file",
      });
    } finally {
      setBusy(null);
    }
  };

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    setFeedback(null);
    try {
      await fn();
      await loadVpnState();
      await onRefreshDashboard();
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : `Action '${label}' failed`,
      });
    } finally {
      setBusy(null);
    }
  };

  const isConnected = vpnStatus?.status === "connected";

  return (
    <div className="space-y-6">
      {feedback && (
        <div
          className={`rounded-md border px-4 py-2.5 font-mono text-xs ${
            feedback.tone === "ok"
              ? "border-soc-green/40 bg-soc-green/10 text-soc-green"
              : "border-soc-danger/40 bg-soc-danger/10 text-soc-danger"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Live VPN Status Card */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-soc-border pb-4">
          <div className="flex items-center gap-3">
            <div
              className={`flex h-10 w-10 items-center justify-center rounded-lg border ${
                isConnected
                  ? "border-soc-green/40 bg-soc-green/10 text-soc-green"
                  : "border-soc-border bg-soc-secondary text-soc-muted"
              }`}
            >
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                HTB OpenVPN Tunnel Status
              </h3>
              <p className="font-mono text-xs text-soc-muted">
                {vpnStatus?.profile_name
                  ? `Profile: ${vpnStatus.profile_name} • ${vpnStatus.remote_endpoint ?? ""}`
                  : "No active HTB OpenVPN session"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void runAction("refresh", loadVpnState)}
              className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busy === "refresh" ? "animate-spin" : ""}`} />
              Refresh Status
            </button>

            <button
              type="button"
              disabled={busy !== null || !vpnStatus?.profile_name}
              onClick={() =>
                void runAction("retry", async () => {
                  const res = await apiClient.retryVpn();
                  setVpnStatus(res);
                  setFeedback({ tone: "ok", text: `VPN retry state: ${res.status}` });
                })
              }
              className="inline-flex items-center gap-1.5 rounded border border-soc-warning/40 bg-soc-warning/10 px-3 py-1.5 font-mono text-xs text-soc-warning hover:bg-soc-warning/20 disabled:opacity-50"
            >
              <RotateCw className="h-3.5 w-3.5" />
              Safe Retry
            </button>

            <button
              type="button"
              disabled={busy !== null || (!isConnected && !vpnStatus?.openvpn_running)}
              onClick={() =>
                void runAction("disconnect", async () => {
                  const res = await apiClient.disconnectVpn();
                  setVpnStatus(res);
                  setFeedback({ tone: "ok", text: "Disconnected OpenVPN inside Kali." });
                })
              }
              className="inline-flex items-center gap-1.5 rounded border border-soc-danger/40 bg-soc-danger/10 px-3 py-1.5 font-mono text-xs text-soc-danger hover:bg-soc-danger/20 disabled:opacity-50"
            >
              <PowerOff className="h-3.5 w-3.5" />
              Disconnect
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 font-mono text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded border border-soc-border bg-soc-secondary p-3">
            <div className="text-soc-muted">SESSION STATE</div>
            <div
              className={`mt-1 text-sm font-semibold uppercase ${
                isConnected
                  ? "text-soc-green"
                  : vpnStatus?.status === "error"
                  ? "text-soc-danger"
                  : "text-soc-text"
              }`}
            >
              {vpnStatus?.status ?? "disconnected"}
            </div>
          </div>

          <div className="rounded border border-soc-border bg-soc-secondary p-3">
            <div className="text-soc-muted">tun0 INTERFACE</div>
            <div className="mt-1 text-sm font-semibold uppercase text-soc-cyan">
              {vpnStatus?.tun0_present ? `UP (${vpnStatus.tun0_state})` : "NOT DETECTED"}
            </div>
          </div>

          <div className="rounded border border-soc-border bg-soc-secondary p-3">
            <div className="text-soc-muted">VPN IP ADDRESS</div>
            <div className="mt-1 text-sm font-semibold text-soc-green">
              {vpnStatus?.vpn_ip ?? "Unassigned"}
            </div>
          </div>

          <div className="rounded border border-soc-border bg-soc-secondary p-3">
            <div className="text-soc-muted">OPENVPN PROCESS</div>
            <div className="mt-1 text-sm font-semibold text-soc-text">
              {vpnStatus?.openvpn_running ? `RUNNING (PID ${vpnStatus.pid ?? "?"})` : "STOPPED"}
            </div>
          </div>
        </div>

        {vpnStatus?.error_message && (
          <div className="mt-3 flex items-start gap-2 rounded border border-soc-danger/40 bg-soc-danger/10 p-3 font-mono text-xs text-soc-danger">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{vpnStatus.error_message}</span>
          </div>
        )}
      </section>

      {/* Imported Encrypted .ovpn Profiles */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-3">
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                Imported HTB .ovpn Profiles
              </h3>
              <p className="text-xs text-soc-muted">
                Encrypted at rest with Fernet; private keys and certs are never displayed
              </p>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20">
              <FileUp className="h-3.5 w-3.5" />
              Import .ovpn
              <input
                type="file"
                accept=".ovpn"
                onChange={(e) => void handleFileUpload(e)}
                className="hidden"
              />
            </label>
          </div>

          {profiles.length === 0 ? (
            <div className="py-8 text-center font-mono text-xs text-soc-muted">
              No .ovpn configuration imported yet. Import your official Hack The Box .ovpn file above.
            </div>
          ) : (
            <div className="mt-4 space-y-2.5">
              {profiles.map((profile) => (
                <div
                  key={profile.name}
                  className="flex flex-wrap items-center justify-between gap-3 rounded border border-soc-border bg-soc-secondary p-3"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-xs font-semibold text-soc-text">
                      {profile.name}
                    </div>
                    <div className="font-mono text-[11px] text-soc-muted">
                      Remote: {profile.remote_endpoint ?? "unknown"} • sha256:{profile.sha256}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() =>
                        void runAction(`connect-${profile.name}`, async () => {
                          const res = await apiClient.connectVpn(profile.name);
                          setVpnStatus(res);
                          setFeedback({
                            tone: res.status === "error" ? "err" : "ok",
                            text:
                              res.error_message ||
                              `OpenVPN status: ${res.status}${res.vpn_ip ? ` (${res.vpn_ip})` : ""}`,
                          });
                        })
                      }
                      className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-2.5 py-1 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
                    >
                      <Plug className="h-3.5 w-3.5" />
                      Connect
                    </button>
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() =>
                        void runAction(`delete-${profile.name}`, async () => {
                          await apiClient.deleteVpnProfile(profile.name);
                          setFeedback({ tone: "ok", text: `Deleted profile ${profile.name}.` });
                        })
                      }
                      className="rounded border border-soc-border bg-soc-card p-1.5 text-soc-muted hover:border-soc-danger hover:text-soc-danger disabled:opacity-50"
                      title="Delete profile"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Redacted OpenVPN Log Tail */}
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-3">
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                Redacted OpenVPN Logs
              </h3>
              <p className="text-xs text-soc-muted">
                Keys, certificates, and credentials are scrubbed before display
              </p>
            </div>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void runAction("logs", loadVpnState)}
              className="rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-cyan hover:border-soc-cyan"
            >
              Reload Logs
            </button>
          </div>

          <pre className="mt-3 h-64 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] leading-relaxed text-soc-text">
            {logs && logs.lines.length > 0
              ? logs.lines.join("\n")
              : "No OpenVPN log lines recorded on Kali yet."}
          </pre>
        </div>
      </section>
    </div>
  );
}
