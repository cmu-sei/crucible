"""The MkDocs hook that lists the app releases under each demo video
(hooks/demo_video_versions.py at the docs repo root)."""

import importlib.util
import json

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
