"""The moderation seam for quest evidence (E-34).

There is no third-party image scanner in this build, and inventing one would mean
either a credential nobody has or a network call that fails offline. So the seam
is explicit rather than pretended:

- `EvidenceModerator` is the interface. A real provider implements one method.
- `LocalModerator` is the implementation that ships: deterministic checks over
  facts the upload already produced, no network, no key.
- `get_moderator()` resolves `settings.EVIDENCE_MODERATOR`, so a deployment swaps
  the implementation by setting one environment variable.

What the local moderator is **not**: a content classifier. It cannot tell whether a
photo is the right doorstep. It can tell whether the file is too small to see
anything in, which is the failure that would otherwise reach the Quest Giver as a
grey rectangle. Everything else is a person's judgement, which is why an Admin can
remove an item and why a flagged item is still shown to the participants.
"""

from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string

from apps.quests.models.evidence import EvidenceModeration


@dataclass(frozen=True)
class ModerationVerdict:
    """What the moderator decided, and why.

    `status` is one of `EvidenceModeration`'s values; `reason` is kept on the row
    so a flagged photo can explain itself without a second lookup.
    """

    status: str
    reason: str = ""


class EvidenceModerator(Protocol):
    """The interface a real provider implements.

    One synchronous call, because the upload response has to say what happened to
    the file it just stored. A provider that needs to scan asynchronously would
    return `PENDING` and reconcile later — that is why the enum has room for it.
    """

    def assess(self, *, width: int, height: int, byte_size: int) -> ModerationVerdict:
        """Judge one already-validated image."""
        ...


class LocalModerator:
    """Deterministic checks over the facts the upload produced.

    Deliberately narrow. A check that guessed at content would be a check that
    flags a legitimate photo of a kitchen as unsafe, and the cost of a false
    positive here is a Quest Giver refusing work that was actually done.
    """

    def assess(self, *, width: int, height: int, byte_size: int) -> ModerationVerdict:
        # The floor is already enforced by the validator; this is the band just
        # above it — an image that passed but is still too coarse to show work.
        if width * height < 640 * 480:
            return ModerationVerdict(
                status=EvidenceModeration.FLAGGED,
                reason="Low resolution: the work may not be legible.",
            )
        return ModerationVerdict(status=EvidenceModeration.APPROVED)


def get_moderator() -> EvidenceModerator:
    """The configured moderator.

    Imported per call rather than at module import, so `override_settings` in a
    test takes effect and a deployment's setting is read once per upload rather
    than once per process.
    """
    return import_string(settings.EVIDENCE_MODERATOR)()
