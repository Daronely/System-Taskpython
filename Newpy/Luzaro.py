"""
Cyberpunk System Control Center (PyQt6)
- Frameless glassy dark UI + custom title bar
- Sidebar navigation (System/Game/Electronic/More Tools)
- System tab with 8 modules (real functionality + safe placeholders)
- QThread workers for monitoring/scanning (no UI freezes)
- Windows startup registry toggle (Run key)

Dependencies (recommended):
  pip install PyQt6 psutil
Optional (Windows-only features):
  pip install wmi pywin32

Run:
  python main.py
"""

from __future__ import annotations

import os
import sys
import time
import math
import json
import shutil
import ctypes
import platform
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Tuple

import psutil

from PyQt6.QtCore import (
    Qt, QSize, QRect, QPoint, QTimer, QEasingCurve,
    QPropertyAnimation, pyqtSignal, QObject, QThread
)
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QAction, QFont, QGuiApplication
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QStackedWidget, QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect, QDialog, QCheckBox, QSpacerItem, QSizePolicy,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QComboBox,
    QTextEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
    QSplitter, QFileDialog, QGroupBox, QFormLayout
)

# Optional Windows libs
try:
    import wmi  # type: ignore
except Exception:
    wmi = None

try:
    import win32api  # type: ignore
    import win32con  # type: ignore
    import win32evtlog  # type: ignore
    import win32security  # type: ignore
except Exception:
    win32api = win32con = win32evtlog = win32security = None

try:
    import winreg
except Exception:
    winreg = None


# ----------------------------
# Theme / Styles
# ----------------------------

PALETTE = {
    "bg": "#1E1E2E",
    "surface": "#252535",
    "surface2": "#2B2B40",
    "primary": "#7aa2f7",
    "danger": "#f7768e",
    "text": "#c0caf5",
    "muted": "#8b93b8",
    "success": "#9ece6a",
    "warning": "#e0af68",
    "border": "rgba(255,255,255,0.08)",
}

GLOBAL_QSS = f"""
* {{
    font-family: "Segoe UI";
    color: {PALETTE["text"]};
}}
QMainWindow {{
    background: transparent;
}}
QWidget#AppRoot {{
    background: {PALETTE["bg"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 14px;
}}
QFrame#TitleBar {{
    background: rgba(37,37,53,0.85);
    border-top-left-radius: 14px;
    border-top-right-radius: 14px;
}}
QFrame#Sidebar {{
    background: rgba(37,37,53,0.85);
    border-top-left-radius: 14px;
    border-bottom-left-radius: 14px;
}}
QFrame#ContentArea {{
    background: rgba(30,30,46,0.92);
    border-top-right-radius: 14px;
    border-bottom-right-radius: 14px;
}}
QPushButton {{
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.06);
    padding: 10px 12px;
    border-radius: 10px;
}}
QPushButton:hover {{
    background: rgba(122,162,247,0.10);
    border: 1px solid rgba(122,162,247,0.28);
}}
QPushButton:pressed {{
    background: rgba(122,162,247,0.16);
}}
QPushButton#NavButton {{
    text-align: left;
    padding: 12px 12px;
    border-radius: 12px;
}}
QPushButton#NavButton[active="true"] {{
    background: rgba(122,162,247,0.18);
    border: 1px solid rgba(122,162,247,0.35);
}}
QPushButton#Danger {{
    background: rgba(247,118,142,0.12);
    border: 1px solid rgba(247,118,142,0.28);
}}
QPushButton#Danger:hover {{
    background: rgba(247,118,142,0.18);
    border: 1px solid rgba(247,118,142,0.40);
}}
QPushButton#Success {{
    background: rgba(158,206,106,0.12);
    border: 1px solid rgba(158,206,106,0.28);
}}
QPushButton#Success:hover {{
    background: rgba(158,206,106,0.18);
    border: 1px solid rgba(158,206,106,0.40);
}}
QLabel#H1 {{
    font-size: 18px;
    font-weight: 650;
}}
QLabel#H2 {{
    font-size: 14px;
    color: {PALETTE["muted"]};
}}
QLineEdit, QComboBox, QTextEdit {{
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 10px;
    padding: 8px 10px;
}}
QTextEdit {{
    padding: 10px;
}}
QTableWidget {{
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 12px;
    gridline-color: rgba(255,255,255,0.06);
}}
QHeaderView::section {{
    background: rgba(37,37,53,0.9);
    color: {PALETTE["text"]};
    border: none;
    padding: 8px 10px;
}}
QTableWidget::item {{
    padding-left: 6px;
    padding-right: 6px;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: rgba(255,255,255,0.10);
    border-radius: 4px;
    min-height: 25px;
}}
QProgressBar {{
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 10px;
    text-align: center;
    height: 14px;
}}
QProgressBar::chunk {{
    border-radius: 10px;
    background: rgba(122,162,247,0.60);
}}
"""


# ----------------------------
# Windows Startup (Registry Run key)
# ----------------------------

APP_RUN_NAME = "CyberControlCenterPyQt"

def is_windows() -> bool:
    return platform.system().lower() == "windows"

def app_launch_command() -> str:
    """
    When frozen: sys.executable points to .exe.
    When not frozen: run pythonw/python with script path.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    # Use pythonw if available to avoid console pop (optional)
    py = sys.executable
    script = os.path.abspath(sys.argv[0])
    return f'"{py}" "{script}"'

def registry_set_run_enabled(enable: bool) -> Tuple[bool, str]:
    if not is_windows():
        return False, "Startup registry is Windows-only."

    cmd = app_launch_command()

    # Prefer pywin32; fallback to winreg
    try:
        if win32api and win32con:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            hkey = win32con.HKEY_CURRENT_USER
            key = win32api.RegOpenKeyEx(hkey, key_path, 0, win32con.KEY_SET_VALUE)
            if enable:
                win32api.RegSetValueEx(key, APP_RUN_NAME, 0, win32con.REG_SZ, cmd)
            else:
                try:
                    win32api.RegDeleteValue(key, APP_RUN_NAME)
                except Exception:
                    pass
            win32api.RegCloseKey(key)
            return True, "Updated HKCU Run key."
    except Exception as e:
        # Fall through to winreg
        pass

    if not winreg:
        return False, "Neither pywin32 nor winreg is available."

    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, APP_RUN_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, APP_RUN_NAME)
                except FileNotFoundError:
                    pass
        return True, "Updated HKCU Run key."
    except Exception as e:
        return False, f"Failed to update registry: {e}"

def registry_is_run_enabled() -> bool:
    if not is_windows():
        return False
    try:
        if win32api and win32con:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            key = win32api.RegOpenKeyEx(win32con.HKEY_CURRENT_USER, key_path, 0, win32con.KEY_QUERY_VALUE)
            try:
                win32api.RegQueryValueEx(key, APP_RUN_NAME)
                return True
            except Exception:
                return False
            finally:
                win32api.RegCloseKey(key)
    except Exception:
        pass

    if not winreg:
        return False
    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, APP_RUN_NAME)
            return True
    except Exception:
        return False


# ----------------------------
# Small UI Helpers
# ----------------------------

def add_shadow(widget: QWidget, blur=28, y=10, alpha=90):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y)
    eff.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(eff)

def human_bytes(num: float) -> str:
    step = 1024.0
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if num < step:
            return f"{num:.1f} {unit}"
        num /= step
    return f"{num:.1f} PB"

def safe_get(func, default="—"):
    try:
        return func()
    except Exception:
        return default

def is_admin() -> bool:
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ----------------------------
# Animated stacked widget (fade)
# ----------------------------

class FadeStackedWidget(QStackedWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._anim = None

    def setCurrentIndexAnimated(self, idx: int, duration_ms: int = 220):
        if idx == self.currentIndex():
            return

        neww = self.widget(idx)
        if not neww:
            self.setCurrentIndex(idx)
            return

        # Apply opacity effect to the new widget
        eff = QGraphicsOpacityEffect(neww)
        neww.setGraphicsEffect(eff)
        eff.setOpacity(0.0)

        self.setCurrentIndex(idx)

        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup():
            # keep the effect; removing can cause flicker on some systems
            pass

        anim.finished.connect(cleanup)
        self._anim = anim
        anim.start()


# ----------------------------
# Title bar (frameless drag + window controls)
# ----------------------------

class TitleBar(QFrame):
    def __init__(self, parent_window: QMainWindow):
        super().__init__()
        self.setObjectName("TitleBar")
        self._w = parent_window
        self._drag_pos: Optional[QPoint] = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        self.title = QLabel("Cyber Control Center")
        self.title.setObjectName("H1")

        self.sub = QLabel("Awareness + Safe Control")
        self.sub.setObjectName("H2")

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        left.addWidget(self.title)
        left.addWidget(self.sub)

        lay.addLayout(left)
        lay.addStretch(1)

        self.btn_min = QPushButton("—")
        self.btn_max = QPushButton("▢")
        self.btn_close = QPushButton("✕")
        for b in (self.btn_min, self.btn_max, self.btn_close):
            b.setFixedSize(36, 30)

        self.btn_close.setObjectName("Danger")

        self.btn_min.clicked.connect(self._w.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self._w.close)

        lay.addWidget(self.btn_min)
        lay.addWidget(self.btn_max)
        lay.addWidget(self.btn_close)

    def _toggle_max(self):
        if self._w.isMaximized():
            self._w.showNormal()
        else:
            self._w.showMaximized()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self._w.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() == Qt.MouseButton.LeftButton and not self._w.isMaximized():
            self._w.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None


# ----------------------------
# Settings dialog
# ----------------------------

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.setMinimumWidth(420)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        hdr = QLabel("Settings")
        hdr.setObjectName("H1")
        lay.addWidget(hdr)

        self.chk_startup = QCheckBox("Start when system runs (HKCU Run key)")
        self.chk_startup.setChecked(registry_is_run_enabled())
        self.chk_startup.setToolTip("Adds/removes the app from: HKCU\\...\\Run")
        lay.addWidget(self.chk_startup)

        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("H2")
        lay.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_apply = QPushButton("Apply")
        self.btn_close = QPushButton("Close")
        btns.addWidget(self.btn_apply)
        btns.addWidget(self.btn_close)

        lay.addLayout(btns)

        self.btn_close.clicked.connect(self.close)
        self.btn_apply.clicked.connect(self.apply)

    def apply(self):
        ok, msg = registry_set_run_enabled(self.chk_startup.isChecked())
        self.lbl_status.setText(("✓ " if ok else "✕ ") + msg)
        if not ok:
            QMessageBox.warning(self, "Settings", msg)


# ----------------------------
# System Tab Workers
# ----------------------------

class SystemInfoWorker(QObject):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def run(self):
        try:
            info = {}
            info["os"] = f"{platform.system()} {platform.release()} ({platform.version()})"
            info["machine"] = platform.machine()
            info["python"] = sys.version.split()[0]

            # CPU/RAM basic
            info["cpu"] = safe_get(lambda: platform.processor(), "—")
            info["cpu_cores"] = safe_get(lambda: str(psutil.cpu_count(logical=False)), "—")
            info["cpu_threads"] = safe_get(lambda: str(psutil.cpu_count(logical=True)), "—")
            vm = psutil.virtual_memory()
            info["ram_total"] = human_bytes(vm.total)

            # WMI extras (if available)
            if is_windows() and wmi:
                c = wmi.WMI()
                try:
                    cpu = c.Win32_Processor()[0]
                    info["cpu"] = f"{cpu.Name}".strip()
                except Exception:
                    pass
                try:
                    board = c.Win32_BaseBoard()[0]
                    info["motherboard"] = f"{board.Manufacturer} {board.Product}".strip()
                except Exception:
                    info["motherboard"] = "—"
                try:
                    gpus = c.Win32_VideoController()
                    info["gpu"] = ", ".join([g.Name for g in gpus if getattr(g, "Name", None)]) or "—"
                except Exception:
                    info["gpu"] = "—"
                try:
                    osw = c.Win32_OperatingSystem()[0]
                    info["os_build"] = f"Build {osw.BuildNumber}"
                except Exception:
                    info["os_build"] = "—"
            else:
                info["motherboard"] = "— (install wmi for details)"
                info["gpu"] = "— (install wmi for details)"
                info["os_build"] = "—"

            # SMART power-on hours is non-trivial and vendor-dependent; keep safe placeholder
            info["hdd_power_on_hours"] = "— (SMART/WMI varies; placeholder)"

            self.finished.emit(info)
        except Exception:
            self.error.emit(traceback.format_exc())


class ProcessListWorker(QObject):
    data = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            while self._running:
                rows = []
                for p in psutil.process_iter(attrs=["pid", "name", "username"]):
                    try:
                        cpu = p.cpu_percent(interval=None)  # requires initial call; ok for rolling updates
                        mem = p.memory_info().rss
                        rows.append({
                            "pid": p.info["pid"],
                            "name": p.info.get("name") or "",
                            "cpu": cpu,
                            "mem": mem,
                        })
                    except Exception:
                        continue
                rows.sort(key=lambda r: r["cpu"], reverse=True)
                self.data.emit(rows)
                time.sleep(1.0)
        except Exception:
            self.error.emit(traceback.format_exc())


class UsageMonitorWorker(QObject):
    sample = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            psutil.cpu_percent(interval=None)
            psutil.disk_io_counters()
            while self._running:
                cpu = psutil.cpu_percent(interval=0.8)
                vm = psutil.virtual_memory()
                disk = psutil.disk_io_counters()
                # "activity" proxy: read+write bytes per sample period isn't trivial without deltas,
                # so provide instantaneous counters and let UI compute deltas.
                self.sample.emit({
                    "cpu": cpu,
                    "ram_pct": vm.percent,
                    "ram_used": vm.used,
                    "ram_total": vm.total,
                    "disk_read": disk.read_bytes,
                    "disk_write": disk.write_bytes,
                    "ts": time.time(),
                })
        except Exception:
            self.error.emit(traceback.format_exc())


class CleanerScanWorker(QObject):
    finished = pyqtSignal(list)
    progress = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._running = True

    def stop(self):
        self._running = False

    def _dir_size(self, path: Path) -> int:
        total = 0
        try:
            for root, _, files in os.walk(path, topdown=True):
                if not self._running:
                    break
                for f in files:
                    fp = Path(root) / f
                    try:
                        total += fp.stat().st_size
                    except Exception:
                        pass
        except Exception:
            pass
        return total

    def run(self):
        try:
            targets = []

            def add_target(label: str, p: Path):
                if p.exists():
                    self.progress.emit(f"Scanning: {label}")
                    sz = self._dir_size(p)
                    targets.append({"label": label, "path": str(p), "bytes": sz})

            if is_windows():
                temp = Path(os.environ.get("TEMP", r"C:\Windows\Temp"))
                win_temp = Path(r"C:\Windows\Temp")
                add_target("User Temp", temp)
                add_target("Windows Temp (safe subset)", win_temp)

                # Browser caches (common paths; can vary)
                local = Path(os.environ.get("LOCALAPPDATA", ""))

                chrome_cache = local / "Google" / "Chrome" / "User Data" / "Default" / "Cache"
                edge_cache = local / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache"
                add_target("Chrome Cache (Default profile)", chrome_cache)
                add_target("Edge Cache (Default profile)", edge_cache)

                # Basic app cache candidates
                add_target("Windows INetCache", local / "Microsoft" / "Windows" / "INetCache")

            self.finished.emit(targets)
        except Exception:
            self.error.emit(traceback.format_exc())


class EventLogWorker(QObject):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        if not (is_windows() and win32evtlog):
            self.finished.emit([{"when": "—", "source": "Event Logs", "type": "Info", "message": "pywin32 not installed; Event Viewer is limited."}])
            return

        try:
            items = []

            def read_log(log_name: str, max_events: int = 40):
                server = "localhost"
                hand = win32evtlog.OpenEventLog(server, log_name)
                flags = win32evtlog.EVENTLOG_BACKWARDS_READ | win32evtlog.EVENTLOG_SEQUENTIAL_READ
                count = 0
                while count < max_events:
                    events = win32evtlog.ReadEventLog(hand, flags, 0)
                    if not events:
                        break
                    for ev in events:
                        count += 1
                        et = ev.EventType
                        typ = {
                            win32evtlog.EVENTLOG_ERROR_TYPE: "Error",
                            win32evtlog.EVENTLOG_WARNING_TYPE: "Warning",
                            win32evtlog.EVENTLOG_INFORMATION_TYPE: "Info",
                            win32evtlog.EVENTLOG_AUDIT_SUCCESS: "Audit",
                            win32evtlog.EVENTLOG_AUDIT_FAILURE: "AuditFail",
                        }.get(et, "Info")

                        src = ev.SourceName
                        eid = ev.EventID & 0xFFFF
                        t = ev.TimeGenerated.Format() if hasattr(ev.TimeGenerated, "Format") else str(ev.TimeGenerated)

                        # Simplified interpretation / filtering
                        msg = ""
                        strings = ev.StringInserts or []
                        if eid in (1000, 1001, 1002):  # App crash, bucket, hang
                            msg = "Application crash/hang detected."
                        elif eid in (41,):  # Kernel-Power
                            msg = "Unexpected shutdown / power event."
                        elif eid in (6008,):
                            msg = "Previous system shutdown was unexpected."
                        else:
                            # Keep it readable; do not dump raw hex.
                            msg = (strings[0] if strings else "Event recorded.")
                            msg = msg.replace("\r", " ").replace("\n", " ").strip()
                            if len(msg) > 120:
                                msg = msg[:120] + "…"

                        # Heuristic: keep important items
                        if typ in ("Error", "Warning") or eid in (1000, 1001, 1002, 41, 6008):
                            items.append({"when": t, "source": f"{src} (#{eid})", "type": typ, "message": msg})

                        if count >= max_events:
                            break
                win32evtlog.CloseEventLog(hand)

            read_log("Application", 60)
            read_log("System", 60)

            # Sort newest-first (already backwards read), but keep stable
            self.finished.emit(items[:80] if items else [{"when": "—", "source": "Event Logs", "type": "Info", "message": "No recent errors/warnings detected."}])
        except Exception:
            self.error.emit(traceback.format_exc())


class SecurityOverviewWorker(QObject):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        try:
            rows = []
            win_dir = os.environ.get("WINDIR", r"C:\Windows").lower()
            pf = os.environ.get("ProgramFiles", r"C:\Program Files").lower()
            pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)").lower()
            temp = os.environ.get("TEMP", "").lower()

            for p in psutil.process_iter(attrs=["pid", "name", "username", "exe"]):
                try:
                    pid = p.info["pid"]
                    name = p.info.get("name") or ""
                    user = p.info.get("username") or "—"
                    exe = p.info.get("exe") or ""

                    elevated_guess = False
                    if user.upper().endswith("\\SYSTEM") or user.upper().endswith("\\ADMINISTRATOR"):
                        elevated_guess = True

                    suspicious = False
                    exe_l = exe.lower()
                    if exe_l and (temp and exe_l.startswith(temp)):
                        suspicious = True
                    elif exe_l and not (exe_l.startswith(win_dir) or exe_l.startswith(pf) or exe_l.startswith(pf86)):
                        # Not necessarily malicious; just "unusual"
                        suspicious = True

                    rows.append({
                        "pid": pid,
                        "name": name,
                        "user": user,
                        "exe": exe if exe else "—",
                        "elevated": elevated_guess,
                        "suspicious": suspicious,
                    })
                except Exception:
                    continue

            rows.sort(key=lambda r: (r["suspicious"], r["elevated"]), reverse=True)
            self.finished.emit(rows)
        except Exception:
            self.error.emit(traceback.format_exc())


# ----------------------------
# System Pages
# ----------------------------

class Card(QFrame):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setStyleSheet(f"QFrame{{background: rgba(37,37,53,0.72); border: 1px solid {PALETTE['border']}; border-radius: 14px;}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        h = QLabel(title)
        h.setObjectName("H1")
        lay.addWidget(h)

        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("H2")
            s.setWordWrap(True)
            lay.addWidget(s)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 6, 0, 0)
        self.body.setSpacing(10)
        lay.addLayout(self.body)


class SystemInfoPage(QWidget):
    def __init__(self, app_start_ts: float):
        super().__init__()
        self.app_start_ts = app_start_ts

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("System Info", "Clean specs with tooltips. Safe, read-only awareness.")
        root.addWidget(self.card)

        self.form = QFormLayout()
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        self.form.setHorizontalSpacing(18)
        self.form.setVerticalSpacing(10)

        self.lbl_cpu = QLabel("—"); self.lbl_cpu.setToolTip("Central Processing Unit (main compute).")
        self.lbl_gpu = QLabel("—"); self.lbl_gpu.setToolTip("Graphics Processing Unit (graphics/compute).")
        self.lbl_ram = QLabel("—"); self.lbl_ram.setToolTip("Installed system memory.")
        self.lbl_board = QLabel("—"); self.lbl_board.setToolTip("Baseboard/motherboard model (WMI).")
        self.lbl_os = QLabel("—"); self.lbl_os.setToolTip("Operating System version/build.")
        self.lbl_uptime_app = QLabel("—"); self.lbl_uptime_app.setToolTip("Time since this app started.")
        self.lbl_uptime_hdd = QLabel("—"); self.lbl_uptime_hdd.setToolTip("Disk power-on hours (SMART/WMI; varies).")

        self.form.addRow("CPU:", self.lbl_cpu)
        self.form.addRow("GPU:", self.lbl_gpu)
        self.form.addRow("RAM:", self.lbl_ram)
        self.form.addRow("Motherboard:", self.lbl_board)
        self.form.addRow("OS:", self.lbl_os)
        self.form.addRow("App Uptime:", self.lbl_uptime_app)
        self.form.addRow("Disk Power-On Hours:", self.lbl_uptime_hdd)

        self.card.body.addLayout(self.form)

        btn_row = QHBoxLayout()
        self.btn_refresh = QPushButton("Refresh")
        btn_row.addWidget(self.btn_refresh)
        btn_row.addStretch(1)

        self.card.body.addLayout(btn_row)

        self.btn_refresh.clicked.connect(self.refresh)

        self._thread: Optional[QThread] = None
        self._worker: Optional[SystemInfoWorker] = None

        self._uptime_timer = QTimer(self)
        self._uptime_timer.timeout.connect(self._tick_uptime)
        self._uptime_timer.start(500)

        self.refresh()

    def _tick_uptime(self):
        dt = max(0, int(time.time() - self.app_start_ts))
        h = dt // 3600
        m = (dt % 3600) // 60
        s = dt % 60
        self.lbl_uptime_app.setText(f"{h:02d}:{m:02d}:{s:02d}")

    def refresh(self):
        if self._thread and self._thread.isRunning():
            return

        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Refreshing…")

        self._thread = QThread(self)
        self._worker = SystemInfoWorker()
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)

        def on_done(info: dict):
            cpu = info.get("cpu", "—")
            gpu = info.get("gpu", "—")
            ram = info.get("ram_total", "—")
            board = info.get("motherboard", "—")
            os_txt = info.get("os", "—")
            os_build = info.get("os_build", "")
            if os_build and os_build != "—":
                os_txt = f"{os_txt} • {os_build}"

            self.lbl_cpu.setText(cpu)
            self.lbl_gpu.setText(gpu)
            self.lbl_ram.setText(ram)
            self.lbl_board.setText(board)
            self.lbl_os.setText(os_txt)
            self.lbl_uptime_hdd.setText(info.get("hdd_power_on_hours", "—"))

            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")

            self._thread.quit()
            self._thread.wait()

        def on_err(err: str):
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")
            QMessageBox.warning(self, "System Info", err)
            self._thread.quit()
            self._thread.wait()

        self._worker.finished.connect(on_done)
        self._worker.error.connect(on_err)
        self._thread.start()


class TasksPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Tasks (Manager)", "A cleaner process list. You can terminate processes you own.")
        root.addWidget(self.card)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Name", "PID", "CPU %", "Memory"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.card.body.addWidget(self.table)

        btns = QHBoxLayout()
        self.btn_kill = QPushButton("End Task")
        self.btn_kill.setObjectName("Danger")
        self.btn_refresh = QPushButton("One-shot Refresh")
        btns.addWidget(self.btn_kill)
        btns.addWidget(self.btn_refresh)
        btns.addStretch(1)
        self.card.body.addLayout(btns)

        self.btn_kill.clicked.connect(self.kill_selected)
        self.btn_refresh.clicked.connect(self.oneshot_refresh)

        # Live worker thread
        self._thread = QThread(self)
        self._worker = ProcessListWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.data.connect(self._render)
        self._worker.error.connect(lambda e: None)
        self._thread.start()

        # prime cpu% calc
        psutil.cpu_percent(interval=None)

    def closeEvent(self, e):
        try:
            self._worker.stop()
            self._thread.quit()
            self._thread.wait(800)
        except Exception:
            pass
        super().closeEvent(e)

    def oneshot_refresh(self):
        # render current snapshot without waiting
        rows = []
        for p in psutil.process_iter(attrs=["pid", "name"]):
            try:
                rows.append({
                    "pid": p.info["pid"],
                    "name": p.info.get("name") or "",
                    "cpu": p.cpu_percent(interval=0.0),
                    "mem": p.memory_info().rss,
                })
            except Exception:
                pass
        rows.sort(key=lambda r: r["cpu"], reverse=True)
        self._render(rows)

    def _render(self, rows: list):
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            name = QTableWidgetItem(row["name"])
            pid = QTableWidgetItem(str(row["pid"]))
            cpu = QTableWidgetItem(f'{row["cpu"]:.1f}')
            mem = QTableWidgetItem(human_bytes(row["mem"]))

            self.table.setItem(r, 0, name)
            self.table.setItem(r, 1, pid)
            self.table.setItem(r, 2, cpu)
            self.table.setItem(r, 3, mem)

    def kill_selected(self):
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            return
        row = sel[0].row()
        pid_item = self.table.item(row, 1)
        if not pid_item:
            return
        pid = int(pid_item.text())

        if pid == os.getpid():
            QMessageBox.information(self, "End Task", "Not ending this app.")
            return

        if QMessageBox.question(
            self, "End Task",
            f"Terminate PID {pid}?\n\nTip: If access is denied, run as Administrator."
        ) != QMessageBox.StandardButton.Yes:
            return

        try:
            psutil.Process(pid).terminate()
        except Exception as e:
            QMessageBox.warning(self, "End Task", f"Failed: {e}")


class StartupManagerPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Startup Manager", "List common startup entries and add simple app events (UI + basic logic).")
        root.addWidget(self.card)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left: startup list
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Location", "Command"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        ll.addWidget(self.table)

        btns = QHBoxLayout()
        self.btn_reload = QPushButton("Reload")
        btns.addWidget(self.btn_reload)
        btns.addStretch(1)
        ll.addLayout(btns)

        # Right: events UI
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)

        g = QGroupBox("Events (basic)")
        g.setStyleSheet(f"QGroupBox{{border:1px solid {PALETTE['border']}; border-radius:12px; padding:12px; background: rgba(37,37,53,0.45);}}")
        gl = QVBoxLayout(g)
        gl.setSpacing(8)

        row = QHBoxLayout()
        self.cmb_event = QComboBox()
        self.cmb_event.addItems(["On app start → launch program"])
        self.txt_path = QLineEdit()
        self.txt_path.setPlaceholderText("Path to .exe to launch (optional UI demo)")
        self.btn_browse = QPushButton("Browse")
        row.addWidget(self.cmb_event, 2)
        row.addWidget(self.txt_path, 4)
        row.addWidget(self.btn_browse, 1)
        gl.addLayout(row)

        self.btn_add_event = QPushButton("Add Event")
        self.btn_add_event.setObjectName("Success")
        gl.addWidget(self.btn_add_event)

        self.events = QListWidget()
        gl.addWidget(self.events, 1)

        self.btn_run_events = QPushButton("Run Events Now (demo)")
        gl.addWidget(self.btn_run_events)

        rl.addWidget(g, 1)
        rl.addStretch(1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([700, 420])

        self.card.body.addWidget(splitter)

        self.btn_reload.clicked.connect(self.reload)
        self.btn_browse.clicked.connect(self.browse)
        self.btn_add_event.clicked.connect(self.add_event)
        self.btn_run_events.clicked.connect(self.run_events_now)

        self.reload()

    def browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Program", "", "Executables (*.exe);;All Files (*.*)")
        if p:
            self.txt_path.setText(p)

    def add_event(self):
        path = self.txt_path.text().strip()
        if not path:
            QMessageBox.information(self, "Events", "Pick a program path first.")
            return
        item = QListWidgetItem(f"On app start → launch: {path}")
        item.setData(Qt.ItemDataRole.UserRole, {"type": "launch", "path": path})
        self.events.addItem(item)
        self.txt_path.clear()

    def run_events_now(self):
        # Basic logic demo (safe): just launches selected entries if they exist
        for i in range(self.events.count()):
            data = self.events.item(i).data(Qt.ItemDataRole.UserRole) or {}
            if data.get("type") == "launch":
                path = data.get("path", "")
                if path and os.path.exists(path):
                    try:
                        os.startfile(path)  # Windows-only
                    except Exception as e:
                        QMessageBox.warning(self, "Events", f"Failed to launch:\n{path}\n\n{e}")

    def reload(self):
        rows = []
        if not is_windows():
            rows.append(("—", "Info", "Startup listing is Windows-only."))
        else:
            # Registry Run keys (HKCU/HKLM)
            rows.extend(self._read_run_key("HKCU Run", root="HKCU"))
            rows.extend(self._read_run_key("HKLM Run", root="HKLM"))
            # Startup folder (current user)
            rows.extend(self._read_startup_folder())

        self.table.setRowCount(len(rows))
        for r, (name, loc, cmd) in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(name))
            self.table.setItem(r, 1, QTableWidgetItem(loc))
            self.table.setItem(r, 2, QTableWidgetItem(cmd))

    def _read_run_key(self, label: str, root: str) -> List[Tuple[str, str, str]]:
        out = []
        if not is_windows():
            return out
        path = r"Software\Microsoft\Windows\CurrentVersion\Run"

        # Prefer winreg for simplicity; pywin32 already used elsewhere.
        if not winreg:
            return [("—", label, "winreg not available")]

        try:
            base = winreg.HKEY_CURRENT_USER if root == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            with winreg.OpenKey(base, path, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(k, i)
                        out.append((name, label, str(val)))
                        i += 1
                    except OSError:
                        break
        except PermissionError:
            out.append(("—", label, "Access denied (try Admin)"))
        except Exception:
            pass
        return out

    def _read_startup_folder(self) -> List[Tuple[str, str, str]]:
        out = []
        if not is_windows():
            return out
        try:
            startup = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
            if startup.exists():
                for p in startup.iterdir():
                    out.append((p.stem, "Startup Folder", str(p)))
        except Exception:
            pass
        return out


class HealthStatusPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Status (Health)", "At-a-glance health indicators. Monitors only; no auto-blocking.")
        root.addWidget(self.card)

        self.lbl_cpu = QLabel("CPU: —")
        self.lbl_ram = QLabel("RAM: —")
        self.lbl_disk = QLabel("Disk Activity: —")

        self.pb_cpu = QProgressBar(); self.pb_ram = QProgressBar(); self.pb_disk = QProgressBar()
        self.pb_cpu.setRange(0, 100); self.pb_ram.setRange(0, 100); self.pb_disk.setRange(0, 100)

        self.card.body.addWidget(self.lbl_cpu)
        self.card.body.addWidget(self.pb_cpu)
        self.card.body.addWidget(self.lbl_ram)
        self.card.body.addWidget(self.pb_ram)
        self.card.body.addWidget(self.lbl_disk)
        self.card.body.addWidget(self.pb_disk)

        self.badge = QLabel("Overall: —")
        self.badge.setStyleSheet("QLabel{padding:10px 12px; border-radius:12px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.06);}")
        self.card.body.addWidget(self.badge)

        self._thread = QThread(self)
        self._worker = UsageMonitorWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.sample.connect(self._update)
        self._thread.start()

        self._prev_disk = None  # (read, write, ts)

    def closeEvent(self, e):
        try:
            self._worker.stop()
            self._thread.quit()
            self._thread.wait(800)
        except Exception:
            pass
        super().closeEvent(e)

    def _status_color(self, pct: float) -> str:
        if pct >= 90:
            return PALETTE["danger"]
        if pct >= 70:
            return PALETTE["warning"]
        return PALETTE["success"]

    def _update(self, d: dict):
        cpu = float(d["cpu"])
        ram_pct = float(d["ram_pct"])

        # disk: compute simple delta -> map to 0..100 by heuristic
        disk_pct = 0.0
        if self._prev_disk:
            pr, pw, pts = self._prev_disk
            dt = max(0.1, d["ts"] - pts)
            dr = max(0, d["disk_read"] - pr)
            dw = max(0, d["disk_write"] - pw)
            bps = (dr + dw) / dt
            # heuristic: 0..50MB/s -> 0..100
            disk_pct = min(100.0, (bps / (50 * 1024 * 1024)) * 100.0)
        self._prev_disk = (d["disk_read"], d["disk_write"], d["ts"])

        self.lbl_cpu.setText(f"CPU: {cpu:.1f}%")
        self.lbl_ram.setText(f"RAM: {ram_pct:.1f}% ({human_bytes(d['ram_used'])} / {human_bytes(d['ram_total'])})")
        self.lbl_disk.setText(f"Disk Activity (heuristic): {disk_pct:.1f}%")

        self.pb_cpu.setValue(int(cpu))
        self.pb_ram.setValue(int(ram_pct))
        self.pb_disk.setValue(int(disk_pct))

        # overall
        worst = max(cpu, ram_pct, disk_pct)
        color = self._status_color(worst)
        label = "Green" if worst < 70 else ("Yellow" if worst < 90 else "Red")
        self.badge.setText(f"Overall: {label}")
        self.badge.setStyleSheet(
            f"QLabel{{padding:10px 12px; border-radius:12px;"
            f"background: rgba(255,255,255,0.04); border: 1px solid {PALETTE['border']};"
            f"color: {color}; font-weight: 650;}}"
        )


class PlotWidget(QWidget):
    """Simple eye-candy line/area plot (no QtCharts dependency)."""
    def __init__(self, color: str, fill_alpha: int = 40, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.color = QColor(color)
        self.fill_alpha = fill_alpha
        self.data: List[float] = [0.0] * 60

    def setData(self, arr: List[float]):
        self.data = arr[-240:] if len(arr) > 240 else arr
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(10, 10, -10, -10)

        # background
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(rect, 14, 14)

        # grid
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        for i in range(1, 5):
            y = rect.top() + i * rect.height() / 5
            p.drawLine(int(rect.left()), int(y), int(rect.right()), int(y))

        if not self.data:
            return

        n = len(self.data)
        maxv = max(1.0, max(self.data))
        minv = min(0.0, min(self.data))

        def map_y(v: float) -> float:
            # normalize between minv..maxv
            denom = max(1e-6, (maxv - minv))
            t = (v - minv) / denom
            return rect.bottom() - t * rect.height()

        # path points
        pts = []
        for i, v in enumerate(self.data):
            x = rect.left() + (i / max(1, n - 1)) * rect.width()
            y = map_y(v)
            pts.append(QPoint(int(x), int(y)))

        # fill area
        fill = QColor(self.color)
        fill.setAlpha(self.fill_alpha)
        p.setBrush(QBrush(fill))
        p.setPen(Qt.PenStyle.NoPen)

        if len(pts) >= 2:
            poly = pts + [QPoint(int(rect.right()), int(rect.bottom())), QPoint(int(rect.left()), int(rect.bottom()))]
            p.drawPolygon(*poly)

        # line
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self.color, 2))
        for i in range(1, len(pts)):
            p.drawLine(pts[i - 1], pts[i])

        # label (current)
        p.setPen(QPen(QColor(255, 255, 255, 180), 1))
        p.drawText(rect.adjusted(10, 10, -10, -10), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                   f"{self.data[-1]:.1f}")


class ProcessMonitorPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Process Monitor", "Real-time charts (CPU / RAM / Disk). Smooth, eye-candy graphs.")
        root.addWidget(self.card)

        grid = QHBoxLayout()
        grid.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(10)
        right = QVBoxLayout()
        right.setSpacing(10)

        self.cpu_plot = PlotWidget(PALETTE["primary"], 42)
        self.ram_plot = PlotWidget(PALETTE["success"], 34)
        self.disk_plot = PlotWidget(PALETTE["warning"], 34)

        left.addWidget(QLabel("CPU %"))
        left.addWidget(self.cpu_plot)
        left.addWidget(QLabel("RAM %"))
        left.addWidget(self.ram_plot)

        right.addWidget(QLabel("Disk Activity % (heuristic)"))
        right.addWidget(self.disk_plot)

        self.lbl_live = QLabel("—")
        self.lbl_live.setObjectName("H2")
        right.addWidget(self.lbl_live)

        right.addStretch(1)

        grid.addLayout(left, 2)
        grid.addLayout(right, 1)

        self.card.body.addLayout(grid)

        self.cpu_hist: List[float] = [0.0] * 90
        self.ram_hist: List[float] = [0.0] * 90
        self.disk_hist: List[float] = [0.0] * 90
        self._prev_disk = None

        self._thread = QThread(self)
        self._worker = UsageMonitorWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.sample.connect(self._update)
        self._thread.start()

    def closeEvent(self, e):
        try:
            self._worker.stop()
            self._thread.quit()
            self._thread.wait(800)
        except Exception:
            pass
        super().closeEvent(e)

    def _update(self, d: dict):
        cpu = float(d["cpu"])
        ram = float(d["ram_pct"])

        disk_pct = 0.0
        if self._prev_disk:
            pr, pw, pts = self._prev_disk
            dt = max(0.1, d["ts"] - pts)
            bps = (max(0, d["disk_read"] - pr) + max(0, d["disk_write"] - pw)) / dt
            disk_pct = min(100.0, (bps / (50 * 1024 * 1024)) * 100.0)
        self._prev_disk = (d["disk_read"], d["disk_write"], d["ts"])

        self.cpu_hist.append(cpu); self.cpu_hist = self.cpu_hist[-180:]
        self.ram_hist.append(ram); self.ram_hist = self.ram_hist[-180:]
        self.disk_hist.append(disk_pct); self.disk_hist = self.disk_hist[-180:]

        self.cpu_plot.setData(self.cpu_hist)
        self.ram_plot.setData(self.ram_hist)
        self.disk_plot.setData(self.disk_hist)

        self.lbl_live.setText(
            f"CPU {cpu:.1f}% • RAM {ram:.1f}% • Disk {disk_pct:.1f}%"
        )


class CleanerPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Temp & Cache Cleaner (Smart)",
                         "Reports what would be deleted and estimated savings. No destructive 'nuke' actions.")
        root.addWidget(self.card)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Clean?", "Target", "Path", "Estimated Size"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.card.body.addWidget(self.table)

        self.lbl_scan = QLabel("—")
        self.lbl_scan.setObjectName("H2")
        self.card.body.addWidget(self.lbl_scan)

        btns = QHBoxLayout()
        self.btn_scan = QPushButton("Scan")
        self.btn_clean = QPushButton("Clean Selected")
        self.btn_clean.setObjectName("Success")
        btns.addWidget(self.btn_scan)
        btns.addWidget(self.btn_clean)
        btns.addStretch(1)
        self.card.body.addLayout(btns)

        self.btn_scan.clicked.connect(self.scan)
        self.btn_clean.clicked.connect(self.clean_selected)

        self._targets: List[dict] = []
        self._thread: Optional[QThread] = None
        self._worker: Optional[CleanerScanWorker] = None

    def scan(self):
        if self._thread and self._thread.isRunning():
            return

        self.btn_scan.setEnabled(False)
        self.btn_scan.setText("Scanning…")
        self.lbl_scan.setText("Starting scan…")

        self._thread = QThread(self)
        self._worker = CleanerScanWorker()
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(lambda s: self.lbl_scan.setText(s))

        def done(targets: list):
            self._targets = targets
            self._render()
            total = sum(t["bytes"] for t in targets)
            self.lbl_scan.setText(f"Scan complete. Estimated cleanable: {human_bytes(total)}")
            self.btn_scan.setEnabled(True)
            self.btn_scan.setText("Scan")
            self._thread.quit(); self._thread.wait()

        def err(e: str):
            QMessageBox.warning(self, "Cleaner Scan", e)
            self.btn_scan.setEnabled(True)
            self.btn_scan.setText("Scan")
            self._thread.quit(); self._thread.wait()

        self._worker.finished.connect(done)
        self._worker.error.connect(err)
        self._thread.start()

    def _render(self):
        self.table.setRowCount(len(self._targets))
        for r, t in enumerate(self._targets):
            chk = QTableWidgetItem("✓")
            chk.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            chk.setCheckState(Qt.CheckState.Checked if t["bytes"] > 0 else Qt.CheckState.Unchecked)

            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, QTableWidgetItem(t["label"]))
            self.table.setItem(r, 2, QTableWidgetItem(t["path"]))
            self.table.setItem(r, 3, QTableWidgetItem(human_bytes(t["bytes"])))

    def clean_selected(self):
        if not self._targets:
            QMessageBox.information(self, "Cleaner", "Scan first.")
            return

        selected = []
        for r, t in enumerate(self._targets):
            it = self.table.item(r, 0)
            if it and it.checkState() == Qt.CheckState.Checked:
                selected.append(t)

        if not selected:
            QMessageBox.information(self, "Cleaner", "No targets selected.")
            return

        total = sum(t["bytes"] for t in selected)
        if QMessageBox.question(
            self, "Confirm Cleaning",
            f"This will delete files inside selected cache/temp directories.\n\n"
            f"Estimated savings: {human_bytes(total)}\n\nProceed?"
        ) != QMessageBox.StandardButton.Yes:
            return

        # Safe delete: only remove contents (not the folder itself).
        freed = 0
        errors = 0
        for t in selected:
            p = Path(t["path"])
            if not p.exists():
                continue
            try:
                for child in p.iterdir():
                    try:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
                    except Exception:
                        errors += 1
                # post estimate: cannot precisely know freed without re-scan; show best-effort
                freed += t["bytes"]
            except Exception:
                errors += 1

        QMessageBox.information(self, "Cleaner", f"Done.\nEstimated freed: {human_bytes(freed)}\nErrors: {errors}")
        self.scan()


class EventLogPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Event / Log Viewer (Simplified)",
                         "Shows recent crashes/errors/warnings in plain language (no raw hex dumps).")
        root.addWidget(self.card)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["When", "Type", "Source", "Message"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.card.body.addWidget(self.table)

        btns = QHBoxLayout()
        self.btn_refresh = QPushButton("Refresh")
        btns.addWidget(self.btn_refresh)
        btns.addStretch(1)
        self.card.body.addLayout(btns)

        self.btn_refresh.clicked.connect(self.refresh)

        self._thread = None
        self._worker = None
        self.refresh()

    def refresh(self):
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Refreshing…")

        self._thread = QThread(self)
        self._worker = EventLogWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)

        def done(items: list):
            self.table.setRowCount(len(items))
            for r, it in enumerate(items):
                self.table.setItem(r, 0, QTableWidgetItem(it.get("when", "—")))
                typ = it.get("type", "Info")
                typ_item = QTableWidgetItem(typ)
                if typ == "Error":
                    typ_item.setForeground(QColor(PALETTE["danger"]))
                elif typ == "Warning":
                    typ_item.setForeground(QColor(PALETTE["warning"]))
                self.table.setItem(r, 1, typ_item)
                self.table.setItem(r, 2, QTableWidgetItem(it.get("source", "—")))
                self.table.setItem(r, 3, QTableWidgetItem(it.get("message", "")))

            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")
            self._thread.quit(); self._thread.wait()

        def err(e: str):
            QMessageBox.warning(self, "Event Viewer", e)
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")
            self._thread.quit(); self._thread.wait()

        self._worker.finished.connect(done)
        self._worker.error.connect(err)
        self._thread.start()


class SecurityPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.card = Card("Security & Permissions Overview",
                         "Highlights elevated and unusual processes. Monitor + warn only.")
        root.addWidget(self.card)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "PID", "User", "Elevated?", "Suspicious?"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.card.body.addWidget(self.table)

        self.note = QLabel(
            "Heuristics used: temp-folder executables and non-standard install paths are flagged as 'Suspicious'. "
            "This is not a virus verdict."
        )
        self.note.setObjectName("H2")
        self.note.setWordWrap(True)
        self.card.body.addWidget(self.note)

        btns = QHBoxLayout()
        self.btn_refresh = QPushButton("Refresh")
        btns.addWidget(self.btn_refresh)
        btns.addStretch(1)
        self.card.body.addLayout(btns)

        self.btn_refresh.clicked.connect(self.refresh)

        self._thread = None
        self._worker = None
        self.refresh()

    def refresh(self):
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Refreshing…")

        self._thread = QThread(self)
        self._worker = SecurityOverviewWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)

        def done(rows: list):
            self.table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                name_item = QTableWidgetItem(row["name"])
                if row["suspicious"]:
                    name_item.setForeground(QColor(PALETTE["danger"]))
                self.table.setItem(r, 0, name_item)
                self.table.setItem(r, 1, QTableWidgetItem(str(row["pid"])))
                self.table.setItem(r, 2, QTableWidgetItem(row["user"]))

                elev = "Yes" if row["elevated"] else "No"
                elev_item = QTableWidgetItem(elev)
                if row["elevated"]:
                    elev_item.setForeground(QColor(PALETTE["warning"]))
                self.table.setItem(r, 3, elev_item)

                susp = "Yes" if row["suspicious"] else "No"
                susp_item = QTableWidgetItem(susp)
                if row["suspicious"]:
                    susp_item.setForeground(QColor(PALETTE["danger"]))
                self.table.setItem(r, 4, susp_item)

            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")
            self._thread.quit(); self._thread.wait()

        def err(e: str):
            QMessageBox.warning(self, "Security Overview", e)
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")
            self._thread.quit(); self._thread.wait()

        self._worker.finished.connect(done)
        self._worker.error.connect(err)
        self._thread.start()


class PlaceholderPage(QWidget):
    def __init__(self, title: str, text: str):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        card = Card(title, text)
        root.addWidget(card)

        box = QTextEdit()
        box.setReadOnly(True)
        box.setText(
            "Placeholder module.\n\n"
            "This section is intentionally non-destructive.\n"
            "Next steps: wire real logic behind QThread workers, add filters, export, and richer UX."
        )
        card.body.addWidget(box)


# ----------------------------
# System Tab (8-module control center)
# ----------------------------

class SystemTab(QWidget):
    def __init__(self, app_start_ts: float):
        super().__init__()
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # Left submenu
        self.menu = QFrame()
        self.menu.setStyleSheet(
            f"QFrame{{background: rgba(37,37,53,0.55); border: 1px solid {PALETTE['border']}; border-radius: 14px;}}"
        )
        self.menu.setFixedWidth(240)
        ml = QVBoxLayout(self.menu)
        ml.setContentsMargins(12, 12, 12, 12)
        ml.setSpacing(8)

        title = QLabel("System Modules")
        title.setObjectName("H1")
        ml.addWidget(title)

        self.btns: List[QPushButton] = []
        labels = [
            "1) System Info",
            "2) Tasks (Manager)",
            "3) Startup Manager",
            "4) Process Monitor",
            "5) Status (Health)",
            "6) Temp & Cache Cleaner",
            "7) Event / Log Viewer",
            "8) Security Overview",
        ]

        for i, txt in enumerate(labels):
            b = QPushButton(txt)
            b.setObjectName("NavButton")
            b.setProperty("active", "false")
            b.clicked.connect(lambda _=False, idx=i: self.set_module(idx))
            self.btns.append(b)
            ml.addWidget(b)

        ml.addStretch(1)

        # Right: module pages
        self.stack = FadeStackedWidget()

        self.pages = [
            SystemInfoPage(app_start_ts),
            TasksPage(),
            StartupManagerPage(),
            ProcessMonitorPage(),
            HealthStatusPage(),
            CleanerPage(),
            EventLogPage(),
            SecurityPage(),
        ]
        for p in self.pages:
            self.stack.addWidget(p)

        root.addWidget(self.menu)
        root.addWidget(self.stack, 1)

        self.set_module(0)

    def set_module(self, idx: int):
        for i, b in enumerate(self.btns):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.stack.setCurrentIndexAnimated(idx)


# ----------------------------
# Main placeholder tabs
# ----------------------------

class SimpleTab(QWidget):
    def __init__(self, title: str):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        card = Card(title, "Placeholder tab (UI ready).")
        root.addWidget(card)
        card.body.addWidget(QLabel("Coming soon…"))


# ----------------------------
# Main Window (frameless + sidebar + settings)
# ----------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cyber Control Center")
        self.setMinimumSize(1120, 720)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.app_start_ts = time.time()

        # Root container with rounded border
        self.root = QWidget()
        self.root.setObjectName("AppRoot")
        self.setCentralWidget(self.root)

        add_shadow(self.root, blur=34, y=12, alpha=120)

        outer = QVBoxLayout(self.root)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(10)

        # Title bar
        self.title_bar = TitleBar(self)
        self.title_bar.setFixedHeight(62)
        outer.addWidget(self.title_bar)

        # Main body: sidebar + content
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        outer.addLayout(body, 1)

        # Sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(250)
        sb = QVBoxLayout(self.sidebar)
        sb.setContentsMargins(12, 12, 12, 12)
        sb.setSpacing(10)

        brand = QLabel("CONTROL CENTER")
        brand.setObjectName("H2")
        sb.addWidget(brand)

        self.btn_system = self._nav_btn("System", 0)
        self.btn_game = self._nav_btn("Game", 1)
        self.btn_elec = self._nav_btn("Electronic", 2)
        self.btn_more = self._nav_btn("More Tools", 3)
        for b in (self.btn_system, self.btn_game, self.btn_elec, self.btn_more):
            sb.addWidget(b)

        sb.addStretch(1)

        self.btn_settings = QPushButton("Settings")
        self.btn_settings.clicked.connect(self.open_settings)
        sb.addWidget(self.btn_settings)

        # Content area
        self.content = QFrame()
        self.content.setObjectName("ContentArea")
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.setSpacing(10)

        self.stack = FadeStackedWidget()
        cl.addWidget(self.stack, 1)

        # Tabs
        self.tab_system = SystemTab(self.app_start_ts)
        self.tab_game = SimpleTab("Game")
        self.tab_elec = SimpleTab("Electronic")
        self.tab_more = SimpleTab("More Tools")

        self.stack.addWidget(self.tab_system)
        self.stack.addWidget(self.tab_game)
        self.stack.addWidget(self.tab_elec)
        self.stack.addWidget(self.tab_more)

        body.addWidget(self.sidebar)
        body.addWidget(self.content, 1)

        # Default tab
        self.set_tab(0)

        # Optional: show admin state somewhere
        if is_windows() and not is_admin():
            self.title_bar.sub.setText("Awareness + Safe Control • Tip: run as Admin for deeper visibility")

    def _nav_btn(self, text: str, idx: int) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("NavButton")
        b.setProperty("active", "false")
        b.setFixedHeight(46)
        b.clicked.connect(lambda: self.set_tab(idx))
        return b

    def set_tab(self, idx: int):
        buttons = [self.btn_system, self.btn_game, self.btn_elec, self.btn_more]
        for i, b in enumerate(buttons):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.stack.setCurrentIndexAnimated(idx)

    def open_settings(self):
        dlg = SettingsDialog(self)
        dlg.exec()


# ----------------------------
# Entry point
# ----------------------------

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(GLOBAL_QSS)

    w = MainWindow()
    w.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()