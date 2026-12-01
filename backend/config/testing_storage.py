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
def private_bucket(bucket: str = TEST_BUCKET) -> Iterator[str]:
    """A mocked AWS environment with one bucket created, and nothing public.

    `bucket` defaults to the KTP one because that was the first caller. Quest
    evidence has its own bucket (a separate class over separate settings), and the
    tests for it pass its name — a test that wrote into the KTP bucket would be
    asserting the isolation this build exists to keep.
    """
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name=TEST_REGION,
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )
        client.create_bucket(Bucket=bucket)
        yield bucket
