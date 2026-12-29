# ClashOFClasses

A Django timetable workspace for college coordinators, backed by PostgreSQL. Django serves coordinator pages and read-only published class, teacher and master timetables from the same app.

## Start locally with PostgreSQL

Install Docker with Compose. Copy and edit the environment file. For this local HTTP workflow set `DJANGO_DEBUG=1` and replace both placeholder secrets.

```sh
cp .env.example .env
docker compose build
docker compose up -d database
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py create_coordinator yourname
docker compose run --rm web python manage.py seed_demo  # optional, empty draft only
docker compose up -d web
```

Open [the local workspace](http://127.0.0.1:8000/) and sign in with the account you created. The demo has two CSE sections with overlapping period grids, a shared roster and a four-period afternoon practical.

For native development, use Python 3.11 or later, create a virtual environment, and install `requirements.txt`. Set `DJANGO_DEBUG=1` and the `POSTGRES_*` environment variables for a local PostgreSQL database. Run the same Django commands directly, then `python manage.py runserver`. For a quick single-user demo only, add `TIMETABLE_SQLITE=1` to use an on-disk SQLite database. PostgreSQL is required for coordinator concurrency guarantees.

## Coordinator guide

1. Select Academic year, Semester, Branch, Year and Class. Each selector lists records under its selected parent. **Manage classes** creates those records, and an empty workspace offers the next setup action. **Editor** changes days, duration, gaps, lunch and the class home room. New classes start with lunch after period 4. Existing classes keep their saved lunch period. Review the preview before applying changes to existing sessions. In **Maker**, a displaced lesson appears below the grid with its old location and reason. An eligible teacher can be rescheduled from that list.
2. Use **Add new** or **Import** in the teacher roster. An imported teacher keeps their college-wide identity. Pick a source assignment when there are several and edit the destination subject or target before saving. Shared teacher fields are grouped separately. Enter an optional whole-number weekly lecture target for auto-fill.
3. In **Maker**, drag a teacher or tap their name and then a slot. Lectures inherit their class’s home room. Right-click a booked lecture to override its room, or open **Lecture details → Set room** on touch. Clear the override to return to the home room. Room clashes show the other class, branch, year, semester and time. Green, red and amber slots indicate valid placement, blocking clashes and workload warnings. Click an unarmed empty slot for free teachers. Click or tap outside the list to dismiss it. Select a placed lecture to edit its subject, move it, or clear it.
4. Ctrl+click, Cmd+click or use **Select periods** to select consecutive cells in one day. **Merge** creates an empty lab block. A single drop assigns the whole block. **Empty** clears the lab assignment and keeps the block. **Unmerge** removes the block and confirms before clearing an assigned lab.
5. **Auto-fill** fills ordinary periods for teachers with weekly demand. It puts at most one session per teacher per day in the selected class and reports unmet demand. **Undo** reverses the latest draft change, including a bulk run, and is shared by coordinators.
6. **Views** opens read-only master and teacher timetables. The master shows each class’s weekly grid. Search the teacher picker by name or display number. Both views use 12-hour time and offer **Print**. **Publish** updates the semester’s read-only schedules together. Existing published addresses continue to work.

## Deploy on Railway

Create an empty application service and a PostgreSQL service in the same Railway project. Use the app service's Dockerfile and set its public domain's target port to 8000. Link this source directory with `railway link` and deploy it with `railway up --service clashofclasses`, using your app service's name.

Set these on the app service. Reference the private PostgreSQL service and use a new Django secret. Replace `Postgres` with the database service name and `your-app.up.railway.app` with the generated hostname.

```dotenv
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<random service secret>
DJANGO_ALLOWED_HOSTS=your-app.up.railway.app
DJANGO_CSRF_ORIGINS=https://your-app.up.railway.app
POSTGRES_HOST=${{Postgres.PGHOST}}
POSTGRES_PORT=${{Postgres.PGPORT}}
POSTGRES_DB=${{Postgres.PGDATABASE}}
POSTGRES_USER=${{Postgres.PGUSER}}
POSTGRES_PASSWORD=${{Postgres.PGPASSWORD}}
```

The Docker startup script runs database migrations on Railway before starting Gunicorn. Once deployed, run `railway ssh --service clashofclasses` and then `python manage.py create_coordinator coordinator` inside the service. For the demo, also run `python manage.py seed_demo` on a fresh database, sign in at `/login/` and choose **Publish** for the demo semester. Its published master timetable is at `/published/demo-term/`.

[Railway deployment guide](https://docs.railway.com/cli/deploying) · [Pre-deploy commands](https://docs.railway.com/deployments/pre-deploy-command)

## Deploy on a Docker host

Provision a persistent PostgreSQL database and an HTTPS hostname. Use the Compose commands above on the host with `DJANGO_DEBUG=0`, a generated `DJANGO_SECRET_KEY`, a strong database password, the public hostname in `DJANGO_ALLOWED_HOSTS`, and its HTTPS origin in `DJANGO_CSRF_ORIGINS`. Skip the demo seed for a real timetable. For managed PostgreSQL, set `POSTGRES_HOST` and `POSTGRES_PORT` directly on the application service and run the migration command against that database.

Terminate HTTPS at a trusted reverse proxy forwarding to `127.0.0.1:8000`. Have it replace `X-Forwarded-Proto` with the actual client scheme and preserve the public `Host`. The shipped Compose port only binds to loopback. The application image collects static assets at build time and serves them with WhiteNoise. Back up PostgreSQL before upgrading. Apply migrations before starting a new app version. The hierarchy migration splits recognized labels such as “2026–27 · Semester II” into an academic year and semester. Other older semester names are grouped under “Imported schedules”. Existing class IDs, placements and public links carry forward. Use `python manage.py check --deploy` with the production environment. The default HSTS policy applies to the app hostname. The check reports optional subdomain and preload settings, which depend on the production domain’s HTTPS policy.

Create additional coordinator accounts with `create_coordinator`, or use `grant_coordinator` for an existing Django user. Public schedule readers need no account. Anyone with a published URL can access that semester’s published schedules.

### Backups

**Tools → Export JSON** downloads the complete draft, including displaced sessions. **Restore JSON** validates and previews the replacement before it commits. Prototype backups are converted to a semester under “Imported schedules” with an “Imported branch” label. Existing weekly targets, teachers and lecture overrides are preserved. A legacy backup containing an active conflict is rejected with the conflict details.

Back up PostgreSQL separately to retain accounts, revisions, published schedules and undo history. For Compose, run the following commands from the project directory.

```sh
docker compose exec -T database sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > clashofclasses.dump
pg_restore --list clashofclasses.dump
```

Store the dump securely. Restore and verify it in a fresh PostgreSQL database before directing an application to it.

## Verification

Run `python manage.py test` with the PostgreSQL connection configured. For the container use `docker compose run --rm web python manage.py test`. The database user needs permission to create and drop the disposable Django test database. `DJANGO_DEBUG=1 TIMETABLE_SQLITE=1 python manage.py test` runs the same suite with the PostgreSQL concurrency test skipped.

To repeat browser QA, create a disposable, unpublished demo using the startup commands above. Install Playwright in a development virtual environment and install its Chromium browser. Set `TIMETABLE_QA_URL`, `TIMETABLE_QA_USER` and `TIMETABLE_QA_PASSWORD` for that disposable demo, then run `python qa/browser.py`. The script edits and publishes the demo. You can set `TIMETABLE_QA_CHROMIUM` to use an installed Chromium binary.

Run `python qa/browser_scope.py` on a disposable seeded demo to verify the academic hierarchy, weekly targets, both workspace modes, and click and touch dismissal. Use the same browser environment variables.

Run `python qa/browser_rooms.py` on a disposable demo to verify home-room defaults, lecture overrides, cross-class room clashes, teacher search and the two print views. Optionally set `TIMETABLE_QA_PRINT_DIR` to save browser-generated test PDFs.
