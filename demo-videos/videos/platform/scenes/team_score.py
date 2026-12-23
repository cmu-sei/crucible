"""platform / cite-scoring: soc-1 opens the scoresheet for move 1, picks one answer per
category (8 + 16 + 0 + 16 = 40; the last two in the `more` beat, which this video cuts) and
submits (the CITE video's scoring.py, whose setup() and helpers this script loads from that
file; REUSES puts it in this video's content hash).

The one change is the end of the `pick` beat: that scene's narration names each pick's
points, so its pointer goes back over them (about 3 s); this video's 4 s line doesn't, and
those hovers pushed the footage past the 2x cap. Everything else is that scene's run()."""

import importlib.util
from pathlib import Path

REUSES = ["cite/scenes/scoring.py"]

_spec = importlib.util.spec_from_file_location(
    "cite_scoring", Path(__file__).resolve().parents[2] / "cite" / "scenes" / "scoring.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, option, ANSWERS = _src.setup, _src.option, _src.ANSWERS


def run(demo, vars):
    page = demo.page

    demo.beat("sheet")
    demo.click(page.locator('button[data-wt-title="Scoresheet"]'))
    demo.wait(option(page, "No effect on operations"))
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("Answered 0 of 4", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("Information impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Answered 0 of 4", exact=True), dwell_s=0.4)

    demo.beat("pick")
    for text in ANSWERS["pick"]:
        demo.click(option(page, text).locator("input"), submits=True)
        if not demo.dry_run:
            demo.wait(lambda t=text: option(page, t).locator("input").is_checked())
        demo.hover(page.locator(".score-value").first, dwell_s=0.4)

    demo.beat("more")
    demo.scroll(page.get_by_text("Safety impact", exact=True), to=option(page, "Can't be restored from backups"))
    for text in ANSWERS["more"]:
        demo.click(option(page, text).locator("input"), submits=True)
        if not demo.dry_run:
            demo.wait(lambda t=text: option(page, t).locator("input").is_checked())
    demo.hover(page.get_by_text("Recoverability", exact=True), dwell_s=0.4)
    demo.hover(option(page, "No safety concern"), dwell_s=0.4)
    demo.hover(page.get_by_text("Safety impact", exact=True), dwell_s=0.4)
    demo.hover(option(page, "Restore time unknown"), dwell_s=0.4)
    demo.hover(page.get_by_text("Recoverability", exact=True), dwell_s=0.4)

    demo.beat("summary")
    demo.hover(page.locator(".score-value").first, dwell_s=0.8)
    if not demo.dry_run:
        demo.wait(page.locator("li.score-chip").filter(has_text="Team 40"))
    demo.hover(page.locator("h2.level-name", has_text="Level 1 - Medium"), dwell_s=0.6)
    demo.hover(page.locator("li.score-chip").filter(has_text="Group Avg"), dwell_s=0.6)
    # park beside the summary, off the chips the viewer is reading
    demo.hover(page.get_by_text("30-54.99", exact=True), dwell_s=0.6)

    demo.beat("submit")
    demo.click(page.get_by_role("button", name="Submit", exact=True), submits=True)
    if not demo.dry_run:
        demo.wait(page.get_by_role("button", name="Reopen", exact=True))
        with demo.keep():
            demo.hover(page.get_by_role("button", name="Reopen", exact=True), dwell_s=0.8)
            # end on the status, not on Reopen (its tooltip would stay up)
            demo.hover(page.get_by_text("Submitted", exact=True), dwell_s=0.8)
