import socket
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.loader import MigrationLoader

from apps.liveops import backups


class Command(BaseCommand):
    help = "Puts back a backup, after making one of what is there now. Without a name it lists them. Stop the game first."

    def add_arguments(self, parser):
        parser.add_argument("backup", nargs="?", help="the name of one in the list, or the path of a file")
        parser.add_argument("--only", choices=["database", "content"], help="put back just one half")
        parser.add_argument("--yes", action="store_true", help="do not ask")

    def handle(self, *args, backup=None, only=None, yes=False, **options):
        if backup is None:
            for one in backups.known():
                facts = one.describe()
                self.stdout.write(f"{facts['name']}  {facts['size'] / 2**20:8.1f} MB  {facts['reason']}")
            return
        path = next((path for path in (settings.BACKUP_DIR / backup, Path(backup)) if path.is_file()), None)
        if path is None:
            raise CommandError(f"There is no backup {backup}.")
        for port, name in ((settings.GAME_PORT, "game"), (settings.API_PORT, "API")):
            if self.answers(port):
                raise CommandError(f"The {name} is still running. Stop it first.")
        try:
            facts = backups.look_into(path)
            holds = ", ".join(f"{count} {what}" for what, count in facts.items())
            self.stdout.write(f"{path.name}: {holds or 'no details'}")
            if not yes and input("Everything since then will be undone. Type RESTORE to go on: ").strip() != "RESTORE":
                raise CommandError("Nothing was changed.")
            try:
                if backups.database_path().exists():
                    self.stdout.write(f"What is there now is kept in {backups.make('restore').path.name}")
                elif only != "database":
                    self.stdout.write(f"The content folder as it is now is kept in {backups.set_content_aside()}")
            except backups.BackupFailed as error:
                # That may be the very reason for restoring. A database that cannot be read is set aside, not deleted.
                self.stdout.write(f"What is there now could not be backed up as a whole. {error}")
                if only != "database":
                    self.stdout.write(f"The content folder as it is now is kept in {backups.set_content_aside()}")
            connection.close()
            backups.restore(path, database=only != "content", content=only != "database")
        except backups.BackupFailed as error:
            raise CommandError(str(error)) from error
        unknown = set(MigrationLoader(connection).applied_migrations) - set(MigrationLoader(None).disk_migrations)
        unknown = {(app, name) for app, name in unknown if app in {"accounts", "world", "characters", "items", "liveops", "staff"}}
        if unknown:
            raise CommandError("The backup comes from a newer version of the game. Update the game before you start it.")
        call_command("migrate", verbosity=0)
        call_command("sync_content", verbosity=0)
        self.stdout.write("Done. The game can start again.")

    @staticmethod
    def answers(port: int) -> bool:
        with socket.socket() as probe:
            probe.settimeout(0.5)
            return probe.connect_ex(("127.0.0.1", port)) == 0
