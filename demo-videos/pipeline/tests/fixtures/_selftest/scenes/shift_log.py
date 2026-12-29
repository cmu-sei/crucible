"""_selftest / shift-log: add an entry to the static shift log page."""


def setup(demo, vars):
    # Off camera: the page is static, so there is nothing to prepare beyond waiting for it.
    demo.wait(demo.page.get_by_role("heading", name="Shift log"))


def run(demo, vars):
    page = demo.page

    demo.beat("overview")
    demo.hover(page.get_by_role("list", name="Log entries"))
    demo.pause(1.0)

    demo.beat("add-entry")
    demo.type(page.get_by_label("Entry", exact=True), "Hot strip mill moved to manual control")
    demo.click(page.get_by_role("button", name="Add entry"), submits=True)

    demo.beat("result")
    if not demo.dry_run:
        demo.expect(page.get_by_role("status"), text="Entry added.")
    with demo.keep():
        demo.hover(page.get_by_role("list", name="Log entries").get_by_role("listitem").last)
        demo.pause(1.5)
