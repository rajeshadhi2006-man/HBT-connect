import { useCallback, useEffect, useState } from "react";
import { BookOpen, Plus, Search, Trash2 } from "lucide-react";
import { apiClient } from "../services/api";
import type { CtfNoteItem, HtbTargetItem } from "../types/status";

const SECTIONS = [
  "Services",
  "Enumeration",
  "Findings",
  "Privilege Escalation",
  "Lessons Learned",
];

export function CtfWorkspacePage() {
  const [targets, setTargets] = useState<HtbTargetItem[]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<number | "">("");
  const [notes, setNotes] = useState<CtfNoteItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [tagFilter, setTagFilter] = useState("");

  const [section, setSection] = useState("Enumeration");
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadTargets = useCallback(async () => {
    const list = await apiClient.searchCtfChallenges(
      searchQuery.trim() || undefined,
      tagFilter.trim() || undefined
    );
    setTargets(list);
    if (list.length > 0 && selectedTargetId === "") {
      setSelectedTargetId(list[0].id);
    }
  }, [searchQuery, tagFilter, selectedTargetId]);

  const loadNotes = useCallback(async (targetId: number | "") => {
    if (targetId === "") {
      setNotes([]);
      return;
    }
    const items = await apiClient.getCtfNotes(Number(targetId));
    setNotes(items);
  }, []);

  useEffect(() => {
    void loadTargets();
  }, [loadTargets]);

  useEffect(() => {
    void loadNotes(selectedTargetId);
  }, [selectedTargetId, loadNotes]);

  const handleAddNote = async () => {
    if (selectedTargetId === "" || !noteTitle.trim()) return;
    await apiClient.createCtfNote({
      target_id: Number(selectedTargetId),
      section,
      title: noteTitle.trim(),
      content_markdown: noteContent,
    });
    setNoteTitle("");
    setNoteContent("");
    setFeedback("Saved Markdown note.");
    await loadNotes(selectedTargetId);
  };

  const selectedTarget = targets.find((t) => t.id === selectedTargetId) ?? null;

  return (
    <div className="space-y-6">
      {/* Search & Tag Filter */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-soc-cyan" />
            <div>
              <h3 className="font-heading text-base font-semibold text-soc-text">
                CTF Learning Workspace
              </h3>
              <p className="text-xs text-soc-muted">
                Organize service enumeration, vulnerability findings, privilege escalation notes, and search tagged challenges
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-soc-muted" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search challenges..."
                className="rounded border border-soc-border bg-soc-bg py-1.5 pl-8 pr-3 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>
            <input
              type="text"
              value={tagFilter}
              onChange={(e) => setTagFilter(e.target.value)}
              placeholder="Filter tag (e.g. smb)"
              className="w-40 rounded border border-soc-border bg-soc-bg px-3 py-1.5 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Challenge Selector */}
        <div className="rounded-lg border border-soc-border bg-soc-card p-4">
          <h4 className="border-b border-soc-border pb-2 font-heading text-sm font-semibold text-soc-text">
            Challenges ({targets.length})
          </h4>
          <div className="mt-3 space-y-2">
            {targets.length === 0 ? (
              <p className="py-6 text-center font-mono text-xs text-soc-muted">
                No matching targets. Add a target in HTB Target Manager.
              </p>
            ) : (
              targets.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedTargetId(t.id)}
                  className={`w-full rounded border p-3 text-left transition ${
                    selectedTargetId === t.id
                      ? "border-soc-green/50 bg-soc-green/10"
                      : "border-soc-border bg-soc-secondary hover:border-gray-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-heading text-sm font-semibold text-soc-text">
                      {t.name}
                    </span>
                    <span className="font-mono text-[11px] text-soc-cyan">{t.difficulty}</span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-soc-muted">
                    {t.target_ip ?? "IP configurable"} • {t.tags || t.category}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Notes Editor & Saved Notes */}
        <div className="space-y-4 lg:col-span-2">
          <div className="rounded-lg border border-soc-border bg-soc-card p-5">
            <h4 className="border-b border-soc-border pb-2 font-heading text-sm font-semibold text-soc-text">
              {selectedTarget ? `New Note for ${selectedTarget.name}` : "Select a Challenge"}
            </h4>

            {feedback && (
              <div className="mt-3 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green">
                {feedback}
              </div>
            )}

            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <select
                value={section}
                onChange={(e) => setSection(e.target.value)}
                className="rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              >
                {SECTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
                placeholder="Note title (e.g. SMB Anonymous Share)"
                className="sm:col-span-2 rounded border border-soc-border bg-soc-bg px-3 py-1.5 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
              />
            </div>

            <textarea
              rows={5}
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Write Markdown observations, commands, or findings..."
              className="mt-3 w-full rounded border border-soc-border bg-soc-bg p-3 font-mono text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
            />

            <div className="mt-3 flex justify-end">
              <button
                type="button"
                disabled={selectedTargetId === "" || !noteTitle.trim()}
                onClick={() => void handleAddNote()}
                className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Save Note
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {notes.map((n) => (
              <div key={n.id} className="rounded-lg border border-soc-border bg-soc-card p-4">
                <div className="flex items-center justify-between border-b border-soc-border pb-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-soc-secondary px-2 py-0.5 font-mono text-[11px] text-soc-cyan">
                      {n.section}
                    </span>
                    <h5 className="font-heading text-sm font-semibold text-soc-text">{n.title}</h5>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiClient.deleteCtfNote(n.id);
                      await loadNotes(selectedTargetId);
                    }}
                    className="text-soc-muted hover:text-soc-danger"
                    title="Delete note"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-soc-text">
                  {n.content_markdown}
                </pre>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
