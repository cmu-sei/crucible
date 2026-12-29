"""gallery / teams: the planner expands the exhibit, opens Article Teams, looks up the HMI
report and shows that only OT receives it.

Read-only, but it shows the exhibit's move: setup() puts it back at move 1, inject 1 (an
earlier take of a later scene may have left it at move 2), then picks the collection off
camera, so the exhibit list is on screen at the start."""

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from demo_videos import seeding

EXHIBIT = "Brightwater Ransomware Exercise"
HMI = "Operator report: HMI screens going dark on the hot strip mill"


def setup(demo, vars):
    seeding.module("gallery").set_move(seeding.app(vars["stack"], "gallery", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_role("combobox").first.click()
    page.get_by_role("option", name="Brightwater Steel Works ransomware").click()
    demo.wait(page.get_by_role("cell", name=EXHIBIT))
    # The admin pages keep loading for a moment; a busy CPU when the capture starts makes
    # ffmpeg duplicate a frame, which fails the capture check.
    demo.page.wait_for_load_state("networkidle")
    demo.page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("exhibit")
    demo.click(page.get_by_role("cell", name=EXHIBIT))
    demo.wait(page.locator("mat-expansion-panel-header", has_text="Article Teams"))
    row = page.get_by_role("row").filter(has_text=EXHIBIT).first
    demo.hover(row.get_by_role("cell").nth(-2), dwell_s=0.6)  # the Move column
    demo.hover(row.get_by_role("cell").nth(-1), dwell_s=0.4)  # Inject
    # the narration names the three teams: show them, then fold the panel again
    et_header = page.locator("mat-expansion-panel-header", has_text="Exhibit Teams")
    demo.click(et_header)
    et = page.locator("mat-expansion-panel", has=et_header)
    demo.wait(et.get_by_text("Incident Command"))
    demo.hover(et.get_by_text("SOC", exact=True).first, dwell_s=0.4)
    demo.hover(et.get_by_text("Incident Command").first, dwell_s=0.4)
    demo.click(et_header)

    demo.beat("card-teams")
    ct_header = page.locator("mat-expansion-panel-header", has_text="Card Teams")
    demo.click(ct_header)
    ct = page.locator("mat-expansion-panel", has=ct_header)
    card = ct.get_by_role("combobox").nth(1)
    demo.click(card)
    # type-ahead, not the pointer: card options have hover tooltips with the card's id
    demo.wait(page.get_by_role("option", name="Plant Reports"))
    demo.key("p")
    demo.pause(0.5)  # mat-select applies type-ahead after a short debounce
    demo.key("Return")
    demo.wait(card.filter(has_text="Plant Reports"))
    demo.wait(ct.get_by_text("Incident Command"))
    demo.hover(ct.get_by_text("Plant OT"), dwell_s=0.6)
    demo.hover(ct.get_by_text("Incident Command"), dwell_s=0.6)
    demo.click(ct_header)  # fold it again

    demo.beat("article-teams")
    header = page.locator("mat-expansion-panel-header", has_text="Article Teams")
    demo.click(header)
    panel = page.locator("mat-expansion-panel", has=header)
    search = panel.get_by_role("textbox").filter(visible=True).first
    demo.type(search, "HMI")
    row = panel.locator("mat-expansion-panel-header", has_text=HMI)
    demo.wait(row)
    demo.click(row)
    teams = page.locator("app-admin-exhibit-article-teams").filter(visible=True).first
    # the right-hand list (the article's teams); the left one lists every exhibit team
    chosen = teams.locator("div[class*='list-container']").filter(has_text="Article Teams")
    with demo.hidden():  # the lists load after the row opens
        # Gallery's UI sometimes builds the article's team list before its data has arrived,
        # then shows "No results found" for that page load (the API has the team; folding the
        # row doesn't help). Load the page again and return to the same view; this is all
        # cut from the video.
        for _ in range(3):
            try:
                chosen.get_by_text("OT", exact=True).wait_for(state="visible", timeout=8000)
                break
            except PlaywrightTimeout:
                _reopen_article(page)
                demo.hover(row, dwell_s=0.3)  # the pointer back where the scroll below starts
        demo.wait(chosen.get_by_text("OT", exact=True))
    demo.scroll(to=teams)
    with demo.keep():
        demo.hover(chosen.get_by_text("OT", exact=True), dwell_s=0.6)
        demo.hover(chosen.get_by_text("Article Teams", exact=True).first, dwell_s=1.0)  # off the name


def _reopen_article(page):
    """Off camera: reload the exhibits page and open the HMI report's Article Teams row again."""
    page.reload(wait_until="load")
    page.get_by_role("combobox").first.click()
    page.get_by_role("option", name="Brightwater Steel Works ransomware").click()
    page.get_by_role("cell", name=EXHIBIT).click()
    header = page.locator("mat-expansion-panel-header", has_text="Article Teams")
    header.wait_for(state="visible")
    header.click()
    panel = page.locator("mat-expansion-panel", has=header)
    panel.get_by_role("textbox").filter(visible=True).first.fill("HMI")
    row = panel.locator("mat-expansion-panel-header", has_text=HMI)
    row.wait_for(state="visible")
    row.click()
    page.wait_for_timeout(1000)
