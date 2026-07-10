"""
روابط لوحة التحكم - dashboard.py
"""

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import sqlite3
import os
import requests
import json
from datetime import datetime, date, timedelta
from .helpers import (
    should_reset_daily, should_reset_weekly,
    reset_daily_hours, reset_weekly_hours,
    TIME_FORMAT, DATE_FORMAT, DB_PATH, compute_status
)
import sys

# تحديد مسار المجلد الرئيسي للمشروع
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../"))

if project_root not in sys.path:
    sys.path.append(project_root)

# استيراد المتغيرات
try:
    from config import TOKEN, GUILD_ID, ADMIN_ROLE_IDS, THEME_COLORS, ACCESS_SHIFTS_RECORD_ROLES
except ImportError:
    # fallback imports handling
    sys.path.append(os.path.join(project_root, '..'))
    from config import TOKEN, GUILD_ID, ADMIN_ROLE_IDS, THEME_COLORS, ACCESS_SHIFTS_RECORD_ROLES

router = APIRouter(tags=["dashboard"])

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), '..', "templates")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# --- فلاتر القوالب ---
def to_12h(value: str) -> str:
    if not value: return ""
    try:
        dt = datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        try:
            t = datetime.strptime(value, "%H:%M").time()
            dt = datetime.combine(date.today(), t)
        except Exception:
            return value
    return dt.strftime("%I:%M %p")

templates.env.filters["time12"] = to_12h

# --- كاش المستخدمين ---
user_info_cache = {} 
role_cache_store = {}

def verify_user_is_still_admin(user_id):
    """التحقق من أن المستخدم لا يزال إدارياً في السيرفر"""
    try:
        url = f"https://discord.com/api/v9/guilds/{GUILD_ID}/members/{user_id}"
        headers = {"Authorization": f"Bot {TOKEN}"}
        response = requests.get(url, headers=headers)
        if response.status_code == 404: return False
        if response.status_code == 200:
            data = response.json()
            user_roles = data.get("roles", [])
            for admin_role_id in ADMIN_ROLE_IDS:
                if str(admin_role_id) in user_roles: return True
            return False
    except Exception as e:
        print(f"Security Check Error: {e}")
        return True 
    return False

def get_discord_user_info(user_id):
    if user_id in user_info_cache: return user_info_cache[user_id]
    default_info = {"username": "Unknown", "avatar_url": "https://cdn.discordapp.com/embed/avatars/0.png"}
    try:
        headers = {"Authorization": f"Bot {TOKEN}"}
        resp = requests.get(f"https://discord.com/api/v9/users/{user_id}", headers=headers)
        if resp.status_code == 200:
            data = resp.json()
            avatar_hash = data.get("avatar")
            avatar_url = default_info["avatar_url"]
            if avatar_hash:
                ext = "gif" if avatar_hash.startswith("a_") else "png"
                avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{ext}"
            username = data.get("global_name") or data.get("username") or "Unknown"
            info = {"username": username, "avatar_url": avatar_url}
            user_info_cache[user_id] = info
            return info
    except Exception as e:
        print(f"[Error] Failed to fetch user info for {user_id}: {e}")
    return default_info

def get_user_role_name(user_id):
    if user_id in role_cache_store: return role_cache_store[user_id]
    try:
        headers = {"Authorization": f"Bot {TOKEN}"}
        member_resp = requests.get(f"https://discord.com/api/v9/guilds/{GUILD_ID}/members/{user_id}", headers=headers)
        if member_resp.status_code != 200: return "Member"
        return "Admin" 
    except Exception as e:
        return "Error"

# دالة التحقق من صلاحية رؤية السجل (حصرية)
def can_access_shifts_record(user_id):
    try:
        headers = {"Authorization": f"Bot {TOKEN}"}
        url = f"https://discord.com/api/v9/guilds/{GUILD_ID}/members/{user_id}"
        response = requests.get(url, headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            roles = data.get("roles", [])
            allowed_roles = [str(r) for r in ACCESS_SHIFTS_RECORD_ROLES]
            
            for role in roles:
                if role in allowed_roles:
                    return True
        else:
            print(f"[Warning] Failed to fetch roles for user {user_id}. Status: {response.status_code}")
            
    except Exception as e:
        print(f"[Error] Role check exception: {e}")
        pass
    return False

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try: yield conn
    finally: conn.close()

# --- الصفحات ---

@router.get("/")
async def index(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    is_admin = request.session.get("is_admin")
    return templates.TemplateResponse("home.html", {"request": request, "user": user, "is_admin": is_admin})

@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = request.session.get("user")
    is_admin = request.session.get("is_admin")
    if not user or not is_admin: return RedirectResponse(url="/login", status_code=302)
    
    user_id = str(user.get("id"))
    if not verify_user_is_still_admin(user_id):
        request.session.clear()
        return RedirectResponse(url="/login?error=access_denied", status_code=302)
    
    # التحقق من الصلاحية
    can_view_shifts = can_access_shifts_record(user_id)
    
    user_avatar_url = ""
    if user:
        avatar_hash = user.get("avatar")
        username = user.get("global_name") or user.get("username")
        user["username"] = username
        if "role_name" not in user: user["role_name"] = get_user_role_name(user_id)
        if avatar_hash:
            ext = "gif" if avatar_hash.startswith("a_") else "png"
            user_avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{ext}"
        user["avatar_url"] = user_avatar_url

    return templates.TemplateResponse("dashboard.html", {
        "request": request, "user": user, "is_admin": is_admin, "user_json": user,
        "user_avatar_url": user_avatar_url, "colors": THEME_COLORS,
        "can_view_shifts": can_view_shifts 
    })

@router.get("/all-shifts", response_class=HTMLResponse)
async def all_shifts_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    is_admin = request.session.get("is_admin")
    
    if not user or not is_admin: return RedirectResponse(url="/login", status_code=302)

    user_id = str(user.get("id"))
    
    if not can_access_shifts_record(user_id):
        return RedirectResponse(url="/dashboard?error=unauthorized", status_code=302)

    user_avatar_url = ""
    if user:
        avatar_hash = user.get("avatar")
        if avatar_hash:
            ext = "gif" if avatar_hash.startswith("a_") else "png"
            user_avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{ext}"
        if "role_name" not in user: user["role_name"] = get_user_role_name(user_id)
        if "username" not in user: user["username"] = user.get("global_name") or "User"

    rank_cursor = db.execute("""
        SELECT admin_id, SUM(shift_seconds) as total_sec, SUM(weekly_hours) as weekly_sum
        FROM shifts
        GROUP BY admin_id
        ORDER BY total_sec DESC
    """)
    rank_rows = rank_cursor.fetchall()
    
    stats_map = {}
    for idx, r in enumerate(rank_rows):
        uid = str(r["admin_id"])
        total_h = (r["total_sec"] or 0) / 3600.0
        stats_map[uid] = {
            "rank": idx + 1,
            "total_hours": total_h,
            "weekly_hours": 0
        }

    cursor = db.execute("SELECT * FROM shifts ORDER BY id DESC LIMIT 100")
    rows = cursor.fetchall()
    
    shifts = []
    for row in rows:
        s = dict(row)
        uid = str(s["admin_id"])
        
        discord_info = get_discord_user_info(uid)
        s["avatar_url"] = discord_info["avatar_url"]
        
        user_stats = stats_map.get(uid, {"rank": "-", "total_hours": 0})
        s["global_rank"] = user_stats["rank"]
        s["total_hours_all"] = user_stats["total_hours"]
        s["weekly_hours"] = s.get("weekly_hours", 0)

        if s.get("is_active"):
            s["connection_status"] = "paused" if s.get("is_paused") else "online"
        else:
            s["connection_status"] = "offline"
            
        shifts.append(s)
    
    return templates.TemplateResponse("all_shifts.html", {
        "request": request, "shifts": shifts, "user": user, 
        "user_avatar_url": user_avatar_url, "colors": THEME_COLORS,
        "can_view_shifts": True
    })

# --- APIs للحظر والتحكم الشامل ---

@router.post("/api/ban-user")
async def ban_user(payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    """حظر مستخدم + حذف بياناته"""
    if not request.session.get("is_admin"): raise HTTPException(status_code=403)
    user = request.session.get("user")
    
    if not can_access_shifts_record(str(user["id"])):
        raise HTTPException(status_code=403, detail="ليس لديك صلاحية الحظر")

    target_id = payload.get("user_id")
    ban_type = payload.get("ban_type") 
    reason = payload.get("reason", "No Reason")
    
    if not target_id or not ban_type:
        raise HTTPException(status_code=400, detail="بيانات ناقصة")

    ip_to_ban = request.client.host 
    banned_by = user.get("username")
    created_at = datetime.now().isoformat()
    
    # 1. إضافة للحظر
    db.execute("""
        INSERT INTO banned_users (user_id, ip_address, ban_type, reason, banned_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (target_id, ip_to_ban, ban_type, reason, banned_by, created_at))
    
    # 2. حذف جميع بيانات الشخص من جدول الشفتات (تنظيف كامل)
    db.execute("DELETE FROM shifts WHERE admin_id=?", (target_id,))
    
    db.commit()
    return {"status": "ok", "message": "تم حظر المستخدم وحذف جميع سجلاته بنجاح"}

@router.get("/api/banned-users")
async def get_banned_list(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """جلب قائمة المحظورين"""
    user = request.session.get("user")
    if not user or not can_access_shifts_record(str(user["id"])):
        raise HTTPException(status_code=403)

    cur = db.execute("SELECT * FROM banned_users ORDER BY id DESC")
    rows = cur.fetchall()
    
    results = []
    for r in rows:
        d = dict(r)
        # جلب الاسم والصورة للحظة
        info = get_discord_user_info(str(d["user_id"]))
        d["username"] = info["username"]
        d["avatar_url"] = info["avatar_url"]
        results.append(d)
        
    return results

@router.post("/api/unban-user")
async def unban_user(payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    """فك الحظر"""
    user = request.session.get("user")
    if not user or not can_access_shifts_record(str(user["id"])):
        raise HTTPException(status_code=403)
    
    ban_id = payload.get("ban_id")
    if not ban_id: raise HTTPException(status_code=400)
    
    db.execute("DELETE FROM banned_users WHERE id=?", (ban_id,))
    db.commit()
    return {"status": "ok", "message": "تم فك الحظر بنجاح"}


@router.delete("/api/admin/delete-all-shifts")
async def delete_all_shifts(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """حذف جميع الشفتات"""
    user = request.session.get("user")
    if not can_access_shifts_record(str(user["id"])):
        raise HTTPException(status_code=403, detail="غير مصرح لك")
        
    db.execute("DELETE FROM shifts")
    db.execute("UPDATE sqlite_sequence SET seq=0 WHERE name='shifts'")
    db.commit()
    return {"status": "ok", "message": "تم حذف جميع السجلات"}

@router.post("/api/admin/reset-all-times")
async def reset_all_times(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """تصفير جميع الأوقات لجميع المستخدمين"""
    user = request.session.get("user")
    if not can_access_shifts_record(str(user["id"])):
        raise HTTPException(status_code=403, detail="غير مصرح لك")
        
    db.execute("UPDATE shifts SET daily_hours=0, weekly_hours=0, shift_seconds=0")
    db.commit()
    return {"status": "ok", "message": "تم تصفير جميع الأوقات"}

@router.get("/api/dashboard-stats")
async def dashboard_stats(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user: raise HTTPException(status_code=403)
    user_id = str(user["id"])
    
    rank_cursor = db.execute("SELECT admin_id, SUM(shift_seconds) as total FROM shifts GROUP BY admin_id ORDER BY total DESC")
    all_ranks = rank_cursor.fetchall()
    my_rank = "-"
    for idx, r in enumerate(all_ranks):
        if str(r["admin_id"]) == user_id:
            my_rank = f"#{idx + 1}"
            break

    cursor = db.execute("""
        SELECT daily_hours, weekly_hours, is_active, shift_start_time, is_paused, shift_seconds, start, end, status 
        FROM shifts WHERE admin_id=? ORDER BY id DESC LIMIT 1
    """, (user_id,))
    row = cursor.fetchone()

    total_c = db.execute("SELECT SUM(shift_seconds) FROM shifts WHERE admin_id=?", (user_id,)).fetchone()[0] or 0
    total_hours = total_c / 3600.0

    current_shift_data = None
    if row:
        current_shift_data = {
             "start": row["start"] or "--:--",
             "end": row["end"] or "--:--",
             "status": row["status"] or "unknown",
             "is_active": bool(row["is_active"]),
             "is_paused": bool(row["is_paused"]),
             "shift_seconds": row["shift_seconds"],
             "shift_start_time": row["shift_start_time"]
        }

    # إضافة أفضل الإداريين
    top_admins = []
    for r in all_ranks[:3]:
        uid = str(r["admin_id"])
        info = get_discord_user_info(uid)
        top_admins.append({
            "name": info["username"],
            "avatar_url": info["avatar_url"],
            "hours": (r["total"] or 0) / 3600.0
        })

    # إضافة المتواجدين الآن
    online_cursor = db.execute("SELECT admin_id, admin_name, is_paused FROM shifts WHERE is_active=1")
    online_users = []
    for r in online_cursor.fetchall():
        uid = str(r["admin_id"])
        info = get_discord_user_info(uid)
        online_users.append({
            "name": r["admin_name"],
            "avatar_url": info["avatar_url"],
            "is_paused": bool(r["is_paused"]),
            "rank": get_user_role_name(uid)
        })

    return {
        "user_info": {"username": user.get("username"), "avatar_url": "", "rank": "Admin"},
        "daily_hours": row["daily_hours"] if row else 0,
        "weekly_hours": row["weekly_hours"] if row else 0,
        "total_hours": total_hours,
        "user_global_rank": my_rank,
        "is_active": bool(row["is_active"]) if row else False,
        "shift_seconds": row["shift_seconds"] if row else 0,
        "shift_start_time": row["shift_start_time"] if row else None,
        "current_shift": current_shift_data,
        "top_admins": top_admins,
        "online_users": online_users
    }

@router.get("/shift", response_class=HTMLResponse)
async def shift_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user: return RedirectResponse(url="/login")
    cur = db.execute("SELECT * FROM shifts WHERE admin_id=? ORDER BY id DESC", (user["id"],))
    shifts_data = []
    for row in cur.fetchall():
        r = dict(row)
        shifts_data.append({
            "id": r["id"], "name": r["admin_name"], "start": r["start"], "end": r["end"],
            "date": r["start"].split(' ')[0] if r["start"] else "N/A", "status": r["status"],
            "is_active": bool(r["is_active"]), "is_paused": bool(r["is_paused"]),
            "shift_seconds": r["shift_seconds"] or 0, "shift_start_time": r["shift_start_time"]
        })
    return templates.TemplateResponse("shift.html", {"request": request, "user": user, "shifts_json": json.dumps(shifts_data, default=str)})