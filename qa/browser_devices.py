"""Exercise coordinator and published views at representative device sizes."""
import os

from playwright.sync_api import expect, sync_playwright

from browser import select_demo_scope


def no_page_overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), page.url


def test_device(browser, options, base, username, password, touch):
    context = browser.new_context(**options)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/login/")
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    select_demo_scope(page)
    no_page_overflow(page)
    if touch:
        expect(page.locator(".touch-help")).to_be_visible()
        assert page.locator("#views").bounding_box()["height"] >= 44

    occupied = page.locator('.slot[data-d="0"][data-p="0"]')
    engage = occupied.tap if touch else occupied.click
    engage()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="Lecture details")).to_be_visible()
    dialog.get_by_role("button", name="Set room").click()
    expect(dialog.get_by_label("Room number")).to_be_visible()
    if touch:
        page.touchscreen.tap(3, 3)
    else:
        page.mouse.click(3, 3)
    expect(dialog).to_have_count(0)

    page.get_by_role("button", name="Editor", exact=True).click()
    expect(page.get_by_label("Home room", exact=True)).to_be_visible()
    no_page_overflow(page)
    page.get_by_role("button", name="Maker", exact=True).click()
    page.get_by_role("button", name="Views", exact=True).click()
    dialog.get_by_role("button", name="Teacher timetable").click()
    dialog.get_by_label("Search by name or ID number").fill("#101")
    with page.expect_popup() as popup:
        dialog.get_by_role("link", name="Open timetable for Dr. A. Sharma").click()
    teacher = popup.value
    expect(teacher.get_by_role("heading", name="Dr. A. Sharma")).to_be_visible()
    expect(teacher.get_by_role("button", name="Print")).to_be_visible()
    no_page_overflow(teacher)

    guest = browser.new_context(**options)
    reader = guest.new_page()
    for path in ("", "class/cse-a/", "teacher/sharma/"):
        response = reader.goto(base + "/published/demo-term/" + path)
        assert response and response.ok, path
        expect(reader.locator(".viewer-grid").get_by_text("Dr. A. Sharma", exact=True).first).to_be_visible()
        expect(reader.get_by_role("button", name="Print")).to_be_visible()
        no_page_overflow(reader)
    if options.get("viewport", {}).get("width", 1000) < 760:
        reader.goto(base + "/published/demo-term/class/cse-a/")
        scroller = reader.locator(".viewer-scroll").first
        assert scroller.evaluate("(element) => element.scrollWidth > element.clientWidth")
        before = scroller.locator("tbody th").first.bounding_box()["x"]
        scroller.evaluate("(element) => { element.scrollLeft = 180; }")
        after = scroller.locator("tbody th").first.bounding_box()["x"]
        assert abs(before - after) < 10, (before, after)
    assert not errors, errors
    guest.close()
    context.close()


def run():
    base = os.environ["TIMETABLE_QA_URL"].rstrip("/")
    username = os.environ["TIMETABLE_QA_USER"]
    password = os.environ["TIMETABLE_QA_PASSWORD"]
    options = {"headless": True}
    if executable := os.getenv("TIMETABLE_QA_CHROMIUM"):
        options["executable_path"] = executable
    with sync_playwright() as play:
        browser = play.chromium.launch(**options)
        profiles = [("Desktop", {"viewport": {"width": 1440, "height": 900}})]
        for name in ("Pixel 7", "Pixel 7 landscape", "Galaxy Tab S9", "iPad Mini", "iPhone 13"):
            device = {k: v for k, v in play.devices[name].items() if k != "default_browser_type"}
            profiles.append((name, device))
        compact = profiles[1][1] | {"viewport": {"width": 320, "height": 640}}
        profiles.append(("Compact Android", compact))
        for name, config in profiles:
            test_device(browser, config, base, username, password, config.get("has_touch", False))
            print(f"{name}: login, coordinator controls, room dialog, teacher search and published views passed.", flush=True)
        browser.close()


if __name__ == "__main__":
    run()
