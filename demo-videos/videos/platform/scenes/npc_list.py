"""platform / ghosts-npcs: the NPC list with the ten seeded Brightwater personas, then Priya
Raman's profile on its Home tab (the GHOSTS video's npcs.py, whose setup() and helpers this
script loads from that file; REUSES puts it in this video's content hash).

That scene's `list` beat hovers three names (about 3 s), which left this video's 11 s of
narration on a frozen still (QA V6): here the pointer walks more of the list before it opens
Priya's profile. The `profile` beat is that scene's; the later tabs aren't opened."""

import importlib.util
from pathlib import Path

REUSES = ["ghosts/scenes/npcs.py", "ghosts/scenes/_common.py"]

_spec = importlib.util.spec_from_file_location(
    "ghosts_npcs", Path(__file__).resolve().parents[2] / "ghosts" / "scenes" / "npcs.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, ui, NPC = _src.setup, _src.ui, _src.NPC


def run(demo, vars):
    page = demo.page

    demo.beat("list")
    for name in ("Dana Kowalczyk", "Tom Yablonski", "Keisha Moore", "Greg Halloran", "Walt Zelinski",
                 "Marcy Delvecchio"):
        demo.hover(page.get_by_role("link", name=name, exact=True), dwell_s=1.0)
    demo.hover(page.get_by_role("link", name=NPC, exact=True), dwell_s=1.2)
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
