#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys


def main():
    """Run administrative tasks.

    `test` runs against `config.settings_test`, which pins every rate limit to a
    literal: a suite whose result depends on the developer's `.env` is a suite
    that fails on one machine and passes on another. An explicit
    `DJANGO_SETTINGS_MODULE` still wins, because `setdefault` does not overwrite.
    """
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    default_settings = (
        "config.settings_test" if command == "test" else "config.settings"
    )
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", default_settings)
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
