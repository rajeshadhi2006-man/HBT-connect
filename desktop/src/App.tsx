import { useState } from "react";
import { NAV_ITEMS, Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { useDashboardStatus } from "./hooks/useDashboardStatus";
import { setManualApiToken } from "./services/api";
import { ActivityLogsPage } from "./pages/ActivityLogsPage";
import { CtfWorkspacePage } from "./pages/CtfWorkspacePage";
import { DailyProgressPage } from "./pages/DailyProgressPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FlagsWriteupsPage } from "./pages/FlagsWriteupsPage";
import { NetworkMonitorPage } from "./pages/NetworkMonitorPage";
import { QuickConnectPage } from "./pages/QuickConnectPage";
import { ReconnaissancePage } from "./pages/ReconnaissancePage";
import { RemoteTerminalPage } from "./pages/RemoteTerminalPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TargetManagerPage } from "./pages/TargetManagerPage";
import { VmManagerPage } from "./pages/VmManagerPage";
import { VpnManagerPage } from "./pages/VpnManagerPage";
import type { NavSectionId } from "./types/status";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSectionId>("quick-connect");
  const [openAiInTerminal, setOpenAiInTerminal] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const { status, vms, loading, error, wsConnected, refresh } = useDashboardStatus();

  const activeItem = NAV_ITEMS.find((item) => item.id === activeSection) ?? NAV_ITEMS[0];

  const isAuthBlocked = Boolean(error && error.includes("HTTP 401"));

  const renderContent = () => {
    if (isAuthBlocked) {
      return (
        <div className="mx-auto mt-12 max-w-lg rounded-lg border border-soc-warning/40 bg-soc-card p-6">
          <h3 className="font-heading text-lg font-semibold text-soc-warning">
            Local API Token Required
          </h3>
          <p className="mt-2 text-xs text-soc-muted">
            When accessing the UI outside Electron, paste the session token from{" "}
            <code className="text-soc-cyan">backend/.keys/local_api.token</code>.
          </p>
          <div className="mt-4 flex gap-2">
            <input
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Paste X-HTB-Token..."
              className="flex-1 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
            <button
              type="button"
              onClick={() => {
                setManualApiToken(tokenInput);
                setTokenInput("");
                void refresh();
              }}
              className="rounded border border-soc-green/40 bg-soc-green/10 px-4 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20"
            >
              Unlock
            </button>
          </div>
        </div>
      );
    }

    switch (activeSection) {
      case "quick-connect":
        return (
          <QuickConnectPage
            onRefreshDashboard={refresh}
            onOpenTerminal={(withAi = false) => {
              setOpenAiInTerminal(withAi);
              setActiveSection("remote-terminal");
            }}
          />
        );
      case "dashboard":
        return <DashboardPage status={status} vms={vms} error={error} />;
      case "vm-manager":
        return <VmManagerPage dashboardStatus={status} onRefreshDashboard={refresh} />;
      case "vpn-manager":
        return <VpnManagerPage onRefreshDashboard={refresh} />;
      case "network-monitor":
        return <NetworkMonitorPage />;
      case "remote-terminal":
        return <RemoteTerminalPage initialAiOpen={openAiInTerminal} />;
      case "target-manager":
        return <TargetManagerPage onRefreshDashboard={refresh} />;
      case "reconnaissance":
        return <ReconnaissancePage />;
      case "ctf-workspace":
        return <CtfWorkspacePage />;
      case "flags-writeups":
        return <FlagsWriteupsPage />;
      case "daily-progress":
        return <DailyProgressPage onRefreshDashboard={refresh} />;
      case "activity-logs":
        return <ActivityLogsPage />;
      case "settings":
        return <SettingsPage />;
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-soc-bg text-soc-text">
      <Sidebar activeSection={activeSection} onSelect={setActiveSection} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          title={activeItem.label}
          status={status}
          wsConnected={wsConnected}
          loading={loading}
          onRefresh={() => {
            void refresh();
          }}
        />
        <main className="flex-1 overflow-y-auto p-6">{renderContent()}</main>
      </div>
    </div>
  );
}

export default App;
