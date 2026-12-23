"""Real X input through xdotool: the cursor on camera is the real X cursor.

Paths and typing run as one xdotool *script* each (`xdotool -`, one command per line), so
an eased move of 60 steps costs one process, and timing comes from xdotool's own `sleep`.
Typing uses `key` with keysym names, one character per line, so any character (spaces,
quotes, unicode) gets through without shell or xdotool quoting problems.

`XDo(runner=...)` takes a runner for tests: a callable `(argv, stdin_text) -> None`.
"""

from __future__ import annotations

import os
import random
import subprocess
from collections.abc import Callable, Sequence

from . import cursor

Runner = Callable[[list[str], str | None], None]

#: Characters whose X keysym name isn't the character itself.
KEYSYMS = {
    " ": "space", "\n": "Return", "\t": "Tab",
    "!": "exclam", '"': "quotedbl", "#": "numbersign", "$": "dollar", "%": "percent",
    "&": "ampersand", "'": "apostrophe", "(": "parenleft", ")": "parenright",
    "*": "asterisk", "+": "plus", ",": "comma", "-": "minus", ".": "period", "/": "slash",
    ":": "colon", ";": "semicolon", "<": "less", "=": "equal", ">": "greater",
    "?": "question", "@": "at", "[": "bracketleft", "\\": "backslash", "]": "bracketright",
    "^": "asciicircum", "_": "underscore", "`": "grave", "{": "braceleft", "|": "bar",
    "}": "braceright", "~": "asciitilde",
}


def keysym(ch: str) -> str:
    """The X keysym name for one character."""
    if ch in KEYSYMS:
        return KEYSYMS[ch]
    if ch.isascii() and ch.isalnum():
        return ch
    return f"U{ord(ch):04X}"


def _subprocess_runner(display: str | None) -> Runner:
    env = dict(os.environ)
    if display:
        env["DISPLAY"] = display

    def run(argv: list[str], stdin: str | None) -> None:
        r = subprocess.run(argv, input=stdin, text=True, env=env, capture_output=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"{' '.join(argv)} failed ({r.returncode}): {r.stderr.strip()[:500]}")

    return run


def _fmt(s: float) -> str:
    return f"{max(0.0, s):.4f}"


class XDo:
    """xdotool on one display. Coordinates are screen device pixels."""

    def __init__(self, display: str | None = None, *, runner: Runner | None = None,
                 rng: random.Random | None = None, screen: tuple[int, int] = (1920, 1080)):
        self.display = display
        self.run = runner or _subprocess_runner(display)
        self.rng = rng or random.Random()
        self.screen = screen
        self.pos: tuple[int, int] = (screen[0] // 2, screen[1] // 2)

    def script(self, lines: Sequence[str]) -> None:
        if lines:
            self.run(["xdotool", "-"], "\n".join(lines) + "\n")

    # -- pointer -----------------------------------------------------------------------

    def warp(self, x: int, y: int) -> None:
        """Jump without a path (off camera only)."""
        self.script([f"mousemove {x} {y}"])
        self.pos = (x, y)

    def move_lines(self, x: int, y: int, duration: float | None = None) -> list[str]:
        lines = []
        for st in cursor.path(self.pos, (x, y), self.rng, duration=duration, bounds=self.screen):
            lines.append(f"mousemove {st.x} {st.y}")
            if st.dt > 0:
                lines.append(f"sleep {_fmt(st.dt)}")
        self.pos = (x, y)
        return lines

    def move(self, x: int, y: int, duration: float | None = None) -> None:
        self.script(self.move_lines(x, y, duration))

    def click(self, button: int = 1, *, double: bool = False) -> None:
        if double:
            self.script([f"click {button}", f"sleep {_fmt(self.rng.uniform(0.08, 0.14))}", f"click {button}"])
        else:
            self.script([f"mousedown {button}", f"sleep {_fmt(self.rng.uniform(0.05, 0.09))}", f"mouseup {button}"])

    def down(self, button: int = 1) -> None:
        self.script([f"mousedown {button}"])

    def up(self, button: int = 1) -> None:
        self.script([f"mouseup {button}"])

    def wheel(self, ticks: int) -> None:
        """Positive ticks scroll down (button 5), negative up (button 4)."""
        b = 5 if ticks > 0 else 4
        lines = []
        for i in range(abs(ticks)):
            lines.append(f"click {b}")
            if i + 1 < abs(ticks):
                lines.append(f"sleep {_fmt(self.rng.uniform(0.05, 0.08))}")
        self.script(lines)

    # -- keyboard ----------------------------------------------------------------------

    def key(self, keys: str) -> None:
        """A key or chord in xdotool syntax ("Return", "ctrl+a"); several separated by spaces."""
        self.script([f"key --clearmodifiers {k}" for k in keys.split()])

    def type_lines(self, text: str, delays: Sequence[float] | None = None) -> list[str]:
        delays = list(delays) if delays is not None else cursor.typing_delays(text, self.rng)
        lines = []
        for ch, d in zip(text, delays):
            lines.append(f"key {keysym(ch)}")
            lines.append(f"sleep {_fmt(d)}")
        return lines

    def type(self, text: str, delays: Sequence[float] | None = None) -> None:
        self.script(self.type_lines(text, delays))
