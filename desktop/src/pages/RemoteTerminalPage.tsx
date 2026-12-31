import { useCallback, useEffect, useRef, useState } from "react";
import { FitAddon } from "@xterm/addon-fit";
import { Terminal as XTerm } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import {
  Bot,
  Clipboard,
  Copy,
  ExternalLink,
  History,
  Play,
  Plus,
  PowerOff,
  Send,
  ShieldCheck,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import { apiClient, getApiToken, getBackendBaseUrl } from "../services/api";
import type {
  AiUnitAnalyzeResponse,
  AiUnitRunReport,
  AiUnitState,
  CommandHistoryItem,
} from "../types/status";

interface TerminalTab {
  id: string;
  label: string;
  status: "connecting" | "connected" | "disconnected" | "error";
  errorMessage?: string;
}

interface TerminalSessionActions {
  copy: () => void;
  paste: () => void;
  close: () => void;
  sendCommand: (command: string) => void;
  getSelection: () => string;
}

function TerminalSessionPane({
  sessionId,
  active,
  onStatusChange,
  registerActions,
}: {
  sessionId: string;
  active: boolean;
  onStatusChange: (status: TerminalTab["status"], errorMessage?: string) => void;
  registerActions: (sessionId: string, actions: TerminalSessionActions) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const termRef = useRef<XTerm | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const term = new XTerm({
      cursorBlink: true,
      fontFamily: '"JetBrains Mono", Consolas, monospace',
      fontSize: 13,
      theme: {
        background: "#030712",
        foreground: "#E5E7EB",
        cursor: "#00FF88",
        selectionBackground: "#00E5FF33",
      },
      scrollback: 3000,
    });
    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);
    term.open(el);
    fitAddon.fit();

    termRef.current = term;
    fitRef.current = fitAddon;

    let cancelled = false;

    const connect = async () => {
      const [baseUrl, token] = await Promise.all([getBackendBaseUrl(), getApiToken()]);
      if (cancelled) return;
      const wsUrl = `${baseUrl.replace(/^http/, "ws")}/ws/terminal/${encodeURIComponent(
        sessionId
      )}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data) as {
            type: string;
            data?: string;
            status?: string;
            message?: string;
          };
          if (msg.type === "output" && msg.data) {
            term.write(msg.data);
          } else if (msg.type === "status" && msg.status === "connected") {
            onStatusChange("connected");
            fitAddon.fit();
            ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
          } else if (msg.type === "error") {
            onStatusChange("error", msg.message);
            term.writeln(`\r\n\x1b[31m[SSH Error] ${msg.message ?? "Connection failed"}\x1b[0m`);
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onclose = () => {
        if (!cancelled) {
          onStatusChange("disconnected");
          term.writeln("\r\n\x1b[33m[Session closed]\x1b[0m");
        }
      };

      ws.onerror = () => {
        if (!cancelled) {
          onStatusChange("error", "WebSocket connection failed");
        }
      };
    };

    void connect();

    term.onData((data) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "input", data }));
      }
    });

    term.attachCustomKeyEventHandler((ev) => {
      if (ev.type === "keydown" && ev.ctrlKey && ev.shiftKey && ev.key.toLowerCase() === "c") {
        const sel = term.getSelection();
        if (sel) void navigator.clipboard.writeText(sel);
        return false;
      }
      if (ev.type === "keydown" && ev.ctrlKey && ev.shiftKey && ev.key.toLowerCase() === "v") {
        void navigator.clipboard.readText().then((txt) => {
          if (txt && wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: "input", data: txt }));
          }
        });
        return false;
      }
      return true;
    });

    registerActions(sessionId, {
      copy: () => {
        const sel = term.getSelection();
        if (sel) void navigator.clipboard.writeText(sel);
      },
      paste: () => {
        void navigator.clipboard.readText().then((txt) => {
          if (txt && wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: "input", data: txt }));
          }
        });
      },
      close: () => {
        wsRef.current?.close();
      },
      sendCommand: (command: string) => {
        if (wsRef.current?.readyState === WebSocket.OPEN && command.trim()) {
          wsRef.current.send(JSON.stringify({ type: "input", data: `${command.trim()}\r` }));
          term.focus();
        }
      },
      getSelection: () => term.getSelection(),
    });

    const observer = new ResizeObserver(() => {
      if (!fitRef.current || !termRef.current) return;
      fitRef.current.fit();
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: "resize",
            cols: termRef.current.cols,
            rows: termRef.current.rows,
          })
        );
      }
    });
    observer.observe(el);

    return () => {
      cancelled = true;
      observer.disconnect();
      wsRef.current?.close();
      term.dispose();
    };
  }, [sessionId]);

  useEffect(() => {
    if (active && fitRef.current && termRef.current) {
      fitRef.current.fit();
      termRef.current.focus();
    }
  }, [active]);

  return (
    <div
      ref={containerRef}
      className={`h-full w-full p-2 ${active ? "block" : "hidden"}`}
    />
  );
}

interface RemoteTerminalPageProps {
  initialAiOpen?: boolean;
}

export function RemoteTerminalPage({ initialAiOpen = false }: RemoteTerminalPageProps) {
  const [tabs, setTabs] = useState<TerminalTab[]>(() => [
    { id: `kali-term-${Date.now()}`, label: "Kali Session 1", status: "connecting" },
  ]);
  const [activeTabId, setActiveTabId] = useState<string>(() => tabs[0].id);
  const [showHistory, setShowHistory] = useState(false);
  const [showAiPanel, setShowAiPanel] = useState(initialAiOpen);
  const [history, setHistory] = useState<CommandHistoryItem[]>([]);
  const actionsMap = useRef<Record<string, TerminalSessionActions>>({});

  // AI Kali Unit state
  const [aiState, setAiState] = useState<AiUnitState | null>(null);
  const [aiActivated, setAiActivated] = useState(false);
  const [aiMode, setAiMode] = useState<"full_authorized" | "guided">("full_authorized");
  const [aiProvider, setAiProvider] = useState<
    "built_in" | "gemini" | "openai" | "anthropic" | "ollama"
  >("built_in");
  const [aiModel, setAiModel] = useState("");
  const [aiEndpoint, setAiEndpoint] = useState("http://127.0.0.1:11434");
  const [aiApiKey, setAiApiKey] = useState("");
  const [aiLink, setAiLink] = useState("");
  const [aiTargetIp, setAiTargetIp] = useState("");
  const [aiTargetName, setAiTargetName] = useState("");
  const [aiConfirmed, setAiConfirmed] = useState(false);
  const [aiReport, setAiReport] = useState<AiUnitRunReport | null>(null);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnalysis, setAiAnalysis] = useState<AiUnitAnalyzeResponse | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiStatusMsg, setAiStatusMsg] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  const loadAiUnit = useCallback(async () => {
    try {
      const cfg = await apiClient.getAiUnitState();
      setAiState(cfg);
      setAiActivated(cfg.activated);
      setAiMode(cfg.execution_mode);
      setAiProvider(cfg.provider);
      setAiModel(cfg.model);
      setAiEndpoint(cfg.endpoint_url || "http://127.0.0.1:11434");
      setAiLink(cfg.authorized_link);
      setAiTargetIp(cfg.target_ip);
      setAiTargetName(cfg.target_name);
      setAiConfirmed(cfg.authorization_confirmed);
      setAiReport(cfg.last_run);
    } catch {
      // Ignore transient load errors
    }
  }, []);

  useEffect(() => {
    void loadAiUnit();
  }, [loadAiUnit]);

  useEffect(() => {
    if (initialAiOpen) {
      setShowAiPanel(true);
    }
  }, [initialAiOpen]);

  const handleSaveAiConfig = async (nextActivated?: boolean) => {
    setAiBusy(true);
    setAiError(null);
    setAiStatusMsg(null);
    try {
      const payload: Parameters<typeof apiClient.updateAiUnitConfig>[0] = {
        activated: nextActivated ?? aiActivated,
        execution_mode: aiMode,
        provider: aiProvider,
        model: aiModel,
        endpoint_url: aiEndpoint,
        authorized_link: aiLink,
        target_ip: aiTargetIp,
        target_name: aiTargetName,
        authorization_confirmed: aiConfirmed,
      };
      if (aiApiKey.trim()) {
        payload.api_key = aiApiKey.trim();
      }
      const updated = await apiClient.updateAiUnitConfig(payload);
      setAiApiKey("");
      setAiState(updated);
      setAiActivated(updated.activated);
      setAiTargetIp(updated.target_ip);
      setAiTargetName(updated.target_name);
      setAiStatusMsg(
        updated.activated
          ? "AI Kali Unit ACTIVATED on authorized HTB scope."
          : "AI Kali Unit configuration saved."
      );
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Failed to save AI Unit configuration");
    } finally {
      setAiBusy(false);
    }
  };

  const handleRunFullAiUnit = async () => {
    setAiBusy(true);
    setAiError(null);
    setAiStatusMsg("AI Kali Unit running authorized enumeration inside Kali VM...");
    try {
      if (aiApiKey.trim() || aiProvider !== aiState?.provider || aiModel !== aiState?.model) {
        await apiClient.updateAiUnitConfig({
          provider: aiProvider,
          model: aiModel,
          endpoint_url: aiEndpoint,
          api_key: aiApiKey.trim() || undefined,
          execution_mode: aiMode,
        });
        setAiApiKey("");
      }
      const report = await apiClient.runAiUnit({
        authorized_link: aiLink.trim(),
        target_ip: aiTargetIp.trim(),
        target_name: aiTargetName.trim() || undefined,
        activate_now: true,
        authorization_confirmed: aiConfirmed,
      });
      setAiReport(report);
      setAiActivated(true);
      setAiStatusMsg(
        `AI Unit finished on ${report.target_name} (${report.target_ip}) using ${report.engine_used}.`
      );
      await loadAiUnit();
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "AI Unit execution failed");
      setAiStatusMsg(null);
    } finally {
      setAiBusy(false);
    }
  };

  const handleAskAi = async () => {
    if (!aiQuestion.trim()) return;
    setAiBusy(true);
    setAiError(null);
    try {
      const selectedSnippet = actionsMap.current[activeTabId]?.getSelection() ?? "";
      const res = await apiClient.analyzeAiUnitTerminal({
        question: aiQuestion.trim(),
        terminal_output: selectedSnippet || aiReport?.nmap_output || "",
      });
      setAiAnalysis(res);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "AI analysis failed");
    } finally {
      setAiBusy(false);
    }
  };

  const activeTab = tabs.find((t) => t.id === activeTabId) ?? tabs[0];

  const createSession = () => {
    const newId = `kali-term-${Date.now()}`;
    const nextNum = tabs.length + 1;
    setTabs((prev) => [...prev, { id: newId, label: `Session ${nextNum}`, status: "connecting" }]);
    setActiveTabId(newId);
  };

  const closeSession = (id: string) => {
    actionsMap.current[id]?.close();
    setTabs((prev) => {
      const remaining = prev.filter((t) => t.id !== id);
      if (remaining.length === 0) {
        const fallback = {
          id: `kali-term-${Date.now()}`,
          label: "Session 1",
          status: "connecting" as const,
        };
        setActiveTabId(fallback.id);
        return [fallback];
      }
      if (activeTabId === id) {
        setActiveTabId(remaining[remaining.length - 1].id);
      }
      return remaining;
    });
  };

  const toggleHistory = async () => {
    if (!showHistory) {
      try {
        const rows = await apiClient.getTerminalHistory(50);
        setHistory(rows);
      } catch {
        setHistory([]);
      }
    }
    setShowHistory((v) => !v);
  };

  return (
    <div className="flex h-[calc(100vh-120px)] flex-col gap-3">
      {/* Toolbar & Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-soc-border bg-soc-card px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {tabs.map((tab) => {
            const active = tab.id === activeTabId;
            return (
              <div
                key={tab.id}
                className={`flex items-center gap-2 rounded border px-2.5 py-1 font-mono text-xs ${
                  active
                    ? "border-soc-green/40 bg-soc-green/10 text-soc-green"
                    : "border-soc-border bg-soc-secondary text-soc-muted"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setActiveTabId(tab.id)}
                  className="flex items-center gap-1.5"
                >
                  <Terminal className="h-3.5 w-3.5" />
                  <span>{tab.label}</span>
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      tab.status === "connected"
                        ? "bg-soc-green"
                        : tab.status === "error"
                        ? "bg-soc-danger"
                        : "bg-soc-warning"
                    }`}
                  />
                </button>
                <button
                  type="button"
                  onClick={() => closeSession(tab.id)}
                  className="text-soc-muted hover:text-soc-danger"
                  title="Close session"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            );
          })}
          <button
            type="button"
            onClick={createSession}
            className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-cyan hover:border-soc-cyan"
          >
            <Plus className="h-3.5 w-3.5" />
            New Tab
          </button>
        </div>

        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-soc-muted uppercase">
            {activeTab?.status ?? "disconnected"}
          </span>
          <button
            type="button"
            onClick={() => actionsMap.current[activeTabId]?.copy()}
            className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-text hover:border-soc-cyan"
          >
            <Copy className="h-3 w-3" />
            Copy
          </button>
          <button
            type="button"
            onClick={() => actionsMap.current[activeTabId]?.paste()}
            className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-text hover:border-soc-cyan"
          >
            <Clipboard className="h-3 w-3" />
            Paste
          </button>
          <button
            type="button"
            onClick={() => void apiClient.openExternalKaliTerminal()}
            className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-text hover:border-soc-cyan"
            title="Launch native Windows Terminal / PowerShell SSH window"
          >
            <ExternalLink className="h-3 w-3" />
            Native Window
          </button>
          <button
            type="button"
            onClick={() => setShowAiPanel((v) => !v)}
            className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 font-mono text-xs font-semibold ${
              showAiPanel || aiActivated
                ? "border-soc-green/60 bg-soc-green/15 text-soc-green"
                : "border-soc-cyan/40 bg-soc-cyan/10 text-soc-cyan"
            }`}
          >
            <Bot className="h-3.5 w-3.5" />
            AI Unit {aiActivated ? "(ON)" : ""}
          </button>
          <button
            type="button"
            onClick={() => void toggleHistory()}
            className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-2.5 py-1 font-mono text-xs text-soc-cyan hover:border-soc-cyan"
          >
            <History className="h-3 w-3" />
            History
          </button>
          <button
            type="button"
            onClick={() => closeSession(activeTabId)}
            className="inline-flex items-center gap-1 rounded border border-soc-danger/40 bg-soc-danger/10 px-2.5 py-1 font-mono text-xs text-soc-danger hover:bg-soc-danger/20"
          >
            <PowerOff className="h-3 w-3" />
            Terminate
          </button>
        </div>
      </div>

      {/* Main Terminal + Optional AI Unit & History Drawers */}
      <div className="flex min-h-0 flex-1 gap-4">
        <div className="min-w-0 flex-1 overflow-hidden rounded-lg border border-soc-border bg-soc-bg">
          {tabs.map((tab) => (
            <TerminalSessionPane
              key={tab.id}
              sessionId={tab.id}
              active={tab.id === activeTabId}
              onStatusChange={(status, errorMessage) =>
                setTabs((prev) =>
                  prev.map((t) => (t.id === tab.id ? { ...t, status, errorMessage } : t))
                )
              }
              registerActions={(id, actions) => {
                actionsMap.current[id] = actions;
              }}
            />
          ))}
        </div>

        {showAiPanel && (
          <div className="flex w-[420px] shrink-0 flex-col gap-3 overflow-y-auto rounded-lg border border-soc-green/40 bg-soc-card p-4">
            <div className="flex items-center justify-between border-b border-soc-border pb-2.5">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-soc-green" />
                <h4 className="font-heading text-sm font-bold text-soc-text">
                  AI Kali Unit (Authorized Lab)
                </h4>
              </div>
              <button
                type="button"
                disabled={aiBusy}
                onClick={() => void handleSaveAiConfig(!aiActivated)}
                className={`rounded border px-2.5 py-1 font-mono text-[11px] font-semibold ${
                  aiActivated
                    ? "border-soc-green/60 bg-soc-green/20 text-soc-green"
                    : "border-soc-warning/50 bg-soc-warning/10 text-soc-warning"
                }`}
              >
                {aiActivated ? "ACTIVE" : "ACTIVATE AI"}
              </button>
            </div>

            {aiError && (
              <div className="rounded border border-soc-danger/40 bg-soc-danger/10 px-3 py-2 font-mono text-[11px] text-soc-danger">
                {aiError}
              </div>
            )}
            {aiStatusMsg && (
              <div className="rounded border border-soc-green/40 bg-soc-green/10 px-3 py-2 font-mono text-[11px] text-soc-green">
                {aiStatusMsg}
              </div>
            )}

            <div className="space-y-2.5 text-xs">
              <div>
                <label className="block font-mono text-[11px] text-soc-muted">
                  Authorized HTB Challenge / Machine Link
                </label>
                <input
                  type="text"
                  value={aiLink}
                  onChange={(e) => setAiLink(e.target.value)}
                  placeholder="https://app.hackthebox.com/machines/Dancing"
                  className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">
                    HTB Target IP
                  </label>
                  <input
                    type="text"
                    value={aiTargetIp}
                    onChange={(e) => setAiTargetIp(e.target.value)}
                    placeholder="10.129.x.x"
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">
                    Target Name
                  </label>
                  <input
                    type="text"
                    value={aiTargetName}
                    onChange={(e) => setAiTargetName(e.target.value)}
                    placeholder="Auto from link"
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">AI Engine</label>
                  <select
                    value={aiProvider}
                    onChange={(e) =>
                      setAiProvider(
                        e.target.value as "built_in" | "gemini" | "openai" | "anthropic" | "ollama"
                      )
                    }
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2 py-1.5 font-mono text-xs text-soc-text"
                  >
                    <option value="built_in">Built-in Kali AI</option>
                    <option value="gemini">Google Gemini</option>
                    <option value="openai">OpenAI</option>
                    <option value="anthropic">Anthropic</option>
                    <option value="ollama">Ollama (Local)</option>
                  </select>
                </div>
                <div>
                  <label className="block font-mono text-[11px] text-soc-muted">Unit Mode</label>
                  <select
                    value={aiMode}
                    onChange={(e) =>
                      setAiMode(e.target.value as "full_authorized" | "guided")
                    }
                    className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2 py-1.5 font-mono text-xs text-soc-text"
                  >
                    <option value="full_authorized">Full Authorized</option>
                    <option value="guided">Guided Terminal</option>
                  </select>
                </div>
              </div>

              {aiProvider !== "built_in" && (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block font-mono text-[11px] text-soc-muted">Model</label>
                    <input
                      type="text"
                      value={aiModel}
                      onChange={(e) => setAiModel(e.target.value)}
                      placeholder={
                        aiProvider === "gemini"
                          ? "gemini-2.5-flash"
                          : aiProvider === "openai"
                          ? "gpt-4o-mini"
                          : "llama3.1"
                      }
                      className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
                    />
                  </div>
                  <div>
                    <label className="block font-mono text-[11px] text-soc-muted">
                      {aiProvider === "ollama"
                        ? "Local Ollama URL"
                        : aiState?.api_key_configured
                        ? "API Key (encrypted ✓)"
                        : "API Key (encrypted)"}
                    </label>
                    {aiProvider === "ollama" ? (
                      <input
                        type="text"
                        value={aiEndpoint}
                        onChange={(e) => setAiEndpoint(e.target.value)}
                        className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
                      />
                    ) : (
                      <input
                        type="password"
                        value={aiApiKey}
                        onChange={(e) => setAiApiKey(e.target.value)}
                        placeholder={aiState?.api_key_configured ? "•••••••• (leave blank to keep)" : "Paste API key"}
                        className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
                      />
                    )}
                  </div>
                </div>
              )}

              <label className="flex cursor-pointer items-center gap-2 font-mono text-[11px] text-soc-text">
                <input
                  type="checkbox"
                  checked={aiConfirmed}
                  onChange={(e) => setAiConfirmed(e.target.checked)}
                  className="accent-soc-green"
                />
                Authorized HTB lab target &amp; explicit permission confirmed
              </label>

              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={aiBusy}
                  onClick={() => void handleSaveAiConfig(true)}
                  className="inline-flex items-center gap-1 rounded border border-soc-cyan/50 bg-soc-cyan/10 px-3 py-2 font-mono text-[11px] font-semibold text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-40"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Save &amp; Activate
                </button>
                <button
                  type="button"
                  disabled={aiBusy || !aiConfirmed || !aiTargetIp.trim()}
                  onClick={() => void handleRunFullAiUnit()}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded border border-soc-green/60 bg-soc-green/20 px-3 py-2 font-mono text-[11px] font-bold text-soc-green hover:bg-soc-green/30 disabled:opacity-40"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {aiBusy ? "AI Working on Kali..." : "Run Full AI Unit on Kali"}
                </button>
              </div>
            </div>

            {/* Ask AI / Analyze Selected Terminal Output */}
            <div className="border-t border-soc-border pt-3">
              <label className="block font-mono text-[11px] text-soc-muted">
                Ask AI Unit (analyzes selected terminal output + target)
              </label>
              <div className="mt-1 flex gap-1.5">
                <input
                  type="text"
                  value={aiQuestion}
                  onChange={(e) => setAiQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void handleAskAi();
                  }}
                  placeholder="e.g. Inspect SMB or why nmap says host down"
                  className="flex-1 rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                />
                <button
                  type="button"
                  disabled={aiBusy || !aiQuestion.trim()}
                  onClick={() => void handleAskAi()}
                  className="inline-flex items-center gap-1 rounded border border-soc-cyan/40 bg-soc-cyan/15 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/25 disabled:opacity-40"
                >
                  <Send className="h-3 w-3" />
                </button>
              </div>
              {aiAnalysis && (
                <div className="mt-2 rounded border border-soc-border bg-soc-secondary p-2.5 font-mono text-[11px] whitespace-pre-wrap text-soc-text">
                  <div className="mb-1 text-[10px] uppercase text-soc-cyan">
                    Engine: {aiAnalysis.engine_used}
                  </div>
                  {aiAnalysis.answer}
                </div>
              )}
            </div>

            {/* Results & 1-Click Kali Terminal Commands */}
            {(aiAnalysis?.recommended_commands ?? aiReport?.recommended_commands) && (
              <div className="space-y-2 border-t border-soc-border pt-3">
                {aiReport && (
                  <div className="rounded border border-soc-border bg-soc-secondary p-2.5 font-mono text-[11px] text-soc-text">
                    <div className="font-semibold text-soc-green">
                      {aiReport.target_name} ({aiReport.target_ip}) • {aiReport.engine_used}
                    </div>
                    <div className="mt-1 whitespace-pre-wrap text-soc-muted">{aiReport.summary}</div>
                  </div>
                )}
                <div className="font-mono text-[11px] font-semibold text-soc-cyan">
                  Click to Run Directly in Kali Terminal:
                </div>
                {(aiAnalysis?.recommended_commands ?? aiReport?.recommended_commands ?? []).map(
                  (cmd) => (
                    <div
                      key={cmd.command}
                      className="rounded border border-soc-border bg-soc-bg p-2 font-mono text-[11px]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-soc-text">{cmd.label}</span>
                        <button
                          type="button"
                          onClick={() => actionsMap.current[activeTabId]?.sendCommand(cmd.command)}
                          className="inline-flex shrink-0 items-center gap-1 rounded border border-soc-green/50 bg-soc-green/15 px-2 py-0.5 text-[10px] font-semibold text-soc-green hover:bg-soc-green/25"
                        >
                          <Play className="h-2.5 w-2.5" />
                          Run
                        </button>
                      </div>
                      <div className="mt-1 break-all text-soc-cyan">$ {cmd.command}</div>
                    </div>
                  )
                )}
              </div>
            )}
          </div>
        )}

        {showHistory && (
          <div className="w-80 shrink-0 overflow-y-auto rounded-lg border border-soc-border bg-soc-card p-4">
            <h4 className="border-b border-soc-border pb-2 font-heading text-sm font-semibold text-soc-text">
              Kali Command History
            </h4>
            <ul className="mt-3 space-y-2 font-mono text-xs">
              {history.length === 0 ? (
                <li className="text-soc-muted">No commands logged yet.</li>
              ) : (
                history.map((item) => (
                  <li
                    key={item.id}
                    className="rounded border border-soc-border bg-soc-secondary p-2 text-soc-text"
                  >
                    <div className="break-all text-soc-cyan">{item.command}</div>
                    <div className="mt-1 text-[10px] text-soc-muted">
                      {new Date(item.created_at).toLocaleString()}
                    </div>
                  </li>
                ))
              )}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
