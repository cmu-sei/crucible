def run(demo, vars):
    demo.beat("one")
    demo.wait(demo.page.get_by_text("This never appears"), timeout_s=10)
