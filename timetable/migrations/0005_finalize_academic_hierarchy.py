import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("timetable", "0004_migrate_academic_hierarchy")]
    operations = [
        migrations.AlterField(
            model_name="academicterm", name="academic_year",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="timetable.academicyear"),
        ),
        migrations.AlterField(
            model_name="studygroup", name="branch",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="timetable.branch"),
        ),
        migrations.RemoveField(model_name="studygroup", name="term"),
        migrations.RemoveField(model_name="studygroup", name="old_branch"),
        migrations.RemoveField(model_name="teacher", name="unavailable"),
        migrations.RemoveField(model_name="assignment", name="details"),
        migrations.RemoveField(model_name="assignment", name="monthly"),
    ]
