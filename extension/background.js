// Cầu nối giữa trang Douyin và máy chủ Douyin Tool.
// Mọi yêu cầu ra mạng đi từ đây, nên mã truy cập không bao giờ nằm trong trang web.
const DEFAULTS = { server: "", token: "", translator: "google", wait: true };

async function packagedServer() {              // bản .zip tải từ web đã điền sẵn địa chỉ máy chủ
  try {
    return (await (await fetch(chrome.runtime.getURL("server.json"))).json()).server || "";
  } catch (e) {
    return "";
  }
}

async function settings() {
  const s = await chrome.storage.local.get(DEFAULTS);
  s.server = (s.server || await packagedServer()).replace(/\/+$/, "");
  return s;
}

async function api(path, body) {
  const s = await settings();
  if (!s.server || !s.token) {
    return { ok: false, setup: true, error: "Chưa cài đặt: điền địa chỉ máy chủ và mã truy cập." };
  }
  let r;
  try {
    r = await fetch(s.server + path, {
      method: body ? "POST" : "GET", credentials: "omit", cache: "no-store",
      headers: { "X-DT-Token": s.token, ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    return { ok: false, error: "Không kết nối được máy chủ " + s.server };
  }
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) return { ok: false, status: r.status, error: (data && data.error) || `Máy chủ trả lỗi ${r.status}` };
  return { ok: true, data };
}

const HANDLERS = {
  settings: async () => { const s = await settings(); return { wait: s.wait }; },
  start: async (m) => api("/api/ext/sub", { link: m.link, translator: (await settings()).translator }),
  state: (m) => api(`/api/ext/sub?id=${encodeURIComponent(m.id)}&since=${m.since | 0}`),
  stop: (m) => api("/api/ext/stop", { id: m.id }),
  ping: () => api("/api/ext/ping"),
  options: async () => { await chrome.runtime.openOptionsPage(); return { ok: true }; },
};

chrome.runtime.onMessage.addListener((m, sender, reply) => {
  const run = HANDLERS[m && m.type];
  if (!run) return false;
  Promise.resolve(run(m)).then(reply, (e) => reply({ ok: false, error: String(e) }));
  return true;                                 // trả lời sau
});

chrome.action.onClicked.addListener(() => chrome.runtime.openOptionsPage());
