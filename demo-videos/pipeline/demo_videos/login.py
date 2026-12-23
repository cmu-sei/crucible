"""Keycloak username/password sign-in, off camera.

The recorder calls `keycloak_login` before the scene's `setup` when the scene has `login:`.
It drives the page with Playwright directly (no cursor, no events): nothing here is filmed.

How it signs in, per app in the stack config (`apps.<app>`):

- if `login_url` is set, it opens that URL (a template with `{keycloak}`, `{realm}`,
  `{client}`, `{base_url}` and `{redirect_uri}`, URL-encoded where it matters);
- otherwise it opens `base_url + login_path` and lets the app redirect to Keycloak (the normal
  OIDC PKCE flow of the Crucible UIs);
- if `login_click` is set (a Playwright selector, for apps such as TopoMojo and Gameboard
  that show a landing page with a sign-in button instead of redirecting), it clicks that
  element once it appears, which starts the redirect.

If a Keycloak form appears (`#username`), it checks that the page is in the stack config's
`keycloak.realm` on its `keycloak.url` (the same scheme, host and port, default ports
normalized, and a path under `<its path>/realms/<realm>/`), and refuses with LoginFailed
otherwise: it never types a password into another site or realm. Then it fills in the user
and password, submits, and waits until the browser has left the Keycloak pages and the
app's OIDC callback (a URL with `code=` and `state=`): Gameboard, for one, only stores its tokens after the callback page has
exchanged the code, so navigating away earlier signs the user out again. If no form appears within a few
seconds, the user is taken to be signed in already (a session cookie from an earlier take).
"""

from __future__ import annotations

import time
from urllib.parse import parse_qs, quote, urlsplit

from .browser import goto_when_up
from .stack import StackConfig

USERNAME = "#username"
PASSWORD = "#password"
SUBMIT = "#kc-login"
ERRORS = "#input-error, .kc-feedback-text, #kc-error-message, .alert-error"


class LoginFailed(RuntimeError):
    pass


def login_url(stack: StackConfig, app: str) -> str:
    a = stack.app(app)
    base = stack.resolve(a.base_url)
    if a.login_url:
        kc = stack.resolve(stack.keycloak_url) if stack.keycloak_url else ""
        return stack.resolve(a.login_url.format(
            keycloak=kc.rstrip("/"), realm=stack.keycloak_realm, client=quote(a.client or "", safe=""),
            base_url=base.rstrip("/"), redirect_uri=quote(base.rstrip("/") + "/", safe="")))
    return base.rstrip("/") + "/" + a.login_path.lstrip("/")


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin(u) -> tuple[str, str | None, int | None]:
    """(scheme, host, port) of a split URL, with the scheme's default port filled in, as the
    browser drops it (`https://k:443/` is `https://k/`). Raises ValueError on a malformed port."""
    scheme = u.scheme.lower()
    return scheme, u.hostname, u.port if u.port is not None else _DEFAULT_PORTS.get(scheme)


def _on_configured_keycloak(url: str, stack: StackConfig) -> bool:
    """`url` is in the stack config's realm on its `keycloak.url`: the same scheme, host and port
    (a default port spelled out or not), and a path under `<its path>/realms/<keycloak.realm>/`.
    The only pages the recorder types a password into."""
    if not stack.keycloak_url:
        return False
    kc, u = urlsplit(stack.resolve(stack.keycloak_url)), urlsplit(url)
    try:
        same = _origin(u) == _origin(kc)
    except ValueError:  # a malformed port
        return False
    realm = kc.path.rstrip("/") + "/realms/" + quote(stack.keycloak_realm, safe="") + "/"
    return same and u.path.startswith(realm)


def _on_keycloak(url: str, stack: StackConfig) -> bool:
    if _on_configured_keycloak(url, stack):
        return True
    return "/protocol/openid-connect/" in url or "/login-actions/" in url


def _on_callback(url: str) -> bool:
    """The app's OIDC redirect callback, before it has exchanged the code for tokens."""
    q = parse_qs(urlsplit(url).query)
    return "code" in q and "state" in q


#: How long to wait for an app to leave its OIDC callback page before carrying on anyway.
CALLBACK_WAIT_S = 15.0


def keycloak_login(page, stack: StackConfig, app: str, user: str, *, timeout_s: float = 30.0,
                   form_wait_s: float = 8.0) -> bool:
    """Sign `user` in to `app`. Returns True if a form was filled in, False if the user was
    already signed in. Raises LoginFailed with Keycloak's error text on failure."""
    password = stack.password(user)
    goto_when_up(page, login_url(stack, app), wait_until="domcontentloaded", timeout=timeout_s * 1000)
    form = page.locator(USERNAME)
    try:
        click = stack.app(app).login_click
        if click:
            # Either the sign-in button (not signed in) or the form (the app redirected anyway).
            page.locator(click).or_(form).first.wait_for(state="visible", timeout=form_wait_s * 1000)
            if not form.is_visible():
                page.locator(click).first.click()
        form.wait_for(state="visible", timeout=form_wait_s * 1000)
    except Exception:
        if _on_keycloak(page.url, stack):
            raise LoginFailed(f"{app}: on the Keycloak pages but no login form ({page.url.split('?')[0]})") from None
        return False
    if not _on_configured_keycloak(page.url, stack):
        raise LoginFailed(f"{app}: the sign-in form is at {page.url.split('?')[0]}, which is not the configured "
                          f"Keycloak ({stack.keycloak_url or 'no keycloak.url in the stack config'}); "
                          "no credentials were entered")
    form.fill(stack.login_name(user))
    page.locator(PASSWORD).fill(password)
    page.locator(SUBMIT).click()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        page.wait_for_timeout(200)
        try:
            still_form = page.locator(USERNAME).is_visible()
        except Exception:
            still_form = False  # navigating
        if not still_form and not _on_keycloak(page.url, stack):
            page.wait_for_load_state("domcontentloaded")
            until = min(deadline, time.monotonic() + CALLBACK_WAIT_S)
            while _on_callback(page.url) and time.monotonic() < until:
                page.wait_for_timeout(200)
            page.wait_for_load_state("domcontentloaded")
            return True
        err = page.locator(ERRORS)
        try:
            texts = [t.strip() for t in err.all_inner_texts() if t.strip()]
        except Exception:
            texts = []
        if texts and still_form:
            raise LoginFailed(f"{app}: Keycloak refused {user!r}: {texts[0]}")
    raise LoginFailed(f"{app}: sign-in as {user!r} did not finish in {timeout_s:.0f} s")
