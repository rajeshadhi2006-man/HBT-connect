import { useCallback, useEffect, useState } from "react";
import { Activity, Globe, Network, RefreshCw, Route, Server } from "lucide-react";
import { apiClient } from "../services/api";
import type { NetworkMonitorSnapshot } from "../types/status";

export function NetworkMonitorPage() {
  const [snapshot, setSnapshot] = useState<NetworkMonitorSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [probeIp, setProbeIp] = useState("");
  const [probePort, setProbePort] = useState("445");
  const [pingResult, setPingResult] = useState<string | null>(null);
  const [portResult, setPortResult] = useState<string | null>(null);
  const [traceResult, setTraceResult] = useState<string | null>(null);

  const loadSnapshot = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getNetworkMonitor();
      setSnapshot(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load Kali network diagnostics. Verify Kali SSH & Agent in Virtual Machine Manager."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  const handlePing = async () => {
    if (!probeIp.trim()) return;
    setPingResult("Pinging from Kali...");
    try {
      const res = await apiClient.pingFromKali(probeIp.trim(), 2);
      setPingResult(
        `${res.target}: ${res.reachable ? "REACHABLE" : "UNREACHABLE"}\n${res.output}`
      );
    } catch (err) {
      setPingResult(err instanceof Error ? err.message : "Ping failed");
    }
  };

  const handlePortCheck = async () => {
    if (!probeIp.trim()) return;
    setPortResult("Testing TCP port from Kali...");
    try {
      const res = await apiClient.checkTcpPortFromKali(probeIp.trim(), Number(probePort));
      setPortResult(
        `${res.target}:${res.port} -> ${res.open ? "OPEN" : `CLOSED (${res.error ?? "unreachable"})`}`
      );
    } catch (err) {
      setPortResult(err instanceof Error ? err.message : "Port check failed");
    }
  };

  const handleTraceroute = async () => {
    if (!probeIp.trim()) return;
    setTraceResult("Tracing route from Kali...");
    try {
      const res = await apiClient.tracerouteFromKali(probeIp.trim());
      setTraceResult(`${res.target} traceroute:\n${res.output}`);
    } catch (err) {
      setTraceResult(err instanceof Error ? err.message : "Traceroute failed");
    }
  };

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-soc-border bg-soc-card p-5">
        <div>
          <h3 className="font-heading text-base font-semibold text-soc-text">
            Kali Network Monitor & Diagnostics
          </h3>
          <p className="text-xs text-soc-muted">
            Live inspection of tun0, eth0, wlan0, routing table, DNS resolution, and target reachability from inside Kali
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadSnapshot()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Diagnostics
        </button>
      </section>

      {error && (
        <div className="rounded-md border border-soc-warning/40 bg-soc-warning/10 px-4 py-3 font-mono text-xs text-soc-warning">
          {error}
        </div>
      )}

      {snapshot && (
        <>
          {/* Summary Row */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-soc-border bg-soc-card p-4 font-mono text-xs">
              <div className="flex items-center gap-2 text-soc-muted">
                <Network className="h-4 w-4 text-soc-cyan" />
                DEFAULT GATEWAY
              </div>
              <div className="mt-2 text-base font-semibold text-soc-text">
                {snapshot.default_gateway ?? "None"}
              </div>
            </div>

            <div className="rounded-lg border border-soc-border bg-soc-card p-4 font-mono text-xs">
              <div className="flex items-center gap-2 text-soc-muted">
                <Globe className="h-4 w-4 text-soc-green" />
                KALI INTERNET
              </div>
              <div
                className={`mt-2 text-base font-semibold ${
                  snapshot.internet_connectivity ? "text-soc-green" : "text-soc-danger"
                }`}
              >
                {snapshot.internet_connectivity ? "ONLINE" : "OFFLINE"}
              </div>
            </div>

            <div className="rounded-lg border border-soc-border bg-soc-card p-4 font-mono text-xs">
              <div className="flex items-center gap-2 text-soc-muted">
                <Server className="h-4 w-4 text-soc-cyan" />
                DNS RESOLUTION
              </div>
              <div
                className={`mt-2 text-base font-semibold ${
                  snapshot.dns.resolution_working ? "text-soc-green" : "text-soc-warning"
                }`}
              >
                {snapshot.dns.resolution_working ? "OK" : "FAILED"}
              </div>
              <div className="mt-0.5 truncate text-[11px] text-soc-muted">
                NS: {snapshot.dns.nameservers.join(", ") || "none"}
              </div>
            </div>

            <div className="rounded-lg border border-soc-border bg-soc-card p-4 font-mono text-xs">
              <div className="flex items-center gap-2 text-soc-muted">
                <Activity className="h-4 w-4 text-soc-green" />
                tun0 VPN IP
              </div>
              <div className="mt-2 text-base font-semibold text-soc-green">
                {snapshot.tun0.vpn_ip ?? "Not Detected"}
              </div>
            </div>
          </section>

          {/* Interfaces & Routing Table */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-soc-border bg-soc-card p-5">
              <h4 className="border-b border-soc-border pb-2.5 font-heading text-sm font-semibold text-soc-text">
                Network Interfaces (`ip addr`)
              </h4>
              <div className="mt-3 space-y-2.5 font-mono text-xs">
                {snapshot.interfaces.map((iface) => (
                  <div
                    key={iface.name}
                    className="rounded border border-soc-border bg-soc-secondary p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-soc-cyan">{iface.name}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                          iface.state === "up"
                            ? "bg-soc-green/15 text-soc-green"
                            : "bg-soc-card text-soc-muted"
                        }`}
                      >
                        {iface.state}
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-soc-text">
                      IPv4: {iface.ipv4.join(", ") || "none"}
                    </div>
                    <div className="text-[11px] text-soc-muted">
                      MAC: {iface.mac ?? "n/a"} {iface.mtu ? `• MTU ${iface.mtu}` : ""}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-soc-border bg-soc-card p-5">
              <div className="flex items-center gap-2 border-b border-soc-border pb-2.5">
                <Route className="h-4 w-4 text-soc-cyan" />
                <h4 className="font-heading text-sm font-semibold text-soc-text">
                  Routing Table (`ip route`)
                </h4>
              </div>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-soc-border text-soc-muted">
                    <tr>
                      <th className="py-2 pr-3">Destination</th>
                      <th className="py-2 pr-3">Gateway</th>
                      <th className="py-2 pr-3">Dev</th>
                      <th className="py-2">Metric</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-soc-border/60">
                    {snapshot.routes.map((route, idx) => (
                      <tr key={`${route.dst}-${route.dev}-${idx}`}>
                        <td className="py-2 pr-3 text-soc-text">{route.dst}</td>
                        <td className="py-2 pr-3 text-soc-cyan">{route.gateway ?? "direct"}</td>
                        <td className="py-2 pr-3 text-soc-green">{route.dev}</td>
                        <td className="py-2 text-soc-muted">{route.metric ?? "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          {/* Connectivity & Port Probes */}
          <section className="rounded-lg border border-soc-border bg-soc-card p-5">
            <h4 className="border-b border-soc-border pb-2.5 font-heading text-sm font-semibold text-soc-text">
              Target Connectivity & TCP Port Diagnostics
            </h4>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={probeIp}
                onChange={(e) => setProbeIp(e.target.value)}
                placeholder="Authorized Target IP (e.g. 10.129.x.x)"
                className="w-64 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
              <button
                type="button"
                onClick={() => void handlePing()}
                className="rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20"
              >
                Ping Target
              </button>
              <input
                type="number"
                value={probePort}
                onChange={(e) => setProbePort(e.target.value)}
                className="w-24 rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
              <button
                type="button"
                onClick={() => void handlePortCheck()}
                className="rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20"
              >
                Test TCP Port
              </button>
              <button
                type="button"
                onClick={() => void handleTraceroute()}
                className="rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan"
              >
                Traceroute
              </button>
            </div>

            {(pingResult || portResult || traceResult) && (
              <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
                {pingResult && (
                  <pre className="overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] text-soc-text">
                    {pingResult}
                  </pre>
                )}
                {portResult && (
                  <pre className="overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] text-soc-cyan">
                    {portResult}
                  </pre>
                )}
                {traceResult && (
                  <pre className="lg:col-span-2 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] text-soc-text">
                    {traceResult}
                  </pre>
                )}
              </div>
            )}
          </section>

          {/* Diagnostic Snapshots */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-soc-border bg-soc-card p-5">
              <h4 className="border-b border-soc-border pb-2 font-heading text-sm font-semibold text-soc-text">
                `ip -brief link` & `nmcli connection show`
              </h4>
              <pre className="mt-3 h-44 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] text-soc-text">
                {snapshot.diagnostics.ip_link}
                {snapshot.diagnostics.nmcli_connections
                  ? `\n\n${snapshot.diagnostics.nmcli_connections}`
                  : ""}
              </pre>
            </div>
            <div className="rounded-lg border border-soc-border bg-soc-card p-5">
              <h4 className="border-b border-soc-border pb-2 font-heading text-sm font-semibold text-soc-text">
                Listening Sockets (`ss -tuln`)
              </h4>
              <pre className="mt-3 h-44 overflow-auto rounded border border-soc-border bg-soc-bg p-3 font-mono text-[11px] text-soc-text">
                {snapshot.diagnostics.listening_sockets || "No socket output"}
              </pre>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
