"""
ملف المساعدات المشترك - دوال مستخدمة في عدة روابط
"""

import sqlite3
from datetime import datetime, date, timedelta
import os

DB_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'shifts1.db')
TIME_FORMAT = "%Y-%m-%d %H:%M"
DATE_FORMAT = "%Y-%m-%d"


def should_reset_daily(last_reset: str) -> bool:
    """تحقق ما إذا كان يجب إعادة تعيين ساعات اليوم"""
    if not last_reset:
        return True
    try:
        last_date = datetime.strptime(last_reset, DATE_FORMAT).date()
        return last_date < date.today()
    except:
        return True


def should_reset_weekly(last_reset: str) -> bool:
    """تحقق ما إذا كان يجب إعادة تعيين ساعات الأسبوع"""
    if not last_reset:
        return True
    try:
        last_date = datetime.strptime(last_reset, DATE_FORMAT).date()
        today = date.today()
        # الأسبوع يبدأ من الاثنين
        last_week_start = last_date - timedelta(days=last_date.weekday())
        current_week_start = today - timedelta(days=today.weekday())
        return last_week_start < current_week_start
    except:
        return True


def reset_daily_hours(db: sqlite3.Connection, admin_id: str):
    """إعادة تعيين ساعات اليوم"""
    db.execute(
        "UPDATE shifts SET daily_hours=0, last_daily_reset=? WHERE admin_id=?",
        (date.today().strftime(DATE_FORMAT), admin_id)
    )
    db.commit()


def reset_weekly_hours(db: sqlite3.Connection, admin_id: str):
    """إعادة تعيين ساعات الأسبوع"""
    db.execute(
        "UPDATE shifts SET weekly_hours=0, last_weekly_reset=? WHERE admin_id=?",
        (date.today().strftime(DATE_FORMAT), admin_id)
    )
    db.commit()


def compute_status(start_str: str, end_str: str) -> str:
    """Return status label based on current local time vs start/end."""
    if not start_str or not end_str:
        return "مجدول"

    try:
        start_dt = datetime.strptime(start_str, TIME_FORMAT)
        end_dt = datetime.strptime(end_str, TIME_FORMAT)
    except ValueError:
        # Handle time-only format HH:MM
        try:
            start_t = datetime.strptime(start_str, "%H:%M").time()
            end_t = datetime.strptime(end_str, "%H:%M").time()
            today = date.today()
            start_dt = datetime.combine(today, start_t)
            end_dt = datetime.combine(today, end_t)
        except Exception:
            return "مجدول"

    # Use local time to match stored shift times
    now = datetime.now()
    if now < start_dt:
        return "مجدول"
    elif start_dt <= now < end_dt:
        return "نشط"
    else:
        return "منتهي"
