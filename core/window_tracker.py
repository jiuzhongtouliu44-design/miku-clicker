"""Win32 window enumeration, crosshair picking, and browser-tab-aware foreground matching."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
from typing import List, Optional, Tuple

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GA_ROOT = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

BROWSER_EXES = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "vivaldi.exe",
    "arc.exe",
    "360chrome.exe",
    "360chromex.exe",
    "qqbrowser.exe",
}

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.WindowFromPoint.argtypes = (wintypes.POINT,)
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetAncestor.restype = wintypes.HWND
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
user32.GetCursorPos.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    exe_name: str
    pid: int

    @property
    def is_browser(self) -> bool:
        return self.exe_name.lower() in BROWSER_EXES

    @property
    def display_label(self) -> str:
        prefix = "🌐 " if self.is_browser else ""
        exe = f"[{self.exe_name}] " if self.exe_name else ""
        short_title = self.title if len(self.title) <= 42 else self.title[:40] + "…"
        return f"{prefix}{exe}{short_title}"


@dataclass
class WindowBinding:
    hwnd: int = 0
    exe_name: str = ""
    title_keyword: str = ""
    title_snapshot: str = ""

    @property
    def is_bound(self) -> bool:
        return bool(self.hwnd or self.exe_name or self.title_keyword.strip())

    def extract_suggested_keyword(self) -> str:
        """Strip common browser suffixes so users get a clean tab keyword in one click."""
        title = self.title_snapshot.strip()
        for suffix in (
            " - Google Chrome",
            " - Microsoft​ Edge",
            " - Microsoft Edge",
            " — Mozilla Firefox",
            " - Brave",
            " - Opera",
        ):
            if title.endswith(suffix):
                return title[: -len(suffix)].strip()
        return title


def get_window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_window_process_info(hwnd: int) -> Tuple[int, str]:
    if not hwnd:
        return 0, ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return 0, ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return pid.value, ""
    try:
        size = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return pid.value, os.path.basename(buf.value)
        return pid.value, ""
    finally:
        kernel32.CloseHandle(handle)


def get_window_info(hwnd: int) -> Optional[WindowInfo]:
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    title = get_window_title(hwnd)
    pid, exe_name = get_window_process_info(hwnd)
    return WindowInfo(hwnd=hwnd, title=title, exe_name=exe_name, pid=pid)


def list_visible_windows(exclude_pid: Optional[int] = None) -> List[WindowInfo]:
    results: List[WindowInfo] = []
    my_pid = exclude_pid if exclude_pid is not None else os.getpid()

    def _callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        title = get_window_title(hwnd).strip()
        if not title:
            return True
        pid, exe_name = get_window_process_info(hwnd)
        if pid == my_pid:
            return True
        if title in ("Program Manager", "Windows Input Experience"):
            return True
        results.append(WindowInfo(hwnd=hwnd, title=title, exe_name=exe_name, pid=pid))
        return True

    user32.EnumWindows(WNDENUMPROC(_callback), 0)
    # Sort browsers first so cloud gaming windows are immediately easy to spot
    results.sort(key=lambda w: (0 if w.is_browser else 1, w.exe_name.lower(), w.title.lower()))
    return results


def get_window_at_cursor() -> Optional[WindowInfo]:
    pt = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        return None
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return None
    root = user32.GetAncestor(hwnd, GA_ROOT)
    return get_window_info(root or hwnd)


def is_binding_in_foreground(binding: WindowBinding, own_pid: Optional[int] = None) -> bool:
    """Check whether the bound window (and optional browser tab title keyword) is active."""
    if not binding.is_bound:
        return False

    fg_hwnd = user32.GetForegroundWindow()
    if not fg_hwnd:
        return False

    fg_pid, fg_exe = get_window_process_info(fg_hwnd)
    if own_pid is not None and fg_pid == own_pid:
        return False

    fg_title = get_window_title(fg_hwnd)

    # 1. Check window identity (prefer exact HWND if it still exists, fallback to exe_name)
    hwnd_still_valid = bool(binding.hwnd and user32.IsWindow(binding.hwnd))
    if hwnd_still_valid:
        window_ok = (fg_hwnd == binding.hwnd)
    elif binding.exe_name:
        window_ok = fg_exe.lower() == binding.exe_name.lower()
    else:
        window_ok = True

    if not window_ok:
        return False

    # 2. Check optional title keyword (crucial for browser cloud game tab isolation)
    kw = binding.title_keyword.strip()
    if kw:
        return kw.lower() in fg_title.lower()

    return True
