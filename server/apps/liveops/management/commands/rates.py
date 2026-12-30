import argparse
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.liveops.models import EventKind, RateEvent, RateKind, RateStage


def bracket(text: str) -> tuple[int, int | None, int]:
    """Parses "1-50=10" or "101+=2"."""
    try:
        levels, multiplier = text.split("=")
        low, high = (levels[:-1], None) if levels.endswith("+") else levels.split("-")
        if float(multiplier) < 0:
            raise ValueError
        return int(low), int(high) if high else None, round(float(multiplier) * 10_000)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{text!r} should look like 1-50=10 or 101+=2") from error


class Command(BaseCommand):
    help = "Show or change the XP, skill, magic and loot rates. A running game applies changes within 10 seconds."

    def add_arguments(self, parser):
        actions = parser.add_subparsers(dest="action")
        actions.add_parser("show")
        change = actions.add_parser("set", help="rates set xp 1-50=10 51-100=5 101+=2")
        change.add_argument("kind", type=str.upper, choices=RateKind.values)
        change.add_argument("brackets", nargs="+", type=bracket)
        event = actions.add_parser("event", help='rates event xp 2 --hours 48 --name "Double XP weekend"')
        event.add_argument("kind", type=str.upper, choices=EventKind.values)
        event.add_argument("multiplier", type=float)
        event.add_argument("--hours", type=float, default=1)
        event.add_argument("--name", default="Event")
        actions.add_parser("stop-events")

    def handle(self, *args, **options):
        now = timezone.now()
        match options["action"]:
            case "set":
                try:
                    RateStage.replace(options["kind"], options["brackets"])
                except ValueError as error:
                    raise CommandError(str(error)) from error
            case "event":
                if options["hours"] <= 0 or options["multiplier"] < 0:
                    raise CommandError("Hours must be above 0 and the multiplier cannot be negative.")
                if options["kind"] == EventKind.RESPAWN and options["multiplier"] < 1:
                    raise CommandError("Monsters can only come back faster: the multiplier must be 1 or more.")
                RateEvent.objects.create(
                    name=options["name"], kind=options["kind"], multiplier_bp=round(options["multiplier"] * 10_000),
                    starts_at=now, ends_at=now + timedelta(hours=options["hours"]),
                )  # fmt: skip
            case "stop-events":
                RateEvent.objects.filter(starts_at__lt=now, ends_at__gt=now).update(ends_at=now)
        for stage in RateStage.objects.all():
            top = f"-{stage.level_max}" if stage.level_max else "+"
            self.stdout.write(f"{stage.kind:<6} level {stage.level_min}{top}: {stage.multiplier_bp / 10_000:g}x")
        for event in RateEvent.objects.filter(ends_at__gt=now):
            until = timezone.localtime(event.ends_at)
            self.stdout.write(f"{event.kind:<6} {event.name}: extra {event.multiplier_bp / 10_000:g}x until {until:%Y-%m-%d %H:%M} UTC")
