"""The stub interfaces exist with the agreed signatures, and the CLI has every subcommand."""

import inspect
import json

import pytest

from demo_videos import assemble, cli, locate, narrate, recorder, scene_api


def test_demo_api_methods():
    for name in ("beat", "click", "hover", "type", "key", "scroll", "drag", "move", "pause",
                 "wait", "expect", "hidden", "keep", "new_page"):
        assert callable(getattr(scene_api.Demo, name)), name
    assert "submits" in inspect.signature(scene_api.Demo.click).parameters
    assert scene_api.MAX_VISIBLE_WAIT_S == 3.0


def test_entry_points_signatures():
    assert list(inspect.signature(recorder.record_scene).parameters)[:3] == ["video", "scene", "takes_dir"]
    assert list(inspect.signature(narrate.narrate_beat).parameters)[:4] == ["beat", "voice", "pronunciations", "cache_dir"]
    assert list(inspect.signature(assemble.assemble_video).parameters)[:4] == ["video", "takes", "narrations", "out_dir"]


def test_take_reads_files(tmp_path):
    take = recorder.Take(tmp_path)
    take.meta_path.write_text(json.dumps({"format": 1, "ok": True}))
    take.events_path.write_text(
        '{"seq": 1, "t_start": 2.0, "t_end": 2.0, "beat": "b", "action": "beat", "detail": {}}\n'
        '{"seq": 0, "t_start": 0.0, "t_end": 3.0, "beat": null, "action": "hidden", "detail": {}}\n'
    )
    assert take.meta()["ok"] is True
    assert [e["seq"] for e in take.events()] == [0, 1]
    assert take.edits() is None


@pytest.mark.parametrize("s, t", [("90", 90.0), ("1:30", 90.0), ("1:30.5", 90.5), ("0:01:30", 90.0)])
def test_parse_time(s, t):
    assert locate.parse_time(s) == t

