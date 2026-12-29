"""steamfitter / template: the planner opens the template "Brightwater injects", reads the
top of its task tree, unfolds the invoice task's two follow-ons, and opens the details of two
tasks.

Read-only: nothing is saved, so setup() needs no reset."""

TEMPLATE = "Brightwater injects"
INVOICE = "Open the invoice attachment on OFF-WS-12"
NOTE = "Drop ransom note on HSM-HMI-02"
RETRY = "Open the attachment on ENG-WS-04"
BLANK = "Blank the HMI screens"
POWER = "Power off HSM-HMI-02"


def task(page, name):
    """A task's panel header in the tree."""
    return page.locator("mat-expansion-panel-header", has=page.get_by_text(name, exact=True))


def details(page, name):
    """The open details of a task."""
    panel = page.locator("mat-expansion-panel", has=task(page, name))
    return panel.locator(".detail-span")


def setup(demo, vars):
    page = demo.page
    demo.wait(page.get_by_text(TEMPLATE, exact=True))
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    demo.hover(page.get_by_text("My Scenario Templates", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text(TEMPLATE, exact=True), dwell_s=0.6)
    demo.click(page.get_by_text(TEMPLATE, exact=True))
    with demo.hidden():  # the tree loads its tasks
        demo.wait(task(page, POWER))
    demo.hover(page.get_by_role("cell", name="Attacker actions on the Brightwater plant VMs, on the exercise clock."),
               dwell_s=1.0)
    demo.hover(page.get_by_text("Tasks", exact=True), dwell_s=0.8)
    demo.hover(task(page, BLANK).get_by_text(BLANK, exact=True), dwell_s=0.6)

    demo.beat("roots")
    demo.hover(task(page, BLANK).locator("mat-icon").nth(1), dwell_s=0.8)
    demo.hover(task(page, INVOICE).locator("mat-icon").nth(1), dwell_s=0.8)
    demo.hover(task(page, INVOICE).get_by_text(INVOICE, exact=True), dwell_s=0.6)
    demo.hover(task(page, POWER).locator("mat-icon").nth(1), dwell_s=1.0)
    demo.hover(task(page, POWER).get_by_text(POWER, exact=True), dwell_s=0.6)

    demo.beat("delay")
    demo.click(task(page, BLANK).get_by_text(BLANK, exact=True))
    with demo.hidden():  # the task is fetched again before its details show
        demo.wait(details(page, BLANK).get_by_text("1800", exact=False))
    demo.hover(details(page, BLANK).get_by_text("Every HMI in the plant", exact=False), dwell_s=1.0)
    demo.hover(details(page, BLANK).get_by_text("Delay (seconds):"), dwell_s=1.2)
    demo.hover(details(page, BLANK).get_by_text("Iterations:"), dwell_s=0.6)  # rest beside the delay
    demo.click(task(page, BLANK).get_by_text(BLANK, exact=True))  # fold it again

    demo.beat("branch")
    demo.click(page.locator(f'button[aria-label="toggle {INVOICE}"]'))
    demo.wait(task(page, NOTE))
    demo.hover(task(page, NOTE).locator("mat-icon").nth(1), dwell_s=0.5)
    demo.hover(task(page, NOTE).get_by_text(NOTE, exact=True), dwell_s=0.6)
    demo.hover(task(page, RETRY).locator("mat-icon").nth(1), dwell_s=0.5)
    demo.hover(task(page, RETRY).get_by_text(RETRY, exact=True), dwell_s=0.6)
    # back to the parent, so the pointer isn't left on the name being read
    demo.hover(task(page, INVOICE).locator("mat-icon").nth(1), dwell_s=0.8)

    demo.beat("details")
    demo.click(task(page, NOTE).get_by_text(NOTE, exact=True))
    with demo.hidden():
        demo.wait(details(page, NOTE).get_by_text("GuestFilePath", exact=False))
    demo.hover(details(page, NOTE).get_by_text("guest_file_upload_content", exact=False), dwell_s=0.6)
    demo.hover(details(page, NOTE).get_by_text("GuestFileContent", exact=False), dwell_s=0.8)
    with demo.keep():
        demo.hover(details(page, NOTE).get_by_text("GuestFilePath", exact=False), dwell_s=0.8)
        demo.hover(details(page, NOTE).get_by_text("Expected Output:", exact=False), dwell_s=1.2)
