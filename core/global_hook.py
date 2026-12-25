"""Low-level Windows keyboard & mouse hook for global hotkeys and combo recording."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time
from typing import Callable, Optional

from .win32_input import (
    MIKU_EXTRA_INFO,
    VK_LBUTTON,
    VK_MBUTTON,
    VK_RBUTTON,
    VK_XBUTTON1,
    VK_XBUTTON2,
)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C

LLKHF_INJECTED = 0x00000010
LLMHF_INJECTED = 0x00000001

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32
LRESULT = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.restype = LRESULT
user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.argtypes = ()
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class GlobalInputHook:
    """Listens to physical keyboard & mouse events without catching our own SendInput calls."""

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._thread_id: int = 0
        self._kb_hook: int = 0
        self._ms_hook: int = 0
        self._kb_proc: Optional[HOOKPROC] = None
        self._ms_proc: Optional[HOOKPROC] = None
        self._running = False

        # Callbacks: (vk, is_down, is_mouse, timestamp)
        self.on_input_event: Optional[Callable[[int, bool, bool, float], None]] = None
        self._pressed_keys: set[int] = set()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run_loop, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(timeout=2.0)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _run_loop(self, ready: threading.Event) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        def _kb_callback(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and l_param:
                info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                # Ignore injected events (especially our own SendInput)
                if not (info.flags & LLKHF_INJECTED) and info.dwExtraInfo != MIKU_EXTRA_INFO:
                    vk = int(info.vkCode)
                    is_down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    is_up = w_param in (WM_KEYUP, WM_SYSKEYUP)
                    if is_down:
                        # Suppress auto-repeat keydown spam so hotkeys and recording stay clean
                        if vk not in self._pressed_keys:
                            self._pressed_keys.add(vk)
                            if self.on_input_event:
                                self.on_input_event(vk, True, False, time.perf_counter())
                    elif is_up:
                        self._pressed_keys.discard(vk)
                        if self.on_input_event:
                            self.on_input_event(vk, False, False, time.perf_counter())
            return user32.CallNextHookEx(self._kb_hook, n_code, w_param, l_param)

        def _ms_callback(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and l_param:
                info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if not (info.flags & LLMHF_INJECTED) and info.dwExtraInfo != MIKU_EXTRA_INFO:
                    vk = 0
                    is_down = False
                    if w_param == WM_LBUTTONDOWN:
                        vk, is_down = VK_LBUTTON, True
                    elif w_param == WM_LBUTTONUP:
                        vk, is_down = VK_LBUTTON, False
                    elif w_param == WM_RBUTTONDOWN:
                        vk, is_down = VK_RBUTTON, True
                    elif w_param == WM_RBUTTONUP:
                        vk, is_down = VK_RBUTTON, False
                    elif w_param == WM_MBUTTONDOWN:
                        vk, is_down = VK_MBUTTON, True
                    elif w_param == WM_MBUTTONUP:
                        vk, is_down = VK_MBUTTON, False
                    elif w_param in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                        xbtn = (info.mouseData >> 16) & 0xFFFF
                        vk = VK_XBUTTON1 if xbtn == 1 else VK_XBUTTON2
                        is_down = (w_param == WM_XBUTTONDOWN)

                    if vk and self.on_input_event:
                        self.on_input_event(vk, is_down, True, time.perf_counter())
            return user32.CallNextHookEx(self._ms_hook, n_code, w_param, l_param)

        self._kb_proc = HOOKPROC(_kb_callback)
        self._ms_proc = HOOKPROC(_ms_callback)

        self._kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, None, 0)
        self._ms_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, None, 0)
        ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass

        if self._kb_hook:
            user32.UnhookWindowsHookEx(self._kb_hook)
            self._kb_hook = 0
        if self._ms_hook:
            user32.UnhookWindowsHookEx(self._ms_hook)
            self._ms_hook = 0
