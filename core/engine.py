"""Core automation engine: auto-click, left-hold lock, combo recording & playback."""

from __future__ import annotations

from enum import Enum
import os
import random
import threading
import time
from typing import Callable, List, Optional

from .global_hook import GlobalInputHook
from .storage import ComboPreset, ComboStep
from .win32_input import VK_LBUTTON, Win32Input, name_to_vk, vk_to_name
from .window_tracker import WindowBinding, is_binding_in_foreground


class EngineState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED_FOCUS = "paused_focus"
    RECORDING = "recording"


class ClickerMode(str, Enum):
    CLICK = "click"
    HOLD = "hold"
    COMBO = "combo"


class ClickerEngine:
    """Thread-safe controller coordinating Win32 input, focus gating, hotkeys, and recording."""

    def __init__(self) -> None:
        self.input = Win32Input()
        self.hook = GlobalInputHook()
        self.hook.on_input_event = self._on_raw_input

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._own_pid = os.getpid()

        self.state = EngineState.IDLE
        self.mode = ClickerMode.CLICK
        self.binding = WindowBinding()

        # Auto-click parameters
        self.interval_ms = 80
        self.jitter_ms = 15
        self.click_hold_ms = 18

        # Hotkey VK codes
        self.toggle_vk = name_to_vk("F6")
        self.stop_vk = name_to_vk("F8")
        self._capture_callback: Optional[Callable[[str], None]] = None

        # Active combo preset
        self.active_combo: Optional[ComboPreset] = None

        # Recording state
        self._record_steps: List[ComboStep] = []
        self._record_last_ts: float = 0.0
        self._record_down_ts: dict[int, float] = {}
        self._record_down_idx: dict[int, int] = {}

        # Stats & UI callbacks
        self.action_count = 0
        self.on_state_changed: Optional[Callable[[EngineState, str], None]] = None
        self.on_count_changed: Optional[Callable[[int], None]] = None
        self.on_record_updated: Optional[Callable[[List[ComboStep]], None]] = None

    def start_hooks(self) -> None:
        self.hook.start()

    def shutdown(self) -> None:
        self.stop()
        self.hook.stop()
        self.input.release_all()

    def set_hotkeys(self, toggle_name: str, stop_name: str) -> None:
        self.toggle_vk = name_to_vk(toggle_name)
        self.stop_vk = name_to_vk(stop_name)

    def begin_hotkey_capture(self, callback: Callable[[str], None]) -> None:
        self._capture_callback = callback

    def cancel_hotkey_capture(self) -> None:
        self._capture_callback = None

    def _emit_state(self, state: EngineState, detail: str = "") -> None:
        self.state = state
        if self.on_state_changed:
            self.on_state_changed(state, detail)

    def _on_raw_input(self, vk: int, is_down: bool, is_mouse: bool, ts: float) -> None:
        # 1. Hotkey rebinding capture mode
        if self._capture_callback is not None:
            if is_down and vk != VK_LBUTTON:
                cb = self._capture_callback
                self._capture_callback = None
                cb(vk_to_name(vk))
            return

        # 2. Emergency stop hotkey (always works on keydown)
        if is_down and self.stop_vk and vk == self.stop_vk:
            if self.state == EngineState.RECORDING:
                self.stop_recording()
            else:
                self.stop()
            return

        # 3. Toggle hotkey (starts or stops current mode; or stops recording)
        if is_down and self.toggle_vk and vk == self.toggle_vk:
            if self.state == EngineState.RECORDING:
                self.stop_recording()
            elif self.state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS):
                self.stop()
            else:
                self.start()
            return

        # 4. Combo recording capture
        if self.state == EngineState.RECORDING:
            self._handle_record_event(vk, is_down, ts)

    def start_recording(self) -> None:
        self.stop()
        with self._lock:
            self._record_steps = []
            self._record_last_ts = 0.0
            self._record_down_ts.clear()
            self._record_down_idx.clear()
        self._emit_state(EngineState.RECORDING, "正在录制按键与鼠标操作…")

    def stop_recording(self) -> List[ComboStep]:
        with self._lock:
            steps = list(self._record_steps)
            self._record_down_ts.clear()
            self._record_down_idx.clear()
        self._emit_state(EngineState.IDLE, f"录制完成，共 {len(steps)} 步")
        if self.on_record_updated:
            self.on_record_updated(steps)
        return steps

    def _handle_record_event(self, vk: int, is_down: bool, ts: float) -> None:
        # Only record when target window is active if bound, otherwise record anywhere except own window
        if self.binding.is_bound and not is_binding_in_foreground(self.binding, self._own_pid):
            return

        key_name = vk_to_name(vk)
        with self._lock:
            if is_down:
                delay_ms = 0 if self._record_last_ts == 0.0 else max(0, int((ts - self._record_last_ts) * 1000))
                self._record_last_ts = ts
                step = ComboStep(action="down", key=key_name, delay_ms=delay_ms, hold_ms=25)
                self._record_steps.append(step)
                self._record_down_ts[vk] = ts
                self._record_down_idx[vk] = len(self._record_steps) - 1
            else:
                # If this key was the immediately preceding "down" step, collapse into a clean "tap" step!
                if vk in self._record_down_idx:
                    idx = self._record_down_idx.pop(vk)
                    down_ts = self._record_down_ts.pop(vk, ts)
                    hold_ms = max(10, int((ts - down_ts) * 1000))
                    if idx == len(self._record_steps) - 1 and self._record_steps[idx].action == "down":
                        self._record_steps[idx].action = "tap"
                        self._record_steps[idx].hold_ms = hold_ms
                        self._record_last_ts = ts
                    else:
                        delay_ms = max(0, int((ts - self._record_last_ts) * 1000))
                        self._record_last_ts = ts
                        self._record_steps.append(
                            ComboStep(action="up", key=key_name, delay_ms=delay_ms, hold_ms=0)
                        )
            snapshot = list(self._record_steps)

        if self.on_record_updated:
            self.on_record_updated(snapshot)

    def start(self) -> bool:
        if self.state in (EngineState.RUNNING, EngineState.PAUSED_FOCUS):
            return True
        if not self.binding.is_bound:
            self._emit_state(EngineState.IDLE, "请先绑定目标窗口")
            return False
        if self.mode == ClickerMode.COMBO:
            if not self.active_combo or not self.active_combo.steps:
                self._emit_state(EngineState.IDLE, "当前连招为空，请先录制或添加步骤")
                return False

        self.action_count = 0
        if self.on_count_changed:
            self.on_count_changed(0)

        self._stop_event.clear()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._worker and self._worker.is_alive() and threading.current_thread() is not self._worker:
            self._worker.join(timeout=1.0)
        self._worker = None
        self.input.release_all()
        if self.state != EngineState.IDLE:
            self._emit_state(EngineState.IDLE, "已停止")

    def _sleep_interruptible(self, ms: float, check_focus: bool = True) -> bool:
        """Sleep up to `ms` milliseconds. Returns False if stopped or focus lost."""
        if ms <= 0:
            return not self._stop_event.is_set()
        end = time.perf_counter() + (ms / 1000.0)
        while not self._stop_event.is_set():
            if check_focus and not is_binding_in_foreground(self.binding, self._own_pid):
                return False
            remaining = end - time.perf_counter()
            if remaining <= 0:
                return True
            time.sleep(min(0.008, remaining))
        return False

    def _worker_loop(self) -> None:
        try:
            if self.mode == ClickerMode.CLICK:
                self._run_auto_click()
            elif self.mode == ClickerMode.HOLD:
                self._run_hold_left()
            elif self.mode == ClickerMode.COMBO:
                self._run_combo()
        finally:
            self.input.release_all()
            if self.state != EngineState.IDLE:
                self._emit_state(EngineState.IDLE, "已停止")

    def _wait_for_focus(self) -> bool:
        """Block cleanly in PAUSED_FOCUS until target window returns to foreground or stopped."""
        if is_binding_in_foreground(self.binding, self._own_pid):
            if self.state != EngineState.RUNNING:
                self._emit_state(EngineState.RUNNING, self._running_label())
            return True

        self.input.release_all()
        if self.state != EngineState.PAUSED_FOCUS:
            self._emit_state(EngineState.PAUSED_FOCUS, "目标窗口不在前台，已自动暂停")

        while not self._stop_event.is_set():
            if is_binding_in_foreground(self.binding, self._own_pid):
                self._emit_state(EngineState.RUNNING, self._running_label())
                return True
            time.sleep(0.05)
        return False

    def _running_label(self) -> str:
        if self.mode == ClickerMode.CLICK:
            return "左键连点中"
        if self.mode == ClickerMode.HOLD:
            return "左键长按锁定中"
        name = self.active_combo.name if self.active_combo else "连招"
        return f"连招运行中：{name}"

    def _run_auto_click(self) -> None:
        while not self._stop_event.is_set():
            if not self._wait_for_focus():
                break
            self.input.mouse_click(VK_LBUTTON, hold_ms=max(5, self.click_hold_ms))
            self.action_count += 1
            if self.on_count_changed:
                self.on_count_changed(self.action_count)

            jitter = random.randint(-self.jitter_ms, self.jitter_ms) if self.jitter_ms > 0 else 0
            wait_ms = max(10, self.interval_ms + jitter)
            self._sleep_interruptible(wait_ms, check_focus=True)

    def _run_hold_left(self) -> None:
        while not self._stop_event.is_set():
            if not self._wait_for_focus():
                break
            if not self.input.is_mouse_held(VK_LBUTTON):
                self.input.mouse_down(VK_LBUTTON)
                self.action_count += 1
                if self.on_count_changed:
                    self.on_count_changed(self.action_count)
            # Monitor focus continuously so alt-tabbing immediately releases left mouse button
            if not self._sleep_interruptible(40, check_focus=True):
                self.input.release_all()

    def _run_combo(self) -> None:
        combo = self.active_combo
        if not combo:
            return

        while not self._stop_event.is_set():
            if not self._wait_for_focus():
                break

            completed_cycle = True
            for step in list(combo.steps):
                if self._stop_event.is_set():
                    completed_cycle = False
                    break
                if step.delay_ms > 0:
                    if not self._sleep_interruptible(step.delay_ms, check_focus=True):
                        self.input.release_all()
                        completed_cycle = False
                        break
                if not is_binding_in_foreground(self.binding, self._own_pid):
                    self.input.release_all()
                    completed_cycle = False
                    break

                vk = name_to_vk(step.key)
                if not vk:
                    continue
                if step.action == "tap":
                    self.input.key_tap(vk, hold_ms=max(10, step.hold_ms))
                elif step.action == "down":
                    self.input.key_down(vk)
                elif step.action == "up":
                    self.input.key_up(vk)

            if completed_cycle:
                self.input.release_all()
                self.action_count += 1
                if self.on_count_changed:
                    self.on_count_changed(self.action_count)

                if not combo.loop:
                    break
                if combo.loop_delay_ms > 0:
                    self._sleep_interruptible(combo.loop_delay_ms, check_focus=True)
