"""Daily HTB learning tracker, streak calculation, and difficulty analytics."""

from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ctf_models import DailyProgress, HtbTarget
from app.services.audit_service import record_audit_log


def _calculate_streak(rows: list[DailyProgress]) -> int:
    """Compute consecutive active learning days ending today or yesterday."""
    active_dates = {
        row.log_date
        for row in rows
        if row.challenges_completed > 0 or row.learning_hours > 0
    }
    if not active_dates:
        return 0

    today = date.today()
    cursor = today if today in active_dates else today - timedelta(days=1)
    if cursor not in active_dates:
        return 0

    streak = 0
    while cursor in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def get_progress_summary(db: Session, days: int = 14) -> dict:
    """Return streak, totals, Easy/Medium/Hard breakdown, and daily history."""
    all_rows = list(
        db.scalars(select(DailyProgress).order_by(DailyProgress.log_date.desc())).all()
    )
    completed_targets = list(
        db.scalars(select(HtbTarget).where(HtbTarget.status == "completed")).all()
    )

    total_challenges = max(
        sum(r.challenges_completed for r in all_rows),
        len(completed_targets),
    )
    total_hours = round(sum(r.learning_hours for r in all_rows), 2)
    easy_total = sum(r.easy_count for r in all_rows)
    medium_total = sum(r.medium_count for r in all_rows)
    hard_total = sum(r.hard_count for r in all_rows)

    today = date.today()
    by_date = {r.log_date: r for r in all_rows}
    window_days = max(7, min(days, 30))
    weekly_series = []
    for offset in range(window_days - 1, -1, -1):
        d = today - timedelta(days=offset)
        row = by_date.get(d)
        weekly_series.append(
            {
                "log_date": d.isoformat(),
                "challenges_completed": row.challenges_completed if row else 0,
                "learning_hours": row.learning_hours if row else 0.0,
                "easy_count": row.easy_count if row else 0,
                "medium_count": row.medium_count if row else 0,
                "hard_count": row.hard_count if row else 0,
                "notes": row.notes if row else None,
            }
        )

    today_row = by_date.get(today)
    return {
        "streak_days": _calculate_streak(all_rows),
        "today_challenges": today_row.challenges_completed if today_row else 0,
        "today_hours": today_row.learning_hours if today_row else 0.0,
        "total_challenges": total_challenges,
        "total_learning_hours": total_hours,
        "difficulty_stats": {
            "easy": easy_total,
            "medium": medium_total,
            "hard": hard_total,
        },
        "history": weekly_series,
    }


def upsert_daily_progress(
    db: Session,
    *,
    log_date: date,
    challenges_completed: int,
    learning_hours: float,
    easy_count: int = 0,
    medium_count: int = 0,
    hard_count: int = 0,
    notes: str | None = None,
) -> DailyProgress:
    """Create or update a daily learning progress entry in SQLite."""
    row = db.scalar(select(DailyProgress).where(DailyProgress.log_date == log_date))
    if row is None:
        row = DailyProgress(
            log_date=log_date,
            challenges_completed=challenges_completed,
            learning_hours=round(learning_hours, 2),
            easy_count=easy_count,
            medium_count=medium_count,
            hard_count=hard_count,
            notes=notes.strip() if notes else None,
        )
        db.add(row)
    else:
        row.challenges_completed = challenges_completed
        row.learning_hours = round(learning_hours, 2)
        row.easy_count = easy_count
        row.medium_count = medium_count
        row.hard_count = hard_count
        if notes is not None:
            row.notes = notes.strip() or None

    db.commit()
    db.refresh(row)

    record_audit_log(
        db,
        actor="operator",
        action="daily_progress_updated",
        resource_type="daily_progress",
        resource_id=row.log_date.isoformat(),
        details=f"Logged {row.challenges_completed} challenge(s), {row.learning_hours}h on {row.log_date.isoformat()}",
    )
    return row
