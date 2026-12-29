"""grayspace / map: the running deployment net1 on the map. The ISP filter narrows it to Comcast
and back; the router search opens com-ash (Comcast, Ashburn): its panel's Info (ASN, location,
BGP and OSPF neighbors, live) and Interfaces; then the Brightwater site's diamond next to it.

Reads only (the filter is the page's own view state). setup() discards any core change an
earlier take of the failure scene left (reset_core), so every link and session is up."""

import re

from demo_videos import seeding

ROUTER = "com-ash"
ISP = "Comcast"


def in_view(page, selector):
    """The one copy of a map marker that is inside the viewport (Leaflet draws three world copies)."""
    loc = page.locator(selector)
    w, h = page.evaluate("[window.innerWidth, window.innerHeight]")
    for i in range(loc.count()):
        b = loc.nth(i).bounding_box()
        if b and 0 <= b["x"] <= w - 380 and 60 <= b["y"] <= h - 20:
            return loc.nth(i)
    return loc.first


def setup(demo, vars):
    gs = seeding.module("grayspace")
    stack = vars["stack"]
    gs.reset_core(seeding.app(stack, "grayspace", log=lambda m: None))
    page = demo.page
    gs.sign_in(page, stack, "builder", path="/d/net1/map")
    page.get_by_role("button", name=re.compile(r"^15 ISPs")).wait_for(timeout=60_000)
    page.locator(".leaflet-interactive").first.wait_for(timeout=60_000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2500)


def run(demo, vars):
    page = demo.page
    isps = page.get_by_role("button", name=re.compile(r"ISPs"))

    demo.beat("map")
    for xy in ((330, 300), (470, 420), (720, 300), (820, 520), (1000, 330), (1150, 480), (760, 640)):
        demo.move(xy)
        demo.pause(0.6)

    demo.beat("filter")
    demo.click(isps)
    menu = page.locator(".dropdown-menu")
    demo.click(menu.get_by_role("button", name="Hide All", exact=True))
    demo.click(menu.locator("label.dropdown-item", has_text=ISP))
    with demo.keep():
        demo.pause(1.2)
    demo.click(menu.get_by_role("button", name="Show All", exact=True))
    demo.click(isps)

    demo.beat("router")
    demo.click(page.get_by_role("button", name=re.compile(r"Routers")))
    demo.type(page.get_by_placeholder("Search routers..."), ROUTER)
    demo.click(page.locator(".router-item", has_text=ROUTER).first)
    with demo.hidden():
        demo.wait(page.get_by_text("Basic Information", exact=True), timeout_s=20)
        page.wait_for_timeout(1500)  # the map's fly-to
    demo.hover(page.get_by_text("Comcast", exact=True).last, dwell_s=0.4)
    demo.hover(page.get_by_text("7922", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("Ashburn", exact=True).last, dwell_s=0.4)

    demo.beat("neighbors")
    demo.click(page.get_by_text(re.compile(r"BGP Neighbors \(")))
    demo.hover(page.get_by_text("ntt-ash", exact=True).first, dwell_s=0.5)
    demo.click(page.get_by_text(re.compile(r"OSPF Neighbors \(")))
    demo.hover(page.get_by_text("FULL", exact=True).first, dwell_s=0.6)

    demo.beat("interfaces")
    demo.click(page.locator(".tab-button", has_text="Interfaces"))
    with demo.hidden():
        demo.wait(page.get_by_text("eth0", exact=True), timeout_s=20)
    demo.hover(page.get_by_text("26.0.0.14", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Transit", exact=True).first, dwell_s=0.5)
    demo.hover(page.get_by_text("com-nyc", exact=True).first, dwell_s=0.4)

    demo.beat("site")
    site = in_view(page, ".enclave-site")
    demo.hover(site, dwell_s=0.6)
    demo.hover(in_view(page, ".enclave-internet-host"), dwell_s=0.8)
    demo.click(site)
    with demo.hidden():
        demo.wait(page.locator(".leaflet-popup"), timeout_s=5)
    with demo.keep():
        demo.pause(1.2)
