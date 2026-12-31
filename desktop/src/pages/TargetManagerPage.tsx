import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Crosshair, Play, Plus, Sparkles, Square, Trash2 } from "lucide-react";
import { apiClient } from "../services/api";
import type { ChallengeSessionItem, HtbTargetItem } from "../types/status";

interface TargetManagerPageProps {
  onRefreshDashboard: () => Promise<void>;
}

export function TargetManagerPage({ onRefreshDashboard }: TargetManagerPageProps) {
  const [targets, setTargets] = useState<HtbTargetItem[]>([]);
  const [sessions, setSessions] = useState<ChallengeSessionItem[]>([]);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Starting Point");
  const [difficulty, setDifficulty] = useState("Tier 0");
  const [osName, setOsName] = useState("Linux");
  const [targetIp, setTargetIp] = useState("");
  const [protocol, setProtocol] = useState("SMB");
  const [tags, setTags] = useState("");
  const [editingIp, setEditingIp] = useState<Record<number, string>>({});
  const [editingServices, setEditingServices] = useState<Record<number, string>>({});
  const [feedback, setFeedback] = useState<{ tone: "ok" | "err"; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [tList, sList] = await Promise.all([
        apiClient.getTargets(),
        apiClient.getTargetSessions(),
      ]);
      setTargets(tList);
      setSessions(sList);
      const ips: Record<number, string> = {};
      const svcs: Record<number, string> = {};
      for (const t of tList) {
        ips[t.id] = t.target_ip ?? "";
        svcs[t.id] = t.discovered_services ?? "";
      }
      setEditingIp(ips);
      setEditingServices(svcs);
    } catch (err) {
      setFeedback({
        tone: "err",
        text: err instanceof Error ? err.message : "Failed to load targets",
      });
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreate = async () => {
    if (!name.trim()) return;
    setFeedback(null);
    try {
      await apiClient.createTarget({
        name: name.trim(),
        category,
        difficulty,
        operating_system: osName,
        target_ip: targetIp.trim() || undefined,
        primary_protocol: protocol.trim() || undefined,
        tags: tags.trim() || undefined,
      });
      setName("");
      setTargetIp("");
      setTags("");
      setFeedback({ tone: "ok", text: "Added HTB target." });
      await loadAll();
      await onRefreshDashboard();
    } catch (err) {
      setFeedback({ tone: "err", text: err instanceof Error ? err.message : "Failed to add target" });
    }
  };

  const activeSession = sessions.find((s) => s.status === "active") ?? null;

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

      {/* Add Target Form */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-soc-border pb-3">
          <div>
            <h3 className="font-heading text-base font-semibold text-soc-text">
              Add Hack The Box Target
            </h3>
            <p className="text-xs text-soc-muted">
              Target IPs are always user-configurable since HTB machine IPs change per spawn
            </p>
          </div>
          <button
            type="button"
            onClick={async () => {
              await apiClient.seedDancingTarget();
              await loadAll();
              setFeedback({ tone: "ok", text: "Loaded 'Dancing' (Tier 0 SMB) starter target." });
            }}
            className="inline-flex items-center gap-1.5 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Add Dancing (Tier 0) Example
          </button>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Target Name (e.g. Dancing)"
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <input
            type="text"
            value={targetIp}
            onChange={(e) => setTargetIp(e.target.value)}
            placeholder="Target IP (optional, e.g. 10.129.x.x)"
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          >
            <option>Starting Point</option>
            <option>Machines</option>
            <option>Challenges</option>
            <option>Sherlocks</option>
            <option>Endgames</option>
          </select>
          <select
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value)}
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          >
            <option>Tier 0</option>
            <option>Tier 1</option>
            <option>Tier 2</option>
            <option>Easy</option>
            <option>Medium</option>
            <option>Hard</option>
            <option>Insane</option>
          </select>
          <input
            type="text"
            value={osName}
            onChange={(e) => setOsName(e.target.value)}
            placeholder="OS (Linux / Windows)"
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <input
            type="text"
            value={protocol}
            onChange={(e) => setProtocol(e.target.value)}
            placeholder="Primary Protocol (SMB / HTTP)"
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <input
            type="text"
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="Tags (comma-separated)"
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <button
            type="button"
            onClick={() => void handleCreate()}
            className="inline-flex items-center justify-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Target
          </button>
        </div>
      </section>

      {/* Targets Inventory */}
      <section className="space-y-3">
        {targets.length === 0 ? (
          <div className="rounded-lg border border-soc-border bg-soc-card p-8 text-center font-mono text-xs text-soc-muted">
            No HTB targets registered yet. Add a target above or click &ldquo;Add Dancing (Tier 0) Example&rdquo;.
          </div>
        ) : (
          targets.map((target) => {
            const isTracking = activeSession?.target_id === target.id;
            return (
              <div
                key={target.id}
                className={`rounded-lg border p-5 ${
                  isTracking
                    ? "border-soc-green/50 bg-soc-green/5"
                    : "border-soc-border bg-soc-card"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Crosshair className="h-4 w-4 text-soc-cyan" />
                      <h4 className="font-heading text-base font-semibold text-soc-text">
                        {target.name}
                      </h4>
                      <span className="rounded bg-soc-secondary px-2 py-0.5 font-mono text-[11px] text-soc-cyan">
                        {target.category} • {target.difficulty}
                      </span>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[11px] uppercase ${
                          target.status === "completed"
                            ? "bg-soc-green/15 text-soc-green"
                            : target.status === "in_progress"
                            ? "bg-soc-warning/15 text-soc-warning"
                            : "bg-soc-secondary text-soc-muted"
                        }`}
                      >
                        {target.status}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-xs text-soc-muted">
                      OS: {target.operating_system ?? "Unknown"} • Protocol:{" "}
                      {target.primary_protocol ?? "n/a"}
                      {target.completed_at
                        ? ` • Completed: ${new Date(target.completed_at).toLocaleDateString()}`
                        : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {!isTracking ? (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.startTargetSession(target.id);
                          await loadAll();
                          await onRefreshDashboard();
                          setFeedback({ tone: "ok", text: `Tracking active session for ${target.name}.` });
                        }}
                        className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1 font-mono text-xs text-soc-green hover:bg-soc-green/20"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Start Session
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={async () => {
                          if (!activeSession) return;
                          await apiClient.stopTargetSession(activeSession.id);
                          await loadAll();
                          await onRefreshDashboard();
                          setFeedback({ tone: "ok", text: `Stopped session for ${target.name}.` });
                        }}
                        className="inline-flex items-center gap-1 rounded border border-soc-warning/40 bg-soc-warning/10 px-3 py-1 font-mono text-xs text-soc-warning hover:bg-soc-warning/20"
                      >
                        <Square className="h-3.5 w-3.5" />
                        Stop Session
                      </button>
                    )}

                    {target.target_ip && (
                      <button
                        type="button"
                        onClick={async () => {
                          setFeedback({ tone: "ok", text: `Running AI auto-enumeration for ${target.name} (${target.target_ip})...` });
                          try {
                            const res = await apiClient.autoEnumerateTarget(target.id);
                            await loadAll();
                            await onRefreshDashboard();
                            setFeedback({
                              tone: "ok",
                              text: `AI Enum complete for ${res.target_name}: ${res.discovered_services}`,
                            });
                          } catch (err) {
                            setFeedback({
                              tone: "err",
                              text: err instanceof Error ? err.message : "Auto-enumeration failed",
                            });
                          }
                        }}
                        className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1 font-mono text-xs text-soc-green hover:bg-soc-green/20"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        Run AI Enum
                      </button>
                    )}

                    {target.status !== "completed" && (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.updateTarget(target.id, { status: "completed" });
                          await loadAll();
                          await onRefreshDashboard();
                          setFeedback({ tone: "ok", text: `Marked ${target.name} as completed.` });
                        }}
                        className="inline-flex items-center gap-1 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Complete
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={async () => {
                        await apiClient.deleteTarget(target.id);
                        await loadAll();
                        await onRefreshDashboard();
                      }}
                      className="rounded border border-soc-border bg-soc-secondary p-1.5 text-soc-muted hover:border-soc-danger hover:text-soc-danger"
                      title="Delete target"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-3">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={editingIp[target.id] ?? ""}
                      onChange={(e) =>
                        setEditingIp((prev) => ({ ...prev, [target.id]: e.target.value }))
                      }
                      placeholder="Set spawned Target IP..."
                      className="flex-1 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await apiClient.updateTarget(target.id, {
                            target_ip: editingIp[target.id],
                            discovered_services: editingServices[target.id],
                          });
                          await loadAll();
                          await onRefreshDashboard();
                          setFeedback({ tone: "ok", text: `Updated target '${target.name}'.` });
                        } catch (err) {
                          setFeedback({
                            tone: "err",
                            text: err instanceof Error ? err.message : "Update failed",
                          });
                        }
                      }}
                      className="rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-cyan hover:border-soc-cyan"
                    >
                      Save
                    </button>
                  </div>

                  <input
                    type="text"
                    value={editingServices[target.id] ?? ""}
                    onChange={(e) =>
                      setEditingServices((prev) => ({ ...prev, [target.id]: e.target.value }))
                    }
                    placeholder="Discovered services (e.g. 445/tcp microsoft-ds)"
                    className="lg:col-span-2 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
                  />
                </div>
              </div>
            );
          })
        )}
      </section>
    </div>
  );
}
