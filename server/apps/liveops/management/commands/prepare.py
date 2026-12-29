from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection
from django.db.migrations.executor import MigrationExecutor

from apps.items import ledgers
from apps.liveops import backups


class Command(BaseCommand):
    help = "Brings the database up to date before the game starts. If that changes it, there is a backup first."

    def handle(self, *args, **options):
        path = backups.database_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size:
            executor = MigrationExecutor(connection)
            if executor.loader.applied_migrations and executor.migration_plan(executor.loader.graph.leaf_nodes()):
                try:
                    self.stdout.write(f"The database will be updated. A copy of it as it was: {backups.make('update').path}")
                except backups.BackupFailed as error:
                    raise CommandError(f"{error} Nothing was updated.") from error
        call_command("migrate", verbosity=0)
        call_command("sync_content", verbosity=0)
        try:
            if saved := ledgers.shrink():
                self.stdout.write(f"The database is {saved // 1_000_000:,} MB smaller now.")
        except DatabaseError as error:  # it needs room for a second copy, and is no reason not to play
            self.stdout.write(f"The database stays as large as it is: {error}")
