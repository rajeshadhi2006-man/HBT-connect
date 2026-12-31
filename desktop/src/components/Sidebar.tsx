import { useState } from "react";
import {
  Activity,
  BookOpen,
  CalendarCheck,
  ChevronDown,
  ChevronUp,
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
  Zap,
} from "lucide-react";
import type { NavSectionId } from "../types/status";

export interface NavItem {
  id: NavSectionId;
  label: string;
  essential: boolean;
  icon: typeof LayoutDashboard;
}

export const NAV_ITEMS: NavItem[] = [
  { id: "quick-connect", label: "Quick Connect", essential: true, icon: Zap },
  { id: "dashboard", label: "Dashboard", essential: true, icon: LayoutDashboard },
  { id: "vm-manager", label: "VirtualBox VMs", essential: true, icon: MonitorCog },
  { id: "vpn-manager", label: "VPN Manager", essential: true, icon: Shield },
  { id: "network-monitor", label: "Network Monitor", essential: true, icon: Network },
  { id: "remote-terminal", label: "Kali Terminal + AI", essential: true, icon: Terminal },
  { id: "target-manager", label: "HTB Targets", essential: false, icon: Crosshair },
  { id: "reconnaissance", label: "Reconnaissance", essential: false, icon: Radar },
  { id: "ctf-workspace", label: "CTF Notes", essential: false, icon: BookOpen },
  { id: "flags-writeups", label: "Flags & Write-ups", essential: false, icon: Flag },
  { id: "daily-progress", label: "Daily Progress", essential: false, icon: CalendarCheck },
  { id: "activity-logs", label: "Activity Logs", essential: false, icon: ScrollText },
  { id: "settings", label: "Settings", essential: true, icon: Settings },
];

interface SidebarProps {
  activeSection: NavSectionId;
  onSelect: (id: NavSectionId) => void;
}

export function Sidebar({ activeSection, onSelect }: SidebarProps) {
  const [showAllTools, setShowAllTools] = useState(false);

  const visibleItems = showAllTools
    ? NAV_ITEMS
    : NAV_ITEMS.filter((item) => item.essential || item.id === activeSection);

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
          <p className="font-mono text-[11px] text-soc-muted">SIMPLE LAB CONTROL</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {visibleItems.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm transition-colors ${
                active
                  ? "border border-soc-green/40 bg-soc-green/10 text-soc-green"
                  : "border border-transparent text-soc-muted hover:bg-soc-card hover:text-soc-text"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate font-medium">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-soc-border p-3">
        <button
          type="button"
          onClick={() => setShowAllTools((v) => !v)}
          className="flex w-full items-center justify-between rounded border border-soc-border bg-soc-card px-3 py-2 font-mono text-xs text-soc-cyan hover:border-soc-cyan"
        >
          <span>{showAllTools ? "Connection Mode" : "All 13 Lab Tools"}</span>
          {showAllTools ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>
      </div>
    </aside>
  );
}
