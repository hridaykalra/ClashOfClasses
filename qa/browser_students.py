"""Verify anonymous search, class previews and print choices on desktop and mobile."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def exercise(context, base, output, touch=False):
    guest = context.new_page()
    guest.goto(base + "/login/")
    guest.get_by_role("link", name="Student login", exact=True).click()
    expect(guest.get_by_role("heading", name="Student timetables")).to_be_visible()
    for key in ("academic_year", "semester", "branch", "year", "section"):
        expect(guest.locator(f"#student-{key}")).to_have_value("")
    expect(guest.locator(".student-result")).to_have_count(0)

    guest.get_by_label("Academic year", exact=True).select_option(label="2026-27")
    expect(guest.locator("#student-semester")).to_have_value("")
    expect(guest.locator("#student-semester option").filter(has_text="Semester I").filter(
        has_not_text="Semester II")).to_have_count(0)
    expect(guest.locator(".student-result")).to_have_count(0)
    guest.get_by_role("button", name="Search").click()
    expect(guest.locator(".student-result")).to_have_count(2)

    for field, label in (("Semester", "Semester II"), ("Branch", "Computer Science"),
                         ("Year", "Second Year"), ("Class or section", "CSE-A")):
        guest.get_by_label(field, exact=True).select_option(label=label)
    expect(guest.locator(".student-result")).to_have_count(2)
    guest.get_by_role("button", name="Search").click()
    expect(guest.locator(".student-result")).to_have_count(1)
    expect(guest.locator(".student-result .viewer-grid")).to_be_visible()
    assert guest.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

    preview = guest.locator("#student-preview")
    card = guest.locator(".student-result")
    card.get_by_role("link", name="Open timetable").click()
    expect(preview).to_be_visible()
    expect(preview.get_by_role("heading", name="Computer Science · Second Year · CSE-A")).to_be_visible()
    expect(preview.locator(".viewer-grid")).to_be_visible()
    preview.get_by_role("button", name="Print").click()
    choices = guest.locator("#student-print-options")
    expect(choices.get_by_role("button", name="Print via printer")).to_be_visible()
    expect(choices.get_by_role("link", name="Export as PDF")).to_be_visible()
    guest.evaluate("window.print = () => { window.requestedStudentPrint = true; }")
    choices.get_by_role("button", name="Print via printer").click()
    assert guest.evaluate("window.requestedStudentPrint && document.body.classList.contains('print-student-view')")
    if output:
        guest.pdf(path=Path(output).with_suffix(".printer.pdf"), prefer_css_page_size=True)
    guest.evaluate("window.dispatchEvent(new Event('afterprint'))")

    preview.get_by_role("button", name="Print").click()
    with guest.expect_download() as downloadable:
        choices.get_by_role("link", name="Export as PDF").click()
    if output:
        downloadable.value.save_as(output)
        assert Path(output).read_bytes().startswith(b"%PDF-")
    if touch:
        guest.touchscreen.tap(3, 3)
    else:
        guest.mouse.click(3, 3)
    expect(preview).not_to_be_visible()
    card.get_by_role("button", name="Print").click()
    expect(choices).to_be_visible()
    choices.get_by_role("button", name="Cancel").click()
    expect(preview).to_be_visible()


def run():
    base = os.environ["TIMETABLE_QA_URL"].rstrip("/")
    opts = {"headless": True}
    if executable := os.environ.get("TIMETABLE_QA_CHROMIUM"):
        opts["executable_path"] = executable
    with sync_playwright() as play:
        browser = play.chromium.launch(**opts)
        desktop = browser.new_context(viewport={"width": 1280, "height": 900})
        exercise(desktop, base, os.environ.get("TIMETABLE_QA_STUDENT_PDF"))
        desktop.close()
        pixel = {key: value for key, value in play.devices["Pixel 7"].items()
                 if key != "default_browser_type"}
        exercise(browser.new_context(**pixel), base, None, touch=True)
        compact = pixel | {"viewport": {"width": 320, "height": 640}}
        exercise(browser.new_context(**compact), base, None, touch=True)
        browser.close()
    print("Student search and preview, printer and PDF download passed in desktop and Android profiles.")


if __name__ == "__main__":
    run()
