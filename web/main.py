"""
تطبيق LEGEND Shift - FastAPI Web Server
المحرك الرئيسي الذي ينظم التطبيق
"""

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import sqlite3
import os
import sys
from datetime import datetime, date

# إضافة المسار الأب
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import config

# إضافة المسار الحالي
sys.path.insert(0, os.path.dirname(__file__))

# استيراد الروابط
from routers import auth_router, shifts_router, user_router, dashboard_router

# إعدادات المسارات
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'shifts1.db')
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')
TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), 'templates')

# إنشاء تطبيق FastAPI
app = FastAPI(
    title="LEGEND Shift Manager",
    description="نظام إدارة شفتات الإداريين",
    version="1.1.0"
)

# ===== إعداد قاعدة البيانات =====
def init_database():
    """تهيئة قاعدة البيانات"""
    with sqlite3.connect(DB_PATH, check_same_thread=False) as conn:
        # الأعمدة الأساسية
        try: conn.execute("ALTER TABLE shifts ADD COLUMN status TEXT DEFAULT 'مجدول'")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN daily_hours REAL DEFAULT 0")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN weekly_hours REAL DEFAULT 0")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN is_active INTEGER DEFAULT 0")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN last_daily_reset TEXT")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN last_weekly_reset TEXT")
        except sqlite3.OperationalError: pass
        
        try: conn.execute("ALTER TABLE shifts ADD COLUMN shift_start_time TEXT")
        except sqlite3.OperationalError: pass

        try: conn.execute("ALTER TABLE shifts ADD COLUMN is_paused INTEGER DEFAULT 0")
        except sqlite3.OperationalError: pass 

        try: conn.execute("ALTER TABLE shifts ADD COLUMN shift_seconds REAL DEFAULT 0")
        except sqlite3.OperationalError: pass
        
        # [جديد] جدول المحظورين
        conn.execute("""
            CREATE TABLE IF NOT EXISTS banned_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                ip_address TEXT,
                ban_type TEXT,
                reason TEXT,
                banned_by TEXT,
                created_at TEXT
            )
        """)
        
        conn.commit()

# تهيئة قاعدة البيانات عند البدء
init_database()

# ===== Middleware للحظر =====
class BanCheckMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # استثناء الملفات الثابتة وlogin
        if request.url.path.startswith("/static") or request.url.path in ["/login", "/auth", "/callback", "/logout"]:
            return await call_next(request)

        # محاولة الوصول للجلسة
        try:
            user = request.session.get("user")
        except AssertionError:
            print("Warning: SessionMiddleware not active yet.")
            return await call_next(request)

        client_ip = request.client.host
        
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cursor = conn.cursor()
                
                # 1. فحص حظر IP
                cursor.execute("SELECT reason FROM banned_users WHERE ip_address = ? AND ban_type = 'ip_ban'", (client_ip,))
                ip_ban = cursor.fetchone()
                if ip_ban:
                    return JSONResponse(status_code=403, content={"detail": f"تم حظر IP الخاص بك. السبب: {ip_ban[0]}"})

                # 2. فحص حظر المستخدم (إذا مسجل دخول)
                if user:
                    user_id = user.get("id")
                    cursor.execute("SELECT reason FROM banned_users WHERE user_id = ? AND ban_type IN ('site_access', 'ip_ban')", (user_id,))
                    user_ban = cursor.fetchone()
                    if user_ban:
                        request.session.clear() # تسجيل خروج اجباري
                        return JSONResponse(status_code=403, content={"detail": f"حسابك محظور من دخول الموقع. السبب: {user_ban[0]}"})
        except Exception as e:
            print(f"Ban Check Error: {e}")

        return await call_next(request)

# ===== ترتيب Middleware (تم التصحيح) =====
# الترتيب مهم: SessionMiddleware يجب أن يضاف أخيراً ليتم تنفيذه أولاً
app.add_middleware(BanCheckMiddleware)
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY)

# ===== تركيب الملفات الثابتة والقوالب =====
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# ===== إعداد مرشحات Jinja =====

def avatar_url(user: dict, size: int = 64) -> str:
    """إرجاع رابط صورة المستخدم من Discord"""
    if not user:
        return ""
    avatar = user.get("avatar")
    if avatar:
        ext = "gif" if avatar.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{user['id']}/{avatar}.{ext}?size={size}"
    return ""

def to_12h(value: str) -> str:
    """تحويل الوقت إلى صيغة 12 ساعة"""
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

templates.env.filters["avatar"] = avatar_url
templates.env.filters["time12"] = to_12h

# ===== تسجيل الروابط =====
app.include_router(auth_router)
app.include_router(shifts_router)
app.include_router(user_router)
app.include_router(dashboard_router)

# ===== معالجات الأخطاء =====

@app.exception_handler(404)
async def not_found(request, exc):
    return templates.TemplateResponse("home.html", {"request": request, "error": "الصفحة غير موجودة"}, status_code=404)

@app.exception_handler(500)
async def server_error(request, exc):
    return templates.TemplateResponse("home.html", {"request": request, "error": "خطأ في السيرفر"}, status_code=500)

@app.get("/health", tags=["diagnostics"])
async def health():
    return {
        "status": "ok",
        "version": "1.1.0",
        "database": "connected" if os.path.exists(DB_PATH) else "not_found"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=10268,
        reload=False,
        log_level="info"
    )