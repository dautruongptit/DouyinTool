"use strict";
// Nút chuông (#b_notify) bật/tắt thông báo đẩy khi Em bé có video mới. Dùng cho cả trang khách và trang quản trị.
(() => {
  const button = document.getElementById("b_notify");
  if (!button) return;
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const iconOnly = button.hasAttribute("data-icon");

  function paint(on) {
    button.textContent = iconOnly ? (on ? "🔔" : "🔕") : (on ? "🔔 Đang báo" : "🔕 Thông báo");
    button.setAttribute("aria-pressed", String(on));
    button.classList.toggle("on", on);
  }

  async function send(path, body) {
    const r = await fetch(path, body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || ("Lỗi " + r.status));
    return data;
  }

  async function current() {
    const reg = await navigator.serviceWorker.getRegistration("/");
    return reg ? reg.pushManager.getSubscription() : null;
  }

  function keyBytes(base64) {
    const raw = atob((base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  }

  button.onclick = async () => {
    if (!supported) {
      alert("Trình duyệt này chưa nhận được thông báo.\n\niPhone: thêm trang vào màn hình chính (iOS 16.4 trở lên), " +
        "rồi mở từ biểu tượng và bấm lại nút này.");
      return;
    }
    button.disabled = true;
    try {
      const old = await current();
      if (old) {                                   // đang bật -> tắt
        await send("/api/push/unsubscribe", { endpoint: old.endpoint });
        await old.unsubscribe();
        paint(false);
        alert("Đã tắt thông báo trên thiết bị này.");
        return;
      }
      if ((await Notification.requestPermission()) !== "granted") {
        alert("Bạn chưa cho phép thông báo. Mở cài đặt trang trong trình duyệt để bật lại.");
        return;
      }
      await navigator.serviceWorker.register("/sw.js");
      const reg = await navigator.serviceWorker.ready;
      const key = (await send("/api/push/key")).key;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
      const d = await send("/api/push/subscribe", { subscription: sub.toJSON() });
      paint(true);
      if (!d.sent) alert("Đã đăng ký nhưng chưa gửi thử được. Thử lại sau.");
    } catch (e) {
      alert("Không bật được thông báo: " + e.message);
    } finally {
      button.disabled = false;
    }
  };

  paint(false);
  if (supported) current().then((s) => paint(!!s)).catch(() => {});
})();
