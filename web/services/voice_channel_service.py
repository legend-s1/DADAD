import sqlite3
import os
import sys
from datetime import datetime

# ضبط المسارات
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

try:
    import config
except ImportError:
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
    import config

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'shifts1.db')

class VoiceService:
    def __init__(self):
        self.users_in_voice = set()

    def add_user(self, user_id):
        self.users_in_voice.add(str(user_id))
        print(f"[VoiceService] User {user_id} detected in voice.")

    def remove_user(self, user_id):
        if str(user_id) in self.users_in_voice:
            self.users_in_voice.remove(str(user_id))
            print(f"[VoiceService] User {user_id} left voice.")

    def is_user_in_voice(self, user_id):
        return str(user_id) in self.users_in_voice

    def pause_shift(self, user_id):
        """إيقاف الشفت مؤقتاً وحفظ الثواني"""
        try:
            with sqlite3.connect(DB_PATH) as db:
                db.row_factory = sqlite3.Row
                # نستخدم shift_start_time بدلاً من start لحساب المدة لأن start هو وقت بداية الشفت الأصلي
                cursor = db.execute("""
                    SELECT id, shift_start_time, daily_hours, weekly_hours 
                    FROM shifts 
                    WHERE admin_id=? AND is_active=1 AND is_paused=0
                    ORDER BY id DESC LIMIT 1
                """, (user_id,))
                row = cursor.fetchone()

                if row:
                    try:
                        # نستخدم shift_start_time لحساب المدة منذ آخر استئناف
                        start_time_str = row['shift_start_time']
                        if start_time_str:
                            start_time = datetime.fromisoformat(start_time_str)
                            # حساب الفرق بالثواني
                            duration_seconds = (datetime.now() - start_time).total_seconds()
                        else:
                            duration_seconds = 0
                        
                        duration_hours = duration_seconds / 3600.0
                    except Exception as e:
                        print(f"[VoiceService] Calc Error: {e}")
                        duration_seconds = 0
                        duration_hours = 0

                    # تحديث الساعات + تحديث shift_seconds (تراكمي)
                    new_daily = (row['daily_hours'] or 0) + duration_hours
                    new_weekly = (row['weekly_hours'] or 0) + duration_hours

                    # التعديل: إزالة start=NULL للحفاظ على وقت البداية الأصلي في الداشبورد
                    db.execute("""
                        UPDATE shifts 
                        SET is_paused=1, 
                            status='متوقف موقتا', 
                            daily_hours=?, 
                            weekly_hours=?, 
                            shift_seconds = shift_seconds + ?
                        WHERE id=?
                    """, (new_daily, new_weekly, duration_seconds, row['id']))
                    db.commit()
                    print(f"[VoiceService] Shift PAUSED for {user_id}. Added {duration_seconds:.0f}s")
        except Exception as e:
            print(f"[VoiceService] Error pausing: {e}")

    def resume_shift(self, user_id):
        """استئناف الشفت"""
        try:
            with sqlite3.connect(DB_PATH) as db:
                cursor = db.execute("""
                    SELECT id FROM shifts 
                    WHERE admin_id=? AND is_active=1 AND is_paused=1
                    ORDER BY id DESC LIMIT 1
                """, (user_id,))
                row = cursor.fetchone()

                if row:
                    # نعيد تعيين وقت بداية الجلسة (shift_start_time)
                    # ولا نلمس وقت بداية الشفت الأصلي (start) لكي لا يتغير في الداشبورد
                    now_iso = datetime.now().isoformat()
                    db.execute("""
                        UPDATE shifts 
                        SET is_paused=0, status='نشط', shift_start_time=? 
                        WHERE id=?
                    """, (now_iso, row[0]))
                    db.commit()
                    print(f"[VoiceService] Shift RESUMED for {user_id}")
        except Exception as e:
            print(f"[VoiceService] Error resuming: {e}")

voice_service = VoiceService()