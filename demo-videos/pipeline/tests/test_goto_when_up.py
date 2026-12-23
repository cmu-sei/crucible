"""browser.goto_when_up: wait out an app that refuses connections (crucible-web moving node),
fail at once on anything else (docs/reviews/site-failures-2026-12-03.md)."""

import pytest

from demo_videos import browser


class Page:
    def __init__(self, errors):
        self.errors, self.calls = list(errors), 0

    def goto(self, url, **kw):
        self.calls += 1
        if self.errors:
            raise RuntimeError(self.errors.pop(0))
        return f"ok {url} {kw}"


REFUSED = "Page.goto: net::ERR_CONNECTION_REFUSED at http://cite.crucible.example.com/"


def test_retries_while_refused_then_loads(monkeypatch):
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    page, logs = Page([REFUSED, REFUSED]), []
    assert browser.goto_when_up(page, "http://x/", wait_until="load", log=logs.append).startswith("ok http://x/")
    assert page.calls == 3 and len(logs) == 2


def test_other_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    page = Page(["Page.goto: Timeout 60000ms exceeded."])
    with pytest.raises(RuntimeError, match="Timeout"):
        browser.goto_when_up(page, "http://x/")
    assert page.calls == 1


def test_gives_up_after_the_wait(monkeypatch):
    clock = iter(range(0, 10_000, 10))
    monkeypatch.setattr(browser.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    page = Page([REFUSED] * 100)
    with pytest.raises(RuntimeError, match="ERR_CONNECTION_REFUSED"):
        browser.goto_when_up(page, "http://x/", up_wait_s=60)
    assert 2 <= page.calls < 100
