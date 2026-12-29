"""
Win32 Live Display Change Monitor
Runs a hidden top-level Win32 message window on a background thread to receive
WM_DISPLAYCHANGE and WM_DEVICECHANGE (GUID_DEVINTERFACE_MONITOR) notifications
without polling.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time
from typing import Callable, Optional

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WM_DESTROY = 0x0002
WM_DISPLAYCHANGE = 0x007E
WM_DEVICECHANGE = 0x0219

DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVNODES_CHANGED = 0x0007
DBT_DEVTYP_DEVICEINTERFACE = 0x00000005

DEVICE_NOTIFY_WINDOW_HANDLE = 0x00000000

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]


class DEV_BROADCAST_DEVICEINTERFACE_W(ctypes.Structure):
    _fields_ = [
        ("dbcc_size", wintypes.DWORD),
        ("dbcc_devicetype", wintypes.DWORD),
        ("dbcc_reserved", wintypes.DWORD),
        ("dbcc_classguid", GUID),
        ("dbcc_name", wintypes.WCHAR * 1),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


# Configure 64-bit safe argtypes/restypes
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.RegisterDeviceNotificationW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
user32.RegisterDeviceNotificationW.restype = wintypes.HANDLE
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL


# GUID_DEVINTERFACE_MONITOR = {E6F07B5F-EE97-4a90-B076-33F57BF4EAA7}
GUID_DEVINTERFACE_MONITOR = GUID(
    0xE6F07B5F,
    0xEE97,
    0x4A90,
    (wintypes.BYTE * 8)(0xB0, 0x76, 0x33, 0xF5, 0x7B, 0xF4, 0xEA, 0xA7),
)


class Win32DisplayMonitor:
    """Listens for WM_DISPLAYCHANGE and WM_DEVICECHANGE on a background thread."""

    def __init__(self, on_event: Callable[[dict], None]) -> None:
        self._on_event = on_event
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self.active = False
        self.error: Optional[str] = None
        self._wndproc_ref = None  # prevent GC

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, name="Win32DisplayMonitor", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def _run_loop(self) -> None:
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"ProctoringDisplayMonitor_{int(time.time() * 1000)}"

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_DISPLAYCHANGE:
                width = lparam & 0xFFFF
                height = (lparam >> 16) & 0xFFFF
                self._on_event(
                    {
                        "source": "win32",
                        "event": "WM_DISPLAYCHANGE",
                        "detail": f"Display configuration/resolution changed ({width}x{height})",
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                )
            elif msg == WM_DEVICECHANGE:
                if wparam in (DBT_DEVICEARRIVAL, DBT_DEVICEREMOVECOMPLETE, DBT_DEVNODES_CHANGED):
                    label_map = {
                        DBT_DEVICEARRIVAL: "Monitor device arrival (DBT_DEVICEARRIVAL)",
                        DBT_DEVICEREMOVECOMPLETE: "Monitor device removed (DBT_DEVICEREMOVECOMPLETE)",
                        DBT_DEVNODES_CHANGED: "Device tree changed (DBT_DEVNODES_CHANGED)",
                    }
                    self._on_event(
                        {
                            "source": "win32",
                            "event": "WM_DEVICECHANGE",
                            "detail": label_map.get(wparam, f"WM_DEVICECHANGE (0x{wparam:X})"),
                            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                        }
                    )
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wndproc)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinstance
        wc.lpszClassName = class_name

        if not user32.RegisterClassExW(ctypes.byref(wc)):
            self.error = "RegisterClassExW failed"
            self._ready.set()
            return

        # Hidden top-level window (WS_OVERLAPPED = 0) receives WM_DISPLAYCHANGE broadcasts
        hwnd = user32.CreateWindowExW(
            0,
            class_name,
            "DisplayChangeListener",
            0,
            0,
            0,
            0,
            0,
            None,
            None,
            hinstance,
            None,
        )
        if not hwnd:
            self.error = "CreateWindowExW failed"
            self._ready.set()
            return

        dbi = DEV_BROADCAST_DEVICEINTERFACE_W()
        dbi.dbcc_size = ctypes.sizeof(DEV_BROADCAST_DEVICEINTERFACE_W)
        dbi.dbcc_devicetype = DBT_DEVTYP_DEVICEINTERFACE
        dbi.dbcc_classguid = GUID_DEVINTERFACE_MONITOR
        user32.RegisterDeviceNotificationW(hwnd, ctypes.byref(dbi), DEVICE_NOTIFY_WINDOW_HANDLE)

        self.active = True
        self._ready.set()

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
