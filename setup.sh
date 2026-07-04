#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

echo "[1/4] 检测 Python3..."
if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
else
    echo "❌ 未检测到 python3，请先安装 Python 3.10+"
    exit 1
fi
"$PYTHON_BIN" --version

echo "[2/4] 检测并安装系统依赖..."
if [ "$(uname -s)" = "Darwin" ]; then
    if command -v brew >/dev/null 2>&1; then
        brew list zbar >/dev/null 2>&1 || brew install zbar || echo "⚠️ zbar 安装失败，请手动安装"
    else
        echo "⚠️ 未检测到 Homebrew，请手动安装 zbar"
    fi
else
    echo "⚠️ 当前非 macOS，跳过系统依赖自动安装"
fi

echo "[3/4] 创建虚拟环境并安装 Python 依赖..."
mkdir -p "01_invoice"
"$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' || {
    echo "❌ 需要 Python 3.10+"
    exit 1
}

"$PYTHON_BIN" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .

echo "[4/4] 依赖自检..."
.venv/bin/python -c "import PIL, cv2, numpy, pyzbar, zxingcpp; print('Python 依赖检查通过')"
.venv/bin/python -m src --help >/dev/null
echo "CLI 安装通过: invoice-qr"

echo ""
echo "✅ 安装完成"
echo "   默认目录: ./01_invoice"
echo "   双击运行: start.command"
echo "   或者: .venv/bin/python -m src scan /path/to/invoices"
