web: gunicorn cinebook.wsgi:application --bind 0.0.0.0:$PORT
worker: celery -A cinebook worker --loglevel=info
beat: celery -A cinebook beat --loglevel=info
