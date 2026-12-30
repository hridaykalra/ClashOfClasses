# ClashOFClasses

ClashOFClasses is a Django and PostgreSQL app for college timetables. Coordinators build weekly schedules in a shared workspace and publish read-only schedules for students and staff.

- Organize classes by academic year, semester, branch and year.
- Set working days, lecture periods, lunch and a default room in Editor.
- Assign teachers and rooms in Maker. The app checks overlapping bookings and shows the conflicting class and time.
- Import teachers from the shared directory, set weekly targets, auto-fill lectures and merge periods for labs.
- Preview and print class, master and teacher grids. Students can search published classes and download a timetable PDF.
- Undo draft changes and export or restore JSON backups.

## Run locally

Copy `.env.example` to `.env`. Set a database password and Django secret, and set `DJANGO_DEBUG=1` for local HTTP. With Docker Compose installed, run:

```sh
docker compose up -d database
docker compose build web
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py create_coordinator coordinator
docker compose run --rm web python manage.py seed_demo  # optional
docker compose up -d web
```

Open [the local workspace](http://127.0.0.1:8000/) and sign in. Use **Views** to preview a semester and **Publish** when it’s ready to share.

See the [operations guide](docs/operations.md) for deployment, backups and tests. Released under the [MIT License](LICENSE).
