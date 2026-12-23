"""platform / cite-compare: soc-1 goes back to move 1 on the scoresheet and shows the Team (40),
Group Avg (32) and Official (48) views (the CITE video's compare.py, whose setup() and
helpers this script loads from that file; REUSES puts it in this video's content hash).

The one change is the end of the `back` beat: its pointer stays longer on move 1's score
and answer count, where the first draft render held a frozen still for 3.3 s (QA V6).
Everything else is that scene's run()."""

import importlib.util
from pathlib import Path

REUSES = ["cite/scenes/compare.py"]

_spec = importlib.util.spec_from_file_location(
    "cite_compare", Path(__file__).resolve().parents[2] / "cite" / "scenes" / "compare.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, chip = _src.setup, _src.chip


def run(demo, vars):
    page = demo.page
    card = page.locator("mat-card.situation-card")

    demo.beat("move2")
    demo.hover(page.get_by_text("Move 2 of 2", exact=False), dwell_s=0.5)
    demo.hover(card.get_by_text("Containment", exact=True), dwell_s=0.5)
    demo.hover(card.get_by_text("reached the OT network", exact=False), dwell_s=0.8)
    demo.hover(page.get_by_text("Previous Moves", exact=True), dwell_s=0.4)
    demo.hover(card.get_by_text("Containment", exact=True), dwell_s=0.4)

    demo.beat("back")
    demo.click(page.locator('button[data-wt-title="Scoresheet"]'))
    demo.wait(page.get_by_text("Functional impact", exact=True))
    # the move toolbar re-renders once the scoresheet has loaded: let it settle before the click
    # and Previous Move stays disabled (pointer-events: none, so a click lands on the toolbar
    # behind it) until CITE has loaded the earlier move: on a busy renderer that took over 3 s
    prev = page.locator('button[data-wt-title="Previous Move"]')

    def previous_move_enabled():
        return prev.count() == 1 and prev.is_enabled()

    with demo.hidden():
        page.wait_for_load_state("networkidle")
        demo.wait(previous_move_enabled, timeout_s=30)
    demo.hover(page.get_by_text("Move 2 of 2", exact=False), dwell_s=0.4)
    demo.click(prev)
    demo.wait(page.get_by_text("Answered 4 of 4", exact=True))
    demo.hover(page.locator(".score-value").first, dwell_s=1.2)
    demo.hover(page.get_by_text("Answered 4 of 4", exact=True), dwell_s=1.0)
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)

    demo.beat("group")
    demo.click(page.get_by_role("button", name="Group Avg"))
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)
    demo.hover(chip(page, "Team"), dwell_s=0.6)

    demo.beat("official")
    demo.click(page.get_by_role("button", name="Official"))
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)
    demo.hover(page.locator(".option-row", has_text="A plant system is degraded"), dwell_s=0.6)

    demo.beat("gap")
    with demo.keep():
        demo.hover(chip(page, "Team"), dwell_s=0.6)
        demo.hover(chip(page, "Group Avg"), dwell_s=0.6)
        demo.hover(chip(page, "Official"), dwell_s=0.8)
        demo.hover(page.locator("h2.level-name", has_text="Level 1 - Medium"), dwell_s=1.0)
        demo.hover(chip(page, "Official"), dwell_s=0.5)
        demo.hover(chip(page, "Team"), dwell_s=0.5)
        # park beside the summary, off the chips the viewer is reading
        demo.hover(page.get_by_text("30-54.99", exact=True), dwell_s=0.6)
