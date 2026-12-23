"""Bind only to loopback, then open the system browser once ready."""

import socket
import threading
import time
import webbrowser

import uvicorn

from app import app


def main():
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8765))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"

        def show():
            while not server.started:
                time.sleep(0.1)
            print("灯屿已启动  " + url, flush=True)
            webbrowser.open(url)

        threading.Thread(target=show, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
