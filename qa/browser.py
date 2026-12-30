"""Smoke workflows against a disposable server loaded with the stock demo."""
import os

from playwright.sync_api import expect, sync_playwright


def sign_in(page, base, username, password):
    page.goto(base)
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    select_demo_scope(page)


def select_demo_scope(page):
    expect(page.locator("#academic-year")).to_have_value("")
    for field, label in (
        ("academic-year", "2026-27"), ("term", "Semester II"),
        ("branch", "Computer Science"), ("year", "Second Year"), ("section", "CSE-A"),
    ):
        page.locator(f"#{field}").select_option(label=label)


def slot(page, day, period):
    return page.locator(f'.slot[data-d="{day}"][data-p="{period}"]')


def run():
    base = os.environ["TIMETABLE_QA_URL"].rstrip("/")
    username = os.environ["TIMETABLE_QA_USER"]
    password = os.environ["TIMETABLE_QA_PASSWORD"]
    options = {"headless": True}
    if executable := os.getenv("TIMETABLE_QA_CHROMIUM"):
        options["executable_path"] = executable

    with sync_playwright() as play:
        browser = play.chromium.launch(**options)
        coordinator = browser.new_context(viewport={"width": 1440, "height": 960})
        viewer = browser.new_context(viewport={"width": 390, "height": 840}, is_mobile=True, has_touch=True)
        page, public = coordinator.new_page(), viewer.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        sign_in(page, base, username, password)

        page.locator("#section").select_option("cse-b")
        page.get_by_role("button", name="Editor", exact=True).click()
        page.get_by_label("Gap between periods").fill("3")
        page.get_by_role("button", name="Save settings").click()
        page.get_by_role("button", name="Confirm", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Settings saved.")
        page.reload()
        expect(page.locator("#section")).to_have_value("cse-b")
        expect(page.get_by_label("Gap between periods")).to_have_value("3")
        page.get_by_role("button", name="Maker", exact=True).click()

        page.get_by_role("button", name="Import", exact=True).click()
        page.get_by_label("Search teachers").fill("Singh")
        page.get_by_role("button", name="Select", exact=True).click()
        expect(page.get_by_label("Subject in this class")).to_have_value("Engineering Mathematics")
        page.get_by_label("Subject in this class").fill("Applied Mathematics")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("#roster-list")).to_contain_text("Applied Mathematics")

        page.get_by_role("button", name="Dr. A. Sharma Algorithms").click()
        slot(page, 0, 0).click()
        expect(page.get_by_role("alert").filter(has_text="Data Structures")).to_contain_text("9:00 AM–9:50 AM")
        slot(page, 0, 1).click()
        expect(slot(page, 0, 1)).to_contain_text("Algorithms")

        page.locator('[data-teacher-chip="mehta-b"]').drag_to(slot(page, 3, 0))
        expect(slot(page, 3, 0)).to_contain_text("Systems Lab")

        page.locator("#section").select_option("cse-a")
        expect(page.locator("#roster-list")).to_contain_text("Engineering Mathematics")
        page.get_by_role("button", name="Select periods").click()
        for period in range(3, 7):
            slot(page, 3, period).click()
        page.get_by_role("button", name="Merge", exact=True).click()
        expect(slot(page, 3, 3)).to_have_attribute("data-span", "4")
        page.get_by_role("button", name="Done selecting").click()
        slot(page, 3, 3).click()
        expect(page.get_by_role("heading", name="Free teachers · Thu P4")).to_be_visible()
        page.get_by_role("button", name="Close", exact=True).click()

        published = f"{base}/published/demo-term/"
        assert public.goto(published).status == 404
        page.locator("#publish").click()
        page.get_by_role("dialog").get_by_role("button", name="Publish", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Published.")
        public.goto(published)
        expect(public.get_by_role("heading", name="Master timetable")).to_be_visible()
        expect(public.get_by_text("Data Structures", exact=True)).to_be_visible()

        slot(page, 0, 0).click()
        page.locator('[name="subject"]').fill("Browser draft override")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(slot(page, 0, 0)).to_contain_text("Browser draft override")
        public.reload()
        expect(public.get_by_text("Browser draft override")).to_have_count(0)

        page.locator("#publish").click()
        page.get_by_role("dialog").get_by_role("button", name="Publish", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Published.")
        for path in ("", "class/cse-a/", "teacher/sharma/"):
            public.goto(published + path)
            expect(public.get_by_text("Browser draft override")).to_be_visible()
        assert not errors, errors
        browser.close()

    print("Chromium workflows passed in separate coordinator and mobile viewer sessions.")


if __name__ == "__main__":
    run()
