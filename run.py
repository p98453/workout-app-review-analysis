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
import time
from pathlib import Path


def main():
    args = sys.argv[1:]
    run_frontend = "--frontend" in args or "--all" in args
    run_backend = not args or "--all" in args or "--backend" in args

    root = Path(__file__).parent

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
            print("[Frontend] 安装依赖...")
            subprocess.run(["npm", "install"], cwd=str(frontend_dir), check=True)

        print("[Frontend] 启动 Vite 开发服务器 (端口 5173)...")
        p = subprocess.Popen(
            ["npm", "run", "dev"],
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