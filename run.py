"""LabFlow 一键启动脚本。

自动建表、首次写入模拟数据，然后启动 Uvicorn；无需手工重复初始化命令。
"""
from __future__ import annotations

import argparse
import os
import socket
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app.core.config import APP_TITLE
from app.db import init_db
from scripts.seed_data import seed


def is_port_free(host: str, port: int) -> bool:
    """尝试绑定本地端口，判断是否可以启动服务。"""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
            return True
        except OSError:
            return False


def choose_port(host: str, requested: int) -> int:
    """优先使用请求的端口；被占用时自动尝试后续 20 个端口。"""
    for port in range(requested, requested + 21):
        if 1 <= port <= 65535 and is_port_free(host, port):
            return port
    raise OSError(f"端口 {requested}—{requested + 20} 均被占用，请关闭占用程序或使用 --port 指定端口")


def open_browser_when_ready(home_url: str, health_url: str) -> None:
    """后台等待健康检查通过后打开默认浏览器，不阻塞服务启动。"""
    for _ in range(80):
        try:
            with urllib.request.urlopen(health_url, timeout=0.4) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(0.25)
    webbrowser.open(home_url)


def main() -> None:
    parser = argparse.ArgumentParser(description="启动 LabFlow 本地服务")
    parser.add_argument("--host", default=os.getenv("LABFLOW_HOST", "127.0.0.1"))
    parser.add_argument("--port", default=int(os.getenv("LABFLOW_PORT", "8000")), type=int)
    parser.add_argument("--reload", action="store_true", help="开发时自动重载代码")
    parser.add_argument("--open-browser", action="store_true", help="服务就绪后自动打开默认浏览器")
    args = parser.parse_args()
    init_db()
    seed()
    actual_port = choose_port(args.host, args.port)
    if actual_port != args.port:
        print(f"提示：端口 {args.port} 已被占用，已自动改用端口 {actual_port}。")
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    home_url = f"http://{display_host}:{actual_port}/"
    health_url = f"http://{display_host}:{actual_port}/health"
    print(f"\n{APP_TITLE}")
    print(f"系统首页：{home_url}")
    print(f"接口文档：http://{display_host}:{actual_port}/docs")
    print("本窗口是服务运行窗口，使用期间请保持开启；停止请按 Ctrl+C。\n")
    if args.open_browser and os.getenv("LABFLOW_NO_BROWSER") != "1":
        threading.Thread(
            target=open_browser_when_ready,
            args=(home_url, health_url),
            daemon=True,
        ).start()
    uvicorn.run("app.main:app", host=args.host, port=actual_port, reload=args.reload)


if __name__ == "__main__":
    main()
