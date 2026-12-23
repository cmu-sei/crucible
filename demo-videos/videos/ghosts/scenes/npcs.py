"""ghosts / npcs: the NPCs list with the ten seeded Brightwater personas, then Priya Raman's
profile: Home (workstation ENG-WS-03), Education & Career, Attributes & Psychology,
Relationships.

Read-only, so setup() only waits for the list. The list's chat buttons (an AI feature,
not deployed) are never touched."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)


NPC = "Priya Raman"


def setup(demo, vars):
    page = demo.page
    demo.wait(page.get_by_role("link", name="Frank Novak", exact=True), timeout_s=30)
    ui.settle(page, 2000)  # the avatars load one by one


def run(demo, vars):
    page = demo.page

    demo.beat("list")
    for name in ("Walt Zelinski", "Marcy Delvecchio", NPC):
        demo.hover(page.get_by_role("link", name=name, exact=True), dwell_s=0.7)
    demo.click(page.get_by_role("link", name=NPC, exact=True))
    with demo.hidden():  # the profile and its photo load
        demo.wait(page.get_by_text("Default Workstation", exact=True))
        ui.settle(page, 800)

    demo.beat("profile")
    demo.hover(page.get_by_role("heading", name=NPC, exact=True), dwell_s=0.6)
    demo.scroll(to=page.get_by_text("ENG-WS-03", exact=True))
    demo.hover(page.get_by_text("ENG-WS-03", exact=True), dwell_s=1.0)
    demo.hover(page.get_by_text("praman", exact=True).first, dwell_s=0.6)
    demo.hover(page.get_by_text("praman@brightwater-steel.example", exact=True), dwell_s=0.8)

    demo.beat("career")
    tab = page.get_by_text("Education & Career", exact=True)
    demo.scroll(to=tab)
    demo.click(tab)
    job = page.get_by_text("Brightwater Steel Works - Engineering", exact=True)
    demo.wait(job)
    demo.hover(page.get_by_text("Process control engineer", exact=False), dwell_s=0.8)
    demo.hover(job, dwell_s=1.0)

    demo.beat("attributes")
    demo.click(page.get_by_text("Attributes & Psychology", exact=True))
    demo.wait(page.get_by_text("Rock climbing (77)", exact=True))
    # the Interests heading beside the chips: a chip shows a "Score" tooltip on hover
    demo.hover(page.get_by_text("Interests", exact=True), dwell_s=1.3)
    weak = page.get_by_text("Takes on too much", exact=True)
    demo.scroll(to=weak)
    demo.hover(weak, dwell_s=0.8)
    tab = page.get_by_text("Relationships", exact=True)
    demo.scroll(to=tab)

    demo.beat("relationships")
    demo.click(page.get_by_text("Relationships", exact=True))
    rel = page.get_by_text("Extended Relationships", exact=True)
    demo.wait(rel)
    for name in ("Greg Halloran", "Lena Brandt", "Keisha Moore"):
        demo.hover(page.get_by_text(name, exact=True).first, dwell_s=0.6)
    demo.scroll(to=page.get_by_text("Social Graph & Connections", exact=True))
    with demo.keep():
        demo.hover(page.get_by_text("Social Graph & Connections", exact=True), dwell_s=1.2)
