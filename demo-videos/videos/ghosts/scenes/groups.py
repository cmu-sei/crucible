"""ghosts / groups: the Machine Groups page with the three seeded groups; the Engineers
group's machines are shown in its "Manage Machines" dialog, which is cancelled.

Read-only (Cancel, never Save), so setup() only waits for the list."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)


GROUPS = ("Mill office staff", "Engineers", "Control room operators")


def setup(demo, vars):
    page = demo.page
    demo.wait(ui.row(page, "Control room operators"), timeout_s=30)
    ui.settle(page)


def run(demo, vars):
    page = demo.page

    demo.beat("groups")
    for name in GROUPS:
        demo.hover(page.get_by_role("cell", name=name, exact=True), dwell_s=0.7)
    # each group's machine count (the footage would otherwise run out before the narration)
    demo.hover(page.get_by_role("columnheader", name="Machines", exact=True), dwell_s=0.8)
    demo.hover(ui.row(page, "Mill office staff").get_by_role("cell", name="4", exact=True), dwell_s=0.7)
    demo.hover(ui.row(page, "Control room operators").get_by_role("cell", name="3", exact=True), dwell_s=0.7)
    demo.hover(ui.row(page, "Engineers").get_by_role("cell", name="3", exact=True), dwell_s=0.8)

    demo.beat("members")
    demo.click(ui.row(page, "Engineers").get_by_role("button", name="Group actions"))
    demo.click(ui.menu_item(page, "Manage Machines"))
    dlg = ui.dialog(page)
    with demo.hidden():  # the dialog loads every machine
        demo.wait(dlg.get_by_text("ENG-WS-06", exact=True))
    for host in ("ENG-WS-03", "ENG-WS-04", "ENG-WS-06"):
        demo.hover(dlg.get_by_role("option", name=host), dwell_s=0.6)
    demo.hover(dlg.get_by_text("3 selected", exact=True), dwell_s=0.8)
    demo.click(dlg.get_by_role("button", name="Cancel", exact=True))
    demo.wait(lambda: dlg.count() == 0)
