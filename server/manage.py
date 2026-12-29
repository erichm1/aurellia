import os
import sys

from config import env

if __name__ == "__main__":
    env.load()
    # GAME_MODE in .env can make this computer a public server, also for commands typed by hand.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", f"config.settings.{'prod' if env.public() else 'dev'}")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
