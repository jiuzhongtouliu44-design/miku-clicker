"""Win32 SendInput wrapper with hardware scan codes and safe key/button tracking."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import sys
import threading
import time
from typing import Dict, Set

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

MAPVK_VK_TO_VSC = 0

# Virtual mouse button codes for unified hotkey & combo representation
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_XBUTTON1 = 0x05
VK_XBUTTON2 = 0x06

EXTENDED_VKS: Set[int] = {
    0x21, 0x22, 0x23, 0x24,  # PgUp, PgDn, End, Home
    0x25, 0x26, 0x27, 0x28,  # Left, Up, Right, Down
    0x2D, 0x2E,              # Insert, Delete
    0x5B, 0x5C, 0x5D,        # LWin, RWin, Apps
    0x6F,                    # Numpad Divide
    0x90,                    # NumLock
    0xA3, 0xA5,              # RCtrl, RAlt
}

VK_NAME_MAP: Dict[int, str] = {
    VK_LBUTTON: "LMB",
    VK_RBUTTON: "RMB",
    VK_MBUTTON: "MMB",
    VK_XBUTTON1: "XMB1",
    VK_XBUTTON2: "XMB2",
    0x08: "Backspace",
    0x09: "Tab",
    0x0D: "Enter",
    0x10: "Shift",
    0x11: "Ctrl",
    0x12: "Alt",
    0x13: "Pause",
    0x14: "CapsLock",
    0x1B: "Esc",
    0x20: "Space",
    0x21: "PgUp",
    0x22: "PgDn",
    0x23: "End",
    0x24: "Home",
    0x25: "Left",
    0x26: "Up",
    0x27: "Right",
    0x28: "Down",
    0x2C: "PrintScreen",
    0x2D: "Insert",
    0x2E: "Delete",
    0xA0: "LShift",
    0xA1: "RShift",
    0xA2: "LCtrl",
    0xA3: "RCtrl",
    0xA4: "LAlt",
    0xA5: "RAlt",
    0xBA: ";",
    0xBB: "=",
    0xBC: ",",
    0xBD: "-",
    0xBE: ".",
    0xBF: "/",
    0xC0: "`",
    0xDB: "[",
    0xDC: "\\",
    0xDD: "]",
    0xDE: "'",
}

for _c in range(0x30, 0x3A):
    VK_NAME_MAP[_c] = chr(_c)
for _c in range(0x41, 0x5B):
    VK_NAME_MAP[_c] = chr(_c)
for _i in range(1, 13):
    VK_NAME_MAP[0x6F + _i] = f"F{_i}"
for _i in range(0, 10):
    VK_NAME_MAP[0x60 + _i] = f"Num{_i}"

NAME_VK_MAP: Dict[str, int] = {v.upper(): k for k, v in VK_NAME_MAP.items()}
NAME_VK_MAP.update({
    "LEFT_MOUSE": VK_LBUTTON,
    "RIGHT_MOUSE": VK_RBUTTON,
    "MIDDLE_MOUSE": VK_MBUTTON,
    "MOUSE_LEFT": VK_LBUTTON,
    "MOUSE_RIGHT": VK_RBUTTON,
    "MOUSE_MIDDLE": VK_MBUTTON,
})


def vk_to_name(vk: int) -> str:
    if vk in VK_NAME_MAP:
        return VK_NAME_MAP[vk]
    return f"VK_{vk:02X}"


def name_to_vk(name: str) -> int:
    key = name.strip().upper()
    if key in NAME_VK_MAP:
        return NAME_VK_MAP[key]
    if key.startswith("VK_"):
        try:
            return int(key[3:], 16)
        except ValueError:
            return 0
    return 0


ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT

# Tag to identify our own injected inputs cleanly alongside LLMHF_INJECTED/LLKHF_INJECTED
MIKU_EXTRA_INFO = 0x4D494B55  # 'MIKU'


class Win32Input:
    """Thread-safe hardware-compatible SendInput controller with guaranteed release_all."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._held_mouse: Set[int] = set()
        self._held_keys: Set[int] = set()

    def _send_mouse_flag(self, flag: int) -> None:
        inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=flag,
                time=0,
                dwExtraInfo=MIKU_EXTRA_INFO,
            ),
        )
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def _send_key(self, vk: int, is_up: bool) -> None:
        scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
        flags = 0
        if scan:
            flags |= KEYEVENTF_SCANCODE
        if vk in EXTENDED_VKS:
            flags |= KEYEVENTF_EXTENDEDKEY
        if is_up:
            flags |= KEYEVENTF_KEYUP

        inp = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(
                wVk=0 if scan else vk,
                wScan=scan,
                dwFlags=flags,
                time=0,
                dwExtraInfo=MIKU_EXTRA_INFO,
            ),
        )
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def mouse_down(self, vk: int = VK_LBUTTON) -> None:
        flag = {
            VK_LBUTTON: MOUSEEVENTF_LEFTDOWN,
            VK_RBUTTON: MOUSEEVENTF_RIGHTDOWN,
            VK_MBUTTON: MOUSEEVENTF_MIDDLEDOWN,
        }.get(vk)
        if not flag:
            return
        with self._lock:
            self._send_mouse_flag(flag)
            self._held_mouse.add(vk)

    def mouse_up(self, vk: int = VK_LBUTTON) -> None:
        flag = {
            VK_LBUTTON: MOUSEEVENTF_LEFTUP,
            VK_RBUTTON: MOUSEEVENTF_RIGHTUP,
            VK_MBUTTON: MOUSEEVENTF_MIDDLEUP,
        }.get(vk)
        if not flag:
            return
        with self._lock:
            self._send_mouse_flag(flag)
            self._held_mouse.discard(vk)

    def mouse_click(self, vk: int = VK_LBUTTON, hold_ms: float = 18.0) -> None:
        self.mouse_down(vk)
        if hold_ms > 0:
            time.sleep(hold_ms / 1000.0)
        self.mouse_up(vk)

    def key_down(self, vk: int) -> None:
        if vk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON):
            self.mouse_down(vk)
            return
        if vk <= 0:
            return
        with self._lock:
            self._send_key(vk, is_up=False)
            self._held_keys.add(vk)

    def key_up(self, vk: int) -> None:
        if vk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON):
            self.mouse_up(vk)
            return
        if vk <= 0:
            return
        with self._lock:
            self._send_key(vk, is_up=True)
            self._held_keys.discard(vk)

    def key_tap(self, vk: int, hold_ms: float = 25.0) -> None:
        if vk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON):
            self.mouse_click(vk, hold_ms=hold_ms)
            return
        self.key_down(vk)
        if hold_ms > 0:
            time.sleep(hold_ms / 1000.0)
        self.key_up(vk)

    def release_all(self) -> None:
        """Safety net: release every mouse button and key currently held by this engine."""
        with self._lock:
            mouse_to_release = list(self._held_mouse)
            keys_to_release = list(self._held_keys)
            self._held_mouse.clear()
            self._held_keys.clear()

        for vk in mouse_to_release:
            flag = {
                VK_LBUTTON: MOUSEEVENTF_LEFTUP,
                VK_RBUTTON: MOUSEEVENTF_RIGHTUP,
                VK_MBUTTON: MOUSEEVENTF_MIDDLEUP,
            }.get(vk)
            if flag:
                self._send_mouse_flag(flag)

        for vk in keys_to_release:
            self._send_key(vk, is_up=True)

    def is_mouse_held(self, vk: int = VK_LBUTTON) -> bool:
        with self._lock:
            return vk in self._held_mouse


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Relaunch the current Python script or executable with UAC elevation."""
    try:
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        params = " ".join(f'"{arg}"' for arg in args)
        ret = shell32.ShellExecuteW(
            None,
            "runas",
            sys.executable,
            params,
            os.getcwd(),
            1,
        )
        return ret > 32
    except Exception:
        return False
