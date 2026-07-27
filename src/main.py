"""
项目入口 — 负责初始化 + 启动整个系统。

使用方式：
  # 初始化数据库
  python -m src.main --init-db

  # 启动 Gradio 前端（后续实现）
  python -m src.main --serve

  # 运行评测
  python -m src.main --eval
"""
import argparse
from src.config import validate_config
from src.data.database import init_db


def main():
    parser = argparse.ArgumentParser(description="Interview Agent - AI 求职助手")
    parser.add_argument("--init-db", action="store_true", help="初始化数据库")
    parser.add_argument("--serve", action="store_true", help="启动 Gradio 前端")
    parser.add_argument("--eval", action="store_true", help="运行评测")

    args = parser.parse_args()

    # 启动前校验配置
    if not validate_config():
        print("请先配置 .env 文件（参考 .env.example）")
        return

    if args.init_db:
        init_db()
    elif args.serve:
        from src.frontend.app import build_ui
        print("启动 Gradio 前端...")
        demo = build_ui()
        demo.launch(server_name="127.0.0.1", server_port=7860, share=False)
    elif args.eval:
        print("评测模块尚未实现，敬请期待 Week 3")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
