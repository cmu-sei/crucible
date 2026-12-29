"""topomojo / transforms: the planner opens the challenge of the short lab "Ransom note
triage": the transform `recovery_id = hex:8` at the top (and TopoMojo's list of value
types), the question set's markdown and answer that use `##recovery_id##`, then the HMI
template's guest settings, which carry the same key.

Reads only; setup() puts the seeded lab back (seed/topomojo.py `RANSOM_*`)."""

from demo_videos import seeding

LAB = "Ransom note triage"


def dismiss_notice(page):
    """The janitor notice (on Settings and Templates) closes by itself mid-beat."""
    close = page.locator("alert button.close, alert button[aria-label='Close']")
    for i in range(close.count()):
        if close.nth(i).is_visible():
            close.nth(i).click()


def setup(demo, vars):
    topomojo = seeding.module("topomojo")
    s = seeding.app(vars["stack"], "topomojo", log=lambda m: None)
    topomojo.workspace(s, topomojo.lab(topomojo.RANSOM_ID))
    # a running gamespace puts a banner on the Templates tab
    topomojo.end_gamespaces(s, workspace_id=topomojo.RANSOM_ID)
    page = demo.page
    page.evaluate("localStorage.setItem('topomojo.sidebar.open', 'false')")
    page.goto(page.url.split("/topo/")[0] + f"/topo/{topomojo.RANSOM_ID}/challenge", wait_until="load")
    demo.wait(page.get_by_role("heading", name=LAB), timeout_s=30)
    page.wait_for_load_state("networkidle")
    dismiss_notice(page)
    demo.wait(page.get_by_label("transform key").first, timeout_s=30)
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("define")
    demo.hover(page.get_by_text("Transforms", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("Add randomization key/values", exact=False), dwell_s=1.2)
    demo.hover(page.locator("code", has_text="##key##").last, dwell_s=1.0)
    demo.hover(page.get_by_label("transform key").first, dwell_s=1.4)
    demo.hover(page.get_by_label("transform value").first, dwell_s=1.4)
    demo.hover(page.get_by_text("Value format is", exact=False), dwell_s=0.8)

    demo.beat("types")
    demo.click(page.get_by_role("button", name="Show transform type examples."))
    examples = page.locator("pre").filter(has_text="yields 8 hex characters")
    demo.wait(examples)
    box = examples.bounding_box()
    if box:
        # the lines of the types the narration names: numbers, words from a list, IP ranges
        # (not the gamespace-id type, which it skips)
        lines = examples.inner_text().splitlines()
        for prefix in ("int:", "list:", "ipv4:"):
            i = next((n for n, line in enumerate(lines) if line.strip().startswith(prefix)), None)
            if i is None:
                continue
            y = box["y"] + box["height"] * (i + 0.5) / max(len(lines), 1)
            demo.move((int(box["x"] + box["width"] * 0.3), int(y)))
            demo.pause(0.9)

    demo.beat("used")
    v1 = page.locator("app-variant-form").first
    demo.click(page.get_by_role("button", name="Show transform type examples."))
    more = v1.locator("button[tooltip='Show details for this set']").first
    demo.scroll(to=more)
    demo.click(more)
    note = v1.locator(".monaco-editor .view-line", has_text="Recovery ID").first
    demo.wait(note)
    demo.scroll(to=v1.get_by_placeholder("answer").first)
    demo.hover(note, dwell_s=1.4)
    demo.hover(v1.get_by_placeholder("question").first, dwell_s=0.8)
    demo.hover(v1.get_by_placeholder("answer").first, dwell_s=1.4)

    demo.beat("guest")
    demo.scroll(by=-3000)
    demo.click(page.get_by_role("link", name="Templates", exact=True))
    rows = page.locator("app-template-editor")
    hmi = rows.filter(has_text="hsm-hmi-02")
    with demo.hidden():
        demo.wait(hmi)
        dismiss_notice(page)
    demo.click(hmi.locator("button[aria-label='toggle edit']"))
    guest = page.locator("#guestinfo-input")
    demo.wait(guest)
    demo.scroll(to=page.get_by_text("Provide values the VM can read at runtime", exact=False))
    with demo.keep():
        demo.hover(guest, dwell_s=2.0)
