import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cinebook.settings")

app = Celery("cinebook")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Periodic beat schedule: release expired 2-minute seat reservations every minute
app.conf.beat_schedule = {
    "release-expired-seat-reservations": {
        "task": "bookings.tasks.release_expired_reservations",
        "schedule": crontab(minute="*"),
    },
}
