import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileUp,
  Monitor,
  Plug,
  PowerOff,
  RefreshCw,
  Shield,
  Terminal,
  Zap,
} from "lucide-react";
import { apiClient } from "../services/api";
import type {
  AiUnitState,
  AutonomousConfigState,
  QuickConnectResponse,
  QuickstartState,
} from "../types/status";

interface QuickConnectPageProps {
  onRefreshDashboard: () => Promise<void>;
  onOpenTerminal: (withAi?: boolean) => void;
}

export function QuickConnectPage({ onRefreshDashboard, onOpenTerminal }: QuickConnectPageProps) {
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

  const [probing, setProbing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [launchingNativeTerm, setLaunchingNativeTerm] = useState(false);
  const [autonomous, setAutonomous] = useState<AutonomousConfigState | null>(null);
  const [aiState, setAiState] = useState<AiUnitState | null>(null);
  const [aiLink, setAiLink] = useState("");
  const [aiTargetIp, setAiTargetIp] = useState("");
  const [aiConfirmed, setAiConfirmed] = useState(false);
  const [aiActivating, setAiActivating] = useState(false);
  const [result, setResult] = useState<QuickConnectResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadState = useCallback(
    async (probe = false) => {
      if (probe) setProbing(true);
      try {
        const [data, autoCfg, aiCfg] = await Promise.all([
          apiClient.getQuickstartState(probe),
          apiClient.getAutonomousStatus(),
          apiClient.getAiUnitState(),
        ]);
        setState(data);
        setAutonomous(autoCfg);
        setAiState(aiCfg);
        setAiLink((prev) => prev || aiCfg.authorized_link || "");
        setAiTargetIp((prev) => prev || aiCfg.target_ip || "");
        setAiConfirmed((prev) => prev || aiCfg.authorization_confirmed);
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
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load connection status");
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

  const handleToggleAutonomous = async (
    field: "auto_keepalive" | "auto_start_vm" | "auto_reconnect_vpn",
    value: boolean
  ) => {
    const updated = await apiClient.updateAutonomousConfig({ [field]: value });
    setAutonomous(updated);
  };

  const handleOpenExternalTerminal = async () => {
    setLaunchingNativeTerm(true);
    setError(null);
    try {
      await apiClient.openExternalKaliTerminal();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not launch native SSH window");
    } finally {
      setLaunchingNativeTerm(false);
    }
  };

  const handleActivateAiAndLaunch = async (openTerminalImmediately: boolean) => {
    setAiActivating(true);
    setError(null);
    try {
      const updated = await apiClient.updateAiUnitConfig({
        activated: true,
        execution_mode: "full_authorized",
        authorized_link: aiLink.trim(),
        target_ip: aiTargetIp.trim(),
        authorization_confirmed: aiConfirmed,
      });
      setAiState(updated);
      if (openTerminalImmediately) {
        onOpenTerminal(true);
      } else {
        await apiClient.runAiUnit({
          authorized_link: aiLink.trim(),
          target_ip: aiTargetIp.trim(),
          activate_now: true,
          authorization_confirmed: aiConfirmed,
        });
        await loadState(false);
        await onRefreshDashboard();
        onOpenTerminal(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to activate AI Kali Unit");
    } finally {
      setAiActivating(false);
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
      {/* Main Connection Controller Card */}
      <section className="rounded-xl border border-soc-green/40 bg-soc-card p-6 shadow-lg">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 className="font-heading text-xl font-bold text-soc-text">
              HTB + Kali Connection Controller
            </h3>
            <p className="mt-1 text-xs text-soc-muted">
              Connects your VirtualBox Kali VM to Hack The Box VPN (`tun0`) so you can work directly inside your Kali terminal.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadState(true)}
            disabled={probing || connecting}
            className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-muted hover:text-soc-cyan disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${probing ? "animate-spin" : ""}`} />
            {probing ? "Detecting..." : "Refresh Status"}
          </button>
        </div>

        {/* 3 Live Status Cards */}
        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-soc-border bg-soc-secondary p-4">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>1. KALI VM</span>
              <Monitor className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-1.5 truncate text-sm font-semibold text-soc-text">
              {activeVm?.name ?? "Searching..."}
            </div>
            <div
              className={`mt-1 font-mono text-[11px] uppercase ${
                activeVm?.state === "running" ? "text-soc-green" : "text-soc-warning"
              }`}
            >
              {activeVm?.state ?? "not detected"}
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-secondary p-4">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>2. KALI BRIDGE (SSH)</span>
              <Plug className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-1.5 font-mono text-sm font-semibold text-soc-text">
              {sshHost || state?.ssh.host || "Auto-detect on connect"}
            </div>
            <div
              className={`mt-1 font-mono text-[11px] uppercase ${
                agentConnected ? "text-soc-green" : "text-soc-muted"
              }`}
            >
              {agentConnected ? "connected" : `user: ${sshUsername}`}
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-secondary p-4">
            <div className="flex items-center justify-between font-mono text-[11px] text-soc-muted">
              <span>3. HTB VPN (tun0)</span>
              <Shield className="h-4 w-4 text-soc-green" />
            </div>
            <div className="mt-1.5 truncate font-mono text-sm font-semibold text-soc-green">
              {state?.vpn_status?.vpn_ip ?? detectedOvpnLabel}
            </div>
            <div
              className={`mt-1 font-mono text-[11px] uppercase ${
                vpnConnected ? "text-soc-green" : "text-soc-muted"
              }`}
            >
              {vpnConnected ? "connected" : "ready to connect"}
            </div>
          </div>
        </div>

        {/* First-time password box shown only until paired */}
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

        {/* Primary Connect / Disconnect Buttons */}
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={connecting}
            onClick={() => void handleOneClickConnect()}
            className="inline-flex flex-1 items-center justify-center gap-2.5 rounded-lg border border-soc-green/70 bg-soc-green/20 px-6 py-4 font-heading text-base font-bold tracking-wide text-soc-green transition hover:bg-soc-green/30 disabled:opacity-50"
          >
            <Zap className="h-5 w-5" />
            {connecting ? "Connecting Kali VM + HTB VPN..." : "CONNECT ALL (VM + KALI + HTB)"}
          </button>

          {vpnConnected && (
            <button
              type="button"
              onClick={async () => {
                await apiClient.disconnectVpn();
                await loadState(false);
                await onRefreshDashboard();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-soc-danger/40 bg-soc-danger/10 px-5 py-4 font-mono text-xs font-semibold text-soc-danger hover:bg-soc-danger/20"
            >
              <PowerOff className="h-4 w-4" />
              DISCONNECT HTB VPN
            </button>
          )}
        </div>

        {/* Kali Terminal Quick Launch Actions */}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={!agentConnected}
            onClick={() => onOpenTerminal(false)}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-soc-cyan/50 bg-soc-cyan/10 px-4 py-3 font-mono text-xs font-semibold text-soc-cyan transition hover:bg-soc-cyan/20 disabled:opacity-40"
          >
            <Terminal className="h-4 w-4" />
            Open Kali VM Terminal
          </button>

          <button
            type="button"
            disabled={!agentConnected || launchingNativeTerm}
            onClick={() => void handleOpenExternalTerminal()}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-soc-border bg-soc-secondary px-4 py-3 font-mono text-xs font-semibold text-soc-text transition hover:border-soc-cyan hover:text-soc-cyan disabled:opacity-40"
          >
            <ExternalLink className="h-4 w-4" />
            {launchingNativeTerm ? "Opening SSH Window..." : "Pop-Out Native SSH Window"}
          </button>

          <button
            type="button"
            onClick={() => onOpenTerminal(true)}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-soc-green/50 bg-soc-green/10 px-4 py-3 font-mono text-xs font-semibold text-soc-green transition hover:bg-soc-green/20"
          >
            <Bot className="h-4 w-4" />
            Open Kali Terminal + AI Unit
          </button>
        </div>

        <p className="mt-3 font-mono text-[11px] text-soc-muted">
          Once connected, open your Kali terminal directly above or minimize this window—the 24/7 Windows service keeps your connection active.
        </p>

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

        {/* Collapsible Connection Options */}
        <div className="mt-4 border-t border-soc-border pt-3">
          <button
            type="button"
            onClick={() => setShowOptions((v) => !v)}
            className="inline-flex items-center gap-1.5 font-mono text-xs text-soc-muted hover:text-soc-cyan"
          >
            {showOptions ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            {showOptions ? "Hide Connection Settings" : "Change VM, Kali IP, or .ovpn Profile"}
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

      {/* Authorized AI Kali Unit Activation Card */}
      <section className="rounded-xl border border-soc-green/35 bg-soc-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-soc-border pb-3">
          <div className="flex items-center gap-2.5">
            <Bot className="h-5 w-5 text-soc-green" />
            <div>
              <h3 className="font-heading text-base font-bold text-soc-text">
                AI Kali Unit (Authorized HTB Lab Automation)
              </h3>
              <p className="text-xs text-soc-muted">
                Activate the AI unit on an authorized Hack The Box challenge URL or HTB lab IP (`10.129.x.x`) to enumerate services inside Kali and open ready-to-run terminal commands.
              </p>
            </div>
          </div>
          <span
            className={`rounded border px-2.5 py-1 font-mono text-[11px] font-semibold uppercase ${
              aiState?.activated
                ? "border-soc-green/50 bg-soc-green/15 text-soc-green"
                : "border-soc-border bg-soc-secondary text-soc-muted"
            }`}
          >
            {aiState?.activated ? "UNIT ACTIVE" : "UNIT STANDBY"}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="md:col-span-2">
            <label className="block font-mono text-[11px] text-soc-muted">
              Authorized HTB Link (e.g. https://app.hackthebox.com/machines/Dancing)
            </label>
            <input
              type="text"
              value={aiLink}
              onChange={(e) => setAiLink(e.target.value)}
              placeholder="https://app.hackthebox.com/starting-point or HTB machine URL"
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">
              HTB Target IP (VPN lab range)
            </label>
            <input
              type="text"
              value={aiTargetIp}
              onChange={(e) => setAiTargetIp(e.target.value)}
              placeholder="10.129.x.x"
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-2 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <label className="flex cursor-pointer items-center gap-2 font-mono text-xs text-soc-text">
            <input
              type="checkbox"
              checked={aiConfirmed}
              onChange={(e) => setAiConfirmed(e.target.checked)}
              className="accent-soc-green"
            />
            I confirm this HTB target/link is an authorized Hack The Box lab environment.
          </label>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={aiActivating || !aiConfirmed}
              onClick={() => void handleActivateAiAndLaunch(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-soc-cyan/50 bg-soc-cyan/15 px-4 py-2 font-mono text-xs font-semibold text-soc-cyan hover:bg-soc-cyan/25 disabled:opacity-40"
            >
              <Terminal className="h-3.5 w-3.5" />
              Activate AI + Open Terminal
            </button>
            <button
              type="button"
              disabled={aiActivating || !aiConfirmed || !aiTargetIp.trim()}
              onClick={() => void handleActivateAiAndLaunch(false)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-soc-green/60 bg-soc-green/20 px-4 py-2 font-mono text-xs font-semibold text-soc-green hover:bg-soc-green/30 disabled:opacity-40"
            >
              <Bot className="h-3.5 w-3.5" />
              {aiActivating ? "Running AI Unit..." : "Activate Full AI & Scan Kali"}
            </button>
          </div>
        </div>
      </section>

      {/* 24/7 Autonomous Watchdog Controls */}
      {autonomous && (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-soc-cyan/30 bg-soc-card px-5 py-4">
          <div>
            <div className="font-heading text-sm font-semibold text-soc-cyan">
              24/7 Autonomous Connection Watchdog ({autonomous.runtime.running ? "ACTIVE" : "IDLE"})
            </div>
            <div className="font-mono text-[11px] text-soc-muted">
              Status: {autonomous.runtime.last_action}
              {autonomous.runtime.last_error ? ` • ${autonomous.runtime.last_error}` : ""}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-4 font-mono text-xs">
            <label className="flex cursor-pointer items-center gap-1.5 text-soc-text">
              <input
                type="checkbox"
                checked={autonomous.auto_keepalive}
                onChange={(e) => void handleToggleAutonomous("auto_keepalive", e.target.checked)}
                className="accent-soc-green"
              />
              24/7 Keep-Alive
            </label>
            <label className="flex cursor-pointer items-center gap-1.5 text-soc-text">
              <input
                type="checkbox"
                checked={autonomous.auto_start_vm}
                onChange={(e) => void handleToggleAutonomous("auto_start_vm", e.target.checked)}
                className="accent-soc-green"
              />
              Auto-Start VM
            </label>
            <label className="flex cursor-pointer items-center gap-1.5 text-soc-text">
              <input
                type="checkbox"
                checked={autonomous.auto_reconnect_vpn}
                onChange={(e) =>
                  void handleToggleAutonomous("auto_reconnect_vpn", e.target.checked)
                }
                className="accent-soc-green"
              />
              Auto-Heal HTB VPN
            </label>
          </div>
        </section>
      )}
    </div>
  );
}
