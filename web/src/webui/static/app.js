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
const ACTION_BTNS = ["b_list", "b_login", "b_download", "b_dry", "b_render", "b_sub", "w_genlogo", "b_single", "b_links"];
let state = { cursor: 0, kind: null, lastBusy: false };

function setBusy(b) {
  ACTION_BTNS.forEach((id) => { if ($(id)) $(id).disabled = b || !!state.uploading; });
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
  if (state.kind === "links") {
    const box = $("l_result");
    if (status === "done" && result) {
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
      thumbs: $("d_thumbs").checked,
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
    await post("/api/douyin/download", { ids: Array.from(selected) });
  } catch (e) { state.kind = null; toast(e.message); }
};

// ---------- TAB 1b: video lẻ từ link ----------
$("b_links").onclick = async () => {
  try {
    await post("/api/douyin/links", {
      text: $("l_text").value, folder: $("l_folder").value, thumbs: $("l_thumbs").checked,
    });
    state.kind = "links";
    state.lastBusy = true;
    $("l_result").textContent = "Đang lấy video... xem tiến độ ở dưới.";
  } catch (e) { $("l_result").textContent = "Lỗi: " + e.message; toast(e.message); }
};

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
    if (n === i && autoplay) li.scrollIntoView({ block: "nearest" });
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
$("l_folder").onchange = () => {
  try { localStorage.setItem("l_folder", $("l_folder").value); } catch (e) {}   // nhớ lựa chọn trên máy này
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
  if (Array.from(sel.options).some((o) => o.value === want) && sel.value !== want) {
    sel.value = want;
    loadPlayerList().catch(() => {});
  }
}

async function loadFolders() {
  const d = await get("/api/folders");
  fillSaveFolders(d.folders || []);
  ["c_folder", "s_folder"].forEach((id) => {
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
$("s_reload").onclick = loadFolders;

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

// ================= TAB 3: phụ đề =================
$("b_sub").onclick = async () => {
  try {
    state.kind = "sub";
    const src = $("s_src").value.trim();
    const body = {
      model: $("s_model").value, lang: $("s_lang").value, task: $("s_task").value,
      skip: $("s_skip").checked, txt: $("s_txt").checked,
      src_folder: "", src_file: "",
    };
    if (!src) {
      body.src_folder = $("s_folder").value;                 // dùng thư mục chọn ở dropdown
    } else if (/\.(mp4|mov|mkv|webm|m4a|mp3|wav)$/i.test(src)) {
      body.src_file = src;                                   // là 1 file video
    } else {
      body.src_folder = src;                                 // là 1 thư mục
    }
    await post("/api/subtitle", body);
  } catch (e) { state.kind = null; toast(e.message); }
};

// ================= TAB 4: 1 video tải lên =================
const CHUNK = 8 * 1024 * 1024;
const uploaded = new Map();   // file đã tải lên -> rel (đổi thông số thì không phải tải lại)

async function uploadFile(file, label) {
  const key = [file.name, file.size, file.lastModified].join("|");
  if (uploaded.has(key)) return uploaded.get(key);
  const token = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
  let offset = 0, res = null;
  while (offset < file.size) {
    const piece = file.slice(offset, offset + CHUNK);
    const q = new URLSearchParams({ token: token, name: file.name, offset: offset, total: file.size });
    res = await api("/api/upload?" + q, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: piece });
    offset = res.received;
    $("u_result").textContent = "Đang tải " + label + " lên: " + Math.floor((offset * 100) / file.size) + "%";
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
async function saveTemp(result) {
  const urls = result.files.map((n) => "/api/temp?token=" + result.temp + "&name=" + encodeURIComponent(n));
  $("u_result").innerHTML = escapeHtml(result.message) + urls.map((u, i) =>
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

// ---------- helpers ----------
function escapeHtml(s) {
  return (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// ---------- thông báo đẩy khi em_be có video mới ----------
const pushSupported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

function paintNotify(on) {
  const b = $("b_notify");
  b.textContent = on ? "🔔 Đang báo" : "🔕 Thông báo";
  b.setAttribute("aria-pressed", String(on));
  b.classList.toggle("on", on);
}

async function currentSubscription() {
  const reg = await navigator.serviceWorker.getRegistration("/");
  return reg ? reg.pushManager.getSubscription() : null;
}

function keyBytes(base64) {
  const raw = atob((base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

$("b_notify").onclick = async () => {
  if (!pushSupported) {
    alert("Trình duyệt này chưa nhận được thông báo.\n\niPhone: thêm trang vào màn hình chính (iOS 16.4 trở lên), " +
      "rồi mở từ biểu tượng và bấm lại nút này.");
    return;
  }
  const b = $("b_notify");
  b.disabled = true;
  try {
    const old = await currentSubscription();
    if (old) {                                   // đang bật -> tắt
      await post("/api/push/unsubscribe", { endpoint: old.endpoint });
      await old.unsubscribe();
      paintNotify(false);
      alert("Đã tắt thông báo trên thiết bị này.");
      return;
    }
    if ((await Notification.requestPermission()) !== "granted") {
      alert("Bạn chưa cho phép thông báo. Mở cài đặt trang trong trình duyệt để bật lại.");
      return;
    }
    await navigator.serviceWorker.register("/sw.js");
    const reg = await navigator.serviceWorker.ready;
    const key = (await get("/api/push/key")).key;
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
    const d = await post("/api/push/subscribe", { subscription: sub.toJSON() });
    paintNotify(true);
    if (!d.sent) alert("Đã đăng ký nhưng chưa gửi thử được. Xem nhật ký server.");
  } catch (e) {
    alert("Không bật được thông báo: " + e.message);
  } finally {
    b.disabled = false;
  }
};
if (pushSupported) currentSubscription().then((s) => paintNotify(!!s)).catch(() => {});

$("b_logout").onclick = async () => {
  await fetch("/api/logout", { method: "POST" });
  location.replace("/");
};

// ---------- khởi động ----------
loadFolders().catch(() => {});
poll();
