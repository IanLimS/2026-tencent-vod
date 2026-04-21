#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from qcloud_cos.cos_exception import CosServiceError

from vod_storage_common import (
    DEFAULT_REGION,
    build_bucket_candidates,
    build_cos_client,
    log,
    require_secrets,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload MPD to VOD storage bucket")
    parser.add_argument("--bucket-id", required=True, help="VOD BucketId or COS bucket name")
    parser.add_argument("--sub-app-id", type=int, default=None, help="VOD SubAppId (e.g. 1500059787)")
    parser.add_argument("--app-id", default=None, help="Owner AppId (optional)")
    parser.add_argument("--storage-region", default=DEFAULT_REGION, help="COS/VOD storage region")
    parser.add_argument("--mpd-path", default="sample.mpd", help="Local .mpd file path")
    parser.add_argument("--object-key", default="sample.mpd", help="Object key in bucket")
    args = parser.parse_args()

    mpd_path = Path(args.mpd_path).resolve()
    if not mpd_path.exists() or not mpd_path.is_file():
        print(f"MPD 파일을 찾을 수 없습니다: {mpd_path}")
        return 2

    try:
        secret_id, secret_key = require_secrets()
        cos_client = build_cos_client(secret_id, secret_key, args.storage_region, app_id=args.app_id)
        candidates = build_bucket_candidates(
            cos_client=cos_client,
            bucket_id_or_name=args.bucket_id,
            app_id=args.app_id,
            sub_app_id=args.sub_app_id,
        )

        if not candidates:
            raise RuntimeError(
                "버킷 후보를 만들지 못했습니다. --sub-app-id 또는 --app-id를 함께 전달하거나, "
                "--bucket-id에 전체 COS 버킷명(<bucket>-<appid>)을 직접 입력하세요."
            )

        last_error = None
        for bucket in candidates:
            try:
                log(f"Upload try: bucket={bucket}, key={args.object_key}")
                with mpd_path.open("rb") as f:
                    cos_client.put_object(
                        Bucket=bucket,
                        Key=args.object_key,
                        Body=f,
                        ContentType="application/dash+xml",
                    )
                result = {
                    "bucket_id_input": args.bucket_id,
                    "resolved_bucket": bucket,
                    "candidates": candidates,
                    "object_key": args.object_key,
                    "mpd_path": str(mpd_path),
                    "status": "uploaded",
                }
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            except Exception as e:
                last_error = e
                continue

        raise RuntimeError(f"모든 후보 버킷 업로드 실패: {candidates}, last_error={last_error}")
    except CosServiceError as e:
        print(f"CosServiceError: {e}")
        return 1
    except Exception as e:
        print(f"Exception: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
