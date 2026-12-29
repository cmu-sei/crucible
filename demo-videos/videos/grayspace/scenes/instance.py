"""grayspace / instance: the Enclaves page of net1 with the seeded instance bw of enclave
brightwater: the site mill (its WAN address and segments), its host cards (address, segment,
image, roles), and the internet host bw-news.

Reads only: no host is stopped or started, and no Desktop or Console is opened."""

from demo_videos import seeding


def card(page, host):
    return page.locator("div").filter(has=page.get_by_text(host, exact=True)).filter(
        has=page.get_by_text("Image:", exact=False)).last


def setup(demo, vars):
    gs = seeding.module("grayspace")
    page = demo.page
    gs.sign_in(page, vars["stack"], "builder", path="/d/net1/enclaves")
    page.get_by_text("bw-office-04", exact=True).wait_for(timeout=60_000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("instance")
    demo.hover(page.get_by_role("cell", name="bw", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_role("cell", name="9", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("brightwater · grayspace/2026.11", exact=False), dwell_s=0.6)
    demo.hover(page.get_by_text("office-lan 192.168.0.0/24", exact=False).first, dwell_s=1.0)
    demo.hover(page.get_by_text("bw-mail", exact=True), dwell_s=0.6)

    demo.beat("hosts")
    demo.hover(page.get_by_text("bw-web", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("grayspace-ubuntu-lxc", exact=False).first, dwell_s=0.4)
    demo.hover(page.get_by_text("68.85.0.3 public", exact=False), dwell_s=0.6)
    demo.hover(page.get_by_text("file", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("ghosts-client", exact=True).first, dwell_s=0.6)

    demo.beat("internet")
    demo.scroll(by=420)
    demo.hover(page.get_by_text("bw-news", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("ghosts-pandora", exact=False), dwell_s=0.6)
    with demo.keep():
        demo.pause(0.8)
