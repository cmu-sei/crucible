def setup(demo, vars):
    assert "wt_user=soc-1" in demo.page.evaluate("() => document.cookie"), "not signed in"


def run(demo, vars):
    demo.beat("one")
    demo.hover(demo.page.get_by_role("heading", name="Shift log"))
