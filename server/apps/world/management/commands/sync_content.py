from django.core.management.base import BaseCommand, CommandError

from apps.world.sync import ContentError, publish


class Command(BaseCommand):
    help = "Load maps, classes, spells and monsters from the content folder. Safe to run again."

    def handle(self, *args, **options):
        try:
            publish()
        except ContentError as error:
            raise CommandError(str(error)) from error
        if options["verbosity"]:
            self.stdout.write("Content is up to date.")
