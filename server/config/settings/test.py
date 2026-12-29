import os

os.environ["ENV_FILE"] = ""  # tests go the same way everywhere, whatever is in .env
os.environ["DJANGO_SECRET_KEY"] = "only-for-the-tests-and-nowhere-else"

from .dev import *  # noqa: E402, F403

MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
CPU_PLAYERS = False  # tests that are about them turn them on
(SERVER_DIR / "data").mkdir(exist_ok=True)  # noqa: F405 - git does not have it, so it is missing in a fresh copy
# A real file: the game server saves from another thread, which an in-memory
# database cannot share safely.
DATABASES["default"]["TEST"] = {"NAME": SERVER_DIR / "data" / f"{os.environ.get('TEST_DB', 'test')}.sqlite3"}  # noqa: F405
