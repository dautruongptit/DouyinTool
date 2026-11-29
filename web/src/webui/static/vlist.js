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

function whenText(t) {
  const d = new Date(t * 1000), two = (n) => String(n).padStart(2, "0");
  return two(d.getDate()) + "/" + two(d.getMonth() + 1) + " " + two(d.getHours()) + ":" + two(d.getMinutes());
}
