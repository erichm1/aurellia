from config.env import needed, number, text

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = needed("DJANGO_SECRET_KEY")
DOMAIN = needed("DOMAIN")  # such as play.example.com
ALLOWED_HOSTS = [DOMAIN, "localhost", "127.0.0.1"]
CLIENT_URL = f"https://{DOMAIN}"  # for the links in emails
mail_port = number("EMAIL_PORT", 587)
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": needed("EMAIL_HOST"),
            "port": mail_port,
            "username": text("EMAIL_HOST_USER"),
            "password": text("EMAIL_HOST_PASSWORD"),
            "use_tls": mail_port != 465,
            "use_ssl": mail_port == 465,
            "timeout": 20,
        },
    }
}
DEFAULT_FROM_EMAIL = needed("DEFAULT_FROM_EMAIL")
# Otherwise the time an answer takes gives away whether an address has an account.
EMAIL_IN_BACKGROUND = True

SILENCED_SYSTEM_CHECKS = [
    "security.W002", "security.W004", "security.W008",  # frames, HSTS and https are up to the web server in front, see deploy/Caddyfile
    "security.W003",  # no forms and no session cookies: the API takes a token in a header
]  # fmt: skip
