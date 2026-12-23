"""events.jsonl writer (format in pipeline/FORMATS.md, section 3).

    log = EventLog(path, origin=t0)       # t0: time.monotonic() of the clip's first frame
    seq, t_start = log.begin()            # when an action starts
    ...
    log.write(seq, t_start, "click", beat, detail)   # when it ends (t_end = now)

`seq` is handed out at the start of an action, so it orders actions by start; lines are
appended (and flushed) when each action ends. Times are rounded to milliseconds.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ACTIONS = frozenset({"beat", "click", "hover", "move", "type", "key", "scroll", "drag", "pause",
                     "wait", "expect", "new_page", "hidden", "keep", "fail"})


class EventLog:
    def __init__(self, path: Path | None, *, origin: float, clock: Callable[[], float] = time.monotonic):
        self.path = path
        self.origin = origin
        self.clock = clock
        self._seq = 0
        self.events: list[dict[str, Any]] = []
        self._fh = open(path, "a", encoding="utf-8") if path is not None else None

    def now(self) -> float:
        return max(0.0, self.clock() - self.origin)

    def begin(self) -> tuple[int, float]:
        seq = self._seq
        self._seq += 1
        return seq, self.now()

    def write(self, seq: int, t_start: float, action: str, beat: str | None,
              detail: dict[str, Any] | None = None, *, t_end: float | None = None) -> dict[str, Any]:
        if action not in ACTIONS:
            raise ValueError(f"unknown action {action!r}")
        end = self.now() if t_end is None else t_end
        ev = {
            "seq": seq,
            "t_start": round(t_start, 3),
            "t_end": round(max(end, t_start), 3),
            "beat": beat,
            "action": action,
            "detail": detail or {},
        }
        self.events.append(ev)
        if self._fh is not None:
            self._fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self._fh.flush()
        return ev

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


def check_events(events: list[dict[str, Any]], duration_s: float | None = None) -> list[str]:
    """Problems with an events list against FORMATS.md (empty when it conforms)."""
    problems: list[str] = []
    seqs = sorted(e.get("seq") for e in events if isinstance(e.get("seq"), int))
    if seqs != list(range(len(events))):
        problems.append("seq is not gapless from 0")
    for e in events:
        where = f"seq {e.get('seq')}"
        if set(e) < {"seq", "t_start", "t_end", "beat", "action", "detail"}:
            problems.append(f"{where}: missing keys")
            continue
        if e["action"] not in ACTIONS:
            problems.append(f"{where}: unknown action {e['action']!r}")
        if not isinstance(e["t_start"], (int, float)) or not isinstance(e["t_end"], (int, float)):
            problems.append(f"{where}: times must be numbers")
            continue
        if e["t_end"] < e["t_start"]:
            problems.append(f"{where}: t_end < t_start")
        if not isinstance(e["detail"], dict):
            problems.append(f"{where}: detail must be an object")
        if e["beat"] is not None and not isinstance(e["beat"], str):
            problems.append(f"{where}: beat must be a string or null")
        if duration_s is not None and e["t_end"] > duration_s + 0.05:
            problems.append(f"{where}: ends after the clip ({e['t_end']} > {duration_s})")
        d = e["detail"]
        for k in ("x", "y"):
            if k in d and d[k] is not None and not (0 <= d[k] < (1920 if k == "x" else 1080)):
                problems.append(f"{where}: {k}={d[k]} is off screen")
        if e["action"] == "beat" and e["t_start"] != e["t_end"]:
            problems.append(f"{where}: a beat event has t_start == t_end")
    return problems
