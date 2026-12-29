"""Verify room overrides, read-only grids, outside-click dismissal and print."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from browser import sign_in, slot
from browser_scope import manage, create


def run():
    base = os.environ["TIMETABLE_QA_URL"].rstrip("/")
    opts = {"headless": True}
    if executable := os.getenv("TIMETABLE_QA_CHROMIUM"):
        opts["executable_path"] = executable
    with sync_playwright() as play:
        browser = play.chromium.launch(**opts)
        context = browser.new_context(viewport={"width": 1440, "height": 950})
        page = context.new_page()
        sign_in(page, base, os.environ["TIMETABLE_QA_USER"], os.environ["TIMETABLE_QA_PASSWORD"])
        dialog = page.get_by_role("dialog")
        expect(slot(page, 0, 0).locator(".room-line")).to_have_text("Room 102")
        expect(page.locator("#placement-room")).to_have_count(0)
        expect(page.locator(".tm").filter(has_text="9:00 AM").first).to_be_visible()

        manage(page, "+ Branch", "Branch name", "Electronics", "Create branch")
        create(page, "Add year", "Year", "Third Year", "Create year")
        page.get_by_role("button", name="Editor", exact=True).click()
        create(page, "Add class", "Class or section name", "ECE-A", "Create class")
        expect(page.get_by_label("Lunch after period", exact=False)).to_have_value("4")
        expect(page.get_by_label("First period starts")).to_have_value("9:00 AM")

        page.get_by_label("Home room", exact=True).fill("210")
        page.get_by_role("button", name="Save home room").click()
        expect(page.locator("#status")).to_contain_text("Draft saved.")
        page.get_by_role("button", name="Maker", exact=True).click()

        page.get_by_role("button", name="+ Add new", exact=True).click()
        page.mouse.click(5, 5)
        expect(dialog).to_have_count(0)
        page.get_by_role("button", name="+ Add new", exact=True).click()
        dialog.get_by_label("Teacher name").fill("Prof. K. Das")
        dialog.get_by_label("Subject in this class").fill("Circuit Design")
        dialog.get_by_label("Weekly lecture target", exact=False).fill("2")
        dialog.get_by_role("button", name="Save", exact=True).click()
        page.get_by_role("button", name="Prof. K. Das Circuit Design").click()
        slot(page, 0, 0).click()
        expect(slot(page, 0, 0).locator(".room-line")).to_have_text("210")

        slot(page, 0, 0).click(button="right")
        expect(dialog.get_by_role("heading", name="Set lecture room")).to_be_visible()
        dialog.get_by_label("Room number").fill("102")
        dialog.get_by_role("button", name="Save room").click()
        expect(dialog.get_by_role("alert")).to_contain_text("Computer Science · Second Year · CSE-A")
        expect(dialog.get_by_role("alert")).to_contain_text("Semester II")
        expect(dialog.get_by_role("alert")).to_contain_text("9:00 AM")
        page.mouse.click(5, 5)
        expect(dialog).to_have_count(0)
        expect(slot(page, 0, 0).locator(".room-line")).to_have_text("210")

        slot(page, 0, 0).click(button="right")
        dialog.get_by_label("Room number").fill("212")
        dialog.get_by_role("button", name="Save room").click()
        expect(slot(page, 0, 0).locator(".room-line")).to_have_text("212")
        assert slot(page, 0, 0).locator(".room-line").evaluate("(room) => room.previousElementSibling.textContent") == "Prof. K. Das"
        page.get_by_role("button", name="Auto-fill", exact=True).click()
        expect(page.locator("#status")).to_contain_text("Placed 1 lecture")
        expect(page.locator(".slot.full .room-line").filter(has_text="210")).to_have_count(1)

        page.locator("#views").click()
        expect(dialog.get_by_role("link", name="Master timetable")).to_be_visible()
        expect(dialog.get_by_text("Public directory")).to_have_count(0)
        with page.expect_popup() as master_result:
            dialog.get_by_role("link", name="Master timetable").click()
        master = master_result.value
        expect(master.get_by_role("heading", name="Master timetable")).to_be_visible()
        expect(master.get_by_role("heading", name="Electronics · Third Year · ECE-A")).to_be_visible()
        expect(master.locator(".viewer-grid")).to_have_count(3)
        expect(master.get_by_text("Circuit Design", exact=True)).to_have_count(2)
        master.evaluate("window.print = () => window.printTriggered = true")
        master.get_by_role("button", name="Print", exact=True).click()
        assert master.evaluate("window.printTriggered")

        dialog.get_by_role("button", name="Teacher timetable").click()
        dialog.get_by_label("Search by name or ID number").fill("#101")
        expect(dialog.get_by_text("Dr. A. Sharma", exact=True)).to_be_visible()
        expect(dialog.get_by_text("Prof. K. Das", exact=True)).to_have_count(0)
        dialog.get_by_label("Search by name or ID number").fill("Das")
        with page.expect_popup() as teacher_result:
            dialog.get_by_role("link", name="Open timetable for Prof. K. Das").click()
        teacher = teacher_result.value
        expect(teacher.get_by_role("heading", name="Prof. K. Das")).to_be_visible()
        expect(teacher.locator(".viewer-grid")).to_have_count(1)
        expect(teacher.get_by_text("Data Structures", exact=True)).to_have_count(0)
        teacher.evaluate("window.print = () => window.printTriggered = true")
        teacher.get_by_role("button", name="Print", exact=True).click()
        assert teacher.evaluate("window.printTriggered")
        if output := os.getenv("TIMETABLE_QA_PRINT_DIR"):
            folder = Path(output)
            folder.mkdir(exist_ok=True, parents=True)
            master.pdf(path=folder / "master.pdf", prefer_css_page_size=True)
            teacher.pdf(path=folder / "teacher.pdf", prefer_css_page_size=True)
            master.screenshot(path=folder / "master.png", full_page=True)
        browser.close()
    print("Chromium room overrides, clash details, room defaults, teacher search, read-only grids and print passed.")


if __name__ == "__main__":
    run()
