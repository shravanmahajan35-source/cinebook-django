import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cinebook.settings")
application = get_wsgi_application()

if os.getenv("VERCEL") and not os.getenv("DATABASE_URL"):
    try:
        from django.core.management import call_command
        from django.db import connection
        tables = connection.introspection.table_names()
        if "movies_movie" not in tables:
            call_command("makemigrations", "movies", "bookings", interactive=False)
            call_command("migrate", interactive=False)
            call_command("seed_demo_data")
    except Exception as exc:
        print("Vercel cold-start bootstrap warning:", exc)

app = application
