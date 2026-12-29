from datetime import timedelta
from pathlib import Path

from config import env

env.load()  # what is secret or differs from one computer to another, see .env.example

SERVER_DIR = Path(__file__).resolve().parents[2]
CONTENT_DIR = env.place("CONTENT_DIR", SERVER_DIR.parent / "content")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "rest_framework",
    "apps.accounts",
    "apps.world",
    "apps.characters",
    "apps.items",
    "apps.liveops",
    "apps.staff",
    "apps.studio",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.Account"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
# Raids and planned restarts go by the time of day here. On Windows that is always the computer's own
# clock; everywhere else Django switches the whole program to this zone.
TIME_ZONE = env.text("TIME_ZONE", "UTC")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env.place("GAME_DB_PATH", SERVER_DIR / "data" / "game.sqlite3"),
        "OPTIONS": {
            # The API and the game loop are separate processes sharing one file:
            # WAL lets them read while the other writes, IMMEDIATE makes writers
            # queue up front instead of failing halfway through a transaction.
            "transaction_mode": "IMMEDIATE",
            "timeout": 5,
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
     "OPTIONS": {"user_attributes": ("username", "email")}},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.AccessTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_RATES": {"register": "20/hour", "email": "10/hour", "reset": "10/hour", "report": "10/hour"},
    # How many reverse proxies set X-Forwarded-For. 0 = ignore that header,
    # because a client could forge it.
    "NUM_PROXIES": env.number("NUM_PROXIES", 0),
}

ACCESS_TOKEN_LIFETIME = timedelta(minutes=env.number("ACCESS_TOKEN_MINUTES", 10))
REFRESH_TOKEN_LIFETIME = timedelta(days=env.number("REFRESH_TOKEN_DAYS", 14))
REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_SECURE = True
EMAIL_TOKEN_LIFETIME = timedelta(hours=24)
RESET_TOKEN_LIFETIME = timedelta(hours=1)
WS_TICKET_LIFETIME = timedelta(seconds=30)

LOGIN_FAILURE_WINDOW = timedelta(minutes=env.number("LOGIN_FAILURE_MINUTES", 15))
LOGIN_FAILURES_PER_ACCOUNT_AND_IP = env.number("LOGIN_FAILURES_PER_ACCOUNT_AND_IP", 5)
LOGIN_FAILURES_PER_IP = env.number("LOGIN_FAILURES_PER_IP", 50)
LOGIN_FAILURES_PER_ACCOUNT = env.number("LOGIN_FAILURES_PER_ACCOUNT", 50)  # from everywhere together; whoever has logged in from an address before still can
LOGIN_LOG_DAYS = env.number("LOGIN_LOG_DAYS", 90)  # how long staff can look back at logins

CLIENT_URL = env.text("CLIENT_URL", f"http://localhost:{env.number('CLIENT_PORT', 5173)}")
DEFAULT_FROM_EMAIL = env.text("DEFAULT_FROM_EMAIL", "Aurellia <no-reply@localhost>")

GAME_HOST = env.text("GAME_HOST", "127.0.0.1")
GAME_PORT = env.number("GAME_PORT", 8101)
AUTOSAVE_SECONDS = env.number("AUTOSAVE_SECONDS", 30)
MAX_ONLINE = env.number("MAX_ONLINE", 300)  # characters in the game; staff always get in
CONNECTIONS_PER_ADDRESS = env.number("CONNECTIONS_PER_ADDRESS", 20)  # a household or a school shares one
API_PORT = env.number("API_PORT", 8100)
CPU_PLAYERS = env.switch("CPU_PLAYERS", True)  # whether there can be players that the computer plays; staff switch them on and off
BOTS_ALLOWED = env.switch("BOTS_ALLOWED", True)  # whether the client offers its cavebot and automatic quests
# How long every single thing found, bought, sold and used is kept, before only the totals of each day are left. 0: for good.
LEDGER_DAYS = (days := env.number("LEDGER_DAYS", 7)) and max(2, days)  # the economy page needs the last day
CHAT_LOG_DAYS = 14  # how long staff can look back at what was said
CONTENT_BACKUP_DIR = env.place("CONTENT_BACKUP_DIR", SERVER_DIR / "data" / "content-backups")  # earlier versions of edited files
BACKUP_DIR = env.place("BACKUP_DIR", SERVER_DIR / "data" / "backups")  # copies of the database and the content
EMAIL_IN_BACKGROUND = False
