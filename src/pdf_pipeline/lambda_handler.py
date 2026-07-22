"""AWS Lambda entry point -- SQS-triggered PDF processing.

Wraps the same process_pdf() used by the local CLI (run.py). Flow per
message: download the new PDF from S3 raw/, classify + extract fields,
write the result to DynamoDB, copy the PDF into organized/{category}/
(or organized/needs-review/) alongside a metadata JSON, then remove the
original from raw/.
"""

from __future__ import annotations

import json
import os
import tempfile
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote_plus

import boto3

from .pipeline import process_pdf

s3 = boto3.client("s3")
_dynamodb = boto3.resource("dynamodb")

BUCKET_NAME = os.environ["BUCKET_NAME"]
TABLE_NAME = os.environ["TABLE_NAME"]


def _to_dynamo_safe(value):
    """DynamoDB's boto3 resource rejects native float -- convert recursively."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo_safe(v) for v in value]
    return value


def handler(event, context):
    table = _dynamodb.Table(TABLE_NAME)

    for record in event["Records"]:
        body = json.loads(record["body"])
        for s3_event in body.get("Records", []):
            bucket = s3_event["s3"]["bucket"]["name"]
            key = unquote_plus(s3_event["s3"]["object"]["key"])
            if not key.lower().endswith(".pdf"):
                continue
            _process_one(table, bucket, key)


def _process_one(table, bucket: str, key: str) -> None:
    filename = Path(key).name

    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        s3.download_file(bucket, key, tmp.name)
        result = process_pdf(tmp.name).to_dict()

    category_prefix = result["category"] if result["status"] == "classified" else "needs-review"
    dest_key = f"organized/{category_prefix}/{filename}"
    metadata_key = f"metadata/{Path(filename).stem}.json"

    result["source_key"] = key
    result["organized_key"] = dest_key

    # Order matters: copy + write metadata + record in DynamoDB *before*
    # deleting the original, so a mid-failure retry never loses the file.
    s3.copy_object(Bucket=bucket, CopySource={"Bucket": bucket, "Key": key}, Key=dest_key)
    s3.put_object(
        Bucket=bucket,
        Key=metadata_key,
        Body=json.dumps(result, indent=2).encode("utf-8"),
        ContentType="application/json",
    )

    table.put_item(
        Item={
            "doc_id": key,
            "source_file": filename,
            "status": result["status"],
            # DynamoDB key/index attributes can't be empty strings, so
            # unclassified docs get an explicit sentinel category.
            "category": result["category"] or "NEEDS_REVIEW",
            "confidence": _to_dynamo_safe(result["confidence"]),
            "fields": _to_dynamo_safe(result["fields"]),
            "reason": result["reason"],
            "processed_at": result["processed_at"],
            "page_count": result["page_count"],
            "text_char_count": result["text_char_count"],
            "organized_key": dest_key,
            "metadata_key": metadata_key,
        }
    )

    s3.delete_object(Bucket=bucket, Key=key)
