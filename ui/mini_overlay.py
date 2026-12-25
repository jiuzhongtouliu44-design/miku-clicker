"""Floating transparent Chibi Hatsune Miku mini status bar (non-focus-stealing)."""

from __future__ import annotations

import ctypes
import math
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.engine import ClickerMode, EngineState

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080

user32 = ctypes.WinDLL("user32", use_last_error=True)


class _StatusPill(QWidget):
    """Frosted mint-dark status capsule painted with crisp anti-aliased border & glow dot."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._accent = QColor("#5EEAD4")
        self._pulse = 0.0
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def set_accent(self, color_hex: str) -> None:
        self._accent = QColor(color_hex)
        self.update()

    def set_pulse(self, value: float) -> None:
        self._pulse = value
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)

        painter.fillPath(path, QColor(9, 25, 30, 212))

        border_color = QColor(self._accent)
        border_color.setAlpha(int(130 + 95 * self._pulse))
        painter.setPen(QPen(border_color, 1.5))
        painter.drawPath(path)

        # Status dot on the left
        dot_center_x = rect.left() + 14
        dot_center_y = rect.center().y()
        glow = QColor(self._accent)
        glow.setAlpha(int(55 + 75 * self._pulse))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPoint(dot_center_x, dot_center_y), 7, 7)

        painter.setBrush(self._accent)
        painter.drawEllipse(QPoint(dot_center_x, dot_center_y), 4, 4)


class ChibiMiniOverlay(QWidget):
    """Always-on-top transparent Chibi Miku mascot + mini status capsule."""

    toggle_requested = Signal()
    restore_requested = Signal()
    hide_requested = Signal()
    quit_requested = Signal()
    position_changed = Signal(int, int)

    def __init__(self, assets_dir: Path, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.assets_dir = assets_dir
        self._drag_offset: Optional[QPoint] = None
        self._anim_phase = 0.0
        self._state = EngineState.IDLE
        self._mode = ClickerMode.CLICK
        self._count = 0
        self._hotkey = "F6"

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        self._pix_idle = self._load_chibi("chibi_miku_idle.png")
        self._pix_active = self._load_chibi("chibi_miku_active.png") or self._pix_idle

        self._build_ui()

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(40)
        self._anim_timer.timeout.connect(self._tick_animation)
        self._anim_timer.start()

    def _load_chibi(self, filename: str) -> Optional[QPixmap]:
        path = self.assets_dir / filename
        if not path.exists():
            return None
        pix = QPixmap(str(path))
        if pix.isNull():
            return None
        return pix.scaledToHeight(86, Qt.SmoothTransformation)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(4, 6, 6, 4)
        root.setSpacing(0)

        # Chibi Miku sprite label (with gentle vertical bob room)
        self._avatar_container = QWidget(self)
        self._avatar_container.setFixedSize(84, 94)
        self._avatar_label = QLabel(self._avatar_container)
        self._avatar_label.setAlignment(Qt.AlignCenter)
        self._avatar_label.setGeometry(0, 6, 84, 86)
        if self._pix_idle:
            self._avatar_label.setPixmap(self._pix_idle)
        else:
            self._avatar_label.setText("🎵")
            self._avatar_label.setStyleSheet("font-size: 36px; color: #5EEAD4;")

        # Status pill next to Chibi Miku
        self._pill = _StatusPill(self)
        self._pill.setMinimumWidth(200)
        self._pill.setFixedHeight(54)

        pill_layout = QHBoxLayout(self._pill)
        pill_layout.setContentsMargins(26, 6, 10, 6)
        pill_layout.setSpacing(8)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        self._title_lbl = QLabel("待机中")
        self._title_lbl.setStyleSheet(
            "font-family: 'Microsoft YaHei UI'; font-size: 12px; font-weight: 800; color: #F0FDFA;"
        )
        self._sub_lbl = QLabel("左键连点 · F6")
        self._sub_lbl.setStyleSheet(
            "font-family: 'Microsoft YaHei UI'; font-size: 10px; color: rgba(204, 251, 241, 0.78);"
        )
        text_col.addWidget(self._title_lbl)
        text_col.addWidget(self._sub_lbl)
        pill_layout.addLayout(text_col, 1)

        btn_style = (
            "QPushButton { background: rgba(20, 62, 68, 0.75); border: 1px solid rgba(94, 234, 212, 0.35);"
            " border-radius: 11px; color: #CCFBF1; font-size: 11px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(45, 212, 191, 0.45); color: #FFFFFF; }"
        )
        self._btn_toggle = QPushButton("▶")
        self._btn_toggle.setFixedSize(22, 22)
        self._btn_toggle.setFocusPolicy(Qt.NoFocus)
        self._btn_toggle.setStyleSheet(btn_style)
        self._btn_toggle.setToolTip("启停当前模式")
        self._btn_toggle.clicked.connect(self.toggle_requested.emit)

        self._btn_open = QPushButton("↗")
        self._btn_open.setFixedSize(22, 22)
        self._btn_open.setFocusPolicy(Qt.NoFocus)
        self._btn_open.setStyleSheet(btn_style)
        self._btn_open.setToolTip("打开主界面")
        self._btn_open.clicked.connect(self.restore_requested.emit)

        pill_layout.addWidget(self._btn_toggle)
        pill_layout.addWidget(self._btn_open)

        root.addWidget(self._avatar_container, 0, Qt.AlignBottom)
        root.addWidget(self._pill, 0, Qt.AlignVCenter)
        self.adjustSize()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Apply Win32 WS_EX_NOACTIVATE so browser cloud games never lose focus
        try:
            hwnd = int(self.winId())
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd,
                GWL_EXSTYLE,
                ex_style | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            )
        except Exception:
            pass

    def update_status(
        self,
        state: EngineState,
        mode: ClickerMode,
        count: int,
        hotkey: str,
    ) -> None:
        self._state = state
        self._mode = mode
        self._count = count
        self._hotkey = hotkey

        mode_name = {
            ClickerMode.CLICK: "左键连点",
            ClickerMode.HOLD: "左键长按",
            ClickerMode.COMBO: "游戏连招",
        }.get(mode, "连点")

        if state == EngineState.RUNNING:
            accent = "#2DD4BF"
            if mode == ClickerMode.CLICK:
                self._title_lbl.setText(f"连点中 · {count}")
            elif mode == ClickerMode.HOLD:
                self._title_lbl.setText("左键长按锁定")
            else:
                self._title_lbl.setText(f"连招中 · {count}轮")
            self._btn_toggle.setText("■")
            if self._pix_active:
                self._avatar_label.setPixmap(self._pix_active)
        elif state == EngineState.PAUSED_FOCUS:
            accent = "#FBBF24"
            self._title_lbl.setText("已暂停 (切窗)")
            self._btn_toggle.setText("■")
            if self._pix_idle:
                self._avatar_label.setPixmap(self._pix_idle)
        elif state == EngineState.RECORDING:
            accent = "#FB7185"
            self._title_lbl.setText("正在录制连招…")
            self._btn_toggle.setText("■")
            if self._pix_active:
                self._avatar_label.setPixmap(self._pix_active)
        else:
            accent = "#94A3B8"
            self._title_lbl.setText("待机中")
            self._btn_toggle.setText("▶")
            if self._pix_idle:
                self._avatar_label.setPixmap(self._pix_idle)

        self._pill.set_accent(accent)
        self._sub_lbl.setText(f"{mode_name} · {hotkey} 启停")

    def _tick_animation(self) -> None:
        if self._state == EngineState.RUNNING:
            self._anim_phase += 0.24
            bob = int(round(-math.sin(self._anim_phase) * 4.0))
            self._avatar_label.move(0, 5 + bob)
            self._pill.set_pulse(0.5 + 0.5 * math.sin(self._anim_phase))
        elif self._state == EngineState.RECORDING:
            self._anim_phase += 0.30
            self._avatar_label.move(0, 6)
            self._pill.set_pulse(0.5 + 0.5 * math.sin(self._anim_phase))
        else:
            self._anim_phase += 0.08
            bob = int(round(-math.sin(self._anim_phase) * 1.5))
            self._avatar_label.move(0, 6 + bob)
            self._pill.set_pulse(0.15)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            pos = self.pos()
            self.position_changed.emit(pos.x(), pos.y())
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.restore_requested.emit()
            event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #0B1F24; color: #ECFEFF; border: 1px solid #2DD4BF; border-radius: 8px; padding: 4px; }"
            "QMenu::item { padding: 5px 14px; border-radius: 4px; }"
            "QMenu::item:selected { background: rgba(45, 212, 191, 0.35); }"
        )
        act_open = QAction("打开主界面", self)
        act_toggle = QAction("开始 / 停止", self)
        act_hide = QAction("隐藏悬浮条", self)
        act_quit = QAction("退出程序", self)
        act_open.triggered.connect(self.restore_requested.emit)
        act_toggle.triggered.connect(self.toggle_requested.emit)
        act_hide.triggered.connect(self.hide_requested.emit)
        act_quit.triggered.connect(self.quit_requested.emit)
        menu.addAction(act_open)
        menu.addAction(act_toggle)
        menu.addSeparator()
        menu.addAction(act_hide)
        menu.addAction(act_quit)
        menu.exec(event.globalPos())
