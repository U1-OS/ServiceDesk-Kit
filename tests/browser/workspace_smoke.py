"""Exercise the built V13 React SPA against a disposable demo database and local server."""
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def run():
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:8031")
        page.get_by_role("button", name="Sign in as Demo Owner").click()
        expect(page.get_by_text("Cash Position (1000)")).to_be_visible()
        page.get_by_role("button", name="Accrual", exact=True).click()
        expect(page.get_by_text("Cash Position (1000)")).to_be_visible()
        if os.getenv("PREVIEW_IMAGE"):
            page.screenshot(path=str(Path(os.environ["PREVIEW_IMAGE"])))
        page.get_by_role("button", name="New Invoice", exact=True).first.click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Line Description").fill("Browser verification")
        dialog.get_by_label("Amount").fill("24.00")
        dialog.get_by_role("button", name="Create Draft Invoice").click()
        expect(dialog).to_have_count(0)
        page.locator("nav[aria-label='Workspace Sections']").get_by_role("button", name="Invoices").click()
        expect(page.get_by_text("Browser verification").first).to_be_visible()
        page.get_by_role("button", name="Evidence-Based AI Copilot").click()
        with page.expect_response(lambda response: response.url.endswith("/api/copilot/ask")) as reply:
            page.get_by_role("button", name="How much profit did I make this month?").click()
        assert reply.value.ok
        page.get_by_role("button", name="Close Copilot").click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Open navigation menu").click()
        page.locator("nav[aria-label='Workspace Sections']").get_by_role("button", name="Settings").click()
        expect(page.get_by_role("heading", name="Settings & Business Entities")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert errors == [], errors
        browser.close()


if __name__ == "__main__":
    run()
