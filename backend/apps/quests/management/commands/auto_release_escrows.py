"""Alias for `auto_release`: idempotently releases escrows past the 48h deadline."""

from apps.quests.management.commands.auto_release import Command

__all__ = ["Command"]
