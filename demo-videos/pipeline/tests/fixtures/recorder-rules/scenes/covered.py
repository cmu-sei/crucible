def run(demo, vars):
    demo.beat("one")
    demo.page.evaluate("""() => { const d = document.createElement('div'); d.className = 'overlay';
        d.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.4)'; document.body.append(d); }""")
    demo.click(demo.page.get_by_role("button", name="Add entry"))
