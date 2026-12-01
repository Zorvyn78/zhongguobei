"""启动入口：python run.py [端口]
Windows 与 麒麟/LoongArch 通用（同一套代码，仅解释器不同）
"""
import os
import sys
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn  # noqa: E402

from app.main import app  # noqa: E402


def open_browser(port):
    try:
        webbrowser.open(f"http://127.0.0.1:{port}")
    except Exception:
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8000))
    print("=" * 58)
    print("  智能实训评价系统  ——  基于大模型技术的实训成果检查评价平台")
    print(f"  访问地址： http://127.0.0.1:{port}")
    print("  提示：按 Ctrl+C 停止服务")
    print("=" * 58)
    threading.Timer(1.2, lambda: open_browser(port)).start()
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
