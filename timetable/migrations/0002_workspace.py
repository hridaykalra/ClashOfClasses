from django.db import migrations


def create_workspace(apps, schema_editor):
    apps.get_model("timetable", "Workspace").objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("timetable", "0001_initial")]
    operations = [migrations.RunPython(create_workspace, migrations.RunPython.noop)]
