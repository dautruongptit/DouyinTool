"""Gửi tin nhắn / ảnh qua bot Telegram (báo kết quả đăng TikTok...). Không có giao diện.

Cấu hình bằng biến môi trường (file .env trên server): TELEGRAM_BOT_TOKEN (lấy từ @BotFather) và TELEGRAM_CHAT_ID
(người / nhóm nhận tin). Token là bí mật: không bao giờ ghi ra nhật ký hay báo lỗi (đã che trong mọi thông báo)."""
import os
from pathlib import Path

API = "https://api.telegram.org/bot{token}/{method}"
CAPTION_MAX = 1024
TEXT_MAX = 4096


class Telegram:
    def __init__(self, token, chat_id="", session=None):
        self.token, self.chat_id = (token or "").strip(), str(chat_id or "").strip()
        self._session = session

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", ""))

    @property
    def configured(self):
        return bool(self.token and self.chat_id)

    def state(self):
        """Cho giao diện: "on" | "no_chat" (có token, thiếu chat id) | "off"."""
        return "on" if self.configured else ("no_chat" if self.token else "off")

    @property
    def session(self):
        if self._session is None:
            import requests
            self._session = requests.Session()
        return self._session

    def _hide(self, text):
        return str(text).replace(self.token, "<token>") if self.token else str(text)

    def _call(self, method, data=None, files=None):
        if not self.token:
            raise RuntimeError("Chưa cài bot Telegram (TELEGRAM_BOT_TOKEN trong .env).")
        try:
            r = self.session.post(API.format(token=self.token, method=method), data=data, files=files, timeout=30)
            body = r.json()
        except ValueError:
            raise RuntimeError(f"Telegram trả lời lạ (HTTP {r.status_code}).")
        except Exception as e:                                   # lỗi mạng: thông báo có thể chứa địa chỉ kèm token
            raise RuntimeError(f"Không gửi được tới Telegram: {self._hide(e)[:200]}")
        if not body.get("ok"):
            desc = self._hide(body.get("description", ""))
            code = body.get("error_code")
            why = {401: "Token bot sai (lấy lại ở @BotFather).",
                   403: "Bot bị chặn hoặc chưa được thêm vào nhóm: mở chat với bot, bấm Start / thêm bot vào nhóm.",
                   400: "Chat ID sai, hoặc chưa nhắn /start cho bot (Id đúng: nhắn @userinfobot để lấy; số của "
                        "nhóm bắt đầu bằng -100)."}.get(code, "")
            raise RuntimeError(f"Telegram báo lỗi: {why} ({code}: {desc[:150]})".replace(":  (", ": ("))
        return body.get("result")

    def send(self, text, photo=None):
        """Gửi tin (kèm ảnh nếu có). Lỗi thì ném RuntimeError (đã che token)."""
        if not self.chat_id:
            raise RuntimeError("Chưa có TELEGRAM_CHAT_ID trong .env.")
        if self.chat_id == self.token.split(":", 1)[0]:          # lỗi hay gặp: chép số đầu token (số của chính bot)
            raise RuntimeError("TELEGRAM_CHAT_ID đang là số của chính bot (phần trước dấu ':' trong token). Cần số Id "
                               "của BẠN: nhắn @userinfobot trên Telegram để lấy.")
        if not self.chat_id.lstrip("-").isdigit() and not self.chat_id.startswith("@"):
            raise RuntimeError(f"TELEGRAM_CHAT_ID phải là một dãy số (ví dụ 123456789), đang là '{self.chat_id[:30]}'.")
        text = str(text or "")[:TEXT_MAX]
        if photo and Path(photo).is_file():
            with open(photo, "rb") as f:
                self._call("sendPhoto", data=dict(chat_id=self.chat_id, caption=text[:CAPTION_MAX]),
                           files=dict(photo=(Path(photo).name, f, "image/png")))
            if len(text) <= CAPTION_MAX:
                return True
        self._call("sendMessage", data=dict(chat_id=self.chat_id, text=text, disable_web_page_preview="true"))
        return True

    def chats(self):
        """Các chat vừa nhắn cho bot (để tìm TELEGRAM_CHAT_ID): [(id, tên)]."""
        found = {}
        for update in self._call("getUpdates") or []:
            msg = update.get("message") or update.get("channel_post") or update.get("my_chat_member") or {}
            chat = msg.get("chat") or {}
            if "id" in chat:
                name = chat.get("title") or " ".join(p for p in (chat.get("first_name"), chat.get("last_name")) if p)
                found[chat["id"]] = name or chat.get("username") or "?"
        return list(found.items())

    def bot_name(self):
        return (self._call("getMe") or {}).get("username", "")


def notifier(tg, log=print):
    """Hàm báo tin không bao giờ làm hỏng việc chính: chưa cài bot thì bỏ qua, lỗi thì chỉ ghi nhật ký."""
    def notify(text, photo=None):
        if not tg or not tg.configured:
            return False
        try:
            return tg.send(text, photo)
        except Exception as e:
            log(f"Không báo được qua Telegram: {e}")
            return False
    return notify
