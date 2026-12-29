from django.core.management.base import BaseCommand, CommandError

from apps.liveops import backups


class Command(BaseCommand):
    help = "Copies the database and the content folder into one file. The game may be running."

    def add_arguments(self, parser):
        parser.add_argument("--reason", choices=backups.REASONS, default="hand")

    def handle(self, *args, **options):
        try:
            backup = backups.make(options["reason"])
        except backups.BackupFailed as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"{backup.path} ({backup.path.stat().st_size / 2**20:.1f} MB)")
