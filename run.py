"""
一键启动脚本

用法:
    python run.py              # 启动后端服务 (端口 8000)
    python run.py --frontend   # 构建并启动前端 (端口 5173)
    python run.py --all        # 同时启动前后端

首次运行前:
    pip install -r requirements.txt
    cd frontend && npm install
"""
import subprocess
import sys
import os
import shutil
import time
from pathlib import Path


def _find_npm() -> str:
    """自动查找 npm 可执行文件路径"""
    # 1. 先尝试 PATH 中的 npm
    npm = shutil.which("npm")
    if npm:
        return npm
    # 2. 常见 Node.js 安装路径
    candidates = [
        r"D:\vscode\node\npm.cmd",
        r"D:\nodejs\npm.cmd",
        r"C:\Program Files\nodejs\npm.cmd",
        r"C:\Program Files (x86)\nodejs\npm.cmd",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    # 3. 从 node 路径推断
    node = shutil.which("node")
    if node:
        npm_path = Path(node).parent / "npm.cmd"
        if npm_path.exists():
            return str(npm_path)
    return "npm"  # 兜底


def main():
    args = sys.argv[1:]
    run_frontend = "--frontend" in args or "--all" in args
    run_backend = not args or "--all" in args or "--backend" in args

    root = Path(__file__).parent
    npm = _find_npm()

    processes = []

    if run_backend:
        print("[Backend] 启动 FastAPI 服务 (端口 8000)...")
        p = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app",
             "--host", "0.0.0.0", "--port", "8000", "--reload"],
            cwd=str(root),
        )
        processes.append(("Backend", p))
        time.sleep(2)

    if run_frontend:
        frontend_dir = root / "frontend"
        if not (frontend_dir / "node_modules").exists():
            print(f"[Frontend] 安装依赖 (npm: {npm})...")
            subprocess.run([npm, "install"], cwd=str(frontend_dir), check=True)

        print(f"[Frontend] 启动 Vite 开发服务器 (端口 5173)...")
        p = subprocess.Popen(
            [npm, "run", "dev"],
            cwd=str(frontend_dir),
        )
        processes.append(("Frontend", p))

    print("\n" + "=" * 50)
    if run_backend:
        print("  Backend API:  http://localhost:8000")
        print("  API 文档:     http://localhost:8000/docs")
    if run_frontend:
        print("  Frontend:     http://localhost:5173")
    print("=" * 50 + "\n")

    try:
        for name, p in processes:
            p.wait()
    except KeyboardInterrupt:
        print("\n正在关闭...")
        for name, p in processes:
            p.terminate()
        print("已关闭")


if __name__ == "__main__":
    main()