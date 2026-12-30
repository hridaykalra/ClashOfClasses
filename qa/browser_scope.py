"""Browser checks for isolated academic scopes and placement in a fresh class."""
import os

from playwright.sync_api import expect, sync_playwright

from browser import select_demo_scope


def choose(page, field, label):
    page.locator(f"#{field}").select_option(label=label)


def create(page, open_label, field, value, submit):
    page.get_by_role("button", name=open_label, exact=True).click()
    dialog = page.get_by_role("dialog")
    name = dialog.get_by_label(field, exact=True)
    expect(name).to_have_value("")
    dialog.get_by_role("button", name=submit, exact=True).click()
    expect(dialog).to_be_visible()
    name.fill(value)
    dialog.get_by_role("button", name=submit, exact=True).click()
    expect(dialog).to_have_count(0)


def manage(page, label, field, value, submit):
    page.get_by_role("button", name="Manage classes", exact=True).click()
    create(page, label, field, value, submit)


def empty_scope(page, expected):
    for mode in ("Editor", "Maker"):
        page.get_by_role("button", name=mode, exact=True).click()
        expect(page.locator("#workspace")).to_contain_text(expected)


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
        desktop = browser.new_context(viewport={"width": 1400, "height": 900})
        page = desktop.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        page.get_by_label("Username").fill(username)
        page.get_by_label("Password").fill(password)
        page.get_by_role("button", name="Sign in", exact=True).click()
        select_demo_scope(page)

        manage(page, "+ Academic year", "Academic year name", "2024-25", "Create academic year")
        empty_scope(page, "This academic year has no semesters yet.")
        create(page, "Add semester", "Semester name", "Semester I", "Create semester")
        empty_scope(page, "This semester has no branches yet.")
        create(page, "Add branch", "Branch name", "Engineering", "Create branch")
        empty_scope(page, "This branch has no years yet.")
        create(page, "Add year", "Year", "First Year", "Create year")
        empty_scope(page, "This year has no classes yet.")
        page.get_by_role("button", name="Editor", exact=True).click()
        create(page, "Add class", "Class or section name", "A", "Create class")
        expect(page.get_by_role("heading", name="Editor · Day structure")).to_be_visible()
        expect(page.get_by_label("Periods per day")).to_have_value("6")
        page.get_by_role("button", name="Maker", exact=True).click()
        expect(slot(page, 0, 5)).to_be_visible()

        page.get_by_role("button", name="+ Add new", exact=True).click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_text("Destination · 2024-25 · Semester I · Engineering · First Year · A")).to_be_visible()
        for removed in ("unavailable", "monthly", "details"):
            expect(dialog.locator(f'[name="{removed}"]')).to_have_count(0)
        dialog.get_by_label("Teacher name").fill("Scope Test Teacher")
        dialog.get_by_label("Subject in this class").fill("Scope Test Subject")
        dialog.get_by_label("Weekly lecture target (optional)").fill("3")
        dialog.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("#roster-list")).to_contain_text("Scope Test Teacher")

        slot(page, 0, 5).click()
        expect(dialog.get_by_role("heading", name="Free teachers · Mon P6")).to_be_visible()
        dialog.get_by_text("Scope Test Teacher", exact=True).click()
        expect(dialog).to_be_visible()
        page.mouse.click(5, 5)
        expect(dialog).to_have_count(0)
        slot(page, 0, 5).click()
        dialog.get_by_role("button", name="Place", exact=True).click()
        expect(slot(page, 0, 5)).to_contain_text("Scope Test Subject")

        page.get_by_role("button", name="Auto-fill", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Placed 2 lecture(s).")
        expect(page.locator(".slot.full").filter(has_text="Scope Test Subject")).to_have_count(3)
        days = page.locator(".slot.full").filter(has_text="Scope Test Subject").evaluate_all(
            "(slots) => slots.map((slot) => slot.dataset.d)"
        )
        assert len(set(days)) == 3

        page.get_by_role("button", name="Editor", exact=True).click()
        page.get_by_label("Periods per day").fill("5")
        page.get_by_role("button", name="Save settings", exact=True).click()
        dialog.get_by_role("button", name="Confirm", exact=True).click()
        expect(slot(page, 0, 5)).to_have_count(0)
        expect(page.get_by_role("heading", name="Displaced sessions", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Maker", exact=True).click()
        expect(page.get_by_role("heading", name="Displaced sessions", exact=True)).to_be_visible()

        first_semester = page.locator("#term").input_value()
        first_class = page.locator("#section").input_value()
        page.locator("#publish").click()
        dialog.get_by_role("button", name="Publish", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Published.")

        manage(page, "+ Branch", "Branch name", "Aeronautics", "Create branch")
        expect(page.locator("#workspace")).to_contain_text("This branch has no years yet.")
        manage(page, "+ Academic year", "Academic year name", "2025-26", "Create academic year")
        expect(page.locator("#term")).to_be_disabled()
        create(page, "Add semester", "Semester name", "Semester I", "Create semester")
        expect(page.locator("#branch")).to_be_disabled()
        create(page, "Add branch", "Branch name", "Engineering", "Create branch")
        expect(page.locator("#year")).to_be_disabled()
        create(page, "Add year", "Year", "First Year", "Create year")
        expect(page.locator("#section")).to_be_disabled()
        create(page, "Add class", "Class or section name", "A", "Create class")
        expect(page.locator("#roster-list")).not_to_contain_text("Scope Test Teacher")
        expect(page.locator(".slot.full")).to_have_count(0)
        second_class = page.locator("#section").input_value()
        assert first_class != second_class
        assert first_semester != page.locator("#term").input_value()

        manage(page, "+ Semester", "Semester name", "Semester II", "Create semester")
        expect(page.locator("#branch")).to_be_disabled()
        choose(page, "term", "Semester I")
        expect(page.locator("#branch")).to_have_value("")
        choose(page, "branch", "Engineering")
        choose(page, "year", "First Year")
        choose(page, "section", "A")
        expect(page.locator("#section")).to_have_value(second_class)
        choose(page, "academic-year", "2024-25")
        for field, label in (("term", "Semester I"), ("branch", "Engineering"),
                             ("year", "First Year"), ("section", "A")):
            choose(page, field, label)
        expect(page.locator("#section")).to_have_value(first_class)
        expect(page.get_by_role("combobox", name="Branch", exact=True).locator("option:checked")).to_have_text("Engineering")
        expect(page.locator("#roster-list")).to_contain_text("Scope Test Teacher")
        page.reload()
        expect(page.locator("#section")).to_have_value(first_class)

        mobile_editor = browser.new_context(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
            storage_state=desktop.storage_state(),
        )
        touch = mobile_editor.new_page()
        touch.goto(base)
        for field, label in (("academic-year", "2024-25"), ("term", "Semester I"),
                             ("branch", "Engineering"), ("year", "First Year"), ("section", "A")):
            choose(touch, field, label)
        expect(touch.locator("#section")).to_have_value(first_class)
        touch.locator(".slot:not(.full)").first.tap()
        expect(touch.get_by_role("heading", name="Free teachers", exact=False)).to_be_visible()
        touch.touchscreen.tap(4, 4)
        expect(touch.get_by_role("dialog")).to_have_count(0)

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        guest = mobile.new_page()
        response = guest.goto(f"{base}/published/{first_semester}/class/{first_class}/")
        assert response and response.ok
        expect(guest.get_by_text("2024-25 · Semester I", exact=False)).to_be_visible()
        response = guest.goto(f"{base}/published/{first_semester}/class/{second_class}/")
        assert response and response.status == 404
        assert not errors, errors
        browser.close()

    print("Chromium academic hierarchy, weekly targets, pop-up dismissal, Editor/Maker and publication passed.")


if __name__ == "__main__":
    run()
