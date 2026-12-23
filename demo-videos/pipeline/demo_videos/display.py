"""A private X display per take: `Xvfb :N -screen 0 1920x1080x24` plus `openbox`.

    with Display() as d:          # picks a free display number
        env = d.env()             # os.environ with DISPLAY=:N
        ...

Without a number, Xvfb picks a free one itself (`-displayfd`), so parallel takes don't
collide.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

WIDTH, HEIGHT, DEPTH = 1920, 1080, 24


class DisplayError(RuntimeError):
    pass


def require(*tools: str) -> None:
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        raise DisplayError(f"missing runtime tools: {', '.join(missing)} (run pipeline/bin/install-runtime.sh)")


class Display:
    def __init__(self, number: int | None = None, *, width: int = WIDTH, height: int = HEIGHT,
                 window_manager: bool = True, log_dir: Path | None = None):
        self.requested = number
        self.number: int | None = None
        self.width, self.height = width, height
        self.window_manager = window_manager
        self.log_dir = log_dir
        self._procs: list[subprocess.Popen] = []
        self._logs: list = []

    @property
    def name(self) -> str:
        assert self.number is not None
        return f":{self.number}"

    def env(self) -> dict[str, str]:
        e = dict(os.environ)
        e["DISPLAY"] = self.name
        e.pop("WAYLAND_DISPLAY", None)
        return e

    def _log(self, name: str):
        if self.log_dir is None:
            return subprocess.DEVNULL
        f = open(self.log_dir / name, "ab")
        self._logs.append(f)
        return f

    def _start_xvfb(self, display_args: list[str], number: int | None, *, pass_fds=(),
                    read_fd: int | None = None, write_fd: int | None = None) -> None:
        proc = subprocess.Popen(
            ["Xvfb", *display_args, "-screen", "0", f"{self.width}x{self.height}x{DEPTH}",
             "-nolisten", "tcp", "-ac", "-dpi", "96", "+extension", "RANDR"],
            stdout=self._log("xvfb.log"), stderr=subprocess.STDOUT, start_new_session=True,
            pass_fds=pass_fds)
        if read_fd is not None:
            os.close(write_fd)
            buf = b""
            deadline = time.monotonic() + 10
            os.set_blocking(read_fd, False)
            while time.monotonic() < deadline and proc.poll() is None and not buf.endswith(b"\n"):
                try:
                    chunk = os.read(read_fd, 64)
                    if chunk:
                        buf += chunk
                        continue
                    break  # EOF
                except BlockingIOError:
                    time.sleep(0.02)
            if buf.strip().isdigit():
                number = int(buf.strip())
        sock = Path(f"/tmp/.X11-unix/X{number}") if number is not None else None
        deadline = time.monotonic() + 10
        while sock and time.monotonic() < deadline and proc.poll() is None and not sock.exists():
            time.sleep(0.05)
        if proc.poll() is not None or sock is None or not sock.exists():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            raise DisplayError(f"Xvfb did not start (exit {proc.returncode}); see xvfb.log")
        self.number = number
        self._procs.append(proc)

    def start(self) -> Display:
        require("Xvfb", *(["openbox"] if self.window_manager else []))
        if self.requested is not None:
            self._start_xvfb([f":{self.requested}"], self.requested)
        else:
            # -displayfd: Xvfb takes the first free number itself (atomically, through its
            # lock file) and writes it to the pipe, so parallel takes never collide.
            r, w = os.pipe()
            try:
                self._start_xvfb(["-displayfd", str(w)], None, pass_fds=(w,), read_fd=r, write_fd=w)
            finally:
                for fd in (r, w):
                    try:
                        os.close(fd)
                    except OSError:
                        pass
        if self.window_manager:
            wm = subprocess.Popen(["openbox", "--sm-disable"], env=self.env(),
                                  stdout=self._log("openbox.log"), stderr=subprocess.STDOUT,
                                  start_new_session=True)
            self._procs.append(wm)
            time.sleep(0.3)
            if wm.poll() is not None:
                self.stop()
                raise DisplayError(f"openbox exited ({wm.returncode})")
        if shutil.which("xsetroot"):
            subprocess.run(["xsetroot", "-cursor_name", "left_ptr", "-solid", "#2b2d30"],
                           env=self.env(), capture_output=True)
        return self

    def stop(self) -> None:
        for p in reversed(self._procs):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        self._procs.clear()
        for f in self._logs:
            f.close()
        self._logs.clear()

    def __enter__(self) -> Display:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
