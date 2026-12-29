"""topomojo / workspace: the planner reads the workspace's settings (its description; the
audience and run time are a reviewer cut), then its Templates tab, and opens the HMI template's edit form down to its
network, where the scene ends.

Reads only, but other scenes and takes change what it shows: setup() puts the workspace back
as seeded (templates, document, challenge, collaborators), ends every gamespace of the
workspace (a running one adds a banner to the Templates tab), closes the side panel and
dismisses the janitor notice (it would close by itself mid-beat)."""

from demo_videos import seeding

WS = "1a4a0021b0d952aab768961457b0c925"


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
    dismiss_notice(page)
    page.wait_for_timeout(1000)


def dismiss_notice(page):
    """The janitor notice (on Settings, and again on Templates) closes by itself mid-beat."""
    close = page.locator("alert button.close, alert button[aria-label='Close']")
    for i in range(close.count()):
        if close.nth(i).is_visible():
            close.nth(i).click()


def setup(demo, vars):
    topomojo = seeding.module("topomojo")
    s = seeding.app(vars["stack"], "topomojo", log=lambda m: None)
    topomojo.end_gamespaces(s)
    topomojo.workspace(s)
    prepare(demo, "settings")


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    demo.hover(page.get_by_role("heading", name="Brightwater HMI forensics"), dwell_s=0.6)
    demo.hover(page.locator("textarea").first, dwell_s=1.0)
    demo.hover(field(page, "Authorship"), dwell_s=1.2)
    demo.hover(page.get_by_role("link", name="Settings", exact=True), dwell_s=1.0)

    demo.beat("templates")
    demo.click(page.get_by_role("link", name="Templates", exact=True))
    rows = page.locator("app-template-editor")
    with demo.hidden():
        demo.wait(rows.filter(has_text="hsm-hmi-02"))
        dismiss_notice(page)
    demo.hover(page.get_by_role("link", name="Templates", exact=True), dwell_s=1.2)
    for name in ("hsm-hmi-02", "eng-ws-03"):
        demo.hover(rows.filter(has_text=name).locator("label"), dwell_s=1.9)
    # the analyst row is the last one named: a short hover on its name, then rest on its
    # edit button, so the beat's end isn't a 3+ s still frame (render 7d4cf383 froze 3.8 s)
    analyst = rows.filter(has_text="analyst")
    demo.hover(analyst.locator("label"), dwell_s=1.0)
    demo.hover(analyst.locator("button[aria-label='toggle edit']"), dwell_s=1.4)

    demo.beat("linked")
    for parent in ("hmi-station", "eng-workstation", "analyst-kit"):
        demo.hover(rows.locator("small", has_text=parent), dwell_s=1.6)

    demo.beat("network")
    hmi = rows.filter(has_text="hsm-hmi-02")
    demo.click(hmi.locator("button[aria-label='toggle edit']"))
    networks = page.get_by_text("Networks", exact=True)
    demo.wait(networks)
    demo.hover(field(page, "Description"), dwell_s=1.0)
    demo.scroll(to=page.get_by_text("VMs on the same named network can communicate", exact=False))
    with demo.keep():
        demo.hover(field(page, "Networks"), dwell_s=1.8)
