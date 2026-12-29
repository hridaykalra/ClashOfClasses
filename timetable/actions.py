from copy import deepcopy
from uuid import uuid4

from .scheduling import (
    DEFAULT_GRID, Candidate, Problem, Schedule, as_candidate, auto_fill,
    check, clean_grid, index, integer, interval, room_key,
)


def uid():
    return uuid4().hex


def require(rows, key, label):
    row = index(rows).get(key)
    if row is None:
        raise Problem("missing", f"Choose an existing {label}.")
    return row


def value(raw, label, *, limit=120, required=False):
    if not isinstance(raw, str) or len(raw.strip()) > limit or (required and not raw.strip()):
        raise Problem("invalid", f"Enter {label} (up to {limit} characters).")
    return raw.strip()


def weekly_target(weekly):
    return None if weekly is None else integer(weekly, 0, 112, "Weekly target")


def new_session(candidate):
    return {
        "id": uid(), "section_id": candidate.section, "day": candidate.day, "period": candidate.period,
        "span": candidate.span, "assignment_id": candidate.assignment, "room_id": candidate.room,
        "subject": candidate.subject, "displaced": "",
    }


def section_for(draft, data):
    return require(draft["sections"], data["section"], "class")


def at(draft, section, day, period):
    return next((s for s in draft["sessions"] if s["section_id"] == section and not s["displaced"]
                 and s["day"] == day and s["period"] <= period < s["period"] + s["span"]), None)


def placement_candidate(draft, data):
    section = section_for(draft, data)["id"]
    day = integer(data["day"], 0, 6, "Day")
    period = integer(data["period"], 0, 15, "Period")
    target = at(draft, section, day, period)
    source = None
    if data.get("source"):
        source = require(draft["sessions"], data["source"], "session")
        if source["section_id"] != section or not source["assignment_id"]:
            raise Problem("invalid_move", "Choose an assigned session from this class.")
    empty_block = target and not target["assignment_id"]
    span = source["span"] if source else 1
    exclude = [source["id"]] if source else []
    if empty_block and (not source or span in (1, target["span"])):
        period, span = target["period"], target["span"]
        exclude.append(target["id"])
    candidate = Candidate(
        section, day, period, span,
        source["assignment_id"] if source else data.get("assignment"),
        data.get("room") or (source["room_id"] if source and "room" not in data else None),
        source["subject"] if source else value(data.get("subject", ""), "subject"),
        tuple(exclude),
    )
    if not candidate.assignment:
        raise Problem("roster", "Select a teacher in this class roster.")
    return candidate


def place(draft, data):
    candidate = placement_candidate(draft, data)
    Schedule(draft).validate(candidate, override_workload=data.get("override") is True)
    session = new_session(candidate)
    if data.get("source"):
        session["id"] = data["source"]
    source = index(draft["sessions"]).get(data.get("source"))
    draft["sessions"][:] = [s for s in draft["sessions"] if s["id"] not in candidate.exclude]
    if source and source["span"] > 1 and not source["displaced"] and (
        source["day"], source["period"]
    ) != (candidate.day, candidate.period):
        draft["sessions"].append(new_session(Candidate(
            source["section_id"], source["day"], source["period"], source["span"],
        )))
        Schedule(draft).validate(as_candidate(session), override_workload=True)
    draft["sessions"].append(session)


def selection(draft, data):
    section = section_for(draft, data)
    cells = data["cells"]
    if not isinstance(cells, list) or not cells or len(cells) > 112:
        raise Problem("selection", "Select periods on the grid.")
    result = set()
    for day, period in cells:
        day = integer(day, 0, 6, "Day")
        period = integer(period, 0, 15, "Period")
        interval(section["settings"], day, period, 1)
        result.add((day, period))
    return section, sorted(result)


def merge(draft, data):
    section, cells = selection(draft, data)
    day, first = cells[0]
    span = len(cells)
    if span < 2 or cells != [(day, first + i) for i in range(span)]:
        raise Problem("selection", "Select consecutive periods on one day.")
    candidate = Candidate(section["id"], day, first, span)
    Schedule(draft).validate(candidate)
    draft["sessions"].append(new_session(candidate))


def empty(draft, data, *, unmerge=False):
    section, cells = selection(draft, data)
    selected = {s["id"] for day, period in cells if (s := at(draft, section["id"], day, period))}
    affected = [s for s in draft["sessions"] if s["id"] in selected and (not unmerge or s["span"] > 1)]
    if unmerge and not affected:
        raise Problem("selection", "Select a merged block to unmerge.")
    if unmerge and data.get("confirm") is not True and any(s["assignment_id"] for s in affected):
        return {"preview": True, "message": "Unmerging will clear the assigned lab and free its teacher and room.",
                "affected": impact(draft, affected)}
    for session in affected:
        clear_session(draft, session, retain_block=not unmerge)
    return {}


def clear_session(draft, session, *, retain_block=True):
    if not session["displaced"] and session["span"] > 1 and retain_block:
        session.update(assignment_id=None, room_id=None, subject="")
    else:
        draft["sessions"].remove(session)


def impact(draft, sessions):
    schedule = Schedule(draft)
    labels = []
    for session in sessions:
        if session["displaced"]:
            labels.append(session["displaced"])
            continue
        loc = schedule.location(session)
        name = loc["subject"] if session["assignment_id"] else "Empty merged block"
        labels.append(f"{loc['branch']} · {loc['year']} · {loc['section']} / "
                      f"{name} / {loc['day']} {loc['start']}–{loc['end']}")
    return labels


def revalidate(draft, old, candidates):
    active = draft["sessions"]
    ids = {row["id"] for row in candidates}
    draft["sessions"] = [s for s in active if s["id"] not in ids]
    schedule = Schedule(draft)
    affected = []
    old_sessions = index(old["sessions"])
    for session in candidates:
        result = check(schedule, as_candidate(session), override_workload=True)
        if result["kind"] == "blocking":
            previous = old_sessions[session["id"]]
            session["displaced"] = (impact(old, [previous])[0] + " — " + result["message"])[:500]
            affected.append(previous)
        draft["sessions"].append(session)
    return affected


def edit_settings(draft, data):
    old = deepcopy(draft)
    section = section_for(draft, data)
    settings = clean_grid(data["settings"]) if "settings" in data else section["settings"]
    group = require(draft["groups"], section["group_id"], "year")
    branch = require(draft["branches"], group["branch_id"], "branch")
    branches = {b["id"] for b in draft["branches"] if b["term_id"] == branch["term_id"]}
    groups = {g["id"] for g in draft["groups"] if g["branch_id"] in branches}
    changed = {s["id"] for s in draft["sections"]
               if s["id"] == section["id"] or (data.get("all") is True and s["group_id"] in groups)}
    candidates = [s for s in draft["sessions"] if s["section_id"] in changed and not s["displaced"]]
    affected = []
    previous_sections = index(old["sections"])
    shifted_ids = set()
    for session, label in zip(candidates, impact(old, candidates)):
        previous = previous_sections[session["section_id"]]["settings"]
        day, period, span = session["day"], session["period"], session["span"]
        try:
            shifted = interval(previous, day, period, span) != interval(settings, day, period, span)
        except Problem:
            shifted = True
        if shifted:
            affected.append(label)
            shifted_ids.add(session["id"])
    if affected and data.get("confirm") is not True:
        return {"preview": True, "message": "These sessions will change times or move to Displaced sessions.",
                "affected": affected}
    for row in draft["sections"]:
        if row["id"] in changed:
            row["settings"] = settings
    # Keep sessions whose actual interval stayed fixed before checking shifted ones.
    candidates.sort(key=lambda session: session["id"] in shifted_ids)
    displaced = revalidate(draft, old, candidates)
    return {"displaced": len(displaced)}


def save_assignment(draft, data):
    section = section_for(draft, data)["id"]
    explicit_teacher = data.get("teacher")
    profile = data.get("profile")
    if explicit_teacher:
        teacher = require(draft["teachers"], explicit_teacher, "teacher")
    else:
        if profile is None:
            raise Problem("invalid", "Enter the new teacher’s shared profile.")
        teacher = {"id": uid(), "number": max((t["number"] for t in draft["teachers"]), default=100) + 1}
        draft["teachers"].append(teacher)
    if profile is not None:
        teacher.update(name=value(profile["name"], "teacher name", required=True),
                       department=value(profile.get("department", ""), "department"))
    weekly = weekly_target(data.get("weekly"))
    assignment = next((a for a in draft["assignments"] if a["section_id"] == section
                       and a["teacher_id"] == teacher["id"]), None)
    if assignment is None:
        assignment = {"id": uid(), "section_id": section, "teacher_id": teacher["id"]}
        draft["assignments"].append(assignment)
    assignment.update(subject=value(data.get("subject", ""), "subject"), weekly=weekly)
    return {}


def remove_resource(draft, data, table):
    row = require(draft[table], data["id"], table.rstrip("s"))
    old = deepcopy(draft)
    key = {"assignments": "assignment_id", "rooms": "room_id", "sections": "section_id"}[table]
    sessions = [s for s in draft["sessions"] if s[key] == row["id"]]
    affected = impact(old, sessions)
    home_sections = [s for s in draft["sections"] if table == "rooms" and s.get("home_room_id") == row["id"]]
    if data.get("confirm") is not True:
        message = ("Delete this class and its timetable?" if table == "sections"
                   else "Remove this resource? Affected sessions will be listed as displaced.")
        if home_sections:
            message += " Classes using it as their home room will lose that default."
            affected.extend(f"{section['name']} · Home room" for section in home_sections)
        return {"preview": True, "message": message, "affected": affected}
    for section in home_sections:
        section["home_room_id"] = None
    if table == "sections":
        draft["assignments"][:] = [a for a in draft["assignments"] if a["section_id"] != row["id"]]
        draft["sessions"][:] = [s for s in draft["sessions"] if s["section_id"] != row["id"]]
    else:
        for session, label in zip(sessions, affected):
            session[key] = None
            session["displaced"] = (label + " — Resource removed.")[:500]
    draft[table].remove(row)
    return {"affected": affected}


def save_section(draft, data):
    if data.get("duplicate"):
        source = section_for(draft, data)
        section = dict(source, id=uid(), name=value(data["name"], "class name", required=True))
        copies = [dict(a, id=uid(), section_id=section["id"]) for a in draft["assignments"]
                  if a["section_id"] == source["id"]]
        draft["assignments"].extend(copies)
    elif data.get("section"):
        section = section_for(draft, data)
        section["name"] = value(data["name"], "class name", required=True)
        return {"section": section["id"]}
    else:
        group = require(draft["groups"], data["group"], "branch/year")
        section = {"id": uid(), "group_id": group["id"], "name": value(data["name"], "class name", required=True),
                   "settings": deepcopy(DEFAULT_GRID), "home_room_id": None}
    draft["sections"].append(section)
    return {"section": section["id"]}


def room_by_number(draft, raw):
    name = value(raw, "room number", limit=120)
    if not name:
        return None
    existing = next((r for r in draft["rooms"] if room_key(r["name"]) == room_key(name)), None)
    if existing is None:
        existing = {"id": uid(), "name": name, "capacity": 0}
        draft["rooms"].append(existing)
    return existing["id"]


def set_home_room(draft, data):
    section = section_for(draft, data)
    room = room_by_number(draft, data["number"])
    if room == section.get("home_room_id"):
        return {}
    section["home_room_id"] = room
    schedule = Schedule(draft)
    for session in draft["sessions"]:
        if (session["section_id"] == section["id"] and session["assignment_id"]
                and not session["room_id"] and not session["displaced"]):
            schedule.validate(as_candidate(session), override_workload=True)
    return {}


def edit_session(draft, data):
    session = require(draft["sessions"], data["id"], "session")
    if session["displaced"] or not session["assignment_id"]:
        raise Problem("invalid", "Choose an assigned session on the grid.")
    room = room_by_number(draft, data["number"]) if "number" in data else data.get("room", session["room_id"])
    subject = value(data.get("subject", session["subject"]), "subject")
    candidate = as_candidate(session, room=room, subject=subject)
    Schedule(draft).validate(candidate, override_workload=True)
    session.update(room_id=candidate.room, subject=candidate.subject)
    return {}


def clear_all(draft, data):
    section = section_for(draft, data)
    affected = [s for s in draft["sessions"] if s["section_id"] == section["id"]
                and not s["displaced"] and s["assignment_id"]]
    if data.get("confirm") is not True:
        return {"preview": True, "message": "Clear every lecture in this class?", "affected": impact(draft, affected)}
    for session in affected:
        clear_session(draft, session)
    return {}


def add_scope(draft, table, field, label, **parent):
    row = {field: label, **parent}
    match = next((item for item in draft[table] if item[field].casefold() == label.casefold()
                  and all(item[key] == val for key, val in parent.items())), None)
    if match:
        return match["id"]
    identifier = uid()
    draft[table].append({"id": identifier, **row})
    return identifier


def add_academic_year(draft, data):
    name = value(data["name"], "academic year", required=True)
    return {"academic_year": add_scope(draft, "academic_years", "name", name)}


def add_term(draft, data):
    year = require(draft["academic_years"], data["academic_year"], "academic year")
    name = value(data["name"], "semester", required=True)
    return {"term": add_scope(draft, "terms", "name", name, academic_year_id=year["id"])}


def add_branch(draft, data):
    term = require(draft["terms"], data["term"], "semester")
    name = value(data["name"], "branch", required=True)
    return {"branch": add_scope(draft, "branches", "name", name, term_id=term["id"])}


def add_group(draft, data):
    branch = require(draft["branches"], data["branch"], "branch")
    name = value(data["year"], "year", required=True)
    return {"group": add_scope(draft, "groups", "year", name, branch_id=branch["id"])}


def save_room(draft, data):
    existing = data.get("id")
    room = require(draft["rooms"], existing, "room") if existing else {"id": uid()}
    name = value(data["name"], "room number", required=True)
    if any(other["id"] != room["id"] and room_key(other["name"]) == room_key(name) for other in draft["rooms"]):
        raise Problem("room_exists", "That room number already exists.")
    room.update(name=name, capacity=integer(data["capacity"], 0, 100000, "Capacity"))
    if not existing:
        draft["rooms"].append(room)
    return {}


ACTIONS = {
    "academic_year": add_academic_year, "term": add_term, "branch": add_branch, "group": add_group, "section": save_section, "settings": edit_settings,
    "assignment": save_assignment, "room": save_room, "home_room": set_home_room, "place": place, "lecture": edit_session,
    "merge": merge, "unmerge": lambda d, p: empty(d, p, unmerge=True), "empty": empty,
    "clear": lambda d, p: clear_session(d, require(d["sessions"], p["id"], "session")),
    "clear_all": clear_all,
    "remove_assignment": lambda d, p: remove_resource(d, p, "assignments"),
    "remove_room": lambda d, p: remove_resource(d, p, "rooms"),
    "remove_section": lambda d, p: remove_resource(d, p, "sections"),
    "auto": lambda d, p: auto_fill(d, section_for(d, p)["id"], new_session, p.get("seed")),
}
