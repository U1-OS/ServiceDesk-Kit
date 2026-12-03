"""Exercise the shared form dialog in Chromium with a synthetic asynchronous payment."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def run():
    source = (Path(__file__).resolve().parents[2] / "static/app.js").read_text()
    start = source.index("function openDialog(")
    end = source.index("\nfunction paymentDialog(", start)
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_content('<button id="open">Record payment</button>')
        page.add_script_tag(content=source[start:end] + """
            const esc = String, t = String;
            let calls = 0, finish, fail;
            function render() {}
            document.querySelector("#open").onclick = () => openDialog(
                '<h2>Record payment</h2><input name="amount" value="200">',
                data => {
                    calls++;
                    if (data.get("amount") !== "200") throw Error("Missing amount");
                    return new Promise((resolve, reject) => { finish = resolve; fail = reject; });
                }
            );
        """)
        opener = page.locator("#open")
        opener.click()
        dialog = page.get_by_role("dialog", name="Record payment")
        assert dialog.is_visible()
        page.keyboard.press("Escape")
        page.wait_for_function('!document.querySelector("dialog")')
        assert opener.evaluate("el => document.activeElement === el")
        opener.click()
        save = dialog.get_by_role("button", name="common.save")
        save.click()
        page.evaluate("document.querySelector('form').requestSubmit()")
        page.keyboard.press("Escape")
        assert page.evaluate("calls") == 1 and dialog.is_visible() and save.is_disabled()
        page.evaluate("fail(new Error('Try again'))")
        assert dialog.get_by_role("alert").inner_text() == "Try again" and save.is_enabled()
        save.click()
        page.evaluate("finish()")
        page.wait_for_function('!document.querySelector("dialog")')
        assert page.evaluate("calls") == 2
        browser.close()


if __name__ == "__main__":
    run()
