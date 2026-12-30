import { useCallback, useEffect, useState } from "react";
import { Download, Eye, EyeOff, FileText, Flag, Lock, Plus, Save, Trash2 } from "lucide-react";
import { apiClient } from "../services/api";
import type { FlagMaskedItem, HtbTargetItem, WriteupItem } from "../types/status";

export function FlagsWriteupsPage() {
  const [targets, setTargets] = useState<HtbTargetItem[]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<number | "">("");
  const [flags, setFlags] = useState<FlagMaskedItem[]>([]);
  const [revealedFlags, setRevealedFlags] = useState<Record<number, string>>({});
  const [flagType, setFlagType] = useState<"user" | "root" | "challenge">("user");
  const [flagValue, setFlagValue] = useState("");

  const [writeups, setWriteups] = useState<WriteupItem[]>([]);
  const [editingWriteupId, setEditingWriteupId] = useState<number | undefined>(undefined);
  const [writeupTitle, setWriteupTitle] = useState("");
  const [writeupMarkdown, setWriteupMarkdown] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadAll = useCallback(async (targetId: number | "") => {
    const tList = await apiClient.getTargets();
    setTargets(tList);
    const activeId = targetId === "" && tList.length > 0 ? tList[0].id : targetId;
    if (targetId === "" && activeId !== "") {
      setSelectedTargetId(activeId);
    }
    if (activeId !== "") {
      const [fList, wList] = await Promise.all([
        apiClient.getFlags(Number(activeId)),
        apiClient.getWriteups(Number(activeId)),
      ]);
      setFlags(fList);
      setWriteups(wList);
    }
  }, []);

  useEffect(() => {
    void loadAll(selectedTargetId);
  }, [selectedTargetId, loadAll]);

  const handleStoreFlag = async () => {
    if (selectedTargetId === "" || !flagValue.trim()) return;
    await apiClient.storeFlag({
      target_id: Number(selectedTargetId),
      flag_type: flagType,
      flag_value: flagValue.trim(),
      is_verified: true,
    });
    setFlagValue("");
    setFeedback("Flag encrypted with Fernet and stored safely (masked by default).");
    await loadAll(selectedTargetId);
  };

  const handleToggleReveal = async (flagId: number) => {
    if (revealedFlags[flagId]) {
      setRevealedFlags((prev) => {
        const copy = { ...prev };
        delete copy[flagId];
        return copy;
      });
      return;
    }
    const res = await apiClient.revealFlag(flagId);
    setRevealedFlags((prev) => ({ ...prev, [flagId]: res.value }));
  };

  const handleGenerateTemplate = async () => {
    if (selectedTargetId === "") return;
    const tpl = await apiClient.getWriteupTemplate(Number(selectedTargetId));
    setEditingWriteupId(undefined);
    setWriteupTitle(tpl.title);
    setWriteupMarkdown(tpl.content_markdown);
    setFeedback("Generated structured CTF write-up template.");
  };

  const handleSaveWriteup = async () => {
    if (selectedTargetId === "" || !writeupTitle.trim()) return;
    const saved = await apiClient.saveWriteup({
      target_id: Number(selectedTargetId),
      title: writeupTitle.trim(),
      content_markdown: writeupMarkdown,
      writeup_id: editingWriteupId,
    });
    setEditingWriteupId(saved.id);
    setFeedback(`Saved write-up '${saved.title}'.`);
    await loadAll(selectedTargetId);
  };

  const handleExportMarkdown = async () => {
    if (!writeupMarkdown.trim()) return;
    if (editingWriteupId) {
      await apiClient.exportWriteup(editingWriteupId);
    }
    const blob = new Blob([writeupMarkdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    const safeFile = (writeupTitle || "htb-writeup").toLowerCase().replace(/[^a-z0-9_-]+/g, "-");
    link.download = `${safeFile}.md`;
    link.click();
    URL.revokeObjectURL(url);
    setFeedback("Exported write-up as Markdown (.md).");
    await loadAll(selectedTargetId);
  };

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-soc-border bg-soc-card p-5">
        <div>
          <h3 className="font-heading text-base font-semibold text-soc-text">
            Encrypted Flags Vault & Write-up Editor
          </h3>
          <p className="text-xs text-soc-muted">
            Flags are encrypted at rest and masked by default; reveals are explicitly requested and audited
          </p>
        </div>

        <select
          value={selectedTargetId}
          onChange={(e) => {
            setSelectedTargetId(e.target.value ? Number(e.target.value) : "");
            setRevealedFlags({});
          }}
          className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
        >
          <option value="">Select HTB target...</option>
          {targets.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.category})
            </option>
          ))}
        </select>
      </section>

      {feedback && (
        <div className="rounded border border-soc-green/40 bg-soc-green/10 px-4 py-2 font-mono text-xs text-soc-green">
          {feedback}
        </div>
      )}

      {/* Encrypted Flag Vault */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex items-center gap-2 border-b border-soc-border pb-3">
          <Flag className="h-4 w-4 text-soc-green" />
          <h4 className="font-heading text-sm font-semibold text-soc-text">
            Captured Flags (Encrypted & Masked by Default)
          </h4>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <select
            value={flagType}
            onChange={(e) => setFlagType(e.target.value as "user" | "root" | "challenge")}
            className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text"
          >
            <option value="user">user</option>
            <option value="root">root</option>
            <option value="challenge">challenge</option>
          </select>
          <input
            type="password"
            value={flagValue}
            onChange={(e) => setFlagValue(e.target.value)}
            placeholder="Paste captured flag..."
            className="flex-1 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
          />
          <button
            type="button"
            disabled={selectedTargetId === "" || flagValue.trim().length < 4}
            onClick={() => void handleStoreFlag()}
            className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
          >
            <Lock className="h-3.5 w-3.5" />
            Encrypt & Store
          </button>
        </div>

        <div className="mt-4 space-y-2">
          {flags.length === 0 ? (
            <p className="py-4 text-center font-mono text-xs text-soc-muted">
              No flags stored for this target.
            </p>
          ) : (
            flags.map((f) => {
              const revealed = revealedFlags[f.id];
              return (
                <div
                  key={f.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded border border-soc-border bg-soc-secondary p-3 font-mono text-xs"
                >
                  <div className="flex items-center gap-3">
                    <span className="rounded bg-soc-card px-2 py-0.5 uppercase text-soc-cyan">
                      {f.flag_type}
                    </span>
                    <span className="text-soc-text">{revealed ?? f.masked_preview}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleToggleReveal(f.id)}
                      className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-card px-2.5 py-1 text-soc-cyan hover:border-soc-cyan"
                    >
                      {revealed ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                      {revealed ? "Hide" : "Reveal"}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await apiClient.deleteFlag(f.id);
                        await loadAll(selectedTargetId);
                      }}
                      className="text-soc-muted hover:text-soc-danger"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* Markdown Write-up Editor */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-soc-border pb-3">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-soc-cyan" />
            <h4 className="font-heading text-sm font-semibold text-soc-text">
              Markdown Write-up Editor
            </h4>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={selectedTargetId === ""}
              onClick={() => void handleGenerateTemplate()}
              className="inline-flex items-center gap-1 rounded border border-soc-cyan/40 bg-soc-cyan/10 px-3 py-1.5 font-mono text-xs text-soc-cyan hover:bg-soc-cyan/20 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Generate Template
            </button>
            <button
              type="button"
              disabled={selectedTargetId === "" || !writeupTitle.trim()}
              onClick={() => void handleSaveWriteup()}
              className="inline-flex items-center gap-1 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              Save Write-up
            </button>
            <button
              type="button"
              disabled={!writeupMarkdown.trim()}
              onClick={() => void handleExportMarkdown()}
              className="inline-flex items-center gap-1 rounded border border-soc-border bg-soc-secondary px-3 py-1.5 font-mono text-xs text-soc-text hover:border-soc-cyan disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export .md
            </button>
          </div>
        </div>

        {writeups.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {writeups.map((w) => (
              <button
                key={w.id}
                type="button"
                onClick={() => {
                  setEditingWriteupId(w.id);
                  setWriteupTitle(w.title);
                  setWriteupMarkdown(w.content_markdown);
                }}
                className={`rounded border px-2.5 py-1 font-mono text-xs ${
                  editingWriteupId === w.id
                    ? "border-soc-cyan bg-soc-cyan/10 text-soc-cyan"
                    : "border-soc-border bg-soc-secondary text-soc-muted"
                }`}
              >
                {w.title} {w.is_exported ? "✓" : ""}
              </button>
            ))}
          </div>
        )}

        <input
          type="text"
          value={writeupTitle}
          onChange={(e) => setWriteupTitle(e.target.value)}
          placeholder="Write-up title..."
          className="mt-3 w-full rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
        />

        <textarea
          rows={14}
          value={writeupMarkdown}
          onChange={(e) => setWriteupMarkdown(e.target.value)}
          placeholder="Click 'Generate Template' or write your Markdown write-up here..."
          className="mt-3 w-full rounded border border-soc-border bg-soc-bg p-3 font-mono text-xs leading-relaxed text-soc-text focus:border-soc-cyan focus:outline-none"
        />
      </section>
    </div>
  );
}
