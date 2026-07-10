from fastapi import APIRouter, Request, Depends, HTTPException
import sqlite3
import os
import asyncio
from datetime import datetime
from .helpers import DB_PATH, should_reset_daily, should_reset_weekly
from web.services.voice_channel_service import voice_service
from web.services.bot_instance import bot_holder
import sys

# استيراد إعدادات config
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
try:
    from config import TOKEN, GUILD_ID, ADMIN_ROLE_IDS, THEME_COLORS
except ImportError:
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
    from config import TOKEN, GUILD_ID, ADMIN_ROLE_IDS

router = APIRouter(tags=["shifts"])

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

# ---------------------------------------------------
# 1. التحقق من الحالة (Status)
# ---------------------------------------------------
@router.get("/api/shift/status")
async def shift_status(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user: return {"status": "offline"}
    
    admin_id = str(user["id"])
    cursor = db.execute("SELECT is_active, shift_start_time, is_paused FROM shifts WHERE admin_id=? ORDER BY id DESC LIMIT 1", (admin_id,))
    row = cursor.fetchone()
    
    if row and row["is_active"]:
        if row["is_paused"]:
             return {"status": "paused", "shift_start_time": row["shift_start_time"]}
        return {"status": "active", "shift_start_time": row["shift_start_time"]}
    return {"status": "offline"}

# ---------------------------------------------------
# 2. بدء الشفت
# ---------------------------------------------------
@router.post("/api/shift/start")
async def start_shift(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user: raise HTTPException(status_code=401)
    
    admin_id = str(user["id"])
    if not voice_service.is_user_in_voice(admin_id):
        return {"error": "يجب أن تكون متواجداً في الرومات الصوتية المخصصة لبدء الشفت!"}

    cur = db.execute("SELECT id, daily_hours, weekly_hours, last_daily_reset, last_weekly_reset, is_active FROM shifts WHERE admin_id=? ORDER BY id DESC LIMIT 1", (admin_id,))
    prev = cur.fetchone()

    if prev and prev["is_active"]:
        return {"error": "لديك شفت نشط بالفعل!"}

    admin_name = user.get("global_name") or user.get("username")
    now_iso = datetime.now().isoformat()
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    d_h = 0.0
    w_h = 0.0
    
    if prev:
        last_daily = prev["last_daily_reset"]
        if should_reset_daily(last_daily): d_h = 0.0 
        else: d_h = prev["daily_hours"] or 0.0
        
        last_weekly = prev["last_weekly_reset"]
        if should_reset_weekly(last_weekly): w_h = 0.0 
        else: w_h = prev["weekly_hours"] or 0.0
        
        shift_id = prev["id"]
        db.execute("UPDATE shifts SET is_active=1, status='نشط', shift_start_time=?, is_paused=0, daily_hours=?, weekly_hours=?, last_daily_reset=?, last_weekly_reset=? WHERE id=?", (now_iso, d_h, w_h, today_str, today_str, shift_id))
    else:
        db.execute("INSERT INTO shifts (admin_id, admin_name, start, status, shift_start_time, is_active, daily_hours, weekly_hours, is_paused, shift_seconds, last_daily_reset, last_weekly_reset) VALUES (?, ?, ?, 'نشط', ?, 1, ?, ?, 0, 0, ?, ?)", (admin_id, admin_name, now_iso, now_iso, d_h, w_h, today_str, today_str))
    
    db.commit()
    return {"status": "started", "shift_start_time": now_iso}

# ---------------------------------------------------
# 3. إنهاء الشفت
# ---------------------------------------------------
@router.post("/api/shift/end")
async def end_shift(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user: raise HTTPException(status_code=401)
    
    admin_id = str(user["id"])
    now = datetime.now()
    
    cursor = db.execute("SELECT id, start, daily_hours, weekly_hours, is_paused, shift_seconds, shift_start_time FROM shifts WHERE admin_id=? AND is_active=1 ORDER BY id DESC LIMIT 1", (admin_id,))
    row = cursor.fetchone()
    
    if row:
        shift_id = row["id"]
        added_seconds = 0
        if row["shift_start_time"] and not row["is_paused"]:
            start_time = datetime.fromisoformat(row["shift_start_time"])
            diff = (now - start_time).total_seconds()
            if diff > 0: added_seconds = diff
            
        added_hours = added_seconds / 3600.0
        final_daily = (row["daily_hours"] or 0) + added_hours
        final_weekly = (row["weekly_hours"] or 0) + added_hours
        
        db.execute("UPDATE shifts SET is_active=0, status='مجدول', is_paused=0, daily_hours=?, weekly_hours=?, shift_seconds = shift_seconds + ? WHERE id=?", (final_daily, final_weekly, added_seconds, shift_id))
        db.commit()
        return {"status": "ended", "added_seconds": added_seconds}
    
    return {"error": "لا يوجد شفت نشط"}

# ---------------------------------------------------
# 4. إدارة الشفتات (حذف، تعديل، تصفير)
# ---------------------------------------------------
@router.delete("/api/shift/{shift_id}")
async def delete_shift(shift_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403, detail="غير مصرح لك بالحذف")

    cursor = db.execute("SELECT id FROM shifts WHERE id=?", (shift_id,))
    if not cursor.fetchone(): return {"error": "الشيفت غير موجود"}
    
    db.execute("DELETE FROM shifts WHERE id=?", (shift_id,))
    db.commit()
    return {"ok": True}

@router.put("/api/shift/{shift_id}")
async def update_shift(shift_id: int, payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"): raise HTTPException(status_code=403)
    
    start = payload.get("start")
    end = payload.get("end")
    status = payload.get("status")
    
    db.execute("UPDATE shifts SET start=?, end=?, status=? WHERE id=?", (start, end, status, shift_id))
    db.commit()
    return {"ok": True}

# === نقطة نهاية جديدة لتصفير الساعات ===
@router.post("/api/reset-hours")
async def reset_hours(payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403, detail="غير مصرح لك")
    
    shift_id = payload.get("shift_id")
    reset_type = payload.get("type") # daily, weekly, total
    
    if not shift_id or not reset_type:
        raise HTTPException(status_code=400, detail="بيانات ناقصة")

    # تنفيذ التصفير بناءً على النوع
    if reset_type == "daily":
        db.execute("UPDATE shifts SET daily_hours = 0 WHERE id=?", (shift_id,))
    elif reset_type == "weekly":
        db.execute("UPDATE shifts SET weekly_hours = 0 WHERE id=?", (shift_id,))
    elif reset_type == "total":
        # تصفير مدة هذا الشفت بالذات
        db.execute("UPDATE shifts SET shift_seconds = 0 WHERE id=?", (shift_id,))
    elif reset_type == "all":
         db.execute("UPDATE shifts SET daily_hours = 0, weekly_hours = 0, shift_seconds = 0 WHERE id=?", (shift_id,))
    
    db.commit()
    return {"status": "ok", "message": "تم تصفير الوقت بنجاح"}

# ---------------------------------------------------
# 5. نقطة النهاية لإرسال الرسائل
# ---------------------------------------------------
@router.post("/api/send-dm")
async def send_dm_to_user(payload: dict, request: Request):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403, detail="غير مصرح لك")

    user_id = payload.get("user_id")
    message = payload.get("message")

    if not user_id or not message:
        raise HTTPException(status_code=400, detail="البيانات ناقصة")

    bot = bot_holder.get_bot()
    if not bot:
        raise HTTPException(status_code=503, detail="البوت غير متصل")

    messages_cog = bot.get_cog("Messages")
    if not messages_cog:
        try:
            await bot.load_extension("web.cogs.messages")
            messages_cog = bot.get_cog("Messages")
        except Exception:
            pass
        if not messages_cog:
            raise HTTPException(status_code=500, detail="نظام الرسائل غير محمل")

    try:
        future = asyncio.run_coroutine_threadsafe(
            messages_cog.send_dm_to_user(int(user_id), message), 
            bot.loop
        )
        result = future.result(timeout=5)
        
        if result["success"]:
            return {"status": "sent", "message": "تم إرسال الرسالة بنجاح"}
        else:
            return {"error": result["error"]}
            
    except Exception as e:
        print(f"Error sending DM: {e}")
        return {"error": "فشل الإرسال: " + str(e)}