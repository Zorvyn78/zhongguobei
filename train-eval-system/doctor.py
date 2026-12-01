"""环境自检脚本：python doctor.py

给 Windows 实机部署排障用（麒麟/LoongArch 同样可跑）。
一次性检查 Python 版本、依赖、目录写权限、中文字体、端口占用、
大模型配置与连通性，并给出可直接照做的修复建议。

用法：
  python doctor.py            # 全量检查
  python doctor.py --port 8000  # 额外检查指定端口
  python doctor.py --llm      # 附带测试大模型连通性（会消耗一次 API 调用）
"""
import os
import socket
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PASS, WARN, FAIL = "[ OK ]", "[WARN]", "[FAIL]"
_issues = []


def line(title):
    print("\n" + "-" * 60)
    print(title)
    print("-" * 60)


def ok(msg):
    print(f"{PASS} {msg}")


def warn(msg, hint=""):
    print(f"{WARN} {msg}")
    if hint:
        print(f"       -> {hint}")
    _issues.append(("warn", msg, hint))


def fail(msg, hint=""):
    print(f"{FAIL} {msg}")
    if hint:
        print(f"       -> {hint}")
    _issues.append(("fail", msg, hint))


def check_python():
    line("1. Python 运行环境")
    ok(f"解释器： {sys.executable}")
    ok(f"版本：   {sys.version.split()[0]}")
    ok(f"平台：   {sys.platform} / {os.name}")
    if sys.version_info < (3, 9):
        fail("Python 版本低于 3.9，无法运行", "请安装 Python 3.9 ~ 3.13")
    else:
        ok("版本满足要求（>= 3.9）")
    # Windows 控制台编码提示（中文输出乱码的常见原因）
    enc = (sys.stdout.encoding or "").lower()
    if sys.platform.startswith("win") and enc not in ("utf-8", "utf8"):
        warn(f"控制台编码为 {enc}，中文可能显示为乱码",
             "在 cmd 里执行 chcp 65001，或改用 run.bat 启动（已内置 chcp 65001）")


def check_deps():
    line("2. 关键依赖")
    mods = [
        ("fastapi", "FastAPI 框架"), ("uvicorn", "ASGI 服务器"),
        ("multipart", "python-multipart 文件上传"), ("docx", "python-docx 解析 Word"),
        ("pypdf", "pypdf 解析 PDF"), ("openpyxl", "openpyxl 导出 Excel"),
        ("reportlab", "reportlab 导出 PDF"),
    ]
    missing = []
    for mod, desc in mods:
        try:
            m = __import__(mod)
            ver = getattr(m, "__version__", "") or getattr(m, "version", "") or ""
            ok(f"{desc:<28} {mod} {ver}".rstrip())
        except Exception as e:
            missing.append(mod)
            fail(f"{desc:<28} 导入失败：{type(e).__name__}",
                 f"{mod} 未安装或损坏，请执行： pip install -r requirements.txt")
    if missing:
        print("\n  漏装的模块：", ", ".join(missing))
        print("  修复： .venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        print("        （Linux/麒麟： .venv/bin/python -m pip install -r requirements.txt）")


def check_dirs():
    line("3. 数据目录写权限")
    data = os.path.join(BASE, "data")
    up = os.path.join(data, "uploads")
    for d in (data, up):
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".doctor_probe")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            ok(f"可写： {d}")
        except Exception as e:
            fail(f"不可写： {d}（{type(e).__name__}: {e}）",
                 "检查是否有杀毒软件/安全软件锁定该目录，或以管理员身份运行")
    db = os.path.join(data, "train_eval.db")
    if os.path.exists(db):
        size = os.path.getsize(db)
        ok(f"数据库存在： train_eval.db（{size} 字节）")
        if size == 0:
            warn("数据库文件大小为 0 字节，可能已损坏", "删除 data/train_eval.db 后重启即可自动重建")
    else:
        warn("未发现数据库，首次启动时会自动创建", "")


def check_fonts():
    line("4. 中文字体（PDF 中文是否变方块的关键）")
    try:
        sys.path.insert(0, BASE)
        from app import reports
        path = reports.cn_font()
        if path:
            ok(f"已找到可注册的中文字体：{path}")
        else:
            fail("未找到任何可用中文字体，导出的 PDF 中文会显示为方块",
                 "Windows：确认 C:\\Windows\\Fonts 下有 msyh.ttc 或 simhei.ttf\n"
                 "      麒麟：sudo dnf install -y wqy-zenhei-fonts\n"
                 "      或把任意中文 .ttf/.ttc 放到 data/fonts/ 目录")
    except Exception as e:
        fail(f"字体检测失败：{type(e).__name__}: {e}", "先确认依赖已装好再运行本检查")


def check_port(port):
    line(f"5. 端口 {port} 可用性")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            ok(f"端口 {port} 空闲，可以启动")
        except OSError as e:
            warn(f"端口 {port} 已被占用（{e}）",
                 "run.py 会自动向后寻找可用端口，也可以手动指定： python run.py 8080")


def check_llm(test=False):
    line("6. 大模型配置")
    try:
        sys.path.insert(0, BASE)
        from app import db, llm
    except Exception as e:
        fail(f"无法读取配置：{e}", "先确认依赖已装好")
        return
    cfg = db.load_config()
    print(f"       启用状态： {'已启用' if cfg.get('enabled') else '未启用（将使用本地规则引擎）'}")
    print(f"       Base URL： {cfg.get('base_url')}")
    print(f"       模型名：   {cfg.get('model')}")
    print(f"       API Key：  {'已配置' if cfg.get('api_key') else '未配置'}")
    if not cfg.get("api_key"):
        warn("未配置 API Key，系统会走本地规则引擎（功能完整可用，但无大模型语义评价）",
             "在「系统设置」页填 Key，或设置环境变量 TRAINEVAL_API_KEY")
        return
    if test and cfg.get("enabled"):
        print("       正在测试连通性 ...")
        good, msg = llm.test_connection(cfg)
        (ok if good else warn)(f"连通性测试：{msg}")
    elif not cfg.get("enabled"):
        warn("已填 Key 但未勾选「启用大模型评价」，实际仍走规则引擎",
             "在「系统设置」页勾选启用")


def main():
    port = 8000
    args = sys.argv[1:]
    if "--port" in args:
        try:
            port = int(args[args.index("--port") + 1])
        except Exception:
            pass
    test_llm = "--llm" in args

    print("=" * 60)
    print("  智能实训评价系统 —— 环境自检 (doctor)")
    print("=" * 60)

    check_python()
    check_deps()
    check_dirs()
    check_fonts()
    check_port(port)
    check_llm(test_llm)

    line("检查结论")
    fails = [x for x in _issues if x[0] == "fail"]
    warns = [x for x in _issues if x[0] == "warn"]
    if not fails and not warns:
        print(f"{PASS} 全部检查通过，可以直接启动：run.bat（Windows）/ ./run.sh（麒麟）")
    else:
        if fails:
            print(f"{FAIL} 存在 {len(fails)} 个阻断问题，请按上面的建议修复：")
            for _, m, h in fails:
                print(f"   - {m}")
        if warns:
            print(f"{WARN} 存在 {len(warns)} 个警告，通常不影响启动：")
            for _, m, _h in warns:
                print(f"   - {m}")
    print()
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
