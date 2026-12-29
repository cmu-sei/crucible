"""blueprint / gallery: the result of the push in Gallery. The planner opens Gallery's admin
page, where the pushed collection "Brightwater Ransomware" is listed, opens it and shows its
cards (the MSEL's Gallery Cards) and its articles (the MSEL's four Gallery injects).

setup() makes sure the MSEL is pushed (seed/blueprint.py push(): a no-op when the push scene
just ran, else a push off camera, about 10 s). Reads only. The next Blueprint scene's setup
removes the push again, so the pushed collection never outlives a take."""

from demo_videos import seeding

PUSHED = "Brightwater Ransomware"


def panel(page, title):
    """A mat-expansion-panel by its header text (inside the expanded collection)."""
    header = page.locator("mat-expansion-panel-header", has_text=title)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    bp = seeding.module("blueprint")
    bp.push(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.get_by_role("cell", name=PUSHED, exact=True), timeout_s=60)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page
    row = page.get_by_role("cell", name=PUSHED, exact=True)

    demo.beat("collection")
    demo.hover(page.get_by_text("Collections", exact=True).first, dwell_s=0.4)
    demo.hover(row, dwell_s=0.6)
    demo.click(row)
    cards, cards_header = panel(page, "Cards")
    demo.wait(cards_header)
    demo.click(cards_header)
    demo.wait(cards.get_by_text("Plant Reports", exact=True))
    for name in ("Intel", "News", "Plant Reports"):
        demo.hover(cards.get_by_text(name, exact=True).first, dwell_s=0.5)

    demo.beat("articles")
    demo.click(cards_header)  # fold the cards away again
    articles, articles_header = panel(page, "Articles")
    demo.click(articles_header)
    demo.wait(articles.get_by_text("HMI screens going dark on the hot strip mill", exact=False).first)
    demo.hover(articles.get_by_text("Invoice email with an odd attachment", exact=False).first, dwell_s=0.6)
    demo.hover(articles.get_by_text("HMI screens going dark on the hot strip mill", exact=False).first, dwell_s=0.6)
    with demo.keep():
        demo.hover(articles.get_by_text("Move", exact=True).last, dwell_s=1.2)
