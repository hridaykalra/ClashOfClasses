from .actions import uid, value, weekly_target
from .legacy_v1 import convert_v1
from .repository import TABLES
from .scheduling import Problem, Schedule, as_candidate, clean_grid, index, integer
import re


def identity(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", raw):
        raise Problem("invalid_backup", "Invalid record ID in the backup.")
    return raw


def reference(raw, rows, label, optional=False):
    if raw is None and optional:
        return None
    if identity(raw) not in rows:
        raise Problem("invalid_backup", f"The backup references an unknown {label}.")
    return raw


def load_backup(data):
    legacy = data.get("format") != "clashofclasses"
    if legacy:
        data = legacy_backup(data)
    version = data.get("version", 1) if legacy else data.get("version")
    if type(version) is not int or version not in (1, 2):
        raise Problem("invalid_backup", "This backup version is unsupported.")
    raw = convert_v1(data["draft"]) if version == 1 else data["draft"]
    result = {}
    numbers = set()
    assignment_keys = set()
    for table in TABLES:
        rows = raw[table]
        if not isinstance(rows, list) or len(rows) > 20000:
            raise Problem("invalid_backup", "The backup contains an invalid record list.")
        clean = []
        seen = set()
        refs = {key: index(items) for key, items in result.items()}
        for row in rows:
            key = identity(row["id"])
            if key in seen:
                raise Problem("invalid_backup", "The backup repeats a record ID.")
            seen.add(key)
            rec = {"id": key}
            if table in ("academic_years", "terms", "branches", "sections", "teachers", "rooms"):
                rec["name"] = value(row["name"], "name", required=True)
            if table == "terms":
                rec["academic_year_id"] = reference(row["academic_year_id"], refs["academic_years"], "academic year")
            if table == "branches":
                rec["term_id"] = reference(row["term_id"], refs["terms"], "semester")
            if table == "groups":
                rec.update(branch_id=reference(row["branch_id"], refs["branches"], "branch"),
                           year=value(row["year"], "year", required=True))
            if table == "sections":
                rec.update(group_id=reference(row["group_id"], refs["groups"], "branch/year"),
                           settings=clean_grid(row["settings"]),
                           home_room_id=reference(row.get("home_room_id"), refs["rooms"], "home room", optional=True))
            if table == "teachers":
                number = integer(row["number"], 1, 2147483647, "Teacher number")
                if number in numbers:
                    raise Problem("invalid_backup", "The backup repeats a teacher number.")
                numbers.add(number)
                rec.update(number=number, department=value(row["department"], "department"))
            if table == "assignments":
                teacher = reference(row["teacher_id"], refs["teachers"], "teacher")
                section = reference(row["section_id"], refs["sections"], "class")
                if (teacher, section) in assignment_keys:
                    raise Problem("invalid_backup", "The backup repeats a class assignment.")
                assignment_keys.add((teacher, section))
                rec.update(teacher_id=teacher, section_id=section, weekly=weekly_target(row["weekly"]),
                           subject=value(row["subject"], "subject"))
            if table == "rooms":
                rec.update(capacity=integer(row["capacity"], 0, 100000, "Capacity"))
            if table == "sessions":
                section = reference(row["section_id"], refs["sections"], "class")
                assignment = reference(row["assignment_id"], refs["assignments"], "assignment", optional=True)
                room = reference(row["room_id"], refs["rooms"], "room", optional=True)
                displaced = value(row["displaced"], "displaced description", limit=500)
                span = integer(row["span"], 1, 16, "Block span")
                subject = value(row["subject"], "subject")
                if assignment and refs["assignments"][assignment]["section_id"] != section:
                    raise Problem("invalid_backup", "A session references an assignment in another class.")
                if not assignment and not displaced and (span == 1 or room or subject):
                    raise Problem("invalid_backup", "An empty block must span multiple periods and reserve no resources.")
                rec.update(section_id=section, assignment_id=assignment, room_id=room, displaced=displaced,
                           span=span, subject=subject, day=integer(row["day"], 0, 6, "Day"),
                           period=integer(row["period"], 0, 15, "Period"))
            clean.append(rec)
        result[table] = clean
    active = [s for s in result["sessions"] if not s["displaced"]]
    schedule = Schedule(dict(result, sessions=[]))
    for session in active:
        schedule.validate(as_candidate(session), override_workload=True)
        schedule.sessions.append(session)
    return result, legacy


def legacy_backup(data):
    if type(data.get("v", 1)) is not int or not 1 <= data.get("v", 1) <= 4:
        raise Problem("invalid_backup", "Unsupported prototype backup version.")
    draft = {key: [] for key in TABLES if key not in ("academic_years", "branches")}
    term = uid()
    draft["terms"].append({"id": term, "name": "Imported timetable"})
    for year in data["years"]:
        draft["groups"].append({"id": year["id"], "term_id": term, "branch": "Imported branch", "year": year["name"]})
    for teacher in data["teachers"]:
        draft["teachers"].append({
            "id": teacher["id"], "number": teacher["no"], "name": teacher["name"],
            "department": teacher.get("dept", ""),
        })
    teacher_rows = index(data["teachers"])
    for room in data.get("rooms", []):
        draft["rooms"].append({"id": room["id"], "name": room["name"], "capacity": room.get("capacity") or 0})
    for section in data["classes"]:
        grid = dict(section["settings"])
        grid["days"] = list(range(integer(grid["days"], 1, 7, "Days")))
        # The prototype treats a lunch positioned beyond its last period as disabled.
        if integer(grid["lunchAfter"], 0, 16, "Lunch position") > integer(grid["periods"], 1, 16, "Periods"):
            grid["lunchAfter"] = 0
        draft["sections"].append({"id": section["id"], "group_id": section["yearId"],
                                  "name": section["name"], "settings": grid})
        assignments = {}
        for teacher_id in section["roster"]:
            teacher = teacher_rows[teacher_id]
            a = uid()
            assignments[teacher_id] = a
            draft["assignments"].append({
                "id": a, "section_id": section["id"], "teacher_id": teacher_id,
                "subject": section.get("subjects", {}).get(teacher_id) or teacher.get("subject", ""),
                "weekly": section.get("need", {}).get(teacher_id),
            })
        for key, lecture in section["slots"].items():
            day, period = map(int, key.split("-"))
            room = lecture.get("room")
            if not room and lecture.get("note"):
                name = value(lecture["note"], "legacy room name", required=True)
                existing = next((r for r in draft["rooms"] if r["name"].casefold() == name.casefold()), None)
                if existing is None:
                    existing = {"id": uid(), "name": name, "capacity": 0}
                    draft["rooms"].append(existing)
                room = existing["id"]
            displaced = ""
            if day not in grid["days"] or period >= grid["periods"]:
                displaced = f"Legacy session outside the current grid / day {day + 1}, period {period + 1}"
            draft["sessions"].append({
                "id": uid(), "section_id": section["id"], "day": day, "period": period, "span": 1,
                "assignment_id": assignments[lecture["teacherId"]], "room_id": room,
                "subject": lecture.get("subject") or "", "displaced": displaced,
            })
    return {"draft": draft}
