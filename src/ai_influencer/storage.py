from pathlib import Path
from urllib.parse import urljoin

import boto3

from .config import settings


def upload_and_get_public_url(path: Path) -> str:
    """Upload image to public storage and return its URL.

    Uses S3 if configured, otherwise relies on PUBLIC_IMAGE_BASE_URL pointing at a
    directory where `path.name` is already served.
    """
    if settings.s3_bucket:
        s3 = boto3.client(
            "s3",
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key or None,
            aws_secret_access_key=settings.s3_secret_key or None,
        )
        key = f"ig/{path.name}"
        s3.upload_file(
            str(path),
            settings.s3_bucket,
            key,
            ExtraArgs={"ContentType": "image/jpeg", "ACL": "public-read"},
        )
        return f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{key}"

    if not settings.public_image_base_url:
        raise RuntimeError(
            "No storage configured. Set S3_* or PUBLIC_IMAGE_BASE_URL."
        )
    return urljoin(settings.public_image_base_url.rstrip("/") + "/", path.name)
