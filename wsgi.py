"""
WSGI entry point for production deployment.

  Windows (local dev/test)  : served by Waitress
  Linux (cloud/Docker/VPS)  : served by Gunicorn + gevent

Usage:
  Windows : python wsgi.py
  Linux   : gunicorn wsgi:app --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:$PORT --timeout 120
  Render/Heroku: uses Procfile automatically

Environment variables:
  PORT         Bind port (default 5000)
  DEBUG        True/False (default False)
  FLASK_ENV    production / development
"""

import os
import sys
import platform

# On Linux, gevent monkey-patch MUST happen before any other imports
if platform.system() != "Windows":
    from gevent import monkey
    monkey.patch_all()

import logging
from main import create_app, socketio

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Refresh NSE stock list before starting the server
try:
    from fetch_nse_stocks import main as _refresh_stocks
    logger.info("Refreshing NSE stock list...")
    _refresh_stocks()
    logger.info("NSE stock list refresh complete")
except Exception as _e:
    logger.warning(f"Stock list refresh failed (will use existing): {_e}")

# Create the Flask application
app = create_app()

# On Gunicorn (Linux), route its logs into Flask's logger
if __name__ != "__main__":
    gunicorn_logger = logging.getLogger("gunicorn.error")
    if gunicorn_logger.handlers:
        app.logger.handlers = gunicorn_logger.handlers
        app.logger.setLevel(gunicorn_logger.level)

logger.info("WSGI app initialised")
logger.info(f"Platform     : {platform.system()} {platform.release()}")
logger.info(f"Environment  : {os.getenv('FLASK_ENV', 'development')}")
logger.info(f"Debug mode   : {os.getenv('DEBUG', 'False')}")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))

    if platform.system() == "Windows":
        # Waitress is the Windows-compatible production server
        try:
            from waitress import serve
            logger.info(f"Starting Waitress server on 0.0.0.0:{port}")
            print(f"\n  App is running at  http://127.0.0.1:{port}")
            print(f"  Network access at  http://<your-IP>:{port}")
            print("  Press Ctrl+C to stop\n")
            serve(app, host="0.0.0.0", port=port, threads=4)
        except ImportError:
            logger.warning("waitress not installed, falling back to Flask dev server")
            app.run(host="0.0.0.0", port=port, debug=False)
    else:
        # On Linux you should be using Gunicorn via Procfile / command line
        # This branch is a fallback only
        logger.info(f"Starting Flask dev server on 0.0.0.0:{port} (use Gunicorn in production)")
        socketio.run(app, host="0.0.0.0", port=port, debug=False)
