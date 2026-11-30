"use strict";
// Giao diện điện thoại kiểu app xem video (trang khách / tab 5): trang chủ là các thẻ có ảnh, bấm thẻ mở màn xem.
(() => {
  const phone = window.matchMedia("(max-width: 760px)");
  const embedded = new URLSearchParams(location.search).has("embed");
  const body = document.body, player = $("v_player");
  window.openWatch = () => {
    if (!phone.matches || body.classList.contains("watching")) return;
    body.classList.add("watching");
    if (!embedded) history.pushState({ watch: 1 }, "");     // nút Back của máy quay về danh sách
    document.querySelector(".viewer-body").scrollTop = 0;
  };
  function closeWatch() {
    body.classList.remove("watching");
    player.pause();
  }
  const goHome = () => {
    if (!body.classList.contains("watching")) return;
    if (!embedded && history.state && history.state.watch) history.back();
    else closeWatch();
  };
  window.addEventListener("popstate", closeWatch);
  $("m_back").onclick = goHome;

  $("m_search").onclick = () => {
    goHome();
    const on = body.classList.toggle("searching");
    if (on) { $("v_search").focus(); } else { $("v_search").value = ""; $("v_search").oninput(); }
  };

  // ---- thanh dưới: Trang chủ (luôn là Em bé) · nút thư mục mở danh sách · Đăng nhập ----
  const HOME_FOLDER = "em_be";
  const SHORT = { "Video TH97": "TH97", "VocabImage Studio": "Vocab" };               // tên ngắn cho vừa thanh dưới
  const sel = $("v_folder"), menu = $("m_folders"), folderButton = $("m_folder");
  const homeButton = document.querySelector('.m-nav [data-nav="home"]');
  const label = (option) => SHORT[option.value] || option.textContent;

  function paintNav() {
    const now = Array.from(sel.options).find((o) => o.value === sel.value);
    if (!now) return;
    $("m_folder_name").textContent = label(now);
    homeButton.classList.toggle("on", now.value === HOME_FOLDER);
    folderButton.classList.toggle("on", now.value !== HOME_FOLDER);
  }
  function showMenu(open) {
    menu.hidden = !open;
    folderButton.setAttribute("aria-expanded", String(open));
    if (!open) return;
    menu.innerHTML = "";                                // dựng từ danh sách thật, thêm thư mục là tự có
    Array.from(sel.options).forEach((o) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "menuitem");
      b.textContent = o.textContent;
      b.classList.toggle("on", o.value === sel.value);
      b.onclick = () => { showMenu(false); goHome(); chooseFolder(o.value); };
      menu.appendChild(b);
    });
  }
  function chooseFolder(name) {
    if (Array.from(sel.options).some((o) => o.value === name) && sel.value !== name) {
      sel.value = name;
      sel.onchange();
    }
    paintNav();
    document.querySelector(".viewer-body").scrollTop = 0;
  }
  folderButton.onclick = () => showMenu(menu.hidden);
  homeButton.onclick = () => { showMenu(false); goHome(); chooseFolder(HOME_FOLDER); };
  document.addEventListener("pointerdown", (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !folderButton.contains(e.target)) showMenu(false);
  });

  // ---- ảnh thu nhỏ + thời lượng: chỉ tải khi thẻ sắp hiện ra, và chỉ trên điện thoại ----
  const clock = (s) => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  async function fill(shot) {
    try {
      const q = "rel=" + encodeURIComponent(shot.dataset.rel);
      const r = await fetch("/api/meta?" + q);
      if (!r.ok) return;
      const m = await r.json();
      if (m.thumb) {
        const url = "/api/thumb?" + q;
        const img = document.createElement("img");
        img.alt = "";
        img.decoding = "async";
        img.src = url;
        shot.appendChild(img);
      }
      if (m.dur) {
        const badge = document.createElement("span");
        badge.textContent = clock(m.dur);
        shot.appendChild(badge);
      }
    } catch (e) {}
  }
  const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (e.isIntersecting) { seen.unobserve(e.target); fill(e.target); }
  }), { rootMargin: "300px" });
  window.afterRender = () => {
    paintNav();
    seen.disconnect();
    if (phone.matches) document.querySelectorAll("#v_list .shot:empty").forEach((s) => seen.observe(s));
  };
  phone.addEventListener("change", () => { if (!phone.matches) body.classList.remove("watching", "searching"); window.afterRender(); });
  window.afterRender();
})();
