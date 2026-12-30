import { useCallback, useEffect, useState } from "react";
import { Award, CalendarCheck, Clock, Flame, Save } from "lucide-react";
import { apiClient } from "../services/api";
import type { ProgressSummary } from "../types/status";

interface DailyProgressPageProps {
  onRefreshDashboard: () => Promise<void>;
}

export function DailyProgressPage({ onRefreshDashboard }: DailyProgressPageProps) {
  const [summary, setSummary] = useState<ProgressSummary | null>(null);
  const [logDate, setLogDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [challenges, setChallenges] = useState("1");
  const [hours, setHours] = useState("1.5");
  const [easyCount, setEasyCount] = useState("1");
  const [mediumCount, setMediumCount] = useState("0");
  const [hardCount, setHardCount] = useState("0");
  const [notes, setNotes] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    const data = await apiClient.getProgressSummary(14);
    setSummary(data);
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  const handleSave = async () => {
    await apiClient.upsertDailyProgress({
      log_date: logDate,
      challenges_completed: Number(challenges) || 0,
      learning_hours: Number(hours) || 0,
      easy_count: Number(easyCount) || 0,
      medium_count: Number(mediumCount) || 0,
      hard_count: Number(hardCount) || 0,
      notes: notes.trim() || undefined,
    });
    setFeedback(`Saved daily progress for ${logDate}.`);
    await loadSummary();
    await onRefreshDashboard();
  };

  const maxActivity = Math.max(
    1,
    ...(summary?.history.map((d) => Math.max(d.challenges_completed, d.learning_hours)) ?? [1])
  );

  return (
    <div className="space-y-6">
      {summary && (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-soc-border bg-soc-card p-4">
            <div className="flex items-center justify-between text-xs text-soc-muted">
              <span>CHALLENGE STREAK</span>
              <Flame className="h-4 w-4 text-soc-warning" />
            </div>
            <div className="mt-2 font-mono text-2xl font-bold text-soc-green">
              {summary.streak_days} day(s)
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-card p-4">
            <div className="flex items-center justify-between text-xs text-soc-muted">
              <span>TOTAL CHALLENGES</span>
              <Award className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-2 font-mono text-2xl font-bold text-soc-text">
              {summary.total_challenges}
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-card p-4">
            <div className="flex items-center justify-between text-xs text-soc-muted">
              <span>LEARNING HOURS</span>
              <Clock className="h-4 w-4 text-soc-cyan" />
            </div>
            <div className="mt-2 font-mono text-2xl font-bold text-soc-cyan">
              {summary.total_learning_hours}h
            </div>
          </div>

          <div className="rounded-lg border border-soc-border bg-soc-card p-4">
            <div className="flex items-center justify-between text-xs text-soc-muted">
              <span>EASY / MED / HARD</span>
              <CalendarCheck className="h-4 w-4 text-soc-green" />
            </div>
            <div className="mt-2 font-mono text-xl font-bold text-soc-text">
              {summary.difficulty_stats.easy} / {summary.difficulty_stats.medium} /{" "}
              {summary.difficulty_stats.hard}
            </div>
          </div>
        </section>
      )}

      {/* 14-Day Activity Chart */}
      {summary && (
        <section className="rounded-lg border border-soc-border bg-soc-card p-5">
          <h3 className="border-b border-soc-border pb-3 font-heading text-base font-semibold text-soc-text">
            Weekly & 14-Day HTB Learning Activity
          </h3>
          <div className="mt-5 flex h-44 items-end gap-2">
            {summary.history.map((day) => {
              const score = Math.max(day.challenges_completed, day.learning_hours);
              const heightPct = score > 0 ? Math.max(12, Math.round((score / maxActivity) * 100)) : 4;
              return (
                <div key={day.log_date} className="flex flex-1 flex-col items-center gap-1.5">
                  <span className="font-mono text-[10px] text-soc-cyan">
                    {day.challenges_completed > 0 ? `${day.challenges_completed}c` : ""}
                  </span>
                  <div className="flex h-28 w-full items-end rounded bg-soc-secondary p-1">
                    <div
                      style={{ height: `${heightPct}%` }}
                      className={`w-full rounded-sm transition-all ${
                        score > 0 ? "bg-soc-green/80" : "bg-soc-border"
                      }`}
                      title={`${day.log_date}: ${day.challenges_completed} challenge(s), ${day.learning_hours}h`}
                    />
                  </div>
                  <span className="font-mono text-[10px] text-soc-muted">
                    {day.log_date.slice(5)}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Log Daily Progress */}
      <section className="rounded-lg border border-soc-border bg-soc-card p-5">
        <h3 className="border-b border-soc-border pb-3 font-heading text-base font-semibold text-soc-text">
          Log Daily Learning & Lessons Learned
        </h3>

        {feedback && (
          <div className="mt-3 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-2 font-mono text-xs text-soc-green">
            {feedback}
          </div>
        )}

        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Date</label>
            <input
              type="date"
              value={logDate}
              onChange={(e) => setLogDate(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Completed</label>
            <input
              type="number"
              min={0}
              value={challenges}
              onChange={(e) => setChallenges(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Hours</label>
            <input
              type="number"
              step="0.5"
              min={0}
              value={hours}
              onChange={(e) => setHours(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Easy</label>
            <input
              type="number"
              min={0}
              value={easyCount}
              onChange={(e) => setEasyCount(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Medium</label>
            <input
              type="number"
              min={0}
              value={mediumCount}
              onChange={(e) => setMediumCount(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] text-soc-muted">Hard</label>
            <input
              type="number"
              min={0}
              value={hardCount}
              onChange={(e) => setHardCount(e.target.value)}
              className="mt-1 w-full rounded border border-soc-border bg-soc-bg px-2.5 py-1.5 font-mono text-xs text-soc-text"
            />
          </div>
        </div>

        <textarea
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Notes and lessons learned today..."
          className="mt-3 w-full rounded border border-soc-border bg-soc-bg p-3 text-xs text-soc-text focus:border-soc-cyan focus:outline-none"
        />

        <div className="mt-3 flex justify-end">
          <button
            type="button"
            onClick={() => void handleSave()}
            className="inline-flex items-center gap-1.5 rounded border border-soc-green/40 bg-soc-green/10 px-3 py-1.5 font-mono text-xs text-soc-green hover:bg-soc-green/20"
          >
            <Save className="h-3.5 w-3.5" />
            Save Daily Progress
          </button>
        </div>
      </section>
    </div>
  );
}
