"""platform / blueprint-injects: the planner on the MSEL's Scenario Events tab, with the ten
injects grouped by move. The hovers follow the narration: the inject names (the MSEL), one
inject's time, sender and teams, then the three move headers.

The Blueprint video's injects.py opens its `list` beat with about 3 s of hovers, which left
this video's longer narration on a frozen still (QA V6). This script keeps that scene's setup
and locator helpers, loaded from that file (REUSES puts it in this video's content hash), and
changes nothing on screen: setup() re-runs the Blueprint seed and opens the tab off camera."""

import importlib.util
from pathlib import Path

REUSES = ["blueprint/scenes/injects.py"]

_spec = importlib.util.spec_from_file_location(
    "blueprint_injects", Path(__file__).resolve().parents[2] / "blueprint" / "scenes" / "injects.py")
_inj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_inj)
nav, row, setup = _inj.nav, _inj.row, _inj.setup

FIRST = "Invoice email with an odd attachment"


def run(demo, vars):
    page = demo.page
    first = row(page, FIRST)

    demo.beat("list")
    demo.hover(nav(page, "Scenario Events"), dwell_s=1.2)
    # the MSEL: the injects, by name
    demo.hover(page.get_by_role("columnheader").filter(has_text="Name"), dwell_s=0.8)
    for name in (FIRST, "Suspicious sign-in from OFF-WS-12", "HMI screens going dark on the hot strip mill",
                 "Line down at Brightwater Steel Works, crews sent home"):
        demo.hover(page.get_by_text(name, exact=True), dwell_s=0.6)
    # one inject: its time, its sender and the team it reaches
    demo.hover(first.get_by_text("+ 00:35:00"), dwell_s=0.9)
    demo.hover(first.get_by_text("BSW-HQ", exact=True), dwell_s=0.9)
    demo.hover(first.get_by_text("SOC", exact=True), dwell_s=0.9)
    # every inject belongs to a move
    for header in ("Start Move 1 — Detection", "Start Move 2 — Containment", "Start Move 3 — Recovery"):
        demo.hover(page.get_by_text(header, exact=True), dwell_s=0.9)
    with demo.keep():
        demo.pause(0.8)
