from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.db import connection, connections
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase

from .actions import new_session, place
from .management.commands.seed_demo import demo
from .models import Publication, Workspace
from .repository import read_draft, store_draft
from .scheduling import Candidate, Problem, Schedule, auto_fill, check, overlaps


class SchedulingTests(SimpleTestCase):
    def setUp(self):
        self.draft = demo()

    def test_partial_overlap_and_adjacent_intervals(self):
        self.assertTrue(overlaps((540, 590), (570, 630)))
        self.assertFalse(overlaps((540, 590), (590, 630)))
        schedule = Schedule(self.draft)
        result = check(schedule, Candidate("cse-b", 0, 0, assignment="sharma-b"))
        self.assertEqual(result["code"], "teacher_collision")
        self.assertEqual(result["conflict"], {
            "branch": "Computer Science", "year": "Second Year", "section": "CSE-A",
            "semester": "Semester II", "academic_year": "2026-27",
            "day": "Mon", "start": "9:00 AM", "end": "9:50 AM", "subject": "Data Structures",
            "room": "Room 102", "teacher": "Dr. A. Sharma",
        })
        self.draft["sections"][1]["settings"]["start"] = "09:50"
        self.assertEqual(check(schedule, Candidate("cse-b", 0, 0, assignment="sharma-b"))["kind"], "valid")

    def test_final_period_blocks_entire_lab(self):
        self.draft["sessions"] = [new_session(Candidate("cse-b", 0, 6, assignment="mehta-b", room="lab-204"))]
        schedule = Schedule(self.draft)
        self.assertEqual(check(schedule, Candidate("cse-a", 0, 3, 4, "mehta-a"))["code"], "teacher_collision")
        self.assertEqual(check(schedule, Candidate("cse-a", 0, 3, 4, "sharma-a", "lab-204"))["code"], "room_collision")
        self.assertEqual(check(schedule, Candidate("cse-a", 0, 3, 3, "mehta-a"))["kind"], "valid")

    def test_ineligible_and_lunch(self):
        schedule = Schedule(self.draft)
        for candidate, code in [
            (Candidate("cse-b", 4, 0, assignment="singh-a"), "roster"),
            (Candidate("cse-a", 3, 2, 2, "mehta-a"), "crosses_lunch"),
        ]:
            self.assertEqual(check(schedule, candidate, override_workload=True)["code"], code)
        self.assertEqual(check(schedule, Candidate("cse-a", 4, 0, assignment="singh-a"))["kind"], "valid")

    def test_failed_move_preserves_source(self):
        before = deepcopy(self.draft)
        with self.assertRaises(Problem):
            place(self.draft, {"section": "cse-a", "day": 1, "period": 1, "source": "intro"})
        self.assertEqual(self.draft, before)

    def test_auto_fill_targets_existing_lab_and_blank_assignments(self):
        initial = deepcopy(self.draft["sessions"])
        result = auto_fill(self.draft, "cse-a", new_session, seed=12)
        self.assertEqual(result, {"placed": 4, "unmet": []})
        self.assertEqual(self.draft["sessions"][:len(initial)], initial)
        additions = self.draft["sessions"][len(initial):]
        self.assertEqual({s["assignment_id"] for s in additions}, {"sharma-a", "mehta-a"})
        self.assertEqual(len({(s["assignment_id"], s["day"]) for s in additions}), len(additions))
        self.assertFalse(any(s["assignment_id"] == "sharma-a" and s["day"] == 0 for s in additions))
        lab = next(s for s in self.draft["sessions"] if s["id"] == "lab-block")
        lab["assignment_id"] = "sharma-a"
        self.draft["assignments"][0]["weekly"] = 5
        later = auto_fill(self.draft, "cse-a", new_session, seed=12)
        self.assertFalse(any(s["assignment_id"] == "sharma-a" and s["day"] == 2 and s["span"] == 1
                             for s in self.draft["sessions"][len(initial) + len(additions):]))
        self.assertIn("unmet", later)


class CoordinatorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        store_draft(read_draft(), demo())
        cls.user = get_user_model().objects.create_user("coordinator", password="Test-only-coordinator_42")
        cls.user.user_permissions.add(Permission.objects.get(codename="coordinate_timetables"))
        cls.viewer = get_user_model().objects.create_user("viewer")

    def setUp(self):
        self.client.force_login(self.user)

    def write(self, action, **data):
        data.setdefault("revision", Workspace.objects.get(pk=1).revision)
        return self.client.post("/api/write/", {"action": action, **data}, content_type="application/json")

    def test_workspace_permissions_and_csrf(self):
        anonymous = Client()
        self.assertEqual(anonymous.get("/").status_code, 302)
        self.assertEqual(anonymous.get("/draft/demo-term/").status_code, 302)
        self.assertEqual(anonymous.post("/api/write/", {}).status_code, 401)
        self.assertEqual(anonymous.get("/api/backup/").status_code, 401)
        anonymous.force_login(self.viewer)
        self.assertEqual(anonymous.get("/").status_code, 403)
        self.assertEqual(anonymous.post("/api/write/", {}).status_code, 403)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.user)
        self.assertEqual(protected.post("/api/write/", {}).status_code, 403)
        self.assertContains(self.client.get("/"), "Teacher roster")

    def test_import_assignment_independence_and_stale_write(self):
        revision = Workspace.objects.get(pk=1).revision
        first = self.write("assignment", section="cse-b", teacher="singh", subject="Calculus", weekly=2)
        self.assertEqual(first.status_code, 200)
        assignments = read_draft()["assignments"]
        self.assertEqual(next(a["subject"] for a in assignments if a["id"] == "singh-a"), "Engineering Mathematics")
        self.assertTrue(any(a["section_id"] == "cse-b" and a["teacher_id"] == "singh" for a in assignments))
        stale = self.write("clear", revision=revision, id="intro")
        self.assertEqual(stale.status_code, 409)
        self.assertTrue(any(s["id"] == "intro" for s in stale.json()["state"]["draft"]["sessions"]))

    def test_workload_confirmation_cannot_override_collision(self):
        self.assertEqual(self.write("assignment", section="cse-a", teacher="sharma",
                                    subject="Data Structures", weekly=1).status_code, 200)
        data = {"section": "cse-a", "day": 3, "period": 0, "assignment": "sharma-a"}
        warning = self.write("place", **data)
        self.assertEqual(warning.json()["kind"], "warning")
        self.assertEqual(self.write("place", **data, override=True).status_code, 200)
        collision = self.write("place", **(data | {"day": 0}), override=True)
        self.assertEqual(collision.json()["code"], "occupied")

    def test_labs_validate_and_undo_atomically(self):
        before = read_draft()
        blocked = self.write("place", section="cse-a", day=2, period=3, assignment="sharma-a", room="lab-204")
        self.assertEqual(blocked.json()["code"], "room_collision")
        self.assertEqual(read_draft(), before)
        self.assertEqual(self.write("merge", section="cse-a", cells=[[0, 2], [0, 3]]).json()["code"], "crosses_lunch")
        self.assertEqual(self.write("place", section="cse-a", day=3, period=4, assignment="mehta-a").status_code, 200)
        placed = read_draft()
        self.assertEqual(self.write("undo").status_code, 200)
        self.assertEqual(read_draft(), before)
        self.assertNotEqual(placed, before)
        preview = self.write("unmerge", section="cse-b", cells=[[2, 3]]).json()["result"]
        self.assertTrue(preview["preview"])
        self.assertEqual(read_draft(), before)
        self.assertEqual(self.write("unmerge", section="cse-b", cells=[[2, 3]], confirm=True).status_code, 200)
        self.assertEqual(self.write("undo").status_code, 200)
        self.assertEqual(read_draft(), before)

    def test_settings_preview_displacement_and_undo(self):
        before = read_draft()
        settings = demo()["sections"][0]["settings"] | {"periods": 3}
        result = self.write("settings", section="cse-a", settings=settings)
        self.assertTrue(result.json()["result"]["preview"])
        self.assertEqual(read_draft(), before)
        response = self.write("settings", section="cse-a", settings=settings, confirm=True)
        self.assertEqual(response.json()["result"]["displaced"], 1)
        self.assertTrue(next(s["displaced"] for s in read_draft()["sessions"] if s["id"] == "lab-block"))
        self.write("undo")
        self.assertEqual(read_draft(), before)

    def test_legacy_preview_and_invalid_restore_leave_draft_intact(self):
        before = read_draft()
        invalid = self.write("restore", backup={"format": "clashofclasses", "version": 1, "draft": {}})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(read_draft(), before)
        grid = demo()["sections"][0]["settings"] | {"days": 5}
        legacy = {
            "v": 4, "years": [{"id": "old-year", "name": "Third Year"}],
            "teachers": [{"id": "old-teacher", "name": "Legacy Teacher", "no": 107}],
            "classes": [{"id": "old-section", "name": "Legacy A", "yearId": "old-year", "settings": grid,
                         "roster": ["old-teacher"], "need": {"old-teacher": 4}, "subjects": {"old-teacher": "ML"},
                         "slots": {"0-1": {"teacherId": "old-teacher", "subject": "Legacy override"}}}],
        }
        self.assertTrue(self.write("restore", backup=legacy).json()["result"]["preview"])
        self.assertEqual(read_draft(), before)
        self.assertEqual(self.write("restore", backup=legacy, confirm=True).status_code, 200)
        self.assertEqual(read_draft()["assignments"][0]["weekly"], 4)
        self.assertEqual(read_draft()["sessions"][0]["subject"], "Legacy override")
        self.write("undo")
        self.assertEqual(read_draft(), before)

    def test_hierarchy_scopes_and_separate_collision_domains(self):
        def add(action, returned, **data):
            response = self.write(action, **data)
            self.assertEqual(response.status_code, 200, response.content)
            return response.json()["result"][returned]

        first_year = add("academic_year", "academic_year", name="2024-25")
        second_year = add("academic_year", "academic_year", name="2025-26")
        semesters, branches, study_years, sections = [], [], [], []
        for academic_year in (first_year, second_year):
            semester = add("term", "term", academic_year=academic_year, name="Semester I")
            branch = add("branch", "branch", term=semester, name="Computer Science")
            group = add("group", "group", branch=branch, year="Second Year")
            section = add("section", "section", group=group, name="CSE-A")
            semesters.append(semester)
            branches.append(branch)
            study_years.append(group)
            sections.append(section)

        data = read_draft()
        actual_terms = {row["id"]: row["academic_year_id"] for row in data["terms"]}
        self.assertEqual([actual_terms[key] for key in semesters], [first_year, second_year])
        self.assertEqual(len(set(branches)), 2)
        self.assertEqual(len(set(study_years)), 2)
        self.assertEqual(len(set(sections)), 2)
        self.assertEqual(add("branch", "branch", term=semesters[0], name="computer science"), branches[0])

        for section in sections:
            response = self.write("assignment", section=section, teacher="sharma", subject="Independent grid", weekly=2)
            assignment = next(row for row in response.json()["state"]["draft"]["assignments"]
                              if row["section_id"] == section)
            self.assertEqual(self.write("place", section=section, day=0, period=0,
                                        assignment=assignment["id"], room="lab-204").status_code, 200)

        other_branch = add("branch", "branch", term=semesters[0], name="Electronics")
        other_year = add("group", "group", branch=other_branch, year="Second Year")
        other_section = add("section", "section", group=other_year, name="ECE-A")
        assignment = next(row for row in self.write("assignment", section=other_section, teacher="sharma").json()
                          ["state"]["draft"]["assignments"] if row["section_id"] == other_section)
        blocked = self.write("place", section=other_section, day=0, period=0, assignment=assignment["id"])
        self.assertEqual(blocked.json()["code"], "teacher_collision")
        self.assertEqual(blocked.json()["conflict"]["branch"], "Computer Science")
        self.assertEqual(self.write("publish", term=semesters[0]).status_code, 200)
        public = Client()
        self.assertContains(public.get(f"/published/{semesters[0]}/class/{sections[0]}/"), "2024-25")
        self.assertEqual(public.get(f"/published/{semesters[0]}/class/{sections[1]}/").status_code, 404)

    def test_old_backup_and_weekly_only_export(self):
        before = read_draft()
        old = deepcopy(before)
        old.pop("academic_years")
        old.pop("branches")
        old["terms"] = [{"id": "demo-term", "name": "2026–27 · Semester II"}]
        old["groups"] = [{"id": "demo-cse", "term_id": "demo-term",
                          "branch": "Computer Science", "year": "Second Year"}]
        old["teachers"][0]["unavailable"] = [{"day": 0, "from": 0, "to": 1440}]
        old["assignments"][0].update(monthly=12, details="Old notes")
        result = self.write("restore", backup={"format": "clashofclasses", "version": 1, "draft": old}, confirm=True)
        self.assertEqual(result.status_code, 200, result.content)
        backup = self.client.get("/api/backup/").json()
        self.assertEqual(backup["version"], 2)
        self.assertEqual(backup["draft"]["academic_years"][0]["name"], "2026-27")
        self.assertEqual(backup["draft"]["terms"][0]["id"], "demo-term")
        self.assertEqual(backup["draft"]["terms"][0]["name"], "Semester II")
        self.assertEqual(backup["draft"]["sessions"], before["sessions"])
        for name in ("unavailable", "monthly", "details"):
            self.assertTrue(all(name not in row for table in ("teachers", "assignments")
                                for row in backup["draft"][table]))
        self.assertEqual(self.write("restore", backup=backup, confirm=True).status_code, 200)
        self.assertEqual(read_draft(), backup["draft"])

    def test_home_room_and_override_applied_to_existing_and_new_lectures(self):
        response = self.write("home_room", section="cse-a", number="R-33")
        self.assertEqual(response.status_code, 200)
        data = read_draft()
        section = next(s for s in data["sections"] if s["id"] == "cse-a")
        room_id = section["home_room_id"]
        self.assertTrue(room_id)
        schedule = Schedule(data)
        sessions = {s["id"]: s for s in data["sessions"]}
        self.assertEqual(schedule.session_room(sessions["networks"]), room_id)
        self.assertIsNone(schedule.session_room(sessions["lab-block"]))
        self.assertEqual(schedule.session_room(sessions["intro"]), "room-102")
        self.assertEqual(self.write("lecture", id="intro", number="").status_code, 200)
        self.assertEqual(self.write("place", section="cse-a", day=3, period=0, assignment="sharma-a").status_code, 200)
        data = read_draft()
        new_session = next(s for s in data["sessions"] if s["section_id"] == "cse-a" and s["day"] == 3)
        self.assertIsNone(new_session["room_id"])
        self.assertEqual(Schedule(data).session_room(new_session), room_id)

    def test_room_timing_error_names_other_scope_and_is_atomic(self):
        self.assertEqual(self.write("place", section="cse-b", day=0, period=0, assignment="mehta-b").status_code, 200)
        before = read_draft()
        session = next(s for s in before["sessions"] if s["section_id"] == "cse-b" and s["period"] == 0)
        clash = self.write("lecture", id=session["id"], number="102")
        self.assertEqual(clash.status_code, 422)
        self.assertEqual(clash.json()["code"], "room_collision")
        self.assertEqual(clash.json()["conflict"]["section"], "CSE-A")
        self.assertIn("Computer Science", clash.json()["message"])
        self.assertIn("Semester II", clash.json()["message"])
        self.assertIn("9:00 AM", clash.json()["message"])
        self.assertEqual(read_draft(), before)
        self.assertEqual(self.write("home_room", section="cse-b", number="Room 102").status_code, 422)
        self.assertEqual(read_draft(), before)

    def test_room_conflict_crosses_branch_year_and_semester_in_same_academic_year(self):
        new_term = self.write("term", academic_year="demo-academic-year", name="Semester III").json()["result"]["term"]
        branch = self.write("branch", term=new_term, name="Electronics").json()["result"]["branch"]
        group = self.write("group", branch=branch, year="Third Year").json()["result"]["group"]
        section = self.write("section", group=group, name="ECE-A").json()["result"]["section"]
        assignment = next(a for a in self.write("assignment", section=section, teacher="mehta").json()
                          ["state"]["draft"]["assignments"] if a["section_id"] == section)
        state = self.write("home_room", section=section, number="102").json()["state"]
        self.assertEqual(next(s for s in state["draft"]["sections"] if s["id"] == section)["settings"]["lunchAfter"], 4)
        clash = self.write("place", section=section, day=0, period=0, assignment=assignment["id"])
        self.assertEqual(clash.json()["code"], "room_collision")
        self.assertEqual(clash.json()["conflict"]["semester"], "Semester II")
        self.assertEqual(self.write("place", section=section, day=0, period=1, assignment=assignment["id"]).status_code, 200)

    def test_readonly_views_have_grids_print_and_no_share_directory(self):
        master = self.client.get("/draft/demo-term/")
        self.assertContains(master, 'class="viewer-grid"', count=2)
        self.assertContains(master, 'id="print-schedule"')
        self.assertContains(master, "9:00 AM")
        self.assertContains(master, "Room 102")
        self.assertNotContains(master, "Timetable directory")
        teacher = self.client.get("/draft/demo-term/teacher/sharma/")
        self.assertContains(teacher, 'class="viewer-grid"', count=1)
        self.assertContains(teacher, "Data Structures")
        self.assertContains(teacher, "Algorithms")
        self.assertNotContains(teacher, "Computer Networks")

    def test_student_search_filters_only_published_class_timetables(self):
        self.write("publish", term="demo-term")
        demo = Publication.objects.get(term_key="demo-term").data
        earlier = deepcopy(demo)
        earlier["term"] = {"id": "previous-semester", "name": "2025–26 · Semester I"}
        earlier["sections"] = [earlier["sections"][0] | {"name": "ECE-A", "branch": "Electronics"}]
        Publication.objects.create(term_key="previous-semester", revision=1, data=earlier)
        self.write("lecture", id="intro", subject="Unpublished replacement")
        guest = Client()
        start = guest.get("/student/")
        self.assertContains(start, "Student timetables")
        self.assertNotContains(start, 'class="viewer-grid"')
        params = {"search": "1"}

        def count(expected):
            response = guest.get("/student/", params)
            self.assertContains(response, 'class="viewer-grid"', count=expected)
            self.assertNotContains(response, "Unpublished replacement")
            return response

        count(3)
        params["academic_year"] = "2025-26"
        self.assertContains(count(1), "Electronics")
        params["academic_year"] = "2026-27"
        count(2)
        params["semester"] = "Semester II"
        params["branch"] = "Computer Science"
        params["year"] = "Second Year"
        count(2)
        params["section"] = "CSE-A"
        self.assertContains(count(1), "Data Structures")
        params["semester"] = "Semester I"
        self.assertContains(count(0), "No published timetables match")
        self.assertEqual(guest.post("/student/").status_code, 405)

    def test_student_pdf_is_a_download_of_an_exact_published_class(self):
        guest = Client()
        url = "/published/demo-term/class/cse-a/pdf/"
        self.assertEqual(guest.get(url).status_code, 404)
        self.write("publish", term="demo-term")
        response = guest.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/pdf")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))
        self.assertEqual(guest.get("/published/demo-term/class/nonexistent/pdf/").status_code, 404)

    def test_demo_bootstrap_is_idempotent_and_preserves_existing_credentials(self):
        self.user.username = "fixture-coordinator"
        self.user.save(update_fields=["username"])
        with patch.dict("os.environ", {"CLASHOFCLASSES_DEMO_PASSWORD": "new-demo-test-password"}):
            call_command("bootstrap_demo", verbosity=0)
            call_command("bootstrap_demo", verbosity=0)
        model = get_user_model()
        account = model.objects.get(username="coordinator")
        self.assertTrue(account.check_password("new-demo-test-password"))
        self.assertTrue(account.has_perm("timetable.coordinate_timetables"))
        with patch.dict("os.environ", {"CLASHOFCLASSES_DEMO_PASSWORD": "different-demo-password"}):
            with self.assertRaises(CommandError):
                call_command("bootstrap_demo", verbosity=0)
        account.refresh_from_db()
        self.assertTrue(account.check_password("new-demo-test-password"))

    def test_publication_isolation_in_all_views(self):
        visitor = Client()
        paths = ["/published/demo-term/", "/published/demo-term/class/cse-a/", "/published/demo-term/teacher/sharma/"]
        self.assertEqual(visitor.get(paths[0]).status_code, 404)
        self.write("publish", term="demo-term")
        for path in paths:
            self.assertContains(visitor.get(path), "Data Structures")
        self.write("lecture", id="intro", subject="Private draft title", room="room-102")
        for path in paths:
            self.assertNotContains(visitor.get(path), "Private draft title")
        self.assertContains(self.client.get("/draft/demo-term/class/cse-a/"), "Private draft title")
        self.write("publish", term="demo-term")
        for path in paths:
            self.assertContains(visitor.get(path), "Private draft title")
        self.write("undo")
        self.assertContains(visitor.get(paths[0]), "Private draft title")


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class ConcurrentWriteTests(TransactionTestCase):
    def test_concurrent_same_revision_yields_one_commit(self):
        workspace, _ = Workspace.objects.get_or_create(pk=1)
        user = get_user_model().objects.create_superuser("concurrent", password="Test-only-coordinator_42")
        barrier = Barrier(2)

        def write(name):
            try:
                client = Client()
                client.force_login(user)
                barrier.wait(timeout=10)
                response = client.post("/api/write/", {"action": "academic_year", "revision": workspace.revision, "name": name},
                                       content_type="application/json")
                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, ["A", "B"]))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(len(read_draft()["academic_years"]), 1)
        self.assertEqual(Workspace.objects.get(pk=1).revision, workspace.revision + 1)
