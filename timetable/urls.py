from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import student_views, views

urlpatterns = [
    path("", views.workspace, name="workspace"),
    path("login/", LoginView.as_view(), name="login"),
    path("student/", student_views.student_timetables, name="student_timetables"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("api/state/", views.state, name="state"),
    path("api/validate/", views.validate, name="validate"),
    path("api/write/", views.write, name="write"),
    path("api/backup/", views.backup, name="backup"),
    path("draft/<slug:term>/", views.draft_preview, name="draft_master"),
    path("draft/<slug:term>/<slug:kind>/<slug:item>/", views.draft_preview, name="draft_item"),
    path("published/<slug:term>/class/<slug:item>/pdf/", student_views.published_class_pdf, name="published_class_pdf"),
    path("published/<slug:term>/", views.published, name="published_master"),
    path("published/<slug:term>/<slug:kind>/<slug:item>/", views.published, name="published_item"),
]
