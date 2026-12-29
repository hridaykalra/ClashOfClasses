#!/bin/sh
set -eu

# Railway supplies the private database and the optional demo setup variable.
if [ -n "${RAILWAY_PROJECT_ID:-}" ]; then
    python manage.py migrate --noinput
    python manage.py bootstrap_demo
fi

exec gunicorn timetable.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 3 --access-logfile -
