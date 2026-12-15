# Procfile - Cloud deployment configuration for Heroku, Render, Railway, etc.

# Production WSGI server with SocketIO support
# Workers: 1 process running gunicorn with eventlet worker
web: gunicorn wsgi:app --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:$PORT --timeout 120 --max-requests 1000 --access-logfile - --error-logfile -

# Optional: Background worker for Celery tasks (if enabled)
# worker: celery -A celery_app worker --loglevel=info --concurrency=2

# Optional: Database migration runner (runs once on deployment)
# release: python -c "from config.database import db; db.create_all()"
