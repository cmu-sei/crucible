"""The stack config settings a local development stack (deploy/stack/aspire.yaml) needs: a
self-signed Keycloak (keycloak.verify_tls, keycloak.ca_file), seed users with other Keycloak
usernames (users.usernames), apps found in iframes by URL (frame_selector), and Caster's
Terraform version (apps.caster.vars.terraform_version)."""

import importlib.util
import json
import ssl
import urllib.parse

import yaml

from demo_videos import seeding
from demo_videos.stack import load as load_stack
from demo_videos.stack import parse as parse_stack

from .conftest import REPO
from .test_seed_caster import STACK as CASTER_STACK
from .test_seed_caster import FakeCaster

seed = seeding.package(REPO)
from seed import caster, core  # noqa: E402

BASE = {
    "keycloak": {"url": "https://localhost:8443", "realm": "crucible"},
    "apps": {
        "gallery": {"base_url": "http://localhost:4723", "client": "gallery.ui"},
        "cite": {"base_url": "http://localhost:4721/", "client": "cite.ui"},
    },
    "users": {"passwords": {"admin": "pw", "soc-1": "pw1"}},
}


def stack(**over):
    data = json.loads(json.dumps(BASE))
    for key, value in over.items():
        data[key] = {**data.get(key, {}), **value}
    return parse_stack(data, "<test>")


def test_usernames_map_seed_users_to_keycloak_usernames():
    s = stack(users={"usernames": {"admin": "exercise-admin"}})
    assert s.login_name("admin") == "exercise-admin"
    assert s.login_name("soc-1") == "soc-1"  # unmapped users keep their seed name
    assert stack().login_name("admin") == "admin"


def test_frame_selector_matches_the_app_base_url():
    s = stack()
    assert s.url_prefix("gallery") == "http://localhost:4723/"
    assert s.url_prefix("cite") == "http://localhost:4721/"  # a trailing slash isn't doubled
    assert s.frame_selector("gallery") == ('iframe[src^="http://localhost:4723/"], '
                                           'iframe[src="http://localhost:4723"]')


def test_keycloak_tls_settings(tmp_path):
    assert stack().keycloak_verify_tls is True and stack().keycloak_ca_file is None
    assert stack(keycloak={"verify_tls": False}).keycloak_verify_tls is False
    # load() resolves a relative ca_file against the config file's directory
    (tmp_path / "ca.pem").write_text("x")
    cfg = tmp_path / "stack.yaml"
    cfg.write_text(yaml.safe_dump({**BASE, "keycloak": {**BASE["keycloak"], "ca_file": "ca.pem"}}))
    assert load_stack(cfg).keycloak_ca_file == str(tmp_path / "ca.pem")


def test_configure_tls_sets_the_seed_transport_context():
    try:
        core.configure_tls(stack(keycloak={"verify_tls": False}))
        assert core._TLS_CONTEXT.verify_mode == ssl.CERT_NONE and not core._TLS_CONTEXT.check_hostname
        core.configure_tls(stack())
        assert core._TLS_CONTEXT is None
    finally:
        core.configure_tls(stack())


def test_tokens_sign_in_with_the_keycloak_username():
    forms = []

    def transport(method, url, headers, body):
        forms.append(urllib.parse.parse_qs(body.decode()))
        return 200, json.dumps({"access_token": "t", "expires_in": 300}).encode()

    s = stack(users={"usernames": {"admin": "exercise-admin"}})
    assert core.Tokens(s, transport).get("gallery.ui", "openid") == "t"
    assert forms[0]["username"] == ["exercise-admin"] and forms[0]["password"] == ["pw"]


def test_seed_users_imports_the_mapped_usernames(tmp_path):
    spec = importlib.util.spec_from_file_location("seed_users", REPO / "deploy" / "stack" / "seed-users.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cfg = tmp_path / "stack.yaml"
    cfg.write_text(yaml.safe_dump({"users": {"usernames": {"admin": "exercise-admin"}}}))
    usernames = mod.stack_usernames(cfg)
    assert usernames == {"admin": "exercise-admin"} and mod.stack_usernames(None) == {}
    pw = {u: "pw" for u in mod.USERS}
    users = {u["id"]: u["username"] for u in mod.partial_import(pw, "crucible", usernames)["users"]}
    assert users[seed.ids.user_id("admin")] == "exercise-admin"  # same fixed id, other username
    assert users[seed.ids.user_id("soc-1")] == "soc-1"


def test_caster_terraform_version_goes_on_the_top_level_directories():
    s = parse_stack({
        "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
        "apps": {"caster": {"base_url": "http://caster.test", "client": "caster.ui",
                            "vars": {"terraform_version": "1.17.2"}}},
        "users": {"passwords": {"admin": "pw"}},
    }, "<test>")
    fake = FakeCaster()
    logs = []
    (r,) = seed.run(s, ["caster"], transport=fake, log=logs.append)
    assert r.ok, logs
    dirs = fake.table("dirs").values()
    assert {d["name"]: d.get("terraformVersion") for d in dirs if not d.get("parentId")} == {
        "brightwater": "1.17.2", "exercise-network": "1.17.2", "demo-vms": "1.17.2"}
    assert all(not d.get("terraformVersion") for d in dirs if d.get("parentId"))  # they inherit it
    # without the var, Caster's default version (no terraformVersion sent)
    fake2 = FakeCaster()
    (r2,) = seed.run(CASTER_STACK, ["caster"], transport=fake2, log=lambda m: None)
    assert r2.ok and not any(d.get("terraformVersion") for d in fake2.table("dirs").values())
    assert caster.terraform_version(seed.Session(s, transport=fake, log=lambda m: None).app("caster")) == "1.17.2"


def _aspire_setup():
    spec = importlib.util.spec_from_file_location("aspire_setup", REPO / "deploy" / "stack" / "aspire-setup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_aspire_setup_finds_the_admin_password_like_the_stack_config(tmp_path, monkeypatch):
    """seed-users.py writes no password to passwords.yaml for a user whose
    $DEMO_VIDEOS_PASSWORD_<USER> is set, so Gameboard's engine key signs in with the password
    the way StackConfig.password finds it: the environment first, then the file."""
    mod = _aspire_setup()
    monkeypatch.setattr(mod, "HERE", tmp_path)  # never the real deploy/stack/passwords.yaml
    monkeypatch.setattr(mod, "CONFIG", tmp_path / "aspire.yaml")
    data = {"keycloak": {"url": "https://localhost:8443", "realm": "crucible"},
            "apps": {"topomojo": {"base_url": "http://localhost:4201",
                                  "vars": {"api_url": "http://localhost:5000"}}},
            "users": {"usernames": {"admin": "exercise-admin"}, "passwords_file": "passwords.yaml",
                      "password_env_prefix": "DEMO_VIDEOS_PASSWORD_"}}
    mod.CONFIG.write_text(yaml.safe_dump(data))
    signed_in = []
    monkeypatch.setattr(mod, "_user_token", lambda kc, realm, client, scope, user, pw: signed_in.append((user, pw))
                        or "tok")
    monkeypatch.setattr(mod, "_call", lambda method, url, token=None, body=None, **kw: (200, b'{"value": "k"}'))

    def engine():
        settings = tmp_path / "appsettings.Development.json"
        settings.unlink(missing_ok=True)
        assert mod.gameboard_engine(data, settings) == 0
        assert json.loads(settings.read_text())["Core"]["GameEngineClientSecret"] == "k"
        return signed_in.pop()

    # every password in the environment: seed-users.py writes no passwords.yaml
    monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_ADMIN", "from-env")
    assert engine() == ("exercise-admin", "from-env")
    # the file has the other users, not the admin
    (tmp_path / "passwords.yaml").write_text(yaml.safe_dump({"soc-1": "x"}))
    assert engine() == ("exercise-admin", "from-env")
    # no environment: the file's
    monkeypatch.delenv("DEMO_VIDEOS_PASSWORD_ADMIN")
    (tmp_path / "passwords.yaml").write_text(yaml.safe_dump({"admin": "from-file"}))
    assert engine() == ("exercise-admin", "from-file")
