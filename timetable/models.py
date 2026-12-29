from django.db import models


class Workspace(models.Model):
    revision = models.PositiveBigIntegerField(default=0)

    class Meta:
        permissions = [("coordinate_timetables", "Can coordinate timetables")]


class Record(models.Model):
    id = models.CharField(primary_key=True, max_length=64)

    class Meta:
        abstract = True


class AcademicYear(Record):
    name = models.CharField(max_length=120)


class AcademicTerm(Record):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)


class Branch(Record):
    term = models.ForeignKey(AcademicTerm, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)


class StudyGroup(Record):
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE)
    year = models.CharField(max_length=120)


class Section(Record):
    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    settings = models.JSONField()
    home_room = models.ForeignKey("Room", on_delete=models.SET_NULL, null=True, blank=True)


class Teacher(Record):
    number = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=120)
    department = models.CharField(max_length=120, blank=True)


class Assignment(Record):
    section = models.ForeignKey(Section, on_delete=models.CASCADE)
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE)
    subject = models.CharField(max_length=120, blank=True)
    weekly = models.PositiveIntegerField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["section", "teacher"], name="one_assignment_per_teacher_section"),
        ]


class Room(Record):
    name = models.CharField(max_length=120)
    capacity = models.PositiveIntegerField(default=0)


class ScheduledSession(Record):
    section = models.ForeignKey(Section, on_delete=models.CASCADE)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, null=True)
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True)
    day = models.PositiveSmallIntegerField()
    period = models.PositiveSmallIntegerField()
    span = models.PositiveSmallIntegerField(default=1)
    subject = models.CharField(max_length=120, blank=True)
    displaced = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("day", "period", "id")


class UndoEntry(models.Model):
    revision = models.PositiveBigIntegerField(unique=True)
    draft = models.JSONField()


class Publication(models.Model):
    # Deliberately independent of the editable term and its resources.
    term_key = models.CharField(max_length=64, unique=True)
    revision = models.PositiveBigIntegerField()
    published_at = models.DateTimeField(auto_now=True)
    data = models.JSONField()
