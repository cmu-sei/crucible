"""player / participant: soc-1 in the SOC's view: the tabs Gallery and CITE, the shift brief
the admin uploaded in the `files` scene (a PDF tab), and SOC Runbook (an outside link:
pointed at, not opened), then back to Gallery. The Virtual Machines tab
isn't opened (Revision 3: no empty VM list on screen).

Reads only. The Gallery and CITE tabs show those apps' seeded data as it is (the Player
video doesn't seed or reset them), so the narration names no move or score."""

REUSES = ["player/scenes/vms.py"]  # ensure_brief() is loaded from it: in the footage fingerprint


#: The stack config (vars["stack"]), set by setup() and run(): frame_sel() finds apps by their URLs.
_stack = None


def frame_sel(app):
    """The selector of the iframe that shows `app` (its base_url in the stack config)."""
    return _stack.frame_selector(app)


def tab(page, name):
    return page.locator("mat-sidenav, .mat-drawer").first.get_by_text(name, exact=True)


def frame(page, host):
    """The iframe of one tab (Player keeps one iframe per opened tab)."""
    return page.locator(frame_sel(host))


def point_at(demo, loc, dwell_s=0.8):
    """Rest the pointer on an element inside a tab's iframe. The recorder's hit test runs in
    the top page, so iframe content is reached by coordinates (move, not hover)."""
    box = loc.bounding_box()
    demo.move((box["x"] + box["width"] / 2, box["y"] + min(box["height"] / 2, 40)))
    with demo.keep():
        demo.pause(dwell_s)


def _ensure_brief(stack):
    """The shift brief's tab, as the files scene leaves it (vms.py ensure_brief), so this scene
    can be recorded on its own."""
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("player_vms_scene", Path(__file__).with_name("vms.py"))
    vms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vms)
    vms.ensure_brief(stack)


def setup(demo, vars):
    global _stack
    _stack = vars["stack"]
    _ensure_brief(vars["stack"])
    page = demo.page
    page.reload(wait_until="load")  # the tab list as it is now
    demo.wait(frame(page, "gallery"), timeout_s=30)
    page.frame_locator(frame_sel("gallery")).get_by_text("View", exact=True).first.wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    global _stack
    _stack = vars["stack"]
    page = demo.page

    demo.beat("open")
    demo.hover(page.locator("mat-toolbar .team-name"), dwell_s=0.6)
    demo.hover(tab(page, "Gallery"), dwell_s=0.6)
    gallery = page.frame_locator(frame_sel("gallery"))
    point_at(demo, gallery.locator("mat-card").first, 0.8)
    point_at(demo, gallery.locator("mat-card").nth(1), 0.8)

    demo.beat("team")
    demo.click(page.locator('mat-toolbar button[aria-label="Users"]').first)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Count: 3"))
    demo.click(dialog.get_by_text("SOC", exact=True))
    demo.wait(dialog.get_by_text("SOC Analyst 2", exact=False))
    demo.hover(dialog.get_by_text("SOC Analyst 2", exact=False), dwell_s=0.6)
    with demo.keep():
        demo.hover(dialog.get_by_text("Count: 3"), dwell_s=1.0)
    demo.click(dialog.get_by_role("button", name="Close"))

    demo.beat("cite")
    demo.click(tab(page, "CITE"))
    with demo.hidden():
        demo.wait(frame(page, "cite"))
        page.frame_locator(frame_sel("cite")).get_by_text("Score Summary").wait_for(timeout=30000)
    cite = page.frame_locator(frame_sel("cite"))
    point_at(demo, cite.get_by_text("Score Summary"), 0.8)
    point_at(demo, cite.get_by_text("Actions", exact=False).first, 0.8)

    demo.beat("brief")
    # The file's application, made by "Add as App" in the files scene: Player opens the PDF
    # inside the tab (Chromium's viewer, titled from the PDF's own title).
    brief = tab(page, "SOC Shift Brief.pdf")
    demo.hover(brief, dwell_s=0.5)
    demo.click(brief)
    with demo.hidden():
        demo.wait(page.locator('iframe[src*="file?id="]'), timeout_s=30)
        # No networkidle here: the PDF viewer keeps a request open. Its first paint takes
        # about a second; 2.5 s leaves margin.
        page.wait_for_timeout(2500)
    pdf = page.locator('iframe[src*="file?id="]')
    box = pdf.bounding_box()
    with demo.keep():
        demo.move((int(box["x"] + box["width"] * 0.55), int(box["y"] + box["height"] * 0.35)))
        demo.pause(1.0)
        demo.move((int(box["x"] + box["width"] * 0.5), int(box["y"] + box["height"] * 0.6)))
        demo.pause(1.0)

    demo.beat("runbook")
    # Pointed at, not opened (an outside page opens in a new browser tab). Two rests, on the
    # tab and then just past it, so the picture doesn't hold still for over 3 s (qa.md, V6).
    runbook = tab(page, "SOC Runbook")
    with demo.keep():
        demo.hover(runbook, dwell_s=1.2)
        box = runbook.bounding_box()
        demo.move((int(box["x"] + box["width"] + 40), int(box["y"] + box["height"] / 2)))
        demo.pause(0.7)
        demo.hover(runbook, dwell_s=0.7)

    demo.beat("back")
    demo.click(tab(page, "Gallery"))
    with demo.hidden():
        page.frame_locator(frame_sel("gallery")).get_by_text("View", exact=True).first.wait_for(timeout=30000)
    # Rest on the reports again, then on the tab list (a 3.7 s still before; qa.md, v2
    # finish, V6).
    gallery = page.frame_locator(frame_sel("gallery"))
    point_at(demo, gallery.locator("mat-card").first, 0.8)
    point_at(demo, gallery.locator("mat-card").nth(2), 0.8)
    with demo.keep():
        demo.hover(tab(page, "Gallery"), dwell_s=0.6)
        demo.move((900, 450))
        demo.pause(0.8)
