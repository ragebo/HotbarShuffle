"""Small ctypes wrappers for the Windows API.

On other operating systems the functions are safe no-ops, so the rest of
the app (and the tests) can be imported anywhere.
"""

from __future__ import annotations

import ctypes
import os
import sys
import time

IS_WINDOWS = sys.platform == "win32"

GAME_EXE_NAMES = ("minecraft.windows.exe",)

if IS_WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    ULONG_PTR = ctypes.c_size_t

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

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    class CURSORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hCursor", wintypes.HANDLE),
            ("ptScreenPos", wintypes.POINT),
        ]

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_SCANCODE = 0x0008
    CURSOR_SHOWING = 0x00000001
    MAPVK_VK_TO_VSC = 0
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SW_RESTORE = 9
    VK_MENU = 0x12
    GA_ROOTOWNER = 3
    # Marks our own key events, so a hook can tell them apart.
    EXTRA_INFO_TAG = 0x48534846  # "HSHF"

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
    user32.GetCursorInfo.restype = wintypes.BOOL
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def _window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def find_game_window(title: str = "Minecraft") -> int | None:
    """Find the Minecraft Bedrock window.

    The GDK version of the game runs as Minecraft.Windows.exe. The older
    UWP version is hosted in a frame window with the title "Minecraft".
    Our own windows are never a match.
    """
    if not IS_WINDOWS:
        return None
    own_pid = os.getpid()
    title_l = title.strip().lower()
    found: list[tuple[int, int, int]] = []  # (score, area, hwnd)

    @WNDENUMPROC
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        text = _window_title(hwnd).strip().lower()
        score = 0
        if text and text == title_l:
            score = 2
        elif text.startswith(title_l + " ") and "shuffle" not in text:
            score = 1
        exe = _process_name(pid.value)
        if exe in GAME_EXE_NAMES and text:
            score = max(score, 3)
        if score:
            rect = client_rect(hwnd)
            area = rect[2] * rect[3] if rect else 0
            if area > 0:
                found.append((score, area, int(hwnd)))
        return True

    user32.EnumWindows(callback, 0)
    if not found:
        return None
    found.sort(reverse=True)
    return found[0][2]


def is_window(hwnd: int | None) -> bool:
    return bool(IS_WINDOWS and hwnd and user32.IsWindow(hwnd))


def client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """(left, top, width, height) of the client area in physical screen pixels."""
    if not IS_WINDOWS:
        return None
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    pt = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(pt)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    return pt.x, pt.y, width, height


def is_foreground(hwnd: int | None) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    return int(fg) == int(hwnd) or int(user32.GetAncestor(fg, GA_ROOTOWNER) or 0) == int(hwnd)


def is_minimized(hwnd: int) -> bool:
    return bool(IS_WINDOWS and user32.IsIconic(hwnd))


def cursor_visible() -> bool:
    """True if the mouse cursor shows (a menu or the inventory is open)."""
    if not IS_WINDOWS:
        return False
    info = CURSORINFO()
    info.cbSize = ctypes.sizeof(CURSORINFO)
    if not user32.GetCursorInfo(ctypes.byref(info)):
        return False
    return bool(info.flags & CURSOR_SHOWING) and bool(info.hCursor)


def _key_input(scan: int, up: bool) -> INPUT:
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    if scan > 0xFF:  # extended key
        flags |= 0x0001
        scan &= 0xFF
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki = KEYBDINPUT(0, scan, flags, 0, EXTRA_INFO_TAG)
    return inp


def send_key(vk: int, hold_ms: int = 25) -> bool:
    """Press and release one key, as a hardware scan code.

    Games often read scan codes and not virtual keys, so this is the most
    reliable form. Returns False if Windows did not accept the input.
    """
    if not IS_WINDOWS:
        return False
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    if not scan:
        return False
    down = _key_input(scan, up=False)
    ok = user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT)) == 1
    time.sleep(max(0, hold_ms) / 1000.0)
    up = _key_input(scan, up=True)
    ok = (user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT)) == 1) and ok
    return ok


def focus_window(hwnd: int) -> bool:
    """Try to bring a window to the front. Windows can refuse this."""
    if not IS_WINDOWS or not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # A tap of Alt lets this process take the foreground.
    alt_down = INPUT()
    alt_down.type = INPUT_KEYBOARD
    alt_down.ki = KEYBDINPUT(VK_MENU, 0, 0, 0, EXTRA_INFO_TAG)
    alt_up = INPUT()
    alt_up.type = INPUT_KEYBOARD
    alt_up.ki = KEYBDINPUT(VK_MENU, 0, KEYEVENTF_KEYUP, 0, EXTRA_INFO_TAG)
    user32.SendInput(1, ctypes.byref(alt_down), ctypes.sizeof(INPUT))
    user32.SendInput(1, ctypes.byref(alt_up), ctypes.sizeof(INPUT))
    return bool(user32.SetForegroundWindow(hwnd))


def exclude_from_capture(hwnd: int) -> bool:
    """Hide a window from screenshots, but not from the user (Windows 10 2004+).

    The overlay uses this, so the app never reads its own drawings when it
    captures the hotbar.
    """
    if not IS_WINDOWS or not hwnd:
        return False
    WDA_EXCLUDEFROMCAPTURE = 0x11
    return bool(user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
