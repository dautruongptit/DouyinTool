// Chạy trên douyin.com: nút "Sub Việt", hỏi máy chủ dần dần và vẽ phụ đề đè lên dải chữ Trung của video.
(() => {
  const POLL_MS = 2000, TICK_MS = 100;
  const AHEAD = 5;                  // đang tạm dừng chờ thì máy chủ phải đi trước ít nhất chừng này giây mới chạy tiếp
  const ID_PATTERNS = [/[?&#]modal_id=(\d{15,21})/, /[?&#](?:vid|aweme_id|item_id)=(\d{15,21})/,
                       /\/(?:video|note|share\/video)\/(\d{15,21})/];
  const videoId = () => {
    for (const p of ID_PATTERNS) { const m = location.href.match(p); if (m) return m[1]; }
    return null;
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const clock = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
  const send = async (message) => {
    try {
      return await chrome.runtime.sendMessage(message);
    } catch (e) {
      return { ok: false, error: "Extension vừa được nạp lại: tải lại trang (F5)." };
    }
  };
  const make = (tag, cls, text) => {
    const n = document.createElement(tag);
    n.className = cls;
    if (text) n.textContent = text;
    return n;
  };

  const bar = make("div", "dtsub-bar"), button = make("button", "dtsub-btn", "Sub Việt");
  const note = make("span", "dtsub-note"), box = make("div", "dtsub-box"), line = make("span", "dtsub-line");
  bar.append(note, button);
  box.append(line);
  box.hidden = true;
  document.body.append(bar, box);

  let run = null;                   // lần bật hiện tại
  const say = (text) => { note.textContent = text || ""; };
  const working = (r) => ["starting", "running", "needs_login"].includes(r.state);

  function mainVideo() {            // video chiếm nhiều chỗ nhất trên màn hình, ưu tiên cái đang chạy
    let best = null, score = 0;
    for (const v of document.querySelectorAll("video")) {
      const r = v.getBoundingClientRect();
      const w = Math.min(r.right, innerWidth) - Math.max(r.left, 0);
      const h = Math.min(r.bottom, innerHeight) - Math.max(r.top, 0);
      const s = w > 0 && h > 0 ? w * h * (v.paused ? 1 : 2) : 0;
      if (s > score) { best = v; score = s; }
    }
    return best;
  }

  function place(video, region) {   // đặt khung chữ đúng lên dải sub Trung, kể cả khi video có viền đen
    const r = video.getBoundingClientRect();
    const vw = video.videoWidth || r.width, vh = video.videoHeight || r.height;
    const cover = getComputedStyle(video).objectFit === "cover";
    const scale = (cover ? Math.max : Math.min)(r.width / vw, r.height / vh);
    const w = vw * scale, h = vh * scale;
    const left = r.left + (r.width - w) / 2, top = r.top + (r.height - h) / 2;
    const full = document.fullscreenElement;
    const host = full && full.tagName !== "VIDEO" ? full : document.body;
    if (box.parentNode !== host) host.append(box);
    Object.assign(box.style, { left: `${left}px`, width: `${w}px`, top: `${top + h * region.top / 100}px`,
                               height: `${h * region.height / 100}px` });
    Object.assign(line.style, { fontSize: `${Math.max(12, h * 0.048)}px`, minWidth: `${w * region.width / 100}px` });
  }

  function resume(r) {
    if (r.held) {
      const v = r.held;
      r.held = null;
      v.play().catch(() => {});
    }
  }

  function turnOff(r, byUser) {
    if (run !== r) return;
    run = null;
    box.hidden = true;
    button.textContent = "Sub Việt";
    if (working(r)) send({ type: "stop", id: r.id });
    if (byUser) { resume(r); say(""); }
  }

  function apply(r, res) {          // trả false = thôi hỏi tiếp
    if (!res || !res.ok) {
      const error = (res && res.error) || "Không rõ lỗi.";
      if (res && res.setup) send({ type: "options" });
      const retry = r.state !== "starting" && !(res && res.status === 401);   // đứt mạng giữa chừng: thử lại
      say(retry ? `${error} Đang thử lại...` : error);
      if (!retry) { r.state = "error"; resume(r); }
      return retry;
    }
    const d = res.data;
    r.state = d.state;
    r.ready = d.ready_until || 0;
    r.region = d.region || r.region;
    r.duration = d.duration || r.duration;
    r.cues.push(...d.cues);
    if (d.state === "running") say(r.ready > 0 ? `Đã có sub đến ${clock(r.ready)}` : `Máy chủ đang chuẩn bị... ${d.message || ""}`);
    else if (d.state === "needs_login") say("Máy chủ cần đăng nhập Douyin: mở web Douyin Tool, bấm 'Màn hình Chrome'.");
    else if (d.state === "done") say(`Đủ sub: ${r.cues.length} câu`);
    else if (d.state === "error") say(`Lỗi trên máy chủ: ${d.error || ""}`);
    else say("Việc trên máy chủ đã dừng. Tắt rồi bật lại Sub Việt để làm lại.");
    return working(r);
  }

  async function turnOn() {
    const id = videoId();
    if (!id) return say("Mở riêng một video (bấm vào video để địa chỉ có mã video) rồi bấm lại.");
    const r = run = { id, state: "starting", cues: [], ready: 0, region: null, duration: 0,
                      wait: true, held: null, override: false };
    button.textContent = "Tắt sub";
    say("Đang gửi video lên máy chủ...");
    const s = await send({ type: "settings" });
    if (run !== r) return;
    r.wait = !s || s.wait !== false;
    let more = apply(r, await send({ type: "start", link: location.href }));
    while (more && run === r) {
      await sleep(POLL_MS);
      if (run !== r) return;
      const res = await send({ type: "state", id, since: r.cues.length });
      if (run !== r) return;
      more = apply(r, res);
    }
  }

  function tick() {
    const r = run;
    if (!r) return;
    if (videoId() !== r.id) {
      turnOff(r, false);
      return say("Đã sang video khác. Bấm Sub Việt để dịch video này.");
    }
    const video = r.held || mainVideo();
    if (!video) { box.hidden = true; return; }
    const t = video.currentTime;
    if (r.held) {
      if (!video.paused) { r.held = null; r.override = true; }      // người xem tự bấm chạy: thôi giữ
      else if (!working(r) || r.ready >= Math.min(t + AHEAD, r.duration || Infinity)) resume(r);
    } else if (r.wait && !r.override && working(r) && !video.paused && t > r.ready - 0.3
               && !(r.duration && r.ready >= r.duration)) {
      video.pause();
      r.held = video;
    }
    const cue = r.region && r.cues.find((c) => t >= c.a && t < c.b);
    box.hidden = !cue;
    if (cue) {
      line.textContent = cue.vi || cue.zh;
      place(video, r.region);
    }
    if (r.duration && video.duration && Math.abs(video.duration - r.duration) > 3 && !r.warned) {
      r.warned = true;
      say("Chú ý: video trên trang dài khác bản máy chủ tải, sub có thể lệch.");
    }
  }

  button.addEventListener("click", () => (run ? turnOff(run, true) : turnOn()));
  setInterval(tick, TICK_MS);
})();
