# ClashOFClasses roadmap and status

1. **Workspace and database migration complete.** Django sign-in, PostgreSQL models, demo data and Editor/Maker are in place. Chromium verified changing a section’s grid and reloading those settings.
2. **Manual scheduling complete.** Shared teacher identities, assignment import, room and teacher availability, movement and clash feedback are in place. Tests cover partial overlap, back-to-back periods, unchanged source assignments and blocked moves.
3. **Coordinator tools complete.** Selection, merged labs, workloads, auto-fill, displacement, atomic undo and validated backup restore are in place. Tests cover a collision affecting only the final period of a four-period lab, skipped blank quotas, per-day auto-fill limits, exact undo and legacy restore.
4. **Publication and deployment package complete.** Draft preview and stable anonymous schedules are in place. PostgreSQL and Chromium verified stale-write handling, draft isolation and publication updates. The app served the last published data under Gunicorn after a PostgreSQL restart. The Compose configuration validated locally. See the operations guide to deploy to an authorized Railway project or Docker host.

## Prototype parity checklist

- [x] Editor/Maker, academic year/semester/branch/year/class navigation and day settings
- [x] Class creation, rename, duplication, settings copy and deletion
- [x] Teacher numbers, roster search, assignment details and roster removal
- [x] Tap/drag placement, move, free-teacher lookup, conflict highlighting, rooms and lecture details
- [x] Clear, clear all, auto-fill and shared undo
- [x] Class, master, faculty and room views, plus print layouts
- [x] JSON export, validated restore and prototype backup conversion

Academic years now own their semesters. A semester owns its branches, a branch owns its years, and each year owns its classes. New scopes offer the next setup action. Teacher assignments use weekly targets only, and displaced sessions are visible in Maker.

The original HTML is retained with the local project materials. The workspace keeps its colors, timetable controls and direct Editor/Maker flow. Grid-changing edits preview affected sessions, and displaced sessions release time and room reservations.

## Verification

- PostgreSQL 16 · 19 tests passed in the room and read-only views regression suite, including concurrent writes, cross-branch clashes within a semester, isolation between academic years, and versioned backup restore.
- Chromium · separate coordinator and anonymous mobile viewer sessions passed. The original timetable workflows and the new hierarchy workflows were run in two rounds of two passes. Checks covered blank branch names, setup in either workspace mode, weekly auto-fill, click and touch dismissal, scope isolation, and publication. A final pass covered accessible selector labels and the default choice when empty and populated branches sit side by side.
- Deployment smoke check · Gunicorn served public and static responses after a PostgreSQL restart. Migration drift and Compose configuration checks passed. A PostgreSQL dump contained the published snapshot. Django’s deployment check reported two optional HSTS policy warnings covering subdomains and preload.
- Local update · The running instance on port 8766 was migrated. Comparison confirmed that existing session records and publication snapshots stayed unchanged.

Home-room defaults and per-lecture overrides now share the scheduling validator. Room clashes include the affected class scope and its actual time. The master and teacher views use read-only weekly grids and independent print controls.
