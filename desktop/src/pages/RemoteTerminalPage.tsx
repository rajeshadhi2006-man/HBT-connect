import { useEffect, useRef, useState } from "react";
import { FitAddon } from "@xterm/addon-fit";
import { Terminal as XTerm } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import { Clipboard, Copy, History, Plus, PowerOff, Terminal, X } from "lucide-react";
import { apiClient, getApiToken, getBackendBaseUrl } from "../services/api";
import type { CommandHistoryItem } from "../types/status";

interface TerminalTab {
  id: string;
  label: string;
  status: "connecting" | "connected" | "disconnected" | "error";
  errorMessage?: string;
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
  registerActions: (
    sessionId: string,
    actions: { copy: () => void; paste: () => void; close: () => void }
  ) => void;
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

export function RemoteTerminalPage() {
  const [tabs, setTabs] = useState<TerminalTab[]>(() => [
    { id: `kali-term-${Date.now()}`, label: "Session 1", status: "connecting" },
  ]);
  const [activeTabId, setActiveTabId] = useState<string>(() => tabs[0].id);
  const [showHistory, setShowHistory] = useState(false);
  const [history, setHistory] = useState<CommandHistoryItem[]>([]);
  const actionsMap = useRef<
    Record<string, { copy: () => void; paste: () => void; close: () => void }>
  >({});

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

      {/* Main Terminal + Optional History Drawer */}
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
