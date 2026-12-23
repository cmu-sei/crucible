"""A local preview page: one static `index.html` of the published builds, from `index.json`.

`demo-videos render --site-only` writes it next to `index.json` in the published directory
(`$DEMO_VIDEOS_PUBLISHED`, default `<root>/.data/published/`), so you can open
`.data/published/index.html` in a browser and watch every build there. Every link is relative to
the published directory.

Plain HTML and CSS, no JavaScript framework, no external assets (the SEI font, Open Sans, is
inlined from `videos/_shared/slides/sei/fonts/`; system fonts if it's missing). Each video's card
folds to its header (the state kept in the browser's localStorage) and its title links to
`#video/<id>`, which unfolds the card and scrolls to it. The platform video comes first
(`PINNED_FIRST`) and shows the Crucible logo as its poster (`POSTER_LOGOS`).

Look: SEI colours as accents on a cool neutral page (Carnegie Red for the brand mark and
failures only, Blue Thread teal for "new", Iron Gray for "old" and secondary text), white
cards, a strong type scale, little text.
"""

from __future__ import annotations

import base64
import json
import os
from html import escape
from pathlib import Path
from typing import Any

FONT_FILE = Path(__file__).resolve().parents[2] / "videos" / "_shared" / "slides" / "sei" / "fonts" / "OpenSans-latin-wght.woff2"


def _font_css() -> str:
    try:
        data = base64.b64encode(FONT_FILE.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return ('@font-face { font-family:"Open Sans"; font-style:normal; font-weight:300 800; font-display:swap; '
            f'src:url(data:font/woff2;base64,{data}) format("woff2"); }}\n')


FONT_CSS = _font_css()

LOGOS = FONT_FILE.parents[2] / "logos"


def _icon_links() -> str:
    """The Crucible mark as the favicon (the files in videos/_shared/slides/logos/): the SVG, a
    32 px PNG for browsers without SVG favicons and a 180 px apple-touch-icon, all inlined as
    data URIs. A missing file just drops its link."""
    links = []
    for rel, name, attrs in (("icon", "crucible-favicon-32.png", 'type="image/png" sizes="32x32"'),
                             ("icon", "crucible-favicon.svg", 'type="image/svg+xml"'),
                             ("apple-touch-icon", "crucible-favicon-180.png", 'sizes="180x180"')):
        try:
            data = base64.b64encode((LOGOS / name).read_bytes()).decode("ascii")
        except OSError:
            continue
        mime = "image/svg+xml" if name.endswith(".svg") else "image/png"
        links.append(f'<link rel="{rel}" {attrs} href="data:{mime};base64,{data}">')
    return "\n".join(links)


ICON_LINKS = _icon_links()

# The Videos tab's order: these video ids first, in this order, then the rest in index.json's
# order. The site decides it (not video.yaml: that file is in the video's content hash, so a
# field there would re-render the video).
PINNED_FIRST = ("platform",)

# Per-video poster overrides: video id -> a logo file in videos/_shared/slides/logos/, shown
# centred on light grey on a 16:9 card, instead of the build's captured
# frame. Site-side only, for the same reason; the build's own poster stays a download.
POSTER_LOGOS = {"platform": "crucible-large.svg"}


def ordered(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`videos` with the PINNED_FIRST ids first (in that order), the rest in their order."""
    rank = {vid: i for i, vid in enumerate(PINNED_FIRST)}
    return sorted(videos, key=lambda v: rank.get(v.get("id"), len(rank)))  # stable


def logo_poster(name: str) -> str | None:
    """A 1920x1080 SVG data URI: the logo `name` (an SVG in LOGOS) 640 px tall, centred on
    the site's light grey (--soft; white would vanish into the white card), at its own aspect
    ratio (a nested <svg>, preserveAspectRatio's default "meet": never stretched). None if the file is missing or not an SVG."""
    try:
        logo = (LOGOS / name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    start = logo.find("<svg")
    if start < 0:
        return None
    logo = logo[start:].replace("<svg", '<svg x="640" y="200" width="640" height="640"', 1)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" width="1920" height="1080">'
           f'<rect width="1920" height="1080" fill="#F1F2F3"/>{logo}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


POSTERS = {vid: uri for vid, name in POSTER_LOGOS.items() if (uri := logo_poster(name))}

CSS = """
:root {
  --ink:#1A1C1F; --ink-2:#45484D; --muted:#6D6E71; --line:#E2E3E5; --soft:#F1F2F3; --bg:#F5F6F7; --panel:#fff;
  --red:#C41230; --gold:#FDB516; --new:#008F91; --new-ink:#006B6D; --old:#9B9DA1; --sky:#028BC0;
  --ok:#00813D; --bad:#C41230; --wait:#9A6A00;
  --radius:14px;
}
* { box-sizing:border-box; }
html { font-size:16px; }
body { margin:0; font-family:"Open Sans", "Segoe UI", "Helvetica Neue", Arial, system-ui, sans-serif; line-height:1.5;
  color:var(--ink); background:var(--bg); -webkit-font-smoothing:antialiased; }
a { color:#0A50E1; text-underline-offset:2px; }
a:focus-visible, summary:focus-visible { outline:3px solid var(--sky); outline-offset:2px; border-radius:4px; }
code { font-family:ui-monospace, "SFMono-Regular", Consolas, "Liberation Mono", monospace; font-size:.86em; }

/* ---- masthead ---- */
.mast { background:#1C1F24; color:#fff; }
.mast-inner { max-width:1480px; margin:0 auto; padding:26px 40px 0; }
.brand { display:flex; align-items:center; gap:14px; }
.brand .mark { width:14px; height:34px; background:var(--red); border-radius:3px; flex:none; }
.mast h1 { margin:0; font-size:1.75rem; font-weight:800; letter-spacing:-.01em; line-height:1.2; }
.mast .sub { margin:8px 0 0; color:#B9BCC1; font-size:.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mast .live-note { margin:6px 0 0; font-size:.88rem; color:var(--gold); font-weight:600; }
.mast .sub code { color:#E4E6E9; }
.mast .sub .live { color:var(--gold); font-weight:600; }
.toc { display:flex; flex-wrap:wrap; gap:8px; margin:18px 0 0; padding:0; list-style:none; }
.toc a { display:inline-flex; align-items:center; gap:7px; padding:4px 12px 4px 10px; border-radius:999px;
  background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.14); color:#E8E9EB; text-decoration:none;
  font-size:.8rem; white-space:nowrap; }
.toc a:hover { background:rgba(255,255,255,.15); }
.dot { width:8px; height:8px; border-radius:50%; display:inline-block; background:var(--old); flex:none; }
.dot.s-done { background:#2BC46F; } .dot.s-failed { background:#FF5A6E; } .dot.s-rendering { background:var(--gold); }
.dot.s-queued { background:transparent; border:1.5px solid var(--gold); } .dot.s-removed { background:#6D6E71; }
.tabs { display:flex; gap:6px; margin:22px 0 0 -18px; }
.tabs a { padding:10px 18px 12px; color:#B9BCC1; text-decoration:none; font-weight:700; font-size:.95rem;
  border-radius:10px 10px 0 0; }
.tabs a:hover { color:#fff; }
.tabs a.active { background:var(--bg); color:var(--ink); }
.stripe { height:4px; background:linear-gradient(90deg, var(--red) 0 22%, var(--gold) 22% 34%, var(--new) 34% 62%,
  var(--sky) 62% 84%, #009747 84%); }
.js .tab-panel { display:none; } .js .tab-panel.active { display:block; }
main { max-width:1480px; margin:0 auto; padding:32px 40px 56px; }

/* ---- video cards ---- */
.video { background:var(--panel); border:1px solid var(--line); border-radius:var(--radius); margin:0 0 28px;
  padding:24px 28px 22px; scroll-margin-top:16px; }
.v-head { display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin:0 0 18px; }
.v-head h2 { margin:0; font-size:1.45rem; font-weight:800; letter-spacing:-.01em; line-height:1.25; }
.v-head h2 a { color:inherit; text-decoration:none; }
.v-head h2 a:hover { text-decoration:underline; text-decoration-thickness:2px; }
.v-toggle, .v-copy, .v-tools { display:none; }
.js .v-toggle { display:inline-flex; align-items:center; justify-content:center; width:34px; height:34px; flex:none;
  margin:0 -4px 0 -8px; padding:0; border:1px solid transparent; border-radius:9px; background:transparent;
  color:var(--ink-2); cursor:pointer; }
.js .v-toggle:hover { background:var(--soft); border-color:var(--line); color:var(--ink); }
.v-chev { width:10px; height:10px; border-right:2.5px solid currentColor; border-bottom:2.5px solid currentColor;
  transform:translateY(-2px) rotate(45deg); transition:transform .15s ease; }
.video.collapsed .v-chev { transform:translateX(-2px) rotate(-45deg); }
.vh { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; }
.js .v-copy, .v-all { margin-left:auto; padding:4px 11px; border:1px solid var(--line); border-radius:8px;
  background:var(--panel); color:var(--ink-2); font:inherit; font-size:.78rem; font-weight:600; cursor:pointer; }
.js .v-copy { display:inline-block; }
.js .v-copy:hover, .v-all:hover { border-color:var(--new); color:var(--new-ink); }
.js .v-tools { display:flex; justify-content:flex-end; gap:8px; margin:-8px 0 14px; }
.v-all { margin-left:0; }
.v-toggle:focus-visible, .v-copy:focus-visible, .v-all:focus-visible { outline:3px solid var(--sky); outline-offset:2px; }
.video.collapsed { padding-bottom:20px; padding-top:20px; }
.video.collapsed .v-head { margin-bottom:0; }
.video.collapsed .v-content { display:none; }
.v-body { display:grid; grid-template-columns:minmax(0, 1fr) 340px; gap:28px; align-items:start; }
.v-body.no-media { grid-template-columns:minmax(0, 1fr); }
.badge { display:inline-flex; align-items:center; gap:6px; font-size:.78rem; font-weight:700; padding:3px 11px 3px 9px;
  border-radius:999px; color:var(--ink); background:var(--soft); line-height:1.4; }
.badge::before { content:""; width:7px; height:7px; border-radius:50%; background:currentColor; }
.badge.s-done { color:var(--ok); background:#E3F4EA; } .badge.s-failed { color:var(--bad); background:#FBE6E9; }
.badge.s-rendering { color:var(--wait); background:#FFF3D6; } .badge.s-queued { color:var(--wait); background:#FFF8E6; }
.badge.s-removed { color:var(--muted); background:var(--soft); }
video { width:100%; aspect-ratio:16/9; background:#000; display:block; border-radius:10px; }
.facts { display:grid; grid-template-columns:max-content minmax(0, 1fr); gap:8px 18px; margin:0; font-size:.9rem; }
.facts dt { color:var(--muted); }
.facts dd { margin:0; min-width:0; overflow-wrap:anywhere; }
.facts code { background:var(--soft); padding:1px 6px; border-radius:5px; }
.subj { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; margin-top:2px; }
.downloads { margin:18px 0 0; padding:0; list-style:none; display:flex; flex-wrap:wrap; gap:8px; }
.downloads a { display:inline-block; padding:6px 13px; border:1px solid var(--line); border-radius:8px;
  text-decoration:none; color:var(--ink); font-size:.84rem; font-weight:600; background:var(--panel); }
.downloads a:hover { border-color:var(--new); color:var(--new-ink); }
.downloads li:first-child a { background:var(--ink); color:#fff; border-color:var(--ink); }
.downloads li:first-child a:hover { background:var(--new-ink); border-color:var(--new-ink); color:#fff; }
.note { padding:12px 16px; background:var(--soft); border-radius:10px; margin:0 0 16px; font-size:.92rem;
  border-left:4px solid var(--old); }
.note.bad { border-left-color:var(--bad); background:#FDF1F3; }
.note.live { border-left-color:var(--gold); background:#FFF8E6; }
pre { background:#1C1F24; color:#E4E6E9; padding:14px 16px; border-radius:10px; overflow:auto; font-size:.78rem;
  max-height:360px; white-space:pre-wrap; margin:16px 0 0; }
table { border-collapse:collapse; width:100%; font-size:.88rem; }
th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; }
td.num, th.num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
tr.group th { border-bottom:0; padding-bottom:0; color:var(--ink); }
th.n, td.n { background:#EEF8F8; } tr.group th.n { color:var(--new-ink); }
.scroll { overflow-x:auto; }
.fine { font-size:.82rem; color:var(--muted); margin:10px 0 0; }
.est { color:var(--muted); font-weight:700; cursor:help; }
details > summary { cursor:pointer; color:var(--ink-2); font-size:.9rem; font-weight:600; }
.video details { margin-top:18px; border-top:1px solid var(--line); padding-top:14px; }
.video details table { margin-top:10px; }
.video details ul { margin:8px 0 0; font-size:.88rem; color:var(--ink-2); }
footer { color:var(--muted); font-size:.8rem; text-align:center; padding:0 24px 36px; }
@media (max-width: 1100px) { .v-body { grid-template-columns:minmax(0, 1fr); } }
@media (max-width: 640px) {
  .mast-inner, main { padding-left:16px; padding-right:16px; }
  .tabs { margin-left:0; }
  .video { padding:18px 16px; }
}
@media (prefers-reduced-motion: reduce) { * { scroll-behavior:auto !important; } }
"""

# Follows the URL hash, so a reload (the page refreshes while a build runs) keeps the place:
# #video/<id> (each card's title and the links in the header) opens that card and scrolls to it.
JS = """
document.documentElement.className += " js";
function wtTab() {
  var h = decodeURIComponent(location.hash.slice(1));
  var panels = Array.prototype.slice.call(document.querySelectorAll(".tab-panel"));
  var names = panels.map(function (p) { return p.id.slice(4); });
  var base = h.split("/")[0];
  var tab = names.indexOf(base) >= 0 ? base : "videos";
  names.forEach(function (n) {
    document.getElementById("tab-" + n).classList.toggle("active", n === tab);
    var link = document.getElementById("tablink-" + n);
    if (link) link.classList.toggle("active", n === tab);
  });
  if (tab === "videos" && h && h !== "videos") {
    var id = h.indexOf("video/") === 0 ? h.slice(6) : h;  // #video/<id>; plain #<id> from older links
    var el = document.getElementById(id);
    if (el && el.classList.contains("video")) wtSetOpen(el, true, true);
    if (el) el.scrollIntoView();
  }
}

// Collapsible video cards: the state of each is kept in localStorage ("wt-collapsed": the ids
// of the collapsed ones). A collapsed card's <video> has no src, so it loads and plays nothing;
// the page ships preload="none" and an open card asks for the metadata once JavaScript runs.
var WT_KEY = "wt-collapsed";
function wtCollapsed() {
  try { return JSON.parse(localStorage.getItem(WT_KEY) || "{}") || {}; } catch (e) { return {}; }
}
function wtSetOpen(sec, open, save) {
  var btn = sec.querySelector(".v-toggle");
  sec.classList.toggle("collapsed", !open);
  if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
  Array.prototype.forEach.call(sec.querySelectorAll("video"), function (v) {
    if (!open) {
      if (!v.paused) v.pause();
      if (v.getAttribute("src")) { v.setAttribute("data-src", v.getAttribute("src")); v.removeAttribute("src"); v.load(); }
    } else {
      if (v.getAttribute("data-src")) { v.setAttribute("src", v.getAttribute("data-src")); v.removeAttribute("data-src"); }
      if (v.getAttribute("preload") === "none") { v.setAttribute("preload", "metadata"); v.load(); }
    }
  });
  if (save) {
    var c = wtCollapsed();
    if (open) delete c[sec.id]; else c[sec.id] = 1;
    try { localStorage.setItem(WT_KEY, JSON.stringify(c)); } catch (e) {}
  }
}
function wtCopy(btn) {
  var url = location.href.split("#")[0] + btn.getAttribute("data-href");
  var done = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy link"; }, 1500); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, function () { prompt("Link:", url); });
  else prompt("Link:", url);
}
document.addEventListener("DOMContentLoaded", function () {
  var c = wtCollapsed();
  var secs = Array.prototype.slice.call(document.querySelectorAll("section.video"));
  secs.forEach(function (sec) {
    wtSetOpen(sec, !c[sec.id], false);
    var btn = sec.querySelector(".v-toggle");
    if (btn) btn.addEventListener("click", function () {
      var open = sec.classList.contains("collapsed");
      wtSetOpen(sec, open, true);
      // a collapsed card stays collapsed when the page reloads (it does every minute while a build runs)
      if (!open && location.hash === "#video/" + sec.id) history.replaceState(null, "", "#videos");
    });
    var cp = sec.querySelector(".v-copy");
    if (cp) cp.addEventListener("click", function () { wtCopy(cp); });
  });
  Array.prototype.forEach.call(document.querySelectorAll(".v-all"), function (b) {
    b.addEventListener("click", function () {
      var open = b.getAttribute("data-all") === "expand";
      secs.forEach(function (sec) { wtSetOpen(sec, open, true); });
    });
  });
  wtTab();
});
window.addEventListener("hashchange", wtTab);
"""

LABELS = {"mp4": "MP4", "vtt": "Captions (VTT)", "srt": "Captions (SRT)", "transcript": "Transcript (Markdown)",
          "chapters": "Chapters", "timeline": "timeline.json", "log": "Build log", "build": "build.json",
          "poster": "Poster (JPEG)"}


def _e(v: Any) -> str:
    return escape("" if v is None else str(v), quote=True)


def _commit(c: dict[str, Any] | None) -> str:
    if not c or not c.get("sha"):
        return "commit unknown"
    s = f"commit <code>{_e(str(c['sha'])[:12])}</code>"
    if c.get("subject"):
        s += f" {_e(c['subject'])}"
    return s


def _commit_short(c: dict[str, Any] | None) -> str:
    """The commit for a facts list: `<code>sha</code> subject`, or "unknown"."""
    if not c or not c.get("sha"):
        return "unknown"
    s = f"<code>{_e(str(c['sha'])[:12])}</code>"
    return s + (f'<span class="subj" title="{_e(c["subject"])}">{_e(c["subject"])}</span>' if c.get("subject") else "")


def _badge(state: str | None) -> str:
    state = state or "queued"
    return f'<span class="badge s-{_e(state)}">{_e(state)}</span>'


def _dur(s: Any) -> str:
    try:
        s = float(s)
    except (TypeError, ValueError):
        return ""
    tenths = round(s * 10)  # round first, so 179.97 s is "3:00.0", not "2:60.0"
    return f"{tenths // 600}:{tenths % 600 / 10:04.1f}"


def _downloads(path: str, files: dict[str, str]) -> str:
    items = [f'<li><a href="{_e(path + files[k])}"{" download" if k in ("mp4", "vtt", "srt", "transcript") else ""}>'
             f'{_e(LABELS.get(k, k))}</a></li>' for k in LABELS if k in files]
    return f'<ul class="downloads">{"".join(items)}</ul>' if items else ""


def _video_section(v: dict[str, Any]) -> str:
    cur = v.get("current") or {}
    latest = v.get("latest")
    state = v.get("state")
    notes: list[str] = []   # status notes, top of the info column
    after: list[str] = []   # full width, under the player and facts
    if state == "rendering":
        notes.append(f'<p class="note live">Rendering this build now (stage: {_e(cur.get("stage") or "starting")}). '
                     f'<a href="{_e(cur.get("path", ""))}build.log">Live log</a>.</p>')
    elif state == "queued":
        notes.append('<p class="note live">Queued: this build renders after the ones before it.</p>')
    elif state == "failed":
        notes.append(f'<p class="note bad">This build failed: {_e(cur.get("error"))}. '
                     f'<a href="{_e(cur.get("path", ""))}build.log">Full log</a>.</p>')
        if cur.get("log_tail"):
            after.append(f"<pre>{_e(cur['log_tail'])}</pre>")
    elif state == "removed":
        notes.append('<p class="note">This video is no longer in the repo; its last builds are kept here.</p>')

    facts = [("Video", f"<code>{_e(v['id'])}</code>"), ("Build", f"<code>{_e(v.get('hash') or '-')}</code>")]
    if cur.get("commit"):
        facts.append(("Commit", _commit_short(cur.get("commit"))))
    media = ""
    downloads = ""
    if latest:
        files = latest.get("files") or {}
        path = latest["path"]
        if latest["hash"] != v.get("hash"):
            notes.append(f'<p class="note">Showing the last finished build, <code>{_e(latest["hash"])}</code> '
                         f'({_commit(latest.get("commit"))}).</p>')
        if "mp4" in files:
            track = (f'<track kind="captions" srclang="en" label="English" src="{_e(path + files["vtt"])}">'
                     if "vtt" in files else "")
            poster_src = POSTERS.get(v["id"]) or (path + files["poster"] if files.get("poster") else "")
            poster = f' poster="{_e(poster_src)}"' if poster_src else ""
            media = (f'<video controls preload="none"{poster} src="{_e(path + files["mp4"])}">{track}'
                     f'Your browser cannot play this video; <a href="{_e(path + files["mp4"])}">download it</a>.'
                     f'</video>')
        t = latest.get("timings") or {}
        if latest.get("duration_s") is not None:
            facts.append(("Length", _e(_dur(latest["duration_s"]))))
        if latest.get("finished"):
            facts.append(("Built", _e(latest["finished"])))
        if t.get("total_s") is not None:
            facts.append(("Render time", f"{float(t['total_s']):.0f} s"))
        downloads = _downloads(path, files)
        if latest.get("warnings"):
            ws = "".join(f"<li>{_e(w)}</li>" for w in latest["warnings"])
            after.append(f"<details><summary>{len(latest['warnings'])} assembly warning(s)</summary><ul>{ws}</ul></details>")
    elif state not in ("rendering", "queued"):
        notes.append('<p class="note">No finished build yet.</p>')

    builds = v.get("builds") or []
    if builds:
        rows = []
        for b in builds:
            files = b.get("files") or {}
            links = " ".join(f'<a href="{_e(b["path"] + files[k])}">{_e(k)}</a>'
                             for k in ("mp4", "log", "build") if k in files)
            rows.append(f'<tr><td><code>{_e(b["hash"])}</code></td><td>{_badge(b.get("state"))}</td>'
                        f'<td>{_commit(b.get("commit"))}</td><td>{_e(b.get("finished") or b.get("created") or "")}</td>'
                        f"<td>{links}</td></tr>")
        after.append(f'<details><summary>Builds ({len(builds)})</summary><div class="scroll"><table><tr><th>Build</th>'
                     f"<th>Status</th><th>Commit</th><th>Finished</th><th>Files</th></tr>{''.join(rows)}</table></div>"
                     f"</details>")

    dl = "".join(f"<dt>{k}</dt><dd>{val}</dd>" for k, val in facts)
    info = f'<div class="v-info">{"".join(notes)}<dl class="facts">{dl}</dl>{downloads}</div>'
    body = (f'<div class="v-body"><div class="v-media">{media}</div>{info}</div>' if media
            else f'<div class="v-body no-media">{info}</div>')
    vid, title = _e(v["id"]), _e(v["title"])
    head = (f'<div class="v-head">'
            f'<button type="button" class="v-toggle" aria-expanded="true" aria-controls="vbody-{vid}" '
            f'title="Collapse or expand {title}"><span class="v-chev" aria-hidden="true"></span>'
            f'<span class="vh">Show or hide {title}</span></button>'
            f'<h2><a class="v-link" href="#video/{vid}">{title}</a></h2>{_badge(state)}'
            f'<button type="button" class="v-copy" data-href="#video/{vid}" '
            f'aria-label="Copy a link to {title}">Copy link</button></div>')
    return "\n".join([f'<section class="video" id="{vid}" data-video="{vid}">', head,
                       f'<div class="v-content" id="vbody-{vid}">', body, *after, "</div>", "</section>"])


def render_index_html(index: dict[str, Any], notice: str | None = None) -> str:
    """The page for `index` (the parsed index.json). `notice` is an optional warning line under
    the masthead."""
    videos = ordered(index.get("videos") or [])
    busy = any(v.get("state") in ("queued", "rendering") for v in videos)
    refresh = '<meta http-equiv="refresh" content="60">' if busy or notice else ""
    toc = "".join(f'<li><a href="#video/{_e(v["id"])}"><i class="dot s-{_e(v.get("state") or "queued")}"></i>'
                  f'{_e(v["title"])}</a></li>' for v in videos)
    body = "\n".join(_video_section(v) for v in videos) or '<p class="note">No videos yet.</p>'
    if videos:
        body = ('<div class="v-tools"><button type="button" class="v-all" data-all="collapse">Collapse all</button>'
                '<button type="button" class="v-all" data-all="expand">Expand all</button></div>\n' + body)
    live = '<p class="live-note live">This page reloads every minute while a build runs.</p>' if busy else ""
    if notice:
        live += f'<p class="live-note stale" role="status">{_e(notice)}</p>'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}
<title>Crucible demo videos</title>
{ICON_LINKS}
<style>{FONT_CSS}{CSS}</style>
<script>{JS}</script>
</head>
<body>
<header class="mast"><div class="mast-inner">
<div class="brand"><span class="mark"></span><h1>Crucible demo videos</h1></div>
<p class="sub" title="{_e((index.get("commit") or {}).get("subject"))}">Local builds, generated {_e(index.get("generated"))} from {_commit(index.get("commit"))}</p>{live}
<ul class="toc">{toc}</ul>
<nav class="tabs"><a href="#videos" id="tablink-videos" class="active">Videos</a></nav>
</div><div class="stripe"></div></header>
<main>
<div class="tab-panel active" id="tab-videos">
{body}
</div>
</main>
<footer>Rendered by the demo-videos pipeline {_e(index.get("pipeline_version"))}.
Brightwater Steel Works and the Allegheny Regional Cyber Response Team are fictional.</footer>
</body>
</html>
"""


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_page(root: Path, out: Path, index: dict[str, Any], notice: str | None = None) -> Path:
    """Write the page for `index` (the parsed index.json) into `out`: `index.json` (the list the
    page shows) and, last, `index.html`. Returns its path. `root` is the repo root (unused, kept
    for the callers' signature)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    _write_atomic(out / "index.json", json.dumps(index, indent=2) + "\n")
    _write_atomic(out / "index.html", render_index_html(index, notice=notice))
    return out / "index.html"
