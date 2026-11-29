"use strict";
// Thanh điều khiển riêng cho trình phát (dùng ở trang xem video và tab "1b").
// Các nút trước/sau/tua/xem lại/tải/Auto play đã có sẵn trong trang được CHUYỂN vào thanh này (giữ nguyên id,
// nên mã trong viewer.js / app.js không phải đổi).
(() => {
  const svg = (d) => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
  const ICON = {
    play: svg("M7 4l13 8-13 8z"),
    pause: svg("M6 5h4v14H6zM14 5h4v14h-4z"),
    sound: svg("M3 9v6h4l5 5V4L7 9H3zm13.500 3a4.500 4.500 0 0 0-2.500-4v8a4.500 4.500 0 0 0 2.500-4zM14 3.200v2.100a7 7 0 0 1 0 13.400v2.100a9 9 0 0 0 0-17.600z"),
    mute: svg("M3 9v6h4l5 5V4L7 9H3zm13.400 3L14 9.600 15.400 8.200l2.400 2.400 2.400-2.400 1.400 1.400L19.200 12l2.400 2.400-1.400 1.400-2.400-2.400-2.400 2.400L14 14.400z"),
    gear: svg("M19.400 13a7.500 7.500 0 0 0 0-2l2.100-1.600-2-3.500-2.500 1a7.600 7.600 0 0 0-1.700-1L15 3.300h-4l-.4 2.600a7.600 7.600 0 0 0-1.700 1l-2.500-1-2 3.500L6.600 11a7.500 7.500 0 0 0 0 2l-2.100 1.600 2 3.500 2.500-1c.5.4 1.1.7 1.700 1l.4 2.600h4l.4-2.600a7.600 7.600 0 0 0 1.700-1l2.500 1 2-3.500zM13 15.500a3.500 3.500 0 1 1 0-7 3.500 3.500 0 0 1 0 7z"),
    theater: svg("M3 6h18v12H3zm2 2v8h14V8z"),
    full: svg("M4 4h6v2H6v4H4zM14 4h6v6h-2V6h-4zM4 14h2v4h4v2H4zM18 14h2v6h-6v-2h4z"),
  };
  const RATES = [0.5, 0.75, 1, 1.25, 1.5, 2];
  const wide = window.matchMedia("(min-width: 761px)");
  const isIOS = /iP(hone|ad|od)/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const players = [];

  const el = (tag, cls, html) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html) e.innerHTML = html;
    return e;
  };
  const button = (cls, label, html) => {
    const b = el("button", "ic " + cls, html);
    b.type = "button";
    b.title = label;
    b.setAttribute("aria-label", label);
    return b;
  };
  const clock = (s) => {
    if (!isFinite(s)) return "0:00";
    s = Math.floor(s);
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (n) => String(n).padStart(2, "0");
    return (h ? h + ":" + two(m) : m) + ":" + two(s % 60);
  };

  function enhance(videoId, prefix, theaterBox) {
    const video = document.getElementById(videoId);
    if (!video) return;
    const take = (id) => document.getElementById(prefix + "_" + id);
    const autoLabel = take("auto").closest("label");
    const autoHome = { parent: autoLabel.parentNode, next: autoLabel.nextSibling };
    const oldRow = take("prev").parentNode;

    autoLabel.title = "Auto play: tự phát video kế tiếp";   // khung hẹp chỉ còn công tắc
    video.controls = false;
    video.setAttribute("playsinline", "");
    const box = el("div", "dtp");
    box.tabIndex = 0;
    box.setAttribute("aria-label", "Trình phát video");
    video.parentNode.insertBefore(box, video);
    box.appendChild(video);

    const flash = el("div", "dtp-flash");
    const bar = el("div", "dtp-bar");
    const track = el("div", "dtp-track", '<div class="buf"></div><div class="done"></div><div class="knob"></div>');
    track.setAttribute("role", "slider");
    track.setAttribute("aria-label", "Thanh thời gian");
    track.tabIndex = 0;
    const row = el("div", "dtp-row");
    const left = el("div", "dtp-side"), right = el("div", "dtp-side end");
    row.append(left, right);
    bar.append(track, row);
    box.append(flash, bar);

    const play = button("play", "Phát / tạm dừng (phím cách)", ICON.play);
    const sound = button("sound", "Tắt / bật tiếng (M)", ICON.sound);
    const volume = el("input", "dtp-vol");
    Object.assign(volume, { type: "range", min: 0, max: 1, step: 0.05, value: 1 });
    volume.setAttribute("aria-label", "Âm lượng");
    if (isIOS) volume.hidden = true;                    // iPhone chỉ chỉnh âm lượng bằng nút cứng
    const time = el("span", "dtp-time", "0:00 / 0:00");
    const cc = button("cc", "Phụ đề (C)", "<b>CC</b>");
    cc.hidden = true;
    const gear = button("gear", "Tốc độ phát", ICON.gear);
    const theater = button("theater", "Chế độ rạp (T)", ICON.theater);
    const full = button("full", "Toàn màn hình (F)", ICON.full);
    const menu = el("div", "dtp-menu", "<div>Tốc độ</div>");
    menu.hidden = true;
    box.appendChild(menu);

    ["back", "fwd"].forEach((id) => take(id).classList.add("seek"));
    left.append(play, take("prev"), take("next"), take("back"), take("fwd"), take("replay"), sound, volume, time);
    right.append(cc, gear, theater, take("dl"), full);
    oldRow.remove();

    function placeAuto() {                              // màn rộng: Auto play trong thanh; điện thoại: chỗ cũ
      if (wide.matches) right.insertBefore(autoLabel, right.firstChild);
      else autoHome.parent.insertBefore(autoLabel, autoHome.parent.contains(autoHome.next) ? autoHome.next : autoHome.parent.firstChild);
    }
    wide.addEventListener("change", placeAuto);
    placeAuto();

    // ---- phát, tiếng, thời gian ----
    const toggle = () => { if (video.paused) video.play().catch(() => {}); else video.pause(); };
    const seek = (s) => {
      if (!isFinite(video.duration)) return;
      video.currentTime = Math.min(video.duration, Math.max(0, video.currentTime + s));
    };
    function paint() {
      const d = video.duration || 0, t = video.currentTime || 0;
      let buffered = 0;
      for (let i = 0; i < video.buffered.length; i++) buffered = Math.max(buffered, video.buffered.end(i));
      track.querySelector(".done").style.width = (d ? (t / d) * 100 : 0) + "%";
      track.querySelector(".knob").style.left = (d ? (t / d) * 100 : 0) + "%";
      track.querySelector(".buf").style.width = (d ? Math.min(100, (buffered / d) * 100) : 0) + "%";
      time.textContent = clock(t) + " / " + clock(d);
      track.setAttribute("aria-valuetext", time.textContent);
    }
    ["timeupdate", "progress", "loadedmetadata", "emptied", "seeked"].forEach((n) => video.addEventListener(n, paint));
    video.addEventListener("play", () => { play.innerHTML = ICON.pause; wake(); });
    video.addEventListener("pause", () => { play.innerHTML = ICON.play; wake(); });
    video.addEventListener("emptied", () => { play.innerHTML = ICON.play; });
    video.addEventListener("volumechange", () => {
      sound.innerHTML = video.muted || !video.volume ? ICON.mute : ICON.sound;
      volume.value = video.muted ? 0 : video.volume;
    });
    play.onclick = toggle;
    sound.onclick = () => { video.muted = !video.muted; if (!video.muted && !video.volume) video.volume = 0.5; };
    volume.oninput = () => { video.volume = Number(volume.value); video.muted = !video.volume; };

    // ---- kéo thanh thời gian ----
    const seekTo = (e) => {
      const r = track.getBoundingClientRect();
      if (isFinite(video.duration) && r.width) {
        video.currentTime = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * video.duration;
      }
    };
    track.addEventListener("pointerdown", (e) => {
      try { track.setPointerCapture(e.pointerId); } catch (err) {}
      seekTo(e);
      track.onpointermove = seekTo;
    });
    track.addEventListener("pointerup", () => { track.onpointermove = null; });
    track.addEventListener("pointercancel", () => { track.onpointermove = null; });

    // ---- tốc độ phát ----
    let rate = 1;
    const setRate = (r) => {
      rate = r;
      video.playbackRate = video.defaultPlaybackRate = r;
      menu.querySelectorAll("button").forEach((b) => b.classList.toggle("on", Number(b.dataset.rate) === r));
    };
    RATES.forEach((r) => {
      const b = el("button", "", r === 1 ? "Bình thường" : r + "x");
      b.type = "button";
      b.dataset.rate = r;
      b.onclick = () => { setRate(r); menu.hidden = true; };
      menu.appendChild(b);
    });
    setRate(1);
    video.addEventListener("loadedmetadata", () => { video.playbackRate = rate; });
    gear.onclick = () => { menu.hidden = !menu.hidden; };
    box.addEventListener("pointerdown", (e) => {
      if (!menu.hidden && !menu.contains(e.target) && !gear.contains(e.target)) menu.hidden = true;
    });

    // ---- phụ đề (nếu video có file .srt) ----
    let ccOn = false, ccFor = "", ccUrl = "", ccTrack = null;
    try { ccOn = localStorage.getItem("dtp_cc") === "1"; } catch (e) {}
    const showCc = () => {
      if (ccTrack) ccTrack.track.mode = ccOn ? "showing" : "disabled";
      cc.classList.toggle("on", ccOn);
      cc.setAttribute("aria-pressed", String(ccOn));
    };
    function clearCc() {
      if (ccTrack) ccTrack.remove();
      if (ccUrl) URL.revokeObjectURL(ccUrl);
      ccTrack = null;
      ccUrl = "";
      cc.hidden = true;
    }
    async function loadCc() {
      const src = video.getAttribute("src") || "";
      if (src === ccFor) return;
      ccFor = src;
      clearCc();
      if (!src) return;
      try {
        const r = await fetch(src.replace("/api/video?", "/api/subs?"));
        if (r.status !== 200 || src !== ccFor) return;
        ccUrl = URL.createObjectURL(new Blob([await r.text()], { type: "text/vtt" }));
        ccTrack = el("track");
        Object.assign(ccTrack, { kind: "subtitles", label: "Phụ đề", srclang: "vi", src: ccUrl });
        video.appendChild(ccTrack);
        cc.hidden = false;
        showCc();
      } catch (e) {}
    }
    new MutationObserver(loadCc).observe(video, { attributes: true, attributeFilter: ["src"] });
    loadCc();
    cc.onclick = () => {
      ccOn = !ccOn;
      try { localStorage.setItem("dtp_cc", ccOn ? "1" : "0"); } catch (e) {}
      showCc();
    };

    // ---- rạp + toàn màn hình ----
    theater.onclick = () => {
      const on = document.querySelector(theaterBox).classList.toggle("theater");
      theater.classList.toggle("on", on);
    };
    const fullscreen = () => {
      if (document.fullscreenElement) return document.exitFullscreen();
      if (box.requestFullscreen) return box.requestFullscreen().catch(() => {});
      if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();   // iPhone: trình phát của Apple
    };
    full.onclick = fullscreen;

    // ---- ẩn thanh khi đang phát; chạm / nhấp lên hình ----
    let hideTimer = 0, lastTap = 0, tapTimer = 0;
    function wake() {
      box.classList.remove("idle");
      clearTimeout(hideTimer);
      if (!video.paused) hideTimer = setTimeout(() => { if (menu.hidden) box.classList.add("idle"); }, 2800);
    }
    box.addEventListener("pointermove", (e) => { if (e.pointerType !== "touch") wake(); });
    bar.addEventListener("pointerdown", wake);
    const showFlash = (text) => {
      flash.textContent = text;
      flash.classList.remove("show");
      void flash.offsetWidth;                            // chạy lại hiệu ứng
      flash.classList.add("show");
    };
    video.addEventListener("pointerup", (e) => {
      if (e.pointerType !== "touch") { toggle(); box.focus({ preventScroll: true }); return; }
      const now = Date.now(), r = video.getBoundingClientRect(), x = (e.clientX - r.left) / r.width;
      if (now - lastTap < 300 && (x < 0.38 || x > 0.62)) {   // chạm đúp hai bên: tua
        clearTimeout(tapTimer);
        seek(x < 0.5 ? -10 : 10);
        showFlash(x < 0.5 ? "⏪ 10 giây" : "10 giây ⏩");
        lastTap = now;
        return;
      }
      lastTap = now;
      const hidden = box.classList.contains("idle");
      tapTimer = setTimeout(() => {
        if (hidden || video.paused) wake(); else box.classList.add("idle");
      }, 300);
    });
    video.addEventListener("dblclick", () => { if (matchMedia("(pointer: fine)").matches) fullscreen(); });

    players.push({ box, video, toggle, seek, fullscreen, sound, theater, cc, wake });
    paint();
  }

  // ---- phím tắt: áp dụng cho trình phát đang hiện trên màn hình ----
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t.closest && t.closest("input, textarea, select")) return;
    // đang toàn màn hình thì offsetParent rỗng, nên kiểm bằng khung hiển thị thật
    const p = players.find((x) => x.box.getClientRects().length > 0 && x.video.getAttribute("src"));
    if (!p) return;
    const key = e.key.toLowerCase();
    if (key === " " && t.closest && t.closest("button, a")) return;   // phím cách trên nút = bấm nút
    const act = {
      " ": p.toggle, k: p.toggle,
      arrowleft: () => p.seek(-10), arrowright: () => p.seek(10),
      f: p.fullscreen, m: () => p.sound.click(),
      t: () => { if (wide.matches) p.theater.click(); },
      c: () => { if (!p.cc.hidden) p.cc.click(); },
    }[key];
    if (act) { e.preventDefault(); act(); p.wake(); }
  });

  enhance("v_player", "v", ".viewer-body");
  enhance("l_player", "p", "#t1b .split");   // tab 1b: video l_player, nút p_*
})();
