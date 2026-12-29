from copy import deepcopy
from functools import wraps
import json

from django.contrib.auth.decorators import login_required, permission_required
from django.db import IntegrityError, OperationalError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .actions import ACTIONS, at, placement_candidate, require, section_for
from .backups import load_backup
from .models import Publication, UndoEntry, Workspace
from .publishing import class_grid, snapshot, weekly_grid
from .repository import read_draft, store_draft
from .scheduling import Problem, Schedule, check

PERMISSION = "timetable.coordinate_timetables"


def coordinator_api(view):
    @wraps(view)
    def secured(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"code": "sign_in", "message": "Sign in to continue."}, status=401)
        if not request.user.has_perm(PERMISSION):
            return JsonResponse({"code": "permission", "message": "Coordinator access is required."}, status=403)
        return view(request, *args, **kwargs)
    return never_cache(secured)


def payload(request):
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    return data


def invalid():
    return JsonResponse({"kind": "blocking", "code": "invalid", "message": "The submitted data is invalid."}, status=400)


def locked_workspace():
    return Workspace.objects.select_for_update().get(pk=1)


def workspace_state(workspace, draft=None):
    return {
        "revision": workspace.revision, "draft": read_draft() if draft is None else draft,
        "undo": UndoEntry.objects.exists(),
        "publications": {item.term_key: {"at": item.published_at.isoformat()} for item in Publication.objects.all()},
    }


@login_required
@permission_required(PERMISSION, raise_exception=True)
@never_cache
@require_GET
def workspace(request):
    return render(request, "timetable/workspace.html")


@coordinator_api
@require_GET
def state(request):
    with transaction.atomic():
        return JsonResponse(workspace_state(locked_workspace()))


@coordinator_api
@require_POST
def validate(request):
    try:
        data = payload(request)
        with transaction.atomic():
            ws = locked_workspace()
            draft = read_draft()
            schedule = Schedule(draft)
            section = section_for(draft, data)
            if data.get("lookup") is True:
                results = []
                for assignment in draft["assignments"]:
                    if assignment["section_id"] != section["id"]:
                        continue
                    candidate = placement_candidate(draft, data | {"assignment": assignment["id"]})
                    result = check(schedule, candidate)
                    if result["kind"] != "blocking":
                        results.append({"assignment": assignment["id"], "result": result})
                return JsonResponse({"revision": ws.revision, "teachers": results})
            results = {}
            for day in section["settings"]["days"]:
                for period in range(section["settings"]["periods"]):
                    target = at(draft, section["id"], day, period)
                    if target and target["period"] != period:
                        continue
                    candidate = placement_candidate(draft, data | {"day": day, "period": period})
                    results[f"{day}-{period}"] = check(schedule, candidate)
            return JsonResponse({"revision": ws.revision, "slots": results})
    except Problem as problem:
        return JsonResponse(problem.result, status=422)
    except (ValueError, KeyError, TypeError, AttributeError):
        return invalid()


@coordinator_api
@require_POST
def write(request):
    try:
        data = payload(request)
        with transaction.atomic():
            ws = locked_workspace()
            if type(data.get("revision")) is not int or data["revision"] != ws.revision:
                return JsonResponse({
                    "code": "stale", "kind": "blocking", "message": "Another edit changed the draft. The workspace was refreshed.",
                    "state": workspace_state(ws),
                }, status=409)
            action = data["action"]
            before = read_draft()
            if action == "publish":
                term = require(before["terms"], data["term"], "semester")
                Publication.objects.update_or_create(term_key=term["id"], defaults={
                    "revision": ws.revision + 1, "data": snapshot(before, term["id"]),
                })
                after, result = before, {"published": True}
            elif action == "undo":
                entry = UndoEntry.objects.order_by("-revision").first()
                if not entry:
                    raise Problem("undo_empty", "There is nothing to undo.")
                after, result = entry.draft, {}
                store_draft(before, after, replace=True)
                entry.delete()
            elif action == "restore":
                after, legacy = load_backup(data["backup"])
                if data.get("confirm") is not True:
                    return JsonResponse({"result": {
                        "preview": True, "message": ("Import prototype backup?" if legacy else "Restore this backup?"),
                        "affected": [
                            f"{len(after['academic_years'])} academic years, {len(after['terms'])} semesters, "
                            f"{len(after['sections'])} classes, "
                            f"{len(after['teachers'])} teachers and {len(after['sessions'])} sessions",
                            "The backup replaces the current draft across all academic years.",
                        ],
                    }})
                result = {"legacy": legacy}
            else:
                handler = ACTIONS.get(action)
                if handler is None:
                    raise Problem("invalid_action", "Unknown operation.")
                after = deepcopy(before)
                result = handler(after, data) or {}
                if result.get("preview"):
                    return JsonResponse({"result": result})
            if after != before and action != "undo":
                store_draft(before, after, replace=action == "restore")
                UndoEntry.objects.create(revision=ws.revision + 1, draft=before)
                expired = list(UndoEntry.objects.order_by("-revision").values_list("pk", flat=True)[60:])
                UndoEntry.objects.filter(pk__in=expired).delete()
            if after != before or action in ("publish", "undo"):
                ws.revision += 1
                ws.save(update_fields=["revision"])
            return JsonResponse({"state": workspace_state(ws, after), "result": result})
    except Problem as problem:
        return JsonResponse(problem.result, status=422)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, IntegrityError):
        return invalid()
    except OperationalError:
        return JsonResponse({"code": "retry", "message": "The database is busy. Retry the edit."}, status=503)


@coordinator_api
@require_GET
def backup(request):
    with transaction.atomic():
        locked_workspace()
        response = JsonResponse({"format": "clashofclasses", "version": 2, "draft": read_draft()})
    response["Content-Disposition"] = 'attachment; filename="clashofclasses-backup.json"'
    return response


def schedule_page(request, data, kind, item, *, draft=False, published_at=None):
    term = data["term"]
    title = "Master timetable"
    sections = data["sections"]
    sessions = data["sessions"]
    if kind in ("master", "class"):
        if kind == "class":
            sections = [s for s in sections if s["id"] == item]
            if not sections:
                raise Http404
        grids = [class_grid(
            section,
            [s for s in sessions if s["section_id"] == section["id"]],
            [b for b in data.get("blocks", []) if b["section_id"] == section["id"]],
        ) for section in sections]
        if kind == "class":
            title = grids[0].pop("title")
    else:
        if kind == "teacher":
            teacher = next((t for t in data["teachers"] if t["id"] == item), None)
            if not teacher:
                raise Http404
            title = teacher["name"]
            sessions = [s for s in sessions if s["teacher_id"] == item]
        else:
            room = next((r for r in data["rooms"] if r["id"] == item), None)
            if not room:
                raise Http404
            title = f"{room['name']} occupancy"
            sessions = [s for s in sessions if s["room_id"] == item]
        grids = [weekly_grid(sections, sessions)] if sessions else []
    return render(request, "timetable/schedule.html", {
        "term": term, "title": title, "draft": draft, "grids": grids,
        "published_at": published_at,
    })


@require_GET
@never_cache
def published(request, term, kind="master", item=None):
    if kind not in ("class", "teacher") and (kind != "master" or item is not None):
        raise Http404
    publication = get_object_or_404(Publication, term_key=term)
    return schedule_page(request, publication.data, kind, item, published_at=publication.published_at)


@login_required
@permission_required(PERMISSION, raise_exception=True)
@never_cache
@require_GET
def draft_preview(request, term, kind="master", item=None):
    if kind not in ("class", "teacher", "room") and (kind != "master" or item is not None):
        raise Http404
    with transaction.atomic():
        locked_workspace()
        draft = read_draft()
        if not any(t["id"] == term for t in draft["terms"]):
            raise Http404
        data = snapshot(draft, term, include_rooms=True)
    return schedule_page(request, data, kind, item, draft=True)
