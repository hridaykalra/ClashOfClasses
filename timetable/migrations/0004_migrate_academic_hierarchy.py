from django.db import migrations, models

from timetable.legacy_v1 import convert_v1


def migrate_hierarchy(apps, schema_editor):
    year_model = apps.get_model("timetable", "AcademicYear")
    term_model = apps.get_model("timetable", "AcademicTerm")
    branch_model = apps.get_model("timetable", "Branch")
    group_model = apps.get_model("timetable", "StudyGroup")
    undo_model = apps.get_model("timetable", "UndoEntry")
    workspace_model = apps.get_model("timetable", "Workspace")

    draft = convert_v1({
        "terms": list(term_model.objects.values("id", "name")),
        "groups": [
            {"id": row["id"], "term_id": row["term_id"], "branch": row["old_branch"], "year": row["year"]}
            for row in group_model.objects.values("id", "term_id", "old_branch", "year")
        ],
        "teachers": [],
        "assignments": [],
    })
    year_model.objects.bulk_create(year_model(**row) for row in draft["academic_years"])
    for row in draft["terms"]:
        term_model.objects.filter(pk=row["id"]).update(name=row["name"], academic_year_id=row["academic_year_id"])
    branch_model.objects.bulk_create(branch_model(**row) for row in draft["branches"])
    for row in draft["groups"]:
        group_model.objects.filter(pk=row["id"]).update(branch_id=row["branch_id"])
    for entry in undo_model.objects.iterator():
        entry.draft = convert_v1(entry.draft)
        entry.save(update_fields=["draft"])
    workspace_model.objects.update(revision=models.F("revision") + 1)


class Migration(migrations.Migration):
    dependencies = [("timetable", "0003_academic_hierarchy")]
    operations = [migrations.RunPython(migrate_hierarchy)]
