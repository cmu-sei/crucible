"""pipeline/bin/qa-measure.py: where it finds the narration marks (check T8 of the QA checklist)."""

import importlib.util
import json
from pathlib import Path

import pytest

from demo_videos import paths

SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "qa-measure.py"


@pytest.fixture
def qa():
    spec = importlib.util.spec_from_file_location("qa_measure", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cache_defaults_to_the_pipelines_narration_cache(qa, tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_VIDEOS_CACHE", str(tmp_path / "c"))
    assert qa.parser().parse_args(["pub", "out"]).cache == paths.cache_dir() == tmp_path / "c"
    monkeypatch.delenv("DEMO_VIDEOS_CACHE")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert qa.parser().parse_args(["pub", "out"]).cache == paths.cache_dir() == tmp_path / "home" / ".cache" / "demo-videos"


def test_missing_marks_are_reported(qa, tmp_path, capsys):
    entry = tmp_path / "tts" / "ab" / "abc1"
    entry.mkdir(parents=True)
    (entry / "marks.json").write_text(json.dumps({"sentences": [{"start_s": 0.0, "text": "Hi."}]}))
    narration = [{"scene": "s", "beat": "a", "cache_key": "abc1", "duration_s": 1.0},
                 {"scene": "s", "beat": "b", "cache_key": "def2", "duration_s": 1.0},
                 {"scene": "s", "beat": "quiet", "cache_key": None, "duration_s": 0.0}]
    marks, missing = qa.load_marks(tmp_path, narration)
    assert list(marks) == ["abc1"] and missing == ["s/b"]
    err = capsys.readouterr().err
    assert "s/b" in err and "T8" in err and str(tmp_path) in err
