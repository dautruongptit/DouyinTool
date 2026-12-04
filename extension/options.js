const $ = (id) => document.getElementById(id);
const DEFAULTS = { server: "", token: "", translator: "google", wait: true };
const say = (text) => { $("msg").textContent = text; };

(async () => {
  const s = await chrome.storage.local.get(DEFAULTS);
  if (!s.server) {
    try { s.server = (await (await fetch("server.json")).json()).server || ""; } catch (e) { /* để trống */ }
  }
  $("server").value = s.server;
  $("token").value = s.token;
  $("translator").value = s.translator;
  $("wait").checked = s.wait;
})();

$("save").onclick = async () => {
  let url;
  try {
    url = new URL($("server").value.trim());
    if (!/^https?:$/.test(url.protocol)) throw new Error("giao thức");
  } catch (e) {
    return say("Địa chỉ máy chủ chưa đúng (dạng https://ten-mien-cua-ban).");
  }
  // xin quyền gọi tới máy chủ: phải xin NGAY trong lúc bấm nút
  if (!(await chrome.permissions.request({ origins: [`${url.protocol}//${url.hostname}/*`] }))) {
    return say("Bạn chưa cho phép extension gọi tới máy chủ này.");
  }
  await chrome.storage.local.set({ server: url.origin, token: $("token").value.trim(),
                                   translator: $("translator").value, wait: $("wait").checked });
  say("Đã lưu. Đang kiểm tra kết nối...");
  const r = await chrome.runtime.sendMessage({ type: "ping" });
  if (!r.ok) return say(r.error);
  const claude = !r.data.claude && $("translator").value === "claude" ? " Máy chủ chưa có API key Claude: chọn Google." : "";
  say(`Kết nối được. Máy chủ bản ${r.data.version}.${claude}`);
};
