"""Exercise the built SPA against a disposable demo database and local server."""
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def run():
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:8031")
        page.get_by_role("button", name="Sign in as Demo Owner").click()
        expect(page.get_by_role("heading", name="Account Watchlist")).to_be_visible()
        page.get_by_role("button", name="Accrual", exact=True).click()
        expect(page.get_by_role("heading", name="Account Watchlist")).to_be_visible()
        if os.getenv("PREVIEW_IMAGE"):
            page.screenshot(path=str(Path(os.environ["PREVIEW_IMAGE"])))
        page.get_by_role("button", name="New Invoice", exact=True).first.click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Description").fill("Browser verification")
        dialog.get_by_label("Amount").fill("24.00")
        dialog.get_by_role("button", name="Save draft").click()
        expect(dialog).to_have_count(0)
        page.get_by_role("button", name="Business", exact=True).click()
        expect(page.get_by_text("Browser verification", exact=True)).to_be_visible()
        page.get_by_role("button", name="New Bill", exact=True).click()
        dialog.get_by_label("Supplier", exact=True).fill("Browser supplier")
        dialog.get_by_label("Amount").fill("12.00")
        dialog.get_by_role("button", name="Save Bill").click()
        expect(dialog).to_have_count(0)
        page.get_by_role("button", name="Bills to Pay").click()
        expect(page.get_by_text("Browser supplier", exact=True)).to_be_visible()
        page.get_by_role("button", name="Ask AI").click()
        with page.expect_response(lambda response: response.url.endswith("/api/copilot/ask")) as reply:
            page.get_by_role("button", name="Monthly profit").click()
        assert reply.value.ok
        page.get_by_role("button", name="Close assistant").click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("navigation").get_by_role("button", name="Settings").click()
        expect(page.get_by_role("heading", name="Business configuration")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert errors == [], errors
        browser.close()


if __name__ == "__main__":
    run()
