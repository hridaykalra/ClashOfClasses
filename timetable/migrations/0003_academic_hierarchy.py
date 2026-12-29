import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("timetable", "0002_workspace")]
    operations = [
        migrations.CreateModel(
            name="AcademicYear",
            fields=[("id", models.CharField(max_length=64, primary_key=True, serialize=False)),
                    ("name", models.CharField(max_length=120))],
        ),
        migrations.CreateModel(
            name="Branch",
            fields=[("id", models.CharField(max_length=64, primary_key=True, serialize=False)),
                    ("name", models.CharField(max_length=120)),
                    ("term", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="timetable.academicterm"))],
        ),
        migrations.AddField(
            model_name="academicterm", name="academic_year",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to="timetable.academicyear"),
        ),
        migrations.RenameField(model_name="studygroup", old_name="branch", new_name="old_branch"),
        migrations.AddField(
            model_name="studygroup", name="branch",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to="timetable.branch"),
        ),
    ]
