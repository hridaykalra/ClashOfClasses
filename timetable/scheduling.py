"""The scheduling rules shared by placement, highlighting, lookup and auto-fill."""
from dataclasses import dataclass
import random
import re

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DEFAULT_GRID = {"days": [0, 1, 2, 3, 4], "start": "09:00", "periods": 6, "dur": 50,
                "gap": 10, "lunchAfter": 4, "lunchMins": 30}


class Problem(ValueError):
    def __init__(self, code, message, *, kind="blocking", conflict=None):
        super().__init__(message)
        self.result = {"code": code, "message": message, "kind": kind}
        if conflict:
            self.result["conflict"] = conflict


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise Problem("invalid", f"{label} must be a whole number between {low} and {high}.")
    return value


def clock(value):
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            hours, minutes = map(int, value.split(":"))
            return hours * 60 + minutes
        twelve = re.fullmatch(r"(0?[1-9]|1[0-2]):([0-5]\d)\s*([AP]M)", value, re.IGNORECASE)
        if twelve:
            hours, minutes, meridiem = twelve.groups()
            return (int(hours) % 12 + (12 if meridiem.upper() == "PM" else 0)) * 60 + int(minutes)
    raise Problem("invalid", "Enter a start time such as 9:00 AM or 1:15 PM.")


def hhmm(value):
    return f"{value // 60:02}:{value % 60:02}"


def format_time(value):
    hours = (value // 60) % 24
    return f"{hours % 12 or 12}:{value % 60:02} {'PM' if hours >= 12 else 'AM'}"


def times(grid):
    start = clock(grid["start"])
    answer = []
    for p in range(grid["periods"]):
        answer.append((start, start + grid["dur"]))
        start += grid["dur"] + grid["gap"]
        if p + 1 == grid["lunchAfter"]:
            start += grid["lunchMins"]
    return answer


def clean_grid(grid):
    days = grid["days"]
    if not isinstance(days, list) or not days or any(type(d) is not int or d not in range(7) for d in days):
        raise Problem("invalid", "Choose at least one working day.")
    periods = integer(grid["periods"], 1, 16, "Periods")
    result = {
        "days": sorted(set(days)), "start": hhmm(clock(grid["start"])), "periods": periods,
        "dur": integer(grid["dur"], 5, 240, "Minutes per period"),
        "gap": integer(grid["gap"], 0, 120, "Gap"),
        "lunchAfter": integer(grid["lunchAfter"], 0, 16, "Lunch after period"),
        "lunchMins": integer(grid["lunchMins"], 0, 180, "Lunch minutes"),
    }
    if times(result)[-1][1] > 1440:
        raise Problem("invalid", "The last period must end by midnight.")
    return result


def overlaps(a, b):
    return a[0] < b[1] and b[0] < a[1]


def interval(grid, day, start, span):
    end = start + span
    if day not in grid["days"] or start < 0 or span < 1 or end > grid["periods"]:
        raise Problem("outside_grid", "The block falls outside the working grid.")
    if grid["lunchMins"] and start < grid["lunchAfter"] < end:
        raise Problem("crosses_lunch", "A merged block cannot cross lunch.")
    slots = times(grid)
    return slots[start][0], slots[end - 1][1]


def room_key(name):
    label = " ".join(name.casefold().split())
    return label.removeprefix("room ")


def index(rows):
    return {row["id"]: row for row in rows}


@dataclass(frozen=True)
class Candidate:
    section: str
    day: int
    period: int
    span: int = 1
    assignment: str | None = None
    room: str | None = None
    subject: str = ""
    exclude: tuple = ()


class Schedule:
    def __init__(self, draft):
        self.sections = index(draft["sections"])
        self.groups = index(draft["groups"])
        self.branches = index(draft["branches"])
        self.terms = index(draft["terms"])
        self.academic_years = index(draft["academic_years"])
        self.assignments = index(draft["assignments"])
        self.teachers = index(draft["teachers"])
        self.rooms = index(draft["rooms"])
        self.room_keys = {key: room_key(room["name"]) for key, room in self.rooms.items()}
        self.sessions = draft["sessions"]

    def effective_room(self, section_id, assignment_id, override_id):
        if not assignment_id:
            return None
        return override_id or self.sections[section_id].get("home_room_id")

    def session_room(self, session):
        return self.effective_room(session["section_id"], session["assignment_id"], session["room_id"])

    def location(self, session):
        section = self.sections[session["section_id"]]
        group = self.groups[section["group_id"]]
        branch = self.branches[group["branch_id"]]
        start, end = interval(section["settings"], session["day"], session["period"], session["span"])
        assignment = self.assignments.get(session["assignment_id"], {})
        teacher = self.teachers.get(assignment.get("teacher_id"), {})
        room = self.rooms.get(self.session_room(session), {})
        term = self.terms[branch["term_id"]]
        return {
            "branch": branch["name"], "year": group["year"], "section": section["name"],
            "semester": term["name"], "academic_year": self.academic_years[term["academic_year_id"]]["name"],
            "day": DAYS[session["day"]], "start": format_time(start), "end": format_time(end),
            "subject": session["subject"] or assignment.get("subject", "") or "a lecture",
            "teacher": teacher.get("name", ""), "room": room.get("name", ""),
        }

    def validate(self, candidate, *, override_workload=False):
        section = self.sections[candidate.section]
        group = self.groups[section["group_id"]]
        branch = self.branches[group["branch_id"]]
        start_end = interval(section["settings"], candidate.day, candidate.period, candidate.span)
        assignment = self.assignments.get(candidate.assignment)
        if candidate.assignment is not None and (not assignment or assignment["section_id"] != candidate.section):
            raise Problem("roster", "Choose a teacher assigned to this class.")
        if candidate.room is not None and candidate.room not in self.rooms:
            raise Problem("room_missing", "This room is no longer available.")
        teacher = self.teachers[assignment["teacher_id"]] if assignment else None
        room_id = self.effective_room(candidate.section, candidate.assignment, candidate.room)
        room_match = self.room_keys.get(room_id)
        term = self.terms[branch["term_id"]]
        ordinary = 0
        for session in self.sessions:
            if session["id"] in candidate.exclude or session["displaced"]:
                continue
            same_section = session["section_id"] == candidate.section
            if same_section and session["assignment_id"] == candidate.assignment and session["span"] == 1:
                ordinary += 1
            if session["day"] != candidate.day:
                continue
            other = self.sections[session["section_id"]]
            other_group = self.groups[other["group_id"]]
            other_term = self.terms[self.branches[other_group["branch_id"]]["term_id"]]
            if other_term["academic_year_id"] != term["academic_year_id"]:
                continue
            if same_section and overlaps(
                (candidate.period, candidate.period + candidate.span),
                (session["period"], session["period"] + session["span"]),
            ):
                loc = self.location(session)
                label = f"{loc['teacher']} · {loc['subject']}" if loc["teacher"] else "Merged block"
                room = f", {loc['room']}" if loc["room"] else ""
                raise Problem(
                    "occupied",
                    f"{label} occupies {loc['branch']} · {loc['year']} · {loc['section']}, "
                    f"{loc['day']} {loc['start']}–{loc['end']}{room}. Empty it first.",
                    conflict=loc,
                )
            other_assignment = self.assignments.get(session["assignment_id"])
            same_teacher = (other_term["id"] == term["id"] and teacher and other_assignment
                            and teacher["id"] == other_assignment["teacher_id"])
            same_room = room_match and room_match == self.room_keys.get(self.session_room(session))
            if not (same_teacher or same_room):
                continue
            if not overlaps(start_end, interval(other["settings"], session["day"], session["period"], session["span"])):
                continue
            loc = self.location(session)
            who = (f"{loc['teacher']} is teaching" if same_teacher
                   else f"{loc['room']} clashes with")
            room = f", {loc['room']}" if same_teacher and loc["room"] else ""
            raise Problem(
                "teacher_collision" if same_teacher else "room_collision",
                f"{who} {loc['subject']} in {loc['branch']} · {loc['year']} · {loc['section']} "
                f"({loc['semester']}, {loc['academic_year']}), {loc['day']} {loc['start']}–{loc['end']}{room}.",
                conflict=loc,
            )
        if assignment and candidate.span == 1 and assignment["weekly"] is not None and not override_workload:
            if ordinary >= assignment["weekly"]:
                raise Problem("workload", f"This lecture exceeds the weekly target of {assignment['weekly']}.",
                              kind="warning")


def as_candidate(session, **changes):
    fields = {
        "section": session["section_id"], "assignment": session["assignment_id"],
        "room": session["room_id"], "day": session["day"], "period": session["period"],
        "span": session["span"], "subject": session["subject"], "exclude": (session["id"],),
    }
    return Candidate(**(fields | changes))


def check(schedule, candidate, **options):
    try:
        schedule.validate(candidate, **options)
    except Problem as problem:
        return problem.result
    return {"kind": "valid"}


def auto_fill(draft, section_id, create, seed=None):
    schedule = Schedule(draft)
    grid = schedule.sections[section_id]["settings"]
    rng = random.Random(seed)
    placed, unmet = 0, []
    assignments = [a for a in draft["assignments"] if a["section_id"] == section_id and a["weekly"] is not None]
    rng.shuffle(assignments)
    for assignment in assignments:
        active = [s for s in schedule.sessions if s["assignment_id"] == assignment["id"] and not s["displaced"]]
        days_taken = {s["day"] for s in active}
        demand = assignment["weekly"] - sum(s["span"] == 1 for s in active)
        candidates = [
            Candidate(section_id, day, period, assignment=assignment["id"])
            for day in grid["days"] if day not in days_taken for period in range(grid["periods"])
        ]
        candidates = [c for c in candidates if check(schedule, c)["kind"] == "valid"]
        rng.shuffle(candidates)
        for candidate in candidates:
            if demand <= 0:
                break
            if candidate.day in days_taken or check(schedule, candidate)["kind"] != "valid":
                continue
            schedule.sessions.append(create(candidate))
            days_taken.add(candidate.day)
            demand -= 1
            placed += 1
        if demand > 0:
            unmet.append({"teacher": schedule.teachers[assignment["teacher_id"]]["name"], "remaining": demand})
    return {"placed": placed, "unmet": unmet}
