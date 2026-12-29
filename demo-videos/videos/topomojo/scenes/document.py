"""topomojo / document: the planner reads the markdown document, adds a line about the time
limit at the end and saves it, then opens the preview.

Saves the document, so setup() puts the seeded document back (and the rest of the
workspace), then waits until the editor unlocks (TopoMojo keeps it read-only for about
five seconds after loading)."""

from demo_videos import seeding

WS = "1a4a0021b0d952aab768961457b0c925"
LINE = "Work alone. You have one hour."


def field(page, label):
    """The input or textarea right after a form label."""
    return page.get_by_text(label, exact=True).locator("xpath=following::*[self::input or self::textarea][1]")


def prepare(demo, section):
    """Off camera: side panel closed (TopoMojo remembers it in localStorage), the page
    loaded, the janitor notice dismissed."""
    page = demo.page
    page.evaluate("localStorage.setItem('topomojo.sidebar.open', 'false')")
    page.goto(page.url.split("/topo/")[0] + f"/topo/{WS}/{section}", wait_until="load")
    demo.wait(page.get_by_role("heading", name="Brightwater HMI forensics"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    close = page.locator("alert button.close, alert button[aria-label='Close']")
    if close.count():
        close.first.click()
    page.wait_for_timeout(1000)


def setup(demo, vars):
    topomojo = seeding.module("topomojo")
    s = seeding.app(vars["stack"], "topomojo", log=lambda m: None)
    topomojo.workspace(s)
    prepare(demo, "document")
    demo.wait(demo.page.get_by_role("button", name="Save your document changes."), timeout_s=30)
    demo.page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    editor = page.locator(".monaco-editor .view-lines")

    demo.beat("markdown")
    demo.hover(editor.get_by_text("# Brightwater HMI forensics", exact=True), dwell_s=0.8)
    demo.hover(editor.locator(".view-line", has_text="What it is").first, dwell_s=0.8)
    demo.hover(editor.get_by_text("<!-- cut -->", exact=True), dwell_s=1.2)
    demo.hover(editor.get_by_text("## What to do", exact=True), dwell_s=0.8)

    demo.beat("edit")
    demo.click(editor.get_by_text("Answer the three questions", exact=False))
    demo.key("ctrl+End")
    demo.type(None, "\n\n" + LINE)
    demo.click(page.get_by_role("button", name="Save your document changes."), submits=True)
    demo.hover(editor.get_by_text(LINE, exact=True), dwell_s=0.6)

    demo.beat("preview")
    demo.click(page.get_by_role("button", name="Preview"))
    preview = page.locator("markdown").first
    demo.wait(preview.get_by_role("heading", name="Brightwater HMI forensics"))
    demo.hover(preview.get_by_role("heading", name="Brightwater HMI forensics"), dwell_s=0.6)
    with demo.keep():
        demo.hover(preview.locator("table"), dwell_s=1.2)
