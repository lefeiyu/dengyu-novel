"""Start both applications with disposable storage and OS-assigned ports."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import socket
from subprocess import Popen
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.request import urlopen


def start(stack, directory, name, check):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        proc = stack.enter_context(Popen(
            [sys.executable, "-m", "uvicorn", f"backend.{name}:app", "--fd",
             str(sock.fileno()), "--log-level", "warning"],
            cwd=directory, pass_fds=(sock.fileno(),),
            env={**os.environ, "STORYFORGE_DB": str(directory / "test.db")},
        ))
        stack.callback(proc.terminate)
    deadline = monotonic() + 15
    while proc.poll() is None and monotonic() < deadline:
        try:
            with urlopen(url + check, timeout=1) as response:
                if response.status == 200:
                    return url
        except OSError:
            sleep(.1)
    raise RuntimeError(f"{name} failed to start")


if __name__ == "__main__":
    from tests.smoke_reader import smoke

    with TemporaryDirectory() as temp, ExitStack() as stack:
        root = Path(temp)
        (root / "backend").mkdir()
        for path in Path("backend").glob("*.py"):
            shutil.copy(path, root / "backend")
        shutil.copytree("frontend", root / "frontend")
        reader = start(stack, root, "reader", "/api/reader/works")
        creator = start(stack, root, "creator", "/api/health")
        smoke(creator, reader)
        from tests.unified import check_site
        site = start(stack, root, "main", "/api/health")
        check_site(site, reader)
