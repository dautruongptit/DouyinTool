"""Đăng video lên trang TikTok cá nhân bằng cách điều khiển Chrome thật (Playwright) trên trang TikTok Studio.
Không cần ứng dụng trên TikTok for Developers. Không có giao diện: dùng chung cho tool Auto Tiktok (Windows) và tab
"Đăng TikTok" của bản web (server Ubuntu: Chrome trên màn ảo Xvfb, xem qua noVNC).

Chrome dùng một hồ sơ riêng (thư mục `profile`): bạn tự đăng nhập TikTok trong cửa sổ đó một lần, tool không biết mật
khẩu. Cửa sổ Chrome luôn hiện để bạn thấy tool làm gì và tự xử lý captcha nếu có.

Trang TikTok hay đổi giao diện: mọi chỗ tool tìm trên trang nằm trong SEL / TEXT ở dưới để sửa một nơi. Gặp lỗi thì tool
lưu ảnh chụp + mã trang vào thư mục `dump_dir` để xem lại."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload?from=upload"
DONE_URL = "/tiktokstudio/content"                     # đăng xong TikTok chuyển sang trang quản lý video

SEL = dict(
    file='input[type="file"]',
    editor='div[contenteditable="true"]',
    post='button[data-e2e="post_video_button"]',
    combobox='[role="combobox"], button, div[class*="select"]',
    tour='.react-joyride__overlay, .react-joyride__tooltip, [data-test-id="overlay"]',   # bảng giới thiệu tính năng mới
    tour_skip='[data-test-id="button-skip"]',
    tour_close='[data-test-id="button-close"]',
    tour_next='[data-test-id="button-primary"]',
    visibility='[data-e2e="video_visibility_container"] [role="combobox"]',   # đã xem trên trang thật 06/12/2026
    option='.Select__item, [role="option"]',
    status='[data-e2e="upload_status_container"]',
    # trình sửa video > Sounds (đã xem trên trang thật 08/12/2026). Mỗi bài có 2 nút: Bookmark (bỏ/thêm Yêu thích —
    # KHÔNG BAO GIỜ bấm) và PlusBold (gắn bài vào video).
    sound_item=".MusicPanelMusicItem__container",
    sound_title=".MusicPanelMusicItem__infoBasicTitle",
    sound_add='button:has([data-icon="PlusBold"])',
    sound_input=".PropSettingInput__input",
)
TEXT = dict(
    post=("Post", "Đăng"),
    post_now=("Post now", "Đăng ngay"),
    uploaded=("Uploaded", "Đã tải lên"),
    done=("Your video has been uploaded", "Video của bạn đã được tải lên", "Đã đăng video", "Manage your posts",
          "Quản lý bài đăng"),
    privacy=("Who can see this post", "Who can watch this video", "Ai có thể xem bài đăng này", "Ai có thể xem video này"),
    dismiss=("Skip", "Got it", "Not now", "Close", "Done", "Bỏ qua", "Đã hiểu", "Để sau", "Đóng", "Xong"),
    # ảnh bìa: CHƯA xem trên trang thật, đoán theo chữ hiện trên TikTok Studio (sai thì vẫn đăng, chỉ thiếu bìa)
    cover=("Edit cover", "Select cover", "Chỉnh sửa ảnh bìa", "Sửa ảnh bìa", "Chọn ảnh bìa"),
    cover_upload=("Upload cover", "Upload image", "Tải ảnh bìa lên", "Tải lên ảnh bìa", "Tải ảnh lên"),
    cover_ok=("Confirm", "Save", "Done", "Xác nhận", "Lưu", "Xong"),
    sounds=("Sounds", "Âm thanh"),                            # nút mở trình sửa ở ngay khung xem trước
    favorites=("Favorites", "Yêu thích"),
    volume=("Volume", "Âm lượng"),
    editor_save=("Save", "Lưu"),
    editor_cancel=("Cancel", "Hủy", "Huỷ"),
    discard=("Discard", "Bỏ"),
)
SOUND_RANDOM = {"ngẫu nhiên", "ngau nhien", "random", "yêu thích", "yeu thich", "bất kỳ", "bat ky", "*"}
SOUND_DB = -10                                                # âm lượng nhạc TikTok mặc định (dB, 0 = giữ nguyên)
PRIVACY = {"PUBLIC_TO_EVERYONE": ("Everyone", "Mọi người", "Công khai"),
           "MUTUAL_FOLLOW_FRIENDS": ("Friends", "Bạn bè"),
           "SELF_ONLY": ("Only you", "Chỉ mình bạn", "Chỉ bạn", "Riêng tư")}
LOGIN_WAIT = 600
UPLOAD_WAIT = 1800
POST_WAIT = 240
MANUAL_WAIT = 1800


CHROME_PATHS = [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
                r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"]


class Stopped(Exception):
    pass


class BrowserFatal(RuntimeError):
    """Lỗi làm các video sau cũng hỏng (chưa đăng nhập, không mở được Chrome)."""


def caption_parts(text):
    """Chia chú thích thành (kiểu, chữ): "text" gõ thẳng, "tag" là hashtag / @nhắc tên (gõ từng chữ rồi chờ ô gợi ý),
    "line" là xuống dòng."""
    parts = []
    for n, line in enumerate((text or "").split("\n")):
        if n:
            parts.append(("line", ""))
        for piece in re.split(r"([#@][^\s#@]+)", line):
            if piece:
                parts.append(("tag" if piece[0] in "#@" and len(piece) > 1 else "text", piece))
    return parts


COUNT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(k|m|b|n|nghìn|ngàn|tr|triệu|t|tỷ|tỉ)?\b", re.I)
UNIT = {"k": 1e3, "n": 1e3, "nghìn": 1e3, "ngàn": 1e3, "m": 1e6, "tr": 1e6, "triệu": 1e6, "b": 1e9, "t": 1e9,
        "tỷ": 1e9, "tỉ": 1e9}
# Đọc ô gợi ý hashtag đang mở: mỗi gợi ý -> [chỉ số, "#tên", chữ cả dòng]. Chưa biết chắc cấu trúc trang nên tìm rộng:
# phần tử nhỏ nhất nhìn thấy được, chữ bắt đầu bằng "#" và có con số (lượt xem / bài đăng).
SUGGEST_JS = r"""(typed) => {
  const ed = document.querySelector('div[contenteditable="true"]');
  const seen = new Set(); const out = [];
  const els = Array.from(document.querySelectorAll('[role="option"], li, div, span'));
  for (const el of els) {
    if (ed && ed.contains(el)) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || r.height > 120) continue;
    const t = (el.innerText || '').trim();
    if (!/^#[^\s#]+/.test(t) || !/\d/.test(t) || t.length > 120) continue;
    if (Array.from(el.children).some(c => (c.innerText || '').trim() === t)) continue;   // lấy phần tử trong cùng có đủ chữ
    const name = t.match(/^#[^\s#]+/)[0];
    if (seen.has(name)) continue;
    seen.add(name); el.setAttribute('data-dt-tag', String(out.length)); out.push([out.length, name, t]);
  }
  return out;
}"""


MIN_EXTEND = 7                                               # hashtag ít hơn chừng này chữ thì chỉ nhận đúng nó


def parse_count(text):
    """"#hoathinh 12.5M views" -> 12500000 (số lớn nhất trong dòng, sau tên hashtag). Không có số -> 0."""
    rest = re.sub(r"^#[^\s#]+", "", text or "")
    best = 0
    for num, unit in COUNT_RE.findall(rest):
        value = float(num.replace(",", ".")) if unit else float(num.replace(",", "").replace(".", ""))
        best = max(best, value * UNIT.get((unit or "").lower(), 1))
    return int(best)


def best_tag(typed, items):
    """Chọn gợi ý nhiều lượt xem / bài đăng nhất. items: [(chỉ số, "#tên", chữ cả dòng)]. -> (chỉ số, "#tên") hoặc None.
    Chỉ nhận gợi ý cùng gốc với chữ đã gõ (bắt đầu bằng chữ đã gõ) để không đổi sang hashtag khác nghĩa."""
    key = typed.lstrip("#").lower()
    longer_ok = len(key) >= MIN_EXTEND                       # hashtag ngắn (#hai) không đổi sang #hair, #haiphong...
    good = [(parse_count(t), i, name) for i, name, t in items
            if name.lstrip("#").lower() == key or (longer_ok and name.lstrip("#").lower().startswith(key))]
    good = [g for g in good if g[0] > 0]
    if not good:
        return None
    count, i, name = max(good)
    return i, name


def sound_norm(text):
    """Tên bài -> chữ thường không dấu, chỉ giữ chữ và số ("3 1 0 7 - 2" -> "31072") để so tên cho dễ."""
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text.lower() if c.isalnum() and not unicodedata.combining(c))


def choose_sound(want, titles, key=""):
    """Chọn bài trong danh sách Yêu thích. want: 'ngẫu nhiên' (bốc một bài, cố định theo `key` = mỗi video một bài)
    hoặc tên bài, nhiều tên cách nhau bằng '|' (bốc một trong các bài tìm thấy). -> chỉ số trong titles, hoặc None."""
    import hashlib
    want = str(want or "").strip()
    if not want or not titles:
        return None
    seed = int(hashlib.md5(str(key).encode("utf-8")).hexdigest(), 16)
    if want.lower() in SOUND_RANDOM:
        return seed % len(titles)
    names = [sound_norm(t) for t in titles]
    found = []
    for part in want.split("|"):
        w = sound_norm(part)
        if not w:
            continue
        hit = next((i for i, n in enumerate(names) if n == w), None)
        if hit is None:
            hit = next((i for i, n in enumerate(names) if n.startswith(w)), None)
        if hit is None:
            hit = next((i for i, n in enumerate(names) if w in n), None)
        if hit is not None and hit not in found:
            found.append(hit)
    return found[seed % len(found)] if found else None


def same_text(a, b):
    """Chú thích trên trang có giống chú thích muốn đăng không (bỏ qua khoảng trắng)."""
    return re.sub(r"\s+", "", a or "") == re.sub(r"\s+", "", b or "")


def find_chrome():
    for raw in CHROME_PATHS:
        path = Path(os.path.expandvars(raw))
        if path.is_file():
            return path
    return None


def debug_address(port):
    return f"http://127.0.0.1:{int(port)}"


def debug_running(port, timeout=2):
    """Có Chrome nào đang mở cổng điều khiển `port` trên máy này không. -> tên phiên bản, hoặc None."""
    try:
        with urllib.request.urlopen(f"{debug_address(port)}/json/version", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")).get("Browser") or "Chrome"
    except Exception:
        return None


def launch_debug_chrome(port, profile, url=UPLOAD_URL, headless=False, wait=20):
    """Mở Chrome thường (không do Playwright mở) với cổng điều khiển `port`, chỉ nghe trên 127.0.0.1, dùng thư mục hồ sơ
    `profile` riêng của tool. Chrome mới (từ bản 136) không cho mở cổng này trên hồ sơ Chrome bạn dùng hằng ngày.
    -> (tiến trình hoặc None nếu Chrome đã mở sẵn, tên phiên bản)."""
    running = debug_running(port)
    if running:
        return None, running
    chrome = find_chrome()
    if not chrome:
        raise BrowserFatal("Không tìm thấy Google Chrome hay Microsoft Edge trên máy.")
    args = [str(chrome), f"--remote-debugging-port={int(port)}", "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check"]
    if headless:
        args.append("--headless=new")
    proc = subprocess.Popen(args + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + wait
    while time.time() < end:
        version = debug_running(port, timeout=1)
        if version:
            return proc, version
        if proc.poll() is not None and not headless:
            break
        time.sleep(0.5)
    raise BrowserFatal(f"Chrome đã mở nhưng không mở cổng {port}. Thường do cửa sổ Chrome của tool (hồ sơ này) đang "
                       f"mở sẵn mà không có cổng: đóng nó rồi bấm lại.")


class Studio:
    """Mở Chrome với hồ sơ riêng; dùng trong `with`. Một phiên đăng được nhiều video.
    cdp="http://127.0.0.1:9222": không tự mở Chrome mà nối vào Chrome bạn đã mở sẵn với cổng đó; xong việc chỉ đóng
    thẻ tool mở, Chrome vẫn để nguyên."""

    def __init__(self, profile, log, stop, channel="chrome", url=UPLOAD_URL, done_url=DONE_URL, headless=False,
                 dump_dir=None, cdp=None, login_wait=LOGIN_WAIT, popular_tags=False):
        self.profile, self.log, self.stop, self.channel = str(profile), log, stop, channel or "chrome"
        self.popular_tags = popular_tags                # True: gõ hashtag thì chọn gợi ý nhiều lượt xem nhất. Mặc định TẮT:
                                                        # đăng đúng hashtag ghi trong lịch (gợi ý hay đổi nghĩa, vd #hoathinh -> #hoathinhtrungquoc)
        self.expected, self.used_tags = None, []
        self.login_wait = login_wait
        self.url, self.done_url, self.headless, self.dump_dir = url, done_url, headless, dump_dir
        self.cdp = cdp
        self.pw = self.ctx = self.page = self.browser = None

    def _attach(self):
        try:
            self.browser = self.pw.chromium.connect_over_cdp(self.cdp, timeout=15000)
        except Exception as e:
            self.pw.stop()
            raise BrowserFatal(f"Không nối được vào Chrome ở {self.cdp}. Bấm 'Mở Chrome cổng ...' trước (Chrome phải mở "
                               f"bằng nút đó, hoặc tự mở kèm --remote-debugging-port). "
                               f"({str(e).splitlines()[0][:160]})")
        self.ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
        self.page = self.ctx.new_page()                      # thẻ riêng của tool, không đụng thẻ bạn đang xem
        self.page.set_default_timeout(15000)
        return self

    def __enter__(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise BrowserFatal("Thiếu thư viện Playwright. Mở PowerShell chạy: python -m pip install playwright")
        self.pw = sync_playwright().start()
        if self.cdp:
            return self._attach()
        args = ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                "--disable-background-timer-throttling"]
        last = None
        for channel in dict.fromkeys([self.channel, "chrome", "msedge"]):
            try:
                self.ctx = self.pw.chromium.launch_persistent_context(
                    self.profile, channel=channel, headless=self.headless, viewport={"width": 1280, "height": 900},
                    args=args)
                break
            except Exception as e:                            # máy không có Chrome thì thử Edge
                last = e
        if not self.ctx:
            self.pw.stop()
            raise BrowserFatal(f"Không mở được Chrome / Edge. Nếu đang mở cửa sổ Chrome của Auto Tiktok thì đóng lại. "
                               f"({str(last).splitlines()[0][:200]})")
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.set_default_timeout(15000)
        return self

    def __exit__(self, *exc):
        if self.cdp:                                          # Chrome của bạn: chỉ đóng thẻ của tool rồi ngắt nối
            steps = (lambda: self.page.close(), lambda: self.pw.stop())
        else:
            steps = (lambda: self.ctx.close(), lambda: self.pw.stop())
        for fn in steps:
            try:
                fn()
            except Exception:
                pass
        return False

    # ---------------------------------------------------------------- tìm trên trang (cả trong khung con)
    def _all(self, selector):
        for frame in self.page.frames:
            try:
                loc = frame.locator(selector)
                if loc.count():
                    yield loc
            except Exception:
                continue

    def find(self, selector, visible=False):
        for loc in self._all(selector):
            for i in range(loc.count()):
                el = loc.nth(i)
                try:
                    if not visible or el.is_visible():
                        return el
                except Exception:
                    continue
        return None

    def find_text(self, texts, exact=False):
        for frame in self.page.frames:
            for t in texts:
                try:
                    loc = frame.get_by_text(t, exact=exact)
                    for i in range(loc.count()):
                        if loc.nth(i).is_visible():
                            return loc.nth(i)
                except Exception:
                    continue
        return None

    def wait(self, check, seconds, step=0.5):
        """Chờ tới khi check() trả giá trị khác None/False; bấm Dừng là thôi. Hết giờ trả None."""
        end = time.time() + seconds
        while time.time() < end:
            if self.stop.is_set():
                raise Stopped()
            try:
                got = check()
            except Stopped:
                raise
            except Exception:
                got = None
            if got:
                return got
            self.page.wait_for_timeout(int(step * 1000))
        return None

    def dump(self, name):
        """Lưu ảnh chụp và mã trang lúc lỗi để sửa tool. -> đường dẫn ảnh, hoặc None."""
        if not self.dump_dir:
            return None
        try:
            d = Path(self.dump_dir)
            d.mkdir(parents=True, exist_ok=True)
            stem = d / f"{time.strftime('%Y%m%d_%H%M%S')}_{re.sub(r'[^0-9A-Za-z_-]+', '_', name)[:40]}"
            self.page.screenshot(path=str(stem.with_suffix(".png")), full_page=True)
            stem.with_suffix(".html").write_text(self.page.content(), encoding="utf-8")
            return stem.with_suffix(".png")
        except Exception:
            return None

    # ---------------------------------------------------------------- các bước
    def open_upload(self):
        """Tới trang đăng video; chưa đăng nhập thì chờ bạn tự đăng nhập trong cửa sổ Chrome (tối đa 10 phút)."""
        self.page.goto(self.url, wait_until="domcontentloaded")
        if self.wait(lambda: self.find(SEL["file"]), 20):
            return
        if self.login_wait < 60:
            self.dump("chua_dang_nhap")
            raise BrowserFatal("Chưa đăng nhập TikTok (không vào được trang đăng video). Bấm nút đăng nhập TikTok rồi "
                               "đăng nhập trong cửa sổ / màn hình Chrome.")
        self.log(f"Chưa vào được trang đăng video: hãy ĐĂNG NHẬP TikTok trong cửa sổ Chrome vừa mở (làm cả captcha "
                 f"nếu có; quét mã QR bằng app TikTok là nhanh nhất). Tool chờ tối đa {self.login_wait // 60} phút.")
        state = {"last": time.time()}

        def ready():
            if self.find(SEL["file"]):
                return True
            url = self.page.url
            if "login" not in url and "/tiktokstudio/upload" not in url and time.time() - state["last"] > 20:
                state["last"] = time.time()                    # đăng nhập xong TikTok đưa về trang khác: quay lại
                self.page.goto(self.url, wait_until="domcontentloaded")
            return False

        if not self.wait(ready, self.login_wait, step=1):
            self.dump("chua_dang_nhap")
            raise BrowserFatal("Chưa đăng nhập TikTok (hết thời gian chờ). Bấm nút đăng nhập TikTok rồi thử lại.")
        self.log("Đã vào trang đăng video của TikTok.")

    def post_button(self):
        btn = self.find(SEL["post"], visible=True)
        if btn:
            return btn
        for frame in self.page.frames:
            for t in TEXT["post"]:
                try:
                    loc = frame.get_by_role("button", name=re.compile(rf"^\s*{re.escape(t)}\s*$"))
                    if loc.count() and loc.first.is_visible():
                        return loc.first
                except Exception:
                    continue
        return None

    def post_ready(self):
        btn = self.post_button()
        if not btn:
            return False
        try:
            off = (btn.get_attribute("aria-disabled") == "true" or btn.get_attribute("data-disabled") == "true"
                   or not btn.is_enabled())
        except Exception:
            return False
        return not off

    def close_popups(self):
        """Tắt bảng hướng dẫn tính năng mới (react-joyride) và hộp thông báo che trang, nếu có. -> số lần đã bấm."""
        clicked = 0
        for _ in range(12):
            if not self.find(SEL["tour"], visible=True):
                break
            btn = None
            for key in ("tour_skip", "tour_close", "tour_next"):
                btn = self.find(SEL[key], visible=True)
                if btn:
                    break
            btn = btn or self.find_text(TEXT["dismiss"], exact=True)
            try:
                if btn:
                    btn.click(timeout=3000)
                else:
                    self.page.keyboard.press("Escape")
            except Exception:
                self.page.keyboard.press("Escape")
            clicked += 1
            self.page.wait_for_timeout(500)
        if self.find(SEL["tour"], visible=True):                # vẫn còn: gỡ lớp phủ hướng dẫn khỏi trang
            self.page.evaluate("() => document.querySelectorAll('#react-joyride-portal, .react-joyride__overlay, "
                               ".react-joyride__spotlight, [class*=\"__floater\"]').forEach(e => e.remove())")
            clicked += 1
        return clicked

    def type_caption(self, caption):
        editor = self.wait(lambda: self.find(SEL["editor"], visible=True), 60)
        if not editor:
            raise RuntimeError("Không thấy ô chú thích trên trang.")
        self.close_popups()
        editor.click()
        kb = self.page.keyboard
        kb.press("Control+A")
        kb.press("Delete")
        parts = caption_parts(caption)
        final = {}
        self.used_tags = []
        for n, (kind, text) in enumerate(parts):
            if self.stop.is_set():
                raise Stopped()
            if kind == "line":
                kb.press("Enter")
            elif kind == "tag":                               # gõ từng chữ để TikTok nhận hashtag, chờ ô gợi ý rồi cách
                kb.type(text, delay=60)
                self.page.wait_for_timeout(1500)
                after = parts[n + 1] if n + 1 < len(parts) else None
                chosen = self.pick_tag(text) if text.startswith("#") and self.popular_tags else None
                if chosen:
                    final[n] = chosen
                    self.page.wait_for_timeout(500)
                if not (after and after[0] == "text" and after[1][:1].isspace()):
                    kb.type(" ")                              # dấu cách đóng ô gợi ý (Enter sẽ chọn gợi ý)
            else:
                kb.type(text, delay=15)
        self.page.wait_for_timeout(1000)
        self.expected = "".join("\n" if k == "line" else final.get(n, t) for n, (k, t) in enumerate(parts))
        try:
            return editor.inner_text()
        except Exception:
            return ""

    def pick_tag(self, typed):
        """Ô gợi ý hashtag đang mở: bấm gợi ý nhiều lượt xem / bài đăng nhất (cùng gốc chữ đã gõ). -> "#tên" đã chọn,
        hoặc None (không có gợi ý / không đọc được số: giữ hashtag đã gõ)."""
        try:
            items = self.page.evaluate(SUGGEST_JS, typed) or []
            pick = best_tag(typed, items)
            if not pick:
                return None
            i, name = pick
            self.page.locator(f'[data-dt-tag="{i}"]').first.click(timeout=3000)
        except Exception as e:
            self.log(f"   không chọn được gợi ý hashtag {typed} ({type(e).__name__}): giữ như đã gõ.")
            return None
        if name.lower() != typed.lower():
            self.log(f"   hashtag {typed} -> {name} (nhiều lượt xem hơn)")
        self.used_tags.append(name)
        return name

    def set_privacy(self, privacy):
        """Chọn 'Ai có thể xem'. -> True nếu chọn được và kiểm tra lại đúng."""
        names = PRIVACY.get(privacy)
        if not names:
            return False
        self.close_popups()
        box = self.find(SEL["visibility"], visible=True)
        if not box:
            label = self.find_text(TEXT["privacy"])
            if not label:
                return False
            box = label.locator("xpath=following::*[@role='combobox' or self::button][1]")
        try:
            box.click()
            self.page.wait_for_timeout(600)
            option = None
            for loc in self._all(SEL["option"]):              # mỗi lựa chọn: dòng đầu là tên (Friends / Only you...)
                for i in range(loc.count()):
                    el = loc.nth(i)
                    if el.is_visible() and (el.inner_text() or "").strip().splitlines()[:1] and \
                            (el.inner_text() or "").strip().splitlines()[0].strip() in names:
                        option = el
                        break
                if option:
                    break
            for frame in ([] if option else self.page.frames):
                for n in names:
                    loc = frame.get_by_role("option", name=n)
                    if loc.count() and loc.first.is_visible():
                        option = loc.first
                        break
                    loc = frame.get_by_text(n, exact=True)
                    for i in range(loc.count()):
                        if loc.nth(i).is_visible():
                            option = loc.nth(i)
                            break
                    if option:
                        break
                if option:
                    break
            if not option:
                self.page.keyboard.press("Escape")
                return False
            option.click()
            self.page.wait_for_timeout(500)
            return any(n in (box.inner_text() or "") for n in names)
        except Exception:
            return False

    def posted(self):
        if self.done_url in self.page.url:
            return "url"
        return "text" if self.find_text(TEXT["done"]) else None

    def set_cover(self, image):
        """Đặt ảnh bìa bằng file ảnh (thumbnail gốc). -> True nếu làm xong các bước. Không ném lỗi: thiếu bìa vẫn đăng."""
        try:
            self.close_popups()
            btn = self.find_text(TEXT["cover"])
            if not btn:
                self.log("   không thấy nút sửa ảnh bìa: giữ bìa TikTok tự chọn.")
                return False
            btn.click()
            self.page.wait_for_timeout(1500)
            tab = self.find_text(TEXT["cover_upload"])
            if tab:
                tab.click()
                self.page.wait_for_timeout(800)
            box = None
            for loc in self._all('input[type="file"][accept*="image"]'):
                if loc.count():
                    box = loc.first
            if not box:
                self.log("   không thấy chỗ tải ảnh bìa lên: giữ bìa TikTok tự chọn.")
                self.page.keyboard.press("Escape")
                return False
            box.set_input_files(str(image))
            self.page.wait_for_timeout(3000)
            ok = self.find_text(TEXT["cover_ok"], exact=True)
            if not ok:
                self.log("   không thấy nút xác nhận ảnh bìa.")
                self.page.keyboard.press("Escape")
                return False
            ok.click()
            self.page.wait_for_timeout(1500)
            self.log(f"   đã đặt ảnh bìa {Path(image).name}")
            return True
        except Exception as e:
            self.log(f"   không đặt được ảnh bìa ({type(e).__name__}): giữ bìa TikTok tự chọn.")
            try:
                self.page.keyboard.press("Escape")
            except Exception:
                pass
            return False

    # ---------------------------------------------------------------- nhạc TikTok (danh sách Yêu thích)
    def _button(self, texts):
        """Nút đang hiện có tên đúng một trong `texts` (không nhầm 'Save' với 'Save draft')."""
        for frame in self.page.frames:
            for t in texts:
                try:
                    loc = frame.get_by_role("button", name=re.compile(rf"^\s*{re.escape(t)}\s*$"))
                    for i in range(loc.count()):
                        if loc.nth(i).is_visible():
                            return loc.nth(i)
                except Exception:
                    continue
        return None

    def sound_titles(self):
        """Tab Yêu thích đang mở: cuộn khung danh sách tới hết (chỉ cuộn, không rê chuột / bấm vào bài nào) -> tên bài."""
        read = (f"() => [...document.querySelectorAll('{SEL['sound_item']}')].map(e => "
                f"((e.querySelector('{SEL['sound_title']}') || {{}}).innerText || '').trim())")
        scroll = (f"() => {{ let n = document.querySelector('{SEL['sound_item']}'); "
                  "while (n && n.scrollHeight <= n.clientHeight + 5) n = n.parentElement; "
                  "if (n) n.scrollTop = n.scrollHeight; }")
        last, same = -1, 0
        for _ in range(60):
            if self.stop.is_set():
                raise Stopped()
            count = len(self.page.evaluate(read))
            same = same + 1 if count == last else 0
            if same >= 3:
                break
            last = count
            self.page.evaluate(scroll)
            self.page.wait_for_timeout(1200)
        return self.page.evaluate(read)

    def _set_volume(self, db):
        """Bảng Audio của bài vừa gắn: ghi số dB vào ô Volume. -> True nếu ô nhận đúng số."""
        try:
            box = None
            label = self.find_text(TEXT["volume"], exact=True)
            if label:
                loc = label.locator("xpath=ancestor::div[2]").locator(SEL["sound_input"])
                box = loc.last if loc.count() else None
            box = box or self.find(SEL["sound_input"], visible=True)
            if not box:
                return False
            value = str(int(round(db)))
            box.click()
            box.fill(value)
            box.press("Enter")
            self.page.wait_for_timeout(600)
            return box.input_value().strip() == value
        except Exception:
            return False

    def _close_editor(self):
        """Đóng trình sửa video, bỏ thay đổi (chỉ bấm Hủy của trình sửa; không bao giờ bấm 'Bỏ' của cả bài đăng)."""
        try:
            btn = self._button(TEXT["editor_cancel"])
            if btn:
                btn.click()
                self.page.wait_for_timeout(1500)
            if self.find(SEL["sound_item"], visible=True):        # trình sửa hỏi lại: chỉ bấm trong hộp thoại của nó
                for t in TEXT["discard"]:
                    loc = self.page.locator('[role="dialog"] button').filter(
                        has_text=re.compile(rf"^\s*{re.escape(t)}\s*$"))
                    if loc.count() and loc.last.is_visible():
                        loc.last.click()
                        self.page.wait_for_timeout(1500)
                        break
        except Exception:
            pass
        return None

    def add_sound(self, want, key="", volume_db=SOUND_DB):
        """Gắn một bài trong danh sách âm thanh Yêu thích của tài khoản vào video đang chờ đăng (Sounds > Favorites >
        nút +), chỉnh âm lượng rồi Lưu. Chỉ đọc danh sách, không bao giờ bỏ / thêm bài nào vào Yêu thích.
        -> tên bài đã gắn, hoặc None (không gắn được: vẫn đăng với tiếng gốc). Không ném lỗi, trừ khi bấm Dừng."""
        opened = False
        try:
            self.close_popups()
            btn = self._button(TEXT["sounds"])
            if not btn:
                self.log("   không thấy nút Sounds để gắn nhạc TikTok: đăng với tiếng gốc.")
                return None
            btn.click()
            opened = True
            if not self.wait(lambda: self.find(SEL["sound_item"], visible=True), 40):
                self.log("   trình sửa không hiện danh sách âm thanh: đăng với tiếng gốc.")
                return self._close_editor()
            tab = self.find_text(TEXT["favorites"], exact=True)
            if not tab:
                self.log("   không thấy tab Favorites (Yêu thích): đăng với tiếng gốc.")
                return self._close_editor()
            tab.click()
            self.page.wait_for_timeout(2500)
            titles = self.sound_titles()
            i = choose_sound(want, titles, key)
            if i is None:
                self.log(f"   không thấy bài '{want}' trong {len(titles)} bài Yêu thích: đăng với tiếng gốc.")
                return self._close_editor()
            title = titles[i]
            item = self.page.locator(SEL["sound_item"]).nth(i)
            item.scroll_into_view_if_needed()
            if (item.locator(SEL["sound_title"]).inner_text() or "").strip() != title:
                self.log("   danh sách âm thanh vừa đổi: đăng với tiếng gốc.")
                return self._close_editor()
            item.hover()
            add = item.locator(SEL["sound_add"])               # chỉ nút "+"; nút Bookmark bên cạnh sẽ bỏ bài khỏi Yêu thích
            if add.count() != 1:
                self.log("   không thấy nút + của bài nhạc: đăng với tiếng gốc.")
                return self._close_editor()
            add.click()
            if not self.wait(lambda: self.find_text(TEXT["volume"], exact=True), 30):
                self.log(f"   bấm + nhưng TikTok chưa gắn bài '{title}': đăng với tiếng gốc.")
                return self._close_editor()
            if volume_db and not self._set_volume(volume_db):
                self.log(f"   không chỉnh được âm lượng nhạc ({volume_db} dB): giữ âm lượng TikTok đặt sẵn.")
            save = self._button(TEXT["editor_save"])
            if not save:
                self.log("   không thấy nút Lưu của trình sửa: đăng với tiếng gốc.")
                return self._close_editor()
            save.click()
            if not self.wait(lambda: not self.find(SEL["sound_item"], visible=True), 90):
                self.log("   trình sửa chưa đóng sau khi Lưu: đăng với tiếng gốc.")
                return self._close_editor()
            self.log(f"   đã gắn nhạc TikTok: {title}" + (f" ({int(round(volume_db))} dB)" if volume_db else ""))
            return title
        except Stopped:
            raise
        except Exception as e:
            self.log(f"   không gắn được nhạc TikTok ({type(e).__name__}): đăng với tiếng gốc.")
            return self._close_editor() if opened else None

    def post(self, video, caption, privacy=None, auto_post=True, cover=None, sound=None, sound_key="",
             sound_db=SOUND_DB):
        """Đăng một video. -> "posted" (đã đăng) | "manual" (bạn tự bấm Đăng xong) ; lỗi thì ném ngoại lệ.
        cover: file ảnh bìa (không đặt được thì vẫn đăng, self.cover_ok = False).
        sound: tên bài trong âm thanh Yêu thích / 'ngẫu nhiên' (không gắn được thì vẫn đăng, self.sound_used = None)."""
        self.cover_ok = None
        self.sound_used = None
        if not self.find(SEL["file"]):
            self.open_upload()
        self.log("   chọn file video...")
        self.find(SEL["file"]).set_input_files(str(video))
        if not self.wait(lambda: self.find(SEL["editor"], visible=True), 120):
            raise RuntimeError("TikTok không mở màn hình điền thông tin sau khi chọn video.")
        self.log("   chờ TikTok nhận xong file...")         # điền chú thích sau: TikTok điền lại tên file khi tải xong
        stable = {"n": 0}

        def uploaded():
            status = self.find(SEL["status"])
            busy = bool(status) and "%" in (status.inner_text() or "")
            stable["n"] = stable["n"] + 1 if self.post_ready() and not busy else 0
            return stable["n"] >= 3                           # nút Đăng sáng liên tục 1,5 giây

        if not self.wait(uploaded, UPLOAD_WAIT):
            raise RuntimeError("Quá 30 phút mà TikTok chưa nhận xong video (nút Đăng vẫn mờ).")
        if sound:
            self.log(f"   gắn nhạc TikTok ({sound})...")
            self.sound_used = self.add_sound(sound, sound_key, sound_db)
            stable["n"] = 0
            if not self.wait(uploaded, 600):                   # lưu trình sửa xong TikTok có thể xử lý lại video
                raise RuntimeError("Gắn nhạc xong mà 10 phút TikTok vẫn chưa cho đăng (nút Đăng vẫn mờ).")
        if cover:
            self.log("   đặt ảnh bìa...")
            self.cover_ok = self.set_cover(cover)
        self.log("   điền chú thích...")
        self.type_caption(caption)
        problems = []
        if privacy and not self.set_privacy(privacy):
            problems.append("không tự chọn được mục 'Ai có thể xem'")
        editor = self.find(SEL["editor"], visible=True)
        shown = editor.inner_text() if editor else ""
        if caption and not same_text(shown, self.expected or caption):
            problems.append("chú thích trên trang khác chú thích muốn đăng")
        if problems or not auto_post:
            why = ("; ".join(problems) + ". ") if problems else ""
            self.log(f"   {why}Hãy kiểm tra trong cửa sổ Chrome rồi TỰ BẤM 'Đăng' (tool chờ tối đa 30 phút).")
            if not self.wait(self.posted, MANUAL_WAIT, step=1):
                raise RuntimeError("Không thấy video được đăng sau 30 phút chờ bạn bấm 'Đăng'.")
            return "manual"
        self.log("   bấm Đăng...")
        self.close_popups()
        self.post_button().click()

        def finished():
            now = self.find_text(TEXT["post_now"], exact=True)  # TikTok còn đang kiểm tra nội dung: hỏi có đăng luôn
            if now:
                now.click()
                return None
            return self.posted()

        if not self.wait(finished, POST_WAIT, step=1):
            raise RuntimeError("Đã bấm Đăng nhưng không thấy TikTok báo xong (4 phút). Mở trang TikTok kiểm tra lại "
                               "trước khi đăng lại video này.")
        return "posted"
