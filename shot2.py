from playwright.sync_api import sync_playwright
OUT = "/tmp/claude-1000/-home-jason-cfdyn/46d27925-5579-490e-a14c-45175f795566/scratchpad/shots"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    pg.goto("http://127.0.0.1:8917/login"); pg.wait_for_timeout(400)
    pg.screenshot(path=f"{OUT}/logo-login.png")
    pg.fill("#password", "correcthorsebattery"); pg.click("button[type=submit]"); pg.wait_for_load_state(); pg.wait_for_timeout(400)
    pg.screenshot(path=f"{OUT}/logo-dashboard.png", clip={"x":0,"y":0,"width":720,"height":420})
    print("done")
    b.close()
