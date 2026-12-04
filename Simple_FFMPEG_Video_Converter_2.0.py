"""Batch video converter. Requires PyQt5 and FFmpeg on PATH or beside this script."""

import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt5 import QtCore, QtGui
from PyQt5.QtCore import QProcess, QSettings, QSize, QThread, QTimer, Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QFont
from PyQt5.QtWidgets import (
    QAction, QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)


DARK_STYLE = """
    QWidget { background: #10151e; color: #e4ebf5; }
    QLabel#title { font-weight: 700; }
    QLabel#muted { color: #a5b5c9; }
    QGroupBox { border: 1px solid #2a3647; border-radius: 10px;
                margin-top: 12px; padding: 12px; font-weight: 600; }
    QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
    QLineEdit, QComboBox, QPlainTextEdit, QListWidget, QTableWidget {
        background: #151e2b; border: 1px solid #2a3647; border-radius: 7px;
        selection-background-color: #28496c;
    }
    QLineEdit, QComboBox { padding: 6px 9px; min-height: 23px; }
    QComboBox#commandPicker { combobox-popup: 0; }
    QComboBox#commandPicker QAbstractItemView {
        background: #151e2b; color: #e4ebf5; border: 1px solid #35475e;
        selection-background-color: #28496c; selection-color: #ffffff;
    }
    QLineEdit:focus, QComboBox:focus { border: 1px solid #5ca9f4; }
    QPushButton { background: #202d3e; border: 1px solid #35475e; border-radius: 7px;
                  padding: 8px 14px; font-weight: 600; }
    QPushButton:hover { background: #2d4057; }
    QPushButton:focus { border: 1px solid #73b9ff; }
    QPushButton#primary { background: #85c3ff; color: #0e2033; border-color: #85c3ff; }
    QPushButton#primary:hover { background: #a9d5ff; }
    QPushButton:disabled, QPushButton#primary:disabled {
        background: #182230; color: #8797ac; border-color: #2a3647;
    }
    QTabWidget::pane { border: 0; border-top: 1px solid #2a3647; }
    QTabBar::tab { color: #a5b5c9; padding: 9px 16px; }
    QTabBar::tab:selected { color: #a9d5ff; border-bottom: 2px solid #85c3ff; }
    QHeaderView::section { background: #202d3e; color: #d4e2f2; padding: 7px;
                          border: 0; border-bottom: 1px solid #35475e; }
    QTableWidget { alternate-background-color: #192433; }
    QMenu::item:selected { background: #28496c; }
    QProgressBar { background: #202d3e; border: 1px solid #35475e; border-radius: 6px;
                   color: #ffffff; text-align: center; min-height: 17px; }
    QProgressBar::chunk { background: #2d6495; border-radius: 5px; }
    QStatusBar { color: #a5b5c9; }
"""


example_commands = [

    'Copy Container MKV > MP4',
    'ffmpeg -hwaccel cuvid -i "<input>" -codec copy "<output>"',
    '',
    'AMD',
    'ffmpeg -i "<input>" -c:v h264_amf -quality balanced -b:v 4M "<output>"',
    'ffmpeg -i "<input>" -c:v h264_amf -quality speed -b:v 4M "<output>"',
    'ffmpeg -i "<input>" -c:v h264_amf -quality quality -b:v 4M "<output>"',
    '',
    'Copy Subtitles',
    'ffmpeg -i "<input>" -map 0 -c:v h264_amf -quality speed -b:v 4M -c:s mov_text "<output>"',
    'ffmpeg -i "<input>" -map 0 -c:v libx264 -preset fast -crf 23 -c:a aac -c:s mov_text "<output>"',
    'ffmpeg -i "<input>" -map 0 -c:v h264_qsv -preset veryfast -b:v 5M -c:s mov_text "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -map 0 -c:v hevc_nvenc -preset fast -c:a copy -c:s mov_text "<output>"',
    '',
    'CPU',
    'ffmpeg -i "<input>" -c:v libx264 -preset slow -crf 23 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -c:v libx264 -preset medium -crf 23 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -c:v libx264 -preset fast -crf 23 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -c:v libx265 -preset medium -crf 28 -c:a aac "<output>"',
    '',
    'INTEL',
    'ffmpeg -i "<input>" -c:v h264_qsv -preset veryfast -b:v 5M "<output>"',
    'ffmpeg -i "<input>" -c:v h264_qsv -preset faster -b:v 5M "<output>"',
    'ffmpeg -i "<input>" -c:v h264_qsv -preset medium -b:v 5M "<output>"',
    'ffmpeg -i "<input>" -c:v h264_qsv -preset fast -global_quality 23 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -c:v hevc_qsv -preset medium -global_quality 26 -c:a aac "<output>"',
    '',
    'NVIDIA H264/x264',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v h264_nvenc -preset p1 -rc vbr -cq 19 -b:v 4M -c:a copy "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v h264_nvenc -b:v 3M -maxrate 3M -bufsize 3M -preset fast -c:a copy "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v h264_nvenc -preset slow -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v h264_nvenc -preset medium -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v h264_nvenc -preset fast -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v h264_nvenc -preset p5 -rc cbr -b:v 8M -c:a aac "<output>"',
    '',
    'NVIDIA HEVC/x265',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v hevc_nvenc -b:v 3M -maxrate 3M -bufsize 3M -preset fast -c:a copy "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v hevc_nvenc -preset slow -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v hevc_nvenc -preset medium -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuvid -i "<input>" -c:v hevc_nvenc -preset fast -qp 23 -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v hevc_nvenc -preset p5 -rc cbr -b:v 8M -c:a aac "<output>"',
    '',
    'NVIDIA AV1',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v av1_nvenc -preset p7 -cq 20 -rc constqp -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v av1_nvenc -preset p5 -cq 28 -b:v 5M -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v av1_nvenc -preset p1 -rc vbr -cq 26 -b:v 6M -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v av1_nvenc -preset p2 -rc cbr -b:v 4M -maxrate 4M -bufsize 8M -c:a copy "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -map 0 -c:v av1_nvenc -preset p5 -cq 28 -b:v 5M -c:s mov_text -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -i "<input>" -c:v av1_nvenc -preset p4 -cq 32 -b:v 2M -c:a aac -movflags +faststart "<output>"',
    '',
    'CPU AV1',
    'ffmpeg -i "<input>" -c:v libaom-av1 -crf 30 -b:v 0 -c:a libopus "<output>"',
    '',
    'VP9',
    'ffmpeg -i "<input>" -c:v libvpx-vp9 -b:v 2M -c:a libopus "<output>"',
    '',
    'Upscale to 1080p (CPU)',
    'ffmpeg -i "<input>" -vf scale=1920:1080 -c:v libx264 -preset medium -crf 23 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -vf scale=1920:1080 -c:v libaom-av1 -crf 28 -cpu-used 4 -c:a libopus "<output>.mkv"',
    '',
    'Upscale to 4K (CPU)',
    'ffmpeg -i "<input>" -vf scale=3840:2160 -c:v libx264 -preset slow -crf 22 -c:a aac "<output>"',
    'ffmpeg -i "<input>" -vf scale=3840:2160 -c:v libvpx-vp9 -crf 30 -b:v 0 -c:a libopus "<output>.webm"',
    '',
    'Upscale to 1080p (NVIDIA)',
    'ffmpeg -hwaccel cuda -hwaccel_output_format cuda -i "<input>" -vf scale_cuda=1920:1080 -c:v h264_nvenc -preset fast -b:v 5M -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -hwaccel_output_format cuda -i "<input>" -vf scale_cuda=1920:1080 -c:v hevc_nvenc -preset p4 -b:v 6M -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -hwaccel_output_format cuda -i "<input>" -vf scale_cuda=1920:1080 -c:v av1_nvenc -preset p5 -cq 28 -c:a aac "<output>"',
    '',
    'Upscale to 4K (NVIDIA)',
    'ffmpeg -hwaccel cuda -hwaccel_output_format cuda -i "<input>" -vf scale_cuda=3840:2160 -c:v hevc_nvenc -preset slow -b:v 10M -c:a aac "<output>"',
    'ffmpeg -hwaccel cuda -hwaccel_output_format cuda -i "<input>" -vf scale_cuda=3840:2160 -c:v av1_nvenc -preset p6 -cq 24 -c:a aac "<output>"',
    '',
    'Upscale to 1080p (Intel)',
    'ffmpeg -i "<input>" -vf scale=1920:1080 -c:v h264_qsv -preset medium -b:v 5M -c:a aac "<output>"',
    'ffmpeg -i "<input>" -vf scale=1920:1080 -c:v hevc_qsv -preset medium -b:v 6M -c:a aac "<output>"',
    '',
    'Upscale to 4K (Intel)',
    'ffmpeg -i "<input>" -vf scale=3840:2160 -c:v h264_qsv -preset slower -b:v 12M -c:a aac "<output>"',
    'ffmpeg -i "<input>" -vf scale=3840:2160 -c:v hevc_qsv -preset medium -b:v 14M -c:a aac "<output>"',

]


current_version = "1.3.2"
simultaneous_encodes = tuple(str(count) for count in range(1, 9))
DEFAULT_COMMAND = 'ffmpeg -i "<input>" -c:v libx264 -preset medium -crf 23 -c:a aac "<output>"'
QUICK_PRESETS = {
    "MP4 · Everyday playback": ("mp4", DEFAULT_COMMAND.replace("-c:a", "-pix_fmt yuv420p -c:a").replace(
        '"<output>"', '-movflags +faststart "<output>"')),
    "MP4 · Smaller file (H.265)": (
        "mp4", 'ffmpeg -i "<input>" -c:v libx265 -preset medium -crf 28 -tag:v hvc1 -c:a aac "<output>"'),
    "MKV · Copy tracks without re-encoding": (
        "mkv", 'ffmpeg -i "<input>" -map 0 -c copy "<output>"'),
}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
                    ".mpeg", ".mpg", ".m4v", ".ts", ".mts", ".m2ts"}
example_commands[1] = 'ffmpeg -i "<input>" -c copy "<output>"'
WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_tool(name, selected_folder=""):
    filename = name + (".exe" if os.name == "nt" else "")
    if selected_folder:
        candidate = Path(selected_folder) / filename
        return str(candidate) if candidate.is_file() else None
    folders = [Path(__file__).resolve().parent]
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        folders.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links")
    for folder in folders:
        candidate = folder / filename
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name)


def command_template(command):
    # Split the template before inserting paths so spaces and quotes in filenames stay literal.
    args = shlex.split(command)
    if (not args or args[0].lower() not in {"ffmpeg", "ffmpeg.exe"}
            or args.count("<input>") != 1
            or not re.fullmatch(r"<output>(?:\.[A-Za-z0-9]+)?", args[-1])
            or sum("<output>" in arg for arg in args) != 1):
        raise ValueError('Choose an FFmpeg command with "<input>" and a final "<output>".')
    return [arg for arg in args[1:-1] if arg not in {"-y", "-n"}], Path(args[-1]).suffix


def output_paths(inputs, folder, extension):
    reserved = {os.path.normcase(str(path.resolve())) for path in inputs}
    for source in inputs:
        destination = folder / (source.stem + extension)
        number = 2
        while os.path.lexists(destination) or os.path.normcase(str(destination.resolve())) in reserved:
            destination = folder / f"{source.stem} ({number}){extension}"
            number += 1
        reserved.add(os.path.normcase(str(destination.resolve())))
        yield destination


def publish_output(staged, destination):
    # The destination can appear after queueing. Publish without replacing it.
    if os.name == "nt":
        staged.rename(destination)
    else:
        os.link(staged, destination)


def clock(seconds):
    minutes, seconds = divmod(int(max(0, seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class VideoEncoderThread(QThread):
    progress = QtCore.pyqtSignal(int, float, float, float, int)
    status = QtCore.pyqtSignal(int, str)
    console_output_updated = QtCore.pyqtSignal(str)
    summary = QtCore.pyqtSignal(str)

    def __init__(self, jobs, workers, ffmpeg, ffprobe, args):
        super().__init__()
        self.jobs = jobs
        self.workers = workers
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.args = args
        self.canceled = threading.Event()
        self.lock = threading.Lock()
        self.processes = set()

    def run(self):
        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            results = list(executor.map(self.encode, self.jobs))
        self.summary.emit(", ".join(f"{results.count(status)} {status.lower()}"
                                    for status in ("Done", "Failed", "Canceled")))

    def cancel_encoding(self):
        with self.lock:
            self.canceled.set()
            for process in self.processes:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass

    def start_process(self, args):
        with self.lock:
            if self.canceled.is_set():
                return None
            process = subprocess.Popen(
                args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                errors="replace", creationflags=WINDOW_FLAGS,
            )
            self.processes.add(process)
            return process

    def release_process(self, process):
        with self.lock:
            self.processes.discard(process)

    def duration(self, source):
        if not self.ffprobe:
            return 0
        process = self.start_process([
            self.ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(source),
        ])
        if process is None:
            return 0
        try:
            with process:
                try:
                    output, _ = process.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    return 0
                try:
                    duration = float(output.strip())
                except ValueError:
                    return 0
                return duration if process.returncode == 0 and math.isfinite(duration) else 0
        finally:
            self.release_process(process)

    def encode(self, job):
        row, (source, destination) = job
        if self.canceled.is_set():
            self.status.emit(row, "Canceled")
            return "Canceled"
        try:
            duration = self.duration(source)
            with tempfile.TemporaryDirectory(prefix=".ffmpeg-", dir=destination.parent) as temp:
                staged = Path(temp) / destination.name
                args = [str(source) if arg == "<input>" else arg for arg in self.args]
                process = self.start_process([
                    self.ffmpeg, "-nostdin", "-nostats", "-progress", "pipe:1",
                    *args, str(staged),
                ])
                if process is not None:
                    self.status.emit(row, "Encoding")
                    started = time.monotonic()
                    try:
                        with process:
                            self.read_progress(process, row, started, duration)
                            exit_code = process.wait()
                    finally:
                        self.release_process(process)
                    with self.lock:
                        if not self.canceled.is_set():
                            if exit_code or not staged.is_file() or not staged.stat().st_size:
                                raise ValueError(f"FFmpeg exited with code {exit_code} or produced no output.")
                            publish_output(staged, destination)
                            self.console_output_updated.emit(f"Saved {destination}")
                            self.status.emit(row, "Done")
                            return "Done"
        except (OSError, ValueError) as error:
            if not self.canceled.is_set():
                self.console_output_updated.emit(f"{source.name}: {error}")
                self.status.emit(row, "Failed")
                return "Failed"
        self.status.emit(row, "Canceled")
        return "Canceled"

    def read_progress(self, process, row, started, duration):
        metrics = {}
        for line in process.stdout:
            key, separator, value = line.strip().partition("=")
            if separator and (key in {"frame", "fps", "bitrate", "total_size", "speed",
                                      "out_time_us", "out_time_ms", "out_time", "dup_frames",
                                      "drop_frames", "progress"} or key.startswith("stream_")):
                metrics[key] = value
                if key == "progress":
                    elapsed = time.monotonic() - started
                    try:
                        encoded = int(metrics["out_time_us"]) / 1_000_000
                        fps = float(metrics["fps"])
                    except (KeyError, ValueError):
                        encoded, fps = 0, 0
                    remaining = (max(0, duration - encoded) * elapsed / encoded
                                 if duration > 0 and encoded > 0 else -1)
                    percent = min(99, max(0, int(encoded * 100 / duration))) if duration > 0 else -1
                    self.progress.emit(row, elapsed, fps, remaining, percent)
                    metrics.clear()
            elif line.strip():
                self.console_output_updated.emit(f"[{row + 1}] {line.rstrip()}")


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super(AboutDialog, self).__init__(parent)
        self.setWindowTitle('About Simple FFMPEG Video Converter')
        self.resize(1080, 400)
      
        # Apply the specific dark style directly to this dialog
        self.setStyleSheet(DARK_STYLE)

        self.initUI()

    def initUI(self):
        layout = QVBoxLayout()
        label = QLabel(self.format_about_text(), self)
        label.setWordWrap(True)
        layout.addWidget(label)
        
        button = QPushButton('OK', self)
        button.clicked.connect(self.accept)
        layout.addWidget(button)
        
        self.setLayout(layout)


    def format_about_text(self):
        return (
            f'Version: {current_version}\n\n'
            'Key Features:\n'
            '- GUI Interface for easy interaction\n'
            '- Concurrent Video Encoding for improved efficiency\n'
            '- Live Encoding Progress display with Elapsed Time, FPS, and Time Remaining\n\n'
            '- In your commands, ensure placeholders are formatted like "<input>" and "<output>" to automatically handle file paths from the user interface.\n\n'
            
            'Example of Customizing a Command:\n'
            'Suppose you want to encode a video using NVIDIA hardware acceleration for high quality. Start with this base command and adjust accordingly:\n\n'
            'ffmpeg -y -hwaccel cuvid -i "<input>" -c:v h264_nvenc -preset slow -qp 18 -c:a aac -b:a 192k "<output>"\n\n'
            
            'More Examples:\n'
            '1. Copy the audio without encoding while encoding video with x264 medium preset:\n\n'
            'ffmpeg -i "<input>" -c:v libx264 -preset medium -c:a copy "<output>"\n\n'
            
            '2. Encode video with x264 medium preset and AAC audio encoding:\n\n'
            'ffmpeg -i "<input>" -c:v libx264 -preset medium -crf 23 -c:a aac "<output>"\n\n'

            'Troubleshooting:\n'
            'If conversion fails, check the console for output and copy any errors. Then, post them in the forums under the help topic for assistance.\n\n'



        )


    # Usage example:
    def show_about_dialog(self):
        dialog = AboutDialog(self)
        dialog.exec_()
#endregion

#region ui
class VideoEncoder(QMainWindow):
    def __init__(self):
        super().__init__()
        self.encoding_thread = None
        self.closing = False
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(2000)
        self.watch_timer.timeout.connect(self.poll_watch)
        self.watch_seen = {}
        self.watch_handled = {}
        self.winget = None
        self.setStyleSheet(DARK_STYLE)
        self.setWindowIcon(QtGui.QIcon(str(Path(__file__).with_name("Encoding_icon.ico"))))
        self.setWindowTitle(f"Simple FFMPEG Video Converter {current_version}")
        self.resize(1050, 720)
        self.setAcceptDrops(True)
        self.init_ui()
        self.apply_font_size(self.font_size.value())

    def showEvent(self, event):
        super().showEvent(event)
        if os.name == "nt":
            self.apply_windows_title_bar()

    def apply_windows_title_bar(self):
        import ctypes
        from ctypes import wintypes

        try:
            set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        except (AttributeError, OSError):
            return
        set_attribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        set_attribute.restype = ctypes.c_long
        hwnd = int(self.winId())
        dark = wintypes.BOOL(True)
        if set_attribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark)) != 0:
            set_attribute(hwnd, 19, ctypes.byref(dark), ctypes.sizeof(dark))

        # Windows 11 accepts explicit COLORREF values in 0x00BBGGRR order.
        caption_color = wintypes.DWORD(0x001E1510)
        caption_text = wintypes.DWORD(0x00F5EBE4)
        set_attribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
        set_attribute(hwnd, 36, ctypes.byref(caption_text), ctypes.sizeof(caption_text))

    def init_ui(self):
        # Create the action
        self.about_action = QAction("About", self)


        self.input_folder = ''
        self.settings = QSettings("MyCompany", "Simple FFMPEG Video Converter")
        self.input_folder = self.settings.value("input_folder", "")
        self.output_folder = self.settings.value("output_folder", "")
        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)

        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(12)
        title = QLabel("Video Converter")
        title.setObjectName("title")
        layout.addWidget(title)
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)
        # Set tab position to top (optional, in case it was changed elsewhere)
        self.tab_widget.setTabPosition(QTabWidget.North)
        self.tab1 = QWidget()
        self.tab2 = QWidget()
        self.tab3 = QWidget()
        self.watch_tab = QWidget()
        self.tools_tab = QWidget()
        self.tab_widget.addTab(self.tab1, "Encoder")
        self.tab_widget.addTab(self.watch_tab, "Watch Folder")
        self.tab_widget.addTab(self.tools_tab, "FFmpeg Setup")
        self.tab_widget.addTab(self.tab2, "Console")
        self.tab_widget.addTab(self.tab3, "Settings")

        # Set up the status bar
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("")  # Default message


        self.init_tab1_ui()
        self.init_tab2_ui()
        self.init_tab3_ui()
        self.init_watch_tab()
        self.init_tools_tab()
        #Create the menu bar and menus as instance variables
        self.menubar = self.menuBar()
        self.file_menu = self.menubar.addMenu("File")
        self.help_menu = self.menubar.addMenu("Help")
        # Create actions for the menu items as instance variables
        self.open_action = QAction("Open", self)
        self.open_action.triggered.connect(self.select_input_files)
        self.file_menu.addAction(self.open_action)
        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self.close)
        self.file_menu.addAction(self.exit_action)
        self.about_action = QAction("About", self)
        self.about_action.triggered.connect(self.showAboutDialog)
        self.restore_commands_action = QAction("Restore Commands", self)
        self.restore_commands_action.triggered.connect(self.restore_commands)  # This is correct if the method is intended to reset the commands
        self.help_menu.addAction(self.restore_commands_action)
        self.help_menu.addAction(self.about_action)

#region tab1
    def init_tab1_ui(self):
        layout = QVBoxLayout(self.tab1)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        queue_actions = QHBoxLayout()
        self.input_button = QPushButton("Add Videos…")
        self.remove_button = QPushButton("Remove Selected")
        self.clear_button = QPushButton("Clear Queue")
        self.queue_label = QLabel()
        self.queue_label.setObjectName("muted")
        for widget in (self.input_button, self.remove_button, self.clear_button):
            queue_actions.addWidget(widget)
        queue_actions.addStretch()
        queue_actions.addWidget(self.queue_label)
        layout.addLayout(queue_actions)

        self.table_widget = QTableWidget(0, 6)
        self.table_widget.setHorizontalHeaderLabels(["Input File", "Elapsed", "FPS", "ETA", "Status", "Progress"])
        self.table_widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_widget.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_widget.setAlternatingRowColors(True)
        self.table_widget.setShowGrid(False)
        self.table_widget.verticalHeader().setVisible(False)
        self.table_widget.verticalHeader().setDefaultSectionSize(32)
        header = self.table_widget.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table_widget.setColumnWidth(5, 118)
        layout.addWidget(self.table_widget, 1)

        settings = QGroupBox("Output settings")
        grid = QGridLayout(settings)
        self.output_textbox = QLineEdit()
        self.output_textbox.setPlaceholderText("Choose where to save converted videos")
        self.output_button = QPushButton("Browse…")
        self.open_folder_button = QPushButton("Open Folder")
        self.preset_combobox = QComboBox()
        self.preset_combobox.addItems(["Custom command", *QUICK_PRESETS])
        self.format_combobox = QComboBox()
        self.format_combobox.setEditable(True)
        self.format_combobox.addItems(["mp4", "mkv", "avi", "mov", "webm", "ts"])
        self.Simultaneous_Encodes_combobox = QComboBox()
        self.Simultaneous_Encodes_combobox.addItems(simultaneous_encodes)
        self.custom_command_combobox = QComboBox()
        self.custom_command_combobox.setObjectName("commandPicker")
        self.custom_command_combobox.setMaxVisibleItems(24)
        self.custom_command_combobox.view().setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.custom_command_combobox.setEditable(True)
        self.custom_command_combobox.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.custom_command_combobox.setMinimumContentsLength(18)
        grid.addWidget(QLabel("Folder"), 0, 0)
        grid.addWidget(self.output_textbox, 0, 1, 1, 4)
        grid.addWidget(self.output_button, 0, 5)
        grid.addWidget(self.open_folder_button, 0, 6)
        grid.addWidget(QLabel("Preset"), 1, 0)
        grid.addWidget(self.preset_combobox, 1, 1, 1, 2)
        grid.addWidget(QLabel("Format"), 1, 3)
        grid.addWidget(self.format_combobox, 1, 4)
        grid.addWidget(QLabel("Parallel jobs"), 1, 5)
        grid.addWidget(self.Simultaneous_Encodes_combobox, 1, 6)
        grid.addWidget(QLabel("Command"), 2, 0)
        grid.addWidget(self.custom_command_combobox, 2, 1, 1, 6)
        grid.setColumnStretch(1, 1)
        layout.addWidget(settings)

        self.encode_button = QPushButton("Start Conversion")
        self.encode_button.setObjectName("primary")
        self.cancel_button = QPushButton("Cancel Batch")
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.encode_button)
        layout.addLayout(footer)
        self.input_button.clicked.connect(self.select_input_files)
        self.output_button.clicked.connect(self.select_output_folder)
        self.open_folder_button.clicked.connect(self.open_output_folder)
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button.clicked.connect(self.remove_all_rows)
        self.encode_button.clicked.connect(self.encode_videos)
        self.cancel_button.clicked.connect(self.cancel_encoding_thread)
        self.preset_combobox.activated[str].connect(self.apply_preset)
        self.custom_command_combobox.currentTextChanged.connect(self.sync_preset)
        self.format_combobox.currentTextChanged.connect(self.sync_preset)
        self.table_widget.itemSelectionChanged.connect(self.update_queue_controls)
        self.cancel_button.setEnabled(False)
        self.update_queue_controls()

    def apply_preset(self, name):
        preset = QUICK_PRESETS.get(name)
        if preset:
            extension, command = preset
            self.format_combobox.setCurrentText(extension)
            self.custom_command_combobox.setCurrentText(command)

    def sync_preset(self):
        current = (self.format_combobox.currentText(), self.custom_command_combobox.currentText())
        name = next((name for name, preset in QUICK_PRESETS.items() if preset == current), "Custom command")
        self.preset_combobox.setCurrentText(name)

    def open_output_folder(self):
        folder_text = self.output_textbox.text().strip()
        if folder_text:
            folder = Path(folder_text).expanduser().absolute()
            if folder.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                return
        self.status_bar.showMessage("Choose an existing output folder first.", 5000)

    def init_tab2_ui(self):
        layout = QVBoxLayout(self.tab2)
        label2 = QLabel("Console", self.tab2)
        layout.addWidget(label2)
        
        # Add a horizontal layout to contain the buttons
        button_layout = QHBoxLayout()

        # Add a button to check available FFmpeg hardware acceleration
        check_ffmpeg_button = QPushButton("Check Hardware Acceleration", self.tab2)
        check_ffmpeg_button.clicked.connect(self.check_hwaccl)
        button_layout.addWidget(check_ffmpeg_button)

        # Add a button to check available FFmpeg encoders
        check_encoders_button = QPushButton("Check Encoders", self.tab2)
        check_encoders_button.clicked.connect(self.check_encoders)
        button_layout.addWidget(check_encoders_button)

        # Add a button to check available FFmpeg decoders
        check_decoders_button = QPushButton("Check Decoders", self.tab2)
        check_decoders_button.clicked.connect(self.check_decoders)
        button_layout.addWidget(check_decoders_button)

        layout.addLayout(button_layout)

        # Adding a QPlainTextEdit that expands to fill the available space in Tab 2
        self.line_edit_tab2 = QPlainTextEdit(self.tab2)  # Use QPlainTextEdit instead of QLineEdit
        size_policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.line_edit_tab2.setSizePolicy(size_policy)
        self.line_edit_tab2.setReadOnly(True)
        self.line_edit_tab2.setMaximumBlockCount(3000)
        layout.addWidget(self.line_edit_tab2)



#endregion


#region tab 3 settings
    def init_tab3_ui(self):
        layout = QVBoxLayout(self.tab3)

        appearance = QGroupBox("Appearance", self.tab3)
        appearance_layout = QFormLayout(appearance)
        self.font_size = QSpinBox(appearance)
        self.font_size.setRange(9, 20)
        self.font_size.setSuffix(" pt")
        self.font_size.setKeyboardTracking(False)
        appearance_layout.addRow("Font size", self.font_size)
        layout.addWidget(appearance)

        # Create a group box for managing commands
        command_group = QGroupBox("Manage Commands", self.tab3)
        command_layout = QVBoxLayout(command_group)

        # Create a QListWidget to display commands
        self.command_list = QListWidget(self.tab3)
        self.command_list.addItems(example_commands)

        # Create buttons for adding, editing, and removing commands
        add_button = QPushButton("Add Command", self.tab3)
        edit_button = QPushButton("Edit Command", self.tab3)
        remove_button = QPushButton("Remove Command", self.tab3)
        import_button = QPushButton("Import Commands", self.tab3)
        export_button = QPushButton("Export Commands", self.tab3)

        # Add buttons to the layout
        command_layout.addWidget(import_button)
        command_layout.addWidget(export_button)
        command_layout.addWidget(self.command_list)
        command_layout.addWidget(add_button)
        command_layout.addWidget(edit_button) 
        command_layout.addWidget(remove_button)

        layout.addWidget(command_group)

        # Connect button signals to slots
        add_button.clicked.connect(self.add_command)
        edit_button.clicked.connect(self.edit_command)
        remove_button.clicked.connect(self.remove_command)
        import_button.clicked.connect(self.import_commands)
        export_button.clicked.connect(self.export_commands)

        # Read previous settings using QSettings
        self.settings = QSettings("MyCompany", "VideoEncoder")
        self.font_size.setValue(self.settings.value("font_size", 12, type=int))
        self.font_size.valueChanged.connect(self.apply_font_size)

        previous_format = self.settings.value("format", "mp4")
        previous_simultaneous_encodes = self.settings.value("simultaneous_encodes", "1")

        previous_output_folder = self.settings.value("output_folder", "")

        previous_input_folder = self.settings.value("input_folder", "")  # Load the saved input folder
        
        self.format_combobox.setCurrentText(previous_format or "mp4")
        self.Simultaneous_Encodes_combobox.setCurrentText(previous_simultaneous_encodes)
        self.output_folder = previous_output_folder
        self.output_textbox.setText(previous_output_folder)
        self.input_folder = previous_input_folder  # Set the output textbox to the saved value
  

        self.load_commands()

    def apply_font_size(self, size):
        QApplication.instance().setFont(QFont("Segoe UI", size))
        self.setStyleSheet(DARK_STYLE + f"QLabel#title {{ font-size: {size * 2}pt; }}")
        row_height = max(32, self.table_widget.fontMetrics().height() + 12)
        self.table_widget.verticalHeader().setDefaultSectionSize(row_height)
        self.table_widget.setColumnWidth(5, max(118, self.table_widget.fontMetrics().horizontalAdvance("Progress") + 34))
        self.settings.setValue("font_size", size)

    def import_commands(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "Import Commands", "", "JSON Files (*.json)")
        if file_name:
            try:
                commands = json.loads(Path(file_name).read_text(encoding="utf-8-sig"))
                if not isinstance(commands, list) or not all(isinstance(item, str) for item in commands):
                    raise ValueError("Expected a JSON list of command strings.")
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Import Commands", str(error))
                return
            self.example_commands = commands
            self.save_commands()
            self.load_commands()

    def update_combobox(self):
        self.custom_command_combobox.clear()
        self.custom_command_combobox.addItems(self.example_commands)
        for index, command in enumerate(self.example_commands):
            self.custom_command_combobox.setItemData(index, command, Qt.ToolTipRole)


    def export_commands(self):
        file_name, _ = QFileDialog.getSaveFileName(self, "Export Commands", "", "JSON Files (*.json)")
        if file_name:
            try:
                Path(file_name).write_text(json.dumps(self.example_commands, indent=4), encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Export Commands", str(error))

    def restore_commands(self):
        global example_commands
        self.example_commands = [DEFAULT_COMMAND, *example_commands]
        self.command_list.clear()
        self.command_list.addItems(self.example_commands)
        self.save_commands()  # Save to QSettings 
        self.update_combobox() # Refresh combobox

       
    def save_commands(self):
        # Serialize the list to a JSON string and save it
        json_commands = json.dumps(self.example_commands)
        self.settings.setValue("commands_list", json_commands)
        self.settings.sync()  # Ensure data is written to storage

    def load_commands(self):
        saved = self.settings.value("commands_list", "")
        try:
            commands = json.loads(saved)
        except (TypeError, ValueError):
            commands = None
        if (not isinstance(commands, list)
                or not all(isinstance(item, str) for item in commands)
                or commands == ['Default Command 1', 'Default Command 2']):
            commands = [DEFAULT_COMMAND, *example_commands]
        self.example_commands = commands
        self.command_list.clear()
        self.command_list.addItems(commands)
        self.update_combobox()
        previous = self.settings.value("custom_command") or QUICK_PRESETS["MP4 · Everyday playback"][1]
        if previous in {"Default Command 1", "Default Command 2"}:
            previous = DEFAULT_COMMAND
        self.custom_command_combobox.setCurrentText(previous)

    def add_command(self):
        command, ok = QInputDialog.getText(self, "Add Command", "Enter the command:")
        if ok and command:
            self.command_list.addItem(command)
            self.example_commands.append(command)
            self.save_commands()
            self.load_commands()

    def edit_command(self):
        selected_item = self.command_list.currentItem()
        if selected_item:
            new_command, ok = QInputDialog.getText(self, "Edit Command", "Edit the command:", text=selected_item.text())
            if ok and new_command:
                idx = self.command_list.row(selected_item)
                self.example_commands[idx] = new_command
                selected_item.setText(new_command)
                self.save_commands()
                self.load_commands()

    def remove_command(self):
        selected_item = self.command_list.currentItem()
        if selected_item:
            confirm = QMessageBox.question(self, "Confirm Deletion", "Are you sure you want to delete this command?",
                                           QMessageBox.Yes | QMessageBox.No)
            if confirm == QMessageBox.Yes:
                idx = self.command_list.row(selected_item)
                if idx < len(self.example_commands):
                    del self.example_commands[idx]
                    self.command_list.takeItem(idx)
                    self.save_commands()
                    self.load_commands()
                else:
                    print("Error: Index out of range")
#endregion


#endregion


    def check_hwaccl(self):
        self.show_ffmpeg_capabilities("-hwaccels")

    def check_encoders(self):
        self.show_ffmpeg_capabilities("-encoders")

    def check_decoders(self):
        self.show_ffmpeg_capabilities("-decoders")

    def show_ffmpeg_capabilities(self, option):
        ffmpeg = self.ffmpeg_tool("ffmpeg")
        if not ffmpeg:
            self.update_console_output("Install FFmpeg or place it beside this script.")
            return
        try:
            result = subprocess.run(
                [ffmpeg, "-hide_banner", option], capture_output=True, text=True,
                errors="replace", timeout=3, creationflags=WINDOW_FLAGS,
            )
            self.update_console_output(result.stdout + result.stderr)
        except (OSError, subprocess.TimeoutExpired) as error:
            self.update_console_output(str(error))

    def update_queue_controls(self):
        count = self.table_widget.rowCount()
        self.queue_label.setText(f"{count} videos in queue" if count else "Drop videos here or choose Add Videos")
        idle = self.encoding_thread is None
        self.remove_button.setEnabled(idle and bool(self.table_widget.selectedItems()))
        self.clear_button.setEnabled(idle and bool(count))
        self.encode_button.setEnabled(idle and bool(count))

    def remove_selected(self):
        if self.encoding_thread is None:
            for row in sorted({item.row() for item in self.table_widget.selectedItems()}, reverse=True):
                progress_bar = self.table_widget.cellWidget(row, 5)
                if progress_bar is not None:
                    progress_bar.hide()
                self.table_widget.removeRow(row)
            self.update_queue_controls()

    def remove_all_rows(self):
        if self.encoding_thread is not None or not self.table_widget.rowCount():
            return
        if QMessageBox.question(self, "Clear Queue", "Remove all videos from the queue?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            for row in range(self.table_widget.rowCount()):
                progress_bar = self.table_widget.cellWidget(row, 5)
                if progress_bar is not None:
                    progress_bar.hide()
            self.table_widget.setRowCount(0)
            self.update_queue_controls()

    def showAboutDialog(self):
            dialog = AboutDialog(self)
            dialog.exec_()


    @QtCore.pyqtSlot(str)
    def update_console_output(self, line):
        self.line_edit_tab2.appendPlainText(line)  # Use appendPlainText to add new lines
        

    def select_input_files(self):
        patterns = " ".join("*" + extension for extension in sorted(VIDEO_EXTENSIONS))
        file_names, _ = QFileDialog.getOpenFileNames(
            self, "Add Videos", self.input_folder, f"Video files ({patterns});;All files (*)"
        )
        self.add_files(file_names)

    def add_files(self, file_names, *, allow_repeat=False):
        if self.encoding_thread is not None:
            return
        seen = {os.path.normcase(self.table_widget.item(row, 0).data(Qt.UserRole))
                for row in range(self.table_widget.rowCount())}
        for name in file_names:
            path = Path(name).resolve()
            key = os.path.normcase(str(path))
            if not path.is_file() or (key in seen and not allow_repeat):
                continue
            seen.add(key)
            row = self.table_widget.rowCount()
            self.table_widget.insertRow(row)
            item = QTableWidgetItem(path.name)
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
            self.table_widget.setItem(row, 0, item)
            self.table_widget.setItem(row, 4, QTableWidgetItem("Ready"))
        if file_names and not allow_repeat:
            self.input_folder = str(Path(file_names[0]).parent)
            self.settings.setValue("input_folder", self.input_folder)
        self.update_queue_controls()

    def dragEnterEvent(self, event):
        if self.encoding_thread is None and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.encoding_thread is not None:
            return
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        self.add_files([path for path in paths if Path(path).suffix.lower() in VIDEO_EXTENSIONS])
        event.acceptProposedAction()

    def select_output_folder(self):
        folder_name = QFileDialog.getExistingDirectory(self, "Select Folder", self.output_folder)
        if folder_name:
            self.output_textbox.setText(folder_name)
            self.output_folder = folder_name
            self.settings.setValue("output_folder", self.output_folder)

    def init_watch_tab(self):
        layout = QVBoxLayout(self.watch_tab)
        layout.setContentsMargins(0, 12, 0, 0)
        group = QGroupBox("Watch a download folder")
        form = QFormLayout(group)
        self.watch_folder = QLineEdit(self.settings.value("watch_folder", ""))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.choose_watch_folder)
        path_layout = QHBoxLayout()
        path_layout.addWidget(self.watch_folder)
        path_layout.addWidget(browse)
        form.addRow("Download folder", path_layout)
        self.watch_delay = QSpinBox()
        self.watch_delay.setRange(5, 600)
        self.watch_delay.setValue(self.settings.value("watch_delay", 30, type=int))
        self.watch_delay.setSuffix(" seconds")
        form.addRow("Wait after last file change", self.watch_delay)
        self.include_existing = QCheckBox("Convert videos already in the folder")
        form.addRow(self.include_existing)
        note = QLabel("Uses the preset and output folder on the Encoder tab. "
                      "Choose a different output folder. Temporary and partial download files are skipped.")
        note.setWordWrap(True)
        form.addRow(note)
        self.watch_controls = group
        layout.addWidget(group)
        self.watch_button = QPushButton("Start Watching")
        self.watch_button.setObjectName("primary")
        self.watch_button.clicked.connect(self.toggle_watch)
        layout.addWidget(self.watch_button)
        self.watch_status = QLabel("Watch folder is off.")
        self.watch_status.setWordWrap(True)
        layout.addWidget(self.watch_status)
        layout.addStretch()

    def choose_watch_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose Download Folder", self.watch_folder.text())
        if folder:
            self.watch_folder.setText(folder)

    def watch_snapshot(self):
        entries = list(self.watch_path.iterdir())
        partial_suffixes = {".part", ".partial", ".crdownload", ".download", ".tmp", ".aria2", ".!qb"}
        pending = set()
        for path in entries:
            if path.suffix.lower() in partial_suffixes:
                name = Path(path.stem)
                pending.update({name.name.casefold(), name.stem.casefold()})
        ready = {}
        for path in entries:
            if (path.name.startswith(".") or path.suffix.lower() not in VIDEO_EXTENSIONS
                    or path.name.casefold() in pending or path.stem.casefold() in pending):
                continue
            try:
                info = path.stat()
                if path.is_file() and not path.is_symlink() and info.st_size:
                    ready[path] = (info.st_size, info.st_mtime_ns, info.st_ino)
            except FileNotFoundError:
                continue
        return ready

    def toggle_watch(self):
        if self.watch_timer.isActive():
            self.stop_watch()
            return
        try:
            path_text = self.watch_folder.text().strip()
            self.watch_path = Path(path_text).expanduser().resolve()
            if not path_text or not self.watch_path.is_dir():
                raise ValueError("Choose an existing download folder.")
            self.check_watch_output()
            snapshot = self.watch_snapshot()
        except (OSError, ValueError, RuntimeError) as error:
            self.watch_status.setText(str(error))
            return
        self.watch_seen.clear()
        self.watch_handled = {} if self.include_existing.isChecked() else snapshot
        self.settings.setValue("watch_folder", str(self.watch_path))
        self.settings.setValue("watch_delay", self.watch_delay.value())
        self.watch_controls.setEnabled(False)
        self.watch_button.setText("Stop Watching")
        self.watch_status.setText("Watching for downloads…")
        self.watch_timer.start()
        self.poll_watch()

    def stop_watch(self, message="Watch folder is off."):
        self.watch_timer.stop()
        self.watch_controls.setEnabled(True)
        self.watch_button.setText("Start Watching")
        self.watch_status.setText(message)

    def check_watch_output(self):
        folder, *_ = self.encoding_options()
        if folder == self.watch_path:
            raise ValueError("Use a different output folder to avoid converting your own outputs.")

    def poll_watch(self):
        try:
            self.check_watch_output()
            snapshot = self.watch_snapshot()
        except (OSError, ValueError, RuntimeError) as error:
            self.stop_watch(str(error))
            return
        now = time.monotonic()
        self.watch_seen = {
            path: (fingerprint, self.watch_seen[path][1]
                   if path in self.watch_seen and self.watch_seen[path][0] == fingerprint else now)
            for path, fingerprint in snapshot.items()
        }
        if self.encoding_thread is not None:
            return
        candidates = [path for path, (fingerprint, since) in self.watch_seen.items()
                      if now - since >= self.watch_delay.value()
                      and self.watch_handled.get(path) != fingerprint]
        if not candidates:
            return
        first = self.table_widget.rowCount()
        self.add_files(candidates, allow_repeat=True)
        last = self.table_widget.rowCount()
        queued = [Path(self.table_widget.item(row, 0).data(Qt.UserRole)) for row in range(first, last)]
        if queued and self.start_batch(range(first, last), watched=True):
            self.watch_handled.update({path: snapshot[path] for path in queued})
            self.watch_status.setText(f"Converting {len(queued)} watched video(s).")
        else:
            self.table_widget.setRowCount(first)
            self.update_queue_controls()

    def init_tools_tab(self):
        layout = QVBoxLayout(self.tools_tab)
        layout.setContentsMargins(0, 12, 0, 0)
        self.ffmpeg_info = QLabel()
        self.ffmpeg_info.setTextFormat(Qt.PlainText)
        self.ffmpeg_info.setWordWrap(True)
        layout.addWidget(self.ffmpeg_info)
        actions = QHBoxLayout()
        browse = QPushButton("Use FFmpeg Folder…")
        browse.clicked.connect(self.choose_ffmpeg_folder)
        automatic = QPushButton("Use Automatic Detection")
        automatic.clicked.connect(self.reset_ffmpeg_folder)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_ffmpeg)
        downloads = QPushButton("FFmpeg Downloads")
        downloads.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://ffmpeg.org/download.html")))
        for button in (browse, automatic, refresh, downloads):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.install_button = QPushButton("Install FFmpeg with WinGet")
        self.install_button.setVisible(os.name == "nt")
        self.install_button.clicked.connect(self.install_ffmpeg)
        layout.addWidget(self.install_button)
        self.install_log = QPlainTextEdit()
        self.install_log.setReadOnly(True)
        self.install_log.setMaximumBlockCount(1000)
        self.install_log.setPlaceholderText("Installation output appears here.")
        layout.addWidget(self.install_log, 1)
        self.refresh_ffmpeg()

    def ffmpeg_tool(self, name):
        return find_tool(name, self.settings.value("ffmpeg_folder", ""))

    def refresh_ffmpeg(self):
        ffmpeg = self.ffmpeg_tool("ffmpeg")
        ffprobe = self.ffmpeg_tool("ffprobe")
        self.ffmpeg_info.setText(f"FFmpeg   {ffmpeg or 'Missing'}\nFFprobe   {ffprobe or 'Missing'}")

    def choose_ffmpeg_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder Containing FFmpeg")
        if folder:
            if not find_tool("ffmpeg", folder):
                QMessageBox.warning(self, "FFmpeg Setup", "Choose the folder containing the FFmpeg executable, usually bin.")
                return
            self.settings.setValue("ffmpeg_folder", folder)
            self.refresh_ffmpeg()

    def reset_ffmpeg_folder(self):
        self.settings.remove("ffmpeg_folder")
        self.refresh_ffmpeg()

    def install_ffmpeg(self):
        if self.winget is not None or os.name != "nt":
            return
        winget = shutil.which("winget")
        if not winget:
            self.install_log.appendPlainText("WinGet is unavailable. Use FFmpeg Downloads and select the extracted bin folder.")
            return
        if QMessageBox.question(
            self, "Install FFmpeg",
            "Install the Gyan.FFmpeg package from the WinGet community source? "
            "This accepts the source and package agreements.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        self.install_log.clear()
        self.install_button.setEnabled(False)
        process = QProcess(self)
        self.winget = process
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self.read_install_log)
        process.finished.connect(self.finish_install)
        process.errorOccurred.connect(self.install_error)
        process.start(winget, ["install", "--id", "Gyan.FFmpeg", "--exact", "--source", "winget",
                               "--scope", "user", "--disable-interactivity", "--no-upgrade",
                               "--accept-source-agreements", "--accept-package-agreements"])

    def read_install_log(self):
        if self.winget is not None:
            output = bytes(self.winget.readAllStandardOutput()).decode("utf-8", errors="replace")
            self.install_log.insertPlainText(output)
            self.install_log.ensureCursorVisible()

    def install_error(self, error):
        if error == QProcess.FailedToStart:
            self.install_log.appendPlainText(self.winget.errorString())
            self.finish_install(-1)

    def finish_install(self, exit_code, *_):
        self.read_install_log()
        self.winget.deleteLater()
        self.winget = None
        self.install_button.setEnabled(True)
        if exit_code == 0:
            self.reset_ffmpeg_folder()
            if not self.ffmpeg_tool("ffmpeg"):
                self.install_log.appendPlainText("Reopen the converter or use FFmpeg Folder to select the installed bin folder.")
        else:
            self.refresh_ffmpeg()
            self.install_log.appendPlainText(f"WinGet exited with code {exit_code}. See the output above or use FFmpeg Downloads.")

    def encoding_options(self):
        folder_text = self.output_textbox.text().strip()
        folder = Path(folder_text).expanduser().resolve()
        if not folder_text or not folder.is_dir():
            raise ValueError("Select an existing output folder on the Encoder tab.")
        extension = self.format_combobox.currentText().strip().lstrip(".")
        if not re.fullmatch(r"[A-Za-z0-9]+", extension):
            raise ValueError("Enter a file extension such as mp4 or mkv.")
        command = self.custom_command_combobox.currentText()
        args, fixed_suffix = command_template(command)
        ffmpeg = self.ffmpeg_tool("ffmpeg")
        if not ffmpeg:
            raise ValueError("Use the FFmpeg Setup tab to install or locate FFmpeg.")
        workers = int(self.Simultaneous_Encodes_combobox.currentText())
        return folder, extension, command, args, fixed_suffix, ffmpeg, workers

    def encode_videos(self):
        self.start_batch(range(self.table_widget.rowCount()))

    def start_batch(self, rows, *, watched=False):
        if self.encoding_thread is not None:
            return False
        try:
            inputs = [Path(self.table_widget.item(row, 0).data(Qt.UserRole)).resolve()
                      for row in rows]
            if not inputs:
                raise ValueError("Select at least one input video.")
            if not all(path.is_file() for path in inputs):
                raise ValueError("One or more input files are missing.")
            folder, extension, command, args, fixed_suffix, ffmpeg, workers = self.encoding_options()
            outputs = output_paths(inputs, folder, fixed_suffix or f".{extension}")
            jobs = list(zip(rows, zip(inputs, outputs)))
        except (OSError, ValueError, RuntimeError) as error:
            if watched:
                self.watch_status.setText(str(error))
            else:
                QMessageBox.warning(self, "Cannot start encoding", str(error))
            return False

        self.settings.setValue("format", extension)
        self.settings.setValue("simultaneous_encodes", str(workers))
        self.settings.setValue("output_folder", str(folder))
        self.settings.setValue("custom_command", command)
        for row, (source, destination) in jobs:
            for col, label in enumerate(("--:--:--", "--", "--:--:--", "Queued"), start=1):
                self.table_widget.setItem(row, col, QTableWidgetItem(label))
            self.table_widget.item(row, 0).setToolTip(f"{source}\nOutput: {destination}")
            bar = QProgressBar()
            bar.setAlignment(Qt.AlignCenter)
            bar.setValue(0)
            self.table_widget.setCellWidget(row, 5, bar)

        self.status_bar.showMessage("Encoding videos…")
        thread = VideoEncoderThread(jobs, workers, ffmpeg, self.ffmpeg_tool("ffprobe"), args)
        self.encoding_thread = thread
        self.set_batch_running(True)
        thread.progress.connect(self.update_progress)
        thread.status.connect(self.update_status)
        thread.console_output_updated.connect(self.update_console_output)
        thread.summary.connect(self.show_batch_summary)
        thread.finished.connect(self.finish_batch)
        thread.finished.connect(thread.deleteLater)
        thread.start()
        return True

    def set_batch_running(self, running):
        for control in (self.input_button, self.output_button, self.output_textbox,
                        self.Simultaneous_Encodes_combobox, self.format_combobox,
                        self.custom_command_combobox, self.preset_combobox, self.open_action,
                        self.restore_commands_action, self.tab3):
            control.setEnabled(not running)
        self.tools_tab.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        self.update_queue_controls()

    @QtCore.pyqtSlot(int, float, float, float, int)
    def update_progress(self, row, elapsed, fps, remaining, percent):
        self.table_widget.item(row, 1).setText(clock(elapsed))
        self.table_widget.item(row, 2).setText(f"{fps:.1f}")
        self.table_widget.item(row, 3).setText(clock(remaining) if remaining >= 0 else "--:--:--")

        bar = self.table_widget.cellWidget(row, 5)
        if percent < 0:
            bar.setRange(0, 0)
        else:
            bar.setRange(0, 100)
            bar.setValue(percent)

    @QtCore.pyqtSlot(int, str)
    def update_status(self, row, status):
        self.table_widget.item(row, 4).setText(status)
        if status in {"Done", "Failed", "Canceled"}:
            bar = self.table_widget.cellWidget(row, 5)
            bar.setRange(0, 100)
            bar.setValue(100 if status == "Done" else 0)
            bar.setFormat("%p%" if status == "Done" else "—")
            self.table_widget.item(row, 3).setText("00:00:00" if status == "Done" else "--:--:--")

    @QtCore.pyqtSlot(str)
    def show_batch_summary(self, summary):
        self.status_bar.showMessage(summary)
        if self.watch_timer.isActive():
            self.watch_status.setText(f"Watching for downloads. Last batch: {summary}.")

    def cancel_encoding_thread(self):
        if self.watch_timer.isActive():
            self.stop_watch()
        if self.encoding_thread is not None:
            self.cancel_button.setEnabled(False)
            self.status_bar.showMessage("Canceling…")
            self.encoding_thread.cancel_encoding()

    @QtCore.pyqtSlot()
    def finish_batch(self):
        self.encoding_thread = None
        self.set_batch_running(False)
        if self.closing:
            self.close()

    def closeEvent(self, event):
        if self.winget is not None:
            self.status_bar.showMessage("Wait for FFmpeg setup to finish before closing.")
            event.ignore()
            return
        if self.encoding_thread is not None:
            event.ignore()
            self.closing = True
            self.cancel_encoding_thread()
        else:
            super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = VideoEncoder()
    window.show()
    sys.exit(app.exec_())
