"""Slides: HTML templates in videos/_shared/slides/ rendered to short clips with motion.

Templates use a small Mustache subset (see `render_template`). A slide is rendered in
headless Chromium (Playwright) by frame stepping: every CSS animation on the page is paused,
then set to each frame's time and screenshotted, and the PNGs are piped to ffmpeg. Only the
animated part is rendered (until the last animation ends); the assembler holds the last frame
for the rest of the slide. The page is served from videos/_shared/ under a fake origin, so
`theme.css`, `sei/` and `../fonts/` resolve and no request leaves the renderer. A request the
renderer can't serve (another origin, or a missing file) fails the slide, so a missing logo or
font never renders silently.
"""

from __future__ import annotations

import html
import math
import mimetypes
import re
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

from . import paths

FPS = 30
WIDTH, HEIGHT = 1920, 1080
ORIGIN = "http://slides.invalid"
#: the longest animation rendered, in seconds (anything later is cut)
MAX_ANIMATION_S = 6.0
#: bump when the renderer's output changes, so slide clips are re-rendered
RENDERER_VERSION = "2"

_TAG = re.compile(r"\{\{\s*([#^/]?)\s*([\w.@-]+)\s*\}\}")


class TemplateError(ValueError):
    pass


def _lookup(stack: list[Any], name: str) -> Any:
    if name == ".":
        return stack[-1]
    for ctx in reversed(stack):
        if isinstance(ctx, dict) and name in ctx:
            return ctx[name]
    return None


def render_template(text: str, vars: dict[str, Any]) -> str:
    """Render a Mustache-subset template. Supported:

    - `{{name}}`: the value, HTML-escaped (missing or null renders as nothing);
    - `{{.}}`: the current item inside a section;
    - `{{#name}}…{{/name}}`: repeated for each item of a list (the item becomes the context,
      so `{{label}}` reads an item's key), rendered once for any other truthy value, skipped
      when the value is missing, false or empty;
    - `{{^name}}…{{/name}}`: rendered only when `name` is missing, false or empty.
    """
    tokens: list[tuple[str, str, int]] = []  # (kind, name|text, pos)
    pos = 0
    for m in _TAG.finditer(text):
        if m.start() > pos:
            tokens.append(("text", text[pos:m.start()], pos))
        tokens.append((m.group(1) or "var", m.group(2), m.start()))
        pos = m.end()
    if pos < len(text):
        tokens.append(("text", text[pos:], pos))

    def parse(i: int, closing: str | None) -> tuple[list, int]:
        nodes: list = []
        while i < len(tokens):
            kind, val, at = tokens[i]
            if kind == "/":
                if val != closing:
                    raise TemplateError(f"unexpected {{{{/{val}}}}} at offset {at}")
                return nodes, i + 1
            if kind in ("#", "^"):
                body, i = parse(i + 1, val)
                nodes.append((kind, val, body))
                continue
            nodes.append((kind, val, None))
            i += 1
        if closing is not None:
            raise TemplateError(f"section {{{{#{closing}}}}} is not closed")
        return nodes, i

    tree, _ = parse(0, None)

    def emit(nodes: list, stack: list[Any]) -> str:
        out = []
        for kind, val, body in nodes:
            if kind == "text":
                out.append(val)
            elif kind == "var":
                v = _lookup(stack, val)
                out.append("" if v is None else html.escape(str(v)))
            elif kind == "#":
                v = _lookup(stack, val)
                if isinstance(v, list):
                    out.extend(emit(body, stack + [item]) for item in v)
                elif v:
                    out.append(emit(body, stack + [v]))
            elif kind == "^":
                if not _lookup(stack, val):
                    out.append(emit(body, stack))
        return "".join(out)

    return emit(tree, [vars])


def slide_html(shared_dir: Path, template: str, vars: dict[str, Any]) -> str:
    return render_template((shared_dir / template).read_text(encoding="utf-8"), vars)


class SlideRenderer:
    """Renders slide clips with one headless Chromium. Use as a context manager; one per
    thread (Playwright's sync API is not thread-safe)."""

    def __init__(self, shared_dir: Path, *, ffmpeg: str | None = None):
        self.shared_dir = Path(shared_dir).resolve()
        self.ffmpeg = ffmpeg or paths.ffmpeg_bin()
        self._pw = None
        self._browser = None
        #: requests of the current slide that could not be served (aborted or 404)
        self.misses: list[str] = []

    def __enter__(self) -> "SlideRenderer":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:  # the `record` extra
            raise RuntimeError("slides need Playwright: install the pipeline with `--extra record`") from e

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True, args=["--font-render-hinting=none"])
        return self

    def __exit__(self, *exc) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def _serve(self, route, page_path: str, page_html: str) -> None:
        url = route.request.url
        if not url.startswith(ORIGIN + "/"):
            if not url.startswith("data:"):
                self.misses.append(url)
            return route.abort()
        rel = url[len(ORIGIN) + 1:].split("?", 1)[0].split("#", 1)[0]
        if rel == page_path:
            return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=page_html)
        f = (self.shared_dir / rel).resolve()
        if not f.is_relative_to(self.shared_dir) or not f.is_file():
            self.misses.append(url)
            return route.fulfill(status=404, body="")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix == ".woff2":
            ctype = "font/woff2"
        route.fulfill(status=200, content_type=ctype, body=f.read_bytes())

    def render(self, template: str, vars: dict[str, Any], max_frames: int, out: Path) -> int:
        """Render `template` with `vars` to `out` (H.264, near lossless, 30 fps), at most
        `max_frames` frames. Returns the number of frames written (at least 1)."""
        page_html = slide_html(self.shared_dir, template, vars)
        self.misses = []
        ctx = self._browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        try:
            page = ctx.new_page()
            page.route("**/*", lambda route: self._serve(route, template, page_html))
            page.goto(f"{ORIGIN}/{template}", wait_until="load")
            page.evaluate("() => document.fonts.ready.then(() => true)")
            page.evaluate("() => Promise.all([...document.images].map(i => i.decode().catch(() => null)))")
            if self.misses:
                raise RuntimeError(f"slide {template}: could not serve {', '.join(sorted(set(self.misses)))}")
            end_ms = page.evaluate(
                """() => {
                    const anims = document.getAnimations();
                    anims.forEach(a => a.pause());
                    let end = 0;
                    for (const a of anims) {
                        const t = a.effect.getComputedTiming().endTime;
                        if (Number.isFinite(t)) end = Math.max(end, t);
                    }
                    return end;
                }"""
            )
            n = max(1, min(max_frames, math.ceil(min(end_ms / 1000, MAX_ANIMATION_S) * FPS) + 1))
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_name(f"{out.stem}.{os.getpid()}-{threading.get_ident()}.part.mp4")
            cmd = [
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png", "-i", "-",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-pix_fmt", "yuv420p",
                "-threads", "2", str(part),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                for i in range(n):
                    page.evaluate("t => document.getAnimations().forEach(a => { a.currentTime = t; })", i * 1000 / FPS)
                    proc.stdin.write(page.screenshot(type="png", animations="allow", caret="hide"))
                proc.stdin.close()
            except BrokenPipeError:
                pass
            err = proc.stderr.read().decode(errors="replace")
            if proc.wait() != 0:
                raise RuntimeError(f"ffmpeg failed encoding slide {template}: {err.strip()[-2000:]}")
            part.replace(out)
            return n
        finally:
            ctx.close()
