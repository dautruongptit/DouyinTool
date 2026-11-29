"use strict";
// Thanh điều khiển riêng cho trình phát (dùng ở trang xem video và tab "1b").
// Các nút trước/sau/tua/xem lại/tải/Auto play đã có sẵn trong trang được CHUYỂN vào thanh này (giữ nguyên id,
// nên mã trong viewer.js / app.js không phải đổi).
(() => {
  const svg = (d) => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
  const ICON = {
    play: svg("M7 4l13 8-13 8z"),
    pause: svg("M6 5h4v14H6zM14 5h4v14h-4z"),
    again: svg("M12 5V1.500L7 6l5 4.500V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7z"),
    sound: svg("M3 9v6h4l5 5V4L7 9H3zm13.500 3a4.500 4.500 0 0 0-2.500-4v8a4.500 4.500 0 0 0 2.500-4zM14 3.200v2.100a7 7 0 0 1 0 13.400v2.100a9 9 0 0 0 0-17.600z"),
    mute: svg("M3 9v6h4l5 5V4L7 9H3zm13.400 3L14 9.600 15.400 8.200l2.400 2.400 2.400-2.400 1.400 1.400L19.200 12l2.400 2.400-1.400 1.400-2.400-2.400-2.400 2.400L14 14.400z"),
    gear: svg("M19.400 13a7.500 7.500 0 0 0 0-2l2.100-1.600-2-3.500-2.500 1a7.600 7.600 0 0 0-1.700-1L15 3.300h-4l-.4 2.600a7.600 7.600 0 0 0-1.700 1l-2.500-1-2 3.500L6.600 11a7.500 7.500 0 0 0 0 2l-2.100 1.600 2 3.500 2.500-1c.5.4 1.1.7 1.700 1l.4 2.600h4l.4-2.600a7.600 7.600 0 0 0 1.700-1l2.500 1 2-3.500zM13 15.500a3.500 3.500 0 1 1 0-7 3.500 3.500 0 0 1 0 7z"),
    theater: svg("M3 6h18v12H3zm2 2v8h14V8z"),
    rotate: svg("M7.500 21.500A11 11 0 0 1 1 12.500h1.500a9.500 9.500 0 0 0 4 7zM16.500 2.500A11 11 0 0 1 23 11.500h-1.500a9.500 9.500 0 0 0-4-7zM10.200 3L3 10.200 13.800 21l7.200-7.200zm3.600 15.900L5.100 10.200l5.100-5.100 8.700 8.700z"),
    full: svg("M4 4h6v2H6v4H4zM14 4h6v6h-2V6h-4zM4 14h2v4h4v2H4zM18 14h2v6h-6v-2h4z"),
  };
  const RATES = [0.5, 0.75, 1, 1.25, 1.5, 2];
  const BUFFER_AHEAD = 10;                               // giây video đệm trước khi phát tiếp sau khi nghẽn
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
    const rotate = button("rotate", "Xoay ngang / dọc", ICON.rotate);
    rotate.hidden = true;                               // chỉ hiện khi đang toàn màn hình
    const menu = el("div", "dtp-menu", "<div>Tốc độ</div>");
    menu.hidden = true;
    box.appendChild(menu);

    ["back", "fwd"].forEach((id) => take(id).classList.add("seek"));
    left.append(play, take("prev"), take("next"), take("back"), take("fwd"), take("replay"), sound, volume, time);
    right.append(cc, gear, theater, take("dl"), rotate, full);
    oldRow.remove();

    // công tắc Auto play luôn nằm trong thanh điều khiển, không kèm chữ (di chuột / giữ để xem tên)
    take("auto").setAttribute("aria-label", "Auto play");
    right.insertBefore(autoLabel, right.firstChild);

    // ---- phát, tiếng, thời gian ----
    let holdTimer = 0;
    const toggle = () => {
      if (holdTimer) { release(true); return; }          // đang chờ đệm mà người dùng bấm: phát ngay
      if (video.paused) video.play().catch(() => {}); else video.pause();
    };
    const seek = (s) => {
      if (!isFinite(video.duration)) return;
      video.currentTime = Math.min(video.duration, Math.max(0, video.currentTime + s));
    };
    function paint() {
      if (box.classList.contains("idle")) return;          // thanh đang ẩn thì khỏi vẽ lại (đỡ giật trên máy yếu)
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
    video.addEventListener("pause", () => {
      if (holdTimer) return;                             // tạm dừng để chờ đệm, không phải người dùng dừng
      play.innerHTML = video.ended ? ICON.again : ICON.play;
      busy(false);
      wake();
    });
    video.addEventListener("emptied", () => { play.innerHTML = ICON.play; });
    video.addEventListener("volumechange", () => {
      sound.innerHTML = video.muted || !video.volume ? ICON.mute : ICON.sound;
      volume.value = video.muted ? 0 : video.volume;
    });
    play.onclick = toggle;
    sound.onclick = () => { video.muted = !video.muted; if (!video.muted && !video.volume) video.volume = 0.5; };
    volume.oninput = () => { video.volume = Number(volume.value); video.muted = !video.volume; };

    // ---- kéo thanh thời gian ----
    const rotated = () => box.classList.contains("rot") && matchMedia("(orientation: portrait)").matches;
    const along = (e, r) => (rotated() ? (e.clientY - r.top) / r.height : (e.clientX - r.left) / r.width);
    const seekTo = (e) => {
      const r = track.getBoundingClientRect();
      if (isFinite(video.duration) && r.width && r.height) {
        video.currentTime = Math.min(1, Math.max(0, along(e, r))) * video.duration;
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

    // ---- đang tải: vòng xoay; nghẽn thì đệm trước BUFFER_AHEAD giây rồi mới phát tiếp (đỡ giật liên tục) ----
    const spinner = el("div", "dtp-load");
    spinner.setAttribute("role", "status");
    spinner.setAttribute("aria-label", "Đang tải");
    spinner.hidden = true;
    box.appendChild(spinner);
    video.preload = "auto";
    const busy = (on) => { spinner.hidden = !on; box.classList.toggle("loading", on); };
    const bufferedAhead = () => {
      for (let i = 0; i < video.buffered.length; i++) {
        if (video.buffered.start(i) <= video.currentTime + 0.5 && video.buffered.end(i) >= video.currentTime) {
          return video.buffered.end(i) - video.currentTime;
        }
      }
      return 0;
    };
    function release(play_) {
      clearInterval(holdTimer);
      holdTimer = 0;
      if (play_) video.play().catch(() => busy(false));
    }
    function hold() {
      if (holdTimer || video.seeking || video.paused || video.currentTime < 0.1) return;
      const began = Date.now();
      holdTimer = setInterval(() => {
        const ahead = bufferedAhead(), left = (video.duration || 0) - video.currentTime;
        // đủ đệm, hoặc đã tải tới cuối, hoặc chờ quá lâu (mạng quá yếu) thì phát tiếp
        if (ahead >= Math.min(BUFFER_AHEAD, left - 0.5) || Date.now() - began > 20000) release(true);
      }, 400);
      video.pause();
    }
    video.addEventListener("waiting", () => { busy(true); hold(); });
    video.addEventListener("seeking", () => busy(true));
    video.addEventListener("loadstart", () => busy(!!video.autoplay));
    video.addEventListener("play", () => { if (video.readyState < 3) busy(true); });
    ["playing", "canplay", "seeked", "error"].forEach((n) => video.addEventListener(n, () => { if (!holdTimer) busy(false); }));
    video.addEventListener("emptied", () => { release(false); busy(false); });

    // khung phát cao / thấp theo đúng tỉ lệ video: không viền đen, không cắt hình
    video.addEventListener("loadedmetadata", () => {
      if (!video.videoWidth || !video.videoHeight) return;
      const ratio = video.videoWidth / video.videoHeight, tall = ratio < 1;
      box.style.setProperty("--ratio", ratio.toFixed(4));
      box.classList.add("sized");
      const holder = box.closest(".viewer-play");
      if (holder) holder.classList.toggle("tall", tall);
    });

    // ---- rạp + toàn màn hình ----
    theater.onclick = () => {
      const on = document.querySelector(theaterBox).classList.toggle("theater");
      theater.classList.toggle("on", on);
    };
    // iPhone không cho phóng một khung tuỳ ý lên toàn màn hình (chỉ có trình phát của Apple, mất vuốt/xoay),
    // nên ở đó tự phủ khung phát kín màn hình bằng CSS ("pseudo").
    const isFull = () => document.fullscreenElement === box || box.classList.contains("pseudo");
    function paintFull() {
      const on = isFull();
      box.classList.toggle("is-full", on);
      rotate.hidden = !on;
      if (!on) {
        box.classList.remove("rot");
        try { screen.orientation.unlock(); } catch (e) {}
      }
      wake();
    }
    function pseudo(on) {
      box.classList.toggle("pseudo", on);
      document.body.classList.toggle("dtp-full", on);
      paintFull();
    }
    const fullscreen = () => {
      if (box.classList.contains("pseudo")) return pseudo(false);
      if (document.fullscreenElement) return document.exitFullscreen();
      if (box.requestFullscreen) return box.requestFullscreen().catch(() => pseudo(true));
      pseudo(true);
    };
    full.onclick = fullscreen;
    document.addEventListener("fullscreenchange", paintFull);
    window.addEventListener("popstate", () => { if (box.classList.contains("pseudo")) pseudo(false); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && box.classList.contains("pseudo")) pseudo(false);
    });
    rotate.onclick = async () => {
      if (box.classList.contains("rot")) { box.classList.remove("rot"); return; }
      const portrait = matchMedia("(orientation: portrait)").matches;
      if (document.fullscreenElement === box) {          // Android: xoay hẳn màn hình
        try {
          await screen.orientation.lock(portrait ? "landscape" : "portrait");
          return;
        } catch (e) {
          await document.exitFullscreen().catch(() => {});   // không khoá được thì xoay bằng CSS
          pseudo(true);
        }
      }
      box.classList.add("rot");
    };

    // ---- ẩn thanh khi đang phát; chạm / vuốt trên hình ----
    let hideTimer = 0, lastTap = 0, tapTimer = 0, start = null;
    function wake() {
      box.classList.remove("idle");
      paint();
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
    function changeVideo(next) {                         // vuốt sang trái = video sau, sang phải = video trước
      const b = take(next ? "next" : "prev");
      if (b.disabled) { showFlash(next ? "Hết danh sách" : "Đang ở video đầu"); return; }
      showFlash(next ? "Video sau ⏭" : "⏮ Video trước");
      b.click();
      wake();
    }
    video.addEventListener("pointerdown", (e) => {
      start = e.pointerType === "touch" ? { x: e.clientX, y: e.clientY, t: Date.now() } : null;
    });
    video.addEventListener("pointercancel", () => { start = null; });
    video.addEventListener("pointerup", (e) => {
      if (e.pointerType !== "touch") { toggle(); box.focus({ preventScroll: true }); return; }
      if (!start) return;
      let dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (rotated()) [dx, dy] = [dy, -dx];               // đổi về hệ trục của video đã xoay
      const quick = Date.now() - start.t < 800;
      start = null;
      if (Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy)) {
        clearTimeout(tapTimer);
        if (isFull() && quick) changeVideo(dx < 0);
        return;
      }
      if (Math.abs(dx) > 12 || Math.abs(dy) > 12) return;     // kéo / cuộn, không phải chạm
      const now = Date.now(), x = along(e, video.getBoundingClientRect());
      if (now - lastTap < 300 && (x < 0.38 || x > 0.62)) {   // chạm đúp hai bên: tua
        clearTimeout(tapTimer);
        seek(x < 0.5 ? -10 : 10);
        showFlash(x < 0.5 ? "⏪ 10 giây" : "10 giây ⏩");
        lastTap = now;
        return;
      }
      lastTap = now;
      tapTimer = setTimeout(() => {                      // chạm một lần: phát / tạm dừng
        toggle();
        wake();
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
