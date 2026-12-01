"""启动入口：python run.py [端口]
Windows 与 麒麟/LoongArch 通用（同一套代码，仅解释器不同）

改进入口（针对 Windows 实机部署常见故障）：
  1. 端口被占用时自动向后寻找可用端口，不再直接崩溃；
  2. 设置环境变量 NO_BROWSER=1 或传 --no-browser 可禁止自动打开浏览器
     （服务器/远程桌面场景常用）。
"""
import os
import socket
import sys
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn  # noqa: E402

from app.main import app  # noqa: E402


def port_free(port):
    """检测端口是否可绑定（Windows / Linux 行为一致）"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def pick_port(start, tries=20):
    """从 start 开始向后找第一个可用端口"""
    for p in range(start, start + tries):
        if port_free(p):
            return p
    raise SystemExit(
        f"[错误] {start}~{start + tries - 1} 端口全部被占用。\n"
        f"        请手动指定一个空闲端口，例如： python run.py 8899"
    )


def open_browser(port):
    try:
        webbrowser.open(f"http://127.0.0.1:{port}")
    except Exception:
        pass


if __name__ == "__main__":
    args = sys.argv[1:]
    no_browser = os.environ.get("NO_BROWSER", "").strip() not in ("", "0", "false", "False")
    args = [a for a in args if a.strip()]
    if "--no-browser" in args:
        no_browser = True
        args.remove("--no-browser")

    raw_port = args[0] if args else os.environ.get("PORT", "8000")
    try:
        want = int(str(raw_port).strip())
        if not (1 <= want <= 65535):
            raise ValueError("端口超出范围")
    except (TypeError, ValueError):
        # 启动脚本里端口变量写错（例如把 !PORT! 写成 !PORT%）时，不要让服务直接崩
        print(f"[警告] 端口参数无效：{raw_port!r}，已回退到默认 8000")
        want = 8000

    port = pick_port(want)
    if port != want:
        print(f"[提示] 端口 {want} 已被占用，自动切换到 {port}")

    print("=" * 58)
    print("  智能实训评价系统  ——  基于大模型技术的实训成果检查评价平台")
    print(f"  访问地址： http://127.0.0.1:{port}")
    print(f"  局域网访问： http://<本机IP>:{port}")
    print("  提示：按 Ctrl+C 停止服务")
    if no_browser:
        print("  提示：已禁用自动打开浏览器（NO_BROWSER）")
    print("=" * 58)

    if not no_browser:
        threading.Timer(1.2, lambda: open_browser(port)).start()

    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
