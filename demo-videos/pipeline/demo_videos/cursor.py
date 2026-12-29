"""Human-looking pointer paths and typing rhythm (pure functions, no display needed).

Everything here is deterministic for a given `random.Random`, so the recorder seeds one RNG
per take (from the take id) and tests can pin the output.

- `path(start, end, rng)`: an eased, slightly curved path from one screen point to another,
  as `(x, y, dt)` steps for xdotool (dt = seconds to sleep *after* moving to the point).
- `move_duration(distance)`: how long a move takes (Fitts-like: longer moves take longer,
  but sub-linearly), 0.25-1.1 s.
- `dwell(rng)`: the pause between arriving on a target and pressing, 0.15-0.30 s.
- `typing_delays(text, rng)`: per-character delays at 12-18 characters/s, with jitter, a
  little extra after spaces and punctuation.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass

#: Steps per second along a path (xdotool moves; 60 Hz is smooth at 30 fps capture).
PATH_HZ = 60
MOVE_MIN_S = 0.25
MOVE_MAX_S = 1.1
DWELL_MIN_S = 0.15
DWELL_MAX_S = 0.30
CPS_MIN = 12.0
CPS_MAX = 18.0

Point = tuple[int, int]


@dataclass(frozen=True)
class Step:
    x: int
    y: int
    dt: float  # seconds to wait after reaching (x, y)


def ease_in_out(t: float) -> float:
    """Minimum-jerk easing (10t^3 - 15t^4 + 6t^5): zero velocity and acceleration at both
    ends, which is what a hand on a mouse looks like."""
    t = min(1.0, max(0.0, t))
    return t * t * t * (10 - 15 * t + 6 * t * t)


def move_duration(distance: float) -> float:
    """Seconds for a move of `distance` device pixels."""
    if distance <= 1:
        return 0.0
    d = MOVE_MIN_S + 0.12 * math.log2(1 + distance / 40)
    return min(MOVE_MAX_S, max(MOVE_MIN_S, d))


def dwell(rng: random.Random) -> float:
    """The pause on a target before pressing."""
    return rng.uniform(DWELL_MIN_S, DWELL_MAX_S)


def path(start: Point, end: Point, rng: random.Random, *, duration: float | None = None,
         hz: int = PATH_HZ, bounds: Point = (1920, 1080)) -> list[Step]:
    """Steps from `start` to `end` (exclusive of start, ending exactly at `end`).

    The path is a quadratic Bezier with its control point pushed sideways by up to 8% of the
    distance (a gentle arc, not a straight robot line), traversed with minimum-jerk easing.
    Points are clamped to the screen."""
    sx, sy = start
    ex, ey = end
    dist = math.hypot(ex - sx, ey - sy)
    if dist < 1:
        return [Step(ex, ey, 0.0)] if (sx, sy) != (ex, ey) else []
    dur = move_duration(dist) if duration is None else duration
    n = max(2, round(dur * hz))
    # sideways offset of the control point
    bend = rng.uniform(-0.08, 0.08) * dist
    nx, ny = -(ey - sy) / dist, (ex - sx) / dist
    cx, cy = (sx + ex) / 2 + nx * bend, (sy + ey) / 2 + ny * bend
    w, h = bounds
    steps: list[Step] = []
    last: Point | None = None
    for i in range(1, n + 1):
        t = ease_in_out(i / n)
        x = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * ex
        y = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * ey
        p = (min(w - 1, max(0, round(x))), min(h - 1, max(0, round(y))))
        if i == n:
            p = (ex, ey)
        if p == last and i != n:
            # merge the time into the previous step instead of emitting a no-op move
            if steps:
                prev = steps[-1]
                steps[-1] = Step(prev.x, prev.y, prev.dt + dur / n)
            continue
        steps.append(Step(p[0], p[1], dur / n if i != n else 0.0))
        last = p
    return steps


def path_duration(steps: Sequence[Step]) -> float:
    return sum(s.dt for s in steps)


def typing_delays(text: str, rng: random.Random, *, cps_min: float = CPS_MIN,
                  cps_max: float = CPS_MAX) -> list[float]:
    """Seconds to wait after each character of `text`.

    A base rate is drawn once per call in [cps_min, cps_max]; each character gets +-35%
    jitter, and characters after a space or punctuation get a little extra (a word break).
    The average rate stays within [cps_min, cps_max]: the result is rescaled if the jitter
    pushed it out."""
    if not text:
        return []
    rate = rng.uniform(cps_min + 0.5, cps_max - 0.5)
    base = 1.0 / rate
    out = []
    for i, ch in enumerate(text):
        d = base * rng.uniform(0.65, 1.35)
        if ch in " ,.;:" or (i + 1 < len(text) and text[i + 1] == " "):
            d *= 1.15
        out.append(d)
    total = sum(out)
    lo, hi = len(text) / cps_max, len(text) / cps_min
    if total < lo or total > hi:
        target = min(hi, max(lo, total))
        out = [d * target / total for d in out]
    return out
