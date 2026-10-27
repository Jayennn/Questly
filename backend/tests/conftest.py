"""Test configuration uses the project virtual environment by default."""

import os

import django

DJANGO_TEST_SETTINGS = "config.settings.test"

os.environ.setdefault("DJANGO_SETTINGS_MODULE", DJANGO_TEST_SETTINGS)
django.setup()
