"""gallery / collection: the planner opens the Brightwater collection, its cards and its
articles, filters on move 2 and opens the HMI report's edit dialog (then cancels).

Read-only: nothing is saved, so setup() needs no reset."""

import re

COLLECTION = "Brightwater Steel Works ransomware"
HMI = "Operator report: HMI screens going dark on the hot strip mill"


def panel(page, title):
    """A mat-expansion-panel by its header text."""
    header = page.locator("mat-expansion-panel-header", has_text=title)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    demo.wait(demo.page.get_by_role("cell", name=COLLECTION, exact=True))
    # The admin pages keep loading for a moment; a busy CPU when the capture starts makes
    # ffmpeg duplicate a frame, which fails the capture check.
    demo.page.wait_for_load_state("networkidle")
    demo.page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    demo.hover(page.get_by_text("Collections", exact=True).first, dwell_s=0.4)
    demo.hover(page.get_by_role("cell", name=COLLECTION, exact=True), dwell_s=0.4)
    demo.click(page.get_by_role("cell", name=COLLECTION, exact=True))
    # the narration introduces the example exercise while the description is on screen
    demo.hover(page.get_by_role("cell", name=re.compile("^Scenario information for the Brightwater")), dwell_s=0.8)
    demo.hover(panel(page, "Cards")[1], dwell_s=0.5)  # toward the next beat

    demo.beat("cards")
    cards, cards_header = panel(page, "Cards")
    demo.click(cards_header)
    demo.wait(cards.get_by_text("Plant Reports", exact=True))
    demo.hover(cards.get_by_text("Intel", exact=True), dwell_s=0.4)
    demo.hover(cards.get_by_text("Plant Reports", exact=True), dwell_s=0.6)

    demo.beat("articles")
    demo.click(cards_header)  # fold the cards away again
    articles, articles_header = panel(page, "Articles")
    demo.click(articles_header)
    demo.wait(articles.get_by_text("1 – 10 of 13"))
    # the narration defines moves and injects here: rest on each column a while
    demo.hover(articles.get_by_text("Title", exact=True).last, dwell_s=1.2)
    demo.hover(articles.get_by_text("Move", exact=True).last, dwell_s=1.6)
    demo.hover(articles.get_by_text("Inject", exact=True).last, dwell_s=1.4)

    demo.beat("filter")
    demo.click(articles.get_by_role("combobox").first)
    demo.click(page.get_by_role("option", name="2", exact=True))
    demo.wait(articles.get_by_text("1 – 7 of 7"))
    demo.hover(articles.get_by_text(HMI), dwell_s=0.5)

    demo.beat("hmi")
    demo.click(page.locator(f'button[data-wt-title="Edit {HMI}"]'))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Edit Article"))
    with demo.keep():
        demo.hover(dialog.get_by_placeholder("Name (required)"), dwell_s=0.5)
        demo.hover(dialog.get_by_text("HSM-HMI-02 went black", exact=False).first, dwell_s=0.7)
        # rest beside the report, not on the line being read
        demo.hover(dialog.get_by_role("combobox", name="Card"), dwell_s=0.8)

    demo.beat("schedule")
    move = dialog.get_by_placeholder("Move")
    # The fields sit inside the dialog's own scroller: scroll(to=) would stop at once, since
    # they are already inside the viewport (behind the dialog's edge), so scroll by distance.
    demo.scroll(dialog.get_by_text("Description (required)"), by=350)
    demo.hover(dialog.get_by_placeholder("Source Name"), dwell_s=0.5)
    demo.hover(move, dwell_s=0.8)
    demo.click(dialog.get_by_role("button", name="Cancel"))
