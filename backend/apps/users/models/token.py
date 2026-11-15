from django.db import models


class RevokedToken(models.Model):
    """JWT id (``jti``) that must no longer authenticate a request.

    Tokens are stateless, so a logout is only meaningful if the presented
    token ids are recorded until they expire anyway.
    """

    jti = models.CharField(max_length=255, unique=True)
    token_type = models.CharField(max_length=16)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-revoked_at",)

    def __str__(self) -> str:
        return f"{self.token_type} {self.jti}"
