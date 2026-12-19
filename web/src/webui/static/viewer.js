"use strict";
// Trang khách: chỉ xem video (không tải, không xóa, không chạy việc gì trên máy chủ).
const $ = (id) => document.getElementById(id);
const player = $("v_player");
let allVideos = [], list = [], index = -1;   // list = video đang hiện sau khi lọc

async function get(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error("Lỗi " + r.status);
  return r.json();
}

function buttons() {
  $("v_prev").disabled = index <= 0;
  $("v_next").disabled = !list.length || index === list.length - 1;
  setDownload();
  ["v_back", "v_fwd", "v_replay"].forEach((id) => { $(id).disabled = !player.getAttribute("src"); });
}

// nút tải luôn trỏ tới video đang mở trong trình phát
function setDownload() {
  const src = player.getAttribute("src"), a = $("v_dl");
  const rel = src ? new URLSearchParams(src.split("?")[1]).get("rel") : "";
  a.onclick = null;
  if (src) a.href = src.replace("/api/video?", "/api/download?");
  else a.removeAttribute("href");
  if (needsMark(rel)) a.onclick = (e) => { e.preventDefault(); downloadMarked(rel, a); };
  a.classList.toggle("off", !src);
}

function play(i, autoplay) {
  if (!list[i]) return;
  index = i;
  player.src = "/api/video?rel=" + encodeURIComponent(list[i].rel);
  if (autoplay) player.play().catch(() => {});
  $("v_now").textContent = "#" + list[i].stt + " — " + list[i].name;
  $("m_title").textContent = showTitle(list[i]);
  setupCopy($("m_copy"), showTitle(list[i]));
  $("m_meta").textContent = whenText(list[i].time) + " · " + list[i].mb + " MB";
  $("v_list").querySelectorAll("li").forEach((li, n) => {
    li.classList.toggle("on", n === i);
    // chỉ cuộn danh sách trên màn rộng: trên điện thoại cuộn sẽ đẩy mất khung video
    if (n === i && autoplay && !matchMedia("(max-width: 760px)").matches) li.scrollIntoView({ block: "nearest" });
  });
  buttons();
}

async function loadList() {
  const folder = $("v_folder").value;
  player.removeAttribute("src");
  player.load();
  const videos = folder ? (await get("/api/videos?folder=" + encodeURIComponent(folder))).videos : [];
  allVideos = videos.map((v, n) => Object.assign(v, { stt: n + 1 }));   // mới tải nhất = 1
  renderList();
}

function renderList() {
  const playing = player.getAttribute("src");
  list = allVideos.filter((v) => matchVideo(v, $("v_search").value));
  index = list.findIndex((v) => playing === "/api/video?rel=" + encodeURIComponent(v.rel));
  const ul = $("v_list");
  ul.innerHTML = "";
  list.forEach((v, i) => {
    const li = document.createElement("li"), stt = document.createElement("b");
    const name = document.createElement("span"), info = document.createElement("small");
    stt.className = "stt";
    stt.textContent = v.stt;
    name.textContent = name.title = v.name;
    info.textContent = whenText(v.time) + " · " + v.mb + " MB";
    // phần dành cho điện thoại: ảnh thu nhỏ + tên gọn (màn rộng ẩn đi)
    const shot = document.createElement("div"), nice = document.createElement("div");
    shot.className = "shot";
    shot.dataset.rel = v.rel;
    nice.className = "nice";
    const title = document.createElement("b"), sub = document.createElement("small");
    title.textContent = showTitle(v);
    sub.textContent = "#" + v.stt + " · " + whenText(v.time) + " · " + v.mb + " MB";
    const words = document.createElement("div"), copy = document.createElement("button");
    words.className = "words";
    words.append(title, sub);
    copy.className = "copy";
    setupCopy(copy, showTitle(v));
    nice.append(words, copy);
    let wideSave = null;
    if (needsMark(v.rel)) {                          // thư mục có watermark: thêm nút tải ngay trên thẻ
      const save = document.createElement("button");
      save.type = "button";
      save.className = "copy save";
      save.title = save.ariaLabel = "Tải về (chọn watermark)";
      save.innerHTML = SAVE_ICON;
      save.onclick = (e) => { e.stopPropagation(); downloadMarked(v.rel, save); };
      nice.appendChild(save);
      const wide = save.cloneNode(true);             // cùng nút cho danh sách trên màn rộng
      wide.className = "ic save-wide";
      wide.onclick = (e) => { e.stopPropagation(); downloadMarked(v.rel, wide); };
      wideSave = wide;
    }
    li.append(shot, stt, name, info, nice);
    if (wideSave) li.appendChild(wideSave);
    li.classList.toggle("on", i === index);
    li.onclick = () => { if (window.openWatch) window.openWatch(); play(i, true); };
    ul.appendChild(li);
  });
  // chưa có video thì ẩn hẳn khung xem; có video mà chưa chọn thì chọn sẵn video đầu (không tự phát)
  document.querySelector(".viewer-play").classList.toggle("no-video", !allVideos.length);
  if (!playing) {
    if (list.length) play(0, false);
    else $("v_now").textContent = allVideos.length ? "Không có video nào khớp từ khoá." : "Thư mục này chưa có video.";
  }
  buttons();
  if (window.afterRender) window.afterRender();
}

$("v_search").oninput = renderList;

// khách chỉ thấy các thư mục công khai (em_be đứng đầu, khớp store.DEFAULT_FOLDERS); quản trị thấy thêm thư mục đã thêm
const FOLDER_LABELS = { em_be: "Em bé", HoatHinh: "Hoạt hình", "Video TH97": "Video TH97", NimoKids: "Nimo Kids", "VocabImage Studio": "VocabImage Studio" };

let extraFolders = [];      // thư mục quản trị đã thêm (chỉ quản trị mới có)

function paintManage(info) {
  const box = $("v_manage");
  box.hidden = !info.admin;
  if (!info.admin) return;
  extraFolders = info.extra || [];
  const add = $("v_add");
  add.innerHTML = "";
  (info.addable || []).forEach((f) => {
    const o = document.createElement("option");
    o.value = o.textContent = f;
    add.appendChild(o);
  });
  if (!add.options.length) {
    const o = document.createElement("option");
    o.textContent = "(không còn thư mục nào để thêm)";
    add.appendChild(o);
  }
  add.disabled = $("v_add_btn").disabled = !(info.addable || []).length;
  paintDel();
}
function paintDel() { $("v_del_btn").hidden = !extraFolders.includes($("v_folder").value); }

async function setViewFolder(name, on) {
  const r = await fetch("/api/view/folders", { method: "POST", headers: { "Content-Type": "application/json" },
                                              body: JSON.stringify({ name, on }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || d.detail || ("Lỗi " + r.status));
}
$("v_add_btn").onclick = async () => {
  const name = $("v_add").value;
  try { await setViewFolder(name, true); await window.refreshList(name); } catch (e) { $("v_now").textContent = e.message; }
};
$("v_del_btn").onclick = async () => {
  const name = $("v_folder").value;
  if (!confirm("Bỏ thư mục \"" + name + "\" khỏi danh sách xem? Video trong thư mục vẫn còn trên server.")) return;
  try { await setViewFolder(name, false); await window.refreshList("em_be"); } catch (e) { $("v_now").textContent = e.message; }
};

async function start(prefer) {
  const info = await get("/api/view/folders");
  const folders = info.folders || [];
  paintManage(info);
  folders.forEach((f) => {
    const o = document.createElement("option");
    o.value = f;
    o.textContent = FOLDER_LABELS[f] || f;
    $("v_folder").appendChild(o);
  });
  const pick = folders.includes(prefer) ? prefer : "em_be";   // mặc định mở thư mục Em bé
  if (folders.includes(pick)) $("v_folder").value = pick;
  await loadList();
}

$("v_folder").onchange = () => { paintDel(); loadList().catch((e) => { $("v_now").textContent = e.message; }); };
$("v_prev").onclick = () => play(index - 1, true);
$("v_next").onclick = () => play(index + 1, true);
$("v_back").onclick = () => { player.currentTime = Math.max(0, player.currentTime - 10); };
$("v_fwd").onclick = () => { player.currentTime = Math.min(player.duration || 0, player.currentTime + 10); };
$("v_replay").onclick = () => { player.currentTime = 0; player.play().catch(() => {}); };
player.onended = () => { if ($("v_auto").checked) play(index + 1, true); };

// trang quản trị gọi khi quay lại tab 5: nạp lại danh sách, giữ thư mục đang chọn
window.refreshList = async (prefer) => {
  const chosen = typeof prefer === "string" ? prefer : $("v_folder").value;
  $("v_folder").innerHTML = "";
  await start(chosen);
};

// bấm vào thông báo khi trang đang mở -> nạp lại danh sách
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.addEventListener("message", (e) => { if (e.data === "refresh") window.refreshList(); });
}

// mở thẳng một thư mục: /view?folder=HoatHinh (lối tắt giữ-chạm trên biểu tượng ứng dụng, xem manifest-view.json)
const wanted = new URLSearchParams(location.search).get("folder") || undefined;
start(wanted).catch((e) => { $("v_now").textContent = "Không tải được danh sách: " + e.message; });
