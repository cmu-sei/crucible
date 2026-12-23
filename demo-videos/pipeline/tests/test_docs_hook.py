"""The MkDocs hook that lists the app releases under each demo video
(hooks/demo_video_versions.py at the docs repo root)."""

import importlib.util
import json
import re

from .conftest import REPO

HOOK = REPO.parent / "hooks" / "demo_video_versions.py"


def hook():
    spec = importlib.util.spec_from_file_location("demo_video_versions", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TL = {
    "cut_from": {"Caster.Ui": ["3.10.0", "3.9.0"], "Caster.Api": ["3.9.0"]},
    "released": True,
    "scenes": [{"scene": "a", "kind": "app", "cut_from": {"Caster.Ui": {"tag": "3.10.0", "commit": "b"}}}],
}

BLOCK = ('??? note "App releases in this video"\n'
         "\n"
         "    - Caster.Api 3.9.0\n"
         "    - Caster.Ui 3.10.0 and 3.9.0\n")


def test_render_lists_each_repo_and_its_tags():
    assert hook().render(TL) == BLOCK


def test_render_notes_scenes_with_unknown_versions():
    tl = {**TL, "cut_from": {"Caster.Ui": ["3.10.0"]},
          "scenes": TL["scenes"] + [{"scene": "b", "kind": "app", "cut_from": {"legacy": True}}]}
    assert hook().render(tl) == ('??? note "App releases in this video"\n'
                                 "\n"
                                 "    - Caster.Ui 3.10.0\n"
                                 "\n"
                                 "    The app versions of some scenes weren't recorded.\n")


def test_original_stack_scenes_add_no_note():
    tl = {"cut_from": {"Blueprint.Ui": ["1.12.0"]},
          "scenes": [{"scene": "a", "kind": "app",
                      "cut_from": {"Blueprint.Ui": {"tag": "1.12.0"}, "source": "original stack config, 2026-12-08"}}]}
    assert hook().render(tl) == '??? note "App releases in this video"\n\n    - Blueprint.Ui 1.12.0\n'


def test_three_tags_use_commas():
    tl = {"cut_from": {"A": ["3", "2", "1"]}, "scenes": []}
    assert "    - A 3, 2, and 1\n" in hook().render(tl)


def test_marker_without_cut_from_renders_nothing(tmp_path):
    (tmp_path / "assets" / "videos" / "x").mkdir(parents=True)
    (tmp_path / "assets" / "videos" / "x" / "timeline.json").write_text(json.dumps({"scenes": []}))
    md = "Before\n\n<!-- demo-video-versions: x -->\n\nAfter\n"
    out = hook().on_page_markdown(md, page=None, config={"docs_dir": str(tmp_path)}, files=None)
    assert out == "Before\n\n\n\nAfter\n"


def test_marker_is_replaced_by_the_block(tmp_path):
    (tmp_path / "assets" / "videos" / "x").mkdir(parents=True)
    (tmp_path / "assets" / "videos" / "x" / "timeline.json").write_text(json.dumps(TL))
    md = "<!-- demo-video-versions: x -->\n\n## Next\n"
    out = hook().on_page_markdown(md, page=None, config={"docs_dir": str(tmp_path)}, files=None)
    assert out == BLOCK + "\n## Next\n"


LATEST = "https://github.com/cmu-sei/crucible/releases/latest/download/crucible-caster.mp4"
PAGE = (f'<video class="demo-video" controls><source src="{LATEST}" type="video/mp4"></video>\n'
        f'<p>If the video doesn\'t play, <a href="{LATEST}">download the Caster demo video</a>.</p>\n')


def content(html, monkeypatch, tag):
    if tag is None:
        monkeypatch.delenv("DOCS_RELEASE_TAG", raising=False)
    else:
        monkeypatch.setenv("DOCS_RELEASE_TAG", tag)
    return hook().on_page_content(html, page=None, config={}, files=None)


def test_a_docs_release_build_plays_the_videos_of_its_own_release(monkeypatch):
    pinned = "https://github.com/cmu-sei/crucible/releases/download/12.23.2026-1/crucible-caster.mp4"
    assert content(PAGE, monkeypatch, "12.23.2026-1") == PAGE.replace(LATEST, pinned)


def test_without_docs_release_tag_the_page_keeps_latest(monkeypatch):
    assert content(PAGE, monkeypatch, None) == PAGE
    assert content(PAGE, monkeypatch, "") == PAGE


def test_other_repos_latest_download_urls_and_pages_without_videos_are_untouched(monkeypatch):
    other = ('<a href="https://github.com/astral-sh/uv/releases/latest/download/uv.tar.gz">uv</a>\n'
             '<a href="https://github.com/cmu-sei/crucible-other/releases/latest/download/x.mp4">x</a>\n'
             '<a href="https://github.com/cmu-sei/Caster.Ui/releases/latest/download/x.zip">y</a>\n')
    assert content(other, monkeypatch, "12.23.2026-1") == other
    plain = "<h1>Caster</h1>\n<p>No video here.</p>\n"
    assert content(plain, monkeypatch, "12.23.2026-1") == plain


def test_pages_embed_the_videos_from_the_latest_docs_release():
    docs = REPO.parent / "docs"
    pages = {}
    for md in sorted(docs.rglob("*.md")):
        text = md.read_text(encoding="utf-8")
        assert "releases/download/demo-videos/" not in text, md
        urls = re.findall(r"https://github\.com/cmu-sei/crucible/releases/[^\s\"')]+\.mp4", text)
        if urls:
            pages[md.relative_to(docs).as_posix()] = urls
    ids = sorted(p.parent.name for p in (docs / "assets" / "videos").glob("*/timeline.json"))
    assert len(pages) == len(ids) == 10
    for page, urls in pages.items():
        assert len(urls) == 2, page  # the <source> and the download link
        assert len(set(urls)) == 1, page
        assert re.fullmatch(r"https://github\.com/cmu-sei/crucible/releases/latest/download/crucible-[\w-]+\.mp4",
                            urls[0]), page
    assert sorted(u[0].rsplit("/crucible-", 1)[1][:-4] for u in pages.values()) == ids
