"use strict";

// ---------- tiện ích ----------
const $ = (id) => document.getElementById(id);
const logEl = $("log");

function appendLogs(lines) {
  if (!lines || !lines.length) return;
  logEl.textContent += (logEl.textContent ? "\n" : "") + lines.join("\n");
  logEl.scrollTop = logEl.scrollHeight;
}

async function api(path, opts) {
  const r = await fetch(path, Object.assign({ headers: { "Content-Type": "application/json" } }, opts));
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (r.status === 401) location.replace("/login");      // phiên hết hạn
  if (!r.ok) throw new Error(data.error || ("Lỗi " + r.status));
  return data;
}
const post = (p, body) => api(p, { method: "POST", body: JSON.stringify(body || {}) });
const get = (p) => api(p, { method: "GET" });

function toast(msg) { appendLogs([">>> " + msg]); markLogError(true); }

// ---------- ẩn / hiện nhật ký (mặc định ẩn) ----------
let logHasError = false;

function paintLogButton() {
  const shown = !logEl.classList.contains("hidden");
  const b = $("b_log");
  b.textContent = shown ? "Ẩn nhật ký" : (logHasError ? "Hiện nhật ký (có thông báo)" : "Hiện nhật ký");
  b.setAttribute("aria-expanded", String(shown));
  b.classList.toggle("alert", logHasError && !shown);   // đang ẩn mà có lỗi thì tô đỏ cho khỏi bỏ sót
}

function markLogError(v) {
  logHasError = v && logEl.classList.contains("hidden");
  paintLogButton();
}

$("b_log").onclick = () => {
  logEl.classList.toggle("hidden");
  if (!logEl.classList.contains("hidden")) { logHasError = false; logEl.scrollTop = logEl.scrollHeight; }
  paintLogButton();
};

// chuyển tab thì dọn nhật ký + thanh tiến độ (đang có việc chạy thì giữ nguyên để còn theo dõi)
function cleanLog() {
  if (state.lastBusy || state.uploading) return;
  logEl.textContent = "";
  logHasError = false;
  state.cleared = true;
  $("bar_fill").style.width = "0%";
  $("pct").textContent = "0%";
  paintLogButton();
}

// ---------- tabs ----------
document.querySelectorAll(".tab").forEach((t) => {
  t.onclick = () => {
    if (!t.classList.contains("active")) {
      cleanLog();
      document.querySelectorAll("video").forEach((v) => v.pause());   // rời tab thì dừng video
      const inner = $("f_viewer").contentDocument;                     // kể cả video trong tab 5
      if (inner) inner.querySelectorAll("video").forEach((v) => v.pause());
    }
    document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((x) => x.classList.remove("active"));
    t.classList.add("active");
    $(t.dataset.tab).classList.add("active");
    $("cur_tab").textContent = t.textContent;
    placeFooter();
    if (t.dataset.tab === "t5") {                    // chỉ nạp khi mở tab; mở lại thì cập nhật danh sách mới
      const f = $("f_viewer");
      if (!f.getAttribute("src")) f.src = f.dataset.src;
      else if (f.contentWindow.refreshList) f.contentWindow.refreshList();
    }
    setMenu(false);                 // điện thoại: chọn xong thì đóng menu
  };
});

// ---------- tab 1b (màn rộng): tiến độ + nhật ký nằm dưới phần tải ở nửa trái, khung video chiếm cả nửa phải ----------
const footerEl = document.querySelector("footer");
const footerHome = { parent: footerEl.parentNode, next: footerEl.nextSibling };
const wideScreen = window.matchMedia("(min-width: 761px)");

function placeFooter() {
  const inLeft = wideScreen.matches && $("t1b").classList.contains("active");
  const left = document.querySelector("#t1b .split-left");
  if (inLeft && footerEl.parentNode !== left) left.appendChild(footerEl);
  else if (!inLeft && footerEl.parentNode !== footerHome.parent) footerHome.parent.insertBefore(footerEl, footerHome.next);
}
wideScreen.addEventListener("change", placeFooter);
placeFooter();

// ---------- menu trên điện thoại (màn hẹp: các tab nằm trong ngăn kéo bên trái) ----------
function setMenu(open) {
  $("tabs").classList.toggle("open", open);
  $("menu_back").classList.toggle("open", open);
  $("b_menu").setAttribute("aria-expanded", String(open));
  $("b_menu").setAttribute("aria-label", open ? "Đóng menu" : "Mở menu");
}
$("b_menu").onclick = () => setMenu(!$("tabs").classList.contains("open"));
$("menu_back").onclick = () => setMenu(false);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") setMenu(false); });
$("cur_tab").textContent = document.querySelector(".tab.active").textContent;

// ---------- poll job ----------
const ACTION_BTNS = ["b_list", "b_login", "b_download", "b_dry", "b_render", "w_genlogo", "b_single", "b_links", "b_chan", "b_vsub", "v6_detect", "v6_zh", "v6_card_find"];
let state = { cursor: 0, kind: null, lastBusy: false };

function setBusy(b) {
  ACTION_BTNS.forEach((id) => { if ($(id)) $(id).disabled = b || !!state.uploading || (id === "b_links" && !!state.sending); });
  $("b_stop").disabled = !b;
  if (!b) refreshDownloadBtn();
}

async function poll() {
  let j;
  try { j = await get("/api/job?since=" + state.cursor); }
  catch (e) { setTimeout(poll, 1500); return; }

  appendLogs(j.logs);
  if (typeof j.log_cursor === "number") state.cursor = j.log_cursor;
  const busy = !!j.busy;
  if (busy) state.cleared = false;
  const pct = state.cleared ? 0 : (j.progress || 0);     // đã dọn thì không vẽ lại tiến độ của việc cũ
  $("bar_fill").style.width = pct + "%";
  $("pct").textContent = pct + "%";
  if (state.lastBusy && !busy && j.status === "error") markLogError(true);
  setBusy(busy);
  $("b_stop").textContent = busy ? "Dừng (" + (j.progress || 0) + "%)" : "Dừng";

  // cần đăng nhập?
  $("login_banner").classList.toggle("hidden", j.status !== "needs_login");

  // vừa kết thúc?
  if (state.lastBusy && !busy) onFinish(j.status, j.result);
  state.lastBusy = busy;

  setTimeout(poll, 1000);
}

function onFinish(status, result) {
  if (state.kind === "chan") {
    if (status === "done" && result) { $("l_result").textContent = result.message; showChannels(result.channels); }
    else $("l_result").textContent = "Chưa xem được, bấm “Hiện nhật ký” để xem lý do.";
  }
  if (state.kind === "links") {
    const box = $("l_result");
    if (status === "done" && result) showChannels(result.channels);
    if (status === "done" && result && result.temp) {
      saveTemp(result, "l_result");                 // "Chỉ tải về máy": lưu về máy này, không có gì trên server
    } else if (status === "done" && result) {
      box.innerHTML = escapeHtml(result.message) + (result.files || []).map((f) =>
        '<br><a href="/api/download?rel=' + encodeURIComponent(f) + '">Tải về máy: ' +
        escapeHtml(f.split("/").pop()) + "</a>").join("");
      loadFolders().catch(() => {});
      const first = (result.files || [])[0];
      loadPlayerList(first).catch(() => {});      // hiện luôn video vừa tải ở khung bên phải
    } else {
      box.textContent = "Chưa tải được, bấm “Hiện nhật ký” để xem lý do.";
    }
  }
  if (state.kind === "single" && status === "done" && result && result.temp) saveTemp(result);
  if (state.kind === "single" && status !== "done") $("u_result").textContent = "Chưa xử lý được, bấm “Hiện nhật ký” để xem lý do.";
  if (state.kind === "single" && status === "done" && result && result.download) {
    $("u_result").innerHTML = 'Xong. <a href="/api/download?rel=' + encodeURIComponent(result.download) +
      '">Tải video về máy</a>';
  }
  if (state.kind === "vdetect" && status === "done" && result && result.region) {
    $("v6_top").value = result.region.top;
    $("v6_height").value = result.region.height;
    v6FitSize();
    $("v6_result").textContent = "Đã điền vị trí chữ Trung. Bấm “Xem thử” để kiểm tra.";
  }
  if (state.kind === "vsub" && status === "done" && result && result.files) {
    $("v6_result").innerHTML = escapeHtml(result.message).replace(/\n/g, "<br>") + result.files.map((f) =>
      '<br><a href="/api/download?rel=' + encodeURIComponent(f) + '">Tải về máy: ' + escapeHtml(f.split("/").pop()) + "</a>").join("");
    loadFolders().catch(() => {});
  }
  if ((state.kind === "vdetect" || state.kind === "vsub") && status !== "done") {
    $("v6_result").textContent = "Chưa xong, bấm “Hiện nhật ký” để xem lý do.";
  }
  if (state.kind === "vcard") {
    if (status === "done" && result && result.card) {
      v6CardFound = result.card;
      $("v6_card_from").value = result.card.start;
      $("v6_card_to").value = result.card.end;
      v6CardSay("Thẻ chữ Trung hiện từ giây " + result.card.start + " đến giây " + result.card.end +
        ". Hình bên dưới là thẻ vừa tìm thấy" + (v6Card ? "." : "; chọn ảnh thay thế ở ô phía trên."));
      if (result.frame) { $("v6_card_img").src = result.frame; $("v6_card_img").classList.remove("hidden"); }
    } else {
      v6CardSay(status === "stopped" ? "Đã dừng." : "Không dò được, bấm “Hiện nhật ký” để xem lý do. Có thể điền số giây bằng tay.");
    }
  }
  if (state.kind === "vzh") {
    if (status === "done" && result) v6ShowZh(result, result.message);
    else v6ZhSay(status === "stopped" ? "Đã dừng, chưa tạo file phụ đề mới." : "Chưa tạo xong, bấm “Hiện nhật ký” để xem lý do.");
  }
  if (state.kind === "list" && status === "done") loadVideos();
  if (state.kind === "download" && status === "done") loadVideos();
  if (state.kind === "compose" && status === "done" && result && result.download) {
    $("c_result").innerHTML = 'Xong. <a href="/api/download?rel=' + encodeURIComponent(result.download) +
      '">Tải file về máy</a>';
  }
  state.kind = null;
}

$("b_stop").onclick = () => post("/api/job/stop").catch((e) => toast(e.message));
$("b_continue").onclick = () => post("/api/job/continue").catch((e) => toast(e.message));

// ================= TAB 1: Douyin =================
let videos = [];
const selected = new Set();

$("b_list").onclick = async () => {
  try {
    $("d_status").textContent = "Đang lấy danh sách video...";
    state.kind = "list";
    await post("/api/douyin/list", {
      url: $("d_url").value.trim(),
      folder: $("d_folder").value.trim(),
      limit: parseInt($("d_limit").value || "0", 10),
      by_channel: $("d_bych").checked,
    });
  } catch (e) { state.kind = null; toast(e.message); $("d_status").textContent = "Lỗi: " + e.message; }
};

$("b_login").onclick = async () => {
  try { state.kind = "login"; await post("/api/douyin/login"); }
  catch (e) { state.kind = null; toast(e.message); }
};

async function loadVideos() {
  const d = await get("/api/douyin/videos");
  videos = d.items || [];
  selected.clear();
  const tb = $("d_table").querySelector("tbody");
  tb.innerHTML = "";
  videos.forEach((v) => {
    const tr = document.createElement("tr");
    if (v.downloaded) tr.classList.add("done");
    tr.innerHTML =
      '<td class="w-chk"><input type="checkbox" data-id="' + v.id + '"></td>' +
      "<td>" + v.n + "</td><td>" + v.date + "</td>" +
      '<td class="' + (v.downloaded ? "state-done" : "") + '">' + (v.downloaded ? "Đã tải" : "") + "</td>" +
      "<td>" + escapeHtml(v.desc) + "</td>";
    const cb = tr.querySelector("input");
    if (!v.downloaded) { cb.checked = true; selected.add(v.id); }
    cb.onchange = () => { cb.checked ? selected.add(v.id) : selected.delete(v.id); refreshDownloadBtn(); };
    tb.appendChild(tr);
  });
  const tot = d.total ? "/" + d.total : "";
  const missing = d.total ? d.total - videos.length : 0;
  $("d_status").textContent = "Đã lấy " + videos.length + tot + " video" +
    (missing > 0 ? " (CÒN THIẾU " + missing + ")" : "") +
    (d.folder ? "  •  thư mục: " + d.folder : "") + ".  Tích chọn rồi bấm “Tải video đã chọn”.";
  refreshDownloadBtn();
}

function refreshDownloadBtn() {
  const b = $("b_download");
  if (b) b.disabled = state.lastBusy || selected.size === 0;
}

function setAll(val, onlyNew) {
  $("d_table").querySelectorAll("tbody input[type=checkbox]").forEach((cb, i) => {
    const v = videos[i];
    const want = onlyNew ? !v.downloaded : val;
    cb.checked = want;
    want ? selected.add(v.id) : selected.delete(v.id);
  });
  refreshDownloadBtn();
}
$("d_all").onchange = () => setAll($("d_all").checked, false);
$("d_check_all").onclick = () => setAll(true, false);
$("d_uncheck_all").onclick = () => setAll(false, false);
$("d_check_new").onclick = () => setAll(true, true);

$("b_download").onclick = async () => {
  try {
    state.kind = "download";
    await post("/api/douyin/download", { ids: Array.from(selected), by_channel: $("d_bych").checked, mute: $("d_mute").checked });
  } catch (e) { state.kind = null; toast(e.message); }
};

// ---------- TAB 1b: video lẻ từ link ----------
const DEVICE_ONLY = "__device__";       // khớp main.DEVICE_ONLY: chỉ tải về máy này, không lưu trên server
// kênh đăng video của các link ở tab 1b; null = xoá khung. Tên kênh là chữ từ Douyin nên chỉ gán bằng textContent
function showChannels(list) {
  const box = $("l_chan");
  box.textContent = "";
  if (!list) return;
  const make = (parent, tag, text, cls) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (cls) el.className = cls;
    parent.appendChild(el);
    return el;
  };
  if (!list.length) make(box, "div", "Không lấy được tên kênh (Douyin không trả đủ dữ liệu cho video này).", "muted");
  list.forEach((c) => {
    const card = make(box, "div", "", "chan");
    make(card, "b", c.name);
    make(card, "div", "ID kênh: " + (c.id || "?") + " • Username: " + (c.username || "?") + " • " + c.count + " video trong các link đã dán", "muted");
    if (!c.url) return;
    const a = make(card, "a", c.url);
    a.href = c.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    const row = make(card, "div", "", "btns");
    const all = make(row, "button", "Tải cả kênh này", "primary small");
    all.type = "button";
    all.onclick = () => {
      $("d_url").value = c.url;
      const where = $("l_folder").value;                  // cùng thư mục thì tab 1 dùng lại đúng thư mục kênh
      $("d_folder").value = where === DEVICE_ONLY ? "" : where;
      document.querySelector('.tab[data-tab="t1"]').click();
      toast("Đã điền link kênh " + c.name + " vào tab 1. Bấm “1. Lấy danh sách video” (chỉ tải kênh đã được tác giả đồng ý).");
    };
    const copy = make(row, "button", "Chép link kênh", "small");
    copy.type = "button";
    copy.onclick = () => (navigator.clipboard ? navigator.clipboard.writeText(c.url) : Promise.reject())
      .then(() => toast("Đã chép link kênh."))
      .catch(() => toast("Trình duyệt không cho chép, hãy nhấn giữ vào link để chép."));
  });
}

$("b_chan").onclick = async () => {
  const box = $("l_result");
  showChannels(null);
  box.textContent = "Đang gửi yêu cầu lên máy chủ...";
  try {
    await post("/api/douyin/links", { text: $("l_text").value, info_only: true });
    state.kind = "chan";
    state.lastBusy = true;
    box.textContent = "Đang xem tên kênh... xem tiến độ ở dưới.";
  } catch (e) { box.textContent = "Lỗi: " + e.message; toast(e.message); }
};

$("b_links").onclick = async () => {
  const b = $("b_links"), box = $("l_result");
  showChannels(null);
  state.sending = true;
  b.disabled = true;                                  // phản hồi ngay khi chạm, kể cả khi mạng chậm
  b.textContent = "Đang gửi...";
  box.textContent = "Đang gửi yêu cầu lên máy chủ...";
  const giveUp = new AbortController();
  const timer = setTimeout(() => giveUp.abort(), 30000);
  try {
    await api("/api/douyin/links", { method: "POST", signal: giveUp.signal, body: JSON.stringify({
      text: $("l_text").value, folder: $("l_folder").value, by_channel: $("l_bych").checked, mute: $("l_mute").checked,
    }) });
    state.kind = "links";
    state.lastBusy = true;
    box.textContent = "Đang lấy video... xem tiến độ ở dưới.";
  } catch (e) {
    const msg = e.name === "AbortError" ? "Máy chủ không trả lời sau 30 giây. Kiểm tra mạng rồi bấm lại."
      : e.name === "TypeError" ? "Không nối được tới máy chủ. Kiểm tra mạng rồi bấm lại." : e.message;
    box.textContent = "Lỗi: " + msg;
    toast(msg);
    b.disabled = state.lastBusy || !!state.uploading;
  } finally {
    clearTimeout(timer);
    state.sending = false;
    b.textContent = "Tải video";
  }
};

// nút Dán: thay toàn bộ ô link bằng thứ đang sao chép (không đọc được thì giữ chữ cũ, bôi chọn để dán tay là đè lên)
$("b_paste").onclick = async () => {
  const area = $("l_text"), note = $("l_paste_note");
  let text = "";
  try { text = (await navigator.clipboard.readText()).trim(); }
  catch (e) {
    area.focus();
    area.select();
    note.textContent = "Trình duyệt chưa cho đọc bộ nhớ tạm. Nhấn giữ vào ô link rồi chọn Dán.";
    return;
  }
  if (!text) { note.textContent = "Bộ nhớ tạm đang trống, hãy sao chép link trước."; return; }
  area.value = text;
  note.textContent = "Đã dán, chữ cũ đã được thay.";
};
$("l_text").addEventListener("input", () => { $("l_paste_note").textContent = ""; });

// ---------- khung xem video bên phải (tab 1b) ----------
let allVideos = [];          // mọi video trong thư mục, mới tải nhất đứng trước (stt = 1)
let plist = [];              // video đang hiện (sau khi lọc theo ô tìm kiếm)
let current = "";            // rel của video đang xem
const picked = new Set();    // rel các video đã tích để tải về

function playVideo(v, autoplay) {
  current = v.rel;
  const p = $("l_player");
  p.src = "/api/video?rel=" + encodeURIComponent(v.rel);
  if (autoplay) p.play().catch(() => {});
  const i = plist.findIndex((x) => x.rel === v.rel);
  $("l_now").textContent = "#" + v.stt + " — " + v.name;
  $("l_list").querySelectorAll("li").forEach((li, n) => {
    li.classList.toggle("on", n === i);
    if (n === i && autoplay && !matchMedia("(max-width: 760px)").matches) li.scrollIntoView({ block: "nearest" });
  });
  refreshPlayerButtons();
}

function refreshPlayerButtons() {
  const i = plist.findIndex((x) => x.rel === current);
  $("p_prev").disabled = i <= 0;
  $("p_next").disabled = !plist.length || i === plist.length - 1;
  ["p_back", "p_fwd", "p_replay"].forEach((id) => { $(id).disabled = !current; });
  const a = $("p_dl");                                    // nút tải: video đang mở
  if (current) a.href = "/api/download?rel=" + encodeURIComponent(current);
  else a.removeAttribute("href");
  a.classList.toggle("off", !current);
}

function step(delta) {       // -1 = video trước (phía trên), +1 = video sau (phía dưới)
  const i = plist.findIndex((x) => x.rel === current);
  const v = plist[i < 0 ? 0 : i + delta];
  if (v) playVideo(v, true);
}

function seek(sec) {
  const p = $("l_player");
  if (!current || !isFinite(p.duration)) return;
  p.currentTime = Math.min(p.duration, Math.max(0, p.currentTime + sec));
}

function stopPlayer() {
  const p = $("l_player");
  current = "";
  p.removeAttribute("src");
  p.load();
  $("l_now").textContent = "";
  refreshPlayerButtons();
}

function refreshSelection() {
  $("l_dl").disabled = picked.size === 0;
  $("l_dl").textContent = picked.size ? "Tải về " + picked.size + " video" : "Tải về đã chọn";
  $("l_all").checked = plist.length > 0 && plist.every((v) => picked.has(v.rel));
}

async function loadPlayerList(selectRel) {
  const folder = $("l_folder").value || "video_le";
  if (folder === DEVICE_ONLY) {                      // không lưu trên server nên không có danh sách để xem
    allVideos = [];
    stopPlayer();
    renderList();
    $("l_now").textContent = "Đang chọn “Chỉ tải về máy”: video không được lưu trên server. Chọn thư mục khác để xem video đã lưu.";
    return;
  }
  const d = await get("/api/videos?folder=" + encodeURIComponent(folder));
  allVideos = (d.videos || []).map((v, n) => Object.assign(v, { stt: n + 1 }));
  const have = new Set(allVideos.map((v) => v.rel));
  Array.from(picked).forEach((r) => { if (!have.has(r)) picked.delete(r); });
  if (current && !have.has(current)) stopPlayer();
  if (selectRel) $("l_search").value = "";          // vừa tải xong thì hiện lại đủ danh sách
  renderList();
  const sel = allVideos.find((v) => v.rel === selectRel);
  if (sel) playVideo(sel, false);
}

function renderList() {
  plist = allVideos.filter((v) => matchVideo(v, $("l_search").value));
  const ul = $("l_list");
  ul.innerHTML = "";
  plist.forEach((v) => {
    const li = document.createElement("li");
    li.innerHTML = '<input type="checkbox" class="pick" aria-label="Chọn video">' +
      '<b class="stt">' + v.stt + "</b>" +
      '<span title="' + escapeHtml(v.name) + '">' + escapeHtml(v.name) + "</span><small>" + whenText(v.time) + " · " + v.mb +
      ' MB</small><a class="ic dl" title="Tải về máy" aria-label="Tải về máy" href="/api/download?rel=' +
      encodeURIComponent(v.rel) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 4h2v9l3.500-3.500 1.400 1.400L12 16.800l-5.900-5.900 1.400-1.400L11 13zM5 18h14v2H5z"/></svg></a>' +
      '<button class="ic del" title="Xóa khỏi server" aria-label="Xóa khỏi server"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3h6l1 2h4v2H4V5h4zM6 9h12l-1 12H7z"/></svg></button>';
    const cb = li.querySelector(".pick");
    cb.checked = picked.has(v.rel);
    cb.onchange = () => { cb.checked ? picked.add(v.rel) : picked.delete(v.rel); refreshSelection(); };
    li.onclick = (e) => { if (!e.target.closest("a, button, input")) playVideo(v, true); };
    li.querySelector(".del").onclick = () => askDelete(v);
    ul.appendChild(li);
  });
  refreshSelection();
  document.querySelector("#t1b .split-right").classList.toggle("no-video", !allVideos.length);
  const i = plist.findIndex((v) => v.rel === current);
  if (!current && plist.length) {
    playVideo(plist[0], false);          // chọn sẵn video đầu, người dùng bấm mới phát
  } else if (i >= 0) {
    ul.children[i].classList.add("on");
    $("l_now").textContent = "#" + plist[i].stt + " — " + plist[i].name;
  } else if (!current) {
    $("l_now").textContent = allVideos.length ? "Không có video nào khớp từ khoá." : "Thư mục này chưa có video.";
  }
  refreshPlayerButtons();
}

$("l_search").oninput = renderList;

$("p_prev").onclick = () => step(-1);
$("p_next").onclick = () => step(1);
$("p_back").onclick = () => seek(-10);
$("p_fwd").onclick = () => seek(10);
$("p_replay").onclick = () => { const p = $("l_player"); p.currentTime = 0; p.play().catch(() => {}); };
$("l_player").onended = () => { if ($("p_auto").checked) step(1); };

$("l_all").onchange = () => {
  // "Chọn tất cả" áp dụng cho các video đang hiện
  plist.forEach((v) => ($("l_all").checked ? picked.add(v.rel) : picked.delete(v.rel)));
  $("l_list").querySelectorAll(".pick").forEach((cb) => { cb.checked = $("l_all").checked; });
  refreshSelection();
};

$("l_dl").onclick = async () => {
  // Tải lần lượt từng file (không nén zip, để điện thoại nhận thẳng video).
  const rels = allVideos.filter((v) => picked.has(v.rel)).map((v) => v.rel);
  $("l_dl").disabled = true;
  for (const rel of rels) {
    const a = document.createElement("a");
    a.href = "/api/download?rel=" + encodeURIComponent(rel);
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
    await new Promise((r) => setTimeout(r, 900));
  }
  toast("Đã gửi " + rels.length + " video xuống máy. Nếu chỉ thấy 1 file, bấm cho phép “tải nhiều tệp” trên trình duyệt.");
  refreshSelection();
};

// ---- xoá video: luôn hỏi lại bằng hộp xác nhận ----
let pendingDelete = null;

function askDelete(v) {
  pendingDelete = v;
  $("del_name").textContent = v.name + " (" + v.mb + " MB)";
  $("del_modal").classList.remove("hidden");
  $("del_cancel").focus();            // phím Enter mặc định là Hủy
}

function closeDelete() {
  pendingDelete = null;
  $("del_modal").classList.add("hidden");
}

$("del_cancel").onclick = closeDelete;
$("del_modal").onclick = (e) => { if (e.target === $("del_modal")) closeDelete(); };
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && pendingDelete) closeDelete(); });

$("del_ok").onclick = async () => {
  const v = pendingDelete;
  if (!v) return;
  closeDelete();
  if (current === v.rel) stopPlayer();   // đang phát thì nhả file trước
  try {
    await post("/api/video/delete", { rel: v.rel });
    toast("Đã xóa: " + v.name);
  } catch (e) { toast("Không xóa được: " + e.message); alert("Không xóa được: " + e.message); }
  loadPlayerList().catch((e) => toast(e.message));
};

$("l_reload").onclick = () => loadPlayerList().catch((e) => toast(e.message));
const NEW_FOLDER = "__new__";            // mục "➕ Thêm thư mục mới..." cuối danh sách
$("l_folder").dataset.prev = $("l_folder").value;
$("l_folder").onchange = async () => {
  const sel = $("l_folder");
  if (sel.value === NEW_FOLDER) {
    const back = sel.dataset.prev || "video_le";
    const name = (prompt("Tên thư mục mới (tạo trong thư mục media của server):") || "").trim();
    if (!name) { sel.value = back; return; }
    try {
      const d = await post("/api/folders/new", { name });
      fillSaveFolders(d.folders || [d.folder]);
      if (!Array.from(sel.options).some((o) => o.value === d.folder)) {
        const o = document.createElement("option");
        o.value = o.textContent = d.folder;
        sel.insertBefore(o, sel.querySelector(`option[value="${NEW_FOLDER}"]`));
      }
      sel.value = d.folder;
      toast(`Đã có thư mục "${d.folder}".`);
    } catch (e) { sel.value = back; toast(e.message); return; }
  }
  sel.dataset.prev = sel.value;
  try { localStorage.setItem("l_folder", sel.value); } catch (e) {}   // nhớ lựa chọn trên máy này
  picked.clear();
  loadPlayerList().catch((e) => toast(e.message));
};
$("l_player").onerror = () => {
  if ($("l_player").getAttribute("src")) {
    $("l_now").textContent = "Trình duyệt không phát được video này (có thể do chuẩn nén). Bấm “Tải về” để xem trên máy.";
  }
};
loadPlayerList().catch(() => {});

// noVNC
$("b_novnc").onclick = () => {
  $("vnc_frame").src = "/novnc/vnc.html?autoconnect=true&reconnect=true&resize=remote&path=websockify";
  $("vnc_modal").classList.remove("hidden");
};
$("vnc_close").onclick = () => { $("vnc_modal").classList.add("hidden"); $("vnc_frame").src = "about:blank"; };

// ================= TAB 2: ghép =================
// ô "Lưu vào thư mục" ở tab 1b: 2 thư mục mặc định đứng đầu, rồi tới các thư mục đã có
function fillSaveFolders(folders) {
  const sel = $("l_folder");
  let want = sel.value;
  if (!state.folderRestored) {
    try { want = localStorage.getItem("l_folder") || want; } catch (e) {}
    state.folderRestored = true;
  }
  folders.forEach((f) => {
    if (!Array.from(sel.options).some((o) => o.value === f)) {
      const o = document.createElement("option");
      o.value = o.textContent = f;
      sel.appendChild(o);
    }
  });
  const addNew = sel.querySelector(`option[value="${NEW_FOLDER}"]`);
  if (addNew) sel.appendChild(addNew);              // mục thêm thư mục luôn nằm cuối
  if (want !== NEW_FOLDER && Array.from(sel.options).some((o) => o.value === want) && sel.value !== want) {
    sel.value = want;
    sel.dataset.prev = want;
    loadPlayerList().catch(() => {});
  }
}

async function loadFolders() {
  const d = await get("/api/folders");
  fillSaveFolders(d.folders || []);
  ["c_folder"].forEach((id) => {
    const sel = $(id);
    const cur = sel.value;
    sel.innerHTML = "";
    (d.folders || []).forEach((f) => {
      const o = document.createElement("option"); o.value = o.textContent = f; sel.appendChild(o);
    });
    if (cur) sel.value = cur;
  });
}
$("c_reload").onclick = loadFolders;

$("w_genlogo").onclick = async () => {
  try {
    const d = await post("/api/logo");
    $("w_logo").value = d.rel;
    document.querySelector('input[name=wm][value=logo]').checked = true;
    toast("Đã tạo logo: " + d.rel);
  } catch (e) { toast(e.message); }
};

function wmMode() {
  const r = document.querySelector("input[name=wm]:checked");
  return r ? r.value : "text";
}
function composeBody(dry) {
  return {
    folder: $("c_folder").value, out: $("c_out").value.trim(),
    target_min: parseFloat($("c_target").value || "10"), order: $("c_order").value,
    size: $("c_size").value, fps: parseInt($("c_fps").value, 10), exact: $("c_exact").checked,
    crf: parseInt($("c_crf").value, 10), dry: dry,
    wm: {
      mode: wmMode(), text: $("w_text").value, fontsize: parseInt($("w_fontsize").value, 10),
      logo: $("w_logo").value.trim(), logo_h: parseInt($("w_logoh").value, 10),
      opacity: parseFloat($("w_op").value), speed: parseFloat($("w_speed").value),
    },
  };
}
$("b_dry").onclick = async () => {
  try { state.kind = "composedry"; $("c_result").textContent = ""; await post("/api/compose", composeBody(true)); }
  catch (e) { state.kind = null; toast(e.message); }
};
$("b_render").onclick = async () => {
  try { state.kind = "compose"; $("c_result").textContent = ""; await post("/api/compose", composeBody(false)); }
  catch (e) { state.kind = null; toast(e.message); }
};

// ================= TAB 4: 1 video tải lên =================
const CHUNK = 8 * 1024 * 1024;
const uploaded = new Map();   // file đã tải lên -> rel (đổi thông số thì không phải tải lại)

const fileKey = (file) => [file.name, file.size, file.lastModified].join("|");

async function uploadFile(file, label, say = (m) => { $("u_result").textContent = m; }) {
  const key = fileKey(file);
  if (uploaded.has(key)) return uploaded.get(key);
  const token = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
  let offset = 0, res = null;
  while (offset < file.size) {
    const piece = file.slice(offset, offset + CHUNK);
    const q = new URLSearchParams({ token: token, name: file.name, offset: offset, total: file.size });
    res = await api("/api/upload?" + q, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: piece });
    offset = res.received;
    say("Đang tải " + label + " lên: " + Math.floor((offset * 100) / file.size) + "%");
  }
  if (!res || !res.done) throw new Error("Tải lên chưa xong (file rỗng?).");
  uploaded.set(key, res.rel);
  return res.rel;
}

function srcMode() {
  return document.querySelector("input[name=u_src]:checked").value;
}
document.querySelectorAll("input[name=u_src]").forEach((r) => {
  r.onchange = () => {
    $("u_file_box").classList.toggle("hidden", srcMode() !== "file");
    $("u_link_box").classList.toggle("hidden", srcMode() !== "link");
  };
});

function clickDownload(href) {
  const a = document.createElement("a");
  a.href = href;
  a.download = "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// video lấy từ link: tự lưu về máy đang dùng, kèm đường dẫn để bấm lại nếu trình duyệt chặn
async function saveTemp(result, boxId = "u_result") {
  const urls = result.files.map((n) => "/api/temp?token=" + result.temp + "&name=" + encodeURIComponent(n));
  $(boxId).innerHTML = escapeHtml(result.message) + urls.map((u, i) =>
    '<br><a href="' + u + '">Lưu về máy: ' + escapeHtml(result.files[i]) + "</a>").join("");
  for (const u of urls) {
    clickDownload(u);
    await new Promise((r) => setTimeout(r, 900));
  }
}

$("b_single").onclick = async () => {
  const mode = srcMode();
  const video = $("u_video").files[0], bg = $("u_bg").files[0], links = $("u_text_link").value.trim();
  if (mode === "file" && !video) { $("u_result").textContent = "Hãy chọn video chính trước."; return; }
  if (mode === "link" && !links) { $("u_result").textContent = "Hãy dán link video trước."; return; }
  $("b_single").disabled = true;
  state.uploading = true;
  try {
    const body = {
      bg: bg ? await uploadFile(bg, "video nền") : "",
      bg_opacity: parseFloat($("u_bgop").value || "35") / 100,
      bg_scale: parseFloat($("u_scale").value || "85") / 100,
      size: $("u_size").value,
      wm: { mode: $("u_wm").checked ? "text" : "none", text: $("u_text").value,
            fontsize: parseInt($("u_fontsize").value, 10), opacity: parseFloat($("u_op").value) },
    };
    if (mode === "file") body.video = await uploadFile(video, "video chính");
    else body.text = links;
    await post(mode === "file" ? "/api/single" : "/api/link-wm", body);
    state.kind = "single";
    state.lastBusy = true;   // video ngắn có thể xong trước lần hỏi kế tiếp
    $("u_result").textContent = "Đang xử lý... xem tiến độ ở dưới.";
  } catch (e) {
    state.kind = null;
    $("u_result").textContent = "Lỗi: " + e.message;
    $("b_single").disabled = false;
  } finally {
    state.uploading = false;
  }
};

// ================= TAB 6: video + file .vi.srt -> sub Việt, thuyết minh =================
let v6Srt = null;                    // nội dung file phụ đề (base64)
let v6Card = null;                   // ảnh thay thẻ chữ mở đầu (base64)
let v6CardFound = null;              // kết quả tự dò: {start, end, fade_in, fade_out}
const v6CardSay = (m) => { $("v6_card_info").textContent = m; };
// ảnh và số giây đi theo từng video: đổi video thì bỏ, kẻo đè nhầm thẻ chữ của phim khác
function v6CardReset(note) {
  const had = v6Card || v6CardFound || $("v6_card_from").value || $("v6_card_to").value;
  v6Card = v6CardFound = null;
  $("v6_card").value = $("v6_card_from").value = $("v6_card_to").value = "";
  $("v6_card_img").classList.add("hidden");
  v6CardSay(had ? note || "" : "");
}
const v6Mode = () => document.querySelector("input[name=v6_src]:checked").value;
const v6Say = (m) => { $("v6_result").textContent = m; };
const v6ZhSay = (m) => { $("v6_zh_info").textContent = m; };

// phụ đề tiếng Trung của video: link tải về (kèm thông báo kết quả nếu vừa tạo xong)
function v6ShowZh(d, note) {
  if (!d || !d.srt) { v6ZhSay(note || ""); return; }
  $("v6_zh_info").innerHTML = (note ? "<div>" + escapeHtml(note) + "</div>" : "") +
    "<div><b>" + (note ? "✔ File sub vừa tạo" : "Sub tiếng Trung đã có") + " (" + d.cues + " câu):</b><br>" +
    '<a href="/api/download?rel=' + encodeURIComponent(d.srt) + '">Tải về máy: ' + escapeHtml(d.srt.split("/").pop()) + "</a></div>";
}
// đường dẫn trên server của video đang chọn, nếu đã có (không tải file lên)
function v6KnownVideo() {
  if (v6Mode() === "server") return $("v6_video").value;
  const file = $("v6_file").files[0];
  return file ? uploaded.get(fileKey(file)) || "" : "";
}
// đổi video / mở lại tab: hiện sẵn file sub tiếng Trung đã tạo trước đó (khỏi phải chạy lại)
async function v6LoadZh() {
  if (state.kind === "vzh") return;                    // đang tạo: giữ nguyên thông báo
  const video = v6KnownVideo();
  const d = video ? await get("/api/sub/zh?video=" + encodeURIComponent(video)) : null;
  if (video === v6KnownVideo() && state.kind !== "vzh") v6ShowZh(d);
}
const v6RefreshZh = () => v6LoadZh().catch((e) => v6ZhSay("Lỗi: " + e.message));

document.querySelectorAll("input[name=v6_src]").forEach((r) => {
  r.onchange = () => {
    $("v6_server_box").classList.toggle("hidden", v6Mode() !== "server");
    $("v6_file_box").classList.toggle("hidden", v6Mode() !== "file");
    v6VideoChanged();
  };
});
function v6VideoChanged() {
  v6CardReset("Đã đổi video nên bỏ ảnh thay thẻ chữ của video trước.");
  v6RefreshZh();
}
$("v6_video").onchange = v6VideoChanged;
$("v6_file").onchange = v6VideoChanged;

async function v6LoadVideos() {
  const folder = $("v6_folder").value;
  const d = folder ? await get("/api/videos?folder=" + encodeURIComponent(folder)) : { videos: [] };
  const sel = $("v6_video"), cur = sel.value;
  sel.innerHTML = "";
  (d.videos || []).forEach((v) => {
    const o = document.createElement("option"); o.value = v.rel; o.textContent = v.name; sel.appendChild(o);
  });
  if (Array.from(sel.options).some((o) => o.value === cur)) sel.value = cur;
  await v6LoadZh();
}

async function v6Open() {
  const d = await get("/api/folders");
  const sel = $("v6_folder"), cur = sel.value;
  sel.innerHTML = "";
  (d.folders || []).forEach((f) => { const o = document.createElement("option"); o.value = o.textContent = f; sel.appendChild(o); });
  if (cur) sel.value = cur;
  else if ((d.folders || []).includes("video_le")) sel.value = "video_le";
  await v6LoadVideos();
  const v = await get("/api/sub/voices");
  const font = $("v6_font"), picked = font.value;
  font.innerHTML = "";
  (v.fonts || []).forEach((n) => { const o = document.createElement("option"); o.value = o.textContent = n; font.appendChild(o); });
  if ((v.fonts || []).includes(picked)) font.value = picked;
  $("v6_font_hint").textContent = (v.fonts || []).includes("Tahoma") ? ""
    : "Máy chủ chưa có font Tahoma nên đang dùng " + ((v.fonts || [])[0] || "font mặc định") +
      ": chép tahoma.ttf vào " + v.font_dir + " rồi mở lại tab này.";
  const voice = $("v6_voice"), had = voice.value;
  voice.innerHTML = "";
  v.voices.forEach((n) => { const o = document.createElement("option"); o.value = o.textContent = n; voice.appendChild(o); });
  voice.value = v.voices.includes(had) ? had : (v.voices.includes("ngochuyennew") ? "ngochuyennew" : (v.voices[0] || ""));
  $("v6_voice_hint").textContent = v.voices.length ? ""
    : "Máy chủ chưa có giọng đọc: chép <tên>.onnx và <tên>.onnx.json vào " + v.dir + " rồi mở lại tab này.";
}
document.querySelector('.tab[data-tab="t6"]').addEventListener("click", () => v6Open().catch((e) => v6Say("Lỗi: " + e.message)));
$("v6_folder").onchange = () => {
  v6CardReset("Đã đổi thư mục nên bỏ ảnh thay thẻ chữ của video trước.");
  v6LoadVideos().catch((e) => v6Say("Lỗi: " + e.message));
};

function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let text = "";
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
  return btoa(text);
}
$("v6_srt").onchange = async () => {
  const file = $("v6_srt").files[0];
  v6Srt = null;
  $("v6_srt_info").textContent = "";
  if ($("v6_result").textContent.startsWith("Lỗi")) v6Say("");       // chọn file mới thì bỏ báo lỗi cũ
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) { $("v6_srt_info").textContent = "File phụ đề lớn hơn 2 MB, hãy kiểm tra lại."; return; }
  const buffer = await file.arrayBuffer();
  const count = (new TextDecoder().decode(buffer).match(/-->/g) || []).length;
  if (!count) { $("v6_srt_info").textContent = "File này không có mốc thời gian, không phải phụ đề .srt."; return; }
  v6Srt = toBase64(buffer);
  $("v6_srt_info").textContent = "Đã chọn " + file.name + " (" + count + " câu).";
};

$("v6_card").onchange = async () => {
  const file = $("v6_card").files[0];
  v6Card = null;
  v6CardSay("");
  if (!file) return;
  if (file.size > 8 * 1024 * 1024) { v6CardSay("Ảnh lớn hơn 8 MB, hãy chọn ảnh nhỏ hơn."); return; }
  v6Card = toBase64(await file.arrayBuffer());
  v6CardSay("Đã chọn " + file.name + ". Khi bấm “Xử lý”, ảnh sẽ thay thẻ chữ Trung.");
};
$("v6_card_clear").onclick = () => v6CardReset("Đã bỏ ảnh thay thế.");

// video đang chọn -> đường dẫn trên server (tải file lên nếu cần)
async function v6Video(say = v6Say) {
  if (v6Mode() === "server") {
    if (!$("v6_video").value) throw new Error("Hãy chọn video trên server.");
    return $("v6_video").value;
  }
  const file = $("v6_file").files[0];
  if (!file) throw new Error("Hãy chọn file video để tải lên.");
  return uploadFile(file, "video", say);
}
function v6CardBody() {
  if (!v6Card) return {};
  const clean = $("v6_card_clean").checked;
  const from = $("v6_card_from").value, to = $("v6_card_to").value;
  if ((from === "") !== (to === "")) throw new Error("Điền cả hai ô giây của thẻ chữ, hoặc để trống cả hai cho tool tự dò.");
  const body = { card: v6Card, card_clean: clean };
  if (from === "") return body;
  body.card_from = parseFloat(from);
  body.card_to = parseFloat(to);
  const f = v6CardFound;                                 // số giây đúng như vừa dò: giữ cả hiệu ứng mờ vào / mờ ra
  if (f && f.start === body.card_from && f.end === body.card_to) { body.card_fade_in = f.fade_in; body.card_fade_out = f.fade_out; }
  return body;
}
async function v6Body() {
  if (!v6Srt) throw new Error("Hãy chọn file phụ đề .vi.srt.");
  return {
    video: await v6Video(), srt: v6Srt, burn: $("v6_burn").checked, dub: $("v6_dub").checked, auto: $("v6_auto").checked,
    top: parseFloat($("v6_top").value || "88"), height: parseFloat($("v6_height").value || "9"),
    size: parseFloat($("v6_size").value || "7"), auto_size: $("v6_autosize").checked, sub_style: $("v6_style").value, font: $("v6_font").value, wm: $("v6_wm").value.trim(),
    bg: parseInt($("v6_bg").value || "100", 10), blur: $("v6_blur").checked,
    voice: $("v6_voice").value, duck: parseInt($("v6_duck").value || "20", 10),
    ...v6CardBody(),
  };
}
// khoá nút trong lúc tải video lên / gửi yêu cầu
async function v6Do(work, say = v6Say) {
  state.uploading = true;
  setBusy(state.lastBusy);
  try { await work(); }
  catch (e) { state.kind = null; say("Lỗi: " + e.message); toast(e.message); }
  finally { state.uploading = false; setBusy(state.lastBusy); }
}
$("v6_zh").onclick = () => v6Do(async () => {
  const video = await v6Video(v6ZhSay);
  const old = await get("/api/sub/zh?video=" + encodeURIComponent(video));
  if (old.srt && !confirm("Video này đã có phụ đề tiếng Trung (" + old.cues + " câu). Tạo lại? Bản cũ được giữ ở file .bak.")) {
    v6ShowZh(old);
    return;
  }
  await post("/api/sub/zh", { video, model: $("v6_model").value });
  state.kind = "vzh"; state.lastBusy = true;
  v6ZhSay("Đang tạo phụ đề tiếng Trung... xem tiến độ ở dưới.");
}, v6ZhSay);
$("v6_detect").onclick = () => v6Do(async () => {
  const video = await v6Video();
  await post("/api/sub/detect", { video });
  state.kind = "vdetect"; state.lastBusy = true;
  v6Say("Đang dò vị trí chữ Trung...");
});
// "Tự chọn vừa chữ Trung": cỡ chữ = như douyin_core/compile.fit_size (nền đen 1 dòng cao vừa đúng dòng chữ Trung)
function v6FitSize() {
  const auto = $("v6_autosize").checked;
  $("v6_size").disabled = auto;
  const h = parseFloat($("v6_height").value);
  if (!auto || !(h > 0)) return;
  const scale = $("v6_style").value === "vang" ? 1.2 : 1;   // như pipeline.STYLE_SCALE
  const size = Math.min(10, Math.max(3, (h - 2.4) / 1.15 * scale));
  $("v6_size").value = Math.round(size * 10) / 10;
}
$("v6_autosize").onchange = v6FitSize;
// kiểu vàng: không nền, luôn làm mờ chữ Trung; chọn sẵn font hẹp nếu server có
$("v6_style").onchange = () => {
  const yellow = $("v6_style").value === "vang";
  $("v6_bg").disabled = yellow;
  $("v6_blur").disabled = yellow;
  if (yellow) {
    const opt = [...$("v6_font").options].find((o) => /oswald|barlow/i.test(o.value));
    if (opt) $("v6_font").value = opt.value;
  }
  v6FitSize();
};
$("v6_height").addEventListener("input", v6FitSize);
v6FitSize();
$("v6_preview").onclick = () => v6Do(async () => {
  const body = await v6Body();
  delete body.card;                                      // xem thử chỉ dựng phụ đề: khỏi gửi ảnh
  v6Say("Đang dựng khung hình xem thử...");
  const r = await fetch("/api/sub/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { let m = "Lỗi " + r.status; try { m = (await r.json()).error || m; } catch (e) {} throw new Error(m); }
  const region = (r.headers.get("X-Region") || "").split(",");
  if (region.length === 2) { $("v6_top").value = region[0]; $("v6_height").value = region[1]; }
  if (r.headers.get("X-Size")) $("v6_size").value = r.headers.get("X-Size");
  const img = $("v6_img");
  if (img.src) URL.revokeObjectURL(img.src);
  img.src = URL.createObjectURL(await r.blob());
  img.classList.remove("hidden");
  v6Say("Xem khung hình bên trên: sub Việt phải che đúng dòng chữ Trung.");
});
$("v6_card_find").onclick = () => v6Do(async () => {
  const video = await v6Video(v6CardSay);
  await post("/api/sub/card", { video });
  state.kind = "vcard"; state.lastBusy = true;
  v6CardSay("Đang dò thẻ chữ...");
}, v6CardSay);
$("b_vsub").onclick = () => v6Do(async () => {
  if (!$("v6_burn").checked && !$("v6_dub").checked) throw new Error("Chọn ít nhất một việc: chèn sub Việt hoặc lồng thuyết minh.");
  if ($("v6_dub").checked && !$("v6_voice").value) throw new Error("Máy chủ chưa có giọng đọc. Bỏ ô “Lồng thuyết minh” hoặc chép giọng lên máy chủ.");
  const body = await v6Body();
  await post("/api/sub/run", body);
  state.kind = "vsub"; state.lastBusy = true;
  v6Say("Đang xử lý... xem tiến độ ở dưới.");
});

// ---------- mã tải lên cho tool máy tính (tab 1b) ----------
const upSay = (m) => { $("up_result").textContent = m; };
const upFail = (e) => upSay("Lỗi: " + e.message);
$("up_box").addEventListener("toggle", () => {
  if ($("up_box").open && !$("up_token").value) api("/api/up/key").then((d) => { $("up_token").value = d.token; }).catch(upFail);
});
$("up_show").onclick = () => {
  const hidden = $("up_token").type === "password";
  $("up_token").type = hidden ? "text" : "password";
  $("up_show").textContent = hidden ? "Ẩn mã" : "Hiện mã";
};
$("up_copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("up_token").value);
    upSay("Đã chép mã.");
  } catch (e) {
    $("up_token").type = "text";
    $("up_token").select();
    upSay("Không chép tự động được: mã đã bôi đen, bấm Ctrl+C.");
  }
};
$("up_reset").onclick = () => {
  if (!confirm("Tạo mã mới? Tool máy tính đang dùng mã cũ sẽ phải dán lại mã.")) return;
  post("/api/up/key/reset").then((d) => { $("up_token").value = d.token; upSay("Đã tạo mã mới."); }).catch(upFail);
};

// ================= TAB 6 (t8): đăng TikTok theo lịch trên Google Sheet =================
const tkSay = (html) => { $("tk_summary").innerHTML = html; };
const tkFail = (e) => tkSay("Lỗi: " + escapeHtml(e.message));
let tkTimer = null;

function tkStatusClass(s) {
  if (s === "Đã đăng") return "st-ok";
  if (s === "Chờ đăng" || s === "Đang đăng") return "st-wait";
  if (s === "Không đăng") return "st-skip";
  return "st-bad";
}

let tkLast = {};                                           // trạng thái lần tải gần nhất (cho hộp xác nhận)
function tkShow(d) {
  tkLast = d;
  const c = d.count || {};
  const lines = [];
  if (d.file) lines.push((d.from_sheet ? "Lịch từ <b>Google Sheet</b> (lấy lúc " + escapeHtml(d.loaded) + ", tự cập nhật 5 phút/lần) — "
    : "File: <b>" + escapeHtml(d.file) + "</b> (tải lên " + escapeHtml(d.loaded) + ") — ") +
    (c["Chờ đăng"] || 0) + " chờ đăng, " + (c["Đã đăng"] || 0) + " đã đăng, " +
    ((c["Lỗi trong file"] || 0) + (c["Lỗi khi đăng"] || 0) + (c["Lỡ giờ"] || 0)) + " lỗi / lỡ giờ" +
    (c["Không đăng"] ? ", " + c["Không đăng"] + " không đăng (bỏ tích Tự động đăng)." : "."));
  else lines.push(d.sheet === "on" ? "Chưa có lịch: bấm “Lấy lịch từ Google Sheet”." :
    "Chưa nối Google Sheet: ghi TIKTOK_SHEET_URL và TIKTOK_SHEET_SECRET vào .env trên server (xem hướng dẫn).");
  lines.push(d.running ? "<b>Lịch đang chạy.</b> " + (d.next ? "Video kế tiếp lúc " + escapeHtml(d.next) + "." : "Không còn video chờ.") +
    " Giờ server: " + escapeHtml(d.now) + "." : "Lịch chưa chạy (bấm “Bắt đầu chạy lịch”).");
  if (d.message) lines.push("<b>" + escapeHtml(d.message) + "</b>");
  tkSay(lines.map((l) => "<div>" + l + "</div>").join(""));
  const lg = d.login || {};
  $("tk_login_info").textContent = (lg.at ? (lg.ok ? "TikTok: ĐÃ đăng nhập (kiểm tra lúc " + lg.at + ")." :
    "TikTok: CHƯA đăng nhập (kiểm tra lúc " + lg.at + ") — bấm “Đăng nhập TikTok”.") :
    (d.logged_in ? "Đã có hồ sơ Chrome TikTok, chưa kiểm tra đăng nhập." : "Chưa đăng nhập TikTok trên server.")) +
    " Telegram: " + ({ on: "đang báo kết quả.", no_chat: "có bot, chưa có chat nhận tin.", off: "chưa cài." }[d.telegram] || "?") +
    " Google Sheet: " + ({ on: "đang ghi kết quả.", no_secret: "thiếu mã bí mật.", off: "chưa cài." }[d.sheet] || "?");
  $("tk_start").disabled = d.running || !d.rows.length;
  $("tk_pause").disabled = !d.running;
  const body = $("tk_table").querySelector("tbody");
  const pages = Math.max(1, Math.ceil(d.rows.length / TK_PER_PAGE));
  if (tkPage === null) {                                   // lần đầu: mở trang có video sắp đăng
    const next = d.rows.findIndex((r) => r.status === "Chờ đăng");
    tkPage = next < 0 ? 0 : Math.floor(next / TK_PER_PAGE);
  }
  tkPage = Math.min(Math.max(0, tkPage), pages - 1);
  tkRows = d.rows;
  const shown = d.rows.slice(tkPage * TK_PER_PAGE, (tkPage + 1) * TK_PER_PAGE);
  tkPager(pages);
  body.innerHTML = shown.map((r) => {
    const can = ["Chờ đăng", "Lỗi khi đăng", "Lỡ giờ", "Không đăng"].includes(r.status);
    return "<tr><td>" + r.line + "</td><td>" + escapeHtml(r.when) + "</td><td class='cap'>" + escapeHtml(r.caption) +
      "</td><td class='vid'>" + escapeHtml(r.video) + "</td><td>" + escapeHtml(r.privacy) + "</td><td><span class='" +
      tkStatusClass(r.status) + "'>" + escapeHtml(r.status) + "</span>" +
      (r.note ? "<span class='note'>" + escapeHtml(r.note) + "</span>" : "") + "</td><td>" +
      (can ? "<button data-line='" + r.line + "' class='tk-now'>Đăng ngay</button>" : "") + "</td></tr>";
  }).join("");
  body.querySelectorAll(".tk-now").forEach((btn) => {
    btn.onclick = () => {
      const r = tkRows.find((x) => String(x.line) === btn.dataset.line) || {};
      tkAsk({
        title: "Đăng ngay lên TikTok?",
        rows: [["Dòng", r.line], ["Giờ hẹn", r.when], ["Tiêu đề + hashtag", r.caption], ["Video", r.video],
               ["Ai được xem", r.privacy]],
        note: "Server đăng ngay bây giờ, không chờ giờ hẹn. Đăng rồi thì không huỷ được từ đây.",
        ok: "Đăng ngay",
        run: () => post("/api/tiktok/post", { line: Number(btn.dataset.line) }).then(() => {
          tkSay("Đang đăng dòng " + r.line + ". Bấm “Mở màn hình Chrome” để xem.");
          tkLoad();
        }),
      });
    };
  });
}

const TK_PER_PAGE = 10;
let tkPage = null;                                         // trang đang xem (giữ nguyên khi bảng tự làm mới)
let tkRows = [];

function tkPager(pages) {
  const box = $("tk_pager");
  if (pages <= 1) { box.innerHTML = ""; return; }
  box.innerHTML = "<button data-go='first'>« Đầu</button><button data-go='prev'>‹ Trước</button>" +
    "<span>Trang <input id='tk_page_no' type='number' min='1' max='" + pages + "' value='" + (tkPage + 1) + "'> / " +
    pages + " (" + tkRows.length + " dòng)</span>" +
    "<button data-go='next'>Sau ›</button><button data-go='last'>Cuối »</button>" +
    "<button data-go='due'>Tới video sắp đăng</button>";
  box.querySelectorAll("button").forEach((btn) => {
    btn.onclick = () => {
      const go = btn.dataset.go;
      if (go === "first") tkPage = 0;
      else if (go === "prev") tkPage -= 1;
      else if (go === "next") tkPage += 1;
      else if (go === "last") tkPage = pages - 1;
      else { tkPage = null; }
      tkLoad();
    };
  });
  $("tk_page_no").onchange = (e) => { tkPage = (Number(e.target.value) || 1) - 1; tkLoad(); };
}

function tkLoad() { return get("/api/tiktok/plan").then(tkShow).catch(tkFail); }

document.querySelector('.tab[data-tab="t8"]').addEventListener("click", () => {
  tkLoad();
  clearInterval(tkTimer);
  tkTimer = setInterval(() => { if ($("t8").classList.contains("active")) tkLoad(); }, 10000);
});
$("tk_novnc").onclick = () => $("b_novnc").onclick();
$("tk_tg").onclick = () => post("/api/tiktok/telegram").then((d) => tkSay(escapeHtml(d.message))).catch(tkFail);
$("tk_check").onclick = () => {
  post("/api/tiktok/login/check").then(() => {
    tkSay("Đang kiểm tra đăng nhập TikTok (khoảng 30 giây, không đăng gì). Kết quả hiện ở nhật ký và dòng trạng thái phía trên.");
  }).catch(tkFail);
};
$("tk_login").onclick = () => {
  post("/api/tiktok/login").then(() => {
    tkSay("Đang mở Chrome tới TikTok Studio. Bấm “Mở màn hình Chrome” để đăng nhập (tool chờ tối đa 10 phút).");
  }).catch(tkFail);
};
$("tk_sync").onclick = () => {
  tkSay("Đang lấy lịch từ Google Sheet...");
  post("/api/tiktok/sync").then(tkShow).catch(tkFail);
};
// hộp xác nhận trong trang: {title, rows: [[nhãn, giá trị]], note, ok (chữ nút), run: () => Promise}
let tkPending = null;
function tkAsk(o) {
  tkPending = o;
  $("tk_m_title").textContent = o.title;
  $("tk_m_body").innerHTML = (o.rows || []).map(([k, v]) =>
    "<div class='tk-m-row'><span class='muted'>" + escapeHtml(k) + "</span><span>" + escapeHtml(String(v ?? "")) + "</span></div>").join("");
  $("tk_m_note").textContent = o.note || "";
  $("tk_m_ok").textContent = o.ok || "Đồng ý";
  $("tk_modal").classList.remove("hidden");
  $("tk_m_cancel").focus();                              // Enter mặc định là Hủy
}
function tkCloseAsk() { tkPending = null; $("tk_modal").classList.add("hidden"); }
$("tk_m_cancel").onclick = tkCloseAsk;
$("tk_modal").onclick = (e) => { if (e.target === $("tk_modal")) tkCloseAsk(); };
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && tkPending) tkCloseAsk(); });
$("tk_m_ok").onclick = () => {
  const o = tkPending;
  tkCloseAsk();
  if (o) Promise.resolve(o.run()).catch(tkFail);
};
$("tk_start").onclick = () => tkAsk({
  title: "Bắt đầu chạy lịch?",
  rows: [["Video kế tiếp", tkLast.next || "—"], ["Đang chờ đăng", (tkLast.count || {})["Chờ đăng"] || 0]],
  note: "Tới giờ, server tự đăng các video đang chờ lên TikTok (đóng trang web vẫn đăng).",
  ok: "Bắt đầu chạy",
  run: () => post("/api/tiktok/run", { on: true }).then(tkShow),
});
$("tk_pause").onclick = () => tkAsk({
  title: "Tạm dừng lịch?",
  rows: [["Video kế tiếp", tkLast.next || "—"]],
  note: "Trong lúc tạm dừng, tới giờ cũng không đăng. Bật lại sau quá 60 phút giờ hẹn thì video đó thành “Lỡ giờ”. " +
        "Video đang đăng dở (nếu có) vẫn đăng nốt.",
  ok: "Tạm dừng",
  run: () => post("/api/tiktok/run", { on: false }).then(tkShow),
});

// ---------- helpers ----------
function escapeHtml(s) {
  return (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

$("b_logout").onclick = async () => {
  await fetch("/api/logout", { method: "POST" });
  location.replace("/");
};

// ---------- khởi động ----------
loadFolders().catch(() => {});
poll();
