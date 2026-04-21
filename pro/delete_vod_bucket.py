#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from typing import List

from qcloud_cos.cos_exception import CosServiceError

from vod_storage_common import (
    DEFAULT_REGION,
    build_bucket_candidates,
    build_cos_client,
    choose_existing_bucket,
    log,
    require_secrets,
)


def list_all_keys(cos_client, bucket: str) -> List[str]:
    keys: List[str] = []
    marker = ""
    while True:
        resp = cos_client.list_objects(Bucket=bucket, Prefix="", Marker=marker, MaxKeys=1000)
        for item in resp.get("Contents", []) or []:
            key = item.get("Key")
            if key:
                keys.append(key)

        if resp.get("IsTruncated") != "true":
            break
        marker = resp.get("NextMarker", "")
        if not marker:
            break
    return keys


def delete_keys(cos_client, bucket: str, keys: List[str]) -> None:
    if not keys:
        return
    batch_size = 1000
    for i in range(0, len(keys), batch_size):
        chunk = keys[i : i + batch_size]
        cos_client.delete_objects(
            Bucket=bucket,
            Delete={"Object": [{"Key": k} for k in chunk]},
        )
        log(f"Deleted objects: {len(chunk)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete VOD storage bucket")
    parser.add_argument("--bucket-id", required=True, help="VOD BucketId or COS bucket name")
    parser.add_argument("--sub-app-id", type=int, default=None, help="VOD SubAppId (e.g. 1500059787)")
    parser.add_argument("--app-id", default=None, help="Owner AppId (optional)")
    parser.add_argument("--storage-region", default=DEFAULT_REGION, help="COS region")
    args = parser.parse_args()

    try:
        secret_id, secret_key = require_secrets()
        cos_client = build_cos_client(secret_id, secret_key, args.storage_region, app_id=args.app_id)
        candidates = build_bucket_candidates(
            cos_client=cos_client,
            bucket_id_or_name=args.bucket_id,
            app_id=args.app_id,
            sub_app_id=args.sub_app_id,
        )
        target_bucket = choose_existing_bucket(cos_client, candidates)

        log(f"Target bucket: {target_bucket}")
        keys = list_all_keys(cos_client, target_bucket)
        if keys:
            log(f"Found {len(keys)} object(s). Deleting objects first...")
            delete_keys(cos_client, target_bucket, keys)

        cos_client.delete_bucket(Bucket=target_bucket)
        result = {
            "bucket_id_input": args.bucket_id,
            "resolved_bucket": target_bucket,
            "candidates": candidates,
            "deleted_objects": len(keys),
            "status": "bucket_deleted",
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except CosServiceError as e:
        print(f"CosServiceError: {e}")
        return 1
    except Exception as e:
        print(f"Exception: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
