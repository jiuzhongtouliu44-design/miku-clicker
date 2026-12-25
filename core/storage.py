"""JSON persistence for app settings and multi-preset game combos."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import List, Optional
import uuid


@dataclass
class ComboStep:
    action: str  # "tap" | "down" | "up"
    key: str     # e.g. "E", "Q", "LMB", "RMB", "Space"
    delay_ms: int = 80    # Delay BEFORE executing this step
    hold_ms: int = 25     # Hold duration for "tap" action


@dataclass
class ComboPreset:
    id: str
    name: str
    loop: bool = True
    loop_delay_ms: int = 120
    steps: List[ComboStep] = field(default_factory=list)


@dataclass
class AppConfig:
    interval_ms: int = 80
    jitter_ms: int = 15
    click_hold_ms: int = 18
    toggle_hotkey: str = "F6"
    stop_hotkey: str = "F8"
    panel_opacity: int = 72       # 30 - 95 (%)
    always_on_top: bool = False
    show_mini_overlay: bool = True
    mini_overlay_x: Optional[int] = None
    mini_overlay_y: Optional[int] = None
    active_mode: str = "click"    # "click" | "hold" | "combo"
    active_combo_id: str = ""
    combos: List[ComboPreset] = field(default_factory=list)


def default_config() -> AppConfig:
    sample_id = "sample-combo-1"
    sample = ComboPreset(
        id=sample_id,
        name="示例连招 (E → 左键 → Q)",
        loop=True,
        loop_delay_ms=200,
        steps=[
            ComboStep(action="tap", key="E", delay_ms=0, hold_ms=30),
            ComboStep(action="tap", key="LMB", delay_ms=140, hold_ms=25),
            ComboStep(action="tap", key="LMB", delay_ms=140, hold_ms=25),
            ComboStep(action="tap", key="Q", delay_ms=180, hold_ms=35),
        ],
    )
    return AppConfig(active_combo_id=sample_id, combos=[sample])


def new_combo_preset(name: str = "新连招") -> ComboPreset:
    return ComboPreset(
        id=str(uuid.uuid4())[:8],
        name=name,
        loop=True,
        loop_delay_ms=150,
        steps=[],
    )


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppConfig:
        if not self.path.exists():
            cfg = default_config()
            self.save(cfg)
            return cfg
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            combos: List[ComboPreset] = []
            for c in raw.get("combos", []):
                steps = [ComboStep(**s) for s in c.get("steps", [])]
                combos.append(
                    ComboPreset(
                        id=c.get("id", str(uuid.uuid4())[:8]),
                        name=c.get("name", "未命名连招"),
                        loop=bool(c.get("loop", True)),
                        loop_delay_ms=int(c.get("loop_delay_ms", 120)),
                        steps=steps,
                    )
                )
            cfg = default_config()
            for field_name in (
                "interval_ms",
                "jitter_ms",
                "click_hold_ms",
                "toggle_hotkey",
                "stop_hotkey",
                "panel_opacity",
                "always_on_top",
                "show_mini_overlay",
                "mini_overlay_x",
                "mini_overlay_y",
                "active_mode",
                "active_combo_id",
            ):
                if field_name in raw:
                    setattr(cfg, field_name, raw[field_name])
            if combos:
                cfg.combos = combos
                if not any(c.id == cfg.active_combo_id for c in combos):
                    cfg.active_combo_id = combos[0].id
            return cfg
        except Exception:
            return default_config()

    def save(self, cfg: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(cfg)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
