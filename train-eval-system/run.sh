#!/bin/sh
# 智能实训评价系统 —— 银河麒麟 / LoongArch (及任意 Linux) 一键启动
set -e
cd "$(dirname "$0")"
PORT="${1:-8000}"

python3 -c 'import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)' || {
  echo "[错误] 需要 Python 3.9 及以上版本，当前为：$(python3 -V 2>&1)"
  echo "       麒麟上可执行：sudo dnf install -y python3 python3-pip python3-devel"
  exit 1
}

ARCH="$(uname -m)"
REQ="requirements.txt"
if [ "$ARCH" = "loongarch64" ]; then
  REQ="requirements-loongarch.txt"
  echo "[提示] 检测到 LoongArch 架构，将使用 requirements-loongarch.txt（纯 Python 依赖，避开 pydantic-core 的 Rust 编译）"
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/3] 创建虚拟环境..."
  python3 -m venv .venv
  echo "[2/3] 安装依赖：$REQ（使用清华镜像，内网可自行替换为离线 wheels）..."
  .venv/bin/pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null 2>&1 || \
    .venv/bin/pip install --upgrade pip >/dev/null 2>&1 || true
  if ! .venv/bin/pip install -r "$REQ" -i https://pypi.tuna.tsinghua.edu.cn/simple; then
    echo "[警告] 清华镜像连接失败，改用阿里云镜像重试..."
    if ! .venv/bin/pip install -r "$REQ" -i https://mirrors.aliyun.com/pypi/simple; then
      echo "[警告] 阿里云镜像也失败，改用官方源重试（可能较慢）..."
      .venv/bin/pip install -r "$REQ"
    fi
  fi
fi

echo "[3/3] 启动服务： http://0.0.0.0:${PORT}"
exec .venv/bin/python run.py "$PORT"
