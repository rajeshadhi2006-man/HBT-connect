import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Copy,
  Cpu,
  HardDrive,
  KeyRound,
  Monitor,
  Network,
  Play,
  Power,
  RefreshCw,
  RotateCcw,
  Terminal,
  UploadCloud,
} from "lucide-react";
import { apiClient } from "../services/api";
import type {
  DashboardStatusResponse,
  DetailedVirtualMachineInfo,
  KaliConnectionConfig,
  KaliLiveStatus,
} from "../types/status";

interface VmManagerPageProps {
  dashboardStatus: DashboardStatusResponse | null;
  onRefreshDashboard: () => Promise<void>;
}

export function VmManagerPage({ dashboardStatus, onRefreshDashboard }: VmManagerPageProps) {
  const [vms, setVms] = useState<DetailedVirtualMachineInfo[]>([]);
  const [conn, setConn] = useState<KaliConnectionConfig | null>(null);
  const [kaliStatus, setKaliStatus] = useState<KaliLiveStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ tone: "ok" | "err"; text: string } | null>(null);

  const [sshHost, setSshHost] = useState("");
  const [sshPort, setSshPort] = useState("22");
  const [sshUsername, setSshUsername] = useState("kali");
  const [sshKeyPath, setSshKeyPath] = useState("");
  const [bootstrapPassword, setBootstrapPassword] = useState("");

  const [confirmModal, setConfirmModal] = useState<{
    action: "shutdown" | "restart";
    vm: DetailedVirtualMachineInfo;
  } | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [vmList, connCfg] = await Promise.all([
        apiClient.getDetailedVms(),
        apiClient.getKaliConnection(),
      ]);
      setVms(vmList);
      setConn(connCfg);
      if (connCfg.ssh_host) setSshHost(connCfg.ssh_host);
      if (connCfg.ssh_port) setSshPort(String(connCfg.ssh_port));
      if (connCfg.ssh_username) setSshUsername(connCfg.ssh_username);
      if (connCfg.ssh_key_path) setSshKeyPath(connCfg.ssh_key_path);
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : "Failed to inspect VirtualBox VMs",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusyAction(label);
    setFeedback(null);
    try {
      await fn();
      await loadData();
      await onRefreshDashboard();
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : `Action '${label}' failed`,
      });
    } finally {
      setBusyAction(null);
    }
  };

  const selectedVm = vms.find((vm) => vm.is_kali_selected) ?? null;

  const handleCopyPublicKey = async () => {
    if (!conn?.public_key) return;
    await navigator.clipboard.writeText(conn.public_key);
    setFeedback({ tone: "ok", text: "Copied Ed25519 public key to clipboard." });
  };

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

      {/* VirtualBox Host Overview */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-soc-border bg-soc-card p-5">
        <div>
          <h3 className="font-heading text-base font-semibold text-soc-text">
            VirtualBox Hypervisor Integration
          </h3>
          <p className="mt-1 font-mono text-xs text-soc-muted">
            {dashboardStatus?.virtualbox.installed
              ? `VBoxManage ${dashboardStatus.virtualbox.version ?? ""} • ${dashboardStatus.virtualbox.vboxmanage_path}`
              : "VirtualBox was not detected on this Windows host."}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          disabled={loading || busyAction !== null}
          className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan hover:text-soc-cyan disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Rescan VMs
        </button>
      </section>

      {/* Registered VMs List */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="border-b border-soc-border pb-3">
          <h3 className="font-heading text-base font-semibold text-soc-text">
            Detected Virtual Machines
          </h3>
          <p className="text-xs text-soc-muted">
            Select your Kali Linux VM dynamically from detected VirtualBox machines. Power actions require confirmation for shutdown/restart.
          </p>
        </div>

        <div className="mt-4 space-y-3">
          {vms.length === 0 ? (
            <p className="py-6 text-center font-mono text-xs text-soc-muted">
              {loading ? "Scanning VirtualBox machines..." : "No VirtualBox machines detected."}
            </p>
          ) : (
            vms.map((vm) => {
              const isRunning = vm.state === "running";
              const isInaccessible = vm.name === "<inaccessible>";
              return (
                <div
                  key={vm.vbox_uuid}
                  className={`rounded-lg border p-4 transition-colors ${
                    vm.is_kali_selected
                      ? "border-soc-green/50 bg-soc-green/5"
                      : "border-soc-border bg-soc-secondary"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Monitor className="h-4 w-4 text-soc-cyan" />
                        <span className="font-heading text-base font-semibold text-soc-text">
                          {vm.name}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 font-mono text-[11px] uppercase ${
                            isRunning
                              ? "bg-soc-green/15 text-soc-green"
                              : "bg-soc-card text-soc-muted"
                          }`}
                        >
                          {vm.state}
                        </span>
                        {vm.is_kali_selected && (
                          <span className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-2 py-0.5 font-mono text-[11px] text-soc-green">
                            <CheckCircle2 className="h-3 w-3" />
                            ACTIVE KALI VM
                          </span>
                        )}
                      </div>

                      <div className="font-mono text-xs text-soc-muted">
                        UUID: {vm.vbox_uuid}
                        {vm.os_type ? ` • OS: ${vm.os_type}` : ""}
                        {vm.cpus ? ` • ${vm.cpus} vCPU` : ""}
                        {vm.memory_mb ? ` • ${vm.memory_mb} MB RAM` : ""}
                      </div>

                      {vm.network_adapters.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-1 font-mono text-[11px]">
                          {vm.network_adapters.map((nic) => (
                            <span
                              key={nic.slot}
                              className="rounded border border-soc-border bg-soc-card px-2 py-0.5 text-soc-text"
                            >
                              NIC{nic.slot}: {nic.mode}
                              {nic.attachment ? ` (${nic.attachment})` : ""}
                              {nic.nat_forwards.length > 0
                                ? ` [${nic.nat_forwards.join(", ")}]`
                                : ""}
                            </span>
                          ))}
                        </div>
                      )}

                      {vm.guest_ips.length > 0 && (
                        <div className="pt-1 font-mono text-xs text-soc-cyan">
                          Detected Guest IP(s): {vm.guest_ips.join(", ")}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {!vm.is_kali_selected && !isInaccessible && (
                        <button
                          type="button"
                          disabled={busyAction !== null}
                          onClick={() =>
                            void runAction(`select-${vm.vbox_uuid}`, async () => {
                              const res = await apiClient.selectKaliVm(vm.vbox_uuid);
                              setFeedback({ tone: "ok", text: res.message });
                            })
                          }
                          className="rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
                        >
                          Select as Kali
                        </button>
                      )}

                      {!isRunning && !isInaccessible && (
                        <>
                          <button
                            type="button"
                            disabled={busyAction !== null}
                            onClick={() =>
                              void runAction(`start-gui-${vm.vbox_uuid}`, async () => {
                                const res = await apiClient.startVm(vm.vbox_uuid, "gui");
                                setFeedback({ tone: "ok", text: res.message });
                              })
                            }
                            className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
                          >
                            <Play className="h-3.5 w-3.5" />
                            Start GUI
                          </button>
                          <button
                            type="button"
                            disabled={busyAction !== null}
                            onClick={() =>
                              void runAction(`start-headless-${vm.vbox_uuid}`, async () => {
                                const res = await apiClient.startVm(vm.vbox_uuid, "headless");
                                setFeedback({ tone: "ok", text: res.message });
                              })
                            }
                            className="rounded border border-soc-border bg-soc-card px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
                          >
                            Start Headless
                          </button>
                        </>
                      )}

                      {isRunning && (
                        <>
                          <button
                            type="button"
                            disabled={busyAction !== null}
                            onClick={() => setConfirmModal({ action: "restart", vm })}
                            className="inline-flex items-center gap-1 rounded border border-soc-warning/40 bg-soc-warning/10 px-3 py-1.5 font-mono text-xs text-soc-warning hover:bg-soc-warning/20 disabled:opacity-50"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Restart
                          </button>
                          <button
                            type="button"
                            disabled={busyAction !== null}
                            onClick={() => setConfirmModal({ action: "shutdown", vm })}
                            className="inline-flex items-center gap-1 rounded border border-soc-danger/40 bg-soc-danger/10 px-3 py-1.5 font-mono text-xs text-soc-danger hover:bg-soc-danger/20 disabled:opacity-50"
                          >
                            <Power className="h-3.5 w-3.5" />
                            Graceful Shutdown
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* Kali SSH & Agent Connection */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="border-b border-soc-border pb-3">
            <h3 className="font-heading text-base font-semibold text-soc-text">
              Kali SSH & Agent Configuration
            </h3>
            <p className="text-xs text-soc-muted">
              {selectedVm
                ? `Target VM: ${selectedVm.name}`
                : "Select a Kali VM above to configure authenticated SSH communication."}
            </p>
          </div>

          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="block font-mono text-[11px] text-soc-muted">
                  SSH Host / Guest IP
                </label>
                <div className="mt-1 flex gap-2">
                  <input
                    type="text"
                    value={sshHost}
                    onChange={(e) => setSshHost(e.target.value)}
                    placeholder="e.g. 192.168.56.101 or 127.0.0.1"
                    className="w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                  />
                  {selectedVm?.guest_ips[0] && (
                    <button
                      type="button"
                      onClick={() => setSshHost(selectedVm.guest_ips[0])}
                      className="shrink-0 rounded border border-soc-border bg-soc-secondary px-2 py-1 font-mono text-[11px] text-soc-cyan hover:border-soc-cyan"
                    >
                      Use Detected
                    </button>
                  )}
                </div>
              </div>

              <div>
                <label className="block font-mono text-[11px] text-soc-muted">SSH Port</label>
                <input
                  type="number"
                  value={sshPort}
                  onChange={(e) => setSshPort(e.target.value)}
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block font-mono text-[11px] text-soc-muted">Kali Username</label>
                <input
                  type="text"
                  value={sshUsername}
                  onChange={(e) => setSshUsername(e.target.value)}
                  placeholder="kali"
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-mono text-[11px] text-soc-muted">
                  Private Key Path (optional)
                </label>
                <input
                  type="text"
                  value={sshKeyPath}
                  onChange={(e) => setSshKeyPath(e.target.value)}
                  placeholder="Auto-managed Ed25519 key"
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                disabled={!selectedVm || busyAction !== null}
                onClick={() =>
                  void runAction("save-ssh", async () => {
                    const updated = await apiClient.updateKaliConnection({
                      ssh_host: sshHost,
                      ssh_port: Number(sshPort) || 22,
                      ssh_username: sshUsername,
                      ssh_key_path: sshKeyPath || null,
                    });
                    setConn(updated);
                    setFeedback({ tone: "ok", text: "Saved Kali SSH connection settings." });
                  })
                }
                className="rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
              >
                Save SSH Settings
              </button>

              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction("gen-key", async () => {
                    const kp = await apiClient.generateSshKey();
                    setSshKeyPath(kp.key_path);
                    setFeedback({ tone: "ok", text: `Ed25519 key ready at ${kp.key_path}` });
                  })
                }
                className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
              >
                <KeyRound className="h-3.5 w-3.5 text-soc-cyan" />
                Generate Ed25519 Key
              </button>
            </div>

            {conn?.public_key && (
              <div className="rounded border border-soc-border bg-soc-secondary p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] text-soc-muted">
                    Ed25519 Public Key (for Kali ~/.ssh/authorized_keys)
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleCopyPublicKey()}
                    className="inline-flex items-center gap-1 font-mono text-[11px] text-soc-cyan hover:underline"
                  >
                    <Copy className="h-3 w-3" />
                    Copy
                  </button>
                </div>
                <p className="mt-1 break-all font-mono text-[11px] text-soc-text">
                  {conn.public_key}
                </p>

                <div className="mt-3 flex items-center gap-2 border-t border-soc-border pt-2.5">
                  <input
                    type="password"
                    value={bootstrapPassword}
                    onChange={(e) => setBootstrapPassword(e.target.value)}
                    placeholder="One-time Kali SSH password (not stored)"
                    className="flex-1 rounded border border-soc-border bg-soc-bg px-2.5 py-1 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={!bootstrapPassword || busyAction !== null}
                    onClick={() =>
                      void runAction("bootstrap-key", async () => {
                        const res = await apiClient.bootstrapSshKey(bootstrapPassword);
                        setBootstrapPassword("");
                        setFeedback({ tone: "ok", text: res.message });
                      })
                    }
                    className="rounded border border-soc-cyan/40 bg-soc-cyan/10 px-2.5 py-1 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
                  >
                    Install Key
                  </button>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-2 border-t border-soc-border pt-3">
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction("test-ssh", async () => {
                    const res = await apiClient.testKaliSsh();
                    setFeedback({
                      tone: "ok",
                      text: `${res.message} (${res.remote_identity})`,
                    });
                  })
                }
                className="inline-flex items-center gap-1.5 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
              >
                <Terminal className="h-3.5 w-3.5" />
                Test SSH Connection
              </button>

              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction("deploy-agent", async () => {
                    const res = await apiClient.deployKaliAgent();
                    setKaliStatus(res.agent_status);
                    setFeedback({
                      tone: "ok",
                      text: `Deployed ${res.files_uploaded} Kali agent files to ${res.remote_path}.`,
                    });
                  })
                }
                className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
              >
                <UploadCloud className="h-3.5 w-3.5" />
                Deploy Kali Agent
              </button>

              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction("query-kali", async () => {
                    const live = await apiClient.getKaliLiveStatus();
                    setKaliStatus(live);
                    setFeedback({
                      tone: "ok",
                      text: `Received live telemetry from ${live.health.hostname}.`,
                    });
                  })
                }
                className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
              >
                <Activity className="h-3.5 w-3.5 text-soc-green" />
                Query Kali Status
              </button>
            </div>
          </div>
        </div>

        {/* Live Kali Agent Telemetry Panel */}
        <div className="rounded-lg border border-soc-border bg-soc-card p-5">
          <div className="flex items-center justify-between border-b border-soc-border pb-3">
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                Kali Linux Agent Telemetry
              </h3>
              <p className="text-xs text-soc-muted">
                Executed securely over SSH via `python3 -m agent.cli status`
              </p>
            </div>
            <span className="rounded bg-soc-secondary px-2 py-1 font-mono text-xs text-soc-cyan uppercase">
              {conn?.agent_status ?? "not_configured"}
            </span>
          </div>

          {!kaliStatus ? (
            <div className="py-10 text-center font-mono text-xs text-soc-muted">
              Configure SSH, deploy the Kali agent, and click &ldquo;Query Kali Status&rdquo; to inspect live Kali CPU, RAM, disk, interfaces, and OpenVPN state.
            </div>
          ) : (
            <div className="mt-4 space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-3 font-mono">
                <div className="rounded border border-soc-border bg-soc-secondary p-3">
                  <div className="flex items-center gap-1.5 text-soc-muted">
                    <Cpu className="h-3.5 w-3.5 text-soc-cyan" />
                    KALI CPU / RAM
                  </div>
                  <div className="mt-1 text-sm font-semibold text-soc-green">
                    {kaliStatus.health.cpu_percent}% / {kaliStatus.health.ram_percent}%
                  </div>
                  <div className="text-[11px] text-soc-muted">
                    {kaliStatus.health.ram_used_mb} / {kaliStatus.health.ram_total_mb} MB
                  </div>
                </div>

                <div className="rounded border border-soc-border bg-soc-secondary p-3">
                  <div className="flex items-center gap-1.5 text-soc-muted">
                    <HardDrive className="h-3.5 w-3.5 text-soc-cyan" />
                    DISK & KERNEL
                  </div>
                  <div className="mt-1 text-sm font-semibold text-soc-text">
                    {kaliStatus.health.disk_percent}% used
                  </div>
                  <div className="truncate text-[11px] text-soc-muted">
                    {kaliStatus.health.hostname} • {kaliStatus.health.kernel}
                  </div>
                </div>
              </div>

              <div className="rounded border border-soc-border bg-soc-secondary p-3 font-mono">
                <div className="flex items-center gap-1.5 text-soc-muted">
                  <Network className="h-3.5 w-3.5 text-soc-cyan" />
                  KALI INTERFACES
                </div>
                <div className="mt-2 space-y-1">
                  {kaliStatus.interfaces.map((iface) => (
                    <div key={iface.name} className="flex items-center justify-between">
                      <span className="text-soc-text">
                        {iface.name}{" "}
                        <span className="text-soc-muted">({iface.state})</span>
                      </span>
                      <span className="text-soc-cyan">
                        {iface.ipv4.length > 0 ? iface.ipv4.join(", ") : "no ipv4"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {conn?.host_fingerprint && (
                <div className="font-mono text-[11px] text-soc-muted">
                  Pinned SSH Host Fingerprint: {conn.host_fingerprint}
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Confirmation Modal for VM Shutdown / Restart */}
      {confirmModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-lg border border-soc-warning/40 bg-soc-card p-6 shadow-xl">
            <h4 className="font-heading text-lg font-semibold text-soc-warning">
              Confirm VM {confirmModal.action === "shutdown" ? "Graceful Shutdown" : "Restart"}
            </h4>
            <p className="mt-2 text-sm text-soc-text">
              Are you sure you want to{" "}
              {confirmModal.action === "shutdown" ? "send an ACPI shutdown to" : "reset/restart"}{" "}
              <span className="font-mono text-soc-cyan">{confirmModal.vm.name}</span>?
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmModal(null)}
                className="rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  const { action, vm } = confirmModal;
                  setConfirmModal(null);
                  void runAction(`${action}-${vm.vbox_uuid}`, async () => {
                    const res =
                      action === "shutdown"
                        ? await apiClient.shutdownVm(vm.vbox_uuid)
                        : await apiClient.restartVm(vm.vbox_uuid);
                    setFeedback({ tone: "ok", text: res.message });
                  });
                }}
                className="rounded border border-soc-danger/50 bg-soc-danger/20 px-3 py-1.5 font-mono text-xs text-soc-danger hover:bg-soc-danger/30"
              >
                Confirm {confirmModal.action === "shutdown" ? "Shutdown" : "Restart"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
