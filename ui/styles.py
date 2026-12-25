"""Mint-forest translucent glassmorphism QSS theme matching the Miku stream wallpaper."""

from __future__ import annotations


def build_stylesheet(panel_opacity_pct: int = 72) -> str:
    pct = max(25, min(95, panel_opacity_pct))
    card_alpha = pct / 100.0
    sub_alpha = min(0.92, card_alpha * 0.72)
    input_alpha = min(0.94, card_alpha * 0.88)

    return f"""
    QWidget {{
        font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
        color: #ECFEFF;
        font-size: 12px;
    }}

    QFrame#TopBar {{
        background: rgba(8, 22, 24, 0.42);
        border-top-left-radius: 18px;
        border-top-right-radius: 18px;
        border-bottom: 1px solid rgba(153, 246, 228, 0.16);
    }}

    QLabel#AppTitle {{
        font-size: 13px;
        font-weight: 700;
        color: #CCFBF1;
        letter-spacing: 0.5px;
    }}

    QPushButton#TopIconBtn {{
        background: rgba(15, 38, 42, 0.45);
        border: 1px solid rgba(153, 246, 228, 0.22);
        border-radius: 7px;
        color: #CCFBF1;
        font-size: 12px;
        font-weight: 600;
        padding: 2px 6px;
        min-width: 24px;
        min-height: 24px;
    }}
    QPushButton#TopIconBtn:hover {{
        background: rgba(45, 212, 191, 0.35);
        border-color: rgba(94, 234, 212, 0.65);
    }}
    QPushButton#TopIconBtn:checked {{
        background: rgba(45, 212, 191, 0.48);
        border-color: #5EEAD4;
        color: #FFFFFF;
    }}

    QPushButton#CloseBtn {{
        background: rgba(15, 38, 42, 0.45);
        border: 1px solid rgba(153, 246, 228, 0.22);
        border-radius: 7px;
        color: #CCFBF1;
        font-size: 13px;
        font-weight: 700;
        min-width: 24px;
        min-height: 24px;
    }}
    QPushButton#CloseBtn:hover {{
        background: rgba(244, 63, 94, 0.72);
        border-color: rgba(251, 113, 133, 0.9);
        color: #FFFFFF;
    }}

    QFrame#GlassCard {{
        background: rgba(9, 24, 28, {card_alpha:.2f});
        border: 1px solid rgba(153, 246, 228, 0.28);
        border-radius: 16px;
    }}

    QFrame#SubPanel {{
        background: rgba(6, 18, 22, {sub_alpha:.2f});
        border: 1px solid rgba(153, 246, 228, 0.16);
        border-radius: 12px;
    }}

    QLabel#SectionTitle {{
        font-size: 11px;
        font-weight: 700;
        color: #99F6E4;
        letter-spacing: 0.4px;
    }}

    QLabel#MutedHint {{
        font-size: 11px;
        color: rgba(204, 251, 241, 0.75);
    }}

    QComboBox, QLineEdit, QSpinBox {{
        background: rgba(7, 20, 24, {input_alpha:.2f});
        border: 1px solid rgba(153, 246, 228, 0.28);
        border-radius: 8px;
        padding: 4px 8px;
        color: #F0FDFA;
        selection-background-color: #0D9488;
        min-height: 22px;
    }}
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{
        border-color: rgba(94, 234, 212, 0.65);
    }}
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{
        border-color: #5EEAD4;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox QAbstractItemView {{
        background: #0B1F24;
        border: 1px solid rgba(94, 234, 212, 0.45);
        color: #ECFEFF;
        selection-background-color: #0F766E;
        outline: 0;
    }}

    QPushButton#SoftBtn {{
        background: rgba(20, 56, 62, 0.68);
        border: 1px solid rgba(153, 246, 228, 0.30);
        border-radius: 8px;
        color: #CCFBF1;
        padding: 4px 10px;
        font-weight: 600;
        min-height: 22px;
    }}
    QPushButton#SoftBtn:hover {{
        background: rgba(45, 212, 191, 0.32);
        border-color: #5EEAD4;
        color: #FFFFFF;
    }}
    QPushButton#SoftBtn:pressed {{
        background: rgba(13, 148, 136, 0.55);
    }}

    QPushButton#ModeTab {{
        background: rgba(12, 34, 38, 0.52);
        border: 1px solid rgba(153, 246, 228, 0.18);
        border-radius: 9px;
        color: rgba(204, 251, 241, 0.80);
        font-weight: 700;
        padding: 6px 8px;
    }}
    QPushButton#ModeTab:hover {{
        background: rgba(20, 72, 76, 0.62);
        color: #FFFFFF;
    }}
    QPushButton#ModeTab:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 rgba(20, 184, 166, 0.85), stop:1 rgba(56, 189, 248, 0.78));
        border: 1px solid #99F6E4;
        color: #042F2E;
    }}

    QPushButton#PrimaryBtn {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #14B8A6, stop:0.55 #2DD4BF, stop:1 #38BDF8);
        border: 1px solid #99F6E4;
        border-radius: 12px;
        color: #042F2E;
        font-size: 14px;
        font-weight: 800;
        padding: 9px 14px;
    }}
    QPushButton#PrimaryBtn:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #2DD4BF, stop:0.55 #5EEAD4, stop:1 #7DD3FC);
    }}
    QPushButton#PrimaryBtn[running="true"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #F43F5E, stop:1 #FB7185);
        border: 1px solid #FECDD3;
        color: #FFFFFF;
    }}

    QPushButton#RecordBtn {{
        background: rgba(190, 24, 93, 0.55);
        border: 1px solid rgba(251, 113, 133, 0.65);
        border-radius: 8px;
        color: #FFF1F2;
        font-weight: 700;
        padding: 4px 10px;
    }}
    QPushButton#RecordBtn:hover {{
        background: rgba(225, 29, 72, 0.75);
    }}
    QPushButton#RecordBtn[recording="true"] {{
        background: #E11D48;
        border: 1px solid #FECDD3;
        color: #FFFFFF;
    }}

    QPushButton#HotkeyPill {{
        background: rgba(15, 42, 46, 0.78);
        border: 1px solid rgba(94, 234, 212, 0.42);
        border-radius: 7px;
        color: #5EEAD4;
        font-weight: 700;
        padding: 3px 9px;
    }}
    QPushButton#HotkeyPill:hover {{
        background: rgba(20, 184, 166, 0.30);
        color: #FFFFFF;
    }}

    QTableWidget {{
        background: rgba(5, 16, 20, 0.75);
        border: 1px solid rgba(153, 246, 228, 0.22);
        border-radius: 8px;
        gridline-color: rgba(153, 246, 228, 0.12);
        color: #ECFEFF;
        selection-background-color: rgba(20, 184, 166, 0.38);
    }}
    QHeaderView::section {{
        background: rgba(12, 34, 38, 0.90);
        color: #99F6E4;
        border: none;
        border-bottom: 1px solid rgba(153, 246, 228, 0.22);
        padding: 3px 4px;
        font-size: 11px;
        font-weight: 700;
    }}

    QSlider::groove:horizontal {{
        height: 4px;
        background: rgba(153, 246, 228, 0.25);
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 12px;
        height: 12px;
        margin: -4px 0;
        border-radius: 6px;
        background: #5EEAD4;
        border: 1px solid #042F2E;
    }}

    QCheckBox {{
        spacing: 6px;
        color: #CCFBF1;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid rgba(94, 234, 212, 0.55);
        background: rgba(7, 20, 24, 0.85);
    }}
    QCheckBox::indicator:checked {{
        background: #14B8A6;
        border-color: #99F6E4;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(94, 234, 212, 0.35);
        border-radius: 3px;
        min-height: 20px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    """
