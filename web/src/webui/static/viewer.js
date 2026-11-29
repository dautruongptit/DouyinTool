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
  ["v_back", "v_fwd", "v_replay"].forEach((id) => { $(id).disabled = !player.getAttribute("src"); });
}

function play(i, autoplay) {
  if (!list[i]) return;
  index = i;
  player.src = "/api/video?rel=" + encodeURIComponent(list[i].rel);
  if (autoplay) player.play().catch(() => {});
  $("v_now").textContent = "#" + list[i].stt + " — " + list[i].name;
  $("v_list").querySelectorAll("li").forEach((li, n) => {
    li.classList.toggle("on", n === i);
    if (n === i) li.scrollIntoView({ block: "nearest" });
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
    li.append(stt, name, info);
    li.classList.toggle("on", i === index);
    li.onclick = () => play(i, true);
    ul.appendChild(li);
  });
  if (!playing) {
    $("v_now").textContent = list.length ? "Bấm một video để xem."
      : (allVideos.length ? "Không có video nào khớp từ khoá." : "Thư mục này chưa có video.");
  }
  buttons();
}

$("v_search").oninput = renderList;

// tab này chỉ có 2 thư mục, em_be đứng đầu
const VIEW_FOLDERS = ["em_be", "video_le"];

async function start(prefer) {
  const have = (await get("/api/folders")).folders || [];
  const folders = VIEW_FOLDERS.filter((f) => have.includes(f));
  folders.forEach((f) => {
    const o = document.createElement("option");
    o.value = o.textContent = f;
    $("v_folder").appendChild(o);
  });
  const pick = folders.includes(prefer) ? prefer : "em_be";   // mặc định mở thư mục Em bé
  if (folders.includes(pick)) $("v_folder").value = pick;
  await loadList();
}

$("v_folder").onchange = () => loadList().catch((e) => { $("v_now").textContent = e.message; });
$("v_prev").onclick = () => play(index - 1, true);
$("v_next").onclick = () => play(index + 1, true);
$("v_back").onclick = () => { player.currentTime = Math.max(0, player.currentTime - 10); };
$("v_fwd").onclick = () => { player.currentTime = Math.min(player.duration || 0, player.currentTime + 10); };
$("v_replay").onclick = () => { player.currentTime = 0; player.play().catch(() => {}); };
player.onended = () => { if ($("v_auto").checked) play(index + 1, true); };

// trang quản trị gọi khi quay lại tab 5: nạp lại danh sách, giữ thư mục đang chọn
window.refreshList = async () => {
  const chosen = $("v_folder").value;
  $("v_folder").innerHTML = "";
  await start(chosen);
};

start().catch((e) => { $("v_now").textContent = "Không tải được danh sách: " + e.message; });
