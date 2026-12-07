"""
NyxRec - a small, quiet screen recorder for Windows.
(c) 2026 Nyx / BuiltByNyx

Capture and encoding are handled by FFmpeg (gdigrab + x264), so the app itself
stays idle while recording. The UI is Qt (PySide6).
"""
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import (QAbstractNativeEventFilter, QPoint, QPointF, QRect,
                            QRectF, QSize, Qt, QTimer, QUrl, Signal, QObject)
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QGuiApplication,
                           QIcon, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox,
                               QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

APP = "NyxRec"
VERSION = "0.1.0"
IS_WIN = sys.platform == "win32"

C = dict(bg="#151618", surface="#1b1c1f", raised="#232529", border="#2c2e33",
         text="#e8e8ea", muted="#868991", faint="#5c5f66",
         accent="#e5484d", accent_h="#ee5b60", accent_p="#cf3d42")


# --------------------------------------------------------------------------- #
#  Paths / settings
# --------------------------------------------------------------------------- #
def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    p = Path(base) / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_output() -> str:
    vids = Path.home() / "Videos"
    p = (vids if vids.exists() else Path.home()) / APP
    return str(p)


DEFAULTS = dict(mode="screen", fps=30, quality="Balanced", cursor=True, countdown=3,
                folder=default_output(), mic="", sysaudio="auto", recent=[])


def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads((data_dir() / "settings.json").read_text("utf-8")))
    except Exception:
        pass
    return s


def save_settings(s: dict):
    try:
        (data_dir() / "settings.json").write_text(json.dumps(s, indent=2), "utf-8")
    except Exception:
        pass


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


NOWIN = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW


# --------------------------------------------------------------------------- #
#  Windows helpers (monitors, windows, capture exclusion, hotkeys)
# --------------------------------------------------------------------------- #
def get_monitors():
    """Physical-pixel monitor rectangles. Falls back to Qt screens."""
    mons = []
    if IS_WIN:
        class RECT(ctypes.Structure):
            _fields_ = [("l", wintypes.LONG), ("t", wintypes.LONG),
                        ("r", wintypes.LONG), ("b", wintypes.LONG)]

        class MIEX(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT),
                        ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]

        proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HANDLE, wintypes.HDC,
                                  ctypes.POINTER(RECT), wintypes.LPARAM)

        def cb(hmon, hdc, rc, lp):
            mi = MIEX()
            mi.cbSize = ctypes.sizeof(MIEX)
            ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
            r = mi.rcMonitor
            mons.append(dict(name=mi.szDevice, x=r.l, y=r.t, w=r.r - r.l, h=r.b - r.t,
                             primary=bool(mi.dwFlags & 1)))
            return 1

        try:
            ctypes.windll.user32.EnumDisplayMonitors(None, None, proc(cb), 0)
        except Exception:
            mons = []
    if not mons:
        for i, s in enumerate(QGuiApplication.screens()):
            g, d = s.geometry(), s.devicePixelRatio()
            mons.append(dict(name=s.name(), x=int(g.x() * d), y=int(g.y() * d),
                             w=int(g.width() * d), h=int(g.height() * d),
                             primary=(s == QGuiApplication.primaryScreen())))
    mons.sort(key=lambda m: (not m["primary"], m["x"], m["y"]))
    return mons


def monitor_label(i, m):
    name = "Main display" if m["primary"] else f"Display {i + 1}"
    return f"{name}  ·  {m['w']}×{m['h']}"


def list_windows():
    if not IS_WIN:
        return []
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    out = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lp):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return 1
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return 1
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        if cloaked.value or title in ("Program Manager", "Settings") or title.startswith(APP):
            return 1
        out.append(title)
        return 1

    user32.EnumWindows(proc(cb), 0)
    return out


def exclude_from_capture(widget: QWidget):
    """Keep our own windows out of the recording (Windows 10 2004+)."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11)
    except Exception:
        pass


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, handlers):
        super().__init__()
        self.handlers = handlers  # id -> callable

    def nativeEventFilter(self, event_type, message):
        if IS_WIN and event_type == b"windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam in self.handlers:
                    QTimer.singleShot(0, self.handlers[msg.wParam])
                    return True, 0
            except Exception:
                pass
        return False, 0


def register_hotkey(hid, vk):
    if IS_WIN:
        return bool(ctypes.windll.user32.RegisterHotKey(None, hid, 0x4000, vk))
    return False


# --------------------------------------------------------------------------- #
#  Recorder (FFmpeg)
# --------------------------------------------------------------------------- #
def list_audio_devices():
    if not IS_WIN:
        return []
    try:
        r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-list_devices", "true",
                            "-f", "dshow", "-i", "dummy"], capture_output=True, text=True,
                           creationflags=NOWIN, timeout=10, errors="replace")
        names = re.findall(r'"([^"]+)"\s+\(audio\)', r.stderr)
        seen, res = set(), []
        for n in names:
            if n not in seen:
                seen.add(n)
                res.append(n)
        return res
    except Exception:
        return []


QUALITY_CRF = {"Small file": 28, "Balanced": 23, "High": 18}

SYS_RATE = 48000
SYS_TRIM = 0.4   # seconds of audio dropped at the start: FFmpeg needs a moment before its first video frame


def list_speakers():
    try:
        import soundcard as sc
        return [s.name for s in sc.all_speakers()]
    except Exception:
        return []


class SysCapture:
    """Records whatever plays on an output device (WASAPI loopback) into a WAV file.
    Loopback delivers nothing while the device is silent, so gaps are filled with
    zeros based on the wall clock to keep audio and video the same length."""

    def __init__(self, name):
        self.name = name          # "" = default output
        self.chunks, self.err = [], ""
        self.flag = threading.Event()
        self.t0 = self.t1 = 0.0
        self.th = None

    def start(self):
        self.t0 = time.monotonic()
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def request_stop(self):
        if not self.flag.is_set():
            self.t1 = time.monotonic()
            self.flag.set()

    def _push(self, np, data, written):
        data = np.asarray(data, dtype="float32")
        if data.ndim == 1:
            data = np.stack([data, data], 1)
        gap = int((time.monotonic() - self.t0) * SYS_RATE) - (written + len(data))
        if gap > SYS_RATE * 0.08:
            self.chunks.append(np.zeros((gap, 2), dtype="float32"))
            written += gap
        self.chunks.append(data)
        return written + len(data)

    def _run(self):
        try:
            import numpy as np
            written = 0
            if os.environ.get("NYXREC_FAKE_SRC"):   # dev/testing hook: tone with a silent gap
                n = 0
                while not self.flag.is_set():
                    time.sleep(0.043)
                    if 1.0 < time.monotonic() - self.t0 < 1.6:
                        continue
                    x = 0.2 * np.sin(2 * np.pi * 440 * (np.arange(2048) + n) / SYS_RATE)
                    n += 2048
                    written = self._push(np, np.stack([x, x], 1), written)
                return
            import soundcard as sc
            spk = next((s for s in sc.all_speakers() if s.name == self.name), None) if self.name else None
            spk = spk or sc.default_speaker()
            mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
            with mic.recorder(samplerate=SYS_RATE, channels=2) as rec:
                while not self.flag.is_set():
                    written = self._push(np, rec.record(numframes=2048), written)
        except Exception as e:
            self.err = f"System sound unavailable ({e})"

    def finish(self, wav: Path) -> bool:
        self.request_stop()
        if self.th:
            self.th.join(1.0)
        import numpy as np
        chunks = list(self.chunks)
        total = sum(len(c) for c in chunks)
        want = int((self.t1 - self.t0) * SYS_RATE)
        if want > total:
            chunks.append(np.zeros((want - total, 2), dtype="float32"))
        if not chunks:
            return False
        pcm = (np.clip(np.concatenate(chunks), -1, 1) * 32767).astype("<i2")
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SYS_RATE)
            w.writeframes(pcm.tobytes())
        return True



class Recorder(QObject):
    finished = Signal(str, str)  # (path, error)

    def __init__(self):
        super().__init__()
        self.proc = None
        self.segments = []
        self.tmp = None
        self.cfg = {}
        self.active = False
        self.cap = None
        self.wavs = {}
        self.warn = ""

    # -- command ---------------------------------------------------------- #
    def _build(self, out: Path):
        c = self.cfg
        cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error"]
        fake = os.environ.get("NYXREC_FAKE_SRC")  # dev/testing hook
        if fake:
            cmd += ["-re", "-f", "lavfi", "-i", f"testsrc=size=640x360:rate={c['fps']}"]
        else:
            cmd += ["-f", "gdigrab", "-framerate", str(c["fps"]),
                    "-draw_mouse", "1" if c["cursor"] else "0"]
            if c["mode"] == "window":
                cmd += ["-i", f"title={c['window']}"]
            else:
                r = c["rect"]
                cmd += ["-offset_x", str(r[0]), "-offset_y", str(r[1]),
                        "-video_size", f"{r[2]}x{r[3]}", "-i", "desktop"]
        audio = [c["mic"]] if c["mic"] else []
        for d in audio:
            cmd += ["-f", "dshow", "-thread_queue_size", "1024", "-i", f"audio={d}"]
        cmd += ["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p"]
        if audio:
            cmd += ["-map", "0:v", "-map", "1:a", "-af", "aresample=async=1:first_pts=0"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(c["crf"]),
                "-g", str(c["fps"] * 2), "-threads", "0"]
        if audio:
            cmd += ["-c:a", "aac", "-b:a", "160k"]
        cmd += [str(out)]
        return cmd

    def _spawn(self):
        out = self.tmp / f"seg{len(self.segments):03d}.mkv"
        log = open(self.tmp / "ffmpeg.log", "ab")
        env = dict(os.environ)
        env["__COMPAT_LAYER"] = "HIGHDPIAWARE"  # gdigrab needs physical coordinates
        self.proc = subprocess.Popen(self._build(out), stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=log, env=env,
                                     creationflags=NOWIN)
        self.segments.append(out)
        if self.cfg.get("sys") is not None:
            self.cap = SysCapture(self.cfg["sys"])
            self.cap.start()

    def _halt(self):
        cap = self.cap
        if cap:
            cap.request_stop()
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                p.stdin.write(b"q")
                p.stdin.flush()
            except Exception:
                pass
            try:
                p.wait(timeout=12)
            except Exception:
                p.kill()
        if cap:
            self.cap = None
            wav = self.segments[-1].with_suffix(".wav")
            try:
                if cap.finish(wav):
                    self.wavs[self.segments[-1]] = wav
            except Exception as e:
                cap.err = str(e)
            if cap.err:
                self.warn = cap.err

    # -- public ----------------------------------------------------------- #
    def start(self, cfg):
        self.cfg = cfg
        self.tmp = Path(tempfile.mkdtemp(prefix="nyxrec_"))
        self.segments, self.wavs, self.warn = [], {}, ""
        self.active = True
        self._spawn()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def log_tail(self):
        try:
            t = (self.tmp / "ffmpeg.log").read_text("utf-8", "replace").strip().splitlines()
            return " ".join(t[-3:])[:300]
        except Exception:
            return ""

    def pause(self):
        self._halt()

    def resume(self):
        self._spawn()

    def stop(self):
        self.active = False
        threading.Thread(target=self._finalize, daemon=True).start()

    def abort(self):
        self.active = False
        self._halt()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _finalize(self):
        try:
            self._halt()
            good = [s for s in self.segments if s.exists() and s.stat().st_size > 2048]
            if not good:
                err = self.log_tail() or "Nothing was captured."
                shutil.rmtree(self.tmp, ignore_errors=True)
                self.finished.emit("", err)
                return
            mixed = []
            for sgm in good:
                wav = self.wavs.get(sgm)
                if not (wav and wav.exists()):
                    mixed.append(sgm)
                    continue
                o = sgm.with_name(sgm.stem + "_m.mkv")
                cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(sgm),
                       "-ss", str(SYS_TRIM), "-i", str(wav)]
                if self.cfg["mic"]:
                    cmd += ["-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest,volume=2[a]",
                            "-map", "0:v", "-map", "[a]"]
                else:
                    cmd += ["-map", "0:v", "-map", "1:a"]
                cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(o)]
                r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NOWIN, errors="replace")
                if r.returncode == 0 and o.exists():
                    mixed.append(o)
                else:
                    mixed.append(sgm)
                    self.warn = "System sound could not be mixed in."
            good = mixed
            out = Path(self.cfg["out"])
            out.parent.mkdir(parents=True, exist_ok=True)
            lst = self.tmp / "list.txt"
            lst.write_text("".join("file '%s'\n" % str(s).replace("\\", "/").replace("'", r"'\''")
                                   for s in good), "utf-8")
            r = subprocess.run([ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
                                "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                                "-movflags", "+faststart", str(out)],
                               capture_output=True, text=True, creationflags=NOWIN,
                               errors="replace")
            if r.returncode != 0 or not out.exists():
                self.finished.emit("", (r.stderr or "Could not write the file.")[:300])
            else:
                self.finished.emit(str(out), "")
        except Exception as e:  # pragma: no cover
            self.finished.emit("", str(e))
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)


# --------------------------------------------------------------------------- #
#  Small drawn widgets
# --------------------------------------------------------------------------- #
def logo_pixmap(size=64):
    import base64
    from logo_data import LOGO_B64
    pm = QPixmap()
    pm.loadFromData(base64.b64decode(LOGO_B64), "PNG")
    return pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class IconButton(QAbstractButton):
    def __init__(self, kind, size=30, danger=False):
        super().__init__()
        self.kind, self.danger = kind, danger
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse()
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent"] if self.danger and self.kind == "close" else C["raised"]))
            p.drawRoundedRect(self.rect(), 7, 7)
        col = QColor(C["text"] if hot else C["muted"])
        pen = QPen(col, 1.6, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        c = QPointF(self.width() / 2, self.height() / 2)
        k = self.kind
        if k == "min":
            p.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
        elif k == "close":
            p.drawLine(QPointF(c.x() - 4.5, c.y() - 4.5), QPointF(c.x() + 4.5, c.y() + 4.5))
            p.drawLine(QPointF(c.x() - 4.5, c.y() + 4.5), QPointF(c.x() + 4.5, c.y() - 4.5))
        elif k == "pause":
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 6, 3.6, 12), 1, 1)
            p.drawRoundedRect(QRectF(c.x() + 1.4, c.y() - 6, 3.6, 12), 1, 1)
        elif k == "play":
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            path = QPainterPath()
            path.moveTo(c.x() - 4, c.y() - 6.5)
            path.lineTo(c.x() + 6, c.y())
            path.lineTo(c.x() - 4, c.y() + 6.5)
            path.closeSubpath()
            p.drawPath(path)
        elif k == "stop":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent"]))
            p.drawRoundedRect(QRectF(c.x() - 5.5, c.y() - 5.5, 11, 11), 2, 2)
        elif k == "folder":
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            x, y = c.x() - 7, c.y() - 5
            path.moveTo(x, y + 1.5)
            path.lineTo(x, y + 10)
            path.lineTo(x + 14, y + 10)
            path.lineTo(x + 14, y + 3)
            path.lineTo(x + 6, y + 3)
            path.lineTo(x + 4.5, y)
            path.lineTo(x + 1.5, y)
            path.closeSubpath()
            p.drawPath(path)


class Switch(QAbstractButton):
    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(38, 22)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        p.setBrush(QColor(C["text"] if on else C["raised"]))
        p.setPen(QPen(QColor(C["text"] if on else C["border"]), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, 37, 21), 10.5, 10.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["bg"] if on else C["muted"]))
        p.drawEllipse(QRectF(20 if on else 4, 4, 14, 14))


class Combo(QComboBox):
    opening = Signal()

    def showPopup(self):
        self.opening.emit()
        super().showPopup()


def make_arrow_png() -> str:
    pm = QPixmap(20, 20)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(C["muted"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline([QPointF(6, 8), QPointF(10, 12), QPointF(14, 8)])
    p.end()
    path = Path(tempfile.gettempdir()) / "nyxrec_arrow.png"
    pm.save(str(path))
    return str(path).replace("\\", "/")


def build_qss(arrow):
    return f"""
    QWidget {{ color:{C['text']}; font-family:'Segoe UI Variable Text','Segoe UI','Inter','Noto Sans',sans-serif; font-size:13px; }}
    #shell {{ background:{C['bg']}; border:1px solid {C['border']}; border-radius:12px; }}
    QLabel#brand {{ font-size:13px; font-weight:600; }}
    QLabel#sec {{ color:{C['faint']}; font-size:10px; font-weight:700; }}
    QLabel#muted {{ color:{C['muted']}; font-size:12px; }}
    QLabel#status {{ color:{C['muted']}; font-size:12px; }}
    QFrame#card {{ background:{C['surface']}; border:1px solid {C['border']}; border-radius:10px; }}
    QFrame#hair {{ background:{C['border']}; max-height:1px; min-height:1px; border:none; }}
    QFrame#seg {{ background:{C['surface']}; border:1px solid {C['border']}; border-radius:9px; }}
    QPushButton#segbtn {{ background:transparent; border:none; border-radius:6px; padding:7px 0; color:{C['muted']}; font-weight:600; }}
    QPushButton#segbtn:hover {{ color:{C['text']}; }}
    QPushButton#segbtn:checked {{ background:{C['raised']}; color:{C['text']}; }}
    QComboBox {{ background:{C['raised']}; border:1px solid {C['border']}; border-radius:7px; padding:6px 28px 6px 10px; min-height:20px; }}
    QComboBox:hover {{ border-color:{C['faint']}; }}
    QComboBox::drop-down {{ border:none; width:26px; }}
    QComboBox::down-arrow {{ image:url({arrow}); width:20px; height:20px; }}
    QComboBox QAbstractItemView {{ background:{C['surface']}; border:1px solid {C['border']}; border-radius:6px; padding:4px; outline:0; selection-background-color:{C['raised']}; selection-color:{C['text']}; }}
    QPushButton#ghost {{ background:{C['raised']}; border:1px solid {C['border']}; border-radius:7px; padding:6px 12px; }}
    QPushButton#ghost:hover {{ border-color:{C['faint']}; }}
    QPushButton#rec {{ background:{C['accent']}; border:none; border-radius:9px; color:white; font-size:14px; font-weight:600; min-height:44px; }}
    QPushButton#rec:hover {{ background:{C['accent_h']}; }}
    QPushButton#rec:pressed {{ background:{C['accent_p']}; }}
    QPushButton#rec:disabled {{ background:{C['raised']}; color:{C['faint']}; }}
    QPushButton#recent {{ background:transparent; border:none; text-align:left; padding:5px 2px; color:{C['muted']}; }}
    QPushButton#recent:hover {{ color:{C['text']}; }}
    #bar {{ background:{C['bg']}; border:1px solid {C['border']}; border-radius:22px; }}
    QLabel#time {{ font-size:14px; font-weight:600; }}
    """


def row(label, widget, hint=None):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(12)
    lab = QLabel(label)
    lab.setMinimumWidth(92)
    h.addWidget(lab)
    h.addWidget(widget, 1)
    return w


def section(text):
    l = QLabel(text.upper())
    l.setObjectName("sec")
    f = l.font()
    f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
    l.setFont(f)
    return l


def card():
    f = QFrame()
    f.setObjectName("card")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 12, 14, 12)
    v.setSpacing(10)
    return f, v


# --------------------------------------------------------------------------- #
#  Region picker
# --------------------------------------------------------------------------- #
class RegionPicker(QWidget):
    picked = Signal(tuple)   # logical QRect as (x, y, w, h) relative to screen
    cancelled = Signal()

    def __init__(self, screen):
        super().__init__()
        self.scr = screen
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setGeometry(screen.geometry())
        self.a = self.b = None

    def rect(self):
        if not (self.a and self.b):
            return QRect()
        return QRect(self.a, self.b).normalized()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            self.cancelled.emit()

    def mousePressEvent(self, e):
        self.a = self.b = e.position().toPoint()
        self.update()

    def mouseMoveEvent(self, e):
        if self.a:
            self.b = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e):
        r = self.rect()
        self.close()
        if r.width() >= 48 and r.height() >= 48:
            self.picked.emit((r.x(), r.y(), r.width(), r.height()))
        else:
            self.cancelled.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect() if False else self.geometry().translated(-self.x(), -self.y()),
                   QColor(0, 0, 0, 120))
        r = self.rect()
        if r.isNull():
            p.setPen(QColor(255, 255, 255, 210))
            p.setFont(QFont(self.font().family(), 13))
            p.drawText(self.geometry().translated(-self.x(), -self.y()), Qt.AlignCenter,
                       "Drag to select an area   ·   Esc to cancel")
            return
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(r, Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.fillRect(r, QColor(255, 255, 255, 6))
        p.setPen(QPen(QColor(255, 255, 255, 230), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r.adjusted(0, 0, -1, -1))
        d = self.scr.devicePixelRatio()
        t = f"{int(r.width() * d)} × {int(r.height() * d)}"
        p.setFont(QFont(self.font().family(), 10, QFont.DemiBold))
        tw = p.fontMetrics().horizontalAdvance(t) + 16
        ty = r.bottom() + 8 if r.bottom() + 34 < self.height() else r.top() - 30
        pill = QRectF(r.center().x() - tw / 2, ty, tw, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(21, 22, 24, 235))
        p.drawRoundedRect(pill, 6, 6)
        p.setPen(QColor(C["text"]))
        p.drawText(pill, Qt.AlignCenter, t)


# --------------------------------------------------------------------------- #
#  Floating control bar (shown while recording)
# --------------------------------------------------------------------------- #
class RecBar(QWidget):
    toggle_pause = Signal()
    stop = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("bar")
        outer.addWidget(shell)
        h = QHBoxLayout(shell)
        h.setContentsMargins(18, 6, 8, 6)
        h.setSpacing(10)
        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        h.addWidget(self.dot)
        self.time = QLabel("00:00")
        self.time.setObjectName("time")
        self.time.setMinimumWidth(48)
        h.addWidget(self.time)
        self.pbtn = IconButton("pause", 32)
        self.pbtn.clicked.connect(self.toggle_pause)
        h.addWidget(self.pbtn)
        sb = IconButton("stop", 32)
        sb.clicked.connect(self.stop)
        h.addWidget(sb)
        self._on, self._paused, self._drag = True, False, None
        self._blink = QTimer(self)
        self._blink.timeout.connect(self._tick)
        self._blink.start(550)
        self._tick(False)

    def _tick(self, flip=True):
        if flip:
            self._on = not self._on
        col = C["faint"] if self._paused else (C["accent"] if self._on else "#6b2427")
        self.dot.setStyleSheet(f"background:{col}; border-radius:5px;")

    def set_paused(self, v):
        self._paused = v
        self.pbtn.kind = "play" if v else "pause"
        self.pbtn.update()
        self._tick(False)

    def set_time(self, s):
        self.time.setText(f"{s // 60:02d}:{s % 60:02d}" if s < 3600
                          else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


# --------------------------------------------------------------------------- #
#  Main window
# --------------------------------------------------------------------------- #
class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.s = load_settings()
        self.rec = Recorder()
        self.rec.finished.connect(self.on_finished)
        self.bar = RecBar()
        self.bar.toggle_pause.connect(self.toggle_pause)
        self.bar.stop.connect(self.stop_recording)
        self.monitors = get_monitors()
        self.region = None       # physical (x, y, w, h)
        self.region_name = ""
        self.state = "idle"      # idle | countdown | recording | paused | saving
        self.elapsed = 0
        self.picker = None

        self.setWindowTitle(APP)
        self.setWindowIcon(QIcon(logo_pixmap(64)))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(404)
        self._build_ui()
        self.apply_mode(self.s["mode"], first=True)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self._second)

    # ---- ui ------------------------------------------------------------- #
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("shell")
        outer.addWidget(shell)
        root = QVBoxLayout(shell)
        root.setContentsMargins(16, 10, 16, 14)
        root.setSpacing(12)

        # title bar
        tb = QHBoxLayout()
        tb.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(logo_pixmap(40).scaled(20, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        tb.addWidget(icon)
        brand = QLabel(APP)
        brand.setObjectName("brand")
        tb.addWidget(brand)
        tb.addStretch()
        mn, cl = IconButton("min"), IconButton("close", danger=True)
        mn.clicked.connect(self.showMinimized)
        cl.clicked.connect(self.close)
        tb.addWidget(mn)
        tb.addWidget(cl)
        self.titlebar = QWidget()
        self.titlebar.setLayout(tb)
        tb.setContentsMargins(0, 0, 0, 0)
        self.titlebar.mousePressEvent = lambda e: (self.windowHandle().startSystemMove()
                                                   if e.button() == Qt.LeftButton else None)
        root.addWidget(self.titlebar)

        # source
        root.addWidget(section("Source"))
        seg = QFrame()
        seg.setObjectName("seg")
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(3, 3, 3, 3)
        sh.setSpacing(2)
        self.seg_group = QButtonGroup(self)
        self.seg_btns = {}
        for key, label in (("screen", "Screen"), ("window", "Window"), ("region", "Region")):
            b = QPushButton(label)
            b.setObjectName("segbtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, k=key: self.apply_mode(k))
            self.seg_group.addButton(b)
            self.seg_btns[key] = b
            sh.addWidget(b)
        root.addWidget(seg)

        c1, v1 = card()
        self.monitor_combo = Combo()
        for i, m in enumerate(self.monitors):
            self.monitor_combo.addItem(monitor_label(i, m), i)
        self.window_combo = Combo()
        self.window_combo.opening.connect(self.refresh_windows)
        self.region_btn = QPushButton("Select area")
        self.region_btn.setObjectName("ghost")
        self.region_btn.setCursor(Qt.PointingHandCursor)
        self.region_btn.clicked.connect(self.pick_region)
        self.region_label = QLabel("No area selected")
        self.region_label.setObjectName("muted")
        self.target_screen = row("Display", self.monitor_combo)
        self.target_window = row("Window", self.window_combo)
        rw = QWidget()
        rh = QHBoxLayout(rw)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.addWidget(self.region_label, 1)
        rh.addWidget(self.region_btn)
        self.target_region = rw
        self.region_monitor_row = row("Display", self._clone_monitor_combo())
        for w in (self.target_screen, self.target_window, self.region_monitor_row, self.target_region):
            v1.addWidget(w)
        root.addWidget(c1)

        # video
        root.addWidget(section("Video"))
        c2, v2 = card()
        self.fps = Combo()
        for f in (15, 24, 30, 60):
            self.fps.addItem(f"{f} fps", f)
        self.fps.setCurrentIndex(max(0, self.fps.findData(self.s["fps"])))
        self.quality = Combo()
        for q in QUALITY_CRF:
            self.quality.addItem(q)
        self.quality.setCurrentText(self.s["quality"])
        self.countdown = Combo()
        for t, lab in ((0, "Off"), (3, "3 seconds"), (5, "5 seconds")):
            self.countdown.addItem(lab, t)
        self.countdown.setCurrentIndex(max(0, self.countdown.findData(self.s["countdown"])))
        self.cursor_sw = Switch(self.s["cursor"])
        cw = QWidget()
        ch = QHBoxLayout(cw)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.addStretch()
        ch.addWidget(self.cursor_sw)
        v2.addWidget(row("Frame rate", self.fps))
        v2.addWidget(row("Quality", self.quality))
        v2.addWidget(row("Countdown", self.countdown))
        v2.addWidget(row("Show cursor", cw))
        root.addWidget(c2)

        # audio
        root.addWidget(section("Audio"))
        c3, v3 = card()
        self.mic = Combo()
        self.sysaud = Combo()
        self.mic.opening.connect(self.refresh_audio)
        self.sysaud.opening.connect(self._fill_system)
        self._fill_audio(list_audio_devices())
        self._fill_system()
        v3.addWidget(row("Microphone", self.mic))
        v3.addWidget(row("System sound", self.sysaud))
        hint = QLabel("System sound records whatever your speakers are playing.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        v3.addWidget(hint)
        root.addWidget(c3)

        # output
        root.addWidget(section("Save to"))
        oh = QHBoxLayout()
        self.folder_lab = QLabel()
        self.folder_lab.setObjectName("muted")
        oh.addWidget(self.folder_lab, 1)
        ch_btn = QPushButton("Change")
        ch_btn.setObjectName("ghost")
        ch_btn.setCursor(Qt.PointingHandCursor)
        ch_btn.clicked.connect(self.choose_folder)
        ob = IconButton("folder", 32)
        ob.clicked.connect(self.open_folder)
        oh.addWidget(ob)
        oh.addWidget(ch_btn)
        root.addLayout(oh)
        self._set_folder(self.s["folder"])

        # record
        self.rec_btn = QPushButton("Start recording")
        self.rec_btn.setObjectName("rec")
        self.rec_btn.setCursor(Qt.PointingHandCursor)
        self.rec_btn.clicked.connect(self.start_flow)
        root.addWidget(self.rec_btn)
        self.status = QLabel("F9 start / stop   ·   F10 pause")
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        # recent
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(0)
        root.addLayout(self.recent_box)
        self._fill_recent()

        hr = QFrame()
        hr.setObjectName("hair")
        root.addWidget(hr)
        foot = QLabel(f"© 2026 Nyx / BuiltByNyx   ·   v{VERSION}")
        foot.setObjectName("muted")
        foot.setAlignment(Qt.AlignCenter)
        root.addWidget(foot)

    def _clone_monitor_combo(self):
        self.region_monitor = Combo()
        for i, m in enumerate(self.monitors):
            self.region_monitor.addItem(monitor_label(i, m), i)
        self.region_monitor.currentIndexChanged.connect(lambda _: self._reset_region())
        return self.region_monitor

    def _fill_audio(self, devs):
        cur = self.mic.currentData() if self.mic.count() else self.s.get("mic", "")
        self.mic.blockSignals(True)
        self.mic.clear()
        self.mic.addItem("None", "")
        for d in devs:
            self.mic.addItem(d, d)
        self.mic.setCurrentIndex(max(0, self.mic.findData(cur)))
        self.mic.blockSignals(False)

    def _fill_system(self):
        cur = self.sysaud.currentData() if self.sysaud.count() else self.s.get("sysaudio", "auto")
        self.sysaud.blockSignals(True)
        self.sysaud.clear()
        self.sysaud.addItem("Default output (automatic)", "auto")
        self.sysaud.addItem("Off", "off")
        for n in list_speakers():
            self.sysaud.addItem(n if len(n) < 38 else n[:36] + "…", "loop:" + n)
        self.sysaud.setCurrentIndex(max(0, self.sysaud.findData(cur)))
        self.sysaud.blockSignals(False)

    def _sys_value(self):
        d = self.sysaud.currentData() or "auto"
        return None if d == "off" else ("" if d == "auto" else d[5:])

    def refresh_audio(self):
        self._fill_audio(list_audio_devices())

    def refresh_windows(self):
        cur = self.window_combo.currentText()
        self.window_combo.clear()
        for t in list_windows():
            self.window_combo.addItem(t if len(t) < 48 else t[:46] + "…", t)
        i = self.window_combo.findData(cur)
        if i >= 0:
            self.window_combo.setCurrentIndex(i)

    # ---- source handling ------------------------------------------------ #
    def apply_mode(self, mode, first=False):
        self.mode = mode
        self.seg_btns[mode].setChecked(True)
        self.target_screen.setVisible(mode == "screen")
        self.target_window.setVisible(mode == "window")
        self.region_monitor_row.setVisible(mode == "region")
        self.target_region.setVisible(mode == "region")
        if mode == "window":
            self.refresh_windows()
        self.adjustSize()

    def _reset_region(self):
        self.region = None
        self.region_label.setText("No area selected")

    def _screen_for(self, mon):
        for s in QGuiApplication.screens():
            if s.name() == mon["name"]:
                return s
        return QGuiApplication.primaryScreen()

    def pick_region(self):
        mon = self.monitors[self.region_monitor.currentData()]
        scr = self._screen_for(mon)
        self.hide()
        QTimer.singleShot(220, lambda: self._open_picker(scr, mon))

    def _open_picker(self, scr, mon):
        self.picker = RegionPicker(scr)
        self.picker.picked.connect(lambda r: self._region_done(r, scr, mon))
        self.picker.cancelled.connect(self._region_cancel)
        self.picker.show()
        self.picker.activateWindow()
        self.picker.setFocus()

    def _region_done(self, r, scr, mon):
        d = scr.devicePixelRatio()
        x = mon["x"] + int(r[0] * d)
        y = mon["y"] + int(r[1] * d)
        w, h = int(r[2] * d) // 2 * 2, int(r[3] * d) // 2 * 2
        self.region = (x, y, w, h)
        self.region_label.setText(f"{w} × {h} px")
        self.show()

    def _region_cancel(self):
        self.show()

    # ---- folder / recent ------------------------------------------------ #
    def _set_folder(self, p):
        self.s["folder"] = p
        fm = self.folder_lab.fontMetrics()
        self.folder_lab.setText(fm.elidedText(p, Qt.ElideMiddle, 210))
        self.folder_lab.setToolTip(p)

    def choose_folder(self):
        p = QFileDialog.getExistingDirectory(self, "Save recordings to", self.s["folder"])
        if p:
            self._set_folder(p)

    def open_folder(self):
        Path(self.s["folder"]).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.s["folder"]))

    def _fill_recent(self):
        while self.recent_box.count():
            it = self.recent_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        items = [p for p in self.s["recent"] if Path(p).exists()][:3]
        if not items:
            return
        self.recent_box.addWidget(section("Recent"))
        for p in items:
            mb = Path(p).stat().st_size / 1048576
            b = QPushButton(f"{Path(p).name}    {mb:.1f} MB")
            b.setObjectName("recent")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Show in folder")
            b.clicked.connect(lambda _, q=p: self.reveal(q))
            self.recent_box.addWidget(b)

    def reveal(self, p):
        if IS_WIN:
            subprocess.Popen(["explorer", "/select,", str(Path(p))])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).parent)))

    # ---- recording flow ------------------------------------------------- #
    def set_status(self, t, err=False):
        self.status.setText(t)
        self.status.setStyleSheet(f"color:{C['accent_h'] if err else C['muted']};")

    def hotkey_toggle(self):
        if self.state in ("recording", "paused"):
            self.stop_recording()
        elif self.state == "idle":
            self.start_flow()

    def hotkey_pause(self):
        if self.state in ("recording", "paused"):
            self.toggle_pause()

    def _config(self):
        mon = self.monitors[(self.monitor_combo if self.mode == "screen" else self.region_monitor).currentData()
                            if self.mode != "window" else 0]
        cfg = dict(mode=self.mode, fps=self.fps.currentData(), cursor=self.cursor_sw.isChecked(),
                   crf=QUALITY_CRF[self.quality.currentText()],
                   mic=self.mic.currentData() or "", sys=self._sys_value())
        if self.mode == "window":
            t = self.window_combo.currentData()
            if not t:
                return None, "Pick a window first."
            cfg["window"] = t
        elif self.mode == "region":
            if not self.region:
                return None, "Select an area first."
            cfg["rect"] = self.region
        else:
            cfg["rect"] = (mon["x"], mon["y"], mon["w"] // 2 * 2, mon["h"] // 2 * 2)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        cfg["out"] = str(Path(self.s["folder"]) / f"{APP}_{stamp}.mp4")
        return cfg, ""

    def start_flow(self):
        if self.state != "idle":
            return
        cfg, err = self._config()
        if err:
            self.set_status(err, True)
            return
        self.cfg = cfg
        self.persist()
        self.state = "countdown"
        self.left = self.countdown.currentData()
        self.rec_btn.setEnabled(False)
        self._count()

    def _count(self):
        if self.left > 0:
            self.rec_btn.setText(f"Starting in {self.left}")
            self.left -= 1
            QTimer.singleShot(1000, self._count)
        else:
            self._go()

    def _go(self):
        self.hide()
        QTimer.singleShot(380, self._launch)

    def _launch(self):
        try:
            self.rec.start(self.cfg)
        except Exception as e:
            self._fail(f"Could not start FFmpeg: {e}")
            return
        QTimer.singleShot(1500, self._health)
        self.state = "recording"
        self.elapsed = 0
        self.bar.set_time(0)
        self.bar.set_paused(False)
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.bar.adjustSize()
        self.bar.move(scr.center().x() - self.bar.width() // 2, scr.bottom() - 90)
        self.bar.show()
        exclude_from_capture(self.bar)
        self.clock.start(1000)

    def _health(self):
        if self.state == "recording" and not self.rec.alive():
            msg = self.rec.log_tail() or "FFmpeg stopped unexpectedly."
            self.clock.stop()
            self.rec.abort()
            self._fail(msg)

    def _fail(self, msg):
        self.bar.hide()
        self.state = "idle"
        self.rec_btn.setEnabled(True)
        self.rec_btn.setText("Start recording")
        self.show()
        self.set_status(msg, True)

    def _second(self):
        if self.state == "recording":
            self.elapsed += 1
            self.bar.set_time(self.elapsed)

    def toggle_pause(self):
        if self.state == "recording":
            self.rec.pause()
            self.state = "paused"
            self.bar.set_paused(True)
        elif self.state == "paused":
            self.rec.resume()
            self.state = "recording"
            self.bar.set_paused(False)

    def stop_recording(self):
        if self.state not in ("recording", "paused"):
            return
        self.clock.stop()
        self.state = "saving"
        self.bar.hide()
        self.show()
        self.rec_btn.setText("Saving…")
        self.set_status("Finishing the file")
        self.rec.stop()

    def on_finished(self, path, err):
        self.state = "idle"
        self.rec_btn.setEnabled(True)
        self.rec_btn.setText("Start recording")
        if err:
            self.set_status(err, True)
            return
        self.s["recent"] = [path] + [p for p in self.s["recent"] if p != path]
        self.s["recent"] = self.s["recent"][:6]
        save_settings(self.s)
        self._fill_recent()
        self.adjustSize()
        self.set_status(f"Saved  ·  {Path(path).name}" + (f"\n{self.rec.warn}" if self.rec.warn else ""),
                        bool(self.rec.warn))

    # ---- misc ----------------------------------------------------------- #
    def persist(self):
        self.s.update(mode=self.mode, fps=self.fps.currentData(), quality=self.quality.currentText(),
                      cursor=self.cursor_sw.isChecked(), countdown=self.countdown.currentData(),
                      mic=self.mic.currentData() or "", sysaudio=self.sysaud.currentData() or "auto")
        save_settings(self.s)

    def showEvent(self, e):
        super().showEvent(e)
        exclude_from_capture(self)

    def closeEvent(self, e):
        if self.state in ("recording", "paused"):
            self.rec.abort()
        self.persist()
        self.bar.close()
        e.accept()
        QApplication.quit()


def main():
    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BuiltByNyx.NyxRec")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setStyleSheet(build_qss(make_arrow_png()))
    w = Main()
    scr = QGuiApplication.primaryScreen().availableGeometry()
    w.adjustSize()
    w.move(scr.center().x() - w.width() // 2, scr.center().y() - w.height() // 2)
    flt = HotkeyFilter({1: w.hotkey_toggle, 2: w.hotkey_pause})
    app.installNativeEventFilter(flt)
    register_hotkey(1, 0x78)  # F9
    register_hotkey(2, 0x79)  # F10
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
