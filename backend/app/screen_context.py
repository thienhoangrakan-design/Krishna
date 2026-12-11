import ctypes
import ctypes.wintypes as wintypes
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

# Default Privacy Blocklist — Krishna automatically pauses screen awareness on sensitive windows
DEFAULT_PRIVACY_BLOCKLIST: List[str] = [
    "krishna",
    "ngân hàng",
    "bank",
    "vietcombank",
    "techcombank",
    "mbbank",
    "tpbank",
    "vpbank",
    "bidv",
    "agribank",
    "momo",
    "zalopay",
    "keepass",
    "bitwarden",
    "1password",
    "lastpass",
    "password",
    "mật khẩu",
    "incognito",
    "inprivate",
    "ẩn danh",
    "otp",
    "đăng nhập",
    "sign in",
    "login",
    "gmail",
    "outlook",
    "messenger",
    "zalo",
    "telegram",
    "discord",
    "settings",
    "cài đặt",
    "task manager",
]

# Known indie / offline / PC game executable names & title keywords
GAME_KEYWORDS: List[str] = [
    "football manager",
    "fm24",
    "fm25",
    "fm26",
    "fm27",
    "ea sports fc",
    "fc 25",
    "fc 26",
    "fifa",
    "efootball",
    "stardew",
    "miside",
    "roblox",
    "hollow knight",
    "silksong",
    "terraria",
    "minecraft",
    "hades",
    "celeste",
    "dead cells",
    "cuphead",
    "undertale",
    "deltarune",
    "omori",
    "balatro",
    "slay the spire",
    "vampire survivors",
    "dave the diver",
    "ori and the",
    "gris",
    "katana zero",
    "hotline miami",
    "factorio",
    "rimworld",
    "dontstarve",
    "don't starve",
    "subnautica",
    "palworld",
    "genshin",
    "honkai",
    "wuthering",
    "elden ring",
    "dark souls",
    "sekiro",
    "witcher",
    "cyberpunk",
    "skyrim",
    "baldur",
    "persona",
    "league of legends",
    "valorant",
    "dota",
    "cs2",
    "counter-strike",
    "osu!",
    "retroarch",
    "ppsspp",
    "pcsx2",
    "dolphin",
    "yuzu",
    "ryujinx",
    "citra",
    "mgba",
    "rpg_rt",
    "renpy",
]

NON_GAME_PROCS = {
    "explorer.exe",
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "code.exe",
    "devenv.exe",
    "windowsterminal.exe",
    "powershell.exe",
    "cmd.exe",
    "notepad.exe",
    "winword.exe",
    "excel.exe",
    "powerpnt.exe",
    "electron.exe",
    "python.exe",
    "applicationframehost.exe",
    "searchhost.exe",
    "shellexperiencehost.exe",
    "lockapp.exe",
}


@dataclass
class ActiveWindowInfo:
    title: str
    process_name: str
    is_blocked: bool
    is_game: bool
    is_fullscreen: bool
    category: str  # blocked | game | media | browser | coding | app | unknown
    display_label: str


def _read_win32_foreground() -> tuple[str, str, bool]:
    """Read active window title, process exe name, and fullscreen flag via Win32 API (0 VRAM, <1ms)."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", "", False

    length = user32.GetWindowTextLengthW(hwnd)
    title = ""
    if length > 0:
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc_name = ""
    if pid.value:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if hproc:
            try:
                size = wintypes.DWORD(512)
                pbuf = ctypes.create_unicode_buffer(512)
                if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(size)):
                    proc_name = Path(pbuf.value).name
            finally:
                kernel32.CloseHandle(hproc)

    # Check if window covers full screen (common for games / full-screen videos)
    is_fullscreen = False
    try:
        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            sw = user32.GetSystemMetrics(0)
            sh = user32.GetSystemMetrics(1)
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if sw > 0 and sh > 0 and w >= sw - 4 and h >= sh - 4:
                is_fullscreen = True
    except Exception:
        pass

    return title, proc_name, is_fullscreen


def inspect_active_window(custom_blocklist: Optional[List[str]] = None) -> ActiveWindowInfo:
    title, proc_name, is_fullscreen = _read_win32_foreground()
    if not title and not proc_name:
        return ActiveWindowInfo("", "", True, False, False, "unknown", "")

    blocklist = [b.strip().lower() for b in (custom_blocklist if custom_blocklist is not None else DEFAULT_PRIVACY_BLOCKLIST) if b.strip()]
    combined = f"{title} {proc_name}".lower()

    for kw in blocklist:
        if kw in combined:
            return ActiveWindowInfo(
                title="",
                process_name="",
                is_blocked=True,
                is_game=False,
                is_fullscreen=False,
                category="blocked",
                display_label="Đang tạm ẩn để bảo vệ quyền riêng tư",
            )

    proc_low = proc_name.lower()
    is_game = any(gk in combined for gk in GAME_KEYWORDS)
    if not is_game and is_fullscreen and proc_low and proc_low not in NON_GAME_PROCS:
        is_game = True

    if is_game:
        category = "game"
        clean_title = title or Path(proc_name).stem
        display = f"Đang chơi game: {clean_title}"
    elif any(k in combined for k in ("youtube", "netflix", "bilibili", "twitch", "vlc", "mpv", "anime", "manga")):
        category = "media"
        display = f"Đang xem/giải trí: {title[:90]}"
    elif proc_low in ("code.exe", "devenv.exe", "pycharm64.exe", "idea64.exe", "cursor.exe"):
        category = "coding"
        display = f"Đang làm việc trên {Path(proc_name).stem}: {title[:70]}"
    elif proc_low in ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"):
        category = "browser"
        display = f"Đang lướt web: {title[:90]}"
    else:
        category = "app"
        display = f"Đang mở: {title[:90] or proc_name}"

    return ActiveWindowInfo(
        title=title[:140],
        process_name=proc_name[:80],
        is_blocked=False,
        is_game=is_game,
        is_fullscreen=is_fullscreen,
        category=category,
        display_label=display,
    )


def capture_foreground_ocr_in_memory(max_chars: int = 420) -> str:
    """
    Level 1.5 Local Windows Native OCR (0 MB VRAM, 100% offline, zero image files written to disk).
    Captures active foreground window rect into RAM and runs Windows.Media.OcrEngine directly.
    Only invoked AFTER Privacy Blocklist check passes!
    """
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return ""
    x, y = max(0, rect.left), max(0, rect.top)
    w, h = rect.right - x, rect.bottom - y
    if w < 120 or h < 100:
        return ""
    # Cap capture size cleanly to primary screen dimensions
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    w = min(w, max(120, sw - x))
    h = min(h, max(100, sh - y))

    ps_script = f"""
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($WinRtTask, $ResultType) {{
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}}

$bmp = New-Object System.Drawing.Bitmap({w}, {h})
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen({x}, {y}, 0, 0, $bmp.Size)
$g.Dispose()

$ms = New-Object System.IO.MemoryStream
$bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
$ms.Position = 0

$ras = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$outStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForWrite($ras)
$ms.CopyTo($outStream)
$outStream.Flush()
$ms.Dispose()
$ras.Seek(0)

$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder])
$softBmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {{
    $lang = [Windows.Globalization.Language]::new('en-US')
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}}
if ($engine) {{
    $res = Await ($engine.RecognizeAsync($softBmp)) ([Windows.Media.Ocr.OcrResult])
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    Write-Output $res.Text
}}
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            return ""
        raw = re.sub(r"\s+", " ", (proc.stdout or "")).strip()
        return raw[:max_chars]
    except Exception:
        return ""


class ScreenActivityTracker:
    """Remembers last visible non-Krishna activity (and optional OCR snippet) so Krishna knows your game context."""

    def __init__(self) -> None:
        self.last_visible: Optional[ActiveWindowInfo] = None
        self.last_seen_at: float = 0.0
        self.last_ocr_text: str = ""
        self.last_ocr_at: float = 0.0
        self.last_commented_title: str = ""
        self.last_comment_at: float = 0.0

    def sample(self, blocklist: Optional[List[str]] = None, include_ocr: bool = False) -> Dict[str, object]:
        info = inspect_active_window(blocklist)
        now = time.time()
        ocr_text = ""

        if not info.is_blocked and info.display_label:
            self.last_visible = info
            self.last_seen_at = now
            if include_ocr:
                # Throttle OCR to once every 4s max to stay super lightweight
                if (now - self.last_ocr_at) >= 4.0 or not self.last_ocr_text:
                    captured = capture_foreground_ocr_in_memory(max_chars=420)
                    if captured:
                        self.last_ocr_text = captured
                        self.last_ocr_at = now
                ocr_text = self.last_ocr_text

        effective = info
        if info.is_blocked and self.last_visible and (now - self.last_seen_at) <= 90:
            raw_title, raw_proc, _ = _read_win32_foreground()
            if "krishna" in f"{raw_title} {raw_proc}".lower() or raw_proc.lower() == "electron.exe":
                effective = self.last_visible
                if include_ocr and (now - self.last_ocr_at) <= 90:
                    ocr_text = self.last_ocr_text

        return {
            "active_title": effective.title if not effective.is_blocked else "",
            "process_name": effective.process_name if not effective.is_blocked else "",
            "is_blocked": effective.is_blocked,
            "is_game": effective.is_game,
            "category": effective.category,
            "display_label": effective.display_label,
            "ocr_text": ocr_text if not effective.is_blocked else "",
        }
