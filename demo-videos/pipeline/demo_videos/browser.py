"""Playwright's Chromium, launched headed on the take's X display and attached over CDP.

The recorder starts the Chromium binary itself (so the window is a normal X client: kiosk,
1920x1080, device scale factor 1.25), then attaches Playwright with `connect_over_cdp`.
The CSS viewport is 1536x864 (1920x1080 / 1.25).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

SCALE = 1.25
WIDTH, HEIGHT = 1920, 1080

BASE_FLAGS = [
    "--kiosk",
    f"--window-size={WIDTH},{HEIGHT}",
    "--window-position=0,0",
    f"--force-device-scale-factor={SCALE}",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-infobars",
    "--disable-session-crashed-bubble",
    "--hide-crash-restore-bubble",
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-default-apps",
    "--disable-extensions",
    "--disable-features=Translate,MediaRouter,OptimizationHints,AutofillServerCommunication,"
    "PasswordManagerOnboarding,PrivacySandboxSettings4,HttpsUpgrades",
    "--password-store=basic",
    "--use-mock-keychain",
    "--disable-gpu",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--lang=en-US",
]

#: Written to the fresh profile's Default/Preferences before launch. Without them Chromium
#: offers to save the Keycloak password after sign-in: a "Save password?" bubble in the top
#: right corner that stays up on camera and swallows clicks there (the in-page hit test
#: can't see browser UI). The --disable-features flag above doesn't stop it.
PROFILE_PREFS = {
    "credentials_enable_service": False,
    "credentials_enable_autosignin": False,
    "profile": {"password_manager_enabled": False, "password_manager_leak_detection": False},
    "autofill": {"profile_enabled": False, "credit_card_enabled": False},
    # no red squiggles under names typed on camera ("LockHarbor")
    "browser": {"enable_spellchecking": False},
    "spellcheck": {"dictionaries": [], "use_spelling_service": False},
}


def write_profile_prefs(profile: str | os.PathLike) -> Path:
    """Write PROFILE_PREFS as the profile's Default/Preferences; returns the file."""
    path = Path(profile) / "Default" / "Preferences"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(PROFILE_PREFS))
    return path


#: Flags whose values may name in-cluster hosts: kept out of meta.json.
PRIVATE_FLAG_PREFIXES = ("--host-resolver-rules", "--unsafely-treat-insecure-origin-as-secure",
                         "--user-data-dir", "--remote-debugging-port", "--proxy-server")


#: Chromium's errors for a host that isn't answering at all (no pod behind the Service yet):
#: worth waiting out, unlike an HTTP error or a page that loads wrong.
UNREACHABLE = ("net::ERR_CONNECTION_REFUSED", "net::ERR_CONNECTION_RESET", "net::ERR_EMPTY_RESPONSE",
               "net::ERR_CONNECTION_CLOSED", "net::ERR_ADDRESS_UNREACHABLE")
#: How long `goto_when_up` keeps retrying an unreachable app. The stack's UIs are one nginx pod
#: (crucible-web); a node move or restart leaves it unreachable for tens of seconds.
UP_WAIT_S = 120.0


def goto_when_up(page: Any, url: str, *, up_wait_s: float = UP_WAIT_S, retry_s: float = 3.0,
                 log: Any = None, **kwargs: Any) -> Any:
    """`page.goto(url, **kwargs)`, retried while the host refuses connections (UNREACHABLE)
    for up to `up_wait_s`: a stack whose web server restarts mid-render (refusing connections
    for a minute or so) would otherwise fail the take."""
    deadline = time.monotonic() + up_wait_s
    while True:
        try:
            return page.goto(url, **kwargs)
        except Exception as e:  # noqa: BLE001 - Playwright's Error; re-raised below
            if not any(m in str(e) for m in UNREACHABLE) or time.monotonic() + retry_s > deadline:
                raise
            if log:
                log(f"{url} not answering ({str(e).splitlines()[0][:120]}); retrying in {retry_s:.0f} s")
            time.sleep(retry_s)


class BrowserError(RuntimeError):
    pass


def public_flags(flags: list[str]) -> list[str]:
    return [f for f in flags if not f.startswith(PRIVATE_FLAG_PREFIXES)]


def chromium_executable() -> str:
    """Playwright's bundled Chromium (or $DEMO_VIDEOS_CHROMIUM)."""
    env = os.environ.get("DEMO_VIDEOS_CHROMIUM")
    if env:
        return env
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        exe = p.chromium.executable_path
    if not Path(exe).exists():
        raise BrowserError(f"Playwright's Chromium is not installed at {exe} (run pipeline/bin/install-runtime.sh)")
    return exe


class Browser:
    """`with Browser(env, extra_flags) as b: b.page ...`"""

    def __init__(self, env: dict[str, str], extra_flags: list[str] | None = None, *,
                 log_path: Path | None = None, executable: str | None = None):
        self.env = env
        self.extra_flags = list(extra_flags or [])
        self.log_path = log_path
        self.executable = executable
        self.flags: list[str] = []
        self.version: str | None = None
        self._proc: subprocess.Popen | None = None
        self._profile: str | None = None
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None

    def start(self) -> Browser:
        from playwright.sync_api import sync_playwright

        exe = self.executable or chromium_executable()
        self._profile = tempfile.mkdtemp(prefix="wt-chromium-")
        write_profile_prefs(self._profile)
        self.flags = BASE_FLAGS + self.extra_flags
        if os.geteuid() == 0:
            # Chromium's sandbox needs user namespaces as root; --test-type hides the warning bar.
            self.flags += ["--no-sandbox", "--test-type"]
        argv = [exe, f"--user-data-dir={self._profile}", "--remote-debugging-port=0",
                "--remote-debugging-address=127.0.0.1", *self.flags, "about:blank"]
        log = open(self.log_path, "ab") if self.log_path else subprocess.DEVNULL
        try:
            self._proc = subprocess.Popen(argv, env=self.env, stdout=log, stderr=subprocess.STDOUT,
                                          start_new_session=True)
        finally:
            if self.log_path:
                log.close()
        port_file = Path(self._profile) / "DevToolsActivePort"
        deadline = time.monotonic() + 30
        port = None
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                raise BrowserError(f"Chromium exited ({self._proc.returncode}); see {self.log_path}")
            if port_file.exists():
                lines = port_file.read_text().split()
                if lines:
                    port = int(lines[0])
                    break
            time.sleep(0.1)
        if port is None:
            self.stop()
            raise BrowserError("Chromium did not open its DevTools port in 30 s")
        endpoint = f"http://127.0.0.1:{port}"
        info: dict[str, Any] = json.loads(urllib.request.urlopen(endpoint + "/json/version", timeout=10).read())
        self.version = str(info.get("Browser", "")).split("/")[-1] or None
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.connect_over_cdp(endpoint)
        self.context = self.browser.contexts[0]
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        return self

    def stop(self) -> None:
        try:
            if self.browser is not None:
                self.browser.close()
        except Exception:
            pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self.browser = self._pw = None
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
        if self._profile:
            shutil.rmtree(self._profile, ignore_errors=True)
            self._profile = None

    def __enter__(self) -> Browser:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
