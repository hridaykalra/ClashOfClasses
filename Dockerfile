FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd --create-home --uid 10001 timetable && install -d -o timetable -g timetable /app/staticfiles
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=timetable:timetable manage.py .
COPY --chown=timetable:timetable timetable timetable
COPY deploy/start-web.sh deploy/start-web.sh
USER timetable
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["sh", "/app/deploy/start-web.sh"]
