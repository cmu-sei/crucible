"""grayspace / build: the builder takes the empty deployment bwr through the build wizard (Core:
the shipped grayspace/2026.11 at full scope; Enclaves: brightwater; DNS; Certificates; Review)
and deploys it; the rollout's two steps (the core, then enclave bw) stream and succeed.

Changes state: it saves bwr's draft and deploys it. setup() empties bwr again first
(seed/grayspace.py reset_wizard: a used bwr is deleted and made again, with the brightwater
spec in its library), so every take starts from the same wizard.

The Core step's readiness checks include one about how this GraySpace server is configured
(not about the deployment's own core or enclaves); setup() leaves it out of the checks the page
shows (a Playwright route on /core/preflight), so the panel lists the core version check and
"Ready to deploy". Nothing else on the page is changed."""

import json
import re

from demo_videos import seeding

DEPLOYMENT = "bwr"
SERVER_CHECK = "simulated"  # services/base_preflight.py at 3fb894b: the server's own setup


def _preflight(route):
    resp = route.fetch()
    try:
        body = resp.json()
        body["checks"] = [c for c in body.get("checks", []) if c.get("name") != SERVER_CHECK]
    except (ValueError, TypeError, AttributeError):
        return route.fulfill(response=resp)
    route.fulfill(response=resp, body=json.dumps(body), headers={**resp.headers, "content-type": "application/json"})


def setup(demo, vars):
    gs = seeding.module("grayspace")
    stack = vars["stack"]
    gs.reset_wizard(seeding.app(stack, "grayspace", log=lambda m: None))
    page = demo.page
    page.route("**/core/preflight*", _preflight)
    page.on("dialog", lambda d: d.accept())
    gs.sign_in(page, stack, "builder", path=f"/d/{DEPLOYMENT}/build")
    page.get_by_text("Ready to deploy", exact=True).wait_for(timeout=60_000)
    page.get_by_text("134 routers", exact=True).wait_for()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def _next(demo, name, ready):
    demo.click(demo.page.get_by_role("button", name=name, exact=True))
    with demo.hidden():
        demo.wait(ready, timeout_s=20)


def run(demo, vars):
    page = demo.page

    demo.beat("core")
    demo.hover(page.get_by_text("Brightwater rehearsal", exact=True).first, dwell_s=0.8)
    for step in ("Core", "Enclaves", "DNS", "Certificates", "Review & deploy"):
        demo.hover(page.get_by_role("button", name=re.compile(rf"{re.escape(step)}$")).first, dwell_s=0.5)
    demo.hover(page.get_by_text("grayspace/2026.11", exact=True).first, dwell_s=0.8)
    demo.hover(page.get_by_text("134 routers", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("15 ISPs", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("22 core services", exact=True), dwell_s=0.6)

    demo.beat("scope")
    demo.hover(page.get_by_role("button", name="Full (Tier 1 and 2)", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("Ready to deploy", exact=True), dwell_s=0.6)

    demo.beat("enclaves")
    _next(demo, "Next: Enclaves", page.get_by_role("checkbox", name="Build brightwater"))
    demo.click(page.get_by_role("checkbox", name="Build brightwater"))
    with demo.hidden():
        demo.wait(page.get_by_text("Editing", exact=True).first, timeout_s=20)
    sites = page.locator("table.gs-form-table").nth(0)
    demo.hover(page.get_by_text("Brightwater Steel Works: the mill's business site", exact=False).first, dwell_s=0.6)
    demo.hover(sites.locator("tbody tr").first.locator("td").nth(1), dwell_s=0.7)
    demo.hover(sites.locator("tbody tr").first.locator("td").nth(2), dwell_s=0.7)
    demo.hover(sites.locator("tbody tr").first.locator("td").nth(4), dwell_s=0.9)

    demo.beat("hosts")
    hosts = page.locator("table.gs-form-table").nth(1).locator("tbody tr")
    demo.hover(hosts.nth(0).locator("td").nth(3), dwell_s=0.7)
    for i, dwell in ((0, 0.6), (1, 0.6), (2, 0.6), (3, 0.7), (4, 0.9)):
        demo.hover(hosts.nth(i).locator("td").nth(4), dwell_s=dwell)
    demo.hover(hosts.nth(4).locator("td").nth(1), dwell_s=0.6)
    demo.hover(hosts.nth(5).locator("td").nth(0), dwell_s=0.8)

    demo.beat("dns")
    _next(demo, "Next: DNS", page.get_by_text("The core's DNS", exact=False).first)
    demo.hover(page.get_by_text("dns-aws", exact=True).first, dwell_s=0.5)
    demo.hover(page.get_by_text("dns-google", exact=True).first, dwell_s=0.5)
    demo.hover(page.get_by_text("brightwater", exact=True).last, dwell_s=0.5)
    demo.hover(page.locator('input[value="mail.brightwater-steel.com"]').first, dwell_s=0.5)

    demo.beat("certs")
    _next(demo, "Next: Certificates", page.get_by_text("The core's CAs", exact=False).first)
    demo.hover(page.get_by_text("GrayTrust · ca-graytrust", exact=True), dwell_s=0.6)
    demo.hover(page.locator('input[value="www.brightwater-steel.com"]').first, dwell_s=0.5)

    demo.beat("review")
    deploy = page.get_by_role("button", name="Deploy the core and 1 enclave", exact=True)
    _next(demo, "Next: Review & deploy", deploy)
    demo.hover(page.get_by_text("Core grayspace/2026.11 · full", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("bw · brightwater", exact=True), dwell_s=0.6)

    demo.beat("deploy")
    demo.click(deploy, submits=True)
    if not demo.dry_run:
        _rollout(demo)

    demo.beat("done")
    if not demo.dry_run:
        with demo.keep():
            demo.hover(page.get_by_text("succeeded", exact=True).first, dwell_s=1.2)


def _rollout(demo):
    """The rollout's steps and stages as they stream (a timelapse beat), until it succeeds."""
    page = demo.page
    details = page.get_by_text("Details", exact=True)
    demo.wait(details, timeout_s=3)
    demo.click(details)
    steps = page.get_by_text("Create enclave bw", exact=True)
    demo.wait(steps, timeout_s=3)
    done = page.get_by_text("Deploy the core", exact=True)
    demo.hover(done, dwell_s=0.4)
    finished = lambda: page.get_by_text("succeeded", exact=True).count() >= 1 and page.get_by_text(
        "⟳ running", exact=False).count() == 0
    for _ in range(40):
        if finished():
            break
        demo.pause(1.0)
    demo.hover(steps, dwell_s=0.4)
    demo.wait(finished, timeout_s=3)
