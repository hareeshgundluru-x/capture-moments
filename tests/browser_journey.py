import os
from datetime import datetime, timedelta
from threading import Thread
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from app import create_app
from app.domain import register, uid
from app.seed import seed

app = create_app(
    {
        "DYNAMODB_TABLE_PREFIX": "browser_" + uid(),
        "DYNAMODB_ENDPOINT_URL": "http://127.0.0.1:8000",
        "NOTIFICATION_BACKEND": "console",
        "CLOUDWATCH_GROUP": "",
        "SESSION_COOKIE_SECURE": False,
    }
)
app.db.init()
pw = uid()
server = make_server("127.0.0.1", 5055, app, threaded=True)
Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:5055"
errors = []
try:
    seed(app.db, pw, ZoneInfo("Asia/Kolkata"))
    register(app.db, "Owner", "owner@example.com", pw, "ADMIN")
    with sync_playwright() as pl:
        browser = pl.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))

        def screen(p, label):
            assert "bound method" not in p.inner_text("main")
            assert p.locator("main h1").count() == 1
            assert p.evaluate(
                """[...document.querySelectorAll("input:not([type=hidden]), select, textarea")].every(e=>e.labels.length || e.hasAttribute("aria-label"))"""
            )
            if p.locator(".stats").count():
                assert p.locator(".stats h2").all_text_contents().count("1") >= 1
            for w in (320, 390, 768, 1440):
                p.set_viewport_size({"width": w, "height": 900})
                assert p.locator("header .logo").bounding_box()["height"] < 42
                if os.getenv("CAPTURE_SCREENS"):
                    p.screenshot(
                        path=os.path.join(
                            os.environ["CAPTURE_SCREENS"], f"{label}-{w}.jpg"
                        )
                    )
                if p.evaluate("document.documentElement.scrollWidth") > w:
                    errors.append((label, w, "overflow"))

        def login(name):
            p = browser.new_page()
            p.set_default_timeout(10000)
            p.on(
                "console",
                lambda msg: errors.append(msg.text) if msg.type == "error" else None,
            )
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "response",
                lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None,
            )
            if name == "pat":
                p.goto(base + "/register")
                screen(p, "register")
                p.fill("[name=name]", "Pat")
                p.fill("[name=email]", "pat@example.com")
                p.fill("[name=password]", pw)
                p.click("main button")
            p.goto(base + "/login")
            screen(p, "login")
            p.fill("[name=email]", name + "@example.com")
            p.fill("[name=password]", pw)
            p.click("main button")
            p.wait_for_selector(".stats")
            return p

        c = login("pat")
        c.goto(base + "/")
        screen(c, "home")
        c.set_viewport_size({"width": 390, "height": 900})
        c.click(".menu")
        c.keyboard.press("Escape")
        assert c.locator(".menu").get_attribute("aria-expanded") == "false"
        c.fill("[name=q]", "Mira")
        c.select_option("[name=category]", label="Wedding")
        c.click(".search button")
        screen(c, "search")
        assert c.locator(".card").count() == 1
        c.locator(".card").first.click()
        screen(c, "portfolio")
        c.fill("[name=location]", "Rose Garden")
        c.fill("[name=notes]", "First line\nSecond line")
        c.click("main button")
        screen(c, "review")
        c.get_by_text("Send booking request").click()
        c.wait_for_selector("text=Timeline")
        screen(c, "booking")
        url = c.url
        s = login("studio1")
        screen(s, "studio")
        s.goto(base + "/schedule")
        s.wait_for_selector(".days")
        screen(s, "calendar")
        s.goto(base + "/account")
        screen(s, "profile")
        s.fill("[name=bio]", "Editorial weddings")
        s.get_by_text("Save studio").click()
        assert "Changes saved" in s.inner_text("main")
        s.goto(url)
        s.get_by_text("Accept", exact=True).click()
        s.wait_for_selector("text=Contact · pat")
        a = login("owner")
        screen(a, "admin")
        a.locator("#lookup").fill("studio2@")
        a.locator(".person:visible button").click()
        assert "Suspended" in a.inner_text("main")
        a.fill("#lookup", "studio2@")
        a.get_by_text("Search all accounts").click()
        a.locator(".person button").click()
        assert "activate" in a.inner_text("#audit + p")
        s.goto(base + "/schedule")
        s.fill(
            "[name=day] >> nth=0",
            (datetime.now() + timedelta(days=10)).date().isoformat(),
        )
        s.fill("[name=start]:not([type=hidden])", "08:00")
        s.fill("[name=end]", "09:00")
        s.get_by_text("Add sessions").click()
        assert "Calendar updated" in s.inner_text("main")
        c.goto(base + "/dashboard")
        screen(c, "client")
        c.goto(url)
        c.get_by_text("Cancel booking").click()
        assert "CANCELLED" in c.inner_text("main")
        for action in ("Reject", "Accept"):
            c.goto(base + "/photographers?q=Mira")
            c.locator(".card").first.click()
            c.fill("[name=location]", "Garden")
            c.click("main button")
            c.get_by_text("Send booking request").click()
            c.wait_for_selector("text=Timeline")
            s.goto(c.url)
            s.get_by_text(action, exact=True).click()
            if action == "Reject":
                assert "REJECTED" in s.inner_text("main")
        # Advance the domain clock only inside the disposable test process.
        from unittest.mock import patch

        with patch("app.domain.now", return_value="2099-01-01T00:00:00+00:00"):
            s.reload()
            s.get_by_text("Mark complete").click()
            assert "COMPLETED" in s.inner_text("main")
        c.reload()
        c.fill("[name=review]", "Beautiful light")
        c.get_by_text("Post review").click()
        c.goto(base + "/photographers?q=Mira")
        c.locator(".card").first.click()
        assert "Beautiful light" in c.inner_text("main")
        assert not errors, errors
        print("Journey passed")
finally:
    server.shutdown()
    app.db.db.delete_table(TableName=app.db.table)
