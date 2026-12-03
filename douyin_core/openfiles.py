"""File đang mở trong chương trình khác (chuyện của Windows): tìm chương trình đang mở, tự đóng trình xem video, và chỉ lưu
đè khi file đã đóng hẳn. Trên Linux (bản web) ghi đè không bị chặn nên coi như không file nào đang mở."""
import os
import time
from collections import namedtuple
from pathlib import Path

from .common import Stopped

WINDOWS = os.name == "nt"
# Trình xem video: đóng không mất gì nên tool được tự đóng. Chương trình khác (phần mềm dựng video...) người dùng tự đóng.
PLAYERS = {"vlc.exe", "potplayer.exe", "potplayer64.exe", "potplayermini.exe", "potplayermini64.exe", "mpc-hc.exe",
           "mpc-hc64.exe", "mpc-be.exe", "mpc-be64.exe", "mpv.exe", "wmplayer.exe", "microsoft.media.player.exe",
           "video.ui.exe", "kmplayer.exe", "kmplayer64.exe", "gom.exe", "gom64.exe", "ffplay.exe"}
User = namedtuple("User", "pid exe name")


if WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _Process(ctypes.Structure):
        _fields_ = [("pid", wintypes.DWORD), ("started", wintypes.FILETIME)]

    class _Info(ctypes.Structure):                       # RM_PROCESS_INFO của Restart Manager
        _fields_ = [("process", _Process), ("name", wintypes.WCHAR * 256), ("service", wintypes.WCHAR * 64),
                    ("kind", wintypes.UINT), ("status", wintypes.ULONG), ("session", wintypes.DWORD),
                    ("restartable", wintypes.BOOL)]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    wintypes.DWORD, wintypes.HANDLE]
    _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD)]
    _user = ctypes.WinDLL("user32", use_last_error=True)
    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
    _user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user.IsWindowVisible.argtypes = [wintypes.HWND]
    _user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def is_open(path):
    """True nếu đang có chương trình mở file (thử mở độc quyền, không đọc/ghi gì)."""
    if not WINDOWS or not Path(path).is_file():
        return False
    handle = _kernel.CreateFileW(str(Path(path).resolve()), 0x80000000, 0, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        return ctypes.get_last_error() in (32, 33)       # đang bị chương trình khác dùng
    _kernel.CloseHandle(handle)
    return False


def _exe_name(pid):
    handle = _kernel.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        text, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return Path(text.value).name.lower() if _kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""
    finally:
        _kernel.CloseHandle(handle)


def users(path):
    """Các chương trình đang mở file -> [User(pid, tên file .exe, tên hiển thị)]. Hỏi Windows qua Restart Manager."""
    if not WINDOWS or not Path(path).is_file():
        return []
    manager = ctypes.WinDLL("rstrtmgr")
    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    if manager.RmStartSession(ctypes.byref(session), 0, key):
        return []
    try:
        files = (wintypes.LPCWSTR * 1)(str(Path(path).resolve()))
        if manager.RmRegisterResources(session, 1, files, 0, None, 0, None):
            return []
        needed, count, reason = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD(0)
        result, infos = 234, None                        # ERROR_MORE_DATA
        for _ in range(3):
            result = manager.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), infos, ctypes.byref(reason))
            if result != 234:
                break
            count = wintypes.UINT(needed.value + 4)
            infos = (_Info * count.value)()
        if result or infos is None:
            return []
        found = []
        for info in infos[:count.value]:
            exe = _exe_name(info.process.pid)
            found.append(User(info.process.pid, exe, info.name or exe or "chương trình khác"))
        return found
    finally:
        manager.RmEndSession(session)


def _ask_close(pid):
    """Gửi lệnh đóng cho mọi cửa sổ đang hiện của chương trình (giống bấm nút X)."""
    def each(window, _):
        owner = wintypes.DWORD()
        _user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == pid and _user.IsWindowVisible(window):
            _user.PostMessageW(window, 0x0010, 0, 0)     # WM_CLOSE
        return True
    _user.EnumWindows(_EnumProc(each), 0)


def _end(pid):
    handle = _kernel.OpenProcess(0x0001, False, pid)     # PROCESS_TERMINATE
    if handle:
        _kernel.TerminateProcess(handle, 1)
        _kernel.CloseHandle(handle)


def close_players(path, log, grace=6.0):
    """Đóng các trình xem video đang mở file: bấm đóng cửa sổ trước, vài giây sau vẫn còn giữ file thì tắt hẳn.
    Trả về tên các chương trình vẫn đang mở file."""
    def holding():
        return [u for u in users(path) if u.exe in PLAYERS and u.pid != os.getpid()]

    first = holding()
    for u in first:
        log(f"Đang đóng {u.name} (đang mở '{Path(path).name}') để lưu đè...")
        _ask_close(u.pid)
    deadline = time.time() + grace
    while first and holding() and time.time() < deadline:
        time.sleep(0.3)
    for u in holding() if first else []:
        _end(u.pid)
    deadline = time.time() + 3
    while first and holding() and time.time() < deadline:
        time.sleep(0.2)
    return sorted({u.name for u in users(path)})


def require_closed(path, log):
    """Gọi TRƯỚC khi làm việc nặng: file xuất cũ đang mở thì đóng trình xem video; còn chương trình khác mở thì báo lỗi."""
    if not is_open(path):
        return
    names = close_players(path, log)
    if is_open(path):
        raise RuntimeError(f"Video cũ đang mở trong {', '.join(names) or 'một chương trình khác'} nên chưa thể lưu đè:\n"
                           f"{Path(path).name}\n\nHãy đóng chương trình đó rồi bấm làm lại.")


def finish_file(part, out, log, stop=None):
    """Thay file cũ `out` bằng file vừa ghi xong `part`. KHÔNG lưu khi `out` còn đang mở: trình xem video thì tool tự
    đóng, chương trình khác thì chờ người dùng đóng (bấm Dừng để thôi chờ, video mới vẫn nằm ở `part`)."""
    part, out = Path(part), Path(out)

    def pause():
        time.sleep(0.5)
        if stop is not None and stop.is_set():
            log(f"Đã thôi chờ. Video mới (chưa lưu đè) nằm tại: {part}")
            raise Stopped()

    told, refused = None, 0
    while True:
        if is_open(out):
            names = ", ".join(close_players(out, log)) or "một chương trình khác"
            if is_open(out):
                if names != told:
                    log(f"CHƯA LƯU: '{out.name}' đang mở trong {names}. Hãy đóng chương trình đó, tool đang chờ để lưu đè "
                        f"(bấm Dừng để thôi).")
                    told = names
                pause()
                continue
        try:
            part.replace(out)
            return out
        except PermissionError:
            refused += 1
            if refused >= 10:
                raise RuntimeError(f"Không lưu đè được '{out.name}' (file để chỉ đọc, hoặc thư mục không cho ghi?).\n"
                                   f"Video mới vẫn nằm tại:\n{part}")
            pause()
