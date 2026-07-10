"""
مجلد الروابط - routers
"""

from .auth import router as auth_router
from .shifts import router as shifts_router
from .user import router as user_router
from .dashboard import router as dashboard_router

__all__ = ["auth_router", "shifts_router", "user_router", "dashboard_router"]
