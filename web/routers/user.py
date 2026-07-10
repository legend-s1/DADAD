"""
روابط المستخدم - user.py
"""

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
import sqlite3
import os
from .helpers import TIME_FORMAT, DATE_FORMAT, DB_PATH, should_reset_daily, should_reset_weekly, reset_daily_hours, reset_weekly_hours
from datetime import datetime, date

# إنشاء router
router = APIRouter(tags=["user"])

# إعداد templates
TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), '..', "templates")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def get_db():
    """توفير اتصال قاعدة البيانات"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


@router.get("/api/user")
async def get_user_api(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """الحصول على بيانات المستخدم والإحصائيات"""
    user = request.session.get("user")
    is_admin = request.session.get("is_admin")
    if not user:
        return {"error": "Not logged in"}
    
    user_id = str(user.get("id"))
    cursor = db.execute(
        "SELECT daily_hours, weekly_hours, is_active FROM shifts WHERE admin_id=? LIMIT 1",
        (user_id,)
    )
    row = cursor.fetchone()
    
    stats = {
        "daily_hours": round(row[0], 2) if row else 0,
        "weekly_hours": round(row[1], 2) if row else 0,
        "is_active": bool(row[2]) if row else False
    }
    
    return {
        "user": user,
        "is_admin": is_admin,
        "stats": stats
    }


@router.get("/profile")
async def profile_page(request: Request):
    """صفحة الملف الشخصي"""
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse("profile.html", {"request": request, "user": user})


@router.get("/settings")
async def settings_page(request: Request):
    """صفحة الإعدادات"""
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse("settings.html", {"request": request, "user": user})
