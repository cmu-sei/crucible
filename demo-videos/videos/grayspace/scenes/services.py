"""grayspace / services: the core's DNS servers by role (root, TLD, hosting, resolvers) on the
DNS page, then its four certificate authorities on the Certificates page.

Reads only: never Create Domain, zone records, Console, Issue Certificate or revoke."""

from demo_videos import seeding


def setup(demo, vars):
    gs = seeding.module("grayspace")
    page = demo.page
    gs.sign_in(page, vars["stack"], "builder", path="/d/net1/dns")
    page.get_by_text("root-a", exact=True).wait_for(timeout=60_000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("roots")
    demo.hover(page.get_by_text("Root DNS Servers (3)", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("root-a", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("root-k", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("root-m", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("198.41.0.4/24", exact=False), dwell_s=0.6)

    demo.beat("tlds")
    demo.hover(page.get_by_text("dns-gtld", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("org", exact=True).first, dwell_s=0.5)
    demo.hover(page.get_by_text("dns-gov", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("dns-ru", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("dns-apnic", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("dns-lacnic", exact=True), dwell_s=0.5)

    demo.beat("hosting")
    demo.scroll(to=page.get_by_text("dns-aws", exact=True))
    demo.hover(page.get_by_text("dns-aws", exact=True), dwell_s=0.6)
    demo.scroll(by=400)
    demo.hover(page.get_by_text("dns-google", exact=True), dwell_s=0.6)

    demo.beat("cas")
    demo.click(page.get_by_role("link", name="Certificates", exact=True))
    with demo.hidden():
        demo.wait(page.get_by_text("ca-graytrust", exact=False).first, timeout_s=20)
        page.wait_for_timeout(800)
    demo.hover(page.get_by_text("GrayTrust", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("ca-graytrust", exact=False).first, dwell_s=0.4)
    demo.hover(page.get_by_text("com-ash", exact=False).first, dwell_s=0.5)
    demo.hover(page.get_by_text("SecureSign", exact=True), dwell_s=0.4)
    with demo.keep():
        demo.hover(page.get_by_text("CyberLock", exact=True), dwell_s=0.8)
