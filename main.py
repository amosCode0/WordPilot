from __future__ import annotations

import copy
import ctypes
import json
import sys
import threading
import time
from pathlib import Path

import keyboard
from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect, Qt, Signal, QObject
from PySide6.QtGui import QColor, QCursor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from wordpilot_engine import WordEngine

APP_NAME = "WordPilot"
CONFIG_DIR = Path.home() / ".wordpilot"
CONFIG_PATH = CONFIG_DIR / "settings.json"

DEFAULT_SETTINGS = {
    "language": "en",
    "max_suggestions": 5,
    "display_style": "Smart pills",
    "popup_position": "Below caret",
    "confirm_hotkey": "ctrl+shift+space",
    "pause_hotkey": "ctrl+shift+f12",
    "accent_color": "#5865f2",
    "panel_color": "#171923",
    "text_color": "#f3f4f6",
    "theme_name": "Indigo Minimal",
    "add_space": True,
    "prediction_enabled": False,
    "personal_words": [],
}
DEFAULT_CONFIG = {
    **DEFAULT_SETTINGS,
    "enabled": False,
    "active_profile": "Default",
    "profiles": {},
    "startup_enabled": False,
    "start_minimized": True,
}
PROFILE_FIELDS = tuple(DEFAULT_SETTINGS.keys())
THEMES = {
    "Indigo Minimal": {"accent_color": "#5865f2", "panel_color": "#171923", "text_color": "#f3f4f6"},
    "Crimson Night": {"accent_color": "#ff3b5c", "panel_color": "#171923", "text_color": "#f3f4f6"},
    "Ocean Blue": {"accent_color": "#36a8ff", "panel_color": "#101c2b", "text_color": "#eaf5ff"},
    "Violet Pulse": {"accent_color": "#b78aff", "panel_color": "#1c1730", "text_color": "#f5efff"},
    "Mint Glow": {"accent_color": "#40d6a0", "panel_color": "#10251f", "text_color": "#eafff5"},
    "Custom": {},
}


def profile_snapshot(config: dict) -> dict:
    return {key: copy.deepcopy(config.get(key, DEFAULT_SETTINGS[key])) for key in PROFILE_FIELDS}


def load_config() -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config = copy.deepcopy(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                config.update(saved)
        except (OSError, json.JSONDecodeError):
            pass

    profiles = config.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        # Migrate the original single-settings MVP into a Default profile.
        profiles = {"Default": profile_snapshot(config)}
    else:
        profiles = {str(name): values for name, values in profiles.items() if isinstance(values, dict)}
        if not profiles:
            profiles = {"Default": profile_snapshot(config)}
    config["profiles"] = profiles

    active = str(config.get("active_profile", "Default"))
    if active not in profiles:
        active = next(iter(profiles))
    config["active_profile"] = active
    config.update(DEFAULT_SETTINGS)
    config.update(profiles[active])
    config["enabled"] = bool(config.get("enabled", False))
    return config


def save_config(config: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    profiles = config.setdefault("profiles", {})
    active = str(config.get("active_profile", "Default"))
    profiles[active] = profile_snapshot(config)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def set_windows_startup(enabled: bool, start_minimized: bool = True) -> None:
    """Create/remove the current-user Run entry. No admin rights required."""
    if sys.platform != "win32":
        return
    import winreg

    app_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    value_name = "WordPilot"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, app_key, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            if getattr(sys, "frozen", False):
                command = f'"{sys.executable}"'
            else:
                pythonw = Path(sys.executable).with_name("pythonw.exe")
                launcher = pythonw if pythonw.exists() else Path(sys.executable)
                command = f'"{launcher}" "{Path(__file__).resolve()}"'
            if start_minimized:
                command += " --background"
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass


def make_app_icon() -> QIcon:
    """Simple original WordPilot mark, generated at runtime."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    from PySide6.QtGui import QPainter, QPen
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#5865f2"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(3, 3, 58, 58, 18, 18)
    painter.setPen(QPen(QColor("#ffffff"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawLine(18, 20, 18, 44)
    painter.drawLine(18, 20, 32, 35)
    painter.drawLine(32, 35, 46, 20)
    painter.drawLine(46, 20, 46, 44)
    painter.end()
    return QIcon(pixmap)


class UiBridge(QObject):
    suggestions_changed = Signal(list, str, str)
    enabled_changed = Signal(bool)
    error = Signal(str)


def get_caret_position() -> QPoint:
    """Return the active Windows caret position, falling back to the mouse."""
    if sys.platform != "win32":
        return QCursor.pos() + QPoint(14, 18)
    try:
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

        class GUITHREADINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", RECT),
            ]

        user32 = ctypes.windll.user32
        foreground = user32.GetForegroundWindow()
        if not foreground:
            return QCursor.pos() + QPoint(14, 18)
        thread_id = user32.GetWindowThreadProcessId(foreground, None)
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not user32.GetGUIThreadInfo(thread_id, ctypes.byref(info)):
            return QCursor.pos() + QPoint(14, 18)
        caret_hwnd = info.hwndCaret or info.hwndFocus
        if not caret_hwnd:
            return QCursor.pos() + QPoint(14, 18)
        point = POINT(info.rcCaret.left, info.rcCaret.bottom + 5)
        if not user32.ClientToScreen(caret_hwnd, ctypes.byref(point)):
            return QCursor.pos() + QPoint(14, 18)
        return QPoint(point.x + 8, point.y + 3)
    except Exception:
        return QCursor.pos() + QPoint(14, 18)


class SuggestionButton(QPushButton):
    hovered = Signal(str)

    def __init__(self, value: str, parent: QWidget | None = None) -> None:
        super().__init__(value, parent)
        self._value = value
        self.setMouseTracking(True)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override name
        self.hovered.emit(self._value)
        super().enterEvent(event)


class SuggestionOverlay(QWidget):
    accepted = Signal(str)

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(2, 2, 2, 2)
        self._panel = QFrame()
        self._panel_layout = QVBoxLayout(self._panel)
        self._panel_layout.setContentsMargins(12, 9, 12, 10)
        self._panel_layout.setSpacing(8)

        self._suggestions_layout = QHBoxLayout()
        self._suggestions_layout.setSpacing(6)
        self._panel_layout.addLayout(self._suggestions_layout)
        self._outer.addWidget(self._panel)

        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._animation: QParallelAnimationGroup | None = None
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        self.hide()

    def _clear(self) -> None:
        while self._suggestions_layout.count():
            item = self._suggestions_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def show_words(self, words: list[str], prefix: str, mode: str, config: dict) -> None:
        self._config = copy.deepcopy(config)
        self._clear()
        if not words:
            self.hide()
            return

        accent = self._config.get("accent_color", "#ff3b5c")
        panel = self._config.get("panel_color", "#171923")
        text = self._config.get("text_color", "#f3f4f6")
        style = self._config.get("display_style", "Smart pills")
        vertical = style == "Vertical cards"
        if vertical:
            self._suggestions_layout.setDirection(QBoxLayout.Direction.TopToBottom)
        else:
            self._suggestions_layout.setDirection(QBoxLayout.Direction.LeftToRight)

        for index, value in enumerate(words):
            button = SuggestionButton(value)
            button._value = value
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setMinimumHeight(35)
            if style == "Inline placeholder":
                button.setStyleSheet(
                    f"QPushButton {{ color:{accent}; background:transparent; border:0; border-radius:7px; padding:6px 8px; font-size:11px; font-weight:700; }}"
                    f"QPushButton:hover {{ color:{text}; background:{panel}; }}"
                )
            else:
                button.setStyleSheet(
                    f"QPushButton {{ color:{text}; background:{panel}; border:1px solid #34394a; border-bottom:2px solid {accent}; border-radius:10px; padding:8px 11px; font-size:10px; font-weight:700; }}"
                    f"QPushButton:hover {{ color:white; background:{accent}; border:1px solid {accent}; }}"
                )
            button.clicked.connect(lambda checked=False, chosen=value: self.accepted.emit(chosen))
            self._suggestions_layout.addWidget(button)

        self._panel.setStyleSheet(
            f"QFrame {{ background:{panel}; border:1px solid {accent}; border-radius:14px; }}"
        )
        self.adjustSize()
        position_mode = self._config.get("popup_position", "Below caret")
        if position_mode == "Mouse cursor":
            target = QCursor.pos() + QPoint(16, 18)
        else:
            target = get_caret_position()
            if position_mode == "Above caret":
                target.setY(target.y() - self.height() - 12)
        final_geometry = QRect(target, self.sizeHint())
        already_visible = self.isVisible()
        if self._animation is not None:
            self._animation.stop()
        if already_visible:
            self.setGeometry(final_geometry)
            self._opacity.setOpacity(1.0)
        else:
            start_geometry = QRect(final_geometry.x(), final_geometry.y() + 8, final_geometry.width(), final_geometry.height())
            self.setGeometry(start_geometry)
            self._opacity.setOpacity(0.0)
            self.show()
            self.raise_()
            group = QParallelAnimationGroup(self)
            fade = QPropertyAnimation(self._opacity, b"opacity")
            fade.setDuration(170)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            move = QPropertyAnimation(self, b"geometry")
            move.setDuration(170)
            move.setStartValue(start_geometry)
            move.setEndValue(final_geometry)
            move.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(fade)
            group.addAnimation(move)
            self._animation = group
            group.start()
        self.raise_()



class KeyboardWatcher:
    """Global keyboard observer. It keeps short context in memory only."""

    MODIFIERS = {
        "shift", "left shift", "right shift", "ctrl", "left ctrl", "right ctrl",
        "alt", "left alt", "right alt", "windows", "left windows", "right windows",
    }
    SEPARATORS = {"space", "enter", "tab", "esc", "escape"}
    PUNCTUATION = {".", ",", ";", ":", "!", "?", "(", ")", "[", "]", "{", "}", "/", "\\"}

    def __init__(self, bridge: UiBridge, config: dict, engine: WordEngine) -> None:
        self.bridge = bridge
        self.config = config
        self.engine = engine
        self.buffer = ""
        self.context: list[str] = []
        self.enabled = bool(config.get("enabled", False))
        self._lock = threading.RLock()
        self._ignore_events_until = 0.0
        self._hook = None
        self._confirm_handle = None
        self._pause_handle = None
        self._last_words: list[str] = []
        self._last_prefix = ""
        self._last_mode = "completion"
        self._last_window = None

    def start(self) -> None:
        self._hook = keyboard.hook(self._on_key_event, suppress=False)
        self._register_hotkeys()
        self.bridge.enabled_changed.emit(self.enabled)

    def _register_hotkeys(self) -> None:
        self._remove_hotkeys()
        try:
            self._confirm_handle = keyboard.add_hotkey(
                self.config.get("confirm_hotkey", DEFAULT_SETTINGS["confirm_hotkey"]),
                self.accept_first, suppress=True, trigger_on_release=False,
            )
            self._pause_handle = keyboard.add_hotkey(
                self.config.get("pause_hotkey", DEFAULT_SETTINGS["pause_hotkey"]),
                self.toggle_enabled, suppress=True, trigger_on_release=False,
            )
        except Exception as exc:
            self.bridge.error.emit(f"Could not register a hotkey: {exc}")

    def _remove_hotkeys(self) -> None:
        for handle in (self._confirm_handle, self._pause_handle):
            if handle is not None:
                try:
                    keyboard.remove_hotkey(handle)
                except Exception:
                    pass
        self._confirm_handle = None
        self._pause_handle = None

    def update_config(self, config: dict) -> None:
        with self._lock:
            self.config = copy.deepcopy(config)
        self._register_hotkeys()
        self._reset_buffer()


    def set_enabled(self, value: bool) -> None:
        with self._lock:
            self.enabled = bool(value)
            self.config["enabled"] = self.enabled
            if not self.enabled:
                self.buffer = ""
                self.context = []
                self._last_words = []
                self._last_prefix = ""
        self.bridge.enabled_changed.emit(self.enabled)
        if not self.enabled:
            self.bridge.suggestions_changed.emit([], "", "completion")

    def toggle_enabled(self) -> None:
        self.set_enabled(not self.enabled)

    def _on_key_event(self, event) -> None:
        if event.event_type != "down" or time.monotonic() < self._ignore_events_until or not self.enabled:
            return
        name = str(event.name).lower()
        if sys.platform == "win32":
            foreground = ctypes.windll.user32.GetForegroundWindow()
            if self._last_window is not None and foreground != self._last_window:
                self._reset_buffer()
            self._last_window = foreground
        # The keyboard hook reports physical QWERTY key names on many Windows
        # layouts. Translate those keys when Greek is the selected language.
        if self.config.get("language") == "el" and len(name) == 1 and name.isascii() and name.isalpha():
            greek_layout = {
                "a": "α", "b": "β", "c": "ψ", "d": "δ", "e": "ε",
                "f": "φ", "g": "γ", "h": "η", "i": "ι", "j": "ξ",
                "k": "κ", "l": "λ", "m": "μ", "n": "ν", "o": "ο",
                "p": "π", "q": ";", "r": "ρ", "s": "σ", "t": "τ",
                "u": "θ", "v": "ω", "w": "ς", "x": "χ", "y": "υ", "z": "ζ",
            }
            name = greek_layout.get(name, name)
        if name in self.MODIFIERS:
            return
        # Do not mix characters from a different layout into the current word.
        # This also resets stale context when the user switches keyboard language.
        if len(name) == 1 and name.isalpha():
            chosen = self.config.get("language", "en")
            greek = "\u0370" <= name <= "\u03ff" or "\u1f00" <= name <= "\u1fff"
            if (chosen == "en" and greek) or (chosen == "el" and not greek):
                self._reset_buffer()
                return

        confirm_trigger = str(self.config.get("confirm_hotkey", "ctrl+shift+space")).lower().split("+")[-1].strip()
        if name == confirm_trigger:
            return
        if keyboard.is_pressed("ctrl") or keyboard.is_pressed("alt") or keyboard.is_pressed("windows"):
            self._reset_buffer(keep_context=True)
            return

        with self._lock:
            if name == "backspace":
                if self.buffer:
                    self.buffer = self.buffer[:-1]
                    self._emit_completion_locked()
                elif self.context:
                    self.context.pop()
                    self._emit_next_locked()
                return

            if name in self.SEPARATORS:
                if self.buffer:
                    self.context.extend(self.buffer.lower().split())
                    self.context = self.context[-6:]
                    self.buffer = ""
                    if name == "enter":
                        self.context = []
                        self._clear_suggestions_locked()
                    elif self.config.get("prediction_enabled", True):
                        self._emit_next_locked()
                    else:
                        self._clear_suggestions_locked()
                elif name in {"enter", "esc", "escape"}:
                    self.context = []
                    self._clear_suggestions_locked()
                return

            if name in self.PUNCTUATION:
                if self.buffer:
                    self.context.extend(self.buffer.lower().split())
                    self.context = self.context[-6:]
                self.buffer = ""
                if name in {".", "!", "?"}:
                    self.context = []
                    self._clear_suggestions_locked()
                elif self.config.get("prediction_enabled", True):
                    self._emit_next_locked()
                else:
                    self._clear_suggestions_locked()
                return

            if len(name) == 1 and (name.isalpha() or name.isdigit() or name in {"'", "-"}):
                self.buffer = (self.buffer + name)[-40:]
                self._emit_completion_locked()

    def _clear_suggestions_locked(self) -> None:
        self._last_words = []
        self._last_prefix = ""
        self._last_mode = "completion"
        self.bridge.suggestions_changed.emit([], "", "completion")

    def _reset_buffer(self, keep_context: bool = False) -> None:
        with self._lock:
            self.buffer = ""
            if not keep_context:
                self.context = []
            self._clear_suggestions_locked()

    def _emit_current(self) -> None:
        with self._lock:
            if self.buffer:
                self._emit_completion_locked()
            elif self.context and self.config.get("prediction_enabled", True):
                self._emit_next_locked()

    def _emit_completion_locked(self) -> None:
        prefix = self.buffer
        words = self.engine.suggestions(
            prefix, self.config.get("language", "en"),
            int(self.config.get("max_suggestions", 5)), self.config.get("personal_words", []),
        ) if len(prefix) >= 1 else []
        self._last_prefix = prefix
        self._last_words = words
        self._last_mode = "completion"
        self.bridge.suggestions_changed.emit(words, prefix, "completion")

    def _emit_next_locked(self) -> None:
        if not self.config.get("prediction_enabled", True) or not self.context:
            self._clear_suggestions_locked()
            return
        words = self.engine.next_predictions(
            self.context, self.config.get("language", "en"),
            int(self.config.get("max_suggestions", 5)), self.config.get("personal_words", []),
        )
        self._last_prefix = ""
        self._last_words = words
        self._last_mode = "next"
        self.bridge.suggestions_changed.emit(words, "", "next")

    def _insert_suggestion(self, value: str) -> None:
        with self._lock:
            prefix = self.buffer
            mode = self._last_mode
            if prefix:
                if not value.lower().startswith(prefix.lower()):
                    return
                suffix = value[len(prefix):]
                if not suffix:
                    return
                # Preserve the casing already typed. All-caps input makes the suffix all-caps.
                if prefix.isupper():
                    suffix = suffix.upper()
                insertion = suffix
                self.context.extend(value.lower().split())
            else:
                insertion = value
                self.context.extend(value.lower().split())
            self.context = self.context[-6:]
            add_space = bool(self.config.get("add_space", True))
            self.buffer = ""
            self._last_words = []
            self._last_prefix = ""
            self._last_mode = "completion"
            self._ignore_events_until = time.monotonic() + 0.8
        try:
            keyboard.write(insertion + (" " if add_space else ""), delay=0)
        except Exception as exc:
            self.bridge.error.emit(f"Could not insert the suggestion: {exc}")
        self.bridge.suggestions_changed.emit([], "", mode)

    def accept_first(self) -> None:
        with self._lock:
            chosen = self._last_words[0] if self._last_words else None
        if chosen:
            self._insert_suggestion(chosen)

    def accept_word(self, word: str) -> None:
        self._insert_suggestion(word)

    def stop(self) -> None:
        self.enabled = False
        self._remove_hotkeys()
        if self._hook is not None:
            try:
                keyboard.unhook(self._hook)
            except Exception:
                pass
            self._hook = None


class MainWindow(QMainWindow):
    def __init__(self, config: dict, watcher: KeyboardWatcher, bridge: UiBridge, overlay: SuggestionOverlay):
        super().__init__()
        self.config = config
        self.watcher = watcher
        self.bridge = bridge
        self.overlay = overlay
        self.setWindowTitle("WordPilot — Smart Writing Assistant")
        self.setMinimumSize(900, 650)
        self.resize(1080, 760)
        self.setWindowIcon(self._make_icon())
        self._build_ui()
        self._apply_styles()
        self.bridge.suggestions_changed.connect(self._on_suggestions)
        self.bridge.enabled_changed.connect(self._on_enabled_changed)
        self.bridge.error.connect(self._show_error)
        self._load_controls()
        self._create_tray()
        self._on_enabled_changed(self.watcher.enabled)

    def _make_icon(self) -> QIcon:
        return make_app_icon()

    def _build_ui(self) -> None:
        shell = QWidget()
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 22, 18, 18)
        side.setSpacing(9)

        brand_row = QHBoxLayout()
        mark = QLabel("W")
        mark.setObjectName("brandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(38, 38)
        brand_copy = QVBoxLayout()
        brand_name = QLabel("wordpilot")
        brand_name.setObjectName("brandName")
        brand_sub = QLabel("WRITING, IN FLOW")
        brand_sub.setObjectName("eyebrow")
        brand_copy.addWidget(brand_name)
        brand_copy.addWidget(brand_sub)
        brand_row.addWidget(mark)
        brand_row.addLayout(brand_copy)
        brand_row.addStretch(1)
        side.addLayout(brand_row)
        side.addSpacing(28)

        nav_label = QLabel("WORKSPACE")
        nav_label.setObjectName("sectionLabel")
        side.addWidget(nav_label)
        self.nav_buttons = []
        self.stack = QStackedWidget()
        self.page_titles = ["Behavior", "Appearance", "Vocabulary", "Startup", "Settings"]
        self.pages = []

        self.pages.append(self._build_behavior_tab())
        self.pages.append(self._build_appearance_tab())
        self.pages.append(self._build_vocabulary_tab())
        self.pages.append(self._build_startup_tab())
        self.pages.append(self._build_profiles_page())

        nav_icons = ["⌘", "◐", "Aa", "↗", "⚙"]
        for index, (title, symbol) in enumerate(zip(self.page_titles, nav_icons)):
            button = QPushButton(f"{symbol}    {title}")
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self._navigate(i))
            side.addWidget(button)
            self.nav_buttons.append(button)
        side.addStretch(1)

        privacy_card = QFrame()
        privacy_card.setObjectName("sideNote")
        privacy_layout = QVBoxLayout(privacy_card)
        privacy_layout.setContentsMargins(12, 12, 12, 12)
        privacy_title = QLabel("PRIVATE BY DESIGN")
        privacy_title.setObjectName("sideNoteTitle")
        privacy_text = QLabel("Your typing stays on this device. No cloud account required.")
        privacy_text.setObjectName("sideNoteText")
        privacy_text.setWordWrap(True)
        privacy_layout.addWidget(privacy_title)
        privacy_layout.addWidget(privacy_text)
        side.addWidget(privacy_card)

        main = QWidget()
        main.setObjectName("mainArea")
        content = QVBoxLayout(main)
        content.setContentsMargins(34, 26, 34, 24)
        content.setSpacing(18)

        top = QHBoxLayout()
        title_col = QVBoxLayout()
        self.page_title = QLabel("Overview")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("A calmer, faster way to get your words out.")
        self.page_subtitle.setObjectName("muted")
        title_col.addWidget(self.page_title)
        title_col.addWidget(self.page_subtitle)
        top.addLayout(title_col)
        top.addStretch(1)
        self.status = QLabel("PAUSED")
        self.status.setObjectName("status")
        top.addWidget(self.status, 0, Qt.AlignmentFlag.AlignVCenter)
        content.addLayout(top)

        self.toggle_button = QPushButton("Enable suggestions")
        self.toggle_button.setObjectName("primaryButton")
        self.toggle_button.setMinimumHeight(48)
        self.toggle_button.clicked.connect(self._toggle)
        content.addWidget(self.toggle_button)

        for page in self.pages:
            self.stack.addWidget(page)
        content.addWidget(self.stack, 1)

        footer = QHBoxLayout()
        self.footer_note = QLabel("LOCAL PROCESSING  ·  YOUR WORDS STAY YOURS")
        self.footer_note.setObjectName("footerNote")
        self.save_button = QPushButton("Save changes")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save_settings)
        self.hide_button = QPushButton("Minimize to tray")
        self.hide_button.clicked.connect(self.hide)
        footer.addWidget(self.footer_note, 1)
        footer.addWidget(self.save_button)
        footer.addWidget(self.hide_button)
        content.addLayout(footer)

        shell_layout.addWidget(sidebar)
        shell_layout.addWidget(main, 1)
        self.setCentralWidget(shell)
        self._navigate(0)

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(16)

        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(24, 22, 24, 22)
        eyebrow = QLabel("YOUR PERSONAL WRITING ASSISTANT")
        eyebrow.setObjectName("accentEyebrow")
        headline = QLabel("Stay in your\nwriting flow.")
        headline.setObjectName("heroTitle")
        description = QLabel("WordPilot works quietly across your Windows apps, offering word completions and context-aware next-word ideas when you need them.")
        description.setObjectName("heroDescription")
        description.setWordWrap(True)
        hero_layout.addWidget(eyebrow)
        hero_layout.addWidget(headline)
        hero_layout.addWidget(description)
        layout.addWidget(hero)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        for title, value, detail in [
            ("LANGUAGES", "EN  /  EL", "English and Greek"),
            ("SUGGESTIONS", "1 — 8", "You choose the count"),
            ("PROCESSING", "ON DEVICE", "No typing sent to a server"),
        ]:
            card = QFrame()
            card.setObjectName("metricCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(15, 15, 15, 15)
            label = QLabel(title)
            label.setObjectName("sectionLabel")
            number = QLabel(value)
            number.setObjectName("metricValue")
            note = QLabel(detail)
            note.setObjectName("mutedSmall")
            card_layout.addWidget(label)
            card_layout.addWidget(number)
            card_layout.addWidget(note)
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        tips = QFrame()
        tips.setObjectName("plainCard")
        tips_layout = QVBoxLayout(tips)
        tips_layout.setContentsMargins(18, 16, 18, 16)
        tips_title = QLabel("QUICK START")
        tips_title.setObjectName("sectionLabel")
        tips_body = QLabel("1. Enable suggestions above.     2. Start typing in any supported app.     3. Click a suggestion or use your confirmation shortcut.")
        tips_body.setObjectName("bodyText")
        tips_body.setWordWrap(True)
        tips_layout.addWidget(tips_title)
        tips_layout.addWidget(tips_body)
        layout.addWidget(tips)
        layout.addStretch(1)
        return page

    def _build_profiles_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        card = QFrame()
        card.setObjectName("plainCard")
        form = QVBoxLayout(card)
        form.setContentsMargins(20, 20, 20, 20)
        title = QLabel("Profiles")
        title.setObjectName("cardTitle")
        description = QLabel("Save separate setups for language, shortcuts, appearance and personal vocabulary.")
        description.setObjectName("muted")
        description.setWordWrap(True)
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(220)
        self.profile_combo.currentTextChanged.connect(self._activate_profile)
        self.profile_combo.setToolTip("Switch between saved personal setups")
        actions = QHBoxLayout()
        self.save_profile_button = QPushButton("Save profile")
        self.save_profile_button.clicked.connect(self._save_settings)
        self.new_profile_button = QPushButton("＋ New profile")
        self.new_profile_button.clicked.connect(self._new_profile)
        self.delete_profile_button = QPushButton("Delete profile")
        self.delete_profile_button.clicked.connect(self._delete_profile)
        actions.addWidget(self.save_profile_button)
        actions.addWidget(self.new_profile_button)
        actions.addWidget(self.delete_profile_button)
        form.addWidget(title)
        form.addWidget(description)
        form.addSpacing(10)
        form.addWidget(QLabel("Active profile"))
        form.addWidget(self.profile_combo)
        form.addLayout(actions)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_startup_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        card = QFrame()
        card.setObjectName("plainCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        title = QLabel("Choose how WordPilot starts")
        title.setObjectName("cardTitle")
        description = QLabel("You can always open WordPilot manually from its desktop or Start Menu shortcut. Optionally, let it start automatically when you sign in to Windows.")
        description.setObjectName("bodyText")
        description.setWordWrap(True)
        self.startup_check = QCheckBox("Launch WordPilot when I sign in to Windows")
        self.startup_check.setObjectName("settingCheck")
        self.start_minimized_check = QCheckBox("Start quietly in the system tray")
        self.start_minimized_check.setObjectName("settingCheck")
        hint = QLabel("These options apply to this Windows user account only. You can change them at any time.")
        hint.setObjectName("muted")
        card_layout.addWidget(title)
        card_layout.addWidget(description)
        card_layout.addSpacing(12)
        card_layout.addWidget(self.startup_check)
        card_layout.addWidget(self.start_minimized_check)
        card_layout.addSpacing(8)
        card_layout.addWidget(hint)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _navigate(self, index: int) -> None:
        if not hasattr(self, "stack"):
            return
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)
        self.page_title.setText(self.page_titles[index])
        subtitles = [
            "Tune how WordPilot understands and completes your typing.",
            "Make suggestions feel like your own workspace.",
            "Teach WordPilot the words you use every day.",
            "Choose whether WordPilot starts with Windows or only when you open it.",
            "Manage your saved profiles in one place.",
        ]
        self.page_subtitle.setText(subtitles[index])

    def _build_behavior_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 16, 14, 14)
        form = QFormLayout()
        form.setVerticalSpacing(13)
        self.language_combo = QComboBox()
        self.language_combo.addItem("English", "en")
        self.language_combo.addItem("Greek", "el")
        form.addRow("Prediction language", self.language_combo)

        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 8)
        form.addRow("Suggestions on screen", self.count_spin)

        self.style_combo = QComboBox()
        self.style_combo.addItems(["Smart pills", "Vertical cards", "Inline placeholder"])
        form.addRow("Floating layout", self.style_combo)

        self.position_combo = QComboBox()
        self.position_combo.addItems(["Below caret", "Above caret", "Mouse cursor"])
        form.addRow("Popup position", self.position_combo)

        self.hotkey_combo = QComboBox()
        self.hotkey_combo.addItem("Ctrl + Shift + Space", "ctrl+shift+space")
        self.hotkey_combo.addItem("Ctrl + Space", "ctrl+space")
        self.hotkey_combo.addItem("Alt + Right", "alt+right")
        self.hotkey_combo.addItem("Ctrl + Alt + Space", "ctrl+alt+space")
        self.hotkey_combo.addItem("Tab (captures Tab key)", "tab")
        form.addRow("Accept suggestion", self.hotkey_combo)

        self.pause_hotkey_combo = QComboBox()
        self.pause_hotkey_combo.addItem("Ctrl + Shift + F12", "ctrl+shift+f12")
        self.pause_hotkey_combo.addItem("Ctrl + Alt + F12", "ctrl+alt+f12")
        self.pause_hotkey_combo.addItem("Ctrl + Shift + F11", "ctrl+shift+f11")
        form.addRow("Emergency pause", self.pause_hotkey_combo)
        layout.addLayout(form)

        self.prediction_check = QCheckBox("Predict the next word and short phrases from context")
        self.add_space_check = QCheckBox("Add a space after accepting a suggestion")
        layout.addWidget(self.prediction_check)
        layout.addWidget(self.add_space_check)
        layout.addStretch(1)
        return page

    def _build_appearance_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 16, 14, 14)
        form = QFormLayout()
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES.keys()))
        form.addRow("Theme preset", self.theme_combo)
        layout.addLayout(form)
        apply_theme = QPushButton("Apply selected theme")
        apply_theme.clicked.connect(self._apply_theme)
        layout.addWidget(apply_theme)

        colors = QHBoxLayout()
        self.accent_button = QPushButton("Accent color")
        self.panel_button = QPushButton("Panel color")
        self.text_button = QPushButton("Text color")
        self.accent_button.clicked.connect(lambda: self._choose_color("accent_color"))
        self.panel_button.clicked.connect(lambda: self._choose_color("panel_color"))
        self.text_button.clicked.connect(lambda: self._choose_color("text_color"))
        colors.addWidget(self.accent_button)
        colors.addWidget(self.panel_button)
        colors.addWidget(self.text_button)
        layout.addLayout(colors)
        hint = QLabel("Each profile stores its own theme colors, layout, language and shortcuts.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_vocabulary_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 16, 14, 14)
        self.personal_word = QLineEdit()
        self.personal_word.setPlaceholderText("Add a personal word, e.g. WordPilot")
        add_word = QPushButton("Add to personal dictionary")
        add_word.clicked.connect(self._add_personal_word)
        layout.addWidget(self.personal_word)
        layout.addWidget(add_word)
        self.personal_count = QLabel("Personal words: 0")
        self.personal_count.setObjectName("muted")
        layout.addWidget(self.personal_count)
        tip = QLabel("Personal words are stored inside the selected profile and are used to prioritize your own names and terms.")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        layout.addStretch(1)
        return page

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            "QMainWindow { background:#101116; }"
            "QWidget { color:#ececf1; font-family:'Segoe UI'; font-size:10pt; }"
            "QWidget#mainArea { background:#101116; }"
            "QFrame#sidebar { background:#15161d; border-right:1px solid #252630; }"
            "QLabel#brandMark { background:#5865f2; color:white; border-radius:12px; font-size:20pt; font-weight:900; }"
            "QLabel#brandName { color:#f6f6fa; font-size:16pt; font-weight:800; letter-spacing:-0.5px; }"
            "QLabel#eyebrow, QLabel#sectionLabel { color:#858795; font-size:8pt; font-weight:800; letter-spacing:1.2px; }"
            "QPushButton#navButton { text-align:left; background:transparent; color:#a5a6b1; border:0; border-radius:9px; padding:11px 12px; font-weight:600; }"
            "QPushButton#navButton:hover { background:#20212a; color:#f4f4f8; }"
            "QPushButton#navButton:checked { background:#25283b; color:#aeb5ff; border:1px solid #363b5d; }"
            "QFrame#sideNote { background:#1b1d27; border:1px solid #2b2d3a; border-radius:12px; }"
            "QLabel#sideNoteTitle { color:#aeb5ff; font-size:8pt; font-weight:800; letter-spacing:0.8px; }"
            "QLabel#sideNoteText, QLabel#muted { color:#9294a1; font-size:9pt; }"
            "QLabel#mutedSmall { color:#9294a1; font-size:8.5pt; }"
            "QLabel#pageTitle { color:#f6f6fa; font-size:22pt; font-weight:750; letter-spacing:-0.5px; }"
            "QLabel#status { color:#f0c979; background:#28251c; border:1px solid #51462b; border-radius:12px; padding:8px 13px; font-size:8pt; font-weight:800; letter-spacing:0.8px; }"
            "QLabel#warning { color:#b7b8c2; background:#1b1c24; border:1px solid #30313d; border-radius:10px; padding:10px; font-size:8.5pt; }"
            "QFrame#profileCard, QFrame#plainCard, QFrame#metricCard { background:#171820; border:1px solid #292a35; border-radius:13px; }"
            "QFrame#heroCard { background:#1b1d2b; border:1px solid #30334b; border-radius:17px; }"
            "QLabel#accentEyebrow { color:#aeb5ff; font-size:8pt; font-weight:800; letter-spacing:1.3px; }"
            "QLabel#heroTitle { color:#f8f8fc; font-size:28pt; font-weight:800; letter-spacing:-1px; }"
            "QLabel#heroDescription, QLabel#bodyText { color:#b6b7c2; font-size:10pt; line-height:1.4; }"
            "QLabel#metricValue { color:#f2f2f7; font-size:16pt; font-weight:800; }"
            "QLabel#cardTitle { color:#f2f2f7; font-size:15pt; font-weight:750; }"
            "QLabel#footerNote { color:#70727f; font-size:8pt; font-weight:700; letter-spacing:0.8px; }"
            "QComboBox, QSpinBox, QLineEdit { background:#1c1e28; border:1px solid #343642; border-radius:8px; padding:9px 10px; color:#f1f1f5; min-height:20px; selection-background-color:#5865f2; }"
            "QComboBox:focus, QSpinBox:focus, QLineEdit:focus { border:1px solid #7780ff; }"
            "QComboBox QAbstractItemView { background:#1c1e28; color:#f1f1f5; selection-background-color:#343b72; border:1px solid #3b3d4b; }"
            "QCheckBox { spacing:10px; color:#d5d6df; padding:8px 0; }"
            "QCheckBox::indicator { width:17px; height:17px; border-radius:5px; background:#242631; border:1px solid #4a4c5a; }"
            "QCheckBox::indicator:checked { background:#5865f2; border:1px solid #7882ff; }"
            "QPushButton { background:#20222d; color:#dedfe7; border:1px solid #353744; border-radius:8px; padding:9px 13px; font-weight:600; }"
            "QPushButton:hover { background:#292b38; border-color:#555a80; }"
            "QPushButton#primaryButton { background:#5865f2; color:white; border:1px solid #6975ff; border-radius:9px; padding:11px 16px; font-weight:750; }"
            "QPushButton#primaryButton:hover { background:#6874ff; }"
        )

    def _create_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        menu = QMenu()
        show_action = menu.addAction("Open WordPilot")
        show_action.triggered.connect(self.showNormal)
        toggle_action = menu.addAction("Enable / Pause")
        toggle_action.triggered.connect(self._toggle)
        menu.addSeparator()
        quit_action = menu.addAction("Exit")
        quit_action.triggered.connect(QApplication.instance().quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _load_controls(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(list(self.config.get("profiles", {"Default": {}}).keys()))
        self.profile_combo.setCurrentText(self.config.get("active_profile", "Default"))
        self.profile_combo.blockSignals(False)
        self._set_combo_data(self.language_combo, self.config.get("language", "en"))
        self.count_spin.setValue(max(1, min(8, int(self.config.get("max_suggestions", 5)))))
        self.style_combo.setCurrentText(self.config.get("display_style", "Smart pills"))
        self.position_combo.setCurrentText(self.config.get("popup_position", "Below caret"))
        self._set_combo_data(self.hotkey_combo, self.config.get("confirm_hotkey", DEFAULT_SETTINGS["confirm_hotkey"]))
        self._set_combo_data(self.pause_hotkey_combo, self.config.get("pause_hotkey", DEFAULT_SETTINGS["pause_hotkey"]))
        self.prediction_check.setChecked(bool(self.config.get("prediction_enabled", True)))
        self.add_space_check.setChecked(bool(self.config.get("add_space", True)))
        self.theme_combo.setCurrentText(self.config.get("theme_name", "Custom"))
        self.personal_count.setText(f"Personal words: {len(self.config.get('personal_words', []))}")
        self._refresh_color_buttons()
        self.startup_check.setChecked(bool(self.config.get("startup_enabled", False)))
        self.start_minimized_check.setChecked(bool(self.config.get("start_minimized", True)))

    def _collect_controls(self) -> None:
        self.config["language"] = self.language_combo.currentData()
        self.config["max_suggestions"] = self.count_spin.value()
        self.config["display_style"] = self.style_combo.currentText()
        self.config["popup_position"] = self.position_combo.currentText()
        self.config["confirm_hotkey"] = self.hotkey_combo.currentData()
        self.config["pause_hotkey"] = self.pause_hotkey_combo.currentData()
        self.config["prediction_enabled"] = self.prediction_check.isChecked()
        self.config["add_space"] = self.add_space_check.isChecked()
        self.config["theme_name"] = self.theme_combo.currentText()

    def _refresh_color_buttons(self) -> None:
        for button, key in ((self.accent_button, "accent_color"), (self.panel_button, "panel_color"), (self.text_button, "text_color")):
            color = self.config.get(key, "#ffffff")
            button.setStyleSheet(f"QPushButton {{ border:1px solid {color}; color:{color}; }}")

    def _choose_color(self, key: str) -> None:
        color = QColorDialog.getColor(QColor(self.config.get(key, "#ffffff")), self)
        if color.isValid():
            self.config[key] = color.name()
            self.theme_combo.setCurrentText("Custom")
            self._refresh_color_buttons()
            self._save_settings()

    def _apply_theme(self) -> None:
        theme = self.theme_combo.currentText()
        palette = THEMES.get(theme, {})
        if palette:
            self.config.update(palette)
            self._refresh_color_buttons()
            self._save_settings()

    def _add_personal_word(self) -> None:
        word = self.personal_word.text().strip()
        if not word or not any(char.isalpha() for char in word):
            return
        words = self.config.setdefault("personal_words", [])
        if word.casefold() not in {str(item).casefold() for item in words}:
            words.append(word)
        self.personal_word.clear()
        self.personal_count.setText(f"Personal words: {len(words)}")
        self._save_settings()

    def _save_settings(self) -> None:
        self._collect_controls()
        try:
            self.config["startup_enabled"] = self.startup_check.isChecked()
            self.config["start_minimized"] = self.start_minimized_check.isChecked()
            set_windows_startup(self.config["startup_enabled"], self.config["start_minimized"])
            save_config(self.config)
            self.watcher.update_config(self.config)
            self.statusBar().showMessage(f"Saved settings · profile: {self.config['active_profile']}", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "Save error", str(exc))

    def _activate_profile(self, name: str) -> None:
        if not name or name == self.config.get("active_profile") or name not in self.config.get("profiles", {}):
            return
        self._collect_controls()
        save_config(self.config)
        enabled = self.config.get("enabled", False)
        self.config.update(copy.deepcopy(self.config["profiles"][name]))
        self.config["active_profile"] = name
        self.config["enabled"] = enabled
        self._load_controls()
        self.watcher.update_config(self.config)
        save_config(self.config)
        self.statusBar().showMessage(f"Switched to profile: {name}", 2500)

    def _new_profile(self) -> None:
        self._collect_controls()
        save_config(self.config)
        name, accepted = QInputDialog.getText(self, "Create profile", "Profile name:")
        name = name.strip()
        if not accepted or not name:
            return
        if name in self.config["profiles"]:
            QMessageBox.information(self, "Profile exists", "Choose a different profile name.")
            return
        self.config["profiles"][name] = profile_snapshot(self.config)
        self.config["active_profile"] = name
        self._load_controls()
        self.watcher.update_config(self.config)
        save_config(self.config)
        self.statusBar().showMessage(f"Created profile: {name}", 2500)

    def _delete_profile(self) -> None:
        profiles = self.config.get("profiles", {})
        active = self.config.get("active_profile", "Default")
        if len(profiles) <= 1:
            QMessageBox.information(self, "Cannot delete", "WordPilot must keep at least one profile.")
            return
        answer = QMessageBox.question(self, "Delete profile", f"Delete profile '{active}'?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        profiles.pop(active, None)
        target = "Default" if "Default" in profiles else next(iter(profiles))
        self.config.update(copy.deepcopy(profiles[target]))
        self.config["active_profile"] = target
        self._load_controls()
        self.watcher.update_config(self.config)
        save_config(self.config)
        self.statusBar().showMessage(f"Deleted profile: {active}", 2500)

    def _toggle(self) -> None:
        self.watcher.set_enabled(not self.watcher.enabled)

    def _on_enabled_changed(self, enabled: bool) -> None:
        if enabled:
            self.status.setText("ACTIVE")
            self.status.setStyleSheet("color:#8ce5b5; background:#1b2b25; border:1px solid #315c49; border-radius:12px; padding:8px 13px; font-size:8pt; font-weight:800; letter-spacing:0.8px;")
            self.toggle_button.setText("Pause suggestions")
        else:
            self.status.setText("PAUSED")
            self.status.setStyleSheet("")
            self.toggle_button.setText("Enable suggestions")
            self.overlay.hide()
        self.config["enabled"] = enabled
        try:
            save_config(self.config)
        except OSError:
            pass

    def _on_suggestions(self, words: list[str], prefix: str, mode: str) -> None:
        if not self.watcher.enabled or not words or (mode == "completion" and prefix != self.watcher.buffer):
            self.overlay.hide()
            return
        self.overlay.show_words(words, prefix, mode, self.config)

    def _show_error(self, message: str) -> None:
        self.statusBar().showMessage(message, 7000)

    def closeEvent(self, event) -> None:
        self.tray.hide()
        QApplication.instance().quit()
        event.accept()


def main() -> int:
    if sys.platform != "win32":
        print("WordPilot currently targets Windows 10/11.")
        return 1
    # A second WordPilot process causes duplicate overlays and inconsistent pause.
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    single_instance_mutex = kernel32.CreateMutexW(None, 0, "Local\\WordPilot_One_Instance_30")
    already_running = kernel32.GetLastError() == 183
    if already_running:
        ctypes.windll.user32.MessageBoxW(None, "WordPilot is already running. Close it from the system tray first.", "WordPilot", 0x40)
        return 0
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    config = load_config()
    bridge = UiBridge()
    engine = WordEngine()
    overlay = SuggestionOverlay()
    watcher = KeyboardWatcher(bridge, config, engine)
    overlay.accepted.connect(watcher.accept_word)
    window = MainWindow(config, watcher, bridge, overlay)
    try:
        watcher.start()
    except Exception as exc:
        QMessageBox.critical(
            window, "Keyboard hook error",
            "WordPilot could not start its keyboard listener.\n\n"
            f"Details: {exc}\n\nTry closing other keyboard-hook utilities and launch WordPilot again.",
        )
        return 1
    if "--background" in sys.argv and bool(config.get("start_minimized", True)):
        window.hide()
    else:
        window.show()
    exit_code = app.exec()
    watcher.stop()
    overlay.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
