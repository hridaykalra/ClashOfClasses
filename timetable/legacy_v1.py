"""Frozen conversion of the original flat term format."""
import re
from uuid import NAMESPACE_URL, uuid5


def split_term_name(name):
    match = re.fullmatch(r"(\d{4})\s*[-–—]\s*(\d{2}|\d{4})\s*[·:]\s*(.+)", name)
    if not match:
        return "Imported schedules", name.strip()
    start, end, semester = match.groups()
    return f"{start}-{end[-2:]}", semester.strip()


def convert_v1(draft):
    academic_years = {}
    terms = []
    for row in draft["terms"]:
        label, semester = split_term_name(row["name"])
        year = academic_years.get(label)
        if year is None:
            year = {"id": uuid5(NAMESPACE_URL, f"clashofclasses/legacy/year/{label}").hex, "name": label}
            academic_years[label] = year
        terms.append({"id": row["id"], "name": semester.strip(), "academic_year_id": year["id"]})
    branches = {}
    groups = []
    for row in draft["groups"]:
        key = row["term_id"], row["branch"]
        branch = branches.get(key)
        if branch is None:
            branch = {"id": uuid5(NAMESPACE_URL, f"clashofclasses/legacy/branch/{key!r}").hex,
                      "term_id": row["term_id"], "name": row["branch"]}
            branches[key] = branch
        groups.append({"id": row["id"], "branch_id": branch["id"], "year": row["year"]})
    return {
        **draft,
        "academic_years": list(academic_years.values()),
        "terms": terms,
        "branches": list(branches.values()),
        "groups": groups,
        "teachers": [{k: v for k, v in r.items() if k != "unavailable"} for r in draft["teachers"]],
        "assignments": [{k: v for k, v in r.items() if k not in ("details", "monthly")}
                        for r in draft["assignments"]],
    }
