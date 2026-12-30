import {
  Activity,
  BookOpen,
  CalendarCheck,
  Crosshair,
  Flag,
  LayoutDashboard,
  MonitorCog,
  Network,
  Radar,
  ScrollText,
  Settings,
  Shield,
  Terminal,
} from "lucide-react";
import type { NavSectionId } from "../types/status";

export interface NavItem {
  id: NavSectionId;
  label: string;
  phase: string;
  ready: boolean;
  icon: typeof LayoutDashboard;
}

export const NAV_ITEMS: NavItem[] = [
  { id: "dashboard", label: "Dashboard", phase: "Phase 1", ready: true, icon: LayoutDashboard },
  { id: "vm-manager", label: "Virtual Machine Manager", phase: "Phase 2", ready: true, icon: MonitorCog },
  { id: "vpn-manager", label: "VPN Manager", phase: "Phase 3", ready: true, icon: Shield },
  { id: "network-monitor", label: "Network Monitor", phase: "Phase 3", ready: true, icon: Network },
  { id: "remote-terminal", label: "Remote Terminal", phase: "Phase 4", ready: true, icon: Terminal },
  { id: "target-manager", label: "HTB Target Manager", phase: "Phase 4", ready: true, icon: Crosshair },
  { id: "reconnaissance", label: "Reconnaissance", phase: "Phase 4", ready: true, icon: Radar },
  { id: "ctf-workspace", label: "CTF Workspace", phase: "Phase 5", ready: true, icon: BookOpen },
  { id: "flags-writeups", label: "Flags & Write-ups", phase: "Phase 5", ready: true, icon: Flag },
  { id: "daily-progress", label: "Daily Progress", phase: "Phase 5", ready: true, icon: CalendarCheck },
  { id: "activity-logs", label: "Activity Logs", phase: "Phase 1", ready: true, icon: ScrollText },
  { id: "settings", label: "Settings", phase: "Phase 1", ready: true, icon: Settings },
];

interface SidebarProps {
  activeSection: NavSectionId;
  onSelect: (id: NavSectionId) => void;
}

export function Sidebar({ activeSection, onSelect }: SidebarProps) {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-soc-border bg-soc-secondary">
      <div className="flex items-center gap-3 border-b border-soc-border px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-soc-green/40 bg-soc-green/10 text-soc-green">
          <Activity className="h-5 w-5" />
        </div>
        <div>
          <h1 className="font-heading text-base font-bold tracking-wider text-soc-text">
            HTB CONNECT
          </h1>
          <p className="font-mono text-[11px] text-soc-muted">SOC LAB CONTROLLER</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm transition-colors ${
                active
                  ? "border border-soc-green/40 bg-soc-green/10 text-soc-green"
                  : "border border-transparent text-soc-muted hover:bg-soc-card hover:text-soc-text"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate font-medium">{item.label}</span>
              </span>
              {!item.ready && (
                <span className="ml-2 shrink-0 rounded bg-soc-card px-1.5 py-0.5 font-mono text-[10px] text-soc-muted">
                  {item.phase}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-soc-border px-4 py-3 font-mono text-[11px] text-soc-muted">
        <div className="flex items-center justify-between">
          <span>BUILD</span>
          <span className="text-soc-cyan">v0.1.0-phase1</span>
        </div>
      </div>
    </aside>
  );
}
