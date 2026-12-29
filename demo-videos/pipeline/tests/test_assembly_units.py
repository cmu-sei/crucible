"""Slide templates, freezedetect parsing and the mp4 tkhd patch (no ffmpeg or Chromium)."""

import re
import struct

import pytest

from demo_videos import assemble, slides


def test_template_vars_sections_and_escaping():
    t = "<h1>{{app}}</h1>{{#tagline}}<p>{{tagline}}</p>{{/tagline}}<ul>{{#bullets}}<li>{{.}}</li>{{/bullets}}</ul>"
    assert slides.render_template(t, {"app": "CITE & co", "bullets": ["a", "<b>"]}) == \
        "<h1>CITE &amp; co</h1><ul><li>a</li><li>&lt;b&gt;</li></ul>"
    t = "{{#links}}{{label}}={{url}};{{/links}}{{^links}}none{{/links}}"
    assert slides.render_template(t, {"links": [{"label": "Docs", "url": "u"}]}) == "Docs=u;"
    assert slides.render_template(t, {"links": []}) == "none"
    with pytest.raises(slides.TemplateError):
        slides.render_template("{{#a}}x", {})


@pytest.mark.parametrize("name, vars", [
    ("slides/title.html", {"app": "Player", "tagline": "The exercise portal", "footer": "Example data."}),
    ("slides/intro.html", {"heading": "What Player is for", "bullets": ["Views", "Teams", "Applications"]}),
    ("slides/closing.html", {"text": "Shown: views.", "links": [{"label": "Docs", "url": "https://x"}]}),
    ("slides/entry.html", {"app": "Player", "footer": "Example data."}),
    ("slides/title.html", {"app": "Player", "logo": "player.svg", "tagline": "The exercise portal"}),
    ("slides/outro.html", {"app": "Player"}),
])
def test_shared_templates_render(name, vars):
    from demo_videos.paths import find_root, shared_dir

    shared = shared_dir(find_root())
    html = slides.slide_html(shared, name, vars)
    assert "{{" not in html and 'href="theme.css"' in html
    for v in vars.values():
        if isinstance(v, str):
            assert v in html
    assert 'href="theme.css"' in html


TEMPLATES = ["entry.html", "title.html", "intro.html", "outro.html", "closing.html"]
_REF = re.compile(r"""(?:src|href)="([^"]+)"|url\(\s*["']?([^"')]+)["']?\s*\)""")


def _refs(text):
    return [a or b for a, b in _REF.findall(text) if not (a or b).startswith(("data:", "#"))]


def test_slides_are_offline_and_complete():
    """Every file the templates and theme.css reference exists under videos/_shared/slides,
    nothing points at another origin, and the SEI font and logos ship with their licenses."""
    from demo_videos.paths import find_root, shared_dir

    slides_dir = shared_dir(find_root()) / "slides"
    for name in TEMPLATES + ["theme.css"]:
        text = (slides_dir / name).read_text(encoding="utf-8")
        assert "@import" not in text, name
        # a template reference to a logo variable: check every logo it could be
        refs = [r for r in _refs(text) if "{{" not in r]
        if "logos/{{logo}}" in text:
            refs += [f"logos/{p.name}" for p in (slides_dir / "logos").glob("*.*") if p.suffix in (".svg", ".png")]
        assert refs, name
        for ref in refs:
            assert "://" not in ref and not ref.startswith("//"), f"{name}: {ref}"
            assert (slides_dir / ref).resolve().is_file(), f"{name}: {ref}"
    sei = slides_dir / "sei"
    assert "Open Font License" in (sei / "fonts" / "OpenSans-OFL.txt").read_text()
    assert "Carnegie Mellon" in (sei / "assets" / "TRADEMARKS.md").read_text()
    assert not list(slides_dir.rglob("*.zip"))
    for name in TEMPLATES:
        assert "fictional" not in (slides_dir / name).read_text().lower()


class _Route:
    def __init__(self, url):
        self.request = type("R", (), {"url": url})()
        self.result = None

    def abort(self):
        self.result = "abort"

    def fulfill(self, status, body, content_type=None):
        self.result = status


def test_serve_records_misses(tmp_path):
    (tmp_path / "slides").mkdir()
    (tmp_path / "slides" / "theme.css").write_text("x")
    r = slides.SlideRenderer(tmp_path)
    for url, want in [
        (f"{slides.ORIGIN}/slides/title.html", 200),
        (f"{slides.ORIGIN}/slides/theme.css", 200),
        (f"{slides.ORIGIN}/slides/missing.png", 404),
        (f"{slides.ORIGIN}/../etc/passwd", 404),
        ("https://fonts.googleapis.com/css2?family=Open+Sans", "abort"),
        ("data:image/png;base64,AA==", "abort"),
    ]:
        route = _Route(url)
        r._serve(route, "slides/title.html", "<html></html>")
        assert route.result == want, url
    assert r.misses == [f"{slides.ORIGIN}/slides/missing.png", f"{slides.ORIGIN}/../etc/passwd",
                        "https://fonts.googleapis.com/css2?family=Open+Sans"]


def test_parse_freezedetect():
    err = ("[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 2.5\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: 3\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: 5.5\n"
           "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 9\n")
    assert assemble.parse_freezedetect(err, 12.0) == [(2.5, 5.5), (9.0, 12.0)]


def _box(kind, payload):
    return struct.pack(">I4s", 8 + len(payload), kind.encode()) + payload


def _trak(handler, flags):
    tkhd = _box("tkhd", bytes([0]) + flags.to_bytes(3, "big") + bytes(80))
    hdlr = _box("hdlr", bytes(4) + bytes(4) + handler.encode() + bytes(13))
    return _box("trak", tkhd + _box("mdia", hdlr))


def test_disable_subtitle_tracks(tmp_path):
    mp4 = tmp_path / "x.mp4"
    moov = _box("moov", _box("mvhd", bytes(100)) + _trak("vide", 3) + _trak("soun", 3) + _trak("sbtl", 3))
    mp4.write_bytes(_box("ftyp", b"isom" + bytes(4)) + moov + _box("mdat", bytes(16)))
    assert assemble.disable_subtitle_tracks(mp4) == 1
    assert assemble.track_flags(mp4) == [("vide", 3), ("soun", 3), ("sbtl", 2)]
    assert assemble.disable_subtitle_tracks(mp4) == 0
    assert assemble.moov_before_mdat(mp4)


def test_logos_are_the_official_set():
    """slides/logos/ has the Crucible logo and one per app, each listed in SOURCES.md (a scoped
    shared logo, render.SCOPED_SHARED, names its source in its own comment instead)."""
    from demo_videos.paths import find_root, shared_dir
    from demo_videos.render import SCOPED_SHARED

    logos = shared_dir(find_root()) / "slides" / "logos"
    sources = (logos / "SOURCES.md").read_text(encoding="utf-8")
    assert "cmu-sei/crucible" in sources and "MIT (SEI)" in sources
    names = {p.stem: p.name for p in logos.iterdir() if p.suffix in (".svg", ".png")}
    assert set(names) == {"crucible", "player", "caster", "alloy", "steamfitter", "cite", "gallery",
                          "blueprint", "topomojo", "gameboard", "ghosts", "crucible-large",
                          "crucible-favicon", "crucible-favicon-32", "crucible-favicon-180", "grayspace"}
    for name in names.values():
        if f"slides/logos/{name}" in SCOPED_SHARED:
            text = (logos / name).read_text(encoding="utf-8")
            assert "cmu-sei/" in text and "MIT" in text, name
        else:
            assert f"`{name}`" in sources, name
        assert "://" not in (logos / name).read_text(errors="ignore").replace("http://www.w3.org", ""), name


def test_entry_title_outro_text():
    from demo_videos.paths import find_root, shared_dir

    shared = shared_dir(find_root())
    entry = slides.slide_html(shared, "slides/entry.html", {"app": "CITE"})
    assert "<strong>CITE</strong>, part of the Crucible framework" in entry
    assert 'src="logos/crucible.svg"' in entry
    title = slides.slide_html(shared, "slides/title.html", {"app": "CITE", "logo": "cite.png"})
    assert 'src="logos/cite.png"' in title and 'src="logos/crucible.svg"' in title
    old = slides.slide_html(shared, "slides/title.html", {"app": "CITE"})  # before Revision 3
    assert "logos/cite" not in old and "{{" not in old
    outro = slides.slide_html(shared, "slides/outro.html", {"app": "CITE"})
    assert 'src="logos/crucible-large.svg"' in outro


def _visible(page):
    """A page's <body> without tags or comments: the text a viewer could see."""
    body = page[page.index("<body"):]
    return re.sub(r"\s+", " ", re.sub(r"<!--.*?-->|<[^>]+>", " ", body, flags=re.S)).strip()


@pytest.mark.parametrize("vars_", [
    {},
    {"app": "CITE"},
    {"app": "CITE", "recap": ["Score each move.", "Compare with the team."], "docs_url": "example.org",
     "footer": "Example data.", "video_title": "CITE", "caption": "CITE Framework"},
])
def test_outro_is_the_logo_and_the_fixed_caption(vars_):
    """The outro is one image, the vector Crucible logo, and one line of text, the built-in
    caption "Crucible Framework" (rules.OUTRO_CAPTION), whatever the vars: recap, docs_url,
    footer and caption are ignored (a video that still sets them renders the same)."""
    from demo_videos import rules
    from demo_videos.paths import find_root, shared_dir

    shared = shared_dir(find_root())
    outro = slides.slide_html(shared, "slides/outro.html", vars_)
    assert _visible(outro) == rules.OUTRO_CAPTION == "Crucible Framework"
    assert re.findall(r"<img [^>]*>", outro) == ['<img class="crucible" src="logos/crucible-large.svg" alt="Crucible logo">']
    body = outro[outro.index("<body"):]
    assert "{{" not in body
    # the caption sits under the logo, inside the same lockup
    assert re.search(r'<div class="lockup">\s*<img class="crucible"[^>]*>\s*<p class="caption">', body)
    assert 'class="footer"' not in body and "unitmark" not in body
    bare = slides.slide_html(shared, "slides/outro.html", {})
    assert outro[outro.index("<body"):] == bare[bare.index("<body"):]


def test_outro_theme_white_large_and_animated():
    """White frame, the logo large and centred over the caption (one lockup, the logo
    dominant), a short entrance: the logo, then the caption a beat after it (the renderer
    frame-steps CSS animations; the assembler holds the last frame)."""
    from demo_videos.paths import find_root, shared_dir

    css = (shared_dir(find_root()) / "slides" / "theme.css").read_text(encoding="utf-8")
    block = css[css.index("body.outro"):]
    assert re.search(r"body\.outro \{ background: var\(--cmu-white\); \}", block)
    lockup = re.search(r"\.outro \.lockup \{([^}]*)\}", block).group(1)
    assert "flex-direction: column" in lockup and "align-items: center" in lockup and "justify-content: center" in lockup
    size = re.search(r"\.outro \.crucible \{[^}]*width: (\d+)px; height: (\d+)px", block)
    assert size and int(size.group(1)) >= 600 and size.group(1) == size.group(2)
    font = re.search(r"\.outro \.caption \{[^}]*font-size: (\d+)px", block)
    assert font and 56 <= int(font.group(1)) <= int(size.group(1)) / 6  # legible, the logo dominant
    assert "font-family" not in re.search(r"\.outro \.caption \{([^}]*)\}", block).group(1)  # the theme's Open Sans
    assert re.search(r"animation: outro-in 0\.6s [^;]* 0\.4s forwards", block)  # after the scene fade-in
    cap = re.search(r"animation: outro-caption-in (\d+(?:\.\d+)?)s [^;]* (\d+(?:\.\d+)?)s forwards", block)
    assert cap and 0.4 < float(cap.group(2)) <= 1.0 and float(cap.group(1)) + float(cap.group(2)) <= 1.5


def test_large_crucible_logo_is_vector_and_current():
    """logos/crucible-large.svg is all vector (no embedded bitmap, unlike the official file's
    C) and is what pipeline/bin/crucible-logo-large.py builds from logos/crucible.svg."""
    import subprocess
    import sys

    from demo_videos.paths import find_root, shared_dir

    root = find_root()
    big = (shared_dir(root) / "slides" / "logos" / "crucible-large.svg").read_text(encoding="utf-8")
    assert "<image" not in big and "base64" not in big
    assert 'viewBox="0 0 260 260"' in big and 'clip-path="url(#crucible-c)"' in big
    official = (shared_dir(root) / "slides" / "logos" / "crucible.svg").read_text(encoding="utf-8")
    drop = re.search(r'<path class="cls-9"[^>]*/>', official).group(0)
    assert drop in big  # the official drop, verbatim
    r = subprocess.run([sys.executable, "-I", str(root / "pipeline" / "bin" / "crucible-logo-large.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
