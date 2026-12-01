"""Models that belong to the project rather than to a domain.

There is exactly one: the table Django's database cache backend reads. It is
declared here so that `manage.py migrate` creates it, rather than leaving a
`manage.py createcachetable` step that a fresh database, a test run and a
deployment each have to remember.

## Why a model at all

`DatabaseCache` talks to the table with raw SQL — it never imports this class. The
model exists for two things the backend does not do: it puts the table's creation
in the migration history, and it makes `makemigrations --check` honest, because a
table that exists only as a hand-written `CREATE TABLE` is a table Django's
migration state does not know about.

**The columns are not a design choice.** They are Django's fixed cache-table
schema (`django.core.cache.backends.db`, and what `createcachetable` writes):
a unique 255-character key, a text value, an indexed expiry. Changing one here
without changing the backend is a cache that fails at the first read.
"""

from django.db import models


class CacheEntry(models.Model):
    """One cached value.

    Never read through the ORM: `DatabaseCache` reads and writes it with SQL
    because it also has to do so on backends where the ORM is not the fastest
    path. It is here so the table is created by a migration.
    """

    cache_key = models.CharField(max_length=255, primary_key=True)
    value = models.TextField()
    expires = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "questly_cache"
        verbose_name = "cache entry"
        verbose_name_plural = "cache entries"

    def __str__(self) -> str:
        return self.cache_key
