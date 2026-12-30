import {
  Award,
  CheckCircle2,
  Cpu,
  Crosshair,
  Globe,
  HardDrive,
  Monitor,
  Network,
  Radio,
  Shield,
  Target,
  Wifi,
} from "lucide-react";
import { StatusCard } from "../components/StatusCard";
import type { DashboardStatusResponse, VirtualMachineInfo } from "../types/status";

interface DashboardPageProps {
  status: DashboardStatusResponse | null;
  vms: VirtualMachineInfo[];
  error: string | null;
}

export function DashboardPage({ status, vms, error }: DashboardPageProps) {
  if (error && !status) {
    return (
      <div className="rounded-lg border border-soc-danger/40 bg-soc-danger/10 p-6">
        <h3 className="font-heading text-lg font-semibold text-soc-danger">
          Backend Service Unreachable
        </h3>
        <p className="mt-2 text-sm text-soc-text">{error}</p>
        <p className="mt-2 font-mono text-xs text-soc-muted">
          Start the FastAPI backend on http://127.0.0.1:8765 using scripts/start-development.ps1.
        </p>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="rounded-lg border border-soc-border bg-soc-card p-6 font-mono text-sm text-soc-muted">
        Querying real system telemetry from FastAPI backend...
      </div>
    );
  }

  const kaliVmState = status.virtualbox.selected_kali_vm_name
    ? `${status.virtualbox.selected_kali_vm_state.toUpperCase()} (${status.virtualbox.selected_kali_vm_name})`
    : status.virtualbox.installed
    ? "Not Selected"
    : "VirtualBox Not Found";

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-md border border-soc-warning/40 bg-soc-warning/10 px-4 py-2.5 font-mono text-xs text-soc-warning">
          Telemetry warning: {error}
        </div>
      )}

      {/* Primary 12-Widget SOC Grid */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <StatusCard
          title="Kali VM Status"
          value={kaliVmState}
          subtitle={
            status.virtualbox.installed
              ? `${status.virtualbox.registered_vms_count} VirtualBox VM(s) detected`
              : "Install VirtualBox to detect VMs"
          }
          icon={Monitor}
          tone={
            status.virtualbox.selected_kali_vm_state === "running"
              ? "green"
              : status.virtualbox.installed
              ? "cyan"
              : "warning"
          }
        />

        <StatusCard
          title="HTB VPN Status"
          value={status.vpn.status.toUpperCase()}
          subtitle={status.vpn.profile_name ? `Profile: ${status.vpn.profile_name}` : "No active .ovpn session"}
          icon={Shield}
          tone={status.vpn.status === "connected" ? "green" : status.vpn.status === "error" ? "danger" : "neutral"}
        />

        <StatusCard
          title="tun0 Interface Status"
          value={status.vpn.tun0_status.replace("_", " ").toUpperCase()}
          subtitle="OpenVPN tunnel interface in Kali"
          icon={Radio}
          tone={status.vpn.tun0_status === "up" ? "green" : "neutral"}
        />

        <StatusCard
          title="Kali IP Address"
          value={status.network.kali_ip ?? "Unavailable"}
          subtitle={`Agent: ${status.network.kali_agent_status.replace("_", " ")}`}
          icon={Network}
          tone={status.network.kali_ip ? "cyan" : "neutral"}
          monospaceValue
        />

        <StatusCard
          title="VPN-Assigned IP"
          value={status.vpn.vpn_ip ?? "Unassigned"}
          subtitle="HTB Lab tun0 IPv4"
          icon={Globe}
          tone={status.vpn.vpn_ip ? "green" : "neutral"}
          monospaceValue
        />

        <StatusCard
          title="Current Target IP"
          value={status.progress.active_target_ip ?? "No Active Target"}
          subtitle={status.network.target_connectivity.replace("_", " ")}
          icon={Crosshair}
          tone={status.progress.active_target_ip ? "cyan" : "neutral"}
          monospaceValue
        />

        <StatusCard
          title="Active HTB Challenge"
          value={status.progress.active_target_name ?? "None Selected"}
          subtitle={status.progress.active_challenge_category ?? "Add target in Phase 4"}
          icon={Target}
          tone={status.progress.active_target_name ? "green" : "neutral"}
        />

        <StatusCard
          title="Network Connectivity"
          value={status.network.internet_connectivity ? "HOST ONLINE" : "HOST OFFLINE"}
          subtitle={`Host: ${status.host_metrics.platform}`}
          icon={Wifi}
          tone={status.network.internet_connectivity ? "green" : "danger"}
        />

        <StatusCard
          title="Host & Kali CPU / RAM"
          value={`${status.host_metrics.cpu_percent.toFixed(1)}% CPU / ${status.host_metrics.ram_percent.toFixed(1)}% RAM`}
          subtitle={
            status.kali_metrics_available
              ? `Kali: ${status.kali_cpu_percent?.toFixed(1)}% CPU / ${status.kali_ram_percent?.toFixed(1)}% RAM`
              : `${status.host_metrics.ram_used_gb} / ${status.host_metrics.ram_total_gb} GB • Kali: Awaiting Agent`
          }
          icon={Cpu}
          tone="cyan"
          monospaceValue
        />

        <StatusCard
          title="Daily Challenges"
          value={String(status.progress.daily_challenges_completed)}
          subtitle="Completed today (SQLite tracked)"
          icon={CheckCircle2}
          tone={status.progress.daily_challenges_completed > 0 ? "green" : "neutral"}
          monospaceValue
        />

        <StatusCard
          title="Total Completed"
          value={String(status.progress.total_challenges_completed)}
          subtitle={`${status.progress.total_targets} total target(s) in database`}
          icon={Award}
          tone={status.progress.total_challenges_completed > 0 ? "green" : "neutral"}
          monospaceValue
        />

        <StatusCard
          title="VirtualBox CLI"
          value={status.virtualbox.version ?? "Not Detected"}
          subtitle={status.virtualbox.vboxmanage_path ?? "VBoxManage not found"}
          icon={HardDrive}
          tone={status.virtualbox.installed ? "green" : "warning"}
          monospaceValue
        />
      </section>

      {/* Bottom Split: Detected VirtualBox Inventory + Recent Activity Feed */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-3">
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                Detected VirtualBox Machines
              </h3>
              <p className="text-xs text-soc-muted">
                Live output from VBoxManage without hardcoded UUIDs or VM names
              </p>
            </div>
            <span className="rounded bg-soc-secondary px-2 py-1 font-mono text-xs text-soc-cyan">
              {vms.length} detected
            </span>
          </div>

          {vms.length === 0 ? (
            <div className="py-8 text-center font-mono text-xs text-soc-muted">
              {status.virtualbox.installed
                ? "VirtualBox detected, but no registered VMs were returned by VBoxManage list vms."
                : "VirtualBox was not detected on this Windows host."}
            </div>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-soc-border font-mono text-soc-muted">
                  <tr>
                    <th className="py-2 pr-3">VM Name</th>
                    <th className="py-2 pr-3">UUID</th>
                    <th className="py-2 pr-3">State</th>
                    <th className="py-2">Role</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-soc-border/60 font-mono">
                  {vms.map((vm) => (
                    <tr key={vm.vbox_uuid} className="hover:bg-soc-secondary/50">
                      <td className="py-2.5 pr-3 font-sans font-medium text-soc-text">{vm.name}</td>
                      <td className="py-2.5 pr-3 text-soc-muted">{vm.vbox_uuid}</td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] uppercase ${
                            vm.state === "running"
                              ? "bg-soc-green/15 text-soc-green"
                              : "bg-soc-secondary text-soc-muted"
                          }`}
                        >
                          {vm.state}
                        </span>
                      </td>
                      <td className="py-2.5">
                        {vm.is_kali_selected ? (
                          <span className="text-soc-green">Selected Kali</span>
                        ) : (
                          <span className="text-soc-muted">Unassigned (Phase 2)</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-3">
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                Recent Activity Logs
              </h3>
              <p className="text-xs text-soc-muted">
                Live audit trail stored in SQLite (`audit_logs`)
              </p>
            </div>
            <span className="rounded bg-soc-secondary px-2 py-1 font-mono text-xs text-soc-muted">
              Latest {status.recent_activities.length}
            </span>
          </div>

          {status.recent_activities.length === 0 ? (
            <div className="py-8 text-center font-mono text-xs text-soc-muted">
              No audit log entries recorded yet.
            </div>
          ) : (
            <ul className="mt-3 divide-y divide-soc-border/60">
              {status.recent_activities.map((entry) => (
                <li key={entry.id} className="flex items-start justify-between gap-3 py-2.5 text-xs">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-soc-cyan">{entry.action}</span>
                      <span className="rounded bg-soc-secondary px-1.5 py-0.5 font-mono text-[10px] text-soc-muted">
                        {entry.actor}
                      </span>
                    </div>
                    {entry.details && (
                      <p className="mt-0.5 truncate text-soc-text">{entry.details}</p>
                    )}
                  </div>
                  <span className="shrink-0 font-mono text-[11px] text-soc-muted">
                    {new Date(entry.created_at).toLocaleTimeString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
