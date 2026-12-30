import { useCallback, useEffect, useState } from "react";
import { apiClient, getApiToken, getBackendBaseUrl } from "../services/api";
import type { DashboardStatusResponse, VirtualMachineInfo } from "../types/status";

export function useDashboardStatus() {
  const [status, setStatus] = useState<DashboardStatusResponse | null>(null);
  const [vms, setVms] = useState<VirtualMachineInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [dash, vmList] = await Promise.all([
        apiClient.getDashboardStatus(),
        apiClient.getVirtualBoxVms(),
      ]);
      setStatus(dash);
      setVms(vmList);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach backend service");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    let ws: WebSocket | null = null;
    let cancelled = false;
    let reconnectTimer: number | null = null;

    const connectWs = async () => {
      const [baseUrl, token] = await Promise.all([getBackendBaseUrl(), getApiToken()]);
      if (cancelled) return;
      const wsUrl = `${baseUrl.replace(/^http/, "ws")}/ws/status?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (!cancelled) setWsConnected(true);
      };

      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const parsed = JSON.parse(event.data) as DashboardStatusResponse;
          setStatus(parsed);
          setError(null);
          setLoading(false);
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onerror = () => {
        if (!cancelled) setWsConnected(false);
      };

      ws.onclose = () => {
        if (cancelled) return;
        setWsConnected(false);
        reconnectTimer = window.setTimeout(() => {
          void connectWs();
        }, 5000);
      };
    };

    void connectWs();

    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [refresh]);

  return { status, vms, loading, error, wsConnected, refresh };
}
