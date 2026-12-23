"""The `demo` object that scene scripts drive.

A scene script (`videos/<video>/scenes/<scene>.py`) defines:

    def setup(demo: Demo, vars: dict) -> None:   # optional; runs off camera (no capture)
        ...

    def run(demo: Demo, vars: dict) -> None:     # recorded
        demo.beat("open-view")
        demo.click(demo.page.get_by_role("button", name="Add Team"))
        ...

`vars` holds the scene's settings and seed data (base URL, the signed-in user, ...).
The script imports nothing from the pipeline: everything goes through `demo`.

Targets are Playwright locators (`demo.page.get_by_role(...)`, preferred) or selector strings.
The implementation enforces, before every pointer action:

- the target resolves to exactly one element, is visible and inside the viewport (scrolling
  it into view first is the script's job: use `scroll`);
- a hit test at the point the cursor will click lands on the target or a descendant, so a
  dialog or overlay covering it fails the action instead of clicking the wrong thing;

and, for waits:

- a wait that is visible on camera (outside `hidden()`) longer than `MAX_VISIBLE_WAIT_S` fails
  the take with `TakeFailed`. Pointer actions wait for their target too (it may still be
  appearing), within the same limit.

In a dry run there is no capture, and actions with `submits=True` are logged but not
performed (the cursor still travels to the target and the hit test still runs), so a script
can be rehearsed against the live stack without changing its data.

Every action appends one line to the take's `events.jsonl` (format in pipeline/FORMATS.md).
`setup` runs with logging off and the visible-wait limit off (nothing is filmed).

Elements inside iframes are not supported as pointer targets yet.
"""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Union
from urllib.parse import urlparse

from . import cursor
from .events import EventLog

if TYPE_CHECKING:  # playwright is a runtime dependency of the recorder only
    from playwright.sync_api import Locator, Page

    from .xdo import XDo

    Target = Union[Locator, str]
else:
    Target = Any
    Page = Any

MAX_VISIBLE_WAIT_S = 3.0
#: Off camera (setup, hidden spans), pointer actions wait this long for their target.
OFFCAMERA_TARGET_WAIT_S = 15.0
#: `expect` settles for at most this long.
EXPECT_SETTLE_S = 1.0
POLL_S = 0.1
#: `scroll(by=)` stops once the position hasn't moved for this long (the end of the page). A
#: busy renderer can take most of a second to apply the first wheel ticks, so 4 ticks (0.4 s)
#: without movement isn't enough: the blueprint injects take on the site stopped at 0 px.
SCROLL_STUCK_S = 1.5


class TakeEnded(BaseException):
    """Raised by `Demo.beat()` at the first of a scene's trailing `cut: true` beats: the take
    ends there, and the script's later actions don't run. A BaseException, so a script's own
    `except Exception` doesn't swallow it; the recorder treats it as a normal end of `run`."""

    def __init__(self, beat: str):
        super().__init__(f"take ended at cut beat {beat!r}")
        self.beat = beat


class TakeFailed(Exception):
    """The take can't be used (a rule above was broken, an expectation failed, ...).
    The message says which action, which beat, and why."""


# -- hit testing (pure apart from the page/locator calls, so it can run against a fake) ----

#: Runs in the page with the target element: is the topmost element at (x, y) the target
#: or inside it (through shadow roots)? If not, describe what covers it.
HIT_TEST_JS = """(el, [x, y]) => {
  let hit = document.elementFromPoint(x, y);
  while (hit && hit.shadowRoot) {
    const inner = hit.shadowRoot.elementFromPoint(x, y);
    if (!inner || inner === hit) break;
    hit = inner;
  }
  if (!hit) return {ok: false, covering: null};
  for (let n = hit; n; n = n.parentNode || n.host) { if (n === el) return {ok: true, covering: null}; }
  let d = hit.tagName.toLowerCase();
  if (hit.id) d += '#' + hit.id;
  if (hit.classList && hit.classList.length) d += '.' + Array.from(hit.classList).slice(0, 3).join('.');
  const label = (hit.getAttribute('aria-label') || hit.textContent || '').trim().slice(0, 40);
  if (label) d += ' "' + label + '"';
  return {ok: false, covering: d};
}"""

VIEWPORT_JS = "() => [window.innerWidth, window.innerHeight]"


@dataclass
class Box:
    x: float
    y: float
    width: float
    height: float

    @classmethod
    def of(cls, d: dict[str, float]) -> Box:
        return cls(d["x"], d["y"], d["width"], d["height"])

    def close_to(self, other: Box | None, tol: float = 1.0) -> bool:
        return other is not None and all(abs(a - b) <= tol for a, b in (
            (self.x, other.x), (self.y, other.y), (self.width, other.width), (self.height, other.height)))


#: scroll(center=True): where the middle of the target should end up, as fractions of the
#: viewport height (a little above the middle, below the apps' headers).
CENTER_BAND = (0.3, 0.6)
#: ... and where the top of a target taller than half the viewport should end up.
TALL_TOP_BAND = (0.08, 0.3)


def centering_direction(box: Box, vh: float) -> int:
    """The wheel direction that moves `box` toward the middle of the screen (1 down, -1 up),
    or 0 when it's there (scroll(center=True))."""
    if box.height > vh / 2:
        lo, hi = TALL_TOP_BAND
        y = box.y
    else:
        lo, hi = CENTER_BAND
        y = box.y + box.height / 2
    if y > hi * vh:
        return 1
    if y < lo * vh:
        return -1
    return 0


def in_view(box: Box, vw: float, vh: float) -> tuple[bool, tuple[float, float, float, float]]:
    """Is the box on screen? Returns (ok, visible part as x0, y0, x1, y1).

    Along each axis the box must be wholly inside the viewport; a box bigger than the
    viewport along an axis must cover at least half of it (a long list you hover over)."""
    x0, y0 = max(0.0, box.x), max(0.0, box.y)
    x1, y1 = min(vw, box.x + box.width), min(vh, box.y + box.height)
    if x1 <= x0 or y1 <= y0 or box.width <= 0 or box.height <= 0:
        return False, (x0, y0, x1, y1)

    def axis(start, size, lo, hi, view):
        if size <= view:
            return start >= -0.5 and start + size <= view + 0.5
        return (hi - lo) >= view / 2

    ok = axis(box.x, box.width, x0, x1, vw) and axis(box.y, box.height, y0, y1, vh)
    return ok, (x0, y0, x1, y1)


def aim_point(visible: tuple[float, float, float, float], rng: random.Random) -> tuple[float, float]:
    """A point near the middle of the visible part of a target (CSS px): within the central
    30% of each side, so the cursor doesn't always land dead centre."""
    x0, y0, x1, y1 = visible
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    jx, jy = (x1 - x0) * 0.15, (y1 - y0) * 0.15
    return cx + rng.uniform(-jx, jx), cy + rng.uniform(-jy, jy)


def describe(target: Any) -> str:
    """A short readable name for a locator: its selector without the page prefix."""
    s = str(target)
    m = re.search(r"selector='(.*)'>?$", s)
    if m:
        s = m.group(1)
    s = s.replace("internal:", "").replace('\\"', '"')
    s = re.sub(r'"[is](?=\]|$|\s|>>)', '"', s)  # Playwright's case flags: name="Add entry"i]
    return s


def resolve_point(page: Any, loc: Any, *, rng: random.Random, budget_s: float,
                  clock: Callable[[], float] = time.monotonic,
                  sleep: Callable[[float], None] = time.sleep) -> tuple[float, float, str]:
    """Wait (up to `budget_s`) for `loc` to be a single visible, on-screen, stable,
    uncovered element; return a CSS point on it and how long it took as a note. Raises
    TakeFailed with the last reason otherwise."""
    start = clock()
    prev: Box | None = None
    reason = "not checked"
    while True:
        try:
            n = loc.count()
            if n != 1:
                reason = "not found" if n == 0 else f"matches {n} elements"
            elif not loc.is_visible():
                reason = "not visible"
            else:
                raw = loc.bounding_box()
                if raw is None:
                    reason = "has no box"
                else:
                    box = Box.of(raw)
                    vw, vh = page.evaluate(VIEWPORT_JS)
                    ok, vis = in_view(box, vw, vh)
                    if not ok:
                        reason = (f"is off screen (box {box.x:.0f},{box.y:.0f} {box.width:.0f}x{box.height:.0f}, "
                                  f"viewport {vw}x{vh}): scroll to it first")
                    elif not box.close_to(prev):
                        reason = "is still moving"
                        prev = box
                    else:
                        x, y = aim_point(vis, rng)
                        hit = loc.evaluate(HIT_TEST_JS, [x, y])
                        if hit.get("ok"):
                            return x, y, f"{clock() - start:.2f}s"
                        cov = hit.get("covering")
                        reason = f"is covered by {cov}" if cov else "is not hit-testable at its centre"
        except TakeFailed:
            raise
        except Exception as e:  # Playwright errors: detached element, navigation, ...
            reason = f"could not be checked ({type(e).__name__}: {str(e).splitlines()[0][:200]})"
            prev = None
        if clock() - start >= budget_s:
            raise TakeFailed(f"target {reason}")
        sleep(POLL_S)


# -- the scene API ------------------------------------------------------------------------


class Demo:
    """The scene API. All times are seconds. Pointer actions move the real X cursor along an
    eased path and dwell 0.15-0.30 s before clicking; typing runs at 12-18 characters/s with
    jitter."""

    #: True when recording without capture and skipping `submits=True` actions.
    dry_run: bool = False

    def __init__(self, page: Page, *, xdo: XDo, beats: list[str] | None = None, dry_run: bool = False,
                 cut: Iterable[str] = (), end_at: str | None = None,
                 rng: random.Random | None = None, scale: float = 1.25,
                 offset: tuple[float, float] = (0.0, 0.0),
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self._page = page
        self.xdo = xdo
        self.beats = list(beats) if beats is not None else None
        self.dry_run = dry_run
        self.rng = rng or random.Random()
        self.scale = scale
        self.offset = offset
        self.clock = clock
        self.sleep = sleep
        self.log: EventLog | None = None  # None: off camera (setup)
        self._beat: str | None = None
        self._started: set[str] = set()
        self._hidden = 0
        self._keep = 0
        self.failed: TakeFailed | None = None
        #: `cut: true` beats (video.yaml): their footage, up to the next beat, is hidden, and
        #: they get no `beat` event (so no beat window). `end_at`: the first trailing cut
        #: beat, where the take ends (TakeEnded).
        self.cut = frozenset(cut)
        self.end_at = end_at
        self._cut_open: tuple[int, float, str] | None = None

    # -- recorder hooks ------------------------------------------------------------------

    def start_logging(self, log: EventLog) -> None:
        """Called by the recorder when `run` starts (after the capture's first frame)."""
        self.log = log

    @property
    def offcamera(self) -> bool:
        return self.log is None or self._hidden > 0

    def calibrate(self) -> None:
        """Measure where the page's viewport is on screen (off camera): move the cursor and
        read where the page saw it. Kiosk mode puts it at (0, 0); this catches surprises."""
        p = self._page
        try:
            # Warp off the centre first, so the move to (960, 540) is a real move. Listen only
            # after that: a listener set before it reads the first warp's point instead and
            # shifts every click by (9, 9) screen px, off small targets such as table links.
            self.xdo.warp(951, 531)
            self.sleep(0.05)
            p.evaluate("() => { window.__wt_m = null; addEventListener('mousemove', "
                       "e => { window.__wt_m = [e.clientX, e.clientY]; }, {once: true}); }")
            self.xdo.warp(960, 540)
            for _ in range(20):
                m = p.evaluate("() => window.__wt_m")
                if m:
                    dpr = p.evaluate("() => window.devicePixelRatio")
                    self.scale = float(dpr)
                    self.offset = (960 - m[0] * self.scale, 540 - m[1] * self.scale)
                    return
                self.sleep(0.05)
        except Exception:
            pass

    # -- internals -----------------------------------------------------------------------

    @property
    def page(self) -> Page:
        """The current Playwright page (changes after `new_page`)."""
        return self._page

    def _loc(self, target: Target):
        return self._page.locator(target) if isinstance(target, str) else target

    def _screen(self, x: float, y: float) -> tuple[int, int]:
        w, h = self.xdo.screen
        sx = round(self.offset[0] + x * self.scale)
        sy = round(self.offset[1] + y * self.scale)
        return min(w - 1, max(0, sx)), min(h - 1, max(0, sy))

    def _target_budget(self) -> float:
        return OFFCAMERA_TARGET_WAIT_S if self.offcamera else MAX_VISIBLE_WAIT_S

    @contextmanager
    def _action(self, action: str, detail: dict[str, Any]) -> Iterator[dict[str, Any]]:
        log = self.log
        seq, t0 = log.begin() if log else (None, 0.0)
        beat = self._beat
        try:
            yield detail
        except TakeFailed as e:
            self._fail(e, seq, action, beat)
            raise
        except Exception as e:
            first = str(e).strip().splitlines()[0][:300] if str(e).strip() else type(e).__name__
            tf = TakeFailed(f"beat {beat!r}: {action} failed: {first}")
            self._fail(tf, seq, action, beat)
            raise tf from e
        if log:
            log.write(seq, t0, action, beat, detail)

    def _fail(self, e: TakeFailed, seq: int | None, action: str, beat: str | None) -> None:
        msg = str(e)
        if not msg.startswith("beat "):
            msg = f"beat {beat!r}: {action}: {msg}"
            e.args = (msg,)
        if self.failed is None:
            self.failed = e
            if self.log:
                fseq, t = self.log.begin()
                self.log.write(fseq, t, "fail", beat, {"message": msg, "failed_action": seq})

    def _go_to(self, target: Target, what: str = "target") -> tuple[Any, float, float, int, int]:
        loc = self._loc(target)
        try:
            x, y, _ = resolve_point(self._page, loc, rng=self.rng, budget_s=self._target_budget(),
                                    clock=self.clock, sleep=self.sleep)
        except TakeFailed as e:
            raise TakeFailed(f"{what} {describe(loc)}: {e}") from None
        sx, sy = self._screen(x, y)
        self.xdo.move(sx, sy)
        return loc, x, y, sx, sy

    def _recheck(self, loc: Any, x: float, y: float, what: str = "target") -> tuple[int, int]:
        """Just before pressing: still the target under the cursor? If it moved, aim again."""
        try:
            hit = loc.evaluate(HIT_TEST_JS, [x, y])
        except Exception:
            hit = {"ok": False}
        if hit.get("ok"):
            return self.xdo.pos
        _, x, y, sx, sy = self._go_to(loc, what)
        self.sleep(cursor.dwell(self.rng))
        return sx, sy

    # -- structure ---------------------------------------------------------------------

    def beat(self, id: str) -> None:
        """Start beat `id` (a beat id from the scene in video.yaml). The beat runs until the
        next `beat()` or the end of `run`. Each manifest beat must be started exactly once,
        in manifest order; `demo-videos validate` checks this statically."""
        if self.log is None:
            raise TakeFailed(f"beat({id!r}) called in setup: beats belong in run()")
        seq, t = self.log.begin()
        if self.beats is not None and id not in self.beats:
            e = TakeFailed(f"beat {id!r} is not a beat of this scene ({', '.join(self.beats)})")
            self._fail(e, seq, "beat", self._beat)
            raise e
        if id in self._started:
            e = TakeFailed(f"beat {id!r} started twice")
            self._fail(e, seq, "beat", self._beat)
            raise e
        self.close_cut(t)
        self._started.add(id)
        self._beat = id
        if id == self.end_at:
            raise TakeEnded(id)
        if id in self.cut:
            # off camera until the next beat: a hidden span, written when it closes
            self._cut_open = (seq, t, id)
            self._hidden += 1
            return
        self.log.write(seq, t, "beat", id, {}, t_end=t)

    def close_cut(self, t: float | None = None) -> None:
        """End an open cut beat's hidden span (at the next beat, or when `run` ends)."""
        if self._cut_open is None or self.log is None:
            return
        seq, t0, beat = self._cut_open
        self._cut_open = None
        self._hidden -= 1
        self.log.write(seq, t0, "hidden", beat, {"cut": True}, t_end=self.log.now() if t is None else t)

    @contextmanager
    def _span(self, action: str) -> Iterator[None]:
        log = self.log
        seq, t0 = log.begin() if log else (None, 0.0)
        beat = self._beat
        if action == "hidden":
            self._hidden += 1
        else:
            self._keep += 1
        try:
            yield
        finally:
            if action == "hidden":
                self._hidden -= 1
            else:
                self._keep -= 1
            if log:
                log.write(seq, t0, action, beat, {})

    @contextmanager
    def hidden(self) -> Iterator[None]:
        """Footage inside this span is dropped from the cut (sign-ins, slow loads). Waits
        inside it don't count towards the visible-wait limit."""
        with self._span("hidden"):
            yield

    @contextmanager
    def keep(self) -> Iterator[None]:
        """Footage inside this span is never removed by the freeze cut (for example a
        deliberate pause on a result)."""
        with self._span("keep"):
            yield

    # -- pointer and keyboard ----------------------------------------------------------

    def click(self, target: Target, *, submits: bool = False, button: Literal["left", "right"] = "left",
              double: bool = False) -> None:
        """Move to `target` and click it. `submits=True` marks an action that changes data
        (save, create, delete, launch): it is skipped in dry runs."""
        detail: dict[str, Any] = {"target": describe(self._loc(target)), "submits": submits,
                                  "skipped": bool(submits and self.dry_run), "button": button, "double": double}
        with self._action("click", detail):
            self._click(target, detail, press=not (submits and self.dry_run), button=button, double=double)

    def _click(self, target: Target, detail: dict[str, Any], *, press: bool = True,
               button: str = "left", double: bool = False) -> None:
        loc, x, y, sx, sy = self._go_to(target)
        self.sleep(cursor.dwell(self.rng))
        sx, sy = self._recheck(loc, x, y)
        detail["x"], detail["y"] = sx, sy
        if press:
            self.xdo.click(1 if button == "left" else 3, double=double)

    def hover(self, target: Target, *, dwell_s: float = 0.6) -> None:
        """Move to `target` and rest there for `dwell_s`."""
        detail: dict[str, Any] = {"target": describe(self._loc(target)), "dwell_s": dwell_s}
        with self._action("hover", detail):
            _, _, _, sx, sy = self._go_to(target)
            detail["x"], detail["y"] = sx, sy
            self.sleep(dwell_s)

    def type(self, target: Target | None, text: str, *, clear: bool = False, secret: bool = False) -> None:
        """Click `target` (unless None: type into the focused element) and type `text` with
        human timing. `clear` selects and replaces the existing value. `secret` keeps the
        text out of events.jsonl."""
        detail: dict[str, Any] = {"target": describe(self._loc(target)) if target is not None else None,
                                  "chars": len(text)}
        if secret:
            detail["redacted"] = True
        else:
            detail["text"] = text
        with self._action("type", detail):
            if target is not None:
                self._click(target, detail)
                self.sleep(self.rng.uniform(0.15, 0.3))
            else:
                detail["x"], detail["y"] = self.xdo.pos
            if clear:
                self.xdo.key("ctrl+a")
                self.sleep(self.rng.uniform(0.1, 0.2))
            self.xdo.type(text)

    def key(self, keys: str) -> None:
        """Press a key or chord, xdotool syntax: "Return", "Tab", "ctrl+a"."""
        with self._action("key", {"keys": keys}):
            self.xdo.key(keys)

    _SCROLL_POS_JS = """([x, y]) => {
      let el = document.elementFromPoint(x, y);
      for (; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
        const s = getComputedStyle(el);
        if (/(auto|scroll|overlay)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 1) return el.scrollTop;
      }
      return (document.scrollingElement || document.documentElement).scrollTop;
    }"""

    def scroll(self, target: Target | None = None, *, by: int | None = None, to: Target | None = None,
               ticks: int | None = None, center: bool = False) -> None:
        """Scroll with the mouse wheel: over `target` (default: the page), `by` pixels (positive
        is down), until `to` is fully in view, or exactly `ticks` wheel clicks (positive is
        down; for scrollers whose position the page can't read, such as xterm.js's run output
        in Caster, which scrolls without a native scrollTop).

        With `center=True`, scrolling to `to` goes on until it sits in the middle of the screen
        (CENTER_BAND; a box taller than half the screen: its top in TALL_TOP_BAND), or the page
        can't scroll further. Without it the target can end up on the bottom edge, which looks
        cramped when the narration is about it."""
        if sum(x is not None for x in (by, to, ticks)) != 1:
            raise TakeFailed("scroll needs exactly one of by=, to= or ticks=")
        detail: dict[str, Any] = {"target": describe(self._loc(target)) if target is not None else None,
                                  "dy": by, "to": describe(self._loc(to)) if to is not None else None}
        if ticks is not None:
            detail["ticks"] = ticks
        with self._action("scroll", detail):
            if target is not None:
                loc, cx, cy, _, _ = self._go_to(target)
            else:
                vw, vh = self._page.evaluate(VIEWPORT_JS)
                cx, cy = vw / 2 + self.rng.uniform(-40, 40), vh / 2 + self.rng.uniform(-40, 40)
                self.xdo.move(*self._screen(cx, cy))
            self.sleep(self.rng.uniform(0.1, 0.2))
            start = self._page.evaluate(self._SCROLL_POS_JS, [cx, cy])
            if ticks is not None:
                for _ in range(abs(ticks)):
                    self.xdo.wheel(1 if ticks > 0 else -1)
                    self.sleep(0.1)
            elif to is not None:
                dest = self._loc(to)
                for _ in range(80):
                    raw = dest.bounding_box() if dest.count() == 1 else None
                    if raw is not None:
                        vw, vh = self._page.evaluate(VIEWPORT_JS)
                        b = Box.of(raw)
                        if in_view(b, vw, vh)[0]:
                            break
                        direction = 1 if b.y + b.height / 2 > vh / 2 else -1
                    else:
                        direction = 1
                    self.xdo.wheel(direction)
                    self.sleep(0.12)
                else:
                    raise TakeFailed(f"scrolling did not bring {detail['to']} into view")
                if center:
                    detail["center"] = True
                    last = self._page.evaluate(self._SCROLL_POS_JS, [cx, cy])
                    for _ in range(40):
                        raw = dest.bounding_box() if dest.count() == 1 else None
                        if raw is None:
                            break
                        vw, vh = self._page.evaluate(VIEWPORT_JS)
                        direction = centering_direction(Box.of(raw), vh)
                        if direction == 0:
                            break
                        self.xdo.wheel(direction)
                        self.sleep(0.15)
                        pos = self._page.evaluate(self._SCROLL_POS_JS, [cx, cy])
                        if pos == last:
                            break  # the end of the page: as near the middle as it gets
                        last = pos
            else:
                want = abs(by)
                direction = 1 if by > 0 else -1
                last = start
                still_since = self.clock()
                for _ in range(200):
                    pos = self._page.evaluate(self._SCROLL_POS_JS, [cx, cy])
                    if abs(pos - start) >= want - 30:
                        break
                    if pos != last:
                        still_since = self.clock()
                    elif self.clock() - still_since >= SCROLL_STUCK_S:
                        break  # end of the page (or nothing under the cursor scrolls)
                    last = pos
                    self.xdo.wheel(direction)
                    self.sleep(0.1)
            self.sleep(0.25)  # let smooth scrolling finish
            end = self._page.evaluate(self._SCROLL_POS_JS, [cx, cy])
            detail["dy"] = round(end - start) if by is None else by  # (0 for ticks= in a scroller it can't read)
            detail["scrolled"] = round(end - start)

    def drag(self, source: Target, dest: Target, *, submits: bool = False) -> None:
        """Press on `source`, move along an eased path, release on `dest`."""
        skip = bool(submits and self.dry_run)
        detail: dict[str, Any] = {"source": describe(self._loc(source)), "dest": describe(self._loc(dest)),
                                  "submits": submits, "skipped": skip}
        with self._action("drag", detail):
            dloc = self._loc(dest)
            try:
                dx, dy, _ = resolve_point(self._page, dloc, rng=self.rng, budget_s=self._target_budget(),
                                          clock=self.clock, sleep=self.sleep)
            except TakeFailed as e:
                raise TakeFailed(f"drag destination {describe(dloc)}: {e}") from None
            loc, x, y, sx, sy = self._go_to(source, "drag source")
            self.sleep(cursor.dwell(self.rng))
            detail["from"] = [sx, sy]
            ex, ey = self._screen(dx, dy)
            if not skip:
                self.xdo.down()
                self.sleep(0.12)
                self.xdo.move(sx + 6, sy + 4, duration=0.1)  # start the drag gesture
            self.xdo.move(ex, ey, duration=cursor.move_duration(abs(ex - sx) + abs(ey - sy)) * 1.4)
            self.sleep(cursor.dwell(self.rng))
            if not skip:
                self.xdo.up()
            detail["to"] = [ex, ey]

    def move(self, target: Target | tuple[int, int]) -> None:
        """Move the cursor to a target or to screen coordinates (CSS pixels) without clicking."""
        if isinstance(target, tuple):
            detail: dict[str, Any] = {"target": None}
            with self._action("move", detail):
                sx, sy = self._screen(*target)
                self.xdo.move(sx, sy)
                detail["x"], detail["y"] = sx, sy
        else:
            detail = {"target": describe(self._loc(target))}
            with self._action("move", detail):
                _, _, _, sx, sy = self._go_to(target)
                detail["x"], detail["y"] = sx, sy

    # -- time and state ----------------------------------------------------------------

    def pause(self, seconds: float) -> None:
        """Do nothing on camera for `seconds` (let the viewer read). Counts as footage, so the
        freeze cut may shorten it unless it is inside `keep()`."""
        with self._action("pause", {"seconds": seconds}):
            self.sleep(seconds)

    def wait(self, condition: Target | Callable[[], bool], *, timeout_s: float = 30.0,
             state: Literal["visible", "hidden", "attached", "detached"] = "visible") -> None:
        """Wait for a locator to reach `state`, or for a callable to return True. Outside
        `hidden()`, waiting longer than MAX_VISIBLE_WAIT_S fails the take."""
        is_fn = callable(condition) and not hasattr(condition, "wait_for")
        desc = getattr(condition, "__name__", "callable") if is_fn else describe(self._loc(condition))
        detail: dict[str, Any] = {"condition": desc, "state": state if not is_fn else None}
        with self._action("wait", detail):
            limited = not self.offcamera and timeout_s > MAX_VISIBLE_WAIT_S
            budget = min(timeout_s, MAX_VISIBLE_WAIT_S) if not self.offcamera else timeout_s
            t0 = self.clock()
            ok = False
            if is_fn:
                while True:
                    if condition():
                        ok = True
                        break
                    if self.clock() - t0 >= budget:
                        break
                    self.sleep(POLL_S)
            else:
                try:
                    self._loc(condition).wait_for(state=state, timeout=budget * 1000)
                    ok = True
                except Exception as e:
                    if "Timeout" not in type(e).__name__ and "Timeout" not in str(e):
                        raise
            waited = self.clock() - t0
            detail["waited_s"] = round(waited, 3)
            if not ok:
                if limited:
                    raise TakeFailed(f"waited {MAX_VISIBLE_WAIT_S:.0f} s on camera for {desc} ({state}); "
                                     "a visible wait over 3 s fails the take: move it into hidden() or setup")
                raise TakeFailed(f"timed out after {timeout_s:.0f} s waiting for {desc} ({state})")

    def expect(self, target: Target, *, text: str | None = None, count: int | None = None,
               visible: bool = True) -> None:
        """Assert the page state (no waiting beyond a short settle). Fails the take with a
        message naming the beat if the assertion fails."""
        loc = self._loc(target)
        detail: dict[str, Any] = {"target": describe(loc), "text": text, "count": count, "visible": visible}
        problem = ""
        seq, t0 = self.log.begin() if self.log else (None, 0.0)
        start = self.clock()
        while True:
            try:
                problem = self._expect_problem(loc, text, count, visible)
            except Exception as e:
                problem = f"could not be checked: {str(e).splitlines()[0][:200]}"
            if not problem or self.clock() - start >= EXPECT_SETTLE_S:
                break
            self.sleep(POLL_S)
        detail["ok"] = not problem
        if self.log:
            self.log.write(seq, t0, "expect", self._beat, detail)
        if problem:
            e = TakeFailed(f"beat {self._beat!r}: expect {describe(loc)}: {problem}")
            self._fail(e, seq, "expect", self._beat)
            raise e

    @staticmethod
    def _expect_problem(loc: Any, text: str | None, count: int | None, visible: bool) -> str:
        n = loc.count()
        if count is not None and n != count:
            return f"expected {count} element(s), found {n}"
        if visible:
            if n == 0:
                return "not found"
            if not loc.first.is_visible():
                return "not visible"
        elif n and loc.first.is_visible():
            return "visible, expected hidden"
        if text is not None:
            texts = loc.all_inner_texts() if n else []
            norm = " ".join(text.split())
            if not any(norm in " ".join(t.split()) for t in texts):
                got = "; ".join(" ".join(t.split())[:60] for t in texts[:3]) or "nothing"
                return f"text {text!r} not found (got: {got})"
        return ""

    # -- tabs --------------------------------------------------------------------------

    def new_page(self, trigger: Callable[[], None]) -> Page:
        """Run `trigger` (for example a click on a link that opens a tab), wait for the new
        page, bring it to the front and make it `demo.page`."""
        detail: dict[str, Any] = {"url": None}
        with self._action("new_page", detail):
            budget = 30.0 if self.offcamera else MAX_VISIBLE_WAIT_S
            with self._page.context.expect_page(timeout=budget * 1000) as info:
                trigger()
            page = info.value
            page.wait_for_load_state("domcontentloaded", timeout=budget * 1000)
            page.bring_to_front()
            self._page = page
            detail["url"] = urlparse(page.url).path or "/"
        return self._page
