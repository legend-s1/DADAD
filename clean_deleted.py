import sqlite3

# هذا السكربت يحذف أي شيفت حالته "مجدول" لتبدأ من جديد بنظافة
def clean_database():
    conn = sqlite3.connect('shifts1.db')
    cursor = conn.cursor()
    
    # حذف الشفتات المجدولة القديمة التي تسبب لغطاً
    cursor.execute("DELETE FROM shifts WHERE status = 'مجدول'")
    deleted_count = cursor.rowcount
    
    conn.commit()
    conn.close()
    print(f"تم حذف {deleted_count} شيفت مجدول (وهمي).")

if __name__ == "__main__":
    clean_database()