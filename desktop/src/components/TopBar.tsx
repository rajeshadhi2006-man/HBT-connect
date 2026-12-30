import { Cpu, Database, RefreshCw, Server, ShieldAlert, ShieldCheck, Wifi } from "lucide-react";
import type { DashboardStatusResponse } from "../types/status";

interface TopBarProps {
  title: string;
  status: DashboardStatusResponse | null;
  wsConnected: boolean;
  loading: boolean;
  onRefresh: () => void;
}

function StatusPill({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "green" | "cyan" | "warning" | "danger" | "muted";
}) {
  const toneClasses: Record<typeof tone, string> = {
    green: "border-soc-green/30 bg-soc-green/10 text-soc-green",
    cyan: "border-soc-cyan/30 bg-soc-cyan/10 text-soc-cyan",
    warning: "border-soc-warning/30 bg-soc-warning/10 text-soc-warning",
    danger: "border-soc-danger/30 bg-soc-danger/10 text-soc-danger",
    muted: "border-soc-border bg-soc-card text-soc-muted",
  };

  return (
    <div className={`flex items-center gap-2 rounded border px-2.5 py-1 font-mono text-xs ${toneClasses[tone]}`}>
      <span className="text-soc-muted">{label}:</span>
      <span className="font-semibold uppercase">{value}</span>
    </div>
  );
}

export function TopBar({ title, status, wsConnected, loading, onRefresh }: TopBarProps) {
  const backendTone = status?.backend_online ? "green" : "danger";
  const dbTone = status?.database_connected ? "green" : "danger";
  const vboxTone = status?.virtualbox.installed
    ? status.virtualbox.selected_kali_vm_state === "running"
      ? "green"
      : "cyan"
    : "warning";
  const vpnTone =
    status?.vpn.status === "connected"
      ? "green"
      : status?.vpn.status === "error"
      ? "danger"
      : "muted";

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-soc-border bg-soc-secondary px-6 py-3.5">
      <div className="flex items-center gap-3">
        <h2 className="font-heading text-xl font-semibold tracking-wide text-soc-text">{title}</h2>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 font-mono text-[11px] ${
            wsConnected
              ? "bg-soc-green/10 text-soc-green"
              : "bg-soc-warning/10 text-soc-warning"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              wsConnected ? "bg-soc-green" : "bg-soc-warning"
            }`}
          />
          {wsConnected ? "LIVE STREAM" : "POLLING"}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <StatusPill
          label="API"
          value={status?.backend_online ? "online" : "offline"}
          tone={backendTone}
        />
        <StatusPill
          label="DB"
          value={status?.database_connected ? "sqlite ok" : "down"}
          tone={dbTone}
        />
        <StatusPill
          label="VBOX"
          value={
            status?.virtualbox.installed
              ? `${status.virtualbox.registered_vms_count} VMs`
              : "not found"
          }
          tone={vboxTone}
        />
        <StatusPill
          label="VPN"
          value={status?.vpn.status ?? "unknown"}
          tone={vpnTone}
        />

        {status && (
          <div className="hidden items-center gap-3 rounded border border-soc-border bg-soc-card px-2.5 py-1 font-mono text-xs text-soc-text xl:flex">
            <span className="flex items-center gap-1">
              <Cpu className="h-3.5 w-3.5 text-soc-cyan" />
              {status.host_metrics.cpu_percent.toFixed(0)}%
            </span>
            <span className="flex items-center gap-1">
              <Server className="h-3.5 w-3.5 text-soc-green" />
              {status.host_metrics.ram_percent.toFixed(0)}%
            </span>
            <span className="flex items-center gap-1">
              <Database className="h-3.5 w-3.5 text-soc-muted" />
              {status.progress.total_targets} targets
            </span>
            <span className="flex items-center gap-1">
              {status.network.internet_connectivity ? (
                <ShieldCheck className="h-3.5 w-3.5 text-soc-green" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5 text-soc-warning" />
              )}
              <Wifi className="h-3.5 w-3.5 text-soc-muted" />
            </span>
          </div>
        )}

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-card px-3 py-1.5 font-mono text-xs text-soc-text transition hover:border-soc-cyan hover:text-soc-cyan disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>
    </header>
  );
}
