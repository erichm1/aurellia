from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = env.needed("DJANGO_SECRET_KEY")  # noqa: F405
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
REFRESH_COOKIE_SECURE = False  # plain http on localhost
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
