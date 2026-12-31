export type NavSectionId =
  | "quick-connect"
  | "dashboard"
  | "vm-manager"
  | "vpn-manager"
  | "network-monitor"
  | "remote-terminal"
  | "target-manager"
  | "reconnaissance"
  | "ctf-workspace"
  | "flags-writeups"
  | "daily-progress"
  | "activity-logs"
  | "settings";

export interface VirtualBoxSummary {
  installed: boolean;
  vboxmanage_path: string | null;
  version: string | null;
  registered_vms_count: number;
  running_vms_count: number;
  selected_kali_vm_name: string | null;
  selected_kali_vm_uuid: string | null;
  selected_kali_vm_state: string;
}

export interface VirtualMachineInfo {
  vbox_uuid: string;
  name: string;
  state: string;
  is_kali_selected: boolean;
}

export interface NetworkAdapterInfo {
  slot: number;
  mode: string;
  hardware: string | null;
  mac: string | null;
  cable_connected: boolean;
  attachment: string | null;
  nat_forwards: string[];
}

export interface DetailedVirtualMachineInfo {
  vbox_uuid: string;
  name: string;
  state: string;
  os_type: string | null;
  memory_mb: number | null;
  cpus: number | null;
  network_mode: string | null;
  network_adapters: NetworkAdapterInfo[];
  guest_ips: string[];
  guest_ip: string | null;
  ssh_port: number;
  ssh_username: string | null;
  is_kali_selected: boolean;
}

export interface VmActionResponse {
  vbox_uuid: string;
  action: string;
  state: string;
  message: string;
}

export interface KaliConnectionConfig {
  selected_vm_uuid: string | null;
  selected_vm_name: string | null;
  ssh_host: string | null;
  ssh_port: number;
  ssh_username: string | null;
  ssh_key_path: string | null;
  public_key: string | null;
  host_fingerprint: string | null;
  agent_status: string;
  last_seen_at: string | null;
}

export interface SshKeyPairResponse {
  key_path: string;
  public_key: string;
}

export interface SshTestResponse {
  connected: boolean;
  host_fingerprint: string | null;
  remote_identity: string;
  message: string;
}

export interface KaliInterfaceInfo {
  name: string;
  state: string;
  mac: string | null;
  ipv4: string[];
  ipv6: string[];
}

export interface KaliLiveStatus {
  agent_version: string;
  timestamp_utc: string;
  primary_ip: string | null;
  default_gateway: string | null;
  interfaces: KaliInterfaceInfo[];
  vpn: {
    tun0_present: boolean;
    tun0_state: string;
    vpn_ip: string | null;
    openvpn_running: boolean;
    openvpn_pids: number[];
  };
  health: {
    hostname: string;
    os_name: string;
    kernel: string;
    arch: string;
    uptime_seconds: number;
    cpu_percent: number;
    load_avg: number[];
    ram_total_mb: number;
    ram_used_mb: number;
    ram_percent: number;
    disk_total_gb: number;
    disk_used_gb: number;
    disk_percent: number;
    tools_available: Record<string, boolean>;
  };
}

export interface KaliDeployResponse {
  deployed: boolean;
  files_uploaded: number;
  remote_path: string;
  agent_status: KaliLiveStatus;
}

export interface VpnProfileMeta {
  name: string;
  remote_endpoint: string | null;
  sha256: string;
  imported_at: string;
}

export interface VpnLiveStatus {
  status: string;
  profile_name: string | null;
  remote_endpoint: string | null;
  tun0_present: boolean;
  tun0_state: string;
  vpn_ip: string | null;
  openvpn_running: boolean;
  pid: number | null;
  error_message: string | null;
  connected_at: string | null;
}

export interface VpnLogsResponse {
  lines: string[];
  detected_error: string | null;
}

export interface NetworkRouteEntry {
  dst: string;
  gateway: string | null;
  dev: string;
  protocol: string | null;
  metric: number | null;
}

export interface NetworkMonitorSnapshot {
  interfaces: Array<{
    name: string;
    state: string;
    mac: string | null;
    mtu?: number | null;
    ipv4: string[];
    ipv6: string[];
  }>;
  default_gateway: string | null;
  routes: NetworkRouteEntry[];
  dns: {
    nameservers: string[];
    resolution_working: boolean;
    sample_resolution: string | null;
  };
  internet_connectivity: boolean;
  tun0: {
    tun0_present: boolean;
    tun0_state: string;
    vpn_ip: string | null;
    openvpn_running: boolean;
    openvpn_pids: number[];
  };
  target_reachability: {
    target: string;
    reachable: boolean;
    output: string;
  } | null;
  diagnostics: {
    ip_link: string;
    nmcli_connections: string;
    listening_sockets: string;
  };
}

export interface HtbTargetItem {
  id: number;
  name: string;
  platform: string;
  category: string;
  difficulty: string;
  operating_system: string | null;
  target_ip: string | null;
  primary_protocol: string | null;
  status: "not_started" | "in_progress" | "completed";
  tags: string | null;
  discovered_services: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChallengeSessionItem {
  id: number;
  target_id: number;
  status: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number;
  summary: string | null;
}

export interface ReconProfileItem {
  id: string;
  tool: string;
  label: string;
}

export interface ReconPreviewResult {
  target_id: number;
  target_name: string;
  target_ip: string;
  profile: string;
  tool: string;
  command_preview: string;
}

export interface ScanHistoryItem {
  id: number;
  target_id: number;
  tool_name: string;
  command_executed: string;
  target_ip: string;
  status: string;
  exit_code: number | null;
  output_text: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface CommandHistoryItem {
  id: number;
  target_id: number | null;
  session_id: string | null;
  command: string;
  executed_on: string;
  exit_code: number | null;
  created_at: string;
}

export interface CtfNoteItem {
  id: number;
  target_id: number;
  section: string;
  title: string;
  content_markdown: string;
  created_at: string;
  updated_at: string;
}

export interface FlagMaskedItem {
  id: number;
  target_id: number;
  flag_type: "user" | "root" | "challenge";
  masked_preview: string;
  is_verified: boolean;
  captured_at: string;
}

export interface WriteupItem {
  id: number;
  target_id: number;
  title: string;
  content_markdown: string;
  is_exported: boolean;
  created_at: string;
  updated_at: string;
}

export interface DailyProgressDay {
  log_date: string;
  challenges_completed: number;
  learning_hours: number;
  easy_count: number;
  medium_count: number;
  hard_count: number;
  notes: string | null;
}

export interface ProgressSummary {
  streak_days: number;
  today_challenges: number;
  today_hours: number;
  total_challenges: number;
  total_learning_hours: number;
  difficulty_stats: {
    easy: number;
    medium: number;
    hard: number;
  };
  history: DailyProgressDay[];
}

export interface QuickstartState {
  vms: Array<{
    vbox_uuid: string;
    name: string;
    state: string;
    is_kali_selected: boolean;
    ip_hint: string | null;
  }>;
  suggested_vm_uuid: string | null;
  ssh: {
    host: string | null;
    port: number;
    username: string;
    public_key: string | null;
    agent_status: string;
  };
  vpn_profiles: VpnProfileMeta[];
  windows_ovpn_files: Array<{
    name: string;
    path: string;
  }>;
  vpn_status: VpnLiveStatus | null;
  vpn_sudo_ready?: boolean;
  active_target: {
    id: number;
    name: string;
    target_ip: string | null;
    status: string;
  } | null;
}

export interface QuickConnectResponse {
  connected: boolean;
  kali_ip: string;
  vm_name: string;
  vpn_status: VpnLiveStatus | null;
  vpn_sudo_ready?: boolean;
  steps: Array<{
    step: string;
    ok: boolean;
    detail: string;
  }>;
}

export interface VpnStatusSummary {
  status: "connected" | "connecting" | "disconnected" | "error";
  tun0_status: "up" | "down" | "not_detected";
  vpn_ip: string | null;
  profile_name: string | null;
}

export interface NetworkStatusSummary {
  kali_agent_status: "connected" | "disconnected" | "not_configured";
  kali_ip: string | null;
  internet_connectivity: boolean;
  target_connectivity: "reachable" | "unreachable" | "no_target";
}

export interface HostMetrics {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  platform: string;
  uptime_seconds: number;
}

export interface TargetProgressSummary {
  active_target_name: string | null;
  active_target_ip: string | null;
  active_challenge_category: string | null;
  daily_challenges_completed: number;
  total_challenges_completed: number;
  total_targets: number;
}

export interface AuditLogEntry {
  id: number;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  details: string | null;
  created_at: string;
}

export interface DashboardStatusResponse {
  backend_online: boolean;
  database_connected: boolean;
  virtualbox: VirtualBoxSummary;
  vpn: VpnStatusSummary;
  network: NetworkStatusSummary;
  host_metrics: HostMetrics;
  kali_metrics_available: boolean;
  kali_cpu_percent: number | null;
  kali_ram_percent: number | null;
  progress: TargetProgressSummary;
  recent_activities: AuditLogEntry[];
  timestamp_utc: string;
}

export interface SettingItem {
  key: string;
  value: string;
  value_type: "string" | "integer" | "boolean" | "json";
  description: string | null;
  updated_at: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  database_connected: boolean;
  database_tables: number;
  timestamp_utc: string;
}

export interface AutonomousConfigState {
  auto_keepalive: boolean;
  auto_start_vm: boolean;
  auto_reconnect_vpn: boolean;
  runtime: {
    running: boolean;
    last_tick_utc: string | null;
    last_action: string;
    last_error: string | null;
  };
}

export interface AutoEnumerateResponse {
  target_id: number;
  target_name: string;
  target_ip: string;
  open_ports: Array<{ port: number; proto: string; service: string; banner: string }>;
  discovered_services: string;
  steps: Array<{ step: string; status: string; detail: string }>;
  nmap_output: string | null;
}

export interface AiUnitCommandItem {
  label: string;
  command: string;
  category: string;
}

export interface AiUnitRunReport {
  status: string;
  executed_at_utc: string;
  engine_used: string;
  authorized_link: string;
  target_id: number;
  target_name: string;
  target_ip: string;
  open_ports: Array<{ port: number; proto: string; service: string; banner: string }>;
  discovered_services: string;
  steps: Array<{ step: string; status: string; detail: string }>;
  summary: string;
  recommended_commands: AiUnitCommandItem[];
  nmap_output: string | null;
}

export interface AiUnitState {
  activated: boolean;
  execution_mode: "full_authorized" | "guided";
  provider: "built_in" | "gemini" | "openai" | "anthropic" | "ollama";
  model: string;
  endpoint_url: string;
  api_key_configured: boolean;
  authorized_link: string;
  target_ip: string;
  target_name: string;
  authorization_confirmed: boolean;
  last_run: AiUnitRunReport | null;
}

export interface AiUnitAnalyzeResponse {
  engine_used: string;
  answer: string;
  recommended_commands: AiUnitCommandItem[];
}

export interface ExternalTerminalLaunchResponse {
  launched: boolean;
  launcher: string;
  host: string;
  port: number;
  username: string;
}

declare global {
  interface Window {
    htbDesktop?: {
      getAppInfo: () => Promise<{
        appVersion: string;
        electronVersion: string;
        platform: string;
        backendUrl: string;
        apiToken?: string;
      }>;
    };
  }
}
