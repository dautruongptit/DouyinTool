"use strict";
// Giao diện điện thoại kiểu app xem video (trang khách / tab 5): trang chủ là các thẻ có ảnh, bấm thẻ mở màn xem.
(() => {
  const phone = window.matchMedia("(max-width: 760px)");
  const embedded = new URLSearchParams(location.search).has("embed");
  const body = document.body, player = $("v_player");
  const nav = (name) => document.querySelectorAll(".m-nav [data-nav]").forEach((b) =>
    b.classList.toggle("on", b.dataset.nav === name));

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

  function chooseFolder(name) {
    const sel = $("v_folder");
    if (Array.from(sel.options).some((o) => o.value === name) && sel.value !== name) {
      sel.value = name;
      sel.onchange();
    }
  }
  document.querySelectorAll(".m-nav [data-nav]").forEach((b) => {
    b.onclick = () => {
      goHome();
      if (b.dataset.nav !== "home") chooseFolder(b.dataset.nav);
      nav(b.dataset.nav);
      document.querySelector(".viewer-body").scrollTop = 0;
    };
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
        const back = document.createElement("div"), img = document.createElement("img");
        back.className = "blur";
        back.style.backgroundImage = 'url("' + url + '")';
        img.alt = "";
        img.src = url;
        shot.append(back, img);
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
    seen.disconnect();
    if (phone.matches) document.querySelectorAll("#v_list .shot:empty").forEach((s) => seen.observe(s));
  };
  phone.addEventListener("change", () => { if (!phone.matches) body.classList.remove("watching", "searching"); window.afterRender(); });
  window.afterRender();
})();
