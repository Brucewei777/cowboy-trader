# -*- coding: utf-8 -*-
"""程序入口：`python MainUI.py`。

界面实现已拆分到 `ui/` 包：
- `ui/theme.py`      深色终端主题
- `ui/charts.py`     自绘分时图 / 日 K 线 / 迷你走势（QPainter，无 matplotlib）
- `ui/widgets.py`    盘口、资产、下单、委托/成交/持仓、大盘面板
- `ui/main_window.py` 主窗口与交互逻辑
"""
import sys

from PySide6.QtWidgets import QApplication

from ui import theme
from ui.main_window import StockTraderUI


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    theme.apply_theme(app)
    window = StockTraderUI()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
