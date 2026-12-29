from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Account
from apps.liveops import commands
from apps.staff import services
from apps.staff.roles import ROLES


class Command(BaseCommand):
    help = "Give an account a staff role, or take it away. This is the only way to make somebody GOD."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("role", type=str.upper, choices=ROLES)
        parser.add_argument("--remove", action="store_true", help="take the role away again")

    def handle(self, *args, username, role, remove, **options):
        account = Account.objects.filter(username__iexact=username).first()
        if account is None:
            raise CommandError(f"There is no account called {username}.")
        held = set(account.roles.values_list("role", flat=True))
        services.set_roles(None, account, held - {role} if remove else held | {role})
        commands.tell("REFRESH_ACCOUNT", {"account": account.pk})
        names = ", ".join(ROLES[key].name for key in services.staff_of(account.pk).roles) or "nothing"
        self.stdout.write(f"{account.username} is now: {names}.")
