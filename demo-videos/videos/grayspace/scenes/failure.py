"""grayspace / failure: on camera, the builder shuts down lum-ash's eth2 (the peering link to
ntt-ash) from the router panel on the map. The BGP session to ntt-ash shows DOWN, and with the
map filtered to Lumen and NTT the link shows red. Then eth2 comes back up: the session is UP,
and with every ISP shown again the link is green.

The filter is part of the story: the map redraws a link's color when the link is drawn again,
which the filter does (GraySpace 1.1.1, MapView passes `color` to react-leaflet's Polyline,
which applies it only when the line is created).

Changes the core (interface.down/up, a tracked change). The take brings the interface back up
itself; setup() also discards the core's tracked changes first (reset_core), and `after:`
does it again, so a failed take leaves nothing down. The shutdown asks for confirmation in a
browser dialog, which setup() accepts (Playwright handles it; nothing shows on camera)."""

import re

from demo_videos import seeding

ROUTER = "lum-ash"
IFACE = "eth2"
PEER = "ntt-ash"


def setup(demo, vars):
    gs = seeding.module("grayspace")
    stack = vars["stack"]
    gs.reset_core(seeding.app(stack, "grayspace", log=lambda m: None))
    page = demo.page
    page.on("dialog", lambda d: d.accept())
    gs.sign_in(page, stack, "builder", path="/d/net1/map")
    page.get_by_role("button", name=re.compile(r"^15 ISPs")).wait_for(timeout=60_000)
    page.locator(".leaflet-interactive").first.wait_for(timeout=60_000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2500)


def _bgp(page, state):
    """The state badge of PEER's BGP session, if it shows `state` (UP or DOWN)."""
    return page.locator("ul.neighbors-list li.neighbor-item").filter(
        has=page.locator("strong", has_text=re.compile(f"^{PEER}$"))).locator("span.state-badge", has_text=re.compile(f"^{state}$"))


def _until(demo, cond, tries=12):
    """Wait for a live state change (Prometheus scrapes every 5 s), a few seconds at a time."""
    with demo.hidden():
        demo.wait(cond, timeout_s=3 * tries)


def run(demo, vars):
    page = demo.page
    tab = lambda name: page.locator(".tab-button", has_text=name)
    isps = page.get_by_role("button", name=re.compile(r"ISPs"))
    menu = page.locator(".dropdown-menu")

    demo.beat("open")
    demo.click(page.get_by_role("button", name=re.compile(r"Routers")))
    demo.type(page.get_by_placeholder("Search routers..."), ROUTER)
    demo.click(page.locator(".router-item", has_text=ROUTER).first)
    with demo.hidden():
        demo.wait(page.get_by_text("Basic Information", exact=True), timeout_s=20)
        page.wait_for_timeout(1500)
    demo.hover(page.get_by_text("Lumen", exact=True).last, dwell_s=0.5)

    demo.beat("shutdown")
    demo.click(tab("Interfaces"))
    down = page.get_by_role("button", name=f"Shut down {IFACE}", exact=True)
    with demo.hidden():
        demo.wait(down, timeout_s=20)
    peer = page.get_by_text(PEER, exact=True).first
    demo.scroll(page.get_by_text("Backbone Interfaces", exact=False), by=360)
    demo.hover(peer, dwell_s=0.5)
    demo.click(down, submits=True)
    if not demo.dry_run:
        demo.wait(page.get_by_text("ADMIN DOWN", exact=False), timeout_s=3)

    demo.beat("session")
    demo.scroll(page.get_by_text(PEER, exact=True).first, by=-400)
    demo.click(tab("Info"))
    demo.click(page.get_by_text(re.compile(r"BGP Neighbors \(")))
    if not demo.dry_run:
        _until(demo, lambda: _bgp(page, "DOWN").count() > 0)
        demo.hover(_bgp(page, "DOWN"), dwell_s=0.8)

    demo.beat("red")
    demo.click(isps)
    demo.click(menu.get_by_role("button", name="Hide All", exact=True))
    demo.click(menu.locator("label.dropdown-item", has_text="Lumen"))
    demo.click(menu.locator("label.dropdown-item", has_text="NTT"))
    demo.click(isps)
    with demo.keep():
        demo.move((615, 525))
        demo.pause(1.5)

    demo.beat("restore")
    demo.click(tab("Interfaces"))
    up = page.get_by_role("button", name=f"Bring {IFACE} up", exact=True)
    with demo.hidden():
        demo.wait(page.get_by_text("Backbone Interfaces", exact=False), timeout_s=10)
    demo.scroll(page.get_by_text("Backbone Interfaces", exact=False), by=360)
    if not demo.dry_run:
        demo.wait(up, timeout_s=3)
        demo.click(up, submits=True)
    demo.scroll(page.get_by_text(PEER, exact=True).first, by=-400)
    demo.click(tab("Info"))
    if not demo.dry_run:
        _until(demo, lambda: _bgp(page, "UP").count() > 0)
        demo.hover(_bgp(page, "UP"), dwell_s=0.8)

    demo.beat("green")
    demo.click(isps)
    demo.click(menu.get_by_role("button", name="Show All", exact=True))
    demo.click(isps)
    with demo.keep():
        demo.move((615, 525))
        demo.pause(1.5)
