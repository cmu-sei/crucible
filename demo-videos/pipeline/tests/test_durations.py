"""Minutes:seconds formatting on the review site and in the review material: values just
under a whole minute round up to the next minute instead of showing ":60.0"."""

import importlib.util
from pathlib import Path

import pytest

from demo_videos.site import _dur

BIN = Path(__file__).resolve().parents[1] / "bin" / "review-material.py"


def _mmss():
    spec = importlib.util.spec_from_file_location("review_material", BIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.mmss


CASES = [(0, "0:00.0"), (6.5, "0:06.5"), (59.96, "1:00.0"), (179.9667, "3:00.0"),
         (180.0333, "3:00.0"), (196.2, "3:16.2"), (419.94, "6:59.9"), (419.96, "7:00.0"), (61.04, "1:01.0")]


@pytest.mark.parametrize("seconds,text", CASES)
def test_site_duration(seconds, text):
    assert _dur(seconds) == text


@pytest.mark.parametrize("seconds,text", CASES)
def test_review_material_mmss(seconds, text):
    assert _mmss()(seconds) == text


def test_site_duration_ignores_junk():
    assert _dur(None) == "" and _dur("x") == ""
