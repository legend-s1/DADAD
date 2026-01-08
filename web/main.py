from fastapi import FastAPI, Request, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
import httpx
import urllib.parse
import secrets
import config
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import sqlite3
from datetime import datetime
import os

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'shifts.db')

app = FastAPI(title="Shift Manager Web")

# Ensure DB column 'status' exists
with sqlite3.connect(DB_PATH, check_same_thread=False) as _conn:
    try:
        _conn.execute("ALTER TABLE shifts ADD COLUMN status TEXT DEFAULT 'مجدول'")
    except sqlite3.OperationalError:
        pass  # column already exists

# Session middleware for login sessions
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY)

# Mount static directory (css/js)
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

# ----- Jinja Filters -----

def avatar_url(user: dict, size: int = 64) -> str:
    """Return Discord avatar URL (fallback to default)."""
    if not user:
        return "https://cdn.discordapp.com/embed/avatars/0.png"
    avatar = user.get("avatar")
    if avatar:
        ext = "gif" if avatar.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{user['id']}/{avatar}.{ext}?size={size}"
    # default avatar index based on discriminator
    try:
        disc_int = int(user.get("discriminator", 0))
    except ValueError:
        disc_int = 0
    idx = disc_int % 5
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"

templates.env.filters["avatar"] = avatar_url

# Register Jinja filter to display time in 12-hour format
def to_12h(value: str) -> str:
    """Convert 'HH:MM' or full '%Y-%m-%d %H:%M' string to 12-hour format like '01:05 PM'.
    Returns original value on failure."""
    from datetime import date
    try:
        dt = datetime.strptime(value, TIME_FORMAT)
    except ValueError:
        try:
            t = datetime.strptime(value, "%H:%M").time()
            dt = datetime.combine(date.today(), t)
        except Exception:
            return value
    return dt.strftime("%I:%M %p")

templates.env.filters["time12"] = to_12h

# ---------- Discord OAuth helpers ----------
OAUTH_BASE = "https://discord.com/api/oauth2/authorize"
TOKEN_URL = "https://discord.com/api/oauth2/token"
API_BASE = "https://discord.com/api"

CLIENT_ID = str(config.CLIENT_ID)
CLIENT_SECRET = config.CLIENT_SECRET
REDIRECT_URI = config.REDIRECT_URI
SCOPE = "identify"

async def exchange_code(code: str):
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    async with httpx.AsyncClient() as client:
        r = await client.post(TOKEN_URL, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

async def get_user_info(access_token: str):
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{API_BASE}/users/@me", headers=headers)
        r.raise_for_status()
        return r.json()

async def get_member_roles(user_id: str):
    headers = {"Authorization": f"Bot {config.TOKEN}"}
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{API_BASE}/guilds/{config.GUILD_ID}/members/{user_id}", headers=headers)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        data = r.json()
        return data.get("roles", [])

# Dependency
async def requires_admin(request: Request):
    if request.session.get("is_admin"):
        return
    # Not authorized
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


# ---------- DB Provider ----------

def get_db():
    """SQLite connection provider (defined early to avoid NameError)"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

# ---------- Routes ----------
@app.get("/add-shift", response_class=HTMLResponse)
async def add_shift_page(request: Request):
    if not request.session.get("is_admin"):
        return RedirectResponse("/login")
    return templates.TemplateResponse("add_shift.html", {"request": request, "user": request.session.get("user")})

@app.post("/api/add_shift")
async def api_add_shift(payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403, detail="Forbidden")
    admin_id = request.session.get("user", {}).get("id")
    admin_name = request.session.get("user", {}).get("username")
    start = payload.get("start")
    end = payload.get("end")
    if not all([admin_id, start, end]):
        raise HTTPException(status_code=400, detail="Missing fields")
    db.execute(
        "INSERT INTO shifts (admin_id, admin_name, start, end, status) VALUES (?, ?, ?, ?, ?)",
        (admin_id, admin_name or admin_id, start, end, 'مجدول')
    )
    db.commit()
    return {"status":"ok"}

@app.get("/login")
async def login(request: Request):
    state = secrets.token_urlsafe(16)
    request.session["state"] = state
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "prompt": "none",
    }
    url = f"{OAUTH_BASE}?{urllib.parse.urlencode(params)}"
    return RedirectResponse(url)

@app.get("/callback")
async def callback(request: Request, code: str = None, state: str = None):
    if state != request.session.get("state"):
        raise HTTPException(status_code=400, detail="Invalid state")
    token_data = await exchange_code(code)
    access_token = token_data["access_token"]
    user = await get_user_info(access_token)
    roles = await get_member_roles(user["id"])
    is_admin = any(int(r) in config.ADMIN_ROLE_IDS for r in roles)
    request.session.update({
        "user": user,
        "is_admin": is_admin,
    })
    if not is_admin:
        return HTMLResponse("<h2>عذراً، ليس لديك صلاحية الوصول.</h2>")
    return RedirectResponse("/")

# ----------- Profile page ----------

@app.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse("profile.html", {"request": request, "user": user})

# ---------- My Shifts ----------

@app.get("/my-shifts", response_class=HTMLResponse)
async def my_shifts(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    cur = db.execute("SELECT id, admin_name, start, end, status FROM shifts WHERE admin_id=? ORDER BY start", (user["id"],))
    rows = cur.fetchall()
    # ensure statuses up to date
    updated=False
    for row in rows:
        new_status = compute_status(row["start"], row["end"])
        if row["status"]!=new_status:
            db.execute("UPDATE shifts SET status=? WHERE id=?", (new_status, row["id"]))
            updated=True
    if updated:
        db.commit()
        cur=db.execute("SELECT id, admin_name, start, end, status FROM shifts WHERE admin_id=? ORDER BY start", (user["id"],))
        rows=cur.fetchall()
    return templates.TemplateResponse("my_shifts.html", {"request":request, "shifts": rows})

@app.delete("/api/shift/{shift_id}")
async def delete_shift(shift_id:int, request:Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403)
    db.execute("DELETE FROM shifts WHERE id=?", (shift_id,))
    db.commit()
    return {"ok":True}

@app.put("/api/shift/{shift_id}")
async def update_shift(shift_id:int, payload:dict, request:Request, db: sqlite3.Connection = Depends(get_db)):
    if not request.session.get("is_admin"):
        raise HTTPException(status_code=403)
    start = payload.get("start")
    end = payload.get("end")
    status = payload.get("status")
    db.execute("UPDATE shifts SET start=?, end=?, status=? WHERE id=?", (start, end, status, shift_id))
    db.commit()
    return {"ok":True}

@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/")

TIME_FORMAT = "%Y-%m-%d %H:%M"
# ----------------- Helpers -----------------
# Dynamically determine shift status based on current time
def compute_status(start_str: str, end_str: str) -> str:
    """Return status label based on current local time vs start/end."""
    from datetime import date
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
        return "قيد_التنفيذ"
    else:
        return "منتهي"


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Render homepage with upcoming shifts (requires admin)"""
    if not request.session.get("is_admin"):
        return RedirectResponse("/login")
    now_fmt = datetime.utcnow().strftime(TIME_FORMAT)
    cur = db.execute("SELECT id, admin_name, start, end, status FROM shifts ORDER BY start")
    rows = cur.fetchall()

    # Update statuses dynamically and persist if changed
    updated = False
    for row in rows:
        new_status = compute_status(row["start"], row["end"])
        if row["status"] != new_status:
            db.execute("UPDATE shifts SET status=? WHERE id=?", (new_status, row["id"]))
            updated = True
    if updated:
        db.commit()

    # Re-fetch after possible updates
    cur = db.execute("SELECT id, admin_name, start, end, status FROM shifts ORDER BY start")
    rows = cur.fetchall()
    return templates.TemplateResponse("index.html", {"request": request, "shifts": rows})

@app.get("/api/shifts")
async def api_shifts(db: sqlite3.Connection = Depends(get_db)):
    """Return shifts as JSON"""
    cur = db.execute("SELECT id, admin_name, start, end, status FROM shifts ORDER BY start")
    rows = cur.fetchall()

    updated = False
    result = []
    for row in rows:
        row_dict = dict(row)
        new_status = compute_status(row_dict["start"], row_dict["end"])
        if row_dict["status"] != new_status:
            db.execute("UPDATE shifts SET status=? WHERE id=?", (new_status, row_dict["id"]))
            updated = True
            row_dict["status"] = new_status
        result.append(row_dict)

    if updated:
        db.commit()

    return result
