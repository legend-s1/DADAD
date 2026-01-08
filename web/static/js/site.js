document.addEventListener("DOMContentLoaded", () => {
  // Sidebar toggle
  const btn = document.querySelector(".toggle-btn");
  const sidebar = document.getElementById("sidebar");
  if (btn && sidebar) {
    btn.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  /* ---------------- Settings dropdown ---------------- */
  const settings = document.getElementById("settings");
  if (settings) {
    const icon = settings.querySelector(".settings-icon");
    const toggle = () => settings.classList.toggle("open");
    if(icon){ icon.addEventListener("click", toggle); }
    settings.addEventListener("click", (e)=>{
      if(e.target===settings){ toggle(); }
    });
    // Close on outside click
    document.addEventListener("click", (e) => {
      if (!settings.contains(e.target)) {
        settings.classList.remove("open");
      }
    });
  }

  /* ---------------- Modal Helper ---------------- */
  // Create modal element once
  const modal = document.createElement("div");
  modal.id = "modal";
  modal.className = "modal";
  modal.innerHTML = '<div class="modal-dialog"></div>';
  document.body.appendChild(modal);
  const dialog = modal.querySelector(".modal-dialog");

  const openModal = (html) => {
    dialog.innerHTML = html;
    modal.classList.add("open");
  };
  const closeModal = () => modal.classList.remove("open");

  // Close when clicking outside the dialog
  modal.addEventListener("click", (e) => {
    if (e.target === modal) {
      closeModal();
    }
  });

  /* ---------------- Actions: delete / edit shift ---------------- */
  document.body.addEventListener("click", async (e) => {
    // Delete
    if (e.target.classList.contains("del")) {
      const id = e.target.dataset.id;
      openModal(`
        <h3 style="margin-top:0">تأكيد الحذف</h3>
        <p>هل أنت متأكد من حذف هذا الشِفت؟</p>
        <div style="text-align:center;margin-top:1rem">
          <button id="confirmDel" class="primary-btn" style="background:#c0392b">حذف</button>
          <button id="cancelDel" class="primary-btn" style="background:gray">إلغاء</button>
        </div>
      `);

      dialog.querySelector("#cancelDel").addEventListener("click", closeModal);
      dialog.querySelector("#confirmDel").addEventListener("click", async () => {
        try {
          const res = await fetch(`/api/shift/${id}`, {
            method: "DELETE",
            credentials: "same-origin",
          });
          if (res.ok) {
            location.reload();
          } else {
            dialog.insertAdjacentHTML("beforeend", '<p class="msg" style="color:red">تعذّر الحذف</p>');
          }
        } catch (_) {
          dialog.insertAdjacentHTML("beforeend", '<p class="msg" style="color:red">خطأ بالشبكة</p>');
        }
      });
    }

    // Edit
    if (e.target.classList.contains("edit")) {
      const id = e.target.dataset.id;
      const row = e.target.closest("tr");
      const startVal = row.children[1].textContent.trim();
      const endVal = row.children[2].textContent.trim();
      const statusVal = row.children[3].textContent.trim();

      openModal(`
        <h3 style="margin-top:0">تعديل الشِفت</h3>
        <form id="editForm">
          <div class="form-group">
            <label>وقت البداية</label>
            <input type="time" name="start" value="${startVal}" required>
          </div>
          <div class="form-group">
            <label>وقت النهاية</label>
            <input type="time" name="end" value="${endVal}" required>
          </div>
          <div class="form-group">
            <label>الحالة</label>
            <select name="status">
              <option value="مجدول">مجدول</option>
              <option value="قيد_التنفيذ">قيد التنفيذ</option>
              <option value="منتهي">منتهي</option>
            </select>
          </div>
          <div style="text-align:center;margin-top:1rem">
            <button type="submit" class="primary-btn">حفظ</button>
            <button type="button" id="cancelEdit" class="primary-btn" style="background:gray">إلغاء</button>
          </div>
        </form>
      `);

      const form = dialog.querySelector("#editForm");
      form.status.value = statusVal;
      dialog.querySelector("#cancelEdit").addEventListener("click", closeModal);

      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const data = {
          start: form.start.value,
          end: form.end.value,
          status: form.status.value,
        };
        try {
          const res = await fetch(`/api/shift/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify(data),
          });
          if (res.ok) {
            location.reload();
          } else {
            dialog.insertAdjacentHTML("beforeend", '<p class="msg" style="color:red">تعذّر الحفظ</p>');
          }
        } catch (_) {
          dialog.insertAdjacentHTML("beforeend", '<p class="msg" style="color:red">خطأ بالشبكة</p>');
        }
      });
    }
  });
});