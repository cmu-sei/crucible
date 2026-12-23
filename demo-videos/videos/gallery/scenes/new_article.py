"""gallery / new-article: the planner writes a new move-2 article on the Plant Reports card.

Creates data on camera, so setup() deletes the article left by an earlier take (through the
seed helper; the name is not in the seed) and opens the Articles panel filtered to move 2
off camera."""

from demo_videos import seeding

COLLECTION = "Brightwater Steel Works ransomware"
NAME = "Melt shop asks for paper run sheets"
SUMMARY = "Supervisors want printed schedules while the scheduling system is down."
BODY = "Printed run sheets needed for the next two heats."
SOURCE = "Melt shop supervisor"


def articles_panel(page):
    header = page.locator("mat-expansion-panel-header", has_text="Articles")
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    gallery = seeding.module("gallery")
    gallery.delete_article(seeding.app(vars["stack"], "gallery", log=lambda m: None), NAME)
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_role("cell", name=COLLECTION, exact=True).click()
    panel, header = articles_panel(page)
    header.click()
    panel.get_by_text("1 – 10 of 13").wait_for()
    panel.get_by_role("combobox").first.click()
    page.get_by_role("option", name="2", exact=True).click()
    panel.get_by_text("1 – 7 of 7").wait_for()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)  # let the page settle before the capture starts


def run(demo, vars):
    page = demo.page
    panel, _ = articles_panel(page)

    demo.beat("add")
    demo.click(panel.locator('button[data-wt-title="Add an Article"]'))
    dialog = page.get_by_role("dialog")
    demo.type(dialog.get_by_placeholder("Name (required)"), NAME)
    demo.type(dialog.get_by_placeholder("Summary (required)"), SUMMARY)

    demo.beat("body")
    demo.type(dialog.locator(".angular-editor-textarea"), BODY)
    card = dialog.get_by_role("combobox", name="Card")
    demo.click(card)
    # Pick the card by type-ahead: each card option has a hover tooltip with the card's id
    # (a GUID), which the pointer would set off on its way down the list.
    demo.wait(page.get_by_role("option", name="Plant Reports"))
    demo.key("p")
    demo.pause(0.5)  # mat-select applies type-ahead after a short debounce
    demo.key("Return")
    demo.wait(card.filter(has_text="Plant Reports"))
    source = dialog.get_by_placeholder("Source Name")
    # inside the dialog's scroller: scroll by distance (scroll(to=) stops at once, see collection.py)
    demo.scroll(dialog.get_by_text("Description (required)"), by=350)
    demo.type(source, SOURCE)

    demo.beat("schedule")
    # a plant report, like the seeded ones (the default source type is Intel)
    demo.click(dialog.get_by_role("combobox", name="Source Type"))
    demo.click(page.get_by_role("option", name="Reporting", exact=True))
    move = dialog.get_by_placeholder("Move")
    demo.type(move, "2", clear=True)
    demo.click(dialog.get_by_role("button", name="Save"), submits=True)

    demo.beat("result")
    if not demo.dry_run:
        demo.wait(panel.get_by_text(NAME))
        with demo.keep():
            demo.hover(panel.get_by_text(NAME), dwell_s=0.6)
            # then off the title, onto the row's edit button (the next step would be its teams)
            demo.hover(panel.locator(f'button[data-wt-title="Edit {NAME}"]'), dwell_s=1.2)
    else:
        demo.pause(1.0)
