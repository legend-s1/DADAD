"""
روابط المصادقة والدخول - auth.py
"""

from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import RedirectResponse, HTMLResponse
import httpx
import urllib.parse
import secrets
import config
from datetime import datetime

# إنشاء router
router = APIRouter(tags=["auth"])

# --------- Discord OAuth --------- 
OAUTH_BASE = "https://discord.com/api/oauth2/authorize"
TOKEN_URL = "https://discord.com/api/oauth2/token"
API_BASE = "https://discord.com/api"

CLIENT_ID = str(config.CLIENT_ID)
CLIENT_SECRET = config.CLIENT_SECRET
REDIRECT_URI = config.REDIRECT_URI
SCOPE = "identify guilds"


async def exchange_code(code: str):
    """تبديل الكود بـ access token"""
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
    """الحصول على معلومات المستخدم من Discord"""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{API_BASE}/users/@me", headers=headers)
        r.raise_for_status()
        return r.json()


async def get_member_roles(user_id: str):
    """الحصول على رتب المستخدم في السيرفر"""
    headers = {"Authorization": f"Bot {config.TOKEN}"}
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{API_BASE}/guilds/{config.GUILD_ID}/members/{user_id}", headers=headers)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        data = r.json()
        return data.get("roles", [])


@router.get("/login")
async def login(request: Request):
    """تسجيل الدخول عبر Discord OAuth"""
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


@router.get("/logout")
async def logout(request: Request):
    """تسجيل الخروج وحذف الجلسة"""
    request.session.clear()
    return RedirectResponse("/")


@router.get("/callback")
async def callback(request: Request, code: str = None, state: str = None):
    """معالجة الرد من Discord"""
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
    
    # تحقق من البيانات المسترجعة من Discord
    if not user.get("avatar") or not user.get("username"):
        raise HTTPException(status_code=400, detail="Invalid user data from Discord")
    
    if not is_admin:
        return HTMLResponse("<h2>عذراً، ليس لديك صلاحية الوصول.</h2>")
    
    return RedirectResponse("/")
