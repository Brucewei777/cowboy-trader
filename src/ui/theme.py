# -*- coding: utf-8 -*-
"""UI 主题：深色交易终端配色与全局样式表。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

# ---- 基础色板（深色终端）----
BG = "#0B0E14"            # 窗口背景
PANEL = "#121722"         # 卡片背景
PANEL_ALT = "#0F141D"     # 条纹/输入框背景
BORDER = "#1E2633"        # 1px 边框
TEXT = "#D7DEE8"          # 主文字
TEXT_DIM = "#8FA3BF"      # 次级文字
TEXT_MUTED = "#5C6B82"    # 弱化文字
UP = "#F6465D"            # 上涨/买入（A 股红涨）
DOWN = "#0ECB81"          # 下跌/卖出（A 股绿跌）
ACCENT = "#58A6FF"        # 主色（个股线）
GOLD = "#F0B90B"          # 强调（大盘线/均线）
GRID = "#1A2130"          # 网格线
CROSS = "#3B4A63"         # 十字光标

FONT_UI = "Microsoft YaHei UI"
FONT_NUM = "Consolas"


def qcolor(hex_color: str, alpha: int = 255) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(alpha)
    return color


def number_font(size: int = 12, bold: bool = False) -> QFont:
    font = QFont(FONT_NUM, size)
    font.setBold(bold)
    return font


STYLESHEET = f"""
* {{
    font-family: "{FONT_UI}", "Segoe UI", "Microsoft YaHei";
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QWidget#root {{
    background-color: {BG};
}}
QFrame#card {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
}}
QLabel#cardTitle {{
    color: {TEXT_DIM};
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 1px;
    padding: 2px 0px;
}}
QLabel#muted {{ color: {TEXT_MUTED}; }}
QLabel#dim {{ color: {TEXT_DIM}; }}
QLabel#statName {{ color: {TEXT_DIM}; font-size: 13px; }}
QLabel#statValue {{ color: {TEXT}; font-size: 16px; font-family: "{FONT_NUM}"; }}
QLabel#feedback {{ font-size: 12px; color: {TEXT_MUTED}; }}
QFrame#topbar {{
    background-color: {PANEL};
    border-bottom: 1px solid {BORDER};
}}
QLabel#brand {{
    color: {ACCENT};
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 2px;
}}
QLabel#symbol {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#bigPrice {{
    font-family: "{FONT_NUM}";
    font-size: 28px;
    font-weight: 700;
}}
QLabel#change {{
    font-family: "{FONT_NUM}";
    font-size: 14px;
    font-weight: 600;
}}
QPushButton {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 6px 14px;
    color: {TEXT};
}}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton:pressed {{ background-color: #0A0E15; }}
QPushButton:disabled {{ color: {TEXT_MUTED}; border-color: #151B26; }}
QPushButton#buyButton {{
    background-color: {UP}; border: none; color: #FFFFFF;
    font-weight: 600; padding: 6px 12px;
}}
QPushButton#buyButton:hover {{ background-color: #FF5C70; }}
QPushButton#buyButton:pressed {{ background-color: #C7354A; }}
QPushButton#buyButton:disabled {{ background-color: #3A2027; color: #8A8A8A; }}
QPushButton#sellButton {{
    background-color: {DOWN}; border: none; color: #04120C;
    font-weight: 700; padding: 6px 12px;
}}
QPushButton#sellButton:hover {{ background-color: #26E09A; }}
QPushButton#sellButton:pressed {{ background-color: #08A66A; }}
QPushButton#sellButton:disabled {{ background-color: #173A2C; color: #7F8C86; }}
QPushButton#primaryButton {{
    background-color: {ACCENT}; border: none; color: #06121F;
    font-weight: 700; padding: 6px 16px;
}}
QPushButton#primaryButton:hover {{ background-color: #79B8FF; }}
QPushButton#ghostButton {{ background-color: transparent; padding: 4px 8px; }}
QPushButton#stepButton {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 0px;
    font-size: 17px;
    font-weight: 700;
    color: {TEXT};
}}
QPushButton#stepButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton#stepButton:pressed {{ background-color: #0A0E15; }}
QLineEdit {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 5px 8px;
    color: {TEXT};
    font-family: "{FONT_NUM}";
    selection-background-color: #1F6FEB;
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QTableWidget {{
    background-color: {PANEL};
    border: none;
    gridline-color: {GRID};
    selection-background-color: #16233A;
    selection-color: {TEXT};
}}
QTableWidget QTableCornerButton::section {{
    background-color: {PANEL_ALT};
    border: none;
}}
QHeaderView::section {{
    background-color: {PANEL_ALT};
    color: {TEXT_MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 6px;
    font-size: 12px;
}}
QTableWidget::item {{ padding: 4px 6px; font-size: 13px; }}
QMenuBar {{
    background-color: {PANEL};
    border-bottom: 1px solid {BORDER};
    padding: 2px 8px;
}}
QMenuBar::item {{
    background: transparent;
    color: {TEXT_DIM};
    padding: 5px 12px;
    border-radius: 4px;
}}
QMenuBar::item:selected {{ background-color: {PANEL_ALT}; color: {TEXT}; }}
QMenu {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    padding: 4px;
}}
QMenu::item {{ padding: 6px 28px 6px 16px; border-radius: 4px; }}
QMenu::item:selected {{ background-color: #16233A; color: {TEXT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QDialog {{ background-color: {BG}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 4px; }}
QTabBar::tab {{
    background: transparent; color: {TEXT_MUTED};
    padding: 5px 12px; border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QProgressBar {{
    background-color: {PANEL_ALT}; border: none; border-radius: 3px;
    height: 6px; text-align: center;
}}
QProgressBar::chunk {{ background-color: {ACCENT}; border-radius: 3px; }}
QStatusBar {{
    background-color: {PANEL}; border-top: 1px solid {BORDER};
    color: {TEXT_MUTED};
}}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #2A3446; border-radius: 4px; min-height: 24px;
}}
QScrollBar:horizontal {{
    background: transparent; height: 6px; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: #2A3446; border-radius: 3px; min-width: 24px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{
    background-color: {PANEL}; color: {TEXT}; border: 1px solid {BORDER};
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyleSheet(STYLESHEET)
