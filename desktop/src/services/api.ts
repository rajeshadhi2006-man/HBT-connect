import type {
  AiUnitAnalyzeResponse,
  AiUnitRunReport,
  AiUnitState,
  AuditLogEntry,
  AutoEnumerateResponse,
  AutonomousConfigState,
  ChallengeSessionItem,
  CommandHistoryItem,
  CtfNoteItem,
  DailyProgressDay,
  DashboardStatusResponse,
  DetailedVirtualMachineInfo,
  ExternalTerminalLaunchResponse,
  FlagMaskedItem,
  HealthResponse,
  HtbTargetItem,
  KaliConnectionConfig,
  KaliDeployResponse,
  KaliLiveStatus,
  NetworkMonitorSnapshot,
  ProgressSummary,
  QuickConnectResponse,
  QuickstartState,
  ReconPreviewResult,
  ReconProfileItem,
  ScanHistoryItem,
  SettingItem,
  SshKeyPairResponse,
  SshTestResponse,
  VirtualMachineInfo,
  VmActionResponse,
  VpnLiveStatus,
  VpnLogsResponse,
  VpnProfileMeta,
  WriteupItem,
} from "../types/status";

const DEFAULT_BACKEND_URL = "http://127.0.0.1:8765";
let cachedToken: string | null = null;

export async function getBackendBaseUrl(): Promise<string> {
  if (window.htbDesktop) {
    try {
      const info = await window.htbDesktop.getAppInfo();
      if (info.apiToken) cachedToken = info.apiToken;
      return info.backendUrl || DEFAULT_BACKEND_URL;
    } catch {
      return DEFAULT_BACKEND_URL;
    }
  }
  if (typeof window !== "undefined" && window.location.port === "8765") {
    return window.location.origin;
  }
  return DEFAULT_BACKEND_URL;
}

export async function getApiToken(): Promise<string> {
  if (cachedToken) return cachedToken;
  if (window.htbDesktop) {
    try {
      const info = await window.htbDesktop.getAppInfo();
      if (info.apiToken) {
        cachedToken = info.apiToken;
        return cachedToken;
      }
    } catch {
      // Ignore IPC errors
    }
  }
  return sessionStorage.getItem("htb_api_token") || "";
}

export function setManualApiToken(token: string): void {
  const cleaned = token.trim();
  cachedToken = cleaned;
  sessionStorage.setItem("htb_api_token", cleaned);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const [baseUrl, token] = await Promise.all([getBackendBaseUrl(), getApiToken()]);
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { "X-HTB-Token": token } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new Error(`HTTP ${response.status}: ${detail}`);
  }
  return (await response.json()) as T;
}

export const apiClient = {
  getQuickstartState: (probe = false) =>
    requestJson<QuickstartState>(`/api/v1/quickstart/state?probe=${probe ? "true" : "false"}`),
  quickConnectAll: (payload: {
    vbox_uuid?: string;
    ssh_host?: string;
    ssh_port?: number;
    ssh_username?: string;
    ssh_password?: string;
    ovpn_profile_name?: string;
    ovpn_content?: string;
    windows_ovpn_path?: string;
  }) =>
    requestJson<QuickConnectResponse>("/api/v1/quickstart/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAutonomousStatus: () =>
    requestJson<AutonomousConfigState>("/api/v1/quickstart/autonomous"),
  updateAutonomousConfig: (payload: {
    auto_keepalive?: boolean;
    auto_start_vm?: boolean;
    auto_reconnect_vpn?: boolean;
  }) =>
    requestJson<AutonomousConfigState>("/api/v1/quickstart/autonomous", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getHealth: () => requestJson<HealthResponse>("/api/v1/health"),
  getDashboardStatus: () => requestJson<DashboardStatusResponse>("/api/v1/dashboard/status"),
  getVirtualBoxVms: () => requestJson<VirtualMachineInfo[]>("/api/v1/virtualbox/vms"),
  getDetailedVms: () => requestJson<DetailedVirtualMachineInfo[]>("/api/v1/virtualbox/vms/detailed"),
  selectKaliVm: (vboxUuid: string) =>
    requestJson<VmActionResponse>(`/api/v1/virtualbox/vms/${encodeURIComponent(vboxUuid)}/select`, {
      method: "POST",
    }),
  startVm: (vboxUuid: string, mode: "gui" | "headless" = "gui") =>
    requestJson<VmActionResponse>(`/api/v1/virtualbox/vms/${encodeURIComponent(vboxUuid)}/start`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  shutdownVm: (vboxUuid: string) =>
    requestJson<VmActionResponse>(`/api/v1/virtualbox/vms/${encodeURIComponent(vboxUuid)}/shutdown`, {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),
  restartVm: (vboxUuid: string) =>
    requestJson<VmActionResponse>(`/api/v1/virtualbox/vms/${encodeURIComponent(vboxUuid)}/restart`, {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),
  getKaliConnection: () => requestJson<KaliConnectionConfig>("/api/v1/kali/connection"),
  updateKaliConnection: (payload: {
    ssh_host: string;
    ssh_port: number;
    ssh_username: string;
    ssh_key_path?: string | null;
  }) =>
    requestJson<KaliConnectionConfig>("/api/v1/kali/connection", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  generateSshKey: () =>
    requestJson<SshKeyPairResponse>("/api/v1/kali/ssh/generate-key", { method: "POST" }),
  bootstrapSshKey: (password: string) =>
    requestJson<{ installed: boolean; public_key: string; message: string }>(
      "/api/v1/kali/ssh/bootstrap-key",
      {
        method: "POST",
        body: JSON.stringify({ password }),
      }
    ),
  testKaliSsh: () => requestJson<SshTestResponse>("/api/v1/kali/ssh/test", { method: "POST" }),
  deployKaliAgent: () =>
    requestJson<KaliDeployResponse>("/api/v1/kali/agent/deploy", { method: "POST" }),
  getKaliLiveStatus: () => requestJson<KaliLiveStatus>("/api/v1/kali/status"),
  getVpnProfiles: () => requestJson<VpnProfileMeta[]>("/api/v1/vpn/profiles"),
  importVpnProfile: (name: string, content: string) =>
    requestJson<VpnProfileMeta>("/api/v1/vpn/profiles", {
      method: "POST",
      body: JSON.stringify({ name, content }),
    }),
  deleteVpnProfile: (name: string) =>
    requestJson<{ deleted: boolean; name: string }>(
      `/api/v1/vpn/profiles/${encodeURIComponent(name)}?confirm=true`,
      { method: "DELETE" }
    ),
  getVpnStatus: () => requestJson<VpnLiveStatus>("/api/v1/vpn/status"),
  connectVpn: (profileName: string) =>
    requestJson<VpnLiveStatus>("/api/v1/vpn/connect", {
      method: "POST",
      body: JSON.stringify({ profile_name: profileName }),
    }),
  disconnectVpn: () =>
    requestJson<VpnLiveStatus>("/api/v1/vpn/disconnect", { method: "POST" }),
  retryVpn: () =>
    requestJson<VpnLiveStatus>("/api/v1/vpn/retry", { method: "POST" }),
  getVpnLogs: (lines = 80) =>
    requestJson<VpnLogsResponse>(`/api/v1/vpn/logs?lines=${lines}`),
  getNetworkMonitor: (targetIp?: string) =>
    requestJson<NetworkMonitorSnapshot>(
      targetIp
        ? `/api/v1/network/monitor?target_ip=${encodeURIComponent(targetIp)}`
        : "/api/v1/network/monitor"
    ),
  pingFromKali: (targetIp: string, count = 2) =>
    requestJson<{ target: string; reachable: boolean; output: string }>(
      "/api/v1/network/ping",
      {
        method: "POST",
        body: JSON.stringify({ target_ip: targetIp, count }),
      }
    ),
  checkTcpPortFromKali: (targetIp: string, port: number) =>
    requestJson<{ target: string; port: number; open: boolean; error?: string }>(
      "/api/v1/network/port-check",
      {
        method: "POST",
        body: JSON.stringify({ target_ip: targetIp, port }),
      }
    ),
  tracerouteFromKali: (targetIp: string) =>
    requestJson<{ target: string; completed: boolean; output: string }>(
      "/api/v1/network/traceroute",
      {
        method: "POST",
        body: JSON.stringify({ target_ip: targetIp, count: 1 }),
      }
    ),
  getTargets: () => requestJson<HtbTargetItem[]>("/api/v1/targets"),
  createTarget: (payload: {
    name: string;
    platform?: string;
    category: string;
    difficulty: string;
    operating_system?: string;
    target_ip?: string;
    primary_protocol?: string;
    tags?: string;
  }) =>
    requestJson<HtbTargetItem>("/api/v1/targets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  seedDancingTarget: () =>
    requestJson<HtbTargetItem>("/api/v1/targets/seed-dancing", { method: "POST" }),
  updateTarget: (
    targetId: number,
    payload: {
      target_ip?: string;
      status?: "not_started" | "in_progress" | "completed";
      discovered_services?: string;
      tags?: string;
    }
  ) =>
    requestJson<HtbTargetItem>(`/api/v1/targets/${targetId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteTarget: (targetId: number) =>
    requestJson<{ deleted: boolean; id: number; name: string }>(
      `/api/v1/targets/${targetId}?confirm=true`,
      { method: "DELETE" }
    ),
  getTargetSessions: (targetId?: number) =>
    requestJson<ChallengeSessionItem[]>(
      targetId ? `/api/v1/targets/sessions?target_id=${targetId}` : "/api/v1/targets/sessions"
    ),
  startTargetSession: (targetId: number) =>
    requestJson<ChallengeSessionItem>(`/api/v1/targets/${targetId}/sessions/start`, {
      method: "POST",
    }),
  autoEnumerateTarget: (targetId: number) =>
    requestJson<AutoEnumerateResponse>(`/api/v1/targets/${targetId}/auto-enumerate`, {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),
  stopTargetSession: (sessionId: number, summary?: string) =>
    requestJson<ChallengeSessionItem>(`/api/v1/targets/sessions/${sessionId}/stop`, {
      method: "POST",
      body: JSON.stringify({ summary }),
    }),
  getReconProfiles: () => requestJson<ReconProfileItem[]>("/api/v1/recon/profiles"),
  previewRecon: (payload: { target_id: number; profile: string; ports?: string }) =>
    requestJson<ReconPreviewResult>("/api/v1/recon/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  executeRecon: (payload: {
    target_id: number;
    profile: string;
    ports?: string;
    timeout_seconds: number;
    confirm: boolean;
  }) =>
    requestJson<ScanHistoryItem>("/api/v1/recon/execute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReconHistory: (targetId?: number) =>
    requestJson<ScanHistoryItem[]>(
      targetId ? `/api/v1/recon/history?target_id=${targetId}` : "/api/v1/recon/history"
    ),
  getTerminalHistory: (limit = 50) =>
    requestJson<CommandHistoryItem[]>(`/api/v1/terminal/history?limit=${limit}`),
  searchCtfChallenges: (q?: string, tag?: string) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (tag) params.set("tag", tag);
    const qs = params.toString();
    return requestJson<HtbTargetItem[]>(qs ? `/api/v1/ctf/search?${qs}` : "/api/v1/ctf/search");
  },
  getCtfNotes: (targetId?: number) =>
    requestJson<CtfNoteItem[]>(
      targetId ? `/api/v1/ctf/notes?target_id=${targetId}` : "/api/v1/ctf/notes"
    ),
  createCtfNote: (payload: {
    target_id: number;
    section: string;
    title: string;
    content_markdown: string;
  }) =>
    requestJson<CtfNoteItem>("/api/v1/ctf/notes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCtfNote: (noteId: number) =>
    requestJson<{ deleted: boolean; id: number }>(`/api/v1/ctf/notes/${noteId}`, {
      method: "DELETE",
    }),
  getFlags: (targetId?: number) =>
    requestJson<FlagMaskedItem[]>(
      targetId ? `/api/v1/flags?target_id=${targetId}` : "/api/v1/flags"
    ),
  storeFlag: (payload: {
    target_id: number;
    flag_type: "user" | "root" | "challenge";
    flag_value: string;
    is_verified?: boolean;
  }) =>
    requestJson<FlagMaskedItem>("/api/v1/flags", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revealFlag: (flagId: number) =>
    requestJson<{ id: number; flag_type: string; value: string }>(
      `/api/v1/flags/${flagId}/reveal`,
      {
        method: "POST",
        body: JSON.stringify({ confirm: true }),
      }
    ),
  deleteFlag: (flagId: number) =>
    requestJson<{ deleted: boolean; id: number }>(`/api/v1/flags/${flagId}`, {
      method: "DELETE",
    }),
  getWriteups: (targetId?: number) =>
    requestJson<WriteupItem[]>(
      targetId ? `/api/v1/writeups?target_id=${targetId}` : "/api/v1/writeups"
    ),
  getWriteupTemplate: (targetId: number) =>
    requestJson<{ target_id: number; title: string; content_markdown: string }>(
      `/api/v1/writeups/template/${targetId}`
    ),
  saveWriteup: (payload: {
    target_id: number;
    title: string;
    content_markdown: string;
    writeup_id?: number;
  }) =>
    requestJson<WriteupItem>("/api/v1/writeups", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportWriteup: (writeupId: number) =>
    requestJson<WriteupItem>(`/api/v1/writeups/${writeupId}/export`, { method: "POST" }),
  getProgressSummary: (days = 14) =>
    requestJson<ProgressSummary>(`/api/v1/progress/summary?days=${days}`),
  upsertDailyProgress: (payload: {
    log_date: string;
    challenges_completed: number;
    learning_hours: number;
    easy_count: number;
    medium_count: number;
    hard_count: number;
    notes?: string;
  }) =>
    requestJson<DailyProgressDay>("/api/v1/progress/daily", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getAuditLogs: (limit = 50) => requestJson<AuditLogEntry[]>(`/api/v1/audit-logs?limit=${limit}`),
  openExternalKaliTerminal: () =>
    requestJson<ExternalTerminalLaunchResponse>("/api/v1/terminal/open-external", {
      method: "POST",
    }),
  getAiUnitState: () => requestJson<AiUnitState>("/api/v1/ai-unit/state"),
  updateAiUnitConfig: (payload: {
    activated?: boolean;
    execution_mode?: "full_authorized" | "guided";
    provider?: "built_in" | "gemini" | "openai" | "anthropic" | "ollama";
    model?: string;
    endpoint_url?: string;
    api_key?: string;
    authorized_link?: string;
    target_ip?: string;
    target_name?: string;
    authorization_confirmed?: boolean;
  }) =>
    requestJson<AiUnitState>("/api/v1/ai-unit/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  runAiUnit: (payload: {
    target_id?: number;
    authorized_link?: string;
    target_ip?: string;
    target_name?: string;
    activate_now?: boolean;
    authorization_confirmed?: boolean;
  }) =>
    requestJson<AiUnitRunReport>("/api/v1/ai-unit/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeAiUnitTerminal: (payload: { question: string; terminal_output?: string }) =>
    requestJson<AiUnitAnalyzeResponse>("/api/v1/ai-unit/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSettings: () => requestJson<SettingItem[]>("/api/v1/settings"),
  updateSetting: (payload: {
    key: string;
    value: string;
    value_type: "string" | "integer" | "boolean" | "json";
    description?: string;
  }) =>
    requestJson<SettingItem>("/api/v1/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
