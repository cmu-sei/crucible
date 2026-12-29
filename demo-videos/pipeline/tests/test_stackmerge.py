"""Stack config fragments (demo_videos/stackmerge.py, `demo-videos stack-merge`): an app that
isn't part of the Crucible deployment (GraySpace) added to the stack config, with the examples
in deploy/stack/."""

from pathlib import Path

import pytest
import yaml

from demo_videos import stackmerge
from demo_videos.cli import main
from demo_videos.stack import load

REPO = Path(__file__).resolve().parents[2]
BASE = REPO / "deploy" / "stack" / "stack.example.yaml"
GRAYSPACE = REPO / "deploy" / "stack" / "grayspace.example.yaml"


def test_the_example_stack_config_parses():
    cfg = load(BASE)
    assert {"player", "vm", "caster", "alloy", "steamfitter", "cite", "gallery", "blueprint", "topomojo",
            "gameboard", "ghosts", "fixture"} <= set(cfg.apps)
    assert cfg.keycloak_url.startswith("https://") and cfg.keycloak_realm == "crucible"
    for name, app in cfg.apps.items():
        if name != "fixture":
            assert app.base_url.startswith("https://") and ".example." in app.base_url, name
    assert cfg.apps["ghosts"].client is None
    # a relative passwords file is next to the config file
    assert Path(cfg.passwords_file) == BASE.parent / "passwords.yaml"


def test_the_grayspace_fragment_adds_only_grayspace(tmp_path):
    out = tmp_path / "stack.yaml"
    assert main(["stack-merge", "--out", str(out), str(BASE), str(GRAYSPACE)]) == 0
    merged, base = load(out), load(BASE)
    assert set(merged.apps) == set(base.apps) | {"grayspace"}
    for name, app in base.apps.items():
        assert merged.apps[name] == app
    gs = merged.apps["grayspace"]
    assert gs.base_url == "http://localhost:8088" and gs.login_path == "/signin"
    assert gs.vars["api_url"] == gs.base_url and gs.vars["map_deployment"] == "net1"
    assert merged.keycloak_url == base.keycloak_url and merged.chromium_flags == base.chromium_flags
    assert merged.host_resolver_rules == base.host_resolver_rules
    assert merged.insecure_origins_as_secure == base.insecure_origins_as_secure


def test_missing_files_are_skipped(tmp_path, capsys):
    out = tmp_path / "stack.yaml"
    assert main(["stack-merge", "--out", str(out), str(tmp_path / "none.yaml"), str(GRAYSPACE),
                 str(tmp_path / "gone.yaml")]) == 0
    assert set(load(out).apps) == {"fixture", "grayspace"}  # the built-in default, plus GraySpace


@pytest.mark.parametrize("frag, msg", [
    ({"apps": {"player": {"base_url": "http://x"}}}, "already in the base"),
    ({"keycloak": {"url": "http://evil"}, "apps": {"x": {"base_url": "http://x"}}}, "unexpected keys"),
    ({"chromium": {"flags": ["--no-sandbox"]}, "apps": {"x": {"base_url": "http://x"}}}, "only insecure_origins"),
    ({"apps": {}}, "at least one app"),
    ({"apps": {"x": {}}}, "base_url is required"),
])
def test_a_fragment_may_only_add(tmp_path, frag, msg, capsys):
    f = tmp_path / "frag.yaml"
    f.write_text(yaml.safe_dump(frag))
    out = tmp_path / "stack.yaml"
    assert main(["stack-merge", "--out", str(out), str(BASE), str(f)]) == 2
    assert msg in capsys.readouterr().err and not out.exists()


def test_merge_keeps_order_and_dedupes_origins():
    base = {"chromium": {"insecure_origins_as_secure": ["http://a"]}, "apps": {"a": {"base_url": "http://a"}}}
    frag = {"chromium": {"insecure_origins_as_secure": ["http://a", "http://b"]}, "apps": {"b": {"base_url": "http://b"}}}
    out = stackmerge.merge(base, [("f", frag)])
    assert out["chromium"]["insecure_origins_as_secure"] == ["http://a", "http://b"]
    assert list(out["apps"]) == ["a", "b"] and base["apps"] == {"a": {"base_url": "http://a"}}


def test_a_relative_passwords_file_stays_next_to_the_base(tmp_path):
    out = tmp_path / "elsewhere" / "stack.yaml"
    assert main(["stack-merge", "--out", str(out), str(BASE), str(GRAYSPACE)]) == 0
    assert Path(load(out).passwords_file) == BASE.parent.resolve() / "passwords.yaml"
