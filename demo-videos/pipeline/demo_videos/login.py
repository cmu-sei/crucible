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

If a Keycloak form appears (`#username`), it fills in the user and password, submits, and
waits until the browser has left the Keycloak pages and the app's OIDC callback (a URL with
`code=` and `state=`): Gameboard, for one, only stores its tokens after the callback page has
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


def _on_keycloak(url: str, stack: StackConfig) -> bool:
    if stack.keycloak_url:
        kc = stack.resolve(stack.keycloak_url).rstrip("/")
        if url.startswith(kc + "/") or url == kc:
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
