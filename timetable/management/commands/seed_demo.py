from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from timetable.models import Workspace
from timetable.repository import read_draft, store_draft
from timetable.scheduling import DEFAULT_GRID


def demo():
    common = DEFAULT_GRID | {"periods": 7, "start": "09:00", "dur": 50, "gap": 10, "lunchAfter": 3, "lunchMins": 60}
    return {
        "academic_years": [{"id": "demo-academic-year", "name": "2026-27"}],
        "terms": [{"id": "demo-term", "name": "Semester II", "academic_year_id": "demo-academic-year"}],
        "branches": [{"id": "demo-cse-branch", "term_id": "demo-term", "name": "Computer Science"}],
        "groups": [{"id": "demo-cse", "branch_id": "demo-cse-branch", "year": "Second Year"}],
        "sections": [
            {"id": "cse-a", "group_id": "demo-cse", "name": "CSE-A", "settings": common, "home_room_id": None},
            {"id": "cse-b", "group_id": "demo-cse", "name": "CSE-B",
             "settings": common | {"start": "09:30", "dur": 60, "gap": 0}, "home_room_id": None},
        ],
        "teachers": [
            {"id": "sharma", "number": 101, "name": "Dr. A. Sharma", "department": "Computer Science"},
            {"id": "mehta", "number": 102, "name": "Prof. R. Mehta", "department": "Computer Science"},
            {"id": "singh", "number": 103, "name": "Dr. P. Singh", "department": "Mathematics"},
        ],
        "assignments": [
            {"id": key, "section_id": section, "teacher_id": teacher, "subject": subject,
             "weekly": weekly}
            for key, section, teacher, subject, weekly in [
                ("sharma-a", "cse-a", "sharma", "Data Structures", 3),
                ("sharma-b", "cse-b", "sharma", "Algorithms", 2),
                ("mehta-a", "cse-a", "mehta", "Computer Networks", 3),
                ("mehta-b", "cse-b", "mehta", "Systems Lab", None),
                ("singh-a", "cse-a", "singh", "Engineering Mathematics", None),
            ]
        ],
        "rooms": [{"id": "lab-204", "name": "Lab 204", "capacity": 36},
                  {"id": "room-102", "name": "Room 102", "capacity": 60}],
        "sessions": [
            {"id": key, "section_id": section, "day": day, "period": period, "span": span,
             "assignment_id": teacher, "room_id": room, "subject": "", "displaced": ""}
            for key, section, day, period, span, teacher, room in [
                ("intro", "cse-a", 0, 0, 1, "sharma-a", "room-102"),
                ("networks", "cse-a", 1, 1, 1, "mehta-a", None),
                ("maths", "cse-a", 2, 0, 1, "singh-a", None),
                ("shared-lab", "cse-b", 2, 3, 4, "mehta-b", "lab-204"),
                ("lab-block", "cse-a", 2, 3, 4, None, None),
                ("algorithms", "cse-b", 0, 3, 1, "sharma-b", "lab-204"),
            ]
        ],
    }


class Command(BaseCommand):
    help = "Populate an empty draft with two illustrative CSE sections."

    @transaction.atomic
    def handle(self, **options):
        workspace = Workspace.objects.select_for_update().get(pk=1)
        before = read_draft()
        if any(before.values()):
            raise CommandError("The draft already contains data.")
        store_draft(before, demo())
        workspace.revision += 1
        workspace.save(update_fields=["revision"])
        self.stdout.write(self.style.SUCCESS("Demo timetable loaded."))
