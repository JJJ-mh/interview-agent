"""
Frontend — Gradio 聊天界面。

启动方式：
  python -m src.frontend.app
  或
  python -m src.main --serve
"""

from src.frontend.app import build_ui

__all__ = ["build_ui"]
