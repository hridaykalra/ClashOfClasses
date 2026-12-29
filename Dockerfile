FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd --create-home --uid 10001 timetable
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=timetable:timetable manage.py .
COPY --chown=timetable:timetable timetable timetable
USER timetable
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["gunicorn", "timetable.wsgi:application", "--bind=0.0.0.0:8000", "--workers=3", "--access-logfile=-"]
