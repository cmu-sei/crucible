"""Cut-from markers: which app releases each scene of a timeline shows (demo_videos.markers)."""

import json

import pytest

from demo_videos import markers


def take(tmp_path, name, inputs=None, meta=None):
    d = tmp_path / name
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"format": 1, "ok": True, **(meta or {})}))
    if inputs is not None:
        (d / "fingerprint.json").write_text(json.dumps({"format": 1, "inputs": inputs}))
    return d


def test_take_cut_from_reads_pins_from_fingerprint_json(tmp_path):
    t = take(tmp_path, "t", {"app/Caster.Ui": "3.10.0@abc", "app/Caster.Api": "3.9.0@def", "scene/id": "x"})
    assert markers.take_cut_from(t) == {"Caster.Api": {"tag": "3.9.0", "commit": "def"},
                                        "Caster.Ui": {"tag": "3.10.0", "commit": "abc"}}


def test_take_cut_from_draft_and_legacy(tmp_path):
    apps = {"Caster.Ui": {"tag": None, "commit": "abc", "released": False}}
    draft = take(tmp_path, "d", {"app/Caster.Ui": "3.10.0@fff"}, {"draft": True, "apps": apps})
    assert markers.take_cut_from(draft) == {"draft": True, "Caster.Ui": {"tag": None, "commit": "abc"}}
    assert markers.take_cut_from(take(tmp_path, "old", {"scene/id": "x"})) == {"legacy": True}
    assert markers.take_cut_from(take(tmp_path, "none")) == {"legacy": True}


def test_unpinned_app_is_not_a_release(tmp_path):
    t = take(tmp_path, "t", {"app/topomojo": "unpinned"})
    assert markers.take_cut_from(t) == {"legacy": True}


def test_summarize_orders_tags_newest_first():
    scenes = [{"kind": "app", "cut_from": {"Caster.Ui": {"tag": "3.9.0", "commit": "a"}}},
              {"kind": "slide"},
              {"kind": "app", "cut_from": {"Caster.Ui": {"tag": "3.10.0", "commit": "b"},
                                            "Caster.Api": {"tag": "3.9.0", "commit": "c"}}},
              {"kind": "app", "cut_from": {"legacy": True}}]
    assert markers.summarize(scenes) == ({"Caster.Api": ["3.9.0"], "Caster.Ui": ["3.10.0", "3.9.0"]}, True)


def test_summarize_is_not_released_with_a_draft():
    scenes = [{"kind": "app", "cut_from": {"draft": True, "Caster.Ui": {"tag": None, "commit": "a"}}}]
    assert markers.summarize(scenes) == ({}, False)


def test_summarize_reads_original_stack_tags():
    scenes = [{"kind": "app", "cut_from": {"Blueprint.Ui": {"tag": "1.12.0"},
                                            "source": "original stack config, 2026-12-08"}}]
    assert markers.summarize(scenes) == ({"Blueprint.Ui": ["1.12.0"]}, True)


def test_annotate_sets_scene_and_top_level_markers():
    tl = {"scenes": [{"scene": "a", "kind": "app"}, {"scene": "t", "kind": "slide"}]}
    markers.annotate(tl, {"a": {"Caster.Ui": {"tag": "3.10.0", "commit": "b"}}})
    assert tl["scenes"][0]["cut_from"] == {"Caster.Ui": {"tag": "3.10.0", "commit": "b"}}
    assert "cut_from" not in tl["scenes"][1]
    assert tl["cut_from"] == {"Caster.Ui": ["3.10.0"]} and tl["released"] is True


def test_splice_reused_scene_without_cut_from_is_legacy(tmp_path):
    scenes = [{"scene": "old", "kind": "app", "take": "t1"}]
    assert markers.splice_cut_from(scenes, fresh_takes={}) == {"old": {"legacy": True}}


def test_splice_keeps_base_cut_from_for_reused_scenes(tmp_path):
    base = {"Caster.Ui": {"tag": "3.9.0", "commit": "a"}}
    new = take(tmp_path, "t2", {"app/Caster.Ui": "3.10.0@b"})
    scenes = [{"scene": "kept", "kind": "app", "cut_from": base}, {"scene": "new", "kind": "app"},
              {"scene": "title", "kind": "slide"}]
    got = markers.splice_cut_from(scenes, fresh_takes={"new": new})
    assert got == {"kept": base, "new": {"Caster.Ui": {"tag": "3.10.0", "commit": "b"}}}


def test_splice_reused_scene_without_cut_from_reads_its_local_take(tmp_path):
    # the base timeline predates markers, but names the take, and the take is here
    video_takes = tmp_path / "takes" / "platform"
    (video_takes / "cite-scoring").mkdir(parents=True)
    take(video_takes / "cite-scoring", "t1", {"app/CITE.Ui": "1.14.1@abc"})
    scenes = [{"scene": "cite-scoring", "kind": "app", "take": "t1"},
              {"scene": "vms", "kind": "app", "take": "gone"}]
    got = markers.splice_cut_from(scenes, fresh_takes={}, video_takes=video_takes)
    assert got == {"cite-scoring": {"CITE.Ui": {"tag": "1.14.1", "commit": "abc"}}, "vms": {"legacy": True}}


REL = {"Caster.Ui": {"tag": "3.10.0", "commit": "abc"}}


@pytest.mark.parametrize("cf,why", [
    (None, "no cut_from"),
    ({}, "no cut_from"),
    ("legacy", "no cut_from"),
    ([REL], "no cut_from"),
    ({"draft": True, **REL}, "draft"),
    ({"legacy": True}, "legacy"),
    ({"source": "the original stack"}, "names no app release"),
    ({"Caster.Ui": {"commit": "abc"}}, "Caster.Ui has no release tag"),
    ({"Caster.Ui": "3.10.0"}, "Caster.Ui has no release tag"),
    ({"Caster.Ui": {"tag": "3.10.0"}}, "no commit and no source"),
])
def test_unpublishable_cut_froms(cf, why):
    problems = markers.cut_from_problems(cf)
    assert problems and why in " ".join(problems)


@pytest.mark.parametrize("cf", [REL, {"Caster.Ui": {"tag": "3.10.0"}, "source": "the original stack"}])
def test_publishable_cut_froms(cf):
    assert markers.cut_from_problems(cf) == []


def test_cut_from_needs_nonblank_provenance():
    # a tag with a null or blank commit, or a blank source, records no provenance
    ok = {"Caster.Ui": {"tag": "3.9.0", "commit": "abc"}}
    assert markers.cut_from_problems(ok) == []
    assert markers.cut_from_problems({"Caster.Ui": {"tag": "3.9.0"}, "source": "k8s stack"}) == []
    for bad in ({"Caster.Ui": {"tag": "3.9.0", "commit": None}},
                {"Caster.Ui": {"tag": "3.9.0", "commit": "  "}},
                {"Caster.Ui": {"tag": "3.9.0"}, "source": ""},
                {"Caster.Ui": {"tag": "3.9.0"}, "source": None},
                {"Caster.Ui": {"tag": " ", "commit": "abc"}},
                {"Caster.Ui": {"tag": 3, "commit": "abc"}}):
        assert markers.cut_from_problems(bad), bad
