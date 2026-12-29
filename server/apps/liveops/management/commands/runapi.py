from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.wsgi import get_wsgi_application
from waitress import serve


class Command(BaseCommand):
    help = "Run the API for a public server, behind a web server on the same computer."

    def handle(self, *args, **options):
        self.stdout.write(f"API listening on 127.0.0.1:{settings.API_PORT}")
        serve(
            get_wsgi_application(), listen=f"127.0.0.1:{settings.API_PORT}", threads=16, ident=None,
            max_request_body_size=4 * 2**20,  # a big map from the studio has about one
            # The web server says who is asking. From anybody else that header is thrown away.
            trusted_proxy="127.0.0.1", trusted_proxy_count=1, trusted_proxy_headers={"x-forwarded-for"},
        )  # fmt: skip
