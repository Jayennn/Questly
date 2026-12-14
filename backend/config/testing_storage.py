"""A private S3 bucket for tests, without a server.

`moto` implements the S3 API in-process, so the tests exercise the real
`S3Boto3Storage` code path — including presigned URL generation — rather than a
fake that could disagree with it. A fake is how a test passes while the
deployment 403s.
"""

import contextlib
from collections.abc import Iterator

import boto3
from moto import mock_aws

TEST_BUCKET = "questly-ktp-test"
TEST_REGION = "us-east-1"


@contextlib.contextmanager
def private_buckets(*buckets: str) -> Iterator[tuple[str, ...]]:
    """A mocked AWS environment with each named bucket created, and none public.

    Several buckets in one mock because the orphan sweep spans all of them in one
    run: entering `mock_aws` twice would be a second, empty account, and a sweep
    tested that way would report zero orphans for the buckets it never created.
    """
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name=TEST_REGION,
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )
        for bucket in buckets:
            client.create_bucket(Bucket=bucket)
        yield buckets


@contextlib.contextmanager
def private_bucket(bucket: str = TEST_BUCKET) -> Iterator[str]:
    """One bucket. `bucket` defaults to the KTP one because that was the first caller.

    Quest evidence and avatars have their own buckets (a separate class over
    separate settings), and their tests pass the name — a test that wrote into
    the KTP bucket would be asserting the isolation this build exists to keep.
    """
    with private_buckets(bucket):
        yield bucket
