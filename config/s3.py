import os
import boto3
from botocore.exceptions import NoCredentialsError

def get_s3_client():
    """Return a boto3 S3 client using env credentials."""
    return boto3.client(
        "s3",
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY"),
        aws_secret_access_key=os.getenv("AWS_SECRET_KEY"),
        region_name=os.getenv("AWS_REGION"),
    )

def get_signed_url(s3_key: str, disposition: str = "attachment", filename: str = "") -> str:
    """Generate a pre-signed S3 URL valid for 1 hour."""
    from urllib.parse import quote
    client = get_s3_client()
    bucket = os.getenv("AWS_BUCKET_NAME")
    params = {
        "Bucket": bucket,
        "Key": s3_key,
        "ResponseContentDisposition": f'{disposition}; filename="{quote(filename)}"',
    }
    url = client.generate_presigned_url(
        "get_object",
        Params=params,
        ExpiresIn=3600,
    )
    return url
