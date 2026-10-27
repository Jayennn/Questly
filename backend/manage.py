"""Run Django's administrative utility."""

import os
import sys


def main() -> None:
    """Use local development settings unless explicitly overridden."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.base")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
