"""The Gameboard scenes' home-page card helpers (videos/gameboard/scenes/enroll.py, join.py
and play.py): they must pick the seeded game's card, not the first card whose text contains
its name, and the Open Game button on that card.

The browser test renders a copy of Gameboard 3.36's landing-page card markup
(home/landing/landing.component.html and utility/components/game-card) in headless Chromium,
with similarly named games listed first. It's marked `media` (it needs Chromium)."""

import importlib.util

import pytest

from .conftest import REPO

SCENES = ("enroll", "join", "play")


def scene(name):
    p = REPO / "videos" / "gameboard" / "scenes" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"gameboard_scene_{name}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_scene_card_texts_are_the_seeded_games():
    from demo_videos import seeding

    gameboard = seeding.package(REPO).module("gameboard")
    body = gameboard.game_body()
    for name in SCENES:
        mod = scene(name)
        assert mod.GAME == gameboard.GAME_NAME, name
        assert (mod.CARD_BADGE, mod.CARD_TITLE) == (body["cardText1"], body["cardText2"]), name


def _card(gid, text1, text2, text3="Teams of 1-2"):
    # landing.component.html's gameWrapper with game-card.component.html inside; every card
    # gets its overlay (Gameboard shows it on the hovered one only), so a page-wide Open Game
    # button would be ambiguous
    return f"""
  <div class="card-wrapper col-lg-3 col-md-4 col-6 mb-4" tabindex="0">
    <div class="hover-wrapper" data-test-game="{gid}">
      <app-game-card>
        <div class="card bg-dark comp-card h-100 w-100 mx-auto">
          <div class="game-front position-absolute" style="top: 15px; left: 2px;">
            <h2>
              <span class="badge badge-indigo cool-badge m-1 lb-font text-upper">
                <span>{text1}</span>
              </span>
            </h2>
          </div>
          <div class="d-flex flex-column p-0 h-100">
            <div class="game-tag-bg px-1 my-auto">
              <h1 class="text-white text-center">
                {text2}
              </h1>
            </div>
            <h2>
              <span class="badge d-flex justify-content-end m-1 lb-font text-upper">{text3}</span>
            </h2>
          </div>
        </div>
      </app-game-card>
      <div class="overlay py-4 px-4 d-flex">
        <div class="rounded text-center py-3 px-2 mx-3 my-auto w-100">
          <h5 class="mb-0 font-weight-bold">Registration</h5>
          <p>Closes in 3 days</p>
          <button class="btn btn-outline-success btn-lg mx-1 mt-4 open-button"
                  onclick="window.opened = '{gid}'">
            <h2 class="p-0 m-0 font-weight-bold">
              Open Game
            </h2>
          </button>
        </div>
      </div>
    </div>
  </div>"""


PAGE = f"""<!doctype html><html><body>
<div class="row my-4">
  <div class="col-12 mx-0 px-0 mb-2"><h2>Featured Games</h2></div>
  {_card("archive", "Brightwater", "Skills Day Archive")}
  {_card("long-badge", "Brightwater Skills Day", "Practice")}
  {_card("other-badge", "Old Brightwater", "Skills Day")}
  {_card("seeded", "Brightwater", "Skills Day")}
</div>
<div class="row my-4">
  <div class="col-12 mx-0 px-0 mb-2"><h2>Live!</h2></div>
  {_card("seeded-again", "Brightwater", "Skills Day")}
</div>
</body></html>"""


@pytest.mark.media
def test_game_card_picks_the_seeded_card_and_its_button():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(PAGE)
            for name in SCENES:
                mod = scene(name)
                card = mod.game_card(page)
                assert card.count() == 1, name
                assert card.get_attribute("data-test-game") == "seeded", name
                page.evaluate("() => { window.opened = null }")
                mod.open_button(page).click()
                assert page.evaluate("() => window.opened") == "seeded", name
        finally:
            browser.close()
