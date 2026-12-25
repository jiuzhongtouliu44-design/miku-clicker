"""Main portrait window with full-bleed Miku wallpaper and frosted glass controls."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.engine import ClickerEngine, ClickerMode, EngineState
from core.storage import (
    AppConfig,
    ComboPreset,
    ComboStep,
    ConfigStore,
    new_combo_preset,
)
from core.win32_input import is_admin, relaunch_as_admin
from core.window_tracker import (
    WindowBinding,
    WindowInfo,
    get_window_at_cursor,
    list_visible_windows,
)
from .mini_overlay import ChibiMiniOverlay
from .styles import build_stylesheet


class _CrosshairPickerButton(QPushButton):
    """Press and drag onto any browser/game window, release to bind."""

    window_picked = Signal(object)  # emits WindowInfo

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__("🎯 抓窗", parent)
        self.setObjectName("SoftBtn")
        self.setToolTip("按住并拖动到目标浏览器或游戏窗口上松开，即可绑定")
        self._picking = False

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._picking = True
            self.setCursor(QCursor(Qt.CrossCursor))
            self.grabMouse()
            self.setText("🎯 松开绑定")
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._picking and event.button() == Qt.LeftButton:
            self._picking = False
            self.releaseMouse()
            self.unsetCursor()
            self.setText("🎯 抓窗")
            info = get_window_at_cursor()
            if info:
                self.window_picked.emit(info)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class MainWindow(QWidget):
    """Frameless portrait window showcasing the user's Miku forest stream background."""

    # Thread-safe Qt signals bridged from engine callbacks
    sig_engine_state = Signal(object, str)
    sig_count_changed = Signal(int)
    sig_record_updated = Signal(object)
    sig_hotkey_captured = Signal(str, str)  # (which, key_name)

    def __init__(
        self,
        assets_dir: Path,
        store: ConfigStore,
        cfg: AppConfig,
        engine: ClickerEngine,
        mini_overlay: ChibiMiniOverlay,
    ) -> None:
        super().__init__()
        self.assets_dir = assets_dir
        self.store = store
        self.cfg = cfg
        self.engine = engine
        self.mini_overlay = mini_overlay

        self._drag_offset: Optional[QPoint] = None
        self._windows: List[WindowInfo] = []
        self._updating_table = False

        self.setWindowTitle("Miku Clicker")
        self.setFixedSize(432, 768)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._bg_pixmap = QPixmap(str(self.assets_dir / "bg_miku.jpg"))

        self._build_ui()
        self._wire_signals()
        self._apply_config_to_ui()
        self._refresh_windows()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = self.rect().adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 18, 18)
        painter.setClipPath(clip)

        if not self._bg_pixmap.isNull():
            scaled = self._bg_pixmap.scaled(
                rect.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            x = rect.left() + (rect.width() - scaled.width()) // 2
            # Align slightly toward top so Miku's face & hair sit cleanly in the upper showcase zone
            y = rect.top() + max(0, (rect.height() - scaled.height()) // 4)
            painter.drawPixmap(x, y, scaled)
        else:
            painter.fillRect(rect, QColor("#0B1F24"))

        # Gentle bottom scrim to elevate readability while keeping top character art bright & clear
        scrim = QLinearGradient(0, rect.height() * 0.34, 0, rect.height())
        scrim.setColorAt(0.0, QColor(5, 18, 22, 0))
        scrim.setColorAt(0.32, QColor(5, 18, 22, 65))
        scrim.setColorAt(1.0, QColor(4, 14, 18, 165))
        painter.fillRect(rect, scrim)

        painter.setClipping(False)
        painter.setPen(QPen(QColor(153, 246, 228, 95), 1.4))
        painter.drawPath(clip)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── 1. Minimal Top Bar ────────────────────────────────────────────────
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(40)
        top_lay = QHBoxLayout(top_bar)
        top_lay.setContentsMargins(14, 4, 10, 4)
        top_lay.setSpacing(6)

        title = QLabel("✦ Miku Clicker")
        title.setObjectName("AppTitle")
        top_lay.addWidget(title)

        self._btn_admin = QPushButton("⚡管理员" if is_admin() else "提权")
        self._btn_admin.setObjectName("TopIconBtn")
        self._btn_admin.setToolTip(
            "当前已具有管理员权限" if is_admin() else "以管理员身份重启（适配高权限游戏窗口）"
        )
        self._btn_admin.setEnabled(not is_admin())
        self._btn_admin.clicked.connect(self._on_relaunch_admin)
        top_lay.addWidget(self._btn_admin)

        top_lay.addStretch(1)

        # Opacity slider
        op_lbl = QLabel("透明")
        op_lbl.setObjectName("MutedHint")
        self._slider_opacity = QSlider(Qt.Horizontal)
        self._slider_opacity.setRange(30, 92)
        self._slider_opacity.setFixedWidth(56)
        self._slider_opacity.setToolTip("调节下方玻璃面板透明度")
        top_lay.addWidget(op_lbl)
        top_lay.addWidget(self._slider_opacity)

        self._btn_pin = QPushButton("📌")
        self._btn_pin.setObjectName("TopIconBtn")
        self._btn_pin.setCheckable(True)
        self._btn_pin.setToolTip("主窗口置顶")
        top_lay.addWidget(self._btn_pin)

        self._btn_mini = QPushButton("🎀")
        self._btn_mini.setObjectName("TopIconBtn")
        self._btn_mini.setCheckable(True)
        self._btn_mini.setToolTip("显示/隐藏 Q版初音悬浮状态条")
        top_lay.addWidget(self._btn_mini)

        self._btn_min = QPushButton("—")
        self._btn_min.setObjectName("TopIconBtn")
        self._btn_min.setToolTip("最小化到托盘")
        self._btn_min.clicked.connect(self.hide)
        top_lay.addWidget(self._btn_min)

        self._btn_close = QPushButton("×")
        self._btn_close.setObjectName("CloseBtn")
        self._btn_close.setToolTip("退出程序")
        self._btn_close.clicked.connect(self._on_close_clicked)
        top_lay.addWidget(self._btn_close)

        root.addWidget(top_bar)

        # ── 2. Upper Showcase Spacer (keeps Miku's face completely visible) ───
        root.addSpacing(176)

        # ── 3. Lower Translucent Glass Control Card ───────────────────────────
        card_wrap = QWidget()
        card_wrap_lay = QVBoxLayout(card_wrap)
        card_wrap_lay.setContentsMargins(14, 0, 14, 14)

        card = QFrame()
        card.setObjectName("GlassCard")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(14, 12, 14, 12)
        card_lay.setSpacing(10)

        # ── 3a. Target Window & Browser Tab Binding ───────────────────────────
        bind_header = QHBoxLayout()
        bind_lbl = QLabel("🎯 目标窗口（前台绑定 · 支持浏览器云游戏）")
        bind_lbl.setObjectName("SectionTitle")
        bind_header.addWidget(bind_lbl)
        bind_header.addStretch(1)
        card_lay.addLayout(bind_header)

        win_row = QHBoxLayout()
        win_row.setSpacing(6)
        self._combo_windows = QComboBox()
        self._combo_windows.setMinimumWidth(210)
        self._btn_refresh_win = QPushButton("↻")
        self._btn_refresh_win.setObjectName("SoftBtn")
        self._btn_refresh_win.setFixedWidth(32)
        self._btn_refresh_win.setToolTip("刷新窗口列表")
        self._btn_picker = _CrosshairPickerButton()

        win_row.addWidget(self._combo_windows, 1)
        win_row.addWidget(self._btn_refresh_win)
        win_row.addWidget(self._btn_picker)
        card_lay.addLayout(win_row)

        kw_row = QHBoxLayout()
        kw_row.setSpacing(6)
        self._edit_keyword = QLineEdit()
        self._edit_keyword.setPlaceholderText("标签页关键词（可选，如 云·原神；切其他标签自动暂停）")
        self._btn_grab_kw = QPushButton("取当前标签")
        self._btn_grab_kw.setObjectName("SoftBtn")
        self._btn_grab_kw.setToolTip("自动提取所选浏览器窗口的当前标签页名称")
        kw_row.addWidget(self._edit_keyword, 1)
        kw_row.addWidget(self._btn_grab_kw)
        card_lay.addLayout(kw_row)

        # ── 3b. 3-Mode Segmented Tabs ─────────────────────────────────────────
        tab_row = QHBoxLayout()
        tab_row.setSpacing(8)
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)

        self._tab_click = QPushButton("⚡ 左键连点")
        self._tab_hold = QPushButton("🔒 左键长按")
        self._tab_combo = QPushButton("⚔ 游戏连招")
        for idx, btn in enumerate((self._tab_click, self._tab_hold, self._tab_combo)):
            btn.setObjectName("ModeTab")
            btn.setCheckable(True)
            self._mode_group.addButton(btn, idx)
            tab_row.addWidget(btn)
        card_lay.addLayout(tab_row)

        # ── 3c. Mode Content Stack ────────────────────────────────────────────
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_click_page())
        self._stack.addWidget(self._build_hold_page())
        self._stack.addWidget(self._build_combo_page())
        card_lay.addWidget(self._stack, 1)

        # ── 3d. Hotkeys & Primary Action Button ───────────────────────────────
        hk_row = QHBoxLayout()
        hk_row.setSpacing(8)
        hk_lbl1 = QLabel("开关热键:")
        hk_lbl1.setObjectName("MutedHint")
        self._btn_hk_toggle = QPushButton("F6")
        self._btn_hk_toggle.setObjectName("HotkeyPill")
        self._btn_hk_toggle.setToolTip("点击后按下任意键盘键或鼠标侧键修改")

        hk_lbl2 = QLabel("紧急停止:")
        hk_lbl2.setObjectName("MutedHint")
        self._btn_hk_stop = QPushButton("F8")
        self._btn_hk_stop.setObjectName("HotkeyPill")

        hk_row.addWidget(hk_lbl1)
        hk_row.addWidget(self._btn_hk_toggle)
        hk_row.addStretch(1)
        hk_row.addWidget(hk_lbl2)
        hk_row.addWidget(self._btn_hk_stop)
        card_lay.addLayout(hk_row)

        self._btn_start = QPushButton("▶  开始运行 (F6)")
        self._btn_start.setObjectName("PrimaryBtn")
        self._btn_start.setProperty("running", "false")
        card_lay.addWidget(self._btn_start)

        self._status_lbl = QLabel("状态：待机中 · 请先选择浏览器或游戏窗口")
        self._status_lbl.setObjectName("MutedHint")
        self._status_lbl.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(self._status_lbl)

        card_wrap_lay.addWidget(card)
        root.addWidget(card_wrap, 1)

    def _build_click_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SubPanel")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        # Interval
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("点击间隔 (ms):"))
        self._spin_interval = QSpinBox()
        self._spin_interval.setRange(10, 10000)
        self._spin_interval.setSingleStep(10)
        self._spin_interval.setSuffix(" ms")
        r1.addWidget(self._spin_interval)
        lay.addLayout(r1)

        # Quick presets
        r_pre = QHBoxLayout()
        r_pre.setSpacing(6)
        for label, val in (("极速 25ms", 25), ("标准 80ms", 80), ("舒缓 180ms", 180)):
            b = QPushButton(label)
            b.setObjectName("SoftBtn")
            b.clicked.connect(lambda _=False, v=val: self._spin_interval.setValue(v))
            r_pre.addWidget(b)
        lay.addLayout(r_pre)

        # Jitter + hold
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("随机抖动 (±ms):"))
        self._spin_jitter = QSpinBox()
        self._spin_jitter.setRange(0, 500)
        self._spin_jitter.setSingleStep(5)
        self._spin_jitter.setSuffix(" ms")
        r2.addWidget(self._spin_jitter)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("单次按住时长:"))
        self._spin_hold = QSpinBox()
        self._spin_hold.setRange(5, 300)
        self._spin_hold.setSingleStep(5)
        self._spin_hold.setSuffix(" ms")
        r3.addWidget(self._spin_hold)
        lay.addLayout(r3)

        hint = QLabel("提示：浏览器云游戏建议按住时长保持 15~30ms，防止极短脉冲被云端丢帧。")
        hint.setObjectName("MutedHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch(1)
        return page

    def _build_hold_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SubPanel")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 16, 14, 14)
        lay.setSpacing(10)

        badge = QLabel("🔒 左键持续按住模式")
        badge.setStyleSheet("font-size: 14px; font-weight: 800; color: #5EEAD4;")
        badge.setAlignment(Qt.AlignCenter)
        lay.addWidget(badge)

        desc = QLabel(
            "按一次开关热键后，自动持续按住鼠标左键（适合蓄力、持续射击、挖矿或长按交互）。\n\n"
            "• 再次按开关热键 / 急停键：立即松开左键\n"
            "• 切出目标窗口或切换浏览器标签页：自动安全松开，绝不卡键\n"
            "• 切回目标窗口后：自动重新按住左键"
        )
        desc.setObjectName("MutedHint")
        desc.setWordWrap(True)
        lay.addWidget(desc)
        lay.addStretch(1)
        return page

    def _build_combo_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("SubPanel")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(7)

        # Preset row
        p_row = QHBoxLayout()
        p_row.setSpacing(5)
        self._combo_presets = QComboBox()
        self._btn_new_preset = QPushButton("+新建")
        self._btn_new_preset.setObjectName("SoftBtn")
        self._btn_del_preset = QPushButton("删")
        self._btn_del_preset.setObjectName("SoftBtn")
        self._btn_del_preset.setFixedWidth(34)
        p_row.addWidget(self._combo_presets, 1)
        p_row.addWidget(self._btn_new_preset)
        p_row.addWidget(self._btn_del_preset)
        lay.addLayout(p_row)

        # Record & edit toolbar
        t_row = QHBoxLayout()
        t_row.setSpacing(5)
        self._btn_record = QPushButton("● 录制连招")
        self._btn_record.setObjectName("RecordBtn")
        self._btn_record.setProperty("recording", "false")
        self._btn_add_step = QPushButton("+步骤")
        self._btn_add_step.setObjectName("SoftBtn")
        self._btn_clear_steps = QPushButton("清空")
        self._btn_clear_steps.setObjectName("SoftBtn")
        t_row.addWidget(self._btn_record, 1)
        t_row.addWidget(self._btn_add_step)
        t_row.addWidget(self._btn_clear_steps)
        lay.addLayout(t_row)

        # Steps table
        self._table_steps = QTableWidget(0, 5)
        self._table_steps.setHorizontalHeaderLabels(["动作", "按键", "延迟ms", "按住ms", ""])
        self._table_steps.verticalHeader().setVisible(False)
        self._table_steps.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table_steps.setMinimumHeight(96)
        self._table_steps.setMaximumHeight(128)
        hdr = self._table_steps.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        self._table_steps.setColumnWidth(0, 58)
        self._table_steps.setColumnWidth(2, 62)
        self._table_steps.setColumnWidth(3, 62)
        self._table_steps.setColumnWidth(4, 30)
        lay.addWidget(self._table_steps)

        # Loop row
        l_row = QHBoxLayout()
        self._chk_loop = QCheckBox("循环执行")
        self._spin_loop_delay = QSpinBox()
        self._spin_loop_delay.setRange(0, 30000)
        self._spin_loop_delay.setSingleStep(50)
        self._spin_loop_delay.setSuffix(" ms")
        l_row.addWidget(self._chk_loop)
        l_row.addStretch(1)
        l_row.addWidget(QLabel("轮次间隔:"))
        l_row.addWidget(self._spin_loop_delay)
        lay.addLayout(l_row)
        return page

    def _wire_signals(self) -> None:
        # Engine callbacks -> Qt thread-safe signals
        self.engine.on_state_changed = lambda st, msg: self.sig_engine_state.emit(st, msg)
        self.engine.on_count_changed = lambda cnt: self.sig_count_changed.emit(cnt)
        self.engine.on_record_updated = lambda steps: self.sig_record_updated.emit(steps)

        self.sig_engine_state.connect(self._on_engine_state)
        self.sig_count_changed.connect(self._on_count_changed)
        self.sig_record_updated.connect(self._on_record_updated)
        self.sig_hotkey_captured.connect(self._on_hotkey_captured)

        # Top controls
        self._slider_opacity.valueChanged.connect(self._on_opacity_changed)
        self._btn_pin.toggled.connect(self._on_pin_toggled)
        self._btn_mini.toggled.connect(self._on_mini_toggled)

        # Window binding
        self._btn_refresh_win.clicked.connect(self._refresh_windows)
        self._combo_windows.currentIndexChanged.connect(self._on_window_selected)
        self._btn_picker.window_picked.connect(self._on_window_picked)
        self._edit_keyword.textChanged.connect(self._on_keyword_changed)
        self._btn_grab_kw.clicked.connect(self._on_grab_keyword)

        # Modes
        self._mode_group.idClicked.connect(self._on_mode_changed)

        # Clicker params
        self._spin_interval.valueChanged.connect(self._sync_clicker_params)
        self._spin_jitter.valueChanged.connect(self._sync_clicker_params)
        self._spin_hold.valueChanged.connect(self._sync_clicker_params)

        # Combos
        self._combo_presets.currentIndexChanged.connect(self._on_preset_selected)
        self._btn_new_preset.clicked.connect(self._on_new_preset)
        self._btn_del_preset.clicked.connect(self._on_delete_preset)
        self._btn_record.clicked.connect(self._on_toggle_record)
        self._btn_add_step.clicked.connect(self._on_add_step)
        self._btn_clear_steps.clicked.connect(self._on_clear_steps)
        self._table_steps.itemChanged.connect(self._on_table_item_changed)
        self._chk_loop.toggled.connect(self._on_loop_changed)
        self._spin_loop_delay.valueChanged.connect(self._on_loop_changed)

        # Hotkeys & start
        self._btn_hk_toggle.clicked.connect(lambda: self._begin_capture("toggle"))
        self._btn_hk_stop.clicked.connect(lambda: self._begin_capture("stop"))
        self._btn_start.clicked.connect(self._on_start_stop_clicked)

        # Mini overlay signals
        self.mini_overlay.toggle_requested.connect(self._on_start_stop_clicked)
        self.mini_overlay.restore_requested.connect(self.restore_and_raise)
        self.mini_overlay.hide_requested.connect(lambda: self._btn_mini.setChecked(False))
        self.mini_overlay.position_changed.connect(self._on_mini_pos_changed)

    def _apply_config_to_ui(self) -> None:
        self._slider_opacity.setValue(self.cfg.panel_opacity)
        self.setStyleSheet(build_stylesheet(self.cfg.panel_opacity))

        self._btn_pin.setChecked(self.cfg.always_on_top)
        self._btn_mini.setChecked(self.cfg.show_mini_overlay)

        self._spin_interval.blockSignals(True)
        self._spin_jitter.blockSignals(True)
        self._spin_hold.blockSignals(True)
        self._spin_interval.setValue(self.cfg.interval_ms)
        self._spin_jitter.setValue(self.cfg.jitter_ms)
        self._spin_hold.setValue(self.cfg.click_hold_ms)
        self._spin_interval.blockSignals(False)
        self._spin_jitter.blockSignals(False)
        self._spin_hold.blockSignals(False)

        self._btn_hk_toggle.setText(self.cfg.toggle_hotkey)
        self._btn_hk_stop.setText(self.cfg.stop_hotkey)
        self.engine.set_hotkeys(self.cfg.toggle_hotkey, self.cfg.stop_hotkey)
        self._sync_clicker_params()

        self._reload_preset_combo()

        mode_idx = {"click": 0, "hold": 1, "combo": 2}.get(self.cfg.active_mode, 0)
        btn = self._mode_group.button(mode_idx)
        if btn:
            btn.setChecked(True)
        self._on_mode_changed(mode_idx)

    # ── Window dragging ───────────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and event.position().y() < 245:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = None

    # ── Top bar handlers ──────────────────────────────────────────────────────
    def _on_opacity_changed(self, value: int) -> None:
        self.cfg.panel_opacity = value
        self.setStyleSheet(build_stylesheet(value))
        self.store.save(self.cfg)

    def _on_pin_toggled(self, checked: bool) -> None:
        self.cfg.always_on_top = checked
        self.store.save(self.cfg)
        was_visible = self.isVisible()
        flags = Qt.FramelessWindowHint | Qt.Window
        if checked:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if was_visible:
            self.show()

    def _on_mini_toggled(self, checked: bool) -> None:
        self.cfg.show_mini_overlay = checked
        self.store.save(self.cfg)
        if checked:
            self.mini_overlay.show()
        else:
            self.mini_overlay.hide()

    def _on_mini_pos_changed(self, x: int, y: int) -> None:
        self.cfg.mini_overlay_x = x
        self.cfg.mini_overlay_y = y
        self.store.save(self.cfg)

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin():
            self.engine.shutdown()
            self.mini_overlay.close()
            self.close()
        else:
            QMessageBox.warning(self, "提权失败", "未能以管理员身份重启，请手动右键使用管理员运行。")

    def _on_close_clicked(self) -> None:
        self.engine.shutdown()
        self.mini_overlay.close()
        self.close()

    def restore_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ── Window binding handlers ───────────────────────────────────────────────
    def _refresh_windows(self) -> None:
        prev_hwnd = self.engine.binding.hwnd
        self._windows = list_visible_windows()
        self._combo_windows.blockSignals(True)
        self._combo_windows.clear()
        self._combo_windows.addItem("— 请选择目标窗口或用右侧抓窗 —", None)
        selected_idx = 0
        for idx, info in enumerate(self._windows, start=1):
            self._combo_windows.addItem(info.display_label, info)
            if prev_hwnd and info.hwnd == prev_hwnd:
                selected_idx = idx
        self._combo_windows.setCurrentIndex(selected_idx)
        self._combo_windows.blockSignals(False)
        if selected_idx > 0:
            self._on_window_selected(selected_idx)

    def _on_window_selected(self, index: int) -> None:
        info: Optional[WindowInfo] = self._combo_windows.itemData(index)
        if not info:
            self.engine.binding = WindowBinding()
            self._status_lbl.setText("状态：待机中 · 请先选择目标窗口")
            return
        self.engine.binding = WindowBinding(
            hwnd=info.hwnd,
            exe_name=info.exe_name,
            title_keyword=self._edit_keyword.text().strip(),
            title_snapshot=info.title,
        )
        self._status_lbl.setText(f"已绑定：{info.display_label}")

    def _on_window_picked(self, info: WindowInfo) -> None:
        self._refresh_windows()
        for i in range(1, self._combo_windows.count()):
            item: WindowInfo = self._combo_windows.itemData(i)
            if item and item.hwnd == info.hwnd:
                self._combo_windows.setCurrentIndex(i)
                return
        # Not in list? Add dynamically
        self._combo_windows.addItem(info.display_label, info)
        self._combo_windows.setCurrentIndex(self._combo_windows.count() - 1)

    def _on_keyword_changed(self, text: str) -> None:
        self.engine.binding.title_keyword = text.strip()

    def _on_grab_keyword(self) -> None:
        kw = self.engine.binding.extract_suggested_keyword()
        if kw:
            self._edit_keyword.setText(kw)
        else:
            QMessageBox.information(self, "提示", "请先选择一个浏览器或游戏窗口。")

    # ── Mode & clicker params ─────────────────────────────────────────────────
    def _on_mode_changed(self, idx: int) -> None:
        if self.engine.state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS):
            self.engine.stop()
        self._stack.setCurrentIndex(idx)
        mode_map = {0: ClickerMode.CLICK, 1: ClickerMode.HOLD, 2: ClickerMode.COMBO}
        self.engine.mode = mode_map.get(idx, ClickerMode.CLICK)
        self.cfg.active_mode = self.engine.mode.value
        self.store.save(self.cfg)
        self._refresh_overlay_state()

    def _sync_clicker_params(self) -> None:
        self.engine.interval_ms = self._spin_interval.value()
        self.engine.jitter_ms = self._spin_jitter.value()
        self.engine.click_hold_ms = self._spin_hold.value()
        self.cfg.interval_ms = self.engine.interval_ms
        self.cfg.jitter_ms = self.engine.jitter_ms
        self.cfg.click_hold_ms = self.engine.click_hold_ms
        self.store.save(self.cfg)

    # ── Combo presets & step table ────────────────────────────────────────────
    def _current_preset(self) -> Optional[ComboPreset]:
        pid = self._combo_presets.currentData()
        for c in self.cfg.combos:
            if c.id == pid:
                return c
        return self.cfg.combos[0] if self.cfg.combos else None

    def _reload_preset_combo(self) -> None:
        self._combo_presets.blockSignals(True)
        self._combo_presets.clear()
        target_idx = 0
        for idx, c in enumerate(self.cfg.combos):
            self._combo_presets.addItem(c.name, c.id)
            if c.id == self.cfg.active_combo_id:
                target_idx = idx
        self._combo_presets.setCurrentIndex(target_idx)
        self._combo_presets.blockSignals(False)
        self._on_preset_selected(target_idx)

    def _on_preset_selected(self, _idx: int) -> None:
        preset = self._current_preset()
        if not preset:
            return
        self.cfg.active_combo_id = preset.id
        self.engine.active_combo = preset
        self._chk_loop.blockSignals(True)
        self._spin_loop_delay.blockSignals(True)
        self._chk_loop.setChecked(preset.loop)
        self._spin_loop_delay.setValue(preset.loop_delay_ms)
        self._chk_loop.blockSignals(False)
        self._spin_loop_delay.blockSignals(False)
        self._populate_steps_table(preset.steps)
        self.store.save(self.cfg)

    def _populate_steps_table(self, steps: List[ComboStep]) -> None:
        self._updating_table = True
        self._table_steps.setRowCount(len(steps))
        action_labels = {"tap": "点按", "down": "按下", "up": "松开"}
        for r, step in enumerate(steps):
            act_item = QTableWidgetItem(action_labels.get(step.action, step.action))
            act_item.setTextAlignment(Qt.AlignCenter)
            key_item = QTableWidgetItem(step.key)
            key_item.setTextAlignment(Qt.AlignCenter)
            delay_item = QTableWidgetItem(str(step.delay_ms))
            delay_item.setTextAlignment(Qt.AlignCenter)
            hold_item = QTableWidgetItem(str(step.hold_ms))
            hold_item.setTextAlignment(Qt.AlignCenter)

            self._table_steps.setItem(r, 0, act_item)
            self._table_steps.setItem(r, 1, key_item)
            self._table_steps.setItem(r, 2, delay_item)
            self._table_steps.setItem(r, 3, hold_item)

            del_btn = QPushButton("×")
            del_btn.setStyleSheet(
                "QPushButton { background: transparent; color: #FB7185; font-weight: 800; border: none; }"
                "QPushButton:hover { color: #FFFFFF; background: rgba(244, 63, 94, 0.55); border-radius: 4px; }"
            )
            del_btn.clicked.connect(lambda _=False, row=r: self._delete_step_row(row))
            self._table_steps.setCellWidget(r, 4, del_btn)
            self._table_steps.setRowHeight(r, 24)
        self._updating_table = False

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        preset = self._current_preset()
        if not preset:
            return
        row = item.row()
        if row < 0 or row >= len(preset.steps):
            return
        step = preset.steps[row]
        col = item.column()
        txt = item.text().strip()
        if col == 0:
            rev = {"点按": "tap", "按下": "down", "松开": "up", "tap": "tap", "down": "down", "up": "up"}
            step.action = rev.get(txt.lower(), rev.get(txt, "tap"))
        elif col == 1:
            step.key = txt.upper() if len(txt) == 1 else txt
        elif col == 2:
            try:
                step.delay_ms = max(0, int(txt))
            except ValueError:
                pass
        elif col == 3:
            try:
                step.hold_ms = max(0, int(txt))
            except ValueError:
                pass
        self.store.save(self.cfg)

    def _delete_step_row(self, row: int) -> None:
        preset = self._current_preset()
        if not preset or row < 0 or row >= len(preset.steps):
            return
        preset.steps.pop(row)
        self._populate_steps_table(preset.steps)
        self.store.save(self.cfg)

    def _on_new_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "新建连招方案", "输入方案名称：", text="新连招")
        if ok and name.strip():
            preset = new_combo_preset(name.strip())
            self.cfg.combos.append(preset)
            self.cfg.active_combo_id = preset.id
            self.store.save(self.cfg)
            self._reload_preset_combo()

    def _on_delete_preset(self) -> None:
        if len(self.cfg.combos) <= 1:
            QMessageBox.information(self, "提示", "至少保留一套连招方案。")
            return
        preset = self._current_preset()
        if not preset:
            return
        self.cfg.combos = [c for c in self.cfg.combos if c.id != preset.id]
        self.cfg.active_combo_id = self.cfg.combos[0].id
        self.store.save(self.cfg)
        self._reload_preset_combo()

    def _on_add_step(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        preset.steps.append(ComboStep(action="tap", key="LMB", delay_ms=100, hold_ms=25))
        self._populate_steps_table(preset.steps)
        self.store.save(self.cfg)

    def _on_clear_steps(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        preset.steps.clear()
        self._populate_steps_table(preset.steps)
        self.store.save(self.cfg)

    def _on_loop_changed(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        preset.loop = self._chk_loop.isChecked()
        preset.loop_delay_ms = self._spin_loop_delay.value()
        self.store.save(self.cfg)

    def _on_toggle_record(self) -> None:
        if self.engine.state == EngineState.RECORDING:
            self.engine.stop_recording()
        else:
            self.engine.start_recording()

    def _on_record_updated(self, steps: List[ComboStep]) -> None:
        preset = self._current_preset()
        if not preset:
            return
        preset.steps = list(steps)
        self._populate_steps_table(preset.steps)
        self.store.save(self.cfg)

    # ── Hotkeys & start/stop ──────────────────────────────────────────────────
    def _begin_capture(self, which: str) -> None:
        btn = self._btn_hk_toggle if which == "toggle" else self._btn_hk_stop
        btn.setText("请按键…")
        self.engine.begin_hotkey_capture(lambda key_name: self.sig_hotkey_captured.emit(which, key_name))

    def _on_hotkey_captured(self, which: str, key_name: str) -> None:
        if which == "toggle":
            self.cfg.toggle_hotkey = key_name
            self._btn_hk_toggle.setText(key_name)
        else:
            self.cfg.stop_hotkey = key_name
            self._btn_hk_stop.setText(key_name)
        self.engine.set_hotkeys(self.cfg.toggle_hotkey, self.cfg.stop_hotkey)
        self.store.save(self.cfg)
        self._update_start_button_text()
        self._refresh_overlay_state()

    def _on_start_stop_clicked(self) -> None:
        if self.engine.state == EngineState.RECORDING:
            self.engine.stop_recording()
            return
        if self.engine.state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS):
            self.engine.stop()
        else:
            self.engine.start()

    def _on_engine_state(self, state: EngineState, detail: str) -> None:
        is_active = state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS)
        self._btn_start.setProperty("running", "true" if is_active else "false")
        self._btn_start.style().unpolish(self._btn_start)
        self._btn_start.style().polish(self._btn_start)

        is_rec = state == EngineState.RECORDING
        self._btn_record.setProperty("recording", "true" if is_rec else "false")
        self._btn_record.setText("■ 停止录制 (F6/F8)" if is_rec else "● 录制连招")
        self._btn_record.style().unpolish(self._btn_record)
        self._btn_record.style().polish(self._btn_record)

        self._update_start_button_text()
        self._status_lbl.setText(f"状态：{detail}" if detail else "状态：待机中")
        self._refresh_overlay_state()

    def _on_count_changed(self, count: int) -> None:
        self._refresh_overlay_state()

    def _update_start_button_text(self) -> None:
        hk = self.cfg.toggle_hotkey
        if self.engine.state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS):
            self._btn_start.setText(f"■  停止运行 ({hk})")
        else:
            self._btn_start.setText(f"▶  开始运行 ({hk})")

    def _refresh_overlay_state(self) -> None:
        self.mini_overlay.update_status(
            self.engine.state,
            self.engine.mode,
            self.engine.action_count,
            self.cfg.toggle_hotkey,
        )
