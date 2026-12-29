"""Release pins (releases.yaml), shipping changes between commits, and the `releases` command."""

import json
import subprocess
from pathlib import Path

import pytest

from demo_videos import cli, releases


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def make_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    return path


def commit(repo: Path, files: dict[str, str], msg: str) -> str:
    for name, text in files.items():
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


PINS = """\
format: 1
apps:
  player: [Player.Api, Player.Ui]
  vm: [Vm.Api, Vm.Ui, Console.Ui]
  caster: [Caster.Ui]
repos:
  Player.Api: {github: cmu-sei/player.api, path: player/player.api, tag: 3.11.1, commit: a1}
  Player.Ui: {github: cmu-sei/player.ui, path: player/player.ui, tag: 3.8.1, commit: b2}
  Vm.Api: {github: cmu-sei/vm.api, path: player/vm.api, tag: 3.14.1, commit: c3}
  Vm.Ui: {github: cmu-sei/vm.ui, path: player/vm.ui, tag: 3.10.1, commit: d4}
  Console.Ui: {github: cmu-sei/console.ui, path: player/console.ui, tag: 3.7.1, commit: e5}
  Caster.Ui: {github: cmu-sei/caster.ui, path: caster/caster.ui, tag: 3.9.0, commit: f6}
"""


def test_load_pins_maps_apps_to_repos(tmp_path):
    (tmp_path / "releases.yaml").write_text(PINS)
    pins = releases.load_pins(tmp_path)
    got = [p.repo for p in pins.repos_for({"player", "vm", "nosuchapp"})]
    assert got == ["Console.Ui", "Player.Api", "Player.Ui", "Vm.Api", "Vm.Ui"]
    assert pins.repos["Player.Ui"] == releases.Pin("Player.Ui", "cmu-sei/player.ui", "player/player.ui", "3.8.1", "b2")


def test_load_pins_without_a_file_is_empty(tmp_path):
    pins = releases.load_pins(tmp_path)
    assert pins.apps == {} and pins.repos == {}


def test_shipping_changes_ignores_ci_tests_and_docs(tmp_path):
    repo = make_repo(tmp_path / "r")
    a = commit(repo, {"src/app.ts": "1", "package.json": "{}"}, "a")
    b = commit(repo, {".github/workflows/x.yml": "on: push", "src/app.spec.ts": "t", "README.md": "r",
                      "docs/guide.md": "g"}, "b")
    c = commit(repo, {"src/app.ts": "2", "package.json": '{"v": 2}'}, "c")
    assert releases.shipping_changes(repo, a, b) == []
    assert releases.shipping_changes(repo, b, c) == ["package.json", "src/app.ts"]
    assert releases.shipping_changes(repo, c, a) == ["package.json", "src/app.ts"]


def fake_gh(responses: dict[tuple[str, ...], object]):
    """A stand-in for subprocess.run that answers `gh ...` calls from `responses`, keyed by the
    argv after `gh` up to (not including) the first option that starts with `--json`."""
    calls = []

    def run(argv, **kw):
        assert argv[0] == "gh"
        key = tuple(a for a in argv[1:] if not a.startswith("--json"))
        key = key[:key.index("-q")] if "-q" in key else key
        calls.append(key)
        for k, v in responses.items():
            if key[:len(k)] == k:
                return subprocess.CompletedProcess(argv, 0, json.dumps(v), "")
        return subprocess.CompletedProcess(argv, 1, "", "not found")

    run.calls = calls
    return run


def test_latest_release_parses_gh_json():
    run = fake_gh({("release", "list"): [{"tagName": "3.8.1", "publishedAt": "2026-12-18T00:00:00Z"}]})
    assert releases.latest_release("cmu-sei/player.ui", run=run) == ("3.8.1", "2026-12-18T00:00:00Z")
    assert "--exclude-pre-releases" in run.calls[0] and "cmu-sei/player.ui" in run.calls[0]


def test_latest_release_none_when_no_release():
    assert releases.latest_release("cmu-sei/none", run=fake_gh({("release", "list"): []})) is None


def pinned_tree(tmp_path) -> tuple[Path, Path, str, str]:
    """A docs root with releases.yaml pinning Caster.Ui at 3.9.0, and a source root whose
    caster/caster.ui clone has tags 3.9.0 and 3.10.0-rc1."""
    root = tmp_path / "root"
    root.mkdir()
    src = tmp_path / "src"
    clone = make_repo(src / "caster" / "caster.ui")
    c1 = commit(clone, {"a": "1"}, "one")
    git(clone, "tag", "3.9.0")
    c2 = commit(clone, {"a": "2"}, "two")
    git(clone, "tag", "3.10.0-rc1")
    (root / "releases.yaml").write_text(
        "format: 1\napps:\n  caster: [Caster.Ui]\nrepos:\n"
        f"  Caster.Ui: {{github: cmu-sei/caster.ui, path: caster/caster.ui, tag: 3.9.0, commit: {c1}}}\n")
    return root, src, c1, c2


def test_update_refuses_prerelease(tmp_path, monkeypatch, capsys):
    root, src, c1, _ = pinned_tree(tmp_path)
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(root))
    monkeypatch.setenv("DEMO_VIDEOS_SOURCE_ROOT", str(src))
    before = (root / "releases.yaml").read_text()
    monkeypatch.setattr(releases, "_run", fake_gh({("release", "view", "3.10.0-rc1"): {"isPrerelease": True, "isDraft": False}}))
    assert cli.main(["releases", "--update", "Caster.Ui=3.10.0-rc1"]) == 2
    assert (root / "releases.yaml").read_text() == before
    assert "pre-release" in capsys.readouterr().err


def test_update_rewrites_tag_and_commit(tmp_path, monkeypatch):
    root, src, _, c2 = pinned_tree(tmp_path)
    clone = src / "caster" / "caster.ui"
    git(clone, "tag", "3.10.0", c2)
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(root))
    monkeypatch.setenv("DEMO_VIDEOS_SOURCE_ROOT", str(src))
    monkeypatch.setattr(releases, "_run", fake_gh({("release", "view", "3.10.0"): {"isPrerelease": False, "isDraft": False}}))
    assert cli.main(["releases", "--update", "Caster.Ui=3.10.0"]) == 0
    pin = releases.load_pins(root).repos["Caster.Ui"]
    assert (pin.tag, pin.commit) == ("3.10.0", c2)
    assert releases.load_pins(root).apps == {"caster": ["Caster.Ui"]}


def test_check_flags_a_newer_release(tmp_path, monkeypatch, capsys):
    root, src, _, _ = pinned_tree(tmp_path)
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(root))
    monkeypatch.setenv("DEMO_VIDEOS_SOURCE_ROOT", str(src))
    monkeypatch.setattr(releases, "_run", fake_gh(
        {("release", "list"): [{"tagName": "3.10.0", "publishedAt": "2026-12-20T00:00:00Z"}]}))
    assert cli.main(["releases", "--check"]) == 0
    assert "Caster.Ui pinned 3.9.0 latest 3.10.0 newer" in capsys.readouterr().out


def test_markdown_inside_app_sources_ships(tmp_path):
    repo = make_repo(tmp_path / "r")
    a = commit(repo, {"README.md": "1"}, "a")
    b = commit(repo, {"src/assets/help.md": "help", "wwwroot/terms.md": "t", "CHANGELOG.md": "c"}, "b")
    assert releases.shipping_changes(repo, a, b) == ["src/assets/help.md", "wwwroot/terms.md"]


def clone_at(tmp_path, tag="3.9.0"):
    """source root `src` with caster/caster.ui at commit c1 tagged `tag`, plus a later commit c2."""
    src = tmp_path / "src"
    clone = make_repo(src / "caster" / "caster.ui")
    c1 = commit(clone, {"a": "1"}, "one")
    git(clone, "tag", tag)
    c2 = commit(clone, {"a": "2"}, "two")
    git(clone, "checkout", "-q", "--detach", tag)
    return src, clone, c1, c2


def pin(tag, sha):
    return releases.Pin("Caster.Ui", "cmu-sei/caster.ui", "caster/caster.ui", tag, sha)


def test_check_clones_ok_at_pin(tmp_path):
    src, _, c1, _ = clone_at(tmp_path)
    meta, problems = releases.check_clones(src, [pin("3.9.0", c1)])
    assert problems == []
    assert meta == {"Caster.Ui": {"tag": "3.9.0", "commit": c1, "released": True}}


def test_check_clones_reports_dirty(tmp_path):
    src, clone, c1, _ = clone_at(tmp_path)
    (clone / "a").write_text("local edit")
    meta, problems = releases.check_clones(src, [pin("3.9.0", c1)])
    assert len(problems) == 1 and "uncommitted changes" in problems[0]
    assert meta["Caster.Ui"]["released"] is False


def test_check_clones_reports_missing_tag(tmp_path):
    src, _, c1, _ = clone_at(tmp_path)
    _, problems = releases.check_clones(src, [pin("3.10.0", "0" * 40)])
    assert len(problems) == 1 and "git fetch --tags" in problems[0]


def test_check_clones_reports_wrong_commit(tmp_path):
    src, clone, c1, c2 = clone_at(tmp_path)
    git(clone, "checkout", "-q", "--detach", c2)
    meta, problems = releases.check_clones(src, [pin("3.9.0", c1)])
    assert len(problems) == 1 and "check out 3.9.0" in problems[0]
    assert meta["Caster.Ui"] == {"tag": None, "commit": c2, "released": False}


def test_check_clones_reports_missing_clone(tmp_path):
    _, problems = releases.check_clones(tmp_path, [pin("3.9.0", "0" * 40)])
    assert len(problems) == 1 and "no clone" in problems[0]


def gate_root(tmp_path, c1):
    root = tmp_path / "root"
    root.mkdir()
    (root / "releases.yaml").write_text(
        "format: 1\napps:\n  caster: [Caster.Ui]\nrepos:\n"
        f"  Caster.Ui: {{github: cmu-sei/caster.ui, path: caster/caster.ui, tag: '3.9.0', commit: {c1}}}\n")
    return root


def test_release_gate_passes_at_pins(tmp_path):
    src, _, c1, _ = clone_at(tmp_path)
    meta, draft = releases.release_gate(gate_root(tmp_path, c1), {"caster"}, src, unreleased=False)
    assert draft is False and meta["Caster.Ui"]["released"] is True


def test_release_gate_refuses_unreleased_code(tmp_path):
    src, clone, c1, c2 = clone_at(tmp_path)
    git(clone, "checkout", "-q", "--detach", c2)
    with pytest.raises(releases.ReleaseError, match="--unreleased"):
        releases.release_gate(gate_root(tmp_path, c1), {"caster"}, src, unreleased=False)


def test_release_gate_records_a_draft_when_asked(tmp_path):
    src, clone, c1, c2 = clone_at(tmp_path)
    git(clone, "checkout", "-q", "--detach", c2)
    meta, draft = releases.release_gate(gate_root(tmp_path, c1), {"caster"}, src, unreleased=True)
    assert draft is True and meta["Caster.Ui"]["commit"] == c2


def test_release_gate_needs_a_source_root(tmp_path):
    _, _, c1, _ = clone_at(tmp_path)
    with pytest.raises(releases.ReleaseError, match="source_root"):
        releases.release_gate(gate_root(tmp_path, c1), {"caster"}, None, unreleased=False)


def test_release_gate_ignores_scenes_without_pinned_apps(tmp_path):
    _, _, c1, _ = clone_at(tmp_path)
    assert releases.release_gate(gate_root(tmp_path, c1), set(), None, unreleased=False) == ({}, False)


@pytest.mark.parametrize("dry_run,draft,fp,link", [(False, False, "fp", True), (True, False, "fp", False),
                                                   (False, True, "fp", False), (False, False, None, False)])
def test_only_release_takes_are_linked_to_their_fingerprint(dry_run, draft, fp, link):
    from demo_videos.recorder import should_link

    assert should_link(dry_run=dry_run, draft=draft, fp=fp) is link


def test_release_gate_refuses_an_app_without_pins(tmp_path):
    # an app missing from releases.yaml has no release to name: a draft, never "legacy"
    src, _, c1, _ = clone_at(tmp_path)
    root = gate_root(tmp_path, c1)
    with pytest.raises(releases.ReleaseError, match="newapp"):
        releases.release_gate(root, {"caster", "newapp"}, src, unreleased=False)
    meta, draft = releases.release_gate(root, {"caster", "newapp"}, src, unreleased=True)
    assert draft is True and meta["Caster.Ui"]["released"] is True


def built_pin(c1, built):
    return releases.Pin("Caster.Ui", "cmu-sei/caster.ui", "caster/caster.ui", "3.9.0", c1, built)


def test_check_clones_refuses_a_build_older_than_the_checkout(tmp_path):
    import os, time
    src, clone, c1, _ = clone_at(tmp_path)
    (clone / "dist").mkdir()
    (clone / "dist" / "main.js").write_text("old build")
    old = time.time() - 3600
    os.utime(clone / "dist" / "main.js", (old, old))
    meta, problems = releases.check_clones(src, [built_pin(c1, "dist")])
    assert len(problems) == 1 and "older than" in problems[0] and "dist" in problems[0]
    assert meta["Caster.Ui"]["released"] is False
    (clone / "dist" / "main.js").write_text("new build")  # rebuilt after the checkout
    assert releases.check_clones(src, [built_pin(c1, "dist")])[1] == []


def test_check_clones_refuses_a_missing_build(tmp_path):
    src, _, c1, _ = clone_at(tmp_path)
    _, problems = releases.check_clones(src, [built_pin(c1, "dist")])
    assert len(problems) == 1 and "no build" in problems[0]


def test_built_survives_load_and_write(tmp_path):
    root = tmp_path
    (root / "releases.yaml").write_text(
        "format: 1\napps:\n  caster: [Caster.Ui]\nrepos:\n"
        "  Caster.Ui: {github: cmu-sei/caster.ui, path: caster/caster.ui, tag: '3.9.0', commit: abc, built: dist}\n")
    pins = releases.load_pins(root)
    assert pins.repos["Caster.Ui"].built == "dist"
    releases.write_pins(root, pins)
    assert releases.load_pins(root).repos["Caster.Ui"].built == "dist"


def test_update_keeps_the_build_path(tmp_path, monkeypatch):
    root, src, _, c2 = pinned_tree(tmp_path)
    p = root / "releases.yaml"
    p.write_text(p.read_text().replace("commit: ", "built: dist, commit: "))
    git(src / "caster" / "caster.ui", "tag", "3.10.0", c2)
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(root))
    monkeypatch.setenv("DEMO_VIDEOS_SOURCE_ROOT", str(src))
    monkeypatch.setattr(releases, "_run", fake_gh({("release", "view", "3.10.0"): {"isPrerelease": False, "isDraft": False}}))
    assert cli.main(["releases", "--update", "Caster.Ui=3.10.0"]) == 0
    assert releases.load_pins(root).repos["Caster.Ui"].built == "dist"
