from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .legacy_v1 import split_term_name
from .models import Publication
from .publishing import class_grid
from .timetable_pdf import render_class_pdf


FILTERS = (
    ("academic_year", "Academic year"),
    ("semester", "Semester"),
    ("branch", "Branch"),
    ("year", "Year"),
    ("section", "Class or section"),
)


def published_class_grid(data, section):
    identifier = section["id"]
    return class_grid(
        section,
        [s for s in data["sessions"] if s["section_id"] == identifier],
        [b for b in data.get("blocks", []) if b["section_id"] == identifier],
    )


@require_GET
@never_cache
def student_timetables(request):
    records = []
    for publication in Publication.objects.order_by("-published_at", "term_key"):
        data = publication.data
        term = data["term"]
        academic_year = term.get("academic_year")
        semester = term["name"]
        if not academic_year:
            academic_year, semester = split_term_name(semester)
        for section in data["sections"]:
            scope = {
                "academic_year": academic_year,
                "semester": semester,
                "branch": section["branch"],
                "year": section["year"],
                "section": section["name"],
            }
            records.append((scope, publication, section))

    selected = {key: request.GET.get(key, "").strip() for key, _ in FILTERS}
    searched = request.GET.get("search") == "1"
    catalog = [scope for scope, _, _ in records]
    fields = [{
        "name": key,
        "label": label,
        "value": selected[key],
        "options": sorted({scope[key] for scope in catalog}, key=str.casefold),
    } for key, label in FILTERS]

    page = None
    results = []
    if searched:
        matches = [
            record for record in records
            if all(not value or record[0][key] == value for key, value in selected.items())
        ]
        matches.sort(key=lambda record: tuple(record[0][key].casefold() for key, _ in FILTERS))
        page = Paginator(matches, 8).get_page(request.GET.get("page"))
        for scope, publication, section in page.object_list:
            results.append({
                "scope": scope,
                "grid": published_class_grid(publication.data, section),
                "url": reverse("published_item", args=[publication.term_key, "class", section["id"]]),
                "pdf_url": reverse("published_class_pdf", args=[publication.term_key, section["id"]]),
            })
    return render(request, "timetable/student.html", {
        "catalog": catalog,
        "fields": fields,
        "searched": searched,
        "results": results,
        "page": page,
    })


@require_GET
@never_cache
def published_class_pdf(request, term, item):
    publication = get_object_or_404(Publication, term_key=term)
    data = publication.data
    section = next((s for s in data["sections"] if s["id"] == item), None)
    if section is None:
        raise Http404
    pdf = render_class_pdf(published_class_grid(data, section), data["term"])
    name = slugify(section["name"], allow_unicode=True) or item
    return FileResponse(pdf, as_attachment=True, filename=f"timetable-{name}.pdf", content_type="application/pdf")
