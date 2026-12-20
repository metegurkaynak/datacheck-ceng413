import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# Run independently of traffic, including when the workspace is idle.
def cleanup_loop():
    import logging
    import time
    from django.db import connections
    from core.trash import purge_expired
    while True:
        try:
            purge_expired()
        except Exception:
            logging.getLogger(__name__).exception("Trash cleanup failed. Retrying in 5 minutes.")
        finally:
            connections.close_all()
        time.sleep(300)


from threading import Thread
Thread(target=cleanup_loop, name="trash-cleanup", daemon=True).start()
