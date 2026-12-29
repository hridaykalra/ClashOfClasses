from .scheduling import DAYS, Schedule, clock, format_time, interval, times


def snapshot(draft, term_id, *, include_rooms=False):
    term = next(t for t in draft["terms"] if t["id"] == term_id)
    academic_year = next(y for y in draft["academic_years"] if y["id"] == term["academic_year_id"])
    branches = {b["id"] for b in draft["branches"] if b["term_id"] == term_id}
    groups = {g["id"] for g in draft["groups"] if g["branch_id"] in branches}
    sections = [s for s in draft["sections"] if s["group_id"] in groups]
    ids = {s["id"] for s in sections}
    schedule = Schedule(draft)
    teacher_ids = {a["teacher_id"] for a in draft["assignments"] if a["section_id"] in ids}
    sessions = []
    blocks = []
    for session in schedule.sessions:
        if session["section_id"] not in ids or session["displaced"]:
            continue
        position = {
            "section_id": session["section_id"], "day_id": session["day"],
            "period": session["period"], "span": session["span"],
        }
        if not session["assignment_id"]:
            blocks.append(position)
            continue
        grid = schedule.sections[session["section_id"]]["settings"]
        start, end = interval(grid, session["day"], session["period"], session["span"])
        entry = schedule.location(session) | position | {
            "teacher_id": schedule.assignments[session["assignment_id"]]["teacher_id"],
            "start_minute": start, "end_minute": end,
        }
        if include_rooms:
            entry["room_id"] = schedule.session_room(session)
        sessions.append(entry)
    result = {
        "term": {"id": term["id"], "name": term["name"], "academic_year": academic_year["name"]},
        "sections": [{
            "id": s["id"], "name": s["name"], "branch": schedule.branches[schedule.groups[s["group_id"]]["branch_id"]]["name"],
            "year": schedule.groups[s["group_id"]]["year"],
            "days": [{"id": d, "label": DAYS[d]} for d in s["settings"]["days"]],
            "periods": [{"start": format_time(a), "end": format_time(b)} for a, b in times(s["settings"])],
            "lunch": s["settings"]["lunchAfter"] if s["settings"]["lunchMins"] else 0,
        } for s in sections],
        "teachers": [{"id": t["id"], "name": t["name"]} for t in draft["teachers"] if t["id"] in teacher_ids],
        "sessions": sessions,
        "blocks": blocks,
    }
    if include_rooms:
        result["rooms"] = [{"id": r["id"], "name": r["name"]} for r in draft["rooms"]]
    return result


def minutes_of(value):
    # Early publication snapshots used the 24-hour boundary value for midnight.
    return 1440 if value == "24:00" else clock(value)


def viewer_lesson(session, *, show_class=False):
    teacher_id = session["teacher_id"]
    hue = 0
    for character in teacher_id:
        hue = (hue * 31 + ord(character)) % 360
    return session | {
        "hue": hue,
        "class_label": f"{session['branch']} · {session['year']} · {session['section']}" if show_class else "",
    }


def class_grid(section, sessions, blocks):
    lunch = section.get("lunch", 0)
    if lunch >= len(section["periods"]):
        lunch = 0
    headers = []
    for position, period in enumerate(section["periods"], 1):
        headers.append({
            "number": position, "label": f"{format_time(minutes_of(period['start']))}–{format_time(minutes_of(period['end']))}",
        })
        if position == lunch:
            headers.append({"break": True})
    rows = []
    for day in section["days"]:
        occupied = {s["period"]: s for s in sessions if s["day_id"] == day["id"]}
        merged = {b["period"]: b["span"] for b in blocks if b["day_id"] == day["id"]}
        cells = []
        period = 0
        while period < len(section["periods"]):
            if lunch and period == lunch:
                cells.append({"break": True})
            session = occupied.get(period)
            span = session["span"] if session else merged.get(period, 1)
            cells.append({"session": viewer_lesson(session) if session else None, "span": span, "merged": span > 1})
            period += span
        rows.append({"day": day["label"], "cells": cells})
    return {"title": f"{section['branch']} · {section['year']} · {section['name']}",
            "headers": headers, "rows": rows, "minimum_width": 54 + 34 * bool(lunch) + 110 * len(section["periods"])}


def weekly_grid(sections, sessions):
    """Align a teacher or room's lectures by actual time across class grids."""
    slots = {}
    for session in sessions:
        start = session.get("start_minute")
        end = session.get("end_minute")
        start = minutes_of(session["start"]) if start is None else start
        end = minutes_of(session["end"]) if end is None else end
        slots[(session["day_id"], start, end)] = viewer_lesson(session, show_class=True)
    periods = sorted({(start, end) for _, start, end in slots})
    days = sorted({day["id"] for section in sections for day in section["days"]})
    return {
        "headers": [{"label": f"{format_time(start)}–{format_time(end)}"} for start, end in periods],
        "minimum_width": 54 + 132 * len(periods),
        "rows": [
            {"day": DAYS[day], "cells": [
                {"session": slots.get((day, start, end)), "span": 1} for start, end in periods
            ]}
            for day in days
        ] if periods else [],
    }
