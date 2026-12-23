"""demo-videos/scripts/check_markers.py: the release markers of committed timelines
(FORMATS.md section 7). Every app scene of a committed timeline must name the releases it shows."""

import importlib.util
import json

import pytest

from .conftest import REPO

SCRIPT = REPO / "scripts" / "check_markers.py"
RELEASE = {"Caster.Ui": {"tag": "0.0.1", "commit": "abc"}}  # not a current pin


def script():
    spec = importlib.util.spec_from_file_location("check_markers", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def timeline(tmp_path, *cut_froms, released=True):
    d = tmp_path / "caster"
    d.mkdir()
    tl = {"released": released,
          "scenes": [{"scene": f"s{i}", "kind": "app", "cut_from": cf} for i, cf in enumerate(cut_froms)]}
    (d / "timeline.json").write_text(json.dumps(tl))
    return d / "timeline.json"


def test_a_timeline_of_releases_passes(tmp_path):
    assert script().main([str(timeline(tmp_path, RELEASE))]) == 0


@pytest.mark.parametrize("allow_unmarked", [False, True])
def test_a_legacy_scene_fails(tmp_path, capsys, allow_unmarked):
    """Footage of unknown origin (`{"legacy": true}`) is fine for a local preview, never committed."""
    argv = [str(timeline(tmp_path, RELEASE, {"legacy": True}))] + (["--allow-unmarked"] if allow_unmarked else [])
    assert script().main(argv) == 1
    assert "caster/s1" in capsys.readouterr().err


@pytest.mark.parametrize("cf", [{"source": "a stack"}, {"Caster.Ui": {"commit": "abc"}}, "legacy"])
def test_a_scene_that_names_no_release_fails(tmp_path, capsys, cf):
    assert script().main([str(timeline(tmp_path, RELEASE, cf))]) == 1
    assert "caster/s1" in capsys.readouterr().err


def test_a_draft_scene_fails(tmp_path):
    assert script().main([str(timeline(tmp_path, {"draft": True}, released=False))]) == 1


def test_the_committed_timelines_pass():
    assert script().main([]) == 0


def test_a_current_tag_from_a_known_source_with_a_null_commit_passes(tmp_path):
    # the source is its provenance: a null commit is no commit, not one to compare with the pin
    repo, pin = next(iter(script().pins().items()))
    cf = {repo: {"tag": str(pin["tag"]), "commit": None}, "source": "the original Kubernetes stack"}
    assert script().main([str(timeline(tmp_path, cf))]) == 0
