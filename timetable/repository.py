from . import models

TABLES = {
    "academic_years": models.AcademicYear,
    "terms": models.AcademicTerm,
    "branches": models.Branch,
    "groups": models.StudyGroup,
    "rooms": models.Room,
    "sections": models.Section,
    "teachers": models.Teacher,
    "assignments": models.Assignment,
    "sessions": models.ScheduledSession,
}


def read_draft():
    return {key: list(model.objects.order_by("pk").values()) for key, model in TABLES.items()}


def store_draft(before, after, *, replace=False):
    """Persist normalized records inside the caller's transaction."""
    if replace:
        for model in reversed(TABLES.values()):
            model.objects.all().delete()
        before = {key: [] for key in TABLES}

    for key, model in reversed(TABLES.items()):
        keep = {row["id"] for row in after[key]}
        removed = [row["id"] for row in before[key] if row["id"] not in keep]
        if key == "sessions":
            # Updated sessions may stop referencing a removed assignment or room.
            new_rows = {row["id"]: row for row in after[key]}
            for row in before[key]:
                replacement = new_rows.get(row["id"])
                if replacement and any(row[f] != replacement[f] for f in ("assignment_id", "room_id")):
                    removed.append(row["id"])
        if removed:
            model.objects.filter(pk__in=removed).delete()

    for key, model in TABLES.items():
        old = {row["id"]: row for row in before[key]}
        for row in after[key]:
            if row != old.get(row["id"]):
                model.objects.update_or_create(pk=row["id"], defaults={k: v for k, v in row.items() if k != "id"})
