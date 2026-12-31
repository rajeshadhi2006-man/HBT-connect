import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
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

  const [selectedOvpnChoice, setSelectedOvpnChoice] = useState("");
  const [uploadedOvpnName, setUploadedOvpnName] = useState("");
  const [uploadedOvpnContent, setUploadedOvpnContent] = useState("");
  const [showOptions, setShowOptions] = useState(false);
  const [needsPasswordPrompt, setNeedsPasswordPrompt] = useState(false);

  const [quickTargetName, setQuickTargetName] = useState("");
  const [quickTargetIp, setQuickTargetIp] = useState("");

  const [probing, setProbing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [result, setResult] = useState<QuickConnectResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [targetFeedback, setTargetFeedback] = useState<string | null>(null);

  const loadState = useCallback(
    async (probe = false) => {
      if (probe) setProbing(true);
      try {
        const data = await apiClient.getQuickstartState(probe);
        setState(data);
        if (!selectedVmUuid && data.suggested_vm_uuid) {
          setSelectedVmUuid(data.suggested_vm_uuid);
        }
        if (data.ssh.host) {
          setSshHost((prev) => prev || data.ssh.host || "");
        }
        if (data.ssh.port) setSshPort(String(data.ssh.port));
        if (data.ssh.username) setSshUsername(data.ssh.username);

        if (!selectedOvpnChoice) {
          if (data.vpn_profiles.length > 0) {
            setSelectedOvpnChoice(`vault:${data.vpn_profiles[0].name}`);
          } else if (data.windows_ovpn_files.length > 0) {
            setSelectedOvpnChoice(`win:${data.windows_ovpn_files[0].path}`);
          }
        }
        if (data.active_target) {
          setQuickTargetName(data.active_target.name);
          setQuickTargetIp(data.active_target.target_ip ?? "");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load lab status");
      } finally {
        if (probe) setProbing(false);
      }
    },
    [selectedOvpnChoice, selectedVmUuid]
  );

  useEffect(() => {
    void loadState(true);
  }, [loadState]);

  const handleOvpnFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const text = await file.text();
    setUploadedOvpnName(file.name);
    setUploadedOvpnContent(text);
    setSelectedOvpnChoice(`upload:${file.name}`);
  };

  const handleOneClickConnect = async () => {
    setConnecting(true);
    setError(null);
    setResult(null);

    let ovpnProfileName: string | undefined;
    let ovpnContent: string | undefined;
    let windowsOvpnPath: string | undefined;

    if (uploadedOvpnContent) {
      ovpnProfileName = uploadedOvpnName;
      ovpnContent = uploadedOvpnContent;
    } else if (selectedOvpnChoice.startsWith("vault:")) {
      ovpnProfileName = selectedOvpnChoice.slice("vault:".length);
    } else if (selectedOvpnChoice.startsWith("win:")) {
      windowsOvpnPath = selectedOvpnChoice.slice("win:".length);
    }

    try {
      const res = await apiClient.quickConnectAll({
        vbox_uuid: selectedVmUuid || undefined,
        ssh_host: sshHost.trim() || undefined,
        ssh_port: Number(sshPort) || 22,
        ssh_username: sshUsername.trim() || "kali",
        ssh_password: sshPassword || undefined,
        ovpn_profile_name: ovpnProfileName,
        ovpn_content: ovpnContent,
        windows_ovpn_path: windowsOvpnPath,
      });
      setSshPassword("");
      setUploadedOvpnContent("");
      setNeedsPasswordPrompt(false);
      setResult(res);
      await loadState(false);
      await onRefreshDashboard();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Connection failed";
      setError(msg);
      if (
        msg.toLowerCase().includes("authentication") ||
        msg.toLowerCase().includes("password") ||
        msg.toLowerCase().includes("sudo")
      ) {
        setNeedsPasswordPrompt(true);
      }
    } finally {
      setConnecting(false);
    }
  };

  const handleSaveTargetAndScan = async () => {
    if (!quickTargetName.trim() || !quickTargetIp.trim()) return;
    setTargetFeedback("Running nmap -sC -sV inside Kali...");
    try {
      const existingTargets = await apiClient.getTargets();
      const match = existingTargets.find(
        (t) => t.name.toLowerCase() === quickTargetName.trim().toLowerCase()
      );
      const target = match
        ? await apiClient.updateTarget(match.id, { target_ip: quickTargetIp.trim() })
        : await apiClient.createTarget({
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
  const showFirstTimePassword =
    !agentConnected || state?.vpn_sudo_ready === false || needsPasswordPrompt;

  const detectedOvpnLabel = uploadedOvpnName
    ? uploadedOvpnName
    : selectedOvpnChoice.startsWith("vault:")
    ? selectedOvpnChoice.slice("vault:".length)
    : selectedOvpnChoice.startsWith("win:")
    ? state?.windows_ovpn_files.find((f) => f.path === selectedOvpnChoice.slice("win:".length))?.name ??
      "Windows .ovpn"
    : state?.windows_ovpn_files[0]?.name ?? "None detected";

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {/* Main One-Button Hero */}
      <section className="rounded-xl border border-soc-green/40 bg-soc-card p-6 shadow-lg">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 className="font-heading text-xl font-bold text-soc-text">
              One-Click HTB + Kali Lab Connect
            </h3>
            <p className="mt-1 text-xs text-soc-muted">
              Auto-detects your Kali VM, Kali IP, and Windows HTB `.ovpn` file — click once to connect everything.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadState(true)}
            disabled={probing || connecting}
            className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-muted hover:text-soc-cyan disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${probing ? "animate-spin" : ""}`} />
            {probing ? "Detecting..." : "Auto-Detect"}
          </button>
        </div>

        {/* Auto-Detected Summary Row */}
        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-soc-border bg-soc-secondary p-3.5">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>KALI VM</span>
              <Monitor className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-1 truncate text-sm font-semibold text-soc-text">
              {activeVm?.name ?? "Searching..."}
            </div>
            <div
              className={`mt-0.5 font-mono text-[11px] uppercase ${
                activeVm?.state === "running" ? "text-soc-green" : "text-soc-warning"
              }`}
            >
              {activeVm?.state ?? "not detected"}
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-secondary p-3.5">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>KALI SSH IP</span>
              <Plug className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-1 font-mono text-sm font-semibold text-soc-text">
              {sshHost || state?.ssh.host || "Auto-detect on connect"}
            </div>
            <div
              className={`mt-0.5 font-mono text-[11px] uppercase ${
                agentConnected ? "text-soc-green" : "text-soc-muted"
              }`}
            >
              {agentConnected ? "agent connected" : `user: ${sshUsername}`}
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-secondary p-3.5">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>HTB VPN (tun0)</span>
              <Shield className="h-4 w-4 text-soc-green" />
            </div>
            <div className="mt-1 truncate font-mono text-sm font-semibold text-soc-green">
              {state?.vpn_status?.vpn_ip ?? detectedOvpnLabel}
            </div>
            <div className="mt-0.5 font-mono text-[11px] uppercase text-soc-muted">
              {vpnConnected ? "connected" : "ready to connect"}
            </div>
          </div>
        </div>

        {/* First-time password box shown until SSH + OpenVPN sudoers are paired */}
        {showFirstTimePassword && (
          <div className="mt-5 flex flex-wrap items-center gap-3 rounded-lg border border-soc-cyan/30 bg-soc-secondary p-3.5">
            <div className="min-w-0 flex-1">
              <div className="font-mono text-xs font-semibold text-soc-cyan">
                First-Time Pairing (1 step, never stored)
              </div>
              <div className="text-[11px] text-soc-muted">
                Enter your Kali password once so HTB Connect can auto-start SSH, pair your key, and enable OpenVPN.
              </div>
            </div>
            <input
              type="text"
              value={sshUsername}
              onChange={(e) => setSshUsername(e.target.value)}
              placeholder="kali"
              className="w-28 rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
            <input
              type="password"
              value={sshPassword}
              onChange={(e) => setSshPassword(e.target.value)}
              placeholder="Kali password"
              className="w-44 rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
          </div>
        )}

        {/* Single Big Action Button */}
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={connecting}
            onClick={() => void handleOneClickConnect()}
            className="inline-flex flex-1 items-center justify-center gap-2.5 rounded-lg border border-soc-green/70 bg-soc-green/20 px-6 py-3.5 font-heading text-base font-bold tracking-wide text-soc-green transition hover:bg-soc-green/30 disabled:opacity-50"
          >
            <Zap className="h-5 w-5" />
            {connecting ? "Connecting Kali VM + HTB VPN..." : "CONNECT ALL (VM + KALI + HTB)"}
          </button>

          <button
            type="button"
            onClick={() => onNavigate("remote-terminal")}
            className="inline-flex items-center gap-2 rounded-lg border border-soc-cyan/40 bg-soc-cyan/10 px-4 py-3.5 font-mono text-xs font-semibold text-soc-cyan hover:bg-soc-cyan/20"
          >
            <Terminal className="h-4 w-4" />
            Open Kali Terminal
          </button>

          {vpnConnected && (
            <button
              type="button"
              onClick={async () => {
                await apiClient.disconnectVpn();
                await loadState(false);
                await onRefreshDashboard();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-soc-danger/40 bg-soc-danger/10 px-4 py-3.5 font-mono text-xs text-soc-danger hover:bg-soc-danger/20"
            >
              <PowerOff className="h-4 w-4" />
              Disconnect
            </button>
          )}
        </div>

        {error && (
          <div className="mt-4 rounded border border-soc-danger/40 bg-soc-danger/10 px-4 py-2.5 font-mono text-xs text-soc-danger">
            {error}
          </div>
        )}

        {result && (
          <div className="mt-4 space-y-1.5 rounded-lg border border-soc-green/30 bg-soc-secondary p-4 font-mono text-xs">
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

        {/* Collapsible First-Time / Custom Options */}
        <div className="mt-4 border-t border-soc-border pt-3">
          <button
            type="button"
            onClick={() => setShowOptions((v) => !v)}
            className="inline-flex items-center gap-1.5 font-mono text-xs text-soc-muted hover:text-soc-cyan"
          >
            {showOptions ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            {showOptions ? "Hide Connection Settings" : "First-Time Setup / Change VM, IP or .ovpn"}
          </button>

          {showOptions && (
            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
              <div>
                <label className="block font-mono text-[11px] text-soc-muted">VirtualBox VM</label>
                <select
                  value={selectedVmUuid}
                  onChange={(e) => {
                    const uuid = e.target.value;
                    setSelectedVmUuid(uuid);
                    const found = state?.vms.find((v) => v.vbox_uuid === uuid);
                    if (found?.ip_hint) setSshHost(found.ip_hint);
                  }}
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text"
                >
                  {state?.vms.map((v) => (
                    <option key={v.vbox_uuid} value={v.vbox_uuid}>
                      {v.name} ({v.state})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-mono text-[11px] text-soc-muted">HTB .ovpn File</label>
                <div className="mt-1 flex gap-2">
                  <select
                    value={selectedOvpnChoice}
                    onChange={(e) => {
                      setSelectedOvpnChoice(e.target.value);
                      setUploadedOvpnName("");
                      setUploadedOvpnContent("");
                    }}
                    className="flex-1 rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text"
                  >
                    <option value="">Auto-pick detected .ovpn</option>
                    {uploadedOvpnName && (
                      <option value={`upload:${uploadedOvpnName}`}>
                        {uploadedOvpnName} (uploaded)
                      </option>
                    )}
                    {state?.vpn_profiles.map((p) => (
                      <option key={p.name} value={`vault:${p.name}`}>
                        {p.name} (saved)
                      </option>
                    ))}
                    {state?.windows_ovpn_files.map((f) => (
                      <option key={f.path} value={`win:${f.path}`}>
                        {f.name} (Windows)
                      </option>
                    ))}
                  </select>
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-2.5 py-1.5 font-mono text-xs text-soc-cyan">
                    <FileUp className="h-3.5 w-3.5" />
                    Browse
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
                  Kali IP (auto-detected if blank)
                </label>
                <input
                  type="text"
                  value={sshHost}
                  onChange={(e) => setSshHost(e.target.value)}
                  placeholder="Auto-detected by MAC"
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">Kali User</label>
                  <input
                    type="text"
                    value={sshUsername}
                    onChange={(e) => setSshUsername(e.target.value)}
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">Port</label>
                  <input
                    type="number"
                    value={sshPort}
                    onChange={(e) => setSshPort(e.target.value)}
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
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
                    placeholder="Pairs SSH+VPN"
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Quick Target + Scan */}
      <section className="rounded-xl border border-soc-border bg-soc-card p-5">
        <div className="flex items-center gap-2 border-b border-soc-border pb-3">
          <Crosshair className="h-4 w-4 text-soc-cyan" />
          <h3 className="font-heading text-sm font-semibold text-soc-text">
            Quick HTB Target & Scan
          </h3>
        </div>
        <div className="mt-3 flex flex-wrap gap-2.5">
          <input
            type="text"
            value={quickTargetName}
            onChange={(e) => setQuickTargetName(e.target.value)}
            placeholder="Box Name (e.g. Dancing)"
            className="w-52 rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text"
          />
          <input
            type="text"
            value={quickTargetIp}
            onChange={(e) => setQuickTargetIp(e.target.value)}
            placeholder="HTB Target IP (e.g. 10.129.x.x)"
            className="w-52 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text"
          />
          <button
            type="button"
            disabled={!quickTargetName.trim() || !quickTargetIp.trim()}
            onClick={() => void handleSaveTargetAndScan()}
            className="inline-flex items-center gap-1.5 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-4 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
          >
            <Radar className="h-4 w-4" />
            Save & Scan (`nmap -sC -sV`)
          </button>
        </div>
        {targetFeedback && (
          <pre className="mt-3 max-h-56 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-xs text-soc-text">
            {targetFeedback}
          </pre>
        )}
      </section>
    </div>
  );
}
