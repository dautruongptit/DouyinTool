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
  const hay = plain(v.name + " " + whenText(v.time));
  return q.split(/\s+/).every((w) => hay.includes(w));
}

// "20261123_7711279812396410993_预制专属圣诞树.mp4" -> "预制专属圣诞树"
function niceTitle(name) {
  const t = (name || "").replace(/\.[a-z0-9]+$/i, "").replace(/^\d{8}_\d{10,}_?/, "").trim();
  return t || (name || "").replace(/\.[a-z0-9]+$/i, "");
}

function whenText(t) {
  const d = new Date(t * 1000), two = (n) => String(n).padStart(2, "0");
  return two(d.getDate()) + "/" + two(d.getMonth() + 1) + " " + two(d.getHours()) + ":" + two(d.getMinutes());
}
