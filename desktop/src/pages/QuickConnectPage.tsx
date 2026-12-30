import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  CheckCircle2,
  Crosshair,
  FileUp,
  Monitor,
  Plug,
  PowerOff,
  Radar,
  RefreshCw,
  Shield,
  Terminal,
  Zap,
} from "lucide-react";
import { apiClient } from "../services/api";
import type { NavSectionId, QuickConnectResponse, QuickstartState } from "../types/status";

interface QuickConnectPageProps {
  onNavigate: (section: NavSectionId) => void;
  onRefreshDashboard: () => Promise<void>;
}

export function QuickConnectPage({ onNavigate, onRefreshDashboard }: QuickConnectPageProps) {
  const [state, setState] = useState<QuickstartState | null>(null);
  const [selectedVmUuid, setSelectedVmUuid] = useState("");
  const [sshHost, setSshHost] = useState("");
  const [sshPort, setSshPort] = useState("22");
  const [sshUsername, setSshUsername] = useState("kali");
  const [sshPassword, setSshPassword] = useState("");

  const [selectedOvpnName, setSelectedOvpnName] = useState("");
  const [uploadedOvpnName, setUploadedOvpnName] = useState("");
  const [uploadedOvpnContent, setUploadedOvpnContent] = useState("");

  const [quickTargetName, setQuickTargetName] = useState("");
  const [quickTargetIp, setQuickTargetIp] = useState("");

  const [connecting, setConnecting] = useState(false);
  const [result, setResult] = useState<QuickConnectResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [targetFeedback, setTargetFeedback] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    try {
      const data = await apiClient.getQuickstartState();
      setState(data);
      if (!selectedVmUuid && data.suggested_vm_uuid) {
        setSelectedVmUuid(data.suggested_vm_uuid);
      }
      if (!sshHost && data.ssh.host) {
        setSshHost(data.ssh.host);
      }
      if (data.ssh.port) setSshPort(String(data.ssh.port));
      if (data.ssh.username) setSshUsername(data.ssh.username);
      if (!selectedOvpnName && data.vpn_profiles.length > 0) {
        setSelectedOvpnName(data.vpn_profiles[0].name);
      }
      if (data.active_target) {
        setQuickTargetName(data.active_target.name);
        setQuickTargetIp(data.active_target.target_ip ?? "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Quick Connect state");
    }
  }, [selectedOvpnName, selectedVmUuid, sshHost]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleOvpnFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const text = await file.text();
    setUploadedOvpnName(file.name);
    setUploadedOvpnContent(text);
    setSelectedOvpnName(file.name);
  };

  const handleConnectAll = async () => {
    setConnecting(true);
    setError(null);
    setResult(null);
    try {
      const res = await apiClient.quickConnectAll({
        vbox_uuid: selectedVmUuid || undefined,
        ssh_host: sshHost.trim() || undefined,
        ssh_port: Number(sshPort) || 22,
        ssh_username: sshUsername.trim() || "kali",
        ssh_password: sshPassword || undefined,
        ovpn_profile_name: uploadedOvpnName || selectedOvpnName || undefined,
        ovpn_content: uploadedOvpnContent || undefined,
      });
      setSshPassword("");
      setUploadedOvpnContent("");
      setResult(res);
      await loadState();
      await onRefreshDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connection failed");
    } finally {
      setConnecting(false);
    }
  };

  const handleSaveTargetAndScan = async () => {
    if (!quickTargetName.trim() || !quickTargetIp.trim()) return;
    setTargetFeedback("Saving target & running nmap -sC -sV in Kali...");
    try {
      const target = await apiClient.createTarget({
        name: quickTargetName.trim(),
        category: "Machines",
        difficulty: "Easy",
        target_ip: quickTargetIp.trim(),
      });
      await apiClient.startTargetSession(target.id);
      const scan = await apiClient.executeRecon({
        target_id: target.id,
        profile: "nmap_service",
        timeout_seconds: 120,
        confirm: true,
      });
      setTargetFeedback(`Scan ${scan.status}:\n${scan.output_text ?? ""}`);
      await onRefreshDashboard();
    } catch (err) {
      setTargetFeedback(err instanceof Error ? err.message : "Target scan failed");
    }
  };

  const activeVm = state?.vms.find((v) => v.vbox_uuid === selectedVmUuid) ?? state?.vms[0];
  const vpnConnected = state?.vpn_status?.status === "connected";
  const agentConnected = state?.ssh.agent_status === "connected";

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Simple 3-Step Status Strip */}
      <section className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-lg border border-soc-border bg-soc-card p-4">
          <div className="flex items-center justify-between text-xs text-soc-muted">
            <span>1. KALI VM</span>
            <Monitor className="h-4 w-4 text-soc-cyan" />
          </div>
          <div className="mt-1.5 truncate font-heading text-sm font-semibold text-soc-text">
            {activeVm ? activeVm.name : "No VM detected"}
          </div>
          <div
            className={`mt-1 font-mono text-xs uppercase ${
              activeVm?.state === "running" ? "text-soc-green" : "text-soc-warning"
            }`}
          >
            {activeVm?.state ?? "unavailable"}
          </div>
        </div>

        <div className="rounded-lg border border-soc-border bg-soc-card p-4">
          <div className="flex items-center justify-between text-xs text-soc-muted">
            <span>2. KALI AGENT (SSH)</span>
            <Plug className="h-4 w-4 text-soc-cyan" />
          </div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-soc-text">
            {state?.ssh.host ?? "Enter Kali IP"}
          </div>
          <div
            className={`mt-1 font-mono text-xs uppercase ${
              agentConnected ? "text-soc-green" : "text-soc-muted"
            }`}
          >
            {agentConnected ? "connected" : "ready to connect"}
          </div>
        </div>

        <div className="rounded-lg border border-soc-border bg-soc-card p-4">
          <div className="flex items-center justify-between text-xs text-soc-muted">
            <span>3. HTB VPN (tun0)</span>
            <Shield className="h-4 w-4 text-soc-green" />
          </div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-soc-green">
            {state?.vpn_status?.vpn_ip ?? "Disconnected"}
          </div>
          <div className="mt-1 font-mono text-xs text-soc-muted">
            {vpnConnected ? state?.vpn_status?.profile_name ?? "HTB Active" : "Select .ovpn below"}
          </div>
        </div>
      </section>

      {/* One-Click Connect All Card */}
      <section className="rounded-lg border border-soc-green/30 bg-soc-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-soc-border pb-4">
          <div className="flex items-center gap-2.5">
            <Zap className="h-5 w-5 text-soc-green" />
            <div>
              <h3 className="font-heading text-lg font-semibold text-soc-text">
                One-Click Lab Connect
              </h3>
              <p className="text-xs text-soc-muted">
                Automatically selects & starts your Kali VM, sets up SSH + Kali Agent, and connects your HTB VPN.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void loadState()}
            className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-muted hover:text-soc-cyan"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded border border-soc-danger/40 bg-soc-danger/10 px-4 py-2.5 font-mono text-xs text-soc-danger">
            {error}
          </div>
        )}

        <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">
              VirtualBox Kali VM
            </label>
            <select
              value={selectedVmUuid}
              onChange={(e) => {
                const uuid = e.target.value;
                setSelectedVmUuid(uuid);
                const found = state?.vms.find((v) => v.vbox_uuid === uuid);
                if (found?.ip_hint) setSshHost(found.ip_hint);
              }}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            >
              {state?.vms.map((v) => (
                <option key={v.vbox_uuid} value={v.vbox_uuid}>
                  {v.name} ({v.state})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-mono text-[11px] text-soc-muted">
              HTB OpenVPN Profile (.ovpn)
            </label>
            <div className="mt-1 flex gap-2">
              <select
                value={selectedOvpnName}
                onChange={(e) => {
                  setSelectedOvpnName(e.target.value);
                  setUploadedOvpnName("");
                  setUploadedOvpnContent("");
                }}
                className="flex-1 rounded border border-soc-border bg-soc-bg px-3 py-2 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              >
                <option value="">Skip VPN (SSH + VM only)</option>
                {uploadedOvpnName && (
                  <option value={uploadedOvpnName}>{uploadedOvpnName} (new)</option>
                )}
                {state?.vpn_profiles.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name}
                  </option>
                ))}
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-2 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20">
                <FileUp className="h-3.5 w-3.5" />
                Choose .ovpn
                <input
                  type="file"
                  accept=".ovpn"
                  onChange={(e) => void handleOvpnFile(e)}
                  className="hidden"
                />
              </label>
            </div>
          </div>

          <div>
            <label className="block font-mono text-[11px] text-soc-muted">
              Kali IP Address (from `ip -brief addr` inside Kali)
            </label>
            <input
              type="text"
              value={sshHost}
              onChange={(e) => setSshHost(e.target.value)}
              placeholder="e.g. 192.168.1.50"
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block font-mono text-[11px] text-soc-muted">Username</label>
              <input
                type="text"
                value={sshUsername}
                onChange={(e) => setSshUsername(e.target.value)}
                className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
            <div>
              <label className="block font-mono text-[11px] text-soc-muted">Port</label>
              <input
                type="number"
                value={sshPort}
                onChange={(e) => setSshPort(e.target.value)}
                className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
            <div>
              <label className="block font-mono text-[11px] text-soc-muted">
                1st-Time Pass
              </label>
              <input
                type="password"
                value={sshPassword}
                onChange={(e) => setSshPassword(e.target.value)}
                placeholder="Optional"
                className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={connecting}
            onClick={() => void handleConnectAll()}
            className="inline-flex items-center gap-2 rounded-md border border-soc-green/60 bg-soc-green/15 px-5 py-2.5 font-heading text-sm font-semibold text-soc-green transition hover:bg-soc-green/25 disabled:opacity-50"
          >
            <Zap className="h-4 w-4" />
            {connecting ? "Connecting VM, Kali & HTB..." : "Connect All (VM + Kali + HTB VPN)"}
          </button>

          <button
            type="button"
            onClick={() => onNavigate("remote-terminal")}
            className="inline-flex items-center gap-2 rounded-md border border-soc-cyan/40 bg-soc-cyan/10 px-4 py-2.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20"
          >
            <Terminal className="h-4 w-4" />
            Open Kali Terminal
          </button>

          {vpnConnected && (
            <button
              type="button"
              onClick={async () => {
                await apiClient.disconnectVpn();
                await loadState();
                await onRefreshDashboard();
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-soc-danger/40 bg-soc-danger/10 px-3 py-2.5 font-mono text-xs text-soc-danger hover:bg-soc-danger/20"
            >
              <PowerOff className="h-4 w-4" />
              Disconnect VPN
            </button>
          )}
        </div>

        {result && (
          <div className="mt-4 space-y-1.5 rounded border border-soc-green/30 bg-soc-secondary p-4 font-mono text-xs">
            {result.steps.map((s) => (
              <div key={s.step} className="flex items-center gap-2">
                <CheckCircle2
                  className={`h-4 w-4 shrink-0 ${s.ok ? "text-soc-green" : "text-soc-warning"}`}
                />
                <span className="text-soc-text">{s.detail}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Quick Target + Immediate Nmap Scan */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-6">
        <div className="flex items-center gap-2 border-b border-soc-border pb-3">
          <Crosshair className="h-4 w-4 text-soc-cyan" />
          <h3 className="font-heading text-base font-semibold text-soc-text">
            Quick HTB Target & Scan
          </h3>
        </div>

        <div className="mt-4 flex flex-wrap gap-3">
          <input
            type="text"
            value={quickTargetName}
            onChange={(e) => setQuickTargetName(e.target.value)}
            placeholder="Box Name (e.g. Dancing)"
            className="w-56 rounded border border-soc-border bg-soc-bg px-3 py-2 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <input
            type="text"
            value={quickTargetIp}
            onChange={(e) => setQuickTargetIp(e.target.value)}
            placeholder="HTB Target IP (e.g. 10.129.x.x)"
            className="w-56 rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <button
            type="button"
            disabled={!quickTargetName.trim() || !quickTargetIp.trim()}
            onClick={() => void handleSaveTargetAndScan()}
            className="inline-flex items-center gap-1.5 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-4 py-2 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
          >
            <Radar className="h-4 w-4" />
            Save & Scan (`nmap -sC -sV`)
          </button>
        </div>

        {targetFeedback && (
          <pre className="mt-4 max-h-60 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-xs text-soc-text">
            {targetFeedback}
          </pre>
        )}
      </section>
    </div>
  );
}
