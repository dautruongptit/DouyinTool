"use strict";
// Dùng chung cho tab 1b và trang xem video: tìm kiếm, ngày tải.
// bỏ dấu tiếng Việt + chữ thường để tìm "em be" ra "Em bé"
function plain(s) {
  return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();
}

// lọc theo từ khoá: khớp đúng STT, hoặc mọi từ đều có trong tên / ngày tải
function matchVideo(v, query) {
  const q = plain(query).trim();
  if (!q) return true;
  if (/^#?\d{1,4}$/.test(q)) return String(v.stt) === q.replace("#", "");   // gõ số ngắn = tìm đúng STT
  const hay = plain(v.name + " " + (v.title || "") + " " + whenText(v.time));
  return q.split(/\s+/).every((w) => hay.includes(w));
}

// "20261123_7711279812396410993_预制专属圣诞树.mp4" -> "预制专属圣诞树"
function niceTitle(name) {
  const t = (name || "").replace(/\.[a-z0-9]+$/i, "").replace(/^\d{8}_\d{10,}_?/, "").trim();
  return t || (name || "").replace(/\.[a-z0-9]+$/i, "");
}

// tiêu đề để hiển thị: bản tiếng Việt đã dịch, không có thì tên file gọn
function showTitle(v) {
  return v.title || niceTitle(v.name);
}

// nút chỉ có biểu tượng: bấm là chép tiêu đề, biểu tượng đổi thành dấu tích một lúc
const COPY_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 2h11a2 2 0 0 1 2 2v13h-2V4H8zM4 6h11a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zm0 2v12h11V8z"/></svg>';
const DONE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 16.2L4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/></svg>';

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    const box = document.createElement("textarea");
    box.value = text;
    document.body.appendChild(box);
    box.select();
    const ok = document.execCommand("copy");
    box.remove();
    return ok;
  }
}

function setupCopy(button, text) {
  button.type = "button";
  button.title = "Sao chép tiêu đề";
  button.setAttribute("aria-label", "Sao chép tiêu đề");
  button.innerHTML = COPY_ICON;
  button.onclick = async (e) => {
    e.stopPropagation();                      // không mở video khi chỉ muốn chép
    if (!(await copyText(text))) return;
    button.innerHTML = DONE_ICON;
    setTimeout(() => { button.innerHTML = COPY_ICON; }, 1500);
  };
}

// ---- thư mục phải đóng watermark khi tải: bấm nút -> máy chủ chuẩn bị -> tự tải (khớp store.WATERMARK_FOLDERS) ----
const MARKED_FOLDERS = ["HoatHinh", "Video TH97"];
const needsMark = (rel) => MARKED_FOLDERS.includes((rel || "").split("/")[0]);
const SAVE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 4h2v9l3.5-3.5 1.4 1.4L12 16.8l-5.9-5.9 1.4-1.4L11 13zM5 18h14v2H5z"/></svg>';

function clickLink(href) {
  const a = document.createElement("a");
  a.href = href;
  a.download = "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

const preparing = new Set();

const DEFAULT_MARK = "@TH97";

// hộp hỏi trước khi tải: điền chữ watermark, tải không chữ, hoặc hủy. Trả chữ (""= không watermark) hoặc null (hủy)
function askMark() {
  return new Promise((done) => {
    const back = document.createElement("div");
    back.className = "wm-back";
    back.innerHTML = '<form class="wm-box" role="dialog" aria-modal="true" aria-label="Tải video">' +
      '<label>Chữ watermark<input class="wm-text" type="text" maxlength="40" autocomplete="off"></label>' +
      '<button type="submit" class="primary">Tải kèm watermark</button>' +
      '<button type="button" class="wm-none">Tải không watermark</button>' +
      '<button type="button" class="wm-cancel">Hủy</button></form>';
    const input = back.querySelector(".wm-text");
    let last = DEFAULT_MARK;
    try { last = localStorage.getItem("wm_text") || DEFAULT_MARK; } catch (e) {}
    input.value = last;
    const close = (value) => { back.remove(); done(value); };
    back.querySelector("form").onsubmit = (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (text) { try { localStorage.setItem("wm_text", text); } catch (err) {} }
      close(text);                                     // ô trống = không watermark
    };
    back.querySelector(".wm-none").onclick = () => close("");
    back.querySelector(".wm-cancel").onclick = () => close(null);
    back.onclick = (e) => { e.stopPropagation(); if (e.target === back) close(null); };
    back.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(null); } };
    (document.fullscreenElement || document.body).appendChild(back);   // đang toàn màn hình vẫn thấy
    input.focus();
    input.select();
  });
}

// button: nút vừa bấm, hiện % trong lúc chờ
async function downloadMarked(rel, button) {
  if (preparing.has(rel)) return;
  const text = await askMark();
  if (text === null) return;
  let q = "rel=" + encodeURIComponent(rel);
  if (!text) { clickLink("/api/download?" + q); return; }
  q += "&text=" + encodeURIComponent(text);
  preparing.add(rel);
  const icon = button.innerHTML;
  const show = (label) => { button.innerHTML = '<span class="wm-pct">' + label + "</span>"; };
  try {
    for (;;) {
      const r = await fetch("/api/wm?" + q);
      if (!r.ok) throw new Error("Lỗi " + r.status);
      const s = await r.json();
      if (s.state === "ready") break;
      if (s.state === "error") throw new Error("Máy chủ không chèn được watermark cho video này.");
      if (s.state === "busy") throw new Error("Máy chủ đang bận hoặc bạn yêu cầu quá nhiều, thử lại sau.");
      show(s.state === "queued" ? "…" : s.pct + "%");
      await new Promise((ok) => setTimeout(ok, 1500));
    }
    clickLink("/api/download?" + q);   // iPhone chặn tự tải thì bấm lại nút và chọn như cũ: lần này tải ngay
  } catch (e) {
    alert("Không tải được: " + e.message);
  } finally {
    preparing.delete(rel);
    button.innerHTML = icon;
  }
}

function whenText(t) {
  const d = new Date(t * 1000), two = (n) => String(n).padStart(2, "0");
  return two(d.getDate()) + "/" + two(d.getMonth() + 1) + " " + two(d.getHours()) + ":" + two(d.getMinutes());
}
