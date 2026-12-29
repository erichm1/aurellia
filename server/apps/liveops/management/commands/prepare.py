from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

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
