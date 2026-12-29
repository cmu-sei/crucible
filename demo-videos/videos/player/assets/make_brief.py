"""Writes "SOC Shift Brief.pdf", the one-page brief the Player video's admin uploads to the
view (scenes/files.py). Fictional content. Run with the pipeline's venv (Playwright's
headless Chromium prints the HTML to PDF):

    /work/venv/bin/python videos/player/assets/make_brief.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).with_name("SOC Shift Brief.pdf")

HTML = """<!doctype html><html><head><meta charset="utf-8"><title>SOC Shift Brief</title><style>
@page { size: Letter; margin: 0.8in; }
body { font-family: "Open Sans", "DejaVu Sans", sans-serif; color: #222; font-size: 12.5pt; line-height: 1.45; }
.bar { background: #3a66b0; color: #fff; padding: 14px 18px; border-radius: 4px; }
.bar h1 { margin: 0; font-size: 21pt; }
.bar p { margin: 2px 0 0; font-size: 11pt; opacity: .9; }
h2 { color: #3a66b0; font-size: 14pt; margin: 22px 0 6px; border-bottom: 1px solid #ccd; padding-bottom: 3px; }
ul { margin: 4px 0; padding-left: 22px; } li { margin: 3px 0; }
table { border-collapse: collapse; width: 100%; font-size: 11.5pt; }
td, th { border: 1px solid #ccd; padding: 5px 8px; text-align: left; } th { background: #eef2fa; }
</style></head><body>
<div class="bar"><h1>SOC Shift Brief</h1><p>Brightwater Steel Works &middot; Security Operations Center &middot; Day shift</p></div>
<h2>Situation</h2>
<p>Overnight, the mill's office network reported failed sign-ins on two engineering
workstations and an unusual file share connection from the business network. No production
systems have reported a fault.</p>
<h2>Priorities for this shift</h2>
<ul>
<li>Review the overnight alerts and confirm which workstations they came from.</li>
<li>Check the file server for new or renamed files since 02:00.</li>
<li>Report anything that touches the plant network to Incident Command at once.</li>
</ul>
<h2>Contacts</h2>
<table><tr><th>Role</th><th>Team</th><th>Channel</th></tr>
<tr><td>Shift lead</td><td>SOC</td><td>SOC chat</td></tr>
<tr><td>Plant network</td><td>Plant OT</td><td>OT desk line</td></tr>
<tr><td>Decisions and reporting</td><td>Incident Command</td><td>IC bridge</td></tr></table>
</body></html>"""

if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(HTML, wait_until="load")
        page.pdf(path=str(OUT), format="Letter", print_background=True)
        browser.close()
    print(OUT, OUT.stat().st_size, "bytes")
