"""ghosts / machines: the Machines page lists the ten seeded Brightwater machines; the
actions menu of ENG-WS-03 is opened and closed with Escape.

Read-only: nothing is saved. setup() reports a check-in for every machine (seed.ghosts.check_in),
so the list shows them Up, then waits for it."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)

from demo_videos import seeding  # noqa: E402


def setup(demo, vars):
    seeding.module("ghosts").check_in(seeding.app(vars["stack"], "ghosts", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(ui.row(page, "OFF-WS-07"), timeout_s=30)
    ui.settle(page)


def run(demo, vars):
    page = demo.page

    demo.beat("list")
    demo.hover(page.get_by_role("heading", name="Machines", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_role("cell", name="OFF-WS-12", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_role("cell", name="ENG-WS-03", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_role("cell", name="HSM-HMI-02", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_role("cell", name="CR-WS-02", exact=True), dwell_s=0.8)

    demo.beat("clients")
    demo.hover(ui.row(page, "ENG-WS-03").locator("mat-chip"), dwell_s=0.8)
    demo.hover(ui.row(page, "ENG-WS-03").get_by_role("cell").first, dwell_s=1.0)
    demo.hover(ui.row(page, "OFF-WS-07").get_by_role("cell", name="OFF-WS-07", exact=True), dwell_s=1.0)
    demo.hover(ui.row(page, "OFF-WS-21").get_by_role("cell", name="OFF-WS-21", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_role("columnheader", name="Status", exact=True), dwell_s=1.0)
    demo.hover(ui.row(page, "ENG-WS-03").get_by_role("button", name="Machine actions"), dwell_s=0.8)

    demo.beat("actions")
    demo.click(ui.row(page, "ENG-WS-03").get_by_role("button", name="Machine actions"))
    for item in ("Run Timeline", "Send Command", "View Activity"):
        demo.hover(ui.menu_item(page, item), dwell_s=0.8)
    demo.key("Escape")
    demo.wait(lambda: page.get_by_role("menu").count() == 0)
    with demo.keep():
        demo.hover(ui.row(page, "ENG-WS-03").get_by_role("cell", name="ENG-WS-03", exact=True), dwell_s=1.0)
