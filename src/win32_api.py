"""64-bit safe Windows API wrappers for USB Monitor v2.0.

Provides:
- Directory monitoring handles (`CreateFileW`, `ReadDirectoryChangesW`, `CancelIoEx`)
- Drive & volume discovery (`GetLogicalDrives`, `GetVolumeInformationW`, `GetDriveTypeW`, `QueryDosDeviceW`)
- Zero-contention Clipboard inspection (`GetClipboardSequenceNumber`, `CF_HDROP`, `Preferred DropEffect`)
- Named Mutex & Named Stop Event (with `Global\\` -> `Local\\` fallback)
- Hidden Win32 Message Window for Safe Eject (`DBT_DEVICEQUERYREMOVE`) and Windows Shutdown (`WM_QUERYENDSESSION`)
"""

import ctypes
from ctypes import wintypes
import threading
from typing import Callable, List, Optional, Tuple

# Use WinDLL with use_last_error=True so ctypes.get_last_error() is 100% reliable
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

# Pointer-sized types safe on both 32-bit and 64-bit Windows
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
ERROR_NOTIFY_ENUM_DIR = 1022
ERROR_OPERATION_ABORTED = 995
WAIT_OBJECT_0 = 0x00000000

# File / Directory access flags
FILE_LIST_DIRECTORY = 0x0001
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
FILE_SHARE_DELETE = 0x00000004
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000

# Directory change notification flags
FILE_NOTIFY_CHANGE_FILE_NAME = 0x0001
FILE_NOTIFY_CHANGE_DIR_NAME = 0x0002
FILE_NOTIFY_CHANGE_ATTRIBUTES = 0x0004
FILE_NOTIFY_CHANGE_SIZE = 0x0008
FILE_NOTIFY_CHANGE_LAST_WRITE = 0x0010

# Drive types
DRIVE_UNKNOWN = 0
DRIVE_NO_ROOT_DIR = 1
DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
DRIVE_REMOTE = 4
DRIVE_CDROM = 5
DRIVE_RAMDISK = 6

# Clipboard constants
CF_HDROP = 15
DROPEFFECT_COPY = 1
DROPEFFECT_MOVE = 2

# Window & Device Notification constants
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_DEVICECHANGE = 0x0219

DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEQUERYREMOVE = 0x8001
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVTYP_VOLUME = 0x00000002
DBT_DEVTYP_HANDLE = 0x00000006
DEVICE_NOTIFY_WINDOW_HANDLE = 0x00000000

# Event synchronization
EVENT_MODIFY_STATE = 0x0002

# ---------------------------------------------------------------------------
# Win32 API Function Signatures (64-bit safe)
# ---------------------------------------------------------------------------
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.CancelIoEx.restype = wintypes.BOOL

kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE

kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE

kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE

kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL

kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD

kernel32.GetLogicalDrives.argtypes = []
kernel32.GetLogicalDrives.restype = wintypes.DWORD

kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
kernel32.GetDriveTypeW.restype = wintypes.UINT

kernel32.QueryDosDeviceW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
kernel32.QueryDosDeviceW.restype = wintypes.DWORD

kernel32.GetVolumeInformationW.argtypes = [
    wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
]
kernel32.GetVolumeInformationW.restype = wintypes.BOOL

kernel32.ReadDirectoryChangesW.argtypes = [
    wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.BOOL,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, ctypes.c_void_p,
]
kernel32.ReadDirectoryChangesW.restype = wintypes.BOOL

kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
kernel32.GlobalLock.restype = ctypes.c_void_p

kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
kernel32.GlobalUnlock.restype = wintypes.BOOL

kernel32.GlobalSize.argtypes = [wintypes.HANDLE]
kernel32.GlobalSize.restype = ctypes.c_size_t

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL

user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL

user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE

user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class DROPFILES(ctypes.Structure):
    _fields_ = [
        ("pFiles", wintypes.DWORD),
        ("pt", wintypes.POINT),
        ("fNC", wintypes.BOOL),
        ("fWide", wintypes.BOOL),
    ]


class DEV_BROADCAST_HDR(ctypes.Structure):
    _fields_ = [
        ("dbch_size", wintypes.DWORD),
        ("dbch_devicetype", wintypes.DWORD),
        ("dbch_reserved", wintypes.DWORD),
    ]


class DEV_BROADCAST_VOLUME(ctypes.Structure):
    _fields_ = [
        ("dbcv_size", wintypes.DWORD),
        ("dbcv_devicetype", wintypes.DWORD),
        ("dbcv_reserved", wintypes.DWORD),
        ("dbcv_unitmask", wintypes.DWORD),
        ("dbcv_flags", wintypes.WORD),
    ]


class DEV_BROADCAST_HANDLE(ctypes.Structure):
    _fields_ = [
        ("dbch_size", wintypes.DWORD),
        ("dbch_devicetype", wintypes.DWORD),
        ("dbch_reserved", wintypes.DWORD),
        ("dbch_handle", wintypes.HANDLE),
        ("dbch_hdevnotify", ctypes.c_void_p),
        ("dbch_eventguid", ctypes.c_byte * 16),
        ("dbch_nameoffset", wintypes.LONG),
        ("dbch_data", ctypes.c_byte * 1),
    ]


user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM

user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
user32.UnregisterClassW.restype = wintypes.BOOL

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT

user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL

user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL

user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT

user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None

user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wintypes.BOOL

user32.RegisterDeviceNotificationW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
user32.RegisterDeviceNotificationW.restype = ctypes.c_void_p

user32.UnregisterDeviceNotification.argtypes = [ctypes.c_void_p]
user32.UnregisterDeviceNotification.restype = wintypes.BOOL


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def is_valid_handle(handle: Optional[int]) -> bool:
    return bool(handle) and handle != INVALID_HANDLE_VALUE


def open_directory_handle(path: str) -> Optional[int]:
    """Open a non-blocking shared directory handle suitable for ReadDirectoryChangesW."""
    h = kernel32.CreateFileW(
        path,
        FILE_LIST_DIRECTORY,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS,
        None,
    )
    if not is_valid_handle(h):
        return None
    return h


def create_single_instance_mutex(clean_key: str) -> Tuple[Optional[int], bool]:
    """Acquire a named mutex for single-instance enforcement.

    Returns `(handle, already_exists)`. Falls back to `Local\\` if `Global\\` fails
    due to missing privileges.
    """
    for prefix in ("Global\\", "Local\\"):
        name = f"{prefix}USB_Monitor_Instance_{clean_key}"
        h = kernel32.CreateMutexW(None, False, name)
        err = ctypes.get_last_error()
        if h:
            return h, (err == ERROR_ALREADY_EXISTS)
        if err != ERROR_ACCESS_DENIED:
            break
    return None, False


def create_stop_event(clean_key: str) -> Optional[int]:
    """Create a manual-reset named Event allowing graceful remote shutdown (`--stop`)."""
    for prefix in ("Global\\", "Local\\"):
        name = f"{prefix}USB_Monitor_Stop_{clean_key}"
        h = kernel32.CreateEventW(None, True, False, name)
        err = ctypes.get_last_error()
        if h:
            return h
        if err != ERROR_ACCESS_DENIED:
            break
    return None


def signal_stop_event(clean_key: str) -> bool:
    """Signal a running USB Monitor instance to shut down gracefully."""
    signaled = False
    for prefix in ("Global\\", "Local\\"):
        name = f"{prefix}USB_Monitor_Stop_{clean_key}"
        h = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, name)
        if h:
            try:
                if kernel32.SetEvent(h):
                    signaled = True
            finally:
                kernel32.CloseHandle(h)
    return signaled


def is_instance_running(clean_key: str) -> bool:
    """Check whether another USB Monitor instance is currently active for `clean_key`."""
    h, exists = create_single_instance_mutex(clean_key)
    if h:
        kernel32.CloseHandle(h)
    return exists


def get_logical_drives() -> List[str]:
    """Return list of mounted Windows logical drive roots (e.g. `['C:\\', 'E:\\']`)."""
    drives: List[str] = []
    try:
        bitmask = kernel32.GetLogicalDrives()
        for i in range(26):
            if bitmask & (1 << i):
                drives.append(f"{chr(ord('A') + i)}:\\")
    except Exception:
        pass
    return drives


def get_drive_type(drive_path: str) -> int:
    try:
        root = drive_path.rstrip("\\") + "\\"
        return int(kernel32.GetDriveTypeW(root))
    except Exception:
        return DRIVE_UNKNOWN


def get_dos_device_target(drive_letter: str) -> str:
    """Return the NT kernel device path behind a drive letter (e.g. `\\Device\\VeraCryptVolumeZ`)."""
    try:
        dev = drive_letter.rstrip("\\")
        if not dev.endswith(":"):
            dev += ":"
        buf = ctypes.create_unicode_buffer(1024)
        res = kernel32.QueryDosDeviceW(dev, buf, 1024)
        if res:
            return buf.value
    except Exception:
        pass
    return ""


def is_veracrypt_drive(drive_path: str) -> bool:
    """Accurately identify whether a drive letter is a mounted VeraCrypt/TrueCrypt volume."""
    target = get_dos_device_target(drive_path).lower()
    return ("veracrypt" in target) or ("truecrypt" in target)


def get_volume_info(drive: str) -> Tuple[str, str, Optional[str]]:
    """Return `(formatted_label, filesystem, serial_hex)` for a drive."""
    try:
        vol_buf = ctypes.create_unicode_buffer(1024)
        fs_buf = ctypes.create_unicode_buffer(1024)
        serial = wintypes.DWORD(0)
        drive_path = drive.rstrip("\\") + "\\"
        res = kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(drive_path),
            vol_buf, 1024,
            ctypes.byref(serial), None, None,
            fs_buf, 1024,
        )
        if res:
            serial_hex = f"{serial.value:08X}" if serial.value else None
            fs = fs_buf.value or "UNKNOWN"
            if vol_buf.value:
                return f"{vol_buf.value} ({fs})", fs, serial_hex
            return f"USB_DRIVE ({fs})", fs, serial_hex
    except Exception:
        pass
    return "USB_STORAGE", "UNKNOWN", None


_CF_PREF_DROP_EFFECT = user32.RegisterClipboardFormatW("Preferred DropEffect")


def get_clipboard_sequence_number() -> int:
    """Return Windows clipboard sequence counter without locking the clipboard."""
    try:
        return int(user32.GetClipboardSequenceNumber())
    except Exception:
        return 0


def read_clipboard_files() -> Tuple[List[str], bool]:
    """Read CF_HDROP file list and whether it was a Cut (`DROPEFFECT_MOVE`) operation.

    Only call this when `get_clipboard_sequence_number()` has changed to prevent
    clipboard contention with other apps.
    """
    files: List[str] = []
    is_cut = False
    try:
        if not user32.OpenClipboard(None):
            return files, is_cut
        try:
            h_drop = user32.GetClipboardData(CF_HDROP)
            if not h_drop:
                return files, is_cut

            size = kernel32.GlobalSize(h_drop)
            if size > ctypes.sizeof(DROPFILES):
                p_drop = kernel32.GlobalLock(h_drop)
                if p_drop:
                    try:
                        drop = DROPFILES.from_address(p_drop)
                        if drop.fWide and drop.pFiles < size:
                            raw = ctypes.string_at(p_drop + drop.pFiles, size - drop.pFiles)
                            files = [
                                s.strip()
                                for s in raw.decode("utf-16le", errors="ignore").split("\x00")
                                if s.strip()
                            ]
                    finally:
                        kernel32.GlobalUnlock(h_drop)

            if files and _CF_PREF_DROP_EFFECT:
                h_eff = user32.GetClipboardData(_CF_PREF_DROP_EFFECT)
                if h_eff and kernel32.GlobalSize(h_eff) >= 4:
                    p_eff = kernel32.GlobalLock(h_eff)
                    if p_eff:
                        try:
                            effect = ctypes.c_uint32.from_address(p_eff).value
                            is_cut = bool(effect & DROPEFFECT_MOVE) and not bool(effect & DROPEFFECT_COPY)
                        finally:
                            kernel32.GlobalUnlock(h_eff)
        finally:
            user32.CloseClipboard()
    except Exception:
        pass
    return files, is_cut


class SystemEventWindow:
    """Hidden top-level Win32 message window for Safe Eject & Windows Shutdown.

    Listens for:
    - `WM_DEVICECHANGE` (`DBT_DEVICEQUERYREMOVE`, `DBT_DEVICEREMOVECOMPLETE`):
      immediately releases directory handles when user clicks "Safely Remove Hardware",
      preventing Windows' "This device is currently in use" error!
    - `WM_QUERYENDSESSION` / `WM_ENDSESSION`:
      flushes logs and records clean `PLUG-OUT` when Windows shuts down or logs off.
    """

    def __init__(
        self,
        drive_letter: str,
        on_safe_eject: Callable[[str], None],
        on_shutdown: Callable[[], None],
    ):
        self.drive_letter = drive_letter.upper().rstrip("\\:")
        self.on_safe_eject = on_safe_eject
        self.on_shutdown = on_shutdown

        self._hwnd: Optional[int] = None
        self._hdevnotify: Optional[int] = None
        self._notify_dir_handle: Optional[int] = None
        self._class_name = f"USBMonitorMsgWin_{id(self)}"
        self._wndproc = WNDPROC(self._window_proc)
        self._ready = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self, watch_path: Optional[str] = None) -> None:
        self._thread = threading.Thread(
            target=self._run_loop, args=(watch_path,), daemon=True, name="Win32EventWindow"
        )
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def stop(self) -> None:
        hwnd = self._hwnd
        if hwnd:
            try:
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass

    def _release_notify_handle(self) -> None:
        if self._hdevnotify:
            try:
                user32.UnregisterDeviceNotification(self._hdevnotify)
            except Exception:
                pass
            self._hdevnotify = None
        if self._notify_dir_handle:
            try:
                kernel32.CloseHandle(self._notify_dir_handle)
            except Exception:
                pass
            self._notify_dir_handle = None

    def _matches_our_drive_mask(self, unitmask: int) -> bool:
        if len(self.drive_letter) != 1 or not self.drive_letter.isalpha():
            return False
        bit = 1 << (ord(self.drive_letter) - ord("A"))
        return bool(unitmask & bit)

    def _window_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_QUERYENDSESSION:
                self._release_notify_handle()
                self.on_shutdown()
                return 1
            elif msg == WM_ENDSESSION:
                if wparam:
                    self._release_notify_handle()
                    self.on_shutdown()
                return 0
            elif msg == WM_DEVICECHANGE:
                if wparam in (DBT_DEVICEQUERYREMOVE, DBT_DEVICEREMOVECOMPLETE) and lparam:
                    hdr = DEV_BROADCAST_HDR.from_address(lparam)
                    matched = False
                    if hdr.dbch_devicetype == DBT_DEVTYP_HANDLE:
                        matched = True
                    elif hdr.dbch_devicetype == DBT_DEVTYP_VOLUME:
                        vol = DEV_BROADCAST_VOLUME.from_address(lparam)
                        if self._matches_our_drive_mask(vol.dbcv_unitmask):
                            matched = True
                    if matched:
                        reason = "SAFE EJECT" if wparam == DBT_DEVICEQUERYREMOVE else "REMOVED"
                        self._release_notify_handle()
                        self.on_safe_eject(reason)
                        return 1
            elif msg == WM_CLOSE:
                self._release_notify_handle()
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                self._release_notify_handle()
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run_loop(self, watch_path: Optional[str]) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.lpszClassName = self._class_name

        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            self._ready.set()
            return

        try:
            hwnd = user32.CreateWindowExW(
                0, self._class_name, "USBMonitorHiddenWindow", 0,
                0, 0, 0, 0, 0, 0, hinst, None,
            )
            if not hwnd:
                self._ready.set()
                return
            self._hwnd = hwnd

            # Register handle-based notification if monitoring a real drive root
            if watch_path and self.drive_letter:
                h_dir = open_directory_handle(watch_path)
                if h_dir:
                    self._notify_dir_handle = h_dir
                    flt = DEV_BROADCAST_HANDLE()
                    flt.dbch_size = ctypes.sizeof(DEV_BROADCAST_HANDLE)
                    flt.dbch_devicetype = DBT_DEVTYP_HANDLE
                    flt.dbch_handle = h_dir
                    self._hdevnotify = user32.RegisterDeviceNotificationW(
                        hwnd, ctypes.byref(flt), DEVICE_NOTIFY_WINDOW_HANDLE
                    )

            self._ready.set()

            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._release_notify_handle()
            self._hwnd = None
            try:
                user32.UnregisterClassW(self._class_name, hinst)
            except Exception:
                pass
