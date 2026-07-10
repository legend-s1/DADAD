import sqlite3
import os
import sys

# ---------------------------------------------------------
# تحديد مسار قاعدة البيانات بدقة
# بما أن هذا الملف داخل web/services، نحتاج للرجوع خطوتين للوراء للوصول للمجلد الرئيسي
# ---------------------------------------------------------
current_dir = os.path.dirname(os.path.abspath(__file__))
# الرجوع من services -> web -> المجلد الرئيسي (LEGEND-shift)
project_root = os.path.abspath(os.path.join(current_dir, "../../"))
db_path = os.path.join(project_root, 'shifts1.db')

def list_and_delete():
    # التحقق من وجود قاعدة البيانات
    if not os.path.exists(db_path):
        print(f"\n❌ خطأ: ملف قاعدة البيانات غير موجود في المسار المتوقع:")
        print(f"   {db_path}")
        return

    print(f"✅ تم الاتصال بقاعدة البيانات: {os.path.basename(db_path)}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    while True:
        print("\n" + "="*80)
        print("📋 أداة إدارة الشفتات اليدوية (Advanced Shift Manager)")
        print("="*80)
        
        # جلب جميع الشفتات
        cursor.execute("SELECT id, admin_name, start, end, status, is_active FROM shifts ORDER BY id DESC")
        rows = cursor.fetchall()

        if not rows:
            print("✅ قاعدة البيانات فارغة تماماً. لا يوجد شفتات.")
            break

        # تنسيق وعرض الجدول
        print(f"{'ID':<6} | {'Name':<20} | {'Status':<10} | {'Active':<8} | {'Start Time'}")
        print("-" * 80)
        
        for row in rows:
            active_mark = "🟢 ON" if row["is_active"] else "⚫ OFF"
            # معالجة النصوص لتجنب الأخطاء إذا كانت فارغة
            r_id = row['id']
            r_name = row['admin_name'] or "Unknown"
            r_status = row['status'] or "---"
            r_start = row['start'] or "---"
            
            print(f"{r_id:<6} | {r_name:<20} | {r_status:<10} | {active_mark:<8} | {r_start}")

        print("-" * 80)
        print("خيارات التحكم:")
        print("  [رقم ID] : لحذف شيفت محدد (مثلاً اكتب 55 ثم اضغط Enter)")
        print("  all      : لحذف جميع الشفتات (تصفير كامل)")
        print("  fix      : لإصلاح الشفتات العالقة (تحويل النشط إلى مكتمل)")
        print("  exit     : للخروج")
        
        choice = input("\n👉 أدخل اختيارك: ").strip().lower()

        if choice in ['exit', 'quit', '']:
            print("👋 تم الخروج.")
            break
        
        elif choice == 'all':
            confirm = input("⚠️ تحذير: سيتم حذف كل السجلات! هل أنت متأكد؟ (y/n): ")
            if confirm.lower() == 'y':
                cursor.execute("DELETE FROM shifts")
                conn.commit()
                print("🗑️ تم حذف جميع الشفتات بنجاح.")
            continue

        elif choice == 'fix':
            # خيار إضافي مفيد لإصلاح الشفتات المعلقة دون حذفها
            cursor.execute("UPDATE shifts SET is_active=0, status='مكتمل' WHERE is_active=1")
            changes = cursor.rowcount
            conn.commit()
            print(f"🔧 تم إصلاح وإغلاق {changes} شيفت عالق.")
            continue

        try:
            shift_id = int(choice)
            # التأكد من وجوده قبل الحذف
            cursor.execute("SELECT id FROM shifts WHERE id=?", (shift_id,))
            if cursor.fetchone():
                cursor.execute("DELETE FROM shifts WHERE id=?", (shift_id,))
                conn.commit()
                print(f"✅ تم حذف الشيفت رقم [{shift_id}] بنجاح.")
            else:
                print(f"❌ خطأ: الشيفت رقم {shift_id} غير موجود.")
        except ValueError:
            print("❌ إدخال غير صحيح، الرجاء إدخال رقم ID أو أمر معروف.")

    conn.close()

if __name__ == "__main__":
    list_and_delete()